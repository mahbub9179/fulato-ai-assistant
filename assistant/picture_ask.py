"""Understands "remove the background" (and "make the background white") sent with a picture in the chat, and does it on
this PC: BiRefNet when the user has downloaded it for the Video Studio, else a small free model (U-2-Net small, 4.6 MB).
The words are in picture_ask.json, shared with the phone (app/src/pictureAsk.ts)."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import re
import threading
import unicodedata
from pathlib import Path

from .config import ROOT

log = logging.getLogger("assistant.picture")
_R = json.loads((Path(__file__).parent / "picture_ask.json").read_text(encoding="utf-8"))
_BG, _CUT, _ALONE, _PUT, _NOT = (re.compile(_R[k], re.I) for k in ("background", "remove", "alone", "change", "not"))
_COLORS = [(h, re.compile(w, re.I)) for h, w in _R["colors"].items()]

SMALL = ROOT / "data" / "models" / "u2netp" / "model.onnx"
SMALL_URL = ("https://huggingface.co/BritishWerewolf/U-2-Netp/resolve/"
             "7112208dbac3a3642496c8d54e2f0f9bb3dc1dc8/onnx/model.onnx")
SMALL_SHA, SMALL_SIZE = "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8", 4574861
MAX_SIDE = 4096
_lock = threading.Lock()
BIG_WAIT = 3.0  # seconds the large model may take before the small one answers instead
_sess = None


def background_ask(text: str) -> str | None:
    """None: not about removing the background. "": see-through. "#rrggbb": put this colour behind."""
    t = unicodedata.normalize("NFC", text or "")
    if _NOT.search(t):
        return None
    if not _ALONE.search(t) and not (_BG.search(t) and (_CUT.search(t) or _PUT.search(t))):
        return None
    cut_, bg = _CUT.search(t), _BG.search(t)
    if re.search(r"replac.{0,40}\bwith\b", t, re.I) and not any(w.search(t) for _, w in _COLORS):
        return None
    # "remove the white background" names the old colour; "remove the background, make it white" the new one
    said = t[bg.end():] if cut_ and bg else t
    color = next((h for h, w in _COLORS if w.search(said)), "")
    if not color and not _ALONE.search(t) and not cut_:
        return None  # "change the background to a beach" needs a picture model
    return color


def _small_model():
    """The small model, fetched once and checked."""
    global _sess
    if _sess is None:
        import onnxruntime as ort
        ok = SMALL.is_file() and hashlib.sha256(SMALL.read_bytes()).hexdigest() == SMALL_SHA
        if not ok:
            import requests
            try:
                r = requests.get(SMALL_URL, timeout=60, stream=True)
                r.raise_for_status()
                data = r.raw.read(SMALL_SIZE + 1, decode_content=True)
            except requests.RequestException as e:
                raise ValueError("Connect to the internet once to get the free model (4.4 MB).") from e
            if hashlib.sha256(data).hexdigest() != SMALL_SHA:
                raise ValueError("The downloaded model is damaged, so it was not used. Try again.")
            SMALL.parent.mkdir(parents=True, exist_ok=True)
            tmp = SMALL.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(SMALL)
        _sess = ort.InferenceSession(str(SMALL), providers=["CPUExecutionProvider"])
    return _sess


def _small_alpha(im):
    import numpy as np
    from PIL import Image
    s = _small_model()
    x = np.asarray(im.resize((320, 320), Image.LANCZOS), np.float32)
    x = (x / max(1.0, float(x.max())) - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
    a = s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0].squeeze()
    a = (a - a.min()) / max(1e-6, float(a.max() - a.min()))
    a = np.clip((a - 0.08) / 0.84, 0, 1)
    a = a * a * (3 - 2 * a)
    return Image.fromarray((a * 255).astype("uint8")).resize(im.size, Image.BICUBIC)


def _big(im):
    """The picture cut out by the large model, or None when it is not there or not ready in time. The first use of that
    model takes long (it has to be loaded): the small one answers then, and the large one is ready for the next picture."""
    from . import cutout
    if not (cutout.installed() and cutout._libs_ok()):
        return None
    got: list = []

    def run():
        try:
            got.append(cutout.cut_pil(im))
        except Exception as e:  # e.g. the graphics card is full
            log.warning("large background model: %s", type(e).__name__)
    t = threading.Thread(target=run, daemon=True, name="cutout")
    t.start()
    t.join(BIG_WAIT)
    return got[0] if got else None


def warm() -> None:
    """Load the models once after the start, so the first picture is as quick as the next."""
    from PIL import Image

    from . import cutout
    try:
        if SMALL.is_file():
            _small_model()
        if cutout.installed() and cutout._libs_ok():
            cutout.cut_pil(Image.new("RGB", (512, 512), "gray"))
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        log.info("background removal ready")
    except Exception as e:
        log.warning("background removal could not be prepared: %s", type(e).__name__)


def cut(picture_b64: str, color: str = "") -> str:
    """The picture (base64) without its background, as a PNG data address."""
    from PIL import Image, ImageOps
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(base64.b64decode(picture_b64)))).convert("RGB")
    except Exception as e:
        raise ValueError("That picture can't be opened.") from e
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    out = _big(im)
    if out is None:
        with _lock:
            alpha = _small_alpha(im)
        out = im.convert("RGBA")
        out.putalpha(alpha)
    if out.getchannel("A").resize((32, 32)).getextrema()[1] < 40:
        raise ValueError("No clear person or object was found in this picture.")
    if color:
        bg = Image.new("RGBA", out.size, color)
        out = Image.alpha_composite(bg, out)
    b = io.BytesIO()
    out.save(b, "PNG", compress_level=1)  # level 6 takes seconds for a phone photo
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def said(text: str, color: str) -> str:
    """The short answer, in the language the user wrote in."""
    lang = "bn" if re.search("[\u0980-\u09ff]", text) else "hi" if re.search("[\u0900-\u097f]", text) else "en"
    return _R["colored" if color else "done"][lang]
