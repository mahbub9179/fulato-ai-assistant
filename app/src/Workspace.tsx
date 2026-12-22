import { safeDoc } from './clean'
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle, AppWindow, ArrowUpRight, Bold, Camera, Check, ChevronRight, Clipboard, Code2, Combine, Copy, Download,
  ExternalLink, FilePlus2, FileSpreadsheet, FileText, Folder, FolderOpen, GitCompare, Globe, Heading1, Heading2,
  Home, Image as ImageIcon, Italic, LayoutGrid, List, ListOrdered, Loader2, Lock, Maximize, Monitor, Paperclip,
  Pencil, PenLine, Pilcrow, Play, Plus, Presentation, Quote, Redo2, RotateCcw, Save, ScanText, Scissors, Search, Send,
  Sparkles, Square, Star, Table, Trash2, Underline, Undo2, Upload, Wand2, Workflow, X, ZoomIn, ZoomOut,
} from 'lucide-react'
import { api, getSession, isStandaloneConn, mediaUrl, myPhotoUrl, photoUrl, post, toast, useStore } from './api'
import { Logo } from './brand'
import { chatModel } from './ModelPicker'
import { highlight, langOf, MAX_HIGHLIGHT } from './highlight'
import { MicButton, SpeakButton } from './voice'
import { useWs, openWorkspace, type WsId, type WsTurn as Turn, type WsInfo as Info, type WsModel as Model } from './overlays'
export { useWs, openWorkspace, type WsId }

// ── shared state: one store for all six environments, kept while the app is open ─────────────

const ENVS: { id: WsId; label: string; short: string; icon: any; admin?: boolean; hint: string }[] = [
  { id: 'write', label: 'Writing Studio', short: 'Writing', icon: PenLine, hint: 'Write, edit and polish documents' },
  { id: 'docs', label: 'Document Studio', short: 'Document', icon: FileText, hint: 'Read, search and ask about PDF, Word, PowerPoint and Excel files' },
  { id: 'research', label: 'Research Studio', short: 'Research', icon: Globe, hint: 'Researched reports with real, cited sources' },
  { id: 'visual', label: 'Visual Intelligence', short: 'Visual', icon: ImageIcon, hint: 'Ask questions about pictures, screenshots and diagrams' },
  { id: 'code', label: 'Development Studio', short: 'Code', icon: Code2, admin: true, hint: 'Open a project, read and edit code with AI help' },
  { id: 'apps', label: 'App Launcher', short: 'Apps', icon: LayoutGrid, admin: true, hint: 'Open the apps on this PC' },
]

const STATUS: Record<string, [string, string]> = {
  available: ['Available', 'text-emerald-500'], needs_internet: ['Needs internet', 'text-amber-500'],
  needs_install: ['Needs install', 'text-amber-500'], needs_permission: ['Admin only', 'text-[var(--text-3)]'],
  in_development: ['In development', 'text-[var(--text-3)]'], unsupported: ['Not supported', 'text-[var(--text-4)]'],
}
const cap = (k: string) => useWs.getState().info?.capabilities?.[k] || 'available'
function CapTag({ k }: { k: string }) {
  const s = useWs((st) => st.info?.capabilities?.[k])
  if (!s || s === 'available') return null
  const [t, c] = STATUS[s] || [s, 'text-[var(--text-3)]']
  return <span className={`text-[11px] font-medium ${c} whitespace-nowrap`}>{t}</span>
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

function StudioAvatar() {
  const user = useStore((s) => s.user)
  const site = useStore((s) => s.site)
  const conn = useStore((s) => s.conn)
  const ownerPhoto = photoUrl(site, conn)
  if (user?.photo_v) return <img src={myPhotoUrl(user.photo_v)} alt="" draggable={false} className="w-8 h-8 rounded-full object-cover ring-1 ring-[var(--border-2)] shrink-0" />
  if (!user || user.role === 'admin') return <img src={ownerPhoto} alt="" draggable={false} className="w-8 h-8 rounded-full object-cover ring-1 ring-[var(--border-2)] shrink-0" />
  return (
    <span className="w-8 h-8 rounded-full grid place-items-center bg-[#2563eb] text-white text-[12px] font-semibold shrink-0">
      {(user.first[0] || '') + (user.last[0] || '')}
    </span>
  )
}

function extPill(ext: string) {
  const k = ext.replace('.', '').toUpperCase()
  const cls = k === 'PDF' ? 'bg-rose-500/12 text-rose-500 border-rose-500/20'
    : k === 'DOCX' || k === 'DOC' ? 'bg-blue-500/12 text-blue-500 border-blue-500/20'
    : k === 'PPTX' || k === 'PPT' ? 'bg-amber-500/12 text-amber-500 border-amber-500/20'
    : k === 'XLSX' || k === 'XLS' ? 'bg-emerald-500/12 text-emerald-500 border-emerald-500/20'
    : 'bg-[var(--surface-2)] text-[var(--text-3)] border-[var(--border-1)]'
  return <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold border shrink-0 ${cls}`}>{k || 'FILE'}</span>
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
    <div className="studio-shell fixed inset-0 z-[55] flex flex-col pt-safe pb-safe" role="dialog" aria-label={env.label}>
      <header className="studio-topbar shrink-0 flex items-center gap-2.5 h-14 px-3 sm:px-4">
        <button onClick={() => set({ open: null })} className="ws-btn !h-9 !px-3 !rounded-xl font-medium" title="Back to Home (Esc)" aria-label="Back to Home">
          <Home size={16} strokeWidth={1.75} />
          <span className="hidden sm:inline">Home</span>
        </button>

        <div className="hidden md:flex items-center gap-2 text-[14px] min-w-0">
          <span className="text-[var(--text-4)]">/</span>
          <Logo size={22} />
          <span className="font-semibold tracking-tight text-[var(--text-1)]">FULATO</span>
          <ChevronRight size={14} className="text-[var(--text-3)]" />
          <span className="font-medium text-[var(--text-2)] truncate">{env.label}</span>
        </div>

        <div className="flex-1 min-w-0 flex md:justify-center overflow-x-auto no-scrollbar">
          <div className="studio-switcher flex items-center gap-1 p-1">
            {envs.map((e) => (
              <button
                key={e.id}
                onClick={() => set({ open: e.id })}
                title={e.label}
                aria-current={open === e.id}
                className={`studio-tab h-8 px-3 text-[13px] font-medium flex items-center gap-1.5 whitespace-nowrap ${
                  open === e.id ? 'is-active' : ''
                }`}
              >
                <e.icon size={15} strokeWidth={1.75} />
                <span className={open === e.id ? '' : 'hidden xl:inline'}>{e.short}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <button
            onClick={() => setPanel(!panel)}
            className={`h-9 px-3 rounded-xl text-[13px] font-medium flex items-center gap-1.5 border transition-colors ${
              panel ? 'studio-soft-btn' : 'ws-btn !h-9 !rounded-xl'
            }`}
            title="AI assistant panel"
            aria-pressed={panel}
          >
            <Sparkles size={15} strokeWidth={1.75} />
            <span className="hidden sm:inline">Assistant</span>
          </button>
          <div className="hidden sm:flex">
            <StudioAvatar />
          </div>
        </div>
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
        <aside className={!panel ? 'hidden' : wide ? 'studio-side w-[370px] shrink-0 border-l flex flex-col min-h-0'
          : 'studio-side fixed inset-x-0 bottom-0 top-14 z-10 flex flex-col min-h-0 border-t'}>
          <AiPanel id={open} ctx={() => ctxRef.current()} apply={apply} bindSend={(f) => { sendRef.current = f }} onClose={wide ? undefined : () => setPanel(false)} />
        </aside>
      </div>
    </div>
  )
}

const STUDIO_PROMPTS: Record<WsId, [string, string][]> = {
  write: [
    ['Draft an outline', 'Create a clear, structured outline for this topic:'],
    ['Improve writing style', 'Improve the clarity, flow, and tone of the current document without changing its meaning.'],
    ['Translate to another language', 'Translate the current document into natural Bengali cleanly while preserving its headings and tone.'],
  ],
  docs: [
    ['Summarize this document', 'Summarize this document: purpose, key points, and conclusions.'],
    ['Extract key dates & facts', 'Extract all key dates, amounts, names, and action items as a clean list.'],
    ['Draft follow-up notes', 'Write concise action notes and next steps based on this file.'],
  ],
  research: [
    ['Summarize key findings', 'Summarize the main findings from this research report into 5 crisp bullet points.'],
    ['Verify cited sources', 'Check the cited sources and point out any gaps or disagreements.'],
    ['Translate report', 'Translate the summary of this report cleanly into natural Bengali.'],
  ],
  visual: [
    ["Describe what's in this image", 'Describe this picture in clear detail.'],
    ['Extract all text from screenshot', 'Copy all visible text in this picture faithfully, keeping layout where helpful.'],
    ['Compare these two pictures', 'Compare the two selected pictures and list the key differences.'],
  ],
  code: [
    ['Explain this file', 'Explain what this file does and highlight anything fragile or subtle.'],
    ['Review for bugs', 'Review this file for bugs, security risks, or edge cases.'],
    ['Write unit tests', 'Write clean unit tests for this file.'],
  ],
  apps: [
    ['Suggest productivity apps', 'Which installed apps can help with writing or spreadsheets?'],
    ['Check running workflow', 'Explain which workspace tools match my current goal.'],
  ],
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
  const starters = STUDIO_PROMPTS[id] || STUDIO_PROMPTS.write
  return (
    <div className="flex flex-col min-h-0 h-full">
      <div className="h-12 shrink-0 flex items-center gap-2 px-3.5 border-b border-[var(--border-1)]">
        <Sparkles size={16} className="text-[var(--accent-hi)] shrink-0" />
        <span className="text-[14px] font-semibold text-[var(--text-1)] flex-1">Assistant</span>
        <button
          type="button"
          role="switch"
          aria-checked={useCtx}
          onClick={() => setUseCtx(!useCtx)}
          title="Send the open document, file or picture with your request"
          className="flex items-center gap-2 text-[12px] text-[var(--text-2)] hover:text-[var(--text-1)]"
        >
          <span className="studio-switch" aria-checked={useCtx}>
            <span className="studio-switch-thumb" />
          </span>
          <span>Use current work</span>
        </button>
        {turns.length > 0 && (
          <button className="ws-icon" title="Clear this conversation" onClick={() => set({ chats: { ...useWs.getState().chats, [id]: [] } })}>
            <Trash2 size={14} />
          </button>
        )}
        {onClose && <button className="ws-icon" onClick={onClose} aria-label="Close assistant"><X size={16} /></button>}
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto scroll-thin px-3.5 py-4 space-y-3 flex flex-col">
        {!turns.length && (
          <div className="my-auto py-6 px-3 flex flex-col items-center text-center">
            <div className="w-12 h-12 rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-hi)] grid place-items-center mb-3.5">
              <Sparkles size={22} strokeWidth={1.75} />
            </div>
            <h3 className="text-[16.5px] font-semibold text-[var(--text-1)]">Ask or tell FULATO</h3>
            <p className="mt-1.5 text-[12.5px] text-[var(--text-3)] leading-relaxed max-w-[290px]">
              Ask anything. With &lsquo;Use current work&rsquo; on, the assistant sees what is open here{id === 'write' ? ' and the text you selected' : ''}. You can also ask unrelated questions.
            </p>
            <div className="mt-5 flex flex-col gap-2 w-full max-w-[270px]">
              {starters.map(([label, prompt]) => (
                <button
                  key={label}
                  type="button"
                  onClick={() => run(prompt)}
                  className="studio-soft-btn h-9 px-3.5 rounded-xl text-[12.5px] font-medium flex items-center justify-center gap-1.5"
                >
                  <Sparkles size={13} />
                  <span className="truncate">{label}</span>
                </button>
              ))}
            </div>
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i} className={t.role === 'user' ? 'ml-6' : ''}>
            <div
              dir="auto"
              className={`bn rounded-xl px-3.5 py-2.5 text-[13.5px] leading-relaxed whitespace-pre-wrap break-words select-text ${
                t.role === 'user'
                  ? 'studio-msg-user'
                  : t.role === 'error'
                    ? 'bg-rose-500/10 text-rose-400 border border-rose-500/25'
                    : 'studio-msg-ai'
              }`}
            >
              {t.role === 'ai' ? <RichCode text={plainText(t.text)} /> : t.text}
            </div>
            {t.role === 'ai' && (
              <div className="flex flex-wrap items-center gap-1 mt-1.5">
                {apply.map((a) => <button key={a.label} className="ws-chip" onClick={() => a.run(t.text)}><Check size={12} />{a.label}</button>)}
                <button className="ws-chip" onClick={() => { navigator.clipboard.writeText(plainText(t.text).replace(/\*\*(.+?)\*\*/g, '$1')); toast('Copied') }}><Copy size={12} />Copy</button>
                <SpeakButton text={plainText(t.text)} />
                <span className="text-[10.5px] text-[var(--text-3)] ml-auto">{t.model}{t.ms ? ` · ${(t.ms / 1000).toFixed(1)}s` : ''}</span>
              </div>
            )}
          </div>
        ))}
        {busy && (
          <div className="flex items-center gap-2 text-[12.5px] text-[var(--text-2)]">
            <Loader2 size={14} className="animate-spin text-[var(--accent-hi)]" />
            <span>Working · {Math.round((Date.now() - t0) / 1000)}s</span>
          </div>
        )}
        <div ref={end} />
      </div>

      <div className="shrink-0 border-t border-[var(--border-1)] p-3">
        <div className="studio-composer p-2.5 space-y-2">
          {pics.length > 0 && (
            <div className="flex gap-1.5 flex-wrap">
              {pics.map((p, i) => (
                <span key={i} className="relative">
                  <img src={p} className="h-12 w-12 object-cover rounded-lg border border-[var(--border-1)]" alt="" />
                  <button
                    className="absolute -top-1.5 -right-1.5 bg-[var(--surface-solid)] border border-[var(--border-2)] text-[var(--text-1)] rounded-full p-0.5"
                    onClick={() => setPics(pics.filter((_, j) => j !== i))}
                    aria-label="Remove picture"
                  >
                    <X size={10} />
                  </button>
                </span>
              ))}
            </div>
          )}
          <textarea
            dir="auto"
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Ask or tell FULATO what to do…"
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); run(text) } }}
            className="bn w-full resize-none bg-transparent outline-none px-1 py-0.5 text-[13.5px] text-[var(--text-1)] placeholder:text-[var(--text-3)]"
          />
          <div className="flex items-center gap-1.5 pt-1 border-t border-[var(--border-1)]">
            <input ref={fileIn} type="file" accept="image/*" hidden onChange={(e) => { addPic(e.target.files?.[0]); e.target.value = '' }} />
            <button className="ws-icon" title="Attach a picture" onClick={() => fileIn.current?.click()}><Paperclip size={15} /></button>
            <MicButton onText={(w) => setText((old) => (old.trim() ? old.trimEnd() + ' ' : '') + w)} />
            <select
              value={model}
              onChange={(e) => { set({ model: e.target.value }); localStorage.setItem('ws.model.' + (useStore.getState().user?.id || 'none'), e.target.value) }}
              className="studio-input flex-1 min-w-0 h-8 text-[12px] px-2"
              title="Model"
              aria-label="Model"
            >
              {!models.length && <option value="auto">Auto</option>}
              {groups.map((g) => (
                <optgroup key={g} label={g}>
                  {models.filter((m) => m.group === g).map((m) => (
                    <option key={m.value} value={m.value} disabled={m.online && !info?.online}>
                      {m.label}{m.vision && m.value !== 'auto' ? ' · vision' : ''}{m.online && !info?.online ? ' (offline)' : ''}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
            {busy ? (
              <button className="ws-btn !h-8 !rounded-lg text-rose-400" onClick={() => abort.current?.abort()}>
                <Square size={13} />Stop
              </button>
            ) : (
              <button className="studio-primary-btn h-8 px-3 rounded-lg text-[12.5px] font-medium flex items-center gap-1.5" disabled={!text.trim()} onClick={() => run(text)}>
                <Send size={13} /><span>Send</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

const stripTags = (h: string) => /<\/?(p|h\d|ul|li|strong|em|table|br)\b/i.test(h)
  ? (new DOMParser().parseFromString(h.replace(/<br\s*\/?>/gi, '\n').replace(/<\/(p|h\d|li|tr)>/gi, '\n</$1>').replace(/<li\b[^>]*>/gi, '<li>• '), 'text/html').body.textContent || '')
    .replace(/\u00a0/g, ' ').replace(/\n{3,}/g, '\n\n').trim()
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
  const html = useMemo(() => (!l || code.length > MAX_HIGHLIGHT ? '' : highlight(code, l)), [code, l])
  return (
    <div className="my-2 rounded-lg overflow-hidden border border-[var(--border-1)] bg-[var(--surface-solid)]">
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-[var(--border-1)] text-[11px] text-[var(--text-3)]">
        <span>{lang || 'code'}</span>
        <button className="hover:text-[var(--text-1)] flex items-center gap-1" onClick={() => { navigator.clipboard.writeText(code); toast('Code copied') }}><Copy size={11} />Copy</button>
      </div>
      <pre className="p-3 overflow-x-auto text-[12.5px] font-mono leading-relaxed text-[var(--text-1)] hl">
        {html ? <code dangerouslySetInnerHTML={{ __html: html }} /> : <code>{code}</code>}
      </pre>
    </div>
  )
}
export function RichCode({ text }: { text: string }) {
  const parts = text.split(/(```[\w+-]*\n[\s\S]*?```)/g)
  return <>{parts.map((p, i) => {
    const m = p.match(/^```([\w+-]*)\n([\s\S]*?)```$/)
    if (m) return <CodeBlock key={i} lang={m[1]} code={m[2].replace(/\n$/, '')} />
    return <Rich key={i} text={p} />
  })}</>
}
function Rich({ text }: { text: string }) {
  return <>{text.split(/(\*\*[^*\n]+?\*\*)/g).map((s, i) =>
    s.startsWith('**') && s.endsWith('**') ? <strong key={i} className="font-semibold text-[var(--text-1)]">{s.slice(2, -2)}</strong> : s)}</>
}
const cleanHtml = (t: string) => /<(h\d|p|ul|ol|li|table|blockquote|strong|em)\b/i.test(t) ? safeDoc(t)
  : t.split(/\n{2,}/).map((p) => `<p>${p.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/\n/g, '<br>')}</p>`).join('')

function Side({
  title,
  action,
  search,
  onSearch,
  searchPlaceholder = 'Search…',
  primaryAction,
  children,
}: {
  title: string
  action?: React.ReactNode
  search?: string
  onSearch?: (v: string) => void
  searchPlaceholder?: string
  primaryAction?: { label: string; icon?: any; onClick: () => void }
  children: React.ReactNode
}) {
  const PIcon = primaryAction?.icon
  return (
    <aside className="studio-side hidden lg:flex w-[260px] shrink-0 border-r flex-col min-h-0">
      <div className="h-12 shrink-0 flex items-center justify-between px-3.5 border-b border-[var(--border-1)]">
        <span className="text-[11.5px] font-semibold uppercase tracking-wider text-[var(--text-3)]">{title}</span>
        {action}
      </div>
      {(onSearch || primaryAction) && (
        <div className="p-2.5 space-y-2 border-b border-[var(--border-1)]">
          {onSearch && (
            <div className="relative">
              <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)]" />
              <input
                type="search"
                value={search || ''}
                onChange={(e) => onSearch(e.target.value)}
                placeholder={searchPlaceholder}
                aria-label={searchPlaceholder}
                className="studio-input w-full h-9 pl-8 pr-2.5 text-[13px] placeholder:text-[var(--text-3)]"
              />
            </div>
          )}
          {primaryAction && (
            <button
              type="button"
              onClick={primaryAction.onClick}
              className="studio-soft-btn w-full h-9 px-3 rounded-xl text-[13px] font-medium flex items-center justify-center gap-1.5"
            >
              {PIcon && <PIcon size={14} />}
              <span>{primaryAction.label}</span>
            </button>
          )}
        </div>
      )}
      <div className="flex-1 min-h-0 overflow-y-auto scroll-thin p-2 space-y-0.5">{children}</div>
    </aside>
  )
}
function Bar({ children }: { children: React.ReactNode }) {
  return <div className="studio-bar shrink-0 min-h-12 flex flex-wrap items-center gap-1.5 px-3 py-2">{children}</div>
}
function Empty({ icon: I, title, text, children }: { icon: any; title: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="flex-1 grid place-items-center p-6 text-center">
      <div className="max-w-lg">
        <div className="w-14 h-14 mx-auto rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-hi)] grid place-items-center mb-4">
          <I size={26} strokeWidth={1.75} />
        </div>
        <h2 className="text-[20px] font-semibold text-[var(--text-1)]">{title}</h2>
        <p className="mt-2 text-[13.5px] text-[var(--text-3)] leading-relaxed">{text}</p>
        {children && <div className="mt-5 flex flex-wrap justify-center gap-2.5">{children}</div>}
      </div>
    </div>
  )
}
function Row({
  active,
  onClick,
  icon: I,
  title,
  sub,
  badge,
  onDelete,
}: {
  active?: boolean
  onClick: () => void
  icon: any
  title: string
  sub?: string
  badge?: React.ReactNode
  onDelete?: () => void
}) {
  return (
    <div
      className={`group flex items-center gap-2.5 rounded-xl px-2.5 py-2 cursor-pointer transition-colors ${
        active
          ? 'bg-[var(--accent-soft)] text-[var(--text-1)] border border-[var(--accent)]/25'
          : 'text-[var(--text-2)] hover:bg-[var(--surface-2)] hover:text-[var(--text-1)] border border-transparent'
      }`}
      onClick={onClick}
    >
      <I size={15} className={`shrink-0 ${active ? 'text-[var(--accent-hi)]' : 'text-[var(--text-3)]'}`} />
      <div className="min-w-0 flex-1">
        <div className="bn text-[13px] font-medium truncate">{title}</div>
        {sub && <div className="text-[11px] text-[var(--text-3)] truncate">{sub}</div>}
      </div>
      {badge}
      {onDelete && (
        <button
          className="opacity-0 group-hover:opacity-100 ws-icon !w-6 !h-6"
          title="Delete"
          onClick={(e) => { e.stopPropagation(); onDelete() }}
        >
          <Trash2 size={12} />
        </button>
      )}
    </div>
  )
}
function MobileList({ children }: { children: React.ReactNode }) {
  return <div className="lg:hidden shrink-0 flex gap-1.5 overflow-x-auto no-scrollbar px-3 py-2 border-b border-[var(--border-1)]">{children}</div>
}

// ── 1. Writing Studio ───────────────────────────────────────────────────────────────────────
type Doc = { id: string; title: string; updated?: number; words?: number }
const wsDraft: { id: string | null; title: string; html: string } = { id: null, title: 'Untitled document', html: '' }

function WritingStudio({ setCtx, setApply, send }: EnvProps) {
  const [docs, setDocs] = useState<Doc[]>([])
  const [docSearch, setDocSearch] = useState('')
  const [id, setId] = useState<string | null>(wsDraft.id)
  const [title, setTitle] = useState(wsDraft.title)
  const [state, setState] = useState<'saved' | 'saving' | 'unsaved'>('saved')
  const [count, setCount] = useState({ w: 0, c: 0 })
  const [tplOpen, setTplOpen] = useState(false)
  const ed = useRef<HTMLDivElement>(null)
  const sel = useRef<Range | null>(null)
  const timer = useRef<number>(0)
  const list = () => api('/api/ws/docs?kind=write').then((r) => setDocs(r.docs)).catch(() => {})
  useEffect(() => { list(); if (ed.current) ed.current.innerHTML = safeDoc(wsDraft.html); recount() }, [])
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
    setId(full.id); setTitle(full.title); if (ed.current) ed.current.innerHTML = safeDoc(full.html); setState('saved'); recount()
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
    ['Improve', 'Improve the writing: clearer, smoother, same meaning.'],
    ['Rewrite', 'Rewrite this in fresh words, same meaning.'],
    ['Expand', 'Expand this with more useful detail.'],
    ['Summarize', 'Summarize this in a short paragraph.'],
    ['Fix grammar', 'Correct the grammar, spelling and punctuation only.'],
    ['Translate to Bengali', 'Translate into natural Bengali.'],
    ['Translate to English', 'Translate into natural English.'],
    ['Professional', 'Make the tone professional and polite.'],
    ['Friendly', 'Make the tone warm and friendly.'],
  ]
  const templates: [string, string][] = [
    ['Email', 'Write a professional email about: '],
    ['Business', 'Write a business document (proposal or report) about: '],
    ['Marketing', 'Write marketing copy for: '],
    ['Social post', 'Write a social media post about: '],
    ['Story', 'Write a short creative story about: '],
  ]
  const ask = (p: string) => { const s = selected(); send(s ? `${p} (Only the selected part.)` : `${p} (The whole document.)`) }
  const filteredDocs = docs.filter((d) => !docSearch.trim() || d.title.toLowerCase().includes(docSearch.trim().toLowerCase()))

  return (
    <div className="flex-1 min-h-0 flex">
      <Side
        title="Documents"
        search={docSearch}
        onSearch={setDocSearch}
        searchPlaceholder="Search docs…"
        primaryAction={{ label: 'New Document', icon: Plus, onClick: fresh }}
        action={<button className="ws-icon" title="New document" onClick={fresh}><Plus size={15} /></button>}
      >
        {!filteredDocs.length && <p className="text-[12px] text-[var(--text-3)] px-2.5 py-2">Saved documents appear here.</p>}
        {filteredDocs.map((d) => (
          <Row
            key={d.id}
            active={d.id === id}
            icon={FileText}
            title={d.title}
            sub={`${d.words} words · ${ago(d.updated)}`}
            onClick={() => openDoc(d)}
            onDelete={async () => {
              if (confirm(`Delete "${d.title}"? It moves to the workspace trash.`)) {
                await api(`/api/ws/docs/${d.id}`, { method: 'DELETE' })
                if (d.id === id) fresh()
                list()
              }
            }}
          />
        ))}
      </Side>

      <div className="flex-1 min-w-0 flex flex-col">
        <MobileList>
          <button className="ws-chip" onClick={fresh}><Plus size={12} />New</button>
          {docs.map((d) => <button key={d.id} className={`ws-chip ${d.id === id ? '!border-[var(--accent)]' : ''}`} onClick={() => openDoc(d)}>{d.title}</button>)}
        </MobileList>

        <Bar>
          <div className="flex items-center gap-1.5 min-w-0 flex-1">
            <input
              value={title}
              onChange={(e) => { setTitle(e.target.value); wsDraft.title = e.target.value; setState('unsaved'); save() }}
              className="bn bg-transparent text-[16px] font-semibold text-[var(--text-1)] outline-none px-2 h-8 rounded-lg hover:bg-[var(--surface-2)] focus:bg-[var(--surface-2)] min-w-0 w-44 sm:w-64"
              aria-label="Document title"
            />
            <Pencil size={13} className="text-[var(--text-3)] shrink-0 hidden sm:block" />
          </div>

          <span className="flex items-center gap-1.5 text-[12px] text-[var(--text-3)] mr-2">
            <span className={`w-2 h-2 rounded-full ${state === 'saved' ? 'bg-emerald-500' : state === 'saving' ? 'bg-amber-400 animate-pulse' : 'bg-amber-500'}`} />
            {state === 'saving' ? 'Saving…' : state === 'saved' ? (id ? 'Saved' : 'Draft') : 'Unsaved'}
          </span>

          {id && (
            <button className="ws-btn" title="Duplicate" onClick={async () => { const d = await post(`/api/ws/docs/${id}/duplicate`, {}); list(); openDoc(d) }}>
              <Copy size={14} />
            </button>
          )}
          <ExportMenu title={title} html={() => ed.current?.innerHTML || ''} />
          <button className="studio-primary-btn h-8 px-3.5 rounded-lg text-[13px] font-medium flex items-center gap-1.5" onClick={() => save(true)} title="Save">
            <Check size={14} />
            <span className="hidden sm:inline">Save</span>
          </button>
        </Bar>

        <Bar>
          {[[Undo2, 'undo', 'Undo'], [Redo2, 'redo', 'Redo']].map(([I, c, t]: any) => (
            <button key={c} className="ws-icon" title={t} onClick={() => cmd(c)}><I size={15} /></button>
          ))}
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

        <div className="studio-canvas flex-1 min-h-0 overflow-y-auto scroll-thin px-3 sm:px-6 py-4 sm:py-6">
          {/* Elevated AI action strip */}
          <div className="studio-ai-strip max-w-[820px] mx-auto px-3 py-2 mb-4 flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-[var(--accent-soft)] text-[var(--accent-hi)] text-[12px] font-semibold shrink-0">
              <Sparkles size={13} />AI
            </span>
            {tools.map(([l, p]) => (
              <button key={l} className="ws-chip" onMouseDown={(e) => e.preventDefault()} onClick={() => ask(p)}>{l}</button>
            ))}
            <div className="relative shrink-0">
              <button className="ws-chip" onClick={() => setTplOpen(!tplOpen)}>Templates</button>
              {tplOpen && (
                <div className="studio-menu fixed sm:absolute right-4 sm:right-0 mt-1.5 z-20 w-44 rounded-xl p-1" onMouseLeave={() => setTplOpen(false)}>
                  {templates.map(([l, p]) => (
                    <button
                      key={l}
                      className="w-full text-left px-2.5 py-1.5 rounded-lg text-[13px] hover:bg-[var(--surface-2)]"
                      onClick={() => {
                        setTplOpen(false)
                        const topic = prompt(p.replace(': ', '?').replace('about', 'What should it be about'))
                        if (topic) send(p + topic)
                      }}
                    >
                      {l}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Paper document surface */}
          <div className="studio-paper max-w-[820px] mx-auto min-h-[60vh] rounded-2xl px-6 sm:px-12 py-8 sm:py-10">
            <input
              value={title}
              onChange={(e) => { setTitle(e.target.value); wsDraft.title = e.target.value; setState('unsaved'); save() }}
              placeholder="Document title"
              aria-label="Document heading"
              className="bn w-full bg-transparent text-[24px] sm:text-[28px] font-bold tracking-tight text-[var(--text-1)] outline-none mb-4 placeholder:text-[var(--text-4)]"
            />
            <div
              ref={ed}
              contentEditable
              suppressContentEditableWarning
              spellCheck
              onInput={changed}
              onKeyUp={remember}
              onMouseUp={remember}
              onBlur={remember}
              data-placeholder="Start writing, or ask the assistant to write for you…"
              className="ws-doc bn min-h-[46vh] outline-none text-[15.5px] leading-[1.78]"
            />
          </div>
        </div>

        <div className="studio-bar shrink-0 h-8 flex items-center gap-3 px-4 text-[11.5px] text-[var(--text-3)] !border-b-0 border-t border-[var(--border-1)]">
          <span>{count.w} words · {count.c} characters</span>
          <span className="ml-auto inline-flex items-center gap-1.5">
            <Globe size={12} />100+ languages supported
          </span>
        </div>
      </div>
    </div>
  )
}

function ExportMenu({ title, html }: { title: string; html: () => string }) {
  const [o, setO] = useState(false)
  return (
    <div className="relative">
      <button className="ws-btn !h-8 !rounded-lg" onClick={() => setO(!o)} aria-expanded={o}>
        <Download size={14} /><span className="hidden sm:inline">Export</span>
      </button>
      {o && (
        <div className="studio-menu absolute right-0 top-9 z-20 w-44 rounded-xl p-1" onMouseLeave={() => setO(false)}>
          {[['docx', 'Word (.docx)'], ['html', 'Web page (.html)'], ['md', 'Markdown (.md)'], ['txt', 'Plain text (.txt)']].map(([f, l]) => (
            <button key={f} className="w-full text-left px-2.5 py-1.5 rounded-lg text-[13px] hover:bg-[var(--surface-2)]" onClick={() => { setO(false); download(title, html(), f) }}>{l}</button>
          ))}
        </div>
      )}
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
      className={`relative flex-1 min-h-0 flex flex-col ${over ? 'ring-2 ring-inset ring-[var(--accent)]' : ''}`}>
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
function OfficeDialog({ mode, file, defaultKind = 'xlsx', onClose, onDone }: { mode: 'new' | 'edit'; file?: FileMeta | null; defaultKind?: string; onClose: () => void; onDone: (r: OfficeResult) => void }) {
  const [kind, setKind] = useState(defaultKind)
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
    <div data-ws-modal className="fixed inset-0 z-[70] bg-black/60 backdrop-blur-[1px] grid place-items-center p-3" onClick={onClose} onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }}>
      <div className="studio-menu w-full max-w-lg rounded-2xl p-5 space-y-3" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={mode === 'new' ? 'New file' : 'Edit file'}>
        <div className="flex items-center gap-2"><div className="font-semibold text-[15px] flex-1 truncate">{mode === 'new' ? 'Create a new file' : `Change ${file?.name}`}</div><button className="ws-icon" onClick={onClose} aria-label="Close"><X size={15} /></button></div>
        {mode === 'new' && <div className="flex gap-1.5 flex-wrap">{OFFICE_KINDS.map(([k, l]) => <button key={k} className={`ws-chip ${kind === k ? '!border-[var(--accent)] font-semibold' : ''}`} onClick={() => setKind(k)}>{l}</button>)}</div>}
        <textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} rows={4} dir="auto" placeholder={hint}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go() } }}
          className="bn studio-input w-full resize-none px-3 py-2 text-[14px] outline-none" />
        {mode === 'new' && file && !file.error && <p className="text-[11.5px] text-[var(--text-3)]">The open file ({file.name}) is given to the AI as material.</p>}
        {mode === 'edit' && <p className="text-[11.5px] text-[var(--text-3)]">The changes are saved as a new file; the original stays as it is.</p>}
        {pre && (() => {
          const b = new Set(pre.before.split('\n')), a = new Set(pre.after.split('\n'))
          const gone = pre.before.split('\n').filter((l) => !a.has(l)), added = pre.after.split('\n').filter((l) => !b.has(l))
          return <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-2.5 space-y-1.5 max-h-[40vh] overflow-y-auto text-[12.5px]">
            <div className="text-[var(--text-2)]">Check the changes{pre.model ? <span className="text-[var(--text-3)]"> · {pre.model.replace(/^api:[^/]+\//, '')}</span> : null}</div>
            {pre.applied.map((x, i) => <div key={i} className="text-[var(--text-3)]">• {x}</div>)}
            {pre.skipped.map((x, i) => <div key={'s' + i} className="text-amber-500">Not possible: {x.reason}</div>)}
            <div className="bn font-mono text-[12px] whitespace-pre-wrap break-words pt-1 border-t border-[var(--border-1)]">
              {gone.map((l, i) => <div key={'g' + i} className="text-rose-400 bg-rose-500/5">− {l}</div>)}
              {added.map((l, i) => <div key={'a' + i} className="text-emerald-400 bg-emerald-500/5">+ {l}</div>)}
              {!gone.length && !added.length && <div className="text-[var(--text-3)]">No visible text change (for example a page rotation).</div>}
            </div>
          </div>
        })()}
        {err && <p className="text-[12.5px] text-rose-400">{err}</p>}
        <div className="flex justify-end gap-2"><button className="ws-btn" onClick={onClose}>Cancel</button>
          {pre && <button className="ws-btn" disabled={busy} onClick={() => setPre(null)}>Try again</button>}
          {pre && <button className="studio-primary-btn h-8 px-3 rounded-lg text-[13px] font-medium flex items-center gap-1.5" disabled={busy} onClick={save}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}Save as new file</button>}
          {!pre && <button className="studio-primary-btn h-8 px-3 rounded-lg text-[13px] font-medium flex items-center gap-1.5" disabled={busy || text.trim().length < 3} onClick={go}>{busy ? <Loader2 size={14} className="animate-spin" /> : mode === 'new' ? <FilePlus2 size={14} /> : <Wand2 size={14} />}{busy ? 'Working…' : mode === 'new' ? 'Create' : 'Show changes'}</button>}</div>
      </div>
    </div>
  )
}

type AskSource = { n: number; name: string; page: number; src: string; text: string }
/** Ask a question across every file and saved document of this account; the answer cites file and page. */
function AskAllDialog({ onClose, onOpen, onAdded }: { onClose: () => void; onOpen: (fileId: string) => void; onAdded: () => void }) {
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState<{ answer: string; sources: AskSource[]; model: string } | null>(null)
  const [err, setErr] = useState('')
  const [open, setOpen] = useState<number | null>(null)
  const [url, setUrl] = useState('')
  const [work, setWork] = useState('')
  const [note, setNote] = useState('')
  const [st, setSt] = useState<{ files: number; pieces: number; meaning: boolean } | null>(null)
  const dir = useRef<HTMLInputElement>(null)
  const status = () => api('/api/ws/knowledge/status').then(setSt).catch(() => {})
  useEffect(() => { status(); dir.current?.setAttribute('webkitdirectory', '') }, [])
  const doing = async (label: string, fn: () => Promise<string>) => {
    setWork(label); setErr(''); setNote('')
    try { setNote(await fn()); await status(); onAdded() } catch (e: any) { setErr(String(e.message || e)) } finally { setWork('') }
  }
  const addPage = () => doing('Reading the page…', async () => { const m = await post('/api/ws/knowledge/page', { url }); setUrl(''); return `Added “${m.name.replace(/\.txt$/, '')}”.` })
  const addFolder = (list: FileList | null) => {
    const ok = [...(list || [])].filter((f) => /\.(pdf|docx|pptx|xlsx|txt|md|csv)$/i.test(f.name) && !/(^|\/)[.~]/.test(f.webkitRelativePath) && f.size <= 40 * 2 ** 20), fs = ok.slice(0, 200)
    if (!fs.length) return setErr('No PDF, Word, PowerPoint, Excel or text files in this folder.')
    doing('Adding the folder…', async () => {
      let bad = 0
      for (let i = 0; i < fs.length; i++) { setWork(`Adding ${i + 1} of ${fs.length}…`); try { if ((await upload(fs[i])).error) bad++ } catch { bad++ } }
      return `Added ${fs.length - bad} files.${bad ? ` ${bad} could not be read.` : ''}${ok.length > 200 ? ' Only the first 200 were taken.' : ''}`
    })
  }
  const go = async () => {
    if (q.trim().length < 3 || busy) return
    setBusy(true); setErr(''); setRes(null)
    try { setRes(await post('/api/ws/knowledge/ask', { question: q, model: chatModel() })) } catch (e: any) { setErr(String(e.message || e)) } finally { setBusy(false) }
  }
  return (
    <div data-ws-modal className="fixed inset-0 z-[70] bg-black/60 backdrop-blur-[1px] grid place-items-center p-3" onClick={onClose} onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }}>
      <div className="studio-menu w-full max-w-2xl max-h-[88vh] flex flex-col rounded-2xl p-5 gap-3" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Ask all my files">
        <div className="flex items-center gap-2"><div className="font-semibold text-[15px] flex-1">Ask all my files</div><button className="ws-icon" onClick={onClose} aria-label="Close"><X size={15} /></button></div>
        <div className="flex gap-2">
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go()} dir="auto"
            placeholder="For example: What is the total in my budget? When does the contract end?"
            className="bn studio-input flex-1 min-w-0 h-10 px-3 text-[14px]" />
          <button className="studio-primary-btn h-10 px-4 rounded-xl text-[13.5px] font-medium flex items-center gap-1.5" disabled={busy || q.trim().length < 3} onClick={go}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}Ask</button>
        </div>
        <p className="text-[12px] text-[var(--text-3)]">Searches the files in Documents and your saved Writing and Research documents. Only your own files.</p>
        <div className="rounded-xl border border-[var(--border-1)] p-3 space-y-2">
          <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (url.trim()) addPage() }}>
            <input value={url} onChange={(e) => setUrl(e.target.value)} aria-label="Web address" placeholder="Add a web page: https://…" inputMode="url" className="studio-input flex-1 min-w-[180px] h-9 px-3 text-[13px]" />
            <button className="ws-btn !h-9" disabled={!!work || !url.trim()}><Plus size={14} />Add page</button>
            <button type="button" className="ws-btn !h-9" disabled={!!work} onClick={() => dir.current?.click()}><FolderOpen size={14} />Add folder</button>
          </form>
          <input ref={dir} type="file" multiple hidden onChange={(e) => { addFolder(e.target.files); e.target.value = '' }} />
          <div className="flex flex-wrap items-center gap-2 text-[12px] text-[var(--text-3)]">
            <span className="flex-1 min-w-0" role="status">{work ? <span className="inline-flex items-center gap-1.5"><Loader2 size={12} className="animate-spin" />{work}</span> : note || (st ? `${st.files} files ready to search${st.pieces && !st.meaning ? ', by words only. Index again to also search by meaning.' : '.'}` : '')}</span>
            <button className="ws-chip" disabled={!!work} onClick={() => doing('Reading all files again…', async () => { const r = await post('/api/ws/knowledge/rebuild', {}); return `Indexed ${r.files} files again.${r.pieces && !r.meaning ? ' The memory model is not available, so only words are searched.' : ''}` })}>Index again</button>
          </div>
        </div>
        {err && <p className="text-[12.5px] text-rose-400">{err}</p>}
        {res && <div className="min-h-0 overflow-y-auto space-y-3">
          <div className="bn text-[14px] leading-relaxed select-text" dir="auto"><Rich text={res.answer} /></div>
          {!!res.sources.length && <div className="space-y-1">
            <div className="text-[11px] uppercase tracking-wider text-[var(--text-3)]">Sources{res.model ? <span className="normal-case tracking-normal"> · {res.model.replace(/^api:[^/]+\//, '')}</span> : null}</div>
            {res.sources.map((s) => <div key={s.n} className="rounded-xl bg-[var(--surface-2)] px-3 py-2 text-[12.5px]">
              <div className="flex items-center gap-2"><button className="text-left text-[var(--text-2)] hover:text-[var(--text-1)] flex-1 min-w-0 truncate" onClick={() => setOpen(open === s.n ? null : s.n)}>[{s.n}] {s.name}{s.page ? `, p.${s.page}` : ''}</button>
                {s.src.startsWith('f:') && <button className="ws-chip" onClick={() => onOpen(s.src.slice(2))}>Open</button>}</div>
              {open === s.n && <div className="bn mt-1 text-[var(--text-3)] whitespace-pre-wrap break-words" dir="auto">{s.text}</div>}
            </div>)}
          </div>}
        </div>}
      </div>
    </div>
  )
}

function DocumentStudio({ setCtx, setApply, send }: EnvProps) {
  const { files, load } = useFiles('doc')
  const [fileSearch, setFileSearch] = useState('')
  const [cur, setCur] = useState<FileMeta | null>(null)
  const [busy, setBusy] = useState('')
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<{ page: number; text: string }[] | null>(null)
  const [view, setView] = useState<'preview' | 'text'>('preview')
  const [marked, setMarked] = useState<string[]>([])
  const [dialog, setDialog] = useState<'new' | 'edit' | 'ask' | null>(null)
  const [newKind, setNewKind] = useState('xlsx')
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
  const filteredFiles = (files || []).filter((f) => !fileSearch.trim() || f.name.toLowerCase().includes(fileSearch.trim().toLowerCase()))

  const docCaps = [
    { title: 'Read & Ask PDFs', desc: 'Search, summarize, and chat with PDFs', icon: FileText, tint: 'bg-rose-500/12 text-rose-500', key: 'docs.pdf_read', fn: () => pick(root.current) },
    { title: 'PDF Studio Tools', desc: 'Merge, split, rotate & reorder pages', icon: Combine, tint: 'bg-purple-500/12 text-purple-500', key: 'docs.pdf_merge', fn: () => pick(root.current) },
    { title: 'Word Documents', desc: 'Create, read, and edit .docx files', icon: FileText, tint: 'bg-blue-500/12 text-blue-500', key: 'docs.docx_edit', fn: () => { setNewKind('docx'); setDialog('new') } },
    { title: 'Excel Workbooks', desc: 'Build and analyze .xlsx spreadsheets', icon: FileSpreadsheet, tint: 'bg-emerald-500/12 text-emerald-500', key: 'docs.xlsx_create', fn: () => { setNewKind('xlsx'); setDialog('new') } },
    { title: 'Presentations', desc: 'Design and edit .pptx slide decks', icon: Presentation, tint: 'bg-amber-500/12 text-amber-500', key: 'docs.pptx_create', fn: () => { setNewKind('pptx'); setDialog('new') } },
    { title: 'Multi-File Q&A', desc: 'Ask questions across all uploaded files', icon: Sparkles, tint: 'bg-[var(--accent-soft)] text-[var(--accent-hi)]', key: 'docs.ask', fn: () => setDialog('ask') },
  ]

  return (
    <Dropper accept=".pdf,.docx,.pptx,.xlsx,.txt,.md,.csv,.json,.html" onFiles={add}>
      <div ref={root} className="flex-1 min-h-0 flex">
        <Side
          title="Files"
          search={fileSearch}
          onSearch={setFileSearch}
          searchPlaceholder="Search files…"
          primaryAction={{ label: 'Upload File', icon: Plus, onClick: () => pick(root.current) }}
          action={<button className="ws-icon" title="Upload" onClick={() => pick(root.current)}><Upload size={15} /></button>}
        >
          {files === null && <Loader2 size={15} className="animate-spin m-3 text-[var(--text-3)]" />}
          {files !== null && filteredFiles.length === 0 && (
            <p className="text-[12px] text-[var(--text-3)] px-2.5 py-2">Upload or drop a PDF, Word, Excel or PowerPoint file.</p>
          )}
          {filteredFiles.map((f) => (
            <div key={f.id} className="flex items-center">
              {f.ext === '.pdf' && (
                <input
                  type="checkbox"
                  className="w-3.5 h-3.5 ml-1.5 shrink-0 accent-[var(--accent)]"
                  title="Select for merging"
                  checked={marked.includes(f.id)}
                  onChange={(e) => setMarked(e.target.checked ? [...marked, f.id] : marked.filter((x) => x !== f.id))}
                />
              )}
              <div className="flex-1 min-w-0">
                <Row
                  active={cur?.id === f.id}
                  icon={FileText}
                  title={f.name}
                  sub={`${bytes(f.size)}${f.pages ? ` · ${f.pages} ${f.ext === '.pptx' ? 'slides' : f.ext === '.xlsx' ? 'sheets' : 'pages'}` : ''}`}
                  badge={extPill(f.ext)}
                  onClick={() => open(f.id)}
                  onDelete={() => del(f)}
                />
              </div>
            </div>
          ))}
        </Side>

        <div className="flex-1 min-w-0 flex flex-col">
          <MobileList>
            <button className="ws-chip" onClick={() => pick(root.current)}><Upload size={12} />Upload</button>
            {(files || []).map((f) => <button key={f.id} className={`ws-chip ${cur?.id === f.id ? '!border-[var(--accent)]' : ''}`} onClick={() => open(f.id)}>{f.name}</button>)}
          </MobileList>

          <Bar>
            <span className="text-[15px] font-semibold text-[var(--text-1)] mr-auto truncate">
              {cur ? cur.name : 'All Files'}
            </span>
            {cur && !cur.error && (
              <>
                <div className="studio-input flex items-center h-8 px-2.5 gap-1.5 min-w-0">
                  <Search size={13} className="text-[var(--text-3)]" />
                  <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && search()} placeholder="Search in file" className="bg-transparent outline-none text-[12.5px] w-24 sm:w-36" />
                </div>
                {EDITABLE.includes(cur.ext) && <button className="ws-btn" onClick={() => setDialog('edit')} title="Change this file with AI"><Wand2 size={14} />Edit</button>}
                <button className="ws-btn" onClick={() => send('Summarize this document: purpose, main points and conclusions.')}><Sparkles size={14} />Summarize</button>
                <button className="ws-btn hidden xl:inline-flex" onClick={() => send('Extract key information from this document: names, dates, amounts, decisions, and action items.')}>Key info</button>
                {cur.ext === '.pdf' && <button className="ws-btn" onClick={split} title="Copy a page range into a new PDF"><Scissors size={14} />Split</button>}
              </>
            )}
            {pdfs.length > 1 && <button className="ws-btn" onClick={merge}><Combine size={14} />Merge{marked.length ? ` (${marked.length})` : ''}</button>}
            <button className="studio-primary-btn h-8 px-3 rounded-lg text-[13px] font-medium flex items-center gap-1.5" onClick={() => pick(root.current)}>
              <Upload size={14} /><span>Upload</span>
            </button>
            <button className="ws-btn !h-8 !rounded-lg" onClick={() => { setNewKind('xlsx'); setDialog('new') }}>
              <FilePlus2 size={14} /><span>New file</span>
            </button>
            <button className="studio-soft-btn h-8 px-3 rounded-lg text-[12.5px] font-medium flex items-center gap-1.5" onClick={() => setDialog('ask')}>
              <Sparkles size={13} /><span>Ask all files</span>
            </button>
            {busy && <span className="text-[12px] text-[var(--text-3)] flex items-center gap-1.5"><Loader2 size={13} className="animate-spin" />{busy}</span>}
          </Bar>

          {!cur ? (
            <div className="studio-canvas flex-1 min-h-0 overflow-y-auto scroll-thin p-4 sm:p-8">
              <div className="max-w-[780px] mx-auto space-y-6">
                <div className="studio-dropzone px-6 py-10 text-center">
                  <div className="flex justify-center flex-wrap gap-1.5 mb-5">
                    {['.pdf', '.docx', '.pptx', '.xlsx', '.txt'].map((ext) => (
                      <span key={ext}>{extPill(ext)}</span>
                    ))}
                  </div>
                  <div className="w-12 h-12 mx-auto rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-hi)] grid place-items-center mb-3.5">
                    <Upload size={22} strokeWidth={1.75} />
                  </div>
                  <h2 className="text-[20px] font-semibold text-[var(--text-1)]">Open a document</h2>
                  <p className="mt-2 text-[13.5px] text-[var(--text-3)] max-w-md mx-auto leading-relaxed">
                    Upload or drop a PDF, Word, PowerPoint, Excel, or text file. FULATO reads, searches, and answers questions without changing your original file.
                  </p>
                  <div className="mt-6 flex flex-wrap justify-center gap-2.5">
                    <button className="studio-primary-btn h-10 px-4 rounded-xl text-[13.5px] font-medium flex items-center gap-2" onClick={() => pick(root.current)}>
                      <Upload size={15} /><span>Upload a file</span>
                    </button>
                    <button className="ws-btn !h-10 !px-4 !rounded-xl font-medium" onClick={() => { setNewKind('xlsx'); setDialog('new') }}>
                      <Plus size={15} /><span>Create a new file</span>
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
                  {docCaps.map((c) => (
                    <button key={c.title} type="button" onClick={c.fn} className="studio-card p-4 text-left flex flex-col gap-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className={`w-8 h-8 rounded-lg grid place-items-center ${c.tint}`}>
                          <c.icon size={16} strokeWidth={1.75} />
                        </span>
                        <CapTag k={c.key} />
                      </div>
                      <div>
                        <div className="text-[14px] font-semibold text-[var(--text-1)]">{c.title}</div>
                        <div className="text-[12.5px] text-[var(--text-3)] mt-0.5 leading-snug">{c.desc}</div>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : cur.error ? (
            <Empty icon={AlertTriangle} title="This file could not be read" text={cur.error} />
          ) : (
            <div className="flex-1 min-h-0 flex flex-col">
              <div className="studio-bar shrink-0 flex items-center gap-2 px-4 h-10 text-[12px] text-[var(--text-3)]">
                <span>{bytes(cur.size)}</span>
                {cur.pages ? <span>· {cur.pages} {cur.ext === '.pptx' ? 'slides' : cur.ext === '.xlsx' ? 'sheets' : 'pages'}</span> : null}
                <span>· {cur.words} words</span>
                {!cur.has_text && <span className="text-amber-500">· no text layer (scanned?)</span>}
                <span className="ml-auto flex gap-1.5">
                  {cur.ext === '.pdf' && <button className={`ws-chip ${view === 'preview' ? '!border-[var(--accent)] font-semibold' : ''}`} onClick={() => setView('preview')}>Preview</button>}
                  <button className={`ws-chip ${view === 'text' ? '!border-[var(--accent)] font-semibold' : ''}`} onClick={() => setView('text')}>Text</button>
                  <a className="ws-chip" href={mediaUrl(`/api/ws/files/${cur.id}/raw`)} target="_blank" rel="noreferrer"><ExternalLink size={12} />Open</a>
                </span>
              </div>
              {view === 'preview' && cur.ext === '.pdf' ? (
                <iframe title={cur.name} src={mediaUrl(`/api/ws/files/${cur.id}/raw`)} className="flex-1 w-full bg-white" />
              ) : (
                <div className="studio-canvas flex-1 min-h-0 overflow-y-auto scroll-thin p-4 sm:p-6">
                  {hits && (
                    <div className="studio-card max-w-[820px] mx-auto mb-4 p-3.5">
                      <div className="text-[12px] text-[var(--text-3)] mb-2">
                        {hits.length} match{hits.length === 1 ? '' : 'es'} for &ldquo;{q}&rdquo;{' '}
                        <button className="ml-2 underline hover:text-[var(--text-1)]" onClick={() => setHits(null)}>clear</button>
                      </div>
                      {hits.slice(0, 50).map((h, i) => (
                        <div key={i} className="bn text-[13px] text-[var(--text-2)] py-0.5"><span className="text-[var(--text-3)] mr-2">p.{h.page}</span>…{h.text}…</div>
                      ))}
                    </div>
                  )}
                  {(cur.pages_text || []).map((t, i) => (
                    <section key={i} className="studio-paper max-w-[820px] mx-auto mb-4 rounded-xl p-5 sm:p-7">
                      {(cur.pages_text!.length > 1) && <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-3)] mb-2">{cur.ext === '.pptx' ? 'Slide' : cur.ext === '.xlsx' ? 'Sheet' : 'Page'} {i + 1}</div>}
                      <pre className="bn whitespace-pre-wrap break-words font-sans text-[14px] leading-relaxed">{t || '(no text on this page)'}</pre>
                    </section>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
      {(dialog === 'new' || dialog === 'edit') && <OfficeDialog mode={dialog} defaultKind={newKind} file={cur} onClose={() => setDialog(null)} onDone={done} />}
      {dialog === 'ask' && <AskAllDialog onAdded={load} onClose={() => setDialog(null)} onOpen={(id) => { setDialog(null); open(id) }} />}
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
  const canRun = useWs((s) => s.info?.capabilities?.['code.run'] === 'available')
  const [ran, setRan] = useState<{ path: string; ok: boolean; code: number | null; out: string; stopped: string; tries?: { ok: boolean; why: string }[]; made?: Record<string, string> } | null>(null)
  const [running, setRunning] = useState<'' | 'run' | 'fix'>('')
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
  const runCode = async (fix = false) => {
    if (!tab || running) return
    const path = tab.path
    setRunning(fix ? 'fix' : 'run')
    try {
      const r = await post('/api/ws/code/run', { path, text: tab.text, fix, model: useWs.getState().model })
      setRan({ path, ...r })
      if (fix && r.ok && r.changed) { setTabs((ts) => ts.map((t) => (t.path === path ? { ...t, text: r.text } : t))); toast('It works now. The corrected code is in the editor; nothing is saved until you press Save.') }
    } catch (e: any) { toast(String(e.message || e), false) }
    setRunning('')
  }
  setCtx(() => (tab ? { context: `Project: ${root}\nFile: ${tab.path}\n\n${tab.text.slice(0, 22000)}${ran?.path === tab.path ? `\n\nLast run (${ran.ok ? 'worked' : 'failed'}):\n${ran.stopped}\n${ran.out.slice(-3000)}` : ''}` } : { context: tree ? `Project: ${root}\nTop-level: ${(tree.children || []).map((c) => c.name).join(', ')}` : '' }))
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
      <aside className="studio-side hidden md:flex w-[260px] shrink-0 border-r flex-col min-h-0">
        <div className="p-2.5 border-b border-[var(--border-1)] space-y-1.5">
          <div className="flex gap-1.5"><input value={root} onChange={(e) => setRoot(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && openFolder()} placeholder="C:\path\to\project" className="studio-input flex-1 min-w-0 h-8 px-2.5 text-[12.5px]" aria-label="Project folder" />
            <button className="ws-icon" title="Open folder" onClick={() => openFolder()}><FolderOpen size={15} /></button></div>
          {err && <p className="text-[11.5px] text-rose-400">{err}</p>}
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto p-1.5 text-[12.5px]">
          {tree ? <TreeView nodes={tree.children || []} open={openFile} cur={cur} /> : <p className="text-[var(--text-3)] p-2 text-[12px]">Type a project folder path and press Enter.</p>}
        </div>
        <div className="border-t border-[var(--border-1)] p-2">
          <button className="ws-chip w-full justify-center" onClick={async () => setCks(cks ? null : (await api('/api/ws/code/checkpoints')).checkpoints)}><RotateCcw size={12} />Checkpoints</button>
          {cks && <div className="mt-1.5 max-h-40 overflow-y-auto">{!cks.length && <p className="text-[11px] text-[var(--text-3)]">No checkpoints yet.</p>}
            {cks.map((c) => <button key={c.id} className="w-full text-left text-[11px] text-[var(--text-3)] hover:text-[var(--text-1)] py-0.5 truncate" title={`Restore ${c.path} as saved before ${c.when}`}
              onClick={async () => { if (confirm(`Restore ${c.path} to the version from ${c.when}? The current version gets its own checkpoint first.`)) { await post('/api/ws/code/restore', { id: c.id }); toast('Restored'); close(c.path); openFile(c.path) } }}>{c.when.slice(9, 15).replace(/(\d\d)(\d\d)(\d\d)/, '$1:$2')} · {c.path.split(/[\\/]/).pop()}</button>)}</div>}
        </div>
      </aside>
      <div className="flex-1 min-w-0 flex flex-col">
        {!standalone && <div className="studio-bar md:hidden p-2 flex gap-1.5"><input value={root} onChange={(e) => setRoot(e.target.value)} placeholder="Project folder" className="studio-input flex-1 h-8 px-2.5 text-[13px]" /><button className="ws-btn" onClick={() => openFolder()}>Open</button></div>}
        {tabs.length > 0 && <div className="studio-bar shrink-0 flex overflow-x-auto no-scrollbar !min-h-9 !py-0 !px-0">
          {tabs.map((t) => <div key={t.path} className={`flex items-center gap-1.5 h-9 pl-3 pr-1 text-[12.5px] border-r border-[var(--border-1)] cursor-pointer whitespace-nowrap ${t.path === cur ? 'bg-[var(--surface-2)] text-[var(--text-1)] font-medium' : 'text-[var(--text-3)]'}`} onClick={() => setCur(t.path)} title={t.path}>
            {t.path.split(/[\\/]/).pop()}{!standalone && t.text !== t.saved && <span className="w-1.5 h-1.5 rounded-full bg-amber-400" title="Unsaved" />}
            {!standalone && <button className="ws-icon !w-6 !h-6" onClick={(e) => { e.stopPropagation(); close(t.path) }} aria-label="Close tab"><X size={12} /></button>}</div>)}
        </div>}
        {tab && <Bar>
          {!standalone && <><button className="ws-btn" onClick={save} disabled={tab.text === tab.saved}><Save size={14} />Save</button>
            {canRun && /\.py$/i.test(tab.path) && <button className="ws-btn" disabled={!!running} title="Run this file in a locked room: no internet, no access to your files" onClick={() => runCode()}>{running === 'run' ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}Run safely</button>}<span className="ws-sep" /></>}
          {actions.map(([l, p]) => <button key={l} className="ws-chip" onClick={() => send(p)}>{l}</button>)}
          <span className="ml-auto text-[11px] text-[var(--text-3)]">{lines} lines</span>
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
        {tab && ran?.path === tab.path && <div className="shrink-0 border-t border-[var(--border-1)] bg-[var(--surface-1)]" role="region" aria-label="Result of the run">
          <div className="flex flex-wrap items-center gap-2 px-3 py-1.5 text-[12.5px]">
            <span className={ran.ok ? 'text-emerald-500 font-medium' : 'text-rose-500 font-medium'}>{ran.ok ? 'It worked' : ran.stopped || `It failed (exit code ${ran.code})`}</span>
            {!!ran.tries && ran.tries.length > 1 && <span className="text-[var(--text-3)]">{ran.tries.length} tries</span>}
            {!ran.ok && <button className="ws-chip" disabled={!!running} title="The AI corrects the code and runs it again, at most 5 times" onClick={() => runCode(true)}>{running === 'fix' ? <Loader2 size={12} className="animate-spin" /> : <Sparkles size={12} />}{running === 'fix' ? 'Correcting and running…' : 'Fix and run again'}</button>}
            <button className="ws-icon !w-7 !h-7 ml-auto" aria-label="Close the result" onClick={() => setRan(null)}><X size={13} /></button>
          </div>
          <pre className="m-0 px-3 pb-2.5 max-h-52 overflow-auto font-mono text-[12.5px] leading-[1.5] whitespace-pre-wrap break-words text-[var(--text-1)]">{ran.out.trim() || '(it printed nothing)'}{Object.entries(ran.made || {}).map(([n, x]) => `\n\n[${n}]\n${x.slice(0, 2000)}`).join('')}</pre>
        </div>}
        <div className="studio-bar shrink-0 px-3 py-1.5 text-[11.5px] text-[var(--text-3)] flex items-center gap-2 !border-b-0 border-t border-[var(--border-1)]">
          <Lock size={12} />{canRun ? 'Python runs in a locked room: no internet, no access to your files, at most 20 seconds.' : <>Running code: <CapTag k="code.run" /></>}
        </div>
      </div>
    </div>
  )
}
function TreeView({ nodes, open, cur, depth = 0 }: { nodes: Node[]; open: (p: string) => void; cur: string; depth?: number }) {
  const [exp, setExp] = useState<Record<string, boolean>>({})
  return <>{nodes.map((n) => (
    <div key={n.path}>
      <button className={`w-full flex items-center gap-1.5 py-[3px] pr-2 rounded text-left truncate ${n.path === cur ? 'bg-[var(--accent-soft)] text-[var(--text-1)] font-medium' : 'text-[var(--text-2)] hover:bg-[var(--surface-2)]'}`} style={{ paddingLeft: 6 + depth * 12 }}
        onClick={() => (n.dir ? setExp({ ...exp, [n.path]: !exp[n.path] }) : open(n.path))} title={n.path}>
        {n.dir ? <Folder size={13} className="text-[var(--accent-hi)] shrink-0" /> : <FileText size={13} className="text-[var(--text-3)] shrink-0" />}<span className="truncate">{n.name}</span>
      </button>
      {n.dir && exp[n.path] && (n.children ? <TreeView nodes={n.children} open={open} cur={cur} depth={depth + 1} /> : <div className="text-[11px] text-[var(--text-3)]" style={{ paddingLeft: 18 + depth * 12 }}>Open this folder as the project to see deeper files</div>)}
    </div>
  ))}</>
}

// ── 4. Research Studio ──────────────────────────────────────────────────────────────────────
type Src = { n: number; title: string; url: string; source: string; date: string; snippet: string; type: string; cited?: boolean }
const rs: { id: string | null; question: string; html: string; sources: Src[] } = { id: null, question: '', html: '', sources: [] }

function ResearchStudio({ setCtx, setApply }: EnvProps) {
  const [docs, setDocs] = useState<Doc[]>([])
  const [reportSearch, setReportSearch] = useState('')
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
  useEffect(() => { list(); if (rep.current) rep.current.innerHTML = safeDoc(rs.html) }, [])
  useEffect(() => { if (!busy) return; const i = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(i) }, [busy])
  setCtx(() => ({ context: `Research question: ${rs.question}\n\nReport:\n${rs.html}\n\nSources:\n${rs.sources.map((s) => `[${s.n}] ${s.title} ${s.url} ${s.date}`).join('\n')}` }))
  useEffect(() => { setApply([{ label: 'Add to report', run: (t) => { if (rep.current) { rep.current.insertAdjacentHTML('beforeend', cleanHtml(t)); rs.html = rep.current.innerHTML } } }]) }, [])
  const run = async (qOverride?: string) => {
    const qText = (qOverride ?? question).trim()
    if (!qText || busy) return
    if (qOverride) setQuestion(qText)
    setBusy(true); setErr(''); setT0(Date.now())
    try {
      const r = await post('/api/ws/research', { question: qText, depth, model })
      Object.assign(rs, { id: null, question: qText, html: r.html, sources: r.sources })
      if (rep.current) rep.current.innerHTML = safeDoc(r.html)
      setSources(r.sources); setHasReport(true)
    } catch (e: any) { setErr(String(e.message || e)) }
    setBusy(false)
  }
  const resetResearch = () => {
    Object.assign(rs, { id: null, question: '', html: '', sources: [] })
    setQuestion(''); setSources([]); setHasReport(false); setErr('')
    if (rep.current) rep.current.innerHTML = ''
  }
  const save = async () => {
    const d = await post('/api/ws/docs', { id: rs.id, kind: 'research', title: rs.question || 'Research', html: rep.current?.innerHTML || '', extra: { sources: rs.sources } })
    rs.id = d.id; list(); toast('Report saved')
  }
  const openDoc = async (d: Doc) => {
    const f = await api(`/api/ws/docs/${d.id}`)
    Object.assign(rs, { id: f.id, question: f.title, html: f.html, sources: f.extra?.sources || [] })
    setQuestion(f.title); setSources(rs.sources); setHasReport(true); if (rep.current) rep.current.innerHTML = safeDoc(f.html)
  }
  // titles and links come from web pages: never let them add HTML or a script link to the report
  const safeHtml = (v: unknown) => String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;')
  const safeUrl = (v: unknown) => (/^https?:\/\//i.test(String(v ?? '')) ? safeHtml(v) : '#')
  const fullHtml = () => (rep.current?.innerHTML || '') + (sources.length ? '<h2>Sources</h2><ol>' + sources.map((s) => `<li id="src-${safeHtml(s.n)}">${safeHtml(s.title)} — ${safeHtml(s.source)}${s.date ? ', ' + safeHtml(s.date) : ''}. <a href="${safeUrl(s.url)}">${safeHtml(s.url)}</a></li>`).join('') + '</ol>' : '')
  const filteredReports = docs.filter((d) => !reportSearch.trim() || d.title.toLowerCase().includes(reportSearch.trim().toLowerCase()))

  const examples = [
    { badge: 'Comparison', pill: 'bg-blue-500/12 text-blue-500', q: 'Compare the top 3 budget laptops for students in 2026' },
    { badge: 'Live News', pill: 'bg-rose-500/12 text-rose-500', q: 'Latest news on global AI breakthroughs this week' },
    { badge: 'Explainer', pill: 'bg-emerald-500/12 text-emerald-500', q: 'How does solar net metering work?' },
  ]

  return (
    <div className="flex-1 min-h-0 flex">
      <Side
        title="Research"
        search={reportSearch}
        onSearch={setReportSearch}
        searchPlaceholder="Search reports…"
        primaryAction={{ label: 'New Research', icon: Sparkles, onClick: resetResearch }}
        action={<button className="ws-icon" title="New research" onClick={resetResearch}><Plus size={15} /></button>}
      >
        {!filteredReports.length && <p className="text-[12px] text-[var(--text-3)] px-2.5 py-2">Saved reports appear here.</p>}
        {filteredReports.map((d) => (
          <Row
            key={d.id}
            active={rs.id === d.id}
            icon={Globe}
            title={d.title}
            sub={ago(d.updated)}
            onClick={() => openDoc(d)}
            onDelete={async () => { if (confirm('Delete this report?')) { await api(`/api/ws/docs/${d.id}`, { method: 'DELETE' }); list() } }}
          />
        ))}
      </Side>

      <div className="flex-1 min-w-0 flex flex-col">
        {hasReport || busy || err ? (
          <>
            <div className="studio-bar shrink-0 p-3">
              <div className="flex gap-2 max-w-[900px] mx-auto">
                <input dir="auto" value={question} onChange={(e) => setQuestion(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && run()} placeholder="What do you want to research?" className="bn studio-input flex-1 h-10 px-3 text-[14px]" />
                <select value={depth} onChange={(e) => setDepth(e.target.value)} className="studio-input h-10 px-2.5 text-[13px] w-28" aria-label="Depth">
                  <option value="standard">Standard</option><option value="deep">Deep</option>
                </select>
                <button className="studio-primary-btn h-10 px-4 rounded-xl text-[13.5px] font-medium flex items-center gap-1.5" onClick={() => run()} disabled={busy || !question.trim()}>
                  {busy ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}<span>Research</span>
                </button>
              </div>
              <div className="max-w-[900px] mx-auto mt-1.5 flex items-center gap-2 text-[11.5px] text-[var(--text-3)]">
                <span>Searches the web, reads live pages, and writes a cited report.</span><CapTag k="research.search" />
                {hasReport && <span className="ml-auto flex gap-1.5"><button className="ws-chip" onClick={save}><Save size={12} />Save</button><ExportMenu title={rs.question || 'Research'} html={fullHtml} /></span>}
              </div>
            </div>

            <div className="flex-1 min-h-0 flex flex-col xl:flex-row">
              <div className="studio-canvas flex-1 min-h-0 overflow-y-auto scroll-thin p-4 sm:p-6">
                {busy && <div className="max-w-[820px] mx-auto text-[13px] text-[var(--text-2)] flex items-center gap-2 mb-3"><Loader2 size={14} className="animate-spin text-[var(--accent-hi)]" />Searching, reading sources and writing · {Math.round((Date.now() - t0) / 1000)}s</div>}
                {err && <div className="max-w-[820px] mx-auto mb-3 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-400 text-[13px] p-3.5">{err}</div>}
                <div ref={rep} contentEditable={hasReport} suppressContentEditableWarning onInput={() => { rs.html = rep.current?.innerHTML || '' }}
                  onClick={(e) => { const a = (e.target as HTMLElement).closest('a.cite'); if (a) { e.preventDefault(); document.getElementById(a.getAttribute('href')!.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'center' }) } }}
                  className={`ws-doc bn max-w-[820px] mx-auto outline-none text-[15px] leading-[1.75] ${hasReport ? 'studio-paper rounded-2xl p-6 sm:p-9' : ''}`} />
              </div>
              {sources.length > 0 && (
                <div className="studio-side xl:w-[320px] shrink-0 max-h-[40%] xl:max-h-none overflow-y-auto scroll-thin border-t xl:border-t-0 xl:border-l p-2.5">
                  <div className="text-[11.5px] font-semibold uppercase tracking-wider text-[var(--text-3)] px-2 py-1.5">Sources ({sources.length})</div>
                  {sources.map((s) => (
                    <a key={s.n} id={`src-${s.n}`} href={s.url} target="_blank" rel="noopener noreferrer" className="block rounded-xl px-2.5 py-2 hover:bg-[var(--surface-2)] scroll-mt-4">
                      <div className="flex items-start gap-2">
                        <span className={`text-[11px] mt-0.5 font-mono ${s.cited ? 'text-[var(--accent-hi)]' : 'text-[var(--text-4)]'}`}>[{s.n}]</span>
                        <div className="min-w-0 flex-1">
                          <div className="bn text-[13px] font-medium text-[var(--text-1)] line-clamp-2">{s.title}</div>
                          <div className="text-[11px] text-[var(--text-3)] truncate">{s.source}{s.date ? ` · ${s.date}` : ''}{s.cited ? '' : ' · not cited'}</div>
                        </div>
                        <ExternalLink size={12} className="text-[var(--text-3)] shrink-0 mt-1" />
                      </div>
                    </a>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="studio-canvas flex-1 min-h-0 overflow-y-auto scroll-thin p-4 sm:p-8 flex flex-col items-center justify-center">
            <div className="w-full max-w-[740px] flex flex-col items-center text-center">
              <div className="w-14 h-14 rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-hi)] grid place-items-center mb-4">
                <Globe size={26} strokeWidth={1.75} />
              </div>
              <h2 className="text-[22px] sm:text-[25px] font-semibold tracking-tight text-[var(--text-1)]">Start a research question</h2>
              <p className="mt-2 text-[13.5px] text-[var(--text-3)] max-w-md leading-relaxed">
                Searches the web, reads live pages, and writes a structured report that cites only real sources.
              </p>

              {/* Elevated centered search box */}
              <div className="studio-paper w-full rounded-2xl p-3 sm:p-4 mt-6 text-left">
                <div className="flex items-center gap-2.5 px-2 pb-2.5 border-b border-[var(--border-1)]">
                  <Search size={18} className="text-[var(--text-3)] shrink-0" />
                  <input
                    dir="auto"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && run()}
                    placeholder="What do you want to research?"
                    className="bn flex-1 min-w-0 bg-transparent outline-none text-[16px] text-[var(--text-1)] placeholder:text-[var(--text-3)]"
                  />
                </div>
                <div className="pt-2.5 flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2 text-[12px] text-[var(--text-3)]">
                    <CapTag k="research.search" />
                    <span>Cites verified live pages</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <select value={depth} onChange={(e) => setDepth(e.target.value)} className="studio-input h-9 px-2.5 text-[13px]" aria-label="Depth">
                      <option value="standard">Standard</option>
                      <option value="deep">Deep</option>
                    </select>
                    <button className="studio-primary-btn h-9 px-4 rounded-xl text-[13.5px] font-medium flex items-center gap-1.5" onClick={() => run()} disabled={busy || !question.trim()}>
                      <Search size={14} /><span>Research</span>
                    </button>
                  </div>
                </div>
              </div>

              {/* 3 Example prompt cards */}
              <div className="w-full grid grid-cols-1 sm:grid-cols-3 gap-3 mt-5 text-left">
                {examples.map((ex) => (
                  <button
                    key={ex.badge}
                    type="button"
                    onClick={() => run(ex.q)}
                    className="studio-card p-3.5 flex flex-col justify-between gap-3"
                  >
                    <div>
                      <span className={`inline-block px-2 py-0.5 rounded-full text-[11px] font-medium ${ex.pill}`}>{ex.badge}</span>
                      <div className="text-[13.5px] font-semibold text-[var(--text-1)] mt-2 leading-snug">{ex.q}</div>
                    </div>
                    <span className="inline-flex items-center gap-1 text-[12px] text-[var(--text-3)]">
                      <span>Try asking</span>
                      <ArrowUpRight size={12} />
                    </span>
                  </button>
                ))}
              </div>

              <div className="mt-6 flex flex-wrap justify-center gap-4 text-[12px] text-[var(--text-3)]">
                <span>Real-time Web Search</span>
                <span>·</span>
                <span>Verified Citations Only</span>
                <span>·</span>
                <span>Structured Reports</span>
              </div>
              <div ref={rep} className="hidden" />
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

// ── 5. App Launcher (admin, this PC) ────────────────────────────────────────────────────────
type App = { name: string; category: string; icon: string; path: string }
function AppLauncher({ setCtx, setApply }: EnvProps) {
  const [apps, setApps] = useState<App[] | null>(null)
  const [q, setQ] = useState('')
  const [favs, setFavs] = useState<string[]>(() => { try { return JSON.parse(localStorage.getItem('ws.fav.apps') || '[]') } catch { return [] } })
  const [err, setErr] = useState('')
  const load = () => api('/api/ws/apps').then((r) => setApps(r.apps)).catch((e) => setErr(String(e.message || e)))
  useEffect(() => { load() }, [])
  useEffect(() => { setApply([]) }, [])
  setCtx(() => ({ context: apps ? `Installed Windows apps (${apps.length}):\n` + apps.slice(0, 120).map((a) => `${a.name} (${a.category})`).join(', ') : '' }))
  const launch = async (a: App) => {
    try { await post('/api/ws/apps/launch', { path: a.path, name: a.name }); toast(`Opening ${a.name}`) }
    catch (e: any) { toast(String(e.message || e), false) }
  }
  const fav = (name: string, e: React.MouseEvent) => {
    e.stopPropagation()
    const next = favs.includes(name) ? favs.filter((x) => x !== name) : [name, ...favs].slice(0, 12)
    setFavs(next); localStorage.setItem('ws.fav.apps', JSON.stringify(next))
  }
  const shown = (apps || []).filter((a) => !q.trim() || a.name.toLowerCase().includes(q.toLowerCase()) || a.category.toLowerCase().includes(q.toLowerCase()))
  const cats = [...new Set(shown.map((a) => a.category))]
  const pinned = shown.filter((a) => favs.includes(a.name))
  const Grid = ({ items }: { items: App[] }) => (
    <div className="ws-grid">
      {items.map((a) => (
        <button key={a.path} onClick={() => launch(a)} title={`${a.name}\n${a.path}`}
          className="studio-card group relative flex flex-col items-center gap-1.5 p-2.5 text-center">
          <span className={`absolute top-1.5 right-1.5 opacity-0 group-hover:opacity-100 ${favs.includes(a.name) ? '!opacity-100 text-amber-400' : 'text-[var(--text-3)]'}`}
            onClick={(e) => fav(a.name, e)} title="Pin"><Star size={11} fill={favs.includes(a.name) ? 'currentColor' : 'none'} /></span>
          {a.icon ? <img src={mediaUrl(a.icon)} alt="" className="w-9 h-9 object-contain" loading="lazy" />
            : <span className="w-9 h-9 rounded-lg bg-[var(--accent-soft)] grid place-items-center text-sm font-semibold text-[var(--accent-hi)]">{a.name[0]}</span>}
          <span className="text-[11.5px] leading-tight line-clamp-2">{a.name}</span>
        </button>
      ))}
    </div>
  )
  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <Bar>
        <div className="studio-input flex items-center h-9 px-3 gap-2 flex-1 max-w-md">
          <Search size={14} className="text-[var(--text-3)]" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search installed apps…" className="bg-transparent outline-none text-[13.5px] w-full" autoFocus />
        </div>
        <span className="text-[12px] text-[var(--text-3)] ml-auto">{apps ? `${apps.length} apps on this PC` : 'Scanning Start Menu…'}</span>
      </Bar>
      <div className="studio-canvas flex-1 min-h-0 overflow-y-auto scroll-thin p-4">
        {err && <p className="text-[13px] text-rose-400 p-2">{err}</p>}
        {apps === null && !err && <div className="flex items-center gap-2 text-[var(--text-3)] p-4"><Loader2 size={15} className="animate-spin" />Reading installed apps…</div>}
        {pinned.length > 0 && <><div className="ws-h">Pinned</div><Grid items={pinned} /></>}
        {cats.map((c) => <div key={c}><div className="ws-h">{c}</div><Grid items={shown.filter((a) => a.category === c)} /></div>)}
        {apps && !shown.length && <Empty icon={AppWindow} title="No matching apps" text="Try another name." />}
      </div>
    </div>
  )
}

// ── 6. Visual Intelligence ──────────────────────────────────────────────────────────────────
let visSel: string[] = []
function VisualStudio({ setCtx, setApply, send }: EnvProps) {
  const { files, load } = useFiles('image')
  const [picSearch, setPicSearch] = useState('')
  const [sel, setSel] = useState<string[]>(visSel)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [busy, setBusy] = useState(false)
  const drag = useRef<{ x: number; y: number } | null>(null)
  const root = useRef<HTMLDivElement>(null)
  const cameraIn = useRef<HTMLInputElement>(null)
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
  const fromClipboardOrCamera = async () => {
    if (navigator.clipboard?.read) {
      try {
        const items = await navigator.clipboard.read()
        for (const item of items) {
          const imgType = item.types.find((t) => t.startsWith('image/'))
          if (imgType) {
            const blob = await item.getType(imgType)
            const file = new File([blob], `clipboard.${imgType.split('/')[1] || 'png'}`, { type: imgType })
            await add([file])
            return
          }
        }
      } catch {}
    }
    cameraIn.current?.click()
  }
  const choose = (id: string, multi: boolean) => setSel(multi ? (sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id].slice(-2)) : [id])
  const quick: [string, string][] = [
    ['Describe', 'Describe this picture in detail.'],
    ['Objects', 'List the objects and people you can see, with where they are.'],
    ['OCR', 'Copy all the text in this picture exactly, keeping lines and layout.'],
    ['Diagram', 'Explain this diagram or chart: what it shows and the key takeaways.'],
    ['Screenshot', 'This is a screenshot. Explain what is on screen and point out any error messages or problems.'],
  ]
  const filteredPics = (files || []).filter((f) => !picSearch.trim() || f.name.toLowerCase().includes(picSearch.trim().toLowerCase()))

  const visCaps = [
    { title: 'Describe Image', desc: 'Detailed scene analysis, captions & descriptions', icon: Camera, tint: 'bg-blue-500/12 text-blue-500', prompt: quick[0][1] },
    { title: 'Identify Objects', desc: 'Detect objects, labels & visual elements', icon: Search, tint: 'bg-purple-500/12 text-purple-500', prompt: quick[1][1] },
    { title: 'Read Text (OCR)', desc: 'Extract text, handwriting & tables from images', icon: ScanText, tint: 'bg-emerald-500/12 text-emerald-500', prompt: quick[2][1] },
    { title: 'Explain Diagram', desc: 'Understand charts, architecture & flow diagrams', icon: Workflow, tint: 'bg-amber-500/12 text-amber-500', prompt: quick[3][1] },
    { title: 'Check Screenshot', desc: 'Review UI/UX, designs, code & bugs in screens', icon: Monitor, tint: 'bg-sky-500/12 text-sky-500', prompt: quick[4][1] },
    { title: 'Compare Images', desc: 'Compare two images side-by-side for differences', icon: GitCompare, tint: 'bg-indigo-500/12 text-indigo-500', prompt: 'Compare the two pictures: what is the same and what is different?' },
  ]

  return (
    <Dropper accept="image/*" onFiles={add}>
      <input
        ref={cameraIn}
        type="file"
        accept="image/*"
        capture="environment"
        hidden
        onChange={(e) => { if (e.target.files?.length) void add([...e.target.files]); e.currentTarget.value = '' }}
      />
      <div ref={root} className="flex-1 min-h-0 flex">
        <Side
          title="Pictures"
          search={picSearch}
          onSearch={setPicSearch}
          searchPlaceholder="Search pictures…"
          primaryAction={{ label: 'Upload Pictures', icon: Plus, onClick: () => pick(root.current) }}
          action={<button className="ws-icon" title="Upload" onClick={() => pick(root.current)}><Upload size={15} /></button>}
        >
          {filteredPics.length === 0 && (
            <p className="text-[12px] text-[var(--text-3)] px-2.5 py-2">Upload or drop pictures. Ctrl+click a second one to compare.</p>
          )}
          <div className="grid grid-cols-2 gap-2 p-0.5">
            {filteredPics.map((f) => (
              <button
                key={f.id}
                onClick={(e) => choose(f.id, e.ctrlKey || e.metaKey)}
                className={`group relative aspect-square rounded-xl overflow-hidden border ${sel.includes(f.id) ? 'border-[var(--accent)] ring-2 ring-[var(--accent-soft)]' : 'border-[var(--border-1)]'}`}
                title={f.name}
              >
                <img src={mediaUrl(`/api/ws/files/${f.id}/raw`)} alt={f.name} className="w-full h-full object-cover" loading="lazy" />
                {sel.indexOf(f.id) >= 0 && sel.length > 1 && <span className="absolute top-1.5 left-1.5 text-[10px] bg-[#2563eb] text-white rounded px-1.5 py-0.5 font-semibold">{sel.indexOf(f.id) + 1}</span>}
                <span
                  className="absolute top-1.5 right-1.5 opacity-0 group-hover:opacity-100 bg-black/70 text-white rounded-md p-1"
                  onClick={async (e) => { e.stopPropagation(); if (confirm(`Remove ${f.name}?`)) { await api(`/api/ws/files/${f.id}`, { method: 'DELETE' }); setSel(sel.filter((x) => x !== f.id)); load() } }}
                >
                  <Trash2 size={11} />
                </span>
              </button>
            ))}
          </div>
        </Side>

        <div className="flex-1 min-w-0 flex flex-col">
          <MobileList>
            <button className="ws-chip" onClick={() => pick(root.current)}><Upload size={12} />Upload</button>
            {(files || []).map((f) => <button key={f.id} onClick={() => choose(f.id, false)} className={`shrink-0 w-10 h-10 rounded-lg overflow-hidden border ${sel.includes(f.id) ? 'border-[var(--accent)]' : 'border-[var(--border-1)]'}`}><img src={mediaUrl(`/api/ws/files/${f.id}/raw`)} className="w-full h-full object-cover" alt="" /></button>)}
          </MobileList>

          <Bar>
            {quick.map(([l, p]) => <button key={l} className="ws-chip" disabled={!cur} onClick={() => send(p)}>{l}</button>)}
            <button className="ws-chip" disabled={sel.length < 2} title="Ctrl+click a second picture first" onClick={() => send('Compare the two pictures: what is the same and what is different?')}>Compare 2</button>
            <span className="ml-auto flex items-center gap-1 rounded-lg border border-[var(--border-1)] bg-[var(--surface-2)] px-1 py-0.5">
              <button className="ws-icon !w-7 !h-7" onClick={() => setZoom((z) => Math.max(0.25, z / 1.25))} aria-label="Zoom out"><ZoomOut size={14} /></button>
              <span className="text-[11.5px] font-medium text-[var(--text-2)] w-11 text-center">{Math.round(zoom * 100)}%</span>
              <button className="ws-icon !w-7 !h-7" onClick={() => setZoom((z) => Math.min(8, z * 1.25))} aria-label="Zoom in"><ZoomIn size={14} /></button>
              <button className="ws-icon !w-7 !h-7" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }) }} aria-label="Fit"><Maximize size={13} /></button>
            </span>
          </Bar>

          {noVision && <div className="shrink-0 px-4 py-2 text-[12px] bg-amber-500/10 text-amber-500 border-b border-amber-500/20">The selected model ({m!.label}) cannot see pictures. Choose Auto or a model marked &ldquo;vision&rdquo; in the assistant panel.</div>}

          {!cur ? (
            <div className="studio-canvas flex-1 min-h-0 overflow-y-auto scroll-thin p-4 sm:p-8">
              <div className="max-w-[780px] mx-auto space-y-6">
                <div className="studio-dropzone px-6 py-10 text-center">
                  <div className="flex justify-center flex-wrap gap-1.5 mb-5">
                    {['Photo', 'Screenshot', 'Diagram', 'OCR', 'Compare'].map((tag) => (
                      <span key={tag} className="px-2.5 py-0.5 rounded-full text-[11px] font-medium border border-[var(--border-1)] bg-[var(--surface-2)] text-[var(--text-2)]">
                        {tag}
                      </span>
                    ))}
                  </div>
                  <div className="w-12 h-12 mx-auto rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-hi)] grid place-items-center mb-3.5">
                    <ImageIcon size={22} strokeWidth={1.75} />
                  </div>
                  <h2 className="text-[20px] font-semibold text-[var(--text-1)]">Add a picture</h2>
                  <p className="mt-2 text-[13.5px] text-[var(--text-3)] max-w-md mx-auto leading-relaxed">
                    Upload or drop a photo, screenshot, or diagram, then ask about it. Pictures are analyzed by a vision model; your originals are never changed.
                  </p>
                  <div className="mt-6 flex flex-wrap justify-center gap-2.5">
                    <button className="studio-primary-btn h-10 px-4 rounded-xl text-[13.5px] font-medium flex items-center gap-2" onClick={() => pick(root.current)}>
                      {busy ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}
                      <span>Upload pictures</span>
                    </button>
                    <button className="ws-btn !h-10 !px-4 !rounded-xl font-medium" onClick={fromClipboardOrCamera}>
                      <Clipboard size={15} /><span>From camera / clipboard</span>
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
                  {visCaps.map((c) => (
                    <button
                      key={c.title}
                      type="button"
                      onClick={() => (cur ? send(c.prompt) : pick(root.current))}
                      className="studio-card p-4 text-left flex flex-col gap-2.5"
                    >
                      <span className={`w-8 h-8 rounded-lg grid place-items-center ${c.tint}`}>
                        <c.icon size={16} strokeWidth={1.75} />
                      </span>
                      <div>
                        <div className="text-[14px] font-semibold text-[var(--text-1)]">{c.title}</div>
                        <div className="text-[12.5px] text-[var(--text-3)] mt-0.5 leading-snug">{c.desc}</div>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="flex-1 min-h-0 relative overflow-hidden bg-[#07090d] cursor-grab active:cursor-grabbing select-none"
              onWheel={(e) => setZoom((z) => Math.min(8, Math.max(0.25, z * (e.deltaY < 0 ? 1.1 : 0.9))))}
              onPointerDown={(e) => { drag.current = { x: e.clientX - pan.x, y: e.clientY - pan.y }; (e.target as HTMLElement).setPointerCapture?.(e.pointerId) }}
              onPointerMove={(e) => drag.current && setPan({ x: e.clientX - drag.current.x, y: e.clientY - drag.current.y })}
              onPointerUp={() => { drag.current = null }}>
              <div className="absolute inset-0 grid place-items-center" style={{ transform: `translate(${pan.x}px,${pan.y}px) scale(${zoom})` }}>
                <img src={mediaUrl(`/api/ws/files/${cur.id}/raw`)} alt={cur.name} draggable={false} className="max-w-full max-h-full object-contain" />
              </div>
              <div className="absolute left-3 bottom-3 text-[11.5px] text-slate-200 bg-black/65 rounded-lg px-2.5 py-1">{cur.name} · {cur.width}×{cur.height} · {cur.format} · {bytes(cur.size)}</div>
            </div>
          )}
        </div>
      </div>
    </Dropper>
  )
}
