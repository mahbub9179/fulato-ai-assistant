"""Unit tests for FULATO Bloom expert skills, safety guards, memory, and wiring."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image
from pypdf import PdfReader, PdfWriter

from assistant import config, gemini_live_pilot, pilot_coder, pilot_skills, providers, screen_pilot, workspace


class PilotSkillsTests(unittest.TestCase):
    def setUp(self):
        pilot_skills.memory.clear()
        own = tempfile.TemporaryDirectory()  # never the history of the person on this PC
        self.addCleanup(own.cleanup)
        p = mock.patch.object(config, "DATA", Path(own.name))
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        pilot_skills.memory.clear()

    def test_spreadsheet_create_and_read(self):
        with tempfile.TemporaryDirectory() as td:
            res = pilot_skills.create_spreadsheet_tool(
                title="Q4 Budget",
                headers=["Item", "Cost"],
                rows=[["Hosting", 20], ["Domain", 12], ["Total", "=SUM(B2:B3)"]],
                sheet_name="Budget",
                folder=td,
                open_file=False,
            )
            self.assertIn("Created Excel spreadsheet", res)
            xlsx = Path(td) / "Q4 Budget.xlsx"
            self.assertTrue(xlsx.is_file())
            txt = pilot_skills.read_document_tool(str(xlsx))
            self.assertIn("=== Sheet: Budget ===", txt)
            self.assertIn("Hosting", txt)
            self.assertIn("Domain", txt)

    def test_presentation_create_and_read(self):
        with tempfile.TemporaryDirectory() as td:
            res = pilot_skills.create_presentation_tool(
                title="Launch Deck",
                slides=[
                    {"title": "Overview", "bullets": ["Fast", "Private"], "notes": "Intro note"},
                    {"title": "Roadmap", "body": "Ship v2.0 next quarter"},
                ],
                theme="dark",
                folder=td,
                open_file=False,
            )
            self.assertIn("3 slides", res)
            pptx_path = Path(td) / "Launch Deck.pptx"
            self.assertTrue(pptx_path.is_file())
            txt = pilot_skills.read_document_tool(str(pptx_path))
            self.assertIn("Launch Deck", txt)
            self.assertIn("Overview", txt)
            self.assertIn("Fast", txt)
            self.assertIn("Roadmap", txt)

    def test_read_pdf_and_docx(self):
        with tempfile.TemporaryDirectory() as td:
            # DOCX via existing workspace exporter
            data, fname, _ = workspace.export("Notes", "<h1>Project Plan</h1><p>Milestone one ready.</p>", "docx")
            docx_p = Path(td) / fname
            docx_p.write_bytes(data)
            d_txt = pilot_skills.read_document_tool(str(docx_p))
            self.assertIn("Project Plan", d_txt)
            self.assertIn("Milestone one ready.", d_txt)

            # PDF via pypdf
            pdf_p = Path(td) / "sample.pdf"
            w = PdfWriter()
            w.add_blank_page(width=200, height=200)
            with open(pdf_p, "wb") as f:
                w.write(f)
            p_txt = pilot_skills.read_document_tool(str(pdf_p))
            self.assertIn("no extractable text", p_txt)

    def _new_file(self, told: str, folder: str) -> Path:
        return next(p for p in Path(folder).iterdir() if (str(p) in told or str(p.resolve()) in told) and p.name != "pic.png")

    def test_process_media_image_and_pdf_and_safety(self):
        with tempfile.TemporaryDirectory() as td:
            src_png = Path(td) / "pic.png"
            Image.new("RGB", (200, 100), color=(40, 120, 220)).save(src_png)

            # Resize preserving aspect ratio
            r_res = pilot_skills.process_media_tool("resize", str(src_png), params={"width": 100}, open_file=False)
            self.assertIn("Saved processed image", r_res)
            resized = self._new_file(r_res, td)
            self.assertTrue(resized.is_file())
            with Image.open(resized) as im_chk:
                self.assertEqual(im_chk.size, (100, 50))

            # Convert PNG -> WEBP
            c_res = pilot_skills.process_media_tool("convert", str(src_png), params={"format": "webp"}, open_file=False)
            self.assertIn("Saved processed image", c_res)
            self.assertTrue(self._new_file(c_res, td).suffix == ".webp")

            # Compress -> JPEG
            k_res = pilot_skills.process_media_tool("compress", str(src_png), params={"quality": 70}, open_file=False)
            self.assertIn("Saved processed image", k_res)
            self.assertTrue(self._new_file(k_res, td).is_file())

            # Merge & split PDFs
            p1, p2 = Path(td) / "a.pdf", Path(td) / "b.pdf"
            for pp in (p1, p2):
                w = PdfWriter()
                w.add_blank_page(width=200, height=200)
                with open(pp, "wb") as f:
                    w.write(f)
            m_res = pilot_skills.process_media_tool(
                "merge_pdf",
                f"{p1},{p2}",
                output_name="combined.pdf",
                open_file=False,
            )
            self.assertIn("Merged 2 PDFs", m_res)
            merged = Path(td) / "combined.pdf"
            self.assertEqual(len(PdfReader(str(merged)).pages), 2)

            s_res = pilot_skills.process_media_tool(
                "split_pdf",
                str(merged),
                output_name="page2.pdf",
                params={"start_page": 2, "end_page": 2},
                open_file=False,
            )
            self.assertIn("Split PDF pages 2-2", s_res)
            self.assertEqual(len(PdfReader(str(Path(td) / "page2.pdf")).pages), 1)

            # Protected Windows system directory blocked
            blocked = pilot_skills.process_media_tool("resize", r"C:\Windows\System32\fake.png", params={"width": 50}, open_file=False)
            self.assertTrue("not found" in blocked.lower() or "blocked" in blocked.lower())
            self.assertTrue(pilot_skills._is_protected_path(Path(r"C:\Windows\System32")))

    def test_web_research_ssrf_and_html_extraction(self):
        for bad in (
            "http://127.0.0.1:8765/api/status",
            "http://192.168.1.1/router",
            "http://localhost/admin",
            "file:///C:/Windows/win.ini",
        ):
            out = pilot_skills.web_research(url=bad)
            self.assertIn("Blocked unsafe or private URL", out, msg=bad)

        fake_resp = SimpleNamespace(
            ok=True,
            status_code=200,
            headers={"content-type": "text/html; charset=utf-8"},
            text="<html><head><title>Example</title><script>alert(1)</script></head><body><h1>Hello World</h1><p>Clean summary.</p><p>" + "More of it. " * 30 + "</p></body></html>",
        )
        with mock.patch.object(pilot_skills, "_is_safe_public_url", return_value=True), \
             mock.patch("assistant.bloom_web.get", return_value=fake_resp):
            out = pilot_skills.web_research(url="https://example.com/article")
        self.assertIn("Title: Example", out)
        self.assertIn("Hello World", out)
        self.assertIn("Clean summary.", out)
        self.assertNotIn("alert(1)", out)

    def test_pc_diagnostics_returns_core_metrics(self):
        out = pilot_skills.pc_diagnostics_tool()
        self.assertIn("CPU:", out)
        self.assertIn("RAM:", out)
        self.assertIn("Disk", out)

    def test_memory_and_followup_workspace_reuse(self):
        with tempfile.TemporaryDirectory() as td:
            pilot_skills.memory.note_project(td)
            pilot_skills.memory.note_file(str(Path(td) / "index.html"))
            pilot_skills.memory.note_action("Created landing page")
            snip = pilot_skills.memory.context_snippet()
            self.assertIn(td, snip)
            self.assertIn("index.html", snip)
            self.assertIn("Created landing page", snip)

            picked = pilot_coder._detect_workspace("add a dark mode toggle to the website you just made", "")
            self.assertEqual(picked, Path(td).resolve())

    def test_providers_chat_forwards_max_tokens(self):
        fake_p = {"id": "p1", "name": "Test", "kind": "openai", "base_url": "https://api.example.com/v1", "api_key": "k"}
        captured = {}

        def fake_post(url, headers=None, json=None, timeout=None):
            captured["json"] = json
            return SimpleNamespace(
                ok=True,
                json=lambda: {"choices": [{"message": {"content": "ok"}}]},
            )

        with mock.patch.object(providers, "_get", return_value=fake_p), \
             mock.patch.object(providers.requests, "post", side_effect=fake_post):
            providers.chat("api:p1/m", [{"role": "user", "content": "hi"}], [], max_tokens=8192)
            self.assertEqual(captured["json"]["max_tokens"], 8192)

            providers.chat("api:p1/m", [{"role": "user", "content": "hi"}], [])
            self.assertEqual(captured["json"]["max_tokens"], 2000)

    def test_parse_tool_command_and_live_tools_count(self):
        cmds = screen_pilot.parse_commands('tool web_research {"query": "latest AI news"}')
        self.assertEqual(len(cmds), 1)
        self.assertEqual(cmds[0].op, "tool")
        self.assertEqual(cmds[0].args["name"], "web_research")
        self.assertEqual(cmds[0].args["args"], {"query": "latest AI news"})

        # Read-only tool allowed even if Emergency Stop were checked
        gate, _ = screen_pilot.evaluate_safety(cmds[0], "drive")
        self.assertEqual(gate, "allow")

        decls = gemini_live_pilot.LIVE_TOOLS[0]["functionDeclarations"]
        names = [d["name"] for d in decls]
        self.assertEqual(len(names), len(set(names)), "duplicate tool names in LIVE_TOOLS")
        self.assertEqual(len(names), 60, f"expected 60 tools, got {len(names)}: {names}")
        self.assertIn("use_plugin", names)
        for expected in (
            "web_research", "clipboard", "list_windows", "snap_window", "read_document",
            "create_spreadsheet", "create_presentation", "process_media",
            "schedule_and_notes", "search_knowledge", "pc_diagnostics",
        ):
            self.assertIn(expected, names)

    def test_coder_delete_file_stays_inside_workspace(self):
        with tempfile.TemporaryDirectory() as outer:
            ws = Path(outer) / "proj"
            ws.mkdir()
            inside = ws / "temp.txt"
            inside.write_text("bye", encoding="utf-8")
            outside = Path(outer) / "keep.txt"
            outside.write_text("safe", encoding="utf-8")

            responses = [
                json.dumps({
                    "thought": "delete inside and attempt escape",
                    "actions": [
                        {"op": "delete_file", "path": "temp.txt"},
                        {"op": "delete_file", "path": "../keep.txt"},
                        {"op": "done", "summary": "Checked delete guard."},
                    ],
                })
            ]
            with mock.patch.object(pilot_coder, "pick_coding_models", return_value=["api:t/m"]), \
                 mock.patch.object(providers, "chat", return_value=SimpleNamespace(message=SimpleNamespace(content=responses[0]))):
                pilot_coder.run_coding_agent("cleanup test", folder=str(ws), open_preview=False, max_rounds=2)

            self.assertFalse(inside.exists())
            self.assertTrue(outside.exists())

    def test_multi_monitor_coordinate_mapping_supports_negative_left(self):
        # Monitor 2 on left of primary: left=-1920, top=0, 1920x1080
        fr = screen_pilot.ScreenFrame(
            width=1280, height=720, orig_width=1920, orig_height=1080,
            left=-1920, top=0, jpeg_b64="", frame_hash="abc", capture_ms=5,
            monitor_index=2, monitor_count=2,
        )
        cx, cy = screen_pilot._norm1000_to_screen_xy(500, 500, fr)
        self.assertLess(cx, 0)
        self.assertAlmostEqual(cx, -960, delta=2)
        self.assertAlmostEqual(cy, 540, delta=2)

        mons = screen_pilot.list_monitors()
        self.assertGreaterEqual(len(mons), 1)
        self.assertEqual(mons[0]["index"], 1)

    def test_system_instruction_concise_confirmation_and_smart_advisor(self):
        instr = gemini_live_pilot._build_system_instruction()
        low = instr.lower()
        self.assertNotIn("e.g. bengali:", low)
        self.assertIn("never ask repetitive follow-up questions", low)
        self.assertIn("better alternative", low)
        self.assertIn("mistake", low)
        self.assertIn("never end `done` with repetitive filler questions", screen_pilot._PILOT_SYSTEM_PROMPT.lower())
        self.assertIn("better alternative", screen_pilot._PILOT_SYSTEM_PROMPT.lower())


if __name__ == "__main__":
    unittest.main()
