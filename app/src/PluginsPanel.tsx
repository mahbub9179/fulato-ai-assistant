/** Live App Plugins Hub (Google Workspace, GitHub, Notion, Slack, Telegram) + MCP integration. */
import { useEffect, useMemo, useState } from 'react'
import { Check, ExternalLink, Eye, KeyRound, Loader2, Plug, RefreshCw, Search, ShieldCheck, Sparkles, Unlink, X } from 'lucide-react'
import { api, isStandaloneConn, post, toast, useStore } from './api'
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
  const standalone = isStandaloneConn(conn)
  const [items, setItems] = useState<PluginItem[]>([])
  const [loading, setLoading] = useState(true)
  const [cat, setCat] = useState<(typeof CATS)[number]['id']>('all')
  const [query, setQuery] = useState('')
  const [suiteOpen, setSuiteOpen] = useState(false)
  const [suiteTok, setSuiteTok] = useState('')
  const [suiteHint, setSuiteHint] = useState('')
  const [openId, setOpenId] = useState('')
  const [tok, setTok] = useState('')
  const [hint, setHint] = useState('')
  const [busyId, setBusyId] = useState('')
  const [preview, setPreview] = useState<Record<string, { loading?: boolean; error?: string; rows?: { title: string; sub?: string; badge?: string }[]; count?: number }>>({})

  const load = async () => {
    try {
      const r = await api<{ plugins?: PluginItem[]; connectors?: PluginItem[] }>('/api/plugins')
      setItems(r.plugins || r.connectors || [])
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

  useEffect(() => { load() }, [])

  const connectedCount = items.filter((i) => i.connected).length
  const googleConnected = items.filter((i) => i.category === 'google' && i.connected).length

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return items.filter((p) => {
      if (cat !== 'all' && p.category !== cat) return false
      if (!q) return true
      return `${p.name} ${p.tagline || ''} ${p.description} ${(p.actions || []).join(' ')}`.toLowerCase().includes(q)
    })
  }, [items, cat, query])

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

  const connectGoogleSuite = async () => {
    if (suiteTok.trim().length < 10 || busyId) return
    setBusyId('google_suite')
    try {
      const r = await post('/api/plugins/google-suite', { token: suiteTok.trim(), account_hint: suiteHint.trim() })
      setItems(r.plugins || r.connectors || [])
      setSuiteOpen(false); setSuiteTok(''); setSuiteHint('')
      toast('Google Workspace connected (Gmail, Calendar & Drive)')
      say('Google Workspace connected')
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

  return (
    <div className="space-y-5">
      {/* Hero Banner — Google Workspace 1-Click Suite */}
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
                Give Chat, Autopilot, Daily Briefing, and Screen Pilot live access to your Gmail, Google Calendar, Google Drive, GitHub, Notion, Slack, and Telegram.
              </p>
            </div>
          </div>
          {!standalone && (
            <button
              type="button"
              onClick={() => setSuiteOpen((v) => !v)}
              className="btn btn-primary !h-9 !px-3.5 text-[12.5px] shrink-0"
            >
              <Plug size={14} />
              <span>{googleConnected === 3 ? 'Update Google Suite' : 'Connect Google Suite'}</span>
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11.5px] text-[var(--text-3)]">
          <span className="inline-flex items-center gap-1.5"><ShieldCheck size={13} className="text-emerald-500" />Tokens sealed privately per account</span>
          <span className="inline-flex items-center gap-1.5"><Check size={13} className="text-[#2f7cf6]" />Gmail is strictly draft-only (never auto-sends)</span>
        </div>

        {suiteOpen && !standalone && (
          <div className="rounded-xl border border-[#2f7cf6]/30 bg-[var(--surface-solid)] p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <div className="text-[12.5px] font-semibold text-[var(--text-1)]">Connect Gmail + Calendar + Drive together</div>
              <a
                href="https://developers.google.com/oauthplayground"
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#2f7cf6] hover:underline"
              >
                Open Google OAuth Playground <ExternalLink size={11} />
              </a>
            </div>
            <p className="text-[11.5px] text-[var(--text-3)] leading-relaxed">
              Authorize scopes <code className="text-[11px]">gmail.readonly</code>, <code className="text-[11px]">gmail.compose</code>, <code className="text-[11px]">calendar.events</code>, and <code className="text-[11px]">drive.readonly</code>, then paste your Google access token once below.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-[1fr_170px] gap-2">
              <input
                type="password"
                className="field font-mono text-[12px]"
                placeholder="Google OAuth access token (ya29....)"
                value={suiteTok}
                autoComplete="off"
                onChange={(e) => setSuiteTok(e.target.value)}
              />
              <input
                className="field text-[12.5px]"
                placeholder="Email label (optional)"
                value={suiteHint}
                onChange={(e) => setSuiteHint(e.target.value)}
              />
            </div>
            <div className="flex items-center justify-end gap-2">
              <button type="button" className="btn !h-8 !px-3 text-xs" onClick={() => setSuiteOpen(false)}>Cancel</button>
              <button
                type="button"
                className="btn btn-primary !h-8 !px-3.5 text-xs"
                disabled={busyId === 'google_suite' || suiteTok.trim().length < 10}
                onClick={connectGoogleSuite}
              >
                {busyId === 'google_suite' ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
                <span>Connect All 3 Google Apps</span>
              </button>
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
                      ) : (
                        <span className="stg-badge !text-[10.5px]">{p.access_badge || 'Plugin'}</span>
                      )}
                    </div>
                    <div className="text-[11.5px] text-[var(--text-3)] mt-0.5 truncate">
                      {p.connected && p.account_hint ? p.account_hint : (p.tagline || '')}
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

              {/* Inline Connect Drawer */}
              {isOpen && !p.connected && (
                <div className="rounded-xl border border-[#2f7cf6]/30 bg-[var(--surface-2)] p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11.5px] font-medium text-[var(--text-1)] flex items-center gap-1.5">
                      <KeyRound size={12} className="text-[#2f7cf6]" />Authorize {p.name}
                    </span>
                    {p.setup_url && (
                      <a
                        href={p.setup_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2f7cf6] hover:underline"
                      >
                        Get token <ExternalLink size={10} />
                      </a>
                    )}
                  </div>
                  <input
                    type="password"
                    className="field !min-h-9 !h-9 font-mono !text-[12px]"
                    placeholder={p.token_hint || 'Paste OAuth / API token'}
                    value={tok}
                    autoComplete="off"
                    onChange={(e) => setTok(e.target.value)}
                  />
                  <input
                    className="field !min-h-9 !h-9 !text-[12px]"
                    placeholder="Account label (optional, e.g. Work)"
                    value={hint}
                    onChange={(e) => setHint(e.target.value)}
                  />
                  <div className="flex items-center justify-end gap-1.5 pt-0.5">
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
                        <button
                          type="button"
                          className="btn !h-8 !px-2.5 text-[11.5px]"
                          onClick={() => previewOne(p)}
                        >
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
                        onClick={() => { setOpenId(isOpen ? '' : p.id); setTok(''); setHint('') }}
                      >
                        <Plug size={12} />{isOpen ? 'Close' : 'Connect'}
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
    </div>
  )
}
