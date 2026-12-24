from __future__ import annotations

import logging
import math
import re
from typing import List, Optional, Tuple

from pydantic import BaseModel

from app.config import settings
from app.legal_research.case_loader import load_legal_corpus
from app.llm_client import llm_client
from app.models.case import LegalSource

logger = logging.getLogger(__name__)


class RetrievedLegalSource(BaseModel):
    source: LegalSource
    score: float
    retrieval_mode: str  # "embedding" | "lexical_fallback"


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]+", text.lower())
        if len(tok) > 1 and tok not in {"of", "the", "in", "and", "or", "to", "for", "is", "by"}
    }


def _source_to_text(source: LegalSource) -> str:
    return f"{source.citation} | {source.full_title} | {source.domain} | {source.summary}"


class Tier2VectorStore:
    """Tier-2 RAG retrieval over the broader curated Indian law corpus.

    Uses `gemini-embedding-001` via google-genai with local in-memory cosine index
    when USE_LOCAL_DB=true, and cleanly falls back to lexical overlap if no API key
    is configured (for offline testing).
    """

    def __init__(self, sources: Optional[List[LegalSource]] = None) -> None:
        self.sources: List[LegalSource] = sources if sources is not None else load_legal_corpus()
        self._embeddings: Optional[List[List[float]]] = None

    def build_index(self) -> bool:
        """Build embeddings using gemini-embedding-001. Returns True if embedding index built."""
        if not self.sources or not llm_client.is_configured:
            return False
        try:
            texts = [_source_to_text(s) for s in self.sources]
            self._embeddings = llm_client.embed_texts(texts)
            logger.info(
                "Tier-2 vector index built for %d legal sources using %s.",
                len(self.sources),
                settings.embedding_model,
            )
            return True
        except Exception as exc:
            logger.warning("Falling back to lexical retrieval; embedding build failed: %s", exc)
            self._embeddings = None
            return False

    def search(self, query: str, top_k: int = 3) -> List[RetrievedLegalSource]:
        if not self.sources or not query.strip():
            return []

        # Attempt semantic search with gemini-embedding-001 if configured
        if llm_client.is_configured:
            if self._embeddings is None:
                self.build_index()
            if self._embeddings is not None and len(self._embeddings) == len(self.sources):
                try:
                    query_vec = llm_client.embed_texts([query])[0]
                    scored: List[Tuple[float, LegalSource]] = [
                        (_cosine_similarity(query_vec, vec), src)
                        for vec, src in zip(self._embeddings, self.sources)
                    ]
                    scored.sort(key=lambda item: item[0], reverse=True)
                    return [
                        RetrievedLegalSource(
                            source=src,
                            score=round(score, 4),
                            retrieval_mode="embedding",
                        )
                        for score, src in scored[:top_k]
                    ]
                except Exception as exc:
                    logger.warning("Embedding query failed; using lexical fallback: %s", exc)

        # Deterministic offline lexical fallback
        query_tokens = _tokenize(query)
        scored_lex: List[Tuple[float, LegalSource]] = []
        for src in self.sources:
            doc_tokens = _tokenize(_source_to_text(src))
            if not doc_tokens:
                continue
            overlap = len(query_tokens & doc_tokens)
            score = overlap / max(len(query_tokens), 1)
            scored_lex.append((score, src))
        scored_lex.sort(key=lambda item: item[0], reverse=True)
        return [
            RetrievedLegalSource(
                source=src,
                score=round(score, 4),
                retrieval_mode="lexical_fallback",
            )
            for score, src in scored_lex[:top_k]
            if score > 0
        ]


tier2_store = Tier2VectorStore()
