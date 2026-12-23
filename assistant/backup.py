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
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from .config import ROOT

SKIP_DIRS = {"backups", "__pycache__", "tmp"}
SKIP_SUFFIXES = (".tmp", ".part", ".lock")
ENC_MAGIC = b"FLBK1"
PBKDF2_ITERS = 200_000


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, PBKDF2_ITERS, dklen=32)


def _encrypt_bytes(data: bytes, passphrase: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = _derive_key(passphrase, salt)
    ct = AESGCM(key).encrypt(nonce, data, ENC_MAGIC)
    return ENC_MAGIC + salt + nonce + ct


def _decrypt_bytes(blob: bytes, passphrase: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(blob) < len(ENC_MAGIC) + 16 + 12 + 16 or not blob.startswith(ENC_MAGIC):
        raise ValueError("Invalid encrypted backup header")
    off = len(ENC_MAGIC)
    salt = blob[off:off + 16]
    nonce = blob[off + 16:off + 28]
    ct = blob[off + 28:]
    key = _derive_key(passphrase, salt)
    try:
        return AESGCM(key).decrypt(nonce, ct, ENC_MAGIC)
    except Exception as e:
        raise ValueError("Backup decryption failed (wrong passphrase or tampered archive)") from e


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def create_backup(source_dir: Path | None = None, dest_dir: Path | None = None, passphrase: str | None = None,
                  skip: set[str] | None = None) -> dict:
    """skip: folders at the top of source_dir to leave out. Create a timestamped ZIP (or AES-256-GCM encrypted .zip.enc) backup of source_dir with a .sha256 file."""
    src = (source_dir or (ROOT / "data")).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Source directory not found: {src}")
    out_dir = (dest_dir or (src / "backups")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    zip_target = out_dir / f"fulato-data-{stamp}.zip"
    file_count = 0
    total_bytes = 0

    with zipfile.ZipFile(zip_target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(src.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(src)
            if any(part in SKIP_DIRS for part in rel.parts) or rel.parts[0] in (skip or ()):
                continue
            if p.name.endswith(SKIP_SUFFIXES):
                continue
            if p.resolve() == zip_target.resolve():
                continue
            zf.write(p, rel.as_posix())
            file_count += 1
            total_bytes += p.stat().st_size

    encrypted = False
    archive = zip_target
    if passphrase:
        enc_blob = _encrypt_bytes(zip_target.read_bytes(), passphrase)
        archive = out_dir / f"fulato-data-{stamp}.zip.enc"
        archive.write_bytes(enc_blob)
        zip_target.unlink(missing_ok=True)
        encrypted = True

    digest = sha256_file(archive)
    sha_path = archive.with_suffix(archive.suffix + ".sha256")
    sha_path.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")

    return {
        "archive": str(archive),
        "sha256_file": str(sha_path),
        "sha256": digest,
        "encrypted": encrypted,
        "file_count": file_count,
        "total_bytes": total_bytes,
    }


def _extract_verified_zip(zip_path: Path, dest_dir: Path) -> tuple[int, int]:
    """Extract zip safely into dest_dir, blocking Zip Slip and validating JSON files."""
    base = dest_dir.resolve()
    base.mkdir(parents=True, exist_ok=True)
    extracted_files = 0
    json_checked = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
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
                try:
                    json.loads(target.read_text(encoding="utf-8"))
                    json_checked += 1
                except ValueError:
                    if "/files/" not in f"/{name}":  # a file somebody uploaded may be anything; FULATO's own must be valid
                        raise
    return extracted_files, json_checked


def verify_backup(archive_path: Path, passphrase: str | None = None) -> dict:
    """Verify SHA-256, optional decryption, path safety (no Zip Slip), and JSON parseability in a temp dir."""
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

    encrypted = arch.name.endswith(".enc")
    with tempfile.TemporaryDirectory(prefix="fulato-restore-verify-") as td:
        tdir = Path(td)
        zip_to_check = arch
        if encrypted:
            if not passphrase:
                raise ValueError("Passphrase required to verify encrypted backup")
            plain_zip = tdir / "decrypted.zip"
            plain_zip.write_bytes(_decrypt_bytes(arch.read_bytes(), passphrase))
            zip_to_check = plain_zip
        extracted_files, json_checked = _extract_verified_zip(zip_to_check, tdir / "out")

    return {
        "ok": True,
        "archive": str(arch),
        "sha256": actual_sha,
        "encrypted": encrypted,
        "checksum_verified": checksum_verified,
        "extracted_files": extracted_files,
        "json_checked": json_checked,
    }


def restore_backup(archive_path: Path, target_dir: Path, passphrase: str | None = None) -> dict:
    """Verify and restore a backup archive into target_dir (never overwrites without passing verification first)."""
    verified = verify_backup(archive_path, passphrase=passphrase)
    arch = Path(archive_path).resolve()
    with tempfile.TemporaryDirectory(prefix="fulato-restore-stage-") as td:
        tdir = Path(td)
        zip_to_extract = arch
        if verified["encrypted"]:
            plain_zip = tdir / "decrypted.zip"
            plain_zip.write_bytes(_decrypt_bytes(arch.read_bytes(), passphrase or ""))
            zip_to_extract = plain_zip
        extracted_files, json_checked = _extract_verified_zip(zip_to_extract, Path(target_dir))
    return {
        **verified,
        "restored_to": str(Path(target_dir).resolve()),
        "extracted_files": extracted_files,
        "json_checked": json_checked,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FULATO safe local data backup, encryption & restore verifier")
    parser.add_argument("--source", type=Path, default=None, help="Directory to back up (default: data/)")
    parser.add_argument("--dest", type=Path, default=None, help="Backup output directory (default: data/backups/)")
    parser.add_argument("--verify", type=Path, default=None, help="Verify an existing backup archive")
    parser.add_argument("--restore", type=Path, default=None, help="Restore a verified backup archive")
    parser.add_argument("--target", type=Path, default=None, help="Target directory for --restore")
    parser.add_argument("--passphrase", type=str, default=None, help="Optional passphrase for AES-256-GCM encryption/decryption")
    args = parser.parse_args(argv)

    if args.restore:
        if not args.target:
            parser.error("--restore requires --target <dir>")
        res = restore_backup(args.restore, args.target, passphrase=args.passphrase)
        print(json.dumps(res, indent=2))
        return 0

    if args.verify:
        res = verify_backup(args.verify, passphrase=args.passphrase)
        print(json.dumps(res, indent=2))
        return 0

    created = create_backup(args.source, args.dest, passphrase=args.passphrase)
    verified = verify_backup(Path(created["archive"]), passphrase=args.passphrase)
    print(json.dumps({"created": created, "verified": verified}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
