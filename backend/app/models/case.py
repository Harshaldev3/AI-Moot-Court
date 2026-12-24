from __future__ import annotations

from typing import Dict, List, Literal

from pydantic import BaseModel, Field


class CaseSide(BaseModel):
    label: str
    party_name: str
    stance: str


class EvidenceItem(BaseModel):
    exhibit_id: str
    title: str
    offered_by: Literal["petitioner", "respondent"]
    summary: str


class LegalSource(BaseModel):
    source_id: str
    type: Literal["constitution", "statute", "precedent"]
    citation: str
    full_title: str
    aliases: List[str] = Field(default_factory=list)
    domain: str = ""
    verified: bool = True
    summary: str


class MootCase(BaseModel):
    case_id: str
    title: str
    short_title: str
    domain: str
    court: str
    year_fictional: int
    difficulty: str
    estimated_minutes: int
    summary: str
    sides: Dict[Literal["petitioner", "respondent"], CaseSide]
    issues_framed: List[str]
    fictional_facts: List[str]
    evidence: List[EvidenceItem]
    legal_sources: List[LegalSource]
    custom_vocabulary: List[str] = Field(default_factory=list)
