from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.agents.evaluator_agent import evaluator_agent
from app.courtroom.evaluation_store import evaluation_store
from app.courtroom.session_store import session_store
from app.courtroom.state_machine import HearingStage
from app.legal_research.case_loader import case_loader

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


class GenerateEvaluationRequest(BaseModel):
    force: bool = False


@router.post("/{session_id}/generate")
def generate_evaluation(
    session_id: str,
    payload: Optional[GenerateEvaluationRequest] = None,
    force: bool = Query(default=False),
) -> Dict[str, Any]:
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Hearing session '{session_id}' not found.")

    should_force = force or (payload.force if payload else False)

    # Idempotency check: return stored evaluation immediately unless forced
    if not should_force:
        existing = evaluation_store.get(session_id)
        if existing is not None:
            return {
                "cached": True,
                "evaluation": existing.model_dump(),
                "transcript": [t.model_dump() for t in session.transcript],
            }

    if not session.is_completed and len(session.transcript) < 1:
        raise HTTPException(
            status_code=409,
            detail="Deliver at least one submission before adjourning for judgment.",
        )

    case = case_loader.get_case(session.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{session.case_id}' not found.")

    try:
        report = evaluator_agent.evaluate(case=case, session=session)
    except Exception as exc:
        logger.exception("Failed to generate evaluation for session=%s: %s", session_id, exc)
        raise HTTPException(
            status_code=502,
            detail="The Bench could not complete the formal judgment right now. Please try again.",
        ) from exc

    # Mark session COMPLETED cleanly on early or full evaluation
    if not session.is_completed:
        session.current_stage = HearingStage.COMPLETED
        session.stage_status = "completed"
        session.remaining_seconds = 0
        session.awaiting_human_answer = False
        session_store.save(session)

    evaluation_store.save(report)
    return {
        "cached": False,
        "evaluation": report.model_dump(),
        "transcript": [t.model_dump() for t in session.transcript],
    }


@router.get("/{session_id}")
def get_evaluation(session_id: str) -> Dict[str, Any]:
    report = evaluation_store.get(session_id)
    if report is None:
        raise HTTPException(
            status_code=404,
            detail=f"No evaluation found for hearing session '{session_id}'.",
        )
    session = session_store.get(session_id)
    transcript = [t.model_dump() for t in session.transcript] if session else []
    return {
        "evaluation": report.model_dump(),
        "transcript": transcript,
    }
