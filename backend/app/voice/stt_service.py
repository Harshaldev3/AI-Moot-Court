from __future__ import annotations

import asyncio
import io
import logging
import time
import wave
from typing import Any, Awaitable, Callable, Dict, List, Optional

import httpx
from google.genai import types

from app.config import settings
from app.llm_client import GeminiClientWrapper, llm_client
from app.models.case import MootCase

logger = logging.getLogger(__name__)

USER_FRIENDLY_STT_ERROR = (
    "We couldn't capture your submission clearly. Please try again or switch to Text mode."
)

# Core Indian courtroom terms ONLY — never include isolated first names like "Shreya" or "Aarav"
CORE_COURTROOM_KEYTERMS: List[str] = [
    "petitioner",
    "respondent",
    "Your Lordship",
    "Article 19",
    "Section 69A",
    "Shreya Singhal",
    "Section 56",
    "Section 73",
]


def build_case_vocabulary(case: Optional[MootCase]) -> List[str]:
    """Collect core Indian courtroom/case legal phrases (no isolated first names)."""
    terms: List[str] = list(CORE_COURTROOM_KEYTERMS)

    if case is not None:
        # Only add multi-word statutory/precedent citations and legal doctrines from the case
        for src in case.legal_sources:
            citation = (src.citation or "").strip()
            # Skip bare single-word names; keep e.g. "Article 19(1)(a)", "Shreya Singhal v. Union of India"
            if citation and (" " in citation or any(ch.isdigit() for ch in citation)):
                terms.append(citation)
        for term in case.custom_vocabulary:
            cleaned = (term or "").strip()
            # Exclude bare single-word personal names (capitalized single alpha word without digits/section keywords)
            if not cleaned:
                continue
            if len(cleaned.split()) == 1 and cleaned[0].isupper() and not any(ch.isdigit() for ch in cleaned):
                if cleaned.lower() not in {"petitioner", "respondent", "proportionality", "incitement"}:
                    continue
            terms.append(cleaned)

    seen: set[str] = set()
    result: List[str] = []
    for raw in terms:
        cleaned = (raw or "").strip()
        if not cleaned or len(cleaned) > 48:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
        if len(result) >= 24:
            break
    return result


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
    """Wrap raw 16-bit little-endian mono PCM bytes into a valid RIFF/WAV container."""
    if pcm_bytes[:4] == b"RIFF":
        return pcm_bytes
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _is_rate_limit_or_auth_error(exc: Exception) -> bool:
    code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if code in (401, 402, 429):
        return True
    msg = str(exc).lower()
    return any(t in msg for t in ("401", "402", "429", "resource_exhausted", "quota"))


def _format_exc(exc: Exception) -> str:
    msg = str(exc).strip()
    return msg if msg else repr(exc)


class STTService:
    """Low-latency Indian-English Push-to-Talk STT service with fallback chain.

    Chain (when DEEPGRAM_API_KEY is configured):
      1. Primary: Deepgram REST (`nova-3`, `language=en-IN`, 4s timeout, WAV upload w/ core legal `keyterm`s;
         falls back immediately to `nova-2` if `nova-3` errors)
      2. Fallback 1: Gemini multimodal audio (`gemini-3.8-flash` WAV upload)
      3. Fallback 2: `gemini-transcribe-live-1` (Live API v1beta WebSocket, only if configured & prior fail)
    """

    def __init__(
        self,
        gemini_wrapper: Optional[GeminiClientWrapper] = None,
        gemini_live_fn: Optional[
            Callable[[bytes, List[str], Optional[Callable[[str], Awaitable[None]]]], Awaitable[str]]
        ] = None,
        deepgram_fn: Optional[Callable[[bytes, List[str]], Awaitable[str]]] = None,
        gemini_unary_fn: Optional[Callable[[bytes, List[str]], Awaitable[str]]] = None,
    ) -> None:
        self._gemini = gemini_wrapper or llm_client
        self._gemini_live_fn = gemini_live_fn
        self._deepgram_fn = deepgram_fn
        self._gemini_unary_fn = gemini_unary_fn

    def status_snapshot(self) -> Dict[str, Any]:
        primary = "deepgram:nova-3" if settings.has_deepgram_key else settings.stt_fallback_model
        return {
            "primary_model": primary,
            "fallback_model": settings.stt_fallback_model,
            "language": "en-IN",
            "gemini_stt_enabled": self._gemini.is_configured,
            "deepgram_stt_enabled": settings.has_deepgram_key,
        }

    async def _transcribe_deepgram(
        self,
        pcm_bytes: bytes,
        custom_vocabulary: List[str],
    ) -> str:
        if self._deepgram_fn is not None:
            return await self._deepgram_fn(pcm_bytes, custom_vocabulary)

        if not settings.has_deepgram_key:
            raise RuntimeError("DEEPGRAM_API_KEY is not configured.")

        wav_bytes = pcm16_to_wav(pcm_bytes, sample_rate=16000, channels=1)

        # Restrict keyterms strictly to core legal terms (no isolated first names)
        safe_keyterms = list(CORE_COURTROOM_KEYTERMS)
        for term in custom_vocabulary:
            if term not in safe_keyterms and len(term.split()) >= 2 and len(term) <= 32:
                safe_keyterms.append(term)
            if len(safe_keyterms) >= 16:
                break

        # IMPORTANT: omit `encoding` and `sample_rate` when sending Content-Type: audio/wav
        attempts = [
            (
                "nova-3",
                [
                    ("model", "nova-3"),
                    ("language", "en-IN"),
                    ("smart_format", "true"),
                    ("punctuate", "true"),
                    *[("keyterm", term) for term in safe_keyterms],
                ],
            ),
            (
                "nova-2",
                [
                    ("model", "nova-2"),
                    ("language", "en-IN"),
                    ("smart_format", "true"),
                ],
            ),
        ]

        headers = {
            "Authorization": f"Token {settings.deepgram_api_key}",
            "Content-Type": "audio/wav",
        }
        last_err = "empty transcript"
        async with httpx.AsyncClient(timeout=4.0) as client:
            for model_name, params in attempts:
                try:
                    resp = await client.post(
                        "https://api.deepgram.com/v1/listen",
                        params=params,
                        headers=headers,
                        content=wav_bytes,
                    )
                except httpx.TimeoutException as exc:
                    last_err = f"{model_name} timeout (>4s): {exc}"
                    logger.warning("Deepgram %s timed out after 4s.", model_name)
                    continue

                if resp.status_code in (401, 402, 429):
                    raise RuntimeError(f"Deepgram STT HTTP {resp.status_code}: {resp.text}")
                if resp.status_code >= 400:
                    last_err = f"{model_name} HTTP {resp.status_code}: {resp.text}"
                    logger.warning("Deepgram %s returned HTTP %s; trying next.", model_name, resp.status_code)
                    continue

                body = resp.json()
                transcript = (
                    body.get("results", {})
                    .get("channels", [{}])[0]
                    .get("alternatives", [{}])[0]
                    .get("transcript", "")
                    .strip()
                )
                if transcript:
                    return transcript
                last_err = f"{model_name} returned empty transcript"
                logger.warning("Deepgram %s returned empty transcript.", model_name)

        raise RuntimeError(f"Deepgram STT failed: {last_err}")

    async def _transcribe_gemini_unary(
        self,
        pcm_bytes: bytes,
        custom_vocabulary: List[str],
    ) -> str:
        if self._gemini_unary_fn is not None:
            return await self._gemini_unary_fn(pcm_bytes, custom_vocabulary)

        wav_bytes = pcm16_to_wav(pcm_bytes, sample_rate=16000, channels=1)
        client = self._gemini.get_client()
        vocab_hint = ", ".join(CORE_COURTROOM_KEYTERMS)
        prompt = (
            "Transcribe this Indian-English courtroom oral submission strictly verbatim. "
            "Preserve any personal names exactly as spoken (do NOT replace a speaker's name with a case name). "
            f"Legal terms that may appear: {vocab_hint}. Return ONLY the spoken transcript."
        )
        model = settings.stt_fallback_model
        if not model or "transcribe" in model.lower():
            model = settings.advocate_model

        def _run() -> str:
            response = client.models.generate_content(
                model=model,
                contents=[
                    prompt,
                    types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                ],
            )
            return (getattr(response, "text", "") or "").strip()

        text = await asyncio.wait_for(asyncio.to_thread(_run), timeout=8.0)
        if not text:
            raise RuntimeError("Gemini multimodal audio transcription returned empty text.")
        return text

    async def _transcribe_gemini_live(
        self,
        pcm_bytes: bytes,
        custom_vocabulary: List[str],
        on_partial: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> str:
        if self._gemini_live_fn is not None:
            return await self._gemini_live_fn(pcm_bytes, custom_vocabulary, on_partial)

        client = self._gemini.get_tts_client()  # v1beta client
        live_config = types.LiveConnectConfig(
            response_modalities=["TEXT"],
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(
                language_codes=["en-IN", "en"],
                custom_vocabulary=list(CORE_COURTROOM_KEYTERMS),
            ),
        )

        raw_pcm = pcm_bytes[44:] if pcm_bytes[:4] == b"RIFF" and len(pcm_bytes) > 44 else pcm_bytes

        transcript_parts: List[str] = []
        async with client.aio.live.connect(model=settings.stt_model, config=live_config) as session:
            await session.send_realtime_input(activity_start=types.ActivityStart())
            chunk_size = 3200
            for offset in range(0, len(raw_pcm), chunk_size):
                chunk = raw_pcm[offset : offset + chunk_size]
                await session.send_realtime_input(
                    audio=types.Blob(data=chunk, mime_type="audio/pcm;rate=16000")
                )
            await session.send_realtime_input(activity_end=types.ActivityEnd())
            await session.send_realtime_input(audio_stream_end=True)

            async def _collect() -> None:
                async for msg in session.receive():
                    server_content = getattr(msg, "server_content", None)
                    if server_content is None:
                        continue
                    in_tx = getattr(server_content, "input_transcription", None)
                    if in_tx and getattr(in_tx, "text", None):
                        piece = in_tx.text.strip()
                        if piece:
                            transcript_parts.append(piece)
                            if on_partial is not None:
                                await on_partial(" ".join(transcript_parts))
                    if getattr(server_content, "turn_complete", False):
                        break

            await asyncio.wait_for(_collect(), timeout=6.0)

        final_text = " ".join(transcript_parts).strip()
        if not final_text:
            raise RuntimeError("Gemini Live STT returned an empty transcript.")
        return final_text

    async def transcribe_utterance(
        self,
        pcm_bytes: bytes,
        *,
        case: Optional[MootCase] = None,
        custom_vocabulary: Optional[List[str]] = None,
        on_partial: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        """Transcribe a push-to-talk utterance (Deepgram nova-3 en-IN primary -> Gemini Flash WAV)."""
        t0 = time.perf_counter()
        if not pcm_bytes or len(pcm_bytes) < 64:
            return {
                "transcript": "",
                "provider_used": "none",
                "fallback_triggered": False,
                "stt_ms": 0,
                "errors": ["Audio buffer too short or empty"],
            }

        vocab = custom_vocabulary if custom_vocabulary is not None else build_case_vocabulary(case)
        errors: List[str] = []

        # Deepgram is primary whenever configured; Gemini Flash WAV is Fallback 1.
        chain: List[tuple[str, bool, Callable[[], Awaitable[str]]]] = [
            (
                "deepgram_stt",
                settings.has_deepgram_key or self._deepgram_fn is not None,
                lambda: self._transcribe_deepgram(pcm_bytes, vocab),
            ),
            (
                "gemini_unary_stt",
                self._gemini.is_configured or self._gemini_unary_fn is not None,
                lambda: self._transcribe_gemini_unary(pcm_bytes, vocab),
            ),
        ]
        # Allow explicitly injected gemini_live_fn (e.g. unit test mocks) without adding Live WS delay in prod
        if self._gemini_live_fn is not None:
            chain.insert(
                0,
                (
                    "gemini_live_stt",
                    True,
                    lambda: self._transcribe_gemini_live(pcm_bytes, vocab, on_partial=on_partial),
                ),
            )

        for idx, (provider_name, enabled, runner) in enumerate(chain):
            if not enabled:
                continue
            try:
                transcript = await runner()
                stt_ms = int((time.perf_counter() - t0) * 1000)
                return {
                    "transcript": transcript,
                    "provider_used": provider_name,
                    "fallback_triggered": idx > 0 or len(errors) > 0,
                    "vocabulary_count": len(vocab),
                    "stt_ms": stt_ms,
                    "errors": errors,
                }
            except Exception as exc:
                tag = "RATE_LIMIT" if _is_rate_limit_or_auth_error(exc) else "ERROR"
                detail = _format_exc(exc)
                errors.append(f"{provider_name}:{tag}:{detail}")
                logger.warning(
                    "STT provider=%s failed (%s); falling back. Err: %s",
                    provider_name,
                    tag,
                    detail,
                )

        raise RuntimeError(f"All STT providers failed: {errors}")


stt_service = STTService()
