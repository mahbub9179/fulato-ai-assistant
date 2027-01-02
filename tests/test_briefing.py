"""Unit tests for Task T8: Proactive Daily Briefing & Scheduled Routines."""
import datetime as dt
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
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


class RoutineClockTests(unittest.TestCase):
    """Routines are made at their time, once, for the right account, and never in a way that was not asked for."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(config, "DATA", Path(self._tmp.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self._tmp.cleanup()

    @staticmethod
    def at(day, h, m=0):
        return dt.datetime(2026, 6, day, h, m).timestamp()  # 1 June 2026 is a Monday

    def on(self, key, now, **more):
        with patch.object(briefing.time, "time", return_value=now):
            return briefing.toggle_routine("u", key, True, **more)

    def test_once_at_its_time(self):
        self.on("morning_digest", self.at(1, 7), schedule_time="08:30")
        self.assertEqual(briefing.take_due("u", self.at(1, 8, 29)), [])
        self.assertEqual(briefing.take_due("u", self.at(1, 8, 30)), ["morning_digest"])
        self.assertEqual(briefing.take_due("u", self.at(1, 8, 31)), [])
        self.assertEqual(briefing.take_due("u", self.at(2, 8, 30)), ["morning_digest"])

    def test_pc_was_off(self):
        self.on("morning_digest", self.at(1, 7), schedule_time="08:30")
        self.assertEqual(briefing.take_due("u", self.at(1, 10)), ["morning_digest"], "an hour and a half late is still useful")
        self.assertEqual(briefing.take_due("u", self.at(2, 15)), [], "half a day late is not")

    def test_switched_on_after_its_time_waits_for_tomorrow(self):
        self.on("morning_digest", self.at(1, 9), schedule_time="08:30")
        self.assertEqual(briefing.take_due("u", self.at(1, 9, 1)), [])
        self.assertEqual(briefing.take_due("u", self.at(2, 8, 30)), ["morning_digest"])

    def test_weekly_and_weekdays(self):
        self.on("weekly_summary", self.at(1, 7), schedule_time="18:00", day=2)
        self.assertEqual([d for d in range(1, 15) if briefing.take_due("u", self.at(d, 18))], [3, 10])
        with patch.object(briefing.time, "time", return_value=self.at(1, 7)):
            rid = briefing.save_own("w", {"prompt": "Give me one new word", "cadence": "weekdays", "time": "9:05"})["id"]
        self.assertEqual([d for d in range(1, 10) if briefing.take_due("w", self.at(d, 9, 5)) == [rid]], [1, 2, 3, 4, 5, 8, 9])

    def test_own_routine(self):
        st = briefing.save_own("u", {"prompt": "Tell me a fact about space", "time": "07:00"})
        mine = next(r for r in st["routines"] if r.get("own"))
        self.assertEqual((mine["name"], mine["cadence"], mine["enabled"]), ("Tell me a fact about space", "daily", True))
        st = briefing.save_own("u", {"id": mine["id"], "prompt": "Tell me a joke", "name": "Joke", "time": "07:10"})
        self.assertEqual([r["name"] for r in st["routines"] if r.get("own")], ["Joke"])
        self.assertFalse([r for r in briefing.get_state("other")["routines"] if r.get("own")])
        for bad in ({"prompt": "x", "time": "07:00"}, {"prompt": "long enough", "time": "25:00"}, {"prompt": "long enough"}):
            with self.assertRaises(ValueError):
                briefing.save_own("u", bad)
        self.assertFalse([r for r in briefing.delete_own("u", mine["id"])["routines"] if r.get("own")])

    def test_topic_is_needed(self):
        with self.assertRaises(ValueError):
            briefing.toggle_routine("u", "topic_tracker", True)

    def run_one(self, user, voice, hour, answer="Good morning."):
        sent, spoken = [], []
        asst = SimpleNamespace(hub=SimpleNamespace(emit=lambda kind, /, **k: sent.append((kind, k))), pc_queue=SimpleNamespace(put=spoken.append))
        briefing.update_prefs(user["id"], 22, 7, voice)
        make = (lambda *a: answer) if isinstance(answer, str) else (lambda *a: (_ for _ in ()).throw(answer))
        clock = time.struct_time((2026, 6, 1, hour, 0, 0, 0, 152, 0))
        with patch.object(briefing, "make", make), patch.object(briefing.time, "localtime", return_value=clock):
            briefing._make(asst, user, "morning_digest", False, (user["id"], "morning_digest"))
        return sent, spoken

    def test_result_is_shown_kept_and_spoken_only_when_wanted(self):
        owner, member = {"id": "o", "role": "admin"}, {"id": "m", "role": "user"}
        sent, spoken = self.run_one(owner, False, 9)
        self.assertEqual((sent[0][0], sent[0][1]["to"], sent[0][1]["text"], spoken), ("alert", "o", "Good morning.", []))
        self.assertTrue(briefing.get_state("o")["history"][0]["new"])
        self.assertNotIn("new", briefing.seen("o")["history"][0])
        self.assertEqual(len(self.run_one(owner, True, 9)[1]), 1)
        self.assertEqual(self.run_one(owner, True, 23)[1], [], "quiet at night")
        self.assertEqual(self.run_one(member, True, 9)[1], [], "a member's is never spoken on the owner's PC")

    def test_failure_is_told_not_hidden(self):
        sent, spoken = self.run_one({"id": "o", "role": "admin"}, True, 9, ValueError("This routine needs the internet."))
        self.assertEqual((sent[0][1]["failed"], spoken), ("This routine needs the internet.", []))
        self.assertEqual(briefing.get_state("o")["history"][0]["status"], "failed")

    def test_summary_without_any_ai_is_the_plain_facts(self):
        from assistant import tools
        with patch.object(tools, "weather_now", side_effect=OSError), patch.object(briefing.ws, "assist", side_effect=ValueError("no model")):
            text = briefing.make(SimpleNamespace(cfg={}, online=lambda: False), "u", "morning_digest")
        self.assertIn("Today is", text)


class NotesArePrivate(unittest.TestCase):
    def test_owner_and_member_never_see_each_others(self):
        from assistant import tools
        with tempfile.TemporaryDirectory() as d, patch.object(planner, "NOTES", Path(d) / "notes.json"), patch.object(planner, "_changed"):
            planner.add_note("owner's secret plan")
            tok = tools.set_who({"id": "m1", "role": "user"})
            try:
                self.assertEqual(planner.notes(), [])
                self.assertIn("No notes", planner.list_notes())
                planner.add_note("member's list")
                self.assertEqual([n["text"] for n in planner.notes()], ["member's list"])
                self.assertEqual(planner.delete_note("secret"), "No such note.")
            finally:
                tools._WHO.reset(tok)
            self.assertEqual([n["text"] for n in planner.notes()], ["owner's secret plan"])
            self.assertEqual(planner.delete_note("list"), "No such note.")


if __name__ == "__main__":
    unittest.main()
