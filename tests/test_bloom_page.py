"""Bloom's page in the settings, its questions, and who may use its addresses."""
import json
import os
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from tests.browser import Page
from tests.page import PageTest
from tests.test_select_menu import CLICK

OUT = os.environ.get("FULATO_TEST_SHOTS", "")
BOX = "document.querySelector('[data-bloom]')"


class BloomPage(PageTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        d = cls.dir / "data" / "bloom"
        d.mkdir(parents=True, exist_ok=True)
        cls.note = cls.dir / "note.txt"
        cls.note.write_text("new", encoding="utf-8")
        now = time.time()
        rows = [{"id": "a1", "at": now - 5000, "what": "On the screen: put the photos of the trip into one album", "steps": ['Clicked "New album"', 'Typed "Trip"', 'Clicked "Create"'],
                 "result": "The album is ready.", "state": "done", "undo": [], "undone": False},
                {"id": "a2", "at": now - 60, "what": "Working with files: note.txt", "steps": ["Wrote note.txt"], "result": "Wrote note.txt", "state": "done",
                 "undo": [{"kind": "made", "path": str(cls.note)}], "undone": False}]
        (d / "history.json").write_text(json.dumps(rows), encoding="utf-8")
        (d / "lessons.json").write_text(json.dumps([{"id": "l1", "name": "Weekly report", "at": now, "steps": [{"do": "press", "keys": "ctrl+s"}] * 7}]), encoding="utf-8")

    def page(self, w, h, theme):
        pg = Page(self.b, w, h, scripts=(self.signed_in(), f"localStorage.setItem('fulato.theme','{theme}')"))
        pg.open(f"http://127.0.0.1:{self.port}/")
        self.until(pg, "!!document.querySelector('header.win-pad')")
        time.sleep(0.5)
        for name in ("Open menu", "Settings", "General"):
            pg.run(f"({CLICK})({json.dumps(name)})")
            time.sleep(0.5)
        self.until(pg, f"!!{BOX}")
        return pg

    def shot(self, pg, name):
        if OUT:
            (Path(OUT) / f"{name}.png").write_bytes(pg.shot())

    def test_looks_right_everywhere(self):
        for w, h, theme in ((1366, 900, "dark"), (1366, 900, "light"), (360, 760, "dark"), (390, 844, "light")):
            with self.subTest(w=w, theme=theme):
                pg = self.page(w, h, theme)
                self.assertEqual(pg.run(f"[...{BOX}.querySelectorAll('button,li')].filter(e=>{{const r=e.getBoundingClientRect();return r.width&&(r.right>innerWidth+1||r.left<-1)}}).length"), 0)
                pg.run(f"{BOX}.scrollIntoView({{block:'start'}})")
                time.sleep(0.4)
                self.shot(pg, f"bloom-{w}-{theme}")
                pg.run(f"[...{BOX}.querySelectorAll('.stg-card')].pop().scrollIntoView({{block:'end'}})")
                time.sleep(0.4)
                self.shot(pg, f"bloom-{w}-{theme}-end")

    def test_switch_undo_and_question(self):
        pg = self.page(1366, 900, "dark")
        pg.run(f"{BOX}.querySelector('[aria-label=\"Your mouse comes first\"]').click()")
        self.until(pg, f"{BOX}.querySelector('[aria-label=\"Your mouse comes first\"]').getAttribute('aria-checked')==='false'")
        self.assertFalse(self.api("/api/pilot/bloom")["options"]["mouse_pauses"])
        send = "window.dispatchEvent(new CustomEvent('fulato:pilot-event',{detail:%s}))"
        pg.run(send % json.dumps({"phase": "ask", "question": 'Press "Send"?', "job": {"id": "j1", "state": "asking"}}))
        self.until(pg, "document.querySelector('.bloom-ask')?.textContent.includes('Press \"Send\"?')")
        time.sleep(0.4)
        self.shot(pg, "bloom-ask")
        pg.run(send % json.dumps({"phase": "job", "job": {"id": "j1", "state": "working", "background": True}}))
        self.until(pg, "!document.querySelector('.bloom-ask')")
        pg.run(f"({CLICK})('Undo')")
        self.until(pg, f"{BOX}.textContent.includes('undone')")
        self.assertFalse(self.note.exists())

    def test_files_from_the_phone_need_the_owner(self):
        def ask(path, session, method="GET", body=None):
            r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", body, {"X-Session": session, "Content-Type": "application/json"}, method=method)
            try:
                return urllib.request.urlopen(r, timeout=20).status
            except urllib.error.HTTPError as e:
                return e.code
        for path, method in (("/api/pilot/bloom", "GET"), ("/api/pilot/options", "POST"), ("/api/pilot/files", "POST"), ("/api/pilot/undo", "POST"),
                             ("/api/pilot/lessons/l1/run", "POST"), ("/api/pilot/phone-ack", "POST")):
            self.assertIn(ask(path, "nobody", method, b"{}" if method == "POST" else None), (401, 403), path)
        self.assertEqual(ask("/api/pilot/bloom", self.session), 200)


if __name__ == "__main__":
    unittest.main()
