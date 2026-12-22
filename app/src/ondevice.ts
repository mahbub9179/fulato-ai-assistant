/** Small free AI models that run on the phone itself (ONNX Runtime, MIT). A model is fetched only when the user asks for
 *  something that needs it, from a pinned revision, checked by SHA-256, and kept on this phone. Pictures never leave it. */
import type * as Ort from 'onnxruntime-web/wasm'

export type ModelFile = { id: string; name: string; url: string; sha: string; size: number; license: string }
export const MODELS = {
  cutout: {
    id: 'u2netp', name: 'U-2-Net small', license: 'Apache-2.0', size: 4574861,
    url: 'https://huggingface.co/BritishWerewolf/U-2-Netp/resolve/7112208dbac3a3642496c8d54e2f0f9bb3dc1dc8/onnx/model.onnx',
    sha: '309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8',
  },
} satisfies Record<string, ModelFile>

// ------------------------------------------------------------------ files
let dbP: Promise<IDBDatabase> | null = null
const db = () => (dbP ??= new Promise((ok, no) => {
  const r = indexedDB.open('fulato-models', 1)
  r.onupgradeneeded = () => r.result.createObjectStore('files')
  r.onsuccess = () => ok(r.result)
  r.onerror = () => { dbP = null; no(r.error) }
}))
async function store<T>(mode: IDBTransactionMode, f: (s: IDBObjectStore) => IDBRequest): Promise<T> {
  const tx = (await db()).transaction('files', mode), r = f(tx.objectStore('files'))
  return new Promise((ok, no) => {
    tx.oncomplete = () => ok(r.result as T)
    tx.onerror = tx.onabort = () => no(new Error('The phone is out of storage. Free some space and try again.'))
  })
}
export const hasModel = async (m: ModelFile) => (await store<number>('readonly', (s) => s.count(m.sha))) > 0
export const dropModel = (m: ModelFile) => store('readwrite', (s) => s.delete(m.sha))

const loading = new Map<string, Promise<ArrayBuffer>>()
/** The model's bytes: from this phone, or downloaded once and checked. */
export function modelFile(m: ModelFile, onPct?: (p: number) => void, signal?: AbortSignal): Promise<ArrayBuffer> {
  const had = loading.get(m.sha)
  if (had) return had
  const job = (async () => {
    const kept = await store<ArrayBuffer | undefined>('readonly', (s) => s.get(m.sha))
    if (kept) return kept
    const r = await fetch(m.url, { signal }).catch((e) => { if (signal?.aborted) throw e; throw new Error(`Connect to the internet once to get the free model (${mb(m.size)} MB).`) })
    if (!r.ok || !r.body) throw new Error(`The model could not be downloaded (${r.status}). Try again later.`)
    const buf = new Uint8Array(m.size), rd = r.body.getReader()
    let n = 0
    for (;;) {
      const { done, value } = await rd.read()
      if (done) break
      if (n + value.length > m.size) { void rd.cancel(); n = -1; break }
      buf.set(value, n); n += value.length; onPct?.((n / m.size) * 100)
    }
    const sum = n === m.size ? [...new Uint8Array(await crypto.subtle.digest('SHA-256', buf))].map((b) => b.toString(16).padStart(2, '0')).join('') : ''
    if (sum !== m.sha) throw new Error('The downloaded model is damaged, so it was not used. Try again.')
    await store('readwrite', (s) => s.put(buf.buffer, m.sha))
    return buf.buffer
  })().finally(() => loading.delete(m.sha))
  loading.set(m.sha, job)
  return job
}
export const mb = (n: number) => (n < 10e6 ? (n / 1048576).toFixed(1) : String(Math.round(n / 1048576)))

// ------------------------------------------------------------------ running them
let ortP: Promise<typeof Ort> | null = null
export const ort = () => (ortP ??= (async () => {
  const [o, w] = await Promise.all([import('onnxruntime-web/wasm'), import('onnxruntime-web/ort-wasm-simd-threaded.wasm?url')])
  o.env.wasm.numThreads = globalThis.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 1) : 1
  o.env.wasm.wasmPaths = { wasm: new URL(w.default, document.baseURI).href }
  o.env.logLevel = 'error'
  return o
})().catch((e) => { ortP = null; throw e }))

const live = new Map<string, { s: Promise<Ort.InferenceSession>; timer: number; busy: number }>()
/** Runs `f` with a model that is ready; the model leaves memory a minute after its last use. */
export async function withModel<T>(m: ModelFile, f: (s: Ort.InferenceSession, o: typeof Ort) => Promise<T>, onPct?: (p: number) => void, signal?: AbortSignal): Promise<T> {
  let e = live.get(m.sha)
  if (!e) {
    e = { timer: 0, busy: 0, s: (async () => { const b = await modelFile(m, onPct, signal); return (await ort()).InferenceSession.create(new Uint8Array(b), { executionProviders: ['wasm'], graphOptimizationLevel: 'all' }) })() }
    live.set(m.sha, e)
    e.s.catch(() => live.delete(m.sha))
  }
  clearTimeout(e.timer); e.busy++
  try { return await f(await e.s, await ort()) } finally {
    if (!--e.busy) e.timer = window.setTimeout(() => { live.delete(m.sha); void e!.s.then((s) => s.release()).catch(() => {}) }, 60_000)
  }
}

// ------------------------------------------------------------------ background removal
const N = 320
const canvas = (w: number, h: number) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c }
const ctx = (c: HTMLCanvasElement) => c.getContext('2d', { willReadFrequently: true })!
/** Where the subject is, as a 320 × 320 mask (0 to 1). */
export async function subjectMask(src: CanvasImageSource, onPct?: (p: number) => void, signal?: AbortSignal): Promise<Float32Array> {
  const c = canvas(N, N), x = ctx(c)
  x.fillStyle = '#fff'; x.fillRect(0, 0, N, N); x.imageSmoothingQuality = 'high'; x.drawImage(src, 0, 0, N, N)
  const d = x.getImageData(0, 0, N, N).data, t = new Float32Array(3 * N * N)
  let top = 1
  for (let i = 0; i < d.length; i++) if (i % 4 < 3 && d[i] > top) top = d[i]
  const mean = [0.485, 0.456, 0.406], sd = [0.229, 0.224, 0.225]
  for (let i = 0; i < N * N; i++) for (let k = 0; k < 3; k++) t[k * N * N + i] = (d[i * 4 + k] / top - mean[k]) / sd[k]
  return withModel(MODELS.cutout, async (s, o) => {
    const r = await s.run({ [s.inputNames[0]]: new o.Tensor('float32', t, [1, 3, N, N]) }, [s.outputNames[0]])
    const a = r[s.outputNames[0]].data as Float32Array
    let lo = Infinity, hi = -Infinity
    for (const v of a) { if (v < lo) lo = v; if (v > hi) hi = v }
    const out = new Float32Array(a.length), q = Math.max(1e-6, hi - lo)
    for (let i = 0; i < a.length; i++) { const v = Math.min(1, Math.max(0, ((a[i] - lo) / q - 0.08) / 0.84)); out[i] = v * v * (3 - 2 * v) }  // clean edges
    return out
  }, onPct, signal)
}
/** Draws `src` on `c` with everything but the subject see-through. */
export function applyMask(c: HTMLCanvasElement, src: CanvasImageSource, mask: Float32Array) {
  const m = canvas(N, N), mx = ctx(m), im = mx.createImageData(N, N)
  for (let i = 0; i < mask.length; i++) im.data[i * 4 + 3] = Math.round(mask[i] * 255)
  mx.putImageData(im, 0, 0)
  const x = ctx(c)
  x.save(); x.clearRect(0, 0, c.width, c.height); x.imageSmoothingEnabled = true; x.imageSmoothingQuality = 'high'
  x.drawImage(m, 0, 0, c.width, c.height); x.globalCompositeOperation = 'source-in'; x.drawImage(src, 0, 0, c.width, c.height); x.restore()
}
/** The picture without its background: see-through, or on one colour. */
export async function cutPicture(src: Blob, o: { max?: number; color?: string; onPct?: (p: number) => void } = {}): Promise<Blob> {
  const b = await createImageBitmap(src).catch(() => { throw new Error("That picture can't be opened on this phone.") })
  try {
    const mask = await subjectMask(b, o.onPct)
    if (mask.reduce((a, v) => a + v, 0) / mask.length < 0.004) throw new Error('No clear person or object was found in this picture.')
    const k = Math.min(1, (o.max || 4096) / Math.max(b.width, b.height)), c = canvas(Math.max(1, Math.round(b.width * k)), Math.max(1, Math.round(b.height * k)))
    applyMask(c, b, mask)
    if (o.color) { const x = ctx(c); x.globalCompositeOperation = 'destination-over'; x.fillStyle = o.color; x.fillRect(0, 0, c.width, c.height) }
    return await new Promise<Blob>((ok, no) => c.toBlob((r) => (r ? ok(r) : no(new Error('The phone ran out of memory for this picture.'))), 'image/png'))
  } finally { b.close() }
}
