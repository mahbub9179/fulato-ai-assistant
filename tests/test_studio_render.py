"""The render queue's settings and the studio's settings: what is kept, what is corrected, and what the picture gets."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assistant import studio, studio_ai, studio_render as R, studio_set as X


class Spec(unittest.TestCase):
    def test_defaults(self):
        s = R.spec({})
        self.assertEqual((s["fmt"], s["codec"], s["ac"], s["sr"], s["on"], s["aon"]), ("mp4", "h264", "aac", 48000, True, True))

    def test_wrong_pairs_are_corrected(self):
        s = R.spec({"fmt": "webm", "codec": "prores", "ac": "pcm", "alpha": True, "sr": 96000})
        self.assertEqual((s["codec"], s["ac"], s["sr"], s["alpha"]), ("vp9", "opus", 48000, True))
        self.assertFalse(R.spec({"fmt": "mp4", "alpha": True})["alpha"])
        self.assertEqual(R.spec({"fmt": "mxf", "srt": "embed"})["srt"], "srt")

    def test_nothing_to_export(self):
        with self.assertRaises(studio.Problem):
            R.spec({"on": False, "aon": False})
        with self.assertRaises(studio.Problem):
            R.spec({"part": [2, 2]})

    def test_names_cannot_leave_the_folder(self):
        s = R.spec({"name": "..\\..\\x:y", "sub": "../../a/../b"})
        self.assertNotRegex(s["name"], r"[\\/:]")
        self.assertEqual(s["sub"], "a/b")

    def test_folder_only_for_the_owner(self):
        with tempfile.TemporaryDirectory() as d:
            s = R.spec({"dir": d})
            self.assertEqual(R.folder_of(s, True), Path(d).resolve())
            self.assertEqual(R.folder_of(s, False), studio.OUT_DIR)

    def test_sizes(self):
        pr = {"w": 1920, "h": 1080}
        self.assertEqual(R._size(pr, R.spec({"w": 1080, "h": 1920}))[0]["h"], 1920)
        view, vf, w, h = R._size(pr, R.spec({"w": 1440, "h": 1080, "par": 1.3333}))
        self.assertEqual((w, h, view["w"]), (1440, 1080, 1920))
        self.assertIn("pad=1080:1920", R._size(pr, R.spec({"w": 1080, "h": 1920, "scale": "fit"}))[1][1])

    def test_same_as_project(self):
        pr = {"w": 1920, "h": 1080, "set": {"res": "3840x2160", "cs": "2020", "gm": "pq", "nits": 600}}
        s = R.resolved(R.spec({}), pr)
        self.assertEqual((s["w"], s["h"], s["cs"], s["gm"], s["nits"]), (3840, 2160, "2020", "pq", 600))
        own = R.resolved(R.spec({"w": 1280, "h": 720, "cs": "709", "gm": "24", "nits": 1000}), pr)
        self.assertEqual((own["w"], own["h"], own["cs"], own["gm"], own["nits"]), (1280, 720, "709", "24", 1000))

    def test_cover_is_kept_only_when_asked(self):
        self.assertFalse(R.spec({}).get("cov"))
        self.assertTrue(R.spec({"cov": True})["cov"])

    def test_chapters_and_subtitles(self):
        m = [{"t": 1, "name": "A", "color": "#111111"}, {"t": 3, "name": "", "color": "#222222"}]
        self.assertEqual(R.chapters(m, "all", 0, 5), [[0, "Start"], [1, "A"], [3, "Chapter 2"]])
        self.assertEqual(R.chapters(m, "#222222", 3, 5), [[0, "Chapter 2"]])
        t = R._srt([{"start": 1, "dur": 1, "text": "Hi"}, {"start": 9, "dur": 1, "text": "no"}], 0.5, 5, False)
        self.assertEqual(t, "1\n00:00:00,500 --> 00:00:01,500\nHi\n")
        self.assertTrue(R._srt([{"start": 0, "dur": 1, "text": "Hi"}], 0, 5, True).startswith("WEBVTT"))


class Queue(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        p = mock.patch.object(studio, "PROJECTS", Path(self.d.name))
        p.start()
        self.addCleanup(p.stop)
        studio._write(studio._pp("aabbccddee"), {"id": "aabbccddee", "owner": "u1", "name": "T", "w": 1920, "h": 1080, "clips": [], "texts": [], "audio": [], "overlays": []})

    def test_add_order_edit_remove(self):
        a = ("aabbccddee", "u1", False)
        new = R.add(*a, [{"name": "a"}, {"name": "b"}])
        ids = [j["id"] for j in new]
        self.assertEqual([j["s"]["name"] for j in R.order(*a, ids[::-1])], ["b", "a"])
        R.edit(*a, ids[0], {"name": "c", "kbps": 5000})
        q = R.queue(*a)
        self.assertEqual((q[1]["s"]["name"], q[1]["s"]["kbps"], q[1]["st"]), ("c", 5000, "ready"))
        self.assertEqual(len(R.remove(*a, [ids[1]])), 1)

    def test_other_accounts_are_kept_out(self):
        with self.assertRaises(studio.Problem):
            R.queue("aabbccddee", "u2", False)
        with self.assertRaises(studio.Problem):
            R.add("aabbccddee", "u2", False, [{}])

    def test_a_job_left_running_is_marked(self):
        a = ("aabbccddee", "u1", False)
        j = R.add(*a, [{}])[0]
        R._job("aabbccddee", j["id"], st="running")
        self.assertEqual(R.queue(*a)[0]["st"], "cancelled")


class Settings(unittest.TestCase):
    def test_only_known_values(self):
        s = X.clean({"res": "3840x2160", "fps": 24, "opt": "zz", "lufs": -99, "subcol": "red", "x": 1, "sync": True}, "project")
        self.assertEqual(s, {"res": "3840x2160", "fps": 24, "lufs": -40, "sync": True})
        self.assertEqual(X.clean({"res": "10x9999"}, "project"), {})

    def test_canvas_keeps_the_shape(self):
        self.assertEqual(X.canvas("3840x2160"), (1920, 1080))
        self.assertEqual(X.canvas("2160x3840"), (1080, 1920))

    def test_every_setting_is_described(self):
        seen = set()
        for i in X.items("project", "system", "user"):
            self.assertNotIn(i["k"], seen)
            seen.add(i["k"])
            if i["t"] in ("sel", "radio"):
                self.assertIn(i["d"], [o[0] for o in i["o"]], i["k"])

    def test_prefs_of_a_member_hold_no_folders(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(X, "PREFS", Path(d)):
            self.assertEqual(X.save_prefs("m1", False, {"cachedir": d, "roots": [d], "still": 5}), {"still": 5})
            self.assertEqual(X.prefs("m1"), {"still": 5})
            self.assertEqual(X.prefs("m2"), {})
            X.save_prefs("own", True, {"gpu": "cuda"})
            self.assertEqual(X.allowed("own", {"h264": ["nvenc", "qsv", "cpu"]}), {"h264": ["nvenc", "cpu"]})

    def test_workers_follow_the_memory_limit(self):
        with mock.patch.object(X, "prefs", lambda u: {"ram": 4}):
            self.assertEqual(X.workers("u"), ["--workers", "2", "--low-memory-mode"])
        with mock.patch.object(X, "prefs", lambda u: {}):
            self.assertEqual(X.workers("u"), [])

    def test_the_look_of_the_settings(self):
        got = X.look({"set": {"cm": "aces", "rawon": "project", "rawiso": 1600, "rawwb": 3200}})
        self.assertEqual(got["raw"]["n"][0]["p"], {"exp": 1.0, "temp": -0.48})
        self.assertEqual(got["end"]["n"][0]["k"], "cst")
        self.assertEqual(X.look({"set": {}}), {})

    def test_subtitle_limits(self):
        w = [(i * 0.4, i * 0.4 + 0.3, x) for i, x in enumerate("one two three four five six seven eight.".split())]
        one = studio_ai.lines(w, {"chars": 14, "lines": 1, "least": 1})
        self.assertTrue(all(len(x["text"]) <= 14 for x in one))
        two = studio_ai.lines(w, {"chars": 14, "lines": 2, "least": 1})
        self.assertTrue(all(len(l) <= 14 for x in two for l in x["text"].split("\n")) and len(two) < len(one))
        self.assertEqual(json.loads(json.dumps(one)), one)


if __name__ == "__main__":
    unittest.main()
