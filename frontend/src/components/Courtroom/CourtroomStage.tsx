import { AnimatePresence, motion } from 'framer-motion'
import {
  AlertTriangle,
  BookOpen,
  Gavel,
  Keyboard,
  Loader2,
  Mic,
  MicOff,
  Scale,
  Send,
  Square,
  User,
} from 'lucide-react'
import { useState } from 'react'
import type {
  ActivePlaybackMeta,
  HearingStage,
  HearingState,
  MootCase,
  Side,
  SpeakerRole,
  TranscriptTurn,
} from '../../types/courtroom'

interface CourtroomStageProps {
  activeCase: MootCase
  hearingState: HearingState
  focusedSpeaker: SpeakerRole
  isPlaying: boolean
  playingMeta: ActivePlaybackMeta | null
  audioAmplitude: number
  isCapturingMic: boolean
  micAmplitude: number
  micError: string | null
  isProcessingTurn: boolean
  isGeneratingEvaluation?: boolean
  partialTranscript: string
  onTakeFloor: () => void
  onYieldFloor: () => void
  onSubmitText: (text: string) => void
  onSkipAudio?: () => void
  onSelectCitation?: (citation: string) => void
  onViewScorecard?: () => void
}

function getLatestTurnBySpeaker(
  transcript: TranscriptTurn[],
  speaker: SpeakerRole,
): TranscriptTurn | undefined {
  for (let i = transcript.length - 1; i >= 0; i--) {
    if (transcript[i].speaker === speaker) return transcript[i]
  }
  return undefined
}

function formatInterventionLabel(raw?: string | null): string {
  if (!raw) return 'Bench Observation'
  return raw
    .toLowerCase()
    .split('_')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ')
}

function humanizeStageLabel(stage: HearingStage, humanSide: Side, aiSide: Side): string {
  const cap = (s: Side) => s.charAt(0).toUpperCase() + s.slice(1)
  const map: Record<HearingStage, string> = {
    OPENING_HUMAN: `Opening Statement — ${cap(humanSide)}`,
    OPENING_AI: `Opening Statement — ${cap(aiSide)}`,
    MAIN_HUMAN: `Main Submission — ${cap(humanSide)}`,
    JUDICIAL_QUESTION_HUMAN: `Bench Question — ${cap(humanSide)}`,
    MAIN_AI: `Main Submission — ${cap(aiSide)}`,
    JUDICIAL_QUESTION_AI: `Bench Question — ${cap(aiSide)}`,
    REBUTTAL_HUMAN: `Rebuttal — ${cap(humanSide)}`,
    REBUTTAL_AI: `Sur-Rebuttal — ${cap(aiSide)}`,
    CLOSING_HUMAN: `Closing Prayer — ${cap(humanSide)}`,
    CLOSING_AI: `Closing Prayer — ${cap(aiSide)}`,
    COMPLETED: 'Hearing Concluded',
  }
  return map[stage]
}

interface PortraitFrameProps {
  src: string
  alt: string
  sizeClass: string
  ringColor: string
  glowShadow: string
  isActive: boolean
  isAudible: boolean
  amplitude: number
  fallbackIcon: 'judge' | 'opponent' | 'user'
  imgClassName?: string
}

function PortraitFrame({
  src,
  alt,
  sizeClass,
  ringColor,
  glowShadow,
  isActive,
  isAudible,
  amplitude,
  fallbackIcon,
  imgClassName = 'object-cover object-top',
}: PortraitFrameProps) {
  const [failed, setFailed] = useState(false)
  const pulseScale = isAudible ? 1 + amplitude * 0.16 : isActive ? 1.02 : 1
  const outerScale = isAudible ? 1 + amplitude * 0.28 : 1

  return (
    <div className="relative flex items-center justify-center">
      <motion.div
        animate={{
          scale: outerScale,
          opacity: isAudible ? 0.35 + amplitude * 0.45 : isActive ? 0.16 : 0,
        }}
        transition={{ duration: 0.09, ease: 'easeOut' }}
        className={`pointer-events-none absolute -inset-2 rounded-full border ${ringColor}`}
      />
      <motion.div
        animate={{
          scale: pulseScale,
          opacity: isAudible ? 0.65 + amplitude * 0.35 : isActive ? 0.5 : 0.15,
        }}
        transition={{ duration: 0.08, ease: 'easeOut' }}
        className={`pointer-events-none absolute -inset-1 rounded-full border-2 ${ringColor}`}
        style={{ boxShadow: isActive ? glowShadow : 'none' }}
      />

      <div
        className={`relative overflow-hidden rounded-full bg-[#0B0F19] ring-1 ring-white/10 ${sizeClass}`}
      >
        {!failed ? (
          <img
            src={src}
            alt={alt}
            onError={() => setFailed(true)}
            className={`h-full w-full ${imgClassName} transition-transform duration-300`}
            draggable={false}
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center bg-gradient-to-b from-[#1A2338] to-[#0B0F19] text-[#C8A253]/80">
            {fallbackIcon === 'judge' && <Gavel className="h-9 w-9" />}
            {fallbackIcon === 'opponent' && <Scale className="h-8 w-8 text-blue-300/80" />}
            {fallbackIcon === 'user' && <User className="h-8 w-8 text-emerald-300/80" />}
          </div>
        )}
        <div className="pointer-events-none absolute inset-0 rounded-full shadow-[inset_0_0_22px_rgba(11,15,25,0.82)]" />
      </div>
    </div>
  )
}

export function CourtroomStage({
  activeCase,
  hearingState,
  focusedSpeaker,
  isPlaying,
  playingMeta,
  audioAmplitude,
  isCapturingMic,
  micAmplitude,
  micError,
  isProcessingTurn,
  isGeneratingEvaluation = false,
  partialTranscript,
  onTakeFloor,
  onYieldFloor,
  onSubmitText,
  onSkipAudio,
  onSelectCitation,
  onViewScorecard,
}: CourtroomStageProps) {
  const [inputMode, setInputMode] = useState<'voice' | 'text'>('voice')
  const [draftText, setDraftText] = useState('')

  const isCompleted = hearingState.current_stage === 'COMPLETED'
  const isAiSpeaking =
    isPlaying &&
    playingMeta !== null &&
    (playingMeta.speaker === 'ai_advocate' || playingMeta.speaker === 'ai_judge')
  const isHumanTurnReady =
    !isCompleted &&
    !isProcessingTurn &&
    !isAiSpeaking &&
    (hearingState.active_speaker === 'human' || hearingState.awaiting_human_answer)

  const humanSide = hearingState.human_side as Side
  const aiSide = hearingState.ai_side as Side
  const humanSideInfo = activeCase.sides[humanSide]
  const aiSideInfo = activeCase.sides[aiSide]

  const isJudgeActive = focusedSpeaker === 'ai_judge'
  const isOpponentActive = focusedSpeaker === 'ai_advocate'
  const isUserActive = focusedSpeaker === 'human'

  const isJudgeSpeaking = isPlaying && playingMeta?.speaker === 'ai_judge'
  const isOpponentSpeaking = isPlaying && playingMeta?.speaker === 'ai_advocate'

  const latestJudgeTurn = getLatestTurnBySpeaker(hearingState.transcript, 'ai_judge')
  const latestAdvocateTurn = getLatestTurnBySpeaker(hearingState.transcript, 'ai_advocate')
  const latestHumanTurn = getLatestTurnBySpeaker(hearingState.transcript, 'human')

  const stageLabel = humanizeStageLabel(hearingState.current_stage, humanSide, aiSide)

  const handleTextSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const trimmed = draftText.trim()
    if (!trimmed || !isHumanTurnReady) return
    onSubmitText(trimmed)
    setDraftText('')
  }

  return (
    <div className="relative flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl border border-[#C8A253]/20 bg-[#0B0F19]">
      {/* Ambient courtroom architecture background layer */}
      <div className="pointer-events-none absolute inset-0 z-0 h-full w-full overflow-hidden">
        <div
          className="absolute inset-0 h-full w-full scale-105 bg-cover bg-center opacity-30 blur-[2px] mix-blend-luminosity"
          style={{ backgroundImage: "url('/images/courtroom-ambient-bg.png')" }}
        />
        <div className="absolute inset-0 bg-gradient-to-b from-[#111827]/60 via-[#0B0F19]/85 to-[#080B13]/95" />
        <div className="absolute left-1/2 top-0 h-[62%] w-[76%] -translate-x-1/2 rounded-b-[50%] border-x border-b border-[#C8A253]/10 bg-[radial-gradient(ellipse_at_top,rgba(200,162,83,0.10),transparent_70%)]" />
        <div className="absolute left-6 top-0 h-full w-px bg-gradient-to-b from-[#C8A253]/15 via-[#C8A253]/5 to-transparent" />
        <div className="absolute right-6 top-0 h-full w-px bg-gradient-to-b from-[#C8A253]/15 via-[#C8A253]/5 to-transparent" />
      </div>

      {/* SCROLLABLE 3-CHARACTER STAGE AREA (never clips on 13"-15" laptops) */}
      <div className="relative z-10 min-h-0 flex-1 overflow-y-auto px-4 pt-3 pb-3 sm:px-6">
        {/* Stage phase header */}
        <div className="mb-2 flex items-center justify-center">
          <span className="rounded-full border border-[#C8A253]/30 bg-[#131A2A]/85 px-3.5 py-1 text-[11px] font-medium tracking-wide text-[#E5E7EB] backdrop-blur">
            {hearingState.awaiting_human_answer
              ? `Respond to the Bench — ${humanSideInfo.label}`
              : stageLabel}
          </span>
        </div>

        {/* 3-CHARACTER TRIANGULAR COURTROOM STAGE */}
        <div className="mx-auto flex w-full max-w-5xl flex-col items-center gap-3 lg:gap-4">
          {/* TOP CENTER (ELEVATED): THE BENCH (JUDGE) — compacted for laptop height */}
          <motion.div
            animate={{
              scale: isJudgeActive ? 1.03 : 0.96,
              opacity: isJudgeActive ? 1 : 0.62,
            }}
            transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
            className="flex w-full max-w-2xl flex-col items-center"
          >
            {/* Intervention pill, gavel badge & red Unverified Citation Flag */}
            <div className="mb-1.5 flex min-h-[24px] flex-wrap items-center justify-center gap-1.5">
              {(isJudgeActive || latestJudgeTurn?.intervention_type) && (
                <>
                  <motion.span
                    animate={{ rotate: isJudgeSpeaking ? [-16, 8, -3, 0] : 0 }}
                    transition={{ duration: 0.45 }}
                    className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-[#C8A253]/50 bg-[#C8A253]/15 text-[#C8A253]"
                  >
                    <Gavel className="h-3 w-3" />
                  </motion.span>
                  <span className="rounded-full border border-[#C8A253]/40 bg-[#C8A253]/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-[#C8A253]">
                    {playingMeta?.isFiller
                      ? 'Bench Directive'
                      : formatInterventionLabel(latestJudgeTurn?.intervention_type)}
                  </span>
                </>
              )}
              {latestJudgeTurn && latestJudgeTurn.flagged_citations.length > 0 && (
                <span className="inline-flex items-center gap-1 rounded-full border border-[#EF4444]/70 bg-[#EF4444]/20 px-2.5 py-0.5 text-[10px] font-semibold text-[#FCA5A5] shadow-[0_0_12px_rgba(239,68,68,0.28)]">
                  <AlertTriangle className="h-3 w-3" />
                  Unverified Citation Flagged
                </span>
              )}
            </div>

            <PortraitFrame
              src="/avatars/judge.png"
              alt="Hon'ble Bench"
              sizeClass="h-24 w-24 lg:h-28 lg:w-28"
              ringColor="border-[#C8A253]"
              glowShadow="0 0 32px rgba(200,162,83,0.4)"
              isActive={isJudgeActive}
              isAudible={isJudgeSpeaking}
              amplitude={audioAmplitude}
              fallbackIcon="judge"
            />

            <div className="relative z-10 -mt-2 flex h-6 w-56 items-center justify-center rounded-t-lg border-x border-t border-[#C8A253]/65 bg-gradient-to-b from-[#2E2016] to-[#160F0B] shadow-lg sm:w-64">
              <span className="font-serif text-[10px] font-semibold uppercase tracking-[0.16em] text-[#E5C983]">
                Hon&apos;ble Bench
              </span>
            </div>
            <div className="z-10 h-1.5 w-64 rounded-b border-x border-b border-[#C8A253]/30 bg-[#0F0A07] sm:w-72" />

            {/* Concise Bench caption card (max-h-24 scrollable when not actively speaking) */}
            <AnimatePresence mode="wait">
              {(isJudgeSpeaking || (isJudgeActive && latestJudgeTurn) || (hearingState.awaiting_human_answer && latestJudgeTurn)) && (
                <motion.div
                  key={isJudgeSpeaking ? (playingMeta?.turnId ?? 'judge-live') : latestJudgeTurn?.turn_id ?? 'judge-cap'}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.25 }}
                  className={`mt-2 w-full max-w-xl overflow-y-auto rounded-xl border border-[#C8A253]/35 bg-[#131A2A]/95 px-4 py-2 text-center shadow-xl backdrop-blur ${
                    isJudgeSpeaking ? 'max-h-36' : 'max-h-24'
                  }`}
                >
                  <p className="font-serif text-xs leading-relaxed text-[#F3F4F6] sm:text-[13px]">
                    &ldquo;
                    {isJudgeSpeaking
                      ? (playingMeta?.fullText || playingMeta?.text)
                      : latestJudgeTurn?.text ?? 'The Court is in session. Counsel may proceed.'}
                    &rdquo;
                  </p>
                  {latestJudgeTurn && latestJudgeTurn.cited_sources.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap justify-center gap-1">
                      {latestJudgeTurn.cited_sources.map((src) => (
                        <button
                          key={`judge-cite-${src}`}
                          type="button"
                          onClick={() => onSelectCitation?.(src)}
                          className="inline-flex items-center gap-1 rounded-full border border-[#C8A253]/45 bg-[#0B0F19] px-2 py-0.5 text-[10px] text-[#E5C983] transition hover:border-[#C8A253] hover:bg-[#C8A253]/15"
                          title="Click to verify legal authority"
                        >
                          <BookOpen className="h-2.5 w-2.5" />
                          {src}
                        </button>
                      ))}
                    </div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>
          </motion.div>

          {/* MIDDLE ROW: OPPOSING COUNSEL (LEFT) vs YOUR COUNSEL (ALWAYS RIGHT) */}
          <div className="grid w-full grid-cols-1 items-start gap-3 md:grid-cols-2 md:gap-6">
            {/* MIDDLE-LEFT: OPPOSING COUNSEL */}
            <motion.div
              animate={{
                scale: isOpponentActive ? 1.02 : 0.97,
                opacity: isOpponentActive ? 1 : 0.6,
              }}
              transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
              className="flex flex-col items-center rounded-2xl border border-white/[0.08] bg-[#131A2A]/45 px-4 py-3 backdrop-blur-sm"
            >
              <PortraitFrame
                src="/avatars/opponent.png"
                alt={`${aiSideInfo.label} — Opposing Counsel`}
                sizeClass="h-20 w-20 sm:h-24 sm:w-24"
                ringColor="border-blue-400"
                glowShadow="0 0 30px rgba(96,165,250,0.38)"
                isActive={isOpponentActive}
                isAudible={isOpponentSpeaking}
                amplitude={audioAmplitude}
                fallbackIcon="opponent"
              />

              <div className="-mt-2 z-10 rounded-lg border border-blue-400/35 bg-[#11192B] px-3 py-0.5 text-center shadow-md">
                <p className="text-[11px] font-semibold tracking-wide text-blue-200">
                  {aiSideInfo.label} — Opposing Counsel
                </p>
              </div>

              {/* Clickable Verified Citation Badges */}
              {(() => {
                const activeCites =
                  isOpponentSpeaking && playingMeta?.citedSources && playingMeta.citedSources.length > 0
                    ? playingMeta.citedSources
                    : latestAdvocateTurn?.cited_sources ?? []
                if (activeCites.length === 0) return null
                return (
                  <div className="mt-2 flex flex-wrap items-center justify-center gap-1.5">
                    {activeCites.slice(0, 4).map((src, idx) => (
                      <motion.button
                        key={`${isOpponentSpeaking ? playingMeta?.turnId : latestAdvocateTurn?.turn_id}-${src}`}
                        type="button"
                        onClick={() => onSelectCitation?.(src)}
                        initial={{ opacity: 0, y: 6, scale: 0.94 }}
                        animate={{ opacity: 1, y: 0, scale: 1 }}
                        transition={{ delay: idx * 0.06, duration: 0.22 }}
                        title="Click to verify legal authority"
                        className="inline-flex items-center gap-1 rounded-full border border-[#C8A253]/45 bg-[#0B0F19]/90 px-2.5 py-0.5 text-[10px] text-[#E5E7EB] transition hover:border-[#C8A253] hover:bg-[#C8A253]/15"
                      >
                        <BookOpen className="h-2.5 w-2.5 text-[#C8A253]" />
                        {src}
                      </motion.button>
                    ))}
                  </div>
                )
              })()}

              {/* Full scrollable Opponent caption */}
              <div className="mt-2 max-h-28 w-full overflow-y-auto rounded-xl border border-blue-400/20 bg-[#0B0F19]/85 px-3.5 py-2 text-center">
                <p className="text-xs leading-relaxed text-[#E5E7EB]">
                  {isOpponentSpeaking
                    ? (playingMeta?.fullText || playingMeta?.text)
                    : latestAdvocateTurn?.text ?? 'Opposing counsel is seated and ready to respond.'}
                </p>
              </div>
            </motion.div>

            {/* MIDDLE-RIGHT: YOUR COUNSEL (ALWAYS ON THE RIGHT) */}
            <motion.div
              animate={{
                scale: isUserActive ? 1.02 : 0.97,
                opacity: isUserActive ? 1 : 0.65,
              }}
              transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
              className="flex flex-col items-center rounded-2xl border border-[#C8A253]/20 bg-[#131A2A]/50 px-4 py-3 backdrop-blur-sm"
            >
              <PortraitFrame
                src="/avatars/user_counsel.png"
                alt={`${humanSideInfo.label} — You`}
                sizeClass="h-20 w-20 sm:h-24 sm:w-24"
                ringColor={isCapturingMic ? 'border-emerald-400' : 'border-[#C8A253]'}
                glowShadow={
                  isCapturingMic
                    ? '0 0 34px rgba(52,211,153,0.45)'
                    : '0 0 28px rgba(200,162,83,0.34)'
                }
                isActive={isUserActive || isCapturingMic}
                isAudible={isCapturingMic}
                amplitude={micAmplitude}
                fallbackIcon="user"
              />

              <div className="-mt-2 z-10 rounded-lg border border-emerald-400/40 bg-[#0F1E22] px-3 py-0.5 text-center shadow-md">
                <p className="text-[11px] font-semibold tracking-wide text-emerald-200">
                  {humanSideInfo.label} — You
                </p>
              </div>

              {/* Prominent red anti-hallucination citation warning if user cited an unverified law */}
              {latestHumanTurn && latestHumanTurn.flagged_citations.length > 0 && (
                <div className="mt-2 flex flex-wrap justify-center gap-1">
                  {latestHumanTurn.flagged_citations.map((bad) => (
                    <span
                      key={`user-bad-${bad}`}
                      className="inline-flex items-center gap-1 rounded-full border border-[#EF4444]/70 bg-[#EF4444]/20 px-2.5 py-0.5 text-[10px] font-semibold text-[#FCA5A5]"
                    >
                      <AlertTriangle className="h-3 w-3" />
                      Unverified Citation Flagged: {bad}
                    </span>
                  ))}
                </div>
              )}

              {/* Live transcript preview */}
              <div className="mt-2 max-h-28 min-h-[54px] w-full overflow-y-auto rounded-xl border border-white/10 bg-[#0B0F19]/85 px-3.5 py-2 text-center">
                {isProcessingTurn ? (
                  <p className="flex items-center justify-center gap-2 text-xs text-[#C8A253]">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    The Bench is considering your submission...
                  </p>
                ) : partialTranscript ? (
                  <p className="text-xs leading-relaxed text-[#F3F4F6]">{partialTranscript}</p>
                ) : isCapturingMic ? (
                  <p className="flex items-center justify-center gap-2 text-xs text-emerald-300">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
                    You have the floor — speak clearly...
                  </p>
                ) : (
                  <p className="text-xs leading-relaxed text-[#94A3B8]">
                    {latestHumanTurn
                      ? `"${latestHumanTurn.text}"`
                      : 'Your podium is ready. Take the floor when you wish to address the Bench.'}
                  </p>
                )}
              </div>
            </motion.div>
          </div>
        </div>
      </div>

      {/* STICKY / PINNED BOTTOM ACTION BAR — ALWAYS 100% VISIBLE AT EVERY STAGE */}
      <div className="relative z-20 shrink-0 border-t border-[#C8A253]/20 bg-[#0E1422]/95 px-4 py-2.5 backdrop-blur sm:px-6">
        <div className="mx-auto flex w-full max-w-5xl flex-col gap-2">
          {micError && (
            <div className="flex items-center justify-center gap-1.5 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-1.5 text-[11px] text-[#FCA5A5]">
              <MicOff className="h-3.5 w-3.5 shrink-0" />
              <span>{micError}</span>
            </div>
          )}

          {isCompleted ? (
            <div className="flex flex-col items-center justify-between gap-2.5 sm:flex-row">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#C8A253]/20 text-[#C8A253]">
                  <Gavel className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-[#F3F4F6]">Hearing Adjourned</h3>
                  <p className="text-[11px] text-[#94A3B8]">
                    {isGeneratingEvaluation
                      ? 'The Bench is preparing the formal judgment...'
                      : `All ${hearingState.transcript.length} submissions recorded. Ready for judgment and scorecard.`}
                  </p>
                </div>
              </div>
              <button
                type="button"
                disabled={isGeneratingEvaluation}
                onClick={onViewScorecard}
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-[#C8A253] px-5 py-2 text-sm font-semibold text-[#0B0F19] shadow-[0_0_20px_rgba(200,162,83,0.3)] transition hover:bg-[#D5B267] disabled:cursor-wait disabled:opacity-70"
              >
                {isGeneratingEvaluation ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Preparing Judgment...
                  </>
                ) : (
                  <>
                    <Scale className="h-4 w-4" />
                    View Judgment &amp; Scorecard
                  </>
                )}
              </button>
            </div>
          ) : inputMode === 'voice' ? (
            <div className="flex items-center justify-end gap-2.5">
              {/* Live mic equalizer dot when speaking */}
              {isCapturingMic && (
                <div className="mr-auto flex items-center gap-1.5 text-xs text-emerald-300">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
                  <span>Recording — click Yield Floor when done</span>
                </div>
              )}

              {isCapturingMic ? (
                <button
                  type="button"
                  onClick={onYieldFloor}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#EF4444] px-6 py-2.5 text-sm font-semibold text-white shadow-[0_0_22px_rgba(239,68,68,0.45)] transition hover:bg-red-500"
                >
                  <Square className="h-3.5 w-3.5 fill-current" />
                  Yield Floor
                </button>
              ) : isAiSpeaking && onSkipAudio ? (
                <button
                  type="button"
                  onClick={onSkipAudio}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-blue-400/50 bg-blue-500/15 px-5 py-2.5 text-sm font-semibold text-blue-200 transition hover:bg-blue-500/25"
                >
                  <Square className="h-3 w-3 fill-current" />
                  Skip Audio
                </button>
              ) : (
                <button
                  type="button"
                  disabled={!isHumanTurnReady}
                  onClick={onTakeFloor}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#C8A253] px-6 py-2.5 text-sm font-semibold text-[#0B0F19] shadow-[0_0_20px_rgba(200,162,83,0.28)] transition hover:bg-[#D5B267] disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {isProcessingTurn ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Reviewing...
                    </>
                  ) : (
                    <>
                      <Mic className="h-4 w-4" />
                      Take the Floor
                    </>
                  )}
                </button>
              )}

              <div className="flex shrink-0 items-center rounded-xl border border-white/10 bg-[#0B0F19] p-1">
                <button
                  type="button"
                  onClick={() => setInputMode('voice')}
                  className="flex items-center gap-1 rounded-lg bg-[#C8A253] px-2.5 py-1.5 text-[11px] font-semibold text-[#0B0F19]"
                >
                  <Mic className="h-3 w-3" />
                  Voice
                </button>
                <button
                  type="button"
                  onClick={() => setInputMode('text')}
                  className="flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[11px] font-medium text-[#94A3B8] transition hover:text-[#F3F4F6]"
                >
                  <Keyboard className="h-3 w-3" />
                  Text
                </button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleTextSubmit} className="flex flex-col gap-2 sm:flex-row sm:items-center">
              <div className="flex shrink-0 items-center rounded-lg border border-white/10 bg-[#0B0F19] p-1">
                <button
                  type="button"
                  onClick={() => setInputMode('voice')}
                  className="flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium text-[#94A3B8] transition hover:text-[#F3F4F6]"
                >
                  <Mic className="h-3.5 w-3.5" />
                  Voice
                </button>
                <button
                  type="button"
                  onClick={() => setInputMode('text')}
                  className="flex items-center gap-1 rounded-md bg-[#C8A253] px-2.5 py-1.5 text-xs font-semibold text-[#0B0F19]"
                >
                  <Keyboard className="h-3.5 w-3.5" />
                  Text
                </button>
              </div>

              <input
                type="text"
                value={draftText}
                disabled={!isHumanTurnReady}
                onChange={(e) => setDraftText(e.target.value)}
                placeholder={
                  isProcessingTurn
                    ? 'The Bench is reviewing your submission...'
                    : 'My Lords, with respect, under Article 19(1)(a)...'
                }
                className="flex-1 rounded-lg border border-white/10 bg-[#0B0F19] px-3.5 py-2 text-sm text-[#F3F4F6] placeholder-[#94A3B8]/60 focus:border-[#C8A253]/60 focus:outline-none disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={!isHumanTurnReady || !draftText.trim()}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#C8A253] px-5 py-2 text-sm font-semibold text-[#0B0F19] transition hover:bg-[#D5B267] disabled:cursor-not-allowed disabled:opacity-45"
              >
                <Send className="h-4 w-4" />
                Submit Argument
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  )
}
