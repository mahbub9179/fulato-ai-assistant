import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Square, X, Mic, MicOff, Keyboard, Send, Eye, MousePointer2 } from 'lucide-react'
import { api, post, toast } from './api'
import { Logo, type FlowerMood } from './brand'

export type PilotMode = 'drive' | 'dry-run'

export interface PilotState {
  running: boolean
  run_id: string
  mode: string
  status: 'idle' | 'thinking' | 'acting' | 'done' | 'stopped' | 'error'
  task: string
  model: string
  lastLabel: string
  summary: string
  error: string
}

/**
 * Skydive-minimal top-center floating FULATO Flower orb.
 * Shows ONLY the living animated FULATO Flower at top-center + a whisper-thin status pill
 * ("Listening •" / live action) and an optional compact 1-line type pill — no bulky modal or screenshot box.
 */
export function PilotIsland({
  open,
  mode,
  setMode,
  modelId,
  onClose,
}: {
  open: boolean
  mode: PilotMode
  setMode: (m: PilotMode) => void
  modelId: string
  onClose: () => void
}) {
  const [typing, setTyping] = useState(false)
  const [prompt, setPrompt] = useState('')
  const [listening, setListening] = useState(false)
  const [noteOpen, setNoteOpen] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const srRef = useRef<any>(null)

  const [st, setSt] = useState<PilotState>({
    running: false,
    run_id: '',
    mode: 'drive',
    status: 'idle',
    task: '',
    model: '',
    lastLabel: '',
    summary: '',
    error: '',
  })

  const stopVoice = () => {
    if (srRef.current) {
      try { srRef.current.stop() } catch {}
      srRef.current = null
    }
    setListening(false)
  }

  const runTask = async (rawText: string) => {
    const t = rawText.trim()
    if (!t) return
    setPrompt('')
    setTyping(false)
    setNoteOpen(false)
    try {
      const res = await post('/api/pilot/run', { text: t, mode, model: modelId })
      if (!res?.ok) {
        setSt((old) => ({ ...old, running: false, status: 'error', error: res?.error || 'Could not run' }))
        setNoteOpen(true)
      }
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const startVoice = () => {
    const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) {
      setListening(false)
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
      sr.onerror = () => {
        srRef.current = null
        setListening(false)
      }
      sr.onend = () => {
        srRef.current = null
        setListening(false)
        if (latest.trim()) runTask(latest.trim())
      }
      sr.start()
      srRef.current = sr
      setListening(true)
    } catch {
      setListening(false)
    }
  }

  // Auto-start listening & open Windows Always-On-Top Floating Flower when Pilot opens
  useEffect(() => {
    if (open) {
      setSt({
        running: false,
        run_id: '',
        mode,
        status: 'idle',
        task: '',
        model: modelId,
        lastLabel: '',
        summary: '',
        error: '',
      })
      setNoteOpen(false)
      post('/api/pilot/overlay', { open: true }).catch(() => {})
      startVoice()
    } else {
      stopVoice()
      setTyping(false)
      setNoteOpen(false)
      post('/api/pilot/overlay', { open: false }).catch(() => {})
    }
    return () => stopVoice()
  }, [open])

  useEffect(() => {
    if (typing) setTimeout(() => inputRef.current?.focus(), 40)
  }, [typing])

  // Esc closes typing or stops pilot
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (st.running) {
          post('/api/pilot/stop', {}).catch(() => {})
        } else if (typing) {
          setTyping(false)
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, st.running, typing])

  // Live WebSocket updates from backend Screen Pilot
  useEffect(() => {
    const onEv = (e: Event) => {
      const m = (e as CustomEvent).detail || {}
      if (m.phase === 'start') {
        setSt({
          running: true,
          run_id: m.run_id || '',
          mode: m.mode || mode,
          status: 'thinking',
          task: m.task || '',
          model: m.model || '',
          lastLabel: m.task || 'Thinking…',
          summary: '',
          error: '',
        })
      } else if (m.phase === 'step' && m.step) {
        setSt((old) => ({
          ...old,
          status: 'acting',
          lastLabel: m.step.label || old.lastLabel,
        }))
      } else if (m.phase === 'done') {
        setSt((old) => ({
          ...old,
          running: false,
          status: 'done',
          summary: m.summary || 'Done',
          lastLabel: '',
        }))
        if (m.summary) setNoteOpen(true)
      } else if (m.phase === 'stopped') {
        setSt((old) => ({
          ...old,
          running: false,
          status: 'stopped',
          summary: m.summary || 'Stopped',
          lastLabel: '',
        }))
      } else if (m.phase === 'error') {
        setSt((old) => ({
          ...old,
          running: false,
          status: 'error',
          error: m.error || 'Error',
          lastLabel: '',
        }))
        setNoteOpen(true)
      }
    }
    window.addEventListener('fulato:pilot-event', onEv)
    return () => window.removeEventListener('fulato:pilot-event', onEv)
  }, [mode])

  // Backup status poll only while actively running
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
      : st.status === 'error'
        ? 'Paused'
        : 'Ready'

  const stopNow = () => {
    stopVoice()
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
          {/* Floating living FULATO Flower orb — click to talk / stop */}
          <button
            type="button"
            className={`pilot-orb-btn ${listening ? 'is-listening' : ''} ${st.running ? 'is-running' : ''}`}
            onClick={() => {
              if (st.running) stopNow()
              else if (listening) stopVoice()
              else startVoice()
            }}
            title={st.running ? 'Click to stop' : listening ? 'Listening… click to pause' : 'Click to speak'}
          >
            <span className="pilot-orb-aura" />
            <Logo size={54} mood={flowerMood} />
          </button>

          {/* Whisper-minimal status pill right below the Flower (Skydive style) */}
          <div className="pilot-orb-pill">
            <span className={`pilot-orb-dot ${listening ? 'is-live' : st.running ? 'is-act' : ''}`} />
            <span className="pilot-orb-text">{statusText}</span>

            <div className="pilot-orb-actions">
              {st.running ? (
                <button type="button" onClick={stopNow} className="pilot-orb-mini is-stop" title="Stop (Esc × 2)" aria-label="Stop">
                  <Square size={10} />
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() => (listening ? stopVoice() : startVoice())}
                    className={`pilot-orb-mini ${listening ? 'is-live' : ''}`}
                    title={listening ? 'Stop listening' : 'Speak'}
                    aria-label={listening ? 'Stop listening' : 'Speak'}
                  >
                    {listening ? <MicOff size={11} /> : <Mic size={11} />}
                  </button>
                  <button
                    type="button"
                    onClick={() => setTyping((v) => !v)}
                    className={`pilot-orb-mini ${typing ? 'is-active' : ''}`}
                    title="Type a command"
                    aria-label="Type a command"
                  >
                    <Keyboard size={11} />
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode(mode === 'drive' ? 'dry-run' : 'drive')}
                    className={`pilot-orb-mini ${mode === 'drive' ? 'is-drive' : ''}`}
                    title={mode === 'drive' ? 'Live Drive mode (click for safe Dry-run)' : 'Safe Dry-run mode (click for Live Drive)'}
                    aria-label="Toggle Live or Dry-run"
                  >
                    {mode === 'drive' ? <MousePointer2 size={11} /> : <Eye size={11} />}
                  </button>
                </>
              )}
              <button type="button" onClick={onClose} className="pilot-orb-mini" title="Close Pilot" aria-label="Close Pilot">
                <X size={11} />
              </button>
            </div>
          </div>

          {/* Optional whisper-thin 1-line input when user clicks the keyboard icon */}
          <AnimatePresence>
            {typing && (
              <motion.form
                initial={{ opacity: 0, y: -6, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -6, scale: 0.96 }}
                transition={{ duration: 0.14 }}
                className="pilot-orb-type"
                onSubmit={(e) => {
                  e.preventDefault()
                  runTask(prompt)
                }}
              >
                <input
                  ref={inputRef}
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  placeholder="Say or type anything (e.g. Open Calculator)…"
                  className="pilot-orb-input"
                />
                <button type="submit" disabled={!prompt.trim()} className="pilot-orb-send" aria-label="Run">
                  <Send size={12} />
                </button>
              </motion.form>
            )}
          </AnimatePresence>

          {/* Compact floating glass summary card (only when there is a reply/error) */}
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
