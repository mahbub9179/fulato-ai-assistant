import { useEffect, useRef, type RefObject } from 'react'
import { createPortal } from 'react-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Paperclip, X } from 'lucide-react'
import { useMedia } from './hooks'
import { TOOL_GROUPS } from './tools'
import { openWorkspace } from './overlays'

type Props = {
  open: boolean
  onClose: () => void
  onAttach: () => void
  anchorRef: RefObject<HTMLButtonElement | null>
}

export default function ToolsMenu({ open, onClose, onAttach, anchorRef }: Props) {
  const mobile = useMedia('(max-width: 1023px)')
  const containerRef = useRef<HTMLDivElement>(null)
  const wasOpen = useRef(false)

  useEffect(() => {
    if (!open) {
      if (wasOpen.current) {
        wasOpen.current = false
        anchorRef.current?.focus()
      }
      return
    }
    wasOpen.current = true
    const t = window.setTimeout(() => {
      const first = containerRef.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')
      first?.focus()
    }, 20)

    const onDown = (e: MouseEvent) => {
      const target = e.target as Node
      if (containerRef.current?.contains(target) || anchorRef.current?.contains(target)) return
      onClose()
    }
    const onKey = (e: KeyboardEvent) => {
      const items = Array.from(containerRef.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') || [])
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
        return
      }
      if (!items.length) return
      const idx = items.indexOf(document.activeElement as HTMLButtonElement)
      if (e.key === 'ArrowDown') {
        e.preventDefault()
        items[(idx + 1) % items.length].focus()
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        items[(idx - 1 + items.length) % items.length].focus()
      } else if (e.key === 'Home') {
        e.preventDefault()
        items[0].focus()
      } else if (e.key === 'End') {
        e.preventDefault()
        items[items.length - 1].focus()
      }
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      window.clearTimeout(t)
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open, onClose, anchorRef])

  const content = (
    <div className="space-y-2.5">
      <div>
        <div className="px-2.5 pb-1 text-[12px] font-medium text-[var(--text-3)]">Attach</div>
        <button
          type="button"
          role="menuitem"
          onClick={() => { onClose(); onAttach() }}
          className="tool-row"
        >
          <span className="tool-row-icon"><Paperclip size={16} strokeWidth={1.5} /></span>
          <span className="min-w-0 flex-1">
            <span className="block text-[13.5px] font-medium leading-tight">Attach photo</span>
            <span className="block text-[11.5px] text-[var(--text-3)] truncate mt-0.5">Add an image to your message</span>
          </span>
        </button>
      </div>
      {TOOL_GROUPS.map((g) => (
        <div key={g.id} className="pt-1.5 border-t border-[var(--border-1)]">
          <div className="px-2.5 pb-1 text-[12px] font-medium text-[var(--text-3)]">{g.label}</div>
          <div className="space-y-0.5">
            {g.tools.map((t) => (
              <button
                key={t.id}
                type="button"
                role="menuitem"
                onClick={() => { onClose(); openWorkspace(t.id) }}
                className="tool-row"
              >
                <span className="tool-row-icon"><t.icon size={16} strokeWidth={1.5} /></span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[13.5px] font-medium leading-tight">{t.label}</span>
                  <span className="block text-[11.5px] text-[var(--text-3)] truncate mt-0.5">{t.desc}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  )

  if (mobile) {
    return typeof document !== 'undefined'
      ? createPortal(
          <AnimatePresence>
            {open && (
              <motion.div
                className="fixed inset-0 z-[70] flex items-end bg-black/40 backdrop-blur-[2px]"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.16 }}
                onClick={onClose}
              >
                <motion.div
                  ref={containerRef}
                  role="menu"
                  aria-label="Tools"
                  onClick={(e) => e.stopPropagation()}
                  className="sheet w-full flex flex-col overflow-hidden"
                  initial={{ y: '100%' }}
                  animate={{ y: 0 }}
                  exit={{ y: '100%' }}
                  transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                >
                  <div className="sheet-handle shrink-0" />
                  <div className="flex items-center justify-between px-4 py-2 border-b border-[var(--border-1)] shrink-0">
                    <span className="text-[15px] font-semibold text-[var(--text-1)]">Tools</span>
                    <button
                      type="button"
                      onClick={onClose}
                      aria-label="Close tools menu"
                      className="w-8 h-8 grid place-items-center rounded-lg text-[var(--text-3)] hover:text-[var(--text-1)] hover:bg-[var(--surface-2)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]"
                    >
                      <X size={16} />
                    </button>
                  </div>
                  <div className="overflow-y-auto overscroll-contain scroll-thin p-2.5">
                    {content}
                  </div>
                </motion.div>
              </motion.div>
            )}
          </AnimatePresence>,
          document.body,
        )
      : null
  }

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          ref={containerRef}
          role="menu"
          aria-label="Tools"
          className="popover absolute bottom-full left-0 mb-2.5 z-50 w-[300px] max-h-[65dvh] overflow-y-auto scroll-thin p-2"
          initial={{ opacity: 0, scale: 0.96, y: 4 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: 4 }}
          transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
        >
          {content}
        </motion.div>
      )}
    </AnimatePresence>
  )
}
