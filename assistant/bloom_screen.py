"""Bloom at work on the screen: look, decide, act, and check that it really happened.

After every action the screen is compared with how it was. A press that changed nothing is tried the other way Windows
offers, and the model is told, so it does not repeat what did not work or report something that is not there. Sending,
deleting and paying are asked about first."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from . import bloom_gate, bloom_typing, screen_map
from .bloom_hands import Hands, TookOver
from .bloom_jobs import Job

log = logging.getLogger("assistant.bloom_screen")

TURNS = 24
NO_LUCK = 4      # turns in a row without any effect
SILENT = {"ctrl+c", "ctrl+s", "volumeup", "volumedown", "volumemute", "playpause", "nexttrack", "prevtrack", "shift", "ctrl"}  # they show nothing
NEAR = 14        # a press this close to a button was meant for it


def look(left: int, top: int, width: int, height: int):
    """A small grey picture to compare with."""
    import mss
    import numpy as np
    with mss.mss() as s:
        raw = s.grab({"left": left, "top": top, "width": width, "height": height})
    a = np.frombuffer(raw.raw, dtype=np.uint8).reshape(raw.height, raw.width, 4)
    sy, sx = max(1, raw.height // 180), max(1, raw.width // 320)
    a = a[: raw.height // sy * sy, : raw.width // sx * sx, :3].astype(np.float32).mean(axis=2)
    return a.reshape(a.shape[0] // sy, sy, a.shape[1] // sx, sx).mean(axis=(1, 3))


def differs(a, b) -> float:
    """How much of the picture changed, in parts of a thousand."""
    if a is None or b is None or a.shape != b.shape:
        return 1000.0
    return float((abs(a - b) > 6).mean() * 1000)


@dataclass
class World:
    """Everything outside: the real one is put together in screen_pilot, tests bring their own."""
    capture: Callable[[], Any]
    think: Callable[[str, Any, list[str], str], str]
    parse: Callable[[str], list]
    other: Callable[[Any, Any], Any]          # open an app or page, wait, run a tool
    hands: Hands
    smap: Any = screen_map
    look: Callable = look
    keys: Callable[[str], None] = lambda k: None
    write: Callable[[str, bool], None] = lambda t, chat: None
    mine: Callable[[str], bool] = lambda t: True   # Bloom wrote this text itself
    step: Callable[[dict], None] = lambda s: None
    ask_first: bool = True
    sleep: Callable[[float], None] = time.sleep
    extra: dict = field(default_factory=dict)


class ScreenWork:
    def __init__(self, task: str, job: Job, world: World) -> None:
        self.task, self.job, self.w = task, job, world
        self.history: list[str] = []
        self.idle = 0
        self.items: list[screen_map.Item] = []
        self.frame: Any = None
        self.n = 0
        self.typed = ""
        self.brisk = False  # go on as soon as something changed; the next step waits for what it needs itself
        self.to = ""   # the person a message is for, when that is known
        self.sent = self.asked_unsent = False
        self.sent_texts: list[str] = []  # what has gone out in this task
        self.turns = TURNS

    # ── looking ─────────────────────────────────────────────────────────────
    def _area(self) -> tuple[int, int, int, int]:
        f = self.frame
        return f.left, f.top, f.orig_width, f.orig_height

    def settle(self, before=None, longest: float = 1.4):
        """Waits until the screen stands still, as short as possible. Returns the picture then."""
        end = time.monotonic() + longest
        last = self.w.look(*self._area())
        self.w.sleep(0.07)
        began = time.monotonic()
        while time.monotonic() < end:
            self.job.check()
            now = self.w.look(*self._area())
            if self.brisk and before is not None and differs(before, now) >= 0.4:
                return now
            calm = differs(last, now) < 1.0
            # nothing yet: a slow program gets a little longer before "nothing happened"
            if calm and (before is None or differs(before, now) >= 0.4 or time.monotonic() - began > 0.55):
                return now
            last = now
            self.w.sleep(0.06)
        return last

    # ── the loop ────────────────────────────────────────────────────────────
    def run(self) -> str:
        waits = 0
        for _ in range(self.turns):
            self.job.check()
            for extra in self.job.take_notes():
                self.task += f"\nThe person now says: {extra}"
                self.history.append(f'The person said: "{extra}". Follow that from here on.')
                self.idle = 0
            self._front()
            self.frame = self.w.capture()
            found = self.w.smap.items()
            text, self.items = self.w.smap.listing(found, *self._area())
            reply = self.w.think(self.task, self.frame, self.history, text)
            self.job.check()
            if self.job.notes:
                continue  # the person just changed the task: think again with that
            cmds = self.w.parse(reply)
            if not cmds:
                return " ".join(reply.split())[:240] or "I could not find the next step."
            waits = waits + 1 if all(c.op == "wait" for c in cmds) else 0
            if waits >= 2:
                self.history.append("You have waited long enough, nothing more is coming. If the goal is reached answer done, else do the next step.")
            try:
                done = self._turn(cmds)
            except TookOver:
                self.history.append("The person used the mouse in between. Look at the screen as it is now.")
                continue
            if done is not None:
                return done
            if self.idle >= NO_LUCK:
                return "I tried several ways, but the screen did not react. It is not done."
        return "This took more steps than I allow myself. It is not finished."

    def _front(self) -> None:
        """For a moment between two windows none is in front. Looking then would show the wrong monitor and an empty list."""
        end = time.monotonic() + 1.5
        while not self.w.smap.window_title(self.w.smap.foreground()) and time.monotonic() < end:
            self.job.check()
            time.sleep(0.05)

    def _turn(self, cmds: list) -> str | None:
        moved = acted = False
        went_out = len(self.sent_texts)
        for c in cmds:
            self.job.check()
            if c.op == "done":
                if acted and went_out < len(self.sent_texts) and not self.idle:
                    return str(c.args.get("text") or "Sent.")  # sent, and the screen reacted: another look only tempts it to start again
                if acted or self._left_unsent():
                    return None  # said before it could see the result: look once more
                return str(c.args.get("text") or "Done.")
            if c.op == "say":
                continue
            needs_place = c.op in ("click", "double_click", "right_click", "drag", "move")
            if needs_place and moved:
                return None  # the picture these places came from is old
            no = self._do(c)
            acted = True
            if no:
                return no
            moved = moved or c.op in ("click", "double_click", "right_click", "press", "open_url", "open_app", "scroll", "drag", "tool")
        return None

    def _left_unsent(self) -> bool:
        """It wrote something and says it is done, but the Send button was never pressed. Asked about once."""
        if not self.typed or self.sent or self.asked_unsent:
            return False
        b = next((i for i in self.items if i.kind == "Button" and bloom_gate.risk(i.name) == "send"), None)
        if not b:
            return False
        self.asked_unsent = True
        self.history.append(f'NOT SENT: the text is written, but "{b.name[:40]}" was never pressed. If the task was to send it, press that now. '
                            "If it was only to write it, answer done and say that it is not sent yet.")
        return True

    def _note(self, c, label: str, result: str, x: int | None = None, y: int | None = None) -> None:
        self.n += 1
        self.history.append(f"{label}: {result}")
        self.job.note(label)
        s = {"index": self.n, "op": c.op, "label": label, "gate": "allow", "result": result}
        if x is not None and self.frame:
            f = self.frame
            s.update(nx=round((x - f.left) / max(1, f.orig_width), 4), ny=round((y - f.top) / max(1, f.orig_height), 4), x=x, y=y)
        self.w.step(s)

    # ── one action ──────────────────────────────────────────────────────────
    def _place(self, c) -> tuple[int, int, screen_map.Item | None, str]:
        """Where to press and what that is. A number from the list wins over a guessed place."""
        said = str(c.args.get("name") or "")
        n = c.args.get("n")
        if n:
            it = self.items[int(n) - 1] if 1 <= int(n) <= len(self.items) else self.w.smap.find(said, self.items)
            if not it:
                raise LookupError(f"There is no #{n} in the list. Give its place in the picture instead.")
            return *it.center, it, it.name or said
        f = self.frame
        x = int(f.left + max(0.0, min(1000.0, float(c.args["x"]))) / 1000 * max(1, f.orig_width - 1))
        y = int(f.top + max(0.0, min(1000.0, float(c.args["y"]))) / 1000 * max(1, f.orig_height - 1))
        under = [i for i in self.items if i.holds(x, y)]
        if under:
            it = min(under, key=lambda i: (i.right - i.left) * (i.bottom - i.top))
            return x, y, it, it.name or said
        close = min(self.items, key=lambda i: i.far(x, y), default=None)
        if close and close.far(x, y) <= NEAR:
            return *close.center, close, close.name or said
        return x, y, None, said

    def _went_out(self) -> None:
        self.sent = True
        self.sent_texts.append(self.typed)

    def _say_sent(self) -> None:
        what = f'"{self.typed[:60]}"' if self.typed else "It"
        self.history.append(f"SENT: {what} has gone out. An empty field now is normal. Never write or send it again. "
                            "If nothing else of the goal is left, answer done.")

    def _allowed(self, kind: str, name: str, question: str) -> bool:
        if kind in ("send", "pay"):  # every message and every payment is asked about by itself
            again = kind == "send" and self.typed in self.sent_texts
            if again:
                question = f'This was already sent: "{self.typed[:60]}". Send it again?'
            return not (self.w.ask_first or again) or self.job.ask(question)
        return not self.w.ask_first or not kind or self.job.ask(question, f"{kind}:{name.lower()}")

    def _do(self, c) -> str | None:
        """Does one command. A text ends the task with it."""
        if c.op == "click_here":
            x, y = self.w.hands.mouse.pos()
            f = self.frame
            c = type(c)("click", {"x": (x - f.left) / max(1, f.orig_width - 1) * 1000, "y": (y - f.top) / max(1, f.orig_height - 1) * 1000})
        if c.op in ("click", "double_click", "right_click"):
            return self._press(c)
        if c.op == "type":
            return self._type(c)
        if c.op == "press":
            return self._key(c)
        if c.op == "drag":
            f = self.frame

            def at(a, b):
                return int(f.left + a / 1000 * (f.orig_width - 1)), int(f.top + b / 1000 * (f.orig_height - 1))
            x1, y1 = at(c.args["x1"], c.args["y1"])
            x2, y2 = at(c.args["x2"], c.args["y2"])
            before = self.w.look(*self._area())
            self.w.hands.drag(x1, y1, x2, y2)
            self._note(c, "Dragged", self._outcome(before), x2, y2)
            return None
        if c.op == "move":
            x, y, _it, name = self._place(c)
            self.w.hands.glide(x, y)
            self._note(c, f"Pointed at {name}" if name else "Moved the pointer", "done", x, y)
            return None
        before = self.w.look(*self._area())
        self.w.hands.check()
        out = self.w.other(c, self.frame)
        if c.op == "wait":
            return None
        label = {"scroll": "Scrolled", "open_app": f"Opened {c.args.get('app', '')}", "open_url": "Opened a page"}.get(c.op, c.op)
        self._note(c, label, str(out)[:1500] if c.op == "tool" else self._outcome(before, 2.5 if c.op.startswith("open") else 1.0))
        return None

    def _outcome(self, before, longest: float = 1.4) -> str:
        d = differs(before, self.settle(before, longest))
        if d >= 0.4:
            self.idle = 0
            return "the screen changed"
        self.idle += 1
        return "NOTHING CHANGED on the screen. Do not repeat this; try another way"

    def _press(self, c) -> str | None:
        try:
            x, y, it, name = self._place(c)
        except LookupError as e:
            self.history.append(str(e))
            self.idle += 1
            return None
        label = {"click": "Pressed", "double_click": "Opened", "right_click": "Right-clicked"}[c.op] + (f' "{name[:40]}"' if name else "")
        if c.op != "right_click":
            stated = str(c.args.get("name") or "")
            if it is None:  # not in the list: ask Windows what is there, so a bare place cannot hide a Delete button
                under = self.w.smap.at(x, y)
                name = name or (under.name if under else "")
            kind = bloom_gate.risk(name) or bloom_gate.risk(stated) if not it or it.kind not in ("ListItem", "TreeItem", "DataItem", "Edit", "TabItem") else ""
            if not self._allowed(kind, name or stated, f'Press "{(name or stated)[:60]}"? It will {bloom_gate.SAYS.get(kind, "")}' + (f': "{self.typed[:80]}"' if kind == "send" and self.typed else "") + "."):
                return f'I did not press "{(name or stated)[:60]}". It is ready for you.'
            if kind == "send":
                self._went_out()
        before = self.w.look(*self._area())
        self.w.hands.click(x, y, "right" if c.op == "right_click" else "left", 2 if c.op == "double_click" else 1)
        if self.brisk and it is not None and it.kind in ("Edit", "ComboBox"):
            self.w.sleep(0.05)
            f = self.w.smap.focused()
            if f and f[0].center == it.center:
                self.idle = 0
                self._note(c, label, "the field is ready for typing", x, y)
                return None
        result = self._outcome(before)
        if self.idle and it is not None:
            if it.kind in ("Edit", "ComboBox"):
                f = self.w.smap.focused()
                if f and f[0].center == it.center:
                    self.idle = 0
                    result = "the field is ready for typing"
            elif c.op == "click" and self.w.smap.press(it):
                result = self._outcome(before)
                if not self.idle:
                    result = "the screen changed (pressed directly)"
                else:
                    self.idle -= 1  # one try, two ways
        self._note(c, label, result, x, y)
        if c.op != "right_click" and kind == "send" and not self.idle:
            self._say_sent()
        return None

    def _keep(self, f) -> str | None:
        """Marked text that the person wrote is never removed or written over without a yes, also when asking first is off."""
        if not f or f[0].kind not in ("Edit", "Document") or f[0].password or bloom_gate.SEARCHY.search(f[0].name or ""):
            return None
        marked = " ".join((self.w.smap.selection() or "").split())
        if len(marked) < 30 or self.w.mine(marked):
            return None
        title = self.w.smap.window_title(self.w.smap.foreground())[:50]
        if self.job.ask(f'Remove the text that is marked in {title or "this window"}? I did not write it. It begins with "{marked[:40]}".'):
            return None
        return "I did not remove it: that text was there before. For a new text open a new tab or document first, with ctrl+n or ctrl+t."

    def _type(self, c) -> str | None:
        text = str(c.args.get("text") or "")
        self.w.hands.check()
        f = self.w.smap.focused()
        if f and f[0].password:
            return "This is a password field. Please type it yourself; I do not handle passwords."
        if no := self._keep(f):
            return no
        was = f[1] if f else ""
        chat = self._chat(f)
        self.typed = text
        self.w.write(text, chat)
        self.w.sleep(0.12)
        now = self.w.smap.focused()
        label = f'Typed "{text[:36]}{"…" if len(text) > 36 else ""}"'
        for _ in range(6):
            if not now or not now[1] or bloom_typing.stands(text, now[1]):
                break
            self.w.sleep(0.1)
            now = self.w.smap.focused()
        if now and now[1] and text.strip() and bloom_typing.stands(text, now[1]):
            self.idle = 0
            self._note(c, label, "it stands in the field, letter for letter")
        elif now and now[1] == was and now[0].kind == "Edit":
            self.idle += 1
            self._note(c, label, "the text is NOT in the field. Click the right field first")
        elif now and now[1] and now[0].kind in ("Edit", "Document") and len(now[1]) < 19000 and now[1] != was:
            self._note(c, label, f'NOT EXACT: the field has other letters than ordered. It ends with "{now[1][-80:]}"')
        else:
            self._note(c, label, "done; check the picture")
        return None

    def _chat(self, f) -> bool:
        h = self.w.smap.foreground()
        return bool(self.to) or bloom_gate.enter_sends(self.w.smap.window_program(h), self.w.smap.window_title(h), f[0].name if f else "", "x")

    def _key(self, c) -> str | None:
        keys = str(c.args.get("keys") or "").lower()
        self.w.hands.check()
        sends = False
        if keys in ("enter", "return", "ctrl+enter"):
            f = self.w.smap.focused()
            h = self.w.smap.foreground()
            title, text = self.w.smap.window_title(h), (f[1] if f else "")
            sends = keys == "ctrl+enter" or bool(self.to) or bloom_gate.enter_sends(self.w.smap.window_program(h), title, f[0].name if f else "", text or "x")
            if sends and f and bloom_gate.SEARCHY.search(f[0].name or ""):
                sends = False
            if sends:
                short = " ".join(text.split())[:80]
                q = f'Send to {self.to}: "{short or self.typed[:80]}"?' if self.to else (f'Send "{short}"' if short else "Send the message") + (f" in {title[:50]}?" if title else "?")
                if not self._allowed("send", short or title, q):
                    return "I did not send it. The text is still there for you."
                self._went_out()
            elif self.w.smap.window_program(h) in bloom_gate.TERMINALS and bloom_gate.shell_risk(self.typed):
                if not self._allowed("command", self.typed, f'Run "{self.typed[:80]}"?'):
                    return "I did not run that command. It is still there for you."
        else:
            kind = {"alt+f4": "close", "win+l": "close", "win+r": "command", "shift+delete": "delete", "delete": "delete"}.get(keys, "")
            if kind == "delete":  # in a text it only takes a letter away
                f = self.w.smap.focused()
                kind = "" if f and f[0].kind in ("Edit", "Document") else kind
            if not self._allowed(kind, keys, f"Press {keys}? It can {bloom_gate.SAYS.get(kind, '')}."):
                return f"I did not press {keys}."
        if keys in ("backspace", "delete", "ctrl+x", "shift+delete", "ctrl+v") and (no := self._keep(self.w.smap.focused())):
            return no
        before = self.w.look(*self._area())
        self.w.keys(keys)
        if keys in SILENT:
            self._note(c, f"Pressed {keys}", "done")
            return None
        self._note(c, f"Pressed {keys}", self._outcome(before))
        if sends and not self.idle:
            self._say_sent()
        return None
