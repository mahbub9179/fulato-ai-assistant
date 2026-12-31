/** Studio-grade Web Audio API tactile sound design for FULATO.
 *
 *  Uses layered acoustic harmonics, dynamic low-pass filtering, micro-noise
 *  transients, and a subtle algorithmic room-air tail (zero external audio
 *  files, zero latency, gracefully no-ops when AudioContext is unavailable).
 *  Tuned in warm Fmaj9 / Cmaj9 pentatonic harmony so repeated clicks feel
 *  delightful and never fatiguing.
 */

let _ctx: AudioContext | null = null
let _master: GainNode | null = null
let _reverb: ConvolverNode | null = null
let _reverbSend: GainNode | null = null
let _noiseBuf: AudioBuffer | null = null

function getEngine(): {
  ctx: AudioContext
  dry: GainNode
  wet: GainNode
  noise: AudioBuffer
} | null {
  try {
    const AC = window.AudioContext || (window as any).webkitAudioContext
    if (!AC) return null
    if (!_ctx) {
      _ctx = new AC()

      // Soft master bus with gentle high-shelf warmth & limiter protection
      const comp = _ctx.createDynamicsCompressor()
      comp.threshold.value = -12
      comp.knee.value = 18
      comp.ratio.value = 4
      comp.attack.value = 0.003
      comp.release.value = 0.12
      comp.connect(_ctx.destination)

      const silk = _ctx.createBiquadFilter()
      silk.type = 'lowpass'
      silk.frequency.value = 6400
      silk.Q.value = 0.5
      silk.connect(comp)

      _master = _ctx.createGain()
      _master.gain.value = 0.92
      _master.connect(silk)

      // Subtle 240 ms silky room-air impulse response (gives glass/marimba depth)
      const sr = _ctx.sampleRate
      const irLen = Math.floor(sr * 0.24)
      const ir = _ctx.createBuffer(2, irLen, sr)
      for (let ch = 0; ch < 2; ch++) {
        const d = ir.getChannelData(ch)
        let prev = 0
        for (let i = 0; i < irLen; i++) {
          const env = Math.pow(1 - i / irLen, 2.8)
          const white = Math.random() * 2 - 1
          prev = prev * 0.65 + white * 0.35 // gentle low-pass damping in tail
          d[i] = prev * env * 0.22
        }
      }
      _reverb = _ctx.createConvolver()
      _reverb.buffer = ir

      _reverbSend = _ctx.createGain()
      _reverbSend.gain.value = 0.26
      _reverbSend.connect(_reverb)
      _reverb.connect(_master)

      // Short reusable noise buffer for organic tactile attack transients
      const nLen = Math.floor(sr * 0.04)
      _noiseBuf = _ctx.createBuffer(1, nLen, sr)
      const nd = _noiseBuf.getChannelData(0)
      for (let i = 0; i < nLen; i++) nd[i] = Math.random() * 2 - 1
    }
    if (_ctx.state === 'suspended') {
      _ctx.resume().catch(() => {})
    }
    return { ctx: _ctx, dry: _master!, wet: _reverbSend!, noise: _noiseBuf! }
  } catch {
    return null
  }
}

/** Organic glass-marimba bell voice with natural harmonic bloom and filter decay. */
function bellNote(
  freq: number,
  duration: number,
  opts: {
    delay?: number
    gain?: number
    endFreq?: number
    brightness?: number
    wet?: boolean
  } = {},
) {
  const eng = getEngine()
  if (!eng) return
  try {
    const { ctx, dry, wet } = eng
    const now = ctx.currentTime + (opts.delay || 0)
    const peak = opts.gain ?? 0.08
    const bright = opts.brightness ?? 3800

    // Per-note lowpass envelope (bright attack -> warm mellow decay)
    const lpf = ctx.createBiquadFilter()
    lpf.type = 'lowpass'
    lpf.frequency.setValueAtTime(bright, now)
    lpf.frequency.exponentialRampToValueAtTime(Math.max(550, freq * 1.4), now + duration)
    lpf.Q.value = 0.7

    const env = ctx.createGain()
    env.gain.setValueAtTime(0.0001, now)
    env.gain.linearRampToValueAtTime(peak, now + 0.005)
    env.gain.exponentialRampToValueAtTime(peak * 0.32, now + duration * 0.35)
    env.gain.exponentialRampToValueAtTime(0.0001, now + duration)

    lpf.connect(env)
    env.connect(dry)
    if (opts.wet !== false) env.connect(wet)

    // Fundamental + warm 2nd harmonic + delicate crystalline 3rd harmonic
    const partials: [number, number][] = [
      [1, 1.0],
      [2, 0.22],
      [3, 0.055],
    ]
    for (const [mult, ratio] of partials) {
      const osc = ctx.createOscillator()
      const pg = ctx.createGain()
      osc.type = 'sine'
      osc.frequency.setValueAtTime(freq * mult, now)
      if (opts.endFreq) {
        osc.frequency.exponentialRampToValueAtTime(opts.endFreq * mult, now + duration * 0.75)
      }
      pg.gain.setValueAtTime(ratio, now)
      if (mult > 1) {
        // Upper harmonics decay slightly faster like a real glass/wood bar
        pg.gain.exponentialRampToValueAtTime(0.001, now + duration * (0.65 / mult))
      }
      osc.connect(pg)
      pg.connect(lpf)
      osc.start(now)
      osc.stop(now + duration + 0.03)
    }
  } catch {}
}

/** Crisp 4 ms filtered tactile micro-transient (gives switches & sends physical feel). */
function microTick(centerFreq: number, gain = 0.035, delay = 0) {
  const eng = getEngine()
  if (!eng) return
  try {
    const { ctx, dry, noise } = eng
    const now = ctx.currentTime + delay
    const src = ctx.createBufferSource()
    src.buffer = noise

    const bp = ctx.createBiquadFilter()
    bp.type = 'bandpass'
    bp.frequency.setValueAtTime(centerFreq, now)
    bp.Q.value = 2.4

    const g = ctx.createGain()
    g.gain.setValueAtTime(0.0001, now)
    g.gain.linearRampToValueAtTime(gain, now + 0.0015)
    g.gain.exponentialRampToValueAtTime(0.0001, now + 0.014)

    src.connect(bp)
    bp.connect(g)
    g.connect(dry)
    src.start(now)
    src.stop(now + 0.02)
  } catch {}
}

/** Luminous Fmaj9 crystal bloom when opening FULATO Pilot. */
export function playPilotOpen() {
  microTick(2600, 0.022, 0)
  bellNote(587.33, 0.24, { delay: 0, gain: 0.068, endFreq: 659.25, brightness: 3400 })      // D5 -> E5 glide
  bellNote(880.0, 0.30, { delay: 0.052, gain: 0.075, brightness: 4600 })                    // A5
  bellNote(1174.66, 0.38, { delay: 0.105, gain: 0.062, brightness: 5400 })                  // D6
  bellNote(1760.0, 0.34, { delay: 0.13, gain: 0.022, brightness: 5800 })                    // A6 airy sparkle
}

/** Cozy descending velvet chime when closing FULATO Pilot. */
export function playPilotClose() {
  microTick(1600, 0.018, 0)
  bellNote(783.99, 0.19, { delay: 0, gain: 0.055, endFreq: 659.25, brightness: 2600 })      // G5 -> E5
  bellNote(523.25, 0.26, { delay: 0.065, gain: 0.05, brightness: 2000 })                    // C5 warm rest
}

/** Satisfying Apple-grade resonant bubble pop when sending a message. */
export function playSendSound() {
  microTick(2900, 0.032, 0)
  bellNote(390, 0.095, { delay: 0, gain: 0.072, endFreq: 698.46, brightness: 3200, wet: false })
  bellNote(1046.5, 0.12, { delay: 0.028, gain: 0.028, brightness: 4400 })
}

/** Warm, gentle marimba-glass resolve when an AI reply finishes. */
export function playReceiveSound() {
  bellNote(659.25, 0.18, { delay: 0, gain: 0.048, brightness: 2800 })                       // E5
  bellNote(987.77, 0.28, { delay: 0.068, gain: 0.052, brightness: 3600 })                   // B5
}

/** Polite soft felt thud when cancelling generation. */
export function playCancelSound() {
  microTick(950, 0.025, 0)
  bellNote(295, 0.11, { delay: 0, gain: 0.052, endFreq: 175, brightness: 1100, wet: false })
}

/** Precision Leica/Taptic mechanical switch click for Chat/Pro & Light/Dark toggles. */
export function playToggleSound(on = true) {
  microTick(on ? 3200 : 2100, 0.036, 0)
  bellNote(on ? 520 : 480, 0.065, {
    delay: 0.002,
    gain: 0.042,
    endFreq: on ? 780 : 330,
    brightness: on ? 3200 : 2000,
    wet: false,
  })
}

/** Ultra-delicate silk tap for subtle UI buttons. */
export function playClickSound() {
  microTick(2800, 0.024, 0)
  bellNote(620, 0.042, { delay: 0, gain: 0.026, endFreq: 740, brightness: 2400, wet: false })
}
