"""Unit tests for first-try comprehension, multilingual app normalization, and transient API retry."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from assistant import brain, gemini_live_pilot, providers, screen_pilot


class AccuracyUpgradeTests(unittest.TestCase):
    def test_normalize_app_name_and_multilingual_instant_commands(self):
        self.assertEqual(screen_pilot.normalize_app_name("ক্রোম"), "chrome")
        self.assertEqual(screen_pilot.normalize_app_name("chrome browser"), "chrome")
        self.assertEqual(screen_pilot.normalize_app_name("টেলিগ্রাম"), "telegram")
        self.assertEqual(screen_pilot.normalize_app_name("tg"), "telegram")
        self.assertEqual(screen_pilot.normalize_app_name("পাওয়ারশেল"), "powershell")
        self.assertEqual(screen_pilot.normalize_app_name("ইউটিউব"), "youtube")

        c1 = screen_pilot.try_instant_command("ক্রোম ওপেন করো")
        self.assertIsNotNone(c1)
        self.assertEqual(c1[0].op, "open_app")
        self.assertEqual(c1[0].args["app"], "chrome")

        c2 = screen_pilot.try_instant_command("টেলিগ্রাম খোলো")
        self.assertIsNotNone(c2)
        self.assertEqual(c2[0].op, "open_app")
        self.assertEqual(c2[0].args["app"], "telegram")

        c3 = screen_pilot.try_instant_command("ইউটিউব খোলো")
        self.assertIsNotNone(c3)
        self.assertEqual(c3[0].op, "open_url")
        self.assertIn("youtube.com", c3[0].args["url"])

        c4 = screen_pilot.try_instant_command("launch vs code")
        self.assertIsNotNone(c4)
        self.assertEqual(c4[0].op, "open_app")
        self.assertEqual(c4[0].args["app"], "vs code")

    def test_gemini_live_instruction_includes_first_try_comprehension(self):
        inst = gemini_live_pilot._build_system_instruction("")
        self.assertIn("FIRST-TRY COMPREHENSION", inst)
        self.assertIn("PHONETIC TOLERANCE", inst)

    def test_brain_loop_retries_once_on_transient_api_error(self):
        b = object.__new__(brain.Brain)
        b.cfg = {"pc_access": False, "allow_commands": False}
        b.acted = []
        b._tools = lambda online: []

        fake_msg = SimpleNamespace(tool_calls=None, content="Recovered cleanly!", raw={"role": "assistant", "content": "Recovered cleanly!"})
        calls = {"n": 0}

        def flaky_chat(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("HTTP 503 temporarily unavailable")
            return SimpleNamespace(message=fake_msg)

        with patch.object(providers, "is_api_model", return_value=True), \
             patch.object(providers, "chat", side_effect=flaky_chat), \
             patch("assistant.brain.time.sleep", return_value=None):
            out = b._loop([{"role": "user", "content": "hello"}], "api:abc/gemini-3", online=True, ground=False)

        self.assertEqual(out, "Recovered cleanly!")
        self.assertEqual(calls["n"], 2)

    def test_providers_reasoning_model_and_auto_recovery(self):
        # 1. Reasoning model uses max_completion_tokens and omits temperature
        captured = []

        def fake_post_reasoning(url, headers=None, json=None, timeout=180):
            captured.append((url, headers, dict(json or {})))
            return SimpleNamespace(
                ok=True,
                status_code=200,
                text="",
                json=lambda: {"choices": [{"message": {"content": "", "reasoning_content": "Solved via reasoning!"}}]},
            )

        with patch.object(providers, "_get", return_value={"id": "p1", "kind": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1", "api_key": "sk-test"}), \
             patch.object(providers.requests, "post", side_effect=fake_post_reasoning):
            res = providers.chat("api:p1/o3-mini", [{"role": "user", "content": "hi"}], [], max_tokens=512)
        self.assertEqual(res.message.content, "Solved via reasoning!")
        self.assertIn("max_completion_tokens", captured[0][2])
        self.assertNotIn("temperature", captured[0][2])

        # 2. Provider rejecting tools with HTTP 400 auto-retries without tools
        attempts = []

        def fake_post_tools(url, headers=None, json=None, timeout=180):
            attempts.append(dict(json or {}))
            if len(attempts) == 1:
                return SimpleNamespace(ok=False, status_code=400, text="This model does not support tool calling")
            return SimpleNamespace(
                ok=True,
                status_code=200,
                text="",
                json=lambda: {"choices": [{"message": {"content": "Worked without tools!"}}]},
            )

        def dummy_tool(x: str) -> str:
            """Dummy tool."""
            return x

        with patch.object(providers, "_get", return_value={"id": "p2", "kind": "openrouter", "name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "api_key": "or-test"}), \
             patch.object(providers.requests, "post", side_effect=fake_post_tools):
            res2 = providers.chat("api:p2/some-free:free", [{"role": "user", "content": "hi"}], [dummy_tool])
        self.assertEqual(res2.message.content, "Worked without tools!")
        self.assertIn("tools", attempts[0])
        self.assertNotIn("tools", attempts[1])

        # 3. Text-only model rejecting images auto-strips image_url and succeeds
        img_attempts = []

        def fake_post_img(url, headers=None, json=None, timeout=180):
            img_attempts.append(dict(json or {}))
            if len(img_attempts) == 1:
                return SimpleNamespace(ok=False, status_code=400, text="image_url is not supported by this model")
            return SimpleNamespace(
                ok=True,
                status_code=200,
                text="",
                json=lambda: {"choices": [{"message": {"content": "Text fallback succeeded!"}}]},
            )

        with patch.object(providers, "_get", return_value={"id": "p3", "kind": "groq", "name": "Groq", "base_url": "https://api.groq.com/openai/v1", "api_key": "gsk-test"}), \
             patch.object(providers.requests, "post", side_effect=fake_post_img):
            res3 = providers.chat("api:p3/llama-3.3-70b-versatile", [{"role": "user", "content": "describe", "images": ["AAAA"]}], [])
        self.assertEqual(res3.message.content, "Text fallback succeeded!")
        self.assertIsInstance(img_attempts[0]["messages"][0]["content"], list)
        self.assertIsInstance(img_attempts[1]["messages"][0]["content"], str)

        # 4. OpenRouter gets recommended headers
        h = providers._headers({"kind": "openrouter", "base_url": "https://openrouter.ai/api/v1", "api_key": "or-key"})
        self.assertEqual(h.get("HTTP-Referer"), "https://fulato.com")
        self.assertEqual(h.get("X-Title"), "FULATO")

        # 5. Anthropic merges consecutive same-role messages cleanly
        sys_txt, anth = providers._to_anthropic([
            {"role": "system", "content": "sys"},
            {"role": "assistant", "content": "leading assistant ignored"},
            {"role": "user", "content": "first"},
            {"role": "user", "content": "second"},
            {"role": "assistant", "content": "reply1"},
        ])
        self.assertEqual(sys_txt, "sys")
        self.assertEqual([m["role"] for m in anth], ["user", "assistant"])
        self.assertEqual(len(anth[0]["content"]), 2)


if __name__ == "__main__":
    unittest.main()
