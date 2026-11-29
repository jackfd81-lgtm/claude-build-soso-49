#!/usr/bin/env python3
# AI Identity: Claude | Provider: Anthropic | Model: claude-opus-5-5
# Assigned Role: Corrective implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-RC-R003 | Date: 2026-11-29 | Document Type: Manifest writer | Authority: ZERO
"""Write MANIFEST_SHA256SUMS.txt for a source tree in the R002 format.

Format (as R002): "<sha256>  <posix relpath>" per line, byte-sorted by path,
covering every regular file except the manifest itself, __pycache__/*.pyc,
build/, dist/ and *.egg-info/. verify_build44_9.py checks it.

Usage: write_manifest_sha256.py [TREE]   (default: the tree containing scripts/)
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

SKIP_DIRS = {"__pycache__", "build", "dist", ".git"}
NAME = "MANIFEST_SHA256SUMS.txt"


def entries(root: Path) -> list[tuple[str, str]]:
    out = []
    for cur, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.endswith(".egg-info")]
        for f in files:
            p = Path(cur) / f
            rel = p.relative_to(root).as_posix()
            if rel == NAME or f.endswith((".pyc", ".pyo")) or not p.is_file() or p.is_symlink():
                continue
            out.append((rel, hashlib.sha256(p.read_bytes()).hexdigest()))
    return sorted(out, key=lambda e: e[0].encode("utf-8"))


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    rows = entries(root)
    (root / NAME).write_text("".join(f"{h}  {r}\n" for r, h in rows), encoding="utf-8")
    print(f"{NAME}: {len(rows)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
