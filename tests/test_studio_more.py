"""The studio parts that are for the owner alone (scenes, reviews, watching, AI apps), and what an AI app may do. Runs in a throw-away copy."""
import json
import shutil
import socket
import subprocess
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from tests.page import QUIET, ROOT, PageTest

OURS = ("/api/video/scenes", "/api/video/scenes/library", "/api/video/scenes/blocks", "/api/video/review/aabbccddee", "/api/video/review/aabbccddee/links", "/api/video/watch/aabbccddee", "/api/video/ai/state", "/api/video/ai/connect")
AWAY = {"X_Forwarded_For": "203.0.113.9"}


class More(PageTest):
    def ask(self, path, body=None, raw=None, method=None, session=None, **head):
        head = {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in head.items()}, **({"X-Session": session} if session else {})}
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", raw if raw is not None else None if body is None else json.dumps(body).encode(), head, method=method)
        try:
            with urllib.request.urlopen(r, timeout=60) as x:
                s, t = x.status, x.read()
        except urllib.error.HTTPError as e:
            s, t = e.code, e.read()
        return s, json.loads(t) if t[:1] in (b"{", b"[") else t

    def own(self, path, body=None, **k):
        return self.ask(path, body, session=self.session, **k)

    def key(self):
        if not getattr(type(self), "k", ""):
            s, r = self.own("/api/video/ai/connect/key", {"name": "Tests"})
            self.assertEqual(s, 200, r)
            type(self).k = r["key"]
        return self.k

    def mcp(self, method, params=None, key=None, **head):
        return self.ask("/mcp", {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}, Authorization=f"Bearer {key or self.key()}", **{"X_AI_App": "claude-code", **head})

    def tool(self, tool, **a):
        s, r = self.mcp("tools/call", {"name": tool, "arguments": a})
        self.assertEqual(s, 200, r)
        r = r["result"]
        t = r["content"][0]["text"]
        return (t if r.get("isError") else json.loads(t) if t[:1] in "{[" else t), bool(r.get("isError"))

    def new(self, name):
        t, bad = self.tool("create_project", name=name, aspect="16:9")
        self.assertFalse(bad, t)
        return t["timeline"]["id"]

    def member(self):
        """A session of a second account that is no admin; its password is a random one nobody sees."""
        if not getattr(type(self), "m", ""):
            import secrets
            pw = secrets.token_urlsafe(18) + "aA1!"
            s, r = self.own("/api/admin/users", {"first": "Mem", "last": "Ber", "email": "member@example.test", "password": pw, "role": "user"})
            self.assertEqual(s, 200, r)
            s, r = self.ask("/api/auth/login", {"email": "member@example.test", "password": pw})
            self.assertEqual(s, 200, s)
            type(self).m = r["session"]
        return self.m

    # ── who gets in ──
    def test_only_the_owner_reaches_them(self):
        for p in OURS:
            with self.subTest(p):
                self.assertEqual(self.ask(p)[0], 401)
                self.assertEqual(self.ask(p, session=self.member())[0], 403)
                self.assertEqual(self.ask(p, {}, session=self.member())[0], 403)
                self.assertNotIn(self.own(p)[0], (401, 403))
        for p in ("/api/video/ai/pause", "/api/video/eye/aabbccddee", "/api/video/scenes/x/place", "/api/video/ai/connect/key"):
            self.assertEqual((self.ask(p, {})[0], self.ask(p, {}, session=self.member())[0]), (401, 403), p)
        self.assertEqual(self.ask("/api/video/studio/projects", session=self.member())[0], 200)  # the editor itself is for everybody

    def test_ai_apps_are_connected_on_the_pc_only(self):
        self.assertIn(self.own("/api/video/ai/connect", **AWAY)[0], (401, 403))
        self.assertIn(self.own("/api/video/ai/connect/key", {"name": "x"}, **AWAY)[0], (401, 403))

    def test_the_ai_address_needs_its_key(self):
        self.assertEqual(self.mcp("tools/list")[0], 200)
        for k in ("fsk_wrong", "x"):
            self.assertEqual(self.mcp("tools/list", key=k)[0], 401)
        self.assertEqual(self.mcp("tools/list", key=self.session)[0], 401)
        self.assertEqual(self.mcp("tools/list", Origin=f"http://localhost:{self.port}")[0], 403)
        self.assertEqual(self.ask("/mcp", raw=b"{no", Authorization=f"Bearer {self.key()}")[0], 400)
        self.assertEqual(self.ask("/mcp", raw=b" " * (4 * 1024 ** 2 + 9), Authorization=f"Bearer {self.key()}")[0], 413)
        self.assertEqual(self.mcp("nope")[1]["error"]["code"], -32601)

    def test_a_key_is_shown_once_and_can_be_taken_back(self):
        r = self.own("/api/video/ai/connect/key", {"name": "My agent"})[1]
        key, row = r["key"], next(k for k in r["keys"] if k["name"] == "My agent")
        self.assertEqual(self.mcp("tools/list", key=key)[0], 200)
        self.assertNotIn(key, json.dumps(self.own("/api/video/ai/connect")[1]))
        self.assertNotIn(key, (self.dir / "data/ai/keys.json").read_text(encoding="utf-8"))
        self.own("/api/video/ai/connect/unkey", {"id": row["id"]})
        self.assertEqual(self.mcp("tools/list", key=key)[0], 401)

    # ── what an AI app may do ──
    def test_tools_are_described(self):
        for t in self.mcp("tools/list")[1]["result"]["tools"]:
            with self.subTest(t=t["name"]):
                self.assertGreater(len(t["description"]), 20)
                self.assertLessEqual(set(t["inputSchema"].get("required", [])), set(t["inputSchema"]["properties"]))
                self.assertNotIn("hyperframes", json.dumps(t).lower())

    def test_pause_and_switch_off_stop_every_change(self):
        pid = self.new("Pause")
        for what, a in (("pause", {}), ("block", {"name": "Tests"})):
            with self.subTest(what):
                self.own(f"/api/video/ai/connect/{what}", {**a, "on": True})
                try:
                    t, bad = self.tool("edit_project", project=pid, summary="x", steps=[{"op": "add_text", "text": "x", "start": 0}])
                    self.assertTrue(bad, t)
                    self.assertTrue(self.tool("create_project", name="No", aspect="16:9")[1])
                finally:
                    self.own(f"/api/video/ai/connect/{what}", {**a, "on": False})
                self.assertFalse(self.tool("get_project", project=pid)[1])

    def test_the_emergency_stop_stops_ai_apps_and_only_the_owner_ends_it(self):
        pid = self.new("Stop")
        self.assertEqual(self.own("/api/admin/halt", {"on": True})[0], 200)
        try:
            self.assertTrue(self.tool("edit_project", project=pid, summary="x", steps=[{"op": "add_text", "text": "x", "start": 0}])[1])
            self.own("/api/video/ai/connect/pause", {"on": False})  # "let the AI work again" is no way around it
            self.assertTrue(self.tool("create_project", name="No", aspect="16:9")[1])
            self.assertTrue(self.own("/api/video/ai/connect")[1]["stopped"])
        finally:
            self.own("/api/admin/halt", {"on": False})
        self.new("Yes")

    def test_an_ai_app_sees_only_the_projects_of_its_owner(self):
        s, r = self.ask("/api/video/studio/projects", {"name": "Private film", "aspect": "16:9"}, session=self.member())
        self.assertEqual(s, 200, r)
        self.assertNotIn("Private film", json.dumps(self.tool("list_projects")[0]))
        for t in ("get_project", "undo", "export_video"):
            self.assertTrue(self.tool(t, project=r["project"]["id"])[1], t)

    def test_all_steps_or_none_and_undo(self):
        pid = self.new("Undo")
        self.assertFalse(self.tool("edit_project", project=pid, summary="Title", steps=[{"op": "add_text", "text": "One", "start": 0}])[1])
        t, bad = self.tool("edit_project", project=pid, summary="Bad", steps=[{"op": "add_text", "text": "Two", "start": 3}, {"op": "set", "id": "zz", "x": 1}])
        self.assertTrue(bad and "Step 2" in t and "Nothing was changed" in t, t)
        texts = lambda: [x["text"] for x in self.tool("get_project", project=pid)[0].get("texts", [])]  # noqa: E731
        self.assertEqual(texts(), ["One"])
        self.tool("edit_project", project=pid, summary="More", steps=[{"op": "add_text", "text": "Three", "start": 3}])
        self.tool("undo", project=pid)
        self.assertEqual(texts(), ["One"])

    def test_the_bridge(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed")
        self.key()
        say = "".join(json.dumps(m) + "\n" for m in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "codex-mcp-client", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))
        run = lambda env: subprocess.run([node, str(ROOT / "assistant" / "ai_bridge.mjs")], input=say, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60, **QUIET).stdout  # noqa: E731
        home = json.loads((self.dir / "home" / "app.json").read_text(encoding="utf-8"))
        self.assertEqual(home["port"], self.port)
        shut = run({**self.env, "FULATO_HOME": str(self.dir / "none")})  # FULATO is not open: it still answers and says so
        self.assertIn("FULATO", shut)
        if Path(home["root"]) / "data" == self.dir / "data":  # the key of this throw-away copy can be read only when it is the installed one
            a = {m["id"]: m for m in map(json.loads, run(self.env).splitlines())}
            self.assertEqual(a[1]["result"]["serverInfo"]["name"], "fulato")

    def test_a_refusal_arrives_while_the_request_is_still_being_sent(self):
        """A server that answers and shuts the door too early loses its answer: the sender only sees a broken connection."""
        body = b"5000\r\n" + b"y" * 0x5000 + b"\r\n"
        for head, want in ((f"POST /review/{'x' * 32}/answer HTTP/1.1\r\nX-Forwarded-For: 203.0.113.77\r\n", 413), ("POST /mcp HTTP/1.1\r\nOrigin: https://evil.example\r\n", 403)):
            with socket.create_connection(("127.0.0.1", self.port), timeout=20) as s:
                s.sendall(f"{head}Host: 127.0.0.1:{self.port}\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n".encode())
                for _ in range(4):
                    time.sleep(0.1)
                    s.sendall(body)
                s.sendall(b"0\r\n\r\n")
                self.assertEqual(int(s.recv(4096).split(b" ")[1]), want, head)

    # ── somebody with a review link ──
    def test_a_review_link_reaches_nothing_else(self):
        self.assertEqual(self.ask("/review/" + "x" * 32, **AWAY)[0], 404)
        self.assertEqual(self.ask("/api/video/review/aabbccddee/links", **AWAY)[0], 401)
        self.assertEqual(self.ask("/review/" + "x" * 32 + "/answer", {"notes": [{"text": "y" * 200_000}]}, **AWAY)[0], 413)
        self.assertEqual(self.ask("/review/" + "x" * 32 + "/answer", raw=iter([b"{}"]), **AWAY)[0], 413)  # no length told
        self.assertEqual(self.ask("/review/" + "x" * 32 + "/answer", {}, Origin="https://evil.example")[0], 403)
        self.assertEqual([self.ask("/review/" + "y" * 32, **AWAY)[0] for _ in range(25)][-1], 429)


if __name__ == "__main__":
    unittest.main()
