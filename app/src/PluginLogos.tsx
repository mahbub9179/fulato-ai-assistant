import { Plug } from 'lucide-react'

export function PluginLogo({ id, size = 26 }: { id: string; size?: number }) {
  switch (id) {
    case 'gmail':
      return (
        <svg viewBox="0 0 24 24" width={size} height={size} className="shrink-0" aria-hidden="true">
          <path fill="#EA4335" d="M20 5.5v13a1.5 1.5 0 01-1.5 1.5H17V9.9L12 13.7 7 9.9V20H5.5A1.5 1.5 0 014 18.5v-13A1.5 1.5 0 015.5 4h.6L12 8.45 17.9 4h.6A1.5 1.5 0 0120 5.5z" />
          <path fill="#4285F4" d="M4 7.5v11A1.5 1.5 0 005.5 20H7V9.9L4 7.5z" />
          <path fill="#34A853" d="M20 7.5v11a1.5 1.5 0 01-1.5 1.5H17V9.9l3-2.4z" />
          <path fill="#FBBC04" d="M17 9.9l3-2.4V5.5A1.5 1.5 0 0017.9 4L17 4.7V9.9z" />
          <path fill="#C5221F" d="M7 9.9L4 7.5V5.5A1.5 1.5 0 016.1 4L7 4.7V9.9z" />
        </svg>
      )
    case 'google_calendar':
      return (
        <svg viewBox="0 0 24 24" width={size} height={size} className="shrink-0" aria-hidden="true">
          <rect x="3" y="4" width="18" height="17" rx="3" fill="#4285F4" />
          <path fill="#FFFFFF" d="M6.5 8.5h11v9.5h-11z" />
          <path fill="#34A853" d="M17.5 18h3.5v-2.5a3 3 0 01-3 3h-.5z" />
          <path fill="#FBBC04" d="M17.5 8.5H21V18h-3.5z" />
          <path fill="#EA4335" d="M17.5 18l3.5-3.5V18a3 3 0 01-3 3h-.5z" />
          <text x="12" y="15.8" textAnchor="middle" fill="#1967D2" fontSize="7.4" fontWeight="700" fontFamily="system-ui, sans-serif">31</text>
        </svg>
      )
    case 'google_drive':
      return (
        <svg viewBox="0 0 24 24" width={size} height={size} className="shrink-0" aria-hidden="true">
          <path fill="#0066DA" d="M5.6 20l2.9-5h11.9l-2.9 5H5.6z" />
          <path fill="#00AC47" d="M8.5 4h5.8L8.5 14l-2.9 5-2.9-5L8.5 4z" />
          <path fill="#FFBA00" d="M14.3 4h-5.8l5.8 10h5.8L14.3 4z" />
          <path fill="#EA4335" d="M20.4 15l-2.9 5-3.2-5.5 2.9-4.5 3.2 5z" opacity="0.25" />
        </svg>
      )
    case 'google_suite':
      return (
        <svg viewBox="0 0 24 24" width={size} height={size} className="shrink-0" aria-hidden="true">
          <path fill="#4285F4" d="M21.8 12.2c0-.7-.1-1.4-.2-2H12v3.9h5.5c-.2 1.3-1 2.4-2.1 3.1v2.6h3.4c2-1.8 3-4.6 3-7.6z" />
          <path fill="#34A853" d="M12 22c2.8 0 5.1-.9 6.8-2.5l-3.4-2.6c-.9.6-2.1 1-3.4 1-2.6 0-4.9-1.8-5.7-4.2H2.8v2.7C4.5 19.7 8 22 12 22z" />
          <path fill="#FBBC05" d="M6.3 13.7c-.2-.6-.3-1.2-.3-1.7s.1-1.2.3-1.7V7.6H2.8C2.1 9 1.7 10.4 1.7 12s.4 3 1.1 4.4l3.5-2.7z" />
          <path fill="#EA4335" d="M12 6.1c1.5 0 2.9.5 3.9 1.5l2.9-2.9C17.1 3 14.8 2 12 2 8 2 4.5 4.3 2.8 7.6l3.5 2.7C7.1 7.9 9.4 6.1 12 6.1z" />
        </svg>
      )
    case 'github':
      return (
        <svg viewBox="0 0 24 24" width={size} height={size} className="shrink-0 text-[var(--text-1)]" aria-hidden="true">
          <path fill="currentColor" d="M12 .5C5.6.5.5 5.7.5 12.1c0 5.1 3.3 9.5 7.9 11 .6.1.8-.3.8-.6v-2.2c-3.2.7-3.9-1.4-3.9-1.4-.5-1.3-1.3-1.7-1.3-1.7-1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1 1.8 2.7 1.3 3.4 1 .1-.8.4-1.3.7-1.6-2.6-.3-5.3-1.3-5.3-5.8 0-1.3.5-2.3 1.2-3.1-.1-.3-.5-1.5.1-3.1 0 0 1-.3 3.2 1.2a11.2 11.2 0 015.8 0c2.2-1.5 3.2-1.2 3.2-1.2.6 1.6.2 2.8.1 3.1.8.8 1.2 1.9 1.2 3.1 0 4.5-2.7 5.5-5.3 5.8.4.4.8 1.1.8 2.2v3.2c0 .3.2.7.8.6 4.6-1.5 7.9-5.9 7.9-11C23.5 5.7 18.4.5 12 .5z" />
        </svg>
      )
    case 'notion':
      return (
        <svg viewBox="0 0 24 24" width={size} height={size} className="shrink-0 text-[var(--text-1)]" aria-hidden="true">
          <path fill="currentColor" d="M4.5 3.8l11.2-.8c1.4-.1 1.7 0 2.6.6l3.1 2.2c.5.4.7.5.7 1v12.9c0 .9-.3 1.4-1.4 1.5l-13.2.8c-.9.1-1.3-.1-1.7-.7L3.1 17.8c-.5-.7-.7-1.2-.7-1.9V5.2c0-.8.3-1.3 1.4-1.4h.7zm2.2 3.1c-.1.4.1.6.5.6l.9.1v9.1l-.9.2c-.3.1-.4.3-.4.7h4.3c.1-.4-.1-.6-.5-.7l-.8-.1v-6.1l4.8 7.3h1.4V7.5l.8-.1c.3-.1.4-.3.4-.7h-3.6c-.1.4.1.6.5.7l.7.1v5.5L9.9 6.8H6.7z" />
        </svg>
      )
    case 'slack':
      return (
        <svg viewBox="0 0 24 24" width={size} height={size} className="shrink-0" aria-hidden="true">
          <path fill="#E01E5A" d="M6.2 15.2a2 2 0 11-2-2h2v2zm1 0a2 2 0 114 0v5a2 2 0 11-4 0v-5z" />
          <path fill="#36C5F0" d="M9.2 6.2a2 2 0 112-2v2h-2zm0 1a2 2 0 110 4h-5a2 2 0 110-4h5z" />
          <path fill="#2EB67D" d="M18.2 9.2a2 2 0 112 2h-2v-2zm-1 0a2 2 0 11-4 0v-5a2 2 0 114 0v5z" />
          <path fill="#ECB22E" d="M15.2 18.2a2 2 0 11-2 2v-2h2zm0-1a2 2 0 110-4h5a2 2 0 110 4h-5z" />
        </svg>
      )
    case 'telegram_bot':
      return (
        <svg viewBox="0 0 24 24" width={size} height={size} className="shrink-0" aria-hidden="true">
          <circle cx="12" cy="12" r="10.5" fill="#229ED9" />
          <path fill="#FFFFFF" d="M16.9 7.8l-1.9 9c-.1.6-.5.8-1 .5l-2.9-2.1-1.4 1.3c-.2.2-.3.3-.6.3l.2-3 5.4-4.9c.2-.2 0-.3-.4-.1l-6.7 4.2-2.9-.9c-.6-.2-.6-.6.1-.9l11.2-4.3c.5-.2 1 .1.9.9z" />
        </svg>
      )
    default:
      return (
        <span className="inline-flex items-center justify-center text-[#2f7cf6]" style={{ width: size, height: size }}>
          <Plug size={Math.round(size * 0.72)} />
        </span>
      )
  }
}
