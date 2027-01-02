# FULATO Always-On Voice Assistant — Architecture

## 1. System Overview
FULATO extends its existing Python 3.11 FastAPI engine (`assistant/`), React + TypeScript UI (`app/src/`), Windows desktop shell (`app/src-tauri/` & `app/src-tauri/`), and Capacitor Android app (`app/android/`) into a hands-free, always-available personal AI assistant without rewriting the core platform.

- **Default Assistant Display Name:** `Mahbub` (configurable; separate from wake phrase)
- **Default Wake Phrase:** `Hey Mahbub` (presets: `Mahbub`, `Hey Mahbub`, `FULATO`, `Hey FULATO`, or validated custom phrase)
- **Multilingual & All-Voice:** Preserves FULATO's full multilingual STT, LLM, and TTS capabilities across all supported languages and voices, plus user-configurable Reply Language lock (`Auto` or any target language).

## 2. End-to-End Voice Pipeline
1. **Local Wake Detection** (`assistant/voice_in.py` on Windows; `WakeService.java` on Android) — runs locally with zero continuous cloud audio streaming.
2. **Activation & Floating UI** (`app/src/FloatingAssistant.tsx`) — compact Siri-like status pill displays activation state and live microphone indicator without forcing the full app open.
3. **Command Capture & Multilingual STT** (`assistant/voice_in.py`, `faster-whisper` / platform STT).
4. **Account-Isolated AI Brain & Routing** (`assistant/brain.py`, `assistant/providers.py`, `app/src/standalone.ts`) — routes to the signed-in user's configured provider (Gemini, Groq, OpenRouter, NVIDIA NIM, OpenAI, Claude, DeepSeek, or local Ollama). Admin keys are never shared with Members.
5. **Permission & Safety Gate** (`app/src/permissions.ts`, `assistant/safety.py`, `assistant/tools.py`) — verifies OS permissions and risk level before tool execution; high-risk actions require explicit user confirmation.
6. **Platform Action Execution & Verification** — executes authorized tools (apps, WhatsApp deep links, dialer, email composer, media, reminders, documents) and verifies actual results.
7. **Natural Multilingual TTS Response** (`assistant/voice_out.py` / Web Speech API) — speaks the reply in the active language and voice.

## 3. Account Isolation & Security
- Every account keeps separate chat history, memory, API keys (DPAPI on Windows, Web Crypto AES-GCM vault on Android), and preferences.
- Device-specific OS permissions stay strictly local to each device; granting microphone access on Windows never implies Android permission.
