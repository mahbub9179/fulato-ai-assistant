"""What the coding agent knows about a project before it changes anything, and how it checks what it changed.

`overview` reads a folder like an engineer who sees it for the first time: languages, how it is started and tested, which
files matter and how they hang together. `check` finds mistakes in one file without running it. `swap` changes a part of a
file only when it is clear which part is meant. `run` runs a command, can be stopped, and keeps the end of a long output,
because that is where the error stands."""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

SKIP = {".git", "node_modules", ".venv", "venv", "env", "__pycache__", "dist", "build", "target", ".next", ".idea", ".vs", "bin", "obj",
        "vendor", ".pytest_cache", ".mypy_cache", ".gradle", "coverage", ".cache"}
LANG = {".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
        ".tsx": "TypeScript", ".html": "HTML", ".css": "CSS", ".scss": "CSS", ".java": "Java", ".kt": "Kotlin", ".cs": "C#", ".cpp": "C++",
        ".cc": "C++", ".c": "C", ".h": "C", ".hpp": "C++", ".go": "Go", ".rs": "Rust", ".php": "PHP", ".rb": "Ruby", ".swift": "Swift",
        ".dart": "Dart", ".sql": "SQL", ".ps1": "PowerShell", ".sh": "Shell", ".bat": "Batch", ".lua": "Lua", ".r": "R", ".vue": "Vue",
        ".svelte": "Svelte"}
TEXT = set(LANG) | {".json", ".md", ".txt", ".toml", ".yml", ".yaml", ".ini", ".cfg", ".xml", ".csv", ".env", ".gradle", ".properties"}
_HIDDEN = re.compile(r"(?i)^(\.env(\..+)?|.*\.(pem|key|pfx|p12|keystore|jks)|id_(rsa|ed25519|ecdsa)|credentials(\.json)?|.*secrets?\.(json|ya?ml|txt|toml))$")
_NAMES = re.compile(
    r"^\s*(?:export\s+(?:default\s+)?)?(?:public\s+|private\s+|protected\s+|internal\s+|static\s+|async\s+|abstract\s+|pub(?:\(\w+\))?\s+|final\s+|override\s+)*"
    r"(class|interface|enum|struct|trait|type|function|func|fn|def|fun|object|const|let|var)\s+(?:\([^)]*\)\s*)?([A-Za-z_$][\w$]*)(.*)$")
_IMPORT = re.compile(r"""(?:from\s+|require\(\s*|import\s+|import\(\s*|src=|href=)["'](\.{0,2}/?[\w./-]+)["']""")


def secret_file(p: Path) -> bool:
    """Keys and passwords of a project are never shown to a model."""
    return bool(_HIDDEN.match(p.name)) and not p.name.lower().endswith((".example", ".sample", ".template"))


def files(root: Path, limit: int = 4000) -> list[Path]:
    out: list[Path] = []
    if (root / ".git").exists() and shutil.which("git"):  # git knows what belongs to the project
        r = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root, capture_output=True,
                           timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0:
            for n in r.stdout.decode("utf-8", "replace").split("\0"):
                if n and not SKIP & {x.lower() for x in n.split("/")[:-1]} and (root / n).is_file():
                    out.append(root / n)
            return out[:limit]
    for where, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP and not d.endswith(".egg-info"))
        for n in sorted(names):
            out.append(Path(where) / n)
            if len(out) >= limit:
                return out
    return out


def read(p: Path) -> str:
    raw = p.read_bytes()
    for enc in ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def write(p: Path, text: str) -> None:
    """Keeps the line ends and the mark at the beginning that the file had before."""
    old = p.read_bytes() if p.is_file() else b""
    text = text.replace("\r\n", "\n")
    if b"\r\n" in old:
        text = text.replace("\n", "\r\n")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((b"\xef\xbb\xbf" if old.startswith(b"\xef\xbb\xbf") and not text.startswith("\ufeff") else b"") + text.encode("utf-8"))


# ── understanding ───────────────────────────────────────────────────────────
def outline(p: Path, text: str | None = None) -> list[tuple[int, str]]:
    """(line, what is defined there)"""
    text = read(p) if text is None else text
    if p.suffix == ".py":
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            return []
        out: list[tuple[int, str]] = []

        def walk(body, into=""):
            for n in body:
                if isinstance(n, ast.ClassDef):
                    out.append((n.lineno, f"class {into}{n.name}"))
                    walk(n.body, f"{into}{n.name}.")
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append((n.lineno, f"{into}{n.name}({', '.join(a.arg for a in [*n.args.posonlyargs, *n.args.args, *n.args.kwonlyargs])})"))
        walk(tree.body)
        return out
    out = []
    if p.suffix in LANG and p.suffix not in (".html", ".css", ".scss", ".sql", ".bat"):
        for no, line in enumerate(text.splitlines(), 1):
            m = _NAMES.match(line)
            if m and (m.group(1) not in ("const", "let", "var") or (not line[:1].isspace() and re.search(r"=>|function|class", m.group(3)))):
                out.append((no, f"{m.group(1)} {m.group(2)}"))
    return out


def _uses(p: Path, text: str, root: Path, known: dict[str, Path]) -> set[str]:
    """Which files of the project this one needs."""
    found: set[str] = set()
    if p.suffix == ".py":
        try:
            nodes = list(ast.walk(ast.parse(text)))
        except (SyntaxError, ValueError):
            return found
        for n in nodes:
            names = []
            if isinstance(n, ast.Import):
                names = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                base = p.parent
                for _ in range(max(0, n.level - 1)):
                    base = base.parent
                pre = (str(base.relative_to(root)).replace("\\", ".").strip(".") + "." if n.level and base != root and base.is_relative_to(root) else "")
                mod = pre + (n.module or "")
                names = [mod.strip("."), *(f"{mod}.{a.name}".strip(".") for a in n.names)]
            for name in names:
                for cand in (name.replace(".", "/") + ".py", name.replace(".", "/") + "/__init__.py"):
                    if cand in known:
                        found.add(cand)
        return found
    for ref in _IMPORT.findall(text):
        if not ref.strip("./"):
            continue
        base = (p.parent / ref) if ref.startswith(".") or p.suffix == ".html" else root / ref.lstrip("/")
        for cand in (base, *(base.with_name(base.name + s) for s in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".css")), base / "index.ts", base / "index.tsx", base / "index.js"):
            try:
                rel = str(cand.resolve().relative_to(root)).replace("\\", "/")
            except ValueError:
                continue
            if rel in known:
                found.add(rel)
                break
    return found


def test_command(root: Path) -> str:
    """How the tests of this project are run, if it has any."""
    have = {p.name for p in root.iterdir()} if root.is_dir() else set()
    if "package.json" in have:
        try:
            scripts = json.loads(read(root / "package.json")).get("scripts") or {}
        except (ValueError, AttributeError):
            scripts = {}
        if "test" in scripts and "no test specified" not in str(scripts["test"]):
            return "npm test --silent"
    py = [p for p in files(root, 1500) if re.match(r"(?:test_.*|.*_test)\.py$", p.name)]
    if py:
        venv = next((v for v in (root / ".venv/Scripts/python.exe", root / "venv/Scripts/python.exe") if v.is_file()), None)
        exe = f'& "{venv}"' if venv else "python"
        if any(re.search(r"^\s*(import|from) pytest|^def test_", read(p), re.M) for p in py[:40]):
            return f"{exe} -m pytest -q"
        top = py[0].parent
        return f'{exe} -m unittest discover -s "{"." if top == root else top.relative_to(root)}" -t . -p "{"test_*.py" if py[0].name.startswith("test_") else "*_test.py"}"'
    for name, cmd in (("Cargo.toml", "cargo test"), ("go.mod", "go test ./..."), ("pom.xml", "mvn -q test"), ("pubspec.yaml", "flutter test")):
        if name in have:
            return cmd
    if any(n.endswith((".sln", ".csproj")) for n in have):
        return "dotnet test"
    return ""


def overview(root: Path, size: int = 7000) -> str:
    """The project on one page."""
    every = files(root)
    if not every:
        return "The folder is empty: a new project."
    known = {str(p.relative_to(root)).replace("\\", "/"): p for p in every}
    lang: Counter = Counter()
    info: dict[str, tuple[int, list]] = {}
    needs: dict[str, set[str]] = {}
    for rel, p in known.items():
        if p.suffix.lower() not in TEXT or secret_file(p) or p.stat().st_size > 1_500_000:
            continue
        text = read(p)
        n = text.count("\n") + 1
        if p.suffix.lower() in LANG:
            lang[LANG[p.suffix.lower()]] += n
            needs[rel] = _uses(p, text, root, known) - {rel}
        info[rel] = (n, outline(p, text))
    used = Counter(d for ds in needs.values() for d in ds)
    out = [f"{len(every)} files. " + ", ".join(f"{k} {v} lines" for k, v in lang.most_common(6))]
    if (root / "package.json").is_file():
        try:
            pk = json.loads(read(root / "package.json"))
            out.append("package.json: scripts " + "; ".join(f"{k} = {v}" for k, v in list((pk.get("scripts") or {}).items())[:12])
                       + ". Packages: " + ", ".join(list({**(pk.get("dependencies") or {}), **(pk.get("devDependencies") or {})})[:25]))
        except (ValueError, AttributeError):
            out.append("package.json cannot be read.")
    for n in ("pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod"):
        if (root / n).is_file():
            out.append(f"{n}: " + " | ".join(x.strip() for x in read(root / n).splitlines() if x.strip() and not x.startswith("#"))[:400])
    out.append(f"Tests: {test_command(root) or 'none found'}")
    starts = [r for r in known if re.search(r"(?i)(^|/)(main|app|index|server|manage|cli|__main__|program)\.(py|js|ts|tsx|jsx|html|go|rs|cs|java|kt)$", r)]
    if starts:
        out.append("Starts at: " + ", ".join(sorted(starts, key=lambda r: r.count("/"))[:6]))
    if used:
        out.append("Used most by other files: " + ", ".join(f"{k} ({v})" for k, v in used.most_common(8)))
    if (root / ".git").exists() and shutil.which("git"):
        _, git = run(root, "git status --short --branch | Select-Object -First 15; git log --oneline -5", 15)
        out.append("Git:\n" + git[:700])
    for n in ("README.md", "AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md"):
        if n in known:
            out.append(f"{n}: " + " ".join(read(known[n]).split())[:500])
    out.append("Files (lines; what they define; what they need):")
    order = sorted(info, key=lambda r: (-used[r], r.count("/"), r))
    text = "\n".join(out)
    left = 0
    for rel in order:
        n, names = info[rel]
        line = f"- {rel} ({n})" + (": " + ", ".join(f"{w} :{at}" for at, w in names[:14]) + (f", and {len(names) - 14} more" if len(names) > 14 else "") if names else "")
        if needs.get(rel):
            line += " | needs " + ", ".join(sorted(needs[rel])[:6])
        if len(text) + len(line) > size:
            left += 1
            continue
        text += "\n" + line[:700]
    other = [r for r in known if r not in info]
    if other:
        text += f"\nOther files: {', '.join(other[:20])}" + (f" and {len(other) - 20} more" if len(other) > 20 else "")
    return text + (f"\n({left} more files, use list_dir and grep_search)" if left else "")


# ── changing ────────────────────────────────────────────────────────────────
def _flat(s: str) -> str:
    return re.sub(r"[ \t]+", " ", s).strip()


def swap(text: str, old: str, new: str, every: bool = False) -> tuple[str | None, str]:
    """(new text, what was done) or (None, why not). Differences in spaces do not matter as long as the place is clear."""
    text, old, new = (s.replace("\r\n", "\n") for s in (text, old, new))
    if not old.strip():
        return None, "the text to replace is empty"
    n = text.count(old)
    if n == 1 or (n > 1 and every):
        return text.replace(old, new), f"{n} place{'s' if n > 1 else ''}"
    lines = text.split("\n")
    if n > 1:
        at = [text[:m.start()].count("\n") + 1 for m in re.finditer(re.escape(old), text)]
        return None, f"this text stands there {n} times, at lines {', '.join(map(str, at[:8]))}. Take more lines around it so it is clear which one, or \"all\": true"
    want = [_flat(x) for x in old.strip("\n").split("\n")]
    hits = [i for i in range(len(lines) - len(want) + 1) if [_flat(x) for x in lines[i:i + len(want)]] == want]
    if len(hits) == 1:
        i = hits[0]
        had, gave = (re.match(r"[ \t]*", next((x for x in ls if x.strip()), "")).group() for ls in (lines[i:i + len(want)], old.strip("\n").split("\n")))
        put = new.strip("\n").split("\n")
        if had != gave:  # the model lost the indent: every line moves by the same amount
            put = [had + x[len(gave):] if x.startswith(gave) and x.strip() else x for x in put]
        return "\n".join(lines[:i] + put + lines[i + len(want):]), f"line {i + 1}, spaces differed"
    first = max(want, key=len)
    near = [i for i, x in enumerate(lines) if first and (_flat(x) == first or first[:40] in _flat(x))][:2]
    if not near and first:
        import difflib
        like = difflib.get_close_matches(first, {_flat(x) for x in lines[:20_000]}, 1, 0.6)
        near = [i for i, x in enumerate(lines) if like and _flat(x) == like[0]][:2]
    show = "\n".join(f"{j + 1}: {lines[j]}" for i in near for j in range(max(0, i - 3), min(len(lines), i + 5)))
    return None, ("this text does not stand there" if not hits else f"it fits at {len(hits)} places") + (f". Near it stands:\n{show}" if show else ". Read the file first")


# ── checking ────────────────────────────────────────────────────────────────
def _html(p: Path, text: str) -> str:
    from html.parser import HTMLParser
    void = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
    loose = {"p", "li", "td", "th", "tr", "dt", "dd", "option", "tbody", "thead", "tfoot", "html", "body", "head"}
    bad: list[str] = []

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.open: list[tuple[str, int]] = []
            self.ids: set[str] = set()

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if (i := a.get("id")) and i in self.ids:
                bad.append(f"line {self.getpos()[0]}: the id \"{i}\" stands there twice")
            self.ids.add(a.get("id") or "")
            ref = a.get("src") or (a.get("href") if tag == "link" else "")
            if ref and not re.match(r"(?i)[a-z][a-z0-9+.-]*:|//|#|/|\{", ref) and not (p.parent / re.split(r"[?#]", ref)[0]).exists():
                bad.append(f"line {self.getpos()[0]}: {ref} does not exist")
            if tag not in void:
                self.open.append((tag, self.getpos()[0]))

        def handle_endtag(self, tag):
            if tag in void:
                return
            for i in range(len(self.open) - 1, -1, -1):
                if self.open[i][0] == tag:
                    bad.extend(f"line {n}: <{t}> is not closed" for t, n in self.open[i + 1:] if t not in loose)
                    del self.open[i:]
                    return
            bad.append(f"line {self.getpos()[0]}: </{tag}> closes nothing")
    h = P()
    h.feed(text)
    bad += [f"line {n}: <{t}> is not closed" for t, n in h.open if t not in loose]
    return "; ".join(bad[:6])


def check(p: Path) -> str:
    """What is wrong with this file, without running it. Empty when nothing was found."""
    kind = p.suffix.lower()
    try:
        text = read(p)
        if kind == ".py":
            try:
                compile(text, p.name, "exec", dont_inherit=True)
            except SyntaxError as e:
                return f"line {e.lineno}: {e.msg}"
        elif kind == ".json" and p.name not in ("tsconfig.json", "jsconfig.json"):
            json.loads(text)
        elif kind == ".toml":
            import tomllib
            tomllib.loads(text)
        elif kind in (".yml", ".yaml"):
            import yaml
            list(yaml.safe_load_all(text))
        elif kind in (".js", ".mjs", ".cjs") and (node := shutil.which("node")):
            body = text
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / ("x.mjs" if kind != ".cjs" and re.search(r"^\s*(import|export)\b", body, re.M) else "x.cjs")
                f.write_text(body, encoding="utf-8")
                r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode:
                at = re.search(r"x\.[mc]js:(\d+)", r.stderr)
                why = re.search(r"^\w*Error: .*$", r.stderr, re.M)
                return f"line {at.group(1) if at else '?'}: {why.group(0) if why else r.stderr[:200]}"
        elif kind in (".html", ".htm"):
            return _html(p, text)
        elif kind in (".css", ".scss"):
            bare = re.sub(r"/\*.*?\*/|\"[^\"\n]*\"|'[^'\n]*'", "", text, flags=re.S)
            if bare.count("{") != bare.count("}"):
                return f"{bare.count('{')} opening and {bare.count('}')} closing braces"
        elif kind == ".xml":
            import xml.etree.ElementTree as ET
            ET.fromstring(text)
    except (OSError, subprocess.SubprocessError, ImportError):
        return ""
    except Exception as e:  # noqa: BLE001 - every parser has its own kind of error, and all of them mean the file is wrong
        return " ".join(str(e).split())[:240]
    return ""


def loose_ends(root: Path) -> set[str]:
    """Names that are used but no longer exist, e.g. after a function was renamed in one file only."""
    import builtins
    import symtable
    every = {str(p.relative_to(root)).replace("\\", "/"): p for p in files(root, 1500)}
    texts = {r: read(p) for r, p in every.items() if p.suffix in (".py", ".js", ".ts", ".tsx", ".jsx", ".mjs") and p.stat().st_size < 1_000_000}
    out: set[str] = set()
    trees: dict[str, ast.Module] = {}
    for r, t in texts.items():
        if r.endswith(".py"):
            try:
                trees[r] = ast.parse(t)
            except (SyntaxError, ValueError):
                pass
    tops: dict[str, set[str] | None] = {}
    for r, tree in trees.items():
        try:
            table = symtable.symtable(texts[r], r, "exec")
        except (SyntaxError, ValueError):
            continue
        names = {x.get_name() for x in table.get_symbols() if x.is_assigned() or x.is_imported() or x.is_namespace()}
        open_ = any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(tree)) \
            or re.search(r"\bglobals\(\)|\b__getattr__\b|\bexec\(", texts[r])
        made = {g for n in ast.walk(tree) if isinstance(n, ast.Global) for g in n.names}
        tops[r] = None if open_ else names | made
        if open_:
            continue

        def inside(t, r=r, have=names | made):
            for x in t.get_symbols():
                if x.is_global() and x.is_referenced() and x.get_name() not in have and not hasattr(builtins, x.get_name()) \
                        and not re.match(r"__\w+__$", x.get_name()):
                    out.add(f"{r}: {x.get_name()} is used but not defined")
            for c in t.get_children():
                inside(c)
        inside(table)

    def module(name: str, r: str, level: int) -> str | None:
        parts = r.split("/")[:-level] if level else []
        for cand in ("/".join([*parts, *name.split(".")]).strip("/"), "/".join([*r.split("/")[:-1], *name.split(".")]).strip("/") if not level else ""):
            for full in (cand + ".py", (cand + "/__init__.py").lstrip("/")):
                if cand and full in trees:
                    return full
        return None
    for r, tree in trees.items():
        alias: dict[str, str] = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                src = module(n.module or "", r, n.level)
                for a in n.names:
                    sub = module(f"{n.module or ''}.{a.name}".strip("."), r, n.level)
                    if sub:
                        alias[a.asname or a.name] = sub
                    elif src and tops.get(src) is not None and a.name != "*" and a.name not in tops[src]:
                        out.add(f"{r} line {n.lineno}: {a.name} does not exist in {src}")
            elif isinstance(n, ast.Import):
                for a in n.names:
                    if (sub := module(a.name, r, 0)) and ("." not in a.name or a.asname):
                        alias[a.asname or a.name] = sub
        again = {x.id for x in ast.walk(tree) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)} | {a.arg for a in ast.walk(tree) if isinstance(a, ast.arg)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and isinstance(n.ctx, ast.Load) and (src := alias.get(n.value.id)) \
                    and n.value.id not in again and tops.get(src) is not None and n.attr not in tops[src] and not n.attr.startswith("__") \
                    and module(n.attr, src, 1) is None:
                out.add(f"{r} line {n.lineno}: {n.value.id}.{n.attr} does not exist in {src}")
    for r, t in texts.items():
        if r.endswith(".py"):
            continue
        for m in re.finditer(r"import\s+(?:\w+\s*,\s*)?\{([^}]*)\}\s*from\s*[\"'](\.[^\"']+)[\"']", t):
            base = os.path.normpath(os.path.join(os.path.dirname(r), m.group(2))).replace("\\", "/")
            src = next((c for c in (base, *(base + e for e in (".ts", ".tsx", ".js", ".jsx", ".mjs"))) if c in texts), None)
            if not src or re.search(r"export\s*\*|module\.exports", texts[src]):
                continue
            for name in (x.split(" as ")[0].replace("type ", "").strip() for x in m.group(1).split(",")):
                if name and not re.search(rf"export\s+(?:default\s+|async\s+|declare\s+|abstract\s+)*(?:function\*?|class|const|let|var|type|interface|enum)\s+{re.escape(name)}\b|export\s*(?:type\s*)?\{{[^}}]*\b{re.escape(name)}\b", texts[src]):
                    out.add(f"{r}: {name} is not exported by {src}")
    return out


def short(out: str, size: int = 6000) -> str:
    """The beginning and, above all, the end."""
    out = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", out).strip()
    return out if len(out) <= size else f"{out[:size // 4]}\n... ({len(out) - size} letters left out) ...\n{out[-size * 3 // 4:]}"


def run(root: Path, command: str, seconds: float = 120, stop: threading.Event | None = None) -> tuple[int | None, str]:
    """(exit code, output). None when it was stopped or took too long; its children end with it."""
    from . import sandbox
    line = "$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); $ProgressPreference = 'SilentlyContinue'\n" + command + \
           "\nif ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE } elseif (-not $?) { exit 1 }"
    with tempfile.TemporaryFile() as sink:
        p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", line], cwd=str(root), stdout=sink, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                             env={**os.environ, "PYTHONIOENCODING": "utf-8", "CI": "1", "NO_COLOR": "1",
                                  # a correction within the same second and of the same length would else run the old compiled file
                                  "PYTHONDONTWRITEBYTECODE": "1"})
        end, why = time.monotonic() + seconds, ""
        while p.poll() is None:
            if stop is not None and stop.is_set():
                why = "Stopped by the person."
            elif time.monotonic() > end:
                why = f"Still running after {seconds:.0f} seconds, so it was ended."
            if why:
                sandbox.kill(p)
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    pass
                break
            time.sleep(0.05)
        sink.seek(0)
        out = sink.read(4_000_000).decode("utf-8", "replace")
    return (None if why else p.returncode), short(f"{out}\n{why}" if why else out)
