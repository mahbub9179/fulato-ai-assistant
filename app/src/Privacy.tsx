/** Settings → Privacy: where the account is signed in, a copy of its data, and (on the PC, for the owner) backup and restore. */
import { useEffect, useState } from 'react'
import { Archive, Download, Loader2, LogOut, MonitorSmartphone, RotateCcw, Trash2 } from 'lucide-react'
import { api, downloadPost, isNative, post } from './api'

type Session = { id: string; device: string; created: number; expires: number; current: boolean }
type Backup = { name: string; size: number; created: number; locked: boolean }
type Backups = { items: Backup[]; waiting: string; last: { name?: string; ok?: boolean; files?: number; kept?: string; t?: number } }

const when = (t: number) => new Date(t * 1000).toLocaleString('en-US', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' })
const size = (n: number) => (n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`)

export function PrivacyTab({ say }: { say: (t: string) => void }) {
  const [d, setD] = useState<{ sessions: Session[]; backups: Backups | null } | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState('')
  const [lock, setLock] = useState('')
  const [studio, setStudio] = useState(false)
  const [open, setOpen] = useState<{ name: string; act: 'restore' | 'delete' } | null>(null)
  const [key, setKey] = useState('')
  const load = () => api('/api/privacy').then((r) => { setD(r); setErr('') }).catch((e) => setErr(String(e.message || e)))
  useEffect(() => { load() }, [])
  const act = async (k: string, fn: () => Promise<any>, done = '') => {
    setBusy(k); setErr('')
    try { const r = await fn(); setD((o) => (o ? { ...o, ...(r?.sessions ? { sessions: r.sessions } : {}), ...(r?.backups ? { backups: r.backups } : {}) } : o)); if (done) say(done); return true }
    catch (e: any) { setErr(String(e.message || e)); return false } finally { setBusy('') }
  }
  const del = (p: string) => api(p, { method: 'DELETE' })
  if (!d) return <p className="text-[var(--text-3)] text-[13px]">{err || 'Loading…'}</p>
  const spin = (k: string, Icon: typeof Download) => (busy === k ? <Loader2 size={14} className="animate-spin" /> : <Icon size={14} />)
  const others = d.sessions.filter((s) => !s.current).length
  const b = d.backups
  return (
    <div className="space-y-6">
      {err && <p role="alert" className="text-[12.5px] text-rose-500">{err}</p>}
      <section className="space-y-2">
        <div className="flex items-center gap-2"><h3 className="flex-1 text-[13.5px] font-semibold text-[var(--text-1)]">Signed-in devices ({d.sessions.length})</h3>
          {others > 1 && <button className="btn !h-8 text-xs" disabled={!!busy} onClick={() => act('others', () => del('/api/privacy/sessions/others'), 'All other devices are signed out')}>{spin('others', LogOut)}Sign out all others</button>}</div>
        <div className="stg-card divide-y divide-[var(--border-1)] overflow-hidden max-h-[340px] overflow-y-auto">
          {d.sessions.map((s) => (
            <div key={s.id} className="stg-card-row flex items-center gap-3 px-3 py-2.5">
              <MonitorSmartphone size={16} className="shrink-0 text-[var(--text-3)]" />
              <div className="min-w-0 flex-1"><div className="text-[13px] font-medium text-[var(--text-1)] truncate">{s.device}</div>
                <div className="text-[11.5px] text-[var(--text-3)]">{s.current ? 'This device · ' : ''}Signed in {when(s.created)}</div></div>
              {!s.current && <button className="btn shrink-0 !h-8 text-xs" disabled={!!busy} onClick={() => act(s.id, () => del(`/api/privacy/sessions/${s.id}`), 'Device signed out')}>{spin(s.id, LogOut)}Sign out</button>}
            </div>
          ))}
        </div>
      </section>

      <section className="space-y-2">
        <h3 className="text-[13.5px] font-semibold text-[var(--text-1)]">My data</h3>
        <div className="stg-card p-3.5 space-y-2.5">
          <p className="text-[12.5px] text-[var(--text-2)] leading-relaxed">A ZIP file with your conversation, memory, notes, reminders, tasks, documents and uploaded files. Your password and API keys are never inside.</p>
          {isNative ? <p className="text-[12.5px] text-[var(--text-3)]">Open FULATO on the PC or in a browser to download it.</p> : <button className="btn !h-9 text-xs" disabled={!!busy} onClick={() => act('export', async () => { await downloadPost('/api/privacy/export', 'fulato-my-data.zip'); say('Your data was downloaded') })}>{spin('export', Download)}Download my data</button>}
        </div>
      </section>

      {b && (
        <section className="space-y-2">
          <h3 className="text-[13.5px] font-semibold text-[var(--text-1)]">Backup of this PC</h3>
          {b.waiting && (
            <div role="status" className="stg-card p-3.5 space-y-2 !border-amber-500/50">
              <p className="text-[12.5px] text-[var(--text-1)]">Ready to restore. Close FULATO completely and open it again to finish. The files it replaces are copied first.</p>
              <button className="btn !h-8 text-xs" disabled={!!busy} onClick={() => act('cancel', () => del('/api/privacy/restore'), 'Restore cancelled')}>Cancel the restore</button>
            </div>
          )}
          {!b.waiting && b.last.name && <p className={`text-[12px] ${b.last.ok ? 'text-[var(--text-3)]' : 'text-rose-500'}`}>{b.last.ok ? `Last restore: ${b.last.files} files, ${when(b.last.t || 0)}. The earlier files are in data/backups/${b.last.kept}.` : `The last restore did not work, ${when(b.last.t || 0)}. Everything was put back as it was.`}</p>}
          <form className="stg-card p-3.5 space-y-2.5" onSubmit={(e) => { e.preventDefault(); act('make', () => post('/api/privacy/backups', { lock, studio }), 'Backup made and checked').then((ok) => ok && setLock('')) }}>
            <p className="text-[12.5px] text-[var(--text-2)] leading-relaxed">All accounts, conversations, notes and documents, saved in data/backups on this PC. Copy it to another drive to be safe. AI models are left out, because they can be downloaded again.</p>
            <label className="block space-y-1"><span className="block text-[12.5px] font-medium text-[var(--text-2)]">Password for the backup (optional)</span>
              <input className="field" type="password" autoComplete="new-password" value={lock} onChange={(e) => setLock(e.target.value)} />
              <span className="block text-[11.5px] text-[var(--text-3)]">At least 10 characters. If you forget it, the backup cannot be opened by anyone.</span></label>
            <label className="flex items-center gap-2 text-[12.5px] text-[var(--text-2)]"><input type="checkbox" checked={studio} onChange={(e) => setStudio(e.target.checked)} />Include Video Studio projects and clips (much bigger)</label>
            <button className="btn btn-primary !h-9 text-xs" disabled={!!busy || (!!lock && lock.length < 10)}>{spin('make', Archive)}{busy === 'make' ? 'Making and checking…' : 'Make a backup'}</button>
          </form>
          {b.items.length > 0 && (
            <div className="stg-card divide-y divide-[var(--border-1)] overflow-hidden">
              {b.items.map((x) => (
                <div key={x.name} className="stg-card-row px-3 py-2.5 space-y-2">
                  <div className="flex items-center gap-2">
                    <div className="min-w-0 flex-1"><div className="text-[13px] font-medium text-[var(--text-1)]">{when(x.created)}</div>
                      <div className="text-[11.5px] text-[var(--text-3)]">{size(x.size)}{x.locked ? ' · with password' : ''}</div></div>
                    <button className="btn shrink-0 !h-8 text-xs" disabled={!!busy} onClick={() => { setKey(''); setOpen({ name: x.name, act: 'restore' }) }}><RotateCcw size={13} />Restore</button>
                    <button className="btn shrink-0 !h-8 !px-2" aria-label="Delete this backup" title="Delete this backup" disabled={!!busy} onClick={() => setOpen({ name: x.name, act: 'delete' })}><Trash2 size={13} /></button>
                  </div>
                  {open?.name === x.name && (
                    <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); const p = `/api/privacy/backups/${x.name}`
                      act(x.name, () => (open.act === 'delete' ? del(p) : post(`${p}/restore`, { lock: key })), open.act === 'delete' ? 'Backup deleted' : '').then((ok) => { if (ok) { setOpen(null); setKey('') } }) }}>
                      <p className="text-[12.5px] text-[var(--text-2)] leading-relaxed">{open.act === 'delete' ? 'Delete this backup for good?' : 'Accounts, passwords, notes and documents go back to how they were in this backup. Newer files stay. It happens the next time FULATO starts.'}</p>
                      {open.act === 'restore' && x.locked && <input className="field" type="password" autoComplete="off" aria-label="Password of this backup" placeholder="Password of this backup" value={key} onChange={(e) => setKey(e.target.value)} />}
                      <div className="flex gap-2"><button type="button" className="btn !h-8 text-xs" onClick={() => setOpen(null)}>Keep</button>
                        <button className="btn btn-primary !h-8 text-xs" disabled={!!busy || (open.act === 'restore' && x.locked && !key)}>{busy === x.name && <Loader2 size={13} className="animate-spin" />}{open.act === 'delete' ? 'Delete' : 'Restore'}</button></div>
                    </form>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  )
}
