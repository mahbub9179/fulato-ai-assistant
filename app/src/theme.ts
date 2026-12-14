/** Theme manager for FULATO: defaults to clean ChatGPT-style Light mode with 1-tap Dark mode toggle. */
export type ThemeMode = 'light' | 'dark'

const THEME_KEY = 'fulato.theme'

export function getTheme(): ThemeMode {
  try {
    const saved = localStorage.getItem(THEME_KEY)
    if (saved === 'dark' || saved === 'light') return saved
  } catch {}
  return 'light'
}

export function applyTheme(mode: ThemeMode): ThemeMode {
  try {
    localStorage.setItem(THEME_KEY, mode)
  } catch {}
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = mode
    document.documentElement.style.colorScheme = mode
    const meta = document.querySelector('meta[name="theme-color"]')
    if (meta) meta.setAttribute('content', mode === 'light' ? '#ffffff' : '#080b11')
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('fulato:theme-changed', { detail: mode }))
  }
  return mode
}

export function initTheme(): ThemeMode {
  return applyTheme(getTheme())
}

export function toggleTheme(): ThemeMode {
  return applyTheme(getTheme() === 'light' ? 'dark' : 'light')
}
