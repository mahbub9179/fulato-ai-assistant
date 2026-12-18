# AGENTS.md: how to work on FULATO

This file is for every AI coding agent working on this repository (Claude Code, Google Antigravity, others).
Two agents work on FULATO in turns. **Read this whole file before you change anything**, and update the
"Work log" and "Open work" sections before you finish your session. That is how the next agent knows what is
done, so nothing is built twice and nothing is lost.

## 1. What FULATO is

FULATO, "Your Private AI Workspace. One Assistant. Every Workflow." Public repo:
https://github.com/mahbub9179/fulato-ai-assistant (MIT).

- **Engine:** Python, FastAPI, `assistant/` (about 32 modules). It serves the API and the web UI on port **8765**.
  Main files: `server.py` (routes, auth middleware, WebSocket `Hub`), `accounts.py` (users, sessions, roles,
  sign-up), `tools.py` (assistant tools, per-account tool lists), `providers.py` (AI providers and keys, sealed with
  DPAPI), `workspace.py` (six workspaces and exporters), `knowledge.py` (RAG), `tasks.py` (Autopilot agent),
  `planner.py` (reminders and schedules), `mcp_client.py`, `studio.py` and `video.py` (Video Studio),
  `voice_in.py` and `voice_out.py` (speech, all languages and voices), `devices.py` (phone pairing).
- **UI:** React + TypeScript + Vite in `app/src/`. Desktop app: Electron (`app/electron/`). Android app:
  Capacitor (`app/android/`, origin `http://localhost`).
- **Website:** `website/` (static).
- **Docs:** `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, `SUPPORT.md`,
  `THIRD_PARTY_NOTICES.md`, audits in `docs/`.
- **Not in git** (local only, never commit): `data/` (user data, accounts, keys, tester credentials),
  `logs/`, `models/`, `vendor/`, `tools/`, `release/`, `.venv/`.

## 2. Rules (from the owner; do not break them)

1. **Check before you build.** Search the code and read the work log first. Do not redo finished work.
2. Never rebuild FULATO from scratch, never remove a working feature, never redesign the UI without a reason.
3. **Branch and pull request for every change.** `main` is protected by a ruleset: a PR and a passing
   `tests` check are required. No force pushes, no deleting branches, no history rewrites.
4. Only report what you tested. Use PASSED / FAILED / PARTIALLY PASSED / NOT RUN / BLOCKED. No fake results,
   no fake scores, stars, contributors or commits.
5. Never print, commit or send API keys, passwords, tokens, or the owner's private details. Test credentials are in
   `data/tester_brief.md` and `data/tester_prompt.txt`: read them only if a test needs them, never repeat them.
6. Never delete or reset user data in `data/`. Back up before any migration.
7. **Language:** all UI text, docs, commits and PRs are in **English**. FULATO supports **all languages and voices**:
   never write "Bangla" or "Bangla + English" in public docs or the UI, never limit languages in code.
8. No AI credit or attribution lines in commits or PRs (the owner's rule).
9. Commit identity: `mahbub9179 <mahbub9179@users.noreply.github.com>`.
10. Use the project's virtual environment `.venv`, never the global Python. Ask the owner before installing new tools.
11. Public sign-up stays **closed** until the owner opens it in Admin.

## 3. How to run and test

```powershell
# unit tests (141 tests, about 12 s); must pass before any PR
$env:PYTHONPATH="."; .venv\Scripts\python -m unittest discover -s tests -p "test_*.py"
# UI build and type check
cd app; npm ci; npm run build
# npm advisories (one known moderate: glob 7 inside electron-winstaller, unused)
npm audit
```

- **Restart the engine** after changing Python code: stop the process `.venv\Scripts\python.exe -m assistant --app`
  (kill its tree), the desktop app starts it again; wait for `assistant.core: Ready` in `logs/assistant.log`.
- Live tests that need a running engine: `tests/live_security.py`, `tests/live_features.py`
  (`live_security.py` still expects open sign-up, which is now closed: known, not yet updated).
- Fuzz test: `fuzz/fuzz_parsers.py` (atheris, Linux only). It runs in CI (`.github/workflows/fuzz.yml`).
- Git pushes from this PC can hang on the Git Credential Manager "Select an account" window: ask the owner
  to pick the account. The `gh` CLI is not installed; PRs are opened in the browser.

## 4. CI on GitHub

- `build-apps.yml`: tests (Windows), Android APK, Windows EXE; on a `v*` tag it publishes a release with
  `FULATO.exe`, `FULATO.apk`, `SHA256SUMS.txt` and a signed SLSA provenance `FULATO.intoto.jsonl` (Sigstore).
- `codeql.yml` (Python, JavaScript/TypeScript), `scorecard.yml` (OpenSSF Scorecard), `fuzz.yml` (atheris).
- `.github/dependabot.yml`: npm in `/app` and GitHub Actions, weekly.
- All actions are pinned by commit SHA; tokens are least privilege. Keep it that way.
- Repo settings already on: Dependabot alerts and security updates, secret scanning with push protection,
  private vulnerability reporting, branch ruleset on `main`.

## 5. Work log (newest last; add your own entry at the end)

| Date | Agent | What was done (PR) | Evidence |
|---|---|---|---|
| 2026-12-05 | Claude | FULATO 1.0 published: voice assistant for Windows and Android, README (English, all languages) | releases v1.0.0 to v1.0.2 (v1.0.0/1 builds failed, kept; v1.0.2 good) |
| 2026-12-05 | Claude | Phase 0 audit `docs/AUDIT-2026-12-05.md` (findings F1 to F11, upgrade status) | report |
| 2026-12-05 | Claude | Studio export events only to the project owner; members limited to 10 API-key checks a minute (PR #1) | tests in `test_isolation.py` |
| 2026-12-05 | Claude | Sign-up closed by default; CORS only for the phone app; CodeQL, Scorecard, Dependabot; actions pinned; SECURITY, CONTRIBUTING, CODE_OF_CONDUCT, CHANGELOG, SUPPORT (PR #1) | CI green; live CORS and sign-up checks |
| 2026-12-05 | Claude | Live check: 3 accounts at once over WebSocket, 24/24; same-browser sign-out and sign-in shows no earlier chat | live test |
| 2026-12-05 | Claude | Video Studio media private per account (own upload folder, no PC paths for members, media ids checked, projects accept only own media); npm advisories fixed with overrides; signed releases (PR #7) | `StudioMedia` tests; real routes run as admin + 2 members |
| 2026-12-05 | Claude | Branch protection on `main` (now a ruleset); Dependabot PRs #2 and #3 merged; v1.1.0 released (PR #8) | release assets checked: checksums match, provenance names both files |
| 2026-12-05 | Claude | Fuzz test (atheris); it found and we fixed: Word export broken by control characters, slow export of broken HTML (now linear via html.parser), ids with trailing newline (PR #9) | `tests/test_exporters.py`; CI fuzz 133 s, no crash |
| 2026-12-05 | Claude | OpenSSF Scorecard 5.2 → **7.0** (real runs). Vulnerabilities 10, Fuzzing 10, Signed-Releases 5, Branch-Protection 3 | api.scorecard.dev, commit f463746 |
| 2026-12-06 | Claude | This file, `CLAUDE.md`, `GEMINI.md` (PR #10) | merged after green CI |
| 2026-12-06 | Claude | Error messages on screen no longer show API keys, tokens or PC paths (`workspace.safe_error`, used for every unexpected error in `server.py`); pip-audit CI job over all 172 installed packages (`setup/requirements-lock.txt`, `setup/lock.py`, `.github/workflows/deps-audit.yml`) (PR #11) | 126 tests; first audit run found real advisories, see section 7 |
| 2026-12-06 | Antigravity | Wi-Fi TLS encryption on port 8766 (`assistant/tls.py`, dual-listener `ServerControl` in `server.py`), pairing fingerprint UI/QR (`SettingsPanel.tsx`, `Connect.tsx`, `api.ts`), and Android SHA-256 pinning + cleartext block (`TlsPinStore.java`, `TlsPinPlugin.java`, `MainActivity.java`, `WakeService.java`, `network_security_config.xml`) (PR #16) | 131 Python tests (`test_tls.py` PASSED), `tsc` & `vite build` PASSED; Android APK Gradle build & physical phone test NOT RUN locally |
| 2026-12-06 | Antigravity | Voice & LLM latency fixes: 3 s timeout + 5 min cooldown for failing online TTS + Kokoro preload + faster `say_stream` splitting (`voice_out.py`), consistent `num_ctx=8192` + static system prompt KV-cache pre-warm & prefix (`brain.py`, `core.py`), STT fast paths for confident non-Bangla and Bangla speech + `beam_size=2` (`voice_in.py`) (PR #17) | 138 Python tests (`test_latency.py` PASSED) |
| 2026-12-06 | Antigravity | Zero-prerequisite 1-click Windows auto-installer: `setup/bootstrap.ps1` (winget auto-install of `uv`, `Git`, `Node.js LTS`, `Ollama` + PATH refresh), `Install-Assistant.bat`, `setup/install.py` (`cryptography`, shortcuts, auto-launch), self-bootstrapping `app/electron/main.js`, `README.md`, and `tests/test_installer.py` (PR #18) | 141 Python tests (`test_installer.py` PASSED), `node --check`, `tsc`, PS parser PASSED |
| 2026-12-06 | Antigravity | Desktop window controls (Minimize, Maximize, Close + top drag bar) added to Sign-in, Connect, and Loading screens (`app/src/App.tsx`) (PR #19) | `tsc` & `vite build` PASSED, 141 Python tests PASSED |
| 2026-12-06 | Antigravity | Fixed desktop Minimize/Maximize/Close click handling (`() => desktop.*()` to avoid passing React `SyntheticEvent` across Electron `contextBridge`, plus sibling drag/no-drag layout in `app/src/App.tsx`) (PR #20) | `tsc` & `vite build` PASSED, 141 Python tests PASSED, CI green |
| 2026-12-06 | Antigravity | Added native Tauri v2 Windows desktop shell (`app/src-tauri/`): 4.69 MB native WebView2 binary with system tray, `Ctrl+Alt+J` global hotkey, single-instance lock, frameless window controls & drag bridge, Windows login autostart, Python engine supervisor, and CI `cargo test` + Windows release build (PR #21) | 3 Rust tests PASSED, 4.69 MB release `fulato.exe` built & runtime smoke-tested PASSED, 142 Python tests + `tsc` & `vite build` PASSED, CI green |
| 2026-12-06 | Antigravity | Fixed Tauri v2 remote-origin IPC ACL for frameless window controls (`core:window:allow-*` + `plugin:window|*` in `capabilities/default.json` and `lib.rs`, centered/focused window), and redesigned window controls into compact macOS-style traffic lights (`app/src/App.tsx`, `app/src-tauri/splash/index.html`) (PR #22) | 3 Rust tests PASSED, `tsc` & `vite build` PASSED, 142 Python tests PASSED, CI green |
| 2026-12-06 | Antigravity | Optional ~25 GB offline models (`setup/install.py --offline`, `assistant/offline_models.py`, `/api/offline-models/*`, graceful API-only boot in `core.py`, Settings download card), expanded Free/Paid AI providers (NVIDIA NIM, Gemini, Groq, OpenRouter, GitHub Models, SambaNova, Cerebras, Mistral, Hugging Face, native Anthropic Claude `/v1/messages`, OpenAI, DeepSeek, Grok, Perplexity, Together, Fireworks) + Free Models section in `ModelPicker.tsx`, and Android standalone API-key mode with Web Crypto AES-GCM vault (`app/src/standalone.ts`, `Connect.tsx`, `api.ts`) (PR #23) | 146 Python tests PASSED, `tsc --strict` & `vite build` PASSED, CI + CodeQL (0 new alerts) green |
| 2026-12-06 | Antigravity | Updated Windows & Android installation guidelines in `README.md` and `CHANGELOG.md` for fast ~2-min default install, optional ~25 GB offline models, expanded Free/Paid AI providers, ~5 MB Tauri v2 desktop app, and standalone Android API-key mode (PR #24) | 146 Python tests PASSED, CI green |
| 2026-12-06 | Antigravity | Defaulted Android app to direct Sign-in / Create Account in standalone API mode (PBKDF2-SHA256 encrypted on-device accounts in `standalone.ts`, optional PC pairing link in `Auth.tsx`/`Connect.tsx`), added GitHub Releases auto-updater (`assistant/updater.py`, `/api/update/*`, `app/src/updater.ts`, `SettingsPanel.tsx` Software Update card), and bumped version to `1.2.0` (PR #25, tag `v1.2.0`) | 150 Python tests PASSED, `tsc --strict` & `vite build` PASSED, 3 Rust tests PASSED, CI green |
| 2026-12-06 | Antigravity | Fixed Android Settings API Keys horizontal overflow (`SettingsPanel.tsx`, `Connect.tsx`) and `Tasks` tab black-screen crash in standalone mode (`standalone.ts` `/api/schedule` + defensive arrays in `TasksTab`), added always-on PC engine watchdog (`app/src-tauri/src/lib.rs`) + localhost retry (`api.ts`) + background PC auto-update (`core.py`, `updater.py`), added native Android silent live OTA web-bundle updater (`OtaUpdater.java`, `MainActivity.java`, `web-bundle.zip` in `build-apps.yml`), and bumped version to `1.2.1` (PR #26) | 150 Python tests PASSED, `tsc --strict` & `vite build` PASSED, 3 Rust tests PASSED, CI green |
| 2026-12-06 | Antigravity | Fixed Android AGP 8 `BuildConfig` compile error in `OtaUpdater.java` by reading `versionName` via `PackageManager`, and bumped release version to `1.2.2` (PR #27, tag `v1.2.2`) | `tsc --strict` & `vite build` PASSED, `test_updater` PASSED, CI green |
| 2026-12-07 | Antigravity | Set up `fulato.com` Cloudflare Email Routing (`support@fulato.com` & `noreply@fulato.com` → `fulatoai@gmail.com`), Resend domain verification + SMTP, Supabase Auth project (`FULATO`), integrated Cloud Auth + `noreply@fulato.com` email confirmation & password reset + Continue with Google (`app/src/cloudAuth.ts`, `standalone.ts`, `Auth.tsx`, `SUPPORT.md`), and released `v1.2.3` (PR #28, tag `v1.2.3`) | `tsc --strict` & `vite build` PASSED, `test_updater` PASSED, CI green |
| 2026-12-07 | Antigravity | Fixed standalone mobile chat replies (`/api/command` + data URL image normalization + live model cache refresh), added full standalone Workspace support (`write`, `docs`, `code` scratchpad, `research`, `visual` + client-side exports + `getStandaloneMediaUrl`), redesigned mobile UI with clean Claude-inspired empty screen, compact `+` Tools/Attach composer, responsive searchable `ModelPicker` sheet, compact single-screen `ProfileModal` with direct WhatsApp `HIRE ME` link, and bumped to `1.2.4` (PR #29) | `tsc --strict` & `vite build` PASSED, 12 targeted Python tests PASSED, CI green |
| 2026-12-07 | Antigravity | Replaced FULATO brand logo across PC desktop app (`app/src/brand.tsx`, `app/build/icon.ico`, `app/build/icon.png`, `app/public/icon.png`, `app/src-tauri/splash/index.html`), Android app (`mipmap-*/ic_launcher*.png`, `drawable*/splash.png`, `ic_launcher_background.xml`), public `website/assets/logo.png`, and `fulato.com` website with the new 5-petal luminous flower mark (PR #30, tag `v1.2.4`) | `vite build` PASSED, `node build.mjs` (Fulato Web) PASSED, visual icon check PASSED |
| 2026-12-07 | Antigravity | Fixed non-chat model filtering & smart chat ranking + multi-model auto-fallback across all 16 API providers (`assistant/providers.py`, `app/src/standalone.ts`) + native Gemini/OpenAI image editing/generation in chat, added Reply Language lock setting for PC & phone (`assistant/config.py`, `core.py`, `brain.py`, `standalone.ts`, `SettingsPanel.tsx`), upgraded sidebar/drawer with 1-tap `API Keys` (`App.tsx`), fixed mobile `ProfileModal` full-face portrait layout (`Profile.tsx`), animated live sky hero (`Scenery.tsx`), and bumped to `1.2.5` (PR #31, tag `v1.2.5`) | `vite build` PASSED, Python tests PASSED |
| 2026-12-07 | Antigravity | Fixed Groq Arabic/guard model selection (`allam`, `orpheus`, `guard`, `shield`, `compound` filtered) and switched Google Gemini standalone chat to native `generateContent` API with per-provider preferred chat models & cross-provider auto-fallback across all 16 API providers (`standalone.ts`, `providers.py`), authored Phase 2 Voice Assistant architecture & privacy docs (`docs/voice-assistant/*`), built Centralized Permission Manager (`permissions.ts`), 10-step First-Run Setup Wizard (`SetupWizard.tsx`), Siri-like Floating Assistant pill (`FloatingAssistant.tsx`), and bumped to `1.2.6` (PR #32, tag `v1.2.6`) | `vite build` PASSED, Python unit tests PASSED |
| 2026-12-07 | Antigravity | Added Continue with Google, Cloud Create Account, and Forgot Password to PC Auth screen (`Auth.tsx`), added Web Speech API voice mic dictation button to standalone mobile composer (`App.tsx`), hid `Processing...` floating pill during normal in-app chat (`FloatingAssistant.tsx`), added native Android `checkVoicePermissions` / `requestVoicePermissions` / `openAppSettings` in `WakePlugin.java` + `permissions.ts`, and bumped to `1.2.7` (PR #33, tag `v1.2.7`) | `vite build` PASSED, Python unit tests PASSED |
| 2026-12-07 | Antigravity | Wired direct OS permission Settings jumps on both Android (`WakePlugin.java`: notifications, battery, default assistant, app info) and Windows PC (`POST /api/system/open-settings` with strict `ms-settings:` allowlist in `server.py`), gated Setup Wizard Step 4 Continue until microphone permission is granted (`SetupWizard.tsx`), built Android On-Device Local AI Model Store Phases 1–5 & 7 (`LocalModelsPlugin.java` real RAM/storage/ABI inspection + resumable HTTPS/SHA-256 downloader, `app/src/localModels.ts` compatibility engine & registry, `app/src/LocalModelsPanel.tsx` UI, `docs/local-ai/ANDROID-LOCAL-AI-ARCHITECTURE.md`), and bumped to `1.2.8` (PR #34, tag `v1.2.8`) | `tsc --strict` & `vite build` PASSED, Python tests PASSED |
| 2026-12-07 | Antigravity | Added Play-policy-safe update UI (`SettingsPanel.tsx`), release signing config (`app/android/app/build.gradle`), and conditional signed `.aab` bundle build in `.github/workflows/build-apps.yml` for Google Play Console (`v1.2.9`, PR #35) | `tsc --strict` & `vite build` PASSED, CI green |
| 2026-12-14 | Antigravity | Integrated real on-device Android LLM inference via Google MediaPipe/LiteRT-LM (`com.google.mediapipe:tasks-genai:0.10.22` in `LocalModelsPlugin.java`, `localModels.ts`, `LocalModelsPanel.tsx`, `standalone.ts`), enforced open-first foreground launch (disabled silent login/boot background autostart in `lib.rs`, `electron/main.js`, `BootReceiver.java`), fixed password reset & signup email redirect to `https://fulato.com/account.html` (`cloudAuth.ts`), and bumped to `1.2.10` (PR #42, tag `v1.2.10`) | `tsc --strict` & `vite build` PASSED, 12 targeted Python tests PASSED, 3 Rust tests PASSED, CI green |
| 2026-12-14 | Antigravity | Fixed PC & Android (APK + Google Play) auto-updater: added rate-limit-free `/releases/latest` 302 redirect fallback (`updater.py`, `OtaUpdater.java`), PC `web-bundle.zip` live `app/dist` extraction + 30-min periodic background check + WebSocket `update_installed` auto-reload (`updater.py`, `core.py`, `api.ts`), Android `onResume()` live OTA check + `OtaPlugin.java` manual trigger (`MainActivity.java`, `updater.ts`, `SettingsPanel.tsx`), dedicated Forgot Password screen (`Auth.tsx`), and bumped to `1.2.11` (PR #43, tag `v1.2.11`) | `tsc --strict` & `vite build` PASSED, `test_updater.py` (6/6) PASSED, CI green |
| 2026-12-14 | Antigravity | Improved Android Local AI Models persistence, RAM eligibility, and inference speed: persisted active model & offline mode in device-level `SharedPreferences` across logouts/account switches (`LocalModelsPlugin.java`, `LocalModelsPanel.tsx`), added GPU-first with CPU fallback + `maxTopK(40)` + startup pre-warm (`LocalModelsPlugin.java`, `localModels.ts`, `App.tsx`), fixed false `Requires More RAM` block on 6–8 GB phones, added clear APK-update prompt when old native APK lacks `loadModel()`, and bumped to `1.2.12` (PR #44, tag `v1.2.12`) | `tsc --strict` & `vite build` PASSED, `test_updater.py` PASSED, CI green |
| 2026-12-14 | Antigravity | Upgraded MediaPipe LiteRT-LM to `tasks-genai:0.10.27` with 3-stage GPU/CPU/Default fallback (`build.gradle`, `LocalModelsPlugin.java`), fixed swallowed MediaPipe errors (`localModels.ts`), exposed downloaded on-device `.task` models directly inside `ModelPicker` (`standalone.ts`), switched default UI to ChatGPT-style Light mode with Light/Dark Appearance toggle (`theme.ts`, `styles.css`, `main.tsx`), decluttered mobile Settings to 3 focused tabs (`SettingsPanel.tsx`), and bumped to `1.2.13` (PR #45, tag `v1.2.13`) | `tsc --strict` & `vite build` PASSED, `test_updater.py` PASSED, CI green |
| 2026-12-14 | Antigravity | Fixed Local AI garbled output & 1.5B OOM crash by switching MediaPipe primary backend to `Backend.CPU` with `LlmInferenceSession` (`topK=40, topP=0.9, temp=0.6`, `maxTokens=512`) and pre-load RAM guard (`LocalModelsPlugin.java`, `localModels.ts`), added native Android Back button navigation to close Settings/Drawer/Modals before minimizing (`MainActivity.java`, `App.tsx`), fixed all missed dark surfaces/inputs/bubbles in Light mode (`styles.css`), and bumped to `1.2.14` (PR #46, tag `v1.2.14`) | `tsc --strict` & `vite build` PASSED, `test_updater.py` PASSED, CI green |
| 2026-12-14 | Antigravity | Enterprise hardening Wave 1: set `android:allowBackup="false"` and `android:fullBackupContent="false"` (`AndroidManifest.xml`), added HTTP security headers middleware and disabled public `/docs`/`/redoc`/`/openapi.json` by default (`assistant/server.py`), added non-destructive local `data/` backup & restore verifier (`assistant/backup.py`), updated `tests/live_security.py` for closed-by-default sign-up, and added `tests/test_security_hardening.py` (PR #47) | 155 Python tests PASSED, CI green |
| 2026-12-14 | Antigravity | Enterprise hardening Wave 2: enforced Windows close-to-exit & default-off background/tray/watchdog (`app/src-tauri/src/lib.rs`, `app/electron/main.js`), added hardware-backed Android Keystore vault (`SecureVaultPlugin.java`, `MainActivity.java`, `standalone.ts`), routed `server.py` `fail(e)` through `safe_error(e)`, added AES-256-GCM encrypted backup & `--restore` CLI (`assistant/backup.py`), and expanded `tests/test_security_hardening.py` (PR #48, tag `v1.2.15`) | 157 Python tests PASSED, 3 Rust tests PASSED, `tsc --strict` & `vite build` PASSED, CI green |
| 2026-12-14 | Antigravity | Compact mobile-first Settings UI/UX redesign (`app/src/SettingsPanel.tsx`, `app/src/LocalModelsPanel.tsx`, `app/src/styles.css`): slimmer header & sticky tab bar, segmented Appearance toggle, compact Account/Photo/Name/Language/Update cards, high-density API Keys & Local AI Model Store cards, and refined Light/Dark theme contrast | `tsc --strict` & `vite build` PASSED, Python tests PASSED; physical Android phone test NOT RUN locally |
| 2026-12-14 | Claude Code | Windows Close button fix: the window bridge called `hide`, so the engine kept running; it now calls `close` and runs the full exit path (`app/src-tauri/src/lib.rs`, `capabilities/default.json`). Closing while the engine is being spawned no longer leaves it behind. Removed the false "starts with Windows" tray item (Tauri and Electron). Also fixed first-run setup: `cmd /c start` quoting opened the `setup` folder in Explorer instead of running `Install-Assistant.bat`. Known, not fixed: the background PC auto-updater thread crashes at start (`self._stop` does not exist, `assistant/core.py`), so automatic PC updates never run; add a `.git` guard to `updater.py` before fixing it. Branch `fix-windows-close-exit`, no PR yet | Release `.exe` run in an isolated copy: app Close, splash Close and a window-close message all exited with no engine process left; 157 Python tests (2 skipped), 3 Rust tests, `tsc --strict`, `vite build` PASSED |
| 2026-12-14 | Claude Code | Reviewed and finished the compact Settings design from PR #49 (it was merged but never released): scoped `.settings` styles, provider and model cards, light theme fixes, duplicate provider fix, `SystemThemePlugin.java` for system bars, version 1.2.16, new screenshots in `docs/images`. Known: the Wi-Fi preferred checkbox in Local AI is not connected to anything; each release APK has a different debug signature, so a new APK cannot install over an old one (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`), while web updates (OTA) work | Emulator (Android 15): v1.2.14 updated itself to v1.2.15 over OTA; new APK run in both themes. Chrome at 320, 360, 390, 412 and 600 px, both themes: no overflow, text contrast 4.5:1 or better, model and key actions clicked with a simulated model plugin. Physical phone NOT TESTED |
| 2026-12-14 | Antigravity | Added hardware-agnostic PC & Android Local AI Model Store configuration, fixed PC background auto-updater (`self._stop` in `assistant/core.py` + `.git` guard in `assistant/updater.py`), enabled automatic tagged GitHub Release publishing when version-bumped PRs merge to `main` (`.github/workflows/build-apps.yml`), and bumped version to `1.2.17` (`versionCode 19`) for PR #51 | 160 Python tests PASSED, `tsc --strict` & `vite build` PASSED, 3 Rust `cargo test` PASSED; local Ollama benchmark (`qwen3.8:27b`, `qwen3.5:9b`) COMPLETED; Android physical phone test NOT RUN locally |
| 2026-12-17 | Antigravity | Complete Premium Responsive UI/UX Redesign + 9-pass `unslop` visual craft refinement across Web, Desktop (Tauri splash + shell), and Android shared frontend (`app/src/styles.css`, `main.tsx`, `hooks.ts`, `tools.ts`, `ToolsMenu.tsx`, `api.ts`, `App.tsx`, `SettingsPanel.tsx`, `Auth.tsx`, `app/src-tauri/splash/index.html`): neutral Ink/Graphite dark & daylight light tokens, Light-theme `.hero-banner` & semantic `TaskCards` readability fix, deduplicated MobileNav + unified `+` `ToolsMenu` (mobile bottom sheet & keyboard-navigable desktop popover), collapsible Sidebar, Settings modal + mobile Back header, cleaner split Auth with live password checklist, and full-viewport Tauri splash; bumped to `1.2.18` (`versionCode 20`) in PR #52 | `tsc --strict` PASSED, `vite build` PASSED, 3 Rust `cargo test` PASSED, 160 Python tests PASSED, 66/66 headless Chrome Playwright checks (320–1920 px Dark & Light) PASSED; physical Android phone test NOT RUN locally |
| 2026-12-17 | Antigravity | Free vs Paid API reclassification (5 no-card Free APIs: Gemini, Groq, OpenRouter, GitHub Models, Cerebras; 11 Paid/trial APIs), strict free-chat/non-failed model filtering & smart `Auto` selection (`assistant/providers.py`, `assistant/workspace.py`, `assistant/server.py`, `app/src/standalone.ts`), Light/Dark `ModelPicker` pill contrast fix (`app/src/ModelPicker.tsx`, `app/src/styles.css`), and updated tier labels (`SettingsPanel.tsx`, `Connect.tsx`) (branch `fix-api-models-picker`, commit `41ec925`, local) | 161 Python tests PASSED, `tsc --strict` & `vite build` PASSED, Playwright API Keys + Light/Dark picker checks PASSED; NOT pushed yet |
| 2026-12-17 | Antigravity | Added Translate workspace (Phases 1–3: Text, Voice, Camera/Image across Desktop, Web, and Android standalone): `assistant/translate.py`, `/api/translate*` routes in `assistant/server.py`, standalone parity in `app/src/standalone.ts`, 119-language catalog in `app/src/languages.ts`, responsive mobile bottom-dock & side-by-side desktop UI + history in `app/src/Translate.tsx`, and entry points in `app/src/App.tsx` & `SettingsPanel.tsx` (branch `fix-api-models-picker`, commit `095e939`, local) | 166 Python tests (`tests/test_translate.py`) PASSED, `tsc --strict` & `vite build` PASSED, Playwright Desktop (1440px) & Mobile (390px) Dark/Light + swap/reload persistence checks PASSED; Android emulator & physical phone NOT RUN locally (no Android SDK); Tesseract OCR optional, not installed locally |
| 2026-12-17 | Antigravity | Redesigned Writing, Document, Research, and Visual Studio workspaces (plus matching Dev/Apps shell) in both Light & Dark themes (`app/src/Workspace.tsx`, `.studio-*` tokens in `app/src/styles.css`): top bar Home/Logo/switcher/Assistant/Avatar header, searchable sidebars, `Ask or tell FULATO` Assistant empty state with `Use current work` switch & starter prompts, paper Writing editor with wrapped AI bar, Document & Visual dropzones + 6 capability cards, and Research search hero + example cards (branch `fix-api-models-picker`, commit `0c92608`, local) | 166 Python tests PASSED, `tsc --strict` & `vite build` PASSED, Playwright 8/8 Light & Dark Studio checks PASSED (1440px, 0 overflow); Android emulator & physical phone NOT RUN locally; NOT pushed yet |
| 2026-12-17 | Antigravity | Added downloadable Tesseract OCR packs (12 tessdata_fast v4.1.0, Apache-2.0) and offline Argos/Opus-MT translation packs (11 pairs, MIT/CC-BY-4.0) with SHA-256 verification, zip-slip protection, delete, CTranslate2/SentencePiece runtime (`sentencepiece==0.2.3` added to `setup/requirements-lock.txt`), Offline Packs UI modal, and Enter-to-submit (`Shift+Enter` newline) in `Translate.tsx` & `OfficeDialog` (`assistant/translate.py`, `assistant/server.py`, `app/src/standalone.ts`, `app/src/Translate.tsx`, `app/src/Workspace.tsx`, `tests/test_translate.py`) (branch `fix-api-models-picker`, local) | 170 Python tests PASSED, `tsc --strict` & `vite build` PASSED, Playwright `Enter`-submit (`200`) + Offline Packs Light/Dark modal PASSED; Tesseract binary not preinstalled via user-scope winget; Android emulator & physical phone NOT RUN locally; NOT pushed yet |
| 2026-12-18 | Antigravity | Redesigned Settings modal & all 6 tabs (General, API Keys, Local AI, Tasks, Skills, Agents) for Light, Dark & System themes, added provider logos for all 16 presets, platform switcher (`Windows PC` / `Android Phone`), compact side-by-side Tasks (`When` + `Repeat`), 2-column Agents grid, circular Close `X` button, and fixed localhost browser Back navigation from overlays via `history.pushState`/`popstate` sync (`app/src/App.tsx`, `app/src/theme.ts`, `app/src/styles.css`, `app/src/SettingsPanel.tsx`, `app/src/LocalModelsPanel.tsx`) (branch `fix-api-models-picker`, local) | 170 Python tests PASSED, `tsc --strict` & `vite build` PASSED, Chrome Playwright desktop Light/Dark (6 tabs) + 390px mobile + browser Back PASSED; Android emulator & physical phone NOT RUN locally; NOT pushed yet |
| 2026-12-18 | Antigravity | Replaced Settings provider badges with full-fill official SVGs for all 16 AI providers (`app/src/ProviderLogos.tsx`), redesigned Autopilot workspace with Idle status pill, Start Task, History cards, Compass hero & 4-step workflow (`app/src/Autopilot.tsx`, `.ap-*` in `styles.css`), polished Translate Light/Dark crisp cards & flag badges (`app/src/Translate.tsx`, `styles.css`), and reduced localhost UI lag via `React.lazy` overlay splitting (`app/src/overlays.ts`), `useShallow` selectors, throttled `/api/stats` (`6s` TTL + `15s` GPU cache in `assistant/server.py`) & `6s`/`10s` polling, pausing `Scenery` animations under overlays, and removing heavy sheet/dock blurs (`app/src/App.tsx`, `Scenery.tsx`, `FloatingAssistant.tsx`, `SetupWizard.tsx`, `SettingsPanel.tsx`, `Workspace.tsx`, `ToolsMenu.tsx`, `tools.ts`) (branch `fix-api-models-picker`, local) | 170 Python tests PASSED, `tsc --strict` & `vite build` (main bundle `1035.6 kB` -> `603.2 kB`) PASSED, Chrome Playwright (all 16 provider logos Light/Dark, Autopilot Light/Dark, Translate Light/Dark/390px mobile, idle `/api/stats` `1` hit in 5.2s) PASSED; Android emulator & physical phone NOT RUN locally; NOT pushed yet |

## 6. Verified state (2026-12-14)

- `main` = after PR #35 (`fc3c5ec`); PR #36 (`fix-local-llm-reset-bg`, tag `v1.2.10`) adds real on-device MediaPipe LiteRT-LM inference for Android, open-first PC/Android background lifecycle, and `https://fulato.com/account.html` password reset redirect. 150+ Python tests + 3 Rust tests pass.
- **Account isolation (P0):** chat, streaming, history, memory, API keys, model lists, video jobs and Studio
  media are per account; customers get no PC tools (`tools.CUSTOMER` allowlist). Tested in `tests/test_isolation.py`
  and `tests/test_security_models.py`, plus live checks above.
- **API keys:** sealed with Windows DPAPI per account, never returned raw. Windows only (no Keychain,
  Secret Service or Android Keystore yet).
- **Scorecard 7.0/10.** Remaining zeros need real people or time: Code-Review (a second reviewer approving PRs),
  Contributors (people from other organisations), Maintained (repo older than 90 days), CII badge (owner must
  register on bestpractices.dev with his own login). Packaging is -1 (not applicable).
- **Criticality Score:** not calculated yet (needs the official Go tool and a GitHub token). Expected well under 0.40
  for a new single-maintainer repo; only real adoption can raise it.
- **Code scanning:** about 69 open CodeQL alerts, mostly "information exposure through an exception"
  (`fail(str(e))` in `server.py`), admin-only path handling (by design), and a few in `Workspace.tsx`. Two admin-path
  alerts (#49, #50) were dismissed as mitigated with a written reason.

## 7. Open work (pick from the top; mark what you take in the work log)

**Needs the owner** (do not try to bypass):
- Real Android phone test (APK never installed on a physical device yet).
- Android release keystore (APK is still a debug build) and its password as a GitHub secret.
- Windows code signing certificate (EXE is unsigned; never tell users to bypass SmartScreen).
- GitHub token for the Criticality Score tool; owner login for the CII badge.

**Known Python vulnerabilities (found by `deps-audit.yml`).** Their exact ids are listed in the workflow's
`ignore-vulns` so the job fails only on new advisories. This is a documented exception, not a fix: when one is
fixed, remove its ids from the list. Never add an id without writing it up here first.
- `torch 2.6.0`, `transformers 4.46.3`, `diffusers 0.29.0`: many advisories (mostly loading untrusted model files).
  All three are pinned exactly by `chatterbox-tts 0.1.2` (voice cloning). Fix = a newer chatterbox (or replacement)
  that allows torch >= 2.10 and transformers >= 5.10, then a full voice test on the GPU PC. Needs the owner.
- `soupsieve 2.10`: fixed in 3.0.2/4.0, which need Python >= 3.11.5; `.venv` is Python 3.11.0. FULATO never uses
  CSS selectors (bs4 is installed but not imported), so not reachable now. Fix = rebuild `.venv` on Python 3.11.latest.
- After any package change run `.venv\Scripts\python setup\lock.py` and commit `setup/requirements-lock.txt`.

**Engineering, not started:**
1. Merged in PR #16 (`main` = `b3b1d6b`): TLS for the Wi-Fi link between phone and PC (audit F2). Android APK compilation in CI and physical Android phone pairing test still need the owner.
2. Per-workspace audit of all six workspaces + responsive check at 320, 360, 390, 430, 768, 1024, 1280, 1366,
   1440, 1768, 1920 px.
3. CodeQL triage: server error text done (PR #11, `safe_error`); still open: `Workspace.tsx` sanitising and
   re-checking which CodeQL alerts remain after PR #11.
4. Done: pip-audit in CI (PR #11). Still open: SBOM and automated license scan.
5. Update `tests/live_security.py` for closed sign-up.
6. Cross-platform key storage (keyring) beside DPAPI, with safe migration.
7. Upgrades still missing or partial (see audit section 4): code sandbox (code runs as the Windows user with approval),
   desktop overlay, multi-model comparison, voice barge-in, Autopilot retry and per-step timeouts, automation run
   history, privacy centre data export and backup, auto-update.
8. Capacitor 9 Dependabot PRs #4, #5, #6 are open: a major upgrade that needs an Android project migration and a
   phone test. Do not merge blindly.
9. `config/assistant.json` still has the old name "MAHBUB"; the product name is FULATO (change carefully, it is
   used as the wake name).

## 8. Before you end a session

1. Tests pass; your branch is pushed and has a PR (or is merged after green CI).
2. Add one row to the work log (date, agent, what, PR, evidence) and update "Verified state" and "Open work".
3. If you stopped half-way, write exactly what is left and on which branch.
