"""Bloom for the ears: short sounds, a voice that needs no internet, and a key that starts Bloom from anywhere.

Nobody should have to look at the screen to know whether Bloom listens, works or has lost the line."""
from __future__ import annotations

import ctypes
import io
import logging
import os
import queue
import threading
import time
import wave

import numpy as np

log = logging.getLogger("assistant.bloom_aloud")

KEY_NAME = "Control, Alt, B"
RATE = 22050
# (pitch, seconds) one after the other; quiet, so the microphone does not take them for speech
TONES = {"on": ((523, .08), (784, .12)), "off": ((784, .08), (523, .12)), "work": ((392, .03),),
         "failed": ((220, .14), (185, .2)), "ask": ((659, .09), (659, .09))}
LOUD = {"work": 0.05}


def tone(name: str) -> bytes:
    """A small WAV. Soft edges, so nothing clicks."""
    parts = []
    for hz, sec in TONES[name]:
        t = np.arange(int(RATE * sec)) / RATE
        edge = np.minimum(1, np.minimum(t, sec - t) / 0.012).clip(0)
        parts += [np.sin(2 * np.pi * hz * t) * edge * LOUD.get(name, 0.16), np.zeros(int(RATE * 0.03))]
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.concatenate(parts) * 32767).astype(np.int16).tobytes())
    return out.getvalue()


class _Mouth:
    """One thread for the sounds and the voice of Windows."""

    def __init__(self) -> None:
        self.q: queue.Queue = queue.Queue()
        self.voice = None
        threading.Thread(target=self._run, daemon=True, name="bloom-aloud").start()

    def _run(self) -> None:
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            self.voice = comtypes.client.CreateObject("SAPI.SpVoice")
        except Exception as e:
            log.info("Windows has no voice here: %s", e)
        while True:
            kind, what = self.q.get()
            try:
                if kind == "sound":
                    import winsound
                    winsound.PlaySound(tone(what), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
                elif self.voice is not None:
                    self.voice.Speak(what, 1 | 2 | 16)  # at once, instead of the last sentence, as plain text
            except Exception as e:
                log.debug("aloud: %s", e)


_mouth: _Mouth | None = None
_lock = threading.Lock()


def _put(kind: str, what: str) -> None:
    global _mouth
    if os.name != "nt":
        return
    with _lock:
        _mouth = _mouth or _Mouth()
    _mouth.q.put((kind, what))


def sound(name: str) -> None:
    _put("sound", name)


def say(text: str) -> None:
    """For what the live voice cannot say: it is not connected yet, or not any more."""
    if text := " ".join((text or "").split())[:400]:
        _put("say", text)


def screen_reader() -> bool:
    """True while NVDA, JAWS or another screen reader runs. It already says which window is in front."""
    if os.name != "nt":
        return False
    on = ctypes.c_int()
    ctypes.windll.user32.SystemParametersInfoW(70, 0, ctypes.byref(on), 0)
    return bool(on.value)


def caps_lock() -> bool:
    return os.name == "nt" and bool(ctypes.windll.user32.GetKeyState(0x14) & 1)


def on_key(then) -> threading.Thread | None:
    """Calls `then` whenever Ctrl+Alt+B is pressed, whatever program is in front."""
    if os.name != "nt":
        return None

    def run():
        from ctypes import wintypes
        u = ctypes.windll.user32
        if not u.RegisterHotKey(None, 1, 0x0001 | 0x0002 | 0x4000, ord("B")):
            log.info("Ctrl+Alt+B belongs to another program")
            return
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:
                try:
                    then()
                except Exception:
                    log.exception("the Bloom key")
    t = threading.Thread(target=run, daemon=True, name="bloom-key")
    t.start()
    return t


class Company:
    """Keeps a person who cannot see the screen informed while nothing is said: a soft tick while Bloom works, and a
    word when another window comes to the front by itself."""
    TICK = 3.0

    def __init__(self, listening, jobs, talking, front, tell, sounds=sound) -> None:
        self.listening, self.jobs, self.talking, self.front, self.tell, self.sounds = listening, jobs, talking, front, tell, sounds
        self.known, self.new, self.since, self.ticked, self.worked = None, None, 0.0, 0.0, 0.0

    def step(self, now: float) -> None:
        if not self.listening():
            self.known = None
            return
        jobs = self.jobs()
        busy = [j for j in jobs if j.state != "asking"]
        if jobs:
            self.worked = now
        if busy and not self.talking() and time.time() - min(j.began for j in busy) > 2 and now - self.ticked > self.TICK:
            self.ticked = now
            self.sounds("work")
        here = self.front()
        if self.known is None or now - self.worked < 3:  # Bloom did that itself and says so
            self.known = self.new = here
            return
        if here != self.new:
            self.new, self.since = here, now
        elif here != self.known and now - self.since > 0.8:
            self.known = here
            if here[1]:
                self.tell(here)

    def run(self, ended: threading.Event) -> None:
        while not ended.wait(0.3):
            try:
                self.step(time.monotonic())
            except Exception as e:
                log.debug("company: %s", e)
