"""Audit log: every tool the assistant runs and every PC button pressed, with who asked.
Written to logs/audit.jsonl (one JSON line each). Argument values that look like secrets are hidden."""
import json
import re
import threading
import time
from pathlib import Path

LOG = Path(__file__).resolve().parent.parent / "logs" / "audit.jsonl"
_lock = threading.Lock()
_SECRET = re.compile(r"key|token|secret|password|authorization", re.I)


def _clean(args: dict) -> dict:
    return {k: ("***" if _SECRET.search(str(k)) else str(v)[:300]) for k, v in (args or {}).items()}


def tool(name: str, args: dict, result: str) -> None:
    try:
        from .tools import who
        w = who()
        line = {"t": round(time.time(), 2), "uid": w["uid"] or "owner", "admin": w["admin"], "tool": name,
                "args": _clean(args), "result": result[:200]}
        with _lock:
            LOG.parent.mkdir(exist_ok=True)
            with LOG.open("a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
            if LOG.stat().st_size > 20_000_000:  # keep it bounded: roll over at 20 MB
                LOG.replace(LOG.with_suffix(".old.jsonl"))
    except Exception:
        pass  # logging must never break a task
