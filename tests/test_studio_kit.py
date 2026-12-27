"""The creator tools: private words, things that move, lag, packs, what happens after an export, and damaged projects."""
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np

from assistant import studio, studio_ai as A, studio_kit as K, studio_kit_auto as AUTO, studio_kit_stock as STOCK, studio_render as R, studio_shelf as S

PID = "aabbccddee"


def line(*words):
    return [(i * 100, 0, 90, 20, w) for i, w in enumerate(words)]


def pack(more=None, **files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("My pack/pack.json", json.dumps({"name": "Glow", "version": "1.0", "items": [{"type": "shader", "name": "Soft", "file": "s.glsl", "p": {"a": 3}}], **(more or {})}))
        z.writestr("My pack/s.glsl", "void main(){}")
        for n, t in files.items():
            z.writestr("My pack/" + n.replace("_", "."), t)
    return b.getvalue()


class Own(unittest.TestCase):
    """Every folder of this module is a throw-away one."""
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = d = Path(t.name)
        for o, k, n in ((K, "ROOT", "kit"), (K, "PACKS", "packs"), (studio, "PROJECTS", "p"), (studio, "HISTORY", "h"), (studio, "DERIVED", "made"), (studio, "OUT_DIR", "out")):
            (d / n).mkdir()
            m = mock.patch.object(o, k, d / n)
            m.start()
            self.addCleanup(m.stop)


class OwnFiles(Own):
    """Small files are found only through our own list: never another person's, never by a made-up name."""
    BAD = ("", "..", "../index", "..\\index", "index", "ffffffffffff", "C:/Windows/win", "a" * 400)

    def setUp(self):
        super().setUp()
        for o, k, n in ((S, "ROOT", "shelf"), (STOCK, "FONTS", "fonts"), (A, "LUTS", "luts")):
            (self.d / n).mkdir()
            m = mock.patch.object(o, k, self.d / n)
            m.start()
            self.addCleanup(m.stop)

    def test_models_and_stills(self):
        i = S.add("model", "cup.glb", b"x", "me")["id"]
        self.assertEqual(S.path("model", i, "me").read_bytes(), b"x")
        self.assertIsNone(S.path("model", i, "you"))
        self.assertIsNone(S.path("still", i, "me"))
        self.assertIsNone(S.path("../shelf/model", i, "me"))
        self.assertRaises(studio.Problem, S.remove, "model", i, "you")
        for b in self.BAD:
            self.assertIsNone(S.path("model", b, "me"), b)
            self.assertRaises(studio.Problem, S.remove, "model", b, "me")
        self.assertRaises(studio.Problem, S.items, "../model", "me")
        S.remove("model", i, "me")
        self.assertIsNone(S.path("model", i, "me"))
        self.assertEqual([x.name for x in (self.d / "shelf" / "model").iterdir()], ["index.json"])

    def test_fonts(self):
        (self.d / "fonts" / "0123456789ab.ttf").write_bytes(b"f")
        (self.d / "fonts" / "index.json").write_text(json.dumps({"0123456789ab": {"owner": "me", "ext": ".ttf"}, "../../x": {"owner": "me", "ext": ".ttf"}}), encoding="utf-8")
        self.assertEqual(K.font_file("0123456789ab", "me").read_bytes(), b"f")
        self.assertIsNone(K.font_file("0123456789ab", "you"))
        for b in (*self.BAD, "../../x", None):
            self.assertIsNone(K.font_file(b, "me"), b)

    def test_luts(self):
        cube = "LUT_3D_SIZE 2\n" + "\n".join(f"{r} {g} {b}" for b in (0, 1) for g in (0, 1) for r in (0, 1))
        i = A.add_lut("look.cube", cube.encode(), "me")["id"]
        self.assertRaises(studio.Problem, A.delete_lut, i, "you", False)
        for b in self.BAD:
            self.assertRaises(studio.Problem, A.delete_lut, b, "me", True)
        self.assertTrue((self.d / "luts" / f"{i}.cube").is_file())
        A.delete_lut(i, "me", False)
        self.assertFalse((self.d / "luts" / f"{i}.cube").exists())


class Private(unittest.TestCase):
    def kinds(self, *w):
        return [k for _, _, k in K.secret_words(line(*w))]

    def test_a_card_in_groups(self):
        self.assertEqual(K.secret_words(line("Card", "4242", "4242", "4242", "4242"))[0], (1, 4, "card"))
        self.assertNotIn("card", self.kinds("4242", "4242", "4242", "4243"))
        self.assertNotIn("card", self.kinds("0000", "0000", "0000", "0000"))

    def test_mail_words_after_a_label_and_phone(self):
        self.assertEqual(self.kinds("Write", "to", "me@example.com"), ["email"])
        self.assertEqual(K.secret_words(line("API-key:", "abc", "def")), [(1, 2, "secret")])
        self.assertEqual(self.kinds("+1", "(202)", "555-0143"), ["phone"])

    def test_ordinary_text_stays(self):
        self.assertEqual(self.kinds("Open", "the", "door", "at", "10:30"), [])


class Moves(unittest.TestCase):
    def test_one_face_is_one_thing(self):
        l = K.follow([(i * 0.2, "face", 0.1 + i * 0.01, 0.2, 0.1, 0.2) for i in range(10)])
        self.assertEqual(len(l), 1)
        self.assertEqual((l[0]["n"], l[0]["a"], l[0]["b"]), (10, 0, 1.8))
        self.assertAlmostEqual(l[0]["path"][-1][1], 0.09, 4)

    def test_far_apart_is_two_and_an_instant_is_nothing(self):
        self.assertEqual(len(K.follow([(i * 0.2, "face", x, 0.2, 0.1, 0.2) for i in range(6) for x in (0.05, 0.8)])), 2)
        self.assertEqual(K.follow([(0, "face", 0.1, 0.1, 0.1, 0.1)]), [])


class Sound(unittest.TestCase):
    def test_lag(self):
        x = np.random.default_rng(1).normal(size=16000)
        for by in (0, 400, -250):
            y = np.roll(np.r_[x, np.zeros(1000)], by)
            got, sure = K._lag(x, y, 8000, 0.5)
            self.assertAlmostEqual(got, by / 8000, 3)
            self.assertGreater(sure, 10)

    def test_a_voice_between_the_words(self):
        r, x = np.random.default_rng(2), np.zeros(16000 * 4)
        for a, b in ((0.5, 1), (1.5, 1.9), (2.5, 3)):  # word, "um", word
            x[int(a * 16000):int(b * 16000)] = r.normal(size=int(b * 16000) - int(a * 16000)) * 0.2
        x += r.normal(size=len(x)) * 0.0005
        l = K.unsaid(x, [{"s": 0.5, "e": 1}, {"s": 2.5, "e": 3}])
        self.assertEqual(len(l), 1)
        self.assertAlmostEqual(l[0][0], 1.5, 1)
        self.assertEqual(K.unsaid(x, []), [])


class Packs(Own):
    def test_versions_and_switch(self):
        K.pack_add("u1", pack())
        p = K.pack_add("u1", pack({"version": "2.0"}))["l"][0]
        self.assertEqual((p["ver"], len(p["vers"]), p["items"][0]["p"]), ("2.0", 2, {"a": 1}))
        p = K.pack_set("u1", p["id"], True, p["vers"][1]["f"])["l"][0]
        self.assertEqual((p["ver"], len(p["vers"])), ("1.0", 2))
        self.assertFalse(K.pack_set("u1", p["id"], False, "")["l"][0]["on"])
        self.assertEqual(K.packs("u2"), {"l": []})
        for f in (lambda: K.pack_set("u2", p["id"], True, ""), lambda: K.pack_remove("u2", p["id"]), lambda: K.pack_set("u1", "../p", True, "")):
            self.assertRaises(studio.Problem, f)
        self.assertEqual(K.pack_remove("u1", p["id"]), {"l": []})

    def test_the_sixth_version_drops_the_first(self):
        for i in range(6):
            p = K.pack_add("u1", pack({"version": str(i)}))["l"][0]
        self.assertEqual([v["ver"] for v in p["vers"]], ["5", "4", "3", "2", "1"])
        self.assertEqual(len(list((self.d / "packs" / p["id"] / "v").glob("*.zip"))), 5)

    def test_bad_packs(self):
        for b in (b"no zip", pack({"name": ""}), pack({"items": []}), pack({"items": [{"type": "shader", "file": "../../x"}]}), pack({"items": [{"type": "shader", "file": "none.glsl"}]}),
                  pack({"items": [{"type": "sound", "file": "run.exe"}]}, run_exe="x"), pack({"items": [{"type": "lut", "file": "../a.cube"}]})):
            self.assertRaises(studio.Problem, K.pack_add, "u1", b)
        self.assertEqual(K.packs("u1"), {"l": []})


class After(Own):
    BOT = "https://api.telegram.org/bot12345:" + "x" * 35 + "/sendMessage?chat_id=7"

    def test_only_what_can_work(self):
        self.assertEqual(K.after_clean({"power": "explode", "evil": 1}), {"open": False, "copy": "", "hook": "", "up": "", "power": ""})
        for v in ({"hook": "ftp://x"}, {"copy": str(self.d / "none")}, {"up": "-config x:y"}, {"up": "drive"}):
            self.assertRaises(studio.Problem, K.after_clean, v)

    def test_the_secret_part_never_comes_back(self):
        a = K.after_set("u1", True, {"hook": self.BOT})["after"]["hook"]
        self.assertNotIn("x" * 20, a)
        K.after_set("u1", True, {"hook": a, "open": True})  # the masked address means the kept one
        self.assertEqual(K.conf("u1")["after"]["hook"], self.BOT)
        self.assertRaises(studio.Problem, K.after_set, "u1", False, {})

    def test_each_service_in_its_words(self):
        d = {"event": "test", "text": "Hi"}
        u, b = AUTO._said(self.BOT, d)
        self.assertEqual((u, b), (self.BOT.split("?")[0], {"chat_id": "7", "text": "Hi"}))
        self.assertRaises(studio.Problem, AUTO._said, self.BOT.split("?")[0], d)
        self.assertEqual(AUTO._said("https://discord.com/api/webhooks/1/a", d)[1], {"content": "Hi"})
        self.assertEqual(AUTO._said("https://hooks.slack.com/services/a", d)[1], {"text": "Hi"})
        self.assertEqual(AUTO._said("https://example.com/x", d)[1], d)

    def test_copy_upload_and_message(self):
        f, to = self.d / "out" / "film.mp4", self.d / "copies"
        f.write_bytes(b"film")
        to.mkdir()
        tool = self.d / "up.py"
        tool.write_text("import shutil, sys\nshutil.copy(sys.argv[1], sys.argv[2].split(':', 1)[1])\n")
        up = self.d / "cloud"
        up.mkdir()
        K._keep("u1", adapt={"cloud": f'"{sys.executable}" "{tool}" {{file}} {{to}}'}, after={"copy": str(to), "up": f"drive:{up}", "hook": "https://example.com/x"})
        with mock.patch("assistant.studio_kit_auto._hook", return_value="") as h:
            self.assertEqual(K.after("u1", True, {"out": str(f), "size": 4}, False, "T"), "")
        self.assertEqual(((to / "film.mp4").read_bytes(), (up / "film.mp4").read_bytes()), (b"film", b"film"))
        self.assertEqual(h.call_args[0][1]["event"], "export.done")
        with mock.patch("assistant.studio_kit_auto._hook", return_value="") as h:
            K.after("u1", True, {"err": "full"}, False, "T")
            self.assertEqual(h.call_args[0][1]["event"], "export.failed")
            self.assertEqual(K.after("u1", False, {"out": str(f)}, True, "T"), "")
            self.assertEqual(h.call_count, 1)

    def test_a_failed_upload_is_told(self):
        f = self.d / "out" / "film.mp4"
        f.write_bytes(b"film")
        K._keep("u1", adapt={"cloud": f'"{sys.executable}" -c "raise(SystemExit(\'full\'))"'}, after={"up": "drive:x"})
        self.assertIn("The upload failed: full", K.after("u1", True, {"out": str(f)}, False, "T"))


class Programs(Own):
    def test_a_value_is_always_one_argument(self):
        c = K._cmd(f'"{sys.executable}" run --to={{to}} {{file}}', {"to": "a b & del", "file": "x y.mp4"})
        self.assertEqual(c[1:], ["run", "--to=a b & del", "x y.mp4"])
        self.assertEqual(K._cmd("no-such-program-here {file}", {}), [])
        self.assertEqual(K._cmd('"open', {}), [])

    def test_only_the_owner_at_the_pc(self):
        for a, l in ((False, True), (True, False)):
            self.assertRaises(studio.Problem, K.adapter_set, "u1", a, l, "cloud", sys.executable)


class Damaged(Own):
    def test_found_and_mended(self):
        f, h = self.d / "p" / f"{PID}.json", self.d / "h" / PID
        h.mkdir()
        f.write_text("{ broken")
        for i in (1, 2):
            studio._write(h / f"{i}.json", {"at": i, "project": {"id": PID, "owner": "u1", "name": f"V{i}", "clips": []}})
        self.assertEqual(K.broken("u2", False), {"l": []})
        self.assertRaises(studio.Problem, K.mend, PID, "u2", False)
        self.assertEqual(K.broken("u1", False)["l"][0]["name"], "V2")
        self.assertEqual(K.mend(PID, "u1", False), {"id": PID, "name": "V2"})
        self.assertEqual(studio._read(f)["name"], "V2")
        self.assertEqual(f.with_suffix(".damaged").read_text(), "{ broken")
        self.assertEqual(K.broken("u1", False), {"l": []})


class Rendering(unittest.TestCase):
    def test_a_row_of_a_table(self):
        pr = {"texts": [{"id": "t", "text": "{{Name}} {{other}}", "said": 1}, {"id": "e", "text": "{{empty}}"}], "overlays": [], "clips": [{"id": "c1", "media": "a", "in": 1, "out": 5, "speed": 2, "gfx": {"n": [{"p": {"t": "{{name}}"}}]}}]}
        with mock.patch.object(studio, "media", return_value={"b": {"kind": "image", "owner": "u1"}}):
            o = R.filled(pr, {"fill": {"name": "Mug", "Empty": ""}, "swap": {"c1": "b"}}, "u1", False)
            self.assertEqual([t["text"] for t in o["texts"]], ["Mug {{other}}"])
            c = o["clips"][0]
            self.assertEqual((c["media"], c["in"], c["out"], c["speed"], c["gfx"]["n"][0]["p"]["t"]), ("b", 0, 2, 1, "Mug"))
            self.assertEqual(R.filled(pr, {"fill": {}, "swap": {"c1": "b"}}, "u2", False)["clips"][0]["media"], "a")

    def test_a_file_under_a_size(self):
        s = R.spec({"mb": 16})
        o, w, h = R.squeezed(s, 60, 1920, 1080, 30, 1)
        self.assertLess((o["kbps"] + o["akbps"]) * 60 / 8000, 16)
        self.assertLess(h, 1080)
        self.assertAlmostEqual(w / h, 16 / 9, 1)
        self.assertRaises(studio.Problem, R.squeezed, s, 36000, 1920, 1080, 30, 1)

    def test_an_empty_place_is_kept(self):
        self.assertEqual(studio._tag({"off": 1, "gap": 1}), {"off": True, "gap": True})
        self.assertEqual(studio._tag({"gap": 1}), {})


if __name__ == "__main__":
    unittest.main()
