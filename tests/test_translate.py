"""Tests for Translate workspace language preferences, isolation, text, and image translation."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from assistant import providers, translate, workspace


class _DummyAsst:
    def __init__(self, online: bool = True, model: str = "qwen3.5:9b"):
        self._online = online
        self._lock = threading.Lock()
        self.brain = SimpleNamespace(model=model, client=SimpleNamespace(chat=mock.MagicMock()))

    def online(self) -> bool:
        return self._online


class TranslateTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_root = workspace.ROOT
        self._orig_tess = translate.TESSDATA_DIR
        self._orig_packs = translate.TRANSLATE_PACKS_DIR
        workspace.ROOT = Path(self._tmp.name)
        translate.TESSDATA_DIR = Path(self._tmp.name) / "tessdata"
        translate.TRANSLATE_PACKS_DIR = Path(self._tmp.name) / "translate"

    def tearDown(self):
        workspace.ROOT = self._orig_root
        translate.TESSDATA_DIR = self._orig_tess
        translate.TRANSLATE_PACKS_DIR = self._orig_packs
        self._tmp.cleanup()

    def test_prefs_persistence_and_defaults(self):
        p0 = translate.get_prefs("acct_a")
        self.assertEqual(p0["source"], "auto")
        self.assertEqual(p0["target"], "en")
        self.assertTrue(len(p0["recent"]) > 0)

        saved = translate.save_prefs("acct_a", {
            "source": "en",
            "target": "bn",
            "recent": ["ar", "bn", "invalid code!!", "fr", "ar", "es", "de", "ja", "ko", "hi"],
        })
        self.assertEqual(saved["source"], "en")
        self.assertEqual(saved["target"], "bn")
        self.assertEqual(len(saved["recent"]), 8)
        self.assertNotIn("invalid code!!", saved["recent"])
        self.assertEqual(saved["recent"].count("ar"), 1)

        reloaded = translate.get_prefs("acct_a")
        self.assertEqual(reloaded, saved)

        with self.assertRaises(ValueError):
            translate.save_prefs("acct_a", {"target": "auto"})
        with self.assertRaises(ValueError):
            translate.save_prefs("acct_a", {"source": "bad lang!"})

    def test_prefs_account_isolation(self):
        translate.save_prefs("user_one", {"source": "en", "target": "bn"})
        translate.save_prefs("user_two", {"source": "fr", "target": "ar"})

        one = translate.get_prefs("user_one")
        two = translate.get_prefs("user_two")
        self.assertEqual((one["source"], one["target"]), ("en", "bn"))
        self.assertEqual((two["source"], two["target"]), ("fr", "ar"))

    def test_translate_text_online_and_offline(self):
        asst_on = _DummyAsst(online=True)
        with mock.patch.object(workspace, "pick_model", return_value=("api:g1/gemini-2.5-flash", "")), \
             mock.patch.object(providers, "chat", return_value=SimpleNamespace(
                 message=SimpleNamespace(content='<think>ok</think>```json\n{"translation":"হ্যালো","detected":"en"}\n```')
             )):
            res = translate.translate_text(asst_on, "Hello", "auto", "bn", "Detect language", "Bengali")
            self.assertEqual(res["translation"], "হ্যালো")
            self.assertEqual(res["detected"], "en")
            self.assertEqual(res["mode"], "online")
            self.assertEqual(res["model"], "api:g1/gemini-2.5-flash")

        # Same-language short-circuit
        same = translate.translate_text(asst_on, "Hello", "en", "en", "English", "English")
        self.assertEqual(same["translation"], "Hello")
        self.assertEqual(same["detected"], "en")

        # Offline local Ollama model path
        asst_off = _DummyAsst(online=False, model="qwen3.5:9b")
        asst_off.brain.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content='{"translation":"Good morning","detected":"bn"}')
        )
        with mock.patch.object(workspace, "pick_model", return_value=("qwen3.5:9b", "")):
            res_off = translate.translate_text(asst_off, "সুপ্রভাত", "bn", "en", "Bengali", "English")
            self.assertEqual(res_off["translation"], "Good morning")
            self.assertEqual(res_off["detected"], "bn")
            self.assertEqual(res_off["mode"], "offline")
            self.assertEqual(res_off["model"], "qwen3.5:9b")

    def test_translate_text_offline_error_message(self):
        asst_off = _DummyAsst(online=False, model="qwen3.5:9b")
        asst_off.brain.client.chat.side_effect = RuntimeError("model runner stopped")
        with mock.patch.object(workspace, "pick_model", return_value=("qwen3.5:9b", "")):
            with self.assertRaises(ValueError) as ctx:
                translate.translate_text(asst_off, "Hello", "en", "zu", "English", "Zulu")
            self.assertIn("Offline translation to Zulu", str(ctx.exception))

    def test_translate_image_tesseract_and_vision(self):
        buf = io.BytesIO()
        Image.new("RGB", (32, 32), color=(255, 255, 255)).save(buf, format="PNG")
        b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

        # Offline Tesseract OCR + local model translate path
        asst_off = _DummyAsst(online=False, model="qwen3.5:9b")
        asst_off.brain.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content='{"translation":"শান্তি","detected":"en"}')
        )
        with mock.patch.object(translate, "ocr_image_tesseract", return_value=("Peace", ["eng"])), \
             mock.patch.object(workspace, "pick_model", return_value=("qwen3.5:9b", "")):
            res_tess = translate.translate_image(asst_off, b64, "en", "bn", "English", "Bengali")
            self.assertEqual(res_tess["original"], "Peace")
            self.assertEqual(res_tess["translation"], "শান্তি")
            self.assertEqual(res_tess["mode"], "offline")
            self.assertIn("tesseract", res_tess["ocr_engine"])

        # Online Vision model fallback
        asst_on = _DummyAsst(online=True)
        with mock.patch.object(workspace, "pick_model", return_value=("api:g1/gemini-2.5-flash", "")), \
             mock.patch.object(providers, "chat", return_value=SimpleNamespace(
                 message=SimpleNamespace(content=json.dumps({"original": "مرحبا", "translation": "Hello", "detected": "ar"}))
             )):
            res_vis = translate.translate_image(asst_on, b64, "auto", "en", "Detect language", "English")
            self.assertEqual(res_vis["original"], "مرحبا")
            self.assertEqual(res_vis["translation"], "Hello")
            self.assertEqual(res_vis["detected"], "ar")
            self.assertEqual(res_vis["mode"], "online")
            self.assertEqual(res_vis["ocr_engine"], "vision")

    def test_pack_catalog_sha256_format_and_no_bangla(self):
        self.assertGreaterEqual(len(translate.OCR_PACKS), 12)
        self.assertGreaterEqual(len(translate.TRANSLATE_PACKS), 11)
        for p in translate.OCR_PACKS + translate.TRANSLATE_PACKS:
            self.assertRegex(p["sha256"], r"^[a-f0-9]{64}$")
            self.assertTrue(p["url"].startswith("https://"))
            self.assertGreater(p["size_bytes"], 0)
            self.assertNotIn("NC", p["license"])
            self.assertNotIn("nllb", p["id"].lower())
            self.assertNotIn("bangla", p["name"].lower())

    def test_download_pack_sha256_verification_and_delete(self):
        payload = b"valid tessdata bytes"
        valid_sha = hashlib.sha256(payload).hexdigest()

        class _FakeResp:
            def __init__(self, data: bytes):
                self._bio = io.BytesIO(data)
                self.headers = {"Content-Length": str(len(data))}

            def read(self, n: int = -1):
                return self._bio.read(n)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        spec_ok = {**translate._OCR_BY_ID["ben"], "sha256": valid_sha, "size_bytes": len(payload)}
        with mock.patch("urllib.request.urlopen", return_value=_FakeResp(payload)):
            translate._download_worker("ocr", spec_ok)
        self.assertTrue((translate.TESSDATA_DIR / "ben.traineddata").is_file())
        translate.delete_pack("ocr", "ben")
        self.assertFalse((translate.TESSDATA_DIR / "ben.traineddata").exists())

        # Corrupt / mismatched SHA-256 must fail and leave no file behind
        spec_bad = {**translate._OCR_BY_ID["ben"], "sha256": "0" * 64, "size_bytes": len(payload)}
        with mock.patch("urllib.request.urlopen", return_value=_FakeResp(b"tampered bytes")):
            translate._download_worker("ocr", spec_bad)
        self.assertFalse((translate.TESSDATA_DIR / "ben.traineddata").exists())
        st = translate.list_packs()
        ben_row = next(x for x in st["ocr"] if x["id"] == "ben")
        self.assertIn("SHA-256", ben_row["error"])

    def test_translate_zip_slip_blocked(self):
        bad_zip = Path(self._tmp.name) / "evil.argosmodel"
        with zipfile.ZipFile(bad_zip, "w") as zf:
            zf.writestr("../evil.txt", "pwn")
        with self.assertRaises(ValueError):
            translate._safe_extract_zip(bad_zip, translate.TRANSLATE_PACKS_DIR / "extract")

    def test_translate_with_argos_mocked_and_pivot(self):
        class _FakeSP:
            def __init__(self, prefix: str):
                self.prefix = prefix

            def encode(self, txt, out_type=str):
                return txt.split()

            def decode(self, tokens):
                return " ".join(tokens)

        class _FakeTr:
            def __init__(self, out_map: dict[str, list[str]]):
                self.out_map = out_map

            def translate_batch(self, batch, beam_size=2, max_decoding_length=512):
                key = " ".join(batch[0])
                hyps = self.out_map.get(key, batch[0])
                return [SimpleNamespace(hypotheses=[hyps])]

        bn_pair = (_FakeTr({"Hello world": ["হ্যালো", "বিশ্ব"]}), _FakeSP("en-bn"))
        bn_en_pair = (_FakeTr({"হ্যালো": ["Hello"]}), _FakeSP("bn-en"))
        en_ar_pair = (_FakeTr({"Hello": ["مرحبا"]}), _FakeSP("en-ar"))

        def fake_load(pid):
            return {"en-bn": bn_pair, "bn-en": bn_en_pair, "en-ar": en_ar_pair}.get(pid)

        with mock.patch.object(translate, "_argos_runtime_ready", return_value=True), \
             mock.patch.object(translate, "_is_translate_installed", side_effect=lambda p: p in ("en-bn", "bn-en", "en-ar")), \
             mock.patch.object(translate, "_load_argos_pair", side_effect=fake_load):
            out = translate.translate_with_argos("Hello world", "auto", "bn")
            self.assertEqual(out, ("হ্যালো বিশ্ব", "en", "argos:en-bn"))
            pivot = translate.translate_with_argos("হ্যালো", "bn", "ar")
            self.assertEqual(pivot, ("مرحبا", "bn", "argos:bn-en+en-ar"))


if __name__ == "__main__":
    unittest.main()
