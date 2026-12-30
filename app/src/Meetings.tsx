/** Live Meeting, Lecture & Call Copilot (Task T6). */
import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, Download, FileText, Loader2, Mic, Plus, Sparkles, Square, Trash2, X } from 'lucide-react'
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
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current)
      try { recRef.current?.abort() } catch {}
    }
  }, [])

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

  const create = async () => {
    const title = newTitle.trim() || `Meeting ${new Date().toLocaleString()}`
    setNewTitle('')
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
      toast('Meeting notes generated')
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

  return (
    <div className="fixed inset-0 z-[70] bg-[var(--bg)] text-[var(--text-1)] flex flex-col">
      <header className="shrink-0 h-14 px-4 border-b border-[var(--border-1)] flex items-center gap-3 bg-[var(--surface-solid)]">
        <FileText size={18} className="text-[#2f8cff]" />
        <h2 className="text-[15px] font-semibold flex-1 truncate">Meeting &amp; Lecture Copilot</h2>
        {recording && (
          <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-rose-500 bg-rose-500/10 px-2.5 py-1 rounded-full">
            <span className="w-2 h-2 rounded-full bg-rose-500 animate-pulse" />
            REC {fmtTime(elapsed)}
          </span>
        )}
        <button className="ws-icon" aria-label="Close Meetings" onClick={close}><X size={18} /></button>
      </header>

      <div className="flex-1 min-h-0 grid grid-cols-1 md:grid-cols-[260px_1fr]">
        <aside className="border-b md:border-b-0 md:border-r border-[var(--border-1)] p-3 flex flex-col gap-2 overflow-y-auto scroll-thin bg-[var(--surface-1)]">
          <div className="flex gap-1.5">
            <input
              className="field flex-1 min-w-0 text-[12.5px]"
              placeholder="New meeting title…"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') create() }}
            />
            <button type="button" className="btn shrink-0 px-2.5" onClick={create} aria-label="Create meeting"><Plus size={14} /></button>
          </div>
          {list.length === 0 ? (
            <p className="text-[12px] text-[var(--text-3)] p-2">No meetings yet. Start one above.</p>
          ) : (
            <ul className="space-y-1">
              {list.map((m) => (
                <li key={m.id} className={`flex items-center gap-1.5 rounded-lg px-2.5 py-2 cursor-pointer text-[12.5px] ${active?.id === m.id ? 'bg-[#2f8cff]/12 text-[var(--text-1)] font-medium' : 'hover:bg-[var(--surface-2)] text-[var(--text-2)]'}`} onClick={() => openDoc(m.id)}>
                  <span className="flex-1 min-w-0 truncate">{m.title}</span>
                  <span className="text-[10.5px] text-[var(--text-3)]">{m.segments}</span>
                  <button type="button" className="p-0.5 text-[var(--text-3)] hover:text-rose-400" aria-label="Delete meeting" onClick={(e) => { e.stopPropagation(); drop(m.id) }}><Trash2 size={12} /></button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        <main className="min-h-0 flex flex-col p-4 overflow-y-auto scroll-thin gap-4">
          {!active ? (
            <div className="m-auto text-center max-w-sm space-y-2 text-[var(--text-3)]">
              <Sparkles size={28} className="mx-auto text-[#2f8cff]/70" />
              <p className="text-[14px] font-medium text-[var(--text-1)]">Capture live notes &amp; action items</p>
              <p className="text-[12.5px]">Create a meeting or lecture on the left, record with your mic or paste notes, and generate structured summaries in any language.</p>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-[17px] font-semibold flex-1 min-w-0 truncate">{active.title}</h3>
                <button type="button" className={`btn ${recording ? '!border-rose-500/50 !text-rose-500' : ''}`} onClick={toggleRecording}>
                  {recording ? <><Square size={13} />Stop Mic</> : <><Mic size={13} />Live Mic</>}
                </button>
                <button type="button" className="btn" disabled={busy || !active.segments.length} onClick={summarize}>
                  {busy ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}Summarize
                </button>
                <button type="button" className="btn" onClick={exportMd}><Download size={13} />Export .md</button>
              </div>

              {active.summary && (
                <section className="stg-card p-3.5 space-y-3">
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-3)] mb-1">Executive Summary</div>
                    <p className="text-[13px] whitespace-pre-wrap" dir="auto">{active.summary.executive}</p>
                  </div>
                  {Boolean(active.summary.decisions?.length) && (
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-3)] mb-1">Key Decisions</div>
                      <ul className="list-disc pl-4 text-[12.5px] space-y-0.5">{active.summary.decisions!.map((d, i) => <li key={i} dir="auto">{d}</li>)}</ul>
                    </div>
                  )}
                  {Boolean(active.summary.actions?.length) && (
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-3)] mb-1">Action Items</div>
                      <ul className="space-y-1.5">
                        {active.summary.actions!.map((a, i) => (
                          <li key={i} className="flex items-start gap-2 text-[12.5px]">
                            <span className="flex-1 min-w-0" dir="auto">{a.text}</span>
                            {!standalone && (
                              <button type="button" disabled={a.sent_to_tasks} onClick={() => pushTask(i)} className="shrink-0 text-[11px] px-2 py-0.5 rounded-full border border-[var(--border-1)] text-[var(--text-2)] hover:text-[var(--text-1)] disabled:opacity-50 inline-flex items-center gap-1">
                                <CheckCircle2 size={11} />{a.sent_to_tasks ? 'In Tasks' : 'Add to Tasks'}
                              </button>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </section>
              )}

              <section className="stg-card p-3 space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-3)]">Ask this meeting</div>
                <div className="flex gap-2">
                  <input
                    className="field flex-1 min-w-0 text-[12.5px]"
                    placeholder="Ask anything about what was discussed…"
                    value={askQ}
                    disabled={asking || !active.segments.length}
                    onChange={(e) => setAskQ(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') askMeeting() }}
                  />
                  <button type="button" className="btn shrink-0 text-[12px]" disabled={asking || !askQ.trim() || !active.segments.length} onClick={askMeeting}>
                    {asking ? <Loader2 size={12} className="animate-spin" /> : 'Ask'}
                  </button>
                </div>
                {askAns && <p className="text-[12.5px] whitespace-pre-wrap text-[var(--text-1)] pt-1" dir="auto">{askAns}</p>}
              </section>

              <section className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--text-3)]">Transcript ({active.segments.length})</div>
                <div className="flex gap-2">
                  <input
                    className="field flex-1 min-w-0"
                    placeholder="Type or paste a meeting note / transcript line…"
                    value={noteDraft}
                    onChange={(e) => setNoteDraft(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && noteDraft.trim()) {
                        appendSegment(noteDraft, 'Note')
                        setNoteDraft('')
                      }
                    }}
                  />
                  <button type="button" className="btn shrink-0" disabled={!noteDraft.trim()} onClick={() => { appendSegment(noteDraft, 'Note'); setNoteDraft('') }}>Add</button>
                </div>
                {active.segments.length > 0 && (
                  <ul className="stg-card divide-y divide-[var(--border-1)]">
                    {active.segments.map((s, i) => (
                      <li key={i} className="px-3 py-2 text-[12.5px]" dir="auto">
                        <span className="font-semibold text-[var(--text-2)] mr-2">{s.speaker}:</span>
                        <span className="text-[var(--text-1)] whitespace-pre-wrap">{s.text}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </>
          )}
        </main>
      </div>
    </div>
  )
}
