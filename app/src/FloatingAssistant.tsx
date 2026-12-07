/** Compact Siri-like Floating Assistant Activation Pill.
 *  Surfaces live voice states (Listening, Thinking, Speaking, Awaiting Confirmation, Offline, Error)
 *  with visible microphone privacy indicator and one-tap Pause / Stop controls. */
import { AnimatePresence, motion } from 'framer-motion'
import { MicOff, Square, X } from 'lucide-react'
import { useState } from 'react'
import { post, useStore } from './api'
import { Logo } from './brand'

export default function FloatingAssistant() {
  const { state, connected, online, micOn, listenUntil, approvals, set } = useStore()
  const [dismissed, setDismissed] = useState(false)

  const listening = state === 'listening' && listenUntil > Date.now()
  const confirming = approvals.length > 0
  const active = listening || state === 'thinking' || state === 'speaking' || confirming || state === 'error'

  if (!active && dismissed) return null
  if (!active) return null

  const label = confirming
    ? 'Awaiting Confirmation'
    : !connected
    ? 'Offline'
    : state === 'error'
    ? 'Error'
    : listening
    ? 'Listening…'
    : state === 'thinking'
    ? 'Processing…'
    : state === 'speaking'
    ? 'Speaking'
    : !online
    ? 'Offline Mode'
    : 'Ready'

  const tone = confirming
    ? 'ring-amber-400/50 bg-[#15120c]/95'
    : state === 'error'
    ? 'ring-rose-400/50 bg-[#180d12]/95'
    : listening
    ? 'ring-emerald-400/55 bg-[#0c1614]/95'
    : 'ring-[#287df0]/55 bg-[#0c1322]/95'

  const stopAll = async () => {
    set({ listenUntil: 0 })
    try { await post('/api/stop', {}) } catch {}
  }

  const pauseMic = async () => {
    set({ micOn: false, listenUntil: 0 })
    try { await post('/api/mic', { on: false }) } catch {}
  }

  return (
    <AnimatePresence>
      <motion.div
        role="status"
        aria-live="polite"
        initial={{ opacity: 0, y: 18, scale: 0.94 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 14, scale: 0.95 }}
        transition={{ duration: 0.18 }}
        className={`fixed bottom-20 md:bottom-6 left-1/2 -translate-x-1/2 z-[65] flex items-center gap-2.5 pl-2.5 pr-2 py-1.5 rounded-full ring-1 shadow-[0_16px_48px_-12px_rgba(0,0,0,0.85)] backdrop-blur-md ${tone}`}
      >
        <div className="relative flex items-center justify-center w-8 h-8 rounded-full bg-white/[0.06]">
          <Logo size={20} />
          {(listening || state === 'speaking') && (
            <span className="absolute -top-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-emerald-400 ring-2 ring-[#0c1322]" title="Microphone active" />
          )}
        </div>

        <div className="min-w-0 pr-1">
          <div className="text-[12.5px] font-semibold text-white leading-tight whitespace-nowrap">{label}</div>
          {(listening || state === 'speaking') && (
            <div className="flex items-end gap-0.5 h-2.5 mt-0.5" aria-hidden="true">
              {[0, 0.15, 0.3, 0.45].map((d) => (
                <motion.span
                  key={d}
                  className={`w-0.5 rounded-full ${listening ? 'bg-emerald-400' : 'bg-sky-400'}`}
                  animate={{ height: ['3px', '10px', '4px'] }}
                  transition={{ duration: 0.7, repeat: Infinity, delay: d }}
                />
              ))}
            </div>
          )}
        </div>

        {micOn && listening && (
          <button type="button" onClick={pauseMic} title="Pause microphone" aria-label="Pause microphone"
            className="w-7 h-7 rounded-full grid place-items-center bg-white/[0.07] text-slate-200 hover:bg-white/15">
            <MicOff size={13} />
          </button>
        )}
        <button type="button" onClick={stopAll} title="Stop" aria-label="Stop"
          className="w-7 h-7 rounded-full grid place-items-center bg-rose-500/20 text-rose-200 hover:bg-rose-500/35">
          <Square size={12} />
        </button>
        <button type="button" onClick={() => setDismissed(true)} title="Hide indicator" aria-label="Hide indicator"
          className="w-6 h-6 rounded-full grid place-items-center text-slate-400 hover:text-white">
          <X size={13} />
        </button>
      </motion.div>
    </AnimatePresence>
  )
}
