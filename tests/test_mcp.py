"""MCP client against a real server built with the official MCP SDK, plus the owner-only and ask-first rules."""
import sys
import tempfile
import unittest
from pathlib import Path

from assistant import mcp_client as m, tools

SERVER = str(Path(__file__).parent / "fixtures" / "demo_mcp_server.py")


class Mcp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.old, m.FILE = m.FILE, Path(cls.tmp.name) / "mcp.json"
        cls.s = m.save_server({"name": "demo", "transport": "stdio", "command": sys.executable, "args": [SERVER],
                               "env": {"DEMO_SECRET": "xyz"}})

    @classmethod
    def tearDownClass(cls):
        m.stop_all()
        m.FILE = cls.old
        cls.tmp.cleanup()

    def test_connect_list_and_call(self):
        r = m.test(self.s["id"])
        self.assertTrue(r["ok"], r)
        self.assertEqual({t["name"] for t in r["tools"]}, {"add", "shout", "fail"})
        self.assertEqual(m.mcp_call("demo", "add", {"a": 2, "b": 3}), "5.0")
        self.assertEqual(m.mcp_call("demo", "shout", '{"text": "hi"}'), "HI")

    def test_errors_are_reported_not_hidden(self):
        self.assertTrue(m.mcp_call("demo", "fail", {}).startswith("TOOL ERROR"))
        self.assertIn("no tool called", m.mcp_call("demo", "nope", {}))
        self.assertIn("no MCP server", m.mcp_call("ghost", "add", {}))

    def test_secrets_are_sealed_and_hidden(self):
        saved = m.servers()[0]["env"]["DEMO_SECRET"]
        self.assertTrue(saved.startswith("sealed:"))
        self.assertEqual(m.public(m.servers()[0])["env"], {"DEMO_SECRET": "••••"})

    def test_owner_only_and_ask_first(self):
        customer = {tools.get_datetime}  # any customer tool list
        self.assertNotIn(tools.REGISTRY["mcp_call"], tools.CUSTOMER)
        self.assertNotIn(tools.REGISTRY["mcp_tools"], tools.CUSTOMER)
        self.assertTrue(customer)
        token = tools._WHO.set({"uid": "", "admin": True, "name": "", "remote": False})
        try:
            self.assertTrue(tools.needs_approval("mcp_call", {"server": "demo"}))  # ask first is on by default
            m.save_server({"id": self.s["id"], "ask_first": False})
            self.assertFalse(tools.needs_approval("mcp_call", {"server": "demo"}))
        finally:
            tools._WHO.reset(token)
            m.save_server({"id": self.s["id"], "ask_first": True})
        token = tools._WHO.set({"uid": "", "admin": True, "name": "", "remote": True})
        try:
            m.save_server({"id": self.s["id"], "ask_first": False})
            self.assertTrue(tools.needs_approval("mcp_call", {"server": "demo"}))  # from a phone: always asks
        finally:
            tools._WHO.reset(token)
            m.save_server({"id": self.s["id"], "ask_first": True})

    def test_bad_settings_refused(self):
        with self.assertRaises(ValueError):
            m.save_server({"name": "x", "transport": "http", "url": "ftp://nope"})
        with self.assertRaises(ValueError):
            m.save_server({"name": "", "transport": "stdio", "command": "python"})


if __name__ == "__main__":
    unittest.main()
