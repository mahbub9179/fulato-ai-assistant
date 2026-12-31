"""FULATO Screen Pilot Expert Skills: web research, Office/PDF generation & reading,
image/video/PDF media processing, clipboard & window control, hybrid Windows UI Automation,
local knowledge RAG, reminders/notes, PC diagnostics, and thread-safe session memory.

Zero external dependencies beyond FULATO's existing .venv packages.
"""
from __future__ import annotations

import base64
import ctypes
import html as html_mod
import ipaddress
import logging
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import requests

log = logging.getLogger("assistant.pilot_skills")


# ── Session Memory ───────────────────────────────────────────────────────────
class PilotMemory:
    """Thread-safe short-term working memory shared across Pilot calls & Coder."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.last_project_dir: str = ""
        self.last_files: list[str] = []
        self.last_url: str = ""
        self.last_app: str = ""
        self.recent_actions: list[str] = []

    def note_project(self, path: str) -> None:
        p = str(path or "").strip()
        if not p:
            return
        with self._lock:
            self.last_project_dir = p

    def note_file(self, path: str) -> None:
        p = str(path or "").strip()
        if not p:
            return
        with self._lock:
            self.last_files = [x for x in self.last_files if x != p][-9:] + [p]

    def note_url(self, url: str) -> None:
        u = str(url or "").strip()
        if u:
            with self._lock:
                self.last_url = u

    def note_app(self, app: str) -> None:
        a = str(app or "").strip()
        if a:
            with self._lock:
                self.last_app = a

    def note_action(self, summary: str) -> None:
        s = str(summary or "").strip()
        if not s:
            return
        with self._lock:
            self.recent_actions = (self.recent_actions + [s[:180]])[-12:]

    def context_snippet(self) -> str:
        with self._lock:
            lines: list[str] = []
            if self.last_project_dir:
                lines.append(f"Last project folder: {self.last_project_dir}")
            if self.last_files:
                lines.append("Recent files: " + ", ".join(Path(f).name for f in self.last_files[-5:]))
            if self.last_url:
                lines.append(f"Last URL: {self.last_url}")
            if self.last_app:
                lines.append(f"Last app: {self.last_app}")
            if self.recent_actions:
                lines.append("Recent actions:\n" + "\n".join(f"- {a}" for a in self.recent_actions[-5:]))
            return "\n".join(lines)

    def clear(self) -> None:
        with self._lock:
            self.last_project_dir = ""
            self.last_files = []
            self.last_url = ""
            self.last_app = ""
            self.recent_actions = []


memory = PilotMemory()


# ── Path & URL Safety Helpers ────────────────────────────────────────────────
def _is_protected_path(p: Path) -> bool:
    low = str(p.resolve()).lower()
    return low.startswith((r"c:\windows", r"c:\program files", r"c:\programdata"))


def _resolve_path(raw: str) -> Path:
    s = (raw or "").strip().strip('"').strip("'")
    if not s:
        return (Path.home() / "Desktop").resolve()
    p = Path(s).expanduser()
    if not p.is_absolute():
        low = s.lower()
        if low.startswith(("desktop/", "desktop\\", "downloads/", "downloads\\", "documents/", "documents\\")):
            p = Path.home() / s
        else:
            p = Path.home() / "Desktop" / s
    return p.resolve()


def _find_existing_file(raw: str) -> Path | None:
    s = (raw or "").strip().strip('"').strip("'")
    if not s:
        return None
    p = Path(s).expanduser()
    if p.is_file():
        return p.resolve()
    cand = _resolve_path(s)
    if cand.is_file():
        return cand
    name = Path(s).name
    for base in (Path.home() / "Desktop", Path.home() / "Downloads", Path.home() / "Documents"):
        if not base.is_dir():
            continue
        direct = base / name
        if direct.is_file():
            return direct.resolve()
        matches = [f for f in base.glob(f"*{name}*") if f.is_file()]
        if matches:
            return matches[0].resolve()
    return None


def _is_safe_public_url(url: str) -> bool:
    """Reject non-http(s), localhost, .local, private, loopback, link-local, multicast, or reserved IPs."""
    raw = (url or "").strip()
    try:
        parsed = urllib.parse.urlparse(raw)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False
    if host in ("localhost", "ip6-localhost", "ip6-loopback") or host.endswith(".local"):
        return False

    def _ip_blocked(addr: str) -> bool:
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return True
        return bool(
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        )

    # Literal IP check first
    try:
        ipaddress.ip_address(host)
        return not _ip_blocked(host)
    except ValueError:
        pass

    # Resolve DNS and ensure every returned address is public
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        ip_str = info[4][0]
        if _ip_blocked(ip_str):
            return False
    return True


def _safe_filename(title: str, default: str, ext: str) -> str:
    clean = re.sub(r'[\\/:*?"<>|]+', " ", (title or default).strip()).strip(". ")[:80] or default
    ext = ext if ext.startswith(".") else f".{ext}"
    if clean.lower().endswith(ext.lower()):
        return clean
    return f"{clean}{ext}"


def _open_if_wanted(path: Path, open_file: bool) -> None:
    if open_file and os.name == "nt":
        try:
            os.startfile(str(path))
        except OSError:
            pass


# ── 1. Web Research ──────────────────────────────────────────────────────────
class _VisibleTextParser(HTMLParser):
    _SKIP = {"script", "style", "noscript", "svg", "template"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP:
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False
        elif t in ("p", "div", "li", "h1", "h2", "h3", "h4", "br", "tr"):
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        txt = data.strip()
        if txt:
            self.text_parts.append(txt + " ")


def _extract_html_text(raw_html: str) -> tuple[str, str]:
    parser = _VisibleTextParser()
    try:
        parser.feed(raw_html)
        parser.close()
    except Exception:
        pass
    title = re.sub(r"\s+", " ", "".join(parser.title_parts)).strip()
    body = html_mod.unescape("".join(parser.text_parts))
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return title, body


def web_research(query: str = "", url: str = "") -> str:
    """Fetch visible text from a public URL (SSRF-guarded) or run grounded web search."""
    u = (url or "").strip()
    q = (query or "").strip()
    if u:
        if not _is_safe_public_url(u):
            return f"Blocked unsafe or private URL: {u}"
        try:
            r = requests.get(
                u,
                timeout=12,
                headers={"User-Agent": "FULATO/1.7 (Research Assistant)"},
            )
            if not r.ok:
                return f"URL fetch failed with HTTP {r.status_code}: {u}"
            ctype = (r.headers.get("content-type") or "").lower()
            if "html" in ctype or "<html" in r.text[:400].lower():
                title, text = _extract_html_text(r.text)
                out = (f"Title: {title}\nURL: {u}\n\n{text}" if title else f"URL: {u}\n\n{text}")
            else:
                out = f"URL: {u}\n\n{r.text}"
            memory.note_url(u)
            memory.note_action(f"Researched URL {u}")
            return out[:3200]
        except Exception as exc:
            return f"Could not fetch URL {u}: {exc}"

    if not q:
        return "Provide either a search query or a public URL."
    try:
        from . import tools as ft
        res = str(ft.web_answer(q) or "").strip()
        memory.note_action(f"Web searched: {q}")
        return res[:3200] if res else f"No results found for '{q}'."
    except Exception as exc:
        return f"Web search failed: {exc}"


# ── 2. Clipboard Tool ────────────────────────────────────────────────────────
def _win_clipboard_read() -> str:
    if os.name != "nt":
        return "Clipboard read is only supported on Windows."
    CF_UNICODETEXT = 13
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    if not user32.OpenClipboard(0):
        return "Could not open clipboard."
    try:
        h_data = user32.GetClipboardData(CF_UNICODETEXT)
        if not h_data:
            return "(clipboard is empty)"
        ptr = kernel32.GlobalLock(h_data)
        if not ptr:
            return "(clipboard unavailable)"
        try:
            return ctypes.wstring_at(ptr)[:4000]
        finally:
            kernel32.GlobalUnlock(h_data)
    finally:
        user32.CloseClipboard()


def _win_clipboard_write(text: str) -> bool:
    if os.name != "nt":
        return False
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    data = (text + "\0").encode("utf-16-le")
    if not user32.OpenClipboard(0):
        return False
    try:
        user32.EmptyClipboard()
        h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h_mem:
            return False
        ptr = kernel32.GlobalLock(h_mem)
        if not ptr:
            return False
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h_mem)
        user32.SetClipboardData(CF_UNICODETEXT, h_mem)
        return True
    finally:
        user32.CloseClipboard()


def clipboard_tool(action: str, text: str = "") -> str:
    act = (action or "read").strip().lower()
    if act == "read":
        return _win_clipboard_read()
    if act in ("write", "copy", "set"):
        ok = _win_clipboard_write(text or "")
        return f"Copied {len(text or '')} chars to clipboard." if ok else "Could not write to clipboard."
    if act == "paste":
        from .screen_pilot import _foreground_is_elevated
        if _foreground_is_elevated():
            return "Blocked by Windows UIPI: active window is running as Administrator."
        if text:
            if not _win_clipboard_write(text):
                return "Could not write to clipboard."
        import pyautogui
        time.sleep(0.03)
        pyautogui.hotkey("ctrl", "v")
        return "Pasted clipboard contents."
    return f"Unknown clipboard action: {action}. Use read, write, or paste."


# ── 3. Window Management & Snapping ──────────────────────────────────────────
def list_windows_tool() -> str:
    if os.name != "nt":
        return "Window listing is only supported on Windows."
    user32 = ctypes.windll.user32
    fg = user32.GetForegroundWindow()
    titles: list[str] = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def _cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            ln = user32.GetWindowTextLengthW(hwnd)
            if ln > 0:
                buf = ctypes.create_unicode_buffer(ln + 1)
                user32.GetWindowTextW(hwnd, buf, ln + 1)
                t = buf.value.strip()
                if t and t not in ("Program Manager", "Settings"):
                    mark = "[ACTIVE] " if hwnd == fg else ""
                    titles.append(f"{mark}{t}")
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    if not titles:
        return "No visible windows found."
    return "\n".join(titles[:30])


def snap_window_tool(title: str = "", layout: str = "left") -> str:
    if os.name != "nt":
        return "Window snapping is only supported on Windows."
    from .screen_pilot import _focus_windows_window
    import pyautogui

    lay = (layout or "left").strip().lower()
    if (title or "").strip():
        msg = _focus_windows_window(title.strip(), "maximize" if lay == "maximize" else "minimize" if lay == "minimize" else "focus")
        if msg.startswith("No open window"):
            return msg
        if lay in ("maximize", "minimize"):
            return msg
        time.sleep(0.12)
        memory.note_app(title.strip())
    if lay == "left":
        pyautogui.hotkey("win", "left")
        return f"Snapped {title or 'active window'} to the left half."
    if lay == "right":
        pyautogui.hotkey("win", "right")
        return f"Snapped {title or 'active window'} to the right half."
    if lay == "maximize":
        pyautogui.hotkey("win", "up")
        return f"Maximized {title or 'active window'}."
    if lay == "minimize":
        pyautogui.hotkey("win", "down")
        return f"Minimized {title or 'active window'}."
    if lay == "restore":
        pyautogui.hotkey("win", "down")
        return f"Restored {title or 'active window'}."
    return f"Unknown snap layout: {layout}. Use left, right, maximize, minimize, or restore."


# ── 4. Hybrid Windows UI Automation Inspector ────────────────────────────────
def inspect_ui_elements(max_elements: int = 40) -> str:
    """Enumerate visible interactive controls in the active Windows foreground window
    with exact normalized 0..1000 center coordinates. Silently returns '' on error/timeout."""
    if os.name != "nt":
        return ""
    limit = max(5, min(60, int(max_elements)))
    ps_script = f"""
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms | Out-Null
Add-Type -Namespace Win32 -Name Native -MemberDefinition '[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();'
$hwnd = [Win32.Native]::GetForegroundWindow()
if ($hwnd -eq [IntPtr]::Zero) {{ exit 0 }}
$root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
if (-not $root) {{ exit 0 }}
$scr = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$sw = [Math]::Max(1, $scr.Width)
$sh = [Math]::Max(1, $scr.Height)
$cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::IsOffscreenProperty, $false)
$items = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
$allowed = @('Button','Edit','Document','ListItem','MenuItem','TabItem','Hyperlink','CheckBox','ComboBox','TreeItem')
$count = 0
foreach ($el in $items) {{
  if ($count -ge {limit}) {{ break }}
  try {{
    $ct = $el.Current.ControlType.ProgrammaticName -replace '^ControlType\\.',''
    if ($allowed -notcontains $ct) {{ continue }}
    if (-not $el.Current.IsEnabled) {{ continue }}
    $name = ($el.Current.Name -replace '[\\r\\n]+',' ').Trim()
    if (-not $name) {{ continue }}
    if ($name.Length -gt 44) {{ $name = $name.Substring(0, 44) }}
    $r = $el.Current.BoundingRectangle
    if ($r.Width -lt 6 -or $r.Height -lt 6 -or [double]::IsInfinity($r.Left) -or [double]::IsInfinity($r.Top)) {{ continue }}
    $cx = [int][Math]::Round([Math]::Max(0, [Math]::Min(1000, (($r.Left + $r.Width / 2.0) / $sw) * 1000)))
    $cy = [int][Math]::Round([Math]::Max(0, [Math]::Min(1000, (($r.Top + $r.Height / 2.0) / $sh) * 1000)))
    "[$ct] `"$name`" @ ($cx, $cy)"
    $count++
  }} catch {{}}
}}
"""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            creationflags=flags,
            timeout=1.8,
        )
        return (r.stdout or "").strip()
    except Exception:
        return ""


# ── 5. Universal Document Reader ─────────────────────────────────────────────
def read_document_tool(path: str, max_chars: int = 4500) -> str:
    """Read text from PDF, DOCX, XLSX, PPTX, CSV, MD, JSON, or code files."""
    p = _find_existing_file(path)
    if not p:
        return f"Document not found: {path}"
    ext = p.suffix.lower()
    cap = max(200, min(20000, int(max_chars)))
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(p))
            chunks = []
            for idx, page in enumerate(reader.pages[:20], 1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    chunks.append(f"--- Page {idx} ---\n{txt}")
            out = "\n\n".join(chunks) or "(no extractable text in PDF)"
        elif ext == ".xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
            try:
                parts = []
                for sname in wb.sheetnames[:8]:
                    ws = wb[sname]
                    rows_txt = []
                    for row in ws.iter_rows(max_row=60, values_only=True):
                        if any(c is not None and str(c) != "" for c in row):
                            rows_txt.append(" | ".join("" if c is None else str(c) for c in row))
                    parts.append(f"=== Sheet: {sname} ===\n" + ("\n".join(rows_txt) or "(empty)"))
                out = "\n\n".join(parts)
            finally:
                wb.close()
        elif ext == ".pptx":
            from pptx import Presentation
            prs = Presentation(str(p))
            parts = []
            for idx, slide in enumerate(list(prs.slides)[:40], 1):
                texts = []
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        t = shape.text_frame.text.strip()
                        if t:
                            texts.append(t)
                parts.append(f"--- Slide {idx} ---\n" + ("\n".join(texts) or "(no text)"))
            out = "\n\n".join(parts)
        elif ext == ".docx":
            with zipfile.ZipFile(str(p), "r") as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            paras = []
            for para in root.findall(".//w:p", ns):
                runs = [t.text for t in para.findall(".//w:t", ns) if t.text]
                line = "".join(runs).strip()
                if line:
                    paras.append(line)
            out = "\n".join(paras) or "(empty DOCX)"
        else:
            out = p.read_text(encoding="utf-8", errors="replace") or "(empty file)"
    except Exception as exc:
        return f"Could not read {p.name}: {exc}"

    memory.note_file(str(p))
    memory.note_action(f"Read {p.name}")
    if len(out) > cap:
        return out[:cap] + f"\n\n[truncated at {cap} chars; total {len(out)}]"
    return out


# ── 6. Styled Excel Spreadsheet Creator ──────────────────────────────────────
def create_spreadsheet_tool(
    title: str,
    headers: list[str],
    rows: list[list[Any]],
    sheet_name: str = "Sheet1",
    folder: str = "",
    open_file: bool = True,
) -> str:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    dest_dir = _resolve_path(folder) if (folder or "").strip() else (Path.home() / "Desktop").resolve()
    if _is_protected_path(dest_dir):
        return f"Blocked writing to protected Windows system directory: {dest_dir}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    fname = _safe_filename(title, "Spreadsheet", ".xlsx")
    out_path = dest_dir / fname

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = (sheet_name or "Sheet1")[:31]

    hdr_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    hdr_font = Font(color="FFFFFF", bold=True, size=11)
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    hdr_align = Alignment(horizontal="left", vertical="center")

    clean_headers = [str(h) for h in (headers or [])]
    if clean_headers:
        for c_idx, h in enumerate(clean_headers, 1):
            cell = ws.cell(row=1, column=c_idx, value=h)
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = hdr_align
        ws.freeze_panes = "A2"
        start_row = 2
    else:
        start_row = 1

    for r_offset, row in enumerate(rows or []):
        r_idx = start_row + r_offset
        is_zebra = (r_offset % 2 == 1)
        for c_idx, val in enumerate(row if isinstance(row, (list, tuple)) else [row], 1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            if is_zebra:
                cell.fill = zebra_fill

    max_cols = max(len(clean_headers), max((len(r) for r in (rows or []) if isinstance(r, (list, tuple))), default=0))
    for c_idx in range(1, max_cols + 1):
        max_len = 10
        for r_idx in range(1, start_row + len(rows or [])):
            v = ws.cell(row=r_idx, column=c_idx).value
            if v is not None:
                s = str(v)
                max_len = max(max_len, len(s) + 3)
        ws.column_dimensions[get_column_letter(c_idx)].width = min(48, max_len)

    wb.save(str(out_path))
    memory.note_file(str(out_path))
    memory.note_action(f"Created spreadsheet {out_path.name}")
    _open_if_wanted(out_path, open_file)
    return f"Created Excel spreadsheet: {out_path} ({len(rows or [])} rows)"


# ── 7. 16:9 PowerPoint Presentation Creator ──────────────────────────────────
def create_presentation_tool(
    title: str,
    slides: list[dict[str, Any]],
    theme: str = "dark",
    folder: str = "",
    open_file: bool = True,
) -> str:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    dest_dir = _resolve_path(folder) if (folder or "").strip() else (Path.home() / "Desktop").resolve()
    if _is_protected_path(dest_dir):
        return f"Blocked writing to protected Windows system directory: {dest_dir}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    fname = _safe_filename(title, "Presentation", ".pptx")
    out_path = dest_dir / fname

    dark = (theme or "dark").strip().lower() != "light"
    bg_color = RGBColor(0x0F, 0x17, 0x2A) if dark else RGBColor(0xFF, 0xFF, 0xFF)
    fg_color = RGBColor(0xF8, 0xFA, 0xFC) if dark else RGBColor(0x0F, 0x17, 0x2A)
    muted_color = RGBColor(0x94, 0xA3, 0xB8) if dark else RGBColor(0x47, 0x55, 0x69)
    accent = RGBColor(0x38, 0xBD, 0xF8) if dark else RGBColor(0x25, 0x63, 0xEB)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    def _paint_bg(slide) -> None:
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = bg_color
        bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(0.12))  # MSO_SHAPE.RECTANGLE = 1
        bar.fill.solid()
        bar.fill.fore_color.rgb = accent
        bar.line.fill.background()

    # Cover slide
    cover = prs.slides.add_slide(blank)
    _paint_bg(cover)
    tb = cover.shapes.add_textbox(Inches(1.0), Inches(2.5), Inches(11.3), Inches(1.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = (title or "Presentation").strip()
    p.font.size = Pt(44)
    p.font.bold = True
    p.font.color.rgb = fg_color
    p.alignment = PP_ALIGN.LEFT

    sub = cover.shapes.add_textbox(Inches(1.0), Inches(4.3), Inches(10.0), Inches(0.8))
    sf = sub.text_frame
    sp = sf.paragraphs[0]
    sp.text = "Prepared with FULATO"
    sp.font.size = Pt(18)
    sp.font.color.rgb = accent

    # Content slides
    for item in (slides or []):
        if not isinstance(item, dict):
            continue
        sl = prs.slides.add_slide(blank)
        _paint_bg(sl)
        s_title = str(item.get("title") or "").strip()
        if s_title:
            ht = sl.shapes.add_textbox(Inches(0.9), Inches(0.65), Inches(11.5), Inches(0.9))
            hf = ht.text_frame
            hf.word_wrap = True
            hp = hf.paragraphs[0]
            hp.text = s_title
            hp.font.size = Pt(30)
            hp.font.bold = True
            hp.font.color.rgb = fg_color

        bullets = item.get("bullets") or []
        body = str(item.get("body") or "").strip()
        if isinstance(bullets, str):
            bullets = [b.strip() for b in bullets.splitlines() if b.strip()]
        ct = sl.shapes.add_textbox(Inches(0.95), Inches(1.85), Inches(11.4), Inches(4.9))
        cf = ct.text_frame
        cf.word_wrap = True
        if bullets:
            for idx, b in enumerate(bullets):
                bp = cf.paragraphs[0] if idx == 0 else cf.add_paragraph()
                bp.text = f"•  {str(b).strip()}"
                bp.font.size = Pt(20)
                bp.font.color.rgb = fg_color
                bp.space_after = Pt(14)
        elif body:
            bp = cf.paragraphs[0]
            bp.text = body
            bp.font.size = Pt(19)
            bp.font.color.rgb = muted_color
            bp.space_after = Pt(10)

        notes = str(item.get("notes") or "").strip()
        if notes:
            sl.notes_slide.notes_text_frame.text = notes

    prs.save(str(out_path))
    memory.note_file(str(out_path))
    memory.note_action(f"Created presentation {out_path.name}")
    _open_if_wanted(out_path, open_file)
    return f"Created PowerPoint deck: {out_path} ({len(prs.slides)} slides)"


# ── 8. Image / Video / PDF Media Processor ───────────────────────────────────
def process_media_tool(
    action: str,
    path: str,
    output_name: str = "",
    params: dict[str, Any] | None = None,
    open_file: bool = True,
) -> str:
    act = (action or "").strip().lower()
    opts = params if isinstance(params, dict) else {}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    if act == "merge_pdf":
        raw_list = opts.get("paths")
        if isinstance(raw_list, list):
            paths_raw = [str(x) for x in raw_list if str(x).strip()]
        else:
            paths_raw = [x.strip() for x in str(path or "").split(",") if x.strip()]
        if len(paths_raw) < 2:
            return "merge_pdf needs at least 2 PDF paths."
        resolved: list[Path] = []
        for rp in paths_raw:
            found = _find_existing_file(rp)
            if not found:
                return f"PDF not found: {rp}"
            resolved.append(found)
        out_dir = resolved[0].parent
        if _is_protected_path(out_dir):
            return f"Blocked writing to protected Windows system directory: {out_dir}"
        out_path = out_dir / _safe_filename(output_name or "merged", "merged", ".pdf")
        from pypdf import PdfWriter
        writer = PdfWriter()
        for pdf_p in resolved:
            writer.append(str(pdf_p))
        with open(out_path, "wb") as f:
            writer.write(f)
        writer.close()
        memory.note_file(str(out_path))
        memory.note_action(f"Merged {len(resolved)} PDFs -> {out_path.name}")
        _open_if_wanted(out_path, open_file)
        return f"Merged {len(resolved)} PDFs into: {out_path}"

    src = _find_existing_file(path)
    if not src:
        return f"Input file not found: {path}"
    if _is_protected_path(src.parent):
        return f"Blocked modifying protected Windows system directory: {src.parent}"

    if act == "split_pdf":
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(str(src))
        total = len(reader.pages)
        start_p = max(1, int(opts.get("start_page") or 1))
        end_p = min(total, int(opts.get("end_page") or total))
        if start_p > end_p:
            return f"Invalid page range {start_p}-{end_p} (document has {total} pages)."
        writer = PdfWriter()
        for idx in range(start_p - 1, end_p):
            writer.add_page(reader.pages[idx])
        out_path = src.parent / _safe_filename(output_name or f"{src.stem}_p{start_p}-{end_p}", f"{src.stem}_split", ".pdf")
        with open(out_path, "wb") as f:
            writer.write(f)
        writer.close()
        memory.note_file(str(out_path))
        memory.note_action(f"Split PDF pages {start_p}-{end_p} -> {out_path.name}")
        _open_if_wanted(out_path, open_file)
        return f"Split PDF pages {start_p}-{end_p} into: {out_path}"

    if act == "remove_bg":
        from . import picture_ask
        b64 = base64.b64encode(src.read_bytes()).decode("ascii")
        out_b64 = picture_ask.cut(b64, color=str(opts.get("bg_color") or ""))
        out_path = src.parent / _safe_filename(output_name or f"{src.stem}_nobg", f"{src.stem}_nobg", ".png")
        out_path.write_bytes(base64.b64decode(out_b64.split(",", 1)[-1]))
        memory.note_file(str(out_path))
        memory.note_action(f"Removed background -> {out_path.name}")
        _open_if_wanted(out_path, open_file)
        return f"Saved background-removed image: {out_path}"

    if act in ("convert", "resize", "compress"):
        from PIL import Image
        img = Image.open(str(src))
        if act == "resize":
            w = int(opts.get("width") or 0)
            h = int(opts.get("height") or 0)
            if w <= 0 and h <= 0:
                return "resize needs width and/or height in params."
            ow, oh = img.size
            if w > 0 and h <= 0:
                h = max(1, int(round(oh * (w / ow))))
            elif h > 0 and w <= 0:
                w = max(1, int(round(ow * (h / oh))))
            img = img.resize((w, h), Image.Resampling.LANCZOS)
            fmt_ext = src.suffix.lower() or ".png"
            out_path = src.parent / _safe_filename(output_name or f"{src.stem}_{w}x{h}", f"{src.stem}_resized", fmt_ext)
            save_kw: dict[str, Any] = {}
        elif act == "convert":
            target_fmt = str(opts.get("format") or "webp").strip().lower().lstrip(".")
            if target_fmt == "jpg":
                target_fmt = "jpeg"
            fmt_ext = ".jpg" if target_fmt == "jpeg" else f".{target_fmt}"
            out_path = src.parent / _safe_filename(output_name or src.stem, src.stem, fmt_ext)
            if target_fmt in ("jpeg", "jpg") and img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            save_kw = {"format": target_fmt.upper(), "quality": int(opts.get("quality") or 88)} if target_fmt in ("jpeg", "webp") else {"format": target_fmt.upper()}
        else:  # compress
            q = max(15, min(95, int(opts.get("quality") or 78)))
            target_fmt = "webp" if src.suffix.lower() == ".webp" else "jpeg"
            fmt_ext = ".webp" if target_fmt == "webp" else ".jpg"
            if target_fmt == "jpeg" and img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            out_path = src.parent / _safe_filename(output_name or f"{src.stem}_compressed", f"{src.stem}_compressed", fmt_ext)
            save_kw = {"format": target_fmt.upper(), "quality": q, "optimize": True}
        img.save(str(out_path), **save_kw)
        img.close()
        memory.note_file(str(out_path))
        memory.note_action(f"{act} image -> {out_path.name}")
        _open_if_wanted(out_path, open_file)
        return f"Saved processed image: {out_path} ({out_path.stat().st_size // 1024} KB)"

    if act in ("extract_audio", "trim_video", "compress_video", "video_to_gif"):
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return "ffmpeg is not installed or not on PATH."
        if act == "extract_audio":
            out_path = src.parent / _safe_filename(output_name or f"{src.stem}_audio", f"{src.stem}_audio", ".mp3")
            cmd = [ffmpeg, "-y", "-i", str(src), "-vn", "-q:a", "2", str(out_path)]
        elif act == "trim_video":
            start = str(opts.get("start") or "0")
            dur = opts.get("duration")
            end = opts.get("end")
            out_path = src.parent / _safe_filename(output_name or f"{src.stem}_trim", f"{src.stem}_trim", src.suffix or ".mp4")
            cmd = [ffmpeg, "-y", "-ss", start, "-i", str(src)]
            if dur:
                cmd += ["-t", str(dur)]
            elif end:
                cmd += ["-to", str(end)]
            cmd += ["-c", "copy", str(out_path)]
        elif act == "compress_video":
            out_path = src.parent / _safe_filename(output_name or f"{src.stem}_small", f"{src.stem}_small", ".mp4")
            cmd = [ffmpeg, "-y", "-i", str(src), "-vcodec", "libx264", "-crf", "28", "-preset", "fast", "-acodec", "aac", str(out_path)]
        else:  # video_to_gif
            dur = str(opts.get("duration") or "10")
            out_path = src.parent / _safe_filename(output_name or src.stem, src.stem, ".gif")
            cmd = [ffmpeg, "-y", "-i", str(src), "-t", dur, "-vf", "fps=12,scale=480:-1:flags=lanczos", str(out_path)]
        r = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags, timeout=120)
        if r.returncode != 0 or not out_path.is_file():
            return f"ffmpeg {act} failed: {(r.stderr or '')[-240:]}"
        memory.note_file(str(out_path))
        memory.note_action(f"{act} -> {out_path.name}")
        _open_if_wanted(out_path, open_file)
        return f"Saved {out_path} ({out_path.stat().st_size // 1024} KB)"

    return f"Unknown media action: {action}"


# ── 9. Reminders, Alarms, Scheduled Tasks & Notes ────────────────────────────
def schedule_and_notes_tool(action: str, text: str = "", when: str = "", repeat: str = "none") -> str:
    from . import planner

    act = (action or "").strip().lower()
    if act == "remind":
        if not text.strip():
            return "Reminder text is required."
        return str(planner.set_reminder(when or "in 10 minutes", text.strip(), repeat or "none"))
    if act == "alarm":
        return str(planner.set_alarm(when or "in 10 minutes", text.strip(), repeat or "none"))
    if act in ("schedule_task", "task"):
        if not text.strip():
            return "Task description is required."
        return str(planner.schedule_task(when or "in 10 minutes", text.strip(), repeat or "none"))
    if act in ("add_note", "note"):
        if not text.strip():
            return "Note text is required."
        return str(planner.add_note(text.strip()))
    if act == "list":
        waiting = [i for i in planner.mine() if i.get("status") == "waiting"][:5]
        notes = planner.notes()[-5:][::-1]
        lines = []
        if waiting:
            lines.append("Upcoming:")
            for i in waiting:
                tstr = time.strftime("%b %d %I:%M %p", time.localtime(i.get("at", 0)))
                lines.append(f"- [{i.get('kind', 'remind')}] {i.get('text', '')} ({tstr})")
        else:
            lines.append("Upcoming: none.")
        if notes:
            lines.append("Latest notes:")
            for n in notes:
                lines.append(f"- {n.get('text', '')}")
        else:
            lines.append("Latest notes: none.")
        return "\n".join(lines)
    return f"Unknown schedule/notes action: {action}. Use remind, alarm, schedule_task, add_note, or list."


# ── 10. Local Knowledge Search (RAG) ─────────────────────────────────────────
def search_knowledge_tool(query: str) -> str:
    q = (query or "").strip()
    if not q:
        return "Provide a query to search your documents."
    try:
        from . import knowledge
        res = str(knowledge.search_my_documents(q) or "").strip()
        return res[:3000] if res else f"No matching notes/documents found for '{q}'."
    except Exception as exc:
        return f"Knowledge search failed: {exc}"


# ── 11. PC Hardware & Performance Diagnostics ────────────────────────────────
def pc_diagnostics_tool() -> str:
    import psutil

    cpu = psutil.cpu_percent(interval=0.2)
    vm = psutil.virtual_memory()
    disk_root = "C:\\" if os.name == "nt" else "/"
    dk = psutil.disk_usage(disk_root)
    parts = [
        f"CPU: {cpu:.0f}%",
        f"RAM: {vm.percent:.0f}% ({vm.used / 1e9:.1f}/{vm.total / 1e9:.1f} GB)",
        f"Disk ({disk_root}): {dk.percent:.0f}% ({dk.free / 1e9:.1f} GB free)",
    ]
    try:
        batt = psutil.sensors_battery()
        if batt is not None:
            parts.append(f"Battery: {batt.percent:.0f}% ({'charging' if batt.power_plugged else 'on battery'})")
    except Exception:
        pass

    # Optional NVIDIA GPU check
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            r = subprocess.run(
                [smi, "--query-gpu=name,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, creationflags=flags, timeout=3,
            )
            if r.returncode == 0 and r.stdout.strip():
                g_name, g_util, m_used, m_total = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")[:4]]
                parts.append(f"GPU ({g_name}): {g_util}% util, VRAM {m_used}/{m_total} MB")
        except Exception:
            pass

    # Top 3 memory-consuming processes
    procs = []
    for pr in psutil.process_iter(["name", "memory_info"]):
        try:
            mem = pr.info["memory_info"].rss if pr.info.get("memory_info") else 0
            if mem > 0:
                procs.append((mem, pr.info.get("name") or "?"))
        except Exception:
            continue
    procs.sort(reverse=True)
    if procs:
        top3 = ", ".join(f"{name} ({mem / 1e6:.0f} MB)" for mem, name in procs[:3])
        parts.append(f"Top RAM apps: {top3}")
    return " | ".join(parts)


# ── 12. Build-Your-Own-X Engineering Blueprints & 383 Curated Guides ─────────
def build_x_lookup_tool(
    query: str = "",
    topic: str = "",
    language: str = "",
    category: str = "",
    mode: str = "blueprint",
) -> str:
    """Query the bundled CC0 build-your-own-x knowledge base (31 systems, 383 guides)."""
    from . import build_x

    m = (mode or "blueprint").strip().lower()
    q = (query or "").strip()
    t = (topic or "").strip()
    lang = (language or "").strip()
    cat = (category or "").strip()

    if m == "categories" or (not q and not t and not cat and not lang):
        return build_x.format_categories()
    if m == "search" or (q and not t):
        return build_x.format_search(query=q, language=lang, category=cat, limit=12)
    return build_x.format_blueprint(topic=t or q or cat, language=lang, max_refs=10)


# ── 13. Live User App Plugins (Google Workspace, GitHub, Notion, Slack, Telegram) ─
def use_plugin_tool(plugin: str, action: str, params: dict | str | None = None) -> str:
    """Execute a live plugin action under the active signed-in user's sealed credentials."""
    from . import connectors, tools as _tools
    uid = _tools.who()["uid"] or "owner"
    if not str(plugin or "").strip() or str(action or "").strip().lower() == "list":
        return _tools.list_connected_plugins()
    p: dict = {}
    if isinstance(params, dict):
        p = params
    elif isinstance(params, str) and params.strip():
        try:
            loaded = json.loads(params)
            if isinstance(loaded, dict):
                p = loaded
        except Exception:
            return "Error: params must be a valid JSON object."
    try:
        res = connectors.execute_action(uid, str(plugin), str(action), p)
        return json.dumps(res, ensure_ascii=False)[:4000]
    except ValueError as exc:
        return f"Plugin error: {exc}"
