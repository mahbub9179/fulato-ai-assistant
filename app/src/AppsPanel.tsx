import { Loader2, Search, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, isNative, post, toast } from './api'

const APPS: { name: string; action: string; args: Record<string, string> }[] = [
  { name: 'WhatsApp', action: 'open_app', args: { name: 'WhatsApp' } },
  { name: 'Facebook', action: 'open_website', args: { url: 'https://www.facebook.com' } },
  { name: 'Messenger', action: 'open_website', args: { url: 'https://www.messenger.com' } },
  { name: 'Gmail', action: 'open_website', args: { url: 'https://mail.google.com' } },
  { name: 'YouTube', action: 'open_website', args: { url: 'https://www.youtube.com' } },
  { name: 'Telegram', action: 'open_app', args: { name: 'Telegram' } },
  { name: 'Chrome', action: 'open_app', args: { name: 'Chrome' } },
  { name: 'Files', action: 'open_folder', args: { name: 'home' } },
  { name: 'Downloads', action: 'open_folder', args: { name: 'downloads' } },
]

/** Neutral app tile: one calm style for every app (the PC gives no real icons here). */
function AppGlyph({ name, busy, big = false }: { name: string; busy: boolean; big?: boolean }) {
  return (
    <span className={`${big ? 'w-10 h-10 text-[15px]' : 'w-8 h-8 text-[13px]'} rounded-lg grid place-items-center shrink-0 bg-[var(--surface-2)] ring-1 ring-[var(--border-1)] text-[var(--text-2)] font-semibold`}>
      {busy ? <Loader2 size={big ? 17 : 14} className="animate-spin" /> : (name.match(/[a-z0-9]/i)?.[0] || '•').toUpperCase()}
    </span>
  )
}

/** Every app of the PC with a search (Settings > Add-ons). For an admin: these buttons open programs on the owner's PC. */
export default function AppsPanel() {
  const [busy, setBusy] = useState('')
  const [all, setAll] = useState<string[] | null>(null)
  const [q, setQ] = useState('')
  useEffect(() => { api('/api/apps').then((r) => setAll(r.apps)).catch(() => setAll([])) }, [])
  const run = async (key: string, action: string, args: Record<string, string>) => {
    setBusy(key)
    try { const r = await post('/api/action', { name: action, args }); toast(r.result || r.error || 'Done', !r.error) }
    catch (e: any) { toast(String(e.message || e), false) }
    setBusy('')
  }
  const list = (all || []).filter((n) => n.toLowerCase().includes(q.trim().toLowerCase()))
  const groups: [string, string[]][] = []
  for (const n of list) {
    const L = /[a-z]/i.test(n[0]) ? n[0].toUpperCase() : '#'
    const g = groups.find((x) => x[0] === L)
    g ? g[1].push(n) : groups.push([L, [n]])
  }
  return (
    <div className="space-y-4">
      <p className="text-[12.5px] text-[var(--text-3)]">Open any app on {isNative ? 'the paired PC' : 'this PC'}, or just ask for it by name in the chat.</p>
      <div className="relative">
        <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-3)] pointer-events-none" />
        <input type="search" name="app-search" autoComplete="off" spellCheck={false} aria-label="Search apps"
          className="field !pl-9 !pr-9 h-10" placeholder={all ? `Search ${all.length} apps` : 'Loading apps…'} value={q} onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Escape' && q) { e.stopPropagation(); setQ('') } }} />
        {q && <button type="button" aria-label="Clear search" onClick={() => setQ('')} className="absolute right-2 top-1/2 -translate-y-1/2 w-7 h-7 grid place-items-center rounded-md text-[var(--text-3)] hover:text-[var(--text-1)]"><X size={14} /></button>}
      </div>
      {!q && (
        <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
          {APPS.map((a) => (
            <button key={a.name} type="button" className="stg-card flex flex-col items-center gap-2 py-3 px-1 min-w-0" onClick={() => run(a.name, a.action, a.args)}>
              <AppGlyph name={a.name} busy={busy === a.name} big />
              <span className="text-[12.5px] text-[var(--text-1)] text-center leading-tight break-words max-w-full">{a.name}</span>
            </button>
          ))}
        </div>
      )}
      {all === null && <div className="py-8 grid place-items-center text-[var(--text-3)]"><Loader2 className="animate-spin" /></div>}
      {all && !list.length && q && <p className="text-sm text-[var(--text-3)] py-8 text-center">No app matches “{q}”. You can still ask for it by voice.</p>}
      {groups.map(([L, names]) => (
        <div key={L}>
          <div className="text-[11.5px] font-semibold text-[var(--text-3)] px-2 py-1.5">{L}</div>
          <div className="grid sm:grid-cols-2 gap-0.5">
            {names.map((n) => (
              <button key={n} type="button" onClick={() => run(n, 'open_app', { name: n })} title={n}
                className="flex items-center gap-3 px-2 py-2 rounded-lg hover:bg-[var(--surface-2)] text-left min-w-0 transition-colors">
                <AppGlyph name={n} busy={busy === n} />
                <span className="text-[13.5px] text-[var(--text-1)] leading-snug break-words min-w-0">{n}</span>
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
