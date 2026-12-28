import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Square, X } from 'lucide-react'
import { api, post, toast } from './api'
import { Logo, type FlowerMood } from './brand'

export type PilotMode = 'drive' | 'dry-run'

const WAKE_KEY = 'fulato.pilot_wake_name'

export function getPilotWakeName(): string {
  try {
    const v = localStorage.getItem(WAKE_KEY)
    return v === null ? 'FULATO' : v.trim()
  } catch {
    return 'FULATO'
  }
}

export function setPilotWakeName(name: string): string {
  const clean = (name || '').trim().slice(0, 32)
  try {
    localStorage.setItem(WAKE_KEY, clean)
  } catch {}
  window.dispatchEvent(new CustomEvent('fulato:pilot-wake-changed', { detail: clean }))
  return clean
}

export interface PilotState {
  running: boolean
  run_id: string
  status: 'idle' | 'thinking' | 'acting' | 'done' | 'stopped' | 'error'
  task: string
  lastLabel: string
  summary: string
  error: string
  nx: number | null
  ny: number | null
}

const STOP_WORDS = new Set(['stop', 'cancel', 'pause', 'halt', 'stop it', 'থামো', 'স্টপ'])

const FULATO_ALIASES = ['fulato', 'flato', 'plato', 'pluto', 'foolato', 'fulatto', 'folato', 'ফ্লাটো', 'ফুলাটো', 'প্লাটো']

function editDistance(a: string, b: string): number {
  const m = a.length, n = b.length
  if (Math.abs(m - n) > 2) return 3
  const dp = Array.from({ length: m + 1 }, (_, i) => i)
  for (let j = 1; j <= n; j++) {
    let prev = dp[0]
    dp[0] = j
    for (let i = 1; i <= m; i++) {
      const tmp = dp[i]
      dp[i] = a[i - 1] === b[j - 1] ? prev : 1 + Math.min(prev, dp[i], dp[i - 1])
      prev = tmp
    }
  }
  return dp[m]
}

function extractAfterWake(spoken: string, wakeName: string): { matched: boolean; command: string } {
  const raw = spoken.trim()
  if (!raw) return { matched: false, command: '' }
  const w = wakeName.trim()
  if (!w) return { matched: true, command: raw }

  const wLow = w.toLowerCase()
  const aliases = wLow === 'fulato' ? FULATO_ALIASES : [wLow]

  // Token-level exact + alias + fuzzy matching so STT misspellings ("Plato", "Flato") still wake Pilot
  const tokens = raw.split(/\s+/)
  for (let i = 0; i < Math.min(tokens.length, 4); i++) {
    const cleanTok = tokens[i].toLowerCase().replace(/^[^a-z0-9\u0980-\u09ff]+|[^a-z0-9\u0980-\u09ff]+$/g, '')
    if (!cleanTok) continue
    const isHit =
      aliases.includes(cleanTok) ||
      (wLow.length >= 5 && editDistance(cleanTok, wLow) <= 2) ||
      (wLow.length >= 3 && wLow.length < 5 && editDistance(cleanTok, wLow) <= 1)
    if (isHit) {
      const rest = tokens.slice(i + 1).join(' ').replace(/^[,:;.!?\-\s]+/, '').trim()
      return { matched: true, command: rest }
    }
  }

  return { matched: false, command: '' }
}

function speakAloud(text: string, onEnd?: () => void) {
  const msg = (text || '').trim()
  if (!msg || typeof window === 'undefined' || !('speechSynthesis' in window)) {
    onEnd?.()
    return
  }
  try {
    window.speechSynthesis.cancel()
    const u = new SpeechSynthesisUtterance(msg.slice(0, 220))
    u.rate = 1.06
    u.pitch = 1.02
    if (/[\u0980-\u09ff]/.test(msg)) u.lang = 'bn-BD'
    u.onend = () => onEnd?.()
    u.onerror = () => onEnd?.()
    window.speechSynthesis.speak(u)
  } catch {
    onEnd?.()
  }
}

/**
 * Single crisp vector-SVG Skydive-style voice-only floating FULATO Flower orb.
 * - Uses real PC microphone + AudioContext live voice level + automatic silence detection (VAD)
 *   + FULATO's local GPU Whisper (/api/transcribe) — works in Chrome, Edge, Tauri, English & Bengali!
 * - Speaks back naturally via TTS when awakened or when completing a task.
 * - Responds to the custom wake name from Settings → General (with fuzzy phonetic matching).
 * - Freely draggable anywhere on screen and glides smoothly when acting.
 */
export function PilotIsland({
  open,
  mode,
  modelId,
  onClose,
}: {
  open: boolean
  mode: PilotMode
  setMode?: (m: PilotMode) => void
  modelId: string
  onClose: () => void
}) {
  const [micReady, setMicReady] = useState(false)
  const [hearing, setHearing] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const [audioLevel, setAudioLevel] = useState(0)
  const [noteOpen, setNoteOpen] = useState(false)
  const [wakeName, setWakeName] = useState<string>(() => getPilotWakeName())
  const [awakeUntil, setAwakeUntil] = useState(0)

  const openRef = useRef(open)
  const runningRef = useRef(false)
  const speakingRef = useRef(false)
  const wakeRef = useRef(wakeName)
  const awakeRef = useRef(awakeUntil)
  const lastSpokenRef = useRef('')
  openRef.current = open
  wakeRef.current = wakeName
  awakeRef.current = awakeUntil

  const [st, setSt] = useState<PilotState>({
    running: false,
    run_id: '',
    status: 'idle',
    task: '',
    lastLabel: '',
    summary: '',
    error: '',
    nx: null,
    ny: null,
  })
  runningRef.current = st.running

  useEffect(() => {
    const onWake = (e: Event) => {
      const next = typeof (e as CustomEvent).detail === 'string' ? (e as CustomEvent).detail : getPilotWakeName()
      setWakeName(next)
    }
    window.addEventListener('fulato:pilot-wake-changed', onWake)
    return () => window.removeEventListener('fulato:pilot-wake-changed', onWake)
  }, [])

  const sayBack = (msg: string) => {
    const clean = (msg || '').trim()
    if (!clean || clean === lastSpokenRef.current) return
    lastSpokenRef.current = clean
    speakingRef.current = true
    speakAloud(clean, () => {
      setTimeout(() => {
        speakingRef.current = false
      }, 350)
    })
  }

  const handleTranscript = async (spoken: string) => {
    const raw = spoken.trim()
    if (!raw || raw.length < 2) return
    if (STOP_WORDS.has(raw.toLowerCase())) {
      post('/api/pilot/stop', {}).catch(() => {})
      sayBack('Stopped.')
      return
    }

    const nowAwake = Date.now() < awakeRef.current
    const wake = wakeRef.current
    let cmd = raw

    if (wake && !nowAwake) {
      const hit = extractAfterWake(raw, wake)
      if (!hit.matched) {
        // Show briefly what was heard without executing if wake word was missing
        setSt((old) => ({ ...old, lastLabel: '' }))
        return
      }
      if (!hit.command) {
        setAwakeUntil(Date.now() + 15000)
        setSt((old) => ({ ...old, status: 'done', lastLabel: 'Yes? Listening…' }))
        sayBack('Yes? I am listening.')
        return
      }
      cmd = hit.command
    } else if (nowAwake) {
      setAwakeUntil(0)
    }

    setNoteOpen(false)
    setSt((old) => ({ ...old, lastLabel: cmd }))
    try {
      const res = await post('/api/pilot/run', { text: cmd, mode, model: modelId, max_turns: 12 })
      if (!res?.ok) {
        const err = res?.error || 'Could not start Pilot'
        setSt((old) => ({ ...old, running: false, status: 'error', error: err, lastLabel: '' }))
        setNoteOpen(true)
        sayBack(err)
      }
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  // Real Microphone + AudioContext VAD + GPU Whisper (/api/transcribe) loop
  useEffect(() => {
    if (!open) {
      setMicReady(false)
      setHearing(false)
      setTranscribing(false)
      setAudioLevel(0)
      setNoteOpen(false)
      try { window.speechSynthesis?.cancel() } catch {}
      return
    }

    setWakeName(getPilotWakeName())
    setAwakeUntil(0)
    setSt({ running: false, run_id: '', status: 'idle', task: '', lastLabel: '', summary: '', error: '', nx: null, ny: null })
    setNoteOpen(false)

    // Ensure legacy background PC mic listener is OFF so there is zero mic conflict
    post('/api/mic', { on: false }).catch(() => {})

    let alive = true
    let stream: MediaStream | null = null
    let ctx: AudioContext | null = null
    let raf = 0
    let recorder: MediaRecorder | null = null
    let chunks: Blob[] = []
    let recording = false
    let speechStart = 0
    let lastLoud = 0

    const finishClip = async (mime: string) => {
      const blob = new Blob(chunks, { type: mime })
      chunks = []
      if (!alive || blob.size < 1800) return
      setTranscribing(true)
      try {
        const fd = new FormData()
        const ext = mime.includes('mp4') ? 'mp4' : mime.includes('ogg') ? 'ogg' : 'webm'
        fd.append('file', blob, `pilot.${ext}`)
        const res = await api('/api/transcribe', { method: 'POST', body: fd })
        const txt = String(res?.text || '').trim()
        if (alive && txt) {
          await handleTranscript(txt)
        }
      } catch {
        // Ignore transient transcription errors and keep listening
      } finally {
        if (alive) setTranscribing(false)
      }
    }

    const startMic = async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        })
        if (!alive) {
          stream.getTracks().forEach((t) => t.stop())
          return
        }
        ctx = new AudioContext()
        const src = ctx.createMediaStreamSource(stream)
        const analyser = ctx.createAnalyser()
        analyser.fftSize = 512
        src.connect(analyser)
        const buf = new Float32Array(analyser.fftSize)
        setMicReady(true)

        const mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
          ? 'audio/webm;codecs=opus'
          : MediaRecorder.isTypeSupported('audio/webm')
            ? 'audio/webm'
            : ''

        const loop = () => {
          if (!alive) return
          analyser.getFloatTimeDomainData(buf)
          let sum = 0
          for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i]
          const rms = Math.sqrt(sum / buf.length)
          const level = Math.min(1, rms * 14)
          setAudioLevel(speakingRef.current ? 0 : level)

          const now = performance.now()
          const busyNow = speakingRef.current || runningRef.current

          if (!busyNow && rms > 0.016) {
            lastLoud = now
            if (!recording && stream) {
              recording = true
              speechStart = now
              chunks = []
              setHearing(true)
              try {
                recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream)
                recorder.ondataavailable = (ev) => {
                  if (ev.data && ev.data.size > 0) chunks.push(ev.data)
                }
                const recMime = recorder.mimeType || mime || 'audio/webm'
                recorder.onstop = () => {
                  recording = false
                  setHearing(false)
                  finishClip(recMime)
                }
                recorder.start(200)
              } catch {
                recording = false
                setHearing(false)
              }
            }
          } else if (recording) {
            const silentMs = now - lastLoud
            const totalMs = now - speechStart
            if (silentMs > 950 || totalMs > 8500 || busyNow) {
              try {
                if (recorder && recorder.state !== 'inactive') recorder.stop()
              } catch {
                recording = false
                setHearing(false)
              }
            }
          }

          raf = requestAnimationFrame(loop)
        }
        raf = requestAnimationFrame(loop)
      } catch {
        if (alive) {
          setMicReady(false)
          setSt((old) => ({ ...old, status: 'error', error: 'Allow microphone permission to talk to FULATO Pilot.' }))
          setNoteOpen(true)
        }
      }
    }

    startMic()

    return () => {
      alive = false
      cancelAnimationFrame(raf)
      try {
        if (recorder && recorder.state !== 'inactive') recorder.stop()
      } catch {}
      try { stream?.getTracks().forEach((t) => t.stop()) } catch {}
      try { ctx?.close() } catch {}
      try { window.speechSynthesis?.cancel() } catch {}
    }
  }, [open])

  // Esc stops running action
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && runningRef.current) {
        post('/api/pilot/stop', {}).catch(() => {})
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  // Live WebSocket updates + spoken TTS feedback
  useEffect(() => {
    const onEv = (e: Event) => {
      const m = (e as CustomEvent).detail || {}
      if (m.phase === 'start') {
        lastSpokenRef.current = ''
        setSt({
          running: true,
          run_id: m.run_id || '',
          status: 'thinking',
          task: m.task || '',
          lastLabel: m.task || 'Thinking…',
          summary: '',
          error: '',
          nx: null,
          ny: null,
        })
      } else if (m.phase === 'step' && m.step) {
        const lbl = m.step.label || ''
        setSt((old) => ({
          ...old,
          status: 'acting',
          lastLabel: lbl || old.lastLabel,
          nx: typeof m.step.nx === 'number' ? m.step.nx : old.nx,
          ny: typeof m.step.ny === 'number' ? m.step.ny : old.ny,
        }))
        if (m.step.op === 'say' && lbl) sayBack(lbl)
      } else if (m.phase === 'done') {
        const sum = m.summary || ''
        setSt((old) => ({ ...old, running: false, status: 'done', summary: sum, lastLabel: '', nx: null, ny: null }))
        if (sum) {
          setNoteOpen(true)
          sayBack(sum)
        }
      } else if (m.phase === 'stopped') {
        setSt((old) => ({ ...old, running: false, status: 'stopped', summary: '', lastLabel: '', nx: null, ny: null }))
      } else if (m.phase === 'error') {
        const err = m.error || 'Error'
        setSt((old) => ({ ...old, running: false, status: 'error', error: err, lastLabel: '', nx: null, ny: null }))
        setNoteOpen(true)
        sayBack(err)
      }
    }
    window.addEventListener('fulato:pilot-event', onEv)
    return () => window.removeEventListener('fulato:pilot-event', onEv)
  }, [])

  // Backup poll while running
  useEffect(() => {
    if (!open || !st.running) return
    let alive = true
    const t = setInterval(() => {
      api('/api/pilot/status')
        .then((res) => {
          if (!alive || !res) return
          if (!res.running && res.run_id === st.run_id) {
            setSt((old) => ({
              ...old,
              running: false,
              status: res.status || 'done',
              summary: res.summary || old.summary,
              error: res.error || '',
              lastLabel: '',
              nx: null,
              ny: null,
            }))
            if (res.summary || res.error) setNoteOpen(true)
          }
        })
        .catch(() => {})
    }, 1000)
    return () => {
      alive = false
      clearInterval(t)
    }
  }, [open, st.running, st.run_id])

  const flowerMood: FlowerMood = st.running
    ? st.status === 'acting'
      ? 'dance'
      : 'think'
    : hearing || transcribing
      ? 'think'
      : st.status === 'done'
        ? 'glad'
        : 'calm'

  const isAwake = Date.now() < awakeUntil
  const idlePrompt = !micReady
    ? 'Starting mic…'
    : hearing
      ? 'Hearing you…'
      : transcribing
        ? 'Understanding…'
        : isAwake
          ? 'Listening…'
          : wakeName
            ? `Say "${wakeName}"`
            : 'Listening'

  const statusText = st.running
    ? st.lastLabel || 'Working…'
    : st.lastLabel || idlePrompt

  const stopNow = () => {
    post('/api/pilot/stop', {}).catch(() => {})
    try { window.speechSynthesis?.cancel() } catch {}
  }

  const targetLeft = st.running && st.nx !== null ? `${Math.max(8, Math.min(92, st.nx * 100))}%` : '50%'
  const targetTop = st.running && st.ny !== null ? `${Math.max(6, Math.min(82, st.ny * 100))}%` : '14px'
  const auraScale = 1 + audioLevel * 0.48

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div
          drag
          dragMomentum={false}
          initial={{ opacity: 0, y: -26, x: '-50%', scale: 0.88 }}
          animate={{ opacity: 1, y: 0, x: '-50%', scale: 1, left: targetLeft, top: targetTop }}
          exit={{ opacity: 0, y: -22, x: '-50%', scale: 0.88 }}
          transition={{ type: 'spring', stiffness: 260, damping: 26 }}
          className="pilot-orb-wrap"
          aria-label="FULATO Screen Pilot"
        >
          {/* Single crisp vector SVG living FULATO Flower — click to wake immediately or drag anywhere */}
          <button
            type="button"
            className={`pilot-orb-btn ${hearing || micReady ? 'is-listening' : ''} ${st.running ? 'is-running' : ''}`}
            onClick={() => {
              if (st.running) {
                stopNow()
              } else {
                setAwakeUntil(Date.now() + 15000)
                setSt((old) => ({ ...old, lastLabel: 'Yes? Listening…' }))
                sayBack('Yes? I am listening.')
              }
            }}
            title={st.running ? 'Click to stop' : `${idlePrompt} — click to speak directly or drag anywhere`}
          >
            <span
              className="pilot-orb-aura"
              style={{ transform: `scale(${auraScale.toFixed(2)})`, opacity: Math.min(1, 0.55 + audioLevel * 0.45) }}
            />
            <Logo size={56} mood={flowerMood} />
          </button>

          {/* Pure voice-only whisper pill */}
          <div className="pilot-orb-pill">
            <span className={`pilot-orb-dot ${st.running ? 'is-act' : hearing ? 'is-act' : 'is-live'}`} />
            <span className="pilot-orb-text">{statusText}</span>
            <div className="pilot-orb-actions">
              {st.running ? (
                <button type="button" onClick={stopNow} className="pilot-orb-mini is-stop" title="Stop (Esc × 2)" aria-label="Stop">
                  <Square size={10} />
                </button>
              ) : (
                <button type="button" onClick={onClose} className="pilot-orb-mini" title="Close Pilot" aria-label="Close Pilot">
                  <X size={11} />
                </button>
              )}
            </div>
          </div>

          {/* Floating glass summary note (only when Pilot finishes with a message or error) */}
          <AnimatePresence>
            {noteOpen && (st.summary || st.error) && (
              <motion.div
                initial={{ opacity: 0, y: -6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                className={`pilot-orb-note ${st.error ? 'is-err' : ''}`}
              >
                <span>{st.error || st.summary}</span>
                <button type="button" onClick={() => setNoteOpen(false)} className="pilot-orb-mini" aria-label="Dismiss">
                  <X size={11} />
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  )
}
