"""Unit tests for Task T5: 1-Click Local Folder & Document Brain."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import knowledge, workspace as ws


class LocalFolderBrainTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ws_dir = self.root / "ws"
        self.ws_dir.mkdir()
        self.notes_dir = self.root / "MyNotes"
        self.notes_dir.mkdir()
        (self.notes_dir / "project_plan.md").write_text(
            "Launch target is FULATO Atlas release with encrypted sync.", encoding="utf-8"
        )
        # Sensitive files that must never be indexed
        (self.notes_dir / ".env").write_text("SECRET_TOKEN=should_never_be_indexed", encoding="utf-8")
        (self.notes_dir / "server.pem").write_text("PRIVATE KEY MATERIAL", encoding="utf-8")
        (self.notes_dir / "keys.json").write_text('{"api":"secret"}', encoding="utf-8")
        nm = self.notes_dir / "node_modules"
        nm.mkdir()
        (nm / "junk.js").write_text("never index node_modules", encoding="utf-8")

        self.p_home = patch.object(ws, "_home", lambda uid: self._uid_dir(uid))
        self.p_embed = patch.object(knowledge, "embed", lambda texts: None)
        self.p_home.start()
        self.p_embed.start()
        knowledge._cache.clear()

    def _uid_dir(self, uid: str) -> Path:
        p = self.ws_dir / uid
        p.mkdir(parents=True, exist_ok=True)
        (p / "docs").mkdir(exist_ok=True)
        (p / "files").mkdir(exist_ok=True)
        return p

    def tearDown(self):
        knowledge._cache.clear()
        self.p_embed.stop()
        self.p_home.stop()
        self._tmp.cleanup()

    def test_add_search_exclude_secrets_and_remove_purges_index(self):
        uid = "owner-test"
        folders = knowledge.add_folder(uid, str(self.notes_dir))
        self.assertEqual(len(folders), 1)
        res = knowledge.sync(uid)
        self.assertEqual(res["files"], 1)

        hits = knowledge.search(uid, "FULATO Atlas encrypted sync")
        self.assertTrue(hits)
        self.assertIn("project_plan.md", hits[0]["name"])

        # Secrets and node_modules must never appear in results
        self.assertEqual(knowledge.search(uid, "should_never_be_indexed"), [])
        self.assertEqual(knowledge.search(uid, "PRIVATE KEY MATERIAL"), [])
        self.assertEqual(knowledge.search(uid, "never index node_modules"), [])

        # Removing folder immediately purges its chunks
        knowledge.remove_folder(uid, str(self.notes_dir))
        knowledge.sync(uid)
        self.assertEqual(knowledge.search(uid, "FULATO Atlas"), [])

    def test_blocks_system_folder(self):
        with self.assertRaises(ValueError):
            knowledge.add_folder("owner-test", r"C:\Windows")


if __name__ == "__main__":
    unittest.main()
