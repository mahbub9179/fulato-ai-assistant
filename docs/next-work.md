# Fulato editor: next work (numbered)

The owner says a number ("1", "2" ...) and that item is done in full: build, test in the app and in a real
export, commit locally (no push), add an AGENTS.md row. Rules: own code only, free and offline, no CapCut
assets. Details of what CapCut has: `docs/capcut-gap-list.md`.

1. ~~**CapCut-style tile grids in every panel.**~~ Done 2026-12-20. Effects, Filters, Transitions, Stickers, Audio (music and
   sound effects), Captions, Media and AI Tools: named tiles, category list, search, favourites, same look
   as the Text effects grid. Check at 1024, 1280, 1440 and 1920 wide: nothing squashed, cut off or overlapping.
2. ~~**More animation and transitions.**~~ Done 2026-12-20. Clip animation categories like CapCut (Basic, Light, Glitch, Mask, 3D,
   Shake), about 30 more In/Out moves in `assistant/motion.json`; about 25 more transitions (mask wipes,
   light leaks, camera moves, glitch, blur) so there are 60+.
3. ~~**More effects and filters.**~~ Done 2026-12-20. Intro/outro effects, party, light, retro, distortion, decor: up to 120+
   effects in `assistant/effects.json`; filters split into CapCut-like categories (Life, Landscape, Portrait,
   Movies, Retro, Night, Food...). Body effects using the person cutout (glow outline, shadow copy, aura).
4. ~~**Audio library.**~~ Done 2026-12-20 (music is composed on this PC instead of downloaded; see AGENTS.md). Free CC0 music packs by mood (vlog, funny, calm, epic, love...) and more sound effects,
   downloaded only when asked and checked by SHA-256 (`assistant/asset_packs.py`); voice changer
   characters grow to 40+.
5. ~~**Captions.**~~ Done 2026-12-20. Bilingual captions (second line translated on this PC), lyrics mode for songs, 15+ more
   caption templates, caption search and replace.
6. ~~**Timeline tools.**~~ Done 2026-12-20. Export only the selected clips or a range, save clip settings as a preset, record
   camera or screen into Media, edit inside a compound clip (open it, change, re-render).
7. ~~**Remaining AI tools.**~~ Done 2026-12-20. Colour match between clips, remove flicker, motion blur, face retouch (smooth skin,
   brighten face) on this PC.
8. ~~**Final check.**~~ Done 2026-12-20. Go through `docs/capcut-gap-list.md` again with CapCut open, test every panel and an
   export, update the list.

## Done (2026-12-20): mobile + pro UI + many more assets (see AGENTS.md). Next: build AI remove, AI expand and AI video on the downloaded models.

Done and committed: phone layout (export on top, preview, timeline, tools bar at the bottom, panels as
bottom sheets), centred workspace tabs, no cut-off labels, project names Fulato 1, 2, ...; 448 music
tracks (14 moods x 32, `assistant/music_gen.py` `_grow`) and 256 more sounds in 8 categories
(`assistant/sfx_gen.py`), Audio panel with All sounds / All music and a Make all button.
A background run was making all packs into data/studio/packs (log: scratchpad packs.log); if it did not
finish, press Make all in Audio or run `asset_packs.install(id)` for each sounds/music pack.

Left to do, in order:
1. Restart the engine, check the Audio panel (counts, play, insert) on phone and PC sizes.
2. Filters: 81 -> 240+ (each of the 10 categories 30+) by adding original recipes to `assistant/filters.json`.
3. Effects (154) and transitions (63): each category 30+ (variants of existing recipes).
4. Text presets (72) toward 200, each category 30+.
5. Test on 375 px and 1280 px, one export, AGENTS.md row, commit (no push), reply in Bengali.
6. Optional AI models are downloading to data/models via `scripts/get-models.py` (re-run it to resume):
   stickers, MediaPipe face / landmarks / selfie multiclass, LaMa ONNX (AI remove), SDXL inpainting fp16
   (AI expand), Wan2.1 T2V 1.3B (AI video). Build those tools on them; in the app each model must be an
   optional per-user download (never bundled).
