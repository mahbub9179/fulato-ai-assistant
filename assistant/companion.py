"""Companion: the assistant talks on its own like a friend.

- Greets at start-up and when the part of the day changes (morning, afternoon, evening).
- Now and then checks in: asks how things are going, offers help, tells a short story or joke.
- Screen helper (optional): every few minutes, while the user is working, it looks at the screen with the
  local vision model and speaks up only if it sees a clear mistake or a much better way.
Everything runs locally; nothing is sent anywhere. Quiet while the user is talking or at night.
"""
from __future__ import annotations

import ctypes
import datetime as dt
import hashlib
import io
import logging
import random
import threading
import time

log = logging.getLogger("assistant.companion")


def idle_seconds() -> float:
    """Seconds since the last keyboard or mouse input on this PC."""
    class LII(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    lii = LII(); lii.cbSize = ctypes.sizeof(LII)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    return (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) / 1000.0


def part_of_day(h: int) -> str:
    return "morning" if 5 <= h < 12 else "afternoon" if h < 17 else "evening" if h < 22 else "night"


class Companion:
    def __init__(self, asst):
        self.a = asst
        self.greeted: set[str] = set()
        self.next_chat = time.time() + 20 * 60
        self.next_screen = time.time() + 5 * 60
        self.last_shot = ""

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True, name="companion").start()

    # ── settings ────────────────────────────────────────────────────────────
    @property
    def cfg(self) -> dict:
        return self.a.cfg

    def _quiet(self) -> bool:
        h = dt.datetime.now().hour
        return h >= 23 or h < 7

    def _busy(self) -> bool:
        a = self.a
        return a._lock.locked() or not a.pc_queue.empty() or time.time() - a.last_active < 120

    # ── loop ────────────────────────────────────────────────────────────────
    def _loop(self) -> None:
        self.a.ready.wait()
        time.sleep(3)
        while True:
            try:
                self._tick()
            except Exception:
                log.exception("companion tick failed")
            time.sleep(30)

    def _tick(self) -> None:
        companion = self.cfg.get("companion", False)
        if not (companion or self.cfg.get("screen_helper", False)) or not self.a.speaker:
            return
        now = dt.datetime.now()
        part = part_of_day(now.hour)
        key = f"{now:%Y-%m-%d}-{part}"
        if companion and key not in self.greeted and part != "night" and not self._busy():
            self.greeted.add(key)
            self._speak(f"It is {now:%A, %I:%M %p} ({part}). Greet the user warmly for the {part} by name, "
                        "say one short caring or funny line that fits the time, and ask what they are doing or "
                        "if you can help with anything today.")
            self.next_chat = time.time() + self._gap()
            return
        if self._quiet() or self._busy():
            return
        if self.cfg.get("screen_helper", False) and time.time() >= self.next_screen:
            self.next_screen = time.time() + max(3, int(self.cfg.get("screen_minutes", 8))) * 60
            if idle_seconds() < 90:  # only while the user is actually working
                self._watch_screen()
                return
        if companion and time.time() >= self.next_chat and idle_seconds() < 15 * 60:
            self.next_chat = time.time() + self._gap()
            kind = random.choice([
                "Check in like a close friend: ask what they are working on and whether you can help.",
                "Ask if there is any task, reminder or plan you can take care of for them right now.",
                "Tell a very short, funny or heart-warming story (3-4 sentences) and laugh a little at the end.",
                "Share one surprising, useful fact or tip that fits the time of day, with some feeling.",
                "Gently remind them to drink water, stretch or rest their eyes, in a playful way.",
            ])
            self._speak(f"It is {now:%I:%M %p}. {kind}")

    def _gap(self) -> float:
        m = max(10, int(self.cfg.get("companion_minutes", 60)))
        return m * 60 * random.uniform(0.75, 1.3)

    # ── actions ─────────────────────────────────────────────────────────────
    def _speak(self, instruction: str) -> None:
        text = self.a.brain.spontaneous(instruction)
        if text:
            self.a.hub.emit("reply", text=text, source="companion")
            self.a.say_pc(text)

    def _watch_screen(self) -> None:
        import mss
        from PIL import Image
        with mss.mss() as s:
            g = s.grab(s.monitors[1])
            img = Image.frombytes("RGB", g.size, g.rgb)
        small = img.resize((32, 18)).convert("L").tobytes()
        h = hashlib.md5(bytes(b // 32 for b in small)).hexdigest()
        if h == self.last_shot:
            return  # nothing changed on screen
        self.last_shot = h
        img.thumbnail((1600, 1600))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        tip = self.a.brain.screen_tip(buf.getvalue())
        if tip:
            self.a.hub.emit("reply", text=tip, source="screen-helper")
            self.a.say_pc(tip)
