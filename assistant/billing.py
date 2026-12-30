"""Cloud starter credits, Pro entitlement ledger, and BYOK policy (Task T10).

BYOK (user's own API keys) and offline local AI always deduct 0 credits and remain unlimited.
Billing webhooks are strictly verified with HMAC-SHA256 (`X-Fulato-Signature`) using
`FULATO_BILLING_WEBHOOK_SECRET` from the environment.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from pathlib import Path

from . import config

TIERS: dict[str, dict] = {
    "free": {"id": "free", "name": "Free Starter", "credits_limit": 50, "byok_unlimited": True},
    "pro": {"id": "pro", "name": "FULATO Pro", "credits_limit": 2000, "byok_unlimited": True},
    "team": {"id": "team", "name": "FULATO Team", "credits_limit": 10000, "byok_unlimited": True},
}


def _safe_uid(uid: str) -> str:
    return "".join(c for c in (uid or "owner") if c.isalnum() or c in "-_") or "owner"


def _current_month() -> str:
    return time.strftime("%Y-%m", time.gmtime())


def _file(uid: str) -> Path:
    p = config.DATA / "billing" / f"{_safe_uid(uid)}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load(uid: str) -> dict:
    p = _file(uid)
    now_m = _current_month()
    default = {"tier": "free", "status": "active", "month": now_m, "credits_used": 0, "updated_at": round(time.time(), 2)}
    if not p.is_file():
        return default
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return default
        tier = str(raw.get("tier") or "free")
        if tier not in TIERS:
            tier = "free"
        month = str(raw.get("month") or now_m)
        used = int(raw.get("credits_used") or 0)
        if month != now_m:
            month, used = now_m, 0
        return {
            "tier": tier,
            "status": str(raw.get("status") or "active"),
            "month": month,
            "credits_used": max(0, used),
            "updated_at": float(raw.get("updated_at") or time.time()),
        }
    except Exception:
        return default


def _save(uid: str, data: dict) -> dict:
    data["updated_at"] = round(time.time(), 2)
    p = _file(uid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return data


def get_entitlement(uid: str) -> dict:
    rec = _load(uid)
    tier_info = TIERS.get(rec["tier"], TIERS["free"])
    limit = int(tier_info["credits_limit"])
    used = int(rec["credits_used"])
    return {
        "tier": tier_info["id"],
        "tier_name": tier_info["name"],
        "status": rec["status"],
        "month": rec["month"],
        "credits_used": used,
        "credits_limit": limit,
        "credits_remaining": max(0, limit - used),
        "byok_unlimited": True,
    }


def consume_credit(uid: str, amount: int = 1, uses_byok: bool = False) -> dict:
    """Deduct cloud credits; BYOK and offline local AI always bypass limits at 0 cost."""
    if uses_byok or amount <= 0:
        return get_entitlement(uid)
    rec = _load(uid)
    tier_info = TIERS.get(rec["tier"], TIERS["free"])
    limit = int(tier_info["credits_limit"])
    if rec["credits_used"] + amount > limit:
        raise ValueError(
            f"Monthly {tier_info['name']} cloud credits reached ({limit}). "
            "Add your own API key (free & unlimited) or upgrade to FULATO Pro."
        )
    rec["credits_used"] += int(amount)
    _save(uid, rec)
    return get_entitlement(uid)


def verify_webhook_signature(raw_body: bytes, sig_header: str, secret: str) -> bool:
    """Constant-time HMAC-SHA256 verification for billing webhook payloads."""
    if not secret or not sig_header:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body or b"", hashlib.sha256).hexdigest()
    provided = sig_header.strip().lower().removeprefix("sha256=")
    return hmac.compare_digest(expected, provided)


def apply_subscription_event(uid: str, tier: str, status: str) -> dict:
    norm_tier = str(tier or "free").strip().lower()
    norm_status = str(status or "active").strip().lower()
    if norm_tier not in TIERS:
        raise ValueError("Unknown billing tier.")
    rec = _load(uid)
    if norm_status in ("canceled", "cancelled", "expired", "unpaid"):
        rec["tier"] = "free"
        rec["status"] = norm_status
    elif norm_status == "active":
        rec["tier"] = norm_tier
        rec["status"] = "active"
    else:
        raise ValueError("Unknown subscription status.")
    _save(uid, rec)
    return get_entitlement(uid)
