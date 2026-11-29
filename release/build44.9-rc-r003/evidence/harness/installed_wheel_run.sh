#!/usr/bin/env bash
# Installed-wheel test harness. usage: installed_wheel_run.sh <WHEEL> <SOURCE_TREE> <OUT_DIR>
set -euo pipefail
WHEEL="$1"; SRC="$2"; OUT="$3"
mkdir -p "$OUT"; VENV="$OUT/venv"; RUN="$OUT/run"
python3 -m venv "$VENV" > "$OUT/00_venv.log" 2>&1
"$VENV/bin/pip" install --no-index --no-deps "$WHEEL" > "$OUT/01_pip_install.log" 2>&1
mkdir -p "$RUN"; for d in tests fixtures schemas scripts; do cp -a "$SRC/$d" "$RUN/$d"; done
find "$RUN" -name __pycache__ -prune -exec rm -rf {} +
cd "$RUN"
"$VENV/bin/python" -E -s - > "$OUT/02_import_provenance.txt" 2>&1 <<'PY'
import importlib, hashlib, json, sys
mods = ["build040_runtime", "build040_runtime.investigation", "build040_runtime.dual_coin_fabric",
        "build040_runtime.historical_coin_iou_compat", "contract.functions025", "contract.historical_cognitive_ops",
        "contract.sab_metacognition", "crampu", "soso_app", "verify_build44_9"]
out = {}
for m in mods:
    f = importlib.import_module(m).__file__
    out[m] = {"file": f, "site_packages": "site-packages" in f, "sha256": hashlib.sha256(open(f, "rb").read()).hexdigest()}
from build040_runtime import version
out["_version"] = {k: getattr(version, k) for k in ("PRODUCTION_REVISION", "WHEEL_VERSION", "MANIFEST_IDENTITY", "AUTHORITY")}
print(json.dumps(out, indent=1)); assert all(v["site_packages"] for k, v in out.items() if not k.startswith("_"))
PY
ACTIVE="tests.test_sigkill_process_crash_restart tests.test_dual_coin_historical_qual_r002 tests.test_dual_coin_historical_qual_r001 tests.test_historical_coin_iou_compat tests.test_dual_coin_fabric_r002 tests.test_b3_family_adapters_r002 tests.test_dcf004c_reconciled_closing_gate tests.test_native_l42_u42_closing_gate"
set +e
"$VENV/bin/python" -E -s -m unittest -v $ACTIVE > "$OUT/10_active_coin_iou_suites.log" 2>&1; echo "active exit=$?" >> "$OUT/exit_codes.txt"
SUITE=$("$VENV/bin/python" -E -s - <<'PY'
import ast, verify_build44_9 as v, inspect
src = inspect.getsource(v.main); t = ast.parse(src)
for n in ast.walk(t):
    if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "suite_names":
        print(" ".join(ast.literal_eval(n.value)))
PY
)
"$VENV/bin/python" -E -s -m unittest -v $SUITE > "$OUT/11_verify_suite_installed.log" 2>&1; echo "verify_suite exit=$?" >> "$OUT/exit_codes.txt"
"$VENV/bin/python" -E -s -m unittest -v tests.test_build43 tests.test_stage_a_negative_controls tests.test_r003_corrective > "$OUT/12_build43_negctl_r003_installed.log" 2>&1; echo "build43_negctl_r003 exit=$?" >> "$OUT/exit_codes.txt"
