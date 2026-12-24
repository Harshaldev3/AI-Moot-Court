import { useCallback, useEffect, useRef, useState } from 'react'
import type { ActivePlaybackMeta, AudioChunkPayload } from '../types/courtroom'

const TARGET_SAMPLE_RATE = 16000

function downsampleToInt16Pcm(input: Float32Array, inputSampleRate: number): ArrayBuffer {
  const ratio = inputSampleRate / TARGET_SAMPLE_RATE
  const outputLength = Math.max(1, Math.floor(input.length / ratio))
  const pcm16 = new Int16Array(outputLength)

  for (let i = 0; i < outputLength; i++) {
    const start = Math.floor(i * ratio)
    const end = Math.min(input.length, Math.floor((i + 1) * ratio))
    let sum = 0
    let count = 0
    for (let j = start; j < end; j++) {
      sum += input[j]
      count++
    }
    const sample = count > 0 ? sum / count : input[start] ?? 0
    const clamped = Math.max(-1, Math.min(1, sample))
    pcm16[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff
  }
  return pcm16.buffer
}

function base64ToArrayBuffer(b64: string): ArrayBuffer {
  const binary = window.atob(b64)
  const len = binary.length
  const bytes = new Uint8Array(len)
  for (let i = 0; i < len; i++) {
    bytes[i] = binary.charCodeAt(i)
  }
  return bytes.buffer
}

interface QueuedAudioItem {
  meta: ActivePlaybackMeta
  arrayBuffer?: ArrayBuffer
  url?: string
  fallbackToBrowser: boolean
}

interface UseCourtroomAudioOptions {
  onTurnPlaybackStart?: (turnId: string) => void
}

export function useCourtroomAudio(options?: UseCourtroomAudioOptions) {
  const onTurnPlaybackStartRef = useRef(options?.onTurnPlaybackStart)
  onTurnPlaybackStartRef.current = options?.onTurnPlaybackStart
  const audioCtxRef = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)
  const sourceRef = useRef<AudioBufferSourceNode | null>(null)
  const rafRef = useRef<number | null>(null)
  const simPulseTimerRef = useRef<number | null>(null)

  const micStreamRef = useRef<MediaStream | null>(null)
  const micSourceRef = useRef<MediaStreamAudioSourceNode | null>(null)
  const processorRef = useRef<ScriptProcessorNode | null>(null)

  const queueRef = useRef<QueuedAudioItem[]>([])
  const playingRef = useRef<boolean>(false)
  const playingIsFillerRef = useRef<boolean>(false)
  const mutedRef = useRef<boolean>(false)

  const [isUnlocked, setIsUnlocked] = useState(false)
  const [isCapturingMic, setIsCapturingMic] = useState(false)
  const [micError, setMicError] = useState<string | null>(null)
  const [amplitude, setAmplitude] = useState(0)
  const [micAmplitude, setMicAmplitude] = useState(0)
  const [isPlaying, setIsPlaying] = useState(false)
  const [playingMeta, setPlayingMeta] = useState<ActivePlaybackMeta | null>(null)
  const [isMuted, setIsMuted] = useState(false)

  const ensureAudioContext = useCallback((): AudioContext => {
    if (!audioCtxRef.current || audioCtxRef.current.state === 'closed') {
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
      const ctx = new Ctx()
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 256
      analyser.smoothingTimeConstant = 0.78
      analyser.connect(ctx.destination)
      audioCtxRef.current = ctx
      analyserRef.current = analyser
    }
    return audioCtxRef.current
  }, [])

  const unlockAudio = useCallback(async () => {
    try {
      const ctx = ensureAudioContext()
      if (ctx.state === 'suspended') {
        await ctx.resume()
      }
      setIsUnlocked(true)
    } catch {
      // Browser may defer unlock until next user gesture
    }
  }, [ensureAudioContext])

  const stopAmplitudeLoop = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    if (simPulseTimerRef.current !== null) {
      window.clearInterval(simPulseTimerRef.current)
      simPulseTimerRef.current = null
    }
  }, [])

  const startAnalyserLoop = useCallback(() => {
    stopAmplitudeLoop()
    const analyser = analyserRef.current
    if (!analyser) return
    const bins = new Uint8Array(analyser.frequencyBinCount)

    const tick = () => {
      analyser.getByteFrequencyData(bins)
      let sum = 0
      for (let i = 0; i < bins.length; i++) {
        sum += bins[i]
      }
      const norm = Math.min(1, sum / (bins.length * 105))
      setAmplitude(norm)
      rafRef.current = requestAnimationFrame(tick)
    }
    rafRef.current = requestAnimationFrame(tick)
  }, [stopAmplitudeLoop])

  const startSimulatedPulse = useCallback(() => {
    stopAmplitudeLoop()
    let phase = 0
    simPulseTimerRef.current = window.setInterval(() => {
      phase += 0.45
      const level = 0.35 + 0.35 * Math.abs(Math.sin(phase)) + 0.15 * Math.sin(phase * 2.1)
      setAmplitude(Math.min(1, Math.max(0.12, level)))
    }, 65)
  }, [stopAmplitudeLoop])

  const processNextInQueue = useCallback(async () => {
    if (playingRef.current) return
    const next = queueRef.current.shift()
    if (!next) {
      setIsPlaying(false)
      setPlayingMeta(null)
      setAmplitude(0)
      stopAmplitudeLoop()
      return
    }

    playingRef.current = true
    playingIsFillerRef.current = Boolean(next.meta.isFiller)
    setIsPlaying(true)
    setPlayingMeta(next.meta)
    if (!next.meta.isFiller && next.meta.turnId) {
      onTurnPlaybackStartRef.current?.(next.meta.turnId)
    }

    const finishItem = () => {
      stopAmplitudeLoop()
      playingRef.current = false
      playingIsFillerRef.current = false
      void processNextInQueue()
    }

    if (mutedRef.current) {
      window.setTimeout(finishItem, 250)
      return
    }

    // Try Web Audio buffer playback for backend-synthesized audio or cached fillers
    if (!next.fallbackToBrowser && (next.arrayBuffer || next.url)) {
      try {
        const ctx = ensureAudioContext()
        if (ctx.state === 'suspended') {
          await ctx.resume()
        }
        let rawBuffer = next.arrayBuffer
        if (!rawBuffer && next.url) {
          const resp = await fetch(next.url)
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
          rawBuffer = await resp.arrayBuffer()
        }
        if (!rawBuffer || rawBuffer.byteLength === 0) {
          throw new Error('Empty audio payload')
        }
        const decoded = await ctx.decodeAudioData(rawBuffer.slice(0))
        const src = ctx.createBufferSource()
        src.buffer = decoded
        src.connect(analyserRef.current ?? ctx.destination)
        sourceRef.current = src
        src.onended = () => {
          sourceRef.current = null
          finishItem()
        }
        startAnalyserLoop()
        src.start(0)
        return
      } catch {
        // Fall through cleanly to browser speechSynthesis
      }
    }

    // Zero-fail browser speechSynthesis fallback
    if (typeof window !== 'undefined' && 'speechSynthesis' in window && next.meta.text.trim()) {
      try {
        window.speechSynthesis.cancel()
        const utterance = new SpeechSynthesisUtterance(next.meta.text)
        // Prefer any available Indian English (en-IN) voice
        const voices = window.speechSynthesis.getVoices()
        const indianVoice = voices.find((v) => v.lang.toLowerCase().startsWith('en-in'))
        if (indianVoice) {
          utterance.voice = indianVoice
        }
        utterance.lang = indianVoice?.lang || 'en-IN'
        utterance.rate = 0.88
        utterance.pitch = next.meta.role === 'judge' ? 0.86 : 1.04
        utterance.onend = () => finishItem()
        utterance.onerror = () => finishItem()
        startSimulatedPulse()
        window.speechSynthesis.speak(utterance)
        return
      } catch {
        finishItem()
        return
      }
    }

    finishItem()
  }, [ensureAudioContext, startAnalyserLoop, startSimulatedPulse, stopAmplitudeLoop])

  const enqueueAudioChunk = useCallback(
    (payload: AudioChunkPayload) => {
      // Preempt any cached filler clip immediately when real AI turn audio arrives
      if (playingIsFillerRef.current) {
        if (sourceRef.current) {
          try {
            sourceRef.current.onended = null
            sourceRef.current.stop()
          } catch {
            // ignore
          }
          sourceRef.current = null
        }
        queueRef.current = []
        playingRef.current = false
        playingIsFillerRef.current = false
        stopAmplitudeLoop()
      }

      const meta: ActivePlaybackMeta = {
        turnId: payload.turn_id,
        speaker: payload.speaker,
        role: payload.role,
        text: payload.text,
        fullText: payload.full_text ?? payload.text,
        citedSources: payload.cited_sources ?? [],
        providerUsed: payload.provider_used,
      }
      queueRef.current.push({
        meta,
        arrayBuffer: payload.audio_base64 ? base64ToArrayBuffer(payload.audio_base64) : undefined,
        fallbackToBrowser: payload.fallback_to_browser || !payload.audio_base64,
      })
      void processNextInQueue()
    },
    [processNextInQueue, stopAmplitudeLoop],
  )

  const playFillerClip = useCallback(
    (url: string, text: string) => {
      // Only play filler immediately when queue is idle
      if (playingRef.current || queueRef.current.length > 0) return
      queueRef.current.push({
        meta: {
          turnId: 'filler',
          speaker: 'ai_judge',
          role: 'judge',
          text,
          providerUsed: 'cache',
          isFiller: true,
        },
        url,
        fallbackToBrowser: false,
      })
      void processNextInQueue()
    },
    [processNextInQueue],
  )

  const stopAllPlayback = useCallback(() => {
    queueRef.current = []
    playingRef.current = false
    if (sourceRef.current) {
      try {
        sourceRef.current.onended = null
        sourceRef.current.stop()
      } catch {
        // ignore if already stopped
      }
      sourceRef.current = null
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }
    stopAmplitudeLoop()
    setIsPlaying(false)
    setPlayingMeta(null)
    setAmplitude(0)
  }, [stopAmplitudeLoop])

  const stopMicCapture = useCallback(() => {
    if (processorRef.current) {
      processorRef.current.disconnect()
      processorRef.current.onaudioprocess = null
      processorRef.current = null
    }
    if (micSourceRef.current) {
      micSourceRef.current.disconnect()
      micSourceRef.current = null
    }
    if (micStreamRef.current) {
      micStreamRef.current.getTracks().forEach((track) => track.stop())
      micStreamRef.current = null
    }
    setIsCapturingMic(false)
    setMicAmplitude(0)
  }, [])

  const startMicCapture = useCallback(
    async (onPcmChunk: (pcm16Buffer: ArrayBuffer) => void): Promise<boolean> => {
      setMicError(null)
      if (!navigator.mediaDevices?.getUserMedia) {
        setMicError('Microphone access is unavailable in this browser. Switch to Text mode.')
        return false
      }
      try {
        await unlockAudio()
        stopAllPlayback()
        const ctx = ensureAudioContext()
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        })
        micStreamRef.current = stream
        const source = ctx.createMediaStreamSource(stream)
        micSourceRef.current = source

        const processor = ctx.createScriptProcessor(4096, 1, 1)
        processorRef.current = processor

        processor.onaudioprocess = (event) => {
          const input = event.inputBuffer.getChannelData(0)
          // Compute RMS level for live podium mic ring
          let sumSq = 0
          for (let i = 0; i < input.length; i++) {
            sumSq += input[i] * input[i]
          }
          const rms = Math.sqrt(sumSq / input.length)
          setMicAmplitude(Math.min(1, rms * 5.2))

          const pcm16 = downsampleToInt16Pcm(input, ctx.sampleRate)
          onPcmChunk(pcm16)
        }

        // Route through silent gain so mic audio isn't echoed to speakers
        const silentGain = ctx.createGain()
        silentGain.gain.value = 0
        source.connect(processor)
        processor.connect(silentGain)
        silentGain.connect(ctx.destination)

        setIsCapturingMic(true)
        return true
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Microphone permission denied.'
        setMicError(`${message} You can switch to Text mode anytime.`)
        stopMicCapture()
        return false
      }
    },
    [ensureAudioContext, stopAllPlayback, stopMicCapture, unlockAudio],
  )

  const toggleMute = useCallback(() => {
    setIsMuted((prev) => {
      const next = !prev
      mutedRef.current = next
      if (next && typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel()
      }
      return next
    })
  }, [])

  useEffect(() => {
    return () => {
      stopMicCapture()
      stopAllPlayback()
      if (audioCtxRef.current && audioCtxRef.current.state !== 'closed') {
        void audioCtxRef.current.close()
      }
    }
  }, [stopAllPlayback, stopMicCapture])

  return {
    isUnlocked,
    unlockAudio,
    isCapturingMic,
    micError,
    setMicError,
    amplitude,
    micAmplitude,
    isPlaying,
    playingMeta,
    isMuted,
    toggleMute,
    startMicCapture,
    stopMicCapture,
    enqueueAudioChunk,
    playFillerClip,
    stopAllPlayback,
  }
}
