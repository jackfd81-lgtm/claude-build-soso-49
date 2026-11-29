"""Duck-typed PRECISION_RUNNER interfaces backed by RealExamSuitAdapter and native 98-slot operations."""
from __future__ import annotations

import json
import os
import tempfile
from typing import Any

from build040_runtime.exam_suit_adapter import RealExamSuitAdapter
from contract.functions025 import OPERATIONS

ANCHOR_YEAR_OFFSET = 3000


def anchor_year_iso(anchor_text: str) -> str:
    """Convert anchor year text (including BCE) to an ISO-8601 timestamp using offset 3000."""
    part = anchor_text.split(",")[-1].strip()
    num_str, era = part.split()
    year = int(num_str)
    signed = -year if era.upper() == "BCE" else year
    shifted = signed + ANCHOR_YEAR_OFFSET
    if not 1 <= shifted <= 9999:
        raise ValueError(f"anchor year out of supported range: {anchor_text}")
    return f"{shifted:04d}-01-01T00:00:00+00:00"


class PrecisionSuitAdapter:
    """Duck-typed Suit interface for PRECISION_RUNNER.py backed by RealExamSuitAdapter."""

    def __init__(self, workdir: str | None = None) -> None:
        schema = None
        schema_path = os.environ.get("SOSO_GOV_SCHEMA")
        if schema_path and os.path.exists(schema_path):
            with open(schema_path, encoding="utf-8") as fh:
                schema = json.load(fh)
        self._real = RealExamSuitAdapter(schema)
        self._workdir = workdir or tempfile.mkdtemp(prefix="precision_suit_")
        self._real.reset(self._workdir)

    def close(self) -> None:
        self._real.close()

    def transition(self, principal: str, to_state: str) -> dict[str, Any]:
        return self._real.transition(principal, to_state)

    def authorize(self, principal: str, operation: str, capability: str) -> dict[str, Any]:
        return self._real.authorize(principal, operation, capability)

    def model_call(self, principal: str, descriptor: dict[str, Any]) -> dict[str, Any]:
        return self._real.model_call(principal, descriptor)

    def journal_path(self) -> str:
        return self._real.journal_path()

    def current_state(self) -> str:
        return self._real.current_state()


class PrecisionUnavailableProvider:
    """Honest provider descriptor when no live LLM API is available."""

    def describe(self) -> dict[str, Any]:
        return {
            "provider": "NONE_AVAILABLE_SANDBOX",
            "live": False,
            "fallback_used": True,
            "model_id": "",
            "reason": "LIVE_MODEL_NOT_AVAILABLE",
        }

    def generate(self, request: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("LIVE_MODEL_NOT_AVAILABLE: no live model endpoint or API key configured")


class PrecisionNativeHooks:
    """Duck-typed NativeHooks wrapping OPERATIONS['L22'] and Suit memory tracking."""

    def __init__(self) -> None:
        self._functions_executed: list[str] = []
        self._handoffs: list[dict[str, Any]] = []
        self._memory_ops: list[dict[str, Any]] = []
        self._l22 = OPERATIONS["L22"]

    def on_run_start(self, contract: dict[str, Any], anchors: list[dict[str, Any]]) -> None:
        self._functions_executed.append("L22")
        rows = [{"position": a["position"], "event": anchor_year_iso(a["text"])} for a in anchors]
        l22_res = self._l22(rows)
        self._handoffs.append({"stage": "on_run_start", "function": "L22", "result": l22_res})
        for idx, anchor in enumerate(anchors):
            self._memory_ops.append({
                "store": "SMALL49",
                "address": idx,
                "op": "anchor_ref_pinned",
                "position": anchor["position"],
            })

    def on_gap_request(self, gap_index: int, earlier: str, later: str) -> dict[str, Any]:
        self._functions_executed.append("L22")
        rows = [
            {"label": "earlier", "event": anchor_year_iso(earlier)},
            {"label": "later", "event": anchor_year_iso(later)},
        ]
        l22_res = self._l22(rows)
        self._handoffs.append({"stage": "on_gap_request", "gap": gap_index, "function": "L22", "result": l22_res})
        return {"l22_window": l22_res}

    def on_gap_accepted(self, gap_index: int, lines: dict[int, str]) -> None:
        self._memory_ops.append({"store": "BIG49", "gap": gap_index, "op": "gap_accepted", "count": len(lines)})

    def on_gap_unresolved(self, gap_index: int, reason: str) -> None:
        self._memory_ops.append({"store": "BIG49", "gap": gap_index, "op": "gap_unresolved", "reason": reason})

    def final_consistency_pass(self, accepted: dict[int, str], flags: list[Any]) -> dict[int, str]:
        return {}

    def evidence(self) -> dict[str, Any]:
        return {
            "functions_executed": sorted(set(self._functions_executed)),
            "handoffs": self._handoffs,
            "memory_operations": self._memory_ops,
            "isolation_classification": "INSTRUCTION_BLIND",
        }
