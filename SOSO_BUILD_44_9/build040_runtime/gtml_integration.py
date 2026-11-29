"""GTML Semantic Integration & Conservation Layer for Build 44.9.

Wraps the recovered executable GTML v0.2 kernel (realcog.gtml_kernel) and
enforces Build 44.9 semantic-conservation invariants:
- 3+1 kernel (NODE, STATEMENT, LITERAL, RECORD) and 5 closures
  (BIND, GROUP, RELATE, ASSERT, INVESTIGATE).
- Strict separation of event_time vs knowledge_time / ingestion_time; NEVER
  substitutes placeholder dates (e.g. 2026-01-01) for unknown event time.
- Orthogonal axes preserved without collapsing UNKNOWN, ABSENT, MISSING,
  NOT_AVAILABLE, NOT_PERFORMED, or NOT_DETECTED.
- Blocks semantic-conservation violations:
    * association -> causality promotion
    * prediction -> observation promotion
    * memory -> independent_evidence promotion
- Preserves unresolved GTML/TOK/COIN boundary disclosures honestly.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from realcog.gtml_kernel import gtml_core, gtml_grammar, gtml_quantity

KERNEL_ENTITY_TYPES = ("NODE", "STATEMENT", "LITERAL", "RECORD")
CLOSURE_OPERATORS = ("BIND", "GROUP", "RELATE", "ASSERT", "INVESTIGATE")

ORTHOGONAL_NON_EQUIVALENT_STATES = frozenset({
    "UNKNOWN",
    "ABSENT",
    "MISSING",
    "NOT_AVAILABLE",
    "NOT_PERFORMED",
    "NOT_DETECTED",
})

ORTHOGONAL_AXES = (
    "epistemic",
    "availability",
    "execution",
    "detection",
    "review",
    "disposition",
    "knowledge",
    "provenance",
    "authority",
)

FORBIDDEN_PROMOTIONS = (
    ("ASSOCIATION", "CAUSALITY"),
    ("PREDICTION", "OBSERVATION"),
    ("MEMORY", "INDEPENDENT_EVIDENCE"),
)

PLACEHOLDER_DATE_SENTINELS = ("2026-01-01", "1970-01-01")


class GTMLSemanticConservationError(ValueError):
    """Raised when an operation attempts a forbidden semantic promotion or collapse."""


class GTMLSemanticProcessor:
    """Native Build 44.9 GTML parser, validator, and semantic-conservation guard."""

    def __init__(self) -> None:
        self.boundaries_status = {
            "gtml_kernel_integrated": True,
            "gtml_full_language_qualified": False,
            "gtml_tok_coin_boundaries_unresolved": True,
            "gate1_status": "HOLD",
        }

    def parse_and_lower(self, gtml_text: str) -> dict[str, Any]:
        """Parse GTML surface text through the recovered grammar and core validator."""
        ast = gtml_grammar.parse_native(gtml_text)
        obj = gtml_grammar.compile_native(ast)
        gtml_core.validate(obj)
        roundtrip_text = gtml_grammar.render_native(ast)
        return {
            "ast": ast,
            "object": obj,
            "roundtrip": roundtrip_text,
            "authority": 0,
            "valid": True,
        }

    def build_temporal_record(
        self,
        *,
        record_id: str,
        subject: str,
        predicate: str,
        value: Any,
        event_time: str | None,
        knowledge_time: str | None = None,
        ingestion_time: str | None = None,
        axes: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Construct a GTML RECORD preserving event_time vs knowledge/ingestion time."""
        if event_time is not None:
            for sentinel in PLACEHOLDER_DATE_SENTINELS:
                if str(event_time).startswith(sentinel):
                    raise GTMLSemanticConservationError(
                        f"Placeholder date '{sentinel}' forbidden for unknown event_time; pass None to record UNKNOWN"
                    )

        now_iso = datetime.now(timezone.utc).isoformat()
        resolved_event_time = event_time if event_time is not None else "UNKNOWN"
        resolved_knowledge_time = knowledge_time or now_iso
        resolved_ingestion_time = ingestion_time or now_iso

        default_axes = {
            "epistemic": "UNKNOWN",
            "availability": "AVAILABLE" if value is not None else "NOT_AVAILABLE",
            "execution": "NOT_PERFORMED",
            "detection": "NOT_DETECTED",
            "review": "PENDING",
            "disposition": "OPEN",
            "knowledge": "RECORDED",
            "provenance": "UNVERIFIED",
            "authority": "ZERO",
        }
        if axes:
            for k, v in axes.items():
                if k not in ORTHOGONAL_AXES:
                    raise GTMLSemanticConservationError(f"Unknown orthogonal axis: {k}")
                default_axes[k] = v

        return {
            "kernel_type": "RECORD",
            "record_id": record_id,
            "subject": subject,
            "predicate": predicate,
            "value": value,
            "event_time": resolved_event_time,
            "event_time_known": event_time is not None,
            "knowledge_time": resolved_knowledge_time,
            "ingestion_time": resolved_ingestion_time,
            "axes": default_axes,
            "authority": 0,
        }

    def check_promotion(self, source_kind: str, target_kind: str) -> dict[str, Any]:
        """Enforce semantic-conservation rules against forbidden epistemic promotions."""
        s = source_kind.strip().upper()
        t = target_kind.strip().upper()
        if (s, t) in FORBIDDEN_PROMOTIONS:
            return {
                "permitted": False,
                "source_kind": s,
                "target_kind": t,
                "reason": f"forbidden_semantic_promotion:{s}->{t}",
                "authority": 0,
            }
        return {
            "permitted": True,
            "source_kind": s,
            "target_kind": t,
            "reason": "promotion_allowed",
            "authority": 0,
        }

    def check_state_equivalence(self, state_a: str, state_b: str) -> dict[str, Any]:
        """Verify distinct non-equivalent epistemic/availability states are never collapsed."""
        a = state_a.strip().upper()
        b = state_b.strip().upper()
        if a == b:
            return {"equivalent": True, "state_a": a, "state_b": b}
        if a in ORTHOGONAL_NON_EQUIVALENT_STATES and b in ORTHOGONAL_NON_EQUIVALENT_STATES:
            return {
                "equivalent": False,
                "state_a": a,
                "state_b": b,
                "reason": "orthogonal_non_equivalent_states_must_not_collapse",
            }
        return {"equivalent": False, "state_a": a, "state_b": b}

    def evaluate_quantity(self, value: float, unit: str) -> dict[str, Any]:
        """Use recovered gtml_quantity module for unit-safe quantity representation."""
        q = gtml_quantity.Quantity(gtml_quantity.D(str(value)), unit)
        return {"value": str(q.value), "unit": q.unit, "canonical": gtml_quantity.canonical(q), "authority": 0}

    def summary(self) -> dict[str, Any]:
        return {
            "kernel_entity_types": list(KERNEL_ENTITY_TYPES),
            "closure_operators": list(CLOSURE_OPERATORS),
            "orthogonal_axes": list(ORTHOGONAL_AXES),
            "forbidden_promotions": [f"{a}->{b}" for a, b in FORBIDDEN_PROMOTIONS],
            "boundaries": dict(self.boundaries_status),
            "authority": 0,
        }
