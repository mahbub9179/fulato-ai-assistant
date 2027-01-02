import io
import unittest
from unittest import mock

from assistant import bloom_plan, bloom_scene as scene, bloom_store, bloom_voice, screen_pilot
from assistant.bloom_scene import Win

MONS = [{"index": 1, "left": 0, "top": 0, "width": 2560, "height": 1440, "is_primary": True, "position": "primary"},
        {"index": 2, "left": -1920, "top": 0, "width": 1920, "height": 1080, "is_primary": False, "position": "left of primary"}]


def desk():
    return [Win(1, "chrome", "YouTube", (-1900, 0, -100, 1000)),
            Win(2, "chrome", "YouTube music - Google Search - Google Chrome", (0, 0, 1200, 900)),
            Win(3, "telegram", "Milon", (1300, 0, 2400, 900)),
            Win(4, "notepad", "notes.txt - Notepad", (0, 0, 800, 600), small=True)]


class Desk(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(scene, "_raw", desk), mock.patch.object(scene, "monitors", lambda: MONS),
                  mock.patch.object(scene.screen_map, "foreground", lambda: 1), mock.patch.object(bloom_store, "history", lambda: [])):
            p.start()
            self.addCleanup(p.stop)

    def test_the_situation_names_programs_monitors_and_the_front(self):
        t = scene.text()
        self.assertIn("2 monitors: 1 = primary, 2 = left of primary", t)
        self.assertIn("YouTube, IN FRONT, the person works here, on monitor 2", t)
        self.assertIn('Telegram "Milon", on monitor 1', t)
        self.assertIn("minimized", t)

    def test_titles_stay_out_when_the_person_does_not_show_the_screen(self):
        with mock.patch.object(bloom_store, "options", lambda: {"see": False}):
            t = scene.text()
        self.assertNotIn("Milon", t)
        self.assertNotIn("Google Search", t)
        self.assertIn("Telegram", t)

    def test_an_app_counts_before_a_page_about_it(self):
        self.assertEqual(scene.find("the YouTube app").hwnd, 1)
        self.assertEqual(scene.find("chrome").hwnd, 2)
        self.assertEqual(scene.find("telegram").hwnd, 3)
        self.assertIsNone(scene.find("spotify"))

    def test_the_window_behind_fulato_is_the_one_in_use(self):
        with mock.patch.object(scene, "_raw", lambda: [Win(9, "fulato", "FULATO", (0, 0, 900, 900)), *desk()]), \
                mock.patch.object(scene.screen_map, "foreground", lambda: 9):
            self.assertEqual(scene.front().hwnd, 1)

    def test_monitors_in_the_words_of_a_person(self):
        w = scene.front()
        for say, want in (("1", 1), ("monitor 2", 2), ("other", 1), ("right", 1), ("main", 1), ("", 2)):
            self.assertEqual(scene.target(w, say, MONS)["index"], want, say)
        self.assertIsNone(scene.target(w, "7", MONS))
        self.assertIsNone(scene.target(w, "left", MONS))

    def test_the_situation_is_written_below_the_picture(self):
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (640, 360)).save(b, "JPEG")
        out = Image.open(io.BytesIO(scene.under(b.getvalue(), scene.text())))
        self.assertEqual(out.width, 640)
        self.assertGreater(out.height, 400)

    def test_a_search_goes_to_the_site_that_is_open(self):
        p = screen_pilot.pilot
        self.assertEqual(p._open_site_search("https://www.youtube.com/results?search_query=old+songs"), ("youtube", "old songs"))
        self.assertIsNone(p._open_site_search("https://www.google.com/search?q=weather"))
        self.assertIsNone(p._open_site_search("https://www.youtube.com"))
        with mock.patch.object(scene, "_raw", lambda: []):
            self.assertIsNone(p._open_site_search("https://www.youtube.com/results?search_query=old+songs"))

    def test_a_search_is_never_begun_before_the_voice_has_thought(self):
        e = bloom_voice.EarlyStart(screen_pilot.try_instant_command)
        self.assertIsNone(e.feed("search youtube for old songs"))
        self.assertIsNone(screen_pilot.try_instant_command("search for song"))


class Plan(unittest.TestCase):
    def test_reading_steps(self):
        steps, end, words = bloom_plan.read('1. move "YouTube" to monitor 1\nsearch "cats" in "YouTube"\ntype "x" in "Name"\nDONE: it is there.')
        self.assertEqual(steps, [("move", "YouTube", "1"), ("search", "cats", "YouTube"), ("screen", 'click "Name"'), ("screen", 'type "x"')])
        self.assertEqual((end, words), ("DONE", "it is there."))

    def work(self, answers, do):
        said = iter(answers)
        return bloom_plan.work("goal", lambda q: next(said, ""), lambda: "desk", do)

    def test_done_counts_only_after_looking_again(self):
        did = []
        self.assertEqual(self.work(['click "A"\nDONE: planned', "DONE: seen"], lambda s: did.append(s) or "ok"), ("DONE", "seen"))
        self.assertEqual(len(did), 1)

    def test_a_no_ends_everything(self):
        self.assertEqual(self.work(['click "Send"\nclick "B"'], lambda s: "STOPPED, not finished. I did not send it. The text is still there for you.")[0], "STOP")

    def test_the_eyes_take_over_when_names_are_not_enough(self):
        self.assertEqual(self.work(['click "A"'] * 9, lambda s: "STOPPED, not finished.")[0], "LOOK")

    def test_the_same_step_is_not_done_forever(self):
        did = []
        self.assertEqual(self.work(['click "A"'] * 9, lambda s: did.append(s) or "ok")[0], "LOOK")
        self.assertEqual(len(did), 2)


if __name__ == "__main__":
    unittest.main()
