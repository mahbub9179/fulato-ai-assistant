import { ExternalLink, KeyRound, Link2, Loader2, Lock } from 'lucide-react'
import { useState } from 'react'
import { api, Conn, isNative, normalizeFingerprint, saveConn, syncTlsPin, useStore } from './api'
import { addStandaloneProvider, STANDALONE_BASE, STANDALONE_PRESETS } from './standalone'

const LOOPBACK = new Set(['localhost', '127.0.0.1', '[::1]'])

/** Shown on the phone app (or a LAN browser) until it is paired with the PC. */
export default function ConnectScreen() {
  const conn = useStore((s) => s.conn)
  const [addr, setAddr] = useState(conn?.base.replace(/^https?:\/\//, '') || '')
  const [code, setCode] = useState('')
  const [fp, setFp] = useState(conn?.fingerprint || '')
  const [tab, setTab] = useState<'api' | 'pc'>(isNative ? 'api' : 'pc')
  const [picked, setPicked] = useState<string>('')
  const [apiKey, setApiKey] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const connectApi = async () => {
    if (!picked || !apiKey.trim()) { setErr('Paste your API key'); return }
    setErr('')
    setBusy(true)
    try {
      const r = await addStandaloneProvider(picked, apiKey.trim())
      if (!r.ok) {
        setErr(r.error || 'Could not verify this API key.')
      } else {
        saveConn({ base: STANDALONE_BASE, token: 'standalone' })
      }
    } catch (e: any) {
      setErr(String(e?.message || e))
    } finally {
      setBusy(false)
    }
  }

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
    <div className="h-full grid place-items-center p-4 sm:p-6 pt-safe overflow-y-auto">
      <div className="grid-bg" />
      <div className="glass w-full max-w-md p-5 sm:p-6 space-y-4 relative my-auto">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-full grid place-items-center bg-cyan-400/15 border border-cyan-400/40">
            {tab === 'api' ? <KeyRound size={20} /> : <Link2 size={20} />}
          </div>
          <div>
            <div className="text-[17px] font-semibold text-white">FULATO</div>
            <div className="text-xs text-slate-400 flex items-center gap-1">
              <Lock size={11} className="text-emerald-300" />
              {tab === 'api' ? 'Use directly with any Free or Paid API key' : 'Pair securely with your PC'}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-black/30 ring-1 ring-white/[0.08]">
          <button type="button" onClick={() => { setTab('api'); setErr('') }}
            className={`h-9 rounded-lg text-xs font-semibold transition ${tab === 'api' ? 'bg-[#2f8cff] text-white' : 'text-slate-400 hover:text-white'}`}>
            API Key (No PC)
          </button>
          <button type="button" onClick={() => { setTab('pc'); setErr('') }}
            className={`h-9 rounded-lg text-xs font-semibold transition ${tab === 'pc' ? 'bg-[#2f8cff] text-white' : 'text-slate-400 hover:text-white'}`}>
            Connect to PC
          </button>
        </div>

        {tab === 'api' ? (
          !picked ? (
            <div className="space-y-3 max-h-[55vh] overflow-y-auto scroll-thin pr-0.5">
              {([['free', 'Free API', 'Free tier — no card needed for most'], ['paid', 'Paid API', 'Claude, OpenAI, DeepSeek, Grok & more']] as const).map(([tier, title, sub]) => (
                <div key={tier} className={`rounded-xl p-2.5 ring-1 ${tier === 'free' ? 'ring-emerald-400/30 bg-emerald-400/[0.04]' : 'ring-amber-300/30 bg-amber-300/[0.04]'}`}>
                  <div className="flex items-baseline gap-2 mb-1.5">
                    <span className={`text-xs font-semibold ${tier === 'free' ? 'text-emerald-200' : 'text-amber-200'}`}>{title}</span>
                    <span className="text-[10.5px] text-slate-400">{sub}</span>
                  </div>
                  <div className="grid gap-1.5">
                    {Object.entries(STANDALONE_PRESETS).filter(([, p]) => p.tier === tier).map(([k, p]) => (
                      <div key={k} className="min-w-0 flex flex-col sm:flex-row sm:items-center gap-2 rounded-lg bg-black/25 px-2.5 py-2">
                        <div className="min-w-0 flex-1">
                          <div className="text-[13px] font-medium text-slate-100 truncate">{p.name}</div>
                          <div className="text-[11px] text-slate-400 line-clamp-2 sm:truncate">{p.note}</div>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <a className="btn flex-1 sm:flex-none justify-center !h-7 !px-2 text-[11px] whitespace-nowrap" href={p.key_url} target="_blank" rel="noreferrer"><ExternalLink size={11} />Get key</a>
                          <button type="button" className="btn btn-primary flex-1 sm:flex-none justify-center !h-7 !px-2 text-[11px] whitespace-nowrap" onClick={() => { setPicked(k); setApiKey(''); setErr('') }}>Add key</button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-3">
              <div className="text-sm font-semibold text-cyan-100">{STANDALONE_PRESETS[picked]?.name}</div>
              <label className="block space-y-1">
                <span className="text-xs text-slate-300">Paste your API key</span>
                <input className="field font-mono text-xs" type="password" autoComplete="off" autoFocus spellCheck={false}
                  placeholder="Paste API key here" value={apiKey} onChange={(e) => setApiKey(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && connectApi()} />
              </label>
              <a className="inline-flex items-center gap-1 text-xs text-cyan-300 underline" href={STANDALONE_PRESETS[picked]?.key_url} target="_blank" rel="noreferrer">
                <ExternalLink size={12} />Get a key from {STANDALONE_PRESETS[picked]?.name}
              </a>
              {err && <div className="text-xs text-rose-300">{err}</div>}
              <div className="flex gap-2">
                <button type="button" className="btn btn-primary flex-1" disabled={busy || !apiKey.trim()} onClick={connectApi}>
                  {busy ? <Loader2 size={15} className="animate-spin" /> : <KeyRound size={15} />}
                  {busy ? 'Checking key…' : 'Save & Start'}
                </button>
                <button type="button" className="btn" onClick={() => { setPicked(''); setErr('') }}>Back</button>
              </div>
            </div>
          )
        ) : (
          <>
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
          </>
        )}
        {isNative && (
          <button type="button" className="w-full text-center text-xs text-slate-400 hover:text-white pt-1"
            onClick={() => { saveConn({ base: STANDALONE_BASE, token: 'standalone' }); useStore.getState().set({ needPair: false }) }}>
            ← Back to Sign in / Create account (No PC needed)
          </button>
        )}
      </div>
    </div>
  )
}
