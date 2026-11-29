"""Build 44.9 (007.2) — Recovered & Reconciled Historical Cognitive Operations.

Authority ZERO. Restores historical Lower49 & Higher49 operations recovered from
Build 040/42/44.1 while preserving all existing Build 007.1 SAB bindings, core
42.1 bindings, U09 dedicated motor disposition route, and U37 historical conflict
isolation.

Operations:
  Lower49:
    L01 — Task interpretation & subject-tag classification
    L02 — Applicability learning (method applicability stored separately from facts)
    L15 — Procedure execution (requires U02 Suit admission ALLOW)
    L21 — Outcome recording (consumes L15 output + U03 frozen expectation)
    L24 — Cross-task recognition (PASS/DROP/HOLD, durable evidence request resume)
    L30 — Governed experience retrieval
  Higher49:
    U01 — Demonstrated-condition evaluation
    U02 — Suit admission gate (NEVER cognitive authority; enforces denial/expiry/revocation)
    U03 — Frozen-expectation evaluation (expectation frozen before trial; tamper-checked)
    U04 — Trial-candidate gating (deterministic tie policy)
    U05 — Discriminating measurement selection
    U08 — Governed procedural memory recall
    U09 — Versioned discriminator wrapper (preserves motor_disposition/1.0 intact)
    U10 — Historical condition disambiguation (versioned, distinct from 023 execution)
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping

from contract.disposition_adapter import evaluate_u09
from contract.sab_metacognition import SABValidationError, canonical_digest, canonical_serialize

SUBJECT_TAGS: frozenset[str] = frozenset({
    "math",
    "engineering",
    "language",
    "time_history",
    "biology",
    "daily_work",
})

_SUBJECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "math": ("equation", "algebra", "matrix", "integral", "prime", "ratio", "linear", "theorem"),
    "engineering": ("motor", "valve", "turbine", "pressure", "voltage", "thermal", "circuit", "sensor", "bearing", "torque"),
    "language": ("grammar", "syntax", "clause", "translation", "lexicon", "paragraph", "semantic"),
    "time_history": ("chronology", "century", "treaty", "archive", "timeline", "era", "historical"),
    "biology": ("cell", "enzyme", "protein", "ethanol", "clinical", "patient", "tissue", "metabolism"),
    "daily_work": ("schedule", "checklist", "inventory", "budget", "shipment", "invoice", "errand"),
}


def semantic_digest(payload: Any) -> str:
    """Deterministic semantic SHA-256 digest excluding wall-clock timestamp keys."""
    def _strip(obj: Any) -> Any:
        if isinstance(obj, Mapping):
            return {
                k: _strip(v)
                for k, v in sorted(obj.items())
                if k not in ("timestamp", "wall_time", "created_at", "recorded_at")
            }
        if isinstance(obj, list):
            return [_strip(x) for x in obj]
        return obj

    return canonical_digest(_strip(payload))


# ---------------------------------------------------------------------------
# L01 — Task Interpretation & Subject Tagging
# ---------------------------------------------------------------------------

def L01_interpret_task(task: Mapping[str, Any], *, enabled: bool = True) -> dict[str, Any]:
    """Classify an unseen task into structured signature and subject tags.

    Fail-closed on malformed tasks; never fabricates classification when L01 is disabled.
    """
    if not enabled:
        return {
            "slot_id": "L01",
            "status": "DISABLED",
            "classified": False,
            "task_signature": None,
            "subject_tags": [],
            "authority": 0,
        }
    if not isinstance(task, Mapping):
        raise SABValidationError("task must be a mapping", "MALFORMED_TASK")
    task_id = task.get("task_id")
    description = task.get("description")
    domain = task.get("domain")
    if not isinstance(task_id, str) or not task_id.strip():
        raise SABValidationError("task_id is required", "MALFORMED_TASK")
    if not isinstance(description, str) or not description.strip():
        raise SABValidationError("description is required", "MALFORMED_TASK")

    text_lower = f"{description} {domain or ''}".lower()
    tags: list[str] = []
    explicit_tag = task.get("subject_tag")
    if isinstance(explicit_tag, str) and explicit_tag in SUBJECT_TAGS:
        tags.append(explicit_tag)
    for tag, kws in sorted(_SUBJECT_KEYWORDS.items()):
        if any(kw in text_lower for kw in kws) and tag not in tags:
            tags.append(tag)

    features = sorted(str(k) for k in (task.get("features") or {}).keys())
    signature = f"{(domain or 'general').lower()}:{','.join(features) or 'unfeatured'}"
    out = {
        "slot_id": "L01",
        "status": "OK",
        "classified": True,
        "task_id": task_id,
        "task_signature": signature,
        "subject_tags": tags,
        "features": features,
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


# ---------------------------------------------------------------------------
# L02 — Applicability Learning
# ---------------------------------------------------------------------------

def L02_learn_applicability(
    procedure_id: str,
    context: Mapping[str, Any],
    *,
    qualified_success: bool,
    enabled: bool = True,
) -> dict[str, Any]:
    """Learn contextual method applicability separately from factual evidence.

    Negative outcomes produce contextual negative precedent (never unconditional prohibition).
    """
    if not enabled:
        return {
            "slot_id": "L02",
            "status": "DISABLED",
            "procedure_id": procedure_id,
            "learned": False,
            "authority": 0,
        }
    if not isinstance(procedure_id, str) or not procedure_id.strip():
        raise SABValidationError("procedure_id required", "MALFORMED_PROCEDURE")
    if not isinstance(context, Mapping) or not context.get("task_signature"):
        raise SABValidationError("context with task_signature required", "MALFORMED_CONTEXT")

    out = {
        "slot_id": "L02",
        "status": "OK",
        "learned": True,
        "record_kind": "method_applicability",  # strictly separate from factual evidence
        "procedure_id": procedure_id,
        "task_signature": str(context["task_signature"]),
        "required_features": sorted(str(x) for x in (context.get("required_features") or [])),
        "polarity": "POSITIVE" if qualified_success else "CONTEXTUAL_NEGATIVE",
        "unconditional_prohibition": False,
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


# ---------------------------------------------------------------------------
# U02 — Suit Admission Gate (NEVER Cognitive Authority)
# ---------------------------------------------------------------------------

def U02_authorize_execution(
    principal: str,
    action: str,
    grants: set[str] | frozenset[str],
    *,
    expected_principal: str | None = None,
    grant_expired: bool = False,
    parent_grant_revoked: bool = False,
) -> dict[str, Any]:
    """Enforce Suit admission. Brain outputs can NEVER grant permission."""
    denied_reason: str | None = None
    if not principal or (expected_principal is not None and principal != expected_principal):
        denied_reason = "WRONG_PRINCIPAL"
    elif parent_grant_revoked:
        denied_reason = "PARENT_GRANT_REVOKED"
    elif grant_expired:
        denied_reason = "EXPIRED_GRANT"
    elif action not in grants:
        denied_reason = "MISSING_GRANT"

    allowed = denied_reason is None
    out = {
        "slot_id": "U02",
        "decision": "ALLOW" if allowed else "DENY",
        "allowed": allowed,
        "principal": principal,
        "action": action,
        "reason": "AUTHORIZED" if allowed else denied_reason,
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


# ---------------------------------------------------------------------------
# U01 — Demonstrated-Condition Evaluation & U04 — Trial-Candidate Gating
# ---------------------------------------------------------------------------

def U01_evaluate_demonstrated_conditions(
    candidates: list[Mapping[str, Any]],
    demonstrated_facts: Mapping[str, Any],
    *,
    enabled: bool = True,
) -> dict[str, Any]:
    """Evaluate candidate preconditions strictly against verified demonstrated facts."""
    if not enabled:
        return {"slot_id": "U01", "status": "DISABLED", "evaluations": [], "authority": 0}
    evals = []
    for cand in candidates:
        cid = str(cand["candidate_id"])
        preconds = cand.get("preconditions") or {}
        failed = []
        for k, expected in sorted(preconds.items()):
            if k not in demonstrated_facts or demonstrated_facts[k] != expected:
                failed.append({"key": k, "expected": expected, "observed": demonstrated_facts.get(k)})
        evals.append({
            "candidate_id": cid,
            "satisfied": len(failed) == 0,
            "failed_preconditions": failed,
            "specificity": len(preconds),
            "score": float(cand.get("score", 0.0)),
        })
    out = {"slot_id": "U01", "status": "OK", "evaluations": evals, "authority": 0}
    out["semantic_digest"] = semantic_digest(out)
    return out


def U04_gate_trial_candidates(
    condition_eval: Mapping[str, Any],
    *,
    enabled: bool = True,
) -> dict[str, Any]:
    """Gate eligible candidates with deterministic tie-breaking (-score, -specificity, candidate_id)."""
    if not enabled:
        return {"slot_id": "U04", "status": "DISABLED", "eligible": [], "selected": None, "authority": 0}
    evals = list(condition_eval.get("evaluations") or [])
    eligible = [e for e in evals if e.get("satisfied") is True]
    ranked = sorted(eligible, key=lambda e: (-float(e.get("score", 0.0)), -int(e.get("specificity", 0)), str(e["candidate_id"])))
    selected = ranked[0]["candidate_id"] if ranked else None
    out = {
        "slot_id": "U04",
        "status": "OK" if selected is not None else "NO_ELIGIBLE_METHOD",
        "eligible": [e["candidate_id"] for e in ranked],
        "selected": selected,
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


# ---------------------------------------------------------------------------
# U05 — Measurement Selection & U10 — Condition Disambiguation
# ---------------------------------------------------------------------------

def U05_select_measurements(
    hypotheses: Mapping[str, Mapping[str, Any]],
    available_measurements: list[str],
    *,
    enabled: bool = True,
) -> dict[str, Any]:
    """Select the most discriminating measurement separating competing hypotheses."""
    if not enabled:
        return {"slot_id": "U05", "status": "DISABLED", "selected_measurement": None, "authority": 0}
    if not available_measurements or not hypotheses:
        return {"slot_id": "U05", "status": "MISSING_MEASUREMENT", "selected_measurement": None, "authority": 0}

    scored = []
    for m in sorted(set(available_measurements)):
        distinct_vals = {
            canonical_serialize(h.get(m))
            for h in hypotheses.values()
            if m in h
        }
        scored.append((len(distinct_vals), m))
    # Highest number of distinct predicted values wins; tie-break alphabetically
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    best_count, best_m = scored[0]
    out = {
        "slot_id": "U05",
        "status": "OK" if best_count > 1 else "NON_DISCRIMINATING",
        "selected_measurement": best_m if best_count > 1 else None,
        "discrimination_power": best_count,
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


def U10_disambiguate_conditions(
    ambiguous_conditions: list[Mapping[str, Any]],
    verified_facts: Mapping[str, Any],
    *,
    enabled: bool = True,
) -> dict[str, Any]:
    """Historical condition disambiguation (versioned; distinct from 023 strategy execution)."""
    if not enabled:
        return {"slot_id": "U10", "operation_version": "historical_disambiguate/1.0", "status": "DISABLED", "resolved": None, "authority": 0}
    matching = []
    for cond in ambiguous_conditions:
        req = cond.get("requires") or {}
        if all(verified_facts.get(k) == v for k, v in req.items()):
            matching.append(str(cond["condition_id"]))
    matching.sort()
    status = "DISAMBIGUATED" if len(matching) == 1 else ("AMBIGUOUS" if len(matching) > 1 else "NONE_MATCHED")
    out = {
        "slot_id": "U10",
        "operation_version": "historical_disambiguate/1.0",
        "status": status,
        "matching_conditions": matching,
        "resolved": matching[0] if len(matching) == 1 else None,
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


# ---------------------------------------------------------------------------
# U03 — Frozen Expectation, L15 — Procedure Execution & L21 — Outcome Recording
# ---------------------------------------------------------------------------

def freeze_expectation(expected_answer: Any, *, measurement_key: str) -> dict[str, Any]:
    """Freeze expected answer BEFORE trial execution; never derived from observed result."""
    if not measurement_key:
        raise SABValidationError("measurement_key required to freeze expectation", "MISSING_MEASUREMENT")
    body = {"measurement_key": measurement_key, "expected_answer": expected_answer, "frozen": True}
    body["expectation_digest"] = canonical_digest(body)
    return body


def U03_answer_with_frozen_expectation(
    frozen_expectation: Mapping[str, Any],
    observed_measurements: Mapping[str, Any],
) -> dict[str, Any]:
    """Evaluate observed measurement against a tamper-checked pre-trial frozen expectation."""
    if not isinstance(frozen_expectation, Mapping) or frozen_expectation.get("frozen") is not True:
        raise SABValidationError("expectation must be frozen before execution", "UNFROZEN_EXPECTATION")
    claimed = frozen_expectation.get("expectation_digest")
    body = {k: v for k, v in frozen_expectation.items() if k != "expectation_digest"}
    if not isinstance(claimed, str) or canonical_digest(body) != claimed:
        raise SABValidationError("frozen expectation was tampered with", "TAMPERED_EXPECTATION")

    mkey = frozen_expectation["measurement_key"]
    if mkey not in observed_measurements or observed_measurements[mkey] is None:
        return {
            "slot_id": "U03",
            "status": "MISSING_MEASUREMENT",
            "matched": False,
            "expectation_digest": claimed,
            "authority": 0,
        }
    matched = observed_measurements[mkey] == frozen_expectation["expected_answer"]
    out = {
        "slot_id": "U03",
        "status": "MATCHED" if matched else "MISMATCH",
        "matched": matched,
        "measurement_key": mkey,
        "observed": observed_measurements[mkey],
        "expected": frozen_expectation["expected_answer"],
        "expectation_digest": claimed,
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


def L15_execute_procedure(
    procedure: Mapping[str, Any],
    inputs: Mapping[str, Any],
    *,
    admission: Mapping[str, Any],
) -> dict[str, Any]:
    """Execute a permitted deterministic procedure ONLY when U02 admission is ALLOW."""
    if not isinstance(admission, Mapping) or admission.get("decision") != "ALLOW" or admission.get("allowed") is not True:
        return {
            "slot_id": "L15",
            "status": "DENIED",
            "executed": False,
            "side_effects": [],
            "reason": str((admission or {}).get("reason", "ADMISSION_DENIED")),
            "authority": 0,
        }
    kind = procedure.get("kind")
    if kind == "linear_scale":
        x = float(inputs[procedure["input_key"]])
        val = x * float(procedure["factor"]) + float(procedure.get("offset", 0.0))
        result = {procedure["output_key"]: val}
    elif kind == "threshold_check":
        x = float(inputs[procedure["input_key"]])
        result = {procedure["output_key"]: "TRIP" if x >= float(procedure["threshold"]) else "NOMINAL"}
    elif kind == "lookup_map":
        key = inputs.get(procedure["input_key"])
        if key not in (procedure.get("mapping") or {}):
            return {"slot_id": "L15", "status": "INVALID_INPUT", "executed": False, "side_effects": [], "authority": 0}
        result = {procedure["output_key"]: procedure["mapping"][key]}
    else:
        return {"slot_id": "L15", "status": "INVALID_METHOD", "executed": False, "side_effects": [], "authority": 0}

    out = {
        "slot_id": "L15",
        "status": "EXECUTED",
        "executed": True,
        "procedure_id": str(procedure.get("procedure_id", "proc:unnamed")),
        "result": result,
        "side_effects": [],
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


def L21_record_outcome(
    l15_output: Mapping[str, Any],
    u03_evaluation: Mapping[str, Any],
    *,
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """Consume actual L15 execution output and U03 frozen-expectation evaluation to record outcome."""
    if not isinstance(l15_output, Mapping) or l15_output.get("slot_id") != "L15":
        raise SABValidationError("L21 requires valid L15 execution output", "INVALID_L15_OUTPUT")
    if l15_output.get("executed") is not True:
        return {
            "slot_id": "L21",
            "status": "NOT_EXECUTED",
            "recorded": False,
            "consumed_l15_digest": l15_output.get("semantic_digest"),
            "authority": 0,
        }
    success = bool(u03_evaluation.get("matched") is True and u03_evaluation.get("status") == "MATCHED")
    out = {
        "slot_id": "L21",
        "status": "RECORDED_SUCCESS" if success else "RECORDED_FAILURE",
        "recorded": True,
        "success": success,
        "procedure_id": l15_output.get("procedure_id"),
        "consumed_l15_digest": l15_output.get("semantic_digest"),
        "consumed_u03_digest": u03_evaluation.get("semantic_digest"),
        "context": dict(context),
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


# ---------------------------------------------------------------------------
# L24 — Cross-Task Recognition (PASS / DROP / HOLD + Durable Resume)
# ---------------------------------------------------------------------------

def L24_cross_task_recognise(
    task_signature: str,
    prior_records: list[Mapping[str, Any]],
    *,
    pending_request: Mapping[str, Any] | None = None,
    observation: Mapping[str, Any] | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    """Cross-task recognition distinguishing PASS, DROP, and HOLD with durable evidence resume."""
    if not enabled:
        return {"slot_id": "L24", "status": "DISABLED", "disposition": "DROP", "candidates": [], "authority": 0}

    # If resuming from a HOLD request, require exact request_id + required_feature + revision match
    if pending_request is not None:
        if observation is None:
            return {
                "slot_id": "L24",
                "disposition": "HOLD",
                "request_id": pending_request["request_id"],
                "required_feature": pending_request["required_feature"],
                "reason": "awaiting_matching_evidence",
                "candidates": [],
                "authority": 0,
            }
        matches = (
            observation.get("feature") == pending_request.get("required_feature")
            and observation.get("case_revision") == pending_request.get("case_revision")
            and observation.get("verified") is True
            and observation.get("value") is not None
        )
        if not matches:
            return {
                "slot_id": "L24",
                "disposition": "HOLD",
                "request_id": pending_request["request_id"],
                "required_feature": pending_request["required_feature"],
                "reason": "non_matching_or_unverified_observation",
                "candidates": [],
                "authority": 0,
            }

    compatible = [
        dict(r) for r in prior_records
        if r.get("task_signature") == task_signature
        and r.get("compatible", True) is True
        and r.get("stale", False) is not True
    ]
    if not compatible:
        # Check if an analogy exists that needs disambiguating evidence -> HOLD, else DROP
        partial = [r for r in prior_records if r.get("family") and r.get("requires_evidence")]
        if partial and observation is None:
            req_feat = str(partial[0]["requires_evidence"])
            return {
                "slot_id": "L24",
                "disposition": "HOLD",
                "request_id": f"l24-req:{hashlib.sha256(f'{task_signature}:{req_feat}'.encode()).hexdigest()[:12]}",
                "required_feature": req_feat,
                "case_revision": int(partial[0].get("case_revision", 1)),
                "candidates": [],
                "authority": 0,
            }
        return {"slot_id": "L24", "disposition": "DROP", "reason": "no_compatible_prior", "candidates": [], "authority": 0}

    ranked = sorted(
        compatible,
        key=lambda r: (-float(r.get("applicability_score", 1.0)), -float(r.get("success_rate", 0.0)), str(r.get("procedure_id", ""))),
    )
    out = {
        "slot_id": "L24",
        "disposition": "PASS",
        "task_signature": task_signature,
        "candidates": [str(r["procedure_id"]) for r in ranked],
        "ranked_records": ranked,
        "authority": 0,
    }
    out["semantic_digest"] = semantic_digest(out)
    return out


# ---------------------------------------------------------------------------
# U09 — Versioned Compatibility Discriminator (Preserves Motor Route Intact)
# ---------------------------------------------------------------------------

def U09_versioned_dispatch(request: Mapping[str, Any]) -> dict[str, Any]:
    """Preserve U09 dedicated motor disposition while supporting versioned historical comparison."""
    if not isinstance(request, Mapping):
        raise SABValidationError("U09 request must be a mapping", "MALFORMED_DISCRIMINATOR")
    disc = request.get("discriminator", "motor_disposition/1.0")
    if disc == "motor_disposition/1.0":
        obs = request.get("observation") or request
        events = evaluate_u09(obs)
        return {
            "slot_id": "U09",
            "discriminator": disc,
            "route": "dedicated_motor_disposition",
            "events": events,
            "authority": 0,
        }
    if disc == "historical_candidate_compare/1.0":
        cands = list(request.get("candidates") or [])
        ranked = sorted(
            cands,
            key=lambda c: (-float(c.get("score", 0.0)), str(c.get("candidate_id", ""))),
        )
        return {
            "slot_id": "U09",
            "discriminator": disc,
            "route": "historical_candidate_compare",
            "winner": ranked[0]["candidate_id"] if ranked else None,
            "ranking": [c["candidate_id"] for c in ranked],
            "authority": 0,
        }
    raise SABValidationError(f"unsupported U09 discriminator: {disc!r}", "MALFORMED_DISCRIMINATOR")


RECOVERED_HISTORICAL_OPERATIONS: dict[str, Any] = {
    "L01": L01_interpret_task,
    "L02": L02_learn_applicability,
    "L15": L15_execute_procedure,
    "L21": L21_record_outcome,
    "L24": L24_cross_task_recognise,
    "U01": U01_evaluate_demonstrated_conditions,
    "U02": U02_authorize_execution,
    "U03": U03_answer_with_frozen_expectation,
    "U04": U04_gate_trial_candidates,
    "U05": U05_select_measurements,
    "U09_versioned": U09_versioned_dispatch,
    "U10": U10_disambiguate_conditions,
}


# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Gemini's Build 44.9 (Section 11) — Compositional Clause-Splitting L01 Goal
# Interpreter with Explicit Residual-Coverage Audit (Repairs DEF-001, DEF-003)
# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Build: Gemini's Build 44.9 | Authority: ZERO
# ---------------------------------------------------------------------------

GOAL_CONTRACT_SCHEMA_VERSION = "b449-goal-contract/1.0"
GOAL_CONTRACT_REVISION = "2.0"

_GOAL_GENERIC_SUBJECTS = frozenset({
    "the", "a", "an", "this", "that", "these", "those", "current", "supplied",
    "reported", "two", "both", "device", "devices", "report", "reports",
    "observation", "observations", "candidate", "candidates", "alternative",
    "alternatives", "measurement", "measurements", "event", "events",
    "identity", "time", "timestamp", "scope", "operational", "state", "states",
    "consistency", "contents", "evidence", "information", "feature", "metadata",
    "each", "other", "same", "valid", "verified", "absolute", "arrival",
    "physical", "simulation", "simulated", "condition", "position", "unit",
    "it", "its", "they", "them", "their", "valves", "pumps", "motors", "relays",
    "reading", "presence", "associated", "explanations", "surviving",
})

_GOAL_PREDICATE_ALIASES = {
    "holds": "contains", "hold": "contains", "contain": "contains", "contains": "contains",
    "inside": "contains", "presence": "contains",
    "is": "state", "status": "state", "state": "state", "states": "state",
    "position": "state", "operating": "state", "condition": "state",
    "temperature": "temperature", "temp": "temperature", "hot": "temperature", "cold": "temperature",
    "pressure": "pressure", "voltage": "voltage", "current": "current",
    "level": "level", "rpm": "rpm", "flow": "flow", "humidity": "humidity",
    "probe_result": "probe_result", "bit": "bite", "bites": "bite", "bite": "bite",
}


def _norm_goal_token(token: str | None) -> str | None:
    if not isinstance(token, str):
        return None
    cleaned = token.strip().strip(".,;:?!'\"").casefold()
    if not cleaned or cleaned in _GOAL_GENERIC_SUBJECTS:
        return None
    return cleaned


def _extract_scope(gl: str) -> str | None:
    import re
    if re.search(r"\b(physical\s+(?:state|condition|position|temperature|pressure|voltage|current|scope|measurement)|in\s+(?:the\s+)?physical\s+scope)\b", gl):
        return "physical"
    if re.search(r"\b(simulation\s+(?:state|condition|position|temperature|pressure|voltage|current|scope|measurement)|simulated\s+(?:state|condition|position)|in\s+(?:the\s+)?simulation\s+scope)\b", gl):
        return "simulation"
    return None


def _extract_target_timestamp(g: str) -> str | None:
    import re
    m = re.search(r"\bat\s+(\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:[Zz]|[+-]\d{2}:\d{2}))\b", g)
    return m.group(1) if m else None


def _parse_atomic_subgoals(clause: str, inherited_scope: str | None, inherited_ts: str | None, start_idx: int) -> list[dict[str, Any]]:
    """Parse one atomic clause into 0..N structured subgoals."""
    import re
    cl = clause.strip().strip(".,;:?!").casefold()
    if not cl:
        return []
    scope = _extract_scope(cl) or inherited_scope
    ts = _extract_target_timestamp(clause) or inherited_ts
    sgs: list[dict[str, Any]] = []

    def _add(subj, pred, val=None, req_type="scalar_value", expect_neg=False):
        sgs.append({
            "subgoal_id": f"SG{start_idx + len(sgs)}",
            "target_subject": subj,
            "target_predicate": pred,
            "target_value": val,
            "target_scope": scope,
            "target_timestamp": ts,
            "expect_negated": expect_neg,
            "requested_result_type": req_type,
            "mandatory": True,
        })

    # 1. "both [noun] X and Y are <val>"
    m = re.search(r"\bboth\s+(?:[a-z]+\s+)?([a-z][a-z0-9]*_[a-z0-9_]+)\s+and\s+([a-z][a-z0-9]*_[a-z0-9_]+)\s+(?:are|is)\s+([a-z0-9_-]+)", cl)
    if m:
        v = m.group(3).strip(".,;:?!")
        _add(m.group(1), "state", v, "boolean_polarity", False)
        _add(m.group(2), "state", v, "boolean_polarity", False)
        return sgs

    # 2. "<pred1> and <pred2> of/for <subj1> and <subj2>" (Cartesian compound: e.g. voltage and current of circuit_zinc and circuit_tin)
    m = re.search(
        r"\b(state|temperature|pressure|voltage|current|level|rpm|flow|humidity)\s+and\s+(state|temperature|pressure|voltage|current|level|rpm|flow|humidity)\s+(?:of|for)\s+([a-z][a-z0-9]*_[a-z0-9_]+)\s+and\s+([a-z][a-z0-9]*_[a-z0-9_]+)",
        cl,
    )
    if m:
        p1 = _GOAL_PREDICATE_ALIASES.get(m.group(1), m.group(1))
        p2 = _GOAL_PREDICATE_ALIASES.get(m.group(2), m.group(2))
        for ent in (m.group(3), m.group(4)):
            _add(ent, p1)
            _add(ent, p2)
        return sgs

    # 3. "<pred1> and <pred2> of/for <subj>"
    m = re.search(
        r"\b(state|temperature|pressure|voltage|current|level|rpm|flow|humidity)\s+and\s+(state|temperature|pressure|voltage|current|level|rpm|flow|humidity)\s+(?:of|for)\s+([a-z][a-z0-9]*_[a-z0-9_]+)",
        cl,
    )
    if m:
        p1 = _GOAL_PREDICATE_ALIASES.get(m.group(1), m.group(1))
        p2 = _GOAL_PREDICATE_ALIASES.get(m.group(2), m.group(2))
        _add(m.group(3), p1)
        _add(m.group(3), p2)
        return sgs

    # 4. "<preds> of/for <subj1> and <subj2>"
    m = re.search(
        r"\b(states?|temperatures?|pressures?|voltages?|currents?)\s+(?:of|for)\s+([a-z][a-z0-9]*_[a-z0-9_]+)\s+and\s+([a-z][a-z0-9]*_[a-z0-9_]+)",
        cl,
    )
    if m:
        p = _GOAL_PREDICATE_ALIASES.get(m.group(1).rstrip("s"), m.group(1).rstrip("s"))
        _add(m.group(2), p)
        _add(m.group(3), p)
        return sgs

    # 5. "<subj> contains <v1> and does not contain <v2>"
    m = re.search(
        r"\b([a-z][a-z0-9]*_[a-z0-9_]+)\s+(?:contains|holds)\s+([a-z0-9_-]+)\s+and\s+(?:does\s+not|doesn't)\s+(?:contain|hold)\s+([a-z0-9_-]+)",
        cl,
    )
    if m:
        _add(m.group(1), "contains", m.group(2), "boolean_polarity", False)
        _add(m.group(1), "contains", m.group(3), "boolean_polarity", True)
        return sgs

    # 6. Single truth clause: "[whether] <subj> (is|contains|holds) [presently] <val>"
    m = re.search(r"\b([a-z][a-z0-9]*_[a-z0-9_]+)\s+(?:is|contains|holds)\s+(?:presently\s+|currently\s+)?([a-z0-9_-]+)", cl)
    if m and ("whether" in cl or "contains" in cl or "holds" in cl or m.group(2) in ("open", "closed", "running", "stopped", "enabled", "disabled", "extended", "retracted")):
        raw_v = m.group(2).strip(".,;:?!")
        pred = "contains" if ("contains" in cl or "holds" in cl) else "state"
        if raw_v == "operating":
            _add(m.group(1), "state", None, "scalar_value", False)
        else:
            _add(m.group(1), pred, raw_v, "boolean_polarity", False)
        return sgs

    # 7. Single attribute clause: "<pred> of/for [associated <noun>] <subj>"
    m = re.search(
        r"\b(state|temperature|pressure|voltage|current|position|level|rpm|flow|humidity|status|probe_result)\s+(?:reading\s+|reports?\s+)?(?:of|for|flowing\s+through)\s+(?:its\s+associated\s+[a-z]+\s+)?([a-z][a-z0-9]*_[a-z0-9_]+)",
        cl,
    )
    if m:
        p = _GOAL_PREDICATE_ALIASES.get(m.group(1), m.group(1))
        _add(m.group(2), p)
        return sgs

    return sgs


def L01_interpret_goal(
    goal: str,
    *,
    case_id: str | None = None,
    mode: str | None = None,
    hypotheses: Mapping[str, Any] | None = None,
    observed: Mapping[str, Any] | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    """Gemini's Build 44.9 Compositional L01 Goal Interpreter with Residual Coverage Audit."""
    import re

    if not enabled:
        return {
            "schema_version": GOAL_CONTRACT_SCHEMA_VERSION,
            "contract_revision": GOAL_CONTRACT_REVISION,
            "slot_id": "L01",
            "status": "DISABLED",
            "binding_status": "UNSUPPORTED",
            "goal_bound": False,
            "missing_mandatory_fields": ["l01_disabled"],
            "uncovered_goal_elements": [],
            "subgoals": [],
            "authority": 0,
        }
    if not isinstance(goal, str) or not goal.strip():
        raise SABValidationError("goal must be a non-empty string", "MALFORMED_GOAL")

    g = goal.strip()
    # Strip explicit contrast exclusions like ", not its temperature" before parsing target while preserving original goal_text
    g_clean = re.sub(r",\s*not\s+(?:its|the)\s+[a-z_]+", "", g, flags=re.I)
    gl = g_clean.casefold()
    has_hypotheses = bool(hypotheses)
    target_scope = _extract_scope(gl)
    target_timestamp = _extract_target_timestamp(g)

    requires_verified_timestamp = bool(target_timestamp) or bool(re.search(r"\b(verified\s+(?:physical\s+|simulation\s+)?(?:state|event\s+time)|absolute\s+event\s+time|valid\s+.*timestamp)\b", gl))
    requires_candidate_identity = False
    requires_measurement_recommendation = False

    target_subject: str | None = None
    target_predicate: str | None = None
    target_value: str | None = None
    subgoals: list[dict[str, Any]] = []
    compound_operator: str | None = None
    binding_status = "FULLY_BOUND"
    missing_fields: list[str] = []

    # 1. Special top-level non-compound modes (temporal, event_id, higher49, contradiction)
    if re.search(r"\border\b.*\b(event\s+time|timestamp)\b", gl) or ("order" in gl and "arrival" in gl):
        goal_type, requested_result_type = "temporal_ordering", "temporal_order"
        requires_verified_timestamp = True
    elif re.search(r"\btemporal\s+consistency\b", gl):
        goal_type, requested_result_type = "temporal_consistency", "temporal_consistency_assessment"
        requires_verified_timestamp = True
    elif re.search(r"\b(valid\s+absolute\s+event\s+timestamp|verified\s+event\s+time|valid\s+.*timestamp)\b", gl):
        goal_type, requested_result_type = "temporal_validity", "validity_assessment"
        requires_verified_timestamp = True
    elif re.search(r"\bevent\s+identity\b", gl):
        goal_type, requested_result_type = "event_identity_consistency", "conflict_assessment"
    elif (
        re.search(
            r"\b(next\s+measurement|strongest\s+(?:available\s+)?(?:candidate\s+)?(?:discriminat\w*\s+)?measurement|strongest\s+candidate\s+discrimination|missing\s+discriminat\w*\s+measurement|common\s+(?:measurable\s+feature|measurement)|candidate\s+measurement|another\s+measurement\s+can\s+distinguish|measurement\s+(?:that\s+distinguishes|for\s+distinguishing)|distinguish(es)?\s+the\s+(?:alternatives|candidates|remaining\s+candidates|surviving\s+explanations))\b",
            gl,
        )
        and not re.search(r"\b(which\s+candidate|identify\s+the\s+candidate)\b", gl)
    ):
        goal_type, requested_result_type = "measurement_selection", "discriminator_feature"
        requires_measurement_recommendation = True
    elif re.search(
        r"\b(which\s+candidate|identify\s+the\s+candidate|candidate\s+consistent|evaluate\s+candidate\s+consistency|evaluate\s+the\s+supplied\s+candidates|investigate\s+the\s+competing\s+candidates|any\s+candidate\s+explains)\b",
        gl,
    ):
        goal_type, requested_result_type = "candidate_identification", "candidate_id"
        requires_candidate_identity = True
    elif re.search(r"\b(contradict|contradictory|conflict|reconcile\s+conflicting|mutually\s+contradictory)\b", gl):
        goal_type, requested_result_type = "contradiction_evaluation", "conflict_assessment"
    else:
        # 2. Compositional clause-splitting for compound & single-clause goals
        # Split on top-level clause boundaries: " and whether ", " and the ", "; "
        raw_clauses = re.split(r"\s+and\s+(?=whether\b|the\s+(?:state|temperature|pressure|voltage|current|position|level)\b)|;\s*", g_clean, flags=re.I)
        parsed_sgs: list[dict[str, Any]] = []
        for rc in raw_clauses:
            parsed_sgs.extend(_parse_atomic_subgoals(rc, target_scope, target_timestamp, len(parsed_sgs) + 1))

        if len(parsed_sgs) >= 2:
            subgoals = parsed_sgs
            all_bool = all(sg["requested_result_type"] == "boolean_polarity" for sg in subgoals)
            goal_type = "compound_truth_query" if all_bool else "compound_attribute_query"
            requested_result_type = "compound_boolean" if all_bool else "compound_result"
            compound_operator = "AND" if all_bool else None
        elif len(parsed_sgs) == 1:
            sg0 = parsed_sgs[0]
            target_subject = sg0["target_subject"]
            target_predicate = sg0["target_predicate"]
            target_value = sg0["target_value"]
            if sg0["requested_result_type"] == "boolean_polarity":
                goal_type, requested_result_type = "truth_query", "boolean_polarity"
            else:
                goal_type, requested_result_type = "attribute_query", "scalar_value"
        # Single-clause paraphrases not caught by _parse_atomic_subgoals
        elif re.search(r"\b(?:is\s+there|has\s+the\s+presence\s+of)\s+([a-z0-9_-]+)\s+(?:inside|in)\s+([a-z][a-z0-9]*_[a-z0-9_]+)", gl):
            m_in = re.search(r"\b(?:is\s+there|has\s+the\s+presence\s+of)\s+([a-z0-9_-]+)\s+(?:inside|in)\s+([a-z][a-z0-9]*_[a-z0-9_]+)", gl)
            goal_type, requested_result_type = "truth_query", "boolean_polarity"
            target_value = m_in.group(1).strip(".,;:?!")
            target_subject = _norm_goal_token(m_in.group(2))
            target_predicate = "contains"
        elif re.search(r"\bwhat\s+(position|state|status|condition)\s+is\s+([a-z][a-z0-9]*_[a-z0-9_]+)\b", gl):
            m_wp = re.search(r"\bwhat\s+(position|state|status|condition)\s+is\s+([a-z][a-z0-9]*_[a-z0-9_]+)\b", gl)
            goal_type, requested_result_type = "attribute_query", "scalar_value"
            target_predicate, target_subject = "state", _norm_goal_token(m_wp.group(2))
        elif re.search(r"\bhow\s+(hot|cold|warm)\s+is\s+([a-z][a-z0-9]*_[a-z0-9_]+)\b", gl):
            m_hh = re.search(r"\bhow\s+(hot|cold|warm)\s+is\s+([a-z][a-z0-9]*_[a-z0-9_]+)\b", gl)
            goal_type, requested_result_type = "attribute_query", "scalar_value"
            target_predicate, target_subject = "temperature", _norm_goal_token(m_hh.group(2))
        elif re.search(r"\b(?:which\s+one|what\s+is\s+its|what\s+happened\s+to\s+the\s+device|what\s+is\s+the\s+(?:state|condition|temperature|pressure)\s*\?|tell\s+me\s+what\s+happened)\b", gl) or (
            ("?" in gl or gl.startswith(("what ", "can you ", "tell me ", "which ")))
            and not re.search(r"\b[a-z][a-z0-9]*_[a-z0-9_]+\b", gl)
            and not has_hypotheses
        ):
            goal_type, requested_result_type = "ambiguous_query", "evidence_assessment"
            binding_status = "AMBIGUOUS"
            missing_fields = ["target_subject", "target_predicate"]
        else:
            goal_type, requested_result_type = "general_evaluation", "evidence_assessment"

    # Special dual phrasing: "Determine the reported state of X and evaluate the supplied candidates."
    if re.search(r"\bdetermine\s+the\s+(?:reported\s+)?state\s+of\s+([a-z0-9_:-]+)\s+and\s+evaluate\s+the\s+supplied\s+candidates", gl):
        m_dual = re.search(r"\bdetermine\s+the\s+(?:reported\s+)?state\s+of\s+([a-z0-9_:-]+)", gl)
        goal_type, requested_result_type, requires_candidate_identity, target_predicate = "attribute_query", "scalar_value", False, "state"
        if m_dual:
            target_subject = _norm_goal_token(m_dual.group(1))
        subgoals = []

    if not subgoals and target_subject is None and binding_status != "AMBIGUOUS":
        m_for = re.search(r"\b(?:of|for|describes)\s+([a-z][a-z0-9]*_[a-z0-9_]+)\b", gl)
        if m_for:
            target_subject = _norm_goal_token(m_for.group(1))
    if not subgoals and target_predicate is None and goal_type == "general_evaluation":
        for pred_kw in ("temperature", "pressure", "voltage", "humidity"):
            if re.search(rf"\b{pred_kw}\b", gl):
                target_predicate = _GOAL_PREDICATE_ALIASES.get(pred_kw, pred_kw)
                break
        if target_predicate is None and re.search(r"\b(electrical\s+current|current\s+(?:measurement|reading|level)|measured\s+current|the\s+current\s+of)\b", gl):
            target_predicate = "current"

    # Mandatory field checks
    if goal_type == "attribute_query":
        if not target_subject:
            missing_fields.append("target_subject")
        if not target_predicate:
            missing_fields.append("target_predicate")
        if missing_fields:
            binding_status = "PARTIALLY_BOUND" if (target_subject or target_predicate) else "AMBIGUOUS"
    elif goal_type == "truth_query":
        for fname, fval in (("target_subject", target_subject), ("target_predicate", target_predicate), ("target_value", target_value)):
            if not fval:
                missing_fields.append(fname)
        if missing_fields:
            binding_status = "PARTIALLY_BOUND" if (target_subject or target_predicate) else "AMBIGUOUS"
    elif goal_type == "general_evaluation":
        # R003 (D3): explicit candidate hypotheses define what is evaluated,
        # so a descriptive goal is bound to discriminating them (the same
        # signal already used above to avoid marking such goals AMBIGUOUS).
        if (re.search(r"\b(evaluate|verify|reconcile|assess|inspect|check|test|fail|e0\d|handoff|case)\b", gl)
                or len(g.split()) <= 4 or has_hypotheses):
            binding_status = "FULLY_BOUND"
        else:
            binding_status = "UNSUPPORTED"
            missing_fields.append("supported_goal_form")

    # CRITICAL RESIDUAL COVERAGE AUDIT (Repair DEF-001):
    # Every snake_case entity ID in original goal_text MUST be covered by contract/subgoals!
    orig_entities = set(re.findall(r"\b[a-z][a-z0-9]*_[a-z0-9_]+\b", gl))
    covered_entities = set()
    if target_subject:
        covered_entities.add(target_subject)
    for sg in subgoals:
        if sg.get("target_subject"):
            covered_entities.add(sg["target_subject"])
    uncovered = []
    if goal_type not in ("contradiction_evaluation", "temporal_ordering", "temporal_validity", "event_identity_consistency", "general_evaluation"):
        for ent in sorted(orig_entities - covered_entities):
            uncovered.append(f"uncovered_entity:{ent}")
    if re.search(r"\b(?:does\s+not\s+contain|not\s+contain)\b", gl) and not any(sg.get("expect_negated") for sg in subgoals):
        uncovered.append("uncovered_negated_clause")
    if uncovered:
        binding_status = "PARTIALLY_BOUND"
        missing_fields.extend(uncovered)

    goal_bound = binding_status == "FULLY_BOUND"

    contract = {
        "schema_version": GOAL_CONTRACT_SCHEMA_VERSION,
        "contract_revision": GOAL_CONTRACT_REVISION,
        "slot_id": "L01",
        "status": "OK",
        "binding_status": binding_status,
        "goal_bound": goal_bound,
        "missing_mandatory_fields": sorted(set(missing_fields)),
        "uncovered_goal_elements": sorted(set(uncovered)),
        "case_id": case_id,
        "mode": mode,
        "goal_text": g,
        "goal_type": goal_type,
        "target_subject": target_subject,
        "target_predicate": target_predicate,
        "target_value": target_value,
        "target_scope": target_scope,
        "target_timestamp": target_timestamp,
        "subgoals": subgoals,
        "compound_operator": compound_operator,
        "requested_result_type": requested_result_type,
        "requires_verified_timestamp": requires_verified_timestamp,
        "requires_candidate_identity": requires_candidate_identity,
        "requires_measurement_recommendation": requires_measurement_recommendation,
        "has_hypotheses": has_hypotheses,
        "observed_features": sorted(str(k) for k in (observed or {}).keys()),
        "authority": 0,
    }
    contract["semantic_digest"] = semantic_digest(contract)
    return contract

