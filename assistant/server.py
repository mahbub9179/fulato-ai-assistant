"""Local server for every client: the desktop app, a browser (http://localhost:8765) and the phone app.

Requests from this PC need nothing extra. Requests from other devices (phones on the same Wi-Fi) must
send the pair code shown in Settings, as the X-Token header or ?token=..."""
from __future__ import annotations

import asyncio
import logging
import datetime
import collections
import ipaddress
import json
import os
import re
import secrets
import ssl
import subprocess
import tempfile
import threading
import time
from pathlib import Path
import urllib.parse

import psutil
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import accounts, tools
from .accounts import Problem
from .config import DATA, ROOT
from . import bloom_local, bloom_share, bloom_store, checks, devices, mcp_client, safety, screen_pilot, secure, tls

LOCAL = {"127.0.0.1", "::1", "localhost"}
UI_DIST = ROOT / "app" / "dist"


class Hub:
    """Connects the assistant (threads) with the web clients (asyncio)."""

    def __init__(self, name: str):
        self.name = name
        self.state = "starting"
        self.status = "Starting..."
        self.recent = collections.deque(maxlen=40)
        self.clients: set[WebSocket] = set()
        self.online: dict[WebSocket, str] = {}  # socket -> signed-in user id
        self.admins: set[WebSocket] = set()
        self.local_admins: set[WebSocket] = set()  # admins on this PC: the only ones who can approve actions
        self.sessions: dict[WebSocket, str] = {}  # socket -> the sign-in session it was opened with
        self.loop: asyncio.AbstractEventLoop | None = None

    # Events that belong to one conversation. They only ever go to the account that is talking, never to everyone:
    # streamed answer pieces ("partial") and the thinking/speaking state used to reach every signed-in account.
    PRIVATE = {"user", "reply", "partial", "state"}

    @staticmethod
    def talker() -> str:
        """The account the current conversation belongs to. The PC itself (voice, wake word, timers) is the owner's
        admin account."""
        uid = tools.who()["uid"]
        if not uid:
            try:
                uid = next((u["id"] for u in accounts.users() if u.get("role") == "admin"), "")
            except Exception:
                uid = ""
        return uid or "admin"

    def emit(self, kind: str, /, to: str | None = None, **data) -> None:
        """to: "admin" (every admin), "local_admin", a user id (only that account), or None (everyone).
        Conversation events (PRIVATE) default to the account that is talking, never to everyone."""
        if to is None and kind in self.PRIVATE:
            to = self.talker()
        ev = {"type": kind, "t": time.time(), **data, **({"to": to} if to else {})}
        if kind == "state":
            self.state = data.get("state", self.state)
        elif kind == "status":
            self.status = data.get("text", self.status)
        elif kind in ("user", "reply"):
            self.recent.append(ev)
            for old in [e for e in self.recent if e.get("thumbs")][:-4]:  # pictures are big: keep the last few
                old.pop("thumbs", None)
        if self.loop:
            asyncio.run_coroutine_threadsafe(self._broadcast(ev), self.loop)

    def may_see(self, ws, ev: dict) -> bool:
        to = ev.get("to")
        if to == "local_admin":
            return ws in self.local_admins
        return not to or (ws in self.admins if to == "admin" else self.online.get(ws) == to)

    def drop(self, session: str | None = None, uid: str | None = None, code: int = 4403) -> None:
        """Close live connections of a session that ended (sign-out) or of an account that was disabled or
        deleted, so nothing more reaches a screen that is no longer signed in."""
        socks = [ws for ws in list(self.clients) if (session and self.sessions.get(ws) == session)
                 or (uid and self.online.get(ws) == uid)]
        for ws in socks:
            self.forget(ws)
            if self.loop:
                asyncio.run_coroutine_threadsafe(ws.close(code=code), self.loop)

    def drop_remote(self, code: int = 4403) -> int:
        """Disconnect every non-local WebSocket immediately (used by the lockdown)."""
        socks = [ws for ws in list(self.clients) if ws not in self.local_admins]
        for ws in socks:
            self.forget(ws)
            if self.loop:
                asyncio.run_coroutine_threadsafe(ws.close(code=code), self.loop)
        return len(socks)

    def forget(self, ws) -> None:
        self.clients.discard(ws)
        self.online.pop(ws, None)
        self.admins.discard(ws)
        self.local_admins.discard(ws)
        self.sessions.pop(ws, None)

    def recent_for(self, user: dict) -> list:
        return [e for e in self.recent if not e.get("to") or
                (user.get("role") == "admin" if e["to"] == "admin" else e["to"] == user["id"])]

    async def _broadcast(self, ev: dict) -> None:
        msg = json.dumps(ev, ensure_ascii=False)
        for ws in list(self.clients):
            if not self.may_see(ws, ev):
                continue
            try:
                await ws.send_text(msg)
            except Exception:
                self.forget(ws)


def pair_code(new: bool = False) -> str:
    f = DATA / "pair_code.txt"
    DATA.mkdir(exist_ok=True)
    if new or not f.exists():
        f.write_text(f"{secrets.randbelow(10 ** 6):06d}", encoding="utf-8")
    return f.read_text(encoding="utf-8").strip()


def lan_ips() -> list[str]:
    ips = []
    for addrs in psutil.net_if_addrs().values():
        for a in addrs:
            ip = getattr(a, "address", "")
            if a.family.name == "AF_INET" and (ip.startswith("192.168.") or ip.startswith("10.")
                                                or (ip.startswith("172.") and 16 <= int(ip.split(".")[1]) <= 31)):
                ips.append(ip)
    return ips


def remote_ips() -> list[str]:
    """This PC's address in the owner's private Tailscale network. It works from anywhere and does not change."""
    net = ipaddress.ip_network("100.64.0.0/10")
    return [a.address for name, addrs in psutil.net_if_addrs().items() if "tailscale" in name.lower()
            for a in addrs if a.family.name == "AF_INET" and ipaddress.ip_address(a.address) in net]


def server_cert(force: bool = False) -> tls.CertInfo:
    """Phones trust one exact certificate, so a new one disconnects them. The router can change the Wi-Fi address at
    any time; with a Tailscale address, only that one has to be in the certificate."""
    remote = remote_ips()
    return tls.ensure_cert(ips=remote + lan_ips(), force=force, required=remote or None)


def stats() -> dict:
    """CPU, RAM, disk and graphics card, the same numbers as Task Manager."""
    from . import sysstats
    return sysstats.stats()


class Text(BaseModel):
    text: str = ""
    speak: bool = True
    images: list[str] = []  # base64 JPEG/PNG, without the data: prefix
    mode: str = ""  # a member's own Auto / Online / Offline choice; it can only narrow what the PC allows
    model: str = ""  # "" or "auto" = Auto; otherwise the exact model from /api/ws/info


class PairBody(BaseModel):
    name: str = ""


class HaltBody(BaseModel):
    on: bool = True


class Answer(BaseModel):
    allow: bool = False


class Action(BaseModel):
    name: str
    args: dict = {}


def tls_port_for(cfg: dict) -> int:
    srv = cfg.get("server") or {}
    return int(srv.get("tls_port") or (int(srv.get("port", 8765)) + 1))


def create_app(hub: Hub, asst) -> FastAPI:
    enable_docs = os.environ.get("FULATO_ENABLE_DOCS") == "1"
    app = FastAPI(
        title="Assistant local API",
        docs_url="/docs" if enable_docs else None,
        redoc_url="/redoc" if enable_docs else None,
        openapi_url="/openapi.json" if enable_docs else None,
    )
    # Only the phone app (Capacitor serves it from http://localhost) is a cross-origin caller. The desktop app
    # and the browser page are served by this engine itself, so they are same-origin and need no CORS entry.
    APP_ORIGINS = ["http://localhost", "https://localhost", "capacitor://localhost"]
    app.add_middleware(CORSMiddleware, allow_origins=APP_ORIGINS, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Content-Type", "X-Session", "X-Token", "X-Filename", "Authorization"])

    PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "forwarded", "cf-connecting-ip", "cf-ray", "x-real-ip")

    def is_local(host: str | None, headers=None) -> bool:
        """True only for a request made on this PC itself. A tunnel (cloudflared, ngrok…) also connects from
        127.0.0.1, so anything that came through a proxy, or asked for a public host name, is not local."""
        if (host or "") not in LOCAL:
            return False
        if headers is None:
            return True
        if any(h in headers for h in PROXY_HEADERS):
            return False
        name = (headers.get("host") or "").rsplit(":", 1)[0].strip("[]").lower()
        return name in ("localhost", "127.0.0.1", "::1", "")

    def trusted_origin(origin: str | None, host_header: str | None) -> bool:
        """A request from this PC skips the pair code only if no other website sent it.
        Browsers add an Origin header to cross-site requests; our own page has Origin == its own host."""
        if not origin:
            return True  # not from a web page (desktop app, curl, the Python side)
        o = origin.split("://", 1)[-1].rstrip("/")
        return bool(host_header) and o == host_header

    accounts.ensure_admin()
    accounts.seal_admin_note()  # no password in plain text on disk
    PUBLIC = {"/api/ping", "/api/site", "/api/site/photo", "/api/auth/signup", "/api/auth/login", "/api/devices/pair",
              "/api/remote/dispatch", "/api/billing/webhook", "/api/plugins/oauth/callback"}
    safety.attach(hub)
    screen_pilot.pilot.attach(hub)
    secure.lock_down(DATA)  # only this Windows user may read data/ (accounts, keys, tokens)
    secure.migrate()  # API keys, bot token and OAuth secrets saved before sealing existed

    def is_public(path: str) -> bool:
        return path in PUBLIC or path.startswith("/api/auth/oauth/")

    # Customers can chat, search, use skills and agents, and keep their own reminders, notes and memory. Anything
    # that controls the owner's PC (apps, buttons, mic, speakers), changes shared settings, installs code or uses the
    # owner's credentials (API keys, Telegram) is for admins only.
    OWNER_PATHS = ("/api/apps", "/api/action", "/api/mic", "/api/listen", "/api/stop", "/api/telegram", "/api/settings",
                   "/api/apis")
    OWNER_WRITES = ("/api/skills", "/api/agents", "/api/plugins/oauth/apps")  # /api/providers: every account manages its own keys

    BLOOM_OWNER = tuple("/api/pilot/" + p for p in ("bloom", "offline", "options", "answer", "undo", "history", "learn", "lessons",
                                                    "jobs", "files", "phone-ack"))

    def admin_only(path: str, method: str) -> bool:
        if (
            path.startswith(("/api/admin/", "/api/mcp"))
            or path.startswith(("/api/knowledge/folders", "/api/remote/devices", "/api/remote/pair", "/api/remote/revoke"))
            or path.startswith("/api/tls/")
            or path.startswith(BLOOM_OWNER)
            or path == "/api/pair"
        ):
            return True
        if any(path == p or path.startswith(p + "/") for p in OWNER_PATHS):
            return method != "GET" or path in ("/api/apps", "/api/apis")
        return method != "GET" and any(path == p or path.startswith(p + "/") for p in OWNER_WRITES)

    def is_admin(request: Request) -> bool:
        return (getattr(request.state, "user", None) or {}).get("role") == "admin"

    bad_tokens: dict[str, list[float]] = {}  # ip -> times a wrong pair code was sent
    sent: dict[str, list[float]] = {}  # account -> recent command times
    key_tests: dict[str, list[float]] = {}  # account -> recent API key checks (each one calls an outside service)

    def too_many(store: dict, key: str, limit: int, window: float) -> bool:
        now = time.time()
        hits = [t for t in store.get(key, []) if now - t < window]
        store[key] = hits
        return len(hits) >= limit

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/") and request.method != "OPTIONS" and path not in ("/api/ping", "/api/site/photo"):
            token = request.headers.get("x-token") or request.query_params.get("token")
            local = is_local(request.client.host if request.client else None, request.headers) and \
                trusted_origin(request.headers.get("origin"), request.headers.get("host"))
            ip = request.client.host if request.client else "?"
            request.state.local = local
            if safety.sos_active() and not local:
                return JSONResponse(
                    {"error": "FULATO is locked. Unlock it on the PC."},
                    status_code=423,
                )
            origin_hdr = request.headers.get("origin")
            if (
                request.method in ("POST", "PUT", "PATCH", "DELETE")
                and not is_public(path)
                and origin_hdr
                and not trusted_origin(origin_hdr, request.headers.get("host"))
                and origin_hdr.strip().lower() not in ("http://localhost", "https://localhost", "capacitor://localhost", "http://127.0.0.1", "http://tauri.localhost", "https://tauri.localhost")
            ):
                return JSONResponse({"error": "Cross-origin request blocked."}, status_code=403)
            if not local and too_many(bad_tokens, ip, 10, 900):
                return JSONResponse({"error": "Too many wrong pair codes. Try again in 15 minutes."}, status_code=429)
            if not local:
                # The 6-digit pair code only buys a device token (POST /api/devices/pair). Everything else needs
                # that device's own token, which the owner can revoke and which expires when unused.
                if path == "/api/devices/pair" and request.method == "POST":
                    ok = secrets.compare_digest(str(token or ""), pair_code())
                else:
                    ok = await asyncio.to_thread(devices.check, str(token or ""), ip) is not None
                if not ok:
                    bad_tokens.setdefault(ip, []).append(time.time())
                    return JSONResponse({"error": "pair code needed"}, status_code=401)
            if path in ("/api/listen", "/api/anywhere/grab", "/api/anywhere/dictate") and request.method == "POST" and local and not request.headers.get("x-session"):
                pass  # the desktop app's hotkeys on this PC (no account): nothing is given back to the caller
            elif not is_public(path):
                sess = request.headers.get("x-session") or (  # an <img> tag can't send headers
                    request.query_params.get("session") if (path.startswith("/api/ws/apps/icon/") or path == "/api/auth/photo" or (path.startswith("/api/ws/files/") and path.endswith("/raw"))) and request.method == "GET"
                    else None)
                user = await asyncio.to_thread(accounts.session_user, sess)
                if not user:
                    return JSONResponse({"error": "sign in needed", "signin": True}, status_code=401)
                if admin_only(path, request.method) and user.get("role") != "admin":
                    return JSONResponse({"error": "Only an admin can change this. Ask the admin, or sign in "
                                                  "with an admin account."}, status_code=403)
                if path.startswith("/api/pilot") and not local and user.get("role") != "admin":
                    return JSONResponse({"error": "Only an admin can use Bloom remotely."}, status_code=403)
                request.state.user = user
                tools.set_who(user, remote=not local)
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if resp.headers.get("content-type", "").startswith("text/html"):
            resp.headers.setdefault("Cache-Control", "no-cache")  # else a browser may show the page from before an update
        resp.headers.setdefault("Permissions-Policy", "geolocation=(), payment=(), usb=()")
        resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        # no other site may frame the app, load plugins or change where links point
        resp.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'; object-src 'none'; base-uri 'self'")
        if request.url.scheme == "https":
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return resp

    def fail(e: Exception, code: int = 400):
        return JSONResponse({"error": wsp.safe_error(e)}, status_code=code)

    def push_site():
        hub.emit("site", site=accounts.public_site())

    # ── accounts ────────────────────────────────────────────────────────────
    @app.get("/api/site")
    def get_site():
        return accounts.public_site()

    @app.get("/api/site/photo")
    def site_photo():
        p = accounts.PHOTO if accounts.PHOTO.exists() else UI_DIST / "owner.webp"
        if not p.exists():
            return JSONResponse({"error": "no photo"}, status_code=404)
        return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "no-cache"})

    def signed_in(u: dict, request: Request) -> dict:
        token = accounts.new_session(u, request.headers.get("user-agent", ""))
        return {"session": token, "user": accounts.public_user(u)}

    @app.post("/api/auth/signup")
    def signup(body: dict, request: Request):
        try:
            u = accounts.signup(body.get("first"), body.get("last"), body.get("email"), body.get("password"))
        except Problem as e:
            return fail(e)
        hub.emit("users")
        return signed_in(u, request)

    @app.post("/api/auth/login")
    def login(body: dict, request: Request):
        ip = request.client.host if request.client else ""
        try:
            u = accounts.login(body.get("email"), body.get("password"), ip)
        except Problem as e:
            try:
                from . import security_audit
                security_audit.record("login_failed", actor=str(body.get("email") or "unknown")[:80], ip=ip, severity="warn", detail=str(e))
            except Exception:
                pass
            return fail(e, 401)
        return signed_in(u, request)

    @app.get("/api/auth/me")
    def me(request: Request):
        return {"user": accounts.public_user(request.state.user)}

    @app.post("/api/auth/logout")
    def logout(request: Request):
        accounts.end_session(request.headers.get("x-session"))
        hub.drop(session=request.headers.get("x-session"))  # its live connection stops receiving at once
        return {"ok": True}

    # ── privacy centre: my devices, my data, the owner's backups ───────────
    from . import privacy

    @app.get("/api/privacy")
    def privacy_page(request: Request):
        u = request.state.user
        own = u.get("role") == "admin" and request.state.local
        return {"sessions": privacy.sessions(u["id"], request.headers.get("x-session")), "backups": privacy.backups() if own else None}

    @app.delete("/api/privacy/sessions/{sid}")
    def privacy_sign_out(sid: str, request: Request):
        u, tok = request.state.user, request.headers.get("x-session")
        try:
            if sid == "others":
                accounts._drop_sessions(u["id"], but=tok)
                gone = None
            else:
                gone = privacy.end_session(u["id"], sid, tok)
        except Problem as e:
            return fail(e)
        for t in {t for ws, t in list(hub.sessions.items()) if hub.online.get(ws) == u["id"] and t != tok
                  and gone in (None, accounts._token_key(t))}:
            hub.drop(session=t)  # its live connection stops receiving at once
        return {"sessions": privacy.sessions(u["id"], tok)}

    @app.post("/api/privacy/export")
    def privacy_export(request: Request):
        from starlette.background import BackgroundTask
        u, out = request.state.user, privacy.temp_zip()
        try:
            chat = [{k: e.get(k) for k in ("type", "text", "t")} for e in hub.recent_for(u) if e.get("type") in ("user", "reply")]
            privacy.export(u, chat, out)
        except Exception as e:
            out.unlink(missing_ok=True)
            return fail(e)
        return FileResponse(out, media_type="application/zip", filename="fulato-my-data.zip",
                            background=BackgroundTask(lambda: out.unlink(missing_ok=True)))

    def owner_here(request: Request) -> JSONResponse | None:
        if request.state.user.get("role") == "admin" and request.state.local:
            return None
        return JSONResponse({"error": "Backups can only be made and restored by the owner, on the PC itself."}, status_code=403)

    def _backup(request: Request, fn):
        if (r := owner_here(request)):
            return r
        try:
            return {"result": fn(), "backups": privacy.backups()}
        except Exception as e:
            return fail(e)

    @app.post("/api/privacy/backups")
    def backup_make(body: dict, request: Request):
        return _backup(request, lambda: privacy.make_backup(str(body.get("lock") or ""), bool(body.get("studio"))))

    @app.delete("/api/privacy/backups/{name}")
    def backup_delete(name: str, request: Request):
        return _backup(request, lambda: privacy.delete_backup(name))

    @app.post("/api/privacy/backups/{name}/restore")
    def backup_restore(name: str, body: dict, request: Request):
        return _backup(request, lambda: privacy.prepare_restore(name, str(body.get("lock") or "")))

    @app.delete("/api/privacy/restore")
    def backup_restore_cancel(request: Request):
        return _backup(request, privacy.cancel_restore)

    @app.post("/api/auth/profile")
    def profile(body: dict, request: Request):
        try:
            u = accounts.update_profile(request.state.user["id"], body.get("first"), body.get("last"))
        except Problem as e:
            return fail(e)
        return {"user": accounts.public_user(u)}

    @app.post("/api/auth/photo")
    async def my_photo(request: Request, file: UploadFile = File(...)):
        try:
            u = await asyncio.to_thread(accounts.set_user_photo, request.state.user["id"],
                                        await file.read(8 * 1024 * 1024 + 1))
        except Problem as e:
            return fail(e)
        return {"user": accounts.public_user(u)}

    @app.delete("/api/auth/photo")
    def my_photo_reset(request: Request):
        return {"user": accounts.public_user(accounts.set_user_photo(request.state.user["id"], None))}

    @app.get("/api/auth/photo")
    def my_photo_file(request: Request):
        p = accounts.user_photo(request.state.user["id"])
        if not p.exists():
            return JSONResponse({"error": "no photo"}, status_code=404)
        return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "no-cache"})

    @app.post("/api/auth/password")
    def password(body: dict, request: Request):
        try:
            accounts.change_password(request.state.user["id"], body.get("old", ""), body.get("new", ""), keep=request.headers.get("x-session"))
        except Problem as e:
            return fail(e)
        return {"ok": True}

    def oauth_redirect(provider: str) -> str:
        return f"http://localhost:{asst.cfg['server']['port']}/api/auth/oauth/{provider}/callback"

    @app.post("/api/auth/oauth/{provider}/begin")
    def oauth_begin(provider: str):
        try:
            return accounts.oauth_begin(provider, oauth_redirect(provider))
        except Problem as e:
            return fail(e)

    @app.get("/api/auth/oauth/{provider}/callback", response_class=HTMLResponse)
    async def oauth_callback(provider: str, request: Request, state: str = "", code: str = "", error: str = ""):
        import html
        ok, msg = await asyncio.to_thread(accounts.oauth_finish, state, code, error,
                                          request.headers.get("user-agent", ""))
        if ok:
            hub.emit("users")
        color = "#38bdf8" if ok else "#f87171"
        return (f"<!doctype html><meta charset=utf-8><title>FULATO</title><body style='background:#060a12;"
                f"color:#e2e8f0;font-family:system-ui;display:grid;place-items:center;height:100vh;margin:0'>"
                f"<div style='text-align:center'><h2 style='color:{color}'>{html.escape(msg)}</h2>"
                f"<p>You can close this tab and go back to the app.</p></div>")

    @app.get("/api/auth/oauth/poll/{poll}")
    def oauth_poll(poll: str):
        r = accounts.oauth_poll(poll)
        if r.get("token"):
            u = accounts.session_user(r["token"])
            return {"session": r["token"], "user": accounts.public_user(u) if u else None}
        return r

    # ── admin ───────────────────────────────────────────────────────────────
    def online_uids() -> set[str]:
        return set(hub.online.values())

    # ── paired devices, emergency stop, approvals ───────────────────────────
    @app.post("/api/devices/pair")
    def devices_pair(body: PairBody, request: Request):
        ip = request.client.host if request.client else ""
        return {"token": devices.pair(body.name or request.headers.get("user-agent", "")[:60], ip)}

    @app.get("/api/admin/devices")
    def devices_list():
        return {"devices": devices.listing(), "halted": safety.halted()}

    @app.delete("/api/admin/devices/{did}")
    def devices_revoke(did: str):
        devices.revoke(did)
        return {"devices": devices.listing()}

    @app.post("/api/admin/devices/revoke_all")
    def devices_revoke_all():
        devices.revoke_all()
        pair_code(True)  # and a new pair code, so an old one written down somewhere stops working
        return {"devices": []}

    @app.post("/api/admin/halt")
    def halt(body: HaltBody, request: Request):
        if not body.on and not getattr(request.state, "local", False):
            return JSONResponse({"error": "The emergency stop can only be turned off on the PC itself."},
                                status_code=403)
        safety.halt(body.on)
        try:
            from . import security_audit
            u = getattr(request.state, "user", {}) or {}
            ip = request.client.host if request.client else ""
            security_audit.record("emergency_stop_on" if body.on else "emergency_stop_off",
                                  actor=u.get("email") or "admin", ip=ip,
                                  severity="warn" if body.on else "info",
                                  detail="Quick emergency stop toggled")
        except Exception:
            pass
        if body.on:
            try:
                asst.stop_speaking()
            except Exception:
                pass
        return {"halted": safety.halted(), "sos_active": safety.sos_active()}

    @app.post("/api/admin/sos")
    def sos_lockdown(body: dict, request: Request):
        u = getattr(request.state, "user", {}) or {}
        ip = request.client.host if request.client else ""
        sess = request.headers.get("x-session") or ""
        info = safety.sos_activate(
            actor=u.get("email") or "admin",
            reason=str((body or {}).get("reason") or "")[:160],
            keep_session_token=sess if getattr(request.state, "local", False) else "",
            hub=hub,
            ip=ip,
        )
        try:
            asst.stop_speaking()
        except Exception:
            pass
        return {"sos_active": True, "halted": True, "info": info}

    @app.post("/api/admin/sos/unlock")
    def sos_unlock_route(body: dict, request: Request):
        u = getattr(request.state, "user", {}) or {}
        ip = request.client.host if request.client else ""
        try:
            res = safety.sos_unlock(
                u.get("id") or "",
                str((body or {}).get("password") or ""),
                is_local=bool(getattr(request.state, "local", False)),
                ip=ip,
            )
            return res
        except PermissionError as e:
            return JSONResponse({"error": str(e)}, status_code=403)
        except RuntimeError as e:
            return JSONResponse({"error": str(e)}, status_code=429)
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=401)

    @app.get("/api/security/status")
    def security_status(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Admin access required."}, status_code=403)
        from . import remote_relay, security_audit
        return {
            "sos_active": safety.sos_active(),
            "sos_info": safety.sos_info(),
            "halted": safety.halted(),
            "signup_closed": not bool(accounts.site().get("signup_open", False)),
            "dpapi_sealed": True,
            "audit_chain": security_audit.verify_chain(),
            "active_sessions": accounts.session_count(),
            "paired_devices": len(devices.listing()),
            "remote_devices": len([d for d in remote_relay.list_devices() if not d.get("revoked")]),
            "recent_events": security_audit.recent(25),
        }

    @app.get("/api/security/audit")
    def security_audit_list(request: Request, limit: int = 50):
        if not is_admin(request):
            return JSONResponse({"error": "Admin access required."}, status_code=403)
        from . import security_audit
        return {
            "chain": security_audit.verify_chain(),
            "events": security_audit.recent(limit),
        }

    @app.post("/api/admin/approvals/{aid}")
    def approve(aid: str, body: Answer, request: Request):
        if not getattr(request.state, "local", False):
            return JSONResponse({"error": "Approve actions on the PC itself."}, status_code=403)
        if not safety.answer(aid, body.allow):
            return JSONResponse({"error": "That request already ended."}, status_code=404)
        return {"ok": True}

    @app.get("/api/admin/dashboard")
    def admin_dashboard():
        return accounts.dashboard(online_uids())

    @app.get("/api/admin/system")
    def admin_system():
        """Real hardware, the model that fits it, and the models actually installed in Ollama."""
        from . import hardware
        hw = hardware.info()
        installed = asst.models()
        cat = hardware.catalog().get("llm", [])
        return {"hardware": hw, "recommended": hardware.recommend(hw), "current": asst.cfg["llm"].get("main"),
                "installed": installed, "ollama": bool(installed),
                "catalog": [m | {"installed": m["id"] in installed} for m in cat]}

    @app.get("/api/admin/users")
    def admin_users():
        on = online_uids()
        return {"users": [accounts.public_user(u) | {"online": u["id"] in on} for u in accounts.users()]}

    @app.post("/api/admin/users")
    def admin_user_create(body: dict):
        try:
            u = accounts.admin_create_user(body)
        except Problem as e:
            return fail(e)
        hub.emit("users")
        return {"user": accounts.public_user(u)}

    @app.post("/api/admin/users/{uid}")
    def admin_user_update(uid: str, body: dict, request: Request):
        try:
            u = accounts.admin_update_user(request.state.user, uid, body)
        except Problem as e:
            return fail(e)
        hub.drop(uid=uid, code=4000)  # role or status changed: reconnect with the new rights (or be refused)
        hub.emit("users")
        return {"user": accounts.public_user(u)}

    @app.delete("/api/admin/users/{uid}")
    def admin_user_delete(uid: str, request: Request):
        try:
            accounts.admin_delete_user(request.state.user, uid)
        except Problem as e:
            return fail(e)
        hub.drop(uid=uid)
        hub.emit("users")
        return {"ok": True}

    @app.get("/api/admin/site")
    def admin_site(request: Request):
        s = accounts.admin_site()
        s["oauth_redirects"] = {p: oauth_redirect(p) for p in accounts.OAUTH}
        return s

    @app.post("/api/admin/site")
    def admin_site_save(body: dict):
        try:
            s = accounts.save_site(body)
        except Problem as e:
            return fail(e)
        hub.emit("site", site=s)
        return s

    @app.post("/api/admin/photo")
    async def admin_photo(file: UploadFile = File(...)):
        try:
            await asyncio.to_thread(accounts.save_photo, await file.read(8 * 1024 * 1024 + 1))
        except Problem as e:
            return fail(e)
        push_site()
        return accounts.public_site()

    @app.delete("/api/admin/photo")
    def admin_photo_reset():
        accounts.PHOTO.unlink(missing_ok=True)
        push_site()
        return accounts.public_site()

    @app.on_event("startup")
    async def _startup():
        hub.loop = asyncio.get_running_loop()

    @app.get("/api/ping")
    def ping():
        return {"app": "offline-assistant", "name": hub.name}

    @app.get("/api/status")
    def status(request: Request):
        admin = request.state.user.get("role") == "admin"  # what the PC is doing right now is not a member's business
        recent = hub.recent_for(request.state.user)
        if not recent:
            try:
                from . import chats
                recent = chats.get_active_messages(uid_of(request))
            except Exception:
                pass
        return {"name": hub.name, "state": hub.state if admin or hub.state in ("starting", "error") else "idle",
                "status": hub.status if admin else ("Ready" if asst.ready.is_set() else hub.status),
                "ready": asst.ready.is_set(),
                "error": asst.error, "mode": asst.cfg.get("mode", "auto"), "online": asst.online(),
                "mic": asst.use_mic, "mic_on": asst.mic_live() if asst.ready.is_set() else asst.cfg.get("mic_on", True), "pc_access": asst.cfg.get("pc_access", False), "pc_locked": asst.cfg.get("pc_access_locked", False), "sos": safety.sos_active(), "local": is_local(request.client.host if request.client else None, request.headers),
                "recent": recent}

    # Persistent per-account multi-thread conversations
    @app.post("/api/clear")
    def clear_chat(request: Request):
        from . import chats
        uid = uid_of(request)
        chats.clear_active(uid)
        if asst.brain:
            asst.brain.clear_account_history(uid)
        hub.recent = collections.deque(
            [e for e in hub.recent if not (e.get("type") in ("user", "reply") and e.get("to") == uid)],
            maxlen=hub.recent.maxlen,
        )
        return {"ok": True}

    @app.get("/api/chats")
    def chats_list(request: Request, q: str = ""):
        from . import chats
        return chats.list_threads(uid_of(request), q[:100])

    @app.post("/api/chats/new")
    def chats_new(request: Request):
        from . import chats
        uid = uid_of(request)
        t = chats.create_thread(uid)
        if asst.brain:
            asst.brain.clear_account_history(uid)
        hub.recent = collections.deque(
            [e for e in hub.recent if not (e.get("type") in ("user", "reply") and e.get("to") == uid)],
            maxlen=hub.recent.maxlen,
        )
        return {"thread": t, "messages": []}

    @app.get("/api/chats/{tid}")
    def chats_get(tid: str, request: Request):
        from . import chats
        t = chats.get_thread(uid_of(request), tid)
        if not t:
            return JSONResponse({"error": "Conversation not found."}, status_code=404)
        return {"thread": t, "messages": t["messages"]}

    @app.post("/api/chats/{tid}/activate")
    def chats_activate(tid: str, request: Request):
        from . import chats
        uid = uid_of(request)
        try:
            t = chats.activate_thread(uid, tid)
        except KeyError:
            return JSONResponse({"error": "Conversation not found."}, status_code=404)
        if asst.brain:
            asst.brain.load_account_history(uid, chats.to_brain_history(t["messages"]))
        hub.recent = collections.deque(
            [e for e in hub.recent if not (e.get("type") in ("user", "reply") and e.get("to") == uid)],
            maxlen=hub.recent.maxlen,
        )
        return {"thread": t, "messages": t["messages"]}

    @app.post("/api/chats/{tid}/rename")
    def chats_rename(tid: str, body: dict, request: Request):
        from . import chats
        try:
            return chats.rename_thread(uid_of(request), tid, str(body.get("title") or ""))
        except KeyError:
            return JSONResponse({"error": "Conversation not found."}, status_code=404)

    @app.post("/api/chats/{tid}/pin")
    def chats_pin(tid: str, body: dict, request: Request):
        from . import chats
        try:
            return chats.pin_thread(uid_of(request), tid, bool(body.get("pinned", True)))
        except KeyError:
            return JSONResponse({"error": "Conversation not found."}, status_code=404)

    @app.delete("/api/chats/{tid}")
    def chats_delete(tid: str, request: Request):
        from . import chats
        uid = uid_of(request)
        try:
            res = chats.delete_thread(uid, tid)
        except KeyError:
            return JSONResponse({"error": "Conversation not found."}, status_code=404)
        if res.get("was_active"):
            if asst.brain:
                asst.brain.clear_account_history(uid)
            hub.recent = collections.deque(
                [e for e in hub.recent if not (e.get("type") in ("user", "reply") and e.get("to") == uid)],
                maxlen=hub.recent.maxlen,
            )
        return res

    @app.get("/api/custom-instructions")
    def custom_instructions_get(request: Request):
        from . import prompts as prompts_mod
        return prompts_mod.get_custom_instructions(uid_of(request))

    @app.post("/api/custom-instructions")
    def custom_instructions_set(body: dict, request: Request):
        from . import prompts as prompts_mod
        res = prompts_mod.save_custom_instructions(
            uid_of(request),
            str(body.get("about_me") or ""),
            str(body.get("reply_style") or ""),
        )
        return {"ok": True, **res}

    @app.get("/api/prompts")
    def prompts_list(request: Request):
        from . import prompts as prompts_mod
        return {"prompts": prompts_mod.list_prompts(uid_of(request))}

    @app.post("/api/prompts")
    def prompts_save(body: dict, request: Request):
        from . import prompts as prompts_mod
        try:
            item = prompts_mod.save_prompt(
                uid_of(request),
                str(body.get("title") or ""),
                str(body.get("body") or ""),
                slash=str(body.get("slash") or ""),
                pid=str(body.get("id") or ""),
            )
            return {"ok": True, "prompt": item}
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)

    @app.delete("/api/prompts/{pid}")
    def prompts_delete(pid: str, request: Request):
        from . import prompts as prompts_mod
        ok = prompts_mod.delete_prompt(uid_of(request), pid)
        if not ok:
            return JSONResponse({"error": "Prompt not found."}, status_code=404)
        return {"ok": True, "deleted": pid}

    @app.post("/api/sync/export")
    def sync_export(body: dict, request: Request):
        """Everything of this account in one encrypted file; with include_memory/include_prefs only those, as a small envelope."""
        from . import sync as sync_mod
        uid, secret = uid_of(request), str(body.get("passphrase") or "")
        tok = tools.set_who(request.state.user, not request.state.local)  # whose memory it is
        try:
            if "include_memory" in body or "include_prefs" in body:
                part = sync_mod.build_account_payload(uid, include_memory=bool(body.get("include_memory", True)), include_prefs=bool(body.get("include_prefs", True)))
                return {"envelope": sync_mod.encrypt_envelope(part, secret)}
            return {"ok": True, "bundle": sync_mod.export_account_sync(uid, secret)}
        except ValueError as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/sync/import")
    def sync_import(body: dict, request: Request):
        from . import sync as sync_mod
        uid, secret = uid_of(request), str(body.get("passphrase") or "")
        tok = tools.set_who(request.state.user, not request.state.local)  # whose memory it is
        try:
            if body.get("envelope"):
                return sync_mod.merge_account_payload(uid, sync_mod.decrypt_envelope(body["envelope"], secret))
            return {"ok": True, "imported": sync_mod.import_account_sync(uid, body.get("bundle") or {}, secret)}
        except ValueError as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/sync/device")
    def sync_device(body: dict, request: Request):
        """A phone with this account brings its chats and memory, and takes what it is missing."""
        from . import chats, sync as sync_mod
        uid = uid_of(request)
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            out = sync_mod.merge_device(uid, body)
        finally:
            tools._WHO.reset(tok)
        if out["active_changed"] and asst.brain:
            asst.brain.load_account_history(uid, chats.to_brain_history(chats.get_active_messages(uid)))
        if body.get("threads") or body.get("deleted") or out["memory_changed"]:
            hub.emit("chats", to=uid, active=out["active_changed"])
        return out

    @app.get("/api/weather")
    async def weather(city: str = "", lat: float | None = None, lon: float | None = None):
        try:
            return await asyncio.to_thread(tools.weather_now, city[:80], lat, lon)
        except Exception as e:
            return fail(Problem(str(e) if isinstance(e, ValueError) else "Weather is not available right now."), 502)

    @app.get("/api/stats")
    def get_stats():
        return stats()

    @app.get("/api/settings")
    def get_settings(request: Request):
        s = asst.settings()
        if request.state.user.get("role") != "admin":  # a customer never sees how the owner's PC is set up
            for k in ("lan", "wake_words", "call_names", "user_title", "allow_commands"):
                s.pop(k, None)
        return s

    # Settings that open this PC to the network or to remote commands stay with the admin; everything else is for all.
    ADMIN_SETTINGS = {"lan", "allow_commands", "pc_access", "pc_access_locked", "anywhere"}

    @app.post("/api/settings")
    def set_settings(new: dict, request: Request):
        if request.state.user.get("role") != "admin":
            current = asst.settings()
            blocked = [k for k, v in new.items() if k in ADMIN_SETTINGS and current.get(k) != v]
            if blocked:
                return JSONResponse({"error": "Only an admin can change: " + ", ".join(sorted(blocked))},
                                    status_code=403)
        return asst.update_settings(new)

    WIN_SETTINGS_URIS = {
        "microphone": "ms-settings:privacy-microphone",
        "notifications": "ms-settings:notifications",
        "startup_login": "ms-settings:startupapps",
        "background_service": "ms-settings:privacy-backgroundapps",
        "app": "ms-settings:privacy-microphone",
    }

    @app.post("/api/system/open-settings")
    def open_os_settings(body: dict, request: Request):
        if not is_local(request.client.host if request.client else None, request.headers):
            return JSONResponse({"error": "only from this PC"}, status_code=403)
        target = str(body.get("target") or "microphone").strip().lower()
        uri = WIN_SETTINGS_URIS.get(target, "ms-settings:privacy-microphone")
        if hasattr(os, "startfile"):
            try:
                os.startfile(uri)
                return {"ok": True, "uri": uri}
            except Exception as e:
                return fail(e, 500)
        return JSONResponse({"error": "Opening OS settings is only supported on Windows."}, status_code=400)

    @app.get("/api/pair")
    def pair(request: Request, renew: bool = False):
        if not is_local(request.client.host if request.client else None, request.headers):
            return JSONResponse({"error": "only from this PC"}, status_code=403)
        remote = remote_ips()
        ips = remote + lan_ips()
        tport = tls_port_for(asst.cfg)
        info = server_cert()
        return {"code": pair_code(renew), "lan": asst.cfg.get("lan", False), "tls": True, "port": tport,
                "addresses": [f"{ip}:{tport}" for ip in ips],
                "remote": [f"{ip}:{tport}" for ip in remote], "fingerprint": info.fingerprint,
                "fingerprint_hex": info.fingerprint_hex, "cert_expires": info.expires}

    @app.get("/api/tls/cert")
    def tls_cert(request: Request):
        if not is_local(request.client.host if request.client else None, request.headers):
            return JSONResponse({"error": "only from this PC"}, status_code=403)
        info = server_cert()
        return FileResponse(info.cert_path, media_type="application/x-x509-ca-cert", filename="fulato-local.crt")

    @app.post("/api/tls/rotate")
    def tls_rotate(request: Request):
        if not is_local(request.client.host if request.client else None, request.headers):
            return JSONResponse({"error": "only from this PC"}, status_code=403)
        info = server_cert(force=True)
        if asst.cfg.get("lan", False) and asst.on_lan_change:
            threading.Thread(target=asst.on_lan_change, daemon=True).start()
        return {"fingerprint": info.fingerprint, "fingerprint_hex": info.fingerprint_hex, "cert_expires": info.expires}

    @app.post("/api/extract-file")
    async def extract_file(request: Request, file: UploadFile = File(...)):
        """Extract clean text from an uploaded document (PDF, DOCX, PPTX, XLSX, CSV, TXT, code) for chat context."""
        data = await file.read()
        if not data:
            return JSONResponse({"error": "Empty file"}, status_code=400)
        if len(data) > 15 * 1024 * 1024:
            return JSONResponse({"error": "File is too large (max 15 MB)."}, status_code=413)
        raw_name = Path(file.filename or "document.txt").name
        ext = Path(raw_name).suffix.lower()
        allowed = wsp.DOC_EXT | {".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".c", ".cpp", ".h", ".sh", ".ps1", ".sql", ".yaml", ".yml", ".xml", ".log", ".ini", ".toml"}
        if ext and ext not in allowed:
            return JSONResponse({"error": f"Unsupported file type: {ext}"}, status_code=400)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext or ".txt") as tf:
                tf.write(data)
                tmp_path = Path(tf.name)
            pages = wsp.read_pages(tmp_path)
            joined = "\n\n".join(p.strip() for p in pages if p and p.strip()).strip()
            truncated = len(joined) > 24000
            if truncated:
                joined = joined[:24000] + "\n…[truncated]"
            return {
                "ok": True,
                "name": raw_name,
                "ext": ext or ".txt",
                "text": joined,
                "chars": len(joined),
                "pages": len(pages),
                "truncated": truncated,
            }
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        finally:
            if tmp_path:
                try:
                    tmp_path.unlink(missing_ok=True)
                except Exception:
                    pass

    @app.post("/api/command")
    def command(c: Text, request: Request):
        """Typed command. From this PC the answer is spoken here; from a phone it is returned."""
        u = request.state.user
        if u.get("role") != "admin":
            if too_many(sent, u["id"], 20, 60):
                return JSONResponse({"error": "Too many messages. Wait a minute and try again."}, status_code=429)
            sent.setdefault(u["id"], []).append(time.time())
        accounts.count_command(request.state.user["id"])
        text = c.text.strip() or ("What is in this picture?" if c.images else "")
        images = [i.split(",", 1)[-1] for i in c.images[:4]] or None
        model = ""
        online = asst.online() and not (u.get("role") != "admin" and c.mode == "offline")
        if c.model and c.model != "auto":
            try:  # checked against the same model list the selector shows; never swapped for another
                model, _ = wsp.pick_model(c.model, asst.brain.model if asst.brain else "", bool(images), online)
            except ValueError as e:
                return JSONResponse({"error": str(e)}, status_code=400)
        if is_local(request.client.host if request.client else None, request.headers) and request.state.user.get("role") == "admin":
            asst.submit_pc(text, "app", images, model)
            return {"queued": True}
        reply = asst.ask(text, "phone", images, model=model, online=online)
        return {"reply": reply, "model": getattr(asst.brain, "last_model", ""),
                "audio": asst.reply_audio(reply) if c.speak else None}

    @app.post("/api/voice")
    async def voice(request: Request, file: UploadFile = File(...), speak: bool = Form(True),
                    wake: bool = Form(False), follow: bool = Form(False)):
        """wake=true: hands-free audio from the phone's background service; only acts if the wake name was said
        (or follow=true: the phrase right after "Yes?")."""
        data = await file.read()
        suffix = "." + (file.filename or "a.webm").rsplit(".", 1)[-1]
        r = await asyncio.to_thread(asst.voice_from_phone, data, suffix, speak, wake and not follow)
        if r.get("wake", True) and r.get("heard"):
            await asyncio.to_thread(accounts.count_command, request.state.user["id"])
        return r

    @app.post("/api/transcribe")
    async def transcribe(file: UploadFile = File(...)):
        """Dictation: speech from the app's mic button becomes text in the message box. Nothing is sent or done."""
        data = await file.read()
        if len(data) > 15 * 1024 * 1024:
            return fail(Problem("That recording is too long."), 413)
        suffix = "." + (file.filename or "a.webm").rsplit(".", 1)[-1][:5]
        try:
            return await asyncio.to_thread(asst.dictate, data, suffix)
        except Exception as e:
            logging.getLogger("assistant.server").exception("dictation failed")
            return fail(Problem(f"Could not understand the recording ({e})."), 500)

    @app.get("/api/audio")
    def audio():
        from . import tools
        try:
            return tools.audio_state()
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=500)

    # ── reminders, alarms, tasks, notes, Telegram ───────────────────────────
    from . import planner

    @app.get("/api/schedule")
    def schedule_list(request: Request):
        now = time.time()
        its = planner.mine()
        return {"items": sorted(its, key=lambda i: (i["status"] != "waiting", i["at"] if i["status"] == "waiting" else -i["at"])),
                "runs": planner.runs(), "notes": planner.notes()[::-1], "telegram": planner.tg_public() if is_admin(request) else {"ready": False, "bot": "", "chats": [], "default": ""},
                "now": now, "tz_offset": int(datetime.datetime.now().astimezone().utcoffset().total_seconds() // 60),
                "tz_name": time.strftime("%Z")}

    @app.post("/api/schedule")
    def schedule_add(body: dict, request: Request):
        kind = body.get("kind", "remind")
        if kind != "remind" and request.state.user.get("role") != "admin":
            return JSONResponse({"error": "Alarms and timed tasks run on the owner's PC, so only the owner can set them."},
                                status_code=403)
        fn = {"remind": planner.set_reminder, "alarm": planner.set_alarm, "task": planner.schedule_task}.get(kind)
        if not fn or not str(body.get("text", "")).strip() and kind != "alarm":
            return fail(Problem("Please write what it is for."))
        try:
            return {"result": fn(body.get("when", ""), str(body.get("text", "")).strip(), body.get("repeat", "none"))}
        except Exception as e:
            return fail(Problem(f"I couldn't understand that time ({e})."))

    @app.post("/api/schedule/runs/{rid}/again")
    def schedule_again(rid: str, request: Request):
        if request.state.user.get("role") != "admin":
            return JSONResponse({"error": "Timed tasks run on the owner's PC, so only the owner can run them."}, status_code=403)
        try:
            return {"result": planner.run_again(rid)}
        except ValueError as e:
            return fail(Problem(str(e)))

    @app.delete("/api/schedule/{iid}")
    def schedule_cancel(iid: str):
        return {"result": planner.cancel_schedule(iid)}

    @app.post("/api/notes")
    def notes_add(body: dict):
        if not str(body.get("text", "")).strip():
            return fail(Problem("The note is empty."))
        return {"result": planner.add_note(str(body["text"]).strip())}

    @app.delete("/api/notes/{nid}")
    def notes_delete(nid: str):
        return {"result": planner.delete_note(nid)}

    @app.post("/api/telegram")
    def telegram_setup(body: dict):
        try:
            if body.get("token"):
                return planner.tg_set_token(body["token"])
            if body.get("find"):
                return planner.tg_find_chats()
            if body.get("default"):
                return planner.tg_set_default(body["default"])
            if body.get("test"):
                return {"result": planner.telegram_send(text="Hello from FULATO. Telegram is connected.")}
            if body.get("remove"):
                planner._write(planner.TELEGRAM, {"token": "", "chats": {}, "default": ""})
                return planner.tg_public()
        except Exception as e:
            return fail(Problem(wsp.safe_error(e)))
        return planner.tg_public()

    @app.post("/api/mic")
    def mic(body: dict):
        asst.set_mic(bool(body.get("on", True)))
        # While the voice models are still loading there is no listener yet: report the saved choice.
        return {"on": asst.mic_live() if asst.ready.is_set() and asst.listener else bool(asst.cfg.get("mic_on", True))}

    @app.post("/api/listen")
    def listen():
        asst.listen_now()
        return {"ok": True}

    # ── FULATO in any program on this PC: the shortcuts, and the small window that shows what they took ──
    from .anywhere import Anywhere
    anywhere = asst.anywhere = Anywhere(asst)

    def at_this_pc(request: Request):
        if not request.state.local or not is_admin(request):
            return JSONResponse({"error": "This works only for the owner, at the PC itself."}, status_code=403)

    @app.post("/api/anywhere/grab")
    def anywhere_grab(request: Request):
        if request.state.local:
            anywhere.grab()
        return {"ok": True}

    @app.post("/api/anywhere/dictate")
    def anywhere_dictate(request: Request):
        return {"on": bool(request.state.local and anywhere.dictate())}

    @app.get("/api/anywhere")
    def anywhere_taken(request: Request):
        return at_this_pc(request) or anywhere.taken()

    @app.get("/api/anywhere/dictation")
    def anywhere_dictation(request: Request):
        return at_this_pc(request) or anywhere.talk

    @app.post("/api/anywhere/paste")
    def anywhere_paste(body: dict, request: Request):
        return at_this_pc(request) or anywhere.paste(body.get("text"))

    @app.post("/api/cancel")
    def cancel_cmd(request: Request):
        u = request.state.user
        asst.cancel_generation(uid=u["id"], is_admin=(u.get("role") == "admin"))
        return {"ok": True, "cancelled": True}

    @app.post("/api/stop")
    def stop(request: Request):
        asst.stop_speaking()
        asst.cancel_generation(uid=request.state.user["id"], is_admin=True)
        screen_pilot.pilot.stop("Stopped")
        return {"ok": True}

    # ── Bloom (local PC users + remote Admin live screen & voice control) ──
    @app.get("/api/pilot/status")
    def pilot_status():
        return screen_pilot.pilot.status()

    @app.post("/api/pilot/run")
    async def pilot_run(request: Request):
        body = await request.json()
        task = str(body.get("text") or "").strip()
        mode = str(body.get("mode") or "dry-run").strip().lower()
        model = str(body.get("model") or "").strip()
        max_turns = int(body.get("max_turns") or 3)
        user = getattr(request.state, "user", None)
        return screen_pilot.pilot.start(task=task, mode=mode, model=model, max_turns=max_turns, user=user)

    @app.post("/api/pilot/stop")
    def pilot_stop():
        return screen_pilot.pilot.stop("Stopped by user")

    @app.post("/api/pilot/listen")
    async def pilot_listen(request: Request):
        body = await request.json()
        on = bool(body.get("on", False))
        wake_name = str(body.get("wake_name") or "").strip()
        mode = str(body.get("mode") or "drive").strip().lower()
        model = str(body.get("model") or "auto").strip()
        user = getattr(request.state, "user", None)
        if on:
            asst.set_mic(False)
            if asst.speaker:
                screen_pilot.pilot.set_speaker(asst.speaker)
        r = screen_pilot.pilot.set_listening(on=on, wake_name=wake_name, mode=mode, model=model, user=user)
        if on and r.get("ok") and user and user.get("role") == "admin":
            bloom_store.last_start({"session": accounts.session_key(request.headers.get("x-session")), "wake_name": wake_name,
                                    "mode": mode, "model": model})
        return r

    @app.post("/api/pilot/wake")
    def pilot_wake(request: Request):
        if asst.speaker:
            screen_pilot.pilot.set_speaker(asst.speaker)
        user = getattr(request.state, "user", None)
        return screen_pilot.pilot.wake_now(user=user)

    # ── Bloom's switches, history, learned tasks and files (they belong to the owner of the PC) ──
    def bloom_state() -> dict:
        p = screen_pilot.pilot
        return {"options": bloom_store.options(), "history": bloom_store.history()[:60], "jobs": [j.public() for j in p.board.running()],
                "lessons": [{"id": r["id"], "name": r["name"], "at": r["at"], "steps": len(r["steps"])} for r in bloom_store.lessons()],
                "learning": p.learning(), "files": bloom_share.waiting(), "windows": os.name == "nt"}

    @app.get("/api/pilot/bloom")
    def bloom_get():
        return bloom_state()

    @app.get("/api/pilot/offline")
    def bloom_offline():
        return bloom_local.status()

    @app.post("/api/pilot/options")
    def bloom_options(new: dict):
        before = bloom_store.options()
        now = bloom_store.set_options(new)
        screen_pilot.pilot.options_changed(before, now)
        return bloom_state()

    @app.post("/api/pilot/answer")
    def bloom_answer(body: dict):
        return screen_pilot.pilot.answer(body.get("yes") is True, str(body.get("id") or ""))

    @app.post("/api/pilot/undo")
    def bloom_undo(body: dict):
        return {"text": screen_pilot.pilot.undo(str(body.get("id") or "")), **bloom_state()}

    @app.post("/api/pilot/history/clear")
    def bloom_clear():
        bloom_store.clear()
        return bloom_state()

    @app.post("/api/pilot/learn")
    def bloom_learn(body: dict):
        p = screen_pilot.pilot
        text = p.learn_start(str(body.get("name") or "")) if body.get("on") else p.learn_stop()
        return {"text": text, **bloom_state()}

    @app.post("/api/pilot/lessons/{lid}/run")
    def bloom_lesson_run(lid: str):
        if not bloom_store.lesson(lid):
            return JSONResponse({"error": "That task is gone."}, status_code=404)
        return screen_pilot.pilot.run_lesson(lid)

    @app.delete("/api/pilot/lessons/{lid}")
    def bloom_lesson_delete(lid: str):
        bloom_store.delete_lesson(lid)
        return bloom_state()

    @app.post("/api/pilot/jobs/{jid}/stop")
    def bloom_job_stop(jid: str):
        for j in screen_pilot.pilot.board.running():
            if j.id == jid:
                j.stop.set()
        return bloom_state()

    @app.get("/api/pilot/files/{fid}")
    def bloom_file(fid: str):
        p = bloom_share.path_of(fid)
        return FileResponse(p, filename=p.name) if p else JSONResponse({"error": "That file is no longer offered."}, status_code=404)

    @app.post("/api/pilot/files")
    async def bloom_file_in(request: Request):
        target = bloom_share.place_for(urllib.parse.unquote(request.headers.get("x-file-name", "")))
        part, size = target.with_name(target.name + ".part"), 0
        try:
            with part.open("wb") as f:
                async for block in request.stream():
                    size += len(block)
                    if size > bloom_share.LIMIT:
                        return JSONResponse({"error": "That file is larger than 500 MB."}, status_code=413)
                    f.write(block)
            part.replace(target)
        finally:
            part.unlink(missing_ok=True)
        return {"name": target.name, "size": size, "folder": str(target.parent)}

    @app.post("/api/pilot/phone-ack")
    def bloom_phone_ack(body: dict):
        return {"ok": bloom_share.ack(str(body.get("id") or ""), str(body.get("text") or ""))}

    # ── component catalog (admin only: every /api/admin/ path is) ───────────
    def cat_call(fn, *a, **k):
        async def run():
            try:
                return await asyncio.to_thread(fn, *a, **k)
            except Exception as e:
                return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        return run()

    @app.get("/api/admin/catalog")
    async def catalog_summary():
        return await cat_call(asst.catalog.summary)

    @app.get("/api/admin/catalog/items")
    async def catalog_items(q: str = "", type: str = "", category: str = "", status: str = "", risk: str = "",
                            offset: int = 0, limit: int = 60):
        return await cat_call(asst.catalog.search, q, type, category, status, risk, max(0, offset), min(200, limit))

    @app.get("/api/admin/catalog/item")
    async def catalog_item(id: str):
        return await cat_call(asst.catalog.detail, id)

    @app.get("/api/admin/catalog/logs")
    def catalog_logs():
        return {"logs": asst.catalog.logs(), "licenses": asst.catalog.licenses()}

    @app.post("/api/admin/catalog/{action}")
    async def catalog_action(action: str, body: dict):
        c, cid, ok = asst.catalog, str(body.get("id", "")), bool(body.get("approve"))
        fns = {"index": lambda: c.download_index(), "core": lambda: c.install_core(), "check": lambda: c.check_updates(),
               "install": lambda: c.install(cid, approve=ok), "update": lambda: c.update(cid, approve=ok),
               "rollback": lambda: c.rollback(cid), "remove": lambda: c.remove(cid),
               "enable": lambda: c.set_enabled(cid, bool(body.get("on")))}
        if action not in fns:
            return JSONResponse({"error": "Unknown action."}, status_code=404)
        r = await cat_call(fns[action])
        return r if isinstance(r, JSONResponse) else {"result": r}

    # ── skills and agents ───────────────────────────────────────────────────
    def skills_payload():
        return {"skills": asst.skills.listing(), "agents": asst.skills.agents(),
                "allow_commands": asst.cfg.get("allow_commands", False)}

    @app.get("/api/skills")
    def skills_list():
        asst.skills.reload()
        return skills_payload()

    @app.post("/api/skills/install")
    async def skills_install(body: dict):
        try:
            r = await asyncio.to_thread(asst.skills.install, str(body.get("source", "")))
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        return {"added": r, **skills_payload()}

    @app.post("/api/skills/create")
    def skills_create(body: dict):
        if not str(body.get("name", "")).strip() or not str(body.get("body", "")).strip():
            return JSONResponse({"error": "name and instructions are needed"}, status_code=400)
        asst.skills.create(body["name"], body.get("description", ""), body["body"])
        return skills_payload()

    @app.post("/api/skills/{sid}")
    def skills_flags(sid: str, body: dict):
        asst.skills.set_flags(sid, body.get("enabled"), body.get("trusted"))
        return skills_payload()

    @app.post("/api/skills/{sid}/download")
    def skills_download(sid: str):
        try:
            asst.skills.download(sid)
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        return skills_payload()

    @app.delete("/api/skills/{sid}")
    def skills_remove(sid: str):
        return {"result": asst.skills.remove(sid), **skills_payload()}

    @app.post("/api/agents")
    def agents_save(body: dict):
        if not str(body.get("name", "")).strip():
            return JSONResponse({"error": "name is needed"}, status_code=400)
        asst.skills.save_agent(body)
        return skills_payload()

    @app.post("/api/agents/active")
    def agents_active(body: dict):
        asst.skills.set_active_agent(str(body.get("id", "")))
        return skills_payload()

    @app.post("/api/agents/{aid}/test")
    def agents_test(aid: str, body: dict):
        try:
            return checks.test_agent(asst, aid, str(body.get("task") or ""))
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)

    @app.post("/api/skills/{sid}/check")
    def skills_check(sid: str):
        try:
            return checks.check_skill(asst, sid)
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)

    # ── MCP servers (owner only; see mcp_client) ──────────────────────────
    @app.get("/api/mcp")
    def mcp_list():
        return {"servers": [mcp_client.public(s) for s in mcp_client.servers()]}

    @app.post("/api/mcp")
    def mcp_save(body: dict):
        try:
            return mcp_client.save_server(body)
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)

    @app.post("/api/mcp/{sid}/test")
    def mcp_test(sid: str):
        return mcp_client.test(sid)

    @app.delete("/api/mcp/{sid}")
    def mcp_delete(sid: str):
        mcp_client.delete_server(sid)
        return {"ok": True}

    @app.delete("/api/agents/{aid}")
    def agents_delete(aid: str):
        asst.skills.delete_agent(aid)
        return skills_payload()

    # ── optional AI APIs (keys stay on this PC) ─────────────────────────────
    from . import providers

    @app.get("/api/providers")
    def prov_list():
        return providers.listing()

    @app.post("/api/providers")
    def prov_save(body: dict, request: Request):
        if body.get("test", True) and (r := key_check_limited(request)):
            return r
        try:
            p = providers.save_provider(body)
        except ValueError as e:
            return fail(e)
        out = {"id": p["id"]}
        if body.get("test", True):
            try:
                out["test"] = providers.test_provider(p["id"])
            except Exception as e:
                out["test"] = {"ok": False, "error": wsp.safe_error(e)}
        return {**providers.listing(), **out}

    @app.post("/api/providers/{pid}/test")
    def prov_test(pid: str, request: Request):
        if r := key_check_limited(request):
            return r
        try:
            t = providers.test_provider(pid)
        except Exception as e:
            t = {"ok": False, "error": wsp.safe_error(e)}
        return {**providers.listing(), "test": t}

    @app.post("/api/providers/{pid}/chat")
    def prov_chat(pid: str, body: dict, request: Request):
        """Send one short message to a model, to check it really answers."""
        if r := key_check_limited(request):
            return r
        t = time.time()
        try:
            r = providers.chat(f"api:{pid}/{body.get('model', '')}", [{"role": "user", "content": "Say hi in 3 words."}], [])
            return {"ok": True, "reply": r.message.content[:300] or "(it answered without text)", "ms": int((time.time() - t) * 1000)}
        except Exception as e:
            return {"ok": False, "error": wsp.safe_error(e)}

    @app.delete("/api/providers/{pid}")
    def prov_delete(pid: str):
        providers.delete_provider(pid)
        return providers.listing()

    @app.post("/api/apis")
    def apis_save(body: dict):
        providers.save_api(body)
        return providers.listing()

    @app.post("/api/apis/{aid}/test")
    def apis_test(aid: str, body: dict):
        out = providers.call_api(aid, str(body.get("path", "")), "GET")
        return {"ok": out.startswith("HTTP 2"), "result": out[:1500]}

    @app.delete("/api/apis/{aid}")
    def apis_delete(aid: str):
        providers.delete_api(aid)
        return providers.listing()

    # ── work environments (Writing, Documents, Development, Research, Apps, Visual) ──────────────────────
    from . import workspace as wsp
    from . import office, knowledge
    from fastapi.responses import Response

    def uid_of(request: Request) -> str:
        return request.state.user["id"]

    def need_admin(request: Request):
        if request.state.user.get("role") != "admin":
            raise PermissionError("Only an admin can use this on the owner's PC.")

    def key_check_limited(request: Request) -> JSONResponse | None:
        """Members may check their API keys 10 times a minute, so the PC cannot be used to hammer a provider."""
        u = request.state.user
        if u.get("role") != "admin":
            if too_many(key_tests, u["id"], 10, 60):
                return JSONResponse({"error": "Too many key checks. Wait a minute and try again."}, status_code=429)
            key_tests.setdefault(u["id"], []).append(time.time())
        return None

    def limited(request: Request) -> JSONResponse | None:
        u = request.state.user
        if u.get("role") != "admin":
            if too_many(sent, u["id"], 20, 60):
                return JSONResponse({"error": "Too many requests. Wait a minute and try again."}, status_code=429)
            sent.setdefault(u["id"], []).append(time.time())
        return None

    def wsfail(e: Exception):
        if isinstance(e, PermissionError):
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=403)
        if isinstance(e, ValueError):
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        logging.getLogger("assistant.server").exception("workspace error")
        return JSONResponse({"error": f"Something went wrong: {wsp.safe_error(e)}"}, status_code=500)

    @app.get("/api/ws/info")
    async def ws_info(request: Request, refresh: int = 0):
        if refresh:
            await asyncio.to_thread(wsp.clear_failed_health)
        admin = request.state.user.get("role") == "admin"
        online = await asyncio.to_thread(asst.online)
        main = asst.brain.model if asst.brain else ""
        return {"capabilities": wsp.capabilities(admin, online),
                "models": await asyncio.to_thread(wsp.models, main, online),
                "online": online, "main": main}

    @app.post("/api/ws/ai")
    def ws_ai(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            kind = str(body.get("kind") or "write")
            if kind == "code":
                need_admin(request)
            images = [str(i).split(",", 1)[-1] for i in (body.get("images") or [])[:4]]
            for fid in (body.get("image_ids") or [])[:4]:
                images.append(wsp.image_b64(uid_of(request), fid))
            context = str(body.get("context") or "")
            if body.get("file_id"):
                context = wsp.doc_text(uid_of(request), body["file_id"])[0]
            accounts.count_command(uid_of(request))
            return wsp.assist(asst, kind, str(body.get("prompt") or ""), context, str(body.get("selection") or ""),
                             images or None, str(body.get("model") or "auto"), asst.online())
        except Exception as e:
            return wsfail(e)

    # ── multi-step tasks (plan → run → verify), same brain and tools as the chat ────────────────
    from . import tasks as tasklib

    def engine():
        e = getattr(asst, "tasks", None)
        if not e:
            raise ValueError("FULATO is still starting. Try again in a moment.")
        return e

    @app.post("/api/tasks")
    def task_new(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            model = str(body.get("model") or "auto")
            if model != "auto":
                wsp.pick_model(model, asst.brain.model if asst.brain else "", False, asst.online())
            accounts.count_command(uid_of(request))
            return engine().submit(request.state.user, not request.state.local, str(body.get("goal") or ""), model)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/tasks")
    def task_list(request: Request):
        return {"tasks": tasklib.listing(uid_of(request))}

    @app.get("/api/tasks/{tid}")
    def task_get(tid: str, request: Request):
        try:
            t = tasklib.get(uid_of(request), tid)
            t.pop("who", None)
            return t
        except Exception as e:
            return wsfail(e)

    @app.post("/api/tasks/{tid}/again")
    def task_again(tid: str, request: Request):
        if (r := limited(request)):
            return r
        try:
            return engine().again(uid_of(request), tid)
        except Exception as e:
            return wsfail(e)

    @app.post("/api/tasks/{tid}/cancel")
    def task_cancel(tid: str, request: Request):
        try:
            engine().cancel(uid_of(request), tid)
            return {"ok": True}
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/models/check")
    def ws_model_check(body: dict, request: Request):
        """Is this model really usable now? One tiny real request (for the model menu)."""
        if (r := limited(request)):
            return r
        try:
            model, _ = wsp.pick_model(str(body.get("model") or ""), asst.brain.model if asst.brain else "", False,
                                      asst.online())
            return wsp.check_model(asst, model)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/docs")
    def ws_docs(request: Request, kind: str = ""):
        return {"docs": wsp.list_docs(uid_of(request), kind)}

    @app.get("/api/ws/docs/{did}")
    def ws_doc(did: str, request: Request):
        try:
            return wsp.get_doc(uid_of(request), did)
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/docs")
    def ws_doc_save(body: dict, request: Request):
        try:
            return wsp.save_doc(uid_of(request), body)
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/docs/{did}/duplicate")
    def ws_doc_dup(did: str, request: Request):
        try:
            return wsp.duplicate_doc(uid_of(request), did)
        except Exception as e:
            return wsfail(e)

    @app.delete("/api/ws/docs/{did}")
    def ws_doc_del(did: str, request: Request):
        try:
            wsp.delete_doc(uid_of(request), did)
            return {"ok": True}
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/export")
    def ws_export(body: dict):
        try:
            data, name, mime = wsp.export(str(body.get("title") or "Document"), str(body.get("html") or ""),
                                         str(body.get("format") or "html"))
            q = urllib.parse.quote(name)
            return Response(data, media_type=mime, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{q}"})
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/files")
    def ws_files(request: Request, kind: str = ""):
        return {"files": wsp.list_files(uid_of(request), kind)}

    @app.post("/api/ws/files")
    async def ws_upload(request: Request, file: UploadFile = File(...)):
        try:
            data = await file.read(wsp.MAX_UPLOAD + 1)
            return await asyncio.to_thread(wsp.add_file, uid_of(request), file.filename or "file", data)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/files/{fid}")
    def ws_file_info(fid: str, request: Request):
        try:
            m = wsp.file_meta(uid_of(request), fid)
            if m["kind"] == "doc" and not m.get("error"):
                text, pages = wsp.doc_text(uid_of(request), fid, 200000)
                m["pages_text"] = pages[:400]
            return m
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/files/{fid}/raw")
    def ws_file_raw(fid: str, request: Request):
        try:
            p = wsp.file_path(uid_of(request), fid)
            return FileResponse(p, filename=wsp.file_meta(uid_of(request), fid)["name"], content_disposition_type="inline")
        except Exception as e:
            return wsfail(e)

    @app.delete("/api/ws/files/{fid}")
    def ws_file_del(fid: str, request: Request):
        try:
            wsp.delete_file(uid_of(request), fid)
            return {"ok": True}
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/files/{fid}/search")
    def ws_file_search(fid: str, q: str, request: Request):
        try:
            return {"hits": wsp.search_doc(uid_of(request), fid, q)}
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/pdf/merge")
    def ws_merge(body: dict, request: Request):
        try:
            return wsp.pdf_merge(uid_of(request), list(body.get("ids") or []), str(body.get("name") or "Merged"))
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/pdf/split")
    def ws_split(body: dict, request: Request):
        try:
            return wsp.pdf_split(uid_of(request), str(body.get("id")), int(body.get("first") or 1), int(body.get("last") or 1))
        except Exception as e:
            return wsfail(e)

    # Office files: create (from the AI or from Markdown) and edit (always into a new file)
    @app.post("/api/ws/office/create")
    def ws_office_create(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            accounts.count_command(uid_of(request))
            return office.ai_create(asst, uid_of(request), str(body.get("kind") or ""), str(body.get("prompt") or "")[:4000],
                                    str(body.get("model") or "auto"), str(body.get("context") or "")[:20000], asst.online())
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/office/build")
    def ws_office_build(body: dict, request: Request):
        try:
            return office.create(uid_of(request), str(body.get("kind") or ""), str(body.get("title") or "Document")[:120],
                                 str(body.get("markdown") or "")[:200000])
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/office/edit")
    def ws_office_edit(body: dict, request: Request):
        try:
            return office.edit(uid_of(request), str(body.get("id") or ""), body.get("ops") or [], body.get("save", True) is not False)
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/office/ai-edit")
    def ws_office_ai_edit(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            accounts.count_command(uid_of(request))
            return office.ai_edit(asst, uid_of(request), str(body.get("id") or ""), str(body.get("instruction") or "")[:3000],
                                  str(body.get("model") or "auto"), asst.online())
        except Exception as e:
            return wsfail(e)

    # Read aloud in the workspaces: the assistant's own voice, rendered here and played on the user's device
    @app.post("/api/ws/speak")
    def ws_speak(body: dict, request: Request):
        if (r := limited(request)):
            return r
        text = str(body.get("text") or "").strip()[:1500]
        if not text:
            return wsfail(ValueError("Nothing to read."))
        audio = asst.reply_audio(text)
        return {"audio": audio} if audio else wsfail(ValueError("The voice is not available right now."))

    # Search and questions across all of the account's own files (each account has its own index)
    @app.post("/api/ws/knowledge/ask")
    def ws_knowledge_ask(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            accounts.count_command(uid_of(request))
            return knowledge.ask(asst, uid_of(request), str(body.get("question") or "")[:1000],
                                 str(body.get("model") or "auto"), asst.online())
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/knowledge/search")
    def ws_knowledge_search(q: str, request: Request):
        try:
            return {"hits": knowledge.search(uid_of(request), q[:500], 8)}
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/knowledge/rebuild")
    def ws_knowledge_rebuild(request: Request):
        if (r := limited(request)):
            return r
        try:
            return knowledge.rebuild(uid_of(request))
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/knowledge/page")
    def ws_knowledge_page(body: dict, request: Request):
        if (r := limited(request)):
            return r
        if not asst.online():
            return wsfail(ValueError("FULATO is offline. Switch to Auto or Online to add a website."))
        try:
            return wsp.add_page(uid_of(request), str(body.get("url") or ""))
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/compare")
    def ws_compare(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            accounts.count_command(uid_of(request))
            return wsp.compare_one(asst, str(body.get("question") or ""), str(body.get("model") or ""), asst.online())
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/knowledge/status")
    def ws_knowledge_status(request: Request):
        try:
            return knowledge.sync(uid_of(request))
        except Exception as e:
            return wsfail(e)

    # What FULATO remembers about the signed-in account (its own memory file only)
    @app.get("/api/memory")
    def memory_list(request: Request):
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            return {"items": tools.memories(), "paused": tools.memory_paused()}
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/memory/add")
    def memory_add(body: dict, request: Request):
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            items = tools.add_memory(str(body.get("text") or ""))
            return {"items": items, "paused": tools.memory_paused()}
        except ValueError as e:
            return wsfail(e)
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/memory/edit")
    def memory_edit(body: dict, request: Request):
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            i = int(body.get("index", -1))
            items = tools.edit_memory(i, str(body.get("old_text") or ""), str(body.get("text") or ""))
            return {"items": items, "paused": tools.memory_paused()}
        except ValueError as e:
            return wsfail(e)
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/memory/forget")
    def memory_forget(body: dict, request: Request):
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            items = tools.memories()
            i = int(body.get("index", -1))
            if not 0 <= i < len(items) or items[i] != body.get("text"):
                return wsfail(ValueError("That memory changed; reload and try again."))
            items.pop(i)
            f = tools._memory_file()
            f.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
            return {"items": items, "paused": tools.memory_paused()}
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/memory/clear")
    def memory_clear(request: Request):
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            return {"items": tools.clear_memories(), "paused": tools.memory_paused()}
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/memory/toggle")
    def memory_toggle(body: dict, request: Request):
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            paused = tools.set_memory_paused(bool(body.get("paused")))
            return {"items": tools.memories(), "paused": paused}
        finally:
            tools._WHO.reset(tok)

    # Local folder brain (admin-only: indexes host PC folders into the owner's private RAG index)
    @app.get("/api/knowledge/folders")
    def knowledge_folders_list(request: Request):
        uid = uid_of(request)
        return {"folders": knowledge.list_folders(uid), "stats": knowledge.stats(uid)}

    @app.post("/api/knowledge/folders/add")
    def knowledge_folders_add(body: dict, request: Request):
        uid = uid_of(request)
        try:
            folders = knowledge.add_folder(uid, str(body.get("path") or ""))
            sync_res = knowledge.sync(uid)
            return {"folders": folders, "stats": knowledge.stats(uid), "sync": sync_res}
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/knowledge/folders/preset")
    def knowledge_folders_preset(body: dict, request: Request):
        uid = uid_of(request)
        preset = str(body.get("preset") or "").strip().lower()
        mapping = {
            "documents": Path.home() / "Documents",
            "desktop": Path.home() / "Desktop",
            "downloads": Path.home() / "Downloads",
        }
        if preset not in mapping:
            return wsfail(ValueError("Unknown preset folder."))
        try:
            folders = knowledge.add_folder(uid, str(mapping[preset]))
            sync_res = knowledge.sync(uid)
            return {"folders": folders, "stats": knowledge.stats(uid), "sync": sync_res}
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/knowledge/folders/remove")
    def knowledge_folders_remove(body: dict, request: Request):
        uid = uid_of(request)
        try:
            folders = knowledge.remove_folder(uid, str(body.get("path") or ""))
            sync_res = knowledge.sync(uid)
            return {"folders": folders, "stats": knowledge.stats(uid), "sync": sync_res}
        except ValueError as e:
            return wsfail(e)

    # Zero-knowledge AES-256-GCM sync envelope (strictly per signed-in account)
    @app.get("/api/sync/status")
    def sync_status(request: Request):
        from . import sync as sync_mod
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            return sync_mod.get_sync_status(uid_of(request))
        finally:
            tools._WHO.reset(tok)

    # Live Meeting & Lecture Copilot (Task T6 — strictly per account)
    @app.get("/api/meetings")
    def meetings_list(request: Request):
        from . import meetings
        return {"meetings": meetings.list_meetings(uid_of(request))}

    @app.post("/api/meetings")
    def meetings_create(body: dict, request: Request):
        from . import meetings
        return meetings.create_meeting(uid_of(request), str(body.get("title") or ""))

    @app.get("/api/meetings/{mid}")
    def meetings_get(mid: str, request: Request):
        from . import meetings
        try:
            return meetings.get_meeting(uid_of(request), mid)
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/meetings/{mid}/segment")
    def meetings_segment(mid: str, body: dict, request: Request):
        from . import meetings
        try:
            return meetings.append_segment(uid_of(request), mid, str(body.get("text") or ""), str(body.get("speaker") or "Speaker"))
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/meetings/{mid}/summarize")
    def meetings_summarize(mid: str, body: dict, request: Request):
        from . import meetings
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            return meetings.summarize_meeting(asst, uid_of(request), mid, str(body.get("model") or "auto"), asst.online())
        except Exception as e:
            return wsfail(e)
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/meetings/{mid}/action-to-task")
    def meetings_action_to_task(mid: str, body: dict, request: Request):
        from . import meetings
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            return meetings.push_action_to_tasks(uid_of(request), mid, int(body.get("index", -1)))
        except ValueError as e:
            return wsfail(e)
        finally:
            tools._WHO.reset(tok)

    @app.post("/api/meetings/{mid}/ask")
    def meetings_ask(mid: str, body: dict, request: Request):
        from . import meetings
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            return meetings.ask_meeting(asst, uid_of(request), mid, str(body.get("question") or ""), str(body.get("model") or "auto"), asst.online())
        except Exception as e:
            return wsfail(e)
        finally:
            tools._WHO.reset(tok)

    @app.get("/api/meetings/{mid}/markdown")
    def meetings_markdown(mid: str, request: Request):
        from . import meetings
        try:
            return {"markdown": meetings.export_markdown(uid_of(request), mid)}
        except ValueError as e:
            return wsfail(e)

    @app.delete("/api/meetings/{mid}")
    def meetings_delete(mid: str, request: Request):
        from . import meetings
        try:
            return {"ok": meetings.delete_meeting(uid_of(request), mid)}
        except ValueError as e:
            return wsfail(e)

    # Anywhere Phone-to-PC E2EE Remote Control (Task T7)
    @app.get("/api/remote/devices")
    def remote_devices_list():
        from . import remote_relay
        return {"devices": remote_relay.list_devices()}

    @app.post("/api/remote/pair")
    def remote_pair(body: dict):
        from . import remote_relay
        return remote_relay.create_device(str(body.get("label") or "My Phone"))

    @app.post("/api/remote/revoke")
    def remote_revoke(body: dict):
        from . import remote_relay
        return {"ok": remote_relay.revoke_device(str(body.get("device_id") or ""))}

    @app.post("/api/remote/dispatch")
    def remote_dispatch(body: dict, request: Request):
        from . import remote_relay
        ip = request.client.host if request.client else "unknown"
        if too_many(bad_tokens, "remote:" + ip, 30, 60):
            return JSONResponse({"error": "Too many failed remote requests. Try again in a minute."}, status_code=429)
        try:
            return remote_relay.dispatch_encrypted(body)
        except ValueError as e:
            return wsfail(e)

    # Live App Plugins & OAuth connectors (strictly per account)
    def _is_admin_req(request: Request) -> bool:
        u = getattr(request.state, "user", None)
        return not u or u.get("role") == "admin"

    def _req_origin(request: Request) -> str:
        origin = request.headers.get("origin") or ""
        if origin:
            return origin.rstrip("/")
        host = request.headers.get("host") or ""
        scheme = request.url.scheme or "http"
        return f"{scheme}://{host}" if host else ""

    @app.get("/api/connectors")
    @app.get("/api/plugins")
    def connectors_list(request: Request):
        from . import connectors, plugin_oauth
        adm = _is_admin_req(request)
        items = connectors.list_connectors(uid_of(request), is_admin=adm)
        return {
            "connectors": items,
            "plugins": items,
            "oauth_apps": plugin_oauth.list_oauth_apps(_req_origin(request)),
            "is_admin": adm,
        }

    @app.post("/api/connectors/connect")
    @app.post("/api/plugins/connect")
    def connectors_connect(body: dict, request: Request):
        from . import connectors
        try:
            connectors.connect(
                uid_of(request), str(body.get("id") or ""), str(body.get("token") or ""),
                str(body.get("account_hint") or ""),
                refresh_token=str(body.get("refresh_token") or ""),
                expires_at=float(body.get("expires_at") or 0),
            )
            items = connectors.list_connectors(uid_of(request), is_admin=_is_admin_req(request))
            return {"connectors": items, "plugins": items}
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/plugins/google-suite")
    def plugins_connect_google_suite(body: dict, request: Request):
        from . import connectors
        try:
            connectors.connect_google_suite(
                uid_of(request), str(body.get("token") or ""), str(body.get("account_hint") or ""),
                refresh_token=str(body.get("refresh_token") or ""),
                expires_at=float(body.get("expires_at") or 0),
            )
            items = connectors.list_connectors(uid_of(request), is_admin=_is_admin_req(request))
            return {"connectors": items, "plugins": items}
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/plugins/auto-connect")
    def plugins_auto_connect(body: dict, request: Request):
        from . import connectors
        try:
            items = connectors.auto_connect_local(uid_of(request), str(body.get("id") or ""), is_admin=_is_admin_req(request))
            return {"connectors": items, "plugins": items}
        except ValueError as e:
            return wsfail(e)

    @app.get("/api/plugins/oauth/apps")
    def plugins_oauth_apps_list(request: Request):
        from . import plugin_oauth
        return {"apps": plugin_oauth.list_oauth_apps(_req_origin(request))}

    @app.post("/api/plugins/oauth/apps")
    def plugins_oauth_apps_save(body: dict, request: Request):
        from . import connectors, plugin_oauth
        try:
            apps = plugin_oauth.save_app_creds(
                str(body.get("provider") or ""),
                str(body.get("client_id") or ""),
                str(body.get("client_secret") or ""),
            )
            items = connectors.list_connectors(uid_of(request), is_admin=_is_admin_req(request))
            return {"apps": apps, "plugins": items, "connectors": items}
        except ValueError as e:
            return wsfail(e)

    @app.delete("/api/plugins/oauth/apps/{provider}")
    def plugins_oauth_apps_delete(provider: str, request: Request):
        from . import connectors, plugin_oauth
        try:
            apps = plugin_oauth.remove_app_creds(provider)
            items = connectors.list_connectors(uid_of(request), is_admin=_is_admin_req(request))
            return {"apps": apps, "plugins": items, "connectors": items}
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/plugins/oauth/start")
    def plugins_oauth_start(body: dict, request: Request):
        from . import plugin_oauth
        try:
            return plugin_oauth.start_oauth(
                uid_of(request),
                str(body.get("id") or body.get("plugin") or ""),
                origin=_req_origin(request),
            )
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/plugins/oauth/open-browser")
    def plugins_oauth_open_browser(body: dict, request: Request):
        """Open a verified HTTPS OAuth URL in the host PC's default browser so frameless desktop apps are never hijacked."""
        if not is_local(request.client.host if request.client else None, request.headers):
            return JSONResponse({"error": "only from this PC"}, status_code=403)
        url = str(body.get("url") or "").strip()
        from urllib.parse import urlparse
        import webbrowser
        parsed = urlparse(url)
        allowed_hosts = {
            "accounts.google.com",
            "mqmqhfmmpxrzdcaruhor.supabase.co",
            "github.com",
            "api.notion.com",
            "slack.com",
            "login.microsoftonline.com",
            "discord.com",
        }
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in allowed_hosts:
            return JSONResponse({"error": "Unsupported OAuth host."}, status_code=400)
        webbrowser.open(url, new=2)
        return {"ok": True}

    @app.get("/api/plugins/oauth/callback")
    def plugins_oauth_callback(state: str = "", code: str = "", error: str = ""):
        from fastapi.responses import HTMLResponse
        from . import plugin_oauth
        res = plugin_oauth.complete_oauth(state=state, code=code, error=error)
        return HTMLResponse(plugin_oauth.callback_html(res), status_code=200 if res.get("ok") else 400)

    @app.post("/api/connectors/test")
    @app.post("/api/plugins/test")
    def connectors_test(body: dict, request: Request):
        from . import connectors
        try:
            return connectors.test_connector(uid_of(request), str(body.get("id") or ""))
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/plugins/action")
    def plugins_action(body: dict, request: Request):
        from . import connectors
        try:
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            return connectors.execute_action(
                uid_of(request), str(body.get("id") or ""), str(body.get("action") or ""), params
            )
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/connectors/disconnect")
    @app.post("/api/plugins/disconnect")
    def connectors_disconnect(body: dict, request: Request):
        from . import connectors
        try:
            connectors.disconnect(uid_of(request), str(body.get("id") or ""))
            items = connectors.list_connectors(uid_of(request), is_admin=_is_admin_req(request))
            return {"connectors": items, "plugins": items}
        except ValueError as e:
            return wsfail(e)

    # Cloud starter credits, Pro entitlement & verified billing webhook (Task T10)
    @app.get("/api/billing/status")
    def billing_status(request: Request):
        from . import billing
        return billing.get_entitlement(uid_of(request))

    @app.post("/api/billing/webhook")
    async def billing_webhook(request: Request):
        from . import billing
        secret = os.environ.get("FULATO_BILLING_WEBHOOK_SECRET", "").strip()
        if not secret:
            return JSONResponse({"error": "Billing webhook is not configured."}, status_code=503)
        raw = await request.body()
        sig = request.headers.get("X-Fulato-Signature", "")
        if not billing.verify_webhook_signature(raw, sig, secret):
            return JSONResponse({"error": "Invalid webhook signature."}, status_code=401)
        try:
            ev = json.loads(raw.decode("utf-8"))
            return billing.apply_subscription_event(str(ev["uid"]), str(ev["tier"]), str(ev["status"]))
        except Exception as e:
            return wsfail(e)

    # Proactive Daily Briefing & Scheduled Routines (Task T8 — strictly per account)
    @app.get("/api/briefing")
    def briefing_today(request: Request):
        from . import briefing
        tok = tools.set_who(request.state.user, not request.state.local)
        try:
            return briefing.build_daily_briefing(uid_of(request))
        finally:
            tools._WHO.reset(tok)

    @app.get("/api/routines")
    def routines_list(request: Request):
        from . import briefing
        return briefing.get_state(uid_of(request))

    @app.post("/api/routines/toggle")
    def routines_toggle(body: dict, request: Request):
        from . import briefing
        try:
            return briefing.toggle_routine(
                uid_of(request),
                str(body.get("id") or ""),
                bool(body.get("enabled")),
                str(body.get("time") or ""),
                str(body.get("topic") or ""),
                body.get("day"),
            )
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/routines/own")
    def routines_own(body: dict, request: Request):
        from . import briefing
        try:
            return briefing.save_own(uid_of(request), body)
        except ValueError as e:
            return wsfail(e)

    @app.delete("/api/routines/own/{rid}")
    def routines_own_delete(rid: str, request: Request):
        from . import briefing
        return briefing.delete_own(uid_of(request), rid)

    @app.post("/api/routines/seen")
    def routines_seen(request: Request):
        from . import briefing
        return briefing.seen(uid_of(request))

    @app.post("/api/routines/prefs")
    def routines_prefs(body: dict, request: Request):
        from . import briefing
        try:
            return briefing.update_prefs(
                uid_of(request),
                int(body.get("quiet_start", 22)),
                int(body.get("quiet_end", 7)),
                bool(body.get("voice_briefing", False)),
            )
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/routines/run")
    def routines_run(body: dict, request: Request):
        from . import briefing
        if (r := limited(request)):
            return r
        try:  # made in the background; the result comes as an alert and into the history
            started = briefing.start(asst, request.state.user, str(body.get("id") or "").strip(), not request.state.local)
            return {"started": started, **briefing.get_state(uid_of(request))}
        except ValueError as e:
            return wsfail(e)

    @app.post("/api/ws/research")
    def ws_research(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            accounts.count_command(uid_of(request))
            return wsp.research(asst, str(body.get("question") or "").strip()[:500], str(body.get("depth") or "standard"),
                               str(body.get("model") or "auto"), asst.online())
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/code/tree")
    def ws_tree(path: str, request: Request):
        try:
            need_admin(request)
            return wsp.tree(path)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/code/file")
    def ws_code_read(path: str, request: Request):
        try:
            need_admin(request)
            return wsp.read_code(path)
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/code/file")
    def ws_code_save(body: dict, request: Request):
        try:
            need_admin(request)
            return wsp.save_code(str(body.get("path") or ""), str(body.get("text") or ""), body.get("mtime"))
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/code/run")
    def ws_code_run(body: dict, request: Request):
        """Run the Python file in the editor in the locked room (assistant/sandbox.py); fix: let the AI correct it and try again."""
        if (r := limited(request)):
            return r
        try:
            need_admin(request)
            path, text = str(body.get("path") or ""), str(body.get("text") or "")
            if body.get("fix"):
                return wsp.fix_code(asst, path, text, str(body.get("model") or "auto"), asst.online())
            return wsp.run_code(path, text)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/code/checkpoints")
    def ws_cks(request: Request):
        try:
            need_admin(request)
            return {"checkpoints": wsp.checkpoints()}
        except Exception as e:
            return wsfail(e)

    @app.post("/api/ws/code/restore")
    def ws_restore(body: dict, request: Request):
        try:
            need_admin(request)
            return wsp.restore(str(body.get("id") or ""))
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/apps")
    async def ws_apps(request: Request):
        try:
            need_admin(request)
            return {"apps": await asyncio.to_thread(wsp.apps_catalog)}
        except Exception as e:
            return wsfail(e)

    @app.get("/api/ws/apps/icon/{key}")
    def ws_icon(key: str, request: Request):
        p = wsp.icon_file(key)
        if not p or request.state.user.get("role") != "admin":
            return JSONResponse({"error": "no icon"}, status_code=404)
        return FileResponse(p, media_type="image/png", headers={"Cache-Control": "max-age=86400"})

    # ── Translate workspace (per-account language prefs, text & image translation) ──────────────────
    from . import translate as trlib

    @app.get("/api/translate/prefs")
    async def translate_prefs_get(request: Request):
        try:
            prefs = trlib.get_prefs(uid_of(request))
            ocr = await asyncio.to_thread(trlib.ocr_capabilities)
            online = await asyncio.to_thread(asst.online)
            return {**prefs, "ocr": ocr, "online": online}
        except Exception as e:
            return wsfail(e)

    @app.post("/api/translate/prefs")
    async def translate_prefs_save(body: dict, request: Request):
        try:
            return trlib.save_prefs(uid_of(request), body)
        except Exception as e:
            return wsfail(e)

    @app.post("/api/translate")
    async def translate_run(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            accounts.count_command(uid_of(request))
            return await asyncio.to_thread(
                trlib.translate_text,
                asst,
                str(body.get("text") or ""),
                str(body.get("source") or "auto"),
                str(body.get("target") or "en"),
                str(body.get("source_name") or ""),
                str(body.get("target_name") or ""),
                str(body.get("model") or "auto"),
            )
        except Exception as e:
            return wsfail(e)

    @app.post("/api/translate/image")
    async def translate_img_run(body: dict, request: Request):
        if (r := limited(request)):
            return r
        try:
            accounts.count_command(uid_of(request))
            return await asyncio.to_thread(
                trlib.translate_image,
                asst,
                str(body.get("image") or ""),
                str(body.get("source") or "auto"),
                str(body.get("target") or "en"),
                str(body.get("source_name") or ""),
                str(body.get("target_name") or ""),
                str(body.get("model") or "auto"),
            )
        except Exception as e:
            return wsfail(e)

    @app.get("/api/translate/packs")
    async def translate_packs_list():
        return await asyncio.to_thread(trlib.list_packs)

    @app.post("/api/translate/packs/download")
    async def translate_packs_download(body: dict, request: Request):
        try:
            need_admin(request)
            return await asyncio.to_thread(
                trlib.start_pack_download,
                str(body.get("kind") or ""),
                str(body.get("id") or ""),
            )
        except Exception as e:
            return wsfail(e)

    @app.delete("/api/translate/packs/{kind}/{pack_id}")
    async def translate_packs_delete(kind: str, pack_id: str, request: Request):
        try:
            need_admin(request)
            return await asyncio.to_thread(trlib.delete_pack, kind, pack_id)
        except Exception as e:
            return wsfail(e)

    @app.post("/api/translate/ocr/install-engine")
    async def translate_ocr_install(request: Request):
        try:
            need_admin(request)
            return await asyncio.to_thread(trlib.install_tesseract_engine)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/offline-models/status")
    async def offline_models_status():
        from . import offline_models
        return await asyncio.to_thread(offline_models.status)

    @app.post("/api/offline-models/download")
    async def offline_models_download(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Only the admin can download offline models."}, status_code=403)
        from . import offline_models
        try:
            body = await request.json()
        except Exception:
            body = {}
        pack = str((body or {}).get("pack") or "all").strip()
        try:
            return await asyncio.to_thread(offline_models.start_download, pack)
        except ValueError as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=500)

    @app.post("/api/offline-models/cancel")
    async def offline_models_cancel(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Only the admin can cancel offline model downloads."}, status_code=403)
        from . import offline_models
        return await asyncio.to_thread(offline_models.cancel_download)

    @app.get("/api/local-models/pc/catalog")
    async def pc_local_models_catalog():
        from . import offline_models
        active = str((asst.cfg.get("llm") or {}).get("main") or "")
        return await asyncio.to_thread(offline_models.pc_catalog, active)

    @app.post("/api/local-models/pc/pull")
    async def pc_local_models_pull(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Only the admin can download local PC models."}, status_code=403)
        from . import offline_models
        try:
            body = await request.json()
        except Exception:
            body = {}
        model_id = str((body or {}).get("model_id") or "").strip()
        try:
            return await asyncio.to_thread(offline_models.start_pc_pull, model_id)
        except ValueError as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=500)

    @app.post("/api/local-models/pc/pull/cancel")
    async def pc_local_models_pull_cancel(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Only the admin can cancel local PC downloads."}, status_code=403)
        from . import offline_models
        return await asyncio.to_thread(offline_models.cancel_pc_pull)

    @app.post("/api/local-models/pc/activate")
    async def pc_local_models_activate(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Only the admin can switch the active local PC model."}, status_code=403)
        from . import config, offline_models
        try:
            body = await request.json()
        except Exception:
            body = {}
        model_id = str((body or {}).get("model_id") or "").strip()
        hit = next((m for m in offline_models.PC_MODEL_CATALOG if m["id"] == model_id or m["ollama_tag"] == model_id), None)
        if not hit:
            return JSONResponse({"error": "Unknown Windows PC catalog model."}, status_code=400)
        tag = hit["ollama_tag"]
        _, installed = await asyncio.to_thread(offline_models._ollama_installed_map)
        if tag not in installed:
            return JSONResponse({"error": "Download this model first before activating it."}, status_code=400)
        asst.cfg.setdefault("llm", {})["main"] = tag
        asst.cfg["llm"]["num_ctx"] = int(hit.get("context_length") or 8192)
        if asst.brain:
            asst.brain.model = tag
        config.save(asst.cfg)
        return {"ok": True, "active_model": tag}

    @app.post("/api/local-models/pc/unload")
    async def pc_local_models_unload(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Only the admin can unload local PC models."}, status_code=403)
        from . import offline_models
        try:
            body = await request.json()
        except Exception:
            body = {}
        model_id = str((body or {}).get("model_id") or "").strip()
        try:
            return await asyncio.to_thread(offline_models.unload_pc_model, model_id)
        except ValueError as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=500)

    @app.post("/api/local-models/pc/delete")
    async def pc_local_models_delete(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Only the admin can delete local PC models."}, status_code=403)
        from . import offline_models
        try:
            body = await request.json()
        except Exception:
            body = {}
        model_id = str((body or {}).get("model_id") or "").strip()
        active = str((asst.cfg.get("llm") or {}).get("main") or "")
        try:
            return await asyncio.to_thread(offline_models.delete_pc_model, model_id, active)
        except ValueError as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=500)

    @app.get("/api/update/check")
    async def update_check(force: int = 0):
        from . import updater
        return await asyncio.to_thread(updater.check_update, bool(force))

    @app.post("/api/update/apply")
    async def update_apply(request: Request):
        if not is_admin(request):
            return JSONResponse({"error": "Only the admin can install updates."}, status_code=403)
        from . import updater
        return await asyncio.to_thread(updater.start_update)

    @app.get("/api/apps")
    async def apps_list():
        from . import tools
        return {"apps": await asyncio.to_thread(tools.installed_apps)}

    @app.post("/api/action")
    def action(a: Action):
        try:
            result = asst.quick_action(a.name, a.args)
            try:
                from . import tools
                return {"result": result, "audio": tools.audio_state()}
            except Exception:
                return {"result": result}
        except Exception as e:
            return JSONResponse({"error": wsp.safe_error(e)}, status_code=400)

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        host = sock.client.host if sock.client else None
        local = is_local(host, sock.headers) and trusted_origin(sock.headers.get("origin"), sock.headers.get("host"))
        if not local and await asyncio.to_thread(devices.check, str(sock.query_params.get("token") or ""),
                                                 host or "") is None:
            await sock.close(code=4401)
            return
        user = await asyncio.to_thread(accounts.session_user, sock.query_params.get("session"))
        if not user:
            await sock.close(code=4403)
            return
        await sock.accept()
        hub.clients.add(sock)
        hub.online[sock] = user["id"]
        hub.sessions[sock] = str(sock.query_params.get("session") or "")
        if user.get("role") == "admin":
            hub.admins.add(sock)
            if local:
                hub.local_admins.add(sock)
        adm = user.get("role") == "admin"
        await sock.send_text(json.dumps({"type": "hello", "name": hub.name, "local": local,
                                         "state": hub.state if adm or hub.state in ("starting", "error") else "idle",
                                         "halted": safety.halted(), "sos": safety.sos_active(),
                                         "status": hub.status if adm else "Ready", "recent": hub.recent_for(user)},
                                        ensure_ascii=False))
        try:
            while True:
                await sock.receive_text()  # clients send commands over HTTP; this keeps the socket open
        except (WebSocketDisconnect, Exception):
            hub.forget(sock)

    if (UI_DIST / "index.html").exists():
        app.mount("/", StaticFiles(directory=UI_DIST, html=True), name="ui")
    else:
        @app.get("/", response_class=HTMLResponse)
        def no_ui():
            return "<h2>App UI not built yet. Run: cd app &amp;&amp; npm run build</h2>"
    return app


class ServerControl:
    """Manage the local HTTP listener and optional LAN TLS listener on one asyncio event loop."""

    def __init__(self, hub: Hub, asst, port: int, tls_port: int | None = None):
        self.hub, self.asst, self.port = hub, asst, port
        self.tls_port = int(tls_port) if tls_port is not None else port + 1
        self.server = None
        self.tls_server = None
        self.servers: list = []
        self.tls_info = None
        self.thread = None

    def start(self, lan: bool) -> None:
        import uvicorn

        class _BgServer(uvicorn.Server):
            def install_signal_handlers(self) -> None:
                pass

        app = create_app(self.hub, self.asst)
        http_cfg = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning")
        self.server = _BgServer(http_cfg)

        if lan:
            self.tls_info = server_cert()
            tls_cfg = uvicorn.Config(
                app,
                host="0.0.0.0",
                port=self.tls_port,
                log_level="warning",
                lifespan="off",
                ssl_certfile=str(self.tls_info.cert_path),
                ssl_keyfile=str(self.tls_info.key_path),
                ssl_version=ssl.PROTOCOL_TLS_SERVER,
                ssl_ciphers="HIGH:!aNULL:!eNULL:!MD5:!RC4",
            )
            tls_cfg.load()
            if tls_cfg.ssl is not None:
                tls_cfg.ssl.minimum_version = ssl.TLSVersion.TLSv1_2
            self.tls_server = _BgServer(tls_cfg)
        else:
            self.tls_server = None
            self.tls_info = None

        servers = [s for s in (self.server, self.tls_server) if s is not None]
        self.servers = servers

        async def _serve_all() -> None:
            await asyncio.gather(*(s.serve() for s in servers))

        self.thread = threading.Thread(target=lambda: asyncio.run(_serve_all()), daemon=True, name="server")
        self.thread.start()

    def stop(self) -> None:
        for s in self.servers:
            s.should_exit = True
        if self.thread:
            self.thread.join(timeout=10)
        self.server = None
        self.tls_server = None
        self.servers = []
        self.thread = None

    def restart(self) -> None:
        self.stop()
        time.sleep(0.5)
        self.start(self.asst.cfg.get("lan", False))
