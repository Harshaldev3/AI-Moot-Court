import { AlertCircle, WifiOff } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CaseDossierDrawer } from './components/Courtroom/CaseDossierDrawer'
import { CitationModal } from './components/Courtroom/CitationModal'
import { CourtroomStage } from './components/Courtroom/CourtroomStage'
import { DeliberationOverlay } from './components/Courtroom/DeliberationOverlay'
import { TopCourtroomBar } from './components/Courtroom/TopCourtroomBar'
import { TranscriptPanel } from './components/Courtroom/TranscriptPanel'
import { useCourtroomAudio } from './hooks/useCourtroomAudio'
import { useHearingSession } from './hooks/useHearingSession'
import { Dashboard } from './pages/Dashboard'
import { Preparation } from './pages/Preparation'
import { Results } from './pages/Results'
import { playFloorCue, playGavelKnock } from './utils/courtroomSfx'
import type {
  EvaluationPayload,
  EvaluationReport,
  MootCase,
  PrepBrief,
  Side,
  SpeakerRole,
  TranscriptTurn,
} from './types/courtroom'

export default function App() {
  const [revealedTurnIds, setRevealedTurnIds] = useState<Set<string>>(() => new Set())
  const reprimandSfxPlayedRef = useRef<Set<string>>(new Set())
  const isMutedRef = useRef(false)
  const revealTurn = useCallback((turnId: string) => {
    setRevealedTurnIds((prev) => {
      if (prev.has(turnId)) return prev
      const next = new Set(prev)
      next.add(turnId)
      return next
    })
  }, [])

  const audio = useCourtroomAudio({
    onTurnPlaybackStart: revealTurn,
  })
  isMutedRef.current = audio.isMuted
  const session = useHearingSession({
    onAudioChunk: audio.enqueueAudioChunk,
    onPlayFiller: audio.playFillerClip,
  })

  // Play single gavel knock once when a revealed Judge turn is a BENCH_REPRIMAND
  useEffect(() => {
    const turns = session.hearingState?.transcript ?? []
    for (const turn of turns) {
      if (
        turn.speaker === 'ai_judge' &&
        turn.intervention_type === 'BENCH_REPRIMAND' &&
        revealedTurnIds.has(turn.turn_id) &&
        !reprimandSfxPlayedRef.current.has(turn.turn_id)
      ) {
        reprimandSfxPlayedRef.current.add(turn.turn_id)
        playGavelKnock(1, isMutedRef.current)
      }
    }
  }, [session.hearingState?.transcript, revealedTurnIds])

  // Track session changes so resumed/refreshed hearings reveal previously saved turns immediately
  const [lastSyncedSessionId, setLastSyncedSessionId] = useState<string | null>(null)
  useEffect(() => {
    const state = session.hearingState
    if (!state) {
      if (lastSyncedSessionId !== null) {
        setLastSyncedSessionId(null)
        setRevealedTurnIds(new Set())
      }
      return
    }
    if (state.session_id !== lastSyncedSessionId) {
      setLastSyncedSessionId(state.session_id)
      // Reveal all existing persisted turns on initial load/resume
      setRevealedTurnIds(new Set(state.transcript.map((t) => t.turn_id)))
      return
    }
    // Always reveal the human user's own turns immediately
    const newHumanIds = state.transcript
      .filter((t) => t.speaker === 'human' && !revealedTurnIds.has(t.turn_id))
      .map((t) => t.turn_id)
    if (newHumanIds.length > 0) {
      setRevealedTurnIds((prev) => {
        const next = new Set(prev)
        newHumanIds.forEach((id) => next.add(id))
        return next
      })
    }
  }, [session.hearingState, lastSyncedSessionId, revealedTurnIds])

  const revealAllTurns = useCallback(() => {
    const allIds = session.hearingState?.transcript.map((t) => t.turn_id) ?? []
    setRevealedTurnIds(new Set(allIds))
  }, [session.hearingState?.transcript])

  const handleSkipAudio = useCallback(() => {
    audio.stopAllPlayback()
    revealAllTurns()
  }, [audio, revealAllTurns])

  const visibleTranscript = useMemo(() => {
    const all = session.hearingState?.transcript ?? []
    return all.filter((t) => t.speaker === 'human' || revealedTurnIds.has(t.turn_id))
  }, [session.hearingState?.transcript, revealedTurnIds])

  const hasUnrevealedAiTurns = useMemo(() => {
    const all = session.hearingState?.transcript ?? []
    return all.some((t) => t.speaker !== 'human' && !revealedTurnIds.has(t.turn_id))
  }, [session.hearingState?.transcript, revealedTurnIds])

  // Do NOT show Hearing Adjourned banner until final AI audio turn finishes playing
  const stageForDisplay = useMemo(() => {
    const state = session.hearingState
    if (!state) return null
    const waitingForFinalAudio =
      state.current_stage === 'COMPLETED' && (audio.isPlaying || hasUnrevealedAiTurns)
    return {
      ...state,
      transcript: visibleTranscript,
      current_stage: waitingForFinalAudio ? 'CLOSING_AI' : state.current_stage,
    }
  }, [session.hearingState, visibleTranscript, audio.isPlaying, hasUnrevealedAiTurns])

  const [prepSelection, setPrepSelection] = useState<{
    selectedCase: MootCase
    selectedSide: Side
  } | null>(null)
  const [dossierOpen, setDossierOpen] = useState(false)
  const [selectedCitation, setSelectedCitation] = useState<string | null>(null)
  const [evaluationReport, setEvaluationReport] = useState<EvaluationReport | null>(null)
  const [evaluationTranscript, setEvaluationTranscript] = useState<TranscriptTurn[]>([])
  const [evaluationError, setEvaluationError] = useState<string | null>(null)
  const [isGeneratingEvaluation, setIsGeneratingEvaluation] = useState(false)

  const handleContinueToPrep = (selectedCase: MootCase, side: Side) => {
    session.setErrorMessage(null)
    setPrepSelection({ selectedCase, selectedSide: side })
  }

  const handleEnterCourtroom = async (prepBrief?: PrepBrief) => {
    if (!prepSelection) return
    setEvaluationReport(null)
    setEvaluationTranscript([])
    await audio.unlockAudio()
    const ok = await session.startHearing(
      prepSelection.selectedCase.case_id,
      prepSelection.selectedSide,
      prepBrief,
    )
    if (ok) {
      setPrepSelection(null)
    }
  }

  const handleResumeHearing = async (sessionId: string) => {
    setEvaluationReport(null)
    setEvaluationTranscript([])
    await audio.unlockAudio()
    await session.resumeHearing(sessionId)
  }

  const handleViewExistingScorecard = async (sessionId: string) => {
    setIsGeneratingEvaluation(true)
    session.setErrorMessage(null)
    try {
      const resp = await fetch(`/evaluations/${sessionId}`)
      if (!resp.ok) {
        throw new Error('Could not load scorecard for this session.')
      }
      const data = (await resp.json()) as EvaluationPayload
      setEvaluationReport(data.evaluation)
      setEvaluationTranscript(data.transcript ?? [])
    } catch (err) {
      session.setErrorMessage(
        err instanceof Error ? err.message : 'Could not load scorecard.',
      )
    } finally {
      setIsGeneratingEvaluation(false)
    }
  }

  const handleGenerateEvaluation = async () => {
    const sid = session.hearingState?.session_id
    if (!sid || isGeneratingEvaluation) return
    audio.stopMicCapture()
    audio.stopAllPlayback()
    playGavelKnock(2, audio.isMuted)
    setIsGeneratingEvaluation(true)
    setEvaluationError(null)
    session.setErrorMessage(null)
    try {
      const resp = await fetch(`/evaluations/${sid}/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force: false }),
      })
      if (!resp.ok) {
        const err = (await resp.json().catch(() => ({}))) as { detail?: string }
        throw new Error(
          err.detail ?? 'The Bench could not complete the formal judgment right now. Please retry.',
        )
      }
      const data = (await resp.json()) as EvaluationPayload
      setEvaluationReport(data.evaluation)
      setEvaluationTranscript(
        data.transcript?.length ? data.transcript : (session.hearingState?.transcript ?? []),
      )
      playGavelKnock(2, audio.isMuted)
    } catch (err) {
      setEvaluationError(
        err instanceof Error
          ? err.message
          : 'The Bench could not complete the formal judgment right now. Please retry.',
      )
    } finally {
      setIsGeneratingEvaluation(false)
    }
  }

  const handleTakeFloor = async () => {
    const ok = await audio.startMicCapture((pcmChunk) => {
      session.sendAudioChunk(pcmChunk)
    })
    if (ok) {
      playFloorCue('start', audio.isMuted)
      session.sendTakeFloor()
    }
  }

  const handleYieldFloor = () => {
    playFloorCue('stop', audio.isMuted)
    audio.stopMicCapture()
    session.sendYieldFloor()
  }

  const handleSubmitText = (text: string) => {
    void audio.unlockAudio()
    audio.stopAllPlayback()
    session.sendYieldFloor(text)
  }

  const handleExit = () => {
    audio.stopMicCapture()
    audio.stopAllPlayback()
    setEvaluationReport(null)
    setEvaluationTranscript([])
    setPrepSelection(null)
    session.resetSession()
  }

  // 1. Judgment & Scorecard Screen
  if (evaluationReport) {
    return (
      <Results
        evaluation={evaluationReport}
        transcript={evaluationTranscript}
        onReturnToCases={handleExit}
      />
    )
  }

  // 2. Concise Argument Prep Screen
  if (!session.hearingState && prepSelection) {
    return (
      <Preparation
        selectedCase={prepSelection.selectedCase}
        selectedSide={prepSelection.selectedSide}
        isStarting={session.isStarting}
        onBack={() => setPrepSelection(null)}
        onEnterCourtroom={(brief) => void handleEnterCourtroom(brief)}
      />
    )
  }

  // 3. Practice Dashboard (Landing)
  if (!session.hearingState || !session.activeCase) {
    return (
      <Dashboard
        cases={session.cases}
        isLoadingCases={session.isLoadingCases}
        errorMessage={session.errorMessage}
        onContinueToPrep={handleContinueToPrep}
        onResumeHearing={(sid) => void handleResumeHearing(sid)}
        onViewScorecard={(sid) => void handleViewExistingScorecard(sid)}
      />
    )
  }

  // 4. Live 3-Character Courtroom Stage
  const focusedSpeaker: SpeakerRole =
    audio.isPlaying && audio.playingMeta
      ? audio.playingMeta.speaker
      : session.hearingState.active_speaker

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#0B0F19] text-[#F3F4F6]">
      <TopCourtroomBar
        activeCase={session.activeCase}
        hearingState={session.hearingState}
        remainingSeconds={session.remainingSeconds}
        isMuted={audio.isMuted}
        dossierOpen={dossierOpen}
        isGeneratingEvaluation={isGeneratingEvaluation}
        onToggleMute={audio.toggleMute}
        onToggleDossier={() => setDossierOpen((v) => !v)}
        onEvaluateEarly={() => void handleGenerateEvaluation()}
        onExitSession={handleExit}
      />

      {/* Only show subtle reconnect banner if disconnected */}
      {session.connectionStatus === 'reconnecting' && (
        <div className="flex items-center justify-center gap-2 border-b border-amber-400/30 bg-amber-500/10 px-4 py-1.5 text-xs text-amber-300">
          <WifiOff className="h-3.5 w-3.5 animate-pulse" />
          Reconnecting to courtroom...
        </div>
      )}
      {evaluationError && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EF4444]/40 bg-[#EF4444]/15 px-4 py-2 text-xs text-[#FCA5A5]">
          <span className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            {evaluationError}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={isGeneratingEvaluation}
              onClick={() => void handleGenerateEvaluation()}
              className="rounded-md border border-[#C8A253]/60 bg-[#C8A253] px-3 py-1 text-[11px] font-semibold text-[#0B0F19] transition hover:bg-[#D5B267] disabled:opacity-50"
            >
              Retry Evaluation
            </button>
            <button
              type="button"
              onClick={() => setEvaluationError(null)}
              className="text-[11px] underline hover:text-white"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}
      {session.errorMessage && (
        <div className="flex items-center justify-between border-b border-[#EF4444]/30 bg-[#EF4444]/10 px-4 py-1.5 text-xs text-[#FCA5A5]">
          <span className="flex items-center gap-2">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            {session.errorMessage}
          </span>
          <button
            type="button"
            onClick={() => session.setErrorMessage(null)}
            className="text-[11px] underline hover:text-white"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Main courtroom workspace + collapsible right Case Dossier */}
      <div className="relative flex flex-1 overflow-hidden">
        <main className="flex flex-1 flex-col gap-3 overflow-hidden p-3 sm:p-4">
          <CourtroomStage
            activeCase={session.activeCase}
            hearingState={stageForDisplay ?? session.hearingState}
            focusedSpeaker={focusedSpeaker}
            isPlaying={audio.isPlaying}
            playingMeta={audio.playingMeta}
            audioAmplitude={audio.amplitude}
            isCapturingMic={audio.isCapturingMic}
            micAmplitude={audio.micAmplitude}
            micError={audio.micError}
            isProcessingTurn={session.isProcessingTurn}
            isGeneratingEvaluation={isGeneratingEvaluation}
            partialTranscript={session.partialTranscript}
            onTakeFloor={() => void handleTakeFloor()}
            onYieldFloor={handleYieldFloor}
            onSubmitText={handleSubmitText}
            onSkipAudio={handleSkipAudio}
            onSelectCitation={setSelectedCitation}
            onViewScorecard={() => void handleGenerateEvaluation()}
          />
          <TranscriptPanel
            transcript={visibleTranscript}
            onSelectCitation={setSelectedCitation}
          />
        </main>

        <CaseDossierDrawer
          open={dossierOpen}
          activeCase={session.activeCase}
          onClose={() => setDossierOpen(false)}
        />
      </div>

      <CitationModal
        citationQuery={selectedCitation}
        activeCase={session.activeCase}
        onClose={() => setSelectedCitation(null)}
      />

      <DeliberationOverlay open={isGeneratingEvaluation} />
    </div>
  )
}
