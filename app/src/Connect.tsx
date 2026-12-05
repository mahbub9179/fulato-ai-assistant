import { Link2 } from 'lucide-react'
import { useState } from 'react'
import { api, isNative, saveConn, useStore } from './api'

/** Shown on the phone app (or a LAN browser) until it is paired with the PC. */
export default function ConnectScreen() {
  const conn = useStore((s) => s.conn)
  const [addr, setAddr] = useState(conn?.base.replace(/^https?:\/\//, '') || '')
  const [code, setCode] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const go = async () => {
    setErr('')
    setBusy(true)
    let a = addr.trim().replace(/\/+$/, '')
    if (!a) { setErr('Enter the PC address'); setBusy(false); return }
    if (!/^https?:\/\//.test(a)) a = 'http://' + a
    if (!/:\d+$/.test(a)) a += ':8765'
    const c = { base: isNative ? a : conn?.base || a, token: code.trim() }
    try {
      await api('/api/ping', {}, c)
      await api('/api/site', {}, c)  // checks the pair code
      saveConn(c)
    } catch (e: any) {
      setErr(String(e.message).includes('pair') ? 'Wrong pair code' : 'Cannot reach the PC. Same Wi-Fi? LAN access on?')
      useStore.getState().set({ needPair: false })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="h-full grid place-items-center p-6 pt-safe">
      <div className="grid-bg" />
      <div className="glass w-full max-w-sm p-6 space-y-4 relative">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-full grid place-items-center bg-cyan-400/15 border border-cyan-400/40"><Link2 size={20} /></div>
          <div>
            <div className="text-[17px] font-semibold text-white">Connect</div>
            <div className="text-xs text-slate-400 bn">Pair with your PC</div>
          </div>
        </div>
        {isNative && (
          <label className="block space-y-1">
            <span className="text-xs text-slate-400">PC address (shown in PC app → Settings → Phone)</span>
            <input className="field" placeholder="192.168.0.10:8765" value={addr} onChange={(e) => setAddr(e.target.value)} inputMode="url" />
          </label>
        )}
        <label className="block space-y-1">
          <span className="text-xs text-slate-400">Pair code</span>
          <input className="field tracking-[0.4em] text-center text-lg" placeholder="••••••" value={code}
            onChange={(e) => setCode(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go()} inputMode="numeric" />
        </label>
        {err && <p className="text-sm text-red-300">{err}</p>}
        <button className="btn w-full h-11" onClick={go} disabled={busy}>{busy ? 'Connecting…' : 'Connect'}</button>
      </div>
    </div>
  )
}
