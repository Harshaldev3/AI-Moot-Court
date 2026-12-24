from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Type

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

import app.api.hearings as hearings_module
from app.agents.advocate_agent import AdvocateAgent, AdvocateTurn
from app.agents.judge_agent import JudgeAgent, JudgeDecision
from app.config import settings
from app.core.llm_router import LLMRouter
from app.courtroom.session_store import SessionStore
from app.courtroom.state_machine import (
    HearingSession,
    HearingStage,
    HearingStateMachine,
    InvalidTurnOrderError,
    STAGE_ORDER,
    opposite_side,
)
from app.legal_research.case_loader import case_loader
from app.main import app
from app.voice.tts_router import ProviderQuotaExhaustedError, TTSRouter


def _make_mock_router(captured_judge_prompts: Optional[List[str]] = None) -> LLMRouter:
    def fake_gemini(
        model: str,
        prompt: str,
        system_instruction: Optional[str],
        temperature: float,
        response_schema: Optional[Type[BaseModel]],
    ) -> Any:
        if response_schema is JudgeDecision:
            if captured_judge_prompts is not None:
                captured_judge_prompts.append(prompt)
            has_alert = "CITATION VERIFIER ALERT" in prompt
            return json.dumps(
                {
                    "intervention_type": "LEGAL_AUTHORITY" if has_alert else "HYPOTHETICAL",
                    "flagged_citations": [],
                    "needs_followup": False,
                    "spoken_response": (
                        "Counsel, the authority you cited cannot be verified. Kindly clarify."
                        if has_alert
                        else "Counsel, how does your test apply to an urgent public utility threat?"
                    ),
                }
            )
        if response_schema is AdvocateTurn:
            return json.dumps(
                {
                    "internal_reasoning": "Address the opposing counsel using verified precedent.",
                    "central_counterclaim": "The restriction satisfies proportionality under Article 19(2).",
                    "cited_sources": ["Article 19(2)", "Shreya Singhal v. Union of India, (2015) 5 SCC 1"],
                    "spoken_argument": "May it please Your Lordships, the order is narrowly tailored under Article 19(2).",
                }
            )
        return "Mock response"

    return LLMRouter(gemini_caller=fake_gemini, timeout_seconds=5.0)


def test_side_assignment_locks_opposite_side(monkeypatch) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        test_store = SessionStore(db_path=str(Path(tmp) / "test.db"))
        monkeypatch.setattr(hearings_module, "session_store", test_store)
        client = TestClient(app)

        r1 = client.post(
            "/hearings/start",
            json={"case_id": "const-art19-digital-speech", "human_side": "petitioner"},
        )
        assert r1.status_code == 200
        assert r1.json()["state"]["human_side"] == "petitioner"
        assert r1.json()["state"]["ai_side"] == "respondent"

        r2 = client.post(
            "/hearings/start",
            json={"case_id": "contract-ica-force-majeure", "human_side": "respondent"},
        )
        assert r2.status_code == 200
        assert r2.json()["state"]["human_side"] == "respondent"
        assert r2.json()["state"]["ai_side"] == "petitioner"


def test_state_machine_determinism_and_interruption_caps() -> None:
    session = HearingSession(
        session_id="sess-det-1",
        case_id="const-art19-digital-speech",
        human_side="petitioner",
        ai_side=opposite_side("petitioner"),
    )

    # Full linear stage order verification
    seen = [session.current_stage]
    while not session.is_completed:
        seen.append(HearingStateMachine.advance_stage(session))
    assert seen == STAGE_ORDER

    # Out-of-order rejection
    s2 = HearingSession(
        session_id="sess-det-2",
        case_id="const-art19-digital-speech",
        human_side="petitioner",
        ai_side="respondent",
    )
    with pytest.raises(InvalidTurnOrderError):
        HearingStateMachine.assert_stage_allows_speaker(s2, "ai_advocate")

    # Max interruptions per stage = 1
    assert HearingStateMachine.can_judge_interrupt(s2, HearingStage.JUDICIAL_QUESTION_HUMAN) is True
    HearingStateMachine.record_judge_interruption(s2, HearingStage.JUDICIAL_QUESTION_HUMAN)
    assert HearingStateMachine.can_judge_interrupt(s2, HearingStage.JUDICIAL_QUESTION_HUMAN) is False
    with pytest.raises(InvalidTurnOrderError):
        HearingStateMachine.record_judge_interruption(s2, HearingStage.JUDICIAL_QUESTION_HUMAN)

    # Max followup depth = 1
    assert HearingStateMachine.can_judge_followup(s2, HearingStage.JUDICIAL_QUESTION_HUMAN) is True
    HearingStateMachine.record_judge_followup(s2, HearingStage.JUDICIAL_QUESTION_HUMAN)
    assert HearingStateMachine.can_judge_followup(s2, HearingStage.JUDICIAL_QUESTION_HUMAN) is False


def test_llm_router_fallback_on_429_and_schema_repair() -> None:
    attempts: List[str] = []

    def fake_429_then_fallback(model: str, prompt: str, system: Optional[str], temp: float, schema):
        attempts.append(model)
        if model == settings.judge_model:
            raise RuntimeError("429 RESOURCE_EXHAUSTED: RPM quota exceeded")
        return json.dumps(
            {
                "intervention_type": "CLARIFICATION",
                "flagged_citations": [],
                "needs_followup": False,
                "spoken_response": "Please clarify your prayer, Counsel.",
            }
        )

    router = LLMRouter(gemini_caller=fake_429_then_fallback, timeout_seconds=5.0)
    res = router.generate_structured(
        role="judge",
        prompt="Evaluate this turn.",
        response_schema=JudgeDecision,
    )
    assert res["model_used"] == settings.fallback_model
    assert res["fallback_triggered"] is True
    assert res["data"].intervention_type == "CLARIFICATION"
    assert attempts == [settings.judge_model, settings.fallback_model]
    assert any("RPM" in e for e in res["rate_limit_events"])

    # Automatic 1-time schema repair retry before succeeding on same model
    repair_calls = {"count": 0}

    def fake_bad_json_once(model: str, prompt: str, system: Optional[str], temp: float, schema):
        repair_calls["count"] += 1
        if repair_calls["count"] == 1:
            return '{"intervention_type": "INVALID_ENUM", "spoken_response": 123}'
        return json.dumps(
            {
                "intervention_type": "PROCEED",
                "flagged_citations": [],
                "needs_followup": False,
                "spoken_response": "Proceed, Counsel.",
            }
        )

    repair_router = LLMRouter(gemini_caller=fake_bad_json_once, timeout_seconds=5.0)
    repaired = repair_router.generate_structured(
        role="judge",
        prompt="Check schema repair.",
        response_schema=JudgeDecision,
    )
    assert repair_calls["count"] == 2
    assert repaired["fallback_triggered"] is False
    assert repaired["data"].intervention_type == "PROCEED"


def test_tts_router_circuit_breaker_chain(monkeypatch) -> None:
    # Override .env dev toggle for this mocked unit test only (no real API calls)
    monkeypatch.setattr(settings, "disable_elevenlabs", False)
    calls: Dict[str, int] = {"elevenlabs": 0, "deepgram": 0, "gemini_tts": 0}

    def fail_elevenlabs(text: str, role):
        calls["elevenlabs"] += 1
        raise ProviderQuotaExhaustedError("HTTP 402 quota_exceeded", status_code=402)

    def ok_deepgram(text: str, role):
        calls["deepgram"] += 1
        return b"deepgram-audio", "audio/mpeg"

    def ok_gemini(text: str, role):
        calls["gemini_tts"] += 1
        return b"gemini-audio", "audio/wav"

    tts = TTSRouter(
        elevenlabs_caller=fail_elevenlabs,
        deepgram_caller=ok_deepgram,
        gemini_tts_caller=ok_gemini,
    )

    # First call trips ElevenLabs circuit breaker and falls back to Deepgram
    r1 = tts.synthesize("Proceed, Counsel.", role="judge")
    assert r1["provider_used"] == "deepgram"
    assert r1["fallback_to_browser"] is False
    assert r1["audio_bytes"] == b"deepgram-audio"
    assert tts.is_exhausted("elevenlabs") is True
    assert calls["elevenlabs"] == 1

    # Second call skips ElevenLabs immediately (zero retry)
    r2 = tts.synthesize("Thank you, Counsel.", role="judge")
    assert r2["provider_used"] == "deepgram"
    assert calls["elevenlabs"] == 1
    assert calls["deepgram"] == 2

    # Now fail Deepgram -> falls back to Gemini TTS
    def fail_deepgram(text: str, role):
        calls["deepgram"] += 1
        raise ProviderQuotaExhaustedError("HTTP 429 quota_exceeded", status_code=429)

    tts._deepgram_caller = fail_deepgram
    r3 = tts.synthesize("State your authority.", role="judge")
    assert r3["provider_used"] == "gemini_tts"
    assert r3["fallback_to_browser"] is False
    assert tts.is_exhausted("deepgram") is True

    # Now fail Gemini TTS -> zero-fail fallback_to_browser: True
    def fail_gemini(text: str, role):
        calls["gemini_tts"] += 1
        raise ProviderQuotaExhaustedError("HTTP 429 quota_exceeded", status_code=429)

    tts._gemini_tts_caller = fail_gemini
    r4 = tts.synthesize("Hearing concluded.", role="judge")
    assert r4["provider_used"] == "browser"
    assert r4["fallback_to_browser"] is True
    assert r4["audio_bytes"] is None


def test_full_end_to_end_mocked_hearing_and_citation_flagging(monkeypatch) -> None:
    captured_judge_prompts: List[str] = []
    mock_router = _make_mock_router(captured_judge_prompts)

    with tempfile.TemporaryDirectory() as tmp:
        test_store = SessionStore(db_path=str(Path(tmp) / "hearing.db"))
        monkeypatch.setattr(hearings_module, "session_store", test_store)
        monkeypatch.setattr(hearings_module, "judge_agent", JudgeAgent(router=mock_router))
        monkeypatch.setattr(hearings_module, "advocate_agent", AdvocateAgent(router=mock_router))

        client = TestClient(app)
        start = client.post(
            "/hearings/start",
            json={
                "case_id": "const-art19-digital-speech",
                "human_side": "petitioner",
                "prep_brief": {
                    "core_claim": "SECRET_PREP_NOTE_DO_NOT_LEAK",
                    "cited_provisions": "Article 19(1)(a)",
                    "anticipated_counterargument": "Public order nexus",
                },
            },
        )
        assert start.status_code == 200
        sid = start.json()["session_id"]
        assert "prep_brief" not in start.json()["state"]

        # 1. OPENING_HUMAN -> triggers OPENING_AI -> MAIN_HUMAN
        t1 = client.post(f"/hearings/{sid}/turn", json={"text": "Opening statement under Article 19(1)(a)."})
        assert t1.status_code == 200
        assert t1.json()["state"]["current_stage"] == HearingStage.MAIN_HUMAN.value

        # 2. MAIN_HUMAN with FAKE citation -> triggers JUDICIAL_QUESTION_HUMAN
        t2 = client.post(
            f"/hearings/{sid}/turn",
            json={"text": "Under Section 999 of IPC and Shreya Singhal v. Union of India, the order is void."},
        )
        assert t2.status_code == 200
        assert t2.json()["state"]["current_stage"] == HearingStage.JUDICIAL_QUESTION_HUMAN.value
        assert t2.json()["state"]["awaiting_human_answer"] is True

        # Verify fake citation was injected into Judge prompt & flagged in turn
        assert any("Section 999 of IPC" in p for p in captured_judge_prompts)
        judge_turn = [t for t in t2.json()["new_turns"] if t["speaker"] == "ai_judge"][0]
        assert judge_turn["intervention_type"] == "LEGAL_AUTHORITY"
        assert any("999" in fc for fc in judge_turn["flagged_citations"])

        # 3. Answer Judge -> triggers MAIN_AI -> JUDICIAL_QUESTION_AI -> REBUTTAL_HUMAN
        t3 = client.post(f"/hearings/{sid}/turn", json={"text": "My Lords, I withdraw that reference and rely on Article 19(2)."})
        assert t3.status_code == 200
        assert t3.json()["state"]["current_stage"] == HearingStage.REBUTTAL_HUMAN.value

        # Verify reconnect/refresh GET restores exact persisted state + sequential turn_ids
        fetched = client.get(f"/hearings/{sid}")
        assert fetched.status_code == 200
        transcript = fetched.json()["transcript"]
        assert [t["turn_id"] for t in transcript] == [f"turn_{i}" for i in range(1, len(transcript) + 1)]

        # 4. REBUTTAL_HUMAN -> triggers REBUTTAL_AI -> CLOSING_HUMAN
        t4 = client.post(f"/hearings/{sid}/turn", json={"text": "In rebuttal, no proximate nexus is shown in EX-P1."})
        assert t4.status_code == 200
        assert t4.json()["state"]["current_stage"] == HearingStage.CLOSING_HUMAN.value

        # 5. CLOSING_HUMAN via WebSocket -> triggers CLOSING_AI -> COMPLETED
        with client.websocket_connect(f"/hearings/{sid}/ws") as ws:
            sync = ws.receive_json()
            assert sync["type"] == "state_sync"
            ws.send_json({"type": "submit_turn", "text": "We pray this Court quash the blocking order."})
            received_types = set()
            for _ in range(10):
                msg = ws.receive_json()
                received_types.add(msg["type"])
                if msg["type"] == "provider_status":
                    break
            assert "turn_update" in received_types
            assert "stage_change" in received_types
            assert "provider_status" in received_types

        final_state = client.get(f"/hearings/{sid}").json()
        assert final_state["current_stage"] == HearingStage.COMPLETED.value

        # Reject turns after COMPLETED
        after = client.post(f"/hearings/{sid}/turn", json={"text": "One more thing."})
        assert after.status_code == 409


@pytest.mark.skipif(
    not settings.has_gemini_key,
    reason="GEMINI_API_KEY not configured; skipping live API smoke test.",
)
def test_live_llm_router_smoke_test() -> None:
    case = case_loader.get_case("const-art19-digital-speech")
    assert case is not None
    adv = AdvocateAgent()
    res = adv.generate_turn(
        case=case,
        ai_side="respondent",
        stage=HearingStage.OPENING_AI,
        transcript=[],
    )
    assert isinstance(res["data"], AdvocateTurn)
    assert len(res["data"].spoken_argument) > 20
