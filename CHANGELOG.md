# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Zero-prerequisite 1-click Windows installer: `setup/bootstrap.ps1` and `Install-Assistant.bat` automatically install missing tools (`uv`, `Git`, `Node.js LTS`, `Ollama`, and Python 3.11 via `uv`), `setup/install.py` adds `cryptography`, Desktop/Start Menu shortcuts, and auto-launch on completion, and `FULATO.exe` (`app/electron/main.js`) self-bootstraps into `%LOCALAPPDATA%\FULATO` on fresh PCs.
- Fuzz test (atheris) for the parsers that read any account's text: video requests, document exports and id checks.
  Runs on every pull request and weekly (`.github/workflows/fuzz.yml`).
- Python dependency audit (pip-audit) of every installed package (`setup/requirements-lock.txt`) on every pull
  request and weekly (`.github/workflows/deps-audit.yml`).

### Security
- Wi-Fi TLS encryption (`HTTPS`/`WSS` on port `8766` when LAN access is enabled) with an auto-generated local ECDSA P-256 certificate (`data/tls/`), SHA-256 fingerprint pinning in the Android app (`MainActivity` WebView and `WakeService`), and Android cleartext traffic blocked outside `localhost`/`127.0.0.1` (audit F2).
- Error messages shown in the app no longer include API keys, tokens or file paths on the PC that a
  provider or library error may contain; the full error stays in the log, with keys hidden there too.

### Fixed
- Desktop window controls (Minimize, Maximize, Close to tray, and draggable top strip) now appear on the Sign-in, Connect, and loading screens as well as the main window (`app/src/App.tsx`).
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
