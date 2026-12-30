"""Hands: things the assistant can do on the PC. Each function is offered to the AI model as a tool,
so the docstrings matter: the model reads them to decide what to call."""
from __future__ import annotations

import ctypes
import datetime as dt
import io
import json
import re
import logging
import os
import shutil
import subprocess
import time
import threading
import contextvars
import urllib.parse
import webbrowser
from pathlib import Path

from .config import DATA

log = logging.getLogger("assistant.hands")
HOME = Path.home()
MEMORY_FILE = DATA / "memory.json"
_vision = {"client": None, "model": None}

APP_ALIASES = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe", "paint": "mspaint.exe",
    "cmd": "cmd.exe", "command prompt": "cmd.exe", "powershell": "powershell.exe", "terminal": "wt.exe",
    "file explorer": "explorer.exe", "explorer": "explorer.exe", "files": "explorer.exe",
    "settings": "ms-settings:", "task manager": "taskmgr.exe", "control panel": "control.exe",
    "camera": "microsoft.windows.camera:", "microsoft store": "ms-windows-store:", "store": "ms-windows-store:",
    "snipping tool": "snippingtool.exe", "clock": "ms-clock:", "alarm": "ms-clock:",
}
FOLDERS = {
    "desktop": HOME / "Desktop", "downloads": HOME / "Downloads", "documents": HOME / "Documents",
    "pictures": HOME / "Pictures", "music": HOME / "Music", "videos": HOME / "Videos", "home": HOME,
}
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".aac", ".wma", ".opus"}
_shortcuts: list[tuple[str, Path]] = []


def _start_menu() -> list[tuple[str, Path]]:
    if not _shortcuts:
        menus = [Path(os.environ.get("ProgramData", "C:/ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
                 Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
        ext = (".lnk", ".url", ".appref-ms")
        for r in menus:  # Start-menu folders: all levels, skipping any folder that cannot be read
            for d, _dirs, files in os.walk(r, onerror=lambda e: None):
                _shortcuts.extend((Path(f).stem.lower(), Path(d) / f) for f in files if f.lower().endswith(ext))
        for r in (HOME / "Desktop", Path("C:/Users/Public/Desktop")):  # desktops: shortcuts on the top level only
            try:
                _shortcuts.extend((p.stem.lower(), p) for p in r.iterdir() if p.suffix.lower() in ext)
            except OSError:
                pass
    return _shortcuts


_start_apps: list[tuple[str, str]] = []
_start_names: list[str] = []  # the same apps with their real names, for the Apps list


def _store_apps() -> list[tuple[str, str]]:
    """Every app in the Start menu, Microsoft Store apps (WhatsApp, Spotify...) included: (name, AppID)."""
    if not _start_apps:
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "Get-StartApps | ForEach-Object { $_.Name + '|' + $_.AppID }"],
                                 capture_output=True, text=True, timeout=20, creationflags=0x08000000).stdout
            for n, _, a in (l.partition("|") for l in out.splitlines()):
                if a.strip() and n.strip():
                    _start_apps.append((n.strip().lower(), a.strip()))
                    _start_names.append(n.strip())
        except Exception:
            log.exception("Get-StartApps failed")
    return _start_apps


_NOT_APPS = re.compile(r"(?i)(uninstall|readme|read me|release notes|help|documentation|manual|license|eula|"
                       r"changelog|what's new|website|support|faq|getting started)")


def installed_apps() -> list[str]:
    """Every app on the PC's Start menu (desktop and Store apps), A to Z, without uninstallers and help files."""
    _store_apps()
    seen, out = set(), []
    for n in _start_names:
        k = n.casefold()
        if k not in seen and not _NOT_APPS.search(n) and not n.lower().startswith(("http", "www.")):
            seen.add(k)
            out.append(n)
    return sorted(out, key=str.casefold)


def _best(query: str, names: list[str], cutoff: int = 70):
    from rapidfuzz import fuzz, process
    hit = process.extractOne(query.lower(), names, scorer=fuzz.WRatio)
    return hit if hit and hit[1] >= cutoff else None


# ── apps, windows, folders, files ───────────────────────────────────────────
def open_app(name: str) -> str:
    """Open an application on the PC.

    Args:
        name: The app's name in English, for example "notepad", "chrome", "vs code", "spotify", "settings".
    """
    n = name.lower().strip()
    if n in APP_ALIASES:
        os.startfile(APP_ALIASES[n])
        return f"Opened {name}."
    apps = _store_apps()
    hit = _best(n, [a for a, _ in apps], 80)
    if hit:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\{apps[hit[2]][1]}"])
        return f"Opened {hit[0].title()}."
    items = _start_menu()
    hit = _best(n, [s for s, _ in items])
    if hit:
        p = items[hit[2]][1]
        os.startfile(str(p))
        return f"Opened {p.stem}."
    exe = shutil.which(n) or shutil.which(n + ".exe")
    if exe:
        subprocess.Popen([exe])
        return f"Opened {name}."
    return f"Could not find an app called {name}."


def close_window(name: str) -> str:
    """Close an open window by its title or app name (the app may ask to save first).

    Args:
        name: Part of the window title, for example "notepad" or "chrome".
    """
    import pygetwindow as gw
    titles = [t for t in gw.getAllTitles() if t.strip()]
    hit = _best(name, titles, 60)
    if not hit:
        return f"No open window matches {name}."
    gw.getWindowsWithTitle(hit[0])[0].close()
    return f"Closed {hit[0]}."


def open_folder(name: str) -> str:
    """Open a folder in File Explorer.

    Args:
        name: desktop, downloads, documents, pictures, music, videos, home, or a full folder path.
    """
    p = FOLDERS.get(name.lower().strip()) or Path(name)
    if not p.exists():
        return f"Folder {name} not found."
    os.startfile(str(p))
    return f"Opened {p.name or p}."


def find_files(query: str) -> str:
    """Search the user's Desktop, Documents, Downloads, Pictures, Music and Videos for files by name.

    Args:
        query: Words from the file name.
    """
    from rapidfuzz import fuzz
    found, t0 = [], time.time()
    for root in FOLDERS.values():
        if root == HOME or not root.exists():
            continue
        for p in root.rglob("*"):
            if time.time() - t0 > 8:
                break
            if p.is_file() and fuzz.partial_ratio(query.lower(), p.stem.lower()) >= 85:
                found.append(str(p))
                if len(found) >= 8:
                    break
    return json.dumps(found, ensure_ascii=False) if found else f"No files found for {query}."


def open_file(file_path: str) -> str:
    """Open a file with its default app.

    Args:
        file_path: Full path of the file, for example one returned by find_files.
    """
    if not Path(file_path).exists():
        return "That file does not exist."
    os.startfile(file_path)
    return f"Opened {Path(file_path).name}."


def type_text(text: str) -> str:
    """Type text into the window that has focus (works for Bangla too).

    Args:
        text: The text to type.
    """
    import keyboard
    import pyperclip
    pyperclip.copy(text)
    time.sleep(0.1)
    keyboard.send("ctrl+v")
    return "Typed it."


# ── web and media ───────────────────────────────────────────────────────────
def open_website(url: str) -> str:
    """Open a website in the default browser.

    Args:
        url: A web address like "youtube.com" or "https://github.com".
    """
    if "://" not in url:
        url = "https://" + url.strip()
    webbrowser.open(url)
    return f"Opened {url}."


def web_search(query: str) -> str:
    """Open a Google search page in the PC's browser. Only when the user asks to open or show a search; to find
    something out yourself, use web_answer.

    Args:
        query: What to search for.
    """
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(query))
    return f"Searching the web for {query}."


def play_youtube(query: str) -> str:
    """Find a song or video on YouTube and play it in the browser (needs internet).

    Args:
        query: Song or video name, with the artist if known.
    """
    try:
        from yt_dlp import YoutubeDL
        with YoutubeDL({"quiet": True, "skip_download": True, "extract_flat": True, "noplaylist": True}) as y:
            e = y.extract_info(f"ytsearch1:{query}", download=False)["entries"][0]
        webbrowser.open(f"https://www.youtube.com/watch?v={e['id']}")
        return f"Playing {e.get('title', query)} on YouTube."
    except Exception as ex:
        log.warning("YouTube search failed: %s", ex)
        webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote(query))
        return f"Opened YouTube search for {query}."


def play_local_music(query: str) -> str:
    """Play a song saved on this PC (works offline). Searches the Music, Downloads and Desktop folders.

    Args:
        query: Song name or part of the file name.
    """
    files = []
    for root in (FOLDERS["music"], FOLDERS["downloads"], FOLDERS["desktop"]):
        if root.exists():
            files += [p for p in root.rglob("*") if p.suffix.lower() in AUDIO_EXT]
    if not files:
        return "No music files found on this PC."
    hit = _best(query, [p.stem for p in files], 60)
    if not hit:
        return f"No song matching {query} on this PC."
    os.startfile(str(files[hit[2]]))
    return f"Playing {files[hit[2]].stem}."


def media_control(action: str) -> str:
    """Control whatever media is playing.

    Args:
        action: One of "play_pause", "next", "previous", "stop".
    """
    import keyboard
    keys = {"play_pause": "play/pause media", "next": "next track", "previous": "previous track",
            "stop": "stop media"}
    if action not in keys:
        return "Unknown media action."
    keyboard.send(keys[action])
    return "Done."


# ── system ──────────────────────────────────────────────────────────────────
def _volume():
    import comtypes
    try:
        comtypes.CoInitialize()
    except OSError:
        pass
    from pycaw.pycaw import AudioUtilities
    dev = AudioUtilities.GetSpeakers()
    ev = getattr(dev, "EndpointVolume", None)
    if ev is None:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume
        ev = cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))
    return ev


def set_volume(level: int) -> str:
    """Set the speaker volume.

    Args:
        level: Volume from 0 to 100.
    """
    level = max(0, min(100, int(level)))
    ev = _volume()
    ev.SetMute(0, None)
    ev.SetMasterVolumeLevelScalar(level / 100, None)
    return f"Volume set to {level} percent."


def change_volume(step: int) -> str:
    """Turn the volume up or down by some amount.

    Args:
        step: Positive to raise, negative to lower, for example 10 or -10.
    """
    ev = _volume()
    now = round(ev.GetMasterVolumeLevelScalar() * 100)
    return set_volume(now + int(step))


def mute(on: bool) -> str:
    """Mute or unmute the speakers.

    Args:
        on: true to mute, false to unmute.
    """
    _volume().SetMute(1 if on else 0, None)
    return "Muted." if on else "Unmuted."


def press_keys(keys: str) -> str:
    """Press a keyboard shortcut or key on the PC, for example "ctrl+c", "ctrl+v", "alt+tab", "win+d",
    "enter", "esc", "ctrl+shift+esc", "f5", "space", "pagedown".

    Args:
        keys: Keys joined with +.
    """
    import pyautogui
    parts = [k.strip().lower().replace("windows", "win").replace("control", "ctrl") for k in keys.split("+") if k.strip()]
    parts = ["winleft" if k == "win" else k for k in parts]
    pyautogui.hotkey(*parts) if len(parts) > 1 else pyautogui.press(parts[0])
    return f"Pressed {keys}."


def switch_to_window(name: str) -> str:
    """Bring an open window to the front, for example "chrome", "whatsapp", "word".

    Args:
        name: Part of the window title or app name.
    """
    import pygetwindow as gw
    titles = [t for t in gw.getAllTitles() if t.strip()]
    hit = _best(name, titles, 60)
    if not hit:
        return f"No open window matches {name}."
    w = gw.getWindowsWithTitle(hit[0])[0]
    try:
        if w.isMinimized:
            w.restore()
        w.activate()
    except Exception:
        import pyautogui
        pyautogui.press("alt")
        w.activate()
    return f"Switched to {hit[0]}."


def window_action(action: str, name: str = "") -> str:
    """Minimize, maximize or restore a window, or show the desktop.

    Args:
        action: "minimize", "maximize", "restore", or "show_desktop".
        name: Part of the window title; empty means the window in front.
    """
    import pygetwindow as gw
    if action == "show_desktop":
        import pyautogui
        pyautogui.hotkey("winleft", "d")
        return "Showing the desktop."
    if name:
        hit = _best(name, [t for t in gw.getAllTitles() if t.strip()], 60)
        if not hit:
            return f"No open window matches {name}."
        w = gw.getWindowsWithTitle(hit[0])[0]
    else:
        w = gw.getActiveWindow()
    if not w:
        return "No window found."
    {"minimize": w.minimize, "maximize": w.maximize, "restore": w.restore}.get(action, w.restore)()
    return f"Done: {action} {w.title}."


def toggle_mute() -> str:
    """Mute if sound is on, unmute if it is muted (for the app's Mute button)."""
    ev = _volume()
    on = not ev.GetMute()
    ev.SetMute(1 if on else 0, None)
    return "Muted." if on else f"Unmuted. Volume {round(ev.GetMasterVolumeLevelScalar() * 100)} percent."


def audio_state() -> dict:
    ev = _volume()
    return {"volume": round(ev.GetMasterVolumeLevelScalar() * 100), "muted": bool(ev.GetMute())}


def get_datetime() -> str:
    """Get the current local date and time."""
    now = dt.datetime.now()
    h = now.hour
    part = ("night / রাত" if h < 4 else "early morning / ভোর" if h < 6 else "morning / সকাল" if h < 12 else
            "midday / দুপুর" if h < 15 else "afternoon / বিকেল" if h < 17 else "evening / সন্ধ্যা" if h < 19 else
            "night / রাত")
    return now.strftime("%A, %d %B %Y, %I:%M %p (24-hour %H:%M)") + f", part of day: {part}"


def system_status() -> str:
    """Get CPU, memory, disk, battery and GPU status of the PC."""
    import psutil
    from .sysstats import stats
    s = stats()
    parts = [f"CPU {s['cpu']:.0f}%", f"RAM {s['ram']:.0f}% used",
             f"C: drive {psutil.disk_usage('C:/').free / 1024 ** 3:.0f} GB free"]
    b = psutil.sensors_battery()
    if b:
        parts.append(f"battery {b.percent:.0f}%{' charging' if b.power_plugged else ''}")
    if "gpu" in s:
        parts.append(f"GPU {s['gpu']:.0f}% busy" + (f", {s['vram_used_gb']}/{s['vram_total_gb']} GB memory" if "vram" in s else "")
                     + (f", {s['gpu_temp']:.0f} C" if "gpu_temp" in s else ""))
    return ", ".join(parts)


def take_screenshot() -> str:
    """Save a screenshot of the screen to the Pictures\\Screenshots folder."""
    import mss
    import mss.tools
    out = FOLDERS["pictures"] / "Screenshots"
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"screenshot_{dt.datetime.now():%Y%m%d_%H%M%S}.png"
    with mss.mss() as s:
        img = s.grab(s.monitors[1])
        mss.tools.to_png(img.rgb, img.size, output=str(f))
    return f"Saved screenshot to {f}."


def look_at_screen(question: str) -> str:
    """Look at what is on the screen right now and answer a question about it.

    Args:
        question: What to find out, for example "what app is open?" or "read the error message".
    """
    import mss
    from PIL import Image
    with mss.mss() as s:
        g = s.grab(s.monitors[1])
        img = Image.frombytes("RGB", g.size, g.rgb)
    img.thumbnail((1600, 1600))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    r = _vision["client"].chat(model=_vision["model"], think=False, keep_alive="30m",
                               messages=[{"role": "user", "content": question, "images": [buf.getvalue()]}])
    return r.message.content.strip()


def lock_pc() -> str:
    """Lock the PC screen."""
    ctypes.windll.user32.LockWorkStation()
    return "PC locked."


def power(action: str, confirmed: bool = False) -> str:
    """Shut down, restart or sleep the PC. Only call with confirmed=true after the user clearly said yes.

    Args:
        action: "shutdown", "restart" or "sleep".
        confirmed: true only if the user confirmed in this conversation.
    """
    if not confirmed:
        return "Not done. Ask the user to confirm first."
    cmds = {"shutdown": ["shutdown", "/s", "/t", "10"], "restart": ["shutdown", "/r", "/t", "10"],
            "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]}
    if action not in cmds:
        return "Unknown power action."
    subprocess.Popen(cmds[action])
    return f"{action.capitalize()} in 10 seconds."


# ── memory ──────────────────────────────────────────────────────────────────
def _memory_file() -> Path:
    """The PC owner's memory stays in data/memory.json; every other account (customers and other admins) has a
    private file of its own."""
    w = who()
    if not w["uid"]:
        return MEMORY_FILE
    if w["admin"]:
        from . import accounts
        if w["uid"] == next((u["id"] for u in accounts.users() if u.get("role") == "admin"), ""):
            return MEMORY_FILE
    return DATA / "memory" / f"{w['uid']}.json"


def _memory_meta_file() -> Path:
    """Per-account metadata (e.g. pause toggle) kept beside the account's memory file."""
    base = _memory_file()
    return base.with_name(base.stem + ".meta.json")


_SECRET_FACT_RE = re.compile(
    r"(?:BEGIN\s+[A-Z0-9 ]*PRIVATE\s+KEY)"
    r"|(?:\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{16,})"
    r"|(?:\bAIza[0-9A-Za-z_-]{25,})"
    r"|(?:\bgsk_[A-Za-z0-9]{20,})"
    r"|(?:\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,})"
    r"|(?:\bxox[baprs]-[A-Za-z0-9-]{16,})"
    r"|(?:\bAKIA[0-9A-Z]{16})"
    r"|(?:\bhf_[A-Za-z0-9]{20,})"
    r"|(?:\br8_[A-Za-z0-9]{20,})"
    r"|(?:\bBearer\s+[A-Za-z0-9._-]{20,})"
    r"|(?:\b(?:password|passwd|passcode|otp|cvv|pin)\s*(?:is|=|:)\s*\S{3,})"
    r"|(?:\bmy\s+(?:password|passcode|pin|otp|cvv)\s+(?:is\s+)?\S{3,})"
    r"|(?<!\d)(?:\d[ -]?){13,19}(?!\d)",
    re.I,
)


def is_secret_fact(text: str) -> bool:
    """Return True if text appears to contain an API key, token, password, OTP, PIN, or card number."""
    return bool(_SECRET_FACT_RE.search(text or ""))


def memory_paused() -> bool:
    try:
        meta = json.loads(_memory_meta_file().read_text(encoding="utf-8"))
        return bool(meta.get("paused", False))
    except Exception:
        return False


def set_memory_paused(paused: bool) -> bool:
    val = bool(paused)
    f = _memory_meta_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"paused": val}, ensure_ascii=False, indent=1), encoding="utf-8")
    return val


def memories() -> list[str]:
    try:
        raw = json.loads(_memory_file().read_text(encoding="utf-8"))
        return [str(x) for x in raw if isinstance(x, str) and x.strip()] if isinstance(raw, list) else []
    except Exception:
        return []


def active_memories() -> list[str]:
    """Memories injected into prompts; empty when the signed-in account has paused memory."""
    return [] if memory_paused() else memories()


def _save_memories(items: list[str]) -> list[str]:
    f = _memory_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    trimmed = [x.strip()[:500] for x in items if isinstance(x, str) and x.strip()][-200:]
    f.write_text(json.dumps(trimmed, ensure_ascii=False, indent=1), encoding="utf-8")
    return trimmed


def _clean_fact(fact: str) -> str:
    clean = " ".join(str(fact or "").split()).strip()[:500]
    if not clean:
        raise ValueError("Please write something to remember.")
    if is_secret_fact(clean):
        raise ValueError("For your safety, passwords, API keys, tokens, OTPs, and card numbers cannot be saved in memory.")
    return clean


def add_memory(fact: str) -> list[str]:
    """Validate, deduplicate, and append a memory for the signed-in account."""
    clean = _clean_fact(fact)
    items = memories()
    if any(m.strip().lower() == clean.lower() for m in items):
        return items
    return _save_memories(items + [clean])


def edit_memory(index: int, old_text: str, new_text: str) -> list[str]:
    """Update an existing memory item if index and old_text still match."""
    items = memories()
    if not 0 <= index < len(items) or items[index] != old_text:
        raise ValueError("That memory changed; reload and try again.")
    clean = _clean_fact(new_text)
    dup = any(i != index and m.strip().lower() == clean.lower() for i, m in enumerate(items))
    if dup:
        items.pop(index)
        return _save_memories(items)
    items[index] = clean
    return _save_memories(items)


def clear_memories() -> list[str]:
    """Remove every saved memory for the signed-in account only."""
    return _save_memories([])


def remember(fact: str) -> str:
    """Remember a fact about the user for later conversations (saved on this PC only).

    Args:
        fact: The fact to remember, written as a short sentence.
    """
    clean = " ".join(str(fact or "").split()).strip()[:500]
    if not clean:
        return "Nothing to remember."
    if is_secret_fact(clean):
        return "For your safety, I do not save passwords, API keys, or private tokens in memory."
    items = memories()
    if any(m.strip().lower() == clean.lower() for m in items):
        return "I already remember that."
    _save_memories(items + [clean])
    return "I'll remember that."


def forget(fact: str) -> str:
    """Forget a remembered fact.

    Args:
        fact: Words from the fact to forget.
    """
    items = memories()
    hit = _best(fact, items, 60) if items else None
    if not hit:
        return "I had nothing like that saved."
    items.pop(hit[2])
    _memory_file().write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return "Forgotten."


_FILLER = re.compile(r"\b(please|can you|could you|tell me|find( out)?|search( for)?|look up|show me|give me|me|the|a|an|"
                     r"and|then|with|its|about)\b|খুঁজে|বের|করো|করুন|কর|দাও|দিন|বলো|বলুন|আমাকে|একটু|তারপর|সেটা|"
                     r"সবচেয়ে|লিংকসহ|সোর্সের|সারসংক্ষেপ|দুই|লাইনে|[?.,।!:;\"'()]", re.I)


_TIME_WORDS = re.compile(r"\b(latest|newest|recent|current|today'?s?|now|news|headlines?|updates?|on|of|for|in|from)\b|"
                         r"আজকের|আজ|সর্বশেষ|খবর|সংবাদ|নিয়ে|সম্পর্কে", re.I)
_WEATHER = re.compile(r"\b(weather|temperature|forecast)\b|আবহাওয়া|তাপমাত্রা", re.I)


def _keywords(query: str) -> str:
    """The searchable words of a request: 'find Bangladesh's top news today and tell me' -> 'Bangladesh's top news today'."""
    return " ".join(_FILLER.sub(" ", query).split())[:120]


def web_answer(query: str) -> str:
    """Look something up on the internet (news, weather, prices, facts, sports) and get short results.

    Args:
        query: What to look up, in English if possible.
    """
    from ddgs import DDGS
    news = bool(_NEWSY.search(query)) and not _WEATHER.search(query)  # "weather today" wants numbers, not stories
    problem = ""

    def get(kind: str, q: str, **kw) -> list:  # one search; "no results" is an answer, not a reason to stop
        nonlocal problem
        try:
            return getattr(DDGS(timeout=12), kind)(q, **kw) or []
        except Exception as e:
            problem = str(e)
            return []

    def find(q: str) -> list:
        bd = bool(_BD.search(q)) or bool(re.search(r"[\u0980-\u09FF]", q))
        if news and _generic_news(q):  # "today's top news": a plain search for those words finds quizzes and
            res = _top_stories(bangla=bd)   # horoscopes, so read the day's top stories feed instead
            for extra in ("world news", "breaking news"):
                if not res:
                    res = get("news", extra, max_results=5, timelimit="d")
            return res
        if news:  # real news articles with their publisher, date and link
            def recent(items: list) -> list:  # the search service sometimes ignores its own time limit
                cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=8)).isoformat()[:10]
                return [r for r in items if not r.get("date") or str(r["date"])[:10] >= cut]
            topic = _TIME_WORDS.sub(" ", _keywords(q)).split()
            about = " ".join(topic) or q

            def on_topic(r: dict) -> bool:  # the search service mixes in stories that only came out at the same time
                t = str(r.get("title", "")).lower()
                return any(re.search(rf"(?<!\w){re.escape(w.lower())}(?!\w)", t) for w in topic)
            where = {"region": "us-en"} if q.isascii() else {}  # without it an English question got German headlines
            got = [r for r in recent(get("news", about, max_results=10, timelimit="d", **where)) if on_topic(r)][:3]
            seen = {r.get("title") for r in got}
            got += [r for r in _top_stories(6, about=about, bangla=bd, days=7) if r.get("title") not in seen]
            return got[:6] or recent(get("news", q, max_results=6, timelimit="w", **where))
        return get("text", q, max_results=5)

    res = find(query)
    short = _keywords(query)
    if not res and short and short != query:  # a long request ("find me … please") often finds nothing: try its keywords
        res = find(short)
    if not res and problem and "No results" not in problem:
        log.warning("web search failed: %s", problem)
        return f"SEARCH FAILED ({problem}). Tell the user the search did not work; do not answer from memory."
    if not res:
        return "NO RESULTS. Tell the user nothing was found; do not make anything up."
    lines = []
    for r in res:
        url = r.get("url") or r.get("href") or ""
        date = (r.get("date") or "")[:16].replace("T", " ")
        src = r.get("source") or urllib.parse.urlparse(url).netloc.removeprefix("www.")
        lines.append(f"- {r.get('title', '').strip()} | {src}{' | ' + date + ' UTC' if date else ''} | {url}\n"
                     f"  {str(r.get('body', '')).strip()[:300]}")
    return ("Search results (" + ("news, newest first" if news else "web") + f", searched {dt.datetime.now():%d %b %Y %H:%M}). "
            "Use ONLY these. Name the source and give its link for each item you mention:\n" + "\n".join(lines))


_BD = re.compile(r"(?i)bangladesh|বাংলাদেশ|ঢাকা|dhaka")


def _top_stories(n: int = 8, about: str = "", bangla: bool = False, days: float = 2) -> list[dict]:
    """Recent stories from Google News's public RSS feed: real headlines with publisher, time and link.
    about: a topic to search for ("" = the day's top stories). bangla: the Bangladesh edition, in Bangla."""
    import email.utils
    import urllib.request
    import xml.etree.ElementTree as ET
    ed = "hl=bn&gl=BD&ceid=BD:bn" if bangla else "hl=en-US&gl=US&ceid=US:en"
    url = (f"https://news.google.com/rss/search?q={urllib.parse.quote(about)}&{ed}" if about
           else f"https://news.google.com/rss?{ed}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as r:
            root = ET.fromstring(r.read())
    except Exception as e:
        log.warning("top stories feed failed: %s", e)
        return []
    out = []
    for it in root.iter("item"):
        title, src = (it.findtext("title") or "").strip(), (it.findtext("source") or "").strip()
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        try:
            when = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(dt.timezone.utc)
        except Exception:
            when = None
        if when and (dt.datetime.now(dt.timezone.utc) - when).total_seconds() > days * 86400:
            continue  # too old for "news"
        out.append({"title": title, "source": src, "url": it.findtext("link") or "",
                    "date": when.strftime("%Y-%m-%dT%H:%M") if when else "", "body": ""})
        if len(out) >= n:
            break
    return out


def _generic_news(query: str) -> bool:
    """True for "today's top news / latest headlines" with no topic of its own."""
    rest = re.sub(r"(?i)\b(search|the|web|for|find|get|me|today'?s?|top|latest|current|breaking|news|headlines?|stories|"
                  r"and|summari[sz]e|three|3|five|5|with|sources?|links?|please|what|are|is|of|in|on|world)\b|[^\w\s]|"
                  r"আজকের|সর্বশেষ|খবর\S*|সংবাদ|শিরোনাম|কী|কি|প্রধান|বড়|সবচেয়ে|bangladesh'?s?|বাংলাদেশের|বাংলাদেশ|biggest|main",
                  " ", query)
    return not rest.strip()


_NEWSY = re.compile(r"(?i)news|headline|today|latest|breaking|খবর|সংবাদ|আজকের|সর্বশেষ")


def get_weather(city: str) -> str:
    """Current weather and today's forecast for a city (needs internet). If the user did not say where, ask
    which city first; never guess a city.

    Args:
        city: City name in English, e.g. "Dhaka" or "London".
    """
    import urllib.request
    city = str(city).strip()
    if not city:
        return "No city given. Ask the user which city."
    def get(url):
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.loads(r.read())
    try:
        g = get("https://geocoding-api.open-meteo.com/v1/search?count=1&format=json&name=" + urllib.parse.quote(city))
        if not g.get("results"):
            return f"No place called {city} was found. Ask the user to check the city name."
        p = g["results"][0]
        w = get(f"https://api.open-meteo.com/v1/forecast?latitude={p['latitude']}&longitude={p['longitude']}"
                "&current=temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m"
                "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto&forecast_days=1")
    except Exception as e:
        log.warning("weather failed: %s", e)
        return f"WEATHER SERVICE FAILED ({e}). Tell the user you could not get the weather right now."
    c, d = w["current"], w["daily"]
    sky = _WMO.get(c.get("weather_code"), "unknown sky")
    return (f"Weather in {p['name']}, {p.get('country', '')} at {c['time'].replace('T', ' ')} local time (Open-Meteo): "
            f"{sky}, {c['temperature_2m']}°C (feels {c['apparent_temperature']}°C), humidity {c['relative_humidity_2m']}%, "
            f"wind {c['wind_speed_10m']} km/h, rain now {c['precipitation']} mm. Today: {d['temperature_2m_min'][0]}–"
            f"{d['temperature_2m_max'][0]}°C, chance of rain {d['precipitation_probability_max'][0]}%.")


_WX_CACHE: dict = {}
_LOC_CACHE: dict = {"t": 0.0, "data": None}


def _weather_condition(code: int | None) -> str:
    """Map WMO weather code to a UI animation condition key."""
    if code is None or code in (0, 1):
        return "clear"
    if code == 2:
        return "partly-cloudy"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "storm"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "rain"
    return "cloudy"


def _http_get_json(url: str, timeout: float = 4.0) -> dict:
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "FULATO/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def detect_location() -> dict:
    """Auto-detect approximate user city & coordinates via free HTTPS IP geolocation (cached 30 min)."""
    hit = _LOC_CACHE.get("data")
    if hit and time.time() - float(_LOC_CACHE.get("t") or 0) < 1800:
        return dict(hit)

    providers_list = (
        ("https://ipwho.is/", lambda d: d.get("success", True) and (d.get("latitude"), d.get("longitude"), d.get("city"), d.get("country_code"))),
        ("https://get.geojs.io/v1/ip/geo.json", lambda d: (d.get("latitude"), d.get("longitude"), d.get("city"), d.get("country_code"))),
        ("https://ipapi.co/json/", lambda d: (d.get("latitude"), d.get("longitude"), d.get("city"), d.get("country_code"))),
    )
    for url, parse in providers_list:
        try:
            d = _http_get_json(url, timeout=4.0)
            res = parse(d)
            if not res:
                continue
            lat_r, lon_r, city_r, cc_r = res
            if lat_r is None or lon_r is None:
                continue
            out = {
                "city": str(city_r or "").strip(),
                "country_code": str(cc_r or "").strip().upper(),
                "lat": float(lat_r),
                "lon": float(lon_r),
            }
            _LOC_CACHE["t"] = time.time()
            _LOC_CACHE["data"] = out
            return dict(out)
        except Exception as e:
            log.debug("IP geolocation %s failed: %s", url, e)
            continue
    raise ValueError("Could not detect your location.")


def _reverse_geocode(lat: float, lon: float) -> tuple[str, str]:
    """Resolve (lat, lon) to (city, country_code), falling back cleanly on error."""
    try:
        url = (
            "https://api.bigdatacloud.net/data/reverse-geocode-client"
            f"?latitude={lat}&longitude={lon}&localityLanguage=en"
        )
        d = _http_get_json(url, timeout=4.0)
        city = str(d.get("city") or d.get("locality") or d.get("principalSubdivision") or "").strip()
        cc = str(d.get("countryCode") or "").strip().upper()
        return city, cc
    except Exception:
        return "", ""


def weather_now(city: str = "", lat: float | None = None, lon: float | None = None) -> dict:
    """Live weather card for the home screen (auto-detects location when city/coords are omitted); cached 10 min."""
    city_s = (city or "").strip()
    auto = False
    if lat is not None and lon is not None:
        key = f"ll:{round(float(lat), 2)}:{round(float(lon), 2)}:{city_s.lower()}"
    elif city_s:
        key = f"city:{city_s.lower()}"
    else:
        key = "auto"
        auto = True

    hit = _WX_CACHE.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]

    if lat is not None and lon is not None:
        lat_f, lon_f = float(lat), float(lon)
        name, cc = _reverse_geocode(lat_f, lon_f)
        if not name:
            name = city_s or "Your location"
    elif city_s:
        g = _http_get_json(
            "https://geocoding-api.open-meteo.com/v1/search?count=1&format=json&name=" + urllib.parse.quote(city_s),
            timeout=8.0,
        )
        if not g.get("results"):
            raise ValueError(f"No place called {city_s} was found.")
        p = g["results"][0]
        lat_f, lon_f = float(p["latitude"]), float(p["longitude"])
        name = str(p["name"])
        cc = str(p.get("country_code") or "").upper()
    else:
        loc = detect_location()
        lat_f, lon_f = loc["lat"], loc["lon"]
        name = loc["city"] or "Your location"
        cc = loc["country_code"]

    w = _http_get_json(
        f"https://api.open-meteo.com/v1/forecast?latitude={lat_f}&longitude={lon_f}"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,is_day"
        "&timezone=auto",
        timeout=8.0,
    )
    c = w["current"]
    code = c.get("weather_code")
    place = f"{name}, {cc}" if cc else name
    out = {
        "place": place,
        "city": name,
        "temp": round(float(c["temperature_2m"])),
        "feels_like": round(float(c.get("apparent_temperature", c["temperature_2m"]))),
        "humidity": round(float(c.get("relative_humidity_2m", 0))),
        "wind": round(float(c.get("wind_speed_10m", 0))),
        "sky": _WMO.get(code, "cloudy").capitalize(),
        "code": code,
        "condition": _weather_condition(code),
        "is_day": bool(c.get("is_day", 1)),
        "auto": auto,
    }
    _WX_CACHE[key] = (time.time(), out)
    return out


_WMO = {0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog", 51: "light drizzle",
        53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "heavy freezing drizzle", 61: "light rain",
        63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "heavy freezing rain", 71: "light snow", 73: "snow",
        75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers", 82: "violent rain showers",
        85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm", 96: "thunderstorm with hail",
        99: "thunderstorm with hail"}


# ── skills, agents and programs ─────────────────────────────────────────────
_ctx: dict = {"skills": None, "brain": None}


def use_skill(name: str) -> str:
    """Read the full instructions of one of your skills. Call this FIRST whenever a task matches a skill
    in your skill list, then follow the steps it gives.

    Args:
        name: The skill id from your skill list, for example "video-edit".
    """
    return _ctx["skills"].read(name) if _ctx["skills"] else "Skills are not loaded."


def read_skill_file(skill: str, path: str) -> str:
    """Read another file inside a skill folder (a reference doc or script the skill mentions).

    Args:
        skill: The skill id.
        path: The file path inside the skill folder, for example "references/captions.md".
    """
    return _ctx["skills"].read_file(skill, path) if _ctx["skills"] else "Skills are not loaded."


def run_command(command: str, cwd: str = "") -> str:
    """Run a PowerShell command on the PC and get its output. Use it to follow skill steps: run scripts,
    ffmpeg, python, npx, git and so on. Long jobs (renders) are fine; it waits up to 15 minutes.

    Args:
        command: The PowerShell command line.
        cwd: Folder to run it in (optional). Default is Documents\\Assistant Work.
    """
    from .skills import run_command as _run
    return _run(command, cwd)


def read_text_file(path: str) -> str:
    """Read a text file on the PC (code, notes, subtitles, json, md...).

    Args:
        path: Full path of the file.
    """
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.is_file():
        return f"No file at {p}."
    t = p.read_text(encoding="utf-8", errors="replace")
    return t[:12000] + ("\n…(cut)" if len(t) > 12000 else "")


def write_text_file(path: str, content: str) -> str:
    """Create or overwrite a text file on the PC (scripts, notes, configs, captions...).

    Args:
        path: Full path of the file, or a name to save in Documents\\Assistant Work.
        content: The full text to write.
    """
    from .skills import WORK
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.is_absolute():
        p = WORK / p
    low = str(p).lower()
    if low.startswith(("c:\\windows", "c:\\program files")):
        return "Refused: system folders are not allowed."
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Saved {p}."


def learn_skill(name: str, description: str, instructions: str) -> str:
    """Save a new skill you were taught, so you can use it again later. Use when the user says
    "learn this", "remember how to do this", or teaches you a procedure step by step.

    Args:
        name: Short id, for example "send-daily-report".
        description: One line saying when to use it.
        instructions: The full steps, commands and rules, written as clear instructions.
    """
    sid = _ctx["skills"].create(name, description, instructions)
    return f"Learned the skill {sid}."


def add_skill_from_github(url: str) -> str:
    """Download and learn skills (or agents) from a GitHub link or a folder on the PC.

    Args:
        url: A github.com link (repo or a folder inside it) or a local folder path.
    """
    r = _ctx["skills"].install(url)
    return f"Added skills: {', '.join(r['skills']) or 'none'}; agents: {', '.join(r['agents']) or 'none'}."


def find_skill(query: str) -> str:
    """Search all installed skills and AI agents by a few words (when none listed fits the task).

    Args:
        query: What the task is about, for example "seo audit" or "write a changelog".
    """
    s = _ctx["skills"]
    if not s:
        return "Skills are not loaded."
    sk = [f"- skill {x['id']}: {x['description'][:160]}" for x, sc in s.search(query, 6) if sc >= 45]
    ag = [f"- agent {x['name']}: {x.get('description', '')[:160]}" for x, sc in s.search(query, 4, agents=True) if sc >= 45]
    return "\n".join(sk + ag) or "No installed skill or agent matches. Do the task yourself, or say what is missing."


def ask_agent(agent: str, task: str) -> str:
    """Give a task to one of the user's AI agents (a specialist with its own instructions) and get its answer.

    Args:
        agent: The agent's name.
        task: What it should do, with all the details it needs.
    """
    return _ctx["brain"].run_agent(agent, task) if _ctx["brain"] else "Agents are not loaded."


def _find_document(name: str) -> Path | None:
    from rapidfuzz import fuzz
    p = Path(os.path.expandvars(name.strip().strip('"')))
    if p.is_file():
        return p
    want = name.lower().strip()
    best, score = None, 0
    for base in (Path.home() / d for d in ("Documents", "Downloads", "Desktop", "Books")):
        if not base.exists():
            continue
        skip = {"node_modules", ".git", ".venv", "venv", "release", "build", "AppData", "__pycache__"}
        for root, dirs, files in os.walk(base, onerror=lambda e: None):
            dirs[:] = [d for d in dirs if d not in skip and not d.startswith(".")]
            if root.count(os.sep) - str(base).count(os.sep) >= 4:
                dirs[:] = []
            for n in files:
                f = Path(root) / n
                if f.suffix.lower() in (".pdf", ".txt", ".md", ".docx", ".epub"):
                    s = fuzz.partial_ratio(want, f.stem.lower())
                    if s > score:
                        best, score = f, s
    return best if score >= 70 else None


def read_aloud(book: str, start_page: int = 1, pages: int = 10) -> str:
    """Read a book or document aloud to the user (PDF, TXT, MD, DOCX, EPUB). Searches Documents, Downloads and Desktop.

    Args:
        book: File path or the book's name, e.g. "Atomic Habits".
        start_page: First page to read (PDF), 1 = beginning.
        pages: How many pages to read (PDF).
    """
    f = _find_document(book)
    if not f:
        return f"Could not find a book or document called {book} in Documents, Downloads or Desktop."
    ext = f.suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            r = PdfReader(str(f))
            a = max(1, start_page) - 1
            text = "\n".join((pg.extract_text() or "") for pg in r.pages[a:a + max(1, pages)])
            where = f"pages {a + 1}-{min(len(r.pages), a + pages)} of {len(r.pages)}"
        elif ext == ".docx":
            import zipfile
            xml = zipfile.ZipFile(f).read("word/document.xml").decode("utf-8", "ignore")
            text, where = re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n")), "from the start"
        elif ext == ".epub":
            import zipfile
            z = zipfile.ZipFile(f)
            html = " ".join(z.read(n).decode("utf-8", "ignore") for n in sorted(z.namelist()) if n.endswith((".xhtml", ".html")))
            text, where = re.sub(r"<[^>]+>", " ", html), "from the start"
        else:
            text, where = f.read_text(encoding="utf-8", errors="replace"), "from the start"
    except Exception as e:
        return f"Could not open {f.name}: {e}"
    text = re.sub(r"[ \t]+", " ", text).strip()[:15000]
    if not text:
        return f"{f.name} has no readable text (it may be scanned images)."
    say = _ctx.get("say_later")
    if not say:
        return text[:3000]
    say(text)
    return f"Reading {f.stem} ({where}) aloud now. The user can press stop to end."


def call_api(api: str, path: str = "", method: str = "GET", query: str = "", body: str = "") -> str:
    """Call one of the REST APIs the user added in Settings > APIs.

    Args:
        api: The API's id from the list in your instructions.
        path: Path after the API's base URL, e.g. "v1/forecast".
        method: GET, POST, PUT, PATCH or DELETE.
        query: URL query like "city=Dhaka&units=metric".
        body: JSON text to send (for POST/PUT/PATCH).
    """
    from . import providers
    return providers.call_api(api, path, method, query, body)


def search_build_guides(query: str = "", language: str = "", category: str = "") -> str:
    """Search the bundled build-your-own-x engineering catalog (31 systems, 383 curated tutorials across 42 languages).
    Call with empty query and category to list all 31 categories.

    Args:
        query: Keywords like "llm", "database", "compiler", "dns", "git", "ray tracer".
        language: Optional programming language filter like "Python", "Rust", "Go", "C", "JavaScript".
        category: Optional category name or slug like "database", "operating-system", "web-server".
    """
    from . import build_x
    if not (query or "").strip() and not (category or "").strip() and not (language or "").strip():
        return build_x.format_categories()
    return build_x.format_search(query=query, language=language, category=category, limit=12)


def get_build_blueprint(topic: str, language: str = "") -> str:
    """Get a complete from-scratch engineering blueprint (core components, milestones, verification checks,
    and matching curated guides) for any of the 31 build-your-own-x systems or subtopics.

    Args:
        topic: System or concept like "database", "llm", "compiler", "git", "docker", "browser", "dns".
        language: Optional preferred programming language like "Python", "Rust", "TypeScript", "Go", "C".
    """
    from . import build_x
    return build_x.format_blueprint(topic=topic, language=language, max_refs=10)


TOOLS = [open_app, switch_to_window, window_action, press_keys, close_window, open_folder, find_files, open_file, type_text, open_website, web_search,
         web_answer, play_youtube, play_local_music, media_control, set_volume, change_volume, mute,
         get_datetime, system_status, take_screenshot, look_at_screen, lock_pc, power, remember, forget,
         use_skill, read_skill_file, run_command, read_text_file, write_text_file, learn_skill,
         add_skill_from_github, ask_agent, call_api, read_aloud, get_weather, find_skill,
         search_build_guides, get_build_blueprint]
REGISTRY = {f.__name__: f for f in TOOLS}
REGISTRY["toggle_mute"] = toggle_mute
ONLINE_ONLY = {web_search, web_answer, play_youtube, get_weather}
# Buttons in the app may call these directly, without asking the AI.
QUICK_ACTIONS = {"toggle_mute", "take_screenshot", "lock_pc", "change_volume", "mute", "media_control", "open_app", "open_website",
                 "open_folder", "system_status"}


# Allowed even when "Computer access" is off in Settings: they only read or talk.
SAFE = {get_datetime, system_status, web_answer, get_weather, remember, forget, use_skill, read_skill_file,
        learn_skill, ask_agent, call_api, find_skill, search_build_guides, get_build_blueprint}
# Run programs or change files: only with "Let skills run programs" on in Settings.
POWER = {run_command, write_text_file}
ONLINE_ONLY = ONLINE_ONLY | {add_skill_from_github, call_api}


from .planner import (add_note, cancel_schedule, delete_note, list_notes, list_schedule,  # noqa: E402
                      schedule_task, set_alarm, set_reminder, telegram_send)

_PLAN = [set_reminder, set_alarm, schedule_task, list_schedule, cancel_schedule, add_note, list_notes, delete_note]
TOOLS += _PLAN + [telegram_send]
REGISTRY.update({f.__name__: f for f in _PLAN + [telegram_send]})
SAFE |= set(_PLAN)
ONLINE_ONLY |= {telegram_send}

def list_connected_plugins() -> str:
    """List this user's connected live app plugins (Gmail, Google Calendar, Google Drive, GitHub, Notion, Slack, Telegram) and their available actions."""
    from . import connectors
    uid = who()["uid"] or "owner"
    items = connectors.list_connectors(uid)
    connected = [c for c in items if c.get("connected")]
    if not connected:
        return "No app plugins are connected yet. Connect Gmail, Google Calendar, Google Drive, GitHub, Notion, Slack, or Telegram in Settings -> Plugins."
    return "\n".join(f"- {c['id']} ({c['name']}): actions = {', '.join(c['actions'])}" for c in connected)


def use_plugin(plugin: str, action: str, params_json: str = "{}") -> str:
    """Run a live action on one of this user's connected plugins (gmail, google_calendar, google_drive, github, notion, slack, telegram_bot).

    Args:
        plugin: Plugin id (gmail, google_calendar, google_drive, github, notion, slack, telegram_bot).
        action: Action name (e.g. search_emails, read_email, create_draft, list_events, create_event, search_files, read_file, list_repos, list_issues, create_issue, search_pages, read_page, append_note, list_channels, read_channel, send_message, get_updates).
        params_json: Optional JSON object string of parameters for the action.
    """
    from . import connectors
    uid = who()["uid"] or "owner"
    try:
        params = json.loads(params_json) if isinstance(params_json, str) and params_json.strip() else (params_json if isinstance(params_json, dict) else {})
    except Exception:
        return "Error: params_json must be a valid JSON object."
    try:
        res = connectors.execute_action(uid, plugin, action, params if isinstance(params, dict) else {})
        return json.dumps(res, ensure_ascii=False)[:7000]
    except ValueError as e:
        return f"Plugin error: {e}"


from .video import change_video_edit, edit_video, video_jobs_status  # noqa: E402
from .office import create_document  # noqa: E402
from .knowledge import search_my_documents  # noqa: E402
from .mcp_client import mcp_call, mcp_tools  # noqa: E402

TOOLS += [create_document, search_my_documents, list_connected_plugins, use_plugin]
REGISTRY.update(create_document=create_document, search_my_documents=search_my_documents,
                list_connected_plugins=list_connected_plugins, use_plugin=use_plugin)
SAFE |= {create_document, search_my_documents, list_connected_plugins, use_plugin}
ONLINE_ONLY |= {use_plugin}
TOOLS += [mcp_tools, mcp_call]  # owner only: never in CUSTOMER
REGISTRY.update(mcp_tools=mcp_tools, mcp_call=mcp_call)
SAFE.add(mcp_tools)  # writes only into the account's own Documents workspace, never the PC

from .sandbox import run_python  # noqa: E402

TOOLS += [run_python]  # it says so itself where the locked room does not exist
REGISTRY["run_python"] = run_python
SAFE.add(run_python)  # locked away from the PC's files and network; still never in CUSTOMER

from .browser import TOOLS as _BROWSER  # noqa: E402

# Owner and admins only (never CUSTOMER), and only with "Computer access" on (not SAFE): it drives a real browser.
TOOLS += _BROWSER
REGISTRY.update({f.__name__: f for f in _BROWSER})
ONLINE_ONLY |= set(_BROWSER) - {REGISTRY["browser_close"]}

_VIDEO = [edit_video, change_video_edit, video_jobs_status]
TOOLS += _VIDEO
REGISTRY.update({f.__name__: f for f in _VIDEO})
SAFE |= {video_jobs_status}
# tools that change or send something: an answer that already used one is never repeated by itself after an error
CHANGES = (set(TOOLS) - SAFE) | set(_PLAN) | {create_document, remember, forget}


# Who is talking right now. The PC itself (voice, the desktop app, the planner) is the owner; every web or phone
# request sets this to its signed-in account (the server's guard does it), and it follows the request into threads.
_WHO: contextvars.ContextVar = contextvars.ContextVar("who", default=None)


def set_who(user: dict | None, remote: bool = False):
    """remote: the request came from another device (phone, tunnel, LAN), not from this PC."""
    return _WHO.set({"uid": user["id"], "admin": user.get("role") == "admin", "name": user.get("first", ""),
                     "remote": remote} if user else None)


def who() -> dict:
    """{"uid", "admin", "name"}; the owner (no account) is an admin with uid ""."""
    return _WHO.get() or {"uid": "", "admin": True, "name": "", "remote": False}


def is_member() -> bool:
    return not who()["admin"]


def video_on() -> bool:
    """Video editing is for every account unless the admin switches it off for customers (Admin → Sign-in → Video Studio)."""
    if not is_member():
        return True
    try:
        from .accounts import feature
        return feature("video_studio")
    except Exception:
        return False


# What a customer account may use. Nothing here touches the owner's PC (no apps, keys, mouse, files, screen,
# commands, power, PC speakers), the owner's credentials (call_api, Telegram) or the shared skill library.
CUSTOMER = {get_datetime, web_answer, get_weather, remember, forget, use_skill, read_skill_file,
            find_skill, search_build_guides, get_build_blueprint, ask_agent, set_reminder, list_schedule, cancel_schedule, add_note, list_notes, delete_note,
            video_jobs_status, create_document, search_my_documents, list_connected_plugins, use_plugin}


def tools_for(online: bool, pc_access: bool = True, commands: bool = True) -> list:
    """Owner and admins: every tool the Settings allow. Customers: only the CUSTOMER allowlist, whatever the
    Settings say, so a signed-in account can never control the owner's computer."""
    video = video_on()
    from .safety import halted
    if is_member() or halted():  # emergency stop: nobody may act on the PC until the owner turns it off
        return [t for t in TOOLS if t in CUSTOMER and (online or t not in ONLINE_ONLY) and (video or t not in _VIDEO)]
    return [t for t in TOOLS if (online or t not in ONLINE_ONLY) and (pc_access or t in SAFE)
            and (commands and pc_access or t not in POWER) and (video or t not in _VIDEO)]


# Actions that change the PC. Asked for from another device, the owner must allow them on this PC first.
SENSITIVE = {"run_command", "write_text_file", "power"}
# Commands that need the owner's OK even when asked for on this PC (a web page or file the assistant read could
# have talked it into them). Not a sandbox: commands still run as this Windows user, inside these limits.
RISKY = re.compile(r"(?i)(remove-item|\brm\b|\bdel\b|\brd\b|rmdir|erase)\b.*(-recurse|/s\b)|"
                   r"stop-computer|restart-computer|shutdown\b|set-executionpolicy|"
                   r"(iwr|irm|invoke-webrequest|invoke-restmethod|curl|wget)\b.*\|\s*(iex|invoke-expression)|"
                   r"\b(iex|invoke-expression)\b|-encodedcommand|\bnet\s+(user|localgroup)\b|"
                   r"reg\s+(add|delete)\b|set-itemproperty\s+.*hklm|new-localuser|add-localgroupmember|"
                   r"disable-|set-mppreference|netsh\s+advfirewall|schtasks\s+/create|takeown|icacls")


def needs_approval(name: str, args: dict) -> bool:
    if name == "mcp_call":  # an outside server's tool: ask unless the owner trusts that server, and always from afar
        from .mcp_client import ask_first
        return bool(who().get("remote") or who().get("task")) or ask_first(str((args or {}).get("server", "")))
    if name not in SENSITIVE:
        return False
    if who().get("remote") or who().get("task"):  # from another device, or chosen by the AI inside a task
        return True
    return name == "run_command" and bool(RISKY.search(str((args or {}).get("command", ""))))


def setup(client, model: str) -> None:
    _vision["client"], _vision["model"] = client, model
