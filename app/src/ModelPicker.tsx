import { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, Cloud, Cpu, Eye, Loader2, RefreshCw, Search, Sparkles, X } from 'lucide-react'
import { api, post, useStore } from './api'

/** One model as the server lists it (the same list the work environments use: Ollama + configured providers). */
export type ModelOpt = { value: string; label: string; group: string; provider?: string; free?: boolean; vision?: boolean; online?: boolean; note?: string
  status?: 'ready' | 'unchecked' | 'failed'; error?: string }
type State = { models: ModelOpt[]; online: boolean; main: string; error?: string }

// The chosen model and the model list belong to the signed-in account (its own API keys decide its online models).
const KEY = () => 'chat.model.' + (useStore.getState().user?.id || 'none')
export const chatModel = () => localStorage.getItem(KEY()) || 'auto'
let cache: Promise<State> | null = null
let cacheFor = ''
const load = (fresh = false) => {
  const me = useStore.getState().user?.id || ''
  if (!cache || fresh || cacheFor !== me) {
    cacheFor = me
    cache = api<State>('/api/ws/info').then((i) => ({ models: i.models, online: i.online, main: i.main }))
    cache.catch(() => { cache = null })
  }
  return cache
}

/** The model chooser beside the chat box. Auto is the default; a model picked here is the one that answers. */
export function ModelPicker({ compact = false }: { compact?: boolean }) {
  const [st, setSt] = useState<State | null>(null)
  const [err, setErr] = useState('')
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [value, setValue] = useState(chatModel)
  const [checking, setChecking] = useState('')
  const box = useRef<HTMLDivElement>(null)

  const refresh = (fresh = false) => { setErr(''); load(fresh).then((s) => { setSt(s); if (value !== 'auto' && !s.models.some((m) => m.value === value)) choose('auto') }).catch((e) => setErr(String(e.message || e))) }
  useEffect(() => { refresh() }, [])
  useEffect(() => {
    const onChanged = () => refresh(true)
    window.addEventListener('fulato:models-changed', onChanged)
    return () => window.removeEventListener('fulato:models-changed', onChanged)
  }, [])
  useEffect(() => {
    if (!open) { setQ(''); return }
    const out = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    addEventListener('mousedown', out); addEventListener('keydown', esc)
    return () => { removeEventListener('mousedown', out); removeEventListener('keydown', esc) }
  }, [open])
  const choose = (v: string) => { localStorage.setItem(KEY(), v); setValue(v); setOpen(false) }
  /** Online models are tried with one tiny real request first; one that fails is not selected. */
  const pick = async (m: ModelOpt) => {
    if (m.value === 'auto' || m.status === 'ready') return choose(m.value)
    setChecking(m.value)
    try {
      const r = await post('/api/ws/models/check', { model: m.value })
      const upd = (x: ModelOpt): ModelOpt => x.value === m.value ? { ...x, status: r.ok ? 'ready' : 'failed', error: r.ok ? undefined : r.error } : x
      setSt((s) => s && { ...s, models: s.models.map(upd) })
      cache = cache && cache.then((s) => ({ ...s, models: s.models.map(upd) }))
      if (r.ok) choose(m.value)
    } catch (e: any) {
      setSt((s) => s && { ...s, models: s.models.map((x) => x.value === m.value ? { ...x, status: 'failed', error: String(e.message || e) } : x) })
    } finally { setChecking('') }
  }

  const cur = st?.models.find((m) => m.value === value)
  const short = value === 'auto' ? 'Auto' : (cur?.label || value).replace(/^api:[^/]+\//, '').replace(/:(cloud|latest)$/, '')
  const needle = q.trim().toLowerCase()
  const visibleModels = st ? st.models.filter((m) => !needle || m.label.toLowerCase().includes(needle) || (m.provider || '').toLowerCase().includes(needle) || m.group.toLowerCase().includes(needle)) : []
  const rawGroups = [...new Set(visibleModels.map((m) => m.group))]
  const rank = (g: string) => g === 'Recommended' ? 0 : g === 'Free Models' ? 1 : g === 'On this PC' ? 2 : 3
  const groups = [...rawGroups].sort((a, b) => rank(a) - rank(b))
  return (
    <div ref={box} className="relative shrink-0">
      <button type="button" onClick={() => { setOpen(!open); if (!st) refresh(true) }} aria-haspopup="listbox" aria-expanded={open}
        title={value === 'auto' ? `Model: Auto${st ? ` (now ${st.main})` : ''}` : `Model: ${cur?.label || value}`}
        className={`h-8 sm:h-9 rounded-full flex items-center gap-1 px-2 text-[12px] sm:text-[12.5px] border transition-colors ${value === 'auto'
          ? 'border-white/10 text-slate-300 hover:text-white hover:bg-white/5' : 'border-[#2f8cff]/50 bg-[#2f8cff]/10 text-[#9cc4ff]'}`}>
        {value === 'auto' ? <Sparkles size={13} /> : cur?.online ? <Cloud size={13} /> : <Cpu size={13} />}
        <span className={`${compact ? 'hidden sm:inline' : ''} max-w-[96px] truncate`}>{short}</span>
        <ChevronDown size={12} className="opacity-60" />
      </button>
      {open && (
        <>
          <div className="sm:hidden fixed inset-0 z-40 bg-black/50 backdrop-blur-[1px]" onClick={() => setOpen(false)} />
          <div role="listbox" aria-label="Choose a model"
            className="fixed inset-x-3 bottom-[72px] z-50 sm:absolute sm:inset-x-auto sm:bottom-full sm:right-0 sm:mb-2 sm:w-[310px] max-h-[min(56dvh,400px)] flex flex-col overflow-hidden rounded-2xl border border-white/12 bg-[#0d131c] shadow-2xl">
            <div className="shrink-0 flex items-center justify-between px-3 py-2 border-b border-white/[.07]">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Model{st && !st.online ? ' · offline' : ''}</span>
              <div className="flex items-center gap-1">
                <button type="button" onClick={() => refresh(true)} className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-white/5" title="Refresh models"><RefreshCw size={13} /></button>
                <button type="button" onClick={() => setOpen(false)} className="sm:hidden p-1 rounded-md text-slate-400 hover:text-white hover:bg-white/5" aria-label="Close"><X size={14} /></button>
              </div>
            </div>
            {st && st.models.length > 8 && (
              <div className="shrink-0 px-2.5 py-2 border-b border-white/[.06]">
                <div className="relative">
                  <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-500 pointer-events-none" />
                  <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search models…"
                    className="w-full h-8 pl-8 pr-7 rounded-lg bg-[#090d14] border border-white/10 text-[12.5px] text-slate-100 placeholder:text-slate-500 outline-none focus:border-[#5b9dff]/60" />
                  {q && <button type="button" onClick={() => setQ('')} className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"><X size={12} /></button>}
                </div>
              </div>
            )}
            <div className="flex-1 min-h-0 overflow-y-auto scroll-thin p-1.5">
              {!st && !err && <div className="flex items-center gap-2 px-2 py-3 text-[12.5px] text-slate-400"><Loader2 size={14} className="animate-spin" />Checking available models…</div>}
              {err && <div className="px-2 py-2 text-[12px] text-rose-300">Could not load the models: {err}</div>}
              {st && !groups.length && <div className="px-2 py-4 text-center text-[12px] text-slate-500">No models match “{q}”</div>}
              {groups.map((g) => (
                <div key={g} className="py-0.5">
                  {g !== 'Recommended' && (
                    <div className="px-2 pt-1.5 pb-1 flex items-center gap-1.5 text-[10.5px] font-medium">
                      <span className={g === 'Free Models' ? 'text-emerald-300' : 'text-slate-500'}>{g}</span>
                      {g === 'Free Models' && <span className="px-1.5 py-0.5 rounded-full bg-emerald-400/15 text-emerald-300 text-[9px] uppercase tracking-wider">Free</span>}
                    </div>
                  )}
                  {visibleModels.filter((m) => m.group === g).map((m) => {
                    const off = !!m.online && !st!.online
                    return (
                      <button type="button" key={m.value} role="option" aria-selected={m.value === value} disabled={off || !!checking} onClick={() => pick(m)}
                        className={`w-full text-left flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-[12.5px] ${m.value === value ? 'bg-[#1b2433] text-white' : 'text-slate-300 hover:bg-white/5'} disabled:opacity-40 disabled:cursor-not-allowed`}>
                        <span className={`shrink-0 ${m.free ? 'text-emerald-400' : 'text-slate-500'}`}>{m.value === 'auto' ? <Sparkles size={13} /> : m.online ? <Cloud size={13} /> : <Cpu size={13} />}</span>
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center gap-1.5 min-w-0">
                            <span className="truncate font-medium">{m.label}</span>
                            {m.free && <span className="shrink-0 px-1 py-0 rounded bg-emerald-400/15 text-emerald-300 text-[9px] font-medium">FREE</span>}
                          </span>
                          <span className={`block text-[10.5px] truncate ${m.status === 'failed' ? 'text-rose-300/80 whitespace-normal' : 'text-slate-500'}`}>
                            {m.value === 'auto' ? m.note : off ? 'Offline' : checking === m.value ? 'Checking…'
                              : m.status === 'failed' ? `Not working: ${m.error || 'failed'}` : m.online ? `${m.provider ? m.provider + ' · ' : ''}${m.status === 'ready' ? 'ready' : 'online'}` : 'On this PC'}
                            {m.vision && m.value !== 'auto' ? ' · vision' : ''}
                          </span>
                        </span>
                        {m.vision && m.value !== 'auto' && <Eye size={11} className="text-slate-500 shrink-0" />}
                        {checking === m.value && <Loader2 size={13} className="animate-spin shrink-0" />}
                        {m.status === 'failed' && checking !== m.value && <span className="w-2 h-2 rounded-full bg-rose-400 shrink-0" title={m.error} />}
                        {m.value === value && <Check size={13} className="text-[#8ab8ff] shrink-0" />}
                      </button>
                    )
                  })}
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
