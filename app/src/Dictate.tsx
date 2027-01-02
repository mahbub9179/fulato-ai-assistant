/** The label at the bottom of the screen while FULATO writes what is said into another program (Ctrl+Alt+D). */
import { useEffect, useState } from 'react'
import { Loader2, Mic, TriangleAlert } from 'lucide-react'
import { api } from './api'

type Talk = { on: boolean; state: string; text: string; error: string; app: string }
const hide = () => (window as any).desktop?.close?.()

export default function Dictate() {
  const [t, setT] = useState<Talk | null>(null)
  const [round, setRound] = useState(0)
  useEffect(() => {
    const again = () => { setT(null); setRound((n) => n + 1) }
    addEventListener('fulato:dictate-open', again)
    return () => removeEventListener('fulato:dictate-open', again)
  }, [])
  useEffect(() => {
    let alive = true, timer = 0
    const look = async () => {
      let next = 250
      try {
        const now = await api<Talk>('/api/anywhere/dictation')
        if (!alive) return
        setT(now)
        if (!now.on) { timer = window.setTimeout(hide, now.error ? 4500 : 500); return }
      } catch { next = 1000 }  // not signed in here, or the engine is busy: the writing itself goes on
      if (alive) timer = window.setTimeout(look, next)
    }
    look()
    return () => { alive = false; clearTimeout(timer) }
  }, [round])

  const line = !t ? 'Starting…' : t.error ? t.error : t.text ? t.text
    : t.state === 'starting' ? 'Starting…' : t.state === 'writing' ? 'Writing…' : t.app ? `Speak. FULATO writes in ${t.app}` : 'Speak. FULATO writes it here'
  const hearing = t?.state === 'hearing'
  return (
    <div role="status" className="h-dvh flex items-center gap-3 px-3.5 bg-[var(--surface-solid)] text-[var(--text-1)] border border-[var(--border-1)]">
      <span className={`w-9 h-9 rounded-full grid place-items-center shrink-0 transition-colors ${t?.error ? 'bg-rose-500/15 text-rose-500' : hearing ? 'bg-[var(--accent)] text-white' : 'bg-[var(--accent)]/15 text-[var(--accent-hi)]'}`}>
        {t?.error ? <TriangleAlert size={16} /> : t && ['starting', 'writing'].includes(t.state) ? <Loader2 size={16} className="animate-spin" /> : <Mic size={16} />}
      </span>
      <span className="min-w-0 flex-1">
        <bdi className={`bn block text-[13px] leading-snug ${t?.error ? 'line-clamp-2' : 'truncate'}`}>{line}</bdi>
        {!t?.error && <span className="block text-[11px] text-[var(--text-3)]">Ctrl+Alt+D to stop</span>}
      </span>
    </div>
  )
}
