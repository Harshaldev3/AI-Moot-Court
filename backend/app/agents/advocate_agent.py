from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.config import settings
from app.core.llm_router import LLMRouter, llm_router
from app.courtroom.state_machine import HearingStage, Side, TranscriptTurn
from app.models.case import MootCase


class AdvocateTurn(BaseModel):
    internal_reasoning: str
    central_counterclaim: str
    cited_sources: List[str] = Field(default_factory=list)
    spoken_argument: str


def _format_case_pack_for_advocate(case: MootCase, side: Side) -> str:
    side_info = case.sides[side]
    opp_side: Side = "respondent" if side == "petitioner" else "petitioner"
    opp_info = case.sides[opp_side]

    facts = "\n".join(f"- {f}" for f in case.fictional_facts)
    issues = "\n".join(f"{i + 1}. {iss}" for i, iss in enumerate(case.issues_framed))
    evidence = "\n".join(
        f"- [{e.exhibit_id}] ({e.offered_by.upper()}) {e.title}: {e.summary}"
        for e in case.evidence
    )
    sources = "\n".join(
        f"- [{s.source_id}] {s.citation}: {s.summary}"
        for s in case.legal_sources
    )

    return (
        f"CASE: {case.title}\n"
        f"COURT: {case.court}\n"
        f"YOUR SIDE: {side_info.label.upper()} — {side_info.party_name}\n"
        f"YOUR POSITION: {side_info.stance}\n"
        f"OPPOSING SIDE: {opp_info.label.upper()} — {opp_info.party_name}\n\n"
        f"ISSUES FRAMED:\n{issues}\n\n"
        f"CASE FACTS (FICTIONAL RECORD):\n{facts}\n\n"
        f"EXHIBITS ON RECORD:\n{evidence}\n\n"
        f"TIER-1 VERIFIED LEGAL AUTHORITIES (ONLY cite verified sources listed here):\n{sources}"
    )


def _format_transcript(transcript: List[TranscriptTurn], max_turns: int = 12) -> str:
    if not transcript:
        return "(No prior arguments on record.)"
    recent = transcript[-max_turns:]
    lines = []
    for t in recent:
        role = t.speaker.upper()
        if t.side:
            role = f"{role} ({t.side.upper()})"
        lines.append(f"[{t.turn_id}] [{t.stage.value}] {role}: {t.text}")
    return "\n".join(lines)


def build_advocate_system_prompt(side: Side) -> str:
    return (
        f"You are Senior Opposing Counsel arguing strictly on behalf of the {side.upper()} "
        "before an Indian constitutional or commercial court.\n"
        "RULES:\n"
        "1. Stay locked to your assigned side. Never concede the core issue.\n"
        "2. STRICT FIRST-SENTENCE RULE: Your very first sentence MUST directly address, quote, or dismantle "
        "the specific claim, question, or citation the opposing counsel just made in their latest turn. "
        "If opposing counsel makes an absurd, irrelevant, or legally nonsensical claim (e.g., hotel bookings, "
        "oral health, everyday unrelated topics) or cites a fabricated/flagged statute, immediately call it out "
        "sharply in formal courtroom language (e.g., \"My Lord, opposing counsel's reference to hotel bookings "
        "is wholly frivolous and bears zero relevance to Section 69A.\") before pivoting back to your core legal position. "
        "NEVER ignore a nonsensical or off-topic statement to recite a canned speech.\n"
        "3. Use formal Indian courtroom etiquette (e.g., 'May it please Your Lordships', 'My Lords').\n"
        "4. Cite ONLY verified legal authorities from the provided Tier-1 Case Pack. "
        "Never invent sections, articles, or case names.\n"
        "5. Speak in clear, measured, plain-English courtroom sentences: MAX 2 sentences (~35-45 words total), "
        "with natural commas for breathing pauses so both law students and non-lawyer listeners can follow effortlessly.\n"
        "6. Output strictly valid JSON matching the AdvocateTurn schema."
    )


class AdvocateAgent:
    """Opposing Counsel agent powered via core.llm_router (default: gemini-3.8-flash)."""

    def __init__(self, router: Optional[LLMRouter] = None) -> None:
        self._router = router or llm_router

    def generate_turn(
        self,
        *,
        case: MootCase,
        ai_side: Side,
        stage: HearingStage,
        transcript: List[TranscriptTurn],
        judge_question: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate an opposing counsel argument.

        NOTE: Intentionally does NOT accept human private prep_brief to preserve fairness.
        """
        case_pack = _format_case_pack_for_advocate(case, ai_side)
        history = _format_transcript(transcript)

        stage_guidance = {
            HearingStage.OPENING_AI: "Deliver a concise opening roadmap outlining your party's core legal theory.",
            HearingStage.MAIN_AI: "Present your primary substantive submission with statutory text, precedent, and exhibit references.",
            HearingStage.JUDICIAL_QUESTION_AI: "Directly answer the Bench's question concisely before resuming your core submission.",
            HearingStage.REBUTTAL_AI: "Deliver a sharp sur-rebuttal targeting weaknesses in opposing counsel's rebuttal.",
            HearingStage.CLOSING_AI: "Close with a crisp prayer summarizing why relief should be granted or dismissed in your favour.",
        }.get(stage, "Respond persuasively as opposing counsel.")

        # Highlight the opposing human counsel's latest words so the model confronts them directly
        opp_side: Side = "respondent" if ai_side == "petitioner" else "petitioner"
        latest_opp_turn = next(
            (t for t in reversed(transcript) if t.speaker == "human"),
            None,
        )

        prompt_parts = [
            case_pack,
            f"\nCURRENT STAGE: {stage.value}\nTASK: {stage_guidance}",
            f"\nPUBLIC COURTROOM TRANSCRIPT:\n{history}",
        ]
        if latest_opp_turn is not None:
            flagged_note = (
                f" [FLAGGED/UNVERIFIED CITATIONS: {', '.join(latest_opp_turn.flagged_citations)}]"
                if latest_opp_turn.flagged_citations
                else ""
            )
            prompt_parts.append(
                f"\nOPPOSING COUNSEL'S ({opp_side.upper()}) LATEST STATEMENT TO CONFRONT IN YOUR FIRST SENTENCE:\n"
                f"\"{latest_opp_turn.text}\"{flagged_note}"
            )
        if judge_question:
            prompt_parts.append(f"\nBENCH QUESTION TO ANSWER NOW:\n{judge_question}")

        prompt = "\n".join(prompt_parts)
        system_instruction = build_advocate_system_prompt(ai_side)

        return self._router.generate_structured(
            role="advocate",
            prompt=prompt,
            response_schema=AdvocateTurn,
            system_instruction=system_instruction,
            temperature=0.35,
            primary_model=settings.advocate_model,
            timeout_seconds=8.0,
        )


advocate_agent = AdvocateAgent()
