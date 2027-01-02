"""Bloom's hands: the pointer glides, and it belongs to the person the moment they touch the mouse.

Every place the pointer is put is remembered. If it is somewhere else a moment later, a person moved it: Bloom waits
until the mouse has been still for a while, then looks at the screen afresh."""
from __future__ import annotations

import ctypes
import math
import os
import threading
import time

from .bloom_jobs import Ended as Stopped


class TookOver(Exception):
    """The person used the mouse; what was planned no longer fits the screen."""


class _Mouse:
    """The real one. Tests put their own in its place."""

    def pos(self) -> tuple[int, int]:
        from ctypes import wintypes
        p = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def put(self, x: int, y: int) -> None:
        ctypes.windll.user32.SetCursorPos(int(x), int(y))

    def click(self, button: str = "left", times: int = 1) -> None:
        down, up = {"left": (2, 4), "right": (8, 16)}[button]
        for i in range(times):
            if i:
                time.sleep(0.06)
            ctypes.windll.user32.mouse_event(down, 0, 0, 0, 0)
            time.sleep(0.02)
            ctypes.windll.user32.mouse_event(up, 0, 0, 0, 0)

    def hold(self, on: bool) -> None:
        ctypes.windll.user32.mouse_event(2 if on else 4, 0, 0, 0, 0)

    def busy(self) -> bool:
        """A mouse button is down right now."""
        return any(ctypes.windll.user32.GetAsyncKeyState(k) & 0x8000 for k in (1, 2, 4))


STILL = 2.5      # seconds without a touch before Bloom goes on
GIVE_UP = 60.0   # a person who keeps working meant to take over
SLACK = 5        # pixels; Windows rounds places on scaled screens


class Hands:
    def __init__(self, mouse=None, stop: threading.Event | None = None, on_pause=None, heed: bool = True) -> None:
        self.mouse = mouse or _Mouse()
        self.stop = stop or threading.Event()
        self.on_pause = on_pause or (lambda paused: None)
        self.heed = heed
        self.pace = 1.0   # less is quicker
        self._last: tuple[int, int] | None = None

    def begin(self) -> None:
        self._last = None

    def touched(self) -> bool:
        if not self.heed or self._last is None:
            return False
        x, y = self.mouse.pos()
        return abs(x - self._last[0]) > SLACK or abs(y - self._last[1]) > SLACK

    def check(self) -> None:
        """Before every move: ended, or taken over?"""
        if self.stop.is_set():
            raise Stopped
        if self.touched():
            self.wait_for_person()
            raise TookOver

    def wait_for_person(self) -> None:
        self.on_pause(True)
        try:
            began = still = time.monotonic()
            where = self.mouse.pos()
            while True:
                if self.stop.wait(0.05):
                    raise Stopped
                now = self.mouse.pos()
                t = time.monotonic()
                if now != where or self.mouse.busy():
                    where, still = now, t
                if t - still >= STILL:
                    break
                if t - began >= GIVE_UP:
                    self.stop.set()
                    raise Stopped
            self._last = None
        finally:
            self.on_pause(False)

    def _put(self, x: int, y: int) -> None:
        self.mouse.put(x, y)
        self._last = (x, y)

    def glide(self, x: int, y: int) -> None:
        """A short curve that starts and ends softly; the farther, the longer, never more than a third of a second."""
        self.check()
        x0, y0 = self.mouse.pos()
        far = math.hypot(x - x0, y - y0)
        if far < 2:
            self._put(x, y)
            return
        takes = min(0.34, 0.09 + far / 5200) * self.pace
        bend = min(46.0, far * 0.07)
        nx, ny = -(y - y0) / far, (x - x0) / far
        t0 = time.perf_counter()
        while True:
            t = min(1.0, (time.perf_counter() - t0) / takes)
            e = t * t * t * (t * (6 * t - 15) + 10)
            b = math.sin(math.pi * e) * bend
            self._put(round(x0 + (x - x0) * e + nx * b), round(y0 + (y - y0) * e + ny * b))
            if t >= 1:
                break
            time.sleep(0.007)
            self.check()
        self._put(x, y)

    def click(self, x: int, y: int, button: str = "left", times: int = 1) -> None:
        self.glide(x, y)
        time.sleep(0.03)
        self.check()
        self.mouse.click(button, times)

    def drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        self.glide(x1, y1)
        self.mouse.hold(True)
        try:
            time.sleep(0.06)
            self.glide(x2, y2)
            time.sleep(0.05)
        finally:
            self.mouse.hold(False)


def esc_twice(ended: threading.Event, then) -> None:
    """Calls `then` every time Esc is pressed twice within a second, until `ended`."""
    if os.name != "nt":
        return
    down_before, last = False, 0.0
    while not ended.wait(0.03):
        down = bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
        if down and not down_before:
            now = time.monotonic()
            if now - last <= 1.0:
                then()
                now = 0.0
            last = now
        down_before = down


# ── typing ───────────────────────────────────────────────────────────────────
def _send_keys(units: list[tuple[int, int, int]]) -> None:
    from ctypes import wintypes

    class KI(ctypes.Structure):
        _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class U(ctypes.Union):
        _fields_ = [("ki", KI), ("pad", ctypes.c_byte * 32)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", U)]
    box = (INPUT * len(units))()
    for i, (vk, scan, flags) in enumerate(units):
        box[i].type = 1
        box[i].ki = KI(vk, scan, flags, 0, 0)
    ctypes.windll.user32.SendInput(len(units), box, ctypes.sizeof(INPUT))


def strokes(text: str, soft_lines: bool) -> list[list[tuple[int, int, int]]]:
    """One group per character. Every language is typed as it is, so the clipboard of the person stays untouched.
    `soft_lines`: in a chat Enter would send, so a new line is Shift+Enter."""
    up, uni = 2, 4
    out = []
    for ch in text.replace("\r\n", "\n"):
        if ch in "\n\t":
            vk = 0x0D if ch == "\n" else 0x09
            group = [(vk, 0, 0), (vk, 0, up)]
            if ch == "\n" and soft_lines:
                group = [(0x10, 0, 0), *group, (0x10, 0, up)]
            out.append(group)
            continue
        raw = ch.encode("utf-16-le")
        codes = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
        out.append([(0, c, uni) for c in codes] + [(0, c, uni | up) for c in codes])
    return out


def write(text: str, soft_lines: bool = False, stop: threading.Event | None = None) -> None:
    """Key by key. Each one waits for the last: a program that is busy, mostly with a new line, mixes up letters that pile up."""
    for g in strokes(text, soft_lines):
        if stop and stop.is_set():
            raise Stopped
        _send_keys(g)
        time.sleep(0.06 if g[0][0] else 0.007)


KEY_NAMES = {"equal": "=", "equals": "=", "minus": "-", "plus": "+", "escape": "esc", "return": "enter", "control": "ctrl",
             "windows": "win", "cmd": "win", "super": "win", "page_up": "pageup", "page_down": "pagedown", "del": "delete",
             "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right", "spacebar": "space"}


def keys(combo: str) -> None:
    import pyautogui
    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0.02
    parts = [KEY_NAMES.get(k, k) for k in (combo or "").lower().replace(" ", "+").split("+") if k]
    wrong = [k for k in parts if k not in pyautogui.KEYBOARD_KEYS]
    if wrong or not parts:
        raise ValueError(f"There is no key called {wrong[0] if wrong else 'that'}")
    pyautogui.press(parts[0]) if len(parts) == 1 else pyautogui.hotkey(*parts, interval=0.02)
