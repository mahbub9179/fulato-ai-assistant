"""Bloom at work, with a pretend screen, mouse and model: nothing on this PC is touched."""
import asyncio
import json
import tempfile
import threading
import time
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

warnings.simplefilter("ignore", DeprecationWarning)
from assistant import (bloom_gate, bloom_hands, bloom_jobs, bloom_learn, bloom_local, bloom_screen, bloom_share, bloom_store,
                       bloom_voice, config, screen_map, screen_pilot)
from assistant.screen_map import Item


class Mouse:
    def __init__(self):
        self.at, self.clicks, self.person = (10, 10), [], None
        self.on_click = lambda x, y: None

    def pos(self):
        return self.at

    def put(self, x, y):
        self.at = (x, y)

    def click(self, button="left", times=1):
        self.clicks.append((*self.at, button, times))
        self.on_click(*self.at)

    def hold(self, on):
        pass

    def busy(self):
        return False


class Screen:
    """A window of 1000 x 800 on a second monitor to the left, as Windows would describe it."""
    L, T, W, H = -1000, 0, 1000, 800

    def __init__(self, *items):
        self.list = list(items)
        self.version = 0
        self.mouse = Mouse()
        self.mouse.on_click = self.clicked
        self.text, self.password, self.program, self.title = "", False, "mail", "Mail"
        self.pressed, self.keys_, self.live = [], [], set()

    def clicked(self, x, y):
        it = next((i for i in self.list if i.holds(x, y)), None)
        if it:
            self.pressed.append(it.name)
            if it.name in self.live:
                self.version += 1

    # what bloom_screen asks Windows
    def items(self, *a):
        return self.list

    listing = staticmethod(screen_map.listing)
    find = staticmethod(screen_map.find)

    def at(self, x, y):
        return next((i for i in self.list if i.holds(x, y)), None)

    def press(self, it):
        self.pressed.append("direct " + it.name)
        self.version += 1
        return True

    def focused(self):
        return Item("Edit", "Message", 0, 0, 1, 1, password=self.password), self.text

    def selection(self):
        return getattr(self, "marked", "")

    def foreground(self):
        return 1

    def window_program(self, h=0):
        return self.program

    def window_title(self, h=0):
        return self.title

    def window_rect(self, h=0):
        return self.L, self.T, self.L + self.W, self.T + self.H

    def look(self, *a):
        return np.full((10, 10), float(self.version * 50 % 250))

    def write(self, text, chat):
        self.text += text
        self.version += 1

    def keys(self, k):
        self.keys_.append(k)
        self.version += 1


def button(name, x, y, kind="Button"):
    return Item(kind, name, x - 40, y - 15, x + 40, y + 15)


def work(screen, replies, job, task="do it", **kw):
    replies = iter(replies)
    world = bloom_screen.World(
        capture=lambda: screen_pilot.ScreenFrame(width=1000, height=800, orig_width=screen.W, orig_height=screen.H, left=screen.L, top=screen.T,
                                                 jpeg_b64="", frame_hash="", capture_ms=0),
        think=lambda t, f, h, ui: (kw.get("saw", []).append((t, list(h), ui)), next(replies))[1],
        parse=screen_pilot.parse_commands, other=kw.get("other", lambda c, f: ""), hands=bloom_hands.Hands(screen.mouse, job.stop),
        smap=screen, look=screen.look, keys=screen.keys, write=screen.write, sleep=lambda s: None)
    return bloom_screen.ScreenWork(task, job, world)


class OnScreen(unittest.TestCase):
    def setUp(self):
        self.board = bloom_jobs.Board()

    def test_presses_by_number_on_the_second_monitor_and_sees_that_it_worked(self):
        s = Screen(button("Open", -700, 100), button("New", -500, 100))
        s.live = {"New"}
        out = self.board.run("do_on_screen", "x", lambda j: work(s, ['click #2 "New"', 'done "Made it"'], j).run())
        self.assertEqual(out, "Made it")
        self.assertEqual(s.mouse.clicks, [(-500, 100, "left", 1)])

    def test_a_place_close_to_a_button_lands_on_it(self):
        s = Screen(button("Open", -700, 100))
        s.live = {"Open"}
        self.board.run("do_on_screen", "x", lambda j: work(s, ['click 255 145 "Open"', 'done "ok"'], j).run())
        self.assertEqual(s.mouse.clicks[0][:2], (-700, 100))

    def test_a_dead_click_is_pressed_directly_and_then_reported(self):
        s = Screen(button("Open", -700, 100))
        self.board.run("do_on_screen", "x", lambda j: work(s, ['click #1 "Open"', 'done "ok"'], j).run())
        self.assertEqual(s.pressed, ["Open", "direct Open"])

    def test_does_not_say_sent_when_send_was_never_pressed(self):
        s = Screen(button("Send", -700, 100))
        s.live = {"Send"}
        _, _, out = self.asked(['type "hi"\ndone "Sent"', 'done "Sent"', 'click #1 "Send"', 'done "Sent"'], s, True)
        self.assertEqual((out, s.pressed), ("Sent", ["Send"]))

    def test_sends_a_message_once(self):
        """Seen on a real window: after Send the field was empty again and the model wrote and sent the same text eight times."""
        s = Screen(button("Send", -700, 100))
        s.live = {"Send"}
        _, q, out = self.asked(['type "hi"\npress tab', 'click #1 "Send"\ndone "Sent"', 'type "hi"', 'click #1 "Send"'], s, True)
        self.assertIn('"hi"', q)
        self.assertEqual((out, s.pressed), ("Sent", ["Send"]))

    def test_a_yes_to_one_message_is_no_yes_to_the_next(self):
        s = Screen(button("Send", -700, 100))
        s.live = {"Send"}
        w = ['type "hi"', 'click #1 "Send"', 'type "hi"', 'click #1 "Send"', 'done "Sent"']
        job = self.board.start("do_on_screen", "x", lambda j: work(s, w, j).run())
        self.assertEqual(job.news(5)[0], "ask")
        self.board.answer(True)
        kind, q = job.news(5)
        self.assertEqual(kind, "ask")
        self.assertIn("already sent", q)
        self.board.answer(False)
        job.news(5)
        self.assertEqual(s.pressed, ["Send"])

    def test_waits_for_a_window_in_front(self):
        s = Screen(button("Save", -700, 100))
        s.live = {"Save"}
        late = iter(["", "", "Mail"])
        s.window_title = lambda h=0: next(late, "Mail")
        job = self.board.start("do_on_screen", "x", lambda j: work(s, ['click #1 "Save"', 'done "Saved"'], j).run())
        self.assertEqual(job.news(5), ("end", "Saved"))
        self.assertIsNone(next(late, None))

    def test_gives_up_honestly_when_nothing_ever_changes(self):
        s = Screen()
        saw = []
        out = self.board.run("do_on_screen", "x", lambda j: work(s, ["click 500 500"] * 9, j, saw=saw).run())
        self.assertIn("not done", out)
        self.assertEqual(len(s.mouse.clicks), bloom_screen.NO_LUCK)
        self.assertIn("NOTHING CHANGED", saw[1][1][-1])

    def asked(self, replies, screen, yes):
        job = self.board.start("do_on_screen", "x", lambda j: work(screen, replies, j).run())
        kind, q = job.news(5)
        self.assertEqual(kind, "ask", q)
        before = list(screen.mouse.clicks), list(screen.keys_)
        self.board.answer(yes)
        kind, out = job.news(5)
        self.assertEqual(kind, "end")
        return before, q, out

    def test_asks_before_sending_and_a_no_means_no(self):
        for yes in (True, False):
            s = Screen(button("Send", -700, 100))
            s.live = {"Send"}
            before, q, out = self.asked(['click #1 "Send"', 'done "Sent"'], s, yes)
            self.assertEqual(before, ([], []))
            self.assertIn('Press "Send"?', q)
            self.assertEqual(len(s.mouse.clicks), int(yes))
            self.assertEqual(out == "Sent", yes)

    def test_a_bare_place_cannot_hide_a_delete_button(self):
        s = Screen(button("Delete", -700, 100))
        with mock.patch.object(Screen, "items", lambda self: []):
            self.asked(["click 300 125", 'done "x"'], s, False)
        self.assertEqual(s.mouse.clicks, [])

    def test_enter_in_a_chat_is_asked_but_not_in_a_text(self):
        s = Screen()
        s.program, s.title, s.text = "whatsapp", "WhatsApp", "See you at eight"
        _, q, _ = self.asked(["press enter", 'done "x"'], s, False)
        self.assertIn("See you at eight", q)
        self.assertEqual(s.keys_, [])
        s.program = s.title = "notepad"
        self.assertEqual(self.board.run("do_on_screen", "x", lambda j: work(s, ["press enter", 'done "ok"'], j).run()), "ok")

    def test_never_types_into_a_password_field(self):
        s = Screen()
        s.password = True
        out = self.board.run("do_on_screen", "x", lambda j: work(s, ['type "abc"'], j).run())
        self.assertIn("password", out)
        self.assertEqual(s.text, "")

    def test_places_from_an_old_picture_are_not_used(self):
        s = Screen(button("One", -700, 100), button("Two", -500, 100))
        s.live = {"One", "Two"}
        self.board.run("do_on_screen", "x", lambda j: work(s, ['click #1 "One"\nclick #2 "Two"', 'done "ok"'], j).run())
        self.assertEqual(s.pressed, ["One"])

    def test_words_said_meanwhile_reach_the_next_step(self):
        s, saw = Screen(button("One", -700, 100)), []
        s.live = {"One"}
        job = None

        def go(j):
            s.mouse.on_click = lambda x, y: (s.clicked(x, y), j.notes.append("no, the blue one"))
            return work(s, ['click #1 "One"', 'done "ok"'], j, saw=saw).run()
        self.board.run("do_on_screen", "x", go)
        self.assertIn("the blue one", saw[1][0])

    def test_stop_ends_it_at_once_and_the_next_task_runs(self):
        s = Screen()
        gate = threading.Event()
        job = self.board.start("do_on_screen", "x", lambda j: (gate.set(), j.stop.wait(5), work(s, ["click 1 1"], j).run())[2])
        gate.wait(5)
        self.board.stop_all()
        self.assertEqual(job.news(5), ("end", "Stopped."))
        self.assertEqual(self.board.run("do_on_screen", "y", lambda j: work(s, ['done "fine"'], j).run()), "fine")

    def test_a_new_screen_task_ends_the_old_one(self):
        old = self.board.start("do_on_screen", "x", lambda j: (j.stop.wait(5), j.check()))
        new = self.board.start("do_on_screen", "y", lambda j: f"old ended: {bool(old.ended)}")
        self.assertEqual(new.news(5)[1], "old ended: True")

    def test_no_answer_is_a_no(self):
        with mock.patch.object(bloom_jobs, "ANSWER_WAIT", 0.2):
            self.assertEqual(self.board.run("x", "x", lambda j: str(j.ask("Delete?"))), "False")


class TheHand(unittest.TestCase):
    def test_moving_the_mouse_pauses_then_looks_again(self):
        m, seen = Mouse(), []
        h = bloom_hands.Hands(m, on_pause=seen.append)
        h.glide(300, 300)
        m.at = (500, 200)
        with mock.patch.object(bloom_hands, "STILL", 0.1), self.assertRaises(bloom_hands.TookOver):
            h.click(10, 10)
        self.assertEqual((seen, m.clicks), ([True, False], []))
        h.click(10, 10)
        self.assertEqual(m.clicks, [(10, 10, "left", 1)])

    def test_can_be_switched_off(self):
        m = Mouse()
        h = bloom_hands.Hands(m, heed=False)
        h.glide(300, 300)
        m.at = (500, 200)
        h.click(10, 10)
        self.assertEqual(len(m.clicks), 1)

    def test_every_language_is_typed_and_a_chat_gets_soft_lines(self):
        hi = bloom_hands.strokes("aঅ😀\n", True)
        self.assertEqual([len(g) for g in hi], [2, 2, 4, 4])
        self.assertEqual(hi[3][0], (0x10, 0, 0))
        self.assertEqual(len(bloom_hands.strokes("\n", False)[0]), 2)


class Asking(unittest.TestCase):
    def test_names(self):
        for name, kind in {"Send": "send", "Send message": "send", "Delete": "delete", "Delete forever": "delete", "Buy now": "pay", "Place order": "pay",
                           "Envoyer": "send", "Löschen": "delete", "Отправить": "send", "删除": "delete", "送信": "send", "Empty Recycle Bin": "delete"}.items():
            self.assertEqual(bloom_gate.risk(name), kind, name)
        for name in ("Cancel", "Open", "Settings", "Format Painter", "Undo delete", "Payment methods", "Share screen", "Don't save", "Search", "Inbox", "Save", ""):
            self.assertEqual(bloom_gate.risk(name), "", name)

    def test_commands(self):
        for c in ("Remove-Item x", "del a.txt", "echo hi > a.txt", "shutdown /s", "git push", "iwr http://x"):
            self.assertTrue(bloom_gate.shell_risk(c), c)
        for c in ("Get-Process", "dir", "ping 1.1.1.1 2>&1", "Get-Date 2>$null", "ipconfig /all"):
            self.assertFalse(bloom_gate.shell_risk(c), c)

    def test_answers(self):
        for t, a in {"Yes please": True, "ok, send it": True, "no": False, "yes, no wait": False, "don't": False, "hmm": None, "হ্যাঁ": True, "না": False, "sí": True}.items():
            self.assertIs(bloom_gate.said(t), a, t)


class Keeping(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(config, "DATA", Path(self.tmp.name))
        p.start()
        self.addCleanup(p.stop)
        self.dir = Path(self.tmp.name)

    def test_options_keep_only_what_exists(self):
        self.assertTrue(bloom_store.options()["ask_first"])
        bloom_store.set_options({"offline": True, "evil": True})
        self.assertEqual(set(bloom_store.options()), set(bloom_store.OPTIONS))
        self.assertTrue(bloom_store.options()["offline"])

    def test_undo_brings_a_file_and_a_place_back(self):
        f = self.dir / "a.txt"
        f.write_text("before")
        u = bloom_store.before_write(f)
        f.write_text("after")
        g = self.dir / "sub" / "a.txt"
        g.parent.mkdir()
        f.rename(g)
        bloom_store.add("x", [], "ok", "done", [u, {"kind": "moved", "src": str(f), "dst": str(g)}])
        self.assertTrue(bloom_store.history()[0]["can_undo"])
        self.assertNotIn("undo", bloom_store.history()[0])
        bloom_store.undo()
        self.assertEqual(f.read_text(), "before")
        self.assertFalse(bloom_store.history()[0]["can_undo"])
        self.assertIn("nothing", bloom_store.undo())

    def test_undo_never_writes_over_something_new(self):
        a, b = self.dir / "a", self.dir / "b"
        b.write_text("moved")
        a.write_text("new one")
        bloom_store.add("x", [], "", "done", [{"kind": "moved", "src": str(a), "dst": str(b)}])
        self.assertIn("Not taken back", bloom_store.undo())
        self.assertEqual(a.read_text(), "new one")

    def test_history_is_limited_and_drops_its_copies(self):
        f = self.dir / "a.txt"
        f.write_text("x")
        with mock.patch.object(bloom_store, "KEEP", 2):
            for _ in range(4):
                bloom_store.add("x", [], "", "done", [bloom_store.before_write(f)])
        self.assertEqual(len(bloom_store.history()), 2)
        self.assertEqual(len(list((self.dir / "bloom" / "before").iterdir())), 2)

    def test_what_bloom_does_to_files_can_be_undone(self):
        m = screen_pilot.ScreenPilotManager()
        f = self.dir / "note.txt"
        with mock.patch.object(screen_pilot, "_resolve_user_path", lambda p: Path(p)), \
                mock.patch.object(screen_pilot, "_is_protected_system_path", lambda p: False):
            f.write_text("old")
            self.assertIn("note.txt", m._run_live_tool("manage_file", {"action": "write", "path": str(f), "content": "new"}))
            self.assertEqual(f.read_text(encoding="utf-8"), "new")
        m.undo()
        self.assertEqual(f.read_text(), "old")

    # ── learning ──
    def record(self, s, *events):
        r = bloom_learn.Recorder("x", smap=s)
        for e in events:
            r.feed(*e)
        return bloom_learn.tidy(r.stop())

    def keys(self, text):
        return [("key", "space" if c == " " else None, c, None, True) for c in text]

    def test_learns_names_not_places_and_does_it_again_elsewhere(self):
        s = Screen(button("New mail", -700, 100), button("Subject", -500, 300, "Edit"))
        steps = self.record(s, ("click", -700, 100, "left", 1.0), *self.keys("Hi Sam"), ("key", "tab", None, None, True),
                            ("key", "ctrl_l", None, None, True), ("key", None, "\x13", 83, True), ("key", "ctrl_l", None, None, False))
        self.assertEqual([x["do"] for x in steps], ["click", "type", "press", "press"])
        self.assertEqual(steps[3]["keys"], "ctrl+s")
        bloom_store.save_lesson("Weekly mail", steps)
        again = Screen(button("New mail", -200, 600))
        again.live = {"New mail"}
        le = bloom_store.lesson("my weekly mail")
        out = bloom_jobs.Board().run("run_lesson", "x", lambda j: bloom_learn.replay(
            le, "Sam => Kim", work(again, [], j), lambda op, a: screen_pilot.PilotCommand(op, a, op), lambda s: None, lambda s: True))
        self.assertIn("Done", out)
        self.assertEqual((again.pressed, again.text, again.keys_), (["New mail"], "Hi Kim", ["tab", "ctrl+s"]))

    def test_passwords_and_card_numbers_are_never_kept(self):
        s = Screen()
        s.password = True
        self.assertEqual([x["do"] for x in self.record(s, *self.keys("geheim"))], ["private"])
        s.password = False
        kept = self.record(s, *self.keys("4111 1111 1111 1111"))
        self.assertNotIn("4111", json.dumps(kept))

    def test_says_where_it_stopped(self):
        le = {"name": "x", "steps": [{"do": "click", "name": "Gone", "kind": "Button", "at": [0, 0], "program": "mail", "window": ""}]}
        s = Screen()
        with mock.patch.object(bloom_learn.time, "monotonic", side_effect=iter(range(0, 9999, 3)).__next__):
            out = bloom_jobs.Board().run("run_lesson", "x", lambda j: bloom_learn.replay(
                le, "", work(s, ['done "no"'], j), lambda op, a: screen_pilot.PilotCommand(op, a, op), lambda s: None, lambda s: True))
        self.assertIn('did not find "Gone"', out)
        self.assertIn("step 1 of 1", out)


class TheVoice(unittest.TestCase):
    def manager(self):
        m = screen_pilot.ScreenPilotManager()
        m._apply_user_ctx = lambda *a: None
        p = mock.patch.object(bloom_store, "add")
        p.start()
        self.addCleanup(p.stop)
        return m

    def test_only_words_after_the_spoken_question_are_an_answer(self):
        m = self.manager()
        m._tool = lambda name, args: "sent" if bloom_jobs.here().ask("Send?") else "kept"
        self.assertIn("NOT DONE YET", m.live_call("open_app", {}))
        m.heard("yes send it")  # the end of the sentence before
        self.assertIn("Nobody has answered", m.live_call("answer", {"yes": True}))
        m._emit(phase="speaking", active=True)
        time.sleep(0.02)
        m.heard("no")
        self.assertEqual(m.live_call("answer", {"yes": True}), "kept")  # the model cannot turn a no into a yes

    def test_a_yes_goes_through(self):
        m = self.manager()
        m._tool = lambda name, args: "sent" if bloom_jobs.here().ask("Send?") else "kept"
        m.live_call("open_app", {})
        m._emit(phase="speaking", active=True)
        time.sleep(0.02)
        m.heard("yes")
        self.assertEqual(m.live_call("answer", {"yes": True}), "sent")

    def test_long_work_goes_to_the_background_and_reports(self):
        m, told, go = self.manager(), [], threading.Event()
        m._live_session = SimpleNamespace(alive=True, tell=told.append, hush=lambda: None)
        m._tool = lambda name, args: (go.wait(5), "the site is ready")[1]
        with mock.patch.object(bloom_jobs.Job, "news", lambda self, wait=None: ("", "")):
            self.assertIn("background", m.live_call("coding_agent", {"goal": "a site"}))
        self.assertIn("a site", m._do_bloom_status({}, None))
        go.set()
        end = time.time() + 5
        while not told and time.time() < end:
            time.sleep(0.01)
        self.assertIn("the site is ready", told[0])

    def test_stop_ends_work_but_the_next_task_runs(self):
        m = self.manager()
        m._tool = lambda name, args: bloom_jobs.here().check() or "ran"
        m.live_call("stop_actions", {})
        self.assertEqual(m.live_call("do_on_screen", {"task": "x"}), "ran")

    def test_echo_is_not_a_person(self):
        g = bloom_voice.EchoGate()
        t = [g.person(0.03, i * 0.04) for i in range(50)]
        self.assertFalse(any(t))
        self.assertTrue([g.person(0.2, 2 + i * 0.04) for i in range(5)][-1])

    def test_starts_an_app_before_the_sentence_ends_but_only_once(self):
        e = bloom_voice.EarlyStart(screen_pilot.try_instant_command)
        e.feed("Open", 0)
        e.feed(" Chrome", 0.1)
        self.assertIsNone(e.due("", 0.3))
        c = e.due("", 0.6)
        self.assertEqual(c.op in ("open_app", "open_url"), True)
        self.assertIsNone(e.due("", 0.9))
        self.assertTrue(e.already(c.op, c.args, 2))
        self.assertFalse(e.already("open_app", {"app": "notepad"}, 2))
        e.reset()
        e.feed("close tab", 5)
        self.assertIsNone(e.due("", 6))

    def test_the_session_listens_while_a_tool_runs(self):
        """A pretend server: the second tool call must be answered while the first still works."""
        from assistant import gemini_live_pilot as g
        sent, slow = [], threading.Event()

        class WS:
            def __init__(self):
                self.q = asyncio.Queue()

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def send(self, raw):
                m = json.loads(raw)
                sent.append(m)
                if "setup" in m:
                    await self.q.put({"setupComplete": {}})
                    await self.q.put({"toolCall": {"functionCalls": [{"id": "1", "name": "do_on_screen", "args": {}}]}})
                    await self.q.put({"toolCall": {"functionCalls": [{"id": "2", "name": "stop_actions", "args": {}}]}})
                elif m.get("toolResponse", {}).get("functionResponses", [{}])[0].get("id") == "1":
                    live._stop_ev.set()

            async def recv(self):
                return json.dumps(await self.q.get())

        def tool(name, args):
            if name == "stop_actions":
                slow.set()
                return "Everything is stopped."
            return "stopped in time" if slow.wait(5) else "too late"

        class Mic:
            def __init__(self, **k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        made = {"api_key": "k", "tool_runner": tool}
        import inspect
        for n, p in inspect.signature(g.GeminiLiveSession.__init__).parameters.items():
            if n != "self" and n not in made and p.default is inspect._empty:
                made[n] = "" if "str" in str(p.annotation) and "Callable" not in str(p.annotation) else (lambda *a, **k: None)
        live = g.GeminiLiveSession(**made)
        import sounddevice
        import websockets
        with mock.patch.object(websockets, "connect", lambda *a, **k: WS()), mock.patch.object(sounddevice, "InputStream", Mic):
            asyncio.run(asyncio.wait_for(live._run_once(g.LIVE_MODELS[0]), 15))
        answers = {r["id"]: r["response"]["result"] for m in sent if "toolResponse" in m for r in m["toolResponse"]["functionResponses"]}
        self.assertEqual(answers, {"2": "Everything is stopped.", "1": "stopped in time"})
        self.assertIn("contextWindowCompression", sent[0]["setup"])


class Around(unittest.TestCase):
    def test_every_new_tool_is_there(self):
        from assistant import bloom_tools
        for t in bloom_tools.TOOLS:
            if t["name"] not in ("answer", "change_task"):
                self.assertTrue(hasattr(screen_pilot.ScreenPilotManager, "_do_" + t["name"]), t["name"])

    def test_the_local_model_is_one_that_sees_and_fits(self):
        ms = [{"name": "big", "size": 17e9, "sees": True}, {"name": "mid", "size": 6e9, "sees": True}, {"name": "small", "size": 3e9, "sees": True},
              {"name": "blind", "size": 7e9, "sees": False}]
        self.assertEqual(bloom_local.choose(ms), "mid")
        self.assertEqual(bloom_local.choose(ms[:1]), "big")
        self.assertEqual(bloom_local.choose(ms[3:]), "")

    def test_a_file_from_the_phone_stays_in_its_folder(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(Path, "home", lambda: Path(d)):
            for name in ("../../evil.exe", "C:\\Windows\\x.txt", "con", "a/b.txt", "..", ""):
                p = bloom_share.place_for(name)
                self.assertEqual(p.parent, Path(d) / "Downloads" / "From my phone")
                self.assertNotIn(p.name.lower(), ("con", "..", ""))
            bloom_share.place_for("a.txt").write_text("x")
            self.assertEqual(bloom_share.place_for("a.txt").name, "a (2).txt")


if __name__ == "__main__":
    unittest.main()
