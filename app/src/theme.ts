/** Theme manager for FULATO: defaults to clean Light mode with Dark and System toggles. */
import { Capacitor, registerPlugin } from '@capacitor/core'

export type ThemeMode = 'light' | 'dark' | 'system'

const SystemTheme = registerPlugin<{ apply(o: { dark: boolean }): Promise<void> }>('SystemTheme')

const THEME_KEY = 'fulato.theme'

export function getTheme(): ThemeMode {
  try {
    const saved = localStorage.getItem(THEME_KEY)
    if (saved === 'dark' || saved === 'light' || saved === 'system') return saved
  } catch {}
  return 'light'
}

export function resolveTheme(mode: ThemeMode): 'light' | 'dark' {
  if (mode === 'system') {
    if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches) {
      return 'dark'
    }
    return 'light'
  }
  return mode
}

const GLASS_KEY = 'fulato.glass'
/** Glass menus: on unless turned off here (phones and "reduce transparency" systems never blur). */
export const getGlass = () => { try { return localStorage.getItem(GLASS_KEY) !== 'off' } catch { return true } }
export function setGlass(on: boolean) {
  try { localStorage.setItem(GLASS_KEY, on ? 'on' : 'off') } catch {}
  document.documentElement.dataset.glass = on ? 'on' : 'off'
}

export function applyTheme(mode: ThemeMode): ThemeMode {
  try {
    localStorage.setItem(THEME_KEY, mode)
  } catch {}
  const resolved = resolveTheme(mode)
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = resolved
    document.documentElement.style.colorScheme = resolved
    const meta = document.querySelector('meta[name="theme-color"]')
    if (meta) meta.setAttribute('content', resolved === 'light' ? '#ffffff' : '#080b11')
  }
  // Older APKs do not have this plugin; they keep their default system bars
  if (Capacitor.isPluginAvailable('SystemTheme')) SystemTheme.apply({ dark: resolved === 'dark' }).catch(() => {})
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('fulato:theme-changed', { detail: resolved }))
  }
  return mode
}

let systemListening = false
export function initTheme(): ThemeMode {
  if (!systemListening && typeof window !== 'undefined' && window.matchMedia) {
    systemListening = true
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    mq.addEventListener?.('change', () => {
      if (getTheme() === 'system') applyTheme('system')
    })
  }
  document.documentElement.dataset.glass = getGlass() ? 'on' : 'off'
  return applyTheme(getTheme())
}

export function toggleTheme(): ThemeMode {
  const curResolved = resolveTheme(getTheme())
  return applyTheme(curResolved === 'light' ? 'dark' : 'light')
}

/** Smooth circular ripple transition (View Transitions API) when switching Light <-> Dark.
 *  Falls back gracefully to a gentle CSS cross-fade on browsers without startViewTransition
 *  and swaps immediately when prefers-reduced-motion is enabled.
 */
export function applyThemeAnimated(
  mode: ThemeMode,
  ev?: { clientX?: number; clientY?: number; currentTarget?: HTMLElement | null },
): ThemeMode {
  const curResolved = resolveTheme(getTheme())
  const nextResolved = resolveTheme(mode)
  if (typeof document === 'undefined' || curResolved === nextResolved) {
    return applyTheme(mode)
  }
  const reduceMotion = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  if (reduceMotion) {
    return applyTheme(mode)
  }

  let x = typeof window !== 'undefined' ? window.innerWidth / 2 : 0
  let y = 28
  if (ev?.clientX && ev?.clientY) {
    x = ev.clientX
    y = ev.clientY
  } else if (ev?.currentTarget?.getBoundingClientRect) {
    const r = ev.currentTarget.getBoundingClientRect()
    x = r.left + r.width / 2
    y = r.top + r.height / 2
  }

  const startVT = (document as any).startViewTransition?.bind(document)
  if (typeof startVT === 'function') {
    const maxR = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y),
    )
    document.documentElement.classList.add('theme-vt-active')
    const transition = startVT(() => {
      applyTheme(mode)
    })
    transition.ready
      .then(() => {
        document.documentElement.animate(
          {
            clipPath: [
              `circle(0px at ${x}px ${y}px)`,
              `circle(${maxR}px at ${x}px ${y}px)`,
            ],
          },
          {
            duration: 480,
            easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
            pseudoElement: '::view-transition-new(root)',
          },
        )
      })
      .catch(() => {})
    transition.finished
      .finally(() => {
        document.documentElement.classList.remove('theme-vt-active')
      })
    return mode
  }

  // Smooth CSS fallback for engines without View Transitions
  document.documentElement.classList.add('theme-fade-transition')
  applyTheme(mode)
  window.setTimeout(() => {
    document.documentElement.classList.remove('theme-fade-transition')
  }, 340)
  return mode
}
