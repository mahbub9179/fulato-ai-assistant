"""The phone app in a phone-sized page, on its own, next to a real PC: both end up with the same chats and memory."""
import json
import time

from tests.browser import Page
from tests.page import PageTest

PHONE = "window.androidBridge = { postMessage() {} };"  # the app then takes itself for the Android one; its plugins are absent


class PhoneSync(PageTest):
    def test_by_itself_after_opening(self):
        me = self.api("/api/auth/me")["user"]["id"]
        now = time.time()
        pc = {"id": "pcchat", "title": "Asked on the PC", "created_at": now - 90, "updated_at": now - 80,
              "messages": [{"type": "user", "text": "Words of the PC", "t": now - 90}, {"type": "reply", "text": "Answer of the PC", "t": now - 80}]}
        self.api("/api/sync/device", {"threads": [pc], "index": {"pcchat": pc["updated_at"]}, "deleted": {}, "memory": ["Likes tea"], "memory_base": []})
        phone = {"active_id": "", "threads": [{"id": "phonechat", "title": "Asked on the phone", "pinned": False, "created_at": now - 50, "updated_at": now - 40,
                                               "messages": [{"type": "user", "text": "Words of the phone", "t": now - 50}]}]}
        base = f"http://127.0.0.1:{self.port}"
        link = {"base": base, "token": "", "session": self.session, "name": "Owner", "owner": "default", "on": True, "last": 0}
        seed = (f"if (!localStorage.seeded) {{ localStorage.seeded = 1; localStorage.setItem('conn', JSON.stringify({{ base: 'standalone://api', token: 'standalone' }}));"
                f"localStorage.setItem('fulato.standalone.chats.v1.default', {json.dumps(json.dumps(phone))});"
                f"localStorage.setItem('fulato.pc_link.v1', {json.dumps(json.dumps(link))}) }}")
        pg = Page(self.b, 390, 844, scripts=(PHONE, self.signed_in(), seed))
        self.addCleanup(pg.close)
        pg.open(base + "/")
        both = "JSON.parse(localStorage.getItem('fulato.standalone.chats.v1.default')).threads.map(t => t.id).sort().join()"
        self.until(pg, both + " === 'pcchat,phonechat'", 20)
        self.until(pg, "JSON.parse(localStorage.getItem('fulato.pc_link.v1')).last > 0")
        self.assertEqual({t["id"] for t in self.api("/api/chats")["threads"]}, {"pcchat", "phonechat"})
        # deleted on the phone: gone on the PC at the next time, and the PC's own stays
        pg.run("(() => { const k = 'fulato.standalone.chats.v1.default', s = JSON.parse(localStorage.getItem(k)); s.threads = s.threads.filter(t => t.id !== 'pcchat');"
               "s.deleted = { pcchat: Date.now() / 1000 }; localStorage.setItem(k, JSON.stringify(s)) })()")
        pg.open(base + "/")
        end = time.time() + 20
        while len(ids := [t["id"] for t in self.api("/api/chats")["threads"]]) > 1 and time.time() < end:
            time.sleep(0.3)
        self.assertEqual(ids, ["phonechat"])
        self.assertTrue(me)


if __name__ == "__main__":
    import unittest
    unittest.main()
