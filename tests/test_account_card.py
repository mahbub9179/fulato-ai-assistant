"""The account card shows who is signed in, and PC control is only switched on after a question."""
import json
import os
import time

from tests.browser import Page
from tests.page import PageTest

CLICK = ("(t)=>{const b=[...document.querySelectorAll('button')].filter(b=>b.checkVisibility()&&"
         "b.textContent.trim()===t).pop();b&&b.click();return !!b}")

OUT = os.environ.get("FULATO_TEST_SHOTS", "")  # a folder: keep the pictures of the profile


class AccountCard(PageTest):
    def open(self):
        pg = Page(self.b, 1366, 800, scripts=(self.signed_in(),))
        pg.open(f"http://127.0.0.1:{self.port}/")
        self.until(pg, "!!document.querySelector('header.win-pad')")
        time.sleep(0.6)
        return pg

    def test_an_admin_sees_their_own_name(self):
        pg = self.open()
        titles = pg.run("[...document.querySelectorAll('button')].map(b=>b.title).filter(t=>/your profile/.test(t))")
        self.assertTrue(any("Test Admin" in t for t in titles), titles)
        pg.close()

    def test_pc_control_asks_first(self):
        pg = self.open()
        sent = ("window.__sent=[];const f=window.fetch;window.fetch=(u,o)=>{"
                "if(o&&/pc_access/.test(String(o.body)))window.__sent.push(String(u));return f(u,o)}")
        pg.run(f"(()=>{{{sent}}})()")
        self.assertTrue(pg.run(f"({CLICK})({json.dumps('Allow PC control')})"))
        self.until(pg, "!!document.querySelector('[role=alertdialog]')")
        self.assertIn("Let FULATO use this PC?", pg.run("document.querySelector('[role=alertdialog]').innerText"))
        self.assertTrue(pg.run(f"({CLICK})('Cancel')"))
        self.until(pg, "!document.querySelector('[role=alertdialog]')")
        self.assertEqual(pg.run("window.__sent.length"), 0)
        pg.close()

    def test_the_name_is_readable_on_a_phone(self):
        pg = Page(self.b, 360, 760, scripts=(self.signed_in(),))
        pg.open(f"http://127.0.0.1:{self.port}/")
        self.until(pg, "!!document.querySelector('header.win-pad')")
        pg.run("window.dispatchEvent(new CustomEvent('fulato:open-settings',{detail:'general'}));"
               "document.querySelector('[aria-label=\"Open menu\"]')?.click()")
        time.sleep(0.5)
        pg.run(f"({CLICK})('Settings')")
        name = "[...document.querySelectorAll('.settings span')].find(e=>e.textContent==='Test Admin')"
        self.until(pg, f"!!({name})")
        time.sleep(0.5)
        self.assertGreater(pg.run(f"({name}).getBoundingClientRect().width"), 60)
        pg.close()

    def test_the_owner_profile_shows_the_photo_in_both_themes(self):
        self.api("/api/auth/profile", {"first": "Mahbub", "last": "Owner"})
        self.addCleanup(self.api, "/api/auth/profile", {"first": "Test", "last": "Admin"})
        for theme in ("light", "dark"):
            pg = Page(self.b, 1366, 800, scripts=(self.signed_in(), f"localStorage.setItem('fulato.theme','{theme}')"))
            pg.open(f"http://127.0.0.1:{self.port}/")
            self.until(pg, "!!document.querySelector('button[title$=\"view profile\"]')")
            pg.run("document.querySelector('button[title$=\"view profile\"]').click()")
            img = "[...document.querySelectorAll('img.object-top')].find(i=>i.checkVisibility())"
            self.until(pg, f"({img})?.naturalWidth>0")
            time.sleep(0.6)
            # nothing solid may lie over the photo
            covers = pg.run(f"[...({img}).parentElement.children].filter(e=>e.tagName==='DIV'&&"
                            "!/^(rgba\\(0, 0, 0, 0\\)|transparent)$/.test(getComputedStyle(e).backgroundColor)).length")
            self.assertEqual(covers, 0, theme)
            self.assertEqual(pg.run(f"(()=>{{const c=({img}).closest(\".overflow-y-auto\");return c.scrollHeight-c.clientHeight}})()"), 0, "the card fits the window")
            if OUT:
                open(f"{OUT}/owner-{theme}.png", "wb").write(pg.shot())
            pg.close()


if __name__ == "__main__":
    import unittest
    unittest.main()
