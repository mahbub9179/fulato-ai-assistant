/** FULATO Cloud Auth client (Supabase Auth + noreply@fulato.com via Resend).
 *  Uses only the public client URL and publishable key (never any secret/service_role key).
 */
export const CLOUD_AUTH_URL = 'https://mqmqhfmmpxrzdcaruhor.supabase.co'
export const CLOUD_AUTH_KEY = 'sb_publishable_Y0ARvZnNtVYtyma42_Zryw_g4zNeLQU'
export const CLOUD_REDIRECT_URL = 'https://fulato.com/account.html'

export type CloudUser = {
  id: string
  first: string
  last: string
  email: string
  role: 'user'
}

export type CloudSession = {
  access_token: string
  refresh_token: string
  expires_at: number
  user: CloudUser
}

function headers(token?: string): Record<string, string> {
  const h: Record<string, string> = {
    apikey: CLOUD_AUTH_KEY,
    'Content-Type': 'application/json',
  }
  if (token) h.Authorization = `Bearer ${token}`
  return h
}

function mapUser(raw: any): CloudUser {
  const meta = raw?.user_metadata || {}
  const email = String(raw?.email || '')
  const fallbackFirst = email.split('@')[0] || 'User'
  return {
    id: String(raw?.id || ''),
    first: String(meta.first || meta.first_name || fallbackFirst).trim(),
    last: String(meta.last || meta.last_name || '').trim(),
    email,
    role: 'user',
  }
}

function parseError(j: any, fallback: string): string {
  const msg = String(j?.msg || j?.error_description || j?.error || j?.message || '').trim()
  if (!msg) return fallback
  if (/invalid login credentials/i.test(msg)) return 'Incorrect email or password.'
  if (/email not confirmed/i.test(msg)) return 'Please confirm your email first — check your inbox for the link from noreply@fulato.com.'
  if (/already registered/i.test(msg)) return 'An account with this email already exists. Tap Sign in below.'
  return msg
}

export function sessionFrom(j: any): CloudSession {
  return {
    access_token: String(j.access_token),
    refresh_token: String(j.refresh_token || ''),
    expires_at: Math.floor(Date.now() / 1000) + Number(j.expires_in || 3600) - 60,
    user: mapUser(j.user),
  }
}

export async function cloudSignUp(first: string, last: string, email: string, password: string): Promise<{ session: CloudSession | null; needsConfirm: boolean }> {
  const r = await fetch(`${CLOUD_AUTH_URL}/auth/v1/signup?redirect_to=${encodeURIComponent(CLOUD_REDIRECT_URL)}`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({
      email: email.trim().toLowerCase(),
      password,
      data: { first: first.trim(), last: last.trim() },
    }),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(parseError(j, 'Could not create account.'))
  if (j.access_token && j.user) {
    const expiresIn = Number(j.expires_in || 3600)
    return {
      needsConfirm: false,
      session: {
        access_token: String(j.access_token),
        refresh_token: String(j.refresh_token || ''),
        expires_at: Math.floor(Date.now() / 1000) + expiresIn - 60,
        user: mapUser(j.user),
      },
    }
  }
  return { needsConfirm: true, session: null }
}

export async function cloudSignIn(email: string, password: string): Promise<CloudSession> {
  const r = await fetch(`${CLOUD_AUTH_URL}/auth/v1/token?grant_type=password`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok || !j.access_token || !j.user) {
    throw new Error(parseError(j, 'Incorrect email or password.'))
  }
  const expiresIn = Number(j.expires_in || 3600)
  return {
    access_token: String(j.access_token),
    refresh_token: String(j.refresh_token || ''),
    expires_at: Math.floor(Date.now() / 1000) + expiresIn - 60,
    user: mapUser(j.user),
  }
}

export async function cloudRefresh(refreshToken: string): Promise<CloudSession | null> {
  if (!refreshToken) return null
  try {
    const r = await fetch(`${CLOUD_AUTH_URL}/auth/v1/token?grant_type=refresh_token`, {
      method: 'POST',
      headers: headers(),
      body: JSON.stringify({ refresh_token: refreshToken }),
    })
    const j = await r.json().catch(() => ({}))
    if (!r.ok || !j.access_token || !j.user) return null
    const expiresIn = Number(j.expires_in || 3600)
    return {
      access_token: String(j.access_token),
      refresh_token: String(j.refresh_token || refreshToken),
      expires_at: Math.floor(Date.now() / 1000) + expiresIn - 60,
      user: mapUser(j.user),
    }
  } catch {
    return null
  }
}

export async function cloudResetPassword(email: string): Promise<void> {
  const clean = email.trim().toLowerCase()
  if (!clean || !clean.includes('@')) throw new Error('Enter your email address first.')
  const r = await fetch(`${CLOUD_AUTH_URL}/auth/v1/recover?redirect_to=${encodeURIComponent(CLOUD_REDIRECT_URL)}`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ email: clean }),
  })
  if (!r.ok) {
    const j = await r.json().catch(() => ({}))
    throw new Error(parseError(j, 'Could not send reset email right now.'))
  }
}

export async function cloudUpdateProfile(accessToken: string, first: string, last: string): Promise<CloudUser | null> {
  const r = await fetch(`${CLOUD_AUTH_URL}/auth/v1/user`, {
    method: 'PUT',
    headers: headers(accessToken),
    body: JSON.stringify({ data: { first: first.trim(), last: last.trim() } }),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(parseError(j, 'Could not update profile.'))
  return mapUser(j)
}

export async function cloudSignOut(accessToken: string): Promise<void> {
  if (!accessToken) return
  try {
    await fetch(`${CLOUD_AUTH_URL}/auth/v1/logout`, { method: 'POST', headers: headers(accessToken) })
  } catch {}
}

export function cloudGoogleAuthUrl(redirectTo = 'https://fulato.com/account.html'): string {
  return `${CLOUD_AUTH_URL}/auth/v1/authorize?provider=google&redirect_to=${encodeURIComponent(redirectTo)}`
}

const GOOGLE_PLUGIN_SCOPES: Record<string, string> = {
  google_suite: 'https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.compose https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/drive.readonly',
  gmail: 'https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.compose',
  google_calendar: 'https://www.googleapis.com/auth/calendar.events',
  google_drive: 'https://www.googleapis.com/auth/drive.readonly',
}

export function cloudGooglePluginAuthUrl(target: string, origin: string): string {
  const scopes = GOOGLE_PLUGIN_SCOPES[target] || GOOGLE_PLUGIN_SCOPES.google_suite
  const redirectTo = `${origin.replace(/\/+$/, '')}/?plugin_oauth=${encodeURIComponent(target)}`
  const qs = new URLSearchParams({
    provider: 'google',
    scopes,
    redirect_to: redirectTo,
    access_type: 'offline',
    prompt: 'consent',
  })
  return `${CLOUD_AUTH_URL}/auth/v1/authorize?${qs.toString()}`
}
