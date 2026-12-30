/** Zero-knowledge AES-256-GCM sync envelope client (Task T1).
 *  Wire-compatible with Python `assistant/sync.py` so PC and Android exchange
 *  encrypted memory & preference bundles seamlessly without ever exposing passphrases.
 */
import { api, isStandaloneConn, post, useStore } from './api'

export type SyncEnvelope = {
  v: 1
  kdf: 'pbkdf2-sha256'
  iter: number
  salt: string
  nonce: string
  ciphertext: string
  updated_at: number
}

const PBKDF2_ITERS = 120000

function toB64(bytes: Uint8Array): string {
  let s = ''
  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i])
  return btoa(s)
}

function fromB64(b64: string): Uint8Array {
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}

async function deriveKey(passphrase: string, salt: Uint8Array, iterations = PBKDF2_ITERS): Promise<CryptoKey> {
  if (!passphrase || passphrase.length < 8) {
    throw new Error('Sync passphrase must be at least 8 characters.')
  }
  const mat = await crypto.subtle.importKey('raw', new TextEncoder().encode(passphrase), 'PBKDF2', false, ['deriveKey'])
  return crypto.subtle.deriveKey(
    { name: 'PBKDF2', salt: salt as BufferSource, iterations, hash: 'SHA-256' },
    mat,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt'],
  )
}

export async function encryptSyncEnvelope(payload: Record<string, unknown>, passphrase: string): Promise<SyncEnvelope> {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  const nonce = crypto.getRandomValues(new Uint8Array(12))
  const key = await deriveKey(passphrase, salt, PBKDF2_ITERS)
  const raw = new TextEncoder().encode(JSON.stringify(payload))
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce }, key, raw))
  return {
    v: 1,
    kdf: 'pbkdf2-sha256',
    iter: PBKDF2_ITERS,
    salt: toB64(salt),
    nonce: toB64(nonce),
    ciphertext: toB64(ct),
    updated_at: Date.now() / 1000,
  }
}

export async function decryptSyncEnvelope(envelope: SyncEnvelope, passphrase: string): Promise<Record<string, any>> {
  if (!envelope || envelope.v !== 1) throw new Error('Unsupported sync package format.')
  const iters = Number(envelope.iter || PBKDF2_ITERS)
  if (!Number.isFinite(iters) || iters < 50000 || iters > 1000000) {
    throw new Error('Invalid key derivation parameters.')
  }
  const salt = fromB64(String(envelope.salt || ''))
  const nonce = fromB64(String(envelope.nonce || ''))
  const ct = fromB64(String(envelope.ciphertext || ''))
  const key = await deriveKey(passphrase, salt, iters)
  try {
    const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: nonce as BufferSource }, key, ct as BufferSource)
    return JSON.parse(new TextDecoder().decode(plain))
  } catch {
    throw new Error('Wrong sync passphrase or corrupted sync package.')
  }
}

export async function exportSyncEnvelope(
  passphrase: string,
  opts: { includeMemory?: boolean; includePrefs?: boolean } = {},
): Promise<SyncEnvelope> {
  const includeMemory = opts.includeMemory !== false
  const includePrefs = opts.includePrefs !== false
  if (isStandaloneConn(useStore.getState().conn)) {
    const mem = includeMemory ? await api<{ items: string[]; paused?: boolean }>('/api/memory') : { items: [], paused: undefined }
    const st = includePrefs ? await api<{ reply_language?: string }>('/api/settings') : { reply_language: undefined }
    return encryptSyncEnvelope(
      {
        schema: 1,
        exported_at: Date.now() / 1000,
        memories: mem.items || [],
        memory_paused: typeof mem.paused === 'boolean' ? mem.paused : null,
        reply_language: st.reply_language ?? null,
      },
      passphrase,
    )
  }
  const res = await post('/api/sync/export', { passphrase, include_memory: includeMemory, include_prefs: includePrefs })
  return res.envelope as SyncEnvelope
}

export async function importSyncEnvelope(
  envelope: SyncEnvelope,
  passphrase: string,
): Promise<{ memories_added: number; total_memories: number }> {
  if (isStandaloneConn(useStore.getState().conn)) {
    const data = await decryptSyncEnvelope(envelope, passphrase)
    const incoming = Array.isArray(data.memories) ? data.memories : []
    let added = 0
    const before = (await api<{ items: string[] }>('/api/memory')).items || []
    const seen = new Set(before.map((x) => x.trim().toLowerCase()))
    for (const item of incoming) {
      if (typeof item !== 'string') continue
      const clean = item.trim()
      if (!clean || seen.has(clean.toLowerCase())) continue
      try {
        await post('/api/memory/add', { text: clean })
        seen.add(clean.toLowerCase())
        added++
      } catch {
        // Skip invalid or secret items silently
      }
    }
    if (typeof data.memory_paused === 'boolean') {
      await post('/api/memory/toggle', { paused: data.memory_paused })
    }
    if (typeof data.reply_language === 'string' && data.reply_language.trim()) {
      await post('/api/settings', { reply_language: data.reply_language.trim() })
    }
    const after = (await api<{ items: string[] }>('/api/memory')).items || []
    return { memories_added: added, total_memories: after.length }
  }
  return post('/api/sync/import', { passphrase, envelope })
}
