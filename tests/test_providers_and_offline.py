"""Tests for expanded AI providers (NVIDIA NIM, Free tier, native Anthropic Claude) and optional offline models."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from assistant import offline_models, providers, server


class ProvidersAndOfflineTests(unittest.TestCase):
    def test_presets_include_nvidia_claude_and_free_providers(self):
        for k in ("gemini", "groq", "openrouter", "github", "cerebras"):
            self.assertIn(k, providers.PRESETS)
            self.assertEqual(providers.PRESETS[k]["tier"], "free")
            self.assertTrue(providers.PRESETS[k]["key_url"].startswith("https://"))
            self.assertIn(k, providers.MEMBER_KINDS)

        for k in ("nvidia", "sambanova", "mistral", "huggingface", "anthropic", "openai", "deepseek", "xai", "perplexity", "together", "fireworks"):
            self.assertIn(k, providers.PRESETS)
            self.assertEqual(providers.PRESETS[k]["tier"], "paid")
            self.assertTrue(providers.PRESETS[k]["key_url"].startswith("https://"))
            self.assertIn(k, providers.MEMBER_KINDS)

    def test_free_model_detection_for_openrouter_and_free_tier(self):
        self.assertTrue(providers._is_free_model("gemini", "gemini-2.5-flash"))
        self.assertTrue(providers._is_free_model("gemini", "gemini-3-flash-preview"))
        self.assertFalse(providers._is_free_model("gemini", "gemini-2.5-pro"))
        self.assertFalse(providers._is_free_model("gemini", "gemini-2.5-flash-image"))
        self.assertTrue(providers._is_free_model("groq", "llama-3.3-70b-versatile"))
        self.assertTrue(providers._is_free_model("openrouter", "deepseek/deepseek-r1:free"))
        self.assertFalse(providers._is_free_model("openrouter", "anthropic/claude-sonnet-4"))
        self.assertFalse(providers._is_free_model("nvidia", "meta/llama-3.3-70b-instruct"))
        self.assertFalse(providers._is_free_model("anthropic", "claude-sonnet-4-20250514"))

    def test_filter_hides_paid_image_and_failed_models(self):
        from assistant import workspace
        gem_filtered = providers.filter_models_for_kind("gemini", [
            "gemini-2.5-pro", "gemini-2.5-flash-image", "gemini-3-flash-preview", "gemini-2.5-flash", "nano-banana-pro"
        ])
        self.assertEqual(gem_filtered, ["gemini-3-flash-preview", "gemini-2.5-flash"])
        or_filtered = providers.filter_models_for_kind("openrouter", [
            "openai/gpt-4o", "deepseek/deepseek-r1:free", "anthropic/claude-sonnet-4"
        ])
        self.assertEqual(or_filtered, ["deepseek/deepseek-r1:free"])

        fake_models = [
            {"value": "api:g1/gemini-2.5-pro", "label": "gemini-2.5-pro", "group": "Google Gemini", "provider": "Google Gemini", "free": False, "vision": True},
            {"value": "api:g1/gemini-2.5-flash", "label": "gemini-2.5-flash", "group": "Free Models", "provider": "Google Gemini", "free": True, "vision": True},
            {"value": "api:g1/gemini-3-flash-preview", "label": "gemini-3-flash-preview", "group": "Free Models", "provider": "Google Gemini", "free": True, "vision": True},
        ]
        orig_health = dict(workspace._health)
        try:
            workspace._health.clear()
            workspace._health["api:g1/gemini-2.5-flash"] = {"ok": False, "error": "404", "at": 1.0}
            with mock.patch.object(providers, "all_models", return_value=fake_models), \
                 mock.patch.object(workspace, "_ollama", return_value={"models": []}):
                listed = workspace.models("qwen3:8b", online=True)
                vals = [m["value"] for m in listed]
                self.assertIn("api:g1/gemini-3-flash-preview", vals)
                self.assertNotIn("api:g1/gemini-2.5-flash", vals)
                self.assertEqual(workspace.best_auto_model("qwen3:8b", online=True), "api:g1/gemini-3-flash-preview")
        finally:
            workspace._health.clear()
            workspace._health.update(orig_health)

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

    def test_pc_catalog_universal_hardware_recommendations(self):
        # Every catalog entry must carry required metadata without fabricated URLs
        required_keys = (
            "id", "ollama_tag", "name", "publisher", "parameters", "architecture",
            "quantization", "download_size_gb", "estimated_ram_gb", "recommended_vram_gb",
            "min_vram_gb", "context_length", "runtime", "modalities", "languages",
            "license", "official_source", "sha256", "category",
        )
        for m in offline_models.PC_MODEL_CATALOG:
            for k in required_keys:
                self.assertIn(k, m)
                self.assertNotEqual(m[k], "", f"Empty {k} in {m['id']}")

        by_id = {m["id"]: m for m in offline_models.PC_MODEL_CATALOG}

        # 1) 24 GB CUDA GPU -> recommends qwen3.8:27b
        hw_24 = {"cuda": True, "acceleration": "CUDA", "vram_total_gb": 24.0, "ram_total_gb": 32.0, "disk_free_gb": 100.0, "ollama_online": True}
        self.assertEqual(offline_models._pick_recommended_pc_id(hw_24), "qwen3.8:27b")
        self.assertEqual(offline_models.evaluate_pc_model_compatibility(hw_24, by_id["qwen3.8:27b"])["status"], "Recommended")

        # 2) 8 GB GPU -> recommends qwen3.5:9b (does NOT hardcode 27B)
        hw_8 = {"cuda": True, "acceleration": "CUDA", "vram_total_gb": 8.0, "ram_total_gb": 16.0, "disk_free_gb": 100.0, "ollama_online": True}
        self.assertEqual(offline_models._pick_recommended_pc_id(hw_8), "qwen3.5:9b")
        self.assertEqual(offline_models.evaluate_pc_model_compatibility(hw_8, by_id["qwen3.5:9b"])["status"], "Recommended")

        # 3) 4 GB GPU -> recommends qwen3.5:4b
        hw_4 = {"cuda": True, "acceleration": "CUDA", "vram_total_gb": 4.0, "ram_total_gb": 8.0, "disk_free_gb": 100.0, "ollama_online": True}
        self.assertEqual(offline_models._pick_recommended_pc_id(hw_4), "qwen3.5:4b")
        self.assertEqual(offline_models.evaluate_pc_model_compatibility(hw_4, by_id["qwen3.5:4b"])["status"], "Recommended")

        # 4) CPU-only 8 GB RAM laptop -> recommends ultra-light qwen2.5:1.5b
        hw_cpu = {"cuda": False, "acceleration": "CPU", "vram_total_gb": 0.0, "ram_total_gb": 8.0, "disk_free_gb": 50.0, "ollama_online": True}
        self.assertEqual(offline_models._pick_recommended_pc_id(hw_cpu), "qwen2.5:1.5b")
        self.assertEqual(offline_models.evaluate_pc_model_compatibility(hw_cpu, by_id["qwen2.5:1.5b"])["status"], "Recommended")
        self.assertIn(
            offline_models.evaluate_pc_model_compatibility(hw_cpu, by_id["qwen3.8:27b"])["status"],
            ("Requires More RAM", "Requires More VRAM"),
        )

    def test_pc_pull_rejects_unlisted_models_and_api_enforces_admin(self):
        with self.assertRaises(ValueError):
            offline_models.start_pc_pull("arbitrary-untrusted/model:latest")

        hub = server.Hub("FULATO")
        fake_asst = mock.MagicMock()
        fake_asst.cfg = {"server": {"port": 8765}, "llm": {"main": "qwen3.8:27b"}}
        app = server.create_app(hub, fake_asst)
        client = TestClient(app, base_url="http://127.0.0.1:8765")

        member_user = {"id": "u1", "role": "user", "status": "approved", "first": "M", "last": "U", "email": "m@example.com"}
        admin_user = {"id": "a1", "role": "admin", "status": "approved", "first": "A", "last": "D", "email": "a@example.com"}

        with mock.patch.object(server, "LOCAL", server.LOCAL | {"testclient"}), \
             mock.patch.object(server.accounts, "session_user", return_value=member_user):
            rcat = client.get("/api/local-models/pc/catalog", headers={"X-Session": "tok"})
            self.assertEqual(rcat.status_code, 200)
            body = rcat.json()
            self.assertIn("hardware", body)
            self.assertIn("models", body)
            self.assertEqual(body["active_model"], "qwen3.8:27b")

            for ep in ("/api/local-models/pc/pull", "/api/local-models/pc/activate", "/api/local-models/pc/delete"):
                r_denied = client.post(ep, json={"model_id": "qwen3.5:9b"}, headers={"X-Session": "tok"})
                self.assertEqual(r_denied.status_code, 403, f"Expected 403 for member on {ep}")

        with mock.patch.object(server, "LOCAL", server.LOCAL | {"testclient"}), \
             mock.patch.object(server.accounts, "session_user", return_value=admin_user):
            r_bad = client.post("/api/local-models/pc/pull", json={"model_id": "unknown:tag"}, headers={"X-Session": "tok"})
            self.assertEqual(r_bad.status_code, 400)


if __name__ == "__main__":
    unittest.main()
