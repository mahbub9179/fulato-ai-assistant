import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Square, X, ShieldCheck, Eye, Compass, MousePointer2, Zap, Clock, Mic, MicOff, Send, Loader2 } from 'lucide-react'
import { api, post, toast } from './api'
import { Logo, type FlowerMood } from './brand'

export type PilotMode = 'dry-run' | 'guide' | 'drive'

export interface PilotStep {
  index: number
  op: string
  label: string
  gate: 'allow' | 'dry-run' | 'guide' | 'confirm' | 'block' | string
  reason?: string
  nx?: number
  ny?: number
  instant?: boolean
  obs_ms?: number
  inf_ms?: number
  disp_ms?: number
}

export interface PilotState {
  running: boolean
  run_id: string
  mode: PilotMode
  status: 'idle' | 'thinking' | 'acting' | 'done' | 'stopped' | 'error'
  task: string
  model: string
  steps: PilotStep[]
  summary: string
  error: string
  frame: string
}

const MODE_META: Record<PilotMode, { label: string; desc: string; icon: typeof Eye }> = {
  'dry-run': { label: 'Dry-run', desc: 'Plans & previews without clicking', icon: Eye },
  guide: { label: 'Guide', desc: 'Points & highlights steps', icon: Compass },
  drive: { label: 'Drive', desc: 'Clicks, opens & types on your PC', icon: MousePointer2 },
}

const QUICK_COMMANDS = ['Open Calculator', 'Open Chrome', 'Scroll down', 'Next tab']

/** Top-center Skydive-style floating Screen Pilot Command Island with living animated FULATO Flower. */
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
  const [prompt, setPrompt] = useState('')
  const [sending, setSending] = useState(false)
  const [listening, setListening] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const srRef = useRef<any>(null)

  const [st, setSt] = useState<PilotState>({
    running: false,
    run_id: '',
    mode: 'dry-run',
    status: 'idle',
    task: '',
    model: '',
    steps: [],
    summary: '',
    error: '',
    frame: '',
  })

  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 60)
    } else if (srRef.current) {
      try { srRef.current.stop() } catch {}
      srRef.current = null
      setListening(false)
    }
  }, [open])

  useEffect(() => {
    const onEv = (e: Event) => {
      const m = (e as CustomEvent).detail || {}
      if (m.phase === 'start') {
        setSt({
          running: true,
          run_id: m.run_id || '',
          mode: m.mode || 'dry-run',
          status: 'thinking',
          task: m.task || '',
          model: m.model || '',
          steps: [],
          summary: '',
          error: '',
          frame: '',
        })
      } else if (m.phase === 'frame') {
        setSt((old) => ({
          ...old,
          frame: m.frame || old.frame,
          status: old.running ? 'thinking' : old.status,
        }))
      } else if (m.phase === 'step' && m.step) {
        setSt((old) => ({
          ...old,
          status: 'acting',
          steps: [...old.steps, m.step],
        }))
      } else if (m.phase === 'done') {
        setSt((old) => ({
          ...old,
          running: false,
          status: 'done',
          summary: m.summary || old.summary,
        }))
      } else if (m.phase === 'stopped') {
        setSt((old) => ({
          ...old,
          running: false,
          status: 'stopped',
          summary: m.summary || 'Stopped',
        }))
      } else if (m.phase === 'error') {
        setSt((old) => ({
          ...old,
          running: false,
          status: 'error',
          error: m.error || 'Screen Pilot error',
        }))
      }
    }
    window.addEventListener('fulato:pilot-event', onEv)
    return () => window.removeEventListener('fulato:pilot-event', onEv)
  }, [])

  // Backup poll while open so UI always reflects live state
  useEffect(() => {
    if (!open) return
    let alive = true
    const sync = () => {
      api('/api/pilot/status')
        .then((res) => {
          if (!alive || !res) return
          if (res.run_id) {
            setSt((old) => ({
              ...old,
              running: !!res.running,
              run_id: res.run_id || old.run_id,
              mode: res.mode || old.mode,
              status: res.status || old.status,
              task: res.task || old.task,
              model: res.model || old.model,
              steps: Array.isArray(res.steps) && res.steps.length >= old.steps.length ? res.steps : old.steps,
              summary: res.summary || old.summary,
              error: res.error || '',
              frame: res.frame || old.frame,
            }))
          }
        })
        .catch(() => {})
    }
    sync()
    const t = setInterval(sync, 1100)
    return () => {
      alive = false
      clearInterval(t)
    }
  }, [open])

  const runTask = async (rawText: string) => {
    const t = rawText.trim()
    if (!t) return
    setPrompt('')
    setSending(true)
    try {
      const res = await post('/api/pilot/run', { text: t, mode, model: modelId })
      if (!res?.ok) toast(res?.error || 'Could not start Screen Pilot', false)
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setSending(false)
    }
  }

  const stopNow = () => {
    post('/api/pilot/stop', {}).catch(() => {})
  }

  const toggleVoice = () => {
    if (listening && srRef.current) {
      try { srRef.current.stop() } catch {}
      srRef.current = null
      setListening(false)
      return
    }
    const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) {
      toast('Browser voice recognition is unavailable here — type your command instead.', false)
      return
    }
    try {
      const sr = new SR()
      sr.continuous = false
      sr.interimResults = true
      sr.lang = navigator.language || 'en-US'
      let latest = ''
      sr.onresult = (ev: any) => {
        latest = ''
        for (let i = 0; i < ev.results.length; i++) latest += ev.results[i][0]?.transcript || ''
        setPrompt(latest.trim())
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

  const lastStep = st.steps[st.steps.length - 1]
  const flowerMood: FlowerMood = listening
    ? 'think'
    : st.running
      ? st.status === 'acting'
        ? 'dance'
        : 'think'
      : st.status === 'done'
        ? 'glad'
        : 'calm'

  const greetingLine = listening
    ? 'Listening… tell me what to do on your screen'
    : st.running
      ? lastStep?.label || 'Looking at your screen…'
      : st.status === 'done'
        ? st.summary || 'All done! What next?'
        : st.status === 'error'
          ? st.error
          : 'Hi! How can I help on your screen?'

  const nx = typeof lastStep?.nx === 'number' ? lastStep.nx : 0.5
  const ny = typeof lastStep?.ny === 'number' ? lastStep.ny : 0.5
  const modelLabel = modelId === 'auto' ? 'Auto Vision' : modelId.replace(/^api:/, '')

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.aside
          initial={{ opacity: 0, y: -28, x: '-50%', scale: 0.96 }}
          animate={{ opacity: 1, y: 0, x: '-50%', scale: 1 }}
          exit={{ opacity: 0, y: -24, x: '-50%', scale: 0.96 }}
          transition={{ type: 'spring', stiffness: 320, damping: 28 }}
          className="pilot-island"
          aria-label="FULATO Screen Pilot"
        >
          {/* Top greeting & controls row */}
          <div className="pilot-island-top">
            <div className="flex items-center gap-3 min-w-0">
              <Logo size={38} mood={flowerMood} />
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="pilot-island-title">FULATO Pilot</span>
                  <span className={`pilot-badge pilot-badge--${mode}`}>{mode}</span>
                  <span className="pilot-model-tag">{modelLabel}</span>
                </div>
                <p className={`pilot-island-greeting truncate ${st.status === 'error' ? 'is-err' : ''}`}>
                  {greetingLine}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {st.running ? (
                <button type="button" onClick={stopNow} className="pilot-stop-btn">
                  <Square size={11} /> Stop
                </button>
              ) : (
                <button type="button" onClick={onClose} className="pilot-close-btn" aria-label="Close FULATO Pilot">
                  <X size={16} />
                </button>
              )}
            </div>
          </div>

          {/* Direct Skydive-style voice + text command bar */}
          <div className="pilot-island-input-row">
            <button
              type="button"
              onClick={toggleVoice}
              title={listening ? 'Stop voice' : 'Speak a screen command'}
              aria-label={listening ? 'Stop voice' : 'Speak a screen command'}
              className={`pilot-mic-btn ${listening ? 'is-listening' : ''}`}
            >
              {listening ? <MicOff size={15} /> : <Mic size={15} />}
            </button>
            <input
              ref={inputRef}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  runTask(prompt)
                } else if (e.key === 'Escape' && !st.running) {
                  onClose()
                }
              }}
              placeholder="Tell me what to open or do (e.g. Open Calculator, Scroll down)…"
              className="pilot-island-input"
            />
            <button
              type="button"
              disabled={sending || !prompt.trim()}
              onClick={() => runTask(prompt)}
              className="pilot-send-btn"
              title="Run on screen"
              aria-label="Run on screen"
            >
              {sending ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
            </button>
          </div>

          {/* Mode selector + Quick 1ms actions + Safety hint */}
          <div className="pilot-island-meta">
            <div className="pilot-mode-seg" role="radiogroup" aria-label="Screen Pilot mode">
              {(['dry-run', 'guide', 'drive'] as PilotMode[]).map((m) => {
                const Icon = MODE_META[m].icon
                const active = mode === m
                return (
                  <button
                    key={m}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    title={MODE_META[m].desc}
                    onClick={() => setMode(m)}
                    className={`pilot-mode-btn ${active ? 'is-active' : ''} ${m === 'drive' ? 'is-drive' : ''}`}
                  >
                    <Icon size={12} />
                    <span>{MODE_META[m].label}</span>
                  </button>
                )
              })}
            </div>
            <div className="pilot-quick-chips">
              {QUICK_COMMANDS.map((q) => (
                <button
                  key={q}
                  type="button"
                  className="pilot-chip"
                  onClick={() => runTask(q)}
                  title={`Run instant command: ${q}`}
                >
                  <Zap size={10} />
                  {q}
                </button>
              ))}
            </div>
            <span className="pilot-esc-pill" title="Press Escape twice at any time to stop">
              <ShieldCheck size={11} /> Esc × 2
            </span>
          </div>

          {/* Live screen preview with gliding living FULATO Flower */}
          {st.frame && (
            <div className="pilot-preview">
              <img src={st.frame} alt="Live screen frame" className="pilot-preview-img" />
              <motion.div
                className="pilot-flower-cursor"
                animate={{ left: `${nx * 100}%`, top: `${ny * 100}%` }}
                transition={{ type: 'spring', stiffness: 260, damping: 24 }}
              >
                {st.running && <span className="flower-ripple-ring" />}
                <Logo size={36} mood={st.running ? 'dance' : 'glad'} />
                {lastStep && <span className="pilot-cursor-tag">{lastStep.label}</span>}
              </motion.div>
            </div>
          )}

          {/* Action steps feed */}
          {st.steps.length > 0 && (
            <div className="pilot-steps">
              {st.steps.slice(-4).map((s) => (
                <div key={s.index} className="pilot-step-row">
                  <span className="pilot-step-idx">{s.index}</span>
                  <span className="pilot-step-label">{s.label}</span>
                  {s.instant && <span className="pilot-instant-tag">1ms</span>}
                  <span className={`pilot-gate pilot-gate--${s.gate}`}>{s.gate}</span>
                  <span className="pilot-clock">
                    <Clock size={10} /> {(s.obs_ms || 0) + (s.inf_ms || 0) + (s.disp_ms || 0)}ms
                  </span>
                </div>
              ))}
            </div>
          )}
        </motion.aside>
      )}
    </AnimatePresence>,
    document.body,
  )
}
