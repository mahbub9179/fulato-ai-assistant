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


if __name__ == "__main__":
    unittest.main()
