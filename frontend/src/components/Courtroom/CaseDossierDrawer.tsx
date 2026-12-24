import { AnimatePresence, motion } from 'framer-motion'
import { BookOpen, FileText, FolderOpen, X } from 'lucide-react'
import { useState } from 'react'
import type { MootCase } from '../../types/courtroom'

interface CaseDossierDrawerProps {
  open: boolean
  activeCase: MootCase
  onClose: () => void
}

type DossierTab = 'facts' | 'exhibits' | 'statutes'

export function CaseDossierDrawer({ open, activeCase, onClose }: CaseDossierDrawerProps) {
  const [tab, setTab] = useState<DossierTab>('facts')

  return (
    <AnimatePresence>
      {open && (
        <motion.aside
          initial={{ x: 340, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          exit={{ x: 340, opacity: 0 }}
          transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
          className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col border-l border-[#C8A253]/25 bg-[#131A2A] shadow-2xl lg:relative lg:w-96 lg:max-w-none"
        >
          <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
            <div className="flex items-center gap-2">
              <FolderOpen className="h-4 w-4 text-[#C8A253]" />
              <span className="text-sm font-semibold text-[#F3F4F6]">Case Dossier</span>
              <span className="rounded border border-white/10 bg-[#0B0F19] px-1.5 py-0.5 text-[10px] uppercase tracking-wider text-[#94A3B8]">
                Read-only
              </span>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-md p-1 text-[#94A3B8] hover:bg-white/5 hover:text-[#F3F4F6]"
              aria-label="Close Case Dossier"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Tabs */}
          <div className="grid grid-cols-3 border-b border-white/10 bg-[#0B0F19]/60 p-1">
            {(
              [
                { id: 'facts', label: 'Facts', icon: FileText },
                { id: 'exhibits', label: 'Exhibits', icon: FolderOpen },
                { id: 'statutes', label: 'Statutes', icon: BookOpen },
              ] as const
            ).map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`flex items-center justify-center gap-1.5 rounded-md py-2 text-xs font-medium transition ${
                  tab === id
                    ? 'bg-[#131A2A] text-[#C8A253] shadow'
                    : 'text-[#94A3B8] hover:text-[#F3F4F6]'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>

          {/* Scrollable read-only content */}
          <div className="flex-1 space-y-3 overflow-y-auto p-4 text-xs leading-relaxed">
            {tab === 'facts' && (
              <>
                <div className="rounded-lg border border-[#C8A253]/25 bg-[#0B0F19]/70 p-3">
                  <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#C8A253]">
                    Issues Framed
                  </p>
                  <ol className="list-decimal space-y-1.5 pl-4 text-[#F3F4F6]">
                    {activeCase.issues_framed.map((issue, idx) => (
                      <li key={idx}>{issue}</li>
                    ))}
                  </ol>
                </div>

                <div className="space-y-2">
                  <p className="text-[10px] font-semibold uppercase tracking-widest text-[#94A3B8]">
                    Material Facts
                  </p>
                  {activeCase.fictional_facts.map((fact, idx) => (
                    <div
                      key={idx}
                      className="rounded-lg border border-white/5 bg-[#0B0F19]/50 p-3 text-[#E5E7EB]"
                    >
                      <span className="mr-1.5 font-semibold text-[#C8A253]">{idx + 1}.</span>
                      {fact}
                    </div>
                  ))}
                </div>
              </>
            )}

            {tab === 'exhibits' && (
              <div className="space-y-2.5">
                {activeCase.evidence.map((ex) => (
                  <div
                    key={ex.exhibit_id}
                    className="rounded-lg border border-white/10 bg-[#0B0F19]/60 p-3"
                  >
                    <div className="mb-1 flex items-center justify-between">
                      <span className="rounded bg-[#C8A253]/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-[#C8A253]">
                        {ex.exhibit_id}
                      </span>
                      <span className="text-[10px] uppercase tracking-wider text-[#94A3B8]">
                        {ex.offered_by}
                      </span>
                    </div>
                    <h4 className="mb-1 font-semibold text-[#F3F4F6]">{ex.title}</h4>
                    <p className="text-[#CBD5E1]">{ex.summary}</p>
                  </div>
                ))}
              </div>
            )}

            {tab === 'statutes' && (
              <div className="space-y-2.5">
                {activeCase.legal_sources.map((src) => (
                  <div
                    key={src.source_id}
                    className="rounded-lg border border-white/10 bg-[#0B0F19]/60 p-3"
                  >
                    <div className="mb-1 flex items-center justify-between gap-2">
                      <span className="font-semibold text-[#C8A253]">{src.citation}</span>
                      <span className="shrink-0 rounded border border-emerald-400/30 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] uppercase text-emerald-300">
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
        </motion.aside>
      )}
    </AnimatePresence>
  )
}
