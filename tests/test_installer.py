"""Checks for the zero-prerequisite 1-click Windows installer (bootstrap, shortcuts, Electron setup)."""
from __future__ import annotations

import ast
import py_compile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class InstallerTests(unittest.TestCase):
    def test_install_py_compiles_and_has_expected_config(self):
        src_path = ROOT / "setup" / "install.py"
        src = src_path.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as td:
            cfile = Path(td) / "install.pyc"
            py_compile.compile(str(src_path), cfile=str(cfile), doraise=True)
            self.assertTrue(cfile.is_file())
        tree = ast.parse(src, filename=str(src_path))
        fn_names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        self.assertTrue({"_find_tool", "create_shortcuts", "launch_app", "build_tasks", "plan", "run", "main"} <= fn_names)

        # Confirm cryptography is in pip-agent and new tasks/flags exist
        self.assertIn('"cryptography"', src)
        self.assertIn('Task("shortcuts"', src)
        self.assertIn('"--no-pause"', src)
        self.assertIn('"--no-launch"', src)

    def test_bootstrap_ps1_and_bat_cover_all_prerequisites(self):
        ps1 = (ROOT / "setup" / "bootstrap.ps1").read_text(encoding="utf-8")
        for pkg_id in ("astral-sh.uv", "Git.Git", "OpenJS.NodeJS.LTS", "Ollama.Ollama"):
            self.assertIn(pkg_id, ps1)
        self.assertIn("Refresh-SessionPath", ps1)
        self.assertIn("--silent", ps1)

        bat = (ROOT / "Install-Assistant.bat").read_text(encoding="utf-8")
        self.assertIn("setup\\bootstrap.ps1", bat)
        self.assertIn("--no-pause", bat)
        self.assertIn("uv venv .venv --python 3.11", bat)
        self.assertIn("setup\\install.py %*", bat)

    def test_electron_main_has_safe_bootstrap_installer(self):
        js = (ROOT / "app" / "electron" / "main.js").read_text(encoding="utf-8")
        self.assertIn("LOCALAPPDATA", js)
        self.assertIn("bootstrapInstall", js)
        self.assertIn("ALLOWED_DOWNLOAD_HOSTS", js)
        self.assertIn("parsed.protocol !== 'https:'", js)
        self.assertIn('"Install-Assistant.bat" --no-pause', js)


if __name__ == "__main__":
    unittest.main()
