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


if __name__ == "__main__":
    unittest.main()
