"""Tests for expanded AI providers (NVIDIA NIM, Free tier, native Anthropic Claude) and optional offline models."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assistant import offline_models, providers


class ProvidersAndOfflineTests(unittest.TestCase):
    def test_presets_include_nvidia_claude_and_free_providers(self):
        for k in ("nvidia", "gemini", "groq", "openrouter", "github", "sambanova", "cerebras", "mistral", "huggingface"):
            self.assertIn(k, providers.PRESETS)
            self.assertEqual(providers.PRESETS[k]["tier"], "free")
            self.assertTrue(providers.PRESETS[k]["key_url"].startswith("https://"))
            self.assertIn(k, providers.MEMBER_KINDS)

        for k in ("anthropic", "openai", "deepseek", "xai", "perplexity", "together", "fireworks"):
            self.assertIn(k, providers.PRESETS)
            self.assertEqual(providers.PRESETS[k]["tier"], "paid")
            self.assertTrue(providers.PRESETS[k]["key_url"].startswith("https://"))
            self.assertIn(k, providers.MEMBER_KINDS)

    def test_free_model_detection_for_openrouter_and_free_tier(self):
        self.assertTrue(providers._is_free_model("nvidia", "meta/llama-3.3-70b-instruct"))
        self.assertTrue(providers._is_free_model("gemini", "gemini-2.5-flash"))
        self.assertTrue(providers._is_free_model("openrouter", "deepseek/deepseek-r1:free"))
        self.assertFalse(providers._is_free_model("openrouter", "anthropic/claude-sonnet-4"))
        self.assertFalse(providers._is_free_model("anthropic", "claude-sonnet-4-20250514"))

    def test_anthropic_messages_conversion_and_chat_response(self):
        sys_prompt, anth_msgs = providers._to_anthropic([
            {"role": "system", "content": "You are FULATO."},
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "call_1", "function": {"name": "get_time", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "call_1", "content": "12:00"},
        ])
        self.assertEqual(sys_prompt, "You are FULATO.")
        self.assertEqual(len(anth_msgs), 3)
        self.assertEqual(anth_msgs[1]["content"][0]["type"], "tool_use")
        self.assertEqual(anth_msgs[2]["content"][0]["type"], "tool_result")

        fake_resp = mock.MagicMock()
        fake_resp.ok = True
        fake_resp.json.return_value = {
            "content": [
                {"type": "text", "text": "Hello from Claude!"},
                {"type": "tool_use", "id": "tu_1", "name": "ping", "input": {"x": 1}},
            ]
        }
        with mock.patch.object(providers, "_get", return_value={
            "id": "c1", "kind": "anthropic", "name": "Anthropic Claude",
            "base_url": "https://api.anthropic.com/v1", "api_key": "sk-ant-test",
        }), mock.patch.object(providers.requests, "post", return_value=fake_resp) as mpost:
            res = providers.chat("api:c1/claude-sonnet-4-20250514", [{"role": "user", "content": "Hello"}], [])
            self.assertEqual(res.message.content, "Hello from Claude!")
            self.assertEqual(len(res.message.tool_calls), 1)
            self.assertEqual(res.message.tool_calls[0].function.name, "ping")
            self.assertEqual(res.message.tool_calls[0].function.arguments, {"x": 1})
            called_url = mpost.call_args.args[0]
            self.assertTrue(called_url.endswith("/messages"))

    def test_offline_models_status_shape_and_install_optional_flag(self):
        st = offline_models.status()
        self.assertIn("installed", st)
        self.assertIn("packs", st)
        self.assertEqual([p["id"] for p in st["packs"]], ["llm", "stt", "tts"])
        self.assertIn("job", st)

        install_src = (Path(__file__).resolve().parent.parent / "setup" / "install.py").read_text(encoding="utf-8")
        self.assertIn("OFFLINE_MODEL_IDS", install_src)
        self.assertIn('"--offline"', install_src)


if __name__ == "__main__":
    unittest.main()
