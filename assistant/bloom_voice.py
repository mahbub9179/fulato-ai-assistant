"""Small judges for the live voice: is that the person or the loudspeaker, and is that a command already."""
from __future__ import annotations

import re
import time

import numpy as np


class EchoGate:
    """While Bloom talks, the microphone hears Bloom too. This learns how loud that is in the first moments; only
    something clearly louder, for a while, is a person who wants to get a word in."""
    LEARN = 0.45
    NEED = 4          # blocks of 40 ms

    def __init__(self) -> None:
        self.began = 0.0
        self.peak = 0.0
        self.loud = 0

    def rest(self) -> None:
        self.began, self.peak, self.loud = 0.0, 0.0, 0

    def person(self, rms: float, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if not self.began:
            self.began = now
        if now - self.began < self.LEARN:
            self.peak = max(self.peak, rms)
            return False
        if rms > max(0.035, self.peak * 2.2):
            self.loud += 1
        else:
            self.loud = 0
            self.peak = max(self.peak * 0.998, rms)
        return self.loud >= self.NEED


class MicLevel:
    """Brings a quiet microphone to a good level without changing it in the middle of a word. Loud voices stay as they are.
    The noise of the room is learned in the pauses only, never from the voice."""
    GOOD = 0.10       # how loud speech should be (rms)
    MOST = 6.0

    def __init__(self) -> None:
        self.noise, self.voice, self.gain = 0.003, 0.0, 1.0

    @property
    def threshold(self) -> float:
        return max(0.004, self.noise * 3.2)

    def hears(self, rms: float) -> bool:
        return rms > self.threshold

    def learn(self, rms: float) -> None:
        """One block of 40 ms while Bloom is silent."""
        # down at once, up very slowly: a long sentence must not count as noise
        self.noise = self.noise * 0.8 + rms * 0.2 if rms < self.noise else min(0.02, self.noise * 1.004)
        if self.hears(rms):
            self.voice = max(rms, self.voice * 0.995)

    def apply(self, x):
        want = 1.0
        if self.voice:
            want = min(self.MOST, max(1.0, self.GOOD / self.voice), max(1.0, 0.02 / max(self.noise, 1e-4)))
        new = self.gain + (want - self.gain) * 0.15
        top = float(np.max(np.abs(x))) if len(x) else 0.0
        if top * max(new, self.gain) > 0.97:   # never cut the tops off
            new = max(1.0, 0.97 / top)
            self.gain = min(self.gain, new)
        out = x * np.linspace(self.gain, new, len(x), dtype=np.float32)
        self.gain = new
        return np.clip(out, -1.0, 1.0)


class EarlyStart:
    """Opens an app or page while the sentence is still being spoken. Only for commands that hurt nobody when the
    sentence goes on differently, and only when the words have stood still for a moment."""
    STILL = 0.35

    def __init__(self, parse) -> None:
        self.parse = parse
        self.reset()
        self.ran: list[tuple[float, str, str]] = []

    def reset(self) -> None:
        self.text, self.at, self.used = "", 0.0, False

    def feed(self, piece: str, now: float | None = None) -> None:
        self.text = f"{self.text}{piece}"
        self.at = time.monotonic() if now is None else now

    def due(self, wake_name: str = "", now: float | None = None):
        now = time.monotonic() if now is None else now
        if self.used or not self.text.strip() or now - self.at < self.STILL:
            return None
        text = self.text.strip()
        if wake_name:
            m = re.match(rf"(?i)^\W*(?:hey\s+|ok\s+)?{re.escape(wake_name)}\W+(.+)$", text)
            if not m:
                return None
            text = m.group(1)
        cmds = self.parse(text)
        if not cmds or len(cmds) != 1 or cmds[0].op not in ("open_app", "open_url"):
            return None
        if re.search(r"[?&](?:q|search_query)=", str(cmds[0].args.get("url") or "")):
            return None  # where to search depends on what is open: that has to be thought about
        self.used = True
        c = cmds[0]
        self.ran = [r for r in self.ran if now - r[0] < 12] + [(now, c.op, self._key(c.op, c.args))]
        return c

    @staticmethod
    def _key(op: str, args: dict) -> str:
        v = str(args.get("app") or args.get("url") or "").lower()
        return re.sub(r"^https?://(www\.)?|/+$", "", v)

    def already(self, op: str, args: dict, now: float | None = None) -> bool:
        """The voice model asks for the same thing a moment later: it is there already."""
        now = time.monotonic() if now is None else now
        want = self._key(op, args)
        words = set(re.findall(r"\w{3,}", want)) - {"com", "https", "www", "web", "search", "results", "search_query"}
        for at, _op, key in self.ran:
            if now - at < 12 and (key == want or words & set(re.findall(r"\w{3,}", key))):
                return True
        return False
