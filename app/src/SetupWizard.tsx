/** The one-minute start: take a free key, paste it, ask the first question. Opens by itself for an account that has no AI yet. */
import { motion } from 'framer-motion'
import { ArrowRight, Check, ClipboardPaste, ExternalLink, Loader2, Mic, ShieldCheck, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, post, useStore } from './api'
import { Logo } from './brand'
import { usePermissions } from './permissions'
import { ProviderLogo } from './ProviderLogos'

const doneKey = (uid?: string) => `fulato.start_done.${uid || 'me'}`
const isDone = (uid?: string) => {
  try { return localStorage.getItem(doneKey(uid)) === '1' || localStorage.getItem('fulato.voice_setup_v1_done') === '1' } catch { return true }
}
const markDone = (uid?: string) => { try { localStorage.setItem(doneKey(uid), '1') } catch {} }

/** True when this account has no model that could answer: no key and no model on the PC. */
export async function needsStart(uid?: string): Promise<boolean> {
  if (isDone(uid)) return false
  const r = await api('/api/ws/info')
  return !(r.models || []).some((m: any) => m.value !== 'auto')
}

type Preset = { name: string; base_url: string; key_url?: string; note?: string }
const FREE: { kind: string; why: string; steps: string }[] = [
  { kind: 'gemini', why: 'Best start: understands pictures and every language', steps: 'Sign in with Google, press “Create API key”, then copy it.' },
  { kind: 'groq', why: 'The quickest answers', steps: 'Sign in, press “Create API Key”, give it any name, then copy it.' },
  { kind: 'openrouter', why: 'Many free models with one key', steps: 'Sign in, press “Create Key”, give it any name, then copy it.' },
]
const ASK = ['What can you do for me?', 'Plan my day in three steps', 'Explain something new in two minutes']

export default function SetupWizard({ onClose, onOpenKeys, onAsk }: { onClose: () => void; onOpenKeys: () => void; onAsk: (text: string) => void }) {
  const user = useStore((s) => s.user)
  const { items, refresh, requestMic } = usePermissions()
  const [presets, setPresets] = useState<Record<string, Preset>>({})
  const [kind, setKind] = useState('gemini')
  const [opened, setOpened] = useState(false)
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [ready, setReady] = useState('')
  const saved = useRef('')  // the entry of a key that did not work: the next try replaces it
  const mic = items.find((i) => i.id === 'microphone')?.status
  const pick = FREE.find((f) => f.kind === kind)!
  const p = presets[kind]

  useEffect(() => {
    api('/api/providers').then((r) => setPresets(r.presets || {})).catch((e) => setErr(String(e.message || e)))
    refresh()
  }, [])

  const close = () => { markDone(user?.id); onClose() }
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }
    addEventListener('keydown', esc)
    return () => removeEventListener('keydown', esc)
  }, [user?.id])

  const save = async (value: string) => {
    const k = value.trim()
    if (!k || busy || !p) return
    setBusy(true); setErr('')
    try {
      const r = await post('/api/providers', { ...(saved.current ? { id: saved.current } : {}), kind, name: p.name, base_url: p.base_url, api_key: k })
      if (r.test?.ok && r.test.models?.length) { saved.current = ''; setReady(p.name); markDone(user?.id) }
      else {
        if (r.id) { await api(`/api/providers/${r.id}`, { method: 'DELETE' }).catch(() => { saved.current = r.id }) }
        setErr(`This key did not work. Copy the whole key again. ${r.test?.error || ''}`.trim())
      }
    } catch (e: any) { setErr(String(e.message || e)) }
    setBusy(false)
  }
  const paste = async () => {
    try {
      const t = (await navigator.clipboard.readText()).trim()
      if (!t || /\s/.test(t) || t.length < 16) { setErr('What you copied is not a key. Copy the key first, then press Paste.'); return }
      setKey(t); save(t)
    } catch { setErr('Press and hold in the box to paste the key.') }
  }

  const Num = ({ n, ok }: { n: number; ok?: boolean }) => (
    <span className={`w-6 h-6 rounded-full grid place-items-center shrink-0 text-[12px] font-semibold ${ok ? 'bg-emerald-500/15 text-emerald-500' : 'bg-[var(--accent)]/15 text-[var(--accent-hi)]'}`}>{ok ? <Check size={13} /> : n}</span>
  )

  return (
    <motion.div className="fixed inset-0 z-[75] bg-black/60 flex items-center justify-center p-3 sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <motion.div role="dialog" aria-modal="true" aria-label="Start with FULATO" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 10 }}
        className="w-full max-w-[480px] max-h-[92dvh] overflow-y-auto scroll-thin rounded-2xl bg-[var(--surface-solid)] text-[var(--text-1)] border border-[var(--border-1)] shadow-2xl p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <Logo size={34} />
          <div className="flex-1 min-w-0">
            <h2 className="text-[19px] font-semibold tracking-tight leading-tight">{ready ? 'FULATO is ready' : 'Start in one minute'}</h2>
            <p className="text-[13px] text-[var(--text-2)] mt-1">{ready ? `Connected to ${ready}. Ask your first question.` : 'FULATO needs an AI to think with. A free key is enough, no card needed.'}</p>
          </div>
          <button type="button" onClick={close} className="ws-icon -mr-2 -mt-1" aria-label="Close" title="Close"><X size={16} /></button>
        </div>

        {!ready ? (
          <div className="mt-5 space-y-5">
            <section className="space-y-2">
              <h3 className="flex items-center gap-2.5 text-[13.5px] font-semibold"><Num n={1} />Choose a free AI</h3>
              <div role="radiogroup" aria-label="Free AI" className="grid gap-1.5">
                {FREE.map((f) => (
                  <button key={f.kind} type="button" role="radio" aria-checked={kind === f.kind} onClick={() => { setKind(f.kind); setOpened(false); setErr('') }}
                    className={`flex items-center gap-3 rounded-xl border px-3 min-h-[52px] py-2 text-left transition-colors ${kind === f.kind ? 'border-[var(--accent)] bg-[var(--accent)]/10' : 'border-[var(--border-1)] hover:bg-[var(--surface-2)]'}`}>
                    <ProviderLogo kind={f.kind} size={22} />
                    <span className="min-w-0 flex-1"><span className="block text-[13.5px] font-medium">{(presets[f.kind]?.name || f.kind).replace(' (AI Studio)', '')}</span>
                      <span className="block text-[12px] text-[var(--text-3)] leading-snug">{f.why}</span></span>
                    {kind === f.kind && <Check size={16} className="text-[var(--accent-hi)]" />}
                  </button>
                ))}
              </div>
            </section>
            <section className="space-y-2">
              <h3 className="flex items-center gap-2.5 text-[13.5px] font-semibold"><Num n={2} ok={opened} />Get your key</h3>
              <p className="text-[12.5px] text-[var(--text-2)] leading-snug">{pick.steps}</p>
              <a href={p?.key_url} target="_blank" rel="noreferrer" onClick={() => setOpened(true)} className={`btn w-full !h-11 text-[13.5px] ${opened ? '' : 'btn-primary'}`}>Open the key page<ExternalLink size={14} /></a>
            </section>
            <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); save(key) }}>
              <h3 className="flex items-center gap-2.5 text-[13.5px] font-semibold"><Num n={3} />Paste it here</h3>
              <div className="flex gap-2">
                <input className="field flex-1 min-w-0 !h-11 font-mono text-xs" type="password" autoComplete="off" spellCheck={false} aria-label="API key" placeholder="Your key" value={key} onChange={(e) => { setKey(e.target.value); setErr('') }} />
                {key.trim()
                  ? <button className="btn btn-primary !h-11 !px-4 text-[13.5px]" disabled={busy}>{busy ? <Loader2 size={15} className="animate-spin" /> : <ArrowRight size={15} />}{busy ? 'Checking' : 'Connect'}</button>
                  : <button type="button" className={`btn !h-11 !px-4 text-[13.5px] ${opened ? 'btn-primary' : ''}`} onClick={paste} disabled={busy}><ClipboardPaste size={15} />Paste</button>}
              </div>
              {err && <p role="alert" className="text-[12.5px] text-rose-500 break-words">{err}</p>}
              <p className="flex items-center gap-1.5 text-[12px] text-[var(--text-3)]"><ShieldCheck size={13} className="shrink-0" />Your key is stored encrypted on this device, for your account only.</p>
            </form>
            <div className="flex flex-wrap justify-between gap-2 pt-3 border-t border-[var(--border-1)] text-[12.5px]">
              <button type="button" className="text-[var(--accent-hi)] hover:underline min-h-8" onClick={() => { markDone(user?.id); onOpenKeys() }}>I use another AI</button>
              <button type="button" className="text-[var(--text-3)] hover:text-[var(--text-1)] min-h-8" onClick={close}>Later</button>
            </div>
          </div>
        ) : (
          <div className="mt-5 space-y-2">
            {ASK.map((q) => (
              <button key={q} type="button" onClick={() => { close(); onAsk(q) }} className="w-full flex items-center gap-3 rounded-xl border border-[var(--border-1)] hover:bg-[var(--surface-2)] px-3.5 min-h-[48px] text-left text-[13.5px]">
                <span className="flex-1">{q}</span><ArrowRight size={15} className="text-[var(--text-3)]" />
              </button>
            ))}
            {mic && mic !== 'granted' && mic !== 'not_supported' && mic !== 'unavailable' && (
              <button type="button" onClick={() => requestMic()} className="btn w-full !h-11 text-[13.5px]"><Mic size={15} />Allow the microphone, to talk instead of typing</button>
            )}
            <button type="button" onClick={close} className="btn btn-primary w-full !h-11 text-[13.5px]">Start</button>
          </div>
        )}
      </motion.div>
    </motion.div>
  )
}
