"""Optional offline AI model packs (~25 GB total).

FULATO can run immediately with any Free or Paid API key without downloading
the ~25 GB of offline models. Users who want 100% internet-free AI can
download the offline packs right from Settings -> Offline AI Models.
"""
from __future__ import annotations

import ctypes
import json
import logging
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import ROOT

log = logging.getLogger(__name__)
MODELS = ROOT / "models"
LOGS = ROOT / "logs"
DATA_DIR = ROOT / "data"
STATUS_FILE = LOGS / "install_status.json"
BENCHMARK_FILE = DATA_DIR / "benchmarks" / "pc_local_benchmark.json"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
OLLAMA_URL = "http://127.0.0.1:11434"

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


# ── Windows PC Local AI Model Store (Ollama / CUDA / llama.cpp) ──────────────

PC_MODEL_CATALOG: list[dict] = [
    {
        "id": "qwen3.8:27b",
        "ollama_tag": "qwen3.8:27b",
        "platform": "windows",
        "name": "Qwen 3.8 27B Instruct",
        "publisher": "Alibaba Qwen",
        "parameters": "27.3B",
        "architecture": "qwen35",
        "quantization": "Q4_K_M",
        "download_size_gb": 17.0,
        "estimated_ram_gb": 20.0,
        "recommended_vram_gb": 20.0,
        "min_vram_gb": 18.0,
        "context_length": 8192,
        "max_context_length": 262144,
        "runtime": "Ollama (GPU / CPU)",
        "modalities": ["Text", "Vision", "Tools", "Thinking"],
        "languages": "Multilingual (all supported languages & scripts)",
        "license": "Apache-2.0",
        "official_source": "https://ollama.com/library/qwen3.8",
        "sha256": "Verified by Ollama manifest digest",
        "category": "advanced",
        "badges": ["High-VRAM Tier", "Best Quality"],
        "notes": "High-capacity model for PCs with 20 GB+ dedicated VRAM. Fits cleanly in GPU memory with 8K context, vision, and tool calling.",
    },
    {
        "id": "qwen3:30b-a3b",
        "ollama_tag": "qwen3:30b-a3b",
        "platform": "windows",
        "name": "Qwen 3 30B-A3B (MoE)",
        "publisher": "Alibaba Qwen",
        "parameters": "30.5B total (3.3B active MoE)",
        "architecture": "qwen3moe",
        "quantization": "Q4_K_M",
        "download_size_gb": 18.6,
        "estimated_ram_gb": 21.0,
        "recommended_vram_gb": 21.0,
        "min_vram_gb": 19.0,
        "context_length": 8192,
        "max_context_length": 40960,
        "runtime": "Ollama (GPU / CPU)",
        "modalities": ["Text", "Tools", "Thinking"],
        "languages": "Multilingual (all supported languages & scripts)",
        "license": "Apache-2.0",
        "official_source": "https://ollama.com/library/qwen3",
        "sha256": "Verified by Ollama manifest digest",
        "category": "advanced",
        "badges": ["High-VRAM MoE", "Fast Generation"],
        "notes": "Mixture-of-Experts model activating only 3.3B parameters per token for fast generation on 21 GB+ VRAM PCs.",
    },
    {
        "id": "qwen3.5:9b",
        "ollama_tag": "qwen3.5:9b",
        "platform": "windows",
        "name": "Qwen 3.5 9B Instruct",
        "publisher": "Alibaba Qwen",
        "parameters": "9.0B",
        "architecture": "qwen35",
        "quantization": "Q4_K_M",
        "download_size_gb": 6.6,
        "estimated_ram_gb": 9.0,
        "recommended_vram_gb": 8.0,
        "min_vram_gb": 7.0,
        "context_length": 8192,
        "max_context_length": 262144,
        "runtime": "Ollama (GPU / CPU)",
        "modalities": ["Text", "Vision", "Tools", "Thinking"],
        "languages": "Multilingual (all supported languages & scripts)",
        "license": "Apache-2.0",
        "official_source": "https://ollama.com/library/qwen3.5",
        "sha256": "Verified by Ollama manifest digest",
        "category": "standard",
        "badges": ["Balanced Tier", "8 GB+ VRAM"],
        "notes": "Balanced multilingual model for 8 GB+ GPU PCs or high-RAM systems, with strong reasoning and speed.",
    },
    {
        "id": "qwen3.5:4b",
        "ollama_tag": "qwen3.5:4b",
        "platform": "windows",
        "name": "Qwen 3.5 4B Instruct",
        "publisher": "Alibaba Qwen",
        "parameters": "4.2B",
        "architecture": "qwen35",
        "quantization": "Q4_K_M",
        "download_size_gb": 3.3,
        "estimated_ram_gb": 5.5,
        "recommended_vram_gb": 4.5,
        "min_vram_gb": 4.0,
        "context_length": 8192,
        "max_context_length": 262144,
        "runtime": "Ollama (GPU / CPU)",
        "modalities": ["Text", "Vision", "Tools", "Thinking"],
        "languages": "Multilingual (all supported languages & scripts)",
        "license": "Apache-2.0",
        "official_source": "https://ollama.com/library/qwen3.5",
        "sha256": "Verified by Ollama manifest digest",
        "category": "lightweight",
        "badges": ["Entry GPU / CPU", "Compact"],
        "notes": "Compact model for 4 GB+ GPUs or 12 GB+ RAM CPU-only Windows, macOS, and Linux PCs.",
    },
    {
        "id": "qwen2.5:1.5b",
        "ollama_tag": "qwen2.5:1.5b",
        "platform": "windows",
        "name": "Qwen 2.5 1.5B Instruct",
        "publisher": "Alibaba Qwen",
        "parameters": "1.5B",
        "architecture": "qwen2",
        "quantization": "Q4_K_M",
        "download_size_gb": 1.0,
        "estimated_ram_gb": 2.5,
        "recommended_vram_gb": 2.0,
        "min_vram_gb": 0.0,
        "context_length": 8192,
        "max_context_length": 32768,
        "runtime": "Ollama (GPU / CPU)",
        "modalities": ["Text"],
        "languages": "Multilingual (all supported languages & scripts)",
        "license": "Apache-2.0",
        "official_source": "https://ollama.com/library/qwen2.5",
        "sha256": "Verified by Ollama manifest digest",
        "category": "lightweight",
        "badges": ["Ultra-Light", "Any PC / CPU"],
        "notes": "Runs smoothly on almost any PC, also laptops without a graphics card, with 4-8 GB RAM and no dedicated GPU.",
    },
]

_pc_lock = threading.Lock()
_pc_pull_stop = threading.Event()
_pc_pull_state: dict = {
    "running": False,
    "model_id": "",
    "status": "",
    "percent": 0,
    "completed_bytes": 0,
    "total_bytes": 0,
    "error": "",
}


def _ollama_installed_map() -> tuple[bool, dict[str, dict]]:
    """Return (ollama_online, {model_name: tag_metadata}) from local Ollama."""
    try:
        import requests
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=2.0)
        if r.ok:
            out: dict[str, dict] = {}
            for m in r.json().get("models", []):
                name = str(m.get("name") or "").strip()
                if name:
                    out[name] = {
                        "size_bytes": int(m.get("size") or 0),
                        "digest": str(m.get("digest") or ""),
                        "modified_at": str(m.get("modified_at") or ""),
                        "details": m.get("details") or {},
                    }
            return True, out
    except Exception:
        pass
    return False, {}


def _ollama_running_models() -> list[dict]:
    try:
        import requests
        r = requests.get(f"{OLLAMA_URL}/api/ps", timeout=1.5)
        if r.ok:
            return [
                {
                    "name": str(m.get("name") or ""),
                    "size_bytes": int(m.get("size") or 0),
                    "size_vram_bytes": int(m.get("size_vram") or 0),
                }
                for m in r.json().get("models", [])
            ]
    except Exception:
        pass
    return []


def pc_hardware_info() -> dict:
    """Inspect any PC's GPU (NVIDIA CUDA, AMD/Intel/integrated), VRAM, system RAM, disk space, and Ollama runtime."""
    gpus: list[dict] = []
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=3, creationflags=NO_WINDOW,
            ).stdout.strip()
            for line in out.splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 3:
                    gpus.append({
                        "name": parts[0],
                        "vram_total_gb": round(float(parts[1]) / 1024.0, 1),
                        "vram_free_gb": round(float(parts[2]) / 1024.0, 1),
                        "cuda": True,
                        "backend": "CUDA",
                    })
        except Exception:
            pass

    if not gpus and sys.platform == "win32":
        try:
            ps_out = subprocess.run(
                [
                    "powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_VideoController | ForEach-Object { \"$($_.Name)|$($_.AdapterRAM)\" }",
                ],
                capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW,
            ).stdout.strip()
            for line in ps_out.splitlines():
                if "|" not in line:
                    continue
                name, raw_ram = [p.strip() for p in line.split("|", 1)]
                if not name:
                    continue
                try:
                    ram_gb = round(float(raw_ram) / (1024 ** 3), 1) if raw_ram else 0.0
                except Exception:
                    ram_gb = 0.0
                gpus.append({
                    "name": name,
                    "vram_total_gb": ram_gb,
                    "vram_free_gb": ram_gb,
                    "cuda": False,
                    "backend": "Vulkan/ROCm/DirectML" if ram_gb >= 2.0 else "CPU / Integrated GPU",
                })
        except Exception:
            pass

    ram_total_gb = 0.0
    ram_free_gb = 0.0
    try:
        import psutil
        vm = psutil.virtual_memory()
        ram_total_gb = round(vm.total / (1024 ** 3), 1)
        ram_free_gb = round(vm.available / (1024 ** 3), 1)
    except Exception:
        if sys.platform == "win32":
            class _MemStat(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            ms = _MemStat()
            ms.dwLength = ctypes.sizeof(_MemStat)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                ram_total_gb = round(ms.ullTotalPhys / (1024 ** 3), 1)
                ram_free_gb = round(ms.ullAvailPhys / (1024 ** 3), 1)

    disk_free_gb = round(shutil.disk_usage(ROOT).free / (1024 ** 3), 1)
    ollama_online, installed = _ollama_installed_map()
    running = _ollama_running_models() if ollama_online else []
    cuda_gpus = [g for g in gpus if g.get("cuda")]
    discrete_non_cuda = [g for g in gpus if not g.get("cuda") and g.get("vram_total_gb", 0) >= 2.0]
    best_vram = max((g.get("vram_total_gb", 0.0) for g in (cuda_gpus or discrete_non_cuda or gpus)), default=0.0)
    best_vram_free = max((g.get("vram_free_gb", 0.0) for g in (cuda_gpus or discrete_non_cuda or gpus)), default=0.0)
    acceleration = "CUDA" if cuda_gpus else ("GPU (Non-CUDA)" if discrete_non_cuda else "CPU")

    return {
        "gpu_name": (cuda_gpus or discrete_non_cuda or gpus)[0]["name"] if gpus else "CPU Only",
        "cuda": bool(cuda_gpus),
        "acceleration": acceleration,
        "gpus": gpus,
        "vram_total_gb": best_vram,
        "vram_free_gb": best_vram_free,
        "ram_total_gb": ram_total_gb,
        "ram_free_gb": ram_free_gb,
        "disk_free_gb": disk_free_gb,
        "ollama_online": ollama_online,
        "installed_count": len(installed),
        "running_models": running,
    }


def _pick_recommended_pc_id(hw: dict) -> str:
    """Choose the best-fitting model ID dynamically for whatever GPU/CPU/RAM this PC has."""
    cuda = bool(hw.get("cuda"))
    acc = str(hw.get("acceleration") or ("CUDA" if cuda else "CPU"))
    vram = float(hw.get("vram_total_gb", 0)) if (cuda or acc == "GPU (Non-CUDA)") else 0.0
    ram = float(hw.get("ram_total_gb", 0))
    if vram >= 20.0:
        return "qwen3.8:27b"
    if vram >= 8.0:
        return "qwen3.5:9b"
    if vram >= 4.0 or ram >= 12.0:
        return "qwen3.5:4b"
    return "qwen2.5:1.5b"


def evaluate_pc_model_compatibility(hw: dict, model: dict, recommended_id: str | None = None) -> dict:
    """Evaluate any PC catalog model dynamically against this PC's GPU VRAM, system RAM, disk, and Ollama status."""
    rec_id = recommended_id if recommended_id is not None else _pick_recommended_pc_id(hw)
    model_id = str(model.get("id") or "")
    need_disk = float(model.get("download_size_gb", 0)) + 2.0
    disk_free = float(hw.get("disk_free_gb", 0))
    vram_total = float(hw.get("vram_total_gb", 0))
    ram_total = float(hw.get("ram_total_gb", 0))
    min_vram = float(model.get("min_vram_gb", 0))
    rec_vram = float(model.get("recommended_vram_gb", min_vram))
    est_ram = float(model.get("estimated_ram_gb", 0))
    dl_gb = float(model.get("download_size_gb", 0))
    cuda = bool(hw.get("cuda"))
    acc = str(hw.get("acceleration") or ("CUDA" if cuda else "CPU"))
    has_gpu_vram = cuda or (acc == "GPU (Non-CUDA)" and vram_total >= 2.0)

    def _finish(default_status: str, default_reason: str) -> dict:
        if disk_free < need_disk and not model.get("installed"):
            return {"status": "Requires More Storage", "reason": f"Needs ~{need_disk:.1f} GB free storage ({disk_free:.1f} GB available)."}
        if not hw.get("ollama_online"):
            return {"status": "Ollama Required", "reason": "Start Ollama on this PC to pull, load, or run local models."}
        return {"status": default_status, "reason": default_reason}

    # Ultra-light or GPU-fitting model paths
    if min_vram == 0.0:
        if has_gpu_vram and vram_total >= rec_vram:
            st = "Recommended" if model_id == rec_id else "Compatible"
            return _finish(st, f"Runs quickly on GPU ({vram_total:.1f} GB VRAM) or CPU on any PC.")
        if ram_total >= est_ram + 1.5:
            st = "Recommended" if model_id == rec_id else "Compatible"
            return _finish(st, f"Fits smoothly in {ram_total:.1f} GB system RAM (works on CPU-only PCs).")
        return {"status": "Requires More RAM", "reason": f"Needs ~{est_ram + 1.5:.0f} GB system RAM ({ram_total:.1f} GB detected)."}

    if has_gpu_vram and vram_total >= min_vram - 0.5:
        if model_id == rec_id:
            return _finish("Recommended", f"Best match for this PC's {vram_total:.1f} GB VRAM ({acc}) with 8K context headroom.")
        if vram_total >= rec_vram:
            return _finish("Compatible", f"Fits cleanly in {vram_total:.1f} GB VRAM ({acc}).")
        return _finish("Limited Performance", f"Tight VRAM fit ({vram_total:.1f} GB vs {rec_vram:.0f} GB recommended).")

    # Fallback for CPU-only, non-CUDA, or smaller-VRAM PCs using system RAM
    if dl_gb <= 7.0 and ram_total >= est_ram + 1.5:
        if dl_gb <= 4.5 and ram_total >= 12.0:
            st = "Recommended" if model_id == rec_id else "Compatible"
            return _finish(st, f"Compatible on CPU/RAM ({ram_total:.1f} GB RAM detected).")
        return _finish("Limited Performance", f"Runs on CPU using system RAM ({ram_total:.1f} GB detected); slower than dedicated GPU acceleration.")

    if has_gpu_vram and vram_total >= min_vram * 0.5 and ram_total >= est_ram + 4.0:
        return _finish("Limited Performance", f"VRAM ({vram_total:.1f} GB) is below {rec_vram:.0f} GB; partial CPU offload will reduce speed.")

    if not has_gpu_vram:
        return {"status": "Requires More RAM", "reason": f"Requires ~{est_ram + 2:.0f} GB system RAM or a {rec_vram:.0f} GB GPU ({ram_total:.1f} GB RAM detected)."}
    return {"status": "Requires More VRAM", "reason": f"Requires at least {min_vram:.0f} GB VRAM ({vram_total:.1f} GB detected)."}


def _read_pc_benchmarks() -> dict:
    if BENCHMARK_FILE.exists():
        try:
            return json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def pc_catalog(active_model: str = "") -> dict:
    """Return universal PC hardware compatibility, catalog models, pull state, and saved benchmarks."""
    hw = pc_hardware_info()
    rec_id = _pick_recommended_pc_id(hw)
    _, installed = _ollama_installed_map()
    running_names = {m.get("name", "") for m in hw.get("running_models", [])}
    benchmarks = _read_pc_benchmarks()
    bench_by_model = benchmarks.get("models") if isinstance(benchmarks.get("models"), dict) else {}

    models = []
    for entry in PC_MODEL_CATALOG:
        tag = entry["ollama_tag"]
        inst = installed.get(tag)
        item = dict(entry)
        item["installed"] = inst is not None
        item["active"] = (tag == active_model)
        item["loaded_in_vram"] = (tag in running_names)
        item["recommended_for_device"] = (item["id"] == rec_id)
        if inst:
            if inst.get("size_bytes"):
                item["installed_size_gb"] = round(inst["size_bytes"] / (1024 ** 3), 2)
            if inst.get("digest"):
                item["sha256"] = inst["digest"]
        item["compatibility"] = evaluate_pc_model_compatibility(hw, item, recommended_id=rec_id)
        if tag in bench_by_model:
            item["benchmark"] = bench_by_model[tag]
        models.append(item)

    with _pc_lock:
        pull_job = dict(_pc_pull_state)

    return {
        "hardware": hw,
        "recommended_model_id": rec_id,
        "active_model": active_model,
        "models": models,
        "pull_job": pull_job,
        "benchmark_meta": {
            "run_at": benchmarks.get("run_at", ""),
            "gpu": benchmarks.get("gpu", ""),
        } if benchmarks else None,
    }


def _run_pc_pull(tag: str) -> None:
    try:
        import requests
        with requests.post(
            f"{OLLAMA_URL}/api/pull",
            json={"name": tag, "stream": True},
            stream=True,
            timeout=(10, 120),
        ) as r:
            if not r.ok:
                raise RuntimeError(f"Ollama pull returned HTTP {r.status_code}")
            for raw in r.iter_lines(decode_unicode=True):
                if _pc_pull_stop.is_set():
                    with _pc_lock:
                        _pc_pull_state.update({"running": False, "status": "Cancelled", "error": ""})
                    return
                if not raw:
                    continue
                try:
                    ev = json.loads(raw)
                except Exception:
                    continue
                if ev.get("error"):
                    raise RuntimeError(str(ev["error"]))
                total = int(ev.get("total") or 0)
                completed = int(ev.get("completed") or 0)
                pct = min(100, int(completed / total * 100)) if total > 0 else _pc_pull_state.get("percent", 0)
                with _pc_lock:
                    _pc_pull_state.update({
                        "status": str(ev.get("status") or "downloading"),
                        "total_bytes": total,
                        "completed_bytes": completed,
                        "percent": pct,
                    })
        with _pc_lock:
            _pc_pull_state.update({"running": False, "status": "completed", "percent": 100, "error": ""})
    except Exception as e:
        with _pc_lock:
            _pc_pull_state.update({"running": False, "status": "error", "error": str(e)})


def start_pc_pull(model_id: str) -> dict:
    """Start pulling a verified model from PC_MODEL_CATALOG through local Ollama."""
    hit = next((m for m in PC_MODEL_CATALOG if m["id"] == model_id or m["ollama_tag"] == model_id), None)
    if not hit:
        raise ValueError(f"Unknown Windows PC catalog model: {model_id}")
    tag = hit["ollama_tag"]
    with _pc_lock:
        if _pc_pull_state.get("running"):
            return dict(_pc_pull_state)
        _pc_pull_stop.clear()
        _pc_pull_state.update({
            "running": True,
            "model_id": tag,
            "status": "starting",
            "percent": 0,
            "completed_bytes": 0,
            "total_bytes": 0,
            "error": "",
        })
    threading.Thread(target=_run_pc_pull, args=(tag,), daemon=True).start()
    return dict(_pc_pull_state)


def cancel_pc_pull() -> dict:
    _pc_pull_stop.set()
    with _pc_lock:
        _pc_pull_state.update({"running": False, "status": "Cancelled"})
        return dict(_pc_pull_state)


def unload_pc_model(model_id: str) -> dict:
    """Unload a model from GPU VRAM via Ollama keep_alive=0."""
    hit = next((m for m in PC_MODEL_CATALOG if m["id"] == model_id or m["ollama_tag"] == model_id), None)
    if not hit:
        raise ValueError(f"Unknown Windows PC catalog model: {model_id}")
    import requests
    r = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json={"model": hit["ollama_tag"], "keep_alive": 0, "prompt": "", "stream": False},
        timeout=15,
    )
    if not r.ok:
        raise RuntimeError(f"Ollama unload failed (HTTP {r.status_code})")
    return {"unloaded": True, "model_id": hit["ollama_tag"]}


def delete_pc_model(model_id: str, active_model: str = "") -> dict:
    """Delete an installed inactive model from local Ollama storage."""
    hit = next((m for m in PC_MODEL_CATALOG if m["id"] == model_id or m["ollama_tag"] == model_id), None)
    if not hit:
        raise ValueError(f"Unknown Windows PC catalog model: {model_id}")
    tag = hit["ollama_tag"]
    if tag == active_model:
        raise ValueError("Switch to another model before deleting the active model.")
    import requests
    r = requests.delete(f"{OLLAMA_URL}/api/delete", json={"name": tag}, timeout=20)
    if not r.ok:
        raise RuntimeError(f"Ollama delete failed (HTTP {r.status_code})")
    return {"deleted": True, "model_id": tag}
