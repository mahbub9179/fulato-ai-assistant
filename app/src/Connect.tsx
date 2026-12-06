import { Link2, Lock } from 'lucide-react'
import { useState } from 'react'
import { api, Conn, isNative, normalizeFingerprint, saveConn, syncTlsPin, useStore } from './api'

const LOOPBACK = new Set(['localhost', '127.0.0.1', '[::1]'])

/** Shown on the phone app (or a LAN browser) until it is paired with the PC. */
export default function ConnectScreen() {
  const conn = useStore((s) => s.conn)
  const [addr, setAddr] = useState(conn?.base.replace(/^https?:\/\//, '') || '')
  const [code, setCode] = useState('')
  const [fp, setFp] = useState(conn?.fingerprint || '')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const handleAddrChange = (val: string) => {
    const trimmed = val.trim()
    if (/^https?:\/\//i.test(trimmed) && trimmed.includes('?')) {
      try {
        const u = new URL(trimmed)
        const tok = u.searchParams.get('token')
        const qfp = u.searchParams.get('fp')
        setAddr(`${u.protocol}//${u.host}`)
        if (tok) setCode(tok.trim())
        if (qfp) {
          const norm = normalizeFingerprint(qfp)
          setFp(norm || qfp.trim())
        }
        return
      } catch {}
    }
    setAddr(val)
  }

  const go = async () => {
    setErr('')
    setBusy(true)
    let a = addr.trim().replace(/\/+$/, '')
    if (!a) { setErr('Enter the PC address'); setBusy(false); return }
    if (!/^https?:\/\//i.test(a)) a = 'https://' + a
    let u: URL
    try {
      u = new URL(a)
    } catch {
      setErr('Enter a valid PC address (for example 192.168.0.10:8766)')
      setBusy(false)
      return
    }
    const isLocalHost = LOOPBACK.has(u.hostname.toLowerCase())
    if (isNative && u.protocol === 'http:' && !isLocalHost) {
      setErr('Encrypted HTTPS is required over Wi-Fi. Use https:// and port 8766.')
      setBusy(false)
      return
    }
    if (!u.port) {
      a += u.protocol === 'http:' && isLocalHost ? ':8765' : ':8766'
    }

    let normFp = ''
    if (isNative) {
      normFp = normalizeFingerprint(fp)
      if (!normFp) {
        setErr('Enter the 64-character SHA-256 certificate fingerprint shown in PC Settings → Phone.')
        setBusy(false)
        return
      }
    }

    const c: Conn = {
      base: isNative ? a : conn?.base || a,
      token: code.trim(),
      ...(normFp ? { fingerprint: normFp } : {}),
    }
    try {
      if (isNative) await syncTlsPin(c)
      await api('/api/ping', {}, c)
      await api('/api/site', {}, c)  // checks the pair code
      saveConn(c)
    } catch (e: any) {
      setErr(String(e.message).includes('pair')
        ? 'Wrong pair code'
        : 'Cannot reach the PC. Same Wi-Fi? LAN access on? Check the certificate fingerprint.')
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
            <div className="text-xs text-slate-400 flex items-center gap-1"><Lock size={11} className="text-emerald-300" />Pair securely with your PC</div>
          </div>
        </div>
        {isNative && (
          <label className="block space-y-1">
            <span className="text-xs text-slate-400">PC address or pairing link (PC app → Settings → Phone)</span>
            <input className="field" placeholder="192.168.0.10:8766" value={addr} onChange={(e) => handleAddrChange(e.target.value)} inputMode="url" />
          </label>
        )}
        <label className="block space-y-1">
          <span className="text-xs text-slate-400">Pair code</span>
          <input className="field tracking-[0.4em] text-center text-lg" placeholder="••••••" value={code}
            onChange={(e) => setCode(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go()} inputMode="numeric" />
        </label>
        {isNative && (
          <label className="block space-y-1">
            <span className="text-xs text-slate-400">Certificate fingerprint (SHA-256)</span>
            <input className="field font-mono text-xs" placeholder="AA:BB:CC:..." value={fp}
              onChange={(e) => setFp(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go()} />
          </label>
        )}
        {err && <p className="text-sm text-red-300">{err}</p>}
        <button className="btn w-full h-11" onClick={go} disabled={busy}>{busy ? 'Connecting…' : 'Connect'}</button>
      </div>
    </div>
  )
}
