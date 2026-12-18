/** Minimal FULATO Floating Assistant Indicator.
 *  Hidden during normal in-app typing/processing so it never overlaps the composer.
 *  Only renders a compact glowing FULATO flower orb when hands-free wake listening is active. */
import { AnimatePresence, motion } from 'framer-motion'
import { useShallow } from 'zustand/react/shallow'
import { post, useStore } from './api'
import { Logo } from './brand'

export default function FloatingAssistant() {
  const { state, listenUntil, set } = useStore(useShallow((s) => ({ state: s.state, listenUntil: s.listenUntil, set: s.set })))
  const listening = state === 'listening' && listenUntil > Date.now()

  if (!listening) return null

  const stopAll = async () => {
    set({ listenUntil: 0 })
    try { await post('/api/stop', {}) } catch {}
  }

  return (
    <AnimatePresence>
      <motion.button
        type="button"
        onClick={stopAll}
        title="Listening — tap to stop"
        aria-label="Listening — tap to stop"
        initial={{ opacity: 0, scale: 0.7 }}
        animate={{ opacity: 1, scale: 1 }}
        exit={{ opacity: 0, scale: 0.7 }}
        transition={{ duration: 0.16 }}
        className="fixed top-14 right-4 z-[65] w-11 h-11 rounded-full bg-[#0d1526]/90 ring-2 ring-emerald-400/70 shadow-[0_0_24px_rgba(52,211,153,0.45)] grid place-items-center backdrop-blur-md"
      >
        <Logo size={24} className="animate-pulse" />
      </motion.button>
    </AnimatePresence>
  )
}
