AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
Build: PH6-B449-RC-R002 | Date: 2026-11-28 | Document Type: Pi 5 Acceptance Runbook | Authority: ZERO

# Raspberry Pi 5 (ARM64) Offline Installation & Acceptance Runbook — Build 44.9 RC R002

- **Release Identity**: `PH6-B449-RC-R002` (`soso_build44_9-44.9.2rc2-py3-none-any.whl`)
- **Governance Status**: `AUTH:0` | Canonical Activation `DISABLED` | Physical Pi 5 `NOT_RUN` | Production `WITHHELD`
- **Default Runtime Posture**: Dual COIN Fabric (`coin_enabled=False`) and optional E0–E4 scheduler are **disabled by default**.

## Pre-Flight & Safe Offline Install
1. Transfer `GEMINI_BUILD_44_9_COMPLETE_RELEASE_CANDIDATE_R002.zip` to the Raspberry Pi 5 (ARM64, Raspberry Pi OS 64-bit, Python >= 3.10).
2. Verify the archive SHA-256 against the handoff manifest before running the installer.
3. Extract `deploy/install_pi5_b449_rc_r002.sh` and run:
   `./install_pi5_b449_rc_r002.sh GEMINI_BUILD_44_9_COMPLETE_RELEASE_CANDIDATE_R002.zip <EXPECTED_ZIP_SHA256>`
4. The installer fails closed on non-ARM64 hosts, Python < 3.10, SHA-256 mismatch, or an already-existing target directory — it **never** deletes an existing installation or acknowledged persisted CRAM-PU/Suit state.
5. Acceptance verification executes exclusively in disposable `mktemp -d` directories outside any source tree.

## Post-Install Hardware Qualification (Separate Stage)
- Run the installed wheel's regression and IOU-linkage suites against disposable storage directories and archive raw logs + hardware telemetry (`uname -m`, `python3 --version`, `free -m`, thermal readings) before promoting hardware status from `NOT_RUN`.
