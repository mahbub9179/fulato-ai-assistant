"""Checks for account isolation (P0) and the model selector (P1). Run:
    .venv\\Scripts\\python -m unittest tests.test_security_models -v
"""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from assistant import providers, tools, workspace


class CustomerTools(unittest.TestCase):
    """A customer account must never get a tool that acts on the owner's PC."""
    PC_TOOLS = {"run_command", "write_text_file", "power", "open_app", "press_keys", "type_text", "click",
                "lock_pc", "set_volume", "read_text_file", "screenshot", "call_api"}

    def test_customer_gets_no_pc_tool(self):
        tok = tools.set_who({"id": "cust1", "role": "user", "first": "T"}, remote=True)
        try:
            names = {t.__name__ for t in tools.tools_for(True, pc_access=True, commands=True)}
        finally:
            tools._WHO.reset(tok)
        self.assertFalse(names & self.PC_TOOLS, names & self.PC_TOOLS)
        self.assertTrue(names <= {t.__name__ for t in tools.CUSTOMER})

    def test_customer_allowlist_has_no_pc_tool(self):
        self.assertFalse({t.__name__ for t in tools.CUSTOMER} & self.PC_TOOLS)


class ModelChoice(unittest.TestCase):
    LIST = [{"value": "auto", "label": "Auto", "group": "Recommended", "vision": True},
            {"value": "small:4b", "label": "small:4b", "group": "On this PC", "vision": False, "online": False},
            {"value": "big:cloud", "label": "big:cloud", "group": "Online", "vision": True, "online": True}]

    def test_manual_choice_is_used_exactly(self):
        with mock.patch.object(workspace, "models", return_value=self.LIST):
            self.assertEqual(workspace.pick_model("small:4b", "main:9b", False, True)[0], "small:4b")
            with mock.patch("assistant.router.online_models", return_value=[]):  # not the keys of the PC the test runs on
                self.assertEqual(workspace.pick_model("auto", "main:9b", False, True)[0], "main:9b")
            with mock.patch("assistant.router.online_models", return_value=["api:x/quick"]):
                self.assertEqual(workspace.pick_model("auto", "main:9b", False, True)[0], "api:x/quick")

    def test_bad_choices_are_refused_not_swapped(self):
        with mock.patch.object(workspace, "models", return_value=self.LIST):
            for args in (("nope:1b", False, True), ("big:cloud", False, False), ("small:4b", True, True)):
                with self.assertRaises(ValueError):
                    workspace.pick_model(args[0], "main:9b", args[1], args[2])

    def test_readable_provider_error(self):
        e = RuntimeError('Google Gemini error 404: [{ "error": { "code": 404, "message": "This model is gone." } }]')
        self.assertEqual(workspace.readable(e), "Google Gemini error 404: This model is gone.")

    def test_pdf_merge_needs_two(self):
        with self.assertRaises(ValueError):
            workspace.pdf_merge("abcdef12", [], "x")


class GeminiToolCalls(unittest.TestCase):
    def test_extra_fields_of_tool_calls_are_sent_back(self):
        reply = {"choices": [{"message": {"content": "", "tool_calls": [{
            "id": "c1", "type": "function", "extra_content": {"google": {"thought_signature": "SIG"}},
            "function": {"name": "get_datetime", "arguments": "{}"}}]}}]}
        fake = SimpleNamespace(ok=True, json=lambda: reply)
        with mock.patch.object(providers, "_get", return_value={"base_url": "http://x", "name": "P", "api_key": "k"}), \
                mock.patch.object(providers.requests, "post", return_value=fake):
            raw = providers.chat("api:p/m", [{"role": "user", "content": "hi"}], []).message.raw
        self.assertEqual(raw["tool_calls"][0]["extra_content"]["google"]["thought_signature"], "SIG")


class ServerRules(unittest.TestCase):
    src = Path(__file__).resolve().parent.parent.joinpath("assistant", "server.py").read_text(encoding="utf-8")

    def test_admin_pages_and_tool_servers_are_admin_only(self):
        # /api/providers is open to every account on purpose: each one manages only its own keys (test_isolation)
        self.assertIn('path.startswith(("/api/admin/", "/api/mcp"))', self.src)
        self.assertIn('"/api/apis"', self.src)  # custom API tools stay the owner's

    def test_cors_allows_only_the_phone_app(self):
        self.assertNotIn('allow_origins=["*"]', self.src)
        self.assertIn('APP_ORIGINS = ["http://localhost", "https://localhost", "capacitor://localhost"]', self.src)

    def test_settings_hide_owner_fields_from_customers(self):
        self.assertIn('for k in ("lan", "wake_words", "call_names", "user_title", "allow_commands")', self.src)


if __name__ == "__main__":
    unittest.main()
