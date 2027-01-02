"""Unit tests for FULATO Bloom (instant commands, parser, safety gate, tools, coding_agent)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from assistant import config, pilot_coder, screen_pilot


class TestScreenPilot(unittest.TestCase):
    def setUp(self):
        own = tempfile.TemporaryDirectory()  # never the history of the person on this PC
        self.addCleanup(own.cleanup)
        p = patch.object(config, "DATA", Path(own.name))
        p.start()
        self.addCleanup(p.stop)

    def test_instant_commands(self):
        cmds = screen_pilot.try_instant_command("scroll down")
        self.assertIsNotNone(cmds)
        self.assertEqual(cmds[0].op, "scroll")
        self.assertLess(cmds[0].args["dy"], 0)

        cmds = screen_pilot.try_instant_command("next tab")
        self.assertEqual(cmds[0].op, "press")
        self.assertEqual(cmds[0].args["keys"], "ctrl+tab")

        cmds = screen_pilot.try_instant_command("type hello world")
        self.assertEqual(cmds[0].op, "type")
        self.assertEqual(cmds[0].args["text"], "hello world")

        cmds = screen_pilot.try_instant_command("open calculator")
        self.assertEqual(cmds[0].op, "open_app")
        self.assertEqual(cmds[0].args["app"], "calculator")

        # Unknown complex task must fall through to vision planner
        self.assertIsNone(screen_pilot.try_instant_command("find my latest invoice in Chrome"))

    def test_parse_commands_stream(self):
        raw = """```
say "Clicking the search bar"
1. move 640 360
2. click 640 360
type "FULATO"
press enter
done "Search submitted"
```"""
        cmds = screen_pilot.parse_commands(raw)
        ops = [c.op for c in cmds]
        self.assertEqual(ops, ["say", "move", "click", "type", "press", "done"])
        self.assertEqual(cmds[2].args["x"], 640.0)
        self.assertEqual(cmds[2].args["y"], 360.0)
        self.assertEqual(cmds[3].args["text"], "FULATO")

    def test_safety_gate_modes_and_risks(self):
        click_cmd = screen_pilot.PilotCommand("click", {"x": 100, "y": 200})
        self.assertEqual(screen_pilot.evaluate_safety(click_cmd, "dry-run")[0], "dry-run")
        self.assertEqual(screen_pilot.evaluate_safety(click_cmd, "guide")[0], "guide")

        risky_key = screen_pilot.PilotCommand("press", {"keys": "alt+f4"})
        with patch.object(screen_pilot.safety, "halted", return_value=False):
            self.assertEqual(screen_pilot.evaluate_safety(risky_key, "drive")[0], "confirm")

        risky_type = screen_pilot.PilotCommand("type", {"text": "my password is 123"})
        with patch.object(screen_pilot.safety, "halted", return_value=False):
            self.assertEqual(screen_pilot.evaluate_safety(risky_type, "drive")[0], "confirm")

        with patch.object(screen_pilot.safety, "halted", return_value=True):
            self.assertEqual(screen_pilot.evaluate_safety(click_cmd, "drive")[0], "block")

    def test_screen_frame_coordinate_mapping(self):
        frame = screen_pilot.ScreenFrame(
            width=1280, height=720, orig_width=2560, orig_height=1440,
            left=0, top=0, jpeg_b64="", frame_hash="abc", capture_ms=10,
        )
        self.assertEqual(frame.to_screen_xy(640, 360), (1280, 720))
        self.assertEqual(frame.to_norm_xy(640, 360), (0.5, 0.5))

    def test_manage_file_and_system_protection(self):
        with tempfile.TemporaryDirectory() as td:
            sub = os.path.join(td, "proj")
            self.assertIn("Created folder", screen_pilot._manage_file_tool("mkdir", sub))
            fp = os.path.join(sub, "notes.txt")
            self.assertIn("Saved", screen_pilot._manage_file_tool("write", fp, "Hello"))
            self.assertIn("Appended", screen_pilot._manage_file_tool("append", fp, " World"))
            self.assertEqual(screen_pilot._manage_file_tool("read", fp), "Hello World")
            self.assertIn("notes.txt", screen_pilot._manage_file_tool("list", sub))
            self.assertIn("notes.txt", screen_pilot._manage_file_tool("search", td, "notes"))
            dst = os.path.join(sub, "moved", "notes.txt")
            self.assertIn("Moved", screen_pilot._manage_file_tool("move", fp, dst))
            self.assertTrue(Path(dst).is_file())
            self.assertIn("Blocked", screen_pilot._manage_file_tool("write", r"C:\Windows\foo.txt", "x"))

    def test_run_safe_shell_and_destructive_block(self):
        out = screen_pilot._run_safe_shell("Write-Output 'pilot-ok'")
        self.assertIn("pilot-ok", out)
        self.assertIn("Blocked", screen_pilot._run_safe_shell("format C:"))
        self.assertIn("Blocked", screen_pilot._run_safe_shell("rm -rf /"))

    def test_open_settings_mapping_and_system_control_guards(self):
        for key in ("wifi", "display", "updates", "apps", "sound", "bluetooth"):
            self.assertIn(key, screen_pilot._WIN_SETTINGS_MAP)
            self.assertTrue(screen_pilot._WIN_SETTINGS_MAP[key].startswith("ms-settings:"))

        with patch.object(screen_pilot.safety, "halted", return_value=True):
            for tool_name, args in (
                ("coding_agent", {"goal": "build app"}),
                ("upload_file_dialog", {"path": "a.txt"}),
                ("download_file", {"url": "https://example.com/a.txt"}),
                ("open_settings", {"section": "wifi"}),
                ("system_control", {"action": "dark_mode"}),
                ("install_app", {"query": "7zip"}),
                ("manage_file", {"action": "write", "path": "a.txt", "content": "x"}),
            ):
                res = screen_pilot.pilot._run_live_tool(tool_name, args)
                self.assertIn("Blocked", res, f"Expected halt block for {tool_name}")

    def test_coding_agent_multi_round_loop(self):
        with tempfile.TemporaryDirectory() as td:
            round_1 = {
                "thought": "Write module with intentional bug, write test, run test, check guards",
                "actions": [
                    {"op": "write_file", "path": "calc.py", "content": "def add(a, b):\n    return a - b\n"},
                    {
                        "op": "write_file",
                        "path": "test_calc.py",
                        "content": "import unittest\nimport calc\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(calc.add(2, 3), 5)\n",
                    },
                    {"op": "write_file", "path": r"C:\Windows\should_block.txt", "content": "nope"},
                    {"op": "run_command", "command": "format C:"},
                    {"op": "run_command", "command": "python -m unittest test_calc.py"},
                ],
            }
            round_2 = {
                "thought": "Patch bug in calc.py and re-verify test passes",
                "actions": [
                    {"op": "edit_file", "path": "calc.py", "target": "return a - b", "replacement": "return a + b"},
                    {"op": "run_command", "command": "python -m unittest test_calc.py"},
                    {"op": "done", "summary": "Fixed add() and verified test passes."},
                ],
            }
            captured_obs: list[str] = []
            calls = [0]

            def fake_chat(model, msgs, tools=None, temperature=0.15, timeout=60, max_tokens=2000):
                idx = calls[0]
                calls[0] += 1
                if idx == 1:
                    captured_obs.append(msgs[-1]["content"])
                    return SimpleNamespace(message=SimpleNamespace(content="```json\n" + json.dumps(round_2) + "\n```"))
                return SimpleNamespace(message=SimpleNamespace(content=json.dumps(round_1)))

            with (
                patch.object(pilot_coder.safety, "halted", return_value=False),
                patch.object(pilot_coder.providers, "all_models", return_value=[{"value": "api:test/gemini-3-flash-preview"}]),
                patch.object(pilot_coder.providers, "is_api_model", return_value=True),
                patch.object(pilot_coder.providers, "chat", side_effect=fake_chat),
            ):
                result = pilot_coder.run_coding_agent(
                    goal="Write and debug calc.py",
                    folder=td,
                    model="auto",
                    open_preview=False,
                    max_rounds=5,
                )

            self.assertIn("Fixed add()", result)
            self.assertIn("calc.py", result)
            self.assertEqual((Path(td) / "calc.py").read_text(encoding="utf-8"), "def add(a, b):\n    return a + b\n")
            self.assertTrue(captured_obs)
            self.assertIn("write_file BLOCKED", captured_obs[0])
            self.assertIn("run_command BLOCKED", captured_obs[0])
            self.assertIn("exit=1", captured_obs[0])

    def test_overlay_protocol_and_status_helpers(self):
        from assistant import pilot_overlay

        script = pilot_overlay.build_wpf_script("Listening")
        for token in (
            'AllowsTransparency="True"',
            'Topmost="True"',
            "#7EECD8",
            "#2CCDB2",
            "#38B6F6",
            "#4184F6",
            "#6C6EF5",
            "DragMove()",
            "Emit-Event 'ready'",
            "Emit-Event 'close'",
        ):
            self.assertIn(token, script, f"Missing {token} in WPF overlay script")

        mgr = screen_pilot.ScreenPilotManager()
        with (
            patch.object(pilot_overlay.os, "name", "posix"),
            patch.object(screen_pilot.safety, "halted", return_value=False),
            patch.object(screen_pilot, "_has_configured_api_key", return_value=True),
            patch.object(screen_pilot, "_get_gemini_provider", return_value=None),
            patch.object(mgr, "_mic_vad_loop", return_value=None),
        ):
            res = mgr.set_listening(True, wake_name="siri", mode="drive", model="auto")
            self.assertTrue(res["ok"])
            self.assertIn("overlay", res)
            self.assertFalse(res["overlay"])
            self.assertEqual(mgr.status()["overlay"], False)
            off = mgr.set_listening(False)
            self.assertFalse(off["overlay"])

    def test_set_listening_requires_api_key(self):
        mgr = screen_pilot.ScreenPilotManager()
        with patch.object(screen_pilot, "_has_configured_api_key", return_value=False):
            res = mgr.set_listening(True, wake_name="siri", mode="drive", model="auto")
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("needs_api_key"))
        self.assertFalse(res["listening"])
        self.assertFalse(res["overlay"])


if __name__ == "__main__":
    unittest.main()
