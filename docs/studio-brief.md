# Owner brief for the Video Studio (2026-12-22)

Pictures: the reference pictures on the owner's PC (layout reference only; use FULATO names).
Owner rules: every setting must really work, nothing only for show. Check text sizes, text that does not fit its box, and the design of every window. No permission questions. Commit on this PC only, NEVER push or release until the owner says so. When finished, think again about what is missing and do that too. Never claim a feature works without testing it; say honestly what cannot work.

Upgrade Fulato Editor by implementing a complete, production-structured video editing studio combining:
(A) 7 Main Workspace Pages (Media, Cut, Edit, Fusion, Color, Fairlight, Deliver),
(B) Top Menu Bar with 14 dropdown menus, nested flyout submenus, and OS-aware shortcuts,
(C) Both Primary Settings Modals (Project Settings and Preferences), and
(D) Full Export & Deliver System (Quick Export modal, Video/Audio/File tabs, YouTube & TikTok 9:16 presets, and live Render Queue).

---

### 0. How to Use Attached Reference Screenshots (Read First)
I am attaching reference screenshots from all sections of the studio (30 core screens: 7 workspace pages + 14 top menu dropdowns + 2 settings modals + 7 export screens; ignore duplicate variants if any appear).
- **Match by visual content, NOT upload order or filenames.**
  - 7 Workspace Page images -> identified by bottom nav highlight (`Media`, `Cut`, `Edit`, `Fusion`, `Color`, `Fairlight`, `Deliver`).
  - 14 Top Menu Bar images -> identified by the highlighted/open dropdown menu in the top bar (`DaVinci Resolve` [rename to `Fulato Editor`], `File`, `Edit`, `Trim`, `Timeline`, `Clip`, `Mark`, `View`, `Playback`, `Fusion`, `Color`, `Fairlight`, `Workspace`, `Help`).
  - 2 Settings Modal images -> centered dark modal windows titled `Project Settings` and `Preferences`.
  - 7 Export & Deliver images -> `Quick Export` popup modal, Deliver `Video` tab, Deliver `Audio` tab, Deliver `File` tab, `YouTube` upload preset, `TikTok` 9:16 vertical preset, and `Render Queue` actively rendering at 64%.
- **Branding & text authority:** Treat any `DaVinci Resolve` branding in the screenshots strictly as visual layout reference — brand everything in the built app as **Fulato Editor**. Ignore any minor misspelled or garbled background labels inside mockup screenshots; use the exact spelled labels, dropdown options, defaults, and hierarchy specified in this prompt as the single source of truth.

---

### 1. Design System, Architecture & Persistence Requirements
- **Aesthetic:** Clean, sharp, modern dark charcoal studio interface enhanced with subtle transparent Apple-inspired glassmorphism on dropdown menus, flyouts, and modal dialogs. Primary action highlights use refined amber-gold/orange accents (e.g., `Add to Render Queue`, `Render All`, `Stop`, `Export`, active tab/sidebar indicators). Avoid generic AI-generated visual clichés, heavy neon gradients, or oversized rounded cartoon styling.
- **Typography & Layout:** Crisp sans-serif hierarchy, compact menu spacing, subtle dividers, left-aligned icons/checkmarks, right-aligned shortcuts. No cramped horizontally scrolling tab bars.
- **Cross-Platform & Responsive Behavior:**
  - Auto-map modifier labels and hotkeys by OS (`Ctrl` on Windows/Linux, `Cmd` on macOS).
  - Support both desktop (wide monitor) and mobile/compact viewports, including native aspect-ratio presets for YouTube (16:9) and vertical Reels/Shorts (9:16).
  - Context-aware enabling/disabling and submenu updates depending on the active workspace page.
- **Unified State & Persistence:**
  - Persist `Preferences` globally (app config / local storage / backend settings store).
  - Persist `Project Settings` and custom export presets per project.
  - Persist `Render Queue` job list (settings snapshots, status, timestamps, output paths).
  - Wire every menu action, toggle, and export control to real state/handlers (Undo/Redo stack, snapping, playhead follow, proxy resolution, render cache, viewer overlays, bypass toggles, layout presets, live save, render queue add/edit/remove/reorder/start/stop).
  - For OS- or hardware-dependent features (CUDA/OpenCL/Metal GPU selection, NVENC/AMF/QuickSync/VideoToolbox encoders, VST3/AU plugin scanning, ADR recording, external Control Panels, Dolby Atmos output, YouTube/TikTok OAuth direct upload, Diagnostics Logs, real file-system reveal), implement full UI controls, config persistence, and clean adapter hooks/bridge interfaces with non-blocking status feedback instead of dead buttons.
- **Branding & Localization:** Keep the top app menu labeled `Fulato Editor` and preserve all standard English menu/setting names as i18n-ready keys so the UI language switcher in `Preferences > User` can toggle languages seamlessly.

---

### 2. Where Every Tool & Setting Lives — 7 Workspace Pages Map
Persistent global chrome around all 7 pages:
- **Top edge:** 14-item Top Menu Bar (Section 3).
- **Bottom edge:** Page Switcher bar (`Media | Cut | Edit | Fusion | Color | Fairlight | Deliver`) + bottom-right `Home` (Project Manager) and `Gear` icon (`Project Settings`, `Shift+9`).

1. **Media Page (Ingest & Organization)**
   - *Top panel toggle strip:* `Media Storage`, `Clone Tool`, `Media Pool`, `Metadata`, `Inspector`.
   - *Left panel:* Folder/drive browser & `Favorites`.
   - *Center-left:* `Media Pool` thumbnail grid (Bins, Smart Bins, Search, List/Icon view) + audio/video clip badges.
   - *Center-right:* Source Preview Viewer + playback controls + `Audio Meters` strip on far right.
   - *Right panel:* `Metadata` & Camera/Slate Info panel.
   - *Core tools housed here:* Clone Tool (xxHash64 / MD5 checksum verification), Audio Sync (waveform/timecode), Scene Cut Detection, Proxy & Optimized Media generation, Transcription analysis, Clip Attributes, Media Management.

2. **Cut Page (High-Speed Rough Cut)**
   - *Top strip:* `Media Pool`, `Sync Bin`, `Transitions`, `Titles`, `Effects`, `Fast Review`, `Quick Export`, `Smart Reframe`.
   - *Left panel:* `Source Tape` continuous clip viewer & bin strip.
   - *Center-right:* Preview Viewer + compact action bar (`Insert`, `Append`, `Ripple Overwrite`, `Close Up`, `Place on Top`, `Source Overwrite`, `Sync Bin`, `Audio Level`).
   - *Bottom:* **Dual Timeline** (upper full-sequence overview + lower zoomed work area) + compact `Mixer` strip on far right.
   - *Core tools housed here:* Boring Detector, Smart Indicator, A/B Trim Editor, Quick Export trigger, vertical 9:16 Smart Reframe, Create Subtitles from Audio.

3. **Edit Page (Primary NLE Timeline)**
   - *Top strip:* `Media Pool`, `Effects Library`, `Mixer`, `Inspector`.
   - *Left panel:* `Media Pool` + `Effects Library` (`Video Transitions`, `Titles`, `Audio Effects`, `Favorites`).
   - *Center:* Dual Viewers (`Source` & `Timeline`) with transport controls + central **Timeline Toolbar** (`Selection [A]`, `Trim [T]`, `Dynamic Trim [W]`, `Blade [B]`, `Insert/Overwrite`, `Snapping [N]`, `Linked Selection`, `Position Lock`, `Markers`, `Timeline Zoom`).
   - *Right panel:* `Inspector` tabs (`Video` [Transform, Crop, Dynamic Zoom, Stabilization, Retime & Scaling, Composite/Blend Mode & Opacity], `Audio`, `Zoom/Effects`, `Transition`, `File`).
   - *Bottom:* Multi-track Video (`V1, V2, V3...`) & Audio (`A1, A2, A3...`) timeline + right-edge `Master` audio meter.

4. **Fusion Page (Node-Based VFX, Motion Graphics & 3D)**
   - *Top strip:* `Media Pool`, `Effects`, `Templates`, `Spline`, `Keyframes`, `Inspector`.
   - *Left panel:* Tool/Node library (`Templates`, `Particles`, `3D`, `Tracking`, `Keying`).
   - *Center:* Dual Viewers (`Viewer 1` & `MediaOut`) + horizontal quick node toolbar (`Background`, `FastNoise`, `Text+`, `Paint`, `Merge`, `Transform`, `ColorCorrector`, `DeltaKeyer`, `PlanarTracker`, `Blur`, `3D Merge`, `3D Camera`, `Renderer3D`).
   - *Right panel:* Node `Inspector` (`Controls`, `Matte`, `Settings`, etc.).
   - *Bottom:* **Node Tree Flow Editor** (`MediaIn1` -> nodes -> `MediaOut1`) with switchable `Spline Editor` and `Keyframes` views.

5. **Color Page (Node-Based Color Grading & Scopes)**
   - *Top strip:* `Gallery`, `LUTs`, `Color Grades`, `Tracker`, `Keying`, `Sizing`.
   - *Top-left:* `Gallery` / Stills / `LUTs` / PowerGrades browser.
   - *Top-center:* Reference/Graded Viewer with wipe & overlay controls.
   - *Top-right:* **Node Graph** (Serial, Parallel, Layer, Outside, Shared, CST nodes).
   - *Middle strip:* Clip Thumbnail Timeline strip.
   - *Bottom-left:* Primary Color Wheels (`Lift`, `Gamma`, `Gain`, `Offset`) + switchable Log/HDR Wheels & Color Bars.
   - *Bottom-center:* `Custom Curves`, `HSL Curves`, `Color Warper`, `ColorSlice`, `Qualifier`, `Power Windows`, `Tracker`, `Magic Mask`, `Blur/Sharpen`, `Noise Reduction`, `Camera RAW`.
   - *Bottom-right:* **Video Scopes** (`RGB Parade`, `Waveform`, `Vectorscope` with skin-tone line, `Histogram`).

6. **Fairlight Page (Audio Post-Production / DAW)**
   - *Top strip:* `Media Pool`, `Sound Library`, `Mixer`, `Meters`, `ADR`, `Inspector`.
   - *Top-left:* Video Preview + playback controls.
   - *Top-right:* **Fairlight Audio Mixer** (channel strips with Pan, mini EQ, Dynamics [Gate/Compressor/Limiter], Plugins/VST3/AU slots, Bus Routing, Faders, Mute/Solo/Record) + right-edge **Loudness Meters** (`LUFS`, `True Peak`).
   - *Bottom:* Multi-track Audio Timeline (`Dialogue`, `SFX`, `Foley`, `Music`, `Ambience`, `Submix`, `Master`) + floating/dockable **6-Band Parametric EQ** & Automation curve controls.

7. **Deliver Page (Export & Render Queue)**
   - Full layout, presets, tabs, and live rendering progress states are detailed completely in **Section 5** below.

---

### 3. Top Menu Bar Specification (14 Dropdown Menus)

1. **Fulato Editor (App Menu)**
   - About Fulato Editor (version info dialog)
   - Check for Updates
   - Preferences... (`Ctrl+,` / `Cmd+,`) — opens global Preferences modal
   - Keyboard Customization... (`Ctrl+Alt+K` / `Cmd+Alt+K`) — interactive keybinding editor with preset selector (`Default`, `Premiere Pro`, `Final Cut Pro`, `Avid`)
   - Hide Fulato Editor / Quit Fulato Editor (`Ctrl+Q` / `Cmd+Q`)

2. **File**
   - New Project / New Bin (`Ctrl+Shift+N`) / New Timeline (`Ctrl+N`)
   - Save Project (`Ctrl+S`) / Save Project As... (`Ctrl+Shift+S`)
   - Project Manager (`Shift+1`)
   - Project Settings... (`Shift+9`) — opens Project Settings modal
   - Import > (Media files, XML, EDL, AAF, LUTs)
   - Export > (Timeline XML, EDL, AAF, LUTs, Project file)
   - Quick Export... — opens Quick Export modal (Section 5.A)
   - Media Management... (copy, trim, or consolidate unused/unneeded project media)

3. **Edit**
   - Undo (`Ctrl+Z`) / Redo (`Ctrl+Shift+Z`) / History > (action stack panel)
   - Cut (`Ctrl+X`) / Copy (`Ctrl+C`) / Paste (`Ctrl+V`)
   - Paste Attributes... (`Alt+V`) — modal to selectively copy effects, color grade, and scale/transform properties between clips
   - Delete Selected (`Backspace`) / Ripple Delete (`Shift+Backspace`) — removes clip and auto-closes gap
   - Select All (`Ctrl+A`) / Deselect All (`Ctrl+Shift+A`)
   - Insert / Overwrite > timeline edit commands

4. **Trim**
   - Selection Mode (`A`)
   - Trim Edit Mode (`T`)
   - Dynamic Trim Mode (`W`)
   - Blade Edit Mode (`B`)
   - Ripple > Start to Playhead, End to Playhead
   - Trim Start (`Ctrl+Shift+[`) / Trim End (`Ctrl+Shift+]`)
   - Extend Edit (`E`)
   - Slip Eye Opposite Eye
   - Nudge > (frame-by-frame clip/edit-point shifting left/right)

5. **Timeline**
   - Create New Timeline... (`Ctrl+N`) / Duplicate Timeline
   - Detect Scene Cuts
   - Add Transition (`Ctrl+T`) / Add Video Only Transition (`Alt+T`) / Add Audio Only Transition (`Shift+T`)
   - Split Clip (`Ctrl+\`) / Join Clips (`Alt+\`)
   - Enable / Disable Clip (`D`)
   - Create Subtitles from Audio...
   - Auto Align Clips > (waveform / timecode)
   - Checkmark toggles: Selection Follows Playhead, Snapping (`N`)

6. **Clip**
   - New Compound Clip...
   - New Fusion Clip...
   - New Adjustment Clip...
   - Decompose in Place (unpack compound/nested clips back to original clips)
   - Clip Attributes... (edit frame rate, audio channels, etc.)
   - Clip Color > (color label swatches)
   - Retime Controls (`Ctrl+R`) / Change Clip Speed... (`R`) / Freeze Frame (`Shift+R`)
   - Audio Normalization...
   - Auto Sync Audio >
   - Render Cache > / Render in Place...

7. **Mark**
   - Mark In (`I`) / Mark Out (`O`) / Mark Clip (`X`) — works on Source viewer and Timeline (also defines Deliver render In/Out range)
   - Clear In (`Alt+I`) / Clear Out (`Alt+O`) / Clear In and Out (`Alt+X`)
   - Add Marker (`M`) / Add Marker and Modify / Delete Marker (`Alt+M`)
   - Convert In/Out to Duration Marker
   - Go To > (jump to specific frame / timecode / marker / In / Out)
   - Create SubClip (`Alt+B`)
   - Flag > (submenu with colored dots: Blue, Cyan, Green, Yellow, Red)

8. **View**
   - Zoom > (viewer zoom presets & Fit)
   - Full Screen Viewer (`Ctrl+F`) / Enhanced Viewer (`Alt+F`) / Cinema Viewer (`Ctrl+P`)
   - Viewer Overlay > (Transform, Crop, Dynamic Zoom)
   - Show Safe Area > (Title Safe, Action Safe)
   - Show Guides / Rulers
   - Show Reference Wipe
   - Split Screen >
   - Timeline Thumbnail View >
   - Bypass Color Grades & Fusion FX (one-click toggle to view raw ungraded/unprocessed video)

9. **Playback**
   - Play / Stop (`Space`)
   - Loop (`Ctrl+/`)
   - Play Around / To >
   - Proxy Handling > (`Prefer Proxies`, `Disable All Proxies`) to reduce playback lag
   - Timeline Proxy Resolution > (`Full`, `Half`, `Quarter`)
   - Render Cache > (`None`, `Smart`, `User`)
   - Fusion Memory Cache >
   - Delete Render Cache >

10. **Fusion**
    - Fusion Settings...
    - Panel toggles: Bins, Spline Editor, Keyframes, Nodes
    - Tool > (categorized node insertion: Color, Composite, Blur, Mask, 3D)
    - Macro > (custom reusable effect macros)
    - Script > (Lua / Python automation scripts)
    - Arrange Tools > / Clean Up Nodes
    - Memory Cache... / Reset Composition

11. **Color**
    - Nodes > (`Add Serial` `Alt+S`, `Add Parallel` `Alt+P`, `Add Layer` `Alt+L`, `Add Outside` `Alt+O`)
    - Reset > (node / all grades)
    - Auto Color (`Alt+A`)
    - Grab Still (`Ctrl+Alt+G`) / Apply Grade
    - Versions > (create / switch grade versions)
    - Color Management >
    - LUTs >
    - Memories >
    - Split Screen
    - Lightbox (`Shift+Alt+F`)
    - Tracker
    - Magic Mask

12. **Fairlight**
    - Audio Timeline Tools submenu
    - Track Management...
    - Bus Format... / Bus Assign...
    - Link Group...
    - ADR... (automated dialogue replacement / voiceover dubbing suite)
    - Immersive Audio > (`Dolby Atmos`, `3D Audio Format`)
    - Audio Interface >
    - Normalize Audio Levels...
    - Bounce Mix to Track...
    - Loudness Meter Settings... (LUFS target configuration)
    - Batch Fade Settings...

13. **Workspace**
    - Switch to Page > (`Media`, `Cut`, `Edit`, `Fusion`, `Color`, `Fairlight`, `Deliver`)
    - Show Panel in Workspace > (show/hide individual panels)
    - Dual Screen >
    - Layout Presets > (save, load, delete custom workspace layouts)
    - Reset UI Layout
    - Video Clean Feed
    - Data Burn-In... (timecode, reel name, and watermark overlays)
    - Console (script/debug output panel)
    - Workflow Integrations > (third-party plugin/integration hooks)

14. **Help**
    - Reference Manual (built-in PDF viewer/link)
    - Tutorials & Documentation
    - Create Diagnostics Log on Desktop (system & crash log exporter)
    - Check for Updates...
    - Deactivate License (optional modular toggle; keep gracefully disabled or labeled as Free Edition when license enforcement is not active)

---

### 4. Primary Settings Modal Windows

#### A. Project Settings (Per-Project Scope)
- **Trigger:** `File > Project Settings...` (`Shift+9`) or bottom-right gear icon.
- **Layout:** Centered dark glassmorphic modal with header search bar (`Search settings`), left category sidebar with subtle active accent bar, right scrollable form panel, and footer `Cancel` / `Save` buttons.
- **Sidebar Tabs & Controls:**
  1. **Master Settings:** Resolution dropdown (`1080p`, `4K Ultra HD`, `Vertical 9:16 Reels`, plus custom WxH), Frame rate (`24`, `30`, `60 fps`), Pixel aspect ratio, Proxy resolution (`Full`, `Half`, `Quarter`), Optimized media format, Cache folder location picker. *(Seeds default values for Quick Export & Deliver.)*
  2. **Image Scaling:** Mismatched resolution scaling behavior (`Scale entire image to fit`, `Scale full frame with crop`, `Center crop with no resizing`, `Stretch frame to all corners`).
  3. **Color Management:** Color science pipeline selector (`Standard YRGB`, `Color Managed YRGB`, `ACES`) and HDR color space setup. *(Feeds Deliver Color Space & Gamma Tags.)*
  4. **Camera RAW:** RAW decoding controls (`ISO`, `White Balance`, `Exposure`, `Highlight Recovery`).
  5. **Subtitles:** Default subtitle format, character limits, and styling rules. *(Connects to Deliver > File > Subtitle Settings.)*
  6. **Fairlight:** Audio sample rate and default loudness meter standards. *(Connects to Deliver > Audio > Normalize Audio.)*
  7. **Transcription:** Speech-to-text engine & default transcription language options.
  8. **Cloud Sync:** Project sync settings and sync status configuration.
  9. **Fusion:** Fusion composition resolution, frame range, and caching presets.

#### B. Preferences (Global App & Machine Scope)
- **Trigger:** `Fulato Editor > Preferences...` (`Ctrl+,` / `Cmd+,`).
- **Layout:** Centered dark glassmorphic modal with two top-level tabs (**System** and **User**), left category sidebar, right panel controls, and footer `Cancel` / `Save` buttons.
- **System Tab:**
  1. **Memory and GPU:** RAM usage limit slider (shows total system memory), Fusion memory cache limit slider, GPU processing mode selector (`Auto`, `CUDA`, `OpenCL`, `Metal`), GPU device checklist. *(Controls hardware encoders offered in Deliver > Video.)*
  2. **Media Storage:** Add/remove media storage volumes and cache drive paths.
  3. **Decode Options:** Hardware-accelerated video decode toggles.
  4. **Video and Audio I/O:** Microphone, speaker, and external monitoring device selectors.
  5. **Control Panels:** External hardware editing/color panel detection and mapping toggles.
  6. **Internet Accounts:** Account connection cards for `YouTube`, `TikTok`, and `Vimeo`. *(Powers direct upload checkboxes in Quick Export & Deliver social presets.)*
  7. **Audio Plugins:** VST3 / AU plugin directory manager and rescan button.
- **User Tab:**
  1. **UI Language:** Interface language dropdown.
  2. **Project Save and Load:** `Live Save` toggle, Auto-save/Backup toggle, and backup interval configuration.
  3. **Editing:** Default transition duration and default still image duration inputs.
  4. **Color:** Color panel interaction and default wheel/node behavior preferences.

---

### 5. Complete Export & Deliver System (All 7 Export Screens)

#### A. Quick Export Modal (`File > Quick Export...` or Cut Page `Quick Export` button)
- **Layout:** Centered dark charcoal glassmorphic modal over dimmed workspace, title `Quick Export` + close `X`.
- **Preset Cards Row (6 clickable horizontal cards):** `H.264` (default active white/amber border), `H.265`, `ProRes`, `YouTube`, `Vimeo`, `TikTok`.
- **Dynamic Metadata Summary Table:** Auto-computed from active timeline + selected preset:
  - `Duration` (`HH:MM:SS:FF`)
  - `Resolution` (e.g., `3840 x 2160 Ultra HD` or `1080 x 1920 Vertical`)
  - `Frame rate` (e.g., `24 fps` / `60 fps`)
  - `Codec` (e.g., `H.264 Master`)
  - `Est. File Size` (calculated live from bitrate x duration)
- **Toggle Checkboxes:** `Export Video` (checked), `Export Audio` (checked), `Export Subtitles` (unchecked), `Use Proxy Media` (unchecked).
- **Footer:** `Cancel` button and bright amber `Export` button (starts export immediately and notifies/opens queue progress).

#### B. Deliver Page 3-Panel Shell Layout
- **Top Sub-Header Strip:** Left toggle `Render Settings`, Right toggle `Render Queue`.
- **Left Panel (`Render Settings`):**
  - Top horizontal icon preset strip: `Custom Export`, `H.264`, `H.265`, `ProRes`, `YouTube`, `Vimeo`, `TikTok`, `Audio Only` (with `DCP` / `Twitter` extensible in schema).
  - Shared fields: `File Name` input, `Location` path input + `Browse` folder picker, `Render` radio (`Single clip` vs `Individual clips`).
  - Sub-tabs: **`Video` | `Audio` | `File`** (orange/amber underline/fill on active tab).
  - Sticky footer button: Amber `Add to Render Queue` (adds snapshot of current settings to Render Queue; dimmed/disabled when locking is active during single-job render if backend does not support parallel queueing).
- **Center Panel:** Live Preview Viewer (auto-switches between 16:9 landscape and 9:16 portrait pillarbox view when vertical resolution is selected), thin glowing amber progress line directly beneath viewer during active render, timecode + playback transport controls, and mini render timeline underneath with highlighted blue render range bar synced to `Mark In/Out` (or Entire Timeline). Show live stereo L/R audio meter bar beneath preview when `Audio` tab is focused.
- **Right Panel (`Render Queue`):** Stacked job cards (`Job 1`, `Job 2`, ...) and sticky bottom amber button (`Render All` when idle -> swaps to `Stop` during active rendering).

#### C. Deliver > `Video` Tab & Advanced Settings (`Custom Export`)
- Checkbox: `Export Video` (checked; automatically unchecked when `Audio Only` preset is chosen).
- Controls:
  - `Format` dropdown (`MP4`, `QuickTime / MOV`, `MKV`, `WebM`, `MXF`, `GIF`, `Image Sequence`)
  - `Codec` dropdown (`H.264`, `H.265 / HEVC`, `Apple ProRes`, `DNxHR`, `AV1`, `VP9`)
  - `Encoder` dropdown (`Auto`, `NVIDIA NVENC`, `AMD AMF`, `Intel QuickSync`, `Apple VideoToolbox`, `Software / CPU` — dynamically populated from detected OS/GPU adapter)
  - `Resolution` dropdown (`1920 x 1080 Full HD`, `3840 x 2160 Ultra HD`, `1080 x 1920 Vertical`, `1280 x 720 HD`, `Custom WxH`)
  - `Frame rate` dropdown (`24 fps`, `25 fps`, `30 fps`, `50 fps`, `60 fps`, `Match Timeline`)
  - `Quality` radio: `Automatic (Best)` vs `Restrict to [25000] Kb/s` numeric input
  - `Encoding Profile` dropdown (`Auto`, `Baseline`, `Main`, `High`, `High 10`)
  - `Key Frames` dropdown (`Automatic`, `Every [N] frames`)
- Collapsible **`Advanced Settings`**:
  - `Color Space Tag` dropdown (`Same as Project`, `Rec.709`, `Rec.2020`, `P3-D65`, `sRGB`)
  - `Gamma Tag` dropdown (`Same as Project`, `Rec.709-A`, `Gamma 2.2`, `Gamma 2.4`, `PQ`, `HLG`)
  - `Data Levels` dropdown (`Auto`, `Video`, `Full`)
  - `Network Optimization` checkbox (fast-start web streaming metadata)
  - Optional `Export Alpha` checkbox (enabled for alpha-capable codecs such as ProRes 4444 / WebM VP9)

#### D. Deliver > `Audio` Tab & Loudness Normalization
- Checkbox: `Export Audio` (checked).
- Controls:
  - `Codec` dropdown (`AAC`, `Linear PCM`, `MP3`, `FLAC`, `Opus`)
  - `Bit Rate` dropdown (`128 Kb/s`, `192 Kb/s`, `256 Kb/s`, `320 Kb/s` — active for compressed codecs)
  - `Sample Rate` dropdown (`44100 Hz`, `48000 Hz`, `96000 Hz`)
  - `Bit Depth` dropdown (`16-bit`, `24-bit`, `32-bit Float`)
  - `Output Track 1` dropdown (`Main 1 (Stereo)`, `All Timeline Tracks`, `Bus 1-N`, `Timeline Track`)
  - Checkboxes: `Render one track per channel`, `Render as discrete audio tracks`
- **`Normalize Audio`** section:
  - `Enable Audio Normalization` checkbox
  - `Normalization Standard` dropdown (`YouTube`, `TikTok`, `Netflix`, `Broadcast EBU R128`, `Podcast`, `Spotify`, `Custom`)
  - `Target Loudness` numeric input (default `-14.0 LKFS` for YouTube)
  - `Target Peak Level` numeric input (default `-1.0 dBTP`)

#### E. Deliver > `File` Tab (Naming, Subtitles, Chapters & Handles)
- `Filename uses` radio: `Custom name` vs `Source name`
- `Custom name` text input (e.g., `Final_Film_4K_Master`)
- `File Subfolder` text input (e.g., `YouTube_Uploads`)
- `Use unique filenames` checkbox + radio: `Prefix` vs `Suffix`
- Collapsible **`Subtitle Settings`**:
  - `Export Subtitle` checkbox
  - `Format` dropdown (`Burn into video`, `As a separate file (.srt / .vtt)`, `Embedded captions`)
- Collapsible **`Chapters`**:
  - `Export chapters from markers` checkbox
  - `Marker Color` dropdown (`All`, `Blue`, `Cyan`, `Green`, `Yellow`, `Red`)
- `Add frame handles` numeric input (e.g., `0` `frames`)

#### F. `YouTube` Direct Upload Preset
- Clicking the `YouTube` preset card highlights it in red/amber, locks optimal defaults (`MP4`, `H.264`, 16:9 landscape preview, `-14.0 LKFS` YouTube audio norm), and appends **`YouTube Upload Settings`** inside the left panel:
  - `Upload directly to YouTube` checkbox (reads auth status from `Preferences > System > Internet Accounts`; if unlinked, shows non-blocking inline link/toast to connect account)
  - `Title` text input
  - `Description` multi-line textarea
  - `Visibility` dropdown (`Public`, `Unlisted`, `Private`)
  - `Category` dropdown (`Film & Animation`, `Education`, `Entertainment`, `Gaming`, `People & Blogs`, `Science & Technology`)
  - `Thumbnail` dropdown (`Current frame`, `Custom image...`, `Auto`)
  - `Upload chapters from markers` checkbox + colored marker dot dropdown (default `Blue`)

#### G. `TikTok` / Vertical (`9:16`) Reels & Shorts Preset
- Clicking the `TikTok` preset card highlights it in amber-orange, enables `Use vertical resolution` checkbox, sets `Resolution` to `1080 x 1920 Vertical` (`60 fps`, `MP4` / `H.264`), dynamically switches the center preview viewer into a **tall 9:16 portrait frame with dark sidebars**, and exposes:
  - `Image Scaling` dropdown (`Scale full frame with crop (Smart Reframe)`, `Scale entire image to fit`, `Center crop with no resizing`)
  - `Upload directly to TikTok` checkbox (connects via `Preferences > System > Internet Accounts`)
  - `Caption` multi-line textarea (supports hashtags, e.g., `#travel #reels #4k`)
  - `Privacy` dropdown (`Public`, `Friends Only`, `Private`)
  - `Allow Comments` checkbox

#### H. `Render Queue` Panel & Live Export Progress States
- Each job card displays media thumbnail (or audio waveform icon for audio-only exports), filename, edit pencil icon (loads job snapshot back into left Render Settings), delete `X` icon, and distinct state layouts:
  1. **Ready:** Clean card with thumbnail, filename, and `Ready`.
  2. **Rendering (Active):** Glowing amber-orange horizontal progress bar (`0%-100%`), crisp telemetry (`Rendering... 64%`, `Speed: 112 fps`, `Time remaining: 00:01:18`, `Elapsed: 00:02:10`), live frame preview update in center viewer + thin amber progress strip under the viewer, and bottom panel button switched from `Render All` to amber `Stop`.
  3. **Completed:** Green checkmark badge + `Completed`, `Rendered in 00:00:42`, and clickable folder action `Open Location` (reveals file in OS explorer via desktop bridge or triggers download in web builds).
  4. **Waiting in Queue** (plus Failed/Cancelled states with `Retry` button): Dimmed card awaiting active job completion.

---

### 6. Cross-System Wiring Matrix (Do Not Duplicate State)
- `Project Settings > Master Settings` -> seeds default resolution, frame rate, proxy resolution, and cache folder across Edit, Playback menu, Quick Export, and Deliver.
- `Project Settings > Image Scaling` -> drives mismatched aspect-ratio fitting in Edit Viewer and Deliver 9:16 Vertical preset.
- `Project Settings > Color Management` -> sets default `Color Space Tag` & `Gamma Tag` in Deliver > Video.
- `Project Settings > Fairlight` -> sets default sample rate & loudness targets in Fairlight Mixer and Deliver > Audio.
- `Preferences > System > Memory & GPU` -> filters available hardware encoders in Deliver > Video and controls cache limits in Playback/Fusion.
- `Preferences > System > Internet Accounts` -> drives OAuth connected state for `Upload directly to YouTube / TikTok` in Quick Export and Deliver.
- `Mark In / Out` & `Markers` -> defines highlighted blue export range on Deliver timeline and auto-generates YouTube/File chapters.
- `Edit / Timeline Subtitles` -> feeds `Export Subtitles` toggle in Quick Export and `Subtitle Settings` in Deliver > File.
- `Workspace > Data Burn-In` -> optionally overlays timecode/watermark onto viewer and Deliver output.

---

### 7. Deliverable Expectations
- Build clean, modular config schemas (JSON/TypeScript) driving (1) the 7 workspace pages & toolbar registry, (2) all 14 top menus + shortcut dispatcher, (3) both Settings modals, and (4) Deliver export presets (`Custom Export`, `H.264`, `H.265`, `ProRes`, `YouTube`, `Vimeo`, `TikTok`, `Audio Only`) so future tools can be added without duplicating UI code.
- Ensure keyboard navigation (`Esc` to close, arrow keys for submenus), click-outside dismissal, active checkmarks, and accessible focus states work cleanly across all 14 menus, Quick Export, Project Settings, and Preferences.
- Display crisp confirmation toasts when settings are saved, toggles change (`Snapping`, `Bypass Grades`, `Proxy Mode`), jobs are added to the Render Queue, or an export completes/stops.


লিমিট একদম কম আছে। এই ছবিগুলো দেখো, দেখে এগুলো কাজ করবে। এগুলো উপরে সাজাতে পারো যেখানে ছবি দেওয়া আছে, এবং শুধু দেখালে হবে না, প্রত্যেকটা সেটিং যেন কাজ করে এরকম ভাবে করতে হবে। আমার যখন লিমিট শেষ হয়ে যাবে, লিমিট যখন অটোমেটিক 11টার সময় চলে আসবে, অটোমেটিক যেন কাজ শুরু হয়ে যায়, কোনো পুশ করতে হবে না, এবং যত টেস্ট আছে সব করবে। আবার যদি লিমিট শেষ হয়ে যায়, আবার যখন আসবে লিমিট তখন আবার কাজ শুরু করবে, এবং কাজ যখন শেষ হয়ে যাবে তখন আবার নতুন করে চিন্তা করবে যে কি কি এখন বাকি আছে। সব স্ক্রিনশট গুলো দরকার হলে দেখবে। প্রত্যেকটা কাজ অ্যাকুরেট হতে হবে, কম বেশি হওয়া যাবে না, এবং প্রত্যেকটা লেখা বা কোনো জায়গায় লেখা বড় ছোট হয়ে গিয়েছে নাকি, কোনো ঘরের মধ্যে লেখা ছোট বড় সবকিছুই দেখবে, ডিজাইন দেখবে। ডিজাইন ভালো হতে হবে অবশ্যই। এবং সবশেষ কোনো পারমিশন নিতে হবে না, যেহেতু আমি থাকবো না, তুমি নিজে নিজে সবকিছু করবে।
