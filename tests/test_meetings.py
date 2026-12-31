"""Unit tests for Task T6: Live Meeting, Lecture & Call Copilot."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import config, meetings, planner, workspace as ws


class MeetingsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.p_cfg = patch.object(config, "DATA", self.data_dir)
        self.p_cfg.start()

    def tearDown(self):
        self.p_cfg.stop()
        self._tmp.cleanup()

    def test_create_segment_summarize_task_export_and_isolation(self):
        m = meetings.create_meeting("user-1", "Sprint Sync")
        meetings.append_segment("user-1", m["id"], "Ship Android Pilot update on Friday.", "Mahbub")
        meetings.append_segment("user-1", m["id"], "Verify CI builds before tagging.", "Alex")

        # Per-account isolation
        self.assertEqual(meetings.list_meetings("user-2"), [])
        with self.assertRaises(ValueError):
            meetings.get_meeting("user-2", m["id"])

        # Path traversal / invalid ID rejected
        with self.assertRaises(ValueError):
            meetings.get_meeting("user-1", "../../etc/passwd")

        # Structured summary parsing + action-to-task + Markdown export
        fake_json = (
            '{"executive":"Team aligned on Friday release.","decisions":["Use v1.8.1"],'
            '"questions":["Is APK tested?"],"actions":[{"text":"Tag v1.8.1","owner":"Mahbub","due":"Friday"}]}'
        )
        with patch.object(ws, "assist", return_value={"text": fake_json, "model": "test-model"}):
            summarized = meetings.summarize_meeting(None, "user-1", m["id"])
        self.assertEqual(summarized["summary"]["executive"], "Team aligned on Friday release.")
        self.assertEqual(len(summarized["summary"]["actions"]), 1)

        with patch.object(planner, "add_note", return_value="Saved") as mock_note:
            pushed = meetings.push_action_to_tasks("user-1", m["id"], 0)
        self.assertTrue(pushed["summary"]["actions"][0]["sent_to_tasks"])
        mock_note.assert_called_once()

        md = meetings.export_markdown("user-1", m["id"])
        self.assertIn("# Sprint Sync", md)
        self.assertIn("Tag v1.8.1", md)
        self.assertIn("Ship Android Pilot update on Friday.", md)

        # Ask this meeting Q&A
        with patch.object(ws, "assist", return_value={"text": "Friday.", "model": "test-model"}):
            ans = meetings.ask_meeting(None, "user-1", m["id"], "When is the release?")
        self.assertEqual(ans["answer"], "Friday.")

    def test_summary_plain_text_fallback(self):
        m = meetings.create_meeting("user-1", "Notes")
        meetings.append_segment("user-1", m["id"], "Quick check-in.", "Host")
        with patch.object(ws, "assist", return_value={"text": "Short plain summary.", "model": "m1"}):
            s = meetings.summarize_meeting(None, "user-1", m["id"])
        self.assertEqual(s["summary"]["executive"], "Short plain summary.")


if __name__ == "__main__":
    unittest.main()
