"""Auto picks a fitting model: the person's own AI accounts first, by the kind of work, else a model that fits this PC."""
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from assistant import brain, core, cutout, picture_ask, providers, router, tools


def m(name, free=True, vision=True):
    return {"value": "api:g1/" + name, "label": name, "free": free, "vision": vision}


MODELS = [m("gemini-3-flash-preview"), m("gemini-2.5-flash"), m("gemini-2.5-flash-lite"), m("llama-3.1-8b-instant", vision=False),
          m("claude-opus-5", free=False), m("claude-sonnet-4", free=False)]


class Choose(unittest.TestCase):
    def setUp(self):
        router._rest.clear()
        p = mock.patch.object(providers, "all_models", return_value=MODELS)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(router._rest.clear)

    def best(self, text, images=False, health=None):
        return router.online_models(text, images, health)[0].split("/")[1]

    def test_work_decides(self):
        self.assertIn(self.best("how are you?"), ("gemini-2.5-flash-lite", "llama-3.1-8b-instant"))
        self.assertEqual(self.best("write python code to sort a list"), "gemini-3-flash-preview")
        self.assertEqual(self.best("এই ডেটা বিশ্লেষণ করো"), "gemini-3-flash-preview")
        self.assertEqual(self.best("what is this?", images=True), "gemini-3-flash-preview")
        self.assertNotIn("api:g1/llama-3.1-8b-instant", router.online_models("what is this?", True))

    def test_costly_models_are_left_to_the_person(self):
        got = router.online_models("write code", False)
        self.assertNotIn("api:g1/claude-opus-5", got)
        self.assertEqual(got[-1], "api:g1/claude-sonnet-4")  # paid ones come after every free one

    def test_a_model_that_fails_rests(self):
        router.failed("api:g1/gemini-3-flash-preview", RuntimeError("Gemini error 429: quota"))
        self.assertEqual(self.best("write code"), "gemini-2.5-flash")
        self.assertLess(router._rest["api:g1/gemini-3-flash-preview"], time.time() + 61)
        left = router.online_models("write code", False, {"api:g1/gemini-2.5-flash": {"ok": False}})
        self.assertNotIn("api:g1/gemini-2.5-flash", left)


class Fits(unittest.TestCase):
    TAGS = {"models": [{"name": "big:27b", "size": 17.7e9}, {"name": "mid:12b", "size": 8e9}, {"name": "small:4b", "size": 3.3e9},
                       {"name": "blind:14b", "size": 9e9}, {"name": "embed:1b", "size": 6e8}]}

    def get(self, path, body=None):
        if path == "/api/tags":
            return self.TAGS
        return {"capabilities": ["completion", "tools"] + ([] if body["model"].startswith("blind") else ["vision"])}

    def test_a_model_too_big_for_the_card_is_not_used(self):
        for room, want in ((15.3, "mid:12b"), (24, "big:27b"), (7, "small:4b"), (3, "big:27b"), (0, "big:27b")):
            with mock.patch.object(router, "free_vram", return_value=room), mock.patch.object(router, "_get", side_effect=self.get):
                self.assertEqual(router.fitted("big:27b"), want, room)


class Auto(unittest.TestCase):
    def asst(self, ask):
        a = core.Assistant.__new__(core.Assistant)
        a.cfg = {"mode": "auto"}
        a.brain = SimpleNamespace(ask=ask, acted=[], quick=lambda t: False)
        return a

    def run_auto(self, a, online=True):
        with mock.patch.object(router, "online_models", return_value=["api:g1/a", "api:g1/b", "api:g1/c"]):
            return a._auto("hello", online, None, "", None)

    def test_next_model_then_this_pc(self):
        used = []

        def ask(text, model="", **k):
            used.append((model, k["limit"]))
            if model.endswith("/a"):
                raise RuntimeError("error 503")
            return "hi"
        self.assertEqual(self.run_auto(self.asst(ask)), "hi")
        self.assertEqual(used, [("api:g1/a", router.TIMEOUT), ("api:g1/b", router.TIMEOUT)])
        self.assertIsNone(self.run_auto(self.asst(mock.Mock(side_effect=RuntimeError("x")))))  # both failed: the PC's model
        self.assertIsNone(self.run_auto(self.asst(ask), online=False))

    def test_an_action_is_never_done_twice(self):
        a = self.asst(None)

        def ask(*_, **__):
            a.brain.acted.append("send_mail")
            raise RuntimeError("lost")
        a.brain.ask = ask
        with self.assertRaises(RuntimeError):
            self.run_auto(a)


class LongJobs(unittest.TestCase):
    def test_the_question_is_never_lost(self):
        """Long tool output used to push the user's question out: "no user query found in messages"."""
        msgs = [{"role": "system", "content": "s" * 4000}, {"role": "user", "content": "old " * 900}, {"role": "assistant", "content": "a" * 3000},
                {"role": "user", "content": "THE QUESTION", "images": ["x"]}] + [{"role": "tool", "content": "t" * 9000} for _ in range(5)]
        brain.fit_context(msgs, 1700)
        self.assertLessEqual(sum(map(brain._tokens, msgs)), brain.CHAT_CTX - 1700 - brain.ANSWER_ROOM)
        self.assertTrue(any(m["content"] == "THE QUESTION" for m in msgs))
        self.assertEqual(msgs[0]["content"], "s" * 4000)

    def test_code_keeps_its_signs(self):
        self.assertEqual(brain.plain("**Hi** _there_ my_file\n```python\ndef a_b():\n    return 2 * 3  # x\n```"),
                         "Hi there my_file\n```python\ndef a_b():\n    return 2 * 3  # x\n```")

    def test_no_page_opens_by_itself(self):
        self.assertNotIn(tools.web_search, tools.CUSTOMER)  # another person's account never opens pages on this PC
        self.assertNotIn(tools.web_search, tools.SAFE)      # and nobody does with "Computer access" off
        for t in ("remove backround", "make this photo nicer", "ছবিটা সুন্দর করো"):
            self.assertIsNone(brain._OPEN_SEARCH.search(t), t)
        for t in ("search google for cats", "গুগলে সার্চ করো"):
            self.assertTrue(brain._OPEN_SEARCH.search(t), t)


class QuickCutout(unittest.TestCase):
    def test_small_model_answers_when_the_large_one_is_slow(self):
        import base64
        import io

        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (64, 64), "red").save(b, "PNG")
        stop = threading.Event()
        self.addCleanup(stop.set)
        half = Image.new("L", (64, 64), 255)
        with mock.patch.object(cutout, "installed", return_value=True), mock.patch.object(cutout, "_libs_ok", return_value=True), \
                mock.patch.object(cutout, "cut_pil", side_effect=lambda im: stop.wait(60)), \
                mock.patch.object(picture_ask, "BIG_WAIT", 0.2), mock.patch.object(picture_ask, "_small_alpha", return_value=half):
            t = time.time()
            self.assertTrue(picture_ask.cut(base64.b64encode(b.getvalue()).decode()).startswith("data:image/png"))
            self.assertLess(time.time() - t, 20)

    def test_misspelt_requests_are_understood(self):
        for t in ("remove backround", "rmove the backgroud", "remov backgorund", "remve bakground", "delete backgound", "remove bacground"):
            self.assertEqual(picture_ask.background_ask(t), "", t)
        for t in ("play backgammon", "remove the bakra", "delete the board", "remove brand"):
            self.assertIsNone(picture_ask.background_ask(t), t)


class Language(unittest.TestCase):
    def test_surely_english(self):
        from assistant.brain import in_english
        for t in ("write a python function that reverses a string", "latest news about AI", "what is this?"):
            self.assertTrue(in_english(t), t)
        for t in ("ami bhalo achi, tumi kemon acho?", "hola, como estas", "বাংলাদেশের রাজধানী কোথায়?", "ok"):
            self.assertFalse(in_english(t), t)


if __name__ == "__main__":
    unittest.main()
