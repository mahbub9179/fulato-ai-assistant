"""User accounts, sign-in sessions, usage numbers and the admin-editable site content.

Everything is stored on this PC in data/:
  users.json     accounts (passwords are PBKDF2-SHA256 hashes with a random salt, never stored as text)
  sessions.json  sign-in sessions (only a SHA-256 of each token is stored)
  site.json      text, photo and features the admin can change; the app updates live
  usage.json     commands per day, for the admin dashboard

No password is ever written down, shown, logged or sent anywhere in readable form: only a salted hash is kept,
and nobody (the admin included) can read anyone's password back. The first start creates the admin account
with no password; the owner sets it on this PC (typed hidden, twice):
    .venv\\Scripts\\python -m assistant.accounts set-admin-password
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .config import DATA
from . import secure

USERS = DATA / "users.json"
SESSIONS = DATA / "sessions.json"
SITE = DATA / "site.json"
USAGE = DATA / "usage.json"
PHOTO = DATA / "owner_photo.webp"
AVATARS = DATA / "avatars"  # each person's own picture: <user id>.webp
ADMIN_NOTE = DATA / "admin-login.txt"      # old versions wrote the first admin password here: removed at start


def _sealed():
    return ADMIN_NOTE.with_suffix(".sealed")


def admin_note() -> str:
    """Passwords are never written down any more, so there is nothing to show."""
    return ""


def seal_admin_note() -> None:
    """Remove any written-down admin password left by an older version (plain or sealed): passwords stay only in people's heads."""
    ADMIN_NOTE.unlink(missing_ok=True)
    _sealed().unlink(missing_ok=True)


ITER = 310_000
SESSION_DAYS = 30
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")
_lock = threading.RLock()

DEFAULT_SITE = {
    "brand": "FULATO",
    "tagline": "Your personal assistant",
    "headline": "How can I help you today?",
    "subline": "Talk or type. I can open apps, read and fix documents, research, write and much more.",
    "owner_name": "Mahbub",
    "owner_role": "Admin",
    "announcement": "",
    "signup_open": False,  # closed until the owner opens it in Admin; customers are invited or created by an admin
    "tasks": [
        {"label": "Write anything", "short": "Write", "prompt": "Help me write "},
        {"label": "PDF & Documents", "short": "PDF & Docs", "prompt": "Fix this PDF: "},
        {"label": "Edit a video", "short": "Edit Video", "prompt": "Edit my video: "},
        {"label": "Write code", "short": "Code", "prompt": "Write code that "},
        {"label": "Research a topic", "short": "Research", "prompt": "Research "},
        {"label": "Open my apps", "short": "Apps", "prompt": ""},
    ],
    # parts of the app the admin can switch off for customers
    "features": {"video_studio": True},
    "oauth": {
        "google": {"client_id": "", "client_secret": ""},
        "facebook": {"client_id": "", "client_secret": ""},
    },
}
LIMITS = {"brand": 24, "tagline": 80, "headline": 90, "subline": 220, "owner_name": 40, "owner_role": 30,
          "announcement": 300}


# ── storage ──────────────────────────────────────────────────────────────────
def _read(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(default)


def _write(p: Path, data) -> None:
    DATA.mkdir(exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)  # atomic: a crash never leaves a half-written file


def _hash(password: str, salt: bytes | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITER)
    return salt.hex(), h.hex()


def _check(password: str, salt_hex: str, hash_hex: str) -> bool:
    _, h = _hash(password, bytes.fromhex(salt_hex))
    return hmac.compare_digest(h, hash_hex)


def _token_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def public_user(u: dict) -> dict:
    return {k: u.get(k) for k in ("id", "first", "last", "email", "role", "disabled", "created", "last_seen",
                                  "logins", "commands", "provider", "photo_v")}


# ── validation ───────────────────────────────────────────────────────────────
class Problem(ValueError):
    """A message that is safe to show to the user."""


def _clean_name(v, field: str) -> str:
    v = re.sub(r"\s+", " ", str(v or "")).strip()
    if not v:
        raise Problem(f"Please enter your {field}.")
    if len(v) > 40 or re.search(r"[<>{}\\/@]", v):
        raise Problem(f"That {field} doesn't look right.")
    return v


def _clean_email(v) -> str:
    v = str(v or "").strip().lower()
    if len(v) > 254 or not EMAIL_RE.fullmatch(v):
        raise Problem("Please enter a valid email address.")
    return v


def _check_password(p: str) -> str:
    p = str(p or "")
    if len(p) < 8:
        raise Problem("Password must be at least 8 characters.")
    if len(p) > 128:
        raise Problem("Password is too long (128 characters at most).")
    if p.isdigit() or len(set(p)) < 4 or p.lower() in ("password", "password1", "password123", "12345678", "123456789", "qwerty123",
                                                    "qwertyuiop", "iloveyou", "11111111", "abcd1234", "admin123", "letmein1", "welcome1"):
        raise Problem("Please choose a stronger password (mix letters and numbers).")
    return p


# ── users ────────────────────────────────────────────────────────────────────
def users() -> list[dict]:
    return _read(USERS, [])


def _save_users(us: list[dict]) -> None:
    _write(USERS, us)


def _find(us: list[dict], email: str = "", uid: str = "") -> dict | None:
    for u in us:
        if (email and u["email"] == email) or (uid and u["id"] == uid):
            return u
    return None


def _new_user(first: str, last: str, email: str, password: str | None, role: str, provider: str) -> dict:
    u = {"id": secrets.token_hex(8), "first": first, "last": last, "email": email, "role": role,
         "disabled": False, "created": time.time(), "last_seen": 0, "logins": 0, "commands": 0,
         "provider": provider, "salt": "", "hash": ""}
    if password:
        u["salt"], u["hash"] = _hash(password)
    return u


SET_ADMIN = r".venv\Scripts\python -m assistant.accounts set-admin-password"


def ensure_admin() -> None:
    """First start: make the admin account with no password; the owner sets one on this PC (nothing is written down)."""
    with _lock:
        us = users()
        if any(u.get("role") == "admin" for u in us):
            return
        us.insert(0, _new_user("Mahbub", "Admin", "admin@mahbub.app", None, "admin", "password"))
        _save_users(us)
    print(f"[FULATO] Set the admin password on this PC: {SET_ADMIN}", flush=True)


def set_admin_password(new: str) -> str:
    """Give the admin account a new password (the owner types it on this PC). Signs the admin out everywhere."""
    new = _check_password(new)
    with _lock:
        us = users()
        admin = next((u for u in us if u.get("role") == "admin"), None)
        if admin is None:
            raise Problem("There is no admin account yet. Start the app once first.")
        admin["salt"], admin["hash"] = _hash(new)
        admin["disabled"] = False
        _save_users(us)
        _drop_sessions(admin["id"])
    seal_admin_note()
    return admin["email"]


def signup(first, last, email, password) -> dict:
    first, last = _clean_name(first, "first name"), _clean_name(last, "last name")
    email, password = _clean_email(email), _check_password(password)
    with _lock:
        if not site().get("signup_open", False):
            raise Problem("New accounts are closed right now. Please contact the admin.")
        us = users()
        if _find(us, email=email):
            raise Problem("An account with this email already exists. Please sign in.")
        u = _new_user(first, last, email, password, "user", "password")
        us.append(u)
        _save_users(us)
    return u


_fails: dict[str, list[float]] = {}


def _throttled(key: str, limit: int = 6) -> bool:
    now = time.time()
    recent = [t for t in _fails.get(key, []) if now - t < 600]
    _fails[key] = recent
    return len(recent) >= limit


CLOUD_AUTH_URL = "https://mqmqhfmmpxrzdcaruhor.supabase.co"
CLOUD_AUTH_KEY = "sb_publishable_Y0ARvZnNtVYtyma42_Zryw_g4zNeLQU"


def _cloud_verify(email: str, password: str) -> dict | None:
    """Verify an email + password against FULATO Cloud Auth (Supabase) so accounts created
    on fulato.com or Android also sign in seamlessly on Windows PC (even after reinstall)."""
    if not email or not password or "@" not in email:
        return None
    try:
        import requests
        r = requests.post(
            f"{CLOUD_AUTH_URL}/auth/v1/token?grant_type=password",
            headers={"apikey": CLOUD_AUTH_KEY, "Content-Type": "application/json"},
            json={"email": email, "password": password},
            timeout=5,
        )
        if not r.ok:
            return None
        j = r.json()
        u = j.get("user") or {}
        if not j.get("access_token") or not u.get("email"):
            return None
        if not (u.get("email_confirmed_at") or u.get("confirmed_at")):
            return None  # an address nobody proved to own must not open the local account with that email
        meta = u.get("user_metadata") or {}
        first = str(meta.get("first") or meta.get("first_name") or email.split("@")[0] or "User").strip()[:40]
        last = str(meta.get("last") or meta.get("last_name") or "").strip()[:40]
        return {"email": str(u["email"]).strip().lower(), "first": first, "last": last}
    except Exception:
        return None


def login(email, password, ip: str = "") -> dict:
    email = str(email or "").strip().lower()
    key = f"{ip}|{email}"
    # one email: 6 wrong tries per 10 minutes; one device: 40 (so a guesser can't lock everyone else out)
    # and one email from anywhere: 20 per 10 minutes, so many devices together can't keep guessing one password
    if _throttled(key) or _throttled("ip|" + ip, 40) or _throttled("email|" + email, 20):
        raise Problem("Too many attempts. Please wait 10 minutes and try again.")
    with _lock:
        u = _find(users(), email=email)
    if not u or not u.get("hash"):
        _hash(str(password or ""), b"0" * 16)  # same time as a real check, so the answer's speed can't tell which emails exist
    if not u or not u.get("hash") or not _check(str(password or ""), u["salt"], u["hash"]):
        # Allow local PC sign-in (or open sign-up) to authenticate against FULATO Cloud Auth
        cloud = None
        # never for an admin: a cloud account with the same email must not replace the admin's own password
        if not (u and u.get("role") == "admin") and (
                ip in ("", "127.0.0.1", "::1", "localhost") or site().get("signup_open")):
            cloud = _cloud_verify(email, str(password or ""))
        if cloud:
            with _lock:
                us = users()
                u = _find(us, email=cloud["email"])
                if u:
                    if u.get("disabled"):
                        raise Problem("This account is turned off. Please contact the admin.")
                    if u.get("role") == "admin":
                        raise Problem("Wrong email or password.")
                    u["salt"], u["hash"] = _hash(str(password or ""))
                else:
                    # On a fresh local PC where only the unclaimed passwordless placeholder admin exists,
                    # let the first owner signing in on localhost claim the admin role.
                    has_claimed_admin = any(x.get("role") == "admin" and x.get("hash") for x in us)
                    is_local_ip = ip in ("", "127.0.0.1", "::1", "localhost")
                    role = "admin" if (not us or (is_local_ip and not has_claimed_admin)) else "user"
                    u = _new_user(cloud["first"], cloud["last"], cloud["email"], str(password or ""), role, "cloud")
                    us.append(u)
                _save_users(us)
        else:
            _fails.setdefault(key, []).append(time.time())
            _fails.setdefault("ip|" + ip, []).append(time.time())
            _fails.setdefault("email|" + email, []).append(time.time())
            if u and u.get("role") == "admin" and not u.get("hash") and ip in ("", "127.0.0.1", "::1", "localhost"):
                raise Problem(f"The admin password is not set yet. On this PC run: {SET_ADMIN}")
            raise Problem("Wrong email or password.")
    if u.get("disabled"):
        raise Problem("This account is turned off. Please contact the admin.")
    _fails.pop(key, None)
    return u


def change_password(uid: str, old: str, new: str, keep: str | None = None) -> None:
    new = _check_password(new)
    with _lock:
        us = users()
        u = _find(us, uid=uid)
        if not u:
            raise Problem("Account not found.")
        if u.get("hash") and not _check(str(old or ""), u["salt"], u["hash"]):
            raise Problem("Your current password is not correct.")
        u["salt"], u["hash"] = _hash(new)
        _save_users(us)
    _drop_sessions(uid, but=keep)  # a new password signs out every other device (someone may know the old one)
    if u.get("role") == "admin":
        seal_admin_note()


def update_profile(uid: str, first, last) -> dict:
    with _lock:
        us = users()
        u = _find(us, uid=uid)
        if not u:
            raise Problem("Account not found.")
        u["first"], u["last"] = _clean_name(first, "first name"), _clean_name(last, "last name")
        _save_users(us)
        return u


# ── sessions ─────────────────────────────────────────────────────────────────
def new_session(u: dict, agent: str = "") -> str:
    token = secrets.token_urlsafe(32)
    with _lock:
        ss = _read(SESSIONS, {})
        now = time.time()
        ss = {k: v for k, v in ss.items() if v.get("expires", 0) > now}
        ss[_token_key(token)] = {"uid": u["id"], "created": now, "expires": now + SESSION_DAYS * 86400,
                                 "agent": agent[:120]}
        _write(SESSIONS, ss)
        us = users()
        x = _find(us, uid=u["id"])
        if x:
            x["logins"] = x.get("logins", 0) + 1
            x["last_seen"] = now
            _save_users(us)
    return token


_seen: dict[str, float] = {}


def session_user(token: str | None) -> dict | None:
    if not token or len(token) > 100:
        return None
    key = _token_key(token)
    with _lock:
        s = _read(SESSIONS, {}).get(key)
        if not s or s.get("expires", 0) < time.time():
            return None
        us = users()
        u = _find(us, uid=s["uid"])
        if not u or u.get("disabled"):
            return None
        now = time.time()
        if now - _seen.get(u["id"], 0) > 60:  # remember activity, at most once a minute
            _seen[u["id"]] = now
            u["last_seen"] = now
            _save_users(us)
        return u


def end_session(token: str | None) -> None:
    if not token:
        return
    with _lock:
        ss = _read(SESSIONS, {})
        if ss.pop(_token_key(token), None):
            _write(SESSIONS, ss)


def _drop_sessions(uid: str, but: str | None = None) -> None:
    """Sign this person out everywhere (except the session `but`, the one they are using now)."""
    mine = _token_key(but) if but else None
    with _lock:
        ss = _read(SESSIONS, {})
        keep = {k: v for k, v in ss.items() if v.get("uid") != uid or k == mine}
        if len(keep) != len(ss):
            _write(SESSIONS, keep)


def verify_user_password(uid: str, password: str) -> bool:
    """Verify an account's password in constant time using PBKDF2-SHA256."""
    pw = str(password or "")
    if not uid or not pw:
        return False
    with _lock:
        u = _find(users(), uid=uid)
    if not u or not u.get("hash") or not u.get("salt"):
        _hash(pw, b"0" * 16)
        return False
    return bool(_check(pw, u["salt"], u["hash"]))


def revoke_all_sessions(keep_token: str = "") -> int:
    """Revoke every active session across all accounts (optionally keeping one host session)."""
    mine = _token_key(keep_token) if keep_token else None
    with _lock:
        ss = _read(SESSIONS, {})
        keep = {k: v for k, v in ss.items() if mine and k == mine}
        revoked = len(ss) - len(keep)
        if revoked > 0:
            _write(SESSIONS, keep)
        return revoked


def session_count() -> int:
    now = time.time()
    with _lock:
        ss = _read(SESSIONS, {})
    return sum(1 for v in ss.values() if isinstance(v, dict) and v.get("expires", 0) > now)


# ── usage ────────────────────────────────────────────────────────────────────
def count_command(uid: str | None) -> None:
    day = time.strftime("%Y-%m-%d")
    with _lock:
        usage = _read(USAGE, {})
        usage[day] = usage.get(day, 0) + 1
        if len(usage) > 120:
            for k in sorted(usage)[:-120]:
                usage.pop(k)
        _write(USAGE, usage)
        if uid:
            us = users()
            u = _find(us, uid=uid)
            if u:
                u["commands"] = u.get("commands", 0) + 1
                _save_users(us)


def dashboard(online_uids: set[str]) -> dict:
    us = users()
    now = time.time()
    usage = _read(USAGE, {})
    days = [time.strftime("%Y-%m-%d", time.localtime(now - i * 86400)) for i in range(13, -1, -1)]
    return {
        "users": len(us),
        "admins": sum(u.get("role") == "admin" for u in us),
        "disabled": sum(bool(u.get("disabled")) for u in us),
        "online": len(online_uids),
        "active_today": sum(now - u.get("last_seen", 0) < 86400 for u in us),
        "active_week": sum(now - u.get("last_seen", 0) < 7 * 86400 for u in us),
        "new_week": sum(now - u.get("created", 0) < 7 * 86400 for u in us),
        "commands_today": usage.get(days[-1], 0),
        "commands_total": sum(usage.values()),
        "chart": [{"day": d[5:], "n": usage.get(d, 0)} for d in days],
        "recent": [public_user(u) | {"online": u["id"] in online_uids}
                   for u in sorted(us, key=lambda u: -u.get("last_seen", 0))[:6]],
    }


def admin_update_user(actor: dict, uid: str, change: dict) -> dict:
    with _lock:
        us = users()
        u = _find(us, uid=uid)
        if not u:
            raise Problem("Account not found.")
        admins = [x for x in us if x.get("role") == "admin" and not x.get("disabled")]
        if "role" in change:
            role = "admin" if change["role"] == "admin" else "user"
            if u["role"] == "admin" and role != "admin" and len(admins) <= 1:
                raise Problem("There must always be at least one admin.")
            u["role"] = role
        if "disabled" in change:
            if u["id"] == actor["id"] and change["disabled"]:
                raise Problem("You can't turn off your own account.")
            u["disabled"] = bool(change["disabled"])
        if change.get("first") is not None:
            u["first"] = _clean_name(change["first"], "first name")
        if change.get("last") is not None:
            u["last"] = _clean_name(change["last"], "last name")
        if change.get("email") is not None:
            e = _clean_email(change["email"])
            if e != u["email"] and _find(us, email=e):
                raise Problem("Another account already uses this email.")
            u["email"] = e
        if change.get("password"):
            u["salt"], u["hash"] = _hash(_check_password(change["password"]))
        _save_users(us)
    if change.get("disabled") or change.get("password") or change.get("role") == "user":
        _drop_sessions(uid)  # sign them out everywhere
    return u


def admin_create_user(data: dict) -> dict:
    first, last = _clean_name(data.get("first"), "first name"), _clean_name(data.get("last"), "last name")
    email, password = _clean_email(data.get("email")), _check_password(data.get("password"))
    with _lock:
        us = users()
        if _find(us, email=email):
            raise Problem("An account with this email already exists.")
        u = _new_user(first, last, email, password, "admin" if data.get("role") == "admin" else "user", "password")
        us.append(u)
        _save_users(us)
    return u


def admin_delete_user(actor: dict, uid: str) -> None:
    with _lock:
        us = users()
        u = _find(us, uid=uid)
        if not u:
            return
        if u["id"] == actor["id"]:
            raise Problem("You can't delete your own account.")
        if u["role"] == "admin" and sum(x.get("role") == "admin" for x in us) <= 1:
            raise Problem("There must always be at least one admin.")
        _save_users([x for x in us if x["id"] != uid])
    _drop_sessions(uid)


# ── site content (admin-editable, live) ──────────────────────────────────────
def site() -> dict:
    s = _read(SITE, {})
    out = copy.deepcopy(DEFAULT_SITE)
    for k, v in s.items():
        if k == "oauth" and isinstance(v, dict):
            for p in out["oauth"]:
                out["oauth"][p].update({kk: secure.unseal(str(vv)) for kk, vv in (v.get(p) or {}).items()
                                        if kk in ("client_id", "client_secret")})
        elif k == "features" and isinstance(v, dict):
            out["features"].update({kk: bool(vv) for kk, vv in v.items() if kk in out["features"]})
        elif k in out:
            out[k] = v
    return out


ONLINE = DATA / "online_site.json"  # the last online settings, so they also apply without internet


def refresh_online() -> bool:
    """Read what the online admin set for every FULATO app (public, no account sent). True when something changed."""
    import requests
    r = requests.get(f"{CLOUD_AUTH_URL}/rest/v1/app_settings",
                     params={"select": "announcement,tagline,headline,subline,video_studio"},
                     headers={"apikey": CLOUD_AUTH_KEY}, timeout=10)
    if not r.ok:
        return False
    rows = r.json()
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return False
    new = {k: str(rows[0].get(k) or "").strip()[:LIMITS[k]] for k in ("announcement", "tagline", "headline", "subline")}
    new["video_studio"] = rows[0].get("video_studio") is not False
    if new == _read(ONLINE, {}):
        return False
    with _lock:
        _write(ONLINE, new)
    return True


def _site_with_online() -> dict:
    """This PC's settings, with the online ones where this PC's admin set nothing. Online can hide Video Studio from
    members, never open it."""
    s, o = site(), _read(ONLINE, {})
    s["announcement"] = s["announcement"] or str(o.get("announcement") or "")
    for k in ("tagline", "headline", "subline"):
        if s[k] == DEFAULT_SITE[k] and o.get(k):
            s[k] = str(o[k])
    if o.get("video_studio") is False:
        s["features"]["video_studio"] = False
    return s


def feature(name: str) -> bool:
    return bool(_site_with_online()["features"].get(name))


def public_site() -> dict:
    s = _site_with_online()
    o = s.pop("oauth")
    s["sign_in_with"] = [p for p, c in o.items() if c["client_id"] and c["client_secret"]]
    s["photo_v"] = int(PHOTO.stat().st_mtime) if PHOTO.exists() else 0
    if not s["features"]["video_studio"]:  # nothing about video editing shows while it is off
        s["tasks"] = [t for t in s["tasks"] if "video" not in (t["label"] + t["prompt"]).lower()]
    return s


def admin_site() -> dict:
    s = site()
    for c in s["oauth"].values():  # never send a saved secret back to the browser
        c["has_secret"] = bool(c["client_secret"])
        c["client_secret"] = ""
    s["photo_v"] = int(PHOTO.stat().st_mtime) if PHOTO.exists() else 0
    return s


def save_site(new: dict) -> dict:
    with _lock:
        cur = site()
        for k, limit in LIMITS.items():
            if k in new:
                v = str(new[k] or "").strip()[:limit]
                if k in ("brand", "headline", "owner_name") and not v:
                    raise Problem(f"'{k.replace('_', ' ')}' can't be empty.")
                cur[k] = v
        if "signup_open" in new:
            cur["signup_open"] = bool(new["signup_open"])
        if isinstance(new.get("features"), dict):
            cur["features"].update({k: bool(v) for k, v in new["features"].items() if k in cur["features"]})
        if isinstance(new.get("tasks"), list):
            tasks = []
            for t in new["tasks"][:8]:
                label = str(t.get("label", "")).strip()[:40]
                if label:
                    tasks.append({"label": label, "short": (str(t.get("short", "")).strip() or label)[:16],
                                  "prompt": str(t.get("prompt", ""))[:200]})
            cur["tasks"] = tasks
        if isinstance(new.get("oauth"), dict):
            for p in cur["oauth"]:
                c = new["oauth"].get(p) or {}
                if "client_id" in c:
                    cur["oauth"][p]["client_id"] = str(c["client_id"] or "").strip()[:300]
                if c.get("client_secret"):  # empty means "keep the saved secret"
                    cur["oauth"][p]["client_secret"] = str(c["client_secret"]).strip()[:300]
                if c.get("clear"):
                    cur["oauth"][p] = {"client_id": "", "client_secret": ""}
        for p in cur.get("oauth", {}):
            cur["oauth"][p]["client_secret"] = secure.seal(cur["oauth"][p].get("client_secret", ""))
        _write(SITE, cur)
    return public_site()


def save_photo(data: bytes, path: Path = PHOTO) -> None:
    if len(data) > 8 * 1024 * 1024:
        raise Problem("That picture is too large (8 MB at most).")
    from io import BytesIO

    from PIL import Image, ImageOps
    try:
        im = Image.open(BytesIO(data))
        im = ImageOps.exif_transpose(im).convert("RGB")
    except Exception:
        raise Problem("That file is not a picture.")
    side = min(im.size)
    left, top = (im.width - side) // 2, (im.height - side) // 2
    im = im.crop((left, top, left + side, top + side)).resize((384, 384), Image.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    im.save(tmp, "WEBP", quality=88)
    os.replace(tmp, path)


def user_photo(uid: str) -> Path:
    return AVATARS / f"{re.sub(r'[^0-9a-f]', '', uid)}.webp"


def set_user_photo(uid: str, data: bytes | None) -> dict:
    """Save (or with None remove) a person's own picture; it shows on their greeting."""
    with _lock:
        us = users()
        u = _find(us, uid=uid)
        if not u:
            raise Problem("Account not found.")
        if data is None:
            user_photo(uid).unlink(missing_ok=True)
            u["photo_v"] = 0
        else:
            save_photo(data, user_photo(uid))
            u["photo_v"] = int(time.time())
        _save_users(us)
        return u


# ── sign in with Google / Facebook (free; the admin adds the app keys) ────────
OAUTH = {
    "google": {"auth": "https://accounts.google.com/o/oauth2/v2/auth",
               "token": "https://oauth2.googleapis.com/token",
               "scope": "openid email profile"},
    "facebook": {"auth": "https://www.facebook.com/v19.0/dialog/oauth",
                 "token": "https://graph.facebook.com/v19.0/oauth/access_token",
                 "scope": "email,public_profile"},
}
_flows: dict[str, dict] = {}   # state -> {provider, poll, t}
_done: dict[str, dict] = {}    # poll id -> {token | error, t}


def oauth_begin(provider: str, redirect_uri: str) -> dict:
    if provider not in OAUTH:
        raise Problem("Unknown sign-in provider.")
    c = site()["oauth"][provider]
    if not (c["client_id"] and c["client_secret"]):
        raise Problem(f"Sign in with {provider.title()} is not set up yet.")
    now = time.time()
    for d in (_flows, _done):
        for k in [k for k, v in d.items() if now - v["t"] > 600]:
            d.pop(k, None)
    state, poll = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    _flows[state] = {"provider": provider, "poll": poll, "t": now, "redirect": redirect_uri}
    q = {"client_id": c["client_id"], "redirect_uri": redirect_uri, "response_type": "code",
         "scope": OAUTH[provider]["scope"], "state": state}
    if provider == "google":
        q["prompt"] = "select_account"
    return {"url": OAUTH[provider]["auth"] + "?" + urllib.parse.urlencode(q), "poll": poll}


def _http_json(url: str, data: dict | None = None, headers: dict | None = None) -> dict:
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def oauth_finish(state: str, code: str, error: str = "", agent: str = "") -> tuple[bool, str]:
    flow = _flows.pop(state or "", None)
    if not flow or time.time() - flow["t"] > 600:
        return False, "This sign-in link has expired. Please try again from the app."
    poll, provider = flow["poll"], flow["provider"]
    try:
        if error or not code:
            raise Problem("Sign-in was cancelled.")
        c = site()["oauth"][provider]
        tok = _http_json(OAUTH[provider]["token"], {"client_id": c["client_id"], "client_secret": c["client_secret"],
                                                     "code": code, "redirect_uri": flow["redirect"],
                                                     "grant_type": "authorization_code"})
        access = tok.get("access_token")
        if not access:
            raise Problem("The provider did not sign you in.")
        if provider == "google":
            p = _http_json("https://openidconnect.googleapis.com/v1/userinfo",
                           headers={"Authorization": "Bearer " + access})
            if not p.get("email_verified"):
                raise Problem("Your Google email is not verified.")
            email, first, last = p.get("email", ""), p.get("given_name", ""), p.get("family_name", "")
        else:
            p = _http_json("https://graph.facebook.com/me?" + urllib.parse.urlencode(
                {"fields": "id,first_name,last_name,email", "access_token": access}))
            email, first, last = p.get("email", ""), p.get("first_name", ""), p.get("last_name", "")
            if not email:
                raise Problem("Facebook did not share an email address. Please create an account with email.")
        email = _clean_email(email)
        with _lock:
            us = users()
            u = _find(us, email=email)
            if u is None:
                if not site().get("signup_open", False):
                    raise Problem("New accounts are closed right now.")
                u = _new_user(_clean_name(first or email.split("@")[0], "first name"),
                              _clean_name(last or "-", "last name"), email, None, "user", provider)
                us.append(u)
                _save_users(us)
        if u.get("disabled"):
            raise Problem("This account is turned off. Please contact the admin.")
        _done[poll] = {"token": new_session(u, agent), "t": time.time()}
        return True, f"Signed in as {u['first']}."
    except Problem as e:
        _done[poll] = {"error": str(e), "t": time.time()}
        return False, str(e)
    except Exception:
        _done[poll] = {"error": "Sign-in failed. Please try again.", "t": time.time()}
        return False, "Sign-in failed. Please try again."


def oauth_poll(poll: str) -> dict:
    r = _done.pop(poll or "", None)
    return r or {"waiting": True}


if __name__ == "__main__":
    if sys.argv[1:] in (["set-admin-password"], ["reset-admin"]):
        # the owner types the new password here, hidden; it is never shown, logged or written down
        import getpass
        try:
            new = _check_password(getpass.getpass("New admin password (hidden, nothing shows while you type): "))
            if getpass.getpass("Type it again: ") != new:
                raise Problem("The two passwords are not the same. Nothing changed.")
            set_admin_password(new)
            who = next((u["email"] for u in users() if u.get("role") == "admin"), "the admin")
            print(f"Done. Sign in as {who} with the password you just typed.")
        except Problem as e:
            print(e)
    elif sys.argv[1:] == ["show-admin"]:
        print("Passwords are never stored or shown. To choose a new admin password run: " + SET_ADMIN)
    else:
        print("Usage: python -m assistant.accounts set-admin-password")
