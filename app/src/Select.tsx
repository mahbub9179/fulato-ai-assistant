import { Children, Fragment, isValidElement, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { ReactElement, ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Check, ChevronDown, Search, X } from 'lucide-react'

type Item = { value: string; label: string; off: boolean; group: string }

const textOf = (n: ReactNode) => Children.toArray(n).join('')

function read(nodes: ReactNode, group = '', out: Item[] = []): Item[] {
  Children.forEach(nodes, (child) => {
    if (!isValidElement(child)) return
    const c = child as ReactElement<any>
    if (c.type === 'option') {
      const label = textOf(c.props.children)
      out.push({ value: String(c.props.value ?? label), label, off: !!c.props.disabled, group })
    } else if (c.type === 'optgroup') read(c.props.children, c.props.label, out)
    else if (c.type === Fragment) read(c.props.children, group, out)
  })
  return out
}

let closeOpen: (() => void) | null = null
/** A menu that is open tells how to close it; returns what to do when it is gone. */
export function menuOpened(close: () => void) {
  closeOpen = close
  return () => { if (closeOpen === close) closeOpen = null }
}
/** The phone's Back button: closes an open menu first. */
export function closeSelect(): boolean {
  if (!closeOpen) return false
  closeOpen()
  return true
}

const SEARCH_FROM = 11
const GAP = 6

/**
 * A menu of choices in FULATO's own look. Written like a native select: `<option>` and `<optgroup>` inside.
 * On a PC the list floats at the field, on a phone it comes up from the bottom. `split` shows "Name (note)" as a name with a quiet note.
 */
export function Select({ value, onChange, children, className = 'field', disabled, split, title, 'aria-label': aria }: {
  value: string | number | undefined
  onChange: (e: { target: { value: string } }) => void
  children: ReactNode
  className?: string
  disabled?: boolean
  split?: boolean
  title?: string
  'aria-label'?: string
}) {
  const items = read(children)
  const [open, setOpen] = useState(false)
  const [phone, setPhone] = useState(false)
  const [name, setName] = useState('')
  const [q, setQ] = useState('')
  const [at, setAt] = useState(-1)
  const [pos, setPos] = useState({ left: 0, width: 0, top: 0, bottom: 0, up: false, max: 320 })
  const button = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const typed = useRef({ text: '', t: 0 })
  const shutAt = useRef(0)
  const id = useId()

  const current = items.find((i) => i.value === String(value))
  const parts = (label: string): [string, string] => {
    const m = split ? /^(.+?) \((.+)\)$/.exec(label) : null
    return m ? [m[1], m[2]] : [label, '']
  }
  const needle = q.trim().toLowerCase()
  const shown = needle ? items.filter((i) => `${i.label} ${i.group}`.toLowerCase().includes(needle)) : items
  const searchable = items.length >= SEARCH_FROM
  const groups = useMemo(() => [...new Set(shown.map((i) => i.group))], [shown.map((i) => i.group).join('\n')])

  const place = () => {
    const r = button.current?.getBoundingClientRect()
    if (!r) return
    const below = innerHeight - r.bottom - GAP - 12
    const above = r.top - GAP - 12
    const want = Math.min(340, items.length * 36 + groups.length * 24 + (searchable ? 52 : 12))
    const up = below < want && above > below
    const width = Math.min(Math.max(r.width, 190), innerWidth - 24)
    setPos({ left: Math.max(12, Math.min(r.left, innerWidth - width - 12)), width, up,
      top: r.bottom + GAP, bottom: innerHeight - r.top + GAP, max: Math.max(140, Math.min(340, up ? above : below)) })
  }
  const show = () => {
    // a tap on the field's label closes the menu and must not open it again
    if (disabled || !items.length || Date.now() - shutAt.current < 350) return
    setPhone(matchMedia('(max-width: 639px)').matches)
    setName(aria || button.current?.closest('label')?.querySelector('span')?.textContent || title || 'Choose')
    setQ('')
    setAt(items.findIndex((i) => i.value === String(value)))
    place()
    setOpen(true)
  }
  const close = (back = true) => {
    setOpen(false)
    if (back) button.current?.focus({ preventScroll: true })
  }
  const pick = (i?: Item) => {
    if (!i || i.off) return
    close()
    if (i.value !== String(value)) onChange({ target: { value: i.value } })
  }

  useLayoutEffect(() => {
    if (!open) return
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'center' })
    // a phone does not open its keyboard by itself: the list stays fully visible
    const search = panel.current?.querySelector('input')
    ;(search && !phone ? search : list.current)?.focus({ preventScroll: true })
  }, [open])

  useEffect(() => {
    if (!open) return
    const shut = () => close(false)
    const gone = menuOpened(shut)
    const outside = (e: PointerEvent) => {
      const t = e.target as Node
      if (!panel.current?.contains(t) && !button.current?.contains(t)) { shutAt.current = Date.now(); close(false) }
    }
    const follow = (e: Event) => { if (!panel.current?.contains(e.target as Node)) place() }
    addEventListener('pointerdown', outside, true)
    addEventListener('scroll', follow, true)
    addEventListener('resize', place)
    return () => {
      gone()
      removeEventListener('pointerdown', outside, true)
      removeEventListener('scroll', follow, true)
      removeEventListener('resize', place)
    }
  }, [open])

  // Registered anew after every render, so it always sees the list as it is shown. It runs before the page's own keys:
  // Escape closes the menu and not the window behind it.
  useEffect(() => {
    if (!open) return
    const move = (from: number, step: number) => {
      for (let n = 0, i = from; n < shown.length; n++) {
        i = (i + step + shown.length) % shown.length
        if (!shown[i].off) { setAt(i); list.current?.querySelector(`[data-i="${i}"]`)?.scrollIntoView({ block: 'nearest' }); return }
      }
    }
    const key = (e: KeyboardEvent) => {
      if (e.isComposing) return
      const done = () => { e.preventDefault(); e.stopPropagation() }
      if (e.key === 'Escape') { done(); close() }
      else if (e.key === 'Tab') close()
      else if (e.key === 'ArrowDown') { done(); move(at, 1) }
      else if (e.key === 'ArrowUp') { done(); move(at < 0 ? 0 : at, -1) }
      else if (e.key === 'Enter') { done(); pick(shown[at]) }
      else if (!(e.target instanceof HTMLInputElement)) {
        if (e.key === ' ') { done(); pick(shown[at]) }
        else if (e.key === 'Home') { done(); move(-1, 1) }
        else if (e.key === 'End') { done(); move(0, -1) }
        else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
          done()
          const now = Date.now()
          typed.current = { text: (now - typed.current.t < 800 ? typed.current.text : '') + e.key.toLowerCase(), t: now }
          const hit = shown.findIndex((i) => !i.off && i.label.toLowerCase().startsWith(typed.current.text))
          if (hit >= 0) move(hit - 1, 1)
        }
      }
    }
    addEventListener('keydown', key, true)
    return () => removeEventListener('keydown', key, true)
  })

  const [label, note] = parts(current?.label ?? (String(value ?? '') || items[0]?.label || ''))
  return (
    <>
      <button ref={button} type="button" disabled={disabled || !items.length} title={title} aria-label={aria ? `${aria}: ${label}` : undefined}
        aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? id : undefined}
        className={`pick ${className}`} onClick={() => (open ? close() : show())}
        onKeyDown={(e) => { if (!open && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) { e.preventDefault(); show() } }}>
        <span className="min-w-0 flex-1 truncate">{label}{note && <span className="pick-note"> {note}</span>}</span>
        <ChevronDown size={15} strokeWidth={1.8} className={`pick-arrow ${open ? 'rotate-180' : ''}`} />
      </button>
      {createPortal(
        <AnimatePresence>
          {open && (
            <div className="fixed inset-0 z-[1950] pointer-events-none" onClick={(e) => e.stopPropagation()} onMouseDown={(e) => e.stopPropagation()}>
              {phone && <motion.div className="absolute inset-0 bg-black/50 pointer-events-auto" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                transition={{ duration: 0.16 }} onClick={() => close(false)} />}
              <motion.div ref={panel} data-pick-menu className={`pick-menu pointer-events-auto ${phone ? 'pick-sheet' : 'rounded-xl'}`}
                style={phone ? undefined : { left: pos.left, width: pos.width, maxHeight: pos.max, transformOrigin: pos.up ? 'bottom' : 'top', ...(pos.up ? { bottom: pos.bottom } : { top: pos.top }) }}
                initial={phone ? { y: '100%' } : { opacity: 0, scale: 0.97, y: pos.up ? 4 : -4 }} animate={phone ? { y: 0 } : { opacity: 1, scale: 1, y: 0 }}
                exit={phone ? { y: '100%' } : { opacity: 0, scale: 0.98 }} transition={phone ? { type: 'spring', stiffness: 420, damping: 40 } : { duration: 0.12 }}>
                {phone && (
                  <div className="shrink-0 flex items-center justify-between gap-3 pl-5 pr-2.5 pt-3 pb-1.5">
                    <span className="text-[16px] font-semibold text-[var(--text-1)] truncate">{name}</span>
                    <button type="button" aria-label="Close" className="w-10 h-10 grid place-items-center rounded-full text-[var(--text-3)]" onClick={() => close(false)}><X size={18} /></button>
                  </div>
                )}
                {searchable && (
                  <div className={`shrink-0 relative ${phone ? 'px-4 pb-2' : 'p-1.5 border-b border-[var(--border-1)]'}`}>
                    <Search size={14} className={`absolute ${phone ? 'left-7 top-[13px]' : 'left-4 top-1/2 -translate-y-1/2'} text-[var(--text-3)] pointer-events-none`} />
                    <input type="text" role="combobox" aria-expanded aria-controls={id} aria-label={`Search: ${name}`} placeholder="Search" autoComplete="off" spellCheck={false}
                      className={`pick-search ${phone ? 'h-10 text-[16px]' : 'h-8 text-[13px]'}`} value={q} onChange={(e) => { setQ(e.target.value); setAt(0) }} />
                  </div>
                )}
                <div ref={list} id={id} role="listbox" aria-label={name} tabIndex={-1} aria-activedescendant={at >= 0 ? `${id}-${at}` : undefined}
                  className={`flex-1 min-h-0 overflow-y-auto overscroll-contain scroll-thin outline-none ${phone ? 'px-2.5 pb-3' : 'p-1.5'}`}>
                  {!shown.length && <div className="px-3 py-5 text-center text-[13px] text-[var(--text-3)]">Nothing found</div>}
                  {groups.map((g) => (
                    <div key={g} role={g ? 'group' : undefined} aria-label={g || undefined}>
                      {g && <div className="px-2.5 pt-2.5 pb-1 text-[11.5px] font-medium text-[var(--text-3)]">{g}</div>}
                      {shown.map((i, n) => {
                        if (i.group !== g) return null
                        const on = i.value === String(value)
                        const [a, b] = parts(i.label)
                        return (
                          <div key={i.value} id={`${id}-${n}`} data-i={n} role="option" aria-selected={on} aria-disabled={i.off || undefined}
                            className={`pick-row ${phone ? 'min-h-12 px-3 text-[15px]' : 'min-h-9 px-2.5 text-[13px]'} ${n === at ? 'is-at' : ''} ${on ? 'is-on' : ''}`}
                            onPointerMove={() => { if (n !== at && !phone) setAt(n) }} onClick={() => pick(i)}>
                            <span className="min-w-0 flex-1 break-words leading-snug">{a}</span>
                            {b && <span className="pick-note shrink-0 max-w-[55%] truncate">{b}</span>}
                            <Check size={phone ? 18 : 15} strokeWidth={2.2} className={`shrink-0 text-[var(--accent-hi)] ${on ? '' : 'invisible'}`} />
                          </div>
                        )
                      })}
                    </div>
                  ))}
                </div>
              </motion.div>
            </div>
          )}
        </AnimatePresence>, document.body)}
    </>
  )
}
