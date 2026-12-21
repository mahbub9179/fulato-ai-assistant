"""Tests for GitHub Releases auto-updater (semver, allowlisted hosts, SHA-256 parsing, release check)."""
from __future__ import annotations

import hashlib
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


if __name__ == "__main__":
    unittest.main()
