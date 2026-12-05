"""Autopilot task engine: the fixed rules that do not need a model."""
import json
import unittest

from assistant import tools
from assistant.tasks import Engine


def engine(replies=()):
    e = object.__new__(Engine)  # no worker thread, no files
    it = iter(replies)
    e._chat = lambda brain, model, msgs, js=False: next(it)
    return e


class TaskRules(unittest.TestCase):
    def test_empty_searches_fail_without_asking_a_model(self):
        ran = [{"tool": "web_answer", "output": "NO RESULTS. Tell the user nothing was found"},
               {"tool": "web_answer (automatic)", "output": "Live search results for x:\nSEARCH FAILED (timeout)"}]
        v = engine()._verify(None, "m", "goal", "step", "some report", ran)
        self.assertFalse(v["ok"])
        self.assertIn("empty", v["reason"])

    def test_error_report_is_not_done(self):
        self.assertFalse(engine()._verify(None, "m", "g", "s", "Error: boom", [])["ok"])

    def test_verifier_answer_is_used(self):
        e = engine([json.dumps({"ok": True, "reason": "fine"})])
        self.assertTrue(e._verify(None, "m", "g", "s", "Dhaka 24C", [{"tool": "weather", "output": "24C"}])["ok"])

    def test_plan_rejects_tool_names_then_falls_back(self):
        bad = json.dumps({"steps": ["web_answer", "save_note"]})
        e = engine([bad, bad])
        self.assertEqual(e._plan(None, "m", "find news", ["web_answer", "save_note"]), ["find news"])

    def test_plan_keeps_sentences_and_caps_steps(self):
        e = engine([json.dumps({"steps": [f"Do part {i}" for i in range(20)]})])
        self.assertEqual(len(e._plan(None, "m", "big goal", ["web_answer"])), 8)

    def test_tool_runs_pairs_calls_with_outputs(self):
        msgs = [{"role": "assistant", "tool_calls": [{"function": {"name": "weather", "arguments": {"city": "Dhaka"}}}]},
                {"role": "tool", "content": "24C"},
                {"role": "system", "content": "Live search results for q:\n- a headline"}]
        runs = Engine._tool_runs(msgs)
        self.assertEqual(runs[0]["tool"], "weather")
        self.assertEqual(runs[0]["output"], "24C")
        self.assertEqual(runs[1]["tool"], "web_answer (automatic)")

    def test_garbled_link_is_restored_only_when_clear(self):
        real = "https://news.google.com/rss/articles/CBMiUEFVX3lxTFB6NHRaVklzamJyckpnX29ZVXZOeGtm?oc=5"
        bad = real.replace("ckpnX", "ckpXX")
        self.assertIn(real, Engine._fix_links(f"see {bad}", real))
        self.assertIn("https://example.com/x", Engine._fix_links("https://example.com/x", real))

    def test_sensitive_tools_need_approval_inside_a_task(self):
        token = tools._WHO.set({"id": "owner", "task": True})
        try:
            self.assertTrue(tools.needs_approval("write_text_file", {"path": "a.txt"}))
            self.assertFalse(tools.needs_approval("weather", {}))
        finally:
            tools._WHO.reset(token)


if __name__ == "__main__":
    unittest.main()
