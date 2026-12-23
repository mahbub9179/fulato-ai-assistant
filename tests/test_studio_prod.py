"""The Production menu: what a project keeps, its password, the quality scan, papers, folders and other windows."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from assistant import studio, studio_media, studio_prod as P, studio_render as R

PID = "aabbccddee"


class Clean(unittest.TestCase):
    def test_only_known_fields_as_plain_data(self):
        c = P.clean({"stage": "Rough Cut", "evil": 1, "notes": [{"text": "a\x00b", "t": float("nan")}], "secs": 0, "lock": False, "miles": {}})
        self.assertEqual(c, {"stage": "Rough Cut", "notes": [{"text": "a b", "t": 0}]})
        self.assertEqual(P.clean("x"), {})

    def test_too_much_is_refused_not_cut(self):
        with self.assertRaises(studio.Problem):
            P.clean({"script": ["x" * 4000] * 600})


class WithProject(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        d = Path(self.d.name)
        for o, k, v in ((studio, "PROJECTS", d / "p"), (P, "LOCKS", d / "locks.json"), (studio, "OUT_DIR", d / "out"), (P, "_open", set()), (P, "_tries", {}), (P, "_here", {})):
            m = mock.patch.object(o, k, v)
            m.start()
            self.addCleanup(m.stop)
        (d / "p").mkdir()
        (d / "out").mkdir()
        studio._write(studio._pp(PID), {"id": PID, "owner": "u1", "name": "T", "w": 1920, "h": 1080, "fps": 25, "clips": [], "texts": [], "audio": [], "overlays": [], "updated": 1})


class Password(WithProject):
    def test_only_the_hash_is_kept(self):
        word = "w-%d" % time.time_ns()  # made up for this run
        P.set_lock(PID, "u1", False, word)
        self.assertNotIn(word, P.LOCKS.read_text(encoding="utf-8"))
        self.assertNotIn(word, studio._pp(PID).read_text(encoding="utf-8"))
        self.assertFalse(P.locked(PID, "u1"))  # whoever set it goes on working
        P._open.clear()  # FULATO was started again
        self.assertTrue(P.locked(PID, "u1"))
        with self.assertRaises(studio.Problem):
            studio.get(PID, "u1", False)
        with self.assertRaises(studio.Problem):
            studio.get(PID, "boss", True)  # the owner of the PC needs it too
        with self.assertRaises(studio.Problem):
            P.unlock(PID, "u1", "wrong")
        P.unlock(PID, "u1", word)
        self.assertTrue(studio.get(PID, "u1", False))
        self.assertTrue(P.locked(PID, "boss"))  # opened for one account only

    def test_guessing_is_stopped(self):
        word = "w-%d" % time.time_ns()
        P.set_lock(PID, "u1", False, word)
        for _ in range(8):
            with self.assertRaises(studio.Problem):
                P.unlock(PID, "u1", "no")
        with self.assertRaisesRegex(studio.Problem, "five minutes"):
            P.unlock(PID, "u1", word)

    def test_a_stranger_cannot_lock_it(self):
        with self.assertRaises(studio.Problem):
            P.set_lock(PID, "u2", False, "abcdefgh")

    def test_the_list_hides_the_picture_of_a_locked_project(self):
        P.set_lock(PID, "u1", False, "w-%d" % time.time_ns())
        P._open.clear()
        row = studio.projects("u1", False)[0]
        self.assertEqual((row["locked"], row["thumb"]), (True, ""))
        P.forget(PID)
        self.assertNotIn("locked", studio.projects("u1", False)[0])


class OtherWindows(WithProject):
    def test_a_newer_save_is_told_once(self):
        a = lambda n, l=1: P.here(PID, "u1", False, "winaaaa", n, l)  # noqa: E731
        b = lambda n, l=1: P.here(PID, "u1", False, "winbbbb", n, l)  # noqa: E731
        a(0), b(0)
        self.assertEqual(len(a(0)["others"]), 1)
        self.assertEqual(b(0)["newer"], "")
        time.sleep(0.02)
        a(1)
        self.assertTrue(b(0)["newer"])
        self.assertEqual(a(1)["newer"], "")
        time.sleep(0.02)
        self.assertEqual(b(0, 2)["newer"], "")  # it was read again
        P.here(PID, "u1", False, "winaaaa", 0, bye=True)
        self.assertEqual(b(0, 2)["others"], [])

    def test_other_accounts_are_kept_out(self):
        with self.assertRaises(studio.Problem):
            P.here(PID, "u2", False, "winaaaa", 0)
        with self.assertRaises(studio.Problem):
            P.here(PID, "u1", False, "../x", 0)


class Isolation(WithProject):
    def test_every_action_asks_whose_project_it_is(self):
        for what in ("scan", "scanfile", "plates", "archive", "package", "whose", "hdrmeta", "snapshot", "aaf", "here", "lock"):
            with self.assertRaises(studio.Problem, msg=what):
                P.do(what, {"project": PID, "password": "abcdefgh", "ids": ["a"], "win": "winaaaa", "kind": "dcp", "papers": {"a": "b"}}, "u2", False)

    def test_folders_and_programs_only_for_the_owner(self):
        for f in (lambda: P.folders("", "x", False), lambda: P.develop("C:/a.braw", "u1", False), lambda: P.hdr_meta(PID, "j", "dovi", "", "u1", False)):
            with self.assertRaises(studio.Problem):
                f()

    def test_unknown_action(self):
        with self.assertRaises(studio.Problem):
            P.do("rm", {}, "u1", True)


class Archive(WithProject):
    def test_papers_project_and_checksums(self):
        run = {}
        with mock.patch.object(studio_media, "_start", lambda uid, kind, work: run.update(r=work({"stop": False, "pct": 0, "step": ""})) or {}), mock.patch.object(studio, "media", return_value={}):
            P.archive(PID, "u1", True, {"sum": "sha256", "papers": {"../cue sheet.csv": "a,b"}})
        out = Path(run["r"]["folder"])
        self.assertTrue(out.is_relative_to(studio.OUT_DIR))
        names = sorted(x.relative_to(out).as_posix() for x in out.rglob("*") if x.is_file())
        self.assertEqual(names, ["manifest.sha256", "papers/..cue sheet.csv", "project/T.fulato"])
        self.assertNotIn("owner", json.loads((out / "project" / "T.fulato").read_text(encoding="utf-8"))["project"])
        self.assertEqual(len((out / "manifest.sha256").read_text(encoding="utf-8").splitlines()), 2)


class Faults(unittest.TestCase):
    sr = 48000

    def wave(self, level=0.3):
        t = np.arange(self.sr * 2) / self.sr
        return (np.sin(2 * np.pi * 220 * t) * level).astype(np.float32)

    def test_clean_sound_has_none(self):
        self.assertEqual(P.sound_faults(self.wave(), self.sr), [])

    def test_clipping_and_a_click(self):
        x = np.clip(self.wave(2.0), -1, 1)
        self.assertIn("clip", {f["k"] for f in P.sound_faults(x, self.sr)})
        y = self.wave(0.05)
        y[self.sr] += 0.8
        f = [q for q in P.sound_faults(y, self.sr) if q["k"] == "click"]
        self.assertEqual(len(f), 1)
        self.assertAlmostEqual(f[0]["t"], 1, delta=0.01)

    def test_room_tone_is_even_and_calm(self):
        r = np.random.default_rng(1)
        x = r.normal(0, 0.004, self.sr * 4).astype(np.float32)
        x[: self.sr * 2] += self.wave()  # speech first, then the empty room
        y, at = P.room(x, self.sr, 5)
        self.assertEqual(len(y), self.sr * 5)
        self.assertGreaterEqual(at, 2)
        lev = np.sqrt((y[self.sr // 2: -self.sr // 2].reshape(-1, self.sr // 10) ** 2).mean(1))
        self.assertLess(lev.max(), 0.01)
        self.assertGreater(lev.min(), 0.002)
        with self.assertRaises(studio.Problem):
            P.room(np.zeros(self.sr * 3, np.float32), self.sr, 5)


class Papers(unittest.TestCase):
    def test_formulas_stay_text(self):
        with tempfile.TemporaryDirectory() as d:
            P._csv(f := Path(d) / "a.csv", [["=1+1", "ok", 5]])
            self.assertIn("'=1+1,ok,5", f.read_text(encoding="utf-8-sig"))

    def test_names_are_safe(self):
        self.assertEqual(P._safe('../a<b>:c'), "abc")

    def test_folder_tree_twice(self):
        with tempfile.TemporaryDirectory() as d, mock.patch("assistant.studio_set.folder", return_value=Path(d)):
            self.assertEqual(P.folders("", "Film", True)["made"], len(P.FOLDERS))
            self.assertEqual(P.folders("", "Film", True)["made"], 0)


class Bins(unittest.TestCase):
    def test_a_lock_is_kept(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(studio_media, "LIB", Path(d)):
            studio_media.change("u1", {"bins": [{"id": "aaaaaaaa", "name": "A", "lock": True}, {"id": "bbbbbbbb", "name": "B", "lock": "yes"}]})
            self.assertEqual([b.get("lock") for b in studio_media.library("u1")["bins"]], [True, None])


class Export(unittest.TestCase):
    def test_a_note_in_the_file(self):
        self.assertEqual(R.spec({"note": "Made with\nAI " + "x" * 500})["note"][:12], "Made with AI")
        self.assertLessEqual(len(R.spec({"note": "x" * 900})["note"]), 300)
        self.assertFalse(R.spec({}).get("note"))


class ByAi(unittest.TestCase):
    def test_a_result_is_marked(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(studio, "MEDIA", Path(d) / "media.json"):
            studio._write(studio.MEDIA, {"abc": {"id": "abc", "name": "a.wav", "kind": "audio", "path": "x", "owner": "u1"}})
            studio.by_ai({"id": "abc"}, "voice")
            self.assertEqual(studio._read(studio.MEDIA)["abc"]["ai"], "voice")


if __name__ == "__main__":
    unittest.main()
