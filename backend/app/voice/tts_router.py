from __future__ import annotations

import io
import logging
import re
import wave
from typing import Any, Callable, Dict, Iterator, List, Literal, Optional

import httpx
from google.genai import types

from app.config import settings
from app.llm_client import GeminiClientWrapper, llm_client

logger = logging.getLogger(__name__)

VoiceRole = Literal["judge", "advocate"]

# Two distinct voices across every TTS provider
GEMINI_VOICE_MAP: Dict[VoiceRole, str] = {
    "judge": "Charon",   # authoritative, deep, measured
    "advocate": "Orus",  # sharp, formal opposing counsel
}
GEMINI_STYLE_MAP: Dict[VoiceRole, str] = {
    "judge": "calm, authoritative, measured Indian High Court presiding judge",
    "advocate": "sharp, articulate, formal Indian courtroom senior advocate",
}
DEEPGRAM_VOICE_MAP: Dict[VoiceRole, str] = {
    "judge": "aura-orion-en",     # deep authoritative voice
    "advocate": "aura-asteria-en", # crisp formal contrasting voice
}
ELEVENLABS_VOICE_MAP: Dict[VoiceRole, str] = {
    "judge": "pNInz6obpgDQGcFmaJgB",
    "advocate": "ErXwobaYiN019PkySvjV",
}

# Legal abbreviations that should NOT trigger sentence splits
_LEGAL_ABBREV_PATTERN = re.compile(
    r"\b(v|vs|Art|Sec|S|No|Nos|Dr|Mr|Mrs|Ms|Hon|Hon'ble|Rs|Ltd|Pvt|Ors|Anr|Retd|AIR|SCC|Ex|cl|Cl)\.",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?])\s+")


def normalize_legal_text_for_tts(text: str) -> str:
    """Normalize Indian legal terms & case names strictly for TTS audio pronunciation.

    Never alters the displayed transcript text.
    """
    out = text or ""
    # Indian landmark case names
    out = re.sub(r"\bAnuradha\s+Bhasin\b", "Anu-raadha Bhaa-sin", out, flags=re.IGNORECASE)
    out = re.sub(r"\bShreya\s+Singhal\b", "Shrey-aa Sing-hal", out, flags=re.IGNORECASE)
    out = re.sub(r"\bSatyabrata\s+Ghose\b", "Satya-brata Ghosh", out, flags=re.IGNORECASE)
    out = re.sub(r"\bPuttaswamy\b", "Putta-swaami", out, flags=re.IGNORECASE)
    # "Article 19(1)(a)" -> "Article 19, clause 1, sub-clause a"
    out = re.sub(
        r"\bArticle\s+(\d+)\((\d+)\)\(([a-zA-Z0-9]+)\)",
        r"Article \1, clause \2, sub-clause \3",
        out,
        flags=re.IGNORECASE,
    )
    # "Article 19(2)" -> "Article 19, clause 2"
    out = re.sub(
        r"\bArticle\s+(\d+)\((\d+)\)",
        r"Article \1, clause \2",
        out,
        flags=re.IGNORECASE,
    )
    # "Section 69A" -> "Section 69 A"
    out = re.sub(r"\b(Section|Article)\s+(\d+)([A-Z])\b", r"\1 \2 \3", out)
    out = re.sub(r"\bIT\s+Act\b", "I.T. Act", out)
    out = re.sub(r"\bIPC\b", "I.P.C.", out)
    out = re.sub(r"\bBNS\b", "B.N.S.", out)
    out = re.sub(r"\bvs\.?\b", "versus", out, flags=re.IGNORECASE)
    out = re.sub(r"\bv\.\s+", "versus ", out, flags=re.IGNORECASE)
    return out


def split_into_sentences(text: str) -> List[str]:
    """Split courtroom text into oral-ready sentences without breaking legal citations."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []

    sentinel = "\u2024"  # one-dot leader placeholder
    protected = _LEGAL_ABBREV_PATTERN.sub(lambda m: m.group(0).replace(".", sentinel), cleaned)
    # Protect decimals like 19.2 or 4.6 crore
    protected = re.sub(r"(\d)\.(\d)", rf"\1{sentinel}\2", protected)

    parts = [p.replace(sentinel, ".").strip() for p in _SENTENCE_SPLIT_PATTERN.split(protected)]
    return [p for p in parts if p]


def ensure_playable_audio(audio_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    """Wrap raw linear PCM audio (e.g. audio/L16;rate=24000) into a WAV container."""
    lower = (mime_type or "").lower()
    if not ("pcm" in lower or "l16" in lower):
        return audio_bytes, mime_type or "audio/mpeg"

    rate_match = re.search(r"rate=(\d+)", lower)
    sample_rate = int(rate_match.group(1)) if rate_match else 24000

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_bytes)
    return buf.getvalue(), "audio/wav"


class ProviderQuotaExhaustedError(RuntimeError):
    """Raised when a TTS provider returns 401/402/429/quota_exceeded."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _is_circuit_breaker_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code in (401, 402, 429):
        return True
    response = getattr(exc, "response", None)
    if response is not None and getattr(response, "status_code", None) in (401, 402, 429):
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "401",
            "402",
            "429",
            "quota_exceeded",
            "quota exceeded",
            "unauthorized",
            "payment required",
            "resource_exhausted",
        )
    )


class TTSRouter:
    """Resilient TTS provider router with in-memory circuit breaker and sentence chunking.

    Fallback order:
      1. ElevenLabs (skipped if DISABLE_ELEVENLABS=true or key absent or circuit open)
      2. Deepgram Aura TTS (skipped if key absent or circuit open)
      3. Gemini TTS (`gemini-3.8-flash-lite-tts`, explicit `v1beta`, `speech_metadata`)
      4. Zero-fail browser fallback (`fallback_to_browser: True`)
    """

    def __init__(
        self,
        gemini_wrapper: Optional[GeminiClientWrapper] = None,
        elevenlabs_caller: Optional[Callable[[str, VoiceRole], tuple[bytes, str]]] = None,
        deepgram_caller: Optional[Callable[[str, VoiceRole], tuple[bytes, str]]] = None,
        gemini_tts_caller: Optional[Callable[[str, VoiceRole], tuple[bytes, str]]] = None,
    ) -> None:
        self._gemini = gemini_wrapper or llm_client
        self._elevenlabs_caller = elevenlabs_caller
        self._deepgram_caller = deepgram_caller
        self._gemini_tts_caller = gemini_tts_caller

        # Session circuit breaker flags
        self.provider_exhausted: Dict[str, bool] = {
            "elevenlabs": False,
            "deepgram": False,
            "gemini_tts": False,
        }

    def reset_circuit_breakers(self) -> None:
        for key in self.provider_exhausted:
            self.provider_exhausted[key] = False

    def is_exhausted(self, provider: str) -> bool:
        return self.provider_exhausted.get(provider, False)

    def status_snapshot(self) -> Dict[str, Any]:
        return {
            "disable_elevenlabs": settings.disable_elevenlabs,
            "elevenlabs_enabled": settings.has_elevenlabs_key and not self.is_exhausted("elevenlabs"),
            "deepgram_enabled": settings.has_deepgram_key and not self.is_exhausted("deepgram"),
            "gemini_tts_enabled": self._gemini.is_configured and not self.is_exhausted("gemini_tts"),
            "exhausted_providers": [k for k, v in self.provider_exhausted.items() if v],
            "voices": {
                "elevenlabs": ELEVENLABS_VOICE_MAP,
                "deepgram": DEEPGRAM_VOICE_MAP,
                "gemini_tts": GEMINI_VOICE_MAP,
            },
        }

    def _call_elevenlabs(self, text: str, role: VoiceRole) -> tuple[bytes, str]:
        if self._elevenlabs_caller is not None:
            return self._elevenlabs_caller(text, role)

        custom_voice_id = (
            settings.elevenlabs_judge_voice_id.strip()
            if role == "judge"
            else settings.elevenlabs_advocate_voice_id.strip()
        )
        voice_id = custom_voice_id or ELEVENLABS_VOICE_MAP[role]
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {
            "xi-api-key": settings.elevenlabs_api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        payload = {
            "text": text,
            "model_id": "eleven_flash_v2_5",
            "voice_settings": {
                "stability": 0.6,
                "similarity_boost": 0.75,
                "speed": 0.88,
            },
        }
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code in (401, 402, 429):
                raise ProviderQuotaExhaustedError(
                    f"ElevenLabs HTTP {resp.status_code}: {resp.text}",
                    status_code=resp.status_code,
                )
            resp.raise_for_status()
            return resp.content, "audio/mpeg"

    def _call_deepgram(self, text: str, role: VoiceRole) -> tuple[bytes, str]:
        if self._deepgram_caller is not None:
            return self._deepgram_caller(text, role)

        voice_model = DEEPGRAM_VOICE_MAP[role]
        url = f"https://api.deepgram.com/v1/speak?model={voice_model}&speed=0.85"
        headers = {
            "Authorization": f"Token {settings.deepgram_api_key}",
            "Content-Type": "application/json",
        }
        payload = {"text": text}
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code in (401, 402, 429):
                raise ProviderQuotaExhaustedError(
                    f"Deepgram HTTP {resp.status_code}: {resp.text}",
                    status_code=resp.status_code,
                )
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "audio/mpeg").split(";")[0].strip()
            return resp.content, content_type

    def _call_gemini_tts(self, text: str, role: VoiceRole) -> tuple[bytes, str]:
        if self._gemini_tts_caller is not None:
            return self._gemini_tts_caller(text, role)

        # Explicitly use v1beta client for gemini-3.8-flash-lite-tts
        client = self._gemini.get_tts_client()
        voice_name = GEMINI_VOICE_MAP[role]
        style_direction = GEMINI_STYLE_MAP[role]

        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
        )
        # Pass turn-level voice/style direction strictly inside speech_metadata (never inline in transcript)
        content = types.Content(
            role="user",
            parts=[
                types.Part(
                    text=text,
                    speech_metadata=types.SpeechMetadata(style=style_direction),
                )
            ],
        )
        response = client.models.generate_content(
            model=settings.tts_model,
            contents=content,
            config=config,
        )
        for candidate in getattr(response, "candidates", []) or []:
            for part in getattr(getattr(candidate, "content", None), "parts", []) or []:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    raw_mime = getattr(inline, "mime_type", "audio/wav") or "audio/wav"
                    return ensure_playable_audio(inline.data, raw_mime)
        raise RuntimeError("Gemini TTS returned no audio bytes.")

    def synthesize(self, text: str, role: VoiceRole = "judge") -> Dict[str, Any]:
        """Synthesize speech via the fallback chain with zero-retry circuit breakers."""
        if not text.strip():
            return {
                "audio_bytes": None,
                "content_type": "text/plain",
                "provider_used": "none",
                "fallback_to_browser": True,
            }

        spoken_text = normalize_legal_text_for_tts(text)

        providers = [
            (
                "elevenlabs",
                (settings.has_elevenlabs_key or self._elevenlabs_caller is not None)
                and not settings.disable_elevenlabs,
                self._call_elevenlabs,
            ),
            (
                "deepgram",
                settings.has_deepgram_key or self._deepgram_caller is not None,
                self._call_deepgram,
            ),
            (
                "gemini_tts",
                self._gemini.is_configured or self._gemini_tts_caller is not None,
                self._call_gemini_tts,
            ),
        ]

        for name, enabled, caller in providers:
            if not enabled:
                continue
            if self.provider_exhausted.get(name, False):
                logger.info("Skipping TTS provider=%s (circuit breaker open for session).", name)
                continue
            try:
                audio_bytes, content_type = caller(spoken_text, role)
                if not audio_bytes:
                    raise RuntimeError(f"TTS provider={name} returned empty audio bytes.")
                return {
                    "audio_bytes": audio_bytes,
                    "content_type": content_type,
                    "provider_used": name,
                    "fallback_to_browser": False,
                }
            except Exception as exc:
                if _is_circuit_breaker_error(exc):
                    self.provider_exhausted[name] = True
                    logger.warning(
                        "TTS circuit breaker TRIPPED for provider=%s (marked exhausted_for_session=True). Err: %s",
                        name,
                        exc,
                    )
                else:
                    logger.warning("TTS provider=%s failed; trying next fallback. Err: %s", name, exc)

        # Zero-fail fallback for frontend window.speechSynthesis
        return {
            "audio_bytes": None,
            "content_type": "application/json",
            "provider_used": "browser",
            "fallback_to_browser": True,
        }

    def synthesize_sentences(self, text: str, role: VoiceRole = "judge") -> Iterator[Dict[str, Any]]:
        """Yield sentence-chunked TTS outputs to minimize first-audio latency."""
        sentences = split_into_sentences(text)
        total = len(sentences)
        for idx, sentence in enumerate(sentences):
            result = self.synthesize(sentence, role=role)
            yield {
                "sentence_index": idx,
                "total_sentences": total,
                "text": sentence,
                **result,
            }


tts_router = TTSRouter()
