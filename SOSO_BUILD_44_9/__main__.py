#!/usr/bin/env python3
"""Hardened self-extracting standalone executable entrypoint for Build 44.9."""
from __future__ import annotations

import fcntl
import hashlib
import os
import pathlib
import shutil
import sys
import zipfile


def _safe_extract_all(zf: zipfile.ZipFile, dest: pathlib.Path) -> None:
    dest_resolved = dest.resolve()
    for info in zf.infolist():
        rel = pathlib.Path(info.filename)
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError(f"Unsafe archive entry rejected: {info.filename!r}")
        target = (dest_resolved / rel).resolve()
        if target != dest_resolved and dest_resolved not in target.parents:
            raise RuntimeError(f"Path traversal rejected: {info.filename!r}")
    zf.extractall(dest_resolved)


def _verify_extracted_manifest(root: pathlib.Path) -> bool:
    manifest = root / "MANIFEST_SHA256SUMS.txt"
    if not manifest.is_file():
        return False
    try:
        for line in manifest.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            expected, rel = line.split("  ", 1)
            target = root / rel
            if not target.is_file():
                return False
            if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
                return False
    except Exception:
        return False
    return True


def _ensure_verified_cache() -> pathlib.Path:
    archive = pathlib.Path(__file__).resolve().parent
    if archive.is_dir():
        if not _verify_extracted_manifest(archive):
            raise RuntimeError("Source tree MANIFEST_SHA256SUMS.txt verification failed")
        return archive

    data = archive.read_bytes()
    digest = hashlib.sha256(data).hexdigest()[:16]
    cache_root = pathlib.Path(os.environ.get("BUILD44_9_CACHE", pathlib.Path.home() / ".cache" / "build44_9")).resolve()
    cache_root.mkdir(parents=True, exist_ok=True)
    target = cache_root / digest
    lock_path = cache_root / f".{digest}.lock"

    with open(lock_path, "w", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh, fcntl.LOCK_EX)
        if target.exists() and _verify_extracted_manifest(target):
            return target
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        tmp = cache_root / f"{digest}.tmp-{os.getpid()}"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(archive, "r") as zf:
                if zf.testzip() is not None:
                    raise RuntimeError("Corrupt zipapp archive detected")
                _safe_extract_all(zf, tmp)
            if not _verify_extracted_manifest(tmp):
                raise RuntimeError("Extracted archive failed MANIFEST_SHA256SUMS.txt verification")
            tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    return target


def main() -> int:
    root = _ensure_verified_cache()
    cmd = sys.argv[1] if len(sys.argv) >= 2 else "help"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root)
    if cmd in ("verify", "selftest"):
        os.execve(
            sys.executable,
            [sys.executable, "-I", "-W", "error::ResourceWarning", str(root / "verify_build44_9.py"), *sys.argv[2:]],
            env,
        )
    os.execve(
        sys.executable,
        [sys.executable, "-W", "error::ResourceWarning", "-m", "build040_runtime.production_app", *sys.argv[1:]],
        env,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
