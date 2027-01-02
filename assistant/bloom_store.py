"""What Bloom keeps on this PC: its switches, what it did, how to take that back, and what it was shown.

All of it lies in data/bloom. The names of chats go to the live voice when it may see the screen; nothing else is sent."""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import config

log = logging.getLogger("assistant.bloom_store")

OPTIONS = {
    "see": True,           # the live voice gets pictures of the screen while the person talks or Bloom works
    "ask_first": True,     # asks before it sends, deletes or pays
    "mouse_pauses": True,  # the person's hand on the mouse stops Bloom
    "aloud": False,        # for people who do not see the screen: Bloom explains everything in words and sounds
    "offline": False,      # only models on this PC
    "on_camera": False,    # the flower and its drawings are also seen in screen recordings
}
KEEP = 200
_lock = threading.RLock()


def folder() -> Path:
    d = config.DATA / "bloom"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read(name: str, default):
    try:
        return json.loads((folder() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(name: str, data) -> None:
    p = folder() / name
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def options() -> dict:
    with _lock:
        saved = _read("options.json", {})
    now = {k: bool(saved.get(k, v)) for k, v in OPTIONS.items()}
    if now["aloud"]:
        now["ask_first"] = True  # nobody can notice a wrong name or text on the screen in time
    return now


def set_options(new: dict) -> dict:
    with _lock:
        saved = _read("options.json", {})
        _write("options.json", {**{k: bool(saved.get(k, v)) for k, v in OPTIONS.items()},
                                **{k: bool(v) for k, v in (new or {}).items() if k in OPTIONS}})
    return options()


def last_start(new: dict | None = None) -> dict:
    """How Bloom was last started in the app, so that the key on the keyboard starts it the same way."""
    with _lock:
        if new is not None:
            _write("start.json", new)
        return _read("start.json", {})


# ── names the person uses ────────────────────────────────────────────────────
def _whose() -> str:
    from . import tools
    return tools.who()["uid"] or "owner"


def known_names() -> list[str]:
    """Chats that were open or in the list, the last ones first. Each account has its own."""
    with _lock:
        d = _read("names.json", {})
    got = d.get(_whose(), []) if isinstance(d, dict) else []
    return [str(n) for n in got]


def learn_names(new: list[str]) -> None:
    new = [n for n in dict.fromkeys(" ".join(n.split())[:60] for n in new) if 1 < len(n)]
    if not new:
        return
    with _lock:
        d = _read("names.json", {})
        d = d if isinstance(d, dict) else {}
        old = d.get(_whose(), [])
        now = list(dict.fromkeys(new + old))[:150]
        if now != old:
            d[_whose()] = now
            _write("names.json", d)


# ── what it did ──────────────────────────────────────────────────────────────
def add(what: str, steps: list[str], result: str, state: str, undo: list[dict]) -> dict:
    row = {"id": uuid.uuid4().hex[:10], "at": time.time(), "what": what[:300], "steps": [s[:160] for s in steps][-40:],
           "result": result[:500], "state": state, "undo": undo, "undone": False}
    with _lock:
        rows = _read("history.json", [])
        for old in rows[: max(0, len(rows) + 1 - KEEP)]:
            _drop_copies(old)
        _write("history.json", (rows + [row])[-KEEP:])
    return row


def history() -> list[dict]:
    """Newest first, and only whether something can be taken back, not how."""
    with _lock:
        rows = _read("history.json", [])
    return [{**{k: v for k, v in r.items() if k != "undo"}, "can_undo": bool(r.get("undo")) and not r.get("undone")} for r in reversed(rows)]


def clear() -> None:
    with _lock:
        for r in _read("history.json", []):
            _drop_copies(r)
        _write("history.json", [])
        _write("names.json", {})


def _copies() -> Path:
    d = folder() / "before"
    d.mkdir(exist_ok=True)
    return d


def _drop_copies(row: dict) -> None:
    for u in row.get("undo") or []:
        if c := u.get("copy"):
            (_copies() / Path(c).name).unlink(missing_ok=True)


# ── taking it back ───────────────────────────────────────────────────────────
def before_write(p: Path) -> dict:
    """Call before a file is written; the answer is what undoes it."""
    if p.is_file():
        if p.stat().st_size > 50_000_000:
            return {}
        name = uuid.uuid4().hex
        shutil.copy2(p, _copies() / name)
        return {"kind": "write", "path": str(p), "copy": name}
    return {"kind": "made", "path": str(p)}


def undo(row_id: str = "", reopen=None) -> str:
    """Takes back one entry, or the newest that can be."""
    with _lock:
        rows = _read("history.json", [])
        row = next((r for r in reversed(rows) if (r["id"] == row_id if row_id else r.get("undo") and not r.get("undone"))), None)
        if not row:
            return "There is nothing to take back."
        if row.get("undone"):
            return "That was already taken back."
        if not row.get("undo"):
            return "That cannot be taken back."
        did, failed = [], []
        for u in reversed(row["undo"]):
            try:
                did.append(_undo_one(u, reopen))
            except Exception as e:
                log.warning("undo %s: %s", u.get("kind"), e)
                failed.append(str(e)[:140])
        if did:
            row["undone"] = not failed
            _write("history.json", rows)
    return " ".join(did + [f"Not taken back: {f}" for f in failed])


def _undo_one(u: dict, reopen) -> str:
    kind, p = u["kind"], Path(u.get("path") or ".")
    if kind == "made":
        if not p.exists():
            return f"{p.name} was already gone."
        from send2trash import send2trash
        send2trash(str(p))
        return f"{p.name} is in the Recycle Bin."
    if kind == "write":
        src = _copies() / Path(u["copy"]).name
        if not src.is_file():
            raise RuntimeError(f"the earlier {p.name} is no longer kept")
        os.replace(shutil.copy2(src, p.with_name(p.name + ".bloom-undo")), p)
        return f"{p.name} is as it was."
    if kind == "moved":
        src, dst = Path(u["src"]), Path(u["dst"])
        if src.exists():
            raise RuntimeError(f"there is a new {src.name} in the old place")
        src.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(dst), str(src))
        return f"{src.name} is back in its place."
    if kind == "call" and reopen:
        return str(reopen(u["tool"], u["args"]))
    raise RuntimeError("this kind of step cannot be taken back")


# ── what it was shown ────────────────────────────────────────────────────────
def lessons() -> list[dict]:
    with _lock:
        return _read("lessons.json", [])


def lesson(name: str) -> dict | None:
    from .screen_map import _plain
    want = _plain(name)
    rows = lessons()
    exact = next((r for r in rows if r["id"] == name or _plain(r["name"]) == want), None)
    if exact or not want:
        return exact
    ws = set(want.split())
    best = max(rows, key=lambda r: len(ws & set(_plain(r["name"]).split())), default=None)
    return best if best and len(ws & set(_plain(best["name"]).split())) >= max(1, len(set(_plain(best["name"]).split())) * 0.6) else None


def save_lesson(name: str, steps: list[dict]) -> dict:
    row = {"id": uuid.uuid4().hex[:10], "name": " ".join(name.split())[:80], "at": time.time(), "steps": steps[:120]}
    with _lock:
        rows = [r for r in _read("lessons.json", []) if r["name"].lower() != row["name"].lower()]
        _write("lessons.json", rows + [row])
    return row


def delete_lesson(lid: str) -> bool:
    with _lock:
        rows = _read("lessons.json", [])
        left = [r for r in rows if r["id"] != lid]
        if len(left) != len(rows):
            _write("lessons.json", left)
    return len(left) != len(rows)
