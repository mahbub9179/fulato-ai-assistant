/**
 * Brand and owner. Locked: only the admin changes these, in code (there is no setting for them).
 */
export const BRAND = 'FULATO'
export const OWNER = { name: 'Mahbub', role: 'Admin', photo: './owner.webp' }

export type FlowerMood = 'calm' | 'think' | 'dance' | 'glad'

const PETALS = ['#7eecd8', '#2ccdb2', '#38b6f6', '#4184f6', '#6c6ef5']

/** The living FULATO flower mark: five luminous petals with blinking eyes, a gentle smile, and mood-based motion. */
export function Logo({
  size = 32,
  mood = 'calm',
  className = '',
}: {
  size?: number
  mood?: FlowerMood
  className?: string
}) {
  return (
    <span
      className={`fl-mark shrink-0 ${className}`}
      data-mood={mood}
      style={{ width: size, height: size }}
      role="img"
      aria-label={BRAND}
    >
      <span className="fl-mark-body">
        <svg viewBox="-92 -92 184 184" width={size} height={size}>
          {PETALS.map((c, i) => (
            <g key={c} transform={`rotate(${i * 72})`}>
              <ellipse className={`fl-mark-p${i}`} cy="-45" rx="28" ry="44" fill={c} />
            </g>
          ))}
          <circle r="31" fill="#ffffff" />
          <g fill="#14152b">
            <ellipse className="fl-mark-eye" cx="-11" cy="-3" rx="5" ry="7.6" />
            <ellipse className="fl-mark-eye" cx="11" cy="-3" rx="5" ry="7.6" />
          </g>
          <path d="M-6 10Q0 16 6 10" fill="none" stroke="#14152b" strokeWidth="3.2" strokeLinecap="round" />
        </svg>
      </span>
    </span>
  )
}

export function greeting(d = new Date()) {
  const h = d.getHours()
  return h < 5 ? 'Good night' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : h < 21 ? 'Good evening' : 'Good night'
}
