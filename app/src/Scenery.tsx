/** A live animated sky behind the home greeting. Follows local time (morning, noon, afternoon,
 *  evening and night) with twinkling stars, shooting stars, breathing sun/moon halos, and gently
 *  drifting clouds. Pure GPU-friendly SVG + CSS keyframes; respects prefers-reduced-motion. */

export type Phase = 'morning' | 'noon' | 'afternoon' | 'evening' | 'night'

export function phaseOf(h: number): Phase {
  return h >= 5 && h < 11 ? 'morning' : h < 15 && h >= 11 ? 'noon' : h < 17.5 && h >= 15 ? 'afternoon'
    : h < 20 && h >= 17.5 ? 'evening' : 'night'
}

type Look = { sky: string[]; sun: [number, number, number, string, string]; hills: string[]; mist: string; cloud: string; stars?: boolean; duskStars?: boolean; moon?: boolean; rays?: boolean }

// sun: [x, y, radius, core colour, glow colour]; hills: far -> near
const LOOKS: Record<Phase, Look> = {
  morning: { sky: ['#5d8fd6', '#9cc3ea', '#f6d2ad'], sun: [660, 178, 34, '#fff4d6', '#ffd59a'],
    hills: ['#7f9cc4', '#5b7aa6', '#3d5880', '#23395a'], mist: '#f5dcc2', cloud: '#ffffff', rays: true },
  noon: { sky: ['#1f6fd1', '#4f9ae6', '#b9dcf7'], sun: [820, 70, 30, '#ffffff', '#fff6c8'],
    hills: ['#6f9fd0', '#4c7fb4', '#2f5f91', '#1b3f68'], mist: '#cfe6fa', cloud: '#ffffff', rays: true },
  afternoon: { sky: ['#3a6fb8', '#7fa9d8', '#f2c88a'], sun: [930, 140, 34, '#fff1cc', '#ffc970'],
    hills: ['#8a8fb4', '#64709c', '#434f7a', '#262f52'], mist: '#f3d3a6', cloud: '#fff4e2', rays: true },
  evening: { sky: ['#1a2342', '#5a3a63', '#d9714a', '#f6a55c'], sun: [800, 196, 40, '#ffd39a', '#ff8a4c'],
    hills: ['#5b4566', '#3e3150', '#272139', '#151425'], mist: '#e98a5c', cloud: '#ffb48a', duskStars: true },
  night: { sky: ['#030713', '#0a1630', '#1b2f5a'], sun: [930, 80, 22, '#f4f1e6', '#9fb6e8'],
    hills: ['#1d2c4d', '#152340', '#0e1830', '#070e1f'], mist: '#2a3f6e', cloud: '#5c6f99', stars: true, moon: true },
}

const STARS = Array.from({ length: 78 }, (_, i) => {
  const r = Math.sin(i * 12.9898) * 43758.5453
  const f = r - Math.floor(r), g = (Math.sin(i * 78.233) * 12345.678) % 1
  const dur = (2.2 + (i % 5) * 0.85).toFixed(2)
  const delay = ((i % 9) * 0.45).toFixed(2)
  return [Math.round(f * 1200), Math.round(Math.abs(g) * 215), (i % 6 === 0 ? 1.8 : i % 3 === 0 ? 1.25 : 0.85), dur, delay] as const
})

const MOTES = Array.from({ length: 14 }, (_, i) => [
  Math.round(((i * 97) % 1140) + 30),
  Math.round(70 + ((i * 53) % 190)),
  (1.4 + (i % 3) * 0.7).toFixed(1),
  (5 + (i % 4) * 1.8).toFixed(1),
  (i * 0.6).toFixed(1),
] as const)

export default function Scenery({ phase, className = '' }: { phase: Phase; className?: string }) {
  const L = LOOKS[phase]
  const [sx, sy, sr, core, glow] = L.sun
  const id = `sc-${phase}`
  return (
    <svg viewBox="0 0 1200 400" preserveAspectRatio="xMidYMid slice" className={`absolute inset-0 w-full h-full ${className}`} aria-hidden="true">
      <defs>
        <style>{`
          @keyframes scTwinkle {
            0%, 100% { opacity: 0.28; transform: scale(0.85); }
            50% { opacity: 1; transform: scale(1.25); }
          }
          @keyframes scDriftSlow {
            0% { transform: translateX(-140px); }
            100% { transform: translateX(1340px); }
          }
          @keyframes scDriftMid {
            0% { transform: translateX(-220px); }
            100% { transform: translateX(1380px); }
          }
          @keyframes scPulseGlow {
            0%, 100% { opacity: 0.58; transform: scale(0.96); }
            50% { opacity: 0.92; transform: scale(1.06); }
          }
          @keyframes scShoot {
            0%, 84% { opacity: 0; transform: translate(0, 0); }
            87% { opacity: 0.95; }
            94% { opacity: 0; transform: translate(220px, 76px); }
            100% { opacity: 0; transform: translate(220px, 76px); }
          }
          @keyframes scMote {
            0%, 100% { opacity: 0.15; transform: translateY(8px); }
            50% { opacity: 0.65; transform: translateY(-10px); }
          }
          .sc-star { transform-box: fill-box; transform-origin: center; animation: scTwinkle var(--d, 3s) ease-in-out var(--dl, 0s) infinite; }
          .sc-glow { transform-box: fill-box; transform-origin: center; animation: scPulseGlow 6s ease-in-out infinite; }
          .sc-cloud-1 { animation: scDriftSlow 68s linear -18s infinite; }
          .sc-cloud-2 { animation: scDriftMid 52s linear -34s infinite; }
          .sc-cloud-3 { animation: scDriftSlow 82s linear -55s infinite; }
          .sc-shoot-1 { animation: scShoot 11s ease-out 1.5s infinite; }
          .sc-shoot-2 { animation: scShoot 15s ease-out 7.5s infinite; }
          .sc-mote { animation: scMote var(--d, 6s) ease-in-out var(--dl, 0s) infinite; }
          @media (prefers-reduced-motion: reduce) {
            .sc-star, .sc-glow, .sc-cloud-1, .sc-cloud-2, .sc-cloud-3, .sc-shoot-1, .sc-shoot-2, .sc-mote { animation: none !important; }
          }
        `}</style>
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
        <linearGradient id={`${id}-shoot`} x1="0" y1="0" x2="1" y2="0.35">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0.95" />
        </linearGradient>
      </defs>

      <rect width="1200" height="400" fill={`url(#${id}-sky)`} />

      {(L.stars || L.duskStars) && (
        <g opacity={L.stars ? 0.9 : 0.45}>
          {(L.stars ? STARS : STARS.slice(0, 26)).map(([x, y, r, dur, delay], i) => (
            <circle key={i} cx={x} cy={y} r={r} fill="#fff" className="sc-star" style={{ ['--d' as any]: `${dur}s`, ['--dl' as any]: `${delay}s` }} />
          ))}
        </g>
      )}

      {L.stars && (
        <g>
          <line x1="210" y1="42" x2="290" y2="70" stroke={`url(#${id}-shoot)`} strokeWidth="1.6" strokeLinecap="round" className="sc-shoot-1" />
          <line x1="720" y1="26" x2="795" y2="52" stroke={`url(#${id}-shoot)`} strokeWidth="1.4" strokeLinecap="round" className="sc-shoot-2" />
        </g>
      )}

      <circle cx={sx} cy={sy} r={sr * 5.2} fill={`url(#${id}-glow)`} className="sc-glow" />
      <circle cx={sx} cy={sy} r={sr} fill={core} />
      {L.moon && <circle cx={sx + 9} cy={sy - 6} r={sr * 0.92} fill={L.sky[0]} />}

      {L.rays && (
        <g fill={glow}>
          {MOTES.map(([x, y, r, d, dl], i) => (
            <circle key={i} cx={x} cy={y} r={r} className="sc-mote" style={{ ['--d' as any]: `${d}s`, ['--dl' as any]: `${dl}s` }} />
          ))}
        </g>
      )}

      <g fill={L.cloud} opacity={L.stars ? 0.16 : 0.48}>
        <g className="sc-cloud-1"><ellipse cx="0" cy="92" rx="96" ry="14" /><ellipse cx="52" cy="83" rx="54" ry="16" /></g>
        <g className="sc-cloud-2"><ellipse cx="0" cy="58" rx="124" ry="12" /><ellipse cx="64" cy="50" rx="62" ry="14" /></g>
        <g className="sc-cloud-3"><ellipse cx="0" cy="134" rx="84" ry="10" /><ellipse cx="-40" cy="127" rx="46" ry="12" /></g>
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
