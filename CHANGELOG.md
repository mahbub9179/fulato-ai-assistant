# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Security
- New installs have public sign-up **closed**. Customers are invited or created by an admin, and the owner can open sign-up in Admin.
- Cross-origin requests are accepted only from the phone app (no more `*`).
- Video export progress is sent only to the account that owns the project.
- Members can check their API keys at most 10 times a minute.
- CI: actions pinned by commit, least-privilege tokens, CodeQL, OpenSSF Scorecard and Dependabot.

### Added
- `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SUPPORT.md` and this changelog.
- Phase 0 audit report: `docs/AUDIT-2026-12-05.md`.

### Fixed
- An MCP server could not start on a fresh install that had no data folder yet.

## [1.0.2] - 2026-12-05

First public release: Windows desktop app (`FULATO.exe`) and Android app (`FULATO.apk`).
- Voice assistant in all languages, offline or online, with PC control.
- Six workspaces, Autopilot, knowledge base, browser helper, MCP servers, model picker.
- Private accounts: chats, memory, API keys and models are separate for every account.

[Unreleased]: https://github.com/mahbub9179/fulato-ai-assistant/compare/v1.0.2...HEAD
[1.0.2]: https://github.com/mahbub9179/fulato-ai-assistant/releases/tag/v1.0.2
