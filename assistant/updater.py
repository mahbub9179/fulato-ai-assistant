"""GitHub Releases auto-updater for FULATO (Windows PC + Android version check).

Checks https://api.github.com/repos/mahbub9179/fulato-ai-assistant/releases/latest
and lets the Windows admin apply updates with SHA-256 verification while preserving
user data (data/, config/, .venv/, models/, logs/).
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import requests

from .config import ROOT

log = logging.getLogger(__name__)

APP_VERSION = "1.2.10"
REPO = "mahbub9179/fulato-ai-assistant"
LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
ALLOWED_HOSTS = {"github.com", "api.github.com", "codeload.github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
PRESERVE_DIRS = {"data", "config", ".venv", "models", "logs", "vendor", "tools"}
UA = {"User-Agent": f"FULATO/{APP_VERSION}"}

_cache_lock = threading.Lock()
_cached: tuple[float, dict] = (0.0, {})
_apply_lock = threading.Lock()
_apply_state = {"running": False, "step": "", "done": False, "error": ""}


def parse_version(tag: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(tag or ""))]
    return tuple(nums[:3]) if nums else (0, 0, 0)


def is_newer(latest: str, current: str = APP_VERSION) -> bool:
    return parse_version(latest) > parse_version(current)


def is_allowed_download_url(url: str) -> bool:
    try:
        u = urlparse(url)
    except Exception:
        return False
    return u.scheme == "https" and (u.hostname or "").lower() in ALLOWED_HOSTS


def parse_sha256sums(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        m = re.match(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if m:
            out[m.group(2).strip()] = m.group(1).lower()
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def check_update(force: bool = False) -> dict:
    global _cached
    now = time.time()
    with _cache_lock:
        if not force and _cached[1] and (now - _cached[0]) < 1800:
            return {**_cached[1], "apply": dict(_apply_state)}

    base = {
        "current_version": APP_VERSION,
        "latest_version": APP_VERSION,
        "update_available": False,
        "release_url": f"https://github.com/{REPO}/releases/latest",
        "notes": "",
        "windows_url": "",
        "android_url": "",
        "checksums_url": "",
        "zip_url": "",
        "error": "",
    }
    try:
        r = requests.get(LATEST_API, headers=UA, timeout=10)
        if r.status_code == 404:
            with _cache_lock:
                _cached = (now, base)
            return {**base, "apply": dict(_apply_state)}
        r.raise_for_status()
        rel = r.json()
        tag = str(rel.get("tag_name") or "").lstrip("vV")
        assets = rel.get("assets") or []
        win_url = next((a["browser_download_url"] for a in assets if a.get("name") == "FULATO.exe"), "")
        apk_url = next((a["browser_download_url"] for a in assets if a.get("name") == "FULATO.apk"), "")
        sums_url = next((a["browser_download_url"] for a in assets if a.get("name") == "SHA256SUMS.txt"), "")
        zip_url = str(rel.get("zipball_url") or f"https://github.com/{REPO}/archive/refs/tags/v{tag}.zip") if tag else ""
        info = {
            **base,
            "latest_version": tag or APP_VERSION,
            "update_available": bool(tag and is_newer(tag, APP_VERSION)),
            "release_url": str(rel.get("html_url") or base["release_url"]),
            "notes": str(rel.get("body") or "")[:600],
            "windows_url": win_url if is_allowed_download_url(win_url) else "",
            "android_url": apk_url if is_allowed_download_url(apk_url) else "",
            "checksums_url": sums_url if is_allowed_download_url(sums_url) else "",
            "zip_url": zip_url if is_allowed_download_url(zip_url) else "",
        }
        with _cache_lock:
            _cached = (now, info)
        return {**info, "apply": dict(_apply_state)}
    except Exception as e:
        log.debug("update check failed: %s", e)
        return {**base, "error": "Could not check GitHub Releases right now.", "apply": dict(_apply_state)}


def _download_verified(url: str, dest: Path, expected_sha256: str = "") -> None:
    if not is_allowed_download_url(url):
        raise ValueError("Blocked download host")
    with requests.get(url, headers=UA, stream=True, timeout=(15, 180), allow_redirects=True) as r:
        if not is_allowed_download_url(r.url):
            raise ValueError("Blocked redirect host")
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=256 * 1024):
                if chunk:
                    f.write(chunk)
    if expected_sha256:
        got = sha256_file(dest)
        if got != expected_sha256.lower():
            dest.unlink(missing_ok=True)
            raise RuntimeError("Downloaded file failed SHA-256 verification")


def _apply_worker(info: dict) -> None:
    global _apply_state
    try:
        _apply_state = {"running": True, "step": "Checking release checksums…", "done": False, "error": ""}
        checksums: dict[str, str] = {}
        if info.get("checksums_url") and is_allowed_download_url(info["checksums_url"]):
            r = requests.get(info["checksums_url"], headers=UA, timeout=15)
            if r.ok:
                checksums = parse_sha256sums(r.text)

        with tempfile.TemporaryDirectory(prefix="fulato-upd-") as td:
            tdir = Path(td)
            if info.get("windows_url"):
                _apply_state["step"] = "Downloading new FULATO.exe…"
                exe_tmp = tdir / "FULATO.exe"
                _download_verified(info["windows_url"], exe_tmp, checksums.get("FULATO.exe", ""))
                rel_dir = ROOT / "release" / "tauri"
                rel_dir.mkdir(parents=True, exist_ok=True)
                target = rel_dir / "FULATO.exe.new"
                shutil.copy2(exe_tmp, target)
                try:
                    os.replace(target, rel_dir / "FULATO.exe")
                except OSError:
                    # Executable is currently running; leave .new staged for next restart
                    pass

            if info.get("zip_url"):
                _apply_state["step"] = "Downloading updated app files…"
                zip_tmp = tdir / "src.zip"
                _download_verified(info["zip_url"], zip_tmp)
                ext = tdir / "ext"
                with zipfile.ZipFile(zip_tmp) as zf:
                    zf.extractall(ext)
                roots = [p for p in ext.iterdir() if p.is_dir()]
                if roots:
                    src_root = roots[0]
                    _apply_state["step"] = "Applying code update (preserving your data)…"
                    for item in src_root.iterdir():
                        if item.name in PRESERVE_DIRS:
                            continue
                        dst = ROOT / item.name
                        if item.is_dir():
                            shutil.copytree(item, dst, dirs_exist_ok=True)
                        else:
                            shutil.copy2(item, dst)

        _apply_state = {"running": False, "step": "Update installed. Restart FULATO to finish.", "done": True, "error": ""}
    except Exception as e:
        log.exception("auto-update failed")
        _apply_state = {"running": False, "step": "", "done": False, "error": f"Update failed: {type(e).__name__}"}


def start_update() -> dict:
    info = check_update(force=True)
    if not info.get("update_available"):
        return info
    with _apply_lock:
        if _apply_state["running"]:
            return {**info, "apply": dict(_apply_state)}
        _apply_state.update({"running": True, "step": "Starting update…", "done": False, "error": ""})
        threading.Thread(target=_apply_worker, args=(info,), daemon=True, name="fulato-updater").start()
    return {**info, "apply": dict(_apply_state)}


def auto_update_if_available() -> None:
    """Silently check GitHub Releases on startup and apply updates in the background when online."""
    try:
        info = check_update(force=False)
        if info.get("update_available"):
            log.info("Auto-updating FULATO from v%s to v%s", APP_VERSION, info.get("latest_version"))
            start_update()
    except Exception as e:
        log.debug("background auto-update skipped: %s", e)
