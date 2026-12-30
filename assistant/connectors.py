"""Least-privilege OAuth & bot connector registry (Task T9).

Stores per-account connector credentials sealed at rest with `secure.seal()`.
Raw tokens are never returned to the frontend or logged.
Gmail defaults strictly to draft-only policy (`send_email` is blocked).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import config, secure

_TG_TOKEN_RE = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{20,80}$")

CATALOG: dict[str, dict] = {
    "google_calendar": {
        "id": "google_calendar",
        "name": "Google Calendar",
        "description": "Read upcoming events and create calendar entries.",
        "scopes": ["calendar.events"],
        "draft_only": False,
    },
    "gmail": {
        "id": "gmail",
        "name": "Gmail (Draft-only)",
        "description": "Summarize unread emails and draft replies — never auto-sends.",
        "scopes": ["gmail.readonly", "gmail.compose"],
        "draft_only": True,
    },
    "google_drive": {
        "id": "google_drive",
        "name": "Google Drive",
        "description": "Search and read your Drive documents on demand.",
        "scopes": ["drive.readonly"],
        "draft_only": False,
    },
    "telegram_bot": {
        "id": "telegram_bot",
        "name": "Telegram Bot",
        "description": "Send alerts or chat with FULATO through your private Telegram bot.",
        "scopes": ["bot.messages"],
        "draft_only": False,
    },
}


def _safe_uid(uid: str) -> str:
    return "".join(c for c in (uid or "owner") if c.isalnum() or c in "-_") or "owner"


def _file(uid: str) -> Path:
    p = config.DATA / "connectors" / f"{_safe_uid(uid)}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load(uid: str) -> dict:
    p = _file(uid)
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _save(uid: str, data: dict) -> None:
    p = _file(uid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def list_connectors(uid: str) -> list[dict]:
    saved = _load(uid)
    out = []
    for cid, meta in CATALOG.items():
        rec = saved.get(cid) if isinstance(saved.get(cid), dict) else None
        out.append({
            **meta,
            "connected": bool(rec and rec.get("token_sealed")),
            "account_hint": str(rec.get("account_hint") or "") if rec else "",
            "updated_at": float(rec.get("updated_at") or 0) if rec else 0.0,
        })
    return out


def connect(uid: str, cid: str, token: str, account_hint: str = "") -> list[dict]:
    key = str(cid or "").strip().lower()
    if key not in CATALOG:
        raise ValueError("Unknown connector.")
    tok = str(token or "").strip()
    if len(tok) < 6:
        raise ValueError("Enter a valid connector token.")
    data = _load(uid)
    data[key] = {
        "token_sealed": secure.seal(tok),
        "account_hint": " ".join(str(account_hint or "").split()).strip()[:80],
        "updated_at": round(time.time(), 2),
    }
    _save(uid, data)
    return list_connectors(uid)


def disconnect(uid: str, cid: str) -> list[dict]:
    key = str(cid or "").strip().lower()
    if key not in CATALOG:
        raise ValueError("Unknown connector.")
    data = _load(uid)
    if key in data:
        data.pop(key, None)
        _save(uid, data)
    return list_connectors(uid)


def get_token(uid: str, cid: str) -> str:
    rec = _load(uid).get(str(cid or "").strip().lower())
    if not isinstance(rec, dict) or not rec.get("token_sealed"):
        return ""
    try:
        return secure.unseal(str(rec["token_sealed"]))
    except Exception:
        return ""


def test_connector(uid: str, cid: str) -> dict:
    """Safely verify a connected token without exposing or logging secrets."""
    import urllib.error
    import urllib.request

    key = str(cid or "").strip().lower()
    if key not in CATALOG:
        raise ValueError("Unknown connector.")
    tok = get_token(uid, key)
    if not tok:
        return {"ok": False, "detail": "Not connected."}
    try:
        if key == "telegram_bot":
            if not _TG_TOKEN_RE.fullmatch(tok):
                return {"ok": False, "detail": "Invalid Telegram bot token format."}
            url = f"https://api.telegram.org/bot{tok}/getMe"
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("ok"):
                    uname = str((data.get("result") or {}).get("username") or "bot")
                    return {"ok": True, "detail": f"Connected as @{uname}"}
                return {"ok": False, "detail": "Telegram rejected the bot token."}
        # Google OAuth connectors: check tokeninfo using Authorization header
        req = urllib.request.Request(
            "https://oauth2.googleapis.com/tokeninfo",
            headers={"Authorization": f"Bearer {tok}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            email = str(data.get("email") or "Google account")
            return {"ok": True, "detail": f"Token active ({email})"}
    except urllib.error.HTTPError as e:
        return {"ok": False, "detail": f"Service returned HTTP {e.code}."}
    except Exception:
        return {"ok": False, "detail": "Could not reach the service right now."}


def enforce_policy(cid: str, action: str) -> None:
    """Block unsafe autonomous actions such as silent email sending."""
    key = str(cid or "").strip().lower()
    act = str(action or "").strip().lower()
    if key == "gmail" and act == "send_email":
        raise ValueError("Gmail connector is draft-only by default. Create a draft and confirm before sending.")
