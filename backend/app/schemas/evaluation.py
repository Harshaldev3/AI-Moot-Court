from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Tuple

from pydantic import BaseModel, Field

from app.courtroom.state_machine import Side


# Fixed 100-point advocacy rubric (canonical order & max marks)
ADVOCACY_RUBRIC: List[Tuple[str, int]] = [
    ("Legal Knowledge & Accuracy", 20),
    ("Argument Construction", 20),
    ("Response to Judicial Questions", 20),
    ("Evidence & Precedent Usage", 15),
    ("Counterarguments & Rebuttals", 10),
    ("Clarity & Courtroom Etiquette", 10),
    ("Time Management", 5),
]


class EvidenceHighlight(BaseModel):
    summary: str
    evidence_turn_ids: List[str] = Field(default_factory=list)


class WeaknessItem(BaseModel):
    point: str
    evidence_turn_ids: List[str] = Field(default_factory=list)


class IssueDecision(BaseModel):
    issue: str
    holding: str
    reasoning: str
    supporting_authorities: List[str] = Field(default_factory=list)


class CaseJudgment(BaseModel):
    """Report A — Formal Legal Case Judgment."""

    winning_party: Side
    verdict_summary: str
    issues_decided: List[IssueDecision] = Field(default_factory=list)
    relief_granted: str
    key_turning_point: EvidenceHighlight


class RubricScoreItem(BaseModel):
    criterion: str
    max_marks: int
    user_score: int
    opponent_score: int
    feedback: str
    evidence_turn_ids: List[str] = Field(default_factory=list)


class CitationAudit(BaseModel):
    verified_citations_used: List[str] = Field(default_factory=list)
    flagged_or_inaccurate_citations: List[str] = Field(default_factory=list)


class AdvocacyReport(BaseModel):
    """Report B — Comparative 100-Point Advocacy Performance Report."""

    criteria: List[RubricScoreItem] = Field(default_factory=list)
    user_total_score: int = 0
    opponent_total_score: int = 0
    best_advocate: Literal["user", "opponent", "tie"] = "tie"
    strongest_user_moment: EvidenceHighlight
    strongest_opponent_moment: EvidenceHighlight
    user_weaknesses: List[WeaknessItem] = Field(default_factory=list)
    citation_audit: CitationAudit = Field(default_factory=CitationAudit)
    improvement_recommendations: List[str] = Field(default_factory=list)


class EvaluatorLLMOutput(BaseModel):
    """Strict structured JSON schema requested from the Evaluator LLM."""

    judgment: CaseJudgment
    advocacy_report: AdvocacyReport


class EvaluationReport(BaseModel):
    """Persisted post-hearing evaluation record returned to the frontend."""

    session_id: str
    case_id: str
    case_title: str
    court: str
    user_side: Side
    opponent_side: Side
    early_adjournment: bool = False
    turn_count: int = 0
    judgment: CaseJudgment
    advocacy_report: AdvocacyReport
    provider_metadata: Dict[str, Any] = Field(default_factory=dict)
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
