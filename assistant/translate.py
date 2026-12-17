"""Translate workspace backend: per-account language preferences, text translation,
offline OCR (when Tesseract is present), and vision/local-model image translation.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import workspace as wsp

log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 12000
MAX_IMAGE_BYTES = 15 * 1024 * 1024
DEFAULT_RECENT = ["en", "bn", "ar", "es", "fr"]
_LANG_CODE_RE = re.compile(r"^[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*$")

_TESS_MAP = {
    "en": "eng",
    "bn": "ben",
    "ar": "ara",
    "hi": "hin",
    "ur": "urd",
    "es": "spa",
    "fr": "fra",
    "de": "deu",
    "zh": "chi_sim",
    "zh-cn": "chi_sim",
    "zh-tw": "chi_tra",
    "ja": "jpn",
    "ko": "kor",
    "ru": "rus",
    "pt": "por",
    "it": "ita",
    "tr": "tur",
    "id": "ind",
    "ms": "msa",
    "vi": "vie",
    "th": "tha",
    "fa": "fas",
    "he": "heb",
    "pl": "pol",
    "nl": "nld",
    "sv": "swe",
    "el": "ell",
    "cs": "ces",
    "ro": "ron",
    "hu": "hun",
    "uk": "ukr",
    "ta": "tam",
    "te": "tel",
    "mr": "mar",
    "gu": "guj",
    "kn": "kan",
    "ml": "mal",
    "pa": "pan",
    "ne": "nep",
    "si": "sin",
    "my": "mya",
    "km": "khm",
    "lo": "lao",
}


def _prefs_path(uid: str) -> Path:
    return wsp._home(uid) / "translate_prefs.json"


def _valid_code(code: object, allow_auto: bool = False) -> str:
    s = str(code or "").strip()
    if allow_auto and s.lower() == "auto":
        return "auto"
    if not s or len(s) > 20 or not _LANG_CODE_RE.fullmatch(s):
        return ""
    # Normalize casing cleanly (e.g. zh-CN -> zh-CN, EN -> en)
    parts = s.split("-")
    parts[0] = parts[0].lower()
    if len(parts) > 1 and len(parts[-1]) == 2:
        parts[-1] = parts[-1].upper()
    return "-".join(parts)


def get_prefs(uid: str) -> dict:
    """Load per-account saved source, target, and recent language codes."""
    p = _prefs_path(uid)
    default = {"source": "auto", "target": "en", "recent": list(DEFAULT_RECENT)}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return default
        src = _valid_code(raw.get("source"), allow_auto=True) or "auto"
        tgt = _valid_code(raw.get("target"), allow_auto=False) or "en"
        rec_raw = raw.get("recent") if isinstance(raw.get("recent"), list) else DEFAULT_RECENT
        recent: list[str] = []
        for item in rec_raw:
            c = _valid_code(item, allow_auto=False)
            if c and c not in recent:
                recent.append(c)
            if len(recent) >= 8:
                break
        if not recent:
            recent = list(DEFAULT_RECENT)
        return {"source": src, "target": tgt, "recent": recent}
    except Exception:
        return default


def save_prefs(uid: str, body: dict) -> dict:
    """Validate and atomically persist per-account language preferences."""
    if not isinstance(body, dict):
        raise ValueError("Invalid language preferences payload.")
    cur = get_prefs(uid)
    src = cur["source"]
    if "source" in body:
        src = _valid_code(body.get("source"), allow_auto=True)
        if not src:
            raise ValueError("Invalid source language code.")
    tgt = cur["target"]
    if "target" in body:
        tgt = _valid_code(body.get("target"), allow_auto=False)
        if not tgt:
            raise ValueError("Invalid target language code.")
    recent: list[str] = []
    rec_in = body.get("recent") if isinstance(body.get("recent"), list) else cur["recent"]
    for c in [tgt, *([src] if src != "auto" else []), *rec_in]:
        vc = _valid_code(c, allow_auto=False)
        if vc and vc not in recent:
            recent.append(vc)
        if len(recent) >= 8:
            break
    data = {"source": src, "target": tgt, "recent": recent or list(DEFAULT_RECENT)}
    p = _prefs_path(uid)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return data


def _tesseract_langs(exe: str) -> list[str]:
    try:
        r = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=5)
        if r.returncode != 0:
            return []
        lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
        return [ln for ln in lines if not ln.lower().startswith("list of available")]
    except Exception:
        return []


def ocr_capabilities() -> dict:
    """Report whether local Tesseract OCR and its language packs are installed."""
    exe = shutil.which("tesseract")
    if not exe:
        return {"tesseract": False, "tesseract_langs": []}
    return {"tesseract": True, "tesseract_langs": _tesseract_langs(exe)}


def ocr_image_tesseract(img_bytes: bytes, lang_hint: str = "auto") -> tuple[str, list[str]]:
    """Run local Tesseract OCR via stdin when installed; returns (text, used_packs)."""
    exe = shutil.which("tesseract")
    if not exe:
        return "", []
    installed = set(_tesseract_langs(exe))
    if not installed:
        return "", []
    packs: list[str] = []
    hint = (lang_hint or "auto").strip().lower()
    if hint != "auto":
        mapped = _TESS_MAP.get(hint) or _TESS_MAP.get(hint.split("-", 1)[0], "")
        if mapped and mapped in installed:
            packs.append(mapped)
    else:
        for candidate in ("eng", "ben", "ara", "hin", "spa", "fra", "deu"):
            if candidate in installed:
                packs.append(candidate)
    if "eng" in installed and "eng" not in packs:
        packs.append("eng")
    if not packs:
        packs = [next(iter(installed))]
    try:
        r = subprocess.run(
            [exe, "stdin", "stdout", "-l", "+".join(packs[:4])],
            input=img_bytes,
            capture_output=True,
            timeout=20,
        )
        if r.returncode != 0:
            return "", packs
        return (r.stdout or b"").decode("utf-8", errors="replace").strip(), packs
    except Exception as e:
        log.warning("tesseract OCR failed: %s", e)
        return "", packs


def _parse_json_reply(raw: str, fallback_key: str = "translation") -> dict:
    cleaned = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S).strip()
    fence = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", cleaned, flags=re.I)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        m = re.search(r"\{[\s\S]*\}", cleaned)
        if m:
            try:
                parsed = json.loads(m.group(0))
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    return {fallback_key: cleaned}


def _run_chat(asst, model: str, msgs: list[dict]) -> str:
    if model.startswith("api:"):
        from . import providers
        return providers.chat(model, msgs, [], temperature=0.1).message.content or ""
    if not asst.brain or not asst.brain.client:
        raise ValueError("Local model runtime is not active on this PC. Add an API key or install Ollama.")
    with asst._lock:
        r = asst.brain.client.chat(
            model=model,
            messages=msgs,
            think=False,
            keep_alive="30m",
            options={"temperature": 0.1, "num_ctx": 8192},
        )
        return r.message.content or ""


def translate_text(
    asst,
    text: str,
    source: str,
    target: str,
    source_name: str = "",
    target_name: str = "",
    model: str = "auto",
) -> dict:
    """Translate text using online API provider or installed local model."""
    src_text = str(text or "").strip()
    if not src_text:
        raise ValueError("Enter text to translate.")
    if len(src_text) > MAX_TEXT_CHARS:
        raise ValueError(f"Text is too long (maximum {MAX_TEXT_CHARS} characters per request).")
    src = _valid_code(source, allow_auto=True) or "auto"
    tgt = _valid_code(target, allow_auto=False)
    if not tgt:
        raise ValueError("Select a valid target language.")

    t0 = time.time()
    online = bool(asst.online())
    main = asst.brain.model if asst.brain else ""
    use, _ = wsp.pick_model(model or "auto", main, images=False, online=online)
    if not use:
        raise ValueError("No AI model is available right now. Add an API key in Settings or install a local model.")
    mode = "online" if use.startswith("api:") or use.endswith(":cloud") or "-cloud" in use else "offline"

    if src != "auto" and src.lower() == tgt.lower():
        return {
            "translation": src_text,
            "detected": src,
            "mode": mode,
            "model": use,
            "ms": int((time.time() - t0) * 1000),
        }

    t_label = (target_name or tgt).strip()
    s_label = "the detected source language" if src == "auto" else (source_name or src).strip()
    sys = (
        "You are a precise translator. Translate the user's text faithfully while preserving "
        "meaning, tone, line breaks, and formatting. Never add commentary, explanations, or extra prose. "
        'Reply ONLY with a valid JSON object of the exact form: '
        '{"translation":"<translated text>","detected":"<ISO 639-1 source code>"}'
    )
    prompt = (
        f"Source language: {s_label} ({src})\n"
        f"Target language: {t_label} ({tgt})\n\n"
        f"TEXT TO TRANSLATE:\n{src_text}"
    )
    msgs = [{"role": "system", "content": sys}, {"role": "user", "content": prompt}]
    try:
        raw = _run_chat(asst, use, msgs)
    except Exception as e:
        if mode == "offline":
            raise ValueError(
                f"Offline translation to {t_label} could not run on {use}. "
                "Connect online or choose another local model."
            ) from e
        raise

    parsed = _parse_json_reply(raw, "translation")
    translated = str(parsed.get("translation") or "").strip()
    if not translated:
        if mode == "offline":
            raise ValueError(
                f"Offline model {use} could not produce a translation for {t_label}. "
                "Try an online provider or another local model."
            )
        raise ValueError("The AI model returned an empty translation. Please try again.")
    detected = _valid_code(parsed.get("detected"), allow_auto=False) if parsed.get("detected") else ""
    if not detected and src != "auto":
        detected = src
    return {
        "translation": translated,
        "detected": detected,
        "mode": mode,
        "model": use,
        "ms": int((time.time() - t0) * 1000),
    }


def _prepare_image_b64(img_b64: str) -> tuple[str, bytes]:
    raw_b64 = str(img_b64 or "").strip()
    if not raw_b64:
        raise ValueError("No image was provided.")
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        raw_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception:
        try:
            raw_bytes = base64.b64decode(raw_b64)
        except Exception as e:
            raise ValueError("Invalid image data.") from e
    if not raw_bytes or len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image is empty or exceeds the 15 MB limit.")
    from PIL import Image
    with Image.open(io.BytesIO(raw_bytes)) as im:
        im = im.convert("RGB")
        if max(im.size) > 1600:
            im.thumbnail((1600, 1600))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        out_bytes = buf.getvalue()
    return base64.b64encode(out_bytes).decode("ascii"), out_bytes


def translate_image(
    asst,
    img_b64: str,
    source: str,
    target: str,
    source_name: str = "",
    target_name: str = "",
    model: str = "auto",
) -> dict:
    """Extract text from an image and translate it (Tesseract OCR offline if available, or vision model)."""
    t0 = time.time()
    src = _valid_code(source, allow_auto=True) or "auto"
    tgt = _valid_code(target, allow_auto=False)
    if not tgt:
        raise ValueError("Select a valid target language.")
    clean_b64, img_bytes = _prepare_image_b64(img_b64)

    online = bool(asst.online())
    main = asst.brain.model if asst.brain else ""
    t_label = (target_name or tgt).strip()
    s_label = "the detected language" if src == "auto" else (source_name or src).strip()

    # Offline PC OCR path when offline (or explicit non-vision request) and Tesseract is installed.
    prefer_ocr = not online or (bool(model) and model != "auto" and not model.startswith("api:") and "vision" not in wsp.caps(model))
    if prefer_ocr:
        ocr_text, packs = ocr_image_tesseract(img_bytes, src)
        if ocr_text:
            res = translate_text(asst, ocr_text, src, tgt, source_name, target_name, model)
            return {
                "original": ocr_text,
                "translation": res["translation"],
                "detected": res["detected"],
                "mode": res["mode"],
                "model": res["model"],
                "ocr_engine": f"tesseract ({'+'.join(packs)})",
                "ms": int((time.time() - t0) * 1000),
            }

    try:
        use, _ = wsp.pick_model(model or "auto", main, images=True, online=online)
    except ValueError as e:
        raise ValueError(
            "Offline image translation requires a local vision model (for example qwen3.5:9b or gemma4:12b) "
            "or Tesseract OCR installed on this PC, or an internet connection."
        ) from e
    if not use:
        raise ValueError("No vision-capable model is available right now.")
    mode = "online" if use.startswith("api:") or use.endswith(":cloud") or "-cloud" in use else "offline"

    sys = (
        "You are an exact OCR and translation assistant. Carefully read all visible text in the image, "
        "copy the original text faithfully without inventing unseen words, and translate it accurately. "
        'Reply ONLY with a valid JSON object: '
        '{"original":"<extracted text or empty string>","translation":"<translated text or empty string>","detected":"<ISO 639-1 code>"}'
    )
    prompt = (
        f"Source language hint: {s_label} ({src})\n"
        f"Target language: {t_label} ({tgt})\n"
        "Extract the text from the picture and translate it."
    )
    msgs = [{"role": "system", "content": sys}, {"role": "user", "content": prompt, "images": [clean_b64]}]
    raw = _run_chat(asst, use, msgs)
    parsed = _parse_json_reply(raw, "translation")
    original = str(parsed.get("original") or "").strip()
    translated = str(parsed.get("translation") or "").strip()
    detected = _valid_code(parsed.get("detected"), allow_auto=False) if parsed.get("detected") else ""
    if not detected and src != "auto":
        detected = src
    if not original and not translated:
        raise ValueError("No readable text was found in this image.")
    return {
        "original": original,
        "translation": translated or original,
        "detected": detected,
        "mode": mode,
        "model": use,
        "ocr_engine": "vision",
        "ms": int((time.time() - t0) * 1000),
    }
