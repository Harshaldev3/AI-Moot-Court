from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


Side = Literal["petitioner", "respondent"]
SpeakerRole = Literal["human", "ai_advocate", "ai_judge"]
StageStatus = Literal["pending", "active", "completed"]


class HearingStage(str, Enum):
    OPENING_HUMAN = "OPENING_HUMAN"
    OPENING_AI = "OPENING_AI"
    MAIN_HUMAN = "MAIN_HUMAN"
    JUDICIAL_QUESTION_HUMAN = "JUDICIAL_QUESTION_HUMAN"
    MAIN_AI = "MAIN_AI"
    JUDICIAL_QUESTION_AI = "JUDICIAL_QUESTION_AI"
    REBUTTAL_HUMAN = "REBUTTAL_HUMAN"
    REBUTTAL_AI = "REBUTTAL_AI"
    CLOSING_HUMAN = "CLOSING_HUMAN"
    CLOSING_AI = "CLOSING_AI"
    COMPLETED = "COMPLETED"


STAGE_ORDER: List[HearingStage] = [
    HearingStage.OPENING_HUMAN,
    HearingStage.OPENING_AI,
    HearingStage.MAIN_HUMAN,
    HearingStage.JUDICIAL_QUESTION_HUMAN,
    HearingStage.MAIN_AI,
    HearingStage.JUDICIAL_QUESTION_AI,
    HearingStage.REBUTTAL_HUMAN,
    HearingStage.REBUTTAL_AI,
    HearingStage.CLOSING_HUMAN,
    HearingStage.CLOSING_AI,
    HearingStage.COMPLETED,
]


class StageConfig(BaseModel):
    stage: HearingStage
    speaker: SpeakerRole
    time_limit_seconds: int
    allowed_actions: List[str]
    label: str


STAGE_CONFIGS: Dict[HearingStage, StageConfig] = {
    HearingStage.OPENING_HUMAN: StageConfig(
        stage=HearingStage.OPENING_HUMAN,
        speaker="human",
        time_limit_seconds=90,
        allowed_actions=["submit_human_turn"],
        label="Opening Statement — Human Counsel",
    ),
    HearingStage.OPENING_AI: StageConfig(
        stage=HearingStage.OPENING_AI,
        speaker="ai_advocate",
        time_limit_seconds=90,
        allowed_actions=["advance_ai_turn"],
        label="Opening Statement — Opposing Counsel",
    ),
    HearingStage.MAIN_HUMAN: StageConfig(
        stage=HearingStage.MAIN_HUMAN,
        speaker="human",
        time_limit_seconds=180,
        allowed_actions=["submit_human_turn"],
        label="Main Submission — Human Counsel",
    ),
    HearingStage.JUDICIAL_QUESTION_HUMAN: StageConfig(
        stage=HearingStage.JUDICIAL_QUESTION_HUMAN,
        speaker="ai_judge",
        time_limit_seconds=90,
        allowed_actions=["ask_judicial_question", "submit_human_turn"],
        label="Judicial Questioning — Human Counsel",
    ),
    HearingStage.MAIN_AI: StageConfig(
        stage=HearingStage.MAIN_AI,
        speaker="ai_advocate",
        time_limit_seconds=180,
        allowed_actions=["advance_ai_turn"],
        label="Main Submission — Opposing Counsel",
    ),
    HearingStage.JUDICIAL_QUESTION_AI: StageConfig(
        stage=HearingStage.JUDICIAL_QUESTION_AI,
        speaker="ai_judge",
        time_limit_seconds=90,
        allowed_actions=["ask_judicial_question", "advance_ai_turn"],
        label="Judicial Questioning — Opposing Counsel",
    ),
    HearingStage.REBUTTAL_HUMAN: StageConfig(
        stage=HearingStage.REBUTTAL_HUMAN,
        speaker="human",
        time_limit_seconds=90,
        allowed_actions=["submit_human_turn"],
        label="Rebuttal — Human Counsel",
    ),
    HearingStage.REBUTTAL_AI: StageConfig(
        stage=HearingStage.REBUTTAL_AI,
        speaker="ai_advocate",
        time_limit_seconds=90,
        allowed_actions=["advance_ai_turn"],
        label="Sur-Rebuttal — Opposing Counsel",
    ),
    HearingStage.CLOSING_HUMAN: StageConfig(
        stage=HearingStage.CLOSING_HUMAN,
        speaker="human",
        time_limit_seconds=90,
        allowed_actions=["submit_human_turn"],
        label="Closing Prayer — Human Counsel",
    ),
    HearingStage.CLOSING_AI: StageConfig(
        stage=HearingStage.CLOSING_AI,
        speaker="ai_advocate",
        time_limit_seconds=90,
        allowed_actions=["advance_ai_turn"],
        label="Closing Prayer — Opposing Counsel",
    ),
    HearingStage.COMPLETED: StageConfig(
        stage=HearingStage.COMPLETED,
        speaker="ai_judge",
        time_limit_seconds=0,
        allowed_actions=["view_results"],
        label="Hearing Concluded",
    ),
}


class InvalidTurnOrderError(ValueError):
    """Raised when an action or speaker does not match the current deterministic stage."""


class TranscriptTurn(BaseModel):
    turn_id: str
    stage: HearingStage
    speaker: SpeakerRole
    side: Optional[Side] = None
    text: str
    cited_sources: List[str] = Field(default_factory=list)
    flagged_citations: List[str] = Field(default_factory=list)
    intervention_type: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class PrepBrief(BaseModel):
    core_claim: str = ""
    cited_provisions: str = ""
    anticipated_counterargument: str = ""


class HearingSession(BaseModel):
    session_id: str
    case_id: str
    human_side: Side
    ai_side: Side
    prep_brief: Optional[PrepBrief] = None

    current_stage: HearingStage = HearingStage.OPENING_HUMAN
    stage_status: StageStatus = "active"
    remaining_seconds: int = STAGE_CONFIGS[HearingStage.OPENING_HUMAN].time_limit_seconds
    awaiting_human_answer: bool = False

    # Loop prevention caps
    max_interruptions_per_stage: int = 1
    max_followup_depth: int = 1
    interruptions_by_stage: Dict[str, int] = Field(default_factory=dict)
    followup_depth_by_stage: Dict[str, int] = Field(default_factory=dict)

    transcript: List[TranscriptTurn] = Field(default_factory=list)
    provider_status: Dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def current_stage_config(self) -> StageConfig:
        return STAGE_CONFIGS[self.current_stage]

    @property
    def is_completed(self) -> bool:
        return self.current_stage == HearingStage.COMPLETED

    def next_turn_id(self) -> str:
        return f"turn_{len(self.transcript) + 1}"

    def public_snapshot(self) -> Dict[str, Any]:
        """Return state snapshot with explicit stage config (never leaks private prep notes to AI)."""
        cfg = self.current_stage_config
        return {
            "session_id": self.session_id,
            "case_id": self.case_id,
            "human_side": self.human_side,
            "ai_side": self.ai_side,
            "current_stage": self.current_stage.value,
            "stage_label": cfg.label,
            "stage_index": STAGE_ORDER.index(self.current_stage),
            "total_stages": len(STAGE_ORDER) - 1,
            "active_speaker": "human" if self.awaiting_human_answer else cfg.speaker,
            "stage_status": self.stage_status,
            "time_limit_seconds": cfg.time_limit_seconds,
            "remaining_seconds": self.remaining_seconds,
            "allowed_actions": cfg.allowed_actions,
            "awaiting_human_answer": self.awaiting_human_answer,
            "max_interruptions_per_stage": self.max_interruptions_per_stage,
            "max_followup_depth": self.max_followup_depth,
            "interruptions_by_stage": self.interruptions_by_stage,
            "followup_depth_by_stage": self.followup_depth_by_stage,
            "transcript": [t.model_dump() for t in self.transcript],
            "provider_status": self.provider_status,
            "updated_at": self.updated_at,
        }


def opposite_side(side: Side) -> Side:
    return "respondent" if side == "petitioner" else "petitioner"


class HearingStateMachine:
    """Strict backend-controlled deterministic state machine for moot court hearings."""

    @staticmethod
    def assert_stage_allows_human_turn(session: HearingSession) -> None:
        if session.is_completed:
            raise InvalidTurnOrderError("Hearing is already COMPLETED.")
        cfg = session.current_stage_config
        if cfg.speaker == "human":
            return
        if session.current_stage == HearingStage.JUDICIAL_QUESTION_HUMAN and session.awaiting_human_answer:
            return
        raise InvalidTurnOrderError(
            f"Human turn rejected: current stage is {session.current_stage.value} "
            f"(expected speaker: {cfg.speaker}, awaiting_human_answer={session.awaiting_human_answer})."
        )

    @staticmethod
    def assert_stage_allows_speaker(session: HearingSession, speaker: SpeakerRole) -> None:
        if session.is_completed:
            raise InvalidTurnOrderError("Hearing is already COMPLETED.")
        cfg = session.current_stage_config
        if speaker == "human":
            HearingStateMachine.assert_stage_allows_human_turn(session)
            return
        if cfg.speaker != speaker:
            raise InvalidTurnOrderError(
                f"Turn rejected for speaker '{speaker}': current stage {session.current_stage.value} "
                f"expects '{cfg.speaker}'."
            )

    @staticmethod
    def can_judge_interrupt(session: HearingSession, stage: Optional[HearingStage] = None) -> bool:
        target = (stage or session.current_stage).value
        count = session.interruptions_by_stage.get(target, 0)
        return count < session.max_interruptions_per_stage

    @staticmethod
    def record_judge_interruption(session: HearingSession, stage: Optional[HearingStage] = None) -> None:
        target = (stage or session.current_stage).value
        count = session.interruptions_by_stage.get(target, 0)
        if count >= session.max_interruptions_per_stage:
            raise InvalidTurnOrderError(
                f"Max judicial interruptions ({session.max_interruptions_per_stage}) reached for stage {target}."
            )
        session.interruptions_by_stage[target] = count + 1
        session.updated_at = datetime.now(timezone.utc).isoformat()

    @staticmethod
    def can_judge_followup(session: HearingSession, stage: Optional[HearingStage] = None) -> bool:
        target = (stage or session.current_stage).value
        depth = session.followup_depth_by_stage.get(target, 0)
        return depth < session.max_followup_depth

    @staticmethod
    def record_judge_followup(session: HearingSession, stage: Optional[HearingStage] = None) -> None:
        target = (stage or session.current_stage).value
        depth = session.followup_depth_by_stage.get(target, 0)
        if depth >= session.max_followup_depth:
            raise InvalidTurnOrderError(
                f"Max follow-up depth ({session.max_followup_depth}) reached for stage {target}."
            )
        session.followup_depth_by_stage[target] = depth + 1
        session.updated_at = datetime.now(timezone.utc).isoformat()

    @staticmethod
    def append_turn(
        session: HearingSession,
        *,
        speaker: SpeakerRole,
        text: str,
        side: Optional[Side] = None,
        cited_sources: Optional[List[str]] = None,
        flagged_citations: Optional[List[str]] = None,
        intervention_type: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> TranscriptTurn:
        turn = TranscriptTurn(
            turn_id=session.next_turn_id(),
            stage=session.current_stage,
            speaker=speaker,
            side=side,
            text=text,
            cited_sources=list(cited_sources or []),
            flagged_citations=list(flagged_citations or []),
            intervention_type=intervention_type,
            metadata=dict(metadata or {}),
        )
        session.transcript.append(turn)
        session.updated_at = datetime.now(timezone.utc).isoformat()
        return turn

    @staticmethod
    def advance_stage(session: HearingSession) -> HearingStage:
        if session.is_completed:
            return HearingStage.COMPLETED
        idx = STAGE_ORDER.index(session.current_stage)
        next_stage = STAGE_ORDER[idx + 1]
        session.current_stage = next_stage
        session.awaiting_human_answer = False
        session.remaining_seconds = STAGE_CONFIGS[next_stage].time_limit_seconds
        session.stage_status = "completed" if next_stage == HearingStage.COMPLETED else "active"
        session.updated_at = datetime.now(timezone.utc).isoformat()
        return next_stage
