import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { isNative, useStore } from './api'

const script = (html: string) => html.match(/assets\/index-[\w-]+\.js/)?.[0]

/** A page that stays open keeps running the old version after an update. Asks on every new connection and when the page
 *  comes back into view, and offers a refresh. It never refreshes by itself: somebody may be writing or cutting a video. */
export default function FreshPage() {
  const connected = useStore((s) => s.connected)
  const [old, setOld] = useState(false)
  useEffect(() => {
    const mine = script([...document.scripts].map((s) => s.src).join(' '))
    if (isNative || !mine || !connected) return
    const look = () => {
      if (document.hidden) return
      fetch('./index.html', { cache: 'no-cache' }).then((r) => (r.ok ? r.text() : '')).then((t) => { const now = script(t); if (now) setOld(now !== mine) }).catch(() => {})
    }
    look()
    document.addEventListener('visibilitychange', look)
    const t = setInterval(look, 60000)
    return () => { document.removeEventListener('visibilitychange', look); clearInterval(t) }
  }, [connected])
  if (!old) return null
  return <div role="status" className="fresh-page">
    <span>A new version is ready.</span>
    <button onClick={() => location.reload()}><RefreshCw size={14} />Refresh</button>
  </div>
}
