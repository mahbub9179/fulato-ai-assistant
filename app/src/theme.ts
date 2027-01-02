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

/** Only what the eye sees: the colors of the page. Everything slower waits for afterTheme(). */
function paintTheme(resolved: 'light' | 'dark') {
  const root = document.documentElement
  // Hundreds of elements have their own color transition. Letting all of them run at once is what made the switch stutter.
  root.classList.add('theme-switching')
  root.dataset.theme = resolved
  root.style.colorScheme = resolved
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', resolved === 'light' ? '#ffffff' : '#080b11')
}

let after = 0
function afterTheme(mode: ThemeMode, resolved: 'light' | 'dark') {
  try { localStorage.setItem(THEME_KEY, mode) } catch {}
  // Older APKs do not have this plugin; they keep their default system bars
  if (Capacitor.isPluginAvailable('SystemTheme')) SystemTheme.apply({ dark: resolved === 'dark' }).catch(() => {})
  window.dispatchEvent(new CustomEvent('fulato:theme-changed', { detail: resolved }))
}

export function applyTheme(mode: ThemeMode): ThemeMode {
  const resolved = resolveTheme(mode)
  try { localStorage.setItem(THEME_KEY, mode) } catch {}
  if (typeof document === 'undefined') return mode
  paintTheme(resolved)
  const mine = ++after
  const done = () => {
    if (mine !== after) return
    after++
    document.documentElement.classList.remove('theme-switching')
    afterTheme(mode, resolved)
  }
  // After the new colors are on the screen. The timer covers a hidden page, which draws no frames.
  requestAnimationFrame(() => requestAnimationFrame(done))
  window.setTimeout(done, 120)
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

/** Light <-> Dark. A PC with a mouse gets a short circular reveal; phones switch in one frame,
 *  because a picture of the whole page being masked is the slowest thing a phone's browser can draw.
 */
export function applyThemeAnimated(
  mode: ThemeMode,
  ev?: { clientX?: number; clientY?: number; currentTarget?: HTMLElement | null },
): ThemeMode {
  if (typeof document === 'undefined' || resolveTheme(getTheme()) === resolveTheme(mode)) return applyTheme(mode)
  const startVT = (document as any).startViewTransition?.bind(document)
  const plain = Capacitor.isNativePlatform() || !startVT
    || window.matchMedia?.('(prefers-reduced-motion: reduce), (hover: none), (pointer: coarse), (max-width: 767px)').matches
  if (plain) return applyTheme(mode)

  let x = window.innerWidth / 2
  let y = 28
  if (ev?.clientX && ev?.clientY) {
    x = ev.clientX
    y = ev.clientY
  } else if (ev?.currentTarget?.getBoundingClientRect) {
    const r = ev.currentTarget.getBoundingClientRect()
    x = r.left + r.width / 2
    y = r.top + r.height / 2
  }
  const maxR = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y))
  const transition = startVT(() => { applyTheme(mode) })
  transition.ready
    .then(() => {
      document.documentElement.animate(
        { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${maxR}px at ${x}px ${y}px)`] },
        { duration: 260, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', pseudoElement: '::view-transition-new(root)' },
      )
    })
    .catch(() => {})
  transition.finished?.catch?.(() => {})
  return mode
}
