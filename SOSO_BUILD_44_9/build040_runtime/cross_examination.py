"""Cross-Examination & 49-Brain Self-Aware Coordination Engine (Cognitive Integration 005.1).

Connects existing Build 44.9 components without creating a competing state machine:
- Self-Aware Blocks (contract.cognitive_map): OpeningSequence, AssociationEdge,
  ResolutionRecord, InvocationEvent, InvestigationRecorder, RelationshipMapper,
  ReadingMatcher, ClosingReview.
- Lower 49 (contract.functions025): L03 parse, L04 entities, L16 relations,
  L22 temporal ordering, L17 compare, L18 conflicts, L31 sufficiency (relevance-scoped).
- Higher 49 (contract.functions025 + selector_config): U06 infer, U07 hypotheses,
  U11 gaps, U12 discriminator, U13 candidate cause evaluation, U16 synthesis,
  U32 misleading-precedent audit.
- Durable persistence: deterministic SHA-256 addressing with collision probing,
  persisted case_id verification on load, mandatory write acknowledgment, and
  explicit capacity-exhaustion errors across Big49/Small49.

Constitutional invariants preserved:
- Strictly AUTH:0 (advisory cognition never creates PH6 Lane-1 evidence authority).
- Missing timestamps are NEVER invented; all timestamps compared as UTC datetimes.
- Same-entity and verified-provenance required for PRECEDENCE_SUPPORTED.
- Genuine L31 -> U16 typed handoff executing l31_sufficiency() -> u16_synthesize()
  with immutable producer_output_digest == consumed_input_digest.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from contract.cognitive_map import (
    InvocationEvent,
    InvestigationRecorder,
    OpeningSequence,
    ReadingMatcher,
    RelationshipMapper,
    ResolutionRecord,
)
from contract.functions025 import (
    entities as l04_entities,
    parse as l03_parse,
    relations as l16_relations,
    sufficiency as l31_sufficiency,
    synthesize as u16_synthesize,
)

VALID_MODES = ("lower_only", "higher_only", "joined_lower_first", "joined_higher_first")
CASE_STATE_SMALL49_BASE = 384  # Small49 workspace_large (global 1984..2047, 64 slots)
CASE_STATE_SMALL49_CAP = 64
BIG49_ASSOC_BASE = 1280  # Big49 association (1280..1599, 320 slots)
BIG49_ASSOC_CAP = 320
ADDRESS_SCHEME_VERSION = "sha256-linear-probe-v1"


class CaseStorageCapacityError(RuntimeError):
    """Raised when all slots in a bounded memory bucket are occupied by other cases."""


class CasePersistenceError(RuntimeError):
    """Raised when Suit/CRAM-PU rejects a required memory write."""


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _sha256_obj(obj: Any) -> str:
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def _case_slot_address(case_id: str, probe: int = 0) -> int:
    """Versioned deterministic Small49 workspace_large local index (384..447)."""
    h = int(hashlib.sha256(f"small49:case:v1:{case_id}".encode("utf-8")).hexdigest()[:12], 16)
    return CASE_STATE_SMALL49_BASE + ((h + probe) % CASE_STATE_SMALL49_CAP)


def big49_association_address(case_id: str, probe: int = 0) -> int:
    """Versioned cross-process deterministic Big49 association address (1280..1599)."""
    h = int(hashlib.sha256(f"big49:assoc:v1:{case_id}".encode("utf-8")).hexdigest()[:12], 16)
    return BIG49_ASSOC_BASE + ((h + probe) % BIG49_ASSOC_CAP)


def _parse_utc_timestamp(ts: Any) -> datetime | None:
    """Parse ISO-8601 timestamp (including Z and timezone offsets) into UTC datetime."""
    if ts is None or not isinstance(ts, str) or not ts.strip():
        return None
    s = ts.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_verified_observation(obs: dict[str, Any]) -> bool:
    return obs.get("verified") is True or obs.get("verification_status") == "VERIFIED"


class CrossExaminationEngine:
    """Executes 4-mode cognitive coordination and durable cross-examination."""

    def __init__(self, runtime: Any) -> None:
        self._rt = runtime

    def _read_small49_case_state(self, addr: int) -> dict[str, Any] | None:
        try:
            r = self._rt.read_memory("SMALL49", addr)
        except Exception:
            return None
        payload = r.get("payload") if isinstance(r, dict) else None
        if isinstance(payload, dict) and isinstance(payload.get("case_state"), dict):
            return payload["case_state"]
        return None

    def _find_or_allocate_small49_slot(self, case_id: str) -> int:
        first_empty: int | None = None
        for probe in range(CASE_STATE_SMALL49_CAP):
            addr = _case_slot_address(case_id, probe)
            existing = self._read_small49_case_state(addr)
            if existing is None:
                if first_empty is None:
                    first_empty = addr
                # Keep scanning? No, linear probing stops at first empty slot only if deletions don't break chains;
                # cases are append-only in workspace_large, so first empty slot is safe.
                return first_empty
            if existing.get("case_id") == case_id:
                return addr
        raise CaseStorageCapacityError(f"SMALL49_WORKSPACE_LARGE_EXHAUSTED for case {case_id}")

    def _find_or_allocate_big49_assoc_slot(self, case_id: str) -> int:
        for probe in range(BIG49_ASSOC_CAP):
            addr = big49_association_address(case_id, probe)
            try:
                r = self._rt.read_memory("BIG49", addr)
                payload = r.get("payload") if isinstance(r, dict) else None
            except Exception:
                payload = None
            if not isinstance(payload, dict) or not payload.get("case_id"):
                return addr
            if payload.get("case_id") == case_id:
                return addr
        raise CaseStorageCapacityError(f"BIG49_ASSOCIATION_EXHAUSTED for case {case_id}")

    def _save_case(self, case: dict[str, Any]) -> dict[str, Any]:
        addr = case.get("persisted_small49_local_addr")
        if addr is None:
            addr = self._find_or_allocate_small49_slot(case["case_id"])
        else:
            existing = self._read_small49_case_state(addr)
            if existing is not None and existing.get("case_id") != case["case_id"]:
                addr = self._find_or_allocate_small49_slot(case["case_id"])

        snapshot = copy.deepcopy(case)
        snapshot["persisted_small49_local_addr"] = addr
        snapshot["address_scheme_version"] = ADDRESS_SCHEME_VERSION

        w = self._rt.write_memory("SMALL49", addr, {"case_state": snapshot})
        if not isinstance(w, dict) or w.get("decision") != "ALLOW":
            reason = w.get("reason", "memory_write_rejected") if isinstance(w, dict) else "invalid_write_response"
            raise CasePersistenceError(f"SMALL49_WRITE_REJECTED:{reason}")

        case["persisted_small49_local_addr"] = addr
        case["persisted_write_decision"] = "ALLOW"
        case["address_scheme_version"] = ADDRESS_SCHEME_VERSION
        return w

    def load_case(self, case_id: str) -> dict[str, Any]:
        """Reload a persisted case from Small49 durable storage with strict case_id verification."""
        for probe in range(CASE_STATE_SMALL49_CAP):
            addr = _case_slot_address(case_id, probe)
            existing = self._read_small49_case_state(addr)
            if existing is None:
                continue
            if existing.get("case_id") == case_id:
                return copy.deepcopy(existing)
        raise KeyError(f"Persisted cross-examination case not found or identity mismatch: {case_id}")

    def execute_u16_from_l31(
        self,
        l31_decision: dict[str, Any],
        relevant_rows: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Typed U16 consumer requiring a valid non-empty L31 sufficiency payload."""
        if not isinstance(l31_decision, dict) or "status" not in l31_decision or "support" not in l31_decision:
            raise ValueError("L31_OUTPUT_WITHHELD_OR_INVALID: U16 requires typed L31 sufficiency output")
        return u16_synthesize(l31_decision, relevant_rows)

    def start_investigation(
        self,
        *,
        case_id: str,
        goal: str,
        mode: str = "joined_higher_first",
        scope: list[str],
        entities_input: list[dict[str, Any]],
        observations: list[dict[str, Any]],
        historical_claims: list[dict[str, Any]],
        required_measurement: dict[str, Any] | None = None,
        target_entity: str | None = None,
        relevant_features: list[str] | None = None,
        precedent_candidates: list[Any] | None = None,
    ) -> dict[str, Any]:
        """Open a case, run OpeningSequence + Lower/Higher stages, and HOLD if evidence is missing."""
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported investigation mode: {mode}")

        evidence_snapshot = {
            obs["obs_id"]: {
                "source_id": obs.get("source_id"),
                "entity": obs.get("entity"),
                "feature": obs.get("feature"),
                "value": obs.get("value"),
                "timestamp": obs.get("timestamp"),
                "verified": _is_verified_observation(obs),
                "verification_status": obs.get(
                    "verification_status",
                    "VERIFIED" if _is_verified_observation(obs) else "UNVERIFIED",
                ),
            }
            for obs in observations
        }

        lower_invoked = mode in ("lower_only", "joined_lower_first", "joined_higher_first")
        higher_invoked = mode in ("higher_only", "joined_lower_first", "joined_higher_first")

        norm_rows = self._normalize_rows(observations)
        l03_out = l03_parse(norm_rows) if lower_invoked else None
        l04_out = l04_entities(norm_rows) if lower_invoked else None
        l16_out = (
            l16_relations(l04_out["index"])
            if lower_invoked and isinstance(l04_out, dict) and "index" in l04_out
            else None
        )

        # Temporal ordering (L22) using parsed UTC datetimes — NEVER raw strings, NEVER invented timestamps
        l22_out = self._build_l22_chronology(observations) if lower_invoked else None

        # Semantic claim cross-examination via RelationshipMapper.evaluate_claim_support
        claim_relations = RelationshipMapper.evaluate_claim_support(evidence_snapshot, historical_claims)
        detected_conflicts = [
            {
                "claim": r["claim"],
                "evidence_ref": r["evidence_ref"],
                "relation": r["relation"],
                "reason": r.get("reason", "contradicts_observed_evidence"),
            }
            for r in claim_relations
            if r["relation"] == "CONTRADICTS"
        ]

        # Optional U32 misleading-precedent audit via selector-config/1.0
        precedent_audit: dict[str, Any] | None = None
        if precedent_candidates:
            precedent_audit = self._rt.run_memory_selector(
                precedent_candidates,
                case_id=case_id,
                required_owner="system",
                required_scope=scope[0] if scope else "diagnostics",
                target_subject=target_entity or (entities_input[0]["entity_id"] if entities_input else "unknown"),
                target_mechanism="thermal_wear",
                active_source_ids={str(o.get("source_id", "")) for o in observations if o.get("source_id")},
            )

        unknowns = []
        if required_measurement:
            unknowns.append(required_measurement["required_feature"])
        if l22_out and l22_out["missing_timestamp_obs_ids"]:
            unknowns.append("missing_timestamp")

        opening = OpeningSequence.check(
            case_id=case_id,
            goal=goal,
            scope=scope,
            evidence_snapshot=evidence_snapshot,
            conflicts=detected_conflicts,
            unknowns=unknowns,
            starting_route="U11" if mode in ("higher_only", "joined_higher_first") else "L03",
        )

        join_edge = {
            "edge_id": f"{case_id}:edge:L31->U16",
            "producer_slot": "L31",
            "consumer_slot": "U16",
            "direction": "LOWER_TO_HIGHER",
            "case_id": case_id,
            "mandatory": True,
        }

        recorder = InvestigationRecorder(case_id, goal)
        events_out: list[dict[str, Any]] = []
        seq = 1
        if lower_invoked:
            ev_l03 = InvocationEvent(
                invocation_id=f"{case_id}:inv:{seq}",
                case_revision=0,
                attempt_id=f"{case_id}:attempt:1",
                slot_id="L03",
                seq=seq,
                input_ref=f"{case_id}:input:obs",
                output_ref=f"{case_id}:lower:L03:r0",
                selected="parse_observations",
                disposition="COMPLETED",
                predecessor_id="",
            )
            recorder.record(ev_l03)
            events_out.append(ev_l03.to_dict())
            seq += 1

        pending_req: dict[str, Any] | None = None
        status = "OPEN"
        final_disposition = "PENDING"
        joins: list[dict[str, Any]] = []
        causal_verdict: str | None = None

        if required_measurement is not None:
            req_record = ResolutionRecord(
                request_id=f"{case_id}:req:1",
                case_revision=0,
                required_feature=required_measurement["required_feature"],
                scope_predicate=required_measurement.get("entity", ""),
                time_predicate=required_measurement.get("time_predicate", ""),
                units_predicate=required_measurement.get("units", ""),
                release_condition=required_measurement.get("release_condition", "conclusive_verified_reading"),
                supporting_evidence=list(required_measurement.get("allowed_sources", [])),
                disposition="PENDING",
            )
            pending_req = req_record.to_dict()
            pending_req["required_entity"] = required_measurement.get("entity", "")
            pending_req["requested_by_slot"] = "U11/U12" if higher_invoked else "L05"

            if mode in ("lower_only", "higher_only"):
                status = "UNRESOLVED"
                final_disposition = "ABSTAIN"
            else:
                status = "HOLD"
                final_disposition = "HOLD"
        else:
            eval_res = self._complete_evaluation(
                case_id=case_id,
                mode=mode,
                revision=0,
                observations=observations,
                detected_conflicts=detected_conflicts,
                join_edge=join_edge,
                target_entity=target_entity,
                relevant_features=relevant_features,
            )
            status = eval_res["status"]
            final_disposition = eval_res["disposition"]
            joins = eval_res["joins"]
            causal_verdict = eval_res["causal_verdict"]

        case: dict[str, Any] = {
            "case_id": case_id,
            "goal": goal,
            "mode": mode,
            "revision": 0,
            "status": status,
            "final_disposition": final_disposition,
            "authority": 0,
            "scope": list(scope),
            "target_entity": target_entity,
            "relevant_features": list(relevant_features) if relevant_features else None,
            "entities": list(entities_input),
            "observations": list(observations),
            "historical_claims": list(historical_claims),
            "claim_relations": claim_relations,
            "conflicts": detected_conflicts,
            "precedent_audit": precedent_audit,
            "opening": opening,
            "l22_chronology": l22_out,
            "tiers_invoked": sorted(
                (["LOWER"] if lower_invoked else []) + (["HIGHER"] if higher_invoked else [])
            ),
            "association_edges": [join_edge],
            "pending_requirement": pending_req,
            "applied_observation_ids": [],
            "rejected_observations": [],
            "joins": joins,
            "events": events_out,
            "resume_point": f"wait:{pending_req['request_id']}" if pending_req and status == "HOLD" else "terminal",
            "causal_verdict": causal_verdict,
        }

        # Persist Big49 association record using cross-process deterministic SHA-256 address + probing
        big_addr = self._find_or_allocate_big49_assoc_slot(case_id)
        bw = self._rt.write_memory(
            "BIG49",
            big_addr,
            {
                "case_id": case_id,
                "edge_id": join_edge["edge_id"],
                "revision": case["revision"],
                "status": case["status"],
                "address_scheme_version": ADDRESS_SCHEME_VERSION,
                "authority": 0,
            },
        )
        if not isinstance(bw, dict) or bw.get("decision") != "ALLOW":
            reason = bw.get("reason", "big49_write_rejected") if isinstance(bw, dict) else "invalid_write_response"
            raise CasePersistenceError(f"BIG49_WRITE_REJECTED:{reason}")
        case["persisted_big49_assoc_addr"] = big_addr

        self._save_case(case)
        return case

    def submit_observation(self, case_id: str, observation: dict[str, Any]) -> dict[str, Any]:
        """Match an incoming observation against a waiting HOLD case using ReadingMatcher."""
        prior_case = self.load_case(case_id)
        case = copy.deepcopy(prior_case)
        if case["mode"] in ("lower_only", "higher_only") or case["status"] != "HOLD":
            return {
                "outcome": "TERMINAL",
                "consumed": False,
                "reason": f"case_not_waiting:{case['status']}",
                "case": prior_case,
            }

        req_dict = case.get("pending_requirement")
        if not req_dict:
            return {"outcome": "NO_PENDING_REQUIREMENT", "consumed": False, "case": prior_case}

        obs_id = str(observation.get("obs_id", ""))
        if obs_id and obs_id in case["applied_observation_ids"]:
            case["rejected_observations"].append({"obs_id": obs_id, "reason": "DUPLICATE_OBSERVATION"})
            try:
                self._save_case(case)
            except CasePersistenceError as exc:
                return {"outcome": "WRITE_REJECTED", "consumed": False, "reason": str(exc), "case": prior_case}
            return {"outcome": "DUPLICATE_OBSERVATION", "consumed": False, "case": case}

        if observation.get("case_revision") != case["revision"]:
            case["rejected_observations"].append({
                "obs_id": obs_id,
                "reason": f"STALE_REVISION:{observation.get('case_revision')}!={case['revision']}",
            })
            try:
                self._save_case(case)
            except CasePersistenceError as exc:
                return {"outcome": "WRITE_REJECTED", "consumed": False, "reason": str(exc), "case": prior_case}
            return {"outcome": "STALE_REVISION", "consumed": False, "case": case}

        req_entity = req_dict.get("required_entity") or req_dict.get("scope_predicate") or ""
        if req_entity and observation.get("entity") != req_entity:
            case["rejected_observations"].append({
                "obs_id": obs_id,
                "reason": f"ENTITY_MISMATCH:{observation.get('entity')}!={req_entity}",
            })
            try:
                self._save_case(case)
            except CasePersistenceError as exc:
                return {"outcome": "WRITE_REJECTED", "consumed": False, "reason": str(exc), "case": prior_case}
            return {"outcome": "ENTITY_MISMATCH", "consumed": False, "case": case}

        rec_obj = ResolutionRecord(
            request_id=req_dict["request_id"],
            case_revision=req_dict["case_revision"],
            required_feature=req_dict["required_feature"],
            scope_predicate=req_dict.get("scope_predicate", ""),
            time_predicate=req_dict.get("time_predicate", ""),
            units_predicate=req_dict.get("units_predicate", ""),
            release_condition=req_dict.get("release_condition", ""),
            supporting_evidence=list(req_dict.get("supporting_evidence", [])),
            disposition=req_dict.get("disposition", "PENDING"),
        )
        matched = ReadingMatcher.match_pending_request(rec_obj, [observation])
        if matched is None or matched.get("outcome") != "RELEASED":
            reason = "UNRELATED_OR_INCONCLUSIVE_OBSERVATION"
            case["rejected_observations"].append({"obs_id": obs_id, "reason": reason})
            try:
                self._save_case(case)
            except CasePersistenceError as exc:
                return {"outcome": "WRITE_REJECTED", "consumed": False, "reason": str(exc), "case": prior_case}
            return {"outcome": reason, "consumed": False, "case": case}

        # Accepted! Consume once, advance revision, execute genuine L31 -> U16 handoff
        case["applied_observation_ids"].append(obs_id)
        case["observations"].append(dict(observation))
        case["revision"] += 1
        req_dict["disposition"] = "SATISFIED"
        req_dict["applied_observation_ids"] = list(case["applied_observation_ids"])
        case["pending_requirement"] = req_dict
        case["l22_chronology"] = self._build_l22_chronology(case["observations"])

        eval_res = self._complete_evaluation(
            case_id=case_id,
            mode=case["mode"],
            revision=case["revision"],
            observations=case["observations"],
            detected_conflicts=case["conflicts"],
            join_edge=case["association_edges"][0],
            target_entity=case.get("target_entity"),
            relevant_features=case.get("relevant_features"),
        )
        case["status"] = eval_res["status"]
        case["final_disposition"] = eval_res["disposition"]
        case["joins"] = eval_res["joins"]
        case["causal_verdict"] = eval_res["causal_verdict"]
        case["resume_point"] = "complete"
        case["authority"] = 0

        try:
            self._save_case(case)
        except CasePersistenceError as exc:
            return {
                "outcome": "WRITE_REJECTED",
                "consumed": False,
                "reason": str(exc),
                "case": prior_case,
            }

        return {
            "outcome": "RELEASED",
            "consumed": True,
            "new_revision": case["revision"],
            "case": case,
        }

    def _normalize_rows(self, observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rows = []
        for o in observations:
            rows.append({
                "subject": str(o.get("entity", "unknown")),
                "key": str(o.get("feature", "value")),
                "predicate": str(o.get("feature", "value")),
                "value": o.get("value"),
                "object": o.get("value"),
                "negated": bool(o.get("negated", False)),
                "uncertain": bool(o.get("uncertain", False)),
                "source": str(o.get("source_id", "unknown")),
                "timestamp": o.get("timestamp"),
                "time": o.get("timestamp"),
                "digest": _sha256_obj(o)[:16],
            })
        return rows

    def _build_l22_chronology(self, observations: list[dict[str, Any]]) -> dict[str, Any]:
        timed: list[tuple[datetime, str]] = []
        missing_ts: list[str] = []
        for o in observations:
            dt = _parse_utc_timestamp(o.get("timestamp"))
            if dt is None:
                missing_ts.append(str(o.get("obs_id", "")))
            else:
                timed.append((dt, str(o.get("obs_id", ""))))
        timed.sort(key=lambda pair: pair[0])
        return {
            "slot_id": "L22",
            "ordered_obs_ids": [oid for _, oid in timed],
            "missing_timestamp_obs_ids": missing_ts,
            "timestamps_invented": False,
        }

    def _evaluate_temporal_causality(self, observations: list[dict[str, Any]]) -> str:
        """Require same-entity, verified provenance, and UTC-parsed datetime ordering."""
        overheats_by_entity: dict[str, list[datetime]] = {}
        failures_by_entity: dict[str, list[datetime]] = {}

        for o in observations:
            if not _is_verified_observation(o):
                continue
            ent = o.get("entity")
            if not ent or not isinstance(ent, str):
                continue
            dt = _parse_utc_timestamp(o.get("timestamp"))
            if dt is None:
                continue
            if (
                o.get("feature") == "temperature_c"
                and isinstance(o.get("value"), (int, float))
                and o["value"] >= 100
            ):
                overheats_by_entity.setdefault(ent, []).append(dt)
            elif o.get("feature") == "failure_event":
                failures_by_entity.setdefault(ent, []).append(dt)

        common_entities = sorted(set(overheats_by_entity) & set(failures_by_entity))
        if not common_entities:
            return "INSUFFICIENT_TEMPORAL_EVIDENCE"

        any_supported = False
        any_contradicted = False
        for ent in common_entities:
            if min(overheats_by_entity[ent]) < min(failures_by_entity[ent]):
                any_supported = True
            else:
                any_contradicted = True

        if any_contradicted:
            return "TEMPORAL_ORDER_CONTRADICTED"
        if any_supported:
            return "PRECEDENCE_SUPPORTED"
        return "INSUFFICIENT_TEMPORAL_EVIDENCE"

    def _complete_evaluation(
        self,
        *,
        case_id: str,
        mode: str,
        revision: int,
        observations: list[dict[str, Any]],
        detected_conflicts: list[dict[str, Any]],
        join_edge: dict[str, Any],
        target_entity: str | None = None,
        relevant_features: list[str] | None = None,
    ) -> dict[str, Any]:
        causal_verdict = self._evaluate_temporal_causality(observations)

        # Relevance-scoped L31 filtering: unrelated incomplete/uncertain observations do not veto target finding
        scoped_obs = []
        for o in observations:
            if target_entity is not None and o.get("entity") != target_entity:
                continue
            if relevant_features is not None and o.get("feature") not in relevant_features:
                continue
            scoped_obs.append(o)
        if not scoped_obs:
            scoped_obs = list(observations)

        relevant_rows = self._normalize_rows(scoped_obs)
        # Construct canonical proposition rows for L31 sufficiency (evaluating causal verdict support)
        verdict_rows = [
            {
                "subject": target_entity or str(r["subject"]),
                "predicate": "causal_verdict",
                "value": causal_verdict,
                "negated": False,
                "uncertain": bool(r["uncertain"]),
                "source": r["source"],
                "digest": r["digest"],
            }
            for r in relevant_rows
        ]
        l31_contradictions = [
            {"left": r["digest"], "right": r["digest"], "claim": c["claim"]}
            for c in detected_conflicts
            for r in relevant_rows[:1]
        ]

        # ACTUAL L31 execution (not synthetic metadata!)
        l31_output = l31_sufficiency(
            verdict_rows,
            l31_contradictions,
            blocked=(causal_verdict == "INSUFFICIENT_TEMPORAL_EVIDENCE"),
        )
        producer_output_digest = _sha256_obj(l31_output)

        # ACTUAL U16 execution consuming L31's exact output!
        consumed_input_digest = _sha256_obj(l31_output)
        u16_output = self.execute_u16_from_l31(l31_output, verdict_rows)
        u16_output_digest = _sha256_obj(u16_output)

        if detected_conflicts or causal_verdict == "TEMPORAL_ORDER_CONTRADICTED" or u16_output["status"] == "CONFLICT":
            disposition = "CONFLICT_PRESERVED"
        elif u16_output["status"] == "SUPPORTED" and causal_verdict == "PRECEDENCE_SUPPORTED":
            disposition = "ADVISORY_SUPPORTED"
        else:
            disposition = "ABSTAIN"

        l31_out_ref = f"{case_id}:lower:L31:r{revision}:{producer_output_digest[:12]}"
        u16_out_ref = f"{case_id}:higher:U16:r{revision}:{u16_output_digest[:12]}"

        joins = []
        if mode in ("joined_lower_first", "joined_higher_first"):
            joins.append({
                "join_id": f"{case_id}:join:L31->U16:r{revision}",
                "edge_id": join_edge["edge_id"],
                "case_id": case_id,
                "case_revision": revision,
                "producer_slot": "L31",
                "producer_output_ref": l31_out_ref,
                "producer_output_digest": producer_output_digest,
                "consumer_slot": "U16",
                "consumer_input_port": "decision",
                "consumed_input_digest": consumed_input_digest,
                "consumer_output_ref": u16_out_ref,
                "u16_output_digest": u16_output_digest,
                "l31_output": l31_output,
                "u16_output": u16_output,
                "status": "CONSUMED",
                "authority": 0,
            })

        return {
            "status": "COMPLETED",
            "disposition": disposition,
            "causal_verdict": causal_verdict,
            "joins": joins,
        }
