# FULATO Voice Privacy & Data Protection Design

1. **Local Wake Detection Only:** No continuous cloud audio streaming. Audio is sent for command transcription only after wake activation or manual mic trigger.
2. **Visible Privacy Indicators:** Active listening is always indicated in the Floating Assistant pill, Windows tray/header indicator, and Android persistent foreground notification. No hidden listeners.
3. **Immediate User Control:** One-tap Pause Listening and Emergency Stop immediately halt microphone capture and running actions; FULATO never silently restarts listening after manual stop.
4. **Encrypted Secrets & Isolation:**
   - Windows: API keys sealed with per-account Windows DPAPI.
   - Android Standalone: API keys, sessions, and chat history encrypted with Web Crypto AES-GCM using a non-extractable IndexedDB key.
   - Raw API keys are never logged, placed in URLs, or shared between accounts.
5. **Data Retention:** Raw microphone audio clips are not stored permanently by default; users can clear chat history and individual memories anytime in Settings.
