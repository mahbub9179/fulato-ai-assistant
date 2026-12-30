"""OAuth 2.0 + PKCE (S256) 1-Click Automatic Connect engine for FULATO Plugins.

Supports Google Workspace (Gmail, Calendar, Drive with automatic offline refresh tokens),
GitHub, Notion, and Slack. Client secrets and OAuth tokens are sealed at rest with DPAPI
(`secure.seal`) and never returned to the browser.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from . import config, secure

STATE_TTL = 600.0  # 10 minutes
_UA = {"User-Agent": "FULATO-OAuth/1.0"}
_lock = threading.Lock()
_pending: dict[str, dict[str, Any]] = {}

OAUTH_PROVIDERS: dict[str, dict[str, Any]] = {
    "google": {
        "id": "google",
        "name": "Google Workspace",
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "plugins": ["gmail", "google_calendar", "google_drive"],
        "plugin_scopes": {
            "gmail": [
                "https://www.googleapis.com/auth/gmail.readonly",
                "https://www.googleapis.com/auth/gmail.compose",
                "https://www.googleapis.com/auth/userinfo.email",
            ],
            "google_calendar": [
                "https://www.googleapis.com/auth/calendar.events",
                "https://www.googleapis.com/auth/userinfo.email",
            ],
            "google_drive": [
                "https://www.googleapis.com/auth/drive.readonly",
                "https://www.googleapis.com/auth/userinfo.email",
            ],
        },
        "suite_scopes": [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.compose",
            "https://www.googleapis.com/auth/calendar.events",
            "https://www.googleapis.com/auth/drive.readonly",
            "https://www.googleapis.com/auth/userinfo.email",
        ],
        "env_id": "FULATO_GOOGLE_CLIENT_ID",
        "env_secret": "FULATO_GOOGLE_CLIENT_SECRET",
        "console_url": "https://console.cloud.google.com/apis/credentials",
        "supports_pkce": True,
    },
    "github": {
        "id": "github",
        "name": "GitHub",
        "auth_url": "https://github.com/login/oauth/authorize",
        "token_url": "https://github.com/login/oauth/access_token",
        "plugins": ["github"],
        "suite_scopes": ["repo", "read:user"],
        "env_id": "FULATO_GITHUB_CLIENT_ID",
        "env_secret": "FULATO_GITHUB_CLIENT_SECRET",
        "console_url": "https://github.com/settings/developers",
        "supports_pkce": False,
    },
    "notion": {
        "id": "notion",
        "name": "Notion",
        "auth_url": "https://api.notion.com/v1/oauth/authorize",
        "token_url": "https://api.notion.com/v1/oauth/token",
        "plugins": ["notion"],
        "suite_scopes": [],
        "env_id": "FULATO_NOTION_CLIENT_ID",
        "env_secret": "FULATO_NOTION_CLIENT_SECRET",
        "console_url": "https://www.notion.so/profile/integrations",
        "supports_pkce": False,
    },
    "slack": {
        "id": "slack",
        "name": "Slack",
        "auth_url": "https://slack.com/oauth/v2/authorize",
        "token_url": "https://slack.com/api/oauth.v2.access",
        "plugins": ["slack"],
        "suite_scopes": ["channels:read", "groups:read", "channels:history", "chat:write"],
        "env_id": "FULATO_SLACK_CLIENT_ID",
        "env_secret": "FULATO_SLACK_CLIENT_SECRET",
        "console_url": "https://api.slack.com/apps",
        "supports_pkce": False,
    },
}

PLUGIN_TO_PROVIDER: dict[str, str] = {
    "google_suite": "google",
    "gmail": "google",
    "google_calendar": "google",
    "google_drive": "google",
    "github": "github",
    "notion": "notion",
    "slack": "slack",
}


def _apps_file() -> Path:
    p = config.DATA / "oauth_apps.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load_apps() -> dict[str, dict]:
    p = _apps_file()
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _save_apps(data: dict[str, dict]) -> None:
    p = _apps_file()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def get_app_creds(provider: str) -> tuple[str, str]:
    """Return (client_id, client_secret) from sealed storage or environment variables."""
    meta = OAUTH_PROVIDERS.get(provider)
    if not meta:
        return "", ""
    saved = _load_apps().get(provider)
    cid = ""
    csec = ""
    if isinstance(saved, dict):
        cid = str(saved.get("client_id") or "").strip()
        if saved.get("client_secret_sealed"):
            try:
                csec = secure.unseal(str(saved["client_secret_sealed"]))
            except Exception:
                csec = ""
    if not cid:
        cid = os.environ.get(meta["env_id"], "").strip()
    if not csec:
        csec = os.environ.get(meta["env_secret"], "").strip()
    return cid, csec


def is_configured(provider: str) -> bool:
    cid, csec = get_app_creds(provider)
    if provider == "google":
        return bool(cid)  # Desktop PKCE client can work with client_id (+ optional secret)
    return bool(cid and csec)


def save_app_creds(provider: str, client_id: str, client_secret: str = "") -> list[dict]:
    key = str(provider or "").strip().lower()
    if key not in OAUTH_PROVIDERS:
        raise ValueError("Unknown OAuth provider.")
    cid = str(client_id or "").strip()
    csec = str(client_secret or "").strip()
    if len(cid) < 6:
        raise ValueError("Enter a valid OAuth Client ID.")
    if key != "google" and len(csec) < 6:
        raise ValueError("Enter both Client ID and Client Secret for this provider.")
    with _lock:
        data = _load_apps()
        prev = data.get(key) if isinstance(data.get(key), dict) else {}
        rec = {
            "client_id": cid,
            "client_secret_sealed": secure.seal(csec) if csec else prev.get("client_secret_sealed", ""),
            "updated_at": round(time.time(), 2),
        }
        data[key] = rec
        _save_apps(data)
    return list_oauth_apps()


def remove_app_creds(provider: str) -> list[dict]:
    key = str(provider or "").strip().lower()
    if key not in OAUTH_PROVIDERS:
        raise ValueError("Unknown OAuth provider.")
    with _lock:
        data = _load_apps()
        data.pop(key, None)
        _save_apps(data)
    return list_oauth_apps()


def redirect_uri(origin: str = "") -> str:
    base = (origin or "").strip().rstrip("/")
    if not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", base, re.I):
        port = int((config.load().get("server") or {}).get("port") or 8765)
        base = f"http://127.0.0.1:{port}"
    return f"{base}/api/plugins/oauth/callback"


import re  # noqa: E402


def list_oauth_apps(origin: str = "") -> list[dict]:
    """Return safe public status of each OAuth provider (never exposes secrets)."""
    out = []
    cb = redirect_uri(origin)
    for pid, meta in OAUTH_PROVIDERS.items():
        cid, csec = get_app_creds(pid)
        masked_id = f"{cid[:8]}…{cid[-4:]}" if len(cid) > 14 else ("••••" if cid else "")
        out.append({
            "id": pid,
            "name": meta["name"],
            "plugins": meta["plugins"],
            "configured": is_configured(pid),
            "has_secret": bool(csec),
            "client_id_hint": masked_id,
            "console_url": meta["console_url"],
            "redirect_uri": cb,
        })
    return out


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def _prune_pending() -> None:
    now = time.time()
    stale = [k for k, v in _pending.items() if now - float(v.get("created_at") or 0) > STATE_TTL]
    for k in stale:
        _pending.pop(k, None)


def start_oauth(uid: str, plugin_or_suite: str, origin: str = "") -> dict:
    """Create a CSRF-protected OAuth 2.0 (+ PKCE) authorization URL for 1-click browser connect."""
    target = str(plugin_or_suite or "").strip().lower()
    provider = PLUGIN_TO_PROVIDER.get(target)
    if not provider:
        raise ValueError("This plugin does not use browser OAuth.")
    meta = OAUTH_PROVIDERS[provider]
    cid, _ = get_app_creds(provider)
    if not is_configured(provider):
        raise ValueError(f"{meta['name']} 1-click OAuth app is not configured yet.")

    cb = redirect_uri(origin)
    state = secrets.token_urlsafe(32)
    verifier, challenge = _pkce_pair()

    if provider == "google":
        if target == "google_suite":
            scopes = meta["suite_scopes"]
            target_plugins = list(meta["plugins"])
        else:
            scopes = meta["plugin_scopes"].get(target, meta["suite_scopes"])
            target_plugins = [target]
        params = {
            "client_id": cid,
            "redirect_uri": cb,
            "response_type": "code",
            "scope": " ".join(scopes),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    elif provider == "github":
        target_plugins = ["github"]
        params = {
            "client_id": cid,
            "redirect_uri": cb,
            "scope": " ".join(meta["suite_scopes"]),
            "state": state,
        }
    elif provider == "notion":
        target_plugins = ["notion"]
        params = {
            "client_id": cid,
            "redirect_uri": cb,
            "response_type": "code",
            "owner": "user",
            "state": state,
        }
    elif provider == "slack":
        target_plugins = ["slack"]
        params = {
            "client_id": cid,
            "redirect_uri": cb,
            "scope": ",".join(meta["suite_scopes"]),
            "state": state,
        }
    else:
        raise ValueError("Unsupported OAuth provider.")

    clean_origin = (origin or "").strip().rstrip("/")
    if not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", clean_origin, re.I):
        clean_origin = cb.rsplit("/api/plugins/oauth/callback", 1)[0]

    with _lock:
        _prune_pending()
        _pending[state] = {
            "uid": uid or "owner",
            "provider": provider,
            "plugins": target_plugins,
            "verifier": verifier,
            "redirect_uri": cb,
            "origin": clean_origin,
            "created_at": time.time(),
        }

    url = f"{meta['auth_url']}?{urllib.parse.urlencode(params)}"
    return {
        "ok": True,
        "provider": provider,
        "plugins": target_plugins,
        "auth_url": url,
        "redirect_uri": cb,
    }


def _post_form(url: str, data: dict[str, str], headers: dict[str, str] | None = None) -> dict:
    body = urllib.parse.urlencode(data).encode("utf-8")
    hdrs = {**_UA, "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _post_json(url: str, data: dict, headers: dict[str, str] | None = None) -> dict:
    body = json.dumps(data).encode("utf-8")
    hdrs = {**_UA, "Content-Type": "application/json", "Accept": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _fetch_account_hint(provider: str, token: str, token_resp: dict) -> str:
    try:
        if provider == "google":
            req = urllib.request.Request(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={**_UA, "Authorization": f"Bearer {token}"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                info = json.loads(resp.read().decode("utf-8", errors="replace"))
                return str(info.get("email") or info.get("name") or "")
        if provider == "github":
            req = urllib.request.Request(
                "https://api.github.com/user",
                headers={**_UA, "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                info = json.loads(resp.read().decode("utf-8", errors="replace"))
                return f"@{info['login']}" if info.get("login") else ""
        if provider == "notion":
            return str(token_resp.get("workspace_name") or "")
        if provider == "slack":
            return str((token_resp.get("team") or {}).get("name") or "")
    except Exception:
        pass
    return ""


def complete_oauth(state: str, code: str = "", error: str = "") -> dict:
    """Validate single-use CSRF state, exchange authorization code for tokens, and save sealed."""
    from . import connectors

    if error:
        return {"ok": False, "error": str(error)[:200], "origin": "*"}
    st_key = str(state or "").strip()
    if not st_key:
        return {"ok": False, "error": "Missing OAuth state.", "origin": "*"}

    with _lock:
        _prune_pending()
        sess = _pending.pop(st_key, None)
    if not sess:
        return {"ok": False, "error": "Authorization session expired or already used. Please try again.", "origin": "*"}

    origin = str(sess.get("origin") or "*")
    if not code:
        return {"ok": False, "error": "Missing authorization code.", "origin": origin}

    provider = sess["provider"]
    meta = OAUTH_PROVIDERS[provider]
    cid, csec = get_app_creds(provider)

    try:
        if provider == "google":
            form = {
                "code": code,
                "client_id": cid,
                "redirect_uri": sess["redirect_uri"],
                "grant_type": "authorization_code",
                "code_verifier": sess["verifier"],
            }
            if csec:
                form["client_secret"] = csec
            tok_data = _post_form(meta["token_url"], form)
            access_token = str(tok_data.get("access_token") or "")
            refresh_token = str(tok_data.get("refresh_token") or "")
            expires_in = int(tok_data.get("expires_in") or 3600)
        elif provider == "github":
            tok_data = _post_form(meta["token_url"], {
                "client_id": cid,
                "client_secret": csec,
                "code": code,
                "redirect_uri": sess["redirect_uri"],
            })
            if tok_data.get("error"):
                raise ValueError(str(tok_data.get("error_description") or tok_data["error"]))
            access_token = str(tok_data.get("access_token") or "")
            refresh_token = str(tok_data.get("refresh_token") or "")
            expires_in = int(tok_data.get("expires_in") or 0)
        elif provider == "notion":
            basic = base64.b64encode(f"{cid}:{csec}".encode("utf-8")).decode("ascii")
            tok_data = _post_json(
                meta["token_url"],
                {"grant_type": "authorization_code", "code": code, "redirect_uri": sess["redirect_uri"]},
                headers={"Authorization": f"Basic {basic}"},
            )
            access_token = str(tok_data.get("access_token") or "")
            refresh_token = ""
            expires_in = 0
        elif provider == "slack":
            tok_data = _post_form(meta["token_url"], {
                "client_id": cid,
                "client_secret": csec,
                "code": code,
                "redirect_uri": sess["redirect_uri"],
            })
            if not tok_data.get("ok"):
                raise ValueError(str(tok_data.get("error") or "Slack OAuth failed"))
            access_token = str(tok_data.get("access_token") or "")
            refresh_token = str(tok_data.get("refresh_token") or "")
            expires_in = int(tok_data.get("expires_in") or 0)
        else:
            raise ValueError("Unsupported provider.")

        if not access_token:
            raise ValueError("Provider did not return an access token.")

        expires_at = round(time.time() + expires_in, 2) if expires_in > 0 else 0.0
        hint = _fetch_account_hint(provider, access_token, tok_data)
        for pid in sess["plugins"]:
            connectors.connect(
                sess["uid"],
                pid,
                access_token,
                account_hint=hint,
                refresh_token=refresh_token,
                expires_at=expires_at,
            )
        return {
            "ok": True,
            "provider": provider,
            "provider_name": meta["name"],
            "plugins": sess["plugins"],
            "account_hint": hint,
            "origin": origin,
        }
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"Token exchange failed (HTTP {e.code}). Check your OAuth Client ID/Secret and Redirect URI.", "origin": origin}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200], "origin": origin}


def refresh_google_token(refresh_token: str) -> tuple[str, float] | None:
    """Silently refresh a Google OAuth access token using the sealed refresh_token."""
    if not refresh_token:
        return None
    cid, csec = get_app_creds("google")
    if not cid:
        return None
    try:
        form = {
            "client_id": cid,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        if csec:
            form["client_secret"] = csec
        data = _post_form(OAUTH_PROVIDERS["google"]["token_url"], form)
        tok = str(data.get("access_token") or "")
        exp = round(time.time() + int(data.get("expires_in") or 3600), 2)
        return (tok, exp) if tok else None
    except Exception:
        return None


def callback_html(result: dict) -> str:
    """Return a clean, self-closing HTML page that notifies the FULATO window via postMessage."""
    ok = bool(result.get("ok"))
    title = f"Connected {result.get('provider_name', 'Plugin')}!" if ok else "Connection not completed"
    sub = (
        f"Signed in as {result['account_hint']}. Returning to FULATO…"
        if ok and result.get("account_hint")
        else ("Authorized successfully. Returning to FULATO…" if ok else str(result.get("error") or "Please try again."))
    )
    origin = str(result.get("origin") or "*")
    payload = json.dumps({
        "type": "fulato:plugin-oauth",
        "ok": ok,
        "provider": result.get("provider", ""),
        "plugins": result.get("plugins", []),
        "account_hint": result.get("account_hint", ""),
        "error": result.get("error", ""),
    })
    safe_origin = json.dumps(origin)
    accent = "#10b981" if ok else "#f43f5e"
    icon = "&#10003;" if ok else "&#10005;"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>FULATO — {html.escape(title)}</title>
<style>
  body {{ margin:0; min-height:100vh; display:grid; place-items:center; background:#0b0d12; color:#eef0f5; font-family:system-ui,-apple-system,sans-serif; }}
  .card {{ width:min(400px,90vw); padding:28px; border-radius:18px; background:#151a25; border:1px solid rgba(255,255,255,.1); text-align:center; box-shadow:0 24px 60px rgba(0,0,0,.5); }}
  .ico {{ width:52px; height:52px; margin:0 auto 14px; border-radius:999px; display:grid; place-items:center; font-size:24px; font-weight:700; color:#fff; background:{accent}; }}
  h1 {{ margin:0 0 8px; font-size:18px; font-weight:600; }}
  p {{ margin:0; font-size:13.5px; color:#a3a9b8; line-height:1.5; }}
</style>
</head>
<body>
  <div class="card">
    <div class="ico">{icon}</div>
    <h1>{html.escape(title)}</h1>
    <p>{html.escape(sub)}</p>
  </div>
  <script>
    try {{
      if (window.opener) {{
        window.opener.postMessage({payload}, {safe_origin});
      }}
    }} catch (e) {{}}
    setTimeout(function () {{ try {{ window.close(); }} catch (e) {{}} }}, {900 if ok else 3200});
  </script>
</body>
</html>"""
