/** Centralized Permission Manager for FULATO across Windows, Android, and Web.
 *  Tracks real platform permissions without looping OS dialogs or bypassing denials. */
import { create } from 'zustand'
import { desktop, isNative, isStandaloneConn, post, useStore, Wake } from './api'

export type PermissionStatus =
  | 'not_requested'
  | 'granted'
  | 'denied'
  | 'settings_required'
  | 'restricted'
  | 'not_supported'
  | 'unavailable'
  | 'error'

export type PlatformKind = 'windows' | 'android' | 'web'

export type PermissionRecord = {
  id: 'microphone' | 'notifications' | 'background_service' | 'default_assistant' | 'startup_login'
  platform: PlatformKind
  name: string
  purpose: string
  required: boolean
  status: PermissionStatus
  lastChecked: number
  settingsDestination: string
  dependentFeatures: string[]
  recoveryInstructions: string
}

export function detectPlatform(): PlatformKind {
  if (isNative) return 'android'
  if (desktop || /Windows/i.test(navigator.userAgent)) return 'windows'
  return 'web'
}

type PermStore = {
  platform: PlatformKind
  items: PermissionRecord[]
  checking: boolean
  refresh: () => Promise<PermissionRecord[]>
  requestMic: () => Promise<PermissionStatus>
  requestNotifications: () => Promise<PermissionStatus>
  openSettings: (target?: string) => Promise<void>
}

function buildDefaults(platform: PlatformKind): PermissionRecord[] {
  const isAndroid = platform === 'android'
  const isWin = platform === 'windows'
  const items: PermissionRecord[] = [
    {
      id: 'microphone',
      platform,
      name: 'Microphone Access',
      purpose: 'Recognize your wake phrase locally and understand your voice commands.',
      required: true,
      status: 'not_requested',
      lastChecked: 0,
      settingsDestination: isAndroid
        ? 'Android Settings -> Apps -> FULATO -> Permissions -> Microphone'
        : isWin
        ? 'Windows Settings -> Privacy & security -> Microphone'
        : 'Browser address bar -> Site settings -> Microphone',
      dependentFeatures: ['Wake phrase detection', 'Hands-free voice commands', 'Voice dictation'],
      recoveryInstructions: isAndroid
        ? 'Open Android App Info for FULATO, tap Permissions -> Microphone, and choose "Allow only while using the app".'
        : 'Open Windows Settings -> Privacy & security -> Microphone and make sure Microphone access and desktop apps are turned ON.',
    },
    {
      id: 'notifications',
      platform,
      name: 'Notifications',
      purpose: isAndroid
        ? 'Show the persistent listening indicator and deliver reminders & alarms.'
        : 'Deliver reminders, alarms, and background status alerts.',
      required: isAndroid,
      status: 'not_requested',
      lastChecked: 0,
      settingsDestination: isAndroid
        ? 'Android Settings -> Apps -> FULATO -> Notifications'
        : 'Windows Settings -> System -> Notifications',
      dependentFeatures: ['Persistent privacy indicator', 'Reminders & alarms'],
      recoveryInstructions: 'Enable notifications for FULATO in your device settings so reminders and active-listening status stay visible.',
    },
    {
      id: 'background_service',
      platform,
      name: isAndroid ? 'Background Listening Service' : 'System Tray & Background Operation',
      purpose: 'Keep the local wake listener available while the main window is minimized or closed.',
      required: false,
      status: isWin ? 'granted' : 'not_requested',
      lastChecked: 0,
      settingsDestination: isAndroid
        ? 'Android Settings -> Apps -> FULATO -> Battery -> Unrestricted'
        : 'FULATO System Tray icon',
      dependentFeatures: ['Always-on wake phrase when window is closed'],
      recoveryInstructions: isAndroid
        ? 'Set FULATO battery usage to Unrestricted so Android does not pause background listening. Note: Force Stop always stops background services until you reopen the app.'
        : 'Closing the FULATO window keeps it in the System Tray; choose Quit in the tray to stop completely.',
    },
  ]
  if (isAndroid) {
    items.push({
      id: 'default_assistant',
      platform,
      name: 'Default Digital Assistant (Optional)',
      purpose: 'Allow system-level voice activation when supported by your Android device.',
      required: false,
      status: 'not_requested',
      lastChecked: 0,
      settingsDestination: 'Android Settings -> Apps -> Default apps -> Digital assistant app',
      dependentFeatures: ['System-wide assistant launch'],
      recoveryInstructions: 'Open Android Default apps -> Digital assistant app if you want system-level activation.',
    })
  } else if (isWin) {
    items.push({
      id: 'startup_login',
      platform,
      name: 'Start on Windows Login (Optional)',
      purpose: 'Start FULATO quietly in the System Tray when you sign into Windows.',
      required: false,
      status: 'granted',
      lastChecked: 0,
      settingsDestination: 'Windows Settings -> Apps -> Startup',
      dependentFeatures: ['Ready immediately after PC reboot'],
      recoveryInstructions: 'You can enable or disable startup anytime in Windows Settings -> Apps -> Startup.',
    })
  }
  return items
}

async function probeMicrophone(): Promise<PermissionStatus> {
  if (!navigator.mediaDevices?.getUserMedia) return 'not_supported'
  try {
    if (navigator.permissions?.query) {
      const st = await navigator.permissions.query({ name: 'microphone' as PermissionName })
      if (st.state === 'granted') return 'granted'
      if (st.state === 'denied') return 'settings_required'
      return 'not_requested'
    }
  } catch {
    // WebView or Safari without permissions.query for microphone
  }
  return 'not_requested'
}

function probeNotifications(): PermissionStatus {
  if (typeof Notification === 'undefined') return 'not_supported'
  if (Notification.permission === 'granted') return 'granted'
  if (Notification.permission === 'denied') return 'settings_required'
  return 'not_requested'
}

function mapAndroidState(raw?: string): PermissionStatus {
  const s = (raw || '').toLowerCase()
  if (s === 'granted') return 'granted'
  if (s === 'denied') return 'settings_required'
  return 'not_requested'
}

export const usePermissions = create<PermStore>((set, get) => ({
  platform: detectPlatform(),
  items: buildDefaults(detectPlatform()),
  checking: false,

  refresh: async () => {
    set({ checking: true })
    const platform = detectPlatform()
    const now = Date.now()
    let micStatus = await probeMicrophone()
    let notifStatus = probeNotifications()
    let bgStatus: PermissionStatus = platform === 'windows' ? 'granted' : 'not_requested'
    let bgAvailable = true
    if (platform === 'android') {
      try {
        const p = await Wake.checkVoicePermissions()
        if (p?.microphone) micStatus = mapAndroidState(p.microphone)
        if (p?.notifications) notifStatus = mapAndroidState(p.notifications)
      } catch {}
      try {
        const w = await Wake.status()
        bgStatus = w?.running ? 'granted' : 'not_requested'
        bgAvailable = w?.available !== false
      } catch {
        bgStatus = 'not_requested'
      }
    }
    const next = buildDefaults(platform).filter((item) => bgAvailable || item.id !== 'background_service').map((item) => {
      if (item.id === 'microphone') return { ...item, status: micStatus, lastChecked: now }
      if (item.id === 'notifications') return { ...item, status: notifStatus, lastChecked: now }
      if (item.id === 'background_service') return { ...item, status: bgStatus, lastChecked: now }
      return { ...item, lastChecked: now }
    })
    set({ platform, items: next, checking: false })
    return next
  },

  requestMic: async () => {
    if (detectPlatform() === 'android') {
      try {
        const p = await Wake.requestVoicePermissions()
        await get().refresh()
        return mapAndroidState(p?.microphone)
      } catch {}
    }
    if (!navigator.mediaDevices?.getUserMedia) return 'not_supported'
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      stream.getTracks().forEach((t) => t.stop())
      await get().refresh()
      return 'granted'
    } catch (e: any) {
      const denied = /NotAllowedError|PermissionDeniedError/i.test(String(e?.name || e?.message || ''))
      const status: PermissionStatus = denied ? 'settings_required' : 'unavailable'
      set((s) => ({
        items: s.items.map((it) => (it.id === 'microphone' ? { ...it, status, lastChecked: Date.now() } : it)),
      }))
      return status
    }
  },

  requestNotifications: async () => {
    if (detectPlatform() === 'android') {
      try {
        const p = await Wake.requestVoicePermissions()
        await get().refresh()
        return mapAndroidState(p?.notifications)
      } catch {}
    }
    if (typeof Notification === 'undefined') return 'not_supported'
    try {
      const r = await Notification.requestPermission()
      const status: PermissionStatus = r === 'granted' ? 'granted' : r === 'denied' ? 'settings_required' : 'denied'
      set((s) => ({
        items: s.items.map((it) => (it.id === 'notifications' ? { ...it, status, lastChecked: Date.now() } : it)),
      }))
      return status
    } catch {
      return 'error'
    }
  },

  openSettings: async (target = 'microphone') => {
    const plat = detectPlatform()
    if (plat === 'android') {
      try { await Wake.openAppSettings({ target }) } catch {}
      return
    }
    if (plat === 'windows' && !isStandaloneConn(useStore.getState().conn)) {
      try { await post('/api/system/open-settings', { target }) } catch {}
    }
  },
}))
