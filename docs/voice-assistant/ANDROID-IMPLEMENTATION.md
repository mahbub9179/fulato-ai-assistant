# FULATO Android Implementation

## 1. Existing Capacitor & Native Integration
- Preserves the existing Capacitor Android app (`app/android/`) with native Java/Kotlin services:
  - `WakeService.java` (`android:foregroundServiceType="microphone"`) with persistent notification and Stop control.
  - `TlsPinPlugin.java` / `TlsPinStore.java` for SHA-256 LAN TLS pinning.
  - `OtaUpdater.java` for silent web-bundle live updates.

## 2. Android 13 / 14 / 15+ Compliance
- Runtime permissions requested only when needed: `RECORD_AUDIO` (voice), `POST_NOTIFICATIONS` (Android 13+ foreground notification).
- Android 14+: Foreground microphone service starts only while the app is in an eligible foreground state with `RECORD_AUDIO` granted.
- Android 15+: `BootReceiver` does **not** launch a microphone foreground service from `BOOT_COMPLETED` where restricted by the OS.
- **Force Stop:** Android prohibits background execution after user Force Stop; the user must reopen FULATO to resume background listening.

## 3. Default Assistant (`VoiceInteractionService`) Roadmap
- Evaluating official `VoiceInteractionService` + `VoiceInteractionSessionService` integration as the preferred path for system-wide invocation when the user selects FULATO as their Default Digital Assistant.
- Optional permissions (Contacts, Direct Call, Overlay) are never requested during initial onboarding unless the user explicitly enables the corresponding feature.
