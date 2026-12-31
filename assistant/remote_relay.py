"""End-to-end encrypted Phone-to-PC remote command engine (Task T7).

Uses per-device 256-bit AES-GCM shared secrets sealed at rest via `secure.seal`.
Enforces timestamp freshness (60 s), nonce/request-id replay rejection, instant
device revocation, strict command allowlisting, and safe path containment.
No arbitrary shell execution is exposed.
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import threading
import time
from collections import deque
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import config, secure

ENVELOPE_VERSION = 1
MAX_SKEW_SECONDS = 60.0
_SEEN_LIMIT = 2048

_lock = threading.Lock()
_seen_ids: deque[tuple[str, str]] = deque(maxlen=_SEEN_LIMIT)
_seen_set: set[tuple[str, str]] = set()


def _store_file() -> Path:
    p = config.DATA / "remote_devices.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load_devices() -> dict[str, dict]:
    p = _store_file()
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _save_devices(devs: dict[str, dict]) -> None:
    p = _store_file()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(devs, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def create_device(label: str) -> dict:
    """Create a paired remote device and return its one-time base64 AES-256 secret."""
    clean_label = " ".join(str(label or "My Phone").split()).strip()[:64] or "My Phone"
    device_id = secrets.token_hex(8)
    raw_secret = os.urandom(32)
    secret_b64 = base64.b64encode(raw_secret).decode("ascii")
    now = round(time.time(), 2)
    with _lock:
        devs = _load_devices()
        devs[device_id] = {
            "device_id": device_id,
            "label": clean_label,
            "secret_sealed": secure.seal(secret_b64),
            "created_at": now,
            "last_seen": 0.0,
            "revoked": False,
        }
        _save_devices(devs)
    return {
        "device_id": device_id,
        "label": clean_label,
        "secret_b64": secret_b64,
        "created_at": now,
    }


def list_devices() -> list[dict]:
    """Return paired device metadata only — raw secrets are never returned."""
    devs = _load_devices()
    return [
        {
            "device_id": d["device_id"],
            "label": d.get("label") or "Device",
            "created_at": d.get("created_at") or 0,
            "last_seen": d.get("last_seen") or 0,
            "revoked": bool(d.get("revoked")),
        }
        for d in devs.values()
    ]


def revoke_device(device_id: str) -> bool:
    with _lock:
        devs = _load_devices()
        d = devs.get(device_id)
        if not d:
            return False
        d["revoked"] = True
        _save_devices(devs)
        return True


def revoke_all_devices() -> int:
    """Revoke every paired E2EE remote device immediately."""
    with _lock:
        devs = _load_devices()
        count = 0
        for dev in devs.values():
            if not dev.get("revoked"):
                dev["revoked"] = True
                count += 1
        if count > 0:
            _save_devices(devs)
        return count


def _aes_encrypt(key: bytes, payload: dict, device_id: str) -> dict:
    nonce = os.urandom(12)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, raw, device_id.encode("utf-8"))
    return {
        "v": ENVELOPE_VERSION,
        "device_id": device_id,
        "nonce_b64": base64.b64encode(nonce).decode("ascii"),
        "ciphertext_b64": base64.b64encode(ct).decode("ascii"),
    }


def _aes_decrypt(key: bytes, envelope: dict, device_id: str) -> dict:
    if not isinstance(envelope, dict) or envelope.get("v") != ENVELOPE_VERSION:
        raise ValueError("Unsupported remote envelope.")
    try:
        nonce = base64.b64decode(str(envelope["nonce_b64"]), validate=True)
        ct = base64.b64decode(str(envelope["ciphertext_b64"]), validate=True)
        plain = AESGCM(key).decrypt(nonce, ct, device_id.encode("utf-8"))
        obj = json.loads(plain.decode("utf-8"))
        if not isinstance(obj, dict):
            raise ValueError("Invalid encrypted payload.")
        return obj
    except (InvalidTag, UnicodeDecodeError, json.JSONDecodeError, KeyError, ValueError):
        raise ValueError("Authentication failed for remote command.")


def encrypt_command(
    device_id: str,
    secret_b64: str,
    cmd: str,
    args: dict | None = None,
    req_id: str | None = None,
    ts: float | None = None,
) -> dict:
    key = base64.b64decode(secret_b64)
    payload = {
        "req_id": req_id or secrets.token_hex(8),
        "ts": ts if ts is not None else time.time(),
        "cmd": str(cmd or "").strip(),
        "args": args if isinstance(args, dict) else {},
    }
    return _aes_encrypt(key, payload, device_id)


def decrypt_response(secret_b64: str, envelope: dict) -> dict:
    key = base64.b64decode(secret_b64)
    return _aes_decrypt(key, envelope, str(envelope.get("device_id") or ""))


def _mark_req_seen(device_id: str, req_id: str) -> bool:
    pair = (device_id, req_id)
    with _lock:
        if pair in _seen_set:
            return False
        if len(_seen_ids) >= _SEEN_LIMIT:
            old = _seen_ids.popleft()
            _seen_set.discard(old)
        _seen_ids.append(pair)
        _seen_set.add(pair)
        return True


def _allowed_folder(name: str) -> Path:
    home = Path.home().resolve()
    mapping = {
        "desktop": home / "Desktop",
        "documents": home / "Documents",
        "downloads": home / "Downloads",
    }
    key = str(name or "desktop").strip().lower()
    if key not in mapping:
        raise ValueError("Folder must be desktop, documents, or downloads.")
    return mapping[key].resolve()


def _execute_allowlisted(cmd: str, args: dict) -> dict:
    if cmd == "pc_status":
        from . import sysstats
        s = sysstats.stats()
        return {"ok": True, "stats": s}
    if cmd == "pilot_status":
        from . import screen_pilot
        st = screen_pilot.pilot.status()
        return {"ok": True, "running": bool(st.get("running"))}
    if cmd == "list_files":
        from . import knowledge
        base = _allowed_folder(str(args.get("folder") or "desktop"))
        sub = str(args.get("subpath") or "").strip().lstrip("\\/")
        target = (base / sub).resolve() if sub else base
        if not target.is_relative_to(base):
            raise ValueError("Path outside allowed folder is blocked.")
        if not target.exists() or not target.is_dir():
            return {"ok": True, "folder": str(args.get("folder") or "desktop"), "entries": []}
        entries = []
        for item in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            if len(entries) >= 100:
                break
            if item.is_dir() and item.name.lower() in knowledge._EXCLUDED_DIRS:
                continue
            if not item.is_dir() and knowledge._SECRET_NAME_RE.search(item.name):
                continue
            try:
                st = item.stat()
                entries.append({"name": item.name, "dir": item.is_dir(), "size": 0 if item.is_dir() else st.st_size})
            except OSError:
                continue
        return {"ok": True, "folder": str(args.get("folder") or "desktop"), "entries": entries}
    if cmd == "file_preview":
        from . import knowledge
        base = _allowed_folder(str(args.get("folder") or "desktop"))
        sub = str(args.get("subpath") or "").strip().lstrip("\\/")
        if not sub:
            raise ValueError("Provide a file path inside the allowed folder.")
        target = (base / sub).resolve()
        if not target.is_relative_to(base):
            raise ValueError("Path outside allowed folder is blocked.")
        if knowledge._is_excluded_path(target, base):
            raise ValueError("That file type or sensitive file cannot be previewed remotely.")
        if not target.is_file():
            raise ValueError("File not found.")
        fsize = target.stat().st_size
        if fsize > knowledge.MAX_FILE_BYTES:
            raise ValueError("File is too large to preview remotely.")
        ext = target.suffix.lower()
        if ext in (".pdf", ".docx"):
            pages = knowledge._read_local_pages(target)
            full_text = "\n\n".join(p.strip() for p in pages if p and p.strip())
            truncated = len(full_text) > 16384
            text_out = full_text[:16384]
        else:
            raw = target.read_bytes()[:16384]
            truncated = fsize > 16384
            text_out = raw.decode("utf-8", errors="replace")
        return {
            "ok": True,
            "folder": str(args.get("folder") or "desktop"),
            "name": target.name,
            "truncated": truncated,
            "text": text_out,
        }
    if cmd == "safe_action":
        action = str(args.get("action") or "").strip().lower()
        if action not in ("volume_up", "volume_down", "mute"):
            raise ValueError("Unsupported safe_action.")
        from . import screen_pilot
        msg = screen_pilot._run_system_control(action)
        return {"ok": True, "action": action, "message": msg}
    raise ValueError("Disallowed remote command.")


def dispatch_encrypted(envelope: dict) -> dict:
    """Authenticate, check freshness/replay, run allowlisted command, and encrypt response."""
    from . import safety
    if safety.sos_active():
        raise PermissionError("System is in SOS Lockdown.")
    device_id = str((envelope or {}).get("device_id") or "").strip()
    if not device_id:
        raise ValueError("Missing device_id.")
    with _lock:
        devs = _load_devices()
        dev = devs.get(device_id)
    if not dev or dev.get("revoked"):
        raise ValueError("Device is unknown or revoked.")
    secret_b64 = secure.unseal(str(dev.get("secret_sealed") or ""))
    key = base64.b64decode(secret_b64)
    payload = _aes_decrypt(key, envelope, device_id)

    req_id = str(payload.get("req_id") or "").strip()
    ts = float(payload.get("ts") or 0.0)
    if not req_id or abs(time.time() - ts) > MAX_SKEW_SECONDS:
        raise ValueError("Expired or invalid command timestamp.")
    if not _mark_req_seen(device_id, req_id):
        raise ValueError("Replayed command rejected.")

    cmd = str(payload.get("cmd") or "").strip()
    args = payload.get("args") if isinstance(payload.get("args"), dict) else {}
    try:
        result = _execute_allowlisted(cmd, args)
    except ValueError as e:
        result = {"ok": False, "error": str(e)}

    with _lock:
        devs = _load_devices()
        if device_id in devs:
            devs[device_id]["last_seen"] = round(time.time(), 2)
            _save_devices(devs)

    return _aes_encrypt(key, {"req_id": req_id, "ts": time.time(), "result": result}, device_id)
