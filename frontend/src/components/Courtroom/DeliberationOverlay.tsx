import { AnimatePresence, motion } from 'framer-motion'
import { Gavel, Scale } from 'lucide-react'
import { useEffect, useState } from 'react'

interface DeliberationOverlayProps {
  open: boolean
}

const DELIBERATION_STEPS = [
  'Reviewing complete hearing transcript...',
  'Auditing cited statutes and precedents...',
  'Evaluating advocacy across the 100-point rubric...',
  'Drafting Formal Judgment & Scorecard...',
]

export function DeliberationOverlay({ open }: DeliberationOverlayProps) {
  const [stepIndex, setStepIndex] = useState(0)

  useEffect(() => {
    if (!open) {
      setStepIndex(0)
      return
    }
    const timer = window.setInterval(() => {
      setStepIndex((prev) => (prev + 1) % DELIBERATION_STEPS.length)
    }, 3500)
    return () => window.clearInterval(timer)
  }, [open])

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          key="deliberation-overlay"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.25 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B0F19]/85 px-4 backdrop-blur-md"
          role="dialog"
          aria-modal="true"
          aria-label="The Bench Is Deliberating"
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.94, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 8 }}
            transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
            className="flex w-full max-w-md flex-col items-center rounded-2xl border border-[#C8A253]/35 bg-[#131A2A] px-8 py-9 text-center shadow-[0_0_60px_rgba(200,162,83,0.14)]"
          >
            {/* Subtle animated gold gavel & scale emblem */}
            <div className="relative mb-5 flex h-16 w-16 items-center justify-center">
              <motion.div
                animate={{ scale: [1, 1.24, 1], opacity: [0.35, 0.12, 0.35] }}
                transition={{ duration: 2.2, repeat: Infinity, ease: 'easeInOut' }}
                className="absolute inset-0 rounded-full border border-[#C8A253]/60"
              />
              <div className="relative flex h-14 w-14 items-center justify-center rounded-full border border-[#C8A253]/50 bg-[#C8A253]/12 text-[#C8A253]">
                <motion.div
                  animate={{ rotate: [-6, 6, -6] }}
                  transition={{ duration: 2.4, repeat: Infinity, ease: 'easeInOut' }}
                >
                  <Gavel className="h-6 w-6" />
                </motion.div>
              </div>
              <Scale className="absolute -bottom-1 -right-1 h-4 w-4 text-[#E5C983]" />
            </div>

            <h2 className="font-serif text-xl font-semibold tracking-wide text-[#F3F4F6]">
              The Bench Is Deliberating
            </h2>

            <div className="mt-3 flex min-h-[28px] items-center justify-center">
              <AnimatePresence mode="wait">
                <motion.p
                  key={stepIndex}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.35 }}
                  className="text-sm text-[#CBD5E1]"
                >
                  {DELIBERATION_STEPS[stepIndex]}
                </motion.p>
              </AnimatePresence>
            </div>

            {/* Subtle progress dots */}
            <div className="mt-6 flex items-center gap-2">
              {DELIBERATION_STEPS.map((_, idx) => (
                <span
                  key={idx}
                  className={`h-1.5 rounded-full transition-all duration-500 ${
                    idx === stepIndex ? 'w-6 bg-[#C8A253]' : 'w-1.5 bg-white/15'
                  }`}
                />
              ))}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
