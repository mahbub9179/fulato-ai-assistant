import { HomeButton } from './HomeButton'
import { AnimatePresence, motion } from 'framer-motion'
import { AppWindow, LayoutGrid, ShieldCheck, AlarmClock, ArrowRight, Bot, Brain, Check, CheckCircle2, ChevronRight, Copy, Cpu, Download, ExternalLink, FolderOpen, Globe, HardDrive, Heart, Infinity as InfinityIcon, Info, Languages, Lock, LogOut, Mic, Monitor, Moon, Palette, Pencil, Shield, Sun, RotateCcw, GitBranch, Keyboard, KeyRound, Loader2, Plug, Plus, Radio, RefreshCw, Camera, Save, Search, Settings2, Smartphone, Sparkles, Terminal, Trash2, Upload, User, Volume2, VolumeX, Wifi, X, Zap } from 'lucide-react'
import QRCode from 'qrcode'
import { useEffect, useRef, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { PrivacyTab } from './Privacy'
import { api, clearTlsPin, isNative, isStandaloneConn, myPhotoUrl, post, signOut, startWake, toast, useStore, Wake, wakeWanted } from './api'
import { askSignOut } from './ConfirmDialog'
import { openTranslate } from './overlays'
import { useMedia } from './hooks'
import { applyThemeAnimated, getGlass, getTheme, setGlass, ThemeMode } from './theme'
import { playClickSound, playToggleSound } from './sounds'
import { APP_VERSION, applyPcUpdate, checkAppUpdate, installedApp, isNewerVersion, NEEDS_APK, UpdateInfo } from './updater'
import LocalModelsPanel from './LocalModelsPanel'
import AppsPanel from './AppsPanel'
import { ProviderLogo } from './ProviderLogos'
import { getPilotWakeName, setPilotWakeName, getPilotModel, setPilotModel } from './FlowerPilot'
import { exportSyncEnvelope, importSyncEnvelope } from './sync'
import { forgetPc, pcLink, setPcSync, syncWithPc } from './pcsync'
import { sendRemoteCommand } from './remoteClient'
import { PluginsPanel } from './PluginsPanel'
import { PluginLogo } from './PluginLogos'

type ApiModel = { value: string; label: string; group: string }
type S = {
  name: string; pc_access: boolean; pc_access_locked: boolean; call_names: string[]; allow_commands: boolean; companion: boolean; companion_minutes: number; interrupt?: boolean; anywhere?: boolean; screen_helper: boolean; screen_minutes: number; user_title: string; reply_language?: string; mode: string; lan: boolean
  llm: string; en_voice: string; voice_rate: number; voice_gain: number; premium_voice: boolean; mic_on: boolean
  online: { llm?: string; voices?: boolean; bn_voice?: string; en_voice?: string }
  choices: { en_voices: string[]; online_voices: { bn: string[]; en: string[] }; models: string[]; api_models: ApiModel[] }
}

const REPLY_LANGUAGES: [string, string][] = [
  ['auto', 'Auto (match my language)'],
  ['English', 'English'],
  ['Bengali', 'Bengali (বাংলা)'],
  ['Arabic', 'Arabic (العربية)'],
  ['Hindi', 'Hindi (हिन्दी)'],
  ['Urdu', 'Urdu (اردو)'],
  ['Spanish', 'Spanish (Español)'],
  ['French', 'French (Français)'],
  ['German', 'German (Deutsch)'],
  ['Portuguese', 'Portuguese (Português)'],
  ['Chinese', 'Chinese (中文)'],
  ['Japanese', 'Japanese (日本語)'],
  ['Korean', 'Korean (한국어)'],
  ['Turkish', 'Turkish (Türkçe)'],
  ['Indonesian', 'Indonesian (Bahasa Indonesia)'],
  ['Russian', 'Russian (Русский)'],
  ['Italian', 'Italian (Italiano)'],
  ['Vietnamese', 'Vietnamese (Tiếng Việt)'],
  ['Thai', 'Thai (ไทย)'],
  ['Malay', 'Malay (Bahasa Melayu)'],
]

function ReplyLanguageCard({ value, onChange, say, onOpenTranslate }: { value: string; onChange: (v: string) => void; say: (t: string) => void; onOpenTranslate: () => void }) {
  const [busy, setBusy] = useState(false)
  const [wake, setWake] = useState(() => getPilotWakeName())
  const [savedWake, setSavedWake] = useState(() => getPilotWakeName())
  const [pilotModel, setPilotModelState] = useState(() => getPilotModel())
  const [apiModels, setApiModels] = useState<ApiModel[]>([])

  useEffect(() => {
    let alive = true
    api<S>('/api/settings')
      .then((res) => {
        if (!alive) return
        const list = (res?.choices?.api_models || []).filter((m) => String(m?.value || '').startsWith('api:'))
        setApiModels(list)
      })
      .catch(() => {})
    return () => { alive = false }
  }, [])

  const pick = async (lang: string) => {
    onChange(lang)
    setBusy(true)
    try {
      await post('/api/settings', { reply_language: lang })
      say(lang === 'auto' ? 'Reply language: Auto' : `Reply language: ${lang}`)
    } catch (e: any) {
      say(String(e?.message || e))
    } finally {
      setBusy(false)
    }
  }
  const groupedApiModels = apiModels.reduce<Record<string, ApiModel[]>>((acc, m) => {
    const g = m.group || 'Connected APIs'
    if (!acc[g]) acc[g] = []
    acc[g].push(m)
    return acc
  }, {})
  return (
    <Section
      icon={Languages}
      title="Language & Screen Pilot"
      subtitle="Control reply language, voice pilot model, and wake phrase."
    >
      <div className="stg-card p-4 space-y-3.5">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Row label="Always reply in" hint="Auto matches the language you use, or lock one language.">
            <select className="field" value={value || 'auto'} disabled={busy} onChange={(e) => pick(e.target.value)}>
              {REPLY_LANGUAGES.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
            </select>
          </Row>
          <Row label="Screen Pilot AI" hint="Uses any Free or Paid key from API Keys. Auto picks the fastest.">
            <select
              className="field"
              value={pilotModel}
              onChange={(e) => {
                const next = setPilotModel(e.target.value)
                setPilotModelState(next)
                say(next === 'auto' ? 'Screen Pilot AI: Auto (Fastest connected API)' : 'Screen Pilot AI model updated')
              }}
            >
              <option value="auto">Auto (Fastest connected API)</option>
              {Object.entries(groupedApiModels).map(([group, items]) => (
                <optgroup key={group} label={group}>
                  {items.map((m) => (
                    <option key={m.value} value={m.value}>{m.label}</option>
                  ))}
                </optgroup>
              ))}
            </select>
          </Row>
        </div>
        <div className="pt-3 border-t border-[var(--border-1)] space-y-3">
          <Row label="Screen Pilot wake name" hint="Say this name before a command in Screen Pilot (leave blank to listen to all speech).">
            <div className="flex items-center gap-2">
              <input
                className="field flex-1 min-w-0"
                maxLength={32}
                placeholder="e.g. FULATO, Nova, Jarvis"
                value={wake}
                onChange={(e) => setWake(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    const clean = setPilotWakeName(wake)
                    setWake(clean)
                    setSavedWake(clean)
                    say(clean ? `Pilot wake name saved: "${clean}"` : 'Pilot wake name cleared (listens to all speech)')
                  }
                }}
              />
              <button
                type="button"
                disabled={wake.trim() === savedWake}
                onClick={() => {
                  const clean = setPilotWakeName(wake)
                  setWake(clean)
                  setSavedWake(clean)
                  say(clean ? `Pilot wake name saved: "${clean}"` : 'Pilot wake name cleared (listens to all speech)')
                }}
                className="btn btn-primary !h-9 !px-3.5 text-xs shrink-0"
              >
                <Save size={13} />Save
              </button>
            </div>
          </Row>
          <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
            <span className="text-[11.5px] text-[var(--text-3)]">Live translation across 100+ languages</span>
            <button type="button" onClick={onOpenTranslate} className="btn !h-8 !px-3 text-xs shrink-0">
              <Languages size={13} />Open Translate
            </button>
          </div>
        </div>
      </div>
    </Section>
  )
}
type Job = { running: boolean; step: string; done_mb: number; total_mb: number; error: string }
type Skill = {
  id: string; title: string; description: string; source: string; category?: string; enabled: boolean; trusted: boolean
  requirements: { label: string; size_mb: number; installed: boolean }[]; installed: boolean; size_gb?: number; job?: Job | null
}
type Agent = { id: string; name: string; description?: string; instructions?: string; model?: string; active: boolean }
type Prov = { id: string; kind: string; name: string; base_url: string; key: string; models: string[]; tested?: number }
type ApiTool = { id: string; name: string; base_url: string; description: string; headers: Record<string, string> }
type Provs = { member?: boolean; presets: Record<string, { name: string; base_url: string; key_url?: string; no_key?: boolean; tier?: string; note?: string }>; providers: Prov[]; apis: ApiTool[] }

const TABS = [
  { id: 'general', label: 'General', icon: Settings2 },
  { id: 'apis', label: 'API Keys', icon: KeyRound },
  { id: 'addons', label: 'Add-ons', icon: LayoutGrid },
  { id: 'local', label: 'Local AI', icon: Cpu },
  { id: 'tasks', label: 'Tasks', icon: AlarmClock },
  { id: 'privacy', label: 'Privacy', icon: ShieldCheck },
] as const

/** Offline voice ids like "bm_george" as a readable name: "George · British male". */
function voiceName(v: string) {
  const m = /^([abefhijpz])([fm])_(.+)$/.exec(v)
  if (!m) return v
  const accent: Record<string, string> = { a: 'American', b: 'British', e: 'Spanish', f: 'French', h: 'Hindi', i: 'Italian', j: 'Japanese', p: 'Portuguese', z: 'Chinese' }
  return `${m[3][0].toUpperCase()}${m[3].slice(1)} · ${accent[m[1]] || ''} ${m[2] === 'f' ? 'female' : 'male'}`
}

function Row({ label, hint, children }: { label: string; hint?: string; children: any }) {
  return (
    <label className="block space-y-1">
      <span className="block text-[12.5px] text-[var(--text-2)] font-medium">{label}</span>
      {children}
      {hint && <span className="block text-[11.5px] text-[var(--text-3)] leading-snug">{hint}</span>}
    </label>
  )
}

/** What the assistant remembers about this account (its own memory only); add, edit, search, pause or remove. */
function MemoryList() {
  const [items, setItems] = useState<string[] | null>(null)
  const [paused, setPaused] = useState(false)
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState<{ index: number; orig: string; value: string } | null>(null)

  const apply = (r: { items?: string[]; paused?: boolean }) => {
    setItems(Array.isArray(r.items) ? r.items : [])
    if (typeof r.paused === 'boolean') setPaused(r.paused)
  }

  useEffect(() => {
    const load = () => {
      api<{ items: string[]; paused?: boolean }>('/api/memory')
        .then(apply)
        .catch(() => setItems([]))
    }
    load()
    window.addEventListener('fulato:memory-changed', load)
    return () => window.removeEventListener('fulato:memory-changed', load)
  }, [])

  const add = async () => {
    const clean = draft.trim()
    if (!clean || busy) return
    setBusy(true)
    try {
      apply(await post('/api/memory/add', { text: clean }))
      setDraft('')
      toast('Saved to memory')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const saveEdit = async () => {
    if (!editing || busy) return
    const clean = editing.value.trim()
    if (!clean) return
    setBusy(true)
    try {
      apply(await post('/api/memory/edit', { index: editing.index, old_text: editing.orig, text: clean }))
      setEditing(null)
      toast('Memory updated')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const drop = async (i: number) => {
    if (!items || !confirm(`Forget this?\n\n${items[i]}`)) return
    setBusy(true)
    try {
      apply(await post('/api/memory/forget', { index: i, text: items[i] }))
      if (editing?.index === i) setEditing(null)
      toast('Forgotten')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const clearAll = async () => {
    if (!items?.length || !confirm(`Clear all ${items.length} saved memories for this account?`)) return
    setBusy(true)
    try {
      apply(await post('/api/memory/clear', {}))
      setEditing(null)
      toast('Memory cleared')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const togglePaused = async (nextActive: boolean) => {
    const nextPaused = !nextActive
    setBusy(true)
    try {
      apply(await post('/api/memory/toggle', { paused: nextPaused }))
      toast(nextPaused ? 'Memory paused' : 'Memory active')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const needle = query.trim().toLowerCase()
  const shown = (items || [])
    .map((text, index) => ({ text, index }))
    .filter((m) => !needle || m.text.toLowerCase().includes(needle))

  return (
    <Section
      icon={Brain}
      title="Personal Memory"
      subtitle="Facts and preferences remembered strictly under your account."
      right={
        <div className="flex items-center gap-2">
          <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${paused ? 'stg-badge' : 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-300'}`}>
            {paused ? 'Paused' : `${items?.length ?? 0} Active`}
          </span>
          <Toggle on={!paused} set={togglePaused} label="Use saved memory in replies" />
        </div>
      }
    >
      <div className="stg-card p-3.5 space-y-3">
        <div className="flex items-center justify-between gap-2 text-[11.5px] text-[var(--text-3)]">
          <span>Remembered strictly under your account.</span>
          <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-300 font-medium shrink-0">
            <ShieldCheck size={12} />Secret-filtered
          </span>
        </div>

        <div className="flex gap-2">
          <input
            className="field !min-h-9 !h-9 flex-1 min-w-0 !text-[13px]"
            placeholder="Teach a fact (e.g. Prefer concise answers with code)"
            value={draft}
            maxLength={500}
            disabled={busy}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add() } }}
          />
          <button type="button" className="btn btn-primary !h-9 !px-3.5 text-xs shrink-0" disabled={busy || !draft.trim()} onClick={add}>
            <Plus size={14} />Add
          </button>
        </div>

        {items && items.length > 4 && (
          <div className="relative">
            <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-3)] pointer-events-none" />
            <input
              type="search"
              className="field !min-h-8 !h-8 w-full !pl-8 !text-[12.5px]"
              placeholder="Filter memories…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        )}

        {items === null ? (
          <div className="py-2 flex items-center gap-2 text-xs text-[var(--text-3)]"><Loader2 size={14} className="animate-spin" />Loading…</div>
        ) : !items.length ? (
          <div className="rounded-xl border border-dashed border-[var(--border-2)] px-3.5 py-3 text-[12px] text-[var(--text-3)]">
            Nothing saved yet. Add a preference above or say <b className="text-[var(--text-2)]">“remember …”</b> in chat.
          </div>
        ) : !shown.length ? (
          <p className="text-[12px] text-[var(--text-3)]">No memories match “{query}”.</p>
        ) : (
          <ul className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] divide-y divide-[var(--border-1)] overflow-hidden">
            {shown.map(({ text, index }) => (
              <li key={`${index}-${text.slice(0, 16)}`} className="group flex items-start gap-2.5 px-3 py-2.5 text-[13px] text-[var(--text-1)]">
                <span className="w-1.5 h-1.5 rounded-full bg-[#2f7cf6] mt-2 shrink-0" aria-hidden="true" />
                {editing?.index === index ? (
                  <div className="flex-1 min-w-0 flex gap-1.5 items-center">
                    <input
                      className="field !min-h-8 !h-8 flex-1 min-w-0 !text-[12.5px]"
                      value={editing.value}
                      maxLength={500}
                      autoFocus
                      onChange={(e) => setEditing({ ...editing, value: e.target.value })}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') { e.preventDefault(); saveEdit() }
                        else if (e.key === 'Escape') setEditing(null)
                      }}
                    />
                    <button type="button" className="p-1.5 text-emerald-500 hover:bg-emerald-500/10 rounded-lg" title="Save" aria-label="Save memory" disabled={busy} onClick={saveEdit}><Check size={14} /></button>
                    <button type="button" className="p-1.5 text-[var(--text-3)] hover:bg-[var(--surface-3)] rounded-lg" title="Cancel" aria-label="Cancel edit" onClick={() => setEditing(null)}><X size={14} /></button>
                  </div>
                ) : (
                  <>
                    <span className={`flex-1 min-w-0 break-words leading-snug ${paused ? 'opacity-55' : ''}`} dir="auto">{text}</span>
                    <div className="flex items-center gap-0.5 shrink-0">
                      <button type="button" className="p-1 rounded-md text-[var(--text-3)] hover:text-[var(--text-1)] hover:bg-[var(--surface-3)]" title="Edit" aria-label={`Edit ${text}`} disabled={busy} onClick={() => setEditing({ index, orig: text, value: text })}><Pencil size={13} /></button>
                      <button type="button" className="p-1 rounded-md text-[var(--text-3)] hover:text-rose-500 hover:bg-rose-500/10" title="Forget" aria-label={`Forget ${text}`} disabled={busy} onClick={() => drop(index)}><Trash2 size={13} /></button>
                    </div>
                  </>
                )}
              </li>
            ))}
          </ul>
        )}

        {items && items.length > 0 && (
          <div className="flex items-center justify-between pt-1 border-t border-[var(--border-1)]">
            <button
              type="button"
              className="btn !h-7 !px-2.5 text-[11.5px]"
              onClick={() => {
                const blob = new Blob([JSON.stringify({ memories: items, paused }, null, 2)], { type: 'application/json' })
                const url = URL.createObjectURL(blob)
                const a = document.createElement('a')
                a.href = url
                a.download = 'fulato-memory.json'
                a.click()
                URL.revokeObjectURL(url)
                toast('Memory exported')
              }}
            >
              <Download size={12} />Export .json
            </button>
            {items.length > 1 && (
              <button type="button" className="text-[11.5px] font-medium text-[var(--text-3)] hover:text-rose-500" disabled={busy} onClick={clearAll}>Clear all</button>
            )}
          </div>
        )}
      </div>
    </Section>
  )
}

function FolderBrainCard() {
  const [folders, setFolders] = useState<string[]>([])
  const [stats, setStats] = useState<{ files: number; pieces: number } | null>(null)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)

  const apply = (r: any) => {
    setFolders(Array.isArray(r?.folders) ? r.folders : [])
    if (r?.stats) setStats({ files: Number(r.stats.files || 0), pieces: Number(r.stats.pieces || 0) })
  }

  useEffect(() => {
    api('/api/knowledge/folders').then(apply).catch(() => {})
  }, [])

  const add = async () => {
    const p = draft.trim()
    if (!p || busy) return
    setBusy(true)
    try {
      apply(await post('/api/knowledge/folders/add', { path: p }))
      setDraft('')
      toast('Folder indexed')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const remove = async (p: string) => {
    setBusy(true)
    try {
      apply(await post('/api/knowledge/folders/remove', { path: p }))
      toast('Folder removed from index')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const reindex = async () => {
    setBusy(true)
    try {
      await post('/api/ws/index', {})
      apply(await api('/api/knowledge/folders'))
      toast('Document index updated')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const addPreset = async (preset: 'documents' | 'desktop' | 'downloads') => {
    setBusy(true)
    try {
      apply(await post('/api/knowledge/folders/preset', { preset }))
      toast(`Indexed ${preset}`)
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Section
      icon={FolderOpen}
      title="Local Folder Brain"
      subtitle="Search PDFs, docs, and code on this PC with instant citations."
      right={stats ? <span className="stg-badge font-mono">{stats.files} files indexed</span> : undefined}
    >
      <div className="stg-card p-3.5 space-y-3">
        <p className="text-[12px] text-[var(--text-3)] leading-relaxed">
          Mount local folders so Chat &amp; Pilot answer questions directly from your PDFs, docs, and code with citations. Secret files (<code>.env</code>, keys) are skipped automatically.
        </p>
        <div className="flex flex-wrap gap-1.5">
          {([['documents', 'Documents'], ['desktop', 'Desktop'], ['downloads', 'Downloads']] as const).map(([preset, label]) => (
            <button
              key={preset}
              type="button"
              disabled={busy}
              onClick={() => addPreset(preset)}
              className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg text-[11.5px] font-medium border border-[var(--border-1)] bg-[var(--surface-2)] hover:border-[#2f7cf6]/50 hover:bg-[#2f7cf6]/8 text-[var(--text-2)] hover:text-[#2f7cf6] transition-colors"
            >
              <FolderOpen size={12} />+ {label}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <input
            className="field !min-h-9 !h-9 flex-1 min-w-0 !text-[12.5px] font-mono"
            placeholder="C:\Users\You\Documents\Notes"
            value={draft}
            disabled={busy}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add() } }}
          />
          <button type="button" className="btn btn-primary !h-9 !px-3 text-xs shrink-0" disabled={busy || !draft.trim()} onClick={add}>
            <Plus size={14} />Add
          </button>
          <button type="button" className="btn !h-9 !px-2.5 shrink-0" disabled={busy} onClick={reindex} title="Re-index now" aria-label="Re-index">
            <RefreshCw size={14} className={busy ? 'animate-spin' : ''} />
          </button>
        </div>
        {folders.length > 0 && (
          <ul className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] divide-y divide-[var(--border-1)] overflow-hidden">
            {folders.map((f) => (
              <li key={f} className="flex items-center gap-2.5 px-3 py-2 text-[12px] text-[var(--text-1)]">
                <FolderOpen size={13} className="text-[#2f7cf6] shrink-0" />
                <span className="flex-1 min-w-0 truncate font-mono" title={f}>{f}</span>
                <button type="button" className="p-1 rounded-md text-[var(--text-3)] hover:text-rose-500 hover:bg-rose-500/10" title="Remove folder" aria-label={`Remove ${f}`} disabled={busy} onClick={() => remove(f)}><Trash2 size={13} /></button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Section>
  )
}

function SyncCard() {
  const [pass, setPass] = useState('')
  const [includeMemory, setIncludeMemory] = useState(true)
  const [includePrefs, setIncludePrefs] = useState(true)
  const [pasteOpen, setPasteOpen] = useState(false)
  const [pasteText, setPasteText] = useState('')
  const [busy, setBusy] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const doExport = async () => {
    if (pass.length < 8) {
      toast('Enter a sync passphrase (at least 8 characters).', false)
      return
    }
    setBusy(true)
    try {
      const env = await exportSyncEnvelope(pass, { includeMemory, includePrefs })
      const blob = new Blob([JSON.stringify(env, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'fulato-sync.json'
      a.click()
      URL.revokeObjectURL(url)
      toast('Encrypted sync file downloaded (AES-256-GCM)')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const doCopyCode = async () => {
    if (pass.length < 8) {
      toast('Enter a sync passphrase (at least 8 characters).', false)
      return
    }
    setBusy(true)
    try {
      const env = await exportSyncEnvelope(pass, { includeMemory, includePrefs })
      await navigator.clipboard.writeText(JSON.stringify(env))
      toast('Encrypted sync code copied')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const runImportObj = async (env: any) => {
    const res = await importSyncEnvelope(env, pass)
    window.dispatchEvent(new CustomEvent('fulato:memory-changed'))
    toast(`Synced: +${res.memories_added} new memories (${res.total_memories} total)`)
  }

  const doImport = async (file: File) => {
    if (pass.length < 8) {
      toast('Enter your sync passphrase first (at least 8 characters).', false)
      return
    }
    setBusy(true)
    try {
      await runImportObj(JSON.parse(await file.text()))
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  const doImportCode = async () => {
    if (pass.length < 8 || !pasteText.trim()) return
    setBusy(true)
    try {
      await runImportObj(JSON.parse(pasteText.trim()))
      setPasteText(''); setPasteOpen(false)
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const strength = pass.length === 0 ? 0 : pass.length < 8 ? 1 : pass.length < 14 ? 2 : 3

  return (
    <Section
      icon={RefreshCw}
      title="Encrypted PC & Phone Sync"
      subtitle="Zero-knowledge encrypted backup between desktop and Android."
      right={<span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-300"><Lock size={11} />AES-256-GCM</span>}
    >
      <div className="stg-card p-3.5 space-y-3">
        <p className="text-[12px] text-[var(--text-3)] leading-relaxed">
          Carry your memory and preferences between PC and Android with zero-knowledge encryption. Your passphrase never leaves your device.
        </p>

        {/* Tactile scope selector pills (no raw HTML checkboxes) */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-medium text-[var(--text-3)]">Include:</span>
          {([['Memories', includeMemory, setIncludeMemory], ['Preferences', includePrefs, setIncludePrefs]] as const).map(([lbl, on, setOn]) => (
            <button
              key={lbl}
              type="button"
              role="switch"
              aria-checked={on}
              onClick={() => setOn(!on)}
              className={`h-7 px-2.5 rounded-full text-[11.5px] font-medium inline-flex items-center gap-1.5 border transition-colors ${
                on
                  ? 'border-[#2f7cf6]/45 bg-[#2f7cf6]/12 text-[#2f7cf6]'
                  : 'border-[var(--border-1)] bg-[var(--surface-2)] text-[var(--text-3)]'
              }`}
            >
              <Check size={11} className={on ? 'opacity-100' : 'opacity-30'} />{lbl}
            </button>
          ))}
        </div>

        <div className="space-y-1.5">
          <input
            type="password"
            className="field !min-h-9 !h-9 w-full !text-[13px]"
            placeholder="Sync passphrase (min 8 characters)"
            value={pass}
            autoComplete="new-password"
            onChange={(e) => setPass(e.target.value)}
          />
          {pass.length > 0 && (
            <div className="flex items-center gap-1.5">
              {[1, 2, 3].map((lvl) => (
                <span key={lvl} className={`h-1 flex-1 rounded-full transition-colors ${strength >= lvl ? (strength === 1 ? 'bg-amber-400' : strength === 2 ? 'bg-[#2f7cf6]' : 'bg-emerald-500') : 'bg-[var(--surface-3)]'}`} />
              ))}
              <span className="text-[10.5px] text-[var(--text-3)] ml-1">
                {strength === 1 ? 'Too short' : strength === 2 ? 'Good' : 'Strong'}
              </span>
            </div>
          )}
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <button type="button" className="btn !h-9 text-xs" disabled={busy || pass.length < 8} onClick={doExport}>
            <Download size={13} />Export File
          </button>
          <button type="button" className="btn !h-9 text-xs" disabled={busy || pass.length < 8} onClick={doCopyCode}>
            <Copy size={13} />Copy Code
          </button>
          <button type="button" className="btn !h-9 text-xs" disabled={busy || pass.length < 8} onClick={() => fileRef.current?.click()}>
            <RefreshCw size={13} />Import File
          </button>
          <button type="button" className="btn !h-9 text-xs" disabled={busy} onClick={() => setPasteOpen((v) => !v)}>
            Paste Code
          </button>
          <input
            ref={fileRef}
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) doImport(f)
            }}
          />
        </div>
        {pasteOpen && (
          <div className="space-y-2 pt-1">
            <textarea className="field w-full text-[11.5px] font-mono" rows={2} placeholder="Paste encrypted sync JSON here…" value={pasteText} onChange={(e) => setPasteText(e.target.value)} />
            <button type="button" className="btn btn-primary w-full !h-9 text-xs" disabled={busy || pass.length < 8 || !pasteText.trim()} onClick={doImportCode}>Import &amp; Merge Code</button>
          </div>
        )}
      </div>
    </Section>
  )
}

function PluginsQuickBanner({ goPlugins }: { goPlugins: () => void }) {
  const [count, setCount] = useState(0)
  const [total, setTotal] = useState(7)
  useEffect(() => {
    api<{ plugins?: any[]; connectors?: any[] }>('/api/plugins')
      .then((r) => {
        const list = r.plugins || r.connectors || []
        setTotal(list.length || 7)
        setCount(list.filter((c: any) => c.connected).length)
      })
      .catch(() => {})
  }, [])
  return (
    <Section
      icon={Plug}
      title="Live App Plugins"
      subtitle="Connect your real accounts so Chat and Pilot take direct action."
    >
      <button
        type="button"
        onClick={goPlugins}
        className="stg-hero-card w-full p-4 flex items-center gap-3.5 text-left hover:border-[#2f7cf6]/50 transition-all group"
      >
        <div className="flex -space-x-2 shrink-0">
          {(['gmail', 'google_calendar', 'google_drive', 'github'] as const).map((id) => (
            <span key={id} className="w-8 h-8 rounded-full bg-[var(--surface-solid)] border border-[var(--border-1)] grid place-items-center shadow-xs">
              <PluginLogo id={id} size={16} />
            </span>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[13.5px] font-semibold text-[var(--text-1)]">Google Workspace, GitHub, Notion, Slack &amp; Telegram</span>
            {count > 0 && (
              <span className="px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-emerald-500/15 text-emerald-600 dark:text-emerald-300">
                {count}/{total} live
              </span>
            )}
          </div>
          <p className="text-[11.5px] text-[var(--text-3)] truncate mt-0.5">
            {count > 0 ? 'Manage connected apps, 1-click OAuth & live data preview' : '1-click connect Gmail, Calendar, Drive, GitHub & more'}
          </p>
        </div>
        <ChevronRight size={16} className="text-[var(--text-3)] group-hover:text-[#2f7cf6] group-hover:translate-x-0.5 transition shrink-0" />
      </button>
    </Section>
  )
}

function AccessCard({ goKeys }: { goKeys: () => void }) {
  const [info, setInfo] = useState<{
    tier_name: string; access_label?: string; price_label?: string
    credits_used: number; credits_limit: number; credits_remaining: number; month: string
    billing_enabled?: boolean; free_forever?: boolean
  } | null>(null)
  const [showPlans, setShowPlans] = useState(false)

  useEffect(() => {
    api('/api/billing/status')
      .then((r: any) => {
        if (r && (typeof r.billing_enabled === 'boolean' || r.tier_name)) {
          setInfo(r)
        } else {
          setInfo({
            tier_name: '100% Free · Unlimited',
            access_label: '100% Free · Unlimited',
            price_label: '$0 Forever',
            credits_used: 0,
            credits_limit: 0,
            credits_remaining: 0,
            month: new Date().toISOString().slice(0, 7),
            billing_enabled: false,
            free_forever: true,
          })
        }
      })
      .catch(() => {
        setInfo({
          tier_name: '100% Free · Unlimited',
          access_label: '100% Free · Unlimited',
          price_label: '$0 Forever',
          credits_used: 0,
          credits_limit: 0,
          credits_remaining: 0,
          month: new Date().toISOString().slice(0, 7),
          billing_enabled: false,
          free_forever: true,
        })
      })
  }, [])

  if (!info) return null

  // Default today: 100% Free & Unlimited (no payment prompts, no artificial credit caps)
  if (!info.billing_enabled) {
    return (
      <Section
        icon={Zap}
        title="Access & Usage"
        subtitle="Everything in FULATO is unlocked with zero subscriptions or credit limits."
        right={
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-500/25">
            <CheckCircle2 size={11} />100% Free · $0
          </span>
        }
      >
        <div className="stg-free-hero p-4 space-y-3.5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-3 min-w-0 flex-1">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-emerald-500 to-[#2563eb] text-white grid place-items-center shrink-0 shadow-sm">
                <InfinityIcon size={21} strokeWidth={2.2} />
              </div>
              <div className="min-w-0">
                <div className="text-[16px] font-semibold text-[var(--text-1)] tracking-[-0.015em] leading-snug">
                  Unlimited Access
                </div>
                <p className="text-[12px] text-[var(--text-2)] leading-relaxed mt-0.5">
                  Completely free — no subscriptions, no paywalls, and no token caps from FULATO.
                </p>
              </div>
            </div>
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/14 border border-emerald-500/25 text-emerald-700 dark:text-emerald-300 text-[12px] font-semibold shrink-0">
              <InfinityIcon size={14} />Unlimited
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-[11.5px]">
              <span className="font-medium text-[var(--text-2)]">Usage allowance</span>
              <span className="font-semibold text-emerald-600 dark:text-emerald-300 tabular-nums">Unlimited · $0 Forever</span>
            </div>
            <div className="h-2 rounded-full bg-[var(--surface-2)] overflow-hidden">
              <div className="h-full w-full rounded-full bg-gradient-to-r from-emerald-500 via-teal-400 to-[#2f7cf6]" />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {[
              ['Unlimited AI Chat & Pilot', 'Connect 16+ Free & Paid API providers (Gemini, Groq, OpenRouter, GitHub & more)'],
              ['Zero-Cost Offline AI', 'Run private local models on PC or Android with zero internet fees'],
              ['All Features Unlocked', 'Meetings, Live Plugins, Autopilot & Sync included'],
              ['Windows, Web & Android', 'One private workspace across all your devices with zero paywalls'],
            ].map(([head, sub]) => (
              <div key={head} className="stg-free-tile flex items-start gap-2">
                <Check size={14} className="text-emerald-500 dark:text-emerald-400 mt-0.5 shrink-0" />
                <div className="min-w-0">
                  <div className="text-[12.5px] font-semibold text-[var(--text-1)] leading-snug">{head}</div>
                  <div className="text-[11px] text-[var(--text-3)] leading-snug mt-0.5">{sub}</div>
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-[var(--border-1)]">
            <span className="text-[11.5px] text-[var(--text-3)]">
              Use free-tier keys or local models anytime — you never pay FULATO a cent.
            </span>
            <button type="button" onClick={goKeys} className="btn btn-primary !h-8 !px-3 text-xs shrink-0">
              <KeyRound size={12} />Manage Free API Keys<ArrowRight size={12} />
            </button>
          </div>
        </div>
      </Section>
    )
  }

  // Optional future billing view (only active when FULATO_BILLING_ENABLED=1)
  const pct = Math.min(100, Math.round((info.credits_used / Math.max(1, info.credits_limit)) * 100))
  return (
    <Section
      icon={Zap}
      title="Plan & Cloud Credits"
      right={<span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-[#2f7cf6]/12 text-[#2f7cf6]">{info.tier_name}</span>}
    >
      <div className="stg-card p-4 space-y-3">
        <div className="flex items-end justify-between gap-2">
          <div>
            <div className="text-[11.5px] text-[var(--text-3)]">Monthly cloud allowance ({info.month})</div>
            <div className="text-[18px] font-semibold text-[var(--text-1)] tabular-nums leading-tight mt-0.5">
              {info.credits_remaining.toLocaleString()} <span className="text-[12.5px] font-normal text-[var(--text-3)]">/ {info.credits_limit.toLocaleString()} left</span>
            </div>
          </div>
          <button type="button" className="btn !h-8 !px-3 text-[11.5px] shrink-0" onClick={() => setShowPlans((v) => !v)}>
            {showPlans ? 'Hide plans' : 'Compare plans'}
          </button>
        </div>
        <div className="h-2 rounded-full bg-[var(--surface-2)] overflow-hidden">
          <div className="h-full rounded-full bg-gradient-to-r from-[#2563eb] to-[#14b8a6] transition-all duration-300" style={{ width: `${Math.max(4, pct)}%` }} />
        </div>
        <p className="text-[11.5px] text-[var(--text-3)] flex items-center gap-1.5">
          <Check size={12} className="text-emerald-500 shrink-0" />
          <span>Bring-Your-Own-Key (16+ API providers) and offline local AI are always free &amp; unlimited.</span>
        </p>
        {showPlans && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-1 text-[11.5px]">
            <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 space-y-1">
              <div className="font-semibold text-[var(--text-1)]">Free Starter</div>
              <div className="text-[var(--text-3)] leading-snug">50 cloud credits/mo + full Windows &amp; Android apps</div>
            </div>
            <div className="rounded-xl border border-emerald-500/35 bg-emerald-500/8 p-3 space-y-1">
              <div className="font-semibold text-emerald-600 dark:text-emerald-300">BYOK · Unlimited</div>
              <div className="text-[var(--text-2)] leading-snug">Use your own free or paid API keys with zero limits</div>
            </div>
            <div className="rounded-xl border border-[#2f7cf6]/40 bg-[#2f7cf6]/8 p-3 space-y-1">
              <div className="font-semibold text-[#2f7cf6]">FULATO Pro</div>
              <div className="text-[var(--text-2)] leading-snug">2,000 credits/mo + Cloud Sync, Meetings &amp; Relay</div>
            </div>
          </div>
        )}
      </div>
    </Section>
  )
}

function RemoteDevicesCard() {
  const [devices, setDevices] = useState<{ device_id: string; label: string; revoked: boolean; last_seen: number }[]>([])
  const [label, setLabel] = useState('')
  const [paired, setPaired] = useState<{ device_id: string; label: string; secret_b64: string } | null>(null)
  const [busy, setBusy] = useState(false)

  const refresh = () => {
    api<{ devices: any[] }>('/api/remote/devices').then((r) => setDevices(r.devices || [])).catch(() => {})
  }
  useEffect(refresh, [])

  const pair = async () => {
    setBusy(true)
    try {
      const res = await post('/api/remote/pair', { label: label.trim() || 'My Phone' })
      setPaired(res)
      setLabel('')
      refresh()
      toast('Remote device paired — copy its key now (shown once)')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const revoke = async (id: string) => {
    setBusy(true)
    try {
      await post('/api/remote/revoke', { device_id: id })
      if (paired?.device_id === id) setPaired(null)
      refresh()
      toast('Remote device revoked')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Section
      icon={Smartphone}
      title="E2EE Remote Devices"
      subtitle="Pair trusted phones for encrypted PC status and file access."
      right={<span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-300"><ShieldCheck size={11} />AES-256-GCM</span>}
    >
      <div className="stg-card p-3.5 space-y-3">
        <p className="text-[12px] text-[var(--text-3)] leading-relaxed">
          Pair trusted phones with one-time end-to-end encrypted keys for remote PC status, safe media controls, and file previews. Revoke any device instantly.
        </p>
        <div className="flex gap-2">
          <input className="field !min-h-9 !h-9 flex-1 min-w-0 !text-[12.5px]" placeholder="Device label (e.g. Pixel 9 Pro)" value={label} disabled={busy} onChange={(e) => setLabel(e.target.value)} />
          <button type="button" className="btn btn-primary !h-9 !px-3.5 text-xs shrink-0" disabled={busy} onClick={pair}><Plus size={14} />Pair Device</button>
        </div>
        {paired && (
          <div className="rounded-xl border border-emerald-500/35 bg-emerald-500/10 p-3 space-y-2 text-[11.5px]">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-emerald-700 dark:text-emerald-300 inline-flex items-center gap-1.5">
                <Smartphone size={13} />One-time key for {paired.label}
              </span>
              <button type="button" className="text-[11px] text-[var(--text-3)] hover:text-[var(--text-1)]" onClick={() => setPaired(null)}>Hide</button>
            </div>
            <div className="font-mono text-[11px] px-2.5 py-1.5 rounded-lg bg-[var(--surface-solid)] border border-[var(--border-1)] break-all text-[var(--text-1)]">ID: {paired.device_id}</div>
            <button type="button" className="btn btn-primary !h-8 !px-3 text-[11.5px]" onClick={() => { navigator.clipboard.writeText(JSON.stringify({ device_id: paired.device_id, secret_b64: paired.secret_b64 })); toast('Copied pairing JSON') }}>
              <Copy size={12} />Copy Pairing JSON
            </button>
          </div>
        )}
        {devices.length > 0 && (
          <ul className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] divide-y divide-[var(--border-1)] overflow-hidden">
            {devices.map((d) => (
              <li key={d.device_id} className="flex items-center gap-2.5 px-3 py-2 text-[12px]">
                <Smartphone size={13} className={d.revoked ? 'text-[var(--text-3)] shrink-0' : 'text-[#2f7cf6] shrink-0'} />
                <div className="flex-1 min-w-0">
                  <span className={`font-medium truncate block ${d.revoked ? 'line-through text-[var(--text-3)]' : 'text-[var(--text-1)]'}`}>{d.label}</span>
                  <span className="font-mono text-[10.5px] text-[var(--text-3)]">{d.device_id}</span>
                </div>
                {d.revoked ? (
                  <span className="px-2 py-0.5 rounded-full text-[10.5px] font-medium bg-rose-500/12 text-rose-600 dark:text-rose-300">Revoked</span>
                ) : (
                  <button type="button" className="h-7 px-2.5 rounded-lg text-[11px] font-medium text-rose-500 hover:bg-rose-500/10 transition" disabled={busy} onClick={() => revoke(d.device_id)}>Revoke</button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Section>
  )
}

function RemotePcClientCard() {
  const [pcUrl, setPcUrl] = useState(() => {
    try { return localStorage.getItem('fulato.remote_pc_url') || '' } catch { return '' }
  })
  const [deviceId, setDeviceId] = useState(() => {
    try { return localStorage.getItem('fulato.remote_device_id') || '' } catch { return '' }
  })
  const [secretB64, setSecretB64] = useState('')
  const [busy, setBusy] = useState(false)
  const [output, setOutput] = useState('')
  const [entries, setEntries] = useState<{ name: string; dir: boolean; size: number }[]>([])
  const [folder, setFolder] = useState<'desktop' | 'documents' | 'downloads'>('desktop')

  const saveMeta = (url: string, id: string) => {
    try {
      localStorage.setItem('fulato.remote_pc_url', url.trim())
      localStorage.setItem('fulato.remote_device_id', id.trim())
    } catch {}
  }

  const pasteJson = async () => {
    try {
      const raw = JSON.parse(await navigator.clipboard.readText())
      if (raw?.device_id && raw?.secret_b64) {
        setDeviceId(String(raw.device_id))
        setSecretB64(String(raw.secret_b64))
        saveMeta(pcUrl, String(raw.device_id))
        toast('Pairing key loaded in memory')
      } else {
        toast('Clipboard does not contain pairing JSON.', false)
      }
    } catch {
      toast('Could not read pairing JSON from clipboard.', false)
    }
  }

  const runCmd = async (cmd: string, args: Record<string, unknown> = {}) => {
    if (!pcUrl.trim() || !deviceId.trim() || !secretB64.trim()) {
      toast('Enter PC URL, device ID, and pairing key first.', false)
      return
    }
    saveMeta(pcUrl, deviceId)
    setBusy(true)
    try {
      const res = await sendRemoteCommand(pcUrl, deviceId, secretB64, cmd, args)
      if (!res?.ok) {
        toast(String(res?.error || 'Remote command rejected'), false)
        return
      }
      if (cmd === 'pc_status') {
        const st = res.stats || {}
        setEntries([])
        setOutput(`CPU ${st.cpu ?? '—'}% · RAM ${st.ram ?? '—'}% · GPU ${st.gpu ?? '—'}%`)
      } else if (cmd === 'list_files') {
        setEntries(Array.isArray(res.entries) ? res.entries : [])
        setOutput(`${String(res.folder || folder)}: ${(res.entries || []).length} items`)
      } else if (cmd === 'file_preview') {
        setOutput(`${res.name || 'File'}:\n\n${String(res.text || '').slice(0, 1800)}`)
      } else if (cmd === 'safe_action') {
        toast(String(res.message || `Ran ${cmd}`))
      } else {
        setOutput(JSON.stringify(res, null, 2))
      }
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusy(false)
    }
  }

  const ready = Boolean(pcUrl.trim() && deviceId.trim() && secretB64.trim())
  return (
    <Section
      icon={Monitor}
      title="Remote PC Control"
      subtitle="Control your paired FULATO PC securely from this device."
      right={<span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-300"><Lock size={11} />E2EE</span>}
    >
      <div className="stg-card p-3.5 space-y-3">
        <p className="text-[12px] text-[var(--text-3)] leading-relaxed">
          Connect to your paired FULATO PC using AES-256-GCM encryption. Keys stay in memory only and are never saved in plaintext.
        </p>
        <input className="field !min-h-9 !h-9 w-full font-mono !text-[12px]" placeholder="https://192.168.1.10:8766" value={pcUrl} onChange={(e) => setPcUrl(e.target.value)} />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          <input className="field !min-h-9 !h-9 font-mono !text-[12px]" placeholder="Device ID" value={deviceId} onChange={(e) => setDeviceId(e.target.value)} />
          <input type="password" className="field !min-h-9 !h-9 font-mono !text-[12px]" placeholder="Pairing secret key" value={secretB64} autoComplete="off" onChange={(e) => setSecretB64(e.target.value)} />
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button type="button" className="btn btn-primary !h-8 !px-3 text-[11.5px]" onClick={pasteJson}><Copy size={12} />Paste Pairing JSON</button>
          <button type="button" className="btn !h-8 !px-2.5 text-[11.5px]" disabled={busy || !ready} onClick={() => runCmd('pc_status')}><Monitor size={12} />PC Status</button>
          <button type="button" className="btn !h-8 !px-2.5 text-[11.5px]" disabled={busy || !ready} onClick={() => { setFolder('desktop'); runCmd('list_files', { folder: 'desktop' }) }}><FolderOpen size={12} />Desktop</button>
          <button type="button" className="btn !h-8 !px-2.5 text-[11.5px]" disabled={busy || !ready} onClick={() => { setFolder('documents'); runCmd('list_files', { folder: 'documents' }) }}><FolderOpen size={12} />Documents</button>
          <button type="button" className="btn !h-8 !px-2.5 text-[11.5px]" disabled={busy || !ready} onClick={() => runCmd('safe_action', { action: 'volume_up' })}><Volume2 size={12} />+</button>
          <button type="button" className="btn !h-8 !px-2.5 text-[11.5px]" disabled={busy || !ready} onClick={() => runCmd('safe_action', { action: 'volume_down' })}><Volume2 size={12} />−</button>
          <button type="button" className="btn !h-8 !px-2.5 text-[11.5px]" disabled={busy || !ready} onClick={() => runCmd('safe_action', { action: 'mute' })}><VolumeX size={12} />Mute</button>
        </div>
        {entries.length > 0 && (
          <div className="max-h-40 overflow-y-auto scroll-thin rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] divide-y divide-[var(--border-1)]">
            {entries.slice(0, 30).map((it) => (
              <div key={it.name} className="flex items-center justify-between gap-2 px-3 py-1.5 text-[12px]">
                <span className="truncate text-[var(--text-1)] inline-flex items-center gap-1.5">
                  {it.dir && <FolderOpen size={12} className="text-[#2f7cf6] shrink-0" />}
                  <span className="truncate">{it.name}</span>
                </span>
                {!it.dir && (
                  <button type="button" className="text-[11px] font-medium text-[#2f7cf6] hover:underline shrink-0" disabled={busy} onClick={() => runCmd('file_preview', { folder, subpath: it.name })}>
                    Preview
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
        {output && (
          <pre className="text-[11.5px] whitespace-pre-wrap break-words rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 max-h-44 overflow-y-auto scroll-thin text-[var(--text-1)] select-text">
            {output}
          </pre>
        )}
      </div>
    </Section>
  )
}

function Section({ title, subtitle, icon: Icon, right, children }: { title: string; subtitle?: string; icon?: any; right?: any; children: any }) {
  return (
    <section className="space-y-2.5">
      <div className="flex items-start justify-between gap-2.5">
        <div className="flex items-start gap-2.5 min-w-0 flex-1">
          {Icon && (
            <span className="stg-icon-badge mt-0.5" aria-hidden="true">
              <Icon size={14} strokeWidth={1.9} />
            </span>
          )}
          <div className="min-w-0 flex-1">
            <h3 className="text-[14px] font-semibold text-[var(--text-1)] tracking-[-0.015em] leading-snug">{title}</h3>
            {subtitle && <p className="text-[12px] text-[var(--text-3)] leading-snug mt-0.5">{subtitle}</p>}
          </div>
        </div>
        {right && <div className="shrink-0 flex items-center">{right}</div>}
      </div>
      {children}
    </section>
  )
}

const Toggle = ({ on, set, label }: { on: boolean; set: (v: boolean) => void; label: string }) => (
  <button type="button" role="switch" aria-checked={on} aria-label={label} onClick={() => set(!on)} title={label}
    className={`shrink-0 h-6 w-11 rounded-full relative transition-colors duration-150 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5b9dff] ${on ? 'bg-[#2563eb]' : 'bg-slate-500/35'}`}>
    <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all duration-150 ${on ? 'left-[22px]' : 'left-0.5'}`} />
  </button>
)

function SwitchRow({ title, desc, on, set, label, statusTone }: { title: string; desc?: string; on: boolean; set: (v: boolean) => void; label?: string; statusTone?: string }) {
  return (
    <div className="flex items-center justify-between gap-3.5 py-2.5 first:pt-0.5 last:pb-0.5">
      <div className="min-w-0 flex-1">
        <div className={`text-[13px] font-medium leading-snug ${statusTone || 'text-[var(--text-1)]'}`}>{title}</div>
        {desc && <div className="text-[12px] text-[var(--text-3)] leading-snug mt-0.5">{desc}</div>}
      </div>
      <Toggle on={on} set={set} label={label || title} />
    </div>
  )
}

const ADDONS = [
  { id: 'plugins', label: 'Plugins', icon: Plug },
  { id: 'skills', label: 'Skills', icon: Sparkles },
  { id: 'agents', label: 'Agents', icon: Bot },
  { id: 'apps', label: 'Apps', icon: AppWindow },
] as const
type AddonId = (typeof ADDONS)[number]['id']

/** Everything that gives FULATO more to work with, in one place. Apps open programs on the PC, so only an admin sees them. */
function Addons({ say, start }: { say: (t: string) => void; start: AddonId }) {
  const standalone = isStandaloneConn(useStore((s) => s.conn))
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const parts = ADDONS.filter((a) => (standalone ? a.id === 'plugins' : a.id !== 'apps' || isAdmin))
  const [on, setOn] = useState<AddonId>(parts.some((a) => a.id === start) ? start : 'plugins')
  return (
    <div className="space-y-5">
      {parts.length > 1 && (
        <div className="stg-seg grid gap-1" style={{ gridTemplateColumns: `repeat(${parts.length}, minmax(0, 1fr))` }} role="tablist" aria-label="Add-ons">
          {parts.map((a) => (
            <button key={a.id} type="button" role="tab" aria-selected={on === a.id} onClick={() => { playClickSound(); setOn(a.id) }}
              className={`stg-seg-btn !h-9 text-[12.5px] flex items-center justify-center gap-1.5 ${on === a.id ? 'is-active' : ''}`}>
              <a.icon size={14} strokeWidth={1.7} className="max-[420px]:hidden" /><span>{a.label}</span>
            </button>
          ))}
        </div>
      )}
      {on === 'plugins' && <PluginsPanel say={say} mcpSlot={!standalone && isAdmin ? <McpServers /> : null} />}
      {on === 'skills' && <Skills say={say} />}
      {on === 'agents' && <Agents say={say} />}
      {on === 'apps' && <AppsPanel />}
    </div>
  )
}

export default function SettingsPanel({ onClose, onAdmin, initial = 'general' }: { onClose: () => void; onAdmin: () => void; initial?: string }) {
  const desktopView = useMedia('(min-width: 1024px)')
  const conn = useStore((s) => s.conn)
  const standalone = isStandaloneConn(conn)
  const tabs = standalone ? TABS.filter((t) => t.id === 'general' || t.id === 'apis' || t.id === 'addons' || t.id === 'local') : TABS
  const part = ADDONS.some((a) => a.id === initial) ? initial as AddonId : 'plugins'  // 'skills', 'agents', 'apps' open that part of Add-ons
  const first = ADDONS.some((a) => a.id === initial) ? 'addons' : initial
  const [tab, setTab] = useState<(typeof TABS)[number]['id']>((tabs.some((t) => t.id === first) ? first : 'general') as any)
  const [msg, setMsg] = useState('')
  const chipRefs = useRef<Record<string, HTMLButtonElement | null>>({})
  const say = (t: string) => { setMsg(t); setTimeout(() => setMsg(''), 4000) }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  useEffect(() => {
    if (!desktopView) {
      chipRefs.current[tab]?.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' })
    }
  }, [tab, desktopView])

  const body = (
    <>
      {tab === 'general' && (
        <div className="space-y-6">
          <ProfileAccountCard onAdmin={onAdmin} say={say} />
          <AccessCard goKeys={() => setTab('apis')} />
          <AppearanceCard say={say} />
          <General say={say} goKeys={() => setTab('apis')} goPlugins={() => setTab('addons')} onOpenTranslate={() => { onClose(); openTranslate() }} />
        </div>
      )}
      {tab === 'addons' && <Addons say={say} start={part} />}
      {tab === 'apis' && <Apis say={say} />}
      {tab === 'local' && <LocalModelsPanel say={say} />}
      {tab === 'tasks' && <TasksTab say={say} />}
      {tab === 'privacy' && <PrivacyTab say={say} />}
    </>
  )

  if (!desktopView) {
    return (
      <motion.div
        className="fixed inset-0 z-50 flex flex-col bg-[var(--surface-solid)] shadow-2xl"
        initial={{ opacity: 0.4, x: '100%' }}
        animate={{ opacity: 1, x: 0 }}
        exit={{ opacity: 0.3, x: '100%' }}
        transition={{ type: 'spring', stiffness: 360, damping: 34, mass: 0.88 }}
      >
        <div role="dialog" aria-modal="true" aria-label="Settings" className="settings stg-content h-full flex flex-col pt-safe pb-safe">
          <div className="stg-header win-pad flex items-center gap-2 px-3 h-14 shrink-0">
            <HomeButton onClick={() => { playClickSound(); onClose() }} />
            <h2 className="text-[16px] font-semibold text-[var(--text-1)]">Settings</h2>
            <span role="status" className="text-[12px] text-[var(--text-3)] ml-2 truncate min-w-0 flex-1 text-right" title={msg}>{msg}</span>
          </div>
          <div
            className="stg-header shrink-0 sticky top-0 z-10 flex gap-1.5 px-3 py-2 overflow-x-auto no-scrollbar snap-x"
            role="tablist"
            aria-label="Settings categories"
          >
            {tabs.map((t) => (
              <button
                key={t.id}
                ref={(el) => { chipRefs.current[t.id] = el }}
                type="button"
                onClick={() => { playClickSound(); setTab(t.id) }}
                role="tab"
                aria-selected={tab === t.id}
                className={`stg-nav-item !w-auto shrink-0 snap-center !h-8 !px-3 !text-[12.5px] ${tab === t.id ? 'is-active' : ''}`}
              >
                <t.icon size={14} strokeWidth={1.6} />
                <span>{t.label}</span>
              </button>
            ))}
          </div>
          <div className="stg-content flex-1 min-h-0 overflow-y-auto overflow-x-hidden scroll-thin p-4 pb-6 space-y-4">
            <AnimatePresence mode="wait">
              <motion.div
                key={tab}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
                className="space-y-4"
              >
                {body}
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      </motion.div>
    )
  }

  return (
    <motion.div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55 backdrop-blur-md"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
      onClick={() => { playClickSound(); onClose() }}
    >
      <motion.div
        role="dialog"
        aria-modal="true"
        aria-label="Settings"
        className="settings stg-dialog w-[min(980px,94vw)] h-[min(760px,90dvh)] rounded-2xl flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
        initial={{ opacity: 0, scale: 0.92, y: 24 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.94, y: 16 }}
        transition={{ type: 'spring', stiffness: 390, damping: 31, mass: 0.85 }}
      >
        <div className="stg-header flex items-center gap-3 px-6 py-3.5 shrink-0">
          <div className="min-w-0">
            <h2 className="text-[17px] font-semibold text-[var(--text-1)] leading-tight">Settings</h2>
            <p className="text-[12px] text-[var(--text-3)] mt-0.5 truncate">Manage your account, preferences, and workspace settings.</p>
          </div>
          <span role="status" className="text-[12.5px] text-[var(--text-3)] mr-2 ml-4 truncate min-w-0 flex-1 text-right" title={msg}>{msg}</span>
          <button
            type="button"
            aria-label="Close settings"
            data-hit
            onClick={onClose}
            className="stg-close shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]"
          >
            <X size={16} strokeWidth={1.75} />
          </button>
        </div>
        <div className="flex-1 min-h-0 flex">
          <div
            className="stg-sidebar w-[216px] shrink-0 p-3 flex flex-col gap-1 overflow-y-auto scroll-thin"
            role="tablist"
            aria-orientation="vertical"
            aria-label="Settings categories"
            onKeyDown={(e) => {
              const idx = tabs.findIndex((t) => t.id === tab)
              if (e.key === 'ArrowDown') { e.preventDefault(); setTab(tabs[(idx + 1) % tabs.length].id) }
              else if (e.key === 'ArrowUp') { e.preventDefault(); setTab(tabs[(idx - 1 + tabs.length) % tabs.length].id) }
            }}
          >
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={tab === t.id}
                onClick={() => { playClickSound(); setTab(t.id) }}
                className={`stg-nav-item ${tab === t.id ? 'is-active' : ''}`}
              >
                <t.icon size={16} strokeWidth={1.6} />
                <span className="truncate">{t.label}</span>
              </button>
            ))}
            <div className="mt-auto pt-4">
              <div className="stg-badge w-full text-center py-1.5 rounded-lg">FULATO v{APP_VERSION}</div>
            </div>
          </div>
          <div className="stg-content flex-1 min-w-0 overflow-y-auto overflow-x-hidden scroll-thin p-6">
            <AnimatePresence mode="wait">
              <motion.div
                key={tab}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
                className="max-w-[700px] mx-auto space-y-5"
              >
                {body}
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      </motion.div>
    </motion.div>
  )
}

// ── Profile & Account (Unified Hero Card: Photo + Identity + Name + Security) ──
function ProfileAccountCard({ onAdmin, say }: { onAdmin: () => void; say: (t: string) => void }) {
  const user = useStore((s) => s.user)
  const [pw, setPw] = useState<{ old: string; new: string } | null>(null)
  const [photoBusy, setPhotoBusy] = useState(false)
  const [nameBusy, setNameBusy] = useState(false)
  const [f, setF] = useState({ first: user?.first || '', last: user?.last || '' })

  useEffect(() => {
    if (user) setF({ first: user.first || '', last: user.last || '' })
  }, [user?.first, user?.last])

  if (!user) return null
  const setUser = (u: any) => useStore.getState().set({ user: { ...user, ...u } })
  const initials = ((user.first[0] || '') + (user.last[0] || '')).toUpperCase() || 'U'
  const dirty = f.first.trim() !== user.first || f.last.trim() !== user.last
  const nameOk = f.first.trim().length > 0 && f.first.length <= 40 && f.last.length <= 40

  const pickPhoto = async (file?: File) => {
    if (!file) return
    setPhotoBusy(true)
    const fd = new FormData(); fd.append('file', file)
    try { const r = await api('/api/auth/photo', { method: 'POST', body: fd }); setUser(r.user); toast('Photo updated') }
    catch (e: any) { toast(String(e.message || e), false) } finally { setPhotoBusy(false) }
  }
  const removePhoto = async () => {
    setPhotoBusy(true)
    try { const r = await api('/api/auth/photo', { method: 'DELETE' }); setUser(r.user); toast('Photo removed') }
    catch (e: any) { toast(String(e.message || e), false) } finally { setPhotoBusy(false) }
  }
  const saveName = async () => {
    setNameBusy(true)
    try {
      const r = await post('/api/auth/profile', { first: f.first.trim(), last: f.last.trim() })
      setUser(r.user); toast('Name saved')
    } catch (e: any) { toast(String(e.message || e), false) } finally { setNameBusy(false) }
  }
  const changePassword = async () => {
    if (!pw) return
    try { await post('/api/auth/password', pw); setPw(null); say('Password changed') }
    catch (e: any) { say(String(e.message || e)) }
  }

  return (
    <Section
      icon={User}
      title="Profile & Account"
      subtitle="Manage your identity, profile photo, and account security."
    >
      <div className="stg-card p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3.5">
          <div className="flex items-center gap-3.5 min-w-0 flex-1">
            <div className="relative shrink-0">
              {user.photo_v ? (
                <img src={myPhotoUrl(user.photo_v)} alt="" className="w-14 h-14 rounded-2xl object-cover ring-2 ring-[#2f7cf6]/35" />
              ) : (
                <span className="w-14 h-14 rounded-2xl grid place-items-center bg-gradient-to-br from-[#2f8cff] to-[#1d4ed8] text-white text-[16px] font-semibold shadow-sm">
                  {user.role === 'admin' ? <Shield size={22} /> : initials}
                </span>
              )}
              <label
                title={user.photo_v ? 'Change photo' : 'Add photo'}
                className="absolute -bottom-1.5 -right-1.5 w-6 h-6 rounded-full bg-[#2563eb] hover:bg-[#1d4ed8] text-white grid place-items-center ring-2 ring-[var(--surface-solid)] cursor-pointer transition"
              >
                {photoBusy ? <Loader2 size={11} className="animate-spin" /> : <Camera size={11} />}
                <input type="file" accept="image/*" className="hidden" onChange={(e) => { pickPhoto(e.target.files?.[0]); e.target.value = '' }} />
              </label>
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[15.5px] font-semibold text-[var(--text-1)] truncate">{user.first} {user.last}</span>
                <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-semibold ${user.role === 'admin' ? 'bg-[#2f7cf6]/15 text-[#2f7cf6]' : 'stg-badge'}`}>
                  {user.role === 'admin' ? 'Admin' : user.online_admin ? 'Online Admin' : 'Member'}
                </span>
              </div>
              <div className="text-[12px] text-[var(--text-3)] truncate mt-0.5">{user.email}</div>
              {!!user.photo_v && (
                <button type="button" onClick={removePhoto} disabled={photoBusy} className="text-[11px] text-[var(--text-3)] hover:text-rose-500 mt-1 inline-flex items-center gap-1 transition">
                  <Trash2 size={10.5} />Remove photo
                </button>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 shrink-0">
            {user.role === 'admin' && (
              <button type="button" className="btn btn-primary !h-8 !px-3 text-xs" onClick={onAdmin}>
                <Shield size={13} />Admin
              </button>
            )}
            {(user.provider === 'password' || user.role === 'admin') && (
              <button type="button" className="btn !h-8 !px-2.5 text-xs" onClick={() => setPw(pw ? null : { old: '', new: '' })}>
                <KeyRound size={13} />Password
              </button>
            )}
            <button type="button" className="btn !h-8 !px-2.5 text-xs" onClick={async () => { if (await askSignOut()) signOut() }}>
              <LogOut size={13} />Sign out
            </button>
          </div>
        </div>

        {pw && (
          <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
            <input className="field" type="password" autoComplete="current-password" placeholder="Current password" value={pw.old} onChange={(e) => setPw({ ...pw, old: e.target.value })} />
            <input className="field" type="password" autoComplete="new-password" placeholder="New password (8+ chars)" value={pw.new} onChange={(e) => setPw({ ...pw, new: e.target.value })} />
            <button type="button" className="btn btn-primary !h-9 !px-3.5 text-xs" onClick={changePassword}>Update</button>
          </div>
        )}

        <div className="pt-3.5 border-t border-[var(--border-1)] space-y-2.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <label className="grid gap-1">
              <span className="text-[11.5px] font-medium text-[var(--text-2)]">First name</span>
              <input className="field" maxLength={40} autoComplete="given-name" value={f.first} onChange={(e) => setF({ ...f, first: e.target.value })} />
            </label>
            <label className="grid gap-1">
              <span className="text-[11.5px] font-medium text-[var(--text-2)]">Last name</span>
              <input className="field" maxLength={40} autoComplete="family-name" value={f.last} onChange={(e) => setF({ ...f, last: e.target.value })} />
            </label>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className={`text-[11.5px] min-w-0 truncate ${f.first.trim() ? 'text-[var(--text-3)]' : 'text-rose-600 dark:text-rose-300'}`} role="status">
              {!f.first.trim() ? 'First name is required.' : dirty ? 'Unsaved name changes' : 'Shown beside your home greeting'}
            </span>
            <button type="button" className="btn btn-primary !h-8 !px-3 text-xs shrink-0" disabled={!dirty || !nameOk || nameBusy} onClick={saveName}>
              {nameBusy ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}Save name
            </button>
          </div>
        </div>
      </div>
    </Section>
  )
}

// ── Appearance (Visual Theme Swatches + Tactile Glass Toggle) ─────────────────
function AppearanceCard({ say }: { say: (t: string) => void }) {
  const [mode, setMode] = useState<ThemeMode>(() => getTheme())
  const [glass, setGl] = useState(getGlass)
  const pick = (next: ThemeMode, ev: React.MouseEvent<HTMLButtonElement>) => {
    setMode(applyThemeAnimated(next, ev))
    playToggleSound(next === 'dark')
    say(next === 'light' ? 'Light mode enabled' : next === 'dark' ? 'Dark mode enabled' : 'Following system theme')
  }
  return (
    <Section
      icon={Palette}
      title="Appearance"
      subtitle="Choose your preferred color theme and visual polish."
    >
      <div className="stg-card p-4 space-y-3.5">
        <div className="grid grid-cols-3 gap-2.5" role="radiogroup" aria-label="Appearance theme">
          {([
            ['light', 'Light', Sun],
            ['dark', 'Dark', Moon],
            ['system', 'System', Monitor],
          ] as const).map(([id, label, Icon]) => {
            const active = mode === id
            return (
              <button
                key={id}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={(e) => pick(id, e)}
                className={`stg-theme-tile ${active ? 'is-active' : ''}`}
              >
                {/* Miniature visual window swatch */}
                <div className="w-full h-11 rounded-lg overflow-hidden border border-black/10 dark:border-white/10 flex" aria-hidden="true">
                  {id === 'light' && (
                    <div className="w-full h-full bg-[#f8fafc] p-1.5 flex flex-col gap-1">
                      <div className="flex items-center gap-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#cbd5e1]" />
                        <span className="h-1.5 w-8 rounded-full bg-[#2563eb]" />
                      </div>
                      <div className="flex-1 rounded bg-white border border-slate-200/90 p-1 flex flex-col gap-1">
                        <span className="h-1 w-9 rounded-full bg-slate-300" />
                        <span className="h-1 w-6 rounded-full bg-slate-200" />
                      </div>
                    </div>
                  )}
                  {id === 'dark' && (
                    <div className="w-full h-full bg-[#0d111a] p-1.5 flex flex-col gap-1">
                      <div className="flex items-center gap-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-slate-600" />
                        <span className="h-1.5 w-8 rounded-full bg-[#3b82f6]" />
                      </div>
                      <div className="flex-1 rounded bg-[#151c2c] border border-white/10 p-1 flex flex-col gap-1">
                        <span className="h-1 w-9 rounded-full bg-slate-500" />
                        <span className="h-1 w-6 rounded-full bg-slate-700" />
                      </div>
                    </div>
                  )}
                  {id === 'system' && (
                    <>
                      <div className="w-1/2 h-full bg-[#f8fafc] p-1 flex flex-col gap-1">
                        <span className="h-1.5 w-5 rounded-full bg-[#2563eb]" />
                        <div className="flex-1 rounded-sm bg-white border border-slate-200" />
                      </div>
                      <div className="w-1/2 h-full bg-[#0d111a] p-1 flex flex-col gap-1">
                        <span className="h-1.5 w-5 rounded-full bg-[#3b82f6]" />
                        <div className="flex-1 rounded-sm bg-[#151c2c] border border-white/10" />
                      </div>
                    </>
                  )}
                </div>
                <div className="flex items-center justify-between gap-1 w-full">
                  <span className={`inline-flex items-center gap-1.5 text-[12.5px] font-semibold ${active ? 'text-[#2f7cf6]' : 'text-[var(--text-1)]'}`}>
                    <Icon size={13} />{label}
                  </span>
                  {active && <Check size={13} className="text-[#2f7cf6] shrink-0" />}
                </div>
              </button>
            )
          })}
        </div>
        <div className="pt-2.5 border-t border-[var(--border-1)]">
          <SwitchRow
            title="Glass menus"
            desc="Translucent menus and floating panels. Turn off on older hardware for extra speed."
            on={glass}
            set={(next) => { setGl(next); setGlass(next) }}
          />
        </div>
      </div>
    </Section>
  )
}

type OfflinePack = { id: string; title: string; description: string; size_gb: number; installed: boolean }
type OfflineStatus = {
  installed: boolean; any_installed: boolean; installed_gb: number; total_gb: number
  packs: OfflinePack[]
  job: { running: boolean; pack: string; step: string; percent: number; done_gb: number; total_gb: number; error: string }
}

function OfflineModelsCard({ goKeys, say }: { goKeys: () => void; say: (t: string) => void }) {
  const [st, setSt] = useState<OfflineStatus | null>(null)
  const [busy, setBusy] = useState(false)
  const refresh = () => api<OfflineStatus>('/api/offline-models/status').then(setSt).catch(() => {})
  useEffect(() => { refresh() }, [])
  useEffect(() => {
    if (!st?.job?.running) return
    const id = setInterval(refresh, 2500)
    return () => clearInterval(id)
  }, [st?.job?.running])

  const start = async (pack: string) => {
    setBusy(true)
    try {
      const r = await post('/api/offline-models/download', { pack })
      setSt(r)
      say('Offline model download started')
    } catch (e: any) { say(String(e.message || e)) }
    setBusy(false)
  }
  const cancel = async () => {
    try { setSt(await post('/api/offline-models/cancel', {})); say('Download stopped') } catch (e: any) { say(String(e.message || e)) }
  }

  if (!st) return null
  const job = st.job
  return (
    <Section
      icon={HardDrive}
      title="Offline AI Models"
      subtitle="Optional internet-free packs stored privately on this PC."
      right={
        <span className={`text-[11px] px-2.5 py-0.5 rounded-full font-semibold ${st.installed ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-300' : 'stg-badge'}`}>
          {st.installed ? 'All installed' : `${st.installed_gb} / ${st.total_gb} GB`}
        </span>
      }
    >
      <div className="stg-card p-4 space-y-3">
        <p className="text-[12px] text-[var(--text-3)] leading-relaxed">
          Not required if you use a Free or Paid API key (Gemini, Groq, OpenRouter, GitHub Models, Cerebras, Claude, OpenAI).
          Download these packs anytime for 100% offline AI on this PC.
        </p>
        {job.running && (
          <div className="rounded-xl border border-[#2f7cf6]/35 bg-[#2f7cf6]/10 p-3 space-y-2">
            <div className="flex items-center gap-2 text-xs text-[#2f7cf6]">
              <Loader2 size={14} className="animate-spin shrink-0" />
              <span className="flex-1 truncate font-medium">{job.step || 'Downloading offline models…'}</span>
              <span className="font-mono shrink-0">{job.total_gb ? `${job.done_gb} / ${job.total_gb} GB (${job.percent}%)` : `${job.percent}%`}</span>
            </div>
            <div className="h-1.5 rounded-full bg-slate-500/20 overflow-hidden">
              <div className="h-full bg-[#2f7cf6] transition-all duration-300" style={{ width: `${Math.max(4, job.percent)}%` }} />
            </div>
            <button type="button" className="btn !h-7 !px-2.5 text-xs" onClick={cancel}>Cancel download</button>
          </div>
        )}
        {job.error && !job.running && <p className="text-xs text-rose-600 dark:text-rose-300">{job.error}</p>}
        <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] divide-y divide-[var(--border-1)] overflow-hidden">
          {st.packs.map((p) => (
            <div key={p.id} className="flex items-center gap-2.5 px-3.5 py-2.5">
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-medium text-[var(--text-1)] flex items-center gap-1.5">
                  <span className="truncate">{p.title}</span>
                  <span className="text-[11px] text-[var(--text-3)] font-normal shrink-0">~{p.size_gb} GB</span>
                </div>
                <div className="text-[11.5px] text-[var(--text-3)] truncate">{p.description}</div>
              </div>
              {p.installed ? (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-600 dark:text-emerald-300 shrink-0"><Check size={13} />Ready</span>
              ) : (
                <button type="button" className="btn !h-8 !px-2.5 text-xs shrink-0" disabled={busy || job.running} onClick={() => start(p.id)}>
                  <Download size={12} />Download
                </button>
              )}
            </div>
          ))}
        </div>
        {!st.installed && (
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="btn btn-primary !h-8 !px-3.5 text-xs" disabled={busy || job.running} onClick={() => start('all')}>
              <Download size={14} />Download all (~{st.total_gb} GB)
            </button>
            <button type="button" className="btn !h-8 !px-3 text-xs" onClick={goKeys}>
              <KeyRound size={13} />Use Free API Key instead
            </button>
          </div>
        )}
      </div>
    </Section>
  )
}

/** The PC this phone stays in step with. */
function PcLinkCard({ say }: { say: (t: string) => void }) {
  const [l, setL] = useState(pcLink)
  const [busy, setBusy] = useState(false)
  useEffect(() => { const h = () => setL(pcLink()); window.addEventListener('fulato:pc-link', h); return () => window.removeEventListener('fulato:pc-link', h) }, [])
  const now = async () => {
    setBusy(true)
    try { await syncWithPc(true); say('Phone and PC are the same now') } catch (e: any) { toast(String(e?.message || e), false) } finally { setBusy(false) }
  }
  if (!l) return null
  return (
    <Section icon={RefreshCw} title="Phone and PC" subtitle="Chats and memory stay the same on both, over your own Wi-Fi. Nothing goes through a cloud.">
      <div className="stg-card p-4 space-y-3">
        <SwitchRow title="Keep both the same" desc={l.last ? `Last done ${new Date(l.last).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}` : 'Starts as soon as the PC answers.'} on={l.on} set={setPcSync} label="Keep phone and PC the same" />
        <div className="flex gap-2">
          <button type="button" className="btn flex-1 !h-10" disabled={busy} onClick={now}><RefreshCw size={14} className={busy ? 'animate-spin' : ''} />Do it now</button>
          <button type="button" className="btn !h-10" onClick={() => { if (confirm('Forget this PC? Chats and memory already on the phone stay.')) forgetPc() }}>Forget PC</button>
        </div>
      </div>
    </Section>
  )
}

function PersonalizationAndSync({ say }: { say: (t: string) => void }) {
  const [aboutMe, setAboutMe] = useState('')
  const [replyStyle, setReplyStyle] = useState('')
  const [savingCi, setSavingCi] = useState(false)
  const [prompts, setPrompts] = useState<{ id: string; title: string; slash: string; body: string }[]>([])
  const [pTitle, setPTitle] = useState('')
  const [pSlash, setPSlash] = useState('')
  const [pBody, setPBody] = useState('')
  const [syncPass, setSyncPass] = useState('')
  const [syncBusy, setSyncBusy] = useState(false)
  const syncFileRef = useRef<HTMLInputElement>(null)
  const standalone = isStandaloneConn(useStore.getState().conn)

  useEffect(() => {
    api<{ about_me?: string; reply_style?: string }>('/api/custom-instructions')
      .then((r) => { setAboutMe(String(r?.about_me || '')); setReplyStyle(String(r?.reply_style || '')) })
      .catch(() => {})
    api<{ prompts?: any[] }>('/api/prompts')
      .then((r) => setPrompts(Array.isArray(r?.prompts) ? r.prompts : []))
      .catch(() => {})
  }, [])

  const saveCi = async () => {
    setSavingCi(true)
    try {
      await post('/api/custom-instructions', { about_me: aboutMe, reply_style: replyStyle })
      say('Custom instructions saved')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setSavingCi(false)
    }
  }

  const addPrompt = async () => {
    if (!pTitle.trim() || !pBody.trim()) return toast('Enter a title and prompt text.', false)
    try {
      const r = await post('/api/prompts', { title: pTitle.trim(), slash: pSlash.trim(), body: pBody.trim() })
      if (r?.prompt) {
        setPrompts((old) => [r.prompt, ...old.filter((x) => x.id !== r.prompt.id)])
        setPTitle(''); setPSlash(''); setPBody('')
        window.dispatchEvent(new Event('fulato:prompts-changed'))
        say(`Saved ${r.prompt.slash}`)
      }
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const delPrompt = async (id: string) => {
    try {
      await api(`/api/prompts/${id}`, { method: 'DELETE' })
      setPrompts((old) => old.filter((x) => x.id !== id))
      window.dispatchEvent(new Event('fulato:prompts-changed'))
      say('Prompt removed')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const exportSync = async () => {
    if (syncPass.length < 6) return toast('Enter a sync passphrase (at least 6 characters).', false)
    setSyncBusy(true)
    try {
      const r = await post('/api/sync/export', { passphrase: syncPass })
      const blob = new Blob([JSON.stringify(r.bundle, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `fulato-sync-${new Date().toISOString().slice(0, 10)}.fulato-sync.json`
      a.click()
      URL.revokeObjectURL(url)
      say('Encrypted sync file downloaded')
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setSyncBusy(false)
    }
  }

  const importSync = async (file: File | null) => {
    if (!file) return
    if (syncPass.length < 6) return toast('Enter the sync passphrase first.', false)
    setSyncBusy(true)
    try {
      const bundle = JSON.parse(await file.text())
      const r = await post('/api/sync/import', { bundle, passphrase: syncPass })
      const c = r?.imported || {}
      window.dispatchEvent(new Event('fulato:chats-changed'))
      window.dispatchEvent(new Event('fulato:prompts-changed'))
      window.dispatchEvent(new Event('fulato:memory-changed'))
      say(`Imported ${c.threads || 0} chats, ${c.prompts || 0} prompts, ${c.memory || 0} memories`)
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setSyncBusy(false)
    }
  }

  return (
    <>
      <Section
        icon={Sparkles}
        title="Custom Instructions & Prompts"
        subtitle="Personalize how FULATO replies to you and save reusable /slash templates."
      >
        <div className="stg-card p-4 space-y-3.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Row label="About you" hint="Role, goals, tech stack, or preferences.">
              <textarea
                rows={3}
                className="field !h-auto py-2 resize-y text-[13px]"
                value={aboutMe}
                onChange={(e) => setAboutMe(e.target.value)}
                placeholder="e.g. Software founder building AI apps; prefer practical steps."
              />
            </Row>
            <Row label="How FULATO should respond" hint="Tone, format, length, or language rules.">
              <textarea
                rows={3}
                className="field !h-auto py-2 resize-y text-[13px]"
                value={replyStyle}
                onChange={(e) => setReplyStyle(e.target.value)}
                placeholder="e.g. Concise, direct, use bullet points and working code."
              />
            </Row>
          </div>
          <div className="flex justify-end">
            <button type="button" onClick={saveCi} disabled={savingCi} className="btn-primary h-8 px-3.5 text-[12.5px]">
              {savingCi ? 'Saving…' : 'Save instructions'}
            </button>
          </div>

          <div className="border-t border-[var(--border-1)] pt-3.5 space-y-2.5">
            <div className="text-[12.5px] font-semibold text-[var(--text-1)]">Saved Prompt Library (type <code className="font-mono text-[#2f7cf6]">/</code> in chat)</div>
            <div className="grid grid-cols-1 sm:grid-cols-[1fr_140px] gap-2">
              <input className="field h-9 text-[13px]" value={pTitle} onChange={(e) => setPTitle(e.target.value)} placeholder="Prompt title (e.g. LinkedIn Post)" />
              <input className="field h-9 text-[13px] font-mono" value={pSlash} onChange={(e) => setPSlash(e.target.value)} placeholder="/linkedin" />
            </div>
            <textarea
              rows={2}
              className="field !h-auto py-2 resize-y text-[13px]"
              value={pBody}
              onChange={(e) => setPBody(e.target.value)}
              placeholder="Prompt template text that inserts when you run the /command…"
            />
            <div className="flex justify-end">
              <button type="button" onClick={addPrompt} className="btn h-8 px-3 text-[12.5px]">
                <Plus size={13} />Add prompt
              </button>
            </div>
            {prompts.length > 0 && (
              <div className="space-y-1.5 pt-1">
                {prompts.map((pr) => (
                  <div key={pr.id} className="flex items-center gap-2 rounded-xl bg-[var(--surface-2)] border border-[var(--border-1)] px-3 py-2 text-[12.5px]">
                    <span className="font-mono font-semibold text-[#2f7cf6] shrink-0">{pr.slash}</span>
                    <span className="font-medium text-[var(--text-1)] truncate">{pr.title}</span>
                    <span className="text-[11.5px] text-[var(--text-3)] truncate flex-1 hidden sm:inline">— {pr.body}</span>
                    <button type="button" onClick={() => delPrompt(pr.id)} title="Delete prompt" aria-label={`Delete ${pr.title}`}
                      className="w-7 h-7 rounded-lg grid place-items-center text-[var(--text-3)] hover:text-rose-400 hover:bg-rose-500/10 shrink-0">
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </Section>

      {!standalone && (
        <Section
          icon={ShieldCheck}
          title="Encrypted Device Sync"
          subtitle="Export or import your chats, memory, and prompts between PC and phone with AES-256-GCM encryption."
        >
          <div className="stg-card p-4 space-y-3">
            <Row label="Sync passphrase" hint="Never stored. Required to decrypt your sync file on another device.">
              <input
                type="password"
                className="field h-9 text-[13px]"
                value={syncPass}
                onChange={(e) => setSyncPass(e.target.value)}
                placeholder="Enter a strong passphrase (6+ characters)"
              />
            </Row>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={exportSync} disabled={syncBusy} className="btn-primary h-8 px-3.5 text-[12.5px]">
                <Download size={13} />{syncBusy ? 'Working…' : 'Export encrypted sync'}
              </button>
              <button type="button" onClick={() => syncFileRef.current?.click()} disabled={syncBusy} className="btn h-8 px-3.5 text-[12.5px]">
                <Upload size={13} />Import sync file
              </button>
              <input
                ref={syncFileRef}
                type="file"
                accept=".json,.fulato-sync.json"
                hidden
                onChange={(e) => { importSync(e.target.files?.[0] || null); e.target.value = '' }}
              />
            </div>
          </div>
        </Section>
      )}
    </>
  )
}

function SoftwareUpdateCard({ say }: { say: (t: string) => void }) {
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const conn = useStore((s) => s.conn)
  const [info, setInfo] = useState<UpdateInfo | null>(null)
  const [busy, setBusy] = useState(false)

  const check = async (force = false) => {
    setBusy(true)
    try {
      const r = await checkAppUpdate(force)
      setInfo(r)
      if (r.applied_now) {
        say(`Updated to v${r.latest_version} — reloading…`)
      } else if (force) {
        say(r.error ? r.error : r.update_available ? `Update v${r.latest_version} available` : `Up to date (v${r.current_version})`)
      }
    } catch {
      if (force) say('Could not check for updates right now')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => { check(false) }, [])
  useEffect(() => {
    if (!info?.apply?.running) return
    const id = setInterval(() => {
      checkAppUpdate(false).then((next) => {
        setInfo(next)
        if (next.apply?.done) {
          setTimeout(() => { try { window.location.reload() } catch {} }, 1200)
        }
      }).catch(() => {})
    }, 2000)
    return () => clearInterval(id)
  }, [info?.apply?.running])

  const installNow = async () => {
    setBusy(true)
    try {
      const r = await applyPcUpdate()
      setInfo(r)
      say('Downloading update…')
    } catch (e: any) {
      say(String(e?.message || e))
    } finally {
      setBusy(false)
    }
  }

  const standalone = isStandaloneConn(conn)
  const apply = info?.apply
  const [app, setApp] = useState('')
  useEffect(() => { installedApp().then(setApp) }, [])
  return (
    <Section
      icon={RefreshCw}
      title="Software Update"
      subtitle="Automatic updates keep providers, security, and UI current."
      right={<span className="stg-badge font-mono">v{info?.current_version || APP_VERSION}</span>}
    >
      <div className="stg-card p-4 space-y-3">
        {app && isNewerVersion(NEEDS_APK, app) && (
          <p className="text-[12px] text-amber-600 dark:text-amber-300 leading-snug rounded-lg bg-amber-500/10 border border-amber-500/20 px-3 py-2">
            The web pages are up to date. Your installed Android app is v{app}, and v{NEEDS_APK} added native features. Install <a className="underline font-medium" href="https://github.com/mahbub9179/fulato-ai-assistant/releases/latest/download/FULATO.apk" target="_blank" rel="noreferrer">FULATO.apk</a> once to finish upgrading.
          </p>
        )}
        {info?.applied_now && (
          <p className="text-[12px] font-medium text-emerald-600 dark:text-emerald-300">Updated to v{info.latest_version}. Reloading…</p>
        )}
        {info?.error && !apply?.error && <p className="text-[12px] text-amber-600 dark:text-amber-300">{info.error}</p>}
        {apply?.running && (
          <div className="flex items-center gap-2 rounded-lg bg-[#2f7cf6]/10 border border-[#2f7cf6]/30 px-3 py-2 text-[12px] text-[#2f7cf6]">
            <Loader2 size={13} className="animate-spin shrink-0" /><span>{apply.step || 'Updating…'}</span>
          </div>
        )}
        {apply?.done && <p className="text-[12px] font-medium text-emerald-600 dark:text-emerald-300">{apply.step || 'Update installed. Restart FULATO to finish.'}</p>}
        {apply?.error && <p className="text-[12px] text-rose-600 dark:text-rose-300">{apply.error}</p>}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-[12px] text-[var(--text-3)]">
            {info?.update_available ? `Version v${info.latest_version} is ready` : `Running FULATO v${info?.current_version || APP_VERSION}`}
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            <button type="button" className="btn !h-8 !px-3 text-xs" disabled={busy || !!apply?.running} onClick={() => check(true)}>
              {busy ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}Check for updates
            </button>
            {info?.update_available && !standalone && isAdmin && (
              <button type="button" className="btn btn-primary !h-8 !px-3 text-xs" disabled={busy || !!apply?.running} onClick={installNow}>
                <Download size={12} />Update to v{info.latest_version}
              </button>
            )}
            {info?.update_available && (isNative || standalone) && (
              <a className="btn btn-primary !h-8 !px-3 text-xs" href={info.release_url} target="_blank" rel="noreferrer">
                <ExternalLink size={12} />What&apos;s new in v{info.latest_version}
              </a>
            )}
          </div>
        </div>
      </div>
    </Section>
  )
}

function General({ say, goKeys, goPlugins, onOpenTranslate }: { say: (t: string) => void; goKeys: () => void; goPlugins: () => void; onOpenTranslate: () => void }) {
  const local = useStore((s) => s.local)
  const conn = useStore((s) => s.conn)
  const standalone = isStandaloneConn(conn)
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const [s, setS] = useState<S | null>(null)
  const [names, setNames] = useState('')
  const [pair, setPair] = useState<{
    code: string; lan: boolean; tls?: boolean; port?: number; addresses: string[]; remote?: string[]
    fingerprint?: string; fingerprint_hex?: string; cert_expires?: string
  } | null>(null)
  const [qr, setQr] = useState('')
  const [copiedFp, setCopiedFp] = useState(false)
  const loadPair = async (renew = false) => {
    if (!local || !isAdmin) return  // pairing details are admin-only (403 for others)
    const p = await api('/api/pair' + (renew ? '?renew=1' : ''))
    setPair(p)
    if (p.addresses[0]) {
      const fpQuery = p.fingerprint_hex ? `&fp=${encodeURIComponent(p.fingerprint_hex)}` : ''
      setQr(await QRCode.toDataURL(`https://${p.addresses[0]}/?token=${p.code}${fpQuery}`, { margin: 1, width: 180 }))
    }
  }
  const copyFingerprint = async () => {
    if (!pair?.fingerprint) return
    try {
      await navigator.clipboard.writeText(pair.fingerprint)
      setCopiedFp(true)
      setTimeout(() => setCopiedFp(false), 2000)
    } catch {}
  }
  useEffect(() => { api<S>('/api/settings').then((v) => { setS(v); setNames((v.call_names || []).join(', ')) }).catch((e) => say(String(e))); loadPair().catch(() => {}) }, [])
  const up = (p: Partial<S>) => setS((o) => (o ? { ...o, ...p } : o))
  const payload = (x: S, n: string) => ({ ...(x.pc_access ? { pc_access: true } : {}), call_names: n.split(',').map((w) => w.trim()).filter(Boolean), companion: x.companion, companion_minutes: x.companion_minutes, interrupt: x.interrupt !== false, anywhere: x.anywhere !== false, screen_helper: x.screen_helper, screen_minutes: x.screen_minutes, allow_commands: x.allow_commands, user_title: x.user_title,
    mode: x.mode, lan: x.lan, llm: x.llm, en_voice: x.en_voice, online: x.online,
    voice_rate: x.voice_rate ?? 8, voice_gain: x.voice_gain ?? 100, premium_voice: !!x.premium_voice })
  // What was last loaded or saved; the Save bar appears as soon as anything differs from it.
  const [saved, setSaved] = useState<{ s: S; names: string } | null>(null)
  useEffect(() => { if (s && !saved) setSaved({ s, names }) }, [s])
  const dirty = !!(s && saved && JSON.stringify(payload(s, names)) !== JSON.stringify(payload(saved.s, saved.names)))
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; text: string; t: number } | null>(null)  // what the server last answered
  useEffect(() => { if (result?.ok) { const h = setTimeout(() => setResult(null), 3500); return () => clearTimeout(h) } }, [result])
  const save = async () => {
    if (!s || busy) return
    setBusy(true); setResult(null)
    try {
      const v = await post('/api/settings', payload(s, names))
      const n = (v.call_names || []).join(', ')
      setS(v); setNames(n); setSaved({ s: v, names: n })
      useStore.getState().set({ mode: v.mode, pcAccess: v.pc_access, pcLocked: v.pc_access_locked })
      setResult({ ok: true, text: 'Saved', t: Date.now() })
      setTimeout(() => loadPair().catch(() => {}), 1500)
    } catch (e: any) { setResult({ ok: false, text: String(e.message || e), t: Date.now() }) }
    finally { setBusy(false) }
  }
  const discard = () => { if (saved) { setS(saved.s); setNames(saved.names) } }
  useEffect(() => {  // Ctrl+S saves
    const k = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); if (dirty) save() } }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  })
  if (!s) return <p className="text-[var(--text-3)]">Loading…</p>
  if (!isAdmin) return (
    <div className="space-y-6">
      <ReplyLanguageCard value={s.reply_language || 'auto'} onChange={(v) => up({ reply_language: v })} say={say} onOpenTranslate={onOpenTranslate} />
      <MemoryList />
      {!standalone && <PluginsQuickBanner goPlugins={goPlugins} />}
      <SyncCard />
      {standalone && <RemotePcClientCard />}
      <PersonalizationAndSync say={say} />
      <SoftwareUpdateCard say={say} />
      <button type="button" onClick={() => useStore.getState().set({ about: 'about' })}
        className="stg-card w-full flex items-center gap-3 p-3.5 hover:border-[var(--border-2)] text-left transition">
        <span className="stg-icon-badge"><Info size={14} /></span>
        <div className="min-w-0 flex-1">
          <div className="text-[13.5px] font-semibold text-[var(--text-1)]">About {useStore.getState().site.brand}</div>
          <div className="text-[11.5px] text-[var(--text-3)]">
            {standalone ? 'Standalone API Mode · Manage keys in API Keys' : 'fulato.com · Private AI Workspace'}
          </div>
        </div>
        <span className="stg-badge font-mono shrink-0">v{APP_VERSION}</span>
        <ChevronRight size={15} className="text-[var(--text-3)] shrink-0" />
      </button>
    </div>
  )
  const groups = [...new Set(s.choices.api_models.map((m) => m.group))]
  return (
    <div className="space-y-6">
      <ReplyLanguageCard value={s.reply_language || 'auto'} onChange={(v) => up({ reply_language: v })} say={say} onOpenTranslate={onOpenTranslate} />

      <Section
        icon={Sparkles}
        title="AI Brain"
        subtitle="Select how FULATO routes requests between cloud APIs and local models."
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5" role="radiogroup" aria-label="Mode">
          {([
            ['auto', 'Auto', 'Online with internet, offline fallback', Sparkles],
            ['online', 'Online', 'Always use connected API models', Globe],
            ['offline', 'Offline', 'Only on this PC, zero internet', Cpu],
          ] as const).map(([m, l, d, Icon]) => {
            const active = s.mode === m
            return (
              <button
                key={m}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => up({ mode: m })}
                className={`stg-mode-tile ${active ? 'is-active' : ''}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className={`inline-flex items-center gap-1.5 text-[13.5px] font-semibold ${active ? 'text-[#2f7cf6]' : 'text-[var(--text-1)]'}`}>
                    <Icon size={14} />{l}
                  </span>
                  {active && <Check size={14} className="text-[#2f7cf6] shrink-0" />}
                </div>
                <div className="text-[11.5px] text-[var(--text-3)] leading-snug">{d}</div>
              </button>
            )
          })}
        </div>
        <div className="stg-card p-4 space-y-3.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Row label="Online model" hint="Used in Auto (with internet) or Online mode.">
              <select className="field" value={s.online.llm || ''} onChange={(e) => up({ online: { ...s.online, llm: e.target.value } })}>
                <option value="">Same as offline model</option>
                {groups.map((g) => <optgroup key={g} label={g}>
                  {s.choices.api_models.filter((m) => m.group === g).map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
                </optgroup>)}
                <optgroup label="On this PC (Ollama)">{s.choices.models.filter((m) => !m.includes('embed')).map((m) => <option key={m} value={m}>{m}</option>)}</optgroup>
              </select>
            </Row>
            <Row label="Offline model" hint="Runs locally on this PC without internet.">
              <select className="field" value={s.llm} onChange={(e) => up({ llm: e.target.value })}>
                {[s.llm, ...s.choices.models.filter((m) => m !== s.llm && !m.includes('embed'))].map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </Row>
          </div>
          {!s.choices.api_models.length ? (
            <div className="flex flex-wrap items-center gap-3 rounded-xl bg-[#2f7cf6]/10 border border-[#2f7cf6]/25 p-3">
              <KeyRound size={17} className="text-[#2f7cf6] shrink-0" />
              <span className="text-[12.5px] text-[var(--text-1)] flex-1 min-w-[180px]">
                No API key yet. Add a free Gemini, Groq, OpenRouter, GitHub Models, or Cerebras key — no 25 GB download needed.
              </span>
              <button type="button" className="btn btn-primary !h-8 !px-3 text-xs shrink-0" onClick={goKeys}>Add API key</button>
            </div>
          ) : (
            <div className="flex items-center justify-between pt-1 border-t border-[var(--border-1)]">
              <span className="text-[11.5px] text-[var(--text-3)]">{s.choices.api_models.length} connected API models ready</span>
              <button type="button" className="text-[12px] font-medium text-[#2f7cf6] hover:underline inline-flex items-center gap-1" onClick={goKeys}>
                <KeyRound size={12} />Manage API keys
              </button>
            </div>
          )}
        </div>
      </Section>

      <Section
        icon={Volume2}
        title="Voice & Audio"
        subtitle="Configure speech voices, speaking speed, and output volume."
      >
        <div className="stg-card p-4 space-y-3.5">
          <Row label="Offline English voice">
            <select className="field" value={s.en_voice} onChange={(e) => up({ en_voice: e.target.value })}>
              {s.choices.en_voices.map((v) => <option key={v} value={v}>{voiceName(v)}</option>)}
            </select>
          </Row>
          <div className="divide-y divide-[var(--border-1)] border-t border-[var(--border-1)] pt-1">
            <SwitchRow
              title="Natural online voices"
              desc="Used automatically when online. Languages without an offline voice always use them."
              on={!!s.online.voices}
              set={(v) => up({ online: { ...s.online, voices: v } })}
              label="Online voices"
            />
            <SwitchRow
              title="Premium expressive voice"
              desc="Uses Gemini natural speech when online (requires a Gemini API key)."
              on={!!s.premium_voice}
              set={(v) => up({ premium_voice: v })}
              label="Premium voice"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-3 border-t border-[var(--border-1)]">
            <label className="block space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12.5px] font-medium text-[var(--text-2)]">Speaking speed</span>
                <span className="stg-badge font-mono tabular-nums">{(s.voice_rate ?? 8) > 0 ? '+' : ''}{s.voice_rate ?? 8}%</span>
              </div>
              <input type="range" min={-20} max={40} step={2} className="stg-range" value={s.voice_rate ?? 8} onChange={(e) => up({ voice_rate: +e.target.value })} />
            </label>
            <label className="block space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12.5px] font-medium text-[var(--text-2)]">Loudness</span>
                <span className="stg-badge font-mono tabular-nums">{s.voice_gain ?? 100}%</span>
              </div>
              <input type="range" min={50} max={200} step={5} className="stg-range" value={s.voice_gain ?? 100} onChange={(e) => up({ voice_gain: +e.target.value })} />
            </label>
          </div>
        </div>
      </Section>

      <Section
        icon={Mic}
        title="Assistant & Wake Word"
        subtitle="Customize how you call the assistant and how it addresses you."
      >
        <div className="stg-card p-4 space-y-3.5">
          <div className="flex items-center gap-3 rounded-xl bg-[var(--surface-2)] border border-[var(--border-1)] px-3.5 py-2.5">
            <span className="w-9 h-9 rounded-xl grid place-items-center bg-[#2f7cf6]/15 text-[#2f7cf6] font-bold text-sm shrink-0">
              {(s.name || '?')[0].toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-[13.5px] font-semibold text-[var(--text-1)] truncate">
                Wake name: “{s.name.charAt(0) + s.name.slice(1).toLowerCase()}”
              </div>
              <div className="text-[11.5px] text-[var(--text-3)]">Say it to start talking in any language.</div>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Row label="Extra wake names" hint="Comma-separated, e.g. Jarvis, Buddy">
              <input className="field" value={names} onChange={(e) => setNames(e.target.value)} placeholder="Jarvis, Buddy" />
            </Row>
            <Row label="Call me" hint="How the assistant addresses you (e.g. your first name)">
              <input className="field" value={s.user_title} onChange={(e) => up({ user_title: e.target.value })} />
            </Row>
          </div>
          <div className="pt-2 border-t border-[var(--border-1)]">
            <MicToggle />
          </div>
        </div>
      </Section>

      <MemoryList />
      {!standalone && <PluginsQuickBanner goPlugins={goPlugins} />}
      <SyncCard />
      {!standalone && <><FolderBrainCard /><RemoteDevicesCard /></>}
      <OfflineModelsCard goKeys={goKeys} say={say} />

      <Section
        icon={Terminal}
        title="Computer Access & Automation"
        subtitle="Control how FULATO interacts with apps, windows, and local tools."
      >
        <div className="stg-card p-4 divide-y divide-[var(--border-1)]">
          {s.pc_access_locked ? (
            <div className="flex items-start gap-3 py-1 pb-3">
              <span className="w-8 h-8 rounded-lg bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 grid place-items-center shrink-0 mt-0.5">
                <Lock size={15} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-semibold text-emerald-600 dark:text-emerald-300">Full PC access granted permanently</div>
                <p className="text-[12px] text-[var(--text-3)] leading-snug mt-0.5">
                  Can open apps, switch windows, press keys, type, and control media even when minimized. Remains active until uninstalled.
                </p>
              </div>
            </div>
          ) : (
            <SwitchRow
              title="Full PC access"
              desc="Allow opening apps, switching windows, typing, and media controls. Once saved, stays active until uninstalled."
              on={s.pc_access}
              set={(v) => v && confirm('Give full PC access permanently? It stays on until the app is uninstalled.') && up({ pc_access: true })}
              label="Computer access"
            />
          )}
          <SwitchRow
            title="Run programs & scripts"
            desc="Let skills run local tools and write files (needed for coding skills). Dangerous commands remain blocked."
            on={s.allow_commands}
            set={(v) => up({ allow_commands: v })}
            label="Run programs"
          />
        </div>
      </Section>

      <Section
        icon={Heart}
        title="Companion & Awareness"
        subtitle="Proactive greetings, natural interruption, and optional screen tips."
      >
        <div className="stg-card p-4 divide-y divide-[var(--border-1)]">
          <div className="space-y-3 pb-2.5">
            <SwitchRow
              title="Proactive companion"
              desc="Time-of-day greetings, check-ins, and short notes. Quiet automatically at night (11 PM–7 AM) and while speaking."
              on={s.companion}
              set={(v) => up({ companion: v })}
              label="Companion"
            />
            {s.companion && (
              <Row label="Check-in interval">
                <select className="field" value={s.companion_minutes} onChange={(e) => up({ companion_minutes: +e.target.value })}>
                  {[20, 30, 45, 60, 90, 120, 180].map((m) => <option key={m} value={m}>About every {m < 60 ? `${m} minutes` : `${m / 60} hour${m > 60 ? 's' : ''}`}</option>)}
                </select>
              </Row>
            )}
          </div>
          <SwitchRow
            title="Stop speaking when I talk"
            desc="Interrupt a spoken reply anytime by starting to talk. Turn off in loud rooms."
            on={s.interrupt !== false}
            set={(v) => up({ interrupt: v })}
            label="Stop when I talk"
          />
          <SwitchRow
            title="On-device screen helper"
            desc="Checks your screen periodically (locally on this PC only) and flags potential issues or shortcuts."
            on={s.screen_helper}
            set={(v) => up({ screen_helper: v })}
            label="Screen helper"
          />
        </div>
      </Section>

      {local && (
        <Section icon={Keyboard} title="In any app" subtitle="Shortcuts that work in Word, Chrome, WhatsApp and every other program while FULATO is open.">
          <div className="stg-card p-4 divide-y divide-[var(--border-1)]">
            <SwitchRow title="Use FULATO in other apps" desc="Reads only the text you selected, and only when you press a shortcut." on={s.anywhere !== false} set={(v) => up({ anywhere: v })} label="Use FULATO in other apps" />
            {([['Alt+Space', 'Select text first: FULATO rewrites, translates or answers it, and puts the result back.'], ['Ctrl+Alt+D', 'Dictation: say it, and FULATO writes it where your cursor is. Press again to stop.']] as const).map(([k, what]) => (
              <div key={k} className={`flex items-start gap-3 py-2.5 text-[12.5px] ${s.anywhere === false ? 'opacity-50' : ''}`}>
                <kbd className="shrink-0 w-[92px] text-center rounded-md border border-[var(--border-1)] bg-[var(--surface-2)] px-2 py-1 text-[11.5px] font-medium text-[var(--text-1)]">{k}</kbd>
                <span className="text-[var(--text-2)] leading-snug pt-0.5">{what}</span>
              </div>
            ))}
          </div>
        </Section>
      )}

      {local && (
        <Section
          icon={Wifi}
          title="Phone Pairing (Wi-Fi TLS)"
          subtitle="Pair your phone over encrypted local HTTPS/WSS with SHA-256 pinning."
          right={pair?.tls ? <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"><Lock size={11} />TLS Encrypted</span> : null}
        >
          <div className="stg-card p-4 space-y-3.5">
            <SwitchRow
              title="Allow phone connections (HTTPS/WSS)"
              desc="Share this PC workspace securely with the FULATO Android app on your network."
              on={s.lan}
              set={(v) => up({ lan: v })}
              label="LAN"
            />
            {s.lan && pair && (
              <div className="space-y-3 pt-3 border-t border-[var(--border-1)]">
                <div className="flex flex-col sm:flex-row gap-4 items-center sm:items-start">
                  {qr && <img src={qr} alt="Phone pairing QR code" className="rounded-xl w-32 h-32 bg-white p-1.5 border border-[var(--border-1)] shadow-xs shrink-0" />}
                  <div className="space-y-1.5 text-sm min-w-0 flex-1 text-center sm:text-left">
                    <div className="text-[11.5px] font-medium text-[var(--text-3)]">Pair code</div>
                    <div className="hud-title text-2xl font-bold text-[#2f7cf6] tracking-wider">{pair.code}</div>
                    <div className="text-[11.5px] font-medium text-[var(--text-3)] pt-1">Encrypted address</div>
                    {pair.addresses.map((a) => (
                      <div key={a} className="font-mono text-[12px] text-[var(--text-1)] select-text break-all">
                        https://{a}<span className="font-sans text-[11px] text-[var(--text-3)]"> {pair.remote?.includes(a) ? '· from anywhere' : '· same Wi-Fi'}</span>
                      </div>
                    ))}
                    <button type="button" className="btn !h-7 !px-2.5 text-xs mt-1.5" onClick={() => loadPair(true)}>
                      <RefreshCw size={11} />New code
                    </button>
                  </div>
                </div>
                {pair.fingerprint && (
                  <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11.5px] font-medium text-[var(--text-2)]">SHA-256 certificate fingerprint</span>
                      <button type="button" className="btn !h-7 !px-2 text-xs" onClick={copyFingerprint}>
                        {copiedFp ? <><Check size={12} />Copied</> : <><Copy size={12} />Copy</>}
                      </button>
                    </div>
                    <div className="font-mono text-[11px] leading-relaxed text-[var(--text-1)] break-all select-text">{pair.fingerprint}</div>
                    <p className="text-[11px] text-[var(--text-3)]">Verify this fingerprint once on your phone so Wi-Fi traffic stays pinned to this PC.</p>
                  </div>
                )}
              </div>
            )}
            {s.lan && !pair?.lan && <p className="text-xs text-amber-600 dark:text-amber-300">Press Save below to activate LAN access.</p>}
          </div>
        </Section>
      )}

      <PersonalizationAndSync say={say} />
      <SoftwareUpdateCard say={say} />
      {isNative && <PhoneWake />}
      {isNative && <PcLinkCard say={say} />}
      {isNative && !isStandaloneConn(useStore.getState().conn) && (
        <div className="grid gap-2">
          <button type="button" className="btn w-full" onClick={() => { Wake.stop().catch(() => {}); localStorage.removeItem('conn'); location.reload() }}>
            Use the phone on its own
          </button>
          <button type="button" className="btn w-full" onClick={() => { Wake.stop().catch(() => {}); clearTlsPin().catch(() => {}); forgetPc(); localStorage.removeItem('conn'); location.reload() }}>
            Disconnect from PC
          </button>
        </div>
      )}

      <button
        type="button"
        onClick={() => useStore.getState().set({ about: 'about' })}
        className="stg-card w-full flex items-center gap-3 p-3.5 hover:border-[var(--border-2)] text-left transition group"
      >
        <span className="stg-icon-badge"><Info size={14} /></span>
        <div className="min-w-0 flex-1">
          <div className="text-[13.5px] font-semibold text-[var(--text-1)]">About {useStore.getState().site.brand}</div>
          <div className="text-[11.5px] text-[var(--text-3)]">fulato.com · Open-source MIT license</div>
        </div>
        <span className="stg-badge font-mono shrink-0">v{APP_VERSION}</span>
        <ChevronRight size={15} className="text-[var(--text-3)] group-hover:text-[#2f7cf6] group-hover:translate-x-0.5 transition shrink-0" />
      </button>

      <div className="sticky -bottom-6 z-20 -mx-4 lg:-mx-6 px-4 lg:px-6 pt-3 pb-4 stg-content border-t border-[var(--border-1)]">
        <div className="stg-card px-3.5 py-2.5">
          {dirty || busy || (result && !result.ok) ? (
            <div className="flex items-center gap-2" role="status" aria-live="polite">
              <span className={`w-2 h-2 rounded-full shrink-0 ${busy ? 'bg-[#5b9dff] motion-safe:animate-pulse' : result && !result.ok ? 'bg-rose-500' : 'bg-amber-500'}`} />
              <span className={`text-sm flex-1 min-w-0 truncate ${result && !result.ok && !busy ? 'text-rose-600 dark:text-rose-300' : 'text-[var(--text-1)]'}`} title={result?.text}>
                {busy ? 'Saving…' : result && !result.ok ? `Couldn't save: ${result.text}` : 'Unsaved changes'}</span>
              <button type="button" className="btn !h-9 !px-3 text-[13px]" onClick={() => { discard(); setResult(null) }} disabled={busy}><RotateCcw size={14} />Discard</button>
              <button type="button" className="btn btn-primary !h-9 !px-4 text-[13px]" onClick={save} disabled={busy} title="Save (Ctrl+S)">
                {busy ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />}{result && !result.ok ? 'Retry' : 'Save'}</button>
            </div>
          ) : result?.ok ? <div role="status" className="text-[12.5px] text-emerald-600 dark:text-emerald-300 text-center flex items-center justify-center gap-1.5 font-medium"><Check size={14} />Saved</div>
            : <div className="text-[12px] text-[var(--text-3)] text-center">All settings saved</div>}
        </div>
      </div>
    </div>
  )
}

// ── Skills ───────────────────────────────────────────────────────────────────
function Skills({ say }: { say: (t: string) => void }) {
  const isAdmin = useStore((st) => st.user?.role === 'admin')
  const [d, setD] = useState<{ skills: Skill[] } | null>(null)
  const [src, setSrc] = useState('')
  const [busy, setBusy] = useState(false)
  const [teach, setTeach] = useState(false)
  const [f, setF] = useState({ name: '', description: '', body: '' })
  const [skillQuery, setSkillQuery] = useState('')
  const [skillFilter, setSkillFilter] = useState<'all' | 'built-in' | 'library'>('all')
  const load = () => api('/api/skills').then(setD).catch((e) => say(String(e)))
  useEffect(() => { load() }, [])
  const running = d?.skills.some((s) => s.job?.running)
  useEffect(() => { if (!running) return; const t = setInterval(load, 1500); return () => clearInterval(t) }, [running])
  const act = async (fn: () => Promise<any>, ok: string) => {
    try { const r = await fn(); if (r?.skills) setD(r); say(ok) } catch (e: any) { say(String(e.message || e)) }
  }
  const install = async () => {
    if (!src.trim()) return
    setBusy(true)
    await act(async () => { const r = await post('/api/skills/install', { source: src.trim() }); setSrc(''); return r }, 'Skill added ✓')
    setBusy(false)
  }
  const create = () => act(async () => { const r = await post('/api/skills/create', f); setTeach(false); setF({ name: '', description: '', body: '' }); return r }, 'Skill learned ✓')
  if (!d) return <p className="text-[var(--text-3)]">Loading…</p>
  return (
    <div className="space-y-5">
      {isAdmin ? <>
      <Section title="Add a skill">
        <div className="stg-card p-3.5 space-y-2.5">
          <div className="flex gap-2">
            <input className="field min-w-0" placeholder="GitHub link (github.com/owner/repo) or a folder path" value={src}
              onChange={(e) => setSrc(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && install()} />
            <button className="btn btn-primary shrink-0" onClick={install} disabled={busy}>{busy ? <Loader2 size={16} className="animate-spin" /> : <GitBranch size={16} />}Add</button>
          </div>
          <p className="text-[11.5px] text-[var(--text-3)]">Any repo with SKILL.md files works. Its agents are added too. Repos without skills are learned from their README.</p>
          {!teach ? <button className="btn w-full" onClick={() => setTeach(true)}><Plus size={16} />Teach a new skill</button> : (
            <div className="space-y-2 pt-1">
              <input className="field" placeholder="Skill name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
              <input className="field" placeholder="When to use it (one line)" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
              <textarea className="field min-h-32" placeholder="Step-by-step instructions…" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
              <div className="flex gap-2"><button className="btn btn-primary flex-1" onClick={create}><Save size={16} />Save skill</button>
                <button className="btn" onClick={() => setTeach(false)}>Cancel</button></div>
            </div>
          )}
        </div>
      </Section>
      </> : <p className="text-[13px] text-[var(--text-3)]">Skills are installed and managed by the owner. Ask in chat and the assistant uses the right one.</p>}
      <Section title={`Skills (${d.skills.length})`} right={<button className="p-1 text-[var(--text-3)] hover:text-[var(--text-1)]" onClick={load} aria-label="Refresh skills"><RefreshCw size={14} /></button>}>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-1.5">
            {([['all', 'All'], ['built-in', 'Built-in'], ['library', 'Library']] as const).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setSkillFilter(id)}
                className={`h-8 px-3 rounded-full text-[12px] font-medium border transition-colors ${
                  skillFilter === id
                    ? 'border-[#2f7cf6] bg-[#2f7cf6]/12 text-[#2f7cf6]'
                    : 'border-[var(--border-1)] bg-[var(--surface-1)] text-[var(--text-2)] hover:text-[var(--text-1)]'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="relative flex-1 min-w-[160px]">
            <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-3)] pointer-events-none" />
            <input
              type="search"
              className="field !min-h-8 !h-8 !pl-8 !text-[12.5px]"
              placeholder="Search skills…"
              value={skillQuery}
              onChange={(e) => setSkillQuery(e.target.value)}
            />
          </div>
        </div>
        <div className="space-y-2.5">
          {d.skills.filter((s) => {
            if (skillFilter === 'built-in' && s.source !== 'built-in') return false
            if (skillFilter === 'library' && s.source === 'built-in') return false
            const q = skillQuery.trim().toLowerCase()
            return !q || `${s.title} ${s.id} ${s.description}`.toLowerCase().includes(q)
          }).map((s) => {
            const need = s.requirements.filter((r) => !r.installed)
            const mb = need.reduce((a, r) => a + (r.size_mb || 0), 0)
            const j = s.job
            return (
              <div key={s.id} className="stg-card p-3.5 space-y-2">
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-[var(--text-1)] text-[14px] break-words">{s.title}</div>
                    <div className="mt-1.5 flex flex-wrap gap-1.5 text-[11px]">
                      <span className="stg-badge !rounded-md">{s.source === 'built-in' ? 'Built-in' : s.source.startsWith('catalog') || s.id.startsWith('cct-') ? 'Library' : 'Added'}</span>
                      {s.category && <span className="stg-badge !rounded-md capitalize">{s.category}</span>}
                      <span className={`px-2 py-0.5 rounded-md font-medium ${s.enabled ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-300' : 'stg-badge !rounded-md'}`}>{s.enabled ? 'On' : 'Off'}</span>
                      {!s.trusted && s.source !== 'built-in' && <span className="px-2 py-0.5 rounded-md font-medium bg-amber-500/15 text-amber-600 dark:text-amber-300">Not trusted</span>}
                    </div>
                  </div>
                  {s.installed
                    ? <span className="text-[11.5px] font-medium text-emerald-600 dark:text-emerald-300 flex items-center gap-1 shrink-0"><Check size={13} />Installed</span>
                    : j?.running ? <span className="text-[11.5px] text-sky-300 flex items-center gap-1 shrink-0"><Loader2 size={12} className="animate-spin" />Downloading</span>
                      : <button className="btn !h-8 !px-2.5 text-xs shrink-0" onClick={() => act(() => post(`/api/skills/${s.id}/download`, {}), 'Download started')}>
                        <Download size={12} />Download{mb ? ` ${mb >= 1024 ? (mb / 1024).toFixed(1) + ' GB' : Math.round(mb) + ' MB'}` : ''}</button>}
                </div>
                <Desc text={s.description} />
                {s.requirements.length > 0 && <div className="flex flex-wrap gap-1.5 pt-0.5">
                  {s.requirements.map((r) => <span key={r.label} className={`text-[11px] px-2 py-0.5 rounded-md border ${r.installed ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300' : 'border-amber-500/35 bg-amber-500/10 text-amber-300'}`}>{r.installed ? '✓' : '↓'} {r.label}</span>)}
                </div>}
                {j && (j.running || j.error) && <div className="space-y-1">
                  {j.running && <div className="h-1.5 bg-slate-500/20 rounded overflow-hidden"><div className="h-full bg-[#3b82f6] transition-all" style={{ width: `${j.total_mb ? Math.min(100, (j.done_mb / j.total_mb) * 100) : 30}%` }} /></div>}
                  <div className={`text-[11px] ${j.error ? 'text-rose-300' : 'text-[var(--text-3)]'}`}>{j.error || j.step}</div>
                </div>}
                {isAdmin && <div className="flex flex-wrap items-center gap-x-4 gap-y-2 pt-1 border-t border-[var(--border-1)] text-xs text-[var(--text-2)]">
                  <span className="flex items-center gap-2"><Toggle on={s.enabled} set={(v) => act(() => post(`/api/skills/${s.id}`, { enabled: v }), v ? 'Enabled' : 'Disabled')} label="Enabled" />Enabled</span>
                  <span className="flex items-center gap-2" title="Trusted skills may run their own scripts"><Toggle on={s.trusted} set={(v) => act(() => post(`/api/skills/${s.id}`, { trusted: v }), v ? 'Trusted' : 'Not trusted')} label="Trusted" />Trusted</span>
                  <SkillCheck id={s.id} />
                  <div className="flex-1" />
                  {s.source !== 'built-in' && <button className="inline-flex items-center gap-1 h-8 px-2 rounded-md text-[var(--text-3)] hover:text-rose-300 hover:bg-rose-500/10" title="Remove" aria-label={`Remove ${s.title}`}
                    onClick={() => confirm(`Remove ${s.title}?`) && act(() => api(`/api/skills/${s.id}`, { method: 'DELETE' }), 'Removed')}><Trash2 size={14} /></button>}
                </div>}
              </div>
            )
          })}
        </div>
      </Section>
    </div>
  )
}

/** Imported text sometimes carries the two characters "\n" instead of a line break. */
const clean = (t?: string) => (t || '').replace(/\\r\\n|\\n/g, '\n').replace(/\\t/g, '  ')

/** A description that shows two lines and opens fully on request. */
/** "Test" for an agent: a small real task with its own model. */
function AgentTest({ id }: { id: string }) {
  const [r, setR] = useState<{ ok: boolean; verdict: string; reply: string; model: string; ms: number } | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => { setBusy(true); setR(null); try { setR(await post(`/api/agents/${id}/test`, {})) } catch (e: any) { setR({ ok: false, verdict: String(e.message || e), reply: '', model: '', ms: 0 }) } finally { setBusy(false) } }
  return <>
    <button className="btn !h-8 !px-3 text-xs" disabled={busy} onClick={run} title="Give the agent a small real task">{busy ? <Loader2 size={13} className="animate-spin" /> : null}Test</button>
    {r && <div className="basis-full order-last mt-1 stg-card p-2.5 text-[12.5px] space-y-1">
      <div className={r.ok ? 'text-emerald-300' : 'text-rose-300'}>{r.ok ? '✓' : '✗'} {r.verdict}{r.model ? <span className="text-[var(--text-3)]"> · {r.model} · {(r.ms / 1000).toFixed(1)} s</span> : null}</div>
      {r.reply && <div className="text-[var(--text-2)] whitespace-pre-wrap break-words" dir="auto">{r.reply}</div>}
    </div>}
  </>
}

/** "Check" for a skill: looks at its folder without running anything. */
function SkillCheck({ id }: { id: string }) {
  const [r, setR] = useState<{ ok: boolean; checks: { check: string; ok: boolean; note: string }[]; available_to_ai: boolean; note: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => { setBusy(true); try { setR(await post(`/api/skills/${id}/check`, {})) } catch (e: any) { toast(String(e.message || e), false) } finally { setBusy(false) } }
  return <>
    <button className="inline-flex items-center gap-1 h-8 px-2 rounded-md text-[var(--text-2)] hover:text-[var(--text-1)] hover:bg-[var(--surface-2)]" disabled={busy} onClick={run} title="Check that this skill is complete and ready">{busy ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}Check</button>
    {r && <div className="basis-full order-last stg-card p-2.5 text-[12px] space-y-0.5">
      <div className={r.ok ? 'text-emerald-300' : 'text-amber-300'}>{r.ok ? 'Ready' : 'Needs attention'}{r.available_to_ai ? ' · the AI can use it' : ' · the AI cannot use it now'}</div>
      {r.checks.map((c, i) => <div key={i} className="flex gap-1.5"><span className={c.ok ? 'text-emerald-300' : 'text-rose-300'}>{c.ok ? '✓' : '✗'}</span><span className="text-[var(--text-1)]">{c.check}</span>{c.note && <span className="text-[var(--text-3)] truncate">· {c.note}</span>}</div>)}
      <div className="text-[var(--text-3)] pt-0.5">{r.note}</div>
    </div>}
  </>
}

type Mcp = { id: string; name: string; transport: 'stdio' | 'http'; command?: string; args?: string[]; url?: string; enabled: boolean; ask_first: boolean; headers: Record<string, string>; env: Record<string, string>
  status: { connected: boolean; error: string; server?: string; tools: { name: string; description: string }[] } }

/** Outside tool servers (Model Context Protocol). Owner only. */
function McpServers() {
  const [list, setList] = useState<Mcp[] | null>(null)
  const [f, setF] = useState<{ id?: string; name: string; transport: 'stdio' | 'http'; command: string; args: string; url: string; secret: string; secretKey: string } | null>(null)
  const [busy, setBusy] = useState('')
  const [res, setRes] = useState<Record<string, { ok: boolean; error?: string; tools: { name: string; description: string }[]; ms: number }>>({})
  const load = () => api<{ servers: Mcp[] }>('/api/mcp').then((r) => setList(r.servers)).catch(() => setList([]))
  useEffect(() => { load() }, [])
  const save = async () => {
    if (!f) return
    setBusy('save')
    try {
      const body: any = { id: f.id, name: f.name, transport: f.transport }
      if (f.transport === 'stdio') { body.command = f.command; body.args = f.args.match(/"[^"]*"|\S+/g)?.map((a) => a.replace(/^"|"$/g, '')) || [] } else body.url = f.url
      if (f.secretKey.trim() && f.secret) body[f.transport === 'stdio' ? 'env' : 'headers'] = { [f.secretKey.trim()]: f.secret }
      const s = await post('/api/mcp', body); setF(null); await load(); test(s.id)
    } catch (e: any) { toast(String(e.message || e), false) } finally { setBusy('') }
  }
  const test = async (id: string) => { setBusy(id); try { const r = await post(`/api/mcp/${id}/test`, {}); setRes((x) => ({ ...x, [id]: r })); load() } finally { setBusy('') } }
  const upd = async (m: Mcp, ch: Partial<Mcp>) => { try { await post('/api/mcp', { id: m.id, ...ch }); load() } catch (e: any) { toast(String(e.message || e), false) } }
  return (
    <Section title={`MCP servers${list ? ` (${list.length})` : ''}`} right={<button className="btn !h-8 !px-3 text-xs" onClick={() => setF({ name: '', transport: 'stdio', command: '', args: '', url: '', secret: '', secretKey: '' })}><Plus size={13} />Add</button>}>
      <p className="text-[12px] text-[var(--text-3)]">Give the assistant extra tools from Model Context Protocol servers. Only you can add or use them; customer accounts never see them. With “Ask first” on, every use waits for your OK on this PC. Add only servers you trust: a server program runs on this PC.</p>
      {f && <div className="stg-card p-3 space-y-2">
        <div className="flex gap-2"><input className="field flex-1" placeholder="Name, for example: files" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <select className="field !w-auto" value={f.transport} onChange={(e) => setF({ ...f, transport: e.target.value as any })}><option value="stdio">Program on this PC (stdio)</option><option value="http">Web address (HTTP)</option></select></div>
        {f.transport === 'stdio' ? <div className="flex gap-2"><input className="field !w-40" placeholder="Command: python, npx, uvx" value={f.command} onChange={(e) => setF({ ...f, command: e.target.value })} />
          <input className="field flex-1" placeholder="Arguments, for example: server.py" value={f.args} onChange={(e) => setF({ ...f, args: e.target.value })} /></div>
          : <input className="field" placeholder="https://example.com/mcp" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} />}
        <div className="flex gap-2"><input className="field !w-48" placeholder={f.transport === 'stdio' ? 'Secret setting name (optional)' : 'Header name, e.g. Authorization'} value={f.secretKey} onChange={(e) => setF({ ...f, secretKey: e.target.value })} />
          <input className="field flex-1" type="password" placeholder="Secret value (stored encrypted)" value={f.secret} onChange={(e) => setF({ ...f, secret: e.target.value })} /></div>
        <div className="flex justify-end gap-2"><button className="btn !h-8 !px-3 text-xs" onClick={() => setF(null)}>Cancel</button>
          <button className="btn btn-primary !h-8 !px-3 text-xs" disabled={busy === 'save'} onClick={save}>{busy === 'save' ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}Save and connect</button></div>
      </div>}
      {list === null ? <Loader2 size={15} className="animate-spin text-[var(--text-3)]" /> : !list.length && !f ? <p className="text-[12.5px] text-[var(--text-3)]">No MCP servers yet.</p> : list.map((m) => {
        const r = res[m.id], tools = r?.tools?.length ? r.tools : m.status.tools
        return <div key={m.id} className="stg-card p-3.5 space-y-2">
          <div className="flex items-start gap-2.5"><Plug size={16} className={`mt-0.5 ${m.status.connected ? 'text-emerald-300' : 'text-[var(--text-3)]'}`} />
            <div className="flex-1 min-w-0"><div className="font-semibold text-[14px] text-[var(--text-1)]">{m.name}</div>
              <div className="text-[11.5px] text-[var(--text-3)] truncate">{m.transport === 'stdio' ? `${m.command} ${(m.args || []).join(' ')}` : m.url}{Object.keys({ ...m.env, ...m.headers }).length ? ' · secret saved' : ''}</div></div></div>
          {r && !r.ok && <div className="text-[12px] text-rose-300 break-words">✗ {r.error}</div>}
          {(r?.ok || m.status.connected) && <div className="text-[12px] text-emerald-300">✓ Connected · {tools.length} tool{tools.length === 1 ? '' : 's'}{r ? ` · ${r.ms} ms` : ''}</div>}
          {!!tools.length && <div className="flex flex-wrap gap-1">{tools.map((t) => <span key={t.name} title={t.description} className="stg-badge !rounded-md">{t.name}</span>)}</div>}
          <div className="flex items-center gap-4 text-xs text-[var(--text-2)] flex-wrap pt-1 border-t border-[var(--border-1)]">
            <span className="flex items-center gap-2"><Toggle on={m.enabled} set={(v) => upd(m, { enabled: v })} label="Enabled" />Enabled</span>
            <span className="flex items-center gap-2" title="Every use waits for your OK on this PC"><Toggle on={m.ask_first} set={(v) => (v || confirm(`Let the assistant use ${m.name}'s tools without asking you each time? Uses from your phone or from Autopilot still ask.`)) && upd(m, { ask_first: v })} label="Ask first" />Ask first</span>
            <div className="flex-1" />
            <button className="btn !h-8 !px-3 text-xs" disabled={busy === m.id} onClick={() => test(m.id)}>{busy === m.id ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />}Test</button>
            <button aria-label={`Delete ${m.name}`} title="Delete" className="inline-flex items-center gap-1 h-8 px-2 rounded-md text-[var(--text-3)] hover:text-rose-300 hover:bg-rose-500/10"
              onClick={async () => { if (confirm(`Remove the MCP server "${m.name}"?`)) { await api(`/api/mcp/${m.id}`, { method: 'DELETE' }); load() } }}><Trash2 size={14} /></button>
          </div>
        </div>
      })}
    </Section>
  )
}

function Desc({ text }: { text?: string }) {
  const [open, setOpen] = useState(false)
  const t = clean(text).trim()
  if (!t) return null
  const long = t.length > 140 || t.includes('\n')
  return (
    <div>
      <p dir="auto" className={`bn text-[12.5px] text-[var(--text-2)] leading-relaxed whitespace-pre-line break-words ${open ? '' : 'line-clamp-2'}`}>{t}</p>
      {long && <button className="mt-0.5 py-1.5 text-[12px] font-medium text-sky-300 hover:underline" onClick={() => setOpen(!open)}>{open ? 'Show less →' : 'View details →'}</button>}
    </div>
  )
}

// ── Agents ───────────────────────────────────────────────────────────────────
function Agents({ say }: { say: (t: string) => void }) {
  const isAdmin = useStore((st) => st.user?.role === 'admin')
  const [agents, setAgents] = useState<Agent[] | null>(null)
  const [models, setModels] = useState<{ value: string; label: string }[]>([])
  const [f, setF] = useState<Partial<Agent> | null>(null)
  const load = () => api('/api/skills').then((r) => setAgents(r.agents)).catch((e) => say(String(e)))
  useEffect(() => {
    load()
    api<S>('/api/settings').then((s) => setModels([...s.choices.models.filter((m) => !m.includes('embed')).map((m) => ({ value: m, label: m })),
      ...s.choices.api_models.map((m) => ({ value: m.value, label: `${m.group}: ${m.label}` }))])).catch(() => {})
  }, [])
  const act = async (fn: () => Promise<any>, ok: string) => {
    try { const r = await fn(); if (r?.agents) setAgents(r.agents); say(ok) } catch (e: any) { say(String(e.message || e)) }
  }
  if (!agents) return <p className="text-[var(--text-3)]">Loading…</p>
  return (
    <div className="space-y-5">
      <Section title="AI agents">
        <p className="text-[12px] text-[var(--text-3)] leading-relaxed">An agent is a specialist with its own instructions and model. Make one active to change how the assistant behaves, or let the assistant hand tasks to it.</p>
        {!isAdmin ? <p className="text-[12.5px] text-[var(--text-3)]">Agents are added by the owner. Ask in chat, for example "ask the business analyst to…".</p>
          : !f ? <button className="btn btn-primary" onClick={() => setF({ name: '', description: '', instructions: '', model: '' })}><Plus size={15} />Add AI agent</button> : (
          <div className="stg-card p-3.5 space-y-2.5">
            <input className="field" placeholder="Name, e.g. Video Editor" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
            <input className="field" placeholder="What it is good at (one line)" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
            <textarea className="field min-h-32" placeholder="Instructions: role, style, rules, steps…" value={f.instructions} onChange={(e) => setF({ ...f, instructions: e.target.value })} />
            <select className="field" value={f.model || ''} onChange={(e) => setF({ ...f, model: e.target.value })}>
              <option value="">Model: same as the assistant</option>
              {models.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
            </select>
            <div className="flex gap-2">
              <button className="btn btn-primary flex-1" onClick={() => f.name?.trim() && act(async () => { const r = await post('/api/agents', f); setF(null); return r }, 'Agent saved ✓')}><Save size={15} />Save agent</button>
              <button className="btn" onClick={() => setF(null)}>Cancel</button>
            </div>
          </div>
        )}
      </Section>
      <Section title={`Agents (${agents.length})`} right={<button className="p-1 text-[var(--text-3)] hover:text-[var(--text-1)]" onClick={load} aria-label="Refresh agents"><RefreshCw size={14} /></button>}>
        {agents.length === 0 && <p className="text-sm text-[var(--text-3)]">No agents yet. Add one, or add a GitHub repo with agents in the Skills tab.</p>}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {agents.map((a) => (
            <div key={a.id} className={`stg-card p-3.5 space-y-2 flex flex-col justify-between ${a.active ? 'border-[#2563eb]/50 ring-1 ring-[#2563eb]/40' : ''}`}>
              <div className="space-y-2">
                <div className="flex items-start gap-2.5">
                  <span className={`w-9 h-9 rounded-xl grid place-items-center shrink-0 ${a.active ? 'bg-[#2563eb] text-white' : 'bg-[#2563eb]/12 text-[#2563eb]'}`}><Bot size={17} /></span>
                  <div className="flex-1 min-w-0">
                    <div className="font-semibold text-[14px] text-[var(--text-1)] break-words">{a.name}</div>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      <span className={a.active ? 'px-2 py-0.5 rounded-md text-[11px] font-medium bg-[#2563eb]/15 text-sky-300' : 'stg-badge !rounded-md'}>
                        {a.active ? 'Active now' : 'Specialist'}
                      </span>
                      {a.model && <span className="stg-badge !rounded-md truncate max-w-[160px]">{a.model}</span>}
                    </div>
                  </div>
                </div>
                {a.description && <Desc text={a.description} />}
              </div>
              {isAdmin && <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-[var(--border-1)]">
                <button className={`btn !h-8 !px-3 text-xs ${a.active ? 'btn-primary' : ''}`}
                  onClick={() => act(() => post('/api/agents/active', { id: a.active ? '' : a.id }), a.active ? 'Back to normal' : `${a.name} is active`)}>{a.active ? 'Active' : 'Use'}</button>
                <button className="btn !h-8 !px-3 text-xs" onClick={() => setF({ ...a, description: clean(a.description), instructions: clean(a.instructions) })}>Edit</button>
                <AgentTest id={a.id} />
                <div className="flex-1" />
                <button aria-label={`Delete ${a.name}`} title="Delete" className="inline-flex items-center gap-1 h-8 px-2 rounded-md text-[var(--text-3)] hover:text-rose-300 hover:bg-rose-500/10"
                  onClick={() => confirm(`Delete the agent "${a.name}"? This cannot be undone.`) && act(() => api(`/api/agents/${a.id}`, { method: 'DELETE' }), 'Deleted')}><Trash2 size={14} /></button>
              </div>}
            </div>
          ))}
        </div>
      </Section>
    </div>
  )
}

// ── APIs ─────────────────────────────────────────────────────────────────────
function Apis({ say }: { say: (t: string) => void }) {
  const [d, setD] = useState<Provs | null>(null)
  const [f, setF] = useState<{ id?: string; kind: string; name: string; base_url: string; api_key: string } | null>(null)
  const [busy, setBusy] = useState('')
  const [open, setOpen] = useState('')
  const [chat, setChat] = useState<Record<string, string>>({})
  const [t, setT] = useState<{ name: string; base_url: string; description: string; header: string; value: string } | null>(null)
  const [tres, setTres] = useState<Record<string, string>>({})
  const load = () => api<Provs>('/api/providers').then(setD).catch((e) => say(String(e)))
  useEffect(() => { load() }, [])
  if (!d) return <p className="text-[var(--text-3)]">Loading…</p>
  const pick = (kind: string) => setF({ kind, name: d.presets[kind].name, base_url: d.presets[kind].base_url, api_key: '' })
  const saveProv = async () => {
    if (!f) return
    setBusy('save')
    try {
      const r = await post('/api/providers', f)
      setD(r)
      if (r.test?.ok) { say(`Connected ✓ ${r.test.models.length} models`); setF(null); setOpen(r.id) } else say(`Saved, but the test failed: ${r.test?.error}`)
    } catch (e: any) { say(String(e.message || e)) }
    setBusy('')
  }
  const test = async (id: string) => {
    setBusy(id)
    try { const r = await post(`/api/providers/${id}/test`, {}); setD(r); say(r.test.ok ? `Working ✓ ${r.test.models.length} models (${r.test.ms} ms)` : `Failed: ${r.test.error}`) } catch (e: any) { say(String(e)) }
    setBusy('')
  }
  const tryModel = async (id: string, model: string) => {
    setChat((c) => ({ ...c, [id + model]: '…' }))
    const r = await post(`/api/providers/${id}/chat`, { model })
    setChat((c) => ({ ...c, [id + model]: r.ok ? `✓ ${r.reply} (${r.ms} ms)` : `✗ ${r.error}` }))
  }
  const preset = f ? d.presets[f.kind] : null
  return (
    <div className="space-y-5">
      {!d.member && <McpServers />}
      <Section title="AI providers (optional)">
        <p className="text-[12px] text-[var(--text-3)] leading-snug">Private per account. Tap <b className="text-[var(--text-2)]">Get key</b> to copy a key, then tap <b className="text-[var(--text-2)]">Add key</b>.{' '}
          <button type="button" className="text-[var(--accent-hi)] hover:underline" onClick={() => window.dispatchEvent(new CustomEvent('fulato:open-setup'))}>Show me step by step</button></p>
        {!f ? (<>
          <div className="grid gap-4 min-w-0">
            {([['free', 'Free API', 'Free tier (no card required)'], ['paid', 'Paid API', 'Pay as you go or trial credits']] as const).map(([tier, title, sub]) => (
              <div key={tier} className="min-w-0 space-y-2">
                <div className="flex items-center justify-between gap-2 px-0.5">
                  <h4 className="text-[13px] font-semibold text-[var(--text-1)]">{title}</h4>
                  <span className="stg-badge">{sub}</span>
                </div>
                <div className="stg-card min-w-0 divide-y divide-[var(--border-1)] overflow-hidden">
                  {Object.entries(d.presets).filter(([, p]) => p.tier === tier).map(([k, p]) => {
                    const mine = d.providers.find((x) => x.kind === k)
                    const [label, tone] = !mine ? ['No key', 'text-[var(--text-3)]'] : mine.models.length ? ['Connected', 'text-emerald-300'] : ['Key saved, not tested', 'text-amber-300']
                    return (
                      <div key={k} className="stg-card-row min-w-0 flex flex-wrap items-center gap-x-3 gap-y-2 px-3.5 py-2.5">
                        <ProviderLogo kind={k} />
                        <div className="min-w-[160px] flex-1">
                          <div className="flex flex-wrap items-center gap-x-2 leading-snug">
                            <span className="text-[13.5px] font-semibold text-[var(--text-1)] break-words">{p.name}</span>
                            <span className={`inline-flex items-center gap-1 text-[11.5px] font-medium ${tone}`}>
                              <span className="w-1.5 h-1.5 rounded-full bg-current" aria-hidden />{label}</span>
                          </div>
                          {p.note && <div className="text-[11.5px] text-[var(--text-3)] leading-snug">{p.note}</div>}
                        </div>
                        <div className="flex items-center gap-2.5 shrink-0 ml-auto">
                          {p.key_url && <a data-hit className="inline-flex items-center gap-1 text-xs font-medium text-sky-300 hover:underline whitespace-nowrap" href={p.key_url} target="_blank" rel="noreferrer" aria-label={`Get a key from ${p.name}`}>Get key <ExternalLink size={11} /></a>}
                          <button className={`btn !h-8 !px-3 text-xs whitespace-nowrap ${mine ? 'btn-primary' : ''}`} aria-label={`${mine ? 'Manage' : 'Add'} key for ${p.name}`}
                            onClick={() => mine ? setF({ id: mine.id, kind: mine.kind, name: mine.name, base_url: mine.base_url, api_key: '' }) : pick(k)}>
                            {mine ? 'Manage' : <><Plus size={12} />Add key</>}
                          </button>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11.5px] text-[var(--text-3)]">Other:</span>
            {Object.entries(d.presets).filter(([, p]) => p.tier === 'local' || !p.tier).map(([k, p]) => <button key={k} className="btn !h-8 !px-2.5 text-xs" onClick={() => pick(k)}><Plus size={11} />{p.name}</button>)}
          </div>
        </>) : (
          <div className="stg-card space-y-2.5 p-3.5">
            <div className="flex items-center gap-2.5">
              <ProviderLogo kind={f.kind} />
              <div className="text-[14px] font-semibold text-[var(--text-1)]">{f.name}</div>
            </div>
            <Row label={preset?.no_key ? 'API key (optional)' : 'Paste your API key'}>
              <input className="field font-mono text-xs" type="password" autoComplete="off" autoFocus spellCheck={false}
                placeholder={f.id ? 'Leave empty to keep the saved key' : 'Paste the key here'} value={f.api_key} onChange={(e) => setF({ ...f, api_key: e.target.value.trim() })} />
            </Row>
            {(preset?.tier === 'local' || !preset?.tier) && <>
              <Row label="Name"><input className="field" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Row>
              <Row label="Base URL" hint="OpenAI-compatible endpoint (…/v1)"><input className="field font-mono text-xs" value={f.base_url} onChange={(e) => setF({ ...f, base_url: e.target.value })} /></Row>
            </>}
            {preset?.key_url && <a className="inline-flex items-center gap-1 text-[11.5px] text-sky-300 underline" href={preset.key_url} target="_blank" rel="noreferrer"><ExternalLink size={11} />Get a key from {preset.name}</a>}
            <div className="flex gap-2"><button className="btn btn-primary !h-8 flex-1 text-xs" onClick={saveProv} disabled={!!busy || (!preset?.no_key && !f.id && !f.api_key)}>{busy === 'save' ? <Loader2 size={13} className="animate-spin" /> : <KeyRound size={13} />}Save &amp; test</button>
              <button className="btn !h-8 !px-3 text-xs" onClick={() => setF(null)}>Cancel</button></div>
          </div>
        )}
        {d.providers.map((p) => (
          <div key={p.id} className="stg-card p-3 space-y-2">
            <div className="flex items-center gap-2.5">
              <ProviderLogo kind={p.kind} />
              <div className="min-w-0 flex-1">
                <div className="text-[13.5px] font-semibold text-[var(--text-1)] truncate">{p.name}</div>
                <div className="text-[11px] text-[var(--text-3)] truncate font-mono">{p.base_url}{p.key ? ` · ${p.key}` : ''}</div>
              </div>
              <button className="btn !h-8 !px-2.5 text-xs" onClick={() => test(p.id)} disabled={busy === p.id}>{busy === p.id ? <Loader2 size={11} className="animate-spin" /> : <RefreshCw size={11} />}Test</button>
              <button className="btn !h-8 !px-2.5 text-xs" onClick={() => setF({ id: p.id, kind: p.kind, name: p.name, base_url: p.base_url, api_key: '' })}>Edit</button>
              <button className="p-1.5 text-[var(--text-3)] hover:text-rose-300" aria-label={`Remove ${p.name}`} onClick={() => confirm(`Remove ${p.name}?`) && api(`/api/providers/${p.id}`, { method: 'DELETE' }).then(setD)}><Trash2 size={14} /></button>
            </div>
            <button className="text-[11.5px] font-medium text-sky-300 hover:underline" onClick={() => setOpen(open === p.id ? '' : p.id)}>{p.models.length} models {open === p.id ? '▲' : '▼'}</button>
            {open === p.id && <div className="max-h-48 overflow-y-auto scroll-thin space-y-1 pt-1 border-t border-[var(--border-1)]">
              {p.models.map((m) => (
                <div key={m} className="flex items-center gap-2 text-[11.5px]">
                  <span className="font-mono text-[var(--text-2)] truncate flex-1">{m}</span>
                  {chat[p.id + m] && <span className="text-[11px] text-[var(--text-3)] truncate max-w-[45%]">{chat[p.id + m]}</span>}
                  <button className="text-sky-300 font-medium shrink-0 hover:underline" onClick={() => tryModel(p.id, m)}>Try</button>
                </div>
              ))}
            </div>}
          </div>
        ))}
        <p className="text-[11.5px] text-[var(--text-3)]">Pick an API model in General → Online model, or give one to an agent.</p>
      </Section>
      {!d.member && <Section title="API tools">
        <p className="text-[12px] text-[var(--text-3)]">Any REST API the assistant may call by itself (weather, your server, a CRM…).</p>
        {!t ? <button className="btn w-full" onClick={() => setT({ name: '', base_url: '', description: '', header: 'Authorization', value: '' })}><Plus size={15} />Add API tool</button> : (
          <div className="stg-card space-y-2 p-3.5">
            <input className="field" placeholder="Name, e.g. weather" value={t.name} onChange={(e) => setT({ ...t, name: e.target.value })} />
            <input className="field font-mono text-xs" placeholder="Base URL, e.g. https://api.example.com/v1" value={t.base_url} onChange={(e) => setT({ ...t, base_url: e.target.value })} />
            <textarea className="field min-h-20" placeholder="What it does and its main endpoints, so the assistant knows how to use it" value={t.description} onChange={(e) => setT({ ...t, description: e.target.value })} />
            <div className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-2">
              <input className="field text-xs" placeholder="Header name" value={t.header} onChange={(e) => setT({ ...t, header: e.target.value })} />
              <input className="field text-xs font-mono" type="password" autoComplete="off" placeholder="Header value (e.g. Bearer …)" value={t.value} onChange={(e) => setT({ ...t, value: e.target.value })} />
            </div>
            <div className="flex gap-2">
              <button className="btn btn-primary flex-1" onClick={async () => {
                if (!t.name.trim() || !t.base_url.trim()) return say('Name and URL are needed')
                setD(await post('/api/apis', { name: t.name, base_url: t.base_url, description: t.description, headers: t.header && t.value ? { [t.header]: t.value } : {} }))
                setT(null); say('API tool saved ✓')
              }}><Save size={15} />Save</button>
              <button className="btn" onClick={() => setT(null)}>Cancel</button>
            </div>
          </div>
        )}
        {d.apis.map((a) => (
          <div key={a.id} className="stg-card p-3 space-y-1">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-[var(--text-1)] flex-1 truncate">{a.name}</span>
              <button className="btn !h-7 !px-2.5 text-xs" onClick={async () => { const r = await post(`/api/apis/${a.id}/test`, {}); setTres((x) => ({ ...x, [a.id]: r.result })) }}>Test</button>
              <button className="p-1 text-[var(--text-3)] hover:text-rose-300" onClick={() => confirm(`Remove ${a.name}?`) && api(`/api/apis/${a.id}`, { method: 'DELETE' }).then(setD)}><Trash2 size={14} /></button>
            </div>
            <div className="text-[11px] text-[var(--text-3)] font-mono truncate">{a.base_url}</div>
            {tres[a.id] && <pre className="text-[11px] text-[var(--text-2)] whitespace-pre-wrap max-h-32 overflow-y-auto scroll-thin">{tres[a.id]}</pre>}
          </div>
        ))}
      </Section>}
    </div>
  )
}

/** The PC microphone: on = hears its name and everything after; off = hears nothing at all. Applies at once. */
function MicToggle() {
  const { micOn, mic, set } = useStore(useShallow((s) => ({ micOn: s.micOn, mic: s.mic, set: s.set })))
  if (!mic) return null
  const flip = async (on: boolean) => {
    set({ micOn: on })
    try { set({ micOn: (await post('/api/mic', { on })).on }) } catch { set({ micOn: !on }) }
  }
  return (
    <SwitchRow
      title={micOn ? 'Listening for wake name' : 'Microphone muted'}
      desc={micOn ? 'Hears its wake name and replies hands-free. Turn off anytime while talking to others.' : 'Microphone is off — FULATO hears nothing until turned back on.'}
      statusTone={micOn ? 'text-emerald-600 dark:text-emerald-300' : 'text-rose-600 dark:text-rose-300'}
      on={micOn}
      set={flip}
      label="Listen for its name"
    />
  )
}

/** Reminders, alarms, scheduled jobs, notes and Telegram. */
type Item = { id: string; kind: string; text: string; at: number; repeat: string; status: string; cancelled?: number }
type Run = { id: string; kind: string; text: string; due: number; started: number; ended: number; status: 'running' | 'done' | 'failed' | 'missed'; tries: number; note: string }
type Note = { id: string; text: string; t: number }
type Tg = { ready: boolean; bot?: string; chats: string[]; default: string }
function TasksTab({ say }: { say: (t: string) => void }) {
  const tick = useStore((s) => s.scheduleTick)
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const [d, setD] = useState<{ items: Item[]; runs?: Run[]; notes: Note[]; telegram: Tg; tz_offset?: number; tz_name?: string } | null>(null)
  const [hist, setHist] = useState<'runs' | 'done' | 'cancelled'>('runs')
  const [f, setF] = useState({ kind: 'remind', when: '', text: '', repeat: 'none' })
  const [note, setNote] = useState('')
  const [token, setToken] = useState('')
  const [busy, setBusy] = useState('')
  const load = () => api('/api/schedule').then(setD).catch((e) => say(String(e.message || e)))
  useEffect(() => { load() }, [tick])
  const act = async (k: string, fn: () => Promise<any>) => {
    setBusy(k)
    try { const r = await fn(); if (r?.result) say(r.result); await load(); return r } catch (e: any) { say(String(e.message || e)) } finally { setBusy('') }
  }
  if (!d) return <p className="text-[var(--text-3)]">Loading…</p>
  // Times are the assistant PC's clock (that is when reminders ring), even if this browser is in another time zone.
  const off = d.tz_offset ?? -new Date().getTimezoneOffset()
  const otherZone = off !== -new Date().getTimezoneOffset()
  const fmt = (t: number) => {
    const shown = new Date(t * 1000 + (off + new Date(t * 1000).getTimezoneOffset()) * 60000)
    return shown.toLocaleString('en-US', { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
  }
  const KIND: Record<string, string> = { remind: 'Reminder', alarm: 'Alarm', task: 'Task' }
  const allItems = Array.isArray(d.items) ? d.items : []
  const allNotes = Array.isArray(d.notes) ? d.notes : []
  const upcoming = allItems.filter((i) => i.status === 'waiting')
  const past = allItems.filter((i) => i.status === hist).slice(0, 30)
  const row = (i: Item) => (
    <div key={i.id} className={`stg-card-row flex items-center gap-3 text-sm px-3 py-2 ${i.status !== 'waiting' ? 'opacity-65' : ''}`}>
      <span className="stg-badge !rounded-md uppercase tracking-wider w-20 text-center shrink-0">{KIND[i.kind] || i.kind}</span>
      <div className="min-w-0 flex-1"><div dir="auto" className={`bn text-[var(--text-1)] font-medium truncate ${i.status === 'cancelled' ? 'line-through' : ''}`}>{i.text || 'Alarm'}</div>
        <div className="text-[11px] text-[var(--text-3)]">{fmt(i.at)}{i.repeat !== 'none' ? ` · ${i.repeat}` : ''}{i.status === 'cancelled' && i.cancelled ? ` · cancelled ${fmt(i.cancelled)}` : ''}</div></div>
      {i.status === 'waiting' && <button className="p-1.5 text-[var(--text-3)] hover:text-rose-300" title="Cancel" aria-label="Cancel" onClick={() => act(i.id, () => api(`/api/schedule/${i.id}`, { method: 'DELETE' }))}><Trash2 size={14} /></button>}
    </div>
  )
  const runs = Array.isArray(d.runs) ? d.runs : []
  const RUN: Record<Run['status'], [string, string]> = { running: ['Running', 'text-sky-400'], done: ['Worked', 'text-emerald-500'], failed: ['Did not work', 'text-rose-500'], missed: ['Missed', 'text-amber-500'] }
  const runRow = (r: Run) => (
    <div key={r.id} className="stg-card-row flex items-start gap-3 text-sm px-3 py-2">
      <span className={`text-[12px] font-medium w-20 shrink-0 pt-0.5 ${RUN[r.status][1]}`}>{RUN[r.status][0]}</span>
      <div className="min-w-0 flex-1"><div dir="auto" className="bn text-[var(--text-1)] font-medium break-words">{r.text || KIND[r.kind]}</div>
        <div className="text-[11px] text-[var(--text-3)]">{KIND[r.kind] || r.kind} · {fmt(r.due)}{r.kind === 'task' && r.ended && r.status !== 'missed' ? ` · ${Math.max(1, Math.round(r.ended - r.started))} s` : ''}{r.tries > 1 ? ` · ${r.tries} tries` : ''}</div>
        {r.note && <div dir="auto" className="bn text-[12px] text-[var(--text-2)] mt-0.5 break-words">{r.note}</div>}</div>
      {isAdmin && r.kind === 'task' && (r.status === 'failed' || r.status === 'missed') && <button className="btn shrink-0 !h-8 text-xs" disabled={!!busy} onClick={() => act(r.id, () => post(`/api/schedule/runs/${r.id}/again`, {}))}><RotateCcw size={13} />Run again</button>}
    </div>
  )
  const tg = d.telegram || { ready: false, chats: [], default: '' }
  return (
    <div className="space-y-4">
      <Section title="Add a reminder, alarm or task">
        <p className="text-[12px] text-[var(--text-3)]">Or just say it in chat, in any language: “Set an alarm for 7 am tomorrow” · “Remind me to call Mom in 30 minutes”.</p>
        {otherZone && <p className="text-[11px] text-amber-300">Times are shown in the assistant's time zone (UTC{off >= 0 ? '+' : '−'}{Math.floor(Math.abs(off) / 60)}{Math.abs(off) % 60 ? ':' + String(Math.abs(off) % 60).padStart(2, '0') : ''}), which is different from this device's.</p>}
        <div className="stg-card p-3.5 space-y-2.5">
          <div className={`stg-seg grid gap-1 ${isAdmin ? 'grid-cols-3' : 'grid-cols-1 max-w-[200px]'}`}>
            {Object.entries(KIND).filter(([k]) => isAdmin || k === 'remind').map(([k, l]) => (
              <button key={k} type="button" onClick={() => setF({ ...f, kind: k })} className={`stg-seg-btn !h-8 text-xs flex items-center justify-center gap-1.5 ${f.kind === k ? 'is-active' : ''}`}>
                <AlarmClock size={13} />{l}
              </button>
            ))}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <Row label="When" hint='e.g. "18:30", "in 20 minutes"'><input className="field" type="text" name="reminder-when" autoComplete="off" spellCheck={false} placeholder="e.g. 18:30, tomorrow 7:00" value={f.when} onChange={(e) => setF({ ...f, when: e.target.value })} /></Row>
            <Row label="Repeat">
              <select className="field" value={f.repeat} onChange={(e) => setF({ ...f, repeat: e.target.value })}>
                <option value="none">Once</option><option value="daily">Every day</option><option value="weekdays">Weekdays</option><option value="weekly">Every week</option>
              </select>
            </Row>
          </div>
          <Row label={f.kind === 'task' ? 'What to do' : f.kind === 'alarm' ? 'Label (optional)' : 'What to remind'} hint={f.kind === 'task' ? 'Done by the assistant at that time, e.g. "send C:\\report.pdf to Telegram"' : undefined}>
            <input className="field" type="text" name="reminder-text" autoComplete="off" data-lpignore="true" data-1p-ignore value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} />
          </Row>
          <button className="btn btn-primary w-full !h-9 text-xs" disabled={!!busy || !f.when.trim()} onClick={() => act('add', () => post('/api/schedule', f)).then((r) => r && setF({ ...f, when: '', text: '' }))}>
            {busy === 'add' ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}Add</button>
        </div>
      </Section>
      <Section title={`Upcoming (${upcoming.length})`}>
        {!upcoming.length ? <p className="text-[12.5px] text-[var(--text-3)]">Nothing scheduled.</p> : (
          <div className="stg-card divide-y divide-[var(--border-1)] overflow-hidden">{upcoming.map(row)}</div>
        )}
      </Section>
      <Section title="History">
        <div className="stg-seg grid grid-cols-3 gap-1">
          {([['runs', 'Runs'], ['done', 'Completed'], ['cancelled', 'Cancelled']] as const).map(([k, l]) => (
            <button key={k} type="button" onClick={() => setHist(k)} className={`stg-seg-btn !h-8 text-xs flex items-center justify-center ${hist === k ? 'is-active' : ''}`}>
              {l} ({k === 'runs' ? runs.length : allItems.filter((i) => i.status === k).length})</button>
          ))}
        </div>
        {hist === 'runs' ? (!runs.length ? <p className="text-[12.5px] text-[var(--text-3)]">Nothing has run yet. Each reminder, alarm and task is listed here with how it ended.</p>
          : <div className="stg-card divide-y divide-[var(--border-1)] overflow-hidden max-h-[420px] overflow-y-auto">{runs.map(runRow)}</div>) : !past.length ? <p className="text-[12.5px] text-[var(--text-3)]">{hist === 'done' ? 'Nothing completed yet.' : 'Nothing cancelled.'}</p> : (
          <div className="stg-card divide-y divide-[var(--border-1)] overflow-hidden">{past.map(row)}</div>
        )}
      </Section>
      {<><Section title={`Notes (${allNotes.length})`}>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); note.trim() && act('note', () => post('/api/notes', { text: note })).then(() => setNote('')) }}>
          <input className="field flex-1" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Write a note… (or say “note this: …”)" />
          <button className="btn shrink-0" disabled={!note.trim() || !!busy}><Plus size={15} /></button>
        </form>
        {allNotes.length > 0 && (
          <div className="stg-card divide-y divide-[var(--border-1)] overflow-hidden">
            {allNotes.map((n) => (
              <div key={n.id} className="stg-card-row flex items-start gap-2 text-sm px-3 py-2">
                <div dir="auto" className="bn flex-1 text-[var(--text-1)] whitespace-pre-wrap break-words text-[13px]">{n.text}<div className="text-[11px] text-[var(--text-3)] mt-0.5">{fmt(n.t)}</div></div>
                <button className="p-1 text-[var(--text-3)] hover:text-rose-300" onClick={() => act(n.id, () => api(`/api/notes/${n.id}`, { method: 'DELETE' }))}><Trash2 size={14} /></button>
              </div>
            ))}
          </div>
        )}
      </Section>
      {isAdmin && <Section title="Telegram">
        <div className="stg-card p-3.5 space-y-2.5">
          {!tg.ready ? (<>
            <p className="text-sm text-[var(--text-2)]">Connect your own Telegram bot so the assistant can send messages and files (also at a set time). Free:</p>
            <ol className="text-xs text-[var(--text-3)] list-decimal pl-5 space-y-1">
              <li>In Telegram, open <b>@BotFather</b>, send <code>/newbot</code>, pick a name. It gives you a token.</li>
              <li>Paste the token below and press Connect.</li>
              <li>Open your new bot in Telegram and press <b>Start</b> (or add it to a group), then press <b>Find chats</b>.</li>
            </ol>
            <div className="flex gap-2">
              <input className="field flex-1 font-mono text-xs masked" type="text" name="telegram-bot-token" value={token} onChange={(e) => setToken(e.target.value)} placeholder="Bot token" autoComplete="off" spellCheck={false} data-lpignore="true" data-1p-ignore aria-label="Telegram bot token" />
              <button className="btn btn-primary" disabled={!token.trim() || !!busy} onClick={() => act('tg', () => post('/api/telegram', { token: token.trim() })).then((r) => r && setToken(''))}>
                {busy === 'tg' ? <Loader2 size={15} className="animate-spin" /> : <Plug size={15} />}Connect</button>
            </div>
          </>) : (<>
            <div className="text-sm text-emerald-300 flex items-center gap-2"><Check size={15} />Connected as @{tg.bot}</div>
            <Row label="Send to" hint="Chats that pressed Start on your bot. Press Find chats after a new one does.">
              <div className="flex gap-2">
                <select className="field flex-1" value={tg.default} onChange={(e) => act('def', () => post('/api/telegram', { default: e.target.value }))}>
                  {!tg.chats.length && <option value="">No chats yet</option>}
                  {tg.chats.map((c) => <option key={c}>{c}</option>)}
                </select>
                <button className="btn" disabled={!!busy} onClick={() => act('find', () => post('/api/telegram', { find: true }))}>{busy === 'find' ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}Find chats</button>
              </div>
            </Row>
            <div className="flex gap-2">
              <button className="btn flex-1" disabled={!!busy || !tg.default} onClick={() => act('test', () => post('/api/telegram', { test: true }))}>Send a test</button>
              <button className="btn" disabled={!!busy} onClick={() => confirm('Disconnect Telegram?') && act('rm', () => post('/api/telegram', { remove: true }))}><Trash2 size={15} />Disconnect</button>
            </div>
          </>)}
        </div>
      </Section>}</>}
    </div>
  )
}

/** Phone only: say the wake name even when the app is closed. */
function PhoneWake() {
  const [on, setOn] = useState(wakeWanted())
  const [running, setRunning] = useState(false)
  const [available, setAvailable] = useState(true)
  useEffect(() => { Wake.status().then((r) => { setRunning(r.running); setAvailable(r.available !== false) }).catch(() => {}) }, [on])
  const set = async (v: boolean) => {
    localStorage.setItem('wake', v ? 'on' : 'off'); setOn(v)
    if (v) await startWake(); else await Wake.stop().catch(() => {})
    setTimeout(() => Wake.status().then((r) => setRunning(r.running)).catch(() => {}), 800)
  }
  if (!available) return null
  return (
    <Section
      icon={Radio}
      title="Hands-Free on This Phone"
      subtitle="Wake FULATO by voice even when the screen is off."
    >
      <div className="stg-card p-4 space-y-2.5">
        <SwitchRow
          title="Background wake listener"
          desc="Say the wake name anytime. Audio is processed privately on your paired PC on the same Wi-Fi."
          on={on}
          set={set}
          label="Hands-free"
        />
        {(running || on) && (
          <div className={`text-[12px] font-medium ${running ? 'text-emerald-600 dark:text-emerald-300' : 'text-amber-600 dark:text-amber-300'}`}>
            {running ? 'Listening now.' : 'Not running — allow microphone permission to enable.'}
          </div>
        )}
        <p className="text-[11px] text-[var(--text-3)]">After restarting your phone, tap the FULATO notification once (Android system rule).</p>
      </div>
    </Section>
  )
}
