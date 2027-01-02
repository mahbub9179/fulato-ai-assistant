"""Talking over a spoken answer: a person stops it, FULATO's own voice in the microphone does not, and their words are kept."""
import importlib.util
import queue
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from assistant import voice_in

SAID = "The weather in Dhaka today is sunny with a high of thirty degrees and light wind from the south."


def listener(heard=()):
    L = voice_in.Listener.__new__(voice_in.Listener)
    L.cfg = {"listen": {"vad_threshold": 0.5}}
    L.wake_words = ["fulato", "mahbub"]
    L._q, L._gq, L._carry, L._epoch = queue.Queue(), None, [], 0
    L._muted, L._off = threading.Event(), threading.Event()
    L._guard_vad = lambda t, sr: SimpleNamespace(item=lambda: 1.0 if float(t.abs().max()) > 0.1 else 0.0)
    L._guard_vad.reset_states = lambda: None
    texts = list(heard)
    L._overheard = lambda audio, said: texts.pop(0) if texts else ""
    return L


def frames(L, n, loud=True):
    for _ in range(n):
        L._callback(np.full((voice_in.FRAME, 1), 0.5 if loud else 0.0, np.float32), 0, 0, 0)


class Person(unittest.TestCase):
    def test_who_is_talking(self):
        L = listener()
        for own in ("the weather in dhaka today is sunny", "light wind from the self", "thirty degrees", "", "thank you."):
            self.assertFalse(L.is_person(own, SAID), own)
        for person in ("stop", "please stop", "what about tomorrow then", "mahbub", "থামো", "আমার কথা শোনো আগে"):
            self.assertTrue(L.is_person(person, SAID), person)
        self.assertFalse(L.is_person("okay", SAID))  # one word from somebody in the room is not enough

    def test_only_stop(self):
        L = listener()
        self.assertTrue(L.only_stop("Stop.") and L.only_stop("থামো") and L.only_stop("please stop"))
        self.assertFalse(L.only_stop("stop the music") or L.only_stop("what is the time"))


class Guard(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("torch"), "needs PyTorch, which only a full install has")
    def test_person_stops_it_and_the_words_are_kept(self):
        L, stopped = listener(["what about tomorrow", "what about tomorrow then please"]), threading.Event()
        L.mute(guard=(lambda: SAID, stopped.set))
        frames(L, 70)
        self.assertTrue(stopped.wait(30))  # PyTorch is loaded first, which takes a while on a busy computer
        time.sleep(0.05)
        frames(L, 5)
        L.unmute()
        self.assertGreaterEqual(L._q.qsize(), 30)

    def test_own_voice_does_not(self):
        L, stopped = listener(["the weather in dhaka", "today is sunny with a high"]), threading.Event()
        L.mute(guard=(lambda: SAID, stopped.set))
        frames(L, 60)
        frames(L, 30, loud=False)
        self.assertFalse(stopped.wait(0.5))
        L.unmute()
        self.assertEqual(L._q.qsize(), 0)

    def test_off(self):
        L = listener()
        L.mute()
        frames(L, 5)
        L.unmute()
        self.assertEqual((L._q.qsize(), L._gq), (0, None))


class Speaker(unittest.TestCase):
    def test_stop_is_immediate(self):
        from assistant import voice_out
        s = voice_out.Speaker.__new__(voice_out.Speaker)
        s._stop, s._playing, s.saying, s.interrupted, s.listener = threading.Event(), threading.Event(), "", None, None
        s.synth = lambda p, online: (np.zeros(10, np.float32), 24000)
        heard, gone = threading.Event(), threading.Event()

        def play(*_):
            gone.clear()
            heard.set()
        sd = SimpleNamespace(play=play, wait=lambda: gone.wait(60), stop=gone.set)
        with mock.patch.dict("sys.modules", sounddevice=sd):
            th = threading.Thread(target=s._speak, args=(iter(["one", "two", "three"]), False))
            th.start()
            self.assertTrue(heard.wait(30))
            s.stop()
            self.assertTrue(gone.is_set(), "the sound goes on after stop")  # no clock: a busy computer is slow, not wrong
            th.join(30)
        self.assertFalse(th.is_alive())
        self.assertEqual(s.saying.strip(), "one")


if __name__ == "__main__":
    unittest.main()
