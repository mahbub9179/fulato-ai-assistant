/** Draws an answer as a picture to share: any language, any length, in the look of the chosen card. */
export type Look = { id: string; name: string; back: [string, string]; ink: string; soft: string; mark: string }
export const LOOKS: Look[] = [
  { id: 'paper', name: 'Paper', back: ['#fbfaf7', '#f1eee6'], ink: '#1d1c1a', soft: '#77736a', mark: '#2f6bff' },
  { id: 'night', name: 'Night', back: ['#141925', '#0a0d14'], ink: '#f2f5fb', soft: '#8f9ab0', mark: '#6fa0ff' },
  { id: 'sea', name: 'Sea', back: ['#0f7f86', '#0a4a63'], ink: '#ffffff', soft: '#b5dfe2', mark: '#9df3e2' },
  { id: 'dusk', name: 'Dusk', back: ['#3b3a8f', '#1f1b4d'], ink: '#ffffff', soft: '#c1c1ee', mark: '#a9b6ff' },
  { id: 'sand', name: 'Sand', back: ['#f6dfc6', '#eec39f'], ink: '#35210f', soft: '#86684c', mark: '#b2490f' },
]
export const SHAPES = [{ id: 'post', name: 'Post', w: 1080, h: 1350 }, { id: 'story', name: 'Story', w: 1080, h: 1920 }, { id: 'wide', name: 'Wide', w: 1600, h: 900 }] as const
export type Shape = (typeof SHAPES)[number]

type Run = { t: string; bold?: boolean; code?: boolean }
type Block = { runs: Run[]; head?: boolean; mark?: string; gap: number }
type Line = { runs: Run[]; head?: boolean; mark?: string; indent: number; y: number; rtl: boolean }

const UI = '"Segoe UI Variable Text", "Segoe UI Variable", system-ui, "Noto Sans Bengali", "Nirmala UI", "Segoe UI", "Noto Sans", "Noto Sans Arabic", "Noto Sans Devanagari", sans-serif'
const MONO = 'ui-monospace, Consolas, Menlo, monospace'
const RTL = /^[^\p{L}]*[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]/u
const font = (size: number, r: Run, head?: boolean) => `${head || r.bold ? 650 : 430} ${head ? size * 1.16 : r.code ? size * 0.9 : size}px ${r.code ? MONO : UI}`

function runsOf(s: string): Run[] {
  const out: Run[] = []
  const plain = (t: string) => t.replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/(^|[^\w*])[*_]([^*_\s][^*_]*)[*_](?![\w*])/g, '$1$2')
  for (const p of s.split(/(\*\*.+?\*\*|`[^`]+`)/)) {
    if (!p) continue
    if (p.startsWith('**') && p.length > 4) out.push({ t: plain(p.slice(2, -2)), bold: true })
    else if (p.startsWith('`') && p.length > 2) out.push({ t: p.slice(1, -1), code: true })
    else out.push({ t: plain(p) })
  }
  return out
}

export function blocksOf(md: string): Block[] {
  const out: Block[] = []
  let code = false, empty = false
  for (const raw of md.replace(/\r/g, '').split('\n')) {
    if (/^\s*```/.test(raw)) { code = !code; empty = true; continue }
    const s = raw.trim()
    if (!s) { empty = true; continue }
    const gap = !out.length ? 0 : empty ? 0.75 : 0.22
    empty = false
    if (code) { out.push({ runs: [{ t: raw.replace(/\t/g, '  ').trimEnd(), code: true }], gap: gap === 0.75 ? 0.5 : 0 }); continue }
    if (/^([-*_]\s*){3,}$/.test(s) || /^\|?[\s:|-]+\|[\s:|-]*$/.test(s)) { empty = true; continue }
    let m
    if ((m = s.match(/^#{1,6}\s+(.*)/))) out.push({ runs: runsOf(m[1].replace(/\*\*/g, '')), head: true, gap: out.length ? 0.9 : 0 })
    else if ((m = s.match(/^[-*+•]\s+(.*)/))) out.push({ runs: runsOf(m[1]), mark: '•', gap })
    else if ((m = s.match(/^(\d{1,3}[.)])\s+(.*)/))) out.push({ runs: runsOf(m[2]), mark: m[1], gap })
    else if (s.startsWith('|')) out.push({ runs: runsOf(s.replace(/^\||\|$/g, '').split('|').map((c) => c.trim()).filter(Boolean).join('  ·  ')), gap })
    else out.push({ runs: runsOf(s.replace(/^>\s?/, '')), gap })
  }
  return out
}

/** Pieces a line may be broken after: words, and single signs of writings without spaces. */
const pieces = (t: string) => t.match(/[\u3000-\u9fff\uac00-\ud7af\uff00-\uffef][\u3001\u3002\uff0c\uff01\uff1f\uff1a\uff1b\u300d\u300f\uff09\u30fc]*|[^\s\u3000-\u9fff\uac00-\ud7af\uff00-\uffef]+\s*|\s+/g) || []
const signs = (t: string): string[] => { const S = (Intl as any).Segmenter; return S ? [...new S(undefined, { granularity: 'grapheme' }).segment(t)].map((x: any) => x.segment) : [...t] }

function setLines(ctx: CanvasRenderingContext2D, blocks: Block[], width: number, size: number): { lines: Line[]; height: number } {
  const lines: Line[] = [], step = size * 1.46
  let y = 0
  const wide = (r: Run, t: string, head?: boolean) => { ctx.font = font(size, r, head); return ctx.measureText(t).width }
  for (const b of blocks) {
    y += b.gap * step
    const indent = b.mark ? size * (b.mark === '•' ? 0.95 : 0.7 + b.mark.length * 0.42) : 0, room = width - indent
    const rtl = RTL.test(b.runs.map((r) => r.t).join(''))
    let now: Run[] = [], used = 0, first = true
    const end = () => {
      lines.push({ runs: now, head: b.head, mark: first ? b.mark : undefined, indent, y, rtl })
      y += b.head ? step * 1.12 : step; now = []; used = 0; first = false
    }
    const put = (r: Run, t: string, w: number) => { const l = now[now.length - 1]; if (l && l.bold === r.bold && l.code === r.code) l.t += t; else now.push({ ...r, t }); used += w }
    for (const r of b.runs) for (const p of pieces(r.t)) {
      const w = wide(r, p, b.head)
      if (used + wide(r, p.trimEnd(), b.head) <= room) { put(r, p, w); continue }
      if (now.length) end()
      if (w <= room) { if (p.trim()) put(r, p, w); continue }
      for (const s of signs(p)) { const sw = wide(r, s, b.head); if (used + sw > room && now.length) end(); put(r, s, sw) }  // one very long word
    }
    if (now.length) end()
  }
  return { lines, height: y }
}

const PETALS = ['#7eecd8', '#2ccdb2', '#38b6f6', '#4184f6', '#6c6ef5']
function flower(ctx: CanvasRenderingContext2D, x: number, y: number, size: number) {
  ctx.save(); ctx.translate(x + size / 2, y + size / 2); ctx.scale(size / 184, size / 184)
  PETALS.forEach((c, i) => { ctx.save(); ctx.rotate((i * 72 * Math.PI) / 180); ctx.beginPath(); ctx.ellipse(0, -45, 28, 44, 0, 0, 7); ctx.fillStyle = c; ctx.fill(); ctx.restore() })
  ctx.beginPath(); ctx.arc(0, 0, 31, 0, 7); ctx.fillStyle = '#fff'; ctx.fill()
  ctx.fillStyle = '#14152b'
  for (const e of [-11, 11]) { ctx.beginPath(); ctx.ellipse(e, -3, 5, 7.6, 0, 0, 7); ctx.fill() }
  ctx.beginPath(); ctx.moveTo(-6, 10); ctx.quadraticCurveTo(0, 16, 6, 10); ctx.strokeStyle = '#14152b'; ctx.lineWidth = 3.2; ctx.lineCap = 'round'; ctx.stroke()
  ctx.restore()
}

/** Returns true when the whole text fits. */
export function drawCard(c: HTMLCanvasElement, o: { text: string; question?: string; look: Look; shape: Shape; sign: boolean }): boolean {
  const { w, h } = o.shape, k = o.look, ctx = c.getContext('2d')!
  c.width = w; c.height = h
  const g = ctx.createLinearGradient(0, 0, w * 0.35, h); g.addColorStop(0, k.back[0]); g.addColorStop(1, k.back[1])
  ctx.fillStyle = g; ctx.fillRect(0, 0, w, h)
  const pad = o.shape.id === 'wide' ? 96 : 92, top = o.shape.id === 'story' ? 210 : pad, foot = o.sign ? 108 : 0, width = w - pad * 2
  const bottom = h - (o.shape.id === 'story' ? 200 : pad * 0.85)
  ctx.textBaseline = 'alphabetic'
  let y = top
  const write = (l: Line, x0: number, y0: number, size: number, color: string) => {
    const base = y0 + l.y + size * 1.08
    ctx.fillStyle = color
    if (l.rtl) {
      ctx.direction = 'rtl'; ctx.textAlign = 'right'; ctx.font = font(size, { t: '', bold: l.runs[0]?.bold }, l.head)
      ctx.fillText(l.runs.map((r) => r.t).join(''), x0 + width - l.indent, base)
      if (l.mark) { ctx.fillStyle = k.mark; ctx.fillText(l.mark, x0 + width, base) }
      ctx.direction = 'ltr'; ctx.textAlign = 'left'
      return
    }
    ctx.direction = 'ltr'; ctx.textAlign = 'left'
    let x = x0 + l.indent
    for (const r of l.runs) { ctx.font = font(size, r, l.head); ctx.fillText(r.t, x, base); x += ctx.measureText(r.t).width }
    if (l.mark) { ctx.fillStyle = k.mark; ctx.font = font(size, { t: '', bold: true }); ctx.fillText(l.mark, x0, base) }
  }
  const q = (o.question || '').replace(/\s+/g, ' ').trim()
  if (q) {
    const size = 30, set = setLines(ctx, [{ runs: [{ t: q }], gap: 0 }], width, size), three = set.lines.slice(0, 3)
    if (set.lines.length > 3) { const r = three[2].runs[three[2].runs.length - 1]; r.t = r.t.trimEnd().slice(0, -2).trimEnd() + '…' }
    three.forEach((l) => write(l, pad, y, size, k.soft))
    y += three.length * size * 1.46 + 26
    ctx.fillStyle = k.mark; ctx.fillRect(RTL.test(q) ? pad + width - 64 : pad, y, 64, 5); y += 40
  }
  const room = bottom - foot - y, blocks = blocksOf(o.text)
  let size = o.shape.id === 'wide' ? 50 : 56, set = setLines(ctx, blocks, width, size)
  while (set.height > room && size > 27) { size -= size > 40 ? 3 : 1.5; set = setLines(ctx, blocks, width, size) }
  const fits = set.height <= room + 1
  let lines = set.lines
  if (!fits) {
    lines = lines.filter((l) => l.y + size * 1.46 <= room)
    const last = lines[lines.length - 1]?.runs, r = last?.[last.length - 1]
    if (r) r.t = r.t.trimEnd().replace(/[.,;:\u0964]$/, '') + ' …'
  }
  const shift = fits ? Math.max(0, (room - set.height) * (q ? 0.3 : 0.44)) : 0  // a short answer sits in the middle, not at the top
  lines.forEach((l) => write(l, pad, y + shift, size, k.ink))
  if (o.sign) {
    flower(ctx, pad - 4, bottom - 58, 58)
    ctx.textAlign = 'left'; ctx.fillStyle = k.ink; ctx.font = `650 30px ${UI}`; ctx.fillText('FULATO', pad + 68, bottom - 18)
    ctx.textAlign = 'right'; ctx.fillStyle = k.soft; ctx.font = `430 26px ${UI}`; ctx.fillText('fulato.com', w - pad, bottom - 19); ctx.textAlign = 'left'
  }
  return fits
}
