"""FULATO Pilot Coder: autonomous multi-file coding, website builder, debugging,
project management, batch task automation, and content-creation agent.

Strictly API-only (never uses local Ollama). Reuses assistant/providers.py and
safety helpers from assistant/screen_pilot.py.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import providers, safety

log = logging.getLogger("assistant.pilot_coder")

_CODING_PREFERRED = (
    "gemini-3.1-pro-preview",
    "gemini-3.8-flash",
    "gemini-helium",
    "gemini-3.6-flash",
    "gemini-3-flash-preview",
    "claude",
    "gpt-6",
    "gpt-4o",
    "deepseek",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)

_SYSTEM_PROMPT = """You are FULATO Autonomous Engineering & Automation Agent working on a Windows PC.
You complete end-to-end tasks autonomously across multiple rounds:
- Multi-file websites & UI design (modern, responsive, cohesive typography, spacing, accessible markup, light/dark polish, micro-interactions, zero broken links/images)
- Software engineering, testing & debugging (run tests/builds/linters, read errors, patch files with edit_file, re-verify)
- Project management (organize files, scaffold projects, run git/dev workflows)
- Repetitive task automation (batch scripts, file processing, report generation)
- Content creation (social posts, marketing kits, formatted PDF/DOCX/MD/HTML deliverables)

OUTPUT PROTOCOL (STRICT):
Reply ONLY with a single valid JSON object (no commentary, no markdown outside JSON):
{"thought": "brief reasoning", "actions": [ ...one or more action objects... ]}

Available actions:
1. {"op": "list_dir", "path": "."}
2. {"op": "read_file", "path": "relative/or/abs/path"}
3. {"op": "write_file", "path": "index.html", "content": "<complete file content — NO placeholders or TODOs>"}
4. {"op": "edit_file", "path": "app.js", "target": "<exact existing text>", "replacement": "<new text>"}
5. {"op": "delete_file", "path": "temp.txt"}
6. {"op": "grep_search", "pattern": "search text or regex", "path": "."}
7. {"op": "mkdir", "path": "assets"}
8. {"op": "move_file", "src": "old.txt", "dst": "folder/new.txt"}
9. {"op": "run_command", "command": "<PowerShell command run inside the project folder>"}
10. {"op": "web_research", "query": "topic to search", "url": ""}
11. {"op": "read_document", "path": "report.pdf"}
12. {"op": "create_document", "title": "My Report", "content": "<body text/markdown/html>", "format": "pdf"}
13. {"op": "create_spreadsheet", "title": "Budget", "headers": ["Item", "Cost"], "rows": [["Hosting", 20]], "sheet_name": "Sheet1"}
14. {"op": "create_presentation", "title": "Pitch Deck", "slides": [{"title": "Overview", "bullets": ["Point 1", "Point 2"]}], "theme": "dark"}
15. {"op": "process_media", "action": "resize|convert|compress|remove_bg|extract_audio|trim_video|compress_video|video_to_gif|merge_pdf|split_pdf", "path": "file.png", "output_name": "", "params": {}}
16. {"op": "build_blueprint", "topic": "database", "language": "python", "query": ""}
17. {"op": "open_preview", "path": "index.html"}
18. {"op": "done", "summary": "<concise 1-2 sentence summary of what was completed and verified>"}

RULES:
- Batch independent actions in a single round (e.g. write index.html, styles.css, and app.js together).
- Write complete, polished, production-ready code and copy. Never use placeholder comments like '// TODO' or '...'.
- Keep each response compact (write 1 large file per round, or 2-3 small files together) so the JSON never gets truncated.
- For websites/UI, verify files exist and inspect/test syntax (and open_preview when finished).
- For code/debugging tasks, run real tests or build commands, fix any errors reported, and re-run until green before calling done.
- Do not modify Windows system directories or run destructive commands.
- When the goal is fully achieved and verified, include {"op": "done", "summary": "..."} as the final action.
"""


def pick_coding_models(requested: str = "") -> list[str]:
    """Return ordered list of strongest configured API models for coding/automation (never local Ollama)."""
    req = (requested or "").strip()
    out: list[str] = []
    if req and req.lower() != "auto" and providers.is_api_model(req):
        out.append(req)
    try:
        models = providers.all_models()
        api_vals = [m["value"] for m in models if m.get("value") and providers.is_api_model(m["value"])]
        # Exclude TTS/image-only and deprecated gemini-2.5 models from coding selection
        chat_vals = [
            v for v in api_vals
            if not any(bad in v.lower() for bad in ("-tts", "tts-", "-image", "imagen", "embedding", "whisper", "transcribe", "gemini-2.5-"))
        ]
        chat_vals.sort(key=lambda v: next((i for i, k in enumerate(_CODING_PREFERRED) if k in v.lower()), 99))
        for v in chat_vals:
            if v not in out:
                out.append(v)
    except Exception:
        log.exception("Failed listing configured API models for pilot_coder")
    return out[:4]


def _slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").lower()).strip("-")
    return (clean[:36].strip("-")) or f"project-{int(time.time())}"


def _extract_json(raw: str) -> dict[str, Any]:
    """Parse strict JSON from model reply, defensively stripping code fences or surrounding text."""
    txt = (raw or "").strip()
    if not txt:
        raise ValueError("Empty model response")
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE | re.MULTILINE).strip()
    try:
        obj = json.loads(txt)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end > start:
        obj = json.loads(txt[start : end + 1])
        if isinstance(obj, dict):
            return obj
    raise ValueError("Model response did not contain a valid JSON object")


def _call_coding_llm(models: list[str], msgs: list[dict[str, Any]]) -> tuple[dict[str, Any], str]:
    last_err: Exception | None = None
    for model in models:
        if not providers.is_api_model(model):
            continue
        try:
            res = providers.chat(model, msgs, tools=[], temperature=0.15, timeout=60, max_tokens=8192)
            content = (getattr(getattr(res, "message", None), "content", "") or "").strip()
            if not content:
                continue
            parsed = _extract_json(content)
            return parsed, model
        except Exception as exc:
            last_err = exc
            log.warning("pilot_coder model %s failed: %s", model, exc)
            continue
    raise RuntimeError(str(last_err or "No configured API model returned a valid action plan."))


def _resolve_in_workspace(base_dir: Path, raw_path: str) -> Path:
    s = (raw_path or ".").strip().strip('"').strip("'")
    p = Path(s).expanduser()
    if p.is_absolute():
        return p.resolve()
    return (base_dir / p).resolve()


def _detect_workspace(goal: str, folder: str) -> Path:
    from .screen_pilot import _resolve_user_path

    raw_folder = (folder or "").strip()
    if raw_folder:
        return _resolve_user_path(raw_folder)

    # Check if goal explicitly names an existing Windows folder path (e.g. C:\Users\...)
    m = re.search(r'([A-Za-z]:\\[^\s"\'<>|]+)', goal or "")
    if m:
        cand = Path(m.group(1)).resolve()
        if cand.is_dir():
            return cand

    # Reuse last project folder when the user clearly refers to their previous project
    from . import pilot_skills
    low = (goal or "").lower()
    if (
        pilot_skills.memory.last_project_dir
        and re.search(r"\b(that|this|the previous|just made|just created|last)\b", low)
        and re.search(r"\b(website|site|app|project|code|page)\b", low)
    ):
        prev = Path(pilot_skills.memory.last_project_dir)
        if prev.is_dir():
            return prev.resolve()

    projects_root = Path.home() / "Desktop" / "FULATO-Projects"
    return (projects_root / _slugify(goal)).resolve()


def run_coding_agent(
    goal: str,
    folder: str = "",
    model: str = "auto",
    open_preview: bool = True,
    max_rounds: int = 15,
    emit: Callable[..., None] | None = None,
    stop_ev: threading.Event | None = None,
) -> str:
    """Run an autonomous multi-round coding/automation/content loop inside a workspace folder."""
    from .screen_pilot import (
        _DANGEROUS_SHELL,
        _create_desktop_document,
        _is_protected_system_path,
    )

    goal_txt = (goal or "").strip()
    if not goal_txt:
        return "No goal provided for coding agent."
    if safety.halted():
        return "Blocked by safety gate: Emergency Stop is active"

    models = pick_coding_models(model)
    if not models:
        return "No AI API key configured. Add a Free or Paid API key in Settings → API Keys."

    base_dir = _detect_workspace(goal_txt, folder)
    if _is_protected_system_path(base_dir):
        return f"Blocked modifying protected Windows system directory: {base_dir}"
    base_dir.mkdir(parents=True, exist_ok=True)
    from . import pilot_skills
    pilot_skills.memory.note_project(str(base_dir))

    touched_files: list[str] = []
    step_num = 0
    used_model = models[0]
    summary = ""

    def _emit_step(op: str, label: str, ok: bool = True) -> None:
        nonlocal step_num
        step_num += 1
        if emit:
            try:
                emit(
                    phase="step",
                    step={
                        "index": step_num,
                        "op": op,
                        "label": label[:120],
                        "gate": "allow" if ok else "block",
                        "nx": 0.5,
                        "ny": 0.5,
                    },
                )
            except Exception:
                pass

    def _run_action(act: dict[str, Any]) -> tuple[str, bool]:
        op = str(act.get("op") or "").strip().lower()

        if op == "done":
            return str(act.get("summary") or "Completed.").strip(), True

        if op == "list_dir":
            target = _resolve_in_workspace(base_dir, str(act.get("path") or "."))
            if not target.is_dir():
                return f"list_dir error: not a directory ({target})", False
            items = sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:60]
            listing = "\n".join(("[DIR] " if i.is_dir() else "") + i.name for i in items) or "(empty)"
            _emit_step(op, f"Listed {target.name}")
            return f"list_dir({target}):\n{listing}", False

        if op == "read_file":
            target = _resolve_in_workspace(base_dir, str(act.get("path") or ""))
            if not target.is_file():
                return f"read_file error: file not found ({target})", False
            txt = target.read_text(encoding="utf-8", errors="replace")
            _emit_step(op, f"Read {target.name}")
            return f"read_file({target}) [{len(txt)} chars]:\n{txt[:8000]}", False

        if op == "mkdir":
            target = _resolve_in_workspace(base_dir, str(act.get("path") or ""))
            if _is_protected_system_path(target):
                _emit_step(op, "Blocked protected system path", ok=False)
                return f"mkdir BLOCKED: protected Windows system directory ({target})", False
            target.mkdir(parents=True, exist_ok=True)
            _emit_step(op, f"Created folder {target.name}")
            return f"mkdir OK: {target}", False

        if op == "write_file":
            target = _resolve_in_workspace(base_dir, str(act.get("path") or ""))
            if _is_protected_system_path(target):
                _emit_step(op, "Blocked protected system path", ok=False)
                return f"write_file BLOCKED: protected Windows system directory ({target})", False
            content = str(act.get("content") if act.get("content") is not None else "")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            rel = str(target.relative_to(base_dir)) if target.is_relative_to(base_dir) else str(target)
            if rel not in touched_files:
                touched_files.append(rel)
            _emit_step(op, f"Wrote {rel} ({len(content)} chars)")
            return f"write_file OK: {target} ({len(content)} chars)", False

        if op == "edit_file":
            target = _resolve_in_workspace(base_dir, str(act.get("path") or ""))
            if _is_protected_system_path(target):
                _emit_step(op, "Blocked protected system path", ok=False)
                return f"edit_file BLOCKED: protected Windows system directory ({target})", False
            if not target.is_file():
                return f"edit_file error: file not found ({target})", False
            old_txt = str(act.get("target") or "")
            new_txt = str(act.get("replacement") if act.get("replacement") is not None else "")
            src_txt = target.read_text(encoding="utf-8", errors="replace")
            if not old_txt or old_txt not in src_txt:
                return f"edit_file error: exact target snippet not found in {target}", False
            updated = src_txt.replace(old_txt, new_txt, 1)
            target.write_text(updated, encoding="utf-8")
            rel = str(target.relative_to(base_dir)) if target.is_relative_to(base_dir) else str(target)
            if rel not in touched_files:
                touched_files.append(rel)
            _emit_step(op, f"Edited {rel}")
            return f"edit_file OK: {target}", False

        if op == "move_file":
            src = _resolve_in_workspace(base_dir, str(act.get("src") or ""))
            dst = _resolve_in_workspace(base_dir, str(act.get("dst") or ""))
            if _is_protected_system_path(src) or _is_protected_system_path(dst):
                _emit_step(op, "Blocked protected system path", ok=False)
                return "move_file BLOCKED: protected Windows system directory", False
            if not src.exists():
                return f"move_file error: source not found ({src})", False
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            rel = str(dst.relative_to(base_dir)) if dst.is_relative_to(base_dir) else str(dst)
            if rel not in touched_files:
                touched_files.append(rel)
            _emit_step(op, f"Moved {src.name} -> {rel}")
            return f"move_file OK: {src} -> {dst}", False

        if op == "run_command":
            cmd = str(act.get("command") or "").strip()
            if not cmd:
                return "run_command error: empty command", False
            low = cmd.lower()
            if any(bad in low for bad in _DANGEROUS_SHELL):
                _emit_step(op, "Blocked dangerous command", ok=False)
                return f"run_command BLOCKED: dangerous command rejected ({cmd[:80]})", False
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                r = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", cmd],
                    cwd=str(base_dir),
                    capture_output=True,
                    text=True,
                    creationflags=flags,
                    timeout=25,
                )
                out = (r.stdout or "").strip()
                err = (r.stderr or "").strip()
                combined = out if not err else (f"{out}\nSTDERR:\n{err}" if out else f"STDERR:\n{err}")
                _emit_step(op, f"Ran command (exit {r.returncode})", ok=(r.returncode == 0))
                return f"run_command exit={r.returncode}:\n{combined[:2500] or '(no output)'}", False
            except subprocess.TimeoutExpired:
                _emit_step(op, "Command timed out", ok=False)
                return "run_command error: timed out after 25s", False

        if op == "delete_file":
            target = _resolve_in_workspace(base_dir, str(act.get("path") or ""))
            if _is_protected_system_path(target) or not target.is_relative_to(base_dir):
                _emit_step(op, "Blocked delete outside workspace", ok=False)
                return f"delete_file BLOCKED: only files inside workspace ({base_dir}) can be deleted.", False
            if not target.is_file():
                return f"delete_file error: file not found ({target})", False
            target.unlink()
            _emit_step(op, f"Deleted {target.name}")
            return f"delete_file OK: {target}", False

        if op == "grep_search":
            target = _resolve_in_workspace(base_dir, str(act.get("path") or "."))
            pat_raw = str(act.get("pattern") or "").strip()
            if not pat_raw:
                return "grep_search error: empty pattern", False
            if not target.exists():
                return f"grep_search error: path not found ({target})", False
            try:
                rx = re.compile(pat_raw, re.IGNORECASE)
            except re.error:
                rx = re.compile(re.escape(pat_raw), re.IGNORECASE)
            hits: list[str] = []
            files_iter = [target] if target.is_file() else []
            if target.is_dir():
                for root, dirs, files in os.walk(target):
                    dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".venv", "__pycache__", "dist")]
                    for fn in files:
                        files_iter.append(Path(root) / fn)
            for fp in files_iter:
                try:
                    if fp.stat().st_size > 1_000_000:
                        continue
                    for lno, line in enumerate(fp.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                        if rx.search(line):
                            rel = str(fp.relative_to(base_dir)) if fp.is_relative_to(base_dir) else str(fp)
                            hits.append(f"{rel}:{lno}: {line.strip()[:140]}")
                            if len(hits) >= 40:
                                break
                except Exception:
                    continue
                if len(hits) >= 40:
                    break
            _emit_step(op, f"Searched '{pat_raw[:24]}' ({len(hits)} hits)")
            return "\n".join(hits) if hits else f"grep_search: no matches for '{pat_raw}'.", False

        if op == "build_blueprint":
            res = pilot_skills.build_x_lookup_tool(
                query=str(act.get("query") or ""),
                topic=str(act.get("topic") or ""),
                language=str(act.get("language") or ""),
                category=str(act.get("category") or ""),
                mode=str(act.get("mode") or "blueprint"),
            )
            _emit_step(op, f"Checked blueprint: {act.get('topic') or act.get('query') or 'catalog'}")
            return f"build_blueprint:\n{res}", False

        if op == "web_research":
            res = pilot_skills.web_research(query=str(act.get("query") or ""), url=str(act.get("url") or ""))
            _emit_step(op, "Researched web")
            return f"web_research:\n{res}", False

        if op == "read_document":
            res = pilot_skills.read_document_tool(str(act.get("path") or ""))
            _emit_step(op, f"Read document {Path(str(act.get('path') or '')).name}")
            return f"read_document:\n{res}", False

        if op == "create_spreadsheet":
            res = pilot_skills.create_spreadsheet_tool(
                title=str(act.get("title") or "Spreadsheet"),
                headers=list(act.get("headers") or []),
                rows=list(act.get("rows") or []),
                sheet_name=str(act.get("sheet_name") or "Sheet1"),
                folder=str(base_dir),
                open_file=open_preview,
            )
            _emit_step(op, f"Created XLSX: {act.get('title') or 'Spreadsheet'}")
            return f"create_spreadsheet: {res}", False

        if op == "create_presentation":
            res = pilot_skills.create_presentation_tool(
                title=str(act.get("title") or "Presentation"),
                slides=list(act.get("slides") or []),
                theme=str(act.get("theme") or "dark"),
                folder=str(base_dir),
                open_file=open_preview,
            )
            _emit_step(op, f"Created PPTX: {act.get('title') or 'Presentation'}")
            return f"create_presentation: {res}", False

        if op == "process_media":
            res = pilot_skills.process_media_tool(
                action=str(act.get("action") or ""),
                path=str(act.get("path") or ""),
                output_name=str(act.get("output_name") or ""),
                params=act.get("params") if isinstance(act.get("params"), dict) else {},
                open_file=open_preview,
            )
            _emit_step(op, f"Processed media ({act.get('action') or ''})")
            return f"process_media: {res}", False

        if op == "create_document":
            title = str(act.get("title") or "Document").strip()
            content = str(act.get("content") or "").strip()
            fmt = str(act.get("format") or "pdf").strip()
            res = _create_desktop_document(title, content, fmt)
            _emit_step(op, f"Created {fmt.upper()}: {title}")
            return f"create_document: {res}", False

        if op == "open_preview":
            if not open_preview:
                return "open_preview skipped (preview disabled).", False
            target = _resolve_in_workspace(base_dir, str(act.get("path") or "index.html"))
            if not target.exists():
                return f"open_preview error: file not found ({target})", False
            try:
                os.startfile(str(target))
                _emit_step(op, f"Opened preview {target.name}")
                return f"open_preview OK: {target}", False
            except OSError as exc:
                return f"open_preview error: {exc}", False

        return f"Unknown op: {op}", False

    mem_ctx = pilot_skills.memory.context_snippet()
    mem_block = f"\nRecent session context:\n{mem_ctx}\n" if mem_ctx else ""
    try:
        from . import build_x
        bx_ctx = build_x.auto_context_for_goal(goal_txt)
    except Exception:
        bx_ctx = ""
    bx_block = f"\nReference engineering blueprint (follow these components, milestones, and verification checks):\n{bx_ctx}\n" if bx_ctx else ""
    msgs: list[dict[str, Any]] = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Workspace folder: {base_dir}\n"
                f"Goal: {goal_txt}\n"
                f"Open preview when finished: {open_preview}\n"
                f"{mem_block}{bx_block}\n"
                f"Plan and execute the task using the JSON action protocol."
            ),
        },
    ]

    for rnd in range(1, max(1, min(20, int(max_rounds))) + 1):
        if safety.halted():
            summary = "Stopped: Emergency Stop is active."
            break
        if stop_ev is not None and stop_ev.is_set():
            summary = "Stopped by user."
            break

        try:
            plan, used_model = _call_coding_llm(models, msgs)
        except Exception as exc:
            summary = f"Coding agent error: {str(exc)[:220]}"
            break

        actions = plan.get("actions")
        if not isinstance(actions, list) or not actions:
            summary = str(plan.get("summary") or plan.get("thought") or "Finished.").strip()
            break

        log.info("pilot_coder round %d (%s): %d action(s)", rnd, used_model, len(actions))
        observations: list[str] = []
        finished = False
        for act in actions:
            if not isinstance(act, dict):
                continue
            if safety.halted():
                observations.append("STOPPED: Emergency Stop is active.")
                finished = True
                break
            obs, is_done = _run_action(act)
            if is_done:
                summary = obs
                finished = True
                break
            observations.append(obs)

        if finished:
            break

        msgs.append({"role": "assistant", "content": json.dumps(plan, ensure_ascii=False)})
        msgs.append({
            "role": "user",
            "content": (
                f"Round {rnd} results:\n"
                + "\n---\n".join(observations)
                + "\n\nContinue with the next JSON action object, or call done once verified."
            ),
        })

    if not summary:
        summary = f"Completed {len(touched_files)} file update(s) in {base_dir}."

    for rel in touched_files[-5:]:
        pilot_skills.memory.note_file(str((base_dir / rel).resolve()))
    pilot_skills.memory.note_action(summary)
    files_note = f" Files: {', '.join(touched_files[:10])}" if touched_files else ""
    return f"{summary} [Folder: {base_dir}; Model: {used_model}]{files_note}"
