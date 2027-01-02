"""An answer as a picture: it opens from the answer, is drawn in any language, says when it is too long, and can be saved."""
import time

from tests.browser import Page
from tests.page import PageTest

ANSWER = """## Better sleep in three steps

Small changes work **better than big plans**:

- Go to bed at the *same time* every day
- No screens for the last hour
- Keep the room cool, about `18 °C`

1. Start with one of them
2. Add the next after a week"""
MORE = "document.querySelector('.reply-row [aria-label=\"More\"]')"
BUTTON = "[...document.querySelectorAll('.reply-menu [role=menuitem]')].find(b => b.textContent.includes('Share as a picture'))"
DIALOG = "document.querySelector('[role=dialog][aria-label=\"Share as a picture\"]')"


class ShareCardPage(PageTest):
    def page(self, w, h, theme, answer=ANSWER, ask="How do I sleep better?"):
        now = time.time()
        tid = f"c{int(now * 1000)}"
        self.api("/api/sync/device", {"threads": [{"id": tid, "title": "Sleep", "created_at": now, "updated_at": now, "messages": [
            {"type": "user", "text": ask, "t": now}, {"type": "reply", "text": answer, "t": now + 1}]}], "index": {}, "deleted": {}, "memory": [], "memory_base": []})
        self.api(f"/api/chats/{tid}/activate", {})
        pg = Page(self.b, w, h, scripts=(self.signed_in(), f"localStorage.setItem('fulato.theme','{theme}')"))
        self.addCleanup(pg.close)
        pg.open(f"http://127.0.0.1:{self.port}/")
        self.until(pg, "!!document.querySelector('header.win-pad')")
        self.until(pg, f"!!{MORE}")
        pg.run(MORE + ".click()")
        self.until(pg, f"!!{BUTTON}")
        pg.run(BUTTON + ".click()")
        self.until(pg, f"!!{DIALOG}?.querySelector('canvas')?.width")
        time.sleep(0.5)
        return pg

    def colors(self, pg):
        """How many different colors the picture has: an empty card has only those of its background."""
        return pg.run(f"(() => {{ const c = {DIALOG}.querySelector('canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, s = new Set();"
                      "for (let i = 0; i < d.length; i += 404) s.add(d[i] << 16 | d[i + 1] << 8 | d[i + 2]); return s.size })()")

    def test_made_changed_and_saved(self):
        pg = self.page(1280, 800, "dark")
        self.assertEqual(pg.run(f"(c => c.width + 'x' + c.height)({DIALOG}.querySelector('canvas'))"), "1080x1350")
        self.assertGreater(self.colors(pg), 60)
        before = pg.run(f"{DIALOG}.querySelector('canvas').toDataURL()")
        pg.run(f"{DIALOG}.querySelector('[aria-label=\"Night\"]').click()")
        self.until(pg, f"{DIALOG}.querySelector('canvas').toDataURL() !== {before!r}")
        pg.run(f"[...{DIALOG}.querySelectorAll('[role=radio]')].find(b => b.textContent === 'Story').click()")
        self.until(pg, f"{DIALOG}.querySelector('canvas').height === 1920")
        pg.run("(() => { const c = HTMLAnchorElement.prototype.click; HTMLAnchorElement.prototype.click = function () { if (this.download) window.saved = this.download; else c.call(this) } })()")
        pg.run(f"[...{DIALOG}.querySelectorAll('button')].find(b => b.textContent === 'Download').click()")
        self.assertRegex(self.until(pg, "window.saved"), r"^fulato-.*\.png$")
        pg.run("dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))")
        self.until(pg, f"!{DIALOG}")

    def test_phone_and_a_text_that_is_too_long(self):
        pg = self.page(390, 844, "light", "A long sentence that goes on. " * 400)
        self.assertTrue(pg.run(f"!!{DIALOG}.querySelector('[role=status]')"))
        self.assertLessEqual(pg.run("document.documentElement.scrollWidth"), 390)
        low, top = pg.run(f"[{DIALOG}.querySelector('canvas').getBoundingClientRect().bottom, {DIALOG}.querySelector('[role=radiogroup]').getBoundingClientRect().top]")
        self.assertLessEqual(low, top)  # the choices are under the picture, not on it


if __name__ == "__main__":
    import unittest
    unittest.main()
