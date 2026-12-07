/**
 * Brand and owner. Locked: only the admin changes these, in code (there is no setting for them).
 */
export const BRAND = 'FULATO'
export const OWNER = { name: 'Mahbub', role: 'Admin', photo: './owner.webp' }

let uid = 0
/** The FULATO mark: five overlapping luminous petals around a white core. */
export function Logo({ size = 32, className = '' }: { size?: number; className?: string }) {
  const id = `fl${++uid}`
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" className={`shrink-0 ${className}`} aria-label={BRAND}>
      <defs>
        <radialGradient id={`${id}g`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#3880f5" stopOpacity="0.45" />
          <stop offset="100%" stopColor="#3880f5" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="32" cy="32" r="30" fill={`url(#${id}g)`} />
      <g>
        <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#58e0c8" fillOpacity="0.9" />
        <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#2ccdb2" fillOpacity="0.9" transform="rotate(72 32 32)" />
        <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#38b6f6" fillOpacity="0.9" transform="rotate(144 32 32)" />
        <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#4184f6" fillOpacity="0.9" transform="rotate(216 32 32)" />
        <ellipse cx="32" cy="19.5" rx="9.2" ry="13.5" fill="#6c6ef5" fillOpacity="0.9" transform="rotate(288 32 32)" />
      </g>
      <circle cx="32" cy="32" r="4.6" fill="#ffffff" />
    </svg>
  )
}

export function greeting(d = new Date()) {
  const h = d.getHours()
  return h < 5 ? 'Good night' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : h < 21 ? 'Good evening' : 'Good night'
}
