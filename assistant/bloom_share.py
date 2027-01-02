"""Files between this PC and the phone. Nothing leaves the connection the two already have."""
from __future__ import annotations

import re
import threading
import time
import uuid
from pathlib import Path

LIMIT = 500_000_000
KEEP = 24 * 3600
_out: dict[str, dict] = {}
_acks: dict[str, tuple[threading.Event, list]] = {}
_lock = threading.Lock()


def find(path: str) -> Path | None:
    """A full path, or a name in the usual folders, newest first when several fit."""
    p = Path(path.strip().strip('"')).expanduser()
    if p.is_file():
        return p
    want = p.name.lower()
    if not want:
        return None
    hits = []
    for d in ("Desktop", "Downloads", "Documents", "Pictures", "Videos"):
        root = Path.home() / d
        if root.is_dir():
            hits += [f for f in root.iterdir() if f.is_file() and (f.name.lower() == want or f.stem.lower() == want)]
    return max(hits, key=lambda f: f.stat().st_mtime, default=None)


def offer(p: Path) -> dict:
    if p.stat().st_size > LIMIT:
        raise ValueError(f"{p.name} is larger than 500 MB")
    row = {"id": uuid.uuid4().hex, "name": p.name, "size": p.stat().st_size, "at": time.time(), "path": str(p)}
    with _lock:
        for k in [k for k, v in _out.items() if time.time() - v["at"] > KEEP]:
            del _out[k]
        _out[row["id"]] = row
    return public(row)


def public(row: dict) -> dict:
    return {k: v for k, v in row.items() if k != "path"}


def waiting() -> list[dict]:
    with _lock:
        return [public(r) for r in sorted(_out.values(), key=lambda r: -r["at"]) if time.time() - r["at"] < KEEP and Path(r["path"]).is_file()]


def path_of(fid: str) -> Path | None:
    with _lock:
        r = _out.get(fid)
    p = Path(r["path"]) if r else None
    return p if p and p.is_file() else None


def place_for(name: str) -> Path:
    """Where a file from the phone goes. Never over another one, and never outside the folder."""
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(name.replace("\\", "/")).name).strip(". ") or "file"
    if re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", clean):
        clean = "_" + clean
    d = Path.home() / "Downloads" / "From my phone"
    d.mkdir(parents=True, exist_ok=True)
    p, n = d / clean[-150:], 2
    while p.exists():
        p = d / f"{Path(clean[-150:]).stem} ({n}){Path(clean).suffix}"
        n += 1
    return p


def expect() -> str:
    tid = uuid.uuid4().hex[:12]
    with _lock:
        _acks[tid] = (threading.Event(), [])
    return tid


def ack(tid: str, text: str) -> bool:
    with _lock:
        a = _acks.get(tid)
    if not a:
        return False
    a[1].append(text[:600])
    a[0].set()
    return True


def wait(tid: str, seconds: float, stop: threading.Event | None = None) -> str:
    a = _acks.get(tid)
    end = time.monotonic() + seconds
    while a and time.monotonic() < end and not a[0].wait(0.1):
        if stop and stop.is_set():
            break
    with _lock:
        _acks.pop(tid, None)
    return a[1][-1] if a and a[1] else ""
