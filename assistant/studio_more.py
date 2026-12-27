"""The parts of the Video Studio that only an admin of this PC has: scenes made from code, AI apps that edit, and drafts for other people.

server.py lets only admins through to every address here, except two doors: /mcp (an AI app, with a key) and /review/… (somebody with a link)."""
from __future__ import annotations

import asyncio
import json
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from . import accounts, ai_tools, connect, free_media, lint, mcp, review, review_share, scene_link, scenes, studio, studio_media, work

ADMIN_ONLY = ("/api/video/scenes", "/api/video/review", "/api/video/watch", "/api/video/eye", "/api/video/ai")


class Hub:
    """What happens here is told to the admins, never to the other accounts."""

    def __init__(self, hub):
        self.hub = hub

    @property
    def clients(self) -> set:
        return self.hub.admins

    def emit(self, kind: str, /, **data) -> None:
        self.hub.emit(kind, to="admin", **data)


class Side:
    """What the AI tools need of the running app."""

    def __init__(self, asst, hub, port: int):
        self.assistant, self.hub, self.port, self.cfg = asst, Hub(hub), port, connect.settings()


class Tries:
    """Slows down guessing: at most `most` wrong answers from one address in `window` seconds."""

    def __init__(self, most: int = 10, window: float = 900):
        self.most, self.window, self.at = most, window, {}

    def full(self, ip: str) -> bool:
        now = time.time()
        self.at = {k: [t for t in v if now - t < self.window] for k, v in self.at.items() if v and now - v[-1] < self.window}
        return len(self.at.get(ip, [])) >= self.most

    def wrong(self, ip: str) -> None:
        self.at.setdefault(ip, []).append(time.time())


class HearOut:
    """Takes in the rest of a request before it is answered, and drops it. A door that shuts while somebody still sends takes the answer
    with it: the sender sees a broken connection instead of "That is too long." Not without end: a few megabytes and a few seconds."""
    MOST, SECONDS = 5_000_000, 10

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith(("/review/", "/mcp")):  # the doors for people and programs that are not signed in
            return await self.app(scope, receive, send)
        head = dict(scope["headers"])
        size, all_in = head.get(b"content-length", b"0"), not head.get(b"transfer-encoding")
        all_in = all_in and (not size.isdigit() or int(size) == 0)
        too_much = size.isdigit() and int(size) > self.MOST

        async def take():
            nonlocal all_in
            m = await receive()
            if m["type"] != "http.request" or not m.get("more_body"):
                all_in = True
            return m

        async def answer(m):
            if m["type"] == "http.response.start" and not all_in and not too_much:
                got, end = 0, time.monotonic() + self.SECONDS
                while not all_in and got < self.MOST and time.monotonic() < end:
                    try:
                        got += len((await asyncio.wait_for(take(), 1)).get("body") or b"")
                    except asyncio.TimeoutError:
                        pass
            await send(m)
        await self.app(scope, take, answer)


def own_page(headers) -> bool:
    """Not sent by some other website that happens to be open in the browser."""
    if headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return False
    origin = headers.get("origin")
    return not origin or origin.split("://", 1)[-1].rstrip("/") == (headers.get("host") or "?")


def attach(app: FastAPI, asst, hub, port: int, tls_port: int, from_here, lan_ips, wsfail) -> None:
    me = Side(asst, hub, port)

    @app.middleware("http")
    async def small(request: Request, call_next):
        """Somebody with a review link is not signed in, so what they send has to be small."""
        size = request.headers.get("content-length") or ("0" if "transfer-encoding" not in request.headers else "x")
        if request.url.path.startswith("/review/") and (not size.isdigit() or int(size) > 100_000):
            return JSONResponse({"error": "That is too long."}, status_code=413)
        return await call_next(request)

    app.add_middleware(HearOut)

    # ── AI apps ──────────────────────────────────────────────────────────────
    mcp.attach(app, me, Tries(), from_here)

    def here(request: Request) -> None:
        if not request.state.local:
            raise PermissionError("AI apps are connected on the PC that runs FULATO.")

    @app.get("/api/video/ai/state")
    def ai_state():
        """What an open editor has to know: is an AI app at work, and are they allowed to."""
        return {"paused": connect.resting(), "stopped": connect.safety.halted(), "work": work.state()}

    @app.get("/api/video/ai/connect")
    async def connect_state(request: Request):
        try:
            here(request)
            return await asyncio.to_thread(connect.state, me)
        except Exception as e:
            return wsfail(e)

    @app.post("/api/video/ai/connect/{what}")
    async def connect_do(what: str, body: dict, request: Request):
        try:
            here(request)
            extra = await asyncio.to_thread(connect.do, me, what, body, request.state.user["id"])
            if what in ("pause", "block"):
                me.hub.emit("ai_access", paused=connect.resting())
            return {**await asyncio.to_thread(connect.state, me), **(extra or {})}
        except Exception as e:
            return wsfail(e)

    @app.post("/api/video/ai/pause")
    def pause(body: dict):
        """Stop (or let go on) every connected AI app. Works from the owner's phone too: stopping must always be easy."""
        connect.pause(bool(body.get("on")))
        if body.get("on"):
            work.free()
            for pid in list(ai_tools.EXPORTS):  # an export an AI app started stops too
                studio.cancel(pid, *ai_tools.me())
        me.hub.emit("ai_access", paused=connect.resting())
        return {"paused": connect.resting()}

    # ── the finished video, on a page of its own ─────────────────────────────

    def finished(pid: str, request: Request):
        u = request.state.user
        pr = studio.get(pid, u["id"], u["role"] == "admin") if pid.isalnum() else None
        f = ai_tools.result(pid)
        if not pr or not f:
            raise ValueError("This project has no finished video yet.")
        return pr, f

    @app.get("/api/video/watch/{pid}")
    def watch(pid: str, request: Request):
        try:
            pr, f = finished(pid, request)
            return {"name": pr["name"], "file": f.name, "at": int(f.stat().st_mtime), "w": pr["w"], "h": pr["h"], "sound": f.suffix.lower() in studio.AUDIO_EXT, "credits": free_media.credits_of(pr)}
        except Exception as e:
            return wsfail(e)

    @app.get("/api/video/watch/{pid}/file")
    def watch_file(pid: str, request: Request):
        try:
            return FileResponse(finished(pid, request)[1])
        except Exception as e:
            return wsfail(e)

    # ── the person's notes for the AI, and their OK ──────────────────────────
    async def note_do(request: Request, pid: str, fn):
        def go():
            u = request.state.user
            r = fn(studio.get(pid, u["id"], u["role"] == "admin"))
            if request.method != "GET":
                me.hub.emit("studio_notes", project=pid)
            return r
        try:
            return await asyncio.to_thread(go)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/video/review/{pid}")
    async def notes(pid: str, request: Request):
        return await note_do(request, pid, lambda pr: {**review.page(pr), "ask": bool(me.cfg.get("approve"))})

    @app.post("/api/video/review/{pid}")
    async def note_new(pid: str, body: dict, request: Request):
        return await note_do(request, pid, lambda pr: review.add(pr, body))

    @app.post("/api/video/review/{pid}/approve")
    async def note_ok(pid: str, body: dict, request: Request):
        return await note_do(request, pid, lambda pr: review.approve(pr, bool(body.get("on"))))

    # ── a draft for somebody else: a file or a link (review_share.py) ────────
    @app.post("/api/video/review/{pid}/send")
    async def review_send(pid: str, body: dict, request: Request):
        """Makes the draft, as a file or behind a link. Answers with a job."""
        def go(pr):
            if studio.duration(pr) <= 0:
                raise studio.Problem("The timeline is empty.")

            def work(j):
                j["step"] = "Making the draft"
                tell = lambda p: j.update(pct=p)  # noqa: E731
                if body.get("as") == "link":
                    review_share.link(pr, float(body.get("days") or 7), tell)
                    return {"links": True}
                f = review_share.file(pr, tell=tell)
                if request.state.local:
                    studio.show_file(f)
                return {"file": str(f)}
            return {"job": studio_media._start(request.state.user["id"], "review", work)}
        return await note_do(request, pid, go)

    @app.get("/api/video/review/{pid}/links")
    async def review_links(pid: str, request: Request):
        port = me.port
        hosts = [f"http://localhost:{port}", *([f"https://{ip}:{tls_port}" for ip in lan_ips()] if asst.cfg.get("lan") else [])]
        return await note_do(request, pid, lambda pr: {"links": [{**{k: x[k] for k in ("id", "ends", "at")}, "old": x["cut"] != review._sig(pr), "urls": [f"{h}/review/{x['key']}" for h in hosts]} for x in review_share.links(pid)]})

    @app.post("/api/video/review/{pid}/links/{lid}/end")
    async def review_end(pid: str, lid: str, request: Request):
        return await note_do(request, pid, lambda pr: review_share.end(pid, lid) or {"ok": True})

    @app.post("/api/video/review/{pid}/answer")
    async def review_answer(pid: str, body: dict, request: Request):
        return await note_do(request, pid, lambda pr: {**review_share.read_answer(pr, body), **review.page(pr)})

    guests = Tries(most=20)

    async def guest(request: Request, key: str, fn):
        """Somebody with a link. The link is all they have: one draft, its notes, and nothing else of the studio."""
        ip = request.client.host if request.client else "?"
        if guests.full(ip):
            return JSONResponse({"error": "Too many tries. Wait a while."}, status_code=429)
        try:
            x = await asyncio.to_thread(review_share.by_key, key)
        except accounts.Problem as e:
            guests.wrong(ip)
            return HTMLResponse(f"<!doctype html><meta charset=utf-8><title>Review</title><body style='font:16px system-ui;background:#0d0e12;color:#e8eaf0;padding:40px'>{e}", status_code=404) if request.method == "GET" else JSONResponse({"error": str(e)}, status_code=404)
        try:
            return await asyncio.to_thread(fn, x)
        except Exception as e:
            return wsfail(e)

    @app.get("/review/{key}")
    async def review_page(key: str, request: Request):
        rule = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        return await guest(request, key, lambda x: HTMLResponse(review_share.page(x), headers={"Content-Security-Policy": rule, "Cache-Control": "no-store"}))

    @app.get("/review/{key}/film")
    async def review_film(key: str, request: Request):
        return await guest(request, key, lambda x: FileResponse(review_share.HOME / f"{x['id']}.mp4", media_type="video/mp4"))

    @app.post("/review/{key}/answer")
    async def review_say(key: str, body: dict, request: Request):
        def go(x):
            if len(json.dumps(body)) > 60_000:
                raise accounts.Problem("That is too long.")
            pr = studio.get(x["film"], *ai_tools.me())
            review_share.take(pr, body, x)
            me.hub.emit("studio_notes", project=x["film"])
            return review_share.seen(x)
        if not own_page(request.headers):
            return JSONResponse({"error": "Open the link itself."}, status_code=403)
        return await guest(request, key, go)

    @app.post("/api/video/review/{pid}/note/{nid}")
    async def note_change(pid: str, nid: str, body: dict, request: Request):
        return await note_do(request, pid, lambda pr: review.change(pr, nid, body))

    @app.post("/api/video/eye/{pid}")
    def eye(pid: str, body: dict):
        try:
            review.eye(pid, body)
            return {"ok": True}
        except Exception as e:
            return wsfail(e)

    # ── the Scenes page ──────────────────────────────────────────────────────
    async def scene_do(fn, *args):
        try:
            return await asyncio.to_thread(fn, *args)
        except Exception as e:
            return wsfail(e)

    @app.get("/api/video/scenes")
    async def scene_list():
        return await scene_do(lambda: {"scenes": [{k: m.get(k) for k in ("id", "name", "w", "h", "seconds", "see_through", "media", "updated", "by")} for m in scenes.every()][:200]})

    @app.get("/api/video/scenes/library")
    async def scene_library():
        return await scene_do(scenes.library)

    @app.get("/api/video/scenes/see/{name}")
    def scene_see(name: str):
        """The small moving preview of a ready block."""
        known = next((n for n in scenes.ready.everything() if n == name), None)
        if not known:
            raise HTTPException(404)
        return FileResponse(scenes.ready.HERE / "see" / f"{known}.webm", media_type="video/webm", headers={"Cache-Control": "private, max-age=86400"})

    @app.post("/api/video/scenes/{sid}/place")
    async def scene_place(sid: str, body: dict):
        """The person puts a motion graphic on the timeline: on a track of its own, at the playhead."""
        def go():
            m, pr = scenes.get(sid), studio.get(str(body.get("project") or ""), *ai_tools.me())
            same = abs(m["w"] / m["h"] - pr["w"] / pr["h"]) < 0.06  # another shape is shown whole, not cut off at the sides
            fit = {} if same else {"width": min(1.0, m["w"] / m["h"] * pr["h"] / pr["w"]), "x": 0.5, "y": 0.72 if body.get("low") else 0.5}
            return {"ids": ai_tools._place_scene(me, {"app": "You", "where": "This computer"}, {"scene": sid, "project": pr["id"], "start": max(0.0, float(body.get("start") or 0)), "as": "overlay", **fit})["ids"]}
        return await scene_do(go)

    @app.get("/api/video/scenes/for")
    async def scene_for(media: str = ""):
        return await scene_do(lambda: {"media": scene_link.of([x for x in media.split(",") if x][:400])})

    @app.get("/api/video/scenes/{sid}/fields")
    async def scene_fields(sid: str):
        return await scene_do(scene_link.fields, sid)

    @app.post("/api/video/scenes/{sid}/fields")
    async def scene_put(sid: str, body: dict):
        return await scene_do(lambda: scene_link.change(sid, body.get("put") or {}, body.get("was") or {}))

    @app.post("/api/video/scenes/{sid}/watch")
    async def scene_watch(sid: str):
        return await scene_do(lambda: scene_link.watch(sid, me.hub.emit))

    @app.get("/api/video/scenes/{sid}/lint")
    async def scene_lint(sid: str, quick: int = 0):
        """Mistakes in a scene, with file and line. quick: from the code alone."""
        return await scene_do(lambda: {"found": lint.scene(sid, bool(quick))})

    @app.post("/api/video/scenes/{sid}/fresh")
    async def scene_fresh(sid: str, body: dict):
        """The person changed a scene: its new picture takes the place of the old one in this project."""
        def go():
            pr = studio.get(str(body.get("project") or ""), *ai_tools.me())
            return scene_link.fresh(me, {"app": "You", "where": "This computer"}, sid, pr["id"])
        return await scene_do(go)

    @app.get("/api/video/scenes/blocks")
    async def scene_blocks(search: str = "", count: int = 40):
        return await scene_do(scenes.find, search, count)

    @app.post("/api/video/scenes")
    async def scene_new(body: dict):
        return await scene_do(lambda: scenes.write({k: body[k] for k in ("name", "blocks", "files", "see_through", "seconds", "values", "aspect") if k in body}, "You"))

    @app.get("/api/video/scenes/{sid}")
    async def scene_read(sid: str, path: str = ""):
        return await scene_do(lambda: scenes.read(sid, path) if path else scenes.for_page(sid))

    @app.post("/api/video/scenes/{sid}")
    async def scene_edit(sid: str, body: dict):
        return await scene_do(lambda: scenes.write({k: body[k] for k in ("name", "files", "values", "see_through") if k in body}, "You", sid, look=not body.get("quick")))

    @app.delete("/api/video/scenes/{sid}")
    async def scene_drop(sid: str):
        return await scene_do(scenes.remove, sid)

    @app.post("/api/video/scenes/{sid}/look")
    async def scene_look(sid: str, body: dict):
        return await scene_do(scenes.look, sid, body.get("times") or [])

    @app.post("/api/video/scenes/{sid}/render")
    async def scene_render(sid: str):
        return await scene_do(lambda: {k: v for k, v in scenes.render(sid).items() if k != "was"})
