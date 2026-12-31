/** One question to several models, with the answers next to each other. */
import { useEffect, useRef, useState } from 'react'
import { Check, Cloud, Copy, Cpu, Loader2, Send, Sparkles, X } from 'lucide-react'
import { post, toast, useStore } from './api'
import { modelList, setChatModel, type ModelOpt } from './ModelPicker'
import { useCompare } from './overlays'
import { RichCode } from './Workspace'

type Answer = { state: 'waiting' | 'busy' | 'done' | 'failed'; text?: string; ms?: number }
const MAX = 4
const KEY = 'compare.models'

export default function Compare() {
  const [all, setAll] = useState<ModelOpt[] | null>(null)
  const [online, setOnline] = useState(true)
  const [picked, setPicked] = useState<string[]>([])
  const [shown, setShown] = useState<string[]>([])
  const [q, setQ] = useState('')
  const [asked, setAsked] = useState('')
  const [ans, setAns] = useState<Record<string, Answer>>({})
  const [synth, setSynth] = useState<{ state: 'idle' | 'busy' | 'done' | 'failed'; text?: string; ms?: number }>({ state: 'idle' })
  const [err, setErr] = useState('')
  const run = useRef(0)
  const close = () => { run.current++; useCompare.setState({ open: false }) }
  useEffect(() => {
    modelList().then((s) => {
      const list = s.models.filter((m) => m.value !== 'auto' && m.status !== 'failed' && (s.online || !m.online))
      let last: string[] = []
      try { last = JSON.parse(localStorage.getItem(KEY) || '[]') } catch {}
      const keep = list.filter((m) => last.includes(m.value)).map((m) => m.value)
      setAll(list); setOnline(s.online); setPicked(keep.length > 1 ? keep.slice(0, MAX) : [...list.filter((m) => m.value === s.main), ...list.filter((m) => !m.online && m.value !== s.main && !/coder/.test(m.value))].slice(0, 2).map((m) => m.value))
    }).catch((e) => setErr(String(e.message || e)))
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); close() } }
    addEventListener('keydown', esc, true)
    return () => { removeEventListener('keydown', esc, true); run.current++ }
  }, [])
  const busy = Object.values(ans).some((a) => a.state === 'busy' || a.state === 'waiting')
  const toggle = (v: string) => setPicked((p) => (p.includes(v) ? p.filter((x) => x !== v) : p.length < MAX ? [...p, v] : p))
  const name = (v: string) => all?.find((m) => m.value === v)?.label || v
  const go = async () => {
    const text = q.trim(), me = ++run.current
    if (!text || picked.length < 2 || busy) return
    localStorage.setItem(KEY, JSON.stringify(picked))
    setAsked(text); setShown(picked); setSynth({ state: 'idle' }); setAns(Object.fromEntries(picked.map((v) => [v, { state: 'waiting' }])))
    const put = (v: string, a: Answer) => { if (run.current === me) setAns((o) => ({ ...o, [v]: a })) }
    const one = async (v: string) => {
      if (run.current !== me) return
      put(v, { state: 'busy' })
      try { const r = await post('/api/ws/compare', { question: text, model: v }); put(v, { state: 'done', text: r.text, ms: r.ms }) }
      catch (e: any) { put(v, { state: 'failed', text: String(e.message || e) }) }
    }
    const isOnline = (v: string) => !!all?.find((m) => m.value === v)?.online
    // models on this PC share one graphics card: one after the other; online ones at the same time
    await Promise.all([...picked.filter(isOnline).map(one), (async () => { for (const v of picked.filter((x) => !isOnline(x))) await one(v) })()])
  }
  const doneAnswers = shown.filter((v) => ans[v]?.state === 'done' && ans[v]?.text)
  const wordCount = (t?: string) => (t ? t.trim().split(/\s+/).filter(Boolean).length : 0)
  const synthesize = async () => {
    if (doneAnswers.length < 2 || synth.state === 'busy') return
    const me = run.current
    setSynth({ state: 'busy' })
    const mergePrompt = [
      `The user asked: "${asked}"`,
      '',
      'Multiple AI models answered below. Synthesize ONE accurate, clearest, well-structured Best Answer in the same language as the question, keeping the strongest verified details and dropping fluff or contradictions:',
      '',
      ...doneAnswers.map((v, i) => `--- Model ${i + 1} (${name(v)}) ---\n${ans[v].text}`),
    ].join('\n')
    try {
      const r = await post('/api/ws/compare', { question: mergePrompt, model: doneAnswers[0] })
      if (run.current === me) setSynth({ state: 'done', text: r.text, ms: r.ms })
    } catch (e: any) {
      if (run.current === me) setSynth({ state: 'failed', text: String(e?.message || e) })
    }
  }
  return (
    <div className="fixed inset-0 z-[70] bg-black/60 backdrop-blur-[1px] grid place-items-center sm:p-4" onClick={close}>
      <div role="dialog" aria-modal="true" aria-label="Compare models" onClick={(e) => e.stopPropagation()}
        className="bg-[var(--surface-solid)] text-[var(--text-1)] w-full h-full sm:h-[min(860px,92vh)] sm:max-w-6xl sm:rounded-2xl sm:border border-[var(--border-1)] flex flex-col overflow-hidden pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
        <div className="shrink-0 flex items-center gap-2 px-4 h-14 border-b border-[var(--border-1)]">
          <h2 className="flex-1 text-[15px] font-semibold">Compare models</h2>
          <button className="ws-icon" onClick={close} aria-label="Close"><X size={16} /></button>
        </div>
        <div className="shrink-0 px-4 py-3 space-y-2.5 border-b border-[var(--border-1)]">
          {err && <p role="alert" className="text-[12.5px] text-rose-500">{err}</p>}
          {!all && !err && <p className="text-[12.5px] text-[var(--text-3)] flex items-center gap-2"><Loader2 size={13} className="animate-spin" />Loading models…</p>}
          {all && all.length < 2 && <p className="text-[12.5px] text-[var(--text-3)]">You need two models to compare. Add one in Settings, Local AI or API Keys.</p>}
          {all && <div className="flex flex-wrap gap-1.5 max-h-[96px] overflow-y-auto scroll-thin" role="group" aria-label={`Choose up to ${MAX} models`}>
            {all.map((m) => { const on = picked.includes(m.value); return (
              <button key={m.value} type="button" aria-pressed={on} disabled={busy || (!on && picked.length >= MAX)} onClick={() => toggle(m.value)}
                className={`h-8 px-2.5 rounded-full border text-[12px] inline-flex items-center gap-1.5 max-w-[240px] disabled:opacity-45 ${on ? 'border-[#2f7bf6] bg-[#2f7bf6]/12 font-medium' : 'border-[var(--border-1)] text-[var(--text-2)]'}`}>
                {on ? <Check size={12} /> : m.online ? <Cloud size={12} /> : <Cpu size={12} />}<span className="truncate">{m.label}</span></button>) })}
          </div>}
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); go() }}>
            <textarea value={q} onChange={(e) => setQ(e.target.value)} dir="auto" rows={2} aria-label="Question" placeholder="Ask one question to all chosen models"
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go() } }} className="bn studio-input flex-1 min-w-0 px-3 py-2 text-[14px] resize-none" />
            <button className="studio-primary-btn px-4 rounded-xl text-[13.5px] font-medium flex items-center gap-1.5 disabled:opacity-50" disabled={busy || !q.trim() || picked.length < 2}>{busy ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}<span className="hidden sm:inline">Compare</span></button>
          </form>
          {!online && <p className="text-[12px] text-[var(--text-3)]">Offline: only models on this PC.</p>}
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto scroll-thin p-4">
          {!shown.length ? <p className="text-[13px] text-[var(--text-3)] text-center py-12">Choose 2 to {MAX} models, then ask. Each one answers on its own.</p> : <>
            <div className="flex flex-wrap items-center gap-2 mb-3">
              <p dir="auto" className="bn text-[13.5px] font-medium break-words flex-1 min-w-0">{asked}</p>
              {doneAnswers.length >= 2 && (
                <button type="button" className="ws-btn !h-8 shrink-0" disabled={synth.state === 'busy'} onClick={synthesize}>
                  {synth.state === 'busy' ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
                  <span>Synthesize Best Answer</span>
                </button>
              )}
            </div>
            {synth.state !== 'idle' && (
              <article className="mb-4 rounded-2xl border border-[#2f7cf6]/45 stg-hero-card overflow-hidden min-w-0 flex flex-col">
                <header className="flex flex-wrap items-center gap-2 px-4 py-2.5 border-b border-[#2f7cf6]/20">
                  <span className="w-7 h-7 rounded-lg bg-[#2f7cf6]/15 text-[#2f7cf6] grid place-items-center shrink-0">
                    <Sparkles size={14} />
                  </span>
                  <div className="flex-1 min-w-0">
                    <span className="text-[13.5px] font-semibold text-[var(--text-1)]">Synthesized Best Answer</span>
                    <span className="ml-2 text-[11px] text-[var(--text-3)]">Combined from {doneAnswers.length} models</span>
                  </div>
                  {synth.state === 'done' && (
                    <span className="stg-badge !text-[10.5px] tabular-nums">{wordCount(synth.text)} words</span>
                  )}
                  {synth.ms !== undefined && <span className="stg-badge !text-[10.5px] tabular-nums">{(synth.ms / 1000).toFixed(1)} s</span>}
                  {synth.state === 'done' && (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        className="btn btn-primary !h-7 !px-2.5 text-[11.5px]"
                        onClick={() => {
                          useStore.getState().set({ draft: { n: Date.now(), text: synth.text || '' } })
                          toast('Sent to chat box')
                          close()
                        }}
                      >
                        Send to Chat
                      </button>
                      <button className="ws-icon" aria-label="Copy best answer" onClick={() => { navigator.clipboard.writeText(synth.text || ''); toast('Copied') }}><Copy size={13} /></button>
                    </div>
                  )}
                </header>
                <div className="p-4 text-[13.5px] leading-relaxed break-words whitespace-pre-wrap select-text bn" dir="auto">
                  {synth.state === 'busy' ? <span className="text-[var(--text-3)] inline-flex items-center gap-2"><Loader2 size={13} className="animate-spin" />Synthesizing strongest verified points…</span>
                    : synth.state === 'failed' ? <span className="text-rose-500">{synth.text}</span> : <RichCode text={synth.text || ''} />}
                </div>
              </article>
            )}
            <div className={`grid gap-3 items-start md:grid-cols-2 ${shown.length === 3 ? 'xl:grid-cols-3' : shown.length === 4 ? 'xl:grid-cols-4' : ''}`}>
              {shown.map((v) => { const a = ans[v]; return (
                <article key={v} aria-busy={a?.state === 'busy'} className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-1)] min-w-0 flex flex-col">
                  <header className="flex items-center gap-2 px-3 h-10 border-b border-[var(--border-1)]">
                    <span className="flex-1 min-w-0 truncate text-[13px] font-semibold" title={name(v)}>{name(v)}</span>
                    {a?.state === 'done' && <span className="text-[11px] text-[var(--text-3)]">{wordCount(a.text)}w</span>}
                    {a?.ms !== undefined && <span className="text-[11.5px] tabular-nums text-[var(--text-3)]">{(a.ms / 1000).toFixed(1)} s</span>}
                  </header>
                  <div className="p-3 text-[13.5px] leading-relaxed min-h-[84px] break-words whitespace-pre-wrap select-text bn" dir="auto">
                    {a?.state === 'waiting' ? <span className="text-[var(--text-3)]">Waiting for its turn</span> : a?.state === 'busy' ? <span className="text-[var(--text-3)] inline-flex items-center gap-2"><Loader2 size={13} className="animate-spin" />Writing…</span>
                      : a?.state === 'failed' ? <span className="text-rose-500">{a.text}</span> : <RichCode text={a?.text || ''} />}
                  </div>
                  {a?.state === 'done' && <footer className="flex gap-2 px-3 pb-3">
                    <button className="ws-btn !h-8" onClick={() => { setChatModel(v); toast(`${name(v)} is now the model for your chat`); close() }}>Use in chat</button>
                    <button className="ws-btn !h-8" aria-label={`Copy the answer of ${name(v)}`} onClick={() => { navigator.clipboard.writeText(a.text || ''); toast('Copied') }}><Copy size={13} /></button></footer>}
                </article>) })}
            </div></>}
        </div>
      </div>
    </div>
  )
}
