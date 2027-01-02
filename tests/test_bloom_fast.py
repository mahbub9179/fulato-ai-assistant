"""Bloom without a second AI: names in any script, chats, steps in a row, several models at once."""
import threading
import time
import unittest
from unittest import mock

from assistant import bloom_fast, bloom_jobs, bloom_youtube, screen_pilot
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


class Fast(unittest.TestCase):
    def setUp(self):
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


class PlainWords(unittest.TestCase):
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


class Race(unittest.TestCase):
    def setUp(self):
        bloom_fast.SLOW.clear()

    def test_does_not_wait_for_a_silent_model(self):
        """Seen on the PC of the owner: three models, 25 seconds of silence each, one after the other."""
        hold = threading.Event()
        self.addCleanup(hold.set)
        t = time.monotonic()
        out = bloom_fast.race(["silent", "quick"], lambda m: hold.wait(10) and "" if m == "silent" else "click #1", head_start=0.2)
        self.assertEqual(out, ("click #1", "quick"))
        self.assertLess(time.monotonic() - t, 1.5)

    def test_the_next_one_at_once_when_one_fails(self):
        def ask(m):
            if m == "broken":
                raise OSError("no")
            return "ok"
        t = time.monotonic()
        self.assertEqual(bloom_fast.race(["broken", "good"], ask, head_start=5)[1], "good")
        self.assertLess(time.monotonic() - t, 1)
        asked = []
        bloom_fast.race(["broken", "good"], lambda m: asked.append(m) or "ok", head_start=5)
        self.assertEqual(asked, ["good"])  # the one that failed comes last for a while

    def test_stop_ends_the_waiting(self):
        board, hold = bloom_jobs.Board(), threading.Event()
        self.addCleanup(hold.set)
        job = board.start("do_on_screen", "x", lambda j: bloom_fast.race(["silent"], lambda m: hold.wait(10) and "x"))
        time.sleep(0.2)
        t = time.monotonic()
        job.stop.set()
        job.news(3)
        self.assertLess(time.monotonic() - t, 1)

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
