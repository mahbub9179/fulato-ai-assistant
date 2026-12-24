# Fulato Studio: what comes next

Written 2026-12-23 after the owner's remark that text, motion and effects made with HyperFrames and Remotion look better than ours. Goal: everything those two can do, plus our own extras. Check an item off only after looking at the result.

**State on 2026-12-24 (counted):** 131 text designs in 18 groups, 28 of them for captions; 452 ready motion graphics in the editor and for AI apps; 42 tools for AI apps; film plans for 11 kinds of film.

**The owner's order (2026-12-24):** put right what was wrong, no comparison tests with HyperFrames or Remotion, publish on GitHub with a designed page, then test slowly by hand and correct.

## 1. Text and fonts
- [x] 100 or more text designs in groups: vlog, funny, gaming, news, cinema, business, sport, wedding, religious, horror, neon, handwritten, 3D
- [ ] Many more fonts for Bengali, English, Arabic, Hindi and other scripts, only open licenses (list with sizes; the owner says yes before the download)
- [ ] Font search with a live preview in the person's own words
- [ ] Kinetic typography: words that build, stack, swap, follow the voice or the beat
- [ ] At least 30 caption styles, all in every language (28 done)
- [ ] Look at all 45 typography, 17 text and 33 caption blocks of HyperFrames; bring over what we lack, with credit
- [ ] Save an own design and use it again

## 2. Motion graphics
- [x] The 452 blocks as a library with moving previews in the editor, for hand editing too, not only for AI
- [ ] Put a block over a video on its own track, see-through (done), and change its words, colors and time in the Inspector (now: in the Motion window, before it is placed)
- [ ] Sets made for each other: title, lower third, score, versus card, end card, subscribe, chat, map, chart
- [ ] Reaction and meme graphics: arrows, circles, zooms, stamps, stickers, emoji bursts

## 3. Effects like After Effects
- [ ] Text behind a person, text that follows a hand or object, masks that move
- [ ] Particles, light, glitch, shake, speed ramps, 3D camera, morphs
- [ ] Depth and blur without cut hair in cut-outs

## 4. How the AI works
- [x] The guide tells every AI app: never plain text; search blocks first; write an own scene when none fits; never the same design, movement or sound twice in a row
- [ ] Free music, funny music, sounds, pictures and videos from the AI tools, with license and credit kept (search tried for real, download only in a unit test so far)
- [x] Recipes for vlog, reel, podcast, ad, explainer, gaming and news

## 5. Rendering and speed
- [x] Show which part runs on the graphics card and which on the processor (live during an export, highest values afterwards; NVIDIA cards)
- [ ] Faster looks, checks and exports
- [ ] Edit at once while an HDR video converts in the background

## 6. Already promised
- [ ] The owner's remarks on the rendered vlog
- [x] The page locks completely while an AI works, until all of its work is done (owner, 2026-12-23): no playing, no preview, no other page or option. Only this project's page on localhost, never the PC. It shows what the AI is doing. One safe way out stays: Stop the AI. It unlocks by itself when the AI is done or its connection is gone
- [x] "Show in folder" on the "Your video is ready" message must open the folder with the file selected, in front of the browser (cause found: the folder does open, but behind the browser; `reveal` in `assistant/studio.py`, `studio_render.py` and `studio_routes.py` must raise that window)
- [ ] Add Fulato Studio to Claude Code
- [ ] Update of FULATO for the project name hole in 1.6.0 (when the owner agrees)
- [x] Intro video and repository page

Remotion's own code is never copied (its license does not allow that); the same looks are built with our own code. HyperFrames is Apache-2.0 and is credited.

## 7. Not tested by hand yet
Named tracks beyond 50, notes and rules, saving on the Scenes page, video background removal, stabilize, motion blur, flicker, face retouch, sharpen, remove object and extend picture through an AI app, animated GIF, three.js in a React scene, see-through export, cameras cut by speech, versions, a real download of free media, pairing another device, the phone layout, a run from Claude Code itself, macOS and Linux.
