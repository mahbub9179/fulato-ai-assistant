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

APP_VERSION = "1.6.0"
REPO = "mahbub9179/fulato-ai-assistant"
LATEST_WEB = f"https://github.com/{REPO}/releases/latest"
LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
ALLOWED_HOSTS = {"github.com", "api.github.com", "codeload.github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
PRESERVE_DIRS = {".git", "data", "config", ".venv", "models", "logs", "vendor", "tools"}
UA = {"User-Agent": f"FULATO/{APP_VERSION}"}

_cache_lock = threading.Lock()
_cached: tuple[float, dict] = (0.0, {})
_apply_lock = threading.Lock()
_apply_state = {"running": False, "step": "", "done": False, "error": ""}
_on_installed_cb = None


def set_on_installed_callback(cb) -> None:
    global _on_installed_cb
    _on_installed_cb = cb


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


def _build_release_info(base: dict, tag: str, release_url: str = "", notes: str = "",
                        win_url: str = "", apk_url: str = "", web_url: str = "",
                        sums_url: str = "", zip_url: str = "") -> dict:
    clean_tag = str(tag or "").lstrip("vV").strip()
    dl_base = f"https://github.com/{REPO}/releases/download/v{clean_tag}" if clean_tag else ""
    win = win_url or (f"{dl_base}/FULATO.exe" if dl_base else "")
    apk = apk_url or (f"{dl_base}/FULATO.apk" if dl_base else "")
    web = web_url or (f"{dl_base}/web-bundle.zip" if dl_base else "")
    sums = sums_url or (f"{dl_base}/SHA256SUMS.txt" if dl_base else "")
    zurl = zip_url or (f"https://github.com/{REPO}/archive/refs/tags/v{clean_tag}.zip" if clean_tag else "")
    return {
        **base,
        "latest_version": clean_tag or APP_VERSION,
        "update_available": bool(clean_tag and is_newer(clean_tag, APP_VERSION)),
        "release_url": release_url or (f"https://github.com/{REPO}/releases/tag/v{clean_tag}" if clean_tag else base["release_url"]),
        "notes": notes[:600],
        "windows_url": win if is_allowed_download_url(win) else "",
        "android_url": apk if is_allowed_download_url(apk) else "",
        "web_bundle_url": web if is_allowed_download_url(web) else "",
        "checksums_url": sums if is_allowed_download_url(sums) else "",
        "zip_url": zurl if is_allowed_download_url(zurl) else "",
    }


def _check_via_redirect(base: dict) -> dict | None:
    """Rate-limit-free latest tag lookup via GitHub's /releases/latest 302 redirect."""
    r = requests.head(LATEST_WEB, headers=UA, timeout=10, allow_redirects=False)
    loc = str(r.headers.get("Location") or "")
    m = re.search(r"/releases/tag/v?([0-9]+(?:\.[0-9]+)*)", loc)
    if not m:
        return None
    tag = m.group(1)
    return _build_release_info(base, tag, release_url=loc if is_allowed_download_url(loc) else "")


def check_update(force: bool = False) -> dict:
    global _cached
    now = time.time()
    with _cache_lock:
        if not force and _cached[1] and (now - _cached[0]) < 900:
            return {**_cached[1], "apply": dict(_apply_state)}

    base = {
        "current_version": APP_VERSION,
        "latest_version": APP_VERSION,
        "update_available": False,
        "release_url": f"https://github.com/{REPO}/releases/latest",
        "notes": "",
        "windows_url": "",
        "android_url": "",
        "web_bundle_url": "",
        "checksums_url": "",
        "zip_url": "",
        "error": "",
    }
    try:
        # Try GitHub API first if available (gives release notes & exact asset list),
        # then seamlessly fall back to rate-limit-free /releases/latest redirect on 403/rate-limit.
        r = requests.get(LATEST_API, headers=UA, timeout=10)
        if r.status_code == 200:
            rel = r.json()
            tag = str(rel.get("tag_name") or "").lstrip("vV")
            assets = rel.get("assets") or []
            win_url = next((a["browser_download_url"] for a in assets if a.get("name") == "FULATO.exe"), "")
            apk_url = next((a["browser_download_url"] for a in assets if a.get("name") == "FULATO.apk"), "")
            web_url = next((a["browser_download_url"] for a in assets if a.get("name") == "web-bundle.zip"), "")
            sums_url = next((a["browser_download_url"] for a in assets if a.get("name") == "SHA256SUMS.txt"), "")
            zip_url = str(rel.get("zipball_url") or "")
            info = _build_release_info(
                base, tag,
                release_url=str(rel.get("html_url") or ""),
                notes=str(rel.get("body") or ""),
                win_url=win_url, apk_url=apk_url, web_url=web_url, sums_url=sums_url, zip_url=zip_url,
            )
            with _cache_lock:
                _cached = (now, info)
            return {**info, "apply": dict(_apply_state)}
        if r.status_code == 404:
            with _cache_lock:
                _cached = (now, base)
            return {**base, "apply": dict(_apply_state)}
    except Exception as e:
        log.debug("GitHub API update check failed, trying redirect: %s", e)

    try:
        info = _check_via_redirect(base)
        if info:
            with _cache_lock:
                _cached = (now, info)
            return {**info, "apply": dict(_apply_state)}
    except Exception as e:
        log.debug("redirect update check failed: %s", e)

    return {**base, "error": "Could not check GitHub Releases right now.", "apply": dict(_apply_state)}


def _extract_zip_safe(zip_path: Path, dest_dir: Path) -> None:
    """Extract zip safely, blocking path traversal (Zip Slip)."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    base = dest_dir.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.infolist():
            name = member.filename.replace("\\", "/")
            if not name or name.startswith("/") or ".." in Path(name).parts:
                raise ValueError(f"Blocked unsafe zip entry: {name}")
            target = (base / name).resolve()
            if base != target and base not in target.parents:
                raise ValueError(f"Blocked zip traversal: {name}")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)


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


def exe_targets() -> list[Path]:
    """Where FULATO.exe has to be replaced: the copy in this folder, and the one that is running now (people keep the
    downloaded program in Downloads or on the desktop)."""
    out = [ROOT / "release" / "tauri" / "FULATO.exe"]
    try:
        import psutil
        for p in psutil.Process().parents():
            if p.name().lower() == "fulato.exe":
                out.append(Path(p.exe()))
    except Exception as e:
        log.debug("could not look for the running FULATO.exe: %s", e)
    return list(dict.fromkeys(x.resolve() for x in out))


def install_exe(new: Path, target: Path, sha256: str) -> bool:
    """Put a checked FULATO.exe in place, also while the old one runs: Windows lets a running program be renamed, not
    overwritten. The old program stays beside it as FULATO.old.exe. False: not possible now, finish_exe tries again."""
    target.parent.mkdir(parents=True, exist_ok=True)
    staged, note, old = (target.with_name(target.stem + x) for x in (".exe.new", ".exe.new.sha256", ".old.exe"))
    if new != staged:
        shutil.copy2(new, staged)
    if sha256_file(staged) != sha256.lower():
        staged.unlink(missing_ok=True)
        note.unlink(missing_ok=True)
        raise RuntimeError("Downloaded file failed SHA-256 verification")
    note.write_text(sha256.lower(), encoding="utf-8")
    moved = False
    try:
        if target.exists():
            os.replace(target, old)
            moved = True
        for wait in (0.1, 0.3, 0.6, None):  # a virus scanner can hold a program it has just seen for a moment
            try:
                os.replace(staged, target)
                break
            except PermissionError:
                if wait is None:
                    raise
                time.sleep(wait)
    except OSError as e:
        if moved and not target.exists():
            os.replace(old, target)  # never leave the person without a program
        log.info("FULATO.exe will be replaced at the next start: %s", type(e).__name__)
        return False
    note.unlink(missing_ok=True)
    return True


def finish_exe() -> int:
    """At start: finish a FULATO.exe update that could not be done while the program was open. Checked again first."""
    done = 0
    for target in exe_targets():
        staged, note = target.with_name("FULATO.exe.new"), target.with_name("FULATO.exe.new.sha256")
        if not staged.is_file():
            continue
        try:
            if not note.is_file():  # left by an older version without its checksum: it cannot be trusted
                staged.unlink()
                continue
            done += install_exe(staged, target, note.read_text(encoding="utf-8").strip())
        except (OSError, RuntimeError) as e:
            log.warning("could not finish the FULATO.exe update: %s", e)
    return done


def restore_exe() -> list[str]:
    """Go back to the program from before the last update: python -m assistant.updater restore-exe"""
    out = []
    for target in exe_targets():
        old = target.with_name("FULATO.old.exe")
        if old.is_file():
            spare = target.with_name("FULATO.swap.exe")
            if target.exists():
                os.replace(target, spare)
            os.replace(old, target)
            if spare.exists():
                os.replace(spare, old)
            out.append(str(target))
    return out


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
                want = checksums.get("FULATO.exe", "")
                if not want:
                    raise RuntimeError("This release has no checksum for FULATO.exe")
                _download_verified(info["windows_url"], exe_tmp, want)
                for target in exe_targets():
                    install_exe(exe_tmp, target, want)

            if info.get("zip_url"):
                _apply_state["step"] = "Downloading updated app files…"
                zip_tmp = tdir / "src.zip"
                _download_verified(info["zip_url"], zip_tmp)
                ext = tdir / "ext"
                _extract_zip_safe(zip_tmp, ext)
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

            if info.get("web_bundle_url"):
                _apply_state["step"] = "Updating desktop web UI bundle…"
                wb_tmp = tdir / "web-bundle.zip"
                if not checksums.get("web-bundle.zip"):
                    raise RuntimeError("This release has no checksum for web-bundle.zip")
                _download_verified(info["web_bundle_url"], wb_tmp, checksums["web-bundle.zip"])
                dist_stage = tdir / "dist_stage"
                _extract_zip_safe(wb_tmp, dist_stage)
                if (dist_stage / "index.html").is_file():
                    dist_dir = ROOT / "app" / "dist"
                    dist_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(dist_stage, dist_dir, dirs_exist_ok=True)

        latest = str(info.get("latest_version") or APP_VERSION)
        _apply_state = {"running": False, "step": f"Updated to v{latest}. Reloading…", "done": True, "error": ""}
        if _on_installed_cb:
            try:
                _on_installed_cb(latest)
            except Exception:
                pass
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


def is_git_checkout(root: Path = ROOT) -> bool:
    """Return True when running from a developer git clone so background auto-updates never overwrite local edits."""
    return (root / ".git").exists()


def auto_update_if_available() -> None:
    """Silently check GitHub Releases on startup and apply updates in the background when online."""
    try:
        if is_git_checkout():
            log.debug("Skipping background auto-update inside git checkout")
            return
        if _apply_state["done"]:
            return  # installed already; this process keeps its old version number until the app is opened again
        info = check_update(force=False)
        if info.get("update_available"):
            log.info("Auto-updating FULATO from v%s to v%s", APP_VERSION, info.get("latest_version"))
            start_update()
    except Exception as e:
        log.debug("background auto-update skipped: %s", e)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["restore-exe"]:
        print("\n".join(f"Went back: {p}" for p in restore_exe()) or "There is no older FULATO.exe to go back to.")
    else:
        print("Use: python -m assistant.updater restore-exe")
