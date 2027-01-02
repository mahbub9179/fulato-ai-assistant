/** The morning summary and the routines: made by themselves at their time. Templates to switch on, and the user's own. */
import { motion } from 'framer-motion'
import { CalendarDays, Clock, Loader2, Moon, Pencil, Play, Plus, Sun, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Alert, api, nextAlerts, toast, useStore } from './api'
import { ask } from './ConfirmDialog'
import { Select } from './Select'
import { SpeakButton } from './voice'

type Routine = { id: string; name: string; description?: string; prompt?: string; topic?: string; cadence: string; day: number; time: string; enabled: boolean; last_run: number; own?: boolean; running?: boolean }
type Result = { id: string; name: string; status: string; summary: string; t: number; new?: boolean }
type State = { routines: Routine[]; prefs: { quiet_start: number; quiet_end: number; voice_briefing: boolean }; history: Result[] }
type Brief = { summary_text?: string; date?: string; weather?: { city?: string; temp_c?: number; label?: string } | null; reminders_count?: number; notes_count?: number; calendar_count?: number }

const DAYS = [...Array(7)].map((_, i) => new Date(2024, 0, 1 + i).toLocaleDateString('en', { weekday: 'long' }))  // Monday first, as the engine counts
const when = (r: Routine) => `${r.cadence === 'weekly' ? DAYS[r.day]?.slice(0, 3) : r.cadence === 'weekdays' ? 'Mon–Fri' : 'Daily'} ${r.time}`
const head = 'text-[11px] font-semibold tracking-wider uppercase text-[var(--text-3)]'

/** What was made while nobody looked is shown once, when the app opens. */
export function missedRoutine() {
  api<State>('/api/routines').then((s) => {
    const r = (s?.history || []).find((h) => h.new && Date.now() / 1000 - h.t < 12 * 3600)
    if (!r) return
    const a: Alert = { kind: 'routine', title: r.name, id: `${r.id}-${Math.round(r.t)}`, t: r.t * 1000, text: r.status === 'done' ? r.summary : '', ...(r.status === 'done' ? {} : { failed: r.summary }) }
    if (useStore.getState().alert) nextAlerts.push(a)
    else useStore.getState().set({ alert: a })
  }).catch(() => {})  // the phone on its own has no routines
}

const linked = (text: string) => text.split(/(https?:\/\/\S+)/).map((p, i) => i % 2 ? <a key={i} href={p} target="_blank" rel="noreferrer" className="text-[var(--accent-hi)] hover:underline break-all">{p.replace(/^https?:\/\/(www\.)?/, '').slice(0, 60)}</a> : p)

export function RoutineResult({ alert, onClose }: { alert: Alert; onClose: () => void }) {
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    addEventListener('keydown', esc)
    return () => removeEventListener('keydown', esc)
  }, [])
  return (
    <div data-ws-modal className="fixed inset-0 z-[60] grid place-items-end sm:place-items-center bg-black/50 p-3" onClick={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <motion.div role="dialog" aria-modal="true" aria-label={alert.title || 'Routine'} initial={{ y: 16, opacity: 0 }} animate={{ y: 0, opacity: 1 }}
        className="w-full max-w-[460px] max-h-[80dvh] flex flex-col rounded-2xl bg-[var(--surface-solid)] text-[var(--text-1)] border border-[var(--border-1)] shadow-2xl">
        <div className="flex items-center gap-3 px-4 pt-4">
          <span className="w-9 h-9 rounded-xl grid place-items-center bg-[var(--accent)]/12 text-[var(--accent-hi)]"><Sun size={17} /></span>
          <div className="flex-1 min-w-0"><div className="text-[15px] font-semibold truncate">{alert.title || 'Routine'}</div>
            <div className="text-[12px] text-[var(--text-3)]">{new Date(alert.t).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</div></div>
          {alert.text && <SpeakButton text={alert.text} />}
          <button type="button" className="ws-icon" aria-label="Close" onClick={onClose}><X size={16} /></button>
        </div>
        <div dir="auto" className="bn flex-1 overflow-y-auto scroll-thin px-4 py-3 text-[14px] leading-relaxed whitespace-pre-wrap break-words">
          {alert.failed ? <p className="text-rose-500">This did not work: {alert.failed}</p> : linked(alert.text)}
        </div>
        <div className="p-3 pt-1"><button type="button" autoFocus className="btn btn-primary w-full !h-10 text-[13.5px]" onClick={onClose}>OK</button></div>
      </motion.div>
    </div>
  )
}

function Switch({ on, label, set }: { on: boolean; label: string; set: () => void }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} onClick={set} className={`shrink-0 h-5 w-9 rounded-full relative transition-colors ${on ? 'bg-[var(--accent)]' : 'bg-slate-500/35'}`}>
      <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${on ? 'left-[18px]' : 'left-0.5'}`} />
    </button>
  )
}

const NEW: Partial<Routine> = { own: true, name: '', prompt: '', cadence: 'daily', day: 4, time: '09:00' }

export function Routines() {
  const [s, setS] = useState<State | null>(null)
  const [brief, setBrief] = useState<Brief | null>(null)
  const [edit, setEdit] = useState<Partial<Routine> | null>(null)
  const [busy, setBusy] = useState(false)
  const alert = useStore((st) => st.alert)
  const load = () => api<State>('/api/routines').then((r) => { if (Array.isArray(r?.routines)) setS(r) }).catch(() => {})
  useEffect(() => { api<Brief>('/api/briefing').then(setBrief).catch(() => {}) }, [])
  useEffect(() => { load() }, [alert?.id])
  const working = s?.routines.some((r) => r.running)
  useEffect(() => { if (!working) return; const t = setInterval(load, 2500); return () => clearInterval(t) }, [working])
  if (!s) return null

  const act = async (path: string, body: unknown, method = 'POST') => {
    setBusy(true)
    try { const r = await api<State>(path, { method, ...(method === 'POST' ? { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } } : {}) }); setS(r); return true }
    catch (e: any) { toast(String(e?.message || e), false); return false } finally { setBusy(false) }
  }
  const save = async () => {
    if (!edit) return
    const ok = edit.own ? await act('/api/routines/own', edit)
      : await act('/api/routines/toggle', { id: edit.id, enabled: true, time: edit.time, topic: edit.topic || '', day: edit.day })
    if (ok) { toast(`On. ${when(edit as Routine)}`); setEdit(null) }
  }
  const quiet = `${String(s.prefs.quiet_start).padStart(2, '0')}:00–${String(s.prefs.quiet_end).padStart(2, '0')}:00`
  const ready = edit && (edit.own ? (edit.prompt || '').trim().length > 3 : edit.id !== 'topic_tracker' || (edit.topic || '').trim())

  return (
    <div className="px-3 pt-3 pb-3 space-y-2.5 border-b border-[var(--border-1)]">
      {brief?.summary_text && (
        <div className="stg-hero-card p-3 space-y-2">
          <div className="flex items-center gap-2">
            <span className="w-7 h-7 rounded-lg bg-[var(--accent)]/15 text-[var(--accent-hi)] grid place-items-center shrink-0"><Sun size={14} /></span>
            <div className="min-w-0 flex-1">
              <div className="text-[12.5px] font-semibold text-[var(--text-1)] truncate">{brief.weather ? `${brief.weather.temp_c}°C · ${brief.weather.label}` : 'Today'}</div>
              <div className="text-[11px] text-[var(--text-3)] truncate">{brief.weather?.city || brief.date}</div>
            </div>
            <SpeakButton text={brief.summary_text} />
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {Boolean(brief.calendar_count) && <span className="stg-badge inline-flex items-center gap-1"><CalendarDays size={10} />{brief.calendar_count} Calendar</span>}
            <span className="stg-badge">{brief.reminders_count ?? 0} Reminders</span>
            <span className="stg-badge">{brief.notes_count ?? 0} Notes</span>
          </div>
        </div>
      )}

      <div className="flex items-center justify-between px-0.5">
        <span className={head}>Routines</span>
        {!edit && <button type="button" className="inline-flex items-center gap-1 h-7 px-2 rounded-lg text-[12px] font-medium text-[var(--accent-hi)] hover:bg-[var(--accent)]/10" onClick={() => setEdit(NEW)}><Plus size={13} />Add</button>}
      </div>

      {edit && (
        <form className="ap-card p-3 space-y-2.5" onSubmit={(e) => { e.preventDefault(); save() }}>
          <div className="text-[13px] font-semibold text-[var(--text-1)]">{edit.own ? (edit.id ? 'Change routine' : 'New routine') : edit.name}</div>
          {!edit.own && <p className="text-[12px] text-[var(--text-3)] leading-snug">{edit.description}</p>}
          {edit.own && <>
            <textarea className="ap-input bn" dir="auto" rows={3} autoFocus aria-label="What FULATO should do" placeholder="What should FULATO do? For example: Give me one new English word with an example." value={edit.prompt} onChange={(e) => setEdit({ ...edit, prompt: e.target.value })} />
            <input className="field bn" dir="auto" maxLength={60} aria-label="Name" placeholder="Name (optional)" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
          </>}
          {edit.id === 'topic_tracker' && <input className="field bn" dir="auto" autoFocus maxLength={120} aria-label="Topic" placeholder="Topic, for example: electric cars" value={edit.topic} onChange={(e) => setEdit({ ...edit, topic: e.target.value })} />}
          <div className="flex flex-wrap gap-2">
            {edit.own && <Select className="field !w-auto flex-1 min-w-[104px]" aria-label="How often" value={edit.cadence} onChange={(e) => setEdit({ ...edit, cadence: e.target.value })}><option value="daily">Every day</option><option value="weekdays">Mon to Fri</option><option value="weekly">Every week</option></Select>}
            {edit.cadence === 'weekly' && <Select className="field !w-auto flex-1 min-w-[104px]" aria-label="Day" value={edit.day} onChange={(e) => setEdit({ ...edit, day: +e.target.value })}>{DAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}</Select>}
            <input className="field !w-auto flex-1 min-w-[104px]" type="time" required aria-label="Time" value={edit.time} onChange={(e) => setEdit({ ...edit, time: e.target.value })} />
          </div>
          <div className="flex gap-2">
            <button className="btn btn-primary flex-1 !h-9 text-[12.5px]" disabled={busy || !ready}>{busy && <Loader2 size={13} className="animate-spin" />}{edit.own && !edit.id ? 'Add' : 'Save'}</button>
            <button type="button" className="btn !h-9 text-[12.5px]" onClick={() => setEdit(null)}>Cancel</button>
            {edit.own && edit.id && <button type="button" className="ws-icon !w-9 !h-9 hover:!text-rose-500" aria-label="Delete this routine" title="Delete" onClick={async () => { if (await ask({ title: 'Delete this routine?', text: edit.name || '', yes: 'Delete', danger: true }) && await act(`/api/routines/own/${edit.id}`, null, 'DELETE')) setEdit(null) }}><Trash2 size={15} /></button>}
          </div>
        </form>
      )}

      <div className="space-y-1.5">
        {s.routines.map((r) => (
          <div key={r.id} className="ap-card px-2.5 py-2 flex items-center gap-2.5">
            <Switch on={r.enabled} label={`${r.name} on or off`} set={() => r.id === 'topic_tracker' && !r.enabled && !r.topic ? setEdit(r) : act('/api/routines/toggle', { id: r.id, enabled: !r.enabled })} />
            <button type="button" className="flex-1 min-w-0 text-left" aria-label={`Change ${r.name}`} onClick={() => setEdit(r)}>
              <span dir="auto" className="bn block truncate text-[12.5px] font-medium text-[var(--text-1)]">{r.name}{r.topic ? `: ${r.topic}` : ''}</span>
              <span className="flex items-center gap-1 text-[11px] text-[var(--text-3)]"><Clock size={10} />{when(r)}<Pencil size={9} className="ml-0.5" /></span>
            </button>
            <button type="button" className="ws-icon shrink-0" disabled={r.running} aria-label={`Run ${r.name} now`} title="Run now" onClick={() => r.id === 'topic_tracker' && !r.topic ? setEdit(r) : act('/api/routines/run', { id: r.id })}>
              {r.running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
            </button>
          </div>
        ))}
      </div>

      <div className="flex items-center gap-2 px-0.5 text-[12px] text-[var(--text-2)]">
        <span className="flex-1">Read results aloud<span className="flex items-center gap-1 text-[11px] text-[var(--text-3)]"><Moon size={10} />Silent {quiet}</span></span>
        <Switch on={s.prefs.voice_briefing} label="Read results aloud" set={() => act('/api/routines/prefs', { ...s.prefs, voice_briefing: !s.prefs.voice_briefing })} />
      </div>

      {s.history.length > 0 && (
        <details className="group">
          <summary className={`${head} cursor-pointer list-none px-0.5 py-1 hover:text-[var(--text-1)]`}>Latest results</summary>
          <div className="space-y-1.5 pt-1">
            {s.history.slice(0, 5).map((h) => (
              <button key={h.t} type="button" className="ap-card w-full text-left px-2.5 py-2" onClick={() => useStore.getState().set({ alert: { kind: 'routine', title: h.name, id: `${h.id}-${h.t}`, t: h.t * 1000, text: h.status === 'done' ? h.summary : '', ...(h.status === 'done' ? {} : { failed: h.summary }) } })}>
                <span className="block text-[12px] font-medium text-[var(--text-1)] truncate">{h.name}<span className="font-normal text-[var(--text-3)]"> · {new Date(h.t * 1000).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' })}</span></span>
                <span dir="auto" className={`bn block text-[11.5px] line-clamp-2 ${h.status === 'done' ? 'text-[var(--text-2)]' : 'text-rose-500'}`}>{h.summary}</span>
              </button>
            ))}
          </div>
        </details>
      )}
    </div>
  )
}
