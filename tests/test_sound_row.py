"""The sound buttons: a remote control on the phone, nothing on the PC. And no blue button without its shape."""
import os
import re
import time
import unittest
from pathlib import Path

from tests.browser import Page
from tests.page import PageTest

OUT = os.environ.get("FULATO_TEST_SHOTS", "")
PLAYS = """const real=window.fetch;window.asked=0;window.fetch=(u,...a)=>String(u.url||u).includes('/api/audio')
  ?(window.asked++,Promise.resolve(new Response(JSON.stringify({volume:40,muted:false,playing:true}),{headers:{'Content-Type':'application/json'}}))):real(u,...a)"""
HAND = "const mm=window.matchMedia.bind(window);window.matchMedia=q=>/pointer: coarse/.test(q)?{matches:true,addEventListener(){},removeEventListener(){}}:mm(q)"
ROW = "[...document.querySelectorAll('.action-chip')]"


class SoundRow(PageTest):
    def page(self, w, h, *more):
        pg = Page(self.b, w, h, scripts=(self.signed_in(), PLAYS, *more))
        pg.open(f"http://127.0.0.1:{self.port}/")
        self.until(pg, "!!document.querySelector('header.win-pad')")
        return pg

    def test_on_the_phone_while_something_plays(self):
        pg = self.page(360, 760, HAND)
        self.until(pg, f"{ROW}.length===5")
        time.sleep(0.4)
        self.assertEqual(pg.run(f"{ROW}.map(b=>b.getAttribute('aria-label')).join('|')"), "Play|Next|Volume down|Volume up|Mute")
        self.assertTrue(pg.run(f"{ROW}.every(b=>{{const r=b.getBoundingClientRect();return r.width>=44&&r.height>=44&&r.left>=0&&r.right<=innerWidth}})"))
        self.assertEqual(pg.run(f"new Set({ROW}.map(b=>Math.round(b.getBoundingClientRect().top))).size"), 1)
        if OUT:
            (Path(OUT) / "sound-row.png").write_bytes(pg.shot())

    def test_not_on_the_pc(self):
        pg = self.page(1366, 900)
        time.sleep(2)
        self.assertEqual(pg.run(f"{ROW}.length"), 0)
        self.assertEqual(pg.run("window.asked"), 0)


class Buttons(unittest.TestCase):
    def test_every_blue_button_has_its_shape(self):
        src = Path(__file__).resolve().parents[1] / "app" / "src"
        bad = [f"{p.name}: {m}" for p in src.glob("*.tsx") for m in re.findall(r'className="([^"]*btn-primary[^"]*)"', p.read_text(encoding="utf-8")) if "btn" not in m.split()]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
