"""The phone's copy of the sound and music recipes must match the PC's."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class StudioSounds(unittest.TestCase):
    def test_phone_recipes_match_the_pc(self):
        spec = importlib.util.spec_from_file_location("studio_sounds", ROOT / "scripts" / "studio-sounds.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(json.loads(m.build()), json.loads(m.OUT.read_text(encoding="utf-8")), "run: python scripts/studio-sounds.py")


if __name__ == "__main__":
    unittest.main()
