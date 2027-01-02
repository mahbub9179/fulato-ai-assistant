/** The phone on its own and the PC keep the same chats and memory. The phone remembers the PC it was paired and signed in
 *  with, and when that PC answers on the home network (pinned TLS), each brings the other up to date. No cloud in between. */
import { Conn, getSession, isNative, isStandaloneConn, syncTlsPin, useStore } from './api'
import { pcParts, takeFromPc } from './standalone'

type Link = { base: string; token: string; fingerprint?: string; session: string; name: string; owner: string; on: boolean; last: number }
const KEY = 'fulato.pc_link.v1'

export function pcLink(): Link | null {
  try { const l = JSON.parse(localStorage.getItem(KEY) || 'null'); return l?.base && l?.session ? l : null } catch { return null }
}
const save = (l: Link | null) => {
  if (l) localStorage.setItem(KEY, JSON.stringify(l)); else localStorage.removeItem(KEY)
  window.dispatchEvent(new Event('fulato:pc-link'))
}
export const forgetPc = () => save(null)
export const setPcSync = (on: boolean) => { const l = pcLink(); if (l) { save({ ...l, on }); if (on) syncWithPc(true).catch(() => {}) } }

/** Called while the phone is connected to the PC and signed in: this is the PC and the account to stay in step with. */
export async function rememberPc(): Promise<void> {
  const { conn, user } = useStore.getState()
  if (!isNative || !conn || isStandaloneConn(conn) || !user || !getSession() || !conn.token.startsWith('dev_')) return
  const { owner } = await pcParts()
  const old = pcLink()
  const same = old?.base === conn.base && old.owner === owner
  save({ base: conn.base, token: conn.token, fingerprint: conn.fingerprint, session: getSession(), name: user.first || user.email, owner, on: same ? old!.on : true, last: same ? old!.last : 0 })
}

let running: Promise<boolean> | null = null
/** True when both are the same now. Quiet when the PC is off or the phone is away; told: say why it did not work. */
export function syncWithPc(told = false): Promise<boolean> {
  running ??= once(told).finally(() => { running = null })
  return running
}

async function once(told: boolean): Promise<boolean> {
  const l = pcLink()
  if (!l || (!l.on && !told)) return false
  const { owner, parts } = await pcParts()
  if (owner !== l.owner) { if (told) throw new Error('This PC belongs to another account on this phone.'); return false }  // another person's chats stay theirs
  let r: Response
  try {
    await syncTlsPin(l as Conn)
    r = await fetch(l.base + '/api/sync/device', { method: 'POST', body: JSON.stringify(parts), signal: AbortSignal.timeout(20000),
      headers: { 'Content-Type': 'application/json', 'X-Token': l.token, 'X-Session': l.session } })
  } catch { if (told) throw new Error('The PC does not answer. Is it on, with FULATO open, and on the same Wi-Fi?'); return false }
  if (!r.ok) { if (told) throw new Error(r.status === 401 ? 'The PC asks you to sign in again. Connect to it once.' : 'The PC could not do that. Update FULATO on the PC.'); return false }
  await takeFromPc(parts, await r.json())
  const now = pcLink()
  if (now) save({ ...now, last: Date.now() })
  window.dispatchEvent(new Event('fulato:chats-changed'))
  window.dispatchEvent(new Event('fulato:memory-changed'))
  return true
}

/** When the app opens or comes back, a while after every change, and every few minutes. */
export function keepInStep(): () => void {
  if (!isNative) return () => {}
  let soon = 0
  const go = () => { if (document.visibilityState === 'visible') syncWithPc().catch(() => {}) }
  const later = () => { clearTimeout(soon); soon = window.setTimeout(go, 15000) }
  let size = useStore.getState().msgs.length
  const un = useStore.subscribe((s) => { if (s.msgs.length !== size) { size = s.msgs.length; later() } })
  const first = window.setTimeout(go, 2500), each = window.setInterval(go, 5 * 60000)
  document.addEventListener('visibilitychange', go)
  return () => { un(); clearTimeout(soon); clearTimeout(first); clearInterval(each); document.removeEventListener('visibilitychange', go) }
}
