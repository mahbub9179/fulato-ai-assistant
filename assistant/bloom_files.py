"""Working with many files: finding what stands in them, putting them in order, packing them.

Nothing is ever written over, nothing is deleted for good, and every move can be taken back."""
from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import time
import zipfile
from collections import Counter
from pathlib import Path

from . import bloom_code, bloom_data

SKIP = bloom_code.SKIP | {"$recycle.bin", "system volume information", "appdata"}
WORDS = (".pdf", ".docx", ".pptx", ".xlsx", ".xlsm", ".csv", ".tsv", ".txt", ".md", ".rst", ".log", ".json", ".html", ".htm", ".xml", ".yaml", ".yml", ".ini", ".srt", ".rtf")
KINDS = {"Pictures": ".jpg .jpeg .png .gif .webp .bmp .svg .heic .tif .tiff .ico .psd .ai .raw .cr2 .nef", "Videos": ".mp4 .mov .mkv .avi .webm .m4v .wmv .mts",
         "Music": ".mp3 .wav .flac .m4a .aac .ogg .wma .opus", "Documents": ".pdf .doc .docx .txt .md .rtf .odt .epub", "Tables": ".xls .xlsx .xlsm .csv .tsv .ods",
         "Slides": ".ppt .pptx .odp", "Archives": ".zip .rar .7z .tar .gz .iso", "Programs": ".exe .msi .apk .msix .bat .ps1",
         "Code": ".py .js .ts .tsx .html .css .json .java .c .cpp .rs .go .php .sql .ipynb", "Fonts": ".ttf .otf .woff .woff2"}


def size(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" or n >= 100 else f"{n:.1f} {unit}"
        n /= 1024
    return ""


def walk(root: Path, limit: int = 60_000, seconds: float = 20):
    """All files below a folder, without those of programs, and without following links."""
    n, end = 0, time.monotonic() + seconds
    for where, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP and not d.startswith(".") and not os.path.islink(os.path.join(where, d))
                   and not (hasattr(os.path, "isjunction") and os.path.isjunction(os.path.join(where, d)))]
        for f in names:
            n += 1
            if n > limit or time.monotonic() > end:
                return
            yield Path(where) / f


# ── what stands in files ────────────────────────────────────────────────────
def passages(p: Path) -> list[tuple[str, str]]:
    """(place, text) of a file: page, slide, sheet or lines."""
    kind = p.suffix.lower()
    if kind == ".pdf":
        from pypdf import PdfReader
        return [(f"page {n}", t) for n, page in enumerate(PdfReader(str(p)).pages[:1500], 1) if (t := (page.extract_text() or "").strip())]
    if kind == ".pptx":
        from pptx import Presentation
        out = []
        for n, s in enumerate(Presentation(str(p)).slides, 1):
            t = [x.text_frame.text for x in s.shapes if x.has_text_frame]
            t += [" | ".join(c.text for c in r.cells) for x in s.shapes if getattr(x, "has_table", False) and x.has_table for r in x.table.rows]
            if s.has_notes_slide and s.notes_slide.notes_text_frame:
                t.append("Notes: " + s.notes_slide.notes_text_frame.text)
            out.append((f"slide {n}", "\n".join(x for x in t if x.strip())))
        return [x for x in out if x[1]]
    if kind in (".xlsx", ".xlsm", ".csv", ".tsv"):
        out = []
        for t in bloom_data.load(p):
            head = " | ".join(t.columns)
            out += [(f"{t.source}, rows {n + 1} to {min(n + 25, len(t.rows))}", head + "\n" + "\n".join(" | ".join(bloom_data.say(c) for c in r) for r in t.rows[n:n + 25]))
                    for n in range(0, min(len(t.rows), 50_000), 25)]
        return out
    if kind == ".docx":
        from xml.etree import ElementTree as ET
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(p) as z:
            root = ET.fromstring(z.read("word/document.xml"))
        lines = ["".join(t.text or "" for t in para.iter(w + "t")) for para in root.iter(w + "p")]
    else:
        text = bloom_data._decode(p.read_bytes()[:30_000_000])
        if kind in (".html", ".htm"):
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(text, "lxml")
            for x in soup(["script", "style", "noscript"]):
                x.decompose()
            text = soup.get_text("\n")
        elif kind == ".rtf":
            text = re.sub(r"\\'[0-9a-f]{2}|\\[a-z]+-?\d* ?|[{}]", "", text)
        lines = text.splitlines()
    out, at, part = [], 1, []
    for n, line in enumerate([*lines, None], 1):
        if line is None or sum(map(len, part)) > 1100 and (not line.strip() or sum(map(len, part)) > 2200):
            if "".join(part).strip():
                out.append((f"{'paragraphs' if kind == '.docx' else 'lines'} {at} to {n - 1}", "\n".join(x for x in part if x.strip())))
            part, at = [], n
        if line is not None:
            part.append(line)
    return out


def _tokens(s: str) -> list[str]:
    out = []
    for w in re.findall(r"[^\W_]+(?:[\u0300-\u036f\u0900-\u0dff\u0e00-\u0eff]+[^\W_]*)*", s.casefold()):
        if re.match(r"[\u3040-\u30ff\u3400-\u9fff\u0e00-\u0e7f]", w):  # no spaces between words there
            out += [w[i:i + 2] for i in range(max(1, len(w) - 1))]
        else:
            out.append(w)
    return out


_COMMON = set("the a an of in on at to for and or is are was were be by with from that this it what which who when where how much many do does did my me i".split())


def look_in(files: list[Path], question: str, top: int = 6, check=lambda: None) -> tuple[list[tuple[float, Path, str, str]], list[str]]:
    """The passages that fit a question best, and the files that could not be read."""
    want = [w for w in dict.fromkeys(_tokens(question)) if w not in _COMMON] or _tokens(question)
    stems = [w if len(w) < 6 else w[:max(5, len(w) - 2)] for w in want]
    got, unread, seen = [], [], Counter()
    for p in files:
        check()
        if bloom_code.secret_file(p):
            unread.append(f"{p.name}: holds keys or passwords, not opened")
            continue
        try:
            for place, text in passages(p):
                words = _tokens(text)
                count = [sum(1 for w in words if w.startswith(s)) if len(s) > 2 else words.count(s) for s in stems]
                seen.update(i for i, c in enumerate(count) if c)
                got.append((count, len(words), p, place, text))
        except Exception as e:  # noqa: BLE001 - one broken file must not end the search
            unread.append(f"{p.name}: {str(e)[:80] or type(e).__name__}")
    mean = sum(g[1] for g in got) / len(got) if got else 1
    phrase = " ".join(question.casefold().split()).strip("?.! ")
    out = []
    for count, n, p, place, text in got:
        s = sum(math.log(1 + (len(got) - seen[i] + 0.5) / (seen[i] + 0.5)) * c * 2.2 / (c + 1.2 * (0.25 + 0.75 * n / mean)) for i, c in enumerate(count) if c)
        if not s:
            continue
        s *= 0.5 + 0.5 * sum(1 for c in count if c) / len(count)
        if len(want) > 1 and phrase in " ".join(text.casefold().split()):
            s *= 2
        out.append((s + 0.3 * sum(1 for t in stems if t in p.stem.casefold()), p, place, text))
    return sorted(out, key=lambda x: -x[0])[:top], unread


def cut_around(text: str, question: str, n: int = 900) -> str:
    """The part of a passage where the words of the question stand."""
    if len(text) <= n:
        return text
    low, words = text.casefold(), [w for w in _tokens(question) if w not in _COMMON]
    spots = [m for w in words if (m := low.find(w[:max(4, len(w) - 2)])) >= 0]
    at = max(0, min(spots, key=lambda s: -sum(1 for o in spots if s <= o < s + n)) - 120) if spots else 0
    return ("… " if at else "") + text[at:at + n] + (" …" if at + n < len(text) else "")


def readable(where: list[Path], limit: int = 400) -> list[Path]:
    """The files with text among files and folders, newest first."""
    out = []
    for w in where:
        out += [w] if w.is_file() else [p for p in walk(w) if p.suffix.lower() in WORDS and p.stat().st_size < 80_000_000] if w.is_dir() else []
    return sorted(dict.fromkeys(out), key=lambda p: -p.stat().st_mtime)[:limit]


# ── finding files ───────────────────────────────────────────────────────────
def find(root: Path, words: str = "", sort: str = "") -> list[Path]:
    """By parts of the name in any order, by ending, by kind ("videos"). `sort`: new or large."""
    terms = [t for t in re.split(r"[\s,]+", words.casefold()) if t]
    kind = next((set(v.split()) for k, v in KINDS.items() for t in terms if t.rstrip("s") == k.lower().rstrip("s")), None)
    if kind:
        terms = [t for t in terms if t.rstrip("s") not in {k.lower().rstrip("s") for k in KINDS}]
    hits = []
    for p in walk(root):
        name = p.name.casefold()
        if kind and p.suffix.lower() not in kind or not all(t.lstrip("*") in name for t in terms):
            continue
        hits.append(p)

    def stat(p, what):
        try:
            return getattr(p.stat(), what)
        except OSError:
            return 0
    if sort == "large":
        return sorted(hits, key=lambda p: -stat(p, "st_size"))
    if sort == "new" or not terms:
        return sorted(hits, key=lambda p: -stat(p, "st_mtime"))
    return sorted(hits, key=lambda p: (not p.stem.casefold().startswith(terms[0]), len(p.parts), -stat(p, "st_mtime")))


def duplicates(root: Path, check=lambda: None) -> list[list[Path]]:
    """Files with exactly the same content, the ones that waste most first. The oldest of each group comes first."""
    by: dict = {}
    for p in walk(root):
        try:
            if s := p.stat().st_size:
                by.setdefault(s, []).append(p)
        except OSError:
            continue

    def mark(p: Path, whole: bool) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while part := f.read(1 << 20 if whole else 1 << 16):
                h.update(part)
                check()
                if not whole:
                    break
        return h.hexdigest()
    out = []
    for s, ps in by.items():
        if len(ps) < 2:
            continue
        for whole in (False, True):
            groups: dict[str, list[Path]] = {}
            for p in ps:
                try:
                    groups.setdefault(mark(p, whole), []).append(p)
                except OSError:
                    continue
            ps = [p for g in groups.values() if len(g) > 1 for p in g]
            if s <= 1 << 16:
                break
        out += [(s * (len(g) - 1), sorted(g, key=lambda p: (p.stat().st_mtime, len(str(p))))) for g in groups.values() if len(g) > 1]
    return [g for _, g in sorted(out, key=lambda x: -x[0])]


# ── putting in order ────────────────────────────────────────────────────────
def order_plan(root: Path, by: str = "kind") -> list[tuple[Path, Path]]:
    """Which loose files of a folder would go where. Folders, shortcuts and hidden files stay."""
    ends = {e: k for k, v in KINDS.items() for e in v.split()}
    out, taken = [], set()
    for p in sorted(root.iterdir()):
        if not p.is_file() or p.name.startswith((".", "~$")) or p.suffix.lower() in (".lnk", ".url", ".ini", ".tmp", ".crdownload", ".part") or bloom_code.secret_file(p):
            continue
        t = time.localtime(p.stat().st_mtime)
        to = {"month": time.strftime("%Y-%m", t), "year": time.strftime("%Y", t)}.get(by) or ends.get(p.suffix.lower(), "Other")
        dst, n = root / to / p.name, 2
        while dst.exists() or str(dst).lower() in taken:
            dst = root / to / f"{p.stem} ({n}){p.suffix}"
            n += 1
        taken.add(str(dst).lower())
        out.append((p, dst))
    return out


def pack(what: list[Path], to: Path) -> Path:
    to = bloom_data.free(to if to.suffix.lower() == ".zip" else to.with_name(to.name + ".zip"))
    to.parent.mkdir(parents=True, exist_ok=True)
    part = to.with_name(to.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            for w in what:
                if w.is_file():
                    z.write(w, w.name)
                else:
                    for where, _, names in os.walk(w):
                        for f in names:
                            q = Path(where) / f
                            if q != part:
                                z.write(q, q.relative_to(w.parent))
        os.replace(part, to)
    finally:
        part.unlink(missing_ok=True)
    return to


def unpack(p: Path, to: Path | None = None) -> tuple[Path, int]:
    """Into a folder of its own. Names that point outside of it, and packs that explode, are refused."""
    to = bloom_data.free(to or p.with_suffix(""))
    with zipfile.ZipFile(p) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        whole = sum(i.file_size for i in infos)
        if any(i.flag_bits & 1 for i in infos):
            raise ValueError("The archive has a password. The person has to open it.")
        if whole > 20_000_000_000 or len(infos) > 100_000 or whole > 200 * max(1, p.stat().st_size) + 50_000_000:
            raise ValueError("The content is suspiciously large, so it was not unpacked.")
        if whole > shutil.disk_usage(p.parent).free * 0.9:
            raise ValueError("There is not enough space on the disk.")
        for i in infos:
            if not (to / i.filename).resolve().is_relative_to(to.resolve()):
                raise ValueError(f"The archive wants to write outside of its folder ({i.filename[:60]}), so it was not unpacked.")
        z.extractall(to)
    return to, len(infos)


def info(p: Path) -> str:
    st = p.stat()
    when = time.strftime("%d %b %Y %H:%M", time.localtime(st.st_mtime))
    if p.is_dir():
        n = whole = 0
        kinds: Counter = Counter()
        for f in walk(p, seconds=8):
            try:
                s = f.stat().st_size
            except OSError:
                continue
            n, whole = n + 1, whole + s
            kinds[f.suffix.lower() or "no ending"] += s
        return f"{p}: folder, {n} files, {size(whole)}, changed {when}. Most space: {', '.join(f'{k} {size(v)}' for k, v in kinds.most_common(5))}"
    return f"{p}: {size(st.st_size)}, changed {when}"
