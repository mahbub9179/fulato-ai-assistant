/** Premium 10-step First-Run Voice & Assistant Setup Wizard.
 *  Guides users through account check, AI provider check, live microphone test,
 *  assistant identity & wake phrase, multilingual voice/language, background operation,
 *  permissions, live test, and completion — never starting background listening without consent. */
import { AnimatePresence, motion } from 'framer-motion'
import {
  AlertCircle, Bell, Check, CheckCircle2, ChevronLeft, ChevronRight, Globe, KeyRound,
  Layers, Loader2, Mic, Shield, Sparkles, Volume2, X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { api, isStandaloneConn, post, toast, useStore } from './api'
import { Logo } from './brand'
import { PermissionStatus, usePermissions } from './permissions'

const WIZARD_DONE_KEY = 'fulato.voice_setup_v1_done'
const WAKE_PRESETS = ['Hey Mahbub', 'Mahbub', 'Hey FULATO', 'FULATO'] as const
const LANGUAGES = [
  ['auto', 'Auto (match my language)'],
  ['English', 'English'],
  ['Bengali', 'Bengali (বাংলা)'],
  ['Arabic', 'Arabic (العربية)'],
  ['Hindi', 'Hindi (हिन्दी)'],
  ['Urdu', 'Urdu (اردو)'],
  ['Spanish', 'Spanish'],
  ['French', 'French'],
  ['German', 'German'],
  ['Japanese', 'Japanese'],
  ['Korean', 'Korean'],
  ['Turkish', 'Turkish'],
] as const

export function isSetupWizardDone(): boolean {
  try { return localStorage.getItem(WIZARD_DONE_KEY) === '1' } catch { return true }
}

export function markSetupWizardDone() {
  try { localStorage.setItem(WIZARD_DONE_KEY, '1') } catch {}
}

function StatusChip({ status }: { status: PermissionStatus }) {
  const map: Record<PermissionStatus, [string, string]> = {
    granted: ['Granted', 'bg-emerald-500/15 text-emerald-300 ring-emerald-400/30'],
    not_requested: ['Not set', 'bg-white/[0.06] text-slate-300 ring-white/10'],
    denied: ['Denied', 'bg-amber-500/15 text-amber-200 ring-amber-400/30'],
    settings_required: ['Settings required', 'bg-rose-500/15 text-rose-200 ring-rose-400/30'],
    restricted: ['Restricted by OS', 'bg-rose-500/15 text-rose-200 ring-rose-400/30'],
    not_supported: ['Not supported', 'bg-white/[0.05] text-slate-400 ring-white/10'],
    unavailable: ['Unavailable', 'bg-amber-500/15 text-amber-200 ring-amber-400/30'],
    error: ['Error', 'bg-rose-500/15 text-rose-200 ring-rose-400/30'],
  }
  const [label, cls] = map[status] || map.not_requested
  return <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium ring-1 ${cls}`}>{label}</span>
}

export default function SetupWizard({ onClose, onOpenKeys }: { onClose: () => void; onOpenKeys: () => void }) {
  const { user, conn, online } = useStore(useShallow((s) => ({ user: s.user, conn: s.conn, online: s.online })))
  const standalone = isStandaloneConn(conn)
  const { platform, items, refresh, requestMic, requestNotifications, openSettings } = usePermissions()

  const [step, setStep] = useState(0)
  const [assistantName, setAssistantName] = useState('Mahbub')
  const [wakePhrase, setWakePhrase] = useState('Hey Mahbub')
  const [customWake, setCustomWake] = useState('')
  const [replyLang, setReplyLang] = useState('auto')
  const [providerOk, setProviderOk] = useState<boolean | null>(null)
  const [providerName, setProviderName] = useState('')
  const [testingProvider, setTestingProvider] = useState(false)
  const [micLevel, setMicLevel] = useState(0)
  const [micTesting, setMicTesting] = useState(false)
  const [voiceTested, setVoiceTested] = useState(false)
  const [bgOptIn, setBgOptIn] = useState(true)
  const [startupOptIn, setStartupOptIn] = useState(false)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const streamRef = useRef<MediaStream | null>(null)

  const totalSteps = 10
  const micPerm = items.find((i) => i.id === 'microphone')
  const notifPerm = items.find((i) => i.id === 'notifications')
  const activeWake = customWake.trim() || wakePhrase
  const isCustomUnverified = !!customWake.trim() && !WAKE_PRESETS.some((p) => p.toLowerCase() === customWake.trim().toLowerCase())

  useEffect(() => {
    refresh()
    const onFocus = () => refresh()
    window.addEventListener('focus', onFocus)
    return () => {
      window.removeEventListener('focus', onFocus)
      stopMicTest()
    }
  }, [])

  const checkProviders = async () => {
    setTestingProvider(true)
    try {
      const r = await api('/api/ws/info')
      const models = (r.models || []).filter((m: any) => m.value !== 'auto')
      setProviderOk(models.length > 0)
      setProviderName(r.main || models[0]?.label || '')
    } catch {
      setProviderOk(false)
    } finally {
      setTestingProvider(false)
    }
  }

  useEffect(() => {
    if (step === 2 || step === 8 || step === 9) checkProviders()
  }, [step])

  const stopMicTest = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    audioCtxRef.current?.close().catch(() => {})
    audioCtxRef.current = null
    setMicTesting(false)
    setMicLevel(0)
  }

  const startMicTest = async () => {
    if (micTesting) { stopMicTest(); return }
    const st = await requestMic()
    if (st !== 'granted') return
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      const ctx = new AudioContext()
      audioCtxRef.current = ctx
      const src = ctx.createMediaStreamSource(stream)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 256
      src.connect(analyser)
      setMicTesting(true)
      const buf = new Uint8Array(analyser.frequencyBinCount)
      const tick = () => {
        if (!streamRef.current) return
        analyser.getByteFrequencyData(buf)
        const avg = buf.reduce((a, b) => a + b, 0) / buf.length
        setMicLevel(Math.min(100, Math.round(avg * 2.2)))
        requestAnimationFrame(tick)
      }
      tick()
    } catch {
      toast('Could not open microphone stream', false)
    }
  }

  const testVoice = () => {
    try {
      const utter = new SpeechSynthesisUtterance(
        replyLang === 'Bengali'
          ? 'হ্যালো! আমি প্রস্তুত। কীভাবে সাহায্য করতে পারি?'
          : `Hello! ${assistantName} is ready. How can I help you today?`,
      )
      window.speechSynthesis?.cancel()
      window.speechSynthesis?.speak(utter)
      setVoiceTested(true)
    } catch {
      toast('Voice preview is not supported in this WebView', false)
    }
  }

  const finish = async () => {
    stopMicTest()
    try {
      await post('/api/settings', { reply_language: replyLang })
    } catch {}
    markSetupWizardDone()
    toast(`${assistantName} is ready`)
    onClose()
  }

  const skip = () => {
    stopMicTest()
    markSetupWizardDone()
    onClose()
  }

  const pct = Math.round(((step + 1) / totalSteps) * 100)

  return (
    <motion.div className="fixed inset-0 z-[75] bg-[#070b14]/95 backdrop-blur-md flex items-center justify-center p-3 sm:p-6 overflow-y-auto"
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <motion.div role="dialog" aria-modal="true" aria-label="FULATO Setup Wizard"
        initial={{ opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10 }}
        className="w-full max-w-[540px] max-h-[92dvh] flex flex-col rounded-2xl bg-[#0e1524] border border-white/10 shadow-[0_32px_90px_-24px_rgba(0,0,0,0.85)] overflow-hidden">

        {/* Header + Progress */}
        <div className="shrink-0 px-5 pt-4 pb-3 border-b border-white/[.07]">
          <div className="flex items-center gap-2.5">
            <Logo size={24} />
            <span className="text-[13px] font-semibold tracking-[0.14em] text-white flex-1">FULATO SETUP</span>
            <span className="text-[11.5px] text-slate-400">Step {step + 1} of {totalSteps}</span>
            <button type="button" onClick={skip} title="Close setup" aria-label="Close setup"
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/5"><X size={16} /></button>
          </div>
          <div className="mt-3 h-1 rounded-full bg-white/[0.08] overflow-hidden">
            <div className="h-full rounded-full bg-[#287df0] transition-all duration-300" style={{ width: `${pct}%` }} />
          </div>
        </div>

        {/* Step Content */}
        <div className="flex-1 min-h-0 overflow-y-auto scroll-thin p-5 sm:p-6">
          <AnimatePresence mode="wait">
            <motion.div key={step} initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }} transition={{ duration: 0.16 }}>

              {step === 0 && (
                <div className="text-center space-y-4 py-2">
                  <div className="w-16 h-16 mx-auto rounded-2xl bg-[#131d31] ring-1 ring-white/10 grid place-items-center shadow-[0_14px_40px_-12px_rgba(40,125,240,0.5)]">
                    <Logo size={40} />
                  </div>
                  <h2 className="text-[22px] font-bold text-white tracking-tight">Meet Your Personal AI Assistant</h2>
                  <p className="text-[14px] text-slate-300 leading-relaxed max-w-md mx-auto">
                    Your personal assistant, always ready when you need it — with full consent, transparent privacy controls, and support for every language.
                  </p>
                  <div className="grid grid-cols-2 gap-2.5 text-left pt-2">
                    {[
                      [Mic, 'Local Wake Phrase', 'Hands-free activation with no continuous cloud audio'],
                      [Globe, 'Every Language', 'Speak and reply in any language & voice'],
                      [Layers, 'Your AI Providers', 'Works with Gemini, Groq, OpenRouter, Claude, OpenAI & local models'],
                      [Shield, 'Privacy First', 'Clear mic indicators & instant stop controls'],
                    ].map(([Icon, title, desc]: any) => (
                      <div key={title} className="rounded-xl bg-white/[0.03] border border-white/[.07] p-3">
                        <Icon size={16} className="text-[#5b9dff] mb-1.5" />
                        <div className="text-[13px] font-semibold text-white">{title}</div>
                        <div className="text-[11.5px] text-slate-400 leading-snug mt-0.5">{desc}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {step === 1 && (
                <div className="space-y-4">
                  <h2 className="text-[19px] font-bold text-white">Account & Sync</h2>
                  <p className="text-[13.5px] text-slate-400">Your FULATO account keeps your settings and AI workspace synced across web, Windows, and Android.</p>
                  <div className="rounded-xl bg-white/[0.04] border border-white/10 p-4 flex items-center gap-3.5">
                    <div className="w-11 h-11 rounded-full bg-gradient-to-br from-[#287df0] to-[#1d4ed8] grid place-items-center text-white font-bold">
                      {((user?.first?.[0] || '') + (user?.last?.[0] || '')).toUpperCase() || 'U'}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-[15px] font-semibold text-white truncate">{user ? `${user.first} ${user.last}`.trim() : 'Signed in'}</div>
                      <div className="text-[12.5px] text-slate-400 truncate">{user?.email || 'Local account'} · {user?.role === 'admin' ? 'Admin' : 'Member'}</div>
                    </div>
                    <CheckCircle2 size={20} className="text-emerald-400 shrink-0" />
                  </div>
                </div>
              )}

              {step === 2 && (
                <div className="space-y-4">
                  <h2 className="text-[19px] font-bold text-white">AI Provider Setup</h2>
                  <p className="text-[13.5px] text-slate-400">
                    Verify at least one AI provider (Free or Paid API key, or local PC model). API keys are stored encrypted per account and never shared.
                  </p>
                  <div className="rounded-xl bg-white/[0.04] border border-white/10 p-4 flex items-center gap-3">
                    <KeyRound size={20} className={providerOk ? 'text-emerald-400' : 'text-amber-300'} />
                    <div className="flex-1 min-w-0">
                      <div className="text-[14px] font-semibold text-white">
                        {testingProvider ? 'Checking AI providers…' : providerOk ? `Connected (${providerName})` : 'No AI provider connected yet'}
                      </div>
                      <div className="text-[12px] text-slate-400">
                        {providerOk ? 'Ready to answer voice and text commands.' : 'Add a Free key (Gemini, Groq, OpenRouter, NVIDIA) or Paid key.'}
                      </div>
                    </div>
                    {testingProvider && <Loader2 size={16} className="animate-spin text-slate-400" />}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" onClick={() => { onOpenKeys(); }} className="btn btn-primary !h-9 text-xs">
                      <KeyRound size={14} />Open API Keys
                    </button>
                    <button type="button" onClick={checkProviders} className="btn !h-9 text-xs">Re-check</button>
                  </div>
                </div>
              )}

              {step === 3 && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-[19px] font-bold text-white">Microphone Setup</h2>
                    {micPerm && <StatusChip status={micPerm.status} />}
                  </div>
                  <p className="text-[13.5px] text-slate-400">
                    FULATO needs microphone access to recognize your wake phrase locally and understand your voice commands.
                  </p>
                  <div className="rounded-xl bg-white/[0.04] border border-white/10 p-4 space-y-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <button type="button" onClick={startMicTest} className="btn btn-primary !h-9 text-xs">
                        <Mic size={14} />{micTesting ? 'Stop Mic Test' : 'Allow & Test Microphone'}
                      </button>
                      <button type="button" onClick={() => openSettings('microphone')} className="btn !h-9 text-xs">
                        Open Microphone Settings
                      </button>
                      <button type="button" onClick={() => refresh()} className="btn !h-9 text-xs">Re-check</button>
                    </div>
                    <div className="space-y-1">
                      <div className="flex justify-between text-[11px] text-slate-400">
                        <span>Live microphone level</span>
                        <span>{micTesting ? `${micLevel}%` : 'Idle'}</span>
                      </div>
                      <div className="h-2 rounded-full bg-white/[0.08] overflow-hidden">
                        <div className="h-full rounded-full bg-emerald-400 transition-all duration-75" style={{ width: `${micLevel}%` }} />
                      </div>
                    </div>
                    {micPerm && micPerm.status !== 'granted' && (
                      <div className="rounded-lg bg-amber-500/10 border border-amber-400/25 p-3 text-[12px] text-amber-100 space-y-1.5">
                        <div className="font-semibold flex items-center gap-1.5"><AlertCircle size={14} />Microphone permission required to continue</div>
                        <p>{micPerm.recoveryInstructions}</p>
                        <p className="text-amber-200/80 font-mono text-[11px]">{micPerm.settingsDestination}</p>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {step === 4 && (
                <div className="space-y-4">
                  <h2 className="text-[19px] font-bold text-white">Assistant Name & Wake Phrase</h2>
                  <p className="text-[13.5px] text-slate-400">Display name and wake phrase are separate settings so you can personalize both.</p>
                  <label className="block space-y-1.5">
                    <span className="text-[12.5px] font-medium text-slate-200">Assistant display name</span>
                    <input className="field" value={assistantName} maxLength={30} onChange={(e) => setAssistantName(e.target.value)} placeholder="Mahbub" />
                  </label>
                  <div className="space-y-1.5">
                    <span className="text-[12.5px] font-medium text-slate-200">Wake phrase preset</span>
                    <div className="grid grid-cols-2 gap-2">
                      {WAKE_PRESETS.map((p) => (
                        <button key={p} type="button" onClick={() => { setWakePhrase(p); setCustomWake('') }}
                          className={`h-10 rounded-xl px-3 text-[13px] font-medium border text-left transition ${
                            !customWake && wakePhrase === p ? 'border-[#287df0] bg-[#287df0]/15 text-white' : 'border-white/10 bg-white/[0.03] text-slate-300 hover:bg-white/[0.06]'
                          }`}>{p}</button>
                      ))}
                    </div>
                  </div>
                  <label className="block space-y-1.5">
                    <span className="text-[12.5px] font-medium text-slate-200">Or custom wake phrase</span>
                    <input className="field" value={customWake} maxLength={32} onChange={(e) => setCustomWake(e.target.value)} placeholder="Optional custom phrase" />
                  </label>
                  {isCustomUnverified && (
                    <div className="rounded-xl bg-amber-500/10 border border-amber-400/30 p-3 text-[12px] text-amber-200">
                      <strong>Custom Wake Phrase — Model Setup Required:</strong> Custom phrases require local keyword model verification before always-on activation.
                    </div>
                  )}
                </div>
              )}

              {step === 5 && (
                <div className="space-y-4">
                  <h2 className="text-[19px] font-bold text-white">Voice & Reply Language</h2>
                  <p className="text-[13.5px] text-slate-400">
                    FULATO supports all languages and voices. Pick Auto to match whatever language you speak, or lock a single reply language.
                  </p>
                  <label className="block space-y-1.5">
                    <span className="text-[12.5px] font-medium text-slate-200">Always reply in</span>
                    <select className="field" value={replyLang} onChange={(e) => setReplyLang(e.target.value)}>
                      {LANGUAGES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  </label>
                  <button type="button" onClick={testVoice} className="btn btn-primary !h-9 text-xs">
                    <Volume2 size={14} />{voiceTested ? 'Voice Preview Played ✓' : 'Test Voice Output'}
                  </button>
                </div>
              )}

              {step === 6 && (
                <div className="space-y-4">
                  <h2 className="text-[19px] font-bold text-white">Background Operation ({platform === 'android' ? 'Android' : 'Windows'})</h2>
                  <p className="text-[13.5px] text-slate-400">
                    {platform === 'android'
                      ? 'Android requires a visible foreground notification while background listening is active. Force Stop always pauses background services until you reopen FULATO.'
                      : 'Closing the main window keeps FULATO ready in the Windows System Tray. Choosing Quit in the tray stops listening completely.'}
                  </p>
                  <label className="flex items-start gap-3 rounded-xl bg-white/[0.03] border border-white/10 p-3.5 cursor-pointer">
                    <input type="checkbox" className="mt-1" checked={bgOptIn} onChange={(e) => setBgOptIn(e.target.checked)} />
                    <span className="text-[13px] text-slate-200">
                      <strong>Keep listening available in background</strong>
                      <span className="block text-[11.5px] text-slate-400 mt-0.5">Local wake detection only — never streams continuous audio to cloud APIs.</span>
                    </span>
                  </label>
                  {platform === 'windows' && (
                    <label className="flex items-start gap-3 rounded-xl bg-white/[0.03] border border-white/10 p-3.5 cursor-pointer">
                      <input type="checkbox" className="mt-1" checked={startupOptIn} onChange={(e) => setStartupOptIn(e.target.checked)} />
                      <span className="text-[13px] text-slate-200">
                        <strong>Launch quietly on Windows login (optional)</strong>
                        <span className="block text-[11.5px] text-slate-400 mt-0.5">Configurable anytime in Windows Settings → Apps → Startup.</span>
                      </span>
                    </label>
                  )}
                </div>
              )}

              {step === 7 && (
                <div className="space-y-3.5">
                  <h2 className="text-[19px] font-bold text-white">Permissions & Privacy Health</h2>
                  <p className="text-[13px] text-slate-400">Only permissions needed for your chosen features are requested. Optional permissions (Contacts, Calls) are asked only when used.</p>
                  <div className="space-y-2">
                    {items.map((it) => (
                      <div key={it.id} className="rounded-xl bg-white/[0.03] border border-white/[.08] p-3 flex items-start gap-3">
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="text-[13px] font-semibold text-white">{it.name}</span>
                            <span className="text-[10px] uppercase tracking-wider text-slate-500">{it.required ? 'Essential' : 'Optional'}</span>
                          </div>
                          <div className="text-[11.5px] text-slate-400 mt-0.5">{it.purpose}</div>
                          {it.status !== 'granted' && (
                            <div className="flex flex-wrap gap-1.5 mt-2">
                              {it.id === 'microphone' && (
                                <button type="button" onClick={() => requestMic()} className="btn btn-primary !h-7 !px-2.5 text-[11px]">Allow</button>
                              )}
                              {it.id === 'notifications' && (
                                <button type="button" onClick={() => requestNotifications()} className="btn btn-primary !h-7 !px-2.5 text-[11px]">Allow</button>
                              )}
                              <button type="button" onClick={() => openSettings(it.id)} className="btn !h-7 !px-2.5 text-[11px]">
                                Open Settings
                              </button>
                            </div>
                          )}
                        </div>
                        <StatusChip status={it.status} />
                      </div>
                    ))}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" onClick={() => refresh()} className="btn !h-8 text-xs">Re-check All Permissions</button>
                  </div>
                </div>
              )}

              {step === 8 && (
                <div className="space-y-4">
                  <h2 className="text-[19px] font-bold text-white">Test Your Assistant</h2>
                  <p className="text-[13.5px] text-slate-400">Quick health check before finishing setup.</p>
                  <div className="space-y-2">
                    {[
                      ['Microphone access', micPerm?.status === 'granted'],
                      ['AI provider ready', !!providerOk],
                      ['Internet status', online],
                      ['Wake phrase configured', !isCustomUnverified],
                    ].map(([label, ok]: any) => (
                      <div key={label} className="flex items-center justify-between rounded-xl bg-white/[0.03] border border-white/[.08] px-3.5 py-2.5 text-[13px]">
                        <span className="text-slate-200">{label}</span>
                        {ok ? <span className="text-emerald-400 flex items-center gap-1 text-xs font-medium"><Check size={14} />Ready</span>
                          : <span className="text-amber-300 text-xs">Optional / Limited mode</span>}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {step === 9 && (
                <div className="text-center space-y-4 py-2">
                  <div className="w-14 h-14 mx-auto rounded-2xl bg-emerald-500/15 ring-1 ring-emerald-400/35 grid place-items-center text-emerald-300">
                    <Sparkles size={28} />
                  </div>
                  <h2 className="text-[22px] font-bold text-white">Your Assistant Is Ready</h2>
                  <div className="rounded-xl bg-white/[0.03] border border-white/10 p-3.5 text-left text-[12.5px] space-y-1.5">
                    <div className="flex justify-between"><span className="text-slate-400">Assistant Name</span><span className="text-white font-medium">{assistantName}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">Wake Phrase</span><span className="text-white font-medium">{activeWake}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">AI Provider</span><span className="text-white font-medium truncate max-w-[60%]">{providerOk ? providerName : 'Add key in API Keys'}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">Reply Language</span><span className="text-white font-medium">{replyLang === 'auto' ? 'Auto (all languages)' : replyLang}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">Microphone</span><span className="text-white font-medium">{micPerm?.status === 'granted' ? 'Granted' : 'Setup / Limited Mode'}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">Mode</span><span className="text-white font-medium">{standalone ? 'Standalone API' : 'Local + Cloud'}</span></div>
                  </div>
                </div>
              )}

            </motion.div>
          </AnimatePresence>
        </div>

        {/* Footer Controls */}
        <div className="shrink-0 px-5 py-3.5 border-t border-white/[.07] bg-[#0b101d] flex items-center gap-2">
          {step > 0 ? (
            <button type="button" onClick={() => setStep((s) => Math.max(0, s - 1))} className="btn !h-9 px-3 text-xs">
              <ChevronLeft size={14} />Back
            </button>
          ) : (
            <button type="button" onClick={skip} className="text-xs text-slate-400 hover:text-slate-200 px-2">Skip for now</button>
          )}
          <div className="flex-1" />
          {step < totalSteps - 1 ? (
            <button
              type="button"
              disabled={step === 3 && micPerm?.status !== 'granted'}
              title={step === 3 && micPerm?.status !== 'granted' ? 'Grant microphone access first to continue' : 'Continue'}
              onClick={() => setStep((s) => Math.min(totalSteps - 1, s + 1))}
              className="btn btn-primary !h-9 px-4 text-xs disabled:opacity-45 disabled:cursor-not-allowed"
            >
              Continue<ChevronRight size={14} />
            </button>
          ) : (
            <button type="button" onClick={finish} className="btn btn-primary !h-9 px-5 text-xs font-semibold">
              Start Using FULATO
            </button>
          )}
        </div>
      </motion.div>
    </motion.div>
  )
}
