/** Standalone API-key mode (for Android phones or browsers without a PC localhost).
 *  Connects directly over HTTPS to Free or Paid AI providers (NVIDIA NIM, Gemini, Groq,
 *  OpenRouter, GitHub Models, SambaNova, Cerebras, Mistral, Hugging Face, Anthropic Claude,
 *  OpenAI, DeepSeek, xAI Grok, Perplexity, Together, Fireworks).
 */
import { DEFAULT_SITE, Msg, useStore } from './api'
import { cloudRefresh, cloudResetPassword, CloudSession, cloudSignIn, cloudSignOut, cloudSignUp, cloudUpdateProfile } from './cloudAuth'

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
  nvidia: {
    name: 'NVIDIA NIM',
    base_url: 'https://integrate.api.nvidia.com/v1',
    key_url: 'https://build.nvidia.com/settings/api-keys',
    tier: 'free',
    note: 'Free credits: DeepSeek, Llama, Qwen, Nemotron & Mistral models',
  },
  gemini: {
    name: 'Google Gemini (AI Studio)',
    base_url: 'https://generativelanguage.googleapis.com/v1beta/openai',
    key_url: 'https://aistudio.google.com/apikey',
    tier: 'free',
    note: 'Free tier: Gemini Flash & Pro models (with vision)',
  },
  groq: {
    name: 'Groq',
    base_url: 'https://api.groq.com/openai/v1',
    key_url: 'https://console.groq.com/keys',
    tier: 'free',
    note: 'Free tier: ultra-fast Llama, Qwen & Gemma models',
  },
  openrouter: {
    name: 'OpenRouter',
    base_url: 'https://openrouter.ai/api/v1',
    key_url: 'https://openrouter.ai/keys',
    tier: 'free',
    note: 'Many free models (:free) plus Claude, GPT & Gemini',
  },
  github: {
    name: 'GitHub Models',
    base_url: 'https://models.inference.ai.azure.com',
    key_url: 'https://github.com/settings/tokens',
    tier: 'free',
    note: 'Free with GitHub account: GPT-4o, Llama, DeepSeek & Phi',
  },
  sambanova: {
    name: 'SambaNova Cloud',
    base_url: 'https://api.sambanova.ai/v1',
    key_url: 'https://cloud.sambanova.ai/apis',
    tier: 'free',
    note: 'Free tier: fast DeepSeek & Llama models',
  },
  cerebras: {
    name: 'Cerebras',
    base_url: 'https://api.cerebras.ai/v1',
    key_url: 'https://cloud.cerebras.ai/platform',
    tier: 'free',
    note: 'Free tier: ultra-fast Llama & Qwen models',
  },
  mistral: {
    name: 'Mistral',
    base_url: 'https://api.mistral.ai/v1',
    key_url: 'https://console.mistral.ai/api-keys',
    tier: 'free',
    note: 'Free experiment plan: Mistral & Codestral models',
  },
  huggingface: {
    name: 'Hugging Face',
    base_url: 'https://router.huggingface.co/v1',
    key_url: 'https://huggingface.co/settings/tokens',
    tier: 'free',
    note: 'Free tier: open-source Llama, Qwen & Gemma models',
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
  anthropic: ['claude-sonnet-4-20250514', 'claude-3-7-sonnet-latest', 'claude-3-5-haiku-latest'],
}

const VISION_HINTS = [
  'claude-3', 'claude-sonnet', 'claude-opus', 'claude-haiku',
  'gpt-4o', 'gpt-4.1', 'gpt-5', 'gemini-', 'llama-4', 'qwen2.5-vl', 'qwen3-vl', 'grok-2-vision', 'grok-4', 'pixtral',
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
  accounts: StandaloneAccount[]
  activeSession: string
  activeUserId: string
  cloudSession: CloudSession | null
}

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
  return { providers: [], history: [], defaultModel: '', accounts: [], activeSession: '', activeUserId: '', cloudSession: null }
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
      const { iv, ct } = JSON.parse(raw) as { iv: string; ct: string }
      const key = await getVaultKey()
      const plainBuf = await crypto.subtle.decrypt(
        { name: 'AES-GCM', iv: fromB64(iv) as BufferSource },
        key,
        fromB64(ct) as BufferSource,
      )
      const parsed = JSON.parse(new TextDecoder().decode(plainBuf))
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
        }
      }
    } catch {
      _vault = emptyVault()
    }
  })()
  await _vaultReady
}

function maskKey(k: string): string {
  return k && k.length > 10 ? `${k.slice(0, 4)}…${k.slice(-4)}` : k ? 'set' : ''
}

export function loadStandaloneProviders(): StandaloneProvider[] {
  return _vault ? [..._vault.providers] : []
}

async function persistVault(): Promise<void> {
  if (!_vault) return
  try {
    const key = await getVaultKey()
    const iv = crypto.getRandomValues(new Uint8Array(12))
    const encoded = new TextEncoder().encode(JSON.stringify(_vault))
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

export function loadStandaloneHistory(): Msg[] {
  return _vault ? [..._vault.history] : []
}

async function saveStandaloneHistory(msgs: Msg[]): Promise<void> {
  _vault ??= emptyVault()
  _vault.history = msgs.slice(-80).map((m) => ({
    type: m.type === 'user' ? 'user' : 'reply',
    text: String(m.text || ''),
    t: Number(m.t || 0),
    ...(m.model ? { model: String(m.model) } : {}),
  }))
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

function isFreeModel(kind: string, modelId: string): boolean {
  if (kind === 'openrouter') return modelId.toLowerCase().includes(':free')
  return STANDALONE_PRESETS[kind]?.tier === 'free'
}

function isVisionModel(modelId: string): boolean {
  const low = modelId.toLowerCase()
  return VISION_HINTS.some((h) => low.includes(h))
}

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
      models = [...set].sort().slice(0, 400)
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
    const preferred = test.models.find((m) => isFreeModel(kind, m)) || test.models[0]
    await setDefaultModel(`api:${p.id}/${preferred}`)
  }
  return { ok: test.ok, id: p.id, models: test.models, error: test.error }
}

function allStandaloneModels() {
  const out: any[] = []
  for (const p of loadStandaloneProviders()) {
    if (!p.enabled) continue
    for (const m of p.models) {
      const free = isFreeModel(p.kind, m)
      out.push({
        value: `api:${p.id}/${m}`,
        label: m,
        group: free ? 'Free Models' : p.name,
        provider: p.name,
        free,
        vision: isVisionModel(m),
        online: true,
        status: 'ready',
      })
    }
  }
  return out
}

function resolveModel(requested?: string): { provider: StandaloneProvider; model: string; full: string } {
  const provs = loadStandaloneProviders().filter((p) => p.enabled && p.models.length)
  if (!provs.length) throw new Error('No API key configured. Open Settings -> API Keys to add one.')
  const chosen = requested && requested !== 'auto' ? requested : (getDefaultModel() || `api:${provs[0].id}/${provs[0].models[0]}`)
  if (chosen.startsWith('api:')) {
    const rest = chosen.slice(4)
    const slash = rest.indexOf('/')
    const pid = rest.slice(0, slash)
    const name = rest.slice(slash + 1)
    const p = provs.find((x) => x.id === pid)
    if (p) return { provider: p, model: name, full: chosen }
  }
  return { provider: provs[0], model: provs[0].models[0], full: `api:${provs[0].id}/${provs[0].models[0]}` }
}

async function callProviderChat(p: StandaloneProvider, model: string, history: Msg[], text: string, images: string[]): Promise<string> {
  const recent = history.slice(-16)
  if (p.kind === 'anthropic') {
    const messages: any[] = recent.map((m) => ({
      role: m.type === 'user' ? 'user' : 'assistant',
      content: m.text,
    }))
    if (images.length) {
      const blocks: any[] = images.map((b64) => ({
        type: 'image',
        source: { type: 'base64', media_type: 'image/jpeg', data: b64 },
      }))
      blocks.push({ type: 'text', text: text || 'What is in this picture?' })
      messages.push({ role: 'user', content: blocks })
    } else {
      messages.push({ role: 'user', content: text })
    }
    const r = await fetch(`${p.base_url}/messages`, {
      method: 'POST',
      headers: headersFor(p),
      body: JSON.stringify({
        model,
        system: 'You are FULATO, a helpful, concise private AI assistant. Reply in the same language the user writes in.',
        messages,
        max_tokens: 2048,
      }),
    })
    if (!r.ok) throw new Error(`${p.name} error ${r.status}: ${(await r.text()).slice(0, 220)}`)
    const j = await r.json()
    return (j.content || []).filter((b: any) => b.type === 'text').map((b: any) => b.text).join('') || '(empty reply)'
  }

  const messages: any[] = [
    { role: 'system', content: 'You are FULATO, a helpful, concise private AI assistant. Reply in the same language the user writes in.' },
    ...recent.map((m) => ({ role: m.type === 'user' ? 'user' : 'assistant', content: m.text })),
  ]
  if (images.length) {
    messages.push({
      role: 'user',
      content: [
        { type: 'text', text: text || 'What is in this picture?' },
        ...images.map((b64) => ({ type: 'image_url', image_url: { url: `data:image/jpeg;base64,${b64}` } })),
      ],
    })
  } else {
    messages.push({ role: 'user', content: text })
  }
  const r = await fetch(`${p.base_url}/chat/completions`, {
    method: 'POST',
    headers: headersFor(p),
    body: JSON.stringify({ model, messages, max_tokens: 2048, temperature: 0.4 }),
  })
  if (!r.ok) throw new Error(`${p.name} error ${r.status}: ${(await r.text()).slice(0, 220)}`)
  const j = await r.json()
  return j?.choices?.[0]?.message?.content || '(empty reply)'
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

export async function standaloneApi<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  await initStandaloneVault()
  const method = (opts.method || 'GET').toUpperCase()
  const body = typeof opts.body === 'string' && opts.body ? JSON.parse(opts.body) : {}
  const st = useStore.getState()

  if (path === '/api/ping') return { ok: true } as T
  if (path === '/api/site') return { ...DEFAULT_SITE, signup_open: true } as T
  if (path === '/api/auth/me') {
    _vault ??= emptyVault()
    if (_vault.cloudSession?.user) {
      const now = Math.floor(Date.now() / 1000)
      if (_vault.cloudSession.expires_at && now >= _vault.cloudSession.expires_at && _vault.cloudSession.refresh_token) {
        const refreshed = await cloudRefresh(_vault.cloudSession.refresh_token)
        if (refreshed) {
          _vault.cloudSession = refreshed
          await persistVault()
        }
      }
      return { user: _vault.cloudSession.user } as T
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
  if (path === '/api/memory') return { items: [] } as T
  if (path === '/api/settings') {
    return {
      name: 'FULATO', pc_access: false, pc_access_locked: false, call_names: [], allow_commands: false,
      companion: false, companion_minutes: 0, screen_helper: false, screen_minutes: 0, user_title: '',
      mode: 'online', lan: false, llm: '', en_voice: '', voice_rate: 1, voice_gain: 1,
      premium_voice: false, mic_on: false, online: { llm: getDefaultModel() },
      choices: { en_voices: [], online_voices: { bn: [], en: [] }, models: [], api_models: allStandaloneModels() },
    } as T
  }
  if (path === '/api/ws/info') {
    const models = allStandaloneModels()
    const main = models[0]?.label || 'Add API key'
    return {
      models: [{ value: 'auto', label: 'Auto', group: 'Recommended', note: `Uses ${main}` }, ...models],
      online: true,
      main,
    } as T
  }
  if (path === '/api/ws/models/check') return { ok: true } as T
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
    return { ...providersPayload(), id: pid, test } as T
  }
  if (path.startsWith('/api/providers/') && method === 'DELETE') {
    const pid = path.split('/')[3]
    await saveStandaloneProviders(loadStandaloneProviders().filter((x) => x.id !== pid))
    return providersPayload() as T
  }
  if (path.startsWith('/api/providers/') && path.endsWith('/test')) {
    const pid = path.split('/')[3]
    const p = loadStandaloneProviders().find((x) => x.id === pid)
    if (!p) throw new Error('Provider not found')
    const test = await testStandaloneProvider(p)
    return { ...providersPayload(), test } as T
  }
  if (path === '/api/say' && method === 'POST') {
    const text = String(body.text || '').trim()
    const images: string[] = Array.isArray(body.images) ? body.images : []
    const hist = loadStandaloneHistory()
    const userMsg: Msg = { type: 'user', text, t: Date.now() / 1000, images: images.length || undefined }
    st.add(userMsg)
    st.set({ state: 'thinking', status: 'Thinking…' })
    const afterUser = [...hist, userMsg]
    await saveStandaloneHistory(afterUser)
    try {
      const { provider, model } = resolveModel(body.model)
      const replyText = await callProviderChat(provider, model, hist, text, images)
      const replyMsg: Msg = { type: 'reply', text: replyText, t: Date.now() / 1000, model }
      st.add(replyMsg)
      await saveStandaloneHistory([...afterUser, replyMsg])
      st.set({ state: 'idle', status: 'Ready (API Mode)' })
      return { ok: true, reply: replyText } as T
    } catch (e: any) {
      st.set({ state: 'idle', status: 'Ready (API Mode)' })
      const errMsg: Msg = { type: 'reply', text: `Error: ${e?.message || e}`, t: Date.now() / 1000 }
      st.add(errMsg)
      throw e
    }
  }
  if (path === '/api/clear' && method === 'POST') {
    await saveStandaloneHistory([])
    st.set({ msgs: [] })
    return { ok: true } as T
  }
  if (path === '/api/schedule' && method === 'GET') {
    return { items: [], notes: [], telegram: { ready: false, chats: [], default: '' } } as T
  }
  if (path.startsWith('/api/schedule') || path.startsWith('/api/notes') || path.startsWith('/api/skills') || path.startsWith('/api/agents') || path.startsWith('/api/tasks')) {
    return { ok: true, items: [], notes: [], skills: [], agents: [], tasks: [], telegram: { ready: false, chats: [], default: '' } } as T
  }
  return { ok: true } as T
}
