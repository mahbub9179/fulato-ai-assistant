# CapCut desktop (10.0) vs Fulato editor: gap list

Checked by opening CapCut 10.0.0.4298 on this PC (2026-12-19) and going through every panel. Only the
feature list is used; no CapCut code, art, names of assets or icons are copied.

Note on counts: CapCut's stickers, effects, music, templates and text styles come from its online
library (thousands, many Pro-only). Fulato is free and offline-first, so it matches the *tools* one by
one and keeps growing its own original assets; it does not try to clone a cloud catalogue.

## Left library tabs

| CapCut tab | What it has | Fulato now | Gap |
|---|---|---|---|
| Media | Import, Record, Yours, Generate, Spaces, Library, Timeline, Subprojects | Media pool, upload, record voice, sample scenes | Record screen/camera, subprojects |
| Audio | Music by mood (Christmas, Phonk, Vlog, Funny, Reggaeton, Beauty, Fitness, Travel, Birthday, Cute, Tense, Dreamy, Peace, Romantic, Sorrow, Epic...), Sound effects, Generate | 12 made sound effects, user music, beat sync | Mood music library (needs free licensed music) |
| Text | Add text, Text effects (Trending, Classic, NEW, Hits, Animation, Food, Textile, Manuscript, Metal, Glow, Textured, Mono, Blue, Red, Yellow...), Text template, Auto captions, Local captions, AI font | 22 presets, 27/21/16 motions, captions | **Text effect styles: glow, metal, gradient, 3D, textured** |
| Stickers | ~25 categories (Trending, Emoji, Love, Frame, Animal, Gaming, Ribbon, Shapes, Icons...) | Emoji + 3 sticker packs | More categories, shapes, frames, animated stickers |
| Effects | Video effects (Trending, Party, Motion, 3D, Light, Retro, Glitch, Distortion, Decor, Intro & Outro...), Body effects | 74 effects | Body effects (need person mask), intro/outro set |
| Transitions | Overlay, Light, Camera, 3D, Blur, Basic, Slide, Glitch, Distortion, Mask | 35 | More: mask wipes, light leaks, camera moves |
| Captions | Auto captions (language), bilingual, templates, auto lyrics, add captions | Auto captions, 17 styles, word highlight | Bilingual captions, lyrics mode |
| Filters | Featured, Life, Landscape, Portrait, Winter, Mono, Movies, Retro, Night, Cool, Warm, Food, Photo booth, CCD... | 81 | OK (more categories) |
| Adjustment | Custom adjustment layer, LUT | Done | — |
| Templates | Online templates | 6 looks | Offline template packs |

## Clip inspector (right side)

| CapCut | Fulato | Gap |
|---|---|---|
| Video > Basic: transform, align, blend, stabilize, enhance quality, reduce noise, optical flow, AI remove, AI expand, relight, auto reframe, remove flickers, motion blur, canvas | most, + new upscale/stabilize | Remove flickers, motion blur, canvas blur/colour per clip (have bg blur), AI remove/expand (big models) |
| Video > Remove BG | Done (BiRefNet) | — |
| Video > Mask: 9 shapes (line, mirror, circle, rect, star, heart, text, pen, brush) | rect / ellipse crop | **Mask shapes with feather, invert, rotate** |
| Video > Retouch: face, body, hair presets | — | Face beauty (AI, later) |
| Audio > Basic: volume, fades, normalize, enhance voice, translator, reduce noise, separate audio, fill channel | all except translator | Voice translator (later) |
| Audio > Voice changer: filters / characters / speech to song, tiles | 26 as small chips | **Tile grid with categories and search** |
| Speed: standard, curve, velocity | standard + 6 curves | Velocity presets (= more curves) |
| Animation: In / Out / Combo, categories Basic, Light, Glitch, Mask, 3D, Vibration | text only | **Clip In / Out / Combo animations** |
| Adjust: auto adjust, color match, color correction, LUT, HSL, curves, color wheel, mask | all except color match | Color match |

## Timeline

Toolbar: select/blade, undo/redo, split, trim left/right, delete, mark, freeze, crop, auto-captions,
reverse, mirror, rotate, fit... Right-click menu: copy/cut/paste attributes, delete, edit, AI tools,
split scenes, transcript, separate audio, extract audio, compound clip, save preset, export selected
clips, deactivate, replace clip, restore LUT, range, render.

Fulato has most of these. Gaps: **transition button between clips is too small to find**, paste
attributes, compound clip, replace clip, export selected range, save preset.

## Order of work

1. Library look: CapCut-like named tiles with category chips and search everywhere (voice changer first).
2. Clip In / Out / Combo animations (preview + export), reusing `motion.json`.
3. Clear transition button between clips.
4. Text effect styles (glow, gradient, metal, 3D, outline stacks) + more stickers/shapes/frames.
5. Mask shapes, paste attributes, replace clip, compound clip.
6. Responsive layout at every width.
