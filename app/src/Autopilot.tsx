import { useEffect, useRef, useState } from 'react'
import { create } from 'zustand'
import { ArrowLeft, Ban, CheckCircle2, ChevronDown, Circle, CircleDashed, Loader2, Play, Wrench, XCircle } from 'lucide-react'
import { api, post } from './api'
import { ModelPicker, chatModel } from './ModelPicker'
import { MicButton, SpeakButton } from './voice'
import { RichCode } from './Workspace'

/** Autopilot: give FULATO a goal; it plans steps, runs them with its tools, checks each result and reports. */
type Step = { n: number; title: string; status: string; result: string; attempts: number; notes: string; tools?: { tool: string; args?: string; output: string }[] }
type Task = { id: string; goal: string; status: string; created: number; updated: number; model: string; steps: Step[]; result: string; log: { t: number; text: string }[] }
type Row = { id: string; goal: string; status: string; created: number; steps: number; done: number }

export const useAutopilot = create<{ open: boolean }>(() => ({ open: false }))
export const openAutopilot = () => useAutopilot.setState({ open: true })
const OPEN = ['queued', 'planning', 'running']
const LABEL: Record<string, [string, string]> = {
  queued: ['Waiting', 'text-slate-300'], planning: ['Planning', 'text-sky-300'], running: ['Working', 'text-sky-300'],
  done: ['Done', 'text-emerald-300'], failed: ['Not finished', 'text-rose-300'], cancelled: ['Cancelled', 'text-slate-400'],
  interrupted: ['Interrupted', 'text-amber-300'],
}

function StepIcon({ s }: { s: string }) {
  if (s === 'done') return <CheckCircle2 size={16} className="text-emerald-400" />
  if (s === 'running') return <Loader2 size={16} className="text-sky-400 animate-spin" />
  if (s === 'failed') return <XCircle size={16} className="text-rose-400" />
  if (s === 'skipped') return <CircleDashed size={16} className="text-slate-600" />
  return <Circle size={16} className="text-slate-600" />
}

export function Autopilot() {
  const open = useAutopilot((s) => s.open)
  const [rows, setRows] = useState<Row[]>([])
  const [cur, setCur] = useState<Task | null>(null)
  const [goal, setGoal] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [openStep, setOpenStep] = useState<number | null>(null)
  const curId = useRef('')

  const loadList = () => api<{ tasks: Row[] }>('/api/tasks').then((r) => setRows(r.tasks)).catch(() => {})
  const show = (id: string) => { curId.current = id; setOpenStep(null); api<Task>(`/api/tasks/${id}`).then(setCur).catch((e) => setErr(String(e.message || e))) }
  useEffect(() => { if (open) loadList() }, [open])
  useEffect(() => {  // follow the open task while it works
    if (!open || !cur || !OPEN.includes(cur.status)) return
    const t = setInterval(() => api<Task>(`/api/tasks/${cur.id}`).then((x) => { if (curId.current === x.id) setCur(x); if (!OPEN.includes(x.status)) loadList() }).catch(() => {}), 2000)
    return () => clearInterval(t)
  }, [open, cur?.id, cur?.status])
  useEffect(() => {
    if (!open) return
    const k = (e: KeyboardEvent) => e.key === 'Escape' && useAutopilot.setState({ open: false })
    addEventListener('keydown', k); return () => removeEventListener('keydown', k)
  }, [open])
  if (!open) return null

  const start = async () => {
    if (goal.trim().length < 4 || busy) return
    setBusy(true); setErr('')
    try { const t = await post('/api/tasks', { goal, model: chatModel() }); setGoal(''); await loadList(); show(t.id) }
    catch (e: any) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }
  const cancel = async () => { if (cur) { try { await post(`/api/tasks/${cur.id}/cancel`, {}); show(cur.id) } catch (e: any) { setErr(String(e.message || e)) } } }

  return (
    <div className="fixed inset-0 z-[56] bg-[#090c11] text-slate-200 flex flex-col pt-safe pb-safe" role="dialog" aria-label="Autopilot">
      <header className="shrink-0 h-12 flex items-center gap-2 px-2 sm:px-3 border-b border-white/[.07] bg-[#0c1017]">
        <button className="ws-btn" onClick={() => useAutopilot.setState({ open: false })} aria-label="Back"><ArrowLeft size={16} /><span className="hidden sm:inline">Home</span></button>
        <div className="font-medium">Autopilot</div>
        <span className="hidden md:inline text-[12.5px] text-slate-500">Give a goal. FULATO plans the steps, does them with its tools, checks each result and reports.</span>
      </header>
      <div className="flex-1 min-h-0 flex flex-col md:flex-row">
        <aside className="md:w-[300px] shrink-0 border-b md:border-b-0 md:border-r border-white/[.07] flex flex-col min-h-0 max-h-[38vh] md:max-h-none">
          <div className="p-3 space-y-2 border-b border-white/[.06]">
            <textarea value={goal} onChange={(e) => setGoal(e.target.value)} rows={3} dir="auto"
              onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) start() }}
              placeholder="For example: Find today's weather in Dhaka and save a note saying if I need an umbrella."
              className="bn w-full resize-none rounded-lg bg-black/30 border border-white/10 px-3 py-2 text-[14px] outline-none focus:border-[#2f8cff]/60" />
            <div className="flex items-center gap-2">
              <ModelPicker compact />
              <MicButton onText={(w) => setGoal((g) => (g.trim() ? g.trimEnd() + ' ' : '') + w)} />
              <button className="ws-btn ws-primary ml-auto" disabled={busy || goal.trim().length < 4} onClick={start}>
                {busy ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}Start
              </button>
            </div>
            {err && <p className="text-[12.5px] text-rose-300">{err}</p>}
          </div>
          <div className="flex-1 min-h-0 overflow-y-auto p-1.5">
            {!rows.length && <p className="p-3 text-[12.5px] text-slate-500">No tasks yet.</p>}
            {rows.map((r) => (
              <button key={r.id} onClick={() => show(r.id)} className={`w-full text-left px-2.5 py-2 rounded-lg mb-0.5 ${cur?.id === r.id ? 'bg-[#1b2433]' : 'hover:bg-white/5'}`}>
                <div className="bn text-[13px] text-slate-200 line-clamp-2" dir="auto">{r.goal}</div>
                <div className="text-[11px] mt-0.5"><span className={LABEL[r.status]?.[1]}>{LABEL[r.status]?.[0] || r.status}</span>
                  <span className="text-slate-500"> · {r.done}/{r.steps} steps · {new Date(r.created * 1000).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })}</span></div>
              </button>
            ))}
          </div>
        </aside>
        <main className="flex-1 min-w-0 min-h-0 overflow-y-auto">
          {!cur ? (
            <div className="h-full grid place-items-center p-6 text-center text-[13.5px] text-slate-500 max-w-md mx-auto">
              Each step runs with the same tools as the chat and is checked against what the tools really returned. A step that fails is tried once more; then the task stops and says why. Actions on this PC still need the owner's OK.
            </div>
          ) : (
            <div className="max-w-3xl mx-auto p-4 sm:p-6 space-y-4">
              <div className="flex items-start gap-3">
                <h2 className="bn flex-1 text-[17px] font-medium text-white" dir="auto">{cur.goal}</h2>
                {OPEN.includes(cur.status) && <button className="ws-btn" onClick={cancel}><Ban size={14} />Cancel</button>}
              </div>
              <div className="text-[12.5px]"><span className={LABEL[cur.status]?.[1]}>{LABEL[cur.status]?.[0] || cur.status}</span>
                <span className="text-slate-500"> · model {cur.model === 'auto' ? 'Auto' : cur.model.replace(/^api:[^/]+\//, '')}</span></div>
              {cur.status === 'planning' && <div className="flex items-center gap-2 text-[13px] text-slate-400"><Loader2 size={14} className="animate-spin" />Making a plan…</div>}
              <ol className="space-y-1.5">
                {cur.steps.map((s) => (
                  <li key={s.n} className="rounded-lg border border-white/[.07] bg-[#0f151e]">
                    <button className="w-full flex items-start gap-2.5 px-3 py-2.5 text-left" onClick={() => setOpenStep(openStep === s.n ? null : s.n)} disabled={!s.result && !s.notes}>
                      <span className="mt-0.5"><StepIcon s={s.status} /></span>
                      <span className="bn flex-1 text-[13.5px]" dir="auto">{s.n}. {s.title}{s.attempts > 1 ? <span className="text-[11px] text-slate-500"> · tried {s.attempts}×</span> : null}</span>
                      {(s.result || s.notes) && <ChevronDown size={14} className={`mt-1 text-slate-500 transition-transform ${openStep === s.n ? 'rotate-180' : ''}`} />}
                    </button>
                    {openStep === s.n && (
                      <div className="px-3 pb-3 pl-9 space-y-2 text-[12.5px]">
                        {!!s.tools?.length && <div className="space-y-1">{s.tools.map((t, i) => (
                          <div key={i} className="rounded-md bg-black/30 px-2 py-1.5"><div className="flex items-center gap-1.5 text-slate-400"><Wrench size={12} />{t.tool}<span className="truncate text-slate-600">{t.args}</span></div>
                            <div className="bn text-slate-500 whitespace-pre-wrap break-words line-clamp-4" dir="auto">{t.output}</div></div>))}</div>}
                        {s.result && <div className="bn whitespace-pre-wrap break-words text-slate-300" dir="auto">{s.result}</div>}
                        {s.notes && <div className={s.status === 'done' ? 'text-emerald-300/80' : 'text-rose-300/80'}>Check: {s.notes}</div>}
                      </div>
                    )}
                  </li>
                ))}
              </ol>
              {cur.result && (
                <section className="rounded-xl border border-white/10 bg-[#121a26] p-4">
                  <div className="flex items-center text-[11px] uppercase tracking-wider text-slate-500 mb-1.5"><span className="flex-1">Result</span><SpeakButton text={cur.result} /></div>
                  <div className="bn whitespace-pre-wrap break-words text-[14px] leading-relaxed text-slate-100 select-text" dir="auto"><RichCode text={cur.result} /></div>
                </section>
              )}
              <details className="text-[12px] text-slate-500">
                <summary className="cursor-pointer">Activity log ({cur.log.length})</summary>
                <ul className="mt-1.5 space-y-0.5">{cur.log.map((l, i) => <li key={i}><span className="text-slate-600">{new Date(l.t * 1000).toLocaleTimeString()}</span> {l.text}</li>)}</ul>
              </details>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
