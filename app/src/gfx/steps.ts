import { alive, chain, type GNode, type Graph } from './graph'
import type { Step } from './engine'
import { COLOR_PRESETS, PRESET_CSS, type Grade } from '../grade'

/** What the picture engine reads from a project. The PC export gets the same list from studio_gfx.steps. */
export type Group = { id: string; name: string; col?: string; pre?: Graph; post?: Graph }
export type GfxClip = { id: string; gfx?: Graph; grp?: string }
export type GfxProject = { groups?: Group[]; gshare?: Record<string, Partial<GNode>>; gtl?: Graph | null; adjust?: { start: number; dur: number; gfx?: Graph; row?: number }[] }
/** Every graph that changes a clip at moment t of the film, in the order they work: group before, clip, group after, adjustment layers, timeline. */
export function stepsAt(p: GfxProject, c: GfxClip, start: number, len: number, t: number, total: number): Step[] {
  const out: Step[] = [], add = (g: Graph | null | undefined, t0: number, dur: number) => { if (alive(g)) out.push({ g: g!, t: Math.max(0, t - t0), dur }) }
  const gr = c.grp ? p.groups?.find((x) => x.id === c.grp) : undefined
  add(gr?.pre, start, len); add(c.gfx, start, len); add(gr?.post, start, len)
  for (const a of p.adjust || []) if (a.gfx && t >= a.start && t < a.start + a.dur) add(a.gfx, a.start, a.dur)
  add(p.gtl, 0, total)
  return out
}
/** Does the engine work on this clip at any time? (then it gets its own canvas) */
export const touched = (p: GfxProject, c: GfxClip, start: number, len: number): boolean => {
  const gr = c.grp ? p.groups?.find((x) => x.id === c.grp) : undefined
  return alive(c.gfx) || alive(gr?.pre) || alive(gr?.post) || alive(p.gtl) || (p.adjust || []).some((a) => alive(a.gfx) && a.start < start + len && a.start + a.dur > start)
}

const N = (k: string, p: Record<string, any>): GNode => ({ id: 'fx_' + k, k, x: 0, y: 0, p })
/** Blur, pixelate and glow of a clip's look, as nodes. Clips without a graph use the simpler path; here it is all one picture. */
export function lookStep(l: Grade | undefined, t: number, dur: number): Step[] {
  const e = l?.effects || {}, n = [...(e.blur ? [N('gblur', { r: e.blur * 14 })] : []), ...(e.pixelate ? [N('mosaic', { s: 4 + e.pixelate * 60 })] : []), ...(e.bloom ? [N('glow', { g: e.bloom * 0.6 })] : [])]
  return n.length ? [{ g: chain(n), t, dur }] : []
}
/** The CSS part of a look: film presets that are not plain colour values. */
export const filmCss = (l?: Grade) => (l?.preset && (l.intensity ?? 1) > 0.25 && !COLOR_PRESETS.some(([id]) => id === l.preset) ? PRESET_CSS[l.preset] || '' : '')
/** The media nodes with what their shared node says. */
export const usedMedia = (steps: Step[], share: Record<string, Partial<GNode>> = {}): { id: string; m: string; at: number }[] => {
  const walk = (g: Graph, t: number): { id: string; m: string; at: number }[] => g.n.flatMap((n) => {
    const s = n.sh ? share[n.sh] : undefined, p = s?.p || n.p
    return [...((s?.k || n.k) === 'media' && p.m && !n.off ? [{ id: n.id, m: p.m as string, at: Math.max(0, (p.at || 0) + t * (p.spd || 1)) }] : []), ...(n.sub ? walk(n.sub, t) : [])]
  })
  return steps.flatMap((s) => walk(s.g, s.t))
}
