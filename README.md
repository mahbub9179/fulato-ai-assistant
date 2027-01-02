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

## Features

| | |
|---|---|
| 🎙️ **Wake word and voice** | Say its name and talk. Understands all languages: speech-to-text runs offline with Whisper large-v3 (99+ languages). |
| 🗣️ **Natural voices** | All voices supported: offline voices on your PC (Kokoro, chatterbox) or any online voice in any language when you want. |
| 🧠 **Flexible AI brain** | Start immediately with Free APIs (NVIDIA NIM, Gemini, Groq, OpenRouter, GitHub Models, SambaNova, Cerebras, Mistral, Hugging Face) or Paid APIs (Anthropic Claude, OpenAI, DeepSeek, Grok, Perplexity, Together, Fireworks), or download the optional local Ollama models for 100% offline use. |
| 🖥️ **PC control** | Opens apps, files and websites, plays music, controls volume and media, types text, takes screenshots, locks the PC. |
| 👀 **Screen helper** | Looks at your screen and answers questions about it. |
| ⏰ **Reminders, alarms, notes** | "Remind me at 6 PM to call Sam." Alerts arrive on the PC and the phone, and can go to Telegram. |
| 🌅 **Routines** | A morning digest with weather, reminders and calendar, or a routine of your own. They run at their time and can be read aloud. |
| ⌨️ **In any Windows program** | Mark text and press Alt+Space to ask about it, then put the answer back in one click. Ctrl+Alt+D types what you say. |
| 🗂️ **Workspaces** | Writing, documents, research, code and design studios. Create and edit Excel, PowerPoint, Word and PDF files, with a preview before any edit is saved. |
| 🎬 **Editing videos** | That is a free program of its own: [Fulato Studio](https://github.com/mahbub9179/fulato-studio). |
| 🔎 **Ask your files** | Searches your own documents by meaning, in any language, and answers with the file it came from, or says when the answer is not there. |
| 🚀 **Autopilot** | Give it a goal: it plans the steps, works through them and checks each one. Risky steps wait for your approval. |
| 🌐 **Browser helper** | Opens websites in its own separate browser profile, reads pages and fills simple forms. Risky clicks wait for your approval. |
| 🔀 **Model picker** | Choose the AI model beside the chat box, or leave it on Auto. Every account has its own API keys and models. |
| 🔌 **MCP tool servers** | The owner can connect Model Context Protocol servers (local or HTTP). Calls ask first, and customers never see them. |
| 💻 **Code and voice in the workspace** | Coloured code in the editor and in answers, speak-to-type, and Listen to hear an answer read aloud. |
| 🧩 **Skills and agents** | Install skills from GitHub, teach new ones, or pick a specialist agent (code reviewer, data analyst and more). |
| 📱 **Phone app** | Android app works standalone with any Free or Paid API key (no PC required), or pairs securely over HTTPS with your PC for PC control and offline models. |
| 🔄 **Phone and PC together** | Chats and memory stay the same on both, over your own Wi-Fi, without a cloud. |
| 👆 **Quick on the phone** | Home-screen bar to ask, talk or translate, "Ask FULATO" for marked text in any app, and PDFs shared from other apps. |
| 🖼️ **Share as a picture** | Turn an answer into a clean picture for a post or a story, in any language. |
| 👥 **Accounts** | Owner, admins and customer accounts. Each account's chats, memory and keys are private. Customers can never control your PC. |
| 🛡️ **Safety first** | Emergency stop, per-device pairing, owner approval for risky actions, encrypted secrets and an audit log. |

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
    <td width="50%"><img src="docs/images/agents.png" alt="Plugins, skills, agents and apps"></td>
    <td width="50%"><img src="docs/images/models.png" alt="Optional AI providers"></td>
  </tr>
  <tr>
    <td align="center"><b>Add-ons</b>: plugins, skills, agents and apps in one place</td>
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

| | API Mode (Fast Setup — Default) | Full Offline Mode (Optional ~25 GB) |
|---|---|---|
| **System** | Windows 10 or 11, 64-bit | Windows 10 or 11, 64-bit |
| **Graphics** | Any | NVIDIA GPU with 8 GB+ VRAM recommended (tested on RTX 3090 Ti) |
| **Memory** | 4 GB RAM | 16–32 GB RAM |
| **Disk** | ~500 MB free | About **25 GB** free for offline LLM & voice models (SSD recommended) |
| **Phone** | Android 8 or newer (works standalone with any API key, no PC needed) | Android 8+ on the same Wi-Fi to pair with your PC |

Free tools needed on Windows (**installed automatically** by the installer if missing): Python 3.11 (via [uv](https://docs.astral.sh/uv/)), [Node.js LTS](https://nodejs.org), [Git](https://git-scm.com), and [Ollama](https://ollama.com) (only needed if you download offline models).

---

## 🖥️ Install on Windows (step by step)

> **Fast ~2-minute setup (~300 MB):** The ~25 GB offline AI & voice models are **optional** and skipped by default. You can start chatting right away with any **Free API key** (NVIDIA NIM, Google Gemini, Groq, OpenRouter, GitHub Models, SambaNova, Cerebras, Mistral, Hugging Face) or **Paid API key** (Anthropic Claude, OpenAI, DeepSeek, xAI Grok, Perplexity, Together, Fireworks) — and download the offline models anytime from inside the app.

**Option A — Single-file install (recommended)**
1. Download **`FULATO.exe`** (~5 MB native Tauri v2 desktop app) from the [latest release](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest) and open it.
2. Confirm automatic setup when asked. FULATO downloads the setup files to `%LOCALAPPDATA%\FULATO`, installs any missing tools (`uv`, `Git`, `Node.js`, `Ollama`, `Python 3.11`) via Windows `winget`, sets up the core engine, creates Desktop and Start Menu shortcuts, and launches FULATO automatically.

**Option B — From source ZIP or Git**
1. Download and extract the [source ZIP](https://github.com/mahbub9179/fulato-ai-assistant/archive/refs/heads/main.zip) (or run `git clone https://github.com/mahbub9179/fulato-ai-assistant.git C:\FULATO`).
2. Double-click **`Install-Assistant.bat`** inside the folder (fast core install, ~300 MB).
   - Want the full ~25 GB offline models installed up front? Run `Install-Assistant.bat --offline` instead.
   - Safe to close and run again: it resumes where it stopped and skips finished steps.
   - When finished, it creates Desktop and Start Menu shortcuts and launches **`FULATO.exe`**, which starts the local engine (`http://127.0.0.1:8765`) automatically in the background whenever opened.

> Note: `FULATO.exe` is currently unsigned. You can verify every release file with `SHA256SUMS.txt` and the signed Sigstore provenance (`FULATO.intoto.jsonl`) attached to each release.

**First sign-in**
On the first start FULATO creates the owner (admin) account. To see its sign-in once, open PowerShell in the FULATO folder and run:
```powershell
.venv\Scripts\python -m assistant.accounts show-admin
```
Sign in, then change the password in **Admin → My account**.

**Add a Free or Paid API key (recommended for instant start)**
1. Open **Settings → API Keys**.
2. Under **Free API** (NVIDIA NIM, Google Gemini, Groq, OpenRouter, GitHub Models, SambaNova, Cerebras, Mistral, Hugging Face) or **Paid API** (Anthropic Claude, OpenAI, DeepSeek, xAI Grok, Perplexity, Together, Fireworks), click **Get key** to open the provider's key page, then click **Add key** and paste it.
3. Free models appear in a dedicated **Free Models** section inside the chat model picker.

**Download Offline AI Models later (optional, ~25 GB)**
Want 100% internet-free AI on your PC? Open **Settings → General → Offline AI Models (Optional)** and download individual packs (*Offline AI Brain*, *Offline Speech Recognition*, *Offline Neural Voices*) or all packs at once with live progress.

**Say hello**
While FULATO is open, press **Ctrl+Alt+J** in any program: a small window opens on top and listens. Speak or type, and press Esc to hide it. You can also say the wake name when offline speech is installed. Opening `FULATO.exe` starts the background local server automatically; closing the window exits FULATO completely and stops the server. FULATO does not start with Windows.

---

## 📱 Install on Android (step by step)

> **Works with or without a PC:** Use FULATO standalone on your phone with any Free or Paid API key, **or** pair it securely with your Windows PC over Wi-Fi.

**Step 1. Download and install the APK**
1. On your phone, open the [latest release](https://github.com/mahbub9179/fulato-ai-assistant/releases/latest) and tap **`FULATO.apk`** to download it.
2. Open the downloaded file. If Android asks to allow installs from this source, tap **Settings → Allow from this source**, then go back and tap **Install** → **Open**.

**Step 2A. Use standalone with an API Key (no PC required)**
1. On the welcome screen, stay on the **API Key (No PC)** tab.
2. Pick any **Free API** (NVIDIA NIM, Google Gemini, Groq, OpenRouter, GitHub Models, SambaNova, Cerebras, Mistral, Hugging Face) or **Paid API** (Anthropic Claude, OpenAI, DeepSeek, xAI Grok, Perplexity, Together, Fireworks).
3. Tap **Get key**, copy your key, tap **Add key**, paste it, and tap **Save & Start**. Your API keys and chat history are encrypted on-device with Web Crypto AES-GCM.

**Step 2B. Or pair with your Windows PC (encrypted Wi-Fi)**
1. On your PC, open **Settings → Phone** and turn on **Allow phones on my Wi-Fi**. You will see the **HTTPS address (`:8766`)**, a **6-digit pair code**, a **SHA-256 certificate fingerprint**, and a QR code.
2. On your phone, switch to the **Connect to PC** tab, enter the PC address, pair code, and certificate fingerprint (or paste/scan the pairing link), then sign in with your account.
3. Pairing gives your phone access to PC control and local offline models. You can revoke any device anytime in **Admin → Devices** on the PC.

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
"wake_words": ["friday", "hey friday"]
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
