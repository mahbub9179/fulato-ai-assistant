# Fulato Studio: what comes next

Written 2026-12-23 after the owner's remark that text, motion and effects made with HyperFrames and Remotion look better than ours. Goal: everything those two can do, plus our own extras. Check an item off only after looking at the result.

**State today (counted):** 22 text designs, 74 text effects, 46 opening and 36 closing text animations, 5 font choices plus the 5 font families of the designs, 467 effects, 257 transitions. HyperFrames' 452 ready blocks can be used by AI apps through `find_blocks` and `make_scene`.

**Why theirs looks better:** the AI writes the look and movement of each moment by hand and starts from ready blocks. Ours lets the AI fall back on plain titles, and the blocks are not used unless it searches for them.

## 1. Text and fonts
- [ ] 100 or more text designs in groups: vlog, funny, gaming, news, cinema, business, sport, wedding, religious, horror, neon, handwritten, 3D
- [ ] Many more fonts for Bengali, English, Arabic, Hindi and other scripts, only open licenses (list with sizes; the owner says yes before the download)
- [ ] Font search with a live preview in the person's own words
- [ ] Kinetic typography: words that build, stack, swap, follow the voice or the beat
- [ ] At least 30 caption styles, all in every language
- [ ] Look at all 45 typography, 17 text and 33 caption blocks of HyperFrames; bring over what we lack, with credit
- [ ] Save an own design and use it again

## 2. Motion graphics
- [ ] The 452 blocks as a library with moving previews in the editor, for hand editing too, not only for AI
- [ ] Put a block over a video on its own track, see-through, and change its words, colors and time in the Inspector
- [ ] Sets made for each other: title, lower third, score, versus card, end card, subscribe, chat, map, chart
- [ ] Reaction and meme graphics: arrows, circles, zooms, stamps, stickers, emoji bursts

## 3. Effects like After Effects
- [ ] Text behind a person, text that follows a hand or object, masks that move
- [ ] Particles, light, glitch, shake, speed ramps, 3D camera, morphs: compare each with HyperFrames side by side
- [ ] Depth and blur without cut hair in cut-outs

## 4. How the AI works
- [ ] The guide tells every AI app: never plain text; search blocks first; write an own scene when none fits; never the same design, movement or sound twice in a row
- [ ] Free music, funny music, sounds, pictures and videos: search, download and place them from the AI tools, with license and credit kept
- [ ] Recipes for vlog, reel, podcast, ad, explainer, gaming and news
- [ ] The same brief given to HyperFrames, Remotion and Fulato Studio, results next to each other for the owner to judge

## 5. Rendering and speed
- [ ] Show which part runs on the graphics card and which on the processor
- [ ] Faster looks, checks and exports, measured against HyperFrames with real numbers
- [ ] Edit at once while an HDR video converts in the background

## 6. Already promised
- [ ] The owner's remarks on the rendered vlog
- [ ] The page locks completely while an AI works, until all of its work is done (owner, 2026-12-23): no playing, no preview, no other page or option. Only this project's page on localhost, never the PC. It shows what the AI is doing. One safe way out stays: Stop the AI. It unlocks by itself when the AI is done or its connection is gone
- [ ] "Show in folder" on the "Your video is ready" message must open the folder with the file selected, in front of the browser (cause found: the folder does open, but behind the browser; `reveal` in `assistant/studio.py`, `studio_render.py` and `studio_routes.py` must raise that window)
- [ ] Add Fulato Studio to Claude Code
- [ ] Update of FULATO for the project name hole in 1.6.0 (when the owner agrees)
- [ ] Intro video and repository page

Remotion's own code is never copied (its license does not allow that); the same looks are built with our own code. HyperFrames is Apache-2.0 and is credited.
