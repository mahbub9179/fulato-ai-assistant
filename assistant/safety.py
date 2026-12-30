"""Emergency stop and owner approval.

Emergency stop: one switch that immediately blocks every tool that can act on the PC (for everyone, owner
included), kills commands that are still running and stops speech. It stays on (even after a restart) until the
owner turns it off.

Approval: a sensitive action (run a command, write a file, shut down) asked for from a phone or another device has
to be allowed on this PC first. The request waits up to WAIT seconds; no answer means no."""
import json
import secrets
import threading
import time

from .config import DATA

FLAG = DATA / "emergency_stop.flag"
SOS_FILE = DATA / "sos_lockdown.json"
WAIT = 90
SOS_UNLOCK_MAX_FAILS = 5
SOS_UNLOCK_WINDOW_S = 600
_hub = None
_pending: dict[str, dict] = {}
_unlock_fails: list[float] = []
_lock = threading.Lock()


def attach(hub) -> None:
    global _hub
    _hub = hub


# ── emergency stop ───────────────────────────────────────────────────────────
def halted() -> bool:
    return FLAG.exists() or sos_active()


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


# ── hard-level SOS lockdown ──────────────────────────────────────────────────
def sos_active() -> bool:
    return SOS_FILE.is_file()


def sos_info() -> dict | None:
    if not SOS_FILE.is_file():
        return None
    try:
        raw = json.loads(SOS_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {**raw, "active": True}
    except Exception:
        pass
    return {"active": True, "activated_at": 0.0, "actor": "unknown", "reason": "Lockdown flag present"}


def sos_activate(actor: str = "admin", reason: str = "", keep_session_token: str = "", hub=None, ip: str = "") -> dict:
    """Activate Hard-Level SOS Lockdown: halt all PC actions, revoke sessions & devices, drop remote sockets."""
    from . import accounts, devices, remote_relay, security_audit

    halt(True)
    revoked_sessions = accounts.revoke_all_sessions(keep_token=keep_session_token)
    try:
        paired_before = len(devices.listing())
    except Exception:
        paired_before = 0
    devices.revoke_all()
    revoked_remote = remote_relay.revoke_all_devices()

    target_hub = hub or _hub
    if target_hub and hasattr(target_hub, "drop_remote"):
        try:
            target_hub.drop_remote()
        except Exception:
            pass

    info = {
        "active": True,
        "activated_at": round(time.time(), 2),
        "actor": str(actor or "admin")[:100],
        "reason": str(reason or "Manual Hard SOS Lockdown")[:160],
        "revoked_sessions": int(revoked_sessions),
        "revoked_devices": int(paired_before),
        "revoked_remote": int(revoked_remote),
    }
    DATA.mkdir(exist_ok=True)
    tmp = SOS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(SOS_FILE)

    security_audit.record(
        "sos_activated",
        actor=info["actor"],
        ip=ip,
        severity="critical",
        detail=f"{info['reason']} (sessions={revoked_sessions}, lan={paired_before}, remote={revoked_remote})",
    )
    if target_hub:
        target_hub.emit("sos", to="admin", active=True, info=info)
    return info


def sos_unlock(uid: str, password: str, is_local: bool, ip: str = "") -> dict:
    """Lift Hard SOS Lockdown — strictly local PC + valid admin password + brute-force limit."""
    from . import accounts, security_audit

    if not is_local:
        security_audit.record("sos_unlock_failed", actor=uid or "unknown", ip=ip, severity="warn",
                              detail="Blocked remote SOS unlock attempt")
        raise PermissionError("SOS Lockdown can only be lifted on this PC.")

    now = time.time()
    with _lock:
        _unlock_fails[:] = [t for t in _unlock_fails if now - t < SOS_UNLOCK_WINDOW_S]
        if len(_unlock_fails) >= SOS_UNLOCK_MAX_FAILS:
            security_audit.record("sos_unlock_failed", actor=uid or "unknown", ip=ip, severity="warn",
                                  detail="SOS unlock rate-limited")
            raise RuntimeError("Too many failed unlock attempts. Wait 10 minutes.")

    if not accounts.verify_user_password(uid, password):
        with _lock:
            _unlock_fails.append(time.time())
        security_audit.record("sos_unlock_failed", actor=uid or "unknown", ip=ip, severity="warn",
                              detail="Incorrect admin password")
        raise ValueError("Incorrect admin password.")

    with _lock:
        _unlock_fails.clear()
    SOS_FILE.unlink(missing_ok=True)
    halt(False)
    security_audit.record("sos_cleared", actor=uid or "admin", ip=ip, severity="info",
                          detail="Hard SOS Lockdown lifted on host PC")
    if _hub:
        _hub.emit("sos", to="admin", active=False, info=None)
    return {"active": False, "halted": False}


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
