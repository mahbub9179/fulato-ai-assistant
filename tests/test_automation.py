"""Timed tasks: a history of what ran, at most three tries, a clear failure, and never the same action twice. Autopilot: a step
that hits an error is tried again, and an unfinished task goes on from the first step that is not done."""
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from assistant import planner, tasks, tools

OWNER = {"id": "own1", "role": "admin", "first": "Owner"}


class Hub:
    def __init__(self):
        self.sent = []

    def emit(self, name, **k):
        self.sent.append((name, k))


class Timed(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.d.cleanup)
        d = Path(self.d.name)
        for p in (mock.patch.multiple(planner, RUNS=d / "r.json", SCHEDULE=d / "s.json", DATA=d, WAITS=(0, 0), _ctx={"asst": None}),
                  mock.patch.object(planner, "_uid", return_value="")):
            p.start()
            self.addCleanup(p.stop)
        self.answers = []
        self.asst = SimpleNamespace(hub=Hub(), pc_queue=queue.Queue(), ready=threading.Event(), brain=SimpleNamespace(acted=[]), ask=self.ask)
        self.planner = planner.Planner(self.asst)
        self.item = {"id": "a1", "kind": "task", "text": "send the report", "at": time.time(), "repeat": "none", "status": "waiting"}

    def ask(self, text, source, failed=None):
        ok, acted = self.answers.pop(0)
        self.asst.brain.acted = list(acted)
        if not ok:
            failed.append("The model did not answer.")
        return "Sent." if ok else "Sorry"

    def alerts(self):
        return [k for n, k in self.asst.hub.sent if n == "alert" and k.get("failed")]

    def test_worked_after_a_second_try(self):
        self.answers = [(False, []), (True, ["telegram_send"])]
        self.planner._fire(self.item)
        r, = planner.runs()
        self.assertEqual((r["status"], r["tries"], r["note"]), ("done", 2, "Sent."))
        self.assertEqual(self.alerts(), [])

    def test_gives_up_after_three_and_says_so(self):
        self.answers = [(False, [])] * 9
        self.planner._fire(self.item)
        r, = planner.runs()
        self.assertEqual((r["status"], r["tries"], len(self.answers)), ("failed", 3, 6))
        self.assertEqual(self.alerts()[0]["failed"], "The model did not answer.")

    def test_an_action_is_not_done_twice(self):
        self.answers = [(False, ["telegram_send"]), (True, [])]
        self.planner._fire(self.item)
        r, = planner.runs()
        self.assertEqual((r["status"], r["tries"]), ("failed", 1))
        self.assertIn("telegram_send", r["note"])

    def test_missed_and_interrupted(self):
        planner._write(planner.SCHEDULE, [{**self.item, "at": time.time() - 3600}])
        self.planner._tick(True)
        self.assertEqual(planner.runs()[0]["status"], "missed")
        planner._run_new(self.item, "running")
        self.planner._recover()
        self.assertEqual(planner.runs()[0]["status"], "failed")
        self.assertIn("closed", planner.runs()[0]["note"])

    def test_run_again(self):
        self.answers = [(False, [])] * 3 + [(True, [])]
        self.planner._fire(self.item)
        planner.run_again(planner.runs()[0]["id"])
        for _ in range(100):
            if planner.runs()[0]["status"] == "done":
                break
            time.sleep(0.02)
        self.assertEqual([r["status"] for r in planner.runs()], ["done", "failed"])
        with self.assertRaises(ValueError):
            planner.run_again(planner.runs()[0]["id"])

    def test_a_task_set_in_the_signed_in_app_runs_as_that_admin(self):
        """In the released app only a task set by voice ran; one set by the signed-in owner on the screen did nothing."""
        who = []
        self.answers = [(True, [])]
        ask, self.asst.ask = self.asst.ask, lambda *a, **k: (who.append(tools.who()), ask(*a, **k))[1]
        users = [{**OWNER}, {"id": "memA", "role": "user", "first": "A"}]
        with mock.patch("assistant.accounts.users", return_value=users):
            t = threading.Thread(target=self.planner._fire, args=({**self.item, "uid": "own1", "remote": True},))
            t.start()
            t.join(5)
            self.assertEqual((who[0]["uid"], who[0]["admin"], who[0]["remote"]), ("own1", True, True))
            self.planner._fire({**self.item, "uid": "memA"})  # a member's never runs on the PC
            users[0]["role"] = "user"
            self.planner._fire({**self.item, "uid": "own1"})  # nor one of somebody who is no longer admin
        self.assertEqual(len(who), 1)

    def test_members_see_only_their_own(self):
        planner._run_new({**self.item, "uid": "memA", "kind": "remind"}, "done")
        self.assertEqual(planner.runs(), [])


class RealHub(unittest.TestCase):
    def test_a_reminder_reaches_the_screen(self):
        """The released app never rang: the event's own `kind` clashed with emit()'s first argument."""
        import asyncio
        from assistant.server import Hub as Real
        got = []

        async def go():
            hub = Real("T")
            hub.loop = asyncio.get_running_loop()
            hub._broadcast = lambda ev: asyncio.sleep(0, got.append(ev))
            a = SimpleNamespace(hub=hub, pc_queue=queue.Queue(), ready=threading.Event())
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, mock.patch.multiple(
                    planner, RUNS=Path(d) / "r.json", DATA=Path(d), _ctx={"asst": None}):
                planner.Planner(a)._fire({"id": "x", "kind": "remind", "text": "call Mom", "at": 1.0, "repeat": "none"})
                await asyncio.sleep(0.05)
            return a.pc_queue.get_nowait()
        spoken = asyncio.run(go())
        ev = next(e for e in got if e["type"] == "alert")
        self.assertEqual((ev["kind"], ev["text"], spoken[1]), ("remind", "call Mom", "__remind__"))


class Autopilot(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.d.cleanup)
        for p in (mock.patch.object(tasks, "ROOT", Path(self.d.name)), mock.patch.object(tasks, "RETRY_WAIT", 0),
                  mock.patch.object(tasks.threading, "Thread")):  # the worker is run by hand
            p.start()
            self.addCleanup(p.stop)
        self.script, self.asked = [], []
        self.brain = SimpleNamespace(model="m", acted=[], _tools=lambda online: [], system_prompt=lambda online: "", _loop=self.loop)
        self.e = tasks.Engine(SimpleNamespace(brain=self.brain, online=lambda: False, hub=Hub(), _lock=threading.Lock()))
        self.e._plan = lambda *a: ["Read the file", "Write the summary"]
        self.e._verify = lambda *a: {"ok": True, "reason": ""}
        self.e._summary = lambda *a: "All done"

    def loop(self, msgs, model, online, rounds, stop, ground):
        self.asked.append(msgs[-1]["content"])
        x = self.script.pop(0)
        if callable(x):
            x = x()
        if isinstance(x, Exception):
            raise x
        return x

    def run_task(self, t):
        self.e._run(tasks.get("own1", t["id"]))
        return tasks.get("own1", t["id"])

    def test_error_then_worked(self):
        self.script = [ConnectionError("gone"), "text", "summary"]
        t = self.run_task(self.e.submit(OWNER, False, "Sum up the file", "auto"))
        self.assertEqual((t["status"], t["steps"][0]["attempts"]), ("done", 2))

    def test_goes_on_where_it_stopped(self):
        self.script = ["text", ConnectionError("gone"), ConnectionError("gone")]
        t = self.run_task(self.e.submit(OWNER, False, "Sum up the file", "auto"))
        self.assertEqual((t["status"], [s["status"] for s in t["steps"]]), ("failed", ["done", "failed"]))
        self.assertIn("Step 2 could not be completed", t["result"])
        self.asked, self.script = [], ["summary"]
        self.e.again("own1", t["id"])
        t = self.run_task(t)
        self.assertEqual((t["status"], self.asked), ("done", ["Write the summary"]))
        with self.assertRaises(ValueError):
            self.e.again("own1", t["id"])

    def test_an_action_is_not_done_twice(self):
        def sent():
            self.brain.acted.append("telegram_send")
            return ConnectionError("gone")
        self.script = [sent, "never"]
        t = self.run_task(self.e.submit(OWNER, False, "Send the file", "auto"))
        self.assertEqual((t["status"], self.script), ("failed", ["never"]))
        self.assertIn("telegram_send", t["result"])

    def test_a_slow_step_is_tried_once_more(self):
        self.script = [tasks.SlowStep("The step took longer than 4 minutes")] * 2
        t = self.run_task(self.e.submit(OWNER, False, "Sum up the file", "auto"))
        self.assertEqual((t["status"], t["steps"][0]["attempts"]), ("failed", 2))
        self.assertIn("4 minutes", t["result"])


class Changes(unittest.TestCase):
    def test_reading_is_not_a_change(self):
        names = {f.__name__ for f in tools.CHANGES}
        self.assertTrue({"set_reminder", "run_command", "create_document"} <= names)
        self.assertFalse({"web_search", "get_weather", "run_python"} & names)


if __name__ == "__main__":
    unittest.main()
