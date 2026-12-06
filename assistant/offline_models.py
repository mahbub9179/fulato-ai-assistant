"""Optional offline AI model packs (~25 GB total).

FULATO can run immediately with any Free or Paid API key without downloading
the ~25 GB of offline models. Users who want 100% internet-free AI can
download the offline packs right from Settings -> Offline AI Models.
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import ROOT

log = logging.getLogger(__name__)
MODELS = ROOT / "models"
LOGS = ROOT / "logs"
STATUS_FILE = LOGS / "install_status.json"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

PACKS = [
    {
        "id": "llm",
        "title": "Offline AI Brain (Ollama)",
        "description": "Run local AI models on your PC with zero internet required.",
        "size_gb": 6.7,
        "steps": ["llm-embed", "llm-main"],
    },
    {
        "id": "stt",
        "title": "Offline Speech Recognition (Whisper)",
        "description": "Hands-free local microphone & wake word without cloud APIs.",
        "size_gb": 6.5,
        "steps": ["torch", "pip-voice", "stt-wake", "stt-main", "stt-bn", "stt-bn-fast"],
    },
    {
        "id": "tts",
        "title": "Offline Neural Voices (Kokoro + Chatterbox)",
        "description": "Natural offline voice playback in all supported languages.",
        "size_gb": 3.4,
        "steps": ["kit", "torch", "pip-voice", "tts-en", "tts-bn"],
    },
]

_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_active_pack: str = ""
_last_error: str = ""


def _ollama_has_model() -> bool:
    try:
        import requests
        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=1.5)
        if r.ok:
            models = [m.get("name", "") for m in r.json().get("models", [])]
            return any(m and "embed" not in m for m in models)
    except Exception:
        pass
    return False


def _pack_installed(pack_id: str) -> bool:
    if pack_id == "llm":
        return _ollama_has_model()
    if pack_id == "stt":
        return (MODELS / "stt" / "faster-whisper-large-v3" / "model.bin").exists()
    if pack_id == "tts":
        return (MODELS / "tts" / "kokoro" / "kokoro-v1.0.onnx").exists()
    return False


def _read_job_status() -> dict:
    global _proc, _last_error
    with _lock:
        running = _proc is not None and _proc.poll() is None
        if _proc is not None and not running:
            if _proc.returncode not in (0, None):
                _last_error = f"Download exited with code {_proc.returncode}. See logs/install.log."
            _proc = None
        pack = _active_pack if running else ""
        err = _last_error
    job = {"running": running, "pack": pack, "step": "", "percent": 0, "done_gb": 0.0, "total_gb": 0.0, "error": err}
    if STATUS_FILE.exists():
        try:
            st = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
            total = float(st.get("total_bytes") or 0)
            done = float(st.get("done_bytes") or 0)
            if total > 0:
                job["total_gb"] = round(total / (1024 ** 3), 2)
                job["done_gb"] = round(done / (1024 ** 3), 2)
                job["percent"] = min(100, int(done / total * 100))
            for t in st.get("tasks") or []:
                if t.get("status") == "running":
                    job["step"] = t.get("title") or t.get("id") or ""
                    break
        except Exception:
            pass
    return job


def status() -> dict:
    packs = []
    installed_gb = 0.0
    total_gb = 0.0
    for p in PACKS:
        ok = _pack_installed(p["id"])
        total_gb += p["size_gb"]
        if ok:
            installed_gb += p["size_gb"]
        packs.append({
            "id": p["id"],
            "title": p["title"],
            "description": p["description"],
            "size_gb": p["size_gb"],
            "installed": ok,
        })
    return {
        "installed": all(p["installed"] for p in packs),
        "any_installed": any(p["installed"] for p in packs),
        "installed_gb": round(installed_gb, 1),
        "total_gb": round(total_gb, 1),
        "packs": packs,
        "job": _read_job_status(),
    }


def start_download(pack: str = "all") -> dict:
    global _proc, _active_pack, _last_error
    steps: list[str] = []
    if pack == "all":
        for p in PACKS:
            for s in p["steps"]:
                if s not in steps:
                    steps.append(s)
    else:
        hit = next((p for p in PACKS if p["id"] == pack), None)
        if not hit:
            raise ValueError(f"Unknown offline model pack: {pack}")
        steps = list(hit["steps"])

    with _lock:
        if _proc is not None and _proc.poll() is None:
            return status()
        _last_error = ""
        _active_pack = pack
        py = ROOT / ".venv" / "Scripts" / "python.exe"
        exe = str(py) if py.exists() else sys.executable
        cmd = [exe, str(ROOT / "setup" / "install.py"), "--only", ",".join(steps), "--no-pause", "--no-launch"]
        log.info("Starting offline model download (%s): %s", pack, cmd)
        _proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
    time.sleep(0.2)
    return status()


def cancel_download() -> dict:
    global _proc, _active_pack, _last_error
    with _lock:
        if _proc is not None and _proc.poll() is None:
            try:
                if sys.platform == "win32":
                    subprocess.run(["taskkill", "/PID", str(_proc.pid), "/T", "/F"],
                                   capture_output=True, creationflags=NO_WINDOW, timeout=10)
                else:
                    _proc.terminate()
            except Exception:
                pass
        _proc = None
        _active_pack = ""
        _last_error = ""
    return status()
