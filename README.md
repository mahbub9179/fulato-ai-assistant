<div align="center">

<img src="docs/images/hero.png" alt="FULATO on a Windows PC and an Android phone" width="100%">

# FULATO

**Your own JARVIS-style AI voice assistant for Windows and Android.**<br>
It runs on your PC, understands **all languages and voices**, talks back and controls your computer, with or without the internet.

[![License: MIT](https://img.shields.io/badge/license-MIT-2f8cff.svg)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/mahbub9179/fulato-ai-assistant?color=10b981&label=release)](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4?logo=windows&logoColor=white)
![Android](https://img.shields.io/badge/Android-8%2B-3ddc84?logo=android&logoColor=white)
![Offline first](https://img.shields.io/badge/offline-first-10b981)
![All languages](https://img.shields.io/badge/voice-all%20languages%20supported-f59e0b)

[Features](#features) · [Screenshots](#screenshots) · [Install on Windows](#-install-on-windows-step-by-step) · [Install on Android](#-install-on-android-step-by-step) · [How to use](#how-to-use) · [Security](#security) · [Downloads](#downloads)

</div>

---

**বাংলায়:** FULATO একটা ব্যক্তিগত AI ভয়েস অ্যাসিস্ট্যান্ট, যেটা আপনার নিজের পিসিতে চলে। নাম ধরে ডাকলে সাড়া দেয়, সব ভাষা বোঝে, কথা বলে উত্তর দেয়, আর পিসির কাজ করে দেয়: অ্যাপ খোলা, গান বাজানো, ভলিউম, রিমাইন্ডার, স্ক্রিন দেখে উত্তর দেওয়া। ইন্টারনেট ছাড়াও চলে। ফোনের অ্যাপ দিয়ে দূর থেকেও কথা বলা যায়। ইনস্টল করার ধাপগুলো নিচে [Windows](#-install-on-windows-step-by-step) আর [Android](#-install-on-android-step-by-step) অংশে আছে।

## Features

| | |
|---|---|
| 🎙️ **Wake word and voice** | Say its name and talk. Understands all languages: speech-to-text runs offline with Whisper large-v3 (99+ languages), plus a Bangla-tuned model. |
| 🗣️ **Natural voices** | All voices supported: offline voices on your PC (Kokoro, chatterbox) or any online voice in any language when you want. |
| 🧠 **Local AI brain** | Thinks on your PC with Ollama models (Qwen, Gemma). Add Gemini, Groq, OpenRouter and more if you like: every API is optional. |
| 🖥️ **PC control** | Opens apps, files and websites, plays music, controls volume and media, types text, takes screenshots, locks the PC. |
| 👀 **Screen helper** | Looks at your screen and answers questions about it. |
| ⏰ **Reminders, alarms, notes** | "Remind me at 6 PM to call Sam." Alerts arrive on the PC and the phone, and can go to Telegram. |
| 🗂️ **Workspaces** | Writing, documents, research, code, design and video studios. Create and edit Excel, PowerPoint, Word and PDF files, with a preview before any edit is saved. |
| 🔎 **Ask your files** | Searches your own documents by meaning, in any language, and answers with the file it came from, or says when the answer is not there. |
| 🚀 **Autopilot** | Give it a goal: it plans the steps, works through them and checks each one. Risky steps wait for your approval. |
| 🌐 **Browser helper** | Opens websites in its own separate browser profile, reads pages and fills simple forms. Risky clicks wait for your approval. |
| 🔀 **Model picker** | Choose the AI model beside the chat box, or leave it on Auto. Every account has its own API keys and models. |
| 🔌 **MCP tool servers** | The owner can connect Model Context Protocol servers (local or HTTP). Calls ask first, and customers never see them. |
| 💻 **Code and voice in the workspace** | Coloured code in the editor and in answers, speak-to-type, and Listen to hear an answer read aloud. |
| 🧩 **Skills and agents** | Install skills from GitHub, teach new ones, or pick a specialist agent (code reviewer, data analyst and more). |
| 📱 **Phone app** | Android app that talks to your PC over Wi-Fi or a secure tunnel. |
| 👥 **Accounts** | Owner, admins and customer accounts. Each account's chats, memory and keys are private. Customers can never control your PC. |
| 🛡️ **Safety first** | Emergency stop, per-device pairing, owner approval for risky actions, encrypted secrets and an audit log. |

## Screenshots

<table>
  <tr>
    <td width="66%"><img src="docs/images/home.png" alt="Home screen on Windows"></td>
    <td width="34%"><img src="docs/images/mobile.png" alt="Phone app"></td>
  </tr>
  <tr>
    <td align="center"><b>Home</b>: greeting, quick actions, system status and the conversation</td>
    <td align="center"><b>Phone</b>: the same assistant in your pocket</td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><img src="docs/images/agents.png" alt="AI agents"></td>
    <td width="50%"><img src="docs/images/models.png" alt="Optional AI providers"></td>
  </tr>
  <tr>
    <td align="center"><b>Agents</b>: specialists for code, data, business and more</td>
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

| | Minimum | Recommended |
|---|---|---|
| **System** | Windows 10 or 11, 64-bit | Windows 11 |
| **Graphics** | Any (smaller models, slower) | NVIDIA GPU with 8 GB+ VRAM (tested on an RTX 3090 Ti) |
| **Memory** | 16 GB RAM | 32 GB RAM |
| **Disk** | About **25 GB** free for the offline models | An SSD |
| **Phone** | Android 8 or newer | On the same Wi-Fi as the PC |

Free software it needs (the installer tells you if one is missing): [Python 3.11](https://www.python.org/downloads/), [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com), [Node.js 20+](https://nodejs.org) and [Git](https://git-scm.com).

---

## 🖥️ Install on Windows (step by step)

> Takes about 10 minutes of your time, plus the model download (about 25 GB, depending on your internet).

**Step 1. Install the free tools**
Install Python 3.11, uv, Ollama, Node.js and Git from the links above. Use the default options. When the Python installer opens, tick **"Add python.exe to PATH"**.

**Step 2. Get FULATO**
Pick one:
- **Easy way:** download the [source ZIP](https://github.com/mahbub9179/fulato-ai-assistant/archive/refs/heads/main.zip), right-click it → **Extract All**, and put the folder somewhere simple, such as `C:\FULATO`.
- **With Git:** open PowerShell and run:
  ```powershell
  git clone https://github.com/mahbub9179/fulato-ai-assistant.git C:\FULATO
  ```

**Step 3. Run the installer**
Open the folder and double-click **`Install-Assistant.bat`**.
- A progress window shows each part, the GB downloaded and the time left.
- It is safe to close it and run it again: it continues where it stopped and skips what is already there.

**Step 4. Add the desktop app**
Download **`FULATO.exe`** from the [latest release](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest) and put it **inside the FULATO folder** (next to `Install-Assistant.bat`). It finds the engine there by itself.
You can also skip this step and double-click **`Start-App.bat`**, which opens the same app.

> Windows may show **"Windows protected your PC"** because the app is not code-signed yet. Click **More info → Run anyway**.

**Step 5. Sign in for the first time**
On the first start FULATO creates the owner (admin) account. To see its sign-in once, open PowerShell in the FULATO folder and run:
```powershell
.venv\Scripts\python -m assistant.accounts show-admin
```
Sign in, then change the password in **Admin → My account**.

**Step 6. Say hello**
Say the assistant's name, or press **Ctrl+Alt+J** anywhere, and talk. Closing the window hides it to the tray. Right-click the tray icon to quit or to turn on **Start with Windows**.

---

## 📱 Install on Android (step by step)

> The phone app needs FULATO running on your PC first (see the Windows steps above).

**Step 1. Turn on phone access on the PC**
In FULATO on the PC open **Settings → Phone** and turn on **Allow phones on my Wi-Fi**. You will see the **PC address**, a **6-digit pair code** and a QR code.

**Step 2. Download the app on your phone**
On the phone, open the [latest release](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest) and tap **`FULATO.apk`** to download it.

**Step 3. Allow the install**
Open the downloaded file. Android asks to allow apps from this source: tap **Settings → Allow from this source**, then go back.
<sub>On some phones this is under **Settings → Security → Install unknown apps**.</sub>

**Step 4. Install and open**
Tap **Install**, then **Open**. If Play Protect warns about an unknown developer, tap **More details → Install anyway**.

**Step 5. Pair with your PC**
Enter the **PC address** and the **pair code** shown on the PC (or scan the QR code), then sign in with your account.
The phone gets its own key. You can remove it any time in **Admin → Devices** on the PC.

**Step 6. Talk**
Tap the microphone and speak, or type. The phone and the PC must be on the same Wi-Fi, or use a secure tunnel to reach the PC from anywhere.

---

## How to use

### Desktop app or browser
- **Desktop app:** `FULATO.exe` or `Start-App.bat`.
- **Browser on the same PC:** run `run.bat`, then open **http://localhost:8765**.

| Command | What it does |
|---|---|
| `run.bat` | Voice mode: say the name, then your command |
| `run.bat --text` | Type commands in the console |
| `run.bat --no-voice` | Text only, no speech in or out |
| `run.bat --selftest` | Offline check without a microphone |

### Things to try
- "What's the time?" · "Open Notepad" · "Volume 40" · "Play some music"
- "Remind me at 6 PM to call Sam"
- "What is on my screen?"
- "Make an Excel sheet of my monthly expenses"

### Online and offline
The **Auto / Online / Offline** switch is in the top bar.
- **Offline:** speech, AI and voices all run on your PC. No internet and no API keys.
- **Online / Auto:** adds web search, live answers, YouTube, online voices and the AI providers you add in **Settings → API Keys**.

### Give it your own name
Open **Settings** and type any name, or edit `config/assistant.json`:
```json
"name": "Friday",
"wake_words": ["friday", "ফ্রাইডে"]
```

### Update to a new version
- **Git:** `git pull` in the FULATO folder, then run `Install-Assistant.bat` again.
- **ZIP:** download the new ZIP, copy your old `data` and `config` folders into it, then run `Install-Assistant.bat`.
- Download the new `FULATO.exe` and `FULATO.apk` from [Releases](https://github.com/mahbub9179/fulato-ai-assistant/releases). Your accounts, chats and settings stay in the `data` folder.

### Troubleshooting

| Problem | Fix |
|---|---|
| "Could not find the FULATO engine" | Run `Install-Assistant.bat` first, and keep `FULATO.exe` inside the FULATO folder. |
| The app opens but does not answer | Make sure Ollama is running (its icon is in the tray). Check `logs\assistant.log`. |
| It does not hear me | Check the microphone in Windows sound settings, or press **Ctrl+Alt+J** and speak. |
| The phone cannot connect | Same Wi-Fi? Phone access turned on in **Settings → Phone**? Try the PC address again, and allow FULATO through the Windows firewall. |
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

Found a security problem? Please open a [private security advisory](https://github.com/mahbub9179/fulato-ai-assistant/security/advisories/new) instead of a public issue.

## Project layout

| Path | What it holds |
|---|---|
| `assistant/` | The engine: voice in and out, the AI brain, tools, accounts, security and the local API |
| `app/src/` | The shared UI (React), used by the desktop app, the browser and the phone |
| `app/electron/` | Desktop app shell (window, tray, hotkey, starts the engine) |
| `app/android/` | Android app project (Capacitor) |
| `setup/` | The installer with live progress |
| `skills/` | Built-in skills |
| `tests/` | Unit and live tests |

## Roadmap

- [x] Offline voice loop (all languages), PC tools, local web page
- [x] Desktop app, browser and responsive layout
- [x] Android app that controls the PC by voice
- [x] Accounts, customer isolation, device pairing, emergency stop
- [x] Autonomous agent mode with task planning (Autopilot)
- [x] Model selector beside the chat box
- [x] Documents: create and edit PDF, Word, Excel, PowerPoint
- [x] Search your own files, memory you can see and delete
- [x] MCP tool servers (owner only)
- [x] Browser automation (separate browser profile, approval for risky clicks)
- [x] Private API keys, models, chats and memory for every account
- [ ] YouTube and social media publishing (official APIs, with approval)
- [ ] Signed installer and auto-update

## Contributing

Pull requests are welcome. Please run the tests before you send one:
```powershell
.venv\Scripts\python -m unittest discover -s tests -p "test_*.py"
```

## Credits and licenses

The code in this repository is [MIT](LICENSE). The models and tools are downloaded by the installer, and each keeps its own license (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)):
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) ·
[whisper-large-v3-turbo-bn](https://huggingface.co/mozilla-ai/whisper-large-v3-turbo-bn) (Apache-2.0) ·
[chatterbox-bangla](https://huggingface.co/jongy5/chatterbox-bangla) (MIT) ·
[chatterbox-finetuning](https://github.com/gokhaneraslan/chatterbox-finetuning) (Apache-2.0) ·
[Kokoro](https://github.com/thewh1teagle/kokoro-onnx) (Apache-2.0) ·
[Silero VAD](https://github.com/snakers4/silero-vad) (MIT) ·
[Ollama](https://ollama.com) models (each under its own license) ·
[Windows-MCP](https://github.com/CursorTouch/Windows-MCP) (MIT) ·
[scrcpy](https://github.com/Genymobile/scrcpy) (Apache-2.0)

---

## Downloads

<div align="center">

| | Platform | Download | Install guide |
|:---:|---|---|---|
| 🖥️ | **Windows 10 / 11** (desktop app) | [**FULATO.exe**](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest) | [Windows steps](#-install-on-windows-step-by-step) · needs the engine (`Install-Assistant.bat`) |
| 📱 | **Android 8+** (phone app) | [**FULATO.apk**](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest) | [Android steps](#-install-on-android-step-by-step) · pairs with your PC |
| 🌐 | **Any browser** on the PC | http://localhost:8765 | Built in, nothing to download |
| 📦 | **Source code + installer** | [Download ZIP](https://github.com/mahbub9179/fulato-ai-assistant/archive/refs/heads/main.zip) | Or `git clone` |

All versions are on the [**Releases**](https://github.com/mahbub9179/fulato-ai-assistant/releases) page.

<sub>FULATO · MIT License</sub>

</div>
