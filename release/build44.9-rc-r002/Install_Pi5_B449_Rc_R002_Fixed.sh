#!/usr/bin/env bash
# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-RC-R002 (Installer Checksum Fix) | Date: 2026-11-28 | Document Type: Hardened Pi 5 Offline Installer | Authority: ZERO
# Physical Pi 5 remains NOT_RUN until executed on actual ARM64 hardware.
# SAFETY INVARIANT: Never deletes any existing installation or acknowledged persisted state.
set -euo pipefail

readonly RELEASE_ID="PH6-B449-RC-R002"
readonly EXPECTED_WHEEL_NAME="soso_build44_9-44.9.2rc2-py3-none-any.whl"
readonly PINNED_WHEEL_SHA256="47b3c5e39433e5fc0524d4357db6f6a79eacbaa632197cc52997ba125870ca49"
readonly PINNED_BUNDLE_SHA256="8094d60abbd3e4bf0e66be52143812d6e902ced8eb4b85fa384c67b2a1537d16"

RELEASE_ZIP="${1:-GEMINI_BUILD_44_9_COMPLETE_RELEASE_CANDIDATE_R002.zip}"
INSTALL_BASE="${2:-$HOME/soso-releases}"
INSTALL_ROOT="${INSTALL_BASE}/${RELEASE_ID}"
VENV_DIR="${INSTALL_ROOT}/venv"

# 1. Verify required commands
for cmd in python3 sha256sum unzip mktemp uname; do
  command -v "$cmd" >/dev/null || { echo "ERROR: Missing required command: $cmd" >&2; exit 2; }
done

# 2. Verify ARM64 architecture (fail closed on non-ARM64)
ARCH="$(uname -m)"
if [[ "$ARCH" != "aarch64" ]]; then
  echo "ERROR: Unsupported architecture '$ARCH'. This installer requires Raspberry Pi 5 ARM64 (aarch64)." >&2
  exit 3
fi

# 3. Verify Python >= 3.10 compatibility
python3 - << 'PYCHK'
import sys
if sys.version_info < (3, 10):
    raise SystemExit(f"ERROR: Python >= 3.10 required, found {sys.version}")
print(f"Python check OK: {sys.version.split()[0]}")
PYCHK

# 4. Mandatory outer bundle SHA-256 verification (no env override, no skip)
if [[ ! -f "$RELEASE_ZIP" ]]; then
  echo "ERROR: Release archive not found: $RELEASE_ZIP" >&2
  exit 4
fi
ACTUAL_ZIP_SHA="$(sha256sum "$RELEASE_ZIP" | awk '{print $1}')"
if [[ "$ACTUAL_ZIP_SHA" != "$PINNED_BUNDLE_SHA256" ]]; then
  echo "ERROR: Release archive SHA-256 mismatch! expected=$PINNED_BUNDLE_SHA256 actual=$ACTUAL_ZIP_SHA" >&2
  exit 5
fi

# 5. SAFETY: Refuse to delete or overwrite any existing installation or persisted state
if [[ -e "$INSTALL_ROOT" ]]; then
  echo "ERROR: Target installation already exists at '$INSTALL_ROOT'. Refusing to delete or overwrite existing installation/state." >&2
  exit 6
fi

# 6. Extract to disposable staging dir, verify SHA256SUMS.txt and mandatory pinned wheel SHA-256
STAGE_DIR="$(mktemp -d)"
ACCEPT_TMP="$(mktemp -d)"
cleanup() {
  rm -rf "$STAGE_DIR" "$ACCEPT_TMP"
}
trap cleanup EXIT

unzip -q "$RELEASE_ZIP" -d "$STAGE_DIR"
(cd "$STAGE_DIR" && sha256sum -c SHA256SUMS.txt >/dev/null)

WHEEL_PATH="${STAGE_DIR}/${EXPECTED_WHEEL_NAME}"
if [[ ! -f "$WHEEL_PATH" ]]; then
  echo "ERROR: Expected wheel '$EXPECTED_WHEEL_NAME' not found in archive." >&2
  exit 7
fi
ACTUAL_WHEEL_SHA="$(sha256sum "$WHEEL_PATH" | awk '{print $1}')"
if [[ "$ACTUAL_WHEEL_SHA" != "$PINNED_WHEEL_SHA256" ]]; then
  echo "ERROR: Wheel SHA-256 mismatch! expected=$PINNED_WHEEL_SHA256 actual=$ACTUAL_WHEEL_SHA" >&2
  exit 8
fi

# 7. Create fresh versioned installation directory & offline venv (no deletions of prior installs)
mkdir -p "$INSTALL_ROOT"
cp "$WHEEL_PATH" "${INSTALL_ROOT}/${EXPECTED_WHEEL_NAME}"
python3 -m venv "$VENV_DIR"
"${VENV_DIR}/bin/pip" install --no-index --no-deps "${INSTALL_ROOT}/${EXPECTED_WHEEL_NAME}"

# 8. Acceptance check strictly in disposable temp directory outside any source tree
(
  cd "$ACCEPT_TMP"
  unset PYTHONPATH
  "${VENV_DIR}/bin/python" - << 'PYACC'
from pathlib import Path
import tempfile
from build040_runtime import version, dual_coin_fabric, historical_coin_iou_compat, standalone

assert version.PRODUCTION_REVISION == "PH6-B449-RC-R002", version.PRODUCTION_REVISION
assert version.WHEEL_VERSION == "44.9.2rc2", version.WHEEL_VERSION
assert "site-packages" in dual_coin_fabric.__file__, dual_coin_fabric.__file__
assert "site-packages" in historical_coin_iou_compat.__file__, historical_coin_iou_compat.__file__

with tempfile.TemporaryDirectory() as td:
    ctx = standalone.local_runtime(Path(td), dual_coin_fabric.ADMIN_TOKEN)
    _, closet, _ = ctx.__enter__()
    try:
        eng = dual_coin_fabric.DualCoinInvestigation(closet, "L01")
        assert getattr(eng, "coin_enabled", False) is False, "COIN Fabric must stay disabled by default!"
    finally:
        ctx.__exit__(None, None, None)
print("PI5_RC_R002_ACCEPTANCE_OK:", version.PRODUCTION_REVISION, version.WHEEL_VERSION, dual_coin_fabric.__file__)
PYACC
)
echo "Safe offline installation and disposable acceptance check succeeded for ${RELEASE_ID} at ${INSTALL_ROOT}."