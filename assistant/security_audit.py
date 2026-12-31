"""Tamper-evident HMAC-SHA256 hash-chained security audit ledger.

Events are appended to `data/security_audit.jsonl` (max 1,000 lines). Each entry
carries the previous entry's signature (`prev`) and its own HMAC-SHA256 (`sig`)
computed with a sealed device-local key stored via DPAPI / Keychain.
Sensitive tokens/secrets are automatically redacted before writing.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path

from . import config, secure

MAX_ENTRIES = 1000
_lock = threading.Lock()

_SECRET_PATTERNS = [
    re.compile(r"\b(sk-[A-Za-z0-9_\-]{12,})\b"),
    re.compile(r"\b(AIza[A-Za-z0-9_\-]{20,})\b"),
    re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{16,})\b"),
    re.compile(r"\b(xox[baprs]-[A-Za-z0-9\-]{12,})\b"),
    re.compile(r"\b(gsk_[A-Za-z0-9]{16,})\b"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(dpapi:)[A-Za-z0-9+/=]{16,}"),
]


def _audit_file() -> Path:
    p = config.DATA / "security_audit.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _key_file() -> Path:
    p = config.DATA / "audit_key.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _get_key() -> bytes:
    kf = _key_file()
    if kf.is_file():
        raw = kf.read_text(encoding="utf-8").strip()
        if raw:
            try:
                return bytes.fromhex(secure.unseal(raw))
            except Exception:
                pass
    key_hex = secrets.token_hex(32)
    sealed = secure.seal(key_hex)
    tmp = kf.with_suffix(".tmp")
    tmp.write_text(sealed, encoding="utf-8")
    tmp.replace(kf)
    return bytes.fromhex(key_hex)


def redact(text: str) -> str:
    clean = str(text or "")
    for pat in _SECRET_PATTERNS:
        clean = pat.sub(lambda m: (m.group(1) if m.lastindex and m.group(1).lower().startswith("bearer") else "") + "[REDACTED]", clean)
    return clean[:320]


def _sign(key: bytes, entry_without_sig: dict) -> str:
    canon = json.dumps(entry_without_sig, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hmac.new(key, canon, hashlib.sha256).hexdigest()


def _read_lines() -> list[dict]:
    p = _audit_file()
    if not p.is_file():
        return []
    out: list[dict] = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                out.append(obj)
        except Exception:
            out.append({"corrupt": True, "raw": line[:80]})
    return out


def record(
    event: str,
    actor: str = "system",
    detail: str = "",
    ip: str = "",
    severity: str = "info",
) -> dict:
    sev = severity if severity in ("info", "warn", "critical") else "info"
    with _lock:
        key = _get_key()
        existing = _read_lines()
        prev = ""
        if existing and not existing[-1].get("corrupt"):
            prev = str(existing[-1].get("sig") or "")
        body = {
            "ts": round(time.time(), 3),
            "event": str(event or "event")[:64],
            "actor": str(actor or "system")[:100],
            "severity": sev,
            "ip": str(ip or "")[:64],
            "detail": redact(detail),
            "prev": prev,
        }
        entry = {**body, "sig": _sign(key, body)}
        p = _audit_file()
        existing.append(entry)
        if len(existing) > MAX_ENTRIES:
            existing = existing[-MAX_ENTRIES:]
            tmp = p.with_suffix(".tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in existing) + "\n", encoding="utf-8")
            tmp.replace(p)
        else:
            with p.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry


def recent(limit: int = 40) -> list[dict]:
    lim = max(1, min(200, int(limit or 40)))
    with _lock:
        items = [x for x in _read_lines() if not x.get("corrupt")]
    return list(reversed(items[-lim:]))


def verify_chain() -> dict:
    with _lock:
        items = _read_lines()
        if not items:
            return {"ok": True, "count": 0, "broken_at": None}
        key = _get_key()
        prev = ""
        for idx, item in enumerate(items):
            if item.get("corrupt"):
                return {"ok": False, "count": len(items), "broken_at": idx}
            sig = str(item.get("sig") or "")
            body = {k: v for k, v in item.items() if k != "sig"}
            if idx > 0 and str(body.get("prev") or "") != prev:
                return {"ok": False, "count": len(items), "broken_at": idx}
            expected = _sign(key, body)
            if not hmac.compare_digest(expected, sig):
                return {"ok": False, "count": len(items), "broken_at": idx}
            prev = sig
        return {"ok": True, "count": len(items), "broken_at": None}
