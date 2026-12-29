"""Tests for the bundled build-your-own-x knowledge base, skill, blueprints, and Pilot/Assistant wiring."""
from __future__ import annotations

import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from assistant import build_x, gemini_live_pilot, pilot_coder, screen_pilot, tools
from assistant.skills import Skills


class TestBuildYourOwnX(unittest.TestCase):
    def test_data_completeness_and_integrity(self):
        self.assertTrue(build_x.README_PATH.is_file())
        self.assertGreaterEqual(build_x.README_PATH.stat().st_size, 50188)
        self.assertEqual(len(build_x.README_PATH.read_text(encoding="utf-8").splitlines()), 531)
        self.assertTrue(build_x.CATALOG_PATH.is_file())

        st = build_x.stats()
        self.assertEqual(st["categories"], 31)
        self.assertEqual(st["entries"], 383)
        self.assertGreaterEqual(st["languages"], 40)

        raw = json.loads(build_x.CATALOG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(raw["category_count"], 31)
        self.assertEqual(raw["entry_count"], 383)
        seen_ids = set()
        for cat in raw["categories"]:
            self.assertTrue(cat["slug"])
            self.assertTrue(cat["title"])
            self.assertEqual(cat["count"], len(cat["entries"]))
            for entry in cat["entries"]:
                self.assertTrue(entry["id"])
                self.assertNotIn(entry["id"], seen_ids)
                seen_ids.add(entry["id"])
                self.assertTrue(entry["title"])
                self.assertTrue(entry["language"])
                self.assertTrue(entry["url"].startswith(("http://", "https://")))

    def test_all_31_categories_have_complete_blueprints(self):
        cats = build_x.list_categories()
        self.assertEqual(len(cats), 31)
        for cat in cats:
            slug = cat["slug"]
            self.assertIn(slug, build_x.BLUEPRINTS, f"Missing blueprint for {slug}")
            bp = build_x.get_blueprint(slug)
            self.assertIsNotNone(bp)
            self.assertTrue(bp["summary"])
            self.assertGreaterEqual(len(bp["core_components"]), 3)
            self.assertGreaterEqual(len(bp["milestones"]), 3)
            self.assertGreaterEqual(len(bp["verification"]), 2)
            self.assertGreaterEqual(len(bp["guides"]), 1)

    def test_search_and_alias_accuracy(self):
        cases = [
            ("llm", "", "ai-model"),
            ("database", "Python", "database"),
            ("compiler", "", "programming-language"),
            ("dns", "", "uncategorized"),
            ("git", "", "git"),
            ("docker", "", "docker"),
            ("ray tracer", "", "3d-renderer"),
            ("regex", "", "regex-engine"),
            ("web server", "", "web-server"),
            ("blockchain", "Rust", "blockchain-cryptocurrency"),
        ]
        for query, language, expected_slug in cases:
            hits = build_x.search(query=query, language=language, limit=10)
            self.assertGreaterEqual(len(hits), 1, f"No search hits for ({query}, {language})")
            self.assertTrue(
                any(h["category_slug"] == expected_slug for h in hits),
                f"Expected slug {expected_slug} for ({query}, {language}), got {[h['category_slug'] for h in hits]}",
            )
            if language:
                self.assertTrue(
                    all(build_x._lang_match(h["language"], language) for h in hits),
                    f"Language filter failed for {language}: {[h['language'] for h in hits]}",
                )
            for h in hits:
                self.assertTrue(h["url"].startswith(("http://", "https://")))

    def test_builtin_skill_discovery_and_read(self):
        sk = Skills()
        self.assertIn("build-your-own-x", sk.items)
        item = sk.items["build-your-own-x"]
        self.assertEqual(item["source"], "built-in")
        self.assertTrue(sk.trusted("build-your-own-x"))
        self.assertTrue(sk.ready(item))
        self.assertLess(item["chars"], 8500)
        body = sk.read("build-your-own-x")
        self.assertIn("get_build_blueprint", body)
        self.assertIn("search_build_guides", body)
        self.assertIn("references/catalog.json", body)
        self.assertNotIn("truncated", body.lower())

    def test_tools_registration_and_customer_allowlist(self):
        for fn in (tools.search_build_guides, tools.get_build_blueprint):
            self.assertIn(fn, tools.TOOLS)
            self.assertIn(fn.__name__, tools.REGISTRY)
            self.assertIn(fn, tools.SAFE)
            self.assertIn(fn, tools.CUSTOMER)

        cats_text = tools.search_build_guides()
        self.assertIn("31 categories", cats_text)
        self.assertIn("383 curated guides", cats_text)

        llm_text = tools.search_build_guides("llm", language="Python")
        self.assertIn("LLMs-from-scratch", llm_text)

        db_bp = tools.get_build_blueprint("database", language="Python")
        self.assertIn("Build Your Own Database", db_bp)
        self.assertIn("Core Components", db_bp)
        self.assertIn("Build Milestones", db_bp)
        self.assertIn("Verification Checks", db_bp)

        dns_bp = tools.get_build_blueprint("dns", language="Rust")
        self.assertIn("DNS", dns_bp)
        self.assertIn("http", dns_bp)

    def test_screen_pilot_and_gemini_live_integration(self):
        decls = gemini_live_pilot.LIVE_TOOLS[0]["functionDeclarations"]
        names = {d["name"] for d in decls}
        self.assertIn("build_blueprint", names)
        self.assertIn("build_blueprint", screen_pilot._READ_ONLY_TOOLS)

        # Must remain callable even during Emergency Stop because it is read-only
        with patch.object(screen_pilot.safety, "halted", return_value=True):
            res = screen_pilot.pilot._run_live_tool(
                "build_blueprint",
                {"topic": "database", "language": "python"},
            )
        self.assertIn("Build Your Own Database", res)
        self.assertNotIn("Blocked", res)

    def test_pilot_coder_auto_context_and_blueprint_op(self):
        ctx = build_x.auto_context_for_goal("Build my own SQL database engine in Python")
        self.assertIn("Build Your Own Database", ctx)
        self.assertLessEqual(len(ctx), 2400)
        self.assertEqual(build_x.auto_context_for_goal("Send an email to John"), "")

        seen_msgs = []
        calls = {"n": 0}

        def fake_chat(model, msgs, tools=None, temperature=0.15, timeout=60, max_tokens=8192):
            calls["n"] += 1
            seen_msgs.append(list(msgs))
            if calls["n"] == 1:
                payload = {
                    "thought": "Look up git blueprint first",
                    "actions": [{"op": "build_blueprint", "topic": "git", "language": "python"}],
                }
            else:
                payload = {
                    "thought": "Blueprint retrieved",
                    "actions": [{"op": "done", "summary": "Reviewed Git blueprint."}],
                }
            return SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))

        with tempfile.TemporaryDirectory() as td:
            with (
                patch.object(pilot_coder.safety, "halted", return_value=False),
                patch.object(pilot_coder.providers, "all_models", return_value=[{"value": "api:test/gemini-3-flash-preview"}]),
                patch.object(pilot_coder.providers, "is_api_model", return_value=True),
                patch.object(pilot_coder.providers, "chat", side_effect=fake_chat),
            ):
                out = pilot_coder.run_coding_agent(
                    goal="Build my own Git version control tool in Python",
                    folder=td,
                    model="auto",
                    max_rounds=3,
                    open_preview=False,
                )

        self.assertIn("Reviewed Git blueprint", out)
        # Initial prompt should include auto-injected Git blueprint context
        self.assertIn("Build Your Own Git", seen_msgs[0][1]["content"])
        # Round 2 prompt should include the build_blueprint tool observation
        self.assertIn("build_blueprint:", seen_msgs[1][-1]["content"])
        self.assertIn("Build Your Own Git", seen_msgs[1][-1]["content"])


if __name__ == "__main__":
    unittest.main()
