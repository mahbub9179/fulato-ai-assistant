"""The quick sound buttons appear while another program plays on the PC; FULATO's own voice does not count."""
import os
import sys
import types
import unittest
from unittest import mock

from assistant import tools


def session(pid, peak):
    meter = types.SimpleNamespace(GetPeakValue=lambda: peak)
    return types.SimpleNamespace(ProcessId=pid, _ctl=types.SimpleNamespace(QueryInterface=lambda _: meter))


class Playing(unittest.TestCase):
    def playing(self, *sessions):
        fake = types.SimpleNamespace(AudioUtilities=types.SimpleNamespace(GetAllSessions=lambda: list(sessions)), IAudioMeterInformation=object)
        with mock.patch.dict(sys.modules, {"pycaw": types.SimpleNamespace(pycaw=fake), "pycaw.pycaw": fake}):
            return tools._playing()

    def test_only_another_program_that_makes_sound_counts(self):
        me = os.getpid()
        self.assertTrue(self.playing(session(me + 1, 0.0), session(me + 2, 0.3)))
        self.assertFalse(self.playing(session(me + 1, 0.0)))
        self.assertFalse(self.playing(session(me, 0.9)))  # FULATO speaks
        self.assertFalse(self.playing(session(0, 0.9)))  # the sounds of Windows itself
        self.assertFalse(self.playing())

    def test_a_pc_that_cannot_tell_still_answers(self):
        ev = types.SimpleNamespace(GetMasterVolumeLevelScalar=lambda: 0.4, GetMute=lambda: 1)
        with mock.patch.object(tools, "_volume", return_value=ev), mock.patch.object(tools, "_playing", side_effect=OSError("no device")):
            self.assertEqual(tools.audio_state(), {"volume": 40, "muted": True, "playing": False})


if __name__ == "__main__":
    unittest.main()
