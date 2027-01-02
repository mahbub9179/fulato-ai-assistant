"""The menus of choices: FULATO's own look on PC and phone, with mouse and keyboard."""
import json
import os
import re
import time
import unittest
from pathlib import Path

from tests.browser import Page
from tests.page import PageTest

OUT = os.environ.get("FULATO_TEST_SHOTS", "")  # a folder: keep pictures of the menus
SRC = Path(__file__).resolve().parents[1] / "app" / "src"
CLICK = ("(t)=>{const b=[...document.querySelectorAll('button')].filter(b=>b.checkVisibility()&&"
         "(b.textContent.trim()===t||b.getAttribute('aria-label')===t)).pop();b&&b.click();return !!b}")
FIELD = ("[...document.querySelectorAll('.settings label, label')].find(l=>l.checkVisibility()&&"
         "l.querySelector('span')?.textContent===%s)?.querySelector('button.pick')")
MENU = "document.querySelector('[data-pick-menu]')"


class NoNativeSelect(unittest.TestCase):
    def test_every_menu_uses_the_same_component(self):
        for f in SRC.glob("*.tsx"):
            self.assertIsNone(re.search(r"<select\b", f.read_text(encoding="utf-8")), f.name)


class SelectMenu(PageTest):
    def settings(self, w, h, theme, tab="General"):
        pg = Page(self.b, w, h, scripts=(self.signed_in(), f"localStorage.setItem('fulato.theme','{theme}')"))
        pg.open(f"http://127.0.0.1:{self.port}/")
        self.until(pg, "!!document.querySelector('header.win-pad')")
        time.sleep(0.5)
        for name in ("Open menu", "Settings", tab):
            pg.run(f"({CLICK})({json.dumps(name)})")
            time.sleep(0.5)
        return pg

    def open_menu(self, pg, label):
        field = FIELD % json.dumps(label)
        self.until(pg, f"!!({field})")
        pg.run(f"({field}).scrollIntoView({{block:'center'}})")
        time.sleep(0.2)
        pg.run(f"({field}).click()")
        self.until(pg, f"!!{MENU}")
        time.sleep(0.5)
        return field

    def key(self, pg, k):
        pg.run(f"document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{{key:{json.dumps(k)},bubbles:true,cancelable:true}}))")
        time.sleep(0.15)

    def inside(self, pg):
        r = pg.run(f"(()=>{{const r={MENU}.getBoundingClientRect();return [r.left,r.top,innerWidth-r.right,innerHeight-r.bottom]}})()")
        self.assertTrue(all(x >= -0.5 for x in r), r)

    def test_repeat_by_mouse_and_keys(self):
        for w, h, theme in ((1366, 800, "light"), (1366, 800, "dark"), (360, 740, "light"), (390, 844, "dark")):
            with self.subTest(w=w, theme=theme):
                pg = self.settings(w, h, theme, "Tasks")
                field = self.open_menu(pg, "Repeat")
                self.inside(pg)
                if OUT:
                    open(f"{OUT}/m-repeat-{w}-{theme}.png", "wb").write(pg.shot())
                pg.run(f"[...{MENU}.querySelectorAll('[role=option]')].find(o=>o.textContent==='Weekdays').click()")
                self.until(pg, f"!{MENU}")
                self.assertEqual(pg.run(f"({field}).textContent"), "Weekdays")
                self.open_menu(pg, "Repeat")
                self.key(pg, "ArrowDown")
                self.key(pg, "Enter")
                self.until(pg, f"!{MENU}")
                self.assertEqual(pg.run(f"({field}).textContent"), "Every week")
                self.open_menu(pg, "Repeat")
                self.key(pg, "Escape")
                self.until(pg, f"!{MENU}")
                self.assertTrue(pg.run(f"!!({field})"), "Escape closes the menu, not Settings")
                pg.close()

    def test_languages_can_be_searched(self):
        for w, h, theme in ((1366, 800, "light"), (390, 844, "light"), (1366, 800, "dark"), (390, 844, "dark")):
            with self.subTest(w=w, theme=theme):
                pg = self.settings(w, h, theme)
                self.open_menu(pg, "Always reply in")
                self.inside(pg)
                if OUT:
                    open(f"{OUT}/m-lang-{w}-{theme}.png", "wb").write(pg.shot())
                pg.run(f"(()=>{{const i={MENU}.querySelector('input');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value')"
                       ".set.call(i,'spa');i.dispatchEvent(new Event('input',{bubbles:true}))})()")
                time.sleep(0.3)
                self.assertEqual(pg.run(f"[...{MENU}.querySelectorAll('[role=option]')].map(o=>o.querySelector('span').textContent)"), ["Spanish"])
                pg.close()

    def test_model_menu_is_never_cut_off(self):
        whole = ("(()=>{const e=document.querySelector('.model-popover'),r=e.getBoundingClientRect();"
                 "return [[r.left+12,r.top+14],[r.right-12,r.bottom-14]].every(([x,y])=>e.contains(document.elementFromPoint(x,y)))})()")
        for w, h in ((1366, 800), (390, 844)):
            for where in ("", "Autopilot", "Translate"):
                with self.subTest(w=w, where=where or "chat"):
                    pg = Page(self.b, w, h, scripts=(self.signed_in(),))
                    pg.open(f"http://127.0.0.1:{self.port}/")
                    self.until(pg, "!!document.querySelector('header.win-pad')")
                    time.sleep(0.5)
                    if where:
                        for name in ("Open menu", where):
                            pg.run(f"({CLICK})({json.dumps(name)})")
                            time.sleep(0.6)
                    pg.run("[...document.querySelectorAll('button.model-pill')].filter(x=>x.checkVisibility()).pop().click()")
                    self.until(pg, "!!document.querySelector('.model-popover')")
                    time.sleep(0.4)
                    self.assertTrue(pg.run(whole))
                    self.key(pg, "Escape")
                    self.until(pg, "!document.querySelector('.model-popover')")
                    pg.close()


if __name__ == "__main__":
    unittest.main()
