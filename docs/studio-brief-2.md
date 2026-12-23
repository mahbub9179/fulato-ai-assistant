# Second brief for the Video Studio (2026-12-23)

Upgrade Fulato Studio so that real editors can handle complete short-form videos, commercial projects, YouTube content, documentaries, and full-length feature films inside one unified workspace. Convert every core professional video and film editing discipline below into working, user-accessible UI controls, panels, presets, and backend/adapter workflows.

### Design & Engineering Guidelines
- Maintain a clean, sharp, modern dark charcoal studio interface with subtle Apple-inspired transparent glassmorphism on dropdowns, overlays, and modals (avoid generic neon AI templates or oversized rounded styles).
- Support both desktop wide-screen layouts and compact/mobile viewports where applicable, including native aspect-ratio workflows (16:9 YouTube, 9:16 Reels/Shorts/TikTok, cinema widescreen).
- Wire every option to real state and handlers (undo/redo stack, metadata persistence, project save, timeline mutations). For heavy OS-, codec-, hardware-, or AI-dependent engines (e.g., FFmpeg/GPU encoding, RAW decoding, VST3/AU plugins, Dolby Atmos, AI stem separation, DCP/IMF packaging), implement the full UI controls, config persistence, and clean modular adapter/bridge interfaces with non-blocking status feedback—never leave dead or decorative buttons.

---

### Required Functional Modules & Editing Options (1–14)

#### 1. Storytelling, Narrative & Script-to-Edit Tools
- **Script & Transcript Sync Panel:** Import shooting scripts or dialogue transcripts, link script lines directly to source clips/takes, highlight selects, and assemble rough cuts straight from text (paper-edit mode).
- **Lined Script & Continuity Notes:** Attach per-scene and per-take Script Supervisor notes, preferred-take stars, dialogue variations, and goal/obstacle/turning-point tags.
- **Narrative & Beat Markers:** Color-coded timeline markers categorized for Story Arc (`Setup`, `Rising Action`, `Turning Point`, `Climax`, `Resolution`, `Payoff`, `Reaction Hold`, `Dramatic Silence`).
- **Genre & Cutdown Templates:** Starter timeline templates and beat-grid markers tailored for Drama, Thriller, Horror, Action, Comedy, Documentary, Trailers, and Commercial cutdowns (`6s`, `15s`, `30s`, `60s`).

#### 2. Editing Grammar, Continuity & Visual Language Aids
- **Shot-Type Metadata Tagging:** Built-in tag selector and filter badges (`EWS`, `WS`, `MS`, `MCU`, `CU`, `ECU`, `OTS`, `Two-Shot`, `POV`, `Insert`, `Cutaway`).
- **Cut Type & Split-Edit Tools:** Easy controls for Hard Cuts, Cutaways/Cut-ins, J-Cut (audio-lead), L-Cut (video-lead), Smash Cuts, Parallel/Cross-Cutting track pairing, Montage builders, and Silence/Jump-Cut Detection.
- **Match-Cut & Eye-Trace Helpers:** Toggleable viewer **Ghost/Onion-Skin Overlay** (shows previous clip frame faintly to align graphic or action match cuts), **Eye-Trace Crosshair** across edit points, and Side-by-Side Edit-Point Comparison view.
- **Continuity Check Tools:** Quick Horizontal Flip check (180-degree screen-direction verification), 30-degree jump-cut warning indicator (flags consecutive cuts from near-identical angles/framing), and prop/wardrobe/lighting continuity note fields.

#### 3. Post-Production Workflow & Feature Film Pipeline
- **Film Cut Stages & Version Control:** One-click stage labels and version snapshots (`Assembly`, `Editor's Cut`, `Director's Cut`, `Producers' Cut`, `Picture Lock`, `Online/Finishing`) with automatic naming (`Title_v01_YYYYMMDD`) and a read-only **Picture Lock** mode.
- **Safe Offload & Backup Utility:** Checksum-verified Clone/Backup tool (`xxHash64` / `MD5` adapter), 3-2-1 backup reminder checklist, and auto-generated standard project folder hierarchy.
- **Media Organization:** Bins, Smart Bins (rule-based filtering), batch rename rules, keywords, metadata editor, color labels, star/flag ratings, plus one-click **Stringout** and **Selects Reel** generators.
- **Sync & Multicam Suite:** Auto-sync dual-system picture + production audio via Timecode, Audio Waveform, or Slate/Clapperboard marker; Multicam grouping and angle viewer (`4`, `9`, `16+` angles) with live camera switching.
- **Offline / Online Conform:** Low-res Proxy generator, global Proxy vs. Original toggle, and one-click **Relink / Conform** back to high-res camera-original or RAW masters.
- **Assistant Editor (AE) Turnover Tools:** VFX Plate Puller (exports clips with configurable frame handles + CSV count sheet), EDL/XML/AAF import & export, and **Change List Generator** (diffs two timeline versions to report frame shifts after Picture Lock).
- **Multi-User Collaboration Hooks:** Bin locking status, multi-editor project sync hooks (shared storage/NAS/cloud), and safe timeline version branching.

#### 4. Technical Video Engine & Format Controls
- **Frame Rate & Shutter Settings:** Full selector (`23.976`, `24`, `25`, `29.97`, `30`, `50`, `59.94`, `60 fps`), pulldown/frame conversion options, slow-motion speed calculator, and optional 180-degree motion-blur shutter emulation.
- **Resolutions & Aspect Ratios:** Presets for `1080p HD`, `2K`, `4K UHD`, `DCI 4K`, `6K/8K`, `16:9`, `9:16`, `4:5`, `1:1`, `1.85:1`, `2.39:1` widescreen, **Anamorphic Desqueeze** (`1.33x`, `1.5x`, `1.8x`, `2.0x`), plus Letterbox/Pillarbox blanking masks.
- **Containers & Codec Profiles:** Selector/adapter coverage for `.mov`, `.mp4`, `.mxf`, `.mkv`; RAW decode panels (`BRAW`, `R3D`, `ARRI RAW`, `ProRes RAW`, `XAVC`); intermediate codecs (`ProRes 422`, `422 HQ`, `4444`, `DNxHR`/`DNxHD`); delivery codecs (`H.264`, `H.265/HEVC`, `AV1`, `VP9`).
- **Bit Depth, Subsampling & Alpha:** Pipeline precision toggle (`8-bit`, `10-bit`, `12-bit`, `16-bit`, `32-bit float`), chroma subsampling selector (`4:4:4`, `4:2:2`, `4:2:0`), `CBR` / `VBR 1-Pass` / `VBR 2-Pass`, keyframe/GOP interval, and Alpha Channel import/export (`Straight` vs `Premultiplied`).
- **Timecode & Scan Handling:** `NDF` (Non-Drop Frame) vs `DF` (Drop Frame) toggle, Source vs Record timecode display, Reel Name field, Frame Handles input, and Progressive/Interlaced + Deinterlace toggle.
- **System Performance Monitor:** Compact live status readout for CPU, GPU/VRAM, RAM, storage I/O speed, and hardware encode/decode toggles (`NVENC`, `AMF`, `QuickSync`, `VideoToolbox`).

#### 5. Core NLE Editing Mechanics
- **3-Point & 4-Point Editing:** Source/Timeline In & Out workflow wired directly to `Insert`, `Overwrite`, `Replace`, and `Fit to Fill`.
- **Full Trimming Toolbar:** `Ripple`, `Roll`, `Slip`, `Slide`, `Extend Edit`, `Dynamic Trim`, `Split Edit (J/L trim)`, and frame-by-frame `Nudge` (`-1/+1`, `-5/+5` frames).
- **Retime & Speed Editor:** Interactive Speed Ramp curve editor (with Bezier ease), Freeze Frame, Reverse Playback, Frame Blending, and Optical Flow interpolation toggle.
- **Keyframe & Graph Editor:** Animate Position, Scale, Rotation, Anchor Point, and Opacity with `Linear`, `Ease-In`, `Ease-Out`, `Bezier`, and Spline curve graph controls.
- **Basic Compositing & Layering:** Multi-track stacking, Blend/Composite modes (`Normal`, `Multiply`, `Screen`, `Overlay`, `Add`, etc.), Track Mattes, Shape/Pen Masks (with Feather & Invert), Stabilization, and Smart Reframe.
- **Sequence Management:** Nested Timelines, Compound Clips, Adjustment Layers, selective `Paste Attributes`, color-coded Markers, and Smart/User Render Caching.
- **Keyboard Speed & Controller Presets:** Fully remappable hotkeys with importable presets (`Default`, `Premiere Pro`, `Avid`, `Final Cut Pro`, `DaVinci Resolve`), `J-K-L` shuttle playback, and jog/shuttle panel mapping hooks.

#### 6. Sound Design, Dialogue Editing & Mixing Suite
- **Dialogue Editing Tools:** Take/comp lane selector, automatic micro-crossfades across cuts, Click/Pop/Mouth-Noise reducer, **Room Tone** generator/loop filler, Track **Checkerboarding** helper (alternates dialogue clips across A/B tracks), and **ADR Cue List** + voiceover/dubbing recorder panel.
- **Sound Design Library:** Searchable categorized library (`Ambience`, `Foley`, `Hard SFX`, `Risers`, `Impacts`, `Whooshes`) with hover preview, tags, and favorites.
- **Music Editing Tools:** Automatic Beat/Bar/Phrase marker detection, Music Retime/Remix (auto-extends or shortens music cleanly to timeline length), Stem Separation adapter (`Vocals`, `Drums`, `Bass`, `Other`), and one-click **Auto-Ducking / Sidechain** under dialogue.
- **Audio Specs & Formats:** `44.1 / 48 / 96 kHz`, `16 / 24 / 32-bit float`, `Mono`, `Stereo`, `5.1`, `7.1`, and immersive audio panning hooks (`Dolby Atmos`).
- **Mixing & FX Rack:** Gain staging, volume/pan/FX keyframe automation lanes, 6-band Parametric EQ (HPF/LPF included), Compressor, Limiter, Gate, Expander, De-Esser, Noise Reduction, Reverb/Delay, and VST3/AU plugin directory hooks.
- **Loudness Metering:** Real-time `Peak`, `RMS`, `True Peak (dBTP)`, and `LUFS/LKFS` (Momentary, Short-Term, Integrated) meters with target presets (`YouTube -14 LUFS`, `Podcast -16 LUFS`, `Broadcast -23/-24 LUFS`, `Custom`).
- **Sound Turnover Export:** Clean grouped stems (`DX`, `SFX`, `MX`) and `AAF`/`OMF` export wizard with frame handles plus optional automatic **2-Pop** (1-frame 1kHz sync beep 2s before start) and **Tail Pop**.

#### 7. Color Science, Correction & Grading Suite
- **Two-Stage Workflow:** Dedicated Primary Correction controls (`Exposure`, `White Balance`, `Black/White Levels`, `Shot Match`) separated from Creative Grading layers/nodes.
- **Video Scopes Panel:** Toggleable real-time `Waveform`, `RGB/YRGB Parade`, `Vectorscope` (with Skin-Tone Indicator line), `Histogram`, and `CIE Chromaticity Diagram`.
- **Color Management & Gamuts:** Camera Log/Input presets (`S-Log3`, `C-Log`, `LogC`, `V-Log`, `RAW`), Working/Output Spaces (`Rec.709`, `Rec.2020`, `DCI-P3`/`P3-D65`, `sRGB`, `ACES`, `Wide Gamut`), Gamma Tags (`2.2`, `2.4`, `Rec.709-A`), and `Legal/Video` vs `Full` data levels.
- **LUTs & CST Manager:** Separate organized slots for Technical/Input LUTs, Color Space Transforms (CST), and Creative/Show LUTs.
- **Primary & Secondary Grading Controls:** `Lift/Gamma/Gain/Offset` wheels, Log/HDR zone wheels, RGB Curves, `Hue vs Hue / Sat / Lum` curves, Color Warper, HSL/3D Qualifiers, Power Windows/Masks with tracking, Skin-Tone cleanup, Vignette, Denoise, Sharpen, Halation, and Film Grain.
- **SDR / HDR Controls:** Peak luminance (nits) guide, `PQ` / `HLG` modes, and `Dolby Vision` / `HDR10+` metadata panel hooks.
- **Compare & Palette Tools:** Reference Wipe, Split-Screen Compare, saved Stills/PowerGrades Gallery, and Scene Color-Palette swatch extractor.

#### 8. VFX, Motion Graphics & Titles Suite
- **Editorial VFX Helpers:** Performance **Split-Screen Mask** tool (merge the best acting takes seamlessly), **Morph/Smooth Cut** transition, Wire/Rig/Object Removal + Clean Plate patcher, and Planar Screen/Billboard Replacement.
- **Keying & Tracking:** Chroma Keyer (Green/Blue screen) with Spill Suppression & Matte cleanup, Rotoscoping Brush/Bezier masks, 2D Point Tracker, Planar Tracker, and 3D Camera Tracker adapter.
- **Compositing Workspace:** Support layer-based motion compositing alongside an optional node-graph compositing view (`Merge`, `Color`, `Blur`, `Mask`, `3D`).
- **Typography & Titles:** Title Designer with clean hierarchy, kerning/tracking, contrast boxes/shadows, **Lower Thirds** templates, Kinetic Title presets, and an **Opening/End-Credits Roll Generator** (with multi-column legal billing-block layout).
- **VFX Turnover Package:** Export VFX shot plates (`EXR`/`DPX`/`ProRes 4444`) with handles, shot IDs, color notes, reference clip, and automated CSV Count Sheet.

#### 9. Ecosystem Interoperability & Review Utilities
- **Round-Trip Import/Export:** Clean compatibility adapters for `Premiere Pro XML`, `Final Cut Pro FCPXML`, `DaVinci Resolve XML/DRT`, `Avid AAF/EDL`, plus VFX/Audio handoff specs (`After Effects`, `Pro Tools`).
- **Integrated Review & Batch Transcoder:** Built-in Frame.io-style review panel (shareable timeline preview with timecode-pinned feedback) and standalone batch media transcoding queue (`FFmpeg` adapter presets).

#### 10. Subtitles, Accessibility & Localization
- **Caption Track Editor:** Support **Open Captions** (styled burned-in text) and **Closed Captions** (`.srt`, `.vtt`, `.scc` import/export).
- **Subtitling QA Linter:** Real-time alerts for **Reading Speed** (characters per second), max line length, awkward phrase breaks, subtitles crossing edit cuts, plus **SDH** formatting tags (`[Music]`, `[SFX]`, speaker IDs).
- **Localization & Safe Zones:** Multi-language subtitle & dubbing track switcher, **Audio Description** track type, `Title Safe` / `Action Safe` guides, and toggleable **Social Platform UI Overlays** (`TikTok`, `Reels`, `YouTube Shorts` icon/caption safe areas).

#### 11. Online Finishing, Quality Control (QC) & Deliverables
- **Post-Lock Change Tracker:** Compare edited timelines post-Picture Lock and export frame-accurate change lists (XML/EDL/PDF).
- **Mastering & Distribution Packages:** Export presets for Mezzanine Masters (`ProRes 422 HQ / 4444`, `DNxHR HQX`), plus modular packaging hooks for streaming (`IMF`) and theatrical (`DCP`).
- **International Deliverables:** One-click **Textless Master** toggle (mutes title/graphic layers) and **M&E Stem Export** (exports Music + Effects without dialogue).
- **Automated Pre-Export QC Scanner:** Run a scan before final export and display an interactive clickable report flagging flash frames, 1-frame accidental black gaps, offline/missing media, dropped frames, audio clicks/clipping, lip-sync drift, loudness/True Peak limit violations, gamut/luma spikes, aspect-ratio blanking issues, and title spellcheck errors.
- **Archive & Consolidate Package:** Bundle project files, used fonts, LUTs, audio stems, graphics, masters, and generate a checksum manifest (`xxHash64` / `SHA-256`) for long-term archiving.

#### 12. Legal, Rights & Security Compliance Tools
- **Music & Asset Rights Tracker:** Per-clip metadata panel storing License Type (`Sync`, `Master`, `Royalty-Free`, `Commercial`, `Public Domain`), Rights Holder, Expiration Date, and Clearance Status (`Talent Release`, `Location Release`, `Logo/Trademark`).
- **Music Cue Sheet Exporter:** Auto-compile used music tracks into a downloadable `CSV`/`PDF` cue sheet (track title, composer, usage, In/Out timecode, duration).
- **Content Security & Watermarking:** Screener export presets with customizable **Visible / Forensic Watermark Burn-In** (reviewer name, email, timestamp, code), NDA acceptance note badge, and optional project password/encryption lock hook.
- **Credits & Billing Order Manager:** Structured table mapping contractual credit titles, guild/department roles, and screen order directly into the End-Credits generator.

#### 13. Collaboration, Client Review & Project Management Tools
- **Notes & Temp-Love Protection:** Timecode-pinned review comments filterable by status (`Open`, `Resolved`) and role (`Director`, `Producer`, `Client`), plus one-click **A/B Cut Comparison** (swap between old cut/temp music and revised cut quickly).
- **Milestones & Revision Tracker:** Project header tracker for editing milestones (`Assembly`, `Rough Cut`, `Fine Cut`, `Client Review`, `Picture Lock`, `Final Delivery`), Revision Round counter, deadlines, and edit session timer.
- **Focus & Health Reminder (Optional Preference):** Configurable subtle break reminder for eye rest and ear-fatigue resets.
- **Freelance & Reel Utilities:** Showreel quick-compile template and Scope-of-Work / Revision Summary PDF/text exporter.

#### 14. Format Blueprints & Practical AI Editing Suite
- **Format-Specific Workspace Blueprints:** Quick-setup modes for:
  - *Feature Film* (90–150+ min reel/act organization)
  - *Episodic TV* (cold open, act breaks, strict target runtime countdown)
  - *Documentary* (interview mining & paper-edit transcripts)
  - *Trailer / Promo* (micro 3-act beat grid & SFX rhythm markers)
  - *Commercial / Corporate* (linked multi-duration cutdowns: `6s`, `15s`, `30s`, `60s`)
  - *Social / YouTube* (retention hook marker, dynamic `9:16` reframing, bold high-legibility captions)
- **Modular AI Assistant Tools (Non-Destructive + Undoable):** Build UI panels and pluggable adapter hooks for Speech-to-Text Transcription & Text-Based Editing, AI Voice Isolation, Audio Stem Separation, AI Smart Masking/Rotoscoping & Cutout, AI Upscaling/Denoise/Deblur, and Auto Scene Detection—paired with an **AI Disclosure Metadata Tag** that automatically records which clips/audio used AI assistance for rights and transparency tracking.

---

### Final Rule: Audit Existing Features First (Do Not Duplicate)
Before writing or modifying any code, thoroughly inspect the current Fulato Studio codebase. **If any of the tools, panels, presets, settings, or options listed above already exist and are working properly, do NOT rebuild or duplicate them—keep and reuse them as-is.** Only create the options that are currently missing (or complete incomplete stubs/broken wiring), integrating every new addition cleanly into Fulato Studio's existing architecture, navigation, and design system. Provide a concise summary at the end showing: (1) what already existed and was preserved, (2) what was newly added, and (3) which hardware/AI/cloud adapters still need external credentials or backend binaries connected.
