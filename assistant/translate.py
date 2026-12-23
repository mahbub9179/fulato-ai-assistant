"""Translate workspace backend: per-account language preferences, text translation,
offline OCR (Tesseract + downloadable tessdata packs), downloadable offline
Argos/Opus-MT translation packs with SHA-256 verification, and vision image translation.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys as _sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from . import workspace as wsp
from .config import DATA

log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 12000
MAX_IMAGE_BYTES = 15 * 1024 * 1024
DEFAULT_RECENT = ["en", "bn", "ar", "es", "fr"]
_LANG_CODE_RE = re.compile(r"^[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*$")

TESSDATA_DIR = DATA / "models" / "tessdata"
TRANSLATE_PACKS_DIR = DATA / "models" / "translate"

OCR_PACKS: list[dict] = [
    {"id": "eng", "code": "eng", "name": "English (OCR)", "size_bytes": 4113088, "sha256": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata", "license": "Apache-2.0"},
    {"id": "ben", "code": "ben", "name": "Bengali (OCR)", "size_bytes": 855841, "sha256": "31163084c279aaebd376216f0c3d5c17ad4b5fee8db49dae79c20000b5de5964", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/ben.traineddata", "license": "Apache-2.0"},
    {"id": "ara", "code": "ara", "name": "Arabic (OCR)", "size_bytes": 1432056, "sha256": "e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/ara.traineddata", "license": "Apache-2.0"},
    {"id": "hin", "code": "hin", "name": "Hindi (OCR)", "size_bytes": 1122751, "sha256": "4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/hin.traineddata", "license": "Apache-2.0"},
    {"id": "urd", "code": "urd", "name": "Urdu (OCR)", "size_bytes": 1398718, "sha256": "62e8250ce2a994106e313a82e26a516a39e2cf159d0ce3c5b5008387fd0d555f", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/urd.traineddata", "license": "Apache-2.0"},
    {"id": "spa", "code": "spa", "name": "Spanish (OCR)", "size_bytes": 2294433, "sha256": "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/spa.traineddata", "license": "Apache-2.0"},
    {"id": "fra", "code": "fra", "name": "French (OCR)", "size_bytes": 1130365, "sha256": "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/fra.traineddata", "license": "Apache-2.0"},
    {"id": "deu", "code": "deu", "name": "German (OCR)", "size_bytes": 1525436, "sha256": "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/deu.traineddata", "license": "Apache-2.0"},
    {"id": "chi_sim", "code": "chi_sim", "name": "Chinese Simplified (OCR)", "size_bytes": 2469156, "sha256": "a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/chi_sim.traineddata", "license": "Apache-2.0"},
    {"id": "jpn", "code": "jpn", "name": "Japanese (OCR)", "size_bytes": 2471260, "sha256": "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/jpn.traineddata", "license": "Apache-2.0"},
    {"id": "kor", "code": "kor", "name": "Korean (OCR)", "size_bytes": 1677415, "sha256": "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/kor.traineddata", "license": "Apache-2.0"},
    {"id": "rus", "code": "rus", "name": "Russian (OCR)", "size_bytes": 3861738, "sha256": "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225", "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/rus.traineddata", "license": "Apache-2.0"},
]

TRANSLATE_PACKS: list[dict] = [
    {"id": "en-bn", "from": "en", "to": "bn", "name": "English -> Bengali", "size_bytes": 70958134, "sha256": "2b70f590df0170315323442816391552519b6f0d3aa6c2d1184b562a682465a7", "url": "https://argos-net.com/v1/translate-en_bn-1_9.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "bn-en", "from": "bn", "to": "en", "name": "Bengali -> English", "size_bytes": 70704005, "sha256": "1fdc080e676a930bae436b82bf856077191b1497c086d3d3d15cf63a7ad476fe", "url": "https://argos-net.com/v1/translate-bn_en-1_9.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "en-ar", "from": "en", "to": "ar", "name": "English -> Arabic", "size_bytes": 88502631, "sha256": "e2a6e84337f7ebbb55f9dc61dcba3a861c0d786ae5a46fa198fd8d6473f5c775", "url": "https://argos-net.com/v1/translate-en_ar-1_0.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "ar-en", "from": "ar", "to": "en", "name": "Arabic -> English", "size_bytes": 81869670, "sha256": "bc98cd4e27ca1cebfae9b7086b2ebc635e4dbed45e7cb5f0891cb7d22feacfad", "url": "https://argos-net.com/v1/translate-ar_en-1_0.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "en-hi", "from": "en", "to": "hi", "name": "English -> Hindi", "size_bytes": 106752178, "sha256": "60470a003a9c7339db8c060ed8eafc7cf999ba90dfa5dceebd8d0a4f75f1d3f0", "url": "https://argos-net.com/v1/translate-en_hi-1_1.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "hi-en", "from": "hi", "to": "en", "name": "Hindi -> English", "size_bytes": 102381771, "sha256": "f99eadf297073c0f5a320df5d634ebb73e9ab0b819404edf7bd0a0daf6b1ce43", "url": "https://argos-net.com/v1/translate-hi_en-1_1.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "en-ur", "from": "en", "to": "ur", "name": "English -> Urdu", "size_bytes": 69226461, "sha256": "5ca67bf37de95941e0eb8b6ad07db197023d13290ab5bd61851d3edc31f0a859", "url": "https://argos-net.com/v1/translate-en_ur-1_9.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "ur-en", "from": "ur", "to": "en", "name": "Urdu -> English", "size_bytes": 69679858, "sha256": "0d722bb7c4686a58ad1361202b192294cb939518d6f851741e68b36bb2e56d73", "url": "https://argos-net.com/v1/translate-ur_en-1_9.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "en-es", "from": "en", "to": "es", "name": "English -> Spanish", "size_bytes": 87503191, "sha256": "d698d0ef87ad70d5d184b7fa6965905bf4368f09a2bb9ffb165a79bac96af0c4", "url": "https://argos-net.com/v1/translate-en_es-1_0.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "en-fr", "from": "en", "to": "fr", "name": "English -> French", "size_bytes": 65472327, "sha256": "3a65ed83364f4e7b06e30f9dd823db1934899ed3ce839e63f46dc7b09dc797b4", "url": "https://argos-net.com/v1/translate-en_fr-1_9.argosmodel", "license": "MIT / CC-BY-4.0"},
    {"id": "fr-en", "from": "fr", "to": "en", "name": "French -> English", "size_bytes": 66585033, "sha256": "3b3052fee6bb1e8e8e632a26a723eb2a2c7710dfe73ba61ffd9b83e85d4f14c1", "url": "https://argos-net.com/v1/translate-fr_en-1_9.argosmodel", "license": "MIT / CC-BY-4.0"},
]

_OCR_BY_ID = {p["id"]: p for p in OCR_PACKS}
_TR_BY_ID = {p["id"]: p for p in TRANSLATE_PACKS}

_dl_lock = threading.Lock()
_dl_state: dict[tuple[str, str], dict] = {}
_tr_lock = threading.Lock()
_tr_cache: dict[str, tuple] = {}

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


# ── Downloadable OCR & offline translation packs (with SHA-256 verification) ──────────────────
def _no_window() -> int:
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _find_tesseract() -> str:
    exe = shutil.which("tesseract")
    if exe:
        return exe
    for cand in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if os.path.exists(cand):
            return cand
    return ""


def _ctranslate2():
    """CTranslate2 brings its own small cuDNN loader. When it comes first, the next PyTorch model on the graphics card
    ends the whole program ("Could not load symbol cudnnGetLibConfig"), so PyTorch's own is loaded before it."""
    try:
        import torch  # noqa: F401
    except ImportError:
        pass
    import ctranslate2
    return ctranslate2


def _argos_runtime_ready() -> bool:
    try:
        _ctranslate2()
        __import__("sentencepiece")
        return True
    except Exception:
        return False


def _is_ocr_installed(pack_id: str) -> bool:
    return (TESSDATA_DIR / f"{pack_id}.traineddata").is_file()


def _find_argos_model_files(pack_dir: Path) -> tuple[Path, Path] | None:
    if not pack_dir.is_dir():
        return None
    bins = list(pack_dir.rglob("model.bin"))
    spms = list(pack_dir.rglob("sentencepiece.model"))
    if not bins or not spms:
        return None
    return bins[0].parent, spms[0]


def _is_translate_installed(pack_id: str) -> bool:
    return _find_argos_model_files(TRANSLATE_PACKS_DIR / pack_id) is not None


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    base = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target = (dest_dir / member.filename).resolve()
            if not target.is_relative_to(base):
                raise ValueError("Archive contains an unsafe path.")
        zf.extractall(dest_dir)


def _download_worker(kind: str, spec: dict) -> None:
    pid = spec["id"]
    key = (kind, pid)
    base_dir = TESSDATA_DIR if kind == "ocr" else TRANSLATE_PACKS_DIR
    base_dir.mkdir(parents=True, exist_ok=True)
    part = base_dir / f".{pid}.part"
    try:
        req = urllib.request.Request(spec["url"], headers={"User-Agent": "FULATO/1.2"})
        h = hashlib.sha256()
        done = 0
        total = int(spec["size_bytes"])
        with urllib.request.urlopen(req, timeout=90) as resp, open(part, "wb") as out:
            hdr_len = resp.headers.get("Content-Length")
            if hdr_len and hdr_len.isdigit():
                total = int(hdr_len)
            with _dl_lock:
                _dl_state.setdefault(
                    key,
                    {"downloading": True, "done_bytes": 0, "total_bytes": total, "error": ""},
                ).update({"downloading": True, "total_bytes": total, "done_bytes": 0, "error": ""})
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                done += len(chunk)
                with _dl_lock:
                    _dl_state.setdefault(key, {})["done_bytes"] = done

        digest = h.hexdigest().lower()
        if digest != str(spec["sha256"]).lower():
            raise ValueError(f"SHA-256 verification failed for {pid}.")

        if kind == "ocr":
            part.replace(base_dir / f"{pid}.traineddata")
        else:
            tmp_dir = base_dir / f".{pid}.tmp"
            final_dir = base_dir / pid
            if tmp_dir.exists():
                shutil.rmtree(tmp_dir, ignore_errors=True)
            _safe_extract_zip(part, tmp_dir)
            if _find_argos_model_files(tmp_dir) is None:
                raise ValueError(f"Downloaded translation pack {pid} is missing model files.")
            if final_dir.exists():
                shutil.rmtree(final_dir, ignore_errors=True)
            tmp_dir.replace(final_dir)
            try:
                part.unlink(missing_ok=True)
            except Exception:
                pass
        with _dl_lock:
            _dl_state[key] = {"downloading": False, "done_bytes": total, "total_bytes": total, "error": ""}
    except Exception as e:
        try:
            part.unlink(missing_ok=True)
        except Exception:
            pass
        log.warning("pack download failed (%s/%s): %s", kind, pid, e)
        with _dl_lock:
            _dl_state[key] = {"downloading": False, "done_bytes": 0, "total_bytes": int(spec["size_bytes"]), "error": str(e)}


def list_packs() -> dict:
    """List downloadable OCR and offline translation packs with live install/progress state."""
    exe = _find_tesseract()
    winget_ok = _sys.platform == "win32" and bool(shutil.which("winget"))

    def enrich(kind: str, rows: list[dict], checker) -> list[dict]:
        out = []
        for spec in rows:
            pid = spec["id"]
            with _dl_lock:
                st = dict(_dl_state.get((kind, pid)) or {})
            out.append({
                **spec,
                "installed": checker(pid),
                "downloading": bool(st.get("downloading")),
                "done_bytes": int(st.get("done_bytes") or 0),
                "total_bytes": int(st.get("total_bytes") or spec["size_bytes"]),
                "error": str(st.get("error") or ""),
            })
        return out

    return {
        "ocr_engine": {"installed": bool(exe), "path": exe, "winget": winget_ok},
        "argos_runtime": {"ready": _argos_runtime_ready()},
        "ocr": enrich("ocr", OCR_PACKS, _is_ocr_installed),
        "translate": enrich("translate", TRANSLATE_PACKS, _is_translate_installed),
    }


def start_pack_download(kind: str, pack_id: str) -> dict:
    """Start background download + SHA-256 verification for a verified catalog pack."""
    k = str(kind or "").strip().lower()
    pid = str(pack_id or "").strip()
    if k == "ocr":
        spec = _OCR_BY_ID.get(pid)
    elif k == "translate":
        spec = _TR_BY_ID.get(pid)
    else:
        raise ValueError("Unknown pack category.")
    if not spec:
        raise ValueError(f"Unknown pack: {pid}")
    key = (k, pid)
    with _dl_lock:
        cur = _dl_state.get(key)
        if cur and cur.get("downloading"):
            return list_packs()
        _dl_state[key] = {"downloading": True, "done_bytes": 0, "total_bytes": int(spec["size_bytes"]), "error": ""}
    threading.Thread(target=_download_worker, args=(k, spec), daemon=True).start()
    return list_packs()


def delete_pack(kind: str, pack_id: str) -> dict:
    """Remove a downloaded OCR or offline translation pack."""
    k = str(kind or "").strip().lower()
    pid = str(pack_id or "").strip()
    if k == "ocr":
        if pid not in _OCR_BY_ID:
            raise ValueError(f"Unknown OCR pack: {pid}")
        (TESSDATA_DIR / f"{pid}.traineddata").unlink(missing_ok=True)
    elif k == "translate":
        if pid not in _TR_BY_ID:
            raise ValueError(f"Unknown translation pack: {pid}")
        shutil.rmtree(TRANSLATE_PACKS_DIR / pid, ignore_errors=True)
        with _tr_lock:
            _tr_cache.pop(pid, None)
    else:
        raise ValueError("Unknown pack category.")
    with _dl_lock:
        _dl_state.pop((k, pid), None)
    return list_packs()


def install_tesseract_engine() -> dict:
    """Install Tesseract OCR on Windows via winget if missing."""
    if _find_tesseract():
        return {"ok": True, "installed": True, "message": "Tesseract OCR is already installed."}
    if _sys.platform != "win32" or not shutil.which("winget"):
        raise ValueError("Automatic installation is only available on Windows with winget.")
    r = subprocess.run(
        [
            "winget",
            "install",
            "--id",
            "UB-Mannheim.TesseractOCR",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        capture_output=True,
        text=True,
        timeout=180,
        creationflags=_no_window(),
    )
    exe = _find_tesseract()
    if exe:
        return {"ok": True, "installed": True, "message": "Tesseract OCR installed."}
    detail = (r.stderr or r.stdout or "").strip()[:180]
    raise ValueError(
        "Tesseract OCR installation did not complete automatically. "
        + (f"({detail})" if detail else "Administrator approval may be required.")
    )


# ── Offline OCR via Tesseract ─────────────────────────────────────────────────────────────────
def _local_tessdata_langs() -> list[str]:
    if not TESSDATA_DIR.is_dir():
        return []
    return sorted(p.stem for p in TESSDATA_DIR.glob("*.traineddata") if p.is_file())


def _tesseract_langs(exe: str) -> list[str]:
    langs = set(_local_tessdata_langs())
    try:
        r = subprocess.run(
            [exe, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=_no_window(),
        )
        if r.returncode == 0:
            lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
            langs.update(ln for ln in lines if not ln.lower().startswith("list of available"))
    except Exception:
        pass
    return sorted(langs)


def ocr_capabilities() -> dict:
    """Report whether local Tesseract OCR and its language packs are installed."""
    exe = _find_tesseract()
    if not exe:
        return {"tesseract": False, "tesseract_langs": _local_tessdata_langs()}
    return {"tesseract": True, "tesseract_langs": _tesseract_langs(exe)}


def ocr_image_tesseract(img_bytes: bytes, lang_hint: str = "auto") -> tuple[str, list[str]]:
    """Run local Tesseract OCR via stdin when installed; returns (text, used_packs)."""
    exe = _find_tesseract()
    if not exe:
        return "", []
    local_langs = set(_local_tessdata_langs())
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
        for candidate in ("eng", "ben", "ara", "hin", "urd", "spa", "fra", "deu"):
            if candidate in installed:
                packs.append(candidate)
    if "eng" in installed and "eng" not in packs:
        packs.append("eng")
    if not packs:
        packs = [next(iter(installed))]

    use_local_dir = any(p in local_langs for p in packs)
    cmd = [exe, "stdin", "stdout"]
    if use_local_dir and TESSDATA_DIR.is_dir():
        cmd += ["--tessdata-dir", str(TESSDATA_DIR)]
        # Keep only packs available inside TESSDATA_DIR when --tessdata-dir is set
        packs = [p for p in packs if p in local_langs] or [next(iter(local_langs))]
    cmd += ["-l", "+".join(packs[:4])]

    try:
        r = subprocess.run(
            cmd,
            input=img_bytes,
            capture_output=True,
            timeout=20,
            creationflags=_no_window(),
        )
        if r.returncode != 0:
            return "", packs
        return (r.stdout or b"").decode("utf-8", errors="replace").strip(), packs
    except Exception as e:
        log.warning("tesseract OCR failed: %s", e)
        return "", packs


# ── Offline Argos / Opus-MT translation via CTranslate2 + SentencePiece ──────────────────────
def _detect_script_code(text: str) -> str:
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn"
    if re.search(r"[\u0600-\u06FF]", text):
        return "ar"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    if re.search(r"[A-Za-z]", text):
        return "en"
    return ""


def _load_argos_pair(pack_id: str):
    with _tr_lock:
        if pack_id in _tr_cache:
            return _tr_cache[pack_id]
    files = _find_argos_model_files(TRANSLATE_PACKS_DIR / pack_id)
    if not files:
        return None
    model_dir, spm_file = files
    import sentencepiece as spm

    translator = _ctranslate2().Translator(str(model_dir), device="cpu")
    sp = spm.SentencePieceProcessor(model_file=str(spm_file))
    pair = (translator, sp)
    with _tr_lock:
        _tr_cache[pack_id] = pair
    return pair


def _run_argos_single(pack_id: str, text: str) -> str | None:
    loaded = _load_argos_pair(pack_id)
    if not loaded:
        return None
    translator, sp = loaded
    lines = text.split("\n")
    out_lines: list[str] = []
    for ln in lines:
        if not ln.strip():
            out_lines.append("")
            continue
        # Split long paragraphs cleanly at sentence boundaries to keep decoding fast.
        parts = [p.strip() for p in re.split(r"(?<=[.!?।؟])\s+", ln.strip()) if p.strip()]
        if not parts:
            parts = [ln.strip()]
        tokens_batch = [sp.encode(p, out_type=str) for p in parts]
        results = translator.translate_batch(tokens_batch, beam_size=2, max_decoding_length=512)
        decoded = [sp.decode(r.hypotheses[0]) for r in results]
        out_lines.append(" ".join(decoded).strip())
    return "\n".join(out_lines).strip()


def translate_with_argos(text: str, source: str, target: str) -> tuple[str, str, str] | None:
    """Translate using installed offline Argos packs (direct or 2-hop English pivot).
    Returns (translation, detected_src, pack_label) or None if matching pack is not installed.
    """
    if not _argos_runtime_ready():
        return None
    src = (source or "auto").lower().split("-", 1)[0]
    tgt = (target or "en").lower().split("-", 1)[0]
    if src == "auto":
        src = _detect_script_code(text)
        if not src:
            return None
    if src == tgt:
        return text, src, f"argos:{src}"

    direct = f"{src}-{tgt}"
    if _is_translate_installed(direct):
        out = _run_argos_single(direct, text)
        if out is not None:
            return out, src, f"argos:{direct}"

    # 2-hop English pivot (e.g., bn -> en -> ar)
    hop1, hop2 = f"{src}-en", f"en-{tgt}"
    if src != "en" and tgt != "en" and _is_translate_installed(hop1) and _is_translate_installed(hop2):
        mid = _run_argos_single(hop1, text)
        if mid:
            out = _run_argos_single(hop2, mid)
            if out is not None:
                return out, src, f"argos:{hop1}+{hop2}"
    return None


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
    """Translate text using offline Argos packs, online API providers, or installed local Ollama model."""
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
    if src != "auto" and src.lower() == tgt.lower():
        return {
            "translation": src_text,
            "detected": src,
            "mode": "offline" if not asst.online() else "online",
            "model": "same",
            "ms": int((time.time() - t0) * 1000),
        }

    online = bool(asst.online())
    # Use downloaded Argos translation pack when offline or explicitly chosen
    if (not online or str(model).startswith("argos:")) and (
        argos_res := translate_with_argos(src_text, src, tgt)
    ):
        translated, det_src, pack_label = argos_res
        return {
            "translation": translated,
            "detected": det_src,
            "mode": "offline",
            "model": pack_label,
            "ms": int((time.time() - t0) * 1000),
        }

    main = asst.brain.model if asst.brain else ""
    use, _ = wsp.pick_model(model or "auto", main, images=False, online=online)
    if not use:
        raise ValueError(
            "No AI model or matching offline pack is available. "
            "Add an API key in Settings or download an offline pack."
        )
    mode = "online" if use.startswith("api:") or use.endswith(":cloud") or "-cloud" in use else "offline"

    t_label = (target_name or tgt).strip()
    s_label = "the detected source language" if src == "auto" else (source_name or src).strip()
    sys_prompt = (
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
    msgs = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": prompt}]
    try:
        raw = _run_chat(asst, use, msgs)
    except Exception as e:
        if mode == "offline":
            raise ValueError(
                f"Offline translation to {t_label} could not run on {use}. "
                "Download an offline translation pack or connect online."
            ) from e
        raise

    parsed = _parse_json_reply(raw, "translation")
    translated = str(parsed.get("translation") or "").strip()
    if not translated:
        if mode == "offline":
            raise ValueError(
                f"Offline model {use} could not produce a translation for {t_label}. "
                "Try downloading an offline translation pack or connecting online."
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
            "or Tesseract OCR with language packs installed, or an internet connection."
        ) from e
    if not use:
        raise ValueError("No vision-capable model is available right now.")
    mode = "online" if use.startswith("api:") or use.endswith(":cloud") or "-cloud" in use else "offline"

    sys_prompt = (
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
    msgs = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": prompt, "images": [clean_b64]}]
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
