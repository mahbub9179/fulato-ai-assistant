"""Unit tests for Custom Instructions, Saved Prompts, Encrypted Sync, and SSE Streaming."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from assistant import chats, config, prompts, providers, sync


class TestPromptsAndSync(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_data = config.DATA
        config.DATA = Path(self.tmp.name)

    def tearDown(self):
        config.DATA = self.orig_data
        self.tmp.cleanup()

    def test_custom_instructions_isolated_per_account(self):
        prompts.save_custom_instructions("alice", "Backend engineer", "Concise bullet points")
        prompts.save_custom_instructions("bob", "Designer", "Warm and visual")

        self.assertEqual(prompts.get_custom_instructions("alice")["about_me"], "Backend engineer")
        self.assertEqual(prompts.get_custom_instructions("bob")["about_me"], "Designer")
        block = prompts.instructions_prompt_block("alice")
        self.assertIn("Backend engineer", block)
        self.assertIn("Concise bullet points", block)
        self.assertNotIn("Designer", block)

    def test_saved_prompts_crud_and_slash_normalization(self):
        item = prompts.save_prompt("alice", "Code Review", "Review this diff carefully:", slash="Review Diff!")
        self.assertEqual(item["slash"], "/reviewdiff")
        self.assertEqual(len(prompts.list_prompts("alice")), 1)
        self.assertEqual(len(prompts.list_prompts("bob")), 0)

        self.assertTrue(prompts.delete_prompt("alice", item["id"]))
        self.assertEqual(len(prompts.list_prompts("alice")), 0)

    def test_encrypted_sync_roundtrip_and_wrong_passphrase(self):
        prompts.save_custom_instructions("src_user", "Founder", "Direct replies")
        prompts.save_prompt("src_user", "Standup", "Summarize my tasks:", slash="/standup")
        chats.append_turn("src_user", "Plan my sprint", "Here is your sprint plan.", model="auto")

        env = sync.export_account_sync("src_user", "my-strong-sync-pass")
        self.assertEqual(env["alg"], "AES-256-GCM")
        self.assertNotIn("Plan my sprint", json.dumps(env))

        with self.assertRaises(ValueError):
            sync.decrypt_bundle(env, "wrong-passphrase")

        counts = sync.import_account_sync("dst_user", env, "my-strong-sync-pass")
        self.assertEqual(counts["instructions"], 1)
        self.assertEqual(counts["prompts"], 1)
        self.assertGreaterEqual(counts["threads"], 1)
        self.assertEqual(prompts.get_custom_instructions("dst_user")["about_me"], "Founder")
        self.assertEqual(prompts.list_prompts("dst_user")[0]["slash"], "/standup")


class TestProviderSseStreaming(unittest.TestCase):
    def test_parse_sse_stream_emits_tokens_and_tool_calls(self):
        lines = [
            'data: {"choices":[{"delta":{"content":"Hello "}}]}',
            'data: {"choices":[{"delta":{"content":"world!"}}]}',
            'data: [DONE]',
        ]
        fake_resp = SimpleNamespace(iter_lines=lambda decode_unicode=True: iter(lines))
        seen: list[str] = []
        content, calls, _ = providers._parse_sse_stream(fake_resp, on_text=seen.append)
        self.assertEqual(content, "Hello world!")
        self.assertEqual(seen, ["Hello ", "world!"])
        self.assertEqual(calls, [])

    def test_parse_sse_stream_reconstructs_tool_call(self):
        lines = [
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"tc1","type":"function","function":{"name":"open_app","arguments":"{\\"name\\":"}}]}}]}',
            'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\\"Chrome\\"}"}}]}}]}',
            'data: [DONE]',
        ]
        fake_resp = SimpleNamespace(iter_lines=lambda decode_unicode=True: iter(lines))
        content, calls, _ = providers._parse_sse_stream(fake_resp)
        self.assertEqual(content, "")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].function.name, "open_app")
        self.assertEqual(calls[0].function.arguments, {"name": "Chrome"})


class TestLocalhostAdminClaim(unittest.TestCase):
    def test_first_local_cloud_login_claims_admin_when_placeholder_unclaimed(self):
        from assistant import accounts
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            with patch.object(accounts, "USERS", d / "users.json"), \
                 patch.object(accounts, "SESSIONS", d / "sessions.json"), \
                 patch.object(accounts, "SITE", d / "site.json"), \
                 patch.object(accounts, "ADMIN_NOTE", d / "admin_note.txt"):
                accounts._fails.clear()
                accounts._save_users([accounts._new_user("Admin", "", "admin@fulato.local", None, "admin", "password")])
                cloud = {"email": "owner@example.com", "first": "Owner", "last": "One"}
                with patch.object(accounts, "_cloud_verify", return_value=cloud):
                    u = accounts.login("owner@example.com", "StrongPass123", "127.0.0.1")
                self.assertEqual(u["role"], "admin")


if __name__ == "__main__":
    unittest.main()
