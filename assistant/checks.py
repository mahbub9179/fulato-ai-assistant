"""Test buttons for the owner's AI agents and skills (Settings): does it really work right now?

Agent test: gives the agent a small real task with its own model and reports the answer, time and model.
Skill check: reads the skill folder without running anything (a skill may run programs): its description, its
instructions, the files it points to, what it needs installed and whether it is trusted.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

AGENT_TASK = ("This is a quick check from the owner. In two or three sentences: who are you, what kind of tasks "
              "do you handle, and what do you need from the user to start?")


def test_agent(asst, aid: str, task: str = "") -> dict:
    a = next((x for x in asst.skills.agents() if x["id"] == aid), None)
    if not a:
        raise ValueError("That agent does not exist.")
    model = asst.brain._agent_model(a) if hasattr(asst.brain, "_agent_model") else (a.get("model") or asst.brain.model)
    t = time.time()
    try:
        with asst._lock:
            reply = asst.brain.run_agent(a["id"], (task or AGENT_TASK)[:2000])
        bad = (not reply.strip() or reply.startswith(("No agent called", "I stopped after many steps", "Error:")))
        verdict = "The agent did not give a usable answer." if bad else "The agent answered."
        if not bad and len(reply.strip()) < 20:
            bad, verdict = True, "The answer is too short to be useful."
        return {"ok": not bad, "verdict": verdict, "reply": reply[:4000], "model": model, "ms": int((time.time() - t) * 1000)}
    except Exception as e:
        from .workspace import readable
        return {"ok": False, "verdict": f"The agent failed: {readable(e)}", "reply": "", "model": model,
                "ms": int((time.time() - t) * 1000)}


def check_skill(asst, sid: str) -> dict:
    s = asst.skills.items.get(sid)
    if not s:
        raise ValueError("That skill does not exist.")
    root = Path(s["path"])
    md = root / "SKILL.md"
    body = md.read_text(encoding="utf-8", errors="replace") if md.exists() else ""
    checks = []

    def add(name, ok, note=""):
        checks.append({"check": name, "ok": bool(ok), "note": note})
    add("SKILL.md is present", md.exists())
    add("Has a description (the AI uses it to choose the skill)", len(s.get("description", "")) >= 20,
        s.get("description", "")[:160] or "missing or too short")
    add("Has instructions", s.get("chars", 0) >= 80, f"{s.get('chars', 0)} characters")
    refs = sorted({r for r in re.findall(r"(?<![\w/:.])((?:scripts|references|assets|templates|docs)/[\w./-]+\.\w+)", body)})
    missing = [r for r in refs if not (root / r).exists()]
    add("Files it mentions exist", not missing, f"missing: {', '.join(missing[:6])}" if missing else f"{len(refs)} checked")
    req = asst.skills.requirements(s)
    need = [r["label"] for r in req if not r["installed"]]
    add("Everything it needs is installed", not need, f"not installed: {', '.join(need)}" if need else
        (f"{len(req)} requirement(s)" if req else "needs nothing extra"))
    enabled = sid not in asst.skills.state.get("disabled", [])
    add("Turned on", enabled, "" if enabled else "it is turned off in Settings, so the AI will not use it")
    scripts = [p.name for p in root.rglob("*") if p.suffix.lower() in (".py", ".ps1", ".bat", ".cmd", ".js", ".sh")][:8]
    trusted = asst.skills.trusted(sid)
    add("Trusted to run its scripts", trusted or not scripts,
        ("trusted" if trusted else "not trusted: its scripts will not run") if scripts else "has no scripts")
    shown = sid in {x["id"] for x in asst.skills.enabled()}
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "available_to_ai": shown, "scripts": scripts,
            "note": "Checked without running anything. To try it for real, ask the assistant to do a task this skill is for."}
