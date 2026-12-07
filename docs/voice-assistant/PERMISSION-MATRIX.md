# FULATO Permission Matrix

| Permission ID | Platform | Classification | Purpose | Settings Destination | Dependent Features |
|---|---|---|---|---|---|
| `microphone` | Windows, Android, Web | Essential (voice mode) | Local wake-phrase detection & voice commands | Windows: `Settings -> Privacy & security -> Microphone`; Android: `App info -> Permissions -> Microphone` | Hands-free wake, voice dictation |
| `notifications` | Windows, Android | Essential (Android background) / Optional (Windows) | Persistent listening indicator, reminders, alarms | Android: `App info -> Notifications`; Windows: `Settings -> System -> Notifications` | Background service notice, alarms |
| `background_service` | Windows, Android | Essential (always-on) | Keep wake listener alive when window is closed | Windows: System Tray; Android: Battery unrestricted + Foreground Service | Always-on voice activation |
| `startup_login` | Windows | Optional (user opt-in) | Launch minimized to tray on Windows sign-in | Windows: `Settings -> Apps -> Startup` | Ready after reboot |
| `default_assistant` | Android | Optional (recommended) | System-level assistant invocation via `VoiceInteractionService` | Android: `Settings -> Apps -> Default apps -> Digital assistant app` | Screen-off / system-wide assistant |
| `overlay` | Android | Optional (only if custom overlay enabled) | Floating assistant surface over other apps | Android: `Settings -> Apps -> Special app access -> Display over other apps` | Floating pill outside app |
| `contacts` | Android | Optional (on-demand only) | Resolve contact names for calling/messaging | Android: `App info -> Permissions -> Contacts` | Voice calling & messaging by name |

## Denial & Recovery Policy
- Never loop OS permission dialogs after denial.
- Record status (`not_requested`, `granted`, `denied`, `settings_required`, `restricted`, `not_supported`, `unavailable`, `error`).
- Keep the app usable in Setup or Limited Mode (text chat + workspaces) when voice permissions are missing.
- Re-check permission status automatically when the app regains focus/resumes.
