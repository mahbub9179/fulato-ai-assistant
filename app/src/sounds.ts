/** Lightweight Web Audio API UI sound effects (Siri/Apple-style soft glass chimes).
 *  Zero external audio files; gracefully no-ops when AudioContext is unavailable.
 */

let _ctx: AudioContext | null = null

function getCtx(): AudioContext | null {
  try {
    const AC = window.AudioContext || (window as any).webkitAudioContext
    if (!AC) return null
    if (!_ctx) _ctx = new AC()
    if (_ctx.state === 'suspended') {
      _ctx.resume().catch(() => {})
    }
    return _ctx
  } catch {
    return null
  }
}

function playTone(
  freq: number,
  duration: number,
  opts: {
    delay?: number
    gain?: number
    type?: OscillatorType
    endFreq?: number
  } = {},
) {
  const ctx = getCtx()
  if (!ctx) return
  try {
    const now = ctx.currentTime + (opts.delay || 0)
    const osc = ctx.createOscillator()
    const g = ctx.createGain()
    osc.type = opts.type || 'sine'
    osc.frequency.setValueAtTime(freq, now)
    if (opts.endFreq) {
      osc.frequency.exponentialRampToValueAtTime(opts.endFreq, now + duration)
    }
    const peak = opts.gain ?? 0.08
    g.gain.setValueAtTime(0.0001, now)
    g.gain.linearRampToValueAtTime(peak, now + 0.015)
    g.gain.exponentialRampToValueAtTime(0.0001, now + duration)
    osc.connect(g)
    g.connect(ctx.destination)
    osc.start(now)
    osc.stop(now + duration + 0.02)
  } catch {}
}

/** Luminous ascending glass chime when opening FULATO Pilot. */
export function playPilotOpen() {
  playTone(523.25, 0.16, { delay: 0, gain: 0.075, type: 'sine', endFreq: 587.33 })
  playTone(783.99, 0.24, { delay: 0.065, gain: 0.085, type: 'sine', endFreq: 880.0 })
  playTone(1567.98, 0.18, { delay: 0.08, gain: 0.025, type: 'triangle' })
}

/** Gentle descending chime when closing FULATO Pilot. */
export function playPilotClose() {
  playTone(659.25, 0.13, { delay: 0, gain: 0.06, type: 'sine', endFreq: 523.25 })
  playTone(440.0, 0.16, { delay: 0.06, gain: 0.05, type: 'sine' })
}

/** Crisp modern soft pop when sending a message. */
export function playSendSound() {
  playTone(460, 0.085, { delay: 0, gain: 0.065, type: 'sine', endFreq: 720 })
  playTone(920, 0.07, { delay: 0.02, gain: 0.022, type: 'triangle' })
}

/** Warm two-note chime when a reply arrives. */
export function playReceiveSound() {
  playTone(587.33, 0.12, { delay: 0, gain: 0.055, type: 'sine' })
  playTone(880.0, 0.18, { delay: 0.07, gain: 0.05, type: 'sine' })
}

/** Subtle soft muted tap when cancelling generation. */
export function playCancelSound() {
  playTone(340, 0.09, { delay: 0, gain: 0.055, type: 'sine', endFreq: 220 })
}

/** Delicate click for Pro Mode / sidebar toggles. */
export function playToggleSound(on = true) {
  playTone(on ? 540 : 420, 0.06, { delay: 0, gain: 0.04, type: 'sine', endFreq: on ? 680 : 340 })
}
