/** Live App Plugins Hub with 1-Click Automatic OAuth 2.0 + PKCE Connect & Live Data Preview. */
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Check, Copy, ExternalLink, Eye, KeyRound, Loader2, Plug, RefreshCw,
  Search, Settings2, ShieldCheck, Sparkles, Unlink, X, Zap,
} from 'lucide-react'
import { api, isNative, isStandaloneConn, post, toast, useStore } from './api'
import { cloudGooglePluginAuthUrl } from './cloudAuth'
import { PluginLogo } from './PluginLogos'

type PluginItem = {
  id: string
  name: string
  tagline?: string
  category?: 'google' | 'developer' | 'messaging'
  description: string
  scopes?: string[]
  draft_only?: boolean
  access_badge?: string
  actions?: string[]
  preview_action?: string
  setup_url?: string
  token_hint?: string
  connected: boolean
  account_hint?: string
  updated_at?: number
  has_refresh?: boolean
  oauth_provider?: string
  oauth_ready?: boolean
  auto_import_hint?: string
}

type OAuthAppStatus = {
  id: string
  name: string
  plugins: string[]
  configured: boolean
  has_secret: boolean
  client_id_hint: string
  console_url: string
  redirect_uri: string
}

const ACTION_LABELS: Record<string, string> = {
  search_emails: 'Search Inbox',
  read_email: 'Read Email',
  create_draft: 'Draft Replies',
  list_events: 'Upcoming Events',
  create_event: 'Create Events',
  search_files: 'Search Drive',
  read_file: 'Read Docs & Sheets',
  list_repos: 'Repositories',
  list_issues: 'Issues & PRs',
  create_issue: 'Create Issues',
  search_pages: 'Search Pages',
  read_page: 'Read Notes',
  append_note: 'Append Notes',
  list_channels: 'Channels',
  read_channel: 'Channel History',
  send_message: 'Send Message',
  get_updates: 'Incoming Messages',
}

const CATS = [
  { id: 'all', label: 'All Plugins' },
  { id: 'google', label: 'Google Workspace' },
  { id: 'developer', label: 'Developer & Docs' },
  { id: 'messaging', label: 'Messaging' },
] as const

function openCenteredPopup(url: string, name = 'fulato-oauth'): Window | null {
  const w = 540
  const h = 680
  const left = Math.max(0, Math.round(window.screenX + (window.outerWidth - w) / 2))
  const top = Math.max(0, Math.round(window.screenY + (window.outerHeight - h) / 2))
  return window.open(url, name, `width=${w},height=${h},left=${left},top=${top},noopener=no,resizable=yes,scrollbars=yes`)
}

function renderPreviewSummary(res: any): { title: string; sub?: string; badge?: string }[] {
  const items = Array.isArray(res?.items) ? res.items : []
  return items.slice(0, 6).map((it: any) => {
    if (res.plugin === 'gmail') return { title: it.subject || '(No subject)', sub: it.from || it.snippet, badge: it.unread ? 'Unread' : undefined }
    if (res.plugin === 'google_calendar') return { title: it.summary || 'Event', sub: it.start ? String(it.start).replace('T', ' ').slice(0, 16) : '', badge: it.location || undefined }
    if (res.plugin === 'google_drive') return { title: it.name || 'File', sub: String(it.mime || '').replace('application/vnd.google-apps.', 'Google '), badge: undefined }
    if (res.plugin === 'github') return { title: it.name || it.title || 'Repo', sub: it.stars !== undefined ? `${it.stars} stars · ${it.issues || 0} open issues` : it.state, badge: it.private ? 'Private' : 'Public' }
    if (res.plugin === 'notion') return { title: it.title || '(Untitled)', sub: it.type || 'page', badge: undefined }
    if (res.plugin === 'slack') return { title: it.name || it.user || 'Channel', sub: it.members !== undefined ? `${it.members} members` : it.text, badge: undefined }
    if (res.plugin === 'telegram_bot') return { title: it.from || `Chat ${it.chat_id}`, sub: it.text || '(no text)', badge: undefined }
    return { title: JSON.stringify(it).slice(0, 90) }
  })
}

export function PluginsPanel({ say, mcpSlot }: { say: (t: string) => void; mcpSlot?: any }) {
  const conn = useStore((s) => s.conn)
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const standalone = isStandaloneConn(conn)
  const [items, setItems] = useState<PluginItem[]>([])
  const [oauthApps, setOauthApps] = useState<OAuthAppStatus[]>([])
  const [loading, setLoading] = useState(true)
  const [cat, setCat] = useState<(typeof CATS)[number]['id']>('all')
  const [query, setQuery] = useState('')
  const [showOauthSetup, setShowOauthSetup] = useState(false)
  const [oauthDrafts, setOauthDrafts] = useState<Record<string, { cid: string; sec: string }>>({})
  const [openId, setOpenId] = useState('')
  const [drawerTab, setDrawerTab] = useState<'oauth' | 'token'>('oauth')
  const [tok, setTok] = useState('')
  const [hint, setHint] = useState('')
  const [busyId, setBusyId] = useState('')
  const [waitingOauth, setWaitingOauth] = useState('')
  const [oauthModal, setOauthModal] = useState<{ targetId: string; title: string; url: string } | null>(null)
  const [preview, setPreview] = useState<Record<string, { loading?: boolean; error?: string; rows?: { title: string; sub?: string; badge?: string }[]; count?: number }>>({})
  const popupRef = useRef<Window | null>(null)
  const pollRef = useRef<number | null>(null)

  const load = async () => {
    try {
      const r = await api<{ plugins?: PluginItem[]; connectors?: PluginItem[]; oauth_apps?: OAuthAppStatus[] }>('/api/plugins')
      setItems(r.plugins || r.connectors || [])
      if (Array.isArray(r.oauth_apps)) setOauthApps(r.oauth_apps)
    } catch {
      try {
        const r2 = await api<{ connectors?: PluginItem[] }>('/api/connectors')
        setItems(r2.connectors || [])
      } catch {
        setItems([])
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    const onMsg = (ev: MessageEvent) => {
      if (ev.origin !== window.location.origin) return
      const d = ev.data
      if (!d || d.type !== 'fulato:plugin-oauth') return
      setWaitingOauth('')
      setOauthModal(null)
      try { popupRef.current?.close() } catch {}
      popupRef.current = null
      if (pollRef.current) { window.clearInterval(pollRef.current); pollRef.current = null }
      if (d.ok) {
        load()
        toast(d.account_hint ? `Connected automatically (${d.account_hint})` : 'Connected automatically!')
        say('Plugin connected')
      } else if (d.error) {
        toast(String(d.error), false)
      }
    }
    window.addEventListener('message', onMsg)
    return () => {
      window.removeEventListener('message', onMsg)
      if (pollRef.current) window.clearInterval(pollRef.current)
    }
  }, [])

  const connectedCount = items.filter((i) => i.connected).length
  const googleConnected = items.filter((i) => i.category === 'google' && i.connected).length
  const googleApp = oauthApps.find((a) => a.id === 'google')
  const appByProvider = useMemo(() => Object.fromEntries(oauthApps.map((a) => [a.id, a])), [oauthApps])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return items.filter((p) => {
      if (cat !== 'all' && p.category !== cat) return false
      if (!q) return true
      return `${p.name} ${p.tagline || ''} ${p.description} ${(p.actions || []).join(' ')}`.toLowerCase().includes(q)
    })
  }, [items, cat, query])

  const cancelOAuth = () => {
    setWaitingOauth('')
    setOauthModal(null)
    try { popupRef.current?.close() } catch {}
    popupRef.current = null
    if (pollRef.current) { window.clearInterval(pollRef.current); pollRef.current = null }
  }

  useEffect(() => {
    if (!oauthModal) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') cancelOAuth() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [oauthModal])

  /** Open an OAuth URL safely in the system browser (desktop app / phone) or centered popup (web), never hijacking the app window. */
  const openExternalOAuth = async (url: string) => {
    const isDesktopShell = typeof window !== 'undefined' && Boolean((window as any).__TAURI__ || (window as any).__TAURI_INTERNALS__ || (window as any).desktop)
    if (isDesktopShell && !standalone) {
      try {
        await post('/api/plugins/oauth/open-browser', { url })
        return null
      } catch {}
    }
    if (isNative) {
      window.open(url, '_system', 'noopener,noreferrer')
      return null
    }
    return openCenteredPopup(url)
  }

  /** Launch 1-click browser OAuth popup and auto-refresh on completion, with a clean Cancel modal. */
  const launchOAuth = async (targetId: string, useCloudGoogleFallback = false) => {
    setBusyId(`oauth:${targetId}`)
    try {
      let authUrl = ''
      if (useCloudGoogleFallback) {
        authUrl = cloudGooglePluginAuthUrl(targetId, window.location.origin)
      } else {
        const res = await post('/api/plugins/oauth/start', { id: targetId })
        authUrl = String(res?.auth_url || '')
      }
      if (!authUrl) throw new Error('Could not build authorization link.')
      const label = targetId === 'google_suite'
        ? 'Google Suite'
        : items.find((x) => x.id === targetId)?.name || targetId
      const pop = await openExternalOAuth(authUrl)
      popupRef.current = pop
      setWaitingOauth(targetId)
      setOauthModal({ targetId, title: label, url: authUrl })
      setOpenId('')
      if (pollRef.current) window.clearInterval(pollRef.current)
      pollRef.current = window.setInterval(async () => {
        if (pop && pop.closed) {
          cancelOAuth()
          load()
          return
        }
        // When opened in external system browser (desktop app or phone), auto-detect connection completion
        if (!pop) {
          try {
            const r = await api<{ plugins?: PluginItem[]; connectors?: PluginItem[] }>('/api/plugins')
            const list = r.plugins || r.connectors || []
            const connectedNow = targetId === 'google_suite'
              ? list.some((x) => (x.id === 'gmail' || x.id === 'google_calendar' || x.id === 'google_drive') && x.connected)
              : list.some((x) => x.id === targetId && x.connected)
            if (connectedNow) {
              setItems(list)
              cancelOAuth()
              toast(`${label} connected!`)
              say(`${label} connected`)
            }
          } catch {}
        }
      }, 1500)
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  /** Smart 1-click Connect handler: runs automatically whenever possible! */
  const smartConnect = async (p: PluginItem) => {
    // 1. Direct 1-click OAuth 2.0 + PKCE (if provider OAuth app is configured)
    if (p.oauth_ready) {
      await launchOAuth(p.id, false)
      return
    }
    // 1b. Google plugins (Gmail, Calendar, Drive): instant 1-click OAuth even before local OAuth App setup
    if (p.oauth_provider === 'google') {
      await launchOAuth(p.id, true)
      return
    }
    // 2. Telegram 1-click auto-import from existing Tasks Telegram bot
    if (p.id === 'telegram_bot' && p.auto_import_hint) {
      setBusyId(p.id)
      try {
        const r = await post('/api/plugins/auto-connect', { id: 'telegram_bot' })
        setItems(r.plugins || r.connectors || [])
        toast(`Auto-connected Telegram (${p.auto_import_hint})`)
        say('Telegram connected')
      } catch (e: any) {
        toast(String(e?.message || e), false)
      } finally {
        setBusyId('')
      }
      return
    }
    // 3. Otherwise open crisp inline drawer (OAuth 1-time setup or quick token)
    const nextOpen = openId === p.id ? '' : p.id
    setOpenId(nextOpen)
    setDrawerTab(p.oauth_provider && isAdmin ? 'oauth' : 'token')
    setTok('')
    setHint('')
  }

  const saveOAuthAppAndConnect = async (provider: string, targetPlugin?: string) => {
    const d = oauthDrafts[provider] || { cid: '', sec: '' }
    if (d.cid.trim().length < 6) {
      toast('Enter a valid OAuth Client ID.', false)
      return
    }
    setBusyId(`app:${provider}`)
    try {
      const r = await post('/api/plugins/oauth/apps', {
        provider,
        client_id: d.cid.trim(),
        client_secret: d.sec.trim(),
      })
      if (Array.isArray(r.apps)) setOauthApps(r.apps)
      if (Array.isArray(r.plugins)) setItems(r.plugins)
      setOauthDrafts((prev) => ({ ...prev, [provider]: { cid: '', sec: '' } }))
      toast('1-Click OAuth saved securely')
      if (targetPlugin) {
        await launchOAuth(targetPlugin, false)
      }
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  const connectOne = async (id: string) => {
    if (!tok.trim() || busyId) return
    setBusyId(id)
    try {
      const r = await post('/api/plugins/connect', { id, token: tok.trim(), account_hint: hint.trim() })
      setItems(r.plugins || r.connectors || [])
      setOpenId(''); setTok(''); setHint('')
      toast('Plugin connected securely')
      say('Plugin connected')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  const testOne = async (id: string) => {
    setBusyId(`test:${id}`)
    try {
      const r = await post('/api/plugins/test', { id })
      toast(String(r?.detail || (r?.ok ? 'Connected' : 'Check failed')), Boolean(r?.ok))
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  const previewOne = async (p: PluginItem) => {
    if (!p.preview_action) return
    if (preview[p.id] && !preview[p.id].loading) {
      setPreview((prev) => { const n = { ...prev }; delete n[p.id]; return n })
      return
    }
    setPreview((prev) => ({ ...prev, [p.id]: { loading: true } }))
    try {
      const r = await post('/api/plugins/action', { id: p.id, action: p.preview_action, params: {} })
      setPreview((prev) => ({ ...prev, [p.id]: { rows: renderPreviewSummary(r), count: r?.count ?? 0 } }))
    } catch (e: any) {
      setPreview((prev) => ({ ...prev, [p.id]: { error: String(e?.message || e) } }))
    }
  }

  const disconnectOne = async (id: string) => {
    setBusyId(`disc:${id}`)
    try {
      const r = await post('/api/plugins/disconnect', { id })
      setItems(r.plugins || r.connectors || [])
      setPreview((prev) => { const n = { ...prev }; delete n[id]; return n })
      toast('Plugin disconnected')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-8 justify-center text-[13px] text-[var(--text-3)]">
        <Loader2 size={15} className="animate-spin" />Loading plugins…
      </div>
    )
  }

  const redirectUri = googleApp?.redirect_uri || `${window.location.origin}/api/plugins/oauth/callback`

  return (
    <div className="space-y-5">
      {/* Hero Banner — 1-Click Automatic Google Workspace Connect */}
      <div className="stg-hero-card p-4 sm:p-5 space-y-3.5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3 min-w-0 flex-1">
            <div className="w-11 h-11 rounded-2xl bg-[var(--surface-solid)] border border-[var(--border-1)] grid place-items-center shadow-sm shrink-0">
              <PluginLogo id="google_suite" size={24} />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-[15px] font-semibold text-[var(--text-1)] tracking-tight">Live App Plugins</h3>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[#2f7cf6]/12 text-[#2f7cf6]">
                  <Sparkles size={11} />{connectedCount} / {items.length} Connected
                </span>
              </div>
              <p className="text-[12.5px] text-[var(--text-2)] mt-0.5 leading-relaxed">
                Sign in with one click to give Chat, Autopilot, Daily Briefing, and Screen Pilot live access to Gmail, Calendar, Drive, GitHub, Notion, Slack, and Telegram.
              </p>
            </div>
          </div>
          {!standalone && (
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                disabled={busyId === 'oauth:google_suite'}
                onClick={() => launchOAuth('google_suite', !googleApp?.configured)}
                className="btn btn-primary !h-9 !px-3.5 text-[12.5px]"
              >
                {busyId === 'oauth:google_suite' || waitingOauth === 'google_suite'
                  ? <Loader2 size={14} className="animate-spin" />
                  : <Zap size={14} />}
                <span>
                  {waitingOauth === 'google_suite'
                    ? 'Waiting for Google…'
                    : googleConnected === 3
                      ? 'Reconnect Google Suite'
                      : '1-Click Connect Google'}
                </span>
              </button>
              {isAdmin && (
                <button
                  type="button"
                  onClick={() => setShowOauthSetup((v) => !v)}
                  className="btn !h-9 !px-3 text-[12px]"
                  title="Configure OAuth Client IDs once for permanent 1-click sign-in across all plugins"
                >
                  <Settings2 size={13} /><span>OAuth Apps</span>
                </button>
              )}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11.5px] text-[var(--text-3)]">
          <span className="inline-flex items-center gap-1.5"><ShieldCheck size={13} className="text-emerald-500" />PKCE OAuth 2.0 + encrypted refresh tokens</span>
          <span className="inline-flex items-center gap-1.5"><Check size={13} className="text-[#2f7cf6]" />Gmail is strictly draft-only (never auto-sends)</span>
        </div>
        {waitingOauth && (
          <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-[11.5px] text-[var(--text-2)] leading-relaxed">
            If Google shows <b className="text-[var(--text-1)]">“Google hasn’t verified this app”</b> while Google verification is pending, click <b className="text-[var(--text-1)]">Advanced → Continue</b> to finish connecting, or add your own verified Client ID under <b className="text-[var(--text-1)]">OAuth Apps</b>.
          </div>
        )}

        {/* Admin One-Time OAuth App Setup Drawer */}
        {showOauthSetup && isAdmin && !standalone && (
          <div className="rounded-xl border border-[#2f7cf6]/30 bg-[var(--surface-solid)] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-[13px] font-semibold text-[var(--text-1)]">1-Click OAuth App Setup (Set Once, Works Forever)</div>
                <p className="text-[11.5px] text-[var(--text-3)] mt-0.5">
                  Register a free OAuth App once so clicking <b>Connect</b> on any plugin signs in automatically and auto-refreshes tokens permanently.
                </p>
              </div>
              <button type="button" className="stg-close !w-7 !h-7" onClick={() => setShowOauthSetup(false)} aria-label="Close OAuth setup">
                <X size={14} />
              </button>
            </div>

            <div className="rounded-lg border border-[var(--border-1)] bg-[var(--surface-2)] px-3 py-2 flex flex-wrap items-center gap-2 text-[11.5px]">
              <span className="text-[var(--text-3)] font-medium">Redirect URI:</span>
              <code className="font-mono text-[var(--text-1)] select-all flex-1 min-w-0 truncate">{redirectUri}</code>
              <button
                type="button"
                className="btn !h-7 !px-2.5 text-[11px] shrink-0"
                onClick={() => { navigator.clipboard.writeText(redirectUri); toast('Redirect URI copied') }}
              >
                <Copy size={11} />Copy
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {oauthApps.map((app) => {
                const draft = oauthDrafts[app.id] || { cid: '', sec: '' }
                return (
                  <div key={app.id} className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-1)] p-3 space-y-2">
                    <div className="flex items-center gap-2">
                      <PluginLogo id={app.id === 'google' ? 'google_suite' : app.id} size={18} />
                      <span className="text-[12.5px] font-semibold text-[var(--text-1)] flex-1">{app.name}</span>
                      {app.configured ? (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/15 text-emerald-600 dark:text-emerald-300">1-Click Ready</span>
                      ) : (
                        <a href={app.console_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2f7cf6] hover:underline">
                          Create App <ExternalLink size={10} />
                        </a>
                      )}
                    </div>
                    <input
                      className="field !min-h-8 !h-8 font-mono !text-[11.5px]"
                      placeholder={app.configured ? `Saved (${app.client_id_hint}) — paste to replace` : 'Client ID'}
                      value={draft.cid}
                      onChange={(e) => setOauthDrafts((p) => ({ ...p, [app.id]: { ...draft, cid: e.target.value } }))}
                    />
                    <input
                      type="password"
                      className="field !min-h-8 !h-8 font-mono !text-[11.5px]"
                      placeholder={app.id === 'google' ? 'Client Secret (optional for Desktop PKCE)' : 'Client Secret (stored encrypted)'}
                      value={draft.sec}
                      autoComplete="off"
                      onChange={(e) => setOauthDrafts((p) => ({ ...p, [app.id]: { ...draft, sec: e.target.value } }))}
                    />
                    <div className="flex items-center justify-between gap-2">
                      {app.configured ? (
                        <button
                          type="button"
                          className="text-[11px] text-rose-500 hover:underline"
                          onClick={async () => {
                            const r = await api(`/api/plugins/oauth/apps/${app.id}`, { method: 'DELETE' })
                            if (Array.isArray(r.apps)) setOauthApps(r.apps)
                            if (Array.isArray(r.plugins)) setItems(r.plugins)
                            toast(`${app.name} OAuth app cleared`)
                          }}
                        >
                          Remove
                        </button>
                      ) : <span />}
                      <button
                        type="button"
                        className="btn btn-primary !h-7 !px-3 text-[11.5px]"
                        disabled={busyId === `app:${app.id}` || draft.cid.trim().length < 6}
                        onClick={() => saveOAuthAppAndConnect(app.id)}
                      >
                        {busyId === `app:${app.id}` ? <Loader2 size={11} className="animate-spin" /> : <Check size={11} />}Save
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </div>

      {/* Category Filter + Search */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap items-center gap-1.5 flex-1 min-w-[200px]">
          {CATS.map((c) => {
            const active = cat === c.id
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => setCat(c.id)}
                className={`h-8 px-3 rounded-full text-[12px] font-medium border transition-colors ${
                  active
                    ? 'border-[#2f7cf6] bg-[#2f7cf6]/12 text-[#2f7cf6]'
                    : 'border-[var(--border-1)] bg-[var(--surface-1)] text-[var(--text-2)] hover:border-[var(--border-2)] hover:text-[var(--text-1)]'
                }`}
              >
                {c.label}
              </button>
            )
          })}
        </div>
        <div className="relative w-full sm:w-52">
          <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-3)] pointer-events-none" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter plugins…"
            className="field !min-h-8 !h-8 !pl-8 !pr-3 !text-[12.5px]"
          />
        </div>
      </div>

      {standalone && (
        <div className="stg-card p-3.5 text-[12.5px] text-[var(--text-2)] flex items-center gap-2.5">
          <Plug size={15} className="text-[#2f7cf6] shrink-0" />
          <span>Live server-side plugins run on your paired FULATO PC engine. Connect to your PC to authorize and run Gmail, Calendar, Drive, GitHub, Notion, Slack, and Telegram actions.</span>
        </div>
      )}

      {/* 2-Column Bento Plugin Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {filtered.map((p) => {
          const isOpen = openId === p.id
          const pv = preview[p.id]
          const isWaiting = waitingOauth === p.id || busyId === `oauth:${p.id}`
          const provMeta = p.oauth_provider ? appByProvider[p.oauth_provider] : undefined
          const provDraft = p.oauth_provider ? (oauthDrafts[p.oauth_provider] || { cid: '', sec: '' }) : { cid: '', sec: '' }

          const connectBtnLabel = isWaiting
            ? 'Authorizing…'
            : p.oauth_ready
              ? '1-Click Connect'
              : p.id === 'telegram_bot' && p.auto_import_hint
                ? `Auto-Connect (${p.auto_import_hint})`
                : isOpen
                  ? 'Close'
                  : 'Connect'

          return (
            <article
              key={p.id}
              className={`stg-card p-4 flex flex-col justify-between gap-3 transition-all ${
                p.connected ? 'border-emerald-500/35' : 'hover:border-[var(--border-2)]'
              }`}
            >
              <div className="space-y-2.5">
                <div className="flex items-start gap-3">
                  <div className="w-10 h-10 rounded-xl bg-[var(--surface-2)] border border-[var(--border-1)] grid place-items-center shrink-0">
                    <PluginLogo id={p.id} size={22} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h4 className="text-[14px] font-semibold text-[var(--text-1)] leading-tight">{p.name}</h4>
                      {p.connected ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-emerald-500/15 text-emerald-600 dark:text-emerald-300">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />Connected
                        </span>
                      ) : p.oauth_ready ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-[#2f7cf6]/12 text-[#2f7cf6]">
                          <Zap size={9} />Auto OAuth
                        </span>
                      ) : (
                        <span className="stg-badge !text-[10.5px]">{p.access_badge || 'Plugin'}</span>
                      )}
                    </div>
                    <div className="text-[11.5px] text-[var(--text-3)] mt-0.5 truncate">
                      {p.connected && p.account_hint ? p.account_hint : (p.tagline || '')}
                      {p.connected && p.has_refresh ? ' · Auto-refresh on' : ''}
                    </div>
                  </div>
                </div>

                <p className="text-[12.5px] text-[var(--text-2)] leading-relaxed">{p.description}</p>

                {!!p.actions?.length && (
                  <div className="flex flex-wrap gap-1.5">
                    {p.actions.map((act) => (
                      <span
                        key={act}
                        className="px-2 py-0.5 rounded-md text-[10.5px] font-medium bg-[var(--surface-2)] text-[var(--text-2)] border border-[var(--border-1)]"
                      >
                        {ACTION_LABELS[act] || act}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {/* Inline Connect Drawer (shown only when 1-click OAuth isn't already pre-configured) */}
              {isOpen && !p.connected && (
                <div className="rounded-xl border border-[#2f7cf6]/30 bg-[var(--surface-2)] p-3 space-y-2.5">
                  {p.category === 'google' && (
                    <button
                      type="button"
                      className="btn btn-primary w-full !h-9 text-[12px]"
                      onClick={() => launchOAuth(p.id, true)}
                    >
                      <Zap size={13} />Continue with Google (1-Click)
                    </button>
                  )}

                  {p.oauth_provider && isAdmin && (
                    <div className="flex gap-1 rounded-lg bg-[var(--surface-solid)] p-1 border border-[var(--border-1)] text-[11px]">
                      <button
                        type="button"
                        onClick={() => setDrawerTab('oauth')}
                        className={`flex-1 h-7 rounded-md font-medium transition ${drawerTab === 'oauth' ? 'bg-[#2f7cf6] text-white' : 'text-[var(--text-2)]'}`}
                      >
                        1-Click OAuth Setup
                      </button>
                      <button
                        type="button"
                        onClick={() => setDrawerTab('token')}
                        className={`flex-1 h-7 rounded-md font-medium transition ${drawerTab === 'token' ? 'bg-[#2f7cf6] text-white' : 'text-[var(--text-2)]'}`}
                      >
                        Direct Token
                      </button>
                    </div>
                  )}

                  {drawerTab === 'oauth' && p.oauth_provider && isAdmin ? (
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2 text-[11px]">
                        <span className="text-[var(--text-3)]">Set once → automatic connect forever</span>
                        {provMeta?.console_url && (
                          <a href={provMeta.console_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-[#2f7cf6] hover:underline">
                            Create OAuth App <ExternalLink size={10} />
                          </a>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5 rounded-lg bg-[var(--surface-solid)] border border-[var(--border-1)] px-2 py-1 text-[10.5px]">
                        <code className="font-mono text-[var(--text-2)] truncate flex-1">{provMeta?.redirect_uri || redirectUri}</code>
                        <button type="button" className="text-[#2f7cf6] font-medium shrink-0" onClick={() => { navigator.clipboard.writeText(provMeta?.redirect_uri || redirectUri); toast('Redirect URI copied') }}>Copy</button>
                      </div>
                      <input
                        className="field !min-h-8 !h-8 font-mono !text-[11.5px]"
                        placeholder="OAuth Client ID"
                        value={provDraft.cid}
                        onChange={(e) => setOauthDrafts((prev) => ({ ...prev, [p.oauth_provider!]: { ...provDraft, cid: e.target.value } }))}
                      />
                      <input
                        type="password"
                        className="field !min-h-8 !h-8 font-mono !text-[11.5px]"
                        placeholder={p.oauth_provider === 'google' ? 'Client Secret (optional for Desktop PKCE)' : 'OAuth Client Secret'}
                        value={provDraft.sec}
                        autoComplete="off"
                        onChange={(e) => setOauthDrafts((prev) => ({ ...prev, [p.oauth_provider!]: { ...provDraft, sec: e.target.value } }))}
                      />
                      <div className="flex items-center justify-end gap-1.5">
                        <button type="button" className="btn !h-8 !px-2.5 text-xs" onClick={() => setOpenId('')}>Cancel</button>
                        <button
                          type="button"
                          className="btn btn-primary !h-8 !px-3 text-xs"
                          disabled={busyId === `app:${p.oauth_provider}` || provDraft.cid.trim().length < 6}
                          onClick={() => saveOAuthAppAndConnect(p.oauth_provider!, p.id)}
                        >
                          {busyId === `app:${p.oauth_provider}` ? <Loader2 size={12} className="animate-spin" /> : <Zap size={12} />}
                          Save &amp; Connect
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11.5px] font-medium text-[var(--text-1)] flex items-center gap-1.5">
                          <KeyRound size={12} className="text-[#2f7cf6]" />Paste {p.name} token
                        </span>
                        {p.setup_url && (
                          <a href={p.setup_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2f7cf6] hover:underline">
                            Get token <ExternalLink size={10} />
                          </a>
                        )}
                      </div>
                      <input
                        type="password"
                        className="field !min-h-8 !h-8 font-mono !text-[12px]"
                        placeholder={p.token_hint || 'Paste OAuth / API token'}
                        value={tok}
                        autoComplete="off"
                        onChange={(e) => setTok(e.target.value)}
                      />
                      <input
                        className="field !min-h-8 !h-8 !text-[12px]"
                        placeholder="Account label (optional)"
                        value={hint}
                        onChange={(e) => setHint(e.target.value)}
                      />
                      <div className="flex items-center justify-end gap-1.5">
                        <button type="button" className="btn !h-8 !px-2.5 text-xs" onClick={() => setOpenId('')}>Cancel</button>
                        <button
                          type="button"
                          className="btn btn-primary !h-8 !px-3 text-xs"
                          disabled={busyId === p.id || tok.trim().length < 6}
                          onClick={() => connectOne(p.id)}
                        >
                          {busyId === p.id ? <Loader2 size={12} className="animate-spin" /> : <Check size={12} />}Save
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Live Data Preview Drawer */}
              {pv && (
                <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-2.5 space-y-1.5">
                  <div className="flex items-center justify-between text-[11px] font-semibold text-[var(--text-2)]">
                    <span>Live Data Preview</span>
                    <button
                      type="button"
                      className="text-[var(--text-3)] hover:text-[var(--text-1)]"
                      onClick={() => setPreview((prev) => { const n = { ...prev }; delete n[p.id]; return n })}
                      aria-label="Close preview"
                    >
                      <X size={12} />
                    </button>
                  </div>
                  {pv.loading ? (
                    <div className="flex items-center gap-1.5 text-[11.5px] text-[var(--text-3)] py-1">
                      <Loader2 size={12} className="animate-spin" />Fetching live data…
                    </div>
                  ) : pv.error ? (
                    <div className="text-[11.5px] text-rose-500 dark:text-rose-300">{pv.error}</div>
                  ) : !pv.rows?.length ? (
                    <div className="text-[11.5px] text-[var(--text-3)]">Connected — no recent items returned.</div>
                  ) : (
                    <ul className="divide-y divide-[var(--border-1)]">
                      {pv.rows.map((r, i) => (
                        <li key={i} className="py-1.5 first:pt-0.5 last:pb-0">
                          <div className="flex items-center gap-1.5">
                            <span className="text-[12px] font-medium text-[var(--text-1)] truncate flex-1">{r.title}</span>
                            {r.badge && <span className="stg-badge !text-[10px] shrink-0">{r.badge}</span>}
                          </div>
                          {r.sub && <div className="text-[11px] text-[var(--text-3)] truncate">{r.sub}</div>}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}

              {/* Footer Actions */}
              {!standalone && (
                <div className="flex items-center gap-1.5 pt-2.5 border-t border-[var(--border-1)]">
                  {p.connected ? (
                    <>
                      {p.preview_action && (
                        <button type="button" className="btn !h-8 !px-2.5 text-[11.5px]" onClick={() => previewOne(p)}>
                          <Eye size={12} />{pv ? 'Hide' : 'Live Data'}
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn !h-8 !px-2.5 text-[11.5px]"
                        disabled={busyId === `test:${p.id}`}
                        onClick={() => testOne(p.id)}
                      >
                        {busyId === `test:${p.id}` ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}Test
                      </button>
                      <button
                        type="button"
                        className="ml-auto inline-flex items-center gap-1 h-8 px-2.5 rounded-lg text-[11.5px] font-medium text-[var(--text-3)] hover:text-rose-500 hover:bg-rose-500/10 transition-colors"
                        disabled={busyId === `disc:${p.id}`}
                        onClick={() => disconnectOne(p.id)}
                      >
                        <Unlink size={12} />Disconnect
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        className="btn btn-primary !h-8 !px-3.5 text-[12px]"
                        disabled={isWaiting || busyId === p.id}
                        onClick={() => smartConnect(p)}
                      >
                        {isWaiting || busyId === p.id ? <Loader2 size={12} className="animate-spin" /> : (p.oauth_ready || p.auto_import_hint ? <Zap size={12} /> : <Plug size={12} />)}
                        <span>{connectBtnLabel}</span>
                      </button>
                      {p.setup_url && (
                        <a
                          href={p.setup_url}
                          target="_blank"
                          rel="noreferrer"
                          className="ml-auto inline-flex items-center gap-1 text-[11.5px] font-medium text-[var(--text-3)] hover:text-[#2f7cf6]"
                        >
                          Setup guide <ExternalLink size={11} />
                        </a>
                      )}
                    </>
                  )}
                </div>
              )}
            </article>
          )
        })}
      </div>

      {/* Optional MCP Servers section for PC Admin */}
      {mcpSlot && <div className="pt-2">{mcpSlot}</div>}

      {/* Clean OAuth Connecting Popup Modal with Cancel (never traps desktop or mobile users) */}
      {oauthModal && (
        <div className="fixed inset-0 z-[95] bg-black/60 backdrop-blur-sm grid place-items-center p-4" onClick={cancelOAuth}>
          <div
            role="dialog"
            aria-label={`Connect ${oauthModal.title}`}
            onClick={(e) => e.stopPropagation()}
            className="surface-solid w-full max-w-[400px] rounded-2xl border border-[var(--border-2)] shadow-2xl p-5 space-y-4"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-11 h-11 rounded-2xl bg-[var(--surface-2)] border border-[var(--border-1)] grid place-items-center shrink-0">
                  <PluginLogo id={oauthModal.targetId} size={24} />
                </div>
                <div className="min-w-0">
                  <div className="text-[15px] font-semibold text-[var(--text-1)] truncate">Connect {oauthModal.title}</div>
                  <div className="text-[12px] text-[var(--text-3)]">Finish sign-in in your browser</div>
                </div>
              </div>
              <button
                type="button"
                onClick={cancelOAuth}
                aria-label="Cancel connection"
                className="w-8 h-8 rounded-lg grid place-items-center text-[var(--text-3)] hover:text-[var(--text-1)] hover:bg-[var(--surface-2)] shrink-0"
              >
                <X size={16} />
              </button>
            </div>

            <div className="rounded-xl bg-[var(--surface-2)] border border-[var(--border-1)] px-3.5 py-3 flex items-center gap-3">
              <Loader2 size={17} className="animate-spin text-[#2f7cf6] shrink-0" />
              <div className="text-[12.5px] text-[var(--text-2)] leading-relaxed">
                Sign in on the browser window that just opened. This dialog closes automatically once connected.
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => { void openExternalOAuth(oauthModal.url) }}
                className="btn !h-9 !px-3 text-[12.5px]"
              >
                <ExternalLink size={13} /><span>Open browser again</span>
              </button>
              <button
                type="button"
                onClick={cancelOAuth}
                className="btn !h-9 !px-4 text-[12.5px] text-rose-500 hover:bg-rose-500/10 border-rose-500/25"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
