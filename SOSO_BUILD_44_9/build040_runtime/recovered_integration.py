"""Recovered historical integration bridges for Build 44.9 (PH6-B449-MASTER-INTEGRATION-002).

Preserves the 98-slot registry, 2,208 memory addresses, HOT/WARM/COOL, and Authority ZERO.
Enforces strict progressive tiers {7, 14, 28, 49}, durable pathway memory, and causal step execution.
"""
from __future__ import annotations

from typing import Any

from build040_runtime.ph6_49_reference import (
    AUTHORITY as REF_AUTHORITY,
    CognitiveState,
    NOT_AUTHORIZED,
    Registry49,
    STUB_LAYERS,
)

PROGRESSIVE_TIERS: tuple[int, ...] = (7, 14, 28, 49)
PATHWAY_MEMORY_FAMILY = "SMALL49"
PATHWAY_MEMORY_ADDRESS = 600

HISTORICAL_TO_MODERN_CONTRACT_MAP: dict[str, dict[str, Any]] = {
    "L01": {"historical_name": "observe", "modern_slot": "L03", "note": "Observation shape validation"},
    "L07": {"historical_name": "observation_gate", "modern_slot": "L31", "note": "Observation readiness gate"},
    "L12": {"historical_name": "ambiguity_scan", "modern_slot": "L04", "note": "Unresolved subject/entity scan"},
    "L22": {"historical_name": "order_events", "modern_slot": "L22", "note": "Timezone-aware ISO-8601 temporal ordering"},
    "L23": {"historical_name": "state_compare", "modern_slot": "L18", "note": "Same-time conflict vs consecutive-time transition"},
    "L36": {"historical_name": "uncertainty_audit", "modern_slot": "U16", "note": "Flags PREDICTED/UNRESOLVED facts"},
    "L37": {"historical_name": "conflict_audit", "modern_slot": "L18", "note": "Flags same-time value conflicts"},
    "L48": {"historical_name": "record_proposal", "modern_slot": "U14", "note": "Canonical SHA-256 advisory proposal digest"},
}


def _next_tier(tier: int) -> int:
    for t in PROGRESSIVE_TIERS:
        if t > tier:
            return t
    return PROGRESSIVE_TIERS[-1]


class CognitiveSelectionBridge:
    """Task-dependent selection with strict {7, 14, 28, 49} tiers and durable memory persistence."""

    def __init__(self) -> None:
        self._pathway_memory: list[dict[str, Any]] = []
        self._ref_engine = Registry49()

    def load_durable_pathways(self, runtime: Any) -> list[dict[str, Any]]:
        res = runtime.read_memory(PATHWAY_MEMORY_FAMILY, PATHWAY_MEMORY_ADDRESS)
        if res.get("validated") and isinstance(res.get("payload"), dict):
            stored = res["payload"].get("pathways")
            if isinstance(stored, list):
                return list(stored)
        return list(self._pathway_memory)

    def select_and_evaluate(
        self,
        *,
        task_id: str,
        observations: list[dict[str, Any]],
        evidence_confidence: float = 1.0,
        unavailable_functions: set[str] | None = None,
        max_escalations: int = 1,
        runtime: Any = None,
    ) -> dict[str, Any]:
        unavail = set(unavailable_functions or ())
        has_temporal = any(isinstance(o, dict) and o.get("event_time") for o in observations)
        has_conflict_risk = len(observations) > 1
        tier = 28 if (has_temporal and has_conflict_risk) else (14 if observations else 7)

        escalations = 0
        reconsidered = False
        if evidence_confidence < 0.7 and escalations < max_escalations and tier < 49:
            escalations += 1
            reconsidered = True
            tier = _next_tier(tier)

        assert tier in PROGRESSIVE_TIERS
        candidate_layers = [f"L{i:02d}" for i in range(1, tier + 1)]
        selected_layers = [lid for lid in candidate_layers if lid not in unavail]
        skipped_unavailable = sorted(set(candidate_layers) & unavail)

        ref_summary: dict[str, Any] = {"executed": False, "authority": REF_AUTHORITY, "execution_status": NOT_AUTHORIZED}
        norm_obs = []
        for idx, o in enumerate(observations):
            if isinstance(o, dict):
                norm_obs.append({
                    "id": o.get("id", f"{task_id}-obs-{idx}"),
                    "subject": o.get("subject", task_id),
                    "predicate": o.get("predicate", "observed"),
                    "value": o.get("value", str(o)),
                    "event_time": o.get("event_time"),
                    "source_ref": o.get("source_ref", o.get("source", "operator")),
                    "status": o.get("status", "OBSERVED"),
                })
        if norm_obs:
            st = CognitiveState(observations=norm_obs)
            self._ref_engine.run(st, selected=selected_layers)
            stubs_run = sorted(lid for lid in st.layer_results if lid in STUB_LAYERS)
            ref_summary = {
                "executed": True,
                "authority": st.authority,
                "execution_status": st.execution_status,
                "transitions": len(st.transitions),
                "conflicts": len(st.conflicts),
                "stub_layers_executed": stubs_run,
                "note": "Stub layers produce placeholder output only and are not counted as working cognition.",
            }

        pathway_record = {
            "task_id": task_id,
            "tier": tier,
            "selected_count": len(selected_layers),
            "skipped_unavailable": skipped_unavailable,
            "reconsidered": reconsidered,
            "escalations": escalations,
            "simulated_router_only": False,
        }
        self._pathway_memory.append(pathway_record)

        persisted = False
        if runtime is not None:
            existing = self.load_durable_pathways(runtime)
            existing.append(pathway_record)
            w = runtime.write_memory(
                PATHWAY_MEMORY_FAMILY,
                PATHWAY_MEMORY_ADDRESS,
                {"pathways": existing[-32:], "specificity": 1},
            )
            persisted = w.get("decision") == "ALLOW"

        return {
            **pathway_record,
            "persisted_to_memory": persisted,
            "reference_contract_check": ref_summary,
        }

    def pathway_history(self) -> list[dict[str, Any]]:
        return list(self._pathway_memory)


class ProceduralTransferBridge:
    """MAC-002 procedural transfer where stored steps causally control execution and invalid procedures are rejected."""

    DEFAULT_PROCEDURE: tuple[str, ...] = (
        "identify_symptoms",
        "preserve_competing_hypotheses",
        "request_discriminating_measurement",
        "validate_outcome",
    )

    REQUIRED_STEPS = frozenset({
        "preserve_competing_hypotheses",
        "request_discriminating_measurement",
        "validate_outcome",
    })

    def __init__(self) -> None:
        self._procedures: dict[str, tuple[str, ...]] = {"diagnostic_default": self.DEFAULT_PROCEDURE}

    def register_procedure(self, name: str, steps: list[str] | tuple[str, ...]) -> None:
        self._procedures[name] = tuple(steps)

    def apply_procedure_to_unseen_case(
        self,
        *,
        procedure_name: str,
        target_domain: str,
        candidate_hypotheses: dict[str, dict[str, Any]],
        discriminating_feature: str,
        expected_value: Any,
    ) -> dict[str, Any]:
        if procedure_name not in self._procedures:
            return {
                "procedure_name": procedure_name,
                "target_domain": target_domain,
                "copied_historical_answer": False,
                "reused_procedure": [],
                "executed_steps": [],
                "disposition": "REJECTED",
                "reason": f"UNKNOWN_PROCEDURE: {procedure_name!r}",
                "validated": False,
                "authority": 0,
            }
        steps = self._procedures[procedure_name]
        if not steps:
            return {
                "procedure_name": procedure_name,
                "target_domain": target_domain,
                "copied_historical_answer": False,
                "reused_procedure": [],
                "executed_steps": [],
                "disposition": "REJECTED",
                "reason": f"EMPTY_PROCEDURE: {procedure_name!r}",
                "validated": False,
                "authority": 0,
            }

        # Stored steps actually control execution state transitions
        executed_steps: list[str] = []
        pool: dict[str, dict[str, Any]] = {}
        surviving: list[str] = []
        validated = False

        for step in steps:
            executed_steps.append(step)
            if step == "identify_symptoms":
                continue
            if step == "preserve_competing_hypotheses":
                pool = dict(candidate_hypotheses)
            elif step == "request_discriminating_measurement":
                if pool:
                    surviving = [
                        hid for hid, attrs in pool.items()
                        if attrs.get(discriminating_feature) == expected_value
                    ]
            elif step == "validate_outcome":
                validated = len(surviving) == 1

        if not self.REQUIRED_STEPS.issubset(set(executed_steps)):
            return {
                "procedure_name": procedure_name,
                "target_domain": target_domain,
                "copied_historical_answer": False,
                "reused_procedure": list(steps),
                "executed_steps": executed_steps,
                "disposition": "ABSTAIN",
                "reason": "INCOMPLETE_PROCEDURE_STEPS",
                "validated": False,
                "authority": 0,
            }

        return {
            "procedure_name": procedure_name,
            "target_domain": target_domain,
            "copied_historical_answer": False,
            "reused_procedure": list(steps),
            "executed_steps": executed_steps,
            "competing_hypotheses_preserved": len(pool),
            "surviving_hypotheses": surviving,
            "disposition": "RESOLVE" if validated else "ABSTAIN",
            "validated": validated,
            "authority": 0,
            "note": "Procedural reuse only; MAC-002 historical arms both scored 13/13 with 7 engine ops.",
        }
