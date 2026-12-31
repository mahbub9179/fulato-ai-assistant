"""Unit tests for 1-Click OAuth 2.0 + PKCE plugin connect, auto-refresh, and Telegram import."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import urllib.parse

from assistant import config, connectors, planner, plugin_oauth, secure


class PluginOAuthTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.p_cfg = patch.object(config, "DATA", self.data_dir)
        self.p_seal = patch.object(secure, "seal", side_effect=lambda v: "SEALED:" + v)
        self.p_unseal = patch.object(secure, "unseal", side_effect=lambda v: v.removeprefix("SEALED:"))
        self.p_cfg.start()
        self.p_seal.start()
        self.p_unseal.start()
        plugin_oauth._pending.clear()

    def tearDown(self):
        plugin_oauth._pending.clear()
        self.p_unseal.stop()
        self.p_seal.stop()
        self.p_cfg.stop()
        self._tmp.cleanup()

    def test_google_pkce_start_callback_replay_block_and_auto_refresh(self):
        apps = plugin_oauth.save_app_creds("google", "1234567890-abc.apps.googleusercontent.com", "GOCSPX-secret-val")
        g_app = next(a for a in apps if a["id"] == "google")
        self.assertTrue(g_app["configured"])
        self.assertNotIn("GOCSPX-secret-val", str(apps))

        started = plugin_oauth.start_oauth("user-1", "google_suite", origin="http://localhost:8765")
        self.assertTrue(started["ok"])
        self.assertEqual(started["plugins"], ["gmail", "google_calendar", "google_drive"])
        parsed = urllib.parse.urlparse(started["auth_url"])
        qs = urllib.parse.parse_qs(parsed.query)
        self.assertEqual(qs["code_challenge_method"], ["S256"])
        self.assertEqual(qs["access_type"], ["offline"])
        state = qs["state"][0]

        with patch.object(plugin_oauth, "_post_form", return_value={
            "access_token": "ya29.initial-token",
            "refresh_token": "1//refresh-forever",
            "expires_in": 3600,
        }), patch.object(plugin_oauth, "_fetch_account_hint", return_value="owner@gmail.com"):
            done = plugin_oauth.complete_oauth(state=state, code="auth-code-123")
        self.assertTrue(done["ok"])
        self.assertEqual(done["account_hint"], "owner@gmail.com")
        self.assertEqual(connectors.get_token("user-1", "gmail"), "ya29.initial-token")
        self.assertEqual(connectors.get_token("user-1", "google_calendar"), "ya29.initial-token")
        self.assertEqual(connectors.get_token("user-1", "google_drive"), "ya29.initial-token")

        # Single-use CSRF state replay rejected
        replay = plugin_oauth.complete_oauth(state=state, code="auth-code-123")
        self.assertFalse(replay["ok"])

        # Expired token silently refreshes via sealed refresh_token
        connectors.connect("user-1", "gmail", "ya29.expired", "owner@gmail.com",
                           refresh_token="1//refresh-forever", expires_at=time.time() - 10)
        with patch.object(plugin_oauth, "refresh_google_token", return_value=("ya29.fresh-auto", time.time() + 3600)) as mock_ref:
            fresh = connectors.get_token("user-1", "gmail")
        self.assertEqual(fresh, "ya29.fresh-auto")
        mock_ref.assert_called_once_with("1//refresh-forever")

    def test_github_oauth_requires_secret_and_telegram_auto_import_admin_only(self):
        with self.assertRaises(ValueError):
            plugin_oauth.save_app_creds("github", "Iv1.onlyclientid", "")

        plugin_oauth.save_app_creds("github", "Iv1.validclientid", "gh_client_secret_999")
        started = plugin_oauth.start_oauth("user-2", "github", origin="http://localhost:8765")
        state = urllib.parse.parse_qs(urllib.parse.urlparse(started["auth_url"]).query)["state"][0]
        with patch.object(plugin_oauth, "_post_form", return_value={"access_token": "gho_real_tok"}), \
             patch.object(plugin_oauth, "_fetch_account_hint", return_value="@octocat"):
            res = plugin_oauth.complete_oauth(state=state, code="gh-code-1")
        self.assertTrue(res["ok"])
        self.assertEqual(connectors.get_token("user-2", "github"), "gho_real_tok")

        # Telegram auto-import blocked for non-admin members, succeeds for admin
        with patch.object(planner, "tg_conf", return_value={"token": "123456:ABCdefGHIjklMNOpqrSTUvwxYZ012345", "bot": "fulato_bot"}):
            with self.assertRaises(ValueError):
                connectors.auto_connect_local("member-1", "telegram_bot", is_admin=False)
            items = connectors.auto_connect_local("admin-1", "telegram_bot", is_admin=True)
            tg = next(c for c in items if c["id"] == "telegram_bot")
            self.assertTrue(tg["connected"])
            self.assertEqual(tg["account_hint"], "@fulato_bot")


if __name__ == "__main__":
    unittest.main()
