/** The small window over other programs (Ctrl+Alt+J in the desktop app): one box to ask, and the latest answer. */
import { useEffect, useRef, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { Copy, Loader2, Maximize2, Mic, Send, Square, X } from 'lucide-react'
import { connectLive, post, useStore } from './api'
import { Logo } from './brand'
import { chatModel } from './ModelPicker'

const tauri = (cmd: string, args: object) => (window as any).__TAURI_INTERNALS__?.invoke?.('plugin:window|' + cmd, args)?.catch?.(() => {})
const hide = () => (window as any).desktop?.close?.()
const openMain = async () => {
  for (const cmd of ['unminimize', 'show', 'set_focus']) await tauri(cmd, { label: 'main' })
  hide()
}

export default function Quick() {
  const { msgs, partial, state, connected, needSignin, listenUntil, halted, set } = useStore(useShallow((s) => ({
    msgs: s.msgs, partial: s.partial, state: s.state, connected: s.connected, needSignin: s.needSignin, listenUntil: s.listenUntil, halted: s.halted, set: s.set })))
  const [text, setText] = useState('')
  const [err, setErr] = useState('')
  const [copied, setCopied] = useState(false)
  const box = useRef<HTMLTextAreaElement>(null)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => connectLive(), [])
  useEffect(() => {
    const focus = () => box.current?.focus()
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') hide() }
    focus(); addEventListener('focus', focus); addEventListener('keydown', esc)
    return () => { removeEventListener('focus', focus); removeEventListener('keydown', esc) }
  }, [])
  useEffect(() => {
    if (!listenUntil) return
    const h = setTimeout(() => set({ listenUntil: 0 }), Math.max(0, listenUntil - Date.now()))
    return () => clearTimeout(h)
  }, [listenUntil])
  useEffect(() => { end.current?.scrollIntoView() }, [msgs.length, partial])
  const listening = listenUntil > Date.now()
  const busy = state === 'thinking' || !!partial
  const talking = state === 'speaking'
  const send = async () => {
    const t = text.trim()
    if (!t || busy) return
    setText(''); setErr('')
    try {
      const r = await post('/api/command', { text: t, speak: true, images: [], model: chatModel() })
      if (r.audio) new Audio('data:audio/wav;base64,' + r.audio).play().catch(() => {})
    } catch (e: any) { setErr(String(e.message || e)); setText((now) => now || t) }
  }
  const mic = () => post('/api/listen', {}).then(() => set({ listenUntil: Date.now() + 12000 })).catch((e) => setErr(String(e.message || e)))
  const stop = () => { set({ listenUntil: 0 }); post('/api/stop', {}).catch(() => {}) }
  const last = msgs.slice(-4)
  const answer = [...msgs].reverse().find((m) => m.type === 'reply')?.text
  const status = needSignin ? 'Sign in needed' : !connected ? 'Connecting…' : halted ? 'Emergency stop is on' : listening ? 'Listening…' : busy ? 'Thinking…' : talking ? 'Speaking…' : 'Ready'
  return (
    <div className="h-dvh flex flex-col bg-[var(--surface-solid)] text-[var(--text-1)] border border-[var(--border-1)] overflow-hidden">
      <header className="drag shrink-0 h-11 pl-3 pr-1.5 flex items-center gap-2 border-b border-[var(--border-1)] select-none">
        <Logo size={18} />
        <span className="text-[13px] font-semibold">FULATO</span>
        <span role="status" className="flex-1 min-w-0 truncate text-[12px] text-[var(--text-3)]">{status}</span>
        {answer && <button className="no-drag ws-icon" title={copied ? 'Copied' : 'Copy the answer'} aria-label="Copy the answer" onClick={() => { navigator.clipboard.writeText(answer); setCopied(true); setTimeout(() => setCopied(false), 1500) }}><Copy size={14} /></button>}
        <button className="no-drag ws-icon" title="Open FULATO" aria-label="Open FULATO" onClick={openMain}><Maximize2 size={14} /></button>
        <button className="no-drag ws-icon" title="Hide (Esc)" aria-label="Hide" onClick={hide}><X size={15} /></button>
      </header>
      <div className="flex-1 min-h-0 overflow-y-auto scroll-thin px-3.5 py-3 space-y-2.5 text-[13.5px] leading-relaxed">
        {needSignin ? <div className="text-center py-8 space-y-3"><p className="text-[var(--text-2)]">Sign in to FULATO first.</p><button className="ws-btn" onClick={openMain}>Open FULATO</button></div>
          : !last.length && !partial ? <p className="text-center text-[var(--text-3)] py-8">Ask anything. The answer stays here, over your other programs.</p>
            : last.map((m, i) => m.type === 'user'
              ? <p key={i} dir="auto" className="bn w-fit max-w-[88%] ml-auto rounded-2xl rounded-br-md px-3 py-1.5 bg-[var(--surface-2)] border border-[var(--border-1)] whitespace-pre-wrap break-words">{m.text}</p>
              : <p key={i} dir="auto" className="bn whitespace-pre-wrap break-words select-text">{m.text}</p>)}
        {partial && <p dir="auto" className="bn whitespace-pre-wrap break-words">{partial}</p>}
        {busy && !partial && <p className="text-[var(--text-3)] flex items-center gap-2"><Loader2 size={13} className="animate-spin" />Thinking…</p>}
        {err && <p role="alert" className="text-rose-500">{err}</p>}
        <div ref={end} />
      </div>
      {!needSignin && <form className="shrink-0 flex items-end gap-1.5 p-2.5 border-t border-[var(--border-1)]" onSubmit={(e) => { e.preventDefault(); send() }}>
        <textarea ref={box} value={text} onChange={(e) => setText(e.target.value)} dir="auto" rows={1} aria-label="Message" placeholder="Ask FULATO"
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() } }}
          className="bn studio-input flex-1 min-w-0 h-10 max-h-28 px-3 py-2 text-[14px] resize-none" />
        <button type="button" className={`ws-icon !w-10 !h-10 ${listening ? 'text-emerald-500' : ''}`} aria-label={listening || talking ? 'Stop' : 'Speak'} title={listening || talking ? 'Stop' : 'Speak'} onClick={listening || talking ? stop : mic}>{listening || talking ? <Square size={15} /> : <Mic size={16} />}</button>
        <button className="studio-primary-btn w-10 h-10 rounded-xl grid place-items-center disabled:opacity-50" aria-label="Send" disabled={!connected || busy || !text.trim()}><Send size={15} /></button>
      </form>}
    </div>
  )
}
