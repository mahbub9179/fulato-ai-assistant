"""Privacy centre: where an account is signed in, a copy of its own data, and the owner's backup and restore.

Restore never touches a running FULATO. The backup is checked and unpacked next to the data; the next start puts it in
place, after copying every file it replaces to data/backups/before-restore-…  Files made after the backup stay."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from . import accounts, backup, planner
from .accounts import Problem
from .config import DATA

log = logging.getLogger("assistant.privacy")
# never in a backup: downloaded models and tools (they can be downloaded again), the browser's cookies, test rooms,
# and the Android signing key folder, which the owner keeps apart
SKIP = {"models", "browser", "runtime", "sandbox", "play-store", "restore-staging"}
STUDIO = "studio"
# a restore leaves these alone: who is signed in now, and the owner's safety switch
KEEP = {"sessions.json", "emergency_stop.flag", "restore-ready.json"}
_busy = threading.Lock()


# ── signed-in devices ────────────────────────────────────────────────────────
def _device(agent: str) -> str:
    a = agent or ""
    app = ("FULATO app" if "; wv)" in a or "Capacitor" in a else "FULATO for Windows" if "Electron" in a or "Tauri" in a else
           "Edge" if "Edg/" in a else "Opera" if "OPR/" in a else "Firefox" if "Firefox/" in a else
           "Chrome" if "Chrome/" in a else "Safari" if "Safari/" in a else "Unknown program")
    system = ("Android" if "Android" in a else "iPhone or iPad" if "iPhone" in a or "iPad" in a else
              "Windows" if "Windows" in a else "Mac" if "Mac OS" in a else "Linux" if "Linux" in a else "")
    return f"{app} on {system}" if system else app


def sessions(uid: str, token: str | None) -> list[dict]:
    now, mine = time.time(), accounts._token_key(token or "")
    out = [{"id": k[:16], "device": _device(s.get("agent", "")), "created": s.get("created", 0), "expires": s["expires"],
            "current": k == mine}
           for k, s in accounts._read(accounts.SESSIONS, {}).items() if s.get("uid") == uid and s.get("expires", 0) > now]
    return sorted(out, key=lambda s: (not s["current"], -s["created"]))


def end_session(uid: str, sid: str, token: str | None) -> str:
    """Sign one other device out. Returns the full key, so its live connection can be closed too."""
    with accounts._lock:
        ss = accounts._read(accounts.SESSIONS, {})
        k = next((k for k, s in ss.items() if len(sid) == 16 and k.startswith(sid) and s.get("uid") == uid), None)
        if not k:
            raise Problem("That device is already signed out.")
        if k == accounts._token_key(token or ""):
            raise Problem("This is the device you are using. Use Sign out instead.")
        del ss[k]
        accounts._write(accounts.SESSIONS, ss)
    return k


# ── a copy of my own data ────────────────────────────────────────────────────
def _owner(uid: str) -> bool:
    return uid == next((u["id"] for u in accounts.users() if u.get("role") == "admin"), "")


def export(user: dict, chat: list[dict], out: Path) -> Path:
    """Everything FULATO keeps about this account and nothing about another one. No password, key or sign-in token."""
    uid = user["id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", uid):
        raise Problem("Account not found.")
    mine = {uid, ""} if _owner(uid) else {uid}  # what was said to the PC itself has no account: it is the owner's

    def rows(p: Path) -> list:
        return [x for x in planner._read(p, []) if x.get("uid", "") in mine]
    memory = [accounts.DATA / "memory" / f"{uid}.json"] + ([accounts.DATA / "memory.json"] if _owner(uid) else [])
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name: str, data) -> None:
            z.writestr(name, json.dumps(data, ensure_ascii=False, indent=1))
        put("account.json", accounts.public_user(user))
        put("signed-in-devices.json", [{k: s[k] for k in ("device", "created", "expires")} for s in sessions(uid, None)])
        put("conversation.json", chat)
        put("reminders-and-tasks.json", rows(planner.SCHEDULE))
        put("runs.json", rows(planner.RUNS))
        put("notes.json", rows(planner.NOTES))
        for p in memory:
            if p.is_file():
                z.write(p, f"memory/{p.name}")
        for name, folder in (("workspace", accounts.DATA / "workspace" / uid), ("autopilot", accounts.DATA / "tasks" / uid)):
            for p in sorted(folder.rglob("*")) if folder.is_dir() else []:
                if p.is_file() and not p.is_symlink() and not p.name.endswith((".tmp", ".part")):
                    z.write(p, f"{name}/{p.relative_to(folder).as_posix()}")
        photo = accounts.user_photo(uid)
        if photo.is_file():
            z.write(photo, "photo.webp")
        z.writestr("README.txt", "This is a copy of what FULATO keeps about your account.\nNot inside: your password, API keys, "
                                 "sign-in tokens, and the files of the former Video Studio (they stay in data/studio on the PC).\n")
    return out


# ── the owner's backups ──────────────────────────────────────────────────────
def _folder() -> Path:
    return accounts.DATA / "backups"


def _path(name: str) -> Path:
    if not re.fullmatch(r"fulato-data-[0-9-]+\.zip(\.enc)?", name or ""):
        raise Problem("Backup not found.")
    p = _folder() / name
    if not p.is_file():
        raise Problem("Backup not found.")
    return p


def _dirs(root: Path) -> list[str]:
    return sorted(p.name for p in root.iterdir() if p.is_dir())


def backups() -> dict:
    items = [{"name": p.name, "size": p.stat().st_size, "created": p.stat().st_mtime, "locked": p.name.endswith(".enc")}
             for p in _folder().glob("fulato-data-*") if p.name.endswith((".zip", ".zip.enc"))] if _folder().is_dir() else []
    ready = planner._read(accounts.DATA / "restore-ready.json", {})
    return {"items": sorted(items, key=lambda i: -i["created"]), "waiting": ready.get("name", ""),
            "last": planner._read(accounts.DATA / "restore-last.json", {})}


def make_backup(passphrase: str, studio: bool) -> dict:
    if passphrase and len(passphrase) < 10:
        raise Problem("Use at least 10 characters to lock the backup, or leave it empty.")
    if not _busy.acquire(blocking=False):
        raise Problem("A backup or restore is already running.")
    try:
        r = backup.create_backup(accounts.DATA, _folder(), passphrase or None, skip=SKIP | (set() if studio else {STUDIO}))
        try:
            v = backup.verify_backup(Path(r["archive"]), passphrase or None)
        except Exception as e:
            Path(r["archive"]).unlink(missing_ok=True)
            Path(r["sha256_file"]).unlink(missing_ok=True)
            raise Problem("The backup did not pass its own check, so it was not kept. Try again.") from e
        return {"name": Path(r["archive"]).name, "files": v["extracted_files"], "size": Path(r["archive"]).stat().st_size}
    finally:
        _busy.release()


def delete_backup(name: str) -> None:
    p = _path(name)
    p.unlink()
    Path(str(p) + ".sha256").unlink(missing_ok=True)


def prepare_restore(name: str, passphrase: str) -> dict:
    """Check and unpack a backup. Nothing in use changes until FULATO starts again."""
    p, stage = _path(name), accounts.DATA / "restore-staging"
    if not _busy.acquire(blocking=False):
        raise Problem("A backup or restore is already running.")
    try:
        cancel_restore()
        try:
            r = backup.restore_backup(p, stage, passphrase or None)
        except ValueError as e:
            shutil.rmtree(stage, ignore_errors=True)
            raise Problem("Wrong password for this backup, or the file is damaged." if p.name.endswith(".enc")
                          else "This backup is damaged and cannot be used.") from e
        if not (stage / "users.json").is_file():
            shutil.rmtree(stage, ignore_errors=True)
            raise Problem("This is not a backup of FULATO's data.")
        planner._write(accounts.DATA / "restore-ready.json", {"name": name, "t": time.time()})
        return {"files": r["extracted_files"]}
    finally:
        _busy.release()


def cancel_restore() -> None:
    (accounts.DATA / "restore-ready.json").unlink(missing_ok=True)
    shutil.rmtree(accounts.DATA / "restore-staging", ignore_errors=True)


def apply_restore(data: Path = DATA) -> dict | None:
    """Called once at start, before anything reads the data. If one file fails, everything is put back as it was."""
    ready, stage = data / "restore-ready.json", data / "restore-staging"
    if not ready.is_file():
        return None
    name = planner._read(ready, {}).get("name", "")
    ready.unlink()  # one try only: a restore that fails must not run again at every start
    old = data / "backups" / ("before-restore-" + time.strftime("%Y%m%d-%H%M%S"))
    done: list[tuple[Path, Path | None]] = []
    result = {"name": name, "t": time.time(), "ok": False, "files": 0, "kept": old.name}
    try:
        files = [p for p in stage.rglob("*") if p.is_file() and p.relative_to(stage).as_posix() not in KEEP
                 and p.relative_to(stage).parts[0] not in SKIP | {"backups"}]
        if not files:
            raise RuntimeError("nothing to restore")
        for p in files:
            rel = p.relative_to(stage)
            target, copy = data / rel, None
            if target.exists():
                copy = old / rel
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, copy)
            target.parent.mkdir(parents=True, exist_ok=True)
            done.append((target, copy))
            os.replace(p, target)
        result.update(ok=True, files=len(files))
    except Exception as e:
        log.exception("restore failed, putting everything back")
        for target, copy in reversed(done):
            try:
                shutil.copy2(copy, target) if copy else target.unlink(missing_ok=True)
            except OSError:
                log.exception("could not put back %s", target)
        result["error"] = type(e).__name__
    shutil.rmtree(stage, ignore_errors=True)
    planner._write(data / "restore-last.json", result)
    log.info("restore of %s: %s", name, "done" if result["ok"] else "failed")
    return result


def temp_zip() -> Path:
    fd, name = tempfile.mkstemp(prefix="fulato-export-", suffix=".zip")
    os.close(fd)
    return Path(name)
