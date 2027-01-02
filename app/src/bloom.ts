/** Bloom on the phone: the bridge to Android, files to and from the PC, and tasks the PC hands to the phone. */
import { Capacitor, registerPlugin } from '@capacitor/core'
import { api, fetchFile, isNative, isStandaloneConn, post, useStore } from './api'
import { b64 } from './saver'
import { getActiveStandalonePilotConfig } from './standalone'

type Start = { providerKind: string; apiKey: string; baseUrl: string; model: string; models?: string[]; wakeName: string }
export interface PilotOverlayBridge {
  start(opts: Start): Promise<{ running: boolean; overlay?: boolean; needsOverlayPermission?: boolean }>
  stop(): Promise<{ running: boolean }>
  status(): Promise<{ running: boolean; canDrawOverlays?: boolean }>
  /** What Bloom may do in other apps. available is false in the Play Store build. */
  reach(): Promise<{ available: boolean; hands: boolean; notes: boolean }>
  openReach(o: { what: string }): Promise<void>
  /** One request without speaking it. Resolves when it is done. */
  task(o: Start & { text: string }): Promise<{ text: string; needsOverlayPermission?: boolean }>
  keepOpen(o: { name: string; mime: string }): Promise<void>
  keepWrite(o: { data: string }): Promise<void>
  keepDone(): Promise<void>
  keepCancel(): Promise<void>
}
export const PilotOverlay = registerPlugin<PilotOverlayBridge>('PilotOverlay')

export const phoneStart = (model: string, wakeName: string): Start | null => {
  const c = getActiveStandalonePilotConfig(model)
  return c?.apiKey ? { providerKind: c.providerKind || '', apiKey: c.apiKey, baseUrl: c.baseUrl || '', model: c.model || '', models: c.models, wakeName } : null
}

/** A file from this phone to the PC. */
export const sendFile = (path: string, f: File): Promise<{ name: string }> =>
  api(path, { method: 'POST', body: f, headers: { 'X-File-Name': encodeURIComponent(f.name), 'Content-Type': 'application/octet-stream' } })

/** A file from the PC: into the phone's Downloads, or a normal download in a browser. */
export async function takeFile(path: string, name: string) {
  const b = await fetchFile(path)
  if (!isNative) {
    const u = URL.createObjectURL(b), a = document.createElement('a')
    a.href = u; a.download = name; document.body.appendChild(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(u), 30_000)
    return
  }
  const old = 'Saving files needs the newest FULATO app. Install the new FULATO.apk.'
  if (!Capacitor.isPluginAvailable('PilotOverlay')) throw new Error(old)
  await PilotOverlay.keepOpen({ name, mime: b.type || 'application/octet-stream' }).catch((e) => { throw new Error(/not implemented/i.test(String(e?.message)) ? old : String(e?.message || e)) })
  try {
    for (let i = 0; i < b.size; i += 2 ** 20) await PilotOverlay.keepWrite({ data: await b64(new Uint8Array(await b.slice(i, i + 2 ** 20).arrayBuffer())) })
    await PilotOverlay.keepDone()
  } catch (e) { await PilotOverlay.keepCancel().catch(() => {}); throw e }
}

/** Tasks that were spoken on the PC but belong on the phone. Returns what to call when it ends. */
export function doTasksFromPc(settings: () => { model: string; wake: string }) {
  if (!isNative) return () => {}
  const on = async (e: Event) => {
    const m = (e as CustomEvent).detail || {}
    if (m.phase !== 'phone_task' || !m.id || !m.task || isStandaloneConn(useStore.getState().conn)) return
    let text = ''
    try {
      const { model, wake } = settings(), start = phoneStart(model, wake)
      if (!start) text = 'The phone has no API key of its own. Add one on the phone under Settings, API Keys.'
      else {
        const r = await PilotOverlay.task({ ...start, text: String(m.task) })
        text = r.needsOverlayPermission ? 'The phone first needs the permission to show Bloom over other apps.' : r.text || 'Done.'
      }
    } catch (err: any) {
      text = /not implemented/i.test(String(err?.message)) ? 'The phone needs the newest FULATO app.' : `The phone could not do it: ${String(err?.message || err).slice(0, 200)}`
    }
    post('/api/pilot/phone-ack', { id: m.id, text }).catch(() => {})
  }
  window.addEventListener('fulato:pilot-event', on)
  return () => window.removeEventListener('fulato:pilot-event', on)
}
