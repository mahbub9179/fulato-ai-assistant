import { useEffect, useMemo, useRef, useState } from 'react'
import { Aperture, Blend, Camera, Circle, CircleDot, Crosshair, Droplet, Film, Grid2x2, Hexagon, KeyRound, LayoutGrid, Move, PieChart, Pipette, SlidersVertical, Sparkles, Spline, Sun, SwatchBook } from 'lucide-react'
import { clipLen, clipOpts, starts } from '../Editor'
import { toast } from '../api'
import type { GNode } from '../gfx/graph'
import { autoCurves } from './auto'
import { addNode, fresh, patchNode, setG } from './edit'
import { curvesTo, levels, shoot, still } from './frame'
import { LightBox, Luts, Shot, Stills, Versions } from './Gallery'
import { NodeGraph } from './NodeGraph'
import { KeyBox, MixBox, NodeInspector } from './NodeInspector'
import { BlurPal, Curves, Hdr, KindPal, Mixer, Primaries, Qualifier, Slices, ViewModes, Warper } from './Palettes'
import { Parts } from './Pages'
import { ScopeWall } from './Scopes'
import { Tracker, WindowList } from './Windows'
import type { Host } from './host'
import type { useWork } from './useWork'
import type { Work } from './work'

type W = ReturnType<typeof useWork>
const A: [string, string, React.ReactNode][] = [['wheels', 'Primaries', <CircleDot size={16} />], ['hdr', 'HDR zones', <Sun size={16} />], ['mix', 'RGB mixer', <SlidersVertical size={16} />], ['slice', 'Colour slices', <PieChart size={16} />], ['nr', 'Noise reduction', <Sparkles size={16} />], ['cst', 'Camera and colour space', <Camera size={16} />], ['film', 'Film look', <Film size={16} />]]
const B: [string, string, React.ReactNode][] = [['curves', 'Curves', <Spline size={16} />], ['warp', 'Colour warper', <Hexagon size={16} />], ['qual', 'Qualifier', <Pipette size={16} />], ['win', 'Windows', <Circle size={16} />], ['track', 'Tracker', <Crosshair size={16} />], ['blur', 'Blur and sharpen', <Droplet size={16} />], ['key', 'Key', <KeyRound size={16} />], ['size', 'Sizing', <Move size={16} />], ['depth', 'Focus', <Aperture size={16} />], ['node', 'Node settings', <Blend size={16} />]]
const stay = (k: string, d: string) => { try { return localStorage.getItem('studio.' + k) || d } catch { return d } }
/** A colour tool works on the chosen colour node, and makes one when there is none. */
export function colorWork(w: Work): Work {
  if (w.node?.k === 'corr') return w
  let id = ''; const n: GNode = { ...fresh('corr'), id: 'new' }
  const go = (c: Partial<GNode>, now: boolean) => { if (!w.pic && w.target.s !== 'tl') return; let p = w.ed.p(); if (!id) { const [g, i] = addNode(w.g, 'corr', w.sel.at(-1)); id = i; p = setG(p, w.target, g); w.setSel([i]) } p = patchNode(p, w.target, id, c); (now ? w.ed.now : w.ed.live)(p) }
  return { ...w, node: n, live: (c) => go(c, false), now: (c) => go(c, true) }
}
export default function ColorPage({ h, w }: { h: Host; w: W }) {
  const [a, setA] = useState(() => stay('palA', 'wheels')), [b, setB] = useState(() => stay('palB', 'curves')), [side, setSide] = useState('stills'), [light, setLight] = useState(false), [mobPal, setMobPal] = useState('wheels')
  const c = colorWork(w), st = starts(h.p), menu = useRef<HTMLDivElement>(null)
  const open = (k: string) => { if (A.some((x) => x[0] === k)) { setA(k); localStorage.setItem('studio.palA', k) } else { setB(k); localStorage.setItem('studio.palB', k) } setMobPal(k) }
  const newNode = (k: string, p: any = {}, name?: string) => { const [g, id] = addNode(w.g, k, w.sel.at(-1) || w.g.n.at(-1)?.id, p); w.ed.now(setG(w.ed.p(), w.target, name ? { ...g, n: g.n.map((n) => (n.id === id ? { ...n, name } : n)) } : g)); w.setSel([id]) }
  const named = (n: string) => w.g.n.find((x) => x.name === n)
  const pic = async (skip?: string) => { const o = w.optsOf(); return o ? shoot(w.pic, skip ? { ...o, steps: o.steps.map((s) => ({ ...s, g: { ...s.g, n: s.g.n.map((n) => (n.id === skip ? { ...n, off: true } : n)) } })) } : o, 320, w.aspect) : null }
  const curveNode = (cv: any, name: string) => { const old = named(name); if (!old) return newNode('corr', { cv }, name); w.ed.now(setG(w.ed.p(), w.target, { ...w.g, n: w.g.n.map((n) => (n.id === old.id ? { ...n, p: { ...n.p, cv } } : n)) })); w.setSel([old.id]) }
  const auto = async () => {
    const q = await pic(named('Auto')?.id); if (!q) return toast('Stop on a picture first.', false)
    curveNode(autoCurves(q), 'Auto')
  }
  const match = async (id: string) => {
    const i = h.p.clips.findIndex((x) => x.id === id), r = h.p.clips[i], m = h.media[r.media], at = Math.min(clipLen(r) / 2, 1.5), Q = [0.01, 0.1, 0.3, 0.5, 0.7, 0.9, 0.99]
    const ref = await still(r.media, m.kind, r.in + at * r.speed, clipOpts(h.p, h.media, r, st[i], st[i] + at, false), 320, h.p.w / h.p.h), q = await pic(named('Shot match')?.id); if (!ref || !q) return toast('One of the pictures could not be read.', false)
    curveNode(curvesTo(levels(q, Q), levels(ref, Q)), 'Shot match'); toast('Matched to the other shot')
  }
  const pal = (k: string) => ({
    wheels: <Primaries w={c} auto={auto} />, hdr: <Hdr w={c} />, mix: <Mixer w={c} />, slice: <Slices w={c} />, curves: <Curves w={c} />, warp: <Warper w={c} />, qual: <Qualifier w={c} />,
    win: <div className="st-pal st-one"><WindowList w={c} /><ViewModes /></div>, track: <div className="st-pal st-one"><Tracker w={c} /></div>, blur: <BlurPal w={c} />, key: <div className="st-pal st-one"><KeyBox w={c} /><MixBox w={c} /><ViewModes /></div>,
    nr: <KindPal w={w} k="dnoise" add={newNode} note="Smooths grain and colour noise, and keeps edges sharp." />, cst: <KindPal w={w} k="cst" add={newNode} note="Turns log or wide-gamut camera pictures into normal video, or the other way round." />, film: <KindPal w={w} k="film" add={newNode} note="Print curve, halation, bloom, grain, gate weave and flicker in one node." />,
    size: <KindPal w={w} k="xform" add={newNode} note="Pan, tilt, zoom, turn, pitch and yaw inside the grade." />, depth: <KindPal w={w} k="focus" add={newNode} note="Blurs around the place you keep sharp, like a wide-open lens." />, node: <div className="st-pal st-one"><NodeInspector w={w} /></div>,
  } as Record<string, React.ReactNode>)[k]
  useEffect(() => { const f = (e: KeyboardEvent) => { const el = e.target as HTMLElement; if (/INPUT|TEXTAREA|SELECT/.test(el.tagName)) return; if (e.shiftKey && e.key.toLowerCase() === 'h') { e.preventDefault(); document.querySelector<HTMLButtonElement>('[data-high]')?.click() } }; addEventListener('keydown', f); return () => removeEventListener('keydown', f) }, [])
  const thumbs = (ids: string[], put: (id: string, q: HTMLCanvasElement) => void) => { if (h.playing || !w.pic || w.target.path?.length) return; void (async () => { for (const id of ids) { const o = w.optsOf(); if (!o) return; const q = await shoot(w.pic, o, 176, w.aspect, { view: { id, m: 'out' } }).catch(() => null); if (q) put(id, q) } })() }
  const stamp = useMemo(() => ({}), [h.p]), scopes: [string, string][] = [['own', 'Clip'], ...(w.clip?.grp ? [['pre', 'Before'], ['post', 'After']] as [string, string][] : []), ['tl', 'Film']]
  const btn = ([k, n, ic]: [string, string, React.ReactNode], on: boolean) => <button key={k} title={n} aria-label={n} aria-pressed={on} onClick={() => open(k)}>{ic}</button>, title = (k: string) => [...A, ...B].find((x) => x[0] === k)![1]
  const left = <div className="st-panel"><div className="st-tabs" role="tablist">{[['stills', 'Gallery'], ['luts', 'LUTs'], ['vers', 'Versions']].map(([k, l]) => <button key={k} role="tab" aria-selected={side === k} onClick={() => setSide(k)}>{l}</button>)}<span className="flex-1" /><button className="nle-icon" title="LightBox: every clip side by side" aria-label="LightBox" onClick={() => setLight(true)}><LayoutGrid size={14} /></button></div><div className="st-scroll">{side === 'stills' ? <Stills w={w} /> : side === 'luts' ? <Luts w={w} /> : <Versions w={w} />}</div></div>
  const right = <div className="st-panel"><NodeGraph ed={w.ed} target={w.target} setTarget={w.setTarget} sel={w.sel} setSel={w.setSel} color thumbs={thumbs} mobile={h.mob} tools={<div className="nle-segs" role="radiogroup" aria-label="What the nodes work on">{scopes.map(([k, l]) => <button key={k} role="radio" aria-checked={w.scope === k} aria-pressed={w.scope === k} className="nle-chip" onClick={() => w.setScope(k as any)}>{l}</button>)}</div>} /></div>
  const strip = <div className="st-strip" ref={menu}>{h.p.clips.map((x, i) => <div key={x.id} className={`st-clip ${w.clip?.id === x.id ? 'is-on' : ''}`}><button onClick={() => { h.setSel({ kind: 'clip', id: x.id }); h.seek(st[i] + Math.min(clipLen(x) / 2, 1.5)) }} title={h.media[x.media]?.name}><span><b className={x.gfx?.n.length || x.look ? 'is-graded' : ''}>{String(i + 1).padStart(2, '0')}</b>{x.grp && <em>{h.p.groups?.find((g) => g.id === x.grp)?.name}</em>}</span><Shot h={h} id={x.id} wide={120} /></button>{w.clip && w.clip.id !== x.id && <button className="st-match" title="Make the current shot look like this one" onClick={() => match(x.id)}><SwatchBook size={12} />Match</button>}</div>)}{!h.p.clips.length && <span className="st-desc p-3">Add a clip to the timeline first.</span>}</div>
  const bottom = h.mob ? <div className="st-col">{strip}<div className="st-icons is-scroll">{[...A, ...B].map((x) => btn(x, mobPal === x[0]))}</div><div className="st-ph"><b>{title(mobPal)}</b></div><div className="st-palbox">{pal(mobPal)}</div></div>
    : <div className="st-col">{strip}<div className="st-icons"><div>{A.map((x) => btn(x, a === x[0]))}</div><div>{B.map((x) => btn(x, b === x[0]))}</div><div><button title="LightBox" aria-label="LightBox" onClick={() => setLight(true)}><Grid2x2 size={16} /></button></div></div>
      <div className="st-three"><div><div className="st-ph"><b>{title(a)}</b><span>{w.node?.k === 'corr' ? '' : 'A new colour node is made when you change something'}</span></div><div className="st-palbox">{pal(a)}</div></div><div><div className="st-ph"><b>{title(b)}</b></div><div className="st-palbox">{pal(b)}</div></div><ScopeWall box={h.stage} t={h.t} playing={h.playing} stamp={stamp} /></div></div>
  return <><Parts h={h} left={left} right={right} bottom={bottom} names={['Gallery', 'Nodes', 'Grade']} />{light && <LightBox h={h} w={w} close={() => setLight(false)} />}</>
}
