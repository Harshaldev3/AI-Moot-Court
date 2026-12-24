import { motion } from 'framer-motion'
import {
  ArrowRight,
  Award,
  Clock,
  Gavel,
  History,
  Loader2,
  Play,
  Scale,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { MootCase, RecentHearingSummary, Side } from '../types/courtroom'

interface DashboardProps {
  cases: MootCase[]
  isLoadingCases: boolean
  errorMessage: string | null
  onContinueToPrep: (selectedCase: MootCase, side: Side) => void
  onResumeHearing: (sessionId: string) => void
  onViewScorecard: (sessionId: string) => void
}

function formatRelativeDate(iso: string): string {
  try {
    const dt = new Date(iso)
    return dt.toLocaleDateString('en-IN', {
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return ''
  }
}

function cap(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1)
}

export function Dashboard({
  cases,
  isLoadingCases,
  errorMessage,
  onContinueToPrep,
  onResumeHearing,
  onViewScorecard,
}: DashboardProps) {
  const [selectedCaseId, setSelectedCaseId] = useState<string>('')
  const [selectedSide, setSelectedSide] = useState<Side>('petitioner')
  const [recentHearings, setRecentHearings] = useState<RecentHearingSummary[]>([])
  const [loadingHistory, setLoadingHistory] = useState(true)

  const effectiveCase =
    cases.find((c) => c.case_id === selectedCaseId) ?? cases[0] ?? null

  useEffect(() => {
    let cancelled = false
    async function loadHistory() {
      setLoadingHistory(true)
      try {
        const resp = await fetch('/hearings')
        if (!resp.ok || cancelled) return
        const data = (await resp.json()) as { sessions?: RecentHearingSummary[] }
        if (!cancelled) {
          setRecentHearings(data.sessions ?? [])
        }
      } catch {
        // non-blocking
      } finally {
        if (!cancelled) setLoadingHistory(false)
      }
    }
    void loadHistory()
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div className="min-h-screen bg-[#0B0F19] text-[#F3F4F6]">
      {/* Dignified top header */}
      <header className="border-b border-[#C8A253]/20 bg-[#131A2A]/90 px-4 py-4 backdrop-blur sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#C8A253]/45 bg-[#C8A253]/15 text-[#C8A253]">
              <Scale className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight text-[#F3F4F6] sm:text-lg">
                AI Moot Court
              </h1>
              <p className="text-xs text-[#94A3B8]">
                Indian Law Advocacy Training · Virtual Bench
              </p>
            </div>
          </div>
          <span className="hidden rounded-full border border-[#C8A253]/35 bg-[#C8A253]/10 px-3 py-1 text-[11px] font-medium text-[#E5C983] sm:inline-block">
            Practice Chambers
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-8 px-4 py-8 sm:px-8">
        {/* Intro */}
        <section className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
          <div className="space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#C8A253]">
              Cause List
            </p>
            <h2 className="font-serif text-2xl font-semibold text-[#F3F4F6] sm:text-3xl">
              Select a Matter to Argue
            </h2>
            <p className="max-w-2xl text-sm text-[#94A3B8]">
              Choose an Indian constitutional or commercial dispute, take your side as Petitioner or Respondent, review your brief, and argue orally before the Bench.
            </p>
          </div>
        </section>

        {errorMessage && (
          <div className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 px-4 py-3 text-xs text-[#FCA5A5]">
            {errorMessage}
          </div>
        )}

        {/* Seeded Case Cards */}
        {isLoadingCases ? (
          <div className="flex items-center justify-center gap-2 rounded-2xl border border-white/10 bg-[#131A2A] p-12 text-sm text-[#94A3B8]">
            <Loader2 className="h-4 w-4 animate-spin text-[#C8A253]" />
            Loading matters...
          </div>
        ) : (
          <div className="space-y-5">
            <div className="grid gap-5 md:grid-cols-2">
              {cases.map((item) => {
                const isSelected = effectiveCase?.case_id === item.case_id
                return (
                  <motion.button
                    key={item.case_id}
                    type="button"
                    whileHover={{ y: -2 }}
                    onClick={() => setSelectedCaseId(item.case_id)}
                    className={`flex h-full flex-col justify-between rounded-2xl border p-6 text-left transition ${
                      isSelected
                        ? 'border-[#C8A253] bg-gradient-to-br from-[#192236] to-[#111827] shadow-[0_0_28px_rgba(200,162,83,0.16)]'
                        : 'border-white/10 bg-[#131A2A] hover:border-[#C8A253]/40'
                    }`}
                  >
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="rounded-full border border-[#C8A253]/45 bg-[#C8A253]/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-widest text-[#E5C983]">
                          {item.domain}
                        </span>
                        <div className="flex items-center gap-2 text-[11px] text-[#94A3B8]">
                          <span className="rounded border border-white/10 bg-[#0B0F19] px-2 py-0.5">
                            {item.difficulty}
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3 w-3 text-[#C8A253]" />
                            ~{item.estimated_minutes} min
                          </span>
                        </div>
                      </div>

                      <div>
                        <h3 className="font-serif text-lg font-semibold text-[#F3F4F6]">
                          {item.short_title}
                        </h3>
                        <p className="mt-0.5 text-xs font-medium text-[#C8A253]/90">
                          {item.title}
                        </p>
                      </div>

                      <p className="text-xs leading-relaxed text-[#CBD5E1]">
                        {item.summary}
                      </p>
                    </div>

                    <div className="mt-5 flex items-center justify-between border-t border-white/10 pt-3 text-[11px] text-[#94A3B8]">
                      <span>{item.court}</span>
                      {isSelected && (
                        <span className="font-semibold text-[#C8A253]">Selected</span>
                      )}
                    </div>
                  </motion.button>
                )
              })}
            </div>

            {/* Direct Side Picker + Continue CTA */}
            {effectiveCase && (
              <div className="flex flex-col justify-between gap-4 rounded-2xl border border-[#C8A253]/25 bg-[#131A2A] p-5 shadow-xl lg:flex-row lg:items-center">
                <div className="space-y-2">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#C8A253]">
                    Choose Your Side — {effectiveCase.short_title}
                  </p>
                  <div className="flex flex-wrap gap-2.5">
                    {(['petitioner', 'respondent'] as const).map((side) => {
                      const info = effectiveCase.sides[side]
                      const active = selectedSide === side
                      return (
                        <button
                          key={side}
                          type="button"
                          onClick={() => setSelectedSide(side)}
                          className={`rounded-xl border px-4 py-2.5 text-left transition ${
                            active
                              ? 'border-[#C8A253] bg-[#C8A253] text-[#0B0F19] shadow-[0_0_20px_rgba(200,162,83,0.25)]'
                              : 'border-white/10 bg-[#0B0F19]/70 text-[#F3F4F6] hover:border-white/25'
                          }`}
                        >
                          <p className="text-xs font-bold uppercase tracking-wider">
                            {info.label}
                          </p>
                          <p
                            className={`text-[11px] ${
                              active ? 'text-[#0B0F19]/80' : 'text-[#94A3B8]'
                            }`}
                          >
                            {info.party_name}
                          </p>
                        </button>
                      )
                    })}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => onContinueToPrep(effectiveCase, selectedSide)}
                  className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-[#C8A253] px-6 py-3 text-sm font-semibold text-[#0B0F19] shadow-[0_0_24px_rgba(200,162,83,0.28)] transition hover:bg-[#D5B267]"
                >
                  <Gavel className="h-4 w-4" />
                  Prepare Case Brief
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            )}
          </div>
        )}

        {/* Recent Hearings List */}
        <section className="space-y-3">
          <div className="flex items-center gap-2">
            <History className="h-4 w-4 text-[#C8A253]" />
            <h3 className="text-sm font-semibold tracking-wide text-[#F3F4F6]">
              Recent Hearings
            </h3>
          </div>

          {loadingHistory ? (
            <div className="rounded-xl border border-white/10 bg-[#131A2A]/70 px-4 py-5 text-xs text-[#94A3B8]">
              Loading recent sessions...
            </div>
          ) : recentHearings.length === 0 ? (
            <div className="rounded-xl border border-white/10 bg-[#131A2A]/60 px-4 py-5 text-xs text-[#94A3B8]">
              No prior hearings yet. Select a matter above to begin your first session.
            </div>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {recentHearings.slice(0, 6).map((s) => (
                <div
                  key={s.session_id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-white/10 bg-[#131A2A] px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[#F3F4F6]">
                      {s.case_title}
                    </p>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-[#94A3B8]">
                      <span className="rounded border border-[#C8A253]/35 bg-[#C8A253]/10 px-1.5 py-0.5 font-medium text-[#E5C983]">
                        {cap(s.human_side)}
                      </span>
                      <span>{s.turn_count} records</span>
                      {s.has_evaluation && s.user_total_score !== null && (
                        <span className="font-semibold text-emerald-300">
                          {s.user_total_score}/100
                        </span>
                      )}
                      <span>{formatRelativeDate(s.updated_at)}</span>
                    </div>
                  </div>

                  {s.has_evaluation ? (
                    <button
                      type="button"
                      onClick={() => onViewScorecard(s.session_id)}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[#C8A253]/50 bg-[#C8A253]/15 px-3 py-1.5 text-xs font-medium text-[#E5C983] transition hover:bg-[#C8A253]/25"
                    >
                      <Award className="h-3.5 w-3.5" />
                      View Scorecard
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onResumeHearing(s.session_id)}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-white/15 bg-[#0B0F19] px-3 py-1.5 text-xs font-medium text-[#F3F4F6] transition hover:border-[#C8A253]/50"
                    >
                      <Play className="h-3 w-3 text-[#C8A253]" />
                      Resume Hearing
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  )
}
