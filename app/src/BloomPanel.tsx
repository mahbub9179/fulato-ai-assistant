import { AnimatePresence, motion } from 'framer-motion'
import { Capacitor } from '@capacitor/core'
import { Check, ChevronDown, Download, GraduationCap, History, Loader2, Monitor, Play, Send, Smartphone, Square, Trash2, Undo2, Upload, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, isNative, post, toast, useStore } from './api'
import { PilotOverlay, sendFile, takeFile } from './bloom'
import { askText, sure } from './ConfirmDialog'

type Options = { aloud: boolean; see: boolean; ask_first: boolean; mouse_pauses: boolean; offline: boolean; on_camera: boolean }
type Row = { id: string; at: number; what: string; steps: string[]; result: string; state: string; undone: boolean; can_undo: boolean }
type Lesson = { id: string; name: string; at: number; steps: number }
export type BloomJob = { id: string; name: string; what: string; state: string; step: string; question: string; result: string; background: boolean; began: number }
type Shared = { id: string; name: string; size: number; at: number }
type State = { options: Options; history: Row[]; jobs: BloomJob[]; lessons: Lesson[]; learning: string; files: Shared[]; windows: boolean }
type Offline = { model: string; hears: boolean; why?: string }

const SWITCHES: [keyof Options, string, string][] = [
  ['aloud', 'Explain everything aloud', 'For people who are blind or see badly. Bloom describes the screen, reads every message back and uses sounds. It can do the same for everybody; here it only says more.'],
  ['ask_first', 'Ask before it sends, deletes or pays', 'Bloom reads out what it is about to do and waits for your yes.'],
  ['mouse_pauses', 'Your mouse comes first', 'Move the mouse and Bloom waits. It goes on when you stop.'],
  ['see', 'See the screen while you talk', 'Bloom already knows what you point at. Pictures go only to the AI you chose, and only while Bloom is on.'],
  ['on_camera', 'Show the flower in recordings', 'Off keeps Bloom out of screenshots and screen sharing.'],
  ['offline', 'Work without the internet', 'Uses an AI on this PC to hear, see and click. Slower, and nothing leaves the PC.'],
]

const size = (n: number) => (n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1000))} KB`)
const when = (t: number) => {
  const d = new Date(t * 1000), today = new Date().toDateString() === d.toDateString()
  return d.toLocaleString([], today ? { hour: 'numeric', minute: '2-digit' } : { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

function Group({ icon: Icon, title, note, right, children }: { icon: any; title: string; note?: string; right?: any; children: any }) {
  return (
    <div className="stg-card p-4">
      <div className="flex items-start gap-3">
        <span className="stg-icon-badge mt-0.5" aria-hidden="true"><Icon size={14} strokeWidth={1.9} /></span>
        <div className="min-w-0 flex-1">
          <h4 className="text-[13px] font-semibold text-[var(--text-1)] leading-snug">{title}</h4>
          {note && <p className="text-[12px] text-[var(--text-3)] leading-snug mt-0.5">{note}</p>}
        </div>
        {right && <div className="shrink-0">{right}</div>}
      </div>
      {children}
    </div>
  )
}

const Line = ({ children }: { children: any }) => <li className="flex items-center gap-3 py-2.5 border-t border-[var(--border-1)] first:border-t-0">{children}</li>

/** Bloom's switches, what it learned, what it did and the files between PC and phone. For the owner of the PC. */
export default function BloomPanel({ Toggle }: { Toggle: (p: { on: boolean; set: (v: boolean) => void; label: string }) => any }) {
  const conn = useStore((s) => s.conn)
  const [s, setS] = useState<State | null>(null)
  const [off, setOff] = useState<Offline | null>(null)
  const [busy, setBusy] = useState('')
  const [all, setAll] = useState(false)
  const [open, setOpen] = useState('')
  const pick = useRef<HTMLInputElement>(null)

  const load = useCallback(() => { api<State>('/api/pilot/bloom').then(setS).catch(() => {}) }, [])
  useEffect(() => {
    load()
    let t = 0
    const on = (e: Event) => {
      if (!['job', 'ask', 'learning', 'file', 'done', 'stopped'].includes((e as CustomEvent).detail?.phase)) return
      window.clearTimeout(t)
      t = window.setTimeout(load, 250)
    }
    window.addEventListener('fulato:pilot-event', on)
    return () => { window.clearTimeout(t); window.removeEventListener('fulato:pilot-event', on) }
  }, [load])
  const offline = !!s?.options.offline
  useEffect(() => { if (offline) api<Offline>('/api/pilot/offline').then(setOff).catch(() => {}) }, [offline])

  const act = async (key: string, go: () => Promise<any>) => {
    if (busy) return
    setBusy(key)
    try {
      const r = await go()
      if (r?.options) setS(r)
      if (r?.error) toast(r.error, false)
      else if (r?.text) toast(r.text)
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy('')
    }
  }
  const learn = async () => {
    if (s?.learning) return act('learn', () => post('/api/pilot/learn', { on: false }))
    const name = await askText('What is this task called?', 'For example: weekly report', 'Show Bloom')
    if (name) act('learn', () => post('/api/pilot/learn', { on: true, name }))
  }

  if (!s) return <div className="stg-card p-4 h-40 grid place-items-center text-[var(--text-3)]"><Loader2 size={16} className="animate-spin" aria-label="Loading" /></div>
  const rows = all ? s.history : s.history.slice(0, 5)
  return (
    <div className="space-y-3" data-bloom>
      <AnimatePresence initial={false}>
        {s.jobs.length > 0 && (
          <motion.div key="jobs" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
            <Group icon={Loader2} title="Working now">
              <ul className="mt-2">
                {s.jobs.map((j) => (
                  <Line key={j.id}>
                    <div className="min-w-0 flex-1">
                      <div className="text-[13px] text-[var(--text-1)] truncate">{j.what}</div>
                      <div className="text-[12px] text-[var(--text-3)] truncate">{j.question || j.step || 'Starting'}</div>
                    </div>
                    <button type="button" className="btn !h-8 !px-3 text-xs" disabled={!!busy} onClick={() => act('stop' + j.id, () => post(`/api/pilot/jobs/${j.id}/stop`, {}))}><Square size={11} />Stop</button>
                  </Line>
                ))}
              </ul>
            </Group>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="stg-card px-4 py-2">
        <ul>
          {SWITCHES.map(([k, title, note]) => (
            <Line key={k}>
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-medium text-[var(--text-1)] leading-snug">{title}</div>
                <div className="text-[12px] text-[var(--text-3)] leading-snug mt-0.5">
                  {k === 'offline' && offline && off ? (off.model ? `${off.model} sees and clicks.${off.hears ? '' : ' Speech recognition is not installed yet, so type your request.'}` : off.why || 'No AI that can see is installed. Add one under Local models.') : note}
                </div>
              </div>
              {k === 'ask_first' && s.options.aloud
                ? <span className="text-[12px] text-[var(--text-3)] shrink-0">Always on</span>
                : <Toggle on={s.options[k]} label={title} set={(v) => act(k, () => post('/api/pilot/options', { [k]: v }))} />}
            </Line>
          ))}
        </ul>
        {s.windows && <p className="border-t border-[var(--border-1)] py-2.5 text-[12px] text-[var(--text-3)]">Press <kbd className="font-semibold text-[var(--text-2)]">Ctrl + Alt + B</kbd> in any program to start or stop Bloom. Esc twice stops what it is doing.</p>}
      </div>

      {s.windows && (
        <Group icon={GraduationCap} title="Tasks you taught it" note={s.learning || s.lessons.length > 0 ? undefined : 'Do a task once while Bloom watches. Later one sentence is enough. Passwords are never kept.'}
          right={!s.learning && s.lessons.length > 0 && <button type="button" className="btn !h-8 !px-3 text-xs" disabled={!!busy} onClick={learn}>Teach a task</button>}>
          {s.learning ? (
            <div className="mt-3 flex items-center gap-3 rounded-xl px-3 py-2.5 bg-rose-500/10">
              <span className="h-2 w-2 rounded-full bg-rose-500 animate-pulse shrink-0" aria-hidden="true" />
              <div className="min-w-0 flex-1 text-[12.5px] text-[var(--text-1)]">Watching “{s.learning}”. Do the task now, on this PC.</div>
              <button type="button" className="btn btn-primary !h-8 !px-3 text-xs" disabled={!!busy} onClick={learn}><Check size={13} />Finished</button>
            </div>
          ) : s.lessons.length === 0 ? (
            <button type="button" className="btn mt-3 !h-9 !px-3.5 text-xs" disabled={!!busy} onClick={learn}><GraduationCap size={14} />Teach a task</button>
          ) : (
            <ul className="mt-2">
              {s.lessons.map((l) => (
                <Line key={l.id}>
                  <div className="min-w-0 flex-1">
                    <div className="text-[13px] text-[var(--text-1)] truncate">{l.name}</div>
                    <div className="text-[12px] text-[var(--text-3)]">{l.steps} {l.steps === 1 ? 'step' : 'steps'}</div>
                  </div>
                  <button type="button" className="btn !h-8 !px-3 text-xs" disabled={!!busy} onClick={() => act('run' + l.id, () => post(`/api/pilot/lessons/${l.id}/run`, {}))}><Play size={12} />Do it</button>
                  <button type="button" className="btn !h-8 !w-8 !p-0" aria-label={`Delete ${l.name}`} title="Delete" disabled={!!busy}
                    onClick={async () => { if (await sure(`Delete “${l.name}”? Bloom forgets this task.`)) act('del' + l.id, () => api(`/api/pilot/lessons/${l.id}`, { method: 'DELETE' })) }}><Trash2 size={13} /></button>
                </Line>
              ))}
            </ul>
          )}
        </Group>
      )}

      <Group icon={Smartphone} title="Between PC and phone" note={isNative ? 'Files from your PC wait here for a day.' : 'Say “send this file to my phone”, or open this page on the phone. Files from the phone land in Downloads, From my phone.'}
        right={isNative && (
          <>
            <input ref={pick} type="file" className="hidden" onChange={(e) => {
              const f = e.target.files?.[0]
              e.target.value = ''
              if (f) act('up', () => sendFile('/api/pilot/files', f).then((r) => ({ text: `${r.name} is on your PC, in Downloads.` })))
            }} />
            <button type="button" className="btn !h-8 !px-3 text-xs" disabled={!!busy} onClick={() => pick.current?.click()}>{busy === 'up' ? <Loader2 size={13} className="animate-spin" /> : <Upload size={13} />}Send to PC</button>
          </>
        )}>
        {s.files.length > 0 && (
          <ul className="mt-2">
            {s.files.map((f) => (
              <Line key={f.id}>
                <div className="min-w-0 flex-1">
                  <div className="text-[13px] text-[var(--text-1)] truncate">{f.name}</div>
                  <div className="text-[12px] text-[var(--text-3)]">{size(f.size)}, {when(f.at)}</div>
                </div>
                {isNative
                  ? <button type="button" className="btn !h-8 !px-3 text-xs" disabled={!!busy || !conn} onClick={() => act('get' + f.id, () => takeFile(`/api/pilot/files/${f.id}`, f.name).then(() => ({ text: `${f.name} is saved on this phone.` })))}>{busy === 'get' + f.id ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />}Save</button>
                  : <span className="text-[12px] text-[var(--text-3)] inline-flex items-center gap-1.5"><Send size={12} />Ready</span>}
              </Line>
            ))}
          </ul>
        )}
      </Group>

      <Group icon={History} title="What Bloom did" note={s.history.length ? undefined : 'Everything Bloom does is listed here, and much of it can be undone.'}
        right={s.history.length > 0 && <button type="button" className="btn !h-8 !px-3 text-xs" disabled={!!busy} onClick={async () => { if (await sure('Clear this list? What is in it can then no longer be undone.')) act('clear', () => post('/api/pilot/history/clear', {})) }}>Clear</button>}>
        {rows.length > 0 && (
          <ul className="mt-2">
            {rows.map((r) => (
              <li key={r.id} className="py-2.5 border-t border-[var(--border-1)] first:border-t-0">
                <div className="flex items-center gap-3">
                  <button type="button" className="min-w-0 flex-1 text-left" aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? '' : r.id)}>
                    <span className={`block text-[13px] truncate ${r.undone ? 'line-through text-[var(--text-3)]' : 'text-[var(--text-1)]'}`}>{r.what}</span>
                    <span className="block text-[12px] text-[var(--text-3)]">{when(r.at)}{r.undone ? ', undone' : r.state === 'stopped' ? ', stopped' : r.state === 'failed' ? ', not done' : ''}</span>
                  </button>
                  {r.can_undo && <button type="button" className="btn !h-8 !px-3 text-xs" disabled={!!busy} onClick={() => act('undo' + r.id, () => post('/api/pilot/undo', { id: r.id }))}><Undo2 size={13} />Undo</button>}
                  <ChevronDown size={14} className={`text-[var(--text-3)] transition-transform ${open === r.id ? 'rotate-180' : ''}`} aria-hidden="true" />
                </div>
                {open === r.id && (
                  <div className="mt-2 text-[12px] leading-relaxed text-[var(--text-2)] space-y-1 [overflow-wrap:anywhere]">
                    {r.steps.length > 0 && <ol className="list-decimal pl-5 space-y-0.5">{r.steps.map((x, i) => <li key={i}>{x}</li>)}</ol>}
                    {r.result && <p>{r.result}</p>}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
        {s.history.length > 5 && <button type="button" className="mt-1 text-[12px] text-[var(--text-2)] hover:text-[var(--text-1)] py-1.5" onClick={() => setAll(!all)}>{all ? 'Show less' : `Show all`}</button>}
      </Group>
    </div>
  )
}

type Reach = { available: boolean; hands: boolean; notes: boolean }

/** On the phone: what Bloom may do in other apps. Both are switched on in Android itself. */
export function PhoneReach() {
  const [r, setR] = useState<Reach | null>(null)
  useEffect(() => {
    if (!isNative || !Capacitor.isPluginAvailable('PilotOverlay')) return
    const look = () => { PilotOverlay.reach().then(setR).catch(() => setR(null)) }
    look()
    document.addEventListener('visibilitychange', look)
    return () => document.removeEventListener('visibilitychange', look)
  }, [])
  if (!r?.available) return null
  const rows: [keyof Reach, string, string, string][] = [
    ['hands', 'Use other apps', 'Bloom reads the screen, taps, types and scrolls for you. Only while it does a task you asked for.',
      'Android shows a warning about full control. Bloom reads the screen only while it does a task you gave it, never fills in passwords, and asks before it sends, deletes or pays. What is on the screen goes to the AI you chose.'],
    ['notes', 'Read and answer notifications', 'Say “read my messages” or “answer Sam, I am on my way”.',
      'Bloom reads notifications only when you ask for them, and asks before it sends an answer. What it reads goes to the AI you chose.'],
  ]
  return (
    <div className="stg-card px-4 py-2">
      <ul>
        {rows.map(([k, title, note, why]) => (
          <Line key={k}>
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-medium text-[var(--text-1)] leading-snug">{title}</div>
              <div className="text-[12px] text-[var(--text-3)] leading-snug mt-0.5">{note}</div>
            </div>
            <button type="button" className={`btn !h-9 !px-3.5 text-xs ${r[k] ? '' : 'btn-primary'}`} onClick={async () => {
              if (r[k] || await sure(`Let Bloom ${k === 'hands' ? 'use other apps' : 'read your notifications'}? ${why}`)) PilotOverlay.openReach({ what: k }).catch(() => toast('Open the Android settings and look for FULATO.', false))
            }}>{r[k] ? <><Check size={13} />On</> : 'Turn on'}</button>
          </Line>
        ))}
      </ul>
    </div>
  )
}

/** The question before Bloom sends, deletes or pays, and the task it is learning. Shown wherever you are in the app. */
export function BloomAsks() {
  const [q, setQ] = useState<{ id: string; text: string } | null>(null)
  const [learning, setLearning] = useState('')
  useEffect(() => {
    const on = (e: Event) => {
      const m = (e as CustomEvent).detail || {}
      if (m.phase === 'ask') setQ({ id: m.job?.id || '', text: m.question || '' })
      else if (m.phase === 'job' && m.job?.state !== 'asking') setQ((old) => (old?.id === m.job?.id ? null : old))
      else if (m.phase === 'learning') setLearning(m.active ? m.name : '')
    }
    window.addEventListener('fulato:pilot-event', on)
    return () => window.removeEventListener('fulato:pilot-event', on)
  }, [])
  const say = (yes: boolean) => { if (q) post('/api/pilot/answer', { yes, id: q.id }).catch((e) => toast(String(e?.message || e), false)); setQ(null) }
  return (
    <AnimatePresence>
      {q?.text && (
        <motion.div key="q" role="alertdialog" aria-label="Bloom asks" className="bloom-ask" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 10 }}>
          <p>{q.text}</p>
          <div>
            <button type="button" className="btn !h-9 !px-4 text-[13px]" onClick={() => say(false)}><X size={14} />No</button>
            <button type="button" className="btn btn-primary !h-9 !px-4 text-[13px]" onClick={() => say(true)}><Check size={14} />Yes</button>
          </div>
        </motion.div>
      )}
      {!q?.text && learning && (
        <motion.div key="l" role="status" className="bloom-ask" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 10 }}>
          <p><Monitor size={14} className="inline -mt-0.5 mr-2" aria-hidden="true" />Bloom is watching “{learning}”</p>
          <div><button type="button" className="btn btn-primary !h-9 !px-4 text-[13px]" onClick={() => post('/api/pilot/learn', { on: false }).then((r) => toast(r.text)).catch((e) => toast(String(e?.message || e), false))}><Check size={14} />Finished</button></div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
