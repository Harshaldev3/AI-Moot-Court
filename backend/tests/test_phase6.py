from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import List, Optional, Type

from fastapi.testclient import TestClient
from pydantic import BaseModel

import app.api.evaluations as evaluations_module
import app.api.hearings as hearings_module
from app.agents.evaluator_agent import EvaluatorAgent
from app.agents.judge_agent import JudgeDecision
from app.config import settings
from app.core.llm_router import LLMRouter, estimate_tokens
from app.courtroom.evaluation_store import EvaluationStore
from app.courtroom.session_store import SessionStore
from app.courtroom.state_machine import HearingSession, HearingStage, TranscriptTurn
from app.main import app
from app.voice.stt_service import (
    STTService,
    USER_FRIENDLY_STT_ERROR,
    build_case_vocabulary,
    pcm16_to_wav,
)
from app.voice.tts_router import normalize_legal_text_for_tts


def test_4_step_llm_router_gemini_groq_openrouter() -> None:
    calls: List[str] = []

    def fail_gemini(model, prompt, system, temp, schema):
        calls.append(f"gemini:{model}")
        raise RuntimeError("503 UNAVAILABLE: high demand")

    def fail_groq(prompt, system, temp, schema):
        calls.append("groq")
        raise RuntimeError("429 RESOURCE_EXHAUSTED: TPM limit")

    def ok_openrouter(prompt, system, temp, schema):
        calls.append("openrouter")
        return json.dumps(
            {
                "intervention_type": "PROCEED",
                "flagged_citations": [],
                "needs_followup": False,
                "spoken_response": "Proceed, Counsel.",
            }
        )

    router = LLMRouter(
        gemini_caller=fail_gemini,
        groq_caller=fail_groq,
        openrouter_caller=ok_openrouter,
        timeout_seconds=5.0,
    )
    res = router.generate_structured(
        role="judge",
        prompt="Short courtroom turn.",
        response_schema=JudgeDecision,
    )
    assert res["provider_used"] == "openrouter"
    assert res["fallback_triggered"] is True
    assert calls == [
        f"gemini:{settings.judge_model}",
        f"gemini:{settings.fallback_model}",
        "groq",
        "openrouter",
    ]


def test_groq_skipped_automatically_for_large_prompts() -> None:
    calls: List[str] = []

    def fail_gemini(model, prompt, system, temp, schema):
        calls.append(f"gemini:{model}")
        raise RuntimeError("503 UNAVAILABLE")

    def groq_should_not_be_called(prompt, system, temp, schema):
        calls.append("groq")
        raise AssertionError("Groq should have been skipped for >7k est. tokens!")

    def ok_openrouter(prompt, system, temp, schema):
        calls.append("openrouter")
        return json.dumps(
            {
                "intervention_type": "CLARIFICATION",
                "flagged_citations": [],
                "needs_followup": False,
                "spoken_response": "Please clarify.",
            }
        )

    router = LLMRouter(
        gemini_caller=fail_gemini,
        groq_caller=groq_should_not_be_called,
        openrouter_caller=ok_openrouter,
        timeout_seconds=5.0,
    )
    huge_prompt = "Constitutional dossier record. " * 1200  # ~9000+ est. tokens
    assert estimate_tokens(huge_prompt) > settings.groq_max_estimated_tokens

    res = router.generate_structured(
        role="evaluator",
        prompt=huge_prompt,
        response_schema=JudgeDecision,
    )
    assert res["provider_used"] == "openrouter"
    assert "groq" not in calls


def test_wav_packaging_and_clean_stt_error_message(monkeypatch) -> None:
    raw_pcm = b"\x01\x00" * 1600  # 0.1s of 16kHz mono PCM
    wav = pcm16_to_wav(raw_pcm, sample_rate=16000)
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"
    # Idempotent if already WAV
    assert pcm16_to_wav(wav) == wav

    async def fail_all_live(pcm, vocab, on_partial):
        raise RuntimeError("SECRET_INTERNAL_TRACEBACK_GEMINI_LIVE")

    async def fail_all_deepgram(pcm, vocab):
        raise RuntimeError("SECRET_DEEPGRAM_EMPTY")

    async def fail_all_unary(pcm, vocab):
        raise RuntimeError("SECRET_UNARY_404")

    broken_stt = STTService(
        gemini_live_fn=fail_all_live,
        deepgram_fn=fail_all_deepgram,
        gemini_unary_fn=fail_all_unary,
    )

    with tempfile.TemporaryDirectory() as tmp:
        test_store = SessionStore(db_path=str(Path(tmp) / "stt_err.db"))
        monkeypatch.setattr(hearings_module, "session_store", test_store)
        monkeypatch.setattr(hearings_module, "stt_service", broken_stt)

        client = TestClient(app)
        start = client.post(
            "/hearings/start",
            json={"case_id": "const-art19-digital-speech", "human_side": "petitioner"},
        )
        sid = start.json()["session_id"]

        with client.websocket_connect(f"/hearings/{sid}/audio-ws") as ws:
            _ = ws.receive_json()  # state_sync
            ws.send_json({"type": "take_floor"})
            _ = ws.receive_json()  # floor_taken
            ws.send_bytes(raw_pcm)
            ws.send_json({"type": "yield_floor"})
            _ = ws.receive_json()  # floor_yielded
            err = ws.receive_json()
            assert err["type"] == "error"
            assert err["detail"] == USER_FRIENDLY_STT_ERROR
            assert "SECRET_" not in err["detail"]
            assert "gemini" not in err["detail"].lower()
            assert "deepgram" not in err["detail"].lower()


def test_list_hearings_and_single_turn_evaluation(monkeypatch) -> None:
    def fake_eval_llm(model, prompt, system, temp, schema):
        return json.dumps(
            {
                "judgment": {
                    "winning_party": "petitioner",
                    "verdict_summary": "Order set aside.",
                    "issues_decided": [],
                    "relief_granted": "Quashed.",
                    "key_turning_point": {"summary": "Strong opening.", "evidence_turn_ids": ["turn_1"]},
                },
                "advocacy_report": {
                    "criteria": [
                        {
                            "criterion": "Legal Knowledge & Accuracy",
                            "max_marks": 20,
                            "user_score": 16,
                            "opponent_score": 0,
                            "feedback": "Clear citation of Article 19(1)(a).",
                            "evidence_turn_ids": ["turn_1"],
                        }
                    ],
                    "user_total_score": 16,
                    "opponent_total_score": 0,
                    "best_advocate": "user",
                    "strongest_user_moment": {"summary": "Opening.", "evidence_turn_ids": ["turn_1"]},
                    "strongest_opponent_moment": {"summary": "Not yet delivered.", "evidence_turn_ids": []},
                    "user_weaknesses": [],
                    "citation_audit": {
                        "verified_citations_used": ["Article 19(1)(a)"],
                        "flagged_or_inaccurate_citations": [],
                    },
                    "improvement_recommendations": ["Expand on proportionality.", "Cite EX-P1.", "Anticipate Section 69A."],
                },
            }
        )

    mock_router = LLMRouter(gemini_caller=fake_eval_llm, timeout_seconds=5.0)

    with tempfile.TemporaryDirectory() as tmp:
        db = str(Path(tmp) / "p6.db")
        test_sessions = SessionStore(db_path=db)
        test_evals = EvaluationStore(db_path=db)

        empty_sess = HearingSession(
            session_id="sess-zero",
            case_id="const-art19-digital-speech",
            human_side="petitioner",
            ai_side="respondent",
            transcript=[],
        )
        one_turn_sess = HearingSession(
            session_id="sess-one",
            case_id="const-art19-digital-speech",
            human_side="petitioner",
            ai_side="respondent",
            transcript=[
                TranscriptTurn(
                    turn_id="turn_1",
                    stage=HearingStage.OPENING_HUMAN,
                    speaker="human",
                    side="petitioner",
                    text="My Lords, we rely on Article 19(1)(a).",
                    cited_sources=["Article 19(1)(a)"],
                )
            ],
        )
        test_sessions.save(empty_sess)
        test_sessions.save(one_turn_sess)

        monkeypatch.setattr(hearings_module, "session_store", test_sessions)
        monkeypatch.setattr(hearings_module, "evaluation_store", test_evals)
        monkeypatch.setattr(evaluations_module, "session_store", test_sessions)
        monkeypatch.setattr(evaluations_module, "evaluation_store", test_evals)
        monkeypatch.setattr(evaluations_module, "evaluator_agent", EvaluatorAgent(router=mock_router))

        client = TestClient(app)

        # 0 turns rejected cleanly
        r0 = client.post("/evaluations/sess-zero/generate")
        assert r0.status_code == 409

        # 1 turn succeeds!
        r1 = client.post("/evaluations/sess-one/generate")
        assert r1.status_code == 200
        assert r1.json()["evaluation"]["advocacy_report"]["user_total_score"] == 16

        # GET /hearings returns recent sessions with scorecard score attached
        listing = client.get("/hearings")
        assert listing.status_code == 200
        sessions = listing.json()["sessions"]
        one = next(s for s in sessions if s["session_id"] == "sess-one")
        assert one["has_evaluation"] is True
        assert one["user_total_score"] == 16


def test_tts_legal_pronunciation_normalization_and_llm_circuit_breaker() -> None:
    raw = (
        "Under Section 69A of the IT Act, Article 19(2), IPC, BNS, "
        "Anuradha Bhasin, Shreya Singhal v. Union of India, Satyabrata Ghose, and Puttaswamy."
    )
    norm = normalize_legal_text_for_tts(raw)
    assert "Section 69 A" in norm
    assert "Article 19, clause 2" in norm
    assert "I.T. Act" in norm
    assert "I.P.C." in norm
    assert "B.N.S." in norm
    assert "Anu-raadha Bhaa-sin" in norm
    assert "Shrey-aa Sing-hal" in norm
    assert "Satya-brata Ghosh" in norm
    assert "Putta-swaami" in norm
    assert "versus" in norm
    # Ensure original text stays untouched
    assert "Section 69A" in raw
    assert "Anuradha Bhasin" in raw

    # Core vocabulary must NEVER include isolated first names like "Aarav" or "Shreya"
    from app.legal_research.case_loader import case_loader

    case = case_loader.get_case("const-art19-digital-speech")
    vocab = build_case_vocabulary(case)
    assert "petitioner" in [v.lower() for v in vocab]
    assert "respondent" in [v.lower() for v in vocab]
    assert "aarav" not in [v.lower() for v in vocab]
    assert "shreya" not in [v.lower() for v in vocab]

    # LLM circuit breaker opens after 2 failures on a provider:model
    calls: List[str] = []

    def flaky_gemini(model, prompt, system, temp, schema):
        calls.append(model)
        if model == settings.judge_model:
            raise RuntimeError("503 UNAVAILABLE")
        return json.dumps(
            {
                "intervention_type": "PROCEED",
                "flagged_citations": [],
                "needs_followup": False,
                "spoken_response": "Proceed, Counsel.",
            }
        )

    router = LLMRouter(gemini_caller=flaky_gemini, timeout_seconds=5.0)
    router.generate_structured(role="judge", prompt="t1", response_schema=JudgeDecision)
    router.generate_structured(role="judge", prompt="t2", response_schema=JudgeDecision)
    assert calls.count(settings.judge_model) == 2

    # 3rd call skips judge_model immediately (circuit breaker open!)
    calls.clear()
    router.generate_structured(role="judge", prompt="t3", response_schema=JudgeDecision)
    assert settings.judge_model not in calls
    assert calls == [settings.fallback_model]


def test_off_topic_opening_triggers_bench_reprimand_and_advocate_confrontation(monkeypatch) -> None:
    captured_adv_prompts: List[str] = []

    def mock_llm(model, prompt, system, temp, schema):
        from app.agents.advocate_agent import AdvocateTurn

        if schema is JudgeDecision:
            return json.dumps(
                {
                    "intervention_type": "BENCH_REPRIMAND",
                    "flagged_citations": [],
                    "needs_followup": False,
                    "spoken_response": "Counsel, hotel bookings are wholly irrelevant to Section 69A. Please address the legal issues.",
                }
            )
        if schema is AdvocateTurn:
            captured_adv_prompts.append(prompt)
            return json.dumps(
                {
                    "internal_reasoning": "Call out the absurd hotel booking claim first.",
                    "central_counterclaim": "The blocking order concerns public order, not travel bookings.",
                    "cited_sources": ["Section 69A, Information Technology Act, 2000"],
                    "spoken_argument": "My Lords, opposing counsel's reference to hotel bookings is frivolous. Section 69A governs public order.",
                }
            )
        return "ok"

    from app.agents.advocate_agent import AdvocateAgent
    from app.agents.judge_agent import JudgeAgent

    mock_router = LLMRouter(gemini_caller=mock_llm, timeout_seconds=5.0)
    with tempfile.TemporaryDirectory() as tmp:
        test_store = SessionStore(db_path=str(Path(tmp) / "reprimand.db"))
        monkeypatch.setattr(hearings_module, "session_store", test_store)
        monkeypatch.setattr(hearings_module, "judge_agent", JudgeAgent(router=mock_router))
        monkeypatch.setattr(hearings_module, "advocate_agent", AdvocateAgent(router=mock_router))

        client = TestClient(app)
        sid = client.post(
            "/hearings/start",
            json={"case_id": "const-art19-digital-speech", "human_side": "petitioner"},
        ).json()["session_id"]

        resp = client.post(
            f"/hearings/{sid}/turn",
            json={"text": "My Lords, use Section 69A for a free hotel room booking."},
        )
        assert resp.status_code == 200
        new_turns = resp.json()["new_turns"]
        speakers = [t["speaker"] for t in new_turns]
        assert speakers == ["human", "ai_judge", "ai_advocate"]
        assert new_turns[1]["intervention_type"] == "BENCH_REPRIMAND"
        assert any("hotel room booking" in p for p in captured_adv_prompts)
