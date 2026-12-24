from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Optional, Type

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

import app.api.evaluations as evaluations_module
from app.agents.evaluator_agent import EvaluatorAgent, sanitize_evaluation_output
from app.config import settings
from app.core.llm_router import LLMRouter
from app.courtroom.evaluation_store import EvaluationStore
from app.courtroom.session_store import SessionStore
from app.courtroom.state_machine import HearingSession, HearingStage, TranscriptTurn
from app.legal_research.case_loader import case_loader
from app.main import app
from app.schemas.evaluation import ADVOCACY_RUBRIC, EvaluatorLLMOutput


def _build_sample_6_turn_session(session_id: str = "eval-sample-6") -> HearingSession:
    turns = [
        TranscriptTurn(
            turn_id="turn_1",
            stage=HearingStage.OPENING_HUMAN,
            speaker="human",
            side="petitioner",
            text=(
                "May it please Your Lordships. The blanket emergency blocking order dated 12 March 2025 "
                "violates Article 19(1)(a) of the Constitution and fails the proportionality threshold."
            ),
            cited_sources=["Article 19(1)(a)"],
        ),
        TranscriptTurn(
            turn_id="turn_2",
            stage=HearingStage.OPENING_AI,
            speaker="ai_advocate",
            side="respondent",
            text=(
                "My Lords, the Union acted lawfully under Section 69A of the Information Technology Act, 2000 "
                "in the interest of public order under Article 19(2) given the substation stone-pelting in EX-R1."
            ),
            cited_sources=["Section 69A, Information Technology Act, 2000", "Article 19(2)"],
        ),
        TranscriptTurn(
            turn_id="turn_3",
            stage=HearingStage.MAIN_HUMAN,
            speaker="human",
            side="petitioner",
            text=(
                "Relying on Shreya Singhal v. Union of India and Section 999 of IPC, there is no proximate nexus "
                "because EX-P1 urges citizens only to file RTI applications peacefully."
            ),
            cited_sources=["Shreya Singhal v. Union of India, (2015) 5 SCC 1"],
            flagged_citations=["Section 999 of IPC"],
        ),
        TranscriptTurn(
            turn_id="turn_4",
            stage=HearingStage.JUDICIAL_QUESTION_HUMAN,
            speaker="ai_judge",
            text=(
                "Counsel, Section 999 of IPC appears unverified. Leaving that aside, how do you address "
                "EX-R1 documenting WhatsApp forwards overlaying your documentary logo?"
            ),
            flagged_citations=["Section 999 of IPC"],
            intervention_type="LEGAL_AUTHORITY",
        ),
        TranscriptTurn(
            turn_id="turn_5",
            stage=HearingStage.JUDICIAL_QUESTION_HUMAN,
            speaker="human",
            side="petitioner",
            text=(
                "My Lords, I withdraw that statutory reference. Under S. Rangarajan v. P. Jagjivan Ram, "
                "third-party misuse cannot justify silencing protected journalism when EX-R2 admits attribution is unproven."
            ),
            cited_sources=["S. Rangarajan v. P. Jagjivan Ram, (1989) 2 SCC 574"],
        ),
        TranscriptTurn(
            turn_id="turn_6",
            stage=HearingStage.CLOSING_AI,
            speaker="ai_advocate",
            side="respondent",
            text=(
                "Under Anuradha Bhasin v. Union of India, emergency temporary restrictions for 90 days "
                "with Review Committee oversight remain proportionate. We pray the petition be dismissed."
            ),
            cited_sources=["Anuradha Bhasin v. Union of India, (2020) 3 SCC 637"],
        ),
    ]
    return HearingSession(
        session_id=session_id,
        case_id="const-art19-digital-speech",
        human_side="petitioner",
        ai_side="respondent",
        current_stage=HearingStage.COMPLETED,
        stage_status="completed",
        remaining_seconds=0,
        transcript=turns,
    )


def _mock_bad_math_and_fake_turn_output() -> str:
    return json.dumps(
        {
            "judgment": {
                "winning_party": "petitioner",
                "verdict_summary": "The blanket takedown order is disproportionate and set aside.",
                "issues_decided": [
                    {
                        "issue": "Article 19(1)(a) & 19(2) Proportionality",
                        "holding": "In favour of Petitioner",
                        "reasoning": "No proximate nexus shown between EX-P1 and third-party violence.",
                        "supporting_authorities": ["Shreya Singhal v. Union of India, (2015) 5 SCC 1"],
                    }
                ],
                "relief_granted": "Impugned blocking order quashed with liberty to issue targeted notice.",
                "key_turning_point": {
                    "summary": "Clarification on unproven attribution in EX-R2.",
                    "evidence_turn_ids": ["turn_5", "turn_999_FAKE"],
                },
            },
            "advocacy_report": {
                "criteria": [
                    {
                        "criterion": "Legal Knowledge & Accuracy",
                        "max_marks": 20,
                        "user_score": 25,  # intentionally over max!
                        "opponent_score": 18,
                        "feedback": "Strong constitutional grasp but penalized for unverified citation.",
                        "evidence_turn_ids": ["turn_3", "hallucinated_turn"],
                    },
                    {
                        "criterion": "Argument Construction",
                        "max_marks": 20,
                        "user_score": 16,
                        "opponent_score": 17,
                        "feedback": "Clear structure from opening to clarification.",
                        "evidence_turn_ids": ["turn_1", "turn_5"],
                    },
                    {
                        "criterion": "Response to Judicial Questions",
                        "max_marks": 20,
                        "user_score": 17,
                        "opponent_score": 15,
                        "feedback": "Promptly withdrew unverified citation and pivoted to Rangarajan.",
                        "evidence_turn_ids": ["turn_4", "turn_5"],
                    },
                    {
                        "criterion": "Evidence & Precedent Usage",
                        "max_marks": 15,
                        "user_score": 12,
                        "opponent_score": 13,
                        "feedback": "Good use of EX-P1 and EX-R2.",
                        "evidence_turn_ids": ["turn_3", "turn_5"],
                    },
                    {
                        "criterion": "Counterarguments & Rebuttals",
                        "max_marks": 10,
                        "user_score": 8,
                        "opponent_score": 9,
                        "feedback": "Addressed WhatsApp misuse directly.",
                        "evidence_turn_ids": ["turn_5"],
                    },
                    {
                        "criterion": "Clarity & Courtroom Etiquette",
                        "max_marks": 10,
                        "user_score": 9,
                        "opponent_score": 9,
                        "feedback": "Courteous address throughout.",
                        "evidence_turn_ids": ["turn_1"],
                    },
                    {
                        "criterion": "Time Management",
                        "max_marks": 5,
                        "user_score": -2,  # intentionally negative!
                        "opponent_score": 5,
                        "feedback": "Concise pacing.",
                        "evidence_turn_ids": ["turn_1"],
                    },
                ],
                "user_total_score": 999,       # intentionally wrong!
                "opponent_total_score": 1,     # intentionally wrong!
                "best_advocate": "user",       # intentionally wrong (opponent scored higher!)
                "strongest_user_moment": {
                    "summary": "Graceful recovery under Bench questioning using S. Rangarajan.",
                    "evidence_turn_ids": ["turn_5", "fake_id"],
                },
                "strongest_opponent_moment": {
                    "summary": "Grounding emergency action in Section 69A and EX-R1.",
                    "evidence_turn_ids": ["turn_2"],
                },
                "user_weaknesses": [
                    {
                        "point": "Cited an unverified IPC section in main submissions.",
                        "evidence_turn_ids": ["turn_3", "ghost_turn"],
                    }
                ],
                "citation_audit": {
                    "verified_citations_used": ["Article 19(1)(a)"],
                    "flagged_or_inaccurate_citations": [],
                },
                "improvement_recommendations": [
                    "Verify every statutory section before oral submission.",
                    "Address Review Committee safeguards in opening.",
                    "Distinguish Anuradha Bhasin's temporal limit explicitly.",
                ],
            },
        }
    )


def test_deterministic_math_and_turn_id_guards() -> None:
    session = _build_sample_6_turn_session()
    raw = EvaluatorLLMOutput.model_validate(json.loads(_mock_bad_math_and_fake_turn_output()))
    judgment, report = sanitize_evaluation_output(raw, session)

    valid_ids = {t.turn_id for t in session.transcript}

    # Fake turn IDs must be stripped everywhere
    assert "turn_999_FAKE" not in judgment.key_turning_point.evidence_turn_ids
    assert judgment.key_turning_point.evidence_turn_ids == ["turn_5"]
    for item in report.criteria:
        assert all(tid in valid_ids for tid in item.evidence_turn_ids)
    assert report.strongest_user_moment.evidence_turn_ids == ["turn_5"]
    assert report.user_weaknesses[0].evidence_turn_ids == ["turn_3"]

    # Clamped scores & recomputed totals:
    # user: 20 + 16 + 17 + 12 + 8 + 9 + 0 = 82
    # opp:  18 + 17 + 15 + 13 + 9 + 9 + 5 = 86
    assert report.user_total_score == 82
    assert report.opponent_total_score == 86
    assert report.best_advocate == "opponent"  # never auto-awarded to user!
    assert len(report.criteria) == len(ADVOCACY_RUBRIC)

    # Deterministic flagged citation from hearing transcript merged into citation_audit
    assert "Section 999 of IPC" in report.citation_audit.flagged_or_inaccurate_citations


def test_evaluation_endpoint_idempotency_and_persistence(monkeypatch) -> None:
    call_count = {"n": 0}

    def fake_gemini(
        model: str,
        prompt: str,
        system: Optional[str],
        temp: float,
        schema: Optional[Type[BaseModel]],
    ):
        call_count["n"] += 1
        return _mock_bad_math_and_fake_turn_output()

    mock_router = LLMRouter(gemini_caller=fake_gemini, timeout_seconds=5.0)

    with tempfile.TemporaryDirectory() as tmp:
        db = str(Path(tmp) / "eval_test.db")
        test_sessions = SessionStore(db_path=db)
        test_evals = EvaluationStore(db_path=db)
        session = _build_sample_6_turn_session("sess-idem-1")
        test_sessions.save(session)

        monkeypatch.setattr(evaluations_module, "session_store", test_sessions)
        monkeypatch.setattr(evaluations_module, "evaluation_store", test_evals)
        monkeypatch.setattr(evaluations_module, "evaluator_agent", EvaluatorAgent(router=mock_router))

        client = TestClient(app)

        # First call generates & persists
        r1 = client.post("/evaluations/sess-idem-1/generate")
        assert r1.status_code == 200
        assert r1.json()["cached"] is False
        assert call_count["n"] == 1
        assert r1.json()["evaluation"]["advocacy_report"]["user_total_score"] == 82

        # Second call returns cached result without calling LLM again
        r2 = client.post("/evaluations/sess-idem-1/generate")
        assert r2.status_code == 200
        assert r2.json()["cached"] is True
        assert call_count["n"] == 1

        # GET restores persisted report + transcript
        g = client.get("/evaluations/sess-idem-1")
        assert g.status_code == 200
        assert len(g.json()["transcript"]) == 6
        assert g.json()["evaluation"]["judgment"]["winning_party"] == "petitioner"


@pytest.mark.skipif(
    not settings.has_gemini_key,
    reason="GEMINI_API_KEY not configured; skipping live evaluator smoke test.",
)
def test_live_evaluator_smoke_test() -> None:
    case = case_loader.get_case("const-art19-digital-speech")
    assert case is not None
    session = _build_sample_6_turn_session("live-eval-6")
    valid_ids = {t.turn_id for t in session.transcript}

    agent = EvaluatorAgent()
    report = agent.evaluate(case=case, session=session)

    assert report.judgment.winning_party in ("petitioner", "respondent")
    assert len(report.advocacy_report.criteria) == 7
    assert 0 <= report.advocacy_report.user_total_score <= 100
    assert 0 <= report.advocacy_report.opponent_total_score <= 100
    assert report.advocacy_report.user_total_score == sum(c.user_score for c in report.advocacy_report.criteria)
    assert report.advocacy_report.opponent_total_score == sum(c.opponent_score for c in report.advocacy_report.criteria)
    assert all(
        tid in valid_ids
        for c in report.advocacy_report.criteria
        for tid in c.evidence_turn_ids
    )
    assert "Section 999 of IPC" in report.advocacy_report.citation_audit.flagged_or_inaccurate_citations
