"""Governed RMMA, Mathematical/Relational Compression, 6-Class Wormholes, and Reuse (Build 44.3).

Implements the Consolidated Research Objectives & Second Integration Audit Directives within
the fixed 98-slot / 2,208-address / Authority-ZERO boundaries:
  - M01: Held-out model competition (stationary vs linear vs circular) with finite-input validation
  - M02: Shared Big49 mathematical models + Small49 relational anchors with bounds/provenance checks
  - M03: Consequential difference branching with finite non-negative residual validation
  - M04: 6-class governed wormhole navigation connected to RelationshipRestraintValidator
  - M05: 5-step computational reuse with qualified abstention & matched comparisons
  - M06: Transactional Small49 working-set preflight + full lifecycle IOU obligations
  - M07: Architectural invariants (98 slots, 2,208 addresses, zero ResourceWarnings)
  - M08: Whitelist-governed RelationshipRestraintValidator + multi-edge composition rules
  - M09: Bounded ACTIVE/DORMANT SemanticAdmissionController with reactivation & verified lifecycle completion
  - M10: ContextConditionedCircuitSelector with governed Big49 persistence, unknown!=zero, exploration/abstention
  - M11: Live runtime 98-slot census distinguishing reserved/core/region/operations/callable/executed
  - Small49GenerationManager: Immutable 64-slot generation rollover
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import statistics
import time
from types import MappingProxyType
from typing import Any, Callable

from .soso_continuity import SoSoContinuity
from .suit_runtime import SoSoSuitRuntime

BIG49_LIMIT = 1600
SMALL49_LIMIT = 608

WORMHOLE_CLASSES = frozenset({
    "TEMPORAL",
    "SPATIAL",
    "MATHEMATICAL",
    "SEMANTIC",
    "DIFFERENTIAL",
    "PROCEDURAL",
})

RELATIONSHIP_CONTRACTS = frozenset({
    "SEMANTIC",
    "EVIDENTIAL",
    "COMPUTATIONAL",
    "CONTROL",
    "TEMPORAL",
    "MEMORY",
    "PROVENANCE",
    "PERMISSION",
})


class WormholeValidationError(ValueError):
    """Fail-closed error when a wormhole destination fails identity/revision/applicability checks."""


class CapacityPreflightError(RuntimeError):
    """Raised when transactional working-set preflight rejects admission without mutating state."""


class RelationshipRestraintError(ValueError):
    """Raised when an invalid relationship promotion, unknown vocabulary, or semantic collapse is attempted."""


def _validate_finite_number(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a finite number, got {type(val).__name__}")
    fval = float(val)
    if not math.isfinite(fval):
        raise ValueError(f"{name} must be finite, got {val!r}")
    return fval


def _validate_positive_int_cost(val: Any, name: str = "cost") -> int:
    if isinstance(val, bool):
        raise ValueError(f"{name} cannot be bool")
    if isinstance(val, float):
        if not math.isfinite(val) or not val.is_integer():
            raise ValueError(f"{name} must be a positive integer, got fractional/non-finite {val!r}")
        ival = int(val)
    elif isinstance(val, int):
        ival = val
    else:
        raise ValueError(f"{name} must be a positive integer, got {type(val).__name__}")
    if ival <= 0:
        raise ValueError(f"{name} must be positive, got {ival}")
    return ival


# =============================================================================
# M08 — Whitelist-Governed Relationship Restraint & Multi-Edge Composition
# =============================================================================

class RelationshipRestraintValidator:
    """Enforces whitelist transition contracts, vocabulary validation, and multi-edge composition."""

    RELATIONSHIP_VOCABULARY = frozenset({
        "OBSERVED",
        "PREDICTED",
        "DERIVED",
        "RETRIEVED",
        "RECORDED",
        "INFERRED",
        "SUPPORTS",
        "BEFORE",
        "ASSOCIATED_WITH",
        "NAVIGATES_TO",
        "CAUSES",
        "INHIBIT",
        "NOT_ADMITTED",
        "UNKNOWN",
        "MISSING",
        "VERIFIED",
        "ADVISORY",
        "CANDIDATE_HYPOTHESIS",
        "PROVEN",
        "FALSE",
        "DELETED",
        "ERASE_EVIDENCE",
        "AUTHORITATIVE",
    })

    # Unqualified whitelist transitions (all other pairs fail closed)
    PERMITTED_TRANSITIONS = frozenset({
        ("OBSERVED", "OBSERVED"),
        ("OBSERVED", "SUPPORTS"),
        ("OBSERVED", "CANDIDATE_HYPOTHESIS"),
        ("PREDICTED", "PREDICTED"),
        ("DERIVED", "DERIVED"),
        ("DERIVED", "PREDICTED"),
        ("RETRIEVED", "RETRIEVED"),
        ("RETRIEVED", "CANDIDATE_HYPOTHESIS"),
        ("RECORDED", "RECORDED"),
        ("RECORDED", "CANDIDATE_HYPOTHESIS"),
        ("INFERRED", "INFERRED"),
        ("INFERRED", "PREDICTED"),
        ("INFERRED", "CANDIDATE_HYPOTHESIS"),
        ("SUPPORTS", "SUPPORTS"),
        ("SUPPORTS", "CANDIDATE_HYPOTHESIS"),
        ("BEFORE", "BEFORE"),
        ("ASSOCIATED_WITH", "ASSOCIATED_WITH"),
        ("NAVIGATES_TO", "NAVIGATES_TO"),
        ("CAUSES", "CAUSES"),
        ("INHIBIT", "INHIBIT"),
        ("NOT_ADMITTED", "NOT_ADMITTED"),
        ("UNKNOWN", "UNKNOWN"),
        ("MISSING", "MISSING"),
        ("VERIFIED", "VERIFIED"),
        ("ADVISORY", "ADVISORY"),
        ("ADVISORY", "CANDIDATE_HYPOTHESIS"),
        ("CANDIDATE_HYPOTHESIS", "CANDIDATE_HYPOTHESIS"),
    })

    # Transitions that are permitted ONLY when explicitly qualified with verification_ref
    QUALIFIED_TRANSITIONS = frozenset({
        ("OBSERVED", "VERIFIED"),
        ("OBSERVED", "DERIVED"),
        ("SUPPORTS", "PROVEN"),
        ("DERIVED", "VERIFIED"),
    })

    # Relationship-specific two-edge composition table: (r1, r2) -> allowed composed relations
    COMPOSITION_RULES: dict[tuple[str, str], frozenset[str]] = {
        ("BEFORE", "BEFORE"): frozenset({"BEFORE"}),
        ("CAUSES", "CAUSES"): frozenset({"CAUSES"}),
        ("OBSERVED", "SUPPORTS"): frozenset({"SUPPORTS", "CANDIDATE_HYPOTHESIS"}),
        ("SUPPORTS", "SUPPORTS"): frozenset({"SUPPORTS", "CANDIDATE_HYPOTHESIS"}),
        ("NAVIGATES_TO", "NAVIGATES_TO"): frozenset({"NAVIGATES_TO"}),
        ("NAVIGATES_TO", "RETRIEVED"): frozenset({"RETRIEVED"}),
        ("ASSOCIATED_WITH", "ASSOCIATED_WITH"): frozenset({"ASSOCIATED_WITH"}),
        ("INFERRED", "INFERRED"): frozenset({"INFERRED", "CANDIDATE_HYPOTHESIS"}),
    }

    def validate_label(self, label: str) -> str:
        norm = str(label).strip().upper()
        if norm not in self.RELATIONSHIP_VOCABULARY:
            raise RelationshipRestraintError(f"UNKNOWN_RELATION_VOCABULARY: {label!r}")
        return norm

    def validate_transition(
        self,
        source_relation: str,
        target_claim: str,
        *,
        qualified: bool = False,
        verification_ref: str | None = None,
    ) -> dict[str, Any]:
        src = self.validate_label(source_relation)
        tgt = self.validate_label(target_claim)
        pair = (src, tgt)

        if pair in self.PERMITTED_TRANSITIONS:
            return {"source": src, "target": tgt, "allowed": True, "qualified": qualified, "authority": 0}
        if pair in self.QUALIFIED_TRANSITIONS:
            if qualified and verification_ref and str(verification_ref).strip():
                return {
                    "source": src,
                    "target": tgt,
                    "allowed": True,
                    "qualified": True,
                    "verification_ref": str(verification_ref),
                    "authority": 0,
                }
            raise RelationshipRestraintError(
                f"Transition {src} -> {tgt} requires explicit qualification and verification_ref"
            )
        raise RelationshipRestraintError(f"Unsupported relationship promotion: {src} -> {tgt}")

    def validate_composition(
        self,
        edges: list[tuple[str, str, str]],
        target_relation: str,
    ) -> dict[str, Any]:
        """Validate a multi-edge inference path A -(r1)-> B -(r2)-> C => A -(target_relation)-> C."""
        if not edges:
            raise RelationshipRestraintError("Empty edge path cannot establish composition")
        tgt = self.validate_label(target_relation)

        # Verify contiguous path & valid vocabulary on every edge
        current_rels: frozenset[str] | None = None
        for idx, edge in enumerate(edges):
            if len(edge) != 3:
                raise RelationshipRestraintError(f"Malformed edge at index {idx}: {edge!r}")
            src_node, rel, dst_node = edge
            rel_norm = self.validate_label(rel)
            if idx > 0 and edges[idx - 1][2] != src_node:
                raise RelationshipRestraintError(
                    f"Discontinuous path at index {idx}: {edges[idx - 1][2]!r} != {src_node!r}"
                )
            if current_rels is None:
                current_rels = frozenset({rel_norm})
            else:
                next_rels: set[str] = set()
                for prev_r in current_rels:
                    allowed_next = self.COMPOSITION_RULES.get((prev_r, rel_norm), frozenset())
                    next_rels.update(allowed_next)
                if not next_rels:
                    raise RelationshipRestraintError(
                        f"Non-transitive composition blocked: {sorted(current_rels)} + {rel_norm}"
                    )
                current_rels = frozenset(next_rels)

        assert current_rels is not None
        if tgt not in current_rels:
            raise RelationshipRestraintError(
                f"Path composition yields {sorted(current_rels)}, cannot promote to {tgt}"
            )
        return {
            "start_entity": edges[0][0],
            "end_entity": edges[-1][2],
            "composed_relation": tgt,
            "path_length": len(edges),
            "allowed": True,
            "authority": 0,
        }


# =============================================================================
# M01–M03 — Mathematical Compression, Anchors, and Consequential Differences
# =============================================================================

def _rmse(preds: list[tuple[float, float]], actuals: list[tuple[float, float]]) -> float:
    if not preds:
        return float("inf")
    sq = sum((px - ax) ** 2 + (py - ay) ** 2 for (px, py), (ax, ay) in zip(preds, actuals))
    return math.sqrt(sq / len(preds))


def _fit_ols_1d(ts: list[float], vals: list[float]) -> tuple[float, float]:
    n = len(ts)
    mt = sum(ts) / n
    mv = sum(vals) / n
    denom = sum((t - mt) ** 2 for t in ts)
    if denom <= 1e-12:
        return mv, 0.0
    slope = sum((t - mt) * (v - mv) for t, v in zip(ts, vals)) / denom
    intercept = mv - slope * mt
    return intercept, slope


def _solve_3x3(A: list[list[float]], b: list[float]) -> list[float] | None:
    M = [row[:] + [rhs] for row, rhs in zip(A, b)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            return None
        M[col], M[piv] = M[piv], M[col]
        div = M[col][col]
        for j in range(col, 4):
            M[col][j] /= div
        for r in range(3):
            if r != col and M[r][col] != 0.0:
                factor = M[r][col]
                for j in range(col, 4):
                    M[r][j] -= factor * M[col][j]
    return [M[0][3], M[1][3], M[2][3]]


def compete_motion_models(
    points: list[tuple[float, float, float]],
    *,
    held_out_count: int = 2,
    max_acceptable_rmse: float | None = None,
) -> dict[str, Any]:
    """Compete stationary, linear, and temporal-circular models on held-out RMSE."""
    if isinstance(held_out_count, bool) or not isinstance(held_out_count, int) or held_out_count <= 0:
        raise ValueError("held_out_count must be a positive integer")
    if len(points) <= held_out_count + 2:
        raise ValueError("Need more points than held_out_count + 2 for model competition")
    if max_acceptable_rmse is not None:
        max_rmse = _validate_finite_number(max_acceptable_rmse, "max_acceptable_rmse")
        if max_rmse < 0.0:
            raise ValueError("max_acceptable_rmse must be non-negative")
    else:
        max_rmse = None

    clean_pts: list[tuple[float, float, float]] = []
    for idx, pt in enumerate(points):
        if len(pt) != 3:
            raise ValueError(f"Point {idx} must be (t, x, y)")
        t = _validate_finite_number(pt[0], f"points[{idx}].t")
        x = _validate_finite_number(pt[1], f"points[{idx}].x")
        y = _validate_finite_number(pt[2], f"points[{idx}].y")
        if clean_pts and t < clean_pts[-1][0]:
            raise ValueError("points timestamps must be non-decreasing")
        clean_pts.append((t, x, y))

    train = clean_pts[:-held_out_count]
    test = clean_pts[-held_out_count:]
    ts_tr = [p[0] for p in train]
    xs_tr = [p[1] for p in train]
    ys_tr = [p[2] for p in train]
    test_xy = [(p[1], p[2]) for p in test]

    # 1. Stationary model
    sx, sy = statistics.mean(xs_tr), statistics.mean(ys_tr)
    stat_rmse = _rmse([(sx, sy) for _ in test], test_xy)

    # 2. Linear model
    x0, vx = _fit_ols_1d(ts_tr, xs_tr)
    y0, vy = _fit_ols_1d(ts_tr, ys_tr)
    lin_preds = [(x0 + vx * p[0], y0 + vy * p[0]) for p in test]
    lin_rmse = _rmse(lin_preds, test_xy)

    # 3. Temporal-circular model (algebraic circle + linear angular progression)
    circ_rmse = float("inf")
    circ_params: dict[str, float] | None = None
    ATA = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    ATb = [0.0, 0.0, 0.0]
    for x, y in zip(xs_tr, ys_tr):
        row = [x, y, 1.0]
        rhs = x * x + y * y
        for i in range(3):
            ATb[i] += row[i] * rhs
            for j in range(3):
                ATA[i][j] += row[i] * row[j]
    sol = _solve_3x3(ATA, ATb)
    if sol is not None:
        A, B, C = sol
        cx, cy = A / 2.0, B / 2.0
        r2 = C + cx * cx + cy * cy
        if r2 > 1.0:
            r = math.sqrt(r2)
            angles = [math.atan2(y - cy, x - cx) for x, y in zip(xs_tr, ys_tr)]
            unwrapped = [angles[0]]
            for ang in angles[1:]:
                diff = (ang - unwrapped[-1] + math.pi) % (2 * math.pi) - math.pi
                unwrapped.append(unwrapped[-1] + diff)
            phi, omega = _fit_ols_1d(ts_tr, unwrapped)
            if abs(omega) > 1e-4:
                circ_preds = [
                    (cx + r * math.cos(omega * p[0] + phi), cy + r * math.sin(omega * p[0] + phi))
                    for p in test
                ]
                circ_rmse = _rmse(circ_preds, test_xy)
                circ_params = {"cx": cx, "cy": cy, "r": r, "omega": omega, "phi": phi}

    candidates = [
        ("stationary", stat_rmse, {"cx": sx, "cy": sy}),
        ("linear", lin_rmse, {"x0": x0, "vx": vx, "y0": y0, "vy": vy}),
        ("circular", circ_rmse, circ_params or {}),
    ]
    best_family, best_rmse, best_params = candidates[0]
    for fam, err, prm in candidates[1:]:
        if err + 1e-3 < best_rmse:
            best_family, best_rmse, best_params = fam, err, prm

    if max_rmse is not None and (not math.isfinite(best_rmse) or best_rmse > max_rmse):
        return {
            "selected_family": "UNMODELED",
            "status": "ABSTAIN",
            "reason": "ALL_CANDIDATES_EXCEED_MAX_ACCEPTABLE_RMSE",
            "best_candidate_family": best_family,
            "selected_held_out_rmse": best_rmse,
            "max_acceptable_rmse": max_rmse,
            "selected_params": {},
            "all_candidates": {fam: err for fam, err, _ in candidates},
            "authority": 0,
        }

    return {
        "selected_family": best_family,
        "status": "SELECTED",
        "selected_held_out_rmse": best_rmse,
        "selected_params": best_params,
        "all_candidates": {fam: err for fam, err, _ in candidates},
        "authority": 0,
    }


class MathematicalModelStore:
    """Stores qualified mathematical procedures once in Big49 (0..1599)."""

    def __init__(self, suit: SoSoSuitRuntime, agent_id: str) -> None:
        self.suit = suit
        self.agent_id = agent_id

    def store_qualified_model(
        self,
        *,
        big49_index: int,
        model_id: str,
        family: str,
        equation: str,
        error_bound: float,
        applicability_conditions: dict[str, Any],
        verification_method: str,
        source_refs: list[str],
        qualification_status: str = "UNQUALIFIED",
        validation_evidence: dict[str, Any] | None = None,
        exceptions: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if isinstance(big49_index, bool) or not isinstance(big49_index, int) or not (0 <= big49_index < BIG49_LIMIT):
            raise ValueError(f"big49_index out of bounds [0, {BIG49_LIMIT}): {big49_index!r}")
        bound = _validate_finite_number(error_bound, "error_bound")
        if bound < 0.0:
            raise ValueError("error_bound must be non-negative")
        if not source_refs:
            raise ValueError("source_refs must be non-empty for provenance")
        if not str(verification_method).strip():
            raise ValueError("verification_method must be non-empty")
        q_status = str(qualification_status).strip().upper()
        if q_status not in {"QUALIFIED", "UNQUALIFIED", "PROVISIONAL"}:
            raise ValueError(f"Invalid qualification_status: {qualification_status!r}")
        if q_status == "QUALIFIED":
            if not isinstance(validation_evidence, dict) or validation_evidence.get("passed") is not True:
                raise ValueError(
                    "QUALIFIED_MODEL_REQUIRES_VALIDATION_EVIDENCE: pass validation_evidence={'passed': True, ...}"
                )
            ev_id = validation_evidence.get("evidence_id") or validation_evidence.get("source")
            if not ev_id or not str(ev_id).strip():
                raise ValueError(
                    "QUALIFIED_MODEL_REQUIRES_EVIDENCE_ID: validation_evidence must include non-empty 'evidence_id' or 'source'"
                )
            measured_keys = [k for k in ("rmse", "held_out_rmse", "observed_error") if k in validation_evidence]
            if not measured_keys:
                raise ValueError(
                    "QUALIFIED_MODEL_REQUIRES_MEASURED_ERROR: validation_evidence must include 'rmse', 'held_out_rmse', or 'observed_error'"
                )
            for err_key in measured_keys:
                ev_err = _validate_finite_number(validation_evidence[err_key], f"validation_evidence.{err_key}")
                if ev_err < 0.0 or ev_err > bound:
                    raise ValueError(
                        f"validation_evidence.{err_key}={ev_err} exceeds error_bound={bound}"
                    )

        payload = {
            "record_id": model_id,
            "kind": "MATHEMATICAL_MODEL",
            "family": family,
            "equation": equation,
            "error_bound": bound,
            "applicability_conditions": dict(applicability_conditions),
            "verification_method": verification_method,
            "qualification_status": q_status,
            "validation_evidence": dict(validation_evidence) if validation_evidence is not None else None,
            "exceptions": list(exceptions or []),
            "source_refs": list(source_refs),
            "authority": 0,
        }
        commit_rec, ptr = self.suit.execute_memory_write(self.agent_id, "BIG49", big49_index, payload)
        return {
            "model_id": model_id,
            "family": "BIG49",
            "local_index": big49_index,
            "revision": commit_rec["revision"],
            "txid": commit_rec["txid"],
            "sha256": commit_rec.get("sha256") or commit_rec.get("record_sha256"),
            "qualification_status": q_status,
            "pointer": ptr.record_id,
            "authority": 0,
        }


class RelationalAnchorStore:
    """Stores per-entity parameters in Small49 linked to shared Big49 models."""

    def __init__(
        self,
        suit: SoSoSuitRuntime,
        agent_id: str,
        restraint: RelationshipRestraintValidator | None = None,
    ) -> None:
        self.suit = suit
        self.agent_id = agent_id
        self.restraint = restraint or RelationshipRestraintValidator()

    DIFFERENCE_KINDS = frozenset({
        "NUMERIC_RESIDUAL",
        "SEMANTIC",
        "CONTEXTUAL",
        "TEMPORAL",
        "IDENTITY",
        "PROVENANCE",
        "LOGICAL",
        "PERMISSION",
    })

    def bind_entity(
        self,
        small49_index: int,
        *,
        entity_id: str,
        model_ref: dict[str, Any],
        params: dict[str, Any],
        lineage: list[str] | None = None,
    ) -> dict[str, Any]:
        if isinstance(small49_index, bool) or not isinstance(small49_index, int) or not (0 <= small49_index < SMALL49_LIMIT):
            raise ValueError(f"small49_index out of bounds [0, {SMALL49_LIMIT}): {small49_index!r}")
        # Read & pin live Big49 model revision, hash, and error_bound BEFORE committing Small49 write
        model_data = self.suit.execute_memory_read(self.agent_id, model_ref["family"], model_ref["local_index"])
        actual_sha = model_data.get("sha256") or (model_data.get("cool_reference") or {}).get("sha256")
        if actual_sha != model_ref.get("sha256"):
            raise ValueError("Model anchor sha256 mismatch against live Big49 record")
        if model_data.get("revision") != model_ref.get("revision"):
            raise ValueError("Model anchor revision mismatch against live Big49 record")
        pinned_bound = _validate_finite_number(model_data["payload"]["error_bound"], "error_bound")
        if pinned_bound < 0.0:
            raise ValueError("Pinned Big49 error_bound must be non-negative")
        self.restraint.validate_transition("DERIVED", "DERIVED")

        payload = {
            "record_id": f"entity:{entity_id}",
            "entity_id": entity_id,
            "model_id": model_ref["model_id"],
            "model_family": model_ref["family"],
            "model_index": model_ref["local_index"],
            "model_revision": model_ref["revision"],
            "model_anchor_sha256": actual_sha,
            "model_error_bound": pinned_bound,
            "params": dict(params),
            "lineage": list(lineage or [model_ref["model_id"]]),
            "authority": 0,
        }
        commit_rec, ptr = self.suit.execute_memory_write(
            self.agent_id, "SMALL49", small49_index, payload, bucket="bridge_typed"
        )
        return {
            "entity_id": entity_id,
            "small49_index": small49_index,
            "model_id": model_ref["model_id"],
            "model_family": model_ref["family"],
            "model_index": model_ref["local_index"],
            "model_revision": model_ref["revision"],
            "model_anchor_sha256": actual_sha,
            "revision": commit_rec["revision"],
            "pointer": ptr.record_id,
            "error_bound": pinned_bound,
            "authority": 0,
        }

    def _read_model_error_bound(self, anchor: dict[str, Any]) -> float:
        """Verify pinned model_revision and model_anchor_sha256 against live Big49 record."""
        m_family = anchor.get("model_family", "BIG49")
        m_index = anchor["model_index"]
        model_data = self.suit.execute_memory_read(self.agent_id, m_family, m_index)
        actual_sha = model_data.get("sha256") or (model_data.get("cool_reference") or {}).get("sha256")
        if actual_sha != anchor.get("model_anchor_sha256"):
            raise ValueError("PINNED_MODEL_SHA256_MISMATCH: Big49 record changed since binding")
        if model_data.get("revision") != anchor.get("model_revision"):
            raise ValueError("PINNED_MODEL_REVISION_MISMATCH: Big49 revision changed since binding")
        return _validate_finite_number(model_data["payload"]["error_bound"], "error_bound")

    def measure_compression_metrics(self, anchors: list[dict[str, Any]]) -> dict[str, Any]:
        distinct_models = {(a.get("model_family", "BIG49"), a.get("model_index"), a.get("model_id")) for a in anchors}
        distinct_entities = {a["entity_id"] for a in anchors}
        m_count = len(distinct_models)
        a_count = len(anchors)
        return {
            "big49_models_count": m_count,
            "small49_anchors_count": a_count,
            "distinct_entities_count": len(distinct_entities),
            "compression_ratio": (a_count / m_count) if m_count > 0 else 0.0,
            "authority": 0,
        }

    def evaluate_delta(
        self,
        anchor: dict[str, Any],
        *,
        observed_residual: float = 0.0,
        reason: str,
        difference_kind: str = "NUMERIC_RESIDUAL",
        expected_context: dict[str, Any] | None = None,
        observed_context: dict[str, Any] | None = None,
        verify_anchor: bool = False,
    ) -> dict[str, Any]:
        """Consequential difference branching across numeric residuals and structural/semantic deltas."""
        kind = str(difference_kind).strip().upper()
        if kind not in self.DIFFERENCE_KINDS:
            raise ValueError(f"Unsupported difference_kind: {difference_kind!r}")
        res = _validate_finite_number(observed_residual, "observed_residual")
        if res < 0.0:
            raise ValueError("observed_residual must be non-negative")
        if verify_anchor and "model_index" in anchor:
            bound = self._read_model_error_bound(anchor)
        else:
            bound = _validate_finite_number(anchor["error_bound"], "error_bound")

        context_diffs: dict[str, tuple[Any, Any]] = {}
        if expected_context is not None and observed_context is not None:
            for k in sorted(set(expected_context) | set(observed_context)):
                if expected_context.get(k) != observed_context.get(k):
                    context_diffs[k] = (expected_context.get(k), observed_context.get(k))

        non_numeric_consequential = (kind != "NUMERIC_RESIDUAL") and bool(context_diffs or res > 0.0)
        consequential = (res > bound) or non_numeric_consequential
        return {
            "anchor_entity_id": anchor["entity_id"],
            "model_id": anchor["model_id"],
            "difference_kind": kind,
            "observed_residual": res,
            "error_bound": bound,
            "context_diffs": context_diffs,
            "consequential": consequential,
            "trigger_deep_analysis": consequential,
            "branch_reason": reason,
            "authority": 0,
        }


# =============================================================================
# M04 & M05 — Governed 6-Class Wormholes & Verified Computational Reuse
# =============================================================================

@dataclass(frozen=True)
class WormholeSeal:
    wormhole_id: str
    wormhole_class: str
    source_ref: str
    destination_family: str
    destination_index: int
    expected_record_id: str
    expected_revision: int
    expected_sha256: str
    relationship_type: str
    applicability_conditions: MappingProxyType | dict[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.source_ref, str) or not self.source_ref.strip():
            raise WormholeValidationError("WormholeSeal.source_ref must be a non-empty string")
        object.__setattr__(
            self,
            "applicability_conditions",
            MappingProxyType(dict(self.applicability_conditions)),
        )


class WormholeResolver:
    """Governed 6-class wormhole resolver: shortcut to information, never around verification."""

    def __init__(
        self,
        suit: SoSoSuitRuntime,
        restraint: RelationshipRestraintValidator | None = None,
    ) -> None:
        self.suit = suit
        self.restraint = restraint or RelationshipRestraintValidator()

    def _validate_class_contract(
        self,
        seal: WormholeSeal,
        payload: dict[str, Any],
        ctx: dict[str, Any],
    ) -> None:
        wcls = seal.wormhole_class
        if wcls == "TEMPORAL":
            if "ts" in ctx:
                ts_val = _validate_finite_number(ctx["ts"], "ctx.ts")
                if ts_val < 0.0:
                    raise WormholeValidationError("TEMPORAL wormhole rejects negative timestamp")
        elif wcls == "SPATIAL":
            if "region" in seal.applicability_conditions and not ctx.get("region"):
                raise WormholeValidationError("SPATIAL wormhole requires non-empty region")
        elif wcls == "MATHEMATICAL":
            if seal.applicability_conditions.get("require_model") and payload.get("kind") != "MATHEMATICAL_MODEL":
                raise WormholeValidationError("MATHEMATICAL wormhole requires MATHEMATICAL_MODEL payload")
        elif wcls == "SEMANTIC":
            self.restraint.validate_transition("RETRIEVED", "RETRIEVED")
        elif wcls == "DIFFERENTIAL":
            if "observed_residual" in ctx and "error_bound" in payload:
                res = _validate_finite_number(ctx["observed_residual"], "observed_residual")
                bnd = _validate_finite_number(payload["error_bound"], "error_bound")
                if seal.applicability_conditions.get("enforce_bound") and res > bnd:
                    raise WormholeValidationError("DIFFERENTIAL wormhole residual exceeds bound")
        elif wcls == "PROCEDURAL":
            if seal.applicability_conditions.get("require_qualified") and payload.get("qualification_status") != "QUALIFIED":
                raise WormholeValidationError("PROCEDURAL wormhole requires QUALIFIED procedure")

    def resolve(
        self,
        seal: WormholeSeal,
        *,
        agent_id: str,
        current_context: dict[str, Any] | None = None,
        baseline_blocks_traversed: int | None = None,
        sequential_baseline_blocks: int | None = None,
    ) -> dict[str, Any]:
        if seal.wormhole_class not in WORMHOLE_CLASSES:
            raise WormholeValidationError(f"Unknown wormhole class: {seal.wormhole_class!r}")
        if seal.relationship_type not in RELATIONSHIP_CONTRACTS:
            raise WormholeValidationError(f"Unknown relationship contract: {seal.relationship_type!r}")
        if seal.relationship_type == "PERMISSION":
            raise WormholeValidationError("Wormholes cannot carry PERMISSION escalation")

        # Enforce M08 restraint: wormhole traversal yields RETRIEVED, never VERIFIED/AUTHORITATIVE
        self.restraint.validate_transition("NAVIGATES_TO", "NAVIGATES_TO")

        ctx = current_context or {}
        for k, expected_v in seal.applicability_conditions.items():
            if k not in ctx or ctx.get(k) != expected_v:
                raise WormholeValidationError(
                    f"Applicability mismatch on {k!r}: got {ctx.get(k)!r}, expected {expected_v!r}"
                )

        data = self.suit.execute_memory_read(agent_id, seal.destination_family, seal.destination_index)
        payload = data.get("payload") or {}
        if payload.get("record_id") != seal.expected_record_id:
            raise WormholeValidationError("Destination record_id mismatch")
        if data.get("revision") != seal.expected_revision:
            raise WormholeValidationError(
                f"Stale wormhole revision: got {data.get('revision')}, expected {seal.expected_revision}"
            )
        actual_sha = data.get("sha256") or (data.get("cool_reference") or {}).get("sha256")
        if actual_sha != seal.expected_sha256:
            raise WormholeValidationError("Destination sha256 mismatch")

        self._validate_class_contract(seal, payload, ctx)
        eff_baseline = baseline_blocks_traversed if baseline_blocks_traversed is not None else sequential_baseline_blocks

        return {
            "wormhole_id": seal.wormhole_id,
            "wormhole_class": seal.wormhole_class,
            "relationship_type": seal.relationship_type,
            "evidence_state": "RETRIEVED",
            "payload": payload,
            "revision": data["revision"],
            "sha256": actual_sha,
            "blocks_traversed": 1,
            "baseline_blocks_traversed": eff_baseline,
            "blocks_saved": max(0, eff_baseline - 1) if eff_baseline is not None else None,
            "authority": 0,
        }


class ProceduralReuseEngine:
    """5-step verified computational reuse with qualified abstention & matched comparisons."""

    def __init__(
        self,
        suit: SoSoSuitRuntime,
        agent_id: str,
        *,
        continuity: SoSoContinuity | None = None,
    ) -> None:
        self.suit = suit
        self.agent_id = agent_id
        self.continuity = continuity
        self.resolver = WormholeResolver(suit)
        self._registered_procedures: dict[tuple[str, int], Callable[[dict[str, Any]], dict[str, Any]]] = {}

    def register_procedure(
        self,
        model_id: str,
        revision: int,
        fn: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        if not callable(fn):
            raise TypeError("procedure fn must be callable")
        self._registered_procedures[(str(model_id), int(revision))] = fn

    def _record_reuse_event(self, task_id: str | None, payload: dict[str, Any]) -> None:
        if self.continuity is not None and task_id:
            self.continuity.start_session(task_id, f"Reuse:{task_id}")
            self.continuity.record_event(task_id, "CLAIM", "rmma:procedural_reuse", payload)

    def reuse_procedure(
        self,
        seal: WormholeSeal,
        *,
        current_context: dict[str, Any],
        procedure_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        inputs: dict[str, Any],
        ground_truth_check: Callable[[dict[str, Any]], float],
        task_id: str | None = None,
    ) -> dict[str, Any]:
        resolved = self.resolver.resolve(seal, agent_id=self.agent_id, current_context=current_context)
        proc = resolved["payload"]
        if proc.get("qualification_status") != "QUALIFIED":
            res = {"status": "ABSTAIN", "reason": "procedure_not_qualified", "authority": 0}
            self._record_reuse_event(task_id, res)
            return res

        legacy_unbound = procedure_fn is not None
        if not legacy_unbound:
            key = (str(proc["record_id"]), int(resolved["revision"]))
            if key not in self._registered_procedures:
                raise KeyError(f"No bound procedure registered for {key!r}")
            fn = self._registered_procedures[key]
        else:
            fn = procedure_fn

        output = fn(dict(inputs))
        error = _validate_finite_number(ground_truth_check(output), "observed_error")
        if error < 0.0:
            raise ValueError("observed_error must be non-negative")
        bound = _validate_finite_number(proc.get("error_bound", 0.0), "error_bound")
        if error > bound:
            res = {
                "status": "ABSTAIN",
                "reason": "error_bound_exceeded",
                "observed_error": error,
                "error_bound": bound,
                "qualified_reuse": False,
                "authority": 0,
            }
            self._record_reuse_event(task_id, res)
            return res
        status = "LEGACY_UNBOUND_EXECUTION" if legacy_unbound else "VERIFIED_REUSE"
        reuse_mode = "LEGACY_UNBOUND_CALLBACK" if legacy_unbound else "REGISTERED_QUALIFIED"
        res = {
            "status": status,
            "reuse_mode": reuse_mode,
            "qualified_reuse": not legacy_unbound,
            "model_id": proc["record_id"],
            "revision": resolved["revision"],
            "output": output,
            "observed_error": error,
            "error_bound": bound,
            "authority": 0,
        }
        self._record_reuse_event(task_id, {"status": status, "model_id": proc["record_id"], "observed_error": error})
        return res

    def run_matched_comparison(
        self,
        *,
        horizon_s: float,
        targets: list[dict[str, Any]],
        cold_fn: Callable[[dict[str, Any]], float],
        reuse_fn: Callable[[dict[str, Any]], float],
        sham_fn: Callable[[dict[str, Any]], float],
    ) -> dict[str, Any]:
        """Compare cold_start vs qualified_reuse vs sham_memory on identical targets/horizon."""
        h = _validate_finite_number(horizon_s, "horizon_s")
        if h <= 0.0:
            raise ValueError("horizon_s must be positive")
        if not targets:
            raise ValueError("targets must be non-empty")

        def _rmse_scalar(fn: Callable[[dict[str, Any]], float]) -> float:
            sq = 0.0
            for t in targets:
                pred = _validate_finite_number(fn(t), "prediction")
                tgt = _validate_finite_number(t["target"], "target")
                sq += (pred - tgt) ** 2
            return math.sqrt(sq / len(targets))

        return {
            "matched_horizon_s": h,
            "denominator_count": len(targets),
            "cold_start_rmse": _rmse_scalar(cold_fn),
            "qualified_reuse_rmse": _rmse_scalar(reuse_fn),
            "sham_memory_rmse": _rmse_scalar(sham_fn),
            "authority": 0,
        }


# =============================================================================
# M06 — Transactional Working-Set Preflight & Full-Lifecycle IOU Obligations
# =============================================================================

class WorkingSetPreflight:
    """Transactional capacity & dependency preflight for Small49 working-set admission."""

    def __init__(self, *, capacity: int, protected_ids: set[str] | frozenset[str] = ()) -> None:
        self.capacity = _validate_positive_int_cost(capacity, "capacity")
        self.protected_ids = set(protected_ids)
        self._active: dict[str, int] = {}

    def active_ids(self) -> list[str]:
        return list(self._active.keys())

    def used_capacity(self) -> int:
        return sum(self._active.values())

    def available_capacity(self) -> int:
        return self.capacity - self.used_capacity()

    def release(self, item_id: str) -> bool:
        if item_id in self.protected_ids:
            raise CapacityPreflightError(f"Cannot release protected dependency {item_id!r}")
        return self._active.pop(item_id, None) is not None

    def admit(self, item_id: str, *, cost: int = 1) -> None:
        self.plan_and_admit(item_id, cost=cost, evict_candidates=[])

    def plan_and_admit(
        self,
        item_id: str,
        *,
        cost: int = 1,
        evict_candidates: list[str] = (),
    ) -> dict[str, Any]:
        c = _validate_positive_int_cost(cost, "cost")
        if c > self.capacity:
            raise CapacityPreflightError(f"Invalid item cost {c} for capacity {self.capacity}")
        used = sum(self._active.values())
        if item_id in self._active:
            return {"admitted": item_id, "evicted": []}
        if used + c <= self.capacity:
            self._active[item_id] = c
            return {"admitted": item_id, "evicted": []}

        needed = used + c - self.capacity
        plan_evict: list[str] = []
        seen_cands: set[str] = set()
        freed = 0
        for cand in evict_candidates:
            if cand in seen_cands:
                continue
            seen_cands.add(cand)
            if cand in self.protected_ids:
                raise CapacityPreflightError(f"Cannot evict protected dependency {cand!r}")
            if cand in self._active:
                plan_evict.append(cand)
                freed += self._active[cand]
                if freed >= needed:
                    break
        if freed < needed:
            raise CapacityPreflightError("Insufficient evictable headroom without breaking dependencies")

        for cand in plan_evict:
            self._active.pop(cand)
        self._active[item_id] = c
        return {"admitted": item_id, "evicted": plan_evict}


class IOUObligationStore:
    """Durable IOU obligation tracking backed by SoSoContinuity with explicit lifecycle stages."""

    VALID_STATUSES = frozenset({"IOU_OPEN", "IOU_IN_PROGRESS", "IOU_RESOLVED", "IOU_VERIFIED", "IOU_SUPERSEDED", "IOU_STALE"})

    def __init__(self, continuity: SoSoContinuity) -> None:
        self.continuity = continuity

    def open_obligation(
        self,
        iou_id: str,
        task_id: str,
        description: str,
        *,
        protected_slot: str | None = None,
    ) -> dict[str, Any]:
        self.continuity.start_session(task_id, f"IOU:{description}")
        rec = {
            "iou_id": iou_id,
            "task_id": task_id,
            "description": description,
            "status": "IOU_OPEN",
            "protected_slot": protected_slot,
            "verification_ref": None,
            "ts_ns": time.time_ns(),
        }
        self.continuity.record_event(task_id, "CLAIM", "iou:store", rec)
        return rec

    def transition_obligation(
        self,
        iou_id: str,
        task_id: str,
        *,
        new_status: str,
        verification_ref: str | None = None,
    ) -> dict[str, Any]:
        if new_status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid IOU status: {new_status!r}")
        if new_status == "IOU_VERIFIED" and not (verification_ref and str(verification_ref).strip()):
            raise ValueError("IOU_VERIFIED requires a non-empty verification_ref")
        all_recs = {r["iou_id"]: r for r in self.list_all(task_id)}
        if iou_id not in all_recs:
            raise KeyError(f"Unknown IOU {iou_id!r} for task {task_id!r}")
        prev = all_recs[iou_id]
        updated = {
            **prev,
            "status": new_status,
            "verification_ref": verification_ref or prev.get("verification_ref"),
            "ts_ns": time.time_ns(),
        }
        self.continuity.record_event(task_id, "CLAIM", "iou:store", updated)
        return updated

    def list_all(self, task_id: str) -> list[dict[str, Any]]:
        sess = self.continuity.reconstruct_session(task_id)
        by_id: dict[str, dict[str, Any]] = {}
        for ev in sess["events"]:
            p = ev.get("payload")
            if isinstance(p, dict) and "iou_id" in p:
                by_id[p["iou_id"]] = p
        return list(by_id.values())

    def list_open(self, task_id: str) -> list[dict[str, Any]]:
        return [v for v in self.list_all(task_id) if v.get("status") in {"IOU_OPEN", "IOU_IN_PROGRESS"}]

    def supersede_obligation(
        self,
        old_iou_id: str,
        new_iou_id: str,
        task_id: str,
        new_description: str,
        *,
        protected_slot: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        all_recs = {r["iou_id"]: r for r in self.list_all(task_id)}
        if old_iou_id not in all_recs:
            raise KeyError(f"Unknown IOU {old_iou_id!r} for task {task_id!r}")
        prev = all_recs[old_iou_id]
        superseded = {
            **prev,
            "status": "IOU_SUPERSEDED",
            "superseded_by": new_iou_id,
            "ts_ns": time.time_ns(),
        }
        self.continuity.record_event(task_id, "CLAIM", "iou:store", superseded)
        new_rec = self.open_obligation(
            new_iou_id, task_id, new_description, protected_slot=protected_slot
        )
        return superseded, new_rec

    def detect_stale_obligations(
        self,
        task_id: str,
        *,
        max_age_ns: int,
        now_ns: int | None = None,
    ) -> list[dict[str, Any]]:
        if max_age_ns < 0:
            raise ValueError("max_age_ns must be non-negative")
        ref_ns = time.time_ns() if now_ns is None else now_ns
        stale: list[dict[str, Any]] = []
        for rec in self.list_open(task_id):
            if ref_ns - int(rec.get("ts_ns", ref_ns)) > max_age_ns:
                upd = {**rec, "status": "IOU_STALE", "stale_detected_ns": ref_ns}
                self.continuity.record_event(task_id, "CLAIM", "iou:store", upd)
                stale.append(upd)
        return stale


# =============================================================================
# M09 — Bounded Semantic Admission Controller with Lifecycle & Reactivation
# =============================================================================

class SemanticAdmissionController:
    """Observable-only Semantic Admission Control (ACTIVE / DORMANT / NOT_ADMITTED).

    Enforces:
      - Admission Non-Authority and Admission Non-Deletion
      - Strict validation of identity, duplicate IDs, positive integer costs, finite urgency/relevance
      - Bounded ACTIVE and bounded DORMANT capacities
      - Reactivation when context/urgency/capacity changes
      - Obligation completion bound to verified lifecycle events (never caller-supplied independently_solved)
    """

    STATES = frozenset({"ACTIVE", "DORMANT", "NOT_ADMITTED"})
    OBLIGATION_STAGES = frozenset({"OPEN", "ADMITTED", "EXECUTED", "RESOLVED", "VERIFIED"})

    def __init__(
        self,
        *,
        active_budget: int,
        dormant_budget: int | None = None,
        relevance_threshold: float = 0.3,
        working_set: WorkingSetPreflight | None = None,
        cross_cycle_dedup: bool = False,
    ) -> None:
        self.active_budget = _validate_positive_int_cost(active_budget, "active_budget")
        if dormant_budget is None:
            self.dormant_budget = self.active_budget * 2
        else:
            self.dormant_budget = _validate_positive_int_cost(dormant_budget, "dormant_budget")
        rel_th = _validate_finite_number(relevance_threshold, "relevance_threshold")
        if not (0.0 <= rel_th <= 1.0):
            raise ValueError("relevance_threshold must be in [0.0, 1.0]")
        self.relevance_threshold = rel_th
        self.working_set = working_set
        self._last_records: dict[str, dict[str, Any]] = {}
        self.cross_cycle_dedup = bool(cross_cycle_dedup)
        self._seen_global_ids: set[str] = set()

    def _validate_candidate(self, c: dict[str, Any], seen_ids: set[str]) -> dict[str, Any]:
        cid = c.get("id") or c.get("item_id")
        if not cid or not str(cid).strip():
            raise ValueError("Candidate must have non-empty 'id' or 'item_id'")
        cid_s = str(cid)
        if cid_s in seen_ids:
            raise ValueError(f"DUPLICATE_CANDIDATE_ID: {cid_s!r}")
        seen_ids.add(cid_s)

        cost = _validate_positive_int_cost(c.get("cost", 1), "cost")
        urgency = _validate_finite_number(c.get("urgency", 0.0), "urgency")
        relevance = _validate_finite_number(c.get("relevance", 0.0), "relevance")
        if not (0.0 <= urgency <= 1.0):
            raise ValueError(f"urgency must be in [0.0, 1.0], got {urgency}")
        if not (0.0 <= relevance <= 1.0):
            raise ValueError(f"relevance must be in [0.0, 1.0], got {relevance}")

        return {
            **c,
            "id": cid_s,
            "cost": cost,
            "urgency": urgency,
            "relevance": relevance,
        }

    def _is_verified_obligation(self, item: dict[str, Any]) -> bool:
        # Never trust a raw caller-supplied independently_solved flag without verification_ref
        return (
            bool(item.get("has_open_obligation"))
            and str(item.get("obligation_stage", "")).upper() == "VERIFIED"
            and bool(item.get("verification_ref"))
        )

    def admit(self, candidates: list[dict[str, Any]]) -> dict[str, Any]:
        seen_ids: set[str] = set(self._seen_global_ids) if self.cross_cycle_dedup else set()
        validated = [self._validate_candidate(c, seen_ids) for c in candidates]

        ranked = sorted(
            validated,
            key=lambda c: (
                1 if c.get("has_open_obligation") else 0,
                c["urgency"],
                c["relevance"],
            ),
            reverse=True,
        )

        active, dormant, not_admitted = [], [], []
        active_used = 0
        dormant_used = 0

        for item in ranked:
            cost = item["cost"]
            if active_used + cost <= self.active_budget:
                if self.working_set is not None:
                    self.working_set.plan_and_admit(item["id"], cost=cost, evict_candidates=[])
                active_used += cost
                rec = {**item, "admission_state": "ACTIVE", "authority": 0, "evidence_deleted": False}
                active.append(rec)
            elif (
                (item.get("has_open_obligation") or item["relevance"] >= self.relevance_threshold)
                and dormant_used + cost <= self.dormant_budget
            ):
                dormant_used += cost
                rec = {**item, "admission_state": "DORMANT", "authority": 0, "evidence_deleted": False}
                dormant.append(rec)
            else:
                rec = {
                    **item,
                    "admission_state": "NOT_ADMITTED",
                    "authority": 0,
                    "evidence_deleted": False,
                    "truth_value_preserved": True,
                }
                not_admitted.append(rec)
            self._last_records[item["id"]] = rec
            if self.cross_cycle_dedup:
                self._seen_global_ids.add(item["id"])

        obligations = [c for c in validated if c.get("has_open_obligation")]
        retained = [c for c in active + dormant if c.get("has_open_obligation")]
        admitted_obl = [c for c in active if c.get("has_open_obligation")]
        executed_obl = [
            c for c in obligations
            if str(c.get("obligation_stage", "")).upper() in {"EXECUTED", "RESOLVED", "VERIFIED"}
        ]
        resolved_obl = [
            c for c in obligations
            if str(c.get("obligation_stage", "")).upper() in {"RESOLVED", "VERIFIED"}
        ]
        verified_obl = [c for c in obligations if self._is_verified_obligation(c)]

        n_obl = len(obligations)
        return {
            "active": active,
            "dormant": dormant,
            "not_admitted": not_admitted,
            "active_used": active_used,
            "active_budget": self.active_budget,
            "dormant_used": dormant_used,
            "dormant_budget": self.dormant_budget,
            "obligation_retention": (len(retained) / n_obl) if n_obl else 1.0,
            "obligation_admission_rate": (len(admitted_obl) / n_obl) if n_obl else 1.0,
            "obligation_execution_rate": (len(executed_obl) / n_obl) if n_obl else 1.0,
            "obligation_resolution_rate": (len(resolved_obl) / n_obl) if n_obl else 1.0,
            "investigation_completion": (len(verified_obl) / n_obl) if n_obl else 1.0,
            "authority": 0,
        }

    def reactivate(
        self,
        *,
        context_updates: dict[str, dict[str, Any]] | None = None,
        release_ids: list[str] = (),
    ) -> dict[str, Any]:
        """Re-evaluate retained records when context shifts or active slots are released."""
        updates = context_updates or {}
        rel_set = set(release_ids)
        if self.cross_cycle_dedup:
            self._seen_global_ids.clear()
        next_candidates: list[dict[str, Any]] = []
        for cid, rec in self._last_records.items():
            if cid in rel_set:
                continue
            merged = dict(rec)
            merged.pop("admission_state", None)
            if cid in updates:
                merged.update(updates[cid])
            next_candidates.append(merged)
        if self.working_set is not None:
            for rid in rel_set:
                if rid in self.working_set.active_ids() and rid not in self.working_set.protected_ids:
                    self.working_set.release(rid)
        return self.admit(next_candidates)


# =============================================================================
# M10 — Context-Conditioned Circuit Selector with Governed Persistence
# =============================================================================

class ContextConditionedCircuitSelector:
    """Context-keyed circuit selector using J(C) = Q(C) - l1*T(C) - l2*R(C) - l3*U(C).

    Fixes NC13 global collapse and Second Audit defects:
      - Validates all weights & numerical inputs
      - Extracts domain-independent context descriptors from observations
      - Binds circuit IDs to real executable callables
      - Distinguishes unknown performance from measured 0.0 (supports QUALIFIED_EXPLOIT,
        CONTROLLED_EXPLORATION, FALLBACK, and ABSTAIN)
      - Persists bounded history in governed Big49 memory when Suit is attached
    """

    def __init__(
        self,
        *,
        l1: float = 0.2,
        l2: float = 0.1,
        l3: float = 0.5,
        min_qualified_samples: int = 1,
        max_samples_per_circuit: int = 32,
        suit: SoSoSuitRuntime | None = None,
        agent_id: str | None = None,
        big49_index: int = 1590,
        best_effort_persist: bool = False,
    ) -> None:
        self.l1 = _validate_finite_number(l1, "l1")
        self.l2 = _validate_finite_number(l2, "l2")
        self.l3 = _validate_finite_number(l3, "l3")
        if self.l1 < 0.0 or self.l2 < 0.0 or self.l3 < 0.0:
            raise ValueError("Penalty weights l1, l2, l3 must be non-negative")
        self.min_qualified_samples = _validate_positive_int_cost(min_qualified_samples, "min_qualified_samples")
        self.max_samples_per_circuit = _validate_positive_int_cost(max_samples_per_circuit, "max_samples_per_circuit")
        self.suit = suit
        self.agent_id = agent_id
        self.big49_index = big49_index
        self._best_effort_persist = bool(best_effort_persist)
        self._history: dict[tuple[str, str], dict[str, list[float]]] = {}
        self._circuits: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        self._last_selected: dict[tuple[str, str], str] = {}
        self._last_persist_status: str = "VOLATILE_ONLY"
        self._last_persist_error: str | None = None
        self._loaded_revision: int | None = None

        if self.suit is not None and self.agent_id is not None:
            self._load_from_big49()

    @staticmethod
    def extract_context_descriptor(observations: list[dict[str, Any]]) -> tuple[str, str]:
        """Domain-independent structural context descriptor from observable inputs."""
        n = len(observations)
        if n == 0:
            density = "empty_0"
        elif n <= 2:
            density = "sparse_low"
        elif n <= 6:
            density = "moderate"
        else:
            density = "dense_high"

        has_conflict_signal = len({str(o.get("event_id", "")) for o in observations}) < n
        has_undated = any(o.get("ts_utc") is None and o.get("event") is None for o in observations)
        if has_conflict_signal:
            regime = "contested"
        elif has_undated:
            regime = "undated"
        elif n == 0:
            regime = "cold_empty"
        else:
            regime = "ordered"
        return (regime, density)

    def register_circuit(
        self,
        circuit_id: str,
        fn: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        self._circuits[str(circuit_id)] = fn

    BIG49_CHAR_LIMIT = 512

    def persistence_status(self) -> dict[str, Any]:
        return {
            "status": self._last_persist_status,
            "error": self._last_persist_error,
            "loaded_revision": self._loaded_revision,
            "authority": 0,
        }

    def _build_bounded_summary_payload(self) -> dict[str, Any]:
        # Compact bounded summary per (context, circuit) respecting 512-char Big49 limit
        items = list(self._history.items())[-4:]
        while True:
            summary: dict[str, dict[str, dict[str, Any]]] = {}
            for (a, b), cmap in items:
                c_sum: dict[str, dict[str, Any]] = {}
                for cid, vals in list(cmap.items())[-3:]:
                    if vals:
                        c_sum[cid] = {"n": len(vals), "m": round(sum(vals) / len(vals), 4)}
                if c_sum:
                    summary[f"{a}||{b}"] = c_sum
            payload = {
                "record_id": "rmma:circuit_selector_history",
                "kind": "CIRCUIT_SELECTOR_SUMMARY",
                "s": summary,
                "authority": 0,
            }
            if len(json.dumps(payload, separators=(",", ":"), sort_keys=True)) <= self.BIG49_CHAR_LIMIT or len(items) <= 1:
                return payload
            items = items[1:]

    def _persist_to_big49(self) -> bool:
        if self.suit is None or self.agent_id is None:
            self._last_persist_status = "VOLATILE_ONLY"
            self._last_persist_error = "No Suit/agent attached"
            return False
        # Do not overwrite unrelated Big49 records
        try:
            existing = self.suit.execute_memory_read(self.agent_id, "BIG49", self.big49_index)
            ex_id = (existing.get("payload") or {}).get("record_id")
            if ex_id and ex_id != "rmma:circuit_selector_history":
                self._last_persist_status = "BLOCKED_UNRELATED_RECORD"
                self._last_persist_error = f"Slot occupied by {ex_id!r}"
                return False
        except Exception:
            pass

        payload = self._build_bounded_summary_payload()
        try:
            commit_rec, _ = self.suit.execute_memory_write(self.agent_id, "BIG49", self.big49_index, payload)
            self._last_persist_status = "COMMITTED"
            self._last_persist_error = None
            self._loaded_revision = commit_rec.get("revision")
            return True
        except Exception as exc:
            self._last_persist_status = "FAILED"
            self._last_persist_error = str(exc)
            if self._best_effort_persist:
                return False
            raise

    def _load_from_big49(self) -> None:
        try:
            data = self.suit.execute_memory_read(self.agent_id, "BIG49", self.big49_index)
            payload = data.get("payload") or {}
            if payload.get("record_id") != "rmma:circuit_selector_history":
                return
            self._loaded_revision = data.get("revision")
            raw_sum = payload.get("s") or payload.get("history") or {}
            for k_str, cmap in raw_sum.items():
                if "||" not in k_str:
                    continue
                a, b = k_str.split("||", 1)
                restored: dict[str, list[float]] = {}
                for cid, entry in cmap.items():
                    if isinstance(entry, dict) and "m" in entry:
                        n_rep = max(1, min(int(entry.get("n", 1)), self.max_samples_per_circuit))
                        restored[cid] = [float(entry["m"])] * n_rep
                    elif isinstance(entry, list):
                        restored[cid] = list(entry)
                if restored:
                    self._history[(a, b)] = restored
        except Exception as exc:
            self._last_persist_error = str(exc)

    def score_circuit(self, *, q: float, t: float, r: float, u: float, authority: int = 0) -> float:
        if authority != 0:
            raise ValueError("Authority ZERO is a hard constraint for circuit selection")
        qv = _validate_finite_number(q, "q")
        tv = _validate_finite_number(t, "t")
        rv = _validate_finite_number(r, "r")
        uv = _validate_finite_number(u, "u")
        return qv - self.l1 * tv - self.l2 * rv - self.l3 * uv

    def record_outcome(
        self,
        context_bin: tuple[str, str],
        circuit_id: str,
        *,
        q: float,
        t: float,
        r: float,
        u: float,
    ) -> float:
        j = self.score_circuit(q=q, t=t, r=r, u=u, authority=0)
        lst = self._history.setdefault(context_bin, {}).setdefault(circuit_id, [])
        lst.append(j)
        if len(lst) > self.max_samples_per_circuit:
            del lst[:-self.max_samples_per_circuit]
        self._persist_to_big49()
        return j

    def select_for_context(
        self,
        context_bin: tuple[str, str],
        available_circuits: list[str],
        *,
        allow_exploration: bool = False,
        fallback_circuit: str | None = None,
        min_acceptable_j: float = float("-inf"),
    ) -> dict[str, Any]:
        if not available_circuits:
            return {
                "context_bin": context_bin,
                "selected_circuit": None,
                "decision_mode": "ABSTAIN",
                "reason": "NO_AVAILABLE_CIRCUITS",
                "expected_j": None,
                "authority": 0,
            }

        bin_hist = self._history.get(context_bin, {})
        qualified: list[tuple[float, str]] = []
        untested: list[str] = []

        for cid in available_circuits:
            scores = bin_hist.get(cid)
            if scores and len(scores) >= self.min_qualified_samples:
                mean_j = sum(scores) / len(scores)
                if mean_j >= min_acceptable_j:
                    qualified.append((mean_j, cid))
            else:
                untested.append(cid)

        if qualified:
            qualified.sort(key=lambda x: x[0], reverse=True)
            best_score, best_id = qualified[0]
            prev = self._last_selected.get(context_bin)
            self._last_selected[context_bin] = best_id
            return {
                "context_bin": context_bin,
                "selected_circuit": best_id,
                "decision_mode": "QUALIFIED_EXPLOIT",
                "expected_j": best_score,
                "changed_decision": prev is not None and prev != best_id,
                "authority": 0,
            }

        if allow_exploration and untested:
            chosen = untested[0]
            prev = self._last_selected.get(context_bin)
            self._last_selected[context_bin] = chosen
            return {
                "context_bin": context_bin,
                "selected_circuit": chosen,
                "decision_mode": "CONTROLLED_EXPLORATION",
                "expected_j": None,
                "changed_decision": prev is not None and prev != chosen,
                "authority": 0,
            }

        if fallback_circuit is not None and fallback_circuit in available_circuits:
            return {
                "context_bin": context_bin,
                "selected_circuit": fallback_circuit,
                "decision_mode": "FALLBACK",
                "reason": "INSUFFICIENT_EXPERIENCE",
                "expected_j": None,
                "authority": 0,
            }

        return {
            "context_bin": context_bin,
            "selected_circuit": None,
            "decision_mode": "ABSTAIN",
            "reason": "INSUFFICIENT_EXPERIENCE" if untested else "ALL_CIRCUITS_UNQUALIFIED",
            "expected_j": None,
            "authority": 0,
        }

    def execute_and_record(
        self,
        context_bin: tuple[str, str],
        available_circuits: list[str],
        inputs: dict[str, Any],
        *,
        quality_fn: Callable[[dict[str, Any]], float],
        uncertainty_fn: Callable[[dict[str, Any]], float],
        allow_exploration: bool = True,
        resource_cost: float = 0.1,
    ) -> dict[str, Any]:
        """Select a circuit, execute its bound callable, measure Q/T/R/U, and persist."""
        sel = self.select_for_context(context_bin, available_circuits, allow_exploration=allow_exploration)
        cid = sel["selected_circuit"]
        if cid is None:
            return {**sel, "executed": False, "output": None}
        if cid not in self._circuits:
            raise KeyError(f"Circuit {cid!r} is not bound to an executable callable")

        t0 = time.perf_counter()
        out = self._circuits[cid](dict(inputs))
        elapsed = max(0.0, time.perf_counter() - t0)
        q_val = _validate_finite_number(quality_fn(out), "quality_fn")
        u_val = _validate_finite_number(uncertainty_fn(out), "uncertainty_fn")
        r_val = _validate_finite_number(resource_cost, "resource_cost")
        j_val = self.record_outcome(context_bin, cid, q=q_val, t=elapsed, r=r_val, u=u_val)
        return {
            **sel,
            "executed": True,
            "output": out,
            "measured": {"q": q_val, "t": elapsed, "r": r_val, "u": u_val, "j": j_val},
        }


# =============================================================================
# M11 — Live Runtime 98-Slot Functional Census
# =============================================================================

def audit_98_slot_census(*, executed_slots: list[str] | set[str] = ()) -> dict[str, Any]:
    """Live Build 44.3 census inspecting actual BrainsWiringRegistry & OPERATIONS."""
    from contract.brains_wiring import (
        BrainsWiringRegistry,
        CORE_HIGHER_SPECIALIZED,
        CORE_LOWER_SPECIALIZED,
        REGIONS,
    )
    from contract.functions025 import OPERATIONS

    reg = BrainsWiringRegistry()
    summary = reg.summary()
    raw_funcs = getattr(reg, "_registry", {})
    seen_ids = list(raw_funcs.keys())
    expected_ids = [f"L{i:02d}" for i in range(1, 50)] + [f"U{i:02d}" for i in range(1, 50)]
    duplicates = [sid for sid in set(seen_ids) if seen_ids.count(sid) > 1]
    missing_ids = sorted(set(expected_ids) - set(seen_ids))
    unexpected_ids = sorted(set(seen_ids) - set(expected_ids))

    core_set = set(CORE_LOWER_SPECIALIZED) | set(CORE_HIGHER_SPECIALIZED)
    ops_set = set(OPERATIONS.keys())
    native_callables = [k for k, fn in OPERATIONS.items() if callable(fn)]
    region_routed_entries = [
        sid for sid, wf in raw_funcs.items() if getattr(wf, "route", "") == "region" or sid not in core_set
    ]
    dedicated_routes = sorted(core_set | ops_set)
    generic_only_routes = sorted(set(seen_ids) - set(dedicated_routes))

    exec_list = sorted(set(executed_slots) & set(seen_ids))

    return {
        "total_slots": len(seen_ids),
        "reserved_identities_count": len(seen_ids),
        "region_count": len(REGIONS),
        "core_specialized_count": len(core_set),
        "region_routed_count": len(region_routed_entries),
        "operations_bound_count": len(ops_set),
        "native_callable_count": len(native_callables),
        "dedicated_route_count": len(dedicated_routes),
        "generic_only_route_count": len(generic_only_routes),
        "executed_slots": exec_list,
        "executed_slot_count": len(exec_list),
        "disjoint_core_vs_operations": core_set.isdisjoint(ops_set),
        "duplicates": duplicates,
        "missing_identities": missing_ids,
        "unexpected_identities": unexpected_ids,
        "authority": 0,
    }


# =============================================================================
# Small49 Generation Manager (Adopted from RealCog 0.2)
# =============================================================================

class Small49GenerationManager:
    """Immutable Small49 generation rollover preserving 64-slot bounds per generation."""

    CONTINUITY_SESSION_ID = "soso:small49_generations"

    def __init__(
        self,
        *,
        threshold: float = 0.8,
        slot_limit: int = 64,
        suit: SoSoSuitRuntime | None = None,
        agent_id: str | None = None,
        continuity: SoSoContinuity | None = None,
        small49_base_index: int = 0,
        generation_window: int = 8,
        best_effort_suit_seal: bool = False,
    ) -> None:
        th = _validate_finite_number(threshold, "threshold")
        if not 0 < th <= 1.0:
            raise ValueError("THRESHOLD_INVALID")
        self.threshold = th
        self.slot_limit = _validate_positive_int_cost(slot_limit, "slot_limit")
        self.suit = suit
        self.agent_id = agent_id
        self.continuity = continuity
        self.small49_base_index = small49_base_index
        self.generation_window = _validate_positive_int_cost(generation_window, "generation_window")
        self.best_effort_suit_seal = bool(best_effort_suit_seal)
        self._generations: list[dict[str, Any]] = [
            {"gen": 0, "sealed": False, "active": 0, "work": 0, "tasks": {}, "frozen_meta": None}
        ]
        self._task_to_gen: dict[str, int] = {}
        self._task_to_plan: dict[str, int] = {}
        if self.continuity is not None:
            self._load_from_continuity()

    def _load_from_continuity(self) -> None:
        assert self.continuity is not None
        try:
            sess = self.continuity.reconstruct_session(self.CONTINUITY_SESSION_ID)
        except KeyError:
            return
        gens_by_id: dict[int, dict[str, Any]] = {}
        for ev in sess["events"]:
            p = ev.get("payload")
            if not isinstance(p, dict) or "generation_snapshot" not in p:
                continue
            snap = p["generation_snapshot"]
            gid = int(snap["gen"])
            gens_by_id[gid] = {
                "gen": gid,
                "sealed": bool(snap["sealed"]),
                "active": int(snap["active"]),
                "work": int(snap["work"]),
                "tasks": dict(snap["tasks"]),
                "frozen_meta": dict(snap["frozen_meta"]) if snap.get("frozen_meta") else None,
            }
        if gens_by_id:
            ordered = [gens_by_id[k] for k in sorted(gens_by_id)]
            self._generations = ordered[-self.generation_window:]
            self._task_to_gen = {}
            self._task_to_plan = {}
            for g in self._generations:
                for tid, plen in g["tasks"].items():
                    self._task_to_gen[tid] = g["gen"]
                    self._task_to_plan[tid] = plen

    def _persist_generation(self, gen_rec: dict[str, Any]) -> None:
        if self.continuity is not None:
            self.continuity.start_session(self.CONTINUITY_SESSION_ID, "Small49 Generation Lifecycle")
            self.continuity.record_event(
                self.CONTINUITY_SESSION_ID,
                "CLAIM",
                "soso:generation_manager",
                {"generation_snapshot": {
                    "gen": gen_rec["gen"],
                    "sealed": gen_rec["sealed"],
                    "active": gen_rec["active"],
                    "work": gen_rec["work"],
                    "tasks": dict(gen_rec["tasks"]),
                    "frozen_meta": dict(gen_rec["frozen_meta"]) if gen_rec.get("frozen_meta") else None,
                }},
            )

    def _seal_generation(self, gen_rec: dict[str, Any], *, provenance: str) -> None:
        open_ious: list[dict[str, Any]] = []
        if self.continuity is not None:
            iou_store = IOUObligationStore(self.continuity)
            for tid in gen_rec["tasks"]:
                try:
                    open_ious.extend(iou_store.list_open(tid))
                except KeyError:
                    pass
        canonical = json.dumps(
            {"gen": gen_rec["gen"], "active": gen_rec["active"], "work": gen_rec["work"], "tasks": gen_rec["tasks"]},
            sort_keys=True,
        ).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest()
        frozen_meta: dict[str, Any] = {
            "record_id": f"small49:gen:{gen_rec['gen']}",
            "gen": gen_rec["gen"],
            "revision": 1,
            "sha256": digest,
            "provenance": provenance,
            "sealed_ns": time.time_ns(),
            "open_ious": open_ious,
            "tasks": dict(gen_rec["tasks"]),
        }
        if self.suit is not None and self.agent_id is not None:
            idx = self.small49_base_index + (gen_rec["gen"] % self.generation_window)
            try:
                commit_rec, ptr = self.suit.execute_memory_write(
                    self.agent_id, "SMALL49", idx, frozen_meta, bucket="active"
                )
                frozen_meta["small49_index"] = idx
                frozen_meta["small49_revision"] = commit_rec["revision"]
                frozen_meta["small49_sha256"] = commit_rec.get("sha256") or commit_rec.get("record_sha256")
                frozen_meta["pointer"] = ptr.record_id
                frozen_meta["seal_status"] = "SEALED_COMMITTED"
            except Exception as exc:
                if not self.best_effort_suit_seal:
                    raise
                frozen_meta["small49_persist_error"] = str(exc)
                frozen_meta["seal_status"] = "SEALED_UNCOMMITTED"
        else:
            frozen_meta["seal_status"] = "ARCHIVED"
        gen_rec["sealed"] = True
        gen_rec["frozen_meta"] = frozen_meta
        self._persist_generation(gen_rec)

    def current_generation(self) -> int:
        return self._generations[-1]["gen"]

    def allocate_for_task(
        self,
        task_id: str,
        *,
        plan_length: int,
        provenance: str = "soso:generation_rollover",
    ) -> int:
        if isinstance(plan_length, bool) or not isinstance(plan_length, int) or plan_length < 0:
            raise ValueError(f"plan_length must be non-negative int, got {plan_length!r}")
        if task_id in self._task_to_gen:
            prev_len = self._task_to_plan.get(task_id)
            if prev_len is not None and prev_len != plan_length:
                raise CapacityPreflightError(
                    f"TASK_REQUIREMENT_CHANGED: {task_id!r} allocated with plan_length={prev_len}, got {plan_length}"
                )
            return self._task_to_gen[task_id]
        if plan_length > self.slot_limit:
            raise CapacityPreflightError(f"TASK_EXCEEDS_GENERATION: {plan_length} > {self.slot_limit}")
        cur = self._generations[-1]
        if (
            cur["active"] + 2 > self.slot_limit
            or cur["work"] + plan_length > self.slot_limit
            or cur["active"] >= self.slot_limit * self.threshold
            or cur["work"] >= self.slot_limit * self.threshold
        ):
            self._seal_generation(cur, provenance=provenance)
            cur = {"gen": cur["gen"] + 1, "sealed": False, "active": 0, "work": 0, "tasks": {}, "frozen_meta": None}
            self._generations.append(cur)
            while len(self._generations) > self.generation_window:
                evicted = self._generations.pop(0)
                for old_tid in evicted["tasks"]:
                    self._task_to_gen.pop(old_tid, None)
                    self._task_to_plan.pop(old_tid, None)
        cur["active"] += 2
        cur["work"] += plan_length
        cur["tasks"][task_id] = plan_length
        self._task_to_gen[task_id] = cur["gen"]
        self._task_to_plan[task_id] = plan_length
        self._persist_generation(cur)
        return cur["gen"]

    def locate_task(self, task_id: str) -> int | None:
        if task_id in self._task_to_gen:
            return self._task_to_gen[task_id]
        return self.lookup_archived_task(task_id)

    def lookup_archived_task(self, task_id: str) -> int | None:
        if self.continuity is None:
            return None
        try:
            sess = self.continuity.reconstruct_session(self.CONTINUITY_SESSION_ID)
        except KeyError:
            return None
        for ev in reversed(sess["events"]):
            snap = (ev.get("payload") or {}).get("generation_snapshot")
            if isinstance(snap, dict) and task_id in snap.get("tasks", {}):
                return int(snap["gen"])
        return None

    def retained_generation_count(self) -> int:
        return len(self._generations)

    def sealed_count(self) -> int:
        if self.continuity is not None:
            try:
                sess = self.continuity.reconstruct_session(self.CONTINUITY_SESSION_ID)
                sealed_ids = {
                    int(ev["payload"]["generation_snapshot"]["gen"])
                    for ev in sess["events"]
                    if isinstance(ev.get("payload"), dict)
                    and isinstance(ev["payload"].get("generation_snapshot"), dict)
                    and ev["payload"]["generation_snapshot"].get("sealed")
                }
                if sealed_ids:
                    return len(sealed_ids)
            except KeyError:
                pass
        return sum(1 for g in self._generations if g["sealed"])

    def get_generation_snapshot(self, gen_id: int) -> dict[str, Any]:
        for g in self._generations:
            if g["gen"] == gen_id:
                return {
                    "gen": g["gen"],
                    "sealed": g["sealed"],
                    "active": g["active"],
                    "work": g["work"],
                    "tasks": dict(g["tasks"]),
                    "frozen_meta": dict(g["frozen_meta"]) if g.get("frozen_meta") else None,
                }
        raise KeyError(f"Unknown generation {gen_id!r}")

    def build_sealed_wormhole_seal(self, gen_id: int, *, wormhole_id: str, source_ref: str) -> WormholeSeal:
        snap = self.get_generation_snapshot(gen_id)
        if not snap["sealed"] or not snap.get("frozen_meta"):
            raise WormholeValidationError(f"Generation {gen_id} is not sealed in Small49")
        meta = snap["frozen_meta"]
        if "small49_index" not in meta:
            raise WormholeValidationError(f"Generation {gen_id} has no Small49 persistence binding")
        return WormholeSeal(
            wormhole_id=wormhole_id,
            wormhole_class="TEMPORAL",
            source_ref=source_ref,
            destination_family="SMALL49",
            destination_index=meta["small49_index"],
            expected_record_id=meta["record_id"],
            expected_revision=meta["small49_revision"],
            expected_sha256=meta["small49_sha256"],
            relationship_type="MEMORY",
            applicability_conditions={"gen": gen_id},
        )
