"""Secrets at rest: API keys, OAuth secrets and bot tokens are sealed with Windows DPAPI (tied to this Windows
user), so copying data/*.json to another PC or account does not reveal them. Old plain values keep working and
are sealed the next time they are saved. Off Windows, values pass through unchanged."""
import base64
import ctypes
import os
import sys
from ctypes import wintypes

PREFIX = "dpapi:"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _call(fn, data: bytes) -> bytes:
    buf = ctypes.create_string_buffer(data, len(data))
    inp = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    if not fn(ctypes.byref(inp), None, None, None, None, 0x1, ctypes.byref(out)):  # 0x1 = no UI
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def seal(value: str) -> str:
    """Encrypt a secret for storage. Empty or already sealed values are returned as they are."""
    if not value or value.startswith(PREFIX) or sys.platform != "win32":
        return value
    c = ctypes.windll.crypt32
    sealed = _call(lambda i, d, e, r, p, f, o: c.CryptProtectData(i, d, e, r, p, f, o), value.encode("utf-8"))
    return PREFIX + base64.b64encode(sealed).decode()


def unseal(value: str) -> str:
    """Decrypt a stored secret. Plain (old) values are returned unchanged."""
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    c = ctypes.windll.crypt32
    raw = base64.b64decode(value[len(PREFIX):])
    return _call(lambda i, d, e, r, p, f, o: c.CryptUnprotectData(i, None, e, r, p, f, o), raw).decode("utf-8")


def migrate() -> None:
    """Seal secrets that were saved in plain text before sealing existed (runs once at start; idempotent)."""
    import json
    import logging
    from .config import DATA
    log = logging.getLogger("secure")
    try:
        f = DATA / "providers.json"
        if f.exists():
            raw = json.loads(f.read_text(encoding="utf-8"))
            if any(p.get("api_key") and not str(p["api_key"]).startswith(PREFIX) for p in raw.get("providers", [])) or \
                    any(v and not str(v).startswith(PREFIX) for a in raw.get("apis", []) for v in (a.get("headers") or {}).values()):
                from . import providers
                providers._save(providers._load())
                log.info("sealed API keys in providers.json")
        f = DATA / "telegram.json"
        if f.exists():
            raw = json.loads(f.read_text(encoding="utf-8"))
            if raw.get("token") and not str(raw["token"]).startswith(PREFIX):
                from . import planner
                planner._tg_write(planner.tg_conf())
                log.info("sealed the Telegram token")
        f = DATA / "site.json"
        if f.exists():
            raw = json.loads(f.read_text(encoding="utf-8"))
            changed = False
            for c in (raw.get("oauth") or {}).values():
                if c.get("client_secret") and not str(c["client_secret"]).startswith(PREFIX):
                    c["client_secret"] = seal(c["client_secret"])
                    changed = True
            if changed:
                from .accounts import _write
                _write(f, raw)
                log.info("sealed OAuth secrets in site.json")
    except Exception:
        log.exception("sealing old secrets failed")


def lock_down(path) -> None:
    """Best effort: only the current Windows user (and SYSTEM/Administrators) may read this folder or file.
    Used on data/, so files written later (atomic replace) inherit the same rule."""
    if sys.platform != "win32" or not os.path.exists(path):
        return
    import subprocess
    user = os.environ.get("USERNAME", "")
    if user:
        subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F",
                        "*S-1-5-32-544:(OI)(CI)F"], capture_output=True, creationflags=0x08000000)
