"""Zero-knowledge AES-256-GCM sync envelope for PC <-> Phone continuity (Task T1).

Wire format is identical between Python (`assistant/sync.py`) and browser/Android
Web Crypto (`app/src/sync.ts`), using PBKDF2-SHA256 (120,000 iterations) + AES-256-GCM.
The passphrase is never saved to disk or logged.
"""
from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from . import config, tools

SYNC_VERSION = 1
PBKDF2_ITERS = 120_000


def _meta_file(uid: str) -> Path:
    safe = "".join(c for c in (uid or "owner") if c.isalnum() or c in "-_") or "owner"
    p = config.DATA / "sync" / f"{safe}.meta.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _derive_key(passphrase: str, salt: bytes, iterations: int = PBKDF2_ITERS) -> bytes:
    if not passphrase or len(passphrase) < 8:
        raise ValueError("Sync passphrase must be at least 8 characters.")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def encrypt_envelope(payload: dict, passphrase: str) -> dict:
    """Encrypt a JSON-serializable payload dict into a portable AES-256-GCM envelope."""
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_key(passphrase, salt, PBKDF2_ITERS)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, raw, None)
    return {
        "v": SYNC_VERSION,
        "kdf": "pbkdf2-sha256",
        "iter": PBKDF2_ITERS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ct).decode("ascii"),
        "updated_at": round(time.time(), 3),
    }


def decrypt_envelope(envelope: dict, passphrase: str) -> dict:
    """Decrypt and authenticate a sync envelope; raises ValueError on wrong key or tampering."""
    if not isinstance(envelope, dict) or envelope.get("v") != SYNC_VERSION:
        raise ValueError("Unsupported sync package format.")
    try:
        iters = int(envelope.get("iter", PBKDF2_ITERS))
        if iters < 50_000 or iters > 1_000_000:
            raise ValueError("Invalid key derivation parameters.")
        salt = base64.b64decode(str(envelope["salt"]), validate=True)
        nonce = base64.b64decode(str(envelope["nonce"]), validate=True)
        ct = base64.b64decode(str(envelope["ciphertext"]), validate=True)
    except ValueError:
        raise
    except Exception:
        raise ValueError("Wrong sync passphrase or corrupted sync package.")
    key = _derive_key(passphrase, salt, iters)
    try:
        plain = AESGCM(key).decrypt(nonce, ct, None)
        data = json.loads(plain.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Corrupted sync payload.")
        return data
    except (InvalidTag, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Wrong sync passphrase or corrupted sync package.")


def get_sync_status(uid: str) -> dict:
    last_sync = 0.0
    try:
        meta = json.loads(_meta_file(uid).read_text(encoding="utf-8"))
        last_sync = float(meta.get("last_sync") or 0.0)
    except Exception:
        pass
    return {
        "last_sync": last_sync,
        "memories": len(tools.memories()),
        "memory_paused": tools.memory_paused(),
    }


def _record_sync(uid: str, ts: float | None = None) -> float:
    stamp = round(ts if ts is not None else time.time(), 3)
    _meta_file(uid).write_text(json.dumps({"last_sync": stamp}), encoding="utf-8")
    return stamp


def build_account_payload(uid: str, include_memory: bool = True, include_prefs: bool = True) -> dict:
    cfg = config.load()
    return {
        "schema": 1,
        "exported_at": round(time.time(), 3),
        "memories": tools.memories() if include_memory else [],
        "memory_paused": tools.memory_paused() if include_memory else None,
        "reply_language": str(cfg.get("reply_language") or "auto") if include_prefs else None,
    }


def merge_account_payload(uid: str, payload: dict) -> dict:
    incoming = payload.get("memories")
    added = 0
    if isinstance(incoming, list):
        existing = tools.memories()
        seen = {m.strip().lower() for m in existing}
        to_add: list[str] = []
        for item in incoming:
            if not isinstance(item, str):
                continue
            clean = " ".join(item.split()).strip()[:500]
            if not clean or tools.is_secret_fact(clean):
                continue
            key = clean.lower()
            if key not in seen:
                seen.add(key)
                to_add.append(clean)
        if to_add:
            tools._save_memories(existing + to_add)
            added = len(to_add)
    if isinstance(payload.get("memory_paused"), bool):
        tools.set_memory_paused(payload["memory_paused"])
    rl = payload.get("reply_language")
    reply_lang_applied = None
    if isinstance(rl, str) and rl.strip() and not tools.is_member():
        clean_rl = " ".join(rl.split()).strip()[:40]
        if clean_rl:
            try:
                cfg = config.load()
                if cfg.get("reply_language") != clean_rl:
                    cfg["reply_language"] = clean_rl
                    config.save(cfg)
                reply_lang_applied = clean_rl
            except Exception:
                pass
    updated_at = _record_sync(uid)
    return {
        "memories_added": added,
        "total_memories": len(tools.memories()),
        "memory_paused": tools.memory_paused(),
        "reply_language": reply_lang_applied,
        "updated_at": updated_at,
    }
