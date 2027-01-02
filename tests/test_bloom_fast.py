"""Bloom without a second AI: names in any script, chats, steps in a row, several models at once."""
import asyncio
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from assistant import bloom_fast, bloom_jobs, bloom_store, bloom_voice, bloom_youtube, config, gemini_live_pilot, screen_pilot
from assistant.screen_map import Item
from tests.test_bloom import Screen, button, work


def command(op, args):
    return screen_pilot.PilotCommand(op, args, op)


class ChatWindow(Screen):
    """A chat program: a search field, rows of chats, a message field once a chat is open."""

    def __init__(self, *people, hidden=()):
        super().__init__()
        self.people, self.hidden, self.query, self.open, self.field, self.sent = list(people), list(hidden), "", "", "", []
        self.draft, self.title, self.program = "", "Telegram", "telegram"

    def items(self, *a):
        shown = [p for p in self.people + (self.hidden if self.query else []) if self.query.lower() in p.lower()]
        out = [Item("Edit", "Search", -990, 10, -700, 40)]
        for n, p in enumerate(shown):
            y = 60 + n * 60
            out += [Item("ListItem", f"{p}, see you at 5, 16:20", -990, y, -700, y + 55), Item("DataItem", p, -950, y + 5, -800, y + 25)]
        if self.open:
            out += [Item("Edit", "Write a message...", -690, 700, -20, 740)]
        return out

    def clicked(self, x, y):
        hit = [i for i in self.items() if i.holds(x, y)]
        self.version += 1
        if hit and hit[0].kind == "Edit":
            self.field = "search" if hit[0].name == "Search" else "message"
        elif hit:
            self.open, self.field = next(i.name for i in hit if i.kind == "DataItem" or i is hit[-1]).split(",")[0], "message"

    def focused(self):
        if self.field == "search":
            return Item("Edit", "Search", 0, 0, 1, 1), self.query
        if self.field == "message":
            return Item("Edit", "Write a message...", 0, 0, 1, 1), self.draft
        return None

    def write(self, text, chat):
        self.version += 1
        if self.field == "search":
            self.query += text
        else:
            self.draft = text

    def keys(self, k):
        self.version += 1
        if k == "backspace" and self.field == "search":
            self.query = self.query[:-1]  # one that does not know Ctrl+A
        if k == "enter" and self.draft:
            self.sent.append((self.open, self.draft))
            self.draft = ""


class Own(unittest.TestCase):
    def setUp(self):
        own = tempfile.TemporaryDirectory()  # never the names and history of the person on this PC
        self.addCleanup(own.cleanup)
        p = mock.patch.object(config, "DATA", Path(own.name))
        p.start()
        self.addCleanup(p.stop)


class Fast(Own):
    def setUp(self):
        super().setUp()
        self.board = bloom_jobs.Board()

    def chat(self, s, do, yes=True, app="telegram"):
        def go(job):
            w = work(s, [], job)
            steps = bloom_fast.Steps(w, command, w.w.capture, wait=0.3)
            return do(bloom_fast.Chat(steps, app, lambda a: setattr(s, "program", a)))
        job = self.board.start("message_person", "x", go)
        kind, text = job.news(8)
        asked = ""
        if kind == "ask":
            asked = text
            self.assertEqual(s.sent, [])
            self.board.answer(yes)
            kind, text = job.news(8)
        self.assertEqual(kind, "end", text)
        return asked, text

    def test_the_same_name_in_another_script(self):
        for said, there in (("মিলন", "Milon fd"), ("Иван", "Ivan"), ("राहुल", "Rahul"), ("محمد", "Mohammad"), ("Shakib", "Sakib Khan"), ("তাওসিফ", "Tawsif")):
            self.assertGreater(bloom_fast.score(said, there), 0, (said, there))
        for said, there in (("Milon", "Mahbub"), ("Sam", "Rahim"), ("Milon", "See Milon at 5"), ("", "Sam"), ("李", "王")):
            self.assertEqual(bloom_fast.score(said, there), 0, (said, there))

    def test_writes_to_a_person_and_asks_with_name_and_text(self):
        s = ChatWindow("Rahim", "Milon fd", "Work group")
        asked, out = self.chat(s, lambda c: (lambda r: c.write(r[1], "I am coming a bit later"))(c.open("মিলন")))
        self.assertIn("Milon fd", asked)
        self.assertIn("I am coming a bit later", asked)
        self.assertEqual(s.sent, [("Milon fd", "I am coming a bit later")])
        self.assertIn("Sent to Milon fd", out)

    def test_a_no_sends_nothing(self):
        s = ChatWindow("Milon fd")
        _, out = self.chat(s, lambda c: (lambda r: c.write(r[1], "hi"))(c.open("Milon")), yes=False)
        self.assertEqual(s.sent, [])
        self.assertIn("did not send", out)

    def test_looks_for_a_chat_that_is_not_in_the_list(self):
        s = ChatWindow("Rahim", hidden=["Milon fd"])
        _, out = self.chat(s, lambda c: str(c.open("Mylon", "Milon")))
        self.assertEqual(s.open, "Milon fd", out)

    def test_finds_a_name_that_is_spelled_differently_there(self):
        s = ChatWindow("Rahim", hidden=["Milon fd"])
        _, out = self.chat(s, lambda c: str(c.open("মিলন", "Milan")))
        self.assertEqual(s.open, "Milon fd", out)

    def test_a_name_heard_a_little_wrong_is_pressed_without_a_search(self):
        """Seen on the PC of the owner: heard "Arbbe Malaysia", on the screen stood "Rabbe Malaysia", and Bloom searched."""
        for said in ("Arbbe Malaysia", "Rabbi Malaysia", "আরব্বে মালয়েশিয়া", "Malaysia Rabbe"):
            s = ChatWindow("Shuttler Rabbi", "Rabbe Malaysia", "Milon fd")
            s.write = lambda *a: self.fail("it searched")
            _, out = self.chat(s, lambda c, said=said: str(c.open(said)))
            self.assertEqual(s.open, "Rabbe Malaysia", (said, out))

    def test_near_is_not_just_anybody(self):
        for said, there in (("Rahim", "Karim"), ("Rabbe Malaysia", "Shuttler Rabbi"), ("Sara", "Sakib"), ("Milon", "Mahbub")):
            self.assertEqual(bloom_fast.near(said, there), 0, (said, there))

    def test_messages_and_kinds_are_not_names(self):
        def row(kind, name, x, y, x2):
            return Item(kind, name, x, y, x2, y + 50)
        found = [Item("Edit", "Search", 0, 0, 300, 30), Item("Edit", "Write a message...", 400, 700, 800, 730),
                 row("ListItem", "BotFather Done! at 12:10", 310, 100, 900), row("DataItem", "BotFather", 310, 100, 900),
                 row("ListItem", "Bot, BotFather, Verified, Success", 0, 200, 300), row("DataItem", "Bot", 0, 200, 300),
                 row("DataItem", "BotFather", 0, 200, 300)]
        self.assertEqual([(n, i.left) for n, i in bloom_fast.rows(["BotFather"], found)], [("BotFather", 0)])

    def test_searches_for_the_right_name_when_it_is_known(self):
        bloom_store.learn_names(["Rabbe Malaysia", "Milon fd"])
        s, typed = ChatWindow("Rahim", hidden=["Rabbe Malaysia"]), []
        real = s.write
        s.write = lambda text, chat: (typed.append(text), real(text, chat))
        _, out = self.chat(s, lambda c: str(c.open("Arbbe Malaysia")))
        self.assertEqual((s.open, typed), ("Rabbe Malaysia", ["Rabbe Malaysia"]), out)

    def test_finds_by_the_word_that_was_heard_right(self):
        s = ChatWindow("Rahim", hidden=["Rabbe Malaysia"])
        _, out = self.chat(s, lambda c: str(c.open("Arbbe Malaysia")))
        self.assertEqual(s.open, "Rabbe Malaysia", out)

    def test_the_voice_knows_the_names_only_when_it_may_see(self):
        bloom_store.learn_names(["Rabbe Malaysia"])
        self.assertIn("Rabbe Malaysia", gemini_live_pilot._build_system_instruction(""))
        bloom_store.set_options({"see": False})
        self.assertNotIn("Rabbe Malaysia", gemini_live_pilot._build_system_instruction(""))
        bloom_store.clear()
        self.assertEqual(bloom_store.known_names(), [])

    def test_two_with_that_name_are_asked_about(self):
        s = ChatWindow("Milon fd", "Milon Khan")
        _, out = self.chat(s, lambda c: str(c.open("Milon")))
        self.assertIn("several", out)
        self.assertEqual(s.open, "")
        _, out = self.chat(s, lambda c: str(c.open("Milon Khan")))
        self.assertEqual(s.open, "Milon Khan")

    def test_nobody_with_that_name(self):
        s = ChatWindow("Rahim")
        _, out = self.chat(s, lambda c: str(c.open("Zubair")))
        self.assertIn("no chat called", out)
        self.assertEqual(s.query, "")
        self.assertEqual(s.open, "")

    def test_keeps_an_unsent_text_of_the_person(self):
        s = ChatWindow("Milon fd")
        s.draft = "half a thought"
        _, out = self.chat(s, lambda c: (lambda r: c.write(r[1], "hi"))(c.open("Milon")))
        self.assertIn("already an unsent text", out)
        self.assertEqual(s.draft, "half a thought")

    def steps(self, s, text):
        def go(job):
            w = work(s, [], job)
            return str(bloom_fast.Steps(w, command, w.w.capture, wait=0.3).run(bloom_fast.steps_of(text, screen_pilot.parse_commands, command)))
        return self.board.run("do_steps", "x", go)

    def test_steps_in_a_row_by_name(self):
        s = Screen(button("File", -900, 10), button("Export", -700, 100))
        s.live = {"File", "Export"}
        out = self.steps(s, '1. click "File"\nclick "Exportar | Export"\npress ctrl+s')
        self.assertEqual((s.pressed, s.keys_), (["File", "Export"], ["ctrl+s"]), out)

    def test_steps_end_where_something_is_missing(self):
        s = Screen(button("File", -900, 10))
        s.live = {"File"}
        out = self.steps(s, 'click "File"\nclick "Render"\npress enter')
        self.assertIn("Render", out)
        self.assertIn("False", out)
        self.assertEqual(s.keys_, [])

    def test_steps_also_ask_before_they_delete(self):
        s = Screen(button("Delete", -900, 10))
        job = self.board.start("do_steps", "x", lambda j: self._run(s, j, 'click "Delete"'))
        self.assertEqual(job.news(5)[0], "ask")
        self.board.answer(False)
        job.news(5)
        self.assertEqual(s.pressed, [])

    def _run(self, s, job, text):
        w = work(s, [], job)
        return str(bloom_fast.Steps(w, command, w.w.capture, wait=0.3).run(bloom_fast.steps_of(text, screen_pilot.parse_commands, command)))

    def test_says_what_is_on_the_screen_but_never_a_password_field(self):
        s = Screen(button("Save", -700, 100), Item("Edit", "secret", -700, 200, -600, 220, password=True))
        text = bloom_fast.seen(s)
        self.assertIn("Save", text)
        self.assertNotIn("secret", text)


class PlainWords(Own):
    """The orders the voice really gave on the PC of the owner."""

    def steps(self, text):
        return [(c.op, c.args["name"]) for c in bloom_fast.plain_steps(text, command)]

    def test_understood(self):
        for text, want in (
                ("Click on the BotFather chat item in the list.", [("click", "BotFather")]),
                ("In the Telegram search bar, type Milan and select Milan's contact", [("seek", "Milan")]),
                ("Click on the search bar in Telegram, type BotFather, and click on the BotFather chat.", [("seek", "BotFather")]),
                ("Click the Settings button", [("click", "Settings")]), ('Click "Save as"', [("click", "Save as")]),
                ("Click File, then click Export", [("click", "File"), ("click", "Export")])):
            self.assertEqual(self.steps(text), want, text)

    def test_the_rest_is_left_to_something_that_sees(self):
        for text in ("Click the Telegram search bar and type Milan", "Drag the clip to the second track", "Click the first result",
                     "Click the red car in the picture of the street at night", "Write an email to Sam and send it", "", "Click it"):
            self.assertEqual(self.steps(text), [], text)

    def test_seek_opens_the_chat(self):
        s = ChatWindow("Rahim", hidden=["Milon fd"])
        board = bloom_jobs.Board()

        def go(job):
            st = bloom_fast.Steps(work(s, [], job), command, lambda: work(s, [], job).w.capture(), wait=0.3)
            return str(st.run(bloom_fast.plain_steps("In the Telegram search bar, type Milan and select Milan's contact", command)))
        out = board.run("do_on_screen", "x", go)
        self.assertEqual(s.open, "Milon fd", out)


class Again(Own):
    def test_the_same_call_again_does_not_start_over(self):
        """Seen on the PC of the owner: ten calls in fifteen seconds, each ended the one before it."""
        m, n = screen_pilot.ScreenPilotManager(), []
        m._apply_user_ctx = lambda *a: None

        def tool(name, args):
            n.append(name)
            time.sleep(0.5)
            return "opened"
        m._tool = tool
        out = []
        calls = [("open_chat", {"app": "telegram", "person": "Arbbe Malaysia"}), ("click_on", {"name": "Rabbe Malaysia"}),
                 ("open_chat", {"app": "telegram", "person": "Arbbe Malaysia"})]
        ts = [threading.Thread(target=lambda c=c: out.append(m._live_call(*c))) for c in calls]
        for t in ts:
            t.start()
            time.sleep(0.1)
        for t in ts:
            t.join(5)
        self.assertEqual((n, len(out)), (["open_chat"], 3))
        self.assertTrue(all("opened" in o for o in out), out)


class Together(Own):
    """Seen on the PC of the owner: a click and a text came together, the text ended the click and went somewhere else."""

    def talk(self, tool):
        sent, calls = [], [{"id": "1", "name": "click_on", "args": {"name": "Write a message"}},
                           {"id": "2", "name": "type_text", "args": {"text": "hi", "press_enter": True}}]
        live = gemini_live_pilot.GeminiLiveSession("k", "", lambda **k: None, tool)

        class WS:
            def __init__(self):
                self.q = asyncio.Queue()

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def send(self, raw):
                m = json.loads(raw)
                if "setup" in m:
                    await self.q.put({"setupComplete": {}})
                    for c in calls:
                        await self.q.put({"toolCall": {"functionCalls": [c]}})
                elif "toolResponse" in m:
                    sent.extend(m["toolResponse"]["functionResponses"])
                    if len(sent) == 2:
                        live._stop_ev.set()

            async def recv(self):
                return json.dumps(await self.q.get())
        mic = mock.MagicMock()
        with mock.patch("websockets.connect", lambda *a, **k: WS()), mock.patch("sounddevice.InputStream", mic):
            asyncio.run(asyncio.wait_for(live._run_once(gemini_live_pilot.LIVE_MODELS[0]), 10))
        return {r["id"]: r["response"]["result"] for r in sent}

    def test_one_after_the_other(self):
        did = []

        def tool(name, args):
            time.sleep(0.3 if name == "click_on" else 0)
            did.append(name)
            return "ok"
        self.talk(tool)
        self.assertEqual(did, ["click_on", "type_text"])

    def test_nothing_is_typed_when_the_click_did_not_work(self):
        did = []
        out = self.talk(lambda name, args: did.append(name) or 'STOPPED, not finished. Step 1: "Write a message" is not in the window.')
        self.assertEqual(did, ["click_on"])
        self.assertIn("NOT DONE", out["2"])


class Microphone(unittest.TestCase):
    """What reaches the model has to be the voice itself, only louder."""

    def run_it(self, loud, noise=0.0008, seconds=6):
        rng, n = np.random.default_rng(1), 640
        t = np.arange(16000 * seconds) / 16000
        words = (np.sin(2 * np.pi * 2.5 * t) > -0.3) * (t > 1)  # syllables after a second of silence
        x = (loud * words * (np.sin(2 * np.pi * 180 * t) + 0.5 * np.sin(2 * np.pi * 900 * t)) + rng.normal(0, noise, len(t))).astype(np.float32)
        mic, out = bloom_voice.MicLevel(), []
        for i in range(0, len(x), n):
            b = x[i:i + n]
            mic.learn(float(np.sqrt(np.mean(b * b))))
            out.append(mic.apply(b))
        return x, np.concatenate(out), mic

    def wrong(self, x, y):
        """How much of the last three seconds is not simply a louder copy."""
        a, b = x[-48000:], y[-48000:]
        k = float(a @ b) / float(a @ a)
        return float(np.sqrt(np.mean((b - k * a) ** 2) / np.mean(b * b))), k

    def test_a_quiet_voice_gets_louder_and_stays_the_same(self):
        bad, k = self.wrong(*self.run_it(0.015)[:2])
        self.assertGreater(k, 3)
        self.assertLess(bad, 0.03)

    def test_a_loud_voice_is_left_alone(self):
        x, y, _ = self.run_it(0.5)
        bad, k = self.wrong(x, y)
        self.assertAlmostEqual(k, 1, delta=0.02)
        self.assertLess(bad, 0.01)

    def test_a_long_sentence_is_not_noise(self):
        _, _, mic = self.run_it(0.1, seconds=20)
        self.assertLess(mic.noise, 0.003)
        self.assertTrue(mic.hears(0.05))


class Race(unittest.TestCase):
    def setUp(self):
        bloom_fast.SLOW.clear()

    def test_does_not_wait_for_a_silent_model(self):
        """Seen on the PC of the owner: three models, 25 seconds of silence each, one after the other."""
        hold = threading.Event()
        self.addCleanup(hold.set)
        t = time.monotonic()
        out = bloom_fast.race(["silent", "quick"], lambda m: hold.wait(60) and "" if m == "silent" else "click #1", head_start=0.2)
        self.assertEqual(out, ("click #1", "quick"))
        self.assertLess(time.monotonic() - t, 20)

    def test_the_next_one_at_once_when_one_fails(self):
        def ask(m):
            if m == "broken":
                raise OSError("no")
            return "ok"
        t = time.monotonic()
        self.assertEqual(bloom_fast.race(["broken", "good"], ask, head_start=60)[1], "good")
        self.assertLess(time.monotonic() - t, 20)
        asked = []
        bloom_fast.race(["broken", "good"], lambda m: asked.append(m) or "ok", head_start=5)
        self.assertEqual(asked, ["good"])  # the one that failed comes last for a while

    def test_stop_ends_the_waiting(self):
        board, hold = bloom_jobs.Board(), threading.Event()
        self.addCleanup(hold.set)
        job = board.start("do_on_screen", "x", lambda j: bloom_fast.race(["silent"], lambda m: hold.wait(60) and "x"))
        time.sleep(0.2)
        t = time.monotonic()
        job.stop.set()
        job.news(60)
        self.assertLess(time.monotonic() - t, 20)

    def test_all_silent_is_said(self):
        with self.assertRaises(RuntimeError):
            bloom_fast.race(["a", "b"], lambda m: "", head_start=0.1)


class YouTube(unittest.TestCase):
    PAGE = ('<script>var ytInitialData = {"m":{"channelMetadataRenderer":{"title":"My Channel"}},"v":[%s]};</script>' % ",".join(
        '{"lockupViewModel":{"contentId":"%s","metadata":{"lockupMetadataViewModel":{"title":{"content":"%s"},"metadata":{"x":{"metadataRows":'
        '[{"metadataParts":[{"text":{"content":"%s"}},{"text":{"content":"2d ago"}}]}]}}}}}}' % v
        for v in (("aaaaaaaaaaa", "First", "1.2K views"), ("bbbbbbbbbbb", "Best", "3M views"), ("ccccccccccc", "Small", "987 views"))))

    def test_most_viewed_first(self):
        with mock.patch.object(bloom_youtube.requests, "get", return_value=mock.Mock(ok=True, text=self.PAGE)) as get:
            d = bloom_youtube.most_viewed("@mine")
        self.assertEqual([(v["title"], v["views"]) for v in d["videos"]], [("Best", 3_000_000), ("First", 1200), ("Small", 987)])
        self.assertEqual((d["channel"], get.call_args[0][0]), ("My Channel", "https://www.youtube.com/@mine/videos"))

    def test_only_pages_of_youtube(self):
        with mock.patch.object(bloom_youtube.requests, "get", return_value=mock.Mock(ok=True, text="")) as get:
            self.assertEqual(bloom_youtube.channel_page("http://127.0.0.1/@x"), "")
        self.assertTrue(get.call_args[0][0].startswith("https://www.youtube.com/results"))


if __name__ == "__main__":
    unittest.main()
