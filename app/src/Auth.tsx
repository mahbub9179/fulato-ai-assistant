import { motion } from 'framer-motion'
import { Eye, EyeOff, Loader2, Mail } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, isNative, isStandaloneConn, loadSite, photoUrl, post, setSession, useStore } from './api'
import { Logo } from './brand'
import { cloudGoogleAuthUrl, cloudResetPassword, cloudSignUp } from './cloudAuth'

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
  return (
    <div className="h-full overflow-y-auto scroll-thin pt-safe pb-safe">
      <div className="min-h-full grid lg:grid-cols-[1.05fr_1fr]">
        <aside className="hidden lg:flex flex-col justify-between p-10 xl:p-14 border-r border-[var(--color-line)] bg-gradient-to-b from-[#0a1324] to-[#060a12]">
          <div className="flex items-center gap-3"><Logo size={34} /><span className="font-semibold tracking-[0.16em] text-white text-lg">{site.brand}</span></div>
          <div className="max-w-md">
            <h1 dir="auto" className="bn text-[40px] xl:text-[46px] font-bold text-white leading-[1.1] tracking-tight">{site.headline}</h1>
            <p dir="auto" className="bn mt-4 text-slate-400 text-[16px] leading-relaxed">{site.subline}</p>
          </div>
          <div className="flex items-center gap-3">
            <img src={photoUrl(site, conn)} alt="" className="w-11 h-11 rounded-full object-cover ring-2 ring-[#2f8cff]/50" />
            <div><div className="text-white text-sm font-medium">{site.owner_name}</div><div className="text-xs text-slate-500">{site.owner_role}</div></div>
          </div>
        </aside>

        <main className="flex items-center justify-center p-5 sm:p-8">
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="w-full max-w-[400px]">
            <div className="lg:hidden flex flex-col items-center mb-7">
              <Logo size={48} />
              <div className="mt-2 font-semibold tracking-[0.16em] text-white">{site.brand}</div>
            </div>
            <h2 className="text-2xl font-semibold text-white">
              {mode === 'in' ? 'Welcome back' : mode === 'up' ? 'Create your account' : 'Reset your password'}
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              {mode === 'in'
                ? 'Sign in to continue.'
                : mode === 'up'
                  ? 'It takes less than a minute.'
                  : 'Enter your email address and we will send a password reset link from noreply@fulato.com.'}
            </p>

            {mode !== 'forgot' && providers.length === 0 && (
              <div className="mt-6 grid gap-2.5">
                <a className="btn h-11 w-full justify-center" href={cloudGoogleAuthUrl()} target="_blank" rel="noreferrer">
                  <GoogleMark />Continue with Google
                </a>
                <div className="flex items-center gap-3 my-1 text-[11px] text-slate-500"><span className="h-px flex-1 bg-[var(--color-line)]" />OR<span className="h-px flex-1 bg-[var(--color-line)]" /></div>
              </div>
            )}
            {mode !== 'forgot' && providers.length > 0 && (
              <div className="mt-6 grid gap-2.5">
                {providers.map((p) => (
                  <button key={p} type="button" className="btn h-11 w-full justify-center" disabled={!!busy} onClick={() => oauth(p)}>
                    {busy === p ? <Loader2 size={16} className="animate-spin" /> : p === 'google' ? <GoogleMark /> : <FacebookMark />}
                    {busy === p ? 'Waiting for your browser…' : `Continue with ${p === 'google' ? 'Google' : 'Facebook'}`}
                  </button>
                ))}
                <div className="flex items-center gap-3 my-1 text-[11px] text-slate-500"><span className="h-px flex-1 bg-[var(--color-line)]" />OR<span className="h-px flex-1 bg-[var(--color-line)]" /></div>
              </div>
            )}

            <form onSubmit={submit} className={`grid gap-3 ${mode === 'forgot' ? 'mt-6' : ''}`}>
              {mode === 'up' && (
                <div className="grid grid-cols-2 gap-3">
                  <Field label="First name"><input className="field" autoComplete="given-name" required maxLength={40} value={f.first} onChange={up('first')} /></Field>
                  <Field label="Last name"><input className="field" autoComplete="family-name" required maxLength={40} value={f.last} onChange={up('last')} /></Field>
                </div>
              )}
              <Field label="Email">
                <input className="field" type="email" autoComplete="email" required maxLength={254} value={f.email} onChange={up('email')} inputMode="email" placeholder="you@example.com" />
              </Field>
              {mode !== 'forgot' && (
                <Field label="Password">
                  <div className="relative">
                    <input className="field !pr-11" type={show ? 'text' : 'password'} required maxLength={128}
                      autoComplete={mode === 'in' ? 'current-password' : 'new-password'} value={f.password} onChange={up('password')} />
                    <button type="button" onClick={() => setShow(!show)} title={show ? 'Hide password' : 'Show password'}
                      className="absolute right-1.5 top-1/2 -translate-y-1/2 p-2 text-slate-400 hover:text-white">{show ? <EyeOff size={16} /> : <Eye size={16} />}</button>
                  </div>
                  {mode === 'up' && <span className="text-[11px] text-slate-500">At least 8 characters, letters and numbers.</span>}
                </Field>
              )}
              {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
              {info && <p role="status" className="text-sm text-emerald-300 bg-emerald-400/10 ring-1 ring-emerald-400/30 rounded-lg px-3 py-2">{info}</p>}
              <button className="btn btn-primary h-11 w-full justify-center mt-1" disabled={!!busy}>
                {busy === 'form' || busy === 'forgot' ? <Loader2 size={16} className="animate-spin" /> : <Mail size={16} />}
                {mode === 'in' ? 'Sign in' : mode === 'up' ? 'Create account' : busy === 'forgot' ? 'Sending reset link…' : 'Send reset email'}
              </button>
            </form>

            <p className="mt-5 text-sm text-slate-400 text-center">
              {mode === 'in' ? 'New here? ' : mode === 'up' ? 'Already have an account? ' : 'Remembered your password? '}
              <button type="button" className="text-[#4aa8ff] hover:underline" onClick={() => { setMode(mode === 'in' ? 'up' : 'in'); setErr(''); setInfo('') }}>
                {mode === 'in' ? 'Create an account' : 'Back to Sign in'}
              </button>
            </p>
            {mode === 'in' && (
              <p className="mt-3 text-[12px] text-slate-500 text-center">
                <button type="button" className="text-[#4aa8ff] hover:underline" disabled={!!busy} onClick={() => { setMode('forgot'); setErr(''); setInfo('') }}>
                  Forgot password?
                </button>
              </p>
            )}
            {isStandaloneConn(conn) && (
              <p className="mt-4 text-[12px] text-slate-400 text-center">
                Have FULATO on your Windows PC?{' '}
                <button type="button" className="text-[#4aa8ff] hover:underline" onClick={() => useStore.getState().set({ needPair: true })}>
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
  return <label className="grid gap-1.5"><span className="text-[13px] text-slate-300">{label}</span>{children}</label>
}

const GoogleMark = () => (
  <svg width="17" height="17" viewBox="0 0 48 48" aria-hidden><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" /><path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" /><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" /><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" /></svg>
)
const FacebookMark = () => (
  <svg width="17" height="17" viewBox="0 0 24 24" aria-hidden><path fill="#1877F2" d="M24 12a12 12 0 1 0-13.9 11.9v-8.4h-3V12h3V9.4c0-3 1.8-4.7 4.5-4.7 1.3 0 2.7.2 2.7.2v3h-1.5c-1.5 0-2 .9-2 1.9V12h3.4l-.5 3.5h-2.9v8.4A12 12 0 0 0 24 12z" /></svg>
)
