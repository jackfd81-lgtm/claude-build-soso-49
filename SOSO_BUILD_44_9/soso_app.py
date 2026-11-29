#!/usr/bin/env python3
"""Thin compatibility adapter for historical soso_app.py entry point (Stabilization 004).

Delegates directly to Build 44.9's live runtime (ProductionRuntime and
contract.unified_lifecycle.run_behavioral_handshake) without duplicating
cognition, governance, or memory stores.
"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import signal
import sys
from typing import Any

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from build040_runtime.production_app import ProductionRuntime
from contract.unified_lifecycle import run_behavioral_handshake


def execute_handshake(state_dir: Path, *, inject_fault: str | None = None) -> dict[str, Any]:
    """Run the 14-unit behavioral handshake and live ProductionRuntime doctor check."""
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    with ProductionRuntime.open(
        state_dir=state_dir / "runtime_state",
        mode="test",
        provider_mode="offline_deterministic",
    ) as rt:
        doc = rt.doctor()
    res = run_behavioral_handshake(state_dir / "lifecycle_state", inject_fault=inject_fault)
    res["production_runtime_doctor"] = {
        "ok": doc["ok"],
        "registry_slots": doc["registry_slots"],
        "governance_attached": doc["governance_attached"],
        "journal_valid": doc["journal_valid"],
        "authority": 0,
    }
    if not doc["ok"]:
        res["lifecycle_state"] = "FAILED"
        res["handshake_status"] = "FAILED"
    return res


def _serve_http(host: str, port: int, state_dir: Path) -> int:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/v1/handshake", "/handshake", "/health"):
                payload = execute_handshake(state_dir)
                body = json.dumps(payload, sort_keys=True).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, fmt: str, *args: Any) -> None:  # silence stderr noise
            return

    server = ThreadingHTTPServer((host, port), _Handler)

    def _handle_sigterm(signum: int, frame: Any) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _handle_sigterm)
    try:
        server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="soso_app.py", description="SoSo Build 44.9 compatibility adapter")
    ap.add_argument("--mode", choices=("cli", "http", "status", "run"), default="cli")
    ap.add_argument("--state-dir", type=Path, required=True)
    ap.add_argument("--handshake", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--inject-fault", default=None)
    args = ap.parse_args(argv)

    if args.mode == "http":
        return _serve_http(args.host, args.port, args.state_dir)

    res = execute_handshake(args.state_dir, inject_fault=args.inject_fault)
    print(json.dumps(res, sort_keys=True))
    return 0 if res["handshake_status"] == "ALL_UNITS_COHERENT" else 1


if __name__ == "__main__":
    raise SystemExit(main())
