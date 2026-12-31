"""Unit tests for Task T8: Proactive Daily Briefing & Scheduled Routines."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import briefing, config, planner


class BriefingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.p_cfg = patch.object(config, "DATA", self.data_dir)
        self.p_cfg.start()

    def tearDown(self):
        self.p_cfg.stop()
        self._tmp.cleanup()

    def test_quiet_hours_overnight_and_daytime(self):
        self.assertTrue(briefing.in_quiet_hours(23, 22, 7))
        self.assertTrue(briefing.in_quiet_hours(6, 22, 7))
        self.assertFalse(briefing.in_quiet_hours(7, 22, 7))
        self.assertFalse(briefing.in_quiet_hours(15, 22, 7))
        self.assertTrue(briefing.in_quiet_hours(13, 12, 14))
        self.assertFalse(briefing.in_quiet_hours(15, 12, 14))

    def test_templates_toggle_prefs_redaction_and_isolation(self):
        st = briefing.get_state("user-a")
        self.assertEqual(len(st["routines"]), 4)
        self.assertFalse(st["prefs"]["voice_briefing"])

        updated = briefing.toggle_routine("user-a", "topic_tracker", True, "07:45", "AI agents")
        tr = next(r for r in updated["routines"] if r["id"] == "topic_tracker")
        self.assertTrue(tr["enabled"])
        self.assertEqual(tr["time"], "07:45")
        self.assertEqual(tr["topic"], "AI agents")

        # User B stays isolated
        b_tr = next(r for r in briefing.get_state("user-b")["routines"] if r["id"] == "topic_tracker")
        self.assertFalse(b_tr["enabled"])
        self.assertEqual(b_tr["topic"], "")

        # Failed run summary redacts secrets via safe_error
        logged = briefing.record_run("user-a", "topic_tracker", "failed", "Error: sk-proj-1234567890abcdefghijklmnop")
        self.assertNotIn("sk-proj-1234567890", logged["history"][0]["summary"])

        # Unknown template rejected
        with self.assertRaises(ValueError):
            briefing.toggle_routine("user-a", "missing_id", True)

    def test_build_daily_briefing(self):
        from assistant import tools
        with patch.object(planner, "mine", return_value=[{"status": "waiting", "text": "Call client", "at": 100}]), \
             patch.object(planner, "notes", return_value=[{"text": "Buy coffee"}]), \
             patch.object(tools, "weather_now", return_value={"place": "Dhaka, BD", "city": "Dhaka", "temp": 24, "sky": "Clear sky"}):
            b = briefing.build_daily_briefing("user-a", include_weather=True)
        self.assertEqual(b["reminders_count"], 1)
        self.assertEqual(b["notes_count"], 1)
        self.assertIsNotNone(b["weather"])
        self.assertEqual(b["weather"]["temp_c"], 24)
        self.assertEqual(b["weather"]["city"], "Dhaka, BD")
        self.assertIn("Weather in Dhaka, BD: 24°C, Clear sky.", b["summary_text"])
        self.assertIn("1 upcoming reminder", b["summary_text"])


if __name__ == "__main__":
    unittest.main()
