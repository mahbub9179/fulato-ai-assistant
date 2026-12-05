"""Office files: build from Markdown, edit into a new file, formula safety. No model, no PDF engine needed."""
import tempfile
import unittest
from pathlib import Path

from assistant import office, workspace as ws

BUDGET = "## Costs\n| Item | BDT |\n|---|---|\n| Rent | 15,000 |\n| Food | 8000 |\n| Total | =SUM(B2:B3) |\n"


class Office(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old, ws.ROOT = ws.ROOT, Path(self.tmp.name)

    def tearDown(self):
        ws.ROOT = self.old
        self.tmp.cleanup()

    def test_markdown_blocks(self):
        b = office.blocks("# T\n- a\n  - b\n| x | y |\n|---|---|\n| 1 | 2 |\n> note")
        self.assertEqual([x["t"] for x in b], ["h", "li", "li", "table", "note"])
        self.assertEqual(b[2]["level"], 1)
        self.assertEqual(b[3]["rows"], [["x", "y"], ["1", "2"]])

    def test_values(self):
        self.assertEqual(office._value("15,000"), 15000)
        self.assertEqual(office._value("12%"), 0.12)
        self.assertEqual(office._value("=SUM(A1:A2)"), "=SUM(A1:A2)")
        self.assertEqual(office._value("Rent"), "Rent")

    def test_xlsx_build_has_no_gap_rows(self):
        m = office.create("u", "xlsx", "Budget", BUDGET)
        v = office.view("u", m["id"])
        self.assertIn("A2=Rent", v)
        self.assertIn("B4==SUM(B2:B3)", v)

    def test_xlsx_insert_moves_formulas_and_original_is_kept(self):
        m = office.create("u", "xlsx", "Budget", BUDGET)
        r = office.edit("u", m["id"], [{"op": "insert_row", "sheet": "Costs", "row": 4, "values": ["Bus", "500"]},
                                       {"op": "set", "sheet": "Costs", "cell": "B5", "value": "=SUM(B2:B4)"}])
        self.assertIn("B5==SUM(B2:B4)", office.view("u", r["file"]["id"]))
        self.assertIn("B4==SUM(B2:B3)", office.view("u", m["id"]))  # the original is unchanged
        self.assertTrue(r["file"]["name"].endswith("(edited).xlsx"))

    def test_xlsx_delete_moves_formulas_up(self):
        m = office.create("u", "xlsx", "Budget", BUDGET)
        r = office.edit("u", m["id"], [{"op": "delete_rows", "sheet": "Costs", "row": 2}], save=False)
        self.assertIn("A3=Total  B3==SUM(B2:B2)", r["after"])
        self.assertFalse([s for s in r["skipped"] if "circular" in s["reason"]])

    def test_circular_formula_refused(self):
        m = office.create("u", "xlsx", "Budget", BUDGET)
        with self.assertRaises(ValueError):
            office.edit("u", m["id"], [{"op": "set", "sheet": "Costs", "cell": "B4", "value": "=SUM(B2:B4)"}])

    def test_dry_run_saves_nothing(self):
        m = office.create("u", "xlsx", "Budget", BUDGET)
        n = len(ws.list_files("u"))
        r = office.edit("u", m["id"], [{"op": "append", "sheet": "Costs", "values": [["Bus", "500"]]}], save=False)
        self.assertIn("A5=Bus", r["after"])
        self.assertEqual(len(ws.list_files("u")), n)

    def test_pptx_build_and_edit(self):
        m = office.create("u", "pptx", "Talk", "# Intro\n- one\n- two\n# End\n- bye\n> thanks")
        self.assertEqual(m["pages"], 3)  # a title slide is added first
        r = office.edit("u", m["id"], [{"op": "replace", "find": "two", "replace": "three"},
                                       {"op": "delete_slide", "n": 9}])
        self.assertIn("three", office.view("u", r["file"]["id"]))
        self.assertEqual(len(r["skipped"]), 1)

    def test_docx_tables_and_edit(self):
        m = office.create("u", "docx", "Report", "# Report\nএটি **পরীক্ষা**।\n| নাম | মান |\n| ক | ১ |")
        self.assertIn("মান", office.view("u", m["id"]))
        r = office.edit("u", m["id"], [{"op": "replace", "find": "পরীক্ষা", "replace": "নমুনা"},
                                       {"op": "append", "text": "শেষ"}])
        v = office.view("u", r["file"]["id"])
        self.assertIn("নমুনা", v)
        self.assertIn("শেষ", v)

    def test_unknown_edit_changes_nothing(self):
        m = office.create("u", "docx", "R", "# R\nhello")
        with self.assertRaises(ValueError):
            office.edit("u", m["id"], [{"op": "replace", "find": "missing", "replace": "x"}])


if __name__ == "__main__":
    unittest.main()
