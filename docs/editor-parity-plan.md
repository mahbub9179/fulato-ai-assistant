# Fulato Editor: parity plan from the reference screen recording (2026-12-19)

Reference: a 2-minute screen recording of a commercial desktop editor (owner's own recording, not in the repo).
Rule: match the layout depth and feature count with original code, names, icons and visuals. No copied assets, logos or names. Everything free and on this PC.

## What the reference has

| Area | Reference | Fulato today |
|---|---|---|
| Top tool tabs | 11 tabs across the top: Media, Audio, Text, Stickers, Effects, Transitions, Captions, Filters, Adjustment, Templates, AI | 9 tabs in a left rail |
| Library layout | Each tab has a left category list (Favorites, Trending, New, themed groups), a search box, and a grid of picture thumbnails with name, star (favourite) and download badge | One flat list per tab, no categories, no search (except media), no favourites |
| Effects | Hundreds, video effects + body effects, each with a picture showing the result | 5 effects as text chips + 6 film looks |
| Transitions | Many in groups (Overlay, Light, Camera, 3D, Blur, Basic, Slide, Glitch) with picture thumbnails | 8 as text chips |
| Filters | Groups (Featured, Life, Landscape, Portrait, Mono, Movies, Retro) with photo thumbnails | 12 presets with thumbnails of the user's clip |
| Text | Add text, text effects (styled word tiles), text templates, auto captions, local captions | 8 presets |
| Stickers | Category list + big sticker grid, shapes | 24 emoji + user pictures |
| Audio library | Music categories, sound effects; rows with cover, title, length, star, download | Only the user's own audio files |
| Captions | Auto captions (language, bilingual), caption style templates grid, auto lyrics | Auto captions + 4 styles |
| Adjustment | Adjustment layer, LUT import (.cube/.3dl) | Colour in inspector; no adjustment layer, no LUT |
| Inspector: Video | Sub-tabs Basic / Remove BG / Mask / Retouch; Transform (scale, uniform scale, X/Y fields, rotate, align buttons), Blend, Stabilize, quality, noise, optical flow, flicker, motion blur, Canvas + Apply to all; each section has checkbox, reset and keyframe | Basic / Cutout / Mask / Enhance with sliders |
| Inspector: Audio | Basic / Voice changer; volume dB, fades, normalize loudness, enhance voice, reduce noise, separate audio, fill channel | Volume dB, fades, reduce noise |
| Inspector: Animation | In / Out / Combo, category chips, grid of animated thumbnails | 7 presets + keyframe graph |
| Inspector: Adjust | Basic / HSL / Curves / Colour wheel / Mask, LUT, colour match, save preset, apply to all | Lightroom-style panel (done) |
| Timeline | Long tool bar, track header with lock / hide / mute, cover frame | Fewer tools, lock only |

## Phases (commit after each)

1. Library shell for every tab: category list, search, favourites (saved on this PC), thumbnail grid rendered from the user's own frame, hover = live preview in the player, click = apply, drag onto the timeline.
2. Content depth with original, locally rendered work: 60+ effects, 40+ transitions in groups, 40+ filters in groups, 30+ text styles, caption style templates, 150+ stickers (original SVG set + emoji), shapes.
3. Inspector depth: Video Basic sections with checkbox/reset/keyframe, uniform scale, X/Y number fields, align buttons, Canvas + Apply to all; Animation In / Out / Combo grids; Audio: normalize loudness, voice changer (pitch presets), fill channel.
4. Adjustment layer + LUT (.cube) import, track hide / mute, cover frame.
5. Optional free asset packs (CC0 music, sound effects) with a real download button and licence shown, only from sources that allow it.
