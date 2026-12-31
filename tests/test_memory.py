"""Unit tests for Task T2: Personal Long-Term Memory (secret filtering, CRUD, pause, isolation)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import brain, gemini_live_pilot, tools


class PersonalMemoryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.owner_mem = self.data_dir / "memory.json"
        self.p_data = patch.object(tools, "DATA", self.data_dir)
        self.p_mem = patch.object(tools, "MEMORY_FILE", self.owner_mem)
        self.p_data.start()
        self.p_mem.start()

    def tearDown(self):
        self.p_mem.stop()
        self.p_data.stop()
        self._tmp.cleanup()

    def test_secret_filtering_blocks_sensitive_values(self):
        secrets = [
            "My OpenAI key is sk-proj-1234567890abcdefghijklmnop",
            "Gemini key AIzaSyD1234567890abcdefghijklmnopqrstuv",
            "Groq key gsk_1234567890abcdefghijklmnop",
            "Token ghp_1234567890abcdefghijklmnop",
            "-----BEGIN RSA PRIVATE KEY-----",
            "my password is superSecretValue99",
            "pin: 4829",
            "Card 4532 1488 0343 6467",
        ]
        for s in secrets:
            self.assertTrue(tools.is_secret_fact(s), f"Expected secret rejected: {s}")
            with self.assertRaises(ValueError):
                tools.add_memory(s)
            msg = tools.remember(s)
            self.assertIn("do not save", msg.lower())
        self.assertEqual(tools.memories(), [])

    def test_add_dedup_edit_clear_and_stale_guard(self):
        items = tools.add_memory("  I prefer concise bullet points.  ")
        self.assertEqual(items, ["I prefer concise bullet points."])
        # Case-insensitive dedup
        items2 = tools.add_memory("i prefer concise bullet points.")
        self.assertEqual(len(items2), 1)
        # Edit works with exact old_text
        items3 = tools.edit_memory(0, "I prefer concise bullet points.", "Prefer concise code-first answers.")
        self.assertEqual(items3, ["Prefer concise code-first answers."])
        # Stale old_text rejected
        with self.assertRaises(ValueError):
            tools.edit_memory(0, "wrong text", "Updated")
        # Editing into a secret is blocked
        with self.assertRaises(ValueError):
            tools.edit_memory(0, "Prefer concise code-first answers.", "password is myNewPassword123")
        # Clear empties account memory
        self.assertEqual(tools.clear_memories(), [])
        self.assertEqual(tools.memories(), [])

    def test_pause_hides_from_prompts_without_deleting(self):
        tools.add_memory("User builds Android and Windows apps")
        self.assertEqual(tools.active_memories(), ["User builds Android and Windows apps"])
        b = brain.Brain.__new__(brain.Brain)
        b.cfg = {"name": "FULATO", "owner_name": "Alex", "user_title": ""}
        b.skills = None
        self.assertIn("User builds Android and Windows apps", b.system_prompt(online=True))
        self.assertIn("User builds Android and Windows apps", gemini_live_pilot._build_system_instruction(""))

        tools.set_memory_paused(True)
        self.assertEqual(tools.active_memories(), [])
        self.assertEqual(tools.memories(), ["User builds Android and Windows apps"])
        self.assertNotIn("User builds Android and Windows apps", b.system_prompt(online=True))
        self.assertNotIn("User builds Android and Windows apps", gemini_live_pilot._build_system_instruction(""))

        tools.set_memory_paused(False)
        self.assertIn("User builds Android and Windows apps", b.system_prompt(online=True))

    def test_per_account_isolation_including_pause_state(self):
        tok_a = tools.set_who({"id": "user-a", "role": "member", "name": "Alice"})
        try:
            tools.add_memory("Alice likes dark theme")
            tools.set_memory_paused(True)
        finally:
            tools._WHO.reset(tok_a)

        tok_b = tools.set_who({"id": "user-b", "role": "member", "name": "Bob"})
        try:
            tools.add_memory("Bob likes short summaries")
            self.assertFalse(tools.memory_paused())
            self.assertEqual(tools.memories(), ["Bob likes short summaries"])
        finally:
            tools._WHO.reset(tok_b)

        # Owner file stays untouched
        self.assertEqual(tools.memories(), [])
        self.assertFalse(tools.memory_paused())


if __name__ == "__main__":
    unittest.main()
