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
from . import checks, devices, mcp_client, safety, secure, tls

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
    PRIVATE = {"user", "reply", "partial", "state", "video", "video_done", "studio"}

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
    PUBLIC = {"/api/ping", "/api/site", "/api/site/photo", "/api/auth/signup", "/api/auth/login", "/api/devices/pair"}
    safety.attach(hub)
    secure.lock_down(DATA)  # only this Windows user may read data/ (accounts, keys, tokens)
    secure.migrate()  # API keys, bot token and OAuth secrets saved before sealing existed

    def is_public(path: str) -> bool:
        return path in PUBLIC or path.startswith("/api/auth/oauth/")

    # Customers can chat, search, use skills and agents, and keep their own reminders, notes and memory. Anything
    # that controls the owner's PC (apps, buttons, mic, speakers), changes shared settings, installs code or uses the
    # owner's credentials (API keys, Telegram) is for admins only.
    OWNER_PATHS = ("/api/apps", "/api/action", "/api/mic", "/api/listen", "/api/stop", "/api/telegram", "/api/settings",
                   "/api/apis")
    OWNER_WRITES = ("/api/skills", "/api/agents")  # /api/providers: every account manages its own keys

    def admin_only(path: str, method: str) -> bool:
        if path.startswith(("/api/admin/", "/api/mcp")) or path.startswith("/api/tls/") or path == "/api/pair":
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
            if path == "/api/listen" and local and not request.headers.get("x-session"):
                pass  # the desktop app's hotkey on this PC (no account): start listening
            elif not is_public(path):
                sess = request.headers.get("x-session") or (  # a <video> tag can't send headers
                    request.query_params.get("session") if (path.startswith(("/api/video/", "/api/ws/apps/icon/")) or path == "/api/auth/photo" or (path.startswith("/api/ws/files/") and path.endswith("/raw"))) and request.method == "GET"
                    else None)
                user = await asyncio.to_thread(accounts.session_user, sess)
                if not user:
                    return JSONResponse({"error": "sign in needed", "signin": True}, status_code=401)
                if admin_only(path, request.method) and user.get("role") != "admin":
                    return JSONResponse({"error": "Only an admin can change this. Ask the admin, or sign in "
                                                  "with an admin account."}, status_code=403)
                if (path.startswith("/api/video/") and user.get("role") != "admin"
                        and not await asyncio.to_thread(accounts.feature, "video_studio")):
                    return JSONResponse({"error": "Video Studio is not available yet."}, status_code=403)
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
        try:
            u = accounts.login(body.get("email"), body.get("password"), request.client.host if request.client else "")
        except Problem as e:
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
        if body.on:
            try:
                asst.stop_speaking()
            except Exception:
                pass
        return {"halted": safety.halted()}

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

        def later():  # folders somebody asked to be watched, once the rest is up
            from . import studio_kit
            studio_kit.watch_run()
        t = threading.Timer(6, later)
        t.daemon = True
        t.start()

    @app.get("/api/ping")
    def ping():
        return {"app": "offline-assistant", "name": hub.name}

    @app.get("/api/status")
    def status(request: Request):
        admin = request.state.user.get("role") == "admin"  # what the PC is doing right now is not a member's business
        return {"name": hub.name, "state": hub.state if admin or hub.state in ("starting", "error") else "idle",
                "status": hub.status if admin else ("Ready" if asst.ready.is_set() else hub.status),
                "ready": asst.ready.is_set(),
                "error": asst.error, "mode": asst.cfg.get("mode", "auto"), "online": asst.online(),
                "mic": asst.use_mic, "mic_on": asst.mic_live() if asst.ready.is_set() else asst.cfg.get("mic_on", True), "pc_access": asst.cfg.get("pc_access", False), "pc_locked": asst.cfg.get("pc_access_locked", False), "local": is_local(request.client.host if request.client else None, request.headers),
                "recent": hub.recent_for(request.state.user)}

    @app.get("/api/weather")
    async def weather(city: str = ""):
        if not city.strip():
            return fail(Problem("Add your city."))
        try:
            return await asyncio.to_thread(tools.weather_now, city[:80])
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
    ADMIN_SETTINGS = {"lan", "allow_commands", "pc_access", "pc_access_locked"}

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
    def schedule_list():
        now = time.time()
        its = planner.mine()
        return {"items": sorted(its, key=lambda i: (i["status"] != "waiting", i["at"] if i["status"] == "waiting" else -i["at"])),
                "runs": planner.runs(), "notes": planner.notes()[::-1], "telegram": planner.tg_public(),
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

    # ── video edits ─────────────────────────────────────────────────────────
    from . import video

    @app.get("/api/video/jobs")
    def video_list():
        return {"jobs": [video.public(j) for j in video.jobs()[::-1] if video.mine(j)], "styles": video.STYLES}

    def upload_dir(request: Request) -> Path:
        """Admins upload into the shared folder; every customer gets a folder of their own."""
        u = request.state.user
        d = video.UPLOADS if u.get("role") == "admin" else video.UPLOADS / (re.sub(r"[^a-zA-Z0-9]", "", u["id"]) or "x")
        d.mkdir(parents=True, exist_ok=True)
        return d

    def own_upload(request: Request, path: str) -> str:
        """A customer may only point at files it uploaded itself, never at other files on the owner's PC.
        Returns the checked full path, or raises."""
        base = os.path.realpath(upload_dir(request))
        full = os.path.realpath(path)
        if not full.startswith(base + os.sep):
            raise Problem("Upload the video first.")
        return full

    @app.post("/api/video/edit")
    def video_edit(body: dict, request: Request):
        try:
            req = str(body.get("request", ""))
            path = str(body.get("path", ""))
            if not body.get("job") and request.state.user.get("role") != "admin":
                path = own_upload(request, path)
            if body.get("job"):
                j = video.change(str(body["job"]), req, str(body.get("style", "")), body.get("opts") or None)
            else:
                # the person says what they want; the style is read from their words (nothing picked in the UI)
                style = video.style_from(str(body.get("style", ""))) or video.style_from(req) or ("clean" if req.strip() else "vlog")
                j = video.submit(path, style,
                                 video.opts_from_request(req) | (body.get("opts") or {}), request=req)
            return {"job": video.public(j)}
        except Exception as e:
            return fail(Problem(wsp.safe_error(e)))

    # ── Video Studio editor (edit by hand; export with HyperFrames) ──────────
    from . import studio

    def _who(request: Request):
        u = request.state.user
        return u["id"], u.get("role") == "admin"

    def own_media(request: Request, mid: str) -> str:
        """Stops one account from opening another account's media by guessing its id."""
        uid, admin = _who(request)
        if not studio.may_use(mid, uid, admin):
            raise HTTPException(404, "Media not found.")
        return mid

    def _sp(fn):
        try:
            return fn()
        except (studio.Problem, ValueError, FileNotFoundError) as e:
            return fail(Problem(wsp.safe_error(e)))

    @app.get("/api/video/studio/projects")
    def studio_list(request: Request, trash: int = 0):
        return {"projects": studio.projects(*_who(request), bool(trash))}

    @app.get("/api/video/studio/storage")
    def studio_storage(request: Request):
        return _sp(lambda: studio.storage_all(*_who(request)))

    @app.post("/api/video/studio/storage/clear")
    def studio_clear(body: dict, request: Request):
        return _sp(lambda: studio.clear_cache(*_who(request), str(body.get("project") or ""), bool(body.get("proxies"))))

    @app.post("/api/video/studio/projects/{pid}/meta")
    def studio_meta(pid: str, body: dict, request: Request):
        return _sp(lambda: {"project": studio.set_meta(pid, *_who(request), body)})

    @app.post("/api/video/studio/projects/{pid}/trash")
    def studio_trash(pid: str, request: Request):
        return _sp(lambda: studio.trash(pid, *_who(request)) or {"ok": True})

    @app.post("/api/video/studio/projects/{pid}/untrash")
    def studio_untrash(pid: str, request: Request):
        return _sp(lambda: studio.trash(pid, *_who(request), True) or {"ok": True})

    @app.post("/api/video/studio/projects")
    async def studio_new(body: dict, request: Request):
        uid, admin = _who(request)

        def make():
            job = video.get(body["job"]) if body.get("job") else None
            if body.get("job") and (not job or job.get("status") != "done"):
                raise studio.Problem("That edit is not finished yet.")
            return {"project": studio.create(uid, body.get("name", ""), body.get("aspect", "9:16"),
                                             [str(m) for m in body.get("media") or [] if studio.may_use(str(m), uid, admin)], job,
                                             str(body.get("template") or ""))}
        return await asyncio.to_thread(_sp, make)

    @app.get("/api/video/studio/templates")
    def studio_templates(request: Request):
        _who(request)  # signed in only, like the rest of the studio
        return {"templates": studio.templates()}

    @app.get("/api/video/studio/projects/{pid}")
    def studio_get(pid: str, request: Request):
        def load():
            uid, adm = _who(request)
            pr = studio.get(pid, uid, adm)
            return {"project": pr, "media": studio.media_for(uid, adm, pr)}
        return _sp(load)

    @app.post("/api/video/studio/projects/{pid}")
    def studio_save(pid: str, body: dict, request: Request):
        return _sp(lambda: {"project": studio.save(pid, body, *_who(request))})

    @app.delete("/api/video/studio/projects/{pid}")
    def studio_delete(pid: str, request: Request):
        return _sp(lambda: studio.delete(pid, *_who(request)) or {"ok": True})

    @app.post("/api/video/studio/projects/{pid}/export")
    def studio_export(pid: str, body: dict, request: Request):
        return _sp(lambda: {"export": studio.export(pid, *_who(request), body.get("quality", "looks"), body.get("range"), body.get("opts"))})

    @app.post("/api/video/studio/projects/{pid}/queue")
    def studio_queue(pid: str, body: dict, request: Request):
        return _sp(lambda: {"export": studio.export_jobs(pid, *_who(request), body.get("jobs"))})

    @app.get("/api/video/studio/projects/{pid}/history")
    def studio_history(pid: str, request: Request):
        return _sp(lambda: {"versions": studio.history(pid, *_who(request))})

    @app.get("/api/video/studio/projects/{pid}/history/{hid}")
    def studio_history_read(pid: str, hid: str, request: Request):
        return _sp(lambda: {"project": studio.history_read(pid, hid, *_who(request))})

    @app.post("/api/video/studio/projects/{pid}/history/{hid}/restore")
    def studio_history_get(pid: str, hid: str, request: Request):
        return _sp(lambda: {"project": studio.history_get(pid, hid, *_who(request))})

    @app.post("/api/video/studio/projects/{pid}/versions")
    def studio_versions(pid: str, body: dict, request: Request):
        return _sp(lambda: {"export": studio.export_versions(pid, *_who(request), body.get("aspects"), body.get("quality", "looks"),
                                                             body.get("range"), body.get("opts"))})

    @app.post("/api/video/studio/projects/{pid}/cancel")
    def studio_cancel(pid: str, request: Request):
        return _sp(lambda: studio.cancel(pid, *_who(request)) or {"ok": True})

    @app.post("/api/video/studio/projects/{pid}/preview")
    async def studio_preview(pid: str, request: Request):
        return await asyncio.to_thread(_sp, lambda: {"url": studio.preview(pid, *_who(request))})

    @app.get("/api/video/studio/media")
    def studio_media(request: Request):
        return {"media": studio.media_for(*_who(request))}

    @app.get("/api/video/studio/encoders")
    async def studio_encoders(request: Request):
        from . import studio_render as R, studio_set
        uid = _who(request)[0]
        return {"encoders": await asyncio.to_thread(lambda: studio_set.allowed(uid, R.encoders()))}

    @app.get("/api/video/studio/prefs")
    def studio_prefs(request: Request):
        from . import studio_set
        return {"prefs": studio_set.prefs(_who(request)[0])}

    @app.post("/api/video/studio/prefs")
    def studio_prefs_save(body: dict, request: Request):
        from . import studio_set
        return _sp(lambda: {"prefs": studio_set.save_prefs(*_who(request), body.get("prefs") or {})})

    @app.get("/api/video/studio/system")
    async def studio_system(request: Request):
        """Memory, graphics cards and encoders of this PC, for the Preferences window."""
        from . import studio_set
        who = _who(request)
        return await asyncio.to_thread(_sp, lambda: studio_set.system(*who))

    @app.post("/api/video/studio/folders")
    def studio_folders(body: dict, request: Request):
        """Folder names on this PC, for the owner's folder picker."""
        from . import studio_set
        if not _who(request)[1]:
            raise HTTPException(403, "Only the owner of this PC can choose folders.")
        path = str(body.get("path") or "")
        return _sp(lambda: studio_set.new_folder(path, body["make"]) if body.get("make") else studio_set.folders(path, bool(body.get("files"))))

    @app.post("/api/video/studio/vst")
    async def studio_vst(body: dict, request: Request):
        from . import studio_set
        if not _who(request)[1]:
            raise HTTPException(403, "Only the owner of this PC can do this.")
        return await asyncio.to_thread(_sp, lambda: {"plugins": studio_set.plugins(body.get("dirs") or [])})

    @app.post("/api/video/studio/diagnostics")
    async def studio_diagnostics(request: Request):
        from . import studio_set
        who = _who(request)
        return await asyncio.to_thread(_sp, lambda: studio_set.desktop_log(*who))

    @app.post("/api/video/studio/projects/{pid}/sync")
    def studio_sync(pid: str, body: dict, request: Request):
        from . import studio_set
        return _sp(lambda: studio_set.sync(pid, *_who(request), bool(body.get("pull"))))

    @app.get("/api/video/studio/projects/{pid}/rq")
    def studio_rq(pid: str, request: Request):
        from . import studio_render as R
        return _sp(lambda: {"queue": R.queue(pid, *_who(request)), "busy": R.busy(pid), "now": time.time()})

    @app.post("/api/video/studio/projects/{pid}/rq/{what}")
    def studio_rq_do(pid: str, what: str, body: dict, request: Request):
        """The saved render queue: add, edit, remove, order, start, stop, reveal."""
        from . import studio_render as R
        who = _who(request)
        ids = [str(x) for x in body.get("ids") or []] if isinstance(body.get("ids"), list) else []
        job = str(body.get("id") or "")
        do = {"add": lambda: R.add(pid, *who, body.get("jobs")), "edit": lambda: R.edit(pid, *who, job, body.get("job") or {}),
              "remove": lambda: R.remove(pid, *who, ids), "order": lambda: R.order(pid, *who, ids),
              "start": lambda: R.start(pid, *who, ids or None), "stop": lambda: R.stop(pid, *who), "reveal": lambda: R.reveal(pid, *who, job)}.get(what)

        def go():
            if not do:
                raise studio.Problem("Unknown action.")
            do()
            return {"queue": R.queue(pid, *who), "busy": R.busy(pid), "now": time.time()}
        return _sp(go)

    @app.post("/api/video/studio/projects/{pid}/reveal")
    def studio_reveal(pid: str, request: Request):
        return _sp(lambda: studio.reveal(pid, *_who(request)) or {"ok": True})

    @app.post("/api/video/studio/media")
    async def studio_add(body: dict, request: Request):
        uid, admin = _who(request)

        def add():
            if body.get("job"):
                j = video.get(body["job"])
                if not j:
                    raise studio.Problem("That edit was not found.")
                return {"media": studio.add_media(j["output"] if body.get("which") != "source" else j["input"], uid)}
            if not admin:  # a path names a file on the owner's PC: only admins may pick those; customers upload
                raise studio.Problem("Upload the file to add it.")
            if body.get("file"):  # chosen in Media storage: the file stays where it is
                f = Path(str(body["file"]))
                if not f.is_absolute():
                    raise studio.Problem("Media not found.")
                return {"media": studio.add_media(f, uid)}
            return {"media": studio.add_media(video.find_video(str(body.get("path", ""))), uid)}
        return await asyncio.to_thread(_sp, add)

    @app.post("/api/video/studio/derive")
    async def studio_derive(body: dict, request: Request):
        """Reverse, stabilise or grab a still frame: a new media item."""
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"media": studio.derive(
            str(body.get("media", "")), str(body.get("op", "")), float(body.get("at") or 0), uid, admin, float(body.get("to") or 0))})

    @app.get("/api/video/studio/cutout")
    async def studio_cutout_status():
        """Is the on-device background-removal model downloaded?"""
        from . import cutout
        return await asyncio.to_thread(cutout.status)

    @app.post("/api/video/studio/cutout/install")
    async def studio_cutout_install(request: Request):
        """Download the background-removal model (pinned, SHA-256 checked). Admins only."""
        from . import cutout
        try:
            need_admin(request)
            return await asyncio.to_thread(cutout.start_install)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/video/studio/tools")
    async def studio_tools_status():
        """AI tools on this PC: which models are downloaded, and the voices for text to speech."""
        from . import studio_tools
        return {**await asyncio.to_thread(studio_tools.status),
                "voices": [{"id": k, "name": v[0]} for k, v in studio_tools.VOICES.items()]}

    @app.post("/api/video/studio/tools/{name}/install")
    async def studio_tools_install(name: str, request: Request):
        """Download one AI tool's model (pinned address, SHA-256 checked). Admins only."""
        from . import studio_tools
        try:
            need_admin(request)
            return await asyncio.to_thread(_sp, lambda: studio_tools.install(name))
        except Exception as e:
            return wsfail(e)

    @app.post("/api/video/studio/tools/separate")
    async def studio_tools_separate(body: dict, request: Request):
        """Voice only and music only, as two new sound items."""
        from . import studio_tools
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"media": studio_tools.separate(str(body.get("media", "")), uid, admin)})

    @app.post("/api/video/studio/tools/upscale")
    async def studio_tools_upscale(body: dict, request: Request):
        """A sharper copy twice as big."""
        from . import studio_tools
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"media": studio_tools.upscale(str(body.get("media", "")), uid, admin)})

    @app.get("/api/video/studio/tools/still/{mid}")
    async def studio_tools_still(mid: str, request: Request, t: float = 0):
        """One frame of a clip to paint on for AI remove."""
        from . import studio_tools
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: FileResponse(studio_tools.still(mid, t, uid, admin), media_type="image/jpeg"))

    @app.post("/api/video/studio/tools/remove")
    async def studio_tools_remove(body: dict, request: Request):
        """A copy with the painted-over area filled in from around it (body.mask: a PNG data URL, white or opaque = remove)."""
        import base64
        from . import studio_tools
        uid, admin = _who(request)
        raw = str(body.get("mask") or "")
        if len(raw) > 12_000_000:
            return fail(Problem("The painted area is too big."))
        try:
            png = base64.b64decode(raw.split(",", 1)[-1], validate=False)
        except ValueError:
            return fail(Problem("Paint over what to remove first."))
        return await asyncio.to_thread(_sp, lambda: {"media": studio_tools.remove(
            str(body.get("media", "")), png, float(body.get("a") or 0), float(body.get("b") or 0), uid, admin)})

    @app.post("/api/video/studio/tools/expand")
    async def studio_tools_expand(body: dict, request: Request):
        """A copy in a new shape with the new space made up by AI around the original."""
        from . import studio_tools
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"media": studio_tools.expand(
            str(body.get("media", "")), str(body.get("shape", "")), str(body.get("prompt", "")), float(body.get("t") or 0), uid, admin)})

    @app.post("/api/video/studio/tools/video")
    async def studio_tools_video(body: dict, request: Request):
        """Start making a short video from text on this PC (a few minutes); GET the same address for progress."""
        from . import studio_tools
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"job": studio_tools.make_video(
            str(body.get("prompt", "")), str(body.get("shape", "")), int(body.get("seconds") or 3), uid, admin)})

    @app.get("/api/video/studio/tools/video")
    async def studio_tools_video_job(request: Request):
        from . import studio_tools
        uid, _ = _who(request)
        return {"job": studio_tools.video_job(uid)}

    @app.post("/api/video/studio/projects/{pid}/compound")
    async def studio_compound(pid: str, body: dict, request: Request):
        """Clips next to each other rendered into one video (compound clip)."""
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"media": studio.compound(pid, list(body.get("ids") or []), uid, admin, str(body.get("inside") or ""))})

    @app.post("/api/video/studio/projects/{pid}/bounce")
    async def studio_bounce(pid: str, body: dict, request: Request):
        """The mixed sound, or one track of it, as a new sound file for the timeline."""
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"media": studio.bounce(pid, str(body.get("trk") or "main"), body.get("range"), uid, admin)})

    @app.post("/api/video/studio/track")
    async def studio_track(body: dict, request: Request):
        """Follow an object or a face through a video (motion tracking)."""
        uid, admin = _who(request)
        box = body.get("box")
        try:
            box = [min(1.0, max(0.0, float(v))) for v in box] if isinstance(box, list) and len(box) == 4 else None
        except (TypeError, ValueError):
            box = None
        return await asyncio.to_thread(_sp, lambda: studio.track(str(body.get("media") or ""), float(body.get("from") or 0),
                                                                  float(body.get("to") or 0), box, bool(body.get("face")), uid, admin))

    @app.post("/api/video/studio/multicam")
    async def studio_multicam(body: dict, request: Request):
        """Angles of one scene lined up by their sound (multicam)."""
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: studio.multicam(list(body.get("media") or []), uid, admin, body.get("sound") is True))

    @app.get("/api/video/studio/projects/{pid}/speech")
    async def studio_speech(pid: str, request: Request):
        """Where sound other than ducked music plays (for the editor's live auto ducking)."""
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"regions": studio.speech_regions(studio.get(pid, uid, admin))})

    @app.post("/api/video/studio/projects/{pid}/nest")
    async def studio_nest(pid: str, body: dict, request: Request):
        """Another project rendered into one clip for this project (a nested sequence)."""
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: studio.nest(pid, str(body.get("source") or ""), uid, admin))

    @app.post("/api/video/studio/tools/speak")
    async def studio_tools_speak(body: dict, request: Request):
        """Text read aloud on this PC (or in a voice copied from a clip): a new sound item."""
        from . import studio_tools
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"media": studio_tools.speak(
            str(body.get("text", "")), str(body.get("voice", "auto")), str(body.get("ref", "")), float(body.get("speed") or 1), uid, admin)})

    @app.post("/api/video/studio/tools/dub")
    async def studio_tools_dub(body: dict, request: Request):
        """The captions spoken in another language, at the same moments: a new sound item."""
        from . import studio_tools
        uid, admin = _who(request)
        lines = [x for x in (body.get("lines") or []) if isinstance(x, dict)]
        return await asyncio.to_thread(_sp, lambda: studio_tools.dub(asst, lines, str(body.get("target") or ""), str(body.get("name") or ""),
                                                                     bool(body.get("man")), uid, admin, body.get("ready") is True))

    @app.post("/api/video/studio/upload")
    async def studio_upload(request: Request):
        from urllib.parse import unquote
        name = Path(unquote(request.headers.get("x-filename", "file"))).name
        from . import studio_media
        if Path(name).suffix.lower() not in studio.VIDEO_EXT | studio.AUDIO_EXT | studio.IMAGE_EXT | studio_media.PHOTO_EXT:
            return fail(Problem("Choose a video, audio or picture file."))
        safe = re.sub(r'[^\w.\- ]', '_', name)
        dest = upload_dir(request) / f"{int(time.time())}-{safe}"
        size = 0
        with open(dest, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > 4 * 1024 ** 3:
                    f.close()
                    dest.unlink(missing_ok=True)
                    return fail(Problem("The file is larger than 4 GB."))
                f.write(chunk)
        uid, _ = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"media": studio.add_media(dest, uid)})

    @app.post("/api/video/studio/smart/{what}")
    async def studio_smart_do(what: str, body: dict, request: Request):
        """A rough cut from a script, multicam cuts that follow the speaker, face points, and a 3D camera solve."""
        from . import studio_smart as Q
        uid, admin = _who(request)
        num = lambda k, d=0.0: studio._num(body.get(k), -1e6, 1e6, d)  # noqa: E731
        mid = str(body.get("media") or "")

        def go():
            if what == "script":
                return {"job": Q.script(list(body.get("files") or []), str(body.get("text") or ""), str(body.get("lang") or "auto"), uid, admin)}
            if what == "switch":
                return Q.switch(list(body.get("angles") or []), num("start"), num("end"), num("least", 2), body.get("wide"), num("every"), uid, admin)
            if what == "face":
                return Q.face(mid, num("t0"), num("t1"), uid, admin)
            if what == "camera":
                return Q.camera(mid, num("t0"), num("t1"), uid, admin)
            raise Problem("Unknown tool.")
        return await asyncio.to_thread(_sp, go)

    @app.post("/api/video/studio/frames")
    async def studio_frames(request: Request, fps: float = 30):
        """PNG pictures one after another (a drawn animation) saved as a see-through video in Media."""
        from urllib.parse import unquote
        from . import studio_smart
        uid, _ = _who(request)
        name, parts, size = unquote(request.headers.get("x-filename", "Animation")), [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > 1024 ** 3:
                return fail(Problem("This animation is too large."))
            parts.append(chunk)
        return await asyncio.to_thread(_sp, lambda: {"media": studio_smart.frames(b"".join(parts), fps, name, uid)})

    @app.get("/api/video/studio/library")
    def studio_library(request: Request):
        from . import studio_media
        return _sp(lambda: studio_media.library(_who(request)[0]))

    @app.post("/api/video/studio/library")
    async def studio_library_change(body: dict, request: Request):
        from . import studio_media
        uid, _ = _who(request)
        return await asyncio.to_thread(_sp, lambda: (studio_media.change(uid, body), {"ok": True})[1])

    @app.get("/api/video/studio/library/said")
    async def studio_library_said(request: Request, q: str = ""):
        from . import studio_media
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"found": studio_media.said(uid, admin, q)})

    @app.get("/api/video/studio/library/job")
    def studio_library_job(request: Request):
        from . import studio_media
        return {"job": studio_media.job(_who(request)[0])}

    @app.post("/api/video/studio/prod/{what}")
    async def studio_prod_do(what: str, body: dict, request: Request):
        """The Production menu: scans, plates, copies, the archive, sync tones, the project password, other programs."""
        from . import studio_prod
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: studio_prod.do(what, body, uid, admin))

    @app.post("/api/video/studio/kit/{what}")
    async def studio_kit_do(what: str, body: dict, request: Request):
        """The creator tools: stock, fonts, repairs, small files, watch folders, packs, live input, the phone view and the recording room."""
        from . import studio_kit
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: studio_kit.do(what, body, uid, admin, bool(getattr(request.state, "local", False)), asst))

    @app.get("/api/video/studio/kit/font/{fid}")
    def studio_kit_font(fid: str, request: Request):
        from . import studio_kit
        f = studio_kit.font_file(fid, _who(request)[0])
        if not f:
            raise HTTPException(404, "Not found.")
        return FileResponse(f, headers={"Cache-Control": "private, max-age=86400"})

    @app.post("/api/video/studio/library/{what}")
    async def studio_library_do(what: str, body: dict, request: Request):
        """Long or heavy work on files: copy a card, gather a project's files, find cuts, look, details, attributes."""
        from . import studio_media as M
        uid, admin = _who(request)
        mid = str(body.get("media") or "")

        def go():
            if what == "stop":
                M.stop(uid)
                return {"ok": True}
            if what == "clone":
                return {"job": M.clone(str(body.get("from") or ""), str(body.get("to") or ""), uid, admin, bool(body.get("add")), str(body.get("sum") or "md5"))}
            if what == "find":
                return M.find(str(body.get("folder") or ""), uid, admin)
            if what == "watch":
                return M.watch(str(body.get("folder") or ""), studio._num(body.get("after"), 0, 1e11, 0), uid, admin)
            if what == "manage":
                return {"job": M.manage(str(body.get("project") or ""), str(body.get("how") or ""), studio._num(body.get("handle"), 0, 30, 1), uid, admin)}
            if what == "cuts":
                return {"cuts": M.cuts(mid, uid, admin, studio._num(body.get("level"), 0.05, 0.9, 0.3))}
            if what == "look":
                return {"meta": M.look_at(asst, mid, uid, admin)}
            if what == "details":
                return {"details": M.details(mid, uid, admin)}
            if what == "attributes":
                return {"media": M.attributes(mid, body, uid, admin)}
            raise studio.Problem("Unknown action.")
        return await asyncio.to_thread(_sp, go)

    @app.get("/api/video/studio/media/{mid}/file")
    def studio_media_file(mid: str, request: Request):
        return _sp(lambda: FileResponse(studio.media_path(own_media(request, mid))))

    @app.get("/api/video/studio/media/{mid}/proxy")
    def studio_media_proxy(mid: str, request: Request):
        """The small editing copy of a big video (the original while there is none)."""
        own_media(request, mid)
        f = studio.proxy_file(mid)
        return _sp(lambda: FileResponse(f if f.is_file() else studio.media_path(mid)))

    @app.post("/api/video/studio/media/{mid}/proxy")
    def studio_media_make_proxy(mid: str, request: Request):
        """Make the small editing copy of a video now."""
        q = request.query_params
        return _sp(lambda: {"proxy": studio.make_proxy(own_media(request, mid), q.get("fmt", "720"), q.get("again") == "1")})

    @app.post("/api/video/studio/media/{mid}/words")
    def studio_media_words(mid: str, body: dict, request: Request):
        """Finds the spoken words of a clip in the background, so its subtitles come at once later."""
        own_media(request, mid)
        from . import studio_ai
        return _sp(lambda: studio_ai.listen(mid, str(body.get("lang") or "auto"), str(body.get("engine") or "auto")))

    @app.get("/api/video/studio/media/{mid}/keyed")
    async def studio_keyed(mid: str, request: Request, color: str = "#00ff00", strength: float = 0.15):
        """The overlay with its background colour removed, for the live preview (the export makes the same file)."""
        own_media(request, mid)
        def go():
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                raise Problem("Pick a colour like #00ff00.")
            it = studio.media().get(mid) or {}
            if it.get("kind") not in ("image", "video"):
                raise Problem("Media not found.")
            out = studio._keyed(studio.media_path(mid), mid, color, max(0.02, min(0.6, strength)), it["kind"])
            return FileResponse(out, media_type="image/png" if it["kind"] == "image" else "video/webm")
        return await asyncio.to_thread(_sp, go)

    @app.get("/api/video/studio/media/{mid}/clean")
    async def studio_clean(mid: str, request: Request):
        own_media(request, mid)
        from . import studio_ai
        return await asyncio.to_thread(_sp, lambda: FileResponse(studio_ai.clean(mid)))

    @app.get("/api/video/studio/media/{mid}/voice")
    async def studio_voice(mid: str, request: Request, fx: str = "", ch: str = "", loud: int = 0, clean: int = 0, lut: str = "", lamt: float = 1,
                           eq: str = "", comp: float = 0, rev: float = 0, echo: float = 0, lim: int = 0, vclean: int = 0):
        own_media(request, mid)
        from . import studio_ai
        uid, admin = _who(request)
        if lut and not any(x["id"] == lut for x in studio_ai.luts(uid, admin)):
            return fail(Problem("LUT not found."))
        mix = {"eq": eq.split(",")[:3] if eq else None, "comp": comp, "rev": rev, "echo": echo, "lim": bool(lim), "vclean": bool(vclean)}
        return await asyncio.to_thread(_sp, lambda: FileResponse(studio_ai.voice(mid, bool(clean), {"fx": fx, "ch": ch, "loud": bool(loud), **mix},
                                                                                 {"id": lut, "amt": lamt} if lut else None)))

    @app.get("/api/video/studio/luts")
    async def studio_luts(request: Request):
        from . import studio_ai
        uid, admin = _who(request)
        return {"luts": studio_ai.luts(uid, admin)}

    @app.post("/api/video/studio/luts")
    async def studio_lut_add(request: Request):
        from urllib.parse import unquote
        from . import studio_ai
        name = Path(unquote(request.headers.get("x-filename", "lut.cube"))).name
        if Path(name).suffix.lower() != ".cube":
            return fail(Problem("Choose a .cube LUT file."))
        data = await request.body()
        uid, _ = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"lut": studio_ai.add_lut(name, data, uid)})

    @app.get("/api/video/studio/luts/{lid}/cube")
    async def studio_lut_file(lid: str, request: Request):
        from . import studio_ai
        uid, admin = _who(request)
        if not any(x["id"] == lid for x in studio_ai.luts(uid, admin)):
            return fail(Problem("LUT not found."), 404)
        return FileResponse(studio_ai.LUTS / f"{lid}.cube", media_type="text/plain")

    @app.delete("/api/video/studio/luts/{lid}")
    async def studio_lut_del(lid: str, request: Request):
        from . import studio_ai
        uid, admin = _who(request)
        return await asyncio.to_thread(_sp, lambda: (studio_ai.delete_lut(lid, uid, admin), {"ok": True})[1])

    @app.get("/api/video/studio/shelf/{kind}")
    async def studio_shelf_list(kind: str, request: Request):
        from . import studio_shelf
        uid, _ = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"items": studio_shelf.items(kind, uid)})

    @app.post("/api/video/studio/shelf/{kind}")
    async def studio_shelf_add(kind: str, request: Request):
        """Keeps a 3D model or a still for this account."""
        from urllib.parse import unquote
        from . import studio_shelf
        uid, _ = _who(request)
        name = Path(unquote(request.headers.get("x-filename", ""))).name
        if int(request.headers.get("content-length") or 0) > 80 * 1024 ** 2:
            return fail(Problem("The file is larger than 80 MB."))
        data = await request.body()
        return await asyncio.to_thread(_sp, lambda: {"item": studio_shelf.add(kind, name, data, uid)})

    @app.get("/api/video/studio/shelf/{kind}/{iid}")
    async def studio_shelf_file(kind: str, iid: str, request: Request):
        from . import studio_shelf
        uid, _ = _who(request)
        f = studio_shelf.path(kind, iid, uid)
        return FileResponse(f, media_type="application/json" if kind == "still" else "application/octet-stream") if f else fail(Problem("Not found."), 404)

    @app.post("/api/video/studio/shelf/{kind}/{iid}")
    async def studio_shelf_change(kind: str, iid: str, body: dict, request: Request):
        from . import studio_shelf
        uid, _ = _who(request)
        return await asyncio.to_thread(_sp, lambda: {"item": studio_shelf.change(kind, iid, uid, body)})

    @app.delete("/api/video/studio/shelf/{kind}/{iid}")
    async def studio_shelf_del(kind: str, iid: str, request: Request):
        from . import studio_shelf
        uid, _ = _who(request)
        return await asyncio.to_thread(_sp, lambda: (studio_shelf.remove(kind, iid, uid), {"ok": True})[1])

    @app.post("/api/video/studio/track_shape")
    async def studio_track_shape(body: dict, request: Request):
        """Follow a window through a clip: place, size and turn."""
        from . import studio_track
        uid, admin = _who(request)
        try:
            box = [float(v) for v in body.get("box") or []]
            t0, t1 = float(body.get("t0") or 0), float(body.get("t1") or 0)
        except (TypeError, ValueError):
            return fail(Problem("Choose what to follow first."))
        return await asyncio.to_thread(_sp, lambda: studio_track.shape(str(body.get("media") or ""), t0, t1, box, uid, admin))

    @app.get("/api/video/studio/packs")
    async def studio_packs(request: Request):
        from . import asset_packs
        _who(request)
        return {"packs": asset_packs.catalog()}

    @app.post("/api/video/studio/packs/{pid}")
    async def studio_pack_install(pid: str, request: Request):
        from . import asset_packs
        _who(request)
        return await asyncio.to_thread(_sp, lambda: {"pack": asset_packs.install(pid)})

    @app.delete("/api/video/studio/packs/{pid}")
    async def studio_pack_remove(pid: str, request: Request):
        from . import asset_packs
        _, admin = _who(request)
        if not admin:
            return fail(Problem("Only the PC owner can remove a pack."))
        return await asyncio.to_thread(_sp, lambda: {"pack": asset_packs.remove(pid)})

    @app.get("/api/video/studio/packs/{pid}/file/{name}")
    async def studio_pack_file(pid: str, name: str, request: Request):
        from . import asset_packs
        _who(request)
        f = asset_packs.item_path(pid, name)
        if not f:
            raise HTTPException(404, "Not found.")
        return FileResponse(f)

    @app.post("/api/video/studio/packs/{pid}/use")
    async def studio_pack_use(pid: str, request: Request):
        from . import asset_packs
        uid, _ = _who(request)
        body = await request.json()
        return await asyncio.to_thread(_sp, lambda: (lambda m: {"media": m})(asset_packs.use(pid, str(body.get("file", "")), uid)))

    @app.post("/api/video/studio/projects/{pid}/ai")
    async def studio_ai_start(pid: str, request: Request):
        from . import studio_ai
        uid, admin = _who(request)
        body = await request.json()
        return await asyncio.to_thread(_sp, lambda: {"ai": studio_ai.start(pid, uid, admin, body)})

    @app.post("/api/video/studio/match")
    async def studio_match(request: Request):
        """Colour match: the grade that makes one clip look like another (worked out on this PC)."""
        from . import studio_fix
        uid, admin = _who(request)
        b = await request.json()
        f = lambda k: float(b.get(k) or 0)  # noqa: E731
        return await asyncio.to_thread(_sp, lambda: {"adjust": studio_fix.match(str(b.get("media", "")), f("in"), f("out"), str(b.get("ref", "")),
                                                                                 f("ref_in"), f("ref_out"), b.get("ref_adjust") if isinstance(b.get("ref_adjust"), dict) else {}, uid, admin)})

    @app.post("/api/video/studio/translate-lines")
    async def studio_translate_lines(request: Request):
        from . import studio_ai
        _who(request)
        body = await request.json()
        return await asyncio.to_thread(_sp, lambda: studio_ai.translate_lines(asst, body.get("lines") or [], str(body.get("target") or ""), str(body.get("name") or "")))

    @app.get("/api/video/studio/projects/{pid}/ai")
    async def studio_ai_state(pid: str, request: Request):
        from . import studio_ai
        uid, admin = _who(request)
        return _sp(lambda: {"ai": studio_ai.state(pid, uid, admin)})

    @app.get("/api/video/studio/media/{mid}/thumb")
    async def studio_thumb(mid: str, request: Request):
        own_media(request, mid)
        return await asyncio.to_thread(_sp, lambda: FileResponse(studio.thumb(mid), media_type="image/jpeg"))

    @app.post("/api/video/upload")
    async def video_upload(request: Request):
        from urllib.parse import unquote
        name = Path(unquote(request.headers.get("x-filename", "video.mp4"))).name
        if Path(name).suffix.lower() not in video.VIDEO_EXT:
            return fail(Problem("Please choose a video file (mp4, mov, mkv, webm…)."))
        safe = re.sub(r'[^\w.\- ]', '_', name)
        dest = upload_dir(request) / f"{int(time.time())}-{safe}"
        size = 0
        with open(dest, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > 4 * 1024 ** 3:
                    f.close()
                    dest.unlink(missing_ok=True)
                    return fail(Problem("The video is larger than 4 GB."))
                f.write(chunk)
        return {"path": str(dest)}

    @app.delete("/api/video/{jid}")
    def video_delete(jid: str):
        if not video.get(jid):
            return fail(Problem("No such video edit."), 404)
        try:
            return {"ok": video.delete(jid)}
        except Exception as e:
            return fail(Problem(wsp.safe_error(e)))

    @app.post("/api/video/{jid}/cancel")
    def video_cancel(jid: str):
        if not video.get(jid):
            return fail(Problem("No such video edit."), 404)
        return {"ok": video.cancel(jid)}

    @app.post("/api/video/{jid}/open")
    def video_open(jid: str, request: Request):
        if request.state.user.get("role") != "admin":  # opens Explorer on the PC: never for customers
            return fail(Problem("Only the admin can open files on the PC."), 403)
        j = video.get(jid)
        if not j or not Path(j["output"]).exists():
            return fail(Problem("That file isn't ready."), 404)
        subprocess.Popen(["explorer", "/select,", j["output"]])
        return {"ok": True}

    @app.get("/api/video/{jid}/{which}")
    def video_file(jid: str, which: str):
        j = video.get(jid)
        p = Path(j["output"] if which == "file" else j["input"]) if j and which in ("file", "source") else None
        if not p or not p.is_file():
            return JSONResponse({"error": "not found"}, status_code=404)
        return FileResponse(p, media_type="video/mp4" if p.suffix.lower() in (".mp4", ".m4v") else None)

    @app.post("/api/mic")
    def mic(body: dict):
        asst.set_mic(bool(body.get("on", True)))
        # While the voice models are still loading there is no listener yet: report the saved choice.
        return {"on": asst.mic_live() if asst.ready.is_set() and asst.listener else bool(asst.cfg.get("mic_on", True))}

    @app.post("/api/listen")
    def listen():
        asst.listen_now()
        return {"ok": True}

    @app.post("/api/stop")
    def stop():
        asst.stop_speaking()
        return {"ok": True}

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
            return {"ok": True, "reply": r.message.content[:300] or "(it answered — thinking only)", "ms": int((time.time() - t) * 1000)}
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
            return {"items": tools.memories()}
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
            return {"items": items}
        finally:
            tools._WHO.reset(tok)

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
                                         "halted": safety.halted(),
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
