import { link } from './edition'
import { AnimatePresence, motion } from 'framer-motion'
import {
  AlarmClock, Rocket, Bot, Clapperboard, Copy, KeyRound, Languages, LayoutDashboard, Menu, Eye, EyeOff, Code2, Cpu, FileText, Film, Image as ImageIcon, LayoutGrid, Loader2, Lock, MemoryStick, MessageSquare, Mic, MicOff,
  Maximize2, Minus, MonitorCog, MonitorSmartphone, PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen, PenLine, Play, Plug, Plus, Search, Send, Settings, SkipForward,
  Sparkles, Square, SquarePen, Volume1, Volume2, VolumeX, Wifi, WifiOff, X, Layers, ShieldCheck, Shield, LogOut, Megaphone, Info,
  CalendarDays, Clock, Sun, Moon, Cloud, CloudSun, CloudMoon, CloudRain, CloudSnow, CloudLightning, CloudFog, MapPin, ChevronRight, Activity,
} from 'lucide-react'
import Scenery, { phaseOf } from './Scenery'
import { Suspense, lazy, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { nextAlerts, api, connectLive, isNative, isStandaloneConn, loadSite, myPhotoUrl, photoUrl, post, signOut, toast, useStore, videoOn } from './api'
import { Logo, greeting, phaseSubtitle } from './brand'
import { useMedia } from './hooks'
import ToolsMenu from './ToolsMenu'
import { pickActiveLocalModel } from './localModels'
import { langOfText, micProblem } from './deviceVoice'
import ConnectScreen from './Connect'
import AuthScreen from './Auth'
import { ModelPicker, chatModel } from './ModelPicker'
import { openAutopilot, openTranslate, openWorkspace, useAutopilot, useCompare, useTranslate, useWs, type WsId } from './overlays'
import { AboutModal, ProfileModal } from './Profile'
import { ApprovalPrompt, EmergencyStop } from './Safety'
import ChatPictures from './ChatPictures'
import { backgroundAsk } from './pictureAsk'
import { ConfirmHost, askSignOut } from './ConfirmDialog'
import { isSetupWizardDone } from './SetupWizard'
import FloatingAssistant from './FloatingAssistant'
import { PilotIsland, type PilotEngine, type PilotMode } from './FlowerPilot'
import { playCancelSound, playSendSound, playToggleSound } from './sounds'

const SettingsPanel = lazy(() => import('./SettingsPanel'))
const AdminPanel = lazy(() => import('./Admin'))
const OnlineAdmin = lazy(() => import('./OnlineAdmin'))
const Studio = lazy(() => import('./Studio')), Watch = lazy(() => import('./Watch'))
const SetupWizard = lazy(() => import('./SetupWizard'))
const Workspace = lazy(() => import('./Workspace').then((m) => ({ default: m.Workspace })))
const Autopilot = lazy(() => import('./Autopilot').then((m) => ({ default: m.Autopilot })))
const Translate = lazy(() => import('./Translate').then((m) => ({ default: m.Translate })))
const Compare = lazy(() => import('./Compare'))

/** Brand, owner and photo: set by the admin, updated live. */
function useBrand() {
  const site = useStore((s) => s.site)
  const conn = useStore((s) => s.conn)
  return { site, photo: photoUrl(site, conn) }
}

/** The signed-in person's picture: the owner photo for admins, otherwise their initials. */
function Avatar({ className = '' }: { className?: string }) {
  const user = useStore((s) => s.user)
  const { photo } = useBrand()
  if (user?.photo_v) return <img src={myPhotoUrl(user.photo_v)} alt="" draggable={false} className={`rounded-full object-cover ${className}`} />
  if (!user || user.role === 'admin') return <img src={photo} alt="" draggable={false} className={`rounded-full object-cover ${className}`} />
  return (
    <span className={`rounded-full grid place-items-center bg-gradient-to-br from-[#2f8cff] to-[#1d4ed8] text-white font-semibold ${className}`}>
      {(user.first[0] || '') + (user.last[0] || '')}
    </span>
  )
}

function Headline({ text, className = '' }: { text: string; className?: string }) {
  const i = text.toLowerCase().indexOf('help you')
  const words = text.split(' ')
  const [a, b, c] = i >= 0 ? [text.slice(0, i), text.slice(i, i + 8), text.slice(i + 8)]
    : [words.slice(0, -2).join(' ') + ' ', words.slice(-2).join(' '), '']
  return <h1 className={className}>{a}<span className="grad-text">{b}</span>{c}<span className="caret" /></h1>
}

function Announcement() {
  const text = useStore((s) => s.site.announcement)
  if (!text) return null
  return (
    <div dir="auto" className="bn flex items-start gap-2.5 rounded-xl border border-amber-300/30 bg-amber-300/10 px-3.5 py-2.5 text-[14px] text-amber-100">
      <Megaphone size={16} className="shrink-0 mt-0.5 text-amber-300" /><span className="min-w-0 break-words">{text}</span>
    </div>
  )
}

const STATE_LABEL: Record<string, string> = {
  listening: 'Listening', idle: 'Ready', thinking: 'Thinking', speaking: 'Speaking', starting: 'Starting', error: 'Error', offline: 'Offline',
}

const PRO_MODE_KEY = 'fulato.pro_mode'
const RIGHT_RAIL_KEY = 'fulato.right_rail.collapsed'

export default function App() {
  const { conn, needPair, connected, needSignin, user, studio, about, set } = useStore(useShallow((s) => ({
    conn: s.conn, needPair: s.needPair, connected: s.connected, needSignin: s.needSignin,
    user: s.user, studio: s.studio, about: s.about, set: s.set,
  })))
  const canVideo = useStore((s) => videoOn(s.site, s.user))
  useEffect(() => { if (!canVideo && studio) set({ studio: false }) }, [canVideo, studio])
  const brand = useStore((s) => s.site.brand)
  const [panel, setPanel] = useState<string | null>(null)
  const [apps, setApps] = useState(false)
  const [admin, setAdmin] = useState(false)
  const [menu, setMenu] = useState(false)
  const [wizard, setWizard] = useState(false)
  const [proMode, setProMode] = useState<boolean>(() => {
    try { return localStorage.getItem(PRO_MODE_KEY) === '1' } catch { return false }
  })
  const toggleProMode = () => {
    setProMode((prev) => {
      const next = !prev
      try { localStorage.setItem(PRO_MODE_KEY, next ? '1' : '0') } catch {}
      playToggleSound(next)
      return next
    })
  }
  const wsOpen = useWs((s) => Boolean(s.open))
  const apOpen = useAutopilot((s) => s.open)
  const trOpen = useTranslate((s) => s.open)
  const cmpOpen = useCompare((s) => s.open)
  const overlayOpen = Boolean(wizard || panel || admin || apps || menu || studio || about || wsOpen || apOpen || trOpen || cmpOpen)
  const wide = useMedia('(min-width: 768px)')

  useEffect(() => {
    const openWiz = () => setWizard(true)
    window.addEventListener('fulato:open-setup', openWiz)
    return () => window.removeEventListener('fulato:open-setup', openWiz)
  }, [])

  // Native Android hardware/gesture Back button: close active modal/settings/drawer/workspace
  // consistently with X buttons; only exit from Home on double-press confirmation.
  const navRef = useRef({ wizard, panel, admin, apps, menu, overlayOpen, lastHomeBackMs: 0 })
  navRef.current.wizard = wizard
  navRef.current.panel = panel
  navRef.current.admin = admin
  navRef.current.apps = apps
  navRef.current.menu = menu
  navRef.current.overlayOpen = overlayOpen

  const pushedHistoryRef = useRef(false)
  const skipNextPopRef = useRef(false)

  useEffect(() => {
    if (isNative) return
    if (overlayOpen && !pushedHistoryRef.current) {
      if (window.history.state?.fulatoOverlay !== 1) {
        window.history.pushState({ fulatoOverlay: 1 }, '', window.location.href)
      }
      pushedHistoryRef.current = true
    } else if (!overlayOpen && pushedHistoryRef.current) {
      pushedHistoryRef.current = false
      if (window.history.state?.fulatoOverlay === 1) {
        skipNextPopRef.current = true
        window.history.back()
      }
    }
  }, [overlayOpen])

  useEffect(() => {
    const handleBack = (): boolean => {
      const cur = navRef.current
      const st = useStore.getState()
      const ws = useWs.getState()
      const ap = useAutopilot.getState()
      const tr = useTranslate.getState()

      // 1. Inner workspace modal (e.g., export/file dialog) or tools bottom sheet/popover
      if (document.querySelector('[data-ws-modal]')) {
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
        return true
      }
      if (st.toolsOpen) { st.set({ toolsOpen: false }); return true }
      // 2. Top-level overlays & Settings (identical to clicking Settings X button)
      if (cur.wizard) { setWizard(false); return true }
      if (cur.panel) { setPanel(null); return true }
      if (cur.admin) { setAdmin(false); return true }
      if (cur.apps) { setApps(false); return true }
      if (cur.menu) { setMenu(false); return true }
      if (st.about) { st.set({ about: '' }); return true }
      if (document.querySelector('[data-phone-editor]')) { window.dispatchEvent(new Event('fulato-studio-back')); return true }
      if (st.studio) { st.set({ studio: false }); return true }
      // 3. Full-screen secondary views (Translate, Workspace & Autopilot)
      if (useCompare.getState().open) { useCompare.setState({ open: false }); return true }
      if (tr.open) { useTranslate.setState({ open: false }); return true }
      if (ws.open) { ws.set({ open: null }); return true }
      if (ap.open) { useAutopilot.setState({ open: false }); return true }

      if (!isNative) return false

      // 4. Android Home screen: require second press within 2 seconds to avoid accidental exit
      const now = Date.now()
      if (now - cur.lastHomeBackMs > 2000) {
        cur.lastHomeBackMs = now
        toast('Press back again to exit')
        return true
      }
      cur.lastHomeBackMs = 0
      return false
    }

    ;(window as any).__fulatoHandleBack = handleBack
    const onPopState = () => {
      if (skipNextPopRef.current) {
        skipNextPopRef.current = false
        return
      }
      pushedHistoryRef.current = false
      const handled = handleBack()
      if (!isNative && handled) {
        window.setTimeout(() => {
          if (navRef.current.overlayOpen && !pushedHistoryRef.current) {
            window.history.pushState({ fulatoOverlay: 1 }, '', window.location.href)
            pushedHistoryRef.current = true
          }
        }, 0)
      }
    }
    window.addEventListener('popstate', onPopState)
    return () => {
      delete (window as any).__fulatoHandleBack
      window.removeEventListener('popstate', onPopState)
    }
  }, [])

  useEffect(() => { if (conn) loadSite() }, [conn])
  useEffect(() => { if (isNative) { pickActiveLocalModel() } }, [])
  useEffect(() => (conn && !needSignin ? connectLive() : undefined), [conn, needSignin])
  useEffect(() => { document.title = brand }, [brand])
  // an AI app shows its work: a link opens the studio, and an open FULATO follows by itself
  const [watch, setWatch] = useState(link.watch), signed = !!user
  useEffect(() => {
    if (!signed || !canVideo) return
    if (link.project) set({ studio: true })
    const live = (e: Event) => {
      const m = (e as CustomEvent).detail
      if (m.type !== 'studio_open' || !m.project || useStore.getState().studio) return
      if (m.finished) setWatch(m.project); else { link.project = m.project; set({ studio: true }) }
    }
    window.addEventListener('fulato-live', live)
    return () => window.removeEventListener('fulato-live', live)
  }, [signed, canVideo])
  useEffect(() => { if (user?.role !== 'admin' && !user?.online_admin) setAdmin(false) }, [user])
  useStatsPolling()
  useAudioState()

  if (!conn || (needPair && !connected)) return <ConnectScreen />
  if (needSignin) return <AuthScreen />
  if (!user) return (
    <>
      <div className="h-full w-full flex flex-col items-center justify-center gap-4 px-6 bg-[var(--bg)]">
        <motion.div
          animate={{ scale: [1, 1.04, 1], opacity: [0.9, 1, 0.9] }}
          transition={{ duration: 2.2, repeat: Infinity, ease: 'easeInOut' }}
        >
          <Logo size={56} />
        </motion.div>
        <div className="flex items-center gap-2 text-[14px] text-[var(--text-2)] font-medium">
          <Loader2 size={16} className="animate-spin text-[var(--accent-hi)]" />
          <span>Loading your workspace…</span>
        </div>
      </div>
    </>
  )

  return (
    <div className="h-full flex flex-col pt-safe pb-safe">
      <TitleBar onSettings={() => setPanel('general')} onMenu={() => setMenu(true)} proMode={proMode} onTogglePro={toggleProMode} />
      <div className="flex-1 min-h-0 flex gap-3 p-0 md:p-3 lg:gap-4 lg:p-4">
        <Sidebar onOpen={setPanel} onApps={() => setApps(true)} onAdmin={() => setAdmin(true)} />
        {wide && proMode ? (
          <main className="flex-1 min-w-0 min-h-0 flex flex-col md:grid md:grid-cols-[minmax(0,1fr)_minmax(265px,36%)] md:gap-3 lg:gap-4 xl:grid-cols-[minmax(0,1fr)_clamp(340px,28vw,470px)]">
            <Home onApps={() => setApps(true)} onOpen={setPanel} paused={overlayOpen} />
            <Chat wide={wide} onApps={() => setApps(true)} />
          </main>
        ) : wide ? (
          <main className="flex-1 min-w-0 min-h-0 flex gap-3 lg:gap-4">
            <Chat wide={wide} full onApps={() => setApps(true)} />
            <RightToolsRail />
          </main>
        ) : (
          <main className="flex-1 min-w-0 min-h-0 flex flex-col">
            <Chat wide={false} onApps={() => setApps(true)} />
          </main>
        )}
      </div>
      <Toast />
      <ApprovalPrompt />
      <ConfirmHost />
      <Suspense fallback={null}>
        <AnimatePresence>
          {panel && <SettingsPanel key="s" initial={panel} onClose={() => setPanel(null)} onAdmin={() => { setPanel(null); setAdmin(true) }} />}
          {admin && (user?.role === 'admin' ? <AdminPanel key="adm" onClose={() => setAdmin(false)} /> : <OnlineAdmin key="oadm" onClose={() => setAdmin(false)} />)}
          {apps && <AppsSheet key="a" onClose={() => setApps(false)} />}
          {studio && canVideo && <Studio key="v" onClose={() => set({ studio: false })} />}
        </AnimatePresence>
        {watch && user?.role === 'admin' && <Watch id={watch} onEdit={() => { link.project = watch; setWatch(''); set({ studio: true }) }} onClose={() => { setWatch(''); if (location.search) history.replaceState(history.state, '', location.pathname) }} />}
        {wsOpen && <Workspace />}
        {apOpen && <Autopilot />}
        {trOpen && <Translate />}
        {cmpOpen && <Compare />}
      </Suspense>
      <AnimatePresence>
        {menu && <MobileNav key="nav" onClose={() => setMenu(false)} onOpen={setPanel} onApps={() => setApps(true)} onAdmin={() => setAdmin(true)} />}
      </AnimatePresence>
      <AlertModal />
      <AboutLayer />
      <FloatingAssistant />
      <Suspense fallback={null}>
        <AnimatePresence>
          {wizard && <SetupWizard key="wiz" onClose={() => setWizard(false)} onOpenKeys={() => { setWizard(false); setPanel('apis') }} />}
        </AnimatePresence>
      </Suspense>
    </div>
  )
}

// ── screen helper on/off (it looks at the PC screen now and then and warns about mistakes) ──
function ScreenSwitch() {
  const [on, setOn] = useState<boolean | null>(null)
  useEffect(() => { api('/api/settings').then((s) => setOn(!!s.screen_helper)).catch(() => {}) }, [])
  if (on === null) return null
  const flip = async () => {
    const v = !on
    setOn(v)
    try { await post('/api/settings', { screen_helper: v }); toast(v ? 'Screen helper on: it looks at your screen now and then' : 'Screen helper off: it does not look at your screen', v) }
    catch (e: any) { setOn(!v); toast(String(e.message || e), false) }
  }
  const tip = on ? 'Screen helper on: it looks at your screen now and then to warn about mistakes. Click to turn off.' : 'Screen helper off. Click to let it look at your screen and help.'
  return (
    <motion.button whileTap={{ scale: 0.92 }} onClick={flip} title={tip} aria-label={tip} aria-pressed={on}
      className={`topbar-screen-btn hidden min-[420px]:flex items-center gap-1.5 text-[13px] font-medium px-2.5 py-1.5 rounded-full border transition ${
        on ? 'is-on border-violet-400/60 bg-violet-400/10 text-violet-200' : 'border-[var(--color-line)] text-slate-400'}`}>
      {on ? <Eye size={15} /> : <EyeOff size={15} />}<span className="hidden xl:inline">{on ? 'Screen on' : 'Screen off'}</span>
    </motion.button>
  )
}

// ── microphone on/off (wake name listening) ──────────────────────────────────
function MicSwitch() {
  const { micOn, mic, set, state, listenUntil } = useStore(useShallow((s) => ({
    micOn: s.micOn, mic: s.mic, set: s.set, state: s.state, listenUntil: s.listenUntil,
  })))
  const name = useStore((s) => s.name)
  const [, tick] = useState(0)
  const activeListening = !!(mic && micOn && state === 'listening' && listenUntil > Date.now())
  useEffect(() => {
    if (!activeListening) return
    const t = setInterval(() => tick((n) => n + 1), 1000)
    return () => clearInterval(t)
  }, [activeListening, listenUntil])
  if (!mic) return null  // engine started without a microphone
  // One clear word for what the microphone is doing right now.
  const hearing = micOn && state === 'listening' && Date.now() < listenUntil
  const label = !micOn ? 'Muted' : hearing ? 'Listening…' : state === 'thinking' ? 'Thinking…' : state === 'speaking' ? 'Speaking' : 'Mic on'
  const tip = !micOn ? 'Microphone muted: it hears nothing. Click to turn on.'
    : hearing ? 'Listening to you now. Speak your command.'
    : `Microphone on: say "${name}" to talk. Click to mute.`
  const flip = async () => {
    const on = !micOn
    set({ micOn: on })
    try {
      const r = await post('/api/mic', { on })
      set({ micOn: r.on })
      toast(r.on ? 'Microphone on: listening for its name' : 'Microphone off: it hears nothing now', r.on)
    } catch (e: any) { set({ micOn: !on }); toast(String(e.message || e), false) }
  }
  return (
    <motion.button whileTap={{ scale: 0.92 }} onClick={flip} title={tip} aria-label={tip}
      className={`topbar-mic-btn shrink-0 whitespace-nowrap flex items-center gap-1.5 text-[13px] font-medium px-2.5 py-1.5 rounded-full border transition ${
        !micOn ? 'is-muted border-rose-400/60 bg-rose-500/15 text-rose-200'
          : hearing ? 'is-hearing border-emerald-400/70 bg-emerald-400/15 text-emerald-100 shadow-[0_0_14px_-2px_#34d399]'
          : 'is-on border-[#2f8cff]/50 bg-[#2f8cff]/10 text-sky-200'}`}>
      {micOn ? <Mic size={15} className={hearing ? 'animate-pulse' : ''} /> : <MicOff size={15} />}
      <span className="hidden sm:inline min-w-[64px] text-left">{label}</span>
    </motion.button>
  )
}

// ── Member's OWN device screen share (browser getDisplayMedia, isolated from Admin PC) ──
let _memberScreenStream: MediaStream | null = null
const _memberScreenListeners = new Set<(on: boolean) => void>()
function setMemberScreenStream(s: MediaStream | null) {
  if (_memberScreenStream && _memberScreenStream !== s) {
    _memberScreenStream.getTracks().forEach((t) => { try { t.stop() } catch {} })
  }
  _memberScreenStream = s
  const active = !!s && s.getVideoTracks().some((t) => t.readyState === 'live')
  _memberScreenListeners.forEach((fn) => fn(active))
}
async function captureMemberScreenFrame(): Promise<string | null> {
  if (!_memberScreenStream) return null
  const track = _memberScreenStream.getVideoTracks().find((t) => t.readyState === 'live')
  if (!track) { setMemberScreenStream(null); return null }
  try {
    const vid = document.createElement('video')
    vid.muted = true
    vid.playsInline = true
    vid.srcObject = _memberScreenStream
    await vid.play()
    const vw = vid.videoWidth || 1280
    const vh = vid.videoHeight || 720
    const scale = Math.min(1, 1280 / vw)
    const c = document.createElement('canvas')
    c.width = Math.round(vw * scale)
    c.height = Math.round(vh * scale)
    const ctx = c.getContext('2d')
    if (!ctx) return null
    ctx.drawImage(vid, 0, 0, c.width, c.height)
    vid.pause()
    vid.srcObject = null
    return c.toDataURL('image/jpeg', 0.84)
  } catch {
    return null
  }
}

const canShareScreen = !!navigator.mediaDevices?.getDisplayMedia
const canHearHere = !!((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition)
function MemberScreenSwitch() {
  const [on, setOn] = useState(!!_memberScreenStream)
  useEffect(() => {
    _memberScreenListeners.add(setOn)
    return () => { _memberScreenListeners.delete(setOn) }
  }, [])
  const flip = async () => {
    if (on) {
      setMemberScreenStream(null)
      toast('Your screen share is off', false)
      return
    }
    if (!navigator.mediaDevices?.getDisplayMedia) {
      toast('Screen sharing is not supported in this browser.', false)
      return
    }
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false })
      const track = stream.getVideoTracks()[0]
      if (track) track.addEventListener('ended', () => setMemberScreenStream(null))
      setMemberScreenStream(stream)
      toast('Sharing your own screen: ask anything and FULATO sees a frame from your screen.', true)
    } catch (e: any) {
      if (e?.name !== 'NotAllowedError') toast(String(e?.message || 'Could not start screen share'), false)
    }
  }
  const tip = on ? 'Sharing your own screen (private to your session). Click to stop.' : 'Share your own screen with FULATO (never accesses the host PC).'
  return (
    <motion.button whileTap={{ scale: 0.92 }} onClick={flip} title={tip} aria-label={tip} aria-pressed={on}
      className={`topbar-screen-btn hidden min-[420px]:flex items-center gap-1.5 text-[13px] font-medium px-2.5 py-1.5 rounded-full border transition ${
        on ? 'is-on border-violet-400/60 bg-violet-400/10 text-violet-200' : 'border-[var(--color-line)] text-slate-400'}`}>
      {on ? <Eye size={15} /> : <EyeOff size={15} />}<span className="hidden xl:inline">{on ? 'Screen on' : 'Screen off'}</span>
    </motion.button>
  )
}

function MemberMicSwitch() {
  const [on, setOn] = useState(false)
  const recRef = useRef<any>(null)
  useEffect(() => () => { try { recRef.current?.stop() } catch {} }, [])
  const flip = () => {
    if (on) {
      try { recRef.current?.stop() } catch {}
      recRef.current = null
      setOn(false)
      toast('Your browser microphone is off', false)
      return
    }
    const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) {
      toast('Voice input is not supported in this browser.', false)
      return
    }
    try {
      const sr = new SR()
      sr.continuous = true
      sr.interimResults = false
      sr.lang = navigator.language || 'en-US'
      sr.onresult = (ev: any) => {
        const res = ev.results?.[ev.results.length - 1]
        const said = String(res?.[0]?.transcript || '').trim()
        if (said) window.dispatchEvent(new CustomEvent('fulato:member-voice', { detail: said }))
      }
      sr.onerror = () => { setOn(false); recRef.current = null }
      sr.onend = () => { setOn(false); recRef.current = null }
      sr.start()
      recRef.current = sr
      setOn(true)
      toast('Listening on your device microphone… speak now', true)
    } catch {
      toast('Allow microphone permission in your browser to use voice.', false)
    }
  }
  const tip = on ? 'Your device microphone is listening. Click to turn off.' : 'Turn on your own device microphone for voice input.'
  return (
    <motion.button whileTap={{ scale: 0.92 }} onClick={flip} title={tip} aria-label={tip} aria-pressed={on}
      className={`topbar-mic-btn shrink-0 whitespace-nowrap flex items-center gap-1.5 text-[13px] font-medium px-2.5 py-1.5 rounded-full border transition ${
        on ? 'is-hearing border-emerald-400/70 bg-emerald-400/15 text-emerald-100' : 'is-on border-[#2f8cff]/50 bg-[#2f8cff]/10 text-sky-200'}`}>
      {on ? <Mic size={15} className="animate-pulse" /> : <MicOff size={15} />}
      <span className="hidden sm:inline">{on ? 'Mic on' : 'Mic off'}</span>
    </motion.button>
  )
}

/** The signed-in member's own Auto / Online / Offline choice ('' for an admin, whose choice is the PC's). */
const memberModeKey = (uid?: string) => `fulato.member_mode.${uid || 'member'}`
function memberMode(): string {
  const u = useStore.getState().user
  if (!u || u.role === 'admin') return ''
  try { return localStorage.getItem(memberModeKey(u.id)) || 'auto' } catch { return 'auto' }
}
function MemberModeSwitch() {
  const uid = useStore((s) => s.user?.id || 'member')
  const key = memberModeKey(uid)
  const [mMode, setMMode] = useState<string>(() => {
    try { return localStorage.getItem(key) || 'auto' } catch { return 'auto' }
  })
  const pick = (m: string) => {
    setMMode(m)
    try { localStorage.setItem(key, m) } catch {}
    toast(`Your chat mode: ${m[0].toUpperCase() + m.slice(1)}`, true)
  }
  return (
    <div className="topbar-mode-seg hidden lg:flex items-center gap-1 p-1 rounded-full border border-[var(--color-line)] bg-black/20 text-[13px]" title="Your personal chat mode">
      {[['auto', 'Auto'], ['online', 'Online'], ['offline', 'Offline']].map(([m, l]) => (
        <button key={m} onClick={() => pick(m)}
          className={`topbar-mode-btn px-3.5 py-1 rounded-full flex items-center gap-1.5 transition ${mMode === m ? 'is-active bg-[#2f8cff]/15 text-white ring-1 ring-[#2f8cff]/50' : 'text-slate-400 hover:text-white'}`}>
          {m !== 'auto' && <span className={`w-1.5 h-1.5 rounded-full ${m === 'online' ? 'bg-emerald-400' : 'bg-slate-400'}`} />}{l}
        </button>
      ))}
    </div>
  )
}

// ── reminder / alarm popup ───────────────────────────────────────────────────
function AlertModal() {
  const { alert, set } = useStore(useShallow((s) => ({ alert: s.alert, set: s.set })))
  if (!alert) return null
  const close = () => { set({ alert: nextAlerts.shift() || null }); post('/api/stop', {}).catch(() => {}) }
  const snooze = async () => {
    close()
    try {
      await post('/api/schedule', { kind: alert.kind === 'alarm' ? 'alarm' : 'remind', when: 'in 10 minutes', text: alert.text || 'Alarm' })
      toast('Snoozed for 10 minutes')
    } catch (e: any) { toast(String(e.message || e), false) }
  }
  const title = alert.kind === 'alarm' ? 'Alarm' : alert.failed ? 'Task did not work' : alert.kind === 'task' ? 'Scheduled task' : 'Reminder'
  return (
    <div className="fixed inset-0 z-[60] grid place-items-center bg-black/60 backdrop-blur-sm p-4">
      <motion.div initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
        className="glass w-full max-w-sm p-6 text-center border border-amber-400/40">
        <AlarmClock size={38} className="mx-auto text-amber-300 animate-pulse" />
        <div className="text-amber-200 text-sm mt-3 tracking-wider uppercase">{title}</div>
        <div dir="auto" className="bn text-white text-xl font-semibold mt-1 break-words">{alert.text || 'Time is up'}</div>
        {alert.failed && <div dir="auto" className="text-rose-300 text-[13px] mt-2 break-words">{alert.failed}</div>}
        <div className="text-slate-500 text-xs mt-1">{new Date(alert.t).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</div>
        <div className="flex gap-2 mt-5">
          {alert.kind !== 'task' && <button className="hud-btn flex-1 justify-center" onClick={snooze}>Snooze 10 min</button>}
          <button className="hud-btn on flex-1 justify-center" onClick={close}>{alert.kind === 'alarm' ? 'Stop' : 'OK'}</button>
        </div>
      </motion.div>
    </div>
  )
}

/** Message text with web addresses turned into short, clickable links (the source's site name). */
function Linked({ text }: { text: string }) {
  const bits = text.split(/(```[\w+#-]*\n[\s\S]*?(?:```|$))/g)
  if (bits.length > 1) return <>{bits.map((b, i) => {
    if (i % 2 === 0) return b.trim() ? <LinkedText key={i} text={b.trim()} /> : null
    const code = b.replace(/^```[^\n]*\n/, '').replace(/\n?```$/, '')
    return (
      <span key={i} dir="ltr" className="chat-code">
        <span className="chat-code-top"><span>{b.match(/^```([\w+#-]*)/)?.[1] || 'code'}</span>
          <button type="button" onClick={() => { navigator.clipboard?.writeText(code); toast('Copied') }}><Copy size={13} />Copy code</button></span>
        <code>{code}</code>
      </span>)
  })}</>
  return <LinkedText text={text} />
}
function LinkedText({ text }: { text: string }) {
  const parts = text.split(/(https?:\/\/[^\s<>()"']+)/g)
  return <>{parts.map((p, i) => {
    if (i % 2 === 0) return p
    const url = p.replace(/[.,;:!?]+$/, ''), tail = p.slice(url.length)
    let host = url
    try { host = new URL(url).hostname.replace(/^www\./, '') } catch {}
    return <span key={i}><a href={url} target="_blank" rel="noopener noreferrer" title={url}
      className="underline decoration-sky-300/60 underline-offset-2 text-sky-200 hover:text-white break-all">{host} ↗</a>{tail}</span>
  })}</>
}

// ── a video edit in progress or just finished (in the chat) ──────────────────
function VideoNotice() {
  const { video, studio, set } = useStore(useShallow((s) => ({ video: s.video, studio: s.studio, set: s.set })))
  const canVideo = useStore((s) => videoOn(s.site, s.user))
  if (!canVideo || !video || studio || video.status === 'cancelled' || (video.finished && Date.now() / 1000 - video.finished > 600)) return null
  const running = video.status === 'running' || video.status === 'queued'
  return (
    <button onClick={() => set({ studio: true })}
      className="w-full flex items-center gap-3 rounded-xl border border-cyan-400/30 bg-cyan-400/5 px-3.5 py-2.5 text-left hover:bg-cyan-400/10">
      {running ? <Loader2 size={18} className="animate-spin text-cyan-300 shrink-0" /> : <Clapperboard size={18} className="text-cyan-300 shrink-0" />}
      <div className="min-w-0 flex-1">
        <div className="text-sm text-white truncate">{running ? `Editing ${video.name} (${video.style})…` : video.status === 'done' ? `${video.name}: ${video.style} edit is ready` : `Video edit failed: ${video.error || ''}`}</div>
        <div className="text-[11px] text-slate-400 truncate">{running ? video.step : 'Open Video Studio to watch and change it'}</div>
      </div>
    </button>
  )
}

// ── title bar ────────────────────────────────────────────────────────────────
function TitleBar({ onSettings, onMenu, proMode, onTogglePro }: { onSettings: () => void; onMenu: () => void; proMode: boolean; onTogglePro: () => void }) {
  const { connected, online, mode, pcAccess, pcLocked, hasMsgs, set } = useStore(useShallow((s) => ({
    connected: s.connected, online: s.online, mode: s.mode, pcAccess: s.pcAccess,
    pcLocked: s.pcLocked, hasMsgs: s.msgs.length > 0, set: s.set,
  })))
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const brand = useStore((s) => s.site.brand)
  const newChat = async () => {
    try { await post('/api/clear', {}) } catch {}
    set({ msgs: [] })
  }
  const togglePc = async () => {
    if (pcLocked) return toast('PC access is on permanently. It stays on until the app is uninstalled.')
    if (useStore.getState().user?.role !== 'admin') return toast('Only an admin can give PC access.', false)
    if (!confirm('Give full PC access? The assistant will be able to open apps, type, press keys and control this PC by voice. This stays on permanently until the app is uninstalled.')) return
    try { await post('/api/settings', { pc_access: true }); set({ pcAccess: true, pcLocked: true }); toast('PC access granted', true) }
    catch (e: any) { toast(String(e.message || e), false) }
  }
  const setMode = async (m: string) => {
    set({ mode: m })
    try { await post('/api/settings', { mode: m }); const s = await api('/api/status'); set({ online: s.online }) } catch {}
  }
  return (
    <header className="win-pad flex items-center gap-2 sm:gap-3 px-3 sm:px-5 h-14 shrink-0 border-b border-[var(--border-1)] bg-[var(--surface-solid)]">
      <button className="lg:hidden -ml-1 w-9 h-9 grid place-items-center rounded-lg hover:bg-[var(--surface-2)] text-[var(--text-2)] hover:text-[var(--text-1)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]" onClick={onMenu} title="Menu" aria-label="Open menu"><Menu size={18} strokeWidth={1.5} /></button>
      <div className="flex items-center gap-2 lg:hidden min-w-0">
        <Logo size={24} />
        <span className="font-semibold tracking-[0.08em] text-[15px] text-[var(--text-1)] truncate">{brand}</span>
      </div>
      <motion.button
        type="button"
        role="switch"
        aria-checked={proMode}
        whileTap={{ scale: 0.96 }}
        onClick={onTogglePro}
        title={proMode ? 'Pro Mode ON: Dashboard + split conversation. Click to switch to full-screen Chat.' : 'Pro Mode OFF: Full-screen Chat + right tools rail. Click to turn on Pro Dashboard.'}
        className={`topbar-pro-btn hidden md:inline-flex items-center gap-2 h-8 pl-2.5 pr-2 rounded-full text-[12.5px] font-medium transition-colors shrink-0 ${proMode ? 'is-on' : ''}`}
      >
        <LayoutDashboard size={14} strokeWidth={1.75} />
        <span>Pro Mode</span>
        <span className={`pro-switch-track ${proMode ? 'is-on' : ''}`} aria-hidden="true">
          <span className="pro-switch-thumb" />
        </span>
      </motion.button>
      <div className="flex-1" />
      {hasMsgs && (
        <button className="md:hidden w-9 h-9 grid place-items-center rounded-lg hover:bg-[var(--surface-2)] text-[var(--text-2)] hover:text-[var(--text-1)] transition-colors" onClick={newChat} title="New chat" aria-label="New chat">
          <SquarePen size={18} strokeWidth={1.5} />
        </button>
      )}
      <span title={connected ? 'Connected to this PC' : 'Connecting…'}
        className="hidden xl:flex items-center gap-2 h-8 px-3 rounded-lg text-[12.5px] font-medium border border-[var(--border-1)] bg-[var(--surface-2)] text-[var(--text-2)]">
        <span className={`w-1.5 h-1.5 rounded-full ${connected ? 'bg-[var(--ok)]' : 'bg-[var(--warn)]'}`} />{connected ? 'Connected' : 'Connecting…'}</span>
      <span title={connected ? 'Connected' : 'Connecting…'} className={`hidden lg:inline-block xl:hidden w-1.5 h-1.5 rounded-full shrink-0 ${connected ? 'bg-[var(--ok)]' : 'bg-[var(--warn)]'}`} />
      {isAdmin && <><div className="topbar-mode-seg hidden lg:flex items-center gap-1 p-1 rounded-full border border-[var(--color-line)] bg-black/20 text-[13px]">
        {[['auto', 'Auto'], ['online', 'Online'], ['offline', 'Offline']].map(([m, l]) => (
          <button key={m} onClick={() => setMode(m)}
            className={`topbar-mode-btn px-3.5 py-1 rounded-full flex items-center gap-1.5 transition ${mode === m ? 'is-active bg-[#2f8cff]/15 text-white ring-1 ring-[#2f8cff]/50' : 'text-slate-400 hover:text-white'}`}>
            {m !== 'auto' && <span className={`w-1.5 h-1.5 rounded-full ${m === 'online' ? 'bg-emerald-400' : 'bg-slate-400'}`} />}{l}
          </button>
        ))}
      </div>
      <motion.button whileTap={{ scale: 0.92 }} onClick={togglePc} title="PC Mode: let the assistant control this PC"
        className={`topbar-pc-btn shrink-0 whitespace-nowrap hidden md:flex items-center gap-1.5 text-[13px] font-medium px-2.5 sm:px-3 py-1.5 rounded-full border transition ${
          pcAccess ? 'is-on border-emerald-400/50 bg-emerald-400/10 text-emerald-200' : 'border-[var(--color-line)] text-slate-400'}`}>
        <MonitorCog size={15} /><span className="hidden min-[400px]:inline">{pcAccess ? 'PC Mode' : 'Grant PC access'}</span>
        {pcLocked ? <Lock size={11} className="topbar-pc-lock text-emerald-300/80" /> : <span className={`w-1.5 h-1.5 rounded-full ${pcAccess ? 'bg-emerald-400' : 'bg-slate-500'}`} />}
      </motion.button>
      <ScreenSwitch />
      <MicSwitch />
      <EmergencyStop /></>}
      {!isAdmin && <><MemberModeSwitch />{canShareScreen && <MemberScreenSwitch />}{canHearHere && <MemberMicSwitch />}</>}
      {connected && <span title={online ? 'Internet features on' : 'No internet: answers come from the offline model'} className="hidden lg:inline">
        {online ? <Wifi size={18} className="text-[#4aa8ff]" /> : <WifiOff size={18} className="text-slate-500" />}
      </span>}
      <button className="topbar-icon-btn hidden lg:inline-flex w-9 h-9 items-center justify-center rounded-xl hover:bg-white/5 text-slate-300 hover:text-white transition" onClick={onSettings} title="Settings" aria-label="Settings"><Settings size={18} /></button>
    </header>
  )
}

// ── sidebar (laptops and larger) ─────────────────────────────────────────────
type NavProps = { onOpen: (t: string) => void; onApps: () => void; onAdmin: () => void }
type NavGroup = 'workspace' | 'configure' | 'help'
type NavEntry = { icon: any; label: string; fn: () => void; active?: boolean; group: NavGroup }

const NAV_GROUP_LABELS: { id: NavGroup; label: string }[] = [
  { id: 'workspace', label: 'Workspace' },
  { id: 'configure', label: 'Configure' },
  { id: 'help', label: 'Help' },
]

function useNav({ onOpen, onApps, onAdmin }: NavProps): NavEntry[] {
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const onlineAdmin = useStore((s) => !!s.user?.online_admin)
  const canVideo = useStore((s) => videoOn(s.site, s.user))
  return [
    { icon: MessageSquare, label: 'Chat', fn: () => {}, active: true, group: 'workspace' },
    { icon: Languages, label: 'Translate', fn: openTranslate, group: 'workspace' },
    ...(isAdmin ? [{ icon: LayoutGrid, label: 'Apps', fn: onApps, group: 'workspace' as const }] : []),
    { icon: Bot, label: 'Agents', fn: () => onOpen('agents'), group: 'workspace' },
    { icon: Rocket, label: 'Autopilot', fn: openAutopilot, group: 'workspace' },
    { icon: AlarmClock, label: 'Tasks', fn: () => onOpen('tasks'), group: 'workspace' },
    { icon: Sparkles, label: 'Skills', fn: () => onOpen('skills'), group: 'workspace' },
    ...(canVideo ? [{ icon: Clapperboard, label: 'Video Studio', fn: () => useStore.getState().set({ studio: true }), group: 'workspace' as const }] : []),
    { icon: KeyRound, label: 'API Keys', fn: () => onOpen('apis'), group: 'configure' },
    { icon: Cpu, label: 'Local Models', fn: () => onOpen('local'), group: 'configure' },
    { icon: Settings, label: 'Settings', fn: () => onOpen('general'), group: 'configure' },
    ...(isAdmin ? [{ icon: Shield, label: 'Admin', fn: onAdmin, group: 'configure' as const }] : []),
    ...(onlineAdmin && !isAdmin ? [{ icon: Shield, label: 'Online admin', fn: onAdmin, group: 'configure' as const }] : []),
    { icon: Info, label: 'About', fn: () => useStore.getState().set({ about: 'about' }), group: 'help' },
  ]
}

const SIDEBAR_KEY = 'fulato.sidebar.collapsed'

function Sidebar(p: NavProps) {
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const brand = useStore((s) => s.site.brand)
  const items = useNav(p)
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem(SIDEBAR_KEY)
      if (saved === '1') return true
      if (saved === '0') return false
    } catch {}
    return typeof window !== 'undefined' && window.innerWidth < 1280
  })

  useEffect(() => {
    const onResize = () => {
      try {
        if (!localStorage.getItem(SIDEBAR_KEY)) {
          setCollapsed(window.innerWidth < 1280)
        }
      } catch {}
    }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const toggle = () => {
    const next = !collapsed
    setCollapsed(next)
    try { localStorage.setItem(SIDEBAR_KEY, next ? '1' : '0') } catch {}
  }

  return (
    <aside className={`hidden lg:flex flex-col shrink-0 surface-glass rounded-2xl p-3 overflow-hidden ${collapsed ? 'w-[72px]' : 'w-[256px]'}`}>
      <div className={`flex items-center gap-3 pb-3 mb-2 border-b border-[var(--border-1)] ${collapsed ? 'justify-center' : 'justify-between'}`}>
        {!collapsed && (
          <div className="flex items-center gap-3 min-w-0">
            <Logo size={26} />
            <div className="min-w-0 leading-tight">
              <div className="font-semibold tracking-[0.08em] text-[15px] text-[var(--text-1)] truncate">{brand}</div>
              <div className="text-[12px] text-[var(--text-3)] truncate">Personal AI assistant</div>
            </div>
          </div>
        )}
        <button
          type="button"
          onClick={toggle}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!collapsed}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="w-8 h-8 shrink-0 grid place-items-center rounded-lg text-[var(--text-3)] hover:text-[var(--text-1)] hover:bg-[var(--surface-2)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]"
        >
          {collapsed ? <PanelLeftOpen size={16} strokeWidth={1.5} /> : <PanelLeftClose size={16} strokeWidth={1.5} />}
        </button>
      </div>

      <nav className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden scroll-thin flex flex-col py-1" aria-label="Main navigation">
        {NAV_GROUP_LABELS.map((grp, gi) => {
          const groupItems = items.filter((i) => i.group === grp.id)
          if (!groupItems.length) return null
          return (
            <div key={grp.id} className={gi > 0 ? 'mt-5' : ''}>
              {!collapsed ? (
                <div className="nav-section-label px-3 mb-2">{grp.label}</div>
              ) : gi > 0 ? (
                <div className="my-2 border-t border-[var(--border-1)]" />
              ) : null}
              <div className="flex flex-col gap-1">
                {groupItems.map((it) => (
                  <button
                    key={it.label}
                    type="button"
                    onClick={it.fn}
                    title={it.label}
                    aria-label={it.label}
                    aria-current={it.active ? 'page' : undefined}
                    className={`nav-item w-full ${collapsed ? 'justify-center !px-0' : ''}`}
                  >
                    <it.icon size={16} strokeWidth={1.5} />
                    {!collapsed && <span className="flex-1 truncate">{it.label}</span>}
                  </button>
                ))}
              </div>
            </div>
          )
        })}
      </nav>

      <div className="pt-3 mt-2 border-t border-[var(--border-1)] flex flex-col gap-1 shrink-0">
        {isAdmin ? <OwnerCard compact={collapsed} /> : <AccountCard onOpen={p.onOpen} compact={collapsed} />}
        <button
          type="button"
          onClick={async () => { if (await askSignOut()) signOut() }}
          title="Sign out"
          aria-label="Sign out"
          className={`nav-item w-full ${collapsed ? 'justify-center !px-0' : ''}`}
        >
          <LogOut size={16} strokeWidth={1.5} />
          {!collapsed && <span className="truncate">Sign out</span>}
        </button>
      </div>
    </aside>
  )
}

/** Phones and small windows: essential destinations in a clean drawer (no duplicate tools). */
function MobileNav({ onClose, ...p }: NavProps & { onClose: () => void }) {
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const items = useNav(p)
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  return (
    <motion.div className="fixed inset-0 z-[60] bg-black/50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.16 }} onClick={onClose}>
      <motion.nav role="dialog" aria-label="Menu" onClick={(e) => e.stopPropagation()}
        className="absolute inset-y-0 left-0 w-[min(86vw,320px)] surface-solid !border-y-0 !border-l-0 border-r border-[var(--border-1)] flex flex-col pt-safe pb-safe"
        initial={{ x: -320 }} animate={{ x: 0 }} exit={{ x: -320 }} transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}>
        <div className="flex items-center gap-3 px-4 h-14 border-b border-[var(--border-1)] shrink-0">
          <Logo size={24} />
          <div className="min-w-0 flex-1 leading-tight">
            <div className="font-semibold tracking-[0.08em] text-[15px] text-[var(--text-1)] truncate">{useStore.getState().site.brand}</div>
            <div className="text-[12px] text-[var(--text-3)] truncate">Personal AI assistant</div>
          </div>
          <button className="w-9 h-9 grid place-items-center rounded-lg hover:bg-[var(--surface-2)] text-[var(--text-3)] hover:text-[var(--text-1)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]" onClick={onClose} aria-label="Close menu"><X size={18} strokeWidth={1.5} /></button>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain scroll-thin p-4 flex flex-col">
          {NAV_GROUP_LABELS.map((grp, gi) => {
            const groupItems = items.filter((i) => i.group === grp.id)
            if (!groupItems.length) return null
            return (
              <div key={grp.id} className={gi > 0 ? 'mt-5' : ''}>
                <div className="nav-section-label px-3 mb-2">{grp.label}</div>
                <div className="flex flex-col gap-1">
                  {groupItems.map((it) => (
                    <button
                      key={it.label}
                      type="button"
                      onClick={() => { onClose(); it.fn() }}
                      aria-current={it.active ? 'page' : undefined}
                      className="nav-item w-full"
                    >
                      <it.icon size={16} strokeWidth={1.5} />
                      <span className="flex-1 truncate">{it.label}</span>
                    </button>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
        <div className="p-3 border-t border-[var(--border-1)] grid gap-2 shrink-0">
          {isAdmin ? <OwnerCard wide /> : <AccountCard onOpen={(t) => { onClose(); p.onOpen(t) }} wide />}
          <button
            type="button"
            onClick={async () => { if (await askSignOut()) signOut() }}
            className="nav-item w-full"
          >
            <LogOut size={16} strokeWidth={1.5} /><span>Sign out</span>
          </button>
        </div>
      </motion.nav>
    </motion.div>
  )
}

/** A member's own account: their name, photo and role. Opens their profile settings. */
function AccountCard({ onOpen, wide = false, compact = false }: { onOpen: (t: string) => void; wide?: boolean; compact?: boolean }) {
  const user = useStore((s) => s.user)
  if (!user) return null
  const name = `${user.first} ${user.last}`.trim()
  const showDetails = wide || !compact
  return (
    <button onClick={() => onOpen('general')} title={`${name}: your profile`}
      className={`${showDetails ? 'p-2.5 bg-[var(--surface-2)] border border-[var(--border-1)]' : 'p-1.5 justify-center'} flex items-center gap-3 text-left w-full hover:border-[var(--accent)]/50 transition rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]`}>
      {user.photo_v
        ? <img src={myPhotoUrl(user.photo_v)} alt="" draggable={false} className="w-9 h-9 rounded-full object-cover ring-2 ring-[#2f8cff]/60 shrink-0" />
        : <span className="w-9 h-9 rounded-full grid place-items-center bg-gradient-to-br from-[#2f8cff] to-[#1d4ed8] text-white text-xs font-semibold shrink-0">
            {((user.first[0] || '') + (user.last[0] || '')).toUpperCase() || '?'}</span>}
      {showDetails && (
        <div className="min-w-0 flex-1">
          <div className="text-[13.5px] font-semibold text-[var(--text-1)] truncate">{name}</div>
          <div className="text-[11px] text-[var(--text-3)]">{user.online_admin ? 'Online admin' : 'Member'}</div>
        </div>
      )}
    </button>
  )
}

/** The owner's card. Locked: only an admin can change it (Admin > Content). Tap it for the owner's profile. */
function OwnerCard({ wide = false, compact = false }: { wide?: boolean; compact?: boolean }) {
  const { site, photo } = useBrand()
  const showDetails = wide || !compact
  return (
    <button onClick={() => useStore.getState().set({ about: 'profile' })} title={`${site.owner_name} (${site.owner_role}): view profile`}
      className={`${showDetails ? 'p-2.5 bg-[var(--surface-2)] border border-[var(--border-1)]' : 'p-1.5 justify-center'} flex items-center gap-3 text-left w-full hover:border-amber-400/40 transition rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]`}>
      <img src={photo} alt="" draggable={false} className="w-9 h-9 rounded-full object-cover ring-2 ring-[#2f8cff]/60 shrink-0" />
      {showDetails && (
        <>
          <div className="min-w-0 flex-1">
            <div className="text-[13.5px] font-semibold text-[var(--text-1)] truncate">{site.owner_name}</div>
            <div className="text-[11px] text-[var(--text-3)] flex items-center gap-1"><ShieldCheck size={11} className="text-emerald-400" />{site.owner_role}</div>
          </div>
          <Lock size={13} className="text-[var(--text-4)] shrink-0" />
        </>
      )}
    </button>
  )
}

/** About and the owner's profile popups (opened from the sidebar, the owner card, or Settings). */
function AboutLayer() {
  const { site, photo } = useBrand()
  const { about, set } = useStore(useShallow((s) => ({ about: s.about, set: s.set })))
  const close = () => set({ about: '' })
  return (
    <>
      <AboutModal on={about === 'about'} close={close} brand={site.brand} name={site.owner_name} photo={photo}
        onProfile={() => set({ about: 'profile' })} />
      <ProfileModal on={about === 'profile'} close={close} name={site.owner_name} photo={photo} />
    </>
  )
}

// ── home (tablets and larger) ────────────────────────────────────────────────
function Greeting({ small = false }: { small?: boolean }) {
  const [, tick] = useState(0)
  useEffect(() => { const t = setInterval(() => tick((x) => x + 1), 60_000); return () => clearInterval(t) }, [])
  const user = useStore((s) => s.user)
  const tagline = useStore((s) => s.site.tagline)
  return (
    <div className="flex items-center gap-3 min-w-0">
      <div className="relative shrink-0">
        <Avatar className={`${small ? 'w-10 h-10 text-sm' : 'w-12 h-12 lg:w-14 lg:h-14 text-base'} ring-2 ring-[#2f8cff]/50`} />
        <span className="absolute bottom-0 right-0 w-3 h-3 rounded-full bg-emerald-400 ring-2 ring-[#0b1220]" />
      </div>
      <div className="min-w-0">
        <div className={`${small ? 'text-base' : 'text-lg lg:text-xl'} font-semibold text-white truncate`}>{greeting()}, <span className="text-[#4aa8ff]">{user?.first || ''}</span></div>
        <div className="text-[13px] text-slate-400 truncate">{tagline}</div>
      </div>
    </div>
  )
}

function useClock(ms = 15_000) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => { const t = setInterval(() => setNow(new Date()), ms); return () => clearInterval(t) }, [ms])
  return now
}

const WX_ICON = (code: number | undefined, day: boolean) =>
  code == null ? Cloud : code === 0 ? (day ? Sun : Moon) : code <= 2 ? (day ? CloudSun : CloudMoon) : code === 3 ? Cloud
    : code <= 48 ? CloudFog : code <= 67 || (code >= 80 && code <= 82) ? CloudRain : code <= 86 ? CloudSnow : CloudLightning

function HeroChip({ icon: Icon, children, onClick, title }: { icon: any; children: any; onClick?: () => void; title?: string }) {
  const C: any = onClick ? 'button' : 'div'
  return (
    <C onClick={onClick} title={title}
      className={`hero-pill flex items-center gap-2 h-9 px-3 rounded-lg bg-[#0b0f17]/60 ring-1 ring-white/12 text-[13px] text-slate-100 whitespace-nowrap ${onClick ? 'hover:bg-[#0b0f17]/80 hover:ring-white/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5b9dff] transition-colors duration-150' : ''}`}>
      <Icon size={17} className="text-white/85 shrink-0" />{children}
    </C>
  )
}

/** Weather for the city the user picked (kept on this device). */
function WeatherChip() {
  const [city, setCity] = useState(() => localStorage.getItem('fulato.city') || '')
  const [wx, setWx] = useState<{ place: string; temp: number; sky: string; code: number; is_day: boolean } | null>(null)
  const online = useStore((s) => s.online)
  useEffect(() => {
    if (!city || !online) return setWx(null)
    const load = () => api('/api/weather?city=' + encodeURIComponent(city)).then(setWx).catch(() => setWx(null))
    load()
    const t = setInterval(load, 15 * 60_000)
    return () => clearInterval(t)
  }, [city, online])
  const pick = () => {
    const c = prompt('Your city for the weather (for example London or Dhaka):', city)
    if (c == null) return
    localStorage.setItem('fulato.city', c.trim()); setCity(c.trim())
  }
  if (!city) return <HeroChip icon={MapPin} onClick={pick} title="Show the weather for your city">Add your city</HeroChip>
  if (!wx) return <HeroChip icon={Cloud} onClick={pick} title="Change city">{online ? city : 'Weather offline'}</HeroChip>
  return (
    <HeroChip icon={WX_ICON(wx.code, wx.is_day)} onClick={pick} title="Change city">
      <span className="font-medium">{wx.place}</span><span className="text-white/90 font-semibold">{wx.temp}°C</span>
      <span className="hidden 2xl:inline text-white/75">{wx.sky}</span>
    </HeroChip>
  )
}

/** The greeting over a sky that follows the time of day. */
function Hero({ paused = false }: { paused?: boolean }) {
  const now = useClock()
  const user = useStore((s) => s.user)
  const site = useStore((s) => s.site)
  const forced = new URLSearchParams(location.search).get('sky') as any  // ?sky=morning to preview a scene
  const phase = ['morning', 'noon', 'afternoon', 'evening', 'night'].includes(forced) ? forced : phaseOf(now.getHours() + now.getMinutes() / 60)
  return (
    <div className="hero-banner relative overflow-hidden rounded-2xl ring-1 ring-white/10 shrink-0 grow min-h-[240px] lg:min-h-[280px] shadow-[0_20px_50px_-30px_rgba(0,0,0,.9)]">
      <AnimatePresence initial={false}>
        <motion.div key={phase} className="absolute inset-0" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.9 }}>
          <Scenery phase={phase} paused={paused} />
        </motion.div>
      </AnimatePresence>
      <div className="absolute inset-0 bg-[linear-gradient(95deg,rgba(6,10,20,.46)_0%,rgba(6,10,20,.20)_52%,rgba(6,10,20,.04)_100%)]" />
      <div className="relative h-full flex flex-col justify-between gap-6 p-6 lg:p-8">
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
          <div className="mb-3"><StatusPill /></div>
          <h1 className="hero-title text-[36px] lg:text-[48px] 2xl:text-[58px] font-semibold tracking-[-0.025em] leading-[1.06]">
            {greeting(now, forced || undefined)}, {user?.first || 'there'}
          </h1>
          <p dir="auto" className="hero-sub bn mt-2.5 text-[16px] lg:text-[18px]">
            {site.headline && !/^how can i help you today\??$/i.test(site.headline.trim()) ? site.headline : phaseSubtitle(phase)}
          </p>
        </motion.div>
        <div className="flex flex-wrap gap-2">
          <WeatherChip />
          <HeroChip icon={CalendarDays}>{now.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</HeroChip>
          <HeroChip icon={Clock}>{now.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</HeroChip>
        </div>
      </div>
    </div>
  )
}

/** The next few reminders, alarms and jobs, with a link to all of them. */
function TodayTasks({ onOpen }: { onOpen: (t: string) => void }) {
  const [items, setItems] = useState<{ id: string; text: string; at: number; kind: string }[] | null>(null)
  const connected = useStore((s) => s.connected)
  useEffect(() => {
    if (!connected) return
    const load = () => api('/api/schedule').then((r) => setItems((r.items || []).filter((i: any) => i.status === 'waiting').slice(0, 4))).catch(() => {})
    load()
    const t = setInterval(load, 30_000)
    return () => clearInterval(t)
  }, [connected])
  const label = (at: number) => {
    const d = new Date(at * 1000), now = new Date()
    const days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date(now).setHours(0, 0, 0, 0)) / 864e5)
    const time = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
    return days === 0 ? time : days === 1 ? `Tomorrow, ${time}` : d.toLocaleDateString([], { month: 'short', day: 'numeric' })
  }
  return (
    <div className="card !rounded-2xl p-3.5 min-w-0 flex flex-col">
      <div className="flex items-center gap-2">
        <h3 className="text-[14px] font-semibold text-[var(--text-1)] flex-1">Upcoming</h3>
        <button onClick={() => onOpen('tasks')} className="py-0.5 text-[12.5px] font-medium text-[#2563eb] dark:text-[#6cb6ff] hover:underline inline-flex items-center gap-0.5 transition">View all<ChevronRight size={13} /></button>
      </div>
      <div className="mt-2.5 flex-1 flex flex-col gap-1">
        {items === null ? <div className="h-12 rounded-lg bg-[var(--surface-2)] animate-pulse" />
          : !items.length ? <p className="text-[12.5px] text-[var(--text-3)] leading-relaxed">Nothing scheduled. Try “Remind me at 6 PM to call Sam.”</p>
          : items.map((i) => (
            <div key={i.id} className="flex items-center gap-2.5 h-8 px-2 -mx-2 rounded-lg hover:bg-[var(--surface-2)]">
              <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${i.kind === 'alarm' ? 'bg-amber-400' : i.kind === 'task' ? 'bg-violet-400' : 'bg-[#3b82f6]'}`} />
              <span dir="auto" className="bn text-[13px] text-[var(--text-1)] truncate flex-1 leading-normal">{i.text || 'Alarm'}</span>
              <span className="text-[11.5px] text-[var(--text-3)] shrink-0 tabular-nums">{label(i.at)}</span>
            </div>
          ))}
      </div>
    </div>
  )
}

function Home({ onApps, onOpen, paused = false }: { onApps: () => void; onOpen: (t: string) => void; paused?: boolean }) {
  return (
    <section className="glass min-h-0 flex flex-col overflow-hidden">
      <div className="flex-1 min-h-0 overflow-y-auto scroll-thin p-3.5 lg:p-5 flex flex-col gap-3.5 lg:gap-4">
        <Hero paused={paused} />
        <Announcement />
        <TaskCards onApps={onApps} className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 shrink-0" />
        <div className="grid xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] gap-3 shrink-0">
          <SystemStatus />
          <TodayTasks onOpen={onOpen} />
        </div>
      </div>
      <div className="home-footer shrink-0 border-t border-[var(--border-1)] px-3.5 py-2.5 lg:px-5 lg:py-3 flex flex-col items-center gap-2">
        <div className="w-full max-w-[760px]"><ActionStrip /></div>
        <div className="composer-shell w-full max-w-[760px]"><Composer big /></div>
      </div>
    </section>
  )
}

/** Small, honest status: idle, listening, processing, speaking, muted, offline or error. Moves only while active. */
function StatusPill() {
  const { state, connected, mic, listenUntil } = useStore(useShallow((s) => ({
    state: s.state, connected: s.connected, mic: s.mic, listenUntil: s.listenUntil,
  })))
  const [born] = useState(Date.now())  // the first seconds after opening are "connecting", not "offline"
  const [, tick] = useState(0)
  const needsTick = (!connected && Date.now() - born < 10000) || (state === 'listening' && listenUntil > Date.now())
  useEffect(() => {
    if (!needsTick) return
    const t = setInterval(() => tick((n) => n + 1), 1000)
    return () => clearInterval(t)
  }, [needsTick, listenUntil])
  const s = !connected ? (Date.now() - born < 10000 ? 'connecting' : 'offline') : state === 'error' ? 'error' : state === 'listening' && listenUntil > Date.now() ? 'listening'
    : state === 'thinking' ? 'processing' : state === 'speaking' ? 'speaking' : state === 'starting' ? 'starting' : mic === false ? 'muted' : 'idle'
  const look: Record<string, [string, string]> = {
    idle: ['Ready', 'bg-emerald-400'], listening: ['Listening', 'bg-emerald-400'], processing: ['Processing', 'bg-[#5b9dff]'],
    speaking: ['Speaking', 'bg-sky-300'], starting: ['Starting', 'bg-amber-300'], muted: ['Mic off', 'bg-slate-400'],
    offline: ['Offline', 'bg-slate-500'], connecting: ['Connecting', 'bg-amber-300'], error: ['Error', 'bg-rose-400'],
  }
  const [label, dot] = look[s]
  const live = s === 'listening' || s === 'processing' || s === 'speaking'
  return (
    <span role="status" aria-live="polite" className="hero-pill inline-flex items-center gap-2 h-7 px-2.5 rounded-full bg-[#0b0f17]/70 ring-1 ring-white/12 text-[12px] font-medium text-slate-200 whitespace-nowrap">
      <span className="relative flex w-2 h-2">
        {live && <span className={`absolute inset-0 rounded-full ${dot} opacity-60 motion-safe:animate-ping`} />}
        <span className={`relative w-2 h-2 rounded-full ${dot}`} />
      </span>
      {label}
    </span>
  )
}

/** Live "is it on?" indicator: rings that move with the assistant's state. */
export function Presence({ size = 88, bare = false }: { size?: number; bare?: boolean }) {
  const { state, connected, online } = useStore(useShallow((s) => ({ state: s.state, connected: s.connected, online: s.online })))
  const s = connected ? state : 'offline'
  const off = s === 'offline' || s === 'error'
  const speed = s === 'thinking' ? 2.2 : s === 'listening' || s === 'speaking' ? 5 : 14
  const tone = off ? '#64748b' : s === 'listening' ? '#34d399' : s === 'speaking' ? '#38bdf8' : '#2f8cff'
  return (
    <div className={`flex flex-col items-center ${bare ? 'gap-1' : 'gap-2'}`}>
      <div className="relative" style={{ width: size, height: size }}>
        {(s === 'listening' || s === 'speaking') && [0, 0.7].map((d) => (
          <motion.span key={d} className="absolute inset-0 rounded-full border" style={{ borderColor: tone }}
            animate={{ scale: [1, 1.45], opacity: [0.55, 0] }} transition={{ duration: 1.4, repeat: Infinity, delay: d, ease: 'easeOut' }} />
        ))}
        <motion.svg viewBox="0 0 100 100" className="absolute inset-0" animate={{ rotate: 360 }} transition={{ duration: speed, repeat: Infinity, ease: 'linear' }}>
          <circle cx="50" cy="50" r="46" fill="none" stroke={tone} strokeOpacity=".25" strokeWidth="1.2" strokeDasharray="2 5" />
          <circle cx="50" cy="50" r="46" fill="none" stroke={tone} strokeWidth="2.4" strokeLinecap="round" strokeDasharray="60 229" />
        </motion.svg>
        <motion.svg viewBox="0 0 100 100" className="absolute inset-0" animate={{ rotate: -360 }} transition={{ duration: speed * 1.6, repeat: Infinity, ease: 'linear' }}>
          <circle cx="50" cy="50" r="37" fill="none" stroke={tone} strokeOpacity=".7" strokeWidth="1.6" strokeLinecap="round" strokeDasharray="34 199" />
        </motion.svg>
        <motion.div className="absolute inset-[24%] rounded-full grid place-items-center bg-[#0b1426] ring-1 ring-white/10"
          animate={{ boxShadow: off ? '0 0 0 0 rgba(0,0,0,0)' : [`0 0 14px 0 ${tone}55`, `0 0 30px 4px ${tone}88`, `0 0 14px 0 ${tone}55`] }}
          transition={{ duration: s === 'speaking' ? 0.8 : 2.6, repeat: Infinity }}>
          <Logo size={Math.round(size * 0.34)} className={off ? 'grayscale opacity-60' : ''} />
        </motion.div>
      </div>
      {bare ? <span className="text-[11px] leading-none" style={{ color: off ? '#94a3b8' : tone }}>{STATE_LABEL[s] || s}</span> : <div className="flex items-center gap-2 text-[12px] px-3 py-1 rounded-full border border-[var(--color-line)] bg-black/20">
        <span className={`w-1.5 h-1.5 rounded-full ${off ? 'bg-slate-500' : 'bg-emerald-400 animate-pulse'}`} />
        <span className="text-slate-200">{off ? 'Offline' : online ? 'Online' : 'Offline mode'}</span>
        <span className="text-slate-500">·</span>
        <span style={{ color: off ? '#94a3b8' : tone }}>{STATE_LABEL[s] || s}</span>
      </div>}
    </div>
  )
}

const DEFAULT_TASKS = [
  { label: 'Write & Create', short: 'Write', prompt: 'Write a ' },
  { label: 'PDF & Documents', short: 'PDF & Docs', prompt: 'Fix this PDF: ' },
  { label: 'Edit Video', short: 'Edit Video', prompt: 'Edit my video: ' },
  { label: 'Code & Develop', short: 'Code', prompt: 'Help me build ' },
  { label: 'Research & Search', short: 'Research', prompt: 'Search the web for ' },
]

function describe(t: string, apps: boolean) {
  return apps ? 'Open and control your PC apps'
    : /pdf|doc/i.test(t) ? 'Read, summarize & edit'
    : /code|develop|build/i.test(t) ? 'Build, debug & explain'
    : /research|search/i.test(t) ? 'Live web answers'
    : /video/i.test(t) ? 'Cut, caption & polish'
    : /write|creat|draft/i.test(t) ? 'Draft, rewrite & polish'
    : 'Ask in your own words'
}

/** Which work environment a Home card opens (the cards' text comes from the admin, so match by meaning). */
function envFor(t: { label: string; prompt: string; apps: boolean; image: boolean }, admin: boolean): WsId | null {
  const s = `${t.label} ${t.prompt}`
  if (t.image || /image|picture|photo|visual/i.test(t.label)) return 'visual'
  if (t.apps) return admin ? 'apps' : null
  if (/video/i.test(s)) return null  // Video Studio keeps its own screen
  if (/pdf|doc|file/i.test(s)) return 'docs'
  if (/code|develop|program|build/i.test(s)) return admin ? 'code' : null
  if (/research|search|news/i.test(s)) return 'research'
  if (/writ|creat|draft|email/i.test(s)) return 'write'
  return null
}

function taskLook(text: string, apps: boolean, image: boolean): [any, string] {
  if (image || /image|picture|photo|visual/i.test(text)) return [ImageIcon, '#f472b6']
  if (apps) return [Plug, '#34d399']
  if (/video/i.test(text)) return [Film, '#a78bfa']
  if (/pdf|doc|file/i.test(text)) return [FileText, '#f87171']
  if (/code|develop|program|build/i.test(text)) return [Code2, '#f59e0b']
  if (/research|search|news/i.test(text)) return [Search, '#38bdf8']
  if (/writ|creat|draft|email/i.test(text)) return [PenLine, '#3b82f6']
  return [Sparkles, '#eab308']
}

type QuickTool = {
  label: string
  short: string
  desc: string
  icon: any
  color: string
  run: () => void
}

function useQuickTools(): QuickTool[] {
  const list = useStore((s) => s.site.tasks)
  const canVideo = useStore((s) => videoOn(s.site, s.user))
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  return useMemo(() => {
    const draft = (t: string) => useStore.getState().set({ draft: { text: t, n: Date.now() } })
    const base = (list.length ? list : DEFAULT_TASKS).filter(
      (t) =>
        (canVideo || !/video/i.test(t.label + t.prompt)) &&
        !!t.prompt.trim() &&
        !/open my apps|apps & connect/i.test(t.label),
    )
    const raw = [
      ...base.map((t) => {
        const [icon, color] = taskLook(`${t.label} ${t.prompt}`, false, false)
        return { ...t, icon, color, apps: false, image: false, translate: false, autopilot: false, desc: describe(t.label + ' ' + t.prompt, false) }
      }),
      ...(base.some((t) => /image|picture|photo/i.test(t.label))
        ? []
        : [{ label: 'Analyze an image', short: 'Image', prompt: '', icon: ImageIcon, color: '#ec4899', apps: false, image: true, translate: false, autopilot: false, desc: 'Ask about any photo' }]),
      { label: 'Translate', short: 'Translate', prompt: '', icon: Languages, color: '#2f8cff', apps: false, image: false, translate: true, autopilot: false, desc: '100+ languages live' },
      { label: 'Autopilot', short: 'Autopilot', prompt: '', icon: Rocket, color: '#6366f1', apps: false, image: false, translate: false, autopilot: true, desc: 'Multi-step auto tasks' },
    ]
    return raw.map((t) => ({
      label: t.label,
      short: t.short,
      desc: t.desc,
      icon: t.icon,
      color: t.color,
      run: () => {
        if (t.autopilot) return openAutopilot()
        if (t.translate) return openTranslate()
        if (/video/i.test(t.label + t.prompt) && isStandaloneConn(useStore.getState().conn)) {
          return useStore.getState().set({ studio: true })
        }
        const w = envFor(t, isAdmin)
        return w ? openWorkspace(w) : draft(t.prompt)
      },
    }))
  }, [list, canVideo, isAdmin])
}

function TaskCards({ className = '' }: { onApps?: () => void; className?: string }) {
  const tools = useQuickTools()
  return (
    <div className={className}>
      {tools.map((t) => (
        <button
          key={t.label}
          className="task-card group flex items-center gap-2.5 p-3.5 rounded-xl text-left min-w-0"
          onClick={t.run}
        >
          <span
            className="w-8 h-8 rounded-lg grid place-items-center shrink-0 transition-transform duration-150 group-hover:scale-105"
            style={{ background: `${t.color}18`, color: t.color }}
          >
            <t.icon size={16} strokeWidth={1.75} />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-[13.5px] font-semibold text-[var(--text-1)] leading-tight truncate">{t.label}</span>
            <span className="block text-[11.5px] text-[var(--text-3)] truncate mt-0.5">{t.desc}</span>
          </span>
        </button>
      ))}
    </div>
  )
}

function RightToolsRail() {
  const tools = useQuickTools()
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem(RIGHT_RAIL_KEY)
      if (saved === '0') return false
      if (saved === '1') return true
    } catch {}
    return true
  })
  const toggle = () => {
    const next = !collapsed
    setCollapsed(next)
    try { localStorage.setItem(RIGHT_RAIL_KEY, next ? '1' : '0') } catch {}
  }
  return (
    <aside
      aria-label="Workspace tools"
      className={`hidden md:flex flex-col shrink-0 surface-glass rounded-2xl p-3 overflow-hidden transition-[width] duration-200 ease-out ${collapsed ? 'w-[72px]' : 'w-[244px]'}`}
    >
      <div className={`flex items-center gap-2 pb-3 mb-2 border-b border-[var(--border-1)] ${collapsed ? 'justify-center' : 'justify-between'}`}>
        {!collapsed && (
          <div className="min-w-0 leading-tight pl-1">
            <div className="font-semibold text-[14px] text-[var(--text-1)] truncate">Tools</div>
            <div className="text-[11.5px] text-[var(--text-3)] truncate">Quick workspaces</div>
          </div>
        )}
        <button
          type="button"
          onClick={toggle}
          aria-label={collapsed ? 'Expand tools sidebar' : 'Collapse tools sidebar'}
          aria-expanded={!collapsed}
          title={collapsed ? 'Expand tools' : 'Collapse tools'}
          className="w-8 h-8 shrink-0 grid place-items-center rounded-lg text-[var(--text-3)] hover:text-[var(--text-1)] hover:bg-[var(--surface-2)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]"
        >
          {collapsed ? <PanelRightOpen size={16} strokeWidth={1.5} /> : <PanelRightClose size={16} strokeWidth={1.5} />}
        </button>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden scroll-thin flex flex-col py-1">
        {!collapsed && <div className="nav-section-label px-2.5 mb-2">Workspaces</div>}
        <div className={`flex flex-col ${collapsed ? 'gap-1.5 items-center' : 'gap-1'}`}>
          {tools.map((t) => (
            <button
              key={t.label}
              type="button"
              onClick={t.run}
              title={collapsed ? `${t.label} — ${t.desc}` : t.label}
              aria-label={t.label}
              className={`right-tool-item group w-full flex items-center rounded-xl transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)] ${
                collapsed ? 'justify-center h-11 px-0' : 'gap-2.5 px-2 py-2 text-left'
              }`}
            >
              <span
                className="w-8 h-8 rounded-lg grid place-items-center shrink-0 transition-transform duration-150 group-hover:scale-105"
                style={{ background: `${t.color}18`, color: t.color }}
              >
                <t.icon size={16} strokeWidth={1.75} />
              </span>
              {!collapsed && (
                <span className="min-w-0 flex-1">
                  <span className="block text-[13.5px] font-medium text-[var(--text-1)] leading-tight truncate">{t.label}</span>
                  <span className="block text-[11.5px] text-[var(--text-3)] truncate mt-0.5">{t.desc}</span>
                </span>
              )}
            </button>
          ))}
        </div>
      </div>
    </aside>
  )
}

// ── phone ────────────────────────────────────────────────────────────────────
function PhoneHeader() {
  return (
    <div className="flex items-center justify-between gap-2 px-1 shrink-0">
      <Greeting small />
      <StatusPill />
    </div>
  )
}

// ── conversation ─────────────────────────────────────────────────────────────
function when(t: number) {
  if (!t) return ''
  const d = new Date(t < 1e12 ? t * 1000 : t)
  return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

function Chat({ wide, full = false, onApps }: { wide: boolean; full?: boolean; onApps: () => void }) {
  const { msgs, partial, state } = useStore(useShallow((s) => ({ msgs: s.msgs, partial: s.partial, state: s.state })))
  const site = useStore((s) => s.site)
  const user = useStore((s) => s.user)
  const now = useClock(60_000)
  const phase = phaseOf(now.getHours() + now.getMinutes() / 60)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs.length, partial.length > 0, state === 'thinking'])
  void onApps
  const newChat = async () => {
    try { await post('/api/clear', {}) } catch {}
    useStore.getState().set({ msgs: [] })
  }
  // built once per message list: a reply being written does not redraw the whole conversation
  const rows = useMemo(() => msgs.map((m, i) => {
          const me = m.type === 'user'
          if (!wide) {
            return (
              <motion.div key={i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className={`flex flex-col ${me ? 'items-end' : 'items-start'}`}>
                {me ? (
                  <div dir="auto" className="bn max-w-[84%] rounded-[20px] rounded-br-md bg-[#1b2332] border border-white/[.08] px-3.5 py-2.5 text-[14.5px] leading-relaxed text-slate-100 whitespace-pre-wrap break-words select-text">
                    {!!m.thumbs?.length && <ChatPictures list={m.thumbs} />}
                    {!m.thumbs?.length && !!m.images && <div className="flex items-center gap-1 text-xs text-sky-200/80 mb-1"><ImageIcon size={12} />{m.images} picture</div>}
                    <Linked text={m.text} />
                  </div>
                ) : (
                  <div className="w-full max-w-full">
                    {!!m.thumbs?.length && <ChatPictures list={m.thumbs} made />}
                    <div dir="auto" className="bn text-[15px] leading-[1.62] text-slate-100 whitespace-pre-wrap break-words select-text">
                      <Linked text={m.text} />
                    </div>
                    <div className="flex items-center gap-2.5 mt-2 text-slate-500">
                      <button type="button" onClick={() => { navigator.clipboard?.writeText(m.text); toast('Copied') }}
                        className="p-1 -ml-1 rounded-md hover:text-slate-200 hover:bg-white/5" title="Copy">
                        <Copy size={14} />
                      </button>
                      <span className="text-[11px] truncate">{when(m.t)}{m.model ? ` · ${m.model.replace(/^api:[^/]+\//, '')}` : ''}</span>
                    </div>
                  </div>
                )}
              </motion.div>
            )
          }
          if (full) {
            return (
              <motion.div key={i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className={`flex flex-col ${me ? 'items-end' : 'items-start'}`}>
                {me ? (
                  <>
                    <div dir="auto" className="chat-focus-user bn max-w-[78%] rounded-[20px] rounded-br-md px-4 py-2.5 text-[15px] leading-relaxed whitespace-pre-wrap break-words select-text">
                      {!!m.thumbs?.length && <ChatPictures list={m.thumbs} />}
                      {!m.thumbs?.length && !!m.images && <div className="flex items-center gap-1 text-xs text-sky-500 mb-1"><ImageIcon size={12} />{m.images} picture</div>}
                      <Linked text={m.text} />
                    </div>
                    <span className="text-[11px] text-[var(--text-4)] mt-1 px-1">{when(m.t)}</span>
                  </>
                ) : (
                  <div className="flex items-start gap-3.5 w-full">
                    <span className="chat-focus-ai-avatar w-8 h-8 rounded-full grid place-items-center shrink-0 mt-0.5"><Logo size={18} /></span>
                    <div className="min-w-0 flex-1">
                      {!!m.thumbs?.length && <ChatPictures list={m.thumbs} made />}
                      <div dir="auto" className="bn text-[15.5px] leading-[1.7] text-[var(--text-1)] whitespace-pre-wrap break-words select-text">
                        <Linked text={m.text} />
                      </div>
                      <div className="flex items-center gap-2 mt-2 text-[var(--text-4)]">
                        <button type="button" onClick={() => { navigator.clipboard?.writeText(m.text); toast('Copied') }}
                          className="p-1 -ml-1 rounded-md hover:text-[var(--text-1)] hover:bg-[var(--surface-2)] transition-colors" title="Copy">
                          <Copy size={14} />
                        </button>
                        <span className="text-[11.5px] truncate">{when(m.t)}{m.model ? ` · ${m.model.replace(/^api:[^/]+\//, '')}` : ''}</span>
                      </div>
                    </div>
                  </div>
                )}
              </motion.div>
            )
          }
          return (
            <motion.div key={i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className={`flex gap-2.5 ${me ? 'flex-row-reverse' : ''}`}>
              {me ? <Avatar className="w-8 h-8 text-[11px] shrink-0 mt-0.5" />
                : <span className="w-8 h-8 rounded-full grid place-items-center bg-[#0b1426] ring-1 ring-[#2f8cff]/40 shrink-0 mt-0.5"><Logo size={18} /></span>}
              <div className={`min-w-0 max-w-[82%] flex flex-col ${me ? 'items-end' : 'items-start'}`}>
                <div dir="auto" className={`bn rounded-2xl px-3.5 py-2.5 text-[15px] leading-relaxed whitespace-pre-wrap break-words select-text ${
                  me ? 'bg-[#1a2436] border border-white/10 text-slate-100 rounded-tr-md' : 'bg-gradient-to-b from-[#123a72] to-[#0e2c58] border border-[#2f8cff]/40 text-white rounded-tl-md'}`}>
                  {!!m.thumbs?.length && <ChatPictures list={m.thumbs} made={!me} />}
                  {!m.thumbs?.length && !!m.images && <div className="flex items-center gap-1 text-xs text-sky-200/80 mb-1"><ImageIcon size={12} />{m.images} picture</div>}
                  <Linked text={m.text} />
                </div>
                <span className="text-[10px] text-slate-500 mt-1 px-1">{when(m.t)}{!me && m.model ? ` · ${m.model.replace(/^api:[^/]+\//, '')}` : ''}</span>
              </div>
            </motion.div>
          )
        }), [msgs, wide, full])
  return (
    <section className={wide ? 'glass flex flex-col flex-1 min-h-0 overflow-hidden' : 'flex flex-col flex-1 min-h-0 bg-[#090d14]'}>
      {wide && !full && (
        <div className="flex items-center gap-2 px-4 h-12 border-b border-[var(--color-line)] shrink-0">
          <MessageSquare size={17} className="text-slate-300" />
          <span className="font-semibold text-white text-[15px]">Conversation</span>
          <div className="flex-1" />
          {msgs.length > 0 && <span className="text-[11px] text-slate-500">{msgs.length} messages</span>}
        </div>
      )}
      {wide && full && msgs.length > 0 && (
        <div className="flex items-center gap-2 px-5 h-12 border-b border-[var(--border-1)] shrink-0">
          <MessageSquare size={16} className="text-[var(--text-3)]" />
          <span className="font-semibold text-[var(--text-1)] text-[14.5px]">Conversation</span>
          <span className="text-[12px] text-[var(--text-4)]">· {msgs.length} {msgs.length === 1 ? 'message' : 'messages'}</span>
          <div className="flex-1" />
          <button
            type="button"
            onClick={newChat}
            title="New chat"
            className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg text-[12.5px] font-medium text-[var(--text-2)] hover:text-[var(--text-1)] hover:bg-[var(--surface-2)] transition-colors"
          >
            <SquarePen size={14} strokeWidth={1.6} />
            <span>New chat</span>
          </button>
        </div>
      )}
      <div className={`flex-1 min-h-0 overflow-y-auto scroll-thin ${wide && full ? 'flex flex-col px-4 sm:px-6 py-5' : wide ? 'p-3 sm:p-4 space-y-4' : 'px-4 py-3 space-y-5'}`}>
        <div className={wide && full ? `w-full max-w-[820px] mx-auto ${msgs.length === 0 ? 'flex-1 flex flex-col' : 'space-y-6'}` : 'contents'}>
          {msgs.length === 0 && (wide && full ? (
            <div className="flex-1 flex flex-col">
              <Announcement />
              <motion.div
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.24 }}
                className="flex-1 flex flex-col items-center justify-center text-center px-6 pb-8"
              >
                <div className="chat-focus-logo-ring w-16 h-16 rounded-2xl grid place-items-center mb-5">
                  <Logo size={38} mood="calm" />
                </div>
                <h1 className="text-[28px] lg:text-[34px] font-semibold tracking-[-0.025em] text-[var(--text-1)] leading-tight">
                  {greeting(now)}, {user?.first || 'there'}
                </h1>
                <p dir="auto" className="bn text-[15px] text-[var(--text-3)] mt-2 max-w-md">
                  {phaseSubtitle(phase)}
                </p>
              </motion.div>
            </div>
          ) : wide ? (
            <div className="h-full grid place-items-center text-center text-sm text-slate-500 px-6">
              <div><Logo size={40} className="mx-auto mb-3 opacity-80" />No messages yet.<br />Say “{site.owner_name}” or type a message.</div>
            </div>
          ) : (
            <div className="h-full flex flex-col items-center justify-center text-center px-6 pb-8">
              <Announcement />
              <motion.div initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.25 }}
                className="flex flex-col items-center gap-3.5">
                <div className="w-14 h-14 rounded-2xl bg-[#111928] ring-1 ring-white/10 grid place-items-center shadow-[0_12px_36px_-12px_rgba(47,140,255,0.45)]">
                  <Logo size={34} />
                </div>
                <h1 className="text-[24px] font-semibold tracking-tight text-slate-100 leading-snug">
                  Hey there{user?.first ? `, ${user.first}` : ''}
                </h1>
              </motion.div>
            </div>
          ))}
          <VideoNotice />
          {rows}
          {state === 'thinking' && !partial && (msgs[msgs.length - 1]?.type === 'user' || !wide) && (
            <div className={`flex items-center gap-2.5 text-[13.5px] ${wide && full ? 'text-[var(--text-3)] pl-11' : 'text-slate-400'}`}>
              <Loader2 size={14} className="animate-spin text-[#5b9dff]" />
              <span>Thinking…</span>
              <button
                type="button"
                onClick={() => window.dispatchEvent(new Event('fulato:cancel'))}
                className="thinking-cancel-btn inline-flex items-center gap-1 h-6 px-2 rounded-full text-[11.5px] font-medium transition-colors"
                title="Cancel response (Esc)"
              >
                <Square size={9} fill="currentColor" strokeWidth={0} />
                <span>Cancel</span>
              </button>
            </div>
          )}
          {partial && (
            wide && full ? (
              <div className="flex items-start gap-3.5 w-full">
                <span className="chat-focus-ai-avatar w-8 h-8 rounded-full grid place-items-center shrink-0 mt-0.5"><Logo size={18} /></span>
                <div dir="auto" className="bn min-w-0 flex-1 whitespace-pre-wrap break-words text-[15.5px] leading-[1.7] text-[var(--text-1)]">
                  <Linked text={partial} /><span className="inline-block w-1.5 h-4 ml-0.5 align-middle bg-[#2f8cff] animate-pulse" />
                </div>
              </div>
            ) : (
              <div className="flex gap-2.5">
                {wide && <span className="w-8 h-8 rounded-full grid place-items-center bg-[#0b1426] ring-1 ring-[#2f8cff]/40 shrink-0 mt-0.5"><Logo size={18} /></span>}
                <div dir="auto" className={`bn whitespace-pre-wrap break-words ${wide ? 'max-w-[82%] rounded-2xl rounded-tl-md px-3.5 py-2.5 text-[15px] leading-relaxed bg-gradient-to-b from-[#123a72] to-[#0e2c58] border border-[#2f8cff]/40 text-white' : 'text-[15px] leading-[1.62] text-slate-100'}`}>
                  <Linked text={partial} /><span className="inline-block w-1.5 h-4 ml-0.5 align-middle bg-cyan-300 animate-pulse" />
                </div>
              </div>
            )
          )}
          <div ref={end} />
        </div>
      </div>
      {wide && full && (
        <div className="shrink-0 px-4 sm:px-6 pb-4 pt-2 flex flex-col items-center">
          <div className="composer-shell w-full max-w-[780px]"><Composer big /></div>
        </div>
      )}
      {!wide && (
        <div className="shrink-0 px-3 pb-3 pt-1.5 bg-[#090d14]">
          <ActionStrip />
          <div className="rounded-[24px] bg-[#121824] ring-1 ring-white/12 focus-within:ring-[#5b9dff]/60 transition-shadow shadow-[0_8px_24px_-12px_rgba(0,0,0,0.8)]">
            <Composer />
          </div>
        </div>
      )}
    </section>
  )
}

// ── composer ─────────────────────────────────────────────────────────────────
function play(b64?: string | null) {
  if (!b64) return
  new Audio('data:audio/wav;base64,' + b64).play().catch(() => {})
}

/** Shrink a picture to at most 1280 px and return it as base64 JPEG (keeps uploads fast on Wi-Fi). */
function shrink(file: File): Promise<string> {
  return new Promise((res, rej) => {
    const img = new Image()
    img.onload = () => {
      const k = Math.min(1, 1280 / Math.max(img.width, img.height))
      const c = document.createElement('canvas')
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k)
      c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height)
      URL.revokeObjectURL(img.src)
      res(c.toDataURL('image/jpeg', 0.85))
    }
    img.onerror = () => rej(new Error('Not a picture'))
    img.src = URL.createObjectURL(file)
  })
}

const COMPOSER_PLACEHOLDERS = [
  'Ask FULATO anything…',
  'Message FULATO…',
  'What would you like to create today?',
  'How can FULATO help right now?',
  'Ask a question, write code, or explore an idea…',
  'What are we working on today?',
  'Brainstorm, write, code, or research…',
  'Tell FULATO what you need…',
]

function Composer({ big = false }: { big?: boolean }) {
  const { conn, local, state, partial, set, listenUntil, mic: micOn, draft, toolsOpen: storeToolsOpen } = useStore(useShallow((s) => ({
    conn: s.conn, local: s.local, state: s.state, partial: s.partial, set: s.set, listenUntil: s.listenUntil,
    mic: s.mic, draft: s.draft, toolsOpen: s.toolsOpen,
  })))
  const standalone = isStandaloneConn(conn)
  const [text, setText] = useState('')
  const [pics, setPics] = useState<string[]>([])
  const [rec, setRec] = useState<MediaRecorder | null>(null)
  const [speechRec, setSpeechRec] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [drag, setDrag] = useState(false)
  const [toolsOpen, setLocalToolsOpen] = useState(false)
  const [pilotOpen, setPilotOpen] = useState(false)
  const [pilotMode, setPilotMode] = useState<PilotMode>('drive')
  const [hintIdx, setHintIdx] = useState(() => Math.floor(Math.random() * COMPOSER_PLACEHOLDERS.length))
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const isLocalHost = typeof window !== 'undefined' && /^(localhost|127\.0\.0\.1|\[::1\]|tauri\.localhost)$/i.test(window.location.hostname)
  const isLocalConn = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?/i.test(conn?.base || '')
  const pilotEngine: PilotEngine = isNative ? 'android' : (isAdmin && !standalone && (local || isLocalHost || isLocalConn)) ? 'pc' : 'client'
  const canPilot = true
  const fileRef = useRef<HTMLInputElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const plusRef = useRef<HTMLButtonElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const listening = local && listenUntil > Date.now()
  const setToolsOpen = (v: boolean) => { setLocalToolsOpen(v); set({ toolsOpen: v }) }

  const generating = busy || state === 'thinking' || Boolean(partial)
  const canCancel = generating || state === 'speaking'

  useLayoutEffect(() => {
    const el = inputRef.current
    if (!el) return
    const maxH = big ? 180 : 120
    el.style.height = 'auto'
    const next = Math.min(el.scrollHeight, maxH)
    el.style.height = next + 'px'
    el.style.overflowY = el.scrollHeight > maxH ? 'auto' : 'hidden'
  }, [text, big])

  useEffect(() => {
    if (!storeToolsOpen && toolsOpen) setLocalToolsOpen(false)
  }, [storeToolsOpen, toolsOpen])

  useEffect(() => {
    if (text || pics.length) return
    const id = window.setInterval(() => {
      setHintIdx((i) => (i + 1) % COMPOSER_PLACEHOLDERS.length)
    }, 8000)
    return () => window.clearInterval(id)
  }, [text, pics.length])

  useEffect(() => { if (draft.n) { setText(draft.text); setTimeout(() => inputRef.current?.focus(), 30) } }, [draft.n])
  useEffect(() => {
    const pickPicture = () => fileRef.current?.click()
    window.addEventListener('fulato:attach', pickPicture)
    return () => window.removeEventListener('fulato:attach', pickPicture)
  }, [])
  useEffect(() => {
    if (!listenUntil) return
    const h = setTimeout(() => set({ listenUntil: 0 }), Math.max(0, listenUntil - Date.now()))
    return () => clearTimeout(h)
  }, [listenUntil])
  useEffect(() => { if (state === 'thinking' || state === 'speaking') set({ listenUntil: 0 }) }, [state])

  const addFiles = async (files: FileList | File[] | null) => {
    const list = Array.from(files || []).filter((f) => f.type.startsWith('image/')).slice(0, 4 - pics.length)
    if (!list.length) return toast('Only pictures can be attached for now', false)
    try { const out = await Promise.all(list.map(shrink)); setPics((p) => [...p, ...out].slice(0, 4)) }
    catch (e: any) { toast(String(e.message || e), false) }
  }

  useEffect(() => {
    const onVoice = (ev: Event) => {
      const said = String((ev as CustomEvent).detail || '').trim()
      if (said) setText((prev) => (prev ? `${prev} ${said}` : said))
    }
    window.addEventListener('fulato:member-voice', onVoice)
    return () => window.removeEventListener('fulato:member-voice', onVoice)
  }, [])

  const cancel = () => {
    try { abortRef.current?.abort() } catch {}
    abortRef.current = null
    setBusy(false)
    playCancelSound()
    const cur = useStore.getState()
    set({ partial: '', state: cur.mic && cur.micOn ? 'listening' : 'idle' })
    post('/api/cancel', {}).catch(() => {})
    toast('Cancelled')
  }
  const cancelRef = useRef(cancel)
  cancelRef.current = cancel
  useEffect(() => {
    const onCancel = () => cancelRef.current()
    window.addEventListener('fulato:cancel', onCancel)
    return () => window.removeEventListener('fulato:cancel', onCancel)
  }, [])

  const send = async () => {
    const t = text.trim()
    if (!t && !pics.length) return
    const images = [...pics]
    if (!images.length && backgroundAsk(t)) {  // "remove the background" right after a picture means that picture
      const last = [...useStore.getState().msgs].reverse().find((m) => m.thumbs?.length)
      if (last) images.push(...last.thumbs!)
    }
    if (!images.length && _memberScreenStream) {
      const frame = await captureMemberScreenFrame()
      if (frame) images.push(frame)
    }
    const ac = new AbortController()
    abortRef.current = ac
    playSendSound()
    setText(''); setPics([])
    setHintIdx((i) => (i + 1) % COMPOSER_PLACEHOLDERS.length)
    setBusy(true)
    if (images.length) set({ thumbs: images })
    const model = chatModel()
    try {
      const r = await post('/api/command', { text: t, speak: true, images, model, mode: memberMode() }, ac.signal)
      if (!ac.signal.aborted && !r?.cancelled) play(r.audio)
    } catch (e: any) {
      if (ac.signal.aborted || e?.name === 'AbortError') return
      toast(String(e.message || e) + (model !== 'auto' ? ' Pick Auto in the model menu to use the best available model.' : ''), false)
      if (t) setText(t)
    } finally {
      if (abortRef.current === ac) abortRef.current = null
      setBusy(false)
    }
  }

  // Mic button = dictation: what you say is typed into the box; nothing is sent until you press Enter / Send.
  const listenOnPc = async () => {
    try {
      await post('/api/listen', {})
      set({ listenUntil: Date.now() + 12000 })
      toast(micOn ? 'Listening on the PC… speak now' : 'PC microphone is off', micOn)
    } catch (e: any) { toast(String(e.message || e), false) }
  }
  const mic = async () => {
    if (listening) { set({ listenUntil: 0 }); return }
    if (speechRec) {
      try { speechRec.stop() } catch {}
      setSpeechRec(null)
      return
    }
    if (rec) { rec.stop(); return }
    if (standalone) {
      const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      if (!SR) {
        return toast('Voice input needs a newer FULATO app. Update the app, or use the mic on your keyboard.', false)
      }
      try {
        const sr = new SR()
        sr.continuous = false
        sr.interimResults = true
        sr.lang = langOfText([...useStore.getState().msgs].reverse().find((m: any) => m.role === 'user')?.text || '') || navigator.language || 'en-US'
        const baseText = text.trim()
        sr.onresult = (ev: any) => {
          let transcript = ''
          for (let i = 0; i < ev.results.length; i++) transcript += ev.results[i][0]?.transcript || ''
          setText((baseText ? baseText + ' ' : '') + transcript.trim())
        }
        sr.onerror = (ev: any) => {
          setSpeechRec(null)
          if (ev?.error && ev.error !== 'no-speech' && ev.error !== 'aborted') {
            toast(micProblem(ev.error), false)
          }
        }
        sr.onend = () => {
          setSpeechRec(null)
          setTimeout(() => inputRef.current?.focus(), 30)
        }
        sr.start()
        setSpeechRec(sr)
        toast('Listening… speak now')
      } catch (e: any) {
        toast(String(e?.message || 'Could not start voice input'), false)
      }
      return
    }
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
    } catch {
      if (local && useStore.getState().user?.role === 'admin') return listenOnPc()  // no browser microphone here: let the PC microphone listen instead
      return toast('Microphone permission denied', false)
    }
    const r = new MediaRecorder(stream)
    const chunks: Blob[] = []
    r.ondataavailable = (e) => chunks.push(e.data)
    r.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop())
      setRec(null)
      setBusy(true)
      const type = r.mimeType || 'audio/webm'
      const fd = new FormData()
      fd.append('file', new Blob(chunks, { type }), 'voice.' + (type.includes('mp4') ? 'mp4' : type.includes('ogg') ? 'ogg' : 'webm'))
      try {
        const res = await api('/api/transcribe', { method: 'POST', body: fd })
        if (res.text) {
          setText((old) => (old.trim() ? old.trimEnd() + ' ' : '') + res.text)
          setTimeout(() => inputRef.current?.focus(), 30)
        } else toast(res.error || 'I did not catch that. Try again a little closer to the mic.', false)
      } catch (e: any) { toast(String(e.message || e), false) }
      finally { setBusy(false) }
    }
    r.start()
    setRec(r)
    toast('Listening… tap the mic again when you finish')
  }

  const active = rec || speechRec || listening
  const h = 'h-8 w-8'
  return (
    <div className={`rounded-[18px] ${drag ? 'bg-[#2f8cff]/10' : ''}`}
      onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files) }}>
      {canPilot && (
        <PilotIsland
          open={pilotOpen}
          mode={pilotMode}
          engine={pilotEngine}
          setMode={setPilotMode}
          modelId={chatModel()}
          onClose={() => setPilotOpen(false)}
        />
      )}
      {pics.length > 0 && (
        <div className="flex gap-2 px-3 pt-2.5 flex-wrap">
          {pics.map((p, i) => (
            <div key={i} className="relative shrink-0">
              <img src={p} className="h-12 w-12 object-cover rounded-lg border border-[#2f8cff]/40" />
              <button className="absolute -top-1.5 -right-1.5 w-5 h-5 rounded-full bg-black/80 border border-white/20 grid place-items-center"
                onClick={() => setPics((x) => x.filter((_, j) => j !== i))} title="Remove"><X size={12} /></button>
            </div>
          ))}
        </div>
      )}
      <div className={`flex flex-col ${big ? 'px-3 pt-2.5 pb-2 gap-1.5' : 'px-2.5 pt-2 pb-1.5 gap-1'}`}>
        <textarea
          ref={inputRef}
          rows={1}
          dir="auto"
          className="composer-textarea bn w-full resize-none bg-transparent outline-none text-[14.5px] leading-[1.55] text-[var(--text-1)] placeholder:text-[var(--text-4)] scroll-thin"
          placeholder={pics.length ? 'Ask about this image…' : COMPOSER_PLACEHOLDERS[hintIdx]}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Escape' && canCancel && !toolsOpen) {
              e.preventDefault()
              cancel()
              return
            }
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              if (!canCancel) send()
            }
          }}
          onPaste={(e) => { if (e.clipboardData.files.length) { e.preventDefault(); addFiles(e.clipboardData.files) } }}
        />
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <div className="relative shrink-0">
              <button
                ref={plusRef}
                type="button"
                onClick={() => setToolsOpen(!toolsOpen)}
                title="Tools & attach"
                aria-label="Tools and attach"
                aria-expanded={toolsOpen}
                aria-haspopup="menu"
                className={`${h} rounded-full grid place-items-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)] ${toolsOpen ? 'bg-[var(--accent-soft)] text-[var(--accent-hi)]' : 'bg-[var(--surface-2)] text-[var(--text-2)] hover:text-[var(--text-1)]'}`}
              >
                <Plus size={16} className={`transition-transform duration-150 ${toolsOpen ? 'rotate-45' : ''}`} />
              </button>
              <ToolsMenu
                open={toolsOpen}
                onClose={() => setToolsOpen(false)}
                onAttach={() => fileRef.current?.click()}
                anchorRef={plusRef}
              />
            </div>
            <input ref={fileRef} type="file" accept="image/*" multiple hidden onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
            {canPilot && (
              <button
                type="button"
                onClick={() => setPilotOpen((v) => !v)}
                title={pilotOpen ? 'Close FULATO Screen Pilot' : 'Open FULATO Screen Pilot at top-center'}
                aria-pressed={pilotOpen}
                className={`pilot-toggle ${pilotOpen ? 'is-on' : ''}`}
              >
                <Logo size={18} mood={pilotOpen ? 'dance' : 'calm'} />
                <span className="max-[480px]:hidden">Pilot</span>
              </button>
            )}
            <ModelPicker compact={false} />
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <motion.button whileTap={{ scale: 0.88 }} onClick={mic} disabled={busy && !rec && !speechRec}
              title={rec || speechRec ? 'Stop listening' : listening ? 'Stop listening' : 'Speak to type'} aria-label={rec || speechRec ? 'Stop recording' : 'Speak to type'}
              className={`relative ${h} shrink-0 rounded-full grid place-items-center transition-colors ${
                rec || speechRec ? 'bg-rose-500/25 text-rose-500' : listening ? 'bg-emerald-400/20 text-emerald-500' : 'text-[var(--text-3)] hover:bg-[var(--surface-2)] hover:text-[var(--text-1)]'}`}>
              {active && [0, 0.6].map((d) => (
                <motion.span key={d} className={`absolute inset-0 rounded-full border-2 ${rec || speechRec ? 'border-rose-400' : 'border-emerald-300'}`}
                  animate={{ scale: [1, 1.6], opacity: [0.8, 0] }} transition={{ duration: 1.2, repeat: Infinity, delay: d }} />
              ))}
              {rec || speechRec ? <MicOff size={15} /> : <Mic size={15} />}
            </motion.button>
            {canCancel ? (
              <motion.button
                type="button"
                whileTap={{ scale: 0.88 }}
                className={`composer-stop-btn ${h} shrink-0 rounded-full grid place-items-center transition-colors`}
                onClick={cancel}
                title="Cancel response (Esc)"
                aria-label="Cancel response"
              >
                <Square size={12} fill="currentColor" strokeWidth={0} />
              </motion.button>
            ) : (
              <motion.button whileTap={{ scale: 0.88 }} className={`${h} shrink-0 rounded-full grid place-items-center btn-primary disabled:opacity-40`}
                onClick={send} disabled={busy || (!text.trim() && !pics.length)} title="Send (Enter)" aria-label="Send message">
                <Send size={14} className="-ml-0.5" />
              </motion.button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

// ── system meters ────────────────────────────────────────────────────────────
function useStatsPolling() {
  const { set, connected } = useStore(useShallow((s) => ({ set: s.set, connected: s.connected })))
  useEffect(() => {
    if (!connected) return
    const tick = () => {
      if (document.hidden) return
      api('/api/stats').then((s) => {
        if (JSON.stringify(s) !== JSON.stringify(useStore.getState().stats)) set({ stats: s })
      }).catch(() => {})
    }
    tick()
    const t = setInterval(() => { if (!document.hidden) tick() }, 2000)
    return () => clearInterval(t)
  }, [connected, set])
}

function SystemStatus() {
  const stats = useStore((s) => s.stats)
  const items: [string, number | undefined, string, any][] = [
    ['CPU', stats.cpu, '#3b93ff', Cpu], ['RAM', stats.ram, '#22c55e', MemoryStick],
    ['GPU', stats.gpu, '#a855f7', MonitorSmartphone], ['VRAM', stats.vram, '#f59e0b', Layers],
  ]
  const peak = Math.max(...items.map(([k, v]) => (k === 'VRAM' ? 0 : v ?? 0)))  // a loaded AI model fills VRAM: that is ready, not load
  const gb = (k: string) => { const u = stats[k.toLowerCase() + '_used_gb'], t = stats[k.toLowerCase() + '_total_gb']; return u != null && t ? `${k}: ${u} of ${t} GB in use` : undefined }
  const [tag, tone] = stats.cpu == null ? ['Checking', 'text-[var(--text-3)] bg-[var(--surface-2)] ring-[var(--border-1)]']
    : peak >= 92 ? ['Under load', 'text-rose-500 bg-rose-500/10 ring-rose-500/25']
    : peak >= 80 ? ['Busy', 'text-amber-500 bg-amber-400/10 ring-amber-400/25'] : ['Healthy', 'text-emerald-600 bg-emerald-500/10 ring-emerald-500/25']
  return (
    <div className="card !rounded-2xl p-3.5 min-w-0">
      <div className="flex items-center gap-2">
        <Activity size={15} className="text-[var(--text-3)]" />
        <h3 className="text-[14px] font-semibold text-[var(--text-1)]">System status</h3>
        <span className={`text-[11px] font-medium px-2 py-0.5 rounded-full ring-1 ${tone}`}>{tag}</span>
      </div>
      <div className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-x-4 gap-y-2.5">
        {items.map(([k, v, c, Icon]) => (
          <div key={k} className="min-w-0" title={gb(k)}>
            <div className="flex items-center gap-1.5 text-[11.5px]"><Icon size={12} className="text-[var(--text-3)] shrink-0 sm:max-[1700px]:hidden" /><span className="text-[var(--text-3)] flex-1">{k}</span>
              <span className="text-[var(--text-1)] font-semibold tabular-nums">{v == null ? '—' : Math.round(v) + '%'}</span></div>
            <div className="h-1.5 mt-1.5 rounded-full bg-[var(--surface-3)] overflow-hidden"><div className="h-full rounded-full transition-all duration-700" style={{ width: `${Math.min(100, v ?? 0)}%`, background: c }} /></div>
          </div>
        ))}
      </div>
    </div>
  )
}

function MiniStats() {
  const stats = useStore((s) => s.stats)
  const items: [string, number | undefined, string, any][] = [
    ['CPU', stats.cpu, '#2f8cff', Cpu], ['RAM', stats.ram, '#22c55e', MemoryStick],
    ['GPU', stats.gpu, '#a855f7', MonitorSmartphone], ['VRAM', stats.vram, '#f59e0b', Layers],
  ]
  return (
    <div className="mid-only grid grid-cols-2 lg:grid-cols-4 gap-2 lg:gap-2.5">
      {items.map(([k, v, c, Icon]) => (
        <div key={k} className="card px-3 py-2.5 flex items-center gap-2.5 min-w-0">
          <Icon size={18} className="text-slate-400 shrink-0" />
          <div className="flex-1 min-w-0">
            <div className="flex justify-between text-[12px]"><span className="text-slate-300">{k}</span><span className="text-white font-semibold">{v == null ? '—' : Math.round(v) + '%'}</span></div>
            <div className="h-1.5 mt-1.5 rounded-full bg-white/10 overflow-hidden"><div className="h-full rounded-full transition-all duration-700" style={{ width: `${Math.min(100, v ?? 0)}%`, background: c }} /></div>
          </div>
        </div>
      ))}
    </div>
  )
}

// ── quick controls ───────────────────────────────────────────────────────────
type ActionDef = { id: string; icon: any; label: string; name: string; args: Record<string, unknown> }
const ACTIONS: ActionDef[] = [
  { id: 'play', icon: <Play size={13} />, label: 'Play', name: 'media_control', args: { action: 'play_pause' } },
  { id: 'next', icon: <SkipForward size={13} />, label: 'Next', name: 'media_control', args: { action: 'next' } },
  { id: 'vdown', icon: <Volume1 size={13} />, label: 'Vol −', name: 'change_volume', args: { step: -10 } },
  { id: 'vup', icon: <Volume2 size={13} />, label: 'Vol +', name: 'change_volume', args: { step: 10 } },
  { id: 'mute', icon: <VolumeX size={13} />, label: 'Mute', name: 'toggle_mute', args: {} },
  { id: 'lock', icon: <Lock size={13} />, label: 'Lock', name: 'lock_pc', args: {} },
]

function ActionButton({ a }: { a: ActionDef }) {
  const audio = useStore((s) => s.audio)
  const [phase, setPhase] = useState<'idle' | 'busy' | 'ok' | 'err'>('idle')
  const run = async () => {
    setPhase('busy')
    try {
      const r = await post('/api/action', { name: a.name, args: a.args })
      if (r.audio) useStore.getState().set({ audio: r.audio })
      toast(r.result || r.error || 'Done', !r.error)
      setPhase(r.error ? 'err' : 'ok')
    } catch (e: any) {
      toast(String(e.message || e), false)
      setPhase('err')
    }
    setTimeout(() => setPhase('idle'), 900)
  }
  const muted = a.id === 'mute' && audio?.muted
  const label = a.id === 'mute' ? (muted ? 'Unmute' : 'Mute') : a.id === 'vup' && audio && !audio.muted ? `${audio.volume}%` : a.label
  const icon = a.id === 'mute' ? (muted ? <VolumeX size={13} /> : <Volume2 size={13} />) : a.icon
  return (
    <motion.button whileTap={{ scale: 0.94 }} onClick={run} disabled={phase === 'busy'} title={a.id === 'vup' ? 'Volume up' : label}
      className={`action-chip h-7 px-2.5 rounded-full inline-flex items-center justify-center gap-1.5 text-[11.5px] font-medium whitespace-nowrap transition-colors ${phase === 'ok' ? 'ok' : phase === 'err' ? 'err' : muted ? 'on' : ''}`}>
      {phase === 'busy' ? <Loader2 size={12} className="animate-spin" /> : icon}
      <span>{label}</span>
    </motion.button>
  )
}

function useAudioState() {
  const { set, connected } = useStore(useShallow((s) => ({ set: s.set, connected: s.connected })))
  useEffect(() => {
    if (!connected) return
    const tick = () => {
      if (document.hidden) return
      api('/api/audio').then((a) => {
        if (JSON.stringify(a) !== JSON.stringify(useStore.getState().audio)) set({ audio: a })
      }).catch(() => {})
    }
    tick()
    const t = setInterval(tick, 10000)
    return () => clearInterval(t)
  }, [connected, set])
}

function ActionStrip() {
  const owner = useStore((s) => s.user?.role === 'admin')
  if (!owner) return null  // these buttons control the owner's PC
  return (
    <div className="flex items-center justify-center flex-wrap gap-1.5">
      {ACTIONS.map((a) => <ActionButton key={a.id} a={a} />)}
    </div>
  )
}

// ── apps ─────────────────────────────────────────────────────────────────────
const APPS: { name: string; color: string; letter: string; action: string; args: Record<string, string> }[] = [
  { name: 'WhatsApp', color: '#25D366', letter: 'W', action: 'open_app', args: { name: 'WhatsApp' } },
  { name: 'Facebook', color: '#1877F2', letter: 'f', action: 'open_website', args: { url: 'https://www.facebook.com' } },
  { name: 'Messenger', color: '#7B61FF', letter: 'M', action: 'open_website', args: { url: 'https://www.messenger.com' } },
  { name: 'Gmail', color: '#EA4335', letter: 'G', action: 'open_website', args: { url: 'https://mail.google.com' } },
  { name: 'YouTube', color: '#FF0033', letter: '▶', action: 'open_website', args: { url: 'https://www.youtube.com' } },
  { name: 'Telegram', color: '#26A5E4', letter: 'T', action: 'open_app', args: { name: 'Telegram' } },
  { name: 'Chrome', color: '#FBBC04', letter: 'C', action: 'open_app', args: { name: 'Chrome' } },
  { name: 'Files', color: '#F59E0B', letter: 'F', action: 'open_folder', args: { name: 'home' } },
  { name: 'Downloads', color: '#38BDF8', letter: '↓', action: 'open_folder', args: { name: 'downloads' } },
]

/** Neutral app tile: one calm style for every app (the PC gives no real icons here). */
function AppGlyph({ name, busy, big = false }: { name: string; busy: boolean; big?: boolean }) {
  return (
    <span className={`${big ? 'w-10 h-10 text-[15px]' : 'w-8 h-8 text-[13px]'} rounded-lg grid place-items-center shrink-0 bg-white/[0.06] ring-1 ring-white/10 text-slate-300 font-semibold`}>
      {busy ? <Loader2 size={big ? 17 : 14} className="animate-spin" /> : (name.match(/[a-z0-9]/i)?.[0] || '•').toUpperCase()}
    </span>
  )
}

function AppsSheet({ onClose }: { onClose: () => void }) {
  const [busy, setBusy] = useState('')
  const [all, setAll] = useState<string[] | null>(null)
  const [q, setQ] = useState('')
  // A member never controls the PC: they get web shortcuts that open in their own browser.
  const member = useStore((s) => s.user?.role !== 'admin')  // customers get web shortcuts in their own browser, never the owner's PC apps
  useEffect(() => { if (!member) api('/api/apps').then((r) => setAll(r.apps)).catch(() => setAll([])); else setAll([]) }, [member])
  const run = async (key: string, action: string, args: Record<string, string>) => {
    if (member) { if (args.url) window.open(args.url, '_blank', 'noopener'); return }
    setBusy(key)
    try { const r = await post('/api/action', { name: action, args }); toast(r.result || r.error || 'Done', !r.error) }
    catch (e: any) { toast(String(e.message || e), false) }
    setBusy('')
  }
  const list = (all || []).filter((n) => n.toLowerCase().includes(q.trim().toLowerCase()))
  const groups: [string, string[]][] = []
  for (const n of list) {
    const L = /[a-z]/i.test(n[0]) ? n[0].toUpperCase() : '#'
    const g = groups.find((x) => x[0] === L)
    g ? g[1].push(n) : groups.push([L, [n]])
  }
  return (
    <motion.div className="fixed inset-0 z-50 grid place-items-end sm:place-items-center bg-black/55 p-0 sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-labelledby="apps-title"
        className="w-full sm:max-w-2xl bg-[#10151f] ring-1 ring-white/10 rounded-t-2xl sm:rounded-2xl pb-safe h-[86dvh] sm:h-auto sm:max-h-[82vh] flex flex-col overflow-hidden shadow-[0_30px_80px_-20px_rgba(0,0,0,.8)]"
        onClick={(e) => e.stopPropagation()} initial={{ y: 24, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 24, opacity: 0 }} transition={{ duration: 0.2 }}>
        <div className="shrink-0 px-5 pt-4 pb-3 border-b border-white/[0.07]">
          <div className="sm:hidden mx-auto mb-3 h-1 w-10 rounded-full bg-white/15" />
          <div className="flex items-start gap-3">
            <div className="flex-1 min-w-0">
              <h2 id="apps-title" className="text-[18px] font-semibold text-white">Apps</h2>
              <p className="text-[13px] text-slate-400 mt-0.5">{member ? 'Quick links. They open in your own browser.' : <>Open any app on {isNative ? 'the paired PC' : 'this PC'}, or just say “open CapCut”.</>}</p>
            </div>
            <button aria-label="Close" className="w-9 h-9 -mr-1.5 grid place-items-center rounded-lg text-slate-400 hover:text-white hover:bg-white/[0.06] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5b9dff]" onClick={onClose}><X size={18} /></button>
          </div>
          {!member && <div className="mt-3 relative">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500 pointer-events-none" />
            <input autoFocus type="search" name="app-search" autoComplete="off" spellCheck={false} aria-label="Search apps"
              className="field !pl-9 !pr-9 h-10" placeholder={all ? `Search ${all.length} apps` : 'Loading apps…'} value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Escape') { if (q) { e.stopPropagation(); setQ('') } else onClose() } }} />
            {q && <button aria-label="Clear search" onClick={() => setQ('')} className="absolute right-2 top-1/2 -translate-y-1/2 w-7 h-7 grid place-items-center rounded-md text-slate-400 hover:text-white hover:bg-white/[0.06]"><X size={14} /></button>}
          </div>}
          {all && q && <div className="mt-2 text-[12px] text-slate-500">{list.length} {list.length === 1 ? 'result' : 'results'}</div>}
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto scroll-thin px-3 sm:px-4 py-3">
          {!q && (
            <>
              <div className="px-2 pb-1.5 text-[11.5px] font-medium text-slate-500">Favorites</div>
              <div className="grid grid-cols-3 sm:grid-cols-5 gap-2 mb-3">
                {APPS.filter((a) => !member || a.action === 'open_website').map((a) => (
                  <button key={a.name} className="card flex flex-col items-center gap-2 py-3 px-1 min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5b9dff]" onClick={() => run(a.name, a.action, a.args)}>
                    <AppGlyph name={a.name} busy={busy === a.name} big />
                    <span className="text-[12.5px] text-slate-200 text-center leading-tight break-words max-w-full">{a.name}</span>
                  </button>
                ))}
              </div>
            </>
          )}
          {all === null && <div className="py-8 grid place-items-center text-slate-500"><Loader2 className="animate-spin" /></div>}
          {all && !list.length && <p className="text-sm text-slate-500 py-8 text-center">No app matches “{q}”. You can still ask for it by voice.</p>}
          {groups.map(([L, names]) => (
            <div key={L} className="mt-1.5">
              <div className="sticky top-[-12px] z-10 bg-[#10151f] text-[11.5px] font-semibold text-slate-500 px-2 py-1.5">{L}</div>
              <div className="grid sm:grid-cols-2 gap-0.5">
                {names.map((n) => (
                  <button key={n} onClick={() => run(n, 'open_app', { name: n })} title={n}
                    className="flex items-center gap-3 px-2 py-2 rounded-lg hover:bg-white/[0.05] text-left min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5b9dff] transition-colors duration-150">
                    <AppGlyph name={n} busy={busy === n} />
                    <span className="text-[13.5px] text-slate-200 leading-snug break-words min-w-0">{n}</span>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </motion.div>
    </motion.div>
  )
}

/** Short message that pops up after every button press. */
function Toast() {
  const t = useStore((s) => s.toast)
  const [show, setShow] = useState(false)
  useEffect(() => {
    if (!t) return
    setShow(true)
    const h = setTimeout(() => setShow(false), 2600)
    return () => clearTimeout(h)
  }, [t?.t])
  return (
    <AnimatePresence>
      {show && t && (
        <motion.div key={t.t} initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -12 }}
          role="status" data-toast={t.ok ? 'ok' : 'error'}
          className={`fixed top-16 left-1/2 -translate-x-1/2 z-[60] w-max max-w-[min(90vw,420px)] px-4 py-2 rounded-xl border text-sm bn backdrop-blur-md ${
            t.ok ? 'bg-emerald-500/15 border-emerald-400/50 text-emerald-100' : 'bg-rose-500/15 border-rose-400/50 text-rose-100'}`}>
          {t.text}
        </motion.div>
      )}
    </AnimatePresence>
  )
}
