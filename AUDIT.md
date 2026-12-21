# Fulato Editor audit

Date: 2026-12-18. Checked by running the app on localhost (admin account), with a 4K portrait clip (2160×3840, 30 s) and a 720p portrait clip (720×1280, 20 s).
Screenshots are in `docs/audit/` and stay on this PC: they show personal footage, so git ignores them.

- [Edit workspace](docs/audit/editor-edit.jpg)
- [Grid, Safe Zone, AI Tools panel](docs/audit/editor-grid-safe-ai.jpg)
- [Color inspector](docs/audit/editor-color.jpg)
- [Auto remove background result, 4K clip](docs/audit/cutout-4k-person.png)

**Status meanings**
- **Working:** tested end to end in the running app.
- **Partial:** works, but less than the brief asks for.
- **Missing:** not built yet.
- **Not tested:** built, but not checked in the running app.

## Architecture (kept)

| Part | Status | Notes |
|---|---|---|
| Local engine (Python, FastAPI, ffmpeg, GPU) | Working | All processing runs on this PC and is free. The brief prefers in-browser WASM, but the engine is faster (it uses the RTX GPU) and already works, so it stays. |
| Accounts and login | Working | Kept on purpose: the project rules forbid changing authentication. Editing needs no paid plan. |
| Export (HyperFrames HTML to MP4) | Working | The preview's transforms, keyframes, blend modes and crop are written into the export composition. A full render was not re-run in this audit. |

## Header

| Item | Status | Notes |
|---|---|---|
| Home button, undo and redo | Working | |
| Editable project name, autosave indicator | Working | New projects are now called "Untitled project". Projects made from an upload keep the file name. |
| Workspace tabs (Edit, Color, Audio mixer, Captions) | Partial | They switch the left library and the inspector. There is no separate Color workspace with scopes or audio mixer layout yet (Phases B and C). The duplicate "AI Tools" top tab was removed. |
| Preview, Export buttons | Working | |
| Crash recovery, recent-projects menu, project templates in the header | Missing | Recent projects are on the Studio home page. |

## Left rail (asset libraries)

| Item | Status | Notes |
|---|---|---|
| Media: import (file picker, drag and drop), search, All/Video/Audio, sort, 2-column thumbnails, duration and resolution badges, + insert at playhead | Working | The "file name on this PC" box was removed. |
| Media: folders/bins, Stock tab, automatic 4K proxies | Missing | |
| Audio | Partial | Shows your own imported audio only. There is no royalty-free library yet. |
| Text: Add text and 8 style presets | Working | Phase D asks for 100+. |
| Captions: Auto captions (Whisper, local) | Working | Tested in earlier work, not again in this audit. Bengali speech was not tested here. |
| Effects: 4 toggles and camera movement | Partial | Phase E asks for 150+ GPU effects. |
| Transitions | Working | 8 kinds. Phase E asks for 80+. |
| Filters: looks and templates | Working | 17 looks. Phase E asks for 100+. |
| Stickers: 24 emoji and your own pictures | Partial | Phase E asks for 1000+. |
| AI Tools: Auto remove background | Working | BiRefNet-lite (MIT), downloaded on request and checked with SHA-256. 30 s of 4K takes 68 s on the GPU. The output is limited to 1280 px. |
| AI Tools: chroma key, Clean voice, Auto reframe, Cut to the beat | Working | |

## Preview

| Item | Status | Notes |
|---|---|---|
| Fake phone or monitor frame | Removed | |
| Safe Zone (9:16 and 16:9 bands; title and action safe for all ratios) | Working | |
| Grid (thirds and centre cross) | Working | New. |
| Zoom (Fit, 50%, 100%), timecode | Working | |
| Stereo meter: L/R, labels from 0 to −48 dB, peak hold, clip light | Working | Was cut off before. |
| Transport, Loop, Snapshot, Fullscreen | Working | |
| Quality selector (Full, Half, Quarter) | Missing | |

## Inspector

| Item | Status | Notes |
|---|---|---|
| Transform: scale, X/Y, rotate, flip, rotate 90° | Working | Keyframes tested: 1.0 → 1.5 → 2.0. |
| Opacity and blend modes (4) | Working | |
| Crop and mask (rectangle or circle) | Partial | No feather, no invert, no more shapes. |
| Speed presets, Reverse, Freeze frame | Working | There is no speed curve or ramp. |
| Stabilize, Auto color, Clean voice, Blurred background | Working | |
| Animation: camera movement and transition in | Working | There are no in/out/loop animation presets for clips yet. |
| Keyframe curve editor with easing | Missing | Keyframes move in a straight line. |
| Anchor point; adjustment layers | Missing | |
| Text and audio inspectors | Working | |

## Timeline

| Item | Status | Notes |
|---|---|---|
| Ruler labels hidden under the playhead timecode | Fixed | |
| Taller timeline that you can drag to resize (keyboard too, size remembered) | Working | New. |
| Fixed tracks T1, O1, V1, A1 with lock, mute and hide | Working | The brief asks for unlimited tracks, rename, solo and reorder: Missing. |
| Filmstrip, waveforms on audio clips | Working | Waveforms on the sound of video clips, and unlink audio: Missing. |
| Snap, split (one track or all tracks), Q/W trim, delete, drag-and-drop | Working | |
| Ripple edit, slip/slide, multi-select, group, markers, copy/paste, minimap | Missing | |
| Undo and redo | Working | Capped at 100 steps, not unlimited. |

## Other

| Item | Status | Notes |
|---|---|---|
| Ctrl+K command palette, custom shortcuts, onboarding tour | Missing | |
| Light theme | Partial | The editor forces its dark palette. |
| Export formats other than MP4; SRT export | Missing | Phase A. |
| Color grading tools (curves, HSL, wheels, scopes, LUT import) | Missing | Phase B. Basic sliders and 17 looks exist. |
| Pro audio (mixer, EQ, compressor, LUFS, ducking) | Missing | Phase C. Noise cleaning exists. |
| Bengali fonts and shaping in export | Not tested | Phase D. |
| Voice-over recording | Not tested | There is no microphone in the test browser. |
