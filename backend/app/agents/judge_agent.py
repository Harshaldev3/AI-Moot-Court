from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.config import settings
from app.core.llm_router import LLMRouter, llm_router
from app.courtroom.state_machine import HearingStage, Side, TranscriptTurn
from app.legal_research.case_loader import load_legal_corpus
from app.legal_research.citation_verifier import CitationVerificationResult, verify_citations
from app.models.case import MootCase


InterventionType = Literal[
    "CLARIFICATION",
    "LEGAL_AUTHORITY",
    "EVIDENCE_CHECK",
    "HYPOTHETICAL",
    "CONTRADICTION",
    "BENCH_REPRIMAND",
    "PROCEED",
]


class JudgeDecision(BaseModel):
    intervention_type: InterventionType
    flagged_citations: List[str] = Field(default_factory=list)
    needs_followup: bool
    spoken_response: str


JUDGE_SYSTEM_PROMPT = (
    "You are the Presiding Judge on a neutral Indian Moot Court Bench.\n"
    "RULES:\n"
    "1. Maintain absolute judicial neutrality. Never advocate for Petitioner or Respondent.\n"
    "2. Inspect the deterministic CITATION VERIFIER REPORT and Counsel's exact words.\n"
    "   - If Counsel's submission is absurd, irrelevant, frivolous, or off-topic (e.g., hotel bookings, oral health, "
    "everyday unrelated topics) OR cites a fabricated/unverified section, choose `BENCH_REPRIMAND` (or `LEGAL_AUTHORITY` "
    "for citation-only errors). Explicitly call out the exact absurd phrase or fake section and instruct Counsel "
    "firmly to return to the legal issues of the case.\n"
    "3. Otherwise choose one intervention type when appropriate:\n"
    "   - CLARIFICATION: Ambiguous legal position or relief sought.\n"
    "   - LEGAL_AUTHORITY: Probe statute/precedent basis or unverified citations.\n"
    "   - EVIDENCE_CHECK: Test whether an assertion is supported by Exhibits on record.\n"
    "   - HYPOTHETICAL: Test the boundary of Counsel's rule with a tough hypothetical.\n"
    "   - CONTRADICTION: Point out an internal inconsistency with earlier submissions.\n"
    "   - BENCH_REPRIMAND: Call out frivolous, absurd, off-topic remarks or fabricated sections directly.\n"
    "   - PROCEED: Move the hearing forward smoothly without interruption.\n"
    "4. Speak in clear, measured, plain-English courtroom sentences: MAX 2 sentences (~35-45 words total), "
    "with natural commas for breathing pauses. Avoid dense legalese in one long sentence.\n"
    "5. Output strictly valid JSON matching the JudgeDecision schema."
)


def _format_case_for_judge(case: MootCase) -> str:
    issues = "\n".join(f"{i + 1}. {iss}" for i, iss in enumerate(case.issues_framed))
    facts = "\n".join(f"- {f}" for f in case.fictional_facts)
    evidence = "\n".join(
        f"- [{e.exhibit_id}] ({e.offered_by.upper()}) {e.title}: {e.summary}"
        for e in case.evidence
    )
    sources = "\n".join(f"- {s.citation}: {s.summary}" for s in case.legal_sources)
    return (
        f"CASE: {case.title}\n"
        f"COURT: {case.court}\n"
        f"ISSUES FRAMED:\n{issues}\n\n"
        f"FACTS ON RECORD:\n{facts}\n\n"
        f"EXHIBITS:\n{evidence}\n\n"
        f"VERIFIED TIER-1 AUTHORITIES:\n{sources}"
    )


def _format_transcript(transcript: List[TranscriptTurn], max_turns: int = 12) -> str:
    if not transcript:
        return "(No prior turns.)"
    lines = []
    for t in transcript[-max_turns:]:
        role = t.speaker.upper()
        if t.side:
            role = f"{role} ({t.side.upper()})"
        lines.append(f"[{t.turn_id}] [{t.stage.value}] {role}: {t.text}")
    return "\n".join(lines)


class JudgeAgent:
    """Neutral Presiding Judge agent powered via core.llm_router (default: gemini-4-hydrogen)."""

    def __init__(self, router: Optional[LLMRouter] = None) -> None:
        self._router = router or llm_router

    def build_prompt(
        self,
        *,
        case: MootCase,
        stage: HearingStage,
        speaker_side: Side,
        latest_argument: str,
        transcript: List[TranscriptTurn],
        verification: CitationVerificationResult,
        allow_followup: bool,
    ) -> str:
        flagged = [u.raw_text for u in verification.unverified_citations]
        verified_list = [v.canonical_citation for v in verification.verified_citations]
        case_ctx = _format_case_for_judge(case)
        history = _format_transcript(transcript)

        return (
            f"{case_ctx}\n\n"
            f"CURRENT STAGE: {stage.value}\n"
            f"COUNSEL JUST SPOKE ({speaker_side.upper()}): {latest_argument}\n\n"
            f"DETERMINISTIC CITATION VERIFIER REPORT:\n"
            f"- Flag Summary: {verification.judge_context_flag}\n"
            f"- Verified Citations: {verified_list or ['None']}\n"
            f"- Unverified/Flagged Citations: {flagged or ['None']}\n"
            f"- Follow-up Permitted: {allow_followup}\n\n"
            f"RECENT TRANSCRIPT:\n{history}\n\n"
            "Decide the Bench's response now."
        )

    def evaluate_turn(
        self,
        *,
        case: MootCase,
        stage: HearingStage,
        speaker_side: Side,
        latest_argument: str,
        transcript: List[TranscriptTurn],
        allow_followup: bool = True,
        verification_override: Optional[CitationVerificationResult] = None,
    ) -> Dict[str, Any]:
        """Run deterministic citation verifier first, then invoke the Judge via llm_router."""
        verification = verification_override
        if verification is None:
            corpus = load_legal_corpus()
            verification = verify_citations(
                latest_argument,
                case.legal_sources,
                corpus_sources=corpus,
            )

        prompt = self.build_prompt(
            case=case,
            stage=stage,
            speaker_side=speaker_side,
            latest_argument=latest_argument,
            transcript=transcript,
            verification=verification,
            allow_followup=allow_followup,
        )

        result = self._router.generate_structured(
            role="judge",
            prompt=prompt,
            response_schema=JudgeDecision,
            system_instruction=JUDGE_SYSTEM_PROMPT,
            temperature=0.25,
            primary_model=settings.live_judge_model,
            timeout_seconds=8.0,
        )

        # Deterministically ensure all flagged citations from verifier appear in output
        decision: JudgeDecision = result["data"]
        det_flagged = [u.raw_text for u in verification.unverified_citations]
        merged_flagged = list(dict.fromkeys([*decision.flagged_citations, *det_flagged]))
        if merged_flagged != decision.flagged_citations:
            decision = decision.model_copy(update={"flagged_citations": merged_flagged})
            result["data"] = decision

        if not allow_followup and decision.needs_followup:
            result["data"] = decision.model_copy(update={"needs_followup": False})

        result["citation_verification"] = verification
        result["judge_prompt"] = prompt
        return result


judge_agent = JudgeAgent()
