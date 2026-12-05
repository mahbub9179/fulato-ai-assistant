---
name: video-edit
description: Edit a raw talking video automatically (cut silences and fillers, captions, music, colour, zooms, 2D cartoon look, 9:16 reels) with a live before/after preview in the app's Video Studio. Use when the user gives a video and asks to edit, cut, caption, or make it vlog / 2D / cinematic / reel / podcast style, or asks to change an edit.
---

# Video edit

## Use the built-in tools (best)
1. `edit_video(path, style, request)`: `path` can be just the file name (it is found on Desktop, Videos, Downloads,
   Documents). Styles: `vlog`, `2d` (cartoon), `cinematic`, `reel` (9:16), `podcast`, `clean`. Put any extra wishes in
   the user's words in `request` ("no music, title: Dhaka trip"). It runs in the background; the Video Studio opens
   with the preview when it is done. Tell the user it started.
2. Changes: `change_video_edit(request, style="")` re-renders the last edit in seconds (the transcript is reused):
   "remove the music", "softer music", "bigger captions", "captions in the middle", "make it vertical",
   "black and white", "more colourful", "faster", "cut more" / "less cutting", "no zoom", "title: …", "4k", or a new style.
3. `video_jobs_status()` tells what is running or done.

Never change or delete the original: every version is a new file in `Videos\Edited` (`name-style.mp4`, `-v2`, …).

## Running the engine by hand (only if the tools are missing)

```
& "{PYTHON}" "{SKILL}\autoedit.py" "C:\path\to\video.mp4" --style vlog --opts "{\"music\": false}"
```

`--style` clean|vlog|2d|cinematic|reel|podcast · `--lang auto|bn|en` · `--out new.mp4` · `--reuse` (use the
transcript saved next to `--out`). `--opts` JSON: gap, captions, caption_style (classic|pop), caption_size,
caption_pos (bottom|middle), zoom, grade (none|warm|vivid|cool|cinematic|bw), cartoon, aspect (original|9:16|16:9|1:1),
letterbox, music (true|false|path), music_volume, title, speed (0.8–1.5), cut, quality (1080p|4k|720p).
The last line starts with `DONE` and the output path.

## Notes
- `{PYTHON}` is `{ROOT}\.venv\Scripts\python.exe`. `{SKILL}` is this skill's folder.
- Music: files in `Music\MAHBUB`, NCS tracks in `Desktop\NCS MUSIC`, otherwise a generated royalty-free bed.
  The voice ducks the music automatically.
- Filters work at 1080p by default (4× faster on 4K phone video); say "4k" for full size. NVENC GPU encoding,
  CPU fallback by itself.

## Editing by hand (Video Studio editor)
In the app: Video Studio → **New project**, or **Edit by hand** on a finished auto edit (its cuts and captions open
on the timeline). Timeline with video, text and music tracks: trim, split (S), reorder, speed 0.25–4×, volume,
text with fonts, colours, outline and animations, music. Captions follow the video when clips change. Export renders
with HyperFrames on this PC (`tools\hyperframes`, GPU); "HyperFrames preview" opens the exact frame preview on localhost.

Effects (per clip, from the inspector): 17 colour looks with strength, brightness/contrast/saturation/warmth/
vibrance/highlights/shadows, vignette, film grain, blur, pixelate, glow; movement (zoom in/out, pan); blurred
background behind a "whole picture" clip. Transitions: click the diamond between two clips — crossfade, dip to
black, flash, slide, slide up, zoom, wipe. Overlays (the layers button in Media): stickers, logos, picture-in-picture,
with position, size, see-through, rounded corners, animation, and green/blue/any-colour background removal.
Text animations: fade, pop, slide, zoom, bounce, blur, word by word. The editor preview is close; the HyperFrames
preview and the export use the real colour shaders.

Video Studio home: drop a video and say what you want in your own words ("cut the silences, add captions, no
music"). There are no style buttons; the style is read from the words. Edits show live progress and can be deleted
(the edited file goes to the Recycle Bin, the original is never touched).

Smart tools (left panel of the editor, all on this PC): auto captions (Whisper, Bangla model for Bangla; 4 styles,
words per caption, fix the words in a list), clean voice (ffmpeg noise removal + loudness), auto reframe (finds the
face from skin tone, otherwise the most eye-catching area; fine-tune with Framing), cut to the beat (librosa beat
tracking; moves cuts onto beats). Templates: one click sets colour, movement, transitions and caption style; save
your own.

## Who can use it
Video Studio is for admins until it is launched. Admin → Sign-in → "Customers can use Video Studio" (`features.video_studio`, off by default) opens it to every account. While it is off, customers do not see the Studio, its tasks or toasts, every `/api/video/*` call answers 403, and the edit_video tools are hidden from their phone/browser commands. The PC itself (voice, desktop app) counts as the owner.
