<div align="center">

<img src="docs/images/hero.png" alt="FULATO on a Windows PC and an Android phone" width="100%">

# FULATO

**A voice assistant that works on your own computer and phone.**<br>
It answers, writes, reads your files and controls Windows, in any language, online or offline.

[![License: MIT](https://img.shields.io/badge/license-MIT-2f8cff.svg)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/mahbub9179/fulato-ai-assistant?color=10b981&label=release)](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4)
![Android](https://img.shields.io/badge/Android-8%2B-3ddc84?logo=android&logoColor=white)

[Features](#features) · [Screenshots](#screenshots) · [Windows](#install-on-windows) · [Android](#install-on-android) · [How to use](#how-to-use) · [Security](#security)

</div>

---

FULATO is free and open source. It needs an AI to think with, and you choose which: a free key from Google Gemini, Groq, OpenRouter, GitHub Models or Cerebras, a paid key, or models that run on your own PC without internet.

## Features

**FULATO Bloom**
- **Say it, and it is done on your PC.** Tap the flower and talk: Bloom sees the screen, opens programs, clicks, types and answers in your language. A free, open-source alternative to Skydive, for Windows.
- **You stay in charge.** Talk to it while it works to stop or change the task, move the mouse and it waits, and it asks before it sends, deletes or pays.
- **Teach it once.** Show Bloom a task a single time, and later one sentence does it. What it did is listed, and much of it can be undone.
- **On the phone too.** With the APK from GitHub, Bloom reads the screen, taps and types in any app, and reads and answers notifications. You turn that on yourself in Android's settings.
- **Also without the internet.** With an AI on your PC that can see, Bloom works offline, more slowly.
- **On the phone** the flower stays above other apps. It opens apps, chats and calls by name, sets alarms and starts navigation.
- It works with the API key you already use, and Emergency Stop ends everything it is doing.

**Everyday**
- **Talk or type**, in any language. Answers can be read aloud.
- **In any Windows program:** mark text and press Alt+Space to rewrite, translate or answer it, then put the result back in one click. Ctrl+Alt+D types what you say.
- **Reminders, alarms and notes.** "Remind me at 6 PM to call Sam."
- **Routines:** a morning digest with weather, reminders and calendar, or a routine of your own.
- **Translate** text, speech and pictures.
- **Meetings:** record or paste, then get the summary, the decisions and the to-do list.

**Work**
- **Documents:** create and edit Word, Excel, PowerPoint and PDF files. You see every edit before it is saved.
- **Ask your files:** search your own documents by meaning. Every answer names the file it came from.
- **Research** with sources you can open.
- **Autopilot:** give it a goal and watch it work through the steps. Risky steps wait for your OK.

**Your PC and phone**
- **PC control:** open apps, files and websites, play music, change the volume, type, take screenshots.
- **The phone app** works alone with your key, or together with your PC. Chats and memory stay the same on both over your own Wi-Fi.
- **On the phone:** a home-screen bar, "Ask FULATO" for marked text in any app, and files shared from other apps.

**More**
- Plugins for Gmail, Calendar, Drive, GitHub, Notion, Slack and Telegram.
- Skills, agents and MCP servers.
- Accounts for family or customers. Each one has private chats, memory and keys, and customers never control the PC.
- Video editing is a program of its own: [Fulato Studio](https://github.com/mahbub9179/fulato-studio).

## Screenshots

<table>
  <tr>
    <td width="66%"><img src="docs/images/home.png" alt="Home screen on Windows"></td>
    <td width="34%"><img src="docs/images/mobile.png" alt="Phone app"></td>
  </tr>
  <tr>
    <td align="center"><b>Home</b>: greeting, quick actions and the conversation</td>
    <td align="center"><b>Phone</b>: the same assistant in your pocket</td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><img src="docs/images/agents.png" alt="Plugins, skills and agents"></td>
    <td width="50%"><img src="docs/images/models.png" alt="Optional AI providers"></td>
  </tr>
  <tr>
    <td align="center"><b>Add-ons</b>: plugins, skills and agents in one place</td>
    <td align="center"><b>Models</b>: offline by default, online providers optional</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/safety.png" alt="Emergency stop and paired devices"></td>
    <td width="50%"><img src="docs/images/signin.png" alt="Sign-in screen"></td>
  </tr>
  <tr>
    <td align="center"><b>Safety</b>: emergency stop and paired devices</td>
    <td align="center"><b>Sign in</b>: accounts for family, team or customers</td>
  </tr>
</table>

<img src="docs/images/settings.png" alt="Phone settings in the light and dark themes, and the AI provider list" width="100%">
<p align="center"><b>Phone settings</b>: compact, with Light and Dark themes and your own API keys</p>

## How it fits together

```
 ┌───────────────────────────── Your Windows PC ─────────────────────────────┐
 │  FULATO engine (Python)  ──  voice in/out · AI brain · tools · accounts   │
 │        ▲                                                                   │
 │        │  http://localhost:8765                                            │
 │  FULATO.exe (desktop app)        any browser on the PC                     │
 └────────▲───────────────────────────────────────────────────────────────────┘
          │  same Wi-Fi (or a secure tunnel), paired with a 6-digit code
   FULATO.apk (Android phone)
```

The **engine** does all the work on your PC. The **desktop app**, the **browser page** and the **phone app** are windows into it. So you install the engine once, and then add the apps.

## Requirements

| | With an API key | Fully offline |
|---|---|---|
| **System** | Windows 10 or 11, 64-bit | Windows 10 or 11, 64-bit |
| **Graphics** | Any | NVIDIA with 8 GB or more recommended |
| **Memory** | 4 GB | 16 to 32 GB |
| **Free disk space** | About 500 MB | About 25 GB |
| **Phone (optional)** | Android 8 or newer | Android 8 or newer, on the same Wi-Fi |

The installer adds what is missing: Python 3.11, [Node.js](https://nodejs.org), [Git](https://git-scm.com), and [Ollama](https://ollama.com) for offline models.

## Install on Windows

1. Download **`FULATO.exe`** from the [latest release](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest) and open it.
2. Confirm the setup. It downloads about 300 MB into `%LOCALAPPDATA%\FULATO` and makes the shortcuts.
3. Choose an admin password. Open PowerShell in the FULATO folder and run:
   ```powershell
   .venv\Scripts\python -m assistant.accounts set-admin-password
   ```
   It asks for the password without showing it, and tells you the address to sign in with.
4. Sign in. The start guide helps you add a free key.

`FULATO.exe` is not signed yet, so Windows may warn about an unknown publisher. Every release has `SHA256SUMS.txt` and a signed provenance file (`FULATO.intoto.jsonl`) to check the download with.

**From source:** download the [ZIP](https://github.com/mahbub9179/fulato-ai-assistant/archive/refs/heads/main.zip) or clone the repository, then run `Install-Assistant.bat`. It continues where it stopped when you run it again. `Install-Assistant.bat --offline` also gets the offline models.

**Offline models later:** open **Settings > Local AI** and choose what fits your PC.

## Install on Android

1. On the phone, open the [latest release](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest) and download **`FULATO.apk`**.
2. Open the file. Android asks once whether your browser may install apps.

**Without a PC:** stay on the API key tab, choose a provider, tap **Get key**, paste the key and tap **Save & Start**. Keys and chats are stored encrypted on the phone.

**With your PC:**
1. On the PC, open **Settings > General > Connect a phone** and switch it on. It shows an address, a 6-digit code, a certificate fingerprint and a QR code.
2. On the phone, open **Connect to PC**, enter them or scan the code, and sign in.

You can remove a phone at any time in **Admin > Devices**.

## How to use

| Shortcut | What it does |
|---|---|
| **Alt+Space** | Small window over any program. Works on the text you marked. |
| **Ctrl+Alt+D** | Types what you say, where the cursor is. |
| **Ctrl+Alt+J** | Small window that listens at once. |
| **Ctrl+Shift+Backspace** | Emergency stop. |
| `/` in a chat | All commands. |

Things to try: "Open Notepad", "Volume 40", "What is on my screen?", "Make an Excel sheet of my monthly expenses".

**Online and offline.** The switch is in the top bar. Offline, speech, AI and voices stay on your PC. Online adds web search and the providers you added.

**Starting and closing.** Opening `FULATO.exe` starts everything, closing the window ends it. FULATO does not start with Windows. In a browser on the same PC it is at http://localhost:8765 while it runs.

**Update.** Settings tells you when there is a new version. From source: `git pull`, then `Install-Assistant.bat`. Accounts, chats and settings stay in the `data` folder.

### Troubleshooting

| Problem | Fix |
|---|---|
| "Could not find the FULATO engine" | Run `Install-Assistant.bat` first, and keep `FULATO.exe` inside the FULATO folder. |
| The app opens but does not answer | Make sure Ollama is running (only for offline models; its icon is in the tray). Check `logs\assistant.log`. |
| It does not hear me | Check the microphone in Windows sound settings, or press **Ctrl+Alt+J** and speak. |
| The phone cannot connect | Same Wi-Fi? Is **Settings > General > Connect a phone** on? Try the PC address again, and allow FULATO through the Windows firewall. |
| The pair code does not work | Codes change. Use the one shown on the PC now. |

## Security

FULATO can control a real computer, so it is locked down by default:
- **Customers never control the PC.** Customer accounts get chat, search, skills, agents and their own private reminders, notes and memory.
- **Private accounts.** Each account's chats, memory, API keys and model choice are its own. One account never sees another's messages.
- **Per-device pairing.** The 6-digit pair code only gives a device its own revocable key. Unused devices expire after 30 days.
- **Emergency stop.** One button blocks every PC action, ends running commands and stops speech. Only the PC itself can turn it off.
- **Owner approval.** Commands, file writes and shutdown asked for from another device, and risky commands from anywhere, wait for **Allow** on the PC.
- **Encrypted secrets.** API keys, bot tokens and OAuth secrets are sealed with Windows DPAPI. The data folder is readable only by your Windows user.
- **Audit log.** Every tool call is written to `logs/audit.jsonl`.
- **Closed sign-up.** New installs do not allow public sign-up. The owner creates or invites customer accounts, or opens sign-up in **Admin**.

Found a security problem? See [SECURITY.md](SECURITY.md) and report it privately, never in a public issue.

## Project layout

| Path | What it holds |
|---|---|
| `assistant/` | The engine: voice in and out, the AI brain, tools, accounts, security and the local API |
| `app/src/` | The shared UI (React), used by the desktop app, the browser and the phone |
| `app/src-tauri/` | Desktop app (Tauri: window, tray, hotkey, starts the engine) |
| `app/android/` | Android app project (Capacitor) |
| `setup/` | The installer with live progress |
| `skills/` | Built-in skills |
| `tests/` | Unit and live tests |

## Roadmap

- Signed Windows installer
- FULATO in the Play Store
- Publishing to YouTube and social media, with your approval

## Contributing

Pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md), and run the tests before you send one:
```powershell
.venv\Scripts\python -m unittest discover -s tests -p "test_*.py"
```

## Credits and licenses

The code in this repository is [MIT](LICENSE). The models and tools are downloaded by the installer, and each keeps its own license (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the full list):
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) ·
[chatterbox-finetuning](https://github.com/gokhaneraslan/chatterbox-finetuning) (Apache-2.0) ·
[Kokoro](https://github.com/thewh1teagle/kokoro-onnx) (Apache-2.0) ·
[Silero VAD](https://github.com/snakers4/silero-vad) (MIT) ·
[Ollama](https://ollama.com) models (each under its own license) ·
[Windows-MCP](https://github.com/CursorTouch/Windows-MCP) (MIT) ·
[scrcpy](https://github.com/Genymobile/scrcpy) (Apache-2.0)
