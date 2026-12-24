import { Award, Clock, FolderOpen, LogOut, Volume2, VolumeX } from 'lucide-react'
import type { HearingStage, HearingState, MootCase } from '../../types/courtroom'

interface TopCourtroomBarProps {
  activeCase: MootCase
  hearingState: HearingState
  remainingSeconds: number
  isMuted: boolean
  dossierOpen: boolean
  isGeneratingEvaluation?: boolean
  onToggleMute: () => void
  onToggleDossier: () => void
  onEvaluateEarly?: () => void
  onExitSession: () => void
}

const PROGRESS_STEPS: { id: string; label: string; stages: HearingStage[] }[] = [
  { id: 'opening', label: 'Opening', stages: ['OPENING_HUMAN', 'OPENING_AI'] },
  { id: 'main', label: 'Main', stages: ['MAIN_HUMAN', 'MAIN_AI'] },
  {
    id: 'bench',
    label: 'Bench Q&A',
    stages: ['JUDICIAL_QUESTION_HUMAN', 'JUDICIAL_QUESTION_AI'],
  },
  { id: 'rebuttal', label: 'Rebuttal', stages: ['REBUTTAL_HUMAN', 'REBUTTAL_AI'] },
  { id: 'closing', label: 'Closing', stages: ['CLOSING_HUMAN', 'CLOSING_AI', 'COMPLETED'] },
]

function formatTime(totalSeconds: number): string {
  const s = Math.max(0, totalSeconds)
  const mins = Math.floor(s / 60)
  const secs = s % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

export function TopCourtroomBar({
  activeCase,
  hearingState,
  remainingSeconds,
  isMuted,
  dossierOpen,
  isGeneratingEvaluation = false,
  onToggleMute,
  onToggleDossier,
  onEvaluateEarly,
  onExitSession,
}: TopCourtroomBarProps) {
  const activeStepIdx = PROGRESS_STEPS.findIndex((step) =>
    step.stages.includes(hearingState.current_stage),
  )
  const lowTime = remainingSeconds > 0 && remainingSeconds <= 15
  const hasAtLeastOneTurn = hearingState.transcript.length >= 1

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#C8A253]/20 bg-[#131A2A]/95 px-4 py-2.5 backdrop-blur">
      {/* Left: Case title & Assigned side badge */}
      <div className="flex min-w-0 items-center gap-3">
        <div className="min-w-0">
          <h1 className="truncate text-sm font-semibold text-[#F3F4F6] sm:text-base">
            {activeCase.short_title}
          </h1>
          <div className="flex items-center gap-2 text-[11px] text-[#94A3B8]">
            <span className="rounded border border-[#C8A253]/45 bg-[#C8A253]/15 px-1.5 py-0.5 font-semibold uppercase tracking-wider text-[#C8A253]">
              {hearingState.human_side}
            </span>
            <span className="hidden truncate sm:inline">{activeCase.court}</span>
          </div>
        </div>
      </div>

      {/* Center: Hearing Stage Progress */}
      <nav className="hidden items-center gap-1 lg:flex" aria-label="Hearing Stages">
        {PROGRESS_STEPS.map((step, idx) => {
          const isCurrent = idx === activeStepIdx
          const isDone = hearingState.current_stage === 'COMPLETED' || idx < activeStepIdx
          return (
            <div key={step.id} className="flex items-center gap-1">
              <span
                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition ${
                  isCurrent
                    ? 'border-[#C8A253] bg-[#C8A253]/20 text-[#F3F4F6]'
                    : isDone
                      ? 'border-emerald-400/35 bg-emerald-500/10 text-emerald-300'
                      : 'border-white/10 bg-[#0B0F19]/60 text-[#94A3B8]'
                }`}
              >
                {step.label}
              </span>
              {idx < PROGRESS_STEPS.length - 1 && (
                <span className="h-px w-2.5 bg-white/15" />
              )}
            </div>
          )
        })}
      </nav>

      {/* Right: Timer & clean courtroom controls (no developer/provider clutter) */}
      <div className="flex items-center gap-2">
        <div
          className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono text-xs font-semibold ${
            lowTime
              ? 'border-[#EF4444]/60 bg-[#EF4444]/15 text-[#FCA5A5]'
              : 'border-white/10 bg-[#0B0F19] text-[#F3F4F6]'
          }`}
        >
          <Clock className="h-3.5 w-3.5 text-[#C8A253]" />
          {formatTime(remainingSeconds)}
        </div>

        <button
          type="button"
          onClick={onToggleMute}
          className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/10 bg-[#0B0F19] text-[#94A3B8] transition hover:text-[#F3F4F6]"
          title={isMuted ? 'Unmute Courtroom Audio' : 'Mute Courtroom Audio'}
        >
          {isMuted ? <VolumeX className="h-4 w-4 text-[#EF4444]" /> : <Volume2 className="h-4 w-4" />}
        </button>

        {/* Always-visible gold-bordered outline Adjourn & Evaluate button */}
        <button
          type="button"
          disabled={!hasAtLeastOneTurn || isGeneratingEvaluation}
          onClick={onEvaluateEarly}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#C8A253]/70 bg-transparent px-2.5 py-1.5 text-xs font-semibold text-[#E9D39D] transition hover:bg-[#C8A253]/15 disabled:cursor-not-allowed disabled:border-[#C8A253]/30 disabled:text-[#C8A253]/45 disabled:hover:bg-transparent"
          title={
            hasAtLeastOneTurn
              ? 'Adjourn and generate the formal judgment & scorecard'
              : 'Deliver at least one submission to adjourn and evaluate'
          }
        >
          <Award className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Adjourn &amp; Evaluate</span>
        </button>

        <button
          type="button"
          onClick={onToggleDossier}
          className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
            dossierOpen
              ? 'border-[#C8A253]/60 bg-[#C8A253]/15 text-[#C8A253]'
              : 'border-white/10 bg-[#0B0F19] text-[#94A3B8] hover:text-[#F3F4F6]'
          }`}
        >
          <FolderOpen className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Dossier</span>
        </button>

        <button
          type="button"
          onClick={onExitSession}
          title="Leave Hearing"
          className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/10 bg-[#0B0F19] text-[#94A3B8] transition hover:border-[#EF4444]/50 hover:text-[#FCA5A5]"
        >
          <LogOut className="h-3.5 w-3.5" />
        </button>
      </div>
    </header>
  )
}
