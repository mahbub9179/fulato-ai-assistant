import { desktop } from './api'

/** The frame of the desktop app is drawn by the page. The three buttons are one element above everything, so no page, dialog or lock
 * can be without them; the headers keep their corner free (.win-pad in styles.css). */
export function WindowButtons() {
  if (!desktop) return null
  const dot = (label: string, color: string, ink: string, d: string, run: () => void) => (
    <button type="button" aria-label={label} title={label} onClick={run} className="win-dot" style={{ background: color }}>
      <svg viewBox="0 0 8 8" aria-hidden="true"><path d={d} stroke={ink} strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" fill="none" /></svg>
    </button>)
  return <div className="win-corner" role="group" aria-label="Window controls">
    {dot('Minimize', '#FEBC2E', '#7A4F00', 'M1.2 4h5.6', () => desktop!.minimize())}
    {dot('Maximize', '#28C840', '#005712', 'M1.5 4.8V6.5h1.7M6.5 3.2V1.5H4.8', () => desktop!.maximize())}
    {dot('Close', '#FF5F57', '#6F0C08', 'M1.8 1.8l4.4 4.4M6.2 1.8l-4.4 4.4', () => desktop!.close())}
  </div>
}

const BARS = 'header, .fm-bar, .stg-header, .win-bar'
/** These keep the mouse for themselves: typing, sliding, choosing in a menu, and things that are dragged on their own. */
const OWN = 'input, textarea, select, [contenteditable="true"], [draggable="true"], [role="slider"], [role="menuitem"], [role="option"], [role="separator"], .fm-win, .fm-list, .win-corner'
const PRESS = 'button, a, summary, [role="button"], [role="tab"], [role="switch"], [role="checkbox"]'

/**
 * Moving the window. It starts once the mouse has moved a little with the button down, not at the press itself: so a click stays a
 * click, a double click still makes the window large, and the bar can be held anywhere, on a button too.
 */
export function moveWindow() {
  const tauri = (window as any).__TAURI_INTERNALS__
  if (!desktop) return
  document.documentElement.classList.add('has-win')
  if (!tauri) { document.documentElement.classList.add('is-electron'); return }
  const label = tauri.metadata?.currentWindow?.label || 'main'
  const call = (cmd: string) => Promise.resolve(tauri.invoke(`plugin:window|${cmd}`, { label })).catch(() => {})
  let from: { x: number; y: number; id: number; far: number } | null = null, moved = false
  const held = (e: MouseEvent) => {
    const el = e.target as Element | null
    if (e.button || !el?.closest || el.closest(OWN)) return null
    const bar = el.closest(BARS)
    if (!(bar && bar.getBoundingClientRect().top < 48) && e.clientY > 44) return null
    if (el instanceof HTMLElement && e.offsetX > el.clientWidth && el.scrollHeight > el.clientHeight) return null  // a scroll bar
    return el
  }
  addEventListener('pointerdown', (e) => {
    moved = false
    const el = e.pointerType === 'touch' ? null : held(e)
    from = el && { x: e.screenX, y: e.screenY, id: e.pointerId, far: el.closest(PRESS) ? 6 : 2 }
  }, true)
  addEventListener('pointermove', (e) => {
    if (!from) return
    if (!(e.buttons & 1)) { from = null; return }
    if (Math.hypot(e.screenX - from.x, e.screenY - from.y) < from.far) return
    const id = from.id
    from = null
    moved = true
    getSelection()?.removeAllRanges()
    ;(e.target as Element)?.dispatchEvent(new PointerEvent('pointercancel', { bubbles: true, pointerId: id }))  // the mouse belongs to Windows now: no button stays pressed
    void call('start_dragging')
  }, true)
  addEventListener('pointerup', () => { from = null }, true)
  addEventListener('blur', (e) => { if (e.target === window) from = null }, true)  // the window itself; pressing the bar also takes the keyboard from a field
  addEventListener('click', (e) => { if (moved) { moved = false; e.preventDefault(); e.stopImmediatePropagation() } }, true)  // letting go after a move is no click
  addEventListener('dragstart', (e) => { if (from) e.preventDefault() }, true)
  addEventListener('dblclick', (e) => { const el = held(e); if (el && !el.closest(PRESS)) void call('toggle_maximize') })
}
