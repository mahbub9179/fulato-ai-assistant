import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Square, X } from 'lucide-react'
import { api, post, toast } from './api'
import { Logo, type FlowerMood } from './brand'

export type PilotMode = 'drive' | 'dry-run'

export interface PilotState {
  running: boolean
  run_id: string
  status: 'idle' | 'thinking' | 'acting' | 'done' | 'stopped' | 'error'
  task: string
  lastLabel: string
  summary: string
  error: string
}

const STOP_WORDS = new Set(['stop', 'cancel', 'pause', 'halt', 'stop it', 'থামো', 'স্টপ'])

/**
 * Pure Skydive-style voice-only floating FULATO Flower orb.
 * - Zero text boxes or bulky panels — talk naturally and FULATO acts automatically via your cloud API.
 * - Continuous hands-free voice loop (automatically resumes listening after each task).
 * - Freely draggable anywhere on screen, plus opens the system-wide Windows Always-On-Top Flower overlay.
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
  const [listening, setListening] = useState(false)
  const [noteOpen, setNoteOpen] = useState(false)
  const srRef = useRef<any>(null)
  const openRef = useRef(open)
  const runningRef = useRef(false)
  openRef.current = open

  const [st, setSt] = useState<PilotState>({
    running: false,
    run_id: '',
    status: 'idle',
    task: '',
    lastLabel: '',
    summary: '',
    error: '',
  })
  runningRef.current = st.running

  const stopVoice = () => {
    if (srRef.current) {
      try {
        srRef.current.onend = null
        srRef.current.stop()
      } catch {}
      srRef.current = null
    }
    setListening(false)
  }

  const runVoiceTask = async (spoken: string) => {
    const t = spoken.trim()
    if (!t) return
    if (STOP_WORDS.has(t.toLowerCase())) {
      post('/api/pilot/stop', {}).catch(() => {})
      return
    }
    setNoteOpen(false)
    try {
      const res = await post('/api/pilot/run', { text: t, mode, model: modelId, max_turns: 12 })
      if (!res?.ok) {
        setSt((old) => ({ ...old, running: false, status: 'error', error: res?.error || 'Could not start Pilot' }))
        setNoteOpen(true)
      }
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const startVoiceLoop = () => {
    if (!openRef.current) return
    const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) {
      setListening(false)
      setSt((old) => ({ ...old, status: 'error', error: 'Browser microphone speech recognition is unavailable here.' }))
      setNoteOpen(true)
      return
    }
    stopVoice()
    try {
      const sr = new SR()
      sr.continuous = false
      sr.interimResults = true
      sr.lang = navigator.language || 'en-US'
      let latest = ''
      sr.onresult = (ev: any) => {
        latest = ''
        for (let i = 0; i < ev.results.length; i++) latest += ev.results[i][0]?.transcript || ''
        const clean = latest.trim()
        if (clean) setSt((old) => ({ ...old, lastLabel: clean }))
      }
      sr.onerror = (ev: any) => {
        srRef.current = null
        setListening(false)
        if (ev?.error === 'not-allowed' || ev?.error === 'service-not-allowed') {
          setSt((old) => ({ ...old, status: 'error', error: 'Allow microphone permission to talk to FULATO Pilot.' }))
          setNoteOpen(true)
          return
        }
        // Auto-restart continuous listening on no-speech / transient pause
        if (openRef.current) setTimeout(() => startVoiceLoop(), 450)
      }
      sr.onend = () => {
        srRef.current = null
        setListening(false)
        const said = latest.trim()
        if (said) {
          runVoiceTask(said)
        }
        // Continuous Skydive hands-free loop: resume listening cleanly
        if (openRef.current) {
          setTimeout(() => {
            if (openRef.current && !srRef.current) startVoiceLoop()
          }, said ? 900 : 350)
        }
      }
      sr.start()
      srRef.current = sr
      setListening(true)
    } catch {
      setListening(false)
    }
  }

  // Auto-start hands-free voice + open Windows Always-On-Top Floating Flower
  useEffect(() => {
    if (open) {
      setSt({ running: false, run_id: '', status: 'idle', task: '', lastLabel: '', summary: '', error: '' })
      setNoteOpen(false)
      post('/api/pilot/overlay', { open: true }).catch(() => {})
      startVoiceLoop()
    } else {
      stopVoice()
      setNoteOpen(false)
      post('/api/pilot/overlay', { open: false }).catch(() => {})
    }
    return () => stopVoice()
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

  // Live WebSocket updates
  useEffect(() => {
    const onEv = (e: Event) => {
      const m = (e as CustomEvent).detail || {}
      if (m.phase === 'start') {
        setSt({
          running: true,
          run_id: m.run_id || '',
          status: 'thinking',
          task: m.task || '',
          lastLabel: m.task || 'Thinking…',
          summary: '',
          error: '',
        })
      } else if (m.phase === 'step' && m.step) {
        setSt((old) => ({ ...old, status: 'acting', lastLabel: m.step.label || old.lastLabel }))
      } else if (m.phase === 'done') {
        setSt((old) => ({ ...old, running: false, status: 'done', summary: m.summary || '', lastLabel: '' }))
        if (m.summary) setNoteOpen(true)
      } else if (m.phase === 'stopped') {
        setSt((old) => ({ ...old, running: false, status: 'stopped', summary: '', lastLabel: '' }))
      } else if (m.phase === 'error') {
        setSt((old) => ({ ...old, running: false, status: 'error', error: m.error || 'Error', lastLabel: '' }))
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
    : listening
      ? 'think'
      : st.status === 'done'
        ? 'glad'
        : 'calm'

  const statusText = st.running
    ? st.lastLabel || 'Working…'
    : listening
      ? st.lastLabel || 'Listening'
      : 'Listening'

  const stopNow = () => {
    post('/api/pilot/stop', {}).catch(() => {})
  }

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div
          drag
          dragMomentum={false}
          initial={{ opacity: 0, y: -26, x: '-50%', scale: 0.88 }}
          animate={{ opacity: 1, y: 0, x: '-50%', scale: 1 }}
          exit={{ opacity: 0, y: -22, x: '-50%', scale: 0.88 }}
          transition={{ type: 'spring', stiffness: 360, damping: 28 }}
          className="pilot-orb-wrap"
          aria-label="FULATO Screen Pilot"
        >
          {/* Floating living FULATO Flower — drag anywhere, click to stop or re-trigger voice */}
          <button
            type="button"
            className={`pilot-orb-btn ${listening ? 'is-listening' : ''} ${st.running ? 'is-running' : ''}`}
            onClick={() => {
              if (st.running) stopNow()
              else if (!listening) startVoiceLoop()
            }}
            title={st.running ? 'Click to stop' : 'Listening by voice — drag anywhere'}
          >
            <span className="pilot-orb-aura" />
            <Logo size={54} mood={flowerMood} />
          </button>

          {/* Pure Skydive voice-only whisper pill: dot + Listening/status + Stop/Close */}
          <div className="pilot-orb-pill">
            <span className={`pilot-orb-dot ${st.running ? 'is-act' : 'is-live'}`} />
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
