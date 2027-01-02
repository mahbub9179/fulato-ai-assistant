# FULATO: remaining work, in order

Written 2026-12-21 for the next coding agent (Google Antigravity or any other). Do the tasks **from 1 downwards**.

## Instructions for the agent: read this first

1. The project folder is `C:\Users\MAHBUB\Desktop\Jarvis Ai`. The repository is https://github.com/mahbub9179/fulato-ai-assistant (public, MIT).
2. Read `AGENTS.md` completely before you change anything. Its rules win over this list.
3. Update `main` first (`git checkout main`, `git pull`) and make a new branch from it for your work. If version 1.5.0 is not in `main` yet, start from the branch `phone-studio` instead.
4. Before each task, search the code. If the task is already done, write that down and go to the next one.
5. Finish one task at a time: build it, test it in the running app at phone size (390 px) and desktop size (1440 px), run the unit tests, commit, tick it here, and add a row to the work log in `AGENTS.md`.
6. **Never** push to `main`, force-push, publish a release or delete user data in `data/`. Pushing a branch or releasing needs the owner's yes each time.
7. **Never** type, generate, print or commit a password, API key, token, authenticator code or keystore file. The owner enters those personally.
8. Text in the app, docs and commits is in English. No AI credit lines in commits. Git author: `mahbub9179 <mahbub9179@users.noreply.github.com>`.
9. Report only what you really tested. Do not say "works on a phone" unless a real phone was used.
10. Do not commit `config/assistant.json` or `FULATO_CLAUDE_CODE_INITIAL_HANDOVER_REPORT.md`; those local changes are not part of this work.

**Commands (PowerShell, from the project folder)**

```
$env:PYTHONPATH="."; .venv\Scripts\python -m unittest discover -s tests -p "test_*.py"
cd app; npm run build
```

## Part C. Security and reliability

### 14. Safe Code Execution (high priority): done 2026-12-22
assistant/sandbox.py runs Python in a Windows AppContainer with limits; Development Studio has Run safely and Fix and run again (at most 5 runs); the chat has the run_python tool
`run_command` in `assistant/tools.py` runs as the Windows user after approval. There is no sandbox.
- Run code in an isolated place (Windows Sandbox, WSL or a locked-down container) with limits for time, memory, files and network.
- Then add the loop: run, test, fix, repeat, with a clear stop.
- **Done when:** code in the sandbox cannot read `data/` or the user's own files, with tests that prove it.

### 15. Updating a running FULATO.exe: done 2026-12-22
The new FULATO.exe is checked against SHA256SUMS.txt and put in place at once, also while the old one runs (renamed to FULATO.old.exe); if Windows refuses, the next start finishes it after checking again. Going back: python -m assistant.updater restore-exe. A release without checksums is refused. Not tried with a real new release
The updater does not replace `FULATO.exe` while it runs. Finish the update at the next start, check the checksum first, and keep the old file for going back.

### 16. Sign the Windows program (needs the owner: costs money or an application)
`FULATO.exe` has no code-signing certificate, so Windows shows a warning. SignPath Foundation offers free signing for open-source projects. Never tell users to switch the warning off.

### 17. Known weaknesses in Python packages: done 2026-12-22
New installs get torch 2.14.1, transformers 5.27.1, diffusers 0.43.0 without chatterbox-tts; pip-audit goes from dozens of advisories to one (pillow, no fix yet, not used). Tested in a separate environment on the RTX 3090 Ti: Bengali and English voice, listening, background removal, voice/music apart give the same results, all 217 unit tests pass. The owner's own .venv was not changed; steps in AGENTS.md section 7
`torch 2.6.0`, `transformers 4.46.3` and `diffusers 0.29.0` are held back by `chatterbox-tts 0.1.2`. Move to a newer or other voice-copy package, then test voices on the graphics card. Rebuild `.venv` on the latest Python 3.11 for `soupsieve`. Details: `AGENTS.md`, section 7.

### 18. GitHub security alerts: partly 2026-12-22
Real fault found and closed: HTML in an AI answer or saved document could run a script in the Writing and Research workspaces (shown live before, blocked after, with DOMPurify). The alert list itself needs the owner's GitHub login
Go through the open Dependabot and CodeQL alerts (in particular `Workspace.tsx`). Fix real ones and dismiss others only with a written reason.

### 19. Capacitor 9: partly 2026-12-22
Looked at, not upgraded. Capacitor 9.2.0 needs Android SDK 37, the Android Gradle plugin 9.4, a new Gradle and at least Android 8 (now Android 7), so some old phones would lose the app: the owner decides that, and it needs a real phone to test. Capacitor 8 still gets updates (8.7.1), so nothing is urgent
Dependabot pull requests 4, 5 and 6: a large upgrade. Migrate the Android project on its own branch and test on a phone.

### 20. Out-of-date security test, SBOM and licences: done 2026-12-22
tests/live_security.py now starts its own throw-away engine (tests/throwaway_engine.py), so it cannot touch data/ or the emergency stop: 81 of 81 checks pass. docs/sbom.cdx.json lists all 782 parts with licences; setup/sbom.py --check runs in deps-audit.yml (the CI job itself has not run yet)
Update `tests/live_security.py` for closed sign-up. Add an SBOM and an automatic licence check in CI.

### 21. Keys on Mac and Linux: done 2026-12-22
assistant/secure.py: with the optional keyring package, values are encrypted with a key from Keychain or Secret Service; a locked or missing keychain never loses a key. Tested with a pretend keychain, not on a real Mac or Linux PC
API keys are sealed with Windows DPAPI only. Add Keychain and Secret Service through `keyring`, with a safe move and no loss of keys.

---

## Part D. The rest of the app

### 22. Check all six workspaces: done 2026-12-22
All six workspaces were given a real task, an error and a wrong file on a throw-away engine; every screen was measured in Chrome at 320, 390, 768, 1024, 1440, 1768 px. Fixed: Admin bar cut off at 768 px and unreadable tab in the light theme, crowded Translate bar, damaged files now get a clear message without a folder path
Write, Docs, Code, Research, Apps and Visual: test each one with a real task, an error, and a wrong file. Also check every screen at 320, 360, 390, 430, 768, 1024, 1280, 1366, 1440, 1768 and 1920 px.

### 23. Autopilot: done 2026-12-22
A step that hits an error or takes over 4 minutes is tried once more, never after it already sent or changed something; Try again goes on from the first step that is not done; the reason is shown
Add retry, a time limit per step, and a clear message when a step fails.

### 24. Automation history: done 2026-12-22
Settings, Tasks, History, Runs: every run with its result, at most 3 tries, an alert when it fails, Run again. Fixed two faults of the released app: reminders and alarms never rang on the PC, and timed tasks set on the screen never ran
Reminders and schedules work, but there is no run history, retry limit or failure alert.

### 25. Privacy centre: done 2026-12-22
Settings, Privacy: signed-in devices with Sign out, a ZIP of the account's own data, and for the owner on the PC a checked backup (optional password) and restore. A restore is applied at the next start, copies what it replaces, and puts everything back if one file fails. Restores were tried only on throw-away data
One page with sessions, data export, backup and restore. Test a restore on a copy, never on real data.

### 26. Compare models side by side: done 2026-12-22
Model menu, Compare models: one question to 2 to 4 models, answers and seconds next to each other, Use in chat. Models on the PC run one after the other, online ones together. Tried with qwen2.5-coder:32b and qwen3.8:27b
One question to several models, with the answers next to each other.

### 27. Interrupt by speaking: partly 2026-12-22
Talking over a spoken answer stops it at once and what was said becomes the next command; Stop now also cuts a sentence in the middle. Tested with the real speech models on recorded voices mixed with FULATO's own voice (6 of 6), not yet with a real microphone and loudspeakers in a room. Can be turned off in Settings
Stop the voice answer when the user starts to talk.

### 28. Desktop overlay: done 2026-12-22
Ctrl+Alt+J opens a small window over other programs (app/src/Quick.tsx, toggle_quick_window in lib.rs) and listens; Esc or the same keys hide it. The hotkey had not been registered since v1.2.15 and works again. Real window tried with an isolated debug build: opens with the main window minimized, stays on top, hides, and closing the main window ends the program. Not tried: the release build
A small window over other programs, opened by the hotkey. Today the hotkey opens the main window.

### 29. Knowledge base: done 2026-12-22
Documents, Ask all files: add a web page (public internet only), add a folder, Index again. Tried in Chrome with a Wikipedia page and a folder
Test adding folders and websites, and add a button to index again.

### 30. Post to YouTube and social media
Only through official APIs, with the owner's own account and approval before each post. Do not store passwords.

### 31. Old name: done 2026-12-22
The name is FULATO; it answers to Fulato and still to every old wake word (tests/test_dub.py)
`config/assistant.json` still holds the old name "MAHBUB", which is also the wake name. Change it to FULATO carefully, and keep the old wake name working.

## Part E. Only the owner can do these

- 33. Connect a real phone for task 1.
- 34. Say yes before a push to GitHub, a merge or a release.
- 35. CII badge: sign in at bestpractices.dev and register the project.
- 36. A second person who reviews pull requests (the OpenSSF score stays lower without one).
- 37. A GitHub token for the Criticality Score tool (optional).

## Before you stop

Commit, run the tests, tick the finished tasks here, add a work-log row to `AGENTS.md`, and tell the owner what is done, what is not, and what was not tested.
