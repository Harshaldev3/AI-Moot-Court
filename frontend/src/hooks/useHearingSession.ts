import { useCallback, useEffect, useRef, useState } from 'react'
import type {
  AudioChunkPayload,
  ConnectionStatus,
  FillerClipInfo,
  HearingStage,
  HearingState,
  MootCase,
  PrepBrief,
  ProviderStatus,
  Side,
  SpeakerRole,
  TranscriptTurn,
} from '../types/courtroom'

const SESSION_STORAGE_KEY = 'ai_moot_court_active_session_id'

function getWsUrl(path: string): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}${path}`
}

interface UseHearingSessionOptions {
  onAudioChunk: (chunk: AudioChunkPayload) => void
  onPlayFiller: (url: string, text: string) => void
}

export function useHearingSession({ onAudioChunk, onPlayFiller }: UseHearingSessionOptions) {
  const [cases, setCases] = useState<MootCase[]>([])
  const [activeCase, setActiveCase] = useState<MootCase | null>(null)
  const [hearingState, setHearingState] = useState<HearingState | null>(null)
  const [fillerClips, setFillerClips] = useState<Record<string, FillerClipInfo>>({})
  const [providerStatus, setProviderStatus] = useState<ProviderStatus>({})
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>('disconnected')
  const [isLoadingCases, setIsLoadingCases] = useState(true)
  const [isStarting, setIsStarting] = useState(false)
  const [isProcessingTurn, setIsProcessingTurn] = useState(false)
  const [partialTranscript, setPartialTranscript] = useState('')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [remainingSeconds, setRemainingSeconds] = useState(0)

  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimerRef = useRef<number | null>(null)
  const manualCloseRef = useRef(false)
  const activeSessionIdRef = useRef<string | null>(null)
  const pendingAiTurnsRef = useRef<TranscriptTurn[]>([])
  const onAudioChunkRef = useRef(onAudioChunk)
  const onPlayFillerRef = useRef(onPlayFiller)

  onAudioChunkRef.current = onAudioChunk
  onPlayFillerRef.current = onPlayFiller

  const flushPendingAiTurn = useCallback((turnId: string) => {
    const idx = pendingAiTurnsRef.current.findIndex((t) => t.turn_id === turnId)
    if (idx === -1) return
    const [readyTurn] = pendingAiTurnsRef.current.splice(idx, 1)
    setHearingState((prev) => {
      if (!prev) return prev
      if (prev.transcript.some((t) => t.turn_id === readyTurn.turn_id)) return prev
      return { ...prev, transcript: [...prev.transcript, readyTurn] }
    })
  }, [])

  const flushAllPendingAiTurns = useCallback(() => {
    if (pendingAiTurnsRef.current.length === 0) return
    const toFlush = [...pendingAiTurnsRef.current]
    pendingAiTurnsRef.current = []
    setHearingState((prev) => {
      if (!prev) return prev
      const existingIds = new Set(prev.transcript.map((t) => t.turn_id))
      const fresh = toFlush.filter((t) => !existingIds.has(t.turn_id))
      if (fresh.length === 0) return prev
      return { ...prev, transcript: [...prev.transcript, ...fresh] }
    })
  }, [])

  const closeSocket = useCallback(() => {
    manualCloseRef.current = true
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current)
      reconnectTimerRef.current = null
    }
    if (wsRef.current) {
      wsRef.current.onclose = null
      wsRef.current.close()
      wsRef.current = null
    }
    setConnectionStatus('disconnected')
  }, [])

  const connectAudioSocket = useCallback(
    (sessionId: string, isReconnect = false) => {
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN && activeSessionIdRef.current === sessionId) {
        return
      }
      if (wsRef.current) {
        wsRef.current.onclose = null
        wsRef.current.close()
      }

      manualCloseRef.current = false
      activeSessionIdRef.current = sessionId
      setConnectionStatus(isReconnect ? 'reconnecting' : 'connecting')

      const ws = new WebSocket(getWsUrl(`/hearings/${sessionId}/audio-ws`))
      ws.binaryType = 'arraybuffer'
      wsRef.current = ws

      ws.onopen = () => {
        setConnectionStatus('connected')
        setErrorMessage(null)
      }

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data as string) as Record<string, unknown>
          const type = data.type as string

          if (type === 'state_sync') {
            const state = data.state as HearingState
            setHearingState(state)
            setRemainingSeconds(state.remaining_seconds)
            if (data.filler_clips) {
              setFillerClips(data.filler_clips as Record<string, FillerClipInfo>)
            }
            if (data.provider_status) {
              setProviderStatus(data.provider_status as ProviderStatus)
            } else if (state.provider_status) {
              setProviderStatus(state.provider_status)
            }
          } else if (type === 'floor_taken') {
            setPartialTranscript('')
            setErrorMessage(null)
          } else if (type === 'floor_yielded') {
            setIsProcessingTurn(true)
          } else if (type === 'partial_transcript') {
            setPartialTranscript((data.text as string) ?? '')
          } else if (type === 'final_transcript') {
            setPartialTranscript((data.text as string) ?? '')
          } else if (type === 'turn_update') {
            const turn = data.turn as TranscriptTurn
            // Always store turns in state; App filters visibleTranscript by revealedTurnIds
            // so AI turns only appear when their audio actually begins playing.
            setHearingState((prev) => {
              if (!prev) return prev
              if (prev.transcript.some((t) => t.turn_id === turn.turn_id)) return prev
              return { ...prev, transcript: [...prev.transcript, turn] }
            })
          } else if (type === 'stage_change') {
            const nextStage = data.current_stage as HearingStage
            const nextLabel = data.stage_label as string
            const nextSpeaker = data.active_speaker as SpeakerRole
            setHearingState((prev) => {
              if (!prev) return prev
              const stageMap: Record<HearingStage, number> = {
                OPENING_HUMAN: 90,
                OPENING_AI: 90,
                MAIN_HUMAN: 180,
                JUDICIAL_QUESTION_HUMAN: 90,
                MAIN_AI: 180,
                JUDICIAL_QUESTION_AI: 90,
                REBUTTAL_HUMAN: 90,
                REBUTTAL_AI: 90,
                CLOSING_HUMAN: 90,
                CLOSING_AI: 90,
                COMPLETED: 0,
              }
              const limit = stageMap[nextStage] ?? prev.time_limit_seconds
              if (prev.current_stage !== nextStage) {
                setRemainingSeconds(limit)
              }
              return {
                ...prev,
                current_stage: nextStage,
                stage_label: nextLabel,
                active_speaker: nextSpeaker,
                time_limit_seconds: limit,
                awaiting_human_answer: nextStage === 'JUDICIAL_QUESTION_HUMAN' && nextSpeaker === 'human',
                stage_status: nextStage === 'COMPLETED' ? 'completed' : 'active',
              }
            })
          } else if (type === 'audio_chunk') {
            const payload = data as unknown as AudioChunkPayload
            // Reveal caption synchronized with audio arrival/playback start
            flushPendingAiTurn(payload.turn_id)
            onAudioChunkRef.current(payload)
          } else if (type === 'provider_status') {
            // Flush any AI turn that had no audio chunks
            flushAllPendingAiTurns()
            setProviderStatus((data.provider_status as ProviderStatus) ?? {})
            setIsProcessingTurn(false)
            setPartialTranscript('')
          } else if (type === 'error') {
            flushAllPendingAiTurns()
            setErrorMessage((data.detail as string) ?? 'Unexpected courtroom error.')
            setIsProcessingTurn(false)
          }
        } catch {
          // ignore malformed non-JSON frame
        }
      }

      ws.onerror = () => {
        // onclose handles reconnect
      }

      ws.onclose = () => {
        wsRef.current = null
        if (manualCloseRef.current || activeSessionIdRef.current !== sessionId) {
          setConnectionStatus('disconnected')
          return
        }
        setConnectionStatus('reconnecting')
        reconnectTimerRef.current = window.setTimeout(() => {
          connectAudioSocket(sessionId, true)
        }, 2000)
      }
    },
    [],
  )

  const restoreSession = useCallback(
    async (sessionId: string, loadedCases?: MootCase[]) => {
      try {
        const resp = await fetch(`/hearings/${sessionId}`)
        if (!resp.ok) {
          sessionStorage.removeItem(SESSION_STORAGE_KEY)
          return false
        }
        const state = (await resp.json()) as HearingState
        setHearingState(state)
        setRemainingSeconds(state.remaining_seconds)
        setProviderStatus(state.provider_status ?? {})

        const match = (loadedCases ?? cases).find((c) => c.case_id === state.case_id)
        if (match) {
          setActiveCase(match)
        } else {
          const caseResp = await fetch(`/api/cases/${state.case_id}`)
          if (caseResp.ok) {
            setActiveCase((await caseResp.json()) as MootCase)
          }
        }
        connectAudioSocket(sessionId)
        return true
      } catch {
        return false
      }
    },
    [cases, connectAudioSocket],
  )

  // Initial load: fetch seeded cases, filler metadata, and attempt sessionStorage recovery
  useEffect(() => {
    let cancelled = false
    async function boot() {
      setIsLoadingCases(true)
      try {
        const [casesResp, fillersResp] = await Promise.all([
          fetch('/api/cases'),
          fetch('/api/voice/fillers'),
        ])
        if (cancelled) return
        const fetchedCases = casesResp.ok ? ((await casesResp.json()) as MootCase[]) : []
        setCases(fetchedCases)
        if (fillersResp.ok) {
          const fillerData = (await fillersResp.json()) as { fillers: Record<string, FillerClipInfo> }
          setFillerClips(fillerData.fillers ?? {})
        }

        const savedSessionId = sessionStorage.getItem(SESSION_STORAGE_KEY)
        if (savedSessionId) {
          await restoreSession(savedSessionId, fetchedCases)
        }
      } catch {
        if (!cancelled) {
          setErrorMessage('Could not reach backend API at http://127.0.0.1:8000. Ensure FastAPI is running.')
        }
      } finally {
        if (!cancelled) setIsLoadingCases(false)
      }
    }
    void boot()
    return () => {
      cancelled = true
      closeSocket()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Countdown ticker for active human stage
  useEffect(() => {
    if (!hearingState || hearingState.current_stage === 'COMPLETED' || isProcessingTurn) return
    const timer = window.setInterval(() => {
      setRemainingSeconds((prev) => (prev > 0 ? prev - 1 : 0))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [hearingState?.current_stage, hearingState?.session_id, isProcessingTurn])

  const startHearing = useCallback(
    async (caseId: string, humanSide: Side, prepBrief?: PrepBrief) => {
      setIsStarting(true)
      setErrorMessage(null)
      try {
        const resp = await fetch('/hearings/start', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            case_id: caseId,
            human_side: humanSide,
            ...(prepBrief ? { prep_brief: prepBrief } : {}),
          }),
        })
        if (!resp.ok) {
          const err = (await resp.json().catch(() => ({}))) as { detail?: string }
          throw new Error(err.detail ?? 'Could not convene the Bench. Please try again.')
        }
        const data = (await resp.json()) as { session_id: string; state: HearingState }
        sessionStorage.setItem(SESSION_STORAGE_KEY, data.session_id)
        const selected = cases.find((c) => c.case_id === caseId) ?? null
        setActiveCase(selected)
        setHearingState(data.state)
        setRemainingSeconds(data.state.remaining_seconds)
        setProviderStatus(data.state.provider_status ?? {})
        setPartialTranscript('')
        connectAudioSocket(data.session_id)
        return true
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : 'Failed to start hearing.')
        return false
      } finally {
        setIsStarting(false)
      }
    },
    [cases, connectAudioSocket],
  )

  const resumeHearing = useCallback(
    async (sessionId: string) => {
      setErrorMessage(null)
      sessionStorage.setItem(SESSION_STORAGE_KEY, sessionId)
      return restoreSession(sessionId, cases)
    },
    [cases, restoreSession],
  )

  const sendTakeFloor = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      setPartialTranscript('')
      wsRef.current.send(JSON.stringify({ type: 'take_floor' }))
      return true
    }
    setErrorMessage('Audio connection is not ready. Please wait for reconnect.')
    return false
  }, [])

  const sendAudioChunk = useCallback((pcmBuffer: ArrayBuffer) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(pcmBuffer)
    }
  }, [])

  const sendYieldFloor = useCallback(
    (textOverride?: string) => {
      if (wsRef.current?.readyState !== WebSocket.OPEN) {
        setErrorMessage('Connection lost. Waiting to reconnect...')
        return false
      }
      setIsProcessingTurn(true)
      setErrorMessage(null)

      // Zero premature Judge filler audio — wait cleanly for STT + citation check + real response
      wsRef.current.send(
        JSON.stringify({
          type: 'yield_floor',
          ...(textOverride ? { text_override: textOverride } : {}),
        }),
      )
      return true
    },
    [],
  )

  const resetSession = useCallback(() => {
    closeSocket()
    sessionStorage.removeItem(SESSION_STORAGE_KEY)
    activeSessionIdRef.current = null
    setHearingState(null)
    setActiveCase(null)
    setPartialTranscript('')
    setIsProcessingTurn(false)
    setErrorMessage(null)
  }, [closeSocket])

  return {
    cases,
    activeCase,
    hearingState,
    fillerClips,
    providerStatus,
    connectionStatus,
    isLoadingCases,
    isStarting,
    isProcessingTurn,
    partialTranscript,
    errorMessage,
    setErrorMessage,
    remainingSeconds,
    startHearing,
    resumeHearing,
    sendTakeFloor,
    sendAudioChunk,
    sendYieldFloor,
    resetSession,
  }
}
