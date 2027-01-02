"""Bloom without the internet: hears, thinks, sees and speaks with what is on this PC.

It takes models that are there already and downloads nothing. The list of buttons from Windows does most of the work,
so a small model that can see is enough."""
from __future__ import annotations

import logging
import threading
import time

from . import config

log = logging.getLogger("assistant.bloom_local")

_seen: dict[str, tuple[float, object]] = {}
_lock = threading.Lock()
_listener = None


def _client():
    import ollama
    from .brain import OLLAMA, ensure_ollama
    ensure_ollama()
    return ollama.Client(host=OLLAMA, timeout=180)


def choose(models: list[dict]) -> str:
    """The best that still answers in reasonable time: the largest up to 8 GB that can see, else the smallest."""
    can = sorted((m for m in models if m["sees"]), key=lambda m: m["size"])
    small = [m for m in can if m["size"] <= 8_500_000_000]
    return (small[-1] if small else can[0])["name"] if can else ""


def model() -> str:
    """A model on this PC that can see pictures, or nothing."""
    with _lock:
        if (hit := _seen.get("model")) and time.time() - hit[0] < 600:
            return str(hit[1])
    try:
        c = _client()
        found = []
        for m in c.list().models:
            if (m.size or 0) < 200_000_000:  # only a name for a model in the cloud
                continue
            found.append({"name": m.model, "size": m.size, "sees": "vision" in (c.show(m.model).capabilities or [])})
        name = choose(found)
    except Exception as e:
        log.info("no local model: %s", e)
        name = ""
    with _lock:
        _seen["model"] = (time.time(), name)
    return name


def think(system: str, user: str, jpeg_b64: str, length: int = 300) -> str:
    name = model()
    if not name:
        raise RuntimeError("There is no model on this PC that can see pictures. Get one in Settings, Offline models.")
    r = _client().chat(model=name, think=False, keep_alive="20m", options={"temperature": 0.1, "num_predict": length, "num_ctx": 8192},
                       messages=[{"role": "system", "content": system},
                                 {"role": "user", "content": user, **({"images": [jpeg_b64]} if jpeg_b64 else {})}])
    return (r.message.content or "").strip()


def can_hear() -> bool:
    try:
        import importlib.util as u
        cfg = config.load()
        return bool(u.find_spec("faster_whisper") and u.find_spec("silero_vad") and (config.path(cfg["stt"]["main"]) / "model.bin").exists())
    except Exception:
        return False


def hear(audio) -> str:
    """Speech to text with the local Whisper, loaded at the first sentence."""
    global _listener
    with _lock:
        if _listener is None:
            from .voice_in import Listener
            _listener = Listener({**config.load(), "mic_on": False})
    rough, lang = _listener.quick_listen(audio)
    return rough and (_listener.transcribe(audio, lang) or rough)


def status() -> dict:
    return {"model": model(), "hears": can_hear()}


def forget() -> None:
    """Gives the memory back when offline mode ends."""
    global _listener
    with _lock:
        _listener = None
        _seen.clear()
