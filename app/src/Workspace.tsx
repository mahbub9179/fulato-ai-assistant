import { useEffect, useMemo, useRef, useState } from 'react'
import { create } from 'zustand'
import {
  AlertTriangle, AppWindow, ArrowLeft, Bold, Check, ChevronRight, Code2, Combine, Copy, Download, ExternalLink, FileText,
  Folder, FolderOpen, Globe, Heading1, Heading2, Image as ImageIcon, Italic, LayoutGrid, List, ListOrdered, Loader2, Lock,
  Maximize, PanelRight, PenLine, Pilcrow, Plus, Quote, Redo2, RotateCcw, Save, Scissors, Search, Send, Sparkles, Square,
  Star, Table, Trash2, Underline, Undo2, Upload, Wand2, X, ZoomIn, ZoomOut, FilePlus2,
} from 'lucide-react'
import { api, getSession, isStandaloneConn, mediaUrl, post, toast, useStore } from './api'
import { chatModel } from './ModelPicker'
import { highlight, langOf, MAX_HIGHLIGHT } from './highlight'
import { MicButton, SpeakButton } from './voice'

// ── shared state: one store for all six environments, kept while the app is open ─────────────
export type WsId = 'write' | 'docs' | 'code' | 'research' | 'apps' | 'visual'
type Turn = { role: 'user' | 'ai' | 'error'; text: string; model?: string; ms?: number }
type Info = { capabilities: Record<string, string>; models: Model[]; online: boolean; main: string }
type Model = { value: string; label: string; group: string; vision?: boolean; online?: boolean; note?: string }

type WsState = {
  open: WsId | null
  info: Info | null
  model: string
  chats: Partial<Record<WsId, Turn[]>>
  set: (p: Partial<WsState>) => void
  say: (id: WsId, t: Turn) => void
}
export const useWs = create<WsState>((set) => ({
  open: null, info: null, model: 'auto', chats: {},
  set: (p) => set(p),
  say: (id, t) => set((s) => ({ chats: { ...s.chats, [id]: [...(s.chats[id] || []).slice(-40), t] } })),
}))
export const openWorkspace = (id: WsId) => useWs.getState().set({ open: id })

const ENVS: { id: WsId; label: string; icon: any; admin?: boolean; hint: string }[] = [
  { id: 'write', label: 'Writing Studio', icon: PenLine, hint: 'Write, edit and polish documents' },
  { id: 'docs', label: 'Document Studio', icon: FileText, hint: 'Read, search and ask about PDF, Word, PowerPoint and Excel files' },
  { id: 'code', label: 'Development Studio', icon: Code2, admin: true, hint: 'Open a project, read and edit code with AI help' },
  { id: 'research', label: 'Research Studio', icon: Globe, hint: 'Researched reports with real, cited sources' },
  { id: 'apps', label: 'App Launcher', icon: LayoutGrid, admin: true, hint: "Open the apps on this PC" },
  { id: 'visual', label: 'Visual Intelligence', icon: ImageIcon, hint: 'Ask questions about pictures, screenshots and diagrams' },
]

const STATUS: Record<string, [string, string]> = {
  available: ['Available', 'text-emerald-300'], needs_internet: ['Needs internet', 'text-amber-300'],
  needs_install: ['Needs installation', 'text-amber-300'], needs_permission: ['Admin only', 'text-slate-400'],
  in_development: ['In development', 'text-slate-400'], unsupported: ['Not supported', 'text-slate-500'],
}
const cap = (k: string) => useWs.getState().info?.capabilities?.[k] || 'available'
function CapTag({ k }: { k: string }) {
  const s = useWs((st) => st.info?.capabilities?.[k])
  if (!s || s === 'available') return null
  const [t, c] = STATUS[s] || [s, 'text-slate-400']
  return <span className={`text-[10.5px] ${c} whitespace-nowrap`}>{t}</span>
}

function raw(path: string, body: unknown) {
  const c = useStore.getState().conn!
  return fetch(c.base + path, { method: 'POST', body: JSON.stringify(body),
    headers: { 'Content-Type': 'application/json', 'X-Token': c.token, 'X-Session': getSession() } })
}
async function download(title: string, html: string, format: string) {
  try {
    const c = useStore.getState().conn
    if (isStandaloneConn(c)) {
      const safeTitle = (title || 'document').replace(/[^a-z0-9._-]+/gi, '_')
      const isHtml = format === 'html'
      const content = isHtml
        ? `<!doctype html><html><head><meta charset="utf-8"><title>${safeTitle}</title></head><body>${html}</body></html>`
        : stripTags(html)
      const ext = isHtml ? 'html' : format === 'md' ? 'md' : 'txt'
      const blob = new Blob([content], { type: isHtml ? 'text/html;charset=utf-8' : 'text/plain;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a'); a.href = url; a.download = `${safeTitle}.${ext}`; a.click()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
      toast(`Saved ${safeTitle}.${ext}`)
      return
    }
    const r = await raw('/api/ws/export', { title, html, format })
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'Export failed')
    const name = decodeURIComponent((r.headers.get('Content-Disposition') || '').split("''")[1] || `${title}.${format}`)
    const url = URL.createObjectURL(await r.blob())
    const a = document.createElement('a'); a.href = url; a.download = name; a.click()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
    toast(`Saved ${name} to your Downloads`)
  } catch (e: any) { toast(String(e.message || e), false) }
}
async function upload(file: File) {
  const fd = new FormData(); fd.append('file', file)
  return api('/api/ws/files', { method: 'POST', body: fd })
}
const ago = (t?: number) => {
  if (!t) return ''
  const s = Date.now() / 1000 - t
  return s < 60 ? 'just now' : s < 3600 ? `${Math.floor(s / 60)} min ago` : s < 86400 ? `${Math.floor(s / 3600)} h ago` : new Date(t * 1000).toLocaleDateString()
}
const bytes = (n: number) => n > 1 << 20 ? `${(n / (1 << 20)).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
function useMedia(q: string) {
  const [m, setM] = useState(() => matchMedia(q).matches)
  useEffect(() => { const l = matchMedia(q); const f = () => setM(l.matches); l.addEventListener('change', f); return () => l.removeEventListener('change', f) }, [q])
  return m
}

// ── context each environment gives the AI (current work, selection, file, picture) ─────────────
type Ctx = { context?: string; selection?: string; file_id?: string; image_ids?: string[] }
type Apply = { label: string; run: (text: string) => void }[]
type EnvProps = { setCtx: (f: () => Ctx) => void; setApply: (a: Apply) => void; send: (p: string) => void }

// ── the shell ───────────────────────────────────────────────────────────────────────────────
export function Workspace() {
  const { open, set, info } = useWs()
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const standalone = useStore((s) => isStandaloneConn(s.conn))
  const uid = useStore((s) => s.user?.id || '')
  // another account signed in: its own model list, model choice and AI chats, nothing of the previous one
  useEffect(() => { set({ info: null, chats: {}, model: localStorage.getItem('ws.model.' + (uid || 'none')) || 'auto' }) }, [uid])
  const wide = useMedia('(min-width: 1100px)')
  const [panel, setPanel] = useState(() => window.matchMedia('(min-width: 1100px)').matches)
  const ctxRef = useRef<() => Ctx>(() => ({}))
  const [apply, setApply] = useState<Apply>([])
  const sendRef = useRef<(p: string) => void>(() => {})
  useEffect(() => { if (open && !info) api<Info>('/api/ws/info').then((i) => set({ info: i })).catch(() => {}) }, [open, uid, info])
  useEffect(() => {
    const onChange = () => set({ info: null })
    window.addEventListener('fulato:models-changed', onChange)
    return () => window.removeEventListener('fulato:models-changed', onChange)
  }, [])
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape' && !document.querySelector('[data-ws-modal]')) set({ open: null }) }
    addEventListener('keydown', k); return () => removeEventListener('keydown', k)
  }, [])
  if (!open) return null
  const env = ENVS.find((e) => e.id === open)!
  const canEnv = (e: (typeof ENVS)[number]) => !e.admin || isAdmin || (e.id === 'code' && standalone)
  const envs = ENVS.filter(canEnv)
  const props: EnvProps = { setCtx: (f) => { ctxRef.current = f }, setApply, send: (p) => { setPanel(true); sendRef.current(p) } }
  if (!canEnv(env)) return null
  return (
    <div className="fixed inset-0 z-[55] bg-[#090c11] text-slate-200 flex flex-col pt-safe pb-safe" role="dialog" aria-label={env.label}>
      <header className="shrink-0 flex items-center gap-2 h-12 px-2 sm:px-3 border-b border-white/[.07] bg-[#0c1017]">
        <button onClick={() => set({ open: null })} className="ws-btn" title="Back to Home (Esc)" aria-label="Back to Home"><ArrowLeft size={16} /><span className="hidden sm:inline">Home</span></button>
        <nav aria-label="Breadcrumb" className="hidden md:flex items-center gap-1.5 text-[13px] text-slate-500 min-w-0">
          <span>FULATO</span><ChevronRight size={13} /><span className="text-slate-200 font-medium truncate">{env.label}</span>
        </nav>
        <div className="flex-1 min-w-0 flex md:justify-center overflow-x-auto no-scrollbar">
          <div className="flex items-center gap-0.5 p-0.5 rounded-lg bg-black/30 border border-white/[.06]">
            {envs.map((e) => (
              <button key={e.id} onClick={() => set({ open: e.id })} title={e.label} aria-current={open === e.id}
                className={`h-8 px-2.5 rounded-md text-[12.5px] flex items-center gap-1.5 whitespace-nowrap transition-colors ${open === e.id ? 'bg-[#1b2433] text-white' : 'text-slate-400 hover:text-slate-200'}`}>
                <e.icon size={14} /><span className={open === e.id ? '' : 'hidden xl:inline'}>{e.label.replace(' Studio', '').replace(' Intelligence', '')}</span>
              </button>
            ))}
          </div>
        </div>
        <button onClick={() => setPanel(!panel)} className={`ws-btn ${panel ? 'text-[#8ab8ff]' : ''}`} title="AI assistant panel" aria-pressed={panel}><PanelRight size={16} /><span className="hidden sm:inline">Assistant</span></button>
      </header>
      <div className="flex-1 min-h-0 flex">
        <main className="flex-1 min-w-0 min-h-0 flex flex-col">
          {open === 'write' && <WritingStudio {...props} />}
          {open === 'docs' && <DocumentStudio {...props} />}
          {open === 'code' && <DevStudio {...props} />}
          {open === 'research' && <ResearchStudio {...props} />}
          {open === 'apps' && <AppLauncher {...props} />}
          {open === 'visual' && <VisualStudio {...props} />}
        </main>
        {/* always mounted, so a tool button can send even while the panel is hidden */}
          <aside className={!panel ? 'hidden' : wide ? 'w-[380px] shrink-0 border-l border-white/[.07] bg-[#0b0f15] flex flex-col min-h-0'
            : 'fixed inset-x-0 bottom-0 top-12 z-10 bg-[#0b0f15] flex flex-col min-h-0 border-t border-white/10'}>
            <AiPanel id={open} ctx={() => ctxRef.current()} apply={apply} bindSend={(f) => { sendRef.current = f }} onClose={wide ? undefined : () => setPanel(false)} />
          </aside>
      </div>
    </div>
  )
}

// ── the AI panel: same brain, same models, context from the open environment ──────────────────
function AiPanel({ id, ctx, apply, bindSend, onClose }: { id: WsId; ctx: () => Ctx; apply: Apply; bindSend: (f: (p: string) => void) => void; onClose?: () => void }) {
  const { chats, say, model, info, set } = useWs()
  const turns = chats[id] || []
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [useCtx, setUseCtx] = useState(true)
  const [t0, setT0] = useState(0)
  const [, tick] = useState(0)
  const [pics, setPics] = useState<string[]>([])
  const abort = useRef<AbortController | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const fileIn = useRef<HTMLInputElement>(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [turns.length, busy])
  useEffect(() => { if (!busy) return; const i = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(i) }, [busy])
  const run = async (prompt: string) => {
    if (!prompt.trim() || busy) return
    const c = useCtx ? ctx() : {}
    say(id, { role: 'user', text: prompt + (pics.length ? `  [${pics.length} picture${pics.length > 1 ? 's' : ''}]` : '') })
    setText(''); setBusy(true); setT0(Date.now())
    abort.current = new AbortController()
    try {
      const r = await api('/api/ws/ai', { method: 'POST', signal: abort.current.signal,
        body: JSON.stringify({ kind: id === 'apps' ? 'apps' : id, prompt, model, ...c, images: pics }) })
      say(id, { role: 'ai', text: r.text || '(empty answer)', model: r.model, ms: r.ms })
      setPics([])
    } catch (e: any) {
      say(id, { role: 'error', text: e.name === 'AbortError' ? 'Stopped. (If the model was still writing, its answer is discarded.)' : String(e.message || e) })
    } finally { setBusy(false) }
  }
  bindSend(run)
  const addPic = (f?: File) => {
    if (!f) return
    const r = new FileReader(); r.onload = () => setPics((p) => [...p, String(r.result)].slice(0, 4)); r.readAsDataURL(f)
  }
  const models = info?.models || []
  const groups = [...new Set(models.map((m) => m.group))]
  return (
    <div className="flex flex-col min-h-0 h-full">
      <div className="h-11 shrink-0 flex items-center gap-2 px-3 border-b border-white/[.06]">
        <Sparkles size={15} className="text-[#8ab8ff]" /><span className="text-[13px] font-medium text-slate-100 flex-1">Assistant</span>
        <label className="flex items-center gap-1.5 text-[11.5px] text-slate-400 cursor-pointer" title="Send the open document, file or picture with your request">
          <input type="checkbox" className="w-3.5 h-3.5" checked={useCtx} onChange={(e) => setUseCtx(e.target.checked)} />Use current work</label>
        {turns.length > 0 && <button className="ws-icon" title="Clear this conversation" onClick={() => set({ chats: { ...useWs.getState().chats, [id]: [] } })}><Trash2 size={14} /></button>}
        {onClose && <button className="ws-icon" onClick={onClose} aria-label="Close assistant"><X size={16} /></button>}
      </div>
      <div className="flex-1 min-h-0 overflow-y-auto px-3 py-3 space-y-3">
        {!turns.length && <p className="text-[12.5px] text-slate-500 leading-relaxed">Ask anything. With "Use current work" on, the assistant sees what is open here{id === 'write' ? ' and the text you selected' : ''}. You can also ask unrelated questions.</p>}
        {turns.map((t, i) => (
          <div key={i} className={t.role === 'user' ? 'ml-6' : ''}>
            <div dir="auto" className={`bn rounded-lg px-3 py-2 text-[13.5px] leading-relaxed whitespace-pre-wrap break-words select-text ${t.role === 'user' ? 'bg-[#1a2230] text-slate-100' : t.role === 'error' ? 'bg-rose-500/10 text-rose-200 border border-rose-400/20' : 'bg-[#121a26] text-slate-100 border border-white/[.06]'}`}>
              {t.role === 'ai' ? <RichCode text={plainText(t.text)} /> : t.text}
            </div>
            {t.role === 'ai' && (
              <div className="flex flex-wrap items-center gap-1 mt-1">
                {apply.map((a) => <button key={a.label} className="ws-chip" onClick={() => a.run(t.text)}><Check size={12} />{a.label}</button>)}
                <button className="ws-chip" onClick={() => { navigator.clipboard.writeText(plainText(t.text).replace(/\*\*(.+?)\*\*/g, '$1')); toast('Copied') }}><Copy size={12} />Copy</button>
                <SpeakButton text={plainText(t.text)} />
                <span className="text-[10.5px] text-slate-600 ml-auto">{t.model}{t.ms ? ` · ${(t.ms / 1000).toFixed(1)}s` : ''}</span>
              </div>
            )}
          </div>
        ))}
        {busy && <div className="flex items-center gap-2 text-[12.5px] text-slate-400"><Loader2 size={14} className="animate-spin text-[#8ab8ff]" />Working · {Math.round((Date.now() - t0) / 1000)}s</div>}
        <div ref={end} />
      </div>
      <div className="shrink-0 border-t border-white/[.06] p-2.5 space-y-2">
        {pics.length > 0 && <div className="flex gap-1.5">{pics.map((p, i) => (
          <span key={i} className="relative"><img src={p} className="h-12 w-12 object-cover rounded" alt="" />
            <button className="absolute -top-1.5 -right-1.5 bg-black rounded-full p-0.5" onClick={() => setPics(pics.filter((_, j) => j !== i))} aria-label="Remove picture"><X size={11} /></button></span>))}</div>}
        <textarea dir="auto" rows={2} value={text} onChange={(e) => setText(e.target.value)} placeholder="Ask or tell FULATO what to do…"
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); run(text) } }}
          className="bn w-full resize-none rounded-lg bg-[#0e131b] border border-white/[.08] focus:border-[#5b9dff]/60 outline-none px-3 py-2 text-[13.5px] text-slate-100 placeholder:text-slate-600" />
        <div className="flex items-center gap-1.5">
          <input ref={fileIn} type="file" accept="image/*" hidden onChange={(e) => { addPic(e.target.files?.[0]); e.target.value = '' }} />
          <button className="ws-icon" title="Attach a picture" onClick={() => fileIn.current?.click()}><ImageIcon size={15} /></button>
          <MicButton onText={(w) => setText((old) => (old.trim() ? old.trimEnd() + ' ' : '') + w)} />
          <select value={model} onChange={(e) => { set({ model: e.target.value }); localStorage.setItem('ws.model.' + (useStore.getState().user?.id || 'none'), e.target.value) }}
            className="flex-1 min-w-0 h-8 rounded-md bg-[#0e131b] border border-white/[.08] text-[12px] text-slate-300 px-1.5" title="Model" aria-label="Model">
            {!models.length && <option value="auto">Auto</option>}
            {groups.map((g) => <optgroup key={g} label={g}>{models.filter((m) => m.group === g).map((m) => (
              <option key={m.value} value={m.value} disabled={m.online && !info?.online}>{m.label}{m.vision && m.value !== 'auto' ? ' · vision' : ''}{m.online && !info?.online ? ' (offline)' : ''}</option>))}</optgroup>)}
          </select>
          {busy ? <button className="ws-btn !h-8 text-rose-200" onClick={() => abort.current?.abort()}><Square size={13} />Stop</button>
            : <button className="ws-btn ws-primary !h-8" disabled={!text.trim()} onClick={() => run(text)}><Send size={13} />Send</button>}
        </div>
      </div>
    </div>
  )
}
const stripTags = (h: string) => /<\/?(p|h\d|ul|li|strong|em|table|br)\b/i.test(h)
  ? h.replace(/<br\s*\/?>/gi, '\n').replace(/<\/(p|h\d|li|tr)>/gi, '\n').replace(/<li[^>]*>/gi, '• ').replace(/<[^>]+>/g, '').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\n{3,}/g, '\n\n').trim()
  : h
/** Reply text for reading: HTML turned to plain lines, markdown headings and bullets tidied (code blocks kept). */
const plainText = (h: string) => {
  let code = false
  return stripTags(h).split('\n').map((l) => {
    if (l.trimStart().startsWith('```')) { code = !code; return l }
    if (code) return l
    return l.replace(/^(\s*)#{1,6}\s+(.*)$/, '$1**$2**').replace(/^(\s*)[*-]\s+/, '$1• ')
  }).join('\n')
}
/** A fenced code block, coloured by language, with its own Copy button. */
export function CodeBlock({ code, lang }: { code: string; lang: string }) {
  const l = langOf(lang)
  const html = useMemo(() => highlight(code, l), [code, l])
  return (
    <div className="my-1.5 rounded-md border border-white/[.08] bg-[#0b0e13] overflow-hidden whitespace-normal">
      <div className="flex items-center h-7 px-2 text-[11px] text-slate-500 border-b border-white/[.06]"><span className="flex-1">{lang || 'code'}</span>
        <button className="hover:text-white flex items-center gap-1" onClick={() => { navigator.clipboard.writeText(code); toast('Code copied') }}><Copy size={11} />Copy</button></div>
      <pre className="hl m-0 p-2.5 overflow-x-auto font-mono text-[12.5px] leading-[1.5] text-slate-200 whitespace-pre" dir="ltr" dangerouslySetInnerHTML={{ __html: html }} />
    </div>
  )
}

/** Reply text with ```code``` blocks shown as coloured code and **bold** as bold. */
export function RichCode({ text }: { text: string }) {
  const parts = text.split(/```([\w+#.-]*)[^\n]*\n([\s\S]*?)(?:```|$)/g)
  if (parts.length === 1) return <Rich text={text} />
  const out: React.ReactNode[] = []
  for (let i = 0; i < parts.length; i += 3) {
    if (parts[i]) out.push(<Rich key={i} text={parts[i].replace(/^\n+|\n+$/g, '')} />)
    if (i + 2 < parts.length) out.push(<CodeBlock key={i + 'c'} lang={parts[i + 1]} code={parts[i + 2].replace(/\n$/, '')} />)
  }
  return <>{out}</>
}

/** Shows **bold** as bold; everything else stays plain text (never raw HTML). */
function Rich({ text }: { text: string }) {
  return <>{text.split(/(\*\*[^*\n]+\*\*)/g).map((p, i) => p.startsWith('**') && p.endsWith('**') && p.length > 4
    ? <strong key={i} className="font-semibold text-white">{p.slice(2, -2)}</strong> : p)}</>
}
const cleanHtml = (t: string) => {
  const s = t.replace(/^```(?:html)?\s*|```\s*$/g, '').trim()
  return /<\/?(p|h\d|ul|ol|li|strong|em|table)\b/i.test(s) ? s : s.split(/\n{2,}/).map((p) => `<p>${p.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/\n/g, '<br>')}</p>`).join('')
}

// ── small shared parts ───────────────────────────────────────────────────────────────────────
function Side({ title, action, children }: { title: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <aside className="hidden lg:flex w-[250px] shrink-0 border-r border-white/[.07] bg-[#0b0f15] flex-col min-h-0">
      <div className="h-11 shrink-0 flex items-center justify-between px-3 border-b border-white/[.06]"><span className="text-[12px] uppercase tracking-wider text-slate-500">{title}</span>{action}</div>
      <div className="flex-1 min-h-0 overflow-y-auto p-1.5">{children}</div>
    </aside>
  )
}
function Bar({ children }: { children: React.ReactNode }) {
  return <div className="shrink-0 min-h-11 flex flex-wrap items-center gap-1 px-2 py-1.5 border-b border-white/[.07] bg-[#0c1017]">{children}</div>
}
function Empty({ icon: I, title, text, children }: { icon: any; title: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="flex-1 grid place-items-center p-6 text-center">
      <div className="max-w-sm">
        <I size={30} className="mx-auto text-slate-600" />
        <h2 className="mt-3 text-[15px] font-semibold text-slate-100">{title}</h2>
        <p className="mt-1.5 text-[13px] text-slate-400 leading-relaxed">{text}</p>
        {children && <div className="mt-4 flex flex-wrap justify-center gap-2">{children}</div>}
      </div>
    </div>
  )
}
function Row({ active, onClick, icon: I, title, sub, onDelete }: { active?: boolean; onClick: () => void; icon: any; title: string; sub?: string; onDelete?: () => void }) {
  return (
    <div className={`group flex items-center gap-2 rounded-md px-2 py-1.5 cursor-pointer ${active ? 'bg-[#1a2333] text-white' : 'text-slate-300 hover:bg-white/[.04]'}`} onClick={onClick}>
      <I size={14} className="shrink-0 text-slate-500" />
      <div className="min-w-0 flex-1"><div className="bn text-[13px] truncate">{title}</div>{sub && <div className="text-[10.5px] text-slate-500 truncate">{sub}</div>}</div>
      {onDelete && <button className="opacity-0 group-hover:opacity-100 ws-icon !w-6 !h-6" title="Delete" onClick={(e) => { e.stopPropagation(); onDelete() }}><Trash2 size={12} /></button>}
    </div>
  )
}
function MobileList({ children }: { children: React.ReactNode }) {
  return <div className="lg:hidden shrink-0 flex gap-1.5 overflow-x-auto no-scrollbar px-2 py-1.5 border-b border-white/[.07]">{children}</div>
}

// ── 1. Writing Studio ───────────────────────────────────────────────────────────────────────
type Doc = { id: string; title: string; updated?: number; words?: number }
const wsDraft: { id: string | null; title: string; html: string } = { id: null, title: 'Untitled document', html: '' }

function WritingStudio({ setCtx, setApply, send }: EnvProps) {
  const [docs, setDocs] = useState<Doc[]>([])
  const [id, setId] = useState<string | null>(wsDraft.id)
  const [title, setTitle] = useState(wsDraft.title)
  const [state, setState] = useState<'saved' | 'saving' | 'unsaved'>('saved')
  const [count, setCount] = useState({ w: 0, c: 0 })
  const ed = useRef<HTMLDivElement>(null)
  const sel = useRef<Range | null>(null)
  const timer = useRef<number>(0)
  const list = () => api('/api/ws/docs?kind=write').then((r) => setDocs(r.docs)).catch(() => {})
  useEffect(() => { list(); if (ed.current) ed.current.innerHTML = wsDraft.html; recount() }, [])
  const recount = () => { const t = ed.current?.innerText || ''; setCount({ w: (t.match(/\S+/g) || []).length, c: t.replace(/\s/g, '').length }) }
  const save = async (now = false) => {
    clearTimeout(timer.current)
    const go = async () => {
      setState('saving')
      try {
        const d = await post('/api/ws/docs', { id: wsDraft.id, kind: 'write', title: wsDraft.title, html: wsDraft.html })
        wsDraft.id = d.id; setId(d.id); setState('saved'); list()
      } catch (e: any) { setState('unsaved'); toast(String(e.message || e), false) }
    }
    if (now) await go(); else timer.current = window.setTimeout(go, 1500)
  }
  const changed = () => { wsDraft.html = ed.current?.innerHTML || ''; setState('unsaved'); recount(); if (wsDraft.html.trim() || wsDraft.id) save() }
  const openDoc = async (d: Doc) => {
    if (state === 'unsaved') await save(true)
    const full = await api(`/api/ws/docs/${d.id}`)
    Object.assign(wsDraft, { id: full.id, title: full.title, html: full.html })
    setId(full.id); setTitle(full.title); if (ed.current) ed.current.innerHTML = full.html; setState('saved'); recount()
  }
  const fresh = async () => {
    if (state === 'unsaved') await save(true)
    Object.assign(wsDraft, { id: null, title: 'Untitled document', html: '' }); setId(null); setTitle(wsDraft.title)
    if (ed.current) { ed.current.innerHTML = ''; ed.current.focus() }; setState('saved'); recount()
  }
  const remember = () => { const s = getSelection(); if (s && s.rangeCount && ed.current?.contains(s.anchorNode)) sel.current = s.getRangeAt(0).cloneRange() }
  const selected = () => (sel.current && !sel.current.collapsed ? sel.current.toString() : '')
  setCtx(() => ({ context: `Title: ${wsDraft.title}\n\n${wsDraft.html}`, selection: selected() }))
  useEffect(() => {
    setApply([
      { label: 'Insert', run: (t) => { ed.current?.focus(); const r = sel.current; if (r) { const s = getSelection()!; s.removeAllRanges(); s.addRange(r); s.collapseToEnd() }
        document.execCommand('insertHTML', false, cleanHtml(t)); changed() } },
      { label: 'Replace selection', run: (t) => {
        const r = sel.current
        if (!r || r.collapsed) return toast('Select the text to replace first', false)
        if (!confirm('Replace the selected text with this answer?')) return
        ed.current?.focus(); const s = getSelection()!; s.removeAllRanges(); s.addRange(r)
        document.execCommand('insertHTML', false, cleanHtml(t)); changed() } },
    ])
  }, [])
  const cmd = (c: string, v?: string) => { ed.current?.focus(); document.execCommand(c, false, v); changed() }
  const tools: [string, string][] = [
    ['Improve', 'Improve the writing: clearer, smoother, same meaning.'], ['Rewrite', 'Rewrite this in fresh words, same meaning.'],
    ['Expand', 'Expand this with more useful detail.'], ['Summarize', 'Summarize this in a short paragraph.'],
    ['Fix grammar', 'Correct the grammar, spelling and punctuation only.'], ['Translate to Bangla', 'Translate into natural Bangla.'],
    ['Translate to English', 'Translate into natural English.'], ['Professional tone', 'Make the tone professional and polite.'],
    ['Friendly tone', 'Make the tone warm and friendly.'],
  ]
  const templates: [string, string][] = [
    ['Email', 'Write a professional email about: '], ['Business', 'Write a business document (proposal or report) about: '],
    ['Marketing', 'Write marketing copy for: '], ['Social post', 'Write a social media post about: '], ['Story', 'Write a short creative story about: '],
  ]
  const ask = (p: string) => { const s = selected(); send(s ? `${p} (Only the selected part.)` : `${p} (The whole document.)`) }
  return (
    <div className="flex-1 min-h-0 flex">
      <Side title="Documents" action={<button className="ws-icon" title="New document" onClick={fresh}><Plus size={15} /></button>}>
        {!docs.length && <p className="text-[12px] text-slate-500 px-2 py-2">Saved documents appear here.</p>}
        {docs.map((d) => <Row key={d.id} active={d.id === id} icon={FileText} title={d.title} sub={`${d.words} words · ${ago(d.updated)}`} onClick={() => openDoc(d)}
          onDelete={async () => { if (confirm(`Delete "${d.title}"? It moves to the workspace trash.`)) { await api(`/api/ws/docs/${d.id}`, { method: 'DELETE' }); if (d.id === id) fresh(); list() } }} />)}
      </Side>
      <div className="flex-1 min-w-0 flex flex-col">
        <MobileList>
          <button className="ws-chip" onClick={fresh}><Plus size={12} />New</button>
          {docs.map((d) => <button key={d.id} className={`ws-chip ${d.id === id ? '!border-[#5b9dff]/60' : ''}`} onClick={() => openDoc(d)}>{d.title}</button>)}
        </MobileList>
        <Bar>
          <input value={title} onChange={(e) => { setTitle(e.target.value); wsDraft.title = e.target.value; setState('unsaved'); save() }}
            className="bn bg-transparent text-[14px] font-medium text-white outline-none px-2 h-8 rounded hover:bg-white/[.04] focus:bg-white/[.05] min-w-0 w-48 sm:w-64" aria-label="Document title" />
          <span className="text-[11px] text-slate-500 mr-auto">{state === 'saving' ? 'Saving…' : state === 'saved' ? (id ? 'Saved' : 'Not saved yet') : 'Unsaved changes'}</span>
          <button className="ws-btn" onClick={() => save(true)} title="Save"><Save size={14} /><span className="hidden sm:inline">Save</span></button>
          {id && <button className="ws-btn" title="Duplicate" onClick={async () => { const d = await post(`/api/ws/docs/${id}/duplicate`, {}); list(); openDoc(d) }}><Copy size={14} /></button>}
          <ExportMenu title={title} html={() => ed.current?.innerHTML || ''} />
        </Bar>
        <Bar>
          {[[Undo2, 'undo', 'Undo'], [Redo2, 'redo', 'Redo']].map(([I, c, t]: any) => <button key={c} className="ws-icon" title={t} onClick={() => cmd(c)}><I size={15} /></button>)}
          <span className="ws-sep" />
          <button className="ws-icon" title="Heading" onClick={() => cmd('formatBlock', 'H2')}><Heading1 size={15} /></button>
          <button className="ws-icon" title="Subheading" onClick={() => cmd('formatBlock', 'H3')}><Heading2 size={15} /></button>
          <button className="ws-icon" title="Paragraph" onClick={() => cmd('formatBlock', 'P')}><Pilcrow size={15} /></button>
          <span className="ws-sep" />
          <button className="ws-icon" title="Bold" onClick={() => cmd('bold')}><Bold size={15} /></button>
          <button className="ws-icon" title="Italic" onClick={() => cmd('italic')}><Italic size={15} /></button>
          <button className="ws-icon" title="Underline" onClick={() => cmd('underline')}><Underline size={15} /></button>
          <span className="ws-sep" />
          <button className="ws-icon" title="Bulleted list" onClick={() => cmd('insertUnorderedList')}><List size={15} /></button>
          <button className="ws-icon" title="Numbered list" onClick={() => cmd('insertOrderedList')}><ListOrdered size={15} /></button>
          <button className="ws-icon" title="Quote" onClick={() => cmd('formatBlock', 'BLOCKQUOTE')}><Quote size={15} /></button>
          <button className="ws-icon" title="Table" onClick={() => cmd('insertHTML', '<table><tr><th>Column</th><th>Column</th></tr><tr><td>&nbsp;</td><td>&nbsp;</td></tr><tr><td>&nbsp;</td><td>&nbsp;</td></tr></table><p></p>')}><Table size={15} /></button>
        </Bar>
        <div className="shrink-0 flex gap-1 overflow-x-auto no-scrollbar px-2 py-1.5 border-b border-white/[.07]">
          <span className="text-[11px] text-slate-500 self-center pr-1 whitespace-nowrap">AI</span>
          {tools.map(([l, p]) => <button key={l} className="ws-chip" onMouseDown={(e) => e.preventDefault()} onClick={() => ask(p)}>{l}</button>)}
          <span className="ws-sep" />
          {templates.map(([l, p]) => <button key={l} className="ws-chip" onClick={() => { const t = prompt(p.replace(': ', '?').replace('about', 'What should it be about')); if (t) send(p + t) }}>{l}</button>)}
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto bg-[#0e1219]">
          <div ref={ed} contentEditable suppressContentEditableWarning spellCheck onInput={changed} onKeyUp={remember} onMouseUp={remember} onBlur={remember}
            data-placeholder="Start writing, or ask the assistant to write for you…"
            className="ws-doc bn mx-auto my-4 sm:my-8 max-w-[800px] min-h-[60vh] bg-[#121722] border border-white/[.06] rounded-md px-5 sm:px-12 py-8 sm:py-10 outline-none text-[15.5px] leading-[1.75] text-slate-100" />
        </div>
        <div className="shrink-0 h-7 flex items-center gap-3 px-3 text-[11px] text-slate-500 border-t border-white/[.07]">
          <span>{count.w} words</span><span>{count.c} characters</span><span className="ml-auto">English and Bangla supported</span>
        </div>
      </div>
    </div>
  )
}

function ExportMenu({ title, html }: { title: string; html: () => string }) {
  const [o, setO] = useState(false)
  return (
    <div className="relative">
      <button className="ws-btn" onClick={() => setO(!o)} aria-expanded={o}><Download size={14} /><span className="hidden sm:inline">Export</span></button>
      {o && <div className="absolute right-0 top-9 z-20 w-44 rounded-md border border-white/10 bg-[#121823] shadow-xl p-1" onMouseLeave={() => setO(false)}>
        {[['docx', 'Word (.docx)'], ['html', 'Web page (.html)'], ['md', 'Markdown (.md)'], ['txt', 'Plain text (.txt)']].map(([f, l]) => (
          <button key={f} className="w-full text-left px-2.5 py-1.5 rounded text-[13px] text-slate-200 hover:bg-white/[.06]" onClick={() => { setO(false); download(title, html(), f) }}>{l}</button>))}
      </div>}
    </div>
  )
}

// ── 2. Document Studio ──────────────────────────────────────────────────────────────────────
type FileMeta = { id: string; name: string; ext: string; size: number; added: number; kind: string; pages?: number; words?: number; has_text?: boolean; error?: string; width?: number; height?: number; format?: string; pages_text?: string[] }
let docSel: string | null = null

function useFiles(kind: string) {
  const [files, setFiles] = useState<FileMeta[] | null>(null)
  const load = () => api(`/api/ws/files?kind=${kind}`).then((r) => setFiles(r.files)).catch(() => setFiles([]))
  useEffect(() => { load() }, [])
  return { files, load }
}
function Dropper({ accept, onFiles, children }: { accept: string; onFiles: (f: File[]) => void; children: React.ReactNode }) {
  const [over, setOver] = useState(false)
  const inp = useRef<HTMLInputElement>(null)
  return (
    <div onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); onFiles([...e.dataTransfer.files]) }}
      className={`relative flex-1 min-h-0 flex flex-col ${over ? 'ring-2 ring-inset ring-[#5b9dff]/60' : ''}`}>
      <input ref={inp} type="file" multiple accept={accept} hidden onChange={(e) => { onFiles([...(e.target.files || [])]); e.target.value = '' }} />
      <span hidden data-pick onClick={() => inp.current?.click()} />
      {children}
    </div>
  )
}
const pick = (el: HTMLElement | null) => (el?.closest('.relative')?.querySelector('[data-pick]') as HTMLElement | null)?.click()

const OFFICE_KINDS: [string, string][] = [['xlsx', 'Excel'], ['pptx', 'PowerPoint'], ['docx', 'Word'], ['pdf', 'PDF']]
const EDITABLE = ['.xlsx', '.pptx', '.docx', '.pdf']
type OfficeResult = { file: FileMeta; applied?: string[]; skipped?: { reason: string }[]; summary?: string; model?: string }
type OfficePreview = { ops: any[]; applied: string[]; skipped: { reason: string }[]; before: string; after: string; summary?: string; model?: string }

/** Make a new Office file or PDF with the AI, or change an open one (always saved as a new file). */
function OfficeDialog({ mode, file, onClose, onDone }: { mode: 'new' | 'edit'; file?: FileMeta | null; onClose: () => void; onDone: (r: OfficeResult) => void }) {
  const [kind, setKind] = useState('xlsx')
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [pre, setPre] = useState<OfficePreview | null>(null)
  const save = async () => {
    if (!pre || busy) return
    setBusy(true); setErr('')
    try { onDone(await post('/api/ws/office/edit', { id: file!.id, ops: pre.ops })) } catch (e: any) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }
  const go = async () => {
    if (text.trim().length < 3 || busy) return
    setBusy(true); setErr('')
    try {
      const r = mode === 'new' ? await post('/api/ws/office/create', { kind, prompt: text, model: chatModel(), context: file && !file.error ? (file.pages_text || []).join('\n\n').slice(0, 20000) : '' })
        : await post('/api/ws/office/ai-edit', { id: file!.id, instruction: text, model: chatModel() })
      if (mode === 'new') onDone(r); else setPre(r)
    } catch (e: any) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }
  const hint = mode === 'edit' ? (file?.ext === '.pdf' ? 'For example: Rotate page 2 and delete page 5. (PDF: page changes only; the words cannot be edited.)'
    : file?.ext === '.xlsx' ? 'For example: Add a row for Transport, 2500, and make the total include it.'
      : file?.ext === '.pptx' ? 'For example: Change "Q3" to "Q4" everywhere and add a last slide with next steps.'
        : 'For example: Replace "draft" with "final" and add a closing paragraph thanking the team.')
    : kind === 'xlsx' ? 'For example: A monthly household budget with income, 8 expense rows and totals.'
      : kind === 'pptx' ? 'For example: A 6-slide presentation introducing our tuition centre to parents.'
        : 'For example: A one-page leave application letter to my office manager.'
  return (
    <div data-ws-modal className="fixed inset-0 z-[70] bg-black/60 grid place-items-center p-3" onClick={onClose} onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }}>
      <div className="w-full max-w-lg rounded-xl border border-white/10 bg-[#111722] p-4 space-y-3" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={mode === 'new' ? 'New file' : 'Edit file'}>
        <div className="flex items-center gap-2"><div className="font-medium text-white flex-1 truncate">{mode === 'new' ? 'Create a new file' : `Change ${file?.name}`}</div><button className="ws-icon" onClick={onClose} aria-label="Close"><X size={15} /></button></div>
        {mode === 'new' && <div className="flex gap-1.5 flex-wrap">{OFFICE_KINDS.map(([k, l]) => <button key={k} className={`ws-chip ${kind === k ? '!border-[#5b9dff]/70 text-white' : ''}`} onClick={() => setKind(k)}>{l}</button>)}</div>}
        <textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} rows={4} dir="auto" placeholder={hint}
          onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) go() }}
          className="bn w-full resize-none rounded-lg bg-black/30 border border-white/10 px-3 py-2 text-[14px] outline-none focus:border-[#2f8cff]/60" />
        {mode === 'new' && file && !file.error && <p className="text-[11.5px] text-slate-500">The open file ({file.name}) is given to the AI as material.</p>}
        {mode === 'edit' && <p className="text-[11.5px] text-slate-500">The changes are saved as a new file; the original stays as it is.</p>}
        {pre && (() => {
          const b = new Set(pre.before.split('\n')), a = new Set(pre.after.split('\n'))
          const gone = pre.before.split('\n').filter((l) => !a.has(l)), added = pre.after.split('\n').filter((l) => !b.has(l))
          return <div className="rounded-lg border border-white/10 bg-black/30 p-2.5 space-y-1.5 max-h-[40vh] overflow-y-auto text-[12.5px]">
            <div className="text-slate-300">Check the changes{pre.model ? <span className="text-slate-500"> · {pre.model.replace(/^api:[^/]+\//, '')}</span> : null}</div>
            {pre.applied.map((x, i) => <div key={i} className="text-slate-400">• {x}</div>)}
            {pre.skipped.map((x, i) => <div key={'s' + i} className="text-amber-300">Not possible: {x.reason}</div>)}
            <div className="bn font-mono text-[12px] whitespace-pre-wrap break-words pt-1 border-t border-white/[.06]">
              {gone.map((l, i) => <div key={'g' + i} className="text-rose-300/90 bg-rose-500/5">− {l}</div>)}
              {added.map((l, i) => <div key={'a' + i} className="text-emerald-300/90 bg-emerald-500/5">+ {l}</div>)}
              {!gone.length && !added.length && <div className="text-slate-500">No visible text change (for example a page rotation).</div>}
            </div>
          </div>
        })()}
        {err && <p className="text-[12.5px] text-rose-300">{err}</p>}
        <div className="flex justify-end gap-2"><button className="ws-btn" onClick={onClose}>Cancel</button>
          {pre && <button className="ws-btn" disabled={busy} onClick={() => setPre(null)}>Try again</button>}
          {pre && <button className="ws-btn ws-primary" disabled={busy} onClick={save}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}Save as new file</button>}
          {!pre && <button className="ws-btn ws-primary" disabled={busy || text.trim().length < 3} onClick={go}>{busy ? <Loader2 size={14} className="animate-spin" /> : mode === 'new' ? <FilePlus2 size={14} /> : <Wand2 size={14} />}{busy ? 'Working…' : mode === 'new' ? 'Create' : 'Show changes'}</button>}</div>
      </div>
    </div>
  )
}

type AskSource = { n: number; name: string; page: number; src: string; text: string }
/** Ask a question across every file and saved document of this account; the answer cites file and page. */
function AskAllDialog({ onClose, onOpen }: { onClose: () => void; onOpen: (fileId: string) => void }) {
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState<{ answer: string; sources: AskSource[]; model: string } | null>(null)
  const [err, setErr] = useState('')
  const [open, setOpen] = useState<number | null>(null)
  const go = async () => {
    if (q.trim().length < 3 || busy) return
    setBusy(true); setErr(''); setRes(null)
    try { setRes(await post('/api/ws/knowledge/ask', { question: q, model: chatModel() })) } catch (e: any) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }
  return (
    <div data-ws-modal className="fixed inset-0 z-[70] bg-black/60 grid place-items-center p-3" onClick={onClose} onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }}>
      <div className="w-full max-w-2xl max-h-[88vh] flex flex-col rounded-xl border border-white/10 bg-[#111722] p-4 gap-3" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Ask all my files">
        <div className="flex items-center gap-2"><div className="font-medium text-white flex-1">Ask all my files</div><button className="ws-icon" onClick={onClose} aria-label="Close"><X size={15} /></button></div>
        <div className="flex gap-2">
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go()} dir="auto"
            placeholder="For example: What is the total in my budget? When does the contract end?"
            className="bn flex-1 min-w-0 h-10 rounded-lg bg-black/30 border border-white/10 px-3 text-[14px] outline-none focus:border-[#2f8cff]/60" />
          <button className="ws-btn ws-primary !h-10" disabled={busy || q.trim().length < 3} onClick={go}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}Ask</button>
        </div>
        <p className="text-[11.5px] text-slate-500">Searches the files in Documents and your saved Writing and Research documents. Only your own files.</p>
        {err && <p className="text-[12.5px] text-rose-300">{err}</p>}
        {res && <div className="min-h-0 overflow-y-auto space-y-3">
          <div className="bn text-[14px] leading-relaxed text-slate-100 select-text" dir="auto"><Rich text={res.answer} /></div>
          {!!res.sources.length && <div className="space-y-1">
            <div className="text-[11px] uppercase tracking-wider text-slate-500">Sources{res.model ? <span className="normal-case tracking-normal"> · {res.model.replace(/^api:[^/]+\//, '')}</span> : null}</div>
            {res.sources.map((s) => <div key={s.n} className="rounded-md bg-black/30 px-2.5 py-1.5 text-[12.5px]">
              <div className="flex items-center gap-2"><button className="text-left text-slate-300 hover:text-white flex-1 min-w-0 truncate" onClick={() => setOpen(open === s.n ? null : s.n)}>[{s.n}] {s.name}{s.page ? `, p.${s.page}` : ''}</button>
                {s.src.startsWith('f:') && <button className="ws-chip" onClick={() => onOpen(s.src.slice(2))}>Open</button>}</div>
              {open === s.n && <div className="bn mt-1 text-slate-400 whitespace-pre-wrap break-words" dir="auto">{s.text}</div>}
            </div>)}
          </div>}
        </div>}
      </div>
    </div>
  )
}

function DocumentStudio({ setCtx, setApply, send }: EnvProps) {
  const { files, load } = useFiles('doc')
  const [cur, setCur] = useState<FileMeta | null>(null)
  const [busy, setBusy] = useState('')
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<{ page: number; text: string }[] | null>(null)
  const [view, setView] = useState<'preview' | 'text'>('preview')
  const [marked, setMarked] = useState<string[]>([])
  const [dialog, setDialog] = useState<'new' | 'edit' | 'ask' | null>(null)
  const done = async (r: OfficeResult) => {
    setDialog(null); await load(); open(r.file.id)
    const skipped = r.skipped?.length ? ` Not done: ${r.skipped.map((s) => s.reason).join('; ')}.` : ''
    toast(r.applied ? `Saved as ${r.file.name}: ${r.applied.join('; ')}.${skipped}` : `Created ${r.file.name}.`, !r.skipped?.length)
  }
  const root = useRef<HTMLDivElement>(null)
  const open = async (id: string) => { docSel = id; setHits(null); setQ(''); try { const m = await api(`/api/ws/files/${id}`); setCur(m); setView(m.ext === '.pdf' ? 'preview' : 'text') } catch (e: any) { toast(String(e.message || e), false) } }
  useEffect(() => { if (docSel) open(docSel) }, [])
  setCtx(() => (cur && !cur.error ? { file_id: cur.id } : {}))
  useEffect(() => { setApply([]) }, [])
  const add = async (fs: File[]) => {
    for (const f of fs) {
      setBusy(`Uploading ${f.name}…`)
      try { const m = await upload(f); if (m.error) toast(m.error, false); await load(); if (m.kind === 'doc') open(m.id) } catch (e: any) { toast(`${f.name}: ${e.message || e}`, false) }
    }
    setBusy('')
  }
  const search = async () => { if (!cur || !q.trim()) return; const r = await api(`/api/ws/files/${cur.id}/search?q=${encodeURIComponent(q)}`); setHits(r.hits); setView('text') }
  const pdfs = (files || []).filter((f) => f.ext === '.pdf')
  const merge = async () => {
    if (marked.length < 2) return toast('Tick two or more PDFs in the list to merge', false)
    setBusy('Merging…')
    try { const m = await post('/api/ws/pdf/merge', { ids: marked, name: 'Merged' }); await load(); setMarked([]); open(m.id); toast(`Created ${m.name} (${m.pages} pages). The originals are unchanged.`) } catch (e: any) { toast(String(e.message || e), false) }
    setBusy('')
  }
  const split = async () => {
    if (!cur || cur.ext !== '.pdf') return
    const r = prompt(`Pages to copy into a new PDF (1-${cur.pages}), e.g. 2-5`)
    const m = r?.match(/^\s*(\d+)\s*(?:-\s*(\d+))?\s*$/)
    if (!m) return
    setBusy('Splitting…')
    try { const n = await post('/api/ws/pdf/split', { id: cur.id, first: +m[1], last: +(m[2] || m[1]) }); await load(); open(n.id); toast(`Created ${n.name}. The original is unchanged.`) } catch (e: any) { toast(String(e.message || e), false) }
    setBusy('')
  }
  const del = async (f: FileMeta) => { if (!confirm(`Remove "${f.name}" from the workspace? It moves to the workspace trash.`)) return; await api(`/api/ws/files/${f.id}`, { method: 'DELETE' }); if (cur?.id === f.id) { setCur(null); docSel = null } load() }
  return (
    <Dropper accept=".pdf,.docx,.pptx,.xlsx,.txt,.md,.csv,.json,.html" onFiles={add}>
      <div ref={root} className="flex-1 min-h-0 flex">
        <Side title="Files" action={<button className="ws-icon" title="Upload" onClick={() => pick(root.current)}><Upload size={15} /></button>}>
          {files === null && <Loader2 size={15} className="animate-spin m-3 text-slate-500" />}
          {files?.length === 0 && <p className="text-[12px] text-slate-500 px-2 py-2">Upload or drop a file to start.</p>}
          {(files || []).map((f) => (
            <div key={f.id} className="flex items-center">
              {f.ext === '.pdf' && <input type="checkbox" className="w-3.5 h-3.5 ml-1 shrink-0" title="Select for merging" checked={marked.includes(f.id)} onChange={(e) => setMarked(e.target.checked ? [...marked, f.id] : marked.filter((x) => x !== f.id))} />}
              <div className="flex-1 min-w-0"><Row active={cur?.id === f.id} icon={FileText} title={f.name} sub={`${f.ext.slice(1).toUpperCase()} · ${bytes(f.size)}${f.pages ? ` · ${f.pages} ${f.ext === '.pptx' ? 'slides' : f.ext === '.xlsx' ? 'sheets' : 'pages'}` : ''}`} onClick={() => open(f.id)} onDelete={() => del(f)} /></div>
            </div>
          ))}
        </Side>
        <div className="flex-1 min-w-0 flex flex-col">
          <MobileList>
            <button className="ws-chip" onClick={() => pick(root.current)}><Upload size={12} />Upload</button>
            {(files || []).map((f) => <button key={f.id} className={`ws-chip ${cur?.id === f.id ? '!border-[#5b9dff]/60' : ''}`} onClick={() => open(f.id)}>{f.name}</button>)}
          </MobileList>
          <Bar>
            <button className="ws-btn" onClick={() => pick(root.current)}><Upload size={14} />Upload</button>
            <button className="ws-btn" onClick={() => setDialog('new')} title="Create an Excel, PowerPoint, Word or PDF file with the AI"><FilePlus2 size={14} />New file</button>
            <button className="ws-btn" onClick={() => setDialog('ask')} title="Ask a question across all your files"><Search size={14} />Ask all files</button>
            {cur && !cur.error && EDITABLE.includes(cur.ext) && <button className="ws-btn" onClick={() => setDialog('edit')} title="Change this file with the AI (saved as a new file)"><Wand2 size={14} />Edit with AI</button>}
            {cur && !cur.error && <>
              <div className="flex items-center h-8 rounded-md bg-[#0e131b] border border-white/[.08] px-2 gap-1.5 min-w-0">
                <Search size={13} className="text-slate-500" />
                <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && search()} placeholder="Search in file" className="bg-transparent outline-none text-[13px] w-28 sm:w-40" />
              </div>
              <button className="ws-btn" onClick={() => send('Summarize this document: purpose, main points and conclusions.')}><Sparkles size={14} />Summarize</button>
              <button className="ws-btn" onClick={() => send('Extract the key information from this document as a list: names, dates, amounts, decisions and action items.')}>Extract key info</button>
              {cur.ext === '.pdf' && <button className="ws-btn" onClick={split} title="Copy a page range into a new PDF"><Scissors size={14} />Split</button>}
            </>}
            {pdfs.length > 1 && <button className="ws-btn" onClick={merge} title="Tick PDFs in the list, then merge them into a new file"><Combine size={14} />Merge{marked.length ? ` (${marked.length})` : ''}</button>}
            {busy && <span className="text-[12px] text-slate-400 flex items-center gap-1.5"><Loader2 size={13} className="animate-spin" />{busy}</span>}
          </Bar>
          {!cur ? (
            <Empty icon={FileText} title="Open a document" text="Upload or drop a PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx) or text file. FULATO reads it, searches it and answers questions about it. Your original file is never changed.">
              <div className="flex gap-2 flex-wrap justify-center"><button className="ws-btn ws-primary" onClick={() => pick(root.current)}><Upload size={14} />Upload a file</button><button className="ws-btn" onClick={() => setDialog('new')}><FilePlus2 size={14} />Create a new file</button></div>
              <div className="w-full mt-2 grid gap-1 text-left text-[12px]">
                {[['docs.pdf_read', 'Read, search and ask about PDFs'], ['docs.pdf_merge', 'Merge and split PDFs (new files)'], ['docs.docx_read', 'Read Word, PowerPoint and Excel files'],
                  ['docs.xlsx_create', 'Create and edit Excel workbooks'], ['docs.pptx_create', 'Create and edit PowerPoint presentations'], ['docs.docx_edit', 'Create and edit Word documents'], ['docs.pdf_create', 'Create PDFs; rotate, delete or reorder PDF pages']].map(([k, l]) => (
                  <div key={k} className="flex justify-between gap-2 px-2 py-1 rounded bg-white/[.02]"><span className="text-slate-300">{l}</span><span className={(STATUS[cap(k)] || STATUS.available)[1]}>{(STATUS[cap(k)] || STATUS.available)[0]}</span></div>))}
              </div>
            </Empty>
          ) : cur.error ? <Empty icon={AlertTriangle} title="This file could not be read" text={cur.error} /> : (
            <div className="flex-1 min-h-0 flex flex-col">
              <div className="shrink-0 flex items-center gap-2 px-3 h-9 text-[12px] text-slate-400 border-b border-white/[.05]">
                <span className="truncate text-slate-200">{cur.name}</span><span>· {bytes(cur.size)}</span>{cur.pages ? <span>· {cur.pages} {cur.ext === '.pptx' ? 'slides' : cur.ext === '.xlsx' ? 'sheets' : 'pages'}</span> : null}<span>· {cur.words} words</span>
                {!cur.has_text && <span className="text-amber-300">· no text layer (scanned?)</span>}
                <span className="ml-auto flex gap-1">
                  {cur.ext === '.pdf' && <button className={`ws-chip ${view === 'preview' ? '!border-[#5b9dff]/60' : ''}`} onClick={() => setView('preview')}>Preview</button>}
                  <button className={`ws-chip ${view === 'text' ? '!border-[#5b9dff]/60' : ''}`} onClick={() => setView('text')}>Text</button>
                  <a className="ws-chip" href={mediaUrl(`/api/ws/files/${cur.id}/raw`)} target="_blank" rel="noreferrer"><ExternalLink size={12} />Open</a>
                </span>
              </div>
              {view === 'preview' && cur.ext === '.pdf' ? <iframe title={cur.name} src={mediaUrl(`/api/ws/files/${cur.id}/raw`)} className="flex-1 w-full bg-white" /> : (
                <div className="flex-1 min-h-0 overflow-y-auto p-3 sm:p-6 bg-[#0e1219]">
                  {hits && <div className="mb-4 rounded-md border border-white/[.08] bg-[#121a26] p-3">
                    <div className="text-[12px] text-slate-400 mb-1.5">{hits.length} match{hits.length === 1 ? '' : 'es'} for “{q}” <button className="ml-2 underline" onClick={() => setHits(null)}>clear</button></div>
                    {hits.slice(0, 50).map((h, i) => <div key={i} className="bn text-[13px] text-slate-300 py-0.5"><span className="text-slate-500 mr-2">p.{h.page}</span>…{h.text}…</div>)}
                  </div>}
                  {(cur.pages_text || []).map((t, i) => (
                    <section key={i} className="max-w-[820px] mx-auto mb-4 rounded-md bg-[#121722] border border-white/[.06] p-5">
                      {(cur.pages_text!.length > 1) && <div className="text-[11px] text-slate-500 mb-2">{cur.ext === '.pptx' ? 'Slide' : cur.ext === '.xlsx' ? 'Sheet' : 'Page'} {i + 1}</div>}
                      <pre className="bn whitespace-pre-wrap break-words font-sans text-[14px] leading-relaxed text-slate-200">{t || '(no text on this page)'}</pre>
                    </section>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
      {(dialog === 'new' || dialog === 'edit') && <OfficeDialog mode={dialog} file={cur} onClose={() => setDialog(null)} onDone={done} />}
      {dialog === 'ask' && <AskAllDialog onClose={() => setDialog(null)} onOpen={(id) => { setDialog(null); open(id) }} />}
    </Dropper>
  )
}

// ── 3. Development Studio (admin, this PC) ──────────────────────────────────────────────────
type Node = { name: string; path: string; dir?: boolean; children?: Node[] | null; size?: number }
type Tab = { path: string; text: string; saved: string; mtime: number }
const dev: { root: string; tree: Node | null; tabs: Tab[]; cur: string } = { root: localStorage.getItem('ws.code.root') || '', tree: null, tabs: [], cur: '' }

function DevStudio({ setCtx, setApply, send }: EnvProps) {
  const standalone = useStore((s) => isStandaloneConn(s.conn))
  const [root, setRoot] = useState(dev.root)
  const [tree, setTree] = useState<Node | null>(dev.tree)
  const [tabs, setTabs] = useState<Tab[]>(() => {
    if (dev.tabs.length) return dev.tabs
    if (standalone) return [{ path: 'scratch.js', text: '// Paste or write code here, then tap Assistant to explain, fix, or generate code.\n', saved: '', mtime: 0 }]
    return []
  })
  const [cur, setCur] = useState(() => dev.cur || (standalone ? 'scratch.js' : ''))
  const [err, setErr] = useState('')
  const [cks, setCks] = useState<{ id: string; when: string; path: string }[] | null>(null)
  useEffect(() => { Object.assign(dev, { tree, tabs, cur }) }, [tree, tabs, cur])
  const tab = tabs.find((t) => t.path === cur)
  const openFolder = async (p = root) => {
    if (standalone) return toast('PC folder browsing requires a paired PC. Use the code scratchpad here!', false)
    setErr('')
    try { const t = await api(`/api/ws/code/tree?path=${encodeURIComponent(p.trim())}`); setTree(t); setRoot(t.root); dev.root = t.root; localStorage.setItem('ws.code.root', t.root) }
    catch (e: any) { setErr(String(e.message || e)) }
  }
  useEffect(() => { if (!standalone && dev.root && !dev.tree) openFolder(dev.root) }, [standalone])
  const openFile = async (p: string) => {
    if (tabs.some((t) => t.path === p)) return setCur(p)
    try { const f = await api(`/api/ws/code/file?path=${encodeURIComponent(p)}`); setTabs([...tabs, { path: f.path, text: f.text, saved: f.text, mtime: f.mtime }]); setCur(f.path) }
    catch (e: any) { toast(String(e.message || e), false) }
  }
  const close = (p: string) => { const t = tabs.find((x) => x.path === p); if (t && t.text !== t.saved && !confirm('Close without saving your changes?')) return
    const rest = tabs.filter((x) => x.path !== p); setTabs(rest); if (cur === p) setCur(rest[rest.length - 1]?.path || '') }
  const edit = (text: string) => setTabs(tabs.map((t) => (t.path === cur ? { ...t, text } : t)))
  const save = async () => {
    if (!tab) return
    if (!confirm(`Save changes to ${tab.path}? A checkpoint of the old version is kept so you can restore it.`)) return
    try { const r = await post('/api/ws/code/file', { path: tab.path, text: tab.text, mtime: tab.mtime }); setTabs(tabs.map((t) => (t.path === cur ? { ...t, saved: t.text, mtime: r.mtime } : t))); toast('Saved. A checkpoint of the old version was kept.') }
    catch (e: any) { toast(String(e.message || e), false) }
  }
  setCtx(() => (tab ? { context: `Project: ${root}\nFile: ${tab.path}\n\n${tab.text.slice(0, 22000)}` } : { context: tree ? `Project: ${root}\nTop-level: ${(tree.children || []).map((c) => c.name).join(', ')}` : '' }))
  useEffect(() => {
    setApply([{ label: 'Put code in editor', run: (t) => {
      const m = t.match(/```[\w+-]*\n([\s\S]*?)```/)
      if (!m) return toast('No code block in this answer', false)
      if (!dev.cur) return toast('Open a file first', false)
      if (!confirm('Replace the editor text with this code? Nothing is saved to disk until you press Save.')) return
      setTabs((ts) => ts.map((x) => (x.path === dev.cur ? { ...x, text: m[1] } : x)))
    } }])
  }, [])
  const lines = (tab?.text.match(/\n/g) || []).length + 1
  const codeLang = tab ? langOf(tab.path) : ''
  const plainCode = !tab || !codeLang || tab.text.length > MAX_HIGHLIGHT
  const codeHtml = useMemo(() => (plainCode ? '' : highlight(tab!.text, codeLang)), [tab?.text, codeLang, plainCode])
  const actions: [string, string][] = [['Explain', 'Explain what this file does, how it works and anything risky.'], ['Review', 'Review this code: bugs, security issues, edge cases and clear fixes.'],
    ['Find bugs', 'Find real bugs in this file. For each, the line, why it is wrong and the fix.'], ['Refactor', 'Refactor this file for clarity without changing behaviour. Return the full new file.'],
    ['Write tests', 'Write unit tests for this file using the project\'s test style.'], ['Document', 'Add clear doc comments to this file. Return the full new file.']]
  return (
    <div className="flex-1 min-h-0 flex">
      <aside className="hidden md:flex w-[260px] shrink-0 border-r border-white/[.07] bg-[#0b0f15] flex-col min-h-0">
        <div className="p-2 border-b border-white/[.06] space-y-1.5">
          <div className="flex gap-1"><input value={root} onChange={(e) => setRoot(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && openFolder()} placeholder="C:\path\to\project" className="ws-field flex-1 min-w-0" aria-label="Project folder" />
            <button className="ws-icon" title="Open folder" onClick={() => openFolder()}><FolderOpen size={15} /></button></div>
          {err && <p className="text-[11.5px] text-rose-300">{err}</p>}
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto p-1 text-[12.5px]">
          {tree ? <TreeView nodes={tree.children || []} open={openFile} cur={cur} /> : <p className="text-slate-500 p-2 text-[12px]">Type a project folder path and press Enter.</p>}
        </div>
        <div className="border-t border-white/[.06] p-2">
          <button className="ws-chip w-full justify-center" onClick={async () => setCks(cks ? null : (await api('/api/ws/code/checkpoints')).checkpoints)}><RotateCcw size={12} />Checkpoints</button>
          {cks && <div className="mt-1.5 max-h-40 overflow-y-auto">{!cks.length && <p className="text-[11px] text-slate-500">No checkpoints yet.</p>}
            {cks.map((c) => <button key={c.id} className="w-full text-left text-[11px] text-slate-400 hover:text-white py-0.5 truncate" title={`Restore ${c.path} as saved before ${c.when}`}
              onClick={async () => { if (confirm(`Restore ${c.path} to the version from ${c.when}? The current version gets its own checkpoint first.`)) { await post('/api/ws/code/restore', { id: c.id }); toast('Restored'); close(c.path); openFile(c.path) } }}>{c.when.slice(9, 15).replace(/(\d\d)(\d\d)(\d\d)/, '$1:$2')} · {c.path.split(/[\\/]/).pop()}</button>)}</div>}
        </div>
      </aside>
      <div className="flex-1 min-w-0 flex flex-col">
        {!standalone && <div className="md:hidden p-2 border-b border-white/[.07] flex gap-1"><input value={root} onChange={(e) => setRoot(e.target.value)} placeholder="Project folder" className="ws-field flex-1" /><button className="ws-btn" onClick={() => openFolder()}>Open</button></div>}
        {tabs.length > 0 && <div className="shrink-0 flex overflow-x-auto no-scrollbar border-b border-white/[.07] bg-[#0b0f15]">
          {tabs.map((t) => <div key={t.path} className={`flex items-center gap-1.5 h-9 pl-3 pr-1 text-[12.5px] border-r border-white/[.06] cursor-pointer whitespace-nowrap ${t.path === cur ? 'bg-[#0e1219] text-white' : 'text-slate-400'}`} onClick={() => setCur(t.path)} title={t.path}>
            {t.path.split(/[\\/]/).pop()}{!standalone && t.text !== t.saved && <span className="w-1.5 h-1.5 rounded-full bg-amber-300" title="Unsaved" />}
            {!standalone && <button className="ws-icon !w-6 !h-6" onClick={(e) => { e.stopPropagation(); close(t.path) }} aria-label="Close tab"><X size={12} /></button>}</div>)}
        </div>}
        {tab && <Bar>
          {!standalone && <><button className="ws-btn" onClick={save} disabled={tab.text === tab.saved}><Save size={14} />Save</button><span className="ws-sep" /></>}
          {actions.map(([l, p]) => <button key={l} className="ws-chip" onClick={() => send(p)}>{l}</button>)}
          <span className="ml-auto text-[11px] text-slate-500">{lines} lines</span>
        </Bar>}
        {!tab ? <Empty icon={Code2} title={tree ? 'Open a file' : 'Open a project'} text={tree ? 'Pick a file in the explorer. The assistant reads the open file before it suggests changes; nothing is written to disk until you press Save, and every save keeps a checkpoint.' : 'Enter the folder of a project on this PC. FULATO shows its structure, opens files in tabs and helps you explain, review, refactor and test code.'} /> : (
          <div className="flex-1 min-h-0 flex overflow-auto bg-[#0b0e13] font-mono text-[13px] leading-[1.55]">
            <pre aria-hidden className="select-none text-right text-slate-600 py-3 pl-3 pr-2 shrink-0">{Array.from({ length: lines }, (_, i) => i + 1).join('\n')}</pre>
            <div className="relative flex-1 min-w-fit" style={{ height: `${lines * 1.55 + 2}em` }}>
            <pre aria-hidden className="hl m-0 py-3 pr-4 whitespace-pre text-slate-200 pointer-events-none" dangerouslySetInnerHTML={{ __html: codeHtml + '\n' }} />
            <textarea value={tab.text} onChange={(e) => edit(e.target.value)} spellCheck={false} wrap="off"
              onKeyDown={(e) => { if (e.key === 'Tab') { e.preventDefault(); const el = e.currentTarget, s = el.selectionStart; edit(tab.text.slice(0, s) + '  ' + tab.text.slice(el.selectionEnd)); requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = s + 2 }) }
                if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save() } }}
              className={`absolute inset-0 w-full h-full overflow-hidden resize-none bg-transparent outline-none py-3 pr-4 whitespace-pre ${plainCode ? 'text-slate-200' : 'text-transparent caret-slate-100'} selection:bg-[#2f8cff]/35`} aria-label="Code editor" />
            </div>
          </div>
        )}
        <div className="shrink-0 border-t border-white/[.07] bg-[#0b0f15] px-3 py-1.5 text-[11.5px] text-slate-500 flex items-center gap-2">
          <Lock size={12} />Running code and terminal commands: <CapTag k="code.run" /><span className="hidden sm:inline">— turned off until an isolated sandbox exists, so nothing runs with full access to this PC.</span>
        </div>
      </div>
    </div>
  )
}
function TreeView({ nodes, open, cur, depth = 0 }: { nodes: Node[]; open: (p: string) => void; cur: string; depth?: number }) {
  const [exp, setExp] = useState<Record<string, boolean>>({})
  return <>{nodes.map((n) => (
    <div key={n.path}>
      <button className={`w-full flex items-center gap-1.5 py-[3px] pr-2 rounded text-left truncate ${n.path === cur ? 'bg-[#1a2333] text-white' : 'text-slate-300 hover:bg-white/[.04]'}`} style={{ paddingLeft: 6 + depth * 12 }}
        onClick={() => (n.dir ? setExp({ ...exp, [n.path]: !exp[n.path] }) : open(n.path))} title={n.path}>
        {n.dir ? <Folder size={13} className="text-[#8ab8ff] shrink-0" /> : <FileText size={13} className="text-slate-500 shrink-0" />}<span className="truncate">{n.name}</span>
      </button>
      {n.dir && exp[n.path] && (n.children ? <TreeView nodes={n.children} open={open} cur={cur} depth={depth + 1} /> : <div className="text-[11px] text-slate-600" style={{ paddingLeft: 18 + depth * 12 }}>Open this folder as the project to see deeper files</div>)}
    </div>
  ))}</>
}

// ── 4. Research Studio ──────────────────────────────────────────────────────────────────────
type Src = { n: number; title: string; url: string; source: string; date: string; snippet: string; type: string; cited?: boolean }
const rs: { id: string | null; question: string; html: string; sources: Src[] } = { id: null, question: '', html: '', sources: [] }

function ResearchStudio({ setCtx, setApply }: EnvProps) {
  const [docs, setDocs] = useState<Doc[]>([])
  const [question, setQuestion] = useState(rs.question)
  const [depth, setDepth] = useState('standard')
  const [busy, setBusy] = useState(false)
  const [t0, setT0] = useState(0)
  const [, tick] = useState(0)
  const [sources, setSources] = useState<Src[]>(rs.sources)
  const [hasReport, setHasReport] = useState(!!rs.html)
  const [err, setErr] = useState('')
  const rep = useRef<HTMLDivElement>(null)
  const model = useWs((s) => s.model)
  const list = () => api('/api/ws/docs?kind=research').then((r) => setDocs(r.docs)).catch(() => {})
  useEffect(() => { list(); if (rep.current) rep.current.innerHTML = rs.html }, [])
  useEffect(() => { if (!busy) return; const i = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(i) }, [busy])
  setCtx(() => ({ context: `Research question: ${rs.question}\n\nReport:\n${rs.html}\n\nSources:\n${rs.sources.map((s) => `[${s.n}] ${s.title} ${s.url} ${s.date}`).join('\n')}` }))
  useEffect(() => { setApply([{ label: 'Add to report', run: (t) => { if (rep.current) { rep.current.insertAdjacentHTML('beforeend', cleanHtml(t)); rs.html = rep.current.innerHTML } } }]) }, [])
  const run = async () => {
    if (!question.trim() || busy) return
    setBusy(true); setErr(''); setT0(Date.now())
    try {
      const r = await post('/api/ws/research', { question, depth, model })
      Object.assign(rs, { id: null, question, html: r.html, sources: r.sources })
      if (rep.current) rep.current.innerHTML = r.html
      setSources(r.sources); setHasReport(true)
    } catch (e: any) { setErr(String(e.message || e)) }
    setBusy(false)
  }
  const save = async () => {
    const d = await post('/api/ws/docs', { id: rs.id, kind: 'research', title: rs.question || 'Research', html: rep.current?.innerHTML || '', extra: { sources: rs.sources } })
    rs.id = d.id; list(); toast('Report saved')
  }
  const openDoc = async (d: Doc) => {
    const f = await api(`/api/ws/docs/${d.id}`)
    Object.assign(rs, { id: f.id, question: f.title, html: f.html, sources: f.extra?.sources || [] })
    setQuestion(f.title); setSources(rs.sources); setHasReport(true); if (rep.current) rep.current.innerHTML = f.html
  }
  const fullHtml = () => (rep.current?.innerHTML || '') + (sources.length ? '<h2>Sources</h2><ol>' + sources.map((s) => `<li id="src-${s.n}">${s.title} — ${s.source}${s.date ? ', ' + s.date : ''}. <a href="${s.url}">${s.url}</a></li>`).join('') + '</ol>' : '')
  return (
    <div className="flex-1 min-h-0 flex">
      <Side title="Research" action={<button className="ws-icon" title="New research" onClick={() => { Object.assign(rs, { id: null, question: '', html: '', sources: [] }); setQuestion(''); setSources([]); setHasReport(false); if (rep.current) rep.current.innerHTML = '' }}><Plus size={15} /></button>}>
        {!docs.length && <p className="text-[12px] text-slate-500 px-2 py-2">Saved reports appear here.</p>}
        {docs.map((d) => <Row key={d.id} icon={Globe} title={d.title} sub={ago(d.updated)} onClick={() => openDoc(d)} onDelete={async () => { if (confirm('Delete this report?')) { await api(`/api/ws/docs/${d.id}`, { method: 'DELETE' }); list() } }} />)}
      </Side>
      <div className="flex-1 min-w-0 flex flex-col">
        <div className="shrink-0 p-3 border-b border-white/[.07] bg-[#0c1017]">
          <div className="flex gap-2 max-w-[900px] mx-auto">
            <input dir="auto" value={question} onChange={(e) => setQuestion(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && run()} placeholder="What do you want to research?" className="bn ws-field flex-1 !h-10 !text-[14px]" />
            <select value={depth} onChange={(e) => setDepth(e.target.value)} className="ws-field !h-10 w-28" aria-label="Depth"><option value="standard">Standard</option><option value="deep">Deep</option></select>
            <button className="ws-btn ws-primary !h-10" onClick={run} disabled={busy || !question.trim()}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}Research</button>
          </div>
          <div className="max-w-[900px] mx-auto mt-1.5 flex items-center gap-2 text-[11.5px] text-slate-500">
            <span>Searches the web, reads the pages and writes a report that cites only real sources.</span><CapTag k="research.search" />
            {hasReport && <span className="ml-auto flex gap-1"><button className="ws-chip" onClick={save}><Save size={12} />Save</button><ExportMenu title={rs.question || 'Research'} html={fullHtml} /></span>}
          </div>
        </div>
        <div className="flex-1 min-h-0 flex flex-col xl:flex-row">
          <div className="flex-1 min-h-0 overflow-y-auto bg-[#0e1219] p-3 sm:p-6">
            {busy && <div className="max-w-[820px] mx-auto text-[13px] text-slate-400 flex items-center gap-2 mb-3"><Loader2 size={14} className="animate-spin text-[#8ab8ff]" />Searching, reading sources and writing · {Math.round((Date.now() - t0) / 1000)}s</div>}
            {err && <div className="max-w-[820px] mx-auto mb-3 rounded-md border border-rose-400/25 bg-rose-500/10 text-rose-200 text-[13px] p-3">{err}</div>}
            {!hasReport && !busy && <Empty icon={Globe} title="Start a research question" text="Examples: “Compare the top 3 budget laptops for students in 2026”, “Latest news on Bangladesh cricket”, “How does solar net metering work?”" />}
            <div ref={rep} contentEditable={hasReport} suppressContentEditableWarning onInput={() => { rs.html = rep.current?.innerHTML || '' }}
              onClick={(e) => { const a = (e.target as HTMLElement).closest('a.cite'); if (a) { e.preventDefault(); document.getElementById(a.getAttribute('href')!.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'center' }) } }}
              className={`ws-doc bn max-w-[820px] mx-auto outline-none text-[15px] leading-[1.75] text-slate-100 ${hasReport ? 'bg-[#121722] border border-white/[.06] rounded-md p-5 sm:p-8' : ''}`} />
          </div>
          {sources.length > 0 && (
            <div className="xl:w-[320px] shrink-0 max-h-[40%] xl:max-h-none overflow-y-auto border-t xl:border-t-0 xl:border-l border-white/[.07] bg-[#0b0f15] p-2">
              <div className="text-[12px] uppercase tracking-wider text-slate-500 px-1.5 py-1">Sources ({sources.length})</div>
              {sources.map((s) => (
                <a key={s.n} id={`src-${s.n}`} href={s.url} target="_blank" rel="noopener noreferrer" className="block rounded-md px-2 py-2 hover:bg-white/[.04] scroll-mt-4">
                  <div className="flex items-start gap-2"><span className={`text-[11px] mt-0.5 font-mono ${s.cited ? 'text-[#8ab8ff]' : 'text-slate-600'}`}>[{s.n}]</span>
                    <div className="min-w-0"><div className="bn text-[13px] text-slate-200 line-clamp-2">{s.title}</div>
                      <div className="text-[11px] text-slate-500 truncate">{s.source}{s.date ? ` · ${s.date}` : ''}{s.cited ? '' : ' · not cited'}</div></div>
                    <ExternalLink size={12} className="text-slate-600 shrink-0 mt-1" /></div>
                </a>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// ── 5. App Launcher (admin, this PC) ────────────────────────────────────────────────────────
type App = { name: string; category: string; icon: string; path: string }
function AppLauncher({ setCtx, setApply }: EnvProps) {
  const [apps, setApps] = useState<App[] | null>(null)
  const [q, setQ] = useState('')
  const [catF, setCatF] = useState('')
  const [fav, setFav] = useState<string[]>(() => JSON.parse(localStorage.getItem('apps.fav') || '[]'))
  const [recent, setRecent] = useState<string[]>(() => JSON.parse(localStorage.getItem('apps.recent') || '[]'))
  const [status, setStatus] = useState<Record<string, string>>({})
  const [info, setInfo] = useState<App | null>(null)
  const load = () => api('/api/ws/apps').then((r) => setApps(r.apps)).catch((e) => { setApps([]); toast(String(e.message || e), false) })
  useEffect(() => { load(); const t = setTimeout(load, 8000); return () => clearTimeout(t) }, [])  // icons arrive after the first look
  setCtx(() => ({ context: `Apps on this PC: ${(apps || []).map((a) => a.name).join(', ').slice(0, 6000)}` }))
  useEffect(() => { setApply([]) }, [])
  const launch = async (a: App) => {
    setStatus({ ...status, [a.name]: 'Opening…' })
    try {
      const r = await post('/api/action', { name: 'open_app', args: { name: a.name } })
      setStatus((s) => ({ ...s, [a.name]: r.error ? `Failed: ${r.error}` : r.result || 'Opened' }))
      const nr = [a.name, ...recent.filter((x) => x !== a.name)].slice(0, 12); setRecent(nr); localStorage.setItem('apps.recent', JSON.stringify(nr))
    } catch (e: any) { setStatus((s) => ({ ...s, [a.name]: `Failed: ${e.message || e}` })) }
  }
  const toggleFav = (n: string) => { const f = fav.includes(n) ? fav.filter((x) => x !== n) : [...fav, n]; setFav(f); localStorage.setItem('apps.fav', JSON.stringify(f)) }
  const cats = useMemo(() => [...new Set((apps || []).map((a) => a.category))].sort(), [apps])
  const shown = (apps || []).filter((a) => a.name.toLowerCase().includes(q.trim().toLowerCase()) && (!catF || a.category === catF))
  const byName = (n: string) => (apps || []).find((a) => a.name === n)
  const groups = useMemo(() => { const g: Record<string, App[]> = {}; shown.forEach((a) => { const k = /[a-z]/i.test(a.name[0]) ? a.name[0].toUpperCase() : '#'; (g[k] ||= []).push(a) }); return g }, [shown])
  const tile = (a: App) => (
    <div key={a.name} className="group relative flex flex-col items-center gap-1.5 rounded-lg p-2.5 hover:bg-white/[.04] cursor-pointer" onClick={() => launch(a)} onContextMenu={(e) => { e.preventDefault(); setInfo(a) }} title={`${a.name} — click to open, right-click for details`}>
      {a.icon ? <img src={mediaUrl(`/api/ws/apps/icon/${a.icon}`)} alt="" className="w-9 h-9 object-contain" draggable={false} />
        : <span className="w-9 h-9 grid place-items-center rounded-lg bg-[#162030] border border-white/[.06] text-slate-400"><AppWindow size={18} /></span>}
      <span className="text-[11.5px] text-slate-300 text-center leading-tight line-clamp-2 w-full">{a.name}</span>
      {status[a.name] && <span className={`text-[10px] truncate max-w-full ${status[a.name].startsWith('Failed') ? 'text-rose-300' : 'text-emerald-300'}`}>{status[a.name]}</span>}
      <button className={`absolute top-1 right-1 ${fav.includes(a.name) ? 'text-amber-300' : 'opacity-0 group-hover:opacity-100 text-slate-500'}`} onClick={(e) => { e.stopPropagation(); toggleFav(a.name) }} aria-label="Favorite"><Star size={12} fill={fav.includes(a.name) ? 'currentColor' : 'none'} /></button>
    </div>
  )
  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <Bar>
        <div className="flex items-center h-8 rounded-md bg-[#0e131b] border border-white/[.08] px-2 gap-1.5 flex-1 min-w-[160px] max-w-md">
          <Search size={13} className="text-slate-500" /><input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={`Search ${apps?.length || ''} apps`} className="bg-transparent outline-none text-[13px] flex-1 min-w-0" />
        </div>
        <select value={catF} onChange={(e) => setCatF(e.target.value)} className="ws-field !h-8 w-40" aria-label="Category"><option value="">All categories</option>{cats.map((c) => <option key={c}>{c}</option>)}</select>
        <span className="text-[11.5px] text-slate-500 ml-auto hidden sm:inline">Opens on this PC · right-click an app for details</span>
      </Bar>
      <div className="flex-1 min-h-0 overflow-y-auto p-3 sm:p-5">
        {apps === null && <div className="text-slate-400 text-[13px] flex items-center gap-2"><Loader2 size={14} className="animate-spin" />Reading the Start menu…</div>}
        {!q && !catF && fav.length > 0 && <><h3 className="ws-h">Favorites</h3><div className="ws-grid">{fav.map(byName).filter(Boolean).map((a) => tile(a!))}</div></>}
        {!q && !catF && recent.length > 0 && <><h3 className="ws-h">Recently used</h3><div className="ws-grid">{recent.map(byName).filter(Boolean).slice(0, 8).map((a) => tile(a!))}</div></>}
        {apps && !shown.length && <p className="text-[13px] text-slate-500">No app matches “{q}”.</p>}
        {Object.keys(groups).sort().map((k) => <div key={k}><h3 className="ws-h">{k}</h3><div className="ws-grid">{groups[k].map(tile)}</div></div>)}
      </div>
      {info && <div data-ws-modal className="fixed inset-0 z-[70] bg-black/60 grid place-items-center p-4" onClick={() => setInfo(null)}>
        <div className="w-full max-w-sm rounded-lg border border-white/10 bg-[#121823] p-4" onClick={(e) => e.stopPropagation()}>
          <div className="flex items-center gap-3">{info.icon ? <img src={mediaUrl(`/api/ws/apps/icon/${info.icon}`)} className="w-10 h-10" alt="" /> : <AppWindow size={26} className="text-slate-400" />}
            <div className="min-w-0"><div className="text-white font-medium truncate">{info.name}</div><div className="text-[12px] text-slate-400">{info.category}</div></div></div>
          <div className="mt-3 text-[12px] text-slate-400 break-all">{info.path || 'Microsoft Store app'}</div>
          <div className="mt-4 flex justify-end gap-2"><button className="ws-btn" onClick={() => toggleFav(info.name)}><Star size={13} />{fav.includes(info.name) ? 'Unfavorite' : 'Favorite'}</button><button className="ws-btn ws-primary" onClick={() => { launch(info); setInfo(null) }}>Open</button></div>
        </div>
      </div>}
    </div>
  )
}

// ── 6. Visual Intelligence ──────────────────────────────────────────────────────────────────
let visSel: string[] = []
function VisualStudio({ setCtx, setApply, send }: EnvProps) {
  const { files, load } = useFiles('image')
  const [sel, setSel] = useState<string[]>(visSel)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [busy, setBusy] = useState(false)
  const drag = useRef<{ x: number; y: number } | null>(null)
  const root = useRef<HTMLDivElement>(null)
  const model = useWs((s) => s.model)
  const info = useWs((s) => s.info)
  const m = info?.models.find((x) => x.value === model)
  const noVision = m && !m.vision
  useEffect(() => { visSel = sel; setZoom(1); setPan({ x: 0, y: 0 }) }, [sel.join()])
  const cur = (files || []).find((f) => f.id === sel[0])
  setCtx(() => ({ image_ids: sel.slice(0, 2) }))
  useEffect(() => { setApply([]) }, [])
  const add = async (fs: File[]) => {
    setBusy(true)
    for (const f of fs) { try { const r = await upload(f); if (r.kind !== 'image') { toast(`${f.name} is not a picture; open it in Document Studio.`, false); continue } setSel([r.id]) } catch (e: any) { toast(`${f.name}: ${e.message || e}`, false) } }
    await load(); setBusy(false)
  }
  const choose = (id: string, multi: boolean) => setSel(multi ? (sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id].slice(-2)) : [id])
  const quick: [string, string][] = [['Describe', 'Describe this picture in detail.'], ['Identify objects', 'List the objects and people you can see, with where they are.'],
    ['Read text (OCR)', 'Copy all the text in this picture exactly, keeping lines and layout.'], ['Explain diagram', 'Explain this diagram or chart: what it shows and the key takeaways.'],
    ['Check screenshot', 'This is a screenshot. Explain what is on screen and point out any error messages or problems.']]
  return (
    <Dropper accept="image/*" onFiles={add}>
      <div ref={root} className="flex-1 min-h-0 flex">
        <Side title="Pictures" action={<button className="ws-icon" title="Upload" onClick={() => pick(root.current)}><Upload size={15} /></button>}>
          {files?.length === 0 && <p className="text-[12px] text-slate-500 px-2 py-2">Upload or drop pictures. Ctrl+click a second one to compare.</p>}
          <div className="grid grid-cols-2 gap-1.5 p-0.5">
            {(files || []).map((f) => (
              <button key={f.id} onClick={(e) => choose(f.id, e.ctrlKey || e.metaKey)} className={`group relative aspect-square rounded-md overflow-hidden border ${sel.includes(f.id) ? 'border-[#5b9dff]' : 'border-white/[.06]'}`} title={f.name}>
                <img src={mediaUrl(`/api/ws/files/${f.id}/raw`)} alt={f.name} className="w-full h-full object-cover" loading="lazy" />
                {sel.indexOf(f.id) >= 0 && sel.length > 1 && <span className="absolute top-1 left-1 text-[10px] bg-[#2f6fd6] text-white rounded px-1">{sel.indexOf(f.id) + 1}</span>}
                <span className="absolute top-1 right-1 opacity-0 group-hover:opacity-100 bg-black/70 rounded p-0.5" onClick={async (e) => { e.stopPropagation(); if (confirm(`Remove ${f.name}?`)) { await api(`/api/ws/files/${f.id}`, { method: 'DELETE' }); setSel(sel.filter((x) => x !== f.id)); load() } }}><Trash2 size={11} /></span>
              </button>
            ))}
          </div>
        </Side>
        <div className="flex-1 min-w-0 flex flex-col">
          <MobileList>
            <button className="ws-chip" onClick={() => pick(root.current)}><Upload size={12} />Upload</button>
            {(files || []).map((f) => <button key={f.id} onClick={() => choose(f.id, false)} className={`shrink-0 w-10 h-10 rounded overflow-hidden border ${sel.includes(f.id) ? 'border-[#5b9dff]' : 'border-white/10'}`}><img src={mediaUrl(`/api/ws/files/${f.id}/raw`)} className="w-full h-full object-cover" alt="" /></button>)}
          </MobileList>
          <Bar>
            {quick.map(([l, p]) => <button key={l} className="ws-chip" disabled={!cur} onClick={() => send(p)}>{l}</button>)}
            <button className="ws-chip" disabled={sel.length < 2} title="Ctrl+click a second picture first" onClick={() => send('Compare the two pictures: what is the same and what is different?')}>Compare 2</button>
            <span className="ml-auto flex items-center gap-1">
              <button className="ws-icon" onClick={() => setZoom((z) => Math.max(0.25, z / 1.25))} aria-label="Zoom out"><ZoomOut size={15} /></button>
              <span className="text-[11px] text-slate-400 w-10 text-center">{Math.round(zoom * 100)}%</span>
              <button className="ws-icon" onClick={() => setZoom((z) => Math.min(8, z * 1.25))} aria-label="Zoom in"><ZoomIn size={15} /></button>
              <button className="ws-icon" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }) }} aria-label="Fit"><Maximize size={14} /></button>
            </span>
          </Bar>
          {noVision && <div className="shrink-0 px-3 py-1.5 text-[12px] bg-amber-500/10 text-amber-200 border-b border-amber-400/20">The selected model ({m!.label}) cannot see pictures. Choose Auto or a model marked “vision” in the assistant panel.</div>}
          {!cur ? <Empty icon={ImageIcon} title="Add a picture" text="Upload or drop a photo, screenshot or diagram, then ask about it. Pictures are read by a vision model on this PC; the originals are never changed.">
            <button className="ws-btn ws-primary" onClick={() => pick(root.current)}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}Upload pictures</button></Empty> : (
            <div className="flex-1 min-h-0 relative overflow-hidden bg-[#07090d] cursor-grab active:cursor-grabbing select-none"
              onWheel={(e) => setZoom((z) => Math.min(8, Math.max(0.25, z * (e.deltaY < 0 ? 1.1 : 0.9))))}
              onPointerDown={(e) => { drag.current = { x: e.clientX - pan.x, y: e.clientY - pan.y }; (e.target as HTMLElement).setPointerCapture?.(e.pointerId) }}
              onPointerMove={(e) => drag.current && setPan({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y })}
              onPointerUp={() => { drag.current = null }}>
              <div className="absolute inset-0 grid place-items-center" style={{ transform: `translate(${pan.x}px,${pan.y}px) scale(${zoom})` }}>
                <img src={mediaUrl(`/api/ws/files/${cur.id}/raw`)} alt={cur.name} draggable={false} className="max-w-full max-h-full object-contain" />
              </div>
              <div className="absolute left-2 bottom-2 text-[11px] text-slate-300 bg-black/60 rounded px-2 py-1">{cur.name} · {cur.width}×{cur.height} · {cur.format} · {bytes(cur.size)}</div>
            </div>
          )}
        </div>
      </div>
    </Dropper>
  )
}
