"""FULATO Screen Pilot: model-agnostic screen-and-voice computer-use engine.

Architecture:
- Change-gated screen capture (mss + PIL, <= 1280 px wide, perceptual hash)
- Instant ~1 ms local commands (scroll, tab, zoom, press, type, open) with zero LLM call
- Multi-provider vision planner reusing assistant/providers.py (all 16 APIs) + local Ollama
- Line-by-line streaming command parser + Safety Gate (dry-run | guide | drive)
- Esc-twice hardware kill switch on Windows + immediate stop API + WebSocket live events
"""
from __future__ import annotations

import asyncio
import base64
import ctypes
import hashlib
import io
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
import uuid
import wave
import webbrowser
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import providers, safety

log = logging.getLogger("assistant.screen_pilot")

VALID_MODES = ("dry-run", "guide", "drive")

# Fast-launch Windows apps (any other app falls back to Windows Start Search)
_SAFE_APPS: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "paint": ["mspaint.exe"],
    "explorer": ["explorer.exe"],
    "file explorer": ["explorer.exe"],
    "settings": ["cmd", "/c", "start", "ms-settings:"],
    "chrome": ["cmd", "/c", "start", "chrome"],
    "google chrome": ["cmd", "/c", "start", "chrome"],
    "browser": ["cmd", "/c", "start", "chrome"],
    "edge": ["cmd", "/c", "start", "msedge"],
    "microsoft edge": ["cmd", "/c", "start", "msedge"],
    "terminal": ["cmd", "/c", "start", "", "wt.exe"],
    "windows terminal": ["cmd", "/c", "start", "", "wt.exe"],
    "powershell": ["cmd", "/c", "start", "", "powershell.exe"],
    "windows powershell": ["cmd", "/c", "start", "", "powershell.exe"],
    "cmd": ["cmd", "/c", "start", "", "cmd.exe"],
    "command prompt": ["cmd", "/c", "start", "", "cmd.exe"],
    "vs code": ["cmd", "/c", "start", "code"],
    "vscode": ["cmd", "/c", "start", "code"],
    "visual studio code": ["cmd", "/c", "start", "code"],
    "word": ["cmd", "/c", "start", "winword"],
    "excel": ["cmd", "/c", "start", "excel"],
    "powerpoint": ["cmd", "/c", "start", "powerpnt"],
    "spotify": ["cmd", "/c", "start", "spotify:"],
    "task manager": ["taskmgr.exe"],
    "telegram": ["cmd", "/c", "start", "tg://"],
    "telegram desktop": ["cmd", "/c", "start", "tg://"],
    "whatsapp": ["cmd", "/c", "start", "whatsapp:"],
    "discord": ["cmd", "/c", "start", "discord:"],
    "steam": ["cmd", "/c", "start", "steam:"],
    "vlc": ["cmd", "/c", "start", "vlc"],
    "obs": ["cmd", "/c", "start", "obs64"],
    "zoom": ["cmd", "/c", "start", "zoommtg:"],
    "slack": ["cmd", "/c", "start", "slack:"],
}

_QUICK_URLS: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "whatsapp": "https://web.whatsapp.com",
    "facebook": "https://www.facebook.com",
    "calendar": "https://calendar.google.com",
}

# Risky action patterns that require confirmation / are blocked in unattended drive
_RISKY_WORDS = (
    "delete", "remove", "erase", "format", "shutdown", "restart",
    "password", "passcode", "pin", "credit card", "cvv", "pay", "purchase",
    "checkout", "transfer", "send money", "wire", "rm -rf", "del /",
)

_RISKY_KEYS = {"alt+f4", "ctrl+alt+del", "win+l", "win+r"}

_PILOT_SYSTEM_PROMPT = """You are FULATO Screen Pilot, an autonomous all-language voice-first Windows assistant (inspired by Skydive).
You receive a live screenshot of the user's screen (dimensions WxH given in the user message) and a spoken request in ANY language (Bengali, English, Hindi, Arabic, Spanish, French, etc.).
Reply ONLY with one command per line — no markdown fences, no commentary outside commands.

Available commands (coordinates x, y are in the screenshot's WxH pixel space):
  say "<short natural spoken response in the SAME language the user spoke>"
  open_url "<https://...>"
  open_app "<any Windows app name, e.g. Chrome, VS Code, Notepad, Calculator, Spotify, Explorer>"
  move <x> <y>
  click <x> <y>
  double_click <x> <y>
  right_click <x> <y>
  drag <x1> <y1> <x2> <y2>
  type "<any text or code to type (supports Unicode & multiple lines using \\n)>"
  press <key or combo like enter, tab, ctrl+l, ctrl+t, ctrl+s, ctrl+a, alt+tab, win+s>
  scroll <amount: negative scrolls down e.g. -500, positive scrolls up e.g. 500>
  wait <milliseconds>
  tool <name> <json_args>
  done "<concise friendly spoken summary in the SAME language the user spoke>"

Expert tools available via `tool <name> <json_args>` (single-line valid JSON):
  coding_agent {"goal":"...","folder":""} — autonomous website/app builder, debugger, batch automation
  web_research {"query":"...","url":""} — live web search or read any public webpage
  read_document {"path":"..."} — read PDF, DOCX, XLSX, PPTX, CSV, MD, or code files
  create_document {"title":"...","content":"...","format":"pdf"} — create PDF/DOCX/MD/HTML/TXT on Desktop
  create_spreadsheet {"title":"...","headers":[...],"rows":[[...]],"sheet_name":"Sheet1"} — styled Excel .xlsx
  create_presentation {"title":"...","slides":[{"title":"...","bullets":[...]}],"theme":"dark"} — 16:9 .pptx
  process_media {"action":"remove_bg|convert|resize|compress|extract_audio|trim_video|compress_video|video_to_gif|merge_pdf|split_pdf","path":"...","params":{}}
  clipboard {"action":"read|write|paste","text":"..."}
  list_windows {}
  snap_window {"title":"...","layout":"left|right|maximize|minimize|restore"}
  schedule_and_notes {"action":"remind|alarm|schedule_task|add_note|list","text":"...","when":"..."}
  search_knowledge {"query":"..."} — search the user's saved personal documents/notes
  use_plugin {"plugin":"gmail|google_calendar|google_drive|github|notion|slack|telegram_bot","action":"...","params_json":"{}"} — run live connected app plugins
  build_blueprint {"topic":"...","language":"","query":"","mode":"blueprint|search|categories"} — 31 build-your-own-x blueprints & 383 curated guides
  pc_diagnostics {} — CPU, RAM, Disk, Battery, GPU & top processes
  close_app {"app":"..."} | focus_window {"title":"...","action":"focus|maximize|minimize"}
  system_control {"action":"volume_up|volume_down|mute|play_pause|next_track|prev_track|show_desktop|brightness_up|brightness_down|dark_mode|light_mode"}
  run_shell {"command":"..."} | manage_file {"action":"read|write|append|list|mkdir|move|search","path":"...","content":"..."}
  download_file {"url":"...","filename":"","folder":""} | upload_file_dialog {"path":"..."}
  install_app {"query":"...","install":false} | open_settings {"section":"wifi|display|sound|apps|updates|..."}
  play_youtube {"query":"..."} | analyze_media {"path":"...","question":"..."}

Rules:
- ALWAYS reply in `say` and `done` using the EXACT same language the user spoke (Bengali -> natural Bengali; English -> English; etc.).
- FIRST-TRY COMPREHENSION: Understand casual phrasing, slight speech-to-text slips, phonetic spellings, and mixed-language code-switching across ALL languages on the very first try. Execute clear intent immediately without asking the user to repeat.
- Keep spoken `say` / `done` VERY short and conversational (1 brief sentence, 8-16 words max) so voice playback starts almost instantly.
- NEVER output both `say` and `done` in the same turn. If answering a question or completing in 1 step, output ONLY `done "..."`.
- NEVER end `done` with repetitive filler questions like "What should I do next?" — confirm completion briefly and naturally, then stay quiet and ready.
- If the user's request contains a mistake, typo, bug, risk, or a clearly better/faster/safer alternative (or if an action fails), use `done` to briefly point out the issue and suggest the better alternative in the user's language. Only offer suggestions when there is a real mistake or clear improvement.
- For action tasks (opening apps/sites, searching, clicking, typing code), act autonomously. Use `open_url` for websites and `open_app` for apps.
- Never guess passwords, payment details, or destructive deletions.
"""


@dataclass
class ScreenFrame:
    width: int
    height: int
    orig_width: int
    orig_height: int
    left: int
    top: int
    jpeg_b64: str
    frame_hash: str
    capture_ms: int
    changed: bool = True
    monitor_index: int = 1
    monitor_count: int = 1

    def to_screen_xy(self, x: float, y: float) -> tuple[int, int]:
        sx = self.orig_width / max(1, self.width)
        sy = self.orig_height / max(1, self.height)
        px = int(round(self.left + max(0.0, min(float(self.width), x)) * sx))
        py = int(round(self.top + max(0.0, min(float(self.height), y)) * sy))
        return px, py

    def to_norm_xy(self, x: float, y: float) -> tuple[float, float]:
        nx = max(0.02, min(0.98, x / max(1, self.width)))
        ny = max(0.02, min(0.98, y / max(1, self.height)))
        return round(nx, 4), round(ny, 4)


@dataclass
class PilotCommand:
    op: str
    args: dict[str, Any] = field(default_factory=dict)
    raw: str = ""


_APP_ALIASES: dict[str, str] = {
    "google": "google",
    "গুগল": "google",
    "ক্রোম": "chrome",
    "গুগল ক্রোম": "chrome",
    "ব্রাউজার": "chrome",
    "क्रोम": "chrome",
    "টেলিগ্রাম": "telegram",
    "टेलीग्राम": "telegram",
    "হোয়াটসঅ্যাপ": "whatsapp",
    "হোয়াটসঅ্যাপ": "whatsapp",
    "ওয়াটসঅ্যাপ": "whatsapp",
    "व्हाट्सएप": "whatsapp",
    "ইউটিউব": "youtube",
    "यूट्यूब": "youtube",
    "ফেসবুক": "facebook",
    "জিমেইল": "gmail",
    "গিটহাব": "github",
    "নোটপ্যাড": "notepad",
    "ক্যালকুলেটর": "calculator",
    "পাওয়ারশেল": "powershell",
    "পাওয়ারশেল": "powershell",
    "টার্মিনাল": "terminal",
    "ফাইল এক্সপ্লোরার": "explorer",
    "এক্সপ্লোরার": "explorer",
    "মাই কম্পিউটার": "explorer",
    "সেটিংস": "settings",
    "পেইন্ট": "paint",
    "ভিএস কোড": "vs code",
    "স্পটিফাই": "spotify",
    "ডিসকর্ড": "discord",
    "জুম": "zoom",
    "স্ল্যাক": "slack",
    "ওয়ার্ড": "word",
    "ওয়ার্ড": "word",
    "এক্সেল": "excel",
    "পাওয়ারপয়েন্ট": "powerpoint",
    "পাওয়ারপয়েন্ট": "powerpoint",
    "চ্যাটজিপিটি": "chatgpt",
    "ক্যালেন্ডার": "calendar",
    "chrome browser": "chrome",
    "web browser": "chrome",
    "file manager": "explorer",
    "my computer": "explorer",
    "this pc": "explorer",
    "power shell": "powershell",
    "code editor": "vs code",
    "visual studio": "vs code",
    "win settings": "settings",
    "windows settings": "settings",
    "tg": "telegram",
    "wa": "whatsapp",
    "yt": "youtube",
    "fb": "facebook",
}


def normalize_app_name(raw: str) -> str:
    """Resolve multilingual, colloquial, or phonetic app/site names to canonical Windows names."""
    clean = re.sub(r"\s+", " ", (raw or "").strip().lower()).strip(" .!?,।\"'")
    if not clean:
        return ""
    if clean in _APP_ALIASES:
        return _APP_ALIASES[clean]
    if clean in _SAFE_APPS or clean in _QUICK_URLS:
        return clean
    for alias, canon in _APP_ALIASES.items():
        if alias == clean or (len(alias) >= 3 and alias in clean and len(clean) <= len(alias) + 12):
            return canon
    return clean


# ── Instant 1 ms local command matcher ───────────────────────────────────────
def try_instant_command(text: str) -> list[PilotCommand] | None:
    """Match common desktop actions in ~1 ms with zero LLM call."""
    raw = (text or "").strip()
    if not raw or len(raw) > 160:
        return None
    low = raw.lower().strip(" .!?")

    simple_map: dict[str, list[PilotCommand]] = {
        "scroll down": [PilotCommand("scroll", {"dy": -420}, raw)],
        "scroll up": [PilotCommand("scroll", {"dy": 420}, raw)],
        "scroll a little more": [PilotCommand("scroll", {"dy": -260}, raw)],
        "page down": [PilotCommand("press", {"keys": "pagedown"}, raw)],
        "page up": [PilotCommand("press", {"keys": "pageup"}, raw)],
        "next tab": [PilotCommand("press", {"keys": "ctrl+tab"}, raw)],
        "previous tab": [PilotCommand("press", {"keys": "ctrl+shift+tab"}, raw)],
        "prev tab": [PilotCommand("press", {"keys": "ctrl+shift+tab"}, raw)],
        "new tab": [PilotCommand("press", {"keys": "ctrl+t"}, raw)],
        "close tab": [PilotCommand("press", {"keys": "ctrl+w"}, raw)],
        "zoom in": [PilotCommand("press", {"keys": "ctrl+equal"}, raw)],
        "zoom out": [PilotCommand("press", {"keys": "ctrl+minus"}, raw)],
        "reset zoom": [PilotCommand("press", {"keys": "ctrl+0"}, raw)],
        "copy": [PilotCommand("press", {"keys": "ctrl+c"}, raw)],
        "paste": [PilotCommand("press", {"keys": "ctrl+v"}, raw)],
        "undo": [PilotCommand("press", {"keys": "ctrl+z"}, raw)],
        "redo": [PilotCommand("press", {"keys": "ctrl+y"}, raw)],
        "select all": [PilotCommand("press", {"keys": "ctrl+a"}, raw)],
        "refresh": [PilotCommand("press", {"keys": "f5"}, raw)],
        "reload": [PilotCommand("press", {"keys": "ctrl+r"}, raw)],
        "go back": [PilotCommand("press", {"keys": "alt+left"}, raw)],
        "go forward": [PilotCommand("press", {"keys": "alt+right"}, raw)],
        "click": [PilotCommand("click_here", {}, raw)],
    }
    if low in simple_map:
        return simple_map[low]

    m_press = re.match(r"^press\s+([a-z0-9_+\- ]{1,32})$", low)
    if m_press:
        combo = "+".join(p.strip() for p in re.split(r"[+\s]+", m_press.group(1)) if p.strip())
        if combo:
            return [PilotCommand("press", {"keys": combo}, raw)]

    if low.startswith("type ") and len(raw) > 5:
        val = raw[5:].strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        if val:
            return [PilotCommand("type", {"text": val}, raw)]

    for yt_pref in ("search youtube for ", "search youtube ", "youtube search "):
        if low.startswith(yt_pref) and len(raw) > len(yt_pref):
            q_txt = raw[len(yt_pref):].strip()
            if q_txt:
                q = urllib.parse.quote_plus(q_txt)
                return [PilotCommand("open_url", {"url": f"https://www.youtube.com/results?search_query={q}"}, raw)]

    for gg_pref in ("search google for ", "search for ", "google "):
        if low.startswith(gg_pref) and len(raw) > len(gg_pref):
            q_txt = raw[len(gg_pref):].strip()
            if q_txt:
                q = urllib.parse.quote_plus(q_txt)
                return [PilotCommand("open_url", {"url": f"https://www.google.com/search?q={q}"}, raw)]

    # Support multilingual/colloquial open verbs (e.g. "open chrome", "ক্রোম ওপেন করো", "টেলিগ্রাম খোলো")
    m_open = re.match(r"^(?:open|launch|start)\s+(.{2,36})$", low)
    if not m_open:
        m_open = re.match(r"^(.{2,36}?)\s*(?:ওপেন করো|ওপেন কর|খোলো|খুলে দাও|চালু করো|খুলো|খুল|खोलो|ओपन करो)$", raw.strip(" .!?।"))
    if m_open:
        target = normalize_app_name(m_open.group(1))
        if target in _QUICK_URLS:
            return [PilotCommand("open_url", {"url": _QUICK_URLS[target]}, raw)]
        if target in _SAFE_APPS:
            return [PilotCommand("open_app", {"app": target}, raw)]

    return None


# ── Command line parser ──────────────────────────────────────────────────────
def parse_commands(text: str) -> list[PilotCommand]:
    """Parse one-command-per-line output from a vision planner model."""
    out: list[PilotCommand] = []
    if not text:
        return out
    cleaned = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
    for line in cleaned.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("//"):
            continue
        # Strip optional numbering like "1. click 100 200"
        s = re.sub(r"^\d+[\.\)]\s+", "", s)
        try:
            parts = shlex.split(s)
        except ValueError:
            parts = s.split()
        if not parts:
            continue
        op = parts[0].lower()
        rest = parts[1:]

        if op in ("say", "done"):
            msg = " ".join(rest).strip()
            out.append(PilotCommand(op, {"text": msg}, s))
        elif op in ("move", "click", "double_click", "right_click"):
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", " ".join(rest))]
            if len(nums) >= 2:
                out.append(PilotCommand(op, {"x": nums[0], "y": nums[1]}, s))
        elif op == "drag":
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", " ".join(rest))]
            if len(nums) >= 4:
                out.append(PilotCommand("drag", {"x1": nums[0], "y1": nums[1], "x2": nums[2], "y2": nums[3]}, s))
        elif op == "type":
            val = " ".join(rest).replace("\\n", "\n")
            out.append(PilotCommand("type", {"text": val}, s))
        elif op == "open_url" and rest:
            url = " ".join(rest).strip()
            if url.startswith(("http://", "https://")):
                out.append(PilotCommand("open_url", {"url": url}, s))
        elif op == "press":
            keys = "+".join(rest).lower().replace(" ", "+")
            if keys:
                out.append(PilotCommand("press", {"keys": keys}, s))
        elif op == "scroll":
            nums = [int(float(x)) for x in re.findall(r"-?\d+(?:\.\d+)?", " ".join(rest))]
            dy = nums[0] if nums else -400
            out.append(PilotCommand("scroll", {"dy": dy}, s))
        elif op == "wait":
            nums = [int(float(x)) for x in re.findall(r"\d+(?:\.\d+)?", " ".join(rest))]
            ms = max(50, min(5000, nums[0] if nums else 400))
            out.append(PilotCommand("wait", {"ms": ms}, s))
        elif op == "open_app" and rest:
            out.append(PilotCommand("open_app", {"app": " ".join(rest).lower()}, s))
        elif op == "tool" and rest:
            tname = rest[0].strip()
            raw_after = s[len(parts[0]):].lstrip()
            json_part = raw_after[len(tname):].strip() if raw_after.startswith(tname) else " ".join(rest[1:]).strip()
            targs: dict[str, Any] = {}
            if json_part:
                try:
                    parsed = json.loads(json_part)
                    if isinstance(parsed, dict):
                        targs = parsed
                except json.JSONDecodeError:
                    targs = {}
            if tname:
                out.append(PilotCommand("tool", {"name": tname, "args": targs}, s))
    return out


_READ_ONLY_TOOLS = {
    "web_research", "list_windows", "read_document", "search_knowledge",
    "build_blueprint", "pc_diagnostics", "analyze_media", "read_screen",
}


# ── Safety gate ──────────────────────────────────────────────────────────────
def evaluate_safety(cmd: PilotCommand, mode: str) -> tuple[str, str]:
    """Return (decision, reason) where decision is 'allow' | 'dry-run' | 'guide' | 'confirm' | 'block'."""
    if cmd.op in ("say", "done", "wait"):
        return "allow", "non-acting"

    if mode == "dry-run":
        return "dry-run", "dry-run mode (nothing injected)"
    if mode == "guide":
        return "guide", "guide mode (highlighting only)"

    if cmd.op == "tool":
        tname = str(cmd.args.get("name") or "")
        targs = cmd.args.get("args") if isinstance(cmd.args.get("args"), dict) else {}
        if tname in _READ_ONLY_TOOLS:
            return "allow", "read-only tool"
        if tname == "clipboard" and str(targs.get("action") or "read").lower() == "read":
            return "allow", "read-only clipboard"
        if tname == "schedule_and_notes" and str(targs.get("action") or "").lower() == "list":
            return "allow", "read-only schedule list"

    if safety.halted():
        return "block", "Emergency Stop is active"

    if cmd.op == "press":
        k = str(cmd.args.get("keys") or "").lower()
        if k in _RISKY_KEYS:
            return "confirm", f"restricted shortcut ({k})"

    if cmd.op == "type":
        t = str(cmd.args.get("text") or "").lower()
        if any(w in t for w in _RISKY_WORDS):
            return "confirm", "potentially sensitive or destructive text"

    return "allow", "verified safe"


# ── Change-gated multi-monitor screen capture ────────────────────────────────
def list_monitors() -> list[dict[str, Any]]:
    """Return all connected physical monitors (1-indexed) with virtual desktop coordinates."""
    try:
        import mss
    except ImportError:
        w, h = 1920, 1080
        if os.name == "nt":
            try:
                user32 = ctypes.windll.user32
                w = int(user32.GetSystemMetrics(0)) or 1920
                h = int(user32.GetSystemMetrics(1)) or 1080
            except Exception:
                pass
        return [{"index": 1, "left": 0, "top": 0, "width": w, "height": h, "is_primary": True, "position": "primary"}]
    out: list[dict[str, Any]] = []
    with mss.mss() as sct:
        mons = sct.monitors
        for idx in range(1, len(mons)):
            m = mons[idx]
            left, top = int(m.get("left", 0)), int(m.get("top", 0))
            w, h = int(m.get("width", 0)), int(m.get("height", 0))
            pos = "primary" if (left == 0 and top == 0) else (
                "left of primary" if left < 0 else "right of primary" if left > 0 else ("above" if top < 0 else "below")
            )
            out.append({
                "index": idx,
                "left": left,
                "top": top,
                "width": w,
                "height": h,
                "is_primary": bool(m.get("is_primary", left == 0 and top == 0)),
                "position": pos,
            })
    return out


def capture_screen(max_width: int = 1280, prev_hash: str = "", quality: int = 72, monitor: int = 1) -> ScreenFrame:
    """Capture a specific monitor (1..N) or ALL monitors combined (monitor=0) via mss."""
    t0 = time.perf_counter()
    import mss
    from PIL import Image

    with mss.mss() as sct:
        count = max(1, len(sct.monitors) - 1)
        if monitor == 0:
            mon_idx = 0
            mon = sct.monitors[0]
        elif 1 <= monitor < len(sct.monitors):
            mon_idx = monitor
            mon = sct.monitors[monitor]
        else:
            mon_idx = 1 if len(sct.monitors) > 1 else 0
            mon = sct.monitors[mon_idx]
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.rgb)

    orig_w, orig_h = img.size
    eff_max = max(max_width, 1600) if (monitor == 0 and count > 1) else max_width
    if orig_w > eff_max:
        ratio = eff_max / float(orig_w)
        img = img.resize((eff_max, max(1, int(round(orig_h * ratio)))), Image.Resampling.BILINEAR)

    # Fast change-gate hash on a tiny grayscale thumbnail
    thumb = img.convert("L").resize((32, 18), Image.Resampling.BILINEAR)
    fhash = hashlib.sha256(thumb.tobytes()).hexdigest()[:16]

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    ms = int(round((time.perf_counter() - t0) * 1000))
    return ScreenFrame(
        width=img.size[0],
        height=img.size[1],
        orig_width=orig_w,
        orig_height=orig_h,
        left=int(mon.get("left", 0)),
        top=int(mon.get("top", 0)),
        jpeg_b64=b64,
        frame_hash=fhash,
        capture_ms=ms,
        changed=(fhash != prev_hash),
        monitor_index=mon_idx,
        monitor_count=count,
    )


# ── Model selection (API-only: uses configured cloud APIs, never local Ollama) ─
def pick_vision_models(requested: str = "") -> list[str]:
    """Return ordered list of configured API vision models (no local Ollama fallback)."""
    req = (requested or "").strip()
    out: list[str] = []
    if req and req.lower() != "auto" and providers.is_api_model(req):
        out.append(req)

    try:
        models = providers.all_models()
        # Prefer vision-capable API models first, then any configured API model
        vision_vals = [m["value"] for m in models if m.get("value") and m.get("vision")]
        other_vals = [m["value"] for m in models if m.get("value") and not m.get("vision")]
        # Prefer fastest active Gemini 3.1/3.5 flash-lite models first (verified ~1.5s), then flash/GPT-4o/Claude
        preferred_order = (
            "gemini-3.1-flash-lite",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite-preview",
            "gemini-3-flash-preview",
            "gemini-3.5-flash",
            "gpt-4o-mini",
            "gpt-4o",
            "claude",
        )
        vision_vals.sort(key=lambda v: next((i for i, k in enumerate(preferred_order) if k in v.lower()), 99))
        for v in vision_vals + other_vals:
            if v not in out:
                out.append(v)
    except Exception:
        log.exception("Failed listing configured API models for Screen Pilot")

    return out[:4]


def pick_vision_model(requested: str = "") -> str:
    cands = pick_vision_models(requested)
    return cands[0] if cands else ""


def _call_vision_planner(models: list[str], task: str, frame: ScreenFrame, history: list[str]) -> tuple[str, int, str]:
    """Call configured FULATO API provider(s) — works with ANY Free or Paid API (vision or text-only)."""
    if not models:
        raise RuntimeError("No AI API key configured. Add any Free or Paid API key in Settings → API Keys.")

    t0 = time.perf_counter()
    hist_txt = "\n".join(f"- {h}" for h in history[-8:]) if history else "None yet."

    vision_capable: set[str] = set()
    try:
        for m in providers.all_models():
            if m.get("value") and m.get("vision"):
                vision_capable.add(m["value"])
    except Exception:
        pass

    last_err = None
    for model in models:
        if not providers.is_api_model(model):
            continue
        has_vision = (model in vision_capable) or any(
            k in model.lower() for k in ("gemini", "gpt-4o", "gpt-5", "claude", "vision", "vl", "pixtral", "llava")
        )
        user_prompt = (
            f"Screen size: {frame.width}x{frame.height}\n"
            f"User task: {task}\n"
            f"Previous steps:\n{hist_txt}\n\n"
            f"Write the next commands (one per line)."
        )
        user_msg: dict[str, Any] = {"role": "user", "content": user_prompt}
        if has_vision:
            user_msg["images"] = [frame.jpeg_b64]
        msgs = [
            {"role": "system", "content": _PILOT_SYSTEM_PROMPT},
            user_msg,
        ]
        try:
            res = providers.chat(model, msgs, tools=[], temperature=0.2, timeout=30)
            content = getattr(getattr(res, "message", None), "content", "") or ""
            if content.strip():
                return content, int(round((time.perf_counter() - t0) * 1000)), model
        except Exception as exc:
            last_err = exc
            log.warning("Screen Pilot API model %s failed: %s", model, exc)
            continue

    raise RuntimeError(str(last_err or "No configured API model returned a valid plan."))


def _clipboard_paste(text: str) -> bool:
    """Copy Unicode text to Windows clipboard and paste via Ctrl+V for fast, accurate typing."""
    if os.name != "nt":
        return False
    try:
        import pyautogui
        CF_UNICODETEXT = 13
        GMEM_MOVEABLE = 0x0002
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        data = (text + "\0").encode("utf-16-le")
        if not user32.OpenClipboard(0):
            return False
        try:
            user32.EmptyClipboard()
            h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not h_mem:
                return False
            ptr = kernel32.GlobalLock(h_mem)
            if not ptr:
                return False
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(h_mem)
            user32.SetClipboardData(CF_UNICODETEXT, h_mem)
        finally:
            user32.CloseClipboard()
        time.sleep(0.03)
        pyautogui.hotkey("ctrl", "v")
        return True
    except Exception:
        return False


# ── OS Executor (Drive mode only) ────────────────────────────────────────────
def _execute_os_command(cmd: PilotCommand, frame: ScreenFrame | None) -> int:
    """Dispatch a single verified OS action in Drive mode. Returns dispatch time in ms."""
    t0 = time.perf_counter()
    import pyautogui

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.04

    if cmd.op == "move" and frame:
        px, py = frame.to_screen_xy(cmd.args["x"], cmd.args["y"])
        pyautogui.moveTo(px, py, duration=0.16)
    elif cmd.op == "click" and frame:
        px, py = frame.to_screen_xy(cmd.args["x"], cmd.args["y"])
        pyautogui.click(px, py)
    elif cmd.op == "click_here":
        pyautogui.click()
    elif cmd.op == "double_click" and frame:
        px, py = frame.to_screen_xy(cmd.args["x"], cmd.args["y"])
        pyautogui.doubleClick(px, py)
    elif cmd.op == "right_click" and frame:
        px, py = frame.to_screen_xy(cmd.args["x"], cmd.args["y"])
        pyautogui.rightClick(px, py)
    elif cmd.op == "drag" and frame:
        x1, y1 = frame.to_screen_xy(cmd.args["x1"], cmd.args["y1"])
        x2, y2 = frame.to_screen_xy(cmd.args["x2"], cmd.args["y2"])
        pyautogui.moveTo(x1, y1, duration=0.12)
        pyautogui.dragTo(x2, y2, duration=0.25, button="left")
    elif cmd.op == "type":
        val = str(cmd.args.get("text") or "")
        # Pure single-line ASCII works reliably in classic PowerShell/CMD via direct keystrokes;
        # Unicode (Bengali, symbols, multi-line code) uses Windows clipboard paste.
        if val.isascii() and "\n" not in val and len(val) <= 120:
            pyautogui.write(val, interval=0.012)
        elif not _clipboard_paste(val):
            pyautogui.write(val, interval=0.015)
    elif cmd.op == "press":
        keys = [k.strip() for k in str(cmd.args.get("keys") or "").split("+") if k.strip()]
        if len(keys) == 1:
            pyautogui.press(keys[0])
        elif len(keys) > 1:
            pyautogui.hotkey(*keys)
    elif cmd.op == "scroll":
        pyautogui.scroll(int(cmd.args.get("dy") or -400))
    elif cmd.op == "wait":
        time.sleep(max(0.05, min(5.0, float(cmd.args.get("ms") or 300) / 1000.0)))
    elif cmd.op == "open_url":
        url = str(cmd.args.get("url") or "").strip()
        if url.startswith(("http://", "https://")):
            webbrowser.open(url)
    elif cmd.op == "open_app":
        app_name = str(cmd.args.get("app") or "").strip()
        low_app = app_name.lower()
        launched = False
        # 1. Check direct known Windows executables first (instant, exact, never hits wrong shortcut!)
        if os.name == "nt" and low_app:
            appdata = os.environ.get("APPDATA", "")
            localapp = os.environ.get("LOCALAPPDATA", "")
            progfiles = os.environ.get("PROGRAMFILES", r"C:\Program Files")
            progfiles86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
            progdata = os.environ.get("PROGRAMDATA", "")
            direct_exes = {
                "chrome": [
                    os.path.join(progfiles, "Google", "Chrome", "Application", "chrome.exe"),
                    os.path.join(progfiles86, "Google", "Chrome", "Application", "chrome.exe"),
                    os.path.join(localapp, "Google", "Chrome", "Application", "chrome.exe"),
                ],
                "google chrome": [
                    os.path.join(progfiles, "Google", "Chrome", "Application", "chrome.exe"),
                    os.path.join(progfiles86, "Google", "Chrome", "Application", "chrome.exe"),
                    os.path.join(localapp, "Google", "Chrome", "Application", "chrome.exe"),
                ],
                "browser": [
                    os.path.join(progfiles, "Google", "Chrome", "Application", "chrome.exe"),
                    os.path.join(progfiles86, "Google", "Chrome", "Application", "chrome.exe"),
                ],
                "telegram": [os.path.join(appdata, "Telegram Desktop", "Telegram.exe")],
                "telegram desktop": [os.path.join(appdata, "Telegram Desktop", "Telegram.exe")],
                "discord": [os.path.join(localapp, "Discord", "Update.exe")],
            }
            _no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            for exe in direct_exes.get(low_app, []):
                if os.path.isfile(exe):
                    if low_app == "discord":
                        subprocess.Popen(
                            [exe, "--processStart", "Discord.exe"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=_no_win,
                        )
                    else:
                        subprocess.Popen(
                            [exe],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=_no_win,
                        )
                    launched = True
                    break

        # 2. Known safe app commands (notepad, calc, chrome, edge, vscode, explorer, spotify, etc.)
        if not launched:
            argv = _SAFE_APPS.get(low_app)
            if argv:
                subprocess.Popen(
                    argv,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                launched = True

        # 3. Ranked Windows Start Menu .lnk lookup (exact match -> shortest clean match; never picks "Uninstall" / unrelated tools)
        if not launched and os.name == "nt" and low_app:
            appdata = os.environ.get("APPDATA", "")
            progdata = os.environ.get("PROGRAMDATA", "")
            start_dirs = [
                os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs"),
                os.path.join(progdata, "Microsoft", "Windows", "Start Menu", "Programs"),
            ]
            candidates: list[tuple[int, int, str]] = []
            for sdir in start_dirs:
                if not os.path.isdir(sdir):
                    continue
                for root, _, files in os.walk(sdir):
                    for fn in files:
                        if not fn.lower().endswith(".lnk"):
                            continue
                        stem = fn[:-4].lower().strip()
                        if "uninstall" in stem:
                            continue
                        if stem == low_app:
                            candidates.append((0, len(stem), os.path.join(root, fn)))
                        elif stem.endswith(" " + low_app) or stem.startswith(low_app + " "):
                            candidates.append((1, len(stem), os.path.join(root, fn)))
                        elif low_app in stem:
                            candidates.append((2, len(stem), os.path.join(root, fn)))
            if candidates:
                candidates.sort()
                try:
                    os.startfile(candidates[0][2])
                    launched = True
                except OSError:
                    pass

        # 4. Universal fallback: Windows Start Search
        if not launched and app_name:
            pyautogui.press("win")
            time.sleep(0.35)
            if not _clipboard_paste(app_name):
                pyautogui.write(app_name, interval=0.02)
            time.sleep(0.45)
            pyautogui.press("enter")

    return int(round((time.perf_counter() - t0) * 1000))


def _describe_cmd(cmd: PilotCommand) -> str:
    if cmd.op == "say":
        return str(cmd.args.get("text") or "Thinking…")
    if cmd.op == "done":
        return str(cmd.args.get("text") or "Done")
    if cmd.op == "move":
        return f"Moving to ({int(cmd.args['x'])}, {int(cmd.args['y'])})"
    if cmd.op == "click":
        return f"Clicking ({int(cmd.args['x'])}, {int(cmd.args['y'])})"
    if cmd.op == "click_here":
        return "Clicking at current cursor"
    if cmd.op == "double_click":
        return f"Double-clicking ({int(cmd.args['x'])}, {int(cmd.args['y'])})"
    if cmd.op == "right_click":
        return f"Right-clicking ({int(cmd.args['x'])}, {int(cmd.args['y'])})"
    if cmd.op == "type":
        t = str(cmd.args.get("text") or "")
        return f"Typing {len(t)} chars"
    if cmd.op == "press":
        return f"Pressing {cmd.args.get('keys', '')}"
    if cmd.op == "scroll":
        dy = int(cmd.args.get("dy") or 0)
        return "Scrolling down" if dy < 0 else "Scrolling up"
    if cmd.op == "open_app":
        return f"Opening {cmd.args.get('app', 'app')}"
    if cmd.op == "open_url":
        return f"Opening {cmd.args.get('url', 'page')}"
    if cmd.op == "drag":
        return "Dragging item"
    if cmd.op == "wait":
        return f"Waiting {cmd.args.get('ms', 300)} ms"
    if cmd.op == "tool":
        return f"Running {cmd.args.get('name', 'tool')}"
    return cmd.op


# ── Esc-twice kill switch watcher (Windows) ──────────────────────────────────
def _watch_esc_twice(stop_ev: threading.Event, on_trigger) -> None:
    if os.name != "nt":
        return
    try:
        user32 = ctypes.windll.user32
        VK_ESCAPE = 0x1B
        was_down = False
        last_tap = 0.0
        while not stop_ev.is_set():
            down = bool(user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)
            if down and not was_down:
                now = time.monotonic()
                if now - last_tap <= 1.0:
                    on_trigger("Esc pressed twice")
                    return
                last_tap = now
            was_down = down
            stop_ev.wait(0.03)
    except Exception:
        return


# ── API-powered audio transcription (Google Gemini native audio / OpenAI) ────
def _pcm_to_wav_bytes(samples: np.ndarray, sample_rate: int = 16000) -> bytes:
    pcm16 = np.clip(samples, -1.0, 1.0)
    pcm16 = (pcm16 * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def _has_configured_api_key() -> bool:
    """Return True if the active account has at least one enabled AI API provider with a key."""
    try:
        d = providers._load()
        for p in (d.get("providers") or []):
            if not p.get("enabled", True):
                continue
            if (p.get("api_key") or "").strip():
                return True
    except Exception:
        pass
    return False


def _get_gemini_provider() -> dict[str, Any] | None:
    d = providers._load()
    provs = [p for p in (d.get("providers") or []) if p.get("enabled", True) and p.get("api_key")]
    return next(
        (
            p for p in provs
            if p.get("kind") == "gemini"
            or (urllib.parse.urlparse(p.get("base_url") or "").hostname or "").lower() == "generativelanguage.googleapis.com"
        ),
        None,
    )


def _gemini_fast_models(gem: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for pref in (
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite-preview",
        "gemini-3-flash-preview",
    ):
        if pref not in out:
            out.append(pref)
    for m in (gem.get("models") or []):
        ml = m.lower()
        if "gemini" in ml and "2.5" not in ml and "tts" not in ml and "image" not in ml and m not in out:
            out.append(m)
    return out[:4]


def call_gemini_audio_vision_one_shot(
    wav_bytes: bytes,
    frame: ScreenFrame,
    wake_name: str = "",
    awake: bool = True,
) -> tuple[str, int, str]:
    """Single ultra-fast (~1.5s) Gemini call: hears user's spoken audio + sees screen -> returns Pilot commands."""
    import requests

    gem = _get_gemini_provider()
    if not gem:
        return "", 0, ""

    t0 = time.perf_counter()
    wav_b64 = base64.b64encode(wav_bytes).decode("ascii")
    wake_rule = ""
    if wake_name and not awake:
        wake_rule = (
            f"IMPORTANT: The user set the wake name '{wake_name}'. "
            f"If the speaker did NOT say '{wake_name}' (or a close pronunciation of it), reply ONLY with: [IGNORE]\n"
        )

    prompt = (
        f"{_PILOT_SYSTEM_PROMPT}\n"
        f"{wake_rule}"
        f"Listen to the attached audio clip (the speaker may speak Bengali, English, Hindi, Arabic, or any language) "
        f"and look at the attached {frame.width}x{frame.height} screenshot.\n"
        f"- If the audio has NO clear human speech (only silence, breathing, clicks, or background noise), reply ONLY with: [SILENCE]\n"
        f"- If the speaker says 'stop', 'cancel', or 'থামো', reply ONLY with: [STOP]\n"
        f"- Otherwise, output the Pilot command lines directly (one per line)."
    )

    payload: dict[str, Any] = {
        "contents": [
            {
                "parts": [
                    {"inline_data": {"mime_type": "audio/wav", "data": wav_b64}},
                    {"inline_data": {"mime_type": "image/jpeg", "data": frame.jpeg_b64}},
                    {"text": prompt},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 120,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }

    headers = {"x-goog-api-key": str(gem["api_key"])}
    for mid in _gemini_fast_models(gem):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent"
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=15)
            if r.ok:
                cands = r.json().get("candidates") or []
                if cands:
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    txt = "".join(str(pt.get("text") or "") for pt in parts).strip()
                    if txt:
                        return txt, int(round((time.perf_counter() - t0) * 1000)), f"gemini:{mid}"
            else:
                log.warning("Pilot 1-call %s HTTP %s", mid, r.status_code)
        except Exception as exc:
            log.warning("Pilot 1-call %s failed (%s)", mid, type(exc).__name__)
    return "", int(round((time.perf_counter() - t0) * 1000)), ""


def transcribe_audio_via_api(wav_bytes: bytes) -> str:
    """Transcribe recorded WAV audio strictly via the user's configured cloud API (Gemini / OpenAI)."""
    import requests

    d = providers._load()
    provs = [p for p in (d.get("providers") or []) if p.get("enabled", True) and p.get("api_key")]

    # 1. Google Gemini native multimodal audio transcription
    gem = _get_gemini_provider()
    if gem:
        gem_models = _gemini_fast_models(gem)

        b64 = base64.b64encode(wav_bytes).decode("ascii")
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": (
                                "Listen carefully to this audio clip. The speaker may speak Bengali (বাংলা), English, "
                                "Hindi, Arabic, or any other language. Transcribe ONLY clear human speech accurately "
                                "in its original language and script. If the audio contains only silence, breathing, "
                                "clicks, or faint background noise with no clear spoken words, return EXACTLY: [SILENCE]"
                            )
                        },
                        {"inline_data": {"mime_type": "audio/wav", "data": b64}},
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 120, "thinkingConfig": {"thinkingBudget": 0}},
        }
        headers = {"x-goog-api-key": str(gem["api_key"])}
        for mid in gem_models[:4]:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent"
            try:
                r = requests.post(url, headers=headers, json=payload, timeout=15)
                if r.ok:
                    cands = r.json().get("candidates") or []
                    if cands:
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        txt = "".join(str(pt.get("text") or "") for pt in parts).strip()
                        if not txt or "[SILENCE]" in txt.upper():
                            return ""
                        return txt
            except Exception as exc:
                log.warning("Gemini audio STT %s failed (%s)", mid, type(exc).__name__)

    # 2. OpenAI / Groq Whisper API fallback if configured
    for p in provs:
        kind = (p.get("kind") or "").lower()
        if kind in ("openai", "groq"):
            base = (p.get("base_url") or "").rstrip("/")
            model_name = "whisper-large-v3-turbo" if kind == "groq" else "whisper-1"
            try:
                r = requests.post(
                    f"{base}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {p['api_key']}"},
                    files={"file": ("pilot.wav", wav_bytes, "audio/wav")},
                    data={"model": model_name},
                    timeout=15,
                )
                if r.ok:
                    return str(r.json().get("text") or "").strip()
            except Exception as exc:
                log.warning("%s audio STT failed: %s", kind, exc)

    return ""


# ── Fuzzy wake-name matcher ──────────────────────────────────────────────────
_STOP_WORDS = {"stop", "cancel", "pause", "halt", "stop it", "থামো", "স্টপ"}
_FULATO_ALIASES = {"fulato", "flato", "plato", "pluto", "foolato", "fulatto", "folato", "ফ্লাটো", "ফুলাটো", "প্লাটো"}


def _edit_dist(a: str, b: str) -> int:
    m, n = len(a), len(b)
    if abs(m - n) > 2:
        return 3
    dp = list(range(m + 1))
    for j in range(1, n + 1):
        prev, dp[0] = dp[0], j
        for i in range(1, m + 1):
            tmp = dp[i]
            dp[i] = prev if a[i - 1] == b[j - 1] else 1 + min(prev, dp[i], dp[i - 1])
            prev = tmp
    return dp[m]


def match_wake_command(spoken: str, wake_name: str) -> tuple[bool, str]:
    raw = (spoken or "").strip()
    if not raw:
        return False, ""
    w = (wake_name or "").strip()
    if not w:
        return True, raw
    w_low = w.lower()
    aliases = _FULATO_ALIASES if w_low == "fulato" else {w_low}
    tokens = raw.split()
    for i, tok in enumerate(tokens[:4]):
        clean = re.sub(r"^[^\w\u0980-\u09ff]+|[^\w\u0980-\u09ff]+$", "", tok.lower())
        if not clean:
            continue
        hit = (
            clean in aliases
            or (len(w_low) >= 5 and _edit_dist(clean, w_low) <= 2)
            or (3 <= len(w_low) < 5 and _edit_dist(clean, w_low) <= 1)
        )
        if hit:
            rest = " ".join(tokens[i + 1 :]).lstrip(",:;.!?- ").strip()
            return True, rest
    return False, ""


def _pick_edge_voice(text: str) -> str:
    """Pick a fast, verified neural voice matching the reply's script/language."""
    if re.search(r"[\u0980-\u09ff]", text):
        return "bn-IN-TanishaaNeural"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi-IN-SwaraNeural"
    if re.search(r"[\u0600-\u06ff]", text):
        return "ar-SA-ZariyahNeural"
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja-JP-NanamiNeural"
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh-CN-XiaoxiaoNeural"
    if re.search(r"[\uac00-\ud7af]", text):
        return "ko-KR-SunHiNeural"
    if re.search(r"[\u0400-\u04ff]", text):
        return "ru-RU-SvetlanaNeural"
    return "en-US-AriaNeural"


def _render_gemini_tts_wav(text: str) -> bytes:
    """Render natural multilingual API voice via Google Gemini native TTS (24kHz PCM WAV)."""
    import requests

    gem = _get_gemini_provider()
    if not gem:
        return b""
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent"
    headers = {"x-goog-api-key": str(gem["api_key"])}
    payload = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Aoede"}}},
        },
    }
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=9.0)
        if not r.ok:
            log.warning("Pilot Gemini TTS HTTP %s", r.status_code)
            return b""
        cands = r.json().get("candidates") or []
        parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
        idata = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
        if not idata or not idata.get("data"):
            return b""
        pcm = base64.b64decode(idata["data"])
        if not pcm:
            return b""
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm)
        return buf.getvalue()
    except Exception as exc:
        log.warning("Pilot Gemini TTS failed (%s): %s", type(exc).__name__, exc)
        return b""


def _render_openai_tts_mp3(text: str) -> bytes:
    """Render voice via OpenAI TTS API if configured."""
    import requests

    d = providers._load()
    oai = next(
        (p for p in (d.get("providers") or []) if p.get("enabled", True) and p.get("api_key") and (p.get("kind") or "").lower() == "openai"),
        None,
    )
    if not oai:
        return b""
    base = (oai.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    try:
        r = requests.post(
            f"{base}/audio/speech",
            headers={"Authorization": f"Bearer {oai['api_key']}"},
            json={"model": "tts-1", "voice": "nova", "input": text},
            timeout=6.0,
        )
        return r.content if r.ok and len(r.content) > 500 else b""
    except Exception as exc:
        log.warning("Pilot OpenAI TTS failed (%s): %s", type(exc).__name__, exc)
        return b""


def _render_edge_tts_mp3(text: str) -> bytes:
    """Render natural multilingual neural TTS MP3 via edge-tts."""
    try:
        import edge_tts

        voice = _pick_edge_voice(text)

        async def _gen() -> bytes:
            comm = edge_tts.Communicate(text, voice=voice)
            out = bytearray()
            async for ch in comm.stream():
                if ch.get("type") == "audio":
                    out.extend(ch["data"])
            return bytes(out)

        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(asyncio.wait_for(_gen(), timeout=6.0))
        finally:
            loop.close()
    except Exception as exc:
        log.warning("Pilot edge-tts render failed (%s): %s", type(exc).__name__, exc)
        return b""


def render_voice_audio(text: str, prefer_provider: str = "auto") -> tuple[bytes, str, str]:
    """Return (audio_bytes, suffix, backend_name) using fast API/neural voice for any provider."""
    msg = (text or "").strip()[:260]
    if not msg:
        return b"", "", ""

    pref = (prefer_provider or "auto").lower()

    # 1. OpenAI TTS (~0.8s) if OpenAI key is configured
    mp3 = _render_openai_tts_mp3(msg)
    if mp3:
        return mp3, ".mp3", "openai-tts"

    # 2. Fast neural edge-tts (~1.5s, all languages) for non-Gemini Free/Paid APIs
    if pref != "auto" and "gemini" not in pref:
        mp3 = _render_edge_tts_mp3(msg)
        if mp3:
            return mp3, ".mp3", "edge-tts"

    # 3. Fast neural edge-tts primary fallback or Gemini TTS
    mp3 = _render_edge_tts_mp3(msg)
    if mp3:
        return mp3, ".mp3", "edge-tts"

    wav = _render_gemini_tts_wav(msg)
    if wav:
        return wav, ".wav", "gemini-tts"

    return b"", "", ""


def render_neural_mp3_b64(text: str) -> str:
    """Legacy helper returning base64 audio string for browser fallback."""
    raw, _, _ = render_voice_audio(text)
    return base64.b64encode(raw).decode("ascii") if raw else ""


_GUI_GROUNDING_PROMPT = """You are FULATO Desktop GUI Agent controlling a live Windows PC.
You see a live screenshot of the user's screen and must complete the user's task step-by-step across turns.
Reply ONLY with one command per line — no markdown fences, no commentary outside commands.

COORDINATE SYSTEM (CRITICAL):
- All x and y coordinates MUST be normalized integers from 0 to 1000:
  - x = 0 is the left edge, x = 500 is horizontal center, x = 1000 is the right edge.
  - y = 0 is the top edge, y = 500 is vertical center, y = 1000 is the bottom edge.
- Aim for the EXACT CENTER of the target text, chat row, button, or input field.

Available commands:
  click <x> <y>
  double_click <x> <y>
  right_click <x> <y>
  drag <x1> <y1> <x2> <y2>
  type "<exact text to type (supports Bengali, English, Unicode, code, \\n)>"
  press <key or combo: enter, tab, escape, ctrl+f, ctrl+l, ctrl+a, ctrl+c, ctrl+v, alt+tab>
  scroll <amount: -500 down, 500 up>
  wait <ms>
  open_url "<https://...>"
  open_app "<Windows app name>"
  done "<concise confirmation of what was completed>"

Rules:
- Look carefully at the CURRENT screenshot AND the provided UI element map (exact 0..1000 centers) before deciding.
- When a target button/field/row appears in the UI element map, PREFER its exact `(cx, cy)` coordinates.
- In chat apps (Telegram, WhatsApp, Discord, Slack): if the contact/chat is visible in the left sidebar, `click` its exact center `(x, y)`. If not visible, click the Search box (or `press ctrl+f`), `type "<name>"`, `wait 400`, then in the next turn click the matching result.
- After clicking a chat, if the task also asks to write/send a message: click the message input box (bottom area) or verify cursor focus, `type "<message>"`, and `press enter` (if asked to send) — then `done`.
- When uploading a file on a website, click the Upload / Choose File button and end the turn with `wait 600`; once the Windows File Picker opens, paste the full local file path with `type "<full path>"` and `press enter`.
- If a step opens a new panel/chat/search result, stop the turn with `wait 450` so you receive a fresh screenshot for the next step.
- Only output `done` AFTER the requested action is actually visible/completed on screen.
- Never guess passwords, payment details, or destructive deletions.
"""


def _pick_grounding_models(requested: str = "") -> list[str]:
    """Pick the most accurate vision grounding API models (prefer full Flash/Pro/GPT-4o/Claude over tiny lite)."""
    req = (requested or "").strip()
    out: list[str] = []
    if req and req.lower() != "auto" and providers.is_api_model(req):
        out.append(req)
    try:
        models = providers.all_models()
        vision_vals = [m["value"] for m in models if m.get("value") and m.get("vision")]
        grounding_order = (
            "gemini-3-flash-preview",
            "gemini-2.5-flash",
            "gemini-3.5-flash",
            "gpt-4o",
            "claude",
            "gemini-3.1-flash-lite",
        )
        vision_vals.sort(key=lambda v: next((i for i, k in enumerate(grounding_order) if k in v.lower()), 99))
        for v in vision_vals:
            if v not in out:
                out.append(v)
    except Exception:
        pass
    return out[:4]


def _move_cursor_abs(px: int, py: int) -> None:
    """Move cursor to exact virtual-desktop coordinates (supports negative multi-monitor coords on Windows)."""
    if os.name == "nt":
        try:
            ctypes.windll.user32.SetCursorPos(int(px), int(py))
            return
        except Exception:
            pass
    import pyautogui
    pyautogui.moveTo(px, py, duration=0.10)


def _norm1000_to_screen_xy(x: float, y: float, frame: ScreenFrame | None = None) -> tuple[int, int]:
    """Map normalized 0..1000 coordinates to exact virtual-desktop screen pixels (supports all monitors)."""
    nx = max(0.0, min(1000.0, float(x))) / 1000.0
    ny = max(0.0, min(1000.0, float(y))) / 1000.0
    if frame is not None:
        px = int(round(frame.left + nx * max(1, frame.orig_width - 1)))
        py = int(round(frame.top + ny * max(1, frame.orig_height - 1)))
        return px, py
    import pyautogui
    sw, sh = pyautogui.size()
    return int(round(nx * max(1, sw - 1))), int(round(ny * max(1, sh - 1)))


def _execute_gui_norm_command(cmd: PilotCommand, frame: ScreenFrame | None = None) -> str:
    """Execute one GUI command using normalized 0..1000 coordinates across any monitor."""
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.04

    if cmd.op == "click":
        px, py = _norm1000_to_screen_xy(cmd.args["x"], cmd.args["y"], frame)
        _move_cursor_abs(px, py)
        time.sleep(0.04)
        pyautogui.click()
        return f"clicked ({px}, {py})"
    if cmd.op == "double_click":
        px, py = _norm1000_to_screen_xy(cmd.args["x"], cmd.args["y"], frame)
        _move_cursor_abs(px, py)
        time.sleep(0.04)
        pyautogui.doubleClick()
        return f"double-clicked ({px}, {py})"
    if cmd.op == "right_click":
        px, py = _norm1000_to_screen_xy(cmd.args["x"], cmd.args["y"], frame)
        _move_cursor_abs(px, py)
        time.sleep(0.04)
        pyautogui.rightClick()
        return f"right-clicked ({px}, {py})"
    if cmd.op == "drag":
        x1, y1 = _norm1000_to_screen_xy(cmd.args["x1"], cmd.args["y1"], frame)
        x2, y2 = _norm1000_to_screen_xy(cmd.args["x2"], cmd.args["y2"], frame)
        _move_cursor_abs(x1, y1)
        pyautogui.mouseDown()
        time.sleep(0.06)
        _move_cursor_abs(x2, y2)
        time.sleep(0.06)
        pyautogui.mouseUp()
        return f"dragged ({x1},{y1})->({x2},{y2})"
    _execute_os_command(cmd, frame)
    return _describe_cmd(cmd)


def _call_gui_grounder(models: list[str], task: str, frame: ScreenFrame, history: list[str]) -> tuple[str, str]:
    """Call grounding-grade vision API with hybrid Windows UI Automation element map."""
    from . import pilot_skills
    ui_map = pilot_skills.inspect_ui_elements()
    ui_block = f"\nVisible UI elements (exact 0..1000 centers):\n{ui_map}\n" if ui_map else ""
    hist_txt = "\n".join(f"- {h}" for h in history[-8:]) if history else "None yet."
    user_prompt = (
        f"Goal: {task}\n"
        f"{ui_block}"
        f"Completed steps so far:\n{hist_txt}\n\n"
        f"Output the next command(s) using 0..1000 normalized coordinates (one per line)."
    )
    msgs = [
        {"role": "system", "content": _GUI_GROUNDING_PROMPT},
        {"role": "user", "content": user_prompt, "images": [frame.jpeg_b64]},
    ]
    last_err = None
    for model in models:
        if not providers.is_api_model(model):
            continue
        try:
            res = providers.chat(model, msgs, tools=[], temperature=0.1, timeout=25)
            content = (getattr(getattr(res, "message", None), "content", "") or "").strip()
            if content:
                return content, model
        except Exception as exc:
            last_err = exc
            log.warning("Pilot GUI grounder %s failed: %s", model, exc)
    raise RuntimeError(str(last_err or "No vision API model available."))


_APP_PROCESS_NAMES: dict[str, list[str]] = {
    "chrome": ["chrome.exe"],
    "google chrome": ["chrome.exe"],
    "browser": ["chrome.exe", "msedge.exe"],
    "edge": ["msedge.exe"],
    "microsoft edge": ["msedge.exe"],
    "telegram": ["Telegram.exe"],
    "telegram desktop": ["Telegram.exe"],
    "whatsapp": ["WhatsApp.exe"],
    "discord": ["Discord.exe"],
    "notepad": ["notepad.exe"],
    "calculator": ["CalculatorApp.exe", "calc.exe"],
    "calc": ["CalculatorApp.exe", "calc.exe"],
    "paint": ["mspaint.exe"],
    "powershell": ["powershell.exe", "pwsh.exe"],
    "windows powershell": ["powershell.exe", "pwsh.exe"],
    "cmd": ["cmd.exe"],
    "command prompt": ["cmd.exe"],
    "terminal": ["WindowsTerminal.exe"],
    "windows terminal": ["WindowsTerminal.exe"],
    "vs code": ["Code.exe"],
    "vscode": ["Code.exe"],
    "visual studio code": ["Code.exe"],
    "spotify": ["Spotify.exe"],
    "word": ["WINWORD.EXE"],
    "excel": ["EXCEL.EXE"],
    "powerpoint": ["POWERPNT.EXE"],
    "vlc": ["vlc.exe"],
    "obs": ["obs64.exe"],
    "zoom": ["Zoom.exe"],
    "slack": ["slack.exe"],
    "steam": ["steam.exe"],
    "task manager": ["Taskmgr.exe"],
    "settings": ["SystemSettings.exe"],
}

_DANGEROUS_SHELL = (
    "format ", "rm -rf /", "remove-item -recurse -force c:\\", "del /s /q c:\\",
    "bcdedit", "diskpart", "reg delete hklm", "shutdown /s", "stop-computer",
)


def _close_windows_app(app_name: str) -> str:
    """Close any running Windows app cleanly by process name or close the active window."""
    low = (app_name or "").strip().lower()
    if not low or low in ("current", "active", "this", "window", "active window"):
        import pyautogui
        pyautogui.hotkey("alt", "f4")
        return "Closed the active window."

    if os.name != "nt":
        return "App closing is only supported on Windows."

    exes = list(_APP_PROCESS_NAMES.get(low, []))
    if not exes:
        clean = re.sub(r"[^a-zA-Z0-9._-]", "", low)
        if clean:
            exes.append(clean if clean.endswith(".exe") else f"{clean}.exe")

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    # For terminal/shell apps, only close visible top-level windows (never kill our own parent process!)
    if low in ("powershell", "windows powershell", "cmd", "command prompt"):
        ps = (
            f"$myPid = {os.getpid()}; $parPid = {os.getppid()}; "
            f"$p = Get-Process | Where-Object {{ $_.MainWindowHandle -ne 0 -and $_.Id -ne $myPid -and $_.Id -ne $parPid -and ($_.ProcessName -match '^(powershell|pwsh|cmd|WindowsTerminal)$') }}; "
            f"if ($p) {{ $p | ForEach-Object {{ $_.CloseMainWindow() | Out-Null }}; 'CLOSED' }} else {{ 'NOT_FOUND' }}"
        )
        r_term = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, creationflags=flags, timeout=6)
        if "CLOSED" in (r_term.stdout or ""):
            return f"Closed {app_name}."
        return f"{app_name} was not running."

    closed_any = False
    for exe in exes:
        # Try graceful close first (no /F), then force if still alive
        r1 = subprocess.run(["taskkill", "/IM", exe, "/T"], capture_output=True, text=True, creationflags=flags, timeout=5)
        if r1.returncode == 0:
            closed_any = True
            continue
        r2 = subprocess.run(["taskkill", "/F", "/IM", exe, "/T"], capture_output=True, text=True, creationflags=flags, timeout=5)
        if r2.returncode == 0:
            closed_any = True

    if closed_any:
        return f"Closed {app_name}."

    # Fallback: match window title via PowerShell and close its process
    ps = (
        f"$p = Get-Process | Where-Object {{ $_.MainWindowTitle -and $_.MainWindowTitle -like '*{app_name.replace(chr(39), '')}*' }}; "
        f"if ($p) {{ $p | ForEach-Object {{ $_.CloseMainWindow() | Out-Null }}; 'CLOSED' }} else {{ 'NOT_FOUND' }}"
    )
    r3 = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, creationflags=flags, timeout=6)
    if "CLOSED" in (r3.stdout or ""):
        return f"Closed {app_name}."
    return f"{app_name} was not running."


def _focus_windows_window(title: str, action: str = "focus") -> str:
    """Bring to front, maximize, or minimize any open Windows window matching title."""
    if os.name != "nt":
        return "Window control is only supported on Windows."
    needle = (title or "").strip().lower()
    act = (action or "focus").strip().lower()
    user32 = ctypes.windll.user32
    found_hwnds: list[tuple[int, str]] = []

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def _cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            ln = user32.GetWindowTextLengthW(hwnd)
            if ln > 0:
                buf = ctypes.create_unicode_buffer(ln + 1)
                user32.GetWindowTextW(hwnd, buf, ln + 1)
                txt = buf.value
                if needle in txt.lower():
                    found_hwnds.append((hwnd, txt))
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    if not found_hwnds:
        return f"No open window matching '{title}'."
    hwnd, matched = found_hwnds[0]
    SW_RESTORE, SW_MAXIMIZE, SW_MINIMIZE = 9, 3, 6
    if act == "minimize":
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        return f"Minimized {matched}."
    if act == "maximize":
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        user32.SetForegroundWindow(hwnd)
        return f"Maximized {matched}."
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)
    return f"Switched to {matched}."


def _run_system_control(action: str) -> str:
    import pyautogui
    act = (action or "").strip().lower()
    if act == "volume_up":
        for _ in range(5):
            pyautogui.press("volumeup")
        return "Volume increased."
    if act == "volume_down":
        for _ in range(5):
            pyautogui.press("volumedown")
        return "Volume decreased."
    if act in ("mute", "unmute"):
        pyautogui.press("volumemute")
        return "Toggled mute."
    if act == "play_pause":
        pyautogui.press("playpause")
        return "Toggled play/pause."
    if act == "next_track":
        pyautogui.press("nexttrack")
        return "Skipped to next track."
    if act == "prev_track":
        pyautogui.press("prevtrack")
        return "Went to previous track."
    if act in ("show_desktop", "minimize_all"):
        pyautogui.hotkey("win", "d")
        return "Toggled desktop."
    if act == "task_view":
        pyautogui.hotkey("win", "tab")
        return "Opened Task View."
    if act == "screenshot":
        pyautogui.hotkey("win", "shift", "s")
        return "Opened screenshot tool."
    if act in ("brightness_up", "brightness_down"):
        if os.name != "nt":
            return "Brightness control is only supported on Windows."
        delta = 15 if act == "brightness_up" else -15
        ps = (
            "$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction SilentlyContinue; "
            "$meth = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction SilentlyContinue; "
            "if ($m -and $meth) { "
            f"$next = [Math]::Max(10, [Math]::Min(100, [int]$m.CurrentBrightness + ({delta}))); "
            "Invoke-CimMethod -InputObject $meth -MethodName WmiSetBrightness -Arguments @{Timeout=1; Brightness=$next} | Out-Null; "
            "\"Brightness set to $next%\" "
            "} else { 'UNSUPPORTED' }"
        )
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, creationflags=flags, timeout=6)
        out = (r.stdout or "").strip()
        if "Brightness set to" in out:
            return out
        return "This display does not expose Windows WMI brightness control (use monitor buttons)."
    if act in ("dark_mode", "light_mode"):
        if os.name != "nt":
            return "Theme switching is only supported on Windows."
        val = 0 if act == "dark_mode" else 1
        ps = (
            "$p = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize'; "
            f"Set-ItemProperty -Path $p -Name AppsUseLightTheme -Value {val} -Type DWord; "
            f"Set-ItemProperty -Path $p -Name SystemUsesLightTheme -Value {val} -Type DWord; "
            "'OK'"
        )
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, creationflags=flags, timeout=6)
        if r.returncode == 0:
            return "Switched Windows to Dark Mode." if act == "dark_mode" else "Switched Windows to Light Mode."
        return "Could not update Windows theme setting."
    return f"Unknown system control action: {action}"


def _run_safe_shell(command: str) -> str:
    cmd = (command or "").strip()
    if not cmd:
        return "No command provided."
    low = cmd.lower()
    if any(bad in low for bad in _DANGEROUS_SHELL):
        return "Blocked destructive command for safety."
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd],
        capture_output=True,
        text=True,
        creationflags=flags,
        timeout=12,
    )
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    if r.returncode == 0:
        return (out or "Command completed successfully.")[:600]
    return f"Command returned error: {(err or out)[:300]}"


def _foreground_is_elevated() -> bool:
    """Return True if the active Windows foreground window is running as Administrator while we are not."""
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        shell32 = ctypes.windll.shell32
        if shell32.IsUserAnAdmin():
            return False
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return False
        # PROCESS_QUERY_LIMITED_INFORMATION = 0x1000; if OpenProcess with PROCESS_VM_READ fails (access denied),
        # the target window is running at higher integrity (Administrator) and Windows UIPI blocks SendInput.
        PROCESS_QUERY_INFORMATION = 0x0400
        h = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION, False, pid.value)
        if not h:
            return True
        kernel32.CloseHandle(h)
        return False
    except Exception:
        return False


def _create_desktop_document(title: str, content: str, fmt: str = "pdf") -> str:
    """Create a real formatted PDF, DOCX, MD, HTML, or TXT file on Desktop and open it."""
    import html as html_mod
    from pathlib import Path
    from . import workspace

    clean_title = re.sub(r'[\\/:*?"<>|]+', " ", (title or "Document").strip())[:80] or "Document"
    fmt_low = (fmt or "pdf").strip().lower().lstrip(".")
    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)

    # Convert plain text / simple markdown paragraphs into clean HTML
    raw = (content or "").strip()
    if "<p>" in raw or "<h1>" in raw or "<ul>" in raw:
        body_html = raw
    else:
        paras = []
        for block in re.split(r"\n\s*\n", raw):
            b = block.strip()
            if not b:
                continue
            if b.startswith("### "):
                paras.append(f"<h3>{html_mod.escape(b[4:])}</h3>")
            elif b.startswith("## "):
                paras.append(f"<h2>{html_mod.escape(b[3:])}</h2>")
            elif b.startswith("# "):
                paras.append(f"<h1>{html_mod.escape(b[2:])}</h1>")
            else:
                lines = "<br/>".join(html_mod.escape(ln) for ln in b.splitlines())
                paras.append(f"<p>{lines}</p>")
        body_html = "\n".join(paras) or f"<p>{html_mod.escape(raw)}</p>"

    if fmt_low == "pdf":
        page_html = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>{html_mod.escape(clean_title)}</title>"
            "<style>body{font:15px/1.7 'Nirmala UI','Segoe UI',system-ui,sans-serif;max-width:740px;"
            "margin:36px auto;padding:0 24px;color:#111827}h1{font-size:24px;margin-bottom:14px;"
            "border-bottom:2px solid #e5e7eb;padding-bottom:8px}h2{font-size:18px;margin-top:20px}"
            "p{margin:10px 0}</style></head>"
            f"<body><h1>{html_mod.escape(clean_title)}</h1>{body_html}</body></html>"
        )
        out_pdf = desktop / f"{clean_title}.pdf"
        tmp_html = ""
        try:
            fd, tmp_html = tempfile.mkstemp(suffix=".html")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(page_html)
            chrome_cands = [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ]
            browser_exe = next((p for p in chrome_cands if os.path.isfile(p)), "")
            if not browser_exe:
                return "Could not find Chrome or Edge to render PDF."
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            file_uri = Path(tmp_html).as_uri()
            subprocess.run(
                [browser_exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out_pdf}", file_uri],
                capture_output=True,
                timeout=20,
                creationflags=flags,
            )
            if out_pdf.is_file() and out_pdf.stat().st_size > 200:
                try:
                    os.startfile(str(out_pdf))
                except OSError:
                    pass
                return f"Created and opened PDF on Desktop: {out_pdf.name}"
            return "Failed to render PDF file."
        finally:
            if tmp_html:
                try:
                    os.unlink(tmp_html)
                except OSError:
                    pass

    data, fname, _ = workspace.export(clean_title, body_html, fmt_low)
    out_path = desktop / fname
    out_path.write_bytes(data)
    try:
        os.startfile(str(out_path))
    except OSError:
        pass
    return f"Created and opened {out_path.name} on Desktop."


def _play_youtube_query(query: str) -> str:
    """Search YouTube and open the top matching video directly so it plays immediately."""
    import requests
    q = (query or "").strip()
    if not q:
        webbrowser.open("https://www.youtube.com")
        return "Opened YouTube."
    search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}"
    try:
        r = requests.get(search_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        if r.ok:
            m = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', r.text)
            if m:
                vid_url = f"https://www.youtube.com/watch?v={m.group(1)}"
                webbrowser.open(vid_url)
                return f"Playing top YouTube video for '{q}' ({vid_url})."
    except Exception:
        pass
    webbrowser.open(search_url)
    return f"Opened YouTube search for '{q}'."


def _analyze_local_media(path_hint: str, question: str = "") -> str:
    """Watch a local video (sample key frames + audio) or listen to an audio file via Gemini API."""
    from pathlib import Path
    import requests

    gem = _get_gemini_provider()
    if not gem:
        return "Google Gemini API key is needed to watch videos or analyze audio files."

    raw_p = (path_hint or "").strip().strip('"').strip("'")
    p = Path(raw_p)
    if not p.is_file():
        for base in (Path.home() / "Desktop", Path.home() / "Downloads", Path.home() / "Videos", Path.home()):
            cand = base / raw_p
            if cand.is_file():
                p = cand
                break
            matches = [f for f in base.glob(f"*{raw_p}*") if f.is_file()] if base.is_dir() else []
            if matches:
                p = matches[0]
                break
    if not p.is_file():
        return f"Could not find media file '{path_hint}' on PC."

    ext = p.suffix.lower()
    parts: list[dict[str, Any]] = []
    ffmpeg = shutil.which("ffmpeg")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    if ext in (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"):
        # Extract up to 60s of 16kHz mono wav for fast multimodal audio understanding
        if ffmpeg:
            proc = subprocess.run(
                [ffmpeg, "-i", str(p), "-t", "60", "-ac", "1", "-ar", "16000", "-f", "wav", "pipe:1"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=flags, timeout=20,
            )
            if proc.stdout:
                parts.append({"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(proc.stdout).decode("ascii")}})
    elif ext in (".mp4", ".mkv", ".mov", ".webm", ".avi"):
        if ffmpeg:
            with tempfile.TemporaryDirectory() as td:
                # Sample up to 6 key frames across the video + first 45s audio track
                subprocess.run(
                    [ffmpeg, "-i", str(p), "-vf", "fps=1/5,scale=640:-1", "-frames:v", "6", os.path.join(td, "f%02d.jpg")],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, timeout=25,
                )
                for fn in sorted(os.listdir(td)):
                    if fn.endswith(".jpg"):
                        with open(os.path.join(td, fn), "rb") as f:
                            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f.read()).decode("ascii")}})
                aproc = subprocess.run(
                    [ffmpeg, "-i", str(p), "-t", "45", "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", "pipe:1"],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=flags, timeout=20,
                )
                if aproc.stdout and len(aproc.stdout) < 4_000_000:
                    parts.append({"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(aproc.stdout).decode("ascii")}})
    else:
        return f"Unsupported media file type: {ext}"

    if not parts:
        return f"Could not read frames or audio from {p.name}."

    q = (question or "Summarize what happens and what is said in this media.").strip()
    parts.append({"text": f"Analyze this media file ({p.name}) and answer concisely in 2-3 sentences: {q}"})
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3-flash-preview:generateContent?key={gem['api_key']}"
    r = requests.post(url, json={"contents": [{"parts": parts}]}, timeout=30)
    if r.ok:
        cands = r.json().get("candidates") or []
        out_parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
        txt = "".join(str(pt.get("text") or "") for pt in out_parts).strip()
        if txt:
            return txt[:600]
    return f"Could not analyze {p.name} right now."


_WIN_SETTINGS_MAP: dict[str, str] = {
    "home": "ms-settings:",
    "wifi": "ms-settings:network-wifi",
    "wi-fi": "ms-settings:network-wifi",
    "network": "ms-settings:network-status",
    "bluetooth": "ms-settings:bluetooth",
    "display": "ms-settings:display",
    "sound": "ms-settings:sound",
    "audio": "ms-settings:sound",
    "apps": "ms-settings:appsfeatures",
    "storage": "ms-settings:storagesense",
    "privacy": "ms-settings:privacy",
    "updates": "ms-settings:windowsupdate",
    "update": "ms-settings:windowsupdate",
    "startup": "ms-settings:startupapps",
    "battery": "ms-settings:batterysaver",
    "power": "ms-settings:powersleep",
    "personalization": "ms-settings:personalization",
    "theme": "ms-settings:personalization-colors",
    "notifications": "ms-settings:notifications",
    "accounts": "ms-settings:yourinfo",
    "time": "ms-settings:dateandtime",
    "language": "ms-settings:regionlanguage",
    "about": "ms-settings:about",
}


def _resolve_user_path(raw_path: str):
    from pathlib import Path
    s = (raw_path or "").strip().strip('"').strip("'")
    if not s:
        return Path.home() / "Desktop"
    p = Path(s).expanduser()
    if not p.is_absolute():
        low = s.lower()
        if low.startswith(("desktop/", "desktop\\", "downloads/", "downloads\\", "documents/", "documents\\")):
            p = Path.home() / s
        else:
            p = Path.home() / "Desktop" / s
    return p.resolve()


def _is_protected_system_path(p) -> bool:
    low = str(p).lower()
    return low.startswith((r"c:\windows", r"c:\program files", r"c:\programdata"))


def _manage_file_tool(action: str, path: str, content: str = "") -> str:
    act = (action or "").strip().lower()
    p = _resolve_user_path(path)
    if act == "read":
        if not p.is_file():
            return f"File not found: {p}"
        txt = p.read_text(encoding="utf-8", errors="replace")
        return txt[:2400] if txt else "(empty file)"
    if act == "list":
        if not p.is_dir():
            return f"Folder not found: {p}"
        items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:40]
        return "\n".join(("[DIR] " if i.is_dir() else "") + i.name for i in items) or "(empty folder)"
    if act == "search":
        if not p.is_dir():
            return f"Folder not found: {p}"
        q = (content or "").strip().lower()
        hits = []
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".venv", "__pycache__")]
            for fn in files:
                if not q or q in fn.lower():
                    hits.append(os.path.join(root, fn))
                    if len(hits) >= 25:
                        break
            if len(hits) >= 25:
                break
        return "\n".join(hits) if hits else f"No files matching '{q}' in {p}."
    if _is_protected_system_path(p):
        return "Blocked modifying protected Windows system directory."
    if act == "mkdir":
        p.mkdir(parents=True, exist_ok=True)
        return f"Created folder: {p}"
    if act == "write":
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content or "", encoding="utf-8")
        return f"Saved {len(content or '')} chars to {p}"
    if act == "append":
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(content or "")
        return f"Appended {len(content or '')} chars to {p}"
    if act == "move":
        if not p.exists():
            return f"Source not found: {p}"
        dst = _resolve_user_path(content)
        if _is_protected_system_path(dst):
            return "Blocked moving into protected Windows system directory."
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(dst))
        return f"Moved {p.name} to {dst}"
    return f"Unknown file action: {action}"


def _download_file_tool(url: str, filename: str = "", folder: str = "") -> str:
    from pathlib import Path
    import requests
    u = (url or "").strip()
    if not u.startswith(("http://", "https://")):
        return "URL must start with http:// or https://."
    if (folder or "").strip():
        dl_dir = _resolve_user_path(folder)
        if _is_protected_system_path(dl_dir):
            return "Blocked downloading into protected Windows system directory."
    else:
        dl_dir = Path.home() / "Downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    raw_name = (filename or "").strip() or os.path.basename(urllib.parse.urlparse(u).path) or f"download_{int(time.time())}"
    safe_name = re.sub(r'[\\/:*?"<>|]+', "_", raw_name)[:120]
    out_path = dl_dir / safe_name
    with requests.get(u, stream=True, timeout=30, headers={"User-Agent": "FULATO/1.7"}) as r:
        if not r.ok:
            return f"Download failed with HTTP {r.status_code}."
        total = 0
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
                    total += len(chunk)
                    if total > 250 * 1024 * 1024:
                        return "Download stopped: exceeds 250 MB safety limit."
    kb = total / 1024.0
    size_str = f"{kb/1024.0:.1f} MB" if kb >= 1024 else f"{kb:.1f} KB"
    return f"Downloaded {out_path.name} ({size_str}) to {dl_dir}."


def _upload_file_to_dialog(path: str) -> str:
    """Paste a verified local file path into an open Windows File Picker dialog and confirm."""
    p = _resolve_user_path(path)
    if not p.is_file():
        return f"File not found for upload: {p}"
    if _foreground_is_elevated():
        return "Blocked by Windows UIPI: active window is running as Administrator."
    import pyautogui
    if not _clipboard_paste(str(p)):
        pyautogui.write(str(p), interval=0.01)
    time.sleep(0.25)
    pyautogui.press("enter")
    return f"Selected file for upload: {p.name}"


def _install_app_tool(query: str, install: bool = False) -> str:
    q = (query or "").strip()
    if not q:
        return "No app name specified."
    winget = shutil.which("winget")
    if not winget:
        return "winget is not available on this Windows PC."
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if not install:
        r = subprocess.run([winget, "search", "--name", q, "-n", "5"], capture_output=True, text=True, creationflags=flags, timeout=20)
        return ((r.stdout or r.stderr or "No results.").strip())[:700]
    if "." in q and " " not in q:
        cmd = [winget, "install", "--id", q, "-e", "--accept-source-agreements", "--accept-package-agreements", "--silent"]
    else:
        cmd = [winget, "install", "--name", q, "--accept-source-agreements", "--accept-package-agreements", "--silent"]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags, timeout=90)
    out = (r.stdout or r.stderr or "").strip()
    low_out = out.lower()
    if r.returncode == 0:
        return f"Installed {q} successfully."
    if r.returncode == -1978335189 or "already installed" in low_out or "no applicable update found" in low_out:
        return f"{q} is already installed and up to date."
    return f"Install output (code {r.returncode}): {out[-350:]}"


def _open_windows_settings_tool(section: str) -> str:
    sec = (section or "home").strip().lower()
    uri = _WIN_SETTINGS_MAP.get(sec, "ms-settings:")
    if os.name == "nt":
        subprocess.Popen(
            ["cmd", "/c", "start", "", uri],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return f"Opened Windows Settings ({sec})."
    return "Windows Settings is only available on Windows."


# ── Pilot Manager (singleton session controller) ─────────────────────────────
class ScreenPilotManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._speak_lock = threading.Lock()
        self._live_session = None
        self._overlay = None
        self._ov_hearing = False
        self._ov_speaking = False
        self._ov_working = False
        self._ov_transcribing = False
        self._ov_done_until = 0.0
        self._ov_task_label = ""
        self._hub = None
        self._speaker = None
        self._owner_user: dict[str, Any] | None = None
        self._stop_ev = threading.Event()
        self._listen_stop = threading.Event()
        self._listen_thread: threading.Thread | None = None
        self._listening = False
        self._speaking = False
        self._wake_name = ""
        self._awake_until = 0.0
        self._listen_mode = "drive"
        self._listen_model = "auto"
        self._running = False
        self._recent_turns: list[str] = []
        self._state: dict[str, Any] = {
            "running": False,
            "run_id": "",
            "mode": "drive",
            "status": "idle",
            "task": "",
            "model": "",
            "steps": [],
            "summary": "",
            "error": "",
            "frame": "",
        }

    def attach(self, hub, speaker=None) -> None:
        self._hub = hub
        if speaker is not None:
            self._speaker = speaker

    def set_speaker(self, speaker) -> None:
        self._speaker = speaker

    def _apply_user_ctx(self, user: dict[str, Any] | None = None) -> None:
        if user is not None:
            self._owner_user = user
        u = self._owner_user
        if u is not None:
            try:
                from . import tools
                tools.set_who(u, remote=False)
            except Exception:
                pass

    def speak_pc(self, text: str) -> None:
        self._apply_user_ctx()
        msg = (text or "").strip()
        if not msg:
            return
        # Serialize speech so two turns never overlap or contend for the TTS API
        with self._speak_lock:
            self._speaking = True
            self._emit(phase="speaking", active=True)
            tmp_path = ""
            t0 = time.perf_counter()
            try:
                audio_bytes, suffix, backend = render_voice_audio(msg, prefer_provider=self._listen_model)
                tts_ms = int(round((time.perf_counter() - t0) * 1000))
                if audio_bytes:
                    log.info("Pilot TTS (%s): %d bytes in %d ms", backend, len(audio_bytes), tts_ms)
                    ffplay = shutil.which("ffplay")
                    if ffplay:
                        fd, tmp_path = tempfile.mkstemp(suffix=suffix or ".wav")
                        with os.fdopen(fd, "wb") as f:
                            f.write(audio_bytes)
                        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                        proc = subprocess.Popen(
                            [ffplay, "-nodisp", "-autoexit", "-loglevel", "quiet", tmp_path],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=flags,
                        )
                        self._speak_proc = proc
                        try:
                            proc.wait(timeout=22)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                        finally:
                            self._speak_proc = None
                    else:
                        b64 = base64.b64encode(audio_bytes).decode("ascii")
                        self._emit(phase="speak", text=msg[:240], audio=b64)
                        time.sleep(max(1.4, min(6.0, len(msg) / 14.0)))
                else:
                    log.warning("Pilot TTS returned empty audio after %d ms for: %s", tts_ms, msg[:80])
            except Exception as exc:
                log.warning("Pilot ffplay speak failed: %s", exc)
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
                self._speaking = False
                self._emit(phase="speaking", active=False)

    def wake_now(self, user: dict[str, Any] | None = None) -> dict[str, Any]:
        self._apply_user_ctx(user)
        self._awake_until = time.monotonic() + 16.0
        self._emit(phase="awake", text="Yes? I am listening.")
        threading.Thread(target=self.speak_pc, args=("Yes? I am listening.",), daemon=True).start()
        return {"ok": True, "awake": True}

    def _run_live_tool(self, name: str, args: dict[str, Any]) -> str:
        """Execute a Windows desktop tool requested by Gemini Live or Multi-API planner."""
        self._apply_user_ctx()
        from . import pilot_skills

        _TOOL_LABELS = {
            "coding_agent": "Coding…",
            "web_research": "Researching…",
            "create_presentation": "Creating slides…",
            "create_spreadsheet": "Creating Excel…",
            "create_document": "Creating document…",
            "read_document": "Reading file…",
            "process_media": "Editing media…",
            "read_screen": "Reading screen…",
            "do_on_screen": "Clicking…",
            "pc_diagnostics": "Checking PC…",
            "run_shell": "Running shell…",
            "schedule_and_notes": "Scheduling…",
            "search_knowledge": "Searching notes…",
            "use_plugin": "Running plugin…",
            "build_blueprint": "Checking blueprint…",
            "snap_window": "Arranging window…",
            "list_windows": "Checking windows…",
            "clipboard": "Clipboard…",
            "install_app": "Installing…",
            "download_file": "Downloading…",
            "upload_file_dialog": "Uploading…",
            "analyze_media": "Watching media…",
        }
        if name in _TOOL_LABELS:
            self._ov_task_label = _TOOL_LABELS[name]
            self._sync_overlay()

        if name == "stop_actions":
            self.stop("Stopped by voice")
            return "All running actions stopped."

        if name == "web_research":
            return pilot_skills.web_research(
                query=str(args.get("query") or ""),
                url=str(args.get("url") or ""),
            )

        if name == "clipboard":
            act = str(args.get("action") or "read").strip().lower()
            if act != "read" and safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return pilot_skills.clipboard_tool(act, str(args.get("text") or ""))

        if name == "list_windows":
            return pilot_skills.list_windows_tool()

        if name == "snap_window":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return pilot_skills.snap_window_tool(
                title=str(args.get("title") or ""),
                layout=str(args.get("layout") or "left"),
            )

        if name == "read_document":
            return pilot_skills.read_document_tool(str(args.get("path") or ""))

        if name == "create_spreadsheet":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return pilot_skills.create_spreadsheet_tool(
                title=str(args.get("title") or "Spreadsheet"),
                headers=list(args.get("headers") or []),
                rows=list(args.get("rows") or []),
                sheet_name=str(args.get("sheet_name") or "Sheet1"),
                folder=str(args.get("folder") or ""),
                open_file=bool(args.get("open_file", True)),
            )

        if name == "create_presentation":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return pilot_skills.create_presentation_tool(
                title=str(args.get("title") or "Presentation"),
                slides=list(args.get("slides") or []),
                theme=str(args.get("theme") or "dark"),
                folder=str(args.get("folder") or ""),
                open_file=bool(args.get("open_file", True)),
            )

        if name == "process_media":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return pilot_skills.process_media_tool(
                action=str(args.get("action") or ""),
                path=str(args.get("path") or ""),
                output_name=str(args.get("output_name") or ""),
                params=args.get("params") if isinstance(args.get("params"), dict) else {},
                open_file=bool(args.get("open_file", True)),
            )

        if name == "schedule_and_notes":
            act = str(args.get("action") or "list").strip().lower()
            if act != "list" and safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return pilot_skills.schedule_and_notes_tool(
                action=act,
                text=str(args.get("text") or ""),
                when=str(args.get("when") or ""),
                repeat=str(args.get("repeat") or "none"),
            )

        if name == "search_knowledge":
            return pilot_skills.search_knowledge_tool(str(args.get("query") or ""))

        if name == "use_plugin":
            return pilot_skills.use_plugin_tool(
                plugin=str(args.get("plugin") or ""),
                action=str(args.get("action") or "list"),
                params=args.get("params_json") or args.get("params") or "{}",
            )

        if name == "build_blueprint":
            return pilot_skills.build_x_lookup_tool(
                query=str(args.get("query") or ""),
                topic=str(args.get("topic") or ""),
                language=str(args.get("language") or ""),
                category=str(args.get("category") or ""),
                mode=str(args.get("mode") or "blueprint"),
            )

        if name == "pc_diagnostics":
            return pilot_skills.pc_diagnostics_tool()

        if name == "read_screen":
            question = str(args.get("question") or "Describe what is currently on the screen.").strip()
            mon_req = int(args.get("monitor") or 0)
            mons = list_monitors()
            models = pick_vision_models(self._listen_model)
            if not models:
                return "No vision API model configured."
            images_b64: list[str] = []
            desc_lines: list[str] = []
            if mon_req > 0 and mon_req <= len(mons):
                fr = capture_screen(max_width=1280, quality=74, monitor=mon_req)
                m_info = mons[mon_req - 1]
                images_b64.append(fr.jpeg_b64)
                desc_lines.append(f"Image 1 = Monitor {mon_req} ({m_info['position']}, {m_info['width']}x{m_info['height']})")
            elif len(mons) > 1:
                for m_info in mons[:6]:
                    fr = capture_screen(max_width=1024, quality=70, monitor=m_info["index"])
                    images_b64.append(fr.jpeg_b64)
                    desc_lines.append(
                        f"Image {len(images_b64)} = Monitor {m_info['index']} ({m_info['position']}, {m_info['width']}x{m_info['height']})"
                    )
            else:
                fr = capture_screen(max_width=1280, quality=74, monitor=1)
                images_b64.append(fr.jpeg_b64)
                desc_lines.append(f"Image 1 = Monitor 1 ({fr.orig_width}x{fr.orig_height})")

            prompt = (
                f"Connected monitors ({len(mons)} total):\n"
                + "\n".join(desc_lines)
                + f"\n\nLook carefully at the attached screenshot(s) and answer concisely in plain text (2-4 sentences): {question}"
            )
            msgs = [{"role": "user", "content": prompt, "images": images_b64}]
            for model in models:
                if not providers.is_api_model(model):
                    continue
                try:
                    res = providers.chat(model, msgs, tools=[], temperature=0.1, timeout=24)
                    txt = (getattr(getattr(res, "message", None), "content", "") or "").strip()
                    if txt:
                        return txt[:650]
                except Exception as exc:
                    log.warning("Live read_screen %s failed: %s", model, exc)
            return "Could not read the screen right now."

        if name == "open_url":
            url = str(args.get("url") or "").strip()
            if not url.startswith(("http://", "https://")):
                url = "https://" + url.lstrip("/")
            cmd = PilotCommand("open_url", {"url": url}, url)
            gate, reason = evaluate_safety(cmd, self._listen_mode)
            if gate != "allow":
                return f"Blocked by safety gate: {reason}"
            _execute_os_command(cmd, None)
            return f"Opened {url} in browser."

        if name == "open_app":
            app = str(args.get("app") or "").strip()
            if not app:
                return "No app name provided."
            cmd = PilotCommand("open_app", {"app": app}, app)
            gate, reason = evaluate_safety(cmd, self._listen_mode)
            if gate != "allow":
                return f"Blocked by safety gate: {reason}"
            _execute_os_command(cmd, None)
            return f"Opened {app}."

        if name == "close_app":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            app = str(args.get("app") or "current").strip()
            return _close_windows_app(app)

        if name == "focus_window":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            title = str(args.get("title") or "").strip()
            action = str(args.get("action") or "focus").strip()
            return _focus_windows_window(title, action)

        if name == "system_control":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            action = str(args.get("action") or "").strip()
            return _run_system_control(action)

        if name == "run_shell":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            command = str(args.get("command") or "").strip()
            return _run_safe_shell(command)

        if name == "manage_file":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return _manage_file_tool(
                str(args.get("action") or ""),
                str(args.get("path") or ""),
                str(args.get("content") or ""),
            )

        if name == "download_file":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return _download_file_tool(
                str(args.get("url") or ""),
                str(args.get("filename") or ""),
                str(args.get("folder") or ""),
            )

        if name == "upload_file_dialog":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return _upload_file_to_dialog(str(args.get("path") or ""))

        if name == "coding_agent":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            from .pilot_coder import run_coding_agent
            return run_coding_agent(
                goal=str(args.get("goal") or ""),
                folder=str(args.get("folder") or ""),
                model=self._listen_model,
                open_preview=bool(args.get("open_preview", True)),
                emit=self._emit,
                stop_ev=self._stop_ev,
            )

        if name == "install_app":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return _install_app_tool(str(args.get("query") or ""), bool(args.get("install", False)))

        if name == "open_settings":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            return _open_windows_settings_tool(str(args.get("section") or "home"))

        if name == "create_document":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            title = str(args.get("title") or "Document").strip()
            content = str(args.get("content") or "").strip()
            fmt = str(args.get("format") or "pdf").strip()
            return _create_desktop_document(title, content, fmt)

        if name == "analyze_media":
            path = str(args.get("path") or "").strip()
            question = str(args.get("question") or "").strip()
            return _analyze_local_media(path, question)

        if name == "play_youtube":
            if safety.halted():
                return "Blocked by safety gate: Emergency Stop is active"
            query = str(args.get("query") or "").strip()
            return _play_youtube_query(query)

        if name == "type_text":
            txt = str(args.get("text") or "")
            press_enter = bool(args.get("press_enter", False))
            cmd = PilotCommand("type", {"text": txt}, txt)
            gate, reason = evaluate_safety(cmd, self._listen_mode)
            if gate != "allow":
                return f"Blocked by safety gate: {reason}"
            if _foreground_is_elevated():
                return (
                    "Windows blocked typing because the active window is running as Administrator. "
                    "Use a normal PowerShell window or run FULATO as Administrator."
                )
            _execute_os_command(cmd, None)
            if press_enter:
                _execute_os_command(PilotCommand("press", {"keys": "enter"}, "enter"), None)
                return f"Typed '{txt[:40]}' and pressed Enter."
            return f"Typed {len(txt)} characters."

        if name == "press_key":
            keys = str(args.get("keys") or "").strip().lower()
            cmd = PilotCommand("press", {"keys": keys}, keys)
            gate, reason = evaluate_safety(cmd, self._listen_mode)
            if gate != "allow":
                return f"Blocked by safety gate: {reason}"
            _execute_os_command(cmd, None)
            return f"Pressed {keys}."

        if name == "scroll_screen":
            direction = str(args.get("direction") or "down").strip().lower()
            dy = 450 if direction == "up" else -450
            cmd = PilotCommand("scroll", {"dy": dy}, direction)
            gate, reason = evaluate_safety(cmd, self._listen_mode)
            if gate != "allow":
                return f"Blocked by safety gate: {reason}"
            _execute_os_command(cmd, None)
            return f"Scrolled {direction}."

        if name == "do_on_screen":
            task = str(args.get("task") or "").strip()
            mon_req = int(args.get("monitor") or 0)
            if not task:
                return "No task specified."
            models = _pick_grounding_models(self._listen_model)
            if not models:
                return "No vision API model configured."

            history: list[str] = []
            summary = ""
            for turn in range(1, 13):
                if self._stop_ev.is_set() or safety.halted():
                    return "Stopped by safety gate."
                frame = capture_screen(max_width=1280, quality=76, monitor=mon_req)
                raw_reply, used_model = _call_gui_grounder(models, task, frame, history)
                cmds = parse_commands(raw_reply)
                log.info("Pilot GUI turn %d (mon=%d, %s): %s", turn, mon_req, used_model, [c.raw for c in cmds])
                if not cmds:
                    summary = raw_reply[:240]
                    break
                finished = False
                for cmd in cmds:
                    if cmd.op == "done":
                        summary = str(cmd.args.get("text") or "Done")
                        finished = True
                        break
                    if cmd.op == "say":
                        continue
                    gate, reason = evaluate_safety(cmd, self._listen_mode)
                    if gate == "allow" and self._listen_mode == "drive":
                        note = _execute_gui_norm_command(cmd, frame)
                        history.append(f"Turn {turn}: {cmd.op} -> {note}")
                        self._emit(
                            phase="step",
                            step={
                                "index": len(history),
                                "op": cmd.op,
                                "label": _describe_cmd(cmd),
                                "gate": gate,
                                "nx": round(float(cmd.args.get("x", 500)) / 1000.0, 3) if "x" in cmd.args else 0.5,
                                "ny": round(float(cmd.args.get("y", 500)) / 1000.0, 3) if "y" in cmd.args else 0.5,
                            },
                        )
                    elif gate in ("block", "confirm"):
                        return f"Paused by safety gate ({reason})."
                if finished:
                    break
                time.sleep(0.35)
            return summary or ("; ".join(history[-3:]) if history else "Completed screen action.")

        return f"Unknown tool: {name}"

    def _overlay_status_mood(self) -> tuple[str, str]:
        if self._ov_speaking:
            return "Speaking…", "dance"
        if self._ov_working:
            return self._ov_task_label or "Working…", "dance"
        if self._ov_transcribing:
            return "Thinking…", "think"
        if self._ov_hearing:
            return "Hearing…", "think"
        if time.monotonic() < self._ov_done_until:
            return "Done", "glad"
        if self._wake_name:
            return f'Say "{self._wake_name}"', "calm"
        return "Listening", "calm"

    def _sync_overlay(self, level: float | None = None) -> None:
        ov = self._overlay
        if ov is None or not ov.active:
            return
        status, mood = self._overlay_status_mood()
        ov.update(status=status, mood=mood, level=level)

    def _on_overlay_close(self) -> None:
        self.set_listening(False)
        if self._hub:
            try:
                self._hub.emit("pilot", to="admin", phase="listen_state", listening=False, closed=True, overlay=False)
            except Exception:
                pass

    def set_listening(self, on: bool, wake_name: str = "", mode: str = "drive", model: str = "auto", user: dict[str, Any] | None = None) -> dict[str, Any]:
        self._apply_user_ctx(user)
        if not on:
            self._listen_stop.set()
            live = self._live_session
            self._live_session = None
            if live is not None:
                live.stop()
            ov = self._overlay
            self._overlay = None
            if ov is not None:
                ov.stop()
            with self._lock:
                self._listening = False
                self._ov_hearing = False
                self._ov_speaking = False
                self._ov_working = False
                self._ov_transcribing = False
            self._emit(phase="listen_state", listening=False, overlay=False)
            return {"ok": True, "listening": False, "overlay": False}

        # Require at least one enabled AI API key for this account before starting overlay/mic
        if not _has_configured_api_key():
            return {
                "ok": False,
                "needs_api_key": True,
                "listening": False,
                "overlay": False,
                "error": "Connect an AI API key in Settings → API Keys to activate FULATO Pilot.",
            }

        # Turning Pilot ON explicitly from Admin on this PC clears any stale Emergency Stop flag
        if safety.halted():
            safety.halt(False)

        with self._lock:
            self._wake_name = (wake_name or "").strip()[:32]
            self._listen_mode = mode if mode in VALID_MODES else "drive"
            self._listen_model = (model or "auto").strip()

        # Start single always-on-top native Windows WPF floating Flower overlay
        init_status = f'Say "{self._wake_name}"' if self._wake_name else "Listening"
        ov = self._overlay
        if ov is None or not ov.active:
            try:
                from .pilot_overlay import DesktopPilotOverlay
                ov = DesktopPilotOverlay()
                started = ov.start(
                    status=init_status,
                    on_close=self._on_overlay_close,
                    on_stop=lambda: self.stop("Stopped by click"),
                )
                self._overlay = ov if started else None
            except Exception as exc:
                log.warning("Could not launch native Pilot overlay: %s", exc)
                self._overlay = None
        else:
            self._sync_overlay()
        overlay_on = bool(self._overlay and self._overlay.active)

        with self._lock:
            # Use real-time Gemini Live WebSocket when Auto (with Gemini key) or a Gemini model is selected
            req_low = self._listen_model.lower()
            wants_gemini_live = (req_low in ("", "auto")) or ("gemini" in req_low)
            gem = _get_gemini_provider() if wants_gemini_live else None

            if gem and gem.get("api_key"):
                # Stop legacy mic loop if it was running for another provider
                self._listen_stop.set()
                if self._live_session is not None and self._live_session.alive:
                    self._live_session.set_wake_name(self._wake_name)
                    self._sync_overlay()
                    return {
                        "ok": True,
                        "listening": True,
                        "wake_name": self._wake_name,
                        "engine": "gemini-live",
                        "overlay": overlay_on,
                    }
                from .gemini_live_pilot import GeminiLiveSession
                live = GeminiLiveSession(
                    api_key=gem["api_key"],
                    wake_name=self._wake_name,
                    emit=self._emit,
                    tool_runner=self._run_live_tool,
                )
                self._live_session = live
                self._listening = True
                live.start()
                return {
                    "ok": True,
                    "listening": True,
                    "wake_name": self._wake_name,
                    "engine": "gemini-live",
                    "overlay": overlay_on,
                }

            # Otherwise stop Gemini Live (if running) and use the universal multi-API loop (works with ALL 16 Free/Paid APIs)
            old_live = self._live_session
            self._live_session = None
            if old_live is not None:
                old_live.stop()

            if self._listening and self._listen_thread and self._listen_thread.is_alive():
                return {
                    "ok": True,
                    "listening": True,
                    "wake_name": self._wake_name,
                    "engine": "multi-api",
                    "overlay": overlay_on,
                }
            self._listen_stop = threading.Event()
            self._listening = True
            self._listen_thread = threading.Thread(target=self._mic_vad_loop, daemon=True, name="pilot-mic")
            self._listen_thread.start()
        self._emit(phase="listen_state", listening=True, wake_name=self._wake_name, model=self._listen_model, overlay=overlay_on)
        return {
            "ok": True,
            "listening": True,
            "wake_name": self._wake_name,
            "engine": "multi-api",
            "overlay": overlay_on,
        }

    def _mic_vad_loop(self) -> None:
        self._apply_user_ctx()
        try:
            import sounddevice as sd
        except Exception as exc:
            log.warning("sounddevice unavailable for Pilot mic: %s", exc)
            self._emit(phase="error", error="Microphone library unavailable.")
            with self._lock:
                self._listening = False
            return

        sr = 16000
        block_ms = 80
        block_len = int(sr * block_ms / 1000)
        noise_floor = 0.0025
        recording = False
        buf: list[np.ndarray] = []
        speech_start = 0.0
        last_loud = 0.0
        last_level_emit = 0.0

        try:
            with sd.InputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block_len) as stream:
                while not self._listen_stop.is_set():
                    data, _ = stream.read(block_len)
                    if self._listen_stop.is_set():
                        break
                    chunk = data[:, 0].copy()
                    rms = float(np.sqrt(np.mean(chunk * chunk)))
                    now = time.monotonic()

                    busy = self._speaking or self._running
                    if not recording and not busy:
                        noise_floor = noise_floor * 0.94 + min(rms, 0.02) * 0.06

                    thresh = max(0.012, noise_floor * 4.2)
                    level = 0.0 if busy else min(1.0, rms / max(thresh * 2.2, 0.025))

                    if now - last_level_emit >= 0.09:
                        last_level_emit = now
                        self._emit(phase="level", level=round(level, 3), hearing=recording)

                    if not busy and rms > thresh:
                        last_loud = now
                        if not recording:
                            recording = True
                            speech_start = now
                            buf = [chunk]
                            self._emit(phase="hearing", hearing=True)
                        else:
                            buf.append(chunk)
                    elif recording:
                        buf.append(chunk)
                        silent_s = now - last_loud
                        total_s = now - speech_start
                        if silent_s >= 0.55 or total_s >= 9.0 or busy:
                            recording = False
                            self._emit(phase="hearing", hearing=False)
                            if total_s >= 0.40 and not busy:
                                audio = np.concatenate(buf)
                                peak = float(np.sqrt(np.mean(audio * audio)))
                                buf = []
                                if peak >= max(0.010, noise_floor * 2.8):
                                    self._process_voice_clip(audio, sr)
                            else:
                                buf = []
        except Exception as exc:
            log.exception("Pilot mic loop failed")
            self._emit(phase="error", error=f"Microphone error: {str(exc)[:140]}")
        finally:
            with self._lock:
                self._listening = False
            self._emit(phase="listen_state", listening=False)

    def _process_voice_clip(self, audio: np.ndarray, sr: int) -> None:
        t_start = time.perf_counter()
        wav_bytes = _pcm_to_wav_bytes(audio, sr)
        now_awake = time.monotonic() < self._awake_until
        wake = self._wake_name

        # Fast path: single 1-call Gemini Audio + Screenshot (~1.5s) ONLY when Auto or Gemini is selected
        req_low = (self._listen_model or "auto").lower()
        use_gemini_1call = (req_low in ("", "auto") or "gemini" in req_low) and (_get_gemini_provider() is not None)
        if use_gemini_1call:
            self._emit(phase="transcribing", active=True)
            try:
                frame = capture_screen(max_width=768, quality=60)
                raw_reply, inf_ms, used_model = call_gemini_audio_vision_one_shot(
                    wav_bytes, frame, wake_name=wake, awake=(not wake or now_awake)
                )
            finally:
                self._emit(phase="transcribing", active=False)

            up = (raw_reply or "").strip().upper()
            if not up or "[SILENCE]" in up or "[IGNORE]" in up:
                return
            if "[STOP]" in up:
                self.stop("Stopped")
                threading.Thread(target=self.speak_pc, args=("Stopped.",), daemon=True).start()
                return

            if now_awake:
                self._awake_until = 0.0

            cmds = parse_commands(raw_reply)
            if not cmds:
                # Model answered in plain text directly — speak it right away
                summary = raw_reply.strip()[:260]
                log.info("Pilot 1-call reply (%s, %d ms, %d chars)", used_model, inf_ms, len(summary))
                self._emit(phase="done", run_id=uuid.uuid4().hex[:10], summary=summary)
                threading.Thread(target=self.speak_pc, args=(summary,), daemon=True).start()
                return

            log.info(
                "Pilot 1-call plan (%s, obs=%dms, api=%dms, total=%dms): %d cmd(s)",
                used_model,
                frame.capture_ms,
                inf_ms,
                int(round((time.perf_counter() - t_start) * 1000)),
                len(cmds),
            )
            self._execute_one_shot_commands(cmds, frame, used_model, inf_ms)
            return

        # Fallback path for non-Gemini API providers (OpenAI / Groq / Claude)
        self._emit(phase="transcribing", active=True)
        try:
            text = transcribe_audio_via_api(wav_bytes).strip()
        finally:
            self._emit(phase="transcribing", active=False)

        if not text or len(text) < 2:
            return

        log.info("Pilot heard utterance (%d chars)", len(text))
        self._emit(phase="heard", text=text)

        if text.lower().strip(" .!?") in _STOP_WORDS:
            self.stop("Stopped")
            threading.Thread(target=self.speak_pc, args=("Stopped.",), daemon=True).start()
            return

        cmd = text
        if wake and not now_awake:
            matched, rest = match_wake_command(text, wake)
            if not matched:
                return
            if not rest:
                self.wake_now()
                return
            cmd = rest
        elif now_awake:
            self._awake_until = 0.0

        log.info("Pilot starting task (%s, %d chars)", self._listen_mode, len(cmd))
        res = self.start(task=cmd, mode=self._listen_mode, model=self._listen_model, max_turns=12)
        if not res.get("ok"):
            err = res.get("error") or "Could not start Pilot."
            self._emit(phase="error", error=err)
            threading.Thread(target=self.speak_pc, args=(err,), daemon=True).start()

    def _execute_one_shot_commands(
        self,
        cmds: list[PilotCommand],
        frame: ScreenFrame,
        used_model: str,
        inf_ms: int,
    ) -> None:
        run_id = uuid.uuid4().hex[:10]
        mode = self._listen_mode
        with self._lock:
            self._running = True
            self._stop_ev = threading.Event()
            self._state = {
                "running": True,
                "run_id": run_id,
                "mode": mode,
                "status": "acting",
                "task": "Voice request",
                "model": used_model,
                "steps": [],
                "summary": "",
                "error": "",
                "frame": "",
            }
        self._emit(phase="start", run_id=run_id, mode=mode, model=used_model, task="Voice request")

        final_summary = ""
        has_done = any(c.op == "done" for c in cmds)
        spoken_any = False
        try:
            for idx, cmd in enumerate(cmds, 1):
                if self._stop_ev.is_set():
                    return
                gate, reason = evaluate_safety(cmd, mode)
                nx, ny = (0.5, 0.5)
                if "x" in cmd.args and "y" in cmd.args:
                    nx, ny = frame.to_norm_xy(cmd.args["x"], cmd.args["y"])
                disp_ms = 0
                if gate == "allow" and mode == "drive" and cmd.op == "tool":
                    t_res = self._run_live_tool(str(cmd.args.get("name") or ""), cmd.args.get("args") or {})
                    final_summary = str(t_res or "Done.")[:260]
                elif gate == "allow" and mode == "drive" and cmd.op not in ("say", "done"):
                    disp_ms = _execute_os_command(cmd, frame)

                label = _describe_cmd(cmd)
                self._record_step({
                    "index": idx,
                    "op": cmd.op,
                    "label": label,
                    "gate": gate,
                    "reason": reason,
                    "nx": nx,
                    "ny": ny,
                    "instant": False,
                    "obs_ms": frame.capture_ms,
                    "inf_ms": inf_ms,
                    "disp_ms": disp_ms,
                })

                # Only speak `say` if this batch doesn't already end with `done` (prevents double-speaking!)
                if cmd.op == "say" and label and not has_done:
                    spoken_any = True
                    threading.Thread(target=self.speak_pc, args=(label,), daemon=True).start()
                elif cmd.op == "done":
                    final_summary = str(cmd.args.get("text") or "Done.")
                    break
                elif gate in ("block", "confirm"):
                    final_summary = f"Paused by Safety Gate ({reason}): {label}"
                    break
        finally:
            if not final_summary:
                final_summary = "Done."
            with self._lock:
                self._running = False
                self._state["running"] = False
                self._state["status"] = "done"
                self._state["summary"] = final_summary
            self._emit(phase="done", run_id=run_id, summary=final_summary)
            if final_summary and not spoken_any:
                threading.Thread(target=self.speak_pc, args=(final_summary,), daemon=True).start()

    def _emit(self, **payload) -> None:
        phase = payload.get("phase")
        ov = self._overlay
        if ov is not None and ov.active:
            if phase == "level":
                self._ov_hearing = bool(payload.get("hearing"))
                self._sync_overlay(level=float(payload.get("level") or 0.0))
            elif phase == "hearing":
                self._ov_hearing = bool(payload.get("hearing"))
                self._sync_overlay()
            elif phase == "transcribing":
                self._ov_transcribing = bool(payload.get("active"))
                self._sync_overlay()
            elif phase == "speaking":
                self._ov_speaking = bool(payload.get("active"))
                self._sync_overlay()
            elif phase == "start":
                self._ov_working = True
                self._sync_overlay()
            elif phase == "step":
                self._ov_working = True
                step = payload.get("step") or {}
                nx, ny = step.get("nx"), step.get("ny")
                if isinstance(nx, (int, float)) and isinstance(ny, (int, float)) and (nx != 0.5 or ny != 0.5):
                    ov.glide_to(float(nx), float(ny))
                self._sync_overlay()
            elif phase == "done":
                self._ov_working = False
                self._ov_task_label = ""
                self._ov_done_until = time.monotonic() + 1.6
                self._sync_overlay()
                ov.reset_pos()
            elif phase == "stopped":
                self._ov_working = False
                self._ov_task_label = ""
                self._ov_speaking = False
                self._ov_done_until = 0.0
                self._sync_overlay()
                ov.reset_pos()
            elif phase == "listen_state":
                self._sync_overlay()

        if self._hub:
            try:
                self._hub.emit("pilot", to="admin", **payload)
            except Exception:
                pass

    def status(self) -> dict[str, Any]:
        with self._lock:
            snap = dict(self._state)
            snap["steps"] = list(self._state.get("steps") or [])
        snap["halted"] = safety.halted()
        snap["overlay"] = bool(self._overlay and self._overlay.active)
        snap["recommended_model"] = pick_vision_model("")
        return snap

    def stop(self, reason: str = "Stopped by user") -> dict[str, Any]:
        self._stop_ev.set()
        proc = getattr(self, "_speak_proc", None)
        if proc is not None:
            try:
                proc.kill()
            except Exception:
                pass
        with self._lock:
            self._running = False
            self._state["running"] = False
            self._state["status"] = "stopped"
            self._state["summary"] = reason
            rid = self._state.get("run_id", "")
        self._emit(phase="stopped", run_id=rid, summary=reason)
        return {"ok": True, "stopped": True, "reason": reason}

    def start(self, task: str, mode: str = "drive", model: str = "", max_turns: int = 12, user: dict[str, Any] | None = None) -> dict[str, Any]:
        self._apply_user_ctx(user)
        task = (task or "").strip()
        if not task:
            return {"ok": False, "error": "Please enter a task for Screen Pilot."}
        mode = mode if mode in VALID_MODES else "drive"
        # Allow Pilot to always answer questions & read the screen in any language even if
        # Emergency Stop is active; evaluate_safety() still blocks physical clicks/keys/apps.

        candidates = pick_vision_models(model)
        if not candidates and not try_instant_command(task):
            return {
                "ok": False,
                "error": "No AI API key configured. Add an API key (e.g. Google Gemini) in Settings → API Keys to use Screen Pilot.",
            }
        chosen_model = candidates[0] if candidates else "instant"

        with self._lock:
            if self._running:
                self._stop_ev.set()
            run_id = uuid.uuid4().hex[:10]
            self._stop_ev = threading.Event()
            self._running = True
            self._state = {
                "running": True,
                "run_id": run_id,
                "mode": mode,
                "status": "thinking",
                "task": task,
                "model": chosen_model,
                "steps": [],
                "summary": "",
                "error": "",
                "frame": "",
            }

        t = threading.Thread(
            target=self._run_loop,
            args=(run_id, task, mode, candidates, max(1, min(12, int(max_turns))), self._stop_ev),
            daemon=True,
        )
        t.start()
        return {"ok": True, "run_id": run_id, "mode": mode, "model": chosen_model}

    def _record_step(self, step: dict[str, Any]) -> None:
        with self._lock:
            self._state["steps"].append(step)
            self._state["status"] = "acting"
        self._emit(phase="step", run_id=self._state["run_id"], step=step)

    def _run_loop(
        self,
        run_id: str,
        task: str,
        mode: str,
        models: list[str],
        max_turns: int,
        stop_ev: threading.Event,
    ) -> None:
        self._apply_user_ctx()
        esc_stop = threading.Event()
        model = models[0] if models else "instant"
        if mode == "drive":
            threading.Thread(
                target=_watch_esc_twice,
                args=(esc_stop, lambda why: self.stop(why)),
                daemon=True,
            ).start()

        try:
            self._emit(phase="start", run_id=run_id, mode=mode, model=model, task=task)

            # 1. Check ~1 ms instant command fast path
            instant_cmds = try_instant_command(task)
            if instant_cmds:
                frame = capture_screen(max_width=1280)
                frame_url = f"data:image/jpeg;base64,{frame.jpeg_b64}"
                with self._lock:
                    self._state["frame"] = frame_url
                self._emit(phase="frame", run_id=run_id, frame=frame_url, width=frame.width, height=frame.height)
                for idx, cmd in enumerate(instant_cmds, 1):
                    if stop_ev.is_set():
                        return
                    gate, reason = evaluate_safety(cmd, mode)
                    disp_ms = 0
                    if gate == "allow" and mode == "drive":
                        disp_ms = _execute_os_command(cmd, frame)
                    self._record_step({
                        "index": idx,
                        "op": cmd.op,
                        "label": _describe_cmd(cmd),
                        "gate": gate,
                        "reason": reason,
                        "nx": 0.5,
                        "ny": 0.5,
                        "instant": True,
                        "obs_ms": frame.capture_ms,
                        "inf_ms": 0,
                        "disp_ms": disp_ms,
                    })
                summary = f"Instant command ({mode}): {_describe_cmd(instant_cmds[0])}"
                with self._lock:
                    self._running = False
                    self._state["running"] = False
                    self._state["status"] = "done"
                    self._state["summary"] = summary
                self._emit(phase="done", run_id=run_id, summary=summary)
                return

            # 2. Vision planner loop
            prev_hash = ""
            history: list[str] = []
            step_idx = 0
            final_summary = ""

            for turn in range(1, max_turns + 1):
                if stop_ev.is_set():
                    return

                frame = capture_screen(max_width=1280, prev_hash=prev_hash)
                prev_hash = frame.frame_hash
                frame_url = f"data:image/jpeg;base64,{frame.jpeg_b64}"
                with self._lock:
                    self._state["frame"] = frame_url
                    self._state["status"] = "thinking"
                self._emit(
                    phase="frame",
                    run_id=run_id,
                    turn=turn,
                    frame=frame_url,
                    width=frame.width,
                    height=frame.height,
                    changed=frame.changed,
                    obs_ms=frame.capture_ms,
                )

                raw_reply, inf_ms, used_model = _call_vision_planner(models, task, frame, history)
                with self._lock:
                    self._state["model"] = used_model
                if stop_ev.is_set():
                    return

                cmds = parse_commands(raw_reply)
                if not cmds:
                    final_summary = raw_reply.strip()[:280] or "No actionable steps returned."
                    break

                finished = False
                for cmd in cmds:
                    if stop_ev.is_set():
                        return
                    step_idx += 1
                    gate, reason = evaluate_safety(cmd, mode)
                    nx, ny = (0.5, 0.5)
                    if "x" in cmd.args and "y" in cmd.args:
                        nx, ny = frame.to_norm_xy(cmd.args["x"], cmd.args["y"])

                    disp_ms = 0
                    tool_obs = ""
                    if gate == "allow" and mode == "drive" and cmd.op == "tool":
                        t0_tool = time.perf_counter()
                        tool_obs = self._run_live_tool(str(cmd.args.get("name") or ""), cmd.args.get("args") or {})
                        disp_ms = int(round((time.perf_counter() - t0_tool) * 1000))
                    elif gate == "allow" and mode == "drive" and cmd.op not in ("say", "done"):
                        disp_ms = _execute_os_command(cmd, frame)
                    elif mode in ("dry-run", "guide") and cmd.op in ("move", "click", "double_click", "right_click"):
                        # Brief visual pause so the animated Flower glides cleanly to each target
                        stop_ev.wait(0.45)

                    label = _describe_cmd(cmd)
                    obs_note = f" -> {str(tool_obs)[:400]}" if tool_obs else ""
                    history.append(f"{cmd.op}: {label} [{gate}]{obs_note}")
                    self._record_step({
                        "index": step_idx,
                        "op": cmd.op,
                        "label": label,
                        "gate": gate,
                        "reason": reason,
                        "nx": nx,
                        "ny": ny,
                        "instant": False,
                        "obs_ms": frame.capture_ms,
                        "inf_ms": inf_ms,
                        "disp_ms": disp_ms,
                    })

                    if cmd.op == "say" and label:
                        threading.Thread(target=self.speak_pc, args=(label,), daemon=True).start()

                    if cmd.op == "done":
                        final_summary = str(cmd.args.get("text") or "Completed.")
                        finished = True
                        break
                    if gate in ("block", "confirm"):
                        final_summary = f"Paused by Safety Gate ({reason}): {label}"
                        finished = True
                        break

                if finished or mode in ("dry-run", "guide"):
                    break

            if not final_summary:
                final_summary = f"Completed {step_idx} step(s) in {mode} mode."

            with self._lock:
                self._running = False
                self._state["running"] = False
                self._state["status"] = "done"
                self._state["summary"] = final_summary
            self._emit(phase="done", run_id=run_id, summary=final_summary)
            if final_summary:
                threading.Thread(target=self.speak_pc, args=(final_summary,), daemon=True).start()

        except Exception as exc:
            log.exception("Screen Pilot error")
            msg = str(exc)[:240]
            with self._lock:
                self._running = False
                self._state["running"] = False
                self._state["status"] = "error"
                self._state["error"] = msg
            self._emit(phase="error", run_id=run_id, error=msg)
        finally:
            esc_stop.set()


pilot = ScreenPilotManager()
