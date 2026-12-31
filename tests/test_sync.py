"""Unit tests for Task T1: Zero-knowledge AES-256-GCM PC <-> Phone sync."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import config, sync, tools


class EncryptedSyncTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.p_data = patch.object(tools, "DATA", self.data_dir)
        self.p_cfg_data = patch.object(config, "DATA", self.data_dir)
        self.p_mem = patch.object(tools, "MEMORY_FILE", self.data_dir / "memory.json")
        self.p_data.start()
        self.p_cfg_data.start()
        self.p_mem.start()

    def tearDown(self):
        self.p_mem.stop()
        self.p_cfg_data.stop()
        self.p_data.stop()
        self._tmp.cleanup()

    def test_roundtrip_wrong_passphrase_and_tamper(self):
        payload = {"schema": 1, "memories": ["Likes dark mode"], "memory_paused": False}
        env = sync.encrypt_envelope(payload, "correct-horse-99")
        self.assertEqual(env["v"], 1)
        self.assertEqual(env["kdf"], "pbkdf2-sha256")
        self.assertEqual(sync.decrypt_envelope(env, "correct-horse-99"), payload)

        with self.assertRaises(ValueError):
            sync.decrypt_envelope(env, "wrong-passphrase-11")

        bad = dict(env)
        bad["ciphertext"] = "AA" + env["ciphertext"][2:]
        with self.assertRaises(ValueError):
            sync.decrypt_envelope(bad, "correct-horse-99")

        with self.assertRaises(ValueError):
            sync.encrypt_envelope(payload, "short")

    def test_merge_dedup_secret_filter_and_account_isolation(self):
        tok_a = tools.set_who({"id": "acct-a", "role": "member", "name": "A"})
        try:
            tools.add_memory("Prefer concise replies")
            res = sync.merge_account_payload(
                "acct-a",
                {
                    "memories": [
                        "prefer concise replies",
                        "Working on mobile app",
                        "my api key sk-proj-1234567890abcdefghijklmnop",
                    ],
                    "memory_paused": True,
                },
            )
            self.assertEqual(res["memories_added"], 1)
            self.assertEqual(res["total_memories"], 2)
            self.assertTrue(tools.memory_paused())
            self.assertNotIn("sk-proj", " ".join(tools.memories()))
        finally:
            tools._WHO.reset(tok_a)

        # Account B stays completely isolated
        tok_b = tools.set_who({"id": "acct-b", "role": "member", "name": "B"})
        try:
            self.assertEqual(tools.memories(), [])
            self.assertFalse(tools.memory_paused())
        finally:
            tools._WHO.reset(tok_b)

    def test_owner_merge_applies_reply_language_safely(self):
        saved_cfg = {}
        with patch.object(config, "load", return_value={"reply_language": "auto"}), \
             patch.object(config, "save", side_effect=lambda c: saved_cfg.update(c)):
            tok_owner = tools.set_who({"id": "owner", "role": "admin", "name": "Owner"})
            try:
                res = sync.merge_account_payload("owner", {"memories": [], "reply_language": "English"})
                self.assertEqual(res["reply_language"], "English")
                self.assertEqual(saved_cfg.get("reply_language"), "English")
            finally:
                tools._WHO.reset(tok_owner)


if __name__ == "__main__":
    unittest.main()
