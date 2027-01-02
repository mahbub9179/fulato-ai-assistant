/** Standalone API-key mode (for Android phones or browsers without a PC localhost).
 *  Connects directly over HTTPS to Free or Paid AI providers (NVIDIA NIM, Gemini, Groq,
 *  OpenRouter, GitHub Models, SambaNova, Cerebras, Mistral, Hugging Face, Anthropic Claude,
 *  OpenAI, DeepSeek, xAI Grok, Perplexity, Together, Fireworks).
 */
import { backgroundAsk, backgroundDone } from './pictureAsk'
import { registerPlugin } from '@capacitor/core'
import { addPartial, DEFAULT_SITE, dropPartial, isNative, Msg, useStore } from './api'
import { geminiThinking, isReasoningOnly, orderForChat, orderForSpeed, speedFields, takesTemperature } from './models'
import { playReceiveSound } from './sounds'

interface SecureVaultBridge {
  encrypt(opts: { plaintext: string }): Promise<{ iv: string; ct: string }>
  decrypt(opts: { iv: string; ct: string }): Promise<{ plaintext: string }>
}
const SecureVault = registerPlugin<SecureVaultBridge>('SecureVault')
import { cloudRefresh, cloudResetPassword, CloudSession, cloudSignIn, cloudSignOut, cloudSignUp, cloudUpdateProfile } from './cloudAuth'
import { adminStatus } from './onlineApi'
import { isOfflineLocalMode, listDownloadedLocalModelOptions, runLocalOfflineInference } from './localModels'

export const STANDALONE_BASE = 'standalone://api'

export type PresetInfo = {
  name: string
  base_url: string
  key_url: string
  tier: 'free' | 'paid'
  note: string
}

export type StandaloneProvider = {
  id: string
  kind: string
  name: string
  base_url: string
  api_key: string
  models: string[]
  enabled: boolean
  tested?: number
}

export const STANDALONE_PRESETS: Record<string, PresetInfo> = {
  gemini: {
    name: 'Google Gemini (AI Studio)',
    base_url: 'https://generativelanguage.googleapis.com/v1beta/openai',
    key_url: 'https://aistudio.google.com/apikey',
    tier: 'free',
    note: 'Free tier: Gemini Flash, Flash-Lite & Gemma (no card)',
  },
  groq: {
    name: 'Groq',
    base_url: 'https://api.groq.com/openai/v1',
    key_url: 'https://console.groq.com/keys',
    tier: 'free',
    note: 'Free tier: fast Llama, Qwen & Gemma (no card)',
  },
  openrouter: {
    name: 'OpenRouter',
    base_url: 'https://openrouter.ai/api/v1',
    key_url: 'https://openrouter.ai/keys',
    tier: 'free',
    note: 'Free tier: :free models only (paid models hidden)',
  },
  github: {
    name: 'GitHub Models',
    base_url: 'https://models.inference.ai.azure.com',
    key_url: 'https://github.com/settings/tokens',
    tier: 'free',
    note: 'Free with GitHub account: GPT-4o, Llama, DeepSeek & Phi',
  },
  cerebras: {
    name: 'Cerebras',
    base_url: 'https://api.cerebras.ai/v1',
    key_url: 'https://cloud.cerebras.ai/platform',
    tier: 'free',
    note: 'Free tier: ultra-fast Llama & Qwen (no card)',
  },
  nvidia: {
    name: 'NVIDIA NIM',
    base_url: 'https://integrate.api.nvidia.com/v1',
    key_url: 'https://build.nvidia.com/settings/api-keys',
    tier: 'paid',
    note: 'Limited free trial credits; phone/card may be required',
  },
  sambanova: {
    name: 'SambaNova Cloud',
    base_url: 'https://api.sambanova.ai/v1',
    key_url: 'https://cloud.sambanova.ai/apis',
    tier: 'paid',
    note: 'Limited free trial credits; pay as you go',
  },
  mistral: {
    name: 'Mistral',
    base_url: 'https://api.mistral.ai/v1',
    key_url: 'https://console.mistral.ai/api-keys',
    tier: 'paid',
    note: 'Phone verification for Experiment plan; pay as you go',
  },
  huggingface: {
    name: 'Hugging Face',
    base_url: 'https://router.huggingface.co/v1',
    key_url: 'https://huggingface.co/settings/tokens',
    tier: 'paid',
    note: 'Small monthly credit ($0.10/mo); mostly pay as you go',
  },
  anthropic: {
    name: 'Anthropic Claude',
    base_url: 'https://api.anthropic.com/v1',
    key_url: 'https://console.anthropic.com/settings/keys',
    tier: 'paid',
    note: 'Claude Sonnet, Opus & Haiku (native Messages API)',
  },
  openai: {
    name: 'OpenAI',
    base_url: 'https://api.openai.com/v1',
    key_url: 'https://platform.openai.com/api-keys',
    tier: 'paid',
    note: 'GPT-4o, GPT-4.1 & o-series reasoning models',
  },
  deepseek: {
    name: 'DeepSeek',
    base_url: 'https://api.deepseek.com/v1',
    key_url: 'https://platform.deepseek.com/api_keys',
    tier: 'paid',
    note: 'Low-cost DeepSeek Chat & Reasoner (R1) models',
  },
  xai: {
    name: 'xAI Grok',
    base_url: 'https://api.x.ai/v1',
    key_url: 'https://console.x.ai',
    tier: 'paid',
    note: 'Grok reasoning & vision models',
  },
  perplexity: {
    name: 'Perplexity',
    base_url: 'https://api.perplexity.ai',
    key_url: 'https://www.perplexity.ai/settings/api',
    tier: 'paid',
    note: 'Sonar models with live web search built in',
  },
  together: {
    name: 'Together AI',
    base_url: 'https://api.together.xyz/v1',
    key_url: 'https://api.together.ai/settings/api-keys',
    tier: 'paid',
    note: 'Open-source models, pay as you go',
  },
  fireworks: {
    name: 'Fireworks AI',
    base_url: 'https://api.fireworks.ai/inference/v1',
    key_url: 'https://fireworks.ai/account/api-keys',
    tier: 'paid',
    note: 'Fast serverless Llama, Qwen & DeepSeek',
  },
}

const FALLBACK_MODELS: Record<string, string[]> = {
  perplexity: ['sonar', 'sonar-pro', 'sonar-reasoning-pro', 'sonar-deep-research'],
  anthropic: ['claude-sonnet-5-6', 'claude-haiku-5-5', 'claude-opus-5-6'],
}

const VISION_HINTS = [
  'claude-', 'gpt-4o', 'gpt-4.1', 'gpt-5', 'gpt-6', 'gpt-7', 'gemini-', 'gemma-3', 'gemma-4', 'llama-4', 'qwen2.5-vl', 'qwen3-vl', 'qwen3.8',
  'grok-2-vision', 'grok-4', 'grok-5', 'pixtral', 'mistral-small', 'mistral-large-4', 'ministral', 'deepseek-flash', 'deepseek-v4.1', '-vl', '-omni',
]

const PROVS_VAULT_KEY = 'fulato.standalone.vault'
const IDB_NAME = 'fulato-vault'
const IDB_STORE = 'keys'
const IDB_KEY_ID = 'master'

type StandaloneAccount = {
  id: string
  first: string
  last: string
  email: string
  salt: string
  hash: string
}

type VaultData = {
  providers: StandaloneProvider[]
  history: Msg[]
  defaultModel: string
  replyLanguage?: string
  memories?: string[]
  memoryPaused?: boolean
  accounts: StandaloneAccount[]
  activeSession: string
  activeUserId: string
  cloudSession: CloudSession | null
  pcKnown?: Record<string, number>  // chat id -> its time when phone and PC were last the same
  pcMemory?: string[]  // the memory both had then
  owner?: string  // whose chats and memory these are
  others?: Record<string, Personal>  // of the other accounts that were signed in on this phone
}
type Personal = Pick<VaultData, 'history' | 'memories' | 'memoryPaused' | 'pcKnown' | 'pcMemory'>

let _vault: VaultData | null = null
let _vaultReady: Promise<void> | null = null

async function hashPassword(password: string, saltB64: string): Promise<string> {
  const keyMat = await crypto.subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveBits'])
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', salt: fromB64(saltB64) as BufferSource, iterations: 120000, hash: 'SHA-256' },
    keyMat,
    256,
  )
  return toB64(new Uint8Array(bits))
}

function emptyVault(): VaultData {
  return { providers: [], history: [], defaultModel: '', replyLanguage: 'auto', memories: [], memoryPaused: false, accounts: [], activeSession: '', activeUserId: '', cloudSession: null }
}

function secureId(): string {
  const bytes = new Uint8Array(6)
  crypto.getRandomValues(bytes)
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

function toB64(bytes: Uint8Array): string {
  let s = ''
  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i])
  return btoa(s)
}

function fromB64(b64: string): Uint8Array {
  const s = atob(b64)
  const out = new Uint8Array(s.length)
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i)
  return out
}

function openKeyDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(IDB_NAME, 1)
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(IDB_STORE)) {
        req.result.createObjectStore(IDB_STORE)
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function getVaultKey(): Promise<CryptoKey> {
  const db = await openKeyDb()
  const existing = await new Promise<CryptoKey | undefined>((resolve, reject) => {
    const tx = db.transaction(IDB_STORE, 'readonly')
    const req = tx.objectStore(IDB_STORE).get(IDB_KEY_ID)
    req.onsuccess = () => resolve(req.result as CryptoKey | undefined)
    req.onerror = () => reject(req.error)
  })
  if (existing) return existing
  const fresh = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(IDB_STORE, 'readwrite')
    tx.objectStore(IDB_STORE).put(fresh, IDB_KEY_ID)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
  return fresh
}

export async function initStandaloneVault(): Promise<void> {
  if (_vault !== null) return
  _vaultReady ??= (async () => {
    try {
      const raw = localStorage.getItem(PROVS_VAULT_KEY)
      if (!raw) { _vault = emptyVault(); return }
      const box = JSON.parse(raw) as { iv: string; ct: string; ks?: boolean }
      let jsonStr = ''
      let needsKeystoreMigration = false
      if (isNative && box.ks) {
        const dec = await SecureVault.decrypt({ iv: box.iv, ct: box.ct })
        jsonStr = dec.plaintext
      } else {
        const key = await getVaultKey()
        const plainBuf = await crypto.subtle.decrypt(
          { name: 'AES-GCM', iv: fromB64(box.iv) as BufferSource },
          key,
          fromB64(box.ct) as BufferSource,
        )
        jsonStr = new TextDecoder().decode(plainBuf)
        if (isNative) needsKeystoreMigration = true
      }
      const parsed = JSON.parse(jsonStr)
      if (Array.isArray(parsed)) {
        _vault = { ...emptyVault(), providers: parsed }
      } else {
        _vault = {
          providers: Array.isArray(parsed?.providers) ? parsed.providers : [],
          history: Array.isArray(parsed?.history) ? parsed.history : [],
          defaultModel: typeof parsed?.defaultModel === 'string' ? parsed.defaultModel : '',
          accounts: Array.isArray(parsed?.accounts) ? parsed.accounts : [],
          activeSession: typeof parsed?.activeSession === 'string' ? parsed.activeSession : '',
          activeUserId: typeof parsed?.activeUserId === 'string' ? parsed.activeUserId : '',
          cloudSession: parsed?.cloudSession && parsed.cloudSession.access_token ? parsed.cloudSession : null,
          replyLanguage: typeof parsed?.replyLanguage === 'string' ? parsed.replyLanguage : 'auto',
          memories: Array.isArray(parsed?.memories) ? parsed.memories : [],
          memoryPaused: parsed?.memoryPaused === true,
          pcKnown: parsed?.pcKnown && typeof parsed.pcKnown === 'object' ? parsed.pcKnown : {},
          pcMemory: Array.isArray(parsed?.pcMemory) ? parsed.pcMemory : [],
          owner: typeof parsed?.owner === 'string' ? parsed.owner : '',
          others: parsed?.others && typeof parsed.others === 'object' ? parsed.others : {},
        }
      }
      if (needsKeystoreMigration || (_vault.cloudSession?.user.id || _vault.activeUserId || _vault.owner) !== _vault.owner) {
        await persistVault()
      }
    } catch {
      _vault = emptyVault()
    }
  })()
  await _vaultReady
}

let _refreshing: Promise<CloudSession | null> | null = null

/** A valid token for the signed-in online account. A refresh token works once, so only one refresh runs at a time. */
export async function cloudToken(): Promise<string> {
  await initStandaloneVault()
  const cs = _vault?.cloudSession
  if (!cs) throw new Error('Sign in again.')
  if (!cs.expires_at || Date.now() / 1000 < cs.expires_at || !cs.refresh_token) return cs.access_token
  _refreshing ??= cloudRefresh(cs.refresh_token).finally(() => { _refreshing = null })
  const fresh = await _refreshing
  if (!fresh) throw new Error('Your sign-in has ended. Sign out and sign in again.')
  if (_vault?.cloudSession === cs) await keepCloudSession(fresh)  // not if they signed out meanwhile
  return fresh.access_token
}

export async function keepCloudSession(s: CloudSession): Promise<void> {
  if (!_vault) return
  _vault.cloudSession = s
  await persistVault()
}

/** Shows the Online admin page to an online admin. It arrives after sign-in and never holds it up. */
async function markOnlineAdmin(): Promise<void> {
  try {
    const { admin } = await adminStatus(await cloudToken())
    const u = useStore.getState().user
    if (u && u.id === _vault?.cloudSession?.user.id && !!u.online_admin !== admin) useStore.getState().set({ user: { ...u, online_admin: admin } })
  } catch {}
}

function maskKey(k: string): string {
  return k && k.length > 10 ? `${k.slice(0, 4)}…${k.slice(-4)}` : k ? 'set' : ''
}

export function loadStandaloneProviders(): StandaloneProvider[] {
  return _vault ? [..._vault.providers] : []
}

let _saving: Promise<void> = Promise.resolve()
/** One save at a time and in order, so a slow older one never lands on top of a newer one. */
function persistVault(): Promise<void> {
  _saving = _saving.then(writeVault, writeVault)
  return _saving
}
const accountId = () => _vault?.owner || _vault?.activeUserId || 'default'

/** Chats and memory belong to the account that is signed in. When another one signs in on the same phone, those of the first
 *  are put aside and come back with it. */
function settleOwner(): void {
  const now = _vault?.cloudSession?.user.id || _vault?.activeUserId
  if (!_vault || !now || _vault.owner === now) return
  const others = { ..._vault.others }
  if (_vault.owner) {
    others[_vault.owner] = { history: _vault.history, memories: _vault.memories, memoryPaused: _vault.memoryPaused, pcKnown: _vault.pcKnown, pcMemory: _vault.pcMemory }
    Object.assign(_vault, { history: [], memories: [], memoryPaused: false, pcKnown: {}, pcMemory: [] }, others[now])
    delete others[now]
  } else {  // kept until now without a name: they are of whoever is signed in
    for (const k of ['standalone.chats', 'custom_instructions', 'saved_prompts', 'translate.prefs']) {
      const old = `fulato.${k}.v1.default`, mine = `fulato.${k}.v1.${now}`, v = localStorage.getItem(old)
      if (v === null) continue
      try { if (localStorage.getItem(mine) === null) localStorage.setItem(mine, v); localStorage.removeItem(old) } catch {}
    }
  }
  _vault.owner = now
  _vault.others = others
}

async function writeVault(): Promise<void> {
  if (!_vault) return
  settleOwner()
  const payload = JSON.stringify(_vault)
  if (isNative) {
    try {
      const enc = await SecureVault.encrypt({ plaintext: payload })
      localStorage.setItem(PROVS_VAULT_KEY, JSON.stringify({ ks: true, iv: enc.iv, ct: enc.ct }))
      return
    } catch {
      // Fallback to Web Crypto if running on an older native APK before SecureVaultPlugin
    }
  }
  try {
    const key = await getVaultKey()
    const iv = crypto.getRandomValues(new Uint8Array(12))
    const encoded = new TextEncoder().encode(payload)
    const ctBuf = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, encoded)
    localStorage.setItem(PROVS_VAULT_KEY, JSON.stringify({ iv: toB64(iv), ct: toB64(new Uint8Array(ctBuf)) }))
  } catch {
    // Keep in memory for this session if Web Crypto / IndexedDB is unavailable
  }
}

async function saveStandaloneProviders(list: StandaloneProvider[]): Promise<void> {
  _vault ??= emptyVault()
  _vault.providers = [...list]
  await persistVault()
}

type StandaloneThread = {
  id: string
  title: string
  pinned: boolean
  created_at: number
  updated_at: number
  messages: Msg[]
}
type StandaloneChatStore = { active_id: string; threads: StandaloneThread[]; deleted?: Record<string, number> }

function standaloneChatKey(): string {
  const uid = accountId()
  return `fulato.standalone.chats.v1.${uid}`
}

function loadStandaloneChatStore(): StandaloneChatStore {
  try {
    const raw = JSON.parse(localStorage.getItem(standaloneChatKey()) || '{}')
    const threads: StandaloneThread[] = Array.isArray(raw?.threads) ? raw.threads.filter((t: any) => t && t.id) : []
    return { active_id: String(raw?.active_id || ''), threads, deleted: raw?.deleted && typeof raw.deleted === 'object' ? raw.deleted : {} }
  } catch {
    return { active_id: '', threads: [] }
  }
}

function saveStandaloneChatStore(store: StandaloneChatStore): void {
  try {
    let threads = store.threads
    if (threads.length > 80) {
      const pinned = threads.filter((t) => t.pinned)
      const unpinned = threads.filter((t) => !t.pinned).sort((a, b) => b.updated_at - a.updated_at)
      threads = [...pinned, ...unpinned.slice(0, Math.max(0, 80 - pinned.length))]
    }
    for (;;) {
      try {
        localStorage.setItem(standaloneChatKey(), JSON.stringify({ active_id: store.active_id, threads, deleted: store.deleted || {} }))
        return
      } catch (e) {  // the phone's storage is full: the oldest chat makes room, the newest is never lost
        const oldest = threads.filter((t) => t.id !== store.active_id).sort((a, b) => Number(a.pinned) - Number(b.pinned) || a.updated_at - b.updated_at)[0]
        if (!oldest) return
        threads = threads.filter((t) => t !== oldest)
      }
    }
  } catch {}
}

function autoThreadTitle(text: string): string {
  const clean = String(text || '').replace(/\s+/g, ' ').trim()
  if (!clean) return 'New chat'
  if (clean.length <= 48) return clean
  const cut = clean.slice(0, 48)
  const sp = cut.lastIndexOf(' ')
  return (sp >= 18 ? cut.slice(0, sp) : cut).replace(/[\s,.;:-]+$/, '') + '…'
}

function syncStandaloneThread(msgs: Msg[]): void {
  if (!msgs.length) return
  const store = loadStandaloneChatStore()
  const now = Date.now() / 1000
  const firstUser = msgs.find((m) => m.type === 'user')?.text || ''
  let found = store.threads.find((t) => t.id === store.active_id)
  if (!found) {
    found = {
      id: Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4),
      title: autoThreadTitle(firstUser),
      pinned: false,
      created_at: now,
      updated_at: now,
      messages: [],
    }
    store.threads.push(found)
    store.active_id = found.id
  } else if ((!found.messages.length || found.title === 'New chat') && firstUser) {
    found.title = autoThreadTitle(firstUser)
  }
  found.messages = msgs.slice(-80)
  found.updated_at = now
  saveStandaloneChatStore(store)
}

// ── kept the same as the PC (pcsync.ts carries it there and back) ──
export type PcParts = { threads: StandaloneThread[]; index: Record<string, number>; deleted: Record<string, number>; memory: string[]; memory_base: string[] }

export async function pcParts(): Promise<{ owner: string; parts: PcParts }> {
  await initStandaloneVault()
  const store = loadStandaloneChatStore(), known = _vault?.pcKnown || {}
  const full = store.threads.filter((t) => t.messages?.length)
  return {
    owner: accountId(),
    parts: {
      threads: full.filter((t) => known[t.id] !== t.updated_at).map((t) => ({ ...t, messages: t.messages.map((m) => ({ type: m.type, text: m.text, t: m.t, ...(m.model ? { model: m.model } : {}) })) as Msg[] })),
      index: Object.fromEntries(full.map((t) => [t.id, t.updated_at])),
      deleted: store.deleted || {},
      memory: getStandaloneMemories(),
      memory_base: _vault?.pcMemory || [],
    },
  }
}

/** What both have, once, in the order it was written. Something may have been said on the phone while the PC answered. */
function joinMessages(a: Msg[], b: Msg[]): Msg[] {
  const seen = new Set<string>()
  return [...a, ...b].sort((x, y) => x.t - y.t).filter((m) => { const k = `${m.type}|${m.t.toFixed(2)}|${m.text}`; return !seen.has(k) && !!seen.add(k) }).slice(-80)
}

export async function takeFromPc(sent: PcParts, got: { threads: StandaloneThread[]; deleted: Record<string, number>; memory: string[] }): Promise<void> {
  _vault ??= emptyVault()
  const store = loadStandaloneChatStore(), known: Record<string, number> = { ..._vault.pcKnown, ...sent.index }
  let open = false
  for (const t of got.threads || []) {
    const mine = store.threads.find((x) => x.id === t.id)
    known[t.id] = t.updated_at
    if (!mine) { if (!(t.id in (store.deleted || {}))) store.threads.push({ ...t, messages: t.messages.slice(-80) }); continue }
    const busy = mine.updated_at !== sent.index[t.id]  // changed here meanwhile: goes to the PC next time
    const messages = joinMessages(mine.messages, t.messages)
    if (t.id === store.active_id && messages.length !== mine.messages.length) open = true
    Object.assign(mine, { messages, title: busy ? mine.title : t.title, updated_at: Math.max(mine.updated_at, t.updated_at) })
  }
  for (const [id, at] of Object.entries(got.deleted || {})) {
    const mine = store.threads.find((t) => t.id === id)
    if (mine && mine.updated_at <= at) { store.threads = store.threads.filter((t) => t !== mine); if (store.active_id === id) { store.active_id = ''; open = true } }
  }
  const old = Date.now() / 1000 - 180 * 86400
  store.deleted = Object.fromEntries(Object.entries(store.deleted || {}).filter(([, at]) => at > old))
  saveStandaloneChatStore(store)
  _vault.pcKnown = Object.fromEntries(Object.entries(known).filter(([id]) => store.threads.some((t) => t.id === id)))
  if (Array.isArray(got.memory)) {
    const was = new Set(sent.memory.map((m) => m.toLowerCase()))
    const since = getStandaloneMemories().filter((m) => !was.has(m.toLowerCase()))  // remembered while the PC answered
    _vault.memories = [...new Set([...got.memory, ...since])].slice(-200)
    _vault.pcMemory = got.memory
  }
  if (open) {
    const now = store.threads.find((t) => t.id === store.active_id)?.messages || []
    _vault.history = [...now]
    if (isStandaloneOpen()) useStore.getState().set({ msgs: [...now] })
  }
  await persistVault()
}

const isStandaloneOpen = () => useStore.getState().conn?.base === STANDALONE_BASE && useStore.getState().state !== 'thinking'

export function loadStandaloneHistory(): Msg[] {
  return _vault ? [..._vault.history] : []
}

async function saveStandaloneHistory(msgs: Msg[]): Promise<void> {
  _vault ??= emptyVault()
  const clean = msgs.slice(-80).map((m) => ({
    type: (m.type === 'user' ? 'user' : 'reply') as 'user' | 'reply',
    text: String(m.text || ''),
    t: Number(m.t || 0),
    ...(m.model ? { model: String(m.model) } : {}),
  }))
  _vault.history = clean
  if (clean.length) syncStandaloneThread(clean)
  await persistVault()
}

function getDefaultModel(): string {
  return _vault?.defaultModel || ''
}

async function setDefaultModel(model: string): Promise<void> {
  _vault ??= emptyVault()
  _vault.defaultModel = model
  await persistVault()
}

const NON_CHAT_HINTS = [
  'antigravity', 'allam', 'orpheus', 'guard', 'shield', 'reward', 'embedding', 'embed-',
  'aqa', 'imagen', 'veo', 'tts', 'whisper', 'audio', 'realtime', 'transcribe', 'moderation',
  'rerank', 'lyria', 'bison', 'gecko', 'learnlm', 'robotics', 'computer-use', 'dall-e',
  'sora', 'playai', 'compound', 'live-', 'image-gen', 'image-preview', 'preview-tts',
  'native-audio', 'flux', 'stable-diffusion', 'sdxl', 'bge-', 'nomic-embed', 'voyage-',
  'text-moderation', 'nvclip', 'deplot', 'kosmos', 'paligemma', 'exp-0',
  '-image', 'flash-image', 'pro-image', 'nano-banana', 'deep-research', 'prompt-guard', 'image-generation',
]

const GEMINI_PAID_OR_RETIRED_HINTS = [
  'gemini-2.5-pro', 'gemini-2.0-pro', 'gemini-1.5-pro', 'gemini-1.0',
  'gemini-ultra', 'gemini-3-pro', 'gemini-3.1-pro', 'gemini-1.5-', 'gemini-2.0-', 'gemini-3.1-flash-lite-preview',
]
const GITHUB_PAID_HINTS = ['o1-pro', 'o3-pro', 'gpt-5-pro']

function isChatModel(modelId: string, kind = ''): boolean {
  const low = modelId.toLowerCase()
  if (NON_CHAT_HINTS.some((h) => low.includes(h))) return false
  if (kind === 'gemini' && !low.startsWith('gemini-') && !low.startsWith('gemma-')) return false
  return true
}

function isFreeModel(kind: string, modelId: string): boolean {
  const low = modelId.toLowerCase()
  if (!isChatModel(modelId, kind)) return false
  if (kind === 'openrouter') return low.includes(':free')
  if (kind === 'gemini') return low.startsWith('gemini-') && !GEMINI_PAID_OR_RETIRED_HINTS.some((h) => low.includes(h)) || low.startsWith('gemma-')
  if (kind === 'github') return !GITHUB_PAID_HINTS.some((h) => low.includes(h))
  return STANDALONE_PRESETS[kind]?.tier === 'free'
}

function filterModelsForKind(kind: string, models: string[]): string[] {
  const chat = models.filter((m) => isChatModel(m, kind))
  if (STANDALONE_PRESETS[kind]?.tier === 'free') {
    return chat.filter((m) => isFreeModel(kind, m))
  }
  return chat
}

function rankChatModels(models: string[], kind = ''): string[] {
  return orderForChat(kind, filterModelsForKind(kind, models))
}

function getReplyLanguage(): string {
  return (_vault?.replyLanguage || 'auto').trim() || 'auto'
}

async function setReplyLanguage(lang: string): Promise<void> {
  _vault ??= emptyVault()
  _vault.replyLanguage = (lang || 'auto').trim() || 'auto'
  await persistVault()
}

function languageInstruction(): string {
  const lang = getReplyLanguage()
  if (!lang || lang === 'auto') {
    return 'Always reply in the exact same language and script as the user message. Never switch to a different language unexpectedly.'
  }
  return `IMPORTANT: You MUST reply strictly in ${lang}, regardless of what language the user writes or speaks in.`
}

const SECRET_FACT_RE = /(?:BEGIN\s+[A-Z0-9 ]*PRIVATE\s+KEY)|(?:\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{16,})|(?:\bAIza[0-9A-Za-z_-]{25,})|(?:\bgsk_[A-Za-z0-9]{20,})|(?:\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,})|(?:\bxox[baprs]-[A-Za-z0-9-]{16,})|(?:\bAKIA[0-9A-Z]{16})|(?:\bhf_[A-Za-z0-9]{20,})|(?:\br8_[A-Za-z0-9]{20,})|(?:\bBearer\s+[A-Za-z0-9._-]{20,})|(?:\b(?:password|passwd|passcode|otp|cvv|pin)\s*(?:is|=|:)\s*\S{3,})|(?:\bmy\s+(?:password|passcode|pin|otp|cvv)\s+(?:is\s+)?\S{3,})|(?<!\d)(?:\d[ -]?){13,19}(?!\d)/i

function isSecretFact(text: string): boolean {
  return SECRET_FACT_RE.test(text || '')
}

function getStandaloneMemories(): string[] {
  const raw = _vault?.memories
  return Array.isArray(raw) ? raw.filter((x) => typeof x === 'string' && x.trim()) : []
}

function isStandaloneMemoryPaused(): boolean {
  return Boolean(_vault?.memoryPaused)
}

function cleanMemoryFact(raw: string): string {
  const clean = String(raw || '').replace(/\s+/g, ' ').trim().slice(0, 500)
  if (!clean) throw new Error('Please write something to remember.')
  if (isSecretFact(clean)) {
    throw new Error('For your safety, passwords, API keys, tokens, OTPs, and card numbers cannot be saved in memory.')
  }
  return clean
}

async function addStandaloneMemory(raw: string): Promise<string[]> {
  _vault ??= emptyVault()
  const clean = cleanMemoryFact(raw)
  const items = getStandaloneMemories()
  if (items.some((m) => m.trim().toLowerCase() === clean.toLowerCase())) return items
  _vault.memories = [...items, clean].slice(-200)
  await persistVault()
  return _vault.memories
}

async function editStandaloneMemory(index: number, oldText: string, newText: string): Promise<string[]> {
  _vault ??= emptyVault()
  const items = [...getStandaloneMemories()]
  if (index < 0 || index >= items.length || items[index] !== oldText) {
    throw new Error('That memory changed; reload and try again.')
  }
  const clean = cleanMemoryFact(newText)
  if (items.some((m, i) => i !== index && m.trim().toLowerCase() === clean.toLowerCase())) {
    items.splice(index, 1)
  } else {
    items[index] = clean
  }
  _vault.memories = items.slice(-200)
  await persistVault()
  return _vault.memories
}

async function forgetStandaloneMemory(index: number, text: string): Promise<string[]> {
  _vault ??= emptyVault()
  const items = [...getStandaloneMemories()]
  if (index < 0 || index >= items.length || items[index] !== text) {
    throw new Error('That memory changed; reload and try again.')
  }
  items.splice(index, 1)
  _vault.memories = items
  await persistVault()
  return _vault.memories
}

async function clearStandaloneMemories(): Promise<string[]> {
  _vault ??= emptyVault()
  _vault.memories = []
  await persistVault()
  return []
}

async function setStandaloneMemoryPaused(paused: boolean): Promise<boolean> {
  _vault ??= emptyVault()
  _vault.memoryPaused = Boolean(paused)
  await persistVault()
  return _vault.memoryPaused
}

function memoryInstruction(): string {
  if (isStandaloneMemoryPaused()) return ''
  const items = getStandaloneMemories().slice(-30)
  if (!items.length) return ''
  return `\nRemembered facts about this user (personal context only):\n${items.map((m) => `- ${m}`).join('\n')}`
}

async function tryStandaloneMemoryCommand(text: string): Promise<string | null> {
  const rem = text.match(/^(?:please\s+)?(?:remember(?:\s+that|\s*[:,-])|মনে\s+(?:রাখো|রেখো|রাখবে))\s+(.+)$/i)
  if (rem && rem[1]) {
    const fact = rem[1].trim()
    try {
      const before = getStandaloneMemories().length
      const after = await addStandaloneMemory(fact)
      return after.length > before
        ? 'Got it. I saved that to your personal memory.'
        : 'That is already saved in your memory.'
    } catch (e: any) {
      return String(e?.message || 'Could not save that to memory.')
    }
  }
  const fgt = text.match(/^(?:please\s+)?(?:forget(?:\s+that|\s*[:,-])?|ভুলে\s+(?:যাও|যেও))\s+(.+)$/i)
  if (fgt && fgt[1]) {
    const needle = fgt[1].trim().toLowerCase()
    const items = getStandaloneMemories()
    const idx = items.findIndex((m) => m.toLowerCase().includes(needle) || needle.includes(m.toLowerCase()))
    if (idx >= 0) {
      const removed = items[idx]
      await forgetStandaloneMemory(idx, removed)
      return `Forgotten: "${removed}"`
    }
    return 'I had nothing matching that saved in your memory.'
  }
  return null
}

const failedModels = new Set<string>()
function modelKey(pid: string, model: string): string { return `api:${pid}/${model}` }
function clearFailedModels(): void { failedModels.clear(); restingModels.clear() }
/** Over its limit or too busy a moment ago: asked last for a few minutes instead of making every message wait for it. */
const restingModels = new Map<string, number>()
const isResting = (key: string) => (restingModels.get(key) || 0) > Date.now()
function markModelFailed(pid: string, model: string): void { failedModels.add(modelKey(pid, model)) }

function headersFor(p: StandaloneProvider): Record<string, string> {
  const h: Record<string, string> = { 'Content-Type': 'application/json' }
  if (p.kind === 'anthropic') {
    h['x-api-key'] = p.api_key
    h['anthropic-version'] = '2023-06-01'
    h['anthropic-dangerous-direct-browser-access'] = 'true'
  } else if (p.api_key) {
    h['Authorization'] = `Bearer ${p.api_key}`
  }
  if (p.kind === 'openrouter') h['X-Title'] = 'FULATO'
  return h
}

export async function testStandaloneProvider(p: StandaloneProvider): Promise<{ ok: boolean; models: string[]; ms: number; error?: string }> {
  const t0 = performance.now()
  try {
    const r = await fetch(`${p.base_url}/models`, { headers: headersFor(p) })
    if (r.status === 401 || r.status === 403) {
      return { ok: false, models: [], ms: Math.round(performance.now() - t0), error: 'API key was rejected (401/403).' }
    }
    let models: string[] = []
    if (!r.ok) {
      if (FALLBACK_MODELS[p.kind] && (r.status === 404 || r.status === 405)) {
        models = [...FALLBACK_MODELS[p.kind]]
      } else {
        const txt = await r.text().catch(() => '')
        return { ok: false, models: [], ms: Math.round(performance.now() - t0), error: `HTTP ${r.status}: ${txt.slice(0, 160)}` }
      }
    } else {
      const data = await r.json()
      const items = Array.isArray(data) ? data : (data?.data || [])
      const set = new Set<string>()
      for (const it of items) {
        const id = String(it?.id || it?.name || '').replace(/^models\//, '').trim()
        if (id) set.add(id)
      }
      models = rankChatModels([...set], p.kind).slice(0, 400)
    }
    const list = loadStandaloneProviders()
    const idx = list.findIndex((x) => x.id === p.id)
    if (idx >= 0) {
      list[idx] = { ...list[idx], models, tested: Math.floor(Date.now() / 1000) }
      await saveStandaloneProviders(list)
    }
    return { ok: true, models, ms: Math.round(performance.now() - t0) }
  } catch (e: any) {
    return { ok: false, models: [], ms: Math.round(performance.now() - t0), error: String(e?.message || e) }
  }
}

export async function addStandaloneProvider(kind: string, apiKey: string): Promise<{ ok: boolean; id: string; models: string[]; error?: string }> {
  await initStandaloneVault()
  const preset = STANDALONE_PRESETS[kind]
  if (!preset) throw new Error('Unknown provider')
  const list = loadStandaloneProviders()
  const existing = list.find((x) => x.kind === kind)
  const p: StandaloneProvider = {
    id: existing?.id || secureId(),
    kind,
    name: preset.name,
    base_url: preset.base_url.replace(/\/+$/, ''),
    api_key: apiKey.trim(),
    models: existing?.models || [],
    enabled: true,
  }
  const next = [...list.filter((x) => x.id !== p.id), p]
  await saveStandaloneProviders(next)
  const test = await testStandaloneProvider(p)
  if (test.ok && test.models.length && !getDefaultModel()) {
    const ranked = rankChatModels(test.models, kind)
    const preferred = ranked.find((m) => isFreeModel(kind, m)) || ranked[0] || test.models[0]
    await setDefaultModel(`api:${p.id}/${preferred}`)
  }
  return { ok: test.ok, id: p.id, models: test.models, error: test.error }
}

function isVisionModel(modelId: string): boolean {
  const low = modelId.toLowerCase()
  return VISION_HINTS.some((h) => low.includes(h))
}

function allStandaloneModels() {
  const freeOut: any[] = []
  const paidOut: any[] = []
  for (const p of loadStandaloneProviders()) {
    if (!p.enabled) continue
    for (const m of rankChatModels(p.models, p.kind)) {
      const val = modelKey(p.id, m)
      if (failedModels.has(val)) continue
      const free = isFreeModel(p.kind, m)
      const item = {
        value: val,
        label: m,
        group: free ? 'Free Models' : p.name,
        provider: p.name,
        free,
        vision: isVisionModel(m),
        online: true,
        status: 'ready',
      }
      if (free) freeOut.push(item)
      else paidOut.push(item)
    }
  }
  return [...freeOut, ...paidOut]
}

type ModelCandidate = { provider: StandaloneProvider; model: string }

function resolveModel(requested?: string): { provider: StandaloneProvider; model: string; full: string; candidates: ModelCandidate[] } {
  const provs = loadStandaloneProviders().filter((p) => p.enabled && p.models.length)
  if (!provs.length) throw new Error('No API key configured. Open Settings -> API Keys to add one.')
  const explicit = requested && requested !== 'auto'
  const chosen = explicit ? requested : getDefaultModel()
  const buildFallback = (first?: ModelCandidate): ModelCandidate[] => {
    const freeCands: ModelCandidate[] = []
    const paidCands: ModelCandidate[] = []
    const seen = new Set<string>()
    if (first) {
      freeCands.push(first)
      seen.add(`${first.provider.id}/${first.model}`)
    }
    for (const pr of provs) {
      for (const m of rankChatModels(pr.models, pr.kind).slice(0, 5)) {
        if (failedModels.has(modelKey(pr.id, m))) continue
        const key = `${pr.id}/${m}`
        if (seen.has(key)) continue
        seen.add(key)
        if (isFreeModel(pr.kind, m)) freeCands.push({ provider: pr, model: m })
        else paidCands.push({ provider: pr, model: m })
      }
    }
    const all = [...freeCands, ...paidCands]
    const rests = (c: ModelCandidate) => isResting(modelKey(c.provider.id, c.model))
    return [...all.filter((c) => !rests(c)), ...all.filter(rests)].slice(0, 6)
  }
  if (chosen && chosen.startsWith('api:')) {
    const rest = chosen.slice(4)
    const slash = rest.indexOf('/')
    const pid = rest.slice(0, slash)
    const name = rest.slice(slash + 1)
    const p = provs.find((x) => x.id === pid)
    if (p && !failedModels.has(chosen) && (explicit || isChatModel(name, p.kind))) {
      const first = { provider: p, model: name }
      return { provider: p, model: name, full: chosen, candidates: explicit ? [first] : buildFallback(first) }
    }
  }
  const all = buildFallback()
  const top = all[0] || { provider: provs[0], model: provs[0].models[0] }
  return { provider: top.provider, model: top.model, full: `api:${top.provider.id}/${top.model}`, candidates: all }
}

function stripDataUrl(raw: string): { mime: string; b64: string } {
  const m = raw.match(/^data:([^;]+);base64,(.+)$/)
  if (m) return { mime: m[1], b64: m[2] }
  return { mime: 'image/jpeg', b64: raw }
}

const IMAGE_EDIT_RE = /\b(edit|change|remove|replace|add|make|turn|convert|transform|restyle|retouch|generate|create|draw|erase|cutout|cut out|blur|upscale|enhance)\b.*(image|photo|picture|pic|background|bg|style|cartoon|anime|portrait|poster|logo|object|person)|ছবি.*(এডিট|বানা|তৈরি|চেঞ্জ|রিমুভ|ব্যাকগ্রাউন্ড)|(ব্যাকগ্রাউন্ড|background).*(রিমুভ|মুছ|remove|clear|transparent|white)/i

/** Detect degenerate model output such as repeated literal "\n\n\n..." or empty loops. */
function isDegenerateReply(raw: string): boolean {
  const s = String(raw || '').trim()
  if (!s) return true
  const withoutEscNewlines = s.replace(/(?:\\n|\\r|\\t|\s)+/g, '')
  if (!withoutEscNewlines) return true
  if (/(?:\\n){6,}/.test(s) && withoutEscNewlines.length < s.length * 0.25) return true
  return false
}

function dataUrlToBlob(dataUrl: string): { blob: Blob; ext: string } {
  const { mime, b64 } = stripDataUrl(dataUrl)
  const bin = atob(b64)
  const arr = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i)
  const ext = mime.includes('png') ? 'png' : mime.includes('webp') ? 'webp' : 'jpg'
  return { blob: new Blob([arr], { type: mime }), ext }
}

type ImageGenResult = { text: string; images: string[]; model: string }
type ImageGenAttempt = { result: ImageGenResult | null; error?: string }

async function tryGeminiImageEdit(p: StandaloneProvider, text: string, images: string[]): Promise<ImageGenAttempt> {
  if (p.kind !== 'gemini' || !p.api_key) return { result: null }
  const imgModels = ['gemini-3.1-flash-lite-image', 'gemini-nano-banana-3', 'gemini-2.5-flash-image']
  const parts: any[] = [{ text: `${text}\n\n(${languageInstruction()})` }]
  for (const raw of images.filter(Boolean)) {
    const { mime, b64 } = stripDataUrl(raw)
    parts.push({ inlineData: { mimeType: mime, data: b64 } })
  }
  let lastErr = ''
  for (const m of imgModels) {
    try {
      const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-goog-api-key': p.api_key },
        body: JSON.stringify({
          contents: [{ role: 'user', parts }],
          generationConfig: { responseModalities: ['TEXT', 'IMAGE'] },
        }),
      })
      if (!r.ok) {
        const errBody = await r.text().catch(() => '')
        lastErr = `Gemini (${m}) returned ${r.status}${/quota|429|RESOURCE_EXHAUSTED/i.test(errBody) ? ' (quota limit reached)' : ''}`
        continue
      }
      const j = await r.json()
      const candParts = j?.candidates?.[0]?.content?.parts || []
      const outTexts: string[] = []
      const outImgs: string[] = []
      for (const cp of candParts) {
        if (cp.text && !isDegenerateReply(cp.text)) outTexts.push(String(cp.text))
        if (cp.inlineData?.data) {
          outImgs.push(`data:${cp.inlineData.mimeType || 'image/png'};base64,${cp.inlineData.data}`)
        }
      }
      if (outImgs.length) {
        return { result: { text: outTexts.join('\n').trim() || 'Here is your edited image:', images: outImgs, model: m } }
      }
    } catch (e: any) {
      lastErr = String(e?.message || e)
    }
  }
  return { result: null, error: lastErr || undefined }
}

async function tryOpenAiImageEdit(p: StandaloneProvider, text: string, images: string[]): Promise<ImageGenAttempt> {
  if (p.kind !== 'openai' || !p.api_key) return { result: null }
  try {
    if (images.length) {
      const fd = new FormData()
      fd.append('model', 'gpt-image-1')
      fd.append('prompt', text)
      const { blob, ext } = dataUrlToBlob(images[0])
      fd.append('image', blob, `photo.${ext}`)
      const r = await fetch(`${p.base_url}/images/edits`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${p.api_key}` },
        body: fd,
      })
      if (r.ok) {
        const j = await r.json()
        const b64 = j?.data?.[0]?.b64_json
        if (b64) return { result: { text: 'Here is your edited image:', images: [`data:image/png;base64,${b64}`], model: 'gpt-image-1' } }
      } else {
        return { result: null, error: `OpenAI image edit returned ${r.status}` }
      }
    } else {
      const r = await fetch(`${p.base_url}/images/generations`, {
        method: 'POST',
        headers: headersFor(p),
        body: JSON.stringify({ model: 'gpt-image-1', prompt: text, size: '1024x1024', response_format: 'b64_json' }),
      })
      if (r.ok) {
        const j = await r.json()
        const b64 = j?.data?.[0]?.b64_json
        if (b64) return { result: { text: 'Here is your generated image:', images: [`data:image/png;base64,${b64}`], model: 'gpt-image-1' } }
      } else {
        return { result: null, error: `OpenAI image generation returned ${r.status}` }
      }
    }
  } catch (e: any) {
    return { result: null, error: String(e?.message || e) }
  }
  return { result: null }
}

async function tryAnyProviderImageGen(preferred: StandaloneProvider | null, text: string, images: string[]): Promise<ImageGenAttempt> {
  if (!IMAGE_EDIT_RE.test(text || '')) return { result: null }
  const all = loadStandaloneProviders().filter((p) => p.enabled && p.api_key && (p.kind === 'gemini' || p.kind === 'openai'))
  const ordered: StandaloneProvider[] = []
  if (preferred && (preferred.kind === 'gemini' || preferred.kind === 'openai') && preferred.api_key) ordered.push(preferred)
  for (const p of all) {
    if (!ordered.some((x) => x.id === p.id)) ordered.push(p)
  }
  let lastErr = ''
  for (const p of ordered) {
    const attempt = p.kind === 'gemini'
      ? await tryGeminiImageEdit(p, text, images)
      : await tryOpenAiImageEdit(p, text, images)
    if (attempt.result) return attempt
    if (attempt.error) lastErr = attempt.error
  }
  return { result: null, error: lastErr || undefined }
}

/** Reads an answer that arrives in pieces. "pick" finds the new words in one piece. */
async function readPieces(r: Response, pick: (ev: any) => string, onText: (t: string) => void): Promise<string> {
  const reader = r.body!.getReader()
  const dec = new TextDecoder()
  let buf = '', out = ''
  const line = (raw: string) => {
    if (!raw.startsWith('data:')) return
    const body = raw.slice(5).trim()
    if (!body || body === '[DONE]') return
    let ev: any
    try { ev = JSON.parse(body) } catch { return }
    if (ev?.error) throw new Error(String(ev.error?.message || 'The answer stopped halfway.'))
    const t = pick(ev)
    if (t) { out += t; onText(t) }
  }
  for (;;) {
    const { done, value } = await reader.read()
    buf += done ? dec.decode() : dec.decode(value, { stream: true })
    const lines = buf.split(/\r?\n/)
    buf = done ? '' : lines.pop() || ''
    lines.forEach(line)
    if (done) return out
  }
}
const inPieces = (r: Response) => Boolean(r.body) && /event-stream/i.test(r.headers.get('content-type') || '')

/** Sends a request with the fields that make the answer start sooner; a provider that refuses them is asked without. */
async function askQuickly(send: (extra: Record<string, unknown>) => Promise<Response>, extra: Record<string, unknown>): Promise<Response> {
  const r = await send(extra)
  if (r.ok || !Object.keys(extra).length || (r.status !== 400 && r.status !== 422)) return r
  const why = await r.clone().text().catch(() => '')
  return /reason|think|effort|output_config|unknown|unrecognized|unsupported|extra|not permitted/i.test(why) ? send({}) : r
}

async function callGeminiNative(
  p: StandaloneProvider,
  model: string,
  recent: Msg[],
  text: string,
  normImages: { mime: string; b64: string }[],
  effectiveSystem: string,
  signal?: AbortSignal,
  onText?: (t: string) => void,
): Promise<string> {
  const contents: any[] = recent
    .filter((m) => m.text && !m.text.startsWith('Error:'))
    .map((m) => ({
      role: m.type === 'user' ? 'user' : 'model',
      parts: [{ text: m.text }],
    }))
  const userParts: any[] = [{ text: text || 'What is in this picture?' }]
  for (const { mime, b64 } of normImages) {
    userParts.push({ inlineData: { mimeType: mime, data: b64 } })
  }
  contents.push({ role: 'user', parts: userParts })
  const cleanModel = model.replace(/^models\//, '')
  const words = (j: any): string => (j?.candidates?.[0]?.content?.parts || []).filter((x: any) => x.text && !x.thought).map((x: any) => x.text).join('')
  const r = await askQuickly((extra) => fetch(
    `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(cleanModel)}:${onText ? 'streamGenerateContent?alt=sse' : 'generateContent'}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': p.api_key },
      signal,
      body: JSON.stringify({
        systemInstruction: { parts: [{ text: effectiveSystem }] },
        contents,
        generationConfig: { maxOutputTokens: 4096, temperature: 0.4, ...extra },
      }),
    },
  ), (() => { const t = geminiThinking(cleanModel, false); return t ? { thinkingConfig: t } : {} as Record<string, unknown> })())
  if (!r.ok) throw new Error(`${p.name} error ${r.status}: ${(await r.text()).slice(0, 220)}`)
  const out = onText && inPieces(r) ? await readPieces(r, words, onText) : words(await r.json())
  return out.trim() || '(empty reply)'
}

async function callProviderChat(
  p: StandaloneProvider,
  model: string,
  history: Msg[],
  text: string,
  images: string[],
  systemPrompt?: string,
  signal?: AbortSignal,
  skipLangInstruction = false,
  onText?: (t: string) => void,
): Promise<string> {
  const customInstr = (() => {
    try {
      const uid = accountId()
      const ci = JSON.parse(localStorage.getItem(`fulato.custom_instructions.v1.${uid}`) || '{}')
      const parts: string[] = []
      if (ci?.about_me) parts.push(`About the user: ${String(ci.about_me).trim()}`)
      if (ci?.reply_style) parts.push(`Preferred response style: ${String(ci.reply_style).trim()}`)
      return parts.length ? `\nUSER CUSTOM INSTRUCTIONS:\n${parts.join('\n')}` : ''
    } catch { return '' }
  })()
  const effectiveSystem = skipLangInstruction
    ? (systemPrompt || 'You are FULATO, a helpful, concise private AI assistant.')
    : `${systemPrompt || 'You are FULATO, a helpful, concise private AI assistant.'}${memoryInstruction()}${customInstr} ${languageInstruction()}`
  const recent = history.slice(-16).filter((m) => m.text && !m.text.startsWith('Error:'))
  const normImages = images.filter(Boolean).map(stripDataUrl)
  if (p.kind === 'gemini' && p.api_key) {
    return callGeminiNative(p, model, recent, text, normImages, effectiveSystem, signal, onText)
  }
  if (p.kind === 'anthropic') {
    const messages: any[] = recent.map((m) => ({
      role: m.type === 'user' ? 'user' : 'assistant',
      content: m.text,
    }))
    if (normImages.length) {
      const blocks: any[] = normImages.map(({ mime, b64 }) => ({
        type: 'image',
        source: { type: 'base64', media_type: mime, data: b64 },
      }))
      blocks.push({ type: 'text', text: text || 'What is in this picture?' })
      messages.push({ role: 'user', content: blocks })
    } else {
      messages.push({ role: 'user', content: text })
    }
    const r = await askQuickly((extra) => fetch(`${p.base_url}/messages`, {
      method: 'POST',
      headers: headersFor(p),
      signal,
      body: JSON.stringify({
        model,
        system: effectiveSystem,
        messages,
        max_tokens: 4096,
        ...(onText ? { stream: true } : {}),
        ...extra,
      }),
    }), speedFields(p.kind, model, false))
    if (!r.ok) throw new Error(`${p.name} error ${r.status}: ${(await r.text()).slice(0, 220)}`)
    if (onText && inPieces(r)) return await readPieces(r, (ev) => (ev?.delta?.type === 'text_delta' ? ev.delta.text || '' : ''), onText) || '(empty reply)'
    const j = await r.json()
    return (j.content || []).filter((b: any) => b.type === 'text').map((b: any) => b.text).join('') || '(empty reply)'
  }

  const messages: any[] = [
    { role: 'system', content: effectiveSystem },
    ...recent.map((m) => ({ role: m.type === 'user' ? 'user' : 'assistant', content: m.text })),
  ]
  if (normImages.length) {
    messages.push({
      role: 'user',
      content: [
        { type: 'text', text: text || 'What is in this picture?' },
        ...normImages.map(({ mime, b64 }) => ({ type: 'image_url', image_url: { url: `data:${mime};base64,${b64}` } })),
      ],
    })
  } else {
    messages.push({ role: 'user', content: text })
  }
  const r = await askQuickly((extra) => fetch(`${p.base_url}/chat/completions`, {
    method: 'POST',
    headers: headersFor(p),
    signal,
    body: JSON.stringify({
      model,
      messages,
      ...(isReasoningOnly(model) ? { max_completion_tokens: 4096 } : { max_tokens: 4096 }),
      ...(takesTemperature(model) ? { temperature: 0.4 } : {}),
      ...(onText ? { stream: true } : {}),
      ...extra,
    }),
  }), speedFields(p.kind, model, false))
  if (!r.ok) throw new Error(`${p.name} error ${r.status}: ${(await r.text()).slice(0, 220)}`)
  if (onText && inPieces(r)) return await readPieces(r, (ev) => ev?.choices?.[0]?.delta?.content || '', onText) || '(empty reply)'
  const j = await r.json()
  return j?.choices?.[0]?.message?.content || '(empty reply)'
}

type StandaloneDoc = { id: string; kind: string; title: string; html: string; extra?: any; updated: number }
type StandaloneFile = {
  id: string; name: string; ext: string; kind: 'doc' | 'image'; size: number; updated: number
  pages: number; pages_text: string[]; width?: number; height?: number; format?: string; dataUrl: string
}
const _wsDocs = new Map<string, StandaloneDoc>()
const _wsFiles = new Map<string, StandaloneFile>()

export function getStandaloneMediaUrl(path: string): string {
  const m = path.match(/^\/api\/ws\/files\/([^/]+)\/raw/)
  if (!m) return ''
  return _wsFiles.get(m[1])?.dataUrl || ''
}

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((res, rej) => {
    const r = new FileReader()
    r.onload = () => res(String(r.result || ''))
    r.onerror = () => rej(new Error('Could not read file'))
    r.readAsDataURL(file)
  })
}

function imageDims(dataUrl: string): Promise<{ width: number; height: number }> {
  return new Promise((res) => {
    const img = new Image()
    img.onload = () => res({ width: img.naturalWidth, height: img.naturalHeight })
    img.onerror = () => res({ width: 0, height: 0 })
    img.src = dataUrl
  })
}

const WS_PROMPTS: Record<string, string> = {
  write: 'You are FULATO Writing Studio. Help the user draft, rewrite, edit, and polish documents cleanly. Match their language and tone.',
  docs: 'You are FULATO Document Studio. Answer questions, summarize, and analyze the user\'s document content accurately and concisely.',
  code: 'You are FULATO Development Studio. Write clean, bug-free code, explain concepts clearly, and provide complete code blocks when asked.',
  research: 'You are FULATO Research Studio. Provide clear, well-structured, factual research summaries with headings and bullet points.',
  visual: 'You are FULATO Visual Intelligence. Analyze images, screenshots, diagrams, and text in pictures accurately and concisely.',
}

function notifyModelsChanged() {
  try { window.dispatchEvent(new Event('fulato:models-changed')) } catch {}
}

function providersPayload() {
  const list = loadStandaloneProviders()
  return {
    member: true,
    presets: STANDALONE_PRESETS,
    providers: list.map((p) => ({
      id: p.id,
      kind: p.kind,
      name: p.name,
      base_url: p.base_url,
      key: maskKey(p.api_key),
      models: p.models,
      tested: p.tested,
    })),
    apis: [],
  }
}

let _activeCmdAbort: AbortController | null = null
const _standaloneWxCache = new Map<string, { t: number; data: any }>()
const _STANDALONE_WMO: Record<number, string> = {
  0: 'clear sky', 1: 'mainly clear', 2: 'partly cloudy', 3: 'overcast', 45: 'fog', 48: 'fog',
  51: 'light drizzle', 53: 'drizzle', 55: 'heavy drizzle', 56: 'freezing drizzle', 57: 'heavy freezing drizzle',
  61: 'light rain', 63: 'rain', 65: 'heavy rain', 66: 'freezing rain', 67: 'heavy freezing rain',
  71: 'light snow', 73: 'snow', 75: 'heavy snow', 77: 'snow grains',
  80: 'rain showers', 81: 'rain showers', 82: 'violent rain showers',
  85: 'snow showers', 86: 'heavy snow showers',
  95: 'thunderstorm', 96: 'thunderstorm with hail', 99: 'thunderstorm with hail',
}

export async function standaloneApi<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  await initStandaloneVault()
  const reqUrl = new URL(path, 'http://local')
  const pathname = reqUrl.pathname
  const method = (opts.method || 'GET').toUpperCase()
  const body = typeof opts.body === 'string' && opts.body ? JSON.parse(opts.body) : {}
  const st = useStore.getState()

  if (path === '/api/ping') return { ok: true } as T
  if (pathname === '/api/weather' && method === 'GET') {
    const cityParam = (reqUrl.searchParams.get('city') || '').trim()
    const latParam = reqUrl.searchParams.get('lat')
    const lonParam = reqUrl.searchParams.get('lon')
    const cacheKey = latParam && lonParam
      ? `ll:${Number(latParam).toFixed(2)}:${Number(lonParam).toFixed(2)}:${cityParam.toLowerCase()}`
      : cityParam ? `city:${cityParam.toLowerCase()}` : 'auto'
    const cached = _standaloneWxCache.get(cacheKey)
    if (cached && Date.now() - cached.t < 600_000) return cached.data as T
    const fetchJson = async (url: string) => {
      const r = await fetch(url)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      return r.json()
    }
    let lat = 0
    let lon = 0
    let name = ''
    let cc = ''
    let auto = false
    if (latParam && lonParam) {
      lat = Number(latParam)
      lon = Number(lonParam)
      try {
        const rg = await fetchJson(`https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${lat}&longitude=${lon}&localityLanguage=en`)
        name = String(rg.city || rg.locality || rg.principalSubdivision || '').trim()
        cc = String(rg.countryCode || '').trim().toUpperCase()
      } catch {}
      if (!name) name = cityParam || 'Your location'
    } else if (cityParam) {
      const g = await fetchJson(`https://geocoding-api.open-meteo.com/v1/search?count=1&format=json&name=${encodeURIComponent(cityParam)}`)
      const p = g?.results?.[0]
      if (!p) throw new Error(`No place called ${cityParam} was found.`)
      lat = Number(p.latitude)
      lon = Number(p.longitude)
      name = String(p.name || cityParam)
      cc = String(p.country_code || '').toUpperCase()
    } else {
      auto = true
      let loc: any = null
      try {
        const d = await fetchJson('https://ipwho.is/')
        if (d?.success !== false && d?.latitude != null && d?.longitude != null) loc = d
      } catch {}
      if (!loc) {
        try {
          const d = await fetchJson('https://get.geojs.io/v1/ip/geo.json')
          if (d?.latitude != null && d?.longitude != null) loc = d
        } catch {}
      }
      if (!loc) throw new Error('Could not detect your location.')
      lat = Number(loc.latitude)
      lon = Number(loc.longitude)
      name = String(loc.city || 'Your location').trim()
      cc = String(loc.country_code || '').trim().toUpperCase()
    }
    const w = await fetchJson(
      `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,is_day&timezone=auto`,
    )
    const c = w.current || {}
    const code = Number(c.weather_code ?? 0)
    const cond = code === 0 || code === 1 ? 'clear'
      : code === 2 ? 'partly-cloudy'
      : code === 3 ? 'cloudy'
      : code === 45 || code === 48 ? 'fog'
      : (code >= 71 && code <= 77) || code === 85 || code === 86 ? 'snow'
      : code >= 95 ? 'storm'
      : (code >= 51 && code <= 67) || (code >= 80 && code <= 82) ? 'rain'
      : 'cloudy'
    const skyLabel = _STANDALONE_WMO[code] || cond
    const data = {
      place: cc ? `${name}, ${cc}` : name,
      city: name,
      temp: Math.round(Number(c.temperature_2m ?? 0)),
      feels_like: Math.round(Number(c.apparent_temperature ?? c.temperature_2m ?? 0)),
      humidity: Math.round(Number(c.relative_humidity_2m ?? 0)),
      wind: Math.round(Number(c.wind_speed_10m ?? 0)),
      sky: skyLabel.charAt(0).toUpperCase() + skyLabel.slice(1),
      code,
      condition: cond,
      is_day: Boolean(c.is_day ?? 1),
      auto,
    }
    _standaloneWxCache.set(cacheKey, { t: Date.now(), data })
    return data as T
  }
  if ((path === '/api/cancel' || path === '/api/stop') && method === 'POST') {
    try { _activeCmdAbort?.abort() } catch {}
    _activeCmdAbort = null
    st.set({ partial: '', state: 'idle', status: 'Ready (API Mode)' })
    return { ok: true, cancelled: true } as T
  }
  if (path === '/api/site') return { ...DEFAULT_SITE, signup_open: true } as T
  if (path === '/api/auth/me') {
    _vault ??= emptyVault()
    if (_vault.cloudSession?.user) {
      await cloudToken().catch(() => {})  // offline: stay signed in
      void markOnlineAdmin()
      const same = st.user?.id === _vault.cloudSession.user.id
      return { user: { ..._vault.cloudSession.user, online_admin: same && st.user?.online_admin } } as T
    }
    const cur = _vault.accounts.find((a) => a.id === _vault!.activeUserId)
    if (!cur || !_vault.activeSession) {
      useStore.getState().set({ user: null, needSignin: true })
      throw new Error('Please sign in')
    }
    return { user: { id: cur.id, first: cur.first, last: cur.last, email: cur.email, role: 'user' as const } } as T
  }
  if (path === '/api/auth/signup' && method === 'POST') {
    _vault ??= emptyVault()
    const first = String(body.first || '').trim()
    const last = String(body.last || '').trim()
    const email = String(body.email || '').trim().toLowerCase()
    const password = String(body.password || '')
    if (!first || !email || password.length < 8) throw new Error('Fill in your name, email, and an 8+ character password.')
    const res = await cloudSignUp(first, last, email, password)
    if (res.session) {
      _vault.cloudSession = res.session
      await persistVault()
      return { session: 'cloud', user: res.session.user } as T
    }
    return {
      needs_confirm: true,
      message: 'Account created! Check your email inbox for the confirmation link from noreply@fulato.com, then sign in.',
    } as T
  }
  if (path === '/api/auth/login' && method === 'POST') {
    _vault ??= emptyVault()
    const email = String(body.email || '').trim().toLowerCase()
    const password = String(body.password || '')
    try {
      const cs = await cloudSignIn(email, password)
      _vault.cloudSession = cs
      await persistVault()
      return { session: 'cloud', user: cs.user } as T
    } catch (cloudErr: any) {
      // Fallback to local on-device account if one exists
      const acc = _vault.accounts.find((a) => a.email === email)
      if (acc) {
        const hash = await hashPassword(password, acc.salt)
        if (hash === acc.hash) {
          const session = secureId() + secureId()
          _vault.activeSession = session
          _vault.activeUserId = acc.id
          await persistVault()
          return { session, user: { id: acc.id, first: acc.first, last: acc.last, email: acc.email, role: 'user' as const } } as T
        }
      }
      throw cloudErr
    }
  }
  if (path === '/api/auth/forgot' && method === 'POST') {
    await cloudResetPassword(String(body.email || ''))
    return { ok: true, message: 'Password reset link sent from noreply@fulato.com. Check your inbox.' } as T
  }
  if (path === '/api/auth/profile' && method === 'POST') {
    _vault ??= emptyVault()
    if (_vault.cloudSession?.access_token) {
      const updated = await cloudUpdateProfile(
        _vault.cloudSession.access_token,
        String(body.first || _vault.cloudSession.user.first),
        String(body.last || _vault.cloudSession.user.last),
      )
      if (updated) {
        _vault.cloudSession = { ..._vault.cloudSession, user: updated }
        await persistVault()
        return { user: updated } as T
      }
    }
    const acc = _vault.accounts.find((a) => a.id === _vault!.activeUserId)
    if (!acc) throw new Error('Not signed in')
    acc.first = String(body.first || acc.first).trim()
    acc.last = String(body.last || acc.last).trim()
    await persistVault()
    return { user: { id: acc.id, first: acc.first, last: acc.last, email: acc.email, role: 'user' as const } } as T
  }
  if (path === '/api/auth/logout') {
    if (_vault) {
      if (_vault.cloudSession?.access_token) {
        await cloudSignOut(_vault.cloudSession.access_token)
      }
      _vault.cloudSession = null
      _vault.activeSession = ''
      _vault.activeUserId = ''
      await persistVault()
    }
    return { ok: true } as T
  }
  if (path === '/api/status') {
    return {
      name: 'FULATO',
      state: 'idle',
      status: 'Ready (API Mode)',
      online: true,
      mode: 'online',
      local: false,
      mic: false,
      mic_on: false,
      pc_access: false,
      pc_locked: false,
      recent: loadStandaloneHistory(),
    } as T
  }
  if (path === '/api/plugins' || path === '/api/connectors') {
    const items = [
      { id: 'gmail', name: 'Gmail', tagline: 'Draft-only Inbox Access', category: 'google', description: 'Search your inbox, read emails, and draft replies. Nothing is sent by itself.', access_badge: 'Draft-only', actions: ['search_emails', 'read_email', 'create_draft'], connected: false },
      { id: 'google_calendar', name: 'Google Calendar', tagline: 'Live Schedule & Events', category: 'google', description: 'Read upcoming events and create calendar entries from chat or Pilot.', access_badge: 'Read & Write', actions: ['list_events', 'create_event'], connected: false },
      { id: 'google_drive', name: 'Google Drive & Docs', tagline: 'Files, Docs & Sheets', category: 'google', description: 'Search Drive files and read Docs or Sheets directly into AI context.', access_badge: 'Read-only', actions: ['search_files', 'read_file'], connected: false },
      { id: 'github', name: 'GitHub', tagline: 'Repos, Issues & PRs', category: 'developer', description: 'Browse repositories, inspect open issues, and file issues from chat.', access_badge: 'Read & Write', actions: ['list_repos', 'list_issues', 'create_issue'], connected: false },
      { id: 'notion', name: 'Notion', tagline: 'Pages, Wikis & Notes', category: 'developer', description: 'Search pages, read notes, and append fresh ideas to Notion.', access_badge: 'Read & Append', actions: ['search_pages', 'read_page', 'append_note'], connected: false },
      { id: 'slack', name: 'Slack', tagline: 'Channels & Team Updates', category: 'messaging', description: 'Read channel updates and post team messages directly from FULATO.', access_badge: 'Read & Post', actions: ['list_channels', 'read_channel', 'send_message'], connected: false },
      { id: 'telegram_bot', name: 'Telegram Bot', tagline: 'Alerts & Remote Messages', category: 'messaging', description: 'Read incoming bot messages and send alerts through your private bot.', access_badge: 'Read & Send', actions: ['get_updates', 'send_message'], connected: false },
    ]
    return { connectors: items, plugins: items } as T
  }
  if (path === '/api/billing/status') {
    return {
      tier: 'free',
      tier_name: '100% Free · Unlimited',
      access_label: '100% Free · Unlimited',
      price_label: '$0 Forever',
      status: 'active',
      month: new Date().toISOString().slice(0, 7),
      credits_used: 0,
      credits_limit: 0,
      credits_remaining: 0,
      byok_unlimited: true,
      billing_enabled: false,
      free_forever: true,
    } as T
  }
  if (path === '/api/memory') return { items: getStandaloneMemories(), paused: isStandaloneMemoryPaused() } as T
  if (path === '/api/memory/add' && method === 'POST') {
    const items = await addStandaloneMemory(String(body.text || ''))
    return { items, paused: isStandaloneMemoryPaused() } as T
  }
  if (path === '/api/memory/edit' && method === 'POST') {
    const items = await editStandaloneMemory(Number(body.index ?? -1), String(body.old_text || ''), String(body.text || ''))
    return { items, paused: isStandaloneMemoryPaused() } as T
  }
  if (path === '/api/memory/forget' && method === 'POST') {
    const items = await forgetStandaloneMemory(Number(body.index ?? -1), String(body.text || ''))
    return { items, paused: isStandaloneMemoryPaused() } as T
  }
  if (path === '/api/memory/clear' && method === 'POST') {
    return { items: await clearStandaloneMemories(), paused: isStandaloneMemoryPaused() } as T
  }
  if (path === '/api/memory/toggle' && method === 'POST') {
    const paused = await setStandaloneMemoryPaused(Boolean(body.paused))
    return { items: getStandaloneMemories(), paused } as T
  }
  if (path === '/api/settings') {
    if (method === 'POST' && typeof body.reply_language === 'string') {
      await setReplyLanguage(body.reply_language)
    }
    return {
      name: 'FULATO', pc_access: false, pc_access_locked: false, call_names: [], allow_commands: false,
      companion: false, companion_minutes: 0, screen_helper: false, screen_minutes: 0, user_title: '',
      reply_language: getReplyLanguage(),
      mode: 'online', lan: false, llm: '', en_voice: '', voice_rate: 1, voice_gain: 1,
      premium_voice: false, mic_on: false, online: { llm: getDefaultModel() },
      choices: { en_voices: [], online_voices: { bn: [], en: [] }, models: [], api_models: allStandaloneModels() },
    } as T
  }
  if (pathname === '/api/ws/info') {
    if (reqUrl.searchParams.get('refresh') === '1') clearFailedModels()
    const cloudModels = allStandaloneModels()
    const localModels = isNative ? await listDownloadedLocalModelOptions() : []
    const models = [...localModels, ...cloudModels]
    const preferLocal = localModels.length > 0 && (isOfflineLocalMode() || cloudModels.length === 0)
    const main = preferLocal
      ? localModels[0].label
      : (cloudModels[0]?.label || localModels[0]?.label || 'Add API key or download a Local AI model in Settings')
    return {
      capabilities: {
        write: 'available',
        docs: 'available',
        code: 'available',
        'code.run': 'unsupported',
        research: 'available',
        visual: 'available',
        apps: 'needs_permission',
        pdf_edit: 'unsupported',
        office_edit: 'unsupported',
      },
      models: [{ value: 'auto', label: 'Auto', group: 'Recommended', note: `Best available (now ${main})` }, ...models],
      online: true,
      main,
    } as T
  }
  if (path === '/api/ws/models/check') {
    const val = String(body.model || '')
    if (!val.startsWith('api:')) return { ok: true } as T
    const rest = val.slice(4)
    const slash = rest.indexOf('/')
    const pid = rest.slice(0, slash)
    const mName = rest.slice(slash + 1)
    const p = loadStandaloneProviders().find((x) => x.id === pid)
    if (!p) return { ok: false, error: 'Provider not found' } as T
    const ac = new AbortController()
    const tm = setTimeout(() => ac.abort(), 10000)
    try {
      await callProviderChat(p, mName, [], 'Reply with the word OK.', [], undefined, ac.signal)
      return { ok: true } as T
    } catch (e: any) {
      markModelFailed(p.id, mName)
      return { ok: false, error: String(e?.message || e).slice(0, 140) } as T
    } finally {
      clearTimeout(tm)
    }
  }
  if (path === '/api/ws/ai' && method === 'POST') {
    const t0 = performance.now()
    const kind = String(body.kind || 'write')
    const prompt = String(body.prompt || '').trim()
    const context = String(body.context || '').trim()
    const selection = String(body.selection || '').trim()
    const imgs: string[] = Array.isArray(body.images) ? [...body.images] : []
    if (Array.isArray(body.image_ids)) {
      for (const id of body.image_ids) {
        const f = _wsFiles.get(String(id))
        if (f?.dataUrl) imgs.push(f.dataUrl)
      }
    }
    let fileContext = ''
    if (body.file_id) {
      const f = _wsFiles.get(String(body.file_id))
      if (f) fileContext = `File: ${f.name}\n${(f.pages_text || []).join('\n\n').slice(0, 18000)}`
    }
    const parts = [
      context ? `Current work:\n${context.slice(0, 18000)}` : '',
      fileContext,
      selection ? `Selected text:\n${selection.slice(0, 6000)}` : '',
      prompt,
    ].filter(Boolean)
    const requestedLocalId = typeof body.model === 'string' && body.model.startsWith('local:') ? body.model.slice(6) : ''
    if (isNative && (requestedLocalId || isOfflineLocalMode() || !loadStandaloneProviders().some((p) => p.enabled && p.models.length))) {
      const sys = `${WS_PROMPTS[kind] || WS_PROMPTS.write} ${languageInstruction()}`
      const localRes = await runLocalOfflineInference(parts.join('\n\n'), [], sys, requestedLocalId || undefined)
      return { text: localRes.text, model: localRes.model, ms: Math.round(performance.now() - t0) } as T
    }
    const { candidates } = resolveModel(body.model)
    let replyText = ''
    let usedModel = candidates[0]?.model || ''
    let lastErr: any = null
    for (const c of candidates) {
      try {
        replyText = await callProviderChat(c.provider, c.model, [], parts.join('\n\n'), imgs, WS_PROMPTS[kind] || WS_PROMPTS.write, opts.signal || undefined)
        usedModel = c.model
        lastErr = null
        break
      } catch (err: any) {
        lastErr = err
        if (!/400|404|429|503|not enabled|not supported|not found/i.test(String(err?.message || ''))) break
      }
    }
    if (lastErr) throw lastErr
    return { text: replyText, model: usedModel, ms: Math.round(performance.now() - t0) } as T
  }
  if (path.startsWith('/api/ws/docs')) {
    const url = new URL('http://local' + path)
    const rest = url.pathname.replace(/^\/api\/ws\/docs\/?/, '')
    if (!rest && method === 'GET') {
      const kind = url.searchParams.get('kind') || ''
      const docs = [..._wsDocs.values()]
        .filter((d) => !kind || d.kind === kind)
        .sort((a, b) => b.updated - a.updated)
      return { docs } as T
    }
    if (!rest && method === 'POST') {
      const id = body.id ? String(body.id) : secureId()
      const doc: StandaloneDoc = {
        id,
        kind: String(body.kind || 'write'),
        title: String(body.title || 'Untitled'),
        html: String(body.html || ''),
        extra: body.extra,
        updated: Math.floor(Date.now() / 1000),
      }
      _wsDocs.set(id, doc)
      return doc as T
    }
    if (rest.endsWith('/duplicate') && method === 'POST') {
      const src = _wsDocs.get(rest.replace(/\/duplicate$/, ''))
      if (!src) throw new Error('Document not found')
      const copy: StandaloneDoc = { ...src, id: secureId(), title: `${src.title} (copy)`, updated: Math.floor(Date.now() / 1000) }
      _wsDocs.set(copy.id, copy)
      return copy as T
    }
    if (rest && method === 'GET') {
      const doc = _wsDocs.get(rest)
      if (!doc) throw new Error('Document not found')
      return doc as T
    }
    if (rest && method === 'DELETE') {
      _wsDocs.delete(rest)
      return { ok: true } as T
    }
  }
  if (path.startsWith('/api/ws/files')) {
    const url = new URL('http://local' + path)
    const rest = url.pathname.replace(/^\/api\/ws\/files\/?/, '')
    if (!rest && method === 'GET') {
      const kind = url.searchParams.get('kind') || ''
      const files = [..._wsFiles.values()]
        .filter((f) => !kind || f.kind === kind)
        .sort((a, b) => b.updated - a.updated)
        .map(({ dataUrl: _omit, ...meta }) => meta)
      return { files } as T
    }
    if (!rest && method === 'POST' && opts.body instanceof FormData) {
      const file = opts.body.get('file')
      if (!(file instanceof File)) throw new Error('No file provided')
      const id = secureId()
      const extMatch = file.name.match(/(\.[^.]+)$/)
      const ext = (extMatch ? extMatch[1] : '').toLowerCase()
      const isImg = file.type.startsWith('image/') || ['.png', '.jpg', '.jpeg', '.webp', '.gif'].includes(ext)
      const dataUrl = await readAsDataUrl(file)
      let pagesText: string[] = []
      let dims = { width: 0, height: 0 }
      if (isImg) {
        dims = await imageDims(dataUrl)
      } else if (file.type.startsWith('text/') || ['.txt', '.md', '.csv', '.json', '.js', '.ts', '.py', '.html', '.css'].includes(ext)) {
        const txt = await file.text()
        pagesText = [txt]
      } else {
        pagesText = [`Uploaded ${file.name} (${Math.max(1, Math.round(file.size / 1024))} KB). Ask the assistant questions or paste text directly.`]
      }
      const rec: StandaloneFile = {
        id,
        name: file.name,
        ext,
        kind: isImg ? 'image' : 'doc',
        size: file.size,
        updated: Math.floor(Date.now() / 1000),
        pages: Math.max(1, pagesText.length),
        pages_text: pagesText,
        width: dims.width || undefined,
        height: dims.height || undefined,
        format: isImg ? (ext.replace('.', '').toUpperCase() || 'IMG') : undefined,
        dataUrl,
      }
      _wsFiles.set(id, rec)
      const { dataUrl: _omit, ...meta } = rec
      return meta as T
    }
    if (rest.endsWith('/search') && method === 'GET') {
      const fid = rest.replace(/\/search$/, '')
      const q = (url.searchParams.get('q') || '').toLowerCase()
      const f = _wsFiles.get(fid)
      if (!f) return { hits: [] } as T
      const hits: { page: number; snippet: string }[] = []
      f.pages_text.forEach((p, idx) => {
        const pos = p.toLowerCase().indexOf(q)
        if (pos >= 0) hits.push({ page: idx + 1, snippet: p.slice(Math.max(0, pos - 60), pos + 140) })
      })
      return { hits } as T
    }
    if (rest && method === 'GET') {
      const f = _wsFiles.get(rest)
      if (!f) throw new Error('File not found')
      const { dataUrl: _omit, ...meta } = f
      return meta as T
    }
    if (rest && method === 'DELETE') {
      _wsFiles.delete(rest)
      return { ok: true } as T
    }
  }
  if (path === '/api/ws/compare' && method === 'POST') {
    const t0 = Date.now()
    const q = String(body.question || '').trim()
    const { provider, model } = resolveModel(body.model)
    const text = await callProviderChat(provider, model, [], q, [], 'You are FULATO, a helpful, concise private AI assistant.')
    return { text, model: `${provider.name} / ${model}`, ms: Date.now() - t0 } as T
  }
  if (path === '/api/ws/research' && method === 'POST') {
    const q = String(body.question || '').trim()
    const depth = String(body.depth || 'standard')
    const { provider, model } = resolveModel(body.model)
    const prompt = `Write a clear, ${depth === 'deep' ? 'comprehensive' : 'concise'} research report on: "${q}". Format with clean HTML tags (<h2>, <p>, <ul>, <li>, <strong>) only — no markdown fences.`
    const raw = await callProviderChat(provider, model, [], prompt, [], WS_PROMPTS.research)
    const cleaned = raw.replace(/^```html?\s*/i, '').replace(/```\s*$/i, '').trim()
    const html = /<(h2|p|ul|ol|div)\b/i.test(cleaned)
      ? cleaned
      : cleaned.split(/\n{2,}/).map((p) => `<p>${p.replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n/g, '<br/>')}</p>`).join('')
    return { html, sources: [], model } as T
  }
  if (path === '/api/ws/knowledge/ask' && method === 'POST') {
    const q = String(body.question || '').trim()
    const docsText = [..._wsFiles.values()].filter((f) => f.kind === 'doc').map((f) => `### ${f.name}\n${f.pages_text.join('\n')}`).join('\n\n').slice(0, 18000)
    const { provider, model } = resolveModel(body.model)
    const answer = await callProviderChat(provider, model, [], `Documents:\n${docsText || '(none uploaded yet)'}\n\nQuestion: ${q}`, [], WS_PROMPTS.docs)
    return { answer, sources: [], model } as T
  }
  if (path === '/api/providers' && method === 'GET') return providersPayload() as T
  if (path === '/api/providers' && method === 'POST') {
    const list = loadStandaloneProviders()
    const pid = body.id || secureId()
    const old = list.find((x) => x.id === pid)
    const kind = body.kind || old?.kind || 'openai'
    const preset = STANDALONE_PRESETS[kind]
    const p: StandaloneProvider = {
      id: pid,
      kind,
      name: (body.name || old?.name || preset?.name || kind).trim(),
      base_url: (body.base_url || old?.base_url || preset?.base_url || '').replace(/\/+$/, ''),
      api_key: body.api_key ? String(body.api_key).trim() : (old?.api_key || ''),
      models: old?.models || [],
      enabled: true,
    }
    await saveStandaloneProviders([...list.filter((x) => x.id !== pid), p])
    const test = await testStandaloneProvider(p)
    notifyModelsChanged()
    return { ...providersPayload(), id: pid, test } as T
  }
  if (path.startsWith('/api/providers/') && method === 'DELETE') {
    const pid = path.split('/')[3]
    await saveStandaloneProviders(loadStandaloneProviders().filter((x) => x.id !== pid))
    notifyModelsChanged()
    return providersPayload() as T
  }
  if (path.startsWith('/api/providers/') && path.endsWith('/test')) {
    const pid = path.split('/')[3]
    const p = loadStandaloneProviders().find((x) => x.id === pid)
    if (!p) throw new Error('Provider not found')
    clearFailedModels()
    const test = await testStandaloneProvider(p)
    notifyModelsChanged()
    return { ...providersPayload(), test } as T
  }
  if ((path === '/api/command' || path === '/api/say') && method === 'POST') {
    const text = String(body.text || '').trim()
    const images: string[] = Array.isArray(body.images) ? body.images : []
    const hist = loadStandaloneHistory()
    const userMsg: Msg = { type: 'user', text, t: Date.now() / 1000, images: images.length || undefined, thumbs: images.length ? images : undefined }
    st.add(userMsg)
    st.set({ state: 'thinking', status: 'Thinking…' })
    const afterUser = [...hist, userMsg]
    void saveStandaloneHistory(afterUser)  // in the background: the question is on its way meanwhile
    if (!images.length) {
      const memReply = await tryStandaloneMemoryCommand(text)
      if (memReply) {
        const replyMsg: Msg = { type: 'reply', text: memReply, t: Date.now() / 1000, model: 'Memory' }
        st.add(replyMsg)
        void saveStandaloneHistory([...afterUser, replyMsg])
        st.set({ state: 'idle', status: 'Ready' })
        return { ok: true, reply: memReply } as T
      }
    }
    const cut = images.length ? backgroundAsk(text) : null
    if (cut) {  // done on this phone with a free model, with or without an API key
      let replyText = '', thumbs: string[] = []
      try {
        const { cutPicture } = await import('./ondevice')
        for (const im of images.slice(0, 4)) {
          const png = await cutPicture(dataUrlToBlob(im).blob, { color: cut.color, onPct: (p) => st.set({ status: `Getting the free model… ${Math.round(p)}%` }) })
          st.set({ status: 'Removing the background…' })
          thumbs.push(await readAsDataUrl(new File([png], 'cut.png', { type: 'image/png' })))
        }
        replyText = backgroundDone(text, cut.color)
      } catch (e: any) { replyText = String(e?.message || 'The background could not be removed from this picture.') }
      const replyMsg: Msg = { type: 'reply', text: replyText, t: Date.now() / 1000, model: 'On this phone', ...(thumbs.length ? { thumbs } : {}) }
      st.add(replyMsg)
      void saveStandaloneHistory([...afterUser, replyMsg])
      st.set({ state: 'idle', status: 'Ready' })
      return { ok: true, reply: replyText } as T
    }
    const ac = new AbortController()
    _activeCmdAbort = ac
    if (opts.signal) {
      if (opts.signal.aborted) ac.abort()
      else opts.signal.addEventListener('abort', () => ac.abort(), { once: true })
    }
    try {
      const hasCloud = loadStandaloneProviders().some((p) => p.enabled && p.models.length)
      const requestedLocalId = typeof body.model === 'string' && body.model.startsWith('local:') ? body.model.slice(6) : ''
      const wantsImageEdit = IMAGE_EDIT_RE.test(text)
      const useLocalOffline = isNative && (requestedLocalId || isOfflineLocalMode() || body.mode === 'offline' || !hasCloud)
      if (useLocalOffline && !(images.length > 0 && hasCloud && !requestedLocalId && !isOfflineLocalMode() && body.mode !== 'offline')) {
        if (images.length > 0) {
          const replyText = wantsImageEdit
            ? 'On-device local AI models currently support text only and cannot edit photos this way. Removing a background works without a key: write "remove background". For other edits, add a Google Gemini or OpenAI API key in Settings → API Keys (with internet on) to edit images.'
            : 'On-device local AI models currently support text only and cannot inspect photos. Connect online with a vision-capable API key (such as Google Gemini or OpenAI in Settings → API Keys) to analyze images.'
          const replyMsg: Msg = { type: 'reply', text: replyText, t: Date.now() / 1000, model: 'local-guard' }
          st.add(replyMsg)
          void saveStandaloneHistory([...afterUser, replyMsg])
          st.set({ state: 'idle', status: 'Ready (Offline AI)' })
          return { ok: true, reply: replyText } as T
        }
        const sys = `You are FULATO, a helpful, concise private offline AI assistant.${memoryInstruction()} ${languageInstruction()}`
        const localRes = await runLocalOfflineInference(text, hist, sys, requestedLocalId || undefined)
        const cleanLocal = isDegenerateReply(localRes.text)
          ? 'The on-device model returned an unreadable response. Please try rephrasing your message, or switch to another model in the picker.'
          : localRes.text
        const replyMsg: Msg = { type: 'reply', text: cleanLocal, t: Date.now() / 1000, model: localRes.model }
        st.add(replyMsg)
        void saveStandaloneHistory([...afterUser, replyMsg])
        st.set({ state: 'idle', status: 'Ready (Offline AI)' })
        return { ok: true, reply: cleanLocal } as T
      }
      const { provider, candidates } = resolveModel(body.model)
      if (wantsImageEdit) {
        const imgAttempt = await tryAnyProviderImageGen(provider, text, images)
        if (imgAttempt.result) {
          const replyMsg: Msg = {
            type: 'reply',
            text: imgAttempt.result.text,
            t: Date.now() / 1000,
            model: imgAttempt.result.model,
            thumbs: imgAttempt.result.images,
          }
          st.add(replyMsg)
          void saveStandaloneHistory([...afterUser, replyMsg])
          st.set({ state: 'idle', status: 'Ready (API Mode)' })
          return { ok: true, reply: imgAttempt.result.text } as T
        }
        if (images.length > 0) {
          const hasImgProvider = loadStandaloneProviders().some((p) => p.enabled && p.api_key && (p.kind === 'gemini' || p.kind === 'openai'))
          const replyText = hasImgProvider
            ? `Image editing could not complete right now${imgAttempt.error ? ` (${imgAttempt.error})` : ''}. Check your Google Gemini or OpenAI API key quota in Settings → API Keys and try again.`
            : 'This kind of edit needs an image-capable AI provider. Add a Google Gemini or OpenAI API key in Settings → API Keys. Removing a background works without a key: write "remove background".'
          const replyMsg: Msg = { type: 'reply', text: replyText, t: Date.now() / 1000, model: 'image-guard' }
          st.add(replyMsg)
          void saveStandaloneHistory([...afterUser, replyMsg])
          st.set({ state: 'idle', status: 'Ready (API Mode)' })
          return { ok: true, reply: replyText } as T
        }
      }
      let replyText = ''
      let usedModel = candidates[0]?.model || ''
      let lastErr: any = null
      for (const c of candidates) {
        if (ac.signal.aborted) break
        try {
          dropPartial()
          st.set({ partial: '' })
          const raw = await callProviderChat(c.provider, c.model, hist, text, images, undefined, ac.signal, false, (t) => { if (!ac.signal.aborted) addPartial(t) })
          if (ac.signal.aborted) break
          if (isDegenerateReply(raw)) {
            lastErr = new Error(`${c.provider.name} (${c.model}) returned an unreadable response`)
            continue
          }
          replyText = raw
          usedModel = c.model
          lastErr = null
          break
        } catch (err: any) {
          if (ac.signal.aborted || err?.name === 'AbortError') break
          lastErr = err
          const msg = String(err?.message || '')
          if (/\b(429|500|502|503|504|529)\b/.test(msg)) restingModels.set(modelKey(c.provider.id, c.model), Date.now() + 180_000)
          if (/400|403|404|not enabled|not supported|not found|not available|billing|credit/i.test(msg)) {
            markModelFailed(c.provider.id, c.model)
            notifyModelsChanged()
          }
          if (!/400|404|429|50[0-4]|529|not enabled|not supported|not found/i.test(msg)) break
        }
      }
      if (ac.signal.aborted) {
        dropPartial()
        if (_activeCmdAbort === ac) _activeCmdAbort = null
        st.set({ partial: '', state: 'idle', status: 'Ready (API Mode)' })
        return { ok: true, cancelled: true } as T
      }
      dropPartial()
      if (lastErr) throw lastErr
      const replyMsg: Msg = { type: 'reply', text: replyText, t: Date.now() / 1000, model: usedModel }
      st.set({ partial: '' })
      st.add(replyMsg)
      playReceiveSound()
      void saveStandaloneHistory([...afterUser, replyMsg])
      st.set({ state: 'idle', status: 'Ready (API Mode)' })
      return { ok: true, reply: replyText } as T
    } catch (e: any) {
      dropPartial()
      if (ac.signal.aborted || e?.name === 'AbortError') {
        if (_activeCmdAbort === ac) _activeCmdAbort = null
        st.set({ partial: '', state: 'idle', status: 'Ready (API Mode)' })
        return { ok: true, cancelled: true } as T
      }
      st.set({ partial: '', state: 'idle', status: 'Ready (API Mode)' })
      const errMsg: Msg = { type: 'reply', text: `Error: ${e?.message || e}`, t: Date.now() / 1000 }
      st.add(errMsg)
      throw e
    } finally {
      if (_activeCmdAbort === ac) _activeCmdAbort = null
    }
  }
  if (path === '/api/clear' && method === 'POST') {
    const store = loadStandaloneChatStore()
    store.active_id = ''
    saveStandaloneChatStore(store)
    await saveStandaloneHistory([])
    st.set({ msgs: [] })
    return { ok: true } as T
  }
  if (pathname === '/api/chats' && method === 'GET') {
    const q = (reqUrl.searchParams.get('q') || '').trim().toLowerCase()
    const store = loadStandaloneChatStore()
    const threads = store.threads
      .filter((t) => !q || t.title.toLowerCase().includes(q) || t.messages.slice(-12).some((m) => m.text.toLowerCase().includes(q)))
      .map((t) => ({
        id: t.id,
        title: t.title,
        pinned: Boolean(t.pinned),
        updated_at: t.updated_at,
        count: t.messages.length,
        preview: (t.messages[t.messages.length - 1]?.text || '').replace(/\s+/g, ' ').slice(0, 90),
      }))
      .sort((a, b) => Number(b.pinned) - Number(a.pinned) || b.updated_at - a.updated_at)
    return { active_id: store.active_id, threads } as T
  }
  if (pathname === '/api/chats/new' && method === 'POST') {
    const store = loadStandaloneChatStore()
    const now = Date.now() / 1000
    const thread: StandaloneThread = {
      id: Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4),
      title: 'New chat',
      pinned: false,
      created_at: now,
      updated_at: now,
      messages: [],
    }
    store.threads.push(thread)
    store.active_id = thread.id
    saveStandaloneChatStore(store)
    await saveStandaloneHistory([])
    st.set({ msgs: [] })
    return { thread, messages: [] } as T
  }
  if (pathname.startsWith('/api/chats/')) {
    const parts = pathname.split('/').filter(Boolean) // ['api', 'chats', tid, action?]
    const tid = parts[2] || ''
    const action = parts[3] || ''
    const store = loadStandaloneChatStore()
    const idx = store.threads.findIndex((t) => t.id === tid)
    if (idx === -1) throw new Error('Conversation not found.')
    const found = store.threads[idx]
    if (method === 'GET' && !action) return { thread: found, messages: found.messages } as T
    if (method === 'POST' && action === 'activate') {
      store.active_id = tid
      saveStandaloneChatStore(store)
      _vault ??= emptyVault()
      _vault.history = [...found.messages]
      await persistVault()
      st.set({ msgs: [...found.messages] })
      return { thread: found, messages: found.messages } as T
    }
    if (method === 'POST' && action === 'rename') {
      found.title = String(body.title || '').replace(/\s+/g, ' ').trim().slice(0, 60) || 'New chat'
      found.updated_at = Date.now() / 1000
      saveStandaloneChatStore(store)
      return { id: found.id, title: found.title, pinned: found.pinned, updated_at: found.updated_at, count: found.messages.length } as T
    }
    if (method === 'POST' && action === 'pin') {
      found.pinned = Boolean(body.pinned)
      saveStandaloneChatStore(store)
      return { id: found.id, title: found.title, pinned: found.pinned, updated_at: found.updated_at, count: found.messages.length } as T
    }
    if (method === 'DELETE' && !action) {
      const wasActive = store.active_id === tid
      store.threads.splice(idx, 1)
      store.deleted = { ...(store.deleted || {}), [tid]: Date.now() / 1000 }  // the PC deletes it too
      if (wasActive) {
        store.active_id = ''
        await saveStandaloneHistory([])
        st.set({ msgs: [] })
      }
      saveStandaloneChatStore(store)
      return { ok: true, deleted: tid, was_active: wasActive, active_id: store.active_id } as T
    }
  }
  if (pathname === '/api/custom-instructions') {
    const uid = accountId()
    const key = `fulato.custom_instructions.v1.${uid}`
    if (method === 'POST') {
      const next = {
        about_me: String(body?.about_me || '').trim().slice(0, 1500),
        reply_style: String(body?.reply_style || '').trim().slice(0, 1500),
      }
      try { localStorage.setItem(key, JSON.stringify(next)) } catch {}
      return { ok: true, ...next } as T
    }
    try {
      const cur = JSON.parse(localStorage.getItem(key) || '{}')
      return { about_me: String(cur?.about_me || ''), reply_style: String(cur?.reply_style || '') } as T
    } catch {
      return { about_me: '', reply_style: '' } as T
    }
  }
  if (pathname === '/api/prompts' || pathname.startsWith('/api/prompts/')) {
    const uid = accountId()
    const key = `fulato.saved_prompts.v1.${uid}`
    const loadList = (): any[] => { try { const a = JSON.parse(localStorage.getItem(key) || '[]'); return Array.isArray(a) ? a : [] } catch { return [] } }
    const saveList = (a: any[]) => { try { localStorage.setItem(key, JSON.stringify(a.slice(0, 60))) } catch {} }
    if (pathname === '/api/prompts' && method === 'GET') return { prompts: loadList() } as T
    if (pathname === '/api/prompts' && method === 'POST') {
      const title = String(body?.title || '').trim().slice(0, 80)
      const pbody = String(body?.body || '').trim().slice(0, 4000)
      if (!title || !pbody) throw new Error('Title and prompt text are required.')
      const rawSlash = String(body?.slash || title).trim().toLowerCase().replace(/^\/+/, '').replace(/[^a-z0-9_-]+/g, '').slice(0, 24)
      const entry = { id: Math.random().toString(36).slice(2, 12), title, slash: '/' + (rawSlash || 'prompt'), body: pbody, created_at: Math.floor(Date.now() / 1000) }
      const list = [entry, ...loadList().filter((x) => x.id !== body?.id)]
      saveList(list)
      return { ok: true, prompt: entry } as T
    }
    if (method === 'DELETE') {
      const pid = pathname.slice('/api/prompts/'.length)
      saveList(loadList().filter((x) => x.id !== pid))
      return { ok: true, deleted: pid } as T
    }
  }
  if (pathname === '/api/translate/prefs') {
    const uid = accountId()
    const key = `fulato.translate.prefs.v1.${uid}`
    const def = { source: 'auto', target: 'en', recent: ['en', 'bn', 'ar', 'es', 'fr'] }
    let cur = { ...def }
    try {
      const raw = JSON.parse(localStorage.getItem(key) || 'null')
      if (raw && typeof raw === 'object') {
        cur = {
          source: typeof raw.source === 'string' && raw.source ? raw.source : 'auto',
          target: typeof raw.target === 'string' && raw.target && raw.target !== 'auto' ? raw.target : 'en',
          recent: Array.isArray(raw.recent) && raw.recent.length ? raw.recent.slice(0, 8) : def.recent,
        }
      }
    } catch {}
    if (method === 'POST') {
      const src = typeof body.source === 'string' && body.source ? body.source : cur.source
      const tgt = typeof body.target === 'string' && body.target && body.target !== 'auto' ? body.target : cur.target
      const recIn: string[] = Array.isArray(body.recent) ? body.recent : cur.recent
      const recent = [tgt, ...(src !== 'auto' ? [src] : []), ...recIn].filter((v, i, a) => v && v !== 'auto' && a.indexOf(v) === i).slice(0, 8)
      cur = { source: src, target: tgt, recent: recent.length ? recent : def.recent }
      try { localStorage.setItem(key, JSON.stringify(cur)) } catch {}
      return cur as T
    }
    return { ...cur, ocr: { tesseract: false, tesseract_langs: [] }, online: typeof navigator !== 'undefined' ? navigator.onLine : true } as T
  }
  if (pathname === '/api/translate/packs') {
    return {
      ocr_engine: { installed: false, path: '', winget: false },
      argos_runtime: { ready: false },
      ocr: [],
      translate: [],
      standalone: true,
    } as T
  }
  if (pathname === '/api/translate' && method === 'POST') {
    const t0 = performance.now()
    const text = String(body.text || '').trim()
    if (!text) throw new Error('Enter text to translate.')
    const src = String(body.source || 'auto').trim() || 'auto'
    const tgt = String(body.target || 'en').trim()
    if (!tgt || tgt === 'auto') throw new Error('Select a valid target language.')
    if (src !== 'auto' && src.toLowerCase() === tgt.toLowerCase()) {
      return { translation: text, detected: src, mode: 'online', model: 'same', ms: 0 } as T
    }
    const tLabel = String(body.target_name || tgt)
    const sLabel = src === 'auto' ? 'the detected source language' : String(body.source_name || src)
    const sys = 'You are a precise translator. Translate the text faithfully preserving meaning and line breaks. Reply ONLY with valid JSON: {"translation":"<translated text>","detected":"<ISO 639-1 source code>"}'
    const prompt = `Source language: ${sLabel} (${src})\nTarget language: ${tLabel} (${tgt})\n\nTEXT TO TRANSLATE:\n${text.slice(0, 12000)}`
    const parseJson = (raw: string) => {
      const cleaned = raw.replace(/<think>[\s\S]*?<\/think>/g, '').trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '')
      try {
        const j = JSON.parse(cleaned)
        if (j && typeof j === 'object') return j
      } catch {
        const m = cleaned.match(/\{[\s\S]*\}/)
        if (m) {
          try { return JSON.parse(m[0]) } catch {}
        }
      }
      return { translation: cleaned }
    }
    const hasCloud = loadStandaloneProviders().some((p) => p.enabled && p.models.length)
    const requestedLocalId = typeof body.model === 'string' && body.model.startsWith('local:') ? body.model.slice(6) : ''
    if (isNative && (requestedLocalId || isOfflineLocalMode() || !hasCloud)) {
      const localRes = await runLocalOfflineInference(prompt, [], sys, requestedLocalId || undefined)
      const parsed = parseJson(localRes.text)
      const translation = String(parsed.translation || '').trim()
      if (!translation) throw new Error(`Offline model could not translate to ${tLabel}. Try connecting online or another local model.`)
      return {
        translation,
        detected: String(parsed.detected || (src !== 'auto' ? src : '')),
        mode: 'offline',
        model: localRes.model,
        ms: Math.round(performance.now() - t0),
      } as T
    }
    const { candidates } = resolveModel(body.model)
    let rawReply = ''
    let usedModel = candidates[0]?.model || ''
    let lastErr: any = null
    for (const c of candidates) {
      try {
        rawReply = await callProviderChat(c.provider, c.model, [], prompt, [], sys, opts.signal || undefined, true)
        usedModel = c.model
        lastErr = null
        break
      } catch (err: any) {
        lastErr = err
        const msg = String(err?.message || '')
        if (/400|403|404|not enabled|not supported|not found|not available|billing|credit/i.test(msg)) {
          markModelFailed(c.provider.id, c.model)
          notifyModelsChanged()
        }
        if (!/400|404|429|503|not enabled|not supported|not found/i.test(msg)) break
      }
    }
    if (lastErr) throw lastErr
    const parsed = parseJson(rawReply)
    const translation = String(parsed.translation || '').trim()
    if (!translation) throw new Error('The AI model returned an empty translation.')
    return {
      translation,
      detected: String(parsed.detected || (src !== 'auto' ? src : '')),
      mode: 'online',
      model: usedModel,
      ms: Math.round(performance.now() - t0),
    } as T
  }
  if (pathname === '/api/translate/image' && method === 'POST') {
    const t0 = performance.now()
    const image = String(body.image || '').trim()
    if (!image) throw new Error('No image was provided.')
    const dataUrl = image.startsWith('data:') ? image : `data:image/jpeg;base64,${image}`
    if (typeof navigator !== 'undefined' && !navigator.onLine) {
      throw new Error('Offline image OCR is not available on this device alone. Connect online or pair with your FULATO PC engine.')
    }
    const hasCloud = loadStandaloneProviders().some((p) => p.enabled && p.models.length)
    if (!hasCloud) {
      throw new Error('Image translation needs a vision-capable online API key in Settings -> API Keys.')
    }
    const src = String(body.source || 'auto').trim() || 'auto'
    const tgt = String(body.target || 'en').trim()
    const tLabel = String(body.target_name || tgt)
    const sLabel = src === 'auto' ? 'the detected language' : String(body.source_name || src)
    const sys = 'You are an exact OCR and translation assistant. Copy all visible text faithfully without inventing words, and translate it. Reply ONLY with valid JSON: {"original":"<extracted text>","translation":"<translated text>","detected":"<ISO 639-1 code>"}'
    const prompt = `Source language hint: ${sLabel} (${src})\nTarget language: ${tLabel} (${tgt})\nExtract text from this image and translate it.`
    const { candidates } = resolveModel(body.model)
    const visionSet = new Set(allStandaloneModels().filter((m) => m.vision).map((m) => m.value.slice(4)))
    const ordered = [...candidates].sort((a, b) => Number(visionSet.has(`${b.provider.id}/${b.model}`)) - Number(visionSet.has(`${a.provider.id}/${a.model}`)))
    let rawReply = ''
    let usedModel = ordered[0]?.model || ''
    let lastErr: any = null
    for (const c of ordered) {
      try {
        rawReply = await callProviderChat(c.provider, c.model, [], prompt, [dataUrl], sys, opts.signal || undefined, true)
        usedModel = c.model
        lastErr = null
        break
      } catch (err: any) {
        lastErr = err
        if (!/400|404|429|503|not enabled|not supported|not found/i.test(String(err?.message || ''))) break
      }
    }
    if (lastErr) throw lastErr
    const cleaned = rawReply.replace(/<think>[\s\S]*?<\/think>/g, '').trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '')
    let parsed: any = { translation: cleaned }
    try { parsed = JSON.parse(cleaned) } catch {
      const m = cleaned.match(/\{[\s\S]*\}/)
      if (m) try { parsed = JSON.parse(m[0]) } catch {}
    }
    const original = String(parsed.original || '').trim()
    const translation = String(parsed.translation || '').trim()
    if (!original && !translation) throw new Error('No readable text was found in this image.')
    return {
      original,
      translation: translation || original,
      detected: String(parsed.detected || (src !== 'auto' ? src : '')),
      mode: 'online',
      model: usedModel,
      ocr_engine: 'vision',
      ms: Math.round(performance.now() - t0),
    } as T
  }
  if (path === '/api/schedule' && method === 'GET') {
    return { items: [], notes: [], telegram: { ready: false, chats: [], default: '' } } as T
  }
  if (path.startsWith('/api/schedule') || path.startsWith('/api/notes') || path.startsWith('/api/skills') || path.startsWith('/api/agents') || path.startsWith('/api/tasks')) {
    return { ok: true, items: [], notes: [], skills: [], agents: [], tasks: [], telegram: { ready: false, chats: [], default: '' } } as T
  }
  return { ok: true } as T
}

/** Pilot's own choice. "auto" is the quickest suitable model of the keys given here, never the heavier chat model. */
const PILOT_KINDS = ['gemini', 'groq', 'openai', 'cerebras', 'anthropic', 'mistral', 'openrouter', 'xai', 'deepseek']
export function getActiveStandalonePilotConfig(requestedModel?: string): {
  providerKind: string
  apiKey: string
  baseUrl: string
  model: string
  models: string[]
} | null {
  try {
    const provs = loadStandaloneProviders().filter((p) => p.enabled && p.api_key && p.models.length)
    const quick = (p: StandaloneProvider) => orderForSpeed(p.kind, filterModelsForKind(p.kind, p.models)).filter((m) => !failedModels.has(modelKey(p.id, m)))
    let p: StandaloneProvider | undefined, own = ''
    if (requestedModel && requestedModel !== 'auto') {
      const asked = resolveModel(requestedModel)
      p = asked.provider
      own = asked.model
    } else {
      const place = (k: string) => { const i = PILOT_KINDS.indexOf(k); return i < 0 ? PILOT_KINDS.length : i }
      p = provs.filter((x) => quick(x).length).sort((a, b) => place(a.kind) - place(b.kind))[0]
    }
    if (!p?.api_key) return null
    const models = [...new Set([...(own ? [own] : []), ...quick(p)])].slice(0, 5)
    if (!models.length) return null
    return { providerKind: p.kind || 'openai', apiKey: p.api_key, baseUrl: p.base_url || '', model: models[0], models }
  } catch {
    return null
  }
}
