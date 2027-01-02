"""A correction replaces the wrong text, and nothing is written twice."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assistant import bloom_typing, config, screen_pilot
from assistant.screen_map import Item


class Keyboard:
    """A pretend field that the keys really change."""

    def __init__(self, program="notepad", title="Untitled", text="", readable=True):
        self.program, self.title, self.text, self.readable, self.pressed = program, title, text, readable, []

    def foreground(self):
        return 5

    def window_program(self, h=0):
        return self.program

    def window_title(self, h=0):
        return self.title

    def focused(self):
        return (Item("Edit", "Text", 0, 0, 9, 9), self.text) if self.readable else None

    def keys(self, combo):
        self.pressed.append(combo)
        if combo == "esc":
            self.text = ""
        if combo == "enter":
            self.text = "" if self.program == "windowsterminal" else self.text + "\n"

    def _send_keys(self, units):
        for vk, _s, up in units:
            if vk == 8 and not up:
                self.text = self.text[:-1]


class Way(unittest.TestCase):
    """type_text from the call of the voice to the field."""

    def setUp(self):
        own = tempfile.TemporaryDirectory()
        self.addCleanup(own.cleanup)
        for t, n, v in ((config, "DATA", Path(own.name)), (screen_pilot, "_foreground_is_elevated", lambda: False)):
            p = mock.patch.object(t, n, v)
            p.start()
            self.addCleanup(p.stop)
        self.now = 100.0
        self.words = []

    def bloom(self, **k):
        self.k = k = Keyboard(**k)
        m = screen_pilot.ScreenPilotManager()
        m.typing = bloom_typing.Typing(lambda t: "".join(w for at, w in self.words if at > t), k, k, lambda: self.now)

        def direct(name, cmds, done):
            for c in cmds:
                if c.op == "type":
                    k.text += c.args["text"]
                else:
                    k.keys(c.args["keys"])
            return done
        m._direct = direct
        return m

    def say(self, m, text, how="add", enter=False, later=1.0):
        self.now += later
        with mock.patch.object(screen_pilot, "evaluate_safety", lambda c, mode: ("allow", "")):
            return m._run_live_tool("type_text", {"text": text, "how": how, "press_enter": enter})

    def test_the_order_of_the_evening(self):
        """Write cd: heard 3D, corrected, and the calls came twice."""
        m = self.bloom(program="windowsterminal", title="powershell.exe", readable=False)
        self.say(m, "3D")
        self.assertEqual(self.k.text, "cd")
        self.say(m, "cd", "instead", later=5)
        self.say(m, "cd", later=0.7)
        self.assertEqual(self.k.text, "cd")
        self.say(m, "mahbub", "instead")
        self.assertIn("already", self.say(m, "mahbub", later=1.9))
        self.assertEqual(self.k.text, "mahbub")

    def test_the_same_command_is_not_run_twice(self):
        m = self.bloom(program="windowsterminal", title="powershell.exe", readable=False)
        self.say(m, "mahbub", enter=True)
        self.say(m, "mahbub", enter=True, later=1.9)
        m.typing.touched()
        self.say(m, "mahbub", enter=True, later=3)
        self.assertEqual(self.k.pressed, ["enter"])

    def test_written_first_and_run_after(self):
        m = self.bloom(program="windowsterminal", title="powershell.exe", readable=False)
        self.say(m, "dir")
        self.say(m, "dir", enter=True)
        self.assertEqual(self.k.pressed, ["enter"])
        self.assertIn("already", self.say(m, "dir", enter=True))

    def test_only_the_wrong_words_go(self):
        m = self.bloom(text="Dear Sam, ")
        self.say(m, "see you Monday")
        self.say(m, "see you Tuesday", "instead")
        self.assertEqual(self.k.text, "Dear Sam, see you Tuesday")

    def test_after_enter_in_a_document(self):
        m = self.bloom(text="One\n")
        self.say(m, "Too", enter=True)
        self.say(m, "Two", "instead")
        self.assertEqual(self.k.text, "One\nTwo")

    def test_every_script(self):
        for a, b in (("Привет", "Пока"), ("你好", "再见"), ("مرحبا", "شكرا"), ("हाय", "नमस्ते")):
            m = self.bloom(text="x ")
            self.say(m, a)
            self.say(m, b, "instead")
            self.assertEqual(self.k.text, "x " + b)

    def test_nothing_of_the_person_is_removed(self):
        m = self.bloom()
        self.say(m, "hello")
        self.k.text = "hello and my own words"
        self.assertIn("NOT DONE", self.say(m, "hi", "instead"))
        self.assertEqual(self.k.text, "hello and my own words")
        m = self.bloom(text="theirs")
        self.assertIn("NOT DONE", self.say(m, "hi", "instead"))
        self.assertEqual(self.k.text, "theirs")

    def test_a_sent_message_is_left_alone(self):
        m = self.bloom()
        self.say(m, "helo", enter=True)
        self.k.text = ""
        self.say(m, "hello", "instead")
        self.assertEqual(self.k.text, "hello")

    def test_again_when_the_person_wants_it_twice(self):
        m = self.bloom()
        self.say(m, "ha")
        self.say(m, "ha", "again")
        self.assertEqual(self.k.text, "haha")
        self.words = [(self.now + 10, "write ha once more")]
        self.say(m, "ha", later=12)
        self.assertEqual(self.k.text, "hahaha")

    def test_3d_stays_3d_elsewhere(self):
        m = self.bloom()
        self.say(m, "3D")
        self.assertEqual(self.k.text, "3D")

    def test_ctrl_u_empties_the_line_of_powershell(self):
        m = self.bloom(program="windowsterminal", title="powershell.exe", text="wrong", readable=False)
        m._run_live_tool("press_key", {"keys": "ctrl+u"})
        self.assertEqual(self.k.text, "")


if __name__ == "__main__":
    unittest.main()
