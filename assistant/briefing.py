"""The morning summary and the routines: made by themselves at their time, each for its own account.

Strictly per-account storage under `data/routines/<safe_uid>.json`.
Respects quiet hours (default 22:00–07:00) and never speaks aloud unprompted
unless the user explicitly enables `voice_briefing`. A routine that was due while the PC was off is made up to three
hours later. The clock in planner.py calls `tick` every few seconds.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import secrets
import threading
import time
from pathlib import Path

from . import config, meetings, planner, workspace as ws

log = logging.getLogger("assistant.briefing")
LATE = 3 * 3600   # a routine due while the PC was off is still made this much later
OWN_MAX, KEEP = 20, 30
CADENCES = ("daily", "weekdays", "weekly")
_lock = threading.RLock()
_running: set[tuple[str, str]] = set()

TEMPLATES: dict[str, dict] = {
    "morning_digest": {
        "id": "morning_digest",
        "name": "Morning Digest",
        "description": "Weather, calendar, reminders and notes for today, with what matters from your memory.",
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
        "description": "What is new about one topic, with its sources.",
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
            rid: {"enabled": False, "time": meta["default_time"], "topic": "", "day": 4, "last_run": 0.0, "since": 0.0, "done_for": 0.0}
            for rid, meta in TEMPLATES.items()
        },
        "own": [],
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
                        "day": _day(r.get("day", 4)),
                        "last_run": float(r.get("last_run") or 0.0),
                        "since": float(r.get("since") or 0.0),
                        "done_for": float(r.get("done_for") or 0.0),
                    }
        if isinstance(raw.get("own"), list):
            base["own"] = [_clean_own(r) for r in raw["own"] if isinstance(r, dict) and r.get("id")][:OWN_MAX]
        if isinstance(raw.get("history"), list):
            base["history"] = raw["history"][-KEEP:]
        return base
    except Exception:
        return base


def _save(uid: str, state: dict) -> dict:
    p = _file(uid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return state


def _day(v) -> int:
    try:
        return max(0, min(6, int(v)))
    except (TypeError, ValueError):
        return 4


def _clock(v: str, default: str = "") -> str:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(v or "").strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        if default:
            return default
        raise ValueError("Choose a time, for example 08:30.")
    return f"{int(m[1]):02d}:{m[2]}"


def _clean_own(r: dict) -> dict:
    return {
        "id": str(r["id"])[:16],
        "name": " ".join(str(r.get("name") or "").split())[:60] or "My routine",
        "prompt": str(r.get("prompt") or "").strip()[:1000],
        "cadence": r.get("cadence") if r.get("cadence") in CADENCES else "daily",
        "day": _day(r.get("day", 4)),
        "time": _clock(r.get("time"), "09:00"),
        "enabled": bool(r.get("enabled", True)),
        "last_run": float(r.get("last_run") or 0.0),
        "since": float(r.get("since") or 0.0),
        "done_for": float(r.get("done_for") or 0.0),
    }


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
            "day": rec.get("day", 4),
            "last_run": float(rec.get("last_run") or 0.0),
            "running": (_safe_uid(uid), rid) in _running,
        })
    own = [{**{k: r[k] for k in ("id", "name", "prompt", "cadence", "day", "time", "enabled", "last_run")}, "own": True,
            "running": (_safe_uid(uid), r["id"]) in _running} for r in st["own"]]
    return {
        "prefs": st["prefs"],
        "quiet_now": in_quiet_hours(time.localtime().tm_hour, st["prefs"]["quiet_start"], st["prefs"]["quiet_end"]),
        "routines": rows + own,
        "history": st["history"][-10:][::-1],
    }


def _find(st: dict, key: str) -> dict:
    rec = st["routines"].get(key) or next((r for r in st["own"] if r["id"] == key), None)
    if rec is None:
        raise ValueError("Unknown routine template.")
    return rec


def _name(st: dict, key: str) -> str:
    return TEMPLATES[key]["name"] if key in TEMPLATES else _find(st, key)["name"]


def toggle_routine(uid: str, rid: str, enabled: bool, schedule_time: str = "", topic: str = "", day=None) -> dict:
    key = str(rid or "").strip()
    with _lock:
        st = _load(uid)
        rec = _find(st, key)
        if schedule_time:
            rec["time"] = _clock(schedule_time)
        if topic is not None and topic != "":
            rec["topic"] = " ".join(str(topic).split()).strip()[:120]
        if day is not None:
            rec["day"] = _day(day)
        if enabled and key == "topic_tracker" and not rec["topic"]:
            raise ValueError("Write the topic first.")
        rec["enabled"] = bool(enabled)
        rec["since"] = round(time.time(), 2)  # from now on: a time already past today is for tomorrow
        _save(uid, st)
    return get_state(uid)


def save_own(uid: str, body: dict) -> dict:
    """Makes a routine of the user's own, or changes one (body has its id)."""
    prompt = str(body.get("prompt") or "").strip()
    if len(prompt) < 4:
        raise ValueError("Write what FULATO should do.")
    with _lock:
        st = _load(uid)
        old = next((r for r in st["own"] if r["id"] == body.get("id")), None)
        if old is None and len(st["own"]) >= OWN_MAX:
            raise ValueError(f"You can keep {OWN_MAX} routines of your own. Delete one first.")
        rec = _clean_own({**(old or {}), "id": old["id"] if old else "own-" + secrets.token_hex(4), "prompt": prompt,
                          "name": body.get("name") or " ".join(prompt.split())[:40], "cadence": body.get("cadence"), "day": body.get("day", 4),
                          "time": _clock(body.get("time")), "enabled": body.get("enabled", True), "since": round(time.time(), 2)})
        st["own"] = [rec if r["id"] == rec["id"] else r for r in st["own"]] if old else st["own"] + [rec]
        _save(uid, st)
    return {**get_state(uid), "id": rec["id"]}


def delete_own(uid: str, rid: str) -> dict:
    with _lock:
        st = _load(uid)
        st["own"] = [r for r in st["own"] if r["id"] != rid]
        _save(uid, st)
    return get_state(uid)


def seen(uid: str) -> dict:
    """The results were shown: they are not announced again."""
    with _lock:
        st = _load(uid)
        for h in st["history"]:
            h.pop("new", None)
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


def record_run(uid: str, rid: str, status: str, summary: str, new: bool = False) -> dict:
    key = str(rid or "").strip()
    with _lock:
        st = _load(uid)
        rec = _find(st, key)
        safe_summary = ws.safe_error(Exception(summary)) if status == "failed" else str(summary or "").strip()[:4000]
        now = round(time.time(), 2)
        rec["last_run"] = now
        st["history"] = (st.get("history") or [])[-(KEEP - 1):] + [{
            "id": key,
            "name": _name(st, key),
            "status": "failed" if status == "failed" else "done",
            "summary": safe_summary,
            "t": now,
            **({"new": True} if new else {}),
        }]
        _save(uid, st)
    return get_state(uid)


# ── the clock ───────────────────────────────────────────────────────────────
def last_due(rec: dict, cadence: str, now: float) -> float:
    """The newest moment, up to now, at which this routine should have run (0 if that is more than a week ago)."""
    h, m = map(int, _clock(rec.get("time"), "09:00").split(":"))
    today = dt.datetime.fromtimestamp(now)
    for back in range(8):
        d = (today - dt.timedelta(days=back)).replace(hour=h, minute=m, second=0, microsecond=0)
        if d.timestamp() > now or (cadence == "weekdays" and d.weekday() >= 5) or (cadence == "weekly" and d.weekday() != rec.get("day", 4)):
            continue
        return d.timestamp()
    return 0.0


def take_due(uid: str, now: float) -> list[str]:
    """The routines to make now. Each is marked first, so it is never made twice for the same time."""
    out = []
    with _lock:
        st = _load(uid)
        for key, rec, cadence in [(k, st["routines"][k], TEMPLATES[k]["cadence"]) for k in TEMPLATES] + [(r["id"], r, r["cadence"]) for r in st["own"]]:
            if not rec["enabled"]:
                continue
            at = last_due(rec, cadence, now)
            if at and now - at <= LATE and at > rec["since"] and at > rec["done_for"]:
                rec["done_for"] = at
                out.append(key)
        if out:
            _save(uid, st)
    return out


def tick(asst, now: float | None = None) -> None:
    from . import accounts, safety
    folder = config.DATA / "routines"
    if not folder.is_dir() or safety.halted():
        return
    for u in accounts.users():
        if u.get("disabled") or not (folder / f"{_safe_uid(u['id'])}.json").is_file():
            continue
        for key in take_due(u["id"], now or time.time()):
            start(asst, u, key)


def start(asst, user: dict, key: str, remote: bool = False) -> bool:
    """Makes one routine in the background; False if it is being made already."""
    mark = (_safe_uid(user["id"]), key)
    with _lock:
        _find(_load(user["id"]), key)
        if mark in _running:
            return False
        _running.add(mark)
    threading.Thread(target=_make, args=(asst, user, key, remote, mark), daemon=True, name="routine").start()
    return True


def _make(asst, user: dict, key: str, remote: bool, mark: tuple) -> None:
    from . import tools
    tools.set_who(user, remote)  # this thread works as the account the routine belongs to
    uid = user["id"]
    name, status, text = "Routine", "done", ""
    try:
        name = _name(_load(uid), key)
        text = make(asst, uid, key)
    except Exception as e:
        log.warning("routine %s failed: %s", key, type(e).__name__)
        status, text = "failed", str(e) or type(e).__name__
    finally:
        _running.discard(mark)
    try:
        st = record_run(uid, key, status, text, new=True)
    except ValueError:
        return  # deleted while it was being made
    text = st["history"][0]["summary"]
    asst.hub.emit("alert", to=uid, kind="routine", title=name, text=text if status == "done" else "", id=f"{key}-{int(time.time())}",
                  **({"failed": text} if status == "failed" else {}))
    if status == "done" and user.get("role") == "admin" and st["prefs"]["voice_briefing"] and not st["quiet_now"]:
        asst.pc_queue.put((text, "__say__", None))  # only the owner's own, and only when they asked for it


def _write(asst, want: str, facts: str) -> str:
    lang = str(asst.cfg.get("reply_language") or "auto")
    say = f"Write in {lang}." if lang.lower() != "auto" else "Write in the language most of the user's own notes, reminders and memory are in; English if there are none."
    r = ws.assist(asst, "write", f"{want}\n{say} Plain text only, no headings, no markdown marks. Use only the facts given and add nothing to them.", context=facts,
                  online=asst.online())
    return re.sub(r"(?m)^\s*[#*]+\s*|\*\*", "", r["text"]).strip()


def facts(uid: str, b: dict | None = None) -> str:
    from . import tools
    b = b or build_daily_briefing(uid)
    when = lambda t: time.strftime("%A %H:%M", time.localtime(t)) if t else "no time"
    lines = [f"Today: {b['date']}, {b['time']}"]
    if w := b["weather"]:
        lines.append(f"Weather in {w['city']}: {w['temp_c']} °C, {w['label']}")
    lines += [f"Calendar: {e.get('summary') or 'event'} at {(e.get('start') or {}).get('dateTime') or (e.get('start') or {}).get('date') or '?'}" if isinstance(e.get("start"), dict)
              else f"Calendar: {e.get('summary') or 'event'} at {e.get('start') or '?'}" for e in b["calendar_events"]]
    lines += [f"Reminder: {r['text']} ({when(r['at'])})" for r in b["reminders"]]
    lines += [f"Note: {n['text'][:300]}" for n in b["notes"]]
    lines += [f"Meeting: {m.get('title') or ''}" for m in b["meetings"]]
    lines += [f"Remembered about the user: {m[:200]}" for m in tools.active_memories()[-30:]]
    return "\n".join(lines)


def make(asst, uid: str, key: str) -> str:
    """The text of one routine, made now."""
    if key == "morning_digest":
        b = build_daily_briefing(uid)
        try:
            return _write(asst, "Write a short, warm morning summary for the user in 3 to 6 sentences, to be read or heard: the day, the weather, then what is planned and waiting. "
                          "Mention something remembered only if it matters today, such as a birthday or a deadline.", facts(uid, b)) or b["summary_text"]
        except Exception as e:  # no AI to write it: the plain facts are still useful
            log.info("plain morning summary (%s)", type(e).__name__)
            return b["summary_text"]
    if key == "daily_focus":
        return _write(asst, "From these facts choose the three most important things for the user to do today, in order, numbered 1 to 3, one short line each with the reason. "
                      "If there are fewer, list fewer. If there is nothing to do, say so in one sentence.", facts(uid))
    if key == "weekly_summary":
        return _write(asst, "Write a short summary of the user's week: what was noted and met, what was done, and what is coming. At most 8 sentences.",
                      facts(uid) + "\n" + "\n".join(f"Done: {r['text'][:200]}" for r in planner.runs()[:15] if r.get("status") == "done" and r.get("ended", 0) > time.time() - 7 * 86400))
    st = _load(uid)
    if key == "topic_tracker":
        topic = st["routines"][key]["topic"]
        if not topic:
            raise ValueError("Write the topic first.")
        if not asst.online():
            raise ValueError("This routine needs the internet.")
        src = ws.find_sources(f"{topic} latest news {time.strftime('%B %Y')}", "standard")
        if not src:
            return f"Nothing new was found about {topic}."
        text = _write(asst, f"What is new about: {topic}? Give up to five points, newest first, one line each, with the source's name. Leave out what is old or not about the topic.",
                      f"Today: {time.strftime('%Y-%m-%d')}\n" + "\n\n".join(f"{s['title']} | {s['source']} | {s['date'] or 'date unknown'}\n{(s['text'] or s['snippet'])[:1200]}" for s in src))
        return text + "\n\n" + "\n".join(dict.fromkeys(s["url"] for s in src[:5]))
    rec = _find(st, key)
    why: list = []
    text = asst.ask(f"{rec['name']}: {rec['prompt']}", "schedule", failed=why)
    if why:
        raise ValueError(why[0])
    return text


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
