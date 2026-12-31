"""Unit tests for Task T9: Least-privilege OAuth & bot connectors."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import config, connectors, secure


class ConnectorsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.p_cfg = patch.object(config, "DATA", self.data_dir)
        self.p_seal = patch.object(secure, "seal", side_effect=lambda v: "SEALED:" + v)
        self.p_unseal = patch.object(secure, "unseal", side_effect=lambda v: v.removeprefix("SEALED:"))
        self.p_cfg.start()
        self.p_seal.start()
        self.p_unseal.start()

    def tearDown(self):
        self.p_unseal.stop()
        self.p_seal.stop()
        self.p_cfg.stop()
        self._tmp.cleanup()

    def test_connect_hide_token_policy_and_isolation(self):
        secret_tok = "ya29.super-secret-oauth-token"
        items = connectors.connect("user-a", "gmail", secret_tok, "alice@example.com")
        gmail = next(c for c in items if c["id"] == "gmail")
        self.assertTrue(gmail["connected"])
        self.assertNotIn(secret_tok, str(items))
        self.assertNotIn("token_sealed", str(items))
        self.assertEqual(connectors.get_token("user-a", "gmail"), secret_tok)

        # User B cannot see User A's connector
        b_gmail = next(c for c in connectors.list_connectors("user-b") if c["id"] == "gmail")
        self.assertFalse(b_gmail["connected"])
        self.assertEqual(connectors.get_token("user-b", "gmail"), "")

        # Gmail draft-only policy enforced
        with self.assertRaises(ValueError):
            connectors.enforce_policy("gmail", "send_email")
        connectors.enforce_policy("gmail", "draft_email")

        # Disconnect clears token
        connectors.disconnect("user-a", "gmail")
        self.assertEqual(connectors.get_token("user-a", "gmail"), "")

        # Unknown connector rejected
        with self.assertRaises(ValueError):
            connectors.connect("user-a", "unknown_app", "123456")

    def test_connector_verification_ping_hides_secret(self):
        import io
        import urllib.request
        tok = "123456:FAKE_TELEGRAM_BOT_TOKEN_XYZ"
        connectors.connect("user-t", "telegram_bot", tok, "mybot")

        class _FakeResp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        with patch.object(urllib.request, "urlopen", return_value=_FakeResp(b'{"ok":true,"result":{"username":"fulato_bot"}}')):
            res = connectors.test_connector("user-t", "telegram_bot")
        self.assertTrue(res["ok"])
        self.assertIn("@fulato_bot", res["detail"])
        self.assertNotIn(tok, str(res))

        # Malformed Telegram token is rejected BEFORE making any HTTP request (SSRF/path-injection guard)
        connectors.connect("user-bad", "telegram_bot", "123456:../../evil#frag", "badbot")
        with patch.object(urllib.request, "urlopen", side_effect=AssertionError("urlopen should not be called")):
            bad_res = connectors.test_connector("user-bad", "telegram_bot")
        self.assertFalse(bad_res["ok"])
        self.assertIn("Invalid Telegram bot token format", bad_res["detail"])

    def test_google_suite_connect_and_live_plugin_actions(self):
        # 1-click Google Suite connects Gmail, Calendar, and Drive together
        items = connectors.connect_google_suite("user-g", "ya29.google-suite-test-token", "me@gmail.com")
        connected_ids = {c["id"] for c in items if c["connected"]}
        self.assertTrue({"gmail", "google_calendar", "google_drive"}.issubset(connected_ids))

        # Gmail draft-only policy enforced inside execute_action
        with self.assertRaises(ValueError):
            connectors.execute_action("user-g", "gmail", "send_email", {"to": "a@b.com"})

        # Gmail draft creation
        with patch.object(connectors, "_http_json", return_value={"id": "draft-123"}) as mock_http:
            res = connectors.execute_action(
                "user-g", "gmail", "create_draft",
                {"to": "client@example.com", "subject": "Proposal", "body": "Attached."},
            )
        self.assertTrue(res["ok"])
        self.assertEqual(res["draft_id"], "draft-123")
        mock_http.assert_called_once()

        # Google Calendar list_events
        cal_payload = {"items": [{"id": "ev1", "summary": "Product Sync", "start": {"dateTime": "2026-12-30T15:00:00Z"}, "end": {"dateTime": "2026-12-30T16:00:00Z"}}]}
        with patch.object(connectors, "_http_json", return_value=cal_payload):
            cal = connectors.execute_action("user-g", "google_calendar", "list_events", {"days": 3})
        self.assertEqual(cal["count"], 1)
        self.assertEqual(cal["items"][0]["summary"], "Product Sync")

        # Google Drive read_file exports Google Doc cleanly and rejects invalid IDs
        with self.assertRaises(ValueError):
            connectors.execute_action("user-g", "google_drive", "read_file", {"file_id": "../secret"})
        with patch.object(connectors, "_http_json", return_value={"id": "1234567890abcd", "name": "Roadmap", "mimeType": "application/vnd.google-apps.document"}), \
             patch.object(connectors, "_http_text", return_value="Q1 Goals: Ship plugins"):
            doc = connectors.execute_action("user-g", "google_drive", "read_file", {"file_id": "1234567890abcd"})
        self.assertTrue(doc["ok"])
        self.assertIn("Ship plugins", doc["text"])

        # GitHub repo validation rejects path traversal before HTTP
        connectors.connect("user-g", "github", "ghp_1234567890abcdef", "dev")
        with self.assertRaises(ValueError):
            connectors.execute_action("user-g", "github", "list_issues", {"repo": "owner/repo/../../evil"})

        # Prompt line includes connected plugins
        pline = connectors.connected_prompt_line("user-g")
        self.assertIn("google_calendar", pline)
        self.assertIn("gmail", pline)
        self.assertIn("github", pline)


if __name__ == "__main__":
    unittest.main()
