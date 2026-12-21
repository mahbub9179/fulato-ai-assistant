import { motion } from 'framer-motion'
import { Ban, Check, Copy, ExternalLink, Loader2, Search, ShieldCheck, X } from 'lucide-react'
import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { Card, Loading, SaveBar } from './Admin'
import { loadSite, toast, useStore } from './api'
import {
  adminDash, adminSave, adminSetDisabled, adminStatus, adminUsers, authenticator, onlineSettings, startEnrolment, verifyCode,
  type Enrolment, type OnlineDash, type OnlineSettings, type OnlineUser,
} from './onlineApi'
import { cloudToken, keepCloudSession } from './standalone'

const err = (e: any) => toast(String(e?.message || e), false)
const day = (t: string | null) => (t ? new Date(t).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : 'never')
const TABS = [['home', 'Overview'], ['users', 'Accounts'], ['content', 'Content']] as const

/** Works from any phone, with every PC off. It manages online accounts and what all FULATO apps show, never a PC. */
export default function OnlineAdmin({ onClose }: { onClose: () => void }) {
  const [ready, setReady] = useState<boolean | null>(null)
  const [tab, setTab] = useState<(typeof TABS)[number][0]>('home')
  useEffect(() => {
    cloudToken().then(adminStatus).then((s) => setReady(s.code_ok)).catch((e) => { err(e); onClose() })
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [])
  return (
    <motion.div role="dialog" aria-label="Online admin" className="fixed inset-0 z-50 bg-[#050912]/97 backdrop-blur-xl flex flex-col pt-safe pb-safe"
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <header className="flex items-center gap-3 px-4 sm:px-6 h-14 border-b border-[var(--color-line)] shrink-0">
        <ShieldCheck size={19} className="text-emerald-400" />
        <span className="font-semibold text-white flex-1">Online admin</span>
        <button className="p-2.5 rounded-lg hover:bg-white/5 text-slate-300" onClick={onClose} aria-label="Close"><X size={19} /></button>
      </header>
      {ready && (
        <nav className="grid grid-cols-3 gap-1 p-2 border-b border-[var(--color-line)] sm:max-w-md">
          {TABS.map(([id, label]) => (
            <button key={id} onClick={() => setTab(id)} aria-current={tab === id ? 'page' : undefined}
              className={`h-11 rounded-lg text-sm transition ${tab === id ? 'text-[var(--text-1)] font-medium ring-2 ring-[var(--accent-hi)]' : 'text-[var(--text-2)]'}`}>{label}</button>
          ))}
        </nav>
      )}
      <div className="flex-1 overflow-y-auto scroll-thin">
        <div className="max-w-4xl mx-auto p-4 sm:p-6">
          {ready === null ? <Loading /> : !ready ? <CodeStep onDone={() => setReady(true)} />
            : tab === 'home' ? <Overview /> : tab === 'users' ? <Accounts /> : <Content />}
        </div>
      </div>
    </motion.div>
  )
}

/** Password first, then a 6-digit code. The first time, it also connects the authenticator app. */
function CodeStep({ onDone }: { onDone: () => void }) {
  const [factor, setFactor] = useState<string | null>(null)
  const [enrol, setEnrol] = useState<Enrolment | null>(null)
  const [qr, setQr] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { cloudToken().then(authenticator).then(setFactor).catch(err) }, [])
  const start = async () => {
    setBusy(true)
    try {
      const e = await startEnrolment(await cloudToken())
      setQr(await QRCode.toDataURL(e.uri, { margin: 1, width: 180 }))
      setEnrol(e)
    } catch (e) { err(e) } finally { setBusy(false) }
  }
  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault()
    setBusy(true)
    try {
      await keepCloudSession(await verifyCode(await cloudToken(), enrol?.id || factor || '', code))
      onDone()
    } catch (e) { setCode(''); err(e) } finally { setBusy(false) }
  }
  if (factor === null) return <Loading />
  return (
    <div className="max-w-md mx-auto">
      <Card title={factor ? 'Enter your code' : 'Set up your code'}>
        {factor ? <p className="text-sm text-slate-300">Open your authenticator app and type the 6-digit code for FULATO.</p>
          : !enrol ? <>
            <p className="text-sm text-slate-300">Admin sign-in needs a code from an authenticator app, so a stolen password is not enough. Install Google Authenticator or a similar app first.</p>
            <button className="btn btn-primary !h-11" onClick={start} disabled={busy}>{busy && <Loader2 size={15} className="animate-spin" />}Set up</button>
          </> : <>
            <p className="text-sm text-slate-300">Add FULATO to your authenticator app, then type the code it shows. Keep the key private.</p>
            <a className="btn !h-11" href={enrol.uri}><ExternalLink size={15} />Open in my authenticator app</a>
            <div className="flex gap-4 items-center">
              <img src={qr} alt="QR code for the authenticator app" className="rounded-lg w-28 h-28 bg-white p-1 shrink-0" />
              <div className="min-w-0 grid gap-2">
                <span className="text-xs text-slate-400">Or copy this key</span>
                <span className="font-mono text-xs text-slate-200 break-all select-text">{enrol.secret}</span>
                <button className="btn w-fit !h-10 text-xs" onClick={() => navigator.clipboard.writeText(enrol.secret).then(() => toast('Copied'), err)}><Copy size={13} />Copy key</button>
              </div>
            </div>
          </>}
        {(factor || enrol) && (
          <form onSubmit={submit} className="grid gap-3">
            <input className="field !h-12 text-center text-xl tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" aria-label="6-digit code" placeholder="000000"
              maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
            <button className="btn btn-primary !h-11" disabled={busy || code.length !== 6}>{busy && <Loader2 size={15} className="animate-spin" />}Continue</button>
          </form>
        )}
      </Card>
    </div>
  )
}

function Overview() {
  const [d, setD] = useState<OnlineDash | null>(null)
  useEffect(() => { cloudToken().then(adminDash).then(setD).catch(err) }, [])
  if (!d) return <Loading />
  const said: Record<string, string> = { settings: 'Content changed', 'account off': 'Account turned off', 'account on': 'Account turned on' }
  return (
    <div className="grid gap-5">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {([['Accounts', d.users], ['New this week', d.new_week], ['Signed in this week', d.active_week], ['Turned off', d.disabled]] as const).map(([l, n]) => (
          <div key={l} className="card p-4"><div className="text-2xl font-semibold text-white tabular-nums">{n}</div><div className="text-xs text-slate-400">{l}</div></div>
        ))}
      </div>
      <Card title="Recent admin changes">
        {!d.log.length && <p className="text-sm text-slate-400">Nothing yet.</p>}
        {d.log.map((l, i) => (
          <div key={i} className="flex gap-3 text-sm"><span className="text-slate-200 flex-1">{said[l.action] || l.action}</span>
            <span className="text-slate-400">{new Date(l.at).toLocaleString()}</span></div>
        ))}
      </Card>
    </div>
  )
}

function Accounts() {
  const [q, setQ] = useState('')
  const [list, setList] = useState<OnlineUser[] | null>(null)
  const [more, setMore] = useState(false)
  const [busy, setBusy] = useState('')
  const load = async (offset = 0) => {
    try {
      const r = await adminUsers(await cloudToken(), q, offset)
      setList((l) => (offset && l ? [...l, ...r] : r)); setMore(r.length === 50)
    } catch (e) { err(e); setList((l) => l || []) }
  }
  useEffect(() => { const t = setTimeout(() => load(), q ? 300 : 0); return () => clearTimeout(t) }, [q])
  const toggle = async (u: OnlineUser) => {
    setBusy(u.id)
    try {
      await adminSetDisabled(await cloudToken(), u.id, !u.disabled)
      setList((l) => l && l.map((x) => (x.id === u.id ? { ...x, disabled: !u.disabled } : x)))
      toast(u.disabled ? 'Account turned on ✓' : 'Account turned off ✓')
    } catch (e) { err(e) } finally { setBusy('') }
  }
  return (
    <div className="grid gap-3">
      <label className="relative"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
        <input className="field !h-11 !pl-9 w-full" aria-label="Search accounts" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} /></label>
      {!list ? <Loading /> : !list.length ? <p className="py-10 text-center text-sm text-slate-400">No accounts found.</p> : list.map((u) => (
        <div key={u.id} className="card p-3.5 flex items-center gap-3">
          <div className="min-w-0 flex-1">
            <div className="text-sm text-white truncate">{`${u.first} ${u.last}`.trim() || u.email}</div>
            <div className="text-xs text-slate-400 truncate">{u.email}</div>
            <div className="text-xs text-slate-400">Joined {day(u.created)} · Last sign-in {day(u.last_sign_in)}{!u.confirmed && ' · Email not confirmed'}</div>
          </div>
          {u.admin ? <span className="text-xs text-emerald-300">Admin</span>
            : <button className="btn !h-10 text-xs shrink-0" disabled={busy === u.id} onClick={() => toggle(u)}>
              {busy === u.id ? <Loader2 size={14} className="animate-spin" /> : u.disabled ? <Check size={14} /> : <Ban size={14} />}{u.disabled ? 'Turn on' : 'Turn off'}</button>}
        </div>
      ))}
      {more && <button className="btn w-fit mx-auto !h-10" onClick={() => load(list?.length)}>Show more</button>}
      <p className="text-xs text-slate-400">Turning an account off stops new online sign-ins at once. A phone that is already signed in stops within an hour.</p>
    </div>
  )
}

function Content() {
  const [base, setBase] = useState<OnlineSettings | null>(null)
  const [s, setS] = useState<OnlineSettings | null>(null)
  useEffect(() => { onlineSettings().then((v) => { if (v) { setBase(v); setS(v) } else err('The settings could not be read. Close this page and try again.') }) }, [])
  if (!s || !base) return <Loading />
  const save = async () => {
    try {
      const v = await adminSave(await cloudToken(), s)
      const next = { announcement: v.announcement, tagline: v.tagline, headline: v.headline, subline: v.subline, video_studio: v.video_studio }
      setBase(next); setS(next); loadSite(useStore.getState().conn || undefined); toast('Saved ✓')
    } catch (e) { err(e) }
  }
  const text = (k: 'announcement' | 'headline' | 'tagline' | 'subline', label: string, max: number, hint = '') => (
    <label className="grid gap-1.5"><span className="text-[13px] text-slate-300">{label}</span>
      <textarea dir="auto" className="field bn min-h-[60px]" maxLength={max} value={s[k]} onChange={(e) => setS({ ...s, [k]: e.target.value })} />
      {hint && <span className="text-xs text-slate-400">{hint}</span>}</label>
  )
  return (
    <div className="grid gap-5">
      <SaveBar dirty={JSON.stringify(s) !== JSON.stringify(base)} onSave={save} onReset={() => setS(base)} />
      <Card title="Announcement">{text('announcement', 'Message on every home screen', 300, 'Leave empty to hide it. A PC with its own announcement shows that one.')}</Card>
      <Card title="Home screen">
        <p className="text-xs text-slate-400">An empty box keeps the standard text. A PC where the admin wrote their own text keeps it.</p>
        {text('headline', 'Headline', 90)}{text('tagline', 'Tagline', 80)}{text('subline', 'Sub-headline', 220)}
      </Card>
      <Card title="Video Studio">
        <label className="flex items-center gap-3 text-sm text-slate-200 min-h-11">
          <input type="checkbox" className="w-5 h-5" checked={s.video_studio} onChange={(e) => setS({ ...s, video_studio: e.target.checked })} />
          Members can use Video Studio</label>
        <p className="text-xs text-slate-400">Off hides it from members on every phone and PC. On shows it on phones, and leaves the choice to the admin of each PC.</p>
      </Card>
      <p className="text-xs text-slate-400">Phones show changes the next time the app opens. PCs show them within about 10 minutes.</p>
    </div>
  )
}
