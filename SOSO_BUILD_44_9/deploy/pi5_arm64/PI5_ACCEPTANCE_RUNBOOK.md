AI Identity: Claude | Provider: Anthropic | Model: claude-opus-5-5
Assigned Role: Corrective implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
Build: PH6-B449-RC-R003 | Date: 2026-11-29 | Document Type: Pi 5 Acceptance Runbook | Authority: ZERO

# Raspberry Pi 5 (ARM64) Offline Installation & Acceptance Runbook — Build 44.9 RC R003

- **Release identity**: `PH6-B449-RC-R003` (`soso_build44_9-44.9.2rc3-py3-none-any.whl`), manifest `PH6-B449-RC-R003-MANIFEST-V1`
- **Governance status**: `AUTH:0` | canonical activation `DISABLED` | physical Pi 5 `NOT_RUN` | production `WITHHELD`
- **Default runtime posture**: Dual COIN Fabric (`coin_enabled=False`) and the optional E0–E4 scheduler are **disabled by default**.

## Delivered files

| File | Where | Purpose |
|---|---|---|
| `SOSO_BUILD_44_9_RC_R003.zip` | release bundle | wheel, source archive, in-package installer, manifests, evidence |
| `Install_Pi5_B449_Rc_R003.sh` | **next to** the bundle (not inside it) | standalone installer; pins the bundle and wheel SHA-256 |
| `deploy/install_pi5_b449_rc_r003.sh` | inside the bundle | same steps; bundle hash is a mandatory argument |

The two SHA-256 values are in `RELEASE_NOTES_RC_R003.md` and `SHA256SUMS_RELEASE.txt`.

## Install (choose one)

1. Copy the bundle (and the standalone installer) to the Pi 5 (Raspberry Pi OS 64-bit, Python >= 3.10 with `venv`).
2. Check the bundle hash yourself: `sha256sum SOSO_BUILD_44_9_RC_R003.zip`.
3. **Standalone installer (recommended)** — two arguments, the second optional:

       bash Install_Pi5_B449_Rc_R003.sh SOSO_BUILD_44_9_RC_R003.zip [INSTALL_BASE]

   **In-package installer** — the bundle hash is mandatory:

       unzip -j SOSO_BUILD_44_9_RC_R003.zip deploy/install_pi5_b449_rc_r003.sh
       bash install_pi5_b449_rc_r003.sh SOSO_BUILD_44_9_RC_R003.zip <BUNDLE_SHA256> [INSTALL_BASE]

   `INSTALL_BASE` defaults to `$HOME/soso-releases`; the install lands in `INSTALL_BASE/PH6-B449-RC-R003/`.
   Do **not** pass a hash to the standalone installer: its second argument is `INSTALL_BASE`.

## Fail-closed behaviour

Both installers stop (non-zero exit) on: missing command (2), non-ARM64 host (3), Python < 3.10 (stderr),
missing bundle (4), bundle SHA-256 mismatch (5), existing target directory (6),
unsafe archive path or `SHA256SUMS.txt` failure (7), wheel hash mismatch (8).
They never delete an existing installation or persisted CRAM-PU/Suit state. A failed install
leaves its partial directory in place; inspect it and remove it yourself before retrying.

The acceptance step runs in a disposable `mktemp -d` directory outside any source tree and checks:
release identity, wheel version, AUTHORITY=0, modules loaded from `site-packages`, and `coin_enabled=False` by default.

## Post-install hardware qualification (separate stage)

Run the installed wheel's regression and IOU-linkage suites against disposable storage directories and archive raw logs
plus hardware telemetry (`uname -m`, `python3 --version`, `free -m`, thermal readings) before changing hardware status from `NOT_RUN`.
