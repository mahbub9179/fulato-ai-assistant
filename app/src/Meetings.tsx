/** Live Meeting, Lecture & Call Copilot (Task T6). */
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  CheckCircle2, Clock, Download, FileText, ListChecks, Loader2, MessageSquare,
  Mic, Plus, Search, Send, Sparkles, Square, Trash2, X,
} from 'lucide-react'
import { api, isStandaloneConn, post, toast, useStore } from './api'
import { useMeetings } from './overlays'
import { chatModel } from './ModelPicker'

type MeetingSummaryItem = {
  id: string
  title: string
  created_at: number
  updated_at: number
  segments: number
  has_summary: boolean
}

type Segment = { t: number; speaker: string; text: string }
type ActionItem = { text: string; owner?: string; due?: string; sent_to_tasks?: boolean }
type Summary = {
  executive?: string
  decisions?: string[]
  questions?: string[]
  actions?: ActionItem[]
  model?: string
}
type MeetingDoc = {
  id: string
  title: string
  created_at: number
  updated_at: number
  segments: Segment[]
  summary: Summary | null
}

const LOCAL_KEY = 'fulato.standalone_meetings_v1'
function loadLocal(): MeetingDoc[] {
  try {
    const raw = JSON.parse(localStorage.getItem(LOCAL_KEY) || '[]')
    return Array.isArray(raw) ? raw : []
  } catch {
    return []
  }
}
function saveLocal(list: MeetingDoc[]) {
  try {
    localStorage.setItem(LOCAL_KEY, JSON.stringify(list.slice(0, 40)))
  } catch {}
}

export default function Meetings() {
  const close = () => useMeetings.setState({ open: false })
  const standalone = isStandaloneConn(useStore((s) => s.conn))

  const [list, setList] = useState<MeetingSummaryItem[]>([])
  const [filter, setFilter] = useState('')
  const [active, setActive] = useState<MeetingDoc | null>(null)
  const [newTitle, setNewTitle] = useState('')
  const [noteDraft, setNoteDraft] = useState('')
  const [askQ, setAskQ] = useState('')
  const [askAns, setAskAns] = useState('')
  const [asking, setAsking] = useState(false)
  const [recording, setRecording] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [busy, setBusy] = useState(false)
  const recRef = useRef<any>(null)
  const timerRef = useRef<number | undefined>(undefined)

  const refreshList = async () => {
    if (standalone) {
      const docs = loadLocal()
      setList(docs.map((d) => ({
        id: d.id, title: d.title, created_at: d.created_at, updated_at: d.updated_at,
        segments: d.segments.length, has_summary: Boolean(d.summary),
      })))
      return
    }
    try {
      const r = await api<{ meetings: MeetingSummaryItem[] }>('/api/meetings')
      setList(r.meetings || [])
    } catch {
      setList([])
    }
  }

  useEffect(() => {
    refreshList()
    const onEsc = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }
    window.addEventListener('keydown', onEsc)
    return () => {
      window.removeEventListener('keydown', onEsc)
      if (timerRef.current) window.clearInterval(timerRef.current)
      try { recRef.current?.abort() } catch {}
    }
  }, [])

  const filteredList = useMemo(() => {
    const q = filter.trim().toLowerCase()
    return q ? list.filter((m) => m.title.toLowerCase().includes(q)) : list
  }, [list, filter])

  const openDoc = async (id: string) => {
    setAskAns(''); setAskQ('')
    if (standalone) {
      setActive(loadLocal().find((d) => d.id === id) || null)
      return
    }
    try {
      setActive(await api<MeetingDoc>(`/api/meetings/${id}`))
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const create = async (presetTitle?: string) => {
    const title = (presetTitle ?? newTitle).trim() || `Meeting · ${new Date().toLocaleDateString([], { month: 'short', day: 'numeric' })} ${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
    setNewTitle('')
    setAskAns(''); setAskQ('')
    if (standalone) {
      const now = Date.now() / 1000
      const doc: MeetingDoc = { id: Math.random().toString(16).slice(2, 14).padEnd(12, '0'), title, created_at: now, updated_at: now, segments: [], summary: null }
      const next = [doc, ...loadLocal()]
      saveLocal(next)
      setActive(doc)
      refreshList()
      return
    }
    try {
      const doc = await post('/api/meetings', { title })
      setActive(doc)
      refreshList()
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const appendSegment = async (text: string, speaker = 'Speaker') => {
    const clean = text.trim()
    if (!clean || !active) return
    if (standalone) {
      const docs = loadLocal()
      const idx = docs.findIndex((d) => d.id === active.id)
      const seg: Segment = { t: Date.now() / 1000, speaker, text: clean }
      const updated = { ...active, updated_at: Date.now() / 1000, segments: [...active.segments, seg] }
      if (idx >= 0) docs[idx] = updated
      else docs.unshift(updated)
      saveLocal(docs)
      setActive(updated)
      refreshList()
      return
    }
    try {
      const updated = await post(`/api/meetings/${active.id}/segment`, { text: clean, speaker })
      setActive(updated)
      refreshList()
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const toggleRecording = () => {
    if (recording) {
      setRecording(false)
      if (timerRef.current) window.clearInterval(timerRef.current)
      try { recRef.current?.stop() } catch {}
      recRef.current = null
      return
    }
    if (!active) {
      toast('Create or select a meeting first.', false)
      return
    }
    const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) {
      toast('Live browser speech recognition is not supported here. Add notes manually below.', false)
      return
    }
    try {
      const sr = new SR()
      sr.continuous = true
      sr.interimResults = false
      sr.lang = navigator.language || 'en-US'
      sr.onresult = (ev: any) => {
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          if (ev.results[i]?.isFinal) {
            const t = String(ev.results[i][0]?.transcript || '').trim()
            if (t) appendSegment(t, 'Live Mic')
          }
        }
      }
      sr.onerror = () => {
        setRecording(false)
        if (timerRef.current) window.clearInterval(timerRef.current)
      }
      sr.onend = () => {
        setRecording(false)
        if (timerRef.current) window.clearInterval(timerRef.current)
      }
      recRef.current = sr
      setElapsed(0)
      setRecording(true)
      timerRef.current = window.setInterval(() => setElapsed((s) => s + 1), 1000)
      sr.start()
    } catch {
      toast('Could not start microphone transcription.', false)
    }
  }

  const summarize = async () => {
    if (!active || busy) return
    setBusy(true)
    try {
      if (standalone) {
        const transcript = active.segments.map((s) => `${s.speaker}: ${s.text}`).join('\n')
        const r = await post('/api/command', {
          text: `Summarize this meeting transcript concisely (executive summary, key decisions, action items):\n\n${transcript}`,
          speak: false,
          model: chatModel(),
        })
        const updated = { ...active, summary: { executive: String(r?.reply || ''), decisions: [], actions: [] } }
        const docs = loadLocal().map((d) => (d.id === active.id ? updated : d))
        saveLocal(docs)
        setActive(updated)
      } else {
        setActive(await post(`/api/meetings/${active.id}/summarize`, { model: chatModel() }))
      }
      refreshList()
      toast('Meeting intelligence updated')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const askMeeting = async () => {
    if (!active || !askQ.trim() || asking) return
    setAsking(true); setAskAns('')
    try {
      if (standalone) {
        const transcript = active.segments.map((s) => `${s.speaker}: ${s.text}`).join('\n')
        const r = await post('/api/command', { text: `Answer strictly from this meeting transcript:\n\n${transcript}\n\nQuestion: ${askQ.trim()}`, speak: false, model: chatModel() })
        setAskAns(String(r?.reply || ''))
      } else {
        const r = await post(`/api/meetings/${active.id}/ask`, { question: askQ.trim(), model: chatModel() })
        setAskAns(String(r?.answer || ''))
      }
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setAsking(false)
    }
  }

  const pushTask = async (idx: number) => {
    if (!active || standalone) return
    try {
      setActive(await post(`/api/meetings/${active.id}/action-to-task`, { index: idx }))
      toast('Added to Tasks')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const exportMd = async () => {
    if (!active) return
    let md = ''
    if (standalone) {
      md = `# ${active.title}\n\n${active.summary?.executive ? `## Summary\n${active.summary.executive}\n\n` : ''}## Transcript\n` +
        active.segments.map((s) => `- **${s.speaker}:** ${s.text}`).join('\n')
    } else {
      const r = await api<{ markdown: string }>(`/api/meetings/${active.id}/markdown`)
      md = r.markdown || ''
    }
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${active.title.replace(/[^a-z0-9_-]+/gi, '-').slice(0, 40) || 'meeting'}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  const drop = async (id: string) => {
    if (!confirm('Delete this meeting and transcript?')) return
    if (standalone) {
      saveLocal(loadLocal().filter((d) => d.id !== id))
    } else {
      await api(`/api/meetings/${id}`, { method: 'DELETE' }).catch(() => {})
    }
    if (active?.id === id) setActive(null)
    refreshList()
  }

  const fmtTime = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
  const fmtClock = (ts: number) => new Date(ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

  return (
    <div className="fixed inset-0 z-[70] bg-[var(--bg)] text-[var(--text-1)] flex flex-col pt-safe pb-safe" role="dialog" aria-label="Meeting Copilot">
      {/* Studio Top Bar */}
      <header className="win-pad shrink-0 h-14 px-4 sm:px-5 border-b border-[var(--border-1)] flex items-center gap-3 bg-[var(--surface-solid)]">
        <span className="w-8 h-8 rounded-xl bg-[#2f7cf6]/12 border border-[#2f7cf6]/25 grid place-items-center text-[#2f7cf6] shrink-0">
          <FileText size={16} />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[15px] font-semibold leading-tight truncate">Meeting &amp; Lecture Copilot</h2>
          <p className="hidden sm:block text-[11.5px] text-[var(--text-3)] truncate">Live transcription, executive summaries, action items &amp; instant Q&amp;A</p>
        </div>
        {recording && (
          <span className="inline-flex items-center gap-2 text-[12px] font-semibold text-rose-500 bg-rose-500/12 border border-rose-500/25 px-3 py-1 rounded-full shrink-0">
            <span className="w-2 h-2 rounded-full bg-rose-500 animate-pulse" />
            <span className="tabular-nums">REC {fmtTime(elapsed)}</span>
            <span className="pilot-eq" aria-hidden="true"><i /><i /><i /></span>
          </span>
        )}
        <button className="stg-close shrink-0" aria-label="Close Meetings" onClick={close}><X size={16} /></button>
      </header>

      <div className="flex-1 min-h-0 grid grid-cols-1 md:grid-cols-[290px_1fr]">
        {/* Left Meeting Library */}
        <aside className="border-b md:border-b-0 md:border-r border-[var(--border-1)] p-3.5 flex flex-col gap-3 min-h-0 max-h-[34vh] md:max-h-none bg-[var(--surface-1)]">
          <div className="flex gap-1.5">
            <input
              className="field !min-h-9 !h-9 flex-1 min-w-0 !text-[12.5px]"
              placeholder="New meeting or lecture…"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') create() }}
            />
            <button type="button" className="btn btn-primary !h-9 !px-3 shrink-0" onClick={() => create()} aria-label="Create meeting">
              <Plus size={15} />
            </button>
          </div>

          {list.length > 3 && (
            <div className="relative">
              <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)] pointer-events-none" />
              <input
                type="search"
                className="field !min-h-8 !h-8 !pl-8 !text-[12px]"
                placeholder="Search recordings…"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
            </div>
          )}

          <div className="flex-1 min-h-0 overflow-y-auto scroll-thin space-y-1.5">
            {filteredList.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[var(--border-2)] p-4 text-center space-y-1">
                <p className="text-[12.5px] font-medium text-[var(--text-2)]">No meetings yet</p>
                <p className="text-[11.5px] text-[var(--text-3)]">Enter a title above to start capturing notes.</p>
              </div>
            ) : (
              filteredList.map((m) => {
                const isSel = active?.id === m.id
                return (
                  <div
                    key={m.id}
                    onClick={() => openDoc(m.id)}
                    className={`group rounded-xl px-3 py-2.5 cursor-pointer border transition-all ${
                      isSel
                        ? 'border-[#2f7cf6]/45 bg-[#2f7cf6]/10'
                        : 'border-transparent hover:border-[var(--border-1)] hover:bg-[var(--surface-2)]'
                    }`}
                  >
                    <div className="flex items-start gap-2">
                      <div className="min-w-0 flex-1">
                        <div className={`text-[13px] truncate ${isSel ? 'font-semibold text-[var(--text-1)]' : 'font-medium text-[var(--text-1)]'}`}>
                          {m.title}
                        </div>
                        <div className="mt-1 flex items-center gap-2 text-[11px] text-[var(--text-3)]">
                          <span>{m.segments} line{m.segments === 1 ? '' : 's'}</span>
                          {m.has_summary && (
                            <span className="inline-flex items-center gap-0.5 text-emerald-600 dark:text-emerald-300 font-medium">
                              <Sparkles size={10} />AI Notes
                            </span>
                          )}
                        </div>
                      </div>
                      <button
                        type="button"
                        className="opacity-0 group-hover:opacity-100 focus:opacity-100 p-1 rounded-md text-[var(--text-3)] hover:text-rose-500 hover:bg-rose-500/10 transition"
                        aria-label="Delete meeting"
                        onClick={(e) => { e.stopPropagation(); drop(m.id) }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </aside>

        {/* Main Studio Workspace */}
        <main className="min-h-0 flex flex-col overflow-hidden bg-[var(--bg)]">
          {!active ? (
            <div className="m-auto text-center max-w-md px-6 py-10 space-y-4">
              <div className="w-16 h-16 mx-auto rounded-2xl bg-[#2f7cf6]/12 border border-[#2f7cf6]/25 grid place-items-center text-[#2f7cf6]">
                <Mic size={28} strokeWidth={1.7} />
              </div>
              <div className="space-y-1.5">
                <h3 className="text-[19px] font-semibold text-[var(--text-1)] tracking-tight">Turn conversations into clear decisions</h3>
                <p className="text-[13px] text-[var(--text-3)] leading-relaxed">
                  Record live audio or paste notes in any language. FULATO extracts executive summaries, decisions, 1-click tasks, and answers follow-up questions.
                </p>
              </div>
              <button type="button" className="btn btn-primary !h-10 !px-5 text-[13px] mx-auto" onClick={() => create()}>
                <Plus size={15} />Start New Meeting
              </button>
            </div>
          ) : (
            <>
              {/* Active Meeting Action Header */}
              <div className="shrink-0 px-5 py-3.5 border-b border-[var(--border-1)] bg-[var(--surface-solid)] flex flex-wrap items-center gap-2.5">
                <div className="min-w-0 flex-1">
                  <h3 className="text-[16px] font-semibold text-[var(--text-1)] truncate">{active.title}</h3>
                  <div className="text-[11.5px] text-[var(--text-3)] flex items-center gap-2 mt-0.5">
                    <span className="inline-flex items-center gap-1"><Clock size={11} />{new Date(active.created_at * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</span>
                    <span>· {active.segments.length} transcript {active.segments.length === 1 ? 'segment' : 'segments'}</span>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    className={`btn !h-9 !px-3.5 text-[12.5px] ${recording ? '!border-rose-500/50 !bg-rose-500/12 !text-rose-500' : ''}`}
                    onClick={toggleRecording}
                  >
                    {recording ? <><Square size={13} />Stop Mic</> : <><Mic size={13} />Live Mic</>}
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary !h-9 !px-3.5 text-[12.5px]"
                    disabled={busy || !active.segments.length}
                    onClick={summarize}
                  >
                    {busy ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
                    <span>Generate AI Notes</span>
                  </button>
                  <button type="button" className="btn !h-9 !px-3 text-[12.5px]" onClick={exportMd}>
                    <Download size={13} /><span>.md</span>
                  </button>
                </div>
              </div>

              {/* 2-Column Content: Transcript left, AI Intelligence + Q&A right */}
              <div className="flex-1 min-h-0 grid grid-cols-1 xl:grid-cols-[1.1fr_0.9fr] overflow-hidden">
                {/* Transcript Column */}
                <section className="min-h-0 flex flex-col border-b xl:border-b-0 xl:border-r border-[var(--border-1)]">
                  <div className="shrink-0 px-5 py-2.5 border-b border-[var(--border-1)] flex items-center justify-between text-[11.5px] font-semibold uppercase tracking-wider text-[var(--text-3)]">
                    <span className="inline-flex items-center gap-1.5"><MessageSquare size={12} />Transcript</span>
                    <span>{active.segments.length} {active.segments.length === 1 ? 'entry' : 'entries'}</span>
                  </div>
                  <div className="flex-1 min-h-0 overflow-y-auto scroll-thin p-4 sm:p-5 space-y-2.5">
                    {active.segments.length === 0 ? (
                      <div className="rounded-2xl border border-dashed border-[var(--border-2)] p-6 text-center text-[12.5px] text-[var(--text-3)]">
                        Press <b className="text-[var(--text-1)]">Live Mic</b> to capture speech automatically, or type notes in the bar below.
                      </div>
                    ) : (
                      active.segments.map((s, i) => (
                        <div key={i} className="stg-card p-3 flex items-start gap-3">
                          <span className="w-7 h-7 rounded-full bg-[#2f7cf6]/12 text-[#2f7cf6] text-[11px] font-semibold grid place-items-center shrink-0 mt-0.5">
                            {(s.speaker || 'S')[0].toUpperCase()}
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2 text-[11px] text-[var(--text-3)]">
                              <span className="font-semibold text-[var(--text-2)]">{s.speaker}</span>
                              {s.t ? <span>{fmtClock(s.t)}</span> : null}
                            </div>
                            <p className="bn text-[13.5px] text-[var(--text-1)] leading-relaxed whitespace-pre-wrap mt-0.5 select-text" dir="auto">{s.text}</p>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                  {/* Capture Composer */}
                  <div className="shrink-0 p-3.5 border-t border-[var(--border-1)] bg-[var(--surface-solid)]">
                    <div className="flex items-center gap-2">
                      <input
                        className="field flex-1 min-w-0 !h-10"
                        placeholder="Add a note or paste a transcript line… (Enter to save)"
                        value={noteDraft}
                        onChange={(e) => setNoteDraft(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && noteDraft.trim()) {
                            appendSegment(noteDraft, 'Note')
                            setNoteDraft('')
                          }
                        }}
                      />
                      <button
                        type="button"
                        className="btn btn-primary !h-10 !px-3.5 shrink-0"
                        disabled={!noteDraft.trim()}
                        onClick={() => { appendSegment(noteDraft, 'Note'); setNoteDraft('') }}
                      >
                        <Plus size={15} />Add
                      </button>
                    </div>
                  </div>
                </section>

                {/* AI Intelligence & Q&A Column */}
                <section className="min-h-0 overflow-y-auto scroll-thin p-4 sm:p-5 space-y-4">
                  {/* Executive Summary & Actions */}
                  {active.summary ? (
                    <div className="stg-hero-card p-4 space-y-4">
                      <div className="flex items-center gap-2">
                        <Sparkles size={15} className="text-[#2f7cf6]" />
                        <h4 className="text-[13.5px] font-semibold text-[var(--text-1)]">AI Meeting Intelligence</h4>
                      </div>
                      <div>
                        <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-3)] mb-1">Executive Summary</div>
                        <p className="bn text-[13px] text-[var(--text-1)] leading-relaxed whitespace-pre-wrap select-text" dir="auto">{active.summary.executive}</p>
                      </div>
                      {Boolean(active.summary.decisions?.length) && (
                        <div className="pt-2 border-t border-[var(--border-1)]">
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-3)] mb-1.5">Key Decisions</div>
                          <ul className="space-y-1.5">
                            {active.summary.decisions!.map((d, i) => (
                              <li key={i} className="flex items-start gap-2 text-[12.5px] text-[var(--text-1)]" dir="auto">
                                <span className="w-4 h-4 rounded-full bg-[#2f7cf6]/15 text-[#2f7cf6] text-[10px] font-bold grid place-items-center shrink-0 mt-0.5">{i + 1}</span>
                                <span className="flex-1">{d}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {Boolean(active.summary.actions?.length) && (
                        <div className="pt-2 border-t border-[var(--border-1)]">
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-3)] mb-2 flex items-center gap-1.5">
                            <ListChecks size={12} />Action Items
                          </div>
                          <ul className="space-y-2">
                            {active.summary.actions!.map((a, i) => (
                              <li key={i} className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-solid)] px-3 py-2 flex items-center gap-2.5 text-[12.5px]">
                                <span className="flex-1 min-w-0 text-[var(--text-1)]" dir="auto">{a.text}</span>
                                {!standalone && (
                                  <button
                                    type="button"
                                    disabled={a.sent_to_tasks}
                                    onClick={() => pushTask(i)}
                                    className={`shrink-0 h-7 px-2.5 rounded-full text-[11px] font-medium inline-flex items-center gap-1 border transition ${
                                      a.sent_to_tasks
                                        ? 'border-emerald-500/35 bg-emerald-500/12 text-emerald-600 dark:text-emerald-300'
                                        : 'border-[var(--border-2)] hover:border-[#2f7cf6] text-[var(--text-2)] hover:text-[#2f7cf6]'
                                    }`}
                                  >
                                    <CheckCircle2 size={11} />{a.sent_to_tasks ? 'In Tasks' : 'Send to Tasks'}
                                  </button>
                                )}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="stg-card p-4 text-center space-y-2">
                      <Sparkles size={18} className="mx-auto text-[#2f7cf6]/80" />
                      <div className="text-[13px] font-medium text-[var(--text-1)]">Ready to distill insights</div>
                      <p className="text-[12px] text-[var(--text-3)]">Add at least one transcript line, then click <b>Generate AI Notes</b> to create an executive brief and action checklist.</p>
                    </div>
                  )}

                  {/* Conversational Q&A over this meeting */}
                  <div className="stg-card p-4 space-y-3">
                    <div className="flex items-center gap-2">
                      <span className="w-6 h-6 rounded-lg bg-[#2f7cf6]/12 text-[#2f7cf6] grid place-items-center"><MessageSquare size={13} /></span>
                      <span className="text-[13px] font-semibold text-[var(--text-1)]">Ask this meeting</span>
                    </div>
                    <div className="flex gap-2">
                      <input
                        className="field !min-h-9 !h-9 flex-1 min-w-0 !text-[12.5px]"
                        placeholder="e.g. What deadlines or owners were agreed?"
                        value={askQ}
                        disabled={asking || !active.segments.length}
                        onChange={(e) => setAskQ(e.target.value)}
                        onKeyDown={(e) => { if (e.key === 'Enter') askMeeting() }}
                      />
                      <button
                        type="button"
                        className="btn btn-primary !h-9 !px-3 shrink-0 text-[12px]"
                        disabled={asking || !askQ.trim() || !active.segments.length}
                        onClick={askMeeting}
                      >
                        {asking ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />}
                      </button>
                    </div>
                    {askAns && (
                      <div className="rounded-xl border border-[#2f7cf6]/25 bg-[#2f7cf6]/6 p-3 bn text-[13px] leading-relaxed whitespace-pre-wrap text-[var(--text-1)] select-text" dir="auto">
                        {askAns}
                      </div>
                    )}
                  </div>
                </section>
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  )
}
