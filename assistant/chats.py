"""Persistent per-account multi-thread conversation storage.

Each account gets its own isolated JSON ledger under `data/chats/<uid>.json`.
Never stores raw base64 image payloads on disk.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

from . import config

MAX_THREADS = 80
MAX_MESSAGES = 120
MAX_TITLE = 60

_lock = threading.Lock()


def _safe_uid(uid: str) -> str:
    return "".join(c for c in (uid or "owner") if c.isalnum() or c in "-_") or "owner"


def _file(uid: str) -> Path:
    p = config.DATA / "chats" / f"{_safe_uid(uid)}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _auto_title(text: str) -> str:
    clean = " ".join((text or "").strip().split())
    if not clean:
        return "New chat"
    if len(clean) <= 48:
        return clean
    cut = clean[:48].rsplit(" ", 1)[0]
    return (cut if len(cut) >= 18 else clean[:48]).rstrip(" ,.;:-") + "…"


def _clean_title(title: str) -> str:
    clean = " ".join((title or "").strip().split())
    return clean[:MAX_TITLE] if clean else "New chat"


def _load(uid: str) -> dict:
    p = _file(uid)
    default = {"active_id": "", "threads": []}
    if not p.is_file():
        return default
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return default
        threads = raw.get("threads")
        if not isinstance(threads, list):
            threads = []
        valid_threads: list[dict] = []
        for t in threads:
            if not isinstance(t, dict) or not t.get("id"):
                continue
            msgs = t.get("messages")
            valid_msgs: list[dict] = []
            if isinstance(msgs, list):
                for m in msgs[-MAX_MESSAGES:]:
                    if not isinstance(m, dict):
                        continue
                    mtype = str(m.get("type") or "")
                    if mtype not in ("user", "reply"):
                        continue
                    valid_msgs.append({
                        "type": mtype,
                        "text": str(m.get("text") or ""),
                        "t": float(m.get("t") or 0.0),
                        "model": str(m.get("model") or ""),
                    })
            valid_threads.append({
                "id": str(t["id"]),
                "title": _clean_title(str(t.get("title") or "New chat")),
                "pinned": bool(t.get("pinned", False)),
                "created_at": float(t.get("created_at") or time.time()),
                "updated_at": float(t.get("updated_at") or time.time()),
                "messages": valid_msgs,
            })
        gone = raw.get("deleted")
        old = time.time() - 180 * 86400
        return {
            "active_id": str(raw.get("active_id") or ""),
            "threads": valid_threads,
            "deleted": {str(k): float(v) for k, v in gone.items() if isinstance(v, (int, float)) and v > old} if isinstance(gone, dict) else {},
        }
    except Exception:
        return default


def _prune(threads: list[dict]) -> list[dict]:
    if len(threads) <= MAX_THREADS:
        return threads
    pinned = [t for t in threads if t.get("pinned")]
    unpinned = sorted([t for t in threads if not t.get("pinned")], key=lambda x: x.get("updated_at", 0.0), reverse=True)
    keep_unpinned = max(0, MAX_THREADS - len(pinned))
    return pinned + unpinned[:keep_unpinned]


def _save(uid: str, data: dict) -> dict:
    data["threads"] = _prune(list(data.get("threads") or []))
    p = _file(uid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return data


def _summary(t: dict) -> dict:
    msgs = t.get("messages") or []
    preview = ""
    for m in reversed(msgs):
        txt = " ".join(str(m.get("text") or "").split())
        if txt:
            preview = txt[:90]
            break
    return {
        "id": t["id"],
        "title": t["title"],
        "pinned": bool(t.get("pinned", False)),
        "updated_at": float(t.get("updated_at") or 0.0),
        "count": len(msgs),
        "preview": preview,
    }


def list_threads(uid: str, query: str = "") -> dict:
    needle = (query or "").strip().lower()
    with _lock:
        data = _load(uid)
    items = []
    for t in data["threads"]:
        if needle:
            hay = t["title"].lower() + " " + " ".join(m.get("text", "").lower() for m in t.get("messages", [])[-12:])
            if needle not in hay:
                continue
        items.append(_summary(t))
    items.sort(key=lambda x: (not x["pinned"], -x["updated_at"]))
    return {"active_id": data["active_id"], "threads": items}


def get_thread(uid: str, tid: str) -> dict | None:
    with _lock:
        data = _load(uid)
    for t in data["threads"]:
        if t["id"] == tid:
            return dict(t, messages=list(t["messages"]))
    return None


def get_active_messages(uid: str) -> list[dict]:
    with _lock:
        data = _load(uid)
    aid = data.get("active_id") or ""
    if not aid:
        return []
    for t in data["threads"]:
        if t["id"] == aid:
            return list(t["messages"])
    return []


def create_thread(uid: str, title: str = "") -> dict:
    now = time.time()
    t = {
        "id": uuid.uuid4().hex[:12],
        "title": _clean_title(title) if title.strip() else "New chat",
        "pinned": False,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }
    with _lock:
        data = _load(uid)
        data["threads"].append(t)
        data["active_id"] = t["id"]
        _save(uid, data)
    return t


def activate_thread(uid: str, tid: str) -> dict:
    with _lock:
        data = _load(uid)
        found = next((t for t in data["threads"] if t["id"] == tid), None)
        if not found:
            raise KeyError("Conversation not found")
        data["active_id"] = tid
        _save(uid, data)
        return dict(found, messages=list(found["messages"]))


def clear_active(uid: str) -> dict:
    """Start a fresh blank conversation without deleting saved threads."""
    with _lock:
        data = _load(uid)
        data["active_id"] = ""
        _save(uid, data)
    return {"ok": True, "active_id": ""}


def append_turn(uid: str, user_text: str, reply_text: str, model: str = "", tid: str = "") -> dict:
    ut = str(user_text or "").strip()
    rt = str(reply_text or "").strip()
    if not ut and not rt:
        return {}
    now = time.time()
    with _lock:
        data = _load(uid)
        target_id = tid or data.get("active_id") or ""
        found = next((t for t in data["threads"] if t["id"] == target_id), None)
        if not found:
            found = {
                "id": uuid.uuid4().hex[:12],
                "title": _auto_title(ut or rt),
                "pinned": False,
                "created_at": now,
                "updated_at": now,
                "messages": [],
            }
            data["threads"].append(found)
            data["active_id"] = found["id"]
        elif (not found["messages"] or found["title"] == "New chat") and ut:
            found["title"] = _auto_title(ut)
        if ut:
            found["messages"].append({"type": "user", "text": ut, "t": now, "model": ""})
        if rt:
            found["messages"].append({"type": "reply", "text": rt, "t": now + 0.001, "model": str(model or "")})
        found["messages"] = found["messages"][-MAX_MESSAGES:]
        found["updated_at"] = now
        data["active_id"] = found["id"]
        _save(uid, data)
        return dict(found, messages=list(found["messages"]))


def rename_thread(uid: str, tid: str, title: str) -> dict:
    with _lock:
        data = _load(uid)
        found = next((t for t in data["threads"] if t["id"] == tid), None)
        if not found:
            raise KeyError("Conversation not found")
        found["title"] = _clean_title(title)
        found["updated_at"] = time.time()
        _save(uid, data)
        return _summary(found)


def pin_thread(uid: str, tid: str, pinned: bool) -> dict:
    with _lock:
        data = _load(uid)
        found = next((t for t in data["threads"] if t["id"] == tid), None)
        if not found:
            raise KeyError("Conversation not found")
        found["pinned"] = bool(pinned)
        _save(uid, data)
        return _summary(found)


def delete_thread(uid: str, tid: str) -> dict:
    with _lock:
        data = _load(uid)
        before = len(data["threads"])
        data["threads"] = [t for t in data["threads"] if t["id"] != tid]
        if len(data["threads"]) == before:
            raise KeyError("Conversation not found")
        data.setdefault("deleted", {})[tid] = time.time()  # so that the phone deletes it too instead of bringing it back
        was_active = data.get("active_id") == tid
        if was_active:
            data["active_id"] = ""
        _save(uid, data)
        return {"ok": True, "deleted": tid, "was_active": was_active, "active_id": data["active_id"]}


def merge_messages(a: list[dict], b: list[dict]) -> list[dict]:
    """Every message of both, once, in the order they were written."""
    seen, out = set(), []
    for m in sorted([*a, *b], key=lambda m: m["t"]):
        key = (m["type"], round(m["t"], 2), m["text"])
        if key not in seen:
            seen.add(key)
            out.append(m)
    return out[-MAX_MESSAGES:]


def _num(v, default: float = 0.0) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else default


def _from_device(t) -> dict | None:
    if not isinstance(t, dict) or not isinstance(t.get("messages"), list):
        return None
    tid = "".join(c for c in str(t.get("id") or "") if c.isalnum() or c in "-_")[:40]
    now, msgs = time.time(), []
    for m in t["messages"][-MAX_MESSAGES:]:
        if isinstance(m, dict) and m.get("type") in ("user", "reply") and str(m.get("text") or "").strip():
            msgs.append({"type": m["type"], "text": str(m["text"])[:60_000], "t": min(_num(m.get("t")), now + 60), "model": str(m.get("model") or "")[:120]})
    if not tid or not msgs:
        return None
    return {"id": tid, "title": _clean_title(str(t.get("title") or "")), "pinned": bool(t.get("pinned")), "created_at": min(_num(t.get("created_at"), now), now),
            "updated_at": min(_num(t.get("updated_at"), now), now + 60), "messages": msgs}


def merge_device(uid: str, threads: list, index: dict, deleted: dict) -> dict:
    """Brings this account's chats and a phone's together. index: what the phone has (id -> when changed); threads: those it
    changed since last time. Gives back what the phone is missing, what to delete there, and whether the open chat changed."""
    changed, active = set(), False
    with _lock:
        data = _load(uid)
        gone, mine = data.setdefault("deleted", {}), {t["id"]: t for t in data["threads"]}
        for tid, at in list(deleted.items())[:2000]:
            if isinstance(at, (int, float)) and tid in mine and mine[tid]["updated_at"] <= at:
                active |= data["active_id"] == tid
                data["active_id"] = "" if data["active_id"] == tid else data["active_id"]
                gone[tid] = min(float(at), time.time())
                del mine[tid]
        for raw in threads[:MAX_THREADS]:
            new = _from_device(raw)
            if not new or gone.get(new["id"], 0) >= new["updated_at"]:
                continue
            gone.pop(new["id"], None)
            old = mine.get(new["id"])
            if old:
                both = merge_messages(old["messages"], new["messages"])
                if both == old["messages"] and new["title"] == old["title"]:
                    if new["updated_at"] != old["updated_at"]:
                        changed.add(new["id"])
                    continue
                newest = new if new["updated_at"] > old["updated_at"] else old
                new = {**old, "title": newest["title"], "messages": both, "updated_at": max(new["updated_at"], old["updated_at"])}
            active |= data["active_id"] == new["id"]
            mine[new["id"]] = new
            changed.add(new["id"])
        data["threads"] = list(mine.values())
        data = _save(uid, data)
        back = [t for t in data["threads"] if t["messages"] and (t["id"] in changed or abs(_num(index.get(t["id"])) - t["updated_at"]) > 0.001)]
        return {"threads": back, "deleted": {k: v for k, v in gone.items() if k in index}, "active_changed": active, "active_id": data["active_id"]}


def to_brain_history(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in (messages or [])[-24:]:
        mtype = str(m.get("type") or "")
        text = str(m.get("text") or "").strip()
        if not text:
            continue
        if mtype == "user":
            out.append({"role": "user", "content": text})
        elif mtype == "reply":
            out.append({"role": "assistant", "content": text})
    return out[-24:]
