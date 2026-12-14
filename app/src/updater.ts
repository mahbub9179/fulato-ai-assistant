/** Shared GitHub Releases update checker for Windows PC and Android standalone mode. */
import { api, isNative, isStandaloneConn, post, useStore } from './api'

export const APP_VERSION = '1.2.10'
const REPO = 'mahbub9179/fulato-ai-assistant'
const LATEST_URL = `https://api.github.com/repos/${REPO}/releases/latest`

export type UpdateInfo = {
  current_version: string
  latest_version: string
  update_available: boolean
  release_url: string
  notes: string
  windows_url: string
  android_url: string
  error?: string
  apply?: { running: boolean; step: string; done: boolean; error: string }
}

function parseVer(v: string): number[] {
  return (v.match(/\d+/g) || ['0', '0', '0']).slice(0, 3).map((n) => parseInt(n, 10))
}

export function isNewerVersion(latest: string, current = APP_VERSION): boolean {
  const a = parseVer(latest)
  const b = parseVer(current)
  for (let i = 0; i < 3; i++) {
    if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) > (b[i] || 0)
  }
  return false
}

async function checkDirectGitHub(): Promise<UpdateInfo> {
  const base: UpdateInfo = {
    current_version: APP_VERSION,
    latest_version: APP_VERSION,
    update_available: false,
    release_url: `https://github.com/${REPO}/releases/latest`,
    notes: '',
    windows_url: '',
    android_url: '',
  }
  try {
    const r = await fetch(LATEST_URL, { headers: { Accept: 'application/vnd.github+json' } })
    if (!r.ok) return base
    const rel = await r.json()
    const tag = String(rel.tag_name || '').replace(/^[vV]/, '')
    const assets: any[] = Array.isArray(rel.assets) ? rel.assets : []
    const win = assets.find((a) => a?.name === 'FULATO.exe')?.browser_download_url || ''
    const apk = assets.find((a) => a?.name === 'FULATO.apk')?.browser_download_url || ''
    return {
      ...base,
      latest_version: tag || APP_VERSION,
      update_available: !!tag && isNewerVersion(tag, APP_VERSION),
      release_url: String(rel.html_url || base.release_url),
      notes: String(rel.body || '').slice(0, 500),
      windows_url: typeof win === 'string' && win.startsWith('https://') ? win : '',
      android_url: typeof apk === 'string' && apk.startsWith('https://') ? apk : '',
    }
  } catch {
    return base
  }
}

export async function checkAppUpdate(force = false): Promise<UpdateInfo> {
  const conn = useStore.getState().conn
  if (!conn || isStandaloneConn(conn) || isNative) {
    return checkDirectGitHub()
  }
  try {
    return await api<UpdateInfo>(`/api/update/check${force ? '?force=1' : ''}`)
  } catch {
    return checkDirectGitHub()
  }
}

export async function applyPcUpdate(): Promise<UpdateInfo> {
  return post('/api/update/apply', {})
}
