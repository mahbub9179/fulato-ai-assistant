import { Capacitor, registerPlugin } from '@capacitor/core'
import { AnimatePresence, motion } from 'framer-motion'
import {
  AlarmClock, ArrowDown, AudioLines, Rocket, Brain, Check, Clapperboard, Copy, Download, Eye, GitCompare, KeyRound, Languages, LayoutDashboard, Menu,
  Code2, FileText, Film, Image as ImageIcon, LayoutGrid, Loader2, Lock, Mail, MessageSquare, Mic, MicOff, MoreHorizontal, MonitorCog, PanelLeftClose,
  PanelLeftOpen, PanelRightClose, PanelRightOpen, PenLine, Pin, Play, Plug, Plus, RefreshCw, Search, Send, Settings, SkipForward, Sparkles, Square,
  SquarePen, Trash2, Volume1, Volume2, VolumeX, X, ShieldCheck, Shield, Share2, LogOut, Megaphone, Sun, Moon, ChevronRight,
} from 'lucide-react'
import { Fragment, Suspense, lazy, memo, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { DEFAULT_SITE, nextAlerts, api, connectLive, isNative, isStandaloneConn, loadSite, myPhotoUrl, photoUrl, post, signOut, toast, useStore } from './api'
import { Logo, greeting, phaseOf, phaseSubtitle } from './brand'
import { useMedia } from './hooks'
import ToolsMenu from './ToolsMenu'
import { pickActiveLocalModel } from './localModels'
import { langOfText, micProblem } from './deviceVoice'
import ConnectScreen from './Connect'
import AuthScreen from './Auth'
import { ModelPicker, chatModel } from './ModelPicker'
import { openAutopilot, openCompare, openMeetings, openStudio, openTranslate, openWorkspace, useAutopilot, useCompare, useMeetings, useTranslate, useWs, type WsId } from './overlays'
import { AboutModal, ProfileModal } from './Profile'
import { ApprovalPrompt, EmergencyStop } from './Safety'
import ChatPictures from './ChatPictures'
import { backgroundAsk } from './pictureAsk'
import { ConfirmHost, ask, askSignOut } from './ConfirmDialog'
import { closeSelect } from './Select'
import FloatingAssistant from './FloatingAssistant'
import { getPilotModel, getPilotWakeName, PilotIsland, type PilotEngine, type PilotMode } from './FlowerPilot'
import { doTasksFromPc } from './bloom'
import { playCancelSound, playSendSound, playToggleSound } from './sounds'
import { applyThemeAnimated } from './theme'
import { missedRoutine, RoutineResult } from './Routines'
import { keepInStep, rememberPc } from './pcsync'
import { useShareCard } from './shareCardStore'

const SettingsPanel = lazy(() => import('./SettingsPanel'))
const AdminPanel = lazy(() => import('./Admin'))
const OnlineAdmin = lazy(() => import('./OnlineAdmin'))
const SetupWizard = lazy(() => import('./SetupWizard'))
const Workspace = lazy(() => import('./Workspace').then((m) => ({ default: m.Workspace })))
const Autopilot = lazy(() => import('./Autopilot').then((m) => ({ default: m.Autopilot })))
const Translate = lazy(() => import('./Translate').then((m) => ({ default: m.Translate })))
const Compare = lazy(() => import('./Compare'))
const Meetings = lazy(() => import('./Meetings'))
const ShareCard = lazy(() => import('./ShareCard'))
const VoiceLive = lazy(() => import('./VoiceLive'))
// The pages opened most are fetched once the first screen stands still, so the first tap on them does not wait
window.setTimeout(() => { for (const load of [() => import('./SettingsPanel'), () => import('./Translate'), () => import('./Meetings')]) load().catch(() => {}) }, 4000)

const dataUrlOf = (b: Blob) => new Promise<string>((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result)); r.onerror = () => no(r.error); r.readAsDataURL(b) })
type SharedPayload = { open?: string; attached?: boolean; mimeType?: string; subject?: string; text?: string; fileName?: string; fileKind?: string; imageDataUrl?: string; imageDataUrls?: string[] }
const ShareReceiver = registerPlugin<{
  consumePending(): Promise<{ item: SharedPayload | null }>
  file(): Promise<{ data: string }>
  readPdf(o: { data?: string }): Promise<{ text: string; pages: number; pictures: string[] }>
  addListener(eventName: 'shared', cb: (item: SharedPayload) => void): Promise<{ remove: () => void }>
}>('ShareReceiver')

/** Brand, owner and photo: set by the admin, updated live. */
function useBrand() {
  const site = useStore((s) => s.site)
  const conn = useStore((s) => s.conn)
  return { site, photo: photoUrl(site, conn) }
}

function Announcement() {
  const text = useStore((s) => s.site.announcement)
  if (!text) return null
  return (
    <div dir="auto" className="announcement-banner bn flex items-start gap-2.5 rounded-xl px-3.5 py-2.5 text-[13.5px]">
      <Megaphone size={16} className="shrink-0 mt-0.5 text-amber-500 dark:text-amber-300" /><span className="min-w-0 break-words">{text}</span>
    </div>
  )
}

const RIGHT_RAIL_KEY = 'fulato.right_rail.collapsed'

export default function App() {
  const { conn, needPair, connected, needSignin, user, about } = useStore(useShallow((s) => ({
    conn: s.conn, needPair: s.needPair, connected: s.connected, needSignin: s.needSignin,
    user: s.user, about: s.about,
  })))
  const brand = useStore((s) => s.site.brand)
  const [panel, setPanel] = useState<string | null>(null)
  const [admin, setAdmin] = useState(false)
  const [menu, setMenu] = useState(false)
  const [wizard, setWizard] = useState(false)
  const wsOpen = useWs((s) => Boolean(s.open))
  const apOpen = useAutopilot((s) => s.open)
  const trOpen = useTranslate((s) => s.open)
  const cmpOpen = useCompare((s) => s.open)
  const mtgOpen = useMeetings((s) => s.open)
  const overlayOpen = Boolean(wizard || panel || admin || menu || about || wsOpen || apOpen || trOpen || cmpOpen || mtgOpen)
  const wide = useMedia('(min-width: 768px)')

  useEffect(() => {
    // Capture 1-click Google OAuth plugin redirect (#provider_token=...) and clear hash immediately
    const sp = new URLSearchParams(window.location.search)
    const target = sp.get('plugin_oauth')
    if (!target) return
    const hash = new URLSearchParams(window.location.hash.replace(/^#/, ''))
    const ptok = hash.get('provider_token') || ''
    const pref = hash.get('provider_refresh_token') || ''
    try { window.history.replaceState({}, '', window.location.pathname) } catch {}
    if (!ptok) return
    const endpoint = target === 'google_suite' ? '/api/plugins/google-suite' : '/api/plugins/connect'
    const payload = target === 'google_suite'
      ? { token: ptok, refresh_token: pref, expires_at: Math.floor(Date.now() / 1000) + 3500 }
      : { id: target, token: ptok, refresh_token: pref, expires_at: Math.floor(Date.now() / 1000) + 3500 }
    post(endpoint, payload)
      .then(() => {
        if (window.opener && window.opener !== window) {
          try {
            window.opener.postMessage({ type: 'fulato:plugin-oauth', ok: true, provider: 'google', plugins: [target] }, window.location.origin)
          } catch {}
          window.close()
        } else {
          toast('Google plugin connected automatically!')
          setPanel('plugins')
        }
      })
      .catch((e: any) => toast(String(e?.message || e), false))
  }, [])

  useEffect(() => {
    const openWiz = () => setWizard(true)
    const openSettings = (ev: Event) => {
      const tab = String((ev as CustomEvent).detail || 'apis')
      setPanel(tab)
    }
    window.addEventListener('fulato:open-setup', openWiz)
    window.addEventListener('fulato:open-settings', openSettings)
    return () => {
      window.removeEventListener('fulato:open-setup', openWiz)
      window.removeEventListener('fulato:open-settings', openSettings)
    }
  }, [])

  // Native Android hardware/gesture Back button: close active modal/settings/drawer/workspace
  // consistently with X buttons; only exit from Home on double-press confirmation.
  const navRef = useRef({ wizard, panel, admin, menu, overlayOpen, lastHomeBackMs: 0 })
  navRef.current.wizard = wizard
  navRef.current.panel = panel
  navRef.current.admin = admin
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

      if (closeSelect()) return true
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
      if (cur.menu) { setMenu(false); return true }
      if (st.about) { st.set({ about: '' }); return true }
      // 3. Full-screen secondary views (Translate, Workspace & Autopilot)
      const meetingBack = document.querySelector<HTMLElement>('[data-meeting-back] button')
      if (meetingBack?.offsetParent) { meetingBack.click(); return true }  // phone: from the open meeting to the list
      if (useMeetings.getState().open) { useMeetings.setState({ open: false }); return true }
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
  useEffect(() => { if (user?.id && conn) { missedRoutine(); rememberPc().catch(() => {}) } }, [user?.id, conn])
  useEffect(() => keepInStep(), [])
  useEffect(() => {  // an account without any AI yet: the one-minute start, once
    if (!user?.id || !conn) return
    const t = setTimeout(() => { import('./SetupWizard').then((m) => m.needsStart(user.id)).then((yes) => { if (yes) setWizard(true) }).catch(() => {}) }, 700)
    return () => clearTimeout(t)
  }, [user?.id, conn])
  useEffect(() => { if (isNative) { pickActiveLocalModel() } }, [])
  useEffect(() => (conn && !needSignin ? connectLive() : undefined), [conn, needSignin])
  useEffect(() => { document.title = brand }, [brand])
  useEffect(() => { if (user?.role !== 'admin' && !user?.online_admin) setAdmin(false) }, [user])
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
          <Logo size={76} />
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
      <TitleBar onSettings={() => setPanel('general')} onMenu={() => setMenu(true)} />
      <div className="flex-1 min-h-0 flex gap-3 p-0 md:p-3 lg:gap-4 lg:p-4">
        <Sidebar onOpen={setPanel} onAdmin={() => setAdmin(true)} />
        <main className={`flex-1 min-w-0 min-h-0 flex ${wide ? 'gap-3 lg:gap-4' : 'flex-col'}`}>
          <Chat wide={wide} />
          {wide && <RightToolsRail />}
        </main>
      </div>
      <Toast />
      <ApprovalPrompt />
      <ConfirmHost />
      <Suspense fallback={null}>
        <AnimatePresence>
          {panel && <SettingsPanel key="s" initial={panel} onClose={() => setPanel(null)} onAdmin={() => { setPanel(null); setAdmin(true) }} />}
          {admin && (user?.role === 'admin' ? <AdminPanel key="adm" onClose={() => setAdmin(false)} /> : <OnlineAdmin key="oadm" onClose={() => setAdmin(false)} />)}
        </AnimatePresence>
        {wsOpen && <Workspace />}
        {apOpen && <Autopilot />}
        {trOpen && <Translate />}
        <ShareCardHost />
        {cmpOpen && <Compare />}
        {mtgOpen && <Meetings />}
      </Suspense>
      <AnimatePresence>
        {menu && <MobileNav key="nav" onClose={() => setMenu(false)} onOpen={setPanel} onAdmin={() => setAdmin(true)} />}
      </AnimatePresence>
      <AlertModal />
      <AboutLayer />
      <FloatingAssistant />
      <Suspense fallback={null}>
        <AnimatePresence>
          {wizard && <SetupWizard key="wiz" onClose={() => setWizard(false)} onOpenKeys={() => { setWizard(false); setPanel('apis') }}
            onAsk={(text) => window.dispatchEvent(new CustomEvent('fulato:send-prompt', { detail: text }))} />}
        </AnimatePresence>
      </Suspense>
    </div>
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
    <div className="topbar-mode-seg no-drag hidden md:inline-flex items-center gap-0.5 p-0.5 h-8 rounded-full text-[12.5px]" title="Your personal chat mode">
      {[['auto', 'Auto'], ['online', 'Online'], ['offline', 'Offline']].map(([m, l]) => (
        <button key={m} type="button" onClick={() => pick(m)} aria-pressed={mMode === m}
          className={`topbar-mode-btn h-7 px-3 rounded-full inline-flex items-center gap-1.5 transition-all ${mMode === m ? 'is-active' : ''}`}>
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
  if (alert.kind === 'routine') return <RoutineResult key={alert.id} alert={alert} onClose={() => { set({ alert: nextAlerts.shift() || null }); post('/api/routines/seen', {}).catch(() => {}) }} />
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

/** Lightweight XSS-safe syntax highlighter for fenced code blocks. */
function highlightCode(code: string): React.ReactNode[] {
  const rx = /(\/\*[\s\S]*?\*\/|\/\/[^\n]*|#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b(?:const|let|var|function|return|async|await|import|export|default|from|if|else|elif|for|while|do|switch|case|break|continue|class|extends|new|this|try|catch|finally|throw|def|lambda|pass|with|as|in|not|and|or|yield|interface|type|enum|public|private|protected|static|readonly|true|false|null|undefined|None|True|False|SELECT|FROM|WHERE|INSERT|UPDATE|DELETE|JOIN|CREATE|TABLE)\b|\b\d+(?:\.\d+)?\b)/g
  const out: React.ReactNode[] = []
  let last = 0
  let m: RegExpExecArray | null
  let k = 0
  while ((m = rx.exec(code)) !== null) {
    if (m.index > last) out.push(code.slice(last, m.index))
    const tok = m[0]
    let cls = 'tok-kw'
    if (tok.startsWith('//') || tok.startsWith('/*') || tok.startsWith('#')) cls = 'tok-cmt'
    else if (tok.startsWith('"') || tok.startsWith("'") || tok.startsWith('`')) cls = 'tok-str'
    else if (/^\d/.test(tok)) cls = 'tok-num'
    out.push(<span key={k++} className={cls}>{tok}</span>)
    last = m.index + tok.length
  }
  if (last < code.length) out.push(code.slice(last))
  return out
}

/** Code block with language tag, syntax highlighting, 1-click Copy, and live Preview for HTML/SVG artifacts. */
function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [mobileView, setMobileView] = useState(false)
  useEffect(() => {
    if (!previewOpen) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setPreviewOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [previewOpen])
  const lowLang = (lang || '').toLowerCase()
  const trimmed = code.trim()
  const isSvg = lowLang === 'svg' || /^<svg[\s>]/i.test(trimmed)
  const isHtml = lowLang === 'html' || lowLang === 'htm' || /^<!doctype\s+html/i.test(trimmed) || /^<html[\s>]/i.test(trimmed)
  const canPreview = isHtml || isSvg
  const srcDoc = isSvg
    ? `<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;height:100%;display:grid;place-items:center;background:#0f172a;padding:16px;box-sizing:border-box}svg{max-width:100%;max-height:100%}</style></head><body>${code}</body></html>`
    : code

  const copy = () => {
    navigator.clipboard?.writeText(code)
    setCopied(true)
    toast('Copied')
    window.setTimeout(() => setCopied(false), 1500)
  }
  const downloadArtifact = () => {
    const ext = isSvg ? 'svg' : 'html'
    const blob = new Blob([code], { type: isSvg ? 'image/svg+xml;charset=utf-8' : 'text/html;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `fulato-artifact-${Date.now()}.${ext}`
    a.click()
    URL.revokeObjectURL(url)
    toast(`Downloaded .${ext}`)
  }

  return (
    <>
      <div dir="ltr" className="chat-code">
        <div className="chat-code-top">
          <span className="font-mono text-[11.5px] uppercase tracking-wider opacity-85">{lang || 'code'}</span>
          <div className="flex items-center gap-1">
            {canPreview && (
              <button type="button" onClick={() => setPreviewOpen(true)} title="Live interactive preview">
                <Eye size={12.5} />
                <span>Preview</span>
              </button>
            )}
            <button type="button" onClick={copy} className={copied ? 'is-copied' : ''}>
              {copied ? <Check size={12.5} /> : <Copy size={12.5} />}
              <span>{copied ? 'Copied' : 'Copy'}</span>
            </button>
          </div>
        </div>
        <code>{highlightCode(code)}</code>
      </div>
      {previewOpen && (
        <div className="fixed inset-0 z-[90] bg-black/65 backdrop-blur-sm grid place-items-center p-3 sm:p-6" onClick={() => setPreviewOpen(false)}>
          <div className="surface-solid w-full max-w-[1040px] h-[min(86dvh,760px)] rounded-2xl border border-[var(--border-2)] shadow-2xl flex flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center gap-2 px-4 h-12 border-b border-[var(--border-1)] shrink-0">
              <Eye size={15} className="text-[#2f7cf6]" />
              <span className="font-semibold text-[13.5px] text-[var(--text-1)]">Live Artifact Preview</span>
              <span className="text-[11px] font-mono uppercase px-2 py-0.5 rounded-md bg-[var(--surface-2)] text-[var(--text-3)]">{isSvg ? 'SVG' : 'HTML'}</span>
              <div className="flex-1" />
              <div className="inline-flex p-0.5 rounded-lg bg-[var(--surface-2)] border border-[var(--border-1)] text-[11.5px]">
                <button type="button" onClick={() => setMobileView(false)} className={`px-2.5 h-6 rounded-md font-medium transition-colors ${!mobileView ? 'bg-[var(--accent)] text-white' : 'text-[var(--text-3)] hover:text-[var(--text-1)]'}`}>Desktop</button>
                <button type="button" onClick={() => setMobileView(true)} className={`px-2.5 h-6 rounded-md font-medium transition-colors ${mobileView ? 'bg-[var(--accent)] text-white' : 'text-[var(--text-3)] hover:text-[var(--text-1)]'}`}>Mobile</button>
              </div>
              <button type="button" onClick={downloadArtifact} className="inline-flex items-center gap-1.5 h-7 px-2.5 rounded-lg bg-[var(--surface-2)] hover:bg-[var(--surface-3)] text-[12px] font-medium text-[var(--text-1)] border border-[var(--border-1)]">
                <Download size={13} /><span>Download</span>
              </button>
              <button type="button" onClick={() => setPreviewOpen(false)} aria-label="Close preview" className="w-8 h-8 rounded-lg grid place-items-center text-[var(--text-3)] hover:text-[var(--text-1)] hover:bg-[var(--surface-2)]">
                <X size={16} />
              </button>
            </div>
            <div className="flex-1 min-h-0 bg-[var(--bg)] grid place-items-center p-2 sm:p-4 overflow-auto">
              <iframe
                title="FULATO Live Artifact Preview"
                sandbox="allow-scripts"
                srcDoc={srcDoc}
                className={`h-full bg-white rounded-xl border border-[var(--border-1)] shadow-lg transition-all ${mobileView ? 'w-[390px] max-w-full' : 'w-full'}`}
              />
            </div>
          </div>
        </div>
      )}
    </>
  )
}

/** Inline markdown: `code`, **bold**, *italic*, [label](url), and bare URLs. XSS-safe React nodes. */
function renderInline(line: string, keyPrefix: string): React.ReactNode[] {
  const pattern = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>()"']+)/g
  const out: React.ReactNode[] = []
  let last = 0
  let m: RegExpExecArray | null
  let idx = 0
  while ((m = pattern.exec(line)) !== null) {
    if (m.index > last) out.push(line.slice(last, m.index))
    const tok = m[0]
    const k = `${keyPrefix}-${idx++}`
    if (tok.startsWith('`') && tok.endsWith('`')) {
      out.push(<code key={k} className="md-inline-code">{tok.slice(1, -1)}</code>)
    } else if (tok.startsWith('**') && tok.endsWith('**')) {
      out.push(<strong key={k} className="font-semibold">{tok.slice(2, -2)}</strong>)
    } else if (tok.startsWith('*') && tok.endsWith('*')) {
      out.push(<em key={k} className="italic">{tok.slice(1, -1)}</em>)
    } else if (tok.startsWith('[')) {
      const lm = tok.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/)
      if (lm) {
        out.push(
          <a key={k} href={lm[2]} target="_blank" rel="noopener noreferrer" title={lm[2]} className="chat-link">
            {lm[1]} ↗
          </a>,
        )
      } else {
        out.push(tok)
      }
    } else {
      const url = tok.replace(/[.,;:!?]+$/, '')
      const tail = tok.slice(url.length)
      let host = url
      try { host = new URL(url).hostname.replace(/^www\./, '') } catch {}
      out.push(
        <span key={k}>
          <a href={url} target="_blank" rel="noopener noreferrer" title={url} className="chat-link">{host} ↗</a>
          {tail}
        </span>,
      )
    }
    last = m.index + tok.length
  }
  if (last < line.length) out.push(line.slice(last))
  return out
}

/** Structured markdown blocks (headings, bullet/numbered lists, quotes, rules, paragraphs). */
function LinkedText({ text }: { text: string }) {
  const lines = text.split('\n')
  const blocks: React.ReactNode[] = []
  let i = 0
  while (i < lines.length) {
    const raw = lines[i]
    const trimmed = raw.trim()
    if (!trimmed) { i++; continue }

    // Markdown table (| a | b | followed by | --- | --- |)
    if (trimmed.includes('|') && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1].trim())) {
      const splitRow = (row: string) => row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim())
      const start = i
      const headers = splitRow(lines[i])
      i += 2
      const bodyRows: string[][] = []
      while (i < lines.length && lines[i].trim() && lines[i].includes('|')) {
        bodyRows.push(splitRow(lines[i]))
        i++
      }
      blocks.push(
        <div key={`tbl-${start}`} className="md-table-wrap">
          <table className="md-table">
            <thead>
              <tr>{headers.map((h, hi) => <th key={hi}>{renderInline(h, `th-${start}-${hi}`)}</th>)}</tr>
            </thead>
            <tbody>
              {bodyRows.map((r, ri) => (
                <tr key={ri}>
                  {headers.map((_, ci) => <td key={ci}>{renderInline(r[ci] || '', `td-${start}-${ri}-${ci}`)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    // Horizontal rule
    if (/^[-*_]{3,}$/.test(trimmed)) {
      blocks.push(<hr key={`hr-${i}`} className="md-hr" />)
      i++
      continue
    }

    // Headings (# / ## / ###)
    const hm = trimmed.match(/^(#{1,3})\s+(.+)$/)
    if (hm) {
      const lvl = hm[1].length
      const cls = lvl === 1 ? 'md-h1' : lvl === 2 ? 'md-h2' : 'md-h3'
      blocks.push(<div key={`h-${i}`} className={cls}>{renderInline(hm[2], `h-${i}`)}</div>)
      i++
      continue
    }

    // Blockquote (> ...)
    if (/^>\s?/.test(trimmed)) {
      const qLines: string[] = []
      const start = i
      while (i < lines.length && /^>\s?/.test(lines[i].trim())) {
        qLines.push(lines[i].trim().replace(/^>\s?/, ''))
        i++
      }
      blocks.push(
        <blockquote key={`q-${start}`} className="md-quote">
          {qLines.map((ql, qi) => <div key={qi}>{renderInline(ql, `q-${start}-${qi}`)}</div>)}
        </blockquote>,
      )
      continue
    }

    // Unordered list (- / * / •)
    if (/^[-*•]\s+/.test(trimmed)) {
      const items: string[] = []
      const start = i
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ''))
        i++
      }
      blocks.push(
        <ul key={`ul-${start}`} className="md-ul">
          {items.map((it, ii) => <li key={ii}>{renderInline(it, `ul-${start}-${ii}`)}</li>)}
        </ul>,
      )
      continue
    }

    // Ordered list (1. ...)
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = []
      const start = i
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ''))
        i++
      }
      blocks.push(
        <ol key={`ol-${start}`} className="md-ol">
          {items.map((it, ii) => <li key={ii}>{renderInline(it, `ol-${start}-${ii}`)}</li>)}
        </ol>,
      )
      continue
    }

    // Regular paragraph (group contiguous non-structural lines)
    const pLines: string[] = []
    const start = i
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,3}\s+|[-*•]\s+|\d+\.\s+|>\s?|[-*_]{3,}$)/.test(lines[i].trim())
    ) {
      pLines.push(lines[i])
      i++
    }
    blocks.push(
      <p key={`p-${start}`} className="md-p">
        {pLines.map((pl, pi) => (
          <span key={pi}>
            {pi > 0 && <br />}
            {renderInline(pl, `p-${start}-${pi}`)}
          </span>
        ))}
      </p>,
    )
  }
  if (!blocks.length) return <>{text}</>
  return <div className="md-body">{blocks}</div>
}

/** Rich AI & user message renderer: attached-file pills, fenced code blocks, headings, lists, tables, inline formatting & clickable links. */
/** A message's text. Drawn again only when the text itself changes. */
const Linked = memo(function Linked({ text }: { text: string }) {
  const attached: string[] = []
  const cleaned = text.replace(/\[Attached file:\s*([^\]]+)\]\n[\s\S]*?\[\/Attached file\]\s*/g, (_m, name) => {
    attached.push(String(name || 'file').trim())
    return ''
  }).trim()
  const renderBody = (body: string) => {
    const bits = body.split(/(```[\w+#-]*\n[\s\S]*?(?:```|$))/g)
    if (bits.length > 1) return <div className="md-body">{bits.map((b, i) => {
      if (i % 2 === 0) return b.trim() ? <LinkedText key={i} text={b.trim()} /> : null
      const lang = b.match(/^```([\w+#-]*)/)?.[1] || 'code'
      const code = b.replace(/^```[^\n]*\n/, '').replace(/\n?```$/, '')
      return <CodeBlock key={i} lang={lang} code={code} />
    })}</div>
    return <LinkedText text={body} />
  }
  if (!attached.length) return renderBody(text)
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap gap-1.5">
        {attached.map((name, i) => (
          <span key={i} className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-black/15 dark:bg-white/10 border border-current/15 text-[11.5px] font-medium">
            <FileText size={12.5} className="shrink-0 opacity-80" />
            <span className="truncate max-w-[200px]">{name}</span>
          </span>
        ))}
      </div>
      {cleaned && renderBody(cleaned)}
    </div>
  )
})

// ── title bar ────────────────────────────────────────────────────────────────
function ThemeQuickSwitch() {
  const [dark, setDark] = useState<boolean>(() =>
    typeof document !== 'undefined' ? document.documentElement.getAttribute('data-theme') !== 'light' : true,
  )

  useEffect(() => {
    const read = () => setDark(document.documentElement.getAttribute('data-theme') !== 'light')
    read()
    const obs = new MutationObserver(read)
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => obs.disconnect()
  }, [])

  const pick = (mode: 'light' | 'dark', ev: React.MouseEvent<HTMLButtonElement>) => {
    applyThemeAnimated(mode, ev)
    setDark(mode === 'dark')
    playToggleSound(mode === 'dark')
  }

  return (
    <div className="topbar-theme-seg no-drag inline-flex items-center p-0.5 h-8 rounded-full shrink-0" role="radiogroup" aria-label="Theme">
      <button
        type="button"
        role="radio"
        aria-checked={!dark}
        aria-label="Light mode"
        title="Light mode"
        onClick={(e) => pick('light', e)}
        className={`topbar-theme-btn w-7 h-7 rounded-full grid place-items-center transition-all ${!dark ? 'is-active' : ''}`}
      >
        <Sun size={13.5} strokeWidth={1.9} />
      </button>
      <button
        type="button"
        role="radio"
        aria-checked={dark}
        aria-label="Dark mode"
        title="Dark mode"
        onClick={(e) => pick('dark', e)}
        className={`topbar-theme-btn w-7 h-7 rounded-full grid place-items-center transition-all ${dark ? 'is-active' : ''}`}
      >
        <Moon size={13.5} strokeWidth={1.9} />
      </button>
    </div>
  )
}

function TitleBar({ onSettings, onMenu }: { onSettings: () => void; onMenu: () => void }) {
  const { connected, online, mode, pcAccess, pcLocked, hasMsgs, set } = useStore(useShallow((s) => ({
    connected: s.connected, online: s.online, mode: s.mode, pcAccess: s.pcAccess,
    pcLocked: s.pcLocked, hasMsgs: s.msgs.length > 0, set: s.set,
  })))
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const brand = useStore((s) => s.site.brand)
  const newChat = async () => {
    try { await post('/api/clear', {}) } catch {}
    set({ msgs: [] })
    window.dispatchEvent(new Event('fulato:chats-changed'))
  }
  const togglePc = async () => {
    if (pcLocked && pcAccess) return toast('PC access is already on.')
    if (useStore.getState().user?.role !== 'admin') return toast('Only an admin can give PC access.', false)
    if (!(await ask({ title: 'Let FULATO use this PC?', text: 'It can then open apps and files, type, click and change the volume when you ask. Risky steps still wait for your OK, and the SOS button stops everything. This stays on until FULATO is uninstalled.', yes: 'Allow' }))) return
    try { await post('/api/settings', { pc_access: true }); set({ pcAccess: true, pcLocked: true }); toast('PC access granted', true) }
    catch (e: any) { toast(String(e.message || e), false) }
  }
  const setMode = async (m: string) => {
    set({ mode: m })
    try { await post('/api/settings', { mode: m }); const s = await api('/api/status'); set({ online: s.online }) } catch {}
  }
  const statusLabel = !connected ? 'Connecting…' : online ? 'Connected' : 'Local only'
  const statusDot = !connected ? 'bg-amber-400' : online ? 'bg-emerald-400' : 'bg-slate-400'
  const statusTip = !connected
    ? 'Connecting to the FULATO engine…'
    : online
      ? 'Connected with internet features active'
      : 'Connected offline (using local models only)'
  return (
    <header className="topbar-bar win-pad flex items-center gap-2 px-3 sm:px-4 h-14 shrink-0 border-b border-[var(--border-1)] bg-[var(--surface-solid)]">
      <button className="no-drag lg:hidden -ml-1 w-9 h-9 grid place-items-center rounded-lg hover:bg-[var(--surface-2)] text-[var(--text-2)] hover:text-[var(--text-1)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]" onClick={onMenu} title="Menu" aria-label="Open menu"><Menu size={18} strokeWidth={1.5} /></button>
      <div className="flex items-center gap-2 lg:hidden min-w-0">
        <Logo size={24} />
        <span className="font-semibold tracking-[0.08em] text-[15px] text-[var(--text-1)] truncate">{brand}</span>
      </div>
      <button
        type="button"
        onClick={onSettings}
        title="Settings & About"
        aria-label="Settings"
        className="topbar-settings-btn no-drag hidden md:grid w-8 h-8 rounded-full place-items-center shrink-0 transition-all"
      >
        <Settings size={15} strokeWidth={1.8} />
      </button>
      {hasMsgs && (
        <motion.button
          type="button"
          whileTap={{ scale: 0.95 }}
          onClick={newChat}
          title="Start a new chat"
          aria-label="New chat"
          className="topbar-newchat-btn no-drag hidden md:inline-flex lg:hidden items-center gap-1.5 h-8 px-3 rounded-full text-[12.5px] font-medium transition-colors shrink-0"
        >
          <SquarePen size={13.5} strokeWidth={1.8} />
          <span>New chat</span>
        </motion.button>
      )}
      <div className="drag flex-1 h-full min-w-[16px]" />
      {hasMsgs && (
        <button className="no-drag md:hidden w-8 h-8 grid place-items-center rounded-lg hover:bg-[var(--surface-2)] text-[var(--text-2)] hover:text-[var(--text-1)] transition-colors" onClick={newChat} title="New chat" aria-label="New chat">
          <SquarePen size={16} strokeWidth={1.7} />
        </button>
      )}
      <span title={statusTip}
        className="topbar-status-pill hidden sm:inline-flex items-center gap-2 h-8 px-3 rounded-full text-[12.5px] font-medium shrink-0">
        <span className={`w-1.5 h-1.5 rounded-full ${statusDot} ${!connected ? 'animate-pulse' : ''}`} />
        <span className="hidden lg:inline">{statusLabel}</span>
      </span>
      {isAdmin ? (
        <>
          <div className="topbar-mode-seg no-drag hidden md:inline-flex items-center gap-0.5 p-0.5 h-8 rounded-full text-[12.5px]" title="Assistant routing mode">
            {[['auto', 'Auto'], ['online', 'Online'], ['offline', 'Offline']].map(([m, l]) => (
              <button key={m} type="button" onClick={() => setMode(m)} aria-pressed={mode === m}
                className={`topbar-mode-btn h-7 px-3 rounded-full inline-flex items-center gap-1.5 transition-all ${mode === m ? 'is-active' : ''}`}>
                {m !== 'auto' && <span className={`w-1.5 h-1.5 rounded-full ${m === 'online' ? 'bg-emerald-400' : 'bg-slate-400'}`} />}{l}
              </button>
            ))}
          </div>
          {!pcAccess && (
            <motion.button whileTap={{ scale: 0.94 }} onClick={togglePc} title="Let FULATO open apps, type and click on this PC"
              className="topbar-pc-btn no-drag shrink-0 whitespace-nowrap hidden md:inline-flex items-center gap-1.5 h-8 text-[12.5px] font-medium px-3 rounded-full border transition">
              <MonitorCog size={14} /><span>Allow PC control</span>
            </motion.button>
          )}
          <div className="no-drag flex items-center"><EmergencyStop /></div>
        </>
      ) : (
        <MemberModeSwitch />
      )}
      <ThemeQuickSwitch />
    </header>
  )
}

// ── sidebar (laptops and larger) ─────────────────────────────────────────────
type NavProps = { onOpen: (t: string) => void; onAdmin: () => void }

const SIDEBAR_KEY = 'fulato.sidebar.collapsed'

async function startNewChat(onPick?: () => void) {
  try { await post('/api/clear', {}) } catch {}
  useStore.getState().set({ msgs: [] })
  window.dispatchEvent(new Event('fulato:chats-changed'))
  onPick?.()
}

type ChatThreadSummary = {
  id: string
  title: string
  pinned: boolean
  updated_at: number
  count: number
  preview?: string
}

/** The list as it was last seen, so the menu opens with the chats already in it. Kept per account, in memory only. */
let lastThreads: { uid: string; threads: ChatThreadSummary[]; activeId: string } = { uid: '', threads: [], activeId: '' }

/** Today, Yesterday, Previous 7 days, Previous 30 days, Older */
function chatAge(at: number): string {
  const day = new Date(); day.setHours(0, 0, 0, 0)
  const start = day.getTime(), t = (at < 1e12 ? at * 1000 : at)
  if (t >= start) return 'Today'
  if (t >= start - 86_400_000) return 'Yesterday'
  if (t >= start - 7 * 86_400_000) return 'Previous 7 days'
  if (t >= start - 30 * 86_400_000) return 'Previous 30 days'
  return 'Older'
}

/** `touch`: taller rows, grouped by day, and the actions behind a visible button (there is no hover on a phone). */
function RecentChats({ query, onPick, fill = false, touch = false }: { query?: string; onPick?: () => void; fill?: boolean; touch?: boolean }) {
  const uid = useStore((s) => s.user?.id || '')
  const msgCount = useStore((s) => s.msgs.length)
  const [threads, setThreads] = useState<ChatThreadSummary[]>(() => (lastThreads.uid === uid ? lastThreads.threads : []))
  const [activeId, setActiveId] = useState(() => (lastThreads.uid === uid ? lastThreads.activeId : ''))
  const [actsFor, setActsFor] = useState('')
  const [localQ, setLocalQ] = useState('')
  const [showSearch, setShowSearch] = useState(false)
  const controlled = query !== undefined
  const q = controlled ? query : localQ

  const load = (needle = q) => {
    if (!uid) return
    const qs = needle.trim() ? `?q=${encodeURIComponent(needle.trim())}` : ''
    api(`/api/chats${qs}`)
      .then((r: any) => {
        const rows = Array.isArray(r?.threads) ? r.threads : []
        setActiveId(String(r?.active_id || ''))
        setThreads(rows)
        if (!needle.trim()) lastThreads = { uid, threads: rows, activeId: String(r?.active_id || '') }
      })
      .catch(() => {})
  }

  useEffect(() => {
    if (!uid) {
      setThreads([])
      setActiveId('')
      lastThreads = { uid: '', threads: [], activeId: '' }
      return
    }
    load('')
  }, [uid])

  useEffect(() => {
    const h = () => load(q)
    window.addEventListener('fulato:chats-changed', h)
    return () => window.removeEventListener('fulato:chats-changed', h)
  }, [uid, q])

  useEffect(() => {
    if (msgCount === 0) return
    const t = window.setTimeout(() => load(q), 450)
    return () => window.clearTimeout(t)
  }, [msgCount])

  const firstQ = useRef(true)
  useEffect(() => {
    if (firstQ.current) { firstQ.current = false; return }  // the list was just asked for above
    const t = window.setTimeout(() => load(q), 180)
    return () => window.clearTimeout(t)
  }, [q])

  const openThread = async (tid: string) => {
    try {
      const r = await post(`/api/chats/${tid}/activate`, {})
      useStore.getState().set({ msgs: Array.isArray(r?.messages) ? r.messages : [] })
      setActiveId(tid)
      onPick?.()
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const togglePin = async (e: React.MouseEvent, t: ChatThreadSummary) => {
    e.stopPropagation()
    try {
      await post(`/api/chats/${t.id}/pin`, { pinned: !t.pinned })
      load(q)
    } catch (err: any) {
      toast(String(err?.message || err), false)
    }
  }

  const removeThread = async (e: React.MouseEvent, t: ChatThreadSummary) => {
    e.stopPropagation()
    try {
      const r = await api(`/api/chats/${t.id}`, { method: 'DELETE' })
      if (r?.was_active) useStore.getState().set({ msgs: [] })
      load(q)
    } catch (err: any) {
      toast(String(err?.message || err), false)
    }
  }

  const pinned = threads.filter((t) => t.pinned)
  const recent = threads.filter((t) => !t.pinned)

  const renderRow = (t: ChatThreadSummary) => (
    <div
      key={t.id}
      role="button"
      tabIndex={0}
      onClick={() => openThread(t.id)}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openThread(t.id) } }}
      title={t.preview || t.title}
      className={`chat-thread-row group ${touch ? 'is-touch' : ''} ${activeId === t.id ? 'is-active' : ''}`}
    >
      {touch ? (t.pinned && <Pin size={13} className="shrink-0 text-[#2f7cf6]" />) : t.pinned ? (
        <Pin size={11.5} className="shrink-0 text-[#2f7cf6]" />
      ) : (
        <MessageSquare size={12} className="shrink-0 opacity-60" />
      )}
      <span className="flex-1 min-w-0 truncate" dir="auto">{t.title}</span>
      {(!touch || actsFor === t.id) && (
        <span className={`flex items-center gap-0.5 shrink-0 ${touch ? '' : 'opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity'}`}>
          <button type="button" onClick={(e) => { setActsFor(''); togglePin(e, t) }} title={t.pinned ? 'Unpin' : 'Pin'} aria-label={t.pinned ? 'Unpin chat' : 'Pin chat'} className="chat-thread-act">
            <Pin size={touch ? 16 : 11} />
          </button>
          <button type="button" onClick={(e) => { setActsFor(''); removeThread(e, t) }} title="Delete chat" aria-label="Delete chat" className="chat-thread-act is-danger">
            <Trash2 size={touch ? 16 : 11} />
          </button>
        </span>
      )}
      {touch && (
        <button type="button" aria-label={actsFor === t.id ? 'Close chat actions' : 'Chat actions'} aria-expanded={actsFor === t.id}
          onClick={(e) => { e.stopPropagation(); setActsFor((v) => (v === t.id ? '' : t.id)) }} className="chat-thread-act">
          {actsFor === t.id ? <X size={16} /> : <MoreHorizontal size={17} />}
        </button>
      )}
    </div>
  )

  return (
    <div className={`${fill ? 'flex-1 min-h-0' : 'mt-3 pt-3 border-t border-[var(--border-1)]'} flex flex-col gap-1.5`}>
      {!controlled && (
        <div className="flex items-center justify-between gap-1.5 px-1 shrink-0">
          <span className="chat-group-label !px-1">Recent chats</span>
          <div className="flex items-center gap-1">
            {threads.length > 4 && (
              <button
                type="button"
                onClick={() => setShowSearch((v) => !v)}
                title="Search chats"
                aria-label="Search chats"
                className="chat-thread-act"
              >
                <Search size={12.5} />
              </button>
            )}
            <button
              type="button"
              onClick={() => startNewChat(onPick)}
              title="New chat"
              className="chat-new-pill inline-flex items-center gap-1 h-6 px-2 rounded-full text-[11px] font-semibold transition-colors"
            >
              <Plus size={11.5} />New
            </button>
          </div>
        </div>
      )}

      {!controlled && showSearch && (
        <input
          type="search"
          value={localQ}
          onChange={(e) => setLocalQ(e.target.value)}
          placeholder="Search conversations…"
          className="field !min-h-8 !h-8 !px-2.5 !text-[12px] mx-1 shrink-0"
        />
      )}

      {threads.length === 0 ? (
        <div className={`${fill ? 'flex-1 flex flex-col items-center justify-center py-6 px-3 text-center' : 'px-2 py-3 text-center'}`}>
          <div className="w-8 h-8 rounded-xl bg-[var(--surface-2)] border border-[var(--border-1)] grid place-items-center text-[var(--text-3)] mb-2 mx-auto">
            <MessageSquare size={14} strokeWidth={1.6} />
          </div>
          <p className="text-[12px] font-medium text-[var(--text-2)]">
            {q.trim() ? 'No matching chats' : 'No conversations yet'}
          </p>
          <p className="text-[11px] text-[var(--text-4)] mt-0.5 leading-relaxed">
            {q.trim() ? 'Try a different keyword.' : 'Your chats appear here automatically.'}
          </p>
        </div>
      ) : (
        <div className={touch ? 'flex flex-col' : `flex flex-col gap-0.5 overflow-y-auto scroll-thin pr-0.5 ${fill ? 'flex-1 min-h-0' : 'max-h-[260px]'}`}>
          {pinned.length > 0 && (
            <>
              <div className={`chat-group-label ${touch ? 'is-touch' : 'px-2 pt-0.5 pb-1'}`}>Pinned</div>
              {pinned.map(renderRow)}
              {!touch && recent.length > 0 && <div className="chat-group-label px-2 pt-3 pb-1">Recent</div>}
            </>
          )}
          {!touch && pinned.length === 0 && controlled && (
            <div className="chat-group-label px-2 pt-0.5 pb-1">Recent</div>
          )}
          {touch ? recent.map((t, i) => {
            const age = chatAge(t.updated_at)
            return (
              <Fragment key={t.id}>
                {(i === 0 || chatAge(recent[i - 1].updated_at) !== age) && <div className="chat-group-label is-touch">{age}</div>}
                {renderRow(t)}
              </Fragment>
            )
          }) : recent.map(renderRow)}
        </div>
      )}
    </div>
  )
}

function Sidebar(p: NavProps) {
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const ownerHere = useOwnerHere()
  const onlineAdmin = useStore((s) => !!s.user?.online_admin)
  const brand = useStore((s) => s.site.brand)
  const [chatQuery, setChatQuery] = useState('')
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

  const coreLinks = [
    { icon: LayoutGrid, label: 'Add-ons', fn: () => p.onOpen('addons') },
    { icon: KeyRound, label: 'API Keys', fn: () => p.onOpen('apis') },
    ...(isAdmin ? [{ icon: Shield, label: 'Admin', fn: p.onAdmin }] : []),
    ...(onlineAdmin && !isAdmin ? [{ icon: Shield, label: 'Online admin', fn: p.onAdmin }] : []),
  ]

  return (
    <aside className={`hidden lg:flex flex-col shrink-0 surface-glass rounded-2xl p-3 overflow-hidden ${collapsed ? 'w-[72px]' : 'w-[256px]'}`}>
      <div className={`flex items-center gap-2.5 pb-3 mb-2.5 border-b border-[var(--border-1)] shrink-0 ${collapsed ? 'justify-center' : 'justify-between'}`}>
        {!collapsed && (
          <div className="flex items-center gap-2.5 min-w-0">
            <Logo size={25} />
            <span className="font-semibold tracking-[0.08em] text-[14.5px] text-[var(--text-1)] truncate">{brand}</span>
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

      {/* Primary New chat action + inline search */}
      <div className="flex flex-col gap-2 shrink-0">
        {collapsed ? (
          <button
            type="button"
            onClick={() => startNewChat()}
            title="New chat"
            aria-label="New chat"
            className="sidebar-newchat-btn w-full h-9 rounded-xl grid place-items-center transition-all"
          >
            <SquarePen size={16} strokeWidth={1.8} />
          </button>
        ) : (
          <>
            <button
              type="button"
              onClick={() => startNewChat()}
              className="sidebar-newchat-btn w-full h-9 px-3 rounded-xl flex items-center gap-2.5 text-[13px] font-medium transition-all"
            >
              <SquarePen size={15} strokeWidth={1.8} />
              <span className="flex-1 text-left truncate">New chat</span>
            </button>
            <div className="sidebar-search-wrap relative flex items-center h-8 rounded-lg px-2.5 gap-2">
              <Search size={13.5} className="shrink-0 text-[var(--text-3)]" />
              <input
                type="text"
                value={chatQuery}
                onChange={(e) => setChatQuery(e.target.value)}
                placeholder="Search chats…"
                aria-label="Search chats"
                className="sidebar-search-input flex-1 min-w-0 bg-transparent text-[12.5px] outline-none"
              />
              {chatQuery && (
                <button
                  type="button"
                  onClick={() => setChatQuery('')}
                  aria-label="Clear search"
                  className="text-[var(--text-3)] hover:text-[var(--text-1)] p-0.5 rounded"
                >
                  <X size={12} />
                </button>
              )}
            </div>
          </>
        )}
      </div>

      {/* Compact non-duplicate core utilities */}
      <nav className="flex flex-col gap-0.5 mt-3 shrink-0" aria-label="Core workspace">
        {coreLinks.map((it) => (
          <button
            key={it.label}
            type="button"
            onClick={it.fn}
            title={it.label}
            aria-label={it.label}
            className={`sidebar-util-btn w-full ${collapsed ? 'justify-center !px-0' : ''}`}
          >
            <it.icon size={15} strokeWidth={1.6} />
            {!collapsed && <span className="flex-1 truncate text-left">{it.label}</span>}
          </button>
        ))}
      </nav>

      {/* Main scrollable chat history */}
      {!collapsed ? (
        <div className="flex-1 min-h-0 flex flex-col mt-3 pt-3 border-t border-[var(--border-1)]">
          <RecentChats query={chatQuery} fill />
        </div>
      ) : (
        <div className="flex-1" />
      )}

      {/* Single-row compact footer */}
      <div className="pt-2.5 mt-2 border-t border-[var(--border-1)] shrink-0">
        {collapsed ? (
          <div className="flex flex-col items-center gap-1.5">
            {ownerHere ? <OwnerCard compact /> : <AccountCard onOpen={p.onOpen} compact />}
            <button
              type="button"
              onClick={async () => { if (await askSignOut()) signOut() }}
              title="Sign out"
              aria-label="Sign out"
              className="sidebar-signout-btn w-8 h-8 rounded-lg grid place-items-center transition-colors"
            >
              <LogOut size={15} strokeWidth={1.7} />
            </button>
          </div>
        ) : (
          <div className="sidebar-footer-row flex items-center gap-1.5 p-1 rounded-xl">
            <div className="flex-1 min-w-0">
              {ownerHere ? <OwnerCard inline /> : <AccountCard onOpen={p.onOpen} inline />}
            </div>
            <button
              type="button"
              onClick={async () => { if (await askSignOut()) signOut() }}
              title="Sign out"
              aria-label="Sign out"
              className="sidebar-signout-btn w-8 h-8 rounded-lg grid place-items-center shrink-0 transition-colors"
            >
              <LogOut size={15} strokeWidth={1.7} />
            </button>
          </div>
        )}
      </div>
    </aside>
  )
}

/** Phones and small windows: search and New chat on top, the main tools in one calm list, chats by day, the account at the bottom. */
function MobileNav({ onClose, ...p }: NavProps & { onClose: () => void }) {
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const ownerHere = useOwnerHere()
  const onlineAdmin = useStore((s) => !!s.user?.online_admin)
  const brand = useStore((s) => s.site.brand)
  const [chatQuery, setChatQuery] = useState('')
  const [more, setMore] = useState(false)
  const touchAt = useRef<{ x: number; y: number } | null>(null)
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  const tools = [
    { icon: Languages, label: 'Translate', fn: openTranslate },
    { icon: FileText, label: 'Meetings', fn: openMeetings },
    { icon: Rocket, label: 'Autopilot', fn: openAutopilot },
    { icon: Clapperboard, label: 'Fulato Studio', fn: openStudio },
  ]
  const moreTools = [
    { icon: KeyRound, label: 'API keys', fn: () => p.onOpen('apis') },
    { icon: LayoutGrid, label: 'Add-ons', fn: () => p.onOpen('addons') },
    ...(isAdmin ? [{ icon: Shield, label: 'Admin', fn: p.onAdmin }] : []),
    ...(onlineAdmin && !isAdmin ? [{ icon: Shield, label: 'Online admin', fn: p.onAdmin }] : []),
  ]
  const row = (it: { icon: any; label: string; fn: () => void }) => (
    <button key={it.label} type="button" onClick={() => { onClose(); it.fn() }} className="drawer-row">
      <it.icon size={20} strokeWidth={1.7} /><span>{it.label}</span>
    </button>
  )
  return (
    <motion.div className="fixed inset-0 z-[60] bg-black/50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }} onClick={onClose}>
      <motion.nav role="dialog" aria-label="Menu" onClick={(e) => e.stopPropagation()}
        onTouchStart={(e) => { touchAt.current = { x: e.touches[0].clientX, y: e.touches[0].clientY } }}
        onTouchEnd={(e) => {
          const from = touchAt.current; touchAt.current = null
          const to = e.changedTouches[0]
          if (from && to && from.x - to.clientX > 70 && Math.abs(from.y - to.clientY) < 50) onClose()
        }}
        className="drawer absolute inset-y-0 left-0 flex flex-col pt-safe pb-safe"
        initial={{ transform: 'translateX(-100%)' }} animate={{ transform: 'translateX(0%)' }} exit={{ transform: 'translateX(-100%)' }}
        transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}>
        <div className="flex items-center gap-2.5 h-14 pl-5 pr-2.5 shrink-0">
          <Logo size={26} />
          <span className="min-w-0 flex-1 font-semibold text-[18px] tracking-[-0.01em] text-[var(--text-1)] truncate">{brand}</span>
          <button type="button" className="drawer-icon" onClick={onClose} aria-label="Close menu"><PanelLeftClose size={20} strokeWidth={1.7} /></button>
        </div>
        <div className="flex items-center gap-2 px-3.5 pb-2 shrink-0">
          <label className="drawer-search">
            <Search size={17} strokeWidth={1.9} className="shrink-0" />
            <input type="text" inputMode="search" enterKeyHint="search" value={chatQuery} onChange={(e) => setChatQuery(e.target.value)} placeholder="Search chats" aria-label="Search chats" />
            {chatQuery && <button type="button" onClick={() => setChatQuery('')} aria-label="Clear search"><X size={16} /></button>}
          </label>
          <button type="button" className="drawer-new" onClick={() => startNewChat(onClose)} aria-label="New chat" title="New chat"><SquarePen size={19} strokeWidth={1.8} /></button>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain scroll-thin px-2.5 pb-4">
          {!chatQuery && (
            <div className="pt-1 pb-2">
              {tools.map(row)}
              {more && moreTools.map(row)}
              <button type="button" onClick={() => setMore((v) => !v)} aria-expanded={more} className="drawer-row is-more">
                <ChevronRight size={20} strokeWidth={1.7} className={`transition-transform duration-150 ${more ? '-rotate-90' : 'rotate-90'}`} /><span>{more ? 'Less' : 'More'}</span>
              </button>
            </div>
          )}
          <RecentChats query={chatQuery} onPick={onClose} fill touch />
        </div>
        <div className="drawer-foot">
          <div className="flex-1 min-w-0">
            {ownerHere ? <OwnerCard wide inline /> : <AccountCard onOpen={(t) => { onClose(); p.onOpen(t) }} wide inline />}
          </div>
          <button type="button" className="drawer-icon" onClick={() => { onClose(); p.onOpen('general') }} aria-label="Settings" title="Settings"><Settings size={20} strokeWidth={1.7} /></button>
          <button type="button" className="drawer-icon" onClick={async () => { if (await askSignOut()) signOut() }} aria-label="Sign out" title="Sign out"><LogOut size={19} strokeWidth={1.7} /></button>
        </div>
      </motion.nav>
    </motion.div>
  )
}

/** A member's own account: their name, photo and role. Opens their profile settings. */
function AccountCard({ onOpen, wide = false, compact = false, inline = false }: { onOpen: (t: string) => void; wide?: boolean; compact?: boolean; inline?: boolean }) {
  const user = useStore((s) => s.user)
  if (!user) return null
  const name = `${user.first} ${user.last}`.trim()
  const showDetails = wide || !compact
  const avatarSize = inline ? 'w-8 h-8' : 'w-9 h-9'
  const wrapClass = inline
    ? 'p-1.5 hover:bg-[var(--surface-2)]'
    : showDetails
      ? 'p-2.5 bg-[var(--surface-2)] border border-[var(--border-1)] hover:border-[var(--accent)]/50'
      : 'p-1.5 justify-center'
  return (
    <button onClick={() => onOpen('general')} title={`${name}: your profile`}
      className={`${wrapClass} flex items-center gap-2.5 text-left w-full transition rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]`}>
      {user.photo_v
        ? <img src={myPhotoUrl(user.photo_v)} alt="" draggable={false} className={`${avatarSize} rounded-full object-cover ring-2 ring-[#2f8cff]/50 shrink-0`} />
        : <span className={`${avatarSize} rounded-full grid place-items-center bg-gradient-to-br from-[#2f8cff] to-[#1d4ed8] !text-white text-[11px] font-semibold shrink-0`}>
            {((user.first[0] || '') + (user.last[0] || '')).toUpperCase() || '?'}</span>}
      {showDetails && (
        <div className="min-w-0 flex-1 leading-tight">
          <div className={`${inline ? 'text-[13px]' : 'text-[13.5px]'} font-semibold text-[var(--text-1)] truncate`}>{name}</div>
          <div className="text-[11px] text-[var(--text-3)] truncate">{user.role === 'admin' ? 'Admin' : user.online_admin ? 'Online admin' : 'Member'}</div>
        </div>
      )}
    </button>
  )
}

/** Whether the person signed in is the owner named in Admin > Content. Another admin sees their own name and photo. */
function useOwnerHere() {
  const { site } = useBrand()
  const user = useStore((s) => s.user)
  return user?.role === 'admin' && !!user.first && user.first.trim().toLowerCase() === site.owner_name.trim().split(/\s+/)[0].toLowerCase()
}

/** The owner's card. Locked: only an admin can change it (Admin > Content). Tap it for the owner's profile. */
function OwnerCard({ wide = false, compact = false, inline = false }: { wide?: boolean; compact?: boolean; inline?: boolean }) {
  const { site, photo } = useBrand()
  const showDetails = wide || !compact
  const avatarSize = inline ? 'w-8 h-8' : 'w-9 h-9'
  const wrapClass = inline
    ? 'p-1.5 hover:bg-[var(--surface-2)]'
    : showDetails
      ? 'p-2.5 bg-[var(--surface-2)] border border-[var(--border-1)] hover:border-amber-400/40'
      : 'p-1.5 justify-center'
  return (
    <button onClick={() => useStore.getState().set({ about: 'profile' })} title={`${site.owner_name} (${site.owner_role}): view profile`}
      className={`${wrapClass} flex items-center gap-2.5 text-left w-full transition rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]`}>
      <img src={photo} alt="" draggable={false} className={`${avatarSize} rounded-full object-cover ring-2 ring-[#2f8cff]/50 shrink-0`} />
      {showDetails && (
        <>
          <div className="min-w-0 flex-1 leading-tight">
            <div className={`${inline ? 'text-[13px]' : 'text-[13.5px]'} font-semibold text-[var(--text-1)] truncate`}>{site.owner_name}</div>
            <div className="text-[11px] text-[var(--text-3)] flex items-center gap-1 truncate"><ShieldCheck size={11} className="text-emerald-400 shrink-0" />{site.owner_role}</div>
          </div>
          {!inline && <Lock size={13} className="text-[var(--text-4)] shrink-0" />}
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
function useClock(ms = 15_000) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => { const t = setInterval(() => setNow(new Date()), ms); return () => clearInterval(t) }, [ms])
  return now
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
  if (t.apps) return null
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
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  return useMemo(() => {
    const draft = (t: string) => useStore.getState().set({ draft: { text: t, n: Date.now() } })
    const base = (list.length ? list : DEFAULT_TASKS).filter(
      (t) =>
        !/video/i.test(t.label + t.prompt) &&
        !!t.prompt.trim() &&
        !/open my apps|apps & connect/i.test(t.label),
    )
    const mapped = base.map((t) => {
      const [icon, color] = taskLook(`${t.label} ${t.prompt}`, false, false)
      return {
        label: t.label,
        short: t.short,
        desc: describe(t.label + ' ' + t.prompt, false),
        icon,
        color,
        run: () => {
          const w = envFor({ ...t, apps: false, image: false }, isAdmin)
          return w ? openWorkspace(w) : draft(t.prompt)
        },
      }
    })
    if (!base.some((t) => /image|picture|photo/i.test(t.label))) {
      mapped.push({
        label: 'Analyze an image',
        short: 'Image',
        desc: 'Ask about any photo',
        icon: ImageIcon,
        color: '#ec4899',
        run: () => {
          const w = envFor({ label: 'Analyze an image', prompt: '', apps: false, image: true }, isAdmin)
          return w ? openWorkspace(w) : draft('Analyze this image')
        },
      })
    }
    mapped.push(
      {
        label: 'Translate',
        short: 'Translate',
        desc: '100+ languages live',
        icon: Languages,
        color: '#2f8cff',
        run: () => openTranslate(),
      },
      {
        label: 'Meetings',
        short: 'Meetings',
        desc: 'Notes, transcripts & actions',
        icon: FileText,
        color: '#10b981',
        run: () => openMeetings(),
      },
      {
        label: 'Autopilot',
        short: 'Autopilot',
        desc: 'Multi-step auto tasks',
        icon: Rocket,
        color: '#6366f1',
        run: () => openAutopilot(),
      },
      {
        label: 'Fulato Studio',
        short: 'Studio',
        desc: 'Free video editor, its own app',
        icon: Clapperboard,
        color: '#a78bfa',
        run: openStudio,
      },
    )
    return mapped
  }, [list, isAdmin])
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
              title={collapsed ? `${t.label}: ${t.desc}` : t.label}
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

// ── conversation ─────────────────────────────────────────────────────────────
function when(t: number) {
  if (!t) return ''
  const d = new Date(t < 1e12 ? t * 1000 : t)
  return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

function ShareCardHost() {
  const open = useShareCard((s) => !!s.text)
  return open ? <ShareCard /> : null
}

function ReplyActions({ text, model, t, prevUserText }: { text: string; model?: string; t: number; prevUserText?: string }) {
  const [copied, setCopied] = useState(false)
  const [speaking, setSpeaking] = useState(false)

  useEffect(() => {
    return () => {
      try { if (speaking && 'speechSynthesis' in window) window.speechSynthesis.cancel() } catch {}
    }
  }, [speaking])

  const copy = () => {
    navigator.clipboard?.writeText(text)
    setCopied(true)
    toast('Copied')
    window.setTimeout(() => setCopied(false), 1500)
  }

  const toggleSpeak = () => {
    if (!('speechSynthesis' in window)) return toast('Read-aloud is not supported in this browser.', false)
    if (speaking) {
      window.speechSynthesis.cancel()
      setSpeaking(false)
      return
    }
    try {
      window.speechSynthesis.cancel()
      const utt = new SpeechSynthesisUtterance(text.replace(/```[\s\S]*?```/g, ' code block ').slice(0, 2400))
      utt.lang = langOfText(text) || navigator.language || 'en-US'
      utt.onend = () => setSpeaking(false)
      utt.onerror = () => setSpeaking(false)
      setSpeaking(true)
      window.speechSynthesis.speak(utt)
    } catch {
      setSpeaking(false)
    }
  }

  const remember = async () => {
    const clean = text.replace(/\s+/g, ' ').trim().slice(0, 240)
    if (!clean) return
    try {
      await post('/api/memory/add', { text: clean })
      window.dispatchEvent(new CustomEvent('fulato:memory-changed'))
      toast('Saved to memory')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const exportMd = () => {
    const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `fulato-reply-${new Date().toISOString().slice(0, 10)}.md`
    a.click()
    URL.revokeObjectURL(url)
    toast('Exported as Markdown')
  }

  const regenerate = () => {
    if (!prevUserText) return
    window.dispatchEvent(new CustomEvent('fulato:send-prompt', { detail: prevUserText }))
  }

  return (
    <div className="flex flex-wrap items-center gap-1 mt-2">
      <button type="button" onClick={copy} className={`reply-action-btn ${copied ? 'is-on' : ''}`} title="Copy reply">
        {copied ? <Check size={13} /> : <Copy size={13} />}
        <span className="hidden sm:inline">{copied ? 'Copied' : 'Copy'}</span>
      </button>
      {prevUserText && (
        <button type="button" onClick={regenerate} className="reply-action-btn" title="Regenerate answer">
          <RefreshCw size={12.5} />
          <span className="hidden sm:inline">Retry</span>
        </button>
      )}
      <button type="button" onClick={toggleSpeak} className={`reply-action-btn ${speaking ? 'is-on' : ''}`} title={speaking ? 'Stop reading' : 'Read aloud'}>
        {speaking ? <Square size={11} fill="currentColor" /> : <Volume2 size={13} />}
        <span className="hidden sm:inline">{speaking ? 'Stop' : 'Speak'}</span>
      </button>
      <button type="button" onClick={remember} className="reply-action-btn" title="Save to Personal Memory">
        <Brain size={12.5} />
        <span className="hidden sm:inline">Save</span>
      </button>
      <button type="button" onClick={exportMd} className="reply-action-btn" title="Download as Markdown (.md)">
        <Download size={12.5} />
        <span className="hidden sm:inline">.md</span>
      </button>
      <button type="button" onClick={() => useShareCard.setState({ text, question: prevUserText || '' })} className="reply-action-btn" title="Share as a picture">
        <Share2 size={12.5} />
        <span className="hidden sm:inline">Picture</span>
      </button>
      <span className="text-[11px] text-[var(--text-4)] ml-1 truncate">{when(t)}{model ? ` · ${model.replace(/^api:[^/]+\//, '')}` : ''}</span>
    </div>
  )
}

function QuickStarterRow() {
  const starters = [
    { icon: Sparkles, label: 'Daily Briefing', run: openAutopilot },
    { icon: PenLine, label: 'Write & Polish', run: () => useStore.getState().set({ draft: { text: 'Help me write a clear, persuasive message about ', n: Date.now() } }) },
    { icon: Code2, label: 'Debug Code', run: () => useStore.getState().set({ draft: { text: 'Debug this issue and give me the cleanest fix:\n', n: Date.now() } }) },
    { icon: GitCompare, label: 'Compare Models', run: openCompare },
  ]
  return (
    <div className="flex flex-wrap items-center justify-center gap-2 mt-5 max-w-xl">
      {starters.map((st) => (
        <button key={st.label} type="button" onClick={st.run} className="quick-starter-pill">
          <st.icon size={13.5} className="text-[#2f7cf6]" />
          <span>{st.label}</span>
        </button>
      ))}
    </div>
  )
}

function Chat({ wide }: { wide: boolean }) {
  const { msgs, partial, state } = useStore(useShallow((s) => ({ msgs: s.msgs, partial: s.partial, state: s.state })))
  const headline = useStore((s) => s.site.headline.trim())
  const user = useStore((s) => s.user)
  const now = useClock(60_000)
  // the admin's own headline, or a line that fits the time of day
  const line = headline && headline !== DEFAULT_SITE.headline ? headline : phaseSubtitle(phaseOf(now.getHours()))
  const scroller = useRef<HTMLDivElement>(null)
  const end = useRef<HTMLDivElement>(null)
  const [showJump, setShowJump] = useState(false)
  const shown = useRef(0)
  useEffect(() => {
    // a new message glides in; a chat that was just opened is at its end at once
    end.current?.scrollIntoView({ behavior: Math.abs(msgs.length - shown.current) > 2 ? 'auto' : 'smooth' })
    shown.current = msgs.length
    setShowJump(false)
  }, [msgs.length, partial.length > 0, state === 'thinking'])
  const onScroll = () => {
    const el = scroller.current
    if (!el) return
    const gap = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowJump(gap > 140 && msgs.length > 0)
  }
  const jumpBottom = () => {
    end.current?.scrollIntoView({ behavior: 'smooth' })
    setShowJump(false)
  }
  // built once per message list: a reply being written does not redraw the whole conversation
  const rows = useMemo(() => msgs.map((m, i) => {
          const me = m.type === 'user'
          let prevUserText = ''
          if (!me) {
            for (let j = i - 1; j >= 0; j--) {
              if (msgs[j].type === 'user' && msgs[j].text?.trim()) { prevUserText = msgs[j].text; break }
            }
          }
          if (!wide) {
            return (
              <motion.div key={i} initial={i >= msgs.length - 2 ? { opacity: 0, y: 6 } : false} animate={{ opacity: 1, y: 0 }} className={`flex flex-col ${me ? 'items-end' : 'items-start'}`}>
                {me ? (
                  <div dir="auto" className="chat-mobile-user bn max-w-[85%] rounded-[20px] rounded-br-md px-3.5 py-2.5 text-[14.5px] leading-relaxed break-words select-text">
                    {!!m.thumbs?.length && <ChatPictures list={m.thumbs} />}
                    {!m.thumbs?.length && !!m.images && <div className="flex items-center gap-1 text-xs text-sky-500 mb-1"><ImageIcon size={12} />{m.images} picture</div>}
                    <Linked text={m.text} />
                  </div>
                ) : (
                  <div className="w-full max-w-full">
                    {!!m.thumbs?.length && <ChatPictures list={m.thumbs} made />}
                    <div dir="auto" className="bn text-[15px] leading-[1.66] text-[var(--text-1)] break-words select-text">
                      <Linked text={m.text} />
                    </div>
                    <ReplyActions text={m.text} model={m.model} t={m.t} prevUserText={prevUserText} />
                  </div>
                )}
              </motion.div>
            )
          }
          return (
              <motion.div key={i} initial={i >= msgs.length - 2 ? { opacity: 0, y: 6 } : false} animate={{ opacity: 1, y: 0 }} className={`flex flex-col ${me ? 'items-end' : 'items-start'}`}>
                {me ? (
                  <>
                    <div dir="auto" className="chat-focus-user bn max-w-[78%] rounded-[20px] rounded-br-md px-4 py-2.5 text-[15px] leading-relaxed break-words select-text">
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
                      <div dir="auto" className="bn text-[15.5px] leading-[1.7] text-[var(--text-1)] break-words select-text">
                        <Linked text={m.text} />
                      </div>
                      <ReplyActions text={m.text} model={m.model} t={m.t} prevUserText={prevUserText} />
                    </div>
                  </div>
                )}
              </motion.div>
            )
        }), [msgs, wide])
  return (
    <section className={wide ? 'glass relative flex flex-col flex-1 min-h-0 overflow-hidden' : 'chat-mobile-root relative flex flex-col flex-1 min-h-0'}>
      <div
        ref={scroller}
        onScroll={onScroll}
        className={`flex-1 min-h-0 overflow-y-auto overscroll-contain scroll-thin ${wide ? 'flex flex-col px-4 sm:px-6 py-5' : 'px-4 py-3 space-y-5'}`}
      >
        <div className={wide ? `w-full max-w-[820px] mx-auto ${msgs.length === 0 ? 'flex-1 flex flex-col' : 'space-y-6'}` : 'contents'}>
          {msgs.length === 0 && (wide ? (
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
                  {line}
                </p>
                <QuickStarterRow />
              </motion.div>
            </div>
          ) : (
            <div className="h-full flex flex-col items-center justify-center text-center px-4 pb-6">
              <Announcement />
              <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.24 }}
                className="flex flex-col items-center">
                <div className="chat-focus-logo-ring w-15 h-15 rounded-2xl grid place-items-center mb-4">
                  <Logo size={36} mood="calm" />
                </div>
                <h1 className="text-[24px] font-semibold tracking-[-0.02em] text-[var(--text-1)] leading-snug">
                  {greeting(now)}{user?.first ? `, ${user.first}` : ''}
                </h1>
                <p dir="auto" className="bn text-[14px] text-[var(--text-3)] mt-1.5 max-w-[300px]">
                  {line}
                </p>
                <QuickStarterRow />
              </motion.div>
            </div>
          ))}
          {rows}
          {state === 'thinking' && !partial && (msgs[msgs.length - 1]?.type === 'user' || !wide) && (
            <div className={`flex items-center gap-2.5 text-[13.5px] text-[var(--text-3)] ${wide ? 'pl-11' : ''}`}>
              <span className="thinking-dots" aria-hidden="true"><span /><span /><span /></span>
              <span>Thinking…</span>
              <button
                type="button"
                onClick={() => window.dispatchEvent(new Event('fulato:cancel'))}
                className="thinking-cancel-btn inline-flex items-center gap-1 h-6 px-2.5 rounded-full text-[11.5px] font-medium transition-colors"
                title="Cancel response (Esc)"
              >
                <Square size={9} fill="currentColor" strokeWidth={0} />
                <span>Stop</span>
              </button>
            </div>
          )}
          {partial && (
            wide ? (
              <div className="flex items-start gap-3.5 w-full">
                <span className="chat-focus-ai-avatar w-8 h-8 rounded-full grid place-items-center shrink-0 mt-0.5"><Logo size={18} /></span>
                <div dir="auto" className="bn min-w-0 flex-1 break-words text-[15.5px] leading-[1.7] text-[var(--text-1)]">
                  <Linked text={partial} /><span className="inline-block w-1.5 h-4 ml-0.5 align-middle bg-[#2f8cff] animate-pulse" />
                </div>
              </div>
            ) : (
              <div dir="auto" className="bn break-words text-[15px] leading-[1.66] text-[var(--text-1)]">
                <Linked text={partial} /><span className="inline-block w-1.5 h-4 ml-0.5 align-middle bg-[#2f8cff] animate-pulse" />
              </div>
            )
          )}
          <div ref={end} />
        </div>
      </div>
      <AnimatePresence>
        {showJump && (
          <motion.button
            type="button"
            initial={{ opacity: 0, y: 8, scale: 0.92 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 8, scale: 0.92 }}
            transition={{ duration: 0.16 }}
            onClick={jumpBottom}
            title="Scroll to latest message"
            aria-label="Scroll to latest message"
            className="chat-scroll-bottom absolute left-1/2 -translate-x-1/2 bottom-[88px] z-20 w-9 h-9 rounded-full grid place-items-center transition-colors"
          >
            <ArrowDown size={16} strokeWidth={2} />
          </motion.button>
        )}
      </AnimatePresence>
      {wide && (
        <div className="shrink-0 px-4 sm:px-6 pb-4 pt-2 flex flex-col items-center">
          <ActionStrip />
          <div className="composer-shell w-full max-w-[780px]"><Composer big /></div>
        </div>
      )}
      {!wide && (
        <div className="chat-mobile-composer-bar shrink-0 px-3 pb-3 pt-1.5 pb-safe">
          <ActionStrip />
          <div className="chat-mobile-composer-box rounded-[24px] transition-shadow">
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
/** Phones: one short line that always fits beside the thumb. */
const COMPOSER_PLACEHOLDERS_PHONE = ['Ask anything…', 'Message FULATO…', 'What can I help with?', 'Ask, write or create…']

function Composer({ big = false }: { big?: boolean }) {
  const { conn, local, state, partial, set, listenUntil, mic: micOn, draft, toolsOpen: storeToolsOpen } = useStore(useShallow((s) => ({
    conn: s.conn, local: s.local, state: s.state, partial: !!s.partial, set: s.set, listenUntil: s.listenUntil,
    mic: s.mic, draft: s.draft, toolsOpen: s.toolsOpen,
  })))
  const standalone = isStandaloneConn(conn)
  const phone = useMedia('(max-width: 767px)')
  const [text, setText] = useState('')
  const [pics, setPics] = useState<string[]>([])
  const [docs, setDocs] = useState<{ name: string; ext: string; text: string; chars: number }[]>([])
  const [sharedItem, setSharedItem] = useState<SharedPayload | null>(null)
  const [rec, setRec] = useState<MediaRecorder | null>(null)
  const [speechRec, setSpeechRec] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [drag, setDrag] = useState(false)
  const [toolsOpen, setLocalToolsOpen] = useState(false)
  const [pilotOpen, setPilotOpen] = useState(false)
  const [voiceLiveOpen, setVoiceLiveOpen] = useState(false)
  const [pilotMode, setPilotMode] = useState<PilotMode>('drive')
  const [savedPrompts, setSavedPrompts] = useState<{ id: string; title: string; slash: string; body: string }[]>([])
  const [slashIdx, setSlashIdx] = useState(0)

  useEffect(() => {
    const loadP = () => {
      api<{ prompts?: any[] }>('/api/prompts')
        .then((r) => setSavedPrompts(Array.isArray(r?.prompts) ? r.prompts : []))
        .catch(() => {})
    }
    loadP()
    window.addEventListener('fulato:prompts-changed', loadP)
    return () => window.removeEventListener('fulato:prompts-changed', loadP)
  }, [])
  const [slashHidden, setSlashHidden] = useState(false)
  const [hintIdx, setHintIdx] = useState(() => Math.floor(Math.random() * COMPOSER_PLACEHOLDERS.length))
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const isLocalHost = typeof window !== 'undefined' && /^(localhost|127\.0\.0\.1|\[::1\]|tauri\.localhost)$/i.test(window.location.hostname)
  const isLocalConn = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?/i.test(conn?.base || '')
  const pilotEngine: PilotEngine = isNative ? 'android' : (!standalone && (local || isLocalHost || isLocalConn || isAdmin)) ? 'pc' : 'client'
  const canPilot = true
  useEffect(() => doTasksFromPc(() => ({ model: getPilotModel(), wake: getPilotWakeName() })), [])

  const slashCommands = useMemo(() => [
    { cmd: '/briefing', label: 'Daily Briefing', desc: 'Open live morning digest & routines', icon: Sparkles, action: () => openAutopilot() },
    { cmd: '/compare', label: 'Compare Models', desc: 'Run multiple AI models side-by-side', icon: GitCompare, action: () => openCompare() },
    { cmd: '/meeting', label: 'Meetings', desc: 'Live notes, transcript & action items', icon: FileText, action: () => openMeetings() },
    { cmd: '/translate', label: 'Translate', desc: 'Live translation across 100+ languages', icon: Languages, action: () => openTranslate() },
    { cmd: '/autopilot', label: 'Autopilot', desc: 'Multi-step automated workflows', icon: Rocket, action: () => openAutopilot() },
    { cmd: '/plugins', label: 'Plugins', desc: 'Connect Gmail, Calendar, Drive, GitHub', icon: Plug, action: () => window.dispatchEvent(new CustomEvent('fulato:open-settings', { detail: 'plugins' })) },
    { cmd: '/studio', label: 'Fulato Studio', desc: 'The free video editor, an app of its own', icon: Clapperboard, action: openStudio },
    { cmd: '/code', label: 'Write & Debug Code', desc: 'Insert a structured coding prompt', icon: Code2, template: 'Help me build or debug this cleanly:\n' },
    { cmd: '/email', label: 'Draft Email', desc: 'Insert a concise email drafting prompt', icon: Mail, template: 'Draft a clear, natural email about ' },
    { cmd: '/research', label: 'Deep Research', desc: 'Research a topic with key takeaways', icon: Search, template: 'Research and summarize the key facts, pros/cons, and recommendations for: ' },
    { cmd: '/remember', label: 'Save Memory', desc: 'Teach FULATO a personal fact or preference', icon: Brain, template: 'Remember this: ' },
    { cmd: '/plan', label: 'Step-by-Step Plan', desc: 'Break any goal into actionable steps', icon: LayoutDashboard, template: 'Create a practical step-by-step action plan for: ' },
    ...savedPrompts.map((pr) => ({
      cmd: pr.slash.startsWith('/') ? pr.slash : `/${pr.slash}`,
      label: pr.title,
      desc: pr.body.slice(0, 72),
      icon: Sparkles,
      template: pr.body,
    })),
  ], [savedPrompts])

  const slashQuery = !slashHidden && text.startsWith('/') && !text.includes('\n') && !text.includes(' ')
    ? text.slice(1).toLowerCase()
    : null
  const slashMatches = useMemo(() => {
    if (slashQuery === null) return []
    return slashCommands.filter((c) => c.cmd.slice(1).includes(slashQuery) || c.label.toLowerCase().includes(slashQuery))
  }, [slashQuery, slashCommands])

  useEffect(() => { setSlashIdx(0) }, [slashQuery])

  const runSlash = (item: (typeof slashCommands)[number]) => {
    setSlashHidden(false)
    if (item.action) {
      setText('')
      item.action()
      return
    }
    setText(item.template || '')
    window.setTimeout(() => inputRef.current?.focus(), 20)
  }
  const fileRef = useRef<HTMLInputElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const plusRef = useRef<HTMLButtonElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const listening = local && listenUntil > Date.now()
  const setToolsOpen = (v: boolean) => { setLocalToolsOpen(v); set({ toolsOpen: v }) }

  const generating = busy || state === 'thinking' || partial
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
    if (!isNative || !Capacitor.isPluginAvailable('ShareReceiver')) return
    let handle: { remove: () => void } | null = null
    const accept = (item: SharedPayload | null | undefined) => {
      if (!item) return
      for (const page of [useTranslate, useAutopilot, useCompare, useMeetings]) page.setState({ open: false })
      useWs.getState().set({ open: null })
      if (item.open) {  // the home-screen bar or the menu of the icon
        setVoiceLiveOpen(item.open === 'talk')
        if (item.open === 'translate') openTranslate()
        if (item.open === 'ask') setTimeout(() => inputRef.current?.focus(), 200)
        return
      }
      const incoming = [
        ...(Array.isArray(item.imageDataUrls) ? item.imageDataUrls : []),
        ...(item.imageDataUrl ? [item.imageDataUrl] : []),
      ].filter(Boolean)
      if (incoming.length) {
        setPics((old) => {
          const merged = [...old]
          for (const url of incoming) {
            if (!merged.includes(url) && merged.length < 4) merged.push(url)
          }
          return merged
        })
      }
      if (item.fileKind) {
        const name = item.fileName || (item.fileKind === 'pdf' ? 'document.pdf' : 'file.txt')
        const reading = isStandaloneConn(useStore.getState().conn) && item.fileKind === 'pdf' ? readPdf(name) : ShareReceiver.file()
          .then(({ data }) => addFilesRef.current([new File([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], name, { type: item.mimeType || '' })]))
        reading.catch((e) => { setSharedItem(null); toast(String(e?.message || e), false) })
      }
      setSharedItem({ ...item, attached: !!item.fileKind || incoming.length > 0 })
      setTimeout(() => inputRef.current?.focus(), 40)
    }
    const take = () => { ShareReceiver.consumePending().then((res) => accept(res?.item)).catch(() => {}) }  // once, also when this page is made anew later
    take()
    ShareReceiver.addListener('shared', take).then((h) => { handle = h }).catch(() => {})
    return () => { handle?.remove?.() }
  }, [])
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

  /** On the phone alone: the text of the PDF, or its first pages as pictures for a model that can see. */
  const readPdf = async (name: string, data?: string) => {
    const r = await ShareReceiver.readPdf({ data })
    if (r.text) setDocs((d) => [...d, { name, ext: '.pdf', text: r.text.slice(0, 24000), chars: r.text.length }].slice(0, 3))
    else if (r.pictures.length) {
      setPics((p) => [...p, ...r.pictures].slice(0, 4))
      if (r.pages > r.pictures.length) toast(`The first ${r.pictures.length} of ${r.pages} pages are attached`)
    } else throw new Error(`No readable page found in ${name}`)
  }
  const addFiles = async (files: FileList | File[] | null) => {
    const all = Array.from(files || [])
    if (!all.length) return
    const imgFiles = all.filter((f) => f.type.startsWith('image/')).slice(0, Math.max(0, 4 - pics.length))
    const docFiles = all.filter((f) => !f.type.startsWith('image/')).slice(0, Math.max(0, 3 - docs.length))
    if (imgFiles.length) {
      try {
        const out = await Promise.all(imgFiles.map(shrink))
        setPics((p) => [...p, ...out].slice(0, 4))
      } catch (e: any) {
        toast(String(e.message || e), false)
      }
    }
    const textExts = new Set(['.txt', '.md', '.csv', '.json', '.py', '.js', '.ts', '.tsx', '.jsx', '.html', '.css', '.sql', '.yaml', '.yml', '.xml', '.log', '.sh', '.ps1', '.java', '.go', '.rs', '.c', '.cpp', '.h', '.toml', '.ini'])
    for (const f of docFiles) {
      const m = f.name.match(/(\.[a-z0-9]+)$/i)
      const ext = m ? m[1].toLowerCase() : '.txt'
      try {
        if (textExts.has(ext) || f.type.startsWith('text/')) {
          const raw = await f.text()
          const clipped = raw.length > 24000 ? raw.slice(0, 24000) + '\n…[truncated]' : raw
          setDocs((d) => [...d, { name: f.name, ext, text: clipped, chars: clipped.length }].slice(0, 3))
        } else if (standalone && ext === '.pdf' && isNative && Capacitor.isPluginAvailable('ShareReceiver')) {
          if (f.size > 15 * 2 ** 20) throw new Error(`${f.name} is too large (15 MB at most)`)
          await readPdf(f.name, (await dataUrlOf(f)).split(',')[1])
        } else if (!standalone) {
          const fd = new FormData()
          fd.append('file', f, f.name)
          const r = await api<any>('/api/extract-file', { method: 'POST', body: fd })
          if (r?.text) {
            setDocs((d) => [...d, { name: r.name || f.name, ext: r.ext || ext, text: String(r.text), chars: Number(r.chars || String(r.text).length) }].slice(0, 3))
          } else {
            toast(`No readable text found in ${f.name}`, false)
          }
        } else {
          toast(`Connect to your PC or use TXT/CSV/MD/code files for ${f.name}`, false)
        }
      } catch (e: any) {
        toast(String(e?.message || `Could not read ${f.name}`), false)
      }
    }
  }

  const addFilesRef = useRef(addFiles)
  addFilesRef.current = addFiles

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

  const send = async (overrideText?: string) => {
    const rawUser = (overrideText !== undefined ? overrideText : text).trim()
    const attachedDocs = overrideText !== undefined ? [] : [...docs]
    if (!rawUser && !pics.length && !attachedDocs.length) return
    const docBlock = attachedDocs.length
      ? attachedDocs.map((d) => `[Attached file: ${d.name}]\n${d.text}\n[/Attached file]`).join('\n\n')
      : ''
    const t = docBlock
      ? `${docBlock}\n\n${rawUser || 'Analyze and summarize the attached file(s).'}`
      : rawUser
    const images = overrideText !== undefined ? [] : [...pics]
    if (!images.length && backgroundAsk(t)) {  // "remove the background" right after a picture means that picture
      const last = [...useStore.getState().msgs].reverse().find((m) => m.thumbs?.length)
      if (last) images.push(...last.thumbs!)
    }
    const ac = new AbortController()
    abortRef.current = ac
    playSendSound()
    if (overrideText === undefined) { setText(''); setPics([]); setDocs([]) }
    setSlashHidden(false)
    setHintIdx((i) => (i + 1) % COMPOSER_PLACEHOLDERS.length)
    setBusy(true)
    if (images.length) set({ thumbs: images })
    const model = chatModel()
    try {
      const r = await post('/api/command', { text: t, speak: true, images, model, mode: memberMode() }, ac.signal)
      if (!ac.signal.aborted && !r?.cancelled) {
        play(r.audio)
        window.dispatchEvent(new Event('fulato:chats-changed'))
      }
    } catch (e: any) {
      if (ac.signal.aborted || e?.name === 'AbortError') return
      toast(String(e.message || e) + (model !== 'auto' ? ' Pick Auto in the model menu to use the best available model.' : ''), false)
      if (t && overrideText === undefined) setText(t)
    } finally {
      if (abortRef.current === ac) abortRef.current = null
      setBusy(false)
    }
  }
  const sendRef = useRef(send)
  sendRef.current = send
  useEffect(() => {
    const onPrompt = (ev: Event) => {
      const prompt = String((ev as CustomEvent).detail || '').trim()
      if (prompt) sendRef.current(prompt)
    }
    window.addEventListener('fulato:send-prompt', onPrompt)
    return () => window.removeEventListener('fulato:send-prompt', onPrompt)
  }, [])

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
    <div className={`rounded-[18px] transition-all ${drag ? 'bg-[#2f8cff]/10 ring-2 ring-[#2f7cf6]/60 ring-inset' : ''}`}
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
      {voiceLiveOpen && (
        <Suspense fallback={null}>
          <VoiceLive open={voiceLiveOpen} onClose={() => setVoiceLiveOpen(false)} />
        </Suspense>
      )}
      {sharedItem && (
        <div className="mx-2.5 mt-2 rounded-xl border border-[#2f8cff]/30 bg-[#2f8cff]/8 px-3 py-2 text-[12px] text-[var(--text-1)] space-y-1.5">
          <div className="flex items-start gap-2">
            <span className="flex-1 min-w-0 truncate font-medium text-[var(--text-1)]">
              Shared{sharedItem.fileName ? `: ${sharedItem.fileName}` : sharedItem.subject ? `: ${sharedItem.subject}` : ' into FULATO'}
            </span>
            <button type="button" className="text-[var(--text-3)] hover:text-[var(--text-1)]" aria-label="Dismiss shared item" onClick={() => setSharedItem(null)}><X size={13} /></button>
          </div>
          {sharedItem.text && <p className="text-[11.5px] text-[var(--text-2)] line-clamp-2 break-words">{sharedItem.text}</p>}
          <div className="flex flex-wrap gap-1.5">
            {([
              ['Summarize', 'Summarize this clearly in concise bullet points:'],
              ['Translate', 'Translate this naturally:'],
              ['Draft reply', 'Draft a concise, polite reply to this:'],
              ['Explain', 'Explain this simply and clearly:'],
            ] as const).map(([label, prefix]) => (
              <button
                key={label}
                type="button"
                onClick={() => {
                  const payload = sharedItem.text
                    ? `${prefix}\n\n${sharedItem.text}`
                    : sharedItem.attached ? prefix.replace(/:$/, '.') : `${prefix} ${sharedItem.fileName || 'this shared item'}`
                  setText(payload)
                  setSharedItem(null)
                  setTimeout(() => inputRef.current?.focus(), 30)
                }}
                className="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[var(--surface-solid)] border border-[var(--border-1)] text-[var(--text-1)] hover:border-[#2f8cff]/50"
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      )}
      {(pics.length > 0 || docs.length > 0) && (
        <div className="flex gap-2 px-3 pt-2.5 flex-wrap items-center">
          {pics.map((p, i) => (
            <div key={`p-${i}`} className="relative shrink-0">
              <img src={p} className="h-12 w-12 object-cover rounded-lg border border-[#2f8cff]/40" />
              <button className="absolute -top-1.5 -right-1.5 w-5 h-5 rounded-full bg-black/80 border border-white/20 grid place-items-center text-white"
                onClick={() => setPics((x) => x.filter((_, j) => j !== i))} title="Remove"><X size={12} /></button>
            </div>
          ))}
          {docs.map((d, i) => (
            <div key={`d-${i}`} className="inline-flex items-center gap-2 h-9 pl-2.5 pr-1.5 rounded-xl bg-[var(--surface-2)] border border-[var(--border-1)] text-[12px] text-[var(--text-1)] max-w-[220px]">
              <FileText size={14} className="shrink-0 text-[#2f7cf6]" />
              <span className="truncate font-medium" title={d.name}>{d.name}</span>
              <span className="text-[10.5px] text-[var(--text-4)] shrink-0">{Math.max(1, Math.round(d.chars / 1000))}k</span>
              <button type="button" onClick={() => setDocs((x) => x.filter((_, j) => j !== i))} title="Remove file" aria-label={`Remove ${d.name}`}
                className="w-5 h-5 rounded-md grid place-items-center text-[var(--text-3)] hover:text-[var(--text-1)] hover:bg-[var(--surface-3)]">
                <X size={12} />
              </button>
            </div>
          ))}
        </div>
      )}
      <div className={`relative flex flex-col ${big ? 'px-3 pt-2.5 pb-2 gap-1.5' : 'px-2.5 pt-2 pb-1.5 gap-1'}`}>
        {slashMatches.length > 0 && (
          <div className="slash-palette scroll-thin" role="listbox" aria-label="Slash commands">
            {slashMatches.map((item, idx) => (
              <button
                key={item.cmd}
                type="button"
                role="option"
                aria-selected={idx === slashIdx}
                onMouseEnter={() => setSlashIdx(idx)}
                onClick={() => runSlash(item)}
                className={`slash-item ${idx === slashIdx ? 'is-selected' : ''}`}
              >
                <span className="w-7 h-7 rounded-lg grid place-items-center bg-[#2f7cf6]/12 text-[#2f7cf6] shrink-0">
                  <item.icon size={14} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className="font-mono text-[12px] font-semibold text-[#2f7cf6]">{item.cmd}</span>
                    <span className="text-[12.5px] font-medium text-[var(--text-1)] truncate">{item.label}</span>
                  </span>
                  <span className="block text-[11px] text-[var(--text-3)] truncate">{item.desc}</span>
                </span>
              </button>
            ))}
          </div>
        )}
        <textarea
          ref={inputRef}
          rows={1}
          dir="auto"
          className="composer-textarea bn w-full resize-none bg-transparent outline-none text-[14.5px] leading-[1.55] text-[var(--text-1)] placeholder:text-[var(--text-4)] scroll-thin"
          placeholder={pics.length ? 'Ask about this image…' : docs.length ? (phone ? 'Ask about this file…' : 'Ask about the attached file(s)…')
            : phone ? COMPOSER_PLACEHOLDERS_PHONE[hintIdx % COMPOSER_PLACEHOLDERS_PHONE.length] : `${COMPOSER_PLACEHOLDERS[hintIdx]} (type / for commands)`}
          value={text}
          onChange={(e) => { setText(e.target.value); setSlashHidden(false) }}
          onKeyDown={(e) => {
            if (slashMatches.length > 0) {
              if (e.key === 'ArrowDown') { e.preventDefault(); setSlashIdx((i) => (i + 1) % slashMatches.length); return }
              if (e.key === 'ArrowUp') { e.preventDefault(); setSlashIdx((i) => (i - 1 + slashMatches.length) % slashMatches.length); return }
              if (e.key === 'Escape') { e.preventDefault(); setSlashHidden(true); return }
              if ((e.key === 'Enter' && !e.shiftKey) || e.key === 'Tab') {
                e.preventDefault()
                runSlash(slashMatches[slashIdx] || slashMatches[0])
                return
              }
            }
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
            <input ref={fileRef} type="file" accept="image/*,.pdf,.docx,.pptx,.xlsx,.csv,.txt,.md,.json,.py,.js,.ts,.tsx,.jsx,.html,.css,.sql,.yaml,.yml,.xml,.log" multiple hidden onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
            {canPilot && (
              <button
                type="button"
                onClick={() => setPilotOpen((v) => !v)}
                title={pilotOpen ? 'Close FULATO Bloom' : 'Open FULATO Bloom at top-center'}
                aria-pressed={pilotOpen}
                className={`pilot-toggle ${pilotOpen ? 'is-on' : ''}`}
              >
                <Logo size={18} mood={pilotOpen ? 'dance' : 'calm'} />
                <span className="max-[480px]:hidden">Bloom</span>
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
            <motion.button
              type="button"
              whileTap={{ scale: 0.88 }}
              onClick={() => setVoiceLiveOpen(true)}
              title="Hands-free Live Voice Conversation"
              aria-label="Live Voice Conversation"
              className={`${h} shrink-0 rounded-full grid place-items-center text-[var(--text-3)] hover:bg-[var(--surface-2)] hover:text-[#2f7cf6] transition-colors`}
            >
              <AudioLines size={15.5} />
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
                onClick={() => send()} disabled={busy || (!text.trim() && !pics.length && !docs.length)} title="Send (Enter)" aria-label="Send message">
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
// ── quick controls ───────────────────────────────────────────────────────────
type ActionDef = { id: string; icon: any; label: string; name: string; args: Record<string, unknown> }
const ACTIONS: ActionDef[] = [
  { id: 'play', icon: <Play size={17} />, label: 'Play', name: 'media_control', args: { action: 'play_pause' } },
  { id: 'next', icon: <SkipForward size={17} />, label: 'Next', name: 'media_control', args: { action: 'next' } },
  { id: 'vdown', icon: <Volume1 size={17} />, label: 'Vol −', name: 'change_volume', args: { step: -10 } },
  { id: 'vup', icon: <Volume2 size={17} />, label: 'Vol +', name: 'change_volume', args: { step: 10 } },
  { id: 'mute', icon: <VolumeX size={17} />, label: 'Mute', name: 'toggle_mute', args: {} },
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
  const label = a.id === 'mute' ? (muted ? 'Turn the sound on' : 'Mute') : a.id === 'vup' ? 'Volume up' : a.id === 'vdown' ? 'Volume down' : a.label
  return (
    <motion.button whileTap={{ scale: 0.94 }} onClick={run} disabled={phase === 'busy'} title={label} aria-label={label}
      className={`action-chip h-[44px] min-w-[44px] px-2 rounded-full inline-flex items-center justify-center gap-1.5 text-[12px] font-medium whitespace-nowrap transition-colors ${phase === 'ok' ? 'ok' : phase === 'err' ? 'err' : muted ? 'on' : ''}`}>
      {phase === 'busy' ? <Loader2 size={16} className="animate-spin" /> : a.icon}
      {a.id === 'vup' && audio && !audio.muted && <span aria-hidden="true">{audio.volume}%</span>}
    </motion.button>
  )
}

function useAudioState() {
  const { set, connected } = useStore(useShallow((s) => ({ set: s.set, connected: s.connected })))
  useEffect(() => {
    if (!connected || !IN_HAND) return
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

const KEEP_MS = 5 * 60_000  // after the sound stopped the buttons stay a while, to start it again
let heardAt = 0

/** A remote control in the hand: on a phone, while something plays on the PC (or its sound is off). The PC itself has its keys,
 *  Windows and Bloom for this; over loud music a button on the phone works where a spoken word does not. */
const IN_HAND = isNative || (typeof matchMedia === 'function' && matchMedia('(hover: none) and (pointer: coarse)').matches)
function ActionStrip() {
  const owner = useStore((s) => s.user?.role === 'admin')  // these buttons control the owner's PC
  const audio = useStore((s) => s.audio)
  const [, again] = useState(0)
  if (audio?.playing) heardAt = Date.now()
  useEffect(() => {
    if (!heardAt || audio?.playing) return
    const t = window.setTimeout(() => again((n) => n + 1), Math.max(0, heardAt + KEEP_MS - Date.now()) + 50)
    return () => clearTimeout(t)
  }, [audio])
  if (!IN_HAND || !owner || !(audio?.muted || (heardAt && Date.now() - heardAt < KEEP_MS))) return null
  return (
    <div className="flex items-center justify-center flex-wrap gap-1.5 pb-2">
      {ACTIONS.map((a) => <ActionButton key={a.id} a={a} />)}
    </div>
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
