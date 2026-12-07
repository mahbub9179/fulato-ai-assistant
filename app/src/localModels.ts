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
  downloadModel(o: { id: string; url: string; filename: string; sha256?: string }): Promise<{ started: boolean }>
  pauseDownload(o: { id: string }): Promise<void>
  cancelDownload(o: { id: string; filename: string }): Promise<void>
  deleteModel(o: { filename: string }): Promise<{ deleted: boolean }>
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
  name: string
  family: string
  developer: string
  version: string
  tier: ModelTier
  parameters: string
  quantization: string
  format: 'GGUF' | 'LiteRT-LM'
  runtime: 'llama.cpp (Android ARM64)' | 'Google LiteRT-LM'
  downloadSizeMb: number
  estimatedRamGb: number
  minRamGb: number
  recommendedContext: number
  license: string
  capabilities: string[]
  filename: string
  repoUrl: string
  downloadUrl: string
  notes: string
}

export const REGISTRY_VERSION = '2026.12.1'

/** Verified open-weight model catalog from official repositories (never bundled in APK). */
export const LOCAL_MODEL_REGISTRY: LocalModelSpec[] = [
  {
    id: 'qwen2.5-0.5b-instruct-q4',
    name: 'Qwen 2.5 0.5B Instruct',
    family: 'Qwen 2.5',
    developer: 'Alibaba Qwen Team',
    version: '2.5',
    tier: 'lightweight',
    parameters: '0.5B',
    quantization: 'Q4_K_M',
    format: 'GGUF',
    runtime: 'llama.cpp (Android ARM64)',
    downloadSizeMb: 469,
    estimatedRamGb: 1.2,
    minRamGb: 6,
    recommendedContext: 2048,
    license: 'Apache-2.0',
    capabilities: ['General Chat', 'Multilingual', 'Summarization', 'Lightweight'],
    filename: 'qwen2.5-0.5b-instruct-q4_k_m.gguf',
    repoUrl: 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF',
    downloadUrl: 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf',
    notes: 'Fastest entry-level multilingual model for minimum 6 GB RAM phones.',
  },
  {
    id: 'qwen2.5-1.5b-instruct-q4',
    name: 'Qwen 2.5 1.5B Instruct',
    family: 'Qwen 2.5',
    developer: 'Alibaba Qwen Team',
    version: '2.5',
    tier: 'lightweight',
    parameters: '1.5B',
    quantization: 'Q4_K_M',
    format: 'GGUF',
    runtime: 'llama.cpp (Android ARM64)',
    downloadSizeMb: 1117,
    estimatedRamGb: 2.3,
    minRamGb: 6,
    recommendedContext: 2048,
    license: 'Apache-2.0',
    capabilities: ['General Chat', 'Multilingual', 'Writing', 'Coding', 'Summarization'],
    filename: 'qwen2.5-1.5b-instruct-q4_k_m.gguf',
    repoUrl: 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF',
    downloadUrl: 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf',
    notes: 'Balanced quality and speed for 6 GB+ RAM devices across multiple languages.',
  },
  {
    id: 'gemma-2-2b-it-q4',
    name: 'Gemma 2 2B Instruct',
    family: 'Google Gemma',
    developer: 'Google DeepMind',
    version: '2.0',
    tier: 'standard',
    parameters: '2.6B',
    quantization: 'Q4_K_M',
    format: 'GGUF',
    runtime: 'llama.cpp (Android ARM64)',
    downloadSizeMb: 1710,
    estimatedRamGb: 3.4,
    minRamGb: 6,
    recommendedContext: 2048,
    license: 'Gemma Terms of Use',
    capabilities: ['General Chat', 'Writing', 'Question Answering', 'Translation'],
    filename: 'gemma-2-2b-it-Q4_K_M.gguf',
    repoUrl: 'https://huggingface.co/bartowski/gemma-2-2b-it-GGUF',
    downloadUrl: 'https://huggingface.co/bartowski/gemma-2-2b-it-GGUF/resolve/main/gemma-2-2b-it-Q4_K_M.gguf',
    notes: 'Strong writing & reasoning quality; best on 8 GB+ RAM devices.',
  },
  {
    id: 'qwen2.5-3b-instruct-q4',
    name: 'Qwen 2.5 3B Instruct',
    family: 'Qwen 2.5',
    developer: 'Alibaba Qwen Team',
    version: '2.5',
    tier: 'standard',
    parameters: '3.1B',
    quantization: 'Q4_K_M',
    format: 'GGUF',
    runtime: 'llama.cpp (Android ARM64)',
    downloadSizeMb: 1930,
    estimatedRamGb: 4.0,
    minRamGb: 8,
    recommendedContext: 4096,
    license: 'Apache-2.0',
    capabilities: ['General Chat', 'Multilingual', 'Coding', 'Writing', 'Document Analysis'],
    filename: 'qwen2.5-3b-instruct-q4_k_m.gguf',
    repoUrl: 'https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF',
    downloadUrl: 'https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf',
    notes: 'High-quality multilingual assistant & coding helper; requires 8 GB+ RAM.',
  },
  {
    id: 'phi-3.5-mini-instruct-q4',
    name: 'Phi-3.5 Mini Instruct',
    family: 'Microsoft Phi',
    developer: 'Microsoft',
    version: '3.5',
    tier: 'advanced',
    parameters: '3.8B',
    quantization: 'Q4_K_M',
    format: 'GGUF',
    runtime: 'llama.cpp (Android ARM64)',
    downloadSizeMb: 2390,
    estimatedRamGb: 4.8,
    minRamGb: 8,
    recommendedContext: 4096,
    license: 'MIT',
    capabilities: ['Reasoning', 'Coding', 'General Chat', 'Summarization'],
    filename: 'Phi-3.5-mini-instruct-Q4_K_M.gguf',
    repoUrl: 'https://huggingface.co/bartowski/Phi-3.5-mini-instruct-GGUF',
    downloadUrl: 'https://huggingface.co/bartowski/Phi-3.5-mini-instruct-GGUF/resolve/main/Phi-3.5-mini-instruct-Q4_K_M.gguf',
    notes: 'Advanced reasoning & code model; recommended for 12 GB+ RAM flagship phones.',
  },
]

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
  if (!info.meetsMinRam) {
    reasons.push("Your device does not meet FULATO's minimum local AI requirements.")
  }
  if (!info.meetsMinStorage) {
    reasons.push('At least 32 GB of free storage is required before installing Local AI Models.')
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

  if (!info.isArm64) {
    return { status: 'Unsupported', reason: 'Requires an ARM64 (arm64-v8a) Android device.', storage }
  }
  if (!info.meetsMinStorage || info.availStorageBytes < storage.totalRequiredBytes) {
    return { status: 'Requires More Storage', reason: 'At least 32 GB of free storage is required before installing Local AI Models.', storage }
  }
  if (!info.meetsMinRam || totalRamGb + 0.5 < model.minRamGb) {
    return { status: 'Requires More RAM', reason: `Requires at least ${model.minRamGb} GB physical RAM (this device reports ${totalRamGb.toFixed(1)} GB).`, storage }
  }
  if (model.tier === 'lightweight') {
    return { status: 'Recommended', reason: 'Fits comfortably within device RAM with safe OS headroom.', storage }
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
