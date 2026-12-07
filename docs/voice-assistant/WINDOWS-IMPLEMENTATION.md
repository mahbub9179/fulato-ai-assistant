# FULATO Windows Desktop Implementation

## 1. Shell & Background Lifecycle
- Preserves the existing Electron (`app/electron/main.js`) and Tauri (`app/src-tauri/`) desktop shells without rewriting the backend.
- **Close-to-Tray:** Closing the main window hides to the Windows System Tray so background voice listening continues when enabled.
- **Explicit Exit:** Choosing **Quit / Exit** from the tray terminates the app and stops microphone access cleanly.
- **Startup on Login:** User-configurable opt-in via Electron `app.setLoginItemSettings` / Windows Run registry entry (never enabled silently).

## 2. Microphone & Privacy
- Checks microphone availability and handles disconnected, occupied, or revoked devices without crashing.
- Respects Windows' native microphone privacy indicator and guides users to `Settings -> Privacy & security -> Microphone` when blocked.
- Global mute toggle (`MicSwitch`) and Emergency Stop (`EmergencyStop`) immediately halt listening and tool actions.

## 3. Floating Assistant Surface
- Compact activation pill (`app/src/FloatingAssistant.tsx`) surfaces all 11 assistant states with visible microphone indicator, Pause, Stop, and Open Full App controls.
