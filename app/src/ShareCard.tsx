import { motion } from 'framer-motion'
import { Check, Copy, Download, Share2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { isNative, toast } from './api'
import { drawCard, LOOKS, SHAPES, type Look, type Shape } from './cardPicture'
import { savePicture, sharePicture } from './saver'
import { useShareCard } from './shareCardStore'

const kept = (k: string) => { try { return localStorage.getItem('fulato.card.' + k) } catch { return null } }
const keep = (k: string, v: string) => { try { localStorage.setItem('fulato.card.' + k, v) } catch {} }

/** An answer as a picture: choose the look and the shape, change the words, then share or save. */
export default function ShareCard() {
  const { text: answer, question } = useShareCard()
  const [text, setText] = useState(answer)
  const [look, setLook] = useState<Look>(() => LOOKS.find((l) => l.id === kept('look')) || LOOKS[0])
  const [shape, setShape] = useState<Shape>(() => SHAPES.find((s) => s.id === kept('shape')) || SHAPES[0])
  const [ask, setAsk] = useState(!!question && question.length < 160)
  const [sign, setSign] = useState(kept('sign') !== '0')
  const [fits, setFits] = useState(true)
  const [busy, setBusy] = useState(false)
  const canvas = useRef<HTMLCanvasElement>(null)
  const close = () => useShareCard.setState({ text: '', question: '' })
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }
    addEventListener('keydown', esc)
    return () => removeEventListener('keydown', esc)
  }, [])
  useEffect(() => {
    let on = true
    const draw = () => { if (on && canvas.current) setFits(drawCard(canvas.current, { text, question: ask ? question : '', look, shape, sign })) }
    draw()
    document.fonts?.ready.then(draw)
    return () => { on = false }
  }, [text, question, ask, look, shape, sign])

  const run = async (what: (b: Blob, name: string) => Promise<unknown>) => {
    setBusy(true)
    try {
      const b = await new Promise<Blob>((ok, no) => canvas.current!.toBlob((x) => (x ? ok(x) : no(new Error('The picture could not be made.'))), 'image/png'))
      const said = await what(b, `fulato-${new Date().toISOString().slice(0, 19).replace(/[T:]/g, '-')}.png`)
      if (typeof said === 'string') toast(said)
    } catch (e: any) { toast(String(e?.message || e), false) } finally { setBusy(false) }
  }
  const copy = (b: Blob) => navigator.clipboard.write([new ClipboardItem({ 'image/png': b })]).then(() => 'Picture copied')

  return (
    <div data-ws-modal className="fixed inset-0 z-[60] grid place-items-end sm:place-items-center bg-black/50 sm:p-4" onClick={(e) => { if (e.target === e.currentTarget) close() }}>
      <motion.div role="dialog" aria-modal="true" aria-label="Share as a picture" initial={{ y: 20, opacity: 0 }} animate={{ y: 0, opacity: 1 }}
        className="w-full sm:max-w-[820px] max-h-[94dvh] flex flex-col rounded-t-2xl sm:rounded-2xl bg-[var(--surface-solid)] text-[var(--text-1)] border border-[var(--border-1)] shadow-2xl">
        <div className="flex items-center gap-3 pl-4 pr-3 py-3">
          <h2 className="flex-1 text-[15px] font-semibold">Share as a picture</h2>
          <button type="button" className="ws-icon" aria-label="Close" onClick={close}><X size={16} /></button>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto scroll-thin px-4 pb-3 flex flex-col gap-4 sm:grid sm:grid-cols-[minmax(0,1fr)_300px]">
          <div className="shrink-0 flex items-center justify-center">
            <canvas ref={canvas} role="img" aria-label="The picture" className="max-w-full max-h-[44dvh] sm:max-h-[66dvh] w-auto rounded-lg shadow-lg" />
          </div>
          <div className="space-y-4 text-[13px]">
            <div role="radiogroup" aria-label="Look" className="flex gap-2.5">
              {LOOKS.map((l) => (
                <button key={l.id} type="button" role="radio" aria-checked={look.id === l.id} aria-label={l.name} title={l.name} onClick={() => { setLook(l); keep('look', l.id) }}
                  className={`h-10 w-10 rounded-full grid place-items-center border-2 ${look.id === l.id ? 'border-[var(--accent)]' : 'border-[var(--border-1)]'}`} style={{ background: `linear-gradient(160deg, ${l.back[0]}, ${l.back[1]})`, color: l.ink }}>
                  {look.id === l.id && <Check size={15} />}
                </button>
              ))}
            </div>
            <div role="radiogroup" aria-label="Shape" className="grid grid-cols-3 gap-1 p-1 rounded-xl border border-[var(--border-1)]">
              {SHAPES.map((s) => (
                <button key={s.id} type="button" role="radio" aria-checked={shape.id === s.id} onClick={() => { setShape(s); keep('shape', s.id) }}
                  className={`h-9 rounded-lg ${shape.id === s.id ? 'bg-[var(--accent)] text-white font-medium' : 'text-[var(--text-2)]'}`}>{s.name}</button>
              ))}
            </div>
            <label className="block space-y-1.5">
              <span className="text-[var(--text-2)]">Text</span>
              <textarea dir="auto" className="field bn w-full !text-[13px] min-h-[110px]" rows={5} value={text} onChange={(e) => setText(e.target.value)} />
              {!fits && <span role="status" className="block text-[12px] text-amber-600 dark:text-amber-300">Too long for one picture: the end is cut. Keep the part you want to show.</span>}
            </label>
            {question && <label className="flex items-center gap-2.5 min-h-8"><input type="checkbox" className="h-4 w-4 accent-[var(--accent)]" checked={ask} onChange={(e) => setAsk(e.target.checked)} />Show my question</label>}
            <label className="flex items-center gap-2.5 min-h-8"><input type="checkbox" className="h-4 w-4 accent-[var(--accent)]" checked={sign} onChange={(e) => { setSign(e.target.checked); keep('sign', e.target.checked ? '1' : '0') }} />FULATO at the bottom</label>
          </div>
        </div>
        <div className="flex gap-2 p-3 border-t border-[var(--border-1)] pb-[max(12px,env(safe-area-inset-bottom))]">
          {isNative || (typeof navigator.canShare === 'function' && navigator.maxTouchPoints > 0)
            ? <button type="button" className="btn flex-1 !h-11" disabled={busy} onClick={() => run(savePicture)}><Download size={15} />Save</button>
            : <button type="button" className="btn flex-1 !h-11" disabled={busy} onClick={() => run(copy)}><Copy size={15} />Copy</button>}
          {isNative || (typeof navigator.canShare === 'function' && navigator.maxTouchPoints > 0)
            ? <button type="button" className="btn btn-primary flex-1 !h-11" disabled={busy} onClick={() => run(sharePicture)}><Share2 size={15} />Share</button>
            : <button type="button" className="btn btn-primary flex-1 !h-11" disabled={busy} onClick={() => run(savePicture)}><Download size={15} />Download</button>}
        </div>
      </motion.div>
    </div>
  )
}
