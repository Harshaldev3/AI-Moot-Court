from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from app.config import settings
from app.core.llm_router import LLMRouter, llm_router
from app.courtroom.state_machine import HearingSession, TranscriptTurn
from app.models.case import MootCase
from app.schemas.evaluation import (
    ADVOCACY_RUBRIC,
    AdvocacyReport,
    CaseJudgment,
    CitationAudit,
    EvaluationReport,
    EvaluatorLLMOutput,
    RubricScoreItem,
)

EVALUATOR_SYSTEM_PROMPT = (
    "You are an independent Senior Appellate Bench Evaluator grading an Indian Moot Court hearing.\n"
    "You are COMPLETELY SEPARATE from the live Presiding Judge and Opposing Counsel.\n"
    "RULES:\n"
    "1. Separate LEGAL OUTCOME (Report A: CaseJudgment) from ADVOCACY PERFORMANCE (Report B: AdvocacyReport). "
    "A party can lose the case on the merits yet still be the stronger advocate.\n"
    "2. Grade BOTH advocates ('user' and 'opponent') identically and impartially on the EXACT 7-criterion 100-point rubric:\n"
    "   - Legal Knowledge & Accuracy (max 20)\n"
    "   - Argument Construction (max 20)\n"
    "   - Response to Judicial Questions (max 20)\n"
    "   - Evidence & Precedent Usage (max 15)\n"
    "   - Counterarguments & Rebuttals (max 10)\n"
    "   - Clarity & Courtroom Etiquette (max 10)\n"
    "   - Time Management (max 5)\n"
    "3. NEVER auto-award the win or best advocate title to the user. Base every score strictly on transcript evidence.\n"
    "4. EVERY `evidence_turn_ids` list MUST contain ONLY exact `turn_id` values present in the transcript "
    "(e.g., ['turn_1', 'turn_3']). Never invent turn IDs.\n"
    "5. Penalize unverified/fabricated citations flagged by the deterministic Citation Verifier under Legal Knowledge & Accuracy "
    "and record them in `citation_audit.flagged_or_inaccurate_citations`.\n"
    "6. Provide 3 to 5 concrete, actionable coaching recommendations tailored to the user's submissions.\n"
    "7. Use dignified Indian courtroom language: ALWAYS refer to the parties by their courtroom role "
    "('Petitioner' or 'Respondent') — NEVER write 'User', 'User counsel', 'Human', or 'AI' in any feedback, summary, or recommendation.\n"
    "8. Output strictly valid JSON matching the EvaluatorLLMOutput schema."
)


def _format_case_context(case: MootCase) -> str:
    issues = "\n".join(f"{i + 1}. {iss}" for i, iss in enumerate(case.issues_framed))
    facts = "\n".join(f"- {f}" for f in case.fictional_facts)
    exhibits = "\n".join(
        f"- [{e.exhibit_id}] ({e.offered_by.upper()}) {e.title}: {e.summary}"
        for e in case.evidence
    )
    authorities = "\n".join(
        f"- {s.citation}: {s.summary}" for s in case.legal_sources
    )
    return (
        f"CASE: {case.title}\n"
        f"COURT: {case.court}\n"
        f"ISSUES FRAMED:\n{issues}\n\n"
        f"CASE FACTS:\n{facts}\n\n"
        f"EXHIBITS ON RECORD:\n{exhibits}\n\n"
        f"VERIFIED TIER-1 LEGAL AUTHORITIES:\n{authorities}"
    )


def _format_transcript_for_evaluator(session: HearingSession) -> str:
    """Format full transcript with exact turn_ids and deterministic citation flags.

    NOTE: Intentionally EXCLUDES private prep_brief and hidden internal_reasoning.
    """
    if not session.transcript:
        return "(No submissions recorded.)"

    lines: List[str] = []
    for turn in session.transcript:
        role_label = (
            f"{session.human_side.upper()} COUNSEL"
            if turn.speaker == "human"
            else (
                f"{session.ai_side.upper()} COUNSEL"
                if turn.speaker == "ai_advocate"
                else "PRESIDING BENCH"
            )
        )
        line = f"[{turn.turn_id}] [{turn.stage.value}] {role_label}: {turn.text}"
        extras: List[str] = []
        if turn.cited_sources:
            extras.append(f"Verified citations: {', '.join(turn.cited_sources)}")
        if turn.flagged_citations:
            extras.append(f"FLAGGED/UNVERIFIED citations: {', '.join(turn.flagged_citations)}")
        if turn.intervention_type:
            extras.append(f"Intervention: {turn.intervention_type}")
        if extras:
            line += f"\n   -> {' | '.join(extras)}"
        lines.append(line)
    return "\n".join(lines)


def _filter_turn_ids(ids: List[str], valid_ids: Set[str]) -> List[str]:
    """Deterministically strip any hallucinated or unknown turn_ids."""
    cleaned: List[str] = []
    seen: Set[str] = set()
    for raw in ids:
        tid = (raw or "").strip()
        if tid in valid_ids and tid not in seen:
            seen.add(tid)
            cleaned.append(tid)
    return cleaned


def _collect_deterministic_citations(transcript: List[TranscriptTurn]) -> tuple[List[str], List[str]]:
    verified: List[str] = []
    flagged: List[str] = []
    for t in transcript:
        if t.speaker != "human":
            continue
        for c in t.cited_sources:
            if c and c not in verified:
                verified.append(c)
        for f in t.flagged_citations:
            if f and f not in flagged:
                flagged.append(f)
    return verified, flagged


def _normalize_criterion_key(name: str) -> str:
    return "".join(ch for ch in (name or "").lower() if ch.isalnum())


def sanitize_evaluation_output(
    output: EvaluatorLLMOutput,
    session: HearingSession,
) -> tuple[CaseJudgment, AdvocacyReport]:
    """Deterministic post-processing guard:

    1. Strip any hallucinated `evidence_turn_ids` not present in the session transcript.
    2. Enforce the canonical 7-criterion rubric and clamp each score to 0..max_marks.
    3. Recompute `user_total_score`, `opponent_total_score`, and `best_advocate` in Python.
    4. Merge deterministic citation verifier flags into `citation_audit`.
    """
    valid_ids = {t.turn_id for t in session.transcript}

    # Sanitize Report A turn IDs
    judgment = output.judgment.model_copy(
        update={
            "key_turning_point": output.judgment.key_turning_point.model_copy(
                update={
                    "evidence_turn_ids": _filter_turn_ids(
                        output.judgment.key_turning_point.evidence_turn_ids,
                        valid_ids,
                    )
                }
            )
        }
    )

    # Index LLM-returned criteria by normalized name
    returned_map: Dict[str, RubricScoreItem] = {
        _normalize_criterion_key(item.criterion): item
        for item in output.advocacy_report.criteria
    }

    normalized_criteria: List[RubricScoreItem] = []
    user_total = 0
    opponent_total = 0

    for canonical_name, max_marks in ADVOCACY_RUBRIC:
        key = _normalize_criterion_key(canonical_name)
        matched = returned_map.get(key)
        if matched is None:
            # Fuzzy fallback by leading keyword
            lead = key[:10]
            for k, v in returned_map.items():
                if lead in k or k[:10] in key:
                    matched = v
                    break

        raw_user = matched.user_score if matched else 0
        raw_opp = matched.opponent_score if matched else 0
        clamped_user = max(0, min(max_marks, int(raw_user)))
        clamped_opp = max(0, min(max_marks, int(raw_opp)))

        user_total += clamped_user
        opponent_total += clamped_opp

        normalized_criteria.append(
            RubricScoreItem(
                criterion=canonical_name,
                max_marks=max_marks,
                user_score=clamped_user,
                opponent_score=clamped_opp,
                feedback=(matched.feedback if matched else "Insufficient record for this criterion.").strip(),
                evidence_turn_ids=_filter_turn_ids(
                    matched.evidence_turn_ids if matched else [],
                    valid_ids,
                ),
            )
        )

    if user_total > opponent_total:
        best_advocate = "user"
    elif opponent_total > user_total:
        best_advocate = "opponent"
    else:
        best_advocate = "tie"

    # Merge deterministic citation verifier results
    det_verified, det_flagged = _collect_deterministic_citations(session.transcript)
    merged_verified = list(
        dict.fromkeys([*output.advocacy_report.citation_audit.verified_citations_used, *det_verified])
    )
    merged_flagged = list(
        dict.fromkeys([*output.advocacy_report.citation_audit.flagged_or_inaccurate_citations, *det_flagged])
    )

    adv_report = AdvocacyReport(
        criteria=normalized_criteria,
        user_total_score=user_total,
        opponent_total_score=opponent_total,
        best_advocate=best_advocate,
        strongest_user_moment=output.advocacy_report.strongest_user_moment.model_copy(
            update={
                "evidence_turn_ids": _filter_turn_ids(
                    output.advocacy_report.strongest_user_moment.evidence_turn_ids,
                    valid_ids,
                )
            }
        ),
        strongest_opponent_moment=output.advocacy_report.strongest_opponent_moment.model_copy(
            update={
                "evidence_turn_ids": _filter_turn_ids(
                    output.advocacy_report.strongest_opponent_moment.evidence_turn_ids,
                    valid_ids,
                )
            }
        ),
        user_weaknesses=[
            w.model_copy(
                update={"evidence_turn_ids": _filter_turn_ids(w.evidence_turn_ids, valid_ids)}
            )
            for w in output.advocacy_report.user_weaknesses
        ],
        citation_audit=CitationAudit(
            verified_citations_used=merged_verified,
            flagged_or_inaccurate_citations=merged_flagged,
        ),
        improvement_recommendations=[
            rec.strip()
            for rec in output.advocacy_report.improvement_recommendations
            if rec and rec.strip()
        ][:5],
    )

    return judgment, adv_report


class EvaluatorAgent:
    """Independent Post-Hearing Evaluator powered via core.llm_router (default: gemini-4-hydrogen)."""

    def __init__(self, router: Optional[LLMRouter] = None) -> None:
        self._router = router or llm_router

    def evaluate(self, *, case: MootCase, session: HearingSession) -> EvaluationReport:
        case_ctx = _format_case_context(case)
        transcript_text = _format_transcript_for_evaluator(session)
        det_verified, det_flagged = _collect_deterministic_citations(session.transcript)

        early = not session.is_completed
        human_turns = sum(1 for t in session.transcript if t.speaker == "human")
        opp_turns = sum(1 for t in session.transcript if t.speaker == "ai_advocate")

        prompt = (
            f"{case_ctx}\n\n"
            f"EVALUATED SIDE ('user' key in JSON): {session.human_side.upper()}\n"
            f"OPPOSING SIDE ('opponent' key in JSON): {session.ai_side.upper()}\n"
            f"IMPORTANT: In all prose fields (feedback, summaries, weaknesses, recommendations), refer strictly to "
            f"'{session.human_side.capitalize()}' and '{session.ai_side.capitalize()}' — never write 'User' or 'User counsel'.\n"
            f"HEARING STATUS: {'EARLY ADJOURNMENT' if early else 'COMPLETED'}\n"
            f"TURN RECORD: {session.human_side.capitalize()}={human_turns} turn(s), "
            f"{session.ai_side.capitalize()}={opp_turns} turn(s), "
            f"Total={len(session.transcript)} turn(s).\n\n"
            f"DETERMINISTIC CITATION AUDIT ({session.human_side.upper()}):\n"
            f"- Verified citations used: {det_verified or ['None']}\n"
            f"- Flagged/Unverified citations: {det_flagged or ['None']}\n\n"
            f"FULL TRANSCRIPT WITH EXACT TURN IDs:\n{transcript_text}\n\n"
            "Produce Report A (Formal Case Judgment) and Report B (100-Point Advocacy Scorecard comparing "
            "both sides) using ONLY real turn_ids from the transcript above."
        )

        result = self._router.generate_structured(
            role="evaluator",
            prompt=prompt,
            response_schema=EvaluatorLLMOutput,
            system_instruction=EVALUATOR_SYSTEM_PROMPT,
            temperature=0.2,
            primary_model=settings.judge_model,
            timeout_seconds=25.0,
        )

        llm_output: EvaluatorLLMOutput = result["data"]
        judgment, advocacy_report = sanitize_evaluation_output(llm_output, session)

        return EvaluationReport(
            session_id=session.session_id,
            case_id=case.case_id,
            case_title=case.title,
            court=case.court,
            user_side=session.human_side,
            opponent_side=session.ai_side,
            early_adjournment=early,
            turn_count=len(session.transcript),
            judgment=judgment,
            advocacy_report=advocacy_report,
            provider_metadata={
                "provider_used": result.get("provider_used", "gemini"),
                "model_used": result.get("model_used", ""),
                "fallback_triggered": bool(result.get("fallback_triggered", False)),
            },
        )


evaluator_agent = EvaluatorAgent()
