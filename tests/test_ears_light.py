"""The wake-name check runs for everything said near the microphone: it stays light and private."""
import re
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

from assistant.voice_in import SR, Listener

ROOT = Path(__file__).resolve().parent.parent


class Model:
    def __init__(self, text):
        self.text, self.calls = text, []

    def transcribe(self, audio, **kw):
        self.calls.append(kw)
        return [NS(text=self.text)], NS()


def ears(main, bangla):
    ln = object.__new__(Listener)
    ln.main, ln.bangla = Model(main), Model(bangla)
    ln.langs, ln.wake_words = ["bn", "en"], ["fulato", "ফুলাতো"]
    return ln


class NameCheck(unittest.TestCase):
    audio = np.zeros(3 * SR, dtype="float32")

    def test_one_light_try_per_language(self):
        ln = ears("see you at the market", "কাল বাজারে যাব")
        self.assertFalse(ln.name_called(self.audio))
        self.assertEqual([len(ln.main.calls), len(ln.bangla.calls)], [1, 1])
        for kw in ln.main.calls + ln.bangla.calls:
            self.assertEqual(kw["temperature"], 0.0)  # Whisper's repeated tries took up to 13 seconds
            self.assertLessEqual(kw["max_new_tokens"], 200)

    def test_stops_at_the_first_language_with_the_name(self):
        ln = ears("Fulato, what time is it?", "")
        self.assertTrue(ln.name_called(self.audio))
        self.assertEqual(len(ln.bangla.calls), 0)
        self.assertTrue(ears("", "ফুলাতো, কয়টা বাজে").name_called(self.audio))

    def test_what_people_say_is_never_logged(self):
        for name in ("voice_in.py", "core.py"):
            for line in (ROOT / "assistant" / name).read_text(encoding="utf-8").splitlines():
                if re.search(r"log\.\w+\(.*(heard|wake name)", line):
                    self.assertNotIn("%r", line)


if __name__ == "__main__":
    unittest.main()
