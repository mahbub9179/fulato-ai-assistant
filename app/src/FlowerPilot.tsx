import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Square, X } from 'lucide-react'
import { api, post } from './api'
import { Logo, type FlowerMood } from './brand'

export type PilotMode = 'drive' | 'dry-run'

const WAKE_KEY = 'fulato.pilot_wake_v2'

export function getPilotWakeName(): string {
  try {
    const v = localStorage.getItem(WAKE_KEY)
    // Default blank = instant hands-free Skydive/OsmoDive mode (responds to every spoken sentence in any language)
    return v === null ? '' : v.trim()
  } catch {
    return ''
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

/**
 * Single crisp vector-SVG Skydive-style voice-only floating FULATO Flower orb.
 * - Uses the PC's real microphone directly via backend sounddevice + adaptive VAD + Google Gemini audio API.
 * - Speaks replies aloud through the PC's real speakers via FULATO Speaker (with live text pill).
 * - Responds to the custom wake name from Settings → General (or click the Flower to wake immediately).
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
  const audioRef = useRef<HTMLAudioElement | null>(null)
  openRef.current = open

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

  // Sync wake name changes from Settings → General live to backend mic loop
  useEffect(() => {
    const onWake = (e: Event) => {
      const next = typeof (e as CustomEvent).detail === 'string' ? (e as CustomEvent).detail : getPilotWakeName()
      setWakeName(next)
      if (openRef.current) {
        post('/api/pilot/listen', { on: true, wake_name: next, mode, model: modelId }).catch(() => {})
      }
    }
    window.addEventListener('fulato:pilot-wake-changed', onWake)
    return () => window.removeEventListener('fulato:pilot-wake-changed', onWake)
  }, [mode, modelId])

  // Start / stop backend PC microphone + Gemini audio API loop when Pilot opens / closes
  useEffect(() => {
    if (open) {
      const w = getPilotWakeName()
      setWakeName(w)
      setAwakeUntil(0)
      setHearing(false)
      setTranscribing(false)
      setAudioLevel(0)
      setNoteOpen(false)
      setSt({ running: false, run_id: '', status: 'idle', task: '', lastLabel: '', summary: '', error: '', nx: null, ny: null })
      // Unlock HTML5 audio playback on the user gesture that opened Pilot
      try {
        const AC = (window as any).AudioContext || (window as any).webkitAudioContext
        if (AC) { const c = new AC(); c.resume().catch(() => {}); setTimeout(() => c.close().catch(() => {}), 200) }
      } catch {}
      post('/api/pilot/listen', { on: true, wake_name: w, mode, model: modelId })
        .then((res) => setMicReady(Boolean(res?.listening)))
        .catch(() => setMicReady(false))
    } else {
      setMicReady(false)
      setHearing(false)
      setTranscribing(false)
      setAudioLevel(0)
      setNoteOpen(false)
      post('/api/pilot/listen', { on: false }).catch(() => {})
    }
    return () => {
      if (open) post('/api/pilot/listen', { on: false }).catch(() => {})
    }
  }, [open, mode, modelId])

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

  // Live WebSocket events from Python PC mic + Gemini API + Speaker
  useEffect(() => {
    const onEv = (e: Event) => {
      const m = (e as CustomEvent).detail || {}
      if (m.phase === 'listen_state') {
        setMicReady(Boolean(m.listening))
        if (!m.listening) {
          setHearing(false)
          setAudioLevel(0)
        }
      } else if (m.phase === 'level') {
        setAudioLevel(typeof m.level === 'number' ? m.level : 0)
        setHearing(Boolean(m.hearing))
      } else if (m.phase === 'hearing') {
        setHearing(Boolean(m.hearing))
      } else if (m.phase === 'transcribing') {
        setTranscribing(Boolean(m.active))
      } else if (m.phase === 'heard' && m.text) {
        setSt((old) => ({ ...old, lastLabel: String(m.text) }))
      } else if (m.phase === 'speak' && (m.audio || m.text)) {
        try {
          if (audioRef.current) {
            audioRef.current.pause()
            audioRef.current = null
          }
          if (m.audio) {
            const a = new Audio(`data:audio/mpeg;base64,${m.audio}`)
            audioRef.current = a
            a.play().catch(() => {
              if (m.text && typeof window !== 'undefined' && 'speechSynthesis' in window) {
                window.speechSynthesis.cancel()
                const u = new SpeechSynthesisUtterance(String(m.text).slice(0, 220))
                if (/[\u0980-\u09ff]/.test(String(m.text))) u.lang = 'bn-BD'
                window.speechSynthesis.speak(u)
              }
            })
          } else if (m.text && typeof window !== 'undefined' && 'speechSynthesis' in window) {
            window.speechSynthesis.cancel()
            const u = new SpeechSynthesisUtterance(String(m.text).slice(0, 220))
            u.rate = 1.05
            if (/[\u0980-\u09ff]/.test(String(m.text))) u.lang = 'bn-BD'
            window.speechSynthesis.speak(u)
          }
        } catch {}
      } else if (m.phase === 'awake') {
        setAwakeUntil(Date.now() + 16000)
        setSt((old) => ({ ...old, status: 'done', lastLabel: m.text || 'Yes? Listening…' }))
      } else if (m.phase === 'start') {
        setAwakeUntil(0)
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
        setSt((old) => ({
          ...old,
          status: 'acting',
          lastLabel: m.step.label || old.lastLabel,
          nx: typeof m.step.nx === 'number' ? m.step.nx : old.nx,
          ny: typeof m.step.ny === 'number' ? m.step.ny : old.ny,
        }))
      } else if (m.phase === 'done') {
        const sum = m.summary || ''
        setSt((old) => ({ ...old, running: false, status: 'done', summary: sum, lastLabel: '', nx: null, ny: null }))
        if (sum) setNoteOpen(true)
      } else if (m.phase === 'stopped') {
        setSt((old) => ({ ...old, running: false, status: 'stopped', summary: '', lastLabel: '', nx: null, ny: null }))
      } else if (m.phase === 'error') {
        const err = m.error || 'Error'
        setSt((old) => ({ ...old, running: false, status: 'error', error: err, lastLabel: '', nx: null, ny: null }))
        setNoteOpen(true)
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
  }

  const targetLeft = st.running && st.nx !== null ? `${Math.max(8, Math.min(92, st.nx * 100))}%` : '50%'
  const targetTop = st.running && st.ny !== null ? `${Math.max(6, Math.min(82, st.ny * 100))}%` : '14px'
  const auraScale = 1 + audioLevel * 0.52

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
                post('/api/pilot/wake', {}).catch(() => {})
              }
            }}
            title={st.running ? 'Click to stop' : `${idlePrompt} — click to wake or drag anywhere`}
          >
            <span
              className="pilot-orb-aura"
              style={{ transform: `scale(${auraScale.toFixed(2)})`, opacity: Math.min(1, 0.52 + audioLevel * 0.48) }}
            />
            <Logo size={56} mood={flowerMood} />
          </button>

          {/* Pure voice-only whisper pill */}
          <div className="pilot-orb-pill">
            <span className={`pilot-orb-dot ${st.running || hearing ? 'is-act' : 'is-live'}`} />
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
