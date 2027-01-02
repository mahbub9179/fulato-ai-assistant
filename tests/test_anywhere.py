"""FULATO in any program: what is taken, what is put back, and what must never happen. Windows itself is imitated."""
import json
import unittest
import urllib.error
import urllib.request

import numpy as np

from assistant import anywhere
from tests.page import PageTest


class Fake:
    """A desktop with one program in front."""

    def __init__(self, selected="", says=None, program="WINWORD.EXE", admin=False):
        self.selected, self.says, self.name, self.admin = selected, says, program, admin
        self.win, self.clip, self.count, self.typed, self.keys = 7, [(13, "what I copied")], 1, [], []

    def front(self): return self.win
    def program(self, h): return self.name
    def blocked(self): return self.admin
    def bring(self, h): self.win = h; return True
    def let_go(self): pass
    def selection(self): return self.says
    def clip_count(self): return self.count
    def clip_save(self): return list(self.clip)
    def clip_restore(self, kept): self.clip = list(kept)
    def clip_text(self): return dict(self.clip).get(13, "")
    def clip_set(self, t): self.clip = [(13, t)]; return True

    def chord(self, k):
        self.keys.append(k)
        if k == "c" and self.selected:
            self.clip, self.count = [(13, self.selected)], self.count + 1
        if k == "v":
            self.typed.append(self.clip_text())


class Asst:
    def __init__(self, **cfg):
        self.cfg, self.listener = cfg, None


class TestTake(unittest.TestCase):
    def make(self, win, **cfg):
        return anywhere.Anywhere(Asst(**cfg), win)

    def test_selected_text_is_taken_and_clipboard_is_as_before(self):
        w = Fake(selected="Helo wrld")
        a = self.make(w)
        a.grab()
        self.assertEqual((a.taken()["text"], a.taken()["app"], a.taken()["can_paste"]), ("Helo wrld", "Word", True))
        self.assertEqual(w.clip, [(13, "what I copied")])

    def test_program_that_says_it_itself_gets_no_keys(self):
        w = Fake(says="from accessibility")
        a = self.make(w)
        a.grab()
        self.assertEqual(a.taken()["text"], "from accessibility")
        self.assertEqual(w.keys, [])

    def test_nothing_selected(self):
        w = Fake()
        a = self.make(w)
        a.grab()
        self.assertEqual(a.taken()["text"], "")
        self.assertEqual(w.clip, [(13, "what I copied")], "old clipboard text is not taken for a selection")

    def test_a_terminal_never_gets_ctrl_c(self):
        w = Fake(selected="x", program="WindowsTerminal.exe")
        self.make(w).grab()
        self.assertEqual(w.keys, [])

    def test_administrator_program_and_switched_off(self):
        w = Fake(selected="x", admin=True)
        a = self.make(w)
        a.grab()
        self.assertEqual((a.taken()["text"], a.taken()["can_paste"], a.taken()["admin_app"]), ("", False, True))
        w = Fake(selected="x")
        a = self.make(w, anywhere=False)
        a.grab()
        self.assertEqual((w.keys, a.taken()["text"]), ([], ""))
        self.assertFalse(a.dictate())
        self.assertFalse(a.paste("y")["ok"])

    def test_shortcut_inside_fulato_keeps_the_first_program(self):
        w = Fake(selected="first")
        a = self.make(w)
        a.grab()
        w.win, w.name, w.selected = 9, "FULATO.exe", "other"
        a.grab()
        self.assertEqual(a.taken()["text"], "first")
        self.assertTrue(a.paste("answer")["ok"])
        self.assertEqual((w.win, w.typed, w.clip), (7, ["answer"], [(13, "what I copied")]))


class TestDictation(unittest.TestCase):
    def run_it(self, w, said, before_phrase=lambda i: None):
        a = anywhere.Anywhere(Asst(), w)
        words = iter(said)
        a._hear = lambda audio: next(words)

        def phrases(stop):
            for i in range(len(said)):
                before_phrase(i)
                yield np.zeros(10)
                import time
                time.sleep(0.45)
        a._phrases = phrases
        keep, anywhere._can_hear_online = anywhere._can_hear_online, lambda: True
        try:
            a.talk.update(on=True)
            a._dictation(7, a._stop)
        finally:
            anywhere._can_hear_online = keep
        return a

    def test_phrases_are_written_in_order(self):
        w = Fake()
        a = self.run_it(w, ["Hello there.", "", "How are you?"])
        self.assertEqual(w.typed, ["Hello there.", " How are you?"])
        self.assertEqual((a.talk["on"], a.talk["error"]), (False, ""))

    def test_never_into_another_window(self):
        w = Fake()
        a = self.run_it(w, ["one", "two"], lambda i: setattr(w, "win", 7 if i == 0 else 8))
        self.assertEqual(w.typed, ["one"])
        self.assertIn("Another window", a.talk["error"])

    def test_no_way_to_hear_is_said_plainly(self):
        keep, anywhere._can_hear_online = anywhere._can_hear_online, lambda: False
        try:
            a = anywhere.Anywhere(Asst(), Fake())
            a._dictation(7, a._stop)
        finally:
            anywhere._can_hear_online = keep
        self.assertIn("free Groq or Gemini key", a.talk["error"])

    def test_sound_is_cut_into_phrases(self):
        rng = np.random.default_rng(1)
        step = anywhere.FRAME / anywhere.SR
        part = lambda sec, loud: [rng.normal(0, loud, anywhere.FRAME).astype("float32") for _ in range(int(sec / step))]
        states = []
        out = list(anywhere.cut(iter(part(1, .001) + part(1.5, .08) + part(1.2, .001) + part(.05, .08) + part(1.2, .001) + part(2, .08) + part(20, .001)), states.append))
        self.assertEqual(len(out), 2, "a click is not a phrase")
        self.assertGreater(len(out[0]) / anywhere.SR, 1.5)
        self.assertIn("hearing", states)
        self.assertEqual(list(anywhere.cut(iter(part(30, .002)), states.append)), [])


class TestWhoMay(PageTest):
    def call(self, path, body=None, session=True, origin=None):
        h = {"Content-Type": "application/json", **({"X-Session": self.session} if session else {}), **({"Origin": origin} if origin else {})}
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", None if body is None else json.dumps(body).encode(), h)
        try:
            with urllib.request.urlopen(r, timeout=20) as x:
                return x.status, json.loads(x.read())
        except urllib.error.HTTPError as e:
            return e.code, {}

    def test_doors(self):
        self.assertEqual(self.call("/api/settings", {"anywhere": False})[0], 200)  # off, so the test never touches the real desktop
        self.assertEqual(self.call("/api/anywhere")[0], 200)
        self.assertEqual(self.call("/api/anywhere", session=False)[0], 401, "what was taken needs the owner's sign-in")
        self.assertEqual(self.call("/api/anywhere/paste", {"text": "x"}, session=False)[0], 401)
        self.assertEqual(self.call("/api/anywhere/grab", {}, session=False), (200, {"ok": True}))
        self.assertEqual(self.call("/api/anywhere/dictate", {}, session=False), (200, {"on": False}))
        for path in ("grab", "dictate", "paste"):
            self.assertIn(self.call("/api/anywhere/" + path, {"text": "x"}, session=False, origin="https://example.com")[0], (401, 403))


if __name__ == "__main__":
    unittest.main()
