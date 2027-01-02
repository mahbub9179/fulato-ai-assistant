"""The automatic choice of a quick model, on the PC and on the phone."""
import json
import pathlib
import shutil
import subprocess
import unittest

from assistant import model_speed as ms

ROOT = pathlib.Path(__file__).resolve().parent.parent
LISTS = {
    "gemini": ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview", "gemini-3.1-flash-lite",
               "gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash", "gemini-4-carbon", "gemini-helium",
               "gemma-4-26b-a4b-it"],
    "groq": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"],
    "openai": ["gpt-4o-mini", "gpt-5.6-luna", "gpt-6-luna", "gpt-6-luna-pro", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-6.3-astra"],
    "anthropic": ["claude-fable-5-2", "claude-opus-5-6", "claude-sonnet-5-6", "claude-sonnet-5-5", "claude-haiku-5-5",
                  "claude-haiku-4-5-20251001", "claude-sonnet-4-20250514"],
    "openrouter": ["nvidia/nemotron-3.5-lightning:free", "google/gemma-4-26b-a4b-it:free", "z-ai/glm-5.3:free",
                   "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"],
    "deepseek": ["deepseek-v4-pro", "deepseek-flash"],
    "cerebras": ["inkling-2-small", "gpt-oss-120b", "qwen-3.8-27b"],
    "xai": ["grok-4.5", "grok-4.7", "grok-4.6"],
    "together": ["meta-llama/Llama-3.3-70B-Instruct-Turbo", "deepseek-ai/DeepSeek-V3"],
}


class ModelSpeed(unittest.TestCase):
    def test_pilot_gets_the_quickest_family_in_its_newest_version(self):
        first = {k: ms.order_for_speed(k, v)[0] for k, v in LISTS.items()}
        self.assertEqual(first["gemini"], "gemini-3.5-flash-lite")
        self.assertEqual(first["groq"], "openai/gpt-oss-20b")
        self.assertEqual(first["openai"], "gpt-6-luna")
        self.assertEqual(first["anthropic"], "claude-haiku-5-5")
        self.assertEqual(first["openrouter"], "nvidia/nemotron-3.5-lightning:free")
        self.assertEqual(first["deepseek"], "deepseek-flash")
        self.assertEqual(first["cerebras"], "gpt-oss-120b")
        self.assertEqual(first["xai"], "grok-4.7")

    def test_a_coming_version_is_found_without_a_new_release(self):
        self.assertEqual(ms.order_for_speed("gemini", LISTS["gemini"] + ["gemini-3.9-flash-lite"])[0], "gemini-3.9-flash-lite")
        self.assertEqual(ms.order_for_speed("anthropic", LISTS["anthropic"] + ["claude-haiku-6"])[0], "claude-haiku-6")
        self.assertEqual(ms.order_for_speed("openai", LISTS["openai"] + ["gpt-7-luna"])[0], "gpt-7-luna")

    def test_chat_choice(self):
        self.assertEqual(ms.order_for_chat("gemini", LISTS["gemini"])[0], "gemini-3.8-flash")
        self.assertEqual(ms.order_for_chat("anthropic", LISTS["anthropic"])[0], "claude-sonnet-5-6")
        self.assertEqual(ms.order_for_chat("groq", LISTS["groq"])[0], "openai/gpt-oss-120b")
        self.assertEqual(ms.order_for_chat("openai", LISTS["openai"])[0], "gpt-6.1-terra")

    def test_nothing_is_lost(self):
        for kind, models in LISTS.items():
            self.assertCountEqual(ms.order_for_speed(kind, models), models)
            self.assertCountEqual(ms.order_for_chat(kind, models), models)

    def test_speed_fields(self):
        self.assertEqual(ms.gemini_thinking("gemini-3.5-flash-lite"), {"thinkingLevel": "minimal"})
        self.assertEqual(ms.gemini_thinking("gemini-3.8-flash"), {"thinkingLevel": "low"})
        self.assertEqual(ms.gemini_thinking("gemini-2.5-flash-lite"), {"thinkingBudget": 0})
        self.assertIsNone(ms.gemini_thinking("gemma-4-26b-a4b-it"))
        self.assertIsNone(ms.gemini_thinking("gemini-4-carbon", fast=False))
        self.assertEqual(ms.speed_fields("openai", "gpt-6-luna", tools=True), {"reasoning_effort": "none"})
        self.assertEqual(ms.speed_fields("openai", "gpt-4o-mini", fast=True), {})
        self.assertEqual(ms.speed_fields("openai", "gpt-6.3-astra"), {})
        self.assertEqual(ms.speed_fields("anthropic", "claude-haiku-5-5", fast=True), {"thinking": {"type": "disabled"}})
        self.assertEqual(ms.speed_fields("anthropic", "claude-sonnet-5-6", fast=True), {"output_config": {"effort": "low"}})
        self.assertFalse(ms.takes_temperature("gpt-6-luna"))
        self.assertFalse(ms.takes_temperature("claude-haiku-5-5"))
        self.assertTrue(ms.takes_temperature("claude-haiku-4-5"))

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_phone_chooses_the_same(self):
        script = (
            "const m = await import(process.argv[1]); const d = JSON.parse(process.argv[2]);"
            "const o = {}; for (const [k, l] of Object.entries(d.lists)) o[k] = [m.orderForChat(k, l), m.orderForSpeed(k, l),"
            " l.map((x) => [m.speedFields(k, x, true), m.speedFields(k, x, false), m.speedFields(k, x, false, true),"
            " m.geminiThinking(x, true), m.geminiThinking(x, false), m.takesTemperature(x)])]; console.log(JSON.stringify(o))")
        run = subprocess.run(["node", "--input-type=module", "-e", script, (ROOT / "app/src/models.ts").as_uri(),
                              json.dumps({"lists": LISTS})], capture_output=True, text=True, timeout=60)
        if "ERR_UNKNOWN_FILE_EXTENSION" in run.stderr:
            self.skipTest("this node cannot read TypeScript")
        self.assertEqual(run.returncode, 0, run.stderr[-600:])
        phone = json.loads(run.stdout)
        for k, models in LISTS.items():
            pc = [ms.order_for_chat(k, models), ms.order_for_speed(k, models),
                  [[ms.speed_fields(k, x, True), ms.speed_fields(k, x), ms.speed_fields(k, x, tools=True),
                    ms.gemini_thinking(x), ms.gemini_thinking(x, False), ms.takes_temperature(x)] for x in models]]
            self.assertEqual(phone[k], pc, k)


if __name__ == "__main__":
    unittest.main()
