"""The phone app in a phone-sized page, on its own, next to a real PC: both end up with the same chats and memory."""
import json
import time

from tests.browser import Page
from tests.page import PageTest

PHONE = "window.androidBridge = { postMessage() {} };"  # the app then takes itself for the Android one; its plugins are absent

# opens the phone's own encrypted store (the key stays in the browser), lets `change` alter it, and closes it again
STORE = """async (change) => {
  const db = await new Promise((ok, no) => { const r = indexedDB.open('fulato-vault', 1); r.onupgradeneeded = () => r.result.createObjectStore('keys'); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error) })
  const at = (mode, f) => new Promise((ok, no) => { const r = f(db.transaction('keys', mode).objectStore('keys')); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error) })
  let key = await at('readonly', s => s.get('master'))
  if (!key) { key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']); await at('readwrite', s => s.put(key, 'master')) }
  db.close()
  const b = (s) => Uint8Array.from(atob(s), c => c.charCodeAt(0)), t = (a) => btoa(String.fromCharCode(...new Uint8Array(a)))
  const raw = localStorage.getItem('fulato.standalone.vault'), box = raw && JSON.parse(raw)
  const v = box ? JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b(box.iv) }, key, b(box.ct)))) : {}
  change(v)
  const iv = crypto.getRandomValues(new Uint8Array(12))
  localStorage.setItem('fulato.standalone.vault', JSON.stringify({ iv: t(iv), ct: t(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(JSON.stringify(v)))) }))
  return v
}"""
PEOPLE = "v.accounts = ['amy', 'ben'].map(id => ({ id, first: id, last: '', email: id + '@example.com', salt: '', hash: '' })); v.activeSession = 'test';"


class PhoneSync(PageTest):
    def test_two_accounts_on_one_phone_stay_apart(self):
        """Chats and memory from before accounts had their own go to who is signed in; another account starts empty, and the first finds its own again."""
        old = {"active_id": "", "threads": [{"id": "old", "title": "Of Amy", "created_at": 1, "updated_at": 2, "messages": [{"type": "user", "text": "Words of Amy", "t": 2}]}]}
        pg = Page(self.b, 390, 844, scripts=(PHONE, "localStorage.setItem('conn', JSON.stringify({ base: 'standalone://api', token: 'standalone' })); localStorage.setItem('fulato.voice_setup_v1_done', '1')"))
        self.addCleanup(pg.close)
        url = f"http://127.0.0.1:{self.port}/"
        pg.open(url)
        self.until(pg, "!!document.querySelector('input[type=password]')")  # the app is done opening its store
        chats = "(id => JSON.parse(localStorage.getItem('fulato.standalone.chats.v1.' + id) || '{\"threads\":[]}').threads.length)"

        def sign_in(who, more=""):
            pg.run(f"({STORE})(v => {{ {PEOPLE} v.activeUserId = '{who}'; {more} }})")
            pg.open(url)
            self.until(pg, "!!document.querySelector('header.win-pad')")
            self.until(pg, f"({STORE})(() => {{}}).then(v => v.owner === '{who}')")
            return pg.run(f"({STORE})(() => {{}})")

        pg.run(f"localStorage.setItem('fulato.standalone.chats.v1.default', {json.dumps(json.dumps(old))})")
        v = sign_in("amy", "v.memories = ['Amy likes tea'];")
        self.assertEqual((v["memories"], pg.run(chats + "('amy')"), pg.run(chats + "('default')")), (["Amy likes tea"], 1, 0))
        v = sign_in("ben")
        self.assertEqual((v["memories"], v["history"], pg.run(chats + "('ben')")), ([], [], 0))
        v = sign_in("amy")
        self.assertEqual((v["memories"], pg.run(chats + "('amy')")), (["Amy likes tea"], 1))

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
