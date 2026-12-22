"""Final check that the offline assistant's parts work. Writes logs/verify.json."""
import json, os, shutil, subprocess, time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
ROOT = Path(__file__).resolve().parent.parent
M, LOGS = ROOT / "models", ROOT / "logs"
results = []


def check(name, fn):
    t = time.time()
    try:
        info, ok = fn(), True
    except Exception as e:
        info, ok = f"{type(e).__name__}: {e}", False
    results.append({"name": name, "ok": ok, "info": str(info)[:300], "secs": round(time.time() - t, 1)})
    print(("[ OK ] " if ok else "[FAIL] ") + name + "  " + str(info)[:200], flush=True)


def gpu():
    import torch
    assert torch.cuda.is_available(), "CUDA not available"
    return f"torch {torch.__version__} on {torch.cuda.get_device_name(0)}"


def whisper(path):
    def f():
        import torch  # noqa: F401
        import numpy as np
        from faster_whisper import WhisperModel
        m = WhisperModel(str(path), device="cuda", compute_type="float16")
        list(m.transcribe(np.zeros(16000, dtype=np.float32))[0])
        return "loads on GPU"
    return f


def files(path, names):
    def f():
        miss = [n for n in names if not (path / n).exists()]
        assert not miss, f"missing {miss}"
        return "ok"
    return f


def kokoro():
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(str(M / "tts/kokoro/kokoro-v1.0.onnx"), str(M / "tts/kokoro/voices-v1.0.bin"))
    s, sr = k.create("All systems are online.", voice="bm_george", speed=1.0, lang="en-gb")
    sf.write(LOGS / "test_voice_en.wav", s, sr)
    return f"{len(s) / sr:.1f}s test audio in logs"


def ollama():
    import requests
    have = {m["name"] for m in requests.get("http://127.0.0.1:11434/api/tags", timeout=10).json()["models"]}
    need = ["qwen3.5:9b", "qwen3-embedding:0.6b", "gemma4:12b"]
    miss = [n for n in need if n not in have]
    assert not miss, f"missing {miss}"
    return ", ".join(sorted(have))


def audio():
    import sounddevice as sd
    i, o = sd.default.device
    return f"mic: {sd.query_devices(i)['name']} | speaker: {sd.query_devices(o)['name']}"


def chromium():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        p.chromium.launch(headless=True).close()
    return "launches"


def winmcp():
    out = subprocess.run([shutil.which("uv") or "uv", "tool", "list"], capture_output=True, text=True).stdout
    assert "windows-mcp" in out, "not installed"
    return "installed"


check("GPU + PyTorch", gpu)
check("Whisper small (wake word)", whisper(M / "stt/faster-whisper-small"))
check("Whisper large-v3", whisper(M / "stt/faster-whisper-large-v3"))
check("Whisper Bangla (fast)", whisper(M / "stt/whisper-turbo-bn-ct2"))
check("Bangla voice model", files(M / "tts/chatterbox-bangla",
                                  ["t3_cfg.safetensors", "s3gen.safetensors", "ve.safetensors", "tokenizer.json", "conds.pt"]))
check("Bangla voice kit", files(ROOT / "vendor/chatterbox-finetuning", ["src"]))
check("Bangla voice packages", lambda: __import__("conformer") and __import__("perth") and __import__("s3tokenizer") and "imports")
check("English voice (Kokoro)", kokoro)
check("Ollama models", ollama)
check("Mic and speaker", audio)
def pc_control():  # own process: pywinauto needs a fresh COM thread mode
    import sys
    r = subprocess.run([sys.executable, "-c", "import pyautogui, pywinauto, uiautomation, pycaw, mss"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr.strip()[-200:]
    return "imports"


check("PC control packages", pc_control)
check("Browser (Chromium)", chromium)
check("Windows-MCP", winmcp)
check("Phone tools (scrcpy + adb)", files(ROOT / "tools/scrcpy", ["scrcpy.exe", "adb.exe"]))
check("App builder (Electron)", files(ROOT / "app/node_modules", ["electron/dist/electron.exe", "three", "react"]))

(LOGS / "verify.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
bad = [r["name"] for r in results if not r["ok"]]
print(f"\n{len(results) - len(bad)}/{len(results)} checks passed" + (f"; failed: {bad}" if bad else ""))
raise SystemExit(1 if bad else 0)
