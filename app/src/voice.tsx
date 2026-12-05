import { useRef, useState } from 'react'
import { Loader2, Mic, Square, Volume2 } from 'lucide-react'
import { api, post, toast } from './api'

/** Speak to type: records from the browser microphone and turns it into text (nothing is sent or done). */
export function MicButton({ onText, className = 'ws-icon', size = 15 }: { onText: (t: string) => void; className?: string; size?: number }) {
  const [rec, setRec] = useState<MediaRecorder | null>(null)
  const [busy, setBusy] = useState(false)
  const toggle = async () => {
    if (rec) { rec.stop(); return }
    let stream: MediaStream
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }) }
    catch { return toast('The microphone is not available here. Allow microphone access and try again.', false) }
    const r = new MediaRecorder(stream)
    const chunks: Blob[] = []
    r.ondataavailable = (e) => chunks.push(e.data)
    r.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop())
      setRec(null); setBusy(true)
      const type = r.mimeType || 'audio/webm'
      const fd = new FormData()
      fd.append('file', new Blob(chunks, { type }), 'voice.' + (type.includes('mp4') ? 'mp4' : type.includes('ogg') ? 'ogg' : 'webm'))
      try {
        const res = await api('/api/transcribe', { method: 'POST', body: fd })
        if (res.text) onText(res.text)
        else toast(res.error || 'I did not catch that. Try again a little closer to the mic.', false)
      } catch (e: any) { toast(String(e.message || e), false) } finally { setBusy(false) }
    }
    r.start(); setRec(r)
  }
  return (
    <button type="button" className={`${className} ${rec ? '!bg-rose-500/25 !text-rose-100' : ''}`} onClick={toggle} disabled={busy}
      title={rec ? 'Stop: your words go into the box' : 'Speak to type'} aria-label={rec ? 'Stop recording' : 'Speak to type'}>
      {busy ? <Loader2 size={size} className="animate-spin" /> : rec ? <Square size={size - 2} /> : <Mic size={size} />}
    </button>
  )
}

/** Text for listening: code, links and markdown marks left out. */
export const speakable = (t: string) => t.replace(/```[\s\S]*?```/g, ' (code) ').replace(/https?:\/\/\S+/g, ' ')
  .replace(/[*#`>|_]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 1500)

let playing: HTMLAudioElement | null = null

/** Read aloud with the assistant's own voice (rendered on the PC, played here). Click again to stop. */
export function SpeakButton({ text, className = 'ws-chip' }: { text: string; className?: string }) {
  const [state, setState] = useState<'' | 'loading' | 'playing'>('')
  const me = useRef<HTMLAudioElement | null>(null)
  const go = async () => {
    if (state === 'playing' && me.current) { me.current.pause(); setState(''); return }
    if (state) return
    playing?.pause()
    setState('loading')
    try {
      const r = await post('/api/ws/speak', { text: speakable(text) })
      if (!r.audio) throw new Error('The voice is not available right now.')
      const a = new Audio('data:audio/wav;base64,' + r.audio)
      me.current = playing = a
      a.onended = a.onpause = () => setState('')
      await a.play(); setState('playing')
    } catch (e: any) { setState(''); toast(String(e.message || e), false) }
  }
  return (
    <button className={className} onClick={go} title={state === 'playing' ? 'Stop reading' : 'Read aloud'}>
      {state === 'loading' ? <Loader2 size={12} className="animate-spin" /> : state === 'playing' ? <Square size={11} /> : <Volume2 size={12} />}
      {state === 'playing' ? 'Stop' : 'Listen'}
    </button>
  )
}
