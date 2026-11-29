#!/usr/bin/env python3
"""Thin compatibility adapter for historical realcog_cli.py entry point (Stabilization 004).

Delegates directly to Build 44.9's live runtime (ProductionRuntime and
contract.unified_lifecycle.run_behavioral_handshake) without duplicating
cognition, governance, or memory stores.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from soso_app import execute_handshake


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="realcog_cli.py", description="RealCog Build 44.9 compatibility adapter")
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("command", choices=("handshake", "status"), default="handshake", nargs="?")
    args = ap.parse_args(argv)

    res = execute_handshake(args.data_dir)
    print(json.dumps(res, sort_keys=True))
    return 0 if res["handshake_status"] == "ALL_UNITS_COHERENT" else 1


if __name__ == "__main__":
    raise SystemExit(main())
