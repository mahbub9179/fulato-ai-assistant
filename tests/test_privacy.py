"""Privacy centre: only my devices and my data, a backup that is checked, and a restore tried on a copy, never on real data."""
import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from assistant import accounts, planner, privacy

OWNER = {"id": "own1", "role": "admin", "first": "Owner", "email": "o@example.test", "pw": "HASH-SECRET"}
MEMBER = {"id": "memA", "role": "user", "first": "A", "email": "a@example.test", "pw": "HASH-OTHER"}


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.d = d = Path(t.name) / "data"
        d.mkdir()
        for p in (mock.patch.multiple(accounts, DATA=d, SESSIONS=d / "sessions.json", USERS=d / "users.json"),
                  mock.patch.multiple(planner, DATA=d, SCHEDULE=d / "schedule.json", NOTES=d / "notes.json", RUNS=d / "runs.json"),
                  mock.patch.object(accounts, "user_photo", lambda uid: d / "none.webp")):
            p.start()
            self.addCleanup(p.stop)
        self.put("users.json", [OWNER, MEMBER])
        self.put("notes.json", [{"text": "pc note"}, {"text": "mine", "uid": "own1"}, {"text": "secret of A", "uid": "memA"}])
        self.put("workspace/memA/docs/a.json", {"html": "doc of A"})
        self.put("workspace/own1/docs/o.json", {"html": "doc of owner"})
        self.put("models/big.json", {"skip": 1})
        self.put("play-store/key.json", {"skip": 1})
        self.put("studio/projects/p.json", {"v": 1})

    def put(self, name, data):
        p = self.d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data), encoding="utf-8")

    def get(self, name):
        return json.loads((self.d / name).read_text(encoding="utf-8"))


class Devices(Base):
    def test_mine_only_and_not_the_one_in_use(self):
        k, now = accounts._token_key, time.time()
        self.put("sessions.json", {k("me"): {"uid": "own1", "created": 1, "expires": now + 99, "agent": "Mozilla Windows Chrome/1"},
                                   k("phone"): {"uid": "own1", "created": 2, "expires": now + 99, "agent": "Android; wv)"},
                                   k("old"): {"uid": "own1", "created": 2, "expires": now - 9},
                                   k("other"): {"uid": "memA", "created": 3, "expires": now + 99}})
        s = privacy.sessions("own1", "me")
        self.assertEqual([(x["device"], x["current"]) for x in s], [("Chrome on Windows", True), ("FULATO app on Android", False)])
        for bad in (k("me")[:16], k("other")[:16], "", k("phone")[:3]):
            with self.assertRaises(accounts.Problem):
                privacy.end_session("own1", bad, "me")
        privacy.end_session("own1", s[1]["id"], "me")
        self.assertEqual(set(self.get("sessions.json")), {k("me"), k("old"), k("other")})


class Export(Base):
    def read(self, user):
        with zipfile.ZipFile(privacy.export(user, [{"type": "user", "text": "hi"}], self.d.parent / "x.zip")) as z:
            return {n: z.read(n).decode() for n in z.namelist()}

    def test_only_my_own_and_no_password(self):
        a, o = self.read(MEMBER), self.read(OWNER)
        self.assertIn("workspace/docs/a.json", a)
        self.assertIn("secret of A", a["notes.json"])
        for text in ("pc note", "mine", "doc of owner", "HASH"):
            self.assertNotIn(text, "".join(a.values()))
        self.assertIn("pc note", o["notes.json"])
        for text in ("secret of A", "doc of A", "HASH"):
            self.assertNotIn(text, "".join(o.values()))


class Backup(Base):
    def test_leaves_the_big_and_private_folders_out(self):
        for studio in (False, True):
            r = privacy.make_backup("", studio)
            with zipfile.ZipFile(self.d / "backups" / r["name"]) as z:
                tops = {n.split("/")[0] for n in z.namelist()}
            self.assertEqual(tops, {"users.json", "notes.json", "workspace"} | ({"studio"} if studio else set()))
            privacy.delete_backup(r["name"])
        self.assertEqual(privacy.backups()["items"], [])

    def test_a_name_cannot_leave_the_folder(self):
        for n in ("../users.json", "fulato-data-1.zip/../../users.json", "before.tgz", ""):
            with self.assertRaises(accounts.Problem):
                privacy.delete_backup(n)
        self.assertTrue((self.d / "users.json").exists())

    def test_locked_backup_and_restore_on_the_next_start(self):
        lock = os.urandom(9).hex()
        name = privacy.make_backup(lock, False)["name"]
        self.assertNotIn(b"example.test", (self.d / "backups" / name).read_bytes())
        self.put("notes.json", [{"text": "changed later"}])
        self.put("sessions.json", {"now": 1})
        self.put("workspace/own1/docs/new.json", {"made": "after"})
        (self.d / "emergency_stop.flag").write_text("on")
        with self.assertRaises(accounts.Problem):
            privacy.prepare_restore(name, "not the password")
        self.assertIsNone(privacy.apply_restore(self.d))
        privacy.prepare_restore(name, lock)
        self.assertEqual(self.get("notes.json")[0]["text"], "changed later")  # nothing changes while FULATO runs
        r = privacy.apply_restore(self.d)
        self.assertTrue(r["ok"])
        self.assertEqual(self.get("notes.json")[0]["text"], "pc note")
        self.assertEqual(json.loads((self.d / "backups" / r["kept"] / "notes.json").read_text())[0]["text"], "changed later")
        self.assertTrue((self.d / "workspace/own1/docs/new.json").exists() and (self.d / "emergency_stop.flag").exists())
        self.assertEqual(self.get("sessions.json"), {"now": 1})
        self.assertFalse((self.d / "restore-staging").exists())
        self.assertIsNone(privacy.apply_restore(self.d))  # once only

    def test_a_failure_in_the_middle_puts_everything_back(self):
        name = privacy.make_backup("", False)["name"]
        self.put("notes.json", [{"text": "now"}])
        self.put("users.json", [OWNER])
        privacy.prepare_restore(name, "")
        real, n = os.replace, []

        def broken(a, b):
            if "restore-staging" in str(a):
                n.append(1)
                if len(n) == 3:
                    raise PermissionError("in use")
            return real(a, b)
        with mock.patch.object(privacy.os, "replace", broken):
            self.assertFalse(privacy.apply_restore(self.d)["ok"])
        self.assertEqual((self.get("notes.json"), self.get("users.json")), ([{"text": "now"}], [OWNER]))

    def test_damaged(self):
        name = privacy.make_backup("", False)["name"]
        p = self.d / "backups" / name
        p.write_bytes(p.read_bytes()[:-40])
        with self.assertRaises(accounts.Problem):
            privacy.prepare_restore(name, "")


if __name__ == "__main__":
    unittest.main()
