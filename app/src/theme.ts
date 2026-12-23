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
