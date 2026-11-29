#!/usr/bin/env python3
# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Gemini's Build 44.9 — Corrective Release R002 | Date: 2026-11-28 | Document Type: Muse Test Harness | Authority: ZERO
"""Standalone Muse (Bathsheba) quickstart harness for Gemini's Build 44.9 — Corrective Release R002.

Corrected under G449-D005 / G449-D007:
  - Evaluates the canonical TrustedSuitService response contract (status + outcome_class + code).
  - Never counts runtime ERROR responses or unrelated exceptions as successful security enforcement.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

try:
    import build040_runtime as _b40_check  # noqa: F401
except ImportError:
    _root = Path(__file__).resolve().parent.parent
    if str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

from build040_runtime.suit_trust_service import (
    OUTCOME_DENIED,
    OUTCOME_SUCCESS,
    MuseAgentClient,
    TrustedSuitService,
)


def main() -> int:
    op_id = "operator-muse-test"
    op_secret = "muse-harness-operator-secret-0001"
    with tempfile.TemporaryDirectory() as tmp:
        with TrustedSuitService(Path(tmp) / "suit_state", operator_tokens={op_id: op_secret}) as svc:
            grant = svc.grant_store.issue_grant(
                operator_id=op_id,
                operator_token=op_secret,
                agent_id="L01",
                profile_id="examination",
                allowed_block_ids=list(range(64)),
                ttl_s=120.0,
            )
            client = MuseAgentClient(svc.socket_path, grant["session_token"])
            ping_res = client.ping()
            inv_res = client.run_investigation(
                "MUSE-SMOKE-01",
                goal="Determine the state of relay_muse_smoke.",
                observations=[{
                    "subject": "relay_muse_smoke",
                    "predicate": "state",
                    "value": "closed",
                    "event": "2026-11-27T12:00:00Z",
                    "source": "muse_sensor",
                }],
            )
            forged_client = MuseAgentClient(svc.socket_path, "soso_tok_forged_invalid_00000")
            forged_resp = forged_client.memory_read("BIG49", 0)
            forged_rejected = (
                forged_resp.get("status") == "DENIED"
                and forged_resp.get("outcome_class") == OUTCOME_DENIED
                and forged_resp.get("code") in ("AUTH_FAILED", "INVALID_TOKEN")
            )

            ok = (
                ping_res.get("status") == "OK"
                and ping_res.get("outcome_class") == OUTCOME_SUCCESS
                and inv_res.get("status") == "OK"
                and inv_res.get("decision", {}).get("status") == "SUPPORTED"
                and forged_rejected
            )

            print(json.dumps({
                "ping": ping_res,
                "investigation_status": inv_res.get("decision", {}).get("status"),
                "investigation_answer": inv_res.get("decision", {}).get("answer"),
                "forged_response_status": forged_resp.get("status"),
                "forged_response_outcome_class": forged_resp.get("outcome_class"),
                "forged_response_code": forged_resp.get("code"),
                "forged_token_rejected": forged_rejected,
                "quickstart_passed": ok,
                "authority": 0,
            }, indent=2))
            return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
