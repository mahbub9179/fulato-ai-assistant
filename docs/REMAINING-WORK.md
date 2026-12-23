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

## What is finished (do not build again)

- **Version 1.5.0** for Windows and Android, with automatic updates, online admin, one lasting Android signing key and the phone Studio below. Check the GitHub releases page to see that it is published.
- Video Studio on the PC: roadmap items 1 to 29 in `docs/studio-roadmap.md`.
- New in 1.5.0:
  - The phone without a PC now opens the **same Video Studio as the PC** (the small separate phone editor is gone).
  - New first page for the Studio.
  - Lighter phone app: full-speed APK build, the offline model leaves memory when idle, no live blur.
  - Made on the phone itself: cut, text, filters, effects, transitions, export (MP4, HEVC, WebM, GIF, sound), 45 voice effects, equalizer, noise removal, loudness, LUT, speed curves, reverse, freeze, stabilise, motion blur, remove flicker, colour match, beat sync, green screen.

**Files of the phone Studio:** `app/src/phoneStudioApi.ts` (answers the same `/api/video/...` calls as the PC engine), `phoneRender.tsx` (draws and exports), `phoneAudio.ts` (mixing), `voiceDsp.ts` + `voiceWorklet.ts` + `phoneVoice.ts` (sound effects), `phoneMake.ts` (reverse, stabilise and so on), `phoneGif.ts`. Screens: `Studio.tsx`, `Editor.tsx`. `phoneOnly()` in `Editor.tsx` tells whether there is no PC.

---

## Part A. Finish and release the phone Studio (first)

### 1. Test on a real Android phone (needs the owner)
Everything so far was tested in Chrome at phone size, not on a phone.
- Install `FULATO.apk` from the newest GitHub release. It installs over 1.4.0; an app older than 1.4.0 has another signing key and must be removed once, which clears its data on the phone.
- Look in the phone's Settings, Apps, FULATO for the real version. The number inside FULATO is the version of its pages.
- Check: open the Studio, import a phone video, cut, add text, filter, transition and voice effect, play, export at 720p and 1080p.
- Check that the video appears in the Gallery (Movies/FULATO), pictures and GIFs in Pictures/FULATO, sound in Music/FULATO, and that Share opens.
- Check speed and heat on a video of 3 minutes or more, and an incoming call or screen lock during export.
- **Done when:** each point has PASSED or a fixed bug behind it.

### 2. Old projects from the first phone editor: done 2026-12-21
Projects written in the 1.4.0 shape opened and exported in Chrome with their clips, text and music, and the old copies stayed. Look at it once more on a real phone.

### 3. Studio on the phone: remaining checks through the screen: done 2026-12-22
every screen tapped through at 360, 390 and 430 px in the browser phone mode (not on a real phone); the Studio is dark in both themes
Test by tapping, not only by code: folders, rename, trash, restore, version history, storage clean-up, the 9:16 + 1:1 + 16:9 export queue, compound clips, a project used as a clip, LUT import, green screen, camera recording, keyframes, light theme.
- **Done when:** no button is dead and no text cuts off at 360, 390 and 430 px.

### 4. Touch wording and small layout points: done 2026-12-22
Touch screens get their own wording in the editor. *Before:*
- Some hints still speak of mouse and keyboard ("double-click", "Click", "Ctrl+Z", "Point to preview"). Show touch wording when there is no mouse.
- Search `app/src/Editor.tsx` for "on this PC" and make sure none of it can appear on a phone without a PC.
- **Done when:** a phone user never reads an instruction that a phone cannot do.

### 5. The PC version: look at it once through the screen: done 2026-12-22
One LUT export made from a project on the test engine (signed in, separate data): colours changed as the LUT says. The Studio's first page and editor were clicked through at 1440 and 390 px. Still open: Arabic letters one by one do not join
A PC export with Hindi letter-by-letter text and a voice effect passed on 2026-12-21, called from code. Not done: the new first page and one LUT export in the signed-in app on the PC. Arabic letters shown one by one do not join; decide whether such text should appear word by word.

### 6. Release 1.6.0: done if the GitHub releases page shows v1.6.0
For the next release raise the version in `app/package.json`, `app/package-lock.json`, `Cargo.toml`, `Cargo.lock`, `tauri.conf.json`, `app/android/app/build.gradle` (`versionName`, and `versionCode` one higher than 25) and `assistant/updater.py`, and update `CHANGELOG.md`. It needs the owner's yes.

---

## Part B. Tools that still need a PC when used on the phone

These show "needs FULATO on a PC" now. Do them in this order. Models must be free, open source, downloaded only when the user asks, and checked by SHA-256.

### 7. Music and sound library on the phone: done 2026-12-22
All 288 sounds and 448 music tracks are made on the phone itself from their recipes, so nothing is downloaded. Listened to and added to a timeline in Chrome at 390 px. *Before:*
The PC makes 448 music tracks and 288 sounds itself (`assistant/asset_packs.py`). Offer them on the phone as small packs to download (for example files of a GitHub release), with size and checksum shown.

### 8. Sticker packs on the phone: done 2026-12-22
Each file is checked by SHA-256 and kept on the phone. One pack downloaded in Chrome at 390 px. *Before:*
The same for the open-licence sticker packs. The built-in stickers work already.

### 9. Automatic captions on the phone: done 2026-12-22
Whisper base (74 MB, asked for first) in WebAssembly. 14 seconds of English speech gave 12 right captions but one word ("for" instead of "four"). Bengali accuracy is **not measured**; the screen says it is weaker. *Before:*
A small Whisper model on the device (whisper.cpp or ONNX in WebAssembly/WebGPU), with progress and cancel. It must return the same shape as `studio_ai._captions`, so the caption screens work unchanged.

### 10. Remove background on the phone: done 2026-12-22
U2-Netp on the phone, up to 90 seconds, with sound kept; exported as MP4 in Chrome. *Before:*
MediaPipe selfie segmentation is small enough for people. Keep BiRefNet on the PC for the best quality.

### 11. Auto reframe, face/object tracking and face retouch on the phone: done 2026-12-22
YuNet for faces, a template tracker for objects, WebGL for retouch. Checked in Chrome at 390 px. *Before:*
MediaPipe Tasks (face detector, face landmarks) for reframe, "Follow face" and skin smoothing. A simple template tracker for "Follow object".

### 12. Text to speech in the phone Studio: code written, needs a real phone 2026-12-22
Uses the phone's own voices through the new DeviceVoice plugin. The Java compiles, but it was **never run on a phone**, and it needs a new APK. *Before:*
Put the phone's own voice, or a small on-device voice, on the timeline as a sound.

### 13. Smaller phone tools: done 2026-12-22
Multicam and smooth slow motion work on the phone. Voice and music apart stays on the PC with AI remove, expand, video and upscale. *Before:*
Multicam sync by sound, smooth slow motion (in-between frames), voice and music apart. Leave AI remove, AI expand, AI video and upscale on the PC: they need a graphics card.

---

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

### 32. Studio extras: done 2026-12-22
Captions, Voice translation: what is said is translated and spoken on the PC in English, Bengali, Hindi, Spanish, French, Italian or Portuguese at the same moments. Tried from English to Spanish and Bengali on screen, exported and heard back. 12 more project templates (23 in all). Not on the phone
- Automatic voice translation (speech in one language, voice out in another).
- More template packs.

---

## Part E. Only the owner can do these

- 33. Connect a real phone for task 1.
- 34. Say yes before a push to GitHub, a merge or a release.
- 35. CII badge: sign in at bestpractices.dev and register the project.
- 36. A second person who reviews pull requests (the OpenSSF score stays lower without one).
- 37. A GitHub token for the Criticality Score tool (optional).

## Before you stop

Commit, run the tests, tick the finished tasks here, add a work-log row to `AGENTS.md`, and tell the owner what is done, what is not, and what was not tested.
