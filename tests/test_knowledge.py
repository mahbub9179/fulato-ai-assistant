"""Search across an account's own files: chunking, word search, index updates and account isolation."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assistant import knowledge as kn, office, workspace as ws


class Knowledge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old, ws.ROOT = ws.ROOT, Path(self.tmp.name)
        self.embed, kn.embed = kn.embed, lambda texts: None  # words only: no model needed
        kn._cache.clear()

    def tearDown(self):
        ws.ROOT, kn.embed = self.old, self.embed
        kn._cache.clear()
        self.tmp.cleanup()

    def test_chunks_overlap_and_cover_everything(self):
        text = " ".join(f"word{i}." for i in range(800))
        cs = kn.chunks(text)
        self.assertGreater(len(cs), 3)
        self.assertTrue(all(len(c) <= kn.CHUNK for c in cs))
        self.assertIn("word799.", cs[-1])

    def test_finds_the_right_file_and_page(self):
        office.create("a", "docx", "Lease", "# Lease\nThe rent is 18000 taka and the lease ends on 30 June 2027.")
        office.create("a", "docx", "Recipe", "# Recipe\nBoil the rice for twelve minutes.")
        hits = kn.search("a", "when does the lease end")
        self.assertEqual(hits[0]["name"], "Lease.docx")
        self.assertIn("30 June 2027", hits[0]["text"])

    def test_bangla_words(self):
        office.create("a", "docx", "নোট", "# নোট\nআমার পরীক্ষা শুরু হবে ১৫ জানুয়ারি।")
        self.assertTrue(kn.search("a", "পরীক্ষা কবে"))

    def test_accounts_never_see_each_other(self):
        office.create("owner", "docx", "Secret", "# Secret\nThe vault code is 4471.")
        self.assertEqual(kn.search("customer", "vault code"), [])

    def test_index_follows_deletes_and_new_files(self):
        m = office.create("a", "docx", "Old", "# Old\nbanana contract")
        self.assertTrue(kn.search("a", "banana"))
        ws.delete_file("a", m["id"])
        self.assertEqual(kn.search("a", "banana"), [])
        office.create("a", "docx", "New", "# New\nmango contract")
        self.assertTrue(kn.search("a", "mango"))

    def test_saved_writing_documents_are_searched(self):
        ws.save_doc("a", {"kind": "write", "title": "Plan", "html": "<p>Launch day is Friday the 9th.</p>"})
        self.assertEqual(kn.search("a", "launch day")[0]["name"], "Plan")


class Pages(unittest.TestCase):
    def setUp(self):
        Knowledge.setUp(self)

    def tearDown(self):
        Knowledge.tearDown(self)

    def test_only_the_public_internet(self):
        import socket
        for url in ("http://127.0.0.1:8765/api/ping", "http://localhost/", "http://192.168.0.1/", "http://[::1]/", "http://169.254.169.254/x",
                    "http://[::ffff:127.0.0.1]/", "http://2130706433/", "file:///C:/Windows/win.ini", "ftp://example.com/", "http://a:b@example.com/", ""):
            with self.assertRaises(ValueError, msg=url):
                ws.add_page("a", url)
        with mock.patch.object(socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("10.0.0.5", 80))]):  # a public-looking name
            with self.assertRaisesRegex(ValueError, "public"):
                ws.add_page("a", "https://inside.example.com/")
        self.assertEqual(ws.list_files("a"), [])

    def test_a_redirect_into_the_home_network_is_refused(self):
        import requests
        seen = []

        def get(self, url, **k):
            seen.append(url)
            r = requests.Response()
            r.status_code, r.headers["location"] = 302, "http://192.168.0.1/admin"
            r.raw = mock.Mock(_connection=None, _fp=None)
            return r
        with mock.patch.object(ws.socket, "getaddrinfo", side_effect=lambda h, p: [(2, 1, 6, "", ("192.168.0.1" if h[0] == "1" else "93.184.216.34", p))]), \
                mock.patch.object(requests.Session, "get", get), self.assertRaisesRegex(ValueError, "public"):
            ws.add_page("a", "https://example.com/")
        self.assertEqual(seen, ["https://example.com/"])

    def test_the_address_is_checked_when_the_connection_closes(self):
        import http.server
        import threading

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                b = b"<html><body>" + b"inside the home network " * 9000
                self.send_response(200)
                for k, v in {"Content-Type": "text/html", "Content-Length": str(len(b)), "Connection": self.path[1:]}.items():
                    self.send_header(k, v)
                self.end_headers()
                try:
                    self.wfile.write(b)
                except OSError:
                    pass
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        real, first = ws._public_ip, []

        def moved(ip):  # the name looked public when it was checked, and points to this PC a moment later
            first.append(ip)
            return len(first) == 1 or real(ip)
        try:
            for how in ("keep-alive", "close"):
                first.clear()
                with mock.patch.object(ws, "_public_ip", moved), self.assertRaisesRegex(ValueError, "Only public", msg=how):
                    ws._get_public(f"http://127.0.0.1:{s.server_port}/{how}")
                self.assertEqual(len(first), 2, how)
        finally:
            s.shutdown()
            s.server_close()

    def test_a_page_made_to_be_slow_is_read_quickly(self):
        import time
        t = time.time()
        for bit in ("<title", "<title>a", "<", "<nav>", "<nav></nav>", "<body", "<main>", "</main>", "<script><style>", "<li", "a < b "):
            ws._web_text(bit * (300_000 // len(bit)))
        self.assertLess(time.time() - t, 20)

    def test_the_article_is_taken_without_the_rest(self):
        t = "Long enough. " * 60
        page = f"<title>A <b>b</b>\n c</title><header>top</header><body>side<main><p>{t}</p><aside>ad</aside><form>f</form></main>foot</body>"
        title, text = ws._web_text(page)
        self.assertEqual((title, text), ("A b c", t.strip()))
        self.assertEqual(ws._web_text("x<body>1 < 2 <nav>open"), ("", "1 < 2 open"))

    def test_page_is_saved_once_and_found(self):
        page = "<html><title>Opening &amp; hours</title><nav>menu menu</nav><body><script>bad()</script><p>The library opens at nine in the morning " \
               "and closes at eight in the evening on every working day.</p></body></html>"
        with mock.patch.object(ws, "_get_public", return_value=("https://example.com/hours", page)):
            ws.add_page("a", "example.com/hours")
            ws.add_page("a", "example.com/hours")
        f, = ws.list_files("a")
        self.assertEqual((f["name"], f["url"]), ("Opening & hours.txt", "https://example.com/hours"))
        text = ws.doc_text("a", f["id"])[0]
        self.assertTrue("opens at nine" in text and "bad()" not in text and "menu" not in text)
        self.assertEqual(kn.search("a", "library opens")[0]["name"], "Opening & hours.txt")

    def test_index_again_adds_what_was_missing(self):
        office.create("a", "docx", "Lease", "# Lease\nThe rent is 18000 taka.")
        self.assertFalse(kn.sync("a")["meaning"])
        kn.embed = lambda texts: [[1.0, 0.0] for _ in texts]
        self.assertFalse(kn.sync("a")["meaning"])  # nothing changed, so nothing is read again by itself
        r = kn.rebuild("a")
        self.assertTrue(r["meaning"] and r["files"] == 1 and r["pieces"] >= 1)


if __name__ == "__main__":
    unittest.main()
