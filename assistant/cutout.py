"""AI background removal for pictures (BiRefNet-lite, MIT licence, runs on this PC).

The model is used when it is on this PC; its code files are checked against a known SHA-256 before
they run. Without it, picture_ask.py uses a small model of its own. Pictures go through the GPU when there is one
(CPU otherwise) and come out as a see-through PNG.
"""
from __future__ import annotations

import hashlib
import threading
from pathlib import Path

from .config import ROOT

MODEL_DIR = ROOT / "data" / "models" / "birefnet-lite"
FILES = {  # https://huggingface.co/ZhengPeng7/BiRefNet_lite at aa62cd87eafb9cc43056d08ef3615a14628b831d: name: (sha256, size in bytes)
    "config.json": ("9dc8614fccddd40c601aeadc69b9db6dd820598179b2a2198492e6ffa016a824", 410),
    "BiRefNet_config.py": ("e7b8c2a74f6cea6a59553d517f71d47f2c1d90e670a13416af17c25fe2f3dc52", 298),
    "birefnet.py": ("af8568b5be406bf4d2a68a7ed6d72e40f73b37a1fb6fc9ebd71b5b3cbcd069c9", 92134),
    "model.safetensors": ("4417d89795250e698c3cb0ae8df15743810065f646f48a694fdfa7ca052d0815", 177634392),
}
_run_lock = threading.Lock()
_model = None


def _libs_ok() -> bool:
    import importlib.util as u
    return all(u.find_spec(m) for m in ("torch", "torchvision", "timm", "kornia", "einops", "transformers"))


def installed() -> bool:
    return all((MODEL_DIR / n).is_file() and (MODEL_DIR / n).stat().st_size == s for n, (_, s) in FILES.items())


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _load():
    global _model
    if _model is None:
        if not installed():
            raise RuntimeError("The background-removal model is not on this PC.")
        for name, (sha, _) in FILES.items():  # check the code files again before running them
            if name.endswith(".py") and _sha(MODEL_DIR / name) != sha:
                raise RuntimeError("The background-removal model files were changed, so they were not used.")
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


def _boxes(x, r: int):
    """Mean of every pixel's neighborhood, 2r+1 wide; the edge of the picture counts only what is inside it."""
    import torch.nn.functional as F
    n = 2 * r + 1  # across, then down: the same result as the whole square at once, and much quicker
    return F.avg_pool2d(F.avg_pool2d(x, (1, n), 1, (0, r), count_include_pad=False), (n, 1), 1, (r, 0), count_include_pad=False)


def _refine(frames, alpha):
    """Follows the picture's own edges in the unsure rim of the mask (guided filter), so that hair and cloth end where they really end."""
    import torch
    g = (frames.float() / 255 * torch.tensor([0.299, 0.587, 0.114], device=frames.device)).sum(-1)[:, None]
    a = alpha.float()[:, None] / 255
    r = max(2, round(max(g.shape[2:]) / 320))
    mg, ma = _boxes(g, r), _boxes(a, r)
    k = (_boxes(g * a, r) - mg * ma) / (_boxes(g * g, r) - mg * mg + 1e-4)
    q = (_boxes(k, r) * g + _boxes(ma - k * mg, r)).clamp(0, 1)
    rim = ((ma > 0.02) & (ma < 0.98)).float()
    a = a * (1 - rim) + (0.5 * a + 0.5 * q) * rim
    return (((a - 0.06) / 0.88).clamp(0, 1)[:, 0] * 255).to(torch.uint8)


def _colors(frames, alpha):
    """The person's own colors in the half see-through rim. Without this the old background shines through as a light or colored edge."""
    import torch
    f = frames.permute(0, 3, 1, 2).float() / 255
    a = alpha.float()[:, None] / 255
    est = f
    for r in (max(4, round(max(f.shape[2:]) / 45)), max(2, round(max(f.shape[2:]) / 240))):
        fg = _boxes(est * a, r) / (_boxes(a, r) + 1e-5)
        bg = _boxes(f * (1 - a), r) / (_boxes(1 - a, r) + 1e-5)
        est = (fg + a * (f - a * fg - (1 - a) * bg)).clamp(0, 1)
    est = torch.where(a > 0.995, f, est)
    return (est * 255).round().to(torch.uint8).permute(0, 2, 3, 1)


def _picture(im):
    """RGB picture -> see-through one. A second, closer look at the person (the model sees 1024 px at a time) keeps fine hair."""
    import numpy as np
    import torch
    from PIL import Image
    dev = next(_load().parameters()).device
    x = torch.from_numpy(np.asarray(im).copy()).unsqueeze(0).to(dev)
    h, w = x.shape[1:3]
    big = max(h, w) > 2048
    small = torch.from_numpy(np.asarray(im.resize((round(w * 2048 / max(h, w)), round(h * 2048 / max(h, w))), Image.LANCZOS)).copy()).unsqueeze(0).to(dev) if big else x
    a = _alpha(small)[0].cpu().numpy()
    if big:
        a = np.asarray(Image.fromarray(a).resize((w, h), Image.BICUBIC)).copy()
    ys, xs = np.nonzero(a > 60)
    if len(xs):
        l, r, t, b = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        m = round(0.06 * max(r - l, b - t))
        l, t, r, b = max(0, l - m), max(0, t - m), min(w, r + m), min(h, b + m)
        side = min(r - l, h, w)  # the upper part, as wide as the person: head, hair, shoulders
        for top, bottom in {(t, min(h, t + side)), (t, b)}:
            if (r - l) * (bottom - top) > 0.8 * w * h or min(r - l, bottom - top) < 64:
                continue
            near = _alpha(x[:, top:bottom, l:r])[0].cpu().numpy()
            rim = (a[top:bottom, l:r] > 5) & (a[top:bottom, l:r] < 250)
            inside = a[top:bottom, l:r] >= 250
            keep = np.where(rim, near, a[top:bottom, l:r])
            a[top:bottom, l:r] = np.where(inside, a[top:bottom, l:r], keep)
    al = _refine(x, torch.from_numpy(a.copy()).unsqueeze(0).to(dev))
    rgb = _colors(x, al)
    return Image.fromarray(np.dstack([rgb[0].cpu().numpy(), al[0].cpu().numpy()]), "RGBA")


def cut_pil(im):
    """An RGB picture -> the same picture, see-through (RGBA)."""
    with _run_lock:
        return _picture(im.convert("RGB"))


def loaded() -> bool:
    return _model is not None
