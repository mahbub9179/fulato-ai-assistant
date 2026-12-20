"""Clip fixes for the Video Studio editor, made on this PC with what is already here (numpy, torch, ffmpeg):

* colour match: the grade (exposure, temperature, tint, contrast, saturation) that makes one clip look like another.
  It is solved with the same formulas as the preview (app/src/grade.ts) and the export, and comes back as a normal
  grade, so the user can still change or undo it.
* face retouch: smooth skin and a brighter face, as a new copy of the clip (the original is kept). Skin is found by its
  colour, and smoothed with an edge-preserving (guided) filter so eyes, hair and edges stay sharp.

Run as `python -m assistant.studio_fix retouch <src> <out> <smooth 0-100> <bright 0-100>` for the heavy part (own
process, so the GPU memory is freed when it ends).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from .config import ROOT
from . import studio
from .studio import Problem, NO_WINDOW

KEYS = ("exposure", "temperature", "tint", "contrast", "saturation")
LIM = {"exposure": 1.5, "temperature": 1.0, "tint": 1.0, "contrast": 1.0, "saturation": 1.0}
LUMA = np.array([0.2126, 0.7152, 0.0722])


# ── colour match ─────────────────────────────────────────────────────────────
def _frames(mid: str, a: float, b: float, n: int = 6) -> np.ndarray:
    """A few small frames from the part of the file a clip uses (0..1 RGB, shape N x 72 x 128 x 3)."""
    it = studio.media()[mid]
    src = studio.media_path(mid)
    times = [0.0] if it["kind"] == "image" else list(np.linspace(a + (b - a) * 0.08, b - (b - a) * 0.08, n))
    out = []
    for t in times:
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(src), "-frames:v", "1",
                            "-vf", "scale=128:72", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           capture_output=True, timeout=60, creationflags=NO_WINDOW)
        if len(r.stdout) == 128 * 72 * 3:
            out.append(np.frombuffer(r.stdout, np.uint8).reshape(72, 128, 3))
    if not out:
        raise Problem("Could not read the pictures of the clip.")
    return np.stack(out).astype(np.float32) / 255.0


def primary(x: np.ndarray, adj: dict) -> np.ndarray:
    """grade.ts `primary()` for the five keys colour match uses (same order and numbers)."""
    g = lambda k: float(adj.get(k) or 0)  # noqa: E731
    x = x * 2.0 ** g("exposure")
    T, t = g("temperature"), g("tint")
    x = x + np.array([T * .08 + t * .04, -t * .08, -(T * .08 - t * .04)], np.float32)
    x = (x - .5) * max(0.0, 1 + g("contrast")) + .5
    sl = (x @ LUMA)[..., None]
    return sl + (x - sl) * max(0.0, 1 + g("saturation"))


def _stats(x: np.ndarray) -> np.ndarray:
    y = np.clip(x, 0, 1)
    l = y @ LUMA
    sat = y.max(-1) - y.min(-1)
    return np.array([l.mean(), l.std(), sat.mean(), (y[..., 0] - y[..., 2]).mean(), (y[..., 1] - (y[..., 0] + y[..., 2]) / 2).mean()])


def match(mid: str, a: float, b: float, ref: str, ra: float, rb: float, ref_adjust: dict, uid: str, admin: bool) -> dict:
    """The five grade values that make clip `mid` (a..b) look like clip `ref` (ra..rb, with its own grade)."""
    for m in (mid, ref):
        if not studio.may_use(m, uid, admin) or studio.media().get(m, {}).get("kind") not in ("video", "image"):
            raise Problem("Pick two video or picture clips.")
    want = _stats(primary(_frames(ref, ra, rb), {k: ref_adjust.get(k, 0) for k in KEYS if isinstance(ref_adjust.get(k, 0), (int, float))}))
    x = _frames(mid, a, b)
    p = np.zeros(len(KEYS))
    scale = np.array([0.25, 0.25, 0.25, 0.04, 0.04])  # how much each stat matters (luma, spread, saturation, warm, green)

    def err(q):
        return (_stats(primary(x, dict(zip(KEYS, q)))) - want) / scale
    for _ in range(12):  # Gauss-Newton with a small damping, inside the slider limits
        e = err(p)
        J = np.stack([(err(p + d) - e) / 1e-3 for d in np.eye(len(KEYS)) * 1e-3], 1)
        step = np.linalg.solve(J.T @ J + 0.02 * np.eye(len(KEYS)), J.T @ e)
        p = np.clip(p - step, [-LIM[k] for k in KEYS], [LIM[k] for k in KEYS])
        if np.abs(step).max() < 1e-3:
            break
    return {k: round(float(v), 3) for k, v in zip(KEYS, p)}


# ── face retouch ─────────────────────────────────────────────────────────────
def _box(x, r: int):
    import torch.nn.functional as F
    return F.avg_pool2d(F.pad(x, (r, r, r, r), mode="replicate"), 2 * r + 1, stride=1)


def _retouch(img, smooth: float, bright: float):
    """img: torch tensor 1 x 3 x H x W, 0..1. Smooths and lifts skin; everything else stays as it was."""
    import torch
    H = img.shape[-2]
    r, g, b = img[:, 0:1], img[:, 1:2], img[:, 2:3]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cr = (r - y) * 0.713 + 0.5
    cb = (b - y) * 0.564 + 0.5
    soft = lambda v, lo, hi, w: torch.clamp((v - lo) / w, 0, 1) * torch.clamp((hi - v) / w, 0, 1)  # noqa: E731
    skin = soft(cr, 0.53, 0.70, 0.03) * soft(cb, 0.33, 0.52, 0.03) * torch.clamp((y - 0.12) / 0.1, 0, 1)
    k = max(2, H // 180)
    skin = _box(_box(skin, k), k)  # soft edges, no blocks
    # guided filter (each channel guides itself): flat areas get smooth, edges keep their contrast
    rad, eps = max(3, H // 90), (0.04 + 0.1 * smooth) ** 2
    m = _box(img, rad)
    var = _box(img * img, rad) - m * m
    A = var / (var + eps)
    B = m - A * m
    sm = _box(A, rad) * img + _box(B, rad)
    w = skin * (0.35 + 0.6 * smooth) * (1 if smooth > 0 else 0)
    out = img * (1 - w) + sm * w
    if bright > 0:  # lift the face gently, more in its darker parts, a touch warmer
        lift = skin * bright * 0.16
        out = out + lift * (1 - out) * torch.tensor([1.0, 0.96, 0.9], device=img.device).view(1, 3, 1, 1)
    return torch.clamp(out, 0, 1)


def retouch_file(src: Path, out: Path, smooth: float, bright: float) -> None:
    import torch
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if src.suffix.lower() in studio.IMAGE_EXT:
        from PIL import Image
        im = np.asarray(Image.open(src).convert("RGB"), np.float32) / 255
        t = torch.from_numpy(im).permute(2, 0, 1)[None].to(dev)
        res = (_retouch(t, smooth, bright)[0].permute(1, 2, 0).cpu().numpy() * 255 + 0.5).astype(np.uint8)
        Image.fromarray(res).save(out)
        return
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,avg_frame_rate",
                                      "-of", "json", str(src)], capture_output=True, text=True, creationflags=NO_WINDOW).stdout)["streams"][0]
    w, h = int(info["width"]) // 2 * 2, int(info["height"]) // 2 * 2
    num, den = (info.get("avg_frame_rate") or "30/1").split("/")
    fps = round(float(num) / max(1.0, float(den)), 3) if float(num) else 30.0
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE, creationflags=NO_WINDOW)
    tmp = out.with_name(out.stem + ".part" + out.suffix)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
                            "-i", str(src), "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", str(tmp)], stdin=subprocess.PIPE, creationflags=NO_WINDOW)
    n = w * h * 3
    with torch.no_grad():
        while True:
            buf = dec.stdout.read(n)
            if len(buf) < n:
                break
            t = torch.frombuffer(bytearray(buf), dtype=torch.uint8).to(dev).view(h, w, 3).permute(2, 0, 1)[None].float() / 255
            res = (_retouch(t, smooth, bright) * 255 + 0.5).to(torch.uint8)[0].permute(1, 2, 0).contiguous().cpu().numpy()
            enc.stdin.write(res.tobytes())
    enc.stdin.close()
    dec.wait()
    if enc.wait() or not tmp.exists():
        tmp.unlink(missing_ok=True)
        raise RuntimeError("encoding failed")
    tmp.replace(out)


def retouch(src: Path, out: Path, smooth: int, bright: int) -> None:
    """Runs the retouch in its own process (GPU memory is given back when it ends)."""
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    r = subprocess.run([str(py if py.exists() else sys.executable), "-m", "assistant.studio_fix", "retouch", str(src), str(out), str(smooth), str(bright)],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW, timeout=7200)
    if r.returncode or not out.exists():
        raise Problem("Could not retouch the clip: " + ((r.stderr or "").strip().splitlines() or ["failed"])[-1][:200])


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[1] == "retouch":
        retouch_file(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]) / 100, int(sys.argv[5]) / 100)
