# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Historical TOK/COIN/IOU Semantic Compatibility R001 | Date: 2026-11-28
# Document Type: Historical TOK/COIN/IOU Compatibility Layer | Authority: ZERO
"""Narrowly defined Historical TOK/COIN/IOU Semantic Compatibility Layer.

Preserves authoritative historical meanings of CHECK, IOU, LINE, ACCOUNT,
PATTERN, and COIN without redefining them as scheduler states, edge lifecycle
flags, or handler receipts, and without replacing Suit, CRAM-PU, or native
case persistence (stored inside existing governed CRAM-PU case["historical_semantics"]).

Strictly separates:
  - Transport disposition (PENDING / REJECTED / RELEASED / UNAVAILABLE)
  - Evidence admission (NOT_ADMITTED / ADMITTED_L03 / REJECTED_SOURCE / REJECTED_DUPLICATE_ANCESTRY)
  - Semantic satisfaction (UNSATISFIED / SATISFIED_BY_VERIFIED_EVIDENCE / CONFLICT / EXHAUSTED_UNRESOLVED)
  - Factual decision (None / SUPPORTED / CONFLICT / ABSTAIN)
  - Investigation disposition (OPEN / HOLD / COMPLETED / UNRESOLVED)

And preserves strict namespace separation between:
  - Historical COIN semantic relationships (DEPENDENCY..FEEDBACK)
  - Higher49 execution effort tiers (E0..E4)
  - Historical COIN denomination/economy namespace (PENNY, NICKEL, COIN 1-5; unmerged)
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Mapping

from build040_runtime import dual_coin_fabric

# Strict namespace separation (Requirement #8)
HISTORICAL_COIN_SEMANTIC_RELATIONS = dual_coin_fabric.RELATION_TYPES
E0_E4_EFFORT_TIERS = ("E0", "E1", "E2", "E3", "E4")
HISTORICAL_DENOMINATION_NAMESPACE = {
    "denominations": ("PENNY", "NICKEL", "COIN_1", "COIN_2", "COIN_3", "COIN_4", "COIN_5"),
    "metal_grades": ("Bronze", "Silver", "Gold", "Platinum"),
    "merged_into_e0_e4_scheduler": False,
    "status": "SEPARATE_OPEN_SEMANTIC_ECONOMY_CONTRACT",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()


def ensure_historical_container(case: dict[str, Any]) -> dict[str, Any]:
    """Attach governed in-case container persisted atomically via CRAM-PU save_case."""
    return case.setdefault("historical_semantics", {
        "schema_version": "ph6-tok-coin-iou-compat/1.0",
        "checks": [],
        "ious": [],
        "lines": [],
        "obligation_bindings": [],
        "pending_semantic_commits": [],
        "authority": 0,
    })


def record_check(
    case: dict[str, Any],
    *,
    subject: str | None,
    required_feature: str,
    reason: str,
    origin_slot: str,
    predicate: str | None = None,
    goal_clause: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create an immutable historical CHECK (examination need, NOT a truth verdict)."""
    hs = ensure_historical_container(case)
    cid = str(case.get("case_id") or "")
    rev = int(case.get("revision", 0))
    for existing in hs["checks"]:
        if (
            existing.get("required_feature") == required_feature
            and existing.get("case_id") == cid
            and existing.get("subject") == subject
        ):
            return existing
    idx = len(hs["checks"]) + 1
    clause = dict(goal_clause) if isinstance(goal_clause, Mapping) else {
        "subject": subject,
        "predicate": predicate or "state",
        "required_feature": required_feature,
    }
    chk = {
        "check_id": f"{cid}:CHECK:{idx}",
        "case_id": cid,
        "created_revision": rev,
        "origin_slot": origin_slot,
        "subject": subject,
        "predicate": predicate or clause.get("predicate"),
        "goal_clause": clause,
        "required_feature": required_feature,
        "reason": reason,
        "is_truth_verdict": False,
        "timestamp": _now(),
        "authority": 0,
    }
    chk["digest"] = _sha(chk)
    hs["checks"].append(chk)
    return chk


def record_iou_from_requirement(
    case: dict[str, Any],
    *,
    check_record: Mapping[str, Any],
    requirement: Mapping[str, Any],
) -> dict[str, Any]:
    """Bind a historical IOU to a CHECK and an actual native Investigation requirement.

    Never fabricated for non-obligation edges. Preserves append-only state_history.
    """
    hs = ensure_historical_container(case)
    cid = str(case.get("case_id") or "")
    rev = int(case.get("revision", 0))
    req_id = str(requirement.get("request_id") or f"{cid}:req:{len(hs['ious']) + 1}")
    for existing in hs["ious"]:
        if existing.get("request_id") == req_id and existing.get("case_id") == cid:
            return existing
    initial_state = {
        "revision": rev,
        "transport_disposition": "PENDING",
        "evidence_admission": "NOT_ADMITTED",
        "semantic_satisfaction": "UNSATISFIED",
        "factual_decision": None,
        "investigation_disposition": str(case.get("status") or "HOLD"),
        "note": "iou_opened_from_check_and_native_requirement",
        "timestamp": _now(),
    }
    iou = {
        "iou_id": f"{cid}:IOU:{req_id}",
        "check_id": check_record["check_id"],
        "request_id": req_id,
        "case_id": cid,
        "opened_revision": rev,
        "required_feature": str(requirement.get("required_feature") or check_record.get("required_feature")),
        "target_subject": requirement.get("target_subject") or check_record.get("subject"),
        "target_predicate": requirement.get("target_predicate") or check_record.get("predicate") or "state",
        "goal_clause": dict(requirement.get("goal_clause") or check_record.get("goal_clause") or {
            "subject": requirement.get("target_subject") or check_record.get("subject"),
            "predicate": requirement.get("target_predicate") or check_record.get("predicate") or "state",
            "required_feature": str(requirement.get("required_feature") or check_record.get("required_feature")),
        }),
        "acceptable_sources": list((case.get("inputs") or {}).get("acceptable_sources") or []),
        "transport_disposition": "PENDING",
        "evidence_admission": "NOT_ADMITTED",
        "semantic_satisfaction": "UNSATISFIED",
        "factual_decision": None,
        "investigation_disposition": str(case.get("status") or "HOLD"),
        "resolved_evidence_digest": None,
        "bound_request_id": None,
        "bound_case_revision": None,
        "bound_l03_output_ref": None,
        "bound_l31_output_ref": None,
        "bound_l31_status": None,
        "bound_goal_clause": None,
        "line_id": None,
        "state_history": [initial_state],  # Append-only! Prior states NEVER deleted.
        "authority": 0,
    }
    hs["ious"].append(iou)
    return iou


def append_iou_transition(
    case: dict[str, Any],
    iou_id: str,
    *,
    transport_disposition: str,
    evidence_admission: str,
    semantic_satisfaction: str,
    factual_decision: str | None,
    investigation_disposition: str,
    note: str,
    evidence_digest: str | None = None,
    source_account: str | None = None,
    request_id: str | None = None,
    bound_case_revision: int | None = None,
    l03_output_ref: str | None = None,
    l31_output_ref: str | None = None,
    l31_status: str | None = None,
    goal_clause: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Append a new state transition onto an IOU while preserving all prior states."""
    hs = ensure_historical_container(case)
    iou = next(x for x in hs["ious"] if x["iou_id"] == iou_id)
    rev = int(case.get("revision", 0))
    entry = {
        "revision": rev,
        "transport_disposition": transport_disposition,
        "evidence_admission": evidence_admission,
        "semantic_satisfaction": semantic_satisfaction,
        "factual_decision": factual_decision,
        "investigation_disposition": investigation_disposition,
        "evidence_digest": evidence_digest,
        "source_account": source_account,
        "note": note,
        "timestamp": _now(),
    }
    iou["state_history"].append(entry)
    iou["transport_disposition"] = transport_disposition
    iou["evidence_admission"] = evidence_admission
    iou["semantic_satisfaction"] = semantic_satisfaction
    iou["factual_decision"] = factual_decision
    iou["investigation_disposition"] = investigation_disposition
    if evidence_digest is not None:
        iou["resolved_evidence_digest"] = evidence_digest
    if request_id is not None:
        iou["bound_request_id"] = request_id
    if bound_case_revision is not None:
        iou["bound_case_revision"] = bound_case_revision
    if l03_output_ref is not None:
        iou["bound_l03_output_ref"] = l03_output_ref
    if l31_output_ref is not None:
        iou["bound_l31_output_ref"] = l31_output_ref
    if l31_status is not None:
        iou["bound_l31_status"] = l31_status
    if goal_clause is not None:
        iou["bound_goal_clause"] = dict(goal_clause)
    return iou


def record_line(
    case: dict[str, Any],
    *,
    check_id: str,
    iou_id: str,
    source_account: str | None,
    evidence_digest: str | None,
    ancestry_id: str | None = None,
    request_id: str | None = None,
    l03_output_ref: str | None = None,
    l31_output_ref: str | None = None,
    l31_status: str | None = None,
    goal_clause: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a recoverable historical LINE tracing exact basis, revision, and native slot refs."""
    hs = ensure_historical_container(case)
    cid = str(case.get("case_id") or "")
    rev = int(case.get("revision", 0))
    outputs = list(case.get("outputs") or [])
    l03_ref = l03_output_ref or next((o.get("output_ref") for o in reversed(outputs) if o.get("slot_id") == "L03"), None)
    l31_ref = l31_output_ref or next((o.get("output_ref") for o in reversed(outputs) if o.get("slot_id") == "L31"), None)
    u16_ref = next((o.get("output_ref") for o in reversed(outputs) if o.get("slot_id") == "U16"), None)
    l42_dig = ((case.get("sab_reviews") or {}).get("L42") or {}).get("digest")
    u42_dig = ((case.get("sab_reviews") or {}).get("U42") or {}).get("digest")

    line = {
        "line_id": f"{cid}:LINE:{len(hs['lines']) + 1}",
        "case_id": cid,
        "case_revision": rev,
        "check_id": check_id,
        "iou_id": iou_id,
        "request_id": request_id,
        "l31_status": l31_status,
        "goal_clause": dict(goal_clause) if isinstance(goal_clause, Mapping) else None,
        "source_account": source_account,
        "ancestry_id": ancestry_id,
        "evidence_digest": evidence_digest,
        "native_basis_refs": {
            "L03": l03_ref,
            "L31": l31_ref,
            "U16": u16_ref,
            "L42_digest": l42_dig,
            "U42_digest": u42_dig,
        },
        "timestamp": _now(),
        "authority": 0,
    }
    line["digest"] = _sha(line)
    hs["lines"].append(line)
    # Attach line_id onto the corresponding IOU
    for iou in hs["ious"]:
        if iou["iou_id"] == iou_id:
            iou["line_id"] = line["line_id"]
            break
    return line


def recover_line(
    case: Mapping[str, Any],
    line_id: str,
    *,
    closet: Any = None,
    agent_id: str = "L01",
    case_block_index: int | None = None,
) -> dict[str, Any]:
    """Recover the exact historical basis for a LINE against BOTH the case record AND
    authoritative persisted CRAM-PU storage (when closet is supplied), or report unavailable."""
    hs = case.get("historical_semantics") or {}
    line = next((x for x in (hs.get("lines") or []) if x.get("line_id") == line_id), None)
    if line is None:
        return {"line_id": line_id, "basis_available": False, "reason": "line_not_found", "authority": 0}
    chk = next((c for c in (hs.get("checks") or []) if c.get("check_id") == line.get("check_id")), None)
    iou = next((i for i in (hs.get("ious") or []) if i.get("iou_id") == line.get("iou_id")), None)
    ev_dig = line.get("evidence_digest")
    # Verify evidence digest exists in native L03 admitted_digests or L31 output support
    l03_admitted = set()
    l31_support = set()
    for o in (case.get("outputs") or []):
        rs = o.get("result_summary") or {}
        if o.get("slot_id") == "L03" and isinstance(rs.get("admitted_digests"), list):
            l03_admitted |= {str(d) for d in rs["admitted_digests"]}
        if o.get("slot_id") == "L31" and isinstance(rs.get("support"), list):
            l31_support |= {str(d) for d in rs["support"] if isinstance(d, str)}
    basis_present = bool(chk and iou and (ev_dig is None or ev_dig in l03_admitted or ev_dig in l31_support))
    persisted_verified = False
    persisted_block_id = None
    if closet is not None and case_block_index is not None:
        from build040_runtime import investigation as inv_mod
        persisted_block_id = inv_mod.case_block_id(case_block_index)
        try:
            # Read authoritative persisted CRAM-PU COOL/HOT block via Suit (supports plain, compressed, chunked)
            p_case = inv_mod.Investigation(closet, agent_id=agent_id).load_case(
                str(line.get("case_id") or ""), case_block_index
            )
            if isinstance(p_case, Mapping):
                p_hs = p_case.get("historical_semantics") or {}
                p_chk = any(c.get("check_id") == line.get("check_id") for c in (p_hs.get("checks") or []))
                p_iou = any(i.get("iou_id") == line.get("iou_id") for i in (p_hs.get("ious") or []))
                p_digs = set()
                for o in (p_case.get("outputs") or []):
                    rs = o.get("result_summary") or {}
                    if o.get("slot_id") == "L03" and isinstance(rs.get("admitted_digests"), list):
                        p_digs |= {str(d) for d in rs["admitted_digests"]}
                    if o.get("slot_id") == "L31" and isinstance(rs.get("support"), list):
                        p_digs |= {str(d) for d in rs["support"] if isinstance(d, str)}
                persisted_verified = bool(p_chk and p_iou and (ev_dig is None or ev_dig in p_digs))
        except Exception:
            persisted_verified = False

    return {
        "line_id": line_id,
        "basis_available": basis_present,
        "verified_in_persisted_crampu_storage": persisted_verified,
        "persisted_crampu_block_id": persisted_block_id,
        "case_id": line.get("case_id"),
        "case_revision": line.get("case_revision"),
        "check_preserved": chk is not None,
        "iou_preserved": iou is not None,
        "iou_history_length": len((iou or {}).get("state_history") or []),
        "evidence_digest": ev_dig,
        "verified_in_native_l03_or_l31": bool(ev_dig and (ev_dig in l03_admitted or ev_dig in l31_support)),
        "native_basis_refs": line.get("native_basis_refs"),
        "authority": 0,
    }


def bind_coin_crossing_to_obligation(
    case: dict[str, Any],
    crossing: dict[str, Any],
    *,
    iou: Mapping[str, Any] | None,
    line: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Bind an obligation-bearing COIN crossing to exact CHECK/IOU/LINE/revision.

    NEVER manufactures a CHECK or IOU for non-obligation coordination edges.
    """
    hs = ensure_historical_container(case)
    if iou is None:
        binding = {
            "edge_id": crossing.get("edge_id"),
            "relation_type": crossing.get("relation_type"),
            "obligation_bearing": False,
            "check_id": None,
            "iou_id": None,
            "line_id": None,
            "case_id": case.get("case_id"),
            "case_revision": int(case.get("revision", 0)),
            "authority": 0,
        }
    else:
        binding = {
            "edge_id": crossing.get("edge_id"),
            "relation_type": crossing.get("relation_type"),
            "obligation_bearing": True,
            "check_id": iou.get("check_id"),
            "iou_id": iou.get("iou_id"),
            "line_id": (line or {}).get("line_id") or iou.get("line_id"),
            "case_id": case.get("case_id"),
            "case_revision": int(case.get("revision", 0)),
            "evidence_digest": iou.get("resolved_evidence_digest"),
            "authority": 0,
        }
    crossing["historical_binding"] = binding
    hs["obligation_bindings"].append(binding)
    return binding


def verify_independent_corroboration(observations: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Clarifies the difference between:
      1. Independent ACCOUNT witnesses (distinct accounts with distinct root ancestries),
      2. Distinct observations from ONE ACCOUNT (different event/value from the same account —
         preserved as multiple observations from 1 account, NOT inflated into 2 independent witnesses!),
      3. Duplicate copies or shared-ancestry copies (same root_ancestry or exact duplicate).
    """
    seen_roots: set[str] = set()
    independent_accounts: set[str] = set()
    distinct_obs_per_account: dict[str, set[str]] = {}
    duplicate_or_shared_count = 0

    for obs in observations:
        content_key = _sha({
            "subject": obs.get("subject"),
            "predicate": obs.get("predicate"),
            "value": obs.get("value"),
            "event": obs.get("event"),
        })
        root_ancestry = str(
            obs.get("ancestry_id")
            or obs.get("parent_digest")
            or obs.get("copied_from")
            or obs.get("digest")
            or content_key
        )
        account = str(obs.get("account") or obs.get("source") or "unknown")

        acct_obs = distinct_obs_per_account.setdefault(account, set())
        if root_ancestry in seen_roots:
            duplicate_or_shared_count += 1
            continue
        seen_roots.add(root_ancestry)
        acct_obs.add(content_key)
        independent_accounts.add(account)

    per_account_counts = {k: len(v) for k, v in sorted(distinct_obs_per_account.items())}
    return {
        "total_records": len(observations),
        "independent_account_count": len(independent_accounts),
        "distinct_observations_per_account": per_account_counts,
        "total_distinct_observations": sum(per_account_counts.values()),
        "duplicate_or_shared_ancestry_count": duplicate_or_shared_count,
        "corroborated_by_multiple_independent_accounts": len(independent_accounts) >= 2,
        "authority": 0,
    }


def close_iou_exhausted_unresolved(case: dict[str, Any], iou_id: str, reason: str) -> dict[str, Any]:
    """Requirement #6: Explicitly close an exhausted investigation as UNRESOLVED while
    preserving original CHECK, all prior IOU states, and LINE provenance."""
    case["status"] = "UNRESOLVED"
    case["resume_point"] = f"historical-iou-exhausted:{reason}"
    hs = ensure_historical_container(case)
    iou = next(x for x in hs["ious"] if x["iou_id"] == iou_id)
    append_iou_transition(
        case,
        iou_id,
        transport_disposition="UNAVAILABLE",
        evidence_admission="NOT_ADMITTED",
        semantic_satisfaction="EXHAUSTED_UNRESOLVED",
        factual_decision="ABSTAIN",
        investigation_disposition="UNRESOLVED",
        note=reason,
    )
    record_line(case, check_id=iou["check_id"], iou_id=iou_id, source_account=None, evidence_digest=None)
    return iou


# ==============================================================================
# R002 EXACT IOU ATTRIBUTION, LINEAGE BINDING & TWO-PHASE SEMANTIC COMMIT
# ==============================================================================

def match_iou_for_envelope(
    case: Mapping[str, Any],
    envelope: Mapping[str, Any],
    *,
    coin_catalog: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Strictly match an incoming response envelope to AT MOST ONE open IOU.

    NEVER picks open_ious[0] when ambiguous or mismatched. Enforces:
    - Case ID isolation (blocks cross-case contamination)
    - Explicit iou_id / request_id binding when provided
    - Exact (required_feature, target_subject) disambiguation across concurrent IOUs
    - Rejection of ambiguous concurrent IOUs sharing a feature across different entities
    - Exact case_revision validation (rejects stale revisions)
    - Current authoritative acceptable_sources validation (respects source revocations/updates)
    """
    cid = str(case.get("case_id") or "")
    env_cid = envelope.get("case_id")
    if env_cid is not None and str(env_cid) != cid:
        return {"matched": False, "reason": "cross_case_contamination", "iou": None}

    env_iou_id = envelope.get("iou_id")
    if env_iou_id is not None and not str(env_iou_id).startswith(f"{cid}:IOU:"):
        return {"matched": False, "reason": "cross_case_iou_id", "iou": None}

    env_req_id = envelope.get("request_id")
    if env_req_id is not None and f"{cid}:" not in str(env_req_id) and ":" in str(env_req_id):
        # Request IDs minted for another case carry that other case_id prefix
        req_prefix = str(env_req_id).split(":", 1)[0]
        if req_prefix and req_prefix != cid:
            return {"matched": False, "reason": "cross_case_request_id", "iou": None}

    hs = case.get("historical_semantics") or {}
    open_ious = [i for i in (hs.get("ious") or []) if i.get("semantic_satisfaction") == "UNSATISFIED"]
    if not open_ious:
        return {"matched": False, "reason": "no_open_ious", "iou": None}

    # Step 1: Explicit iou_id / request_id binding
    candidates = list(open_ious)
    if env_iou_id is not None:
        candidates = [i for i in candidates if i.get("iou_id") == env_iou_id]
        if not candidates:
            return {"matched": False, "reason": "unknown_or_closed_iou_id", "iou": None}
    if env_req_id is not None:
        candidates = [i for i in candidates if i.get("request_id") == env_req_id]
        if not candidates:
            return {"matched": False, "reason": "unknown_or_mismatched_request_id", "iou": None}

    # Step 2: Feature & entity/subject disambiguation
    feat = envelope.get("feature")
    if env_iou_id is None and env_req_id is None:
        feat_cands = [i for i in candidates if i.get("required_feature") == feat]
        if not feat_cands:
            return {"matched": False, "reason": "wrong_feature", "iou": None}
        candidates = feat_cands

        # Disambiguate by subject (from envelope or capability catalog)
        env_subj = envelope.get("subject")
        if env_subj is None and coin_catalog and feat in coin_catalog:
            env_subj = (coin_catalog.get(feat) or {}).get("subject")
        if env_subj is not None:
            subj_cands = [i for i in candidates if i.get("target_subject") in (env_subj, None)]
            exact_subj = [i for i in candidates if i.get("target_subject") == env_subj]
            candidates = exact_subj if exact_subj else subj_cands

        if len(candidates) > 1:
            return {
                "matched": False,
                "reason": "ambiguous_concurrent_ious",
                "candidate_iou_ids": [i["iou_id"] for i in candidates],
                "iou": None,
            }
        if not candidates:
            return {"matched": False, "reason": "entity_subject_mismatch", "iou": None}
    else:
        # Even with explicit ID, verify feature and subject (if provided) do not contradict the IOU
        target = candidates[0]
        if feat is not None and target.get("required_feature") != feat:
            return {"matched": False, "reason": "feature_contradicts_bound_iou", "iou": target}
        env_subj = envelope.get("subject")
        if env_subj is not None and target.get("target_subject") is not None and env_subj != target.get("target_subject"):
            return {"matched": False, "reason": "subject_contradicts_bound_iou", "iou": target}

    target = candidates[0]

    # Step 3: Exact case_revision check (stale rejection)
    cur_rev = int(case.get("revision", 0))
    if envelope.get("case_revision") is not None and int(envelope["case_revision"]) != cur_rev:
        return {"matched": False, "reason": "stale_case_revision", "iou": target}

    # Step 4: Current authoritative acceptable_sources check (respects mid-case source changes/revocations!)
    acc_sources = list((case.get("inputs") or {}).get("acceptable_sources") or [])
    src_id = envelope.get("source_id")
    if acc_sources and src_id not in acc_sources:
        return {"matched": False, "reason": "unauthorized_or_revoked_source", "iou": target}

    return {"matched": True, "reason": "exact_match", "iou": target}


def verify_exact_evidence_and_l31_linkage(
    case: Mapping[str, Any],
    *,
    iou: Mapping[str, Any],
    envelope: Mapping[str, Any],
    expected_digest: str | None,
    pre_release_admitted_digests: set[str],
) -> dict[str, Any]:
    """Bind the delivered response to its exact L03 admitted digest, L31 result, and goal clause.

    NEVER selects l03_digs[0]. Rejects duplicate digests already used by another IOU or LINE.
    """
    hs = case.get("historical_semantics") or {}
    rev = int(case.get("revision", 0))
    cid = str(case.get("case_id") or "")
    l03_target_ref = f"{cid}:lower:L03:r{rev}"
    l31_target_ref = f"{cid}:lower:L31:r{rev}"

    outputs = list(case.get("outputs") or [])
    l03_out = next(
        (o for o in reversed(outputs) if o.get("slot_id") == "L03" and o.get("output_ref") == l03_target_ref),
        None,
    )
    l31_out = next(
        (o for o in reversed(outputs) if o.get("slot_id") == "L31" and o.get("output_ref") == l31_target_ref),
        None,
    )
    admitted = list(((l03_out or {}).get("result_summary") or {}).get("admitted_digests") or [])

    # Locate exact digest for THIS delivered observation (NEVER blindly admitted[0]!)
    ev_dig: str | None = None
    if expected_digest and expected_digest in admitted:
        ev_dig = expected_digest
    else:
        newly_admitted = [d for d in admitted if d not in pre_release_admitted_digests]
        if len(newly_admitted) == 1:
            ev_dig = newly_admitted[0]

    if not ev_dig:
        return {
            "verified": False,
            "reason": "exact_digest_not_admitted_by_l03",
            "evidence_digest": None,
            "l03_output_ref": (l03_out or {}).get("output_ref"),
            "l31_output_ref": (l31_out or {}).get("output_ref"),
            "l31_status": ((l31_out or {}).get("result_summary") or {}).get("status"),
        }

    # Duplicate digest check: MUST NOT already be bound to another IOU or LINE!
    used_digests = {
        i.get("resolved_evidence_digest")
        for i in (hs.get("ious") or [])
        if i.get("iou_id") != iou.get("iou_id") and i.get("resolved_evidence_digest")
    } | {
        ln.get("evidence_digest")
        for ln in (hs.get("lines") or [])
        if ln.get("iou_id") != iou.get("iou_id") and ln.get("evidence_digest")
    }
    if ev_dig in used_digests:
        return {
            "verified": False,
            "reason": "duplicate_evidence_digest_already_bound",
            "evidence_digest": ev_dig,
            "l03_output_ref": (l03_out or {}).get("output_ref"),
            "l31_output_ref": (l31_out or {}).get("output_ref"),
            "l31_status": ((l31_out or {}).get("result_summary") or {}).get("status"),
        }

    # Verify L31 output & goal clause alignment
    l31_rs = (l31_out or {}).get("result_summary") or {}
    l31_status = l31_rs.get("status")
    l31_support = set(l31_rs.get("support") or [])
    goal_clause = dict(iou.get("goal_clause") or {
        "subject": iou.get("target_subject"),
        "predicate": iou.get("target_predicate") or "state",
        "required_feature": iou.get("required_feature"),
    })

    # Verify subject/entity matches goal_clause if subject was supplied
    env_subj = envelope.get("subject")
    if env_subj is not None and goal_clause.get("subject") is not None and env_subj != goal_clause.get("subject"):
        return {
            "verified": False,
            "reason": "goal_clause_subject_mismatch",
            "evidence_digest": ev_dig,
            "l03_output_ref": (l03_out or {}).get("output_ref"),
            "l31_output_ref": (l31_out or {}).get("output_ref"),
            "l31_status": l31_status,
        }

    # Determine semantic satisfaction for THIS specific IOU (NOT blindly from case-level SUPPORTED!)
    if l31_status == "CONFLICT" and (not l31_support or ev_dig in l31_support):
        sem_sat = "CONFLICT"
    elif ev_dig in l31_support and l31_status == "SUPPORTED":
        sem_sat = "SATISFIED_BY_VERIFIED_EVIDENCE"
    elif l31_out is not None and ev_dig in admitted and (
        l31_status == "SUPPORTED"
        or (
            # Partial compound/multi-IOU case: L31 evaluated this clause's admitted evidence while other clauses are still open
            bool(goal_clause.get("subject"))
            and (envelope.get("subject") in (None, goal_clause.get("subject")))
            and l31_status in ("ABSTAIN", "HOLD", "SUPPORTED")
            and len([i for i in (hs.get("ious") or []) if i.get("semantic_satisfaction") == "UNSATISFIED"]) > 1
        )
    ):
        sem_sat = "SATISFIED_BY_VERIFIED_EVIDENCE"
    else:
        sem_sat = "UNSATISFIED"

    return {
        "verified": sem_sat in ("SATISFIED_BY_VERIFIED_EVIDENCE", "CONFLICT"),
        "semantic_satisfaction": sem_sat,
        "evidence_digest": ev_dig,
        "l03_output_ref": (l03_out or {}).get("output_ref"),
        "l31_output_ref": (l31_out or {}).get("output_ref"),
        "l31_status": l31_status,
        "goal_clause": goal_clause,
        "case_revision": rev,
        "request_id": iou.get("request_id"),
        "iou_id": iou.get("iou_id"),
    }


def record_pending_semantic_commit(
    case: dict[str, Any],
    *,
    iou: Mapping[str, Any],
    envelope: Mapping[str, Any],
    linkage: Mapping[str, Any],
) -> dict[str, Any]:
    """Persist a two-phase checkpoint between transport release and semantic commitment."""
    hs = ensure_historical_container(case)
    ckpt = {
        "checkpoint_id": f"{case.get('case_id')}:SEM_CKPT:{len(hs['pending_semantic_commits']) + 1}",
        "status": "PENDING_COMMIT",
        "case_id": case.get("case_id"),
        "case_revision": int(case.get("revision", 0)),
        "iou_id": iou["iou_id"],
        "check_id": iou["check_id"],
        "request_id": iou["request_id"],
        "source_account": envelope.get("source_id"),
        "observation_id": envelope.get("observation_id"),
        "linkage": dict(linkage),
        "timestamp": _now(),
        "authority": 0,
    }
    ckpt["digest"] = _sha(ckpt)
    hs["pending_semantic_commits"].append(ckpt)
    return ckpt


def commit_pending_semantic_checkpoint(
    case: dict[str, Any],
    checkpoint_id: str,
) -> dict[str, Any]:
    """Finalize a persisted PENDING_COMMIT checkpoint into IOU satisfaction + LINE."""
    hs = ensure_historical_container(case)
    ckpt = next(c for c in hs["pending_semantic_commits"] if c["checkpoint_id"] == checkpoint_id)
    if ckpt["status"] == "COMMITTED":
        return {"committed": True, "already_committed": True, "checkpoint": ckpt}

    lnk = ckpt["linkage"]
    sem_sat = lnk.get("semantic_satisfaction") or "UNSATISFIED"
    ev_dig = lnk.get("evidence_digest")
    l31_status = lnk.get("l31_status")

    append_iou_transition(
        case,
        ckpt["iou_id"],
        transport_disposition="RELEASED",
        evidence_admission="ADMITTED_L03" if ev_dig else "NOT_ADMITTED",
        semantic_satisfaction=sem_sat,
        factual_decision=l31_status,
        investigation_disposition=str(case.get("status")),
        note=f"exact_semantic_commit:{sem_sat}",
        evidence_digest=ev_dig,
        source_account=ckpt.get("source_account"),
        request_id=ckpt.get("request_id"),
        bound_case_revision=ckpt.get("case_revision"),
        l03_output_ref=lnk.get("l03_output_ref"),
        l31_output_ref=lnk.get("l31_output_ref"),
        l31_status=l31_status,
        goal_clause=lnk.get("goal_clause"),
    )
    line = None
    if lnk.get("verified"):
        line = record_line(
            case,
            check_id=ckpt["check_id"],
            iou_id=ckpt["iou_id"],
            source_account=ckpt.get("source_account"),
            evidence_digest=ev_dig,
            request_id=ckpt.get("request_id"),
            l03_output_ref=lnk.get("l03_output_ref"),
            l31_output_ref=lnk.get("l31_output_ref"),
            l31_status=l31_status,
            goal_clause=lnk.get("goal_clause"),
        )
    ckpt["status"] = "COMMITTED"
    ckpt["committed_line_id"] = line["line_id"] if line else None
    return {"committed": True, "already_committed": False, "checkpoint": ckpt, "line": line}
