/** System-wide Quick Bar (Alt+Space or Ctrl+Alt+J in the desktop app): works on the text selected in any program, and puts the answer back there. */
import { useEffect, useRef, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import {
  Check, ClipboardPaste, Copy, CornerUpLeft, Languages, Lightbulb, ListChecks, Loader2, Maximize2, Mic, PenLine, Send, SpellCheck, Square, X,
} from 'lucide-react'
import { api, connectLive, post, useStore } from './api'
import { Logo } from './brand'
import { chatModel } from './ModelPicker'

const tauri = (cmd: string, args: object) => (window as any).__TAURI_INTERNALS__?.invoke?.('plugin:window|' + cmd, args)?.catch?.(() => {})
const hide = () => (window as any).desktop?.close?.()
const openMain = async () => {
  for (const cmd of ['unminimize', 'show', 'set_focus']) await tauri(cmd, { label: 'main' })
  hide()
}

const TEXT_ACTIONS: { id: string; label: string; icon: any; prompt: (s: string) => string }[] = [
  { id: 'rewrite', label: 'Rewrite', icon: PenLine, prompt: (s) => `Rewrite this more clearly and naturally, keeping the same language and meaning. Return only the new text:\n\n${s}` },
  { id: 'grammar', label: 'Fix grammar', icon: SpellCheck, prompt: (s) => `Fix grammar, spelling, and punctuation in the same language. Return only the corrected text:\n\n${s}` },
  { id: 'reply', label: 'Reply', icon: CornerUpLeft, prompt: (s) => `Draft a concise, polite reply in the same language to this message. Return only the reply:\n\n${s}` },
  { id: 'translate', label: 'Translate', icon: Languages, prompt: (s) => `Translate this naturally (if it is in English, into the language I usually write to you in; otherwise into English). Return only the translation:\n\n${s}` },
  { id: 'summarize', label: 'Summarize', icon: ListChecks, prompt: (s) => `Summarize this in 3 concise bullet points in the same language:\n\n${s}` },
  { id: 'explain', label: 'Explain', icon: Lightbulb, prompt: (s) => `Explain this simply and clearly in the same language:\n\n${s}` },
]

export default function Quick() {
  const { msgs, partial, state, connected, needSignin, listenUntil, halted, set } = useStore(useShallow((s) => ({
    msgs: s.msgs, partial: s.partial, state: s.state, connected: s.connected, needSignin: s.needSignin, listenUntil: s.listenUntil, halted: s.halted, set: s.set })))
  const [text, setText] = useState('')
  const [err, setErr] = useState('')
  const [copied, setCopied] = useState(false)
  const [taken, setTaken] = useState<{ text: string; app: string; can_paste: boolean; admin_app?: boolean }>({ text: '', app: '', can_paste: false })
  const since = useRef(0)  // answers older than the last opening belong to another text
  const box = useRef<HTMLTextAreaElement>(null)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => connectLive(), [])
  useEffect(() => {
    const focus = () => box.current?.focus()
    const opened = () => {
      focus(); setErr('')
      since.current = Date.now() / 1000
      api('/api/anywhere').then(setTaken).catch(() => setTaken({ text: '', app: '', can_paste: false }))  // a member, or not signed in yet
    }
    opened()
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') hide() }
    addEventListener('focus', focus)
    addEventListener('keydown', esc)
    addEventListener('fulato:quick-open', opened)
    return () => {
      removeEventListener('focus', focus)
      removeEventListener('keydown', esc)
      removeEventListener('fulato:quick-open', opened)
    }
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

  const sendPrompt = async (promptText: string, speak = false) => {
    const t = promptText.trim()
    if (!t || busy) return
    setText(''); setErr('')
    try {
      const r = await post('/api/command', { text: t, speak, images: [], model: chatModel() })
      if (speak && r.audio) new Audio('data:audio/wav;base64,' + r.audio).play().catch(() => {})
    } catch (e: any) {
      setErr(String(e.message || e))
      setText((now) => now || t)
    }
  }

  const runTextAction = async (act: (typeof TEXT_ACTIONS)[number]) => {
    if (busy) return
    let source = text.trim() || taken.text
    if (!source) {
      try {
        source = (await navigator.clipboard.readText()).trim()
      } catch {
        setErr('Select, type or copy text first, then click an action.')
        return
      }
    }
    if (!source) {
      setErr('Select, type or copy text first, then click an action.')
      return
    }
    await sendPrompt(act.prompt(source), false)
  }

  const ask = () => sendPrompt(taken.text && text.trim() ? `${text.trim()}\n\n${taken.text}` : text, !taken.text)
  const putBack = async () => {
    if (!answer) return
    hide()
    const r = await post('/api/anywhere/paste', { text: answer }).catch((e) => ({ ok: false, error: String(e.message || e) }))
    if (!r.ok) {
      navigator.clipboard.writeText(answer).catch(() => {})
      for (const cmd of ['show', 'set_focus']) await tauri(cmd, { label: 'quick' })
      setErr(`${r.error || 'The answer could not be pasted.'} It is on the clipboard: press Ctrl+V where you want it.`)
    }
  }

  const mic = () => post('/api/listen', {}).then(() => set({ listenUntil: Date.now() + 12000 })).catch((e) => setErr(String(e.message || e)))
  const stop = () => { set({ listenUntil: 0 }); post('/api/stop', {}).catch(() => {}) }
  const last = msgs.slice(-4)
  const answer = [...msgs].reverse().find((m) => m.type === 'reply' && (!taken.text || m.t >= since.current))?.text
  const status = needSignin ? 'Sign in needed' : !connected ? 'Connecting…' : halted ? 'Emergency stop is on' : listening ? 'Listening…' : busy ? 'Thinking…' : talking ? 'Speaking…' : 'Alt+Space'

  return (
    <div className="h-dvh flex flex-col bg-[var(--surface-solid)] text-[var(--text-1)] border border-[var(--border-1)] overflow-hidden">
      <header className="drag shrink-0 h-12 pl-3.5 pr-2 flex items-center gap-2 border-b border-[var(--border-1)] bg-[var(--surface-1)] select-none">
        <Logo size={20} />
        <span className="text-[13.5px] font-semibold tracking-tight">FULATO Quick</span>
        <span role="status" className="stg-badge !text-[10.5px] !py-0.5 truncate max-w-[140px]">{status}</span>
        <div className="flex-1" />
        {answer && (
          <>
            {taken.can_paste ? (
              <button type="button" disabled={busy} className="no-drag btn btn-primary !h-7 !px-2.5 text-[11px] shrink-0 max-w-[170px]" title="Put the answer where the cursor or the selected text is" onClick={putBack}>
                <ClipboardPaste size={12} className="shrink-0" /><span className="truncate">Paste in {taken.app || 'the app'}</span>
              </button>
            ) : (
              <button type="button" className="no-drag btn btn-primary !h-7 !px-2.5 text-[11px] shrink-0" title="Copy answer and return to your app" onClick={() => { navigator.clipboard.writeText(answer); hide() }}>
                <Check size={12} />Copy &amp; Hide
              </button>
            )}
            <button
              className="no-drag ws-icon"
              title={copied ? 'Copied' : 'Copy latest answer'}
              aria-label="Copy latest answer"
              onClick={() => { navigator.clipboard.writeText(answer); setCopied(true); setTimeout(() => setCopied(false), 1500) }}
            >
              <Copy size={14} />
            </button>
          </>
        )}
        <button className="no-drag ws-icon" title="Open FULATO" aria-label="Open FULATO" onClick={openMain}><Maximize2 size={14} /></button>
        <button className="no-drag ws-icon" title="Hide (Esc)" aria-label="Hide" onClick={hide}><X size={15} /></button>
      </header>

      {!needSignin && (
        <div className="shrink-0 flex flex-wrap items-center gap-1 px-3 py-2 border-b border-[var(--border-1)] bg-[var(--surface-solid)]">
          {TEXT_ACTIONS.map((a) => {
            const Icon = a.icon
            return (
              <button
                key={a.id}
                type="button"
                disabled={!connected || busy}
                onClick={() => runTextAction(a)}
                className="shrink-0 inline-flex items-center gap-1 px-[7px] py-1.5 rounded-lg text-[11.5px] font-medium bg-[var(--surface-2)] hover:bg-[#2f7cf6]/12 hover:border-[#2f7cf6]/40 text-[var(--text-2)] hover:text-[#2f7cf6] border border-[var(--border-1)] transition-colors disabled:opacity-45"
                title={`${a.label} the selected text, or the text in the box or on the clipboard`}
              >
                <Icon size={12} strokeWidth={1.9} />
                <span>{a.label}</span>
              </button>
            )
          })}
        </div>
      )}

      {!needSignin && taken.text && (
        <div className="shrink-0 flex items-start gap-2 px-3.5 py-2 border-b border-[var(--border-1)] bg-[var(--surface-1)] text-[12px]">
          <p dir="auto" className="bn flex-1 min-w-0 line-clamp-2 text-[var(--text-2)]"><b className="font-semibold text-[var(--text-1)]">Selected{taken.app ? ` in ${taken.app}` : ''}:</b> {taken.text}</p>
          <button type="button" className="ws-icon !w-6 !h-6" aria-label="Do not use the selected text" title="Do not use the selected text" onClick={() => setTaken({ ...taken, text: '' })}><X size={12} /></button>
        </div>
      )}
      {taken.admin_app && <p className="shrink-0 px-3.5 py-2 text-[12px] text-[var(--text-3)] border-b border-[var(--border-1)]">That program runs as administrator, so Windows keeps its text from FULATO.</p>}

      <div className="flex-1 min-h-0 overflow-y-auto scroll-thin px-3.5 py-3 space-y-2.5 text-[13.5px] leading-relaxed">
        {needSignin ? (
          <div className="text-center py-8 space-y-3">
            <p className="text-[var(--text-2)]">Sign in to FULATO first.</p>
            <button className="ws-btn" onClick={openMain}>Open FULATO</button>
          </div>
        ) : !last.length && !partial ? (
          <p className="text-center text-[var(--text-3)] py-8 text-[12.5px]">
            Ask anything, or pick an action above. Select text in any app before you press Alt+Space and FULATO works on it.
          </p>
        ) : (
          last.map((m, i) =>
            m.type === 'user' ? (
              <p key={i} dir="auto" className="bn w-fit max-w-[88%] ml-auto rounded-2xl rounded-br-md px-3 py-1.5 bg-[var(--surface-2)] border border-[var(--border-1)] whitespace-pre-wrap break-words">
                {m.text}
              </p>
            ) : (
              <p key={i} dir="auto" className="bn whitespace-pre-wrap break-words select-text">
                {m.text}
              </p>
            ),
          )
        )}
        {partial && <p dir="auto" className="bn whitespace-pre-wrap break-words">{partial}</p>}
        {busy && !partial && <p className="text-[var(--text-3)] flex items-center gap-2"><Loader2 size={13} className="animate-spin" />Thinking…</p>}
        {err && <p role="alert" className="text-rose-500 text-[12.5px]">{err}</p>}
        <div ref={end} />
      </div>

      {!needSignin && (
        <form className="shrink-0 flex items-end gap-1.5 p-2.5 border-t border-[var(--border-1)]" onSubmit={(e) => { e.preventDefault(); ask() }}>
          <textarea
            ref={box}
            value={text}
            onChange={(e) => setText(e.target.value)}
            dir="auto"
            rows={1}
            aria-label="Message"
            placeholder={taken.text ? 'What should I do with the selected text?' : 'Ask FULATO or paste text…'}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); ask() } }}
            className="bn studio-input flex-1 min-w-0 min-h-10 max-h-28 px-3 py-2 text-[14px] !leading-[22px] resize-none [field-sizing:content]"
          />
          <button
            type="button"
            className={`ws-icon !w-10 !h-10 ${listening ? 'text-emerald-500' : ''}`}
            aria-label={listening || talking ? 'Stop' : 'Speak'}
            title={listening || talking ? 'Stop' : 'Speak'}
            onClick={listening || talking ? stop : mic}
          >
            {listening || talking ? <Square size={15} /> : <Mic size={16} />}
          </button>
          <button
            className="studio-primary-btn w-10 h-10 rounded-xl grid place-items-center disabled:opacity-50"
            aria-label="Send"
            disabled={!connected || busy || !text.trim()}
          >
            <Send size={15} />
          </button>
        </form>
      )}
    </div>
  )
}
