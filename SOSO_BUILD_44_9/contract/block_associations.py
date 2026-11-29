"""Build 44.9 (007.4) — Native Block Associations, Semantic Opposing-Argument & Suit-Gated Cooperation.

Authority ZERO. Hardened for Build 007.4:
  - 6-stage association lifecycle ledger: DECLARED -> ELIGIBLE -> ACTIVATED ->
    EXECUTED -> CONSUMED -> OUTCOME_CONTRIBUTING.
  - Semantic opposing-argument evaluation checking entity, event_id, temporal scope,
    domain scope, provenance, and logical support/contradiction across all 6 outcomes:
    PRO_SUPPORTED, CON_SUPPORTED, BOTH_COMPATIBLE, OPPOSING_CONFLICT_PRESERVED,
    ABSTAIN, and HOLD (when further evidence is required).
  - Suit-grant-gated reciprocal cooperation using ONLY registered operations
    (never arbitrary callbacks or caller booleans) with strict digest continuity.
  - Parallel investigation rejecting duplicate branch IDs, deep-copy isolating
    mutable state, preserving deterministic sorted order, and failing closed on
    partial branch failure (PARTIAL_BRANCH_FAILURE, completion_allowed=False).
"""
from __future__ import annotations

import concurrent.futures
import copy
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from build040_runtime.governed_experience import MultiSlotReviewer
from contract import cognitive_map, historical_cognitive_ops as hco, sab_metacognition, slot_specs


@dataclass(frozen=True)
class AssociationLink:
    source_slot: str
    target_slot: str
    link_kind: str
    output_port: str
    input_port: str
    eligibility_condition: str
    authorization_grant: str = "task.run"
    memory_bucket: str = "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_slot": self.source_slot,
            "target_slot": self.target_slot,
            "link_kind": self.link_kind,
            "output_port": self.output_port,
            "input_port": self.input_port,
            "eligibility_condition": self.eligibility_condition,
            "authorization_grant": self.authorization_grant,
            "memory_bucket": self.memory_bucket,
        }


JUSTIFIED_ASSOCIATION_LINKS: tuple[AssociationLink, ...] = (
    # Lower49 same-bank spine
    AssociationLink("L01", "L03", "same_bank", "task_signature", "raw_evidence", "valid_task"),
    AssociationLink("L03", "L04", "same_bank", "parsed_records", "entity_input", "parsed_nonempty"),
    AssociationLink("L04", "L16", "same_bank", "entities", "relation_input", "entities_present"),
    AssociationLink("L16", "L22", "same_bank", "relations", "temporal_input", "relations_present"),
    AssociationLink("L22", "L17", "same_bank", "ordered_events", "compare_input", "events_ordered"),
    AssociationLink("L17", "L18", "same_bank", "comparisons", "conflict_input", "comparisons_present"),
    AssociationLink("L18", "L31", "same_bank", "conflicts", "sufficiency_input", "always_on_lower_route"),
    AssociationLink("L15", "L21", "same_bank", "procedure_result", "outcome_input", "u02_allow_and_executed", memory_bucket="history"),
    AssociationLink("L21", "L02", "same_bank", "outcome_record", "applicability_input", "outcome_recorded", memory_bucket="cognitive"),
    AssociationLink("L30", "L24", "same_bank", "experience_records", "prior_records", "governed_memory_verified", memory_bucket="cognitive"),
    # Higher49 same-bank cooperation
    AssociationLink("U01", "U04", "same_bank", "condition_evals", "candidate_gate_input", "demonstrated_facts_present"),
    AssociationLink("U04", "U05", "same_bank", "eligible_candidates", "measurement_input", "competing_candidates"),
    AssociationLink("U06", "U07", "same_bank", "inferences", "hypothesis_input", "higher_route_active"),
    AssociationLink("U07", "U11", "same_bank", "hypotheses", "gap_input", "higher_route_active"),
    AssociationLink("U11", "U12", "same_bank", "gaps", "selection_input", "gaps_identified"),
    AssociationLink("U08", "U04", "same_bank", "procedural_memory", "candidate_gate_input", "governed_memory_verified", memory_bucket="cognitive"),
    AssociationLink("U14", "U15", "same_bank", "learned_profile", "transfer_input", "qualified_learning", memory_bucket="cognitive"),
    # Cross-bank & conditional joins
    AssociationLink("L31", "U16", "cross_bank", "sufficiency_decision", "synthesis_input", "lower_route_complete", memory_bucket="bridge_macro"),
    AssociationLink("U12", "L05", "conditional_join", "selected_gap", "clarification_request", "higher_first_hold", memory_bucket="active"),
    AssociationLink("L32", "U11", "conditional_join", "matched_observation", "release_hold", "matching_revision_and_feature", memory_bucket="active"),
    AssociationLink("U02", "L15", "conditional_join", "admission_decision", "execution_gate", "suit_admission_allow"),
    AssociationLink("U03", "L21", "cross_bank", "frozen_expectation_eval", "outcome_input", "expectation_frozen_before_trial"),
    # Reciprocal & cross-specialty associations
    AssociationLink("L33", "U32", "reciprocal", "association_handoff", "association_audit", "cross_specialty_consult", memory_bucket="bridge_projection"),
    AssociationLink("L34", "U33", "reciprocal", "coherence_handoff", "coherence_audit", "specialist_output_ready", memory_bucket="association"),
    AssociationLink("L24", "U10", "reciprocal", "ambiguous_analogy", "disambiguate_conditions", "l24_hold_or_competing"),
    # Opposing-argument & competing-hypothesis links
    AssociationLink("L18", "L39", "opposing_argument", "conflict_pairs", "contradiction_obs", "conflicts_detected", memory_bucket="bridge_typed"),
    AssociationLink("L39", "U39", "opposing_argument", "contradiction_obs", "competing_explanation_review", "verified_producer_digest", memory_bucket="bridge_typed"),
    AssociationLink("U07", "U39", "opposing_argument", "competing_hypotheses", "hypothesis_assessments", "multiple_hypotheses"),
    # SAB metacognition Lower->Higher crossings (U37 deliberately unbound; L37->U11)
    AssociationLink("L36", "U36", "cross_bank", "exec_state_obs", "completeness_audit", "verified_producer_digest", memory_bucket="bridge_path"),
    AssociationLink("L37", "U11", "conditional_join", "missing_inputs", "info_requirement", "missing_count_gt_0", memory_bucket="active"),
    AssociationLink("L38", "U38", "cross_bank", "evidence_ref_obs", "provenance_audit", "verified_producer_digest", memory_bucket="bridge_pointer"),
    AssociationLink("L40", "U40", "cross_bank", "memory_ref_obs", "memory_contribution_audit", "verified_producer_digest", memory_bucket="bridge_pointer"),
    AssociationLink("L41", "U41", "cross_bank", "stagnation_obs", "progress_eval", "verified_producer_digest", memory_bucket="workspace_medium"),
    AssociationLink("L42", "U42", "cross_bank", "closing_state_obs", "outcome_qualification", "verified_producer_digest", memory_bucket="workspace_large"),
    # Common-to-rare / rare-to-common advisory routing
    AssociationLink("U31", "L33", "common_to_rare", "advisory_route", "specialist_route", "narrowest_eligible_edge", memory_bucket="association"),
)

ASSOCIATION_STAGES: tuple[str, ...] = (
    "DECLARED",
    "ELIGIBLE",
    "ACTIVATED",
    "EXECUTED",
    "CONSUMED",
    "OUTCOME_CONTRIBUTING",
)


@dataclass
class AssociationRuntimeRecord:
    source_slot: str
    target_slot: str
    case_id: str
    case_revision: int
    stage: str
    producer_invocation_id: str
    producer_output_digest: str
    consumer_invocation_id: str | None = None
    consumed_input_digest: str | None = None
    authorization_grant: str = "task.run"
    outcome: str = "PENDING"

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_slot": self.source_slot,
            "target_slot": self.target_slot,
            "case_id": self.case_id,
            "case_revision": self.case_revision,
            "stage": self.stage,
            "producer_invocation_id": self.producer_invocation_id,
            "producer_output_digest": self.producer_output_digest,
            "consumer_invocation_id": self.consumer_invocation_id,
            "consumed_input_digest": self.consumed_input_digest,
            "authorization_grant": self.authorization_grant,
            "outcome": self.outcome,
        }


class AssociationLifecycleLedger:
    """Tracks runtime association progression across all 6 lifecycle stages."""

    def __init__(self) -> None:
        self._records: list[AssociationRuntimeRecord] = []

    def record_crossing(
        self,
        *,
        source_slot: str,
        target_slot: str,
        case_id: str,
        case_revision: int,
        stage: str,
        producer_invocation_id: str,
        producer_output_digest: str,
        consumer_invocation_id: str | None = None,
        consumed_input_digest: str | None = None,
        authorization_grant: str = "task.run",
        outcome: str = "OK",
    ) -> AssociationRuntimeRecord:
        if stage not in ASSOCIATION_STAGES:
            raise sab_metacognition.SABValidationError(f"invalid association stage: {stage!r}", "INVALID_STAGE")
        if stage in ("CONSUMED", "OUTCOME_CONTRIBUTING"):
            if consumed_input_digest != producer_output_digest:
                raise sab_metacognition.SABValidationError(
                    "consumed_input_digest must equal producer_output_digest",
                    "PAYLOAD_CONTINUITY_BROKEN",
                )
        rec = AssociationRuntimeRecord(
            source_slot=source_slot,
            target_slot=target_slot,
            case_id=case_id,
            case_revision=case_revision,
            stage=stage,
            producer_invocation_id=producer_invocation_id,
            producer_output_digest=producer_output_digest,
            consumer_invocation_id=consumer_invocation_id,
            consumed_input_digest=consumed_input_digest,
            authorization_grant=authorization_grant,
            outcome=outcome,
        )
        self._records.append(rec)
        return rec

    def records(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self._records]


def build_98_slot_connectivity_census(
    observed_records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Inspect all 98 slots distinguishing declared vs runtime-observed associations."""
    incoming: dict[str, list[dict[str, Any]]] = {}
    outgoing: dict[str, list[dict[str, Any]]] = {}
    for lk in JUSTIFIED_ASSOCIATION_LINKS:
        outgoing.setdefault(lk.source_slot, []).append(lk.to_dict())
        incoming.setdefault(lk.target_slot, []).append(lk.to_dict())

    obs_by_slot: dict[str, list[dict[str, Any]]] = {}
    for rec in (observed_records or []):
        obs_by_slot.setdefault(rec["source_slot"], []).append(rec)
        obs_by_slot.setdefault(rec["target_slot"], []).append(rec)

    sab_bound = set(sab_metacognition.SAB_BOUND_OPERATIONS.keys())
    hist_ops = {"L01", "L02", "L15", "L21", "L24", "L30", "U01", "U02", "U03", "U04", "U05", "U08", "U10"}
    coord_only = {"L32", "U31"}

    rows = []
    isolated_count = 0
    connected_count = 0
    for sid, sp in sorted(slot_specs._SPECS.items()):
        inc = incoming.get(sid, [])
        out = outgoing.get(sid, [])
        # Do NOT classify a slot as connected merely because it has a bound handler!
        has_declared_assoc = bool(inc or out)
        runtime_obs = obs_by_slot.get(sid, [])
        invoked = any(r["stage"] in ("EXECUTED", "CONSUMED", "OUTCOME_CONTRIBUTING") for r in runtime_obs)
        consumed = any(r["stage"] in ("CONSUMED", "OUTCOME_CONTRIBUTING") for r in runtime_obs)
        contributed = any(r["stage"] == "OUTCOME_CONTRIBUTING" for r in runtime_obs)

        if has_declared_assoc:
            connected_count += 1
        else:
            isolated_count += 1

        if sp.state in ("bound", "dedicated"):
            category = "core_42_1_bound_or_dedicated"
            native_handler = sp.callable_identity
        elif sid in sab_bound:
            category = "sab_metacognition_bound"
            native_handler = f"contract.sab_metacognition.{sab_metacognition.SAB_BOUND_OPERATIONS[sid].__name__}"
        elif sid in hist_ops:
            category = "recovered_historical_op"
            native_handler = (
                "build040_runtime.governed_experience.GovernedExperienceHub.retrieve_experience"
                if sid in ("L30", "U08")
                else f"contract.historical_cognitive_ops.{hco.RECOVERED_HISTORICAL_OPERATIONS[sid].__name__}"
            )
        elif sid in coord_only:
            category = "coordination_interface"
            native_handler = "contract.cognitive_map.ReadingMatcher" if sid == "L32" else "contract.cognitive_map.RouteAdvisor"
        else:
            category = "genuinely_isolated_generic_only"
            native_handler = None

        rows.append({
            "slot_id": sid,
            "region": sp.region,
            "registered_responsibility": sp.name,
            "actual_native_handler": native_handler,
            "category": category,
            "connected": has_declared_assoc,
            "incoming_count": len(inc),
            "outgoing_count": len(out),
            "incoming_associations": inc,
            "outgoing_associations": out,
            "runtime_observed_associations": len(runtime_obs),
            "actual_invocation_observed": invoked,
            "actual_payload_consumption_observed": consumed,
            "measurable_cognitive_contribution_observed": contributed,
            "memory_dependencies": sorted({x["memory_bucket"] for x in inc + out if x["memory_bucket"] != "none"}),
            "required_grant": sp.required_grant,
            "u09_motor_preserved": sid == "U09",
            "u37_conflict_unbound": sid == "U37",
        })

    return {
        "total_slots": 98,
        "connected_slots": connected_count,
        "genuinely_isolated_generic_only_slots": isolated_count,
        "total_justified_links": len(JUSTIFIED_ASSOCIATION_LINKS),
        "slots": rows,
    }


def _evaluate_argument_against_evidence(
    arg: Mapping[str, Any],
    evidence_snapshot: Mapping[str, Mapping[str, Any]],
    *,
    target_entity: str | None = None,
    target_event: str | None = None,
    target_scope: str | None = None,
    temporal_window: tuple[str, str] | None = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Semantic support check: verified=True alone is NEVER sufficient!"""
    ref = arg.get("source_id")
    rec = evidence_snapshot.get(ref) if isinstance(ref, str) else None
    if rec is None:
        return False, "missing_evidence_record", None
    if rec.get("verified") is not True:
        return False, "unverified_evidence", None

    # Entity identity check
    if target_entity is not None and rec.get("entity") is not None and rec.get("entity") != target_entity:
        return False, "wrong_entity", None
    if arg.get("entity") is not None and rec.get("entity") != arg.get("entity"):
        return False, "argument_entity_mismatch", None

    # Event identity check
    if target_event is not None and rec.get("event_id") is not None and rec.get("event_id") != target_event:
        return False, "wrong_event", None

    # Domain scope relevance check
    if target_scope is not None and rec.get("scope") is not None and rec.get("scope") != target_scope:
        return False, "irrelevant_scope", None

    # Temporal applicability check
    if temporal_window is not None:
        ts = rec.get("timestamp")
        if not isinstance(ts, str) or not (temporal_window[0] <= ts <= temporal_window[1]):
            return False, "outside_temporal_scope", None

    # Logical value support check (if argument specifies expected_value, observation must actually match it!)
    if "expected_value" in arg and rec.get("value") != arg["expected_value"]:
        return False, "logical_value_mismatch", None

    return True, "supported", {
        "source_id": ref,
        "claim": arg.get("claim"),
        "feature": arg.get("feature") or rec.get("feature"),
        "value": rec.get("value"),
        "entity": rec.get("entity"),
        "event_id": rec.get("event_id"),
        "mutually_exclusive_group": arg.get("mutually_exclusive_group"),
    }


def execute_opposing_argument_exchange(
    *,
    case_id: str,
    case_revision: int,
    pro_arguments: list[Mapping[str, Any]],
    con_arguments: list[Mapping[str, Any]],
    evidence_snapshot: Mapping[str, Mapping[str, Any]],
    target_entity: str | None = None,
    target_event: str | None = None,
    target_scope: str | None = None,
    temporal_window: tuple[str, str] | None = None,
    required_features: list[str] | None = None,
) -> dict[str, Any]:
    """Semantic opposing-argument reasoning across all 6 dispositions:
    PRO_SUPPORTED, CON_SUPPORTED, BOTH_COMPATIBLE, OPPOSING_CONFLICT_PRESERVED,
    ABSTAIN, and HOLD (when further evidence is required).
    """
    verified_pro: list[dict[str, Any]] = []
    verified_con: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for side_name, items, target in (("PRO", pro_arguments, verified_pro), ("CON", con_arguments, verified_con)):
        for arg in items:
            ok, reason, entry = _evaluate_argument_against_evidence(
                arg, evidence_snapshot,
                target_entity=target_entity,
                target_event=target_event,
                target_scope=target_scope,
                temporal_window=temporal_window,
            )
            if ok and entry is not None:
                entry["side"] = side_name
                target.append(entry)
            else:
                rejected.append({"side": side_name, "source_id": arg.get("source_id"), "reason": reason})

    # Check if mandatory features are missing -> HOLD
    present_features = {e.get("feature") for e in verified_pro + verified_con if e.get("feature")}
    missing_req = [f for f in (required_features or []) if f not in present_features]

    # Determine whether PRO and CON genuinely contradict or are compatible!
    genuine_conflict = False
    if verified_pro and verified_con:
        for p in verified_pro:
            for c in verified_con:
                same_group = (
                    p.get("mutually_exclusive_group") is not None
                    and p.get("mutually_exclusive_group") == c.get("mutually_exclusive_group")
                )
                same_feature_diff_val = (
                    p.get("feature") is not None
                    and p.get("feature") == c.get("feature")
                    and p.get("value") != c.get("value")
                )
                # Default opposing-argument behavior when neither feature nor group explicitly separates them
                default_conflict = (p.get("feature") is None and c.get("feature") is None and p.get("mutually_exclusive_group") is None)
                if same_group or same_feature_diff_val or default_conflict:
                    genuine_conflict = True
                    break

    conflicts = []
    if genuine_conflict:
        conflicts.append({
            "key": "opposing_hypothesis",
            "pro_sources": [x["source_id"] for x in verified_pro],
            "con_sources": [x["source_id"] for x in verified_con],
            "status": "UNRESOLVED",
        })

    case_view = {"case_id": case_id, "revision": case_revision, "conflicts": conflicts}
    l39 = sab_metacognition.L39_unresolved_contradiction_detection(case_view)
    u39 = sab_metacognition.U39_competing_explanation_review(
        l39, expected_case_id=case_id, expected_case_revision=case_revision
    )

    if missing_req and not genuine_conflict:
        disposition = "HOLD"
    elif genuine_conflict:
        disposition = "OPPOSING_CONFLICT_PRESERVED"
    elif verified_pro and verified_con:
        disposition = "BOTH_COMPATIBLE"
    elif verified_pro:
        disposition = "PRO_SUPPORTED"
    elif verified_con:
        disposition = "CON_SUPPORTED"
    else:
        disposition = "ABSTAIN"

    out = {
        "case_id": case_id,
        "case_revision": case_revision,
        "disposition": disposition,
        "missing_required_features": missing_req,
        "verified_pro": verified_pro,
        "verified_con": verified_con,
        "rejected_unverified": rejected,
        "l39": l39,
        "u39": u39,
        "authority": 0,
    }
    out["semantic_digest"] = hco.semantic_digest(out)
    return out


# ---------------------------------------------------------------------------
# Registered Operations for Suit-Gated Reciprocal Cooperation (No Arbitrary Callbacks)
# ---------------------------------------------------------------------------

def _op_disambiguate_u10(payload: Mapping[str, Any]) -> dict[str, Any]:
    res = hco.U10_disambiguate_conditions(list(payload.get("conditions") or []), dict(payload.get("facts") or {}))
    return {"request_digest": hco.semantic_digest(payload), "result": res, "slot_id": "U10"}


def _op_gate_candidates_u04(payload: Mapping[str, Any]) -> dict[str, Any]:
    u01 = hco.U01_evaluate_demonstrated_conditions(list(payload.get("candidates") or []), dict(payload.get("facts") or {}))
    u04 = hco.U04_gate_trial_candidates(u01)
    return {"request_digest": hco.semantic_digest(payload), "result": u04, "slot_id": "U04"}


REGISTERED_COOP_OPS: dict[str, Callable[[Mapping[str, Any]], dict[str, Any]]] = {
    "U10.disambiguate_conditions": _op_disambiguate_u10,
    "U04.gate_trial_candidates": _op_gate_candidates_u04,
}


def execute_governed_reciprocal_exchange(
    *,
    origin_slot: str,
    target_slot: str,
    operation_name: str,
    request_payload: Mapping[str, Any],
    principal: str,
    grants: set[str] | frozenset[str],
    expected_principal: str | None = None,
    grant_expired: bool = False,
    parent_grant_revoked: bool = False,
) -> dict[str, Any]:
    """Suit-grant-gated reciprocal exchange using ONLY registered operations."""
    admission = hco.U02_authorize_execution(
        principal, "task.run", grants,
        expected_principal=expected_principal or origin_slot,
        grant_expired=grant_expired,
        parent_grant_revoked=parent_grant_revoked,
    )
    if not admission["allowed"]:
        raise sab_metacognition.SABValidationError(
            f"Suit admission denied reciprocal exchange: {admission['reason']}",
            "UNAUTHORIZED",
        )
    if operation_name not in REGISTERED_COOP_OPS:
        raise sab_metacognition.SABValidationError(
            f"unregistered reciprocal operation: {operation_name!r}",
            "UNREGISTERED_OPERATION",
        )
    isolated_payload = copy.deepcopy(dict(request_payload))
    req_digest = hco.semantic_digest(isolated_payload)
    resp = REGISTERED_COOP_OPS[operation_name](isolated_payload)
    if resp.get("request_digest") != req_digest:
        raise sab_metacognition.SABValidationError("reciprocal payload continuity broken", "BROKEN_RECIPROCAL_BINDING")
    return {
        "origin_slot": origin_slot,
        "target_slot": target_slot,
        "operation_name": operation_name,
        "admission": admission,
        "request_digest": req_digest,
        "response_digest": hco.semantic_digest(resp),
        "response": resp,
        "verified": True,
        "authority": 0,
    }


def execute_same_bank_cooperation(bank: str, inputs: Mapping[str, Any]) -> dict[str, Any]:
    if bank == "LOWER49":
        l01 = hco.L01_interpret_task(inputs["task"])
        l02 = hco.L02_learn_applicability(
            inputs["procedure_id"],
            {"task_signature": l01["task_signature"], "required_features": l01["features"]},
            qualified_success=bool(inputs.get("qualified_success", True)),
        )
        return {"bank": "LOWER49", "chain": ["L01", "L02"], "l01": l01, "l02": l02, "consumed_signature": l02["task_signature"], "authority": 0}
    if bank == "HIGHER49":
        u01 = hco.U01_evaluate_demonstrated_conditions(inputs["candidates"], inputs["demonstrated_facts"])
        u04 = hco.U04_gate_trial_candidates(u01)
        u05 = hco.U05_select_measurements(inputs["hypotheses"], inputs["available_measurements"])
        return {"bank": "HIGHER49", "chain": ["U01", "U04", "U05"], "u01": u01, "u04": u04, "u05": u05, "authority": 0}
    raise sab_metacognition.SABValidationError(f"unknown bank: {bank!r}", "INVALID_BANK")


def execute_conditional_join(
    producer_output: Mapping[str, Any],
    condition: Callable[[Mapping[str, Any]], bool],
    consumer: Callable[[Mapping[str, Any]], dict[str, Any]],
) -> dict[str, Any]:
    if not condition(producer_output):
        return {
            "joined": False,
            "status": "HOLD_CONDITION_UNMET",
            "producer_digest": hco.semantic_digest(producer_output),
            "consumer_output": None,
            "authority": 0,
        }
    c_out = consumer(producer_output)
    return {
        "joined": True,
        "status": "CONSUMED",
        "producer_digest": hco.semantic_digest(producer_output),
        "consumer_output": c_out,
        "authority": 0,
    }


def execute_parallel_investigation(
    branches: list[tuple[str, Callable[[], dict[str, Any]]]],
) -> dict[str, Any]:
    """Run independent branches in parallel with duplicate-ID rejection, isolation,
    deterministic sorted reconciliation, and fail-closed partial-failure handling."""
    names = [name for name, _ in branches]
    if len(set(names)) != len(names):
        raise sab_metacognition.SABValidationError("duplicate branch identity in parallel investigation", "DUPLICATE_BRANCH_ID")

    results: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}

    def _run_isolated(fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        return copy.deepcopy(fn())

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(branches))) as pool:
        futs = {pool.submit(_run_isolated, fn): name for name, fn in branches}
        for fut in concurrent.futures.as_completed(futs):
            name = futs[fut]
            try:
                results[name] = fut.result()
            except Exception as exc:
                errors[name] = f"{type(exc).__name__}: {exc}"

    if errors:
        return {
            "status": "PARTIAL_BRANCH_FAILURE",
            "completion_allowed": False,
            "branch_count": len(branches),
            "failed_branches": dict(sorted(errors.items())),
            "branch_results": dict(sorted(results.items())),
            "multi_slot_review": None,
            "authority": 0,
        }

    # Deterministic sorted reconciliation order
    ordered = [results[name] for name in sorted(results)]
    review = MultiSlotReviewer.review(ordered)
    return {
        "status": "OK",
        "completion_allowed": True,
        "branch_count": len(branches),
        "failed_branches": {},
        "branch_results": dict(sorted(results.items())),
        "multi_slot_review": review,
        "authority": 0,
    }


def execute_reciprocal_exchange(
    *,
    origin_slot: str,
    target_slot: str,
    request_payload: Mapping[str, Any],
    responder: Callable[[Mapping[str, Any]], dict[str, Any]],
    authorized: bool = True,
) -> dict[str, Any]:
    """Backward-compatible wrapper; prefer execute_governed_reciprocal_exchange()."""
    if not authorized:
        raise sab_metacognition.SABValidationError("reciprocal exchange unauthorized", "UNAUTHORIZED")
    req_digest = hco.semantic_digest(request_payload)
    resp = responder(copy.deepcopy(dict(request_payload)))
    if not isinstance(resp, dict) or resp.get("request_digest") != req_digest:
        raise sab_metacognition.SABValidationError("reciprocal response failed request_digest binding", "BROKEN_RECIPROCAL_BINDING")
    return {
        "origin_slot": origin_slot,
        "target_slot": target_slot,
        "request_digest": req_digest,
        "response_digest": hco.semantic_digest(resp),
        "response": resp,
        "verified": True,
        "authority": 0,
    }


def route_common_rare_association(
    edges: list[cognitive_map.AssociationEdge],
    origin: str,
    target: str,
    *,
    direction: str = "common_to_rare",
) -> cognitive_map.AssociationEdge | None:
    eligible = [
        e for e in edges
        if e.enabled and e.origin_specialty == origin and e.target_specialty == target and e.uses < e.max_uses
    ]
    if not eligible:
        return None
    if direction == "common_to_rare":
        return sorted(eligible, key=lambda e: (len(e.permitted_scope), -e.uses, e.edge_id))[0]
    if direction == "rare_to_common":
        return sorted(eligible, key=lambda e: (-len(e.permitted_scope), -e.uses, e.edge_id))[0]
    raise sab_metacognition.SABValidationError(f"invalid association direction: {direction!r}", "INVALID_DIRECTION")
