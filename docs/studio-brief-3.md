Expand Fulato Studio with the next wave of production, creator-focused, recording, audio-repair, UX speed, export automation, and extensibility tools. All core NLE pages, top menus, settings dialogs, export system, and foundational film-editing workflows are already built—focus this pass strictly on the capabilities below.

### Design & Engineering Requirements
- **Visual Style:** Keep Fulato Studio's clean, sharp, modern dark charcoal interface with subtle Apple-inspired transparent glassmorphism on dropdowns, floating panels, and modals. Avoid generic neon AI styles, heavy gradients, cramped horizontally scrolling tab bars, or oversized rounded cartoon styling.
- **Responsive & Cross-Platform:** Support wide desktop monitors and compact/mobile viewports where applicable (with native 16:9 YouTube and 9:16 Reels/Shorts/TikTok workflows) and auto-map modifier keys (`Ctrl` on Windows/Linux, `Cmd` on macOS).
- **Wiring & Modular Adapters:** Wire every UI toggle, timeline action, preset, and persistence setting to real state with full Undo/Redo support. For OS-, GPU-, network-, FFmpeg-, or AI-dependent engines (capture devices, VFR transcoding, AI lip-sync/outpainting/eye-contact, NDI/SRT/RTMP, GLSL/WGSL compilation, cloud webhooks, chunked encoding), build full UI controls, config persistence, and clean pluggable adapter/bridge interfaces with clear non-blocking status feedback instead of dead buttons.

---

### New Modules & Features to Add (Categories 1–7)

#### 1. Recording & In-App Asset Ecosystem
1. **Screen + Webcam Dual Recorder (PiP) & Smart Cursor Auto-Zoom:** Capture screen, webcam, and microphone simultaneously (separate tracks/PiP layout), plus optional automatic smooth zoom-in and pan tracking around mouse clicks for tutorials and product demos.
2. **Built-in Teleprompter:** Dockable or floating scrolling script reader for voiceovers and on-camera takes with speed, font-size, mirror, and countdown controls.
3. **Multi-Track Podcast / Remote Guest Capture:** Session manager hook to record local and remote guest audio/video feeds onto isolated timeline-ready tracks.
4. **In-App Stock & Cutout Library:** Searchable panel for royalty-free B-roll video, photos, GIFs, stickers, PNG cutouts, and icons with drag-and-drop placement directly onto the timeline (backed by pluggable stock API providers).
5. **OS Clipboard Direct Paste:** Intercept `Ctrl+V` / `Cmd+V` from the OS clipboard to insert copied screenshots, PNGs, SVGs, or plain text directly onto the active timeline track as editable clips.

#### 2. Modern Creator, Social & Privacy Tools
6. **Word-by-Word Kinetic Caption Studio:** Upgrade caption styling with per-word karaoke highlighting, bounce/pop entrance presets, automatic keyword emoji insertion, speaker-based color coding, and rounded background pills.
7. **Auto-Highlight / Viral Clip Extractor:** Analyze long-form podcasts/videos to detect high-engagement hooks and generate multiple `30–60s` vertical (`9:16`) Shorts/Reels/TikTok timelines in one click.
8. **Filler-Word, Stutter & Breath Remover:** Highlight `"um"`, `"uh"`, `"like"`, repeated words, and loud breaths inside the transcript view with one-click batch deletion and automatic timeline ripple-cut.
9. **Smart Auto B-Roll Placement:** Analyze voiceover script/transcript semantics and suggest or auto-insert matching B-roll clips onto an upper track.
10. **AI Eye-Contact Correction:** Non-destructive clip effect control with strength slider and adapter hook to redirect off-camera script-reading gaze toward the lens.
11. **AI Outpainting / Generative Aspect Expand:** Convert `16:9` clips to `9:16` (or other ratios) using generative top/bottom/side expansion instead of simple cropping or blurred pillarboxes.
12. **AI Video Translation & Lip-Sync Dubbing:** Language-target panel with voice-preservation toggle, preview queue, and lip-sync dubbing adapter hook.
13. **Auto Face Blur & Sensitive-Data Redaction:** Track and apply customizable Gaussian blur, pixelate/mosaic, or solid mask over moving faces, license plates, passwords, credit card numbers, and phone screens.
14. **Profanity Auto-Bleep & Mouth Mosaic:** Scan transcripts against a customizable profanity word list to automatically mute or insert a `1 kHz` bleep tone and optionally apply a tracked mouth mosaic.
15. **Beat-Sync Auto-Montage Generator:** Detect beats on a chosen music track and automatically sequence selected photos/clips with rhythm-matched cuts, zooms, and flash transitions.

#### 3. Branding, Specialized Motion Graphics & Thumbnails
16. **Brand Kit Manager:** Store per-client or per-channel logos, hex color palettes, brand fonts, intro/outro bumpers, and lower-third presets with one-click project application.
17. **Font Manager & Missing-Font Auto-Resolver:** In-app font browser (with Google Fonts integration hook), missing-font detection/auto-replacement dialog when opening projects on another machine, and font bundling on export/archive.
18. **AI Thumbnail Studio:** Pick the sharpest/best-expression frame from the timeline, run one-click background removal, add bold outlined text/stroke/drop-shadow, preview inside YouTube dark & light feed mockups, and export A/B test variants.
19. **Data-Driven Motion Graphics:** Import `CSV` or `JSON` files to generate animated bar charts, line graphs, and number counter templates directly on the timeline.
20. **Map Route Flyover Animator:** Built-in map path generator with animated route lines, travel icons, and location pins between cities or coordinates.
21. **3D Device Mockups & Code Typing Simulator:** Wrap screen recordings inside adjustable `iPhone`, `MacBook`, or browser window frames, and include a syntax-highlighted code typing animation generator for tech/tutorial videos.
22. **Audio Spectrum / Podcast Waveform Visualizer:** Reactive bar, ring, and mirrored waveform overlay generators linked to any chosen audio track.
23. **Draw-On Annotations & Spotlight:** Keyframeable animated arrows, circles, freehand highlighter strokes, and focus spotlight dimming for walkthroughs and explainers.
24. **2D Puppet / Bone Pin Rigging:** Place movable control pins on stickers, cutouts, or characters with keyframe poses and optional spring/bounce physics.
25. **Motion-Tracked Pinned Callouts:** Attach styled info cards, price tags, names, or leader-line pointers to tracked moving people or objects.

#### 4. Advanced Audio Repair & Technical Bug-Fixers
26. **Variable Frame Rate (VFR) Fixer:** Automatically inspect imported phone/OBS footage for VFR timing issues and offer one-click conversion to Constant Frame Rate (CFR) to prevent A/V desync and playback lag.
27. **Audio/Video Clock-Drift Corrector:** Compare start and end sync points across long dual-device camera/recorder sessions and auto-stretch/resample drift cleanly over time.
28. **De-Reverb:** Dedicated room echo/reverb suppression processor (distinct from broadband noise reduction).
29. **De-Plosive & De-Wind:** Targeted vocal plosive (`P`/`B`/`F` pop) attenuator and outdoor low-frequency wind rumble reducer.
30. **Mid-Side (M/S) EQ & Stereo Widener:** Independent Mid (center vocal) and Side (stereo ambient field) EQ plus stereo-width control.
31. **Phase Correlation Meter & Mono Check:** Real-time phase correlation bar (`-1` to `+1`) alongside a one-click `Mono Check` toggle on the master output to catch phone-speaker phase cancellation.

#### 5. Editor Speed & Quality-of-Life UX
32. **Global Command Palette (`Ctrl+K` / `Cmd+K`):** Fast fuzzy-search overlay to jump straight to any tool, effect, clip, marker, timeline, preset, or setting.
33. **Magnetic vs. Track-Locked Mode Toggle:** Switch timeline editing behavior cleanly between magnetic ripple mode (Final Cut/CapCut style) and classic track-locked mode (Premiere/Resolve style).
34. **Hover-Scrub Preview:** Scrub through Media Pool clip thumbnails smoothly on mouse hover without loading them into the source viewer.
35. **Tear-Off Floating Panels:** Allow detaching Scopes, Mixer, Media Pool, Command Console, or Preview Viewer into independent floating/multi-monitor windows.
36. **Macro / Action Recorder:** Record repeated multi-step editing chains (e.g., `Scale 105% + LUT + Audio Fade + Normalize`) and batch-apply them across selected clips in one click.
37. **Undo Branching / History Tree:** Visual history tree so editors can test alternate creative branches without destroying earlier undo states.
38. **Shortcut Trainer Overlay:** Optional subtle corner badge displaying the keyboard shortcut whenever a user clicks a toolbar action with the mouse.
39. **Smart Fuzzy Relink:** Auto-locate offline/missing media across moved folders or changed drive letters by matching file size, duration, codec metadata, and approximate filename.
40. **QR / LAN Live Phone Preview:** Local-network preview server generating a scannable QR code so editors can inspect colors, framing, and caption legibility live on a real phone before exporting.
41. **Colorblind Simulation Mode:** Toggleable viewer preview filters for `Protanopia`, `Deuteranopia`, and `Tritanopia` to verify graphic/subtitle readability.
42. **Stylus Pressure & Touch Gestures:** Support drawing-tablet pen pressure for mask painting/feathering and touch pinch/pan/curve gestures on supported screens.
43. **Generic Controller Mapping:** Configurable mapping panel/bridge for `Stream Deck`, `MIDI` faders/knobs, `Loupedeck`, and `TourBox` hardware controllers.
44. **NDI / SRT / RTMP Live Input:** Live stream ingest panel to pull camera or broadcast feeds directly into the Media Pool for recording or editing.

#### 6. Advanced Export, Automation & Storage
45. **Crash-Proof Chunked Resume Rendering:** Render long timelines in checkpointed segments so a crash or power cut (e.g., at 80%) lets the user resume from the last completed chunk instead of restarting at 0%.
46. **Target File-Size Limiter:** Add presets (`WhatsApp 16 MB`, `Discord 25 MB`, `Email`, or custom `MB`) that auto-compute 2-pass target bitrates to fit under the limit.
47. **Multi-Aspect One-Click Batch Matrix:** Queue and render `16:9` YouTube + `9:16` Reels/Shorts + `4:5` Instagram + `1:1` Feed outputs simultaneously from a single action.
48. **Watch Folders / Hot-Folder Automation:** Configure local folders that automatically trigger proxy creation, LUT assignment, audio sync, or transcription whenever new footage arrives.
49. **CSV / JSON Bulk Template Rendering:** Bind a `CSV`/`JSON` dataset to dynamic text/image/price placeholders in one timeline template to batch-render dozens or hundreds of ad/video variants.
50. **Seamless Loop Blender:** One-click cross-blend/morph utility that smoothly merges the end frame of a clip back into its start frame for seamless background loops.
51. **GIF / Animated WebP Palette Optimizer:** Dedicated animated export settings with color palette count, dithering mode, frame skip, loop count, and file-size cap controls.
52. **Post-Render Actions & Webhooks:** Optional actions executed upon queue completion: Auto Shutdown/Sleep, notification sound, cloud upload hooks (`Google Drive`, `S3`, `FTP`), and webhook alerts (`Telegram`, `Discord`, custom URL).
53. **Project Integrity Check & Storage/Cache Analyzer:** Visual disk-usage bar showing cache, proxy, and render-file size per project with one-click safe cleanup, plus corrupted-project detection and recovery snapshot rollback.

#### 7. Extensibility & Developer Tools
54. **Plugin / Template Pack Installer:** One-click `.zip` package installer, version list, enable/disable toggle, and remover for community transitions, LUTs, title packs, and OpenFX/WebFX plugins.
55. **Custom GLSL / WGSL Real-Time Shader Editor:** In-app GPU effect code editor with parameter uniform bindings, live viewer preview, error console, and save-to-effects library support.
56. **Hardware Render Benchmark:** Built-in CPU/GPU benchmark runner that tests sample codec pipelines and recommends the fastest, most reliable render encoder and preset for the user's machine.

---

### CRITICAL FINAL RULE: Zero Duplication — Inspect Existing Code First
Before writing or modifying any code, thoroughly scan the entire existing Fulato Studio codebase. **If any of the tools, panels, controls, shortcuts, presets, or backend hooks listed above ALREADY exist in the app, DO NOT duplicate, recreate, or build a second version of them.** Reuse and preserve every existing working feature as-is; only build what is missing (or cleanly finish partial/unwired stubs) so the UI stays clean and free of duplicate buttons, tabs, or menu entries.

When finished, provide a concise report split into:
1. **Already Existed (Preserved — Skipped to Avoid Duplicates)**
2. **Newly Built & Wired**
3. **External APIs / Binaries / Hardware Adapters Ready to Connect**
