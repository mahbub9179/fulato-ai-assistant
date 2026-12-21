# FULATO: remaining work, in order

Written 2026-12-21 for the next coding agent (Google Antigravity or any other). Do the tasks **from 1 downwards**.

## Instructions for the agent: read this first

1. The project folder is `C:\Users\MAHBUB\Desktop\Jarvis Ai`. The repository is https://github.com/mahbub9179/fulato-ai-assistant (public, MIT).
2. Read `AGENTS.md` completely before you change anything. Its rules win over this list.
3. Start from the branch **`phone-studio`** (`git checkout phone-studio`). It holds the newest work and is **not** merged into `main`. Do not start from `main`, or you will build things again that exist.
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

- **Version 1.4.0 is released** for Windows and Android, with automatic updates, online admin and one lasting Android signing key.
- Video Studio on the PC: roadmap items 1 to 29 in `docs/studio-roadmap.md`.
- On `phone-studio`, not released yet:
  - The phone without a PC now opens the **same Video Studio as the PC** (the small separate phone editor is gone).
  - New first page for the Studio.
  - Lighter phone app: full-speed APK build, the offline model leaves memory when idle, no live blur.
  - Made on the phone itself: cut, text, filters, effects, transitions, export (MP4, HEVC, WebM, GIF, sound), 45 voice effects, equalizer, noise removal, loudness, LUT, speed curves, reverse, freeze, stabilise, motion blur, remove flicker, colour match, beat sync, green screen.

**Files of the phone Studio:** `app/src/phoneStudioApi.ts` (answers the same `/api/video/...` calls as the PC engine), `phoneRender.tsx` (draws and exports), `phoneAudio.ts` (mixing), `voiceDsp.ts` + `voiceWorklet.ts` + `phoneVoice.ts` (sound effects), `phoneMake.ts` (reverse, stabilise and so on), `phoneGif.ts`. Screens: `Studio.tsx`, `Editor.tsx`. `phoneOnly()` in `Editor.tsx` tells whether there is no PC.

---

## Part A. Finish and release the phone Studio (first)

### 1. Test on a real Android phone (needs the owner)
Everything so far was tested in Chrome at phone size, not on a phone.
- Install the test APK (`release\FULATO-1.4.0-test.apk`, signed with the lasting key, so it installs over 1.4.0).
- Check: open the Studio, import a phone video, cut, add text, filter, transition and voice effect, play, export at 720p and 1080p.
- Check that the video appears in the Gallery (Movies/FULATO), pictures and GIFs in Pictures/FULATO, sound in Music/FULATO, and that Share opens.
- Check speed and heat on a video of 3 minutes or more, and an incoming call or screen lock during export.
- **Done when:** each point has PASSED or a fixed bug behind it.

### 2. Old projects from the first phone editor
Version 1.4.0 stored phone projects in another shape. `bringOld()` in `phoneStudioApi.ts` moves them to the new one but is **not tested**.
- Make a project with 1.4.0 (or write one into IndexedDB `fulato-phone-studio`, store `projects`), then open the new version.
- **Done when:** old projects open with their clips, text and music, and nothing is deleted.

### 3. Studio on the phone: remaining checks through the screen
Test by tapping, not only by code: folders, rename, trash, restore, version history, storage clean-up, the 9:16 + 1:1 + 16:9 export queue, compound clips, a project used as a clip, LUT import, green screen, camera recording, keyframes, light theme.
- **Done when:** no button is dead and no text cuts off at 360, 390 and 430 px.

### 4. Touch wording and small layout points
- Some hints still speak of mouse and keyboard ("double-click", "Click", "Ctrl+Z", "Point to preview"). Show touch wording when there is no mouse.
- Search `app/src/Editor.tsx` for "on this PC" and make sure none of it can appear on a phone without a PC.
- **Done when:** a phone user never reads an instruction that a phone cannot do.

### 5. The PC version still works as before
`voice_fx.json` is now shared by PC and phone, letter-by-letter text was changed in `studio.py`, and the first page is new.
- Restart the engine, open the Studio on the PC, and test: the new first page, one export with letter-by-letter text in a script with joined letters (for example Hindi, Arabic), one voice effect, one LUT.
- **Done when:** the exports look and sound right and all unit tests pass.

### 6. Release the next version (needs the owner's yes)
- Merge `phone-studio` through a pull request with a green `tests` check.
- Raise the version in: `app/package.json`, `Cargo.toml`, `Cargo.lock`, `tauri.conf.json`, `app/android/app/build.gradle` (`versionName`, and `versionCode` 23), `assistant/updater.py`. Update `CHANGELOG.md`.
- After the release: check the SHA-256 sums, and tell the owner to install the new APK once (the faster build and the wider save formats are in the APK, not in the automatic web update).

---

## Part B. Tools that still need a PC when used on the phone

These show "needs FULATO on a PC" now. Do them in this order. Models must be free, open source, downloaded only when the user asks, and checked by SHA-256.

### 7. Music and sound library on the phone
The PC makes 448 music tracks and 288 sounds itself (`assistant/asset_packs.py`). Offer them on the phone as small packs to download (for example files of a GitHub release), with size and checksum shown.

### 8. Sticker packs on the phone
The same for the open-licence sticker packs. The built-in stickers work already.

### 9. Automatic captions on the phone
A small Whisper model on the device (whisper.cpp or ONNX in WebAssembly/WebGPU), with progress and cancel. It must return the same shape as `studio_ai._captions`, so the caption screens work unchanged.

### 10. Remove background on the phone
MediaPipe selfie segmentation is small enough for people. Keep BiRefNet on the PC for the best quality.

### 11. Auto reframe, face/object tracking and face retouch on the phone
MediaPipe Tasks (face detector, face landmarks) for reframe, "Follow face" and skin smoothing. A simple template tracker for "Follow object".

### 12. Text to speech in the phone Studio
Put the phone's own voice, or a small on-device voice, on the timeline as a sound.

### 13. Smaller phone tools
Multicam sync by sound, smooth slow motion (in-between frames), voice and music apart. Leave AI remove, AI expand, AI video and upscale on the PC: they need a graphics card.

---

## Part C. Security and reliability

### 14. Safe Code Execution (high priority)
`run_command` in `assistant/tools.py` runs as the Windows user after approval. There is no sandbox.
- Run code in an isolated place (Windows Sandbox, WSL or a locked-down container) with limits for time, memory, files and network.
- Then add the loop: run, test, fix, repeat, with a clear stop.
- **Done when:** code in the sandbox cannot read `data/` or the user's own files, with tests that prove it.

### 15. Updating a running FULATO.exe
The updater does not replace `FULATO.exe` while it runs. Finish the update at the next start, check the checksum first, and keep the old file for going back.

### 16. Sign the Windows program (needs the owner: costs money or an application)
`FULATO.exe` has no code-signing certificate, so Windows shows a warning. SignPath Foundation offers free signing for open-source projects. Never tell users to switch the warning off.

### 17. Known weaknesses in Python packages
`torch 2.6.0`, `transformers 4.46.3` and `diffusers 0.29.0` are held back by `chatterbox-tts 0.1.2`. Move to a newer or other voice-copy package, then test voices on the graphics card. Rebuild `.venv` on the latest Python 3.11 for `soupsieve`. Details: `AGENTS.md`, section 7.

### 18. GitHub security alerts
Go through the open Dependabot and CodeQL alerts (in particular `Workspace.tsx`). Fix real ones and dismiss others only with a written reason.

### 19. Capacitor 9
Dependabot pull requests 4, 5 and 6: a large upgrade. Migrate the Android project on its own branch and test on a phone.

### 20. Out-of-date security test, SBOM and licences
Update `tests/live_security.py` for closed sign-up. Add an SBOM and an automatic licence check in CI.

### 21. Keys on Mac and Linux
API keys are sealed with Windows DPAPI only. Add Keychain and Secret Service through `keyring`, with a safe move and no loss of keys.

---

## Part D. The rest of the app

### 22. Check all six workspaces
Write, Docs, Code, Research, Apps and Visual: test each one with a real task, an error, and a wrong file. Also check every screen at 320, 360, 390, 430, 768, 1024, 1280, 1366, 1440, 1768 and 1920 px.

### 23. Autopilot
Add retry, a time limit per step, and a clear message when a step fails.

### 24. Automation history
Reminders and schedules work, but there is no run history, retry limit or failure alert.

### 25. Privacy centre
One page with sessions, data export, backup and restore. Test a restore on a copy, never on real data.

### 26. Compare models side by side
One question to several models, with the answers next to each other.

### 27. Interrupt by speaking
Stop the voice answer when the user starts to talk.

### 28. Desktop overlay
A small window over other programs, opened by the hotkey. Today the hotkey opens the main window.

### 29. Knowledge base
Test adding folders and websites, and add a button to index again.

### 30. Post to YouTube and social media
Only through official APIs, with the owner's own account and approval before each post. Do not store passwords.

### 31. Old name
`config/assistant.json` still holds the old name "MAHBUB", which is also the wake name. Change it to FULATO carefully, and keep the old wake name working.

### 32. Studio extras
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
