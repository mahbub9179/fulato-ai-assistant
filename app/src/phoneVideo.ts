/** Video Studio for a phone without a PC: projects, preview and export, all on the phone. Nothing is uploaded.
 *  Videos are decoded and encoded by the phone's own video chip (WebCodecs) through mediabunny. */
import { Capacitor, registerPlugin } from '@capacitor/core'

export type Look = { bright: number; contrast: number; sat: number; warm: number }
export type Clip = {
  id: string; media: string; kind: 'video' | 'image'; in: number; out: number; speed: number; volume: number
  fit: 'fill' | 'fit'; look: Look; fade: boolean
}
export type Txt = { id: string; text: string; start: number; end: number; x: number; y: number; size: number; color: string; box: boolean }
export type Music = { media: string; name: string; volume: number; in: number; dur: number }
export type Project = {
  id: string; owner: string; name: string; w: number; h: number; clips: Clip[]; texts: Txt[]; music: Music | null; updated: number; thumb: string
}
export type Media = { id: string; owner: string; name: string; kind: 'video' | 'image' | 'audio'; dur: number; w: number; h: number; sound: boolean; thumb: string; blob: Blob }

export const PLAIN: Look = { bright: 1, contrast: 1, sat: 1, warm: 0 }
export const LOOKS: [string, Look][] = [
  ['Original', PLAIN], ['Vivid', { bright: 1.03, contrast: 1.12, sat: 1.35, warm: 0 }], ['Warm', { bright: 1.03, contrast: 1.03, sat: 1.1, warm: 0.3 }],
  ['Soft', { bright: 1.08, contrast: 0.9, sat: 0.95, warm: 0.08 }], ['Film', { bright: 0.98, contrast: 1.15, sat: 0.8, warm: 0.15 }],
  ['Black & white', { bright: 1.02, contrast: 1.12, sat: 0, warm: 0 }],
]
export const SHAPES: [string, string, number, number][] = [
  ['9:16', 'Reels, Shorts', 9, 16], ['16:9', 'YouTube', 16, 9], ['1:1', 'Square post', 1, 1], ['4:5', 'Portrait post', 4, 5],
]
export const uid = () => crypto.randomUUID().slice(0, 13)
export const lenOf = (c: Clip) => (c.out - c.in) / c.speed
export const total = (p: Project) => p.clips.reduce((n, c) => n + lenOf(c), 0)
const FADE = 0.45

/** The clip at a time, where it starts, and its place in the list. */
export function clipAt(p: Project, t: number): { clip: Clip; start: number; i: number } | null {
  let start = 0
  for (let i = 0; i < p.clips.length; i++) {
    const len = lenOf(p.clips[i])
    if (t < start + len || i === p.clips.length - 1) return { clip: p.clips[i], start, i }
    start += len
  }
  return null
}

// ------------------------------------------------------------------ storage
let dbp: Promise<IDBDatabase> | null = null
const db = () => (dbp ??= new Promise((ok, no) => {
  const r = indexedDB.open('fulato-phone-studio', 1)
  r.onupgradeneeded = () => {
    for (const s of ['projects', 'media']) r.result.createObjectStore(s, { keyPath: 'id' }).createIndex('owner', 'owner')
  }
  r.onsuccess = () => ok(r.result)
  r.onerror = () => { dbp = null; no(r.error) }
}))
async function run<T>(store: string, mode: IDBTransactionMode, f: (s: IDBObjectStore) => IDBRequest): Promise<T> {
  const tx = (await db()).transaction(store, mode), r = f(tx.objectStore(store))
  return new Promise((ok, no) => {
    tx.oncomplete = () => ok(r.result as T)
    tx.onerror = tx.onabort = () => no(new Error(/quota/i.test(String(tx.error?.name)) ? 'The phone is out of storage. Free some space and try again.' : 'Could not save on this phone.'))
  })
}
export const listProjects = async (owner: string) => (await run<Project[]>('projects', 'readonly', (s) => s.index('owner').getAll(owner))).sort((a, b) => b.updated - a.updated)
export const saveProject = (p: Project) => run('projects', 'readwrite', (s) => s.put(p))
export async function getMedia(owner: string, id: string): Promise<Media | null> {
  const m = await run<Media | undefined>('media', 'readonly', (s) => s.get(id))
  return m && m.owner === owner ? m : null
}
export const mediaOf = (p: Project) => [...new Set([...p.clips.map((c) => c.media), ...(p.music ? [p.music.media] : [])])]
/** Deletes media copies that no project of this account uses any more. The originals in the gallery are not touched. */
export async function sweepMedia(owner: string) {
  const used = new Set((await listProjects(owner)).flatMap(mediaOf))
  for (const id of await run<string[]>('media', 'readonly', (s) => s.index('owner').getAllKeys(owner))) {
    if (!used.has(id)) await run('media', 'readwrite', (s) => s.delete(id))
  }
}
export const deleteProject = async (p: Project) => { await run('projects', 'readwrite', (s) => s.delete(p.id)); await sweepMedia(p.owner) }

// ------------------------------------------------------------------ import
const small = (src: CanvasImageSource, w: number, h: number) => {
  const c = document.createElement('canvas'), k = 160 / Math.max(w, h)
  c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k))
  c.getContext('2d')!.drawImage(src, 0, 0, c.width, c.height)
  return c.toDataURL('image/jpeg', 0.7)
}
export async function importFile(owner: string, f: File): Promise<Media> {
  const kind = /^(video|image|audio)\//.exec(f.type)?.[1] as Media['kind'] | undefined
  if (!kind) throw new Error(`"${f.name}" is not a video, picture or sound file.`)
  const m: Media = { id: uid(), owner, name: f.name, kind, dur: 0, w: 0, h: 0, sound: false, thumb: '', blob: f }
  if (kind === 'image') {
    const b = await createImageBitmap(f).catch(() => { throw new Error(`"${f.name}" can't be opened on this phone.`) })
    m.w = b.width; m.h = b.height; m.thumb = small(b, b.width, b.height); b.close()
  } else {
    const { Input, BlobSource, ALL_FORMATS, VideoSampleSink } = await import('mediabunny')
    const input = new Input({ source: new BlobSource(f), formats: ALL_FORMATS })
    try {
      const v = kind === 'video' ? await input.getPrimaryVideoTrack() : null, a = await input.getPrimaryAudioTrack()
      if (kind === 'video' && (!v || !(await v.canDecode()))) throw new Error('codec')
      if (kind === 'audio' && (!a || !(await a.canDecode()))) throw new Error('codec')
      m.sound = !!a && (await a.canDecode())
      m.dur = await (v || a)!.computeDuration()
      if (v) {
        const s = await new VideoSampleSink(v).getSample(Math.min(0.5, m.dur / 2))
        if (s) {
          m.w = s.displayWidth; m.h = s.displayHeight
          const c = document.createElement('canvas'); c.width = m.w; c.height = m.h
          s.draw(c.getContext('2d')!, 0, 0, m.w, m.h); s.close(); m.thumb = small(c, m.w, m.h)
        }
      }
    } catch { throw new Error(`"${f.name}" uses a format this phone can't open.`) } finally { input.dispose() }
    if (!(m.dur > 0.05)) throw new Error(`"${f.name}" is empty.`)
  }
  await run('media', 'readwrite', (s) => s.put(m))
  navigator.storage?.persist?.().catch(() => {})
  return m
}
export const newClip = (m: Media): Clip => ({
  id: uid(), media: m.id, kind: m.kind as Clip['kind'], in: 0, out: m.kind === 'image' ? 3 : m.dur, speed: 1, volume: 1, fit: 'fit', look: PLAIN, fade: false,
})

// ------------------------------------------------------------------ drawing (the same for preview and export)
type Ctx = CanvasRenderingContext2D
type Paint = (x: Ctx, dx: number, dy: number, dw: number, dh: number) => void
type Src = { paint: Paint; w: number; h: number } | null
const tiny = document.createElement('canvas')
const fontOf = (px: number) => `700 ${px}px "Inter Variable", "Noto Sans Bengali", "Hind Siliguri", sans-serif`

export function drawFrame(x: Ctx, p: Project, t: number, src: Src) {
  const W = x.canvas.width, H = x.canvas.height, at = clipAt(p, t)
  x.filter = 'none'; x.globalAlpha = 1; x.fillStyle = '#000'; x.fillRect(0, 0, W, H)
  if (at && src?.w) {
    const { clip: c, start, i } = at, l = c.look
    const put = (g: Ctx, gw: number, gh: number, cover: boolean) => {
      const k = (cover ? Math.max : Math.min)(gw / src.w, gh / src.h), w = src.w * k, h = src.h * k
      src.paint(g, (gw - w) / 2, (gh - h) / 2, w, h)
    }
    const look = `brightness(${l.bright}) contrast(${l.contrast}) saturate(${l.sat})${l.warm ? ` sepia(${l.warm})` : ''}`
    if (c.fit === 'fit' && Math.abs(src.w / src.h - W / H) > 0.02) {  // soft, blurred copy behind the picture
      tiny.width = 32; tiny.height = Math.max(8, Math.round((32 * H) / W))
      put(tiny.getContext('2d')!, tiny.width, tiny.height, true)
      x.imageSmoothingQuality = 'high'; x.filter = `${look} brightness(.5)`; x.drawImage(tiny, 0, 0, W, H)
    }
    x.filter = look; put(x, W, H, c.fit === 'fill'); x.filter = 'none'
    const into = t - start, left = lenOf(c) - into
    const dark = Math.max(c.fade && into < FADE ? 1 - into / FADE : 0, p.clips[i + 1]?.fade && left < FADE ? 1 - left / FADE : 0)
    if (dark > 0) { x.globalAlpha = Math.min(1, dark); x.fillStyle = '#000'; x.fillRect(0, 0, W, H); x.globalAlpha = 1 }
  }
  for (const s of p.texts) if (t >= s.start && t < s.end) drawText(x, s)
}
function lines(x: Ctx, text: string, max: number) {
  const out: string[] = []
  for (const row of text.split('\n')) {
    let cur = ''
    for (const w of row.split(' ')) {
      const next = cur ? `${cur} ${w}` : w
      if (cur && x.measureText(next).width > max) { out.push(cur); cur = w } else cur = next
    }
    out.push(cur)
  }
  return out
}
function drawText(x: Ctx, s: Txt) {
  const W = x.canvas.width, H = x.canvas.height, px = Math.round(s.size * Math.min(W, H)), lh = px * 1.3
  x.font = fontOf(px); x.textAlign = 'center'; x.textBaseline = 'middle'
  const ls = lines(x, s.text, W * 0.88), cx = s.x * W, top = s.y * H - ((ls.length - 1) * lh) / 2
  if (s.box) {
    const w = Math.max(...ls.map((l) => x.measureText(l).width)) + px * 0.8, h = ls.length * lh + px * 0.3
    x.fillStyle = 'rgba(0,0,0,.6)'; x.beginPath(); x.roundRect(cx - w / 2, top - lh / 2 - px * 0.15, w, h, px * 0.3); x.fill()
  } else { x.shadowColor = 'rgba(0,0,0,.75)'; x.shadowBlur = px * 0.18; x.shadowOffsetY = px * 0.05 }
  x.fillStyle = s.color
  ls.forEach((l, i) => x.fillText(l, cx, top + i * lh))
  x.shadowColor = 'transparent'; x.shadowBlur = x.shadowOffsetY = 0
}
const loadFonts = (p: Project) => Promise.all(p.texts.map((s) => document.fonts.load(fontOf(40), s.text).catch(() => [])))

// ------------------------------------------------------------------ preview
/** Plays the timeline on a canvas. Only the clip on screen and the next one keep a video open: phones have few decoders. */
export class Player {
  t = 0
  playing = false
  private p: Project
  private x: Ctx
  private media = new Map<string, Media>()
  private urls = new Map<string, string>()
  private vids = new Map<string, HTMLVideoElement>()
  private pics = new Map<string, HTMLImageElement>()
  private song: HTMLAudioElement | null = null
  private raf = 0
  private last = 0
  private inClip = ''
  private onTime: (t: number, playing: boolean) => void
  constructor(canvas: HTMLCanvasElement, p: Project, onTime: (t: number, playing: boolean) => void) {
    this.x = canvas.getContext('2d')!; this.p = p; this.onTime = onTime
  }
  addMedia(ms: Iterable<Media>) { for (const m of ms) this.media.set(m.id, m) }
  private url(id: string) {
    const m = this.media.get(id)
    if (m && !this.urls.has(id)) this.urls.set(id, URL.createObjectURL(m.blob))
    return this.urls.get(id) || ''
  }
  update(p: Project) {
    this.p = p; this.t = Math.min(this.t, total(p)); this.inClip = ''
    if (this.song && p.music?.media !== this.song.dataset.id) { this.song.pause(); this.song = null }
    loadFonts(p).then(() => this.show()); this.show()
  }
  private video(c: Clip) {
    let v = this.vids.get(c.id)
    if (!v) {
      v = document.createElement('video')
      v.playsInline = true; v.preload = 'auto'; v.preservesPitch = false; v.src = this.url(c.media); v.currentTime = c.in
      v.onseeked = v.onloadeddata = () => { if (!this.playing) this.draw() }
      this.vids.set(c.id, v)
    }
    v.playbackRate = c.speed; v.volume = Math.min(1, c.volume)
    return v
  }
  private keep(i: number) {
    const n = this.p.clips[i + 1], ids = new Set([this.p.clips[i]?.id, n?.id])
    for (const [id, v] of this.vids) if (!ids.has(id)) { v.onseeked = v.onloadeddata = null; v.pause(); v.removeAttribute('src'); v.load(); this.vids.delete(id) }
    if (n?.kind === 'video' && this.media.has(n.media)) this.video(n)
  }
  seek(t: number) { this.t = Math.max(0, Math.min(t, total(this.p))); this.inClip = ''; this.show() }
  /** Puts the paused picture for the current time on screen. */
  private show() {
    const at = clipAt(this.p, this.t)
    if (at && !this.media.has(at.clip.media)) return this.blank()  // still being read from storage
    if (at?.clip.kind === 'video') {
      const v = this.video(at.clip), want = Math.min(at.clip.out - 0.03, at.clip.in + (this.t - at.start) * at.clip.speed)
      if (!this.playing && Math.abs(v.currentTime - want) > 0.02) v.currentTime = want
    }
    if (at) this.keep(at.i)
    this.draw()
  }
  private blank() { drawFrame(this.x, this.p, this.t, null) }
  private draw() {
    const at = clipAt(this.p, this.t)
    if (at && !this.media.has(at.clip.media)) return this.blank()
    let src: Src = null
    if (at?.clip.kind === 'video') {
      const v = this.video(at.clip)
      if (v.readyState < 2) return  // keep the last picture until the video is ready
      src = { w: v.videoWidth, h: v.videoHeight, paint: (x, a, b, c, d) => x.drawImage(v, a, b, c, d) }
    } else if (at) {
      let im = this.pics.get(at.clip.media)
      if (!im) { im = new Image(); im.onload = () => this.draw(); im.src = this.url(at.clip.media); this.pics.set(at.clip.media, im) }
      const pic = im
      src = { w: pic.naturalWidth, h: pic.naturalHeight, paint: (x, a, b, c, d) => x.drawImage(pic, a, b, c, d) }
    }
    drawFrame(this.x, this.p, this.t, src)
  }
  play() {
    if (this.playing || !this.p.clips.length || this.p.clips.some((c) => !this.media.has(c.media))) return
    if (this.t >= total(this.p) - 0.05) this.t = 0
    this.playing = true; this.inClip = ''; this.last = performance.now()
    this.raf = requestAnimationFrame(this.tick); this.onTime(this.t, true)
  }
  pause() {
    this.playing = false; cancelAnimationFrame(this.raf)
    this.vids.forEach((v) => v.pause()); this.song?.pause(); this.onTime(this.t, false)
  }
  private tick = (now: number) => {
    const dt = Math.min(0.1, (now - this.last) / 1000); this.last = now
    const at = clipAt(this.p, this.t)
    if (!at) return this.pause()
    const { clip: c, start, i } = at, end = start + lenOf(c)
    if (c.kind === 'video') {
      const v = this.video(c)
      if (this.inClip !== c.id) {
        this.vids.forEach((o) => o !== v && o.pause())
        const want = c.in + (this.t - start) * c.speed
        if (Math.abs(v.currentTime - want) > 0.08) v.currentTime = want
        v.play().catch(() => {}); this.inClip = c.id; this.keep(i)
      } else if (v.readyState >= 2 && !v.seeking) this.t = v.ended ? end : Math.min(end, Math.max(this.t, start + (v.currentTime - c.in) / c.speed))
    } else {
      if (this.inClip !== c.id) { this.vids.forEach((o) => o.pause()); this.inClip = c.id; this.keep(i) }
      this.t += dt
    }
    if (end - this.t < 0.005) this.t = end + 1e-6
    if (this.t >= total(this.p)) { this.t = total(this.p); this.draw(); return this.pause() }
    this.music(); this.draw(); this.onTime(this.t, true)
    this.raf = requestAnimationFrame(this.tick)
  }
  private music() {
    const m = this.p.music
    if (!m) return
    if (!this.song) { this.song = new Audio(this.url(m.media)); this.song.dataset.id = m.media }
    const want = this.t + m.in, s = this.song
    s.volume = m.volume
    if (want >= m.dur) return s.pause()
    if (!s.seeking && Math.abs(s.currentTime - want) > 0.3) s.currentTime = want
    if (s.paused) s.play().catch(() => {})
  }
  destroy() {
    this.onTime = () => {}; this.pause()
    this.vids.forEach((v) => { v.onseeked = v.onloadeddata = null; v.removeAttribute('src'); v.load() }); this.vids.clear()
    this.urls.forEach((u) => URL.revokeObjectURL(u)); this.urls.clear()
  }
}

// ------------------------------------------------------------------ export
interface SaverPlugin {
  open(): Promise<void>
  write(o: { position: number; data: string }): Promise<void>
  finish(o: { name: string }): Promise<{ inGallery: boolean }>
  cancel(): Promise<void>
  share(): Promise<void>
}
const Saver = registerPlugin<SaverPlugin>('VideoSaver')
export const shareVideo = () => Saver.share()
const b64 = (d: Uint8Array<ArrayBuffer>) => new Promise<string>((ok, no) => {
  const r = new FileReader(); r.onload = () => ok(String(r.result).split(',')[1] || ''); r.onerror = () => no(r.error); r.readAsDataURL(new Blob([d]))
})

/** Why this phone can't export, or '' when it can. */
export function cantExport(): string {
  if (!('VideoEncoder' in window)) return 'This phone\'s "Android System WebView" is too old to make videos. Update it in the Play Store, then open FULATO again.'
  if (Capacitor.isNativePlatform() && !Capacitor.isPluginAvailable('VideoSaver')) return 'Saving videos needs the FULATO app 1.4.0 or newer. Install the newest FULATO.apk before you start: Android may ask you to remove the old app first, and that clears its chats, keys and projects on this phone.'
  return ''
}
export type Done = { native: boolean; inGallery: boolean; url: string; name: string }

export async function exportVideo(p: Project, medias: Map<string, Media>, short: number, onPct: (n: number) => void, signal: AbortSignal): Promise<Done> {
  const M = await import('mediabunny')
  const k = short / Math.min(p.w, p.h), W = Math.round((p.w * k) / 2) * 2, H = Math.round((p.h * k) / 2) * 2
  const FPS = 30, RATE = 48000, frames = Math.max(1, Math.round(total(p) * FPS)), native = Capacitor.isNativePlatform()
  const bitrate = Math.round(W * H * FPS * 0.13)
  const codec = await M.getFirstEncodableVideoCodec(['avc', 'vp9', 'av1'], { width: W, height: H, bitrate })
  if (!codec) throw new Error(`This phone can't make a ${short}p video. Try a smaller size.`)
  const heard = p.clips.some((c) => c.kind === 'video' && c.volume > 0 && medias.get(c.media)?.sound) || !!(p.music && p.music.volume > 0)
  const acodec = heard ? await M.getFirstEncodableAudioCodec(['aac', 'opus'], { numberOfChannels: 2, sampleRate: RATE, bitrate: 160_000 }) : null
  if (heard && !acodec) throw new Error("This phone can't save sound in a video.")
  await loadFonts(p)
  const canvas = document.createElement('canvas'); canvas.width = W; canvas.height = H
  const x = canvas.getContext('2d', { alpha: false }) as Ctx
  if (native) await Saver.open()
  const mem = new M.BufferTarget()
  const target = native ? new M.StreamTarget(new WritableStream({  // straight to a file: a long video would not fit in memory
    write: async (c: { data: Uint8Array<ArrayBuffer>; position: number }) => { await Saver.write({ position: c.position, data: await b64(c.data) }) },
  }), { chunked: true, chunkSize: 2 ** 20 }) : mem
  const out = new M.Output({ format: new M.Mp4OutputFormat({ fastStart: native ? false : 'in-memory' }), target })
  const video = new M.CanvasSource(canvas, { codec, bitrate, keyFrameInterval: 2 })
  out.addVideoTrack(video, { frameRate: FPS })
  const audio = acodec ? new M.AudioBufferSource({ codec: acodec, bitrate: 160_000 }) : null
  if (audio) out.addAudioTrack(audio)

  const inputs = new Map<string, InstanceType<typeof M.Input>>()
  const input = (id: string) => {
    const m = medias.get(id)
    if (!m) throw new Error('A file of this project is missing on this phone.')
    if (!inputs.has(id)) inputs.set(id, new M.Input({ source: new M.BlobSource(m.blob), formats: M.ALL_FORMATS }))
    return inputs.get(id)!
  }
  /** Sound of [from, from + secs) of the timeline, mixed from every clip and the music. */
  const mix = async (from: number, secs: number) => {
    const oc = new OfflineAudioContext(2, Math.max(1, Math.round(secs * RATE)), RATE)
    const lay = async (id: string, at: number, len: number, src0: number, speed: number, volume: number) => {
      const a = Math.max(from, at), b = Math.min(from + secs, at + len)
      if (b <= a || volume <= 0) return
      const track = await input(id).getPrimaryAudioTrack()
      if (!track || !(await track.canDecode())) return
      const s0 = src0 + (a - at) * speed, s1 = s0 + (b - a) * speed
      let buf: AudioBuffer | null = null
      for await (const w of new M.AudioBufferSink(track).buffers(Math.max(0, s0 - 0.05), s1 + 0.05)) {
        const r = w.buffer.sampleRate
        buf ??= oc.createBuffer(Math.min(2, w.buffer.numberOfChannels), Math.ceil((s1 - s0 + 0.1) * r), r)
        const pos = Math.round((w.timestamp - s0) * r), to = Math.max(0, pos)
        for (let ch = 0; ch < buf.numberOfChannels && to < buf.length; ch++) {
          const d = w.buffer.getChannelData(ch).subarray(Math.max(0, -pos)).subarray(0, buf.length - to)
          if (d.length) buf.copyToChannel(d as Float32Array<ArrayBuffer>, ch, to)
        }
      }
      if (!buf) return
      const n = oc.createBufferSource(), g = oc.createGain()
      n.buffer = buf; n.playbackRate.value = speed; g.gain.value = volume
      n.connect(g).connect(oc.destination); n.start(a - from, 0, s1 - s0)
    }
    let at = 0
    for (const c of p.clips) { if (c.kind === 'video' && medias.get(c.media)?.sound) await lay(c.media, at, lenOf(c), c.in, c.speed, c.volume); at += lenOf(c) }
    if (p.music) await lay(p.music.media, 0, p.music.dur - p.music.in, p.music.in, 1, p.music.volume)
    return oc.startRendering()
  }
  const stop = () => { if (signal.aborted) throw new DOMException('Cancelled', 'AbortError') }
  try {
    await out.start()
    let f = 0, start = 0, sound = 0
    const WIN = 5, length = frames / FPS
    const frame = async (src: Src) => {
      stop()
      while (audio && sound <= f / FPS && sound < length) {  // sound goes in just ahead of the pictures, 5 seconds at a time
        await audio.add(await mix(sound, Math.min(WIN, length - sound))); sound += WIN
      }
      drawFrame(x, p, f / FPS, src)
      await video.add(f / FPS, 1 / FPS); f++
      if (f % 5 === 0) onPct((f / frames) * 100)
    }
    for (let i = 0; i < p.clips.length; i++) {
      const c = p.clips[i], end = i === p.clips.length - 1 ? frames : Math.min(frames, Math.round((start + lenOf(c)) * FPS))
      if (c.kind === 'image') {
        const m = medias.get(c.media)
        if (!m) throw new Error('A file of this project is missing on this phone.')
        const b = await createImageBitmap(m.blob)
        while (f < end) await frame({ w: b.width, h: b.height, paint: (g, a, b2, w, h) => g.drawImage(b, a, b2, w, h) })
        b.close()
      } else {
        const track = await input(c.media).getPrimaryVideoTrack()
        if (!track) throw new Error('A video of this project has no picture.')
        const times: number[] = []
        for (let n = f; n < end; n++) times.push(Math.min(c.out - 0.001, Math.max(c.in, c.in + (n / FPS - start) * c.speed)))
        for await (const s of new M.VideoSampleSink(track).samplesAtTimestamps(times)) {
          try { await frame(s && { w: s.displayWidth, h: s.displayHeight, paint: (g, a, b, w, h) => s.draw(g, a, b, w, h) }) } finally { s?.close() }
        }
      }
      start += lenOf(c)
    }
    stop()
    await out.finalize(); onPct(100)
    const name = `${p.name.replace(/[^\p{L}\p{M}\p{N} _-]/gu, '').trim().slice(0, 60) || 'FULATO video'}.mp4`
    if (native) return { native, name, url: '', inGallery: (await Saver.finish({ name })).inGallery }
    return { native, name, inGallery: false, url: URL.createObjectURL(new Blob([mem.buffer!], { type: 'video/mp4' })) }
  } catch (e) {
    await out.cancel().catch(() => {})
    if (native) await Saver.cancel().catch(() => {})
    throw e
  } finally { inputs.forEach((i) => i.dispose()) }
}
