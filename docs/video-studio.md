# Video Studio

Open **Video Studio** in the side bar. Choose videos or photos, or start empty in the shape you need. Everything stays on your PC.

## The pages

| Page | What it is for |
| --- | --- |
| Media | Files, bins, ratings, missing files |
| Photo | Photos with the same tools as film |
| Cut | A fast cut with large thumbnails |
| Edit | The timeline with all tracks |
| Effects | Effects as nodes |
| Color | Wheels, curves, scopes, looks and LUTs |
| Audio | The mixer, voice repair, loudness |
| Deliver | Export, more than one at a time |

Switch **Pro** off at the top for a simple editor with only the common tools. All tools with their names and keys: **F2**.

## Notes and approval

Stop the film where something should change, open **Notes** and write it down. **Approve this version** says that the film is ready; any
change to the film takes the approval back.

**Show it to somebody** makes a 720p draft: one HTML file that opens anywhere without the internet, or a link in your own network that
stops after seven days or when you end it. FULATO puts no draft on the internet.

## Connect AI

An AI app that speaks [MCP](https://modelcontextprotocol.io) can edit in the Video Studio, with the account and the model you already have.
Only the admin can connect one, on the PC that runs FULATO.

1. Open **Video Studio, Connect AI**.
2. Press **Connect** beside your app: Claude Code, Codex, Cursor, Antigravity, Gemini CLI, Claude desktop, Windsurf or VS Code.
3. Restart that app and ask for a video.

FULATO changes only its own entry in the settings of the app and keeps a copy of the old file. FULATO has to be open while the AI works.

- **Watch.** Each change appears on the timeline while it happens. The page is locked for that time.
- **Stop** at the top right ends the work and opens the page at once. The Emergency Stop of FULATO does the same.
- **Undo.** Every group of changes by the AI is one step of Undo.
- **My rules** are given to every AI app with every video, such as "captions in white, two lines at most".
- **Ask me before the final export** makes every final export wait for your approval.

An AI app sees the projects and files of the admin who connected it, and nothing of the other accounts.

## Scenes

**Scenes** holds moving graphics made from code. Take one from the library, change its words and colors, and put it on the timeline. A
connected AI app can write new ones. Scenes in HTML work everywhere; scenes in React need the scene builder, which the installer adds.

## Packs

**Creator, Add-on Packs** brings looks, LUTs, text designs, effects and motion scenes from other people: a `.fulato-pack.zip`, a single file
(`.fulato-look.json`, `.cube`, `.fulato-text.json`, `.glsl`), or the address of a repository on GitHub. Installing a pack runs nothing. **Make
a Pack** in the same window saves yours as a file. A pack may have 200 items and 200 MB. Give only what is yours to give.
