"""Typing the way a person at the keyboard does it: a correction takes the place of what was wrong, and nothing is written
twice because a call came twice."""
from __future__ import annotations

import time
import re
from dataclasses import dataclass

from . import bloom_gate, bloom_hands, bloom_paste, screen_map

SHELLS = ("powershell", "pwsh", "cmd.exe", "command prompt")   # here Esc empties the line
HEARD = {"3d": "cd", "c d": "cd", "see d": "cd", "c.d.": "cd"}  # what "cd" sounds like, and never a command
HINT = ("\nThis is a terminal: what the person dictates here are commands. Short sounds are command names (cd, ls, dir, git, npm, pip), "
        "single letters are letters; 'see dee' is cd, never 3D. Press Enter only when they say so.")


def plain(text: str) -> str:
    """Programs write the end of a line in their own ways, and some a hard space."""
    return re.sub(r"\r\n|[\r\v\u2028\u2029]", "\n", text or "").replace("\u00a0", " ")


def stands(text: str, field: str) -> bool:
    """Letter for letter, indents too. Empty lines and spaces at the end of a line are counted differently from program to program."""
    a, b = plain(text), plain(field)
    if a in b:
        return True
    if "\n" in a and "\n" in b:
        return "\n".join(x.rstrip() for x in a.split("\n") if x.strip()) in "\n".join(x.rstrip() for x in b.split("\n") if x.strip())
    return " ".join(a.split()) in " ".join(b.split())  # a field of one line


def put(text: str, soft_lines: bool = False, stop=None, smap=screen_map, hands=bloom_hands, paper=bloom_paste) -> None:
    """Writes a text where the keyboard is. In one piece wherever that is possible: nothing is lost, and the program does not add
    its own numbers, brackets, indents or spelling. Key by key in a terminal, for a single plain word, and where pasting does nothing."""
    terminal = smap.window_program(smap.foreground()) in bloom_gate.TERMINALS
    if terminal or re.fullmatch(r"[A-Za-z0-9]{1,24}", text):
        return hands.write(text, soft_lines, stop)
    f = smap.focused()
    was = f[1] if f else None
    try:
        paper.paste(text)
    except OSError:
        return hands.write(text, soft_lines, stop)
    if f is None or f[0].kind not in ("Edit", "Document", "ComboBox"):
        return None
    for _ in range(12):
        time.sleep(0.08)
        now = smap.focused()
        if now is None or now[1] != was:
            return None
    if stands(text, was):      # the same text was marked and replaced by itself
        return None
    return hands.write(text, soft_lines, stop)


def account(text: str) -> str:
    """What was written, in words that leave no doubt about how much of it. A text cut short here would be written a second time."""
    if len(text) <= 80 and "\n" not in text:
        return f'"{text}"'
    lines = [x for x in text.split("\n") if x.strip()]
    return f'the WHOLE text, {len(lines)} line{"s" * (len(lines) != 1)}, from "{lines[0][:40]}" to the end "{lines[-1][-40:]}"' if lines else "empty lines"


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
        self.own: list[str] = []
        self.row = ""            # everything written here in one go, one call after the other

    # ── where ───────────────────────────────────────────────────────────────
    def terminal(self) -> bool:
        h = self.smap.foreground()
        return self.smap.window_program(h) in bloom_gate.TERMINALS

    def shell(self) -> bool:
        h = self.smap.foreground()
        name = f"{self.smap.window_program(h)} {self.smap.window_title(h)}".lower()
        return self.terminal() and (any(s in name for s in SHELLS) or self.smap.window_program(h) == "cmd")

    def mine(self, text: str) -> bool:
        """Bloom wrote all of this itself, so it may remove it. Anything else belongs to the person."""
        left = " ".join(plain(text).split())
        for t in sorted(self.own, key=len, reverse=True):
            left = left.replace(t, " ")
        return not left.strip()

    def touched(self) -> None:
        if self.last:
            self.last.touched = True

    def wrote(self, text: str, entered: bool, instead: bool = False) -> None:
        p, now = self.last, self.smap.foreground()
        self.own = [t for t in [*self.own, " ".join(plain(text).split())] if t][-60:]
        go_on = p and p.window == now and not p.touched and not instead and self.clock() - p.at < 30
        self.row = ((self.row if go_on else "") + text + ("\n" if entered else ""))[-20000:]
        self.last = Last(text, self.smap.foreground(), entered, self.clock())

    def mean(self, text: str) -> str:
        """A command that was misheard, in a terminal only."""
        return HEARD.get(text.strip().lower(), text) if self.terminal() else text

    # ── twice ───────────────────────────────────────────────────────────────
    def twice(self, text: str) -> bool:
        """The same text again, although the person did not ask for it again."""
        p = self.last
        if not p or p.window != self.smap.foreground() or p.touched and not p.entered:
            return False
        new, row = " ".join(text.split()), " ".join(self.row.split())
        part = len(new) >= 8 and " " in new and row.endswith(new)      # the end of it once more
        mine = [x.strip() for x in p.text.split("\n") if x.strip()]
        part = part or len(mine) > 2 and all(x.strip() in mine for x in text.split("\n") if x.strip()) and bool(new)
        if p.text.strip() != text.strip():
            there = self._field()
            if not part or there is not None and not stands(text, there):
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
        if not body[:keep].strip():  # all of the field is wrong
            self.hands.keys("ctrl+a")
            self.hands.keys("delete")
            return ""
        goal = len(now[:keep].rstrip("\n"))
        for _ in range(80):          # one press takes a letter in some scripts, a whole sign in others, so it looks in between
            left = self._field()
            more = len(left.rstrip("\n")) - goal if left is not None else 0
            if more <= 0:
                break
            self._back(more if left[goal:].isascii() else max(1, more // 3))
        return ""

    def _back(self, n: int) -> None:
        for i in range(0, n, 20):
            self.hands._send_keys([(0x08, 0, f) for _ in range(min(20, n - i)) for f in (0, 2)])
            time.sleep(0.02)
        time.sleep(0.05)
