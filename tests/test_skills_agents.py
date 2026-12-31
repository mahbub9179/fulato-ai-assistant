"""Unit tests for Skills & Agents API-first routing and description sanitization."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import brain, checks, providers, skills


class SkillsAgentsTests(unittest.TestCase):
    def test_clean_desc_strips_escaped_newlines_and_dangling_specifically(self):
        raw = "Use this agent for debugging.\\n\\nSpecifically:\\n\\n"
        self.assertEqual(skills._clean_desc(raw), "Use this agent for debugging.")
        raw2 = "Analyze metrics. Specifically:"
        self.assertEqual(skills._clean_desc(raw2), "Analyze metrics.")

    def test_agent_model_uses_api_first_instead_of_local_ollama(self):
        b = brain.Brain.__new__(brain.Brain)
        b.cfg = {"mode": "auto", "online": {"llm": "api:gem/gemini-2.5-flash"}}
        b.model = "qwen3.5:9b"

        with patch.object(providers, "all_models", return_value=[{"value": "api:gem/gemini-2.5-flash"}]), \
             patch.object(providers, "account", return_value=""):
            # Unpinned agent uses active online API model, NOT local Ollama
            self.assertEqual(b._agent_model({"id": "debugger", "name": "debugger"}), "api:gem/gemini-2.5-flash")

        # When offline mode is selected, falls back to local model
        b.cfg["mode"] = "offline"
        self.assertEqual(b._agent_model({"id": "debugger", "name": "debugger"}), "qwen3.5:9b")

        # Member account uses member's own API key, never owner's pinned cloud key
        b.cfg["mode"] = "auto"
        with patch.object(providers, "all_models", return_value=[{"value": "api:mem/groq-llama"}]), \
             patch.object(providers, "account", return_value="member-1"):
            self.assertEqual(
                b._agent_model({"id": "debugger", "name": "debugger", "model": "api:owner/gemini"}),
                "api:mem/groq-llama",
            )


if __name__ == "__main__":
    unittest.main()
