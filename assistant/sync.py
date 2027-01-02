"""Zero-knowledge AES-256-GCM sync envelope & full device sync for PC <-> Phone continuity.

Wire format for `encrypt_envelope` / `decrypt_envelope` is identical between Python
(`assistant/sync.py`) and browser/Android Web Crypto (`app/src/sync.ts`), using
PBKDF2-SHA256 (120,000 iterations) + AES-256-GCM. Passphrases are never saved to
disk or logged.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from . import chats, config, prompts, tools

SYNC_VERSION = 1
FORMAT_VERSION = 1
PBKDF2_ITERS = 120_000
BUNDLE_PBKDF2_ITERS = 200_000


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


# ── the phone and this PC, kept the same by themselves (the phone asks; pinned TLS on the home network) ──
def merge_memory(base: list, phone: list, pc: list) -> list[str]:
    """Three-way: what either side added is added, what either side forgot since last time is forgotten on both."""
    low = lambda xs: {" ".join(str(x).split()).lower() for x in xs if isinstance(x, str) and x.strip()}
    was, on_phone, on_pc = low(base), low(phone), low(pc)
    forgotten, seen, out = (was - on_phone) | (was - on_pc), set(), []
    for item in [*pc, *phone]:
        clean = " ".join(str(item).split())[:500] if isinstance(item, str) else ""
        if clean and clean.lower() not in seen and clean.lower() not in forgotten and not tools.is_secret_fact(clean):
            seen.add(clean.lower())
            out.append(clean)
    return out[-200:]


def merge_device(uid: str, body: dict) -> dict:
    get = lambda k, kind: body.get(k) if isinstance(body.get(k), kind) else kind()
    out = chats.merge_device(uid, get("threads", list), get("index", dict), get("deleted", dict))
    before = tools.memories()
    memory = merge_memory(get("memory_base", list)[:400], get("memory", list)[:400], before)
    if memory != before:
        tools._save_memories(memory)
    out.update(memory=memory, memory_changed=memory != before, at=_record_sync(uid))
    return out


# ── Full Chat + Prompts + Custom Instructions + Memory Encrypted Bundle ──────
def _derive_bundle_key(passphrase: str, salt: bytes, iters: int = BUNDLE_PBKDF2_ITERS) -> bytes:
    pw = str(passphrase or "").encode("utf-8")
    if len(pw) < 6:
        raise ValueError("Sync passphrase must be at least 6 characters.")
    return hashlib.pbkdf2_hmac("sha256", pw, salt, iters, dklen=32)


def encrypt_bundle(payload: dict[str, Any], passphrase: str) -> dict[str, Any]:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_bundle_key(passphrase, salt, BUNDLE_PBKDF2_ITERS)
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, raw, b"fulato-sync-v1")
    return {
        "app": "FULATO",
        "v": FORMAT_VERSION,
        "alg": "AES-256-GCM",
        "kdf": "PBKDF2-SHA256",
        "iter": BUNDLE_PBKDF2_ITERS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ct": base64.b64encode(ct).decode("ascii"),
        "created_at": int(time.time()),
    }


def decrypt_bundle(envelope: dict[str, Any], passphrase: str) -> dict[str, Any]:
    if not isinstance(envelope, dict) or envelope.get("app") != "FULATO" or "ct" not in envelope:
        raise ValueError("Not a valid FULATO encrypted sync file.")
    salt = base64.b64decode(envelope["salt"])
    nonce = base64.b64decode(envelope["nonce"])
    ct = base64.b64decode(envelope["ct"])
    iters = int(envelope.get("iter") or BUNDLE_PBKDF2_ITERS)
    key = _derive_bundle_key(passphrase, salt, iters)
    try:
        raw = AESGCM(key).decrypt(nonce, ct, b"fulato-sync-v1")
    except Exception:
        raise ValueError("Incorrect sync passphrase or corrupted sync file.")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid sync payload.")
    return data


def export_account_sync(uid: str, passphrase: str) -> dict[str, Any]:
    """Collect this account's chats, custom instructions, saved prompts, and memory into an encrypted bundle."""
    listed = chats.list_threads(uid)
    summaries = listed.get("threads") or [] if isinstance(listed, dict) else []
    full_threads = []
    for s in summaries[:50]:
        t = chats.get_thread(uid, s["id"])
        if t:
            full_threads.append(t)

    mem_items = [str(m) for m in (tools.memories() or [])][:200]
    payload = {
        "exported_at": int(time.time()),
        "custom_instructions": prompts.get_custom_instructions(uid),
        "prompts": prompts.list_prompts(uid),
        "threads": full_threads,
        "memory": mem_items,
    }
    return encrypt_bundle(payload, passphrase)


def import_account_sync(uid: str, envelope: dict[str, Any], passphrase: str) -> dict[str, int]:
    """Decrypt and merge an encrypted sync bundle into this account (non-destructive merge)."""
    data = decrypt_bundle(envelope, passphrase)
    counts = {"threads": 0, "prompts": 0, "memory": 0, "instructions": 0}

    ci = data.get("custom_instructions")
    if isinstance(ci, dict) and (ci.get("about_me") or ci.get("reply_style")):
        prompts.save_custom_instructions(uid, str(ci.get("about_me") or ""), str(ci.get("reply_style") or ""))
        counts["instructions"] = 1

    existing_slashes = {p.get("slash") for p in prompts.list_prompts(uid)}
    for item in data.get("prompts") or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        body = str(item.get("body") or "").strip()
        slash = str(item.get("slash") or "").strip()
        if title and body and slash not in existing_slashes:
            try:
                prompts.save_prompt(uid, title, body, slash=slash)
                existing_slashes.add(slash)
                counts["prompts"] += 1
            except Exception:
                pass

    listed = chats.list_threads(uid)
    existing_titles = {str(t.get("title") or "") for t in (listed.get("threads") or [])}
    for t in data.get("threads") or []:
        if not isinstance(t, dict) or not t.get("messages"):
            continue
        title = str(t.get("title") or "").strip()
        if title and title in existing_titles:
            continue
        try:
            created = chats.create_thread(uid, title=title)
            tid = created["id"]
            msgs = list(t["messages"])
            i = 0
            while i < len(msgs):
                m = msgs[i]
                if m.get("type") == "user":
                    u_txt = str(m.get("text") or "")
                    r_txt = ""
                    r_mod = ""
                    if i + 1 < len(msgs) and msgs[i + 1].get("type") == "reply":
                        r_txt = str(msgs[i + 1].get("text") or "")
                        r_mod = str(msgs[i + 1].get("model") or "")
                        i += 1
                    chats.append_turn(uid, u_txt, r_txt, model=r_mod, tid=tid)
                i += 1
            counts["threads"] += 1
        except Exception:
            pass

    if data.get("memory"):
        merged = merge_account_payload(uid, {"memories": data["memory"]})
        counts["memory"] = int(merged.get("memories_added") or 0)

    return counts
