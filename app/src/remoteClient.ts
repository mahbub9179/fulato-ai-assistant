/** End-to-end encrypted Phone-to-PC remote command client (Task T7).
 *  Wire-compatible with Python `assistant/remote_relay.py` (AES-256-GCM + AAD = device_id).
 *  The shared secret is kept in memory only and never persisted to plaintext localStorage.
 */

export type RemoteEnvelope = {
  v: 1
  device_id: string
  nonce_b64: string
  ciphertext_b64: string
}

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

function randomReqId(): string {
  const b = crypto.getRandomValues(new Uint8Array(8))
  return Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('')
}

async function importSecretKey(secretB64: string): Promise<CryptoKey> {
  const raw = fromB64(secretB64.trim())
  if (raw.length !== 32) {
    throw new Error('Invalid pairing key (expected 256-bit base64 key).')
  }
  return crypto.subtle.importKey('raw', raw as BufferSource, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
}

export async function encryptRemoteCommand(
  deviceId: string,
  secretB64: string,
  cmd: string,
  args: Record<string, unknown> = {},
): Promise<RemoteEnvelope> {
  const key = await importSecretKey(secretB64)
  const nonce = crypto.getRandomValues(new Uint8Array(12))
  const aad = new TextEncoder().encode(deviceId)
  const payload = {
    req_id: randomReqId(),
    ts: Date.now() / 1000,
    cmd: cmd.trim(),
    args,
  }
  const plain = new TextEncoder().encode(JSON.stringify(payload))
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce, additionalData: aad }, key, plain))
  return {
    v: 1,
    device_id: deviceId,
    nonce_b64: toB64(nonce),
    ciphertext_b64: toB64(ct),
  }
}

export async function decryptRemoteResponse(secretB64: string, envelope: RemoteEnvelope): Promise<any> {
  if (!envelope || envelope.v !== 1) throw new Error('Unsupported remote response envelope.')
  const key = await importSecretKey(secretB64)
  const nonce = fromB64(String(envelope.nonce_b64 || ''))
  const ct = fromB64(String(envelope.ciphertext_b64 || ''))
  const aad = new TextEncoder().encode(String(envelope.device_id || ''))
  const plain = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: nonce as BufferSource, additionalData: aad },
    key,
    ct as BufferSource,
  )
  return JSON.parse(new TextDecoder().decode(plain))
}

export async function sendRemoteCommand(
  pcUrl: string,
  deviceId: string,
  secretB64: string,
  cmd: string,
  args: Record<string, unknown> = {},
): Promise<any> {
  const base = pcUrl.trim().replace(/\/+$/, '')
  if (!/^https?:\/\/[^/\s]+/i.test(base)) {
    throw new Error('Enter a valid PC address (e.g. https://192.168.1.10:8766).')
  }
  const env = await encryptRemoteCommand(deviceId.trim(), secretB64.trim(), cmd, args)
  const resp = await fetch(`${base}/api/remote/dispatch`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(env),
  })
  const body = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    throw new Error(String(body?.error || `Remote PC returned HTTP ${resp.status}`))
  }
  const dec = await decryptRemoteResponse(secretB64.trim(), body as RemoteEnvelope)
  return dec?.result ?? dec
}
