import { useEffect, useState } from 'react'

export function useMedia(query: string): boolean {
  const [ok, setOk] = useState(() => (typeof window !== 'undefined' ? window.matchMedia(query).matches : false))
  useEffect(() => {
    const mm = window.matchMedia(query)
    const on = () => setOk(mm.matches)
    on()
    mm.addEventListener('change', on)
    return () => mm.removeEventListener('change', on)
  }, [query])
  return ok
}
