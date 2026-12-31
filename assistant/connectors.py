"""Live Plugin & App Integration Engine (Google Workspace, GitHub, Notion, Slack, Telegram).

Stores per-account credentials sealed at rest via `secure.seal()`.
Raw tokens are never returned to the frontend or logged.
Gmail is strictly draft-only (`send_email` is blocked).
All outbound requests validate IDs/tokens before constructing URLs to prevent SSRF/path injection.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from . import config, secure

_TG_TOKEN_RE = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{20,80}$")
_GMAIL_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")
_DRIVE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,80}$")
_GH_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,60}/[A-Za-z0-9_.-]{1,100}$")
_NOTION_ID_RE = re.compile(r"^[0-9a-fA-F-]{32,36}$")
_SLACK_CHAN_RE = re.compile(r"^[CGDW][A-Z0-9]{6,20}$")
_UA = {"User-Agent": "FULATO-Plugins/1.0"}

CATALOG: dict[str, dict[str, Any]] = {
    "gmail": {
        "id": "gmail",
        "name": "Gmail",
        "tagline": "Draft-only Inbox Access",
        "category": "google",
        "description": "Search your inbox, read emails in full, and draft replies — never auto-sends without you.",
        "scopes": ["gmail.readonly", "gmail.compose"],
        "draft_only": True,
        "access_badge": "Draft-only",
        "actions": ["search_emails", "read_email", "create_draft"],
        "preview_action": "search_emails",
        "setup_url": "https://developers.google.com/oauthplayground",
        "token_hint": "Paste Google OAuth access token (scopes: gmail.readonly, gmail.compose)",
    },
    "google_calendar": {
        "id": "google_calendar",
        "name": "Google Calendar",
        "tagline": "Live Schedule & Events",
        "category": "google",
        "description": "Read upcoming events, feed your Daily Briefing, and create meetings directly from chat or Pilot.",
        "scopes": ["calendar.events"],
        "draft_only": False,
        "access_badge": "Read & Write",
        "actions": ["list_events", "create_event"],
        "preview_action": "list_events",
        "setup_url": "https://developers.google.com/oauthplayground",
        "token_hint": "Paste Google OAuth access token (scope: calendar.events)",
    },
    "google_drive": {
        "id": "google_drive",
        "name": "Google Drive & Docs",
        "tagline": "Files, Docs & Sheets",
        "category": "google",
        "description": "Search Drive files and read Google Docs, Sheets, or text files directly into AI context.",
        "scopes": ["drive.readonly"],
        "draft_only": False,
        "access_badge": "Read-only",
        "actions": ["search_files", "read_file"],
        "preview_action": "search_files",
        "setup_url": "https://developers.google.com/oauthplayground",
        "token_hint": "Paste Google OAuth access token (scope: drive.readonly)",
    },
    "github": {
        "id": "github",
        "name": "GitHub",
        "tagline": "Repos, Issues & PRs",
        "category": "developer",
        "description": "Browse your repositories, inspect open issues and PRs, and create issues from chat or Pilot.",
        "scopes": ["repo", "read:user"],
        "draft_only": False,
        "access_badge": "Read & Write",
        "actions": ["list_repos", "list_issues", "create_issue"],
        "preview_action": "list_repos",
        "setup_url": "https://github.com/settings/tokens?type=beta",
        "token_hint": "Paste GitHub Personal Access Token (ghp_... or github_pat_...)",
    },
    "notion": {
        "id": "notion",
        "name": "Notion",
        "tagline": "Pages, Wikis & Notes",
        "category": "developer",
        "description": "Search workspace pages, read page notes, and append fresh ideas straight into Notion.",
        "scopes": ["read_content", "insert_content"],
        "draft_only": False,
        "access_badge": "Read & Append",
        "actions": ["search_pages", "read_page", "append_note"],
        "preview_action": "search_pages",
        "setup_url": "https://www.notion.so/profile/integrations",
        "token_hint": "Paste Notion Internal Integration Secret (ntn_... or secret_...)",
    },
    "slack": {
        "id": "slack",
        "name": "Slack",
        "tagline": "Channels & Team Updates",
        "category": "messaging",
        "description": "Read channel updates and post formatted team messages directly from FULATO.",
        "scopes": ["channels:read", "channels:history", "chat:write"],
        "draft_only": False,
        "access_badge": "Read & Post",
        "actions": ["list_channels", "read_channel", "send_message"],
        "preview_action": "list_channels",
        "setup_url": "https://api.slack.com/apps",
        "token_hint": "Paste Slack Bot User OAuth Token (xoxb-...)",
    },
    "telegram_bot": {
        "id": "telegram_bot",
        "name": "Telegram Bot",
        "tagline": "Alerts & Remote Messages",
        "category": "messaging",
        "description": "Read incoming bot messages and send alerts or summaries through your private Telegram bot.",
        "scopes": ["bot.messages"],
        "draft_only": False,
        "access_badge": "Read & Send",
        "actions": ["get_updates", "send_message"],
        "preview_action": "get_updates",
        "setup_url": "https://t.me/BotFather",
        "token_hint": "Paste BotFather token (e.g. 123456789:ABCdef...)",
    },
}

GOOGLE_SUITE_IDS = ("gmail", "google_calendar", "google_drive")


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


def list_connectors(uid: str, is_admin: bool = False) -> list[dict]:
    from . import plugin_oauth

    saved = _load(uid)
    tg_auto = ""
    if is_admin:
        try:
            from . import planner
            tg = planner.tg_conf()
            if tg.get("token"):
                tg_auto = f"@{tg.get('bot') or 'bot'}"
        except Exception:
            tg_auto = ""
    out = []
    for cid, meta in CATALOG.items():
        rec = saved.get(cid) if isinstance(saved.get(cid), dict) else None
        oauth_prov = plugin_oauth.PLUGIN_TO_PROVIDER.get(cid, "")
        out.append({
            **meta,
            "connected": bool(rec and rec.get("token_sealed")),
            "account_hint": str(rec.get("account_hint") or "") if rec else "",
            "updated_at": float(rec.get("updated_at") or 0) if rec else 0.0,
            "has_refresh": bool(rec and rec.get("refresh_token_sealed")),
            "oauth_provider": oauth_prov,
            "oauth_ready": bool(oauth_prov and plugin_oauth.is_configured(oauth_prov)),
            "auto_import_hint": tg_auto if cid == "telegram_bot" else "",
        })
    return out


def connect(
    uid: str,
    cid: str,
    token: str,
    account_hint: str = "",
    refresh_token: str = "",
    expires_at: float = 0.0,
) -> list[dict]:
    key = str(cid or "").strip().lower()
    if key not in CATALOG:
        raise ValueError("Unknown plugin.")
    tok = str(token or "").strip()
    if len(tok) < 6:
        raise ValueError("Enter a valid plugin token.")
    data = _load(uid)
    prev = data.get(key) if isinstance(data.get(key), dict) else {}
    rec: dict[str, Any] = {
        "token_sealed": secure.seal(tok),
        "account_hint": " ".join(str(account_hint or "").split()).strip()[:80],
        "updated_at": round(time.time(), 2),
    }
    if refresh_token:
        rec["refresh_token_sealed"] = secure.seal(str(refresh_token).strip())
    elif prev.get("refresh_token_sealed"):
        rec["refresh_token_sealed"] = prev["refresh_token_sealed"]
    if expires_at and float(expires_at) > 0:
        rec["expires_at"] = round(float(expires_at), 2)
    data[key] = rec
    _save(uid, data)
    return list_connectors(uid)


def connect_google_suite(
    uid: str,
    token: str,
    account_hint: str = "",
    refresh_token: str = "",
    expires_at: float = 0.0,
) -> list[dict]:
    """Connect Gmail, Google Calendar, and Google Drive together with one Google OAuth token."""
    tok = str(token or "").strip()
    if len(tok) < 10:
        raise ValueError("Enter a valid Google OAuth access token.")
    sealed = secure.seal(tok)
    sealed_ref = secure.seal(str(refresh_token).strip()) if refresh_token else ""
    hint = " ".join(str(account_hint or "").split()).strip()[:80]
    now = round(time.time(), 2)
    data = _load(uid)
    for gid in GOOGLE_SUITE_IDS:
        rec: dict[str, Any] = {
            "token_sealed": sealed,
            "account_hint": hint,
            "updated_at": now,
        }
        if sealed_ref:
            rec["refresh_token_sealed"] = sealed_ref
        if expires_at and float(expires_at) > 0:
            rec["expires_at"] = round(float(expires_at), 2)
        data[gid] = rec
    _save(uid, data)
    return list_connectors(uid)


def auto_connect_local(uid: str, cid: str, is_admin: bool = False) -> list[dict]:
    """1-click auto-connect using an existing sealed FULATO integration (currently Telegram from Tasks)."""
    key = str(cid or "").strip().lower()
    if key == "telegram_bot":
        if not is_admin:
            raise ValueError("Only the PC admin can import the PC's configured Telegram bot.")
        from . import planner
        tg = planner.tg_conf()
        tok = str(tg.get("token") or "").strip()
        if not tok:
            raise ValueError("No Telegram bot is connected in Settings -> Tasks yet.")
        bot_name = f"@{tg.get('bot')}" if tg.get("bot") else "Telegram Bot"
        connect(uid, "telegram_bot", tok, account_hint=bot_name)
        return list_connectors(uid, is_admin=is_admin)
    raise ValueError("Auto-import is not available for this plugin.")


def disconnect(uid: str, cid: str) -> list[dict]:
    key = str(cid or "").strip().lower()
    if key not in CATALOG:
        raise ValueError("Unknown plugin.")
    data = _load(uid)
    if key in data:
        data.pop(key, None)
        _save(uid, data)
    return list_connectors(uid)


def get_token(uid: str, cid: str) -> str:
    key = str(cid or "").strip().lower()
    data = _load(uid)
    rec = data.get(key)
    if not isinstance(rec, dict) or not rec.get("token_sealed"):
        return ""
    # Auto-refresh Google OAuth tokens silently before expiry when a refresh_token is sealed
    exp = float(rec.get("expires_at") or 0)
    if key in GOOGLE_SUITE_IDS and rec.get("refresh_token_sealed") and exp > 0 and time.time() > exp - 90:
        try:
            from . import plugin_oauth
            ref = secure.unseal(str(rec["refresh_token_sealed"]))
            refreshed = plugin_oauth.refresh_google_token(ref)
            if refreshed:
                new_tok, new_exp = refreshed
                rec["token_sealed"] = secure.seal(new_tok)
                rec["expires_at"] = new_exp
                rec["updated_at"] = round(time.time(), 2)
                data[key] = rec
                _save(uid, data)
                return new_tok
        except Exception:
            pass
    try:
        return secure.unseal(str(rec["token_sealed"]))
    except Exception:
        return ""


def enforce_policy(cid: str, action: str) -> None:
    """Block unsafe autonomous actions such as silent email sending."""
    key = str(cid or "").strip().lower()
    act = str(action or "").strip().lower()
    if key == "gmail" and act in ("send_email", "send", "delete_email", "trash"):
        raise ValueError("Gmail plugin is draft-only by default. Create a draft and confirm in Gmail before sending.")


def _http_json(url: str, headers: dict[str, str] | None = None, body: dict | None = None,
               method: str = "GET", timeout: int = 12) -> Any:
    hdrs = {**_UA, **(headers or {})}
    raw_body = None
    if body is not None:
        raw_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=raw_body, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_text(url: str, headers: dict[str, str] | None = None, timeout: int = 12, max_bytes: int = 16384) -> str:
    req = urllib.request.Request(url, headers={**_UA, **(headers or {})}, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(max_bytes).decode("utf-8", errors="replace")


def test_connector(uid: str, cid: str) -> dict:
    """Safely verify a connected token without exposing or logging secrets."""
    key = str(cid or "").strip().lower()
    if key not in CATALOG:
        raise ValueError("Unknown plugin.")
    tok = get_token(uid, key)
    if not tok:
        return {"ok": False, "detail": "Not connected."}
    try:
        if key == "telegram_bot":
            if not _TG_TOKEN_RE.fullmatch(tok):
                return {"ok": False, "detail": "Invalid Telegram bot token format."}
            data = _http_json(f"https://api.telegram.org/bot{tok}/getMe", timeout=8)
            if data.get("ok"):
                uname = str((data.get("result") or {}).get("username") or "bot")
                return {"ok": True, "detail": f"Connected as @{uname}"}
            return {"ok": False, "detail": "Telegram rejected the bot token."}
        if key == "github":
            data = _http_json(
                "https://api.github.com/user",
                headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"},
                timeout=8,
            )
            login = str(data.get("login") or "GitHub user")
            return {"ok": True, "detail": f"Connected as @{login}"}
        if key == "notion":
            data = _http_json(
                "https://api.notion.com/v1/users/me",
                headers={"Authorization": f"Bearer {tok}", "Notion-Version": "2022-06-28"},
                timeout=8,
            )
            name = str(data.get("name") or "Notion workspace")
            return {"ok": True, "detail": f"Connected ({name})"}
        if key == "slack":
            data = _http_json(
                "https://slack.com/api/auth.test",
                headers={"Authorization": f"Bearer {tok}"},
                method="POST",
                timeout=8,
            )
            if data.get("ok"):
                team = str(data.get("team") or data.get("user") or "Slack")
                return {"ok": True, "detail": f"Connected to {team}"}
            return {"ok": False, "detail": f"Slack rejected token: {data.get('error', 'auth_failed')}"}
        # Google Workspace plugins (Gmail, Calendar, Drive)
        data = _http_json(
            "https://oauth2.googleapis.com/tokeninfo",
            headers={"Authorization": f"Bearer {tok}"},
            timeout=8,
        )
        email = str(data.get("email") or "Google account")
        return {"ok": True, "detail": f"Token active ({email})"}
    except urllib.error.HTTPError as e:
        return {"ok": False, "detail": f"Service returned HTTP {e.code}."}
    except Exception:
        return {"ok": False, "detail": "Could not reach the service right now."}


# ── Live Plugin Action Execution ──────────────────────────────────────────────
def _b64url_decode(data: str) -> str:
    pad = "=" * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode((data + pad).encode("ascii")).decode("utf-8", errors="replace")
    except Exception:
        return ""


def _extract_gmail_body(payload: dict) -> str:
    if not isinstance(payload, dict):
        return ""
    mime = str(payload.get("mimeType") or "")
    body_data = (payload.get("body") or {}).get("data")
    if mime == "text/plain" and body_data:
        return _b64url_decode(str(body_data))
    for part in payload.get("parts") or []:
        if isinstance(part, dict) and str(part.get("mimeType") or "") == "text/plain":
            txt = _extract_gmail_body(part)
            if txt.strip():
                return txt
    for part in payload.get("parts") or []:
        if isinstance(part, dict):
            txt = _extract_gmail_body(part)
            if txt.strip():
                return txt
    if body_data:
        raw = _b64url_decode(str(body_data))
        return re.sub(r"<[^>]+>", " ", raw)
    return ""


def _run_gmail(tok: str, action: str, params: dict) -> dict:
    hdr = {"Authorization": f"Bearer {tok}"}
    if action == "search_emails":
        q = str(params.get("query") or "").strip()
        n = max(1, min(15, int(params.get("max_results") or 8)))
        qs = urllib.parse.urlencode({"maxResults": n, **({"q": q} if q else {})})
        listing = _http_json(f"https://gmail.googleapis.com/gmail/v1/users/me/messages?{qs}", headers=hdr)
        items = []
        for row in (listing.get("messages") or [])[:n]:
            mid = str(row.get("id") or "")
            if not _GMAIL_ID_RE.fullmatch(mid):
                continue
            meta = _http_json(
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{mid}"
                "?format=metadata&metadataHeaders=Subject&metadataHeaders=From&metadataHeaders=Date",
                headers=hdr,
            )
            headers_map = {
                str(h.get("name", "")).lower(): str(h.get("value", ""))
                for h in ((meta.get("payload") or {}).get("headers") or [])
                if isinstance(h, dict)
            }
            items.append({
                "id": mid,
                "subject": headers_map.get("subject") or "(No subject)",
                "from": headers_map.get("from") or "",
                "date": headers_map.get("date") or "",
                "snippet": str(meta.get("snippet") or "")[:240],
                "unread": "UNREAD" in (meta.get("labelIds") or []),
            })
        return {"ok": True, "plugin": "gmail", "action": action, "count": len(items), "items": items}

    if action == "read_email":
        mid = str(params.get("message_id") or params.get("id") or "").strip()
        if not _GMAIL_ID_RE.fullmatch(mid):
            raise ValueError("Invalid Gmail message_id.")
        msg = _http_json(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{mid}?format=full", headers=hdr)
        payload = msg.get("payload") or {}
        headers_map = {
            str(h.get("name", "")).lower(): str(h.get("value", ""))
            for h in (payload.get("headers") or [])
            if isinstance(h, dict)
        }
        text = _extract_gmail_body(payload).strip()[:6000]
        return {
            "ok": True,
            "plugin": "gmail",
            "action": action,
            "id": mid,
            "subject": headers_map.get("subject") or "(No subject)",
            "from": headers_map.get("from") or "",
            "date": headers_map.get("date") or "",
            "body": text or str(msg.get("snippet") or ""),
        }

    if action == "create_draft":
        to = str(params.get("to") or "").strip()
        subject = str(params.get("subject") or "").strip()[:200]
        body_text = str(params.get("body") or "").strip()[:10000]
        if not to or "@" not in to:
            raise ValueError("Provide a valid recipient email in 'to'.")
        if not subject and not body_text:
            raise ValueError("Provide a subject or body for the draft.")
        em = EmailMessage()
        em["To"] = to
        em["Subject"] = subject or "(No subject)"
        em.set_content(body_text)
        raw_b64 = base64.urlsafe_b64encode(em.as_bytes()).decode("ascii")
        res = _http_json(
            "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
            headers=hdr,
            body={"message": {"raw": raw_b64}},
            method="POST",
        )
        return {
            "ok": True,
            "plugin": "gmail",
            "action": action,
            "draft_id": str(res.get("id") or ""),
            "note": "Draft saved in Gmail. Open Gmail to review and send.",
        }
    raise ValueError("Unsupported Gmail action. Use search_emails, read_email, or create_draft.")


def _run_calendar(tok: str, action: str, params: dict) -> dict:
    hdr = {"Authorization": f"Bearer {tok}"}
    if action == "list_events":
        days = max(1, min(30, int(params.get("days") or 7)))
        n = max(1, min(20, int(params.get("max_results") or 10)))
        now = dt.datetime.now(dt.timezone.utc)
        end = now + dt.timedelta(days=days)
        qs = urllib.parse.urlencode({
            "timeMin": now.isoformat().replace("+00:00", "Z"),
            "timeMax": end.isoformat().replace("+00:00", "Z"),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": n,
        })
        data = _http_json(f"https://www.googleapis.com/calendar/v3/calendars/primary/events?{qs}", headers=hdr)
        events = []
        for ev in (data.get("items") or [])[:n]:
            start = (ev.get("start") or {}).get("dateTime") or (ev.get("start") or {}).get("date") or ""
            end_t = (ev.get("end") or {}).get("dateTime") or (ev.get("end") or {}).get("date") or ""
            events.append({
                "id": str(ev.get("id") or ""),
                "summary": str(ev.get("summary") or "(Untitled event)"),
                "start": str(start),
                "end": str(end_t),
                "location": str(ev.get("location") or ""),
                "link": str(ev.get("hangoutLink") or ev.get("htmlLink") or ""),
            })
        return {"ok": True, "plugin": "google_calendar", "action": action, "count": len(events), "items": events}

    if action == "create_event":
        summary = str(params.get("summary") or params.get("title") or "").strip()[:200]
        start_iso = str(params.get("start_iso") or params.get("start") or "").strip()
        end_iso = str(params.get("end_iso") or params.get("end") or "").strip()
        if not summary or not start_iso:
            raise ValueError("Provide 'summary' and ISO 'start_iso' (e.g. 2026-12-30T15:00:00Z).")
        if not end_iso:
            try:
                parsed = dt.datetime.fromisoformat(start_iso.replace("Z", "+00:00"))
                end_iso = (parsed + dt.timedelta(hours=1)).isoformat()
            except Exception:
                end_iso = start_iso
        payload = {
            "summary": summary,
            "description": str(params.get("description") or "").strip()[:2000],
            "location": str(params.get("location") or "").strip()[:200],
            "start": {"dateTime": start_iso},
            "end": {"dateTime": end_iso},
        }
        ev = _http_json(
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers=hdr,
            body=payload,
            method="POST",
        )
        return {
            "ok": True,
            "plugin": "google_calendar",
            "action": action,
            "id": str(ev.get("id") or ""),
            "summary": str(ev.get("summary") or summary),
            "link": str(ev.get("htmlLink") or ""),
        }
    raise ValueError("Unsupported Google Calendar action. Use list_events or create_event.")


def _run_drive(tok: str, action: str, params: dict) -> dict:
    hdr = {"Authorization": f"Bearer {tok}"}
    if action == "search_files":
        q_raw = str(params.get("query") or "").strip().replace("\\", "\\\\").replace("'", "\\'")
        n = max(1, min(20, int(params.get("max_results") or 12)))
        q_expr = f"trashed = false and name contains '{q_raw}'" if q_raw else "trashed = false"
        qs = urllib.parse.urlencode({
            "q": q_expr,
            "pageSize": n,
            "orderBy": "modifiedTime desc",
            "fields": "files(id,name,mimeType,modifiedTime,webViewLink)",
        })
        data = _http_json(f"https://www.googleapis.com/drive/v3/files?{qs}", headers=hdr)
        items = [
            {
                "id": str(f.get("id") or ""),
                "name": str(f.get("name") or ""),
                "mime": str(f.get("mimeType") or ""),
                "modified": str(f.get("modifiedTime") or ""),
                "link": str(f.get("webViewLink") or ""),
            }
            for f in (data.get("files") or [])[:n]
        ]
        return {"ok": True, "plugin": "google_drive", "action": action, "count": len(items), "items": items}

    if action == "read_file":
        fid = str(params.get("file_id") or params.get("id") or "").strip()
        if not _DRIVE_ID_RE.fullmatch(fid):
            raise ValueError("Invalid Google Drive file_id.")
        meta = _http_json(
            f"https://www.googleapis.com/drive/v3/files/{fid}?fields=id,name,mimeType",
            headers=hdr,
        )
        mime = str(meta.get("mimeType") or "")
        if mime == "application/vnd.google-apps.document":
            url = f"https://www.googleapis.com/drive/v3/files/{fid}/export?mimeType=text/plain"
        elif mime == "application/vnd.google-apps.spreadsheet":
            url = f"https://www.googleapis.com/drive/v3/files/{fid}/export?mimeType=text/csv"
        elif mime.startswith("text/") or mime in ("application/json", "application/xml"):
            url = f"https://www.googleapis.com/drive/v3/files/{fid}?alt=media"
        else:
            raise ValueError(f"Preview is supported for Google Docs, Sheets, and text files (got {mime or 'binary'}).")
        text = _http_text(url, headers=hdr, max_bytes=16384)
        return {
            "ok": True,
            "plugin": "google_drive",
            "action": action,
            "id": fid,
            "name": str(meta.get("name") or ""),
            "text": text[:12000],
        }
    raise ValueError("Unsupported Google Drive action. Use search_files or read_file.")


def _run_github(tok: str, action: str, params: dict) -> dict:
    hdr = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    if action == "list_repos":
        n = max(1, min(20, int(params.get("limit") or 12)))
        data = _http_json(f"https://api.github.com/user/repos?sort=updated&per_page={n}", headers=hdr)
        items = [
            {
                "name": str(r.get("full_name") or ""),
                "private": bool(r.get("private")),
                "stars": int(r.get("stargazers_count") or 0),
                "issues": int(r.get("open_issues_count") or 0),
                "url": str(r.get("html_url") or ""),
            }
            for r in (data if isinstance(data, list) else [])[:n]
        ]
        return {"ok": True, "plugin": "github", "action": action, "count": len(items), "items": items}

    if action == "list_issues":
        repo = str(params.get("repo") or "").strip()
        if not _GH_REPO_RE.fullmatch(repo):
            raise ValueError("Provide repo in 'owner/name' format.")
        state = str(params.get("state") or "open").strip().lower()
        if state not in ("open", "closed", "all"):
            state = "open"
        n = max(1, min(20, int(params.get("limit") or 12)))
        data = _http_json(f"https://api.github.com/repos/{repo}/issues?state={state}&per_page={n}", headers=hdr)
        items = [
            {
                "number": int(it.get("number") or 0),
                "title": str(it.get("title") or ""),
                "state": str(it.get("state") or ""),
                "is_pr": "pull_request" in it,
                "url": str(it.get("html_url") or ""),
            }
            for it in (data if isinstance(data, list) else [])[:n]
        ]
        return {"ok": True, "plugin": "github", "action": action, "repo": repo, "count": len(items), "items": items}

    if action == "create_issue":
        repo = str(params.get("repo") or "").strip()
        title = str(params.get("title") or "").strip()[:200]
        body = str(params.get("body") or "").strip()[:5000]
        if not _GH_REPO_RE.fullmatch(repo):
            raise ValueError("Provide repo in 'owner/name' format.")
        if not title:
            raise ValueError("Provide an issue title.")
        res = _http_json(
            f"https://api.github.com/repos/{repo}/issues",
            headers=hdr,
            body={"title": title, "body": body},
            method="POST",
        )
        return {
            "ok": True,
            "plugin": "github",
            "action": action,
            "number": int(res.get("number") or 0),
            "url": str(res.get("html_url") or ""),
        }
    raise ValueError("Unsupported GitHub action. Use list_repos, list_issues, or create_issue.")


def _run_notion(tok: str, action: str, params: dict) -> dict:
    hdr = {"Authorization": f"Bearer {tok}", "Notion-Version": "2022-06-28"}
    if action == "search_pages":
        q = str(params.get("query") or "").strip()
        n = max(1, min(15, int(params.get("limit") or 10)))
        body = {"page_size": n, **({"query": q} if q else {})}
        data = _http_json("https://api.notion.com/v1/search", headers=hdr, body=body, method="POST")
        items = []
        for row in (data.get("results") or [])[:n]:
            title = ""
            props = row.get("properties") or {}
            if isinstance(props, dict):
                for pv in props.values():
                    if isinstance(pv, dict) and pv.get("type") == "title":
                        title = "".join(t.get("plain_text", "") for t in (pv.get("title") or []))
                        break
            if not title and isinstance(row.get("title"), list):
                title = "".join(t.get("plain_text", "") for t in row["title"])
            items.append({
                "id": str(row.get("id") or ""),
                "type": str(row.get("object") or "page"),
                "title": title or "(Untitled)",
                "url": str(row.get("url") or ""),
            })
        return {"ok": True, "plugin": "notion", "action": action, "count": len(items), "items": items}

    if action == "read_page":
        pid = str(params.get("page_id") or params.get("id") or "").strip()
        if not _NOTION_ID_RE.fullmatch(pid):
            raise ValueError("Invalid Notion page_id.")
        data = _http_json(f"https://api.notion.com/v1/blocks/{pid}/children?page_size=50", headers=hdr)
        lines = []
        for blk in data.get("results") or []:
            btype = str(blk.get("type") or "")
            node = blk.get(btype) if isinstance(blk.get(btype), dict) else {}
            rich = node.get("rich_text") or []
            txt = "".join(str(r.get("plain_text") or "") for r in rich if isinstance(r, dict)).strip()
            if txt:
                lines.append(txt)
        return {"ok": True, "plugin": "notion", "action": action, "id": pid, "text": "\n".join(lines)[:10000]}

    if action == "append_note":
        pid = str(params.get("page_id") or params.get("id") or "").strip()
        text = str(params.get("text") or "").strip()[:1800]
        if not _NOTION_ID_RE.fullmatch(pid):
            raise ValueError("Invalid Notion page_id.")
        if not text:
            raise ValueError("Provide text to append.")
        _http_json(
            f"https://api.notion.com/v1/blocks/{pid}/children",
            headers=hdr,
            body={"children": [{"object": "block", "type": "paragraph",
                                "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]}}]},
            method="PATCH",
        )
        return {"ok": True, "plugin": "notion", "action": action, "id": pid, "note": "Appended to Notion page."}
    raise ValueError("Unsupported Notion action. Use search_pages, read_page, or append_note.")


def _run_slack(tok: str, action: str, params: dict) -> dict:
    hdr = {"Authorization": f"Bearer {tok}"}
    if action == "list_channels":
        n = max(1, min(25, int(params.get("limit") or 15)))
        data = _http_json(
            f"https://slack.com/api/conversations.list?types=public_channel,private_channel&limit={n}",
            headers=hdr,
        )
        if not data.get("ok"):
            raise ValueError(f"Slack error: {data.get('error', 'unknown')}")
        items = [
            {"id": str(c.get("id") or ""), "name": f"#{c.get('name', '')}", "members": int(c.get("num_members") or 0)}
            for c in (data.get("channels") or [])[:n]
        ]
        return {"ok": True, "plugin": "slack", "action": action, "count": len(items), "items": items}

    if action == "read_channel":
        cid = str(params.get("channel_id") or params.get("channel") or "").strip()
        if not _SLACK_CHAN_RE.fullmatch(cid):
            raise ValueError("Invalid Slack channel_id.")
        n = max(1, min(20, int(params.get("limit") or 12)))
        data = _http_json(f"https://slack.com/api/conversations.history?channel={cid}&limit={n}", headers=hdr)
        if not data.get("ok"):
            raise ValueError(f"Slack error: {data.get('error', 'unknown')}")
        items = [
            {"ts": str(m.get("ts") or ""), "user": str(m.get("user") or "bot"), "text": str(m.get("text") or "")[:400]}
            for m in (data.get("messages") or [])[:n]
        ]
        return {"ok": True, "plugin": "slack", "action": action, "channel_id": cid, "count": len(items), "items": items}

    if action == "send_message":
        cid = str(params.get("channel_id") or params.get("channel") or "").strip()
        text = str(params.get("text") or "").strip()[:3000]
        if not _SLACK_CHAN_RE.fullmatch(cid):
            raise ValueError("Invalid Slack channel_id.")
        if not text:
            raise ValueError("Provide text to post.")
        data = _http_json(
            "https://slack.com/api/chat.postMessage",
            headers=hdr,
            body={"channel": cid, "text": text},
            method="POST",
        )
        if not data.get("ok"):
            raise ValueError(f"Slack error: {data.get('error', 'unknown')}")
        return {"ok": True, "plugin": "slack", "action": action, "ts": str(data.get("ts") or "")}
    raise ValueError("Unsupported Slack action. Use list_channels, read_channel, or send_message.")


def _run_telegram(tok: str, action: str, params: dict) -> dict:
    if not _TG_TOKEN_RE.fullmatch(tok):
        raise ValueError("Invalid Telegram bot token format.")
    if action == "get_updates":
        n = max(1, min(20, int(params.get("limit") or 10)))
        data = _http_json(f"https://api.telegram.org/bot{tok}/getUpdates?limit={n}")
        if not data.get("ok"):
            raise ValueError("Telegram rejected getUpdates.")
        items = []
        for u in (data.get("result") or [])[-n:]:
            msg = u.get("message") or u.get("channel_post") or {}
            chat = msg.get("chat") or {}
            items.append({
                "chat_id": str(chat.get("id") or ""),
                "from": str(chat.get("title") or chat.get("username") or chat.get("first_name") or ""),
                "text": str(msg.get("text") or msg.get("caption") or "")[:300],
            })
        return {"ok": True, "plugin": "telegram_bot", "action": action, "count": len(items), "items": items}

    if action == "send_message":
        chat_id = str(params.get("chat_id") or "").strip()
        text = str(params.get("text") or "").strip()[:3500]
        if not re.fullmatch(r"-?\d{5,20}|@[A-Za-z0-9_]{4,40}", chat_id):
            raise ValueError("Provide a valid Telegram numeric chat_id or @channel.")
        if not text:
            raise ValueError("Provide text to send.")
        data = _http_json(
            f"https://api.telegram.org/bot{tok}/sendMessage",
            body={"chat_id": chat_id, "text": text},
            method="POST",
        )
        if not data.get("ok"):
            raise ValueError("Telegram failed to deliver the message.")
        return {"ok": True, "plugin": "telegram_bot", "action": action, "message_id": (data.get("result") or {}).get("message_id")}
    raise ValueError("Unsupported Telegram action. Use get_updates or send_message.")


def execute_action(uid: str, cid: str, action: str, params: dict | None = None) -> dict:
    """Execute a live plugin action strictly under this account's sealed credentials."""
    key = str(cid or "").strip().lower()
    act = str(action or "").strip().lower()
    if key not in CATALOG:
        raise ValueError(f"Unknown plugin '{cid}'. Available: {', '.join(CATALOG)}")
    enforce_policy(key, act)
    tok = get_token(uid, key)
    if not tok:
        raise ValueError(f"{CATALOG[key]['name']} is not connected yet. Connect it in Settings -> Plugins.")
    p = params if isinstance(params, dict) else {}
    try:
        if key == "gmail":
            return _run_gmail(tok, act, p)
        if key == "google_calendar":
            return _run_calendar(tok, act, p)
        if key == "google_drive":
            return _run_drive(tok, act, p)
        if key == "github":
            return _run_github(tok, act, p)
        if key == "notion":
            return _run_notion(tok, act, p)
        if key == "slack":
            return _run_slack(tok, act, p)
        if key == "telegram_bot":
            return _run_telegram(tok, act, p)
        raise ValueError("Plugin has no live actions.")
    except ValueError:
        raise
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ValueError(f"{CATALOG[key]['name']} token expired or missing required scope (HTTP {e.code}). Reconnect in Settings -> Plugins.")
        raise ValueError(f"{CATALOG[key]['name']} returned HTTP {e.code}.")
    except Exception:
        raise ValueError(f"Could not reach {CATALOG[key]['name']} right now.")


def connected_prompt_line(uid: str) -> str:
    """Concise prompt block describing this user's currently connected live plugins."""
    active = [c for c in list_connectors(uid) if c.get("connected")]
    if not active:
        return ""
    summary = "; ".join(f"{c['id']} ({', '.join(c['actions'])})" for c in active)
    return (
        f"- Connected user plugins: {summary}. "
        "Use `use_plugin(plugin, action, params_json)` directly whenever the user asks to read, search, draft, "
        "or create items in their connected apps. Never invent emails, events, files, or issues.\n"
    )
