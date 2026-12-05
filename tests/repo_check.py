"""GitHub readiness check: what would be committed (respecting .gitignore), its size, big files, and secrets.

    .venv\\Scripts\\python tests\\repo_check.py
Exit code 1 if a likely secret or a file over 20 MB would be committed.
"""
import fnmatch
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rules = [l.strip() for l in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
         if l.strip() and not l.startswith("#")]


def ignored(rel: str, is_dir: bool) -> bool:
    for r in rules:
        pat = r.rstrip("/")
        if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(Path(rel).name, pat) or rel.startswith(pat + "/"):
            return True
    return False


SECRETS = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("Telegram bot token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
    ("Slack token", re.compile(r"\bxox[abp]-[A-Za-z0-9-]{10,}")),
    ("hard-coded password", re.compile(r"(?i)\bpassword\s*[:=]\s*[\"'][^\"'\s]{6,}[\"']")),
]
TEXT = {".py", ".ts", ".tsx", ".js", ".json", ".md", ".yml", ".yaml", ".txt", ".bat", ".ps1", ".html", ".css",
        ".java", ".xml", ".gradle", ".properties", ".toml", ".cfg", ".ini", ".env"}

files, total, big, hits = [], 0, [], []
for d, ds, fs in os.walk(ROOT):
    rd = Path(d).relative_to(ROOT).as_posix()
    rd = "" if rd == "." else rd + "/"
    ds[:] = [x for x in ds if x != ".git" and not ignored(rd + x, True)]
    for f in fs:
        rel = rd + f
        if ignored(rel, False):
            continue
        p = ROOT / rel
        size = p.stat().st_size
        files.append(rel)
        total += size
        if size > 20 * 1024 * 1024:
            big.append((rel, size))
        if p.suffix.lower() in TEXT and size < 2 * 1024 * 1024:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for name, rx in SECRETS:
                for m in rx.finditer(txt):
                    line = txt.count("\n", 0, m.start()) + 1
                    hits.append((rel, line, name))

print(f"{len(files)} files, {total / 1e6:.1f} MB would be committed")
for rel, size in big:
    print(f"BIG FILE  {rel}  {size / 1e6:.0f} MB")
for rel, line, name in hits:
    print(f"SECRET?   {rel}:{line}  {name}")
if not big and not hits:
    print("OK: no big files, no secrets found")
sys.exit(1 if big or hits else 0)
