import { AnimatePresence, motion } from 'framer-motion'
import {
  ArrowLeft, Copy, Download, ExternalLink, FolderOpen, Image as ImageIcon, Loader2, Minus, Music, Pause, Play, Plus, Redo2,
  Scissors, Search, SkipBack, Trash2, Type, Undo2, Upload, Video, XCircle, Layers, Sparkles, Captions, AudioLines, Crop, Activity, Palette, CircleCheck, X,
} from 'lucide-react'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { api, mediaUrl, post, toast, useStore } from './api'
import { Scan, Working } from './Working'

// ── types ────────────────────────────────────────────────────────────────────
type Look = { preset?: string; intensity?: number; adjust?: Record<string, number>; details?: Record<string, number>; effects?: Record<string, number> }
type Trans = { kind: string; dur: number }
type Clip = {
  id: string; media: string; in: number; out: number; speed: number; volume: number; fit: 'cover' | 'contain'
  look?: Look; motion?: string; bgblur?: boolean; trans?: Trans; fx?: number; fy?: number; denoise?: boolean
}
type Ovl = {
  id: string; media: string; start: number; dur: number; in: number; x: number; y: number; w: number; opacity: number
  round: boolean; anim: string; volume: number; key: string; keyStrength: number; look?: Look
}
type Txt = {
  id: string; text: string; start: number; dur: number; x: number; y: number; size: number; color: string; bg: string
  font: string; anim: string; stroke: boolean; cap?: boolean
}
type Aud = { id: string; media: string; start: number; in: number; out: number; volume: number; denoise?: boolean }
type Media = { name: string; kind: 'video' | 'audio' | 'image'; duration: number; w: number; h: number; has_audio: boolean }
type Exp = { status?: string; pct?: number; step?: string; output?: string; error?: string }
type Project = { id: string; name: string; w: number; h: number; bg: string; clips: Clip[]; texts: Txt[]; audio: Aud[]; overlays: Ovl[]; export: Exp }
type Sel = { kind: 'clip' | 'text' | 'audio' | 'overlay' | 'trans'; id: string } | null

const ASPECTS: [string, number, number][] = [['9:16', 1080, 1920], ['16:9', 1920, 1080], ['1:1', 1080, 1080], ['4:5', 1080, 1350]]
const FONTS: [string, string][] = [['sans', 'Clean'], ['bold', 'Heavy'], ['serif', 'Serif'], ['mono', 'Mono'], ['bangla', 'Indic scripts']]
const FONT_CSS: Record<string, string> = {
  sans: "'Segoe UI', 'Nirmala UI', Arial, sans-serif", bold: "'Arial Black', 'Segoe UI', 'Nirmala UI', sans-serif",
  serif: "Georgia, 'Times New Roman', 'Nirmala UI', serif", mono: "Consolas, 'Courier New', monospace", bangla: "'Nirmala UI', Vrinda, sans-serif",
}
const ANIMS = ['none', 'fade', 'pop', 'slide', 'zoom', 'bounce', 'blur', 'words']
const PRESETS: [string, string][] = [
  ['', 'None'], ['warm-daylight', 'Warm'], ['clean-studio', 'Clean'], ['skin-soft', 'Soft skin'], ['food-pop', 'Food pop'],
  ['night-lift', 'Night'], ['muted-editorial', 'Muted'], ['vintage-wash', 'Vintage'], ['mono-clean', 'B&W'], ['mono-fade', 'B&W fade'],
  ['soft-boost', 'Soft boost'], ['bright-pop', 'Bright pop'], ['deep-contrast', 'Contrast'], ['creator-camcorder', 'Camcorder'],
  ['vhs-playback', 'VHS'], ['home-movie-8mm', '8mm film'], ['editorial-halftone', 'Halftone'], ['two-ink-print', 'Two ink'],
]
/** Close CSS stand-ins for the HyperFrames looks, for the live preview only (the export uses the real shader). */
const PRESET_CSS: Record<string, string> = {
  'warm-daylight': 'sepia(.18) saturate(1.15) brightness(1.03)', 'clean-studio': 'contrast(1.05) brightness(1.04)',
  'skin-soft': 'contrast(.95) brightness(1.05) saturate(.95)', 'food-pop': 'saturate(1.45) contrast(1.08)',
  'night-lift': 'brightness(1.2) contrast(.9) hue-rotate(-8deg)', 'muted-editorial': 'saturate(.7) contrast(.95)',
  'vintage-wash': 'sepia(.35) contrast(.9) brightness(1.05)', 'mono-clean': 'grayscale(1) contrast(1.1)',
  'mono-fade': 'grayscale(1) contrast(.85) brightness(1.1)', 'soft-boost': 'saturate(1.15) brightness(1.04)',
  'bright-pop': 'saturate(1.35) brightness(1.08) contrast(1.05)', 'deep-contrast': 'contrast(1.35) saturate(1.1)',
  'creator-camcorder': 'saturate(1.2) contrast(1.1) sepia(.1)', 'vhs-playback': 'saturate(1.3) contrast(1.2) hue-rotate(-6deg) blur(.6px)',
  'home-movie-8mm': 'sepia(.45) contrast(1.1) saturate(1.1)', 'editorial-halftone': 'grayscale(.6) contrast(1.4)', 'two-ink-print': 'grayscale(1) contrast(1.8) sepia(.5)',
}
const ADJ: [string, string, number, number][] = [
  ['exposure', 'Brightness', -1, 1], ['contrast', 'Contrast', -1, 1], ['saturation', 'Saturation', -1, 1], ['temperature', 'Warmth', -1, 1],
  ['vibrance', 'Vibrance', -1, 1], ['highlights', 'Highlights', -1, 1], ['shadows', 'Shadows', -1, 1],
]
const FX: [string, string, string, number][] = [['details', 'vignette', 'Vignette', 1], ['details', 'grain', 'Film grain', 1], ['effects', 'blur', 'Blur', 1], ['effects', 'pixelate', 'Pixelate', 1], ['effects', 'bloom', 'Glow', 3]]
const MOTIONS: [string, string][] = [['none', 'None'], ['zoom-in', 'Zoom in'], ['zoom-out', 'Zoom out'], ['pan-left', 'Pan left'], ['pan-right', 'Pan right']]
const TRANS: [string, string][] = [['none', 'Cut'], ['fade', 'Crossfade'], ['black', 'Dip to black'], ['white', 'Flash'], ['slide-left', 'Slide'], ['slide-up', 'Slide up'], ['zoom', 'Zoom'], ['wipe', 'Wipe']]
const OVERLAP = ['fade', 'slide-left', 'slide-up', 'zoom', 'wipe']
function lookCss(l: Look | undefined, sc = 1) {
  if (!l) return ''
  const a = l.adjust || {}, e = l.effects || {}, f: string[] = []
  if (l.preset && (l.intensity ?? 1) > 0.25) f.push(PRESET_CSS[l.preset] || '')
  if (a.exposure) f.push(`brightness(${1 + a.exposure * 0.45})`)
  if (a.contrast) f.push(`contrast(${1 + a.contrast})`)
  if (a.saturation || a.vibrance) f.push(`saturate(${Math.max(0, 1 + (a.saturation || 0) + (a.vibrance || 0) * 0.5)})`)
  if (a.temperature) f.push(a.temperature > 0 ? `sepia(${a.temperature * 0.35})` : `hue-rotate(${a.temperature * -14}deg) saturate(${1 + a.temperature * 0.2})`)
  if (e.blur) f.push(`blur(${e.blur * 14 * sc}px)`)
  if (e.bloom) f.push(`brightness(${1 + e.bloom * 0.08})`)
  return f.join(' ')
}
const SPEEDS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4]
const FPS = 30
const uid = () => Math.random().toString(16).slice(2, 10)
const err = (e: any) => toast(String(e?.message || e), false)
const clipLen = (c: Clip) => (c.out - c.in) / c.speed
const fmt = (t: number) => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, '0')}`
const aspectOf = (p: Project) => ASPECTS.find(([, w, h]) => w === p.w && h === p.h)?.[0] || '9:16'
const file = (mid: string) => mediaUrl(`/api/video/studio/media/${mid}/file`)
const thumb = (mid: string) => mediaUrl(`/api/video/studio/media/${mid}/thumb`)
const cleanUrl = (mid: string) => mediaUrl(`/api/video/studio/media/${mid}/clean`)

const overlapOf = (clips: Clip[], i: number) => (i > 0 && clips[i].trans && OVERLAP.includes(clips[i].trans!.kind) ? clips[i].trans!.dur : 0)
function starts(p: Project) {
  let t = 0
  return p.clips.map((c, i) => { t -= overlapOf(p.clips, i); const s = t; t += clipLen(c); return s })
}
const mainEnd = (p: Project) => { const st = starts(p); return p.clips.length ? st[st.length - 1] + clipLen(p.clips[p.clips.length - 1]) : 0 }
function total(p: Project) {
  return Math.max(mainEnd(p), ...p.texts.map((t) => t.start + t.dur), ...p.audio.map((a) => a.start + a.out - a.in),
    ...(p.overlays || []).map((o) => o.start + o.dur), 0)
}
/** Where a moment of the old timeline lands after the clips changed (trim, speed, split, reorder, delete),
 *  so captions and titles stay on the words and pictures they belong to. */
function retime(t: number, a: Project, b: Project) {
  const as = starts(a), bs = starts(b), aEnd = mainEnd(a), bEnd = mainEnd(b)
  if (t >= aEnd) return t + bEnd - aEnd
  const i = a.clips.findIndex((c, k) => t >= as[k] && t < as[k] + clipLen(c))
  if (i < 0) return t
  const c = a.clips[i], s = c.in + (t - as[i]) * c.speed
  const inside = (n: Clip) => n.media === c.media && s >= n.in && s < n.out
  let j = b.clips.findIndex((n) => n.id === c.id && inside(n))
  if (j < 0) j = b.clips.findIndex(inside)
  if (j >= 0) { const n = b.clips[j]; return bs[j] + (s - n.in) / n.speed }
  for (let k = i + 1; k < a.clips.length; k++) { const q = b.clips.findIndex((n) => n.id === a.clips[k].id); if (q >= 0) return bs[q] }
  return bEnd
}
function followClips(before: Project, next: Project): Project {
  if (before.clips === next.clips) return next
  return {
    ...next, texts: next.texts.flatMap((x) => {
      const s = retime(x.start, before, next), e = retime(x.start + x.dur, before, next)
      if (e - s < 0.05 && x.dur > 0.2) return []  // its part of the video was deleted
      return [{ ...x, start: Math.max(0, +s.toFixed(3)), dur: Math.max(0.2, +(e - s).toFixed(3)) }]
    }),
    overlays: (next.overlays || []).map((o) => {
      const s = retime(o.start, before, next)
      return { ...o, start: Math.max(0, +s.toFixed(3)) }
    }),
  }
}

/** The same in/out animation the export uses (GSAP there, plain styles here). */
function animStyle(kind: string, local: number, dur: number): React.CSSProperties {
  if (kind === 'none') return {}
  const k = Math.min(1, local / (kind === 'fade' ? 0.35 : 0.4))
  const outK = dur > 0.8 ? Math.min(1, Math.max(0, (dur - local) / 0.22)) : 1
  const e = 1 - Math.pow(1 - k, 3)
  const o = Math.min(e, outK)
  if (kind === 'pop') { const b = k < 1 ? 0.55 + 0.45 * (1 + 2.2 * Math.pow(k - 1, 3) + 3.2 * Math.pow(k - 1, 2)) : 1; return { opacity: o, transform: `scale(${b})` } }
  if (kind === 'slide') return { opacity: o, transform: `translateY(${(1 - e) * 60}px)` }
  if (kind === 'zoom') return { opacity: o, transform: `scale(${1.6 - 0.6 * e})` }
  if (kind === 'bounce') {
    let b = Math.min(1, local / 0.7); const n = 7.5625, d1 = 2.75
    const y = b < 1 / d1 ? n * b * b : b < 2 / d1 ? n * (b -= 1.5 / d1) * b + 0.75 : b < 2.5 / d1 ? n * (b -= 2.25 / d1) * b + 0.9375 : n * (b -= 2.625 / d1) * b + 0.984375
    return { opacity: Math.min(Math.min(1, local / 0.2), outK), transform: `translateY(${(y - 1) * 120}px)` }
  }
  if (kind === 'blur') { const k2 = Math.min(1, local / 0.45); return { opacity: Math.min(k2, outK), filter: `blur(${(1 - k2) * 14}px)` } }
  return { opacity: o }
}

// ── editor ───────────────────────────────────────────────────────────────────
export default function Editor({ pid, onClose }: { pid: string; onClose: () => void }) {
  const [p, setP] = useState<Project | null>(null)
  const [media, setMedia] = useState<Record<string, Media>>({})
  const [sel, setSel] = useState<Sel>(null)
  const [t, setT] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [zoom, setZoom] = useState(40)  // pixels per second
  const [saved, setSaved] = useState<'saved' | 'saving' | 'unsaved'>('saved')
  const past = useRef<Project[]>([]); const future = useRef<Project[]>([])
  const tRef = useRef(0); const pRef = useRef<Project | null>(null)
  const saveTimer = useRef<any>(null)
  const evt = useStore((s) => s.studioEvt)
  const [ai, setAi] = useState<AiState>(null)
  const [beats, setBeats] = useState<{ media: string; bpm: number; beats: number[] } | null>(null)
  const [exCard, setExCard] = useState(true)
  pRef.current = p

  useEffect(() => {
    api(`/api/video/studio/projects/${pid}`).then((r) => { setP({ ...r.project, overlays: r.project.overlays || [] }); setMedia(r.media) }).catch((e) => { err(e); onClose() })
  }, [pid])
  useEffect(() => { if (evt && evt.project === pid) setP((x) => x && { ...x, export: evt.export }) }, [evt])

  const persist = useCallback((next: Project) => {
    setSaved('unsaved')
    clearTimeout(saveTimer.current)
    saveTimer.current = setTimeout(async () => {
      setSaved('saving')
      try {
        const r = await post(`/api/video/studio/projects/${pid}`, { ...next, aspect: aspectOf(next) })
        setP((cur) => (cur ? { ...cur, export: r.project.export } : cur)); setSaved('saved')
      } catch (e) { err(e); setSaved('unsaved') }
    }, 700)
  }, [pid])
  /** Every finished change goes through here: undo history + autosave. */
  const commit = useCallback((next: Project, before?: Project) => {
    const prev = before || pRef.current
    if (prev) { next = followClips(prev, next); past.current.push(prev); if (past.current.length > 100) past.current.shift() }
    future.current = []
    setP(next); persist(next)
  }, [persist])
  const undo = () => { const x = past.current.pop(); if (x && p) { future.current.push(p); setP(x); persist(x) } }
  const redo = () => { const x = future.current.pop(); if (x && p) { past.current.push(p); setP(x); persist(x) } }

  const seek = (v: number) => { tRef.current = Math.max(0, Math.min(v, p ? total(p) : 0)); setT(tRef.current) }

  // split / delete / duplicate on the selection (or the clip under the playhead)
  const split = () => {
    if (!p) return
    const now = tRef.current
    if (sel?.kind === 'text') {
      const x = p.texts.find((y) => y.id === sel.id); if (!x || now <= x.start + 0.1 || now >= x.start + x.dur - 0.1) return
      return commit({ ...p, texts: p.texts.flatMap((y) => y.id !== x.id ? [y] : [{ ...y, dur: now - y.start }, { ...y, id: uid(), start: now, dur: y.start + y.dur - now }]) })
    }
    if (sel?.kind === 'audio') {
      const a = p.audio.find((y) => y.id === sel.id); if (!a) return
      const cut = a.in + (now - a.start); if (cut <= a.in + 0.1 || cut >= a.out - 0.1) return
      return commit({ ...p, audio: p.audio.flatMap((y) => y.id !== a.id ? [y] : [{ ...y, out: cut }, { ...y, id: uid(), start: now, in: cut }]) })
    }
    if (sel?.kind === 'overlay') {
      const o = p.overlays.find((y) => y.id === sel.id); if (!o || now <= o.start + 0.1 || now >= o.start + o.dur - 0.1) return
      const isV = media[o.media]?.kind === 'video', d = now - o.start
      return commit({ ...p, overlays: p.overlays.flatMap((y) => y.id !== o.id ? [y] : [{ ...y, dur: d }, { ...y, id: uid(), start: now, dur: o.dur - d, in: isV ? o.in + d : o.in }]) })
    }
    const st = starts(p)
    const i = p.clips.findIndex((c, k) => now > st[k] + 0.05 && now < st[k] + clipLen(c) - 0.05)
    if (i < 0) return toast('Move the playhead inside a clip to split it.', false)
    const c = p.clips[i], cut = c.in + (now - st[i]) * c.speed
    const clips = [...p.clips]; clips.splice(i, 1, { ...c, out: cut }, { ...c, id: uid(), in: cut })
    commit({ ...p, clips }); setSel({ kind: 'clip', id: clips[i + 1].id })
  }
  const remove = () => {
    if (!p || !sel) return
    if (sel.kind === 'trans') { commit({ ...p, clips: p.clips.map((c) => (c.id === sel.id ? { ...c, trans: { kind: 'none', dur: 0.5 } } : c)) }); setSel(null); return }
    const key = sel.kind === 'clip' ? 'clips' : sel.kind === 'text' ? 'texts' : sel.kind === 'overlay' ? 'overlays' : 'audio'
    commit({ ...p, [key]: (p as any)[key].filter((x: any) => x.id !== sel.id) }); setSel(null)
  }
  const duplicate = () => {
    if (!p || !sel) return
    if (sel.kind === 'clip') { const i = p.clips.findIndex((c) => c.id === sel.id); const clips = [...p.clips]; clips.splice(i + 1, 0, { ...p.clips[i], id: uid() }); commit({ ...p, clips }) }
    if (sel.kind === 'text') { const x = p.texts.find((y) => y.id === sel.id)!; commit({ ...p, texts: [...p.texts, { ...x, id: uid(), start: x.start + x.dur }] }) }
    if (sel.kind === 'audio') { const x = p.audio.find((y) => y.id === sel.id)!; commit({ ...p, audio: [...p.audio, { ...x, id: uid(), start: x.start + x.out - x.in }] }) }
    if (sel.kind === 'overlay') { const x = p.overlays.find((y) => y.id === sel.id)!; commit({ ...p, overlays: [...p.overlays, { ...x, id: uid(), x: Math.min(0.9, x.x + 0.05), y: Math.min(0.9, x.y + 0.05) }] }) }
  }
  const addOverlay = (mid: string, m: Media) => {
    if (!p) return
    const o: Ovl = { id: uid(), media: mid, start: tRef.current, dur: m.kind === 'video' ? Math.min(m.duration, 5) : 4, in: 0, x: 0.5, y: 0.3, w: 0.4,
      opacity: 1, round: false, anim: 'pop', volume: 0, key: '', keyStrength: 0.15 }
    commit({ ...p, overlays: [...p.overlays, o] }); setSel({ kind: 'overlay', id: o.id })
  }
  const addText = () => {
    if (!p) return
    const x: Txt = { id: uid(), text: 'Your text', start: tRef.current, dur: 3, x: 0.5, y: 0.3, size: 80, color: '#ffffff', bg: '', font: 'bold', anim: 'pop', stroke: true }
    commit({ ...p, texts: [...p.texts, x] }); setSel({ kind: 'text', id: x.id })
  }
  const addMedia = (mid: string, m: Media) => {
    if (!p) return
    if (m.kind === 'audio') commit({ ...p, audio: [...p.audio, { id: uid(), media: mid, start: tRef.current, in: 0, out: m.duration, volume: 1 }] })
    else commit({ ...p, clips: [...p.clips, { id: uid(), media: mid, in: 0, out: m.kind === 'image' ? 3 : m.duration, speed: 1, volume: 1, fit: 'cover' }] })
  }

  // smart tools run on the PC; their answer is applied here as one undoable change
  const applyAi = (tool: string, r: any, args: Record<string, any>) => {
    const cur = pRef.current
    if (!cur) return
    if (tool === 'captions') {
      const st = capStyle(args.style || 'words')
      const caps: Txt[] = r.captions.map((c: any) => ({ id: uid(), text: c.text, start: c.start, dur: c.dur, x: 0.5, y: args.pos ?? 0.78, size: 64, color: '#ffffff',
        bg: '', font: 'bold', anim: 'pop', stroke: true, ...st, cap: true }))
      commit({ ...cur, texts: [...cur.texts.filter((x) => !x.cap), ...caps] })
      toast(caps.length ? `${caps.length} captions added` : 'No speech found', !!caps.length)
    } else if (tool === 'reframe') {
      commit({ ...cur, clips: cur.clips.map((c) => (r.focus[c.id] ? { ...c, ...r.focus[c.id] } : c)) })
      toast('Reframed: the subject stays in the picture')
    } else if (tool === 'beats') {
      setBeats(r)
      const [next, moved] = snapToBeats(cur, media, beatMarks(cur, r))
      if (moved) commit(next)
      toast(moved ? `${moved} cuts moved onto the beat (${Math.round(r.bpm)} BPM)` : `Beat found (${Math.round(r.bpm)} BPM). The cuts were already on it.`)
    }
  }
  const runAi = async (tool: string, args: Record<string, any>) => {
    try {
      clearTimeout(saveTimer.current)
      if (pRef.current) await post(`/api/video/studio/projects/${pid}`, { ...pRef.current, aspect: aspectOf(pRef.current) })
      const r = await post(`/api/video/studio/projects/${pid}/ai`, { tool, ...args }); setAi(r.ai)
      const poll = async () => {
        try {
          const s = (await api(`/api/video/studio/projects/${pid}/ai`)).ai
          setAi(s)
          if (s.status === 'running') return void setTimeout(poll, 900)
          if (s.status === 'done') applyAi(tool, s.result, args)
          if (s.status === 'error') err(s.error)
          setTimeout(() => setAi((x) => (x?.status === 'running' ? x : null)), 400)
        } catch (e) { err(e); setAi(null) }
      }
      setTimeout(poll, 700)
    } catch (e) { err(e) }
  }

  // keyboard shortcuts
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement)?.closest('input,textarea,select')
      const mod = e.ctrlKey || e.metaKey
      if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo(); return }
      if (mod && e.key.toLowerCase() === 'y') { e.preventDefault(); redo(); return }
      if (typing) return
      if (e.key === ' ') { e.preventDefault(); setPlaying((v) => !v) }
      else if (e.key.toLowerCase() === 's') split()
      else if (e.key === 'Delete' || e.key === 'Backspace') remove()
      else if (e.key === 'ArrowLeft') seek(tRef.current - (e.shiftKey ? 1 : 1 / FPS))
      else if (e.key === 'ArrowRight') seek(tRef.current + (e.shiftKey ? 1 : 1 / FPS))
      else if (e.key === 'Escape') setSel(null)
    }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  })

  // playback clock
  useEffect(() => {
    if (!playing || !p) return
    let raf = 0, last = performance.now()
    const end = total(p)
    if (tRef.current >= end - 0.05) tRef.current = 0
    const tick = (now: number) => {
      tRef.current += (now - last) / 1000; last = now
      if (tRef.current >= end) { tRef.current = end; setPlaying(false) }
      setT(tRef.current)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing])

  if (!p) return <div className="fixed inset-0 z-[60] grid place-items-center bg-[#050912]"><Loader2 className="animate-spin text-slate-400" /></div>
  const dur = total(p)
  const ex = p.export || {}
  const exporting = ex.status === 'running'
  const doExport = async (quality: string) => {
    clearTimeout(saveTimer.current)
    try {
      await post(`/api/video/studio/projects/${pid}`, { ...p, aspect: aspectOf(p) }); setSaved('saved')
      const r = await post(`/api/video/studio/projects/${pid}/export`, { quality }); setP({ ...p, export: r.export }); setExCard(true)
    } catch (e) { err(e) }
  }
  const hfPreview = async () => {
    const w = window.open('', '_blank')
    try {
      await post(`/api/video/studio/projects/${pid}`, { ...p, aspect: aspectOf(p) })
      const r = await post(`/api/video/studio/projects/${pid}/preview`, {})
      if (w) w.location.href = r.url; else window.open(r.url, '_blank')
    } catch (e) { w?.close(); err(e) }
  }

  return (
    <motion.div className="fixed inset-0 z-[60] bg-[#050912] flex flex-col pt-safe pb-safe select-none" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
      {/* top bar */}
      <header className="flex items-center gap-2 px-3 sm:px-4 h-14 border-b border-[var(--color-line)] shrink-0">
        <button className="p-2 rounded-lg hover:bg-white/5 text-slate-300" title="Back to Video Studio" onClick={onClose}><ArrowLeft size={18} /></button>
        <input className="bg-transparent text-white font-medium outline-none border-b border-transparent focus:border-cyan-400/60 min-w-0 w-40 sm:w-64"
          value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} onBlur={() => commit(p)} />
        <span className="text-[11px] text-slate-500 hidden sm:inline">{saved === 'saved' ? 'Saved' : saved === 'saving' ? 'Saving…' : 'Unsaved'}</span>
        <div className="flex-1" />
        <button className="hud-btn" title="Undo (Ctrl+Z)" onClick={undo} disabled={!past.current.length}><Undo2 size={15} /></button>
        <button className="hud-btn" title="Redo (Ctrl+Y)" onClick={redo} disabled={!future.current.length}><Redo2 size={15} /></button>
        <button className="hud-btn hidden md:inline-flex" title="Open the exact HyperFrames preview on localhost" onClick={hfPreview}><ExternalLink size={15} />HyperFrames preview</button>
        {exporting
          ? <button className="hud-btn" onClick={() => post(`/api/video/studio/projects/${pid}/cancel`, {}).catch(err)}><XCircle size={15} />Stop</button>
          : <ExportMenu onPick={doExport} />}
      </header>
      <AnimatePresence>{(exporting || (exCard && (ex.status === 'done' || ex.status === 'error'))) && (
        <motion.div key="exp" initial={{ opacity: 0, y: -12, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -12 }}
          className="fixed right-3 sm:right-5 top-16 z-[80] w-[min(380px,calc(100vw-24px))] shadow-2xl shadow-black/60">
          {exporting ? <Working compact title="Exporting your video" step={ex.step || 'Getting ready'} pct={ex.pct ?? 0}
            steps={['Prepare', 'Render frames', 'Encode']} at={(ex.pct || 0) < 3 ? 1 : (ex.pct || 0) < 92 ? 2 : 3} />
            : ex.status === 'done' ? (
              <div className="rounded-2xl bg-[#0a1220] ring-1 ring-emerald-400/30 p-4">
                <div className="flex items-start gap-3">
                  <motion.div initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 260, damping: 14 }}
                    className="w-10 h-10 rounded-full grid place-items-center bg-emerald-400/15 text-emerald-300 shrink-0"><CircleCheck size={22} /></motion.div>
                  <div className="min-w-0 flex-1">
                    <div className="text-white font-medium">Your video is ready</div>
                    <div className="text-[11px] text-slate-400 truncate" title={ex.output}>{(ex.output || '').split(/[\\/]/).pop()}</div>
                  </div>
                  <button className="p-1 text-slate-500 hover:text-white" onClick={() => setExCard(false)}><X size={15} /></button>
                </div>
                <button className="mt-3 w-full h-9 rounded-xl bg-white text-black text-sm flex items-center justify-center gap-1.5 hover:bg-slate-200"
                  onClick={() => post(`/api/video/studio/projects/${pid}/reveal`, {}).catch(err)}><FolderOpen size={15} />Show in folder</button>
              </div>
            ) : (
              <div className="rounded-2xl bg-[#1a0d12] ring-1 ring-rose-400/30 p-4 flex gap-3">
                <div className="min-w-0 flex-1"><div className="text-rose-200 font-medium">Export did not finish</div><div className="text-[11px] text-slate-400 break-words mt-0.5">{ex.error}</div></div>
                <button className="p-1 text-slate-500 hover:text-white self-start" onClick={() => setExCard(false)}><X size={15} /></button>
              </div>
            )}
        </motion.div>
      )}</AnimatePresence>

      <div className="flex-1 min-h-0 flex flex-col lg:flex-row">
        <LeftPanel media={media} setMedia={setMedia} onAdd={addMedia} onOverlay={addOverlay} onText={addText}
          p={p} ai={ai} run={runAi} commit={commit} beats={beats} seek={(v) => { setPlaying(false); seek(v) }} />
        <div className="flex-1 min-w-0 min-h-[240px] flex flex-col">
          <Stage p={p} media={media} t={t} playing={playing} sel={sel} setSel={setSel} setP={setP} commit={commit}
            scan={ai?.status === 'running' ? ai.step || 'Working…' : ''} />
        </div>
        <Inspector p={p} media={media} sel={sel} setP={setP} commit={commit} onSplit={split} onDelete={remove} onDuplicate={duplicate} />
      </div>

      {/* transport + timeline */}
      <div className="border-t border-[var(--color-line)] shrink-0">
        <div className="flex items-center gap-1.5 px-3 h-11">
          <button className="hud-btn" title="Start" onClick={() => seek(0)}><SkipBack size={15} /></button>
          <button className="btn btn-primary !h-8 !px-3" title="Play / pause (Space)" onClick={() => setPlaying((v) => !v)}>{playing ? <Pause size={15} /> : <Play size={15} />}</button>
          <span className="text-xs tabular-nums text-slate-300 w-28 text-center">{fmt(t)} / {fmt(dur)}</span>
          <button className="hud-btn" title="Split at playhead (S)" onClick={split}><Scissors size={15} /></button>
          <button className="hud-btn" title="Delete (Del)" onClick={remove} disabled={!sel}><Trash2 size={15} /></button>
          <button className="hud-btn" title="Add text" onClick={addText}><Type size={15} /></button>
          <div className="flex-1" />
          <button className="hud-btn" title="Zoom out" onClick={() => setZoom((z) => Math.max(6, z / 1.4))}><Minus size={15} /></button>
          <button className="hud-btn" title="Zoom in" onClick={() => setZoom((z) => Math.min(300, z * 1.4))}><Search size={15} /></button>
        </div>
        <Timeline marks={beatMarks(p, beats)} p={p} media={media} t={t} zoom={zoom} sel={sel} setSel={setSel} seek={(v) => { setPlaying(false); seek(v) }} setP={setP} commit={commit} />
      </div>
    </motion.div>
  )
}

function ExportMenu({ onPick }: { onPick: (q: string) => void }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="relative">
      <button className="btn btn-primary !h-9 !px-4 text-sm" onClick={() => setOpen((v) => !v)}><Download size={15} />Export</button>
      {open && (
        <div className="absolute right-0 top-11 z-20 w-56 rounded-xl bg-[#0b1220] ring-1 ring-white/10 p-1.5 shadow-2xl" onMouseLeave={() => setOpen(false)}>
          {[['draft', 'Fast draft', 'Quick check'], ['looks', 'High quality', 'For sharing (recommended)'], ['delivery', 'Best quality', 'Largest file, slowest']].map(([q, l, d]) => (
            <button key={q} className="w-full text-left px-3 py-2 rounded-lg hover:bg-white/5" onClick={() => { setOpen(false); onPick(q) }}>
              <div className="text-sm text-white">{l}</div><div className="text-[11px] text-slate-500">{d}</div>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

// ── smart tools & templates ──────────────────────────────────────────────────
type AiState = { tool?: string; status?: string; step?: string; result?: any; error?: string } | null
type CapStyle = 'clean' | 'yellow' | 'words' | 'boxed'
const CAP_STYLES: [CapStyle, string, Partial<Txt>][] = [
  ['clean', 'Clean', { color: '#ffffff', bg: '', font: 'bold', stroke: true, anim: 'pop', size: 64 }],
  ['yellow', 'Highlight', { color: '#facc15', bg: '', font: 'bold', stroke: true, anim: 'words', size: 76 }],
  ['words', 'Word by word', { color: '#ffffff', bg: '', font: 'bold', stroke: true, anim: 'words', size: 72 }],
  ['boxed', 'Boxed', { color: '#ffffff', bg: '#000000', font: 'sans', stroke: false, anim: 'fade', size: 56 }],
]
const capStyle = (s: CapStyle) => CAP_STYLES.find(([k]) => k === s)![2]
type Tpl = { name: string; note: string; look: Look; motion: 'none' | 'zoom' | 'pan' | 'slow'; trans: Trans; cap: CapStyle; mine?: boolean }
const TEMPLATES: Tpl[] = [
  { name: 'Reel Pop', note: 'Punchy colour, zooms, word-by-word captions', look: { preset: 'bright-pop', intensity: 0.8 }, motion: 'zoom', trans: { kind: 'zoom', dur: 0.3 }, cap: 'yellow' },
  { name: 'Clean Vlog', note: 'True colour, soft crossfades, clean captions', look: { preset: 'clean-studio', intensity: 0.7 }, motion: 'none', trans: { kind: 'fade', dur: 0.4 }, cap: 'clean' },
  { name: 'Cinematic', note: 'Deep contrast, vignette, grain, dips to black', look: { preset: 'deep-contrast', intensity: 0.7, details: { vignette: 0.45, grain: 0.15 } }, motion: 'slow', trans: { kind: 'black', dur: 0.8 }, cap: 'clean' },
  { name: 'Warm Story', note: 'Golden light, gentle pans, boxed captions', look: { preset: 'warm-daylight', intensity: 0.85 }, motion: 'pan', trans: { kind: 'fade', dur: 0.5 }, cap: 'boxed' },
  { name: 'Retro Tape', note: 'VHS colour, film grain, flash cuts', look: { preset: 'vhs-playback', intensity: 1, details: { grain: 0.4 } }, motion: 'none', trans: { kind: 'white', dur: 0.4 }, cap: 'words' },
  { name: 'Monochrome', note: 'Black and white, soft vignette', look: { preset: 'mono-clean', intensity: 1, details: { vignette: 0.3 } }, motion: 'slow', trans: { kind: 'fade', dur: 0.6 }, cap: 'clean' },
  { name: 'Food & Product', note: 'Rich colour that makes things pop', look: { preset: 'food-pop', intensity: 0.8 }, motion: 'zoom', trans: { kind: 'slide-left', dur: 0.35 }, cap: 'boxed' },
  { name: 'Soft Portrait', note: 'Gentle skin tones, calm movement', look: { preset: 'skin-soft', intensity: 0.8 }, motion: 'slow', trans: { kind: 'fade', dur: 0.5 }, cap: 'clean' },
]
const myTemplates = (): Tpl[] => { try { return JSON.parse(localStorage.getItem('studio.templates') || '[]') } catch { return [] } }
function applyTemplate(p: Project, tp: Tpl): Project {
  const capped = p.texts.some((x) => x.cap)
  return {
    ...p,
    clips: p.clips.map((c, i) => ({
      ...c, look: tp.look,
      motion: tp.motion === 'zoom' ? (i % 2 ? 'zoom-out' : 'zoom-in') : tp.motion === 'pan' ? (i % 2 ? 'pan-right' : 'pan-left') : tp.motion === 'slow' ? 'zoom-in' : 'none',
      trans: i === 0 ? { kind: 'none', dur: 0.5 } : { ...tp.trans, dur: Math.max(0.1, Math.min(tp.trans.dur, clipLen(c) - 0.05, clipLen(p.clips[i - 1]) - 0.05)) },
    })),
    texts: p.texts.map((x) => (x.cap || !capped ? { ...x, ...capStyle(tp.cap) } : x)),
  }
}
function snapToBeats(p: Project, media: Record<string, Media>, marks: number[]): [Project, number] {
  const clips = p.clips.map((c) => ({ ...c }))
  let start = 0, moved = 0
  clips.forEach((c, i) => {
    start -= overlapOf(clips, i)
    const end = start + clipLen(c)
    if (i < clips.length - 1 && marks.length) {
      const b = marks.reduce((best, m) => (Math.abs(m - end) < Math.abs(best - end) ? m : best), marks[0])
      const nl = b - start, top = media[c.media]?.kind === 'video' ? media[c.media].duration : 3600
      if (nl >= 0.4 && Math.abs(b - end) < 1.2) {
        const out = +(c.in + nl * c.speed).toFixed(3)
        if (out <= top && Math.abs(out - c.out) > 0.005) { c.out = out; moved++ }
      }
    }
    start += clipLen(c)
  })
  return [{ ...p, clips }, moved]
}
const beatMarks = (p: Project, b: { media: string; beats: number[] } | null) =>
  !b ? [] : p.audio.filter((a) => a.media === b.media).flatMap((a) => b.beats.filter((t) => t >= a.in && t <= a.out).map((t) => a.start + t - a.in))

function Tool({ icon, title, note, children, busy }: { icon: React.ReactNode; title: string; note: string; children: React.ReactNode; busy?: boolean }) {
  return (
    <div className={`rounded-xl p-3 space-y-2.5 transition ${busy ? 'bg-cyan-400/[.06] ring-1 ring-cyan-400/40' : 'bg-white/[.03] ring-1 ring-white/[.06] hover:ring-white/15'}`}>
      <div className="flex gap-2.5">
        <div className="w-8 h-8 rounded-lg grid place-items-center bg-gradient-to-br from-cyan-500/25 to-violet-500/25 text-cyan-100 shrink-0">{icon}</div>
        <div className="min-w-0"><div className="text-[13px] font-medium text-white">{title}</div><div className="text-[11px] text-slate-400 leading-snug">{note}</div></div>
      </div>
      {children}
    </div>
  )
}
const runBtn = 'w-full h-8 rounded-lg text-xs font-medium bg-gradient-to-r from-cyan-400 to-violet-400 text-black hover:brightness-110 disabled:opacity-40 disabled:cursor-not-allowed flex items-center justify-center gap-1.5'

function SmartTools({ p, media, ai, run, commit, beats, seek }: {
  p: Project; media: Record<string, Media>; ai: AiState; run: (tool: string, args: Record<string, any>) => void
  commit: (p: Project) => void; beats: { media: string; bpm: number; beats: number[] } | null; seek: (t: number) => void
}) {
  const [lang, setLang] = useState('auto')
  const [n, setN] = useState(3)
  const [style, setStyle] = useState<CapStyle>('words')
  const [pos, setPos] = useState(0.78)
  const [music, setMusic] = useState('')
  const [list, setList] = useState(false)
  const busy = ai?.status === 'running'
  const caps = p.texts.filter((x) => x.cap).sort((a, b) => a.start - b.start)
  const talk = p.clips.filter((c) => media[c.media]?.kind === 'video' && media[c.media]?.has_audio)
  const cleaned = talk.filter((c) => c.denoise).length
  const tracks = Array.from(new Set(p.audio.map((a) => a.media)))
  const mus = music && tracks.includes(music) ? music : tracks[0] || ''
  const now = (tool: string) => busy && ai?.tool === tool
  const pill = (on: boolean) => `h-7 px-2 rounded-md text-[11px] ${on ? 'bg-white text-black' : 'bg-white/5 text-slate-300 hover:bg-white/10'}`
  return (
    <div className="space-y-2.5">
      {busy && <Working compact title={{ captions: 'Making captions', beats: 'Finding the beat', reframe: 'Reframing' }[ai!.tool!] || 'Working'} step={ai?.step} />}
      <Tool icon={<Captions size={16} />} title="Auto captions" note="Listens to the speech and writes timed captions in any language." busy={now('captions')}>
        <div className="flex gap-1">{[['auto', 'Detect language'], ['en', 'English']].map(([k, l]) => <button key={k} className={`${pill(lang === k)} flex-1`} onClick={() => setLang(k)}>{l}</button>)}</div>
        <div className="grid grid-cols-2 gap-1">{CAP_STYLES.map(([k, l, s]) => (
          <button key={k} onClick={() => setStyle(k)} className={`h-9 rounded-md text-[11px] font-bold ring-1 transition ${style === k ? 'ring-cyan-400 bg-cyan-400/10' : 'ring-white/10 bg-black/30 hover:ring-white/25'}`}
            style={{ color: s.color, fontFamily: FONT_CSS[s.font!] }}><span style={s.bg ? { background: s.bg, padding: '1px 5px', borderRadius: 3 } : { textShadow: '0 1px 3px #000' }}>{l}</span></button>))}</div>
        <div className="flex items-center gap-1 text-[11px] text-slate-400">
          Words<div className="flex gap-0.5 ml-1">{[1, 2, 3, 4].map((k) => <button key={k} className={`${pill(n === k)} w-7`} onClick={() => setN(k)}>{k}</button>)}</div>
          <div className="flex-1" />{[['Low', 0.78], ['Mid', 0.6]].map(([l, y]) => <button key={l} className={pill(pos === y)} onClick={() => setPos(y as number)}>{l}</button>)}
        </div>
        <button className={runBtn} disabled={busy || !talk.length} onClick={() => run('captions', { lang, words: n, style, pos })}>
          <Sparkles size={13} />{caps.length ? 'Make captions again' : 'Generate captions'}</button>
        {!talk.length && <div className="text-[10px] text-slate-500">Add a video with sound first.</div>}
        {caps.length > 0 && <>
          <button className="w-full flex items-center justify-between text-[11px] text-slate-300 hover:text-white" onClick={() => setList(!list)}>
            <span>{caps.length} captions · fix the words here</span><span>{list ? '–' : '+'}</span></button>
          {list && <div className="max-h-64 overflow-y-auto scroll-thin space-y-1 pr-1">{caps.map((x) => (
            <div key={x.id} className="flex items-start gap-1.5">
              <button className="text-[10px] text-cyan-300/80 tabular-nums pt-1.5 w-9 shrink-0 text-left hover:text-cyan-200" onClick={() => seek(x.start + 0.01)}>{fmt(x.start)}</button>
              <input dir="auto" className="field bn !h-7 !text-xs flex-1" defaultValue={x.text}
                onBlur={(e) => e.target.value.trim() !== x.text && commit({ ...p, texts: p.texts.map((y) => (y.id === x.id ? { ...y, text: e.target.value.trim() || y.text } : y)) })} />
            </div>))}</div>}
          <div className="flex gap-1">
            <button className="hud-btn flex-1 justify-center !text-[11px]" onClick={() => commit({ ...p, texts: p.texts.map((x) => (x.cap ? { ...x, ...capStyle(style), y: pos } : x)) })}>Restyle all</button>
            <button className="hud-btn !text-[11px] text-rose-300" onClick={() => commit({ ...p, texts: p.texts.filter((x) => !x.cap) })}>Remove all</button>
          </div>
        </>}
      </Tool>
      <Tool icon={<AudioLines size={16} />} title="Clean voice" note="Removes hum, hiss and background noise and evens out the loudness.">
        <button className={runBtn} disabled={!talk.length} onClick={() => commit({ ...p, clips: p.clips.map((c) => (talk.includes(c) ? { ...c, denoise: cleaned < talk.length } : c)), audio: p.audio })}>
          <Sparkles size={13} />{cleaned && cleaned === talk.length ? 'Turn off' : 'Clean every clip'}</button>
        <div className="text-[10px] text-slate-500">{talk.length ? `${cleaned} of ${talk.length} clips cleaned. The first play after turning it on takes a few seconds.` : 'No clip with sound yet.'}</div>
      </Tool>
      <Tool icon={<Crop size={16} />} title="Auto reframe" note="Changes the shape and keeps the subject in the picture." busy={now('reframe')}>
        <div className="grid grid-cols-4 gap-1">{ASPECTS.map(([k, w, h]) => (
          <button key={k} disabled={busy || !p.clips.length} className={pill(p.w === w && p.h === h)}
            onClick={() => { commit({ ...p, w, h }); setTimeout(() => run('reframe', {}), 900) }}>{k}</button>))}</div>
        <div className="text-[10px] text-slate-500">Pick a shape. Fine-tune each clip with Framing in the right panel.</div>
      </Tool>
      <Tool icon={<Activity size={16} />} title="Cut to the beat" note="Finds the beat of your music and moves every cut onto it." busy={now('beats')}>
        {tracks.length ? <>
          {tracks.length > 1 && <select className="field !h-8 !text-xs w-full" value={mus} onChange={(e) => setMusic(e.target.value)}>
            {tracks.map((m) => <option key={m} value={m}>{media[m]?.name}</option>)}</select>}
          <button className={runBtn} disabled={busy || p.clips.length < 2} onClick={() => run('beats', { media: mus })}><Sparkles size={13} />Sync cuts to the beat</button>
          {beats && beats.media === mus && <div className="text-[10px] text-slate-400">{Math.round(beats.bpm)} BPM · {beats.beats.length} beats marked on the music track</div>}
          {p.clips.length < 2 && <div className="text-[10px] text-slate-500">Split the video into a few clips first.</div>}
        </> : <div className="text-[11px] text-slate-500">Add music from Media with + first.</div>}
      </Tool>
    </div>
  )
}

function Templates({ p, commit }: { p: Project; commit: (p: Project) => void }) {
  const [mine, setMine] = useState<Tpl[]>(myTemplates)
  const first = p.clips[0]
  const save = () => {
    const name = prompt('Name for this template', 'My style')?.trim()
    if (!name || !first) return
    const c1 = p.clips[1], cap = p.texts.find((x) => x.cap) || p.texts[0]
    const t: Tpl = { name, note: 'Your template', look: first.look || {}, mine: true,
      motion: first.motion === 'zoom-in' && c1?.motion === 'zoom-out' ? 'zoom' : first.motion?.startsWith('pan') ? 'pan' : first.motion === 'zoom-in' ? 'slow' : 'none',
      trans: c1?.trans || { kind: 'fade', dur: 0.4 }, cap: (CAP_STYLES.find(([, , s]) => cap && s.color === cap.color && s.anim === cap.anim && s.bg === cap.bg)?.[0]) || 'clean' }
    const next = [t, ...mine.filter((x) => x.name !== name)]
    localStorage.setItem('studio.templates', JSON.stringify(next)); setMine(next); toast('Template saved')
  }
  const del = (name: string) => { const next = mine.filter((x) => x.name !== name); localStorage.setItem('studio.templates', JSON.stringify(next)); setMine(next) }
  return (
    <div className="space-y-2.5">
      <div className="text-[11px] text-slate-400 leading-snug">One click sets the colour, movement, transitions and caption style of the whole video. Undo with Ctrl+Z.</div>
      <button className="hud-btn w-full justify-center !text-xs" disabled={!first} onClick={save}><Plus size={13} />Save this video's style as a template</button>
      <div className="grid grid-cols-2 gap-2">
        {[...mine, ...TEMPLATES].map((tp) => (
          <div key={(tp.mine ? 'm-' : '') + tp.name} className="group relative">
            <button disabled={!first} onClick={() => { commit(applyTemplate(p, tp)); toast(`${tp.name} applied`) }} className="w-full text-left disabled:opacity-50">
              <div className="aspect-[4/5] rounded-lg overflow-hidden ring-1 ring-white/10 group-hover:ring-cyan-400/60 transition relative bg-black">
                {first && <img src={thumb(first.media)} alt="" className="w-full h-full object-cover group-hover:scale-105 transition duration-500" style={{ filter: lookCss(tp.look) }} />}
                {vignette(tp.look)}
                <div className="absolute inset-x-0 bottom-1.5 text-center text-[10px] font-bold" style={{ color: capStyle(tp.cap).color, fontSize: 10, fontFamily: FONT_CSS[capStyle(tp.cap).font!], WebkitTextStroke: capStyle(tp.cap).stroke ? '0.5px #000' : undefined }}>
                  <span style={capStyle(tp.cap).bg ? { background: '#000', padding: '1px 4px', borderRadius: 2 } : { textShadow: '0 1px 3px #000' }}>Aa caption</span></div>
              </div>
              <div className="mt-1 text-[11px] text-white truncate">{tp.name}</div>
              <div className="text-[10px] text-slate-500 leading-tight line-clamp-2">{tp.note}</div>
            </button>
            {tp.mine && <button className="absolute top-1 right-1 p-1 rounded bg-black/70 text-slate-300 hover:text-rose-300 opacity-0 group-hover:opacity-100" title="Delete template" onClick={() => del(tp.name)}><Trash2 size={11} /></button>}
          </div>
        ))}
      </div>
      {!first && <div className="text-[11px] text-slate-500">Add a video first to see the looks on it.</div>}
    </div>
  )
}

function LeftPanel(props: React.ComponentProps<typeof MediaBin> & React.ComponentProps<typeof SmartTools>) {
  const [tab, setTab] = useState<'media' | 'smart' | 'look'>('media')
  useEffect(() => { if (props.ai?.status === 'running') setTab('smart') }, [props.ai?.status])
  return (
    <aside className="lg:w-72 shrink-0 border-b lg:border-b-0 lg:border-r border-[var(--color-line)] flex flex-col max-h-[34vh] lg:max-h-none min-h-0">
      <div className="flex p-1.5 gap-1 border-b border-[var(--color-line)] shrink-0">
        {([['media', 'Media', <Video size={13} key="a" />], ['smart', 'Smart tools', <Sparkles size={13} key="b" />], ['look', 'Templates', <Palette size={13} key="c" />]] as const).map(([k, l, ic]) => (
          <button key={k} onClick={() => setTab(k)} className={`flex-1 h-8 rounded-lg text-[11px] flex items-center justify-center gap-1 transition ${tab === k ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-white'}`}>
            {ic}{l}{k === 'smart' && props.ai?.status === 'running' && <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />}</button>
        ))}
      </div>
      <div className="flex-1 min-h-0 overflow-y-auto scroll-thin p-3">
        {tab === 'media' ? <MediaBin {...props} /> : tab === 'smart' ? <SmartTools {...props} /> : <Templates p={props.p} commit={props.commit} />}
      </div>
    </aside>
  )
}

// ── media bin ────────────────────────────────────────────────────────────────
function MediaBin({ media, setMedia, onAdd, onOverlay, onText }: {
  media: Record<string, Media>; setMedia: (f: (m: Record<string, Media>) => Record<string, Media>) => void
  onAdd: (mid: string, m: Media) => void; onOverlay: (mid: string, m: Media) => void; onText: () => void
}) {
  const [busy, setBusy] = useState('')
  const [name, setName] = useState('')
  const conn = useStore((s) => s.conn)
  const got = (r: any) => { const { id, ...m } = r.media; setMedia((x) => ({ ...x, [id]: m })); return [id, m] as [string, Media] }
  const upload = async (files: FileList | null) => {
    for (const f of Array.from(files || [])) {
      setBusy(f.name)
      try {
        const res = await fetch(`${conn!.base}/api/video/studio/upload`, {
          method: 'POST', body: f,
          headers: { 'X-Token': conn!.token, 'X-Session': localStorage.getItem('session') || '', 'X-Filename': encodeURIComponent(f.name) },
        })
        const r = await res.json()
        if (!res.ok) throw new Error(r.error || 'Upload failed')
        got(r)
      } catch (e) { err(e) }
    }
    setBusy('')
  }
  const byName = async () => {
    if (!name.trim()) return
    setBusy(name)
    try { got(await post('/api/video/studio/media', { path: name.trim() })); setName('') } catch (e) { err(e) }
    setBusy('')
  }
  const list = Object.entries(media).sort((a: any, b: any) => (b[1].added || 0) - (a[1].added || 0))
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2">
        <label className="btn btn-primary !h-9 text-sm cursor-pointer justify-center">
          {busy ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}Import
          <input type="file" multiple accept="video/*,audio/*,image/*" className="hidden" onChange={(e) => { upload(e.target.files); e.target.value = '' }} />
        </label>
        <button className="btn !h-9 text-sm justify-center" onClick={onText}><Type size={15} />Text</button>
      </div>
      <div className="flex gap-1.5">
        <input className="field flex-1 !h-9 text-sm" placeholder="Or a file name on this PC" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && byName()} />
        <button className="hud-btn" onClick={byName} title="Add"><Plus size={15} /></button>
      </div>
      {busy && <div className="text-[11px] text-slate-400 truncate">Adding {busy}…</div>}
      <div className="text-[11px] uppercase tracking-wider text-slate-500">Media</div>
      {!list.length && <div className="text-xs text-slate-500">Import videos, music or pictures, then press + to put them on the timeline.</div>}
      <div className="grid grid-cols-2 lg:grid-cols-1 gap-2">
        {list.map(([mid, m]) => (
          <div key={mid} className="flex items-center gap-2 p-1.5 rounded-lg bg-white/[0.03] hover:bg-white/[0.06] group">
            <div className="w-14 h-10 rounded bg-black/40 overflow-hidden grid place-items-center shrink-0">
              {m.kind === 'audio' ? <Music size={16} className="text-fuchsia-300" /> : <img src={thumb(mid)} alt="" className="w-full h-full object-cover" loading="lazy" />}
            </div>
            <div className="min-w-0 flex-1">
              <div className="text-xs text-white truncate" title={m.name}>{m.name}</div>
              <div className="text-[10px] text-slate-500 flex items-center gap-1">
                {m.kind === 'video' ? <Video size={10} /> : m.kind === 'image' ? <ImageIcon size={10} /> : <Music size={10} />}{m.kind === 'image' ? 'picture' : fmt(m.duration)}
              </div>
            </div>
            {m.kind !== 'audio' && <button className="p-1.5 rounded-md bg-violet-500/15 text-violet-200 hover:bg-violet-500/30" title="Put on top (sticker, logo, picture-in-picture, green screen)" onClick={() => onOverlay(mid, m)}><Layers size={14} /></button>}
            <button className="p-1.5 rounded-md bg-cyan-500/15 text-cyan-200 hover:bg-cyan-500/30" title={m.kind === 'audio' ? 'Add to audio track at playhead' : 'Add to the end of the video'} onClick={() => onAdd(mid, m)}><Plus size={14} /></button>
          </div>
        ))}
      </div>
    </div>
  )
}

// ── preview stage ────────────────────────────────────────────────────────────
const ease3 = (k: number) => 1 - Math.pow(1 - k, 3)
const easeIO = (k: number) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2)
/** How a main-track clip looks at time t because of transitions (into it, or a dip to black out of it). */
function transStyle(p: Project, st: number[], k: number, t: number): React.CSSProperties {
  const out: React.CSSProperties = {}
  const c = p.clips[k], tr = c.trans
  if (k > 0 && tr && tr.kind !== 'none') {
    const lt = t - st[k], d = tr.dur
    if (lt < d) {
      const e = easeIO(Math.max(0, lt / d))
      if (tr.kind === 'fade') out.opacity = Math.max(0, lt / d)
      if (tr.kind === 'slide-left') out.transform = `translateX(${(1 - e) * 100}%)`
      if (tr.kind === 'slide-up') out.transform = `translateY(${(1 - e) * 100}%)`
      if (tr.kind === 'zoom') { const z = ease3(Math.max(0, lt / d)); out.opacity = z; out.transform = `scale(${1.35 - 0.35 * z})` }
      if (tr.kind === 'wipe') out.clipPath = `inset(0% ${(1 - e) * 100}% 0% 0%)`
      if (tr.kind === 'black' && lt < d / 2) out.opacity = lt / (d / 2)
    }
  }
  const nx = p.clips[k + 1]
  if (nx?.trans?.kind === 'black') {
    const half = nx.trans.dur / 2, s = st[k + 1] - half
    if (t >= s) out.opacity = Math.max(0, 1 - (t - s) / half)
  }
  return out
}
function motionOf(c: Clip, u: number) {
  if (c.motion === 'zoom-in') return `scale(${1 + 0.18 * u})`
  if (c.motion === 'zoom-out') return `scale(${1.18 - 0.18 * u})`
  if (c.motion === 'pan-left') return `scale(1.15) translateX(${4 - 8 * u}%)`
  if (c.motion === 'pan-right') return `scale(1.15) translateX(${-4 + 8 * u}%)`
  return undefined
}
const vignette = (l?: Look) => {
  const v = l?.details?.vignette || 0
  return v > 0 ? <div className="absolute inset-0 pointer-events-none" style={{ background: `radial-gradient(ellipse at center, transparent 45%, rgba(0,0,0,${Math.min(0.9, v * 0.85)}) 100%)` }} /> : null
}

/** One layer of the main track. Two of these take turns (odd / even clips), so a transition can show both
 *  clips and the next clip is already loaded before the cut. */
function ClipLayer({ c, m, start, t, playing, sc, show, style, z }: {
  c: Clip | null; m?: Media; start: number; t: number; playing: boolean; sc: number; show: boolean; style: React.CSSProperties; z: number
}) {
  const v = useRef<HTMLVideoElement>(null), b = useRef<HTMLVideoElement>(null)
  const isVid = !!c && m?.kind === 'video'
  const blur = !!c && !!c.bgblur && c.fit === 'contain'
  useEffect(() => {
    for (const el of [v.current, blur ? b.current : null]) {
      if (!el) continue
      if (!isVid) { if (!el.paused) el.pause(); continue }
      const url = c!.denoise && el === v.current ? cleanUrl(c!.media) : file(c!.media)
      if (el.dataset.src !== url) { el.src = url; el.dataset.src = url }
      const want = Math.max(c!.in, c!.in + (t - start) * c!.speed)
      el.playbackRate = c!.speed
      if (el === v.current) { el.volume = Math.min(1, c!.volume); el.muted = c!.volume === 0 || !show } else el.muted = true
      const run = playing && show
      if (Math.abs(el.currentTime - want) > (run ? 0.3 : 0.03)) { try { el.currentTime = want } catch { /* not loaded yet */ } }
      if (run && el.paused) el.play().catch(() => {})
      if (!run && !el.paused) el.pause()
    }
  }, [t, playing, show, c?.id, c?.media, c?.in, c?.out, c?.speed, c?.volume, c?.denoise, blur])
  const u = c ? Math.max(0, Math.min(1, (t - start) / clipLen(c))) : 0
  const filter = lookCss(c?.look, sc)
  const op = `${(c?.fx ?? 0.5) * 100}% ${(c?.fy ?? 0.5) * 100}%`
  return (
    <div className="absolute inset-0" style={{ visibility: show ? 'visible' : 'hidden', zIndex: z, ...style }}>
      <div className="absolute inset-0" style={{ transform: c ? motionOf(c, u) : undefined, transformOrigin: '50% 40%' }}>
        {blur && (isVid
          ? <video ref={b} playsInline muted preload="auto" className="absolute inset-0 w-full h-full" style={{ objectFit: 'cover', filter: `blur(${Math.max(8, 60 * sc)}px) brightness(.8)`, transform: 'scale(1.15)' }} />
          : <img src={file(c!.media)} alt="" className="absolute inset-0 w-full h-full" style={{ objectFit: 'cover', filter: `blur(${Math.max(8, 60 * sc)}px) brightness(.8)`, transform: 'scale(1.15)' }} />)}
        <video ref={v} playsInline preload="auto" className="absolute inset-0 w-full h-full" style={{ objectFit: c?.fit || 'cover', objectPosition: op, filter, display: isVid ? 'block' : 'none' }} />
        {c && m?.kind === 'image' && <img src={file(c.media)} alt="" className="absolute inset-0 w-full h-full" style={{ objectFit: c.fit, objectPosition: op, filter }} />}
      </div>
      {vignette(c?.look)}
    </div>
  )
}

/** A sticker / logo / picture-in-picture on top of the video. */
function OverlayLayer({ o, m, t, playing, sc, W, H, selected, onDown }: {
  o: Ovl; m?: Media; t: number; playing: boolean; sc: number; W: number; H: number; selected: boolean; onDown: (e: React.PointerEvent) => void
}) {
  const v = useRef<HTMLVideoElement>(null)
  const show = t >= o.start && t < o.start + o.dur
  // the see-through copy is made on the PC; ask for it only once the settings stop changing
  const [key, setKey] = useState('')
  useEffect(() => {
    if (!o.key) { setKey(''); return }
    const h = setTimeout(() => setKey(`${o.key}|${o.keyStrength}`), 700)
    return () => clearTimeout(h)
  }, [o.key, o.keyStrength])
  const src = key ? mediaUrl(`/api/video/studio/media/${o.media}/keyed?color=${encodeURIComponent(key.split('|')[0])}&strength=${key.split('|')[1]}`) : file(o.media)
  useEffect(() => {
    const el = v.current
    if (!el || m?.kind !== 'video') return
    const want = o.in + Math.max(0, t - o.start)
    el.volume = Math.min(1, o.volume); el.muted = o.volume === 0 || !show || !!o.key
    const run = playing && show
    if (Math.abs(el.currentTime - want) > (run ? 0.3 : 0.03)) { try { el.currentTime = want } catch { /* not loaded yet */ } }
    if (run && el.paused) el.play().catch(() => {})
    if (!run && !el.paused) el.pause()
  }, [t, playing, show, o.in, o.start, o.volume, src])
  const r = o.round ? 24 * sc : 0
  return (
    <div onPointerDown={onDown} className={`absolute cursor-move ${selected ? 'outline outline-2 outline-violet-400/80 outline-offset-2' : ''}`}
      style={{ left: o.x * W, top: o.y * H, width: o.w * W, transform: 'translate(-50%,-50%)', opacity: o.opacity, zIndex: 6, visibility: show ? 'visible' : 'hidden' }}>
      <div style={{ ...animStyle(o.anim === 'words' ? 'pop' : o.anim, t - o.start, o.dur), filter: lookCss(o.look, sc) || undefined }}>
        {m?.kind === 'video'
          ? <video ref={v} key={src} src={src} playsInline preload="auto" className="block w-full h-auto" style={{ borderRadius: r }} />
          : <img src={src} alt="" draggable={false} className="block w-full h-auto" style={{ borderRadius: r }} />}
      </div>
      {o.key && key !== `${o.key}|${o.keyStrength}` && <span className="absolute -top-5 left-0 text-[10px] text-violet-200 bg-black/70 rounded px-1 whitespace-nowrap">removing background…</span>}
    </div>
  )
}

function Stage({ p, media, t, playing, sel, setSel, setP, commit, scan }: {
  p: Project; media: Record<string, Media>; t: number; playing: boolean; sel: Sel; setSel: (s: Sel) => void
  setP: (p: Project) => void; commit: (p: Project, before?: Project) => void; scan?: string
}) {
  const box = useRef<HTMLDivElement>(null)
  const auds = useRef<Record<string, HTMLAudioElement | null>>({})
  const [size, setSize] = useState({ w: 0, h: 0 })
  useLayoutEffect(() => {
    const el = box.current!
    const ro = new ResizeObserver(() => {
      const W = el.clientWidth - 24, H = el.clientHeight - 24, r = p.w / p.h
      setSize(W / H > r ? { w: H * r, h: H } : { w: W, h: W / r })
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [p.w, p.h])
  const sc = size.w / p.w

  // the clips under the playhead (two during a crossfade); each parity has its own layer
  const st = useMemo(() => starts(p), [p.clips])
  const act = p.clips.map((_, k) => k).filter((k) => t >= st[k] && t < st[k] + clipLen(p.clips[k]))
  const slot = (s: number) => {
    const a = act.find((k) => k % 2 === s)
    return a !== undefined ? a : p.clips.findIndex((_, k) => k % 2 === s && st[k] > t)
  }
  const slots = [slot(0), slot(1)]
  // white flash between two clips
  let flash = 0
  p.clips.forEach((c, k) => {
    if (k > 0 && c.trans?.kind === 'white') {
      const h = c.trans.dur / 2, d = t - st[k]
      if (d >= -h && d < 0) flash = Math.max(flash, (d + h) / h)
      else if (d >= 0 && d < h) flash = Math.max(flash, 1 - d / h)
    }
  })

  // keep every <audio> in step with the playhead
  useEffect(() => {
    for (const a of p.audio) {
      const el = auds.current[a.id]
      if (!el) continue
      const inside = t >= a.start && t < a.start + a.out - a.in
      el.volume = Math.min(1, a.volume)
      if (!inside || !playing) { if (!el.paused) el.pause(); if (inside) { const w = a.in + t - a.start; if (Math.abs(el.currentTime - w) > 0.05) el.currentTime = w } continue }
      const want = a.in + t - a.start
      if (Math.abs(el.currentTime - want) > 0.3) el.currentTime = want
      if (el.paused) el.play().catch(() => {})
    }
  }, [t, playing])

  // drag a text or an overlay on the picture
  const drag = (e: React.PointerEvent, kind: 'text' | 'overlay', id: string, x0: number, y0: number) => {
    e.stopPropagation(); setSel({ kind, id })
    const before = p, r = box.current!.querySelector('[data-stage]')!.getBoundingClientRect()
    const ox = e.clientX, oy = e.clientY
    let last = p
    const move = (ev: PointerEvent) => {
      const nx = Math.max(0, Math.min(1, x0 + (ev.clientX - ox) / r.width)), ny = Math.max(0, Math.min(1, y0 + (ev.clientY - oy) / r.height))
      last = kind === 'text'
        ? { ...before, texts: before.texts.map((y) => (y.id === id ? { ...y, x: nx, y: ny } : y)) }
        : { ...before, overlays: before.overlays.map((y) => (y.id === id ? { ...y, x: nx, y: ny } : y)) }
      setP(last)
    }
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); if (last !== before) commit(last, before) }
    addEventListener('pointermove', move); addEventListener('pointerup', up)
  }

  const textStyle = (x: Txt): React.CSSProperties => ({
    display: 'inline-block', fontFamily: FONT_CSS[x.font], fontWeight: 800, lineHeight: 1.15, whiteSpace: 'pre-wrap',
    fontSize: x.size * sc, color: x.color,
    ...(x.bg ? { background: x.bg, padding: '0.15em 0.45em', borderRadius: '0.25em' } : {}),
    ...(x.stroke ? { textShadow: '0 0 6px #000, 0 3px 12px #000c', WebkitTextStroke: `${Math.max(1, 2 * sc)}px #000`, paintOrder: 'stroke fill' } : {}),
  })
  const words = (x: Txt) => {
    const n = x.text.split(/\s+/).filter(Boolean).length
    const gap = Math.min(0.35, Math.max(0.08, (x.dur - 0.3) / Math.max(n, 1)))
    let j = -1
    return x.text.split('\n').map((line, li) => (
      <span key={li}>{li > 0 && <br />}{line.split(' ').filter(Boolean).map((w, wi) => {
        j++
        const k = Math.max(0, Math.min(1, (t - x.start - j * gap) / 0.2))
        return <span key={wi} style={{ display: 'inline-block', opacity: k, transform: `scale(${0.6 + 0.4 * ease3(k)})`, marginRight: '0.25em' }}>{w}</span>
      })}</span>
    ))
  }

  return (
    <div ref={box} className="flex-1 min-h-0 grid place-items-center bg-[#03060c]" onPointerDown={() => setSel(null)}>
      <div data-stage className="relative overflow-hidden shadow-2xl ring-1 ring-white/10" style={{ width: size.w, height: size.h, background: p.bg }}>
        {slots.map((k, s) => {
          const c = k >= 0 ? p.clips[k] : null
          return <ClipLayer key={s} c={c} m={c ? media[c.media] : undefined} start={k >= 0 ? st[k] : 0} t={t} playing={playing} sc={sc}
            show={k >= 0 && act.includes(k)} style={k >= 0 && act.includes(k) ? transStyle(p, st, k, t) : {}} z={k >= 0 ? 1 + (k % 1000) : 0} />
        })}
        {flash > 0 && <div className="absolute inset-0 bg-white pointer-events-none" style={{ opacity: flash, zIndex: 5 }} />}
        {(p.overlays || []).map((o) => (
          <OverlayLayer key={o.id} o={o} m={media[o.media]} t={t} playing={playing} sc={sc} W={size.w} H={size.h} selected={sel?.id === o.id}
            onDown={(e) => drag(e, 'overlay', o.id, o.x, o.y)} />
        ))}
        {p.texts.filter((x) => t >= x.start && t < x.start + x.dur).map((x) => (
          <div key={x.id} onPointerDown={(e) => drag(e, 'text', x.id, x.x, x.y)}
            className={`absolute cursor-move text-center ${sel?.id === x.id ? 'outline outline-2 outline-cyan-400/80 outline-offset-4' : ''}`}
            style={{ left: x.x * size.w, top: x.y * size.h, transform: 'translate(-50%,-50%)', width: 'max-content', maxWidth: size.w * 0.9, zIndex: 10 }}>
            {x.anim === 'words'
              ? <div style={{ ...textStyle(x), opacity: x.dur > 0.8 ? Math.min(1, Math.max(0, (x.dur - (t - x.start)) / 0.22)) : 1 }}>{words(x)}</div>
              : <div style={{ ...textStyle(x), ...animStyle(x.anim, t - x.start, x.dur) }}>{x.text}</div>}
          </div>
        ))}
        {scan && <Scan label={scan} />}
        {!p.clips.length && !p.texts.length && <div className="absolute inset-0 grid place-items-center text-sm text-slate-500 p-6 text-center">Import a video and press + to start.</div>}
      </div>
      {p.audio.map((a) => <audio key={a.id} ref={(el) => { auds.current[a.id] = el }} src={a.denoise ? cleanUrl(a.media) : file(a.media)} preload="auto" />)}
    </div>
  )
}

// ── inspector ────────────────────────────────────────────────────────────────
function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="grid gap-1"><span className="text-[11px] text-slate-400">{label}</span>{children}</label>
}
const chip = (on: boolean) => `px-2 h-7 rounded-md text-xs ${on ? 'bg-cyan-500 text-black' : 'bg-white/5 text-slate-300 hover:bg-white/10'}`

function Section({ title, open: start = false, children }: { title: string; open?: boolean; children: React.ReactNode }) {
  const [open, setOpen] = useState(start)
  return (
    <div className="rounded-lg bg-white/[.03] ring-1 ring-white/5">
      <button className="w-full flex items-center justify-between px-2.5 h-8 text-xs text-slate-200" onClick={() => setOpen(!open)}>
        <span className="flex items-center gap-1.5"><Sparkles size={12} className="text-cyan-300" />{title}</span><span className="text-slate-500">{open ? '–' : '+'}</span>
      </button>
      {open && <div className="px-2.5 pb-2.5 space-y-2.5">{children}</div>}
    </div>
  )
}

/** Colour grade + effects. `live` while a slider moves, `done` when it is let go, `now` for one-click changes. */
function LookEditor({ look, live, done, now, full = true }: {
  look: Look | undefined; live: (l: Look) => void; done: () => void; now: (l: Look) => void; full?: boolean
}) {
  const l = look || {}
  const set = (group: 'adjust' | 'details' | 'effects', k: string, v: number) => ({ ...l, [group]: { ...(l[group] || {}), [k]: v } })
  return <>
    <Field label="Colour look">
      <div className="grid grid-cols-3 gap-1">{PRESETS.map(([k, n]) => (
        <button key={k || 'none'} onClick={() => now({ ...l, preset: k, intensity: l.intensity ?? 1 })} className={`${chip((l.preset || '') === k)} truncate`}>{n}</button>))}</div>
    </Field>
    {l.preset && <Field label={`Strength ${Math.round((l.intensity ?? 1) * 100)}%`}>
      <input type="range" min={0} max={1} step={0.05} value={l.intensity ?? 1} onChange={(e) => live({ ...l, intensity: +e.target.value })} onPointerUp={done} onKeyUp={done} />
    </Field>}
    {full && ADJ.map(([k, n, lo, hi]) => (
      <Field key={k} label={`${n} ${Math.round((l.adjust?.[k] || 0) * 100)}`}>
        <input type="range" min={lo} max={hi} step={0.05} value={l.adjust?.[k] || 0} onChange={(e) => live(set('adjust', k, +e.target.value))} onPointerUp={done} onKeyUp={done}
          onDoubleClick={() => now(set('adjust', k, 0))} />
      </Field>))}
    {full && FX.map(([g, k, n, hi]) => (
      <Field key={k} label={`${n} ${Math.round(((l as any)[g]?.[k] || 0) / hi * 100)}%`}>
        <input type="range" min={0} max={hi} step={hi / 20} value={(l as any)[g]?.[k] || 0} onChange={(e) => live(set(g as any, k, +e.target.value))} onPointerUp={done} onKeyUp={done} />
      </Field>))}
    {(l.preset || Object.values(l.adjust || {}).some(Boolean) || Object.values(l.details || {}).some(Boolean) || Object.values(l.effects || {}).some(Boolean)) &&
      <button className="hud-btn w-full justify-center text-xs" onClick={() => now({})}>Reset look</button>}
    {full && <div className="text-[10px] text-slate-500 leading-snug">The picture here is a close guess. Grain, pixelate and the exact colours show in the HyperFrames preview and the export.</div>}
  </>
}

function TransEditor({ p, c, onNow, onLive, done }: { p: Project; c: Clip; onNow: (tr: Trans) => void; onLive: (tr: Trans) => void; done: () => void }) {
  const i = p.clips.findIndex((x) => x.id === c.id)
  if (i <= 0) return <div className="text-[11px] text-slate-500">The first clip has nothing before it to blend from.</div>
  const tr = c.trans || { kind: 'none', dur: 0.5 }
  const room = Math.max(0.1, Math.min(clipLen(p.clips[i - 1]), clipLen(c)) - 0.05)
  return <>
    <div className="grid grid-cols-2 gap-1">{TRANS.map(([k, n]) => (
      <button key={k} onClick={() => onNow({ kind: k, dur: Math.min(tr.dur, room) })} className={chip(tr.kind === k)}>{n}</button>))}</div>
    {tr.kind !== 'none' && <Field label={`Length ${tr.dur.toFixed(2)} s`}>
      <input type="range" min={0.1} max={Math.min(2, room)} step={0.05} value={Math.min(tr.dur, room)} onChange={(e) => onLive({ ...tr, dur: +e.target.value })} onPointerUp={done} onKeyUp={done} />
    </Field>}
  </>
}

function Inspector({ p, media, sel, setP, commit, onSplit, onDelete, onDuplicate }: {
  p: Project; media: Record<string, Media>; sel: Sel; setP: (p: Project) => void; commit: (p: Project, before?: Project) => void
  onSplit: () => void; onDelete: () => void; onDuplicate: () => void
}) {
  const before = useRef<Project | null>(null)
  // live change while dragging a slider or typing; one undo step when it ends
  const live = (next: Project) => { if (!before.current) before.current = p; setP(next) }
  const done = () => { if (before.current) { commit(p, before.current); before.current = null } }
  const upd = <K extends 'clips' | 'texts' | 'audio' | 'overlays'>(key: K, id: string, ch: Partial<Project[K][number]>, now = false) => {
    const next = { ...p, [key]: (p[key] as any[]).map((x) => (x.id === id ? { ...x, ...ch } : x)) } as Project
    now ? commit(next) : live(next)
  }
  const tools = (split = true) => (
    <div className="flex gap-1.5 pt-1">
      {split && <button className="hud-btn flex-1 justify-center" onClick={onSplit}><Scissors size={14} />Split</button>}
      <button className={`hud-btn ${split ? '' : 'flex-1 justify-center'}`} title="Duplicate" onClick={onDuplicate}><Copy size={14} />{!split && 'Duplicate'}</button>
      <button className="hud-btn text-rose-300" title="Delete" onClick={onDelete}><Trash2 size={14} /></button>
    </div>
  )
  let body: React.ReactNode
  const c = sel?.kind === 'clip' || sel?.kind === 'trans' ? p.clips.find((x) => x.id === sel.id) : undefined
  const x = sel?.kind === 'text' ? p.texts.find((y) => y.id === sel.id) : undefined
  const a = sel?.kind === 'audio' ? p.audio.find((y) => y.id === sel.id) : undefined
  const o = sel?.kind === 'overlay' ? (p.overlays || []).find((y) => y.id === sel.id) : undefined
  if (c && sel?.kind === 'trans') {
    body = <>
      <div className="text-sm text-white">Transition</div>
      <div className="text-[11px] text-slate-500">How the clip before blends into “{media[c.media]?.name || 'this clip'}”.</div>
      <TransEditor p={p} c={c} onNow={(tr) => upd('clips', c.id, { trans: tr }, true)} onLive={(tr) => upd('clips', c.id, { trans: tr })} done={done} />
      {c.trans && c.trans.kind !== 'none' && <button className="hud-btn w-full justify-center text-rose-300" onClick={onDelete}><Trash2 size={14} />Remove transition</button>}
    </>
  } else if (c) {
    const m = media[c.media]
    body = <>
      <div className="text-sm text-white truncate">{m?.name || 'Clip'}</div>
      <div className="text-[11px] text-slate-500">{fmt(c.in)} – {fmt(c.out)} of the source · {fmt(clipLen(c))} on the timeline</div>
      <Field label="Speed">
        <div className="flex flex-wrap gap-1">{SPEEDS.map((s) => (
          <button key={s} onClick={() => upd('clips', c.id, { speed: s }, true)} className={chip(c.speed === s)}>{s}×</button>))}</div>
      </Field>
      {m?.kind === 'video' && <Field label={`Volume ${Math.round(c.volume * 100)}%`}>
        <input type="range" min={0} max={2} step={0.05} value={c.volume} onChange={(e) => upd('clips', c.id, { volume: +e.target.value })} onPointerUp={done} onKeyUp={done} />
      </Field>}
      <Field label="Fit">
        <div className="flex gap-1">{(['cover', 'contain'] as const).map((f) => (
          <button key={f} onClick={() => upd('clips', c.id, { fit: f }, true)}
            className={`flex-1 h-8 rounded-md text-xs ${c.fit === f ? 'bg-cyan-500 text-black' : 'bg-white/5 text-slate-300'}`}>{f === 'cover' ? 'Fill frame' : 'Whole picture'}</button>))}</div>
      </Field>
      {m?.kind === 'video' && m.has_audio && <label className="flex items-center gap-2 text-xs text-slate-300">
        <input type="checkbox" checked={!!c.denoise} onChange={(e) => upd('clips', c.id, { denoise: e.target.checked }, true)} />Clean voice (remove background noise)</label>}
      {c.fit === 'cover' && <Section title="Framing" open={(c.fx ?? 0.5) !== 0.5 || (c.fy ?? 0.5) !== 0.5}>
        <Field label={`Left / right ${Math.round((c.fx ?? 0.5) * 100)}%`}><input type="range" min={0} max={1} step={0.01} value={c.fx ?? 0.5} onChange={(e) => upd('clips', c.id, { fx: +e.target.value })} onPointerUp={done} onKeyUp={done} /></Field>
        <Field label={`Up / down ${Math.round((c.fy ?? 0.5) * 100)}%`}><input type="range" min={0} max={1} step={0.01} value={c.fy ?? 0.5} onChange={(e) => upd('clips', c.id, { fy: +e.target.value })} onPointerUp={done} onKeyUp={done} /></Field>
        <div className="text-[10px] text-slate-500">Moves which part of the picture shows when it is cropped to the frame.</div>
      </Section>}
      {c.fit === 'contain' && <label className="flex items-center gap-2 text-xs text-slate-300">
        <input type="checkbox" checked={!!c.bgblur} onChange={(e) => upd('clips', c.id, { bgblur: e.target.checked }, true)} />Blurred background behind it</label>}
      <Section title="Filters & effects" open={!!c.look?.preset}>
        <LookEditor look={c.look} live={(l) => upd('clips', c.id, { look: l })} done={done} now={(l) => upd('clips', c.id, { look: l }, true)} />
      </Section>
      <Section title="Movement (Ken Burns)" open={!!c.motion && c.motion !== 'none'}>
        <div className="grid grid-cols-2 gap-1">{MOTIONS.map(([k, n]) => (
          <button key={k} onClick={() => upd('clips', c.id, { motion: k }, true)} className={chip((c.motion || 'none') === k)}>{n}</button>))}</div>
      </Section>
      <Section title="Transition in" open={!!c.trans && c.trans.kind !== 'none'}>
        <TransEditor p={p} c={c} onNow={(tr) => upd('clips', c.id, { trans: tr }, true)} onLive={(tr) => upd('clips', c.id, { trans: tr })} done={done} />
      </Section>
      {tools()}
    </>
  } else if (o) {
    const m = media[o.media]
    const top = m?.kind === 'video' ? m.duration - o.in : 36000
    body = <>
      <div className="text-sm text-white truncate flex items-center gap-1.5"><Layers size={14} className="text-violet-300" />{m?.name || 'Overlay'}</div>
      <div className="text-[11px] text-slate-500">Drag it on the picture to move it.</div>
      <Field label="Place">
        <div className="grid grid-cols-3 gap-1">{([['↖', 0.2, 0.15], ['↑', 0.5, 0.15], ['↗', 0.8, 0.15], ['←', 0.2, 0.5], ['•', 0.5, 0.5], ['→', 0.8, 0.5], ['↙', 0.2, 0.85], ['↓', 0.5, 0.85], ['↘', 0.8, 0.85]] as [string, number, number][]).map(([l, px, py]) => (
          <button key={l} className={chip(Math.abs(o.x - px) < 0.02 && Math.abs(o.y - py) < 0.02)} onClick={() => upd('overlays', o.id, { x: px, y: py }, true)}>{l}</button>))}</div>
      </Field>
      <Field label={`Size ${Math.round(o.w * 100)}%`}><input type="range" min={0.05} max={1.5} step={0.01} value={o.w} onChange={(e) => upd('overlays', o.id, { w: +e.target.value })} onPointerUp={done} onKeyUp={done} /></Field>
      <Field label={`See-through ${Math.round((1 - o.opacity) * 100)}%`}><input type="range" min={0} max={1} step={0.05} value={1 - o.opacity} onChange={(e) => upd('overlays', o.id, { opacity: 1 - +e.target.value })} onPointerUp={done} onKeyUp={done} /></Field>
      <label className="flex items-center gap-2 text-xs text-slate-300"><input type="checkbox" checked={o.round} onChange={(e) => upd('overlays', o.id, { round: e.target.checked }, true)} />Rounded corners</label>
      <Field label="Animation">
        <div className="flex flex-wrap gap-1">{ANIMS.filter((k) => k !== 'words').map((k) => (
          <button key={k} onClick={() => upd('overlays', o.id, { anim: k }, true)} className={`${chip(o.anim === k)} capitalize`}>{k}</button>))}</div>
      </Field>
      <Section title="Remove background (green screen)" open={!!o.key}>
        <div className="flex gap-1">{([['Off', ''], ['Green', '#00ff00'], ['Blue', '#0000ff']] as [string, string][]).map(([l, k]) => (
          <button key={l} className={`${chip(o.key.toLowerCase() === k)} flex-1`} onClick={() => upd('overlays', o.id, { key: k }, true)}>{l}</button>))}
          <input type="color" title="Pick any colour" className="w-9 h-7 rounded bg-transparent" value={o.key || '#00ff00'} onChange={(e) => upd('overlays', o.id, { key: e.target.value })} onBlur={done} />
        </div>
        {o.key && <Field label={`Strength ${Math.round(o.keyStrength * 100)}`}>
          <input type="range" min={0.02} max={0.6} step={0.01} value={o.keyStrength} onChange={(e) => upd('overlays', o.id, { keyStrength: +e.target.value })} onPointerUp={done} onKeyUp={done} />
        </Field>}
        {o.key && <div className="text-[10px] text-slate-500">If edges stay coloured, raise the strength. If parts of the person vanish, lower it.</div>}
      </Section>
      <Section title="Filters" open={!!o.look?.preset}>
        <LookEditor full={false} look={o.look} live={(l) => upd('overlays', o.id, { look: l })} done={done} now={(l) => upd('overlays', o.id, { look: l }, true)} />
      </Section>
      {m?.kind === 'video' && m.has_audio && !o.key && <Field label={`Volume ${Math.round(o.volume * 100)}%`}>
        <input type="range" min={0} max={2} step={0.05} value={o.volume} onChange={(e) => upd('overlays', o.id, { volume: +e.target.value })} onPointerUp={done} onKeyUp={done} />
      </Field>}
      <div className="grid grid-cols-2 gap-2">
        <Field label="Starts at (s)"><input type="number" step={0.1} min={0} className="field !h-8 text-sm" value={+o.start.toFixed(2)} onChange={(e) => upd('overlays', o.id, { start: Math.max(0, +e.target.value) })} onBlur={done} /></Field>
        <Field label="Length (s)"><input type="number" step={0.1} min={0.2} className="field !h-8 text-sm" value={+o.dur.toFixed(2)} onChange={(e) => upd('overlays', o.id, { dur: Math.max(0.2, Math.min(top, +e.target.value)) })} onBlur={done} /></Field>
      </div>
      {tools(false)}
    </>
  } else if (x) {
    body = <>
      <Field label="Text"><textarea dir="auto" className="field bn min-h-[70px] text-sm" value={x.text} onChange={(e) => upd('texts', x.id, { text: e.target.value })} onBlur={done} /></Field>
      <Field label={`Size ${Math.round(x.size)}`}><input type="range" min={20} max={260} value={x.size} onChange={(e) => upd('texts', x.id, { size: +e.target.value })} onPointerUp={done} onKeyUp={done} /></Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Colour"><input type="color" className="w-full h-8 rounded bg-transparent" value={x.color} onChange={(e) => upd('texts', x.id, { color: e.target.value })} onBlur={done} /></Field>
        <Field label="Box">
          <div className="flex items-center gap-1.5">
            <input type="checkbox" checked={!!x.bg} onChange={(e) => upd('texts', x.id, { bg: e.target.checked ? '#000000' : '' }, true)} />
            {x.bg && <input type="color" className="flex-1 h-8 rounded bg-transparent" value={x.bg} onChange={(e) => upd('texts', x.id, { bg: e.target.value })} onBlur={done} />}
          </div>
        </Field>
      </div>
      <label className="flex items-center gap-2 text-xs text-slate-300"><input type="checkbox" checked={x.stroke} onChange={(e) => upd('texts', x.id, { stroke: e.target.checked }, true)} />Outline (easy to read on video)</label>
      <Field label="Font">
        <div className="flex flex-wrap gap-1">{FONTS.map(([f, l]) => (
          <button key={f} onClick={() => upd('texts', x.id, { font: f }, true)} style={{ fontFamily: FONT_CSS[f] }} className={chip(x.font === f)}>{l}</button>))}</div>
      </Field>
      <Field label="Animation">
        <div className="flex flex-wrap gap-1">{ANIMS.map((k) => (
          <button key={k} onClick={() => upd('texts', x.id, { anim: k }, true)} className={`${chip(x.anim === k)} capitalize`}>{k === 'words' ? 'Word by word' : k}</button>))}</div>
      </Field>
      <Field label="Position">
        <div className="flex gap-1">{[['Top', 0.15], ['Middle', 0.5], ['Bottom', 0.8]].map(([l, y]) => (
          <button key={l} className="flex-1 h-7 rounded-md text-xs bg-white/5 text-slate-300 hover:bg-white/10" onClick={() => upd('texts', x.id, { x: 0.5, y: y as number }, true)}>{l}</button>))}</div>
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Starts at (s)"><input type="number" step={0.1} min={0} className="field !h-8 text-sm" value={+x.start.toFixed(2)} onChange={(e) => upd('texts', x.id, { start: Math.max(0, +e.target.value) })} onBlur={done} /></Field>
        <Field label="Length (s)"><input type="number" step={0.1} min={0.2} className="field !h-8 text-sm" value={+x.dur.toFixed(2)} onChange={(e) => upd('texts', x.id, { dur: Math.max(0.2, +e.target.value) })} onBlur={done} /></Field>
      </div>
      {tools()}
    </>
  } else if (a) {
    body = <>
      <div className="text-sm text-white truncate">{media[a.media]?.name || 'Audio'}</div>
      <Field label={`Volume ${Math.round(a.volume * 100)}%`}><input type="range" min={0} max={2} step={0.05} value={a.volume} onChange={(e) => upd('audio', a.id, { volume: +e.target.value })} onPointerUp={done} onKeyUp={done} /></Field>
      <label className="flex items-center gap-2 text-xs text-slate-300"><input type="checkbox" checked={!!a.denoise} onChange={(e) => upd('audio', a.id, { denoise: e.target.checked }, true)} />Clean voice (remove background noise)</label>
      <Field label="Starts at (s)"><input type="number" step={0.1} min={0} className="field !h-8 text-sm" value={+a.start.toFixed(2)} onChange={(e) => upd('audio', a.id, { start: Math.max(0, +e.target.value) })} onBlur={done} /></Field>
      {tools()}
    </>
  } else {
    body = <>
      <div className="text-sm text-white">Video settings</div>
      <Field label="Shape">
        <div className="grid grid-cols-4 gap-1">{ASPECTS.map(([k, w, h]) => (
          <button key={k} onClick={() => commit({ ...p, w, h })}
            className={`h-8 rounded-md text-xs ${p.w === w && p.h === h ? 'bg-cyan-500 text-black' : 'bg-white/5 text-slate-300'}`}>{k}</button>))}</div>
      </Field>
      <Field label="Background"><input type="color" className="w-full h-8 rounded bg-transparent" value={p.bg} onChange={(e) => live({ ...p, bg: e.target.value })} onBlur={done} /></Field>
      {p.clips.length > 0 && <Section title="Filter for every clip">
        <LookEditor full={false} look={p.clips[0].look} live={(l) => live({ ...p, clips: p.clips.map((y) => ({ ...y, look: l })) })} done={done}
          now={(l) => commit({ ...p, clips: p.clips.map((y) => ({ ...y, look: l })) })} />
      </Section>}
      <div className="text-[11px] text-slate-500 leading-relaxed pt-1">
        {p.clips.length} clips · {p.texts.length} texts · {(p.overlays || []).length} overlays · {p.audio.length} sounds · {fmt(total(p))}<br />
        Click a clip, text, overlay or sound on the timeline to change it. Click ◆ between two clips for a transition. Drag text and overlays on the picture to move them.<br />
        Keys: Space play · S split · Del delete · ←/→ one frame · Ctrl+Z undo
      </div>
    </>
  }
  return <aside className="lg:w-72 shrink-0 border-t lg:border-t-0 lg:border-l border-[var(--color-line)] p-3 overflow-y-auto scroll-thin max-h-[34vh] lg:max-h-none space-y-3">{body}</aside>
}

// ── timeline ─────────────────────────────────────────────────────────────────
function Timeline({ p, media, t, zoom, sel, setSel, seek, setP, commit, marks = [] }: {
  marks?: number[]; p: Project; media: Record<string, Media>; t: number; zoom: number; sel: Sel; setSel: (s: Sel) => void
  seek: (t: number) => void; setP: (p: Project) => void; commit: (p: Project, before?: Project) => void
}) {
  const scroller = useRef<HTMLDivElement>(null)
  const dur = total(p)
  const width = Math.max((dur + 5) * zoom, 600)
  const st = starts(p)
  const step = zoom > 80 ? 1 : zoom > 30 ? 2 : zoom > 12 ? 5 : 10
  const toTime = (clientX: number) => (clientX - scroller.current!.getBoundingClientRect().left + scroller.current!.scrollLeft - 8) / zoom
  const ovs = p.overlays || []

  /** Generic drag: f gets the moved seconds and returns the new project. */
  const dragging = (e: React.PointerEvent, s: Sel, f: (before: Project, dt: number, x: number) => Project) => {
    e.stopPropagation(); e.preventDefault(); setSel(s)
    const before = p, ox = e.clientX
    let last = p
    const move = (ev: PointerEvent) => { last = f(before, (ev.clientX - ox) / zoom, ev.clientX); setP(last) }
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); if (last !== before) commit(last, before) }
    addEventListener('pointermove', move); addEventListener('pointerup', up)
  }
  const mapC = (b: Project, id: string, f: (c: Clip) => Clip) => ({ ...b, clips: b.clips.map((c) => (c.id === id ? f(c) : c)) })
  const mapT = (b: Project, id: string, f: (c: Txt) => Txt) => ({ ...b, texts: b.texts.map((c) => (c.id === id ? f(c) : c)) })
  const mapA = (b: Project, id: string, f: (c: Aud) => Aud) => ({ ...b, audio: b.audio.map((c) => (c.id === id ? f(c) : c)) })
  const mapO = (b: Project, id: string, f: (c: Ovl) => Ovl) => ({ ...b, overlays: (b.overlays || []).map((c) => (c.id === id ? f(c) : c)) })
  const maxOut = (c: Clip) => (media[c.media]?.kind === 'video' ? media[c.media].duration : 3600)

  const Handle = ({ side, on }: { side: 'l' | 'r'; on: (e: React.PointerEvent) => void }) => (
    <span onPointerDown={on} className={`absolute top-0 bottom-0 w-2 cursor-ew-resize z-10 ${side === 'l' ? 'left-0 rounded-l' : 'right-0 rounded-r'} bg-white/0 hover:bg-white/40`} />
  )
  const ring = (id: string) => (sel?.id === id ? 'ring-2 ring-white' : 'ring-1 ring-black/40')

  return (
    <div ref={scroller} className="overflow-x-auto overflow-y-hidden scroll-thin relative bg-[#070c16]" style={{ height: 214 }}
      onPointerDown={(e) => { if (e.target === e.currentTarget || (e.target as HTMLElement).dataset.lane) { setSel(null); seek(toTime(e.clientX)) } }}>
      <div className="relative" style={{ width: width + 16, height: '100%', paddingLeft: 8 }}>
        {/* ruler */}
        <div className="h-6 relative border-b border-white/10 cursor-pointer" data-lane="1"
          onPointerDown={(e) => {
            e.stopPropagation(); seek(toTime(e.clientX))
            const mv = (ev: PointerEvent) => seek(toTime(ev.clientX))
            const up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up) }
            addEventListener('pointermove', mv); addEventListener('pointerup', up)
          }}>
          {Array.from({ length: Math.ceil(width / zoom / step) + 1 }, (_, k) => k * step).map((s) => (
            <span key={s} className="absolute top-0 h-full border-l border-white/15 text-[10px] text-slate-500 pl-1 pointer-events-none" style={{ left: 8 + s * zoom }}>{fmt(s).replace(/\.\d$/, '')}</span>
          ))}
        </div>
        {/* text lane */}
        <div className="relative h-9 mt-1" data-lane="1">
          {p.texts.map((x) => (
            <div key={x.id} className={`absolute top-0.5 bottom-0.5 rounded bg-amber-500/80 text-[11px] text-black px-2 truncate cursor-grab ${ring(x.id)}`}
              style={{ left: 8 + x.start * zoom, width: Math.max(6, x.dur * zoom) }}
              onPointerDown={(e) => dragging(e, { kind: 'text', id: x.id }, (b, dt) => mapT(b, x.id, (y) => ({ ...y, start: Math.max(0, x.start + dt) })))}>
              <Handle side="l" on={(e) => dragging(e, { kind: 'text', id: x.id }, (b, dt) => mapT(b, x.id, (y) => {
                const s = Math.max(0, Math.min(x.start + x.dur - 0.2, x.start + dt)); return { ...y, start: s, dur: x.start + x.dur - s }
              }))} />
              {x.text}
              <Handle side="r" on={(e) => dragging(e, { kind: 'text', id: x.id }, (b, dt) => mapT(b, x.id, (y) => ({ ...y, dur: Math.max(0.2, x.dur + dt) })))} />
            </div>
          ))}
        </div>
        {/* overlay lane */}
        <div className="relative h-9 mt-1" data-lane="1">
          {ovs.map((o) => {
            const m = media[o.media], top = m?.kind === 'video' ? m.duration : 36000
            return (
              <div key={o.id} className={`absolute top-0.5 bottom-0.5 rounded bg-violet-600/75 text-[11px] text-white px-2 truncate cursor-grab ${ring(o.id)}`}
                style={{ left: 8 + o.start * zoom, width: Math.max(6, o.dur * zoom) }}
                onPointerDown={(e) => dragging(e, { kind: 'overlay', id: o.id }, (b, dt) => mapO(b, o.id, (y) => ({ ...y, start: Math.max(0, o.start + dt) })))}>
                <Handle side="l" on={(e) => dragging(e, { kind: 'overlay', id: o.id }, (b, dt) => mapO(b, o.id, (y) => {
                  const d = Math.max(Math.max(-o.start, m?.kind === 'video' ? -o.in : -o.start), Math.min(o.dur - 0.2, dt))
                  return { ...y, start: o.start + d, dur: o.dur - d, in: m?.kind === 'video' ? o.in + d : o.in }
                }))} />
                <Layers size={10} className="inline mr-1" />{o.key ? '✂ ' : ''}{m?.name}
                <Handle side="r" on={(e) => dragging(e, { kind: 'overlay', id: o.id }, (b, dt) => mapO(b, o.id, (y) => ({ ...y, dur: Math.max(0.2, Math.min(top - o.in, o.dur + dt)) })))} />
              </div>
            )
          })}
        </div>
        {/* main video lane */}
        <div className="relative h-14 mt-1" data-lane="1">
          {p.clips.map((c, i) => {
            const m = media[c.media]
            const fx = !!(c.look?.preset || (c.motion && c.motion !== 'none') || Object.values(c.look?.adjust || {}).some(Boolean) || Object.values(c.look?.effects || {}).some(Boolean))
            return (
              <div key={c.id} className={`absolute top-0 bottom-0 rounded overflow-hidden bg-cyan-700/70 cursor-grab ${ring(c.id)}`}
                style={{ left: 8 + st[i] * zoom, width: Math.max(6, clipLen(c) * zoom), zIndex: i, backgroundImage: m && m.kind !== 'audio' ? `url(${thumb(c.media)})` : undefined, backgroundSize: 'auto 100%', backgroundRepeat: 'repeat-x' }}
                onPointerDown={(e) => dragging(e, { kind: 'clip', id: c.id }, (b, _dt, cx) => {  // drag to reorder
                  const at = toTime(cx), rest = b.clips.filter((y) => y.id !== c.id)
                  let acc = 0, k = 0
                  for (; k < rest.length; k++) { const l = clipLen(rest[k]); if (at < acc + l / 2) break; acc += l }
                  const clips = [...rest]; clips.splice(k, 0, c)
                  return clips.map((y) => y.id).join() === b.clips.map((y) => y.id).join() ? b : { ...b, clips }
                })}>
                <Handle side="l" on={(e) => dragging(e, { kind: 'clip', id: c.id }, (b, dt) => mapC(b, c.id, (y) => ({ ...y, in: Math.max(0, Math.min(c.out - 0.1, c.in + dt * c.speed)) })))} />
                <span className="absolute left-2 bottom-0.5 text-[10px] text-white drop-shadow truncate right-2">{fx ? '✦ ' : ''}{c.speed !== 1 ? `${c.speed}× · ` : ''}{m?.name}</span>
                <Handle side="r" on={(e) => dragging(e, { kind: 'clip', id: c.id }, (b, dt) => mapC(b, c.id, (y) => ({ ...y, out: Math.min(maxOut(c), Math.max(c.in + 0.1, c.out + dt * c.speed)) })))} />
              </div>
            )
          })}
          {/* transition markers between clips */}
          {p.clips.map((c, i) => {
            if (i === 0) return null
            const on = !!c.trans && c.trans.kind !== 'none'
            const ov = overlapOf(p.clips, i)
            return (
              <button key={'tr' + c.id} title={on ? `Transition: ${TRANS.find(([k]) => k === c.trans!.kind)?.[1]}` : 'Add a transition'}
                onPointerDown={(e) => { e.stopPropagation(); setSel({ kind: 'trans', id: c.id }) }}
                className={`absolute top-1/2 w-5 h-5 -translate-x-1/2 -translate-y-1/2 rotate-45 rounded-[4px] grid place-items-center text-[9px] shadow ${sel?.kind === 'trans' && sel.id === c.id ? 'ring-2 ring-white' : ''} ${on ? 'bg-emerald-400 text-black' : 'bg-slate-800/90 text-slate-300 hover:bg-slate-600'}`}
                style={{ left: 8 + (st[i] + ov / 2) * zoom, zIndex: 500 }}>
                <span className="-rotate-45 leading-none">{on ? '◆' : '+'}</span>
              </button>
            )
          })}
        </div>
        {/* audio lane */}
        <div className="relative h-9 mt-1" data-lane="1">
          {marks.map((m, k) => <span key={k} className="absolute top-0 bottom-0 w-px bg-amber-300/70 pointer-events-none z-10" style={{ left: 8 + m * zoom }} />)}
          {p.audio.map((a) => (
            <div key={a.id} className={`absolute top-0.5 bottom-0.5 rounded bg-fuchsia-600/70 text-[11px] text-white px-2 truncate cursor-grab ${ring(a.id)}`}
              style={{ left: 8 + a.start * zoom, width: Math.max(6, (a.out - a.in) * zoom) }}
              onPointerDown={(e) => dragging(e, { kind: 'audio', id: a.id }, (b, dt) => mapA(b, a.id, (y) => ({ ...y, start: Math.max(0, a.start + dt) })))}>
              <Handle side="l" on={(e) => dragging(e, { kind: 'audio', id: a.id }, (b, dt) => mapA(b, a.id, (y) => {
                const d = Math.max(-a.in, Math.min(a.out - a.in - 0.2, dt)); return { ...y, in: a.in + d, start: Math.max(0, a.start + d) }
              }))} />
              <Music size={10} className="inline mr-1" />{media[a.media]?.name}
              <Handle side="r" on={(e) => dragging(e, { kind: 'audio', id: a.id }, (b, dt) => mapA(b, a.id, (y) => ({ ...y, out: Math.min(media[a.media]?.duration || a.out, Math.max(a.in + 0.2, a.out + dt)) })))} />
            </div>
          ))}
        </div>
        {/* playhead */}
        <div className="absolute top-0 bottom-0 w-px bg-rose-400 pointer-events-none z-[600]" style={{ left: 8 + t * zoom }}>
          <span className="absolute -top-0.5 -left-1.5 w-3 h-3 rotate-45 bg-rose-400" />
        </div>
      </div>
    </div>
  )
}
