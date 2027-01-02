import { AnimatePresence, motion } from 'framer-motion'
import { LogOut } from 'lucide-react'
import { useEffect, useState } from 'react'

/** In-app yes/no dialog. Native confirm() is blocked or unstyled in some web views. */
type Ask = { title: string; text?: string; yes: string; no?: string; danger?: boolean; icon?: 'logout'; input?: string }
type Pending = Ask & { done: (ok: boolean, typed: string) => void }

let show: ((p: Pending | null) => void) | null = null

export function ask(opts: Ask): Promise<boolean> {
  if (!show) return Promise.resolve(window.confirm(opts.title))
  return new Promise((done) => show!({ ...opts, done }))
}

/** A question written as one text: what comes after the first question mark is the explanation under it. */
export function sure(text: string): Promise<boolean> {
  const cut = text.indexOf('?') + 1
  const title = cut ? text.slice(0, cut) : text
  const word = /^(Delete|Remove|Clear|Forget|Disconnect|Replace|Restore|Save|Install|Close|Sign out)/.exec(title)?.[1]
  return ask({ title, text: text.slice(title.length).trim(), yes: word || (/^Let /.test(title) ? 'Allow' : 'Continue'), danger: /^(Delete|Remove|Clear|Forget|Disconnect|Sign out)$/.test(word || '') })
}

/** One line of text from the person, or null when they cancel. */
export function askText(title: string, hint: string, yes: string): Promise<string | null> {
  if (!show) return Promise.resolve(window.prompt(title))
  return new Promise((done) => show!({ title, input: hint, yes, done: (ok, typed) => done(ok ? typed.trim() : null) }))
}

export function ConfirmHost() {
  const [p, setP] = useState<Pending | null>(null)
  const [typed, setTyped] = useState('')
  useEffect(() => setTyped(''), [p])
  useEffect(() => { show = setP; return () => { show = null } }, [])
  const answer = (ok: boolean) => { p?.done(ok, typed); setP(null) }
  useEffect(() => {
    if (!p) return
    const key = (e: KeyboardEvent) => { e.stopPropagation(); if (e.key === 'Escape') { e.preventDefault(); answer(false) } else if (e.key === 'Enter' && p.input !== undefined && typed.trim() && !e.isComposing) { e.preventDefault(); answer(true) } }  // the shortcuts of the editor rest meanwhile
    window.addEventListener('keydown', key, true)
    return () => window.removeEventListener('keydown', key, true)
  })
  return (
    <AnimatePresence>
      {p && (
        <motion.div key="confirm" className="ca-ask fixed inset-0 z-[1900] grid place-items-center bg-black/55 p-4"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}
          onClick={() => answer(false)}>
          <motion.div role="alertdialog" aria-modal="true" aria-labelledby="confirm-title"
            aria-describedby={p.text ? 'confirm-text' : undefined} onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-2xl border border-[var(--border-1)] bg-[var(--surface-solid)] p-5 grid grid-cols-[minmax(0,1fr)] gap-4 shadow-2xl"
            initial={{ scale: 0.96, y: 8 }} animate={{ scale: 1, y: 0 }} exit={{ scale: 0.96, y: 8 }} transition={{ duration: 0.15 }}>
            <div className="flex items-start gap-3">
              {p.icon === 'logout' && (
                <div className="w-10 h-10 shrink-0 rounded-full grid place-items-center bg-[var(--surface-2)] text-[var(--text-2)]">
                  <LogOut size={18} strokeWidth={1.75} />
                </div>
              )}
              <div className="grid gap-1 min-w-0">
                <div id="confirm-title" className="text-[15px] font-semibold text-[var(--text-1)] break-words">{p.title}</div>
                {p.text && <div id="confirm-text" className="text-[13px] leading-relaxed text-[var(--text-2)] break-words max-h-[40vh] overflow-y-auto">{p.text}</div>}
              </div>
            </div>
            {p.input !== undefined && (
              <input autoFocus dir="auto" className="field w-full" aria-labelledby="confirm-title" placeholder={p.input} value={typed} onChange={(e) => setTyped(e.target.value)} />
            )}
            <div className="flex gap-2 justify-end">
              <button type="button" className="btn !h-10 px-4 !text-[13px]" onClick={() => answer(false)} autoFocus={p.input === undefined}>{p.no || 'Cancel'}</button>
              <button type="button" disabled={p.input !== undefined && !typed.trim()} onClick={() => answer(true)}
                className={`btn !h-10 px-4 !text-[13px] ${p.danger ? '!bg-[var(--danger)] !border-[var(--danger)] !text-white' : 'btn-primary'}`}>{p.yes}</button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export const askSignOut = () => ask({
  title: 'Sign out of FULATO?', text: 'You can sign in again at any time.',
  yes: 'Sign out', danger: true, icon: 'logout',
})
