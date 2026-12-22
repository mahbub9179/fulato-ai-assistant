# Studio work: where it stands

Read `docs/studio-brief.md` first. Update this file after every finished piece.

## Done and tested
- 8 pages (Media, Photo, Cut, Edit, Effects, Color, Audio, Deliver), node engine, mixer, 200-tool list (`docs/studio-tools-200.md`).
- Script cut, Angles and automatic switch, face refinement, 3D camera track, Lottie, 5.1 and mono sound files.

## Next, in this order
1. Top menu bar with 14 menus (`app/src/studio/menu/*`).
2. Project Settings and Preferences windows.
3. Quick Export and the full Deliver page.
4. Match the pages to the pictures.
5. Check text sizes and layout at 1280, 1600, 1920 and on the phone.
6. Unit tests in 4 groups, live security test, build `app/dist`, commit on this PC, row in AGENTS.md, CHANGELOG.
7. Look again for what is missing.

## How to test
Scratchpad `C:/Users/MAHBUB/AppData/Local/Temp/claude/s/436654194689/scratchpad`: `bld.sh` builds to its own `dist`, `eng.py` is the test engine (port 8775), `sx.mjs` drives it. Never build a broken `app/dist`: the owner's engine serves it live.

## Render engine (written, no render tried yet)

- `assistant/deliver.json`: containers, codecs, profiles, encoders, loudness targets. The new Deliver page must read this same file.
- `assistant/studio_render.py`: checked settings (`spec`), encoder probe, a queue saved in the project (`rq`), final FFmpeg encode, sound tracks, loudness, subtitles, chapters.
- `assistant/server.py`: `GET .../encoders`, `GET .../projects/{pid}/rq`, `POST .../rq/{add,edit,remove,order,start,stop,reveal}`.
- Checked: `spec()` on two inputs and the encoder probe (NVENC, QuickSync and CPU work here; AMF does not).
- Next: restart the test engine, render short clips in every container, check them with ffprobe, test stop and restart, add unit tests.
- Then: 14 menus, Project Settings, Preferences, Quick Export, Deliver page, page layouts, size checks, all tests, AGENTS.md row, local commit.
