import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Check, ChevronDown, Cloud, Columns3, Cpu, Eye, Loader2, RefreshCw, Search, Sparkles, X } from 'lucide-react'
import { api, isStandaloneConn, post, useStore } from './api'
import { openCompare } from './overlays'
import { menuOpened } from './Select'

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
    cache = api<State>(fresh ? '/api/ws/info?refresh=1' : '/api/ws/info').then((i) => ({ models: i.models, online: i.online, main: i.main }))
    cache.catch(() => { cache = null })
  }
  return cache
}

export const modelList = () => load()
export const setChatModel = (v: string) => { localStorage.setItem(KEY(), v); window.dispatchEvent(new Event('fulato:model-chosen')) }

/** Short, human-friendly model name for the compact composer pill (e.g. "Gemini 3", "Claude 4", "GPT-4o"). */
export function shortModelName(rawLabel: string, value: string): string {
  if (!value || value === 'auto') return 'Auto'
  const cleaned = (rawLabel || value)
    .replace(/^api:[^/]+\//i, '')
    .replace(/^models\//i, '')
    .replace(/^local:/i, '')
    .replace(/:(cloud|latest)$/i, '')
    .trim()
  const low = cleaned.toLowerCase()

  const g = low.match(/gemini-(\d+(?:\.\d+)?)(?:-(pro|flash|ultra))?/)
  if (g) return `Gemini ${g[1]}${g[2] === 'pro' ? ' Pro' : g[2] === 'ultra' ? ' Ultra' : ''}`

  const c1 = low.match(/claude-(?:(\d+(?:\.\d+)?)-)?(opus|sonnet|haiku)/)
  if (c1) return `Claude ${c1[1] || ''}`.trim()
  const c2 = low.match(/claude-(opus|sonnet|haiku)-(\d+(?:\.\d+)?)/)
  if (c2) return `Claude ${c2[2]}`
  if (low.includes('claude')) return 'Claude'

  const gpt = low.match(/(?:^|[/\s])gpt-(\d+(?:\.\d+)?[a-z]?)/)
  if (gpt) return `GPT-${gpt[1]}`
  const o = low.match(/(?:^|[/\s])(o\d+(?:-mini)?)/)
  if (o) return o[1]

  const ds = low.match(/deepseek-?([rv]\d+)?/)
  if (ds) return ds[1] ? `DeepSeek ${ds[1].toUpperCase()}` : 'DeepSeek'

  const ll = low.match(/llama-?(\d+(?:\.\d+)?)/)
  if (ll) return `Llama ${ll[1]}`

  const qw = low.match(/qwen-?(\d+(?:\.\d+)?)/)
  if (qw) return `Qwen ${qw[1]}`

  const gm = low.match(/gemma-?(\d+(?:\.\d+)?)/)
  if (gm) return `Gemma ${gm[1]}`

  const gk = low.match(/grok-?(\d+(?:\.\d+)?)/)
  if (gk) return gk[1] ? `Grok ${gk[1]}` : 'Grok'

  if (low.includes('codestral')) return 'Codestral'
  if (low.includes('pixtral')) return 'Pixtral'
  if (low.includes('mistral')) return 'Mistral'
  if (low.includes('sonar')) return 'Sonar'

  return cleaned.length > 16 ? cleaned.slice(0, 15).trim() + '…' : cleaned
}

/** The model chooser beside the chat box. Auto is the default; a working free model is preferred. */
export function ModelPicker({ compact = false, placement = 'up' }: { compact?: boolean; placement?: 'up' | 'down' }) {
  const [st, setSt] = useState<State | null>(null)
  const [err, setErr] = useState('')
  const [skipNote, setSkipNote] = useState('')
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [value, setValue] = useState(chatModel)
  const [checking, setChecking] = useState('')
  const box = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState<{ left: number; top: number; bottom: number; up: boolean; max: number } | null>(null)  // null: a sheet on the phone
  const phoneOnly = useStore((s) => isStandaloneConn(s.conn))

  const refresh = (fresh = false) => {
    setErr(''); setSkipNote('')
    load(fresh).then((s) => {
      setSt(s)
      const picked = s.models.find((m) => m.value === value)
      if (value !== 'auto' && (!picked || picked.status === 'failed')) choose('auto')
    }).catch((e) => setErr(String(e.message || e)))
  }
  useEffect(() => { refresh() }, [])
  useEffect(() => { const f = () => setValue(chatModel()); addEventListener('fulato:model-chosen', f); return () => removeEventListener('fulato:model-chosen', f) }, [])
  useEffect(() => {
    const onChanged = () => refresh(true)
    window.addEventListener('fulato:models-changed', onChanged)
    return () => window.removeEventListener('fulato:models-changed', onChanged)
  }, [])
  useEffect(() => {
    if (!open) { setQ(''); setSkipNote(''); return }
    const out = (e: MouseEvent) => { const t = e.target as Node; if (!box.current?.contains(t) && !panel.current?.contains(t)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setOpen(false) } }
    const gone = menuOpened(() => setOpen(false))
    addEventListener('mousedown', out); addEventListener('keydown', esc, true); addEventListener('resize', place)
    return () => { gone(); removeEventListener('mousedown', out); removeEventListener('keydown', esc, true); removeEventListener('resize', place) }
  }, [open])
  // Drawn over the whole window, so a narrow side panel cannot cut it off
  const place = () => {
    const r = box.current?.getBoundingClientRect()
    if (!r || matchMedia('(max-width: 639px)').matches) { setAt(null); return }
    const above = r.top - 20, below = innerHeight - r.bottom - 20
    const up = placement === 'up' ? above >= 260 || above > below : below < 260 && above > below
    setAt({ left: Math.max(12, Math.min(r.left, innerWidth - 328)), top: r.bottom + 8, bottom: innerHeight - r.top + 8, up, max: Math.min(420, up ? above : below) })
  }
  const choose = (v: string) => { localStorage.setItem(KEY(), v); setValue(v); setOpen(false) }
  /** Online models are checked before selection; unavailable ones are omitted cleanly. */
  const pick = async (m: ModelOpt) => {
    if (m.value === 'auto' || m.status === 'ready') return choose(m.value)
    setChecking(m.value); setSkipNote('')
    try {
      const r = await post('/api/ws/models/check', { model: m.value })
      if (r.ok) {
        const upd = (x: ModelOpt): ModelOpt => x.value === m.value ? { ...x, status: 'ready', error: undefined } : x
        setSt((s) => s && { ...s, models: s.models.map(upd) })
        cache = cache && cache.then((s) => ({ ...s, models: s.models.map(upd) }))
        choose(m.value)
      } else {
        setSt((s) => s && { ...s, models: s.models.filter((x) => x.value !== m.value) })
        cache = cache && cache.then((s) => ({ ...s, models: s.models.filter((x) => x.value !== m.value) }))
        setSkipNote(`${m.label} is not available and was hidden`)
      }
    } catch (e: any) {
      setSt((s) => s && { ...s, models: s.models.filter((x) => x.value !== m.value) })
      setSkipNote(`${m.label}: ${String(e.message || e).slice(0, 70)}`)
    } finally { setChecking('') }
  }

  const cur = st?.models.find((m) => m.value === value)
  const short = shortModelName(cur?.label || '', value)
  const needle = q.trim().toLowerCase()
  const visibleModels = st
    ? st.models.filter((m) => m.status !== 'failed' && (!needle || m.label.toLowerCase().includes(needle) || (m.provider || '').toLowerCase().includes(needle) || m.group.toLowerCase().includes(needle)))
    : []
  const rawGroups = [...new Set(visibleModels.map((m) => m.group))]
  const rank = (g: string) => g === 'Recommended' ? 0 : g === 'Free Models' ? 1 : (g === 'On this device' || g === 'On this PC') ? 2 : 3
  const groups = [...rawGroups].sort((a, b) => rank(a) - rank(b))
  return (
    <div ref={box} className="relative shrink-0">
      <button type="button" onClick={() => { place(); setOpen(!open); if (!st) refresh(true) }} aria-haspopup="listbox" aria-expanded={open}
        title={value === 'auto' ? `Model: Auto${st ? ` (${st.models[0]?.note || st.main})` : ''}` : `Model: ${cur?.label || value}`}
        className={`model-pill h-7 sm:h-8 rounded-full flex items-center gap-1 px-2.5 text-[12px] font-medium transition-colors ${value !== 'auto' ? 'is-active' : ''}`}>
        {value === 'auto' ? <Sparkles size={13} strokeWidth={1.6} /> : cur?.online ? <Cloud size={13} strokeWidth={1.6} /> : <Cpu size={13} strokeWidth={1.6} />}
        <span className={`${compact ? 'hidden sm:inline' : ''} max-w-[104px] truncate`}>{short}</span>
        <ChevronDown size={11} strokeWidth={1.6} className="opacity-65 shrink-0" />
      </button>
      {open && createPortal(
        <>
          <div className="sm:hidden fixed inset-0 z-[1940] bg-black/50" onClick={(e) => { e.stopPropagation(); setOpen(false) }} />
          <div ref={panel} role="listbox" aria-label="Choose a model" onClick={(e) => e.stopPropagation()}
            style={at ? { left: at.left, maxHeight: at.max, ...(at.up ? { bottom: at.bottom } : { top: at.top }) } : undefined}
            className={`model-popover fixed z-[1950] flex flex-col overflow-hidden ${at ? 'w-[316px] rounded-[14px]' : 'pick-sheet'}`}>
            <div className="shrink-0 flex items-center justify-between px-3 py-2 border-b border-[var(--border-1)]">
              <span className="text-[12px] font-medium text-[var(--text-2)]">Model{st && !st.online ? ' · offline' : ''}</span>
              <div className="flex items-center gap-1">
                <button type="button" onClick={() => refresh(true)} className="p-1.5 rounded-lg text-[var(--text-3)] hover:text-[var(--text-1)] hover:bg-[var(--surface-3)] transition-colors" title="Refresh models"><RefreshCw size={14} strokeWidth={1.5} /></button>
                <button type="button" onClick={() => setOpen(false)} className="sm:hidden p-1.5 rounded-lg text-[var(--text-3)] hover:text-[var(--text-1)]" aria-label="Close"><X size={14} strokeWidth={1.5} /></button>
              </div>
            </div>
            {st && st.models.length > 8 && (
              <div className="shrink-0 px-2.5 py-2 border-b border-[var(--border-1)]">
                <div className="relative">
                  <Search size={14} strokeWidth={1.5} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)] pointer-events-none" />
                  <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search models"
                    className="model-search w-full h-8 pl-8 pr-7 rounded-lg text-[12.5px] outline-none" />
                  {q && <button type="button" onClick={() => setQ('')} className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--text-3)] hover:text-[var(--text-1)]"><X size={12} strokeWidth={1.5} /></button>}
                </div>
              </div>
            )}
            {skipNote && (
              <div className="shrink-0 px-3 py-1.5 text-[11.5px] text-amber-500 border-b border-[var(--border-1)] flex items-center justify-between gap-2">
                <span className="truncate">{skipNote}</span>
                <button type="button" onClick={() => setSkipNote('')} className="shrink-0 opacity-70 hover:opacity-100"><X size={12} /></button>
              </div>
            )}
            <div className="flex-1 min-h-0 overflow-y-auto scroll-thin p-1.5">
              {!st && !err && <div className="flex items-center gap-2 px-2 py-3 text-[12.5px] text-[var(--text-3)]"><Loader2 size={14} className="animate-spin" />Checking available models…</div>}
              {err && <div className="px-2 py-2 text-[12px] text-rose-400">Could not load models: {err}</div>}
              {st && !groups.length && <div className="px-2 py-4 text-center text-[12px] text-[var(--text-3)]">No models match “{q}”</div>}
              {groups.map((g) => {
                const items = visibleModels.filter((m) => m.group === g)
                return (
                  <div key={g} className="py-0.5">
                    {g !== 'Recommended' && (
                      <div className="px-2.5 pt-2 pb-1 flex items-center justify-between text-[11.5px] font-medium">
                        <span className={g === 'Free Models' ? 'text-emerald-400' : 'text-[var(--text-3)]'}>
                          {g === 'Free Models' ? 'Free models' : g}
                        </span>
                        <span className="text-[11px] tabular-nums text-[var(--text-3)]">{items.length}</span>
                      </div>
                    )}
                    {items.map((m) => {
                      const off = !!m.online && !st!.online
                      return (
                        <button type="button" key={m.value} role="option" aria-selected={m.value === value} disabled={off || !!checking} onClick={() => pick(m)}
                          className={`model-row w-full text-left flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-[12.5px] transition-colors ${m.value === value ? 'is-selected' : ''} disabled:opacity-40 disabled:cursor-not-allowed`}>
                          <span className={`shrink-0 ${m.free ? 'text-emerald-400' : 'text-[var(--text-3)]'}`}>{m.value === 'auto' ? <Sparkles size={14} strokeWidth={1.5} /> : m.online ? <Cloud size={14} strokeWidth={1.5} /> : <Cpu size={14} strokeWidth={1.5} />}</span>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate font-medium">{m.label}</span>
                            <span className="block text-[11px] truncate text-[var(--text-3)]">
                              {m.value === 'auto' ? m.note : off ? 'Offline' : checking === m.value ? 'Checking…'
                                : m.online ? `${m.provider ? m.provider + ' · ' : ''}${m.status === 'ready' ? 'ready' : 'online'}` : (g === 'On this device' ? 'On this device' : 'On this PC')}
                              {m.vision && m.value !== 'auto' ? ' · vision' : ''}
                            </span>
                          </span>
                          {m.vision && m.value !== 'auto' && <Eye size={12} strokeWidth={1.5} className="text-[var(--text-3)] shrink-0" />}
                          {checking === m.value && <Loader2 size={13} className="animate-spin shrink-0" />}
                          {m.value === value && <Check size={14} strokeWidth={1.8} className="text-[#3b82f6] shrink-0" />}
                        </button>
                      )
                    })}
                  </div>
                )
              })}
            </div>
            {!phoneOnly && st && st.models.length > 2 && <button type="button" onClick={() => { setOpen(false); openCompare() }}
              className="shrink-0 flex items-center gap-2 px-3.5 py-2.5 text-[12.5px] font-medium text-[var(--text-2)] hover:text-[var(--text-1)] border-t border-[var(--border-1)]"><Columns3 size={14} strokeWidth={1.5} />Compare models</button>}
          </div>
        </>, document.body)}
    </div>
  )
}
