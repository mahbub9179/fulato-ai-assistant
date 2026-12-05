"""Bugs found by the fuzz test (fuzz/fuzz_parsers.py), kept as normal tests so they stay fixed."""
import io
import time
import unittest
import zipfile
from xml.dom import minidom

from assistant import workspace


class Exporters(unittest.TestCase):
    def test_word_file_stays_valid_with_control_characters(self):
        data = workspace.html_to_docx("<p>a\x00b\x0bc&#0;d\x1f</p><h1>\x08</h1>", "Ti\x01tle")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                if name.endswith((".xml", ".rels")):
                    minidom.parseString(z.read(name))

    def test_broken_html_is_converted_quickly(self):
        for bad in ("<h1>" * 30000, "<a " * 30000, "<b>" * 30000 + "x", "<" * 100000, "<table><tr><td>" * 10000):
            start = time.time()
            workspace.html_to_md(bad)
            workspace.html_to_docx(bad, "t")
            workspace.html_to_text(bad)
            self.assertLess(time.time() - start, 5, bad[:12])

    def test_normal_documents_convert_as_before(self):
        h = '<h2>Plan</h2><ul><li>One</li><li>Two <strong>big</strong></li></ul><p>See <a href="https://x.org/?a=1&amp;b=2">it</a> &lt;3</p>'
        self.assertEqual(workspace.html_to_md(h), "## Plan\n- One\n- Two **big**\nSee [it](https://x.org/?a=1&b=2) <3")
        self.assertEqual(workspace.html_to_text("<p>a<br>b</p><table><tr><td>1</td><td>2</td></tr></table>"), "a\nb\n1\t2")

    def test_item_ids_must_be_only_hex(self):
        self.assertEqual(workspace._check_id("abcdef12"), "abcdef12")
        for bad in ("abcdef12\n", "../abcdef12", "ABCDEF12", "abc"):
            with self.assertRaises(ValueError):
                workspace._check_id(bad)


if __name__ == "__main__":
    unittest.main()
