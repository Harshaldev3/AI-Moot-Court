/**
 * Zero-dependency Web Audio API synthesizer for subtle courtroom sound effects.
 * Safe in headless/restricted browsers; never uses external audio files or looping music.
 */

let sharedSfxCtx: AudioContext | null = null

function getSfxContext(): AudioContext | null {
  if (typeof window === 'undefined') return null
  try {
    if (!sharedSfxCtx || sharedSfxCtx.state === 'closed') {
      const Ctx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
      if (!Ctx) return null
      sharedSfxCtx = new Ctx()
    }
    if (sharedSfxCtx.state === 'suspended') {
      void sharedSfxCtx.resume()
    }
    return sharedSfxCtx
  } catch {
    return null
  }
}

function scheduleSingleGavelKnock(ctx: AudioContext, startTime: number): void {
  // 1. Woody resonant body thud (~160-280Hz damped sine)
  const osc = ctx.createOscillator()
  const oscGain = ctx.createGain()
  osc.type = 'triangle'
  osc.frequency.setValueAtTime(240, startTime)
  osc.frequency.exponentialRampToValueAtTime(155, startTime + 0.09)
  osc.frequency.exponentialRampToValueAtTime(125, startTime + 0.2)

  oscGain.gain.setValueAtTime(0.0001, startTime)
  oscGain.gain.linearRampToValueAtTime(0.24, startTime + 0.006)
  oscGain.gain.exponentialRampToValueAtTime(0.0001, startTime + 0.21)

  osc.connect(oscGain)
  oscGain.connect(ctx.destination)
  osc.start(startTime)
  osc.stop(startTime + 0.22)

  // 2. Short low-pass filtered impact transient (crisp wooden click)
  const bufferSize = Math.floor(ctx.sampleRate * 0.035)
  const noiseBuffer = ctx.createBuffer(1, bufferSize, ctx.sampleRate)
  const data = noiseBuffer.getChannelData(0)
  for (let i = 0; i < bufferSize; i++) {
    data[i] = (Math.random() * 2 - 1) * Math.exp(-i / (bufferSize * 0.28))
  }

  const noise = ctx.createBufferSource()
  noise.buffer = noiseBuffer

  const filter = ctx.createBiquadFilter()
  filter.type = 'lowpass'
  filter.frequency.setValueAtTime(920, startTime)
  filter.Q.setValueAtTime(2.2, startTime)

  const noiseGain = ctx.createGain()
  noiseGain.gain.setValueAtTime(0.22, startTime)
  noiseGain.gain.exponentialRampToValueAtTime(0.0001, startTime + 0.035)

  noise.connect(filter)
  filter.connect(noiseGain)
  noiseGain.connect(ctx.destination)
  noise.start(startTime)
  noise.stop(startTime + 0.04)
}

export function playGavelKnock(count: 1 | 2 = 2, muted = false): void {
  if (muted) return
  try {
    const ctx = getSfxContext()
    if (!ctx) return
    const now = ctx.currentTime + 0.01
    scheduleSingleGavelKnock(ctx, now)
    if (count === 2) {
      scheduleSingleGavelKnock(ctx, now + 0.23)
    }
  } catch {
    // Fail silently if audio context is unavailable
  }
}

export function playFloorCue(state: 'start' | 'stop', muted = false): void {
  if (muted) return
  try {
    const ctx = getSfxContext()
    if (!ctx) return
    const now = ctx.currentTime + 0.005

    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'sine'

    if (state === 'start') {
      osc.frequency.setValueAtTime(440, now)
      osc.frequency.exponentialRampToValueAtTime(587, now + 0.045)
    } else {
      osc.frequency.setValueAtTime(523, now)
      osc.frequency.exponentialRampToValueAtTime(392, now + 0.045)
    }

    gain.gain.setValueAtTime(0.0001, now)
    gain.gain.linearRampToValueAtTime(0.075, now + 0.008)
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.05)

    osc.connect(gain)
    gain.connect(ctx.destination)
    osc.start(now)
    osc.stop(now + 0.055)
  } catch {
    // Fail silently if audio context is unavailable
  }
}
