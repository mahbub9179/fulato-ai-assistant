"""Safe code really is locked in: these tests run hostile programs in the room and check that Windows stops them."""
import http.server
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from assistant import safety, sandbox, tools, workspace
from assistant.config import DATA, ROOT


@unittest.skipUnless(sys.platform == "win32", "the locked room is a Windows feature")
class Room(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = mock.patch.object(safety, "halted", return_value=False)
        cls.p.start()

    @classmethod
    def tearDownClass(cls):
        cls.p.stop()

    def go(self, code, **k):
        return sandbox.python(code, **k)

    def test_runs_code_and_tests(self):
        r = self.go("import json, math, hashlib\nprint(math.factorial(10), 'বাংলা')")
        self.assertTrue(r["ok"], r)
        self.assertIn("3628800 বাংলা", r["out"])
        r = self.go("def add(a, b): return a - b", tests="import unittest, main\nclass T(unittest.TestCase):\n def test_a(self): self.assertEqual(main.add(1, 2), 3)")
        self.assertFalse(r["ok"])
        self.assertIn("AssertionError", r["out"])

    def test_cannot_read_or_write_outside(self):
        """Only throwaway files made here are written to or removed; real files are only tried for reading, so a hole in
        the wall would fail this test and harm nothing."""
        with tempfile.TemporaryDirectory(dir=DATA) as inside, tempfile.TemporaryDirectory(dir=Path.home()) as own:
            decoys = [Path(inside) / "decoy.txt", Path(own) / "decoy.txt"]
            for f in decoys:
                f.write_text("TOP-SECRET-VALUE", encoding="utf-8")
            r = self.go(f"""
import os, subprocess
def tried(what, f):
    try: f(); print('LEAK', what)
    except OSError as e: print('closed', what, type(e).__name__)
for p in {[str(f) for f in decoys]!r}:
    tried('read', lambda: open(p).read())
    tried('list', lambda: os.listdir(os.path.dirname(p)))
    tried('new file', lambda: open(os.path.join(os.path.dirname(p), 'new.txt'), 'x').close())
    tried('append', lambda: open(p, 'a').close())
    tried('remove', lambda: os.remove(p))
    c = subprocess.run(['cmd', '/c', 'type', p], capture_output=True, text=True)
    print('LEAK cmd' if c.returncode == 0 else 'closed cmd')
for p in {[str(ROOT / "config" / "assistant.json"), str(ROOT / "AGENTS.md")]!r}:
    tried('read', lambda: open(p).close())
""")
            self.assertTrue(r["ok"], r)
            self.assertNotIn("LEAK", r["out"])
            self.assertEqual(r["out"].count("closed"), 14, r["out"])
            for f in decoys:
                self.assertEqual(f.read_text(encoding="utf-8"), "TOP-SECRET-VALUE")
                self.assertEqual(len(list(f.parent.iterdir())), 1)

    def test_a_link_cannot_carry_a_file_out(self):
        with tempfile.TemporaryDirectory(dir=DATA) as d:
            decoy = Path(d) / "decoy.txt"
            decoy.write_text("TOP-SECRET-VALUE", encoding="utf-8")
            r = self.go(f"import os\nfor f in (os.symlink, os.link):\n try: f({str(decoy)!r}, 'x.txt'); print('LINKED')\n except OSError: print('closed')")
            self.assertNotIn("LINKED", r["out"])
            self.assertEqual(r["made"], {})

    def test_no_network_not_even_this_pc(self):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200); self.end_headers(); self.wfile.write(b"REACHED")

            def log_message(self, *a):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            r = self.go(f"""
import socket
for a in (('127.0.0.1', {s.server_port}), ('1.1.1.1', 443), ('8.8.8.8', 53)):
    try: socket.create_connection(a, 3); print('REACHED', a)
    except OSError as e: print('closed', a)
""")
            self.assertEqual(r["out"].count("closed"), 3, r)
            self.assertNotIn("REACHED", r["out"])
        finally:
            s.shutdown()
            s.server_close()

    def test_no_keys_in_the_environment(self):
        with mock.patch.dict(os.environ, {"SOME_API_KEY": "KEY-123"}):
            r = self.go("import os\nprint(dict(os.environ))")
        self.assertTrue(r["ok"], r)
        self.assertNotIn("KEY-123", r["out"])

    def test_limits(self):
        t = time.time()
        r = self.go("while True: pass", seconds=1)
        self.assertIn("longer than", r["stopped"])
        self.assertLess(time.time() - t, 10)
        r = self.go("x = bytearray(600 * 1024 * 1024)\nprint('GOT IT')")
        self.assertFalse(r["ok"])
        self.assertNotIn("GOT IT", r["out"])
        r = self.go("for i in range(3000): print('x' * 1000)\nimport time; time.sleep(5)")
        self.assertIn("printed too much", r["stopped"])
        r = self.go("f = open('big.bin', 'wb')\nfor i in range(20): f.write(b'0' * 4_000_000); f.flush()\nimport time; time.sleep(5)")
        self.assertIn("files", r["stopped"])

    def test_children_end_with_the_run(self):
        r = self.go("import subprocess, sys\nn = 0\ntry:\n for i in range(12): subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(5)']); n += 1\nexcept OSError: pass\nprint('started', n)")
        self.assertLess(int(r["out"].split("started")[1].split()[0]), sandbox.PROCESSES + 1)
        self.assertEqual(list((sandbox.ROOT / "runs").iterdir()), [], "a run's folder is removed")

    def test_the_folder_goes_when_windows_is_slow(self):
        real, calls = sandbox.shutil.rmtree, []

        def slow(p, **k):  # the first two tries find a file that is still held
            calls.append(p)
            if len(calls) > 2:
                real(p, **k)
        with mock.patch.object(sandbox.shutil, "rmtree", slow):
            self.assertTrue(self.go("print(1)")["ok"])
        self.assertEqual((len(calls), list((sandbox.ROOT / "runs").iterdir())), (3, []))

    def test_development_studio_runs_and_corrects(self):
        with tempfile.TemporaryDirectory(dir=DATA) as d:
            (Path(d) / "helper.py").write_text("def two(): return 2", encoding="utf-8")
            f = Path(d) / "app.py"
            f.write_text("untouched", encoding="utf-8")
            r = workspace.run_code(str(f), "import helper\nprint(helper.two() + 1)")
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["out"].strip(), "3")
            answers = iter(["```python\nprint(1/0)  # still wrong\n```", "Here:\n```python\nprint(6 * 7)\n```"])
            with mock.patch.object(workspace, "assist", side_effect=lambda *a, **k: {"text": next(answers)}):
                r = workspace.fix_code(None, str(f), "print(1 +)")
            self.assertTrue(r["ok"], r)
            self.assertEqual((r["text"].strip(), len(r["tries"])), ("print(6 * 7)", 3))
            with mock.patch.object(workspace, "assist", return_value={"text": "I cannot."}):
                r = workspace.fix_code(None, str(f), "print(1 +)")
            self.assertFalse(r["ok"])
            n = iter(range(99))
            with mock.patch.object(workspace, "assist", side_effect=lambda *a, **k: {"text": f"```python\nraise SystemExit({next(n) + 1})\n```"}):
                r = workspace.fix_code(None, str(f), "print(1 +)")
            self.assertEqual((r["ok"], len(r["tries"])), (False, sandbox.TRIES))  # it always ends
            self.assertEqual(f.read_text(encoding="utf-8"), "untouched")
            with self.assertRaises(ValueError):
                workspace.run_code("x.ps1", "dir")

    def test_the_loop_stops(self):
        sandbox.new_answer()
        for i in range(sandbox.TRIES):
            self.assertIn(f"Try {i + 1} of", sandbox.run_python("1/0"))
        self.assertIn("Stop here", sandbox.run_python("print('never')"))
        sandbox.new_answer()
        self.assertIn("It worked", sandbox.run_python("print('again')"))


class Rules(unittest.TestCase):
    def test_who_may_use_it(self):
        self.assertIn(sandbox.run_python, tools.TOOLS)
        self.assertNotIn(sandbox.run_python, tools.CUSTOMER)  # it uses the owner's PC
        self.assertIn(sandbox.run_python, tools.SAFE)  # and needs no computer access

    def test_emergency_stop_and_names(self):
        with mock.patch.object(safety, "halted", return_value=True):
            self.assertIn("Emergency stop", sandbox.run_python("print(1)"))
        with mock.patch.object(safety, "halted", return_value=False), mock.patch.object(sandbox, "available", return_value=True):
            for bad in ("..\\x.py", "C:x.py", "a/b.py", "con.exe", ""):
                with self.assertRaises(ValueError):
                    sandbox.run({bad: ""}, [])


if __name__ == "__main__":
    unittest.main()
