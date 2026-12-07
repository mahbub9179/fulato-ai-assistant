# FULATO Android On-Device Local AI Model Store & Offline Engine

## Phase Status Summary
| Phase | Scope | Status |
|---|---|---|
| Phase 1 | Existing Android Architecture Audit | Implemented |
| Phase 2 | Runtime & Model Format Evaluation (`LiteRT-LM` + `llama.cpp` GGUF) | Implemented (Unified `LocalRuntimeAdapter` interface defined) |
| Phase 3 | Device Compatibility Engine (`6 GB RAM`, `32 GB free storage`, ARM64 ABI) | Implemented (`LocalModelsPlugin.java` + `app/src/localModels.ts`) |
| Phase 4 | Verified Open-Weight Model Registry (Qwen, Gemma, Phi) | Implemented (`app/src/localModels.ts`) |
| Phase 5 | Resumable HTTPS Model Download Manager (HTTP Range + SHA-256 + Pause/Cancel/Delete) | Implemented (`LocalModelsPlugin.java`) |
| Phase 6 | Native On-Device Inference Runtime (`LiteRT-LM` / `llama.cpp` JNI) | Pending native JNI integration (honestly reported in UI; never faked) |
| Phase 7 | Local AI Model Store UI (Device Compatibility, Storage, Store, Downloads, Offline Mode) | Implemented (`app/src/LocalModelsPanel.tsx`) |
| Phase 8–12 | Offline AI Inference Execution, Offline STT/TTS, Local Tool Bridge, Physical Device QA | Pending Phase 6 JNI runtime & physical Android device testing |

## Security & Storage Rules
- Models are **never** bundled inside `FULATO.apk`.
- All downloads use HTTPS from an explicit host allowlist (`huggingface.co`, `cdn-lfs.hf.co`, `github.com`).
- Files are confined strictly to `Context.getFilesDir()/local_models/` with strict filename validation.
- Minimum eligibility: **6 GB physical RAM** and **32 GB free internal storage**, with per-model RAM & storage breakdown checks.
