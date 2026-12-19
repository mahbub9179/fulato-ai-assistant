"""Video Studio AI tools that run on this PC: split a voice from its music, make a clip sharper and bigger,
and read text aloud (or in a voice copied from a clip). Models download only when asked, from pinned
addresses, and are checked with SHA-256 before they are used. Results are new media items; originals stay."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import types
import urllib.request
from pathlib import Path

from .config import DATA
from . import studio

log = logging.getLogger(__name__)
MODELS = DATA / "models"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
OUT = studio.DERIVED

# name: (folder, file, url, sha256, bytes, licence note)
PACKS = {
    "separate": ("demucs", "htdemucs.th",
                 "https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th",
                 "8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4", 84141911,
                 "Hybrid Transformer Demucs by Meta AI, MIT licence"),
    "upscale": ("realesrgan", "realesr-general-x4v3.pth",
                "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth",
                "8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292", 4885111,
                "Real-ESRGAN general v3 by Xintao Wang et al., BSD-3-Clause licence"),
}
_lock = threading.Lock()
_state = {k: {"downloading": False, "done": 0, "error": ""} for k in PACKS}
_models: dict = {}
_gpu = threading.Lock()


def _file(k: str) -> Path:
    folder, name, *_ = PACKS[k]
    return MODELS / folder / name


def _sha(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def status() -> dict:
    out = {}
    for k, (_, _, _, _, size, note) in PACKS.items():
        out[k] = {**_state[k], "installed": _file(k).exists(), "size": size, "about": note}
    out["speak"] = {"installed": True, "about": "Kokoro and the on-device Bangla voice (already on this PC)"}
    return out


def _download(k: str) -> None:
    _, _, url, sha, size, _ = PACKS[k]
    dest = _file(k)
    part = dest.with_suffix(".part")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not (part.exists() and part.stat().st_size == size):
            with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
                    _state[k]["done"] += len(b)
        if _sha(part) != sha:
            part.unlink(missing_ok=True)
            raise RuntimeError("The download did not match its checksum, so it was thrown away.")
        os.replace(part, dest)
        (dest.parent / "LICENCE.txt").write_text(PACKS[k][5] + "\nSource: " + url + "\n", encoding="utf-8")
    except Exception as e:  # noqa: BLE001 - shown in the app
        _state[k]["error"] = str(e)[:200]
    finally:
        _state[k]["downloading"] = False


def install(k: str) -> dict:
    if k not in PACKS:
        raise studio.Problem("Unknown tool.")
    with _lock:
        if not _state[k]["downloading"] and not _file(k).exists():
            _state[k].update(downloading=True, done=0, error="")
            threading.Thread(target=_download, args=(k,), daemon=True).start()
    return status()


def _checked(k: str) -> Path:
    p = _file(k)
    if not p.exists():
        raise studio.Problem("Download this AI tool first.")
    if _sha(p) != PACKS[k][3]:
        raise studio.Problem("The model file was changed; remove it and download it again.")
    return p


def _media(mid: str, uid: str, admin: bool) -> dict:
    if not studio.may_use(mid, uid, admin):
        raise studio.Problem("Media not found.")
    it = studio.media().get(mid)
    if not it:
        raise studio.Problem("Media not found.")
    return it


def _run(cmd: list, what: str) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    if r.returncode:
        raise studio.Problem(f"Could not {what}: " + (r.stderr.strip()[-200:] or "ffmpeg failed"))


# ── voice and music apart (Demucs) ───────────────────────────────────────────
def _dora_stub() -> None:
    """demucs imports one helper from its training kit (dora); it is never called when separating."""
    if "dora.log" not in sys.modules:
        dora, dlog = types.ModuleType("dora"), types.ModuleType("dora.log")
        dlog.fatal = lambda *a, **k: (_ for _ in ()).throw(RuntimeError(" ".join(map(str, a))))
        dora.log = dlog
        sys.modules.update({"dora": dora, "dora.log": dlog})


def _demucs():
    if "separate" not in _models:
        import torch
        _dora_stub()
        from demucs.states import load_model
        pkg = torch.load(_checked("separate"), map_location="cpu", weights_only=False)  # checksum checked above
        m = load_model(pkg).eval()
        _models["separate"] = m.to("cuda" if torch.cuda.is_available() else "cpu")
    return _models["separate"]


def separate(mid: str, uid: str, admin: bool) -> dict:
    """Two new sound items: the voice alone and the music alone."""
    it = _media(mid, uid, admin)
    if it["kind"] == "image" or (it["kind"] == "video" and not it.get("has_audio")):
        raise studio.Problem("This clip has no sound.")
    if float(it.get("duration") or 0) > 1200:
        raise studio.Problem("Use a clip shorter than 20 minutes.")
    src, stem = Path(it["path"]), Path(it["name"]).stem[:60]
    folder = OUT / mid
    folder.mkdir(parents=True, exist_ok=True)
    outs = {"vocals": folder / f"{stem} voice only.m4a", "music": folder / f"{stem} music only.m4a"}
    if not all(p.exists() for p in outs.values()):
        import numpy as np
        import soundfile as sf
        import torch
        _dora_stub()
        from demucs.apply import apply_model
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "2", "-ar", "44100", "-f", "f32le", "-"],
                           capture_output=True, creationflags=NO_WINDOW)
        if r.returncode or not r.stdout:
            raise studio.Problem("Could not read the sound of this clip.")
        wav = torch.from_numpy(np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).T.copy())
        with _gpu:
            m = _demucs()
            ref = wav.mean(0)
            mean, std = ref.mean(), ref.std() + 1e-8
            with torch.no_grad():
                src_ = apply_model(m, ((wav - mean) / std)[None], device=next(m.parameters()).device,
                                   split=True, overlap=0.25, progress=False)[0]
            src_ = (src_ * std + mean).cpu()
        vi = m.sources.index("vocals")
        parts = {"vocals": src_[vi], "music": src_.sum(0) - src_[vi]}
        for k, p in outs.items():
            tmp = folder / f"sep-{k}.wav"
            sf.write(str(tmp), parts[k].numpy().T, 44100, subtype="FLOAT")
            try:
                _run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-c:a", "aac", "-b:a", "192k", str(p)], "save the sound")
            finally:
                tmp.unlink(missing_ok=True)
    return {k: studio.add_media(p, uid) for k, p in outs.items()}


# ── sharper and bigger (Real-ESRGAN general v3, compact network) ─────────────
def _esrgan():
    if "upscale" not in _models:
        import torch
        from torch import nn

        class Compact(nn.Module):
            """3x3 convolutions with PReLU, then pixel shuffle; adds the input scaled up (nearest)."""
            def __init__(self, n=32, ch=64, scale=4):
                super().__init__()
                layers = [nn.Conv2d(3, ch, 3, 1, 1), nn.PReLU(ch)]
                for _ in range(n):
                    layers += [nn.Conv2d(ch, ch, 3, 1, 1), nn.PReLU(ch)]
                layers += [nn.Conv2d(ch, 3 * scale * scale, 3, 1, 1)]
                self.body, self.up, self.scale = nn.Sequential(*layers), nn.PixelShuffle(scale), scale

            def forward(self, x):
                return self.up(self.body(x)) + nn.functional.interpolate(x, scale_factor=self.scale, mode="nearest")

        sd = torch.load(_checked("upscale"), map_location="cpu", weights_only=True)
        m = Compact()
        m.load_state_dict(sd.get("params", sd))
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        m = m.to(dev).eval()
        _models["upscale"] = m.half() if dev == "cuda" else m
    return _models["upscale"]


def _sharpen(frames, tw: int, th: int):
    """uint8 N,H,W,3 -> uint8 N,th,tw,3: four times bigger by the model, then down to the target size."""
    import torch
    import torch.nn.functional as F
    m = _esrgan()
    p = next(m.parameters())
    x = frames.to(p.device).permute(0, 3, 1, 2).to(p.dtype) / 255.0
    with torch.no_grad():
        y = m(x).float().clamp(0, 1)
        y = F.interpolate(y, size=(th, tw), mode="bicubic", antialias=True, align_corners=False)
    return (y * 255).round().clamp(0, 255).to(torch.uint8).permute(0, 2, 3, 1).contiguous().cpu()


def upscale(mid: str, uid: str, admin: bool) -> dict:
    """A copy twice as big (longest side at most 3840) with sharper detail and less blur and noise."""
    import numpy as np
    import torch
    it = _media(mid, uid, admin)
    if it["kind"] not in ("video", "image"):
        raise studio.Problem("Pick a video or picture clip.")
    src, stem = Path(it["path"]), Path(it["name"]).stem[:60]
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                        "-of", "csv=p=0", str(src)], capture_output=True, text=True, creationflags=NO_WINDOW)
    try:
        w, h, fr = r.stdout.strip().split("\n")[0].split(",")[:3]
        w, h = int(w), int(h)
    except ValueError:
        raise studio.Problem("Could not read this clip.")
    if max(w, h) > 1920:
        raise studio.Problem("This clip is already 4K-size; upscale works on clips up to 1920 pixels wide.")
    tw, th = (w * 2) // 2 * 2, (h * 2) // 2 * 2
    folder = OUT / mid
    folder.mkdir(parents=True, exist_ok=True)
    if it["kind"] == "image":
        out = folder / f"{stem} upscaled.png"
        if not out.exists():
            from PIL import Image
            im = np.asarray(Image.open(src).convert("RGB"))
            with _gpu:
                y = _sharpen(torch.from_numpy(im.copy())[None], tw, th)[0].numpy()
            Image.fromarray(y).save(out)
        return studio.add_media(out, uid)
    if float(it.get("duration") or 0) > 600:
        raise studio.Problem("Use a clip shorter than 10 minutes.")
    out = folder / f"{stem} upscaled.mp4"
    if not out.exists():
        tmp = folder / "upscale.part.mp4"
        dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                               stdout=subprocess.PIPE, creationflags=NO_WINDOW)
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{tw}x{th}", "-r", fr,
                                "-i", "-", "-i", str(src), "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "veryfast",
                                "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", str(tmp)],
                               stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        n = w * h * 3
        try:
            with _gpu:
                while True:
                    b = dec.stdout.read(n)
                    if len(b) < n:
                        break
                    f = torch.frombuffer(bytearray(b), dtype=torch.uint8).view(1, h, w, 3)
                    enc.stdin.write(_sharpen(f, tw, th).numpy().tobytes())
            enc.stdin.close()
            err = enc.stderr.read().decode("utf-8", "ignore")
            if enc.wait() or not tmp.exists():
                raise studio.Problem("Could not save the upscaled video: " + err[-200:])
            os.replace(tmp, out)
        finally:
            dec.kill()
            enc.kill()
            tmp.unlink(missing_ok=True)
    return studio.add_media(out, uid)


# ── text to speech, and a voice copied from a clip ───────────────────────────
VOICES = {  # id: (name, Kokoro voice, Kokoro language) ; "bn" and "clone" use the on-device Bangla model
    "auto": ("Match the text's language", "", ""),
    "af_heart": ("Heart (US, female)", "af_heart", "en-us"), "af_bella": ("Bella (US, female)", "af_bella", "en-us"),
    "af_nicole": ("Nicole (US, soft)", "af_nicole", "en-us"), "am_michael": ("Michael (US, male)", "am_michael", "en-us"),
    "am_adam": ("Adam (US, male)", "am_adam", "en-us"), "am_fenrir": ("Fenrir (US, deep)", "am_fenrir", "en-us"),
    "bf_emma": ("Emma (UK, female)", "bf_emma", "en-gb"), "bf_isabella": ("Isabella (UK, female)", "bf_isabella", "en-gb"),
    "bm_george": ("George (UK, male)", "bm_george", "en-gb"), "bm_lewis": ("Lewis (UK, male)", "bm_lewis", "en-gb"),
    "bn": ("Bangla voice", "", ""), "clone": ("Copy a voice from a clip", "", ""),
}
_speaker = None


def _speak_engine():
    global _speaker
    if _speaker is None:
        from . import config
        from .voice_out import Speaker
        _speaker = Speaker(config.load())
    return _speaker


def speak(text: str, voice: str, ref: str, speed: float, uid: str, admin: bool) -> dict:
    import hashlib
    import numpy as np
    import soundfile as sf
    text = " ".join(str(text or "").split())[:2000]
    if not text:
        raise studio.Problem("Type what to say.")
    voice = voice if voice in VOICES else "auto"
    speed = max(0.6, min(1.6, float(speed or 1)))
    sp = _speak_engine()
    key = hashlib.sha1(f"{voice}|{ref}|{speed}|{text}".encode()).hexdigest()[:12]
    folder = OUT / "speech"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"Voice {text[:28].strip()} {key}.m4a".replace("/", " ").replace("\\", " ").replace(":", " ")
    if not out.exists():
        if voice in ("bn", "clone"):
            sp.bn_ready.wait(240)
            if sp.bn is None:
                raise studio.Problem("The on-device voice model is not ready: " + (sp.bn_error or "still loading"))
            prompt = None
            if voice == "clone":
                it = _media(ref, uid, admin)
                if it["kind"] == "image":
                    raise studio.Problem("Pick a clip where the person talks.")
                prompt = folder / f"ref-{key}.wav"  # 12 seconds of the voice is enough
                _run(["ffmpeg", "-v", "error", "-y", "-i", it["path"], "-vn", "-t", "12", "-ac", "1", "-ar", "24000", str(prompt)], "read that voice")
            from .voice_out import sentences
            import torch
            chunks = []
            try:
                with sp._gpu:
                    for s in sentences(text) or [text]:
                        torch.manual_seed(1234)
                        w = sp.bn.generate(s, audio_prompt_path=str(prompt) if prompt else None, exaggeration=0.5, cfg_weight=0.5, temperature=0.8)
                        chunks += [w.squeeze(0).cpu().numpy().astype(np.float32), np.zeros(int(sp.bn.sr * 0.18), np.float32)]
            finally:
                if prompt:
                    prompt.unlink(missing_ok=True)
            wav, sr = np.concatenate(chunks), sp.bn.sr
        elif voice == "auto":
            wav, sr = sp._synth_raw(text)
        else:
            _, kv, lang = VOICES[voice]
            wav, sr = sp._load_kokoro().create(text, voice=kv, speed=speed, lang=lang)
        wav = sp._master(np.asarray(wav, dtype=np.float32))
        tmp = folder / f"tts-{key}.wav"
        sf.write(str(tmp), wav, sr)
        try:
            atempo = [] if voice not in ("bn", "clone", "auto") or abs(speed - 1) < 0.01 else ["-af", f"atempo={speed}"]
            _run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), *atempo, "-c:a", "aac", "-b:a", "160k", str(out)], "save the voice")
        finally:
            tmp.unlink(missing_ok=True)
    return studio.add_media(out, uid)
