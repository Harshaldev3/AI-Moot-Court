from __future__ import annotations

import json
import logging
import time
from typing import Callable, List, Optional, Sequence, Type, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMQuotaOrRateLimitError(RuntimeError):
    """Raised when all models in the fallback chain fail due to rate limits."""


def is_quota_or_rate_limit_error(exc: Exception) -> bool:
    """Detect HTTP 429 / RESOURCE_EXHAUSTED errors across google-genai exception shapes."""
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    msg = str(exc).upper()
    return any(
        token in msg
        for token in ("429", "RESOURCE_EXHAUSTED", "QUOTA", "RATE LIMIT", "TOO MANY REQUESTS")
    )


def build_fallback_chain(primary_model: str) -> List[str]:
    """Build deduplicated fallback chain: primary -> advocate -> fallback."""
    candidates = [primary_model, settings.advocate_model, settings.fallback_model]
    seen: set[str] = set()
    chain: List[str] = []
    for model in candidates:
        if model and model not in seen:
            seen.add(model)
            chain.append(model)
    return chain


class GeminiClientWrapper:
    """Official google-genai SDK wrapper with exponential backoff and model fallback."""

    def __init__(self, api_key: Optional[str] = None) -> None:
        self._api_key = api_key if api_key is not None else settings.gemini_api_key
        self._client: Optional[genai.Client] = None
        self._tts_client: Optional[genai.Client] = None

    @property
    def is_configured(self) -> bool:
        key = (self._api_key or "").strip()
        return bool(key) and key != "your_gemini_api_key_here"

    def get_client(self) -> genai.Client:
        if not self.is_configured:
            raise ValueError("GEMINI_API_KEY is not configured.")
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        return self._client

    def get_tts_client(self) -> genai.Client:
        """TTS client configured explicitly for v1beta (required for gemini-3.8-flash-lite-tts)."""
        if not self.is_configured:
            raise ValueError("GEMINI_API_KEY is not configured.")
        if self._tts_client is None:
            self._tts_client = genai.Client(
                api_key=self._api_key,
                http_options={"api_version": "v1beta"},
            )
        return self._tts_client

    def _run_with_fallback(
        self,
        primary_model: str,
        fn: Callable[[str], object],
        max_retries_per_model: int = 2,
        base_delay_seconds: float = 0.5,
    ) -> tuple[object, str, bool]:
        """Execute fn(model) with exponential backoff on 429 and automatic model fallback.

        Returns (result, model_used, used_fallback).
        """
        chain = build_fallback_chain(primary_model)
        last_error: Optional[Exception] = None

        for idx, model in enumerate(chain):
            for attempt in range(max_retries_per_model):
                try:
                    result = fn(model)
                    return result, model, idx > 0
                except Exception as exc:
                    last_error = exc
                    if not is_quota_or_rate_limit_error(exc):
                        raise
                    delay = base_delay_seconds * (2**attempt)
                    logger.warning(
                        "Quota/429 on model=%s (attempt %d/%d). Backing off %.2fs. Error: %s",
                        model,
                        attempt + 1,
                        max_retries_per_model,
                        delay,
                        exc,
                    )
                    if attempt < max_retries_per_model - 1:
                        time.sleep(delay)
            logger.warning("Exhausted retries for model=%s; falling back to next model.", model)

        raise LLMQuotaOrRateLimitError(
            f"All models in fallback chain {chain} failed with quota/rate limit error: {last_error}"
        ) from last_error

    def generate_text(
        self,
        prompt: str,
        *,
        model: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.4,
    ) -> tuple[str, str, bool]:
        client = self.get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
        )
        response, model_used, used_fallback = self._run_with_fallback(
            model,
            lambda m: client.models.generate_content(
                model=m,
                contents=prompt,
                config=config,
            ),
        )
        text = getattr(response, "text", "") or ""
        return text, model_used, used_fallback

    def generate_structured(
        self,
        prompt: str,
        *,
        model: str,
        response_schema: Type[T],
        system_instruction: Optional[str] = None,
        temperature: float = 0.3,
    ) -> tuple[T, str, bool]:
        client = self.get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
        )
        response, model_used, used_fallback = self._run_with_fallback(
            model,
            lambda m: client.models.generate_content(
                model=m,
                contents=prompt,
                config=config,
            ),
        )
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, response_schema):
            return parsed, model_used, used_fallback
        raw_text = getattr(response, "text", "") or ""
        return response_schema.model_validate(json.loads(raw_text)), model_used, used_fallback

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        """Generate vector embeddings using gemini-embedding-001."""
        client = self.get_client()
        response = client.models.embed_content(
            model=settings.embedding_model,
            contents=list(texts),
        )
        embeddings = getattr(response, "embeddings", None) or []
        return [list(item.values) for item in embeddings]


llm_client = GeminiClientWrapper()
