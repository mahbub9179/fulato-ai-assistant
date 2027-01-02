"""Typing the way a person at the keyboard does it: a correction takes the place of what was wrong, and nothing is written
twice because a call came twice."""
from __future__ import annotations

import time
from dataclasses import dataclass

from . import bloom_gate, bloom_hands, screen_map

SHELLS = ("powershell", "pwsh", "cmd.exe", "command prompt")   # here Esc empties the line
HEARD = {"3d": "cd", "c d": "cd", "see d": "cd", "c.d.": "cd"}  # what "cd" sounds like, and never a command
HINT = ("\nThis is a terminal: what the person dictates here are commands. Short sounds are command names (cd, ls, dir, git, npm, pip), "
        "single letters are letters; 'see dee' is cd, never 3D. Press Enter only when they say so.")


@dataclass
class Last:
    text: str
    window: int
    entered: bool
    at: float
    touched: bool = False   # a key or a click of Bloom came after it


class Typing:
    def __init__(self, heard_since=lambda t: "", smap=screen_map, hands=bloom_hands, clock=time.monotonic) -> None:
        self.heard_since, self.smap, self.hands, self.clock = heard_since, smap, hands, clock
        self.last: Last | None = None

    # ── where ───────────────────────────────────────────────────────────────
    def terminal(self) -> bool:
        h = self.smap.foreground()
        return self.smap.window_program(h) in bloom_gate.TERMINALS

    def shell(self) -> bool:
        h = self.smap.foreground()
        name = f"{self.smap.window_program(h)} {self.smap.window_title(h)}".lower()
        return self.terminal() and (any(s in name for s in SHELLS) or self.smap.window_program(h) == "cmd")

    def touched(self) -> None:
        if self.last:
            self.last.touched = True

    def wrote(self, text: str, entered: bool) -> None:
        self.last = Last(text, self.smap.foreground(), entered, self.clock())

    def mean(self, text: str) -> str:
        """A command that was misheard, in a terminal only."""
        return HEARD.get(text.strip().lower(), text) if self.terminal() else text

    # ── twice ───────────────────────────────────────────────────────────────
    def twice(self, text: str) -> bool:
        """The same text again, although the person did not ask for it again."""
        p = self.last
        if not p or p.window != self.smap.foreground() or p.text.strip() != text.strip() or p.touched and not p.entered:
            return False
        ago = self.clock() - p.at
        # the words of the order itself often arrive a moment after the call, so they do not count as new ones
        again = ago < 6 or ago < 30 and not self.heard_since(p.at + 1.5)
        if again:
            p.at = self.clock()
        return again

    # ── instead ─────────────────────────────────────────────────────────────
    def _field(self) -> str | None:
        f = None if self.terminal() else self.smap.focused()
        return f[1].replace("\r\n", "\n").replace("\r", "\n") if f and not f[0].password and f[0].kind in ("Edit", "Document", "ComboBox") else None

    def take_back(self) -> str:
        """Removes what Bloom wrote last. Returns why not, or nothing."""
        if self.shell():
            self.hands.keys("esc")
            time.sleep(0.05)
            return ""
        p = self.last
        if not p or p.window != self.smap.foreground():
            return ("NOT DONE: I wrote nothing in this window before, so I do not know what to replace. Mark the wrong text first, "
                    "for example with press_key ctrl+a when all of the field is wrong, then type_text with how=add.")
        now = self._field()
        if now is None:
            if p.entered:
                return ""            # sent or run already: there is nothing left to take back
            if p.touched:
                return "NOT DONE: I cannot see whether the cursor still stands behind the wrong text. Remove it with press_key first."
            self._back(len(p.text))
            return ""
        body = now.rstrip("\n ")
        wrong = p.text.replace("\r\n", "\n").rstrip("\n ")
        if not body.endswith(wrong):
            return "" if p.entered or not body else ("NOT DONE: the text I wrote is not at the end of this field any more. Nothing was "
                                                     "removed. Look with read_aloud(what=field).")
        keep = len(body) - len(wrong)
        if p.touched:
            self.hands.keys("ctrl+end")
        self._back(len(now) - keep)
        for _ in range(12):          # some scripts need more, some fewer, presses than they have signs
            left = self._field()
            if left is None or len(left.rstrip("\n")) <= len(now[:keep].rstrip("\n")):
                break
            self._back(1)
        return ""

    def _back(self, n: int) -> None:
        for i in range(0, n, 20):
            self.hands._send_keys([(0x08, 0, f) for _ in range(min(20, n - i)) for f in (0, 2)])
            time.sleep(0.02)
        time.sleep(0.05)
