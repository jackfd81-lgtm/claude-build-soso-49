#!/usr/bin/env python3
# AI Identity: Claude | Provider: Anthropic | Model: claude-opus-5-5
# Assigned Role: Corrective implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-RC-R003 | Date: 2026-11-29 | Document Type: Release bundle builder | Authority: ZERO
"""Assemble SOSO_BUILD_44_9_RC_R003.zip deterministically and write the
standalone installer with the resulting pins.

usage: make_release_bundle.py --wheel W --src-tar T --source-tree DIR
                              --manifest-json J --out-dir OUT [--epoch N]

Bundle entries (sorted, one timestamp, 0644 except *.sh 0755, DEFLATE):
  <wheel>, <src tar.gz>, deploy/install_pi5_b449_rc_r003.sh (= in-package installer),
  PI5_RUNBOOK_RC_R003.md (= deploy/pi5_arm64/PI5_ACCEPTANCE_RUNBOOK.md),
  CHANGES_RC_R003.md, RELEASE_MANIFEST_RC_R003.json, SHA256SUMS.txt (all other entries).
Refuses to overwrite existing outputs.
"""
from __future__ import annotations

import argparse
import hashlib
import time
import zipfile
from pathlib import Path

BUNDLE = "SOSO_BUILD_44_9_RC_R003.zip"
INSTALLER = "Install_Pi5_B449_Rc_R003.sh"
TEMPLATE = Path(__file__).with_name("Install_Pi5_B449_Rc_R003.sh.in")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wheel", type=Path, required=True)
    ap.add_argument("--src-tar", type=Path, required=True)
    ap.add_argument("--source-tree", type=Path, required=True)
    ap.add_argument("--manifest-json", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--epoch", type=int, default=1795910400)
    a = ap.parse_args()
    out_zip, out_inst = a.out_dir / BUNDLE, a.out_dir / INSTALLER
    for p in (out_zip, out_inst):
        if p.exists():
            raise SystemExit(f"refusing to overwrite {p}")
    t = a.source_tree
    files = {
        a.wheel.name: a.wheel.read_bytes(),
        a.src_tar.name: a.src_tar.read_bytes(),
        "deploy/install_pi5_b449_rc_r003.sh": (t / "deploy/pi5_arm64/install_and_accept_pi5.sh").read_bytes(),
        "PI5_RUNBOOK_RC_R003.md": (t / "deploy/pi5_arm64/PI5_ACCEPTANCE_RUNBOOK.md").read_bytes(),
        "CHANGES_RC_R003.md": (t / "CHANGES_RC_R003.md").read_bytes(),
        "RELEASE_MANIFEST_RC_R003.json": a.manifest_json.read_bytes(),
    }
    files["SHA256SUMS.txt"] = "".join(f"{sha(files[n])}  {n}\n" for n in sorted(files)).encode()
    dt = time.gmtime(a.epoch)[:6]
    a.out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            zi = zipfile.ZipInfo(name, date_time=dt)
            zi.compress_type, zi.create_system = zipfile.ZIP_DEFLATED, 3
            zi.external_attr = (0o100000 | (0o755 if name.endswith(".sh") else 0o644)) << 16
            z.writestr(zi, files[name])
    bundle_sha = sha(out_zip.read_bytes())
    inst = (TEMPLATE.read_text(encoding="utf-8")
            .replace("@BUNDLE_SHA256@", bundle_sha)
            .replace("@WHEEL_SHA256@", sha(files[a.wheel.name]))
            .replace("@WHEEL_NAME@", a.wheel.name))
    assert "@" not in "".join(l for l in inst.splitlines() if "SHA256=" in l or "WHEEL_NAME=" in l)
    out_inst.write_text(inst, encoding="utf-8")
    out_inst.chmod(0o755)
    print(f"{bundle_sha}  {BUNDLE}")
    print(f"{sha(out_inst.read_bytes())}  {INSTALLER}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
