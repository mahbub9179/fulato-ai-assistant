/** Settings → Privacy & Security Center: lockdown, security log, devices, data export, and backups. */
import { useEffect, useState } from 'react'
import { Archive, Check, ChevronDown, ChevronUp, Download, Loader2, Lock, LogOut, MonitorSmartphone, RotateCcw, ShieldAlert, ShieldCheck, Trash2, Unlock } from 'lucide-react'
import { api, downloadPost, isNative, post, useStore } from './api'

type Session = { id: string; device: string; created: number; expires: number; current: boolean }
type Backup = { name: string; size: number; created: number; locked: boolean }
type Backups = { items: Backup[]; waiting: string; last: { name?: string; ok?: boolean; files?: number; kept?: string; t?: number } }
type AuditEvent = { ts: number; event: string; actor: string; severity: 'info' | 'warn' | 'critical'; ip: string; detail: string }
type SecStatus = {
  sos_active: boolean
  sos_info: { activated_at?: number; actor?: string; reason?: string; revoked_sessions?: number; revoked_devices?: number; revoked_remote?: number } | null
  halted: boolean
  signup_closed: boolean
  dpapi_sealed: boolean
  audit_chain: { ok: boolean; count: number; broken_at: number | null }
  active_sessions: number
  paired_devices: number
  remote_devices: number
  recent_events: AuditEvent[]
}

const when = (t: number) => new Date(t * 1000).toLocaleString('en-US', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' })
const size = (n: number) => (n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`)

export function PrivacyTab({ say }: { say: (t: string) => void }) {
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const [d, setD] = useState<{ sessions: Session[]; backups: Backups | null } | null>(null)
  const [sec, setSec] = useState<SecStatus | null>(null)
  const [showAudit, setShowAudit] = useState(false)
  const [sosReason, setSosReason] = useState('')
  const [unlockPw, setUnlockPw] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState('')
  const [lock, setLock] = useState('')
  const [studio, setStudio] = useState(false)
  const [open, setOpen] = useState<{ name: string; act: 'restore' | 'delete' } | null>(null)
  const [key, setKey] = useState('')

  const loadSec = () => {
    if (!isAdmin) return
    api<SecStatus>('/api/security/status').then(setSec).catch(() => {})
  }
  const load = () => {
    api('/api/privacy').then((r) => { setD(r); setErr('') }).catch((e) => setErr(String(e.message || e)))
    loadSec()
  }
  useEffect(() => { load() }, [isAdmin])

  const act = async (k: string, fn: () => Promise<any>, done = '') => {
    setBusy(k); setErr('')
    try { const r = await fn(); setD((o) => (o ? { ...o, ...(r?.sessions ? { sessions: r.sessions } : {}), ...(r?.backups ? { backups: r.backups } : {}) } : o)); if (done) say(done); return true }
    catch (e: any) { setErr(String(e.message || e)); return false } finally { setBusy('') }
  }
  const del = (p: string) => api(p, { method: 'DELETE' })

  const triggerSos = async () => {
    setBusy('sos'); setErr('')
    try {
      await post('/api/admin/sos', { reason: sosReason.trim() || 'Activated from Security Center' })
      useStore.getState().set({ sos: true, halted: true, approvals: [] })
      setSosReason('')
      say('Lockdown is on')
      load()
    } catch (e: any) {
      setErr(String(e?.message || e))
    } finally {
      setBusy('')
    }
  }

  const liftSos = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!unlockPw.trim()) return
    setBusy('unlock'); setErr('')
    try {
      await post('/api/admin/sos/unlock', { password: unlockPw })
      useStore.getState().set({ sos: false, halted: false })
      setUnlockPw('')
      say('SOS Lockdown lifted')
      load()
    } catch (ex: any) {
      setErr(String(ex?.message || ex))
    } finally {
      setBusy('')
    }
  }

  if (!d) return <p className="text-[var(--text-3)] text-[13px]">{err || 'Loading…'}</p>
  const spin = (k: string, Icon: typeof Download) => (busy === k ? <Loader2 size={14} className="animate-spin" /> : <Icon size={14} />)
  const others = d.sessions.filter((s) => !s.current).length
  const b = d.backups

  return (
    <div className="space-y-6">
      {err && <p role="alert" className="text-[12.5px] text-rose-600 dark:text-rose-300 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2">{err}</p>}

      {isAdmin && sec && (
        <section className="space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-[14px] font-semibold text-[var(--text-1)] flex items-center gap-2">
              {sec.sos_active ? <ShieldAlert size={16} className="text-rose-500" /> : <ShieldCheck size={16} className="text-emerald-500" />}
              Security
            </h3>
            <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${
              sec.sos_active ? 'bg-rose-500/20 text-rose-600 dark:text-rose-300 animate-pulse' : 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-300'
            }`}>
              {sec.sos_active ? 'Locked' : 'Protected'}
            </span>
          </div>

          <div className="stg-card p-4 space-y-3.5">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11.5px]">
              {[
                ['Lockdown', sec.sos_active ? 'On' : 'Off', sec.sos_active ? 'text-rose-500' : 'text-emerald-600 dark:text-emerald-300'],
                ['Saved keys', sec.dpapi_sealed ? 'Encrypted' : 'Not encrypted', 'text-emerald-600 dark:text-emerald-300'],
                ['Public sign-up', sec.signup_closed ? 'Closed' : 'Open', sec.signup_closed ? 'text-emerald-600 dark:text-emerald-300' : 'text-amber-600 dark:text-amber-300'],
                ['Activity log', sec.audit_chain.ok ? 'Unchanged' : 'Was changed', sec.audit_chain.ok ? 'text-emerald-600 dark:text-emerald-300' : 'text-rose-500'],
              ].map(([lbl, val, tone]) => (
                <div key={lbl} className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] px-3 py-2">
                  <div className="text-[10.5px] text-[var(--text-3)]">{lbl}</div>
                  <div className={`text-[12.5px] font-semibold mt-0.5 ${tone}`}>{val}</div>
                </div>
              ))}
            </div>

            {sec.sos_active ? (
              <form onSubmit={liftSos} className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 space-y-2.5">
                <div className="text-[12.5px] font-semibold text-rose-600 dark:text-rose-200 flex items-center gap-1.5">
                  <Lock size={13} />Lockdown is on
                </div>
                {sec.sos_info?.reason && (
                  <p className="text-[12px] text-[var(--text-2)]">Reason: {sec.sos_info.reason}</p>
                )}
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="password"
                    className="field flex-1"
                    autoComplete="current-password"
                    placeholder="Admin password (host PC only)"
                    value={unlockPw}
                    onChange={(e) => setUnlockPw(e.target.value)}
                  />
                  <button type="submit" disabled={!!busy || !unlockPw.trim()} className="btn btn-primary !h-9 !px-4 text-xs shrink-0">
                    {busy === 'unlock' ? <Loader2 size={13} className="animate-spin" /> : <Unlock size={13} />}Unlock
                  </button>
                </div>
              </form>
            ) : (
              <div className="rounded-xl border border-rose-500/25 bg-rose-500/5 p-3.5 space-y-2.5">
                <p className="text-[12px] text-[var(--text-2)] leading-snug">
                  Lost a phone, or something looks wrong? This stops PC actions, signs out every other device and blocks access from outside until you enter your admin password on this PC. Shortcut: <kbd className="px-1.5 py-0.5 rounded bg-[var(--surface-3)] font-mono text-[10.5px]">Ctrl+Shift+Backspace</kbd>.
                </p>
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="text"
                    maxLength={160}
                    className="field flex-1 !text-[12.5px]"
                    placeholder="Reason, if you like (e.g. lost phone)"
                    value={sosReason}
                    onChange={(e) => setSosReason(e.target.value)}
                  />
                  <button
                    type="button"
                    disabled={!!busy}
                    onClick={triggerSos}
                    className="h-9 px-3.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-semibold text-xs inline-flex items-center justify-center gap-1.5 shrink-0 disabled:opacity-50 cursor-pointer"
                  >
                    {busy === 'sos' ? <Loader2 size={13} className="animate-spin" /> : <Lock size={13} />}Lock everything
                  </button>
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={() => setShowAudit((v) => !v)}
              className="w-full flex items-center justify-between text-[12px] font-medium text-[var(--text-2)] hover:text-[var(--text-1)] pt-1 border-t border-[var(--border-1)]"
            >
              <span>Security log ({sec.audit_chain.count})</span>
              {showAudit ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            </button>

            {showAudit && (
              <div className="max-h-60 overflow-y-auto scroll-thin rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] divide-y divide-[var(--border-1)]">
                {sec.recent_events.length === 0 ? (
                  <p className="p-3 text-[12px] text-[var(--text-3)]">No security events recorded yet.</p>
                ) : (
                  sec.recent_events.map((ev, idx) => (
                    <div key={`${ev.ts}-${idx}`} className="px-3 py-2 text-[11.5px] space-y-0.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-[var(--text-1)]">{ev.event}</span>
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase ${
                          ev.severity === 'critical' ? 'bg-rose-500/20 text-rose-600 dark:text-rose-300'
                            : ev.severity === 'warn' ? 'bg-amber-500/20 text-amber-600 dark:text-amber-300'
                              : 'bg-slate-500/15 text-[var(--text-3)]'
                        }`}>{ev.severity}</span>
                      </div>
                      <div className="text-[var(--text-3)] flex flex-wrap gap-x-2">
                        <span>{when(ev.ts)}</span>
                        <span>· {ev.actor}</span>
                        {ev.ip && <span>· {ev.ip}</span>}
                      </div>
                      {ev.detail && <div className="text-[var(--text-2)] break-words">{ev.detail}</div>}
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </section>
      )}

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
            <button
              type="button"
              role="switch"
              aria-checked={studio}
              onClick={() => setStudio((v) => !v)}
              className="flex items-center justify-between gap-3 w-full text-left rounded-xl border border-[var(--border-1)] px-3 py-2.5 hover:border-[var(--border-2)] transition-colors"
            >
              <span className="min-w-0">
                <span className="block text-[13px] font-medium text-[var(--text-1)]">Include old videos</span>
                <span className="block mt-0.5 text-[12px] text-[var(--text-3)] leading-snug">Projects and videos from the earlier Video Studio. The backup gets much bigger.</span>
              </span>
              <span className={`shrink-0 h-6 w-11 rounded-full relative transition-colors ${studio ? 'bg-[#2563eb]' : 'bg-slate-500/35'}`}>
                <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all flex items-center justify-center ${studio ? 'left-[22px]' : 'left-0.5'}`}>
                  {studio && <Check size={11} className="text-[#2563eb]" />}
                </span>
              </span>
            </button>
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
