/** FULATO Platform-Aware Local AI Model Store & Device Compatibility Panel.
 *  Supports universal Windows PC local models (any GPU CUDA/Vulkan or CPU via Ollama)
 *  and Android on-device LiteRT-LM models (Gemma 3n E2B & Qwen 2.5 on any ARM64 phone). */
import { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle, CheckCircle2, Cpu, Download, ExternalLink, Info, KeyRound,
  Loader2, Monitor, Pause, Play, RefreshCw, ShieldCheck, Smartphone, Trash2, WifiOff, X,
} from 'lucide-react'
import { sure } from './ConfirmDialog'
import { api, isNative, post, toast, useStore } from './api'
import {
  CompatibilityState, DownloadedModelFile, DownloadProgressEvent,
  evaluateDeviceEligibility, evaluateModelCompatibility, formatBytes,
  isNativeRuntimeMissingError, LOCAL_MODEL_REGISTRY, LocalDeviceInfo, LocalModelsBridge,
  localModelUsed, LocalModelSpec, ModelTier, REGISTRY_VERSION, syncLocalPrefsFromNative,
} from './localModels'

const OFFLINE_MODE_KEY = 'fulato.local.offline_mode'
const ACTIVE_MODEL_KEY = 'fulato.local.active_model'

type AnyCompat = CompatibilityState | 'Requires More VRAM' | 'Ollama Required'

function CompatBadge({ status, label }: { status: AnyCompat; label?: string }) {
  const styles: Record<AnyCompat, string> = {
    Recommended: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/35',
    Compatible: 'bg-sky-500/15 text-sky-300 ring-sky-500/35',
    'Limited Performance': 'bg-amber-500/15 text-amber-300 ring-amber-500/35',
    'Not Recommended': 'bg-amber-500/15 text-amber-300 ring-amber-500/35',
    Unsupported: 'bg-rose-500/15 text-rose-300 ring-rose-500/35',
    'Requires More Storage': 'bg-rose-500/15 text-rose-300 ring-rose-500/35',
    'Requires More RAM': 'bg-rose-500/15 text-rose-300 ring-rose-500/35',
    'Requires More VRAM': 'bg-rose-500/15 text-rose-300 ring-rose-500/35',
    'Ollama Required': 'bg-amber-500/15 text-amber-300 ring-amber-500/35',
  }
  return (
    <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-medium ring-1 whitespace-nowrap shrink-0 ${styles[status] || styles.Compatible}`}>
      {label || status}
    </span>
  )
}

type ModelState =
  | 'Not downloaded'
  | 'Downloading'
  | 'Verifying'
  | 'Paused'
  | 'Downloaded'
  | 'Loading'
  | 'Active'
  | 'Unloaded'
  | 'Failed'
  | 'Incompatible'

const STATE_TONE: Record<ModelState, string> = {
  'Not downloaded': 'text-[var(--text-3)]',
  Downloading: 'text-sky-300',
  Verifying: 'text-sky-300',
  Paused: 'text-amber-300',
  Downloaded: 'text-[var(--text-2)]',
  Loading: 'text-sky-300',
  Active: 'text-emerald-300',
  Unloaded: 'text-[var(--text-2)]',
  Failed: 'text-rose-300',
  Incompatible: 'text-rose-300',
}

const Fact = ({ label, children }: { label: string; children: any }) => (
  <div className="min-w-0">
    <dt className="text-[11.5px] text-[var(--text-3)] leading-tight">{label}</dt>
    <dd className="text-[13px] text-[var(--text-1)] font-semibold leading-snug break-words">{children}</dd>
  </div>
)

type PcHardware = {
  gpu_name: string
  cuda: boolean
  acceleration?: string
  vram_total_gb: number
  vram_free_gb: number
  ram_total_gb: number
  ram_free_gb: number
  disk_free_gb: number
  ollama_online: boolean
  installed_count: number
}

type PcModelBenchmark = {
  ttft_s?: number
  tokens_per_sec?: number
  load_time_s?: number
  peak_vram_mb?: number
  passed_prompts?: number
  total_prompts?: number
}

type PcCatalogModel = {
  id: string
  ollama_tag: string
  name: string
  publisher: string
  parameters: string
  architecture: string
  quantization: string
  download_size_gb: number
  installed_size_gb?: number
  estimated_ram_gb: number
  recommended_vram_gb: number
  min_vram_gb: number
  context_length: number
  max_context_length: number
  runtime: string
  modalities: string[]
  languages: string
  license: string
  official_source: string
  sha256: string
  category: ModelTier
  badges?: string[]
  notes: string
  installed: boolean
  active: boolean
  loaded_in_vram: boolean
  recommended_for_device?: boolean
  compatibility: { status: AnyCompat; reason: string }
  benchmark?: PcModelBenchmark
}

type PcPullJob = {
  running: boolean
  model_id: string
  status: string
  percent: number
  completed_bytes: number
  total_bytes: number
  error: string
}

type PcCatalogResponse = {
  hardware: PcHardware
  recommended_model_id?: string
  active_model: string
  models: PcCatalogModel[]
  pull_job: PcPullJob
  benchmark_meta?: { run_at: string; gpu: string } | null
}

function PcModelsView({ say }: { say: (t: string) => void }) {
  const user = useStore((s) => s.user)
  const isAdmin = user?.role === 'admin'
  const [data, setData] = useState<PcCatalogResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [err, setErr] = useState('')
  const [tier, setTier] = useState<'all' | ModelTier>('all')
  const [compatibleOnly, setCompatibleOnly] = useState(true)
  const [detailId, setDetailId] = useState<string | null>(null)
  const [busyId, setBusyId] = useState('')
  const pollRef = useRef<number | null>(null)

  const refresh = async () => {
    try {
      const res = await api<PcCatalogResponse>('/api/local-models/pc/catalog')
      setData(res)
      setErr('')
    } catch (e: any) {
      setErr(String(e?.message || 'Could not inspect PC hardware.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
    return () => { if (pollRef.current) window.clearInterval(pollRef.current) }
  }, [])

  useEffect(() => {
    const pulling = !!data?.pull_job?.running
    if (pulling && !pollRef.current) {
      pollRef.current = window.setInterval(refresh, 1500)
    } else if (!pulling && pollRef.current) {
      window.clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [data?.pull_job?.running])

  const startPull = async (m: PcCatalogModel) => {
    setBusyId(m.id)
    try {
      await post('/api/local-models/pc/pull', { model_id: m.id })
      say(`Downloading ${m.name} via Ollama…`)
      await refresh()
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  const cancelPull = async () => {
    try {
      await post('/api/local-models/pc/pull/cancel', {})
      toast('Download cancelled')
      await refresh()
    } catch {}
  }

  const activate = async (m: PcCatalogModel) => {
    setBusyId(m.id)
    try {
      await post('/api/local-models/pc/activate', { model_id: m.id })
      toast(`${m.name} activated for local PC inference!`)
      await refresh()
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  const unload = async (m: PcCatalogModel) => {
    setBusyId(m.id)
    try {
      await post('/api/local-models/pc/unload', { model_id: m.id })
      toast(`Unloaded ${m.name} from memory`)
      await refresh()
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  const remove = async (m: PcCatalogModel) => {
    if (!(await sure(`Delete ${m.name} (${m.installed_size_gb || m.download_size_gb} GB) from local Ollama storage?`))) return
    setBusyId(m.id)
    try {
      await post('/api/local-models/pc/delete', { model_id: m.id })
      toast(`Deleted ${m.name}`)
      await refresh()
    } catch (e: any) {
      toast(String(e?.message || e), false)
    } finally {
      setBusyId('')
    }
  }

  if (loading) {
    return (
      <div className="stg-card p-4 flex items-center gap-2 text-xs text-[var(--text-3)]">
        <Loader2 size={14} className="animate-spin" />Inspecting PC GPU, RAM, storage &amp; Ollama runtime…
      </div>
    )
  }

  if (err || !data) {
    return (
      <div className="stg-card p-4 space-y-2">
        <div className="text-[13.5px] font-semibold text-[var(--text-1)]">Desktop Engine Required</div>
        <p className="text-[12.5px] text-[var(--text-3)] leading-relaxed">
          {err || 'Connect to your FULATO PC engine to manage local Ollama models and inspect GPU/CPU compatibility.'}
        </p>
      </div>
    )
  }

  const hw = data.hardware
  const pull = data.pull_job
  const visible = data.models.filter((m) => {
    if (tier !== 'all' && m.category !== tier) return false
    if (compatibleOnly && !m.installed) {
      const st = m.compatibility.status
      if (st === 'Requires More VRAM' || st === 'Requires More RAM' || st === 'Requires More Storage') return false
    }
    return true
  })

  return (
    <div className="space-y-3.5 pb-6">
      <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/25 px-3.5 py-2.5 text-[12px] text-emerald-300 flex items-center gap-2">
        <WifiOff size={14} className="shrink-0" />
        <span>Once downloaded and activated, this model runs locally on your device. No AI API key or cloud inference is required.</span>
      </div>

      {/* Hardware & Runtime */}
      <div className="stg-card p-3.5 space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="text-[14px] font-semibold text-[var(--text-1)] flex items-center gap-2">
            <Monitor size={15} className="text-[#3b82f6]" />PC Hardware &amp; Compatibility
          </span>
          <button type="button" data-hit onClick={refresh} className="w-7 h-7 grid place-items-center text-[var(--text-3)] hover:text-[var(--text-1)] rounded-md" aria-label="Refresh hardware">
            <RefreshCw size={14} />
          </button>
        </div>
        <dl className="grid grid-cols-2 gap-x-3 gap-y-2">
          <Fact label="Processor / GPU">{hw.gpu_name}</Fact>
          <Fact label="Acceleration">{hw.acceleration || (hw.cuda ? 'CUDA GPU' : 'CPU')}{hw.vram_total_gb > 0 ? ` · ${hw.vram_total_gb} GB VRAM` : ''}</Fact>
          <Fact label="System RAM">{hw.ram_total_gb} GB ({hw.ram_free_gb} GB free)</Fact>
          <Fact label="Free storage">{hw.disk_free_gb} GB · Ollama {hw.ollama_online ? 'Online' : 'Offline'}</Fact>
        </dl>
        {!hw.ollama_online && (
          <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 px-2.5 py-1.5 text-[12px] text-amber-300">
            Ollama is not reachable on localhost:11434. Install/start Ollama to pull and run PC local models.
          </div>
        )}
      </div>

      {/* Filters */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-[14px] font-semibold text-[var(--text-1)]">PC Model Catalog</span>
          <label className="flex items-center gap-1.5 min-h-8 text-[12px] text-[var(--text-2)] cursor-pointer">
            <input type="checkbox" className="accent-[#2563eb]" checked={compatibleOnly} onChange={(e) => setCompatibleOnly(e.target.checked)} />
            Compatible only
          </label>
        </div>
        <div className="flex gap-1.5 overflow-x-auto no-scrollbar pt-0.5 pb-0.5" role="group" aria-label="PC model size">
          {([['all', 'All'], ['lightweight', 'Lightweight'], ['standard', 'Standard'], ['advanced', 'Advanced']] as const).map(([id, label]) => (
            <button key={id} type="button" data-hit aria-pressed={tier === id} onClick={() => setTier(id)}
              className={`h-8 px-3.5 rounded-full text-[12.5px] font-medium whitespace-nowrap border transition ${
                tier === id ? 'border-[#2563eb] bg-[#2563eb] !text-white shadow-sm' : 'border-[var(--border-1)] bg-[var(--surface-2)] text-[var(--text-2)] hover:text-[var(--text-1)]'
              }`}>{label}</button>
          ))}
        </div>

        <div className="space-y-2.5">
          {!visible.length && <p className="text-[13px] text-[var(--text-3)] py-2">No models match this filter. Uncheck “Compatible only” to inspect larger models.</p>}
          {visible.map((m) => {
            const pullingThis = pull.running && pull.model_id === m.ollama_tag
            const compat = m.compatibility
            const blocked = compat.status === 'Requires More VRAM' || compat.status === 'Requires More RAM' || compat.status === 'Requires More Storage'
            const state: ModelState = m.active ? 'Active'
              : pullingThis ? 'Downloading'
              : m.installed ? 'Downloaded'
              : blocked ? 'Incompatible'
              : 'Not downloaded'

            return (
              <div key={m.id} className="stg-card p-3.5 space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="text-[14px] leading-snug font-semibold text-[var(--text-1)] min-w-0 break-words">
                    {m.name}
                    {m.recommended_for_device && (
                      <span className="ml-2 px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300 text-[10.5px] font-medium align-middle">Best for this PC</span>
                    )}
                  </div>
                  <CompatBadge status={compat.status} />
                </div>
                <div className="text-[12px] text-[var(--text-3)] leading-snug">
                  {m.publisher} · {m.parameters} · {m.architecture} · {m.quantization} · {m.license}
                </div>
                <div className="text-[12px] text-[var(--text-2)] leading-snug">
                  {m.installed_size_gb || m.download_size_gb} GB · ~{m.estimated_ram_gb} GB RAM
                  {m.min_vram_gb > 0 ? ` · ${m.recommended_vram_gb} GB rec. VRAM` : ' · Runs on CPU or GPU'} · {m.runtime}
                </div>
                <div role="status" className={`flex items-center gap-1.5 text-[12px] font-medium ${STATE_TONE[state]}`}>
                  <span className="w-1.5 h-1.5 rounded-full bg-current shrink-0" aria-hidden />
                  {state}{m.loaded_in_vram ? ' · Loaded in memory' : ''}
                </div>

                {pullingThis && (
                  <div className="space-y-1">
                    <div className="flex justify-between text-[11px] text-sky-300">
                      <span>{pull.status} · {pull.percent}%</span>
                      {pull.total_bytes > 0 && <span>{formatBytes(pull.completed_bytes)} / {formatBytes(pull.total_bytes)}</span>}
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-500/20 overflow-hidden">
                      <div className="h-full bg-[#2563eb] transition-all duration-300" style={{ width: `${pull.percent}%` }} />
                    </div>
                  </div>
                )}

                {pull.error && pull.model_id === m.ollama_tag && !pull.running && (
                  <div className="text-[11.5px] text-rose-300">{pull.error}</div>
                )}

                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  {m.installed ? (
                    <>
                      <button type="button" disabled={!!busyId || m.active || !isAdmin} onClick={() => activate(m)}
                        className={`btn !h-8 !px-3 text-xs ${m.active ? '' : 'btn-primary'}`}>
                        {busyId === m.id ? <Loader2 size={12} className="animate-spin" /> : <ShieldCheck size={12} />}
                        {m.active ? 'Active' : 'Activate'}
                      </button>
                      {m.loaded_in_vram && isAdmin && (
                        <button type="button" disabled={!!busyId} onClick={() => unload(m)} className="btn !h-8 !px-2.5 text-xs">Unload</button>
                      )}
                      {isAdmin && !m.active && (
                        <button type="button" disabled={!!busyId} onClick={() => remove(m)} className="btn !h-8 !px-2.5 text-xs text-rose-300">
                          <Trash2 size={12} />Delete
                        </button>
                      )}
                    </>
                  ) : pullingThis ? (
                    <button type="button" onClick={cancelPull} className="btn !h-8 !px-2.5 text-xs text-rose-300">
                      <X size={12} />Cancel
                    </button>
                  ) : (
                    <button type="button"
                      disabled={!isAdmin || !hw.ollama_online || !!pull.running || blocked || busyId === m.id}
                      onClick={() => startPull(m)}
                      className="btn btn-primary !h-8 !px-3 text-xs">
                      <Download size={12} />Download ({m.download_size_gb} GB)
                    </button>
                  )}
                  <button type="button" aria-expanded={detailId === m.id} onClick={() => setDetailId(detailId === m.id ? null : m.id)}
                    className="btn !h-8 !px-2.5 text-xs ml-auto">
                    <Info size={12} />Details
                  </button>
                </div>

                {detailId === m.id && (
                  <div className="rounded-lg bg-[var(--surface-2)] border border-[var(--border-1)] p-2.5 text-[12px] leading-snug text-[var(--text-2)] space-y-1 break-words">
                    <div><strong>Context:</strong> {m.context_length.toLocaleString()} default ({m.max_context_length.toLocaleString()} max)</div>
                    <div><strong>Modalities:</strong> {m.modalities.join(', ')}</div>
                    <div><strong>Languages:</strong> {m.languages}</div>
                    <div><strong>Compatibility:</strong> {compat.reason}</div>
                    <div><strong>Integrity / Digest:</strong> <span className="font-mono text-[11px]">{m.sha256}</span></div>
                    <div>
                      <strong>Official source:</strong>{' '}
                      <a href={m.official_source} target="_blank" rel="noreferrer" className="text-sky-300 underline inline-flex items-center gap-1">
                        {m.official_source}<ExternalLink size={11} />
                      </a>
                    </div>
                    {m.benchmark && (
                      <div className="pt-1 border-t border-[var(--border-1)] text-emerald-300">
                        <strong>Measured Local Benchmark:</strong>{' '}
                        {m.benchmark.tokens_per_sec?.toFixed(1)} tok/s · TTFT {m.benchmark.ttft_s?.toFixed(2)}s ·
                        Load {m.benchmark.load_time_s?.toFixed(2)}s
                        {m.benchmark.peak_vram_mb ? ` · Peak VRAM ${(m.benchmark.peak_vram_mb / 1024).toFixed(1)} GB` : ''}
                        {typeof m.benchmark.passed_prompts === 'number' ? ` · ${m.benchmark.passed_prompts}/${m.benchmark.total_prompts} prompts` : ''}
                      </div>
                    )}
                    <div className="text-[var(--text-3)]">{m.notes}</div>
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

function AndroidModelsView({ say }: { say: (t: string) => void }) {
  const [device, setDevice] = useState<LocalDeviceInfo | null>(null)
  const [downloaded, setDownloaded] = useState<DownloadedModelFile[]>([])
  const [usedBytes, setUsedBytes] = useState(0)
  const [progress, setProgress] = useState<Record<string, DownloadProgressEvent>>({})
  const [tier, setTier] = useState<'all' | ModelTier>('all')
  const [compatibleOnly, setCompatibleOnly] = useState(true)
  const [detail, setDetail] = useState<LocalModelSpec | null>(null)
  const [wifiOnly, setWifiOnly] = useState(true)
  const [offlineMode, setOfflineMode] = useState(() => localStorage.getItem(OFFLINE_MODE_KEY) === '1')
  const [activeId, setActiveId] = useState(() => localStorage.getItem(ACTIVE_MODEL_KEY) || '')
  const [loadedFile, setLoadedFile] = useState('')
  const [loadingId, setLoadingId] = useState('')
  const [needNativeApk, setNeedNativeApk] = useState(false)
  const [loading, setLoading] = useState(true)
  const [tokenPromptFor, setTokenPromptFor] = useState<LocalModelSpec | null>(null)
  const [hfToken, setHfToken] = useState('')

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
      <div className="space-y-3">
        <div className="stg-card p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 text-[var(--text-1)] font-semibold text-[14px]">
            <Smartphone size={16} className="text-[#3b82f6]" />
            <span>Android On-Device Catalog (Google LiteRT-LM)</span>
          </div>
          <p className="text-[12.5px] text-[var(--text-3)] leading-relaxed">
            Open FULATO on any ARM64 Android phone (4 GB+ RAM) to download and run these verified offline models directly on the device without cloud APIs.
          </p>
        </div>
        {LOCAL_MODEL_REGISTRY.map((m) => (
          <div key={m.id} className="stg-card p-3.5 space-y-1">
            <div className="flex items-start justify-between gap-2">
              <div className="text-[13.5px] font-semibold text-[var(--text-1)]">{m.name}</div>
              {m.badges?.[0] && <CompatBadge status="Compatible" label={m.badges[0]} />}
            </div>
            <div className="text-[12px] text-[var(--text-3)]">
              {m.developer} · {m.parameters} · {m.quantization} · {m.license}
            </div>
            <div className="text-[12px] text-[var(--text-2)]">
              {m.downloadSizeMb} MB · {m.minRamGb} GB+ RAM ({m.recommendedRamGb} GB rec.) · {m.minStorageGb} GB+ free storage · {m.runtime}
            </div>
            <div className="text-[11.5px] text-[var(--text-3)]">{m.notes}</div>
          </div>
        ))}
      </div>
    )
  }

  const eligibility = device ? evaluateDeviceEligibility(device) : null
  const isInstalled = (m: LocalModelSpec) => downloaded.some((f) => f.filename === m.filename)

  const beginDownload = async (m: LocalModelSpec, token?: string) => {
    if (!eligibility?.eligible) {
      return toast(eligibility?.reasons[0] || 'Device does not meet minimum requirements', false)
    }
    try {
      await LocalModelsBridge.downloadModel({
        id: m.id,
        url: m.downloadUrl,
        filename: m.filename,
        sha256: m.sha256,
        ...(token ? { authToken: token } : {}),
      })
      say(`Downloading ${m.name}…`)
    } catch (e: any) {
      toast(String(e?.message || e), false)
    }
  }

  const startDownload = async (m: LocalModelSpec) => {
    if (m.gated) {
      setHfToken('')
      setTokenPromptFor(m)
      return
    }
    await beginDownload(m)
  }

  const confirmGatedDownload = async () => {
    const model = tokenPromptFor
    const tok = hfToken.trim()
    if (!model) return
    if (!tok) {
      toast('Enter your free Hugging Face access token to download this gated model.', false)
      return
    }
    setHfToken('')
    setTokenPromptFor(null)
    await beginDownload(model, tok)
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
    if (!(await sure(`Delete ${m.name} (${m.downloadSizeMb} MB) from device storage?`))) return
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
      localModelUsed()
      setNeedNativeApk(false)
      setLoadedFile(r.filename)
      setActiveId(m.id)
      localStorage.setItem(ACTIVE_MODEL_KEY, m.id)
      localStorage.setItem(OFFLINE_MODE_KEY, '1')
      setOfflineMode(true)
      LocalModelsBridge.setPrefs({ activeModelId: m.id, offlineMode: true }).catch(() => {})
      toast(`${m.name} loaded (${r.backend || 'LiteRT'}, ${(r.ms / 1000).toFixed(1)}s). Offline AI is ready.`)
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

  const visible = LOCAL_MODEL_REGISTRY.filter((m) => {
    if (tier !== 'all' && m.tier !== tier) return false
    if (compatibleOnly && device && !isInstalled(m)) {
      const compat = evaluateModelCompatibility(device, m)
      if (compat.status === 'Unsupported' || compat.status === 'Requires More RAM' || compat.status === 'Requires More Storage') return false
    }
    return true
  })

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
      <div className="stg-card p-3.5 space-y-2">
        <div className="flex items-center gap-2">
          <WifiOff size={15} className={offlineMode ? 'text-emerald-300 shrink-0' : 'text-[var(--text-3)] shrink-0'} />
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-semibold text-[var(--text-1)] leading-tight">Offline AI Mode</div>
            <div className="text-[12px] text-[var(--text-3)] leading-snug">
              Once downloaded and activated, this model runs locally on your device. No AI API key or cloud inference is required.
            </div>
          </div>
          <button type="button" role="switch" aria-checked={offlineMode} aria-label="Offline AI Mode" data-hit onClick={toggleOffline}
            className={`shrink-0 h-6 w-11 rounded-full relative transition-colors duration-150 ${offlineMode ? 'bg-[#2563eb]' : 'bg-slate-500/35'}`}>
            <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all duration-150 ${offlineMode ? 'left-[22px]' : 'left-0.5'}`} />
          </button>
        </div>
        <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5">
          <Fact label="Active model">{LOCAL_MODEL_REGISTRY.find((m) => loadedFile && m.filename === loadedFile)?.name || loadedFile || 'None loaded'}</Fact>
          <Fact label="Runtime">Google LiteRT-LM</Fact>
        </dl>
        {!loadedFile && <p className="text-[12px] text-[var(--text-3)] leading-snug">{downloaded.length ? 'Tap Load & Activate on a model below to chat offline.' : 'Download a model below, then tap Load & Activate to chat offline.'}</p>}
      </div>

      {/* 2. Device Compatibility & Storage */}
      <div className="stg-card p-3.5 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[14px] font-semibold text-[var(--text-1)] flex items-center gap-2"><Cpu size={15} className="text-[#3b82f6]" />Device Compatibility</span>
          <button type="button" data-hit onClick={refresh} className="w-7 h-7 grid place-items-center text-[var(--text-3)] hover:text-[var(--text-1)] rounded-md" aria-label="Refresh hardware info" title="Refresh hardware info">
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
            <p className="text-[12px] text-[var(--text-3)] leading-snug">Works on any ARM64 phone with 4 GB+ RAM (6–8 GB+ RAM &amp; 12–16 GB+ free storage recommended for larger models).</p>
            {eligibility && !eligibility.eligible ? (
              <div className="rounded-lg bg-rose-500/10 border border-rose-500/30 px-2.5 py-1.5 text-[12px] text-rose-300 space-y-1">
                {eligibility.reasons.map((r) => (
                  <div key={r} className="flex items-start gap-1.5"><AlertTriangle size={13} className="shrink-0 mt-0.5" /><span>{r}</span></div>
                ))}
              </div>
            ) : (
              <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/25 px-2.5 py-1.5 text-[12px] text-emerald-300 flex items-center gap-1.5">
                <CheckCircle2 size={13} className="shrink-0" />
                <span className="truncate">Eligible · {device.deviceModel.trim()} (Android {device.androidRelease})</span>
              </div>
            )}
          </>
        ) : (
          <div className="flex items-center gap-2 text-xs text-[var(--text-3)]"><Loader2 size={13} className="animate-spin" />Inspecting device hardware…</div>
        )}
      </div>

      {/* Gated Hugging Face Token Prompt (in memory only) */}
      {tokenPromptFor && (
        <div className="stg-card border-sky-500/35 p-3.5 space-y-2.5">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-1.5 text-[13.5px] font-semibold text-[var(--text-1)]">
              <KeyRound size={15} className="text-[#3b82f6]" />
              <span>Authorize {tokenPromptFor.name}</span>
            </div>
            <button type="button" onClick={() => { setTokenPromptFor(null); setHfToken('') }} className="text-[var(--text-3)] hover:text-[var(--text-1)]"><X size={15} /></button>
          </div>
          <p className="text-[12px] text-[var(--text-2)] leading-snug">
            Google’s Gemma 3n repository requires accepting the{' '}
            <a href={tokenPromptFor.repoUrl} target="_blank" rel="noreferrer" className="text-sky-300 underline">
              Gemma Terms of Use
            </a>{' '}
            on Hugging Face and pasting a free read token (`hf_...`). Your token is kept in memory only and never stored.
          </p>
          <input
            type="password"
            value={hfToken}
            onChange={(e) => setHfToken(e.target.value)}
            placeholder="hf_..."
            className="field w-full"
            autoComplete="off"
          />
          <div className="flex items-center justify-end gap-2">
            <button type="button" onClick={() => { setTokenPromptFor(null); setHfToken('') }} className="btn !h-8 !px-2.5 text-xs">Cancel</button>
            <button type="button" onClick={confirmGatedDownload} className="btn btn-primary !h-8 !px-3 text-xs">
              <Download size={12} />Start Download
            </button>
          </div>
        </div>
      )}

      {/* 3. Model Store Controls */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-[14px] font-semibold text-[var(--text-1)]">Model Store <span className="text-[11.5px] font-normal text-[var(--text-3)]">v{REGISTRY_VERSION}</span></span>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-1.5 min-h-8 text-[12px] text-[var(--text-2)] cursor-pointer">
              <input type="checkbox" className="accent-[#2563eb]" checked={compatibleOnly} onChange={(e) => setCompatibleOnly(e.target.checked)} />Compatible only
            </label>
            <label className="flex items-center gap-1.5 min-h-8 text-[12px] text-[var(--text-2)] cursor-pointer">
              <input type="checkbox" className="accent-[#2563eb]" checked={wifiOnly} onChange={(e) => setWifiOnly(e.target.checked)} />Wi-Fi preferred
            </label>
          </div>
        </div>

        <div className="flex gap-1.5 overflow-x-auto no-scrollbar -mt-1 pt-1 pb-0.5" role="group" aria-label="Model size">
          {([['all', 'All'], ['lightweight', 'Lightweight'], ['standard', 'Standard'], ['advanced', 'Advanced']] as const).map(([id, label]) => (
            <button key={id} type="button" data-hit aria-pressed={tier === id} onClick={() => setTier(id)}
              className={`h-8 px-3.5 rounded-full text-[12.5px] font-medium whitespace-nowrap border transition ${
                tier === id ? 'border-[#2563eb] bg-[#2563eb] !text-white shadow-sm' : 'border-[var(--border-1)] bg-[var(--surface-2)] text-[var(--text-2)] hover:text-[var(--text-1)]'
              }`}>{label}</button>
          ))}
        </div>

        <div className="space-y-2.5">
          {!visible.length && <p className="text-[13px] text-[var(--text-3)] py-2">No compatible models match this filter. Uncheck “Compatible only” to view all entries.</p>}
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
              <div key={m.id} className="stg-card p-3.5 space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="text-[14px] leading-snug font-semibold text-[var(--text-1)] min-w-0 break-words">{m.name}</div>
                  {compat && <CompatBadge status={compat.status} />}
                </div>
                <div className="text-[12px] text-[var(--text-3)] leading-snug">{m.developer} · {m.parameters} · {m.architecture} · {m.quantization} · {m.license}</div>
                <div className="text-[12px] text-[var(--text-2)] leading-snug">{m.downloadSizeMb} MB download · ~{m.estimatedRamGb} GB RAM · {m.runtime}</div>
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
                    <div className="h-1.5 rounded-full bg-slate-500/20 overflow-hidden">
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
                      {ev?.state === 'paused' ? <><Play size={12} />Resume</> : <><Download size={12} />{ev?.state === 'error' ? 'Try again' : m.gated ? 'Authorize & Download' : 'Download'}</>}
                    </button>
                  )}
                  <button type="button" aria-expanded={detail?.id === m.id} onClick={() => setDetail(detail?.id === m.id ? null : m)} className="btn !h-8 !px-2 text-xs ml-auto">
                    <Info size={12} />Details
                  </button>
                </div>

                {detail?.id === m.id && compat && (
                  <div className="rounded-lg bg-[var(--surface-2)] border border-[var(--border-1)] p-2.5 text-[12px] leading-snug text-[var(--text-2)] space-y-1 break-words">
                    <div><strong>Runtime:</strong> {m.runtime} ({m.format})</div>
                    <div><strong>Modalities:</strong> {m.modalities.join(', ')}</div>
                    <div><strong>Languages:</strong> {m.languages}</div>
                    <div><strong>Capabilities:</strong> {m.capabilities.join(', ')}</div>
                    <div><strong>Storage needed (incl. reserve):</strong> {formatBytes(compat.storage.totalRequiredBytes)}</div>
                    <div><strong>Compatibility:</strong> {compat.reason}</div>
                    <div><strong>SHA-256:</strong> <span className="font-mono text-[11px] break-all">{m.sha256}</span></div>
                    <div>
                      <strong>Official source:</strong>{' '}
                      <a href={m.repoUrl} target="_blank" rel="noreferrer" className="text-sky-300 underline inline-flex items-center gap-1">
                        {m.repoUrl}<ExternalLink size={11} />
                      </a>
                    </div>
                    <div className="text-[var(--text-3)]">{m.notes}</div>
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

export default function LocalModelsPanel({ say }: { say: (t: string) => void }) {
  const [platformTab, setPlatformTab] = useState<'pc' | 'android'>(() => (isNative ? 'android' : 'pc'))

  return (
    <div className="space-y-3">
      <div className="stg-seg grid grid-cols-2 gap-1" role="tablist" aria-label="Local model platform">
        <button type="button" role="tab" aria-selected={platformTab === 'pc'} onClick={() => setPlatformTab('pc')}
          className={`stg-seg-btn flex items-center justify-center gap-1.5 ${platformTab === 'pc' ? 'is-active' : ''}`}>
          <Monitor size={14} />Windows PC
        </button>
        <button type="button" role="tab" aria-selected={platformTab === 'android'} onClick={() => setPlatformTab('android')}
          className={`stg-seg-btn flex items-center justify-center gap-1.5 ${platformTab === 'android' ? 'is-active' : ''}`}>
          <Smartphone size={14} />Android Phone
        </button>
      </div>
      {platformTab === 'pc' ? <PcModelsView say={say} /> : <AndroidModelsView say={say} />}
    </div>
  )
}
