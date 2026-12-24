from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Iterable, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from app.models.case import LegalSource


ARTICLE_PATTERN = re.compile(
    r"\b(?:articles?|art\.?)\s*(\d+[A-Z]?(?:\(\d+\)(?:\([a-z0-9]+\))?)?)",
    re.IGNORECASE,
)

SECTION_PATTERN = re.compile(
    r"\b(?:sections?|sec\.?|s\.)\s*(\d+[A-Z]?(?:\(\d+\)(?:\([a-z0-9]+\))?)?)"
    r"(?:\s+(?:of|under)\s+(?:the\s+)?((?:[A-Za-z][A-Za-z\s,]{0,40}?\s+)?(?:Act(?:,\s*\d{4})?|IPC|BNS|CrPC|CPC|IT Act)))?",
    re.IGNORECASE,
)

CASE_PATTERN = re.compile(
    r"\b([A-Z][A-Za-z.&'\-]+(?:\s+[A-Z][A-Za-z.&'\-]+){0,3})\s+(?:v\.?|vs\.?)\s+"
    r"([A-Z][A-Za-z.&'\-]+(?:\s+(?:of\s+)?[A-Z][A-Za-z.&'\-]+){0,4})",
)

_TRAILING_CASE_NOISE = re.compile(
    r"\b(?:and|or|in|on|under|which|where|held|states|the|court|hon'ble)\b.*$",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9()]+", " ", text.lower())).strip()


def _extract_article_key(text: str) -> Optional[str]:
    m = ARTICLE_PATTERN.search(text)
    return _normalize(m.group(1)) if m else None


def _extract_section_key(text: str) -> Optional[str]:
    m = SECTION_PATTERN.search(text)
    return _normalize(m.group(1)) if m else None


def _clean_case_fragment(raw: str) -> str:
    cleaned = _TRAILING_CASE_NOISE.sub("", raw).strip(" ,.;:")
    return re.sub(r"\s+", " ", cleaned)


class ExtractedCitation(BaseModel):
    raw_text: str
    kind: Literal["constitution", "statute", "precedent"]
    normalized: str


class VerifiedCitation(BaseModel):
    raw_text: str
    kind: Literal["constitution", "statute", "precedent"]
    source_id: str
    canonical_citation: str
    match_method: Literal["exact", "alias", "fuzzy"]
    confidence: float


class UnverifiedCitation(BaseModel):
    raw_text: str
    kind: Literal["constitution", "statute", "precedent"]
    reason: str


class CitationVerificationResult(BaseModel):
    all_extracted: List[ExtractedCitation] = Field(default_factory=list)
    verified_citations: List[VerifiedCitation] = Field(default_factory=list)
    unverified_citations: List[UnverifiedCitation] = Field(default_factory=list)
    has_unverified: bool = False
    judge_context_flag: str = ""


def extract_citations(text: str) -> List[ExtractedCitation]:
    """Deterministically extract constitutional Articles, statutory Sections, and case names."""
    extracted: List[ExtractedCitation] = []
    seen: set[Tuple[str, str]] = set()

    for match in ARTICLE_PATTERN.finditer(text):
        raw = match.group(0).strip()
        norm = f"article {_normalize(match.group(1))}"
        key = ("constitution", norm)
        if key not in seen:
            seen.add(key)
            extracted.append(
                ExtractedCitation(raw_text=raw, kind="constitution", normalized=norm)
            )

    for match in SECTION_PATTERN.finditer(text):
        raw = match.group(0).strip(" ,.;:")
        sec_num = _normalize(match.group(1))
        act_hint = _normalize(match.group(2)) if match.group(2) else ""
        norm = f"section {sec_num}" + (f" {act_hint}" if act_hint else "")
        key = ("statute", norm)
        if key not in seen:
            seen.add(key)
            extracted.append(
                ExtractedCitation(raw_text=raw, kind="statute", normalized=norm)
            )

    for match in CASE_PATTERN.finditer(text):
        left = _clean_case_fragment(match.group(1))
        right = _clean_case_fragment(match.group(2))
        if not left or not right:
            continue
        raw = f"{left} v. {right}"
        norm = _normalize(raw)
        key = ("precedent", norm)
        if key not in seen:
            seen.add(key)
            extracted.append(
                ExtractedCitation(raw_text=raw, kind="precedent", normalized=norm)
            )

    return extracted


def _act_hint_conflicts(raw_citation: str, source: LegalSource) -> bool:
    """Flag obvious cross-statute mismatches like 'Section 56 of IPC' vs 'Indian Contract Act'."""
    lower_raw = raw_citation.lower()
    lower_src = f"{source.citation} {source.full_title}".lower()

    statute_markers = [
        ("ipc", ["ipc", "indian penal code"]),
        ("bns", ["bns", "bharatiya nyaya sanhita"]),
        ("crpc", ["crpc", "code of criminal procedure"]),
        ("cpc", ["cpc", "code of civil procedure"]),
        ("it act", ["it act", "information technology act"]),
        ("contract act", ["contract act", "indian contract act", "ica"]),
    ]

    mentioned_in_raw = [
        name for name, terms in statute_markers if any(re.search(rf"\b{re.escape(t)}\b", lower_raw) for t in terms)
    ]
    if not mentioned_in_raw:
        return False

    for name in mentioned_in_raw:
        terms = dict(statute_markers)[name]
        if any(t in lower_src for t in terms):
            return False
    return True


def _match_source(
    citation: ExtractedCitation,
    sources: Iterable[LegalSource],
    fuzzy_threshold: float = 0.84,
) -> Optional[VerifiedCitation]:
    source_list = [s for s in sources if s.verified]
    norm_raw = citation.normalized

    # 1. Articles (exact article number/clause match)
    if citation.kind == "constitution":
        art_key = _extract_article_key(citation.raw_text)
        for src in source_list:
            if src.type != "constitution":
                continue
            src_key = _extract_article_key(src.citation)
            if art_key and src_key and art_key == src_key:
                return VerifiedCitation(
                    raw_text=citation.raw_text,
                    kind="constitution",
                    source_id=src.source_id,
                    canonical_citation=src.citation,
                    match_method="exact",
                    confidence=1.0,
                )
        return None

    # 2. Statutes (exact section number + no conflicting statute name)
    if citation.kind == "statute":
        sec_key = _extract_section_key(citation.raw_text)
        for src in source_list:
            if src.type != "statute":
                continue
            src_key = _extract_section_key(src.citation)
            if not (sec_key and src_key and sec_key == src_key):
                continue
            if _act_hint_conflicts(citation.raw_text, src):
                continue
            return VerifiedCitation(
                raw_text=citation.raw_text,
                kind="statute",
                source_id=src.source_id,
                canonical_citation=src.citation,
                match_method="exact",
                confidence=1.0,
            )
        return None

    # 3. Precedents (exact/alias match, then fuzzy match for minor STT typos)
    raw_case_norm = _normalize(re.sub(r"\bvs?\.?\b", "v", citation.raw_text, flags=re.IGNORECASE))
    raw_lead_party = raw_case_norm.split(" v ")[0].strip()

    best_fuzzy: Optional[Tuple[float, LegalSource]] = None

    for src in source_list:
        if src.type != "precedent":
            continue
        candidates = [src.full_title, src.citation, *src.aliases]
        for cand in candidates:
            cand_norm = _normalize(re.sub(r"\bvs?\.?\b", "v", cand, flags=re.IGNORECASE))
            if not cand_norm:
                continue
            if raw_case_norm == cand_norm:
                return VerifiedCitation(
                    raw_text=citation.raw_text,
                    kind="precedent",
                    source_id=src.source_id,
                    canonical_citation=src.citation,
                    match_method="exact" if cand == src.full_title else "alias",
                    confidence=1.0,
                )
            # Match lead party cleanly if exact (handles e.g. "Shreya Singhal v. UOI")
            cand_lead = cand_norm.split(" v ")[0].strip()
            if raw_lead_party and len(raw_lead_party) >= 6 and raw_lead_party == cand_lead:
                return VerifiedCitation(
                    raw_text=citation.raw_text,
                    kind="precedent",
                    source_id=src.source_id,
                    canonical_citation=src.citation,
                    match_method="alias",
                    confidence=0.95,
                )
            ratio = SequenceMatcher(None, raw_case_norm, cand_norm).ratio()
            lead_ratio = (
                SequenceMatcher(None, raw_lead_party, cand_lead).ratio()
                if raw_lead_party and cand_lead and len(raw_lead_party) >= 6
                else 0.0
            )
            score = max(ratio, lead_ratio * 0.96 if lead_ratio >= 0.88 else 0.0)
            if score >= fuzzy_threshold and (best_fuzzy is None or score > best_fuzzy[0]):
                best_fuzzy = (score, src)

    if best_fuzzy is not None:
        score, src = best_fuzzy
        return VerifiedCitation(
            raw_text=citation.raw_text,
            kind="precedent",
            source_id=src.source_id,
            canonical_citation=src.citation,
            match_method="fuzzy",
            confidence=round(score, 3),
        )

    return None


def verify_citations(
    text: str,
    case_sources: Iterable[LegalSource],
    corpus_sources: Optional[Iterable[LegalSource]] = None,
) -> CitationVerificationResult:
    """Verify all legal citations in text against Tier-1 case sources and optional Tier-2 corpus."""
    extracted = extract_citations(text)
    all_sources = list(case_sources)
    if corpus_sources:
        existing_ids = {s.source_id for s in all_sources}
        all_sources.extend(s for s in corpus_sources if s.source_id not in existing_ids)

    verified: List[VerifiedCitation] = []
    unverified: List[UnverifiedCitation] = []

    for item in extracted:
        matched = _match_source(item, all_sources)
        if matched:
            verified.append(matched)
        else:
            unverified.append(
                UnverifiedCitation(
                    raw_text=item.raw_text,
                    kind=item.kind,
                    reason="Not found in verified case pack or Indian law corpus.",
                )
            )

    has_unverified = len(unverified) > 0
    if has_unverified:
        flagged = ", ".join(f"'{u.raw_text}'" for u in unverified)
        judge_flag = (
            f"CITATION VERIFIER ALERT: Unverified or potentially fabricated citation(s) detected: "
            f"{flagged}. Ask Counsel to clarify the exact statutory provision or produce the authority."
        )
    elif verified:
        matched_list = ", ".join(v.canonical_citation for v in verified)
        judge_flag = f"CITATION VERIFIER: All cited authorities verified ({matched_list})."
    else:
        judge_flag = "CITATION VERIFIER: No formal statutory or case citations detected in this turn."

    return CitationVerificationResult(
        all_extracted=extracted,
        verified_citations=verified,
        unverified_citations=unverified,
        has_unverified=has_unverified,
        judge_context_flag=judge_flag,
    )
