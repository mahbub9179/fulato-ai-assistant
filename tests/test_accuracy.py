"""Unit tests for first-try comprehension, multilingual app normalization, and transient API retry."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from assistant import brain, gemini_live_pilot, providers, screen_pilot


class AccuracyUpgradeTests(unittest.TestCase):
    def test_normalize_app_name_and_multilingual_instant_commands(self):
        self.assertEqual(screen_pilot.normalize_app_name("ক্রোম"), "chrome")
        self.assertEqual(screen_pilot.normalize_app_name("chrome browser"), "chrome")
        self.assertEqual(screen_pilot.normalize_app_name("টেলিগ্রাম"), "telegram")
        self.assertEqual(screen_pilot.normalize_app_name("tg"), "telegram")
        self.assertEqual(screen_pilot.normalize_app_name("পাওয়ারশেল"), "powershell")
        self.assertEqual(screen_pilot.normalize_app_name("ইউটিউব"), "youtube")

        c1 = screen_pilot.try_instant_command("ক্রোম ওপেন করো")
        self.assertIsNotNone(c1)
        self.assertEqual(c1[0].op, "open_app")
        self.assertEqual(c1[0].args["app"], "chrome")

        c2 = screen_pilot.try_instant_command("টেলিগ্রাম খোলো")
        self.assertIsNotNone(c2)
        self.assertEqual(c2[0].op, "open_app")
        self.assertEqual(c2[0].args["app"], "telegram")

        c3 = screen_pilot.try_instant_command("ইউটিউব খোলো")
        self.assertIsNotNone(c3)
        self.assertEqual(c3[0].op, "open_url")
        self.assertIn("youtube.com", c3[0].args["url"])

        c4 = screen_pilot.try_instant_command("launch vs code")
        self.assertIsNotNone(c4)
        self.assertEqual(c4[0].op, "open_app")
        self.assertEqual(c4[0].args["app"], "vs code")

    def test_gemini_live_instruction_includes_first_try_comprehension(self):
        inst = gemini_live_pilot._build_system_instruction("")
        self.assertIn("FIRST-TRY COMPREHENSION", inst)
        self.assertIn("PHONETIC TOLERANCE", inst)

    def test_brain_loop_retries_once_on_transient_api_error(self):
        b = object.__new__(brain.Brain)
        b.cfg = {"pc_access": False, "allow_commands": False}
        b.acted = []
        b._tools = lambda online: []

        fake_msg = SimpleNamespace(tool_calls=None, content="Recovered cleanly!", raw={"role": "assistant", "content": "Recovered cleanly!"})
        calls = {"n": 0}

        def flaky_chat(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("HTTP 503 temporarily unavailable")
            return SimpleNamespace(message=fake_msg)

        with patch.object(providers, "is_api_model", return_value=True), \
             patch.object(providers, "chat", side_effect=flaky_chat), \
             patch("assistant.brain.time.sleep", return_value=None):
            out = b._loop([{"role": "user", "content": "hello"}], "api:abc/gemini-3", online=True, ground=False)

        self.assertEqual(out, "Recovered cleanly!")
        self.assertEqual(calls["n"], 2)


if __name__ == "__main__":
    unittest.main()
