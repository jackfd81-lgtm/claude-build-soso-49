#!/usr/bin/env python3
# AI Identity: Claude | Provider: Anthropic | Model: claude-opus-5-5
# Assigned Role: Corrective implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-RC-R003 | Date: 2026-11-29 | Document Type: Reproducible wheel builder | Authority: ZERO
"""Build the SoSo Build 44.9 wheel reproducibly (offline, stdlib + setuptools).

Why R002 was not byte-reproducible from its own source archive
-------------------------------------------------------------
The frozen R002 wheel (47b3c5e3...) and a plain rebuild of the R002 source
have identical file contents but differ in ZIP structure:

1. Entry order. bdist_wheel writes entries in build-directory walk order;
   the frozen wheel has every entry, dist-info included, in sorted order.
2. Permissions. The source archive ships deploy/pi5_arm64/install_and_accept_pi5.sh
   as 0644, but the frozen wheel has it as 0755 (built from a checkout where it
   was executable). RECORD is 0664 in the frozen wheel: bdist_wheel writes it
   with the build host's umask (002 there, 022 here).

This script removes every host-dependent input: it copies the source into a
fresh staging directory, sets file modes from an explicit policy (0644, or
0755 for paths matched by --exec), builds with a fixed umask and
SOURCE_DATE_EPOCH, then rewrites the archive with entries in sorted order,
one fixed timestamp, fixed per-entry modes (RECORD mode from --record-mode),
create_system=3 and DEFLATE. File bytes and RECORD hashes are unchanged.

Usage:
  build_reproducible_wheel.py SOURCE_DIR OUT_DIR [--epoch N] [--exec GLOB ...]
                              [--record-mode 0o644] [--python PY]

PY must have setuptools (the R002 generator was setuptools 80.9.0). There is
no network access: pip runs with --no-index --no-build-isolation.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

DEFAULT_EPOCH = 1795824000  # 2026-11-28T00:00:00Z, the R002 wheel timestamp
DEFAULT_EXEC = ("deploy/*.sh", "deploy/*/*.sh")
SKIP_DIRS = {"__pycache__", "build", "dist", ".git"}


def _stage(src: Path, dst: Path, exec_globs: tuple[str, ...]) -> None:
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        rel_root = Path(root).relative_to(src)
        (dst / rel_root).mkdir(parents=True, exist_ok=True)
        os.chmod(dst / rel_root, 0o755)
        for name in sorted(files):
            if name.endswith((".pyc", ".pyo")):
                continue
            rel = (rel_root / name).as_posix()
            target = dst / rel
            shutil.copyfile(Path(root) / name, target)
            os.chmod(target, 0o755 if any(fnmatch.fnmatch(rel, g) for g in exec_globs) else 0o644)


def _mode_for(name: str, exec_globs: tuple[str, ...], record_mode: int) -> int:
    if name.endswith(".dist-info/RECORD"):
        return record_mode
    return 0o755 if any(fnmatch.fnmatch(name, g) for g in exec_globs) else 0o644


def normalize(wheel: Path, out: Path, epoch: int, exec_globs: tuple[str, ...], record_mode: int) -> None:
    date_time = time.gmtime(epoch)[:6]
    with zipfile.ZipFile(wheel) as zin:
        entries = sorted(zin.infolist(), key=lambda i: i.filename)
        payload = {i.filename: zin.read(i.filename) for i in entries}
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in entries:
            zi = zipfile.ZipInfo(info.filename, date_time=date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = (0o100000 | _mode_for(info.filename, exec_globs, record_mode)) << 16
            zout.writestr(zi, payload[info.filename])


def build(source: Path, out_dir: Path, *, python: str, epoch: int,
          exec_globs: tuple[str, ...], record_mode: int) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="soso_wheel_build_") as tmp:
        stage = Path(tmp) / "src"
        raw = Path(tmp) / "raw"
        _stage(source, stage, exec_globs)
        env = dict(os.environ, SOURCE_DATE_EPOCH=str(epoch), PYTHONHASHSEED="0",
                   PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
        old = os.umask(0o022)
        try:
            subprocess.run([python, "-m", "pip", "wheel", "--no-build-isolation", "--no-index",
                            "--no-deps", "-q", "-w", str(raw), str(stage)],
                           check=True, env=env, cwd=tmp)
        finally:
            os.umask(old)
        wheels = sorted(raw.glob("*.whl"))
        if len(wheels) != 1:
            raise SystemExit(f"expected exactly one wheel, got {wheels}")
        final = out_dir / wheels[0].name
        if final.exists():
            raise SystemExit(f"refusing to overwrite existing wheel: {final}")
        normalize(wheels[0], final, epoch, exec_globs, record_mode)
    return final


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--epoch", type=int, default=DEFAULT_EPOCH)
    ap.add_argument("--exec", dest="exec_globs", action="append", default=None,
                    help="glob (archive-relative) for files packed as 0755; default: deploy/**.sh")
    ap.add_argument("--record-mode", type=lambda s: int(s, 8), default=0o644)
    ap.add_argument("--python", default=sys.executable)
    a = ap.parse_args(argv)
    globs = tuple(a.exec_globs) if a.exec_globs else DEFAULT_EXEC
    final = build(a.source.resolve(), a.out_dir.resolve(), python=a.python, epoch=a.epoch,
                  exec_globs=globs, record_mode=a.record_mode)
    digest = hashlib.sha256(final.read_bytes()).hexdigest()
    print(f"{digest}  {final.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
