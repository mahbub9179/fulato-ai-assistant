/**
 * Brand and owner. Locked: only the admin changes these, in code (there is no setting for them).
 */
export const BRAND = 'FULATO'
export const OWNER = { name: 'Mahbub', role: 'Admin', photo: './owner.webp' }

let uid = 0
/** The M mark: two overlapping ribbons. */
export function Logo({ size = 32, className = '' }: { size?: number; className?: string }) {
  const id = `m${++uid}`
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" className={`shrink-0 ${className}`} aria-label={BRAND}>
      <defs>
        <linearGradient id={`${id}a`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#38bdf8" /><stop offset="1" stopColor="#2563eb" />
        </linearGradient>
        <linearGradient id={`${id}b`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#7dd3fc" /><stop offset="1" stopColor="#1d4ed8" />
        </linearGradient>
      </defs>
      <path d="M13 49 L22 15 L32 37" fill="none" stroke={`url(#${id}a)`} strokeWidth="8.6" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M32 37 L42 15 L51 49" fill="none" stroke={`url(#${id}b)`} strokeWidth="8.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function greeting(d = new Date()) {
  const h = d.getHours()
  return h < 5 ? 'Good night' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : h < 21 ? 'Good evening' : 'Good night'
}
