"""Tests for Wave 1 enterprise hardening: HTTP security headers, disabled public OpenAPI,
AndroidManifest allowBackup=false, and non-destructive backup/restore verification."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from assistant import backup, server
from assistant.config import ROOT


class CloudSignInTests(unittest.TestCase):
    """A cloud account with the same email must never replace the admin's own password."""

    def setUp(self):
        from assistant import accounts
        self.a = accounts
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for k in ("USERS", "SESSIONS", "SITE", "USAGE", "ADMIN_NOTE", "ONLINE"):
            p = mock.patch.object(accounts, k, Path(d.name) / getattr(accounts, k).name)
            p.start()
            self.addCleanup(p.stop)
        accounts._fails.clear()
        self.addCleanup(accounts._fails.clear)
        self.mine, self.other = "Own-" + "a1" * 6, "Cloud-" + "b2" * 6  # made-up values for this test only
        accounts._save_users([accounts._new_user("A", "", "admin@example.com", self.mine, "admin", "password"),
                              accounts._new_user("M", "", "member@example.com", self.mine, "user", "password")])

    def test_cloud_sign_in_never_opens_or_changes_an_admin(self):
        cloud = {"email": "admin@example.com", "first": "X", "last": ""}
        with mock.patch.object(self.a, "_cloud_verify", return_value=cloud) as ask:
            with self.assertRaises(self.a.Problem):
                self.a.login("admin@example.com", self.other, "127.0.0.1")
            ask.assert_not_called()
            cloud["email"] = "admin@example.com"
            with self.assertRaises(self.a.Problem):  # the cloud answers with the admin's email for another address
                self.a.login("alias@example.com", self.other, "127.0.0.1")
        self.assertEqual(self.a.login("admin@example.com", self.mine, "127.0.0.1")["role"], "admin")

    def test_member_cloud_sign_in_still_works(self):
        cloud = {"email": "member@example.com", "first": "M", "last": ""}
        with mock.patch.object(self.a, "_cloud_verify", return_value=cloud):
            self.assertEqual(self.a.login("member@example.com", self.other, "127.0.0.1")["role"], "user")

    def test_video_studio_is_on_for_everyone_unless_the_admin_turned_it_off(self):
        self.assertTrue(self.a.feature("video_studio"))  # a new install
        self.assertIn("Edit a video", [t["label"] for t in self.a.public_site()["tasks"]])
        self.a._write(self.a.SITE, {"features": {"video_studio": False}})
        self.assertFalse(self.a.feature("video_studio"))  # a saved choice is kept
        self.assertNotIn("Edit a video", [t["label"] for t in self.a.public_site()["tasks"]])

    def test_online_settings_fill_gaps_and_only_ever_hide_video_studio(self):
        a = self.a
        row = {"announcement": "Hello", "tagline": "", "headline": "H" * 500, "subline": "", "video_studio": False, "role": "admin"}
        reply = mock.Mock(ok=True, json=lambda: [row])
        with mock.patch("requests.get", return_value=reply):
            self.assertTrue(a.refresh_online())
            self.assertFalse(a.refresh_online())  # nothing new
        s = a.public_site()
        self.assertEqual((s["announcement"], s["headline"], s["tagline"]), ("Hello", "H" * 90, a.DEFAULT_SITE["tagline"]))
        self.assertFalse(a.feature("video_studio"))
        a._write(a.SITE, {"announcement": "Mine", "headline": "My PC", "features": {"video_studio": False}})
        row["video_studio"] = True
        with mock.patch("requests.get", return_value=reply):
            a.refresh_online()
        self.assertEqual((a.public_site()["announcement"], a.public_site()["headline"]), ("Mine", "My PC"))
        self.assertFalse(a.feature("video_studio"))  # this PC's admin turned it off
        with mock.patch("requests.get", return_value=mock.Mock(ok=False)):
            self.assertFalse(a.refresh_online())  # the online part is not set up: nothing changes

    def test_unconfirmed_cloud_email_is_refused(self):
        user = {"email": "member@example.com"}
        reply = mock.MagicMock(ok=True)
        reply.json.return_value = {"access_token": "t", "user": user}
        with mock.patch("requests.post", return_value=reply):
            self.assertIsNone(self.a._cloud_verify("member@example.com", self.other))
            user["email_confirmed_at"] = "2026-01-01T00:00:00Z"
            self.assertEqual(self.a._cloud_verify("member@example.com", self.other)["email"], "member@example.com")


class SecurityHardeningTests(unittest.TestCase):
    def test_android_manifest_disables_backup(self):
        manifest = (ROOT / "app" / "android" / "app" / "src" / "main" / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('android:allowBackup="false"', manifest)
        self.assertIn('android:fullBackupContent="false"', manifest)

    def test_http_security_headers_and_disabled_docs(self):
        hub = server.Hub("FULATO")
        fake_asst = mock.MagicMock()
        fake_asst.cfg = {"server": {"port": 8765}}
        app = server.create_app(hub, fake_asst)
        self.assertIsNone(app.docs_url)
        self.assertIsNone(app.redoc_url)
        self.assertIsNone(app.openapi_url)

        client = TestClient(app, base_url="http://127.0.0.1:8765")
        r = client.get("/api/site")
        self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r.headers.get("referrer-policy"), "no-referrer")
        self.assertIn("geolocation=()", r.headers.get("permissions-policy", ""))

        # Public OpenAPI/Swagger endpoints must not be registered by default
        route_paths = {getattr(rt, "path", "") for rt in app.routes}
        for doc_path in ("/docs", "/redoc", "/openapi.json"):
            self.assertNotIn(doc_path, route_paths)

    def test_backup_create_and_verify_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "data"
            dst = Path(td) / "backups"
            src.mkdir()
            (src / "users.json").write_text(json.dumps({"users": [{"id": "u1"}]}), encoding="utf-8")
            (src / "notes.txt").write_text("hello", encoding="utf-8")
            (src / "ignore.tmp").write_text("skip", encoding="utf-8")

            created = backup.create_backup(src, dst)
            self.assertEqual(created["file_count"], 2)
            arch = Path(created["archive"])
            self.assertTrue(arch.is_file())

            verified = backup.verify_backup(arch)
            self.assertTrue(verified["ok"])
            self.assertTrue(verified["checksum_verified"])
            self.assertEqual(verified["extracted_files"], 2)
            self.assertEqual(verified["json_checked"], 1)

            # Tampering with checksum must fail verification
            Path(created["sha256_file"]).write_text("0" * 64 + f"  {arch.name}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                backup.verify_backup(arch)

    def test_encrypted_backup_and_restore_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "data"
            dst = Path(td) / "backups"
            restored = Path(td) / "restored"
            src.mkdir()
            (src / "users.json").write_text(json.dumps({"users": [{"id": "u2"}]}), encoding="utf-8")

            created = backup.create_backup(src, dst, passphrase="strong-test-passphrase")
            self.assertTrue(created["encrypted"])
            arch = Path(created["archive"])
            self.assertTrue(arch.name.endswith(".zip.enc"))

            # Wrong passphrase must fail
            with self.assertRaises(ValueError):
                backup.verify_backup(arch, passphrase="wrong-passphrase")

            # Valid passphrase verifies and restores cleanly
            res = backup.restore_backup(arch, restored, passphrase="strong-test-passphrase")
            self.assertTrue(res["ok"])
            self.assertEqual(json.loads((restored / "users.json").read_text(encoding="utf-8"))["users"][0]["id"], "u2")

    def test_windows_close_to_exit_and_android_keystore(self):
        tauri_src = (ROOT / "app" / "src-tauri" / "src" / "lib.rs").read_text(encoding="utf-8")
        # Closing the main window always ends the program; only the small quick window may hide itself instead
        quick = tauri_src[tauri_src.index("fn toggle_quick_window"):tauri_src.index("fn bridge_script")]
        self.assertEqual((tauri_src.count("prevent_close()"), quick.count("prevent_close()")), (2, 1))
        closing = tauri_src[tauri_src.index("let close_state = Arc::clone"):tauri_src.index("let boot_handle")]
        self.assertIn("quit(&close_app, &close_state)", closing)
        quit_fn = tauri_src[tauri_src.index("fn quit("):tauri_src.index("fn spawn_backend_once")]
        self.assertIn("stop_backend(&state)", quit_fn)  # the engine never stays behind
        self.assertIn("app.exit(0)", quit_fn)
        self.assertLess(quit_fn.index("win.hide()"), quit_fn.index("stop_backend(&state)"))  # no frozen window while it stops
        # The visible close button must close (which stops the engine), never hide to the tray
        self.assertIn("close: function () { invokeWindow('close'); }", tauri_src)
        self.assertNotIn("invokeWindow('hide')", tauri_src)
        self.assertNotIn("starts with Windows", tauri_src)
        self.assertNotIn('"start", "\\"FULATO Setup', tauri_src)  # opened the setup folder instead of the installer

        electron_src = (ROOT / "app" / "electron" / "main.js").read_text(encoding="utf-8")
        self.assertNotIn("e.preventDefault(); win.hide()", electron_src)
        self.assertIn("openAtLogin: false", electron_src)

        vault_java = (ROOT / "app" / "android" / "app" / "src" / "main" / "java" / "io" / "github" / "offlineassistant" / "app" / "SecureVaultPlugin.java").read_text(encoding="utf-8")
        self.assertIn("AndroidKeyStore", vault_java)
        self.assertIn("AES/GCM/NoPadding", vault_java)
        main_act = (ROOT / "app" / "android" / "app" / "src" / "main" / "java" / "io" / "github" / "offlineassistant" / "app" / "MainActivity.java").read_text(encoding="utf-8")
        self.assertIn("registerPlugin(SecureVaultPlugin.class)", main_act)


if __name__ == "__main__":
    unittest.main()
