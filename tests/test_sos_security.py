"""Unit tests for Hard-Level SOS Lockdown, tamper-evident audit log, and CSRF/security headers."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from assistant import accounts, config, devices, remote_relay, safety, security_audit, server


class _FakeHub:
    def __init__(self):
        self.events = []
        self.remote_dropped = 0

    def emit(self, kind, /, to=None, **data):
        self.events.append((kind, to, data))

    def drop_remote(self, code=4403):
        self.remote_dropped += 1
        return 1


class _FakeAsst:
    def __init__(self):
        self.cfg = {"server": {"port": 8765}}
        self.error = ""
        self.use_mic = False
        self.brain = None
        self.ready = type("Ev", (), {"is_set": lambda self: True})()

    def online(self):
        return False

    def stop_speaking(self):
        pass


class SosSecurityTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.patches = [
            patch.object(config, "DATA", self.data_dir),
            patch.object(safety, "DATA", self.data_dir),
            patch.object(safety, "FLAG", self.data_dir / "emergency_stop.flag"),
            patch.object(safety, "SOS_FILE", self.data_dir / "sos_lockdown.json"),
            patch.object(accounts, "DATA", self.data_dir),
            patch.object(accounts, "USERS", self.data_dir / "users.json"),
            patch.object(accounts, "SESSIONS", self.data_dir / "sessions.json"),
            patch.object(accounts, "SITE", self.data_dir / "site.json"),
            patch.object(devices, "DATA", self.data_dir),
            patch.object(devices, "FILE", self.data_dir / "devices.json"),
        ]
        for p in self.patches:
            p.start()
        safety._unlock_fails.clear()

    def tearDown(self):
        safety._unlock_fails.clear()
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()

    def test_audit_log_redacts_secrets_and_detects_tampering(self):
        e1 = security_audit.record(
            "login_failed",
            actor="tester@example.com",
            severity="warn",
            detail="bad key sk-1234567890abcdef1234567890 and Bearer superSecretTokenValue",
        )
        self.assertNotIn("sk-1234567890abcdef1234567890", e1["detail"])
        self.assertNotIn("superSecretTokenValue", e1["detail"])
        self.assertIn("[REDACTED]", e1["detail"])

        security_audit.record("sos_activated", actor="admin", severity="critical", detail="test")
        chk = security_audit.verify_chain()
        self.assertTrue(chk["ok"])
        self.assertEqual(chk["count"], 2)

        # Tamper with first line
        audit_path = self.data_dir / "security_audit.jsonl"
        lines = audit_path.read_text(encoding="utf-8").splitlines()
        obj = json.loads(lines[0])
        obj["detail"] = "tampered!"
        lines[0] = json.dumps(obj)
        audit_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        chk2 = security_audit.verify_chain()
        self.assertFalse(chk2["ok"])
        self.assertEqual(chk2["broken_at"], 0)

    def test_sos_activate_and_unlock_protections(self):
        # Create admin user + 2 sessions + LAN device + E2EE remote device
        accounts._write(accounts.SITE, {"signup_open": True})
        admin = accounts.signup("Admin", "User", "admin@example.com", "StrongPass!123")
        users = accounts.users()
        users[0]["role"] = "admin"
        accounts._save_users(users)
        host_sess = accounts.new_session(users[0], "Host PC")
        other_sess = accounts.new_session(users[0], "Remote Phone")
        devices.pair("My Phone", "192.168.1.50")
        rem = remote_relay.create_device("Pixel 9")

        hub = _FakeHub()
        info = safety.sos_activate(
            actor=admin["email"],
            reason="Lost phone",
            keep_session_token=host_sess,
            hub=hub,
            ip="127.0.0.1",
        )
        self.assertTrue(safety.sos_active())
        self.assertTrue(safety.halted())
        self.assertEqual(info["revoked_sessions"], 1)
        self.assertEqual(info["revoked_remote"], 1)
        self.assertEqual(hub.remote_dropped, 1)
        self.assertIsNotNone(accounts.session_user(host_sess))
        self.assertIsNone(accounts.session_user(other_sess))

        # E2EE relay blocked while SOS active
        env = remote_relay.encrypt_command(rem["device_id"], rem["secret_b64"], "pc_status")
        with self.assertRaises(PermissionError):
            remote_relay.dispatch_encrypted(env)

        # Remote unlock rejected
        with self.assertRaises(PermissionError):
            safety.sos_unlock(admin["id"], "StrongPass!123", is_local=False, ip="192.168.1.50")

        # Wrong password rejected and rate-limited after 5 failures
        for _ in range(safety.SOS_UNLOCK_MAX_FAILS):
            with self.assertRaises(ValueError):
                safety.sos_unlock(admin["id"], "WrongPass!999", is_local=True, ip="127.0.0.1")
        with self.assertRaises(RuntimeError):
            safety.sos_unlock(admin["id"], "StrongPass!123", is_local=True, ip="127.0.0.1")

        # Clear window -> valid local admin password unlocks
        safety._unlock_fails.clear()
        res = safety.sos_unlock(admin["id"], "StrongPass!123", is_local=True, ip="127.0.0.1")
        self.assertFalse(res["active"])
        self.assertFalse(safety.sos_active())
        self.assertFalse(safety.halted())

    def test_server_headers_csrf_and_sos_423_block(self):
        hub = server.Hub("FULATO")
        app = server.create_app(hub, _FakeAsst())
        client = TestClient(app)

        r = client.get("/api/ping")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Permissions-Policy", r.headers)
        self.assertEqual(r.headers.get("Cross-Origin-Opener-Policy"), "same-origin")

        # Cross-origin mutating request blocked with 403
        r_csrf = client.post("/api/clear", headers={"Origin": "https://evil.example.com"})
        self.assertEqual(r_csrf.status_code, 403)

        # Remote request during SOS lockdown returns 423 Locked
        safety.sos_activate(actor="admin@example.com", reason="Drill", hub=hub, ip="127.0.0.1")
        r_locked = client.get("/api/status", headers={"X-Forwarded-For": "203.0.113.5"})
        self.assertEqual(r_locked.status_code, 423)
        safety.SOS_FILE.unlink(missing_ok=True)
        safety.FLAG.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
