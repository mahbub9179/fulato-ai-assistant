import { AnimatePresence, motion } from 'framer-motion'
import { KeyRound, Loader2, Lock, OctagonX, ShieldAlert, ShieldCheck, Unlock, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { post, toast, useStore } from './api'

const NAMES: Record<string, string> = {
  run_command: 'Run a command on this PC',
  write_text_file: 'Write a file on this PC',
  power: 'Shut down, restart or sleep this PC',
  mcp_call: 'Use a tool from a connected MCP server',
  browser_click: 'Click this on a website (it may send, buy, post or delete something)',
  browser_type: 'Type this on a website',
  browser_open: 'Open a page on your local network',
}

/** Title-bar SOS / Emergency Stop switch (admins only) with Hard SOS Lockdown modal + password unlock. */
export function EmergencyStop() {
  const halted = useStore((s) => s.halted)
  const sos = useStore((s) => s.sos)
  const isAdmin = useStore((s) => s.user?.role === 'admin')
  const set = useStore((s) => s.set)
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [pw, setPw] = useState('')
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')

  // Panic shortcut for admins: Ctrl+Shift+Backspace opens the SOS Lockdown dialog immediately
  useEffect(() => {
    if (!isAdmin) return
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && e.key === 'Backspace') {
        e.preventDefault()
        setErr('')
        setOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [isAdmin])

  const quickHalt = async (on: boolean) => {
    setBusy('halt'); setErr('')
    try {
      const r = await post('/api/admin/halt', { on })
      set({ halted: !!r.halted, sos: !!r.sos_active })
      toast(on ? 'Emergency stop enabled — PC actions paused.' : 'Emergency stop lifted.', true)
      setOpen(false)
    } catch (e: any) {
      setErr(String(e?.message || e))
    } finally {
      setBusy('')
    }
  }

  const activateSos = async () => {
    setBusy('sos'); setErr('')
    try {
      await post('/api/admin/sos', { reason: reason.trim() })
      set({ halted: true, sos: true, approvals: [] })
      setReason('')
      toast('HARD SOS LOCKDOWN ACTIVE — remote access revoked.', true)
      setOpen(false)
    } catch (e: any) {
      setErr(String(e?.message || e))
    } finally {
      setBusy('')
    }
  }

  const unlockSos = async (e?: React.FormEvent) => {
    e?.preventDefault()
    if (!pw.trim()) return
    setBusy('unlock'); setErr('')
    try {
      await post('/api/admin/sos/unlock', { password: pw })
      set({ halted: false, sos: false })
      setPw('')
      toast('SOS Lockdown lifted on this PC.', true)
      setOpen(false)
    } catch (ex: any) {
      setErr(String(ex?.message || ex))
    } finally {
      setBusy('')
    }
  }

  const label = sos ? 'SOS LOCKED' : halted ? 'Stopped' : 'SOS'

  return (
    <>
      <motion.button
        whileTap={{ scale: 0.92 }}
        onClick={() => { setErr(''); setOpen(true) }}
        title={sos
          ? 'Hard SOS Lockdown is active — unlock with Admin password on this PC'
          : halted
            ? 'Emergency stop is on — click to manage or lift'
            : 'SOS Security & Emergency Stop (Ctrl+Shift+Backspace)'}
        className={`topbar-estop-btn no-drag shrink-0 whitespace-nowrap flex items-center gap-1.5 text-[12.5px] font-semibold px-2.5 h-8 rounded-full border transition ${
          sos
            ? 'is-halted border-rose-500 bg-rose-600/25 text-rose-500 dark:text-rose-100 animate-pulse'
            : halted
              ? 'is-halted border-amber-400/70 bg-amber-500/20 text-amber-600 dark:text-amber-100'
              : 'border-rose-500/35 text-rose-600 dark:text-rose-300 hover:bg-rose-500/12'
        }`}
      >
        {sos ? <Lock size={14} /> : <OctagonX size={14} />}
        <span className="hidden xl:inline">{label}</span>
      </motion.button>

      <AnimatePresence>
        {open && (
          <motion.div
            className="fixed inset-0 z-[90] grid place-items-center bg-black/65 backdrop-blur-sm p-4"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => !busy && setOpen(false)}
          >
            <motion.div
              role="alertdialog"
              aria-modal="true"
              aria-label="SOS Security Controls"
              onClick={(e) => e.stopPropagation()}
              className="stg-card w-full max-w-md rounded-2xl p-5 space-y-4 shadow-2xl border-rose-500/35"
              initial={{ scale: 0.95, y: 8 }}
              animate={{ scale: 1, y: 0 }}
              exit={{ scale: 0.95, y: 8 }}
            >
              <div className="flex items-start gap-3">
                <div className={`w-10 h-10 rounded-xl grid place-items-center shrink-0 ${sos ? 'bg-rose-500/20 text-rose-500' : 'bg-amber-500/15 text-amber-500'}`}>
                  {sos ? <Lock size={20} /> : <ShieldAlert size={20} />}
                </div>
                <div className="min-w-0 flex-1">
                  <h2 className="text-[16px] font-semibold text-[var(--text-1)] leading-tight">
                    {sos ? 'Hard SOS Lockdown Active' : halted ? 'Emergency Stop Active' : 'SOS Security Controls'}
                  </h2>
                  <p className="text-[12px] text-[var(--text-3)] mt-0.5 leading-snug">
                    {sos
                      ? 'All remote sessions, paired phones, and PC actions are frozen. Enter your Admin password on this PC to lift lockdown.'
                      : 'Immediately pause PC actions, or trigger Hard SOS Lockdown to revoke every remote device and session.'}
                  </p>
                </div>
                <button type="button" onClick={() => setOpen(false)} aria-label="Close" className="stg-close !w-8 !h-8 shrink-0">
                  <X size={15} />
                </button>
              </div>

              {err && (
                <div role="alert" className="rounded-xl border border-rose-500/35 bg-rose-500/10 px-3 py-2 text-[12px] text-rose-600 dark:text-rose-200">
                  {err}
                </div>
              )}

              {sos ? (
                <form onSubmit={unlockSos} className="space-y-3">
                  <label className="block space-y-1.5">
                    <span className="text-[12px] font-medium text-[var(--text-2)] flex items-center gap-1.5">
                      <KeyRound size={12.5} />Admin password (host PC only)
                    </span>
                    <input
                      type="password"
                      autoFocus
                      autoComplete="current-password"
                      className="field w-full"
                      placeholder="Enter admin password to unlock"
                      value={pw}
                      onChange={(e) => setPw(e.target.value)}
                    />
                  </label>
                  <button type="submit" disabled={!!busy || !pw.trim()} className="btn btn-primary w-full !h-10 text-[13px]">
                    {busy === 'unlock' ? <Loader2 size={14} className="animate-spin" /> : <Unlock size={14} />}
                    Unlock System
                  </button>
                </form>
              ) : (
                <div className="space-y-3">
                  <div className="rounded-xl border border-[var(--border-1)] bg-[var(--surface-2)] p-3.5 space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <div className="text-[13px] font-semibold text-[var(--text-1)]">Quick Emergency Stop</div>
                        <div className="text-[11.5px] text-[var(--text-3)]">Stops running commands, Pilot &amp; speech. Keeps your devices signed in.</div>
                      </div>
                      <button
                        type="button"
                        disabled={!!busy}
                        onClick={() => quickHalt(!halted)}
                        className="btn !h-8 !px-3 text-xs shrink-0"
                      >
                        {busy === 'halt' ? <Loader2 size={13} className="animate-spin" /> : halted ? <ShieldCheck size={13} /> : <OctagonX size={13} />}
                        {halted ? 'Resume' : 'Pause'}
                      </button>
                    </div>
                  </div>

                  <div className="rounded-xl border border-rose-500/35 bg-rose-500/8 p-3.5 space-y-2.5">
                    <div>
                      <div className="text-[13px] font-semibold text-rose-600 dark:text-rose-200 flex items-center gap-1.5">
                        <Lock size={13} />Hard SOS Lockdown
                      </div>
                      <div className="text-[11.5px] text-[var(--text-2)] mt-0.5 leading-snug">
                        Kills all PC actions &amp; Pilot, revokes all other sessions, disconnects all LAN &amp; E2EE phones, and blocks remote access (HTTP 423) until unlocked with your Admin password on this PC.
                      </div>
                    </div>
                    <input
                      type="text"
                      maxLength={160}
                      className="field w-full !text-[12.5px]"
                      placeholder="Optional incident note (e.g. Lost phone)"
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                    />
                    <button
                      type="button"
                      disabled={!!busy}
                      onClick={activateSos}
                      className="w-full h-10 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-semibold text-[13px] inline-flex items-center justify-center gap-2 transition disabled:opacity-50 cursor-pointer"
                    >
                      {busy === 'sos' ? <Loader2 size={14} className="animate-spin" /> : <Lock size={14} />}
                      Activate Hard SOS Lockdown
                    </button>
                  </div>
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}

/** On this PC only: someone asked, from another device (or a risky command), to change the PC. Allow or deny. */
export function ApprovalPrompt() {
  const approvals = useStore((s) => s.approvals)
  const [, tick] = useState(0)
  useEffect(() => {
    if (!approvals.length) return
    const t = setInterval(() => tick((n) => n + 1), 1000)
    return () => clearInterval(t)
  }, [approvals.length])
  const a = approvals[0]
  const answer = async (allow: boolean) => {
    useStore.getState().set({ approvals: useStore.getState().approvals.filter((x) => x.id !== a.id) })
    try { await post(`/api/admin/approvals/${a.id}`, { allow }) } catch (e: any) { toast(String(e?.message || e), false) }
  }
  const left = a ? Math.max(0, Math.round(a.wait - (Date.now() - a.t) / 1000)) : 0
  return (
    <AnimatePresence>
      {a && (
        <motion.div key={a.id} className="fixed inset-0 z-[80] grid place-items-center bg-black/60 backdrop-blur-sm p-4"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <motion.div role="alertdialog" aria-modal="true" aria-labelledby="appr-title"
            className="w-full max-w-md rounded-2xl border border-amber-300/40 bg-[#0b1220] p-5 grid gap-4 shadow-2xl"
            initial={{ scale: 0.95, y: 8 }} animate={{ scale: 1, y: 0 }}>
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full grid place-items-center bg-amber-300/15 text-amber-200"><ShieldAlert size={20} /></div>
              <div className="flex-1">
                <div id="appr-title" className="text-white font-semibold">Allow this action?</div>
                <div className="text-[12px] text-slate-400">Asked by {a.who || 'the assistant'} · {left}s left, then it is denied</div>
              </div>
            </div>
            <div className="text-sm text-slate-200 font-medium">{NAMES[a.tool] || a.tool}</div>
            <pre className="max-h-48 overflow-auto rounded-lg bg-black/40 border border-[var(--color-line)] p-3 text-[12px] text-slate-300 whitespace-pre-wrap break-all">
              {Object.entries(a.args || {}).map(([k, v]) => `${k}: ${v}`).join('\n') || '(no details)'}
            </pre>
            <div className="flex gap-2 justify-end">
              <button className="btn !h-10 px-4" onClick={() => answer(false)} autoFocus>Deny</button>
              <button className="btn !h-10 px-4 !border-amber-300/60 !text-amber-100" onClick={() => answer(true)}>Allow once</button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
