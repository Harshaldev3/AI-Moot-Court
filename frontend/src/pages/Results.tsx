import { AnimatePresence, motion } from 'framer-motion'
import {
  AlertTriangle,
  ArrowLeft,
  Award,
  BookOpen,
  CheckCircle2,
  Gavel,
  Lightbulb,
  Scale,
  ScrollText,
  Sparkles,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { EvaluationReport, Side, TranscriptTurn } from '../types/courtroom'

interface ResultsProps {
  evaluation: EvaluationReport
  transcript: TranscriptTurn[]
  onReturnToCases: () => void
}

function cap(word: string): string {
  return word.charAt(0).toUpperCase() + word.slice(1)
}

function formatTurnLabel(turnId: string): string {
  const num = turnId.replace('turn_', '')
  return `Turn ${num}`
}

function formatSpeakerLabel(turn: TranscriptTurn, userSide: Side, opponentSide: Side): string {
  if (turn.speaker === 'human') return `You (${cap(userSide)})`
  if (turn.speaker === 'ai_advocate') return `Opposing Counsel (${cap(opponentSide)})`
  return "Hon'ble Bench"
}

interface TurnChipsProps {
  turnIds: string[]
  onSelectTurn: (turnId: string) => void
}

function TurnChips({ turnIds, onSelectTurn }: TurnChipsProps) {
  if (!turnIds || turnIds.length === 0) return null
  return (
    <div className="flex flex-wrap gap-1.5">
      {turnIds.map((tid) => (
        <button
          key={tid}
          type="button"
          onClick={() => onSelectTurn(tid)}
          className="inline-flex items-center gap-1 rounded-md border border-[#C8A253]/40 bg-[#C8A253]/10 px-2 py-0.5 font-mono text-[11px] font-medium text-[#E5C983] transition hover:border-[#C8A253] hover:bg-[#C8A253]/20"
          title={`View exact passage for ${formatTurnLabel(tid)}`}
        >
          <ScrollText className="h-3 w-3" />
          {formatTurnLabel(tid)}
        </button>
      ))}
    </div>
  )
}

export function Results({ evaluation, transcript, onReturnToCases }: ResultsProps) {
  const [activeTab, setActiveTab] = useState<'judgment' | 'scorecard'>('scorecard')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [highlightedTurnId, setHighlightedTurnId] = useState<string | null>(null)
  const turnRefs = useRef<Record<string, HTMLDivElement | null>>({})

  const { judgment, advocacy_report: report, user_side: userSide, opponent_side: oppSide } = evaluation
  const userWonCase = judgment.winning_party === userSide

  const openTurnReference = (turnId: string) => {
    setHighlightedTurnId(turnId)
    setDrawerOpen(true)
  }

  useEffect(() => {
    if (!drawerOpen || !highlightedTurnId) return
    const timer = window.setTimeout(() => {
      turnRefs.current[highlightedTurnId]?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      })
    }, 180)
    return () => window.clearTimeout(timer)
  }, [drawerOpen, highlightedTurnId])

  const bestAdvocateLabel =
    report.best_advocate === 'user'
      ? `You (${cap(userSide)})`
      : report.best_advocate === 'opponent'
        ? `Opposing Counsel (${cap(oppSide)})`
        : 'Evenly Matched'

  return (
    <div className="min-h-screen bg-[#0B0F19] text-[#F3F4F6]">
      {/* Header bar */}
      <header className="sticky top-0 z-30 border-b border-[#C8A253]/20 bg-[#131A2A]/95 px-4 py-3 backdrop-blur sm:px-6">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#C8A253]/45 bg-[#C8A253]/15 text-[#C8A253]">
              <Gavel className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-sm font-semibold text-[#F3F4F6] sm:text-base">
                Judgment &amp; Advocacy Scorecard
              </h1>
              <p className="text-[11px] text-[#94A3B8]">{evaluation.court}</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="hidden items-center gap-1.5 rounded-lg border border-white/10 bg-[#0B0F19] px-3 py-1.5 text-xs font-medium text-[#E5E7EB] transition hover:border-[#C8A253]/50 sm:flex"
            >
              <ScrollText className="h-3.5 w-3.5 text-[#C8A253]" />
              Transcript Reference
            </button>
            <button
              type="button"
              onClick={onReturnToCases}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#C8A253] px-3.5 py-1.5 text-xs font-semibold text-[#0B0F19] transition hover:bg-[#D5B267]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Return to Cases / Start New Hearing
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
        {/* Header Summary Card */}
        <section className="rounded-2xl border border-[#C8A253]/30 bg-gradient-to-br from-[#131A2A] via-[#101624] to-[#0B0F19] p-6 shadow-2xl">
          <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full border border-[#C8A253]/45 bg-[#C8A253]/15 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#E5C983]">
                  Your Role: {cap(userSide)}
                </span>
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider ${
                    userWonCase
                      ? 'border-emerald-400/50 bg-emerald-500/15 text-emerald-300'
                      : 'border-blue-400/40 bg-blue-500/15 text-blue-200'
                  }`}
                >
                  Judgment in favour of {cap(judgment.winning_party)}
                </span>
                {evaluation.early_adjournment && (
                  <span className="rounded-full border border-white/15 bg-white/5 px-2.5 py-0.5 text-[10px] uppercase tracking-wider text-[#94A3B8]">
                    Early Adjournment
                  </span>
                )}
              </div>
              <h2 className="font-serif text-xl font-semibold text-[#F3F4F6] sm:text-2xl">
                {evaluation.case_title}
              </h2>
              <p className="flex items-center gap-1.5 text-xs text-[#94A3B8]">
                <Award className="h-3.5 w-3.5 text-[#C8A253]" />
                Best Advocate on Merit: <strong className="text-[#F3F4F6]">{bestAdvocateLabel}</strong>
              </p>
            </div>

            {/* Side-by-side 100-Point Advocacy Score */}
            <div className="grid w-full max-w-md grid-cols-2 gap-4 rounded-xl border border-white/10 bg-[#0B0F19]/80 p-4">
              {/* You */}
              <div className="space-y-2">
                <p className="text-[11px] font-medium text-emerald-300">
                  You ({cap(userSide)})
                </p>
                <div className="flex items-baseline gap-1">
                  <span className="text-3xl font-bold text-[#F3F4F6]">
                    {report.user_total_score}
                  </span>
                  <span className="text-xs text-[#94A3B8]">/ 100</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${report.user_total_score}%` }}
                    transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                    className="h-full rounded-full bg-gradient-to-r from-[#C8A253] to-emerald-400"
                  />
                </div>
              </div>

              {/* Opposing Counsel */}
              <div className="space-y-2 border-l border-white/10 pl-4">
                <p className="text-[11px] font-medium text-blue-300">
                  Opposing ({cap(oppSide)})
                </p>
                <div className="flex items-baseline gap-1">
                  <span className="text-3xl font-bold text-[#F3F4F6]">
                    {report.opponent_total_score}
                  </span>
                  <span className="text-xs text-[#94A3B8]">/ 100</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${report.opponent_total_score}%` }}
                    transition={{ duration: 0.7, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
                    className="h-full rounded-full bg-gradient-to-r from-blue-500 to-blue-300"
                  />
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Two-Report Switcher Tabs */}
        <div className="flex items-center gap-2 border-b border-white/10 pb-2">
          <button
            type="button"
            onClick={() => setActiveTab('judgment')}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
              activeTab === 'judgment'
                ? 'bg-[#C8A253] text-[#0B0F19]'
                : 'bg-[#131A2A] text-[#94A3B8] hover:text-[#F3F4F6]'
            }`}
          >
            <Scale className="h-4 w-4" />
            Formal Judgment (Report A)
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('scorecard')}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition ${
              activeTab === 'scorecard'
                ? 'bg-[#C8A253] text-[#0B0F19]'
                : 'bg-[#131A2A] text-[#94A3B8] hover:text-[#F3F4F6]'
            }`}
          >
            <Award className="h-4 w-4" />
            Advocacy Scorecard (Report B)
          </button>
        </div>

        {/* Report Content */}
        <AnimatePresence mode="wait">
          {activeTab === 'judgment' ? (
            <motion.section
              key="report-a"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.25 }}
              className="space-y-5 rounded-2xl border border-[#C8A253]/25 bg-[#131A2A] p-6 shadow-xl"
            >
              <div className="border-b border-[#C8A253]/20 pb-4 text-center">
                <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[#C8A253]">
                  In The {evaluation.court}
                </p>
                <h3 className="mt-1 font-serif text-lg font-semibold text-[#F3F4F6]">
                  Order &amp; Judgment on Merits
                </h3>
                <p className="mt-1 text-xs text-[#94A3B8]">
                  Matter: {evaluation.case_title}
                </p>
              </div>

              <div className="space-y-2 rounded-xl border border-[#C8A253]/25 bg-[#0B0F19]/65 p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-[#C8A253]">
                  Operative Ruling
                </h4>
                <p className="font-serif text-sm leading-relaxed text-[#F3F4F6]">
                  {judgment.verdict_summary}
                </p>
              </div>

              <div className="space-y-3">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
                  Issues Decided
                </h4>
                {judgment.issues_decided.map((item, idx) => (
                  <div
                    key={idx}
                    className="space-y-2 rounded-xl border border-white/10 bg-[#0B0F19]/55 p-4"
                  >
                    <p className="text-xs font-semibold text-[#E5C983]">
                      Issue {idx + 1}: {item.issue}
                    </p>
                    <p className="text-sm font-medium text-[#F3F4F6]">
                      Holding: {item.holding}
                    </p>
                    <p className="text-xs leading-relaxed text-[#CBD5E1]">{item.reasoning}</p>
                    {item.supporting_authorities.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {item.supporting_authorities.map((auth) => (
                          <span
                            key={auth}
                            className="inline-flex items-center gap-1 rounded-full border border-[#C8A253]/30 bg-[#C8A253]/10 px-2.5 py-0.5 text-[10px] text-[#E5C983]"
                          >
                            <BookOpen className="h-2.5 w-2.5" />
                            {auth}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2 rounded-xl border border-white/10 bg-[#0B0F19]/55 p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[#C8A253]">
                    Relief Granted / Order
                  </h4>
                  <p className="text-xs leading-relaxed text-[#E5E7EB]">
                    {judgment.relief_granted}
                  </p>
                </div>

                <div className="space-y-2 rounded-xl border border-white/10 bg-[#0B0F19]/55 p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[#C8A253]">
                    Key Turning Point
                  </h4>
                  <p className="text-xs leading-relaxed text-[#E5E7EB]">
                    {judgment.key_turning_point.summary}
                  </p>
                  <TurnChips
                    turnIds={judgment.key_turning_point.evidence_turn_ids}
                    onSelectTurn={openTurnReference}
                  />
                </div>
              </div>
            </motion.section>
          ) : (
            <motion.section
              key="report-b"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.25 }}
              className="space-y-5"
            >
              {/* 7-Criterion Rubric Comparison */}
              <div className="space-y-3 rounded-2xl border border-white/10 bg-[#131A2A] p-5 shadow-xl">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
                  <h3 className="text-sm font-semibold text-[#F3F4F6]">
                    100-Point Rubric Breakdown
                  </h3>
                  <div className="flex items-center gap-4 text-[11px]">
                    <span className="flex items-center gap-1.5 text-emerald-300">
                      <span className="h-2 w-2 rounded-full bg-emerald-400" />
                      You ({cap(userSide)})
                    </span>
                    <span className="flex items-center gap-1.5 text-blue-300">
                      <span className="h-2 w-2 rounded-full bg-blue-400" />
                      Opposing Counsel ({cap(oppSide)})
                    </span>
                  </div>
                </div>

                <div className="space-y-3">
                  {report.criteria.map((item) => {
                    const userPct = Math.round((item.user_score / item.max_marks) * 100)
                    const oppPct = Math.round((item.opponent_score / item.max_marks) * 100)
                    return (
                      <div
                        key={item.criterion}
                        className="space-y-2.5 rounded-xl border border-white/10 bg-[#0B0F19]/65 p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h4 className="text-sm font-semibold text-[#F3F4F6]">
                            {item.criterion}
                            <span className="ml-2 text-xs font-normal text-[#94A3B8]">
                              (max {item.max_marks})
                            </span>
                          </h4>
                          <div className="flex items-center gap-3 font-mono text-xs font-semibold">
                            <span className="text-emerald-300">
                              You: {item.user_score}/{item.max_marks}
                            </span>
                            <span className="text-blue-300">
                              Opp: {item.opponent_score}/{item.max_marks}
                            </span>
                          </div>
                        </div>

                        {/* Dual progress bars */}
                        <div className="grid gap-1.5">
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
                            <motion.div
                              initial={{ width: 0 }}
                              animate={{ width: `${userPct}%` }}
                              transition={{ duration: 0.5 }}
                              className="h-full rounded-full bg-emerald-400"
                            />
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
                            <motion.div
                              initial={{ width: 0 }}
                              animate={{ width: `${oppPct}%` }}
                              transition={{ duration: 0.5, delay: 0.08 }}
                              className="h-full rounded-full bg-blue-400"
                            />
                          </div>
                        </div>

                        <p className="text-xs leading-relaxed text-[#CBD5E1]">{item.feedback}</p>
                        <TurnChips
                          turnIds={item.evidence_turn_ids}
                          onSelectTurn={openTurnReference}
                        />
                      </div>
                    )
                  })}
                </div>
              </div>

              {/* Strongest Moments */}
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2 rounded-2xl border border-emerald-400/25 bg-[#131A2A] p-5">
                  <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-300">
                    <Sparkles className="h-3.5 w-3.5" />
                    Strongest Moment — You ({cap(userSide)})
                  </h4>
                  <p className="text-xs leading-relaxed text-[#E5E7EB]">
                    {report.strongest_user_moment.summary}
                  </p>
                  <TurnChips
                    turnIds={report.strongest_user_moment.evidence_turn_ids}
                    onSelectTurn={openTurnReference}
                  />
                </div>

                <div className="space-y-2 rounded-2xl border border-blue-400/25 bg-[#131A2A] p-5">
                  <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-blue-300">
                    <Sparkles className="h-3.5 w-3.5" />
                    Strongest Moment — Opposing Counsel ({cap(oppSide)})
                  </h4>
                  <p className="text-xs leading-relaxed text-[#E5E7EB]">
                    {report.strongest_opponent_moment.summary}
                  </p>
                  <TurnChips
                    turnIds={report.strongest_opponent_moment.evidence_turn_ids}
                    onSelectTurn={openTurnReference}
                  />
                </div>
              </div>

              {/* Citation Audit */}
              <div className="rounded-2xl border border-white/10 bg-[#131A2A] p-5 space-y-3">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-[#C8A253]">
                  Citation Audit
                </h4>
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="space-y-2">
                    <p className="text-[11px] font-medium text-emerald-300">
                      Verified Authorities Cited
                    </p>
                    {report.citation_audit.verified_citations_used.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {report.citation_audit.verified_citations_used.map((cite) => (
                          <span
                            key={cite}
                            className="inline-flex items-center gap-1 rounded-full border border-emerald-400/40 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] text-emerald-200"
                          >
                            <CheckCircle2 className="h-3 w-3" />
                            {cite}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-[#94A3B8]">None recorded.</p>
                    )}
                  </div>

                  <div className="space-y-2">
                    <p className="text-[11px] font-medium text-[#FCA5A5]">
                      Flagged / Unverified Citations
                    </p>
                    {report.citation_audit.flagged_or_inaccurate_citations.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {report.citation_audit.flagged_or_inaccurate_citations.map((bad) => (
                          <span
                            key={bad}
                            className="inline-flex items-center gap-1 rounded-full border border-[#EF4444]/50 bg-[#EF4444]/15 px-2.5 py-0.5 text-[11px] text-[#FCA5A5]"
                          >
                            <AlertTriangle className="h-3 w-3" />
                            {bad}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-emerald-300/80">
                        Clean record — zero unverified citations flagged.
                      </p>
                    )}
                  </div>
                </div>
              </div>

              {/* Weaknesses & Coaching Recommendations */}
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-3 rounded-2xl border border-white/10 bg-[#131A2A] p-5">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[#FCA5A5]">
                    Areas to Strengthen
                  </h4>
                  {report.user_weaknesses.length > 0 ? (
                    <ul className="space-y-2.5">
                      {report.user_weaknesses.map((w, idx) => (
                        <li
                          key={idx}
                          className="space-y-1.5 rounded-lg border border-white/5 bg-[#0B0F19]/60 p-3 text-xs text-[#E5E7EB]"
                        >
                          <p>{w.point}</p>
                          <TurnChips
                            turnIds={w.evidence_turn_ids}
                            onSelectTurn={openTurnReference}
                          />
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-[#94A3B8]">No major weaknesses noted.</p>
                  )}
                </div>

                <div className="space-y-3 rounded-2xl border border-[#C8A253]/25 bg-[#131A2A] p-5">
                  <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#C8A253]">
                    <Lightbulb className="h-3.5 w-3.5" />
                    Coaching Recommendations
                  </h4>
                  <ol className="list-decimal space-y-2 pl-4 text-xs leading-relaxed text-[#E5E7EB]">
                    {report.improvement_recommendations.map((rec, idx) => (
                      <li key={idx}>{rec}</li>
                    ))}
                  </ol>
                </div>
              </div>
            </motion.section>
          )}
        </AnimatePresence>
      </main>

      {/* Right-Hand Clickable Transcript Reference Drawer */}
      <AnimatePresence>
        {drawerOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setDrawerOpen(false)}
              className="fixed inset-0 z-40 bg-black/50 backdrop-blur-[1px]"
            />
            <motion.aside
              initial={{ x: 420 }}
              animate={{ x: 0 }}
              exit={{ x: 420 }}
              transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
              className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-[#C8A253]/30 bg-[#131A2A] shadow-2xl"
            >
              <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
                <div className="flex items-center gap-2">
                  <ScrollText className="h-4 w-4 text-[#C8A253]" />
                  <h3 className="text-sm font-semibold text-[#F3F4F6]">
                    Transcript Reference
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setDrawerOpen(false)}
                  className="rounded-md p-1 text-[#94A3B8] hover:bg-white/5 hover:text-[#F3F4F6]"
                  aria-label="Close Transcript Reference"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="flex-1 space-y-2.5 overflow-y-auto p-4">
                {transcript.map((turn) => {
                  const isHighlighted = turn.turn_id === highlightedTurnId
                  return (
                    <div
                      key={turn.turn_id}
                      ref={(el) => {
                        turnRefs.current[turn.turn_id] = el
                      }}
                      className={`rounded-xl border p-3 text-xs transition-all duration-300 ${
                        isHighlighted
                          ? 'border-[#C8A253] bg-[#C8A253]/15 shadow-[0_0_20px_rgba(200,162,83,0.22)]'
                          : 'border-white/10 bg-[#0B0F19]/65'
                      }`}
                    >
                      <div className="mb-1 flex flex-wrap items-center gap-2">
                        <span className="rounded bg-[#C8A253]/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#E5C983]">
                          {formatTurnLabel(turn.turn_id)}
                        </span>
                        <span className="font-semibold text-[#F3F4F6]">
                          {formatSpeakerLabel(turn, userSide, oppSide)}
                        </span>
                      </div>
                      <p className="leading-relaxed text-[#E5E7EB]">{turn.text}</p>
                      {turn.flagged_citations.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {turn.flagged_citations.map((bad) => (
                            <span
                              key={bad}
                              className="inline-flex items-center gap-1 rounded border border-[#EF4444]/50 bg-[#EF4444]/15 px-1.5 py-0.5 text-[10px] text-[#FCA5A5]"
                            >
                              <AlertTriangle className="h-2.5 w-2.5" />
                              Unverified: {bad}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </div>
  )
}
