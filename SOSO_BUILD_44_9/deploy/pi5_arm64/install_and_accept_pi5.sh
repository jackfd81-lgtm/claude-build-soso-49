#!/usr/bin/env bash
# AI Identity: Claude | Provider: Anthropic | Model: claude-opus-5-5
# Assigned Role: Corrective implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-RC-R003 | Date: 2026-11-29 | Document Type: In-package Pi 5 Offline Installer | Authority: ZERO
# Derived from Gemini's R002 installer. Physical Pi 5 remains NOT_RUN until executed on ARM64 hardware.
# SAFETY INVARIANT: Never deletes any existing installation or acknowledged persisted state.
#
# This copy ships inside the release bundle and the wheel, so it cannot pin
# the bundle that contains it. The expected bundle SHA-256 is therefore a
# MANDATORY argument (no default, no environment override, no skip). Once the
# bundle matches, the wheel is verified against the bundle's SHA256SUMS.txt.
# The standalone installer delivered next to the bundle
# (Install_Pi5_B449_Rc_R003.sh) pins both hashes and takes no hash argument.
#
# Usage: install_and_accept_pi5.sh <RELEASE_ZIP> <EXPECTED_ZIP_SHA256> [INSTALL_BASE]
set -euo pipefail

readonly RELEASE_ID="PH6-B449-RC-R003"
readonly WHEEL_VERSION="44.9.2rc3"
readonly EXPECTED_WHEEL_NAME="soso_build44_9-${WHEEL_VERSION}-py3-none-any.whl"

usage() { echo "Usage: $0 <RELEASE_ZIP> <EXPECTED_ZIP_SHA256> [INSTALL_BASE]" >&2; exit 1; }
[[ $# -ge 2 && $# -le 3 ]] || usage
RELEASE_ZIP="$1"
EXPECTED_ZIP_SHA256="$2"
INSTALL_BASE="${3:-$HOME/soso-releases}"
[[ "$EXPECTED_ZIP_SHA256" =~ ^[0-9a-f]{64}$ ]] || { echo "ERROR: EXPECTED_ZIP_SHA256 must be 64 lowercase hex characters." >&2; exit 1; }
INSTALL_ROOT="${INSTALL_BASE}/${RELEASE_ID}"
VENV_DIR="${INSTALL_ROOT}/venv"

# 1. Required commands
for cmd in python3 sha256sum unzip mktemp uname awk; do
  command -v "$cmd" >/dev/null || { echo "ERROR: Missing required command: $cmd" >&2; exit 2; }
done

# 2. ARM64 only (fail closed)
ARCH="$(uname -m)"
if [[ "$ARCH" != "aarch64" ]]; then
  echo "ERROR: Unsupported architecture '$ARCH'. This installer requires Raspberry Pi 5 ARM64 (aarch64)." >&2
  exit 3
fi

# 3. Python >= 3.10 with venv
python3 - << 'PYCHK'
import sys
if sys.version_info < (3, 10):
    raise SystemExit(f"ERROR: Python >= 3.10 required, found {sys.version}")
import venv  # noqa: F401
print(f"Python check OK: {sys.version.split()[0]}")
PYCHK

# 4. Mandatory bundle SHA-256
[[ -f "$RELEASE_ZIP" ]] || { echo "ERROR: Release archive not found: $RELEASE_ZIP" >&2; exit 4; }
ACTUAL_ZIP_SHA="$(sha256sum "$RELEASE_ZIP" | awk '{print $1}')"
if [[ "$ACTUAL_ZIP_SHA" != "$EXPECTED_ZIP_SHA256" ]]; then
  echo "ERROR: Release archive SHA-256 mismatch! expected=$EXPECTED_ZIP_SHA256 actual=$ACTUAL_ZIP_SHA" >&2
  exit 5
fi

# 5. Never delete or overwrite an existing installation or persisted state
if [[ -e "$INSTALL_ROOT" ]]; then
  echo "ERROR: Target installation already exists at '$INSTALL_ROOT'. Refusing to delete or overwrite existing installation/state." >&2
  exit 6
fi

# 6. Disposable staging: reject unsafe archive paths, verify SHA256SUMS.txt and the wheel
STAGE_DIR="$(mktemp -d)"
ACCEPT_TMP="$(mktemp -d)"
cleanup() { rm -rf "$STAGE_DIR" "$ACCEPT_TMP"; }
trap cleanup EXIT

python3 -I - "$RELEASE_ZIP" << 'PYZIP'
import sys, zipfile
bad = [n for n in zipfile.ZipFile(sys.argv[1]).namelist()
       if n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/")]
if bad:
    raise SystemExit(f"ERROR: unsafe paths in archive: {bad[:5]}")
PYZIP
unzip -q "$RELEASE_ZIP" -d "$STAGE_DIR"
(cd "$STAGE_DIR" && sha256sum -c --strict --quiet SHA256SUMS.txt) || { echo "ERROR: SHA256SUMS.txt verification failed." >&2; exit 7; }

WHEEL_PATH="${STAGE_DIR}/${EXPECTED_WHEEL_NAME}"
[[ -f "$WHEEL_PATH" ]] || { echo "ERROR: Expected wheel '$EXPECTED_WHEEL_NAME' not found in archive." >&2; exit 7; }
LISTED_WHEEL_SHA="$(awk -v n="$EXPECTED_WHEEL_NAME" '$2==n {print $1}' "${STAGE_DIR}/SHA256SUMS.txt")"
ACTUAL_WHEEL_SHA="$(sha256sum "$WHEEL_PATH" | awk '{print $1}')"
if [[ -z "$LISTED_WHEEL_SHA" || "$ACTUAL_WHEEL_SHA" != "$LISTED_WHEEL_SHA" ]]; then
  echo "ERROR: Wheel not listed in SHA256SUMS.txt or SHA-256 mismatch! listed=${LISTED_WHEEL_SHA:-none} actual=$ACTUAL_WHEEL_SHA" >&2
  exit 8
fi

# 7. Fresh versioned installation & offline venv (no deletion of prior installs)
mkdir -p "$INSTALL_ROOT"
cp "$WHEEL_PATH" "${INSTALL_ROOT}/${EXPECTED_WHEEL_NAME}"
python3 -m venv "$VENV_DIR"
"${VENV_DIR}/bin/pip" install --no-index --no-deps "${INSTALL_ROOT}/${EXPECTED_WHEEL_NAME}"

# 8. Acceptance check in a disposable directory outside any source tree
(
  cd "$ACCEPT_TMP"
  unset PYTHONPATH
  "${VENV_DIR}/bin/python" -I - "$RELEASE_ID" "$WHEEL_VERSION" << 'PYACC'
import sys, tempfile
from pathlib import Path
from build040_runtime import version, dual_coin_fabric, historical_coin_iou_compat, standalone

release_id, wheel_version = sys.argv[1], sys.argv[2]
assert version.PRODUCTION_REVISION == release_id, version.PRODUCTION_REVISION
assert version.WHEEL_VERSION == wheel_version, version.WHEEL_VERSION
assert version.AUTHORITY == 0, version.AUTHORITY
assert "site-packages" in dual_coin_fabric.__file__, dual_coin_fabric.__file__
assert "site-packages" in historical_coin_iou_compat.__file__, historical_coin_iou_compat.__file__

with tempfile.TemporaryDirectory() as td:
    with standalone.local_runtime(Path(td), dual_coin_fabric.ADMIN_TOKEN) as (_c, closet, _l):
        eng = dual_coin_fabric.DualCoinInvestigation(closet, "L01")
        assert getattr(eng, "coin_enabled", False) is False, "COIN Fabric must stay disabled by default!"
print("PI5_RC_R003_ACCEPTANCE_OK:", version.PRODUCTION_REVISION, version.WHEEL_VERSION, dual_coin_fabric.__file__)
PYACC
)
echo "Safe offline installation and disposable acceptance check succeeded for ${RELEASE_ID} at ${INSTALL_ROOT}."
