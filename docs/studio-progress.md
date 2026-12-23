# Studio work: where it stands

Read `docs/studio-brief.md` first. Update this file after every finished piece.

## Done and tested
- 8 pages (Media, Photo, Cut, Edit, Effects, Color, Audio, Deliver), node engine, mixer, 200-tool list (`docs/studio-tools-200.md`).
- Script cut, Angles and automatic switch, face refinement, 3D camera track, Lottie, 5.1 and mono sound files.

- Render engine with a saved queue (every format, project defaults, loudness, subtitles, chapters, cover, burn-in).
- Top menu bar with 14 menus, own shortcuts and presets; Project Settings and Preferences windows.
- Quick Export and the full Deliver page: tried with real exports (sizes, frame rate, color tags, range, single clips, other shapes, YouTube text and chapters, stop, retry, order, own presets), at 1280, 1366, 1600 and 1920, on the phone page, and with an older engine that has no queue.
- The 7 pages follow section 2 of the brief: panel buttons at the top of each page, page bar with Home and Project Settings at the bottom, amber accent, two viewers in Edit and Fusion, mixer beside the timeline in Cut and Edit, master meter, Fusion media pool, templates, particle, 3D and tracking groups, xxHash64 in the Clone Tool, Smart Reframe window. Every panel button was pressed both ways; layout checked at 1280, 1366, 1440, 1600 and 1920 on all pages.
- Bengali for menus, windows, page bars and Deliver (1220 texts), checked at 1280 and 1600 for cut texts. The settings were measured by what they change. HDR files are 10 bit and carry the brightness of the master; loudness, names, frame handles, pixel shape and the queue by mouse were measured in real files. A render that Windows cuts off is tried once more.

- Preview against export, picture by picture (PC and phone): looks, film styles, effects, transitions, texts and their styles, word-by-word moves, clip moves, node effects, overlays, blend modes. All match apart from scaling sharpness. Known difference: a chroma key on a still picture is measured by chroma on the phone and by RGB distance on the PC.
- A cut changes nothing: a clip with a start, end and repeating animation, two effects and particles, a text and an overlay with noise were cut twice; before and after the cut the export is the same frame by frame. `lt` = seconds a piece had already run, `lo` = the same for its repeating animation. `li` and `le` = seconds a cut took off before and after a piece, for start effects. Shortest clip: 0.05 s. Known: a cut inside a start animation (the first half second) ends that animation there.
- Moving the start of an item by mouse or to the playhead goes through `headBy` / `startBy` in Editor.tsx. Bypass, big viewers, second window, full screen, trim tool, roll, slide, dynamic trim and swaps were tried one by one.
- Paint, blur, clone, windows, pickers and the planar tracker by hand; the photo page with remove, upscale and expand.
- Preview programs: `sandbox.end_with_us` ties them to the engine, `studio.stop_previews` runs before a project or its cache is deleted (`pk9.py`, `pdel.mjs`). A grade saved as a LUT gives the picture of the grade (median 1 of 255). Files dropped on a bin.
- Paused films go through `goTo` in Editor.tsx: 40 steps each at 25, 30 and 60 fps show the right frame (`fr.mjs`). Face refinement (all 14 directions) and a 3D text on a tracked camera look the same in preview and export (`sm.mjs face|camt`).
- Missing files: `lost` in the media list, `studio_media.find`, the Missing bin and panel on the Media page (`lost.mjs`). Subtitles from the video, the audio tracks or both, PC and phone (`studio_ai.spoken_parts`, `phoneListen.captions`).
- Media page by hand: corrected copies (3D, progressive, turned, frame rate), gather copy / master / trim and use them, smart bins, spoken word search. Fast review, video-only and audio-only transitions, the HyperFrames preview, 4K export (45.6 dB against the source). Button texts measured in 145 views at 1600 and 111 at 1366.
- Recording takes, sound sync, fader automation, single frames, naming windows, linked dragging.

## Second brief (`docs/studio-brief-2.md`)
- One menu, Production, opens every window. Frontend `app/src/studio/prod/`, backend `assistant/studio_prod.py` (`POST /api/video/studio/prod/<what>`), saved in the project under `prod`.
- Script and paper edit, formats and story templates, shot log, stringout, cut stages with Picture Lock, change list, cut A / cut B, project password, credits, subtitle tools with SCC, quality check of the film and of the finished file, rights and cue sheet, notes, milestones, screeners with a hidden pattern, turnover, masters, archive, folder tree.
- Deliver: NTSC rates with drop-frame timecode, interlaced files, shutter, 2-pass and constant rate, DPX, textless, 5.1 and 7.1, stems, a note about AI in the file.
- Outside programs are looked for and used when found, never downloaded: DCP-o-matic, asdcplib, braw-decode, REDline, art-cmd, dovi_tool, hdr10plus_tool, pyaaf2. None of them is on the PC this was built on, so those paths were only tested up to the call.

## Third brief
`docs/studio-brief-3.md`: 56 more tools, all there. AI expand (11) existed and was kept.
- One menu, Creator, opens the windows. Frontend `app/src/studio/kit/`, backend `assistant/studio_kit.py` (`POST /api/video/studio/kit/<what>`) and `assistant/studio_live.py` for recording.
- Tried with real material: clock drift (a recording 300 ppm off: found, corrected, 0 ppm left), an uneven phone-style video, own fonts in an export and in the archive, a cutout with words behind the person, the three voice and stereo effects in the mixer, pen pressure, watched folders, exports that go on after a stop.
- Outside programs are looked for and used when found, never downloaded: lip-sync, eye contact, voice keeping, NDI bridge, rclone, OpenFX host. None is on the PC this was built on.
- Not tried: messages and uploads to real services, sleep or shutdown after an export (replaced by a note in the tests), a real controller, a real phone, click zoom with real clicks, stock search results dragged from the internet, B-roll with a real match, covers for plates, text and screens on a real picture.

## Next, in this order
1. The points under "Not tried" above.
2. Push and release only when the owner says so.

## How to test
Scratchpad `C:/Users/MAHBUB/AppData/Local/Temp/claude/s/436654194689/scratchpad`: `bld.sh` builds to its own `dist`, `eng.py` is the test engine (port 8775), `sx.mjs` drives it. Never build a broken `app/dist`: the owner's engine serves it live.
