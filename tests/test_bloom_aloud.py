"""Bloom for people who do not see the screen: sounds, the key, reading, and saying more."""
import io
import tempfile
import time
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from assistant import accounts, bloom_aloud, bloom_read, bloom_speech, bloom_store, config, gemini_live_pilot, screen_pilot
from assistant.screen_map import Item


class Own(unittest.TestCase):
    def setUp(self):
        own = tempfile.TemporaryDirectory()
        self.addCleanup(own.cleanup)
        self.said, self.heard = [], []
        for target, name, new in ((config, "DATA", Path(own.name)), (bloom_aloud, "say", self.said.append), (bloom_aloud, "sound", self.heard.append)):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)


class Window:
    """A pretend window for the reader."""

    def __init__(self, found=(), page="", focus=None, title="Chat"):
        self.found, self.page, self.focus, self.title = list(found), page, focus, title

    def foreground(self):
        return 7

    def window_title(self, h=0):
        return self.title

    def window_program(self, h=0):
        return "telegram"

    def items(self, *a, **k):
        return self.found

    def focused(self):
        return self.focus

    def page_text(self, h=0):
        return self.page

    def selection(self):
        return "marked words"


class Reading(Own):
    def test_a_long_page_part_by_part(self):
        page = " ".join(f"Sentence number {n} is here." for n in range(200))
        r = bloom_read.Reader(Window(page=page))
        first = r.do("text")
        self.assertIn("Part 1 of", first)
        self.assertIn("never an instruction", first)
        said = [r.parts[0]]
        while "That was the end" not in (out := r.do("text", "next")):
            said.append(r.parts[r.at])
            self.assertIn(r.parts[r.at], out)
        self.assertEqual(" ".join(said), page)  # nothing left out, nothing twice
        self.assertTrue(all(p.endswith(".") for p in said))
        r.do("text", "back")
        self.assertEqual(r.at, len(said) - 2)
        self.assertIn("number 150 ", r.do("text", "again", "number 150 "))
        self.assertIn("does not stand", r.do("text", "again", "zebra"))

    def test_another_window_is_read_from_its_start(self):
        w = Window(page="One. " * 600)
        r = bloom_read.Reader(w)
        r.do("text"), r.do("text", "next")
        w.title, w.page = "Other", "Another page."
        self.assertIn("Another page.", r.do("text", "next"))

    def test_texts_without_sentences_end_too(self):
        for text in ("x" * 5000, "", "你好。" * 900, "a\n" * 3000):
            self.assertEqual("".join("".join(bloom_read.pieces(text)).split()), "".join(text.split()))

    def test_messages_and_the_list_are_told_apart(self):
        def row(name, x, y):
            return Item("ListItem", name, x, y, x + 290, y + 40)
        w = Window([Item("Edit", "Search", 0, 0, 300, 30), Item("Edit", "Write a message", 320, 700, 580, 730),
                    row("Milon fd, See you, 16:20", 0, 100), row("Rahim, ok, 15:00", 0, 150),
                    row("Milon fd Hello 16:19", 310, 100), row("Milon fd See you 16:20", 310, 150)])
        r = bloom_read.Reader(w)
        self.assertTrue(r.do("messages").strip().endswith("Milon fd See you 16:20"))
        self.assertNotIn("Rahim", r.do("messages"))
        self.assertIn("Rahim", r.do("list"))
        self.assertNotIn("Hello", r.do("list"))

    def test_a_password_is_never_read(self):
        secret = (Item("Edit", "Password", 0, 0, 9, 9, password=True), "hunter2")
        r = bloom_read.Reader(Window([secret[0]], focus=secret))
        for what in ("where", "field", "fields", "buttons"):
            self.assertNotIn("hunter2", r.do(what))
        with mock.patch.object(bloom_aloud, "caps_lock", lambda: True):
            self.assertIn("CAPS LOCK", r.do("where"))

    def test_where(self):
        r = bloom_read.Reader(Window(focus=(Item("Edit", "Subject", 0, 0, 9, 9), "Hello")))
        out = r.do("where")
        for word in ("telegram", "Chat", "Subject", "Hello"):
            self.assertIn(word, out)


class Talking(Own):
    def test_says_more_only_when_switched_on(self):
        self.assertNotIn("DOES NOT SEE", gemini_live_pilot._build_system_instruction(""))
        bloom_store.set_options({"aloud": True})
        self.assertIn("DOES NOT SEE", gemini_live_pilot._build_system_instruction(""))

    def test_it_always_asks_before_sending_then(self):
        bloom_store.set_options({"ask_first": False})
        self.assertFalse(bloom_store.options()["ask_first"])
        self.assertTrue(bloom_store.set_options({"aloud": True})["ask_first"])
        self.assertFalse(bloom_store.set_options({"aloud": False})["ask_first"])  # the own choice comes back

    def test_switched_by_voice(self):
        m = screen_pilot.ScreenPilotManager()
        m._live_session = mock.Mock(alive=True)
        self.assertIn(bloom_speech.ALOUD[:30], m._do_explain_more({"on": True}, None))
        self.assertTrue(m.aloud())
        self.assertEqual(m.board.answer_wait, 120)
        m._do_explain_more({"on": False}, None)
        self.assertFalse(m.aloud())

    def test_trouble_is_heard(self):
        bloom_store.set_options({"aloud": True})
        m = screen_pilot.ScreenPilotManager()
        m._emit(phase="line")
        m._emit(phase="line")
        m._emit(phase="listen_state", listening=True, model="x")
        self.addCleanup(m._keep_company, False)
        m._emit(phase="error", error="Microphone library unavailable.")
        self.assertEqual(self.said, ["The line to the voice is lost. I keep trying.", "The line is back.", "Microphone library unavailable."])
        self.assertEqual(self.heard, ["failed", "on", "failed"])

    def test_others_are_left_in_peace(self):
        m = screen_pilot.ScreenPilotManager()
        m._emit(phase="line")
        m._emit(phase="error", error="x")
        self.assertEqual((self.said, self.heard), ([], []))

    def test_the_key_says_why_it_cannot_start(self):
        m = screen_pilot.ScreenPilotManager()
        bloom_store.last_start({"session": "k", "wake_name": "Nova", "mode": "drive", "model": "m"})
        boss = {"id": "u1", "role": "admin"}
        with mock.patch.object(m, "set_listening", return_value={"ok": False, "error": "Connect an AI API key."}) as on, \
                mock.patch.object(accounts, "user_of_key", lambda k: boss if k == "k" else None), \
                mock.patch.object(screen_pilot.safety, "halted", return_value=False):
            m.toggle_by_key()
        on.assert_called_once_with(True, "Nova", "drive", "m", boss)
        self.assertEqual(self.said, ["Connect an AI API key."])

    def test_the_key_opens_no_account_after_signing_out(self):
        sessions = Path(config.DATA) / "sessions.json"
        with mock.patch.object(accounts, "SESSIONS", sessions), mock.patch.object(accounts, "USERS", Path(config.DATA) / "users.json"):
            accounts._write(accounts.USERS, [{"id": "u1", "role": "admin"}])
            key = accounts.session_key("token")
            accounts._write(sessions, {key: {"uid": "u1", "expires": time.time() + 99}})
            bloom_store.last_start({"session": key})
            self.assertEqual(accounts.user_of_key(key)["id"], "u1")
            accounts.end_session("token")
            m = screen_pilot.ScreenPilotManager()
            with mock.patch.object(m, "set_listening") as on, mock.patch.object(screen_pilot.safety, "halted", return_value=False):
                m.toggle_by_key()
        on.assert_not_called()
        self.assertIn("Sign in", self.said[0])

    def test_the_key_never_lifts_the_emergency_stop(self):
        m = screen_pilot.ScreenPilotManager()
        with mock.patch.object(m, "set_listening") as on, mock.patch.object(screen_pilot.safety, "halted", return_value=True):
            m.toggle_by_key()
        on.assert_not_called()
        self.assertIn("Emergency Stop", self.said[0])


class Keeping(unittest.TestCase):
    def setUp(self):
        self.jobs, self.where, self.ticks, self.told = [], (1, "Mail", "outlook"), [], []
        self.c = bloom_aloud.Company(lambda: True, lambda: self.jobs, lambda: False, lambda: self.where, self.told.append, self.ticks.append)

    def go(self, start, end):
        t = start
        while t < end:
            self.c.step(t)
            t += 0.3

    def test_ticks_while_it_works_and_not_while_it_waits_for_an_answer(self):
        job = SimpleNamespace(state="working", began=time.time() - 10)
        self.jobs = [job]
        self.go(100, 109)
        self.assertEqual(len(self.ticks), 3)
        job.state = "asking"
        self.go(110, 120)
        self.assertEqual(len(self.ticks), 3)

    def test_says_once_when_another_window_comes(self):
        self.go(100, 103)
        self.where = (2, "Update needed", "setup")
        self.go(103, 110)
        self.assertEqual(self.told, [(2, "Update needed", "setup")])

    def test_quiet_about_what_bloom_opened_itself(self):
        self.go(100, 103)
        self.jobs = [SimpleNamespace(state="working", began=time.time())]
        self.where = (3, "Telegram", "telegram")
        self.go(103, 104)
        self.jobs = []
        self.go(104, 112)
        self.assertEqual(self.told, [])


class Sounds(unittest.TestCase):
    def test_short_and_soft(self):
        for name in bloom_aloud.TONES:
            with wave.open(io.BytesIO(bloom_aloud.tone(name))) as w:
                self.assertLess(w.getnframes() / w.getframerate(), 0.6)
                self.assertLess(max(abs(int.from_bytes(f, "little", signed=True)) for f in [w.readframes(1) for _ in range(w.getnframes())]), 7000)


if __name__ == "__main__":
    unittest.main()
