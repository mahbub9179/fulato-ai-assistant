"""The render queue's settings and the studio's settings: what is kept, what is corrected, and what the picture gets."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assistant import studio, studio_ai, studio_film, studio_render as R, studio_set as X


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


class Hdr(unittest.TestCase):
    def test_ten_bits_and_the_master_brightness(self):
        s = {**R.spec({"codec": "h265", "gm": "pq", "cs": "2020"}), "nits": 2000, "white": 250}
        a, pix = R._vcodec(s, "cpu")
        self.assertEqual(pix, "yuv420p10le")
        x = a[a.index("-x265-params") + 1]
        self.assertIn("L(20000000,50):max-cll=250,250", x)
        self.assertIn("G(8500,39850)B(6550,2300)R(35400,14600)", x)
        self.assertEqual(a[a.index("-profile:v") + 1], "main10")
        self.assertEqual(R._vcodec(s, "nvenc")[1], "p010le")

    def test_other_files_stay_as_they_were(self):
        for v in ({"codec": "h265"}, {"codec": "h264", "gm": "pq"}, {"codec": "h265", "gm": "pq", "prof": "main"}):
            a, pix = R._vcodec({**R.spec(v), "nits": 1000, "white": 203}, "cpu")
            self.assertEqual(pix, "yuv420p", v)
            self.assertNotIn("master-display", " ".join(a))


class OneFrame(unittest.TestCase):
    def test_one_frame_only_as_a_picture(self):
        self.assertEqual(R.spec({"fmt": "seq", "codec": "png", "part": [1, 1.0333]})["part"], [1, 1.033])
        with self.assertRaises(studio.Problem):
            R.spec({"fmt": "mp4", "part": [1, 1.0333]})


class Brief(unittest.TestCase):
    def test_only_short_troubles_are_tried_again(self):
        for x in ("page.goto failed error=net::ERR_NO_BUFFER_SPACE at http://localhost:1/", "read ECONNRESET", "Protocol error: Target closed"):
            self.assertTrue(R._BRIEF.search(x), x)
        for x in ("ENOSPC: no space left on device", "net::ERR_FILE_NOT_FOUND", "SyntaxError: Unexpected token"):
            self.assertFalse(R._BRIEF.search(x), x)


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
            self.assertEqual(X.workers("u"), ["--tabs", "2"])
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

    def test_backups_follow_the_preferences(self):
        pr = {"id": "p1", "clips": [{"id": "c"}]}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(studio, "HISTORY", Path(d)):
            files = lambda: sorted((Path(d) / "p1").glob("*.json"))  # noqa: E731
            clock = [1_800_000_000.0]
            with mock.patch.object(studio.time, "time", lambda: clock[0]), \
                    mock.patch.object(X, "full", lambda u: {"backup": True, "every": 5, "keep": 3}):
                for minutes in (0, 2, 5, 11, 17, 23):  # the one after two minutes is too early
                    clock[0] = 1_800_000_000.0 + minutes * 60
                    studio._snapshot(pr, uid="u")
                self.assertEqual([round((int(f.stem) / 1000 - 1_800_000_000) / 60) for f in files()], [11, 17, 23])
            with mock.patch.object(X, "full", lambda u: {"backup": False, "every": 1, "keep": 9}):
                studio._snapshot(pr, uid="u")
            self.assertEqual(len(files()), 3)

    def test_small_copies_of_big_videos_follow_the_preferences(self):
        big = {"duration": 3, "has_audio": False, "w": 3840, "h": 2160}
        for on in (True, False):
            with tempfile.TemporaryDirectory() as d, mock.patch.object(studio, "MEDIA", Path(d) / "m.json"), \
                    mock.patch("assistant.studio_files.probe", lambda p: big), mock.patch("assistant.studio_files.make_proxy") as made, \
                    mock.patch.object(X, "full", lambda u, on=on: {"autoproxy": on}):
                f = Path(d) / "big.mp4"
                f.write_bytes(b"x")
                studio.add_media(f, "u")
                self.assertEqual(made.called, on)


class ColorTags(unittest.TestCase):
    """A video whose color tags are incomplete looks wrong in a browser, so the editor shows a copy with full tags."""
    def gap(self, **k):
        return studio.color_gap({"codec_name": "h264", "height": 720, "pix_fmt": "yuv420p", **k})

    def test_only_videos_browsers_misread(self):
        full = {"color_space": "bt709", "color_transfer": "bt709", "color_primaries": "bt709"}
        self.assertEqual(self.gap(**full, color_range="pc"), 0)
        self.assertEqual(self.gap(), 0)
        self.assertEqual(self.gap(color_space="bt709", color_range="tv"), 0)
        self.assertEqual(self.gap(color_space="bt2020nc", color_range="pc"), 0)
        self.assertEqual(studio.color_gap({}), 0)
        self.assertEqual(self.gap(color_space="bt709", color_range="pc"), ["h264", 1, 1])
        self.assertEqual(self.gap(color_space="bt470bg", pix_fmt="yuvj420p"), ["h264", 5, 1])
        self.assertEqual(self.gap(color_space="smpte170m", color_range="tv"), ["h264", 5, 0])
        self.assertEqual(self.gap(height=480), 0)


class Fonts(unittest.TestCase):
    """The renderer replaces a system font the page does not declare, so every font of a text must be declared."""
    def test_every_font_of_a_text_is_declared(self):
        import re
        with tempfile.TemporaryDirectory() as d:
            have = set(re.findall(r"font-family:'([^']+)'", studio.FONT_FACES + studio._own_fonts(Path(d))))
        want = {f.strip(" '") for v in studio.FONTS.values() for f in v.split(",")} - {"sans-serif", "serif", "monospace"}
        self.assertEqual(want - have, set())


class Cut(unittest.TestCase):
    """A clip cut in two looks the same as before: what repeats goes on where it was."""
    def test_a_repeating_move_goes_on(self):
        lp = {"d": 0.4, "ease": "none"}
        whole, rest = studio_film._loop("#a", {}, {}, lp, 0, 2, True), studio_film._loop("#a", {}, {}, lp, 0.7, 1.3, True, 0.7)
        self.assertIn("{totalTime:0},{totalTime:2,", whole)
        self.assertIn("{totalTime:0.7},{totalTime:2.0,", rest)
        self.assertIn("repeat:5,", rest)

    def test_a_move_that_has_not_begun_starts_later(self):
        k = next(iter(studio.MOTION["loop"]))
        self.assertTrue(studio_film._anim_loop('"#a"', k, 1, 2, -0.05)[0].endswith(",1.05);"))

    def test_a_start_effect_plays_only_what_was_left(self):
        lp = {"d": 0.5, "ease": "none", "at": "in"}
        self.assertIn("{time:0.2},{time:0.5,duration:0.3,", studio_film._once("#a", {}, {}, lp, 1, 2, 0.2))
        self.assertTrue(studio_film._once("#a", {}, {"opacity": 0}, lp, 1, 2, 0.6).startswith('tl.set('))
        self.assertIn(",1);", studio_film._once("#a", {}, {}, lp, 1, 2, 0))
        self.assertIn("duration:0.2,", studio_film._once("#a", {}, {}, lp, 1, 0.2, 0))
        self.assertIn("duration:0.5,", studio_film._once("#a", {}, {}, lp, 1, 0.2, 0, 1.8))

    def test_only_sane_values_are_kept(self):
        self.assertEqual(studio._tag({"lt": "x"}), {})
        self.assertEqual(studio._tag({"lt": 1.23456}), {"lt": 1.2346})
        self.assertEqual(studio._tag({"lt": -4}), {})
        self.assertEqual(studio._gone(-0.05), {"lo": -0.05})

    def test_the_graph_of_a_group_keeps_its_clock(self):
        from assistant import studio_gfx
        g = {"n": [{"id": "a", "k": "noise", "x": 0, "y": 0, "p": {}}], "l": [{"a": "in", "b": "a", "i": 0}, {"a": "a", "b": "out", "i": 0}]}
        st = studio_gfx.steps({"groups": [{"id": "gg", "pre": g}]}, {"gfx": g, "grp": "gg", "lt": 1.5}, 4, 2, 6)
        self.assertEqual([(x["t0"], x["dur"], x.get("gone", 0)) for x in st], [(2.5, 3.5, 0), (4, 2, 1.5)])


class Previews(unittest.TestCase):
    def test_ends_with_the_engine_when_it_is_ended_by_force(self):
        import subprocess
        import sys
        import time

        from assistant import sandbox
        if not sandbox.available():
            self.skipTest("Windows only")
        code = ("import subprocess,sys,time\nfrom assistant import sandbox\n"
                "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'],stdout=subprocess.DEVNULL)\n"
                "print(p.pid if sandbox.end_with_us(p) else 0,flush=True);time.sleep(60)")
        boss = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            pid = int(boss.stdout.readline())
            self.assertTrue(pid)
        finally:
            boss.kill()  # only the engine itself, no tidying up
            boss.wait()
            boss.stdout.close()
        import psutil
        for _ in range(50):
            if not psutil.pid_exists(pid):
                break
            time.sleep(0.1)
        self.assertFalse(psutil.pid_exists(pid))


class Lost(unittest.TestCase):
    """Files that were moved or deleted: they are named, and found again in a folder."""

    def setUp(self):
        import tempfile
        from unittest import mock
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        from PIL import Image
        (self.dir / "new" / "deep").mkdir(parents=True)
        Image.new("RGB", (40, 30)).save(self.dir / "new" / "deep" / "A.png")
        Image.new("RGB", (41, 30)).save(self.dir / "new" / "b.png")
        old = self.dir / "old"
        self.items = {"m1": {"path": str(old / "a.png"), "name": "a.png", "kind": "image", "w": 40, "h": 30, "owner": "u"},
                      "m2": {"path": str(old / "b.png"), "name": "b.png", "kind": "image", "w": 40, "h": 30, "owner": "u"},
                      "m3": {"path": str(self.dir / "new" / "b.png"), "name": "b.png", "kind": "image", "w": 41, "h": 30, "owner": "u"}}
        f = self.dir / "media.json"
        f.write_text(json.dumps(self.items), encoding="utf-8")
        for t, v in ((studio, f),):
            m = mock.patch.object(t, "MEDIA", v)
            m.start()
            self.addCleanup(m.stop)

    def test_missing_files_are_known(self):
        self.assertEqual(studio.lost(self.items), {"m1", "m2"})
        with self.assertRaisesRegex(studio.Problem, "a.png is missing"):
            studio.media_path("m1")

    def test_only_the_same_file_is_taken(self):
        from assistant import studio_media
        r = studio_media.find(str(self.dir), "u", True)
        self.assertEqual((r["found"], r["missing"]), (["m1"], 1))  # b.png there has another size
        self.assertTrue(studio.media_path("m1").is_file())
        self.assertEqual(studio.lost(studio.media()), {"m2"})

    def test_only_the_owner_may_look(self):
        from assistant import studio_media
        with self.assertRaises(studio.Problem):
            studio_media.find(str(self.dir), "u", False)


class Heard(unittest.TestCase):
    """Which sound captions listen to."""
    M = {"v": {"kind": "video", "has_audio": True, "duration": 9, "name": "v"}, "p": {"kind": "image", "duration": 0, "name": "p"}, "a": {"kind": "audio", "duration": 9, "has_audio": True, "name": "a"}}
    PR = {"clips": [{"media": "p", "in": 0, "out": 2, "speed": 1, "volume": 1}, {"media": "v", "in": 1, "out": 5, "speed": 2, "volume": 1}], "overlays": [], "audio": [{"media": "a", "in": 1, "out": 4, "start": 3, "volume": 1}]}

    def run_with(self, said, source=""):
        with mock.patch.object(studio, "media", lambda: self.M), mock.patch.object(studio_ai, "_step", lambda *a: None), \
                mock.patch.object(studio_ai, "words_of", lambda mid, *a: said.get(mid, [])):
            return studio_ai._captions("x", self.PR, {"source": source, "words": 8})["captions"]

    def test_the_video_first_then_the_voice_over(self):
        v, a = [{"s": 2, "e": 3, "w": "film"}], [{"s": 0.2, "e": 0.5, "w": "cut"}, {"s": 1.5, "e": 2, "w": "voice"}]
        self.assertEqual([(c["text"], c["start"]) for c in self.run_with({"v": v, "a": a})], [("film", 2.5)])
        self.assertEqual([(c["text"], c["start"]) for c in self.run_with({"a": a})], [("voice", 3.5)])
        self.assertEqual([c["text"] for c in self.run_with({"v": v, "a": a}, "tracks")], ["voice"])
        self.assertEqual([c["text"] for c in self.run_with({"v": v, "a": a}, "all")], ["film voice"])

    def test_a_switched_off_voice_is_not_heard(self):
        pr = {**self.PR, "clips": [], "audio": [{**self.PR["audio"][0], "off": True}]}
        with mock.patch.object(studio, "media", lambda: self.M):
            self.assertEqual(studio_ai.spoken_parts(pr), ([], []))


if __name__ == "__main__":
    unittest.main()
