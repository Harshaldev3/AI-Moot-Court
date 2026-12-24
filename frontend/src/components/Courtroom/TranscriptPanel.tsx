import { AlertTriangle, BookOpen, ChevronDown, ChevronUp, ScrollText } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { TranscriptTurn } from '../../types/courtroom'

interface TranscriptPanelProps {
  transcript: TranscriptTurn[]
  onSelectCitation?: (citation: string) => void
}

const SPEAKER_STYLES: Record<string, { label: string; badge: string }> = {
  human: { label: 'You', badge: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/40' },
  ai_advocate: { label: 'Opposing Counsel', badge: 'bg-blue-500/15 text-blue-300 border-blue-400/40' },
  ai_judge: { label: "Hon'ble Bench", badge: 'bg-[#C8A253]/15 text-[#C8A253] border-[#C8A253]/50' },
}

function formatStageTag(stage: string): string {
  return stage
    .replace(/_HUMAN|_AI/g, '')
    .toLowerCase()
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

export function TranscriptPanel({ transcript, onSelectCitation }: TranscriptPanelProps) {
  // Collapsed by default so the 3-character courtroom stage gets maximum vertical space
  const [expanded, setExpanded] = useState(false)
  const endRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (expanded) {
      endRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [transcript.length, expanded])

  return (
    <section className="rounded-xl border border-white/10 bg-[#131A2A]/95">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between px-4 py-2 text-left transition hover:bg-white/[0.02]"
      >
        <div className="flex items-center gap-2">
          <ScrollText className="h-3.5 w-3.5 text-[#C8A253]" />
          <span className="text-xs font-semibold tracking-wide text-[#F3F4F6]">
            Courtroom Transcript
          </span>
          <span className="rounded-full bg-[#0B0F19] px-2 py-0.5 text-[10px] font-medium text-[#94A3B8]">
            {transcript.length} {transcript.length === 1 ? 'record' : 'records'}
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] text-[#94A3B8]">
          <span>{expanded ? 'Hide' : 'View'}</span>
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5" />
          ) : (
            <ChevronUp className="h-3.5 w-3.5" />
          )}
        </div>
      </button>

      {expanded && (
        <div className="max-h-48 space-y-2 overflow-y-auto border-t border-white/10 px-4 py-3">
          {transcript.length === 0 ? (
            <p className="py-2 text-center text-xs text-[#94A3B8]">
              Transcript will populate here as submissions are delivered.
            </p>
          ) : (
            transcript.map((turn) => {
              const style = SPEAKER_STYLES[turn.speaker] ?? SPEAKER_STYLES.human
              return (
                <div
                  key={turn.turn_id}
                  className="rounded-lg border border-white/5 bg-[#0B0F19]/65 px-3 py-2 text-xs"
                >
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[10px] font-semibold text-[#C8A253]">
                      {turn.turn_id}
                    </span>
                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${style.badge}`}>
                      {style.label}
                      {turn.side ? ` · ${turn.side.charAt(0).toUpperCase() + turn.side.slice(1)}` : ''}
                    </span>
                    <span className="text-[10px] tracking-wide text-[#94A3B8]">
                      {formatStageTag(turn.stage)}
                    </span>
                    {turn.intervention_type && (
                      <span className="rounded bg-[#C8A253]/15 px-1.5 py-0.5 text-[10px] font-medium text-[#C8A253]">
                        {formatStageTag(turn.intervention_type)}
                      </span>
                    )}
                  </div>
                  <p className="leading-relaxed text-[#E5E7EB]">{turn.text}</p>

                  {(turn.cited_sources.length > 0 || turn.flagged_citations.length > 0) && (
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {turn.cited_sources.map((src) => (
                        <button
                          key={`${turn.turn_id}-ok-${src}`}
                          type="button"
                          onClick={() => onSelectCitation?.(src)}
                          title="Click to verify legal authority"
                          className="inline-flex items-center gap-1 rounded border border-[#C8A253]/35 bg-[#C8A253]/10 px-1.5 py-0.5 text-[10px] text-[#E9D39D] transition hover:border-[#C8A253] hover:bg-[#C8A253]/20"
                        >
                          <BookOpen className="h-2.5 w-2.5" />
                          {src}
                        </button>
                      ))}
                      {turn.flagged_citations.map((bad) => (
                        <span
                          key={`${turn.turn_id}-bad-${bad}`}
                          className="inline-flex items-center gap-1 rounded border border-[#EF4444]/60 bg-[#EF4444]/15 px-1.5 py-0.5 text-[10px] font-medium text-[#FCA5A5]"
                        >
                          <AlertTriangle className="h-2.5 w-2.5" />
                          Unverified: {bad}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )
            })
          )}
          <div ref={endRef} />
        </div>
      )}
    </section>
  )
}
