import { AnimatePresence, motion } from 'framer-motion'
import { OctagonX, ShieldAlert } from 'lucide-react'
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

/** Title-bar switch: stops every PC action at once (admins only). Turning it off works only on the PC itself. */
export function EmergencyStop() {
  const halted = useStore((s) => s.halted)
  const set = useStore((s) => s.set)
  const flip = async () => {
    const on = !halted
    if (on && !confirm('Emergency stop: block every PC action, end running commands and stop speaking?')) return
    try {
      const r = await post('/api/admin/halt', { on })
      set({ halted: !!r.halted })
      toast(on ? 'Emergency stop is on. PC actions are blocked.' : 'Emergency stop is off.', true)
    } catch (e: any) { toast(String(e?.message || e), false) }
  }
  return (
    <motion.button whileTap={{ scale: 0.92 }} onClick={flip}
      title={halted ? 'Emergency stop is on: click to allow PC actions again (only on the PC)' : 'Emergency stop: block every PC action now'}
      className={`topbar-estop-btn no-drag shrink-0 whitespace-nowrap flex items-center gap-1.5 text-[13px] font-medium px-2.5 py-1.5 rounded-full border transition ${
        halted ? 'is-halted border-rose-400/70 bg-rose-500/20 text-rose-100 animate-pulse' : 'border-rose-400/30 text-rose-300 hover:bg-rose-500/10'}`}>
      <OctagonX size={15} /><span className="hidden xl:inline">{halted ? 'Stopped' : 'Stop'}</span>
    </motion.button>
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
