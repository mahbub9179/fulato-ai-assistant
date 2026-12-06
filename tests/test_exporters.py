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
        for bad in ("<h1>" * 30000, "<a " * 30000, "<b>" * 30000 + "x", "<" * 100000, "<table><tr><td>" * 10000, "a" * 200000):
            start = time.time()
            workspace.html_to_md(bad)
            workspace.html_to_docx(bad, "t")
            workspace.html_to_text(bad)
            workspace.safe_error(RuntimeError(bad))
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


class SafeErrors(unittest.TestCase):
    def test_keys_and_paths_are_hidden(self):
        key = "sk-proj-" + "a1B2c3D4" * 6
        shown = workspace.safe_error(RuntimeError(
            f'Error code: 401 - {{"error": {{"message": "Incorrect API key provided: {key}"}}}}'))
        self.assertNotIn("a1B2c3D4", shown)
        self.assertIn("Incorrect API key provided", shown)
        for err in (FileNotFoundError(2, "No such file", r"C:\Users\someone\Videos\clip.mp4"),
                    OSError("cannot open /home/someone/data/keys.json"),
                    RuntimeError("token ghp_" + "Z9" * 18 + " was refused")):
            shown = workspace.safe_error(err)
            self.assertNotIn("someone", shown)
            self.assertNotIn("Z9Z9", shown)

    def test_plain_messages_stay_readable(self):
        for msg in ("The model is not available right now.", "Ollama is not running on this PC.",
                    "Video too long: the limit is 10 minutes"):
            self.assertEqual(workspace.safe_error(ValueError(msg)), msg)
        self.assertEqual(workspace.safe_error(RuntimeError("")), "Something went wrong.")


if __name__ == "__main__":
    unittest.main()
