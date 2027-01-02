import { motion } from 'framer-motion'
import { AlertCircle, Check, CheckCircle2, Eye, EyeOff, Globe, Layers, Loader2, Mail, ShieldCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, isNative, isStandaloneConn, loadSite, photoUrl, post, setSession, useStore } from './api'
import { Logo } from './brand'
import { cloudGoogleAuthUrl, cloudResetPassword, cloudSignUp } from './cloudAuth'

function passwordStats(pw: string) {
  const len = pw.length >= 8
  const letter = /[A-Za-z]/.test(pw)
  const num = /\d/.test(pw)
  const extra = /[^A-Za-z0-9]/.test(pw) || /[A-Z]/.test(pw)
  const score = [len, letter, num, extra].filter(Boolean).length
  const label = !pw ? '' : score <= 1 ? 'Weak' : score === 2 ? 'Fair' : score === 3 ? 'Good' : 'Strong'
  return { len, letter, num, extra, score, label }
}

/** Sign in, or create an account (first name, last name, email, password). */
export default function AuthScreen() {
  const site = useStore((s) => s.site)
  const conn = useStore((s) => s.conn)
  const [mode, setMode] = useState<'in' | 'up' | 'forgot'>('in')
  const [f, setF] = useState({ first: '', last: '', email: '', password: '' })
  const [show, setShow] = useState(false)
  const [err, setErr] = useState('')
  const [info, setInfo] = useState('')
  const [busy, setBusy] = useState('')
  const stopPoll = useRef<number | undefined>(undefined)

  useEffect(() => { loadSite() }, [])
  useEffect(() => () => clearInterval(stopPoll.current), [])

  const up = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErr('')
    setInfo('')
    if (mode === 'forgot') {
      await forgotPassword()
      return
    }
    if (mode === 'up' && f.password.length < 8) return setErr('Password must be at least 8 characters.')
    setBusy('form')
    try {
      if (mode === 'up' && !isStandaloneConn(conn) && !site.signup_open) {
        const res = await cloudSignUp(f.first.trim(), f.last.trim(), f.email.trim().toLowerCase(), f.password)
        if (res.session) {
          const r = await post('/api/auth/login', { email: f.email.trim().toLowerCase(), password: f.password })
          setSession(r.session, r.user)
        } else {
          setInfo('Account created! Check your email inbox for the confirmation link from noreply@fulato.com, then sign in.')
          setMode('in')
        }
        return
      }
      const r = mode === 'in'
        ? await post('/api/auth/login', { email: f.email, password: f.password })
        : await post('/api/auth/signup', f)
      if (r.needs_confirm) {
        setInfo(r.message || 'Check your email for the confirmation link from noreply@fulato.com, then sign in.')
        setMode('in')
      } else {
        setSession(r.session, r.user)
      }
    } catch (e: any) {
      setErr(String(e.message || e))
    } finally {
      setBusy('')
    }
  }

  const forgotPassword = async () => {
    setErr('')
    setInfo('')
    if (!f.email.trim()) return setErr('Enter your email address above first.')
    setBusy('forgot')
    try {
      if (isStandaloneConn(conn)) {
        const r = await post('/api/auth/forgot', { email: f.email.trim() })
        setInfo(r.message || 'Password reset link sent from noreply@fulato.com.')
      } else {
        await cloudResetPassword(f.email.trim())
        setInfo('Password reset link sent from noreply@fulato.com. Check your inbox.')
      }
    } catch (e: any) {
      setErr(String(e.message || e))
    } finally {
      setBusy('')
    }
  }

  const oauth = async (p: string) => {
    setErr('')
    setBusy(p)
    try {
      const r = await post(`/api/auth/oauth/${p}/begin`, {})
      window.open(r.url, '_blank', 'noopener')
      const started = Date.now()
      clearInterval(stopPoll.current)
      stopPoll.current = window.setInterval(async () => {
        if (Date.now() - started > 5 * 60_000) { clearInterval(stopPoll.current); setBusy(''); setErr('Sign-in timed out. Please try again.'); return }
        try {
          const s = await api(`/api/auth/oauth/poll/${r.poll}`)
          if (s.waiting) return
          clearInterval(stopPoll.current)
          setBusy('')
          if (s.session) setSession(s.session, s.user)
          else setErr(s.error || 'Sign-in failed.')
        } catch {}
      }, 1500)
    } catch (e: any) {
      setBusy('')
      setErr(String(e.message || e))
    }
  }

  const providers = isNative ? [] : site.sign_in_with
  const pw = passwordStats(f.password)
  const switchMode = (next: 'in' | 'up' | 'forgot') => { setMode(next); setErr(''); setInfo('') }

  return (
    <div className="h-full overflow-y-auto scroll-thin pt-safe pb-safe bg-[var(--bg)]">
      <div className="min-h-full grid lg:grid-cols-[1.05fr_1fr]">
        <aside className="hero-banner hidden lg:flex flex-col justify-between p-12 border-r border-[var(--border-1)] bg-[#0d0d0c]">
          <div className="flex items-center gap-3">
            <Logo size={32} />
            <span className="hero-title font-semibold tracking-[0.12em] text-[17px]">{site.brand}</span>
          </div>
          <div className="max-w-md space-y-6">
            <div>
              <h1 dir="auto" className="hero-title bn text-[36px] xl:text-[42px] font-medium !leading-[1.15] tracking-[-0.02em]">{site.headline}</h1>
              <p dir="auto" className="hero-sub bn mt-3 text-[15px] leading-relaxed">{site.subline}</p>
            </div>
            <ul className="space-y-3 text-[13.5px]">
              <li className="flex items-center gap-3">
                <span className="hero-pill w-8 h-8 rounded-lg grid place-items-center shrink-0 border border-white/15"><Layers size={15} strokeWidth={1.5} /></span>
                <span className="hero-sub">One account across web, Windows and Android</span>
              </li>
              <li className="flex items-center gap-3">
                <span className="hero-pill w-8 h-8 rounded-lg grid place-items-center shrink-0 border border-white/15"><ShieldCheck size={15} strokeWidth={1.5} /></span>
                <span className="hero-sub">Your private workspace</span>
              </li>
              <li className="flex items-center gap-3">
                <span className="hero-pill w-8 h-8 rounded-lg grid place-items-center shrink-0 border border-white/15"><Globe size={15} strokeWidth={1.5} /></span>
                <span className="hero-sub">Works with every language and voice</span>
              </li>
            </ul>
          </div>
          <div className="flex items-center gap-3">
            <img src={photoUrl(site, conn)} alt="" className="w-10 h-10 rounded-full object-cover border border-white/20" />
            <div><div className="hero-title text-sm font-medium">{site.owner_name}</div><div className="hero-sub text-xs opacity-75">{site.owner_role}</div></div>
          </div>
        </aside>

        <main className="flex items-center justify-center p-4 sm:p-8">
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            className="surface-solid w-full max-w-[440px] rounded-2xl p-6"
          >
            <div className="lg:hidden flex flex-col items-center mb-6">
              <Logo size={40} />
              <div className="mt-2 font-semibold tracking-[0.12em] text-[15px] text-[var(--text-1)]">{site.brand}</div>
            </div>

            {mode !== 'forgot' && (
              <div className="grid grid-cols-2 gap-1 p-1 rounded-lg bg-[var(--surface-2)] border border-[var(--border-1)] mb-6" role="tablist" aria-label="Authentication mode">
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === 'in'}
                  onClick={() => switchMode('in')}
                  className={`h-9 rounded-md text-[13.5px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)] ${
                    mode === 'in' ? 'bg-[var(--surface-3)] text-[var(--text-1)]' : 'text-[var(--text-3)] hover:text-[var(--text-1)]'
                  }`}
                >
                  Sign in
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === 'up'}
                  onClick={() => switchMode('up')}
                  className={`h-9 rounded-md text-[13.5px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)] ${
                    mode === 'up' ? 'bg-[var(--surface-3)] text-[var(--text-1)]' : 'text-[var(--text-3)] hover:text-[var(--text-1)]'
                  }`}
                >
                  Create account
                </button>
              </div>
            )}

            <h2 className="text-[22px] font-medium text-[var(--text-1)]">
              {mode === 'in' ? 'Sign in' : mode === 'up' ? 'Create account' : 'Reset password'}
            </h2>
            <p className="mt-1 text-[13.5px] text-[var(--text-3)]">
              {mode === 'in'
                ? 'Continue to your FULATO workspace'
                : mode === 'up'
                  ? 'Takes less than a minute'
                  : 'Enter your email to receive a reset link from noreply@fulato.com'}
            </p>

            {mode !== 'forgot' && providers.length === 0 && (
              <div className="mt-5 grid gap-2.5">
                <a className="btn h-11 w-full justify-center" href={cloudGoogleAuthUrl()} target="_blank" rel="noreferrer">
                  <GoogleMark />Continue with Google
                </a>
                <div className="flex items-center gap-3 my-1 text-[11px] text-[var(--text-4)]"><span className="h-px flex-1 bg-[var(--border-1)]" />OR<span className="h-px flex-1 bg-[var(--border-1)]" /></div>
              </div>
            )}
            {mode !== 'forgot' && providers.length > 0 && (
              <div className="mt-5 grid gap-2.5">
                {providers.map((p) => (
                  <button key={p} type="button" className="btn h-11 w-full justify-center" disabled={!!busy} onClick={() => oauth(p)}>
                    {busy === p ? <Loader2 size={16} className="animate-spin" /> : p === 'google' ? <GoogleMark /> : <FacebookMark />}
                    {busy === p ? 'Waiting for your browser…' : `Continue with ${p === 'google' ? 'Google' : 'Facebook'}`}
                  </button>
                ))}
                <div className="flex items-center gap-3 my-1 text-[11px] text-[var(--text-4)]"><span className="h-px flex-1 bg-[var(--border-1)]" />OR<span className="h-px flex-1 bg-[var(--border-1)]" /></div>
              </div>
            )}

            <form onSubmit={submit} className={`grid gap-3.5 ${mode === 'forgot' ? 'mt-5' : ''}`}>
              {mode === 'up' && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <Field label="First name"><input className="field min-h-12" autoComplete="given-name" required maxLength={40} value={f.first} onChange={up('first')} /></Field>
                  <Field label="Last name"><input className="field min-h-12" autoComplete="family-name" required maxLength={40} value={f.last} onChange={up('last')} /></Field>
                </div>
              )}
              <Field label="Email">
                <input className="field min-h-12" type="email" autoComplete="email" required maxLength={254} value={f.email} onChange={up('email')} inputMode="email" placeholder="you@example.com" />
              </Field>
              {mode !== 'forgot' && (
                <Field label="Password">
                  <div className="relative">
                    <input className="field min-h-12 !pr-11" type={show ? 'text' : 'password'} required maxLength={128}
                      autoComplete={mode === 'in' ? 'current-password' : 'new-password'} value={f.password} onChange={up('password')} />
                    <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'} title={show ? 'Hide password' : 'Show password'}
                      className="absolute right-1.5 top-1/2 -translate-y-1/2 p-2 rounded-lg text-[var(--text-3)] hover:text-[var(--text-1)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]">
                      {show ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                  {mode === 'up' && (
                    <div className="mt-1.5 space-y-1.5">
                      {f.password.length > 0 && (
                        <div className="flex items-center gap-2">
                          <div className="flex-1 grid grid-cols-4 gap-1">
                            {[1, 2, 3, 4].map((n) => (
                              <span key={n} className={`h-1 rounded-full transition-colors ${
                                pw.score >= n ? (pw.score <= 1 ? 'bg-rose-400' : pw.score === 2 ? 'bg-amber-400' : 'bg-emerald-400') : 'bg-[var(--border-1)]'
                              }`} />
                            ))}
                          </div>
                          <span className="text-[11px] font-medium text-[var(--text-3)]">{pw.label}</span>
                        </div>
                      )}
                      <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-[11px] text-[var(--text-3)]">
                        <span className={`inline-flex items-center gap-1 ${pw.len ? 'text-emerald-400' : ''}`}><Check size={11} />8+ characters</span>
                        <span className={`inline-flex items-center gap-1 ${pw.letter ? 'text-emerald-400' : ''}`}><Check size={11} />Letters (rec.)</span>
                        <span className={`inline-flex items-center gap-1 ${pw.num ? 'text-emerald-400' : ''}`}><Check size={11} />Numbers (rec.)</span>
                        <span className={`inline-flex items-center gap-1 ${pw.extra ? 'text-emerald-400' : ''}`}><Check size={11} />Symbol / upper (rec.)</span>
                      </div>
                    </div>
                  )}
                </Field>
              )}
              {err && (
                <div role="alert" className="flex items-start gap-2 text-[13px] text-rose-300 bg-rose-500/10 border border-rose-400/30 rounded-xl px-3 py-2.5">
                  <AlertCircle size={15} className="shrink-0 mt-0.5" /><span className="min-w-0 break-words">{err}</span>
                </div>
              )}
              {info && (
                <div role="status" className="flex items-start gap-2 text-[13px] text-emerald-300 bg-emerald-400/10 border border-emerald-400/30 rounded-xl px-3 py-2.5">
                  <CheckCircle2 size={15} className="shrink-0 mt-0.5" /><span className="min-w-0 break-words">{info}</span>
                </div>
              )}
              <button type="submit" className="btn btn-primary h-12 w-full justify-center mt-0.5" disabled={!!busy}>
                {busy === 'form' || busy === 'forgot' ? <Loader2 size={16} className="animate-spin" /> : <Mail size={16} />}
                {mode === 'in' ? 'Sign in' : mode === 'up' ? 'Create account' : busy === 'forgot' ? 'Sending reset link…' : 'Send reset email'}
              </button>
            </form>

            {mode === 'in' && (
              <p className="mt-3.5 text-[12.5px] text-[var(--text-3)] text-center">
                <button type="button" className="text-[var(--accent-hi)] hover:underline" disabled={!!busy} onClick={() => switchMode('forgot')}>
                  Forgot password?
                </button>
              </p>
            )}
            {mode === 'forgot' && (
              <p className="mt-4 text-sm text-[var(--text-3)] text-center">
                Remembered your password?{' '}
                <button type="button" className="text-[var(--accent-hi)] hover:underline" onClick={() => switchMode('in')}>
                  Back to sign in
                </button>
              </p>
            )}
            {isStandaloneConn(conn) && (
              <p className="mt-4 text-[12px] text-[var(--text-3)] text-center">
                Have FULATO on your Windows PC?{' '}
                <button type="button" className="text-[var(--accent-hi)] hover:underline" onClick={() => useStore.getState().set({ needPair: true })}>
                  Connect to PC
                </button>
              </p>
            )}
          </motion.div>
        </main>
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: any }) {
  return <label className="grid gap-1.5"><span className="text-[13px] font-medium text-[var(--text-2)]">{label}</span>{children}</label>
}

const GoogleMark = () => (
  <svg width="17" height="17" viewBox="0 0 48 48" aria-hidden><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" /><path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" /><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" /><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" /></svg>
)
const FacebookMark = () => (
  <svg width="17" height="17" viewBox="0 0 24 24" aria-hidden><path fill="#1877F2" d="M24 12a12 12 0 1 0-13.9 11.9v-8.4h-3V12h3V9.4c0-3 1.8-4.7 4.5-4.7 1.3 0 2.7.2 2.7.2v3h-1.5c-1.5 0-2 .9-2 1.9V12h3.4l-.5 3.5h-2.9v8.4A12 12 0 0 0 24 12z" /></svg>
)
