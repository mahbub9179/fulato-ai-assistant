"""What is on the screen, read from Windows itself: buttons, fields, links and where they are.

One thread stays ready and asks UI Automation directly, so a full list takes some 20 ms. Starting PowerShell for it
took about a second each time. Places are real pixels of the whole desktop; `listing` turns them into the 0..1000
numbers of the picture a model sees, whichever monitor that is.

A program that does not answer can hold UI Automation up. Then the caller goes on without the list and a new thread
takes over."""
from __future__ import annotations

import ctypes
import logging
import os
import queue
import threading
import time
from dataclasses import dataclass

log = logging.getLogger("assistant.screen_map")

WAIT = 1.5
KINDS = {50000: "Button", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit", 50005: "Link", 50007: "ListItem",
         50011: "MenuItem", 50013: "RadioButton", 50015: "Slider", 50019: "TabItem", 50024: "TreeItem",
         50030: "Document", 50031: "SplitButton", 50029: "DataItem"}
CONTAINERS = {"Document"}  # as big as the window: never the thing itself
_INVOKE, _VALUE, _TOGGLE, _SELECT, _EXPAND, _TEXT = 10000, 10002, 10015, 10010, 10005, 10014


@dataclass
class Item:
    kind: str
    name: str
    left: int
    top: int
    right: int
    bottom: int
    auto_id: str = ""
    password: bool = False
    ref: object = None

    @property
    def center(self) -> tuple[int, int]:
        return (self.left + self.right) // 2, (self.top + self.bottom) // 2

    def holds(self, x: float, y: float) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom

    def far(self, x: float, y: float) -> float:
        dx = max(self.left - x, 0, x - self.right)
        dy = max(self.top - y, 0, y - self.bottom)
        return (dx * dx + dy * dy) ** 0.5


class _Worker:
    """Everything of UI Automation lives on one thread."""

    def __init__(self) -> None:
        self.q: queue.Queue = queue.Queue()
        self.dead = False
        threading.Thread(target=self._run, daemon=True, name="screen-map").start()

    def _run(self) -> None:
        try:
            import comtypes
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except OSError:
            pass
        try:
            import comtypes.client
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as U
            uia = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation)
            want = uia.CreateCacheRequest()
            for p in (30003, 30005, 30001, 30010, 30011, 30019, 30022):
                want.AddProperty(p)
            env = (uia, U, want)
        except Exception as e:
            log.warning("UI Automation is not available: %s", e)
            env = None
        while not self.dead:
            fn, box, done = self.q.get()
            try:
                box.append(fn(*env) if env else None)
            except Exception as e:
                log.debug("screen map: %s", e)
            done.set()


_worker: _Worker | None = None
_lock = threading.Lock()
_woken: set[int] = set()


def _ask(fn, default=None, wait: float = WAIT):
    global _worker
    if os.name != "nt":
        return default
    with _lock:
        if _worker is None:
            _worker = _Worker()
        w = _worker
    box: list = []
    done = threading.Event()
    w.q.put((fn, box, done))
    if not done.wait(wait):
        with _lock:
            w.dead = True
            if _worker is w:
                _worker = None
        log.info("a program did not answer in time; going on without its list")
        return default
    return box[0] if box and box[0] is not None else default


def _item(e, width: int = 80) -> Item | None:
    r = e.CachedBoundingRectangle
    name = " ".join((e.CachedName or "").split())
    return Item(KINDS.get(e.CachedControlType, "Other"), name[:width], r.left, r.top, r.right, r.bottom,
                e.CachedAutomationId or "", bool(e.CachedIsPassword), e)


def foreground() -> int:
    return int(ctypes.windll.user32.GetForegroundWindow() or 0) if os.name == "nt" else 0


def window_title(hwnd: int = 0) -> str:
    if os.name != "nt":
        return ""
    u = ctypes.windll.user32
    hwnd = hwnd or foreground()
    buf = ctypes.create_unicode_buffer(400)
    u.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 400)
    return buf.value


def window_program(hwnd: int = 0) -> str:
    """The program of a window, like `chrome`."""
    if os.name != "nt":
        return ""
    try:
        import psutil
        pid = ctypes.c_ulong(0)
        ctypes.windll.user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd or foreground()), ctypes.byref(pid))
        return psutil.Process(pid.value).name().lower().removesuffix(".exe")
    except Exception:
        return ""


def window_rect(hwnd: int = 0) -> tuple[int, int, int, int]:
    if os.name != "nt":
        return 0, 0, 0, 0
    from ctypes import wintypes
    r = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(hwnd or foreground()), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def window_of(program: str) -> int:
    """The topmost open window of a program."""
    if os.name != "nt" or not program:
        return 0
    from ctypes import wintypes
    u, hits = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def see(hwnd, _):
        if u.IsWindowVisible(hwnd) and window_title(hwnd) and window_program(hwnd) == program:
            hits.append(hwnd)
            return False
        return True
    u.EnumWindows(see, 0)
    return int(hits[0]) if hits else 0


def items(hwnd: int = 0, limit: int = 400, width: int = 80) -> list[Item]:
    """Everything in the front window that can be pressed or filled in."""
    hwnd = hwnd or foreground()
    if not hwnd:
        return []

    def go(uia, _u, want):
        root = uia.ElementFromHandle(hwnd)
        cond = uia.CreateAndCondition(uia.CreatePropertyCondition(30022, False), uia.CreatePropertyCondition(30010, True))
        found = root.FindAllBuildCache(4, cond, want)
        out = []
        for i in range(min(found.Length, 4000)):
            it = _item(found.GetElement(i), width)
            if it.kind == "Other" or it.right - it.left < 6 or it.bottom - it.top < 6:
                continue
            if not it.name and it.kind != "Edit":
                continue
            out.append(it)
            if len(out) >= limit:
                break
        return out
    found = _ask(go, [])
    if len(found) < 5 and hwnd not in _woken:  # a browser builds its list only after it was asked the first time
        _woken.add(hwnd)
        for _ in range(4):
            time.sleep(0.2)
            more = _ask(go, [])
            if len(more) > len(found):
                found = more
                break
    return found


def listing(found: list[Item], left: int, top: int, width: int, height: int, limit: int = 60) -> tuple[str, list[Item]]:
    """The list for a model, and the same items in that order. Only what lies inside the picture counts."""
    inside = []
    for it in found:
        x, y = it.center
        if it.kind in CONTAINERS or not (left <= x < left + width and top <= y < top + height):
            continue
        inside.append(it)
    # fields and buttons before long lists, so a chat with a hundred rows does not push the Send button out
    inside.sort(key=lambda i: i.kind in ("ListItem", "TreeItem", "DataItem"))
    inside = inside[:limit]
    lines = []
    for n, it in enumerate(inside, 1):
        x, y = it.center
        nx, ny = round((x - left) / max(1, width) * 1000), round((y - top) / max(1, height) * 1000)
        lines.append(f'#{n} [{it.kind}] "{it.name[:44] or "(empty field)"}" @ ({nx}, {ny})')
    return "\n".join(lines), inside


def at(x: int, y: int) -> Item | None:
    """What lies under a point. Steps up from a plain text or picture to the button around it."""
    from ctypes import wintypes

    def go(uia, _u, want):
        e = uia.ElementFromPointBuildCache(wintypes.POINT(int(x), int(y)), want)
        walk = uia.ControlViewWalker
        first = None
        for _ in range(5):
            if not e:
                break
            it = _item(e)
            first = first or it
            if it.kind != "Other" and it.kind not in CONTAINERS:
                return it
            e = walk.GetParentElementBuildCache(e, want)
        return first
    return _ask(go, None, 0.8)


def press(it: Item) -> bool:
    """Press a button the way a screen reader does, without the mouse. False when it offers no such way."""
    def go(_uia, U, _want):
        for pid, kind, act in ((_INVOKE, U.IUIAutomationInvokePattern, "Invoke"),
                               (_SELECT, U.IUIAutomationSelectionItemPattern, "Select"),
                               (_TOGGLE, U.IUIAutomationTogglePattern, "Toggle"),
                               (_EXPAND, U.IUIAutomationExpandCollapsePattern, "Expand")):
            p = it.ref.GetCurrentPattern(pid)
            if p:
                getattr(p.QueryInterface(kind), act)()
                return True
        if it.kind == "Edit":
            it.ref.SetFocus()
            return True
        return False
    return bool(_ask(go, False, 2.5))


def focused() -> tuple[Item, str] | None:
    """The field that has the keyboard, and what stands in it. The text of a password field is never read."""
    def go(uia, U, want):
        e = uia.GetFocusedElementBuildCache(want)
        it = _item(e)
        if it.password:
            return it, ""
        p = e.GetCurrentPattern(_VALUE)
        if p:
            return it, (p.QueryInterface(U.IUIAutomationValuePattern).CurrentValue or "")[:20000]
        p = e.GetCurrentPattern(_TEXT)
        if p:
            return it, (p.QueryInterface(U.IUIAutomationTextPattern).DocumentRange.GetText(20000) or "")
        return it, ""
    return _ask(go, None, 0.8)


def page_text(hwnd: int = 0, limit: int = 120_000) -> str:
    """All the text of a page or document in a window. Where a program has no such text: its labels, from top to bottom."""
    hwnd = hwnd or foreground()

    def go(uia, U, want):
        root = uia.ElementFromHandle(hwnd)
        best, size = "", 0
        for kind in (50030, 50004):  # Document, then a big field such as the one of an editor
            found = root.FindAllBuildCache(4, uia.CreateAndCondition(uia.CreatePropertyCondition(30022, False),
                                                                     uia.CreatePropertyCondition(30003, kind)), want)
            for i in range(min(found.Length, 12)):
                e = found.GetElement(i)
                it = _item(e)
                area = (it.right - it.left) * (it.bottom - it.top)
                if it.password or area <= size or kind == 50004 and it.bottom - it.top < 120:
                    continue
                p = e.GetCurrentPattern(_TEXT)
                text = p.QueryInterface(U.IUIAutomationTextPattern).DocumentRange.GetText(limit) if p else ""
                if (text or "").replace("\ufffc", "").strip():
                    best, size = text, area
            if best:
                return best.replace("\ufffc", " ")
        found = root.FindAllBuildCache(4, uia.CreateAndCondition(uia.CreatePropertyCondition(30022, False),
                                                                 uia.CreatePropertyCondition(30003, 50020)), want)
        rows = [_item(found.GetElement(i), 2000) for i in range(min(found.Length, 1500))]
        rows = [r for r in rows if r.name]
        rows.sort(key=lambda r: (r.top // 12, r.left))
        return "\n".join(dict.fromkeys(r.name for r in rows))[:limit]
    return _ask(go, "", 4.0)


def selection() -> str:
    """The text that is marked where the keyboard is."""
    def go(uia, U, want):
        e = uia.GetFocusedElementBuildCache(want)
        p = None if e.CachedIsPassword else e.GetCurrentPattern(_TEXT)
        if not p:
            return ""
        got = p.QueryInterface(U.IUIAutomationTextPattern).GetSelection()
        return "\n".join(got.GetElement(i).GetText(50_000) or "" for i in range(got.Length))
    return _ask(go, "", 1.5)


def _plain(s: str) -> str:
    return " ".join("".join(c.lower() if c.isalnum() else " " for c in s).split())


def find(name: str, found: list[Item], kind: str = "") -> Item | None:
    """The item with this name, or the closest one. None when nothing is near enough to trust."""
    want = _plain(name)
    if not want:
        return None
    best, score = None, 0.0
    for it in found:
        have = _plain(it.name)
        if not have or it.kind in CONTAINERS:
            continue
        if have == want:
            s = 3.0
        elif have.startswith(want + " ") or want.startswith(have + " "):
            s = 2.0
        elif f" {want} " in f" {have} ":
            s = 1.5
        else:
            a, b = set(want.split()), set(have.split())
            s = len(a & b) / len(a | b)
            if s < 0.6:
                continue
        s += 0.3 if kind and it.kind == kind else 0
        s -= min(0.2, len(have) / 1000)
        if s > score:
            best, score = it, s
    return best
