/** Pictures in the chat: a tap opens one large, where it can be saved or shared. */
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { Download, Share2, X } from 'lucide-react'
import { toast } from './api'
import { savePicture, sharePicture } from './saver'

const toBlob = async (u: string) => {  // not fetch(): the page's security rules may not allow data addresses there
  const m = u.match(/^data:([^;,]+);base64,(.*)$/s)
  if (!m) return (await fetch(u)).blob()
  const s = atob(m[2]), d = new Uint8Array(s.length)
  for (let i = 0; i < s.length; i++) d[i] = s.charCodeAt(i)
  return new Blob([d], { type: m[1] })
}

export default function ChatPictures({ list, made }: { list: string[]; made?: boolean }) {
  const [open, setOpen] = useState(-1)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (open < 0) return
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setOpen(-1) } }
    window.addEventListener('keydown', key, true)
    return () => window.removeEventListener('keydown', key, true)
  }, [open])
  const act = async (share: boolean) => {
    if (busy) return
    setBusy(true)
    try {
      const b = await toBlob(list[open]), ext = b.type === 'image/jpeg' ? 'jpg' : b.type === 'image/webp' ? 'webp' : 'png'
      const name = `FULATO ${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.${ext}`
      if (share) await sharePicture(b, name); else toast(await savePicture(b, name))
    } catch (e: any) { toast(String(e?.message || e), false) } finally { setBusy(false) }
  }
  return (
    <>
      <div className="flex gap-2 mb-2 flex-wrap">
        {list.map((t, j) => (
          <button key={j} type="button" onClick={() => setOpen(j)} aria-label="Open picture" className={`block rounded-xl overflow-hidden border border-white/10 ${made ? 'chat-checker' : ''}`}>
            <img src={t} alt="" className={`${made ? 'max-h-64' : 'max-h-40'} max-w-full object-contain`} />
          </button>
        ))}
      </div>
      {open >= 0 && list[open] && createPortal(
        <div className="fixed inset-0 z-[400] bg-black/90 flex flex-col" role="dialog" aria-modal="true" aria-label="Picture" style={{ paddingTop: 'env(safe-area-inset-top)', paddingBottom: 'env(safe-area-inset-bottom)' }}>
          <div className="flex justify-end p-2"><button type="button" autoFocus className="w-11 h-11 grid place-items-center rounded-full" style={{ color: '#fff' }} onClick={() => setOpen(-1)} aria-label="Close picture"><X size={22} /></button></div>
          <div className="flex-1 min-h-0 grid place-items-center px-3" onClick={() => setOpen(-1)}><img src={list[open]} alt="" className={`max-w-full max-h-full object-contain rounded-lg ${made ? 'chat-checker' : ''}`} onClick={(e) => e.stopPropagation()} /></div>
          <div className="flex justify-center gap-3 p-4">
            {([['Save', Download, false], ['Share', Share2, true]] as const).map(([l, Ic, s]) => (
              <button key={l} type="button" disabled={busy} onClick={() => act(s)} className="h-11 px-5 rounded-full flex items-center gap-2 text-[14px] font-medium" style={{ color: '#fff', background: s ? 'rgba(255,255,255,.14)' : '#2563eb', opacity: busy ? 0.6 : 1 }}><Ic size={17} />{l}</button>))}
          </div>
        </div>, document.body)}
    </>
  )
}
