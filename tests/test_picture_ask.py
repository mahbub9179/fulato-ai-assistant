"""Asking for a picture without its background, in the chat."""
import base64
import io
import unittest
from unittest import mock

from assistant import core, picture_ask

CASES = {
    "remove background": "", "Remove the background of this photo please": "", "remove bg": "", "make the background transparent": "",
    "remove the white background": "", "make the background white": "#ffffff", "remove the background and make it blue": "#1e66ff",
    "ছবির ব্যাকগ্রাউন্ড রিমুভ করে দাও": "", "একটা ছবির ব্যাকগ্রাউন্ড রিমুভ করে দাও": "", "সাদা ব্যাকগ্রাউন্ড মুছে দাও": "",
    "ব্যাকগ্রাউন্ড সাদা করে দাও": "#ffffff", "background ta muche dao": "", "बैकग्राउंड हटा दो": "", "elimina el fondo": "",
    "what is in the background?": None, "don't remove the background": None, "describe this picture": None, "hello": None,
    "remove the background noise": None, "change the background to a beach": None, "replace the background with a beach": None,
    "how do I remove a background in Photoshop?": None, "": None,
}


def picture(size=(200, 160)):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", size, "red").save(b, "JPEG")
    return base64.b64encode(b.getvalue()).decode()


class PictureAsk(unittest.TestCase):
    def test_wording(self):
        for text, want in CASES.items():
            self.assertEqual(picture_ask.background_ask(text), want, text)

    def test_answer_language(self):
        self.assertIn("background", picture_ask.said("remove background", ""))
        self.assertRegex(picture_ask.said("ব্যাকগ্রাউন্ড রিমুভ করো", ""), "[\u0980-\u09ff]")

    def test_cut_makes_a_see_through_png(self):
        from PIL import Image
        half = Image.new("L", (200, 160), 0)
        half.paste(255, (0, 0, 100, 160))
        with mock.patch("assistant.cutout.installed", return_value=False), \
                mock.patch.object(picture_ask, "_small_alpha", return_value=half):
            see = Image.open(io.BytesIO(base64.b64decode(picture_ask.cut(picture()).split(",")[1])))
            white = Image.open(io.BytesIO(base64.b64decode(picture_ask.cut(picture(), "#ffffff").split(",")[1])))
        self.assertEqual((see.mode, see.getpixel((10, 10))[3], see.getpixel((190, 10))[3]), ("RGBA", 255, 0))
        self.assertEqual(white.getpixel((190, 10)), (255, 255, 255, 255))

    def test_a_file_that_is_no_picture_is_refused(self):
        with self.assertRaises(ValueError):
            picture_ask.cut(base64.b64encode(b"nope").decode())

    def test_a_damaged_download_is_never_used(self):
        r = mock.Mock()
        r.raw.read.return_value = b"x" * 100
        with mock.patch.object(picture_ask, "_sess", None), mock.patch("requests.get", return_value=r), \
                mock.patch.object(picture_ask, "SMALL", picture_ask.ROOT / "data" / "no-such-model" / "m.onnx"):
            with self.assertRaisesRegex(ValueError, "damaged"):
                picture_ask._small_model()
            self.assertFalse(picture_ask.SMALL.exists())

    def test_the_chat_answers_with_the_picture(self):
        a = object.__new__(core.Assistant)
        a.hub = mock.Mock()
        with mock.patch.object(picture_ask, "cut", return_value="data:image/png;base64,AA"):
            self.assertTrue(a._picture_edit("remove background", "app", ["x"]))
        self.assertEqual(a.hub.emit.call_args.kwargs["thumbs"], ["data:image/png;base64,AA"])
        self.assertEqual(a._picture_edit("what is this?", "app", ["x"]), "")


if __name__ == "__main__":
    unittest.main()
