"""Unit tests for persistent multi-thread conversations and account isolation."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import brain, chats, config


class ChatsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.p_cfg = patch.object(config, "DATA", self.data_dir)
        self.p_cfg.start()

    def tearDown(self):
        self.p_cfg.stop()
        self._tmp.cleanup()

    def test_threads_auto_title_pin_search_and_clear_preserves_history(self):
        uid = "user-a"
        t1 = chats.append_turn(uid, "Write a concise onboarding checklist for a SaaS app", "Here is your checklist.", model="gemini-3")
        self.assertIn("onboarding", t1["title"].lower())
        self.assertEqual(len(t1["messages"]), 2)

        # Clear active chat starts a blank chat WITHOUT deleting t1
        chats.clear_active(uid)
        self.assertEqual(chats.get_active_messages(uid), [])
        listed = chats.list_threads(uid)
        self.assertEqual(listed["active_id"], "")
        self.assertEqual(len(listed["threads"]), 1)

        # New turn creates a second thread automatically
        t2 = chats.append_turn(uid, "Explain Python asyncio in two sentences", "Asyncio runs concurrent tasks.", model="groq")
        self.assertNotEqual(t1["id"], t2["id"])

        # Pinning puts t1 above newer t2
        chats.pin_thread(uid, t1["id"], True)
        ordered = chats.list_threads(uid)["threads"]
        self.assertEqual(ordered[0]["id"], t1["id"])
        self.assertTrue(ordered[0]["pinned"])

        # Search filters by title and message content
        found = chats.list_threads(uid, query="asyncio")["threads"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["id"], t2["id"])

        # Rename & activate restore messages
        chats.rename_thread(uid, t2["id"], "Asyncio Notes")
        restored = chats.activate_thread(uid, t2["id"])
        self.assertEqual(restored["title"], "Asyncio Notes")
        self.assertEqual(len(chats.get_active_messages(uid)), 2)

        # Convert to brain history format
        bh = chats.to_brain_history(restored["messages"])
        self.assertEqual(bh[0]["role"], "user")
        self.assertEqual(bh[1]["role"], "assistant")

        # Delete removes active cleanly
        res = chats.delete_thread(uid, t2["id"])
        self.assertTrue(res["was_active"])
        self.assertEqual(chats.get_active_messages(uid), [])

    def test_account_isolation(self):
        ta = chats.append_turn("alice", "Alice private secret plan", "Kept private.")
        tb = chats.append_turn("bob", "Bob grocery list", "Milk and bread.")
        self.assertEqual([t["id"] for t in chats.list_threads("alice")["threads"]], [ta["id"]])
        self.assertIsNone(chats.get_thread("alice", tb["id"]))
        with self.assertRaises(KeyError):
            chats.activate_thread("alice", tb["id"])
        with self.assertRaises(KeyError):
            chats.rename_thread("alice", tb["id"], "Hijacked")
        with self.assertRaises(KeyError):
            chats.delete_thread("alice", tb["id"])

    def test_brain_load_and_clear_account_history(self):
        b = object.__new__(brain.Brain)
        b.history = []
        b._members = {}
        b._owner_uid = lambda: "owner-1"

        hist = [{"role": "user", "content": "Hello"}, {"role": "assistant", "content": "Hi!"}]
        b.load_account_history("owner-1", hist)
        self.assertEqual(len(b.history), 2)
        b.clear_account_history("owner-1")
        self.assertEqual(b.history, [])

        b.load_account_history("member-9", hist)
        self.assertEqual(len(b._members["member-9"]), 2)
        self.assertEqual(b.history, [])
        b.clear_account_history("member-9")
        self.assertEqual(b._members["member-9"], [])


if __name__ == "__main__":
    unittest.main()
