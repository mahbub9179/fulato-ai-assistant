"""Show Bloom a task once, and it can do it again.

What is kept is which button was pressed in which program, by its name, not where it was. So it still works when the
window is somewhere else. Passwords and long numbers, as on a bank card, are never written down: at that place Bloom
stops and lets the person type."""
from __future__ import annotations

import logging
import queue
import re
import threading
import time

from . import screen_map
from .bloom_screen import ScreenWork

log = logging.getLogger("assistant.bloom_learn")

LIMIT = 15 * 60
_NUMBER = re.compile(r"^[\d \-]{12,23}$")
_NAMED = {"enter": "enter", "tab": "tab", "esc": "escape", "delete": "delete", "up": "up", "down": "down", "left": "left",
          "right": "right", "page_up": "pageup", "page_down": "pagedown", "home": "home", "end": "end",
          **{f"f{i}": f"f{i}" for i in range(1, 13)}}
_MODS = {"ctrl": "ctrl", "ctrl_l": "ctrl", "ctrl_r": "ctrl", "alt": "alt", "alt_l": "alt", "cmd": "win", "cmd_l": "win", "cmd_r": "win"}


def secret(text: str) -> bool:
    return bool(_NUMBER.match(text.strip())) and sum(c.isdigit() for c in text) >= 12


class Recorder:
    """Listens to mouse and keyboard. `feed` is the same for tests and for the real thing."""

    def __init__(self, name: str, smap=screen_map) -> None:
        self.name, self.smap = name, smap
        self.steps: list[dict] = []
        self._text = ""
        self._hidden = False
        self._mods: set[str] = set()
        self._q: queue.Queue = queue.Queue()
        self._listeners: list = []
        self._worker: threading.Thread | None = None
        self.began = time.monotonic()

    def start(self) -> None:
        from pynput import keyboard, mouse
        self._worker = threading.Thread(target=self._work, daemon=True, name="bloom-learn")
        self._worker.start()

        def click(x, y, button, pressed):
            if pressed:
                self._q.put(("click", x, y, button.name, time.monotonic()))

        def key(k, down):
            name = getattr(k, "name", None)
            char = getattr(k, "char", None)
            vk = getattr(k, "vk", None)
            self._q.put(("key", name, char, vk, down))
        self._listeners = [mouse.Listener(on_click=click), keyboard.Listener(on_press=lambda k: key(k, True), on_release=lambda k: key(k, False))]
        for li in self._listeners:
            li.start()

    def _work(self) -> None:
        while True:
            e = self._q.get()
            if e is None:
                return
            if time.monotonic() - self.began > LIMIT:
                continue
            try:
                self.feed(*e)
            except Exception:
                log.exception("bloom learn")

    def stop(self) -> list[dict]:
        for li in self._listeners:
            li.stop()
        if self._worker:
            self._q.put(None)
            self._worker.join(5)
        self._flush()
        return self.steps

    def _where(self) -> dict:
        h = self.smap.foreground()
        return {"program": self.smap.window_program(h), "window": self.smap.window_title(h)[:120]}

    def _flush(self) -> None:
        text, self._text = self._text, ""
        if self._hidden:
            self._hidden = False
            self.steps.append({"do": "private", **self._where()})
        elif text:
            self.steps.append({"do": "private" if secret(text) else "type", **({} if secret(text) else {"text": text}), **self._where()})

    def feed(self, kind: str, *a) -> None:
        if kind == "click":
            x, y, button, at = a
            it = self.smap.at(x, y)
            w = self._where()
            self._flush()
            if "fulato bloom" in w["window"].lower() or (it and it.name.lower().startswith("fulato bloom")):
                return  # its own flower
            l, t, r, b = self.smap.window_rect()
            step = {"do": "right_click" if button == "right" else "click", "name": it.name if it else "", "kind": it.kind if it else "",
                    "id": it.auto_id if it else "", "at": [round((x - l) / max(1, r - l), 4), round((y - t) / max(1, b - t), 4)], **w}
            last = self.steps[-1] if self.steps else None
            if last and last["do"] == "click" and last.get("name") == step["name"] and at - last.get("_t", 0) < 0.5:
                last["do"] = "double_click"
                return
            self.steps.append({**step, "_t": at})
            return
        name, char, vk, down = a
        if name in _MODS:
            (self._mods.add if down else self._mods.discard)(_MODS[name])
            return
        if not down or name in ("shift", "shift_l", "shift_r", "caps_lock", "alt_gr"):
            return
        if self._mods and "alt_gr" != name:
            key = _NAMED.get(name or "", "") or (chr(vk).lower() if vk and (48 <= vk <= 57 or 65 <= vk <= 90) else "")
            if key:
                self._flush()
                self.steps.append({"do": "press", "keys": "+".join([*sorted(self._mods), key]), **self._where()})
            return
        if name == "space" or char:
            if not self._text and not self._hidden:
                f = self.smap.focused()
                self._hidden = bool(f and f[0].password)
            if not self._hidden:
                self._text += " " if name == "space" else char
        elif name == "backspace" and (self._text or self._hidden):
            self._text = self._text[:-1]
        elif key := _NAMED.get(name or "") or ("backspace" if name == "backspace" else ""):
            self._flush()
            self.steps.append({"do": "press", "keys": key, **self._where()})


def tidy(steps: list[dict]) -> list[dict]:
    return [{k: v for k, v in s.items() if not k.startswith("_")} for s in steps]


def changed(text: str, changes: str) -> str:
    for part in re.split(r"[;\n]", changes or ""):
        old, arrow, new = part.partition("=>")
        if arrow and old.strip():
            text = re.sub(re.escape(old.strip().strip('"')), lambda m: new.strip().strip('"'), text, flags=re.I)
    return text


def replay(lesson: dict, changes: str, work: ScreenWork, command, open_app, focus) -> str:
    """Does the steps again. `command(op, args)` makes one for `work`. What is not found by name is looked for by the
    model that sees the screen; when that does not help either, it stops and says where."""
    w, job, smap = work.w, work.job, work.w.smap
    program = ""
    steps = lesson["steps"]
    for n, s in enumerate(steps, 1):
        job.check()
        for extra in job.take_notes():
            changes = f"{changes};{extra}" if "=>" in extra else changes
        if s.get("program") and s["program"] != program:
            program = s["program"]
            if smap.window_program() != program and not focus(s):
                open_app(s)
            end = time.monotonic() + 8
            while smap.window_program() != program and time.monotonic() < end:
                job.check()
                w.sleep(0.15)
            if smap.window_program() != program:
                return f"I could not open {program}. I stopped at step {n} of {len(steps)}."
        work.frame = w.capture()
        if s["do"] == "private":
            if not job.ask("Type this yourself, it is private. Say yes when it is done."):
                return f"I stopped at step {n} of {len(steps)}, where your private text goes."
            continue
        if s["do"] == "type":
            no = work._do(command("type", {"text": changed(s["text"], changes)}))
        elif s["do"] == "press":
            no = work._do(command("press", {"keys": s["keys"]}))
        else:
            no = _click(work, s, changed(s.get("name") or "", changes), command)
        if no:
            return f"{no} (step {n} of {len(steps)})"
    return f'Done: "{lesson["name"]}".'


def _click(work: ScreenWork, s: dict, name: str, command) -> str | None:
    w, job = work.w, work.job
    end = time.monotonic() + (5 if name else 0.5)
    it = None
    while True:
        job.check()
        found = w.smap.items()
        if s.get("id") and name == s.get("name"):
            it = next((i for i in found if i.auto_id == s["id"] and i.kind == s.get("kind") and (not name or i.name == name)), None)
        it = it or w.smap.find(name, found, s.get("kind") or "")
        if it or time.monotonic() > end:
            break
        w.sleep(0.2)
    if it:
        work.items = [it]
        return work._do(command(s["do"], {"n": 1, "name": name}))
    if not name:  # a thing without a name, like a place in a picture: the same spot of the window
        l, t, r, b = w.smap.window_rect()
        f, (px, py) = work.frame, s["at"]
        x, y = l + px * (r - l), t + py * (b - t)
        work.items = []
        return work._do(command(s["do"], {"x": (x - f.left) / max(1, f.orig_width - 1) * 1000, "y": (y - f.top) / max(1, f.orig_height - 1) * 1000}))
    sub = ScreenWork(f'Press "{name}" once in this window, then done. Nothing else.', job, w)
    sub.turns = 4
    try:
        out = sub.run()
    except RuntimeError:
        out = ""
    return None if sub.n and not sub.idle else f'I did not find "{name}". {out}'.strip()
