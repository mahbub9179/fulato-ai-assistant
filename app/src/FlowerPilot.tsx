import { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Square, X, ShieldCheck, Eye, Compass, MousePointer2, Zap, Clock } from 'lucide-react'
import { api, post } from './api'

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

let fid = 0

/** Animated 5-petal FULATO luminous flower companion. */
export function AnimatedFlower({
  size = 24,
  state = 'idle',
  className = '',
}: {
  size?: number
  state?: 'idle' | 'thinking' | 'acting'
  className?: string
}) {
  const [id] = useState(() => `af${++fid}`)
  const modeClass =
    state === 'thinking'
      ? 'flower-anim-thinking'
      : state === 'acting'
        ? 'flower-anim-acting'
        : 'flower-anim-idle'

  return (
    <span
      className={`relative inline-grid place-items-center shrink-0 ${className}`}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {state === 'acting' && (
        <span className="flower-ripple-ring" />
      )}
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        className={`block ${modeClass}`}
      >
        <defs>
          <radialGradient id={`${id}g`} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#3880f5" stopOpacity="0.55" />
            <stop offset="100%" stopColor="#3880f5" stopOpacity="0" />
          </radialGradient>
        </defs>
        <circle cx="32" cy="32" r="30" fill={`url(#${id}g)`} />
        <g className="flower-petals">
          <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#58e0c8" fillOpacity="0.92" />
          <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#2ccdb2" fillOpacity="0.92" transform="rotate(72 32 32)" />
          <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#38b6f6" fillOpacity="0.92" transform="rotate(144 32 32)" />
          <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#4184f6" fillOpacity="0.92" transform="rotate(216 32 32)" />
          <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#6c6ef5" fillOpacity="0.92" transform="rotate(288 32 32)" />
        </g>
        <circle cx="32" cy="32" r="4.8" fill="#ffffff" />
      </svg>
    </span>
  )
}

const MODE_META: Record<PilotMode, { label: string; desc: string; icon: typeof Eye }> = {
  'dry-run': { label: 'Dry-run', desc: 'Plans & previews without clicking', icon: Eye },
  guide: { label: 'Guide', desc: 'Points & highlights steps', icon: Compass },
  drive: { label: 'Drive', desc: 'Clicks & types on your PC', icon: MousePointer2 },
}

export function PilotModeBar({
  mode,
  setMode,
  modelLabel,
  onQuickRun,
}: {
  mode: PilotMode
  setMode: (m: PilotMode) => void
  modelLabel: string
  onQuickRun?: (cmd: string) => void
}) {
  return (
    <div className="pilot-bar">
      <div className="pilot-bar-left">
        <AnimatedFlower size={18} state="idle" />
        <span className="pilot-bar-title">Screen Pilot</span>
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
      </div>
      <div className="pilot-bar-right">
        {onQuickRun && (
          <div className="pilot-quick-chips">
            {['Scroll down', 'Next tab', 'Open Calculator'].map((q) => (
              <button
                key={q}
                type="button"
                className="pilot-chip"
                onClick={() => onQuickRun(q)}
                title={`Run instant command: ${q}`}
              >
                <Zap size={10} />
                {q}
              </button>
            ))}
          </div>
        )}
        <span className="pilot-meta-pill" title="Active vision model">
          {modelLabel || 'Auto Vision'}
        </span>
        <span className="pilot-esc-pill" title="Press Escape twice at any time to stop">
          <ShieldCheck size={11} /> Esc × 2 stop
        </span>
      </div>
    </div>
  )
}

export function PilotStage({
  visible,
  onClose,
}: {
  visible: boolean
  onClose: () => void
}) {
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

  // Backup poll while open & running so UI never misses state
  useEffect(() => {
    if (!visible) return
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
    const t = setInterval(sync, 1200)
    return () => {
      alive = false
      clearInterval(t)
    }
  }, [visible])

  const lastStep = st.steps[st.steps.length - 1]
  const flowerState = st.running
    ? st.status === 'acting'
      ? 'acting'
      : 'thinking'
    : 'idle'
  const nx = typeof lastStep?.nx === 'number' ? lastStep.nx : 0.5
  const ny = typeof lastStep?.ny === 'number' ? lastStep.ny : 0.5

  const stopNow = () => {
    post('/api/pilot/stop', {}).catch(() => {})
  }

  return (
    <AnimatePresence>
      {visible && (
        <motion.aside
          initial={{ opacity: 0, y: 18, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 16, scale: 0.98 }}
          transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
          className="pilot-stage"
          aria-label="FULATO Screen Pilot"
        >
          <div className="pilot-stage-head">
            <div className="flex items-center gap-2.5 min-w-0">
              <AnimatedFlower size={26} state={flowerState} />
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="pilot-stage-title">FULATO Screen Pilot</span>
                  <span className={`pilot-badge pilot-badge--${st.mode}`}>{st.mode}</span>
                  {st.model && <span className="pilot-model-tag">{st.model.replace(/^api:/, '')}</span>}
                </div>
                <p className="pilot-stage-sub truncate">
                  {st.task || 'Ready — type a screen command below'}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {st.running ? (
                <button type="button" onClick={stopNow} className="pilot-stop-btn">
                  <Square size={11} /> Stop
                </button>
              ) : (
                <button type="button" onClick={onClose} className="pilot-close-btn" aria-label="Close Screen Pilot">
                  <X size={15} />
                </button>
              )}
            </div>
          </div>

          {st.frame && (
            <div className="pilot-preview">
              <img src={st.frame} alt="Live screen frame" className="pilot-preview-img" />
              <motion.div
                className="pilot-flower-cursor"
                animate={{ left: `${nx * 100}%`, top: `${ny * 100}%` }}
                transition={{ type: 'spring', stiffness: 260, damping: 24 }}
              >
                <AnimatedFlower size={32} state={flowerState} />
                {lastStep && (
                  <span className="pilot-cursor-tag">{lastStep.label}</span>
                )}
              </motion.div>
            </div>
          )}

          {st.steps.length > 0 && (
            <div className="pilot-steps">
              {st.steps.slice(-5).map((s) => (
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

          {(st.summary || st.error) && (
            <div className={`pilot-foot ${st.error ? 'is-err' : ''}`}>
              {st.error || st.summary}
            </div>
          )}
        </motion.aside>
      )}
    </AnimatePresence>
  )
}
