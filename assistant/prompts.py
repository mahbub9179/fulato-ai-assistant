"""Per-account Custom Instructions and Saved Prompt Library for FULATO.

Stores each account's personal instructions (`about_me`, `reply_style`) and
reusable `/slash` prompt templates in `data/prompts/<uid>.json`, strictly
isolated per account.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path

from . import config

_LOCK = threading.Lock()
_MAX_INSTR = 1500
_MAX_PROMPTS = 60


def _dir() -> Path:
    d = config.DATA / "prompts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_uid(uid: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(uid or "default")).strip("._")
    return (clean or "default")[:64]


def _path(uid: str) -> Path:
    return _dir() / f"{_safe_uid(uid)}.json"


def _load(uid: str) -> dict:
    p = _path(uid)
    if not p.is_file():
        return {"about_me": "", "reply_style": "", "prompts": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"about_me": "", "reply_style": "", "prompts": []}
        return {
            "about_me": str(data.get("about_me") or "")[:_MAX_INSTR],
            "reply_style": str(data.get("reply_style") or "")[:_MAX_INSTR],
            "prompts": list(data.get("prompts") or [])[:_MAX_PROMPTS],
        }
    except Exception:
        return {"about_me": "", "reply_style": "", "prompts": []}


def _save(uid: str, data: dict) -> None:
    p = _path(uid)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def get_custom_instructions(uid: str) -> dict:
    with _LOCK:
        d = _load(uid)
    return {"about_me": d["about_me"], "reply_style": d["reply_style"]}


def save_custom_instructions(uid: str, about_me: str, reply_style: str) -> dict:
    a = str(about_me or "").strip()[:_MAX_INSTR]
    r = str(reply_style or "").strip()[:_MAX_INSTR]
    with _LOCK:
        d = _load(uid)
        d["about_me"] = a
        d["reply_style"] = r
        _save(uid, d)
    return {"about_me": a, "reply_style": r}


def instructions_prompt_block(uid: str) -> str:
    """Return a concise system-prompt block for this user's Custom Instructions, or ''."""
    ci = get_custom_instructions(uid)
    parts: list[str] = []
    if ci["about_me"]:
        parts.append(f"About the user: {ci['about_me']}")
    if ci["reply_style"]:
        parts.append(f"Preferred response style: {ci['reply_style']}")
    if not parts:
        return ""
    return "\n- USER CUSTOM INSTRUCTIONS (follow unless they conflict with safety):\n  " + "\n  ".join(parts) + "\n"


def list_prompts(uid: str) -> list[dict]:
    with _LOCK:
        return list(_load(uid)["prompts"])


def save_prompt(uid: str, title: str, body: str, slash: str = "", pid: str = "") -> dict:
    clean_title = str(title or "").strip()[:80]
    clean_body = str(body or "").strip()[:4000]
    if not clean_title or not clean_body:
        raise ValueError("Title and prompt text are required.")
    raw_slash = str(slash or clean_title).strip().lower()
    clean_slash = "/" + re.sub(r"[^a-z0-9_-]+", "", raw_slash.lstrip("/"))[:24]
    if clean_slash == "/":
        clean_slash = "/prompt"

    with _LOCK:
        d = _load(uid)
        items = list(d["prompts"])
        now = int(time.time())
        if pid:
            for item in items:
                if item.get("id") == pid:
                    item.update({"title": clean_title, "slash": clean_slash, "body": clean_body, "updated_at": now})
                    d["prompts"] = items
                    _save(uid, d)
                    return dict(item)
        entry = {
            "id": uuid.uuid4().hex[:10],
            "title": clean_title,
            "slash": clean_slash,
            "body": clean_body,
            "created_at": now,
            "updated_at": now,
        }
        items.insert(0, entry)
        d["prompts"] = items[:_MAX_PROMPTS]
        _save(uid, d)
        return entry


def delete_prompt(uid: str, pid: str) -> bool:
    with _LOCK:
        d = _load(uid)
        before = len(d["prompts"])
        d["prompts"] = [x for x in d["prompts"] if x.get("id") != pid]
        if len(d["prompts"]) == before:
            return False
        _save(uid, d)
        return True
