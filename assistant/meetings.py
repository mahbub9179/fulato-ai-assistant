"""Live Meeting, Lecture & Call Copilot (Task T6).

Each account stores meetings strictly inside `data/meetings/<safe_uid>/<mid>.json`.
Supports incremental transcript segments, multilingual structured summaries
(executive summary, decisions, questions, action items), 1-click export to Tasks
via `planner.add_note`, and Markdown export.
"""
from __future__ import annotations

import json
import re
import secrets
import time
from pathlib import Path

from . import config, planner, workspace as ws

_ID_RE = re.compile(r"^[a-f0-9]{12}$")
MAX_SEGMENTS = 1000
MAX_SEG_CHARS = 4000


def _safe_uid(uid: str) -> str:
    return "".join(c for c in (uid or "owner") if c.isalnum() or c in "-_") or "owner"


def _dir(uid: str) -> Path:
    p = config.DATA / "meetings" / _safe_uid(uid)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _path(uid: str, mid: str) -> Path:
    if not _ID_RE.match(mid or ""):
        raise ValueError("Invalid meeting id.")
    return _dir(uid) / f"{mid}.json"


def _save(uid: str, data: dict) -> dict:
    p = _path(uid, data["id"])
    data["updated_at"] = round(time.time(), 2)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return data


def create_meeting(uid: str, title: str = "") -> dict:
    mid = secrets.token_hex(6)
    now = round(time.time(), 2)
    clean_title = " ".join(str(title or "").split()).strip()[:120] or f"Meeting {time.strftime('%Y-%m-%d %H:%M')}"
    data = {
        "id": mid,
        "title": clean_title,
        "created_at": now,
        "updated_at": now,
        "segments": [],
        "summary": None,
    }
    return _save(uid, data)


def get_meeting(uid: str, mid: str) -> dict:
    p = _path(uid, mid)
    if not p.is_file():
        raise ValueError("Meeting not found.")
    return json.loads(p.read_text(encoding="utf-8"))


def list_meetings(uid: str) -> list[dict]:
    out = []
    for p in _dir(uid).glob("*.json"):
        if not _ID_RE.match(p.stem):
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            out.append({
                "id": d["id"],
                "title": d.get("title") or "Untitled Meeting",
                "created_at": d.get("created_at") or 0,
                "updated_at": d.get("updated_at") or 0,
                "segments": len(d.get("segments") or []),
                "has_summary": bool(d.get("summary")),
            })
        except Exception:
            continue
    out.sort(key=lambda m: m.get("updated_at", 0), reverse=True)
    return out


def append_segment(uid: str, mid: str, text: str, speaker: str = "Speaker") -> dict:
    clean = str(text or "").strip()[:MAX_SEG_CHARS]
    if not clean:
        raise ValueError("Transcript segment cannot be empty.")
    spk = " ".join(str(speaker or "Speaker").split()).strip()[:48] or "Speaker"
    m = get_meeting(uid, mid)
    segs = m.setdefault("segments", [])
    if len(segs) >= MAX_SEGMENTS:
        raise ValueError("This meeting reached the maximum segment limit.")
    segs.append({
        "t": round(time.time(), 2),
        "speaker": spk,
        "text": clean,
    })
    return _save(uid, m)


def delete_meeting(uid: str, mid: str) -> bool:
    p = _path(uid, mid)
    if p.is_file():
        p.unlink()
        return True
    return False


def _parse_summary_json(raw: str) -> dict:
    txt = (raw or "").strip()
    s, e = txt.find("{"), txt.rfind("}")
    if s >= 0 and e > s:
        try:
            obj = json.loads(txt[s : e + 1])
            actions_raw = obj.get("actions") if isinstance(obj.get("actions"), list) else []
            actions = []
            for a in actions_raw:
                if isinstance(a, str) and a.strip():
                    actions.append({"text": a.strip()[:300], "owner": "", "due": "", "sent_to_tasks": False})
                elif isinstance(a, dict) and str(a.get("text") or "").strip():
                    actions.append({
                        "text": str(a["text"]).strip()[:300],
                        "owner": str(a.get("owner") or "").strip()[:80],
                        "due": str(a.get("due") or "").strip()[:60],
                        "sent_to_tasks": False,
                    })
            return {
                "executive": str(obj.get("executive") or "").strip(),
                "decisions": [str(x).strip() for x in (obj.get("decisions") or []) if str(x).strip()][:20],
                "questions": [str(x).strip() for x in (obj.get("questions") or []) if str(x).strip()][:20],
                "actions": actions[:30],
                "generated_at": round(time.time(), 2),
            }
        except Exception:
            pass
    return {
        "executive": txt[:3000],
        "decisions": [],
        "questions": [],
        "actions": [],
        "generated_at": round(time.time(), 2),
    }


def summarize_meeting(asst, uid: str, mid: str, model: str = "auto", online: bool = True) -> dict:
    m = get_meeting(uid, mid)
    segs = m.get("segments") or []
    if not segs:
        raise ValueError("Add or record transcript notes before summarizing.")
    transcript = "\n".join(f"{s.get('speaker', 'Speaker')}: {s.get('text', '')}" for s in segs)
    prompt = (
        "Summarize this meeting or lecture transcript in the same language as the transcript. "
        "Return ONLY a JSON object with keys: "
        '{"executive":"<2-4 sentence summary>","decisions":["..."],"questions":["..."],'
        '"actions":[{"text":"...","owner":"","due":""}]}. '
        "Never invent facts or action items that are not supported by the transcript."
    )
    r = ws.assist(asst, "write", prompt, context=f"TRANSCRIPT ({m['title']}):\n{transcript[-18000:]}", model=model, online=online)
    summary = _parse_summary_json(r.get("text", ""))
    summary["model"] = str(r.get("model") or "")
    m["summary"] = summary
    return _save(uid, m)


def push_action_to_tasks(uid: str, mid: str, index: int) -> dict:
    m = get_meeting(uid, mid)
    summary = m.get("summary") or {}
    actions = summary.get("actions") or []
    if not 0 <= index < len(actions):
        raise ValueError("Action item not found.")
    act = actions[index]
    note = f"[{m['title']}] {act['text']}"
    if act.get("owner"):
        note += f" (Owner: {act['owner']})"
    if act.get("due"):
        note += f" [Due: {act['due']}]"
    planner.add_note(note)
    act["sent_to_tasks"] = True
    return _save(uid, m)


def ask_meeting(asst, uid: str, mid: str, question: str, model: str = "auto", online: bool = True) -> dict:
    """Answer a question strictly from this meeting's transcript and summary."""
    q = str(question or "").strip()[:1000]
    if len(q) < 2:
        raise ValueError("Ask a question about this meeting.")
    m = get_meeting(uid, mid)
    segs = m.get("segments") or []
    if not segs:
        raise ValueError("This meeting has no transcript yet.")
    transcript = "\n".join(f"{s.get('speaker', 'Speaker')}: {s.get('text', '')}" for s in segs)[-18000:]
    summary_txt = ""
    if isinstance(m.get("summary"), dict) and m["summary"].get("executive"):
        summary_txt = f"SUMMARY:\n{m['summary']['executive']}\n\n"
    r = ws.assist(
        asst,
        "write",
        f"Answer this question in the same language using ONLY the meeting transcript below. "
        f"If the transcript does not cover it, say so plainly.\n\nQuestion: {q}",
        context=f"{summary_txt}TRANSCRIPT ({m['title']}):\n{transcript}",
        model=model,
        online=online,
    )
    return {"answer": str(r.get("text") or "").strip(), "model": str(r.get("model") or "")}


def export_markdown(uid: str, mid: str) -> str:
    m = get_meeting(uid, mid)
    lines = [f"# {m.get('title') or 'Meeting Notes'}", ""]
    summary = m.get("summary") or {}
    if summary.get("executive"):
        lines += ["## Executive Summary", summary["executive"], ""]
    if summary.get("decisions"):
        lines += ["## Key Decisions", *[f"- {d}" for d in summary["decisions"]], ""]
    if summary.get("questions"):
        lines += ["## Open Questions", *[f"- {q}" for q in summary["questions"]], ""]
    if summary.get("actions"):
        lines += ["## Action Items"]
        for a in summary["actions"]:
            meta = " ".join(p for p in [f"@{a['owner']}" if a.get("owner") else "", f"(due {a['due']})" if a.get("due") else ""] if p)
            lines.append(f"- [ ] {a['text']}{(' ' + meta) if meta else ''}")
        lines.append("")
    lines += ["## Transcript"]
    for s in m.get("segments") or []:
        lines.append(f"- **{s.get('speaker', 'Speaker')}:** {s.get('text', '')}")
    return "\n".join(lines).strip() + "\n"
