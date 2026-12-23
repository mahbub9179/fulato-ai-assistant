// Designed text: words with their own size, color, shapes and movement, in every script.
// One engine for the preview (Designed.tsx) and the export (assistant/textdesign.js): draw(t) sets every style from the time alone,
// so the same moment always gives the same picture. The designs themselves are data: assistant/textdesign.json.
export type Look = {
  /** color or gradient of the letters; $a accent, $b second accent, $c text color, $k dark, $w paper */
  fill: string
  /** outlines from the letter outwards: [width in em, color] */
  edge?: [number, string][]
  /** solid depth: [em to the right, em down, color] */
  depth?: [number, number, string]
  glow?: string; shadow?: string; scale?: number; rot?: number; font?: string; italic?: boolean
}
export type Deco = { kind: 'marker' | 'box' | 'line' | 'circle' | 'burst' | 'ticks' | 'bars' | 'card'; on: 'key' | 'word' | 'line' | 'block'; fill: string; edge?: string; skew?: number; round?: number; pad?: [number, number]; at?: number }
export type Design = {
  name: string; cat: string; font: string; look: Look; key?: Look; a: string; b: string
  /** flow: lines as written; fit: every line as wide as the widest; stack: the key word on a line of its own */
  lay: 'flow' | 'fit' | 'stack'
  rot?: number; skew?: number; deco?: Deco[]; move: string; keyMove?: string; step?: number; by?: 'word' | 'line'
  /** a caption: words follow the voice. now: the look of the word being said; rest: how the others look */
  say?: { now?: Look; grow?: number; later?: number; blur?: number; pill?: string; sweep?: boolean; one?: boolean }
  idle?: 'breathe' | 'wobble' | 'float' | 'shine'; size?: number
}
export type Spec = { text: string; design: Design; dur: number; size: number; max: number; color?: string; accent?: string; key?: string; font?: string; align?: 'l' | 'r' }
type St = { o: number; x: number; y: number; s: number; sx: number; sy: number; r: number; k: number; b: number; clip: number[] | null }
const REST = (): St => ({ o: 1, x: 0, y: 0, s: 1, sx: 1, sy: 1, r: 0, k: 0, b: 0, clip: null })
const cl = (v: number) => (v < 0 ? 0 : v > 1 ? 1 : v)
const expo = (p: number) => (p >= 1 ? 1 : 1 - 2 ** (-10 * p)), cube = (p: number) => 1 - (1 - p) ** 3
const back = (p: number, k = 1.9) => 1 + (k + 1) * (p - 1) ** 3 + k * (p - 1) ** 2
const bounce = (p: number) => { const n = 7.5625, d = 2.75; return p < 1 / d ? n * p * p : p < 2 / d ? n * (p -= 1.5 / d) * p + 0.75 : p < 2.5 / d ? n * (p -= 2.25 / d) * p + 0.9375 : n * (p -= 2.625 / d) * p + 0.984375 }
/** How something comes in: seconds, and its state at p = 0..1. Lengths in em. */
export const MOVES: Record<string, [number, (p: number, i: number) => Partial<St>]> = {
  none: [0, () => ({})],
  pop: [0.36, (p) => ({ o: cl(p * 5), s: 0.35 + 0.65 * back(p) })],
  slam: [0.3, (p) => { const e = expo(p); return { o: cl(p * 4), s: 2.5 - 1.5 * e - 0.06 * Math.sin(cl((p - 0.55) / 0.45) * Math.PI), b: 0.16 * (1 - e) } }],
  rise: [0.5, (p) => ({ y: 1.25 * (1 - expo(p)), r: 5 * (1 - expo(p)), clip: p < 1 ? [-0.6, -1, -0.08, -1] : null })],
  'blur-up': [0.5, (p) => { const e = cube(p); return { o: cl(p * 2.2), y: 0.4 * (1 - e), b: 0.22 * (1 - e), s: 0.94 + 0.06 * e } }],
  drop: [0.62, (p, i) => ({ o: cl(p * 6), y: -1.3 * (1 - bounce(p)), r: (i % 2 ? 9 : -9) * (1 - bounce(p)) })],
  swing: [0.55, (p, i) => { const w = Math.exp(-5 * p) * Math.cos(p * 13); return { o: cl(p * 6), r: (i % 2 ? 26 : -26) * w, s: 0.7 + 0.3 * cube(cl(p * 2)) } }],
  whip: [0.42, (p, i) => { const e = expo(p); return { o: cl(p * 5), x: (i % 2 ? 2.2 : -2.2) * (1 - e), k: (i % 2 ? -24 : 24) * (1 - e), b: 0.12 * (1 - e) } }],
  wipe: [0.45, (p) => ({ clip: p < 1 ? [-0.6, 1 - cube(p), -0.6, -0.4, 1] : null })],
  zoom: [0.55, (p) => { const e = expo(p); return { o: cl(p * 3), s: 0.55 + 0.45 * e, b: 0.3 * (1 - e) } }],
  stretch: [0.5, (p) => { const e = back(p, 2.4); return { o: cl(p * 6), sy: 0.1 + 0.9 * e, sx: 1.35 - 0.35 * e } }],
  spin: [0.55, (p) => { const e = back(p, 1.4); return { o: cl(p * 5), r: -160 * (1 - cube(p)), s: 0.2 + 0.8 * e } }],
}
const FONTS: Record<string, string> = {
  round: "'FS Baloo'", heavy: "'FS Inter','FS Sans Bengali'", hand: "'FS Galada'", serif: "'FS Serif'",
}
// every other script from the computer's own heavy faces
const REST_FONTS = "'Segoe UI Black','Segoe UI','Nirmala UI','Leelawadee UI','Microsoft YaHei UI','Microsoft YaHei','Yu Gothic UI','Yu Gothic','Malgun Gothic','Ebrima','Gadugi','PingFang SC','Hiragino Sans','Apple SD Gothic Neo','Noto Sans','Noto Sans CJK SC','Noto Sans Devanagari','Noto Sans Arabic',sans-serif"
export const fontOf = (k: string) => `${FONTS[k] || `'${k.replace(/['"\\<>]/g, '')}','FS Baloo'`},${REST_FONTS}`
/** Scripts with marks above and below the letters need more room between lines. */
const TALL = /[\u0600-\u06ff\u0900-\u0dff\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]/
const NOSPACE = /[\u3040-\u30ff\u3400-\u9fff\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]/
const glyphs = (s: string) => { try { return Array.from(new (Intl as any).Segmenter(undefined, { granularity: 'grapheme' }).segment(s)).length } catch { return s.length } }
/** The words of a line. Chinese, Japanese, Thai, Khmer and Burmese are written without spaces, so their words are looked up. */
export function split(line: string): { w: string; gap: boolean }[] {
  const out: { w: string; gap: boolean }[] = []
  for (const part of line.split(/\s+/).filter(Boolean)) {
    if (!NOSPACE.test(part) || !(Intl as any).Segmenter) { out.push({ w: part, gap: true }); continue }
    let first = true
    for (const s of new (Intl as any).Segmenter(undefined, { granularity: 'word' }).segment(part)) {
      if (!s.isWordLike && out.length && !first) out[out.length - 1].w += s.segment
      else { out.push({ w: s.segment, gap: first }); first = false }
    }
  }
  return out
}
const bare = (s: string) => s.replace(/[\p{P}\p{S}]/gu, '').toLowerCase()
/** Which words matter most: the ones that were named, else a number, else the longest (the later one when two are as long). */
export function keys(words: string[], key?: string): boolean[] {
  const want = (key || '').split(/\s+/).map(bare).filter(Boolean)
  if (want.length) { const hit = words.map((w) => want.includes(bare(w))); if (hit.some(Boolean)) return hit }
  if (words.length < 2) return words.map(() => true)
  const num = words.findIndex((w) => /\p{Nd}/u.test(w)); if (num >= 0) return words.map((_, i) => i === num)
  let best = 0; words.forEach((w, i) => { if (glyphs(bare(w)) >= glyphs(bare(words[best]))) best = i })
  return words.map((_, i) => i === best)
}
let fontsAt = 0; const again = new Set<() => void>()
if (typeof document !== 'undefined' && document.fonts) { const f = () => { fontsAt++; again.forEach((g) => g()) }; document.fonts.addEventListener?.('loadingdone', f); document.fonts.ready.then(f) }
const el = (cls: string, css: string, kids: (Node | string)[] = []) => { const e = document.createElement('span'); e.className = cls; e.style.cssText = css; kids.forEach((k) => e.append(k)); return e }
const SHAPE = {
  marker: 'M1 22C14 12 34 17 52 12S86 6 98 13C101 32 98 58 99 79C82 90 62 84 45 89S12 95 2 85C-1 62 3 45 1 22Z',
  line: 'M2 13C22 5 48 3 70 5S96 9 98 6M14 19C34 13 60 12 86 15',
  circle: 'M58 6C24 1 2 20 3 50S30 97 62 94S99 70 96 42S66 2 34 11',
}
const star = (n: number, r: number) => Array.from({ length: n * 2 }, (_, i) => { const a = (i * Math.PI) / n, q = i % 2 ? r : 50 - (i % 4 ? 5 : 0); return `${(50 + q * Math.sin(a)).toFixed(1)} ${(50 - q * Math.cos(a)).toFixed(1)}` }).join('L')
function svg(kind: string, fill: string, edge: string) {
  const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path')
  s.setAttribute('viewBox', kind === 'line' ? '0 0 100 24' : '0 0 100 100'); s.setAttribute('preserveAspectRatio', 'none')
  s.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;overflow:visible'
  const pen = kind === 'line' || kind === 'circle'
  p.setAttribute('d', kind === 'burst' ? `M${star(14, 37)}Z` : (SHAPE as any)[kind])
  p.setAttribute('fill', pen ? 'none' : fill); p.setAttribute('vector-effect', 'non-scaling-stroke')
  if (pen) { p.setAttribute('stroke', fill); p.setAttribute('stroke-linecap', 'round'); p.setAttribute('pathLength', '1'); p.style.strokeWidth = '.085em' }
  else if (edge) { p.setAttribute('stroke', edge); p.style.strokeWidth = '.07em'; p.setAttribute('stroke-linejoin', 'round') }
  s.append(p); return { s, p }
}
export function mount(host: HTMLElement, sp: Spec): (t: number) => void {
  const d = sp.design, a = sp.accent || d.a, b = sp.accent ? `color-mix(in oklch,${sp.accent},#e0004d 38%)` : d.b
  const ink = (s: string) => s.replace(/\$([abckw])/g, (_, k) => ({ a, b, c: sp.color || '#ffffff', k: '#15100c', w: '#ffffff' } as any)[k])
  const tall = TALL.test(sp.text), lh = tall ? 1.3 : 1.06, rtl = /[\u0590-\u08ff]/.test(sp.text)
  // ── words, lines, the key word ──
  const plain = sp.text.replace(/\*([^*\n]+)\*/g, '$1'), starred = [...sp.text.matchAll(/\*([^*\n]+)\*/g)].map((m) => m[1]).join(' ')
  let lines = plain.split('\n').map(split).filter((l) => l.length)
  const flat = lines.flat(), hot = keys(flat.map((x) => x.w), sp.key || starred)
  let n = 0; let rows = lines.map((l) => l.map((x) => ({ ...x, i: n, key: hot[n++] })))
  const len = (l: { w: string }[]) => l.reduce((x, y) => x + glyphs(y.w) + 1, 0)
  const even = (l: (typeof rows)[0], most: number): typeof rows => {  // a long line is broken into lines of about the same length
    const k = Math.min(l.length, Math.ceil(len(l) / most)); if (k < 2) return [l]
    const out: typeof rows = [[]], each = len(l) / k; let sum = 0
    for (const x of l) { const g = glyphs(x.w) + 1, was = out[out.length - 1].at(-1); if (out.length < k && !(was && /^\p{Nd}+$/u.test(was.w)) && out[out.length - 1].length && sum + g / 2 > each * out.length) out.push([]); out[out.length - 1].push(x); sum += g }
    return out
  }
  if (rows.length === 1 && d.lay !== 'flow' && flat.length > 1) {
    const l = rows[0], f = l.findIndex((x) => x.key), e = l.length - 1 - [...l].reverse().findIndex((x) => x.key)
    rows = [l.slice(0, f), l.slice(f, e + 1), l.slice(e + 1)].filter((x) => x.length)
    const lone = rows.findIndex((x) => x.length === 1 && !x[0].key && glyphs(x[0].w) < 3)  // a tiny word does not get a line of its own
    if (lone >= 0) { rows[lone][0].key = true; if (lone > 0) rows[lone - 1].push(...rows.splice(lone, 1)[0]); else rows[1].unshift(...rows.splice(0, 1)[0]) }
  }
  if (!d.say?.one) rows = rows.flatMap((l) => even(l, l.some((x) => x.key) && d.lay !== 'flow' ? 16 : 22))
  const gapw = 0.24 + ((d.look.edge || []).reduce((x, y) => x + y[0], 0)) * 0.8 + ((d.say?.grow || 1) - 1) * 1.8 + (d.deco?.some((q) => q.on === 'word') ? 0.08 : 0)
  host.textContent = ''
  host.style.cssText = `position:relative;display:inline-block;font-size:${sp.size * (d.size || 1)}px;line-height:${lh};font-weight:900;text-align:${sp.align === 'l' ? 'left' : sp.align === 'r' ? 'right' : 'center'};white-space:nowrap;direction:${rtl ? 'rtl' : 'ltr'}`
  const wrap = el('', 'position:relative;display:inline-block;isolation:isolate'); host.append(wrap)
  const paint = (look: Look, txt: string) => {
    const back = el('', 'position:absolute;inset:0;z-index:0', [txt]), front = el('', 'position:relative;z-index:1', [txt]); back.setAttribute('aria-hidden', 'true')
    const fill = ink(look.fill), grad = fill.includes('gradient(')
    // rounded outlines and solid depth out of many shadows: a stroke would leave spikes and inner lines in joined scripts
    const sh: string[] = []; let far = 0
    const ring = (w: number, c: string, x = 0, y = 0) => { const m = Math.max(10, Math.round(w * 180)); for (let i = 0; i < m; i++) { const q = (i * 2 * Math.PI) / m; sh.push(`${(x + w * Math.cos(q)).toFixed(4)}em ${(y + w * Math.sin(q)).toFixed(4)}em 0 ${c}`) } }
    for (const [w, c] of look.edge || []) { far += w; ring(far, ink(c)); if (w > 0.05) ring(far - w / 2, ink(c)) }
    if (look.depth) { const [x, y, c] = look.depth, m = Math.ceil(Math.hypot(x, y) / 0.018); for (let i = 1; i <= m; i++) { const q = i / m; if (far) { if (i % 2 === 0 || i === m) ring(far, ink(c), x * q, y * q) } else sh.push(`${(x * q).toFixed(4)}em ${(y * q).toFixed(4)}em 0 ${ink(c)}`) } }
    if (look.glow) { const g = ink(look.glow); sh.push(`0 0 .08em ${g}`, `0 0 .28em ${g}`, `0 0 .7em ${g}`) }
    back.style.color = ink((look.edge || [])[0]?.[1] || look.depth?.[2] || (grad ? '#0000' : look.fill)); if (!sh.length) back.style.visibility = 'hidden'
    back.style.textShadow = sh.join(','); if (look.shadow) back.style.filter = `drop-shadow(${ink(look.shadow)})`
    if (look.shadow && !sh.length) { back.style.visibility = ''; back.style.color = grad ? ink('$a') : fill }
    if (grad) { front.style.cssText += ';padding:.25em .12em;margin:-.25em -.12em;-webkit-background-clip:text;background-clip:text;color:transparent'; front.style.backgroundImage = fill } else front.style.color = fill
    return { back, front }
  }
  type W = { box: HTMLElement; now?: HTMLElement; fill?: HTMLElement; key: boolean; i: number; line: number; j: number; w: string; look: Look }
  type D = { e: HTMLElement; p?: SVGPathElement; d: Deco; w: number }
  const ws: W[] = [], decos: D[] = [], rowEls: HTMLElement[] = []
  const deco = (q: Deco, into: HTMLElement, w: number, i: number) => {
    const [px, py] = q.pad || [0.14, 0.02], e = el('', `position:absolute;z-index:-1;left:${-px}em;right:${-px}em;top:${-py}em;bottom:${-py}em;pointer-events:none`), f = ink(q.fill), ed = q.edge ? ink(q.edge) : ''
    let p: SVGPathElement | undefined
    if (q.kind === 'box' || q.kind === 'card') { e.style.background = f; e.style.borderRadius = `${q.round ?? 0.12}em`; if (ed) e.style.boxShadow = ed.includes('em') ? ed : `inset 0 0 0 .05em ${ed}`; if (q.skew) e.style.transform = `skewX(${q.skew}deg)` }
    else if (q.kind === 'bars') { const g = `linear-gradient(90deg,transparent,${f} 18%,${f} 82%,transparent)`; e.append(el('', `position:absolute;left:0;right:0;top:0;height:.045em;background:${g}`), el('', `position:absolute;left:0;right:0;bottom:0;height:.045em;background:${g}`)) }
    else if (q.kind === 'ticks') { e.style.cssText = 'position:absolute;z-index:2;right:-.62em;top:-.02em;width:.5em;height:.5em;pointer-events:none'
      ;[-24, 14, 52].forEach((r) => e.append(el('', `position:absolute;left:0;bottom:0;width:.07em;height:.3em;border-radius:1em;background:${f};transform-origin:50% 100%;transform:rotate(${r + 12}deg) translateY(-.2em)`))) }
    else { if (q.kind === 'line') { e.style.top = 'auto'; e.style.bottom = `${tall ? -0.12 : -0.2}em`; e.style.height = '.26em' }
      if (q.kind === 'burst') { e.style.left = e.style.right = '50%'; e.style.top = e.style.bottom = '50%' }
      const s = svg(q.kind, f, ed); p = s.p; e.append(s.s) }
    if (i) e.style.fontSize = `${i}em`
    into.prepend(e); decos.push({ e, p, d: q, w })
  }
  rows.forEach((l, li) => {
    const row = el('', `position:relative;display:${d.say?.one ? 'grid' : 'block'};width:max-content;isolation:isolate;` + (sp.align === 'l' ? '' : sp.align === 'r' ? 'margin-left:auto' : 'margin-left:auto;margin-right:auto'))
    let run: HTMLElement | null = null  // key words side by side share one shape
    l.forEach((x, j) => {
      const look = { ...d.look, ...(x.key && d.key ? d.key : {}) } as Look, box = el('', `position:relative;display:inline-block;isolation:isolate;${d.say?.one ? 'grid-area:1/1;justify-self:center;' : ''}font-family:${fontOf(sp.font && sp.font !== 'bold' ? sp.font : look.font || d.font)};font-size:${look.scale || 1}em${look.italic && !tall ? ';font-style:italic' : ''}`)
      const p = paint(look, x.w); box.append(p.back, p.front)
      const w: W = { box, key: x.key, i: ws.length, line: li, j, w: x.w, look }
      if (d.say?.now) { const q = paint({ ...look, ...d.say.now }, x.w), e = el('', 'position:absolute;inset:0;z-index:2;opacity:0', [q.back, q.front]); w.now = e; box.append(e); e.setAttribute('aria-hidden', 'true') }
      if (j && x.gap && !d.say?.one) (x.key && run ? run : row).append(el('', `display:inline-block;width:${gapw}em`))
      if (!x.key) run = null
      else if (!run) { run = el('', 'position:relative;display:inline-block;isolation:isolate'); row.append(run); for (const q of d.deco || []) if (q.on === 'key') deco(q, run, w.i, look.scale || 1) }
      ;(run || row).append(box); ws.push(w)
      for (const q of d.deco || []) if (q.on === 'word') deco(q, box, w.i, 0)
    })
    for (const q of d.deco || []) if (q.on === 'line') deco(q, row, ws.length - l.length, 0)
    wrap.append(row); rowEls.push(row)
  })
  for (const q of d.deco || []) if (q.on === 'block') deco(q, wrap, 0, 0)
  const pill = d.say?.pill ? el('', `position:absolute;left:0;top:0;z-index:-1;border-radius:.24em;background:${ink(d.say.pill)};box-shadow:0 .08em .3em #0007`) : null; if (pill) wrap.prepend(pill)
  // ── when each word comes ──
  const N = ws.length, said = !!d.say, room = Math.max(0.2, sp.dur - 0.35)
  let sum = 0; const load = ws.map((w) => glyphs(w.w) + 2 + (/[,.!?।،。！？…]$/.test(w.w) ? 2 : 0)), total = load.reduce((x, y) => x + y, 0)
  const step = Math.min(d.step ?? 0.09, (room * 0.6) / Math.max(1, d.by === 'line' ? rows.length : N)), voice = Math.max(0.15, sp.dur * 0.9)
  const at = ws.map((w, i) => { if (said) { const s = (sum / total) * voice; sum += load[i]; return s } return (d.by === 'line' ? w.line : i) * step + (w.key && d.keyMove === 'slam' && i ? 0.06 : 0) })
  let fit = 1, seen = -1, boxes: number[][] = []
  const layout = () => {
    seen = fontsAt; wrap.style.transform = ''; host.style.width = host.style.height = ''
    rowEls.forEach((r) => (r.style.fontSize = '1em')); ws.forEach((w) => (w.box.style.transform = ''))
    if (d.lay === 'fit' && rowEls.length > 1) {
      const wide = rowEls.map((r) => r.offsetWidth), top = Math.max(...wide) * 0.98
      rowEls.forEach((r, i) => { if (wide[i]) { const f = Math.min(1.9, top / wide[i]); r.style.fontSize = `${f}em`; r.style.marginTop = i ? `${tall ? -0.16 : -0.02}em` : '' } })
    } else rowEls.forEach((r, i) => (r.style.marginTop = i ? `${tall ? -0.14 : 0}em` : ''))
    const w = wrap.offsetWidth, h = wrap.offsetHeight; fit = w > sp.max ? sp.max / w : 1
    if (fit < 1) { host.style.width = `${w * fit}px`; host.style.height = `${h * fit}px`; wrap.style.position = 'absolute'; wrap.style.left = wrap.style.top = '0' ; wrap.style.transformOrigin = '0 0' } else { wrap.style.position = 'relative'; wrap.style.transformOrigin = '50% 50%' }
    const em = parseFloat(host.style.fontSize)
    boxes = ws.map((x) => { const r = rowEls[x.line]; const u = x.box.offsetParent as HTMLElement, ux = u && u !== r ? u.offsetLeft : 0, uy = u && u !== r ? u.offsetTop : 0; return [r.offsetLeft + ux + x.box.offsetLeft - 0.13 * em, r.offsetTop + uy + x.box.offsetTop - 0.03 * em, x.box.offsetWidth + 0.26 * em, x.box.offsetHeight + (tall ? -0.06 : 0.06) * em] })
    for (const q of decos) if (q.d.kind === 'burst') { const p = q.e.parentElement!, s = Math.min(Math.max(p.offsetWidth * 1.3, p.offsetHeight * 1.7), (sp.max || 1e9) * 1.06), h = Math.min(s, Math.max(p.offsetHeight * 2, s * 0.56)); q.e.style.width = `${s}px`; q.e.style.height = `${h}px`; q.e.style.margin = `${-h / 2}px ${-s / 2}px`; q.e.style.right = q.e.style.bottom = 'auto' }
  }
  const css = (s: St) => `translate(${s.x.toFixed(4)}em,${s.y.toFixed(4)}em) rotate(${s.r.toFixed(2)}deg) skewX(${s.k.toFixed(2)}deg) scale(${(s.s * s.sx).toFixed(4)},${(s.s * s.sy).toFixed(4)})`
  let last = 0
  const draw = (t: number) => {
    last = t; if (seen !== fontsAt || !boxes.length || !boxes[0][2]) layout()
    const gone = cl((t - (sp.dur - 0.2)) / 0.2), quit = said ? 0 : gone, live = cl((t - 0.6) / 0.6)
    let r = d.rot || 0, s = 1, y = 0
    if (d.idle === 'breathe') s += 0.018 * Math.sin(t * 3.2) * live; if (d.idle === 'wobble') r += 1.6 * Math.sin(t * 4.2) * live; if (d.idle === 'float') y = 0.045 * Math.sin(t * 2.4) * live
    wrap.style.transform = `translateY(${(y - 0.12 * quit).toFixed(4)}em) rotate(${r.toFixed(2)}deg) skewX(${d.skew || 0}deg) scale(${(fit * s * (1 - 0.1 * quit)).toFixed(4)})`
    wrap.style.opacity = String(1 - quit); wrap.style.filter = quit > 0 ? `blur(${(0.1 * quit).toFixed(3)}em)` : ''
    let cur = -1; if (said) at.forEach((x, i) => { if (t >= x) cur = i })
    ws.forEach((w, i) => {
      const kind = (w.key && d.keyMove) || d.move, [len, f] = MOVES[kind] || MOVES.pop, still = said && (d.say!.later !== undefined), t0 = still ? 0 : at[i], p = len ? cl((t - t0) / len) : t >= t0 ? 1 : 0
      const q = { ...REST(), ...(t < t0 ? { o: 0 } : f(p, i)) }; q.r += w.look.rot || 0
      if (said) {
        const on = cl((t - at[i]) / 0.12) * (i === N - 1 ? 1 : 1 - cl((t - (at[i + 1] ?? 1e9)) / 0.12)), past = i < cur
        if (d.say!.one && i !== cur) q.o = 0
        if (still && !past) q.o *= d.say!.later! + (1 - d.say!.later!) * cl((t - at[i]) / 0.14)
        if (d.say!.blur && !past) q.b += d.say!.blur * (1 - cl((t - at[i]) / 0.16))
        q.s *= 1 + ((d.say!.grow || 1) - 1) * on * (i === cur ? back(cl((t - at[i]) / 0.24), 2.2) : 1)
        if (w.now) { if (d.say!.sweep) { const e = i < cur ? 1 : i > cur ? 0 : cl((t - at[i]) / Math.max(0.1, (at[i + 1] ?? voice) - at[i])); w.now.style.opacity = e ? '1' : '0'; w.now.style.clipPath = rtl ? `inset(-.5em -.3em -.5em ${((1 - e) * 100).toFixed(1)}%)` : `inset(-.5em ${((1 - e) * 100).toFixed(1)}% -.5em -.12em)` } else w.now.style.opacity = on.toFixed(3) }
        w.box.style.zIndex = i === cur ? '3' : ''
      }
      w.box.style.opacity = q.o.toFixed(3); w.box.style.transform = css(q); w.box.style.filter = q.b > 0.002 ? `blur(${q.b.toFixed(3)}em)` : ''
      const c = q.clip; // a rising word is cut off at the foot of its line: the edge moves against the word
      w.box.style.clipPath = !c ? '' : c.length === 5 ? (rtl ? `inset(-.6em -.4em -.6em ${(c[1] * 100).toFixed(1)}%)` : `inset(-.6em ${(c[1] * 100).toFixed(1)}% -.6em -.4em)`) : `inset(-.6em -1em ${(q.y).toFixed(3)}em -1em)`
    })
    if (pill) { const i = Math.max(0, cur), e = i ? cube(cl((t - at[i]) / 0.16)) : 1, A = boxes[Math.max(0, i - 1)], B = boxes[i], m = (k: number) => A[k] + (B[k] - A[k]) * e
      pill.style.transform = `translate(${m(0).toFixed(2)}px,${m(1).toFixed(2)}px) scale(${(0.8 + 0.2 * back(cl(t / 0.25))).toFixed(3)})`; pill.style.width = `${m(2).toFixed(2)}px`; pill.style.height = `${m(3).toFixed(2)}px` }
    for (const q of decos) {
      const t0 = Math.max(0, (at[q.w] || 0) + (q.d.at ?? 0)), k = q.d.kind, p = cl((t - t0) / (k === 'circle' ? 0.5 : k === 'burst' ? 0.45 : 0.34)), e = k === 'burst' ? back(p, 1.6) : expo(p), vis = t >= t0 && p > 0
      q.e.style.visibility = vis || (q.d.on === 'word' && k === 'card') ? '' : 'hidden'
      if (k === 'marker' || k === 'box') q.e.style.clipPath = p >= 1 ? '' : rtl ? `inset(-.3em -.3em -.3em ${((1 - e) * 104).toFixed(1)}%)` : `inset(-.3em ${((1 - e) * 104).toFixed(1)}% -.3em -.3em)`
      else if (k === 'line' || k === 'circle') { q.p!.style.strokeDasharray = '1 1'; q.p!.style.strokeDashoffset = (1 - cube(p)).toFixed(4) }
      else if (k === 'burst') q.e.style.transform = `scale(${Math.max(0, e).toFixed(4)}) rotate(${(-30 * (1 - e) + Math.sin(t * 2.4) * 3).toFixed(2)}deg)`
      else if (k === 'bars') q.e.style.transform = `scaleX(${e.toFixed(4)})`
      else if (k === 'ticks') { q.e.style.transformOrigin = '0 100%'; q.e.style.transform = `scale(${(back(p, 3) * (1 + 0.06 * Math.sin(t * 9) * live)).toFixed(4)})` }
    }
  }
  const re = () => { if (host.isConnected) draw(last); else if (last > 0) again.delete(re) }
  again.add(re); draw(0); return draw
}
