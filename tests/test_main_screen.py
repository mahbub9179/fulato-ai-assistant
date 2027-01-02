"""The first page, the chat and the bars of the main screen do what they say."""
import json
import time
import unittest

from tests.browser import Page
from tests.page import PageTest

TITLES = ("Plan for the coast", "Letter for a client", "Words for a card", "Budget for March")
SEEN = "[...document.querySelectorAll('button,[role=button],[role=menuitem]')].filter(b=>b.getBoundingClientRect().width)"


class MainScreen(PageTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        now = time.time()
        chats = [{"id": f"c{i}", "title": t, "created_at": now - i * 90000, "updated_at": now - i * 90000, "messages": [
            {"type": "user", "text": t, "t": now - 9000}, {"type": "reply", "text": "Leave at eight and be there before noon.", "t": now - 8990, "model": "api:gemini/some-model"},
            {"type": "user", "text": "And the bags?", "t": now - 60}, {"type": "reply", "text": "A light jacket and good shoes.", "t": now - 50, "model": "api:gemini/some-model"}]}
            for i, t in enumerate(TITLES)]
        cls.api(cls, "/api/sync/device", {"threads": chats, "index": {}, "deleted": {}, "memory": [], "memory_base": []})

    def page(self, w, h):
        self.api("/api/chats/new", {})  # a new, empty chat is open
        pg = Page(self.b, w, h, scripts=(self.signed_in(),))
        self.addCleanup(pg.close)
        pg.open(f"http://127.0.0.1:{self.port}/")
        self.until(pg, "!!document.querySelector('.start-row')")
        return pg

    def press(self, pg, name):
        self.until(pg, f"(()=>{{const e={SEEN}.find(b=>b.getAttribute('aria-label')==={json.dumps(name)}||b.textContent.trim().startsWith({json.dumps(name)}));if(!e)return false;e.click();return true}})()")

    def test_a_row_of_the_first_page_starts_a_message(self):
        pg = self.page(1366, 768)
        self.press(pg, "Write a message")
        self.until(pg, "document.querySelector('.composer-textarea').value.startsWith('Help me write a message')")
        self.assertFalse(pg.run("[...document.querySelectorAll('.start h2')].length"), "the side bar already shows the chats")

    def test_phone_goes_on_with_a_chat_and_nothing_sticks_out(self):
        pg = self.page(360, 640)
        self.until(pg, "document.querySelectorAll('.start h2 + .start-list .start-row').length===3")
        self.press(pg, "Letter for a client")
        self.until(pg, "document.querySelectorAll('.chat-answer').length===2")
        self.assertEqual(pg.run("document.documentElement.scrollWidth"), 360)
        small = pg.run("JSON.stringify([...document.querySelectorAll('header .bar-btn,header .topbar-estop-btn,.reply-btn,.send-btn')].map(b=>b.getBoundingClientRect()).filter(r=>r.width&&(r.width<40||r.height<40)).length)")
        self.assertEqual(small, "0", "a button on the phone is too small to touch")

    def test_the_menu_under_an_answer_opens_and_closes(self):
        pg = self.page(1366, 768)
        self.press(pg, "Plan for the coast")
        self.until(pg, "document.querySelectorAll('.chat-answer').length===2")
        self.assertEqual(pg.run("document.querySelector('header h2').textContent"), "Plan for the coast")
        self.press(pg, "More")
        self.until(pg, "document.querySelectorAll('.reply-menu [role=menuitem]').length===3")
        self.assertIn("some-model", pg.run("document.querySelector('.reply-menu p').textContent"))
        inside = pg.run("(()=>{const r=document.querySelector('.reply-menu').getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight&&r.right<=innerWidth})()")
        self.assertTrue(inside, "the menu is cut off")
        pg.run("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
        self.until(pg, "!document.querySelector('.reply-menu')")

    def test_the_side_bar_folds_and_comes_back(self):
        pg = self.page(1366, 768)
        wide = pg.run("document.querySelector('.app-side').getBoundingClientRect().width")
        self.press(pg, "Collapse sidebar")
        self.until(pg, "document.querySelector('.app-side').getBoundingClientRect().width<80")
        self.press(pg, "Expand sidebar")
        self.until(pg, f"document.querySelector('.app-side').getBoundingClientRect().width==={wide}")


if __name__ == "__main__":
    unittest.main()
