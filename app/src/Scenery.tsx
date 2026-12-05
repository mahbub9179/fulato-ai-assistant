/** A calm landscape behind the home greeting. The sky follows the local time: morning, noon, afternoon,
 *  evening and night, so the app feels alive. Drawn in SVG: sharp on any screen, nothing to download. */

export type Phase = 'morning' | 'noon' | 'afternoon' | 'evening' | 'night'

export function phaseOf(h: number): Phase {
  return h >= 5 && h < 11 ? 'morning' : h < 15 && h >= 11 ? 'noon' : h < 17.5 && h >= 15 ? 'afternoon'
    : h < 20 && h >= 17.5 ? 'evening' : 'night'
}

type Look = { sky: string[]; sun: [number, number, number, string, string]; hills: string[]; mist: string; cloud: string; stars?: boolean; moon?: boolean }

// sun: [x, y, radius, core colour, glow colour]; hills: far → near
const LOOKS: Record<Phase, Look> = {
  morning: { sky: ['#5d8fd6', '#9cc3ea', '#f6d2ad'], sun: [660, 178, 34, '#fff4d6', '#ffd59a'],
    hills: ['#7f9cc4', '#5b7aa6', '#3d5880', '#23395a'], mist: '#f5dcc2', cloud: '#ffffff' },
  noon: { sky: ['#1f6fd1', '#4f9ae6', '#b9dcf7'], sun: [820, 70, 30, '#ffffff', '#fff6c8'],
    hills: ['#6f9fd0', '#4c7fb4', '#2f5f91', '#1b3f68'], mist: '#cfe6fa', cloud: '#ffffff' },
  afternoon: { sky: ['#3a6fb8', '#7fa9d8', '#f2c88a'], sun: [930, 140, 34, '#fff1cc', '#ffc970'],
    hills: ['#8a8fb4', '#64709c', '#434f7a', '#262f52'], mist: '#f3d3a6', cloud: '#fff4e2' },
  evening: { sky: ['#1a2342', '#5a3a63', '#d9714a', '#f6a55c'], sun: [800, 196, 40, '#ffd39a', '#ff8a4c'],
    hills: ['#5b4566', '#3e3150', '#272139', '#151425'], mist: '#e98a5c', cloud: '#ffb48a' },
  night: { sky: ['#030713', '#0a1630', '#1b2f5a'], sun: [930, 80, 22, '#f4f1e6', '#9fb6e8'],
    hills: ['#1d2c4d', '#152340', '#0e1830', '#070e1f'], mist: '#2a3f6e', cloud: '#5c6f99', stars: true, moon: true },
}

const STARS = Array.from({ length: 70 }, (_, i) => {
  const r = Math.sin(i * 12.9898) * 43758.5453
  const f = r - Math.floor(r), g = (Math.sin(i * 78.233) * 12345.678) % 1
  return [Math.round(f * 1200), Math.round(Math.abs(g) * 220), (i % 5 === 0 ? 1.6 : 0.9), (i % 7) * 0.6] as const
})

export default function Scenery({ phase, className = '' }: { phase: Phase; className?: string }) {
  const L = LOOKS[phase]
  const [sx, sy, sr, core, glow] = L.sun
  const id = `sc-${phase}`
  return (
    <svg viewBox="0 0 1200 400" preserveAspectRatio="xMidYMid slice" className={`absolute inset-0 w-full h-full ${className}`} aria-hidden="true">
      <defs>
        <linearGradient id={`${id}-sky`} x1="0" y1="0" x2="0" y2="1">
          {L.sky.map((c, i) => <stop key={i} offset={i / (L.sky.length - 1)} stopColor={c} />)}
        </linearGradient>
        <radialGradient id={`${id}-glow`}>
          <stop offset="0" stopColor={glow} stopOpacity=".9" /><stop offset=".35" stopColor={glow} stopOpacity=".35" /><stop offset="1" stopColor={glow} stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`${id}-mist`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={L.mist} stopOpacity="0" /><stop offset="1" stopColor={L.mist} stopOpacity=".55" />
        </linearGradient>
        <linearGradient id={`${id}-fade`} x1="0" y1="0" x2="0" y2="1">
          <stop offset=".6" stopColor="#060a12" stopOpacity="0" /><stop offset="1" stopColor="#060a12" stopOpacity=".6" />
        </linearGradient>
      </defs>
      <rect width="1200" height="400" fill={`url(#${id}-sky)`} />
      {L.stars && <g opacity=".7">{STARS.map(([x, y, r, d], i) =>
        <circle key={i} cx={x} cy={y} r={r} fill="#fff" style={{ animationDelay: `${d}s` }} />)}</g>}
      <circle cx={sx} cy={sy} r={sr * 5} fill={`url(#${id}-glow)`} opacity=".7" />
      <circle cx={sx} cy={sy} r={sr} fill={core} />
      {L.moon && <circle cx={sx + 9} cy={sy - 6} r={sr * 0.92} fill={L.sky[0]} />}
      <g fill={L.cloud} opacity={L.stars ? 0.18 : 0.55}>
        <g><ellipse cx="180" cy="95" rx="90" ry="14" /><ellipse cx="230" cy="86" rx="50" ry="16" /></g>
        <g><ellipse cx="620" cy="60" rx="120" ry="12" /><ellipse cx="680" cy="52" rx="60" ry="14" /></g>
        <g><ellipse cx="1040" cy="130" rx="80" ry="10" /><ellipse cx="1000" cy="123" rx="44" ry="12" /></g>
      </g>
      <path fill={L.hills[0]} d="M0 250 L90 205 L170 232 L260 170 L350 220 L430 188 L520 236 L610 176 L700 214 L790 160 L880 210 L960 182 L1050 226 L1130 190 L1200 214 V400 H0Z" />
      <path fill={L.hills[1]} d="M0 286 L110 230 L200 268 L300 214 L380 258 L470 222 L560 270 L660 226 L760 262 L860 210 L950 256 L1060 222 L1140 252 L1200 236 V400 H0Z" />
      <rect y="210" width="1200" height="190" fill={`url(#${id}-mist)`} />
      <path fill={L.hills[2]} d="M0 318 L120 270 L240 306 L330 262 L450 304 L560 268 L690 312 L800 276 L910 314 L1030 270 L1120 300 L1200 284 V400 H0Z" />
      <path fill={L.hills[3]} d="M0 352 Q150 316 300 342 T600 336 T900 346 T1200 330 V400 H0Z" />
      <rect width="1200" height="400" fill={`url(#${id}-fade)`} />
    </svg>
  )
}
