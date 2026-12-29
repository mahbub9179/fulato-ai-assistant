"""Emergency stop and owner approval.

Emergency stop: one switch that immediately blocks every tool that can act on the PC (for everyone, owner
included), kills commands that are still running and stops speech. It stays on (even after a restart) until the
owner turns it off.

Approval: a sensitive action (run a command, write a file, shut down) asked for from a phone or another device has
to be allowed on this PC first. The request waits up to WAIT seconds; no answer means no."""
import secrets
import threading
import time

from .config import DATA

FLAG = DATA / "emergency_stop.flag"
WAIT = 90
_hub = None
_pending: dict[str, dict] = {}
_lock = threading.Lock()


def attach(hub) -> None:
    global _hub
    _hub = hub


# ── emergency stop ───────────────────────────────────────────────────────────
def halted() -> bool:
    return FLAG.exists()


def halt(on: bool) -> None:
    if on:
        DATA.mkdir(exist_ok=True)
        FLAG.write_text(str(time.time()), encoding="utf-8")
        from .skills import kill_running
        kill_running()
        try:
            from .screen_pilot import pilot
            pilot.stop("Emergency Stop activated")
        except Exception:
            pass
        try:  # the assistant's browser window stops too
            from .browser import shutdown
            threading.Thread(target=shutdown, daemon=True).start()
        except Exception:
            pass
        with _lock:  # refuse everything still waiting for approval
            for p in _pending.values():
                p["allow"] = False
                p["event"].set()
    else:
        FLAG.unlink(missing_ok=True)
    if _hub:
        _hub.emit("halt", to="admin", on=on)


# ── approvals ────────────────────────────────────────────────────────────────
def ask(tool: str, args: dict, who: dict) -> bool:
    """Ask the owner on this PC to allow an action. Blocks until answered or WAIT seconds pass."""
    if not _hub:
        return False
    aid = secrets.token_hex(6)
    p = {"event": threading.Event(), "allow": False}
    with _lock:
        _pending[aid] = p
    _hub.emit("approval", to="local_admin", id=aid, tool=tool, who=who.get("name") or "an admin on another device",
              args={k: str(v)[:400] for k, v in (args or {}).items()}, wait=WAIT)
    try:
        p["event"].wait(WAIT)
        return bool(p["allow"])
    finally:
        with _lock:
            _pending.pop(aid, None)
        _hub.emit("approval_done", to="local_admin", id=aid)


def answer(aid: str, allow: bool) -> bool:
    with _lock:
        p = _pending.get(aid)
    if not p:
        return False
    p["allow"] = bool(allow) and not halted()
    p["event"].set()
    return True
