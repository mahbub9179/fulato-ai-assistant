/** FULATO Android On-Device Local AI Model Registry, Device Compatibility Engine,
 *  Capacitor LocalModels bridge, and Unified LocalRuntimeAdapter interface. */
import { registerPlugin } from '@capacitor/core'

export type LocalDeviceInfo = {
  totalRamBytes: number
  availRamBytes: number
  lowMemory: boolean
  totalStorageBytes: number
  availStorageBytes: number
  primaryAbi: string
  supportedAbis: string[]
  isArm64: boolean
  cpuCores: number
  sdkInt: number
  androidRelease: string
  deviceModel: string
  meetsMinRam: boolean
  meetsMinStorage: boolean
}

export type DownloadedModelFile = {
  filename: string
  sizeBytes: number
  updatedAt: number
}

export type DownloadProgressEvent = {
  id: string
  state: 'downloading' | 'paused' | 'verifying' | 'completed' | 'error'
  downloadedBytes: number
  totalBytes: number
  speedBps: number
  message: string
}

export const LocalModelsBridge = registerPlugin<{
  getDeviceInfo(): Promise<LocalDeviceInfo>
  listDownloaded(): Promise<{ files: DownloadedModelFile[]; totalUsedBytes: number }>
  downloadModel(o: { id: string; url: string; filename: string; sha256?: string; authToken?: string }): Promise<{ started: boolean }>
  pauseDownload(o: { id: string }): Promise<void>
  cancelDownload(o: { id: string; filename: string }): Promise<void>
  deleteModel(o: { filename: string }): Promise<{ deleted: boolean }>
  loadModel(o: { filename: string; maxTokens?: number }): Promise<{ ok: boolean; filename: string; backend?: string; ms: number }>
  generate(o: { prompt: string }): Promise<{ text: string; filename: string; ms: number }>
  unloadModel(): Promise<{ unloaded: boolean }>
  getRuntimeStatus(): Promise<{ loaded: boolean; filename: string }>
  getPrefs(): Promise<{ activeModelId: string; offlineMode: boolean }>
  setPrefs(o: { activeModelId?: string; offlineMode?: boolean }): Promise<{ ok: boolean }>
  addListener(event: 'downloadProgress', fn: (e: DownloadProgressEvent) => void): Promise<{ remove: () => void }>
}>('LocalModels')

export type ModelTier = 'lightweight' | 'standard' | 'advanced'
export type CompatibilityState =
  | 'Recommended'
  | 'Compatible'
  | 'Limited Performance'
  | 'Not Recommended'
  | 'Unsupported'
  | 'Requires More Storage'
  | 'Requires More RAM'

export type LocalModelSpec = {
  id: string
  platform: 'android'
  name: string
  family: string
  developer: string
  version: string
  tier: ModelTier
  parameters: string
  architecture: string
  quantization: string
  format: 'GGUF' | 'LiteRT-LM'
  runtime: 'llama.cpp (Android ARM64)' | 'Google LiteRT-LM'
  downloadSizeMb: number
  estimatedRamGb: number
  minRamGb: number
  recommendedRamGb: number
  minStorageGb: number
  recommendedContext: number
  license: string
  modalities: string[]
  languages: string
  capabilities: string[]
  filename: string
  sha256: string
  repoUrl: string
  downloadUrl: string
  promptFormat: 'chatml' | 'gemma'
  gated?: boolean
  badges?: string[]
  notes: string
}

export const REGISTRY_VERSION = '2026.12.3'

/** Verified open-weight MediaPipe/LiteRT-LM (.task) models from official Hugging Face repos (never bundled in APK). */
export const LOCAL_MODEL_REGISTRY: LocalModelSpec[] = [
  {
    id: 'gemma-3n-e2b-it-litert',
    platform: 'android',
    name: 'Google Gemma 3n E2B Instruct',
    family: 'Gemma 3n',
    developer: 'Google DeepMind',
    version: '3n-E2B-it',
    tier: 'standard',
    parameters: 'E2B (2B effective / 5B total MatFormer)',
    architecture: 'Gemma 3n (MatFormer)',
    quantization: 'INT4',
    format: 'LiteRT-LM',
    runtime: 'Google LiteRT-LM',
    downloadSizeMb: 2991,
    estimatedRamGb: 3.8,
    minRamGb: 6,
    recommendedRamGb: 8,
    minStorageGb: 6,
    recommendedContext: 2048,
    license: 'Gemma Terms of Use',
    modalities: ['Text'],
    languages: 'Multilingual (140+ languages including Bengali, English, Hindi)',
    capabilities: ['Offline Chat', 'Multilingual', 'Reasoning', 'Writing', 'Summarization'],
    filename: 'gemma-3n-E2B-it-int4.task',
    sha256: 'a7f544cfee68f579fabadb22aa9284faa4020a0f5358d0e15b49fdd4cefe4200',
    repoUrl: 'https://huggingface.co/google/gemma-3n-E2B-it-litert-preview',
    downloadUrl: 'https://huggingface.co/google/gemma-3n-E2B-it-litert-preview/resolve/main/gemma-3n-E2B-it-int4.task',
    promptFormat: 'gemma',
    gated: true,
    badges: ['Primary', 'Best Multilingual'],
    notes: 'Primary Android offline model. Requires accepting Google Gemma Terms of Use and a free Hugging Face token to download; runs 100% offline afterward.',
  },
  {
    id: 'qwen2.5-0.5b-litert',
    platform: 'android',
    name: 'Qwen 2.5 0.5B Instruct (Offline)',
    family: 'Qwen 2.5',
    developer: 'Alibaba Qwen / LiteRT Community',
    version: '2.5',
    tier: 'lightweight',
    parameters: '0.5B',
    architecture: 'Qwen2.5',
    quantization: 'INT8 (q8_ekv1280)',
    format: 'LiteRT-LM',
    runtime: 'Google LiteRT-LM',
    downloadSizeMb: 521,
    estimatedRamGb: 1.4,
    minRamGb: 4,
    recommendedRamGb: 6,
    minStorageGb: 3,
    recommendedContext: 1280,
    license: 'Apache-2.0',
    modalities: ['Text'],
    languages: 'Multilingual (29+ languages)',
    capabilities: ['Offline Chat', 'Multilingual', 'Summarization', 'Lightweight'],
    filename: 'Qwen2.5-0.5B-Instruct_multi-prefill-seq_q8_ekv1280.task',
    sha256: 'e608953f169aeb1bd7b9155fec2559825e08453fc209b84eda3a781ed0452fd2',
    repoUrl: 'https://huggingface.co/litert-community/Qwen2.5-0.5B-Instruct',
    downloadUrl: 'https://huggingface.co/litert-community/Qwen2.5-0.5B-Instruct/resolve/main/Qwen2.5-0.5B-Instruct_multi-prefill-seq_q8_ekv1280.task',
    promptFormat: 'chatml',
    badges: ['Fastest', 'No Token'],
    notes: 'Fastest offline multilingual model. Runs on the phone itself with Google LiteRT-LM, on 6 GB+ RAM phones.',
  },
  {
    id: 'qwen2.5-1.5b-litert',
    platform: 'android',
    name: 'Qwen 2.5 1.5B Instruct (Offline)',
    family: 'Qwen 2.5',
    developer: 'Alibaba Qwen / LiteRT Community',
    version: '2.5',
    tier: 'lightweight',
    parameters: '1.5B',
    architecture: 'Qwen2.5',
    quantization: 'INT8 (q8_ekv1280)',
    format: 'LiteRT-LM',
    runtime: 'Google LiteRT-LM',
    downloadSizeMb: 1524,
    estimatedRamGb: 2.8,
    minRamGb: 6,
    recommendedRamGb: 8,
    minStorageGb: 6,
    recommendedContext: 1280,
    license: 'Apache-2.0',
    modalities: ['Text'],
    languages: 'Multilingual (29+ languages)',
    capabilities: ['Offline Chat', 'Multilingual', 'Writing', 'Coding', 'Summarization'],
    filename: 'Qwen2.5-1.5B-Instruct_multi-prefill-seq_q8_ekv1280.task',
    sha256: '8d867a7c93a6acf2892f08e0174e2f6f351ad256b7e3cfb6d6cd9c89794b42e0',
    repoUrl: 'https://huggingface.co/litert-community/Qwen2.5-1.5B-Instruct',
    downloadUrl: 'https://huggingface.co/litert-community/Qwen2.5-1.5B-Instruct/resolve/main/Qwen2.5-1.5B-Instruct_multi-prefill-seq_q8_ekv1280.task',
    promptFormat: 'chatml',
    badges: ['No Token'],
    notes: 'High-quality offline assistant & multilingual writer for 6 GB–8 GB+ RAM Android phones.',
  },
  {
    id: 'qwen2.5-1.5b-4k-litert',
    platform: 'android',
    name: 'Qwen 2.5 1.5B Long Context (4K)',
    family: 'Qwen 2.5',
    developer: 'Alibaba Qwen / LiteRT Community',
    version: '2.5',
    tier: 'standard',
    parameters: '1.5B',
    architecture: 'Qwen2.5',
    quantization: 'INT8 (q8_ekv4096)',
    format: 'LiteRT-LM',
    runtime: 'Google LiteRT-LM',
    downloadSizeMb: 1525,
    estimatedRamGb: 3.2,
    minRamGb: 6,
    recommendedRamGb: 8,
    minStorageGb: 6,
    recommendedContext: 4096,
    license: 'Apache-2.0',
    modalities: ['Text'],
    languages: 'Multilingual (29+ languages)',
    capabilities: ['Offline Chat', 'Multilingual', 'Long Context', 'Coding', 'Documents'],
    filename: 'Qwen2.5-1.5B-Instruct_multi-prefill-seq_q8_ekv4096.task',
    sha256: '82968d0a6c3872cf016fdbcfc591571605f4c7fd2b0f64d2533df502cc6596b3',
    repoUrl: 'https://huggingface.co/litert-community/Qwen2.5-1.5B-Instruct',
    downloadUrl: 'https://huggingface.co/litert-community/Qwen2.5-1.5B-Instruct/resolve/main/Qwen2.5-1.5B-Instruct_multi-prefill-seq_q8_ekv4096.task',
    promptFormat: 'chatml',
    badges: ['No Token'],
    notes: 'Extended 4096-token context window for longer conversations & document analysis on 8 GB+ RAM phones.',
  },
]

export const OFFLINE_MODE_KEY = 'fulato.local.offline_mode'
export const ACTIVE_MODEL_KEY = 'fulato.local.active_model'

export function isOfflineLocalMode(): boolean {
  try { return localStorage.getItem(OFFLINE_MODE_KEY) === '1' } catch { return false }
}

export function getActiveLocalModelSpec(): LocalModelSpec | null {
  try {
    const id = localStorage.getItem(ACTIVE_MODEL_KEY) || ''
    return LOCAL_MODEL_REGISTRY.find((m) => m.id === id) || null
  } catch { return null }
}

export function isNativeRuntimeMissingError(err: unknown): boolean {
  const msg = String((err as any)?.message || err || '').toLowerCase()
  return msg.includes('is not implemented on android') || msg.includes('plugin is not implemented')
}

export async function listDownloadedLocalModelOptions(): Promise<
  { value: string; label: string; group: string; note: string }[]
> {
  try {
    const list = await LocalModelsBridge.listDownloaded()
    const files = (list.files || []).filter((f) => f.filename.toLowerCase().endsWith('.task'))
    return files.map((f) => {
      const spec = LOCAL_MODEL_REGISTRY.find((m) => m.filename === f.filename)
      const id = spec?.id || f.filename
      return {
        value: `local:${id}`,
        label: spec?.name || f.filename.replace(/\.task$/i, ''),
        group: 'Local AI (On-Device)',
        note: 'Runs 100% offline on this device',
      }
    })
  } catch {
    return []
  }
}

export async function syncLocalPrefsFromNative(): Promise<{ activeModelId: string; offlineMode: boolean }> {
  try {
    const p = await LocalModelsBridge.getPrefs()
    if (p.activeModelId) localStorage.setItem(ACTIVE_MODEL_KEY, p.activeModelId)
    if (p.offlineMode) localStorage.setItem(OFFLINE_MODE_KEY, '1')
    return p
  } catch {
    return {
      activeModelId: localStorage.getItem(ACTIVE_MODEL_KEY) || '',
      offlineMode: localStorage.getItem(OFFLINE_MODE_KEY) === '1',
    }
  }
}

export async function pickActiveLocalModel(): Promise<void> {
  try {
    const prefs = await syncLocalPrefsFromNative()
    const list = await LocalModelsBridge.listDownloaded()
    const files = (list.files || []).filter((f) => f.filename.toLowerCase().endsWith('.task'))
    if (!files.length) return
    const active = LOCAL_MODEL_REGISTRY.find((m) => m.id === prefs.activeModelId)
    const chosenFile = (active && files.find((f) => f.filename === active.filename)?.filename) || files[0].filename
    const spec = LOCAL_MODEL_REGISTRY.find((m) => m.filename === chosenFile)
    if (spec && !prefs.activeModelId) {
      localStorage.setItem(ACTIVE_MODEL_KEY, spec.id)
      await LocalModelsBridge.setPrefs({ activeModelId: spec.id }).catch(() => {})
    }
    // The model is not loaded here: it takes hundreds of MB, so it loads with the first offline message instead.
  } catch {}
}

/** An idle model leaves the phone's memory: after 3 minutes, or 30 seconds once the app is in the background. */
let modelBusy = 0
let modelUsed = 0
let modelTimer: ReturnType<typeof setTimeout> | undefined
function freeModelLater() {
  clearTimeout(modelTimer)
  if (!modelUsed || modelBusy) return
  const wait = document.hidden ? 30_000 : 180_000
  modelTimer = setTimeout(() => { modelUsed = 0; LocalModelsBridge.unloadModel().catch(() => {}) }, Math.max(0, modelUsed + wait - Date.now()))
}
export function localModelUsed() { modelUsed = Date.now(); freeModelLater() }
if (typeof document !== 'undefined') document.addEventListener('visibilitychange', freeModelLater)

export async function runLocalOfflineInference(...a: Parameters<typeof runLocal>): Promise<{ text: string; model: string }> {
  modelBusy++
  clearTimeout(modelTimer)
  try { return await runLocal(...a) } finally { modelBusy--; localModelUsed() }
}

async function runLocal(
  text: string,
  history: { type: string; text: string }[],
  systemPrompt: string,
  preferredModelId?: string,
): Promise<{ text: string; model: string }> {
  await syncLocalPrefsFromNative()
  const active = preferredModelId
    ? LOCAL_MODEL_REGISTRY.find((m) => m.id === preferredModelId || m.filename === preferredModelId) || getActiveLocalModelSpec()
    : getActiveLocalModelSpec()
  const list = await LocalModelsBridge.listDownloaded()
  const files = (list.files || []).filter((f) => f.filename.toLowerCase().endsWith('.task'))
  const chosenFile = (active && files.find((f) => f.filename === active.filename)?.filename) || files[0]?.filename
  if (!chosenFile) {
    throw new Error('No runnable offline model installed. Open Settings → Local AI and download a model.')
  }
  const spec = LOCAL_MODEL_REGISTRY.find((m) => m.filename === chosenFile)
  try {
    await LocalModelsBridge.loadModel({ filename: chosenFile, maxTokens: Math.min(512, spec?.recommendedContext || 512) })
  } catch (err) {
    if (isNativeRuntimeMissingError(err)) {
      throw new Error('Please install the latest FULATO.apk (v1.2.14) once to activate the native on-device AI engine. Your downloaded models will stay saved.')
    }
    throw err
  }

  // Format prompt according to model architecture (Gemma turn tags vs Qwen ChatML)
  const cleanHist = history.slice(-4).filter((m) => m.text && !m.text.startsWith('Error:'))
  let fullPrompt = ''
  if (spec?.promptFormat === 'gemma') {
    const firstPrefix = systemPrompt ? `${systemPrompt}\n\n` : ''
    const turns = cleanHist.map((m, idx) => {
      const role = m.type === 'user' ? 'user' : 'model'
      const body = idx === 0 && role === 'user' ? `${firstPrefix}${m.text}` : m.text
      return `<start_of_turn>${role}\n${body}<end_of_turn>`
    })
    const userBody = cleanHist.length === 0 ? `${firstPrefix}${text}` : text
    fullPrompt = `${turns.length ? turns.join('\n') + '\n' : ''}<start_of_turn>user\n${userBody}<end_of_turn>\n<start_of_turn>model\n`
  } else {
    const turns = cleanHist
      .map((m) => `<|im_start|>${m.type === 'user' ? 'user' : 'assistant'}\n${m.text}<|im_end|>`)
      .join('\n')
    fullPrompt = `<|im_start|>system\n${systemPrompt}<|im_end|>\n${turns ? turns + '\n' : ''}<|im_start|>user\n${text}<|im_end|>\n<|im_start|>assistant\n`
  }
  const res = await LocalModelsBridge.generate({ prompt: fullPrompt })
  const clean = (res.text || '')
    .replace(/(?:<\|im_end\|>|<\|endoftext\|>|<end_of_turn>)[\s\S]*$/, '')
    .trim()
  return { text: clean || '(empty offline reply)', model: `local:${spec?.name || chosenFile}` }
}

export type StorageBreakdown = {
  modelBytes: number
  tempBytes: number
  runtimeOverheadBytes: number
  safetyReserveBytes: number
  totalRequiredBytes: number
}

export function calculateStorageBreakdown(model: LocalModelSpec): StorageBreakdown {
  const modelBytes = model.downloadSizeMb * 1024 * 1024
  const tempBytes = Math.round(modelBytes * 0.25)
  const runtimeOverheadBytes = 256 * 1024 * 1024
  const safetyReserveBytes = 2 * 1024 * 1024 * 1024
  return {
    modelBytes,
    tempBytes,
    runtimeOverheadBytes,
    safetyReserveBytes,
    totalRequiredBytes: modelBytes + tempBytes + runtimeOverheadBytes + safetyReserveBytes,
  }
}

export function evaluateDeviceEligibility(info: LocalDeviceInfo): { eligible: boolean; reasons: string[] } {
  const reasons: string[] = []
  const ramGb = info.totalRamBytes / (1024 ** 3)
  if (!info.meetsMinRam && ramGb < 3.4) {
    reasons.push("At least 4 GB of physical RAM is required for on-device AI.")
  }
  if (!info.meetsMinStorage && info.availStorageBytes < 4 * 1024 ** 3) {
    reasons.push('At least 4 GB of free internal storage is required for on-device AI.')
  }
  if (!info.isArm64) {
    reasons.push(`Unsupported CPU architecture (${info.primaryAbi}). ARM64 (arm64-v8a) is required for on-device inference.`)
  }
  return { eligible: reasons.length === 0, reasons }
}

export function evaluateModelCompatibility(info: LocalDeviceInfo, model: LocalModelSpec): {
  status: CompatibilityState
  reason: string
  storage: StorageBreakdown
} {
  const storage = calculateStorageBreakdown(model)
  const totalRamGb = info.totalRamBytes / (1024 ** 3)
  const minStorageBytes = Math.max(storage.totalRequiredBytes, model.minStorageGb * 1024 ** 3)

  if (!info.isArm64) {
    return { status: 'Unsupported', reason: 'Requires an ARM64 (arm64-v8a) Android device.', storage }
  }
  if (info.availStorageBytes < minStorageBytes) {
    return { status: 'Requires More Storage', reason: `Needs ~${formatBytes(minStorageBytes)} free storage (${model.minStorageGb} GB target) for ${model.name}.`, storage }
  }
  if (totalRamGb + 1.0 < model.minRamGb) {
    return { status: 'Requires More RAM', reason: `Requires at least ${model.minRamGb} GB physical RAM (this device reports ${totalRamGb.toFixed(1)} GB).`, storage }
  }
  if (model.id === 'gemma-3n-e2b-it-litert') {
    if (totalRamGb >= 7.5) {
      return { status: 'Recommended', reason: 'Best fit for 8 GB+ RAM phones.', storage }
    }
    return { status: 'Limited Performance', reason: 'Compatible on 6 GB RAM with reduced context (8 GB+ RAM recommended for smoother responses).', storage }
  }
  if (model.id === 'qwen2.5-1.5b-litert' && totalRamGb >= 5.5 && totalRamGb < 7.5) {
    return { status: 'Recommended', reason: 'Best balanced model for 6 GB RAM phones.', storage }
  }
  if (model.tier === 'lightweight') {
    return { status: 'Recommended', reason: 'Fits comfortably on 4 GB+ RAM phones with safe OS headroom.', storage }
  }
  if (model.tier === 'standard' && totalRamGb >= 7.5) {
    return { status: 'Compatible', reason: 'Compatible on CPU inference with balanced memory headroom.', storage }
  }
  if (model.tier === 'standard') {
    return { status: 'Limited Performance', reason: 'May run slower on 6 GB RAM devices; smaller context window recommended.', storage }
  }
  if (totalRamGb >= 11) {
    return { status: 'Compatible', reason: 'Compatible for high-memory devices.', storage }
  }
  return { status: 'Not Recommended', reason: 'Best suited for 12 GB+ RAM devices to avoid Android low-memory eviction.', storage }
}

export function formatBytes(n: number): string {
  if (!n || n <= 0) return '0 B'
  const gb = 1024 ** 3
  const mb = 1024 ** 2
  if (n >= gb) return `${(n / gb).toFixed(1)} GB`
  if (n >= mb) return `${Math.round(n / mb)} MB`
  return `${Math.round(n / 1024)} KB`
}

/** Unified FULATO Local Model Runtime Adapter interface (LiteRT-LM / llama.cpp JNI). */
export interface LocalRuntimeAdapter {
  initializeModel(model: LocalModelSpec): Promise<{ ok: boolean; error?: string }>
  loadModel(modelId: string): Promise<{ ok: boolean; error?: string }>
  unloadModel(): Promise<void>
  sendMessage(prompt: string): Promise<string>
  streamResponse(prompt: string, onToken: (tok: string) => void): Promise<void>
  stopGeneration(): void
  getModelInfo(): LocalModelSpec | null
  getMemoryUsage(): Promise<{ usedBytes: number; limitBytes: number }>
  getRuntimeStatus(): 'unloaded' | 'loading' | 'ready' | 'generating' | 'runtime_pending' | 'error'
  dispose(): Promise<void>
}
