import { useEffect, useRef } from 'react'
import type { LiveOpts } from '../gfx/live'

let mod: typeof import('../gfx/live') | null = null
const load = () => import('../gfx/live').then((m) => (mod = m))
/** The clip's picture drawn by the node engine. It rests while nothing changes, and lowers its size while playing if the graphics card can't keep up. */
export function GfxCanvas({ src, opts, on, style }: { src: () => HTMLVideoElement | HTMLImageElement | null; opts: LiveOpts; on: boolean; style?: React.CSSProperties }) {
  const cv = useRef<HTMLCanvasElement>(null), L = useRef({ src, opts, until: 0 })
  L.current.src = src; L.current.opts = opts; L.current.until = performance.now() + 500
  useEffect(() => {
    if (!on) return
    let raf = 0, live = true, last = 0, slow = 0, scale = 1, seen = 0, from: Element | null = null
    const again = () => { L.current.until = performance.now() + 500 }
    const loop = (now: number) => {
      if (!live) return
      raf = requestAnimationFrame(loop)
      const { opts: o, src: s, until } = L.current, el = s(), c = cv.current
      if (el !== from) { from?.removeEventListener('seeked', again); from?.removeEventListener('loadeddata', again); from?.removeEventListener('load', again); from = el; for (const k of ['seeked', 'loadeddata', 'load']) el?.addEventListener(k, again) }
      if (!mod || !el || !c || (now > until && !o.playing && !mod.poked())) { last = now; return }
      if (el instanceof HTMLVideoElement ? el.readyState < 2 : !el.naturalWidth) return
      if (o.playing) {  // a running average of the time between frames
        const d = now - last; if (d < 200) slow = slow * 0.92 + d * 0.08
        if (++seen > 24) { seen = 0; if (slow > 30 && scale > 0.4) scale *= 0.8; else if (slow < 18.5 && scale < 1) scale = Math.min(1, scale * 1.12) }
      } else { scale = 1; slow = 16; seen = 0 }
      last = now
      const d = Math.min(2, devicePixelRatio || 1), k = scale * Math.min(1, (o.playing ? 1280 : 2560) / Math.max(1, c.clientWidth * d, c.clientHeight * d))
      const w = Math.max(2, Math.round(c.clientWidth * d * k)), h = Math.max(2, Math.round(c.clientHeight * d * k))
      if (c.width !== w || c.height !== h) { c.width = w; c.height = h }
      try { mod.drawLive(c, el, o) } catch (e) { console.warn('Effects:', e); live = false }
    }
    if (mod) raf = requestAnimationFrame(loop); else load().then(() => { if (live) raf = requestAnimationFrame(loop) }).catch(() => {})
    return () => { live = false; cancelAnimationFrame(raf); for (const k of ['seeked', 'loadeddata', 'load']) from?.removeEventListener(k, again) }
  }, [on])
  return <canvas ref={cv} data-gfx="" aria-hidden className="absolute inset-0 w-full h-full pointer-events-none" style={style} />
}
