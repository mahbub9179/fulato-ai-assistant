/** Online admin and the settings it changes for every FULATO app (Supabase).
 *  This file only asks: who may do what is decided in the database (supabase/online_admin.sql). */
import { CLOUD_AUTH_KEY, CLOUD_AUTH_URL, type CloudSession, sessionFrom } from './cloudAuth'

export type OnlineSettings = { announcement: string; tagline: string; headline: string; subline: string; video_studio: boolean }
export type OnlineUser = {
  id: string; email: string; first: string; last: string; created: string; last_sign_in: string | null
  confirmed: boolean; disabled: boolean; admin: boolean
}
export type OnlineDash = {
  users: number; new_week: number; active_week: number; disabled: number
  log: { at: string; action: string; detail: Record<string, unknown> }[]
}
export type Enrolment = { id: string; secret: string; uri: string }

async function call<T>(path: string, token: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  try {
    r = await fetch(CLOUD_AUTH_URL + path, {
      method,
      headers: {
        apikey: CLOUD_AUTH_KEY,
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error('No internet connection. Try again.')
  }
  const j = await r.json().catch(() => null)
  if (/invalid totp/i.test(String(j?.msg || j?.message))) throw new Error('That code is not right. Type the newest one.')
  if (!r.ok) throw new Error(String(j?.msg || j?.message || j?.error_description || 'That did not work. Try again.'))
  return j as T
}

/** Public: read by every app, signed in or not. Null when it can't be read. */
export async function onlineSettings(): Promise<OnlineSettings | null> {
  try {
    const rows = await call<OnlineSettings[]>('/rest/v1/app_settings?select=announcement,tagline,headline,subline,video_studio', '')
    return rows?.[0] || null
  } catch { return null }
}

const rpc = <T>(token: string, name: string, args: object = {}) => call<T>(`/rest/v1/rpc/${name}`, token, 'POST', args)
export const adminStatus = (t: string) => rpc<{ admin: boolean; code_ok: boolean }>(t, 'online_admin_status')
export const adminDash = (t: string) => rpc<OnlineDash>(t, 'online_admin_dashboard')
export const adminUsers = (t: string, search: string, offset: number) =>
  rpc<OnlineUser[]>(t, 'online_admin_users', { p_search: search, p_offset: offset })
export const adminSetDisabled = (t: string, user: string, disabled: boolean) =>
  rpc<null>(t, 'online_admin_set_disabled', { p_user: user, p_disabled: disabled })
export const adminSave = (t: string, s: OnlineSettings) => rpc<OnlineSettings>(t, 'online_admin_save', { p: s })

type Factor = { id: string; factor_type: string; status: string }
const factors = async (t: string) =>
  ((await call<{ factors?: Factor[] }>('/auth/v1/user', t)).factors || []).filter((f) => f.factor_type === 'totp')

/** The id of the authenticator that is already set up, or '' when there is none yet. */
export const authenticator = async (t: string) => (await factors(t)).find((f) => f.status === 'verified')?.id || ''

export async function startEnrolment(t: string): Promise<Enrolment> {
  for (const f of await factors(t)) if (f.status !== 'verified') await call(`/auth/v1/factors/${f.id}`, t, 'DELETE')  // an unfinished try
  const r = await call<{ id: string; totp: { secret: string; uri: string } }>('/auth/v1/factors', t, 'POST',
    { factor_type: 'totp', friendly_name: 'FULATO admin', issuer: 'FULATO' })
  return { id: r.id, secret: r.totp.secret, uri: r.totp.uri }
}

/** A correct code gives a stronger session, the only kind the database accepts for admin work. */
export async function verifyCode(t: string, factor: string, code: string): Promise<CloudSession> {
  const c = await call<{ id: string }>(`/auth/v1/factors/${factor}/challenge`, t, 'POST', {})
  return sessionFrom(await call(`/auth/v1/factors/${factor}/verify`, t, 'POST', { challenge_id: c.id, code }))
}
