"""Auto: which model answers a message, for speed first.

* An AI account the person connected (their own API key) is used when there is internet: a light, quick model for talk,
  a stronger one for code, analysis and pictures. Free models come before paid ones, and the most expensive paid models
  are never chosen by Auto; the person can still pick them by hand.
* If that service is slow, full or refuses, it rests for a while and the next one answers, then the model on this PC.
* On this PC the main model is used when it fits the graphics card next to the voices; otherwise the largest installed
  one that does (see `fitted`). A model that does not fit runs from normal memory and can be a hundred times slower.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import time
import urllib.request

log = logging.getLogger("assistant.router")
TIMEOUT = 30          # seconds an online model may take in Auto before the next one is asked
_rest: dict[str, float] = {}   # model -> do not use it in Auto before this time

_CODE = re.compile(r"(?i)```|\b(code|coding|python|javascript|typescript|java|rust|sql|html|css|regex|function|script|bug|"
                   r"debug|stack ?trace|compile|api endpoint|algorithm)\b|কোড|প্রোগ্রাম|कोड|código")
_HARD = re.compile(r"(?i)\b(analy[sz]e|analysis|explain in detail|step by step|compare|strategy|plan|essay|article|report|"
                   r"prove|derive|solve|summari[sz]e|research|business plan)\b|বিশ্লেষণ|বিস্তারিত|তুলনা|রিপোর্ট|পরিকল্পনা|"
                   r"রচনা|সমাধান|विश्लेषण|विस्तार")
_LITE = re.compile(r"(?i)lite|instant|haiku|nano|\bmini\b|-mini|small|\b[1-9]b\b|scout|luna|gpt-oss-20b")
_STRONG = re.compile(r"(?i)gemini-[3-9][\d.]*-flash(?!-lite)|gemini-2\.5-flash(?!-lite)|gemini-helium|gpt-oss-120b|70b|maverick|sonnet|gpt-[4-9]|glm-[5-9]|deepseek|"
                     r"grok-[3-9]|qwen3|large")
_COSTLY = re.compile(r"(?i)opus|fable|astra|\bo[1-9](-|$)|-pro\b|ultra|deep-research|reasoner|gpt-4$|405b")


def task_of(text: str, images: bool = False) -> str:
    """picture, code, think (long or hard) or talk."""
    if images:
        return "picture"
    if _CODE.search(text or ""):
        return "code"
    if len(text or "") > 700 or _HARD.search(text or ""):
        return "think"
    return "talk"


def online_models(text: str, images: bool, health: dict | None = None) -> list[str]:
    """This account's own online models for this message, best first."""
    from . import providers
    task, now, out = task_of(text, images), time.time(), []
    for i, m in enumerate(providers.all_models()):
        v, name = m["value"], m["label"]
        if (images and not m.get("vision")) or _rest.get(v, 0) > now or (not m.get("free") and _COSTLY.search(name)):
            continue
        if health and v in health and not health[v].get("ok"):
            continue
        lite = bool(_LITE.search(name))
        fits = lite if task == "talk" else not lite and _STRONG.search(name)
        out.append(((not m.get("free"), not fits, i), v))
    return [v for _, v in sorted(out)]


def failed(model: str, error: Exception | str) -> None:
    """A model that did not answer rests: a minute when it is only busy, an hour when it refuses."""
    e = str(error)
    busy = re.search(r"(?i)\b(429|5\d\d)\b|timed? ?out|connection|overload", e)
    _rest[model] = time.time() + (60 if busy else 3600)
    log.warning("Auto: %s did not answer, resting (%s)", model.rsplit("/", 1)[-1], "busy" if busy else "refused")


# ── the model on this PC ─────────────────────────────────────────────────────
def _get(path: str, body: dict | None = None) -> dict:
    from .brain import OLLAMA
    req = urllib.request.Request(OLLAMA + path, json.dumps(body).encode() if body is not None else None,
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=6) as r:
        return json.loads(r.read())


def free_vram() -> float:
    """GiB on the graphics card a chat model could use: what is free now plus what loaded chat models hold. 0: no card."""
    if not shutil.which("nvidia-smi"):
        return 0.0
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True,
                             text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        free = max(float(x) for x in out.split()) / 1024
        loaded = {m["name"]: m for m in _get("/api/ps").get("models", [])}
        # the server can report far less than a loaded model really holds, so its file size counts as the least
        disk = {m["name"]: m["size"] for m in _get("/api/tags").get("models", [])} if loaded else {}
        held = sum(max(m.get("size_vram", 0), disk.get(n, 0) if m.get("size_vram") == m.get("size") else 0) for n, m in loaded.items())
        return free + held / 2 ** 30
    except Exception:
        return 0.0


def fitted(main: str) -> str:
    """`main`, or the largest installed model with the same abilities that fits the graphics card when main does not."""
    room = free_vram() - 1.5   # left for background removal and the other picture tools
    if room <= 0:
        return main
    try:
        size = {m["name"]: m["size"] / 2 ** 30 + 1.2 for m in _get("/api/tags").get("models", [])}  # + its working memory
        if main not in size or size[main] <= room:
            return main
        can = set(_get("/api/show", {"model": main}).get("capabilities") or []) & {"completion", "tools", "vision"}
        for n in sorted((n for n, s in size.items() if s <= room and "cloud" not in n and "embed" not in n), key=size.get, reverse=True):
            if can <= set(_get("/api/show", {"model": n}).get("capabilities") or []):
                log.info("%s needs %.1f GB of graphics memory, %.1f are free: using %s", main, size[main], room, n)
                return n
    except Exception:
        log.exception("could not check which model fits")
    return main
