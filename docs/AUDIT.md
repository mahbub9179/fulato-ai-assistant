# MAHBUB: engineering audit (2026-12-04)

Scope: the whole repository as it is today: `assistant/` (Python engine), `app/` (React UI, Electron shell, Capacitor Android), `setup/`, `skills/`, build scripts. UI/UX design is out of scope.

**Verdict:** the architecture is sound and worth keeping. The product is **not yet production- or store-ready**. The gaps are in testing, security hardening, packaging/signing and store-policy compliance, not in the core design. Nothing below needs a rewrite.

## 1. Architecture: keep it

| Layer | Today | Assessment |
|---|---|---|
| Engine | Python 3.11, FastAPI + WebSocket on `127.0.0.1:8765`; faster-whisper STT, Kokoro/chatterbox/edge TTS, Ollama LLM with tool calling | Right choice: the AI stack (CUDA, Whisper, TTS) lives in Python. Modules are separated well (`brain`, `tools`, `skills`, `providers`, `voice_in/out`, `companion`, `server`). |
| UI | React 19 + Vite + Tailwind, one codebase for desktop, browser and phone | Industry standard (VS Code, Slack, Discord, Teams use the same approach). A native rewrite is **not** justified. |
| Desktop | Electron shell that starts and supervises the engine, tray, global hotkey, start at login | Good. Security flags are correct (`contextIsolation`, `sandbox`, a narrow `preload`). |
| Phone | Capacitor Android app that pairs with the PC over the LAN | Good for a "remote control" model. The phone has no engine of its own (see §6). |
| Extensibility | `SKILL.md` skills, agents, OpenAI-compatible API providers, REST API tools | Clean and open. Matches common ecosystem conventions. |

## 2. Security

| # | Finding | Severity | Status |
|---|---|---|---|
| S1 | **Drive-by command execution.** Requests from this PC skipped the pair code and CORS allowed `*`. Any website open in the browser could POST to `127.0.0.1:8765/api/command` and run PC tools, including `run_command`. | Critical | **Fixed today**: local requests carrying a foreign `Origin` now need the pair code (HTTP and WebSocket). Verified: foreign origin → 401, own page → 200. |
| S2 | API keys are stored in plain text in `data/providers.json`. | High | Open: encrypt with Windows DPAPI (`CryptProtectData`) or Credential Manager (`keyring`). |
| S3 | The LAN link is plain HTTP with a 6-digit pair code. | High | Open: self-signed TLS with certificate pinning in the phone app, per-device tokens instead of one shared code, rate limiting on failed pair attempts. |
| S4 | `run_command` relies on a regex blocklist. Skills installed from GitHub can contain scripts. | High | Partly handled (the "trusted" flag and the "Let skills run programs" switch). Open: run commands in a restricted job object or user, show a confirm dialog for untrusted skills, verify skill sources. |
| S5 | PC access cannot be revoked (owner's requirement). | Policy | Done as requested. Must be disclosed clearly; store policies need a revoke path (§5). |
| S6 | The screen helper sends screenshots to the local vision model only. | Info | OK. Keep it local; never route it to an API provider without consent. |

## 3. Reliability and testing

- ~~No automated tests.~~ **Done (pass 2, below):** `tests/test_unit.py` (25 unit tests, runs in CI), `tests/live_security.py` (50 API checks) and `tests/live_features.py` (24 checks) against the running engine, `tests/repo_check.py`. Still open: a Playwright UI smoke test at 4 screen sizes.
- The engine now restarts by itself when it crashes (up to 5 times). Verified by killing it.
- Logging: `logs/backend.log` only. Add log rotation and an opt-in crash report.
- There is no update mechanism. Add `electron-updater` with signed releases.

## 4. Performance

- **Desktop package is 128 MB / 177 MB unpacked.** UI libraries (three.js, Capacitor Android build output) are listed under `dependencies`, so electron-builder copies them into the app. Move them to `devDependencies`: the built UI is already in `app/dist`. Expected size is about 80 MB.
- `Orb.tsx` / three.js are no longer used by the new home screen. Remove them to cut about 1 MB of JavaScript.
- Models stay loaded on the GPU (`keep_alive 30m`). That is fine on an RTX 3090 Ti; add a low-VRAM profile for other users.

## 5. Distribution readiness

| Target | Missing |
|---|---|
| Windows | Portable exe only, **unsigned** (SmartScreen warns). Needs an NSIS or MSIX installer, a code-signing certificate, a version number in the UI and app, and a real uninstaller that removes the startup entry. The Python engine is not bundled: it needs `Install-Assistant.bat`. For stores, bundle an embedded Python or freeze the engine. |
| Microsoft Store | MSIX + signing. Policy: always-on microphone and permanent PC control must be disclosed, and the user must be able to stop it (uninstall alone may not pass review). |
| Google Play | Release keystore, AAB instead of a debug APK, privacy policy, data-safety form. A background microphone needs a foreground service with a persistent notification, and Play requires a way to turn it off. |
| Apple App Store | Not possible as designed: iOS does not allow always-on background listening or control of another PC without user action. A companion "remote" app is possible. |

## 6. Feature gaps found

- **Phone wake word ("Mahbub" with the app closed)** needs native Android work: a foreground service that keeps the mic open with an on-device wake-word model, then sends the command to the PC. Not built yet.
- Companion quality depends on the local model (qwen3.5 9B). It sometimes gets the weekday wrong. A bigger or cloud model (an API provider) improves it.
- Reading scanned PDFs needs OCR (not included).

## 7. Recommended order

1. S2 (encrypt keys) and S3 (TLS + per-device tokens).
2. Tests + CI (pytest, Playwright) on every build.
3. Signed Windows installer with versioning and auto-update; smaller package (§4).
4. Android release build (signed AAB) + foreground wake-word service.
5. Store submissions once policy items in §5 are settled.

## Accounts and admin (added 2026-12-04)

- `assistant/accounts.py`: accounts in `data/users.json` (PBKDF2-SHA256, 310k rounds, random salt), sessions in
  `data/sessions.json` (only a SHA-256 of each token is stored, 30 days), admin-editable content in `data/site.json`,
  daily command counts in `data/usage.json`. `data/` is in `.gitignore`.
- Every `/api/*` call and the WebSocket need a signed-in session, except: ping, site text/photo, sign-up, sign-in,
  Google/Facebook sign-in, and `/api/listen` (desktop hotkey). `/api/admin/*` needs the admin role.
- Guards: 6 wrong passwords per email per 10 minutes, 40 per device; turning off or resetting an account signs it out
  everywhere; the last admin can't be removed or demoted; saved Google/Facebook secrets are never sent back to the browser;
  uploaded photos are decoded and re-encoded (a fake image is refused).
- No password is ever written down or shown: the first start makes the admin account with no password, and the owner sets it on this PC (typed hidden, twice) with `.venv\Scripts\python -m assistant.accounts set-admin-password`; any old written-down admin sign-in is deleted at start.
  Only salted PBKDF2 hashes are kept, so nobody (the admin included) can read a password back.
- Tested: 39 API checks (scratchpad `auth_test.py`), sign-up and admin panel in the browser.
- Limits: accounts live on each PC's own server. One list of every customer on every PC needs a hosted server
  (later). Google/Facebook sign-in needs the admin's own free app keys and works on the PC only (not on the phone).

---

# Audit pass 2: full inspection, fixes and tests (2026-12-04, evening)

Rules followed: inspect first, keep everything that works, fix only verified problems, no redesign, no data reset.
A restore point of the code, config and data was saved before any change:
`Documents\MAHBUB-backups\MAHBUB-before-audit-20261204-1539.zip` (the folder is not a Git repository yet, and
nothing was committed or pushed).

## 1. Architecture found (unchanged)

One engine serves every screen: `assistant/` (Python 3.11, FastAPI + WebSocket on port 8765) holds the brain
(Ollama, tool calling), voice in/out, tools, skills, agents, API providers, accounts, planner and video jobs.
`app/` is one React UI used by the Electron desktop app, the browser and the Capacitor Android app (the phone
pairs with the PC). Settings live in `config/assistant.json`; users, sessions, site content, schedule, notes,
Telegram and video jobs live in `data/*.json` (atomic writes). The admin panel (`app/src/Admin.tsx` +
`/api/admin/*`) reads and writes the same files the app uses; there is no second config system.

## 2. Status of every area (verified = tested in this pass)

| Area | Status | Evidence |
|---|---|---|
| Sign-up, sign-in, sessions, roles, throttling | Working | live_security 50/50; unit tests |
| Admin panel: dashboard, users, content, sign-in options | Working, real data | live_security (dashboard counts, user CRUD, site content, OAuth keys masked) |
| Admin: hardware + model info | **Added** (real data from the PC and Ollama) | `/api/admin/system`, live_security |
| Settings: values saved, survive restart, backend respects them | Working | mic, voice rate/gain, mode checked after engine restarts |
| Settings: permissions | **Was broken, fixed** (see 4.1) | live_security 11 new checks |
| Settings: input validation | **Was missing, fixed** (see 4.2) | live_security "bad settings values ignored" |
| Mic on/off, wake listening switch | Working (new) | live_features; UI checked |
| Reminders, alarms, notes, timed jobs | Working (new) | live_features; Bangla time unit tests |
| Telegram | Error path verified; sending NOT verified | needs your bot token |
| Video auto-edit, styles, change, restyle, preview | Working (new) | live_features 24/24; Studio checked in the browser |
| Chat, tools, assistant picks the video tool from Bangla | Working | `/api/command` test |
| Bangla offline voice | **Was broken, fixed** (see 4.3) | log: "Bangla voice ready" |
| Online voice (edge-tts) | Works; failed once on the service side | log; falls back to offline voice by itself |
| Installer: model downloads | Size check only → **SHA256 added** | checksum matched the official one on a real model |
| Installer: hardware-aware model | **Missing → added** | unit tests for 6 hardware profiles |
| Android app | Built; not tested on a phone in this pass | APK rebuilt |
| iOS | Does not exist | see §5 of the first audit |
| Offline mode | Not re-tested in this pass | – |

## 3. Root causes of the confirmed bugs

1. **Ordinary accounts could change PC-wide security** (`/api/settings`, `/api/pair`, skills install, API keys,
   Telegram). The guard only protected `/api/admin/*`. Sign-up is open, so any new account could turn on
   "run programs", open LAN access, read the pair code or install a skill that runs code.
2. **Settings accepted any value**: `mode`, companion/screen minutes, `online`, `call_names` were stored as sent. A
   string in `companion_minutes` could break the companion loop; a string in `call_names` was split into letters.
3. **Bangla offline voice failed**: setuptools 81+ removed `pkg_resources`; the `perth` watermarker imports it, set
   itself to `None`, and Chatterbox crashed with "'NoneType' object is not callable". It silently fell back to English.
4. **2D video style was green**: the cartoon outline layer was blended in YUV; multiplying chroma tints everything.
5. **Video edits were slow on 4K phone video**: every filter ran on 2160×3840 frames.
6. **`/api/mic` answered "off" while the voice models were still loading** (no listener yet) although the saved
   setting was on.
7. **The assistant asked "where is the file?"** instead of using the video tool, which finds files by name.
8. Dead code: unused variables in `voice_in.py`, unused import in `skills.py`.

## 4. Fixes

1. `server.py`: one admin-only rule in the request guard for `/api/admin/*`, `/api/pair` and changes to skills,
   agents, providers, APIs and Telegram. `/api/settings` lets members change only their own voice/title/mode/mic;
   anything else returns 403 "Only an admin can change: …". The UI hides those controls for members (no dead
   switches). Admins see everything as before.
2. `core.update_settings`: booleans coerced, `mode` must be auto/online/offline, minutes clamped, title ≤ 40
   characters, `online`/`call_names`/`languages`/`llm` type-checked.
3. `assistant/compat.py`: provides `pkg_resources.resource_filename` when missing (site-packages untouched).
4. `autoedit.py`: blend in RGB (`gbrp`); filters work at 1080p by default (`quality: 4k` keeps full size).
   Result: full edit 66 s → 39–42 s, change 60 s → 15 s, 2D restyle 162 s → ~30–40 s.
5. `server.py` `/api/mic` reports the saved choice until the listener exists.
6. `brain.py`: rules to call `edit_video` / `change_video_edit` / planner tools directly.
7. `setup/install.py`: every Hugging Face model file is checked against the official SHA256 (a mismatch deletes the
   file and stops); the brain model is picked by hardware (`assistant/hardware.py`, `config/models.json`), the
   optional 7.5 GB gemma4 is pulled only on PCs with room, and an existing model choice is never overwritten.

## 5. Hardware-aware model choice

`assistant/hardware.py` reads GPU/VRAM (nvidia-smi), CPU, RAM and disk. `config/models.json` lists the qwen3.5 models
(sizes checked in the official Ollama registry; Ollama checks each layer's sha256 while pulling). The pick keeps
4.5 GB of VRAM for the voice models and 20 % overhead: 24 GB → 9b (this PC, unchanged), 12 GB → 4b,
8 GB → 2b, no NVIDIA GPU → 4b on the CPU. 27b is listed as opt-in only. Shown in Admin → Dashboard.

## 6. Tests run (actual results)

| Test | Result |
|---|---|
| `python -m unittest discover -s tests` (new, 25 tests) | 25/25 OK |
| `tests/live_security.py` (50 checks) | 50/50 |
| `tests/live_features.py` (24 checks, real GPU video edits) | 24/24 (one earlier failure was a test bug: a stale test reminder; fixed) |
| `tests/repo_check.py` | 160 files, 1.4 MB, no big files, no secrets |
| TypeScript strict check, Vite build, Python compile, ruff (F/E9) | all clean |
| Browser check: Studio, progress, change request, Tasks tab, mic button | OK |

**Not run / not possible here:** Android on a real phone; fresh install on a clean PC; a PC without an NVIDIA GPU
(simulated in unit tests only); offline-mode regression; `--selftest` / `setup/verify.py` (they load all models
while the engine is using the GPU); Telegram sending (no token); the Playwright UI test (not written yet).

## 7. Still open (unchanged from the first audit unless noted)

- S2 API keys in plain text (`data/providers.json`): encrypt with Windows DPAPI.
- S3 LAN is plain HTTP with one shared pair code.
- Unsigned portable exe, no auto-update, no installer; no signed Android release build.
- The voice/STT models need an NVIDIA GPU (CUDA). The brain model now fits smaller PCs, but speech on a PC without
  CUDA still needs a CPU fallback for the Bangla voice.
- `config/assistant.json` has keys nothing reads (`llm.small`, `llm.heavy` = "qwen3.8:latest", `llm.bangla_alt`).
  Left in place (your config); safe to remove later.
- Your personal account is a normal user. To manage PC settings from it, make it an admin in Admin → Users.

## 8. Files changed in this pass

New: `assistant/video.py`, `assistant/hardware.py`, `assistant/compat.py`, `assistant/planner.py` (earlier today),
`config/models.json`, `app/src/Studio.tsx`, `tests/test_unit.py`, `tests/live_security.py`,
`tests/live_features.py`, `tests/repo_check.py`.
Changed: `skills/video-edit/autoedit.py`, `assistant/server.py`, `core.py`, `tools.py`, `brain.py`,
`voice_out.py`, `voice_in.py`, `skills.py`, `setup/install.py`, `app/src/api.ts`, `App.tsx`, `SettingsPanel.tsx`,
`Admin.tsx`, `.github/workflows/build-apps.yml` (tests on every push), `docs/AUDIT.md`.

## 9. How to run the checks

```
.venv\Scripts\python -m unittest discover -s tests -p "test_*.py" -v
.venv\Scripts\python tests\live_security.py          (app running)
.venv\Scripts\python tests\live_features.py          (app running; SKIP_VIDEO=1 for a quick run)
.venv\Scripts\python tests\repo_check.py             (before pushing to GitHub)
```
