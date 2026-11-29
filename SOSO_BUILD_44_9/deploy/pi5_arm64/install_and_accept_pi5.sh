#!/usr/bin/env bash
# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-RC-R002 | Date: 2026-11-28 | Document Type: Safe Candidate-Specific Pi 5 Installer | Authority: ZERO
# Physical Pi 5 remains NOT_RUN until executed on actual ARM64 hardware.
# SAFETY INVARIANT: Never deletes any existing installation or acknowledged persisted state.
set -euo pipefail

RELEASE_ID="PH6-B449-RC-R002"
EXPECTED_WHEEL_NAME="soso_build44_9-44.9.2rc2-py3-none-any.whl"
EXPECTED_WHEEL_SHA256="${EXPECTED_WHEEL_SHA256:-__PINNED_WHEEL_SHA256__}"

RELEASE_ZIP="${1:-GEMINI_BUILD_44_9_COMPLETE_RELEASE_CANDIDATE_R002.zip}"
EXPECTED_ZIP_SHA256="${2:-}"
INSTALL_BASE="${3:-$HOME/soso-releases}"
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

# 4. Verify release archive exists & matches expected SHA-256 (if provided)
if [[ ! -f "$RELEASE_ZIP" ]]; then
  echo "ERROR: Release archive not found: $RELEASE_ZIP" >&2
  exit 4
fi
ACTUAL_ZIP_SHA="$(sha256sum "$RELEASE_ZIP" | awk '{print $1}')"
if [[ -n "$EXPECTED_ZIP_SHA256" && "$ACTUAL_ZIP_SHA" != "$EXPECTED_ZIP_SHA256" ]]; then
  echo "ERROR: Release archive SHA-256 mismatch! expected=$EXPECTED_ZIP_SHA256 actual=$ACTUAL_ZIP_SHA" >&2
  exit 5
fi

# 5. SAFETY: Refuse to delete or overwrite any existing installation or persisted state!
if [[ -e "$INSTALL_ROOT" ]]; then
  echo "ERROR: Target installation already exists at '$INSTALL_ROOT'. Refusing to delete or overwrite existing installation/state." >&2
  exit 6
fi

# 6. Extract to disposable staging dir, verify SHA256SUMS.txt and exact wheel identity + SHA-256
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
if [[ "$EXPECTED_WHEEL_SHA256" != "__PINNED_WHEEL_SHA256__" && "$ACTUAL_WHEEL_SHA" != "$EXPECTED_WHEEL_SHA256" ]]; then
  echo "ERROR: Wheel SHA-256 mismatch! expected=$EXPECTED_WHEEL_SHA256 actual=$ACTUAL_WHEEL_SHA" >&2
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
