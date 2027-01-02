import { AnimatePresence, motion } from 'framer-motion'
import {
  AlertTriangle, ArrowUpCircle, BookOpen, Box, Check, Download, ExternalLink, FileCode2, History, Loader2, Package, Power, RefreshCw,
  RotateCcw, Search, ShieldAlert, ShieldCheck, Trash2, UserRound, Workflow, X,
} from 'lucide-react'
import { sure } from './ConfirmDialog'
import { Select } from './Select'
import { useEffect, useState } from 'react'
import { api, post, toast } from './api'

type Summary = {
  has_index: boolean; repo: string; commit: string; latest: string | null; checked: number; core: string[]; core_done: boolean
  counts: Record<string, number>; types: Record<string, { total: number; installed: number }>; categories: Record<string, string[]>
}
type Row = { id: string; type: string; name: string; category: string; description: string; downloads: number; compat: string; risk: string; status: string; local: string }
type Detail = Row & {
  path: string; author: string; repo: string; license: string; source: string; duplicate_of: string; compat_note: string
  upstream_risk: string; upstream_advice: string; upstream_score: number | null; upstream_findings: { severity: string; title: string }[]
  credentials: string[]; needs: string[]; backups: string[]
  installed: { local?: string; risk?: string; license?: string; commit?: string; installed?: number; findings?: { severity: string; rule: string; file: string; line: number }[]; scripts?: string[]; update?: string | null }
}

const err = (e: any) => toast(String(e?.message || e), false)
const TYPE_ICON: Record<string, any> = { skill: BookOpen, agent: UserRound, command: FileCode2, loop: Workflow }
const TYPE_LABEL: Record<string, string> = {
  skill: 'Skills', agent: 'Agents', command: 'Commands', loop: 'Loops', mcp: 'MCP servers', hook: 'Hooks', setting: 'Settings',
  mod: 'Mods', sandbox: 'Sandboxes', plugin: 'Plugins', template: 'Templates',
}
const STATUS: Record<string, [string, string]> = {
  available: ['Available', 'text-sky-200 bg-sky-400/10 ring-sky-400/25'],
  enabled: ['Enabled', 'text-emerald-200 bg-emerald-400/10 ring-emerald-400/30'],
  disabled: ['Disabled', 'text-slate-300 bg-white/5 ring-white/10'],
  update: ['Update available', 'text-violet-200 bg-violet-400/10 ring-violet-400/30'],
  downloading: ['Downloading', 'text-sky-200 bg-sky-400/10 ring-sky-400/25'],
  installing: ['Installing', 'text-sky-200 bg-sky-400/10 ring-sky-400/25'],
  updating: ['Updating', 'text-sky-200 bg-sky-400/10 ring-sky-400/25'],
  credentials: ['Needs API key', 'text-amber-200 bg-amber-400/10 ring-amber-300/30'],
  unsupported: ['Not supported', 'text-slate-400 bg-white/[0.03] ring-white/10'],
  restricted: ['License blocks it', 'text-orange-200 bg-orange-400/10 ring-orange-300/30'],
  quarantined: ['Quarantined', 'text-rose-200 bg-rose-500/10 ring-rose-400/30'],
  failed: ['Install failed', 'text-rose-200 bg-rose-500/10 ring-rose-400/30'],
}
const RISK: Record<string, string> = {
  LOW: 'text-emerald-300', MEDIUM: 'text-amber-300', HIGH: 'text-orange-300', CRITICAL: 'text-rose-300',
}

const Badge = ({ s }: { s: string }) => {
  const [l, c] = STATUS[s] || [s, 'text-slate-300 bg-white/5 ring-white/10']
  return <span className={`text-[11.5px] font-medium px-2 py-0.5 rounded-full ring-1 whitespace-nowrap ${c}`}>{l}</span>
}

/** Admin > Catalog: browse, review and install skills and agents from the pinned upstream library. */
export default function CatalogTab() {
  const [sum, setSum] = useState<Summary | null>(null)
  const [rows, setRows] = useState<Row[] | null>(null)
  const [total, setTotal] = useState(0)
  const [f, setF] = useState({ q: '', type: 'skill', status: '', risk: '', category: '' })
  const [page, setPage] = useState(0)
  const [open, setOpen] = useState<string | null>(null)
  const [busy, setBusy] = useState('')
  const [logs, setLogs] = useState<any[]>([])

  const loadSum = () => api<Summary>('/api/admin/catalog').then(setSum).catch(err)
  const loadRows = () => {
    const p = new URLSearchParams({ ...f, offset: String(page * 60), limit: '60' } as any)
    api<{ total: number; items: Row[] }>('/api/admin/catalog/items?' + p).then((r) => { setRows(r.items); setTotal(r.total) }).catch(err)
  }
  const loadLogs = () => api<{ logs: any[] }>('/api/admin/catalog/logs').then((r) => setLogs(r.logs)).catch(() => {})
  useEffect(() => { loadSum(); loadLogs() }, [])
  useEffect(() => { const t = setTimeout(loadRows, 200); return () => clearTimeout(t) }, [f, page])

  const act = async (action: string, body: any = {}, label = action) => {
    setBusy(label)
    try {
      const r = await post('/api/admin/catalog/' + action, body)
      if (action === 'core') toast(`Core pack: ${r.result.installed.length} installed${Object.keys(r.result.failed).length ? `, ${Object.keys(r.result.failed).length} failed` : ''}`, true)
      else if (action === 'check') toast(r.result.changed ? `${r.result.changed} update(s) available` : 'Everything is up to date', true)
      else toast('Done', true)
    } catch (e) { err(e) }
    setBusy(''); loadSum(); loadRows(); loadLogs()
  }

  if (!sum) return <div className="py-16 grid place-items-center"><Loader2 className="animate-spin text-[#4aa8ff]" /></div>
  if (!sum.has_index) return (
    <div className="card p-8 text-center max-w-xl mx-auto">
      <Package size={32} className="mx-auto text-[#4aa8ff]" />
      <h3 className="mt-3 text-lg font-semibold text-white">Skills and agents catalog</h3>
      <p className="mt-2 text-sm text-slate-400">Download the catalog index (about 5 MB) from {sum.repo}, pinned to commit {sum.commit.slice(0, 7)}. Components themselves download only when you install them.</p>
      <button className="btn btn-primary mt-5" disabled={!!busy} onClick={() => act('index', {}, 'index')}>
        {busy ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}Download catalog</button>
    </div>
  )
  const c = sum.counts
  const stats: [string, number, string][] = [
    ['Components', c.total, '#4aa8ff'], ['Installed', c.installed, '#34d399'], ['Enabled', c.enabled, '#a78bfa'],
    ['Quarantined', c.quarantined, '#f87171'], ['Not supported', c.unsupported, '#a2a2a1'], ['Updates', c.update, '#c084fc'],
  ]
  const cats = sum.categories[f.type] || []
  return (
    <div className="grid gap-4 sm:gap-5">
      <div className="card p-4 sm:p-5 flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <h3 className="text-white font-semibold">Skills and agents catalog</h3>
          <p className="text-[12.5px] text-slate-400 mt-0.5">
            Source: <a className="text-[#6cb6ff] hover:underline" href={`https://github.com/${sum.repo}/tree/${sum.commit}`} target="_blank" rel="noreferrer">{sum.repo}</a> at {sum.commit.slice(0, 7)} (MIT).
            Each component keeps its own license and attribution. {sum.latest && sum.latest !== sum.commit ? `Newer upstream: ${sum.latest.slice(0, 7)}.` : ''}
          </p>
        </div>
        <button className="btn !h-9 text-sm" disabled={!!busy} onClick={() => act('check', {}, 'check')}>
          {busy === 'check' ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}Check for updates</button>
        <button className="btn btn-primary !h-9 text-sm" disabled={!!busy} onClick={async () => (await sure(`Install the reviewed core pack (${sum.core.length} low-risk skills and agents, under 2 MB)?`)) && act('core', {}, 'core')}>
          {busy === 'core' ? <Loader2 size={14} className="animate-spin" /> : <ShieldCheck size={14} />}{sum.core_done ? 'Core pack installed' : 'Install core pack'}</button>
      </div>

      <div className="grid grid-cols-3 lg:grid-cols-6 gap-3">
        {stats.map(([l, n, col]) => (
          <div key={l} className="card p-3.5"><div className="text-[12px] text-slate-400">{l}</div>
            <div className="mt-1 text-2xl font-semibold tabular-nums" style={{ color: col }}>{n}</div></div>
        ))}
      </div>

      <div className="card p-3 flex flex-wrap gap-2 items-center">
        <div className="flex flex-wrap gap-1">
          {Object.entries(sum.types).sort((a, b) => b[1].total - a[1].total).map(([t, v]) => (
            <button key={t} onClick={() => { setF({ ...f, type: t, category: '' }); setPage(0) }}
              className={`h-8 px-3 rounded-lg text-[13px] transition ${f.type === t ? 'bg-[#2f8cff]/15 text-white ring-1 ring-[#2f8cff]/50' : 'text-slate-400 hover:text-white hover:bg-white/5'}`}>
              {TYPE_LABEL[t] || t} <span className="text-slate-500 tabular-nums">{v.total}</span></button>
          ))}
        </div>
        <div className="flex-1" />
        <div className="relative w-full sm:w-64">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input className="field !pl-9 !h-9 !py-0 text-sm" placeholder="Search name or purpose…" value={f.q} onChange={(e) => { setF({ ...f, q: e.target.value }); setPage(0) }} />
        </div>
        <Select aria-label="Category" className="field !w-auto !h-9 !min-h-9 !py-0 text-sm" value={f.category} onChange={(e) => { setF({ ...f, category: e.target.value }); setPage(0) }}>
          <option value="">All categories</option>{cats.map((x) => <option key={x} value={x}>{x}</option>)}
        </Select>
        <Select aria-label="Status" className="field !w-auto !h-9 !min-h-9 !py-0 text-sm" value={f.status} onChange={(e) => { setF({ ...f, status: e.target.value }); setPage(0) }}>
          <option value="">Any status</option>
          {['available', 'installed', 'enabled', 'disabled', 'update', 'credentials', 'quarantined', 'restricted', 'unsupported'].map((s) => <option key={s} value={s}>{STATUS[s]?.[0] || 'Installed'}</option>)}
        </Select>
        <Select aria-label="Risk" className="field !w-auto !h-9 !min-h-9 !py-0 text-sm" value={f.risk} onChange={(e) => { setF({ ...f, risk: e.target.value }); setPage(0) }}>
          <option value="">Any risk</option>{['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((r) => <option key={r} value={r}>{r[0] + r.slice(1).toLowerCase()} risk</option>)}
        </Select>
      </div>

      <div className="card overflow-hidden">
        <div className="hidden md:grid grid-cols-[minmax(0,2.4fr)_140px_90px_150px] gap-3 px-4 py-2.5 text-[12px] text-slate-500 border-b border-[var(--color-line)]">
          <span>Component</span><span>Category</span><span>Risk</span><span>Status</span>
        </div>
        {rows === null ? <div className="py-10 grid place-items-center"><Loader2 className="animate-spin text-[#4aa8ff]" /></div>
          : !rows.length ? <p className="p-6 text-sm text-slate-400">Nothing matches.</p>
          : rows.map((r) => {
            const Icon = TYPE_ICON[r.type] || Box
            return (
              <button key={r.id} onClick={() => setOpen(r.id)}
                className="w-full text-left grid md:grid-cols-[minmax(0,2.4fr)_140px_90px_150px] gap-1 md:gap-3 items-center px-4 py-3 border-b border-[var(--color-line)] last:border-0 hover:bg-white/[0.025] transition">
                <span className="flex items-center gap-3 min-w-0">
                  <span className="w-8 h-8 rounded-lg grid place-items-center bg-white/[0.04] text-slate-300 shrink-0"><Icon size={15} /></span>
                  <span className="min-w-0"><span className="block text-[14px] text-white font-medium truncate">{r.name}</span>
                    <span className="block text-[12px] text-slate-500 truncate">{r.description || 'No description'}</span></span>
                </span>
                <span className="text-[12.5px] text-slate-400 truncate">{r.category}</span>
                <span className={`text-[12.5px] font-medium ${RISK[r.risk] || ''}`}>{r.risk[0] + r.risk.slice(1).toLowerCase()}</span>
                <span><Badge s={r.status} /></span>
              </button>
            )
          })}
        {total > 60 && (
          <div className="flex items-center justify-between px-4 py-2.5 text-[12.5px] text-slate-400 border-t border-[var(--color-line)]">
            <span>{page * 60 + 1}–{Math.min(total, page * 60 + 60)} of {total}</span>
            <span className="flex gap-2"><button className="btn !h-8 text-xs" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
              <button className="btn !h-8 text-xs" disabled={(page + 1) * 60 >= total} onClick={() => setPage(page + 1)}>Next</button></span>
          </div>
        )}
      </div>

      <div className="card p-4 sm:p-5">
        <div className="flex items-center gap-2"><History size={15} className="text-slate-400" /><span className="text-white font-medium">Activity log</span></div>
        <div className="mt-3 grid gap-1 max-h-56 overflow-y-auto scroll-thin text-[12.5px]">
          {!logs.length && <p className="text-slate-500">No activity yet.</p>}
          {logs.slice(0, 80).map((l, i) => (
            <div key={i} className="flex gap-3 text-slate-400"><span className="tabular-nums text-slate-500 shrink-0">{new Date(l.t * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}</span>
              <span className={l.event.includes('fail') || l.event === 'blocked' ? 'text-rose-300' : 'text-slate-200'}>{l.event}</span>
              <span className="truncate">{l.id}{l.error ? ` · ${l.error}` : ''}</span></div>
          ))}
        </div>
      </div>

      <AnimatePresence>{open && <DetailSheet id={open} onClose={() => setOpen(null)} act={act} busy={busy} />}</AnimatePresence>
    </div>
  )
}

function DetailSheet({ id, onClose, act, busy }: { id: string; onClose: () => void; act: (a: string, b?: any, l?: string) => Promise<void>; busy: string }) {
  const [d, setD] = useState<Detail | null>(null)
  const load = () => api<Detail>('/api/admin/catalog/item?id=' + encodeURIComponent(id)).then(setD).catch(err)
  useEffect(() => { load() }, [id])
  const run = async (a: string, body: any = {}) => { await act(a, { id, ...body }, a + id); load() }
  const working = busy.endsWith(id)
  return (
    <motion.div className="fixed inset-0 z-[60] bg-black/55 flex justify-end" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.div className="h-full w-full sm:max-w-xl bg-[#0b0b0a] border-l border-[var(--color-line)] flex flex-col" initial={{ x: 50 }} animate={{ x: 0 }} exit={{ x: 50 }} onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-3 px-5 h-14 border-b border-[var(--color-line)] shrink-0">
          <h3 className="text-[16px] font-semibold text-white truncate flex-1">{d?.name || 'Loading…'}</h3>
          <button className="p-2 rounded-lg hover:bg-white/5 text-slate-300" onClick={onClose}><X size={18} /></button>
        </div>
        {!d ? <div className="py-16 grid place-items-center"><Loader2 className="animate-spin text-[#4aa8ff]" /></div> : (
          <div className="flex-1 overflow-y-auto scroll-thin p-5 grid gap-5 content-start">
            <div className="flex flex-wrap items-center gap-2">
              <Badge s={d.status} /><span className="text-[12px] text-slate-400">{TYPE_LABEL[d.type] || d.type} · {d.category}</span>
              <span className={`text-[12px] font-medium ${RISK[d.risk]}`}>{d.risk[0] + d.risk.slice(1).toLowerCase()} risk</span>
            </div>
            <p className="text-[14px] text-slate-200 leading-relaxed">{d.description || 'No description.'}</p>

            <div className="flex flex-wrap gap-2">
              {['available', 'credentials'].includes(d.status) && (
                <button className="btn btn-primary !h-9 text-sm" disabled={working} onClick={async () => run('install', { approve: !!d.duplicate_of && (await sure(`FULATO already has "${d.duplicate_of}" for this. Install anyway?`)) })}>
                  {working ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}Install</button>)}
              {d.status === 'update' && <button className="btn btn-primary !h-9 text-sm" disabled={working} onClick={() => run('update')}><ArrowUpCircle size={14} />Update</button>}
              {d.local && <button className="btn !h-9 text-sm" disabled={working} onClick={() => run('enable', { on: d.status === 'disabled' })}>
                <Power size={14} />{d.status === 'disabled' ? 'Enable' : 'Disable'}</button>}
              {d.local && !!d.backups.length && <button className="btn !h-9 text-sm" disabled={working} onClick={() => run('rollback')}><RotateCcw size={14} />Restore previous</button>}
              {d.local && <button className="btn !h-9 text-sm text-rose-200" disabled={working} onClick={async () => (await sure('Remove this component? FULATO\'s own skills are not touched.')) && run('remove')}><Trash2 size={14} />Remove</button>}
              <a className="btn !h-9 text-sm" href={d.source} target="_blank" rel="noreferrer"><ExternalLink size={14} />View source</a>
            </div>

            {d.duplicate_of && <Note icon={AlertTriangle} tone="amber">FULATO already has <b>{d.duplicate_of}</b> for this job. It is kept; this one is marked as a duplicate.</Note>}
            {d.compat !== 'compatible' && <Note icon={Box} tone={d.compat === 'unsupported' ? 'slate' : 'sky'}>{d.compat_note}</Note>}

            <Section title="Details">
              <Field k="Type" v={TYPE_LABEL[d.type] || d.type} />
              <Field k="License" v={d.installed.license || d.license || 'Not stated (repository: MIT)'} />
              <Field k="Author" v={d.author || 'Not stated'} />
              {d.repo && <Field k="Original repository" v={d.repo} />}
              <Field k="Upstream file" v={d.path} />
              <Field k="Version" v={d.installed.commit ? d.installed.commit.slice(0, 10) : 'Pinned commit'} />
              {d.installed.installed && <Field k="Installed" v={new Date(d.installed.installed * 1000).toLocaleString()} />}
              {d.local && <Field k="FULATO id" v={d.local} />}
            </Section>

            {!!d.needs.length && <Section title="Needs"><ul className="grid gap-1.5 text-[13px] text-slate-300">{d.needs.map((n) => <li key={n} className="flex gap-2"><Check size={14} className="text-slate-500 mt-0.5 shrink-0" />{n}</li>)}</ul></Section>}

            <Section title="Security review">
              <Field k="Upstream SkillSpector" v={d.upstream_risk ? `${d.upstream_risk.toLowerCase()} risk · ${d.upstream_advice.replace(/_/g, ' ').toLowerCase()}${d.upstream_score != null ? ` · score ${d.upstream_score}` : ''}` : 'Not scanned'} />
              {d.upstream_findings.map((x, i) => <div key={i} className="text-[12.5px] text-slate-400 flex gap-2"><ShieldAlert size={13} className={`${RISK[x.severity] || ''} mt-0.5 shrink-0`} />{x.title}</div>)}
              <Field k="FULATO scan" v={d.installed.findings ? (d.installed.findings.length ? `${d.installed.findings.length} finding(s)` : 'No issues found') : 'Runs on install'} />
              {(d.installed.findings || []).map((x, i) => <div key={i} className="text-[12.5px] text-slate-400 flex gap-2"><ShieldAlert size={13} className={`${RISK[x.severity]} mt-0.5 shrink-0`} />{x.rule} <span className="text-slate-500">({x.file}{x.line ? `:${x.line}` : ''})</span></div>)}
            </Section>
          </div>
        )}
      </motion.div>
    </motion.div>
  )
}

const Section = ({ title, children }: { title: string; children: any }) => (
  <div className="grid gap-2"><h4 className="text-[13px] font-semibold text-white pb-1.5 border-b border-[var(--color-line)]">{title}</h4>{children}</div>
)
const Field = ({ k, v }: { k: string; v: string }) => (
  <div className="flex gap-3 text-[13px]"><span className="w-36 shrink-0 text-slate-500">{k}</span><span className="text-slate-200 break-all">{v}</span></div>
)
const Note = ({ icon: Icon, tone, children }: { icon: any; tone: string; children: any }) => {
  const c = tone === 'amber' ? 'ring-amber-300/30 bg-amber-300/[0.06] text-amber-100' : tone === 'sky' ? 'ring-sky-400/25 bg-sky-400/[0.06] text-sky-100' : 'ring-white/10 bg-white/[0.03] text-slate-300'
  return <div className={`flex gap-2.5 rounded-xl ring-1 p-3 text-[13px] leading-relaxed ${c}`}><Icon size={16} className="shrink-0 mt-0.5" /><span>{children}</span></div>
}
