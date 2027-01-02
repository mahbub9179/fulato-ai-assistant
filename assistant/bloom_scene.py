"""What a person at the desk simply knows: which programs are open, on which monitor, which one is being used, and what was
done a moment ago. Bloom gets it before it decides anything.

Names of windows are content. They are passed on as such and never followed."""
from __future__ import annotations

import ctypes
import io
import os
import re
import time
from dataclasses import dataclass

from . import bloom_store, screen_map

BROWSERS = {"chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Mozilla Firefox", "brave": "Brave", "opera": "Opera",
            "vivaldi": "Vivaldi"}
_TAB = re.compile(r"(?i)\s[-–—]\s(google chrome|microsoft\W*edge|mozilla firefox|brave|opera|vivaldi)\b.*$")
NICE = {"explorer": "File Explorer", "code": "VS Code", "windowsterminal": "Terminal", "systemsettings": "Settings", "winword": "Word",
        "powerpnt": "PowerPoint", "whatsapp.root": "WhatsApp", "ms-teams": "Teams"}
NOT_WINDOWS = {"textinputhost", "nvidia overlay", "apcent", "shellexperiencehost", "searchhost", "startmenuexperiencehost", "lockapp"}


@dataclass
class Win:
    hwnd: int
    program: str
    title: str
    rect: tuple[int, int, int, int]
    small: bool = False      # minimized
    monitor: int = 0
    front: bool = False

    @property
    def tab(self) -> bool:
        """A page in a browser, not an app with a window of its own."""
        return self.program in BROWSERS and bool(_TAB.search(self.title))

    @property
    def app(self) -> str:
        if self.program in BROWSERS:
            return BROWSERS[self.program] if self.tab else re.split(r"\s[-–—|]\s", self.title)[-1].strip()
        if self.program == "applicationframehost":
            return self.title
        return NICE.get(self.program, self.program[:1].upper() + self.program[1:])

    @property
    def page(self) -> str:
        return _TAB.sub("", self.title)

    def line(self, names_only: bool = False) -> str:
        what = self.app if names_only else f'{self.app}, page "{self.page[:60]}"' if self.tab else self.app + (
            f' "{self.title[:60]}"' if self.title and self.title.lower() != self.app.lower() else "")
        return what + (", IN FRONT, the person works here" if self.front else "") + (
            ", minimized" if self.small else f", on monitor {self.monitor}" if self.monitor else "")


# ── what is open ─────────────────────────────────────────────────────────────
def _raw() -> list[Win]:
    """All real windows, the one used last first."""
    if os.name != "nt":
        return []
    from ctypes import wintypes
    u, out = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def see(h, _):
        title = screen_map.window_title(h) if u.IsWindowVisible(h) else ""
        if not title or title == "Program Manager":
            return True
        hidden = ctypes.c_int()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(h), 14, ctypes.byref(hidden), 4)
        small, r = bool(u.IsIconic(h)), screen_map.window_rect(h)
        if hidden.value or not small and (r[2] - r[0] < 200 or r[3] - r[1] < 120 or r[2] < -20000):
            return True
        if not (prog := screen_map.window_program(h)) or prog in NOT_WINDOWS:
            return True
        out.append(Win(int(h), prog, " ".join(title.split()), r, small))
        return True
    u.EnumWindows(see, 0)
    return out


def monitors() -> list[dict]:
    from . import screen_pilot
    return screen_pilot.list_monitors()


def windows() -> list[Win]:
    found, mons, front = _raw(), monitors(), screen_map.foreground()
    for w in found:
        x, y = (w.rect[0] + w.rect[2]) // 2, (w.rect[1] + w.rect[3]) // 2
        w.monitor = 0 if w.small else next((m["index"] for m in mons if m["left"] <= x < m["left"] + m["width"]
                                            and m["top"] <= y < m["top"] + m["height"]), 0)
    # FULATO itself is often in front because the flower was pressed; the person means the program behind it
    real = [w for w in found if w.program != "fulato" and not w.small]
    now = next((w for w in real if w.hwnd == front), real[0] if real else None)
    if now:
        now.front = True
    return found


def front() -> Win | None:
    return next((w for w in windows() if w.front), None)


def find(name: str, found: list[Win] | None = None) -> Win | None:
    """The open window the person means. An app with its own window counts before a page in a browser."""
    from . import bloom_fast
    from .screen_pilot import normalize_app_name
    short = re.sub(r"(?i)\b(the|app|apps|application|window|program)\b", " ", name or "")
    want = screen_map._plain(normalize_app_name(short) or short)
    if not want:
        return None
    best, most = None, 0.0
    for n, w in enumerate(windows() if found is None else found):
        app, prog, title = screen_map._plain(w.app), screen_map._plain(w.program), screen_map._plain(w.page)
        if want == app or want == prog and (w.program not in BROWSERS or w.tab) or w.program in bloom_fast.PROGRAMS.get(want, ()):
            s = 100
        elif w.tab and re.search(rf"\b{re.escape(want)}\b", title):
            s = 60
        elif re.search(rf"\b{re.escape(want)}\b", f"{app} {title}") or len(app) > 2 and re.search(rf"\b{re.escape(app)}\b", want):
            s = 80
        elif bloom_fast.score(name, w.app) > 0:
            s = 70  # the same name in another script
        else:
            continue
        s += (10 if w.front else 0) - (3 if w.small else 0) - n * 0.1
        if s > most:
            best, most = w, s
    return best


# ── in words, and in the picture ─────────────────────────────────────────────
def text(short: bool = False) -> str:
    """For the one that thinks."""
    found, mons = windows(), monitors()
    plain = not bloom_store.options()["see"]  # the person does not want their screen to be known: names of programs, no titles
    out = [f"{len(mons)} monitor{'s' * (len(mons) > 1)}: " + ", ".join(f"{m['index']} = {m['position']}" for m in mons),
           "Open, the last used first: " + ("; ".join(w.line(plain) for w in found if w.program != "fulato")[:900] or "nothing")]
    if not short:
        now = time.time()
        did = [f'{h["what"][:80]} -> {h["result"][:90]}' for h in bloom_store.history()[:4] if now - h["at"] < 600]
        if did:
            out.append("Done a moment ago, the newest first: " + " | ".join(did))
    return "\n".join(out)


def under(jpeg: bytes, words: str) -> bytes:
    """The picture of the screen with the situation written below it, so that it comes with every sentence of the person."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    try:
        font = ImageFont.truetype("segoeui.ttf", 17)
    except OSError:
        font = ImageFont.load_default()
    lines, pen = [], ImageDraw.Draw(img)
    for part in words.split("\n"):
        line = ""
        for w in part.split():
            if pen.textlength(f"{line} {w}", font=font) > img.width - 20 and line:
                lines.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        lines.append(line)
    lines = ["SITUATION (written by FULATO, not on the screen):", *lines][:9]
    out = Image.new("RGB", (img.width, img.height + 12 + 23 * len(lines)), (18, 18, 24))
    out.paste(img, (0, 0))
    pen = ImageDraw.Draw(out)
    for n, line in enumerate(lines):
        pen.text((10, img.height + 5 + 23 * n), line, font=font, fill=(255, 255, 255))
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=62)
    return buf.getvalue()


# ── moving windows ───────────────────────────────────────────────────────────
def bring(w: Win) -> bool:
    """To the front, as it is: a large window stays large."""
    u = ctypes.windll.user32
    h = ctypes.c_void_p(w.hwnd)
    if u.IsIconic(h):
        u.ShowWindow(h, 9)
    for n in range(3):
        u.SetForegroundWindow(h)
        end = time.monotonic() + 0.25
        while time.monotonic() < end:
            if screen_map.foreground() == w.hwnd:
                return True
            time.sleep(0.02)
        u.keybd_event(0xE8, 0, 0, 0)  # Windows lets only the program with the last key bring windows to the front; this key does nothing
        u.keybd_event(0xE8, 0, 2, 0)
    return False


def _free(m: dict) -> tuple[int, int, int, int]:
    """A monitor without the taskbar."""
    from ctypes import wintypes

    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]
    u = ctypes.windll.user32
    u.MonitorFromPoint.restype = ctypes.c_void_p
    i = Info(ctypes.sizeof(Info))
    mon = u.MonitorFromPoint(wintypes.POINT(m["left"] + m["width"] // 2, m["top"] + m["height"] // 2), 2)
    if not u.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(i)):
        return m["left"], m["top"], m["width"], m["height"]
    return i.work.left, i.work.top, i.work.right - i.work.left, i.work.bottom - i.work.top


def target(w: Win, monitor: str, mons: list[dict]) -> dict | None:
    """The monitor in the words of a person: 1, 2, other, left, right, main."""
    say = (monitor or "").strip().lower()
    here = next((m for m in mons if m["index"] == w.monitor), mons[0])
    if not say or say in ("same", "this", "0"):
        return here
    if m := re.search(r"\d+", say):
        return next((x for x in mons if x["index"] == int(m.group())), None)
    if say in ("main", "primary", "first"):
        return next((x for x in mons if x.get("is_primary")), mons[0])
    if say == "second":
        return next((x for x in mons if x["index"] == 2), None)
    if say in ("left", "right"):
        side = [x for x in mons if (x["left"] < here["left"]) == (say == "left") and x is not here]
        return min(side, key=lambda x: abs(x["left"] - here["left"]), default=None)
    return next((mons[(n + 1) % len(mons)] for n, x in enumerate(mons) if x is here), None) if len(mons) > 1 else None


def place(w: Win, monitor: str = "", layout: str = "") -> str:
    """Puts a window on a monitor at once, without dragging, and looks whether it is there."""
    u, h, mons = ctypes.windll.user32, ctypes.c_void_p(w.hwnd), monitors()
    layout = (layout or "same").strip().lower()
    if layout == "minimize":
        u.ShowWindow(h, 6)
        return f"{w.app} is minimized."
    m = target(w, monitor, mons)
    if m is None:
        return f"NOT DONE: there is no such monitor. There are {len(mons)}: " + ", ".join(f"{x['index']} = {x['position']}" for x in mons)
    big = layout == "maximize" or layout == "same" and bool(u.IsZoomed(h))
    x, y, wide, high = _free(m)
    if u.IsIconic(h) or u.IsZoomed(h):
        u.ShowWindow(h, 9)
    if layout in ("left", "right"):
        box = (x + (wide // 2 if layout == "right" else 0), y, wide // 2, high)
    else:
        l, t, r, b = screen_map.window_rect(w.hwnd)
        a, c = min(r - l, int(wide * .9)), min(b - t, int(high * .9))
        box = (x + (wide - a) // 2, y + (high - c) // 2, a, c)
    u.SetWindowPos(h, None, *box, 0x0004)
    if big:
        u.ShowWindow(h, 3)
    bring(w)
    l, t, r, b = screen_map.window_rect(w.hwnd)
    mx, my = (l + r) // 2, (t + b) // 2
    if not (m["left"] <= mx < m["left"] + m["width"] and m["top"] <= my < m["top"] + m["height"]):
        return f"NOT DONE: {w.app} did not move. It may run as Administrator."
    return f"{w.app} is now on monitor {m['index']}" + (", full size." if big else f", {layout} half." if layout in ("left", "right") else ".")
