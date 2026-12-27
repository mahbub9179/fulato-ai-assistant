"""Offline assistant setup.

Downloads and installs everything the offline voice assistant needs and shows a live
progress screen: GB downloaded, % done, % remaining, speed and time left.

It is safe to run again. Finished steps are skipped, and partial downloads resume where
they stopped.

  Install-Assistant.bat                 run the full setup
  Install-Assistant.bat --plan          only show what would be downloaded
  Install-Assistant.bat --only a,b      run only the steps with these ids
"""
from __future__ import annotations

import argparse
import collections
import ctypes
import fnmatch
import hashlib
import glob
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from pathlib import Path

import psutil
import requests
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
SETUP = ROOT / "setup"
CACHE = SETUP / "cache"
WHEELS = CACHE / "wheels"
LOGS = ROOT / "logs"
STEP_LOGS = LOGS / "steps"
MODELS = ROOT / "models"
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
STATUS_FILE = LOGS / "install_status.json"
LOG_FILE = LOGS / "install.log"
LOCK_FILE = SETUP / "install.lock"
CONSTRAINTS = SETUP / "constraints.txt"
CONFIG = ROOT / "config" / "assistant.json"
HF_HUB = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
BN_VOICE = Path.home() / "Desktop" / "Make Video" / "_tools" / "bn-voice"
LOCALAPPDATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))

OLLAMA_URL = "http://127.0.0.1:11434"
UA = {"User-Agent": "offline-assistant-setup/1.0"}
GB, MB = 1024 ** 3, 1024 ** 2

NO_WINDOW = 0x08000000          # CREATE_NO_WINDOW
# CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP. Not DETACHED_PROCESS: a program without a console makes each console
# program it starts open a terminal window (Ollama starts many).
BACKGROUND = NO_WINDOW | 0x00000200

def _find_tool(name: str, extra_dirs: list[Path]) -> str:
    hit = shutil.which(name)
    if hit:
        return hit
    exe = name if name.lower().endswith((".exe", ".cmd")) else f"{name}.exe"
    for d in extra_dirs:
        cand = d / exe
        if cand.is_file():
            return str(cand)
    return name


UV = _find_tool("uv", [Path.home() / ".local" / "bin", LOCALAPPDATA / "Programs" / "uv"])
NPM = _find_tool("npm.cmd", [Path("C:/Program Files/nodejs")])
GIT = _find_tool("git", [Path("C:/Program Files/Git/cmd"), Path("C:/Program Files (x86)/Git/cmd")])
NODE = _find_tool("node", [Path("C:/Program Files/nodejs")])

STOP = threading.Event()
_log_lock = threading.Lock()


class Stopped(Exception):
    pass


def log(msg: str) -> None:
    line = time.strftime("%Y-%m-%d %H:%M:%S  ") + msg
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")


# ── What gets installed ────────────────────────────────────────────────────────
# 2.6 or newer: an older install that works is left alone. To move it to the versions below, delete .venv and run the installer again.
TORCH_PROBE = "import torch; assert tuple(map(int, torch.__version__.split('.')[:2])) >= (2, 6) and torch.version.cuda"

PIP_GROUPS = {
    "pip-voice": (
        "Voice engine: speech-to-text, text-to-speech, mic", 350,
        ["torch==2.14.1+cu126", "torchaudio==2.11.0+cu126", "torchvision==0.29.1+cu126",
         # what the voice kit in vendor/ needs (the chatterbox-tts package itself is not used: it pins old, unsafe versions)
         "transformers", "diffusers", "conformer", "resemble-perth", "s3tokenizer", "safetensors", "einops", "timm", "kornia",
         "faster-whisper", "ctranslate2", "silero-vad", "sounddevice", "soundfile",
         "pyloudnorm", "omegaconf", "librosa==0.11.0", "kokoro-onnx", "rapidfuzz", "pypdf",
         "numpy", "edge-tts", "demucs==4.0.1", "julius==0.2.7", "openunmix==1.3.0", "onnx2torch==1.5.15", "mediapipe==1.5.0"],
        TORCH_PROBE + "; import faster_whisper, ctranslate2, transformers, diffusers, conformer, perth, s3tokenizer, timm, kornia, kokoro_onnx, julius, openunmix, "
                      "sounddevice, soundfile, silero_vad, rapidfuzz, pyloudnorm, omegaconf, edge_tts",
    ),
    "pip-agent": (
        "Agent brain link: Ollama client, MCP, local server", 40,
        ["ollama", "mcp", "fastapi", "uvicorn[standard]", "websockets", "httpx", "pydantic",
         "apscheduler", "dateparser", "python-dotenv", "pyyaml", "rich", "psutil", "requests", "cryptography",
         "edge-tts"],
        "import ollama, mcp, fastapi, uvicorn, websockets, httpx, pydantic, apscheduler, "
        "dateparser, dotenv, yaml, rich, psutil, requests, cryptography, edge_tts",
    ),
    "pip-pc": (
        "PC control: apps, windows, mouse, keyboard, volume", 30,
        ["pyautogui", "pywinauto", "uiautomation", "pycaw", "comtypes", "screen-brightness-control",
         "mss", "pyperclip", "keyboard", "pynput", "pywin32", "wmi", "pillow", "pygetwindow",
         "winotify", "send2trash"],
        "import pyautogui, pywinauto, uiautomation, pycaw, comtypes, screen_brightness_control, mss, "
        "pyperclip, keyboard, pynput, win32api, wmi, PIL, pygetwindow, winotify, send2trash",
    ),
    "pip-web": (
        "Web and media: Playwright, yt-dlp (songs, videos)", 50,
        ["playwright", "yt-dlp", "beautifulsoup4", "ddgs"],
        "import playwright, yt_dlp, bs4, ddgs",
    ),
    "pip-docs": (
        "Office files: Excel and PowerPoint (create and edit)", 5,
        ["openpyxl", "python-pptx"],
        "import openpyxl, pptx",
    ),
    "pip-dev": (
        "Build tools: PyInstaller (make the .exe)", 15,
        ["pyinstaller"],
        "import PyInstaller",
    ),
}

NPM_DEV = ["electron", "electron-builder", "vite", "@vitejs/plugin-react", "typescript",
           "tailwindcss", "@tailwindcss/vite", "concurrently", "wait-on",
           "@types/react", "@types/react-dom", "@types/three", "@capacitor/cli@8", "@types/qrcode"]
NPM_LIBS = ["react", "react-dom", "three", "@react-three/fiber", "@react-three/drei",
            "@react-three/postprocessing", "framer-motion", "lucide-react", "zustand",
            "@fontsource/orbitron", "@fontsource/rajdhani", "@fontsource/hind-siliguri",
            "@fontsource/noto-sans-bengali", "postprocessing@6", "qrcode", "@capacitor/core@8", "@capacitor/android@8"]

PACKAGE_JSON = {
    "name": "offline-assistant",
    "productName": "FULATO",
    "version": "1.0.0",
    "private": True,
    "description": "Offline voice assistant - desktop app",
    "main": "electron/main.js",
    "scripts": {"dev": "vite", "build": "vite build", "app": "electron .", "dist": "electron-builder"},
}


class Task:
    def __init__(self, tid, title, kind, est_mb=0.0, **kw):
        self.id, self.title, self.kind, self.kw = tid, title, kind, kw
        self.est = int(est_mb * MB)
        self.planned = self.est   # bytes this step must download
        self.done = 0             # bytes downloaded so far
        self.status = "waiting"   # waiting, checking, ready, running, done, skipped, failed
        self.note = ""
        self.actions = []         # plan result
        self.exact = kind in ("http", "hf", "ollama", "zip")


def brain_pick() -> dict:
    """The local AI model that fits this PC (assistant/hardware.py + config/models.json)."""
    try:
        sys.path.insert(0, str(ROOT))
        from assistant.hardware import recommend
        r = recommend()
        if r.get("model"):
            return r
    except Exception as e:
        log(f"hardware check failed, using the default model: {e}")
    return {"model": "qwen3.5:9b", "runs_on": "GPU", "reason": "default"}


def set_brain_model(model: str) -> None:
    """Use the model we just installed, unless the configured one is already in Ollama (never override a choice)."""
    cfg_path = ROOT / "config" / "assistant.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        if cfg.get("llm", {}).get("main") in ollama_local():
            return
        cfg.setdefault("llm", {})["main"] = model
        tmp = cfg_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, cfg_path)
        log(f"brain model set to {model}")
    except Exception as e:
        log(f"could not set the brain model in config: {e}")


def build_tasks() -> list[Task]:
    cu = "https://download.pytorch.org/whl/cu126/"
    pick = brain_pick()
    kokoro = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
    T: list[Task] = [
        Task("kit", "Bangla voice loader kit (chatterbox-finetuning)", "copytree", 2,
             src=BN_VOICE / "chatterbox-finetuning", dest=ROOT / "vendor" / "chatterbox-finetuning",
             marker=ROOT / "vendor" / "chatterbox-finetuning" / "src",
             git=("https://github.com/gokhaneraslan/chatterbox-finetuning.git",
                  "2a6aba38365782fce8258a6f51708ac19c8093ce")),
        Task("stt-wake", "Speech model: Whisper small (wake word)", "hf", 465,
             repo="Systran/faster-whisper-small", include=["*.json", "*.bin", "*.txt"],
             dest=MODELS / "stt" / "faster-whisper-small",
             local=[HF_HUB / "models--Systran--faster-whisper-small" / "snapshots" / "*"]),
        Task("stt-main", "Speech model: Whisper large-v3 (English + Bangla)", "hf", 2950,
             repo="Systran/faster-whisper-large-v3", include=["*.json", "*.bin", "*.txt"],
             dest=MODELS / "stt" / "faster-whisper-large-v3",
             local=[HF_HUB / "models--Systran--faster-whisper-large-v3" / "snapshots" / "*"]),
        Task("tts-bn", "Bangla voice model: chatterbox-bangla", "hf", 3060,
             repo="jongy5/chatterbox-bangla", revision="f2714d25cf347c785b357e53fc103557802684a2",
             include=["*.safetensors", "tokenizer.json", "conds.pt"],
             dest=MODELS / "tts" / "chatterbox-bangla",
             local=[BN_VOICE / "models" / "chatterbox-bangla"]),
        Task("torch", "PyTorch for the GPU (CUDA 12.6)", "http", 2500,
             files=[(cu + "torch-2.14.1%2Bcu126-cp311-cp311-win_amd64.whl",
                     WHEELS / "torch-2.14.1+cu126-cp311-cp311-win_amd64.whl"),
                    (cu + "torchaudio-2.11.0%2Bcu126-cp311-cp311-win_amd64.whl",
                     WHEELS / "torchaudio-2.11.0+cu126-cp311-cp311-win_amd64.whl"),
                    (cu + "torchvision-0.29.1%2Bcu126-cp311-cp311-win_amd64.whl",
                     WHEELS / "torchvision-0.29.1+cu126-cp311-cp311-win_amd64.whl")],
             probe=TORCH_PROBE),
    ]
    for gid, (title, est, pkgs, probe) in PIP_GROUPS.items():
        T.append(Task(gid, title, "pip", est, pkgs=pkgs, probe=probe,
                      needs=["torch"] if gid == "pip-voice" else []))
    T += [
        Task("tts-en", "English voice model: Kokoro", "http", 337,
             files=[(kokoro + "kokoro-v1.0.onnx", MODELS / "tts" / "kokoro" / "kokoro-v1.0.onnx"),
                    (kokoro + "voices-v1.0.bin", MODELS / "tts" / "kokoro" / "voices-v1.0.bin")]),
        Task("llm-embed", "AI memory model: qwen3-embedding 0.6B", "ollama", 600,
             model="qwen3-embedding:0.6b"),
        Task("llm-main", f"AI brain: {pick['model']} (fits this PC, {pick['runs_on']}), sees the screen + uses tools",
             "ollama", 6100, model=pick["model"]),
        Task("stt-bn", "Bangla speech model: Whisper turbo-bn", "hf", 3090,
             repo="mozilla-ai/whisper-large-v3-turbo-bn", include=["*.json", "*.safetensors", "*.txt"],
             dest=MODELS / "stt" / "whisper-turbo-bn-hf",
             local=[HF_HUB / "models--mozilla-ai--whisper-large-v3-turbo-bn" / "snapshots" / "*"]),
        Task("stt-bn-fast", "Convert Bangla speech model to fast GPU format", "cmd", 0,
             args=[VENV_PY, SETUP / "convert_bn_whisper.py"],
             marker=MODELS / "stt" / "whisper-turbo-bn-ct2" / "model.bin", needs=["pip-voice", "stt-bn"]),
        Task("browser", "Web browser for automation (Chromium)", "cmd", 250,
             args=[VENV_PY, "-m", "playwright", "install", "chromium"],
             probe="import os; from playwright.sync_api import sync_playwright as s; p=s().start(); "
                   "ok=os.path.exists(p.chromium.executable_path); p.stop(); assert ok",
             needs=["pip-web"]),
        Task("winmcp", "PC control server: Windows-MCP (own Python 3.14)", "cmd", 120,
             args=[UV, "tool", "install", "windows-mcp", "--python", "3.14"], marker="uvtool:windows-mcp",
             env={"UV_PYTHON_INSTALL_DIR": ROOT / "tools" / "python"}),  # avoids a uv link bug on some PCs
        Task("phone", "Phone control: scrcpy + adb", "zip", 11,
             dest=ROOT / "tools" / "scrcpy", marker=ROOT / "tools" / "scrcpy" / "scrcpy.exe"),
        Task("ui-dev", "App builder: Electron, Vite, TypeScript, Tailwind", "cmd", 220,
             args=[NPM, "install", "--save-dev", "--no-audit", "--no-fund", *NPM_DEV], cwd=ROOT / "app",
             marker=ROOT / "app" / "node_modules" / "electron" / "package.json", prep="package_json"),
        Task("ui-electron", "Electron runtime download", "cmd", 110,
             args=[NODE, ROOT / "app" / "node_modules" / "electron" / "install.js"],
             cwd=ROOT / "app", marker=ROOT / "app" / "node_modules" / "electron" / "dist" / "electron.exe",
             needs=["ui-dev"]),  # npm 11+ blocks install scripts, so run Electron's download ourselves
        Task("ui-libs", "App design: React, Three.js 3D HUD, animation, fonts, icons", "cmd", 60,
             args=[NPM, "install", "--save", "--no-audit", "--no-fund", "--legacy-peer-deps", *NPM_LIBS],
             cwd=ROOT / "app", marker=ROOT / "app" / "node_modules" / "@react-three" / "drei" / "package.json",
             prep="package_json"),
        Task("ui-build", "Build the app screens (browser + desktop + phone)", "cmd", 1,
             args=[NPM, "run", "build"], cwd=ROOT / "app", marker=ROOT / "app" / "dist" / "index.html",
             needs=["ui-libs", "ui-dev"]),
        Task("ui-exe", "Build the desktop app: release\FULATO.exe", "cmd", 1,
             args=[NPM, "exec", "--", "electron-builder", "--win", "portable"], cwd=ROOT / "app",
             marker=ROOT / "release" / "FULATO.exe", needs=["ui-build", "ui-electron"]),
        Task("scenes", "Scene builder for the Video Studio (React, 3D)", "cmd", 12,
             args=[NPM, "ci", "--no-audit", "--no-fund"], cwd=ROOT / "tools" / "scenes", prep="scenes",
             marker=ROOT / "tools" / "scenes" / "node_modules" / "esbuild" / "package.json"),
        Task("shortcuts", "Desktop and Start Menu shortcuts", "shortcuts", 0, needs=["ui-exe"]),
    ]
    if pick["model"] in ("qwen3.5:9b", "qwen3.5:27b"):  # only PCs with room for a second 7.5 GB model
        T.append(Task("llm-alt", "AI brain (Bangla test): gemma4 12B", "ollama", 7470, model="gemma4:12b"))
    T += [
        Task("verify", "Final check: GPU, voices, models, tools", "cmd", 0,
             args=[VENV_PY, SETUP / "verify.py"], always=True),
    ]
    return T


# ── Helpers ────────────────────────────────────────────────────────────────────
def probe(code: str, timeout: int = 240) -> bool:
    if not VENV_PY.exists():
        return False
    try:
        r = subprocess.run([str(VENV_PY), "-c", code], capture_output=True, timeout=timeout,
                           creationflags=NO_WINDOW, cwd=str(ROOT))
        return r.returncode == 0
    except Exception:
        return False


def head_size(url: str) -> int:
    try:
        r = requests.head(url, headers=UA, allow_redirects=True, timeout=25)
        if r.ok and r.headers.get("Content-Length"):
            return int(r.headers["Content-Length"])
    except Exception as e:
        log(f"HEAD failed {url}: {e}")
    return 0


HF_SHA: dict[str, str] = {}  # "repo/rev/path" -> sha256 published by Hugging Face (LFS files)


def hf_tree(repo: str, rev: str) -> list[tuple[str, int]]:
    r = requests.get(f"https://huggingface.co/api/models/{repo}/tree/{rev}", headers=UA, timeout=25)
    r.raise_for_status()
    out = []
    for it in r.json():
        if it.get("type") == "file":
            lfs = it.get("lfs") or {}
            out.append((it["path"], int(lfs.get("size") or it.get("size") or 0)))
            if lfs.get("oid"):
                HF_SHA[f"{repo}/{rev}/{it['path']}"] = lfs["oid"]
    return out


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(4 * MB), b""):
            h.update(block)
    return h.hexdigest()


def ollama_up() -> bool:
    try:
        return requests.get(OLLAMA_URL + "/api/version", timeout=3).ok
    except Exception:
        return False


def ensure_ollama() -> None:
    if ollama_up():
        return
    exe = shutil.which("ollama") or str(LOCALAPPDATA / "Programs" / "Ollama" / "ollama.exe")
    log(f"starting Ollama server: {exe} serve")
    subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=BACKGROUND, close_fds=True)
    for _ in range(90):
        if ollama_up():
            return
        time.sleep(1)
    raise RuntimeError("Ollama server did not start (open the Ollama app once and try again)")


def ollama_local() -> set[str]:
    ensure_ollama()
    names = set()
    for m in requests.get(OLLAMA_URL + "/api/tags", timeout=10).json().get("models", []):
        names.add(m["name"])
        if m["name"].endswith(":latest"):
            names.add(m["name"][:-7])
    return names


def ollama_remote_size(model: str) -> int:
    name, _, tag = model.partition(":")
    ns = name if "/" in name else f"library/{name}"
    r = requests.get(f"https://registry.ollama.ai/v2/{ns}/manifests/{tag or 'latest'}",
                     headers={"Accept": "application/vnd.docker.distribution.manifest.v2+json", **UA},
                     timeout=25)
    r.raise_for_status()
    j = r.json()
    return sum(l.get("size", 0) for l in j.get("layers", [])) + (j.get("config") or {}).get("size", 0)


def uv_tool_dir() -> Path:
    try:
        out = subprocess.run([UV, "tool", "dir"], capture_output=True, text=True, timeout=30,
                             creationflags=NO_WINDOW).stdout.strip()
        if out:
            return Path(out)
    except Exception:
        pass
    return Path(os.environ.get("APPDATA", "")) / "uv" / "tools"


def marker_exists(marker) -> bool:
    if marker is None:
        return False
    if isinstance(marker, str) and marker.startswith("uvtool:"):
        return (uv_tool_dir() / marker.split(":", 1)[1]).exists()
    return bool(glob.glob(str(marker)))


class NetMeter:
    """Real network download speed, from the PC's network counters."""

    def __init__(self):
        self.samples = collections.deque(maxlen=24)

    @staticmethod
    def recv() -> int:
        try:
            return sum(c.bytes_recv for n, c in psutil.net_io_counters(pernic=True).items()
                       if "loopback" not in n.lower())
        except Exception:
            return 0

    def sample(self):
        self.samples.append((time.time(), self.recv()))

    def speed(self) -> float:
        if len(self.samples) < 2:
            return 0.0
        (t0, b0), (t1, b1) = self.samples[0], self.samples[-1]
        return max(0.0, (b1 - b0) / max(t1 - t0, 1e-6))


NET = NetMeter()


# ── Planning ───────────────────────────────────────────────────────────────────
def plan(t: Task) -> None:
    t.status, t.note = "checking", "checking what is needed..."
    k = t.kind
    if k == "copytree":
        if marker_exists(t.kw["marker"]):
            return skip(t, "already installed")
        if Path(t.kw["src"]).exists():
            t.actions = [("copy",)]
            t.planned = 0
        else:
            t.actions = [("git",)]
    elif k == "hf":
        plan_hf(t)
    elif k == "http":
        if t.kw.get("probe") and probe(t.kw["probe"]):
            return skip(t, "already installed")
        total, acts = 0, []
        for url, dest in t.kw["files"]:
            if Path(dest).exists():
                continue
            size = head_size(url)
            acts.append((url, Path(dest), size))
            total += size
        if not acts:
            return skip(t, "already downloaded")
        t.actions = acts
        t.planned = total or t.est
    elif k == "ollama":
        if t.kw["model"] in ollama_local():
            return skip(t, "already in Ollama")
        try:
            t.planned = ollama_remote_size(t.kw["model"])
        except Exception as e:
            log(f"[{t.id}] registry size failed: {e}")
    elif k == "zip":
        if marker_exists(t.kw["marker"]):
            return skip(t, "already installed")
        url, name, size = ("https://github.com/Genymobile/scrcpy/releases/download/v5.0.1/"
                           "scrcpy-win64-v5.0.1.zip", "scrcpy-win64-v5.0.1.zip", 0)
        try:
            r = requests.get("https://api.github.com/repos/Genymobile/scrcpy/releases/latest",
                             headers=UA, timeout=20)
            for a in r.json().get("assets", []):
                if a["name"].startswith("scrcpy-win64-") and a["name"].endswith(".zip"):
                    url, name, size = a["browser_download_url"], a["name"], a["size"]
        except Exception as e:
            log(f"[{t.id}] GitHub API failed, using pinned version: {e}")
        t.actions = [(url, CACHE / name, size or head_size(url))]
        t.planned = t.actions[0][2] or t.est
    elif k == "pip":
        if probe(t.kw["probe"]):
            return skip(t, "already installed")
    elif k == "cmd":
        if t.kw.get("always"):
            pass
        elif t.kw.get("probe") and probe(t.kw["probe"]):
            return skip(t, "already installed")
        elif marker_exists(t.kw.get("marker")):
            return skip(t, "already installed")
    elif k == "shortcuts":
        sm = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "FULATO.lnk"
        dk = Path.home() / "Desktop" / "FULATO.lnk"
        if sm.exists() and dk.exists():
            return skip(t, "already created")
    t.status, t.note = "ready", ""
    if t.planned == 0 and k in ("copytree", "hf"):
        t.note = "copy from your PC (no download)"


def plan_hf(t: Task) -> None:
    repo, rev = t.kw["repo"], t.kw.get("revision", "main")
    include, dest = t.kw["include"], Path(t.kw["dest"])

    def wanted(p):
        return "/" not in p and any(fnmatch.fnmatch(p, pat) for pat in include)

    def local_copy(path, size):
        for pat in t.kw.get("local", []):
            for d in glob.glob(str(pat)):
                p = Path(d) / path
                if p.exists() and (size == 0 or p.stat().st_size == size):
                    return p
        return None

    try:
        files = [(p, s) for p, s in hf_tree(repo, rev) if wanted(p)]
    except Exception as e:
        log(f"[{t.id}] Hugging Face listing failed ({e}); trying local copies only")
        files = []
        for pat in t.kw.get("local", []):
            for d in glob.glob(str(pat)):
                files = [(f.name, 0) for f in Path(d).iterdir() if f.is_file() and wanted(f.name)]
                if files:
                    break
            if files:
                break
        if not files:
            raise RuntimeError("cannot reach huggingface.co and no local copy was found")

    acts, total = [], 0
    for path, size in files:
        target = dest / path
        if target.exists() and (size == 0 or target.stat().st_size == size):
            continue
        src = local_copy(path, size)
        if src:
            acts.append(("copy", src, target, size))
        else:
            acts.append(("download", f"https://huggingface.co/{repo}/resolve/{rev}/{path}", target, size,
                         HF_SHA.get(f"{repo}/{rev}/{path}", "")))
            total += size
    if not acts:
        return skip(t, "already in models folder")
    t.actions, t.planned = acts, total


def skip(t: Task, why: str) -> None:
    t.status, t.note, t.planned, t.done = "skipped", why, 0, 0


# ── Running ────────────────────────────────────────────────────────────────────
def download(t: Task, url: str, dest: Path, expected: int = 0, sha256: str = "") -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    base = t.done
    for attempt in range(1, 9):
        if STOP.is_set():
            raise Stopped()
        have = part.stat().st_size if part.exists() else 0
        if expected and have > expected:
            part.unlink()
            have = 0
        t.done = base + have
        if expected and have == expected:
            break
        try:
            headers = dict(UA)
            if have:
                headers["Range"] = f"bytes={have}-"
            with requests.get(url, headers=headers, stream=True, timeout=(20, 120), allow_redirects=True) as r:
                if have and r.status_code == 416:
                    part.unlink()
                    raise IOError("server refused resume; restarting this file")
                r.raise_for_status()
                if have and r.status_code != 206:
                    have, t.done = 0, base
                with open(part, "ab" if have else "wb") as f:
                    for chunk in r.iter_content(chunk_size=256 * 1024):
                        if STOP.is_set():
                            raise Stopped()
                        if chunk:
                            f.write(chunk)
                            t.done += len(chunk)
            got = part.stat().st_size
            if expected and got < expected:
                raise IOError(f"connection dropped at {got / MB:.0f} of {expected / MB:.0f} MB")
            t.note = ""
            break
        except Stopped:
            raise
        except Exception as e:
            log(f"[{t.id}] download problem (try {attempt}/8): {e}")
            t.note = f"network problem, retry {attempt}/8..."
            time.sleep(min(30, 4 * attempt))
    else:
        raise RuntimeError(f"download failed after 8 tries: {url}")
    if sha256:  # the official checksum from Hugging Face: never keep a damaged or changed model file
        t.note = f"checking {dest.name}..."
        got_sha = sha256_of(part)
        if got_sha != sha256:
            part.unlink(missing_ok=True)
            raise RuntimeError(f"checksum mismatch for {dest.name} (expected {sha256[:12]}…, got {got_sha[:12]}…); "
                               "the file was deleted, run the installer again")
    os.replace(part, dest)
    if expected and dest.stat().st_size != expected:
        raise RuntimeError(f"size mismatch for {dest.name}")


def run_cmd(t: Task, args, cwd=None) -> None:
    STEP_LOGS.mkdir(parents=True, exist_ok=True)
    args = [str(a) for a in args]
    env = os.environ.copy()
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1", "FORCE_COLOR": "0",
                "PIP_DISABLE_PIP_VERSION_CHECK": "1", "UV_NO_PROGRESS": "1"})
    env.update({k: str(v) for k, v in (t.kw.get("env") or {}).items()})
    log(f"[{t.id}] $ {' '.join(args)}")
    net0 = NET.recv()
    with open(STEP_LOGS / f"{t.id}.log", "a", encoding="utf-8") as lf:
        lf.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}  {' '.join(args)}\n")
        lf.flush()
        p = subprocess.Popen(args, cwd=str(cwd) if cwd else str(ROOT), stdout=lf, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, env=env, creationflags=NO_WINDOW)
        while p.poll() is None:
            if STOP.is_set():
                kill_tree(p.pid)
                raise Stopped()
            if not t.exact and t.planned:
                t.done = min(max(NET.recv() - net0, 0), int(t.planned * 0.97))
            time.sleep(0.3)
    if p.returncode != 0:
        raise RuntimeError(f"command failed (exit {p.returncode}); see logs\\steps\\{t.id}.log")


def kill_tree(pid: int) -> None:
    try:
        parent = psutil.Process(pid)
        for c in parent.children(recursive=True):
            c.kill()
        parent.kill()
    except Exception:
        pass


def ollama_pull(t: Task, model: str) -> None:
    ensure_ollama()
    for attempt in range(1, 6):
        layers: dict[str, tuple[int, int]] = {}
        try:
            with requests.post(OLLAMA_URL + "/api/pull", json={"model": model, "stream": True},
                               stream=True, timeout=(15, 900)) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if STOP.is_set():
                        raise Stopped()
                    if not line:
                        continue
                    j = json.loads(line)
                    if "error" in j:
                        raise RuntimeError(j["error"])
                    if j.get("digest") and j.get("total"):
                        layers[j["digest"]] = (int(j.get("completed") or 0), int(j["total"]))
                        t.done = sum(c for c, _ in layers.values())
                        t.planned = max(t.planned, sum(s for _, s in layers.values()))
                    st = j.get("status", "")
                    t.note = "" if st.startswith("pulling") else st[:40]
                    if st == "success":
                        t.done = t.planned
                        return
            raise RuntimeError("download ended early")
        except Stopped:
            raise
        except Exception as e:
            log(f"[{t.id}] ollama pull problem (try {attempt}/5): {e}")
            t.note = f"network problem, retry {attempt}/5..."
            time.sleep(min(30, 5 * attempt))
    raise RuntimeError(f"could not download {model}")


def _desktop_exe(root: Path = ROOT) -> Path | None:
    """Preferred desktop executable: native Tauri v2 build first, then root release/FULATO.exe."""
    for cand in (root / "release" / "tauri" / "FULATO.exe", root / "release" / "FULATO.exe"):
        if cand.exists():
            return cand
    return None


def create_shortcuts(root: Path = ROOT) -> list[Path]:
    """Create Desktop and Start Menu shortcuts for FULATO."""
    exe = _desktop_exe(root)
    target = exe if exe else (root / "Start-App.bat")
    icon = root / "app" / "build" / "icon.ico"
    t_esc = str(target).replace("'", "''")
    w_esc = str(root).replace("'", "''")
    i_esc = str(icon).replace("'", "''")
    ps = (
        "$wsh = New-Object -ComObject WScript.Shell; "
        "$paths = @((Join-Path $env:APPDATA 'Microsoft\\Windows\\Start Menu\\Programs\\FULATO.lnk'), "
        "(Join-Path ([Environment]::GetFolderPath('Desktop')) 'FULATO.lnk')); "
        "foreach ($p in $paths) { "
        "$dir = Split-Path $p -Parent; if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }; "
        "$s = $wsh.CreateShortcut($p); "
        f"$s.TargetPath = '{t_esc}'; $s.WorkingDirectory = '{w_esc}'; "
        + (f"$s.IconLocation = '{i_esc}'; " if icon.exists() else "")
        + "$s.Description = 'FULATO - Your Private AI Workspace'; $s.Save(); Write-Output $p }"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                       timeout=30, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "could not create Windows shortcuts")
    return [Path(line.strip()) for line in r.stdout.splitlines() if line.strip()]


def launch_app(root: Path = ROOT) -> bool:
    """Launch the installed desktop app in the background."""
    exe = _desktop_exe(root)
    bat = root / "Start-App.bat"
    try:
        if exe:
            subprocess.Popen([str(exe)], cwd=str(root), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=BACKGROUND, close_fds=True)
            return True
        if bat.exists():
            subprocess.Popen(["cmd.exe", "/c", str(bat)], cwd=str(root), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=BACKGROUND, close_fds=True)
            return True
    except Exception as e:
        log(f"could not auto-launch app: {e}")
    return False


def write_package_json() -> None:
    app = ROOT / "app"
    app.mkdir(parents=True, exist_ok=True)
    pj = app / "package.json"
    if not pj.exists():
        pj.write_text(json.dumps(PACKAGE_JSON, indent=2) + "\n", encoding="utf-8")


def run(t: Task, by_id: dict[str, Task]) -> None:
    for need in t.kw.get("needs", []):
        n = by_id.get(need)
        if n and n.status == "failed":
            raise RuntimeError(f"needs '{n.title}' which failed")
    k = t.kind
    if k == "copytree":
        dest = Path(t.kw["dest"])
        if t.actions[0][0] == "copy":
            t.note = "copying from your PC..."
            shutil.copytree(t.kw["src"], dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git"))
        else:
            url, commit = t.kw["git"]
            if dest.exists():
                shutil.rmtree(dest)
            run_cmd(t, [GIT, "clone", url, dest])
            run_cmd(t, [GIT, "-C", dest, "checkout", commit])
    elif k == "hf":
        for act in t.actions:
            if act[0] == "copy":
                _, src, target, _ = act
                t.note = f"copying {src.name} from your PC..."
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".copying")
                shutil.copyfile(src, tmp)
                os.replace(tmp, target)
            else:
                _, url, target, size, sha = act
                t.note = f"downloading {target.name}"
                download(t, url, target, size, sha)
    elif k == "http":
        for url, dest, size in t.actions:
            t.note = f"downloading {dest.name}"
            download(t, url, dest, size)
    elif k == "zip":
        url, archive, size = t.actions[0]
        if not archive.exists():
            download(t, url, archive, size)
        t.note = "unpacking..."
        dest = Path(t.kw["dest"])
        tmp = CACHE / (archive.stem + "_unzip")
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(archive) as z:
            z.extractall(tmp)
        exe = next(tmp.rglob("scrcpy.exe"))
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(exe.parent, dest)
        shutil.rmtree(tmp, ignore_errors=True)
    elif k == "ollama":
        ollama_pull(t, t.kw["model"])
        if t.id == "llm-main":
            set_brain_model(t.kw["model"])
    elif k == "pip":
        WHEELS.mkdir(parents=True, exist_ok=True)
        run_cmd(t, [UV, "pip", "install", "--python", VENV_PY, "--find-links", WHEELS,
                    "-c", CONSTRAINTS, *t.kw["pkgs"]])
        if not probe(t.kw["probe"]):
            raise RuntimeError(f"installed, but the import check failed; see logs\\steps\\{t.id}.log")
    elif k == "cmd":
        if t.kw.get("prep") == "package_json":
            write_package_json()
        elif t.kw.get("prep") == "scenes":
            shutil.copytree(SETUP / "scenes", t.kw["cwd"], dirs_exist_ok=True)
        run_cmd(t, t.kw["args"], t.kw.get("cwd"))
    elif k == "shortcuts":
        create_shortcuts(ROOT)
    t.done = t.planned
    t.note = "done" if t.planned else (t.note if t.note.startswith("copy") else "done")


# ── Screen ─────────────────────────────────────────────────────────────────────
def fmt_size(b: float) -> str:
    return f"{b / GB:.2f} GB" if b >= GB * 0.95 else f"{b / MB:.0f} MB"


def fmt_time(s: float) -> str:
    s = int(max(s, 0))
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}h {m:02d}m" if h else f"{m}m {sec:02d}s"


def totals(tasks):
    total = sum(t.planned for t in tasks if t.status != "skipped")
    done = sum(min(t.done, t.planned) for t in tasks if t.status != "skipped")
    return total, done


ICON = {"waiting": ("·", "dim"), "checking": ("…", "cyan"), "ready": ("·", "white"),
        "running": ("▶", "bold yellow"), "done": ("✓", "bold green"), "skipped": ("✓", "green"),
        "failed": ("✗", "bold red")}


def render(tasks, phase, name, started, console):
    total, done = totals(tasks)
    planning = phase == "planning"
    pct = (done / total * 100) if total else (100.0 if phase.startswith("finished") else 0.0)
    speed = NET.speed()
    left = max(total - done, 0)
    eta = fmt_time(left / speed) if speed > 50_000 and left > 0 else "—"
    cur = next((t for t in tasks if t.status in ("running", "checking")), None)

    head = Text()
    head.append(f"  {name.upper()}  ", style="bold black on cyan")
    head.append("  offline AI assistant setup\n\n", style="bold cyan")
    if planning:
        n = sum(1 for t in tasks if t.status not in ("waiting", "checking"))
        head.append(f"  Checking what your PC still needs... {n}/{len(tasks)}\n", style="yellow")
        head.append(f"  Found so far: {fmt_size(total)} to download\n")
    else:
        head.append("  Downloaded ", style="white")
        head.append(f"{done / GB:.2f} GB", style="bold green")
        head.append(" of ")
        head.append(f"{total / GB:.2f} GB", style="bold white")
        head.append("    ")
        head.append(f"{pct:5.1f}% done", style="bold green")
        head.append("    ")
        head.append(f"{100 - pct:5.1f}% remaining", style="bold magenta")
        head.append(f"    ({fmt_size(left)} left)\n")
    bar = ProgressBar(total=max(total, 1), completed=done, width=max(console.size.width - 6, 20),
                      pulse=planning, complete_style="green", finished_style="bold green")
    info = Text()
    info.append(f"  Speed {speed / MB:5.1f} MB/s     Elapsed {fmt_time(time.time() - started)}     "
                f"Time left {eta}\n", style="white")
    if cur:
        info.append(f"  Now: {cur.title}", style="bold yellow")
        if cur.note:
            info.append(f"  ({cur.note})", style="yellow")
    elif phase.startswith("finished"):
        info.append("  Setup finished.", style="bold green")

    table = Table(box=None, show_header=True, header_style="bold", pad_edge=False, expand=True)
    table.add_column("", width=2)
    table.add_column("Step", ratio=5, no_wrap=True, overflow="ellipsis")
    table.add_column("Size", width=9, justify="right")
    table.add_column("Progress", width=26)
    table.add_column("", ratio=2, no_wrap=True, overflow="ellipsis")

    budget = max(console.size.height - 14, 6)
    rows = list(tasks)
    collapsed = 0
    if len(rows) > budget:
        finished = [t for t in rows if t.status in ("done", "skipped")]
        collapsed = len(finished)
        rows = [t for t in rows if t.status not in ("done", "skipped")]
    if collapsed:
        table.add_row(Text("✓", style="bold green"), Text(f"{collapsed} steps finished or already installed",
                                                         style="green"), "", "", "")
    more = 0
    if len(rows) > budget - (1 if collapsed else 0):
        keep = budget - (2 if collapsed else 1)
        more, rows = len(rows) - keep, rows[:keep]
    for t in rows:
        icon, style = ICON[t.status]
        size = "—" if t.status == "skipped" else ("copy" if t.planned == 0 and t.kind in ("hf", "copytree")
                                                  else (fmt_size(t.planned) if t.planned else "—"))
        if t.status in ("running", "done") and t.planned:
            p = min(t.done / t.planned, 1.0)
            prog = Group(ProgressBar(total=1000, completed=int(p * 1000), width=20,
                                     complete_style="yellow" if t.status == "running" else "green"))
            right = f"{p * 100:5.1f}%" + ("" if t.exact or t.status == "done" else " ≈")
        elif t.status == "running":
            prog, right = ProgressBar(total=100, completed=0, width=20, pulse=True), "working"
        else:
            prog, right = Text(""), ""
        note = t.note if t.status in ("skipped", "failed") or (t.note and t.status == "running") else right
        if t.status == "running" and right:
            note = right + (f"  {t.note}" if t.note else "")
        table.add_row(Text(icon, style=style), Text(t.title, style="dim" if t.status == "skipped" else ""),
                      size, prog, Text(note, style="red" if t.status == "failed" else "white"))
    if more:
        table.add_row("", Text(f"+ {more} more steps", style="dim"), "", "", "")

    return Panel(Group(head, bar, info, Text(""), table), border_style="cyan",
                 subtitle="Ctrl+C to pause (run again to resume)  •  log: logs\\install.log")


def write_status(tasks, phase, name, started) -> None:
    total, done = totals(tasks)
    pct = (done / total * 100) if total else (100.0 if phase.startswith("finished") else 0.0)
    speed = NET.speed()
    cur = next((t for t in tasks if t.status in ("running", "checking")), None)
    data = {
        "state": phase, "assistant_name": name, "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_sec": int(time.time() - started), "total_bytes": total, "done_bytes": done,
        "total_gb": round(total / GB, 2), "done_gb": round(done / GB, 2),
        "percent_done": round(pct, 1), "percent_remaining": round(100 - pct, 1),
        "speed_mb_s": round(speed / MB, 2),
        "eta_sec": int((total - done) / speed) if speed > 50_000 and total > done else None,
        "current": cur.title if cur else None,
        "tasks": [{"id": t.id, "title": t.title, "status": t.status, "planned_bytes": t.planned,
                   "done_bytes": min(t.done, t.planned) if t.planned else 0, "note": t.note} for t in tasks],
    }
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STATUS_FILE)


def set_title(text: str) -> None:
    try:
        ctypes.windll.kernel32.SetConsoleTitleW(text)
    except Exception:
        pass


# ── Main ───────────────────────────────────────────────────────────────────────
def take_lock() -> bool:
    if LOCK_FILE.exists():
        try:
            pid = int(LOCK_FILE.read_text().strip())
            if pid != os.getpid() and psutil.pid_exists(pid) and "python" in psutil.Process(pid).name().lower():
                return False
        except Exception:
            pass
    LOCK_FILE.write_text(str(os.getpid()))
    return True


OFFLINE_MODEL_IDS = {
    "kit", "stt-wake", "stt-main", "tts-bn", "torch", "pip-voice",
    "tts-en", "llm-embed", "llm-main", "stt-bn", "stt-bn-fast", "llm-alt",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true", help="only show what would be downloaded")
    ap.add_argument("--only", default="", help="comma-separated step ids to run")
    ap.add_argument("--offline", action="store_true", help="also download ~25 GB of offline AI & voice models")
    ap.add_argument("--no-pause", action="store_true", help="exit without waiting for Enter")
    ap.add_argument("--no-launch", action="store_true", help="do not auto-launch FULATO when finished")
    args = ap.parse_args()

    for d in (LOGS, STEP_LOGS, CACHE, WHEELS, MODELS):
        d.mkdir(parents=True, exist_ok=True)
    console = Console()
    if not take_lock():
        console.print("[bold red]Setup is already running in another window.[/]")
        return 2

    name = "Assistant"
    try:
        name = json.loads(CONFIG.read_text(encoding="utf-8")).get("name") or name
    except Exception:
        pass

    tasks = build_tasks()
    if args.only:
        keep = {s.strip() for s in args.only.split(",") if s.strip()}
        tasks = [t for t in tasks if t.id in keep]
    elif not args.offline:
        tasks = [t for t in tasks if t.id not in OFFLINE_MODEL_IDS]
    by_id = {t.id: t for t in tasks}
    phase = {"v": "planning"}
    started = time.time()
    log(f"===== setup start ({'plan only' if args.plan else 'install'}) for '{name}' =====")

    def worker():
        try:
            for t in tasks:
                if STOP.is_set():
                    raise Stopped()
                try:
                    plan(t)
                except Stopped:
                    raise
                except Exception as e:
                    t.status, t.note = "failed", f"check failed: {e}"[:120]
                    log(f"[{t.id}] plan failed: {traceback.format_exc()}")
            total, _ = totals(tasks)
            log("plan: " + ", ".join(f"{t.id}={t.status}:{t.planned / MB:.0f}MB" for t in tasks)
                + f" | total {total / GB:.2f} GB")
            if args.plan:
                phase["v"] = "plan-only"
                return
            phase["v"] = "running"
            for t in tasks:
                if t.status != "ready":
                    continue
                if STOP.is_set():
                    raise Stopped()
                t.status = "running"
                t0 = time.time()
                try:
                    run(t, by_id)
                    t.status = "done"
                    log(f"[{t.id}] done in {fmt_time(time.time() - t0)}")
                except Stopped:
                    t.status, t.note = "ready", "paused"
                    raise
                except Exception as e:
                    t.status, t.note = "failed", str(e)[:140]
                    log(f"[{t.id}] FAILED: {traceback.format_exc()}")
            failed = [t for t in tasks if t.status == "failed"]
            phase["v"] = "finished-with-errors" if failed else "finished"
        except Stopped:
            phase["v"] = "stopped"
        except Exception:
            log("worker crashed: " + traceback.format_exc())
            phase["v"] = "finished-with-errors"

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    last_status = 0.0
    try:
        with Live(render(tasks, phase["v"], name, started, console), console=console,
                  refresh_per_second=4, vertical_overflow="crop") as live:
            while th.is_alive():
                NET.sample()
                live.update(render(tasks, phase["v"], name, started, console))
                if time.time() - last_status > 1:
                    write_status(tasks, phase["v"], name, started)
                    total, done = totals(tasks)
                    pct = done / total * 100 if total else 0
                    set_title(f"{pct:.0f}%  {name} setup  ({done / GB:.1f} of {total / GB:.1f} GB)")
                    last_status = time.time()
                time.sleep(0.25)
            live.update(render(tasks, phase["v"], name, started, console))
    except KeyboardInterrupt:
        STOP.set()
        console.print("\n[yellow]Pausing... (finishing the current file safely)[/]")
        th.join(timeout=20)
        phase["v"] = "stopped"
    write_status(tasks, phase["v"], name, started)
    try:
        LOCK_FILE.unlink()
    except Exception:
        pass

    total, done = totals(tasks)
    failed = [t for t in tasks if t.status == "failed"]
    log(f"===== setup end: {phase['v']} | {done / GB:.2f}/{total / GB:.2f} GB | failed: "
        f"{[t.id for t in failed]} =====")
    console.print()
    if phase["v"] == "plan-only":
        console.print(f"[bold]Plan:[/] {fmt_size(total)} to download. "
                      "Run [bold]Install-Assistant.bat[/] to start.")
        return 0
    if phase["v"] == "stopped":
        set_title(f"Paused  {name} setup")
        console.print("[bold yellow]Paused.[/] Run [bold]Install-Assistant.bat[/] again to continue "
                      "from where it stopped.")
        return 1
    if failed:
        set_title(f"Finished with {len(failed)} problem(s)  {name} setup")
        console.print(f"[bold red]{len(failed)} step(s) had a problem:[/]")
        for t in failed:
            console.print(f"  [red]✗ {t.title}[/]: {t.note}")
        console.print("Run [bold]Install-Assistant.bat[/] again to retry only these steps. "
                      "Details: logs\\install.log and logs\\steps\\")
        return 1
    set_title(f"100%  {name} setup complete")
    if not args.only and not args.no_launch and launch_app(ROOT):
        console.print(f"[bold green]All done![/] {fmt_size(done)} downloaded. FULATO is starting...")
    else:
        console.print(f"[bold green]All done![/] {fmt_size(done)} downloaded. {name} is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
