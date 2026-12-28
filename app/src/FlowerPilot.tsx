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

function extractAfterWake(spoken: string, wakeName: string): { matched: boolean; command: string } {
  const raw = spoken.trim()
  if (!raw) return { matched: false, command: '' }
  const w = wakeName.trim()
  if (!w) return { matched: true, command: raw }

  const esc = w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  // Match optional "hey/ok/hi" + wake name anywhere at the start
  const re = new RegExp(`^(?:(?:hey|ok|okay|hi)\\s+)?${esc}[,\\s:!?-]*([\\s\\S]*)$`, 'i')
  const m = raw.match(re)
  if (m) return { matched: true, command: (m[1] || '').trim() }

  // Also allow wake name inside the sentence (e.g. "please FULATO open Chrome")
  const inner = new RegExp(`\\b${esc}\\b[,\\s:!?-]*([\\s\\S]*)$`, 'i')
  const m2 = raw.match(inner)
  if (m2) return { matched: true, command: (m2[1] || '').trim() }

  return { matched: false, command: '' }
}

/**
 * Single, crisp vector-SVG Skydive-style voice-only floating FULATO Flower orb.
 * - Zero duplicate windows, zero blur, zero text-input boxes.
 * - Responds to the custom wake name set in Settings → General (or any speech if left blank).
 * - Freely draggable anywhere on screen, and glides smoothly toward acting coordinates.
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
  const [wakeName, setWakeName] = useState<string>(() => getPilotWakeName())
  const [awakeUntil, setAwakeUntil] = useState(0)
  const srRef = useRef<any>(null)
  const openRef = useRef(open)
  const runningRef = useRef(false)
  const wakeRef = useRef(wakeName)
  const awakeRef = useRef(awakeUntil)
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

  // Live sync when user changes wake name in Settings → General
  useEffect(() => {
    const onWake = (e: Event) => {
      const next = typeof (e as CustomEvent).detail === 'string' ? (e as CustomEvent).detail : getPilotWakeName()
      setWakeName(next)
    }
    window.addEventListener('fulato:pilot-wake-changed', onWake)
    return () => window.removeEventListener('fulato:pilot-wake-changed', onWake)
  }, [])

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
    const raw = spoken.trim()
    if (!raw) return
    if (STOP_WORDS.has(raw.toLowerCase())) {
      post('/api/pilot/stop', {}).catch(() => {})
      return
    }

    const nowAwake = Date.now() < awakeRef.current
    const wake = wakeRef.current
    let cmd = raw
    if (wake && !nowAwake) {
      const hit = extractAfterWake(raw, wake)
      if (!hit.matched) {
        // Ignore background speech that did not call the wake name
        setSt((old) => ({ ...old, lastLabel: '' }))
        return
      }
      if (!hit.command) {
        // User called the wake name alone ("FULATO") -> stay awake for 12s for the next phrase
        setAwakeUntil(Date.now() + 12000)
        setSt((old) => ({ ...old, lastLabel: 'Yes? Listening…' }))
        return
      }
      cmd = hit.command
    } else if (nowAwake) {
      setAwakeUntil(0)
    }

    setNoteOpen(false)
    try {
      const res = await post('/api/pilot/run', { text: cmd, mode, model: modelId, max_turns: 12 })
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
        if (openRef.current) setTimeout(() => startVoiceLoop(), 450)
      }
      sr.onend = () => {
        srRef.current = null
        setListening(false)
        const said = latest.trim()
        if (said) runVoiceTask(said)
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

  // Start hands-free voice loop (single crisp SVG orb only — no duplicate second window)
  useEffect(() => {
    if (open) {
      setWakeName(getPilotWakeName())
      setAwakeUntil(0)
      setSt({ running: false, run_id: '', status: 'idle', task: '', lastLabel: '', summary: '', error: '', nx: null, ny: null })
      setNoteOpen(false)
      startVoiceLoop()
    } else {
      stopVoice()
      setNoteOpen(false)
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

  // Live WebSocket updates (including smooth automatic glide coordinates nx, ny)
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
        setSt((old) => ({ ...old, running: false, status: 'done', summary: m.summary || '', lastLabel: '', nx: null, ny: null }))
        if (m.summary) setNoteOpen(true)
      } else if (m.phase === 'stopped') {
        setSt((old) => ({ ...old, running: false, status: 'stopped', summary: '', lastLabel: '', nx: null, ny: null }))
      } else if (m.phase === 'error') {
        setSt((old) => ({ ...old, running: false, status: 'error', error: m.error || 'Error', lastLabel: '', nx: null, ny: null }))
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
    : listening
      ? 'think'
      : st.status === 'done'
        ? 'glad'
        : 'calm'

  const idlePrompt = Date.now() < awakeUntil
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

  // Smooth automatic position when acting (glides to target), returns to top-center when idle
  const targetLeft = st.running && st.nx !== null ? `${Math.max(8, Math.min(92, st.nx * 100))}%` : '50%'
  const targetTop = st.running && st.ny !== null ? `${Math.max(6, Math.min(82, st.ny * 100))}%` : '14px'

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
            className={`pilot-orb-btn ${listening ? 'is-listening' : ''} ${st.running ? 'is-running' : ''}`}
            onClick={() => {
              if (st.running) stopNow()
              else if (!listening) startVoiceLoop()
            }}
            title={st.running ? 'Click to stop' : `${idlePrompt} — drag anywhere`}
          >
            <span className="pilot-orb-aura" />
            <Logo size={56} mood={flowerMood} />
          </button>

          {/* Pure voice-only whisper pill */}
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
