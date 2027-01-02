"""What Bloom keeps about work that goes on for days: which folder, what it is for, what was done, what comes next.
Each account has its own. It is a note for going on later, never a copy of the files."""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from rapidfuzz import fuzz

from . import bloom_store

KEEP, LOG = 60, 40


def _all() -> dict:
    d = bloom_store._read("projects.json", {})
    return d if isinstance(d, dict) else {}


def listing() -> list[dict]:
    """The one that was worked on last comes first."""
    with bloom_store._lock:
        rows = _all().get(bloom_store._whose(), [])
    return sorted(rows, key=lambda r: -r.get("at", 0))


def find(name: str = "", folder: str = "") -> dict | None:
    rows = listing()
    if folder:
        want = str(Path(folder).resolve()).lower()
        return next((r for r in rows if r.get("folder", "").lower() == want), None)
    if not name.strip():
        return rows[0] if rows else None
    low = name.strip().lower()
    got = [(max(fuzz.WRatio(low, r["name"].lower()), fuzz.partial_ratio(low, r.get("goal", "").lower()) * 0.85), r) for r in rows]
    best = max(got, key=lambda g: g[0], default=None)
    return best[1] if best and best[0] >= 70 else None


def note(name: str = "", folder: str = "", goal: str = "", done: str = "", next_: str = "", decided: str = "") -> dict:
    """Adds to a project, or begins one."""
    from . import tools
    if any(tools.is_secret_fact(x) for x in (name, goal, done, next_, decided)):
        raise ValueError("Passwords and keys are not written down.")
    folder = str(Path(folder).resolve()) if folder.strip() else ""
    with bloom_store._lock:
        row = find(folder=folder) if folder else None
        row = row or (find(name) if name.strip() or not folder else None)
        if row and folder and row.get("folder") and row["folder"].lower() != folder.lower():
            row = None
        d = _all()
        rows = d.get(bloom_store._whose(), [])
        if row:
            row = next(r for r in rows if r["id"] == row["id"])
        else:
            row = {"id": uuid.uuid4().hex[:10], "name": (name.strip() or Path(folder).name or goal or "Project")[:80], "folder": "", "goal": "", "next": "", "log": [], "decided": []}
            rows.append(row)
        row["at"] = time.time()
        row["folder"] = folder or row["folder"]
        row["goal"] = goal.strip()[:600] or row["goal"]
        row["next"] = next_.strip()[:800] or row["next"]
        if done.strip():
            row["log"] = [*row["log"], {"at": time.time(), "text": done.strip()[:500]}][-LOG:]
        if decided.strip() and decided.strip() not in row["decided"]:
            row["decided"] = [*row["decided"], decided.strip()[:300]][-30:]
        d[bloom_store._whose()] = sorted(rows, key=lambda r: -r["at"])[:KEEP]
        bloom_store._write("projects.json", d)
    return row


def remove(name: str) -> str:
    """Forgets the note. The files of the project stay where they are."""
    row = find(name) if name.strip() else None
    if not row:
        return "There is no such project in my notes."
    with bloom_store._lock:
        d = _all()
        d[bloom_store._whose()] = [r for r in d.get(bloom_store._whose(), []) if r["id"] != row["id"]]
        bloom_store._write("projects.json", d)
    return f"I no longer keep notes about {row['name']}. Its files are still there."


def tell(row: dict, log: int = 8) -> str:
    """One project in words."""
    out = [f"Project {row['name']}" + (f", folder {row['folder']}" + ("" if Path(row["folder"]).is_dir() else " (this folder is gone)") if row.get("folder") else "")]
    for key, word in (("goal", "Goal"), ("next", "Next")):
        if row.get(key):
            out.append(f"{word}: {row[key]}")
    if row.get("decided"):
        out.append("Decided: " + "; ".join(row["decided"][-8:]))
    if row.get("log"):
        out.append("Done:\n" + "\n".join(f"- {time.strftime('%d %b %H:%M', time.localtime(x['at']))}: {x['text']}" for x in row["log"][-log:]))
    return "\n".join(out)
