"""The phone and the PC keep the same chats and memory: what either adds, changes or deletes reaches the other."""
import copy
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import chats, sync, tools


def thread(tid, *texts, at=None, title="From the phone"):
    at = at or time.time() - 100
    msgs = [{"type": "reply" if i % 2 else "user", "text": t, "t": at + i} for i, t in enumerate(texts)]
    return {"id": tid, "title": title, "pinned": False, "created_at": at, "updated_at": at + len(texts), "messages": msgs}


class PhoneAndPc(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        (d / "chats").mkdir()
        for p in (patch.object(chats, "_file", lambda uid: d / "chats" / f"{uid}.json"), patch.object(tools, "DATA", d),
                  patch.object(tools, "MEMORY_FILE", d / "memory.json"), patch.object(sync, "_meta_file", lambda uid: d / f"meta-{uid}.json")):
            p.start()
            self.addCleanup(p.stop)
        tok = tools.set_who({"id": "amy", "role": "member", "name": "Amy"})
        self.addCleanup(lambda: tools._WHO.reset(tok))

    def send(self, threads=(), index=None, deleted=None, memory=(), base=(), uid="amy"):
        threads = list(threads)
        return sync.merge_device(uid, {"threads": threads, "index": {t["id"]: t["updated_at"] for t in threads} if index is None else index,
                                       "deleted": deleted or {}, "memory": list(memory), "memory_base": list(base)})

    def texts(self, tid, uid="amy"):
        return [m["text"] for m in chats.get_thread(uid, tid)["messages"]]

    def test_each_side_gets_what_it_lacks(self):
        mine = chats.append_turn("amy", "Asked on the PC", "Answered on the PC")
        out = self.send([thread("phone1", "Asked on the phone", "Answered there")])
        self.assertEqual(self.texts("phone1"), ["Asked on the phone", "Answered there"])
        self.assertIn(mine["id"], [t["id"] for t in out["threads"]])
        # nothing new: nothing travels the second time
        index = {t["id"]: t["updated_at"] for t in chats._load("amy")["threads"]}
        self.assertEqual(self.send(index=index)["threads"], [])

    def test_both_wrote_in_the_same_chat(self):
        t = thread("same", "one", "two")
        self.send([t])
        chats.append_turn("amy", "three on the PC", "four on the PC", tid="same")
        later = copy.deepcopy(t)
        later["messages"].append({"type": "user", "text": "between, on the phone", "t": t["messages"][-1]["t"] + 1})
        later["updated_at"] += 1
        out = self.send([later])
        want = ["one", "two", "between, on the phone", "three on the PC", "four on the PC"]
        self.assertEqual(self.texts("same"), want)
        self.assertEqual([m["text"] for m in out["threads"][0]["messages"]], want)

    def test_a_deleted_chat_stays_deleted_on_both(self):
        t = thread("gone", "bye")
        self.send([t])
        chats.delete_thread("amy", "gone")
        out = self.send([], index={"gone": t["updated_at"]})
        self.assertIn("gone", out["deleted"])
        self.send([t])  # an old copy does not bring it back
        self.assertIsNone(chats.get_thread("amy", "gone"))
        self.send([thread("there", "x")])
        self.send([], index={}, deleted={"there": time.time()})
        self.assertIsNone(chats.get_thread("amy", "there"))

    def test_written_after_it_was_deleted_elsewhere_is_kept(self):
        self.send([thread("keep", "x")])
        chats.append_turn("amy", "new words", "answer", tid="keep")
        self.send([], index={}, deleted={"keep": time.time() - 50})
        self.assertIsNotNone(chats.get_thread("amy", "keep"))

    def test_memory_both_ways(self):
        for m in ("Likes tea", "Has a cat"):
            tools.add_memory(m)
        out = self.send(memory=["Likes tea", "Plays chess"])
        self.assertEqual(set(out["memory"]), {"Likes tea", "Has a cat", "Plays chess"})
        base = out["memory"]
        out = self.send(memory=[m for m in base if m != "Has a cat"] + ["Runs daily"], base=base)  # forgot one, learned one
        self.assertEqual(set(tools.memories()), {"Likes tea", "Plays chess", "Runs daily"})
        self.assertEqual(out["memory"], tools.memories())

    def test_accounts_stay_apart_and_rubbish_does_no_harm(self):
        self.send([thread("amys", "secret of Amy")])
        out = self.send(uid="ben", index={})
        self.assertEqual(out["threads"], [])
        self.assertIsNone(chats.get_thread("ben", "amys"))
        out = sync.merge_device("amy", {"threads": [None, 5, {"id": "../x"}, {"id": "a", "messages": [3, {"type": "system", "text": "no"}]},
                                                    {"id": "b", "updated_at": "z", "messages": [{"type": "user", "text": "odd", "t": None}]}],
                                        "index": {"a": "b", "amys": None}, "deleted": {"amys": "now"}, "memory": "x", "memory_base": None})
        self.assertEqual(sorted(t["id"] for t in out["threads"]), ["amys", "b"])


if __name__ == "__main__":
    unittest.main()
