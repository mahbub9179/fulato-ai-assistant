import { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, Cloud, Cpu, Eye, Loader2, RefreshCw, Sparkles } from 'lucide-react'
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
  const [value, setValue] = useState(chatModel)
  const [checking, setChecking] = useState('')
  const box = useRef<HTMLDivElement>(null)

  const refresh = (fresh = false) => { setErr(''); load(fresh).then((s) => { setSt(s); if (value !== 'auto' && !s.models.some((m) => m.value === value)) choose('auto') }).catch((e) => setErr(String(e.message || e))) }
  useEffect(() => { refresh() }, [])
  useEffect(() => {
    if (!open) return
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
  const rawGroups = st ? [...new Set(st.models.map((m) => m.group))] : []
  const rank = (g: string) => g === 'Recommended' ? 0 : g === 'Free Models' ? 1 : g === 'On this PC' ? 2 : 3
  const groups = [...rawGroups].sort((a, b) => rank(a) - rank(b))
  return (
    <div ref={box} className="relative shrink-0">
      <button type="button" onClick={() => { setOpen(!open); if (!st) refresh(true) }} aria-haspopup="listbox" aria-expanded={open}
        title={value === 'auto' ? `Model: Auto${st ? ` (now ${st.main})` : ''}` : `Model: ${cur?.label || value}`}
        className={`h-9 rounded-full flex items-center gap-1 px-2 text-[12.5px] border transition-colors ${value === 'auto'
          ? 'border-white/10 text-slate-300 hover:text-white hover:bg-white/5' : 'border-[#2f8cff]/50 bg-[#2f8cff]/10 text-[#9cc4ff]'}`}>
        {value === 'auto' ? <Sparkles size={14} /> : cur?.online ? <Cloud size={14} /> : <Cpu size={14} />}
        <span className={`${compact ? 'hidden sm:inline' : ''} max-w-[110px] truncate`}>{short}</span>
        <ChevronDown size={13} className="opacity-60" />
      </button>
      {open && (
        <div role="listbox" aria-label="Choose a model"
          className="absolute bottom-full right-0 mb-2 z-50 w-[min(320px,calc(100vw-24px))] max-h-[min(420px,60vh)] overflow-y-auto rounded-xl border border-white/10 bg-[#0d131c] shadow-2xl p-1.5">
          <div className="flex items-center justify-between px-2 py-1 text-[11px] uppercase tracking-wider text-slate-500">
            <span>Model{st && !st.online ? ' · offline' : ''}</span>
            <button onClick={() => refresh(true)} className="p-1 rounded hover:text-white" title="Check models again"><RefreshCw size={12} /></button>
          </div>
          {!st && !err && <div className="flex items-center gap-2 px-2 py-3 text-[13px] text-slate-400"><Loader2 size={14} className="animate-spin" />Checking available models…</div>}
          {err && <div className="px-2 py-2 text-[12.5px] text-rose-300">Could not load the models: {err}</div>}
          {groups.map((g) => (
            <div key={g} className="py-0.5">
              {g !== 'Recommended' && (
                <div className="px-2 pt-2 pb-1 flex items-center gap-1.5 text-[11px] font-medium">
                  <span className={g === 'Free Models' ? 'text-emerald-300' : 'text-slate-500'}>{g}</span>
                  {g === 'Free Models' && <span className="px-1.5 py-0.5 rounded-full bg-emerald-400/15 text-emerald-300 text-[9.5px] uppercase tracking-wider">Free</span>}
                </div>
              )}
              {st!.models.filter((m) => m.group === g).map((m) => {
                const off = !!m.online && !st!.online
                return (
                  <button key={m.value} role="option" aria-selected={m.value === value} disabled={off || !!checking} onClick={() => pick(m)}
                    className={`w-full text-left flex items-start gap-2 px-2 py-1.5 rounded-lg text-[13px] ${m.value === value ? 'bg-[#1b2433] text-white' : 'text-slate-300 hover:bg-white/5'} disabled:opacity-40 disabled:cursor-not-allowed`}>
                    <span className={`mt-0.5 shrink-0 ${m.free ? 'text-emerald-400' : 'text-slate-500'}`}>{m.value === 'auto' ? <Sparkles size={14} /> : m.online ? <Cloud size={14} /> : <Cpu size={14} />}</span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-1.5">
                        <span className="truncate">{m.label}</span>
                        {m.free && <span className="shrink-0 px-1 py-0 rounded bg-emerald-400/15 text-emerald-300 text-[9.5px] font-medium">FREE</span>}
                      </span>
                      <span className={`block text-[11px] truncate ${m.status === 'failed' ? 'text-rose-300/80 whitespace-normal' : 'text-slate-500'}`}>
                        {m.value === 'auto' ? m.note : off ? 'Needs the internet (offline now)' : checking === m.value ? 'Checking that it answers…'
                          : m.status === 'failed' ? `Not working: ${m.error || 'failed'}` : m.online ? `${m.provider ? m.provider + ' · ' : ''}${m.status === 'ready' ? 'working' : 'online'}` : 'On this PC'}
                        {m.vision && m.value !== 'auto' ? ' · sees pictures' : ''}
                      </span>
                    </span>
                    {m.vision && m.value !== 'auto' && <Eye size={12} className="mt-1 text-slate-500 shrink-0" />}
                    {checking === m.value && <Loader2 size={14} className="mt-0.5 animate-spin shrink-0" />}
                    {m.status === 'failed' && checking !== m.value && <span className="mt-1 w-2 h-2 rounded-full bg-rose-400 shrink-0" title={m.error} />}
                    {m.value === value && <Check size={14} className="mt-0.5 text-[#8ab8ff] shrink-0" />}
                  </button>
                )
              })}
            </div>
          ))}
          {st && <p className="px-2 pt-1.5 pb-1 text-[11px] leading-snug text-slate-500">A model you pick answers every message until you change it. If it fails you get an error, never a different model.</p>}
        </div>
      )}
    </div>
  )
}
