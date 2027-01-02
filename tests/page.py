"""FULATO with an empty data folder of its own (throwaway_engine) and a real browser, for the tests of the screens."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
QUIET = {"creationflags": 0x08000000} if os.name == "nt" else {}


def lives(x: psutil.Process) -> bool:
    try:
        return x.is_running() and x.status() != psutil.STATUS_ZOMBIE
    except (psutil.NoSuchProcess, ProcessLookupError):
        return False
    except psutil.AccessDenied:  # Windows says this about a program that is just ending
        return psutil.pid_exists(x.pid)


def left(all_, seconds: float = 20) -> list:
    """The programs of these that still run after a while."""
    end = time.time() + seconds
    while (l := [x for x in all_ if lives(x)]) and time.time() < end:
        time.sleep(0.1)
    return l


def free_port() -> int:
    """A free one whose neighbor is free too: that is FULATO's encrypted address."""
    while True:
        with socket.socket() as a, socket.socket() as b:
            a.bind(("127.0.0.1", 0))
            try:
                b.bind(("127.0.0.1", a.getsockname()[1] + 1))
                return a.getsockname()[1]
            except (OSError, OverflowError):
                pass


class Folder(tempfile.TemporaryDirectory):
    """A folder for a test. Windows keeps a file closed for a moment after its program was ended: then once more, but not for ever, so that a file somebody forgot to close is still found."""

    def cleanup(self):
        end = time.time() + 20
        while True:
            try:
                return super().cleanup()
            except PermissionError:
                if time.time() > end:
                    raise
                time.sleep(0.2)

    def __exit__(self, *_):
        self.cleanup()


@unittest.skipUnless((ROOT / "app" / "dist" / "index.html").is_file(), "the page is not built")
class PageTest(unittest.TestCase):
    """`self.api(path, body)` talks to FULATO, `self.b` is the browser, `self.signed_in()` the script that signs a page in."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="fulato-test-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        cls.port = free_port()
        cls.env = {**os.environ, "FULATO_HOME": str(cls.dir / "home"), "PYTHONUTF8": "1", "CUDA_VISIBLE_DEVICES": "-1"}
        cls.p = subprocess.Popen([sys.executable, "-m", "tests.throwaway_engine", str(cls.dir), str(cls.port)], cwd=ROOT, env=cls.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **QUIET)
        cls.addClassCleanup(cls.stop)
        for _ in range(150):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/api/ping", timeout=1).read()
                break
            except OSError:
                time.sleep(0.2)
        cls.session = (cls.dir / "session.txt").read_text(encoding="utf-8")
        from tests.browser import Browser
        cls.b = Browser()
        cls.addClassCleanup(cls.b.close)

    @classmethod
    def stop(cls):
        if os.name == "nt":  # a virtual environment starts the real program as a child
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(cls.p.pid)], capture_output=True, **QUIET)
        else:
            cls.p.terminate()
        cls.p.wait(10)

    def api(self, path, body=None, method=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json", "X-Session": self.session}, method=method)
        with urllib.request.urlopen(r, timeout=60) as x:
            return json.loads(x.read())

    def signed_in(self):
        return f"localStorage.setItem('session',{json.dumps(self.session)});localStorage.setItem('fulato.voice_setup_v1_done','1')"  # and the first-run guide was seen

    def until(self, pg, js, seconds=12):
        end = time.time() + seconds
        while time.time() < end:
            if v := pg.run(js):
                return v
            time.sleep(0.1)
        self.fail(f"This never came true: {js}")
