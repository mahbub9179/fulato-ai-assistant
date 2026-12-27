"""Tests for GitHub Releases auto-updater (semver, allowlisted hosts, SHA-256 parsing, release check)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assistant import updater


class UpdaterTests(unittest.TestCase):
    def test_version_comparison(self):
        self.assertTrue(updater.is_newer("1.3.0", "1.2.0"))
        self.assertTrue(updater.is_newer("v2.0.0", "1.9.9"))
        self.assertFalse(updater.is_newer("1.2.0", "1.2.0"))
        self.assertFalse(updater.is_newer("1.1.9", "1.2.0"))

    def test_allowed_download_hosts(self):
        self.assertTrue(updater.is_allowed_download_url("https://github.com/mahbub9179/fulato-ai-assistant/releases/download/v1.2.0/FULATO.exe"))
        self.assertTrue(updater.is_allowed_download_url("https://objects.githubusercontent.com/foo/bar"))
        self.assertFalse(updater.is_allowed_download_url("http://github.com/mahbub9179/fulato-ai-assistant"))
        self.assertFalse(updater.is_allowed_download_url("https://evil.example.com/FULATO.exe"))
        self.assertFalse(updater.is_allowed_download_url("file:///C:/Windows/win.ini"))

    def test_sha256sums_parser_and_file_hash(self):
        h = "a" * 64
        parsed = updater.parse_sha256sums(f"{h}  FULATO.exe\n{h} *FULATO.apk\nbad line\n")
        self.assertEqual(parsed, {"FULATO.exe": h, "FULATO.apk": h})

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sample.bin"
            data = b"fulato-release-check"
            p.write_bytes(data)
            self.assertEqual(updater.sha256_file(p), hashlib.sha256(data).hexdigest())

    def test_check_update_parses_github_release(self):
        fake = mock.MagicMock()
        fake.status_code = 200
        fake.json.return_value = {
            "tag_name": "v9.9.9",
            "html_url": "https://github.com/mahbub9179/fulato-ai-assistant/releases/tag/v9.9.9",
            "body": "Release notes",
            "zipball_url": "https://api.github.com/repos/mahbub9179/fulato-ai-assistant/zipball/v9.9.9",
            "assets": [
                {"name": "FULATO.exe", "browser_download_url": "https://github.com/mahbub9179/fulato-ai-assistant/releases/download/v9.9.9/FULATO.exe"},
                {"name": "FULATO.apk", "browser_download_url": "https://github.com/mahbub9179/fulato-ai-assistant/releases/download/v9.9.9/FULATO.apk"},
                {"name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/mahbub9179/fulato-ai-assistant/releases/download/v9.9.9/SHA256SUMS.txt"},
            ],
        }
        with mock.patch.object(updater.requests, "get", return_value=fake):
            info = updater.check_update(force=True)
            self.assertTrue(info["update_available"])
            self.assertEqual(info["latest_version"], "9.9.9")
            self.assertTrue(info["windows_url"].endswith("FULATO.exe"))
            self.assertTrue(info["android_url"].endswith("FULATO.apk"))
            self.assertTrue(info["web_bundle_url"].endswith("web-bundle.zip"))

    def test_check_update_falls_back_to_redirect_on_rate_limit(self):
        api_403 = mock.MagicMock()
        api_403.status_code = 403
        head_302 = mock.MagicMock()
        head_302.status_code = 302
        head_302.headers = {"Location": "https://github.com/mahbub9179/fulato-ai-assistant/releases/tag/v9.8.7"}
        with mock.patch.object(updater.requests, "get", return_value=api_403), \
             mock.patch.object(updater.requests, "head", return_value=head_302):
            info = updater.check_update(force=True)
            self.assertTrue(info["update_available"])
            self.assertEqual(info["latest_version"], "9.8.7")
            self.assertEqual(info["error"], "")
            self.assertTrue(info["web_bundle_url"].endswith("/v9.8.7/web-bundle.zip"))

    def test_extract_zip_safe_blocks_traversal(self):
        import zipfile
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "evil.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("../escape.txt", "nope")
            with self.assertRaises(ValueError):
                updater._extract_zip_safe(zpath, Path(td) / "out")

    def test_git_checkout_guard_and_auto_update_behavior(self):
        self.assertIn(".git", updater.PRESERVE_DIRS)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertFalse(updater.is_git_checkout(root))
            (root / ".git").mkdir()
            self.assertTrue(updater.is_git_checkout(root))

        with mock.patch.object(updater, "is_git_checkout", return_value=True), \
             mock.patch.object(updater, "start_update") as mstart:
            updater.auto_update_if_available()
            mstart.assert_not_called()

        with mock.patch.object(updater, "is_git_checkout", return_value=False), \
             mock.patch.object(updater, "check_update", return_value={"update_available": True, "latest_version": "9.9.9"}), \
             mock.patch.object(updater, "start_update") as mstart:
            updater.auto_update_if_available()
            mstart.assert_called_once()
            with mock.patch.dict(updater._apply_state, {"done": True}):  # installed, waiting for a restart
                updater.auto_update_if_available()
            mstart.assert_called_once()


class ProgramFile(unittest.TestCase):
    """FULATO.exe is replaced while it runs, only after its checksum fits, and the old one stays for going back."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.dir = Path(self.d.name)
        self.exe = self.dir / "FULATO.exe"
        self.new = self.dir / "download.bin"
        self.p = mock.patch.object(updater, "exe_targets", return_value=[self.exe])
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.d.cleanup()

    def names(self):
        return sorted(x.name for x in self.dir.iterdir())

    @unittest.skipUnless(sys.platform == "win32", "Windows keeps running programs locked")
    def test_replaced_while_it_runs(self):
        shutil.copy2(Path(os.environ["SystemRoot"]) / "System32" / "PING.EXE", self.exe)
        old = self.exe.read_bytes()
        run = subprocess.Popen([str(self.exe), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL)
        try:
            self.new.write_bytes(b"new program")
            with self.assertRaises(OSError):
                self.exe.write_bytes(b"x")  # it really is locked
            self.assertTrue(updater.install_exe(self.new, self.exe, updater.sha256_file(self.new)))
            self.assertIsNone(run.poll())
        finally:
            run.kill()
            run.wait()
        self.assertEqual(self.exe.read_bytes(), b"new program")
        self.assertEqual((self.dir / "FULATO.old.exe").read_bytes(), old)
        self.assertEqual(self.names(), ["FULATO.exe", "FULATO.old.exe", "download.bin"])
        self.assertEqual(updater.restore_exe(), [str(self.exe)])
        self.assertEqual(self.exe.read_bytes(), old)

    def test_wrong_file_is_refused(self):
        self.exe.write_bytes(b"old")
        self.new.write_bytes(b"tampered")
        with self.assertRaises(RuntimeError):
            updater.install_exe(self.new, self.exe, "0" * 64)
        self.assertEqual(self.exe.read_bytes(), b"old")
        self.assertEqual(self.names(), ["FULATO.exe", "download.bin"])

    def test_finished_at_the_next_start(self):
        self.exe.write_bytes(b"old")
        self.new.write_bytes(b"new")
        real, fail = os.replace, [True]

        def replace(a, b):
            if fail[0] and str(a).endswith(".new"):
                raise PermissionError("locked")
            return real(a, b)
        with mock.patch.object(updater.os, "replace", side_effect=replace):
            self.assertFalse(updater.install_exe(self.new, self.exe, updater.sha256_file(self.new)))
            self.assertEqual(self.exe.read_bytes(), b"old")  # still a working program
            fail[0] = False
            self.assertEqual(updater.finish_exe(), 1)
        self.assertEqual(self.exe.read_bytes(), b"new")
        (self.dir / "FULATO.exe.new").write_bytes(b"changed on disk")
        (self.dir / "FULATO.exe.new.sha256").write_text("0" * 64)
        self.assertEqual(updater.finish_exe(), 0)
        (self.dir / "FULATO.exe.new").write_bytes(b"no checksum beside it")
        self.assertEqual(updater.finish_exe(), 0)
        self.assertEqual(self.exe.read_bytes(), b"new")
        self.assertFalse((self.dir / "FULATO.exe.new").exists())

    def test_a_release_without_checksums_changes_nothing(self):
        self.exe.write_bytes(b"old")
        with mock.patch.object(updater, "_download_verified") as dl, mock.patch.object(updater, "log"):
            updater._apply_worker({"windows_url": "https://github.com/x", "latest_version": "9.9.9"})
            dl.assert_not_called()
        self.assertTrue(updater._apply_state["error"])
        updater._apply_state = {"running": False, "step": "", "done": False, "error": ""}
        self.assertEqual(self.exe.read_bytes(), b"old")



class PhoneApp(unittest.TestCase):
    def test_a_changed_android_app_is_announced(self):
        """The phone brings itself new pages, but not a new app. The note "install FULATO.apk" follows app/android/native.json: once the
        Android part changes, this test asks for the version that brings the change. Then write that version and the new sum there."""
        app = Path(__file__).resolve().parent.parent / "app"
        main = app / "android" / "app" / "src" / "main"
        parts = [main / "AndroidManifest.xml", *sorted((main / "java").rglob("*.java")), app / "android" / "app" / "capacitor.build.gradle"]
        text = "\n".join(f.read_text(encoding="utf-8").replace("\r\n", "\n") for f in parts)
        text += re.sub(r"version(Code|Name) .*", "", (app / "android" / "app" / "build.gradle").read_text(encoding="utf-8").replace("\r\n", "\n"))
        known = json.loads((app / "android" / "native.json").read_text(encoding="utf-8"))
        self.assertEqual(known["sum"], hashlib.sha256(text.encode()).hexdigest(), "The Android app changed: raise the version in app/android/native.json")
        self.assertFalse(updater.is_newer(known["version"], updater.APP_VERSION))


if __name__ == "__main__":
    unittest.main()
