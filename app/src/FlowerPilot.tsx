import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Square, X } from 'lucide-react'
import { api, post } from './api'
import { Logo, type FlowerMood } from './brand'

export type PilotMode = 'drive' | 'dry-run'

const WAKE_KEY = 'fulato.pilot_wake_v2'
const MODEL_KEY = 'fulato.pilot_model_v1'

export function getPilotWakeName(): string {
  try {
    const v = localStorage.getItem(WAKE_KEY)
    // Default blank = instant hands-free Skydive mode (responds to every spoken sentence in any language)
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

export function getPilotModel(): string {
  try {
    return (localStorage.getItem(MODEL_KEY) || 'auto').trim() || 'auto'
  } catch {
    return 'auto'
  }
}

export function setPilotModel(model: string): string {
  const clean = (model || 'auto').trim() || 'auto'
  try {
    localStorage.setItem(MODEL_KEY, clean)
  } catch {}
  window.dispatchEvent(new CustomEvent('fulato:pilot-model-changed', { detail: clean }))
  return clean
}

export interface PilotState {
  running: boolean
  run_id: string
  status: 'idle' | 'thinking' | 'acting' | 'done' | 'stopped' | 'error'
  nx: number | null
  ny: number | null
}

/**
 * Pure Skydive-style floating FULATO Flower orb.
 * - Shows ONLY short, clean English status words in the pill (Listening / Hearing… / Thinking… / Working… / Speaking…).
 * - Never shows raw transcripts, non-English text, or bulky answer cards on screen.
 * - Speaks all replies aloud in the user's language directly through the PC speakers (edge-tts + ffplay).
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
  const [nativeOverlay, setNativeOverlay] = useState(false)
  const [hearing, setHearing] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [audioLevel, setAudioLevel] = useState(0)
  const [wakeName, setWakeName] = useState<string>(() => getPilotWakeName())
  const [pilotModel, setPilotModelState] = useState<string>(() => getPilotModel())

  const openRef = useRef(open)
  const onCloseRef = useRef(onClose)
  const runningRef = useRef(false)
  openRef.current = open
  onCloseRef.current = onClose

  const [st, setSt] = useState<PilotState>({
    running: false,
    run_id: '',
    status: 'idle',
    nx: null,
    ny: null,
  })
  runningRef.current = st.running

  const effectiveModel = pilotModel && pilotModel !== 'auto' ? pilotModel : (modelId || 'auto')

  // Sync wake name & Pilot AI model changes from Settings → General live to backend
  useEffect(() => {
    const onWake = (e: Event) => {
      const next = typeof (e as CustomEvent).detail === 'string' ? (e as CustomEvent).detail : getPilotWakeName()
      setWakeName(next)
      if (openRef.current) {
        post('/api/pilot/listen', { on: true, wake_name: next, mode, model: effectiveModel }).catch(() => {})
      }
    }
    const onModel = (e: Event) => {
      const next = typeof (e as CustomEvent).detail === 'string' ? (e as CustomEvent).detail : getPilotModel()
      setPilotModelState(next)
      if (openRef.current) {
        const m = next && next !== 'auto' ? next : (modelId || 'auto')
        post('/api/pilot/listen', { on: true, wake_name: getPilotWakeName(), mode, model: m }).catch(() => {})
      }
    }
    window.addEventListener('fulato:pilot-wake-changed', onWake)
    window.addEventListener('fulato:pilot-model-changed', onModel)
    return () => {
      window.removeEventListener('fulato:pilot-wake-changed', onWake)
      window.removeEventListener('fulato:pilot-model-changed', onModel)
    }
  }, [mode, modelId, effectiveModel])

  // Start / stop backend PC microphone + Live / multi-API loop when Pilot opens / closes
  useEffect(() => {
    if (open) {
      const w = getPilotWakeName()
      const pm = getPilotModel()
      setWakeName(w)
      setPilotModelState(pm)
      const activeM = pm && pm !== 'auto' ? pm : (modelId || 'auto')
      setHearing(false)
      setTranscribing(false)
      setSpeaking(false)
      setAudioLevel(0)
      setSt({ running: false, run_id: '', status: 'idle', nx: null, ny: null })
      post('/api/pilot/listen', { on: true, wake_name: w, mode, model: activeM })
        .then((res) => {
          setMicReady(Boolean(res?.listening))
          setNativeOverlay(Boolean(res?.overlay))
        })
        .catch(() => {
          setMicReady(false)
          setNativeOverlay(false)
        })
    } else {
      setMicReady(false)
      setNativeOverlay(false)
      setHearing(false)
      setTranscribing(false)
      setSpeaking(false)
      setAudioLevel(0)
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

  // Live WebSocket state updates (short English status only)
  useEffect(() => {
    const onEv = (e: Event) => {
      const m = (e as CustomEvent).detail || {}
      if (m.phase === 'listen_state') {
        setMicReady(Boolean(m.listening))
        if (typeof m.overlay === 'boolean') {
          setNativeOverlay(m.overlay)
        }
        if (m.closed === true && openRef.current) {
          setNativeOverlay(false)
          onCloseRef.current()
          return
        }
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
      } else if (m.phase === 'speaking') {
        setSpeaking(Boolean(m.active))
      } else if (m.phase === 'start') {
        setSt({ running: true, run_id: m.run_id || '', status: 'thinking', nx: null, ny: null })
      } else if (m.phase === 'step' && m.step) {
        setSt((old) => ({
          ...old,
          status: 'acting',
          nx: typeof m.step.nx === 'number' ? m.step.nx : old.nx,
          ny: typeof m.step.ny === 'number' ? m.step.ny : old.ny,
        }))
      } else if (m.phase === 'done') {
        setSt((old) => ({ ...old, running: false, status: 'done', nx: null, ny: null }))
        setTimeout(() => setSt((old) => (old.status === 'done' ? { ...old, status: 'idle' } : old)), 1800)
      } else if (m.phase === 'stopped') {
        setSt((old) => ({ ...old, running: false, status: 'idle', nx: null, ny: null }))
      } else if (m.phase === 'error') {
        setSt((old) => ({ ...old, running: false, status: 'idle', nx: null, ny: null }))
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
            setSt((old) => ({ ...old, running: false, status: 'idle', nx: null, ny: null }))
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
    : speaking
      ? 'dance'
      : hearing || transcribing
        ? 'think'
        : st.status === 'done'
          ? 'glad'
          : 'calm'

  // Strict English-only short Skydive status words
  const statusText = speaking
    ? 'Speaking…'
    : st.running
      ? st.status === 'acting'
        ? 'Working…'
        : 'Thinking…'
      : transcribing
        ? 'Thinking…'
        : hearing
          ? 'Hearing…'
          : st.status === 'done'
            ? 'Done'
            : !micReady
              ? 'Starting…'
              : wakeName
                ? `Say "${wakeName}"`
                : 'Listening'

  const stopNow = () => {
    post('/api/pilot/stop', {}).catch(() => {})
  }

  const targetLeft = st.running && st.nx !== null ? `${Math.max(8, Math.min(92, st.nx * 100))}%` : '50%'
  const targetTop = st.running && st.ny !== null ? `${Math.max(6, Math.min(82, st.ny * 100))}%` : '14px'
  const auraScale = 1 + audioLevel * 0.52

  if (nativeOverlay) return null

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
          {/* Single crisp vector SVG living FULATO Flower — drag anywhere */}
          <button
            type="button"
            className={`pilot-orb-btn ${hearing || micReady || speaking ? 'is-listening' : ''} ${st.running ? 'is-running' : ''}`}
            onClick={() => {
              if (st.running || speaking) {
                stopNow()
              } else {
                post('/api/pilot/wake', {}).catch(() => {})
              }
            }}
            title={st.running || speaking ? 'Click to stop' : 'Listening — drag anywhere'}
          >
            <span
              className="pilot-orb-aura"
              style={{ transform: `scale(${auraScale.toFixed(2)})`, opacity: Math.min(1, 0.52 + audioLevel * 0.48) }}
            />
            <Logo size={56} mood={flowerMood} />
          </button>

          {/* Ultra-minimal English-only status pill (exact Skydive style) */}
          <div className="pilot-orb-pill">
            <span className={`pilot-orb-dot ${st.running || hearing || speaking ? 'is-act' : 'is-live'}`} />
            <span className="pilot-orb-text">{statusText}</span>
            <div className="pilot-orb-actions">
              {st.running || speaking ? (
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
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  )
}
