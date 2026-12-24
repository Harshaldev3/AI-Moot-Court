from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Any, Callable, Dict, Generic, List, Literal, Optional, Tuple, Type, TypeVar

import httpx
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.config import settings
from app.llm_client import GeminiClientWrapper, llm_client

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)
AgentRole = Literal["judge", "advocate", "evaluator"]


class AllLLMProvidersFailedError(RuntimeError):
    """Raised when every provider/model in the fallback chain fails."""


class LLMRouterResponse(BaseModel, Generic[T]):
    data: Any
    model_used: str
    fallback_triggered: bool
    provider_used: str
    rate_limit_events: List[str] = []


def estimate_tokens(text: str) -> int:
    """Fast conservative token estimator (~4 chars per token) for Groq TPM guard."""
    return max(1, len(text or "") // 4)


def classify_rate_limit(exc: Exception) -> str:
    """Classify rate-limit/quota/availability error type for observability."""
    msg = str(exc).upper()
    if isinstance(exc, (TimeoutError, FuturesTimeoutError, httpx.TimeoutException)) or "TIMEOUT" in msg:
        return "TIMEOUT"
    if "503" in msg or "UNAVAILABLE" in msg or "HIGH DEMAND" in msg or "OVERLOADED" in msg:
        return "UNAVAILABLE"
    if "RPD" in msg or "PER DAY" in msg or "DAILY" in msg:
        return "RPD"
    if "TPM" in msg or "TOKENS PER MINUTE" in msg:
        return "TPM"
    if "RPM" in msg or "REQUESTS PER MINUTE" in msg:
        return "RPM"
    return "QUOTA"


def is_fallback_worthy_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, FuturesTimeoutError, httpx.TimeoutException)):
        return True
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status_code in (429, 500, 502, 503, 504):
        return True
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "429",
            "503",
            "500",
            "502",
            "504",
            "UNAVAILABLE",
            "HIGH DEMAND",
            "OVERLOADED",
            "RESOURCE_EXHAUSTED",
            "QUOTA",
            "RATE LIMIT",
            "TOO MANY REQUESTS",
            "TIMEOUT",
            "TIMED OUT",
        )
    )


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_raw_text(response: Any) -> str:
    if isinstance(response, str):
        return response
    return getattr(response, "text", "") or ""


class LLMRouter:
    """Resilient 4-step cloud LLM fallback router.

    Order:
      1. Role-specific Gemini primary (`gemini-4-hydrogen` Judge/Evaluator, `gemini-3.8-flash` Advocate)
      2. Same-key Gemini fallback (`gemini-3.5-flash-lite`)
      3. Groq (`GROQ_API_KEY`, skipped automatically if est. tokens > `groq_max_estimated_tokens`)
      4. OpenRouter (`OPENROUTER_API_KEY`, handles large-context prompts & full evaluations)
      5. Optional legacy `SECONDARY_LLM_API_KEY` (backward compatibility)
    """

    def __init__(
        self,
        gemini_wrapper: Optional[GeminiClientWrapper] = None,
        timeout_seconds: Optional[float] = None,
        gemini_caller: Optional[Callable[[str, str, Optional[str], float, Optional[Type[BaseModel]]], Any]] = None,
        groq_caller: Optional[Callable[[str, Optional[str], float, Optional[Type[BaseModel]]], str]] = None,
        openrouter_caller: Optional[Callable[[str, Optional[str], float, Optional[Type[BaseModel]]], str]] = None,
        secondary_caller: Optional[Callable[[str, Optional[str], float, Optional[Type[BaseModel]]], str]] = None,
    ) -> None:
        self._gemini = gemini_wrapper or llm_client
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        self._gemini_caller = gemini_caller
        self._groq_caller = groq_caller
        self._openrouter_caller = openrouter_caller
        self._secondary_caller = secondary_caller
        # Session circuit breaker: skip any provider:model after 2 failures
        self._failure_counts: Dict[str, int] = {}
        self._circuit_threshold = 2

    def reset_circuit_breakers(self) -> None:
        self._failure_counts.clear()

    def _is_circuit_open(self, provider: str, model: str) -> bool:
        return self._failure_counts.get(f"{provider}:{model}", 0) >= self._circuit_threshold

    def _record_failure(self, provider: str, model: str) -> None:
        key = f"{provider}:{model}"
        self._failure_counts[key] = self._failure_counts.get(key, 0) + 1
        if self._failure_counts[key] >= self._circuit_threshold:
            logger.warning("LLM circuit breaker OPEN for %s after %d failures.", key, self._failure_counts[key])

    def _record_success(self, provider: str, model: str) -> None:
        self._failure_counts.pop(f"{provider}:{model}", None)

    def build_chain(
        self,
        role: AgentRole,
        primary_model: Optional[str] = None,
        estimated_input_tokens: int = 0,
    ) -> List[Tuple[str, str]]:
        """Build sequential 4-step fallback chain with Groq TPM guard."""
        if primary_model:
            primary = primary_model
        elif role == "advocate":
            primary = settings.advocate_model
        else:
            primary = settings.judge_model

        chain: List[Tuple[str, str]] = [("gemini", primary)]
        if settings.fallback_model and all(m != settings.fallback_model for _, m in chain):
            chain.append(("gemini", settings.fallback_model))

        # Step 3: Groq (fast live turns; skip if prompt exceeds free-tier 8K TPM cap)
        if settings.has_groq_key or self._groq_caller is not None:
            if estimated_input_tokens <= settings.groq_max_estimated_tokens:
                chain.append(("groq", settings.groq_model))
            else:
                logger.info(
                    "Skipping Groq fallback (%d est. tokens > %d TPM guard); routing directly to OpenRouter.",
                    estimated_input_tokens,
                    settings.groq_max_estimated_tokens,
                )

        # Step 4: OpenRouter (large-context fallback for dossiers & evaluations)
        if settings.has_openrouter_key or self._openrouter_caller is not None:
            chain.append(("openrouter", settings.openrouter_model))

        # Step 5: Backward compatibility for legacy SECONDARY_LLM_API_KEY
        if (settings.has_secondary_llm_key or self._secondary_caller is not None) and not (
            settings.has_groq_key or self._groq_caller is not None
        ):
            chain.append(("secondary", settings.secondary_llm_model))

        return chain

    def _call_with_timeout(self, fn: Callable[[], Any], timeout_seconds: Optional[float] = None) -> Any:
        effective_timeout = timeout_seconds if timeout_seconds is not None else self.timeout_seconds
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(fn)
        try:
            return future.result(timeout=effective_timeout)
        except FuturesTimeoutError as exc:
            raise TimeoutError(f"LLM call exceeded timeout of {effective_timeout}s") from exc
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

    def _invoke_gemini(
        self,
        model: str,
        prompt: str,
        system_instruction: Optional[str],
        temperature: float,
        response_schema: Optional[Type[BaseModel]],
    ) -> Any:
        if self._gemini_caller is not None:
            return self._gemini_caller(model, prompt, system_instruction, temperature, response_schema)

        client = self._gemini.get_client()
        config_kwargs: Dict[str, Any] = {
            "system_instruction": system_instruction,
            "temperature": temperature,
        }
        if response_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = response_schema
        config = types.GenerateContentConfig(**config_kwargs)

        return client.models.generate_content(
            model=model,
            contents=prompt,
            config=config,
        )

    def _invoke_openai_compat(
        self,
        *,
        provider: str,
        base_url: str,
        api_key: str,
        model: str,
        prompt: str,
        system_instruction: Optional[str],
        temperature: float,
        response_schema: Optional[Type[BaseModel]],
        timeout_seconds: Optional[float] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> str:
        messages: List[Dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        user_content = prompt
        if response_schema is not None:
            schema_json = json.dumps(response_schema.model_json_schema())
            user_content = (
                f"{prompt}\n\nRespond ONLY with valid JSON matching this schema:\n{schema_json}"
            )
        messages.append({"role": "user", "content": user_content})

        url = f"{base_url.rstrip('/')}/chat/completions"
        headers: Dict[str, str] = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        if extra_headers:
            headers.update(extra_headers)

        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if response_schema is not None:
            payload["response_format"] = {"type": "json_object"}

        eff_timeout = timeout_seconds if timeout_seconds is not None else self.timeout_seconds
        with httpx.Client(timeout=eff_timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {resp.status_code} from {provider}: {resp.text}")
            resp.raise_for_status()
            body = resp.json()
            return body["choices"][0]["message"]["content"]

    def _invoke_provider(
        self,
        provider: str,
        model: str,
        prompt: str,
        system_instruction: Optional[str],
        temperature: float,
        response_schema: Optional[Type[BaseModel]],
        timeout_seconds: Optional[float] = None,
    ) -> Any:
        if provider == "gemini":
            return self._invoke_gemini(model, prompt, system_instruction, temperature, response_schema)
        if provider == "groq":
            if self._groq_caller is not None:
                return self._groq_caller(prompt, system_instruction, temperature, response_schema)
            return self._invoke_openai_compat(
                provider="groq",
                base_url=settings.groq_base_url,
                api_key=settings.groq_api_key,
                model=model,
                prompt=prompt,
                system_instruction=system_instruction,
                temperature=temperature,
                response_schema=response_schema,
                timeout_seconds=timeout_seconds,
            )
        if provider == "openrouter":
            if self._openrouter_caller is not None:
                return self._openrouter_caller(prompt, system_instruction, temperature, response_schema)
            return self._invoke_openai_compat(
                provider="openrouter",
                base_url=settings.openrouter_base_url,
                api_key=settings.openrouter_api_key,
                model=model,
                prompt=prompt,
                system_instruction=system_instruction,
                temperature=temperature,
                response_schema=response_schema,
                timeout_seconds=timeout_seconds,
                extra_headers={"X-Title": "AI Moot Court"},
            )
        if self._secondary_caller is not None:
            return self._secondary_caller(prompt, system_instruction, temperature, response_schema)
        return self._invoke_openai_compat(
            provider="secondary",
            base_url=settings.secondary_llm_base_url,
            api_key=settings.secondary_llm_api_key,
            model=model,
            prompt=prompt,
            system_instruction=system_instruction,
            temperature=temperature,
            response_schema=response_schema,
            timeout_seconds=timeout_seconds,
        )

    def _parse_structured(self, response: Any, response_schema: Type[T]) -> T:
        if isinstance(response, response_schema):
            return response
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, response_schema):
            return parsed
        if isinstance(parsed, dict):
            return response_schema.model_validate(parsed)
        raw_text = _strip_json_fences(_extract_raw_text(response))
        return response_schema.model_validate(json.loads(raw_text))

    def generate_structured(
        self,
        *,
        role: AgentRole,
        prompt: str,
        response_schema: Type[T],
        system_instruction: Optional[str] = None,
        temperature: float = 0.3,
        primary_model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Generate Pydantic-validated output with 1 schema-repair retry and 4-step fallback."""
        est_tokens = estimate_tokens(f"{system_instruction or ''}\n{prompt}")
        chain = self.build_chain(
            role,
            primary_model=primary_model,
            estimated_input_tokens=est_tokens,
        )
        rate_limit_events: List[str] = []
        last_error: Optional[Exception] = None

        for idx, (provider, model) in enumerate(chain):
            if self._is_circuit_open(provider, model):
                logger.info("Skipping LLM %s:%s (circuit breaker open for session).", provider, model)
                rate_limit_events.append(f"{provider}:{model}:CIRCUIT_OPEN")
                continue

            fallback_triggered = idx > 0
            attempt_prompt = prompt

            for repair_attempt in range(2):  # 0 = initial, 1 = automatic schema-repair retry
                try:
                    response = self._call_with_timeout(
                        lambda prov=provider, m=model, p=attempt_prompt: self._invoke_provider(
                            prov,
                            m,
                            p,
                            system_instruction,
                            temperature,
                            response_schema,
                            timeout_seconds=timeout_seconds,
                        ),
                        timeout_seconds=timeout_seconds,
                    )
                except Exception as exc:
                    last_error = exc
                    if is_fallback_worthy_error(exc):
                        self._record_failure(provider, model)
                        limit_type = classify_rate_limit(exc)
                        rate_limit_events.append(f"{provider}:{model}:{limit_type}")
                        logger.warning(
                            "LLM fallback triggered | provider=%s model=%s type=%s err=%s",
                            provider,
                            model,
                            limit_type,
                            exc,
                        )
                        break  # immediately fall back to next provider/model
                    raise

                try:
                    validated = self._parse_structured(response, response_schema)
                    self._record_success(provider, model)
                    return {
                        "data": validated,
                        "model_used": model,
                        "provider_used": provider,
                        "fallback_triggered": fallback_triggered,
                        "rate_limit_events": rate_limit_events,
                    }
                except (ValidationError, json.JSONDecodeError, ValueError) as exc:
                    last_error = exc
                    if repair_attempt == 0:
                        logger.warning(
                            "Schema validation failed on %s/%s; attempting 1 automatic repair retry. Error: %s",
                            provider,
                            model,
                            exc,
                        )
                        raw_bad = _extract_raw_text(response)
                        attempt_prompt = (
                            f"{prompt}\n\n"
                            f"PREVIOUS OUTPUT FAILED VALIDATION:\n{raw_bad}\n\n"
                            f"Validation Error:\n{exc}\n\n"
                            f"Fix the JSON strictly to match the required schema and return JSON only."
                        )
                        continue
                    logger.warning(
                        "Schema repair retry exhausted on %s/%s; falling back to next provider.",
                        provider,
                        model,
                    )

        raise AllLLMProvidersFailedError(
            f"All LLM providers in chain {chain} failed. Last error: {last_error}"
        ) from last_error

    def generate_text(
        self,
        *,
        role: AgentRole,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.4,
        primary_model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        est_tokens = estimate_tokens(f"{system_instruction or ''}\n{prompt}")
        chain = self.build_chain(
            role,
            primary_model=primary_model,
            estimated_input_tokens=est_tokens,
        )
        rate_limit_events: List[str] = []
        last_error: Optional[Exception] = None

        for idx, (provider, model) in enumerate(chain):
            try:
                response = self._call_with_timeout(
                    lambda prov=provider, m=model: self._invoke_provider(
                        prov,
                        m,
                        prompt,
                        system_instruction,
                        temperature,
                        None,
                        timeout_seconds=timeout_seconds,
                    ),
                    timeout_seconds=timeout_seconds,
                )
                return {
                    "data": _extract_raw_text(response),
                    "model_used": model,
                    "provider_used": provider,
                    "fallback_triggered": idx > 0,
                    "rate_limit_events": rate_limit_events,
                }
            except Exception as exc:
                last_error = exc
                if is_fallback_worthy_error(exc):
                    limit_type = classify_rate_limit(exc)
                    rate_limit_events.append(f"{provider}:{model}:{limit_type}")
                    logger.warning(
                        "LLM text fallback triggered | provider=%s model=%s type=%s err=%s",
                        provider,
                        model,
                        limit_type,
                        exc,
                    )
                    continue
                raise

        raise AllLLMProvidersFailedError(
            f"All LLM providers in chain {chain} failed. Last error: {last_error}"
        ) from last_error


llm_router = LLMRouter()
