from __future__ import annotations

import asyncio
import base64
import json
import tempfile
from pathlib import Path
from typing import List, Optional, Type

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

import app.api.hearings as hearings_module
from app.agents.advocate_agent import AdvocateAgent, AdvocateTurn
from app.agents.judge_agent import JudgeAgent, JudgeDecision
from app.config import settings
from app.core.llm_router import LLMRouter
from app.courtroom.session_store import SessionStore
from app.legal_research.case_loader import case_loader
from app.main import app
from app.voice.precache_fillers import JUDGE_FILLER_CLIPS
from app.voice.stt_service import STTService, build_case_vocabulary, pcm16_to_wav
from app.voice.tts_router import (
    ProviderQuotaExhaustedError,
    TTSRouter,
    split_into_sentences,
    tts_router,
)


def test_sentence_splitter_preserves_indian_legal_abbreviations() -> None:
    text = (
        "May it please Your Lordships. Under Art. 19(1)(a) and Sec. 69A, as held in "
        "Shreya Singhal v. Union of India, the Rs. 1,800 crore tender order fails proportionality! "
        "We pray for relief."
    )
    chunks = split_into_sentences(text)
    assert len(chunks) == 3
    assert "Art. 19(1)(a)" in chunks[1]
    assert "Shreya Singhal v. Union of India" in chunks[1]
    assert "Rs. 1,800 crore" in chunks[1]
    assert chunks[2] == "We pray for relief."


def test_stt_custom_vocabulary_and_fallback_chain() -> None:
    case = case_loader.get_case("const-art19-digital-speech")
    assert case is not None
    vocab = build_case_vocabulary(case)
    assert any("Shreya Singhal" in term for term in vocab)
    assert any("69A" in term for term in vocab)
    assert any("19(1)(a)" in term for term in vocab)

    attempts: List[str] = []

    async def fail_gemini_live(pcm, v, on_partial):
        attempts.append("gemini_live_stt")
        raise RuntimeError("429 RESOURCE_EXHAUSTED on gemini-transcribe-live-1")

    async def ok_deepgram(pcm, v):
        attempts.append("deepgram_stt")
        assert len(v) > 0
        return "Under Section 69A and Shreya Singhal, the order is void."

    async def ok_gemini_unary(pcm, v):
        attempts.append("gemini_unary_stt")
        return "Fallback unary transcript."

    stt = STTService(
        gemini_live_fn=fail_gemini_live,
        deepgram_fn=ok_deepgram,
        gemini_unary_fn=ok_gemini_unary,
    )

    res1 = asyncio.run(stt.transcribe_utterance(b"\x00\x01" * 160, case=case))
    assert res1["provider_used"] == "deepgram_stt"
    assert res1["fallback_triggered"] is True
    assert attempts == ["gemini_live_stt", "deepgram_stt"]

    # Now fail Deepgram too -> falls back to gemini-transcribe-1 (unary)
    async def fail_deepgram(pcm, v):
        attempts.append("deepgram_stt")
        raise RuntimeError("Deepgram HTTP 429 quota exceeded")

    stt._deepgram_fn = fail_deepgram
    attempts.clear()
    res2 = asyncio.run(stt.transcribe_utterance(b"\x00\x01" * 160, case=case))
    assert res2["provider_used"] == "gemini_unary_stt"
    assert res2["fallback_triggered"] is True
    assert attempts == ["gemini_live_stt", "deepgram_stt", "gemini_unary_stt"]

    wav = pcm16_to_wav(b"\x00\x00" * 160, sample_rate=16000)
    assert wav[:4] == b"RIFF"


def test_tts_respects_disable_elevenlabs_and_circuit_breaker(monkeypatch) -> None:
    monkeypatch.setattr(settings, "disable_elevenlabs", True)
    called: List[str] = []

    def el_should_not_run(text, role):
        called.append("elevenlabs")
        return b"el", "audio/mpeg"

    def dg_ok(text, role):
        called.append("deepgram")
        return b"dg-audio", "audio/mpeg"

    def gemini_ok(text, role):
        called.append("gemini_tts")
        return b"gem-audio", "audio/wav"

    router = TTSRouter(
        elevenlabs_caller=el_should_not_run,
        deepgram_caller=dg_ok,
        gemini_tts_caller=gemini_ok,
    )
    out = router.synthesize("Order in the court.", role="judge")
    assert out["provider_used"] == "deepgram"
    assert "elevenlabs" not in called

    # Trip Deepgram circuit breaker -> skips straight to Gemini TTS on next call
    def dg_402(text, role):
        called.append("deepgram_fail")
        raise ProviderQuotaExhaustedError("HTTP 402 quota_exceeded", status_code=402)

    router._deepgram_caller = dg_402
    out2 = router.synthesize("Proceed, Counsel.", role="judge")
    assert out2["provider_used"] == "gemini_tts"
    assert router.is_exhausted("deepgram") is True

    called.clear()
    out3 = router.synthesize("Next submission.", role="advocate")
    assert out3["provider_used"] == "gemini_tts"
    assert called == ["gemini_tts"]


def test_audio_ws_yield_floor_pipeline(monkeypatch) -> None:
    def fake_llm(
        model: str,
        prompt: str,
        system: Optional[str],
        temp: float,
        schema: Optional[Type[BaseModel]],
    ):
        if schema is AdvocateTurn:
            return json.dumps(
                {
                    "internal_reasoning": "Respond clearly.",
                    "central_counterclaim": "Order meets Article 19(2).",
                    "cited_sources": ["Article 19(2)"],
                    "spoken_argument": "May it please Your Lordships. The order satisfies Article 19(2).",
                }
            )
        return json.dumps(
            {
                "intervention_type": "PROCEED",
                "flagged_citations": [],
                "needs_followup": False,
                "spoken_response": "Proceed, Counsel.",
            }
        )

    mock_router = LLMRouter(gemini_caller=fake_llm, timeout_seconds=5.0)

    async def fake_stt_live(pcm, vocab, on_partial):
        assert len(pcm) > 0
        if on_partial is not None:
            await on_partial("May it please")
        return "May it please Your Lordships, we challenge the order under Article 19(1)(a)."

    mock_stt = STTService(gemini_live_fn=fake_stt_live)
    mock_tts = TTSRouter(
        deepgram_caller=lambda text, role: (b"FAKEAUDIO", "audio/mpeg"),
    )
    monkeypatch.setattr(settings, "disable_elevenlabs", True)

    with tempfile.TemporaryDirectory() as tmp:
        test_store = SessionStore(db_path=str(Path(tmp) / "audio_ws.db"))
        monkeypatch.setattr(hearings_module, "session_store", test_store)
        monkeypatch.setattr(hearings_module, "judge_agent", JudgeAgent(router=mock_router))
        monkeypatch.setattr(hearings_module, "advocate_agent", AdvocateAgent(router=mock_router))
        monkeypatch.setattr(hearings_module, "stt_service", mock_stt)
        monkeypatch.setattr(hearings_module, "tts_router", mock_tts)

        client = TestClient(app)
        start = client.post(
            "/hearings/start",
            json={"case_id": "const-art19-digital-speech", "human_side": "petitioner"},
        )
        sid = start.json()["session_id"]

        with client.websocket_connect(f"/hearings/{sid}/audio-ws") as ws:
            sync = ws.receive_json()
            assert sync["type"] == "state_sync"
            assert "filler_clips" in sync

            ws.send_json({"type": "take_floor"})
            assert ws.receive_json()["type"] == "floor_taken"

            pcm_b64 = base64.b64encode(b"\x01\x02" * 320).decode("ascii")
            ws.send_json({"type": "audio_chunk", "data": pcm_b64})
            ws.send_json({"type": "yield_floor"})

            events = []
            for _ in range(20):
                evt = ws.receive_json()
                events.append(evt)
                if evt["type"] == "provider_status":
                    break

            types_seen = {e["type"] for e in events}
            assert "floor_yielded" in types_seen
            assert "partial_transcript" in types_seen
            assert "final_transcript" in types_seen
            assert "turn_update" in types_seen
            assert "stage_change" in types_seen
            assert "audio_chunk" in types_seen
            assert "provider_status" in types_seen

            audio_events = [e for e in events if e["type"] == "audio_chunk"]
            assert len(audio_events) == 2  # 2 sentences in Advocate opening
            assert audio_events[0]["audio_base64"] is not None
            assert audio_events[0]["provider_used"] == "deepgram"


def test_cached_judge_filler_clips_exist_and_served() -> None:
    cache_dir = Path(settings.audio_cache_dir)
    client = TestClient(app)

    for filename in JUDGE_FILLER_CLIPS:
        path = cache_dir / filename
        assert path.exists(), f"Missing cached filler clip: {path}"
        assert path.stat().st_size > 1000, f"Filler clip suspiciously small: {path}"

        resp = client.get(f"/static/audio_cache/{filename}")
        assert resp.status_code == 200
        assert len(resp.content) > 1000

    fillers_resp = client.get("/api/voice/fillers")
    assert fillers_resp.status_code == 200
    assert len(fillers_resp.json()["fillers"]) == 5


@pytest.mark.skipif(
    not (settings.has_deepgram_key or settings.has_gemini_key),
    reason="Neither DEEPGRAM_API_KEY nor GEMINI_API_KEY configured.",
)
def test_live_audio_tts_smoke_test() -> None:
    # Enforce preserving ElevenLabs quota during automated tests
    assert settings.disable_elevenlabs is True

    tts_router.reset_circuit_breakers()
    judge_audio = tts_router.synthesize("Please cite your authority, Counsel.", role="judge")
    assert judge_audio["provider_used"] != "elevenlabs"
    assert judge_audio["fallback_to_browser"] is False
    assert judge_audio["audio_bytes"] is not None and len(judge_audio["audio_bytes"]) > 1000

    advocate_audio = tts_router.synthesize("My Lords, we rely on Article 19(2).", role="advocate")
    assert advocate_audio["provider_used"] != "elevenlabs"
    assert advocate_audio["fallback_to_browser"] is False
    assert advocate_audio["audio_bytes"] is not None and len(advocate_audio["audio_bytes"]) > 1000
