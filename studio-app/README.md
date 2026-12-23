<div align="center">

<img src="assets/icon.png" width="96" alt="Fulato Studio logo">

# Fulato Studio

**The open-source AI video editor. Ask Claude Code, Codex, Cursor, Antigravity or Gemini for a video, and watch it being edited live on your own computer.**

[![License: MIT](https://img.shields.io/badge/license-MIT-f2a93b.svg)](LICENSE)
![Runs on your computer](https://img.shields.io/badge/runs-on%20your%20computer-14b8a6.svg)
![MCP](https://img.shields.io/badge/MCP-37%20tools-6366f1.svg)

[Install](#install) · [Connect your AI](#connect-your-ai) · [What the AI can do](#what-the-ai-can-do) · [Edit by hand](#edit-by-hand) · [Safety](#safety)

</div>

<!-- intro video goes here -->

## How it works

1. **You ask.** "Make a 30 second vertical video from the clips in this folder. Cut the pauses, add captions and quiet music."
2. **Your AI edits.** It watches your clips, reads what is said, cuts, writes captions, picks music, and looks at real frames of the result to check its own work.
3. **You watch and decide.** Every step appears in the editor at `http://localhost:8770`. Change anything by hand at the same time, or press Undo to take back what the AI did.

There is no account, no watermark and no paid plan. Your videos stay on your computer. Your AI app sees only what it asks the studio for: names, transcripts and still frames.

## Install

You need Windows 10 or 11. Setup asks before it installs anything that is missing (Python, Node.js, FFmpeg).

```powershell
git clone https://github.com/mahbub9179/fulato-studio
cd fulato-studio
.\Install.bat
.\Start.bat
```

`.\Install.bat --plan` shows what would be downloaded and changes nothing. `.\Install.bat --ai` adds the large AI packages (about 3 GB) for background removal, voice and music separation, AI remove, upscaling, and faster captions on an NVIDIA card.

On macOS and Linux use `./install.sh` and `./start.sh`. These are new and have not been tested on real machines yet. Reports are welcome.

## Connect your AI

Start the studio once and open **Connect AI**. Press **Connect** beside your app, then restart that app.

Or do it yourself:

| App | How |
| --- | --- |
| Claude Code | `claude plugin marketplace add mahbub9179/fulato-studio` then `claude plugin install fulato-studio@fulato-studio` |
| Codex | `codex plugin marketplace add mahbub9179/fulato-studio` then `codex plugin add fulato-studio@fulato-studio` |
| Gemini CLI | `gemini extensions install https://github.com/mahbub9179/fulato-studio` |
| Antigravity | `agy plugin install <the fulato-studio folder>` |
| Cursor, Windsurf, VS Code, Claude desktop | Connect AI in the studio |
| Any other app with MCP | command `node`, argument `<the fulato-studio folder>/connect/bridge.mjs` |

The plugin brings the tools and a skill that teaches the AI how to cut well. When the studio is not running, the connection starts it.

Then try:

> Make a short vertical video from talk.mp4 in my Downloads folder. Cut the pauses, add captions, a title and quiet music. Show it to me when it is done.

## What the AI can do

| | |
| --- | --- |
| **Look** | See frames of any clip, read a transcript with times, look at the edited film |
| **Cut** | Add, split, trim, move and delete, remove pauses, change speed, cut on the beat |
| **Words** | Captions, titles, highlights, word-by-word motion |
| **Picture** | Color, filters, effects, transitions, zooms, picture-in-picture, keep the subject in a vertical frame |
| **Sound** | Voice-over, original music, sound effects, music that gets quiet under speech, loudness |
| **Repair** | Smooth slow motion, stabilize, remove the background or an object, sharpen, separate voice and music |
| **Several cameras** | Line them up by their sound and cut to whoever speaks |
| **Languages** | Captions, and a new voice in another language at the same times |
| **Effects** | More than 100 effect nodes: glow, light, film, keying, particles, 3D, and shaders the AI writes itself |
| **Code** | Whole films or single graphics from HTML with GSAP, or from React, with 450 ready blocks |
| **Finish** | Export MP4, HEVC, AV1, WebM, ProRes, DNxHR, GIF, PNG, TIFF or EXR sequences, or only the sound |

### Text the way you want it

Say "I don't like this caption style" and the AI writes a new one in CSS. The caption stays normal text on the timeline, so you can still retype it, move it or change the style yourself.

### Video from code

The AI can write a scene as HTML with GSAP or as a React component that is drawn for every frame:

```tsx
import { useCurrentFrame, useVideoConfig, spring, AbsoluteFill } from "fulato"

export default function Scene() {
  const frame = useCurrentFrame(), { fps } = useVideoConfig()
  return <AbsoluteFill style={{ background: "#0f1115", alignItems: "center", justifyContent: "center" }}>
    <h1 style={{ color: "#fff", fontSize: 140, scale: spring({ frame, fps }) }}>Hello</h1>
  </AbsoluteFill>
}
```

A scene becomes a clip on the timeline. Change its words on the **Scenes** page, or ask the AI for another version and it takes the place of the old one.

## Fulato Studio, HyperFrames or Remotion?

All three can make video from code, and all three work with AI agents. Which one fits depends on the job.

| | Fulato Studio | HyperFrames | Remotion |
| --- | --- | --- | --- |
| Best at | Editing any video with your own AI and your own hands, on one timeline | HTML video in scripts and pipelines, and a hosted editor | Video inside a React codebase |
| Scenes from code | HTML with GSAP, and React | HTML with GSAP and other libraries | React |
| Editor | Included: timeline, color page, effect nodes, audio mixer | HyperFrames Studio, in the browser or as an app | Preview studio; an editor template is sold separately |
| Account | None | None for the open-source tools; a free HeyGen account for the hosted Studio | None |
| Cloud rendering | No, everything runs on your computer | Yes | Yes |
| License | MIT | Apache-2.0 for the open-source tools | Its own license, free for individuals and companies of up to three people |

Fulato Studio renders its scenes and exports with HyperFrames, so its 450 blocks are here too. Choose HyperFrames for HTML video in your own scripts or in the cloud. Choose Remotion to build video into a React product or to render at scale. Choose Fulato Studio when you want your AI to do the editing while you keep a full editor in your hands, with no account.

*Checked in December 2026. If something here is out of date, please open an issue.*

## Edit by hand

Fulato Studio is a full editor without any AI: a timeline with tracks, keyframes, a color page with wheels, curves and scopes, a node-based effects page, an audio mixer, templates, captions and batch export.

## Safety

- The studio answers only this computer. Other devices are off until you turn them on, and each one needs a pairing code.
- Each AI connection has its own key. You can remove one, pause all AI editing, or switch it off in **Connect AI**.
- The AI can't delete or overwrite your original files. It can read only media you imported or named.
- Every AI change is a step you can undo.

## Built with

[HyperFrames](https://github.com/heygen-com/hyperframes) renders the exports, with [GSAP](https://gsap.com), [FFmpeg](https://ffmpeg.org), [React](https://react.dev), [FastAPI](https://fastapi.tiangolo.com), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) and [MediaPipe](https://github.com/google-ai-edge/mediapipe). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Fulato Studio is also part of [FULATO](https://github.com/mahbub9179/fulato-ai-assistant), a free AI assistant for your computer.

## License

[MIT](LICENSE)
