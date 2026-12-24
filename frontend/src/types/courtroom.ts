export type Side = 'petitioner' | 'respondent'
export type SpeakerRole = 'human' | 'ai_advocate' | 'ai_judge'

export type HearingStage =
  | 'OPENING_HUMAN'
  | 'OPENING_AI'
  | 'MAIN_HUMAN'
  | 'JUDICIAL_QUESTION_HUMAN'
  | 'MAIN_AI'
  | 'JUDICIAL_QUESTION_AI'
  | 'REBUTTAL_HUMAN'
  | 'REBUTTAL_AI'
  | 'CLOSING_HUMAN'
  | 'CLOSING_AI'
  | 'COMPLETED'

export interface CaseSide {
  label: string
  party_name: string
  stance: string
}

export interface EvidenceItem {
  exhibit_id: string
  title: string
  offered_by: Side
  summary: string
}

export interface LegalSource {
  source_id: string
  type: 'constitution' | 'statute' | 'precedent'
  citation: string
  full_title: string
  aliases: string[]
  domain: string
  verified: boolean
  summary: string
}

export interface MootCase {
  case_id: string
  title: string
  short_title: string
  domain: string
  court: string
  year_fictional: number
  difficulty: string
  estimated_minutes: number
  summary: string
  sides: Record<Side, CaseSide>
  issues_framed: string[]
  fictional_facts: string[]
  evidence: EvidenceItem[]
  legal_sources: LegalSource[]
  custom_vocabulary: string[]
}

export interface TranscriptTurn {
  turn_id: string
  stage: HearingStage
  speaker: SpeakerRole
  side?: Side | null
  text: string
  cited_sources: string[]
  flagged_citations: string[]
  intervention_type?: string | null
  metadata: Record<string, unknown>
  created_at: string
}

export interface ProviderRoleStatus {
  provider_used?: string
  model_used?: string
  fallback_triggered?: boolean
  rate_limit_events?: string[]
  vocabulary_count?: number
  last_provider_used?: string
  exhausted_providers?: string[]
  disable_elevenlabs?: boolean
  elevenlabs_enabled?: boolean
  deepgram_enabled?: boolean
  gemini_tts_enabled?: boolean
  primary_model?: string
  fallback_model?: string
}

export interface ProviderStatus {
  judge?: ProviderRoleStatus
  advocate?: ProviderRoleStatus
  stt?: ProviderRoleStatus
  tts?: ProviderRoleStatus
  [key: string]: unknown
}

export interface HearingState {
  session_id: string
  case_id: string
  human_side: Side
  ai_side: Side
  current_stage: HearingStage
  stage_label: string
  stage_index: number
  total_stages: number
  active_speaker: SpeakerRole
  stage_status: 'pending' | 'active' | 'completed'
  time_limit_seconds: number
  remaining_seconds: number
  allowed_actions: string[]
  awaiting_human_answer: boolean
  max_interruptions_per_stage: number
  max_followup_depth: number
  interruptions_by_stage: Record<string, number>
  followup_depth_by_stage: Record<string, number>
  transcript: TranscriptTurn[]
  provider_status: ProviderStatus
  updated_at: string
}

export interface FillerClipInfo {
  filename: string
  url: string
  text: string
  cached: boolean
}

export interface AudioChunkPayload {
  type: 'audio_chunk'
  turn_id: string
  speaker: SpeakerRole
  role: 'judge' | 'advocate'
  full_text?: string
  cited_sources?: string[]
  sentence_index: number
  total_sentences: number
  text: string
  audio_base64: string | null
  content_type: string
  provider_used: string
  fallback_to_browser: boolean
}

export interface ActivePlaybackMeta {
  turnId: string
  speaker: SpeakerRole
  role: 'judge' | 'advocate'
  text: string
  fullText?: string
  citedSources?: string[]
  providerUsed: string
  isFiller?: boolean
}

export type ConnectionStatus = 'disconnected' | 'connecting' | 'connected' | 'reconnecting'

// Phase 5 — Post-Hearing Evaluation Types
export interface EvidenceHighlight {
  summary: string
  evidence_turn_ids: string[]
}

export interface WeaknessItem {
  point: string
  evidence_turn_ids: string[]
}

export interface IssueDecision {
  issue: string
  holding: string
  reasoning: string
  supporting_authorities: string[]
}

export interface CaseJudgment {
  winning_party: Side
  verdict_summary: string
  issues_decided: IssueDecision[]
  relief_granted: string
  key_turning_point: EvidenceHighlight
}

export interface RubricScoreItem {
  criterion: string
  max_marks: number
  user_score: number
  opponent_score: number
  feedback: string
  evidence_turn_ids: string[]
}

export interface CitationAudit {
  verified_citations_used: string[]
  flagged_or_inaccurate_citations: string[]
}

export interface AdvocacyReport {
  criteria: RubricScoreItem[]
  user_total_score: number
  opponent_total_score: number
  best_advocate: 'user' | 'opponent' | 'tie'
  strongest_user_moment: EvidenceHighlight
  strongest_opponent_moment: EvidenceHighlight
  user_weaknesses: WeaknessItem[]
  citation_audit: CitationAudit
  improvement_recommendations: string[]
}

export interface EvaluationReport {
  session_id: string
  case_id: string
  case_title: string
  court: string
  user_side: Side
  opponent_side: Side
  early_adjournment: boolean
  turn_count: number
  judgment: CaseJudgment
  advocacy_report: AdvocacyReport
  generated_at: string
}

export interface EvaluationPayload {
  cached?: boolean
  evaluation: EvaluationReport
  transcript: TranscriptTurn[]
}

// Phase 6 — Prep Brief & Practice Dashboard History Types
export interface PrepBrief {
  core_claim: string
  cited_provisions: string
  anticipated_counterargument: string
}

export interface RecentHearingSummary {
  session_id: string
  case_id: string
  case_title: string
  domain: string
  human_side: Side
  current_stage: HearingStage
  stage_label: string
  is_completed: boolean
  turn_count: number
  has_evaluation: boolean
  user_total_score: number | null
  winning_party: Side | null
  updated_at: string
}

export interface CaseDocLink {
  filename: string
  url: string
}
