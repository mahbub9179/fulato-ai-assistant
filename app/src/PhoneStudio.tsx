/** Video Studio on a phone without a PC. Editing and export run on the phone (phoneVideo.ts). */
import { motion } from 'framer-motion'
import {
  ArrowLeft, ArrowRight, Check, Clapperboard, Copy, Crop, Download, Gauge, ImagePlus, Maximize, Minus, Music2, Palette, Pause, Pencil, Play, Plus,
  Redo2, Scissors, Share2, Sparkles, Trash2, Type, Undo2, Volume2, X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { toast, useStore } from './api'
import { ask } from './ConfirmDialog'
import {
  cantExport, clipAt, deleteProject, exportVideo, getMedia, importFile, lenOf, listProjects, LOOKS, mediaOf, newClip, Player, saveProject, SHAPES,
  shareVideo, sweepMedia, total, uid, type Clip, type Done, type Media, type Project, type Txt,
} from './phoneVideo'

const err = (e: any) => toast(String(e?.message || e), false)
const clock = (n: number) => `${Math.floor(n / 60)}:${(n % 60).toFixed(1).padStart(4, '0')}`
const COLORS = ['#ffffff', '#ffe14d', '#ff5a5f', '#38bdf8', '#4ade80', '#f472b6', '#111111']

export default function PhoneStudio({ onClose }: { onClose: () => void }) {
  const owner = useStore((s) => s.user?.id || '')
  const [list, setList] = useState<Project[] | null>(null)
  const [open, setOpen] = useState<Project | null>(null)
  const load = () => listProjects(owner).then(setList).catch((e) => { setList([]); err(e) })
  useEffect(() => { sweepMedia(owner).catch(() => {}); load() }, [owner])
  const create = async (w: number, h: number) => {
    const n = (list?.length || 0) + 1
    const p: Project = { id: uid(), owner, name: `My video ${n}`, w, h, clips: [], texts: [], music: null, updated: Date.now(), thumb: '' }
    await saveProject(p).then(() => setOpen(p)).catch(err)
  }
  const remove = async (p: Project) => {
    if (await ask({ title: `Delete "${p.name}"?`, text: 'This cannot be undone. Videos in your gallery are not touched.', yes: 'Delete', danger: true })) await deleteProject(p).then(load).catch(err)
  }
  const no = cantExport()
  if (open) return <Edit key={open.id} first={open} onBack={() => { setOpen(null); load() }} />
  return (
    <motion.div className="nle fixed inset-0 z-50 flex flex-col pt-safe pb-safe" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <header className="flex items-center gap-3 px-3 h-14 border-b border-[var(--nle-line)] shrink-0">
        <button className="w-11 h-11 grid place-items-center" onClick={onClose} aria-label="Close Video Studio"><ArrowLeft size={20} /></button>
        <div className="w-8 h-8 rounded-xl grid place-items-center bg-gradient-to-br from-indigo-500 to-fuchsia-500"><Clapperboard size={16} className="text-white" /></div>
        <h1 className="font-semibold text-[16px]">Video Studio</h1>
      </header>
      <div className="flex-1 overflow-y-auto p-4 grid gap-6 content-start max-w-3xl w-full mx-auto">
        {no && <div role="note" className="nle-panel p-3 text-[13px] leading-relaxed">{no} {/1\.4\.0/.test(no) && <a className="underline" href="https://github.com/mahbub9179/fulato-ai-assistant/releases/latest" target="_blank" rel="noreferrer">Get the newest app</a>}</div>}
        <section className="grid gap-3">
          <h2 className="text-[14px] font-semibold">New video</h2>
          <div className="grid grid-cols-4 gap-2">
            {SHAPES.map(([r, use, w, h]) => (
              <button key={r} className="nle-panel min-h-28 p-2 flex flex-col items-center justify-end gap-1.5" onClick={() => create(w, h)}>
                <span className="grid place-items-center flex-1"><span className="block rounded border-2 border-[var(--nle-acc-hi)]" style={{ width: (w / Math.max(w, h)) * 38, height: (h / Math.max(w, h)) * 38 }} /></span>
                <span className="text-[13px] font-semibold">{r}</span><span className="text-[11px] text-[var(--nle-t2)] text-center leading-tight">{use}</span>
              </button>
            ))}
          </div>
          <p className="text-[12px] text-[var(--nle-t2)]">Everything is edited and saved on this phone. Your videos are not uploaded.</p>
        </section>
        <section className="grid gap-3">
          <h2 className="text-[14px] font-semibold">Your projects</h2>
          {list && !list.length && <p className="text-[13px] text-[var(--nle-t2)]">No projects yet. Choose a shape above to start.</p>}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {list?.map((p) => (
              <div key={p.id} className="nle-panel overflow-hidden">
                <button className="block w-full text-left" onClick={() => setOpen(p)} aria-label={`Open ${p.name}`}>
                  <div className="aspect-video bg-black grid place-items-center">
                    {p.thumb ? <img src={p.thumb} alt="" className="w-full h-full object-contain" /> : <Clapperboard size={22} className="text-[var(--nle-t3)]" />}
                  </div>
                  <div className="px-3 pt-2 text-[13px] font-medium truncate">{p.name}</div>
                </button>
                <div className="flex items-center pl-3">
                  <span className="flex-1 text-[12px] text-[var(--nle-t2)]">{clock(total(p))}</span>
                  <button className="w-11 h-11 grid place-items-center text-[var(--nle-t2)]" onClick={() => remove(p)} aria-label={`Delete ${p.name}`}><Trash2 size={16} /></button>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </motion.div>
  )
}

type Sheet = '' | 'look' | 'speed' | 'volume' | 'length' | 'shape' | 'text' | 'music' | 'export'

function Edit({ first, onBack }: { first: Project; onBack: () => void }) {
  const [p, setP] = useState(first)
  const [t, setT] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [sel, setSel] = useState('')
  const [sheet, setSheet] = useState<Sheet>('')
  const [pps, setPps] = useState(60)
  const [busy, setBusy] = useState('')
  const [ready, setReady] = useState(false)
  const media = useRef(new Map<string, Media>())
  const player = useRef<Player | null>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const strip = useRef<HTMLDivElement>(null)
  const files = useRef<HTMLInputElement>(null)
  const song = useRef<HTMLInputElement>(null)
  const undo = useRef<Project[]>([])
  const redo = useRef<Project[]>([])
  const cur = useRef(p)
  const dirty = useRef(false)
  const dur = total(p), clip = p.clips.find((c) => c.id === sel), text = p.texts.find((x) => x.id === sel)

  useEffect(() => {
    let live = true
    const pl = player.current = new Player(canvas.current!, cur.current, (n, on) => {
      setT(n); setPlaying(on)
      if (on && strip.current) strip.current.scrollLeft = n * ppsRef.current
    })
    Promise.all(mediaOf(first).map((id) => getMedia(first.owner, id))).then((ms) => {
      if (!live) return
      for (const m of ms) if (m) media.current.set(m.id, m)
      if (ms.some((m) => !m)) toast('Some files of this project are missing on this phone.', false)
      pl.addMedia(media.current.values()); pl.update(cur.current); setReady(true)
    }).catch(err)
    const hide = () => { if (document.hidden) { pl.pause(); save() } }
    document.addEventListener('visibilitychange', hide)
    return () => { live = false; document.removeEventListener('visibilitychange', hide); pl.destroy(); save() }
  }, [])
  const ppsRef = useRef(pps); ppsRef.current = pps
  const making = useRef(false)
  useEffect(() => {  // Android's back button: an open sheet first, then the project
    const back = () => { if (making.current) toast('Your video is being made. Tap Cancel to stop it.'); else if (sheet) setSheet(''); else onBack() }
    window.addEventListener('fulato-studio-back', back)
    return () => window.removeEventListener('fulato-studio-back', back)
  }, [sheet])

  const save = () => {
    if (!dirty.current) return
    dirty.current = false
    const q = cur.current, m = q.clips[0] && media.current.get(q.clips[0].media)
    saveProject({ ...q, updated: Date.now(), thumb: m?.thumb || '' }).catch((e) => { dirty.current = true; err(e) })
  }
  useEffect(() => { const h = setTimeout(save, 700); return () => clearTimeout(h) }, [p])

  /** Changes the project. `live` steps (a slider being dragged) join the undo step that started them. */
  const put = (next: Project, live = false) => {
    if (!live) { undo.current.push(cur.current); if (undo.current.length > 60) undo.current.shift(); redo.current = [] }
    cur.current = next; dirty.current = true; setP(next); player.current?.update(next)
  }
  const step = (from: Project[], to: Project[]) => {
    const n = from.pop()
    if (!n) return
    to.push(cur.current); player.current?.pause(); cur.current = n; dirty.current = true; setP(n); player.current?.update(n)
    if (![...n.clips, ...n.texts].some((x) => x.id === sel)) setSel('')
  }
  const setClip = (c: Partial<Clip>, live = false) => put({ ...cur.current, clips: cur.current.clips.map((k) => (k.id === sel ? { ...k, ...c } : k)) }, live)
  const setText = (c: Partial<Txt>, live = false) => put({ ...cur.current, texts: cur.current.texts.map((k) => (k.id === sel ? { ...k, ...c } : k)) }, live)
  const seek = (n: number, scroll = true) => {
    const v = Math.max(0, Math.min(n, total(cur.current)))
    player.current?.pause(); player.current?.seek(v); setT(v)
    if (scroll && strip.current) strip.current.scrollLeft = v * ppsRef.current
  }
  const zoom = (k: number) => {
    const n = Math.max(12, Math.min(240, pps * k)); setPps(n); ppsRef.current = n
    requestAnimationFrame(() => { if (strip.current) strip.current.scrollLeft = t * n })
  }

  const add = async (fs: FileList | null) => {
    const all = [...(fs || [])]
    if (!all.length) return
    player.current?.pause()
    const got: Clip[] = []
    for (let i = 0; i < all.length; i++) {
      setBusy(all.length > 1 ? `Adding ${i + 1} of ${all.length}` : 'Adding')
      try {
        const m = await importFile(first.owner, all[i])
        if (m.kind === 'audio') { err(`"${m.name}" is a sound file. Add it with Music.`); continue }
        media.current.set(m.id, m); player.current?.addMedia([m]); got.push(newClip(m))
      } catch (e) { err(e) }
    }
    setBusy('')
    if (!got.length) return
    const at = clipAt(cur.current, player.current?.t || 0), i = at ? at.i + 1 : 0, clips = [...cur.current.clips]
    clips.splice(i, 0, ...got); put({ ...cur.current, clips }); setSel(got[0].id)
    seek(clips.slice(0, i).reduce((n, c) => n + lenOf(c), 0) + 0.001)
  }
  const addSong = async (f?: File) => {
    if (!f) return
    player.current?.pause(); setBusy('Adding music')
    try {
      const m = await importFile(first.owner, f)
      if (!m.sound) throw new Error(`"${m.name}" has no sound.`)
      media.current.set(m.id, m); player.current?.addMedia([m])
      put({ ...cur.current, music: { media: m.id, name: m.name, volume: 0.6, in: 0, dur: m.dur } }); setSheet('music')
    } catch (e) { err(e) } finally { setBusy('') }
  }
  const addText = () => {
    const start = Math.min(t, Math.max(0, dur - 0.5))
    const x: Txt = { id: uid(), text: 'Your text', start, end: Math.min(dur, start + 3), x: 0.5, y: 0.5, size: 0.075, color: '#ffffff', box: false }
    player.current?.pause(); put({ ...cur.current, texts: [...cur.current.texts, x] }); setSel(x.id); setSheet('text')
  }
  const split = () => {
    const at = clipAt(cur.current, t)
    if (!at) return
    const { clip: c, start, i } = at, cut = c.in + (t - start) * c.speed
    if (t - start < 0.1 || start + lenOf(c) - t < 0.1) return toast('Move the timeline to the place where you want to cut.', false)
    const b = { ...c, id: uid(), in: cut, fade: false }, clips = [...cur.current.clips]
    clips.splice(i, 1, { ...c, out: cut }, b); put({ ...cur.current, clips }); setSel(b.id)
  }
  /** Drops the part of the selected clip before or after the playhead. */
  const cutTo = (side: 'in' | 'out') => {
    if (!clip) return
    const i = p.clips.indexOf(clip), start = p.clips.slice(0, i).reduce((n, c) => n + lenOf(c), 0), cut = clip.in + (t - start) * clip.speed
    if (cut < clip.in + 0.1 || cut > clip.out - 0.1) return toast('Move the timeline to a place inside this clip first.', false)
    setClip({ [side]: cut }); seek(side === 'in' ? start : t - 0.05)
  }
  const move = (d: -1 | 1) => {
    const i = p.clips.findIndex((c) => c.id === sel), clips = [...p.clips]
    if (i + d < 0 || i + d >= clips.length) return
    ;[clips[i], clips[i + d]] = [clips[i + d], clips[i]]; put({ ...p, clips })
    seek(clips.slice(0, i + d).reduce((n, c) => n + lenOf(c), 0) + 0.001)
  }
  const del = () => {
    put({ ...p, clips: p.clips.filter((c) => c.id !== sel), texts: p.texts.filter((c) => c.id !== sel) }); setSel(''); setSheet('')
    seek(Math.min(t, total(cur.current)))
  }
  const dupe = () => {
    if (!clip) return
    const i = p.clips.indexOf(clip), clips = [...p.clips]
    clips.splice(i + 1, 0, { ...clip, id: uid() }); put({ ...p, clips })
  }
  const rename = async () => {
    const n = window.prompt('Project name', p.name)?.trim().slice(0, 80)
    if (n) put({ ...p, name: n })
  }

  // The canvas keeps the project shape; 720 px on the short side is sharp enough for a phone screen.
  const k = 720 / Math.min(p.w, p.h), cw = Math.round((p.w * k) / 2) * 2, ch = Math.round((p.h * k) / 2) * 2
  useEffect(() => { player.current?.update(cur.current) }, [cw, ch])
  const drag = useRef(false)
  const dragText = (e: React.PointerEvent) => {
    if (!text || !drag.current) return
    const r = canvas.current!.getBoundingClientRect(), lim = (n: number) => Math.max(0.05, Math.min(0.95, n))
    setText({ x: Math.abs((e.clientX - r.left) / r.width - 0.5) < 0.02 ? 0.5 : lim((e.clientX - r.left) / r.width), y: lim((e.clientY - r.top) / r.height) }, true)
  }

  const tools: [string, React.ReactNode, () => void, boolean?][] = text ? [
    ['Edit', <Pencil size={18} key="e" />, () => setSheet('text')],
    ['Starts here', <ArrowRight size={18} key="s" />, () => (t < text.end - 0.1 ? setText({ start: t }) : toast('Move the timeline before the end of this text.', false))],
    ['Ends here', <ArrowLeft size={18} key="n" />, () => (t > text.start + 0.1 ? setText({ end: t }) : toast('Move the timeline after the start of this text.', false))],
    ['Delete', <Trash2 size={18} key="d" />, del],
  ] : clip ? [
    ['Split', <Scissors size={18} key="s" />, split],
    ...(clip.kind === 'image' ? [['Length', <Gauge size={18} key="l" />, () => setSheet('length')] as [string, React.ReactNode, () => void]] : [
      ['Cut before', <ArrowRight size={18} key="b" />, () => cutTo('in')], ['Cut after', <ArrowLeft size={18} key="a" />, () => cutTo('out')],
      ['Speed', <Gauge size={18} key="g" />, () => setSheet('speed')], ['Volume', <Volume2 size={18} key="v" />, () => setSheet('volume')],
    ] as [string, React.ReactNode, () => void][]),
    ['Look', <Palette size={18} key="p" />, () => setSheet('look')],
    [clip.fit === 'fit' ? 'Fill' : 'Fit', <Maximize size={18} key="f" />, () => setClip({ fit: clip.fit === 'fit' ? 'fill' : 'fit' })],
    ['Fade in', <Sparkles size={18} key="x" />, () => setClip({ fade: !clip.fade }), clip.fade],
    ['Move left', <ArrowLeft size={18} key="ml" />, () => move(-1)], ['Move right', <ArrowRight size={18} key="mr" />, () => move(1)],
    ['Copy', <Copy size={18} key="c" />, dupe], ['Delete', <Trash2 size={18} key="d" />, del],
  ] : [
    ['Add', <ImagePlus size={18} key="a" />, () => files.current?.click()],
    ...(p.clips.length ? [
      ['Text', <Type size={18} key="t" />, addText], ['Music', <Music2 size={18} key="m" />, () => (p.music ? setSheet('music') : song.current?.click())],
      ['Split', <Scissors size={18} key="s" />, split],
    ] as [string, React.ReactNode, () => void][] : []),
    ['Shape', <Crop size={18} key="r" />, () => setSheet('shape')], ['Rename', <Pencil size={18} key="n" />, rename],
  ]
  const closeSheet = () => setSheet('')

  return (
    <div className="nle fixed inset-0 z-50 flex flex-col pt-safe pb-safe" data-phone-editor>
      <input ref={files} type="file" multiple accept="video/*,image/*" className="hidden" aria-label="Add videos or pictures" onChange={(e) => { add(e.target.files); e.target.value = '' }} />
      <input ref={song} type="file" accept="audio/*" className="hidden" aria-label="Add music" onChange={(e) => { addSong(e.target.files?.[0]); e.target.value = '' }} />
      <header className="flex items-center gap-1 px-1 h-14 border-b border-[var(--nle-line)] shrink-0">
        <button className="w-11 h-11 grid place-items-center" onClick={onBack} aria-label="Back to projects"><ArrowLeft size={20} /></button>
        <span className="flex-1 truncate text-[14px] font-medium">{p.name}</span>
        <button className="w-11 h-11 grid place-items-center disabled:opacity-30" disabled={!undo.current.length} onClick={() => step(undo.current, redo.current)} aria-label="Undo"><Undo2 size={18} /></button>
        <button className="w-11 h-11 grid place-items-center disabled:opacity-30" disabled={!redo.current.length} onClick={() => step(redo.current, undo.current)} aria-label="Redo"><Redo2 size={18} /></button>
        <button className="btn btn-primary !h-10 !px-4 mr-2" disabled={!p.clips.length || !ready} onClick={() => { player.current?.pause(); setSheet('export') }}>Export</button>
      </header>

      <div className="flex-1 min-h-0 bg-black grid place-items-center relative p-2">
        <canvas ref={canvas} width={cw} height={ch} className="max-w-full max-h-full min-h-0 touch-none" style={{ aspectRatio: `${p.w}/${p.h}`, height: p.h >= p.w ? '100%' : 'auto', width: p.h >= p.w ? 'auto' : '100%', objectFit: 'contain' }}
          onPointerDown={(e) => { if (text) { undo.current.push(cur.current); drag.current = true; e.currentTarget.setPointerCapture(e.pointerId) } }}
          onPointerMove={dragText} onPointerUp={() => { drag.current = false }} onPointerCancel={() => { drag.current = false }}
          onClick={() => { if (!text) playing ? player.current?.pause() : player.current?.play() }} aria-label="Preview" />
        {!p.clips.length && !busy && (
          <button className="absolute inset-0 m-auto w-56 h-32 rounded-2xl border border-dashed border-[var(--nle-t3)] grid place-items-center content-center gap-2 text-[14px]" onClick={() => files.current?.click()}>
            <Plus size={24} />Add videos or pictures</button>
        )}
        {busy && <div role="status" className="absolute inset-0 m-auto w-fit h-fit px-4 py-2 rounded-xl bg-[var(--nle-card)] text-[13px]">{busy}…</div>}
      </div>

      <div className="flex items-center gap-1 px-2 h-12 shrink-0">
        <button className="w-11 h-11 grid place-items-center disabled:opacity-30" disabled={!p.clips.length} onClick={() => (playing ? player.current?.pause() : player.current?.play())} aria-label={playing ? 'Pause' : 'Play'}>
          {playing ? <Pause size={22} /> : <Play size={22} />}</button>
        <span className="text-[13px] tabular-nums flex-1">{clock(t)} <span className="text-[var(--nle-t2)]">/ {clock(dur)}</span></span>
        <button className="w-11 h-11 grid place-items-center" onClick={() => zoom(1 / 1.5)} aria-label="Zoom out"><Minus size={18} /></button>
        <button className="w-11 h-11 grid place-items-center" onClick={() => zoom(1.5)} aria-label="Zoom in"><Plus size={18} /></button>
      </div>

      <div className="relative h-32 shrink-0 border-t border-[var(--nle-line)]">
        <div ref={strip} className="h-full overflow-x-auto overflow-y-hidden" style={{ touchAction: 'pan-x', scrollbarWidth: 'none' }} aria-label="Timeline" tabIndex={0}
          onPointerDown={() => playing && player.current?.pause()}
          onScroll={(e) => { const n = e.currentTarget.scrollLeft / pps; if (!player.current?.playing && Math.abs(n - t) * pps > 1.5) seek(n, false) }}
          onClick={(e) => { if (e.target === e.currentTarget) setSel('') }}>
          <div className="relative h-full" style={{ width: dur * pps, marginLeft: '50vw', marginRight: '50vw' }} onClick={(e) => { if (e.target === e.currentTarget) setSel('') }}>
            <div className="absolute top-2 h-14 flex">
              {p.clips.map((c) => (
                <button key={c.id} onClick={() => setSel(sel === c.id ? '' : c.id)} aria-pressed={sel === c.id} aria-label={media.current.get(c.media)?.name || 'Clip'}
                  className={`h-14 rounded-md overflow-hidden relative shrink-0 border-2 ${sel === c.id ? 'border-white' : 'border-transparent'}`}
                  style={{ width: lenOf(c) * pps, backgroundImage: `url(${media.current.get(c.media)?.thumb || ''})`, backgroundSize: 'auto 100%', backgroundRepeat: 'repeat-x', backgroundColor: '#2a2d45', boxShadow: 'inset 0 0 0 1px #000' }}>
                  {(c.speed !== 1 || c.volume === 0) && <span className="absolute left-1 bottom-0.5 text-[10px] px-1 rounded bg-black/70 text-white">{c.speed !== 1 ? `${c.speed}x` : 'Muted'}</span>}
                </button>
              ))}
            </div>
            {p.texts.map((x) => (
              <button key={x.id} onClick={() => setSel(sel === x.id ? '' : x.id)} aria-pressed={sel === x.id}
                className={`absolute top-[72px] h-6 rounded px-1.5 text-[11px] text-left truncate border ${sel === x.id ? 'border-white' : 'border-transparent'}`}
                style={{ background: '#7c3aed', color: '#fff', left: x.start * pps, width: Math.max(18, (x.end - x.start) * pps) }}>{x.text}</button>
            ))}
            {p.music && <button onClick={() => setSheet('music')} className="absolute top-[100px] h-6 rounded px-1.5 text-[11px] text-left truncate"
              style={{ background: '#0f766e', color: '#fff', left: 0, width: Math.max(18, Math.min(dur, p.music.dur - p.music.in) * pps) }}>{p.music.name}</button>}
          </div>
        </div>
        <div className="absolute inset-y-0 left-1/2 w-0.5 -translate-x-1/2 bg-white pointer-events-none" />
      </div>

      <div className="flex overflow-x-auto border-t border-[var(--nle-line)] shrink-0 px-1" style={{ scrollbarWidth: 'none' }} role="toolbar" aria-label="Tools">
        {(clip || text) && <button className="w-11 shrink-0 grid place-items-center border-r border-[var(--nle-line)] mr-1" onClick={() => { setSel(''); setSheet('') }} aria-label="Done"><Check size={18} /></button>}
        {tools.map(([l, ic, fn, on]) => (
          <button key={l} onClick={fn} disabled={!!busy} aria-pressed={on} className={`min-w-[68px] h-16 flex flex-col items-center justify-center gap-1.5 text-[11px] shrink-0 disabled:opacity-40 ${on ? 'text-[var(--nle-acc-hi)]' : ''}`}>{ic}{l}</button>
        ))}
      </div>

      {sheet === 'export' && <ExportSheet p={p} media={media.current} close={closeSheet} making={making} />}
      {sheet === 'shape' && <Bottom title="Shape" close={closeSheet}>
        <div className="grid grid-cols-4 gap-2">{SHAPES.map(([r, use, w, h]) => (
          <button key={r} className="nle-panel min-h-14 text-[13px] font-semibold aria-pressed:!border-[var(--nle-acc-hi)]" aria-pressed={w / h === p.w / p.h} onClick={() => put({ ...p, w, h })}>{r}<span className="block text-[10px] font-normal text-[var(--nle-t2)]">{use}</span></button>
        ))}</div>
      </Bottom>}
      {sheet === 'music' && p.music && <Bottom title={p.music.name} close={closeSheet}>
        <Range label="Volume" value={p.music.volume} min={0} max={1} show={(n) => `${Math.round(n * 100)}%`} set={(n, l) => put({ ...cur.current, music: { ...cur.current.music!, volume: n } }, l)} />
        <Range label="Start the song at" value={p.music.in} min={0} max={Math.max(0.1, p.music.dur - 1)} show={clock} set={(n, l) => put({ ...cur.current, music: { ...cur.current.music!, in: n } }, l)} />
        <div className="flex gap-2">
          <button className="btn flex-1 !h-11 justify-center" onClick={() => song.current?.click()}>Change</button>
          <button className="btn flex-1 !h-11 justify-center" onClick={() => { put({ ...p, music: null }); closeSheet() }}>Remove</button>
        </div>
      </Bottom>}
      {clip && sheet === 'speed' && <Bottom title="Speed" close={closeSheet}>
        <div className="grid grid-cols-5 gap-2">{[0.5, 0.75, 1, 1.5, 2].map((s) => <button key={s} className="nle-panel h-12 text-[14px] aria-pressed:!border-[var(--nle-acc-hi)]" aria-pressed={clip.speed === s} onClick={() => setClip({ speed: s })}>{s}x</button>)}</div>
        <p className="text-[12px] text-[var(--nle-t2)]">Voices sound lower when slow and higher when fast.</p>
      </Bottom>}
      {clip && sheet === 'volume' && <Bottom title="Volume" close={closeSheet}><Range label="Clip sound" value={clip.volume} min={0} max={1} show={(n) => `${Math.round(n * 100)}%`} set={(n, l) => setClip({ volume: n }, l)} /></Bottom>}
      {clip && sheet === 'length' && <Bottom title="Picture length" close={closeSheet}><Range label="Seconds" value={clip.out - clip.in} min={0.5} max={15} step={0.1} show={(n) => `${n.toFixed(1)} s`} set={(n, l) => setClip({ in: 0, out: n }, l)} /></Bottom>}
      {clip && sheet === 'look' && <Bottom title="Look" close={closeSheet}>
        <div className="flex gap-2 overflow-x-auto">{LOOKS.map(([n, l]) => (
          <button key={n} className="nle-chip !h-11 shrink-0" aria-pressed={JSON.stringify(l) === JSON.stringify(clip.look)} onClick={() => setClip({ look: l })}>{n}</button>))}</div>
        {([['bright', 'Brightness', 0.5, 1.5], ['contrast', 'Contrast', 0.5, 1.5], ['sat', 'Colour', 0, 2], ['warm', 'Warmth', 0, 0.8]] as const).map(([key, l, a, b]) => (
          <Range key={key} label={l} value={clip.look[key]} min={a} max={b} show={(n) => String(Math.round((key === 'warm' ? n : n - 1) * 100))} set={(n, live) => setClip({ look: { ...clip.look, [key]: n } }, live)} />))}
        <button className="btn !h-11 justify-center" onClick={() => put({ ...p, clips: p.clips.map((c) => ({ ...c, look: clip.look })) })}>Use on every clip</button>
      </Bottom>}
      {text && sheet === 'text' && <Bottom title="Text" close={closeSheet}>
        <textarea className="field !text-[16px]" rows={2} maxLength={300} value={text.text} aria-label="Text" onFocus={(e) => { undo.current.push(cur.current); if (text.text === 'Your text') e.currentTarget.select() }} onChange={(e) => setText({ text: e.target.value }, true)} />
        <Range label="Size" value={text.size} min={0.03} max={0.2} show={(n) => String(Math.round(n * 1000))} set={(n, l) => setText({ size: n }, l)} />
        <div className="flex items-center gap-1 flex-wrap">
          {COLORS.map((c) => <button key={c} className="w-11 h-11 grid place-items-center" aria-label={`Colour ${c}`} aria-pressed={text.color === c} onClick={() => setText({ color: c })}>
            <span className="w-7 h-7 rounded-full border-2" style={{ background: c, borderColor: text.color === c ? 'var(--nle-acc-hi)' : '#555' }} /></button>)}
        </div>
        <label className="flex items-center gap-3 min-h-11 text-[14px]"><input type="checkbox" className="w-5 h-5" checked={text.box} onChange={(e) => setText({ box: e.target.checked })} />Dark box behind the text</label>
        <p className="text-[12px] text-[var(--nle-t2)]">Drag the picture to move the text.</p>
      </Bottom>}
    </div>
  )
}

function Bottom({ title, close, children }: { title: string; close: () => void; children: React.ReactNode }) {
  return (
    <motion.section role="dialog" aria-label={title} initial={{ y: 40, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ duration: 0.16 }}
      className="absolute inset-x-0 bottom-0 pb-safe z-10 rounded-t-2xl border-t border-[var(--nle-line)] bg-[var(--nle-panel)] max-h-[52%] overflow-y-auto">
      <div className="p-4 pt-2 grid gap-3">
        <div className="flex items-center"><h2 className="flex-1 text-[14px] font-semibold truncate">{title}</h2>
          <button className="w-11 h-11 grid place-items-center -mr-2" onClick={close} aria-label="Close"><X size={18} /></button></div>
        {children}
      </div>
    </motion.section>
  )
}

function Range({ label, value, min, max, step = 0.01, show, set }: { label: string; value: number; min: number; max: number; step?: number; show: (n: number) => string; set: (n: number, live: boolean) => void }) {
  const moving = useRef(false)
  return (
    <label className="grid gap-1 text-[13px]"><span className="flex justify-between"><span>{label}</span><span className="tabular-nums text-[var(--nle-t2)]">{show(value)}</span></span>
      <input type="range" className="w-full h-8" min={min} max={max} step={step} value={value} aria-label={label}
        onChange={(e) => { set(+e.target.value, moving.current); moving.current = true }} onPointerUp={() => { moving.current = false }} onKeyUp={() => { moving.current = false }} onBlur={() => { moving.current = false }} />
    </label>
  )
}

function ExportSheet({ p, media, close, making }: { p: Project; media: Map<string, Media>; close: () => void; making: React.RefObject<boolean> }) {
  const [pct, setPct] = useState(-1)
  const [done, setDone] = useState<Done | null>(null)
  const [size, setSize] = useState(1080)
  const stop = useRef<AbortController | null>(null)
  const no = cantExport()
  useEffect(() => () => stop.current?.abort(), [])
  useEffect(() => () => { if (done?.url) URL.revokeObjectURL(done.url) }, [done])
  const go = async () => {
    stop.current = new AbortController(); setPct(0); making.current = true
    try { setDone(await exportVideo(p, media, size, setPct, stop.current.signal)) } catch (e: any) { if (e?.name !== 'AbortError') err(e) } finally { setPct(-1); making.current = false }
  }
  return (
    <div className="absolute inset-0 z-20 bg-black/60">
      <Bottom title={done ? 'Your video is ready' : pct >= 0 ? 'Making your video' : 'Export'} close={() => { stop.current?.abort(); close() }}>
        {no ? <p className="text-[14px] leading-relaxed">{no}</p>
          : done ? <>
            <p className="text-[14px]">{!done.native ? `${done.name} is ready to save.` : done.inGallery ? 'Saved in your gallery, album FULATO.' : 'Share it to save it or send it to another app.'}</p>
            {done.native ? <button className="btn btn-primary !h-12 justify-center" onClick={() => shareVideo().catch(err)}><Share2 size={17} />Share</button>
              : <a className="btn btn-primary !h-12 justify-center" href={done.url} download={done.name}><Download size={17} />Save video</a>}
          </> : pct >= 0 ? <>
            <div className="h-2 rounded-full bg-[var(--nle-card)] overflow-hidden" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100} aria-label="Export"><div className="h-full bg-[var(--nle-acc-hi)]" style={{ width: `${pct}%` }} /></div>
            <p className="text-[13px] tabular-nums">{Math.round(pct)}%. Keep FULATO open until it is done.</p>
            <button className="btn !h-11 justify-center" onClick={() => stop.current?.abort()}>Cancel</button>
          </> : <>
            <div className="grid grid-cols-2 gap-2">{([[1080, 'Best quality'], [720, 'Smaller and faster']] as const).map(([n, l]) => (
              <button key={n} className="nle-panel min-h-14 text-[14px] font-semibold aria-pressed:!border-[var(--nle-acc-hi)]" aria-pressed={size === n} onClick={() => setSize(n)}>{n}p<span className="block text-[11px] font-normal text-[var(--nle-t2)]">{l}</span></button>))}</div>
            <button className="btn btn-primary !h-12 justify-center" onClick={go}>Make video</button>
          </>}
      </Bottom>
    </div>
  )
}
