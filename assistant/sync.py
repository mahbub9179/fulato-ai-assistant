"""Encrypted opt-in PC <-> Phone Chat, Memory & Custom Instructions Sync.

Packages a single account's chats, personal memory, custom instructions, and
saved prompts into an AES-256-GCM envelope derived from a user-chosen sync
passphrase (PBKDF2-HMAC-SHA256, 200,000 iterations). Zero plaintext is ever
written or transmitted without the passphrase.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import chats, prompts

FORMAT_VERSION = 1
PBKDF2_ITERS = 200_000


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    pw = str(passphrase or "").encode("utf-8")
    if len(pw) < 6:
        raise ValueError("Sync passphrase must be at least 6 characters.")
    return hashlib.pbkdf2_hmac("sha256", pw, salt, PBKDF2_ITERS, dklen=32)


def encrypt_bundle(payload: dict[str, Any], passphrase: str) -> dict[str, Any]:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_key(passphrase, salt)
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, raw, b"fulato-sync-v1")
    return {
        "app": "FULATO",
        "v": FORMAT_VERSION,
        "alg": "AES-256-GCM",
        "kdf": "PBKDF2-SHA256",
        "iter": PBKDF2_ITERS,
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
    iters = int(envelope.get("iter") or PBKDF2_ITERS)
    pw = str(passphrase or "").encode("utf-8")
    key = hashlib.pbkdf2_hmac("sha256", pw, salt, iters, dklen=32)
    try:
        raw = AESGCM(key).decrypt(nonce, ct, b"fulato-sync-v1")
    except Exception:
        raise ValueError("Incorrect sync passphrase or corrupted sync file.")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid sync payload.")
    return data


def export_account_sync(uid: str, passphrase: str) -> dict[str, Any]:
    """Collect this account's chats, custom instructions, and saved prompts into an encrypted bundle."""
    # Gather full chat threads for this account
    listed = chats.list_threads(uid)
    summaries = listed.get("threads") or [] if isinstance(listed, dict) else []
    full_threads = []
    for s in summaries[:50]:
        t = chats.get_thread(uid, s["id"])
        if t:
            full_threads.append(t)

    # Gather personal memory if available
    mem_items: list[str] = []
    try:
        from . import memory as mem_mod
        if hasattr(mem_mod, "list_facts"):
            mem_items = [str(x.get("text") or x) for x in (mem_mod.list_facts(uid) or [])]
    except Exception:
        pass

    payload = {
        "exported_at": int(time.time()),
        "custom_instructions": prompts.get_custom_instructions(uid),
        "prompts": prompts.list_prompts(uid),
        "threads": full_threads,
        "memory": mem_items[:200],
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
        try:
            from . import memory as mem_mod
            if hasattr(mem_mod, "add_fact"):
                for fact in data["memory"]:
                    if str(fact).strip():
                        mem_mod.add_fact(uid, str(fact).strip())
                        counts["memory"] += 1
        except Exception:
            pass

    return counts
