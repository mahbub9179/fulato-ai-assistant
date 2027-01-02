# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Removed
- **Video Studio is no longer inside FULATO.** It lives on as a free program of its own, [Fulato Studio](https://github.com/mahbub9179/fulato-studio), and the menu links to it. Nothing of yours is deleted: old videos and projects stay in `data/studio`.
- The old Electron desktop app (the desktop app has been Tauri for a while), the "build your own" tutorials and the separate Pro look with its weather and system panels.

### Changed
- **One simple look:** the chat is the home page for everybody, with one short side menu.
- **Plugins, Skills, Agents and Apps are in one place:** Settings > Add-ons.
- **Play, Next, volume, Mute and Lock** appear above the message box only while something plays on the PC or the sound is off.
- The app is much smaller: the phone and desktop screens load less code, and the installer no longer downloads video libraries.

### Added
- **Ready in a minute:** on the first start a short guide opens the page of a free key, checks the key you paste and shows what you can ask.
- **FULATO in any Windows program:** mark text and press Alt+Space. FULATO takes it, and one click puts the answer back in its place. Ctrl+Alt+D types what you say, wherever the cursor is. Both can be switched off in Settings > General.
- **Routines run by themselves:** the Morning Digest and the others start at their time, also a little later when the PC was off, and tell you the result. Write your own: what to do, when, on which days.
- **Phone and PC stay the same:** a phone that was connected once brings its chats and memory to the PC and takes what it is missing, over your own Wi-Fi, with no cloud in between. Deleted chats stay deleted on both.
- **On the phone:** a bar for the home screen (ask, talk, translate), the same choices when you hold the icon, "Ask FULATO" in the menu of marked text in any app, and shared PDFs are really read: their text on Android 15 and newer, the first pages as pictures otherwise.
- **Share an answer as a picture:** five looks, three shapes, any language.
- **Pilot on the phone opens a chat with a person by name:** "Go to WhatsApp and open Rahim" is one step now, for WhatsApp, Telegram and Messages, and "call ..." opens the dialer. The phone asks for the contacts permission the first time a name is used; contacts are read on the phone only.
- Pilot on the phone can do several separate things from one request.

### Improved
- **Every API answers sooner:** the quickest suitable model of each key is chosen by family and version, so new models are picked up by themselves; models think less before short answers; a model that is over its limit or switched off is not asked first again; connections are kept open.
- **Pilot on the phone:** it sends the request while the pause after your words is still running, listens with less waiting, sends smaller sound files, knows your apps ahead of time and asks a second model when the first one is slow.
- **Pilot on the PC:** shorter pause before it acts, Google's current live voice model first, and the quickest model of any key for the other providers.
- Chat answers in the phone app and from Claude on the PC appear word by word.
- **Phone design:** a new side menu with search, chats by day and account; short suggestions that stay on one line; Meetings has the same Home and Back buttons as the other pages.
- **New opening and icon:** the living flower opens its petals and blinks while FULATO starts, on the phone and the PC, in light or dark; the app icon is white with the smiling flower, and follows the phone's own icon colors on Android 13 and newer.
- Less lag: light and dark switch at once on phones, opening a long chat does not animate every message, and menus no longer blur what is behind them on phones.

### Security
- Notes belong to the account that wrote them. Before, every account on the PC could read and delete the owner's notes.
- On a phone with more than one account, chats and memory are kept apart.

### Fixed
- The phone forgot its personal memory and the reply language when the app was closed.
- Autopilot on a phone scrolls as one page.
- Replaced Google voice and picture models that are switched off in January and March 2027.
- The chosen tab on the sign-in page had dark text on blue in light mode.
- Meetings could write the microphone's words into the meeting opened before.

## [1.8.1] - 2026-12-31

### Added
- **Universal Chat File Attachments:** Drag-and-drop or attach PDF, DOCX, PPTX, XLSX, CSV, TXT, and code files directly in chat (`/api/extract-file` on PC + offline text extraction on Android standalone) with clean filename pills in user messages.
- **Rich Markdown, Tables, Syntax Highlighting & Live Artifact Preview:** Full XSS-safe Markdown rendering (headings, lists, blockquotes, responsive GFM tables, inline code pills, color-coded code syntax highlighting with stateful Copy buttons) plus a 1-click sandboxed Live Preview modal for HTML and SVG artifacts with Desktop/Mobile viewport switching and download.
- **Real-Time SSE Token-by-Token Streaming & Universal 16+ Provider Compatibility:** Live SSE token streaming across OpenAI-compatible API providers, reasoning-model parameter adaptation (`o1`/`o3`/`o4`/`gpt-5`), automatic HTTP 400/422 recovery, and `reasoning_content` fallback on both PC and Android.
- **Multi-Thread Chat History, `/` Slash Command Palette, Reply Actions & Quick Starters:** Persistent per-account chat threads (auto-title, pin, search, delete), 12+ keyboard-navigable `/` commands, Copy/Retry/Speak/Save/Export `.md` reply actions, and 1-tap starter pills.
- **Custom Instructions & Saved Prompt Library:** Per-account *"About you"* and *"How FULATO should respond"* instructions injected across PC and Android standalone, plus custom `/slash` prompt templates.
- **Encrypted Device Sync & Hard SOS Lockdown:** AES-256-GCM PBKDF2-SHA256 encrypted export/import sync across devices (`assistant/sync.py`), plus Hard SOS Lockdown (`Ctrl+Shift+Backspace`), tamper-evident HMAC-SHA256 audit log, and CSRF hardening.
- **Hands-Free Live Voice Conversation Mode:** Full-screen luminous Voice Orb (`VoiceLive`) with continuous listen → reply → speak → listen loop and tap-to-interrupt barge-in across desktop and mobile.
- **Live Plugins Hub, Daily Briefing, Compare Models, Live Meeting Copilot & Local Folder Brain:** 1-click OAuth 2.0 + PKCE Plugins Hub (opening cleanly in the system browser with a centered Cancel modal), Daily Briefing & Routines, multi-model Compare Best Answer synthesis, Live Meeting Copilot, Local Folder Brain, E2EE Phone-to-PC remote relay, global `Alt+Space` Quick Bar, Android Share receiver, and editable personal long-term memory.
- **100% Free & Unlimited Default Mode:** Full unlimited access for BYOK (16+ API providers) and offline local AI with optional feature-flagged billing (`FULATO_BILLING_ENABLED=0` by default).

### Improved
- **Flagship Desktop & Mobile UI/UX:** Redesigned Top Bar (`Chat | Pro` segmented switcher, top-bar Settings button, Light/Dark circular ripple View Transition), ChatGPT/Claude-style Left Sidebar (`New chat`, inline search, full-height `Recent chats`, single-row footer, zero duplicate tools with Right Rail), full Light/Dark theme parity on mobile and Pro split-chat, silky spring animations for Settings, and studio-grade layered harmonic Web Audio UI sounds.
- **Assistant & Pilot Accuracy:** Expanded conversation context (`history[-20:]`), first-try multilingual/phonetic comprehension, improved Gemini Live & Android VAD thresholds with audio gain/normalization, 4-turn rolling Android Pilot context, and automatic first-owner localhost admin claim on fresh installs.

## [1.8.0] - 2026-12-28

### Added
- **FULATO Screen Pilot (Windows PC, Web & Android):** Skydive-style live voice and screen assistant powered by real-time Gemini Live WebSocket plus universal support across all 16 configured Free and Paid AI providers, with 33 autonomous desktop/office/media/research/coding tools (`coding_agent`, `web_research`, `read_document`, `create_spreadsheet`, `create_presentation`, `process_media`, `clipboard`, `list_windows`, `snap_window`, `pc_diagnostics`, `build_blueprint`, and more).
- **Full Multi-Monitor Screen Pilot:** Automatically detects and captures all connected displays (including negative-coordinate left/secondary monitors) with per-monitor labeled screenshots and accurate Win32 absolute cursor positioning.
- **Always-On-Top Floating Flower Overlays:** Native Windows WPF DirectX floating FULATO Flower orb and native Android `PilotOverlayService` that stay active over other apps when minimized, with subtle UI sound effects, wake-name configuration, proactive smart advisor suggestions, and an animated API-key setup modal when no key is configured yet.
- **Built-in `build-your-own-x` Engineering Skill & Blueprints:** Bundled complete CC0 1.0 catalog (31 systems, 383 curated tutorials across 42 language labels) with structured architecture blueprints and search tools for both the AI Assistant and Screen Pilot / Coding Agent.
- **Automatic Location & Live Weather Hero:** Automatically detects the user's city and live weather/temperature on PC, Web, and Android standalone, animating the Home Hero sky for rain, thunderstorms (lightning flash & bolt), snow, fog, clouds, clear sun/moon, cold frost shimmer, and warm solar radiance.
- **Pro Mode, Multi-Line Composer & Instant Cancel:** Added desktop Pro Mode toggle (full-screen Chat view + collapsible right Workspace Tools rail when OFF), auto-growing multi-line composer with rotating placeholders, instant Cancel/Stop during generation, direct Video Studio launcher card, and a decluttered TitleBar.

### Improved
- **Ultra-Light API-First Resource Optimization:** Made Ollama, offline speech recognition, offline neural voices, and background-removal warm-up strictly lazy/on-demand in API mode, and automatically evicts idle Ollama VRAM on API-first boot or Online/Auto mode switches so FULATO runs smoothly on low-spec PCs with minimal RAM/CPU and 0 GPU VRAM.

## [1.7.0] - 2026-12-27

### Added
- The window buttons (minimize, maximize, close) are on every page of the desktop app, in the Video Studio and its editor too.
- Video Studio: exports are drawn by FULATO's own engine. There is nothing extra to install, and an NVIDIA, Intel or AMD video card
  helps with the encoding. When it fails in the middle, the processor takes over.
- An export that was interrupted by a crash or a power cut goes on with the parts that are finished.
- Every export is checked before it is called finished: black or frozen pictures, captions that are cut off and sound that is too loud
  are listed with their time.
- Cut to the Beat: one button moves every cut onto the beat of the music.
- Smart Reframe follows the faces in every clip, as a normal keyframe track that can be changed by hand.
- Thumbnail Studio: finds the sharpest moment with an expression and sets your words where they do not cover the face.
- Storyboard: a topic or a script becomes scenes with pictures, spoken words and camera moves, and then a timeline.
- Camera moves: aim at a point of the picture, push in, stay and come back.
- Compound clips hold titles, overlays, sounds and adjustment layers as well.
- My Libraries: choose the folders with your sounds, memes, music and brand files once and use them in every project.
- Looks: save a grade, use it in any project, share it as a file, or match the colors of a reference picture. 50 LUTs are always there.
- 131 text designs in 18 groups, and a library of ready moving graphics whose words and colors you change.
- Packs: looks, LUTs, text designs, effects and motion scenes from other people, from a file or from GitHub.
- Voices for more languages, and your own ElevenLabs or OpenAI voices if you want them. The key stays encrypted on your PC.
- For the admin of a PC: scenes made from code, and Connect AI. Claude Code, Codex, Cursor and other apps edit in the Video Studio while
  you watch; every change can be undone, and one button stops them. The Emergency Stop stops them too.
- For the admin of a PC: notes and approval. A draft can be shown to somebody else as one file or as a link in your own network.
- Autosave every 30 seconds, and a choice of versions after an unexpected end.
- About, in the menu bar of the editor.

### Changed
- A calmer editor: five text sizes, one filled button on each page, and a simple mode (switch off Pro).
- The editor opens faster, and long films need much less memory while they are exported.
- The Fusion page is now called Effects and the Fairlight page Audio.

### Removed
- HyperFrames and its preview. The viewer of the editor and the export use FULATO's own engine.

### Fixed
- The window could be moved only from some places of the top bar, and in the editor not at all. Now it moves from any place of the bar,
  also when the mouse is on a button.
- The progress of an export was missing in the editor while FULATO was still starting, and that export was then marked as stopped.
- The phone asked for a new APK after every update. It now asks only when the Android app itself has changed.
- A project name with an & could run a command while exporting.
- An export could stand still for ever: with the FFmpeg of Chocolatey or Scoop, and when one part of a film took much longer than the
  others. An export that really gets no further now ends by itself and says why.
- Two packs added in the same moment could change places in the list.

## [1.6.0] - 2026-12-23

### Added
- Auto picks the best model for each message. Models can be compared side by side.
- Talking over a spoken answer stops it, and what you said is kept.
- A privacy center: your devices, a copy of your data, backup and restore.
- Web pages and whole folders in the knowledge base, with Index again.
- Ctrl+Alt+J opens a small FULATO window over other programs.
- Reminders and timed tasks have a run history, try again and tell you when they fail; Autopilot goes on where it stopped.
- Development Studio: Python code runs in a locked room without internet or access to your files, and a file can be run and corrected.
- The chat removes the background of a photo by itself, on the phone and on the PC.
- Phone Studio: captions, background removal, sounds, music, stickers, reframe, tracking, retouch, several cameras and smooth slow
  motion run on the phone itself.
- Video Studio: voice translation and 12 more templates.
- Video Studio: eight pages (Media, Photo, Cut, Edit, Fusion, Color, Fairlight, Deliver) with a node engine, color wheels, curves and
  scopes, a mixer with buses, a photo page, script cut, angle switching and camera tracking.
- Video Studio: a menu bar with 14 menus, own keyboard shortcuts, Project Settings and Preferences, in English and Bengali.
- Quick Export and a Deliver page: a saved render queue, MP4, MOV, MKV, WebM, ProRes, DNxHR, AV1, GIF, image sequences and sound files,
  single clips, chapters, subtitles, loudness (the finished job shows what was measured) and 10-bit HDR.
- Clone Tool with checksums, bins, several timelines in a project, Smart Reframe and a synced project folder.
- Video Studio: choose a part of a video or sound before adding it (scissors on a file), and seven ways to place it: insert,
  overwrite, replace, replace with the full part, fit to fill, on top, at the end.
- Video Studio: a record button on every sound track with several takes, a separate microphone file lined up by its sound, one frame
  saved as a picture, and an own window for names.
- Video Studio: files that were moved or deleted are marked, and the Media page finds them again in a folder or puts another file in
  their place. The export names the missing file.
- Subtitles can listen to the video, the audio tracks or both; a voice-over is heard by itself when the video says nothing.
- Video Studio: a Production menu for whole films: script and paper edit, story templates, shot log, cut stages with Picture Lock,
  versions, change list, project password, credits, subtitle rules with SCC files, quality check, rights and cue sheet, review notes,
  marked screeners, turnover to effects and sound, masters and a checked archive.
- Video Studio: broadcast frame rates with drop-frame timecode, interlaced files, film shutter, DPX, 5.1 and 7.1, stems and textless masters.
- Video Studio: a notice when the same project is open or was changed in another window, and bins that can be locked.
- Video Studio: a Creator menu: screen and camera recorder, teleprompter, guest recording, captions that move word by word, short clips
  from a long video, filler and breath removal, private areas covered, bleeps, cuts on the beat, brand kit, own fonts, thumbnails,
  charts, maps, code typing, sound spectrum, notes and puppet pins.
- Video Studio: repairs for uneven frame rates and drifting recorder clocks, De-reverb, De-plosive and de-wind, Mid and side EQ, a phase
  meter and Mono Check.
- Video Studio: command palette (Ctrl+K), macros, a history with branches, a shortcut trainer, panels in their own window, a phone
  preview by QR code, color blindness views, pen pressure and controllers.
- Video Studio: exports in parts that go on after a stop, a file size limit, every shape at once, films from a table, watched folders,
  loops, GIF and WebP, actions after an export, a file check, a storage view and a speed test.
- Video Studio: add-on packs with versions and an effect code editor with live preview.
- A Home button in the same place in every section.
- Glass menus, with a switch in Settings, Appearance.

### Changed
- System status is measured like Task Manager.
- New installs use current versions of PyTorch, Transformers and Diffusers.
- An open page notices an update and offers a refresh.
- Video Studio: new panels and controls; the main video track always stays in view while the other tracks scroll.
- The microphone's check for the name FULATO is much lighter: one short try per language for each phrase.

### Fixed
- An app updated from an older version answers to FULATO too, and the voice says the new name. The old names still work.
- Video Studio: the preview, the PC export and the phone export draw the same picture. Colors, fonts, looks, glow, blur, film styles,
  transitions, text styles, text movements and clip movements were compared one by one.
- Effects reach every clip of a film, and texts stay in front however many clips a film has.
- Linked items move together on the first drag.
- The paused preview shows exactly the wanted frame of a film; about every second step it showed the frame before.
- Media: a found spoken word opens the file at that moment; cutting at the shots keeps start and end movements at the ends.
- The program behind the frame-exact preview ends with FULATO (also when FULATO is ended by force) and with its project, and only one
  runs at a time.
- A new bin, album or sound channel takes the typed name instead of adding it to the old one.
- Notices in the video editor are dark like the editor.
- A new bin made on the Edit page no longer replaces the bins made before.
- An imported cut takes the file its project already uses when two files have the same name.
- The project list says that it is loading and tries again instead of showing "No projects".
- Cutting a clip, text, overlay, sound or adjustment layer no longer changes the picture or the sound: repeating movements, noise,
  particles, keyframe curves, start and end animations and fades go on across the cut. Joining the pieces gives back the original,
  also for pictures on an overlay track.
- Moving the start of a clip, text, overlay, sound or adjustment layer keeps keyframes, tracked paths and noise at their moment, a
  picture can also grow to the left, and a text or overlay that begins with a clip no longer jumps to the next one.
- The second window (Clean Feed, Dual Screen) has its name again.
- A color node after a node with curves no longer turns black.
- The color picker works on a picture that has no node yet, windows can be dragged by their middle, and the clone brush paints.
- Number fields in Deliver and in the settings windows select their value on a click, so typing replaces it.
- Space plays the video right after a project is opened with the keyboard or the mouse.
- A render that Windows interrupts for a moment is tried once more.
- Reminders ring again, and FULATO.exe can be updated safely while it runs.
- HTML in answers and documents can no longer run scripts.
- Starting FULATO no longer opens many terminal windows (18 were counted before, none now).
- Closing FULATO: the window goes at once and the program always ends. It could stay behind and block the next start.
- What is said near the microphone is no longer written to the log file.
- The playhead of the timeline lines up with the clips.

## [1.5.0] - 2026-12-21

### Changed
- The phone without a PC opens the same Video Studio as the PC, with effects, transitions, text styles, sound effects, LUTs,
  speed curves, stabilise and all export formats made on the phone. Tools with large AI models still need a PC.
- New first page for the Video Studio.
- Lighter phone app: full-speed Android build, and the offline model leaves the memory when it is not used.

### Fixed
- Settings on the phone say when the installed Android app is older than the pages inside it.
- Letter-by-letter and curved text keep joined letters together in scripts that need it.

## [1.1.1 to 1.4.0] - up to 2026-12-21

### Added
- Video Studio on the phone without a PC, for every account: videos, pictures, text and music on one timeline, cut, speed,
  volume, looks and fades, then export in 720p or 1080p to the gallery. Everything stays on the phone.
- Online admin on the phone: manage online accounts, the announcement, home screen text and Video Studio for members, with every PC off. It needs an authenticator code and has no access to any PC.
- The PC reads those public settings every 10 minutes. No account or usage data is sent.
- Phones can reach the PC from anywhere through the owner's own Tailscale network: Settings, Phone lists that address first.

### Fixed
- FULATO.apk is signed with one lasting key from this version on, so later versions install over it. Older ones had a new
  key every time: remove the old app once before installing this one.
- An installed update is no longer downloaded again every 30 minutes until the app is restarted.
- With Tailscale, a new Wi-Fi address from the router no longer changes the certificate and disconnects paired phones.

### Changed
- Video Studio is on for every account by default. An admin can still turn it off for customers in Admin, Sign-in.
- Google Play build (`bundleRelease`) leaves out the background wake listener and its foreground-service and boot permissions. Voice input while the app is open is unchanged, and the GitHub APK keeps hands-free listening. Android `versionCode` is now 19.

### Added
- Video Studio 1.3.0: a full timeline editor with several tracks, keyframes, transitions, colour tools, audio mixer,
  graphics and project templates, custom shortcuts, version history, folders, trash and storage tools. Export to
  720p-4K, HEVC, WebM, GIF or sound only, with several shapes in one queue.
- Native Tauri v2 Windows desktop shell (`app/src-tauri/`): ~4.7 MB native WebView2 executable replacing the ~128 MB Electron portable wrapper, with system tray, `Ctrl+Alt+J` global hotkey, single-instance lock, Windows login autostart, Python engine supervisor, and compact macOS-style traffic-light window controls.
- Optional ~25 GB offline AI models: `setup/install.py` now performs a fast ~2-minute core install by default (`--offline` installs all offline models), `assistant/core.py` boots cleanly in API-only mode, and **Settings → General → Offline AI Models** lets admins download individual or full offline packs with live progress.
- Expanded Free & Paid AI provider catalog (`assistant/providers.py`, `app/src/ModelPicker.tsx`): Free APIs (NVIDIA NIM, Google Gemini, Groq, OpenRouter `:free`, GitHub Models, SambaNova Cloud, Cerebras, Mistral, Hugging Face) with a dedicated **Free Models** picker section, plus Paid APIs including native Anthropic Claude (`/v1/messages` with tool calling and vision), OpenAI, DeepSeek, xAI Grok, Perplexity, Together AI, and Fireworks AI.
- Android standalone API-key mode (`app/src/standalone.ts`, `app/src/Connect.tsx`): phone users can chat directly with any Free or Paid API key without a PC (keys and history encrypted on-device with Web Crypto AES-GCM), or pair with their PC over encrypted Wi-Fi.
- Zero-prerequisite 1-click Windows installer: `setup/bootstrap.ps1` and `Install-Assistant.bat` automatically install missing tools (`uv`, `Git`, `Node.js LTS`, `Ollama`, and Python 3.11 via `uv`), `setup/install.py` adds `cryptography`, Desktop/Start Menu shortcuts, and auto-launch on completion.
- Fuzz test (atheris) for the parsers that read any account's text: video requests, document exports and id checks.
  Runs on every pull request and weekly (`.github/workflows/fuzz.yml`).
- Python dependency audit (pip-audit) of every installed package (`setup/requirements-lock.txt`) on every pull
  request and weekly (`.github/workflows/deps-audit.yml`).

### Security
- A cloud account with the same email can no longer sign in as the admin or replace the admin password, and a cloud
  email must be confirmed before it opens a local account.
- No admin password is generated or written down: the owner sets it on the PC.
- Wi-Fi TLS encryption (`HTTPS`/`WSS` on port `8766` when LAN access is enabled) with an auto-generated local ECDSA P-256 certificate (`data/tls/`), SHA-256 fingerprint pinning in the Android app (`MainActivity` WebView and `WakeService`), and Android cleartext traffic blocked outside `localhost`/`127.0.0.1` (audit F2).
- Error messages shown in the app no longer include API keys, tokens or file paths on the PC that a
  provider or library error may contain; the full error stays in the log, with keys hidden there too.

### Changed
- Settings on the phone: one compact design for General, API Keys and Local AI, in both themes. Provider and model details are no longer cut off, each provider shows its key status, and each model shows its state (not downloaded, downloading, active, failed and so on).
- New screenshots with the current logo.

### Fixed
- Settings, API Keys: **Manage** now edits the saved key. Before, updating a provider added it a second time.
- Light theme: the selected model filter, the update notice, switches that are off and pop-up messages were unreadable or invisible.
- Android: the status bar and navigation bar follow the app theme. This part needs the new APK.
- Windows: opening a downloaded `FULATO.exe` before setup was finished opened the `setup` folder in Explorer and closed the app. It now starts the installer.
- Windows: the Close button now exits FULATO completely and stops the engine. Before, it only hid the window to the tray while the engine kept running. The tray menu no longer claims that FULATO starts with Windows.
- Desktop window controls (Minimize, Maximize, Close, and draggable top strip) now appear on the Sign-in, Connect, and loading screens as well as the main window (`app/src/App.tsx`).
- Latency: added a 3 s timeout and 5-minute cooldown to online TTS (`edge-tts`) so offline GPU voices speak immediately instead of stalling 14–16 s per sentence when online TTS disconnects; preloaded Kokoro and flushed streaming speech immediately on `।` / punctuation and shorter first clauses; pre-warmed and stabilized Ollama's `num_ctx` (8192) and static system-prompt prefix for KV-cache reuse; added fast paths for confident speech in STT (`tests/test_latency.py`).
- Word export: text with control characters produced a file Word could not open (found by the fuzz test).
- Document export (Word, Markdown, text) of broken HTML could take minutes; it now takes under a second.
- Item ids with a trailing line break were accepted.

## [1.1.0] - 2026-12-05

### Security
- New installs have public sign-up **closed**. Customers are invited or created by an admin, and the owner can open sign-up in Admin.
- Cross-origin requests are accepted only from the phone app (no more `*`).
- Video export progress is sent only to the account that owns the project.
- Members can check their API keys at most 10 times a minute.
- CI: actions pinned by commit, least-privilege tokens, CodeQL, OpenSSF Scorecard and Dependabot.
- Video Studio: each customer's uploads go to a folder of their own. Customers can no longer add or edit a file by its
  path on the PC, open another account's media by its id, or put another account's media into their own project.
- Build tools: `tar`, `minimatch`, `@electron/asar` and `@electron/universal` raised to fixed versions (npm overrides).
  One moderate advisory is left in `glob` 7, used only by the Squirrel installer step, which FULATO does not build.

### Added
- Every release now ships `SHA256SUMS.txt` and a signed build provenance (`FULATO.intoto.jsonl`, Sigstore).
- `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SUPPORT.md` and this changelog.
- Phase 0 audit report: `docs/AUDIT-2026-12-05.md`.

### Changed
- `main` is protected: changes land through pull requests that pass the tests; no force pushes or deletion.
- Dependency updates: GitHub Actions group, and minor updates of Electron, Vite, React plugin, lucide-react, concurrently.

### Fixed
- An MCP server could not start on a fresh install that had no data folder yet.

## [1.0.2] - 2026-12-05

First public release: Windows desktop app (`FULATO.exe`) and Android app (`FULATO.apk`).
- Voice assistant in all languages, offline or online, with PC control.
- Six workspaces, Autopilot, knowledge base, browser helper, MCP servers, model picker.
- Private accounts: chats, memory, API keys and models are separate for every account.

[Unreleased]: https://github.com/mahbub9179/fulato-ai-assistant/compare/v1.0.2...HEAD
[1.0.2]: https://github.com/mahbub9179/fulato-ai-assistant/releases/tag/v1.0.2
