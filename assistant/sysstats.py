"""How busy the PC is, measured the way Windows Task Manager does it, so both show the same numbers.

* CPU: "% Processor Utility" (it counts turbo speed; psutil's "processor time" is lower or higher than Task Manager).
* GPU: the busiest engine of the busiest graphics card, each engine summed over all programs.
* VRAM: dedicated memory in use on that card. RAM: memory in use.

One thread reads the counters every second, only while somebody is looking. Without the Windows counters psutil and
nvidia-smi are used."""
from __future__ import annotations

import ctypes
import logging
import re
import shutil
import subprocess
import sys
import threading
import time

import psutil

log = logging.getLogger("assistant.sysstats")
GB = 1024 ** 3
LOOKING = 10.0  # seconds after the last question that the thread keeps measuring
_CPU = r"\Processor Information(_Total)\% Processor Utility"
_GPU = r"\GPU Engine(*)\Utilization Percentage"
_MEM = r"\GPU Adapter Memory(*)\Dedicated Usage"

_lock = threading.Lock()
_now: dict = {}
_asked = 0.0
_thread: threading.Thread | None = None
_first = threading.Event()


class _Value(ctypes.Structure):
    _fields_ = [("status", ctypes.c_uint32), ("value", ctypes.c_double)]


class _Item(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar_p), ("v", _Value)]


class Counters:
    """A few Windows performance counters (pdh.dll)."""

    def __init__(self, paths: list[str]):
        self.pdh = ctypes.WinDLL("pdh")
        self.q = ctypes.c_void_p()
        if self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.q)):
            raise OSError("no performance counters")
        self.h = {}
        for p in paths:
            h = ctypes.c_void_p()
            if not self.pdh.PdhAddEnglishCounterW(self.q, ctypes.c_wchar_p(p), None, ctypes.byref(h)):
                self.h[p] = h
        self.pdh.PdhCollectQueryData(self.q)

    def collect(self) -> None:
        self.pdh.PdhCollectQueryData(self.q)

    def read(self, path: str) -> list[tuple[str, float]]:
        h = self.h.get(path)
        if not h:
            return []
        size, n = ctypes.c_uint32(0), ctypes.c_uint32(0)
        fmt = 0x200 | 0x8000  # a double, not cut at 100
        self.pdh.PdhGetFormattedCounterArrayW(h, fmt, ctypes.byref(size), ctypes.byref(n), None)
        if not size.value:
            return []
        buf = ctypes.create_string_buffer(size.value)
        if self.pdh.PdhGetFormattedCounterArrayW(h, fmt, ctypes.byref(size), ctypes.byref(n), buf):
            return []
        items = ctypes.cast(buf, ctypes.POINTER(_Item))
        return [(items[i].name, items[i].v.value) for i in range(n.value) if items[i].v.status in (0, 1)]

    def close(self) -> None:
        self.pdh.PdhCloseQuery(self.q)


def gpu_load(engines: list[tuple[str, float]]) -> dict[str, float]:
    """Per graphics card, its busiest engine in percent. Names look like pid_1_luid_0x0_0xA_phys_0_eng_3_engtype_3D."""
    sums: dict[tuple[str, str], float] = {}
    for name, v in engines:
        m = re.search(r"(luid_\w+?_\w+?_phys_\d+)_eng_(\d+)", name)
        if m:
            sums[m.groups()] = sums.get(m.groups(), 0.0) + v
    out: dict[str, float] = {}
    for (card, _), v in sums.items():
        out[card] = min(100.0, max(out.get(card, 0.0), v))
    return out


def _smi() -> dict:
    if not shutil.which("nvidia-smi"):
        return {}
    try:
        g = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.splitlines()[0].split(", ")
        return {"gpu": float(g[0]), "used": float(g[1]) / 1024, "total": float(g[2]) / 1024, "temp": float(g[3])}
    except Exception:
        return {}


def _vram_total() -> float:
    """GB of the largest graphics card, from the driver's own registry entry (works for every maker)."""
    best = 0
    try:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        for i in range(12):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{base}\\{i:04d}") as k:
                    best = max(best, int(winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0]))
            except (OSError, TypeError, ValueError):
                continue
    except ImportError:
        pass
    return best / GB


def _measure(c: Counters | None, smi: dict, total: float) -> dict:
    vm = psutil.virtual_memory()
    v = {"ram": vm.percent, "ram_used_gb": round((vm.total - vm.available) / GB, 1), "ram_total_gb": round(vm.total / GB, 1),
         "disk": psutil.disk_usage("C:/" if sys.platform == "win32" else "/").percent}
    cpu = c.read(_CPU) if c else []
    v["cpu"] = round(min(100.0, cpu[0][1]), 1) if cpu else psutil.cpu_percent(None)
    mem = {re.sub(r"^.*?(luid_)", r"\1", n): x for n, x in c.read(_MEM)} if c else {}
    load = gpu_load(c.read(_GPU)) if c else {}
    if mem:
        card = max(mem, key=mem.get)  # with an integrated card too, the one that really holds the work
        v["gpu"], used = round(load.get(card, 0.0), 1), mem[card] / GB
        total = total or smi.get("total", 0)
    elif smi:
        v["gpu"], used, total = smi["gpu"], smi["used"], smi["total"]
    else:
        return v
    if total:
        v.update(vram=round(min(100.0, used / total * 100), 1), vram_used_gb=round(used, 1), vram_total_gb=round(total, 1))
    if "temp" in smi:
        v["gpu_temp"] = smi["temp"]
    return v


def _run() -> None:
    global _now, _thread
    c, born, smi, smi_t, total = None, 0.0, {}, 0.0, _vram_total()
    psutil.cpu_percent(None)
    while True:
        t = time.time()
        with _lock:
            if t - _asked > LOOKING:
                _thread = None
                _first.clear()
                break
        try:
            if sys.platform == "win32" and (c is None or t - born > 60):  # programs come and go: look for new ones
                if c:
                    c.close()
                c, born = Counters([_CPU, _GPU, _MEM]), t
                time.sleep(0.5)
            if t - smi_t > (30 if c else 3):
                smi, smi_t = _smi(), t
            if c:
                c.collect()
            _now = _measure(c, smi, total)
        except Exception:
            log.exception("could not measure")
            c = None
            _now = _now or {"cpu": psutil.cpu_percent(None), "ram": psutil.virtual_memory().percent}
        _first.set()
        time.sleep(max(0.2, 1.0 - (time.time() - t)))
    if c:
        c.close()


def stats() -> dict:
    """The latest measurement, at most about a second old."""
    global _asked, _thread
    with _lock:
        _asked = time.time()
        if _thread is None:
            _first.clear()
            _thread = threading.Thread(target=_run, daemon=True, name="sysstats")
            _thread.start()
    _first.wait(4)
    return dict(_now)
