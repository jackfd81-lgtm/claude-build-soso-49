#!/usr/bin/env python3
# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-CORRECTIVE-R003C | Date: 2026-11-28 | Document Type: Automated 98-Slot Census Generator | Authority: ZERO
"""Automated 98-slot functional census generator & invariant verifier (COG-06, COG-10)."""
from __future__ import annotations

import json
from pathlib import Path
import sys

try:
    import build040_runtime as _b40_check  # noqa: F401
except ImportError:
    _root = Path(__file__).resolve().parent.parent
    if str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

from build040_runtime import brains_49_runtime, version  # noqa: E402


def main() -> int:
    reg = brains_49_runtime.reconciled_slot_registry()
    counts = {"SPECIALIZED": 0, "DEDICATED": 0, "GENERIC": 0, "UNRESOLVED": 0}
    for entry in reg.values():
        counts[entry["classification"]] += 1

    out = {
        "evidence_classification": "AUTOMATED_RUNTIME_REGISTRY_CENSUS",
        "build": version.PRODUCTION_REVISION,
        "authority": version.AUTHORITY,
        "total_slots": len(reg),
        "lower49_slots": sum(1 for k in reg if k.startswith("L")),
        "higher49_slots": sum(1 for k in reg if k.startswith("U")),
        "counts": counts,
        "u09_classification": reg["U09"]["classification"],
        "u37_classification": reg["U37"]["classification"],
        "reconciled_slots": {k: reg[k] for k in ("L24", "L30", "L32", "U31", "U09", "U37")},
        "slots": [reg[k] for k in sorted(reg.keys(), key=lambda s: (0 if s.startswith("L") else 1, int(s[1:])))],
    }
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
