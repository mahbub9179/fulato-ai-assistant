"""Programs the app starts must never open a terminal window."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CALLS = {"run", "Popen", "call", "check_call", "check_output"}
# Windows programs with a window of their own, or a program the user asked to open
OWN_WINDOW = ("explorer", '"open"', '"xdg-open"', "[exe]", "cmds[action]")


class NoTerminals(unittest.TestCase):
    def test_every_started_program_is_hidden(self):
        bad = []
        for f in sorted((ROOT / "assistant").rglob("*.py")):
            src = f.read_text(encoding="utf-8")
            for n in ast.walk(ast.parse(src)):
                if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in CALLS
                        and isinstance(n.func.value, ast.Name) and n.func.value.id == "subprocess"):
                    continue
                first = ast.get_source_segment(src, n.args[0]) if n.args else ""
                if any(k.arg == "creationflags" for k in n.keywords) or any(w in first for w in OWN_WINDOW):
                    continue
                bad.append(f"{f.name}:{n.lineno} {first[:60]}")
        self.assertEqual(bad, [])

    def test_ollama_is_not_started_detached(self):
        for name in ("assistant/brain.py", "setup/install.py"):
            for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
                if "creationflags" in line:
                    self.assertNotIn("0x00000008", line)
                    self.assertNotIn("DETACHED", line)


if __name__ == "__main__":
    unittest.main()
