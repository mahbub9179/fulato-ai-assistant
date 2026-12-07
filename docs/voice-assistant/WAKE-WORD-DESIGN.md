# FULATO Local Wake-Word & Dynamic Phrase Design

## 1. Core Privacy Rule
Continuous background audio is **never** streamed to Gemini, OpenAI, Groq, or any cloud API to detect the wake phrase. Wake detection runs strictly locally on-device.

## 2. Identity vs. Wake Phrase
- **Assistant Display Name** (default: `Mahbub`) and **Wake Phrase** (default: `Hey Mahbub`) are stored as separate settings.
- Built-in presets: `Mahbub`, `Hey Mahbub`, `FULATO`, `Hey FULATO`.
- Custom user-defined phrases are validated before activation.

## 3. Engine Evaluation & Status
- **Windows (Implemented):** Local VAD + keyword spotting in `assistant/voice_in.py` using local `faster-whisper` / ONNX models with configurable `wake_words` and `call_names`.
- **Android (Implemented / Planned Evaluation):**
  - Current: Native `WakeService.java` foreground microphone service (`foregroundServiceType="microphone"`).
  - Planned evaluation: Lightweight local `sherpa-onnx` keyword spotter (Apache-2.0) or `openWakeWord` (Apache-2.0) for ultra-low-battery continuous on-device spotting without cloud streaming.
- **Custom Phrase Validation:** If a user enters an arbitrary custom phrase that requires a dedicated keyword model not yet installed, the UI clearly shows **`Custom Wake Phrase — Model Setup Required`** rather than pretending conversion succeeded.
