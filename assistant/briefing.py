"""Proactive Daily Briefing & Scheduled Autopilot Routines (Task T8).

Strictly per-account storage under `data/routines/<safe_uid>.json`.
Respects quiet hours (default 22:00–07:00) and never speaks aloud unprompted
unless the user explicitly enables `voice_briefing`.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import config, meetings, planner, workspace as ws

TEMPLATES: dict[str, dict] = {
    "morning_digest": {
        "id": "morning_digest",
        "name": "Morning Digest",
        "description": "Local weather, today's waiting reminders, and recent meeting highlights.",
        "cadence": "daily",
        "default_time": "08:30",
    },
    "daily_focus": {
        "id": "daily_focus",
        "name": "Daily Focus Plan",
        "description": "Turn pending notes and reminders into a prioritized 3-item plan.",
        "cadence": "daily",
        "default_time": "09:00",
    },
    "topic_tracker": {
        "id": "topic_tracker",
        "name": "Topic Tracker",
        "description": "Track fresh updates on a topic you care about.",
        "cadence": "daily",
        "default_time": "10:00",
    },
    "weekly_summary": {
        "id": "weekly_summary",
        "name": "Weekly Summary",
        "description": "Recap completed meetings, notes, and upcoming priorities.",
        "cadence": "weekly",
        "default_time": "18:00",
    },
}


def _safe_uid(uid: str) -> str:
    return "".join(c for c in (uid or "owner") if c.isalnum() or c in "-_") or "owner"


def _file(uid: str) -> Path:
    p = config.DATA / "routines" / f"{_safe_uid(uid)}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _default_state() -> dict:
    return {
        "prefs": {
            "quiet_start": 22,
            "quiet_end": 7,
            "voice_briefing": False,
        },
        "routines": {
            rid: {"enabled": False, "time": meta["default_time"], "topic": "", "last_run": 0.0}
            for rid, meta in TEMPLATES.items()
        },
        "history": [],
    }


def _load(uid: str) -> dict:
    p = _file(uid)
    base = _default_state()
    if not p.is_file():
        return base
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return base
        if isinstance(raw.get("prefs"), dict):
            base["prefs"].update({
                "quiet_start": max(0, min(23, int(raw["prefs"].get("quiet_start", 22)))),
                "quiet_end": max(0, min(23, int(raw["prefs"].get("quiet_end", 7)))),
                "voice_briefing": bool(raw["prefs"].get("voice_briefing", False)),
            })
        if isinstance(raw.get("routines"), dict):
            for rid in TEMPLATES:
                r = raw["routines"].get(rid)
                if isinstance(r, dict):
                    base["routines"][rid] = {
                        "enabled": bool(r.get("enabled", False)),
                        "time": str(r.get("time") or TEMPLATES[rid]["default_time"])[:5],
                        "topic": str(r.get("topic") or "").strip()[:120],
                        "last_run": float(r.get("last_run") or 0.0),
                    }
        if isinstance(raw.get("history"), list):
            base["history"] = raw["history"][-20:]
        return base
    except Exception:
        return base


def _save(uid: str, state: dict) -> dict:
    p = _file(uid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return state


def in_quiet_hours(hour: int, quiet_start: int = 22, quiet_end: int = 7) -> bool:
    """Return True if hour (0–23) falls inside [quiet_start, quiet_end), supporting midnight wrap."""
    h = int(hour) % 24
    s = int(quiet_start) % 24
    e = int(quiet_end) % 24
    if s == e:
        return False
    if s < e:
        return s <= h < e
    return h >= s or h < e


def get_state(uid: str) -> dict:
    st = _load(uid)
    rows = []
    for rid, meta in TEMPLATES.items():
        rec = st["routines"].get(rid, {})
        rows.append({
            **meta,
            "enabled": bool(rec.get("enabled")),
            "time": rec.get("time") or meta["default_time"],
            "topic": rec.get("topic") or "",
            "last_run": float(rec.get("last_run") or 0.0),
        })
    return {
        "prefs": st["prefs"],
        "quiet_now": in_quiet_hours(time.localtime().tm_hour, st["prefs"]["quiet_start"], st["prefs"]["quiet_end"]),
        "routines": rows,
        "history": st["history"][-10:][::-1],
    }


def toggle_routine(uid: str, rid: str, enabled: bool, schedule_time: str = "", topic: str = "") -> dict:
    key = str(rid or "").strip()
    if key not in TEMPLATES:
        raise ValueError("Unknown routine template.")
    st = _load(uid)
    rec = st["routines"][key]
    rec["enabled"] = bool(enabled)
    if schedule_time and len(schedule_time.strip()) == 5 and ":" in schedule_time:
        rec["time"] = schedule_time.strip()
    if topic is not None and topic != "":
        rec["topic"] = " ".join(str(topic).split()).strip()[:120]
    _save(uid, st)
    return get_state(uid)


def update_prefs(uid: str, quiet_start: int = 22, quiet_end: int = 7, voice_briefing: bool = False) -> dict:
    st = _load(uid)
    st["prefs"] = {
        "quiet_start": max(0, min(23, int(quiet_start))),
        "quiet_end": max(0, min(23, int(quiet_end))),
        "voice_briefing": bool(voice_briefing),
    }
    _save(uid, st)
    return get_state(uid)


def record_run(uid: str, rid: str, status: str, summary: str) -> dict:
    key = str(rid or "").strip()
    if key not in TEMPLATES:
        raise ValueError("Unknown routine template.")
    st = _load(uid)
    safe_summary = ws.safe_error(Exception(summary)) if status == "failed" else str(summary or "").strip()[:400]
    now = round(time.time(), 2)
    st["routines"][key]["last_run"] = now
    st["history"] = (st.get("history") or [])[-19:] + [{
        "id": key,
        "name": TEMPLATES[key]["name"],
        "status": "failed" if status == "failed" else "done",
        "summary": safe_summary,
        "t": now,
    }]
    _save(uid, st)
    return get_state(uid)


def build_daily_briefing(uid: str, include_weather: bool = True) -> dict:
    now_local = time.localtime()
    date_label = time.strftime("%A, %B %d, %Y", now_local)
    time_label = time.strftime("%I:%M %p", now_local).lstrip("0")

    weather = None
    if include_weather:
        try:
            from . import tools
            w = tools.weather_now()
            if isinstance(w, dict):
                temp_val = w.get("temp") if w.get("temp") is not None else w.get("temp_c")
                if temp_val is not None:
                    weather = {
                        "city": str(w.get("place") or w.get("city") or ""),
                        "temp_c": temp_val,
                        "label": str(w.get("sky") or w.get("label") or w.get("condition") or ""),
                    }
        except Exception:
            weather = None

    waiting = [i for i in planner.mine() if i.get("status") == "waiting"]
    notes = planner.notes()[-5:][::-1]
    recent_meetings = meetings.list_meetings(uid)[:3]

    # Live Google Calendar events if the user connected Google Calendar plugin (fail-soft)
    calendar_events: list[dict] = []
    if include_weather:
        try:
            from . import connectors
            if connectors.get_token(uid, "google_calendar"):
                cal = connectors.execute_action(uid, "google_calendar", "list_events", {"days": 2, "max_results": 4})
                calendar_events = list(cal.get("items") or [])[:3]
        except Exception:
            calendar_events = []

    parts = [f"Today is {date_label} ({time_label})."]
    if weather:
        loc = f" in {weather['city']}" if weather.get("city") else ""
        parts.append(f"Weather{loc}: {weather['temp_c']}°C, {weather['label']}.")
    if calendar_events:
        first_ev = calendar_events[0].get("summary") or "an event"
        parts.append(
            f"Google Calendar has {len(calendar_events)} upcoming event{'s' if len(calendar_events) != 1 else ''} (next: {first_ev})."
        )
    if waiting:
        parts.append(f"You have {len(waiting)} upcoming reminder{'s' if len(waiting) != 1 else ''}.")
    else:
        parts.append("No pending reminders scheduled.")
    if notes:
        parts.append(f"{len(notes)} recent note{'s' if len(notes) != 1 else ''} saved.")
    if recent_meetings:
        parts.append(f"{len(recent_meetings)} recent meeting{'s' if len(recent_meetings) != 1 else ''} recorded.")

    st = _load(uid)
    return {
        "date": date_label,
        "time": time_label,
        "weather": weather,
        "calendar_count": len(calendar_events),
        "calendar_events": calendar_events,
        "reminders_count": len(waiting),
        "reminders": [{"text": w.get("text", ""), "at": w.get("at", 0)} for w in waiting[:5]],
        "notes_count": len(notes),
        "notes": [{"text": n.get("text", "")} for n in notes],
        "meetings_count": len(recent_meetings),
        "meetings": recent_meetings,
        "voice_briefing": bool(st["prefs"].get("voice_briefing")),
        "quiet_now": in_quiet_hours(now_local.tm_hour, st["prefs"]["quiet_start"], st["prefs"]["quiet_end"]),
        "summary_text": " ".join(parts),
    }
