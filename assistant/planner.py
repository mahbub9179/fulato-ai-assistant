"""Reminders, alarms, scheduled tasks, notes and Telegram, all kept on this PC.

data/schedule.json  what to do and when (reminders, alarms, tasks the assistant does by itself)
data/notes.json     notes the user dictates
data/telegram.json  the user's own Telegram bot (free, made with @BotFather) and where to send

A task is an instruction the assistant carries out at that time with its normal tools, for example
"send C:\\Reports\\may.pdf to Telegram". Items that were due while the PC was off run if they are less than
15 minutes late; older ones are reported as missed.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import mimetypes
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .config import DATA
from . import secure

log = logging.getLogger("assistant.planner")
RUNS = DATA / "schedule-runs.json"  # what ran when, and how it ended
KEEP_RUNS, TRIES, WAITS = 300, 3, (30, 120)  # a timed task is tried 3 times, after 30 seconds and 2 minutes
SCHEDULE, NOTES, TELEGRAM = DATA / "schedule.json", DATA / "notes.json", DATA / "telegram.json"
_lock = threading.RLock()
_ctx: dict = {"asst": None}
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def _read(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write(p: Path, data) -> None:
    DATA.mkdir(exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


# ── time words ───────────────────────────────────────────────────────────────
UNITS = {"sec": 1, "second": 1, "সেকেন্ড": 1, "min": 60, "minute": 60, "মিনিট": 60, "hour": 3600, "hr": 3600,
         "ঘন্টা": 3600, "ঘণ্টা": 3600, "day": 86400, "দিন": 86400, "week": 604800, "সপ্তাহ": 604800}


def parse_when(when: str, now: dt.datetime | None = None) -> dt.datetime:
    """'2026-12-04 18:30', '18:30', '6:30 pm', 'in 10 minutes', '10 মিনিট পরে', 'tomorrow 9:00'."""
    now = now or dt.datetime.now()
    s = str(when or "").strip().translate(BN_DIGITS).lower()
    if not s:
        raise ValueError("no time given")
    # "রাত ১০টা ৩০ মিনিটে" = 22:30, "৭টায়" = 7:00, "7 o'clock" = 7:00
    s = re.sub(r"(?<![:.\d])(\d{1,2})\s*(?:টা|টায়|টায়)\s*(\d{1,2})\s*(?:মিনিট\S*)?", r"\1:\2 ", s)
    s = re.sub(r"(?<![:.\d])(\d{1,2})\s*(?:টায়|টায়|টা|বাজে|o'?\s?clock)", r"\1:00", s)
    total, found = 0.0, False
    for n, unit in re.findall(r"(\d+(?:\.\d+)?)\s*([a-z\u0980-\u09ff]+)", s):
        for k, sec in UNITS.items():
            if unit.startswith(k):
                total += float(n) * sec
                found = True
                break
    if found and (re.search(r"\b(in|after)\b|পরে|পর", s) or not re.search(r"\d[:.]\d", s)):
        return now + dt.timedelta(seconds=total)
    from dateutil import parser
    day_shift = 1 if re.search(r"tomorrow|আগামীকাল|কাল", s) else 0
    s2 = re.sub(r"tomorrow|today|আগামীকাল|আজ|কাল|at\b|সকাল|দুপুর|বিকাল|বিকেল|সন্ধ্যা|রাত|টায়|টা|বাজে|বাজলে|এ\b", " ", s)
    s2 = re.sub(r"(\d+)\s*[:.]\s*(\d+)", r"\1:\2", s2)
    pm = re.search(r"বিকাল|বিকেল|সন্ধ্যা|রাত", s) and not re.search(r"\b(am|pm)\b", s)
    t = parser.parse(s2, default=now.replace(second=0, microsecond=0), fuzzy=True)
    if pm and t.hour < 12:
        t = t.replace(hour=t.hour + 12)
    if re.search(r"দুপুর", s) and t.hour < 11:
        t = t.replace(hour=t.hour + 12)
    t += dt.timedelta(days=day_shift)
    has_date = bool(re.search(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec", s))
    if t <= now and not has_date and not day_shift:
        t += dt.timedelta(days=1)  # "at 7:00" when it is already past 7 means tomorrow
    return t


def _say_time(t: float) -> str:
    d = dt.datetime.fromtimestamp(t)
    today = dt.date.today()
    day = "today" if d.date() == today else "tomorrow" if d.date() == today + dt.timedelta(days=1) else d.strftime("%a %d %b")
    return f"{day} at {d:%I:%M %p}".replace(" 0", " ")


# ── schedule ─────────────────────────────────────────────────────────────────
def items() -> list[dict]:
    return _read(SCHEDULE, [])


def _uid() -> str:
    from .tools import who
    return who()["uid"]


def mine() -> list[dict]:
    """The schedule of whoever is asking: a customer only sees their own, the owner and admins see the PC's."""
    uid = _uid()
    return [i for i in items() if i.get("uid", "") == uid]


def _add(kind: str, when: str, text: str, repeat: str = "none") -> dict:
    from .tools import who
    t = parse_when(when)
    repeat = repeat if repeat in ("none", "daily", "weekdays", "weekly") else "none"
    it = {"id": secrets.token_hex(3), "kind": kind, "text": str(text)[:500], "at": t.timestamp(), "repeat": repeat,
          "status": "waiting", "created": time.time(), **({"uid": _uid()} if _uid() else {}),
          **({"remote": True} if who()["remote"] else {})}
    with _lock:
        all_ = items() + [it]
        _write(SCHEDULE, all_)
    _changed()
    return it


def _admin(i: dict) -> dict | None:
    """The admin an item belongs to (looked up now, so an account that is no longer admin loses this), or None for a
    member's. Without an account it was set on this PC itself, by voice: the owner's."""
    from . import accounts
    if not i.get("uid"):
        return {}
    return next((u for u in accounts.users() if u["id"] == i["uid"] and u.get("role") == "admin" and not u.get("disabled")), None)


def runs() -> list[dict]:
    """What ran for whoever is asking, newest first."""
    uid = _uid()
    return [r for r in reversed(_read(RUNS, [])) if r.get("uid", "") == uid][:100]


def _run_save(r: dict) -> None:
    with _lock:
        all_ = [x for x in _read(RUNS, []) if x["id"] != r["id"]] + [r]
        _write(RUNS, all_[-KEEP_RUNS:])
    _changed()


def _run_new(i: dict, status: str, note: str = "") -> dict:
    r = {"id": secrets.token_hex(4), "item": i["id"], "kind": i["kind"], "text": i["text"], "due": i["at"], "started": time.time(),
         "ended": 0 if status == "running" else time.time(), "status": status, "tries": 1, "note": note[:600],
         **({"uid": i["uid"]} if i.get("uid") else {})}
    _run_save(r)
    return r


def run_again(rid: str) -> str:
    """The owner's "Run again" on a task that failed or was missed."""
    r = next((x for x in runs() if x["id"] == rid), None)
    if not r or r["kind"] != "task" or r["status"] not in ("failed", "missed") or "planner" not in _ctx:
        raise ValueError("That task cannot be run again.")
    from .tools import who
    i = {"id": r["item"], "kind": "task", "text": r["text"], "at": time.time(), **({"uid": r["uid"]} if r.get("uid") else {}),
         **({"remote": True} if who()["remote"] else {})}
    threading.Thread(target=_ctx["planner"]._fire, args=(i,), daemon=True).start()
    return "Started. The result appears under Runs."


def _changed():
    a = _ctx.get("asst")
    if a:
        a.hub.emit("schedule")


def set_reminder(when: str, text: str, repeat: str = "none") -> str:
    """Remind the user about something at a time (spoken on the PC and shown in the app).

    Args:
        when: Local time like "2026-12-04 18:30" (24-hour), or "in 10 minutes", "tomorrow 9:00".
        text: What to remind, in the user's language, e.g. "Call mother".
        repeat: none, daily, weekdays or weekly.
    """
    it = _add("remind", when, text, repeat)
    return f"Reminder set for {_say_time(it['at'])}: {it['text']} (id {it['id']})."


def set_alarm(when: str, label: str = "", repeat: str = "none") -> str:
    """Set an alarm that rings on the PC at a time.

    Args:
        when: Local time like "2026-12-05 06:30" (24-hour), or "in 20 minutes".
        label: Optional name, e.g. "Wake up".
        repeat: none, daily, weekdays or weekly.
    """
    it = _add("alarm", when, label or "Alarm", repeat)
    return f"Alarm set for {_say_time(it['at'])} (id {it['id']})."


def schedule_task(when: str, task: str, repeat: str = "none") -> str:
    """Do a job by yourself later, at a set time, with your tools (open, send, upload, play...). Use this when the
    user says "at 5 pm send this file to Telegram", "every morning at 8 read me the news" and so on.

    Args:
        when: Local time like "2026-12-04 17:00" (24-hour), or "in 2 hours".
        task: The full instruction to carry out then, with full file paths and names, e.g.
            "Send C:\\Users\\me\\Documents\\report.pdf to Telegram with the caption 'May report'".
        repeat: none, daily, weekdays or weekly.
    """
    it = _add("task", when, task, repeat)
    return f"Okay, I'll do it {_say_time(it['at'])} (id {it['id']})."


def list_schedule() -> str:
    """List the reminders, alarms and scheduled tasks that are still waiting."""
    w = [i for i in mine() if i["status"] == "waiting"]
    if not w:
        return "Nothing is scheduled."
    return "\n".join(f"{i['id']}: {i['kind']} {_say_time(i['at'])}"
                     f"{'' if i['repeat'] == 'none' else ' (' + i['repeat'] + ')'} - {i['text']}"
                     for i in sorted(w, key=lambda i: i["at"]))


def cancel_schedule(which: str) -> str:
    """Cancel a reminder, alarm or scheduled task.

    Args:
        which: Its id from list_schedule, or words from its text. "all" cancels everything.
    """
    which = str(which).strip().lower()
    with _lock:
        all_ = items()
        uid = _uid()
        hit = [i for i in all_ if i["status"] == "waiting" and i.get("uid", "") == uid and
               (which == "all" or i["id"] == which or which in i["text"].lower())]
        for i in hit:
            i["status"] = "cancelled"
            i["cancelled"] = time.time()
        _write(SCHEDULE, all_)
    _changed()
    return f"Cancelled {len(hit)}." if hit else "I couldn't find that in the schedule."


# ── notes ────────────────────────────────────────────────────────────────────
def _mine_note(n: dict) -> bool:
    """A member's notes carry their account; the ones without belong to the owner. Nobody sees the other's."""
    from .tools import is_member
    return n.get("uid", "") == (_uid() if is_member() else "")


def notes() -> list[dict]:
    return [n for n in _read(NOTES, []) if _mine_note(n)]


def add_note(text: str) -> str:
    """Write down a note or to-do for the user (saved on this PC).

    Args:
        text: The note, in the user's own words.
    """
    with _lock:
        from .tools import is_member
        new = {"id": secrets.token_hex(3), "text": str(text)[:2000], "t": time.time(), "done": False, **({"uid": _uid()} if is_member() else {})}
        kept = (notes() + [new])[-500:]
        _write(NOTES, [n for n in _read(NOTES, []) if not _mine_note(n)] + kept)
    _changed()
    return "Noted."


def list_notes(search: str = "") -> str:
    """Read the user's notes and to-dos.

    Args:
        search: Optional words to look for.
    """
    ns = [n for n in notes() if not search or search.lower() in n["text"].lower()]
    if not ns:
        return "No notes yet." if not search else "No matching notes."
    return "\n".join(f"{n['id']}: {'[done] ' if n.get('done') else ''}{n['text']}" for n in ns[-30:])


def delete_note(which: str) -> str:
    """Delete a note (or mark a to-do done).

    Args:
        which: The note id, or words from the note.
    """
    w = str(which).strip().lower()
    with _lock:
        ns = _read(NOTES, [])
        keep = [n for n in ns if not (_mine_note(n) and (n["id"] == w or w in n["text"].lower()))]
        _write(NOTES, keep)
    _changed()
    return f"Deleted {len(ns) - len(keep)} note(s)." if len(keep) != len(ns) else "No such note."


# ── Telegram (the user's own bot) ────────────────────────────────────────────
def tg_conf() -> dict:
    c = _read(TELEGRAM, {"token": "", "chats": {}, "default": ""})
    c["token"] = secure.unseal(c.get("token", ""))
    return c


def _tg_write(c: dict) -> None:
    _write(TELEGRAM, {**c, "token": secure.seal(c.get("token", ""))})


def _tg(method: str, fields: dict | None = None, file: Path | None = None) -> dict:
    c = tg_conf()
    if not c.get("token"):
        raise RuntimeError("Telegram is not set up. Add your bot in Settings > Tasks > Telegram.")
    url = f"https://api.telegram.org/bot{c['token']}/{method}"
    if file is None:
        data = urllib.parse.urlencode(fields or {}).encode() if fields else None
        req = urllib.request.Request(url, data=data)
    else:
        bnd = "----mahbub" + secrets.token_hex(8)
        body = b""
        for k, v in (fields or {}).items():
            body += f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        kind = "photo" if file.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else \
            "video" if file.suffix.lower() in (".mp4", ".mov") else "document"
        name = file.name.replace('"', "")
        body += (f"--{bnd}\r\nContent-Disposition: form-data; name=\"{kind}\"; filename=\"{name}\"\r\n"
                 f"Content-Type: {mimetypes.guess_type(name)[0] or 'application/octet-stream'}\r\n\r\n").encode()
        body += file.read_bytes() + f"\r\n--{bnd}--\r\n".encode()
        req = urllib.request.Request(url.rsplit("/", 1)[0] + "/send" + kind.capitalize(), data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        d = json.loads(e.read() or b"{}")
    if not d.get("ok"):
        raise RuntimeError("Telegram said: " + str(d.get("description", "error")))
    return d


def tg_set_token(token: str) -> dict:
    token = str(token or "").strip()
    if not re.fullmatch(r"\d{5,12}:[\w-]{30,60}", token):
        raise ValueError("That doesn't look like a bot token (it looks like 123456789:ABC...).")
    c = tg_conf()
    c["token"] = token
    _tg_write(c)
    try:
        me = _tg("getMe")["result"]
    except Exception:
        c["token"] = ""
        _tg_write(c)
        raise
    c["bot"] = me.get("username", "")
    _tg_write(c)
    return tg_public()


def tg_find_chats() -> dict:
    """Chats that have sent the bot a message (or added it to a group/channel)."""
    c = tg_conf()
    for u in _tg("getUpdates", {"limit": 100}).get("result", []):
        m = u.get("message") or u.get("channel_post") or u.get("my_chat_member") or {}
        ch = m.get("chat") or {}
        if ch.get("id"):
            name = ch.get("title") or " ".join(x for x in (ch.get("first_name"), ch.get("last_name")) if x) \
                or ch.get("username") or str(ch["id"])
            c["chats"][name] = ch["id"]
    if c["chats"] and not c.get("default"):
        c["default"] = next(iter(c["chats"]))
    _tg_write(c)
    return tg_public()


def tg_set_default(name: str) -> dict:
    c = tg_conf()
    if name in c["chats"]:
        c["default"] = name
        _tg_write(c)
    return tg_public()


def tg_public() -> dict:
    c = tg_conf()
    return {"ready": bool(c.get("token")), "bot": c.get("bot", ""), "chats": list(c.get("chats", {})),
            "default": c.get("default", "")}


def telegram_send(text: str = "", file_path: str = "", chat: str = "") -> str:
    """Send a message and/or a file (document, photo, video) to Telegram with the user's own bot.

    Args:
        text: Message text, or the caption of the file.
        file_path: Full path of a file to upload (optional).
        chat: Chat name from the saved list (optional; the default chat if empty).
    """
    c = tg_conf()
    chats = c.get("chats", {})
    target = chats.get(chat) or next((v for k, v in chats.items() if chat and chat.lower() in k.lower()), None) \
        or chats.get(c.get("default", "")) or (chat if re.fullmatch(r"-?\d+|@\w+", chat or "") else None)
    if not target:
        return "No Telegram chat is set. In Settings > Tasks > Telegram, send your bot a message and press Find chats."
    try:
        if file_path:
            p = Path(os.path.expandvars(file_path)).expanduser()
            if not p.is_file():
                return f"File not found: {file_path}"
            if p.stat().st_size > 50 * 1024 * 1024:
                return "Telegram bots can send files up to 50 MB; this file is larger."
            _tg("sendDocument", {"chat_id": target, "caption": text[:1000]} if text else {"chat_id": target}, p)
            return f"Sent {p.name} to Telegram."
        if not text:
            return "Nothing to send."
        _tg("sendMessage", {"chat_id": target, "text": text[:4000]})
        return "Sent to Telegram."
    except Exception as e:
        return f"Telegram failed: {e}"


def chime(kind: str = "remind") -> None:
    """A soft two-note chime (reminder) or a brighter ring (alarm)."""
    import numpy as np
    import sounddevice as sd
    sr = 24000
    notes = [(880, 0.16), (1318, 0.28)] if kind != "alarm" else [(1046, 0.12), (1318, 0.12), (1568, 0.22)] * 2
    out = []
    for f, d in notes:
        t = np.arange(int(sr * d)) / sr
        out += [0.45 * np.sin(2 * np.pi * f * t) * np.exp(-t * 6), np.zeros(int(sr * 0.04))]
    sd.play(np.concatenate(out).astype(np.float32), sr)
    sd.wait()


# ── the clock ────────────────────────────────────────────────────────────────
class Planner(threading.Thread):
    def __init__(self, asst):
        super().__init__(daemon=True, name="planner")
        self.asst = asst
        _ctx["asst"] = asst
        _ctx["planner"] = self

    def _recover(self) -> None:
        """A task that was running when FULATO closed did not finish: say so, and never repeat it silently."""
        for r in _read(RUNS, []):
            if r["status"] == "running":
                self._failed({**r, "at": r["due"]}, r, "FULATO was closed before it finished.")

    def run(self) -> None:
        self.asst.ready.wait()
        self._recover()
        first = True
        while True:
            try:
                self._tick(first)
            except Exception:
                log.exception("planner tick failed")
            try:
                from . import briefing
                briefing.tick(self.asst)
            except Exception:
                log.exception("routines tick failed")
            first = False
            time.sleep(5)

    def _tick(self, first: bool) -> None:
        now = time.time()
        due, missed = [], []
        with _lock:
            all_ = items()
            for i in all_:
                if i["status"] != "waiting" or i["at"] > now:
                    continue
                if now - i["at"] > 15 * 60:
                    missed.append(dict(i))
                else:
                    due.append(dict(i))
                self._next(i)
            if due or missed:
                _write(SCHEDULE, all_)
        if due or missed:
            _changed()
        for i in missed:
            _run_new(i, "missed", "The PC was off or FULATO was closed at that time.")
            if _admin(i) is None:  # a customer's: show it in their app, never spoken on the owner's PC
                self.asst.hub.emit("alert", to=i["uid"], kind=i["kind"], text=i["text"], id=i["id"], missed=True)
                continue
            self.asst.pc_queue.put((f"While the PC was off you had a {i['kind']} at {_say_time(i['at'])}: "
                                    f"{i['text']}", "__say__", None))
        for i in due:
            threading.Thread(target=self._fire, args=(i,), daemon=True).start()

    @staticmethod
    def _next(i: dict) -> None:
        """Mark done, or move a repeating item to its next time."""
        if i["repeat"] == "none":
            i["status"] = "done"
            return
        t = dt.datetime.fromtimestamp(i["at"])
        step = 7 if i["repeat"] == "weekly" else 1
        while t.timestamp() <= time.time():
            t += dt.timedelta(days=step)
            while i["repeat"] == "weekdays" and t.weekday() >= 5:
                t += dt.timedelta(days=1)
        i["at"] = t.timestamp()

    def _fire(self, i: dict) -> None:
        a = self.asst
        log.info("due: %s %s", i["kind"], i["text"][:80])
        a.hub.emit("alert", to=i.get("uid") or "admin", kind=i["kind"], text=i["text"], id=i["id"], at=i["at"])
        if i["kind"] in ("alarm", "remind"):
            _run_new(i, "done")
        admin = _admin(i)
        if admin is None:  # a customer's: shown in their app only, nothing runs or speaks on the owner's PC
            return
        if i["kind"] in ("alarm", "remind"):
            a.pc_queue.put((i["text"], "__alarm__" if i["kind"] == "alarm" else "__remind__", None))
            return
        from . import tools
        tools.set_who(admin, bool(i.get("remote"))) if admin else None  # this thread acts as the account that asked
        r = _run_new(i, "running")
        for n in range(TRIES):
            r["tries"], why = n + 1, []
            if a.brain:
                a.brain.acted = []
            result = a.ask("(This is a scheduled task the user gave you earlier. Do it now with your tools, then report "
                           f"the result in one short sentence.) {i['text']}", "schedule", failed=why)
            if not why:
                r.update(status="done", ended=time.time(), note=result[:600])
                _run_save(r)
                a.pc_queue.put((result, "__say__", None))
                return
            acted = getattr(a.brain, "acted", []) if a.brain else []
            if acted:  # it already did something, for example sent a file: doing it twice is worse
                why[0] += f" It was not repeated, because this was already done: {', '.join(acted)}."
                break
            if n < TRIES - 1:
                r["note"] = f"Try {n + 1} did not work: {why[0]}"[:600]
                _run_save(r)
                time.sleep(WAITS[n])
        self._failed(i, r, why[0])

    def _failed(self, i: dict, r: dict, why: str) -> None:
        r.update(status="failed", ended=time.time(), note=why[:600])
        _run_save(r)
        self.asst.hub.emit("alert", to=i.get("uid") or "admin", kind=i["kind"], text=i["text"], id=i["id"], at=i["at"], failed=why[:300])
        if _admin(i) is not None:
            self.asst.pc_queue.put((f"The timed task did not work: {i['text'][:120]}", "__say__", None))
