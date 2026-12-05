"""Create and edit Office files and PDFs (Documents workspace, chat and Autopilot).

Everything is written from simple Markdown, which small local models write far more reliably than JSON:
  # Heading / ## Heading      headings (in PowerPoint every "#" starts a new slide)
  - item  /  1. item          bullets (indent two spaces for a sub-point)
  | a | b |                   tables (in Excel: the sheet's rows; "## Name" starts a new sheet)
  > text                      PowerPoint: speaker notes for the slide
Edits never change the original: they are saved as a new file next to it, with a list of what was applied.
"""
from __future__ import annotations

import html
import io
import json
import re
import time
import zipfile
from pathlib import Path

from . import workspace as ws

KINDS = {"xlsx": "Excel workbook", "pptx": "PowerPoint presentation", "docx": "Word document", "pdf": "PDF"}


# ── Markdown → blocks ─────────────────────────────────────────────────────────
def blocks(md: str) -> list[dict]:
    """[{"t": "h", "level", "text"} | {"t": "p", "text"} | {"t": "li", "level", "text", "num"} |
        {"t": "table", "rows": [[...]]} | {"t": "note", "text"}]"""
    out, table = [], None
    for raw in (md or "").replace("\r", "").split("\n"):
        line = raw.rstrip()
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and len(s) > 1:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue  # the |---| line under a header
            if table is None:
                table = {"t": "table", "rows": []}
                out.append(table)
            table["rows"].append(cells)
            continue
        table = None
        if not s or s in ("---", "***"):
            continue
        if m := re.match(r"^(#{1,6})\s+(.*)", s):
            out.append({"t": "h", "level": len(m.group(1)), "text": m.group(2).strip()})
        elif m := re.match(r"^([-*•]|\d+[.)])\s+(.*)", s):
            indent = len(line) - len(line.lstrip())
            out.append({"t": "li", "level": min(indent // 2, 3), "text": m.group(2).strip(), "num": m.group(1)[0].isdigit()})
        elif s.startswith(">"):
            out.append({"t": "note", "text": s.lstrip("> ").strip()})
        else:
            out.append({"t": "p", "text": s})
    return out


def _plain(t: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*|__(.+?)__|\*(.+?)\*|`(.+?)`", lambda m: next(g for g in m.groups() if g), t or "")


def _inline_html(t: str) -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", t)


def to_html(md: str) -> str:
    parts, open_list = [], None
    for b in blocks(md):
        kind = ("ol" if b.get("num") else "ul") if b["t"] == "li" else None
        if open_list and kind != open_list:
            parts.append(f"</{open_list}>")
            open_list = None
        if kind and not open_list:
            parts.append(f"<{kind}>")
            open_list = kind
        if b["t"] == "h":
            n = min(b["level"], 3)
            parts.append(f"<h{n}>{_inline_html(b['text'])}</h{n}>")
        elif b["t"] == "li":
            parts.append(f"<li>{_inline_html(b['text'])}</li>")
        elif b["t"] == "table":
            head, *rest = b["rows"]
            parts.append("<table><tr>" + "".join(f"<th>{_inline_html(c)}</th>" for c in head) + "</tr>"
                         + "".join("<tr>" + "".join(f"<td>{_inline_html(c)}</td>" for c in r) + "</tr>" for r in rest)
                         + "</table>")
        elif b["t"] in ("p", "note"):
            parts.append(f"<p>{_inline_html(b['text'])}</p>")
    if open_list:
        parts.append(f"</{open_list}>")
    return "".join(parts)


def _value(c: str):
    """A spreadsheet cell: formulas stay formulas, numbers become numbers (1,234.5 / 12% / ৳500 too)."""
    c = _plain(c).strip()
    if c.startswith("="):
        return c
    n = re.sub(r"[,\s]", "", c)
    m = re.fullmatch(r"([$€£৳₹]?)(-?\d+(?:\.\d+)?)(%?)", n)
    if m:
        v = float(m.group(2))
        v = v / 100 if m.group(3) else v
        return int(v) if v.is_integer() and not m.group(3) else v
    return c


# ── builders ──────────────────────────────────────────────────────────────────
def build_xlsx(title: str, md: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    sheet, name = None, title or "Sheet1"
    thin = Side(style="thin", color="D0D7E2")
    for b in blocks(md):
        if b["t"] == "h":
            name = b["text"]
            sheet = None
        elif b["t"] == "table":
            if sheet is None:
                sheet = wb.create_sheet(_sheet_name(name, wb))
                head = True
            for r in b["rows"]:
                sheet.append([_value(c) for c in r])
                if head:
                    for cell in sheet[sheet.max_row]:
                        cell.font = Font(bold=True, color="FFFFFF")
                        cell.fill = PatternFill("solid", fgColor="2F5597")
                        cell.alignment = Alignment(vertical="center")
                    sheet.freeze_panes = f"A{sheet.max_row + 1}"
                    head = False
        elif b["t"] in ("p", "li") and sheet is None and wb.sheetnames == []:
            pass  # text before any table is ignored; the AI's notes are not data
    if not wb.sheetnames:
        raise ValueError("There was no table to put in the workbook. Write the data as a table: | Column | Column |")
    for sh in wb.worksheets:
        widths = {}
        for row in sh.iter_rows():
            for cell in row:
                cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
                if isinstance(cell.value, float) and cell.number_format == "General":
                    cell.number_format = "#,##0.00"
                widths[cell.column] = max(widths.get(cell.column, 0), len(str(cell.value or "")))
        for col, w in widths.items():
            sh.column_dimensions[get_column_letter(col)].width = min(max(10, w + 2), 60)
        if sh.max_row > 1:
            sh.auto_filter.ref = sh.dimensions
    buf = io.BytesIO()
    wb.properties.title, wb.properties.creator = title, "FULATO"
    wb.save(buf)
    return buf.getvalue()


def _sheet_name(name: str, wb) -> str:
    base = re.sub(r"[\[\]:*?/\\]", " ", _plain(name)).strip()[:28] or "Sheet"
    n, out = 1, base
    while out in wb.sheetnames:
        n += 1
        out = f"{base[:25]} {n}"
    return out


def build_pptx(title: str, md: str) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Emu, Pt
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)  # 16:9
    W, H = prs.slide_width, prs.slide_height
    dark, accent, light = RGBColor(0x14, 0x1C, 0x2B), RGBColor(0x2F, 0x8C, 0xFF), RGBColor(0xF4, 0xF6, 0xFA)
    slides, cur = [], None
    for b in blocks(md):
        if b["t"] == "h" and (b["level"] <= 2 or cur is None):
            cur = {"title": _plain(b["text"]), "items": [], "notes": [], "table": None}
            slides.append(cur)
            continue
        if cur is None:
            cur = {"title": title, "items": [], "notes": [], "table": None}
            slides.append(cur)
        if b["t"] == "note":
            cur["notes"].append(b["text"])
        elif b["t"] == "table":
            cur["table"] = b["rows"]
        elif b["t"] == "h":
            cur["items"].append((0, _plain(b["text"]), True))
        else:
            cur["items"].append((b.get("level", 0), _plain(b["text"]), False))
    if not slides:
        raise ValueError("There was nothing to put on slides. Start each slide with a heading line: # Slide title")
    if slides[0]["items"] or slides[0]["table"]:
        slides.insert(0, {"title": title, "items": [], "notes": [], "table": None})  # a proper title slide first

    def bg(slide, color):
        f = slide.background.fill
        f.solid()
        f.fore_color.rgb = color

    def text(slide, x, y, w, h, s, size, color, bold=False):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = s
        p.font.size, p.font.bold, p.font.color.rgb, p.font.name = Pt(size), bold, color, "Segoe UI"
        return tf

    blank = prs.slide_layouts[6]
    for i, s in enumerate(slides):
        slide = prs.slides.add_slide(blank)
        if i == 0 and not s["items"] and not s["table"]:
            bg(slide, dark)
            bar = slide.shapes.add_shape(1, Emu(914400), Emu(3200400), Emu(1371600), Emu(54864))
            bar.fill.solid()
            bar.fill.fore_color.rgb = accent
            bar.line.fill.background()
            text(slide, Emu(914400), Emu(1600200), W - Emu(1828800), Emu(1463040), s["title"], 40, light, True)
            if s["notes"]:  # a '> line' under the first heading is the subtitle
                text(slide, Emu(914400), Emu(3474720), W - Emu(1828800), Emu(731520), s["notes"][0], 18,
                     RGBColor(0xB8, 0xC4, 0xD6))
        else:
            bg(slide, light)
            band = slide.shapes.add_shape(1, 0, 0, W, Emu(1097280))
            band.fill.solid()
            band.fill.fore_color.rgb = dark
            band.line.fill.background()
            text(slide, Emu(609600), Emu(237744), W - Emu(1219200), Emu(731520), s["title"], 28, light, True)
            top = Emu(1371600)
            if s["items"]:
                box = slide.shapes.add_textbox(Emu(685800), top, W - Emu(1371600), H - top - Emu(457200))
                tf = box.text_frame
                tf.word_wrap = True
                for j, (lvl, t, sub) in enumerate(s["items"]):
                    p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
                    p.text = ("" if sub else "•  " if lvl == 0 else "–  ") + t
                    p.level = lvl
                    p.font.size = Pt(22 if sub else max(14, 20 - 2 * lvl))
                    p.font.bold = sub
                    p.font.name = "Segoe UI"
                    p.font.color.rgb = accent if sub else dark
                    p.space_after = Pt(8)
            if s["table"]:
                rows = s["table"]
                cols = max(len(r) for r in rows)
                y = top if not s["items"] else H - Emu(457200) - Emu(370840) * len(rows)
                shape = slide.shapes.add_table(len(rows), cols, Emu(685800), max(y, top), W - Emu(1371600),
                                               Emu(370840) * len(rows))
                for r, row in enumerate(rows):
                    for c in range(cols):
                        cell = shape.table.cell(r, c)
                        cell.text = _plain(row[c]) if c < len(row) else ""
                        for p in cell.text_frame.paragraphs:
                            p.font.size = Pt(14)
        if s["notes"] and not (i == 0 and not s["items"]):
            slide.notes_slide.notes_text_frame.text = "\n".join(s["notes"])
    prs.core_properties.title, prs.core_properties.author = title, "FULATO"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def build_docx(title: str, md: str) -> bytes:
    body = to_html(md)
    if not re.match(r"\s*<h1>", body):
        body = f"<h1>{html.escape(title)}</h1>" + body
    return ws.html_to_docx(body, title)


PDF_CSS = ("@page{size:A4;margin:18mm 16mm}body{font:11.5pt/1.55 'Segoe UI','Nirmala UI',system-ui,sans-serif;"
           "color:#1c2330}h1{font-size:22pt;margin:0 0 10pt;color:#14243f}h2{font-size:15pt;margin:16pt 0 6pt;"
           "color:#1f3c6b}h3{font-size:12.5pt;margin:12pt 0 4pt}table{border-collapse:collapse;width:100%;margin:8pt 0}"
           "th{background:#2f5597;color:#fff;text-align:left}td,th{border:1px solid #c9d2e0;padding:5pt 7pt;"
           "font-size:10.5pt}tr:nth-child(even) td{background:#f3f6fb}li{margin:2pt 0}")


def build_pdf(title: str, md: str) -> bytes:
    """A real PDF, laid out by the Chromium engine that Playwright installed (Bangla text renders correctly)."""
    from playwright.sync_api import sync_playwright
    body = to_html(md)
    if not re.match(r"\s*<h1>", body):
        body = f"<h1>{html.escape(title)}</h1>" + body
    page_html = (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
                 f"<style>{PDF_CSS}</style></head><body>{body}</body></html>")
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_page()
            pg.set_content(page_html, wait_until="load")
            return pg.pdf(format="A4", print_background=True, display_header_footer=True,
                          header_template="<span></span>",
                          footer_template="<div style='font-size:8pt;color:#8792a2;width:100%;text-align:center'>"
                                          "<span class='pageNumber'></span> / <span class='totalPages'></span></div>",
                          margin={"top": "16mm", "bottom": "16mm", "left": "14mm", "right": "14mm"})
        finally:
            b.close()


BUILD = {"xlsx": build_xlsx, "pptx": build_pptx, "docx": build_docx, "pdf": build_pdf}


def _file_name(title: str, kind: str) -> str:
    return (re.sub(r'[\\/:*?"<>|\r\n]+', " ", _plain(title)).strip()[:80] or "Document") + "." + kind


def create(uid: str, kind: str, title: str, md: str) -> dict:
    if kind not in BUILD:
        raise ValueError("Choose Excel, PowerPoint, Word or PDF.")
    data = BUILD[kind](title.strip() or "Document", md)
    meta = ws.add_file(uid, _file_name(title, kind), data)
    return meta


# ── AI: write the content, then build the file ────────────────────────────────
GUIDE = {
    "xlsx": "Write the workbook as Markdown tables. Start each sheet with '## Sheet name' and then one table whose "
            "first row is the column headers. Use plain numbers in number cells (no units inside the number; put the "
            "unit in the header). Use Excel formulas like =SUM(B2:B6) where totals or calculations belong; rows and "
            "columns are counted like Excel (the header is row 1, column A is the first column).",
    "pptx": "Write the presentation as Markdown. Start every slide with '# Slide title'. Under it write 3 to 6 short "
            "bullet points ('- point', indent two spaces for a sub-point). A slide may have one small table. Add the "
            "speaker's notes for a slide on lines starting with '> '. Make 5 to 10 slides unless told otherwise.",
    "docx": "Write the document as Markdown: '# Title', '## Section' headings, paragraphs, '- ' bullets, '1. ' "
            "numbered steps and | tables | where they help.",
    "pdf": "Write the document as Markdown: '# Title', '## Section' headings, paragraphs, '- ' bullets, '1. ' "
           "numbered steps and | tables | where they help.",
}


def _model_text(asst, use: str, msgs: list, as_json: bool, lock: bool) -> str:
    from . import providers

    def go():
        if use.startswith("api:"):
            return providers.chat(use, msgs, [], temperature=0.2).message.content or ""
        return asst.brain.client.chat(model=use, messages=msgs, think=False, keep_alive="30m",
                                      **({"format": "json"} if as_json else {}),
                                      options={"temperature": 0.2, "num_ctx": 16384}).message.content or ""
    if lock:
        with asst._lock:
            text = go()
    else:
        text = go()
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def ai_create(asst, uid: str, kind: str, prompt: str, model: str = "auto", context: str = "", online: bool = True) -> dict:
    if kind not in BUILD:
        raise ValueError("Choose Excel, PowerPoint, Word or PDF.")
    if len(prompt.strip()) < 3:
        raise ValueError("Describe what the file should contain.")
    use, _ = ws.pick_model(model, asst.brain.model, False, online)
    t = time.time()
    msgs = [{"role": "system", "content": f"You are FULATO and you write the content of a {KINDS[kind]}. "
             + GUIDE[kind] + " First line: '# ' and a short title for the whole file. Write in the language of the "
             "request. Never invent real-world facts (statistics, prices of named companies, quotes, sources, news); "
             "use the request and the given material for those, and a clear placeholder like [name] where a personal "
             "detail is missing. For drafts, templates, plans and examples the user asks for (a budget, a schedule), "
             "use sensible example numbers so the file works, and say in a short note that they are examples. "
             "Reply with only the "
             "Markdown, no explanation and no code fences."},
            {"role": "user", "content": ("MATERIAL TO USE:\n" + context[:20000] + "\n\n" if context else "")
             + "REQUEST:\n" + prompt.strip()}]
    md = _model_text(asst, use, msgs, False, True)
    md = re.sub(r"^```\w*\n|\n```\s*$", "", md.strip())
    first = next((b for b in blocks(md) if b["t"] == "h"), None)
    title = _plain(first["text"]) if first else prompt.strip()[:60]
    if kind == "xlsx" and first and first["level"] == 1:
        md = md.replace(md.split("\n", 1)[0], "", 1)  # the file title is not a sheet name
    meta = create(uid, kind, title, md)
    return {"file": meta, "markdown": md, "model": use, "ms": int((time.time() - t) * 1000)}


# ── edits: always into a new file ─────────────────────────────────────────────
def _edited_name(name: str) -> str:
    p = Path(name)
    stem = re.sub(r" \(edited( \d+)?\)$", "", p.stem)
    return f"{stem} (edited){p.suffix}"


def _pages(spec, total: int) -> list[int]:
    """1-based page numbers from [1, 3] or "1-3, 5"; checked against the page count."""
    if isinstance(spec, (int, float)):
        spec = [int(spec)]
    if isinstance(spec, str):
        out = []
        for part in re.split(r"[,\s]+", spec.strip()):
            if m := re.fullmatch(r"(\d+)-(\d+)", part):
                out += list(range(int(m.group(1)), int(m.group(2)) + 1))
            elif part.isdigit():
                out.append(int(part))
        spec = out
    pages = [int(x) for x in spec or []]
    if not pages or any(not 1 <= x <= total for x in pages):
        raise ValueError(f"page numbers must be between 1 and {total}")
    return pages


def edit_xlsx(p: Path, ops: list) -> tuple[bytes, list, list]:
    from openpyxl import load_workbook
    wb = load_workbook(p)
    done, skipped = [], []

    def sheet(name):
        if not name:
            return wb.active
        if name not in wb.sheetnames:
            raise ValueError(f"there is no sheet named '{name}' (sheets: {', '.join(wb.sheetnames)})")
        return wb[name]
    for op in ops:
        try:
            k = op.get("op")
            if k == "set":
                sh = sheet(op.get("sheet"))
                cell = str(op["cell"]).upper()
                if not re.fullmatch(r"[A-Z]{1,3}[1-9]\d{0,6}", cell):
                    raise ValueError(f"'{cell}' is not a cell address like B4")
                val = _value(str(op.get("value", ""))) if isinstance(op.get("value"), str) else op.get("value")
                if isinstance(val, str) and val.startswith("=") and _refers_to(val, cell):
                    raise ValueError(f"the formula {val} would include its own cell {cell} (a circular reference)")
                sh[cell] = val
                done.append(f"{sh.title}!{cell} = {op.get('value')}")
            elif k == "append":
                sh = sheet(op.get("sheet"))
                sh.append(_row(op.get("values")))
                done.append(f"{sh.title}: added row {sh.max_row}")
            elif k == "insert_row":
                sh = sheet(op.get("sheet"))
                row = int(op["row"])
                if not 2 <= row <= sh.max_row + 1:
                    raise ValueError(f"row {row} is outside the sheet (2 to {sh.max_row + 1})")
                sh.insert_rows(row)
                for line in sh.iter_rows():  # openpyxl does not move formula references: do it like Excel does
                    for c in line:
                        if isinstance(c.value, str) and c.value.startswith("="):
                            c.value = _shift_rows(c.value, row)
                for j, v in enumerate(_row(op.get("values")), 1):
                    sh.cell(row=row, column=j, value=v)
                done.append(f"{sh.title}: inserted row {row}")
            elif k == "delete_rows":
                sh = sheet(op.get("sheet"))
                row, n = int(op["row"]), int(op.get("count") or 1)
                if not 1 <= row <= sh.max_row:
                    raise ValueError(f"row {row} is outside the sheet (1 to {sh.max_row})")
                sh.delete_rows(row, n)
                for line in sh.iter_rows():  # move formula references up, like Excel does
                    for c in line:
                        if isinstance(c.value, str) and c.value.startswith("="):
                            c.value = _shift_rows(c.value, row + n, -n, row)
                done.append(f"{sh.title}: deleted {n} row(s) from row {row}")
            elif k == "add_sheet":
                sh = wb.create_sheet(_sheet_name(str(op.get("name") or "Sheet"), wb))
                for r in op.get("rows") or []:
                    sh.append([_value(str(v)) if isinstance(v, str) else v for v in r])
                done.append(f"added sheet {sh.title}")
            elif k == "rename_sheet":
                sh = sheet(op.get("sheet"))
                old, sh.title = sh.title, _sheet_name(str(op["name"]), wb)
                done.append(f"renamed sheet {old} to {sh.title}")
            else:
                raise ValueError(f"unknown change '{k}'")
        except Exception as e:
            skipped.append({"op": op, "reason": str(e)})
    for sh in wb.worksheets:  # say so plainly if the result has a formula that counts its own cell
        for line in sh.iter_rows():
            for c in line:
                if isinstance(c.value, str) and c.value.startswith("=") and _refers_to(c.value, c.coordinate):
                    skipped.append({"op": {}, "reason": f"Warning: {sh.title}!{c.coordinate} {c.value} includes its own "
                                                         "cell (a circular reference); fix it before saving"})
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), done, skipped


_REF = re.compile(r"(?<![A-Za-z_])(\$?)([A-Z]{1,3})(\$?)(\d+)(?![\d(])")


def _row(values) -> list:
    """One row of values; the model sometimes sends [[...]] for one row."""
    v = values or []
    if len(v) == 1 and isinstance(v[0], list):
        v = v[0]
    return [_value(str(x)) if isinstance(x, str) else x for x in v if not isinstance(x, (list, dict))]


def _shift_rows(formula: str, at: int, by: int = 1, floor: int = 1) -> str:
    """Rows at or below `at` move by `by` (a deletion moves them up; a reference into the deleted rows stops at `floor`)."""
    def row(r: int, end: bool) -> int:
        if r >= at:
            return r + by
        if by < 0 and r >= floor:  # inside the deleted rows: a range shrinks to the rows that are left
            return floor - 1 if end else floor
        return r

    def ref(s: str, end: bool) -> str:
        m = _REF.fullmatch(s)
        return f"{m.group(1)}{m.group(2)}{m.group(3)}{row(int(m.group(4)), end)}" if m else s

    def rng(m):
        return ref(m.group(1), False) + ":" + ref(m.group(2), True)
    out = re.sub(r"(\$?[A-Z]{1,3}\$?\d+):(\$?[A-Z]{1,3}\$?\d+)", rng, formula)
    parts = re.split(r"(\$?[A-Z]{1,3}\$?\d+:\$?[A-Z]{1,3}\$?\d+)", out)  # single references outside the ranges
    return "".join(p if i % 2 else _REF.sub(lambda m: ref(m.group(0), False), p) for i, p in enumerate(parts))


def _refers_to(formula: str, cell: str) -> bool:
    from openpyxl.utils.cell import column_index_from_string, coordinate_from_string
    col, row = coordinate_from_string(cell)
    ci = column_index_from_string(col)
    f = formula.replace("$", "")
    for a, b in re.findall(r"([A-Z]{1,3}\d+):([A-Z]{1,3}\d+)", f):
        (c1, r1), (c2, r2) = coordinate_from_string(a), coordinate_from_string(b)
        if min(r1, r2) <= row <= max(r1, r2) and min(column_index_from_string(c1), column_index_from_string(c2)) <= ci <= max(
                column_index_from_string(c1), column_index_from_string(c2)):
            return True
    return bool(re.search(rf"(?<![A-Z:]){cell}(?![\d:])", re.sub(r"[A-Z]{1,3}\d+:[A-Z]{1,3}\d+", "", f)))


def edit_pptx(p: Path, ops: list) -> tuple[bytes, list, list]:
    from pptx import Presentation
    from pptx.util import Pt
    prs = Presentation(str(p))
    done, skipped = [], []
    for op in ops:
        try:
            k = op.get("op")
            if k == "replace":
                find, new = str(op["find"]), str(op.get("replace", ""))
                n = 0
                for slide in prs.slides:
                    for shape in slide.shapes:
                        frames = [shape.text_frame] if shape.has_text_frame else []
                        if getattr(shape, "has_table", False) and shape.has_table:
                            frames += [c.text_frame for r in shape.table.rows for c in r.cells]
                        for tf in frames:
                            for para in tf.paragraphs:
                                n += _replace_runs(para.runs, find, new)
                if not n:
                    raise ValueError(f"'{find[:60]}' was not found in the slides")
                done.append(f"replaced '{find[:40]}' {n} time(s)")
            elif k == "add_slide":
                layout = prs.slide_layouts[1] if len(prs.slide_layouts) > 1 else prs.slide_layouts[0]
                slide = prs.slides.add_slide(layout)
                if slide.shapes.title is not None:
                    slide.shapes.title.text = str(op.get("title", ""))
                body = next((ph for ph in slide.placeholders if ph.placeholder_format.idx == 1), None)
                bullets = [str(x) for x in op.get("bullets") or []]
                if body is not None:
                    body.text_frame.text = bullets[0] if bullets else ""
                    for b in bullets[1:]:
                        body.text_frame.add_paragraph().text = b
                elif bullets:
                    box = slide.shapes.add_textbox(Pt(50), Pt(130), prs.slide_width - Pt(100), Pt(300))
                    box.text_frame.text = "\n".join("• " + b for b in bullets)
                done.append(f"added slide {len(prs.slides)}: {op.get('title', '')}")
            elif k == "delete_slide":
                n = int(op["n"])
                if not 1 <= n <= len(prs.slides):
                    raise ValueError(f"slide {n} does not exist (1 to {len(prs.slides)})")
                ids = prs.slides._sldIdLst
                sid = ids[n - 1]
                prs.part.drop_rel(sid.rId)
                ids.remove(sid)
                done.append(f"deleted slide {n}")
            elif k == "notes":
                n = int(op["n"])
                if not 1 <= n <= len(prs.slides):
                    raise ValueError(f"slide {n} does not exist (1 to {len(prs.slides)})")
                prs.slides[n - 1].notes_slide.notes_text_frame.text = str(op.get("text", ""))
                done.append(f"set the notes of slide {n}")
            else:
                raise ValueError(f"unknown change '{k}'")
        except Exception as e:
            skipped.append({"op": op, "reason": str(e)})
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue(), done, skipped


def _replace_runs(runs, find: str, new: str) -> int:
    """Replace text that may be split across runs; the first run keeps its formatting."""
    runs = list(runs)
    if not runs:
        return 0
    joined = "".join(r.text for r in runs)
    n = joined.count(find)
    if n:
        runs[0].text = joined.replace(find, new)
        for r in runs[1:]:
            r.text = ""
    return n


_WP = re.compile(r"<w:p[ >].*?</w:p>", re.S)
_WT = re.compile(r"(<w:t(?: [^>]*)?>)([^<]*)(</w:t>)")


def edit_docx(p: Path, ops: list) -> tuple[bytes, list, list]:
    """Edits the Word XML directly, so every other part of the file (styles, pictures, headers) stays as it was."""
    with zipfile.ZipFile(p) as z:
        files = {n: z.read(n) for n in z.namelist()}
    xml = files["word/document.xml"].decode("utf-8")
    done, skipped = [], []
    for op in ops:
        try:
            k = op.get("op")
            if k == "replace":
                find, new = str(op["find"]), str(op.get("replace", ""))
                count = 0

                def para(m):
                    nonlocal count
                    px = m.group(0)
                    texts = [html.unescape(t.group(2)) for t in _WT.finditer(px)]
                    joined = "".join(texts)
                    if find not in joined:
                        return px
                    count += joined.count(find)
                    first = [True]

                    def sub(t):
                        if first[0]:
                            first[0] = False
                            return (t.group(1).replace("<w:t>", '<w:t xml:space="preserve">') +
                                    html.escape(joined.replace(find, new), quote=False) + t.group(3))
                        return t.group(1) + t.group(3)
                    return _WT.sub(sub, px)
                xml = _WP.sub(para, xml)
                if not count:
                    raise ValueError(f"'{find[:60]}' was not found in the document")
                done.append(f"replaced '{find[:40]}' {count} time(s)")
            elif k == "append":
                style = {"heading": "Heading1", "heading1": "Heading1", "heading2": "Heading2"}.get(str(op.get("style", "")).lower(), "")
                ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
                new_p = "".join(f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{html.escape(line, quote=False)}</w:t></w:r></w:p>'
                                for line in str(op.get("text", "")).split("\n") if line.strip())
                if not new_p:
                    raise ValueError("no text to add")
                i = xml.rfind("<w:sectPr")
                i = i if i > 0 else xml.rfind("</w:body>")
                xml = xml[:i] + new_p + xml[i:]
                done.append(f"added text at the end: {str(op.get('text', ''))[:40]}")
            else:
                raise ValueError(f"unknown change '{k}'")
        except Exception as e:
            skipped.append({"op": op, "reason": str(e)})
    files["word/document.xml"] = xml.encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr(n, d)
    return buf.getvalue(), done, skipped


def edit_pdf(p: Path, ops: list) -> tuple[bytes, list, list]:
    """Page changes only: rotate, delete and reorder. (Changing the words inside a PDF is not supported.)"""
    from pypdf import PdfReader, PdfWriter
    pages = list(PdfReader(str(p)).pages)
    done, skipped = [], []
    for op in ops:
        try:
            k = op.get("op")
            if k == "rotate":
                deg = int(op.get("degrees") or 90)
                if deg % 90:
                    raise ValueError("rotation must be 90, 180 or 270 degrees")
                for n in _pages(op.get("pages") or list(range(1, len(pages) + 1)), len(pages)):
                    pages[n - 1].rotate(deg)
                done.append(f"rotated page(s) {op.get('pages') or 'all'} by {deg}°")
            elif k == "delete":
                drop = set(_pages(op.get("pages"), len(pages)))
                if len(drop) >= len(pages):
                    raise ValueError("cannot delete every page")
                pages = [pg for i, pg in enumerate(pages, 1) if i not in drop]
                done.append(f"deleted page(s) {sorted(drop)}")
            elif k == "reorder":
                order = _pages(op.get("order"), len(pages))
                if sorted(order) != list(range(1, len(pages) + 1)):
                    raise ValueError(f"the new order must list every page 1 to {len(pages)} once")
                pages = [pages[i - 1] for i in order]
                done.append(f"new page order {order}")
            else:
                raise ValueError(f"unknown change '{k}' (a PDF supports rotate, delete and reorder)")
        except Exception as e:
            skipped.append({"op": op, "reason": str(e)})
    w = PdfWriter()
    for pg in pages:
        w.add_page(pg)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue(), done, skipped


EDIT = {".xlsx": edit_xlsx, ".pptx": edit_pptx, ".docx": edit_docx, ".pdf": edit_pdf}


def edit(uid: str, fid: str, ops: list, save: bool = True) -> dict:
    """save=False: a dry run that only shows what would change (before and after), so the user can check it first."""
    meta = ws.file_meta(uid, fid)
    fn = EDIT.get(meta["ext"])
    if not fn:
        raise ValueError("Only Excel, PowerPoint, Word and PDF files can be edited here.")
    if not isinstance(ops, list) or not ops:
        raise ValueError("No changes were given.")
    data, done, skipped = fn(ws.file_path(uid, fid), ops[:60])
    if not done:
        raise ValueError("Nothing was changed: " + "; ".join(s["reason"] for s in skipped[:5]))
    if not save:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d) / ("after" + meta["ext"])
            tmp.write_bytes(data)
            after = view_path(tmp)
        return {"ops": ops[:60], "applied": done, "skipped": skipped, "before": view_path(ws.file_path(uid, fid)),
                "after": after, "original": fid}
    new = ws.add_file(uid, _edited_name(meta["name"]), data)
    return {"file": new, "applied": done, "skipped": skipped, "original": fid}


# ── AI edits: the model proposes changes as JSON; the code checks and applies them ──
OPS_HELP = {
    ".xlsx": 'Changes: {"op":"set","sheet":"Name","cell":"B4","value":"text, number or =FORMULA"}, '
             '{"op":"append","sheet":"Name","values":["a", 1]}, {"op":"insert_row","sheet":"Name","row":7,"values":["a", 1]} '
             '(insert_row moves the rows below down and updates their formulas; use it to add a row above a total row, '
             'then set the total formula so its range includes the new row but never the total cell itself), '
             '{"op":"delete_rows","sheet":"Name","row":5,"count":1}, '
             '{"op":"add_sheet","name":"Name","rows":[[...],[...]]}, {"op":"rename_sheet","sheet":"Old","name":"New"}',
    ".pptx": 'Changes: {"op":"replace","find":"exact old text","replace":"new text"}, '
             '{"op":"add_slide","title":"...","bullets":["..."]}, {"op":"delete_slide","n":3}, '
             '{"op":"notes","n":2,"text":"speaker notes"}',
    ".docx": 'Changes: {"op":"replace","find":"exact old text from one paragraph","replace":"new text"}, '
             '{"op":"append","text":"new paragraph(s)","style":"" or "heading"}',
    ".pdf": 'Changes (pages only; the words inside a PDF cannot be changed): {"op":"rotate","pages":[1,2],"degrees":90}, '
            '{"op":"delete","pages":[3]}, {"op":"reorder","order":[2,1,3]}',
}


def view(uid: str, fid: str, limit: int = 14000) -> str:
    """What the AI sees of a file before editing it: cell addresses for Excel, numbered slides and paragraphs."""
    return view_path(ws.file_path(uid, fid), limit)


def view_path(p: Path, limit: int = 14000) -> str:
    ext = p.suffix.lower()
    if ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(p)
        out = []
        for sh in wb.worksheets:
            out.append(f"## Sheet '{sh.title}' ({sh.max_row} rows x {sh.max_column} columns)")
            for row in sh.iter_rows(max_row=min(sh.max_row, 150)):
                cells = [f"{c.coordinate}={c.value}" for c in row if c.value is not None]
                if cells:
                    out.append("  ".join(cells))
        return "\n".join(out)[:limit]
    pages = ws.read_pages(p)
    if ext == ".pptx":
        return "\n".join(f"Slide {i}: {t}" for i, t in enumerate(pages, 1))[:limit]
    if ext == ".pdf":
        return f"{len(pages)} pages.\n" + "\n".join(f"Page {i}: {t[:200]}" for i, t in enumerate(pages, 1))[:limit]
    return (pages[0] if pages else "")[:limit]


def ai_edit(asst, uid: str, fid: str, instruction: str, model: str = "auto", online: bool = True) -> dict:
    meta = ws.file_meta(uid, fid)
    if meta["ext"] not in EDIT:
        raise ValueError("Only Excel, PowerPoint, Word and PDF files can be edited here.")
    if len(instruction.strip()) < 3:
        raise ValueError("Say what to change.")
    use, _ = ws.pick_model(model, asst.brain.model, False, online)
    t = time.time()
    msgs = [{"role": "system", "content": "You edit a file for the user by listing exact changes. "
             + OPS_HELP[meta["ext"]] + ". For 'replace', copy the old text exactly as it appears in the file. "
             "The changes are applied one after another in the order you list them, so row and slide numbers in a "
             "later change must already count the rows or slides added or removed by earlier ones. Use the fewest "
             "changes; never touch cells, rows or text the user did not ask about. Keep the user's language. "
             "Reply only with JSON: "
             '{"ops": [ ...changes... ], "summary": "one short sentence"}'},
            {"role": "user", "content": f"FILE ({meta['name']}):\n{view(uid, fid)}\n\nCHANGE REQUEST:\n{instruction.strip()}"}]
    raw = _model_text(asst, use, msgs, True, True)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        plan = json.loads(m.group(0)) if m else {}
    except ValueError:
        plan = {}
    ops = plan.get("ops") if isinstance(plan.get("ops"), list) else []
    if not ops:
        raise ValueError("The model did not suggest any change it could make. Try saying it more exactly, or choose "
                         "another model.")
    r = edit(uid, fid, [o for o in ops if isinstance(o, dict)], save=False)  # the user checks it, then saves
    return r | {"summary": str(plan.get("summary", ""))[:300], "model": use, "ms": int((time.time() - t) * 1000)}


# ── chat / Autopilot tool ─────────────────────────────────────────────────────
def create_document(kind: str, title: str, content: str) -> str:
    """Create an Excel workbook, PowerPoint presentation, Word document or PDF and save it in the user's
    Documents workspace. kind: "xlsx", "pptx", "docx" or "pdf". title: the file's title. content: the whole
    content as Markdown. Excel: '## Sheet name' then a | table | with headers in the first row (formulas like
    =SUM(B2:B5) allowed). PowerPoint: each '# Slide title' starts a slide, '- ' bullets, '> ' speaker notes.
    Word/PDF: '#'/'##' headings, paragraphs, '- ' bullets, | tables |."""
    from .tools import who
    kind = str(kind).lower().lstrip(".").replace("excel", "xlsx").replace("powerpoint", "pptx").replace("word", "docx")
    uid = who().get("uid") or _owner_uid()
    try:
        m = create(uid, kind, title, content)
    except Exception as e:
        return f"FAILED to create the file: {e}"
    extra = f", {m.get('pages')} {'sheets' if kind == 'xlsx' else 'slides' if kind == 'pptx' else 'pages'}" if m.get("pages") else ""
    return (f"Created {m['name']} ({m['size'] // 1024 or 1} KB{extra}). It is in the Documents workspace, where the "
            "user can open and download it.")


def _owner_uid() -> str:
    from . import accounts
    return next((u["id"] for u in accounts.users() if u.get("role") == "admin"), "")
