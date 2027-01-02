import { AnimatePresence, motion } from 'framer-motion'
import { Mic, MicOff, PhoneOff, Volume2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { post, toast, useStore } from './api'
import { Logo } from './brand'
import { langOfText } from './deviceVoice'
import { chatModel } from './ModelPicker'

type Phase = 'listening' | 'thinking' | 'speaking' | 'paused'

/** Full-screen Hands-Free Live Voice Conversation overlay for Desktop and Mobile. */
export default function VoiceLive({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [phase, setPhase] = useState<Phase>('listening')
  const [heard, setHeard] = useState('')
  const [reply, setReply] = useState('')
  const [muted, setMuted] = useState(false)
  const srRef = useRef<any>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const aliveRef = useRef(false)
  const mutedRef = useRef(false)
  mutedRef.current = muted

  const stopOutput = () => {
    try { audioRef.current?.pause(); audioRef.current = null } catch {}
    try { if ('speechSynthesis' in window) window.speechSynthesis.cancel() } catch {}
  }

  const stopRec = () => {
    try { srRef.current?.abort?.() } catch {}
    srRef.current = null
  }

  const listen = () => {
    if (!aliveRef.current || mutedRef.current) {
      setPhase('paused')
      return
    }
    const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) {
      setPhase('paused')
      toast('Hands-free voice requires a browser or WebView with Speech Recognition.', false)
      return
    }
    stopRec()
    try {
      const sr = new SR()
      sr.continuous = false
      sr.interimResults = true
      sr.lang = navigator.language || 'en-US'
      let finalText = ''
      sr.onstart = () => { if (aliveRef.current) setPhase('listening') }
      sr.onresult = (ev: any) => {
        let txt = ''
        for (let i = 0; i < ev.results.length; i++) txt += ev.results[i][0]?.transcript || ''
        finalText = txt.trim()
        if (aliveRef.current) setHeard(finalText)
      }
      sr.onerror = (ev: any) => {
        if (!aliveRef.current) return
        if (ev?.error === 'no-speech') {
          window.setTimeout(() => { if (aliveRef.current && !mutedRef.current) listen() }, 400)
          return
        }
        if (ev?.error && ev.error !== 'aborted') {
          setPhase('paused')
        }
      }
      sr.onend = () => {
        srRef.current = null
        if (!aliveRef.current) return
        if (finalText) {
          void askAi(finalText)
        } else if (!mutedRef.current) {
          window.setTimeout(() => { if (aliveRef.current && !mutedRef.current) listen() }, 350)
        } else {
          setPhase('paused')
        }
      }
      srRef.current = sr
      sr.start()
    } catch {
      setPhase('paused')
    }
  }

  const speakAndResume = (text: string, audioB64?: string | null) => {
    if (!aliveRef.current) return
    setPhase('speaking')
    const after = () => {
      if (!aliveRef.current) return
      if (!mutedRef.current) listen()
      else setPhase('paused')
    }
    if (audioB64) {
      const a = new Audio('data:audio/wav;base64,' + audioB64)
      audioRef.current = a
      a.onended = after
      a.onerror = after
      a.play().catch(after)
      return
    }
    if ('speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel()
        const clean = text.replace(/```[\s\S]*?```/g, ' ').replace(/[*#`_~>]/g, '').trim().slice(0, 1400)
        if (!clean) { after(); return }
        const utt = new SpeechSynthesisUtterance(clean)
        utt.lang = langOfText(clean) || navigator.language || 'en-US'
        utt.onend = after
        utt.onerror = after
        window.speechSynthesis.speak(utt)
        return
      } catch {}
    }
    after()
  }

  const askAi = async (prompt: string) => {
    if (!aliveRef.current) return
    setPhase('thinking')
    setReply('')
    const prevCount = useStore.getState().msgs.length
    try {
      const r = await post('/api/command', { text: prompt, speak: true, images: [], model: chatModel() })
      if (!aliveRef.current) return
      window.dispatchEvent(new Event('fulato:chats-changed'))

      if (r?.queued) {
        // Host PC admin mode streams the reply over WebSocket & may speak it natively on PC.
        const ans = await new Promise<string>((resolve) => {
          let settled = false
          const finish = (txt: string) => {
            if (settled) return
            settled = true
            unsub()
            window.clearTimeout(timer)
            resolve(txt)
          }
          const timer = window.setTimeout(() => finish(useStore.getState().partial || ''), 45000)
          const unsub = useStore.subscribe((st) => {
            if (!aliveRef.current) { finish(''); return }
            if (st.partial) setReply(st.partial)
            if (st.msgs.length > prevCount) {
              const latest = [...st.msgs.slice(prevCount)].reverse().find((m) => m.type === 'reply')
              if (latest?.text) finish(latest.text)
            }
          })
        })
        if (!aliveRef.current) return
        setReply(ans)
        // If PC engine is already speaking aloud, wait for it to finish instead of double-speaking.
        if (useStore.getState().state === 'speaking') {
          setPhase('speaking')
          await new Promise<void>((resolve) => {
            const timer = window.setTimeout(() => { unsub(); resolve() }, 30000)
            const unsub = useStore.subscribe((st) => {
              if (!aliveRef.current || st.state !== 'speaking') {
                unsub()
                window.clearTimeout(timer)
                resolve()
              }
            })
          })
          if (aliveRef.current && !mutedRef.current) listen()
          return
        }
        if (ans) speakAndResume(ans, null)
        else listen()
        return
      }

      const ans = String(r?.reply || '').trim()
      setReply(ans)
      if (ans || r?.audio) {
        speakAndResume(ans, r?.audio)
      } else {
        listen()
      }
    } catch (e: any) {
      if (!aliveRef.current) return
      toast(String(e?.message || e), false)
      setPhase('paused')
    }
  }

  useEffect(() => {
    if (!open) {
      aliveRef.current = false
      stopRec()
      stopOutput()
      return
    }
    aliveRef.current = true
    setHeard('')
    setReply('')
    setMuted(false)
    listen()
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => {
      aliveRef.current = false
      window.removeEventListener('keydown', onKey)
      stopRec()
      stopOutput()
    }
  }, [open])

  const tapOrb = () => {
    if (phase === 'speaking') {
      stopOutput()
      setMuted(false)
      listen()
      return
    }
    if (phase === 'paused') {
      setMuted(false)
      listen()
    }
  }

  const toggleMute = () => {
    const next = !muted
    setMuted(next)
    if (next) {
      stopRec()
      stopOutput()
      setPhase('paused')
    } else {
      listen()
    }
  }

  const tone = phase === 'listening' ? '#10b981' : phase === 'speaking' ? '#38bdf8' : phase === 'thinking' ? '#3b82f6' : '#737372'
  const label = phase === 'listening' ? 'Listening…' : phase === 'thinking' ? 'Thinking…' : phase === 'speaking' ? 'Speaking… (tap orb to interrupt)' : 'Paused · Tap orb to speak'

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          role="dialog"
          aria-label="Voice conversation"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="fixed inset-0 z-[95] bg-[var(--bg)]/95 backdrop-blur-xl flex flex-col items-center justify-between p-6 pt-safe pb-safe"
        >
          <div className="w-full max-w-4xl pt-5 flex items-center justify-between text-[13px] text-[var(--text-3)]">
            <span className="inline-flex items-center gap-2 font-semibold text-[var(--text-1)]">
              <Volume2 size={15} className="text-[#2f7cf6]" />
              Live Voice
            </span>
            <span className="text-[12px]">{chatModel() === 'auto' ? 'Auto model' : chatModel().replace(/^api:[^/]+\//, '')}</span>
          </div>

          <div className="flex flex-col items-center text-center max-w-lg w-full px-4">
            <button
              type="button"
              onClick={tapOrb}
              aria-label={label}
              className="relative w-44 h-44 rounded-full grid place-items-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-hi)]"
            >
              {(phase === 'listening' || phase === 'speaking') && [0, 0.55].map((delay) => (
                <motion.span
                  key={delay}
                  className="absolute inset-0 rounded-full border-2"
                  style={{ borderColor: tone }}
                  animate={{ scale: [0.92, 1.38], opacity: [0.55, 0] }}
                  transition={{ duration: 1.5, repeat: Infinity, delay, ease: 'easeOut' }}
                />
              ))}
              <motion.div
                className="w-32 h-32 rounded-full grid place-items-center surface-solid border border-[var(--border-2)] shadow-2xl"
                animate={{
                  scale: phase === 'speaking' ? [1, 1.07, 1] : phase === 'thinking' ? [1, 0.96, 1] : 1,
                  boxShadow: `0 0 42px -6px ${tone}88`,
                }}
                transition={{ duration: phase === 'speaking' ? 0.9 : 1.8, repeat: Infinity }}
              >
                <Logo size={54} mood={phase === 'speaking' ? 'dance' : 'calm'} />
              </motion.div>
            </button>

            <div className="mt-7 text-[15px] font-semibold text-[var(--text-1)]">{label}</div>
            {heard && (
              <p dir="auto" className="bn mt-3 text-[14px] text-[var(--text-2)] line-clamp-3">
                “{heard}”
              </p>
            )}
            {reply && (
              <p dir="auto" className="bn mt-3 text-[13.5px] text-[var(--text-3)] line-clamp-4">
                {reply}
              </p>
            )}
          </div>

          <div className="flex items-center gap-5 pb-4">
            <button
              type="button"
              onClick={toggleMute}
              title={muted ? 'Resume microphone' : 'Mute microphone'}
              aria-label={muted ? 'Resume microphone' : 'Mute microphone'}
              className={`w-14 h-14 rounded-full grid place-items-center border transition-colors ${
                muted
                  ? 'bg-amber-500/15 border-amber-500/40 text-amber-500'
                  : 'bg-[var(--surface-2)] border-[var(--border-2)] text-[var(--text-1)] hover:bg-[var(--surface-3)]'
              }`}
            >
              {muted ? <MicOff size={22} /> : <Mic size={22} />}
            </button>
            <button
              type="button"
              onClick={onClose}
              title="End live voice"
              aria-label="End live voice"
              className="w-14 h-14 rounded-full grid place-items-center bg-rose-600 hover:bg-rose-500 text-white shadow-lg transition-colors"
            >
              <PhoneOff size={22} />
            </button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
