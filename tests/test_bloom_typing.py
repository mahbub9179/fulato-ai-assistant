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
        self.program, self.title, self.text, self.readable, self.pressed, self.marked = program, title, text, readable, [], False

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
        if combo == "ctrl+a":
            self.marked = True
        if combo in ("delete", "backspace") and self.marked:
            self.text, self.marked = "", False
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

    LIST = "1. Think like a human\n2. Perform physical tasks\n3. Make own decisions\n4. Work without internet\n5. Feel sorry for mistakes\n6. Be creative"

    def test_a_long_text_is_reported_as_whole(self):
        """Bloom was told only the first 80 letters, took the rest for missing and wrote it again."""
        m = self.bloom()
        out = self.say(m, self.LIST)
        self.assertIn("WHOLE text, 6 lines", out)
        self.assertIn("6. Be creative", out)
        self.assertIn("do not write any part of it again", out)

    def test_no_part_of_a_list_is_written_again(self):
        m = self.bloom()
        self.say(m, self.LIST)
        self.assertIn("already", self.say(m, " Work without internet\n5. Feel sorry for mistakes\n6. Be creative"))
        self.assertIn("already", self.say(m, "2. Perform physical tasks"))
        self.assertEqual(self.k.text, self.LIST)

    def test_lines_that_came_one_by_one_do_not_come_back_together(self):
        m = self.bloom()
        for line in ("8. Feel sorry", "9. Keep secrets", "10. Be creative"):
            self.say(m, line, enter=True)
        self.assertIn("already", self.say(m, "9. Keep secrets\n10. Be creative"))

    def test_code_may_have_the_same_line_twice(self):
        m = self.bloom()
        for line in ("if a:", "    return None", "if b:"):
            self.say(m, line, enter=True)
        self.say(m, "    return None", enter=True)
        self.assertEqual(self.k.text.count("return None"), 2)

    def test_after_the_field_was_emptied_it_is_written_again(self):
        m = self.bloom()
        self.say(m, self.LIST)
        self.k.text = ""
        self.say(m, self.LIST[-60:])
        self.assertEqual(self.k.text, self.LIST[-60:])


    def test_bloom_knows_its_own_words(self):
        t = bloom_typing.Typing(lambda at: "", Keyboard(), Keyboard())
        t.wrote("1. One thing\n2. Another thing", False)
        t.wrote("and more", True)
        self.assertTrue(t.mine("1. One thing\r2. Another thing\rand more\r"))
        self.assertFalse(t.mine("Shopping for Friday\r1. One thing\r2. Another thing"))


class OnePiece(unittest.TestCase):
    def put(self, text, program="notepad", kind="Document", takes=True):
        k, out = Keyboard(program=program), []
        k.focused = lambda: (Item(kind, "", 0, 0, 9, 9), k.text)
        k.write = lambda t, soft=False, stop=None: out.append(("keys", t))

        class Paper:
            @staticmethod
            def paste(t):
                out.append(("paste", t))
                if takes:
                    k.text += t
        with mock.patch.object(bloom_typing.time, "sleep"):
            bloom_typing.put(text, False, None, k, k, Paper)
        return [o[0] for o in out]

    def test_which_way(self):
        self.assertEqual(self.put("1. one\n2. two"), ["paste"])
        self.assertEqual(self.put("Привет, мир"), ["paste"])
        self.assertEqual(self.put("song"), ["keys"])
        self.assertEqual(self.put("git commit -m 'x'", program="windowsterminal"), ["keys"])
        self.assertEqual(self.put("does not take it", takes=False), ["paste", "keys"])

    def test_letter_for_letter(self):
        code = "def f():\n    return 1\n\n\nprint(f())"
        self.assertTrue(bloom_typing.stands(code, "x\r\n" + code.replace("\n", "\r\n")))
        self.assertFalse(bloom_typing.stands(code, code.replace("    return", "return")))
        self.assertFalse(bloom_typing.stands("2. Perform", "2. rrrform"))
        self.assertTrue(bloom_typing.stands("a\nb", "a b"))

    def test_a_typed_step_keeps_quotes_and_spaces(self):
        for line, want in (('type "it\'s  a \\"test\\""', 'it\'s  a "test"'), ("type print('a', \"b\")", "print('a', \"b\")"), ('type "one\\ntwo"', "one\ntwo")):
            self.assertEqual(screen_pilot.parse_commands(line)[0].args["text"], want)


class Theirs(unittest.TestCase):
    """Bloom once marked everything in a document that was open already, and pressed Backspace."""

    def remove(self, answer, mine=False, name="Text editor"):
        from tests.test_bloom import Screen, work
        s, asked = Screen(), []
        s.marked = "Important words the person wrote a long time ago"
        s.focused = lambda: (Item("Document", name, 0, 0, 9, 9), s.marked)
        job = mock.Mock(ask=lambda q, key="": asked.append(q) or answer, notes=[])
        job.stop.is_set.return_value = False
        w = work(s, [], job)
        w.frame, w.w.mine, w.w.ask_first = w.w.capture(), lambda t: mine, False
        with mock.patch.object(w.w.hands, "check"):
            out = w._do(screen_pilot.PilotCommand("press", {"keys": "backspace"}, "x"))
            typed = w._do(screen_pilot.PilotCommand("type", {"text": "new words"}, "x"))
        return out, typed, s, asked

    def test_their_text_stays_without_a_yes(self):
        out, typed, s, asked = self.remove(False)
        self.assertIn("I did not remove it", out)
        self.assertIn("I did not remove it", typed)
        self.assertEqual((s.keys_, s.text, len(asked)), ([], "", 2))

    def test_a_yes_and_own_words(self):
        self.assertEqual(self.remove(True)[2].keys_, ["backspace"])
        out, _, s, asked = self.remove(False, mine=True)
        self.assertEqual((s.keys_, asked), (["backspace"], []))
        self.assertEqual(self.remove(False, name="Search")[3], [])


if __name__ == "__main__":
    unittest.main()
