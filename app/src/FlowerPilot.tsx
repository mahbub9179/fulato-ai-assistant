import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Capacitor } from '@capacitor/core'
import { motion, AnimatePresence } from 'framer-motion'
import { KeyRound, Sparkles, ShieldCheck, Square, X, ArrowRight } from 'lucide-react'
import { api, isStandaloneConn, post, toast, useStore } from './api'
import { Logo, type FlowerMood } from './brand'
import { getActiveStandalonePilotConfig } from './standalone'
import { PilotOverlay } from './bloom'
import { BloomAsks } from './BloomPanel'
import { playPilotClose, playPilotOpen } from './sounds'

export type PilotMode = 'drive' | 'dry-run'
export type PilotEngine = 'pc' | 'android' | 'client'

const WAKE_KEY = 'fulato.pilot_wake_v2'
const MODEL_KEY = 'fulato.pilot_model_v1'

export function getPilotWakeName(): string {
  try {
    const v = localStorage.getItem(WAKE_KEY)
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

const QUICK_WEB_TARGETS: Record<string, string> = {
  youtube: 'https://www.youtube.com',
  google: 'https://www.google.com',
  gmail: 'https://mail.google.com',
  github: 'https://github.com',
  whatsapp: 'https://web.whatsapp.com',
  facebook: 'https://www.facebook.com',
  chatgpt: 'https://chatgpt.com',
  maps: 'https://maps.google.com',
}

function tryClientQuickAction(spoken: string): string | null {
  const raw = spoken.trim()
  const low = raw.toLowerCase().replace(/[.!?]+$/, '')
  const yt = raw.match(/^(?:search\s+youtube\s+(?:for\s+)?|youtube\s+search\s+)(.+)$/i)
  if (yt) {
    window.open('https://www.youtube.com/results?search_query=' + encodeURIComponent(yt[1].trim()), '_blank', 'noopener')
    return `Opened YouTube search for ${yt[1].trim()}.`
  }
  const gg = raw.match(/^(?:google|search\s+google\s+for|search\s+for)\s+(.+)$/i)
  if (gg) {
    window.open('https://www.google.com/search?q=' + encodeURIComponent(gg[1].trim()), '_blank', 'noopener')
    return `Opened Google search for ${gg[1].trim()}.`
  }
  const op = low.match(/^open\s+([a-z0-9 ._-]{2,28})$/)
  if (op) {
    const key = op[1].trim()
    if (QUICK_WEB_TARGETS[key]) {
      window.open(QUICK_WEB_TARGETS[key], '_blank', 'noopener')
      return `Opened ${key}.`
    }
  }
  return null
}

function speakBrowser(text: string, onStart: () => void, onEnd: () => void) {
  const synth = window.speechSynthesis
  if (!synth || !text.trim()) {
    onEnd()
    return
  }
  try {
    synth.cancel()
    const u = new SpeechSynthesisUtterance(text.slice(0, 320))
    if (/[\u0980-\u09ff]/.test(text)) u.lang = 'bn-BD'
    else if (/[\u0900-\u097f]/.test(text)) u.lang = 'hi-IN'
    else if (/[\u0600-\u06ff]/.test(text)) u.lang = 'ar-SA'
    else u.lang = 'en-US'
    u.onstart = onStart
    u.onend = onEnd
    u.onerror = onEnd
    synth.speak(u)
  } catch {
    onEnd()
  }
}

/**
 * FULATO Bloom, the floating flower:
 * - 'pc': Local Windows Admin -> native WPF Always-On-Top overlay + PC backend
 * - 'android': Native Android app (everyone) -> system-wide always-on-top PilotOverlayService
 * - 'client': Browser Members & Web Standalone -> private browser mic + own AI account + speechSynthesis
 */
export function PilotIsland({
  open,
  mode,
  engine = 'pc',
  modelId,
  onClose,
}: {
  open: boolean
  mode: PilotMode
  engine?: PilotEngine
  setMode?: (m: PilotMode) => void
  modelId: string
  onClose: () => void
}) {
  const [micReady, setMicReady] = useState(false)
  const [nativeOverlay, setNativeOverlay] = useState(false)
  const [needsApiKey, setNeedsApiKey] = useState(false)
  const [androidFallbackClient, setAndroidFallbackClient] = useState(false)
  const [hearing, setHearing] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [audioLevel, setAudioLevel] = useState(0)
  const [paused, setPaused] = useState(false)
  const [step, setStep] = useState('')
  const [wakeName, setWakeName] = useState<string>(() => getPilotWakeName())
  const [pilotModel, setPilotModelState] = useState<string>(() => getPilotModel())

  const openRef = useRef(open)
  const onCloseRef = useRef(onClose)
  const runningRef = useRef(false)
  const clientRecRef = useRef<any>(null)
  const clientBusyRef = useRef(false)
  const clientSpeakingRef = useRef(false)
  const wasOpenRef = useRef(false)
  const prevOpenEngineRef = useRef(false)
  const needsApiKeyRef = useRef(false)
  openRef.current = open
  onCloseRef.current = onClose
  needsApiKeyRef.current = needsApiKey

  const [st, setSt] = useState<PilotState>({
    running: false,
    run_id: '',
    status: 'idle',
    nx: null,
    ny: null,
  })
  runningRef.current = st.running

  const effectiveEngine: PilotEngine =
    engine === 'android' && androidFallbackClient ? 'client' : engine

  // "Auto" is the quickest suitable model of the key, not the heavier one that is chosen for the chat
  const effectiveModel = pilotModel || 'auto'
  const effectiveModelRef = useRef(effectiveModel)
  effectiveModelRef.current = effectiveModel

  // Play crisp chime on open / close transitions.
  // On native Android overlay, PilotOverlayService plays the single native start/stop chime.
  useEffect(() => {
    const usesNativeAndroidChime = engine === 'android' && Capacitor.isPluginAvailable('PilotOverlay') && !androidFallbackClient && !needsApiKey
    if (open && !wasOpenRef.current) {
      if (!usesNativeAndroidChime) playPilotOpen()
    } else if (!open && wasOpenRef.current) {
      if (!usesNativeAndroidChime) playPilotClose()
    }
    wasOpenRef.current = open
  }, [open, engine, androidFallbackClient, needsApiKey])

  // Sync wake name & Bloom AI model changes from Settings → General live
  useEffect(() => {
    const onWake = (e: Event) => {
      const next = typeof (e as CustomEvent).detail === 'string' ? (e as CustomEvent).detail : getPilotWakeName()
      setWakeName(next)
      if (openRef.current && engine === 'pc') {
        post('/api/pilot/listen', { on: true, wake_name: next, mode, model: effectiveModel }).catch(() => {})
      }
    }
    const onModel = (e: Event) => {
      const next = typeof (e as CustomEvent).detail === 'string' ? (e as CustomEvent).detail : getPilotModel()
      setPilotModelState(next)
      if (openRef.current && engine === 'pc') {
        const m = next || 'auto'
        post('/api/pilot/listen', { on: true, wake_name: getPilotWakeName(), mode, model: m }).catch(() => {})
      }
    }
    window.addEventListener('fulato:pilot-wake-changed', onWake)
    window.addEventListener('fulato:pilot-model-changed', onModel)
    return () => {
      window.removeEventListener('fulato:pilot-wake-changed', onWake)
      window.removeEventListener('fulato:pilot-model-changed', onModel)
    }
  }, [engine, mode, modelId, effectiveModel])

  // Engine lifecycle: 'pc' | 'android' | 'client'
  // IMPORTANT: Never stop native PC/Android overlays on component unmount or tab close —
  // only stop when the user explicitly toggles Bloom OFF (open transitions true -> false).
  useEffect(() => {
    const wasOpen = prevOpenEngineRef.current
    prevOpenEngineRef.current = open

    if (effectiveEngine === 'pc') {
      if (open) {
        const w = getPilotWakeName()
        const pm = getPilotModel()
        setWakeName(w)
        setPilotModelState(pm)
        const activeM = pm && pm !== 'auto' ? pm : (effectiveModelRef.current || 'auto')
        setNeedsApiKey(false)
        setHearing(false)
        setTranscribing(false)
        setSpeaking(false)
        setAudioLevel(0)
        setSt({ running: false, run_id: '', status: 'idle', nx: null, ny: null })
        post('/api/pilot/listen', { on: true, wake_name: w, mode, model: activeM })
          .then((res) => {
            if (res?.needs_api_key) {
              setNeedsApiKey(true)
              setMicReady(false)
              setNativeOverlay(false)
              return
            }
            setMicReady(Boolean(res?.listening))
            setNativeOverlay(Boolean(res?.overlay))
          })
          .catch(() => {
            setMicReady(false)
            setNativeOverlay(false)
          })
      } else if (wasOpen) {
        const wasKeyPrompt = needsApiKeyRef.current
        setNeedsApiKey(false)
        setMicReady(false)
        setNativeOverlay(false)
        setHearing(false)
        setTranscribing(false)
        setSpeaking(false)
        setAudioLevel(0)
        if (!wasKeyPrompt) {
          post('/api/pilot/listen', { on: false }).catch(() => {})
        }
      }
      return
    }

    if (effectiveEngine === 'android') {
      if (open) {
        if (!Capacitor.isPluginAvailable('PilotOverlay')) {
          setAndroidFallbackClient(true)
          toast('Update FULATO to use Bloom over other apps. For now it works inside FULATO.')
          return
        }
        const w = getPilotWakeName()
        const pm = getPilotModel()
        const activeM = pm && pm !== 'auto' ? pm : (effectiveModelRef.current || 'auto')
        const cfg = getActiveStandalonePilotConfig(activeM)
        if (!cfg || !cfg.apiKey) {
          setNeedsApiKey(true)
          setMicReady(false)
          setNativeOverlay(false)
          return
        }
        setNeedsApiKey(false)
        PilotOverlay.start({
          providerKind: cfg.providerKind || '',
          apiKey: cfg.apiKey || '',
          baseUrl: cfg.baseUrl || '',
          model: cfg.model || '',
          models: cfg.models,
          wakeName: w,
        })
          .then((res) => {
            if (res?.needsOverlayPermission) {
              toast('Allow "Display over other apps" for FULATO, then tap Bloom again.', false)
              onCloseRef.current()
              return
            }
            setMicReady(Boolean(res?.running))
            setNativeOverlay(Boolean(res?.overlay))
            if (res?.running) {
              toast('Bloom is on your screen and stays there when you leave FULATO.')
            }
          })
          .catch((err: any) => {
            const msg = String(err?.message || '')
            if (/not implemented/i.test(msg)) {
              setAndroidFallbackClient(true)
              toast('Update FULATO to use Bloom over other apps. For now it works inside FULATO.')
              return
            }
            toast(msg || 'Could not start Android Bloom overlay', false)
            onCloseRef.current()
          })
      } else if (wasOpen) {
        const wasKeyPrompt = needsApiKeyRef.current
        setNeedsApiKey(false)
        setMicReady(false)
        setNativeOverlay(false)
        if (!wasKeyPrompt) {
          PilotOverlay.stop().catch(() => {})
        }
      }
      return
    }

    // engine === 'client' (Browser Members & Web Standalone — 100% isolated from host PC)
    let cancelled = false
    let restartTimer: number | undefined

    const stopClientRec = () => {
      if (restartTimer) window.clearTimeout(restartTimer)
      try { clientRecRef.current?.abort() } catch {}
      clientRecRef.current = null
    }

    const startClientListen = () => {
      if (cancelled || !openRef.current || clientBusyRef.current || clientSpeakingRef.current) return
      const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      if (!SR) {
        toast('Voice recognition is not supported in this browser.', false)
        onCloseRef.current()
        return
      }
      try {
        const sr = new SR()
        sr.continuous = false
        sr.interimResults = false
        sr.lang = navigator.language || 'en-US'
        sr.onstart = () => { setMicReady(true); setHearing(false) }
        sr.onspeechstart = () => setHearing(true)
        sr.onspeechend = () => setHearing(false)
        sr.onresult = async (ev: any) => {
          const spoken = String(ev.results?.[0]?.[0]?.transcript || '').trim()
          if (!spoken || cancelled) return
          const w = getPilotWakeName()
          let cmdText = spoken
          if (w) {
            if (!spoken.toLowerCase().includes(w.toLowerCase())) return
            cmdText = spoken.replace(new RegExp(w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i'), '').trim()
            if (!cmdText) return
          }
          if (/^(stop|cancel|close (?:bloom|pilot)|থামো)$/i.test(cmdText)) {
            onCloseRef.current()
            return
          }
          clientBusyRef.current = true
          setSt({ running: true, run_id: 'client', status: 'thinking', nx: null, ny: null })
          try {
            const quick = tryClientQuickAction(cmdText)
            let reply = quick || ''
            if (!reply) {
              const r = await post('/api/command', { text: cmdText, speak: false, model: effectiveModel })
              reply = String(r?.reply || '').trim()
            }
            if (!cancelled && reply) {
              setSt({ running: false, run_id: '', status: 'done', nx: null, ny: null })
              clientSpeakingRef.current = true
              speakBrowser(
                reply,
                () => setSpeaking(true),
                () => {
                  clientSpeakingRef.current = false
                  setSpeaking(false)
                  setSt({ running: false, run_id: '', status: 'idle', nx: null, ny: null })
                  if (!cancelled && openRef.current) restartTimer = window.setTimeout(startClientListen, 120)
                },
              )
            }
          } catch {
            setSt({ running: false, run_id: '', status: 'idle', nx: null, ny: null })
          } finally {
            clientBusyRef.current = false
          }
        }
        sr.onerror = (ev: any) => {
          setHearing(false)
          if (ev?.error === 'not-allowed' || ev?.error === 'service-not-allowed') {
            toast('Allow microphone permission in your browser to talk to Bloom.', false)
          }
        }
        sr.onend = () => {
          setHearing(false)
          if (!cancelled && openRef.current && !clientBusyRef.current && !clientSpeakingRef.current) {
            restartTimer = window.setTimeout(startClientListen, 150)
          }
        }
        clientRecRef.current = sr
        sr.start()
      } catch {
        restartTimer = window.setTimeout(startClientListen, 1200)
      }
    }

    if (open) {
      setNativeOverlay(false)
      setNeedsApiKey(false)
      setWakeName(getPilotWakeName())
      const activeM = effectiveModelRef.current || 'auto'
      const verifyKey = async (): Promise<boolean> => {
        if (isStandaloneConn(useStore.getState().conn)) {
          const cfg = getActiveStandalonePilotConfig(activeM)
          return Boolean(cfg && cfg.apiKey)
        }
        try {
          const r = await api('/api/providers')
          return (r?.providers || []).some((p: any) => p.enabled !== false && Boolean(String(p.key || '').trim()))
        } catch {
          return true
        }
      }
      verifyKey().then((hasKey) => {
        if (cancelled || !openRef.current) return
        if (!hasKey) {
          setNeedsApiKey(true)
          setMicReady(false)
          return
        }
        startClientListen()
      })
    } else {
      stopClientRec()
      try { window.speechSynthesis?.cancel() } catch {}
      setNeedsApiKey(false)
      setMicReady(false)
      setHearing(false)
      setSpeaking(false)
    }

    return () => {
      cancelled = true
      stopClientRec()
      try { window.speechSynthesis?.cancel() } catch {}
    }
  }, [effectiveEngine, open, mode])

  // Esc closes API key prompt or stops running action
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (needsApiKeyRef.current) {
        setNeedsApiKey(false)
        onCloseRef.current()
        return
      }
      if (runningRef.current) {
        if (effectiveEngine === 'pc') post('/api/pilot/stop', {}).catch(() => {})
        else if (effectiveEngine === 'client') {
          try { window.speechSynthesis?.cancel() } catch {}
          post('/api/cancel', {}).catch(() => {})
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, effectiveEngine])

  // Live WebSocket state updates (PC engine)
  useEffect(() => {
    if (engine !== 'pc') return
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
      } else if (m.phase === 'paused') {
        setPaused(Boolean(m.active))
      } else if (m.phase === 'job' && m.job) {
        const on = m.job.state === 'working' || m.job.state === 'asking'
        setStep(on ? String(m.job.step || '') : '')
        if (!on) setPaused(false)
        if (!m.job.background) setSt((old) => ({ ...old, running: on, status: on ? 'acting' : 'idle', nx: null, ny: null }))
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
      } else if (m.phase === 'stopped' || m.phase === 'error') {
        setSt((old) => ({ ...old, running: false, status: 'idle', nx: null, ny: null }))
      }
    }
    window.addEventListener('fulato:pilot-event', onEv)
    return () => window.removeEventListener('fulato:pilot-event', onEv)
  }, [engine])

  // Backup poll while running (PC engine)
  useEffect(() => {
    if (engine !== 'pc' || !open || !st.running) return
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
  }, [engine, open, st.running, st.run_id])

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

  const statusText = speaking
    ? 'Speaking…'
    : st.running
      ? st.status === 'acting'
        ? paused ? 'Your turn' : step || 'Working…'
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
    if (effectiveEngine === 'pc') {
      post('/api/pilot/stop', {}).catch(() => {})
    } else if (effectiveEngine === 'android') {
      PilotOverlay.stop().catch(() => {})
      onClose()
    } else {
      try { window.speechSynthesis?.cancel() } catch {}
      setSpeaking(false)
      post('/api/cancel', {}).catch(() => {})
    }
  }

  const targetLeft = st.running && st.nx !== null ? `${Math.max(8, Math.min(92, st.nx * 100))}%` : '50%'
  const targetTop = st.running && st.ny !== null ? `${Math.max(6, Math.min(82, st.ny * 100))}%` : '14px'
  const auraScale = 1 + audioLevel * 0.52

  const closeKeyPrompt = () => {
    setNeedsApiKey(false)
    onClose()
  }

  const openApiKeys = () => {
    setNeedsApiKey(false)
    onClose()
    window.dispatchEvent(new CustomEvent('fulato:open-settings', { detail: 'apis' }))
  }

  // the questions stay visible in the app too, also when the flower floats outside of it
  const asks = <BloomAsks />
  if (nativeOverlay && !needsApiKey) return createPortal(asks, document.body)

  return createPortal(
    <>{asks}<AnimatePresence>
      {open && needsApiKey && (
        <motion.div
          key="pilot-key-backdrop"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.18 }}
          className="pilot-key-backdrop"
          onClick={closeKeyPrompt}
          role="dialog"
          aria-modal="true"
          aria-labelledby="pilot-key-title"
        >
          <motion.div
            key="pilot-key-card"
            initial={{ opacity: 0, scale: 0.92, y: 18 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.94, y: 12 }}
            transition={{ type: 'spring', stiffness: 320, damping: 28 }}
            className="pilot-key-modal"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              className="pilot-key-close"
              onClick={closeKeyPrompt}
              aria-label="Close"
            >
              <X size={16} />
            </button>

            <div className="pilot-key-hero">
              <div className="pilot-key-hero-ring">
                <div className="pilot-key-flower">
                  <Logo size={54} mood="glad" />
                </div>
                <motion.span
                  className="pilot-key-badge"
                  animate={{ y: [0, -3, 0], rotate: [0, -6, 6, 0] }}
                  transition={{ duration: 2.6, repeat: Infinity, ease: 'easeInOut' }}
                  aria-hidden="true"
                >
                  <KeyRound size={14} strokeWidth={2.2} />
                </motion.span>
              </div>
            </div>

            <h2 id="pilot-key-title" className="pilot-key-title">
              Connect an API Key to Activate Bloom
            </h2>
            <p className="pilot-key-sub">
              FULATO Bloom uses your AI API key for real-time voice, live screen vision across all monitors, and hands-free automation.
            </p>

            <div className="pilot-key-steps">
              {[
                {
                  icon: Sparkles,
                  title: '1. Pick a Free Provider',
                  desc: 'Google Gemini, Groq, or OpenRouter (free tier available)',
                },
                {
                  icon: ShieldCheck,
                  title: '2. Paste Your Key Once',
                  desc: 'Encrypted privately under your own account',
                },
                {
                  icon: KeyRound,
                  title: '3. Tap Bloom Anywhere',
                  desc: 'Instant floating voice & screen control',
                },
              ].map((step, i) => {
                const Icon = step.icon
                return (
                  <motion.div
                    key={step.title}
                    className="pilot-key-step"
                    initial={{ opacity: 0, x: -10 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.06 * i + 0.08, duration: 0.25 }}
                  >
                    <span className="pilot-key-step-ico" aria-hidden="true">
                      <Icon size={15} strokeWidth={1.9} />
                    </span>
                    <div className="min-w-0">
                      <div className="pilot-key-step-title">{step.title}</div>
                      <div className="pilot-key-step-desc">{step.desc}</div>
                    </div>
                  </motion.div>
                )
              })}
            </div>

            <div className="pilot-key-pills" aria-label="Supported providers">
              {['Gemini (Free)', 'Groq (Free)', 'OpenRouter', 'OpenAI', 'Claude', '+11 more'].map((name) => (
                <span key={name} className="pilot-key-pill">{name}</span>
              ))}
            </div>

            <div className="pilot-key-actions">
              <motion.button
                type="button"
                whileHover={{ scale: 1.015 }}
                whileTap={{ scale: 0.97 }}
                className="pilot-key-cta"
                onClick={openApiKeys}
              >
                <KeyRound size={15} strokeWidth={2} />
                <span>Add API Key Now</span>
                <ArrowRight size={15} strokeWidth={2} />
              </motion.button>
              <button
                type="button"
                className="pilot-key-cancel"
                onClick={closeKeyPrompt}
              >
                Maybe later
              </button>
            </div>
          </motion.div>
        </motion.div>
      )}
      {open && !needsApiKey && !nativeOverlay && (
        <motion.div
          key="pilot-orb"
          drag
          dragMomentum={false}
          initial={{ opacity: 0, y: -26, x: '-50%', scale: 0.88 }}
          animate={{ opacity: 1, y: 0, x: '-50%', scale: 1, left: targetLeft, top: targetTop }}
          exit={{ opacity: 0, y: -22, x: '-50%', scale: 0.88 }}
          transition={{ type: 'spring', stiffness: 260, damping: 26 }}
          className="pilot-orb-wrap"
          aria-label="FULATO Bloom"
        >
          <button
            type="button"
            className={`pilot-orb-btn ${hearing || micReady || speaking ? 'is-listening' : ''} ${st.running ? 'is-running' : ''}`}
            onClick={() => {
              if (st.running || speaking) {
                stopNow()
              } else if (effectiveEngine === 'pc') {
                post('/api/pilot/wake', {}).catch(() => {})
              }
            }}
            title={st.running || speaking ? 'Click to stop' : 'Listening. Drag me anywhere'}
          >
            <span
              className="pilot-orb-ring"
              style={{ transform: `scale(${Math.min(1.24, 1 + audioLevel * 0.24).toFixed(3)})` }}
              aria-hidden="true"
            />
            <span
              className="pilot-orb-aura"
              style={{ transform: `scale(${auraScale.toFixed(2)})`, opacity: Math.min(0.85, 0.3 + audioLevel * 0.55) }}
              aria-hidden="true"
            />
            <span className="pilot-orb-core">
              <Logo size={52} mood={flowerMood} />
            </span>
          </button>

          <div className="pilot-orb-pill">
            {hearing || speaking || st.running ? (
              <span className={`pilot-eq ${st.running ? 'is-act' : ''}`} aria-hidden="true"><i /><i /><i /><i /></span>
            ) : (
              <span className="pilot-orb-dot is-live" />
            )}
            <span className="pilot-orb-text">{statusText}</span>
            <div className="pilot-orb-actions">
              {st.running || speaking ? (
                <button type="button" onClick={stopNow} className="pilot-orb-mini is-stop" title="Stop" aria-label="Stop">
                  <Square size={10} />
                </button>
              ) : (
                <button type="button" onClick={onClose} className="pilot-orb-mini" title="Close Bloom" aria-label="Close Bloom">
                  <X size={11} />
                </button>
              )}
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence></>,
    document.body,
  )
}
