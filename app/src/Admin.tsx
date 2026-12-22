import { AnimatePresence, motion } from 'framer-motion'
import {
  Activity, Ban, Camera, Check, Crown, KeyRound, LayoutDashboard, Loader2, LogIn, Plus, RotateCcw, Save, Search,
  ShieldCheck, Trash2, UserPlus, Users, Wand2, X, Package, Smartphone, OctagonX,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api, photoUrl, post, toast, useStore, type Task } from './api'
import CatalogTab from './Catalog'

type AUser = {
  id: string; first: string; last: string; email: string; role: 'admin' | 'user'; disabled: boolean; created: number
  last_seen: number; logins: number; commands: number; provider: string; online?: boolean
}
type Dash = {
  users: number; admins: number; disabled: number; online: number; active_today: number; active_week: number; new_week: number
  commands_today: number; commands_total: number; chart: { day: string; n: number }[]; recent: AUser[]
}

const TABS = [
  { id: 'dash', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'users', label: 'Users', icon: Users },
  { id: 'content', label: 'Content', icon: Wand2 },
  { id: 'signin', label: 'Sign-in', icon: LogIn },
  { id: 'catalog', label: 'Catalog', icon: Package },
  { id: 'devices', label: 'Devices', icon: Smartphone },
] as const

const ago = (t: number) => {
  if (!t) return 'never'
  const s = Date.now() / 1000 - t
  if (s < 90) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} d ago`
}
const err = (e: any) => toast(String(e?.message || e), false)

/** The admin panel: who uses the app, accounts, and everything the app shows (live). */
export default function AdminPanel({ onClose }: { onClose: () => void }) {
  const [tab, setTab] = useState<(typeof TABS)[number]['id']>('dash')
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [])
  return (
    <motion.div className="fixed inset-0 z-50 bg-[#050912]/97 backdrop-blur-xl flex flex-col pt-safe pb-safe"
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <header className="flex items-center gap-3 px-4 sm:px-6 h-14 border-b border-[var(--color-line)] shrink-0">
        <ShieldCheck size={19} className="text-emerald-400 shrink-0" />
        <span className="font-semibold text-white">Admin</span>
        <nav className="hidden sm:flex items-center gap-1 lg:ml-4 min-w-0 overflow-x-auto no-scrollbar p-0.5">
          {TABS.map((t) => (
            <button key={t.id} onClick={() => setTab(t.id)}
              className={`flex items-center gap-2 px-2.5 lg:px-3.5 h-9 rounded-lg text-sm whitespace-nowrap shrink-0 transition ${tab === t.id ? 'bg-[#2f8cff]/15 !text-[var(--text-1)] ring-1 ring-[#2f8cff]/50' : 'text-slate-400 hover:text-white hover:bg-white/5'}`}>
              <t.icon size={15} className="hidden lg:block" />{t.label}
            </button>
          ))}
        </nav>
        <div className="flex-1" />
        <button className="p-2 rounded-lg hover:bg-white/5 text-slate-300 shrink-0" onClick={onClose} title="Close (Esc)" aria-label="Close"><X size={19} /></button>
      </header>
      <nav className="sm:hidden grid grid-cols-3 gap-1 p-2 border-b border-[var(--color-line)]">
        {TABS.map((t) => (
          <button key={t.id} onClick={() => setTab(t.id)} className={`hud-btn !h-11 flex-col !gap-0.5 text-[11px] ${tab === t.id ? 'ok' : ''}`}><t.icon size={15} />{t.label}</button>
        ))}
      </nav>
      <div className="flex-1 overflow-y-auto scroll-thin">
        <div className="max-w-6xl mx-auto p-4 sm:p-6">
          {tab === 'dash' && <Dashboard onUsers={() => setTab('users')} />}
          {tab === 'users' && <UsersTab />}
          {tab === 'content' && <ContentTab />}
          {tab === 'signin' && <SignInTab />}
          {tab === 'catalog' && <CatalogTab />}
          {tab === 'devices' && <DevicesTab />}
        </div>
      </div>
    </motion.div>
  )
}

// ── dashboard ────────────────────────────────────────────────────────────────
function Dashboard({ onUsers }: { onUsers: () => void }) {
  const tick = useStore((s) => s.usersTick)
  const [d, setD] = useState<Dash | null>(null)
  useEffect(() => {
    const load = () => api<Dash>('/api/admin/dashboard').then(setD).catch(err)
    load()
    const t = setInterval(load, 15000)
    return () => clearInterval(t)
  }, [tick])
  if (!d) return <Loading />
  const max = Math.max(1, ...d.chart.map((c) => c.n))
  const cards: [string, number, string, any][] = [
    ['Total users', d.users, '#4aa8ff', Users],
    ['Online now', d.online, '#34d399', Activity],
    ['Active today', d.active_today, '#a78bfa', Check],
    ['New this week', d.new_week, '#fb923c', UserPlus],
  ]
  return (
    <div className="grid gap-4 sm:gap-5">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        {cards.map(([label, n, color, Icon]) => (
          <div key={label} className="card p-4">
            <div className="flex items-center justify-between text-slate-400 text-[13px]">{label}<Icon size={16} style={{ color }} /></div>
            <div className="mt-2 text-3xl font-semibold text-white tabular-nums">{n}</div>
          </div>
        ))}
      </div>
      <div className="grid lg:grid-cols-[1.4fr_1fr] gap-4 sm:gap-5">
        <div className="card p-4 sm:p-5">
          <div className="flex items-baseline justify-between">
            <span className="text-white font-medium">Commands, last 14 days</span>
            <span className="text-xs text-slate-400">{d.commands_today} today · {d.commands_total} total</span>
          </div>
          <div className="mt-5 h-40 flex items-end gap-1.5">
            {d.chart.map((c) => (
              <div key={c.day} className="flex-1 flex flex-col items-center gap-1.5 min-w-0 group">
                <span className="text-[10px] text-slate-400 opacity-0 group-hover:opacity-100 tabular-nums">{c.n}</span>
                <div className="w-full rounded-t-md bg-gradient-to-t from-[#1d4ed8] to-[#38bdf8] transition-all" style={{ height: `${Math.max(3, (c.n / max) * 120)}px`, opacity: c.n ? 1 : 0.25 }} />
                <span className="text-[9px] text-slate-500 truncate w-full text-center">{c.day.slice(3)}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="card p-4 sm:p-5">
          <div className="flex items-center justify-between mb-3"><span className="text-white font-medium">Recently active</span>
            <button className="text-xs text-[#4aa8ff] hover:underline py-1.5" onClick={onUsers}>All users</button></div>
          <div className="grid gap-2.5">
            {d.recent.map((u) => <UserLine key={u.id} u={u} />)}
            {!d.recent.length && <p className="text-sm text-slate-500">No users yet.</p>}
          </div>
        </div>
      </div>
      <SystemCard />
      <p className="text-xs text-slate-500">
        These numbers are for this PC's server. Every PC that installs the app keeps its own accounts; one shared list of all customers needs an online server.
      </p>
    </div>
  )
}

type Sys = {
  hardware: { os: string; cpu: string; cores: number; threads: number; ram_gb: number; ram_free_gb: number; disk_free_gb: number
    acceleration: string; gpus: { name: string; vram_gb: number; free_gb: number; driver: string; cuda: boolean }[] }
  recommended: { model: string; runs_on: string; reason: string }; current: string; ollama: boolean
  catalog: { id: string; label: string; size_gb: number; installed: boolean; opt_in?: boolean }[]
}

/** This PC: real hardware and which local AI model fits it (from the engine, not made up). */
function SystemCard() {
  const [s, setS] = useState<Sys | null>(null)
  const [e, setE] = useState('')
  useEffect(() => { api<Sys>('/api/admin/system').then(setS).catch((x) => setE(String(x?.message || x))) }, [])
  if (e) return <div className="card p-4 text-sm text-rose-300">System info failed: {e}</div>
  if (!s) return <div className="card p-4 text-sm text-slate-500 flex items-center gap-2"><Loader2 size={14} className="animate-spin" />Reading this PC's hardware…</div>
  const h = s.hardware
  const row = (k: string, v: any) => <div className="flex justify-between gap-3 py-1 border-b border-white/5 last:border-0"><span className="text-slate-400">{k}</span><span className="text-slate-100 text-right">{v}</span></div>
  return (
    <div className="grid lg:grid-cols-2 gap-4 sm:gap-5">
      <div className="card p-4 sm:p-5 text-sm">
        <div className="text-white font-medium mb-2">This PC</div>
        {row('System', h.os)}
        {row('CPU', `${h.cpu} (${h.cores} cores / ${h.threads} threads)`)}
        {row('RAM', `${h.ram_gb} GB (${h.ram_free_gb} GB free)`)}
        {h.gpus.length ? h.gpus.map((g) => row('GPU', `${g.name}${g.vram_gb ? ` · ${g.vram_gb} GB VRAM (${g.free_gb} free)` : ''}${g.cuda ? ' · CUDA' : ''}`)) : row('GPU', 'none found')}
        {row('AI runs on', h.acceleration)}
        {row('Free disk', `${h.disk_free_gb} GB`)}
      </div>
      <div className="card p-4 sm:p-5 text-sm">
        <div className="text-white font-medium mb-2">Local AI model</div>
        {row('In use', s.current)}
        {row('Best fit for this PC', `${s.recommended.model} (${s.recommended.runs_on})`)}
        <p className="text-xs text-slate-500 mt-2">{s.recommended.reason}</p>
        {!s.ollama && <p className="text-xs text-amber-300 mt-2">Ollama is not answering, so installed models can't be listed.</p>}
        <div className="mt-3 grid gap-1">
          {s.catalog.map((m) => (
            <div key={m.id} className="flex items-center gap-2 text-xs">
              <span className={`w-1.5 h-1.5 rounded-full ${m.installed ? 'bg-emerald-400' : 'bg-slate-600'}`} />
              <span className={m.id === s.current ? 'text-white' : 'text-slate-400'}>{m.label}</span>
              <span className="text-slate-600 ml-auto tabular-nums">{m.size_gb} GB{m.installed ? ' · installed' : ''}</span>
            </div>
          ))}
        </div>
        <p className="text-[11px] text-slate-600 mt-2">Change the model in Settings → General. Install another one with: ollama pull &lt;name&gt;</p>
      </div>
    </div>
  )
}

function Initials({ u, size = 'w-9 h-9 text-xs' }: { u: AUser; size?: string }) {
  return (
    <span className={`relative ${size} rounded-full grid place-items-center font-semibold shrink-0 ${u.role === 'admin' ? 'bg-emerald-500/20 text-emerald-200' : 'bg-[#2f8cff]/20 text-sky-200'}`}>
      {(u.first[0] || '') + (u.last[0] || '')}
      {u.online && <span className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-emerald-400 ring-2 ring-[#0b1220]" />}
    </span>
  )
}

function UserLine({ u }: { u: AUser }) {
  return (
    <div className="flex items-center gap-3 min-w-0">
      <Initials u={u} />
      <div className="min-w-0 flex-1">
        <div className="text-sm text-white truncate">{u.first} {u.last}</div>
        <div className="text-[11px] text-slate-500 truncate">{u.email}</div>
      </div>
      <span className="text-[11px] text-slate-400 shrink-0">{u.online ? 'online' : ago(u.last_seen)}</span>
    </div>
  )
}

// ── users ────────────────────────────────────────────────────────────────────
function UsersTab() {
  const me = useStore((s) => s.user)
  const tick = useStore((s) => s.usersTick)
  const [list, setList] = useState<AUser[] | null>(null)
  const [q, setQ] = useState('')
  const [edit, setEdit] = useState<(Partial<AUser> & { password?: string }) | null>(null)
  const load = () => api('/api/admin/users').then((r) => setList(r.users)).catch(err)
  useEffect(() => { load() }, [tick])
  const shown = useMemo(() => (list || []).filter((u) => `${u.first} ${u.last} ${u.email}`.toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => Number(!!b.online) - Number(!!a.online) || b.last_seen - a.last_seen), [list, q])

  const change = async (u: AUser, body: object, ok: string) => {
    try { await post(`/api/admin/users/${u.id}`, body); toast(ok); load() } catch (e) { err(e) }
  }
  const remove = async (u: AUser) => {
    if (!confirm(`Delete ${u.first} ${u.last} (${u.email})? This can't be undone.`)) return
    try { await api(`/api/admin/users/${u.id}`, { method: 'DELETE' }); toast('Account deleted'); load() } catch (e) { err(e) }
  }
  const saveEdit = async () => {
    if (!edit) return
    try {
      if (edit.id) await post(`/api/admin/users/${edit.id}`, { first: edit.first, last: edit.last, email: edit.email, password: edit.password || undefined })
      else await post('/api/admin/users', edit)
      toast(edit.id ? 'Saved ✓' : 'Account created ✓'); setEdit(null); load()
    } catch (e) { err(e) }
  }
  if (!list) return <Loading />
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input className="field !pl-9" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <span className="text-sm text-slate-400">{list.length} accounts</span>
        <button className="btn btn-primary" onClick={() => setEdit({ first: '', last: '', email: '', password: '', role: 'user' })}><Plus size={15} />Add user</button>
      </div>

      <div className="card overflow-hidden">
        <div className="hidden md:grid grid-cols-[minmax(0,2fr)_90px_110px_80px_auto] gap-3 px-4 py-2.5 text-[11px] uppercase tracking-wider text-slate-500 border-b border-[var(--color-line)]">
          <span>User</span><span>Role</span><span>Last active</span><span>Commands</span><span className="text-right">Actions</span>
        </div>
        {shown.map((u) => (
          <div key={u.id} className={`grid md:grid-cols-[minmax(0,2fr)_90px_110px_80px_auto] gap-x-3 gap-y-2 items-center px-4 py-3 border-b border-[var(--color-line)] last:border-0 ${u.disabled ? 'opacity-55' : ''}`}>
            <div className="flex items-center gap-3 min-w-0">
              <Initials u={u} />
              <div className="min-w-0">
                <div className="text-sm text-white truncate">{u.first} {u.last} {u.id === me?.id && <span className="text-[11px] text-slate-500">(you)</span>}</div>
                <div className="text-[12px] text-slate-500 truncate">{u.email}{u.provider !== 'password' && ` · ${u.provider}`}{u.disabled && ' · turned off'}</div>
              </div>
            </div>
            <span className={`text-xs w-fit px-2 py-0.5 rounded-full ${u.role === 'admin' ? 'bg-emerald-400/15 text-emerald-200' : 'bg-white/5 text-slate-300'}`}>{u.role === 'admin' ? 'Admin' : 'Member'}</span>
            <span className="text-xs text-slate-400">{u.online ? <span className="text-emerald-300">online</span> : ago(u.last_seen)}</span>
            <span className="text-xs text-slate-400 tabular-nums">{u.commands || 0}</span>
            <div className="flex gap-1 md:justify-end">
              <IconBtn title="Edit / new password" onClick={() => setEdit({ ...u, password: '' })}><KeyRound size={15} /></IconBtn>
              {u.id !== me?.id && <>
                <IconBtn title={u.role === 'admin' ? 'Make member' : 'Make admin'} onClick={() => change(u, { role: u.role === 'admin' ? 'user' : 'admin' }, 'Role changed')}><Crown size={15} /></IconBtn>
                <IconBtn title={u.disabled ? 'Turn on' : 'Turn off (blocks sign-in)'} onClick={() => change(u, { disabled: !u.disabled }, u.disabled ? 'Account turned on' : 'Account turned off')}>
                  {u.disabled ? <RotateCcw size={15} /> : <Ban size={15} />}</IconBtn>
                <IconBtn title="Delete" danger onClick={() => remove(u)}><Trash2 size={15} /></IconBtn>
              </>}
            </div>
          </div>
        ))}
        {!shown.length && <p className="p-5 text-sm text-slate-500">No accounts match.</p>}
      </div>

      <AnimatePresence>
        {edit && (
          <motion.div className="fixed inset-0 z-[60] grid place-items-center bg-black/60 p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setEdit(null)}>
            <motion.div className="glass w-full max-w-md p-5 grid gap-3 !bg-[#0a1222]" initial={{ scale: 0.97 }} animate={{ scale: 1 }} onClick={(e) => e.stopPropagation()}>
              <div className="text-white font-medium">{edit.id ? 'Edit account' : 'Add an account'}</div>
              <div className="grid grid-cols-2 gap-2">
                <input className="field" placeholder="First name" value={edit.first || ''} onChange={(e) => setEdit({ ...edit, first: e.target.value })} />
                <input className="field" placeholder="Last name" value={edit.last || ''} onChange={(e) => setEdit({ ...edit, last: e.target.value })} />
              </div>
              <input className="field" type="email" placeholder="Email" value={edit.email || ''} onChange={(e) => setEdit({ ...edit, email: e.target.value })} />
              <input className="field" type="password" autoComplete="new-password" placeholder={edit.id ? 'New password (leave empty to keep)' : 'Password (8+ characters)'}
                value={edit.password || ''} onChange={(e) => setEdit({ ...edit, password: e.target.value })} />
              {!edit.id && (
                <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={edit.role === 'admin'} onChange={(e) => setEdit({ ...edit, role: e.target.checked ? 'admin' : 'user' })} />Admin</label>
              )}
              <div className="flex gap-2 justify-end mt-1">
                <button className="btn" onClick={() => setEdit(null)}>Cancel</button>
                <button className="btn btn-primary" onClick={saveEdit}><Save size={15} />Save</button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function IconBtn({ children, title, onClick, danger }: { children: any; title: string; onClick: () => void; danger?: boolean }) {
  return <button title={title} onClick={onClick} className={`p-2 rounded-lg text-slate-400 hover:bg-white/5 ${danger ? 'hover:text-rose-300' : 'hover:text-white'}`}>{children}</button>
}

// ── content (everything the app shows) ───────────────────────────────────────
type SiteForm = {
  brand: string; tagline: string; headline: string; subline: string; owner_name: string; owner_role: string
  announcement: string; signup_open: boolean; tasks: Task[]; photo_v: number; features: { video_studio: boolean }
  oauth: Record<string, { client_id: string; client_secret: string; has_secret?: boolean }>; oauth_redirects: Record<string, string>
}

function useSiteForm() {
  const [s, setS] = useState<SiteForm | null>(null)
  const [base, setBase] = useState('')
  const load = () => api<SiteForm>('/api/admin/site').then((v) => { setS(v); setBase(JSON.stringify(v)) }).catch(err)
  useEffect(() => { load() }, [])
  const dirty = !!s && JSON.stringify(s) !== base
  const save = async (body: object) => {
    try { await post('/api/admin/site', body); toast('Saved. The app updated everywhere ✓'); await load() } catch (e) { err(e) }
  }
  return { s, setS, dirty, save, reset: () => base && setS(JSON.parse(base)), reload: load }
}

export function SaveBar({ dirty, onSave, onReset }: { dirty: boolean; onSave: () => void; onReset: () => void }) {
  return (
    <AnimatePresence>
      {dirty && (
        <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}
          className="sticky top-0 z-20 flex items-center gap-2 rounded-xl border border-[#2f8cff]/50 bg-[#0b1a33]/95 backdrop-blur px-3 py-2 shadow-[0_10px_30px_-12px_#2f8cff]">
          <span className="w-2 h-2 rounded-full bg-amber-300 animate-pulse" />
          <span className="text-sm text-slate-100 flex-1">Unsaved changes</span>
          <button className="btn !h-9" onClick={onReset}><RotateCcw size={14} />Discard</button>
          <button className="btn btn-primary !h-9" onClick={onSave}><Save size={15} />Save</button>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

function ContentTab() {
  const { s, setS, dirty, save, reset, reload } = useSiteForm()
  const conn = useStore((st) => st.conn)
  const site = useStore((st) => st.site)
  const [uploading, setUploading] = useState(false)
  if (!s) return <Loading />
  const up = (p: Partial<SiteForm>) => setS({ ...s, ...p })
  const setTask = (i: number, p: Partial<Task>) => up({ tasks: s.tasks.map((t, j) => (j === i ? { ...t, ...p } : t)) })
  const doSave = () => save({ brand: s.brand, tagline: s.tagline, headline: s.headline, subline: s.subline, owner_name: s.owner_name,
    owner_role: s.owner_role, announcement: s.announcement, tasks: s.tasks })
  const upload = async (file?: File) => {
    if (!file) return
    setUploading(true)
    const fd = new FormData(); fd.append('file', file)
    try { await api('/api/admin/photo', { method: 'POST', body: fd }); toast('Photo updated ✓'); reload() } catch (e) { err(e) } finally { setUploading(false) }
  }
  const text = (k: keyof SiteForm, label: string, hint = '', max = 80, area = false) => (
    <label className="grid gap-1.5">
      <span className="text-[13px] text-slate-300">{label}</span>
      {area ? <textarea dir="auto" className="field bn min-h-[78px]" maxLength={max} value={String(s[k] ?? '')} onChange={(e) => up({ [k]: e.target.value } as any)} />
        : <input dir="auto" className="field bn" maxLength={max} value={String(s[k] ?? '')} onChange={(e) => up({ [k]: e.target.value } as any)} />}
      {hint && <span className="text-[11px] text-slate-500">{hint}</span>}
    </label>
  )
  return (
    <div className="grid gap-5">
      <SaveBar dirty={dirty} onSave={doSave} onReset={reset} />
      <div className="grid lg:grid-cols-2 gap-5">
        <Card title="Brand & home screen">
          {text('brand', 'App name', 'Shown in the title bar and sign-in page.', 24)}
          {text('tagline', 'Tagline', 'Under the greeting.', 80)}
          {text('headline', 'Headline', 'The big line on the home screen. "help you" is highlighted.', 90)}
          {text('subline', 'Sub-headline', '', 220, true)}
        </Card>
        <Card title="Owner (shown in the corner, locked for everyone else)">
          <div className="flex items-center gap-4">
            <img src={photoUrl(site, conn)} alt="" className="w-20 h-20 rounded-full object-cover ring-2 ring-[#2f8cff]/50" />
            <div className="grid gap-2">
              <label className="btn cursor-pointer w-fit">{uploading ? <Loader2 size={15} className="animate-spin" /> : <Camera size={15} />}Change photo
                <input type="file" accept="image/*" className="hidden" onChange={(e) => upload(e.target.files?.[0])} /></label>
              <span className="text-[11px] text-slate-500">JPG, PNG or WebP. Cropped to a square.</span>
            </div>
          </div>
          {text('owner_name', 'Owner name', '', 40)}
          {text('owner_role', 'Owner title', 'For example Admin, Founder.', 30)}
        </Card>
      </div>
      <Card title="Announcement">
        {text('announcement', 'Message shown to every user on the home screen', 'Leave empty to hide it.', 300, true)}
      </Card>
      <Card title="Quick task cards" right={s.tasks.length < 8 && <button className="btn !h-8 text-xs" onClick={() => up({ tasks: [...s.tasks, { label: 'New task', short: 'New', prompt: '' }] })}><Plus size={13} />Add</button>}>
        <p className="text-[11px] text-slate-500 -mt-1">Clicking a card puts its text in the message box. A card with empty text opens the Apps sheet.</p>
        <div className="grid gap-2">
          {s.tasks.map((t, i) => (
            <div key={i} className="grid grid-cols-2 sm:grid-cols-[1.2fr_0.8fr_1.6fr_auto] gap-2 items-center">
              <input dir="auto" className="field bn" placeholder="Label" maxLength={40} value={t.label} onChange={(e) => setTask(i, { label: e.target.value })} />
              <input dir="auto" className="field bn" placeholder="Short label" maxLength={16} value={t.short} onChange={(e) => setTask(i, { short: e.target.value })} />
              <input dir="auto" className="field bn col-span-2 sm:col-span-1" placeholder="Text it types (empty = Apps)" maxLength={200} value={t.prompt} onChange={(e) => setTask(i, { prompt: e.target.value })} />
              <IconBtn title="Remove" danger onClick={() => up({ tasks: s.tasks.filter((_, j) => j !== i) })}><Trash2 size={15} /></IconBtn>
            </div>
          ))}
        </div>
      </Card>
    </div>
  )
}

// ── sign-in options ──────────────────────────────────────────────────────────
function SignInTab() {
  const { s, setS, dirty, save, reset } = useSiteForm()
  if (!s) return <Loading />
  const setO = (p: string, v: Partial<SiteForm['oauth'][string]>) => setS({ ...s, oauth: { ...s.oauth, [p]: { ...s.oauth[p], ...v } } })
  const doSave = () => save({ signup_open: s.signup_open, features: { video_studio: !!s.features?.video_studio }, oauth: Object.fromEntries(Object.entries(s.oauth).map(([p, c]) => [p, { client_id: c.client_id, client_secret: c.client_secret }])) })
  const guide: Record<string, [string, string, string]> = {
    google: ['Google', 'https://console.cloud.google.com/apis/credentials', 'Google Cloud Console → APIs & Services → Credentials → Create OAuth client ID → Web application. Add the redirect URL below under "Authorized redirect URIs".'],
    facebook: ['Facebook', 'https://developers.facebook.com/apps', 'Meta for Developers → Create app → add "Facebook Login". Put the redirect URL below in "Valid OAuth Redirect URIs". Use the App ID and App Secret.'],
  }
  return (
    <div className="grid gap-5">
      <SaveBar dirty={dirty} onSave={doSave} onReset={reset} />
      <Card title="New accounts">
        <label className="flex items-center gap-3 text-sm text-slate-200">
          <input type="checkbox" className="w-4 h-4" checked={s.signup_open} onChange={(e) => setS({ ...s, signup_open: e.target.checked })} />
          Anyone can create an account (first name, last name, email, password)
        </label>
        <p className="text-[11px] text-slate-500">Turn this off to allow only the accounts you add in Users.</p>
      </Card>
      <Card title="Video Studio">
        <label className="flex items-center gap-3 text-sm text-slate-200">
          <input type="checkbox" className="w-4 h-4" checked={!!s.features?.video_studio}
            onChange={(e) => setS({ ...s, features: { ...s.features, video_studio: e.target.checked } })} />
          Customers can use Video Studio
        </label>
        <p className="text-[11px] text-slate-500">
          {s.features?.video_studio ? 'On: every account sees Video Studio and can edit videos.'
            : 'Off: only admins see Video Studio. Customers do not see it, its files or downloads, and voice video commands are off for them.'}
        </p>
      </Card>
      {Object.entries(guide).map(([p, [name, url, how]]) => {
        const c = s.oauth[p]
        const on = !!c.client_id && (c.has_secret || !!c.client_secret)
        return (
          <Card key={p} title={`Sign in with ${name}`} right={<span className={`text-[11px] px-2 py-0.5 rounded-full ${on ? 'bg-emerald-400/15 text-emerald-200' : 'bg-white/5 text-slate-400'}`}>{on ? 'On' : 'Off'}</span>}>
            <p className="text-[12px] text-slate-400 leading-relaxed">Free. {how} <a className="text-[#4aa8ff] hover:underline" href={url} target="_blank" rel="noreferrer">Open {name} setup</a></p>
            <label className="grid gap-1.5"><span className="text-[13px] text-slate-300">Redirect URL</span>
              <input className="field font-mono text-xs" readOnly value={s.oauth_redirects[p]} onFocus={(e) => e.target.select()} /></label>
            <div className="grid sm:grid-cols-2 gap-2">
              <input className="field" placeholder={p === 'google' ? 'Client ID' : 'App ID'} value={c.client_id} onChange={(e) => setO(p, { client_id: e.target.value })} />
              <input className="field" type="password" autoComplete="off" placeholder={c.has_secret ? 'Secret saved (type to replace)' : p === 'google' ? 'Client secret' : 'App secret'}
                value={c.client_secret} onChange={(e) => setO(p, { client_secret: e.target.value })} />
            </div>
            {on && <button className="btn w-fit !h-8 text-xs" onClick={() => save({ oauth: { [p]: { clear: true } } })}><Trash2 size={13} />Turn off and remove keys</button>}
          </Card>
        )
      })}
      <p className="text-xs text-slate-500">Google and Facebook sign-in work in the desktop app and in a browser on this PC. On the phone, people sign in with email and password.</p>
    </div>
  )
}

// ── paired devices and emergency stop ────────────────────────────────────────
type Device = { id: string; name: string; created: number; last_seen: number; expires: number; ip: string }

function DevicesTab() {
  const [list, setList] = useState<Device[] | null>(null)
  const halted = useStore((s) => s.halted)
  const load = () => api('/api/admin/devices').then((r) => { setList(r.devices); useStore.getState().set({ halted: !!r.halted }) }).catch(err)
  useEffect(() => { load() }, [])
  const revoke = async (d: Device) => {
    if (!confirm(`Remove "${d.name}"? It must pair again with a new code.`)) return
    try { setList((await api(`/api/admin/devices/${d.id}`, { method: 'DELETE' })).devices); toast('Device removed', true) } catch (e) { err(e) }
  }
  const revokeAll = async () => {
    if (!confirm('Sign out every paired phone and browser, and make a new pair code?')) return
    try { await post('/api/admin/devices/revoke_all', {}); setList([]); toast('All devices removed. The pair code changed.', true) } catch (e) { err(e) }
  }
  const halt = async (on: boolean) => {
    try { const r = await post('/api/admin/halt', { on }); useStore.getState().set({ halted: !!r.halted }) } catch (e) { err(e) }
  }
  if (!list) return <Loading />
  const days = (t: number) => Math.max(0, Math.round((t - Date.now() / 1000) / 86400))
  return (
    <div className="grid gap-5">
      <Card title="Emergency stop" right={<span className={`text-[11px] px-2 py-0.5 rounded-full ${halted ? 'bg-rose-500/20 text-rose-100' : 'bg-emerald-400/15 text-emerald-200'}`}>{halted ? 'On' : 'Off'}</span>}>
        <p className="text-[12px] text-slate-400 leading-relaxed">Blocks every action on this PC at once (commands, files, apps, keys, mouse, power) for every account,
          ends commands that are still running and stops speaking. Chat and search keep working. It stays on after a restart.
          It can be turned off only on this PC.</p>
        <button className={`btn w-fit ${halted ? '' : '!border-rose-400/60 !text-rose-200'}`} onClick={() => halt(!halted)}>
          <OctagonX size={15} />{halted ? 'Turn off emergency stop' : 'Stop all PC actions now'}</button>
      </Card>
      <Card title={`Paired devices (${list.length})`} right={list.length ? <button className="btn !h-8 text-xs !border-rose-400/40 !text-rose-200" onClick={revokeAll}><Ban size={13} />Remove all</button> : null}>
        <p className="text-[12px] text-slate-400 leading-relaxed">Phones and browsers that entered the pair code. Each gets its own key, shown here.
          A device unused for 30 days must pair again. This PC itself does not need pairing.</p>
        {!list.length && <div className="text-sm text-slate-500 py-3">No paired devices.</div>}
        <div className="grid gap-2">
          {list.map((d) => (
            <div key={d.id} className="flex items-center gap-3 rounded-xl border border-[var(--color-line)] bg-black/20 px-3 py-2.5">
              <Smartphone size={18} className="text-[#4aa8ff] shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="text-sm text-white truncate">{d.name}</div>
                <div className="text-[11px] text-slate-500">Paired {ago(d.created)} · last used {ago(d.last_seen)}{d.ip ? ` · ${d.ip}` : ''} · expires in {days(d.expires)} d</div>
              </div>
              <IconBtn title="Remove this device" danger onClick={() => revoke(d)}><Trash2 size={15} /></IconBtn>
            </div>
          ))}
        </div>
      </Card>
    </div>
  )
}

export function Card({ title, right, children }: { title: string; right?: any; children: any }) {
  return (
    <section className="card p-4 sm:p-5 grid gap-3 content-start">
      <div className="flex items-center gap-2"><span className="text-white font-medium flex-1">{title}</span>{right}</div>
      {children}
    </section>
  )
}

export const Loading = () => <div className="py-16 grid place-items-center"><Loader2 className="animate-spin text-[#4aa8ff]" /></div>
