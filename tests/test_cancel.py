"""Tests for instant generation cancellation and ContextVar preservation."""
import queue
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from assistant import accounts, providers, server, tools
from assistant.brain import Brain, CancelledError
from assistant.core import Assistant


class FakeHub:
    def __init__(self):
        self.events = []

    def emit(self, kind, **data):
        self.events.append((kind, data))


class CancelTests(unittest.TestCase):
    def test_brain_loop_cancels_slow_api_and_preserves_who(self):
        brain = Brain.__new__(Brain)
        brain.cfg = {"pc_access": False, "allow_commands": False}
        brain.skills = None
        brain.acted = []
        brain.model = "api:test/slow-model"

        seen_who = {}
        cancel_ev, hold = threading.Event(), threading.Event()
        self.addCleanup(hold.set)

        def slow_chat(model, msgs, mine, timeout=180):
            seen_who["uid"] = tools.who()["uid"]
            hold.wait(60)
            return SimpleNamespace(message=SimpleNamespace(raw={"role": "assistant", "content": "late"}, tool_calls=None, content="late"))

        def stop():
            if cancel_ev.is_set():
                raise CancelledError()

        tok = tools.set_who({"id": "memA", "role": "user", "first": "A"}, remote=True)
        timer = threading.Timer(0.1, cancel_ev.set)
        timer.start()
        t0 = time.monotonic()
        try:
            with mock.patch.object(providers, "is_api_model", return_value=True), \
                 mock.patch.object(providers, "chat", side_effect=slow_chat):
                with self.assertRaises(CancelledError):
                    brain._loop([{"role": "user", "content": "hello"}], "api:test/slow-model", online=True, stop=stop, ground=False)
        finally:
            timer.cancel()
            tools._WHO.reset(tok)

        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 20, f"cancel took too long: {elapsed:.2f}s")
        self.assertEqual(seen_who.get("uid"), "memA")

    def test_assistant_cancel_generation_drains_only_target_user(self):
        asst = Assistant.__new__(Assistant)
        asst.hub = FakeHub()
        asst._cancel_lock = threading.Lock()
        ev_a = threading.Event()
        ev_b = threading.Event()
        asst._cancel_events = {"memA": ev_a, "memB": ev_b}
        asst.pc_queue = queue.Queue()
        asst.pc_queue.put(("msgA", "app", None, "", {"uid": "memA"}))
        asst.pc_queue.put(("msgB", "app", None, "", {"uid": "memB"}))
        asst.pc_queue.put(("wake up", "__alarm__", None))
        asst.use_mic = False
        asst.listener = None
        asst.speaker = None
        asst._alarm_stop = threading.Event()

        ok = asst.cancel_generation(uid="memA", is_admin=False)
        self.assertTrue(ok)
        self.assertTrue(ev_a.is_set())
        self.assertFalse(ev_b.is_set())

        left = []
        while not asst.pc_queue.empty():
            left.append(asst.pc_queue.get_nowait())
        self.assertEqual([i[0] for i in left], ["msgB", "wake up"])
        kinds = [e[0] for e in asst.hub.events]
        self.assertIn("cancelled", kinds)
        self.assertIn("state", kinds)

    def test_cancel_endpoint_allows_admin_and_member(self):
        admin = {"id": "own1", "role": "admin", "first": "Owner"}
        member = {"id": "memA", "role": "user", "first": "A"}
        fake_asst = mock.MagicMock()
        fake_asst.cfg = {"server": {"port": 8765}}
        fake_asst.ready = threading.Event()
        fake_asst.ready.set()
        fake_asst.brain = None
        fake_asst.online.return_value = True
        fake_asst.hub = FakeHub()

        hub = server.Hub("TESTTOK")
        with mock.patch.object(accounts, "users", return_value=[admin, member]), \
             mock.patch.object(accounts, "ensure_admin"), \
             mock.patch.object(accounts, "seal_admin_note"), \
             mock.patch.object(server.devices, "check", return_value={"id": "dev1"}), \
             mock.patch.object(accounts, "session_user", side_effect=lambda tok: admin if tok == "adm" else member if tok == "mem" else None):
            app = server.create_app(hub, fake_asst)
            client = TestClient(app)

            r_adm = client.post("/api/cancel", headers={"X-Token": "TESTTOK", "X-Session": "adm"})
            self.assertEqual(r_adm.status_code, 200)
            self.assertEqual(r_adm.json(), {"ok": True, "cancelled": True})
            fake_asst.cancel_generation.assert_called_with(uid="own1", is_admin=True)

            r_mem = client.post("/api/cancel", headers={"X-Token": "TESTTOK", "X-Session": "mem"})
            self.assertEqual(r_mem.status_code, 200)
            self.assertEqual(r_mem.json(), {"ok": True, "cancelled": True})
            fake_asst.cancel_generation.assert_called_with(uid="memA", is_admin=False)


if __name__ == "__main__":
    unittest.main()
