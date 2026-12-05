"""Search across an account's own files: chunking, word search, index updates and account isolation."""
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
