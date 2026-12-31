"""Search across all of an account's own documents (RAG): files in the Documents workspace and saved
Writing / Research documents.

Each account has its own index in data/workspace/<uid>/index/; nobody's search can see another account's files.
Text is cut into overlapping pieces, each with its file and page, and found two ways at once: by meaning
(the local qwen3-embedding model, through Ollama) and by exact words (BM25), so names, numbers and Bangla words
are found even when the meaning search misses them. Without the embedding model it falls back to words only.
The index follows the files by itself: new and changed files are added and removed files dropped before each search.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import threading
import time
from collections import Counter
from pathlib import Path

from . import workspace as ws

log = logging.getLogger(__name__)
EMBED_MODEL = "qwen3-embedding:0.6b"
CHUNK, OVERLAP, MAX_CHUNKS = 900, 150, 6000
MAX_FOLDER_FILES = 250
MAX_FILE_BYTES = 10 * 1024 * 1024
_EXCLUDED_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target", "appdata",
}
_ALLOWED_EXTS = {
    ".txt", ".md", ".csv", ".json", ".py", ".ts", ".tsx", ".js", ".jsx", ".html", ".css",
    ".java", ".rs", ".go", ".sql", ".yaml", ".yml", ".pdf", ".docx",
}
_SECRET_NAME_RE = re.compile(
    r"(?:^\.env(?:\.|$))|(?:\.(?:pem|key|p12|pfx|jks)$)|(?:^id_(?:rsa|ed25519|ecdsa|dsa))|"
    r"(?:^keys\.json$)|(?:^credentials.*\.json$)|(?:secret.*\.json$)|(?:token.*\.json$)",
    re.I,
)
_SYSTEM_ROOTS = ("c:\\windows", "c:\\program files", "c:\\program files (x86)", "c:\\programdata", "/etc", "/proc", "/sys")
_locks: dict[str, threading.Lock] = {}
_cache: dict[str, dict] = {}


def _lock(uid: str) -> threading.Lock:
    return _locks.setdefault(uid, threading.Lock())


def _dir(uid: str) -> Path:
    p = ws._home(uid) / "index"
    p.mkdir(exist_ok=True)
    return p


def _tokens(text: str) -> list[str]:
    """Words for BM25: Latin words lower-cased, Bangla words as they are, numbers kept."""
    return [t for t in re.findall(r"[\wঀ-৿]+", (text or "").lower()) if len(t) > 1 or t.isdigit()]


def chunks(text: str) -> list[str]:
    text = re.sub(r"[ \t]+", " ", text or "").strip()
    if len(text) <= CHUNK:
        return [text] if text else []
    out, i = [], 0
    while i < len(text):
        end = min(len(text), i + CHUNK)
        if end < len(text):  # end at a sentence or line break when there is one near
            cut = max(text.rfind(c, i + CHUNK // 2, end) for c in ("\n", "। ", ". ", "? ", "! "))
            end = cut + 1 if cut > 0 else end
        out.append(text[i:end].strip())
        if end >= len(text):
            break
        i = max(end - OVERLAP, i + 1)
    return [c for c in out if c]


def _folders_file(uid: str) -> Path:
    return _dir(uid) / "folders.json"


def _is_excluded_path(path: Path, root: Path | None = None) -> bool:
    name = path.name.lower()
    check_parts = path.relative_to(root).parts[:-1] if (root and path.is_relative_to(root)) else path.parts[:-1]
    if any(part.lower() in _EXCLUDED_DIRS for part in check_parts):
        return True
    if _SECRET_NAME_RE.search(name):
        return True
    if path.suffix.lower() not in _ALLOWED_EXTS:
        return True
    return False


def _is_blocked_root(target: Path) -> bool:
    resolved = str(target.resolve()).lower().rstrip("\\/")
    for root in _SYSTEM_ROOTS:
        r = root.rstrip("\\/")
        if resolved == r or resolved.startswith(r + os.sep.lower()):
            return True
    try:
        from .config import DATA
        data_root = str(DATA.resolve()).lower().rstrip("\\/")
        if resolved == data_root or resolved.startswith(data_root + os.sep.lower()):
            return True
    except Exception:
        pass
    return False


def list_folders(uid: str) -> list[str]:
    try:
        raw = json.loads(_folders_file(uid).read_text(encoding="utf-8"))
        return [str(p) for p in raw if isinstance(p, str) and p.strip()] if isinstance(raw, list) else []
    except Exception:
        return []


def add_folder(uid: str, folder: str) -> list[str]:
    raw = str(folder or "").strip().strip('"').strip("'")
    if not raw:
        raise ValueError("Enter a folder path to index.")
    p = Path(raw).expanduser().resolve()
    if not p.exists() or not p.is_dir():
        raise ValueError("That folder does not exist.")
    if _is_blocked_root(p):
        raise ValueError("For safety, system folders and FULATO's data folder cannot be indexed.")
    folders = list_folders(uid)
    norm = str(p)
    if any(Path(existing).resolve() == p for existing in folders):
        return folders
    folders.append(norm)
    _folders_file(uid).write_text(json.dumps(folders, ensure_ascii=False, indent=1), encoding="utf-8")
    return folders


def remove_folder(uid: str, folder: str) -> list[str]:
    raw = str(folder or "").strip().strip('"').strip("'")
    try:
        target_res = str(Path(raw).expanduser().resolve()).lower()
    except Exception:
        target_res = raw.lower()
    folders = list_folders(uid)
    kept = []
    for f in folders:
        try:
            f_res = str(Path(f).expanduser().resolve()).lower()
        except Exception:
            f_res = f.lower()
        if f.lower() != raw.lower() and f_res != target_res:
            kept.append(f)
    _folders_file(uid).write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
    return kept


def stats(uid: str) -> dict:
    with _lock(uid):
        idx = _load(uid)
        return {
            "files": len(idx.get("sources", {})),
            "pieces": len(idx.get("chunks", [])),
            "folders": len(list_folders(uid)),
            "meaning": _meaning(idx),
        }


def _read_local_pages(path: Path) -> list[str]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return [(page.extract_text() or "") for page in reader.pages[:120]]
    if ext == ".docx":
        import docx
        d = docx.Document(str(path))
        return ["\n".join(p.text for p in d.paragraphs)]
    return [path.read_text(encoding="utf-8", errors="ignore")]


def _sources(uid: str) -> dict[str, dict]:
    """Everything this account can search: {key: {"kind", "id", "name", "stamp"}}."""
    out = {}
    for m in ws.list_files(uid, "doc"):
        if not m.get("error"):
            out["f:" + m["id"]] = {"kind": "file", "id": m["id"], "name": m["name"], "stamp": f"{m.get('size')}:{m.get('added')}"}
    for kind in ws.KINDS:
        for d in ws.list_docs(uid, kind):
            out["d:" + d["id"]] = {"kind": kind, "id": d["id"], "name": d.get("title") or "Untitled",
                                   "stamp": str(d.get("updated"))}
    for folder in list_folders(uid):
        root = Path(folder)
        if not root.exists() or not root.is_dir():
            continue
        count = 0
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in sorted(dirnames) if d.lower() not in _EXCLUDED_DIRS]
            for fn in sorted(filenames):
                if count >= MAX_FOLDER_FILES:
                    break
                fp = Path(dirpath) / fn
                if _is_excluded_path(fp, root):
                    continue
                try:
                    st = fp.stat()
                except OSError:
                    continue
                if st.st_size == 0 or st.st_size > MAX_FILE_BYTES:
                    continue
                key = "l:" + hashlib.sha1(str(fp.resolve()).encode("utf-8")).hexdigest()[:16]
                rel = str(fp.relative_to(root)) if fp.is_relative_to(root) else fp.name
                out[key] = {
                    "kind": "local",
                    "id": key,
                    "path": str(fp.resolve()),
                    "name": f"{root.name}/{rel.replace(os.sep, '/')}",
                    "stamp": f"{st.st_size}:{int(st.st_mtime)}",
                }
                count += 1
            if count >= MAX_FOLDER_FILES:
                break
    return out


def _pages(uid: str, src: dict) -> list[str]:
    if src["kind"] == "file":
        return ws.doc_text(uid, src["id"], 10 ** 7)[1]
    if src["kind"] == "local":
        return _read_local_pages(Path(src["path"]))
    d = ws.get_doc(uid, src["id"])
    body = d.get("html") or d.get("text") or d.get("content") or ""
    return [ws.html_to_text(body) if "<" in body else body]


def embed(texts: list[str]) -> list[list[float]] | None:
    """Vectors from the local embedding model, or None when it is not there (then words-only search is used)."""
    if not texts:
        return []
    out = []
    try:
        for i in range(0, len(texts), 32):
            r = ws._ollama("/api/embed", {"model": EMBED_MODEL, "input": texts[i:i + 32], "keep_alive": "10m"}, timeout=180)
            out += r["embeddings"]
        return out
    except Exception as e:
        log.info("embedding unavailable: %s", e)
        return None


def _load(uid: str) -> dict:
    if uid in _cache:
        return _cache[uid]
    try:
        idx = json.loads((_dir(uid) / "index.json").read_text(encoding="utf-8"))
    except Exception:
        idx = {"sources": {}, "chunks": []}
    _cache[uid] = idx
    return idx


def _save(uid: str, idx: dict) -> None:
    tmp = _dir(uid) / "index.json.tmp"
    tmp.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_dir(uid) / "index.json")


def rebuild(uid: str) -> dict:
    """Read every file again from the start, for example after the memory model was missing the first time."""
    with _lock(uid):
        _cache[uid] = {"sources": {}, "chunks": []}
        _save(uid, _cache[uid])
    return sync(uid)


def sync(uid: str) -> dict:
    """Bring the index up to date with the account's files. Returns counts."""
    with _lock(uid):
        idx = _load(uid)
        now = _sources(uid)
        old = idx["sources"]
        gone = [k for k in old if k not in now or old[k]["stamp"] != now[k]["stamp"]]
        new = [k for k in now if k not in old or old[k]["stamp"] != now[k]["stamp"]]
        if not gone and not new:
            return {"files": len(now), "pieces": len(idx["chunks"]), "added": 0, "removed": 0, "meaning": _meaning(idx)}
        idx["chunks"] = [c for c in idx["chunks"] if c["src"] not in set(gone)]
        for k in gone:
            old.pop(k, None)
        added = []
        for k in new:
            try:
                pages = _pages(uid, now[k])
            except Exception as e:
                log.info("cannot index %s: %s", now[k]["name"], e)
                continue
            for p, text in enumerate(pages, 1):
                for c in chunks(text):
                    added.append({"src": k, "name": now[k]["name"], "page": p if len(pages) > 1 else 0, "text": c})
            old[k] = now[k]
        if added:
            vecs = embed([f"{c['name']}: {c['text']}" for c in added])
            for c, v in zip(added, vecs or []):
                c["vec"] = [round(x, 5) for x in v]
        idx["chunks"] = (idx["chunks"] + added)[-MAX_CHUNKS:]
        _save(uid, idx)
        return {"files": len(now), "pieces": len(idx["chunks"]), "added": len(added), "removed": len(gone), "meaning": _meaning(idx)}


def _meaning(idx: dict) -> bool:
    """True when every piece can also be found by its meaning, not only by its words."""
    return all("vec" in c for c in idx["chunks"])


def search(uid: str, query: str, k: int = 6) -> list[dict]:
    """The best pieces for a question: [{"name", "page", "text", "score", "src"}], best first."""
    if not query.strip():
        return []
    sync(uid)
    idx = _load(uid)
    docs = idx["chunks"]
    if not docs:
        return []
    # words: BM25
    q = _tokens(query)
    toks = [_tokens(c["name"] + " " + c["text"]) for c in docs]
    n, avg = len(docs), (sum(map(len, toks)) / len(docs)) or 1
    df = Counter(t for ts in toks for t in set(ts))
    bm = []
    for ts in toks:
        tf = Counter(ts)
        s = 0.0
        for t in q:
            if tf[t]:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(ts) / avg))
        bm.append(s)
    top = max(bm) or 1
    # meaning: cosine similarity
    qv = embed([query]) if any("vec" in c for c in docs) else None
    cos = [0.0] * n
    if qv:
        import numpy as np
        qa = np.array(qv[0], dtype=np.float32)
        qa /= np.linalg.norm(qa) or 1
        for i, c in enumerate(docs):
            if "vec" in c:
                v = np.array(c["vec"], dtype=np.float32)
                cos[i] = float(v @ qa / (np.linalg.norm(v) or 1))
    scored = []
    for i, c in enumerate(docs):
        s = 0.65 * cos[i] + 0.35 * (bm[i] / top) if qv else bm[i] / top
        if s > (0.3 if qv else 0.05):
            scored.append((s, i))
    scored.sort(reverse=True)
    out, seen = [], set()
    for s, i in scored:
        c = docs[i]
        key = (c["src"], c["text"][:80])
        if key in seen:
            continue
        seen.add(key)
        out.append({"name": c["name"], "page": c["page"], "text": c["text"], "score": round(s, 3), "src": c["src"]})
        if len(out) >= k:
            break
    return out


def cite(h: dict) -> str:
    return h["name"] + (f", p.{h['page']}" if h.get("page") else "")


def ask(asst, uid: str, question: str, model: str = "auto", online: bool = True) -> dict:
    """Answer from the account's own documents only, with numbered sources."""
    if len(question.strip()) < 3:
        raise ValueError("Ask a question about your files.")
    t = time.time()
    hits = search(uid, question, 8)
    if not hits:
        return {"answer": "I could not find anything about that in your files.", "sources": [], "model": "",
                "ms": int((time.time() - t) * 1000)}
    src = "\n\n".join(f"[{i}] {cite(h)}\n{h['text']}" for i, h in enumerate(hits, 1))
    r = ws.assist(asst, "docs", "Answer the question using ONLY the numbered excerpts from the user's files. Cite "
                  "them like [1], [2] after each fact. If the excerpts do not answer it, say that the files do not "
                  "say. Question: " + question.strip(), context="EXCERPTS FROM THE USER'S FILES:\n" + src,
                  model=model, online=online)
    return {"answer": r["text"], "sources": [{"n": i, "name": h["name"], "page": h["page"], "src": h["src"],
                                              "text": h["text"][:400]} for i, h in enumerate(hits, 1)],
            "model": r["model"], "ms": int((time.time() - t) * 1000)}


# ── chat / Autopilot tool ─────────────────────────────────────────────────────
def search_my_documents(query: str) -> str:
    """Search the user's own saved files and documents (PDFs, Word, Excel, PowerPoint, notes and reports in the
    workspaces) for a question or keywords. Use it when the user asks about their files, documents, reports,
    "my PDF", or anything they uploaded or wrote before. Returns the best matching excerpts with file and page.

    Args:
        query: The question or keywords to look for.
    """
    from .office import _owner_uid
    from .tools import who
    uid = who().get("uid") or _owner_uid()
    try:
        hits = search(uid, query, 6)
    except Exception as e:
        return f"SEARCH FAILED ({e})."
    if not hits:
        return "NO RESULTS in the user's files. Tell the user their files do not mention it; do not make anything up."
    return "Excerpts from the user's own files (cite the file and page):\n" + "\n\n".join(
        f"[{cite(h)}]\n{h['text'][:900]}" for h in hits)
