"""What Bloom does with files, tables, the web, projects, code and its memory. Everything happens in a folder of its own."""
import os
import sys
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from assistant import bloom_code, bloom_data, bloom_files, bloom_media, bloom_pc, bloom_projects, bloom_store, bloom_web, bloom_work, pilot_coder, tools


class Job:
    def __init__(self, yes=True):
        self.yes, self.asked, self.stop = yes, [], None

    def check(self):
        pass

    def note(self, step):
        pass

    def ask(self, question, key):
        self.asked.append(question)
        return self.yes


class Bloom(bloom_work.Work):
    def __init__(self, yes=True, sql=""):
        self.yes, self.sql, self.back, self.questions = yes, sql, [], []

    def _ok(self, kind, question):
        self.questions.append(question)
        return self.yes

    def _can_undo(self, record):
        self.back.append(record)

    def _think_text(self, system, user, calm=False):
        return self.sql


class Folder(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name).resolve()
        self.kept = {}
        for p in (mock.patch.object(bloom_store, "_read", lambda n, d: json.loads(json.dumps(self.kept.get(n, d)))),
                  mock.patch.object(bloom_store, "_write", self.kept.__setitem__),
                  mock.patch("assistant.pilot_skills._open_if_wanted")):
            p.start()
            self.addCleanup(p.stop)

    def put(self, name, text="x"):
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p


class Files(Folder):
    def test_a_messy_folder_is_put_in_order_only_after_a_yes(self):
        for n in ("a.jpg", "b.pdf", "c.mp3"):
            self.put(n)
        no = Bloom(yes=False)
        self.assertIn("Nothing was moved", no._files("organize", str(self.dir), "", Job()))
        self.assertTrue((self.dir / "a.jpg").is_file())
        b = Bloom()
        self.assertIn("Moved 3", b._files("organize", str(self.dir), "", Job()))
        self.assertFalse((self.dir / "a.jpg").exists())
        self.assertEqual([r["kind"] for r in b.back], ["moved"] * 3)

    def test_a_project_folder_is_never_put_in_order(self):
        self.put(".git/config")
        self.put("a.py")
        self.assertIn("not a folder I put in order", Bloom()._files("organize", str(self.dir), "", Job()))

    def test_the_recycle_bin_always_asks(self):
        p, job = self.put("old.txt"), Job(yes=False)
        with mock.patch("send2trash.send2trash") as gone:
            self.assertIn("Nothing was removed", Bloom()._files("recycle", str(p), "", job))
            gone.assert_not_called()
            self.assertIn("Blocked", Bloom()._recycle([Path.home()], "all?", Job()))
        self.assertEqual(len(job.asked), 1)

    def test_copies_are_found_and_kept_until_asked(self):
        for n in ("one.txt", "sub/two.txt"):
            self.put(n, "same text " * 2000)
        self.put("other.txt", "other text " * 2000)
        out = Bloom()._files("duplicates", str(self.dir), "", Job())
        self.assertIn("1 files are there more than once", out)
        self.assertTrue((self.dir / "sub/two.txt").is_file())

    def test_nothing_is_overwritten_by_copy_rename_or_zip(self):
        a, b = self.put("a.txt", "A"), self.put("b.txt", "B")
        w = Bloom()
        w._files("copy", str(a), str(b), Job())
        w._files("rename", str(a), "b.txt", Job())
        self.assertEqual(b.read_text(), "B")
        w._files("zip", str(b), "", Job())
        w._files("zip", str(b), "", Job())
        self.assertEqual(len(list(self.dir.glob("*.zip"))), 2)

    def test_an_archive_cannot_write_outside_its_folder(self):
        z = self.dir / "evil.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("../../evil.txt", "x")
        self.assertIn("NOT unpacked", Bloom()._files("unzip", str(z), "", Job()))
        self.assertFalse((self.dir.parent / "evil.txt").exists())

    def test_finds_the_answer_in_the_right_file_and_leaves_keys_alone(self):
        self.put("lease.txt", "Rent is due on the first.\n\nThe notice period is three months to the end of a quarter.")
        self.put("cake.txt", "Mix flour and sugar.")
        self.put(".env", "NOTICE_PERIOD_KEY=abc")
        out = Bloom()._do_find_in_files({"question": "what is the notice period", "where": str(self.dir)}, Job())
        self.assertIn("lease.txt", out)
        self.assertIn("three months", out)
        self.assertNotIn("abc", out)


class Tables(Folder):
    def test_sums_come_from_the_table_and_not_from_the_model(self):
        p = self.put("sales.csv", "month,shop,sales\nJan,North,1200\nJan,South,800\nFeb,North,2000\n")
        b = Bloom(sql="SELECT month, sum(sales) AS total FROM sales GROUP BY month ORDER BY total DESC")
        out = b._do_analyze_data({"files": str(p), "question": "sales per month", "output": "xlsx"}, Job())
        self.assertLess(out.index("Jan"), out.index("query"))
        self.assertEqual(out.count("2000"), 2)
        self.assertTrue(list(self.dir.glob("*.xlsx")))
        self.assertEqual(p.read_text(encoding="utf-8").count("\n"), 4)

    def test_a_query_cannot_change_or_reach_anything(self):
        p = self.put("t.csv", "a,b\n1,2\n3,4\n")
        base = bloom_data.Base(bloom_data.load(p))
        for sql in ("DELETE FROM t", "DROP TABLE t", "ATTACH DATABASE 'x.db' AS x", "UPDATE t SET a=1", "PRAGMA writable_schema=1"):
            with self.assertRaises((ValueError, sqlite3.Error), msg=sql):
                base.ask(sql)

    def test_a_total_is_multiplied_row_by_row(self):
        base = bloom_data.Base(bloom_data.load(self.put("t.csv", "pieces,price\n2,10\n3,1\n")))
        tries = iter(["SELECT sum(pieces) * sum(price) AS money FROM t", "SELECT sum(pieces * price) AS money FROM t"])
        self.assertEqual(bloom_data.answer(base, "how much money", lambda s, u: next(tries))[0].rows, [[23]])

    def test_days_of_the_week_have_their_names(self):
        base = bloom_data.Base(bloom_data.load(self.put("t.csv", "day,n\n2027-01-02,5\n2027-01-03,7\n")))
        self.assertEqual([r[0] for r in base.ask('SELECT weekday(day) AS d FROM t ORDER BY n').rows], ["Saturday", "Sunday"])

    def test_find_in_files_works_a_table_out(self):
        p = self.put("t.csv", "a,b\n1,2\n3,4\n")
        out = Bloom(sql="SELECT sum(b) AS total FROM t")._do_find_in_files({"question": "total of b", "where": str(p)}, Job())
        self.assertIn("6", out)
        self.assertIn("Worked out from 2 rows", out)

    def test_saving_never_replaces_a_file(self):
        t = bloom_data.load(self.put("t.csv", "a,b\n1,2\n"))
        first, second = (bloom_data.save(t, self.dir / "out.json", "x") for _ in range(2))
        self.assertNotEqual(first, second)


class Web(unittest.TestCase):
    def test_the_home_network_stays_closed_also_behind_a_redirect(self):
        for u in ("http://127.0.0.1:8765/", "http://192.168.0.1/", "http://localhost/", "file:///c:/x", "http://169.254.169.254/"):
            with self.assertRaises(ValueError, msg=u):
                bloom_web.get(u)
        hop = SimpleNamespace(is_redirect=True, is_permanent_redirect=False, headers={"location": "http://127.0.0.1/"}, close=lambda: None)
        with mock.patch.object(bloom_web, "_is_safe_public_url", lambda u: "127." not in u), \
             mock.patch("requests.Session.get", return_value=hop), self.assertRaises(ValueError):
            bloom_web.get("http://shop.example/")

    def test_an_unreachable_source_gives_no_number(self):
        with mock.patch.object(bloom_web, "live", side_effect=OSError("no net")):
            self.assertIn("nothing from memory", Bloom()._do_live_data({"kind": "currency"}, Job()))


class Memory(Folder):
    def setUp(self):
        super().setUp()
        self.facts = ["The sister of the person is called Nadia", "Likes short answers"]
        for p in (mock.patch.object(tools, "active_memories", lambda: list(self.facts)), mock.patch.object(tools, "memory_paused", lambda: False)):
            p.start()
            self.addCleanup(p.stop)

    def test_recall_finds_it_or_says_that_it_does_not_know(self):
        b = Bloom()
        self.assertIn("Nadia", b._do_remember({"action": "recall", "text": "sister"}, Job()))
        self.assertIn("do not guess", b._do_remember({"action": "recall", "text": "motorcycle"}, Job()))

    def test_nothing_is_kept_while_memory_is_off(self):
        with mock.patch.object(tools, "memory_paused", lambda: True), mock.patch.object(tools, "remember") as kept:
            self.assertIn("NOT saved", Bloom()._do_remember({"action": "save", "text": "likes tea"}, Job()))
            kept.assert_not_called()

    def test_instructions_stay_within_their_size(self):
        self.facts = [f"Fact number {n} " + "x" * 400 for n in range(200)]
        out = bloom_work.still_known()
        self.assertLess(len(out), 7000)
        self.assertIn("Fact number 199", out)

    def test_a_project_goes_on_where_it_stopped_and_holds_no_password(self):
        b = Bloom()
        b._do_project({"action": "save", "name": "Bakery site", "folder": str(self.dir), "done": "menu page", "next": "order form"}, Job())
        out = b._do_project({"action": "open", "name": "bakery"}, Job())
        self.assertIn("order form", out)
        self.assertIn("menu page", out)
        with mock.patch.object(tools, "is_secret_fact", lambda s: "hunter" in s):
            self.assertIn("NOT saved", b._do_project({"action": "save", "name": "Bakery site", "done": "login hunter"}, Job()))
        self.assertEqual(len(bloom_projects.listing()), 1)


class Code(Folder):
    def test_a_correction_in_the_same_second_is_seen(self):
        for sign, said in (("-", "-1"), ("+", "5")):
            p = self.put("calc.py", f"def add(a, b):\n    return a {sign} b\n")
            os.utime(p, (1_700_000_000, 1_700_000_000))
            code, out = bloom_code.run(self.dir, f'& "{sys.executable}" -c "import calc; print(calc.add(2, 3))"')
            self.assertEqual((code, out), (0, said))

    def test_an_edit_needs_one_clear_place(self):
        self.assertIsNone(bloom_code.swap("a = 1\nb = 1\n", "= 1", "= 2")[0])
        self.assertEqual(bloom_code.swap("def f():\n    return 1\n", "return 1", "return 2")[0], "def f():\n    return 2\n")
        self.assertEqual(pilot_coder._bare("12| x = 1\n13|     y = 2"), "x = 1\n    y = 2")
        self.assertEqual(pilot_coder._bare("a | b\n1| c"), "a | b\n1| c")

    def test_a_name_that_is_gone_is_noticed(self):
        self.put("shop.py", "import json\n\ndef total(x):\n    return jsn.dumps(x)\n")
        self.assertTrue(any("jsn" in x for x in bloom_code.loose_ends(self.dir)))

    def agent(self, *replies, **kw):
        replies = iter(replies)
        said = []

        def ask(model, msgs):
            said.append(msgs[-1]["content"])
            return json.dumps(next(replies))
        with mock.patch.object(pilot_coder, "_ask", ask), mock.patch.object(pilot_coder, "pick_coding_models", return_value=["api:t/m"]), \
             mock.patch.object(pilot_coder.safety, "halted", return_value=False), mock.patch.object(bloom_store, "options", return_value={"offline": False}):
            return pilot_coder.run_coding_agent("fix it", str(self.dir), open_preview=False, max_rounds=kw.pop("rounds", 3), **kw), said

    def test_a_file_is_not_replaced_by_half_of_itself(self):
        p = self.put("long.py", "\n".join(f"v{n} = {n}" for n in range(300)) + "\n")
        half = {"actions": [{"op": "write_file", "path": "long.py", "content": "# ... (all previous lines up to 290)\nv299 = 0\n"}]}
        _out, said = self.agent(half, {"done": True, "summary": "x"}, {"done": True, "summary": "x"}, {"done": True, "summary": "x"})
        self.assertIn("NOT DONE", said[1])
        self.assertIn("v5 = 5", p.read_text(encoding="utf-8"))

    def test_a_file_can_be_put_back_and_is_not_left_broken(self):
        p = self.put("a.py", "x = 1\n")
        self.agent({"actions": [{"op": "write_file", "path": "a.py", "content": "x = 2\n"}]}, {"actions": [{"op": "restore_file", "path": "a.py"}]},
                   {"done": True, "summary": "x"}, {"done": True, "summary": "x"}, {"done": True, "summary": "x"}, rounds=5)
        self.assertEqual(p.read_text(encoding="utf-8"), "x = 1\n")
        out, _said = self.agent(*[{"actions": [{"op": "write_file", "path": "a.py", "content": f"x = ({n}\n"}]} for n in range(3)], rounds=3)
        self.assertEqual(p.read_text(encoding="utf-8"), "x = 1\n")
        self.assertIn("Put back", out)

    def test_done_is_not_believed_when_tests_were_altered(self):
        self.put("shop.py", "x = 1\n")
        self.put("test_shop.py", "assert False\n")
        _out, said = self.agent({"actions": [{"op": "write_file", "path": "test_shop.py", "content": "assert True\n"}]}, *[{"done": True, "summary": "x"}] * 6, rounds=7)
        self.assertTrue(any("changed tests" in x for x in said))

    def test_explaining_changes_nothing(self):
        p = self.put("a.py", "x = 1\n")
        write = {"actions": [{"op": "write_file", "path": "a.py", "content": "x = 2\n"}]}
        self.agent(write, {"done": True, "summary": "It sets x."}, {"done": True, "summary": "It sets x."}, explain=True)
        self.assertEqual(p.read_text(encoding="utf-8"), "x = 1\n")


class Media(Folder):
    def test_the_original_stays_and_nothing_is_replaced(self):
        p = self.dir / "p.png"
        Image.new("RGB", (200, 100), "navy").save(p)
        before = p.read_bytes()
        made = [bloom_media.work("crop", [p], {"ratio": "1:1"})[1][0] for _ in range(2)]
        self.assertEqual(Image.open(made[0]).size, (100, 100))
        self.assertNotEqual(*made)
        self.assertEqual(p.read_bytes(), before)

    def test_times_as_people_say_them(self):
        self.assertEqual([bloom_media.seconds(x) for x in ("1:30", "90", 5, "0:01:05")], [90, 90, 5, 65])


class Pc(unittest.TestCase):
    def test_problems_come_first_with_what_helps(self):
        rows = [(bloom_pc.NOTE, "Disk is half full", ""), (bloom_pc.BAD, "Firewall is off", "Turn it on")]
        with mock.patch.dict(bloom_pc.AREAS, {"security": lambda: rows}):
            out = bloom_pc.report("security")
        self.assertIn("Turn it on", out)
        self.assertLess(out.index("Firewall"), out.index("Disk"))


if __name__ == "__main__":
    unittest.main()
