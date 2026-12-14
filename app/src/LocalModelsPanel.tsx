/** FULATO Android Local AI Model Store & Device Compatibility Panel.
 *  Provides Device Compatibility inspection (6 GB RAM / 32 GB free storage),
 *  Storage Management, Verified Model Store, Resumable Downloads, and Offline AI Mode status. */
import { useEffect, useState } from 'react'
import {
  AlertTriangle, CheckCircle2, Cpu, Download, Info, Loader2, Pause, Play,
  RefreshCw, ShieldCheck, Trash2, WifiOff, X,
} from 'lucide-react'
import { isNative, toast } from './api'
import {
  CompatibilityState, DownloadedModelFile, DownloadProgressEvent,
  evaluateDeviceEligibility, evaluateModelCompatibility, formatBytes,
  isNativeRuntimeMissingError, LOCAL_MODEL_REGISTRY, LocalDeviceInfo, LocalModelsBridge,
  LocalModelSpec, ModelTier, REGISTRY_VERSION, syncLocalPrefsFromNative,
} from './localModels'

const OFFLINE_MODE_KEY = 'fulato.local.offline_mode'
const ACTIVE_MODEL_KEY = 'fulato.local.active_model'

function CompatBadge({ status, label }: { status: CompatibilityState; label?: string }) {
  const styles: Record<CompatibilityState, string> = {
    Recommended: 'bg-emerald-500/15 text-emerald-300 ring-emerald-400/35',
    Compatible: 'bg-sky-500/15 text-sky-300 ring-sky-400/35',
    'Limited Performance': 'bg-amber-500/15 text-amber-200 ring-amber-400/35',
    'Not Recommended': 'bg-orange-500/15 text-orange-200 ring-orange-400/35',
    Unsupported: 'bg-rose-500/15 text-rose-300 ring-rose-400/35',
    'Requires More Storage': 'bg-rose-500/15 text-rose-300 ring-rose-400/35',
    'Requires More RAM': 'bg-rose-500/15 text-rose-300 ring-rose-400/35',
  }
  return <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium ring-1 whitespace-nowrap shrink-0 ${styles[status]}`}>{label || status}</span>
}

type ModelState = 'Not downloaded' | 'Downloading' | 'Verifying' | 'Paused' | 'Downloaded' | 'Loading' | 'Active' | 'Unloaded' | 'Failed' | 'Incompatible'
const STATE_TONE: Record<ModelState, string> = {
  'Not downloaded': 'text-slate-400', Downloading: 'text-sky-300', Verifying: 'text-sky-300', Paused: 'text-amber-300', Downloaded: 'text-slate-200',
  Loading: 'text-sky-300', Active: 'text-emerald-300', Unloaded: 'text-slate-200', Failed: 'text-rose-300', Incompatible: 'text-rose-300',
}

const Fact = ({ label, children }: { label: string; children: any }) => (
  <div className="min-w-0"><dt className="text-[11.5px] text-slate-400 leading-tight">{label}</dt>
    <dd className="text-[13px] text-white font-medium leading-snug break-words">{children}</dd></div>
)

export default function LocalModelsPanel({ say }: { say: (t: string) => void }) {
  const [device, setDevice] = useState<LocalDeviceInfo | null>(null)
  const [downloaded, setDownloaded] = useState<DownloadedModelFile[]>([])
  const [usedBytes, setUsedBytes] = useState(0)
  const [progress, setProgress] = useState<Record<string, DownloadProgressEvent>>({})
  const [tier, setTier] = useState<'all' | ModelTier>('all')
  const [detail, setDetail] = useState<LocalModelSpec | null>(null)
  const [wifiOnly, setWifiOnly] = useState(true)
  const [offlineMode, setOfflineMode] = useState(() => localStorage.getItem(OFFLINE_MODE_KEY) === '1')
  const [activeId, setActiveId] = useState(() => localStorage.getItem(ACTIVE_MODEL_KEY) || '')
  const [loadedFile, setLoadedFile] = useState('')
  const [loadingId, setLoadingId] = useState('')
  const [needNativeApk, setNeedNativeApk] = useState(false)
  const [loading, setLoading] = useState(true)

  const refresh = async () => {
    if (!isNative) {
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      const [info, list, rt, prefs] = await Promise.all([
        LocalModelsBridge.getDeviceInfo(),
        LocalModelsBridge.listDownloaded(),
        LocalModelsBridge.getRuntimeStatus().catch((err) => {
          if (isNativeRuntimeMissingError(err)) setNeedNativeApk(true)
          return { loaded: false, filename: '' }
        }),
        syncLocalPrefsFromNative(),
      ])
      setDevice(info)
      const files = list.files || []
      setDownloaded(files)
      setUsedBytes(list.totalUsedBytes || 0)
      setLoadedFile(rt.loaded ? rt.filename : '')
      if (prefs.offlineMode) setOfflineMode(true)
      if (prefs.activeModelId) {
        setActiveId(prefs.activeModelId)
      } else {
        const firstInstalled = LOCAL_MODEL_REGISTRY.find((m) => files.some((f) => f.filename === m.filename))
        if (firstInstalled) {
          setActiveId(firstInstalled.id)
          localStorage.setItem(ACTIVE_MODEL_KEY, firstInstalled.id)
        }
      }
    } catch (e: any) {
      say(String(e?.message || 'Could not inspect Android hardware'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
    if (!isNative) return
    let handle: { remove: () => void } | null = null
    LocalModelsBridge.addListener('downloadProgress', (ev) => {
      setProgress((prev) => ({ ...prev, [ev.id]: ev }))
      if (ev.state === 'completed') {
        toast('Model downloaded and verified')
        window.dispatchEvent(new Event('fulato:models-changed'))
        refresh()
      } else if (ev.state === 'error' && ev.message) {
        toast(ev.message, false)
      }
    }).then((h) => { handle = h }).catch(() => {})
    return () => { handle?.remove() }
  }, [])

  if (!isNative) {
    return (
      <div className="space-y-4">
        <div className="rounded-xl bg-white/[0.03] border border-white/10 p-4 space-y-2">
          <div className="flex items-center gap-2 text-white font-semibold text-[15px]">
            <Cpu size={17} className="text-[#5b9dff]" />
            <span>Android On-Device Local Models</span>
          </div>
          <p className="text-[13px] text-slate-400 leading-relaxed">
            This store manages on-device Android AI models (6 GB+ RAM, 32 GB+ free internal storage). On Windows PC, manage local Ollama &amp; offline speech packs in <strong>General → Offline AI Models</strong>.
          </p>
        </div>
      </div>
    )
  }

  const eligibility = device ? evaluateDeviceEligibility(device) : null
  const isInstalled = (m: LocalModelSpec) => downloaded.some((f) => f.filename === m.filename)
  const visible = LOCAL_MODEL_REGISTRY.filter((m) => tier === 'all' || m.tier === tier)

  const startDownload = async (m: LocalModelSpec) => {
    if (!eligibility?.eligible) {
      return toast(eligibility?.reasons[0] || 'Device does not meet minimum requirements', false)
    }
    try {
      await LocalModelsBridge.downloadModel({ id: m.id, url: m.downloadUrl, filename: m.filename })
      say(`Downloading ${m.name}…`)
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const pauseDownload = async (m: LocalModelSpec) => {
    try { await LocalModelsBridge.pauseDownload({ id: m.id }) } catch {}
  }

  const cancelDownload = async (m: LocalModelSpec) => {
    try {
      await LocalModelsBridge.cancelDownload({ id: m.id, filename: m.filename })
      setProgress((p) => { const n = { ...p }; delete n[m.id]; return n })
    } catch {}
  }

  const removeModel = async (m: LocalModelSpec) => {
    if (activeId === m.id) {
      return toast('Switch or unload the active model before deleting it.', false)
    }
    if (!confirm(`Delete ${m.name} (${m.downloadSizeMb} MB) from device storage?`)) return
    try {
      await LocalModelsBridge.deleteModel({ filename: m.filename })
      toast(`Deleted ${m.name}`)
      refresh()
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const selectActive = async (m: LocalModelSpec) => {
    setLoadingId(m.id)
    try {
      const r = await LocalModelsBridge.loadModel({ filename: m.filename, maxTokens: Math.min(768, m.recommendedContext) })
      setNeedNativeApk(false)
      setLoadedFile(r.filename)
      setActiveId(m.id)
      localStorage.setItem(ACTIVE_MODEL_KEY, m.id)
      localStorage.setItem(OFFLINE_MODE_KEY, '1')
      setOfflineMode(true)
      LocalModelsBridge.setPrefs({ activeModelId: m.id, offlineMode: true }).catch(() => {})
      toast(`${m.name} loaded (${r.backend || 'LiteRT'}, ${(r.ms / 1000).toFixed(1)}s) — Offline AI ready!`)
    } catch (e: any) {
      if (isNativeRuntimeMissingError(e)) {
        setNeedNativeApk(true)
        toast('Install the latest FULATO.apk once to activate the native on-device AI engine.', false)
      } else {
        toast(String(e?.message || e), false)
      }
    } finally {
      setLoadingId('')
    }
  }

  const unloadActive = async () => {
    try {
      await LocalModelsBridge.unloadModel()
      setLoadedFile('')
      toast('Model unloaded from RAM')
    } catch {}
  }

  const toggleOffline = () => {
    const next = !offlineMode
    setOfflineMode(next)
    localStorage.setItem(OFFLINE_MODE_KEY, next ? '1' : '0')
    LocalModelsBridge.setPrefs({ offlineMode: next }).catch(() => {})
    say(next ? 'Offline AI Mode enabled (no cloud APIs)' : 'Cloud / Hybrid Mode active')
  }

  return (
    <div className="space-y-3.5 pb-6">
      {needNativeApk && (
        <div className="rounded-xl bg-amber-500/10 border border-amber-400/35 p-2.5 space-y-1.5 text-[11.5px] text-amber-100">
          <div className="flex items-center gap-1.5 font-semibold text-amber-200">
            <AlertTriangle size={14} className="shrink-0" />
            <span>One-time app update required for on-device AI</span>
          </div>
          <p className="text-amber-100/85 leading-snug">
            Your downloaded models stay saved. Install the latest release once to activate the native LiteRT-LM engine.
          </p>
          <a
            href="https://github.com/mahbub9179/fulato-ai-assistant/releases/latest"
            target="_blank"
            rel="noreferrer"
            className="btn btn-primary !h-8 !px-2.5 text-xs inline-flex"
          >
            <Download size={12} />Open Latest Release
          </a>
        </div>
      )}
      {/* 1. Offline AI Status */}
      <div className="rounded-xl bg-white/[0.03] border border-white/10 p-3 space-y-2">
        <div className="flex items-center gap-2">
          <WifiOff size={15} className={offlineMode ? 'text-emerald-300 shrink-0' : 'text-slate-400 shrink-0'} />
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-semibold text-white leading-tight">Offline AI Mode</div>
            <div className="text-[12px] text-slate-400 leading-snug">{offlineMode ? 'Local AI only. Cloud APIs are not called.' : 'Cloud / Hybrid. Cloud APIs may be used.'}</div>
          </div>
          <button type="button" role="switch" aria-checked={offlineMode} aria-label="Offline AI Mode" data-hit onClick={toggleOffline}
            className={`shrink-0 h-6 w-11 rounded-full relative transition-colors duration-150 ${offlineMode ? 'bg-[#3b82f6]' : 'bg-white/[0.12]'}`}>
            <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all duration-150 ${offlineMode ? 'left-[22px]' : 'left-0.5'}`} />
          </button>
        </div>
        <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5">
          <Fact label="Active model">{LOCAL_MODEL_REGISTRY.find((m) => loadedFile && m.filename === loadedFile)?.name || loadedFile || 'None loaded'}</Fact>
          <Fact label="Runtime">Google LiteRT-LM</Fact>
        </dl>
        {!loadedFile && <p className="text-[12px] text-slate-400 leading-snug">{downloaded.length ? 'Tap Load & Activate on a model below to chat offline.' : 'Download a model below, then tap Load & Activate to chat offline.'}</p>}
      </div>

      {/* 2. Device Compatibility & Storage */}
      <div className="rounded-xl bg-white/[0.03] border border-white/10 p-3 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[14px] font-semibold text-white flex items-center gap-2"><Cpu size={15} className="text-[#5b9dff]" />Device Compatibility</span>
          <button type="button" data-hit onClick={refresh} className="w-7 h-7 grid place-items-center text-slate-400 hover:text-white rounded-md" aria-label="Refresh hardware info" title="Refresh hardware info">
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
        {device ? (
          <>
            <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5">
              <Fact label="Physical RAM">{formatBytes(device.totalRamBytes)}</Fact>
              <Fact label="Free storage">{formatBytes(device.availStorageBytes)}</Fact>
              <Fact label="CPU">{device.primaryAbi}, {device.cpuCores} cores</Fact>
              <Fact label="Used by models">{formatBytes(usedBytes)}</Fact>
            </dl>
            <p className="text-[12px] text-slate-400 leading-snug">Minimum: 6 GB RAM, 32 GB free storage, ARM64.</p>
            {eligibility && !eligibility.eligible ? (
              <div className="rounded-lg bg-rose-500/10 border border-rose-400/30 px-2.5 py-1.5 text-[12px] text-rose-200 space-y-1">
                {eligibility.reasons.map((r) => (
                  <div key={r} className="flex items-start gap-1.5"><AlertTriangle size={13} className="shrink-0 mt-0.5" /><span>{r}</span></div>
                ))}
              </div>
            ) : (
              <div className="rounded-lg bg-emerald-500/10 border border-emerald-400/25 px-2.5 py-1.5 text-[12px] text-emerald-200 flex items-center gap-1.5">
                <CheckCircle2 size={13} className="shrink-0" />
                <span className="truncate">Eligible · {device.deviceModel.trim()} (Android {device.androidRelease})</span>
              </div>
            )}
          </>
        ) : (
          <div className="flex items-center gap-2 text-xs text-slate-400"><Loader2 size={13} className="animate-spin" />Inspecting device hardware…</div>
        )}
      </div>

      {/* 3. Model Store Controls */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-[14px] font-semibold text-white">Model Store <span className="text-[11.5px] font-normal text-slate-500">v{REGISTRY_VERSION}</span></span>
          <label className="flex items-center gap-1.5 min-h-8 text-[12px] text-slate-400 cursor-pointer">
            <input type="checkbox" checked={wifiOnly} onChange={(e) => setWifiOnly(e.target.checked)} />Wi-Fi preferred
          </label>
        </div>

        <div className="flex gap-1.5 overflow-x-auto no-scrollbar -mt-1 pt-1 pb-0.5" role="group" aria-label="Model size">
          {([['all', 'All'], ['lightweight', 'Lightweight'], ['standard', 'Standard'], ['advanced', 'Advanced']] as const).map(([id, label]) => (
            <button key={id} type="button" data-hit aria-pressed={tier === id} onClick={() => setTier(id)}
              className={`h-8 px-3 rounded-full text-[12.5px] font-medium whitespace-nowrap border transition ${
                tier === id ? 'border-[#2563eb] bg-[#2563eb]/15 text-white' : 'border-white/10 bg-white/[0.03] text-slate-400'
              }`}>{label}</button>
          ))}
        </div>

        <div className="space-y-2">
          {!visible.length && <p className="text-[13px] text-slate-400 py-2">No models in this size yet.</p>}
          {visible.map((m) => {
            const installed = isInstalled(m)
            const ev = progress[m.id]
            const downloading = ev?.state === 'downloading' || ev?.state === 'verifying'
            const pct = ev?.totalBytes ? Math.min(100, Math.round((ev.downloadedBytes / ev.totalBytes) * 100)) : 0
            const compat = device ? evaluateModelCompatibility(device, m) : null
            const isActive = activeId === m.id
            const isLoaded = isActive && loadedFile === m.filename
            const blocked = !eligibility?.eligible || compat?.status === 'Unsupported' || compat?.status === 'Requires More Storage' || compat?.status === 'Requires More RAM'
            const state: ModelState = loadingId === m.id ? 'Loading' : isLoaded ? 'Active' : installed ? (isActive ? 'Unloaded' : 'Downloaded')
              : ev?.state === 'verifying' ? 'Verifying' : downloading ? 'Downloading' : ev?.state === 'paused' ? 'Paused' : ev?.state === 'error' ? 'Failed'
              : device && blocked ? 'Incompatible' : 'Not downloaded'

            return (
              <div key={m.id} className="rounded-xl bg-white/[0.03] border border-white/10 p-3 space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="text-[14px] leading-snug font-semibold text-white min-w-0 break-words">{m.name}</div>
                  {compat && <CompatBadge status={compat.status} />}
                </div>
                <div className="text-[12px] text-slate-400 leading-snug">{m.developer} · {m.parameters} · {m.quantization} · {m.license}</div>
                <div className="text-[12px] text-slate-300 leading-snug">{m.downloadSizeMb} MB download · ~{m.estimatedRamGb} GB RAM · {m.format}</div>
                <div role="status" className={`flex items-center gap-1.5 text-[12px] font-medium ${STATE_TONE[state]}`}>
                  <span className="w-1.5 h-1.5 rounded-full bg-current shrink-0" aria-hidden />{state}
                  {state === 'Failed' && ev?.message && <span className="font-normal min-w-0 break-words">{ev.message}</span>}
                </div>

                {downloading && ev && (
                  <div className="space-y-1">
                    <div className="flex justify-between text-[11px] text-sky-300">
                      <span>{ev.state === 'verifying' ? 'Verifying SHA-256…' : `${pct}% · ${formatBytes(ev.downloadedBytes)} / ${formatBytes(ev.totalBytes)}`}</span>
                      {ev.speedBps > 0 && <span>{formatBytes(ev.speedBps)}/s</span>}
                    </div>
                    <div className="h-1.5 rounded-full bg-white/10 overflow-hidden">
                      <div className="h-full bg-[#2563eb] transition-all duration-300" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  {installed ? (
                    <>
                      <button type="button" disabled={!!loadingId || isLoaded} onClick={() => selectActive(m)}
                        className={`btn !h-8 !px-2.5 text-xs ${isLoaded ? '' : 'btn-primary'}`}>
                        {loadingId === m.id ? <Loader2 size={12} className="animate-spin" /> : <ShieldCheck size={12} />}
                        {loadingId === m.id ? 'Loading…' : isLoaded ? 'Active' : 'Load & Activate'}
                      </button>
                      {loadedFile === m.filename && (
                        <button type="button" onClick={unloadActive} className="btn !h-8 !px-2 text-xs">Unload</button>
                      )}
                      <button type="button" onClick={() => removeModel(m)} className="btn !h-8 !px-2 text-xs text-rose-300">
                        <Trash2 size={12} /><span className="max-[359px]:sr-only">Delete</span>
                      </button>
                    </>
                  ) : downloading ? (
                    <>
                      <button type="button" onClick={() => pauseDownload(m)} className="btn !h-8 !px-2.5 text-xs"><Pause size={12} />Pause</button>
                      <button type="button" onClick={() => cancelDownload(m)} className="btn !h-8 !px-2 text-xs text-rose-300"><X size={12} />Cancel</button>
                    </>
                  ) : (
                    <button type="button" onClick={() => startDownload(m)}
                      disabled={blocked}
                      className="btn btn-primary !h-8 !px-3 text-xs">
                      {ev?.state === 'paused' ? <><Play size={12} />Resume</> : <><Download size={12} />{ev?.state === 'error' ? 'Try again' : 'Download'}</>}
                    </button>
                  )}
                  <button type="button" aria-expanded={detail?.id === m.id} onClick={() => setDetail(detail?.id === m.id ? null : m)} className="btn !h-8 !px-2 text-xs ml-auto">
                    <Info size={12} />Details
                  </button>
                </div>

                {detail?.id === m.id && compat && (
                  <div className="rounded-lg bg-black/30 border border-white/[.07] p-2.5 text-[12px] leading-snug text-slate-300 space-y-1 break-words">
                    <div><strong>Runtime:</strong> {m.runtime}</div>
                    <div><strong>Capabilities:</strong> {m.capabilities.join(', ')}</div>
                    <div><strong>Storage needed (incl. reserve):</strong> {formatBytes(compat.storage.totalRequiredBytes)}</div>
                    <div><strong>Compatibility:</strong> {compat.reason}</div>
                    <div className="text-slate-400">{m.notes}</div>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
