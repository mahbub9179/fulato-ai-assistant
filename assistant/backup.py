"""Safe, non-destructive local backup and restore-verification utility for FULATO data/.

Creates a timestamped ZIP archive + SHA-256 checksum without modifying production data,
and verifies restore integrity into an isolated temporary directory.

Usage:
    .venv\\Scripts\\python -m assistant.backup
    .venv\\Scripts\\python -m assistant.backup --verify <archive.zip>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from .config import ROOT

SKIP_DIRS = {"backups", "__pycache__", "tmp"}
SKIP_SUFFIXES = (".tmp", ".part", ".lock")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def create_backup(source_dir: Path | None = None, dest_dir: Path | None = None) -> dict:
    """Create a timestamped ZIP backup of source_dir (default: data/) with a .sha256 file."""
    src = (source_dir or (ROOT / "data")).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Source directory not found: {src}")
    out_dir = (dest_dir or (src / "backups")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    archive = out_dir / f"fulato-data-{stamp}.zip"
    file_count = 0
    total_bytes = 0

    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(src.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(src)
            if any(part in SKIP_DIRS for part in rel.parts):
                continue
            if p.name.endswith(SKIP_SUFFIXES):
                continue
            if p.resolve() == archive.resolve():
                continue
            zf.write(p, rel.as_posix())
            file_count += 1
            total_bytes += p.stat().st_size

    digest = sha256_file(archive)
    sha_path = archive.with_suffix(archive.suffix + ".sha256")
    sha_path.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")

    return {
        "archive": str(archive),
        "sha256_file": str(sha_path),
        "sha256": digest,
        "file_count": file_count,
        "total_bytes": total_bytes,
    }


def verify_backup(archive_path: Path) -> dict:
    """Verify SHA-256, path safety (no Zip Slip), archive integrity, and JSON parseability in a temp dir."""
    arch = Path(archive_path).resolve()
    if not arch.is_file():
        raise FileNotFoundError(f"Backup archive not found: {arch}")

    actual_sha = sha256_file(arch)
    sha_file = arch.with_suffix(arch.suffix + ".sha256")
    checksum_verified = False
    if sha_file.is_file():
        expected = sha_file.read_text(encoding="utf-8").strip().split()[0].lower()
        if expected != actual_sha:
            raise ValueError("Backup SHA-256 checksum mismatch")
        checksum_verified = True

    json_checked = 0
    extracted_files = 0
    with tempfile.TemporaryDirectory(prefix="fulato-restore-verify-") as td:
        base = Path(td).resolve()
        with zipfile.ZipFile(arch, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise ValueError(f"Corrupt ZIP member: {bad}")
            for member in zf.infolist():
                name = member.filename.replace("\\", "/")
                if not name or name.startswith("/") or ".." in Path(name).parts:
                    raise ValueError(f"Unsafe archive entry: {name}")
                target = (base / name).resolve()
                if base != target and base not in target.parents:
                    raise ValueError(f"Path traversal blocked: {name}")
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src_f, open(target, "wb") as dst_f:
                    dst_f.write(src_f.read())
                extracted_files += 1
                if target.suffix.lower() == ".json":
                    json.loads(target.read_text(encoding="utf-8"))
                    json_checked += 1

    return {
        "ok": True,
        "archive": str(arch),
        "sha256": actual_sha,
        "checksum_verified": checksum_verified,
        "extracted_files": extracted_files,
        "json_checked": json_checked,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FULATO safe local data backup & restore verifier")
    parser.add_argument("--source", type=Path, default=None, help="Directory to back up (default: data/)")
    parser.add_argument("--dest", type=Path, default=None, help="Backup output directory (default: data/backups/)")
    parser.add_argument("--verify", type=Path, default=None, help="Verify an existing backup archive")
    args = parser.parse_args(argv)

    if args.verify:
        res = verify_backup(args.verify)
        print(json.dumps(res, indent=2))
        return 0

    created = create_backup(args.source, args.dest)
    verified = verify_backup(Path(created["archive"]))
    print(json.dumps({"created": created, "verified": verified}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
