"""Unit tests for FULATO Screen Pilot (instant commands, parser, safety gate, dry-run)."""
import unittest
from unittest.mock import patch

from assistant import screen_pilot


class TestScreenPilot(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
