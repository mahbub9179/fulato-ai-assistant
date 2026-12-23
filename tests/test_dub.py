"""Voice translation in the Studio: captions joined into sentences, and every spoken line at its own moment."""
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from unittest import mock

from assistant import config, studio, studio_ai, studio_tools as st, translate, voice_in, workspace


class Dub(unittest.TestCase):
    def test_captions_become_sentences(self):
        c = [{"text": "Hello my", "start": 0, "end": .5}, {"text": "friends.", "start": .5, "end": 1}, {"text": "Welcome", "start": 1.1, "end": 1.6},
             {"text": "back", "start": 4, "end": 4.4}, {"text": " ", "start": 5, "end": 6}, {"text": "bad", "start": 7, "end": 6}]
        self.assertEqual([(g["text"], g["start"], g["end"]) for g in st.dub_groups(c[::-1])],
                         [("Hello my friends.", 0, 1), ("Welcome", 1.1, 1.6), ("back", 4, 4.4)])

    def test_lines_never_overlap_and_keep_their_moment(self):
        g = [{"start": 1, "end": 2}, {"start": 3, "end": 4}, {"start": 5, "end": 6}, {"start": 20, "end": 21}]
        n = [1.0, 6.0, 1.0, 1.0]
        p = st.dub_place(g, n)
        self.assertEqual(p[0], (1, 1))
        self.assertEqual(p[1], (3, 1.35))
        self.assertEqual(p[3], (20, 1))
        for (a, v), length, (b, _) in zip(p, n, p[1:]):
            self.assertLessEqual(a + length / v, b + 1e-6)

    def test_refused_without_captions_or_voice(self):
        for lines, lang in (([], "en"), ([{"text": "hi", "start": 0, "end": 1}], "xx")):
            with self.assertRaises(studio.Problem):
                st.dub(None, lines, lang, "", False, "u", True)

    def test_a_model_that_splits_lines_is_asked_one_by_one(self):
        def chat(asst, model, msgs):
            return '{"lines": ["uno", "dos", "tres"]}' if "JSON" in msgs[0]["content"] else "[" + msgs[1]["content"].split("\n", 1)[1] + "]"
        asst = mock.Mock()
        asst.brain.model = "m"
        with mock.patch.object(translate, "_run_chat", chat), mock.patch.object(translate, "translate_with_argos", lambda *a: None), \
                mock.patch.object(workspace, "models", lambda *a, **k: [{"value": "m"}]):
            self.assertEqual(studio_ai.translate_lines(asst, ["one two", "three"], "es", "Spanish")["lines"], ["[one two]", "[three]"])

    @unittest.skipUnless(importlib.util.find_spec("torch"), "needs PyTorch, which only a full install has")
    def test_translation_never_breaks_the_graphics_tools(self):
        # loading CTranslate2 before PyTorch used to end the whole program at the next model on the graphics card
        code = ("import sys\nfrom assistant import translate\nprint(translate._argos_runtime_ready())\n"
                "m = list(sys.modules)\nprint('torch' not in m or m.index('torch') < m.index('ctranslate2'))\nimport torch\n"
                "if torch.cuda.is_available(): torch.nn.Conv1d(4, 4, 3).cuda()(torch.zeros(1, 4, 50).cuda())\nprint('alive')")
        r = subprocess.run([sys.executable, "-W", "ignore", "-c", code], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-500:] + r.stderr[-500:])
        self.assertTrue(r.stdout.split()[-2:] == ["True", "alive"], r.stdout)


class Templates(unittest.TestCase):
    def test_every_template_is_complete(self):
        ts = studio.templates()
        self.assertGreaterEqual(len(ts), 23)
        for t in ts:
            self.assertIn(t["aspect"], ("16:9", "9:16", "1:1"), t["id"])
            self.assertTrue(all(re.fullmatch(r"0x[0-9a-f]{6}", c) for c in t["bg"]), t["id"])
            for x in t["texts"]:
                self.assertLess(x.get("start", 0), t["dur"], (t["id"], x["text"]))


class Name(unittest.TestCase):
    def test_new_and_old_wake_names(self):
        cfg = json.load(open("config/assistant.json", encoding="utf-8"))
        self.assertEqual(cfg["name"], "FULATO")
        li = voice_in.Listener.__new__(voice_in.Listener)
        li.wake_words = voice_in.wake_list(cfg)
        for s in ("Fulato, what time is it?", "hey fulatto", "ফুলাতো, লাইট জ্বালাও", "Mahbub, open Chrome", "মাহবুব শোনো"):
            self.assertTrue(li.heard_name(s), s)
        for s in ("the potato is hot", "a full auto", "play the flute", "আজ ফুল কিনেছি", "open the folder"):
            self.assertFalse(li.heard_name(s), s)
        self.assertNotIn("মাহবুব", cfg["name_bn"])  # the voice says the new name

    def test_an_update_brings_the_new_name(self):
        old = {"name": "MAHBUB", "name_bn": "মাহবুব", "name_say_en": "Mahboob", "wake_words": ["mahbub", "boss"]}
        c = config.renamed(dict(old))
        self.assertEqual((c["name"], c["name_bn"], c["name_say_en"]), ("FULATO", "ফুলাতো", "Foolahto"))
        self.assertTrue({"fulato", "mahbub", "boss"} <= set(voice_in.wake_list(c)))
        self.assertEqual(config.renamed({"name": "Luna", "wake_words": ["luna"]}), {"name": "Luna", "wake_words": ["luna"]})


if __name__ == "__main__":
    unittest.main()
