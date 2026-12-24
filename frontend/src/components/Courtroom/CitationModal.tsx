import { AnimatePresence, motion } from 'framer-motion'
import { CheckCircle2, ExternalLink, Scale, X } from 'lucide-react'
import type { LegalSource, MootCase } from '../../types/courtroom'

interface CitationModalProps {
  citationQuery: string | null
  activeCase: MootCase
  onClose: () => void
}

const PLAIN_ENGLISH_MAP: Record<string, string> = {
  'STAT-ART-19-1-A':
    'Protects your right to speak, publish news, and share ideas freely — including online.',
  'STAT-ART-19-2':
    'The government can restrict free speech only for specific, serious reasons like public order, and the restriction must be fair and proportionate.',
  'STAT-ART-14':
    'Every person gets equal treatment under the law, so arbitrary government orders are unconstitutional.',
  'STAT-ART-21':
    'No one can lose their life or personal liberty without a fair, just, and reasonable legal procedure.',
  'STAT-IT-69A':
    'Lets the government block online content for public order or security, but only with written reasons and proper review safeguards.',
  'CASE-SHREYA-SINGHAL':
    'The Supreme Court held that mere discussion or strong criticism cannot be banned — only speech that actually incites violence or disorder.',
  'CASE-ANURADHA-BHASIN':
    'Internet and online speech restrictions must be published, temporary, reasoned, and the least intrusive option available.',
  'CASE-RANGARAJAN':
    'Speech can only be curbed when it creates a direct, immediate danger — like a spark in a powder keg — not a vague or distant fear.',
  'CASE-PUTTASWAMY':
    'Any law or order limiting fundamental rights must pass strict checks: legal basis, legitimate goal, necessity, and safeguards against misuse.',
  'CASE-VG-ROW':
    'Courts decide whether a restriction is reasonable by weighing how urgent the harm is against how heavily it restricts citizens’ rights.',
  'STAT-ICA-10':
    'Explains what makes an agreement a legally binding contract: free consent, competent parties, and lawful consideration.',
  'STAT-ICA-32':
    'When a contract already has a Force Majeure clause for a specific event, that clause governs instead of the general frustration rule.',
  'STAT-ICA-56':
    'Cancels a contract only when performance becomes truly impossible or unlawful — not simply more expensive or inconvenient.',
  'STAT-ICA-73':
    'Gives compensation for direct, foreseeable losses from a breach of contract, provided the injured party took reasonable steps to limit losses.',
  'STAT-ICA-74':
    'Allows reasonable compensation (up to the agreed limit) when a contract specifies a pre-decided penalty or damages amount.',
  'CASE-SATYABRATA-GHOSE':
    'A contract is frustrated only when an unexpected event completely destroys its core purpose, not just because things became harder.',
  'CASE-ENERGY-WATCHDOG':
    'A sharp rise in freight or fuel prices does not cancel a contract; parties cannot escape a deal just because it became less profitable.',
  'CASE-ALOPI-PARSHAD':
    'Businesses remain bound by fixed-price contracts even when unexpected events make the bargain financially onerous.',
  'CASE-MURLIDHAR':
    'The injured party should be put back in the financial position they expected, but must act reasonably to reduce their own loss.',
  'CASE-HADLEY-BAXENDALE':
    'You can only recover damages that naturally follow from a breach or were reasonably foreseen by both sides when signing.',
}

export function resolveLegalSource(query: string, sources: LegalSource[]): LegalSource | null {
  const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9()]+/g, ' ').trim()
  const q = norm(query)
  if (!q) return null

  return (
    sources.find((s) => norm(s.source_id) === q) ||
    sources.find((s) => norm(s.citation) === q) ||
    sources.find((s) => norm(s.full_title) === q) ||
    sources.find((s) => s.aliases.some((a) => norm(a) === q)) ||
    sources.find(
      (s) =>
        norm(s.citation).includes(q) ||
        q.includes(norm(s.full_title)) ||
        s.aliases.some((a) => norm(a).length >= 5 && q.includes(norm(a))),
    ) ||
    null
  )
}

export function CitationModal({ citationQuery, activeCase, onClose }: CitationModalProps) {
  const matched = citationQuery ? resolveLegalSource(citationQuery, activeCase.legal_sources) : null
  const plainEnglish = matched
    ? PLAIN_ENGLISH_MAP[matched.source_id] ??
      matched.summary.split('. ')[0].trim().replace(/\.?$/, '.')
    : ''

  const officialSearchUrl = matched
    ? `https://indiankanoon.org/search/?formInput=${encodeURIComponent(matched.full_title)}`
    : citationQuery
      ? `https://indiankanoon.org/search/?formInput=${encodeURIComponent(citationQuery)}`
      : '#'

  return (
    <AnimatePresence>
      {citationQuery && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[2px]"
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.94, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 8 }}
            transition={{ duration: 0.2 }}
            role="dialog"
            aria-modal="true"
            className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-[#C8A253]/45 bg-[#131A2A] p-5 shadow-2xl"
          >
            <div className="mb-3 flex items-start justify-between gap-3 border-b border-white/10 pb-3">
              <div className="space-y-1">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/40 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                  <CheckCircle2 className="h-3 w-3" />
                  {matched ? 'Verified Indian Legal Source' : 'Source Lookup'}
                </span>
                <h3 className="font-serif text-base font-semibold text-[#F3F4F6] sm:text-lg">
                  {matched ? matched.full_title : citationQuery}
                </h3>
                {matched && (
                  <p className="text-xs font-medium text-[#C8A253]">{matched.citation}</p>
                )}
              </div>
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg p-1 text-[#94A3B8] hover:bg-white/10 hover:text-[#F3F4F6]"
                aria-label="Close citation details"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {matched ? (
              <div className="space-y-3.5 text-xs leading-relaxed">
                <div className="rounded-xl border border-white/10 bg-[#0B0F19]/75 p-3.5">
                  <p className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#C8A253]">
                    <Scale className="h-3 w-3" />
                    Verified Provision / Holding
                  </p>
                  <p className="text-[#E5E7EB]">{matched.summary}</p>
                </div>

                <div className="rounded-xl border border-[#C8A253]/25 bg-[#C8A253]/10 p-3.5">
                  <p className="mb-1 text-[10px] font-semibold uppercase tracking-widest text-[#E5C983]">
                    Plain-English Meaning
                  </p>
                  <p className="text-[#F3F4F6]">{plainEnglish}</p>
                </div>
              </div>
            ) : (
              <p className="text-xs leading-relaxed text-[#CBD5E1]">
                This reference is logged in the courtroom record. Verify its full statutory text or Supreme Court holding using the official archive link below.
              </p>
            )}

            <div className="mt-4 flex items-center justify-between gap-3 border-t border-white/10 pt-3">
              <a
                href={officialSearchUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#C8A253]/40 bg-[#0B0F19] px-3 py-1.5 text-xs font-medium text-[#E5C983] transition hover:bg-[#C8A253]/15"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                View on Indian Kanoon
              </a>
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg bg-[#C8A253] px-4 py-1.5 text-xs font-semibold text-[#0B0F19] transition hover:bg-[#D5B267]"
              >
                Close
              </button>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}
