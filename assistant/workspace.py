"""The six work environments (Writing, Documents, Development, Research, Apps, Visual).

They all use the same brain model, model list, permissions and data folder; nothing here is a second AI.
Each account's work lives in data/workspace/<uid>/ (documents as JSON, uploaded files kept unchanged).
"""
from __future__ import annotations

import socket
import ipaddress
import base64
import bisect
import hashlib
import html
import io
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from html.parser import HTMLParser
from pathlib import Path

from . import sandbox
from .config import DATA

log = logging.getLogger(__name__)
ROOT = DATA / "workspace"
KINDS = ("write", "research", "code")
TEXT_EXT = {".txt", ".md", ".csv", ".json", ".log", ".html", ".htm", ".xml", ".yml", ".yaml", ".ini"}
DOC_EXT = TEXT_EXT | {".pdf", ".docx", ".pptx", ".xlsx"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
MAX_UPLOAD = 40 * 1024 * 1024
_ID = re.compile(r"^[a-f0-9]{8,32}$")


def _home(uid: str) -> Path:
    p = ROOT / (re.sub(r"[^a-zA-Z0-9_-]", "", uid) or "owner")
    p.mkdir(parents=True, exist_ok=True)
    return p


def _check_id(i: str) -> str:
    if not _ID.fullmatch(i or ""):
        raise ValueError("Unknown item.")
    return i


# ── what each action can really do right now ─────────────────────────────────
def capabilities(admin: bool, online: bool) -> dict:
    """Every action with its true status, so the screens never show a feature that is not there."""
    def has(mod: str) -> bool:
        try:
            __import__(mod)
            return True
        except Exception:
            return False
    net = "available" if online else "needs_internet"
    adm = "available" if admin else "needs_permission"
    return {
        "write.ai": "available", "write.export_docx": "available", "write.export_html": "available",
        "write.export_md": "available", "write.export_txt": "available",
        "docs.pdf_read": "available" if has("pypdf") else "needs_install", "docs.pdf_merge": "available" if has("pypdf") else "needs_install",
        "docs.pdf_split": "available" if has("pypdf") else "needs_install", "docs.docx_read": "available",
        "docs.pptx_read": "available", "docs.xlsx_read": "available", "docs.ask": "available",
        "docs.pdf_edit": "available" if has("pypdf") else "needs_install",  # pages only: rotate, delete, reorder
        "docs.docx_edit": "available", "docs.docx_create": "available",
        "docs.pdf_create": "available" if has("playwright") else "needs_install",
        "docs.xlsx_create": "available" if has("openpyxl") else "needs_install",
        "docs.xlsx_edit": "available" if has("openpyxl") else "needs_install",
        "docs.pptx_create": "available" if has("pptx") else "needs_install",
        "docs.pptx_edit": "available" if has("pptx") else "needs_install",
        "research.search": net, "research.report": net, "research.export": "available",
        "code.browse": adm, "code.edit": adm, "code.ai": adm, "code.run": adm if sandbox.available() else "unsupported",
        "apps.launch": adm, "visual.ask": "available", "visual.ocr": "available",
    }


# ── models: the same list the brain uses ─────────────────────────────────────
_CAPS: dict[str, list] = {}


def _ollama(path: str, body: dict | None = None, timeout: float = 6):
    from .brain import OLLAMA
    req = urllib.request.Request(OLLAMA.rstrip("/") + path, json.dumps(body).encode() if body is not None else None,
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def caps(model: str) -> list:
    if model.startswith("api:"):
        return ["completion"]
    if model not in _CAPS:
        try:
            _CAPS[model] = _ollama("/api/show", {"model": model}).get("capabilities") or []
        except Exception:
            return []
    return _CAPS[model]


# What really happened the last time each model was used or checked: {"ok": bool, "error": str, "at": time}.
# Models on this PC count as ready once installed; online ones are "unchecked" until a real request answers.
HEALTH_FILE = DATA / "workspace" / "model_health.json"
try:
    _health: dict[str, dict] = json.loads(HEALTH_FILE.read_text(encoding="utf-8"))
except Exception:
    _health = {}


def record(model: str, ok: bool, error: str = "") -> None:
    if not model or model == "auto":
        return
    _health[model] = {"ok": ok, "error": str(error)[:200], "at": time.time()}
    try:
        HEALTH_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = HEALTH_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_health), encoding="utf-8")
        os.replace(tmp, HEALTH_FILE)
    except OSError:
        pass


def clear_failed_health() -> None:
    """Clear previously failed model records so a manual refresh can re-check them."""
    dead = [k for k, v in _health.items() if not v.get("ok")]
    if not dead:
        return
    for k in dead:
        _health.pop(k, None)
    try:
        HEALTH_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = HEALTH_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_health), encoding="utf-8")
        os.replace(tmp, HEALTH_FILE)
    except OSError:
        pass


def readable(e: Exception) -> str:
    """A provider error in plain words: its own "message", not its raw JSON."""
    raw = " ".join(str(e).split())
    said = re.search(r'"message":\s*"([^"]{5,})', raw)
    return (raw.split(":", 1)[0] + ": " + said.group(1) if said else raw)[:220]


_SECRET = re.compile(r"(?:sk|pk|rk|ghp|gho|github_pat|xox[abp]|AIza|hf|gsk|key)[-_][A-Za-z0-9_\-]{8,}"
                     r"|(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}")
_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:home|Users|root|tmp|var|opt|mnt|usr|etc)/)[^\s'\"<>|]*")


def safe_error(e: Exception) -> str:
    """An error to show on screen: plain words, with keys, tokens and file paths hidden.

    Errors from providers and libraries can echo part of an API key or a path on the PC; those stay in the
    log (logs/assistant.log) and never reach the page."""
    raw = str(e)[:4000]  # long enough for any message, short enough that the checks stay fast
    text = _PATH.sub("[path]", _SECRET.sub("[hidden]", raw))  # before cutting to 220, so no key is cut in half
    if text != raw:  # keys never go to the log either
        logging.getLogger("assistant.workspace").warning("error shown with parts hidden: %s: %s", type(e).__name__,
                                                          _SECRET.sub("[hidden]", raw)[:500])
    return readable(RuntimeError(text)) or "Something went wrong."


def check_model(asst, model: str) -> dict:
    """Send the model one tiny real request; remember and return whether it answered."""
    from . import providers
    msgs = [{"role": "user", "content": "Reply with the word OK."}]
    t = time.time()
    try:
        if providers.is_api_model(model):
            text = providers.chat(model, msgs, [], temperature=0).message.content or ""
        else:
            text = asst.brain.client.chat(model=model, messages=msgs, think=False,
                                          options={"num_predict": 8}).message.content or ""
        if not text.strip():
            raise RuntimeError("it returned an empty answer")
        record(model, True)
        return {"ok": True, "ms": int((time.time() - t) * 1000)}
    except Exception as e:
        msg = readable(e)
        if "401" in msg and not providers.is_api_model(model):
            msg = "Not signed in to Ollama cloud on this PC (run: ollama signin)."
        record(model, False, msg)
        return {"ok": False, "error": msg}


def best_auto_model(main: str, online: bool = True, images: bool = False, text: str = "") -> str:
    """The best model for this work from the account's own connections when online, else the main model on this PC."""
    if online:
        try:
            from . import router
            best = router.online_models(text or "analyze", images, _health)
            if best:
                return best[0]
        except Exception:
            pass
    return main


def models(main: str, online: bool = True) -> list[dict]:
    """The models the signed-in account may use: this PC's local models, plus working online models through that account's
    own API keys. Broken/404 models are omitted so only usable models show."""
    from . import providers
    owner = providers.account() == ""
    auto_target = best_auto_model(main, online=online)
    short_target = auto_target.split("/", 1)[-1] if auto_target.startswith("api:") else auto_target
    out = [{"value": "auto", "label": "Auto", "group": "Recommended", "vision": True,
            "note": f"Best available (now {short_target})" if short_target else "Picks a fitting model"}]
    try:
        for m in _ollama("/api/tags").get("models", []):
            n = m["name"]
            c = caps(n)
            if "completion" not in c and "embedding" not in n:
                c = c or ["completion"]
            if "embedding" in n or ("completion" not in c and c):
                continue
            cloud = n.endswith(":cloud") or "-cloud" in n
            if cloud and not owner:
                continue
            h = _health.get(n)
            if h and not h.get("ok"):
                continue
            out.append({"value": n, "label": n, "group": "Online (Ollama cloud)" if cloud else "On this PC",
                        "vision": "vision" in c, "online": cloud})
    except Exception as e:
        log.warning("model list failed: %s", e)
    try:
        for m in providers.all_models():  # this account's own API connections only
            h = _health.get(m["value"])
            if h and not h.get("ok"):
                continue
            out.append({**m, "vision": bool(m.get("vision", False)), "online": True, "label": m["label"],
                        "provider": m.get("provider") or m["group"], "free": bool(m.get("free", False))})
    except Exception:
        pass
    for m in out[1:]:
        h = _health.get(m["value"])
        m["status"] = ("ready" if not m.get("online") else "unchecked") if not h else ("ready" if h["ok"] else "failed")
        if h and not h["ok"]:
            m["error"] = h["error"]
    return out


def pick_model(choice: str, main: str, images: bool, online: bool) -> tuple[str, str]:
    """Returns (model, note). Auto picks the best healthy free online model or main; manual choices are exact."""
    if not choice or choice == "auto":
        return best_auto_model(main, online=online, images=images), ""
    valid = {m["value"]: m for m in models(main, online=online)}
    if choice not in valid:
        raise ValueError(f"The model {choice} is not available on this PC.")
    if valid[choice].get("online") and not online:
        raise ValueError(f"{choice} needs the internet, and the assistant is offline right now. Choose Auto or a model on this PC.")
    if images and not valid[choice].get("vision"):
        raise ValueError(f"{choice} cannot see pictures. Choose Auto or a model marked 'vision'.")
    return choice, ""


# ── one AI call, with the workspace's context ─────────────────────────────────
ROLE = {
    "write": "a professional writing editor. Return only the finished text, ready to paste, keeping the user's "
             "language (English stays English, Bangla stays in Bangla script). Use simple HTML for structure "
             "(<h2>, <p>, <ul><li>, <strong>, <em>, <table>) and nothing else.",
    "docs": "a careful document analyst. Answer only from the document text given; quote page numbers when they "
            "are marked. If the answer is not in the document, say so.",
    "code": "a senior software engineer. Be precise. When you change code, return the complete new file in one "
            "fenced code block, then a short list of what changed. Never invent APIs that are not in the code.",
    "research": "a research analyst. Use only the numbered sources given; cite them like [1], [2]. Never add facts, "
                "numbers, dates or sources that are not in them. Say plainly where sources disagree or are missing.",
    "visual": "a visual analyst. Describe only what is really visible in the picture. For text in the picture, copy "
              "it exactly. If something is unclear or cut off, say so; never guess hidden details.",
    "apps": "the app launcher helper. Help find the right app on this PC.",
}


def assist(asst, kind: str, prompt: str, context: str = "", selection: str = "", images: list[str] | None = None,
           model: str = "auto", online: bool = True) -> dict:
    if not prompt.strip():
        raise ValueError("Write what you want first.")
    brain = asst.brain
    use, _ = pick_model(model, brain.model, bool(images), online)
    sys = (f"You are FULATO, working as {ROLE.get(kind, ROLE['write'])} "
           "Answer in the language of the user's request. If the request has nothing to do with this workspace, "
           "just answer it normally.")
    parts = []
    if context:
        parts.append("CURRENT WORK (for context):\n" + context[:24000])
    if selection:
        parts.append("SELECTED PART (change only this, unless told otherwise). Reply with only its replacement: "
                     "no title, no heading, no notes, nothing before or after it:\n" + selection[:8000])
    parts.append("REQUEST:\n" + prompt.strip())
    msgs = [{"role": "system", "content": sys},
            {"role": "user", "content": "\n\n".join(parts), **({"images": images} if images else {})}]
    t = time.time()
    with asst._lock:
        if use.startswith("api:"):
            from . import providers
            text = providers.chat(use, msgs, []).message.content or ""
        else:
            r = brain.client.chat(model=use, messages=msgs, think=False, keep_alive="30m",
                                  options={"temperature": 0.4, "num_ctx": 16384})
            text = r.message.content or ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    return {"text": text, "model": use, "ms": int((time.time() - t) * 1000)}


def compare_one(asst, question: str, model: str, online: bool) -> dict:
    """One model's own answer to a question, with nothing else in front of it, for the side-by-side view."""
    if not question.strip():
        raise ValueError("Write a question first.")
    if not model or model == "auto":
        raise ValueError("Choose a model.")
    use, _ = pick_model(model, asst.brain.model, False, online)
    msgs = [{"role": "system", "content": "You are a helpful assistant. Answer in the language of the question."},
            {"role": "user", "content": question.strip()[:8000]}]
    t = time.time()
    try:
        if use.startswith("api:"):
            from . import providers
            text = providers.chat(use, msgs, []).message.content or ""
        else:
            with asst._lock:  # one model at a time on the graphics card; waiting for it is not the model's time
                t = time.time()
                r = asst.brain.client.chat(model=use, messages=msgs, think=False, keep_alive="2m",
                                           options={"temperature": 0.4, "num_ctx": 8192, "num_predict": 1500})
                text = r.message.content or ""
    except Exception as e:
        record(use, False, readable(e))
        raise ValueError(readable(e)) from e
    record(use, True)
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if not text:
        raise ValueError("The model gave an empty answer.")
    return {"text": text, "model": use, "ms": int((time.time() - t) * 1000)}


# ── saved work (writing documents, research reports, code notes) ──────────────
def _docs(uid: str) -> Path:
    p = _home(uid) / "docs"
    p.mkdir(exist_ok=True)
    return p


def list_docs(uid: str, kind: str = "") -> list[dict]:
    out = []
    for f in _docs(uid).glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not kind or d.get("kind") == kind:
            out.append({k: d.get(k) for k in ("id", "kind", "title", "updated", "created")} |
                       {"words": len(re.sub(r"<[^>]+>", " ", d.get("html", "")).split())})
    return sorted(out, key=lambda d: d.get("updated") or 0, reverse=True)


def get_doc(uid: str, did: str) -> dict:
    f = _docs(uid) / f"{_check_id(did)}.json"
    if not f.exists():
        raise ValueError("That document no longer exists.")
    return json.loads(f.read_text(encoding="utf-8"))


def save_doc(uid: str, body: dict) -> dict:
    kind = body.get("kind") if body.get("kind") in KINDS else "write"
    did = body.get("id") or uuid.uuid4().hex[:12]
    _check_id(did)
    f = _docs(uid) / f"{did}.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    d = {**old, "id": did, "kind": kind, "title": str(body.get("title") or old.get("title") or "Untitled")[:120],
         "html": str(body.get("html", old.get("html", "")))[:2_000_000], "extra": body.get("extra", old.get("extra")),
         "created": old.get("created") or time.time(), "updated": time.time()}
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)
    return d


def duplicate_doc(uid: str, did: str) -> dict:
    d = get_doc(uid, did)
    return save_doc(uid, {**d, "id": None, "title": d["title"] + " (copy)"})


def delete_doc(uid: str, did: str) -> None:
    f = _docs(uid) / f"{_check_id(did)}.json"
    if f.exists():
        trash = _home(uid) / "trash"
        trash.mkdir(exist_ok=True)
        shutil.move(str(f), str(trash / f.name))  # kept, not destroyed


# ── export: real files ────────────────────────────────────────────────────────
_VOID = {"br", "hr", "img", "input", "meta", "link", "wbr", "col", "area", "source", "base", "embed", "track"}


class _Balancer(HTMLParser):
    """Rewrites any HTML so every tag that opens also closes and a stray "<" in the text is escaped. The exporters'
    patterns then always find their closing tag at once, so odd or broken HTML cannot make them crawl."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.open = [], []

    def handle_starttag(self, tag, attrs):
        a = "".join(f' {k}="{html.escape(v or "")}"' for k, v in attrs if re.fullmatch(r"[\w:-]+", k))
        self.out.append(f"<{tag}{a}>")
        if tag not in _VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in self.open:
            while self.open:
                t = self.open.pop()
                self.out.append(f"</{t}>")
                if t == tag:
                    break

    def handle_data(self, data):
        self.out.append(html.escape(data, quote=False))


def _balanced(h: str) -> str:
    b = _Balancer()
    # a "<" that never reaches a ">" before the next "<" is text, not a tag (the parser rescans such input slowly)
    b.feed(re.sub(r"<(?=[^<>]*(?:<|$))", "&lt;", h or ""))
    b.close()
    return "".join(b.out) + "".join(f"</{t}>" for t in reversed(b.open))


def html_to_text(h: str) -> str:
    h = _balanced(h)
    h = re.sub(r"(?i)<br\s*/?>", "\n", h)
    h = re.sub(r"(?i)</(p|h[1-6]|li|tr|div|blockquote)>", "\n", h)
    h = re.sub(r"(?i)<li[^>]*>", "• ", h)
    h = re.sub(r"(?i)</t[dh]>", "\t", h)
    return html.unescape(re.sub(r"<[^>]+>", "", h)).strip()


def html_to_md(h: str) -> str:
    h = _balanced(h)
    for n in range(1, 7):
        h = re.sub(rf"(?is)<h{n}[^>]*>(.*?)</h{n}>", lambda m, n=n: "\n" + "#" * n + " " + m.group(1) + "\n", h)
    h = re.sub(r"(?is)<(strong|b)>(.*?)</\1>", r"**\2**", h)
    h = re.sub(r"(?is)<(em|i)>(.*?)</\1>", r"*\2*", h)
    h = re.sub(r"(?is)<li[^>]*>(.*?)</li>", r"- \1\n", h)
    h = re.sub(r'(?is)<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"[\2](\1)", h)
    return html_to_text(h)


_XML_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _xml(t: str, quote: bool = True) -> str:
    """Text made safe for Word's XML: escaped, and without the control characters XML does not allow."""
    return html.escape(_XML_BAD.sub("", t), quote=quote)


def html_to_docx(h: str, title: str) -> bytes:
    """A real Word file (Office Open XML), written without extra libraries: headings, paragraphs, bold/italic and lists."""
    def runs(frag: str) -> str:
        out = []
        for m in re.finditer(r"(?is)<(strong|b|em|i)>(.*?)</\1>|([^<]+)|<[^>]+>", frag):
            if m.group(3):
                txt, rpr = m.group(3), ""
            elif m.group(2) is not None:
                txt = re.sub(r"<[^>]+>", "", m.group(2))
                rpr = "<w:rPr><w:b/></w:rPr>" if m.group(1).lower() in ("strong", "b") else "<w:rPr><w:i/></w:rPr>"
            else:
                continue
            txt = _xml(html.unescape(txt), quote=False)
            if txt:
                out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{txt}</w:t></w:r>')
        return "".join(out)
    h = _balanced(h)
    body = []
    for m in re.finditer(r"(?is)<(table|h[1-3]|p|li|div|blockquote)[^>]*>(.*?)</\1>", h or ""):
        tag, inner = m.group(1).lower(), m.group(2)
        if tag == "table":  # a real Word table with a shaded header row
            rows = []
            for i, tr in enumerate(re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", inner)):
                cells = re.findall(r"(?is)<t[hd][^>]*>(.*?)</t[hd]>", tr)
                shade = '<w:shd w:val="clear" w:color="auto" w:fill="DCE6F2"/>' if i == 0 else ""
                rows.append("<w:tr>" + "".join(
                    f'<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/>{shade}</w:tcPr><w:p>'
                    + (runs(f"<b>{c}</b>") if i == 0 else runs(c)) + "</w:p></w:tc>" for c in cells) + "</w:tr>")
            if rows:
                bd = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="A6B4C8"/>'
                             for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
                body.append(f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{bd}</w:tblBorders>'
                            "</w:tblPr>" + "".join(rows) + "</w:tbl><w:p/>")
            continue
        style = {"h1": "Heading1", "h2": "Heading2", "h3": "Heading3", "li": "ListParagraph"}.get(tag, "")
        pre = "• " if tag == "li" else ""
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        bullet = '<w:r><w:t xml:space="preserve">' + pre + '</w:t></w:r>' if pre else ""
        body.append(f"<w:p>{ppr}{bullet}{runs(inner)}</w:p>")
    if not body:
        body = [f'<w:p><w:r><w:t xml:space="preserve">{_xml(l)}</w:t></w:r></w:p>' for l in html_to_text(h).splitlines()]
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {W}>'
              + "".join(f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/><w:basedOn w:val="Normal"/>'
                        f'<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/></w:pPr><w:rPr><w:b/><w:sz w:val="{36 - n * 4}"/></w:rPr></w:style>'
                        for n in (1, 2, 3))
              + '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:pPr><w:spacing w:after="120"/></w:pPr>'
              '<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Nirmala UI"/><w:sz w:val="22"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/>'
              '<w:pPr><w:ind w:left="360"/></w:pPr></w:style></w:styles>')
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W}><w:body>'
           + "".join(body) + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" '
           'w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                   '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                   '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
        z.writestr("word/_rels/document.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
        z.writestr("docProps/core.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                   f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{_xml(title)}</dc:title><dc:creator>FULATO</dc:creator></cp:coreProperties>')
    return buf.getvalue()


def export(title: str, h: str, fmt: str) -> tuple[bytes, str, str]:
    safe = re.sub(r'[\\/:*?"<>|]+', " ", title).strip()[:80] or "Document"
    if fmt == "docx":
        return html_to_docx(h, title), safe + ".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if fmt == "md":
        return html_to_md(h).encode("utf-8"), safe + ".md", "text/markdown; charset=utf-8"
    if fmt == "txt":
        return html_to_text(h).encode("utf-8"), safe + ".txt", "text/plain; charset=utf-8"
    page = (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>body{{font:16px/1.6 "
            "system-ui,'Nirmala UI',sans-serif;max-width:780px;margin:40px auto;padding:0 20px;color:#1c2330}}table{{border-collapse:"
            f"collapse}}td,th{{border:1px solid #ccd;padding:6px 10px}}</style></head><body><h1>{html.escape(title)}</h1>{h}</body></html>")
    return page.encode("utf-8"), safe + ".html", "text/html; charset=utf-8"


# ── documents: uploads are kept as they came; we only read them ───────────────
def _files(uid: str) -> Path:
    p = _home(uid) / "files"
    p.mkdir(exist_ok=True)
    return p


def _meta_path(uid: str, fid: str) -> Path:
    return _files(uid) / f"{_check_id(fid)}.json"


def add_file(uid: str, name: str, data: bytes) -> dict:
    ext = Path(name).suffix.lower()
    if ext not in DOC_EXT | IMG_EXT:
        raise ValueError(f"{ext or 'This file type'} is not supported. Use PDF, Word, PowerPoint, Excel, text or a picture.")
    if len(data) > MAX_UPLOAD:
        raise ValueError("The file is larger than 40 MB.")
    fid = uuid.uuid4().hex[:12]
    (_files(uid) / f"{fid}{ext}").write_bytes(data)
    meta = {"id": fid, "name": Path(name).name[:160], "ext": ext, "size": len(data), "added": time.time(),
            "kind": "image" if ext in IMG_EXT else "doc"}
    try:
        meta |= _extract_meta(uid, fid, ext)
    except Exception as e:
        meta["error"] = ("The file is empty." if not data else f"This {ext[1:].upper()} file could not be read. It is damaged, locked with a password, or not really a {ext[1:].upper()} file.")
    _meta_path(uid, fid).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta


def _public_ip(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%")[0])
    a = getattr(a, "ipv4_mapped", None) or a
    return a.is_global and not a.is_multicast


def _peer(r) -> str:
    """The address an answer really comes from. After "Connection: close" only the answer itself still holds the socket."""
    sock = getattr(getattr(r.raw, "_connection", None), "sock", None)
    if sock is None:
        sock = getattr(getattr(getattr(getattr(r.raw, "_fp", None), "fp", None), "raw", None), "_sock", None)
    try:
        return sock.getpeername()[0] if sock is not None else ""
    except OSError:
        return ""


def _get_public(url: str) -> tuple[str, str]:
    """(final address, HTML) of a page on the public internet. Never this PC or the home network, also not through a
    redirect or a name that points there: an account could otherwise read the router or another program's page."""
    import requests
    for _ in range(6):
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
            raise ValueError("Write a full web address, for example https://example.com/page.")
        try:
            ips = {i[4][0] for i in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))}
        except (OSError, UnicodeError) as e:
            raise ValueError("This website could not be found. Check the address.") from e
        if not ips or not all(_public_ip(i) for i in ips):
            raise ValueError("Only public websites can be added.")
        try:
            with requests.Session() as s:
                s.trust_env = False
                with s.get(url, headers={"User-Agent": "Mozilla/5.0 FULATO"}, timeout=12, stream=True, allow_redirects=False) as r:
                    peer = _peer(r)
                    if peer and not _public_ip(peer):  # the name changed in between
                        raise ValueError("Only public websites can be added.")
                    if r.is_redirect:
                        url = urllib.parse.urljoin(url, r.headers["location"])
                        continue
                    if r.status_code != 200:
                        raise ValueError(f"The website answered with an error ({r.status_code}).")
                    if not peer:  # nothing is read from an address that is not known
                        raise ValueError("The website did not send a page. Try again later.")
                    if "html" not in r.headers.get("Content-Type", "").lower():
                        raise ValueError("This address is not a web page. Download the file and upload it here instead.")
                    raw = r.raw.read(3_000_000, decode_content=True)
                    enc = r.encoding if "charset" in r.headers.get("Content-Type", "").lower() else "utf-8"
        except requests.RequestException as e:
            raise ValueError("The website did not answer. Try again later.") from e
        return url, raw.decode(enc or "utf-8", "ignore")
    raise ValueError("This address keeps sending to another one.")


def _web_text(raw: str) -> tuple[str, str]:
    """(title, readable text) of a web page. Every step reads the page once, so a page made to be slow stays fast."""
    raw = re.sub(r"<(?=[^<>]*(?:<|$))", "&lt;", raw)  # a "<" that starts no tag is text
    title, m = "", re.search(r"(?i)<title\b[^<>]*>", raw)
    end = re.compile(r"(?i)</title\b").search(raw, m.end()) if m else None
    if end:
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^<>]+>", "", raw[m.end():end.start()]))).strip()
    tags = list(re.finditer(r"(?i)<(/?)(script|style|nav|footer|header|aside|noscript|svg|form|template)\b[^<>]*>", raw))
    ends: dict[str, list] = {}
    for t in tags:
        if t[1]:
            ends.setdefault(t[2].lower(), []).append(t)
    keep, at = [], 0
    for t in tags:  # menus, scripts and forms go, up to their own end tag
        if t[1] or t.start() < at:
            continue
        e = ends.get(t[2].lower(), [])
        i = bisect.bisect_left(e, t.end(), key=lambda x: x.start())
        if i < len(e):
            keep.append(raw[at:t.start()])
            at = e[i].end()
    body = " ".join([*keep, raw[at:]])
    last = {t[1].lower(): t.start() for t in re.finditer(r"(?i)</(main|article)\b", body)}
    for t in re.finditer(r"(?i)<(main|article)\b[^<>]*>", body):
        if last.get(t[1].lower(), -1) >= t.end():
            if last[t[1].lower()] - t.end() > 500:
                return title, html_to_text(body[t.end():last[t[1].lower()]]).strip()
            break
    m = re.search(r"(?i)<body\b[^<>]*>", body)
    return title, html_to_text(body[m.end():] if m else body).strip()


def add_page(uid: str, url: str) -> dict:
    """Save the text of one web page among the account's documents, so questions can use it."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    final, raw = _get_public(url[:2000])
    title, text = _web_text(raw)
    if len(text) < 80:
        raise ValueError("No readable text was found on this page. It may need a sign-in.")
    host = urllib.parse.urlsplit(final).hostname or "page"
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", title or host).strip()[:100] or host
    for f in list_files(uid, "doc"):  # the same page again: the newer text takes its place
        if f.get("url") == final:
            delete_file(uid, f["id"])
    meta = add_file(uid, f"{name}.txt", f"{title or host}\n{final}\n\n{text[:400_000]}".encode("utf-8"))
    meta["url"] = final
    _meta_path(uid, meta["id"]).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta


def list_files(uid: str, kind: str = "") -> list[dict]:
    out = []
    for f in _files(uid).glob("*.json"):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
            if not kind or m.get("kind") == kind:
                out.append(m)
        except Exception:
            pass
    return sorted(out, key=lambda m: m.get("added", 0), reverse=True)


def file_meta(uid: str, fid: str) -> dict:
    p = _meta_path(uid, fid)
    if not p.exists():
        raise ValueError("That file no longer exists.")
    return json.loads(p.read_text(encoding="utf-8"))


def file_path(uid: str, fid: str) -> Path:
    m = file_meta(uid, fid)
    return _files(uid) / f"{fid}{m['ext']}"


def delete_file(uid: str, fid: str) -> None:
    m = file_meta(uid, fid)
    trash = _home(uid) / "trash"
    trash.mkdir(exist_ok=True)
    for p in (_files(uid) / f"{fid}{m['ext']}", _meta_path(uid, fid)):
        if p.exists():
            shutil.move(str(p), str(trash / p.name))


def _xml_text(xml: str, tag: str) -> str:
    return " ".join(html.unescape(t) for t in re.findall(rf"<{tag}[^>]*>([^<]*)</{tag}>", xml))


def _extract_meta(uid: str, fid: str, ext: str) -> dict:
    p = _files(uid) / f"{fid}{ext}"
    if ext in IMG_EXT:
        from PIL import Image
        with Image.open(p) as im:
            return {"width": im.width, "height": im.height, "format": im.format, "mode": im.mode}
    pages = read_pages(p)
    return {"pages": len(pages), "words": sum(len(x.split()) for x in pages), "has_text": any(x.strip() for x in pages)}


def read_pages(p: Path) -> list[str]:
    """The text of a document, one entry per page (PDF), slide (PPTX) or sheet (XLSX)."""
    ext = p.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        return [(pg.extract_text() or "") for pg in PdfReader(str(p)).pages]
    if ext == ".docx":
        with zipfile.ZipFile(p) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
        paras = [_xml_text(x, "w:t") for x in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S)]
        return ["\n".join(x for x in paras if x.strip())]
    if ext == ".pptx":
        with zipfile.ZipFile(p) as z:
            names = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                           key=lambda n: int(re.findall(r"\d+", n)[-1]))
            return [_xml_text(z.read(n).decode("utf-8", "ignore"), "a:t") for n in names]
    if ext == ".xlsx":
        try:  # openpyxl reads every kind of cell (shared and inline text, numbers, formulas)
            from openpyxl import load_workbook
            wb = load_workbook(p, read_only=True)
            out = ["\n".join("\t".join("" if v is None else str(v) for v in row)
                             for row in sh.iter_rows(values_only=True) if any(v is not None for v in row))
                   for sh in wb.worksheets]
            wb.close()
            return out
        except ImportError:
            pass
        with zipfile.ZipFile(p) as z:
            shared = re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode("utf-8", "ignore"), flags=re.S) \
                if "xl/sharedStrings.xml" in z.namelist() else []
            shared = [_xml_text(s, "t") for s in shared]
            out = []
            for n in sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)):
                rows = []
                for row in re.findall(r"<row[^>]*>(.*?)</row>", z.read(n).decode("utf-8", "ignore"), flags=re.S):
                    cells = []
                    for attrs, v in re.findall(r"<c([^>]*)>.*?<v>([^<]*)</v>", row, flags=re.S):
                        cells.append(shared[int(v)] if 't="s"' in attrs and v.isdigit() and int(v) < len(shared) else v)
                    rows.append("\t".join(cells))
                out.append("\n".join(rows))
            return out
    return [p.read_text(encoding="utf-8", errors="replace")]


def doc_text(uid: str, fid: str, limit: int = 60000) -> tuple[str, list[str]]:
    pages = read_pages(file_path(uid, fid))
    marked = "\n\n".join(f"[Page {i + 1}]\n{t}" for i, t in enumerate(pages)) if len(pages) > 1 else (pages[0] if pages else "")
    return marked[:limit], pages


def search_doc(uid: str, fid: str, q: str) -> list[dict]:
    _, pages = doc_text(uid, fid)
    hits, ql = [], q.lower().strip()
    if not ql:
        return []
    for i, t in enumerate(pages):
        low = t.lower()
        start = 0
        while (j := low.find(ql, start)) >= 0 and len(hits) < 100:
            hits.append({"page": i + 1, "text": t[max(0, j - 70): j + len(ql) + 70].replace("\n", " ")})
            start = j + len(ql)
    return hits


def pdf_merge(uid: str, ids: list[str], name: str) -> dict:
    from pypdf import PdfWriter
    if len(ids) < 2:
        raise ValueError("Choose two or more PDFs to merge.")
    w = PdfWriter()
    for i in ids:
        p = file_path(uid, i)
        if p.suffix.lower() != ".pdf":
            raise ValueError("Only PDF files can be merged.")
        w.append(str(p))
    buf = io.BytesIO()
    w.write(buf)
    return add_file(uid, (name or "Merged") .removesuffix(".pdf") + ".pdf", buf.getvalue())


def pdf_split(uid: str, fid: str, first: int, last: int) -> dict:
    from pypdf import PdfReader, PdfWriter
    p = file_path(uid, fid)
    r = PdfReader(str(p))
    if not (1 <= first <= last <= len(r.pages)):
        raise ValueError(f"Pages must be between 1 and {len(r.pages)}.")
    w = PdfWriter()
    for i in range(first - 1, last):
        w.add_page(r.pages[i])
    buf = io.BytesIO()
    w.write(buf)
    return add_file(uid, f"{Path(file_meta(uid, fid)['name']).stem} p{first}-{last}.pdf", buf.getvalue())


def image_b64(uid: str, fid: str, max_side: int = 1600) -> str:
    from PIL import Image
    with Image.open(file_path(uid, fid)) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
    return base64.b64encode(buf.getvalue()).decode()


# ── research: real sources first, then a report that cites only them ──────────
def _page_text(url: str, limit: int = 3500) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            if "html" not in (r.headers.get("Content-Type") or ""):
                return ""
            raw = r.read(1_500_000).decode("utf-8", "ignore")
    except Exception:
        return ""
    raw = re.sub(r"(?is)<(script|style|nav|footer|header|aside|noscript)[^>]*>.*?</\1>", " ", raw)
    paras = [html.unescape(re.sub(r"<[^>]+>", "", p)).strip() for p in re.findall(r"(?is)<p[^>]*>(.*?)</p>", raw)]
    text = " ".join(p for p in paras if len(p) > 60)
    return re.sub(r"\s+", " ", text)[:limit]


def find_sources(question: str, depth: str = "standard") -> list[dict]:
    from ddgs import DDGS
    from . import tools
    n = 10 if depth == "deep" else 6
    seen, out = set(), []

    def add(items, news):
        for r in items or []:
            url = r.get("url") or r.get("href") or ""
            if not url or url in seen:
                continue
            seen.add(url)
            out.append({"title": (r.get("title") or "").strip(), "url": url,
                        "source": r.get("source") or urllib.parse.urlparse(url).netloc.removeprefix("www."),
                        "date": (r.get("date") or "")[:10], "snippet": str(r.get("body") or "").strip()[:400],
                        "type": "news" if news else "web"})
    if tools._NEWSY.search(question):
        if tools._generic_news(question):
            add(tools._top_stories(n), True)
        else:
            add(DDGS(timeout=12).news(question, max_results=n, timelimit="w"), True)
    for attempt in range(3):  # the search service sometimes answers "no results" to quick repeats: wait and retry
        try:
            add(DDGS(timeout=12).text(question, max_results=n), False)
        except Exception:
            if attempt == 2 and not out:
                raise
        if out:
            break
        time.sleep(1.5 * (attempt + 1))
    out = out[: n + 4]
    threads = []
    for s in out[: (8 if depth == "deep" else 5)]:
        th = threading.Thread(target=lambda s=s: s.__setitem__("text", _page_text(s["url"])), daemon=True)
        th.start()
        threads.append(th)
    for th in threads:
        th.join(14)
    for i, s in enumerate(out):
        s["n"] = i + 1
        s.setdefault("text", "")
    return out


def research(asst, question: str, depth: str = "standard", model: str = "auto", online: bool = True) -> dict:
    if not online:
        raise ValueError("Research needs the internet, and the assistant is offline right now.")
    if not question:
        raise ValueError("Write a question first.")
    t = time.time()
    try:
        src = find_sources(question, depth)
    except Exception as e:
        raise ValueError(f"The web search did not work ({e}). Nothing was made up; try again in a moment.")
    if not src:
        return {"html": "<p>No sources were found for this question, so no report was written.</p>", "sources": [], "ms": 0}
    listing = "\n\n".join(f"[{s['n']}] {s['title']} | {s['source']} | {s['date'] or 'date unknown'} | {s['url']}\n"
                          f"{(s['text'] or s['snippet'])[:2500]}" for s in src)
    prompt = (f"Write a structured research report answering: {question}\n"
              "Use simple HTML: <h2> sections (Summary, Key findings, Details, Where sources differ, Open questions), "
              "<p>, <ul><li>. Cite every fact with its source number like [2]. Use only the sources below; if they do "
              "not answer part of the question, say that in Open questions.\n\nSOURCES:\n" + listing)
    r = assist(asst, "research", prompt, model=model, online=online)
    body = re.sub(r"(?is)^```(?:html)?|```$", "", r["text"]).strip()
    valid = {str(s["n"]) for s in src}
    body = re.sub(r"\[(\d+)\]", lambda m: f'<a href="#src-{m.group(1)}" class="cite">[{m.group(1)}]</a>'
                  if m.group(1) in valid else "", body)  # a number that is not a real source is removed
    cited = sorted({int(x) for x in re.findall(r'href="#src-(\d+)"', body)})
    for s in src:
        s["cited"] = s["n"] in cited
        s.pop("text", None)
    return {"html": body, "sources": src, "model": r["model"], "ms": int((time.time() - t) * 1000)}


# ── development: browse and edit a project folder (admins only) ───────────────
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", ".idea", ".vs", "release"}
CODE_MAX = 600_000


def _real(p: str) -> Path:
    q = Path(p).expanduser().resolve()
    if not q.exists():
        raise ValueError("That folder or file does not exist.")
    return q


def tree(folder: str, depth: int = 4) -> dict:
    root = _real(folder)
    if not root.is_dir():
        raise ValueError("Choose a folder.")
    count = [0]

    def walk(d: Path, lvl: int) -> list:
        items = []
        try:
            entries = sorted(d.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
        except OSError:
            return items
        for e in entries:
            if count[0] > 3000:
                break
            if e.name in SKIP or e.name.startswith(".") and e.name not in (".env.example", ".gitignore"):
                continue
            count[0] += 1
            if e.is_dir():
                items.append({"name": e.name, "path": str(e), "dir": True, "children": walk(e, lvl + 1) if lvl < depth else None})
            else:
                items.append({"name": e.name, "path": str(e), "size": e.stat().st_size})
        return items
    return {"root": str(root), "name": root.name, "children": walk(root, 1)}


def read_code(path: str) -> dict:
    p = _real(path)
    if p.is_dir() or p.stat().st_size > CODE_MAX:
        raise ValueError("This file is too large or is a folder.")
    raw = p.read_bytes()
    if b"\0" in raw[:4000]:
        raise ValueError("This is a binary file.")
    return {"path": str(p), "text": raw.decode("utf-8", errors="replace"), "mtime": p.stat().st_mtime}


def save_code(path: str, text: str, mtime: float | None = None) -> dict:
    """Saves after a checkpoint copy of the old version (data/workspace/checkpoints)."""
    p = Path(path).expanduser().resolve()
    if p.exists():
        if mtime and abs(p.stat().st_mtime - mtime) > 0.01:
            raise ValueError("The file changed on disk since you opened it. Reopen it first so nothing is lost.")
        ck = ROOT / "checkpoints" / time.strftime("%Y%m%d-%H%M%S")
        ck.mkdir(parents=True, exist_ok=True)
        dest = ck / (hashlib.sha1(str(p).encode()).hexdigest()[:8] + "-" + p.name)
        shutil.copy2(p, dest)
        (ck / (dest.name + ".path")).write_text(str(p), encoding="utf-8")
    elif not p.parent.exists():
        raise ValueError("The folder for this file does not exist.")
    p.write_text(text, encoding="utf-8", newline="")
    return {"path": str(p), "mtime": p.stat().st_mtime, "checkpoint": p.exists()}


def _near(path: str) -> dict[str, str]:
    """The small Python and data files beside a file, so its imports work in the locked room. Copies: the room cannot
    reach the project itself."""
    out: dict[str, str] = {}
    folder = Path(path).expanduser().resolve().parent if path else None
    if folder and folder.is_dir():
        for f in sorted(folder.iterdir()):
            if len(out) < 30 and sandbox._OK_NAME.match(f.name) and f.is_file() and f.stat().st_size <= 100_000:
                out[f.name] = f.read_text(encoding="utf-8", errors="replace")
    return out


def run_code(path: str, text: str, seconds: float = sandbox.SECONDS) -> dict:
    """Run one Python file (the text in the editor) in the locked room; a test_….py file runs as unittest tests."""
    name = re.split(r"[\\/]", path)[-1] or "main.py"
    if not name.lower().endswith(".py"):
        raise ValueError("Only Python files can be run safely for now.")
    if not sandbox._OK_NAME.match(name):
        name = "main.py"
    files = {**_near(path), name: text}
    tests = name.startswith("test_")
    r = sandbox.run(files, ["-m", "unittest", "-v", name[:-3]] if tests else [name], seconds)
    return {**r, "tests": tests}


def fix_code(asst, path: str, text: str, model: str = "auto", online: bool = True) -> dict:
    """Run, correct, run again: at most sandbox.TRIES runs. The result goes to the editor; no file is changed."""
    tries: list[dict] = []
    best, r = text, None
    for i in range(sandbox.TRIES):
        r = run_code(path, text)
        tries.append({"ok": r["ok"], "why": r["stopped"] or (r["out"].strip().splitlines() or [""])[-1][:200]})
        best = text
        if r["ok"] or i == sandbox.TRIES - 1 or (r["code"] is None and not r["out"] and "seconds" not in r["stopped"]):
            break
        a = assist(asst, "code", "This Python file fails when it is run (standard library only, no internet). Correct the real cause; "
                   "do not hide the error, remove checks or change what the program is meant to do. Return the complete corrected "
                   "file in one fenced code block.\n\nWHAT HAPPENED:\n" + (r["stopped"] + "\n" if r["stopped"] else "") + r["out"][-3500:],
                   context=text, model=model, online=online)
        m = re.search(r"```[\w+-]*\n([\s\S]*?)```", a["text"])
        if not m or m.group(1).strip() == text.strip():
            tries.append({"ok": False, "why": "The AI had no other correction."})
            break
        text = m.group(1)
    return {**r, "text": best, "changed": len(tries) > 1, "tries": tries}


def checkpoints(limit: int = 30) -> list[dict]:
    root = ROOT / "checkpoints"
    out = []
    if root.exists():
        for ck in sorted(root.iterdir(), reverse=True)[:limit]:
            for f in ck.glob("*.path"):
                out.append({"id": f"{ck.name}/{f.name[:-5]}", "when": ck.name, "path": f.read_text(encoding="utf-8")})
    return out


def restore(cid: str) -> dict:
    when, _, name = cid.partition("/")
    src = ROOT / "checkpoints" / Path(when).name / Path(name).name
    if not src.exists():
        raise ValueError("That checkpoint is gone.")
    target = Path((src.parent / (src.name + ".path")).read_text(encoding="utf-8"))
    cur = target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
    save_code(str(target), src.read_text(encoding="utf-8", errors="replace"))  # the current version gets its own checkpoint
    return {"path": str(target), "restored": True, "had": len(cur)}


# ── apps: the real Start-menu catalog with real icons ─────────────────────────
_ICONS = ROOT / "icons"
_icon_job: threading.Thread | None = None


def _icon_key(name: str) -> str:
    return hashlib.sha1(name.casefold().encode()).hexdigest()[:16]


def apps_catalog() -> list[dict]:
    from . import tools
    names = tools.installed_apps()
    lnk = {}
    for stem, p in tools._start_menu():
        lnk.setdefault(stem, p)
    out = []
    for n in names:
        p = lnk.get(n.lower())
        cat = p.parent.name if p is not None and p.parent.name not in ("Programs", "Desktop", "Start Menu") else ""
        if p is not None and "Desktop" in p.parts:
            cat = cat or "Desktop"
        k = _icon_key(n)
        out.append({"name": n, "category": cat or ("Store app" if p is None else "Apps"), "icon": k if (_ICONS / f"{k}.png").exists() else "",
                    "path": str(p) if p is not None else ""})
    _start_icons(out)
    return out


def _start_icons(apps: list[dict]) -> None:
    """Extracts icons for shortcut apps once, in the background (Windows' own icon for each shortcut)."""
    global _icon_job
    todo = [a for a in apps if a["path"] and not a["icon"]]
    if not todo or (_icon_job and _icon_job.is_alive()):
        return
    _ICONS.mkdir(parents=True, exist_ok=True)

    def run():
        lines = "\n".join(f"{a['path']}|{_ICONS / (_icon_key(a['name']) + '.png')}" for a in todo[:400])
        lst = _ICONS / "todo.txt"
        lst.write_text(lines, encoding="utf-8")
        ps = ("Add-Type -AssemblyName System.Drawing; Get-Content -Encoding UTF8 '" + str(lst) + "' | ForEach-Object { "
              "$s,$d = $_ -split '\\|',2; try { $i=[System.Drawing.Icon]::ExtractAssociatedIcon($s); "
              "$b=$i.ToBitmap(); $b.Save($d,[System.Drawing.Imaging.ImageFormat]::Png); $b.Dispose(); $i.Dispose() } catch {} }")
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], timeout=180, creationflags=0x08000000,
                           capture_output=True)
        except Exception as e:
            log.warning("icon extraction failed: %s", e)
    _icon_job = threading.Thread(target=run, daemon=True, name="app-icons")
    _icon_job.start()


def icon_file(key: str) -> Path | None:
    if not re.fullmatch(r"[a-f0-9]{16}", key or ""):
        return None
    p = _ICONS / f"{key}.png"
    return p if p.exists() else None
