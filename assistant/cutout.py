"""AI background removal for the video editor (BiRefNet-lite, MIT licence, runs on this PC).

The model is downloaded only when the user asks for it, from a pinned revision, and every file
is checked against a known SHA-256 before it is used. Video frames go through the GPU when there
is one (CPU otherwise) and come out as a see-through WebM (VP9 with alpha) or PNG.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import threading
from pathlib import Path

from .config import ROOT

MODEL_DIR = ROOT / "data" / "models" / "birefnet-lite"
REPO = "ZhengPeng7/BiRefNet_lite"
REVISION = "aa62cd87eafb9cc43056d08ef3615a14628b831d"
FILES = {  # name: (sha256, size in bytes)
    "config.json": ("9dc8614fccddd40c601aeadc69b9db6dd820598179b2a2198492e6ffa016a824", 410),
    "BiRefNet_config.py": ("e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52", 298),
    "birefnet.py": ("af8568b5be406bf4d2a68a7ed6d72e40f73b37a1fb6fc9ebd71b5b3cbcd069c9", 92134),
    "model.safetensors": ("4417d89795250e698c3cb0ae8df15743810065f646f48a694fdfa7ca052d0815", 177634392),
}
TOTAL = sum(s for _, s in FILES.values())
MAX_SECONDS = 180  # longest clip we cut out in one go
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

_lock = threading.Lock()
_run_lock = threading.Lock()
_state = {"downloading": False, "done": 0, "error": ""}
_model = None


def _libs_ok() -> bool:
    import importlib.util as u
    return all(u.find_spec(m) for m in ("torch", "torchvision", "timm", "kornia", "einops", "transformers"))


def installed() -> bool:
    return all((MODEL_DIR / n).is_file() and (MODEL_DIR / n).stat().st_size == s for n, (_, s) in FILES.items())


def status() -> dict:
    with _lock:
        st = dict(_state)
    gpu = False
    try:
        import torch
        gpu = bool(torch.cuda.is_available())
    except Exception:
        pass
    return {"installed": installed(), "libs": _libs_ok(), "gpu": gpu, "size_bytes": TOTAL,
            "downloading": st["downloading"], "done_bytes": st["done"], "error": st["error"],
            "name": "BiRefNet-lite", "license": "MIT"}


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _worker() -> None:
    import requests
    try:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        done = 0
        for name, (sha, size) in FILES.items():
            dst = MODEL_DIR / name
            if dst.is_file() and dst.stat().st_size == size and _sha(dst) == sha:
                done += size
                with _lock:
                    _state["done"] = done
                continue
            tmp = dst.with_name(dst.name + ".part")
            url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}"
            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                        done += len(chunk)
                        with _lock:
                            _state["done"] = done
            if _sha(tmp) != sha:
                tmp.unlink(missing_ok=True)
                raise RuntimeError(f"{name} failed the SHA-256 check, so it was not used.")
            os.replace(tmp, dst)
        with _lock:
            _state.update(downloading=False, error="")
    except Exception as e:  # noqa: BLE001 - shown to the user
        with _lock:
            _state.update(downloading=False, error=str(e)[:300])


def start_install() -> dict:
    if not _libs_ok():
        raise RuntimeError("The AI libraries for background removal are missing on this PC.")
    with _lock:
        if not _state["downloading"] and not installed():
            _state.update(downloading=True, done=0, error="")
            threading.Thread(target=_worker, daemon=True).start()
    return status()


def _load():
    global _model
    if _model is None:
        if not installed():
            raise RuntimeError("Download the background-removal model first (AI Cutout).")
        for name, (sha, _) in FILES.items():  # check the code files again before running them
            if name.endswith(".py") and _sha(MODEL_DIR / name) != sha:
                raise RuntimeError("The background-removal model files were changed; download it again.")
        import torch
        from transformers import AutoModelForImageSegmentation
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        m = AutoModelForImageSegmentation.from_pretrained(str(MODEL_DIR), trust_remote_code=True, local_files_only=True)
        m.to(dev).eval()
        if dev == "cuda":
            m.half()
        _model = m
    return _model


def _alpha(frames):
    """frames: uint8 tensor N,H,W,3 on the model's device -> uint8 alpha N,H,W."""
    import torch
    import torch.nn.functional as F
    m = _load()
    p = next(m.parameters())
    x = frames.permute(0, 3, 1, 2).to(p.dtype) / 255.0
    h, w = x.shape[2:]
    x = F.interpolate(x, size=(1024, 1024), mode="bilinear", align_corners=False)
    mean = torch.tensor([0.485, 0.456, 0.406], device=x.device, dtype=x.dtype).view(1, 3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225], device=x.device, dtype=x.dtype).view(1, 3, 1, 1)
    with torch.no_grad():
        y = m((x - mean) / std)[-1].sigmoid()
    y = F.interpolate(y.float(), size=(h, w), mode="bilinear", align_corners=False)
    return (y[:, 0] * 255).clamp(0, 255).to(torch.uint8)


def cut_pil(im):
    """An RGB picture -> the same picture, see-through (RGBA)."""
    import numpy as np
    import torch
    from PIL import Image
    small = im.copy()
    small.thumbnail((1600, 1600))  # the model looks at 1024 px; sending more to the graphics card only takes time
    with _run_lock:
        dev = next(_load().parameters()).device
        a = _alpha(torch.from_numpy(np.asarray(small).copy()).unsqueeze(0).to(dev))[0].cpu().numpy()
    out = im.convert("RGBA")
    out.putalpha(Image.fromarray(a).resize(im.size, Image.BICUBIC))
    return out


def loaded() -> bool:
    return _model is not None


def cut_image(src: Path, out: Path) -> Path:
    import numpy as np
    import torch
    from PIL import Image
    with _run_lock:
        im = Image.open(src).convert("RGB")
        dev = next(_load().parameters()).device
        a = _alpha(torch.from_numpy(np.asarray(im).copy()).unsqueeze(0).to(dev))[0].cpu().numpy()
        rgba = np.dstack([np.asarray(im), a])
        tmp = out.with_name(out.stem + ".part.png")
        Image.fromarray(rgba, "RGBA").save(tmp)
        os.replace(tmp, out)
    return out


def _probe(src: Path) -> tuple[int, int, str]:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                        "-of", "csv=p=0", str(src)], capture_output=True, text=True, creationflags=NO_WINDOW)
    w, h, fps = r.stdout.strip().splitlines()[0].split(",")[:3]
    return int(w), int(h), fps


def cut_video(src: Path, out: Path, duration: float, has_audio: bool) -> Path:
    import numpy as np
    import torch
    if duration > MAX_SECONDS:
        raise RuntimeError(f"Clips up to {MAX_SECONDS // 60} minutes can have the background removed. Split it first.")
    w0, h0, fps = _probe(src)
    s = min(1.0, 1280 / max(w0, h0))  # same size limit as the green-screen copies
    w, h = int(w0 * s) // 2 * 2, int(h0 * s) // 2 * 2
    tmp = out.with_name(out.stem + ".part.webm")
    with _run_lock:
        dev = next(_load().parameters()).device
        dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                               stdout=subprocess.PIPE, creationflags=NO_WINDOW)
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", fps, "-i", "-",
                                "-i", str(src), "-map", "0:v", *(["-map", "1:a:0", "-c:a", "libopus", "-b:a", "160k"] if has_audio else ["-an"]),
                                "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", "-b:v", "6M",
                                "-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1", "-shortest", str(tmp)],
                               stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        n, batch = w * h * 3, (4 if dev.type == "cuda" else 1)
        try:
            while True:
                buf = []
                for _ in range(batch):
                    b = dec.stdout.read(n)
                    if len(b) < n:
                        break
                    buf.append(np.frombuffer(b, np.uint8).reshape(h, w, 3))
                if not buf:
                    break
                fr = torch.from_numpy(np.stack(buf)).to(dev)
                a = _alpha(fr)
                enc.stdin.write(torch.cat([fr, a.unsqueeze(-1)], -1).cpu().numpy().tobytes())
                if len(buf) < batch:
                    break
            enc.stdin.close()
            err = enc.stderr.read().decode(errors="ignore")
            if enc.wait() or not tmp.exists():
                raise RuntimeError("Could not save the cut-out video: " + err.strip()[-200:])
        except Exception:
            enc.kill()
            tmp.unlink(missing_ok=True)
            raise
        finally:
            dec.kill()
        os.replace(tmp, out)
    return out
