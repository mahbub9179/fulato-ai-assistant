import { HomeButton } from './HomeButton'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Ban, CalendarDays, CheckCircle2, ChevronDown, ChevronRight, Circle, CircleDashed, Clock, Compass, Loader2, Moon, Play, RotateCcw, ShieldCheck, Sun, Wrench, XCircle } from 'lucide-react'
import { api, post, toast } from './api'
import { ModelPicker, chatModel } from './ModelPicker'
import { useAutopilot, openAutopilot } from './overlays'
import { MicButton, SpeakButton } from './voice'
import { RichCode } from './Workspace'

export { useAutopilot, openAutopilot }

/** Autopilot: give FULATO a goal; it plans steps, runs them with its tools, checks each result and reports. */
type Step = { n: number; title: string; status: string; result: string; attempts: number; notes: string; tools?: { tool: string; args?: string; output: string }[] }
type Task = { id: string; goal: string; status: string; created: number; updated: number; model: string; steps: Step[]; result: string; log: { t: number; text: string }[] }
type Row = { id: string; goal: string; status: string; created: number; steps: number; done: number }

const OPEN = ['queued', 'planning', 'running']
const LABEL: Record<string, [string, string]> = {
  queued: ['Waiting', 'text-slate-400'], planning: ['Planning', 'text-sky-300'], running: ['Working', 'text-sky-300'],
  done: ['Done', 'text-emerald-300'], failed: ['Not finished', 'text-rose-300'], cancelled: ['Cancelled', 'text-slate-400'],
  interrupted: ['Interrupted', 'text-amber-300'],
}

function StepIcon({ s }: { s: string }) {
  if (s === 'done') return <CheckCircle2 size={16} className="text-emerald-400" />
  if (s === 'running') return <Loader2 size={16} className="text-sky-400 animate-spin" />
  if (s === 'failed') return <XCircle size={16} className="text-rose-400" />
  if (s === 'skipped') return <CircleDashed size={16} className="text-[var(--text-3)]" />
  return <Circle size={16} className="text-[var(--text-3)]" />
}

const HOW_STEPS = [
  ['1. Analyze Goal', 'understand intent & plan tools'],
  ['2. Step Execution', 'run tools autonomously'],
  ['3. Result Verification', 'check output & validate'],
  ['4. Done & Report', 'deliver final report'],
] as const

export function Autopilot() {
  const open = useAutopilot((s) => s.open)
  const [rows, setRows] = useState<Row[]>([])
  const [cur, setCur] = useState<Task | null>(null)
  const [goal, setGoal] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [openStep, setOpenStep] = useState<number | null>(null)
  const [briefing, setBriefing] = useState<{
    summary_text?: string
    date?: string
    voice_briefing?: boolean
    weather?: { city?: string; temp_c?: number; label?: string } | null
    reminders_count?: number
    notes_count?: number
    meetings_count?: number
    calendar_count?: number
  } | null>(null)
  const [routines, setRoutines] = useState<{ id: string; name: string; cadence: string; time: string; enabled: boolean }[]>([])
  const [prefs, setPrefs] = useState<{ quiet_start: number; quiet_end: number; voice_briefing: boolean }>({ quiet_start: 22, quiet_end: 7, voice_briefing: false })
  const curId = useRef('')

  const loadList = () => api<{ tasks: Row[] }>('/api/tasks').then((r) => setRows(r.tasks)).catch(() => {})
  const loadBriefing = () => {
    api('/api/briefing').then((b: any) => setBriefing(b)).catch(() => {})
    api('/api/routines').then((r: any) => {
      setRoutines(Array.isArray(r?.routines) ? r.routines : [])
      if (r?.prefs) setPrefs(r.prefs)
    }).catch(() => {})
  }
  const show = (id: string) => { curId.current = id; setOpenStep(null); api<Task>(`/api/tasks/${id}`).then(setCur).catch((e) => setErr(String(e.message || e))) }
  useEffect(() => { if (open) { loadList(); loadBriefing() } }, [open])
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
  const again = async () => { if (cur) { try { await post(`/api/tasks/${cur.id}/again`, {}); show(cur.id) } catch (e: any) { setErr(String(e.message || e)) } } }
  const cancel = async () => { if (cur) { try { await post(`/api/tasks/${cur.id}/cancel`, {}); show(cur.id) } catch (e: any) { setErr(String(e.message || e)) } } }

  const activeRunning = !!(cur && OPEN.includes(cur.status)) || rows.some((r) => OPEN.includes(r.status))

  return (
    <div className="ap-shell fixed inset-0 z-[56] flex flex-col pt-safe pb-safe" role="dialog" aria-label="Autopilot">
      <header className="ap-topbar win-pad shrink-0 h-14 flex items-center gap-3 px-3 sm:px-5">
        <HomeButton onClick={() => useAutopilot.setState({ open: false })} />
        <span className="w-8 h-8 rounded-xl bg-gradient-to-br from-[#2563eb]/15 to-[#6366f1]/20 border border-[#3b82f6]/25 grid place-items-center text-[#3b82f6] shrink-0">
          <Compass size={17} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="font-semibold text-[15px] text-[var(--text-1)] leading-tight">Autopilot</div>
          <div className="hidden md:block text-[12px] text-[var(--text-3)] truncate">
            Give a goal. FULATO plans the steps, does them with its tools, checks each result and reports.
          </div>
        </div>
        <div className={`hidden sm:inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[12px] font-medium shrink-0 ${activeRunning ? 'ap-status-busy' : 'ap-status-idle'}`}>
          <span className={`w-1.5 h-1.5 rounded-full bg-current ${activeRunning ? 'animate-pulse' : ''}`} />
          <span>{activeRunning ? 'Running task…' : 'System Idle, ready for tasks'}</span>
        </div>
      </header>

      <div className="flex-1 min-h-0 flex flex-col md:flex-row">
        <aside className="ap-side md:w-[310px] shrink-0 border-b md:border-b-0 md:border-r flex flex-col min-h-0 max-h-[42vh] md:max-h-none">
          <div className="p-3.5 space-y-2.5 border-b border-[var(--border-1)]">
            <div className="text-[11px] font-semibold tracking-wider uppercase text-[var(--text-3)]">New Autopilot Goal</div>
            <textarea
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              rows={3}
              dir="auto"
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  void start()
                }
              }}
              placeholder="For example: Find today's weather in Dhaka and save a note saying if I need an umbrella."
              className="ap-input bn"
            />
            <div className="flex items-center gap-2">
              <ModelPicker compact />
              <MicButton onText={(w) => setGoal((g) => (g.trim() ? g.trimEnd() + ' ' : '') + w)} />
              <button
                type="button"
                className="ap-btn ap-primary ml-auto"
                disabled={busy || goal.trim().length < 4}
                onClick={start}
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
                <span>Start Task</span>
              </button>
            </div>
            {err && <p className="text-[12.5px] text-rose-300">{err}</p>}
          </div>

          <div className="px-3.5 pt-3 pb-1.5 flex items-center justify-between">
            <span className="text-[11px] font-semibold tracking-wider uppercase text-[var(--text-3)]">Daily Briefing &amp; Routines</span>
            <span className="inline-flex items-center gap-1 text-[10px] font-medium text-[var(--text-3)]">
              <Moon size={10} />{String(prefs.quiet_start).padStart(2, '0')}:00–{String(prefs.quiet_end).padStart(2, '0')}:00
            </span>
          </div>
          <div className="px-3 pb-3 space-y-2.5 border-b border-[var(--border-1)]">
            {briefing?.summary_text && (
              <div className="stg-hero-card p-3 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="w-7 h-7 rounded-lg bg-[#2f7cf6]/15 text-[#2f7cf6] grid place-items-center shrink-0">
                      <Sun size={14} />
                    </span>
                    <div className="min-w-0">
                      <div className="text-[12px] font-semibold text-[var(--text-1)] truncate">
                        {briefing.weather ? `${briefing.weather.temp_c}°C · ${briefing.weather.label}` : 'Today’s Brief'}
                      </div>
                      <div className="text-[10.5px] text-[var(--text-3)] truncate">
                        {briefing.weather?.city || briefing.date || 'Live summary'}
                      </div>
                    </div>
                  </div>
                  <SpeakButton text={briefing.summary_text} />
                </div>

                <p className="text-[11.5px] leading-relaxed text-[var(--text-2)]">{briefing.summary_text}</p>

                <div className="flex flex-wrap items-center gap-1.5 text-[10.5px]">
                  {Boolean(briefing.calendar_count) && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#2f7cf6]/12 text-[#2f7cf6] font-medium">
                      <CalendarDays size={10} />{briefing.calendar_count} Calendar
                    </span>
                  )}
                  <span className="stg-badge !text-[10.5px]">{briefing.reminders_count ?? 0} Reminders</span>
                  <span className="stg-badge !text-[10.5px]">{briefing.notes_count ?? 0} Notes</span>
                </div>

                <div className="flex items-center justify-between gap-2 pt-2 border-t border-[var(--border-1)]">
                  <span className="text-[11px] text-[var(--text-2)]">Voice on open (quiet {String(prefs.quiet_start).padStart(2, '0')}:00–{String(prefs.quiet_end).padStart(2, '0')}:00)</span>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={prefs.voice_briefing}
                    aria-label="Voice briefing on open"
                    onClick={() => {
                      const next = { ...prefs, voice_briefing: !prefs.voice_briefing }
                      setPrefs(next)
                      post('/api/routines/prefs', next).catch(() => {})
                    }}
                    className={`shrink-0 h-5 w-9 rounded-full relative transition-colors ${prefs.voice_briefing ? 'bg-[#2f7cf6]' : 'bg-slate-500/35'}`}
                  >
                    <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${prefs.voice_briefing ? 'left-[18px]' : 'left-0.5'}`} />
                  </button>
                </div>
              </div>
            )}
            <div className="space-y-1.5">
              {routines.map((rt) => (
                <div key={rt.id} className="ap-card px-2.5 py-2 flex items-center gap-2">
                  <button
                    type="button"
                    role="switch"
                    aria-checked={rt.enabled}
                    aria-label={`Enable ${rt.name}`}
                    onClick={() => {
                      post('/api/routines/toggle', { id: rt.id, enabled: !rt.enabled })
                        .then((r: any) => setRoutines(Array.isArray(r?.routines) ? r.routines : []))
                        .catch(() => {})
                    }}
                    className={`shrink-0 h-4 w-7 rounded-full relative transition-colors ${rt.enabled ? 'bg-[#2f7cf6]' : 'bg-slate-500/35'}`}
                  >
                    <span className={`absolute top-0.5 h-3 w-3 rounded-full bg-white shadow transition-all ${rt.enabled ? 'left-[14px]' : 'left-0.5'}`} />
                  </button>
                  <span className="flex-1 min-w-0 truncate text-[12px] font-medium text-[var(--text-1)]">{rt.name}</span>
                  <span className="inline-flex items-center gap-0.5 text-[10px] font-mono text-[var(--text-3)] shrink-0">
                    <Clock size={9} />{rt.time}
                  </span>
                  <button
                    type="button"
                    className="h-6 px-2 rounded-md text-[11px] font-semibold bg-[#2f7cf6]/12 text-[#2f7cf6] hover:bg-[#2f7cf6] hover:text-white transition-colors shrink-0"
                    onClick={() => {
                      if (rt.id === 'morning_digest') {
                        post('/api/routines/run', { id: rt.id })
                          .then((r: any) => {
                            if (r?.briefing) setBriefing(r.briefing)
                            toast('Daily briefing updated')
                          })
                          .catch((e: any) => toast(String(e?.message || e), false))
                      } else {
                        setGoal(rt.id === 'daily_focus' ? 'Create a concise prioritized Daily Focus Plan from my reminders and notes.' : rt.id === 'weekly_summary' ? 'Summarize my recent notes, meetings, and upcoming priorities for this week.' : 'Find the latest top 5 updates on AI assistants and summarize them briefly.')
                      }
                    }}
                  >
                    Run
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="px-3.5 pt-3 pb-1.5 text-[11px] font-semibold tracking-wider uppercase text-[var(--text-3)]">
            History
          </div>
          <div className="flex-1 min-h-0 overflow-y-auto scroll-thin px-3 pb-3 space-y-2">
            {!rows.length && <p className="p-2 text-[12.5px] text-[var(--text-3)]">No tasks yet.</p>}
            {rows.map((r) => {
              const active = cur?.id === r.id
              return (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => show(r.id)}
                  className={`ap-card w-full text-left px-3 py-2.5 flex items-center gap-2 transition ${active ? 'ap-card-active' : 'hover:border-[var(--border-2)]'}`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="bn text-[13px] font-semibold text-[var(--text-1)] line-clamp-2 leading-snug" dir="auto">{r.goal}</div>
                    <div className="text-[11px] mt-1 flex flex-wrap items-center gap-1.5">
                      <span className={`font-medium ${LABEL[r.status]?.[1] || 'text-[var(--text-2)]'}`}>
                        {r.status === 'done' ? '✓ ' : ''}{LABEL[r.status]?.[0] || r.status}
                      </span>
                      <span className="text-[var(--text-3)]">
                        · {r.done}/{r.steps} steps · {new Date(r.created * 1000).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })}
                      </span>
                    </div>
                  </div>
                  <ChevronRight size={14} className="text-[var(--text-3)] shrink-0" />
                </button>
              )
            })}
          </div>
        </aside>

        <main className="ap-canvas flex-1 min-w-0 min-h-0 overflow-y-auto scroll-thin">
          {!cur ? (
            <div className="min-h-full flex flex-col items-center justify-center p-6 sm:p-10 text-center">
              <div className="mb-5">
                <svg viewBox="0 0 96 96" className="w-20 h-20 mx-auto" aria-hidden="true">
                  <defs>
                    <linearGradient id="ap-compass-grad" x1="0" y1="0" x2="1" y2="1">
                      <stop offset="0%" stopColor="#3b82f6" />
                      <stop offset="100%" stopColor="#6366f1" />
                    </linearGradient>
                  </defs>
                  <circle cx="48" cy="48" r="38" fill="none" stroke="url(#ap-compass-grad)" strokeOpacity="0.22" strokeWidth="1.5" strokeDasharray="4 4" />
                  <circle cx="48" cy="48" r="28" fill="url(#ap-compass-grad)" fillOpacity="0.10" stroke="url(#ap-compass-grad)" strokeOpacity="0.45" strokeWidth="1.5" />
                  <circle cx="48" cy="10" r="3" fill="#60a5fa" />
                  <circle cx="48" cy="86" r="3" fill="#818cf8" />
                  <circle cx="10" cy="48" r="3" fill="#60a5fa" />
                  <circle cx="86" cy="48" r="3" fill="#818cf8" />
                  <polygon points="58,38 42,42 38,58 54,54" fill="url(#ap-compass-grad)" />
                  <polygon points="58,38 48,48 42,42" fill="#93c5fd" />
                  <circle cx="48" cy="48" r="2.5" fill="#ffffff" />
                </svg>
              </div>
              <h2 className="text-[22px] sm:text-[24px] font-semibold text-[var(--text-1)] tracking-tight">
                Autopilot is ready for your task
              </h2>
              <p className="text-[13.5px] text-[var(--text-3)] mt-1.5 max-w-md">
                Enter a goal on the left to begin autonomous execution.
              </p>

              <div className="ap-card w-full max-w-[680px] p-5 sm:p-6 mt-7 text-center space-y-4">
                <div className="inline-flex w-9 h-9 rounded-full bg-[#3b82f6]/12 border border-[#3b82f6]/20 items-center justify-center text-[#3b82f6] mx-auto">
                  <ShieldCheck size={18} />
                </div>
                <div className="space-y-1.5">
                  <h3 className="text-[15px] font-semibold text-[var(--text-1)]">How Autopilot works</h3>
                  <p className="text-[12.5px] text-[var(--text-3)] leading-relaxed max-w-lg mx-auto">
                    Each step runs with the same tools as the chat and is checked against what the tools really returned.
                    A step that fails is tried once more; then the task stops and says why.
                    Actions on this PC still need the owner&apos;s OK.
                  </p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 pt-2 text-left">
                  {HOW_STEPS.map(([title, desc], idx) => (
                    <div key={title} className="relative rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3">
                      <div className="text-[12px] font-semibold text-[var(--text-1)] leading-snug">{title}</div>
                      <div className="text-[11px] text-[var(--text-3)] mt-0.5 leading-snug">{desc}</div>
                      {idx < HOW_STEPS.length - 1 && (
                        <ArrowRight size={12} className="hidden sm:block absolute -right-2 top-1/2 -translate-y-1/2 text-[var(--text-3)] bg-[var(--surface-solid)] rounded-full" />
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="max-w-3xl mx-auto p-4 sm:p-6 space-y-4">
              <div className="flex items-start gap-3">
                <h2 className="bn flex-1 text-[18px] font-semibold text-[var(--text-1)]" dir="auto">{cur.goal}</h2>
                {OPEN.includes(cur.status) && <button className="ap-btn" onClick={cancel}><Ban size={14} />Cancel</button>}
                {['failed', 'cancelled', 'interrupted'].includes(cur.status) && <button className="ap-btn" title="Go on from the first step that is not done" onClick={again}><RotateCcw size={14} />Try again</button>}
              </div>
              <div className="text-[12.5px]">
                <span className={`font-medium ${LABEL[cur.status]?.[1] || 'text-[var(--text-2)]'}`}>{LABEL[cur.status]?.[0] || cur.status}</span>
                <span className="text-[var(--text-3)]"> · model {cur.model === 'auto' ? 'Auto' : cur.model.replace(/^api:[^/]+\//, '')}</span>
              </div>
              {cur.status === 'planning' && (
                <div className="flex items-center gap-2 text-[13px] text-[var(--text-3)]">
                  <Loader2 size={14} className="animate-spin text-[#3b82f6]" />Making a plan…
                </div>
              )}
              <ol className="space-y-2">
                {cur.steps.map((s) => (
                  <li key={s.n} className="ap-card overflow-hidden">
                    <button
                      type="button"
                      className="w-full flex items-start gap-2.5 px-3.5 py-2.5 text-left"
                      onClick={() => setOpenStep(openStep === s.n ? null : s.n)}
                      disabled={!s.result && !s.notes}
                    >
                      <span className="mt-0.5"><StepIcon s={s.status} /></span>
                      <span className="bn flex-1 text-[13.5px] font-medium text-[var(--text-1)]" dir="auto">
                        {s.n}. {s.title}{s.attempts > 1 ? <span className="text-[11px] text-[var(--text-3)] font-normal"> · tried {s.attempts}×</span> : null}
                      </span>
                      {(s.result || s.notes) && <ChevronDown size={14} className={`mt-1 text-[var(--text-3)] transition-transform ${openStep === s.n ? 'rotate-180' : ''}`} />}
                    </button>
                    {openStep === s.n && (
                      <div className="px-3.5 pb-3 pl-10 space-y-2 text-[12.5px] border-t border-[var(--border-1)] pt-2.5">
                        {!!s.tools?.length && <div className="space-y-1.5">{s.tools.map((t, i) => (
                          <div key={i} className="rounded-lg bg-[var(--surface-2)] border border-[var(--border-1)] px-2.5 py-2">
                            <div className="flex items-center gap-1.5 text-[var(--text-2)] font-medium"><Wrench size={12} />{t.tool}<span className="truncate text-[var(--text-3)] font-normal">{t.args}</span></div>
                            <div className="bn text-[var(--text-3)] whitespace-pre-wrap break-words line-clamp-4 mt-1" dir="auto">{t.output}</div>
                          </div>))}</div>}
                        {s.result && <div className="bn whitespace-pre-wrap break-words text-[var(--text-2)]" dir="auto">{s.result}</div>}
                        {s.notes && <div className={s.status === 'done' ? 'text-emerald-300' : 'text-rose-300'}>Check: {s.notes}</div>}
                      </div>
                    )}
                  </li>
                ))}
              </ol>
              {cur.result && (
                <section className="ap-card p-4">
                  <div className="flex items-center text-[11px] font-semibold uppercase tracking-wider text-[var(--text-3)] mb-2"><span className="flex-1">Result</span><SpeakButton text={cur.result} /></div>
                  <div className="bn whitespace-pre-wrap break-words text-[14px] leading-relaxed text-[var(--text-1)] select-text" dir="auto"><RichCode text={cur.result} /></div>
                </section>
              )}
              <details className="text-[12px] text-[var(--text-3)]">
                <summary className="cursor-pointer font-medium">Activity log ({cur.log.length})</summary>
                <ul className="mt-1.5 space-y-0.5">{cur.log.map((l, i) => <li key={i}><span className="opacity-70">{new Date(l.t * 1000).toLocaleTimeString()}</span> {l.text}</li>)}</ul>
              </details>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
