/** A live, resize-proof animated sky behind the home greeting.
 *  Follows local time across 5 vivid phases (morning, noon, afternoon, evening, night)
 *  AND live local weather + temperature (clear, partly-cloudy, cloudy, fog, rain, snow,
 *  storm, cold frost shimmer, and warm sunny radiance). */
import { memo } from 'react'

export type Phase = 'morning' | 'noon' | 'afternoon' | 'evening' | 'night'
export type WeatherCondition = 'clear' | 'partly-cloudy' | 'cloudy' | 'fog' | 'rain' | 'snow' | 'storm'

export function phaseOf(h: number): Phase {
  if (h >= 5 && h < 12) return 'morning'
  if (h >= 12 && h < 15) return 'noon'
  if (h >= 15 && h < 17) return 'afternoon'
  if (h >= 17 && h < 20) return 'evening'
  return 'night'
}

export function weatherConditionOf(code?: number | null): WeatherCondition {
  if (code == null || code === 0 || code === 1) return 'clear'
  if (code === 2) return 'partly-cloudy'
  if (code === 3) return 'cloudy'
  if (code === 45 || code === 48) return 'fog'
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return 'snow'
  if (code >= 95) return 'storm'
  if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) return 'rain'
  return 'cloudy'
}

type Look = {
  sky: string[]
  celestial: { right: string; top: string; size: number; core: string; glow: string; rim: string }
  hills: [string, string, string, string]
  mist: string
  cloud: string
  cloudOpacity: number
  stars?: number
  aurora?: boolean
  moon?: boolean
  rays?: boolean
  birds?: boolean
  motes?: boolean
  fireflies?: boolean
}

const LOOKS: Record<Phase, Look> = {
  morning: {
    sky: ['#2f6fd0', '#69ace8', '#b8d9f2', '#f7d6b5'],
    celestial: { right: '16%', top: '26%', size: 62, core: '#fff7de', glow: '#ffd699', rim: '#ffedd5' },
    hills: ['#6e8fb8', '#4c6d99', '#314c74', '#1c3152'],
    mist: 'rgba(255, 224, 190, 0.42)',
    cloud: '#fffaf4',
    cloudOpacity: 0.72,
    rays: true,
    birds: true,
    motes: true,
  },
  noon: {
    sky: ['#1565c8', '#3c92e8', '#7ac1f5', '#c8e6fb'],
    celestial: { right: '14%', top: '12%', size: 58, core: '#ffffff', glow: '#fff6c2', rim: '#fef9c3' },
    hills: ['#5d8ec2', '#3f6ea3', '#274f80', '#16355c'],
    mist: 'rgba(218, 238, 255, 0.36)',
    cloud: '#ffffff',
    cloudOpacity: 0.80,
    rays: true,
    motes: true,
  },
  afternoon: {
    sky: ['#1f5ea8', '#528cc8', '#b7a9c8', '#f2bd7c'],
    celestial: { right: '13%', top: '19%', size: 64, core: '#fff3cf', glow: '#ffc36b', rim: '#fde68a' },
    hills: ['#7279a6', '#505887', '#353d66', '#1e2444'],
    mist: 'rgba(250, 206, 148, 0.40)',
    cloud: '#fff2e0',
    cloudOpacity: 0.70,
    rays: true,
    birds: true,
    motes: true,
  },
  evening: {
    sky: ['#161c3d', '#492e60', '#b85454', '#f4a259'],
    celestial: { right: '15%', top: '34%', size: 68, core: '#ffdfb0', glow: '#ff7b47', rim: '#fed7aa' },
    hills: ['#513b5c', '#382947', '#231b35', '#131024'],
    mist: 'rgba(244, 134, 90, 0.34)',
    cloud: '#ffc19e',
    cloudOpacity: 0.56,
    stars: 16,
    rays: true,
    birds: true,
  },
  night: {
    sky: ['#030816', '#0a1736', '#162c58', '#223b6b'],
    celestial: { right: '13%', top: '14%', size: 50, core: '#f6f3e8', glow: '#98b6f2', rim: '#e2e8f0' },
    hills: ['#1c2d52', '#132242', '#0c1730', '#060c1b'],
    mist: 'rgba(72, 110, 180, 0.24)',
    cloud: '#7b93c2',
    cloudOpacity: 0.20,
    stars: 40,
    aurora: true,
    moon: true,
    fireflies: true,
  },
}

const STARS = Array.from({ length: 40 }, (_, i) => {
  const s1 = Math.sin(i * 12.9898 + 1.3) * 43758.5453
  const s2 = Math.sin(i * 78.233 + 2.7) * 12345.678
  const x = (s1 - Math.floor(s1)) * 96 + 2
  const y = Math.abs(s2 - Math.floor(s2)) * 58 + 3
  const size = i % 7 === 0 ? 3 : i % 3 === 0 ? 2.2 : 1.5
  const dur = (2.2 + (i % 5) * 0.75).toFixed(2)
  const delay = ((i % 9) * 0.42).toFixed(2)
  return { x: x.toFixed(2), y: y.toFixed(2), size, dur, delay }
})

const MOTES = Array.from({ length: 12 }, (_, i) => ({
  x: ((i * 8.3 + 6) % 92).toFixed(1),
  y: (18 + ((i * 13) % 52)).toFixed(1),
  size: i % 3 === 0 ? 5 : 3.5,
  dur: (5.2 + (i % 4) * 1.4).toFixed(1),
  delay: (i * 0.55).toFixed(2),
}))

const FIREFLIES = Array.from({ length: 10 }, (_, i) => ({
  x: ((i * 9.7 + 5) % 90).toFixed(1),
  y: (58 + ((i * 7) % 30)).toFixed(1),
  size: i % 2 === 0 ? 4 : 3,
  dur: (3.8 + (i % 4) * 1.1).toFixed(1),
  delay: (i * 0.65).toFixed(2),
}))

const RAINDROPS = Array.from({ length: 34 }, (_, i) => {
  const s = Math.sin(i * 31.7 + 0.9) * 10000
  const frac = s - Math.floor(s)
  return {
    left: ((i * 3.1 + frac * 4) % 104 - 2).toFixed(1),
    height: 14 + (i % 4) * 6,
    opacity: i % 3 === 0 ? 0.52 : i % 2 === 0 ? 0.36 : 0.24,
    dur: (0.62 + (i % 5) * 0.11).toFixed(2),
    delay: (-(i * 0.19) % 1.2).toFixed(2),
  }
})

const SNOWFLAKES = Array.from({ length: 28 }, (_, i) => {
  const s = Math.sin(i * 47.3 + 2.1) * 10000
  const frac = s - Math.floor(s)
  return {
    left: ((i * 3.7 + frac * 5) % 98 + 1).toFixed(1),
    size: i % 5 === 0 ? 5.5 : i % 3 === 0 ? 4 : 2.6,
    dur: (5.4 + (i % 6) * 1.15).toFixed(2),
    delay: (-(i * 0.45) % 6).toFixed(2),
    drift: i % 2 === 0 ? 18 : -16,
  }
})

const FROST_SPARKS = Array.from({ length: 14 }, (_, i) => ({
  x: ((i * 7.2 + 4) % 92).toFixed(1),
  y: (14 + ((i * 19) % 70)).toFixed(1),
  size: i % 3 === 0 ? 4 : 2.5,
  dur: (3.2 + (i % 4) * 0.9).toFixed(1),
  delay: (i * 0.4).toFixed(2),
}))

function CloudSvg({ variant, color }: { variant: 1 | 2 | 3; color: string }) {
  if (variant === 1) {
    return (
      <svg viewBox="0 0 210 64" width="210" height="64" preserveAspectRatio="xMidYMid meet" className="block">
        <path
          fill={color}
          d="M28 52h152c14 0 24-9 24-21 0-11-9-20-20-20-2 0-4 .2-6 .7C173 6 164 2 153 2c-13 0-24 8-28 20-3-2-7-3-11-3-9 0-17 5-21 13-3-1-6-2-9-2-10 0-18 6-21 14-3-1-6-2-9-2-13 0-26 9-26 20z"
        />
      </svg>
    )
  }
  if (variant === 2) {
    return (
      <svg viewBox="0 0 176 52" width="176" height="52" preserveAspectRatio="xMidYMid meet" className="block">
        <path
          fill={color}
          d="M24 44h128c11 0 20-7 20-16s-8-16-18-16c-3 0-6 .6-8 1.6C141 6 132 1 121 1c-12 0-22 7-26 17-3-2-7-3-11-3-9 0-17 6-20 14-2-.5-4-1-6-1-10 0-20 7-20 16h-14z"
        />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 156 46" width="156" height="46" preserveAspectRatio="xMidYMid meet" className="block">
      <path
        fill={color}
        d="M20 39h116c10 0 17-6 17-14s-7-14-16-14c-2 0-4 .3-6 1C126 5 117 1 107 1c-11 0-20 7-23 16-3-1.5-6-2-9-2-9 0-16 5-19 13-2-.5-4-.8-6-.8-9 0-16 5-16 11.8H20z"
      />
    </svg>
  )
}

const Scenery = memo(function Scenery({
  phase,
  weather = 'clear',
  temp = null,
  className = '',
  paused = false,
}: {
  phase: Phase
  weather?: WeatherCondition
  temp?: number | null
  className?: string
  paused?: boolean
}) {
  const L = LOOKS[phase]
  const { right, top, size, core, glow, rim } = L.celestial
  const maskId = `sc-moon-mask-${phase}`
  const gradMist = `sc-mist-${phase}`
  const gradSky = `linear-gradient(180deg, ${L.sky.join(', ')})`

  const isRain = weather === 'rain' || weather === 'storm'
  const isStorm = weather === 'storm'
  const isSnow = weather === 'snow'
  const isFog = weather === 'fog'
  const isCloudy = weather === 'cloudy' || isRain || isStorm
  const isCold = temp != null && temp <= 14
  const isFreezing = temp != null && temp <= 6
  const isHot = temp != null && temp >= 34 && (weather === 'clear' || weather === 'partly-cloudy') && phase !== 'night'

  const stars = L.stars && !isRain && weather !== 'cloudy' && !isFog ? STARS.slice(0, isSnow ? Math.min(18, L.stars) : L.stars) : []
  const cloudColor = isStorm ? '#334155' : isRain ? '#475569' : isSnow ? '#dbeafe' : isFog ? '#cbd5e1' : isCloudy ? '#94a3b8' : L.cloud
  const cloudOpacity = isStorm
    ? 0.88
    : isRain
      ? 0.82
      : isCloudy
        ? Math.max(L.cloudOpacity, 0.78)
        : weather === 'partly-cloudy'
          ? Math.max(L.cloudOpacity, 0.68)
          : isSnow || isFog
            ? 0.62
            : L.cloudOpacity
  const celestialOpacity = isStorm ? 0.14 : isRain ? 0.24 : isFog ? 0.35 : isCloudy ? 0.45 : isSnow ? 0.62 : 1
  const showRays = Boolean(L.rays && !isRain && !isCloudy && !isFog && !isSnow)
  const showBirds = Boolean(L.birds && !isRain && !isSnow && !isFog)
  const showMotes = Boolean(L.motes && !isRain && !isSnow && !isCloudy && !isFog)
  const showFireflies = Boolean(L.fireflies && !isRain && !isSnow && !isStorm)

  const moodOverlay = isStorm
    ? 'linear-gradient(180deg, rgba(10,16,32,0.72) 0%, rgba(18,28,48,0.58) 60%, rgba(10,15,28,0.74) 100%)'
    : isRain
      ? 'linear-gradient(180deg, rgba(20,30,48,0.58) 0%, rgba(30,44,68,0.42) 60%, rgba(14,22,38,0.58) 100%)'
      : isSnow
        ? 'linear-gradient(180deg, rgba(148,176,214,0.28) 0%, rgba(186,210,238,0.24) 60%, rgba(226,238,252,0.30) 100%)'
        : isFog
          ? 'linear-gradient(180deg, rgba(148,163,184,0.34) 0%, rgba(203,213,225,0.46) 65%, rgba(226,232,240,0.40) 100%)'
          : isCloudy
            ? 'linear-gradient(180deg, rgba(30,41,59,0.38) 0%, rgba(71,85,105,0.24) 65%, rgba(15,23,42,0.34) 100%)'
            : isHot
              ? 'radial-gradient(circle at 86% 18%, rgba(251,146,60,0.34) 0%, rgba(253,224,71,0.14) 36%, transparent 70%)'
              : ''

  return (
    <div
      className={`sc-root absolute inset-0 overflow-hidden select-none pointer-events-none ${paused ? 'sc-paused' : ''} ${className}`}
      data-weather={weather}
      aria-hidden="true"
    >
      {/* Layer 1: Full-bleed sky gradient + weather mood tint */}
      <div className="absolute inset-0" style={{ background: gradSky }} />
      {moodOverlay && <div className="absolute inset-0" style={{ background: moodOverlay }} />}
      {isCold && (
        <div
          className="absolute inset-0"
          style={{
            background: isFreezing
              ? 'linear-gradient(180deg, rgba(125,211,252,0.18) 0%, transparent 45%, rgba(186,230,253,0.28) 100%)'
              : 'linear-gradient(180deg, rgba(125,211,252,0.10) 0%, transparent 55%, rgba(186,230,253,0.16) 100%)',
          }}
        />
      )}

      {/* Layer 2: Aurora ribbon & percentage-positioned round starfield */}
      {L.aurora && !isRain && !isCloudy && <div className="sc-aurora absolute inset-x-[-18%] top-[-10%] h-[68%]" />}

      {stars.length > 0 && (
        <div className="absolute inset-0" style={{ opacity: L.moon ? 0.92 : 0.55 }}>
          {stars.map((st, i) => (
            <span
              key={i}
              className="sc-star absolute rounded-full bg-white"
              style={{
                left: `${st.x}%`,
                top: `${st.y}%`,
                width: st.size,
                height: st.size,
                boxShadow: st.size >= 2.2 ? '0 0 6px rgba(255,255,255,0.75)' : undefined,
                ['--d' as any]: `${st.dur}s`,
                ['--dl' as any]: `${st.delay}s`,
              }}
            />
          ))}
        </div>
      )}

      {L.moon && !isRain && !isCloudy && !isFog && (
        <>
          <span className="sc-shoot-line sc-shoot-line-1" />
          <span className="sc-shoot-line sc-shoot-line-2" />
        </>
      )}

      {/* Storm sky flash + lightning bolt */}
      {isStorm && (
        <>
          <div className="sc-lightning-flash absolute inset-0" />
          <svg
            className="sc-lightning-bolt absolute right-[24%] top-[8%] w-[68px] h-[140px]"
            viewBox="0 0 60 140"
            fill="none"
          >
            <path
              d="M36 0 L14 62 L30 62 L18 136 L52 50 L33 50 Z"
              fill="rgba(224,242,254,0.92)"
              filter="drop-shadow(0 0 12px rgba(125,211,252,0.95))"
            />
          </svg>
        </>
      )}

      {/* Layer 3: Celestial body (Sun with rotating rays OR true-masked Crescent Moon) */}
      <div
        className="absolute transition-opacity duration-700"
        style={{
          right,
          top,
          width: size * (isHot ? 3.8 : 3.2),
          height: size * (isHot ? 3.8 : 3.2),
          transform: 'translate(35%, -35%)',
          opacity: celestialOpacity,
        }}
      >
        <div
          className="sc-glow absolute inset-0 rounded-full"
          style={{
            background: `radial-gradient(circle, ${glow}${isHot ? 'dd' : 'aa'} 0%, ${glow}${isHot ? '55' : '38'} 38%, transparent 72%)`,
          }}
        />
        {showRays && (
          <div
            className="sc-rays absolute inset-[8%] rounded-full"
            style={{
              background: `repeating-conic-gradient(from 0deg, ${rim}${isHot ? '48' : '30'} 0deg 10deg, transparent 10deg 30deg)`,
              maskImage: 'radial-gradient(circle, rgba(0,0,0,0.85) 18%, rgba(0,0,0,0.35) 54%, transparent 76%)',
              WebkitMaskImage: 'radial-gradient(circle, rgba(0,0,0,0.85) 18%, rgba(0,0,0,0.35) 54%, transparent 76%)',
            }}
          />
        )}
        <div className="absolute inset-0 grid place-items-center">
          {L.moon ? (
            <svg width={size} height={size} viewBox="0 0 64 64" className="drop-shadow-[0_0_14px_rgba(186,210,255,0.55)]">
              <defs>
                <mask id={maskId}>
                  <rect width="64" height="64" fill="white" />
                  <circle cx="42" cy="24" r="22" fill="black" />
                </mask>
              </defs>
              <circle cx="32" cy="32" r="24" fill={core} mask={`url(#${maskId})`} />
            </svg>
          ) : (
            <span
              className="block rounded-full"
              style={{
                width: size,
                height: size,
                background: `radial-gradient(circle at 38% 35%, #ffffff 0%, ${core} 58%, ${glow} 100%)`,
                boxShadow: `0 0 28px ${glow}cc, 0 0 64px ${glow}66`,
              }}
            />
          )}
        </div>
      </div>

      {/* Layer 4: Crisp fixed-aspect clouds, gliding birds, sunlight motes / fireflies */}
      <div className="absolute inset-0 overflow-hidden" style={{ opacity: cloudOpacity }}>
        <div className="sc-cloud-track sc-cloud-a" style={{ top: isRain ? '4%' : '10%' }}>
          <CloudSvg variant={1} color={cloudColor} />
        </div>
        <div className="sc-cloud-track sc-cloud-b" style={{ top: isRain ? '16%' : '23%' }}>
          <CloudSvg variant={2} color={cloudColor} />
        </div>
        <div className="sc-cloud-track sc-cloud-c" style={{ top: isRain ? '28%' : '36%' }}>
          <CloudSvg variant={3} color={cloudColor} />
        </div>
        {(isCloudy || weather === 'partly-cloudy' || isSnow) && (
          <div className="sc-cloud-track sc-cloud-d" style={{ top: isRain ? '9%' : '17%' }}>
            <CloudSvg variant={1} color={cloudColor} />
          </div>
        )}
        {isRain && (
          <div className="sc-cloud-track sc-cloud-e" style={{ top: '2%' }}>
            <CloudSvg variant={2} color={isStorm ? '#1e293b' : '#334155'} />
          </div>
        )}
      </div>

      {showBirds && (
        <div className="absolute inset-0 overflow-hidden opacity-45">
          <div className="sc-bird-track sc-bird-1" style={{ top: '24%' }}>
            <svg width="24" height="12" viewBox="0 0 24 12" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" className="text-slate-900/70">
              <path d="M2 8 Q7 1 12 7 Q17 1 22 8" />
            </svg>
          </div>
          <div className="sc-bird-track sc-bird-2" style={{ top: '30%' }}>
            <svg width="18" height="10" viewBox="0 0 24 12" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" className="text-slate-900/60">
              <path d="M2 8 Q7 1 12 7 Q17 1 22 8" />
            </svg>
          </div>
        </div>
      )}

      {showMotes && (
        <div className="absolute inset-0">
          {MOTES.map((m, i) => (
            <span
              key={i}
              className="sc-mote absolute rounded-full"
              style={{
                left: `${m.x}%`,
                top: `${m.y}%`,
                width: m.size,
                height: m.size,
                background: core,
                boxShadow: `0 0 8px ${glow}`,
                ['--d' as any]: `${m.dur}s`,
                ['--dl' as any]: `${m.delay}s`,
              }}
            />
          ))}
        </div>
      )}

      {showFireflies && (
        <div className="absolute inset-0">
          {FIREFLIES.map((f, i) => (
            <span
              key={i}
              className="sc-firefly absolute rounded-full"
              style={{
                left: `${f.x}%`,
                top: `${f.y}%`,
                width: f.size,
                height: f.size,
                background: '#fde68a',
                boxShadow: '0 0 9px rgba(253, 230, 138, 0.9)',
                ['--d' as any]: `${f.dur}s`,
                ['--dl' as any]: `${f.delay}s`,
              }}
            />
          ))}
        </div>
      )}

      {/* Cold frost shimmer particles */}
      {isCold && !isRain && (
        <div className="absolute inset-0" style={{ opacity: isFreezing ? 0.9 : 0.55 }}>
          {FROST_SPARKS.map((f, i) => (
            <span
              key={i}
              className="sc-frost-spark absolute rounded-full"
              style={{
                left: `${f.x}%`,
                top: `${f.y}%`,
                width: f.size,
                height: f.size,
                background: '#e0f2fe',
                boxShadow: '0 0 8px rgba(186,230,253,0.9)',
                ['--d' as any]: `${f.dur}s`,
                ['--dl' as any]: `${f.delay}s`,
              }}
            />
          ))}
        </div>
      )}

      {/* Layer 4b: Live Rain streaks */}
      {isRain && (
        <div className="absolute inset-0 overflow-hidden">
          {RAINDROPS.map((r, i) => (
            <span
              key={i}
              className="sc-rain-drop absolute top-[-18%]"
              style={{
                left: `${r.left}%`,
                height: isStorm ? r.height + 6 : r.height,
                opacity: isStorm ? Math.min(0.75, r.opacity + 0.16) : r.opacity,
                ['--d' as any]: `${isStorm ? (Number(r.dur) * 0.78).toFixed(2) : r.dur}s`,
                ['--dl' as any]: `${r.delay}s`,
              }}
            />
          ))}
          <div className="absolute inset-x-0 bottom-0 h-16 bg-[linear-gradient(0deg,rgba(186,230,253,0.16)_0%,transparent_100%)]" />
        </div>
      )}

      {/* Layer 4c: Live Snowflakes */}
      {isSnow && (
        <div className="absolute inset-0 overflow-hidden">
          {SNOWFLAKES.map((sf, i) => (
            <span
              key={i}
              className="sc-snow-flake absolute top-[-8%] rounded-full bg-white"
              style={{
                left: `${sf.left}%`,
                width: sf.size,
                height: sf.size,
                boxShadow: '0 0 6px rgba(255,255,255,0.8)',
                ['--d' as any]: `${sf.dur}s`,
                ['--dl' as any]: `${sf.delay}s`,
                ['--dx' as any]: `${sf.drift}px`,
              }}
            />
          ))}
        </div>
      )}

      {/* Layer 5: Bottom-pinned smooth cubic-Bezier mountain horizon (resize-proof height clamp) */}
      <div
        className="absolute inset-x-0 bottom-0"
        style={{ height: 'clamp(104px, 44%, 220px)' }}
      >
        <svg
          viewBox="0 0 1200 260"
          preserveAspectRatio="none"
          className="w-full h-full block"
        >
          <defs>
            <linearGradient id={gradMist} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={isFog ? 'rgba(226,232,240,0.62)' : isSnow ? 'rgba(226,240,255,0.52)' : L.mist} stopOpacity="0" />
              <stop offset="62%" stopColor={isFog ? 'rgba(226,232,240,0.62)' : isSnow ? 'rgba(226,240,255,0.52)' : L.mist} stopOpacity="1" />
              <stop offset="100%" stopColor="rgba(6,10,20,0.42)" stopOpacity="1" />
            </linearGradient>
          </defs>
          <path
            fill={L.hills[0]}
            d="M0 148 C110 76 190 92 290 124 C390 156 470 54 585 96 C695 136 785 68 905 104 C1015 138 1105 78 1200 112 L1200 260 L0 260 Z"
          />
          <path
            fill={L.hills[1]}
            d="M0 176 C135 112 245 136 360 162 C475 188 575 94 705 142 C825 186 935 108 1065 144 C1125 160 1165 146 1200 154 L1200 260 L0 260 Z"
          />
          <rect x="0" y="96" width="1200" height="164" fill={`url(#${gradMist})`} />
          <path
            fill={L.hills[2]}
            d="M0 202 C160 154 295 184 445 198 C595 212 720 144 865 178 C995 208 1105 166 1200 184 L1200 260 L0 260 Z"
          />
          <path
            fill={L.hills[3]}
            d="M0 228 Q195 194 395 224 T815 216 T1200 212 L1200 260 L0 260 Z"
          />
        </svg>
      </div>

      {/* Drifting fog banks across mountain ridge */}
      {isFog && (
        <div className="absolute inset-0 overflow-hidden">
          <div className="sc-fog-bank sc-fog-1" />
          <div className="sc-fog-bank sc-fog-2" />
          <div className="sc-fog-bank sc-fog-3" />
        </div>
      )}
    </div>
  )
})

export default Scenery
