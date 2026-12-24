import {
  ArrowLeft,
  BookOpen,
  Download,
  FileText,
  FolderOpen,
  Gavel,
  Loader2,
  Scale,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import type { CaseDocLink, MootCase, PrepBrief, Side } from '../types/courtroom'

interface PreparationProps {
  selectedCase: MootCase
  selectedSide: Side
  isStarting: boolean
  onBack: () => void
  onEnterCourtroom: (prepBrief?: PrepBrief) => void
}

type PrepTab = 'proposition' | 'exhibits' | 'authorities'

export function Preparation({
  selectedCase,
  selectedSide,
  isStarting,
  onBack,
  onEnterCourtroom,
}: PreparationProps) {
  const [tab, setTab] = useState<PrepTab>('proposition')
  const [docs, setDocs] = useState<CaseDocLink[]>([])
  const [coreClaim, setCoreClaim] = useState('')
  const [citedProvisions, setCitedProvisions] = useState('')
  const [anticipatedCounter, setAnticipatedCounter] = useState('')

  const sideInfo = selectedCase.sides[selectedSide]
  const oppSide: Side = selectedSide === 'petitioner' ? 'respondent' : 'petitioner'
  const oppInfo = selectedCase.sides[oppSide]

  useEffect(() => {
    let cancelled = false
    async function fetchDocs() {
      try {
        const resp = await fetch(`/api/cases/${selectedCase.case_id}/docs`)
        if (!resp.ok || cancelled) return
        const data = (await resp.json()) as { docs?: CaseDocLink[] }
        if (!cancelled) setDocs(data.docs ?? [])
      } catch {
        // optional
      }
    }
    void fetchDocs()
    return () => {
      cancelled = true
    }
  }, [selectedCase.case_id])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    onEnterCourtroom({
      core_claim: coreClaim.trim(),
      cited_provisions: citedProvisions.trim(),
      anticipated_counterargument: anticipatedCounter.trim(),
    })
  }

  return (
    <div className="min-h-screen bg-[#0B0F19] text-[#F3F4F6]">
      <header className="border-b border-[#C8A253]/20 bg-[#131A2A]/95 px-4 py-3 backdrop-blur sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onBack}
              className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/10 bg-[#0B0F19] text-[#94A3B8] transition hover:text-[#F3F4F6]"
              title="Back to Matters"
            >
              <ArrowLeft className="h-4 w-4" />
            </button>
            <div>
              <h1 className="text-sm font-semibold text-[#F3F4F6] sm:text-base">
                {selectedCase.short_title}
              </h1>
              <div className="flex items-center gap-2 text-[11px] text-[#94A3B8]">
                <span className="rounded border border-[#C8A253]/45 bg-[#C8A253]/15 px-1.5 py-0.5 font-semibold uppercase tracking-wider text-[#E5C983]">
                  {sideInfo.label}
                </span>
                <span>{selectedCase.court}</span>
              </div>
            </div>
          </div>

          <button
            type="button"
            disabled={isStarting}
            onClick={() => onEnterCourtroom()}
            className="text-xs font-medium text-[#C8A253] underline-offset-4 transition hover:underline disabled:opacity-50"
          >
            Skip Prep &amp; Enter Courtroom
          </button>
        </div>
      </header>

      <main className="mx-auto grid max-w-6xl gap-6 px-4 py-6 sm:px-8 lg:grid-cols-12">
        {/* Left Column: Tabbed Reader */}
        <section className="flex flex-col rounded-2xl border border-white/10 bg-[#131A2A] shadow-xl lg:col-span-7">
          <div className="grid grid-cols-3 border-b border-white/10 bg-[#0B0F19]/60 p-1.5">
            {(
              [
                { id: 'proposition', label: 'Case Proposition', icon: FileText },
                { id: 'exhibits', label: 'Exhibits & Proofs', icon: FolderOpen },
                { id: 'authorities', label: 'Verified Authorities', icon: BookOpen },
              ] as const
            ).map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-medium transition ${
                  tab === id
                    ? 'bg-[#131A2A] text-[#C8A253] shadow'
                    : 'text-[#94A3B8] hover:text-[#F3F4F6]'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span className="truncate">{label}</span>
              </button>
            ))}
          </div>

          <div className="max-h-[68vh] flex-1 space-y-4 overflow-y-auto p-5 text-xs leading-relaxed">
            {tab === 'proposition' && (
              <>
                <div className="rounded-xl border border-[#C8A253]/25 bg-[#0B0F19]/65 p-4">
                  <p className="text-[10px] font-semibold uppercase tracking-widest text-[#C8A253]">
                    Your Stance ({sideInfo.label})
                  </p>
                  <p className="mt-1 font-medium text-[#F3F4F6]">{sideInfo.party_name}</p>
                  <p className="mt-1.5 text-[#CBD5E1]">{sideInfo.stance}</p>
                </div>

                <div className="rounded-xl border border-white/10 bg-[#0B0F19]/50 p-4">
                  <p className="text-[10px] font-semibold uppercase tracking-widest text-blue-300">
                    Opposing Position ({oppInfo.label})
                  </p>
                  <p className="mt-1 text-[#CBD5E1]">{oppInfo.stance}</p>
                </div>

                <div className="space-y-2">
                  <p className="text-[10px] font-semibold uppercase tracking-widest text-[#94A3B8]">
                    Issues Framed
                  </p>
                  <ol className="list-decimal space-y-1.5 pl-4 text-[#E5E7EB]">
                    {selectedCase.issues_framed.map((issue, idx) => (
                      <li key={idx}>{issue}</li>
                    ))}
                  </ol>
                </div>

                <div className="space-y-2">
                  <p className="text-[10px] font-semibold uppercase tracking-widest text-[#94A3B8]">
                    Material Facts
                  </p>
                  {selectedCase.fictional_facts.map((fact, idx) => (
                    <div
                      key={idx}
                      className="rounded-lg border border-white/5 bg-[#0B0F19]/45 p-3 text-[#E5E7EB]"
                    >
                      <span className="mr-1.5 font-semibold text-[#C8A253]">{idx + 1}.</span>
                      {fact}
                    </div>
                  ))}
                </div>

                {docs.length > 0 && (
                  <div className="space-y-2 border-t border-white/10 pt-3">
                    <p className="text-[10px] font-semibold uppercase tracking-widest text-[#94A3B8]">
                      Reference PDFs
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {docs.map((doc) => (
                        <a
                          key={doc.filename}
                          href={doc.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1.5 rounded-lg border border-[#C8A253]/35 bg-[#0B0F19] px-3 py-1.5 text-[11px] text-[#E5C983] hover:bg-[#C8A253]/15"
                        >
                          <Download className="h-3 w-3" />
                          {doc.filename}
                        </a>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}

            {tab === 'exhibits' && (
              <div className="space-y-3">
                {selectedCase.evidence.map((ex) => (
                  <div
                    key={ex.exhibit_id}
                    className="rounded-xl border border-white/10 bg-[#0B0F19]/60 p-4"
                  >
                    <div className="mb-1 flex items-center justify-between">
                      <span className="rounded bg-[#C8A253]/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-[#C8A253]">
                        {ex.exhibit_id}
                      </span>
                      <span className="text-[10px] uppercase tracking-wider text-[#94A3B8]">
                        Offered by {ex.offered_by}
                      </span>
                    </div>
                    <h3 className="font-semibold text-[#F3F4F6]">{ex.title}</h3>
                    <p className="mt-1 text-[#CBD5E1]">{ex.summary}</p>
                  </div>
                ))}
              </div>
            )}

            {tab === 'authorities' && (
              <div className="space-y-3">
                {selectedCase.legal_sources.map((src) => (
                  <div
                    key={src.source_id}
                    className="rounded-xl border border-white/10 bg-[#0B0F19]/60 p-4"
                  >
                    <div className="mb-1 flex items-center justify-between gap-2">
                      <span className="font-semibold text-[#C8A253]">{src.citation}</span>
                      <span className="rounded border border-emerald-400/30 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] uppercase text-emerald-300">
                        Verified
                      </span>
                    </div>
                    <p className="mb-1 text-[10px] uppercase tracking-wider text-[#94A3B8]">
                      {src.type}
                    </p>
                    <p className="text-[#CBD5E1]">{src.summary}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        {/* Right Column: Concise 3-Box Argument Brief */}
        <form
          onSubmit={handleSubmit}
          className="flex flex-col justify-between gap-5 rounded-2xl border border-[#C8A253]/25 bg-[#131A2A] p-5 shadow-xl lg:col-span-5"
        >
          <div className="space-y-4">
            <div className="flex items-center gap-2 border-b border-white/10 pb-3">
              <Scale className="h-4 w-4 text-[#C8A253]" />
              <div>
                <h2 className="text-sm font-semibold text-[#F3F4F6]">
                  Counsel Preparation Brief
                </h2>
                <p className="text-[11px] text-[#94A3B8]">
                  Private notes for your reference — never shared with opposing counsel.
                </p>
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-[#E5C983]">
                1. Core Legal Claim
              </label>
              <textarea
                rows={3}
                value={coreClaim}
                onChange={(e) => setCoreClaim(e.target.value)}
                placeholder="Summarize your primary submission in 1–2 crisp sentences..."
                className="w-full rounded-xl border border-white/10 bg-[#0B0F19] p-3 text-xs text-[#F3F4F6] placeholder-[#94A3B8]/60 focus:border-[#C8A253]/60 focus:outline-none"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-[#E5C983]">
                2. Provisions &amp; Precedents to Cite
              </label>
              <textarea
                rows={3}
                value={citedProvisions}
                onChange={(e) => setCitedProvisions(e.target.value)}
                placeholder="e.g., Article 19(1)(a), Section 69A IT Act, Shreya Singhal v. Union of India..."
                className="w-full rounded-xl border border-white/10 bg-[#0B0F19] p-3 text-xs text-[#F3F4F6] placeholder-[#94A3B8]/60 focus:border-[#C8A253]/60 focus:outline-none"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-[#E5C983]">
                3. Anticipated Counterargument
              </label>
              <textarea
                rows={3}
                value={anticipatedCounter}
                onChange={(e) => setAnticipatedCounter(e.target.value)}
                placeholder="How will opposing counsel push back, and what exhibit undermines them?"
                className="w-full rounded-xl border border-white/10 bg-[#0B0F19] p-3 text-xs text-[#F3F4F6] placeholder-[#94A3B8]/60 focus:border-[#C8A253]/60 focus:outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={isStarting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#C8A253] py-3 text-sm font-semibold text-[#0B0F19] shadow-[0_0_24px_rgba(200,162,83,0.3)] transition hover:bg-[#D5B267] disabled:opacity-50"
          >
            {isStarting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Convening Bench...
              </>
            ) : (
              <>
                <Gavel className="h-4 w-4" />
                Enter Courtroom
              </>
            )}
          </button>
        </form>
      </main>
    </div>
  )
}
