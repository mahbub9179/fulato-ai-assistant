"""Account isolation: conversation events (including streamed answer pieces) reach only the account that is talking,
every account has its own private API keys, model list, memory and conversation history, and customers only see
their own video jobs. Owner = the first admin account (the PC owner); A and B are customers; X is a second admin."""
import asyncio
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from assistant import accounts, providers, tools, video, workspace
from assistant.brain import Brain
from assistant.server import Hub

OWNER = {"id": "own1", "role": "admin", "first": "Owner"}
X = {"id": "adm2", "role": "admin", "first": "Second"}
A = {"id": "memA", "role": "user", "first": "A"}
B = {"id": "memB", "role": "user", "first": "B"}
USERS = [OWNER, X, A, B]


class as_user:
    def __init__(self, u, remote=False):
        self.u, self.remote = u, remote

    def __enter__(self):
        self.tok = tools.set_who(self.u, self.remote) if self.u else tools._WHO.set(None)

    def __exit__(self, *a):
        tools._WHO.reset(self.tok)


class FakeSock:
    def __init__(self, name):
        self.name, self.got, self.closed = name, [], None

    async def send_text(self, t):
        self.got.append(json.loads(t))

    async def close(self, code=1000):
        self.closed = code


def _users_patch():
    return mock.patch.object(accounts, "users", return_value=USERS)


class Routing(unittest.TestCase):
    """The live channel: what each signed-in screen receives."""

    def setUp(self):
        self.p = _users_patch()
        self.p.start()
        self.loop = asyncio.new_event_loop()
        self.th = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.th.start()
        self.hub = Hub("T")
        self.hub.loop = self.loop
        self.s = {}
        for u in USERS:
            ws = FakeSock(u["id"])
            self.hub.clients.add(ws)
            self.hub.online[ws] = u["id"]
            self.hub.sessions[ws] = "sess-" + u["id"]
            if u["role"] == "admin":
                self.hub.admins.add(ws)
            self.s[u["id"]] = ws

    def tearDown(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.th.join(2)
        self.p.stop()

    def flush(self):
        asyncio.run_coroutine_threadsafe(asyncio.sleep(0.05), self.loop).result(2)

    def kinds(self, uid):
        return [(e["type"], e.get("text", e.get("state"))) for e in self.s[uid].got]

    def test_streamed_answer_of_the_owner_reaches_only_the_owner(self):
        with as_user(None):  # the PC itself (voice, desktop app): the owner
            for k, kw in (("user", {"text": "owner secret"}), ("state", {"state": "thinking"}),
                          ("partial", {"text": "owner answer part"}), ("reply", {"text": "owner answer"})):
                self.hub.emit(k, **kw)
        self.flush()
        self.assertEqual(len(self.s["own1"].got), 4)
        for other in ("adm2", "memA", "memB"):
            self.assertEqual(self.s[other].got, [], other)

    def test_each_customer_gets_only_its_own_conversation(self):
        for u in (A, B, X):
            with as_user(u, remote=True):
                self.hub.emit("user", text=f"q {u['id']}")
                self.hub.emit("partial", text=f"part {u['id']}")
                self.hub.emit("reply", text=f"a {u['id']}")
        self.flush()
        for u in (A, B, X):
            texts = {e.get("text") for e in self.s[u["id"]].got}
            self.assertEqual(texts, {f"q {u['id']}", f"part {u['id']}", f"a {u['id']}"}, u["id"])
        self.assertEqual(self.s["own1"].got, [])  # admins do not see each other's or customers' chats either

    def test_history_on_reconnect_is_per_account(self):
        with as_user(None):
            self.hub.emit("reply", text="owner answer")
        with as_user(A, True):
            self.hub.emit("reply", text="A answer")
        self.assertEqual([e["text"] for e in self.hub.recent_for(A)], ["A answer"])
        self.assertEqual(self.hub.recent_for(B), [])
        self.assertEqual([e["text"] for e in self.hub.recent_for(OWNER)], ["owner answer"])

    def test_simultaneous_threads_never_mix(self):
        def talk(u):
            with as_user(u, True):
                for i in range(30):
                    self.hub.emit("partial", text=f"{u['id']}-{i}")
        ts = [threading.Thread(target=talk, args=(u,)) for u in (A, B, X)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.flush()
        for u in (A, B, X):
            got = [e["text"] for e in self.s[u["id"]].got]
            self.assertEqual(len(got), 30)
            self.assertTrue(all(t.startswith(u["id"] + "-") for t in got), u["id"])

    def test_sign_out_closes_that_screen_only(self):
        self.hub.drop(session="sess-own1")
        self.flush()
        self.assertEqual(self.s["own1"].closed, 4403)
        self.assertNotIn(self.s["own1"], self.hub.clients)
        with as_user(None):
            self.hub.emit("reply", text="after sign-out")
        self.flush()
        self.assertEqual(self.s["own1"].got, [])  # a screen that signed out receives nothing more
        self.assertIsNone(self.s["memA"].closed)

    def test_role_change_drops_old_admin_rights(self):
        self.hub.drop(uid="adm2", code=4000)
        self.flush()
        self.assertEqual(self.s["adm2"].closed, 4000)
        self.assertNotIn(self.s["adm2"], self.hub.admins)

    def test_video_export_progress_reaches_only_the_project_owner(self):
        from assistant import studio
        old, studio._hub = studio._hub, self.hub
        try:
            def render():  # the export runs on a background thread, where no account is "talking"
                with as_user(None):
                    studio._emit({"owner": "memA"}, project="p1", export={"pct": 50})
            t = threading.Thread(target=render)
            t.start()
            t.join()
            self.flush()
        finally:
            studio._hub = old
        self.assertEqual([e.get("project") for e in self.s["memA"].got], ["p1"])
        for other in ("own1", "adm2", "memB"):
            self.assertEqual(self.s[other].got, [], other)

    def test_api_key_checks_are_rate_limited_for_members(self):
        src = Path(__file__).resolve().parent.parent.joinpath("assistant", "server.py").read_text(encoding="utf-8")
        self.assertIn("too_many(key_tests, u[\"id\"], 10, 60)", src)
        self.assertEqual(src.count("key_check_limited(request)"), 3)  # save+test, test, chat

    def test_public_events_still_reach_everyone(self):
        self.hub.emit("site", site={"name": "x"})
        self.flush()
        self.assertTrue(all(s.got for s in self.s.values()))


class Keys(unittest.TestCase):
    """Private API keys per account."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.ps = [_users_patch(), mock.patch.object(providers, "FILE", d / "providers.json"),
                   mock.patch.object(providers, "DATA", d),
                   mock.patch.object(providers, "test_provider", lambda pid: {"ok": True})]
        for p in self.ps:
            p.start()

    def tearDown(self):
        for p in self.ps:
            p.stop()
        self.tmp.cleanup()

    def add(self, u, kind="groq", key="gsk_SECRET_KEY_1234567890", **kw):
        with as_user(u, remote=True):
            return providers.save_provider({"kind": kind, "api_key": key, **kw})

    def test_every_account_sees_only_its_own_keys(self):
        pa = self.add(A, key="gsk_AAAA_secret_123456")
        pb = self.add(B, kind="gemini", key="AIza_BBBB_secret_123456")
        po = self.add(None, kind="openrouter", key="fake-or-OOOO-secret-123456")
        for u, mine in ((A, pa), (B, pb), (None, po)):
            with as_user(u, True):
                ids = [p["id"] for p in providers.listing()["providers"]]
            self.assertEqual(ids, [mine["id"]], u)
        with as_user(OWNER, True):  # the owner's own admin account = the PC owner's keys
            self.assertEqual([p["id"] for p in providers.listing()["providers"]], [po["id"]])
        with as_user(X, True):  # another admin starts empty: never the owner's keys
            self.assertEqual(providers.listing()["providers"], [])

    def test_raw_keys_never_leave_and_are_encrypted(self):
        self.add(A, key="gsk_AAAA_secret_123456")
        with as_user(A, True):
            text = json.dumps(providers.listing(), ensure_ascii=False)
        self.assertNotIn("gsk_AAAA_secret_123456", text)
        self.assertIn("gsk_…3456", text)
        stored = (Path(self.tmp.name) / "providers" / "memA.json").read_text(encoding="utf-8")
        self.assertNotIn("gsk_AAAA_secret_123456", stored)

    def test_no_account_can_use_another_accounts_key(self):
        pa = self.add(A)
        po = self.add(None, kind="openrouter")
        for u, pid in ((B, pa["id"]), (A, po["id"]), (X, pa["id"])):
            with as_user(u, True), self.assertRaises(ValueError):
                providers.chat(f"api:{pid}/some-model", [{"role": "user", "content": "hi"}], [])
        with as_user(B, True):
            providers.delete_provider(pa["id"])  # deleting someone else's id does nothing to it
        with as_user(A, True):
            self.assertEqual(len(providers.listing()["providers"]), 1)

    def test_customers_only_get_hosted_providers_at_their_real_address(self):
        for kind in ("custom", "lmstudio", "ollama-remote"):
            with as_user(A, True), self.assertRaises(ValueError):
                providers.save_provider({"kind": kind, "api_key": "k" * 20, "base_url": "http://192.168.0.1/v1"})
        p = self.add(A, kind="groq", base_url="http://127.0.0.1:8765/api/admin")
        self.assertEqual(p["base_url"], providers.PRESETS["groq"]["base_url"])
        with as_user(A, True):
            self.assertEqual(providers.call_api("x"), "Custom API tools are only for the owner.")
            self.assertEqual(providers.apis_prompt(), "")
            self.assertNotIn("custom", providers.listing()["presets"])


class ModelLists(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        tags = {"models": [{"name": "qwen3.5:9b"}, {"name": "gpt-oss:120b-cloud"}]}
        self.ps = [_users_patch(), mock.patch.object(providers, "FILE", d / "providers.json"),
                   mock.patch.object(providers, "DATA", d), mock.patch.object(workspace, "_ollama", return_value=tags),
                   mock.patch.object(workspace, "caps", return_value=["completion"])]
        for p in self.ps:
            p.start()
        with as_user(A, True):
            self.pa = providers.save_provider({"kind": "groq", "api_key": "gsk_" + "a" * 20})
        d2 = providers._load
        with as_user(A, True):
            data = d2()
            data["providers"][0]["models"] = ["llama-a"]
            providers._save(data)

    def tearDown(self):
        for p in self.ps:
            p.stop()
        self.tmp.cleanup()

    def values(self, u):
        with as_user(u, True):
            return {m["value"] for m in workspace.models("qwen3.5:9b")}

    def test_selector_shows_only_what_the_account_may_use(self):
        a, b, o = self.values(A), self.values(B), self.values(None)
        self.assertIn(f"api:{self.pa['id']}/llama-a", a)
        self.assertNotIn(f"api:{self.pa['id']}/llama-a", b)
        self.assertNotIn(f"api:{self.pa['id']}/llama-a", o)
        self.assertIn("qwen3.5:9b", b)  # this PC's local models
        self.assertNotIn("gpt-oss:120b-cloud", b)  # Ollama cloud runs on the owner's sign-in
        self.assertIn("gpt-oss:120b-cloud", o)

    def test_picking_another_accounts_model_is_refused(self):
        with as_user(B, True), self.assertRaises(ValueError):
            workspace.pick_model(f"api:{self.pa['id']}/llama-a", "qwen3.5:9b", False, True)
        with as_user(A, True):
            self.assertEqual(workspace.pick_model(f"api:{self.pa['id']}/llama-a", "qwen3.5:9b", False, True)[0],
                             f"api:{self.pa['id']}/llama-a")


class PrivateState(unittest.TestCase):
    def setUp(self):
        self.p = _users_patch()
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_memory_files(self):
        with as_user(None):
            owner = tools._memory_file()
        with as_user(OWNER, True):
            self.assertEqual(tools._memory_file(), owner)
        files = set()
        for u in (X, A, B):
            with as_user(u, True):
                files.add(tools._memory_file())
        self.assertEqual(len(files), 3)
        self.assertNotIn(owner, files)

    def test_conversation_history_per_account(self):
        def fake_ask(text, *a):
            fake.history.append({"role": "user", "content": text})
            return " | ".join(m["content"] for m in fake.history)
        fake = SimpleNamespace(history=[], _members={}, _ask=fake_ask, _owner_uid=lambda: "own1")
        with as_user(None):
            Brain.ask(fake, "owner says 1")
        with as_user(A, True):
            self.assertEqual(Brain.ask(fake, "A says"), "A says")
        with as_user(X, True):
            self.assertEqual(Brain.ask(fake, "X says"), "X says")
        with as_user(OWNER, True):
            self.assertEqual(Brain.ask(fake, "owner says 2"), "owner says 1 | owner says 2")

    def test_customers_see_only_their_own_video_jobs(self):
        jobs = [{"id": "j1", "uid": "memA", "status": "done"}, {"id": "j2", "uid": "own1", "status": "done"}]
        with mock.patch.object(video, "jobs", return_value=jobs):
            with as_user(A, True):
                self.assertEqual(video.get("last")["id"], "j1")
                self.assertIsNone(video.get("j2"))
            with as_user(B, True):
                self.assertIsNone(video.get("last"))
            with as_user(OWNER, True):
                self.assertEqual(video.get("j1")["id"], "j1")


class StudioMedia(unittest.TestCase):
    """One account must never reach another account's video files, by id, by path or through a project."""
    def setUp(self):
        from assistant import studio
        self.studio, self.tmp = studio, tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [mock.patch.object(studio, "PROJECTS", root / "projects"),
                        mock.patch.object(studio, "MEDIA", root / "media.json"),
                        mock.patch("assistant.studio_files.probe", return_value={"duration": 5.0, "has_audio": True})]
        for p in self.patches:
            p.start()
        (root / "projects").mkdir()
        self.clip = root / "clip.mp4"
        self.clip.write_bytes(b"x")

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_same_file_added_by_two_accounts_gives_two_items(self):
        a = self.studio.add_media(self.clip, "memA")
        b = self.studio.add_media(self.clip, "memB")
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(self.studio.add_media(self.clip, "memA")["id"], a["id"])

    def test_media_ids_are_private(self):
        mid = self.studio.add_media(self.clip, "memA")["id"]
        self.assertTrue(self.studio.may_use(mid, "memA", False))
        self.assertFalse(self.studio.may_use(mid, "memB", False))
        self.assertTrue(self.studio.may_use(mid, "own1", True))
        self.assertFalse(self.studio.may_use("nothere", "memA", False))

    def test_a_project_cannot_borrow_another_accounts_file(self):
        mine = self.studio.add_media(self.clip, "memB")["id"]
        theirs = self.studio.add_media(self.clip, "memA")["id"]
        pr = self.studio.create("memB")
        saved = self.studio.save(pr["id"], {"clips": [{"media": theirs}, {"media": mine}]}, "memB", False)
        self.assertEqual([c["media"] for c in saved["clips"]], [mine])
        self.assertFalse(self.studio.may_use(theirs, "memB", False))

    def test_server_guards_paths_and_media_routes(self):
        src = Path(__file__).resolve().parent.parent.joinpath("assistant", "studio_routes.py").read_text(encoding="utf-8")
        self.assertIn('raise studio.Problem("Upload the file to add it.")', src)
        self.assertIn("path = own_upload(request, path)", src)
        # every route that serves one media file checks who owns it before the next route starts
        routes = src.split("@app.")[1:]
        media = [r for r in routes if r.split("\n")[0].find('/api/video/studio/media/{mid}/') >= 0]
        self.assertGreaterEqual(len(media), 7)
        for r in media:
            self.assertIn("own_media(request, mid)", r, r.split("\n")[0])
        self.assertEqual(src.count("dest = upload_dir(request) /"), 2)


if __name__ == "__main__":
    unittest.main()
