# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Integration 008.1 | Date: 2026-11-27 | Document Type: Implementation | Authority: ZERO
"""Build 44.9 (007.1) — Unified SAB Metacognition Blocks (L36-L42 / U36-U42).

Extracted from Grok's Build 007 progress implementation and hardened for
Build 007.1 Unified Cognitive Integration:
  - Authority ZERO strictly enforced on all 14 functions.
  - Strict canonical JSON serialization (no default=str; NaN/Inf and
    unsupported non-JSON types are rejected fail-closed).
  - Independent producer-digest verification on every Higher-49 audit
    (U36, U37, U38, U39, U40, U41, U42): rejects forged digests, stale
    case_revision, cross-case mismatches, malformed schemas, and
    unauthorized callers.
  - 13 active SAB bindings in SAB_BOUND_OPERATIONS (L36-L42, U36, U38-U42);
    U37 remains deliberately UNBOUND to preserve historical relationship-engine
    compatibility. L37 findings route through U11/U12 information requirements.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Mapping


class SABValidationError(ValueError):
    """Fail-closed validation error for SAB metacognition crossings."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(f"{message} [{code}]")
        self.code = code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_serialize(payload: Any) -> str:
    """Strict canonical JSON serialization (rejects unsupported types and NaN/Inf)."""
    try:
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise SABValidationError(
            f"payload is not canonically JSON-serializable: {exc}",
            "CANONICAL_SERIALIZATION_ERROR",
        ) from exc


def canonical_digest(payload: Any) -> str:
    """Full 64-hex SHA-256 canonical digest."""
    return hashlib.sha256(canonical_serialize(payload).encode("utf-8")).hexdigest()


def _seal(record: dict[str, Any]) -> dict[str, Any]:
    out = dict(record)
    out.pop("digest", None)
    out["digest"] = canonical_digest(out)
    return out


def verify_producer_observation(
    observation: Mapping[str, Any],
    *,
    expected_slot: str,
    expected_schema: str,
    expected_case_id: str | None = None,
    expected_case_revision: int | None = None,
    authorized: bool = True,
) -> str:
    """Independently verify a Lower SAB observation before Higher consumption.

    Rejects:
      - Unauthorized invocation (UNAUTHORIZED)
      - Non-mapping or missing required fields / wrong slot / wrong schema (MALFORMED_OBSERVATION)
      - Non-zero authority (AUTHORITY_VIOLATION)
      - Cross-case mismatch (CROSS_CASE_MISMATCH)
      - Stale or mismatched case_revision (STALE_REVISION)
      - Missing or forged canonical SHA-256 digest (FORGED_DIGEST)
    Returns the independently recomputed 64-hex canonical digest.
    """
    if not authorized:
        raise SABValidationError(f"unauthorized consumption of {expected_slot}", "UNAUTHORIZED")
    if not isinstance(observation, Mapping):
        raise SABValidationError(f"{expected_slot} observation must be a mapping", "MALFORMED_OBSERVATION")
    if observation.get("slot_id") != expected_slot:
        raise SABValidationError(
            f"expected producer slot {expected_slot!r}, got {observation.get('slot_id')!r}",
            "MALFORMED_OBSERVATION",
        )
    if observation.get("schema_version") != expected_schema:
        raise SABValidationError(
            f"expected schema {expected_schema!r}, got {observation.get('schema_version')!r}",
            "MALFORMED_OBSERVATION",
        )
    if observation.get("authority") != 0:
        raise SABValidationError("SAB observation must carry authority=0", "AUTHORITY_VIOLATION")

    case_id = observation.get("case_id")
    case_rev = observation.get("case_revision")
    if not isinstance(case_id, str) or not case_id:
        raise SABValidationError("missing valid case_id", "MALFORMED_OBSERVATION")
    if type(case_rev) is not int or case_rev < 0:
        raise SABValidationError("missing valid integer case_revision", "MALFORMED_OBSERVATION")

    if expected_case_id is not None and case_id != expected_case_id:
        raise SABValidationError(
            f"cross-case observation rejected: expected {expected_case_id!r}, got {case_id!r}",
            "CROSS_CASE_MISMATCH",
        )
    if expected_case_revision is not None and case_rev != expected_case_revision:
        raise SABValidationError(
            f"stale revision rejected: expected {expected_case_revision}, got {case_rev}",
            "STALE_REVISION",
        )

    claimed_digest = observation.get("digest")
    if not isinstance(claimed_digest, str) or len(claimed_digest) != 64:
        raise SABValidationError("missing or non-64-hex producer digest", "FORGED_DIGEST")

    body = {k: v for k, v in observation.items() if k != "digest"}
    recomputed = canonical_digest(body)
    if recomputed != claimed_digest:
        raise SABValidationError(
            f"forged or tampered {expected_slot} digest: claimed={claimed_digest[:12]}... recomputed={recomputed[:12]}...",
            "FORGED_DIGEST",
        )
    return recomputed


# ---------------------------------------------------------------------------
# Lower 49 — Self-monitoring observations (L36-L42)
# ---------------------------------------------------------------------------

def L36_execution_state_observation(
    case: Mapping[str, Any],
    invocation_records: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """L36 — Execution-state observation over actual invocation records."""
    records = list(invocation_records if invocation_records is not None else (case.get("invocations") or []))
    executed = [r for r in records if (r.get("disposition") or r.get("status")) in ("EXECUTED", "SUCCESS", "OK", "AUDITED", "SUPPORTED", "CONFLICT", "ABSTAIN", "REVIEWED", "CONFLICT_PRESERVED")]
    failed = [r for r in records if (r.get("disposition") or r.get("status")) in ("FAILED", "ERROR", "REJECTED", "DENIED")]
    skipped = [r for r in records if (r.get("disposition") or r.get("status")) in ("SKIPPED", "PASSIVE", "REPLAY", "UNSUPPORTED")]
    return _seal({
        "schema_version": "sab-l36/1.0",
        "slot_id": "L36",
        "case_id": case.get("case_id"),
        "case_revision": int(case.get("revision", 0)),
        "timestamp": _now(),
        "total_invocations": len(records),
        "executed_count": len(executed),
        "failed_count": len(failed),
        "skipped_count": len(skipped),
        "slot_ids_executed": sorted({str(r.get("slot_id")) for r in executed if r.get("slot_id")}),
        "slot_ids_failed": sorted({str(r.get("slot_id")) for r in failed if r.get("slot_id")}),
        "authority": 0,
    })


def L37_missing_input_detection(
    case: Mapping[str, Any],
    required_contracts: list[Mapping[str, Any]] | None = None,
    available_refs: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """L37 — Missing-information examination."""
    required = list(required_contracts if required_contracts is not None else (case.get("required_inputs") or []))
    available = list(available_refs if available_refs is not None else (case.get("evidence_refs") or []))
    avail_ids = {r.get("feature") or r.get("id") or r.get("ref") or r.get("source_id") for r in available}
    missing, satisfied, invalid = [], [], []
    for req in required:
        fid = req.get("feature") or req.get("id") or req.get("required_feature")
        if fid is None:
            invalid.append(dict(req))
        elif fid in avail_ids:
            satisfied.append(dict(req))
        else:
            missing.append(dict(req))
    return _seal({
        "schema_version": "sab-l37/1.0",
        "slot_id": "L37",
        "case_id": case.get("case_id"),
        "case_revision": int(case.get("revision", 0)),
        "timestamp": _now(),
        "missing": missing,
        "satisfied": satisfied,
        "invalid": invalid,
        "missing_count": len(missing),
        "authority": 0,
    })


def L38_evidence_reference_examination(
    case: Mapping[str, Any],
    evidence_refs: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """L38 — Evidence-reference examination."""
    refs = list(evidence_refs if evidence_refs is not None else (case.get("evidence_refs") or []))
    intact, broken, missing_digest = [], [], []
    for ref in refs:
        d = ref.get("digest") or ref.get("sha256")
        if not isinstance(d, str) or len(d) < 16:
            missing_digest.append(dict(ref))
        elif ref.get("status") in ("BROKEN", "CORRUPT", "MISSING"):
            broken.append(dict(ref))
        else:
            intact.append(dict(ref))
    return _seal({
        "schema_version": "sab-l38/1.0",
        "slot_id": "L38",
        "case_id": case.get("case_id"),
        "case_revision": int(case.get("revision", 0)),
        "timestamp": _now(),
        "intact_count": len(intact),
        "broken_count": len(broken),
        "missing_digest_count": len(missing_digest),
        "broken": broken,
        "missing_digest": missing_digest,
        "authority": 0,
    })


def L39_unresolved_contradiction_detection(
    case: Mapping[str, Any],
    claims: list[Mapping[str, Any]] | None = None,
    conflicts: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """L39 — Unresolved-contradiction examination."""
    confs = list(conflicts if conflicts is not None else (case.get("conflicts") or []))
    unresolved = [dict(c) for c in confs if c.get("status") not in ("RESOLVED", "WITHDRAWN", "SUPERSEDED")]
    return _seal({
        "schema_version": "sab-l39/1.0",
        "slot_id": "L39",
        "case_id": case.get("case_id"),
        "case_revision": int(case.get("revision", 0)),
        "timestamp": _now(),
        "unresolved_count": len(unresolved),
        "unresolved": unresolved,
        "total_conflicts": len(confs),
        "authority": 0,
    })


def L40_memory_reference_examination(
    case: Mapping[str, Any],
    memory_refs: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """L40 — Governed memory-reference examination.

    Requires governed storage identity (record_id, owner, revision, digest,
    provenance, storage_verified=True) and never auto-promotes caller claims.
    """
    refs = list(memory_refs if memory_refs is not None else (case.get("memory_refs") or []))
    qualified, unqualified = [], []
    for ref in refs:
        has_gov_fields = (
            bool(ref.get("record_id"))
            and bool(ref.get("owner"))
            and ref.get("revision") is not None
            and isinstance(ref.get("digest"), str)
            and len(ref.get("digest", "")) == 64
            and bool(ref.get("provenance"))
            and ref.get("storage_verified") is True
            and not ref.get("sham", False)
        )
        if has_gov_fields:
            qualified.append(dict(ref))
        else:
            unqualified.append(dict(ref))
    return _seal({
        "schema_version": "sab-l40/1.0",
        "slot_id": "L40",
        "case_id": case.get("case_id"),
        "case_revision": int(case.get("revision", 0)),
        "timestamp": _now(),
        "qualified_count": len(qualified),
        "unqualified_count": len(unqualified),
        "qualified": qualified,
        "unqualified": unqualified,
        "authority": 0,
    })


def L41_processing_stagnation_detection(
    case: Mapping[str, Any],
    previous_progress: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """L41 — Investigation stagnation detection."""
    prev = previous_progress if previous_progress is not None else (case.get("previous_progress") or {})
    current_status = case.get("status") or case.get("lifecycle")
    prev_status = prev.get("status")
    invocations_now = len(case.get("invocations") or [])
    invocations_prev = int(prev.get("invocation_count", 0))
    stagnant = (
        current_status == prev_status
        and invocations_now == invocations_prev
        and current_status not in ("COMPLETED", "CLOSED", "ABSTAIN", "CONFLICT")
    )
    return _seal({
        "schema_version": "sab-l41/1.0",
        "slot_id": "L41",
        "case_id": case.get("case_id"),
        "case_revision": int(case.get("revision", 0)),
        "timestamp": _now(),
        "stagnant": stagnant,
        "current_status": current_status,
        "previous_status": prev_status,
        "invocation_delta": invocations_now - invocations_prev,
        "recommendation": "ESCALATE" if stagnant else "CONTINUE",
        "authority": 0,
    })


def canonical_evidence_digest(ev: Mapping[str, Any]) -> str:
    """Canonical SHA-256 digest over an admissible/inadmissible evidence record."""
    core = {
        "entity": ev.get("entity"),
        "predicate": ev.get("predicate"),
        "feature": ev.get("feature", ev.get("predicate")),
        "value": ev.get("value"),
        "event_time": ev.get("event_time"),
        "source": ev.get("source"),
        "admissible": bool(ev.get("admissible", True)),
        "source_quality": int(ev.get("source_quality", 1)),
    }
    return canonical_digest(core)


def _parse_event_timestamp(ts: Any) -> float:
    if not ts:
        return -1.0
    s = str(ts).replace("Z", "+00:00")
    return datetime.fromisoformat(s).astimezone(timezone.utc).timestamp()


def _extract_support_digests(support: Any) -> set[str]:
    digs: set[str] = set()
    for ref in (support or []):
        if isinstance(ref, str) and ref:
            digs.add(ref)
        elif isinstance(ref, Mapping):
            for k in ("left", "right", "digest", "ref", "evidence_digest", "observation_id"):
                v = ref.get(k)
                if isinstance(v, str) and v:
                    digs.add(v)
    return digs


class NativeClosingGateStore:
    """Thread-safe durable SQLite store for native L42/U42 restart persistence
    and atomic single-winner concurrent obligation satisfaction."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=FULL")
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS native_l42_cases (
                case_id TEXT PRIMARY KEY,
                revision INTEGER NOT NULL,
                transport_released INTEGER NOT NULL DEFAULT 0,
                factually_satisfied INTEGER NOT NULL DEFAULT 0,
                state_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS native_l42_obligations (
                case_id TEXT NOT NULL,
                obligation_id TEXT NOT NULL,
                status TEXT NOT NULL,
                winner_digest TEXT,
                winner_source TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (case_id, obligation_id)
            );
        """)
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def save_case(
        self,
        case_id: str,
        revision: int,
        transport_released: bool,
        factually_satisfied: bool,
        state: Mapping[str, Any],
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO native_l42_cases VALUES (?, ?, ?, ?, ?)",
                (
                    str(case_id),
                    int(revision),
                    1 if transport_released else 0,
                    1 if factually_satisfied else 0,
                    canonical_serialize(dict(state)),
                ),
            )
            self._conn.commit()

    def load_case(self, case_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT revision, transport_released, factually_satisfied, state_json FROM native_l42_cases WHERE case_id=?",
                (str(case_id),),
            ).fetchone()
            if row is None:
                return None
            return {
                "case_id": str(case_id),
                "revision": int(row[0]),
                "transport_released": bool(row[1]),
                "factually_satisfied": bool(row[2]),
                "state": json.loads(row[3]),
            }

    def register_obligation(self, case_id: str, obligation_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO native_l42_obligations VALUES (?, ?, 'PENDING', NULL, NULL, 0)",
                (str(case_id), str(obligation_id)),
            )
            self._conn.commit()

    def try_satisfy_obligation_atomic(
        self,
        case_id: str,
        obligation_id: str,
        ev: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Atomically satisfy a single pending obligation under concurrent responders."""
        dig = canonical_evidence_digest(ev)
        with self._lock:
            if self._conn.in_transaction:
                self._conn.commit()
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT status, winner_digest, winner_source, attempts FROM native_l42_obligations WHERE case_id=? AND obligation_id=?",
                    (str(case_id), str(obligation_id)),
                ).fetchone()
                if row is None:
                    self._conn.rollback()
                    return {"accepted": False, "reason": "UNKNOWN_OBLIGATION"}
                st, wdig, wsrc, att = row
                self._conn.execute(
                    "UPDATE native_l42_obligations SET attempts=? WHERE case_id=? AND obligation_id=?",
                    (int(att) + 1, str(case_id), str(obligation_id)),
                )
                if st == "SATISFIED":
                    self._conn.commit()
                    return {
                        "accepted": False,
                        "reason": "ALREADY_SATISFIED",
                        "winner_digest": wdig,
                        "winner_source": wsrc,
                    }
                if not bool(ev.get("admissible", True)) or int(ev.get("source_quality", 1)) <= 0:
                    self._conn.commit()
                    return {"accepted": False, "reason": "INADMISSIBLE_EVIDENCE"}
                self._conn.execute(
                    "UPDATE native_l42_obligations SET status='SATISFIED', winner_digest=?, winner_source=? WHERE case_id=? AND obligation_id=?",
                    (dig, str(ev.get("source", "unknown")), str(case_id), str(obligation_id)),
                )
                self._conn.commit()
                return {
                    "accepted": True,
                    "reason": "SATISFIED_FIRST",
                    "winner_digest": dig,
                    "winner_source": str(ev.get("source", "unknown")),
                }
            except BaseException:
                self._conn.rollback()
                raise


def _evaluate_l42_structured_contract(
    case: Mapping[str, Any],
    unresolved_joins: list[Mapping[str, Any]],
    *,
    evidence: list[Mapping[str, Any]] | None = None,
    goal_clauses: list[Mapping[str, Any]] | None = None,
    ious: list[Mapping[str, Any]] | None = None,
    l31_consumption_ref: Mapping[str, Any] | None = None,
    released_readings: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Mandatory L42 semantic closing assessment for structured clause/IOU/evidence contracts."""
    case_id = str(case.get("case_id") or "")
    revision = int(case.get("revision", 0))
    goal_text = str(case.get("goal", "")).strip()
    clauses = list(goal_clauses if goal_clauses is not None else (case.get("goal_clauses") or []))
    iou_list = list(ious if ious is not None else (case.get("ious") or []))
    evidence_list = list(evidence if evidence is not None else (case.get("evidence") or []))
    l31_ref = l31_consumption_ref if l31_consumption_ref is not None else case.get("l31_consumption_ref")
    released_list = list(
        released_readings if released_readings is not None else (case.get("released_readings") or case.get("native_released") or [])
    )
    continuation_reachable = bool(case.get("continuation_reachable", True))
    resumptions_used = int(case.get("resumptions_used", 0))
    max_resumptions = int(case.get("max_resumptions", 8))
    transport_released_flag = bool(case.get("transport_released", False))

    ev_by_digest: dict[str, dict[str, Any]] = {}
    for ev in evidence_list:
        d = canonical_evidence_digest(ev)
        ev_by_digest[d] = {**dict(ev), "_digest": d}

    # Empty goals or empty obligation/clause sets cannot complete
    if not goal_text or (not clauses and not iou_list):
        return {
            "contract_mode": "structured_semantic_closing_gate",
            "evaluated_by": "L42_closing_state_production",
            "case_id": case_id,
            "case_revision": revision,
            "lifecycle": "UNRESOLVED",
            "decision": "ABSTAIN",
            "answers": {},
            "closing_qualified": False,
            "factual_completion_qualified": False,
            "blocking_reasons": ["empty_goal_or_obligations"],
            "clause_results": [],
            "iou_dispositions": [],
            "l31_consumption_valid": False,
            "l31_consumption_ref": dict(l31_ref) if isinstance(l31_ref, Mapping) else None,
            "authenticated_evidence_digests": sorted(ev_by_digest.keys()),
            "consumed_evidence_digests": [],
            "unconsumed_released_readings": [],
            "continuation_reachable": continuation_reachable,
            "resumptions_used": resumptions_used,
            "max_resumptions": max_resumptions,
            "transport_released_only": transport_released_flag,
        }

    clause_results: list[dict[str, Any]] = []
    answers: dict[str, Any] = {}
    consumed_digests: list[str] = []
    blocking_reasons: list[str] = []
    has_conflict = False
    has_unresolved_mandatory = False

    for cl in clauses:
        cid = str(cl["clause_id"])
        ent = str(cl["entity"])
        pred = str(cl["predicate"])
        feat = str(cl.get("feature", pred))
        req_evt = cl.get("event_time")
        mandatory = bool(cl.get("mandatory", True))

        allowed_sources = set(case.get("acceptable_sources") or (case.get("inputs") or {}).get("acceptable_sources") or [])
        matching_admissible = []
        for ev in ev_by_digest.values():
            if ev.get("entity") != ent or ev.get("predicate") != pred or ev.get("feature", ev.get("predicate")) != feat:
                continue
            # Fix 6: Enforce Suit/case acceptable_sources provenance over caller-controlled admissible/quality flags
            if allowed_sources and ev.get("source") not in allowed_sources:
                continue
            if not bool(ev.get("admissible", True)) or int(ev.get("source_quality", 1)) <= 0:
                continue
            if req_evt is not None and ev.get("event_time") != req_evt:
                continue
            matching_admissible.append(ev)

        if not matching_admissible:
            clause_results.append({
                "clause_id": cid, "entity": ent, "predicate": pred, "feature": feat,
                "mandatory": mandatory, "status": "UNRESOLVED", "value": None,
                "evidence_digest": None, "reason": "no_admissible_evidence",
            })
            if mandatory:
                has_unresolved_mandatory = True
                blocking_reasons.append(f"unresolved_clause:{cid}")
            continue

        max_ts = max(_parse_event_timestamp(ev.get("event_time")) for ev in matching_admissible)
        latest_group = [ev for ev in matching_admissible if _parse_event_timestamp(ev.get("event_time")) == max_ts]
        distinct_vals = {canonical_serialize(ev.get("value")) for ev in latest_group}
        if len(distinct_vals) == 1:
            chosen = max(latest_group, key=lambda e: int(e.get("source_quality", 1)))
            answers[f"{ent}.{pred}"] = chosen.get("value")
            if chosen["_digest"] not in consumed_digests:
                consumed_digests.append(chosen["_digest"])
            clause_results.append({
                "clause_id": cid, "entity": ent, "predicate": pred, "feature": feat,
                "mandatory": mandatory, "status": "SUPPORTED", "value": chosen.get("value"),
                "event_time": chosen.get("event_time"), "evidence_digest": chosen["_digest"],
                "reason": "verified_admissible_match",
            })
        else:
            max_q = max(int(ev.get("source_quality", 1)) for ev in latest_group)
            top_q_group = [ev for ev in latest_group if int(ev.get("source_quality", 1)) == max_q]
            top_q_vals = {canonical_serialize(ev.get("value")) for ev in top_q_group}
            if len(top_q_vals) == 1:
                chosen = top_q_group[0]
                answers[f"{ent}.{pred}"] = chosen.get("value")
                if chosen["_digest"] not in consumed_digests:
                    consumed_digests.append(chosen["_digest"])
                clause_results.append({
                    "clause_id": cid, "entity": ent, "predicate": pred, "feature": feat,
                    "mandatory": mandatory, "status": "SUPPORTED", "value": chosen.get("value"),
                    "event_time": chosen.get("event_time"), "evidence_digest": chosen["_digest"],
                    "reason": "resolved_by_higher_source_quality",
                })
            else:
                has_conflict = True
                blocking_reasons.append(f"same_event_conflict:{cid}")
                clause_results.append({
                    "clause_id": cid, "entity": ent, "predicate": pred, "feature": feat,
                    "mandatory": mandatory, "status": "CONFLICT", "value": None,
                    "event_time": latest_group[0].get("event_time"), "evidence_digest": None,
                    "evidence_digests": sorted(ev["_digest"] for ev in top_q_group),
                    "reason": "same_event_equal_quality_contradiction",
                })

    iou_dispositions: list[dict[str, Any]] = []
    has_unsatisfied_iou = False
    for iou in iou_list:
        iid = str(iou["iou_id"])
        claimed_dig = iou.get("linked_evidence_digest")
        ev = ev_by_digest.get(str(claimed_dig)) if claimed_dig else None
        allowed_sources_iou = set(case.get("acceptable_sources") or (case.get("inputs") or {}).get("acceptable_sources") or [])
        ev_valid = (
            ev is not None
            and (not allowed_sources_iou or ev.get("source") in allowed_sources_iou)
            and bool(ev.get("admissible", True))
            and int(ev.get("source_quality", 1)) > 0
            and ev.get("entity") == iou.get("entity")
            and ev.get("predicate") == iou.get("predicate")
            and ev.get("feature", ev.get("predicate")) == iou.get("feature", iou.get("predicate"))
            and (iou.get("event_time") is None or ev.get("event_time") == iou.get("event_time"))
        )
        if ev_valid:
            if ev["_digest"] not in consumed_digests:
                consumed_digests.append(ev["_digest"])
            iou_dispositions.append({
                "iou_id": iid,
                "claimed_factually_satisfied": bool(iou.get("factually_satisfied", False)),
                "transport_released": bool(iou.get("transport_released", transport_released_flag)),
                "derived_factually_satisfied": True,
                "disposition": "SATISFIED",
                "verified_evidence_digest": ev["_digest"],
                "reason": "verified_matching_admissible_evidence",
            })
        else:
            has_unsatisfied_iou = True
            reason = "missing_matching_evidence" if ev is None else "linked_evidence_mismatch_or_inadmissible"
            blocking_reasons.append(f"iou_unsatisfied:{iid}:{reason}")
            iou_dispositions.append({
                "iou_id": iid,
                "claimed_factually_satisfied": bool(iou.get("factually_satisfied", False)),
                "transport_released": bool(iou.get("transport_released", transport_released_flag)),
                "derived_factually_satisfied": False,
                "disposition": "UNSATISFIED",
                "verified_evidence_digest": None,
                "reason": reason,
            })

    consumed_set = set(consumed_digests)

    # Check released_readings: released-but-unconsumed readings MUST block completion
    unconsumed_released: list[str] = []
    for rr in released_list:
        rdig = rr.get("digest") or rr.get("observation_id")
        if not rdig or str(rdig) not in consumed_set:
            unconsumed_released.append(str(rdig or "<missing_digest>"))
    if unconsumed_released:
        blocking_reasons.append("released_reading_unconsumed")

    # Strict L31 consumption reference binding
    l31_valid = False
    if isinstance(l31_ref, Mapping):
        raw_digs = l31_ref.get("evidence_digests")
        if raw_digs is not None:
            ref_digs = {str(d) for d in raw_digs if d}
        elif l31_ref.get("evidence_digest"):
            ref_digs = {str(l31_ref["evidence_digest"])}
        else:
            ref_digs = set()
        l31_valid = (
            l31_ref.get("case_id") == case_id
            and int(l31_ref.get("case_revision", -1)) == revision
            and bool(ref_digs)
            and bool(consumed_set)
            and ref_digs == consumed_set
        )
    if not l31_valid and not has_conflict and not has_unresolved_mandatory and not has_unsatisfied_iou:
        blocking_reasons.append("l31_consumption_invalid_or_stale")

    if unresolved_joins:
        blocking_reasons.append(f"unresolved_joins:{len(unresolved_joins)}")

    if has_conflict:
        lifecycle = "COMPLETED"
        decision = "CONFLICT"
        closing_qualified = False
    elif (
        not has_unresolved_mandatory
        and not has_unsatisfied_iou
        and not unconsumed_released
        and l31_valid
        and len(unresolved_joins) == 0
    ):
        lifecycle = "COMPLETED"
        decision = "SUPPORTED"
        closing_qualified = True
    else:
        can_continue = continuation_reachable and (resumptions_used < max_resumptions)
        lifecycle = "HOLD" if can_continue else "UNRESOLVED"
        decision = "ABSTAIN"
        closing_qualified = False

    return {
        "contract_mode": "structured_semantic_closing_gate",
        "evaluated_by": "L42_closing_state_production",
        "case_id": case_id,
        "case_revision": revision,
        "lifecycle": lifecycle,
        "decision": decision,
        "answers": answers if decision == "SUPPORTED" else {},
        "closing_qualified": closing_qualified,
        "factual_completion_qualified": closing_qualified,
        "blocking_reasons": blocking_reasons,
        "clause_results": clause_results,
        "iou_dispositions": iou_dispositions,
        "l31_consumption_valid": l31_valid,
        "l31_consumption_ref": dict(l31_ref) if isinstance(l31_ref, Mapping) else None,
        "authenticated_evidence_digests": sorted(ev_by_digest.keys()),
        "consumed_evidence_digests": sorted(consumed_set),
        "unconsumed_released_readings": unconsumed_released,
        "continuation_reachable": continuation_reachable,
        "resumptions_used": resumptions_used,
        "max_resumptions": max_resumptions,
        "transport_released_only": bool(transport_released_flag and not closing_qualified),
    }


def _evaluate_l42_native_runtime_contract(
    case: Mapping[str, Any],
    unresolved_joins: list[Mapping[str, Any]],
    pending_reqs: list[Mapping[str, Any]],
    *,
    released_readings: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """R003 Hardened L42 Native Runtime Semantic Closing Assessment.

    Enforces all 6 native trust-boundary invariants using existing runtime, Suit,
    and governed storage records (no replacement engines):
      1. Genuine native admission records (L03/L31 invocations at case_revision) —
         never trusting caller-supplied accepted_rows or evidence_refs alone.
      2. L31 output bound to actual L31 invocation, case_id, case_revision,
         evidence digests, authorization, and U16 consumption/join.
      3. Adversarial qualification of higher_only and lower_only mode paths.
      4. Native continuation availability derived from routes, pending obligations,
         resumptions, and max_resumptions.
      5. Legitimate HOLD vs terminal UNRESOLVED preservation.
      6. Provenance & source authorization verified against Suit/case acceptable_sources,
         never trusting caller-controlled admissible/source_quality flags.
    """
    case_id = str(case.get("case_id") or "")
    revision = int(case.get("revision", 0))
    gc = case.get("goal_contract") if isinstance(case.get("goal_contract"), Mapping) else None
    dec = case.get("decision") if isinstance(case.get("decision"), Mapping) else None
    mode = str(case.get("mode") or "")
    waiting = list(case.get("waiting") or [])
    inputs = case.get("inputs") if isinstance(case.get("inputs"), Mapping) else {}
    outputs = list(case.get("outputs") or [])
    invocations = [inv for inv in (case.get("invocations") or []) if isinstance(inv, Mapping)]
    joins = [j for j in (case.get("joins") or []) if isinstance(j, Mapping)]
    all_case_reqs = [r for r in (case.get("requirements") or []) if isinstance(r, Mapping)]
    released_list = list(
        released_readings if released_readings is not None else (case.get("released_readings") or case.get("native_released") or [])
    )

    # Native invocation lookup at current case_revision
    def _matching_invs(slot_id: str, *, output_ref: str | None = None) -> list[Mapping[str, Any]]:
        res = []
        for inv in invocations:
            if inv.get("slot_id") != slot_id or inv.get("status") != "OK":
                continue
            inv_rev = inv.get("case_revision", inv.get("revision"))
            if inv_rev is None or int(inv_rev) != revision:
                continue
            if output_ref is not None and inv.get("output_ref") != output_ref:
                continue
            if inv.get("authorized") is False:
                continue
            res.append(inv)
        return res

    l03_invs = _matching_invs("L03")
    l31_invs = _matching_invs("L31")
    u13_invs = _matching_invs("U13")
    u16_invs = _matching_invs("U16")

    # Fix 2: Bind L31 outputs to actual L31 invocation, case_id, revision, digests, and U16 consumption
    l31_outputs = [o for o in outputs if isinstance(o, Mapping) and o.get("slot_id") == "L31"]
    l31_rev_matched: list[Mapping[str, Any]] = []
    forged_l31 = False
    for o in l31_outputs:
        if int(o.get("revision", -1)) != revision:
            continue
        oref = str(o.get("output_ref") or "")
        if case_id and not oref.startswith(f"{case_id}:"):
            forged_l31 = True
            continue
        if l31_invs:
            if any(inv.get("output_ref") == oref for inv in l31_invs):
                l31_rev_matched.append(o)
            else:
                forged_l31 = True
        else:
            # L31 output present in case["outputs"] with NO matching L31 invocation -> forged L31!
            forged_l31 = True

    l31_support_digests: set[str] = set()
    l31_u16_consumed = False
    for o in l31_rev_matched:
        rs = o.get("result_summary")
        if isinstance(rs, Mapping):
            l31_support_digests |= _extract_support_digests(rs.get("support"))
        if "U16" in (o.get("consumed_by") or []):
            l31_u16_consumed = True

    l31_orefs = {str(o.get("output_ref")) for o in l31_rev_matched if o.get("output_ref")}
    u16_orefs = {str(inv.get("output_ref")) for inv in u16_invs if inv.get("output_ref")}
    u16_join_consumed = any(
        (j.get("producer") or {}).get("slot_id") == "L31"
        and str((j.get("producer") or {}).get("output_ref") or "") in l31_orefs
        and (j.get("consumer") or {}).get("slot_id") == "U16"
        and (not u16_orefs or str(j.get("consumed_output_ref") or "") in u16_orefs)
        and j.get("status") in ("CONSUMED", "COMPLETE", "SATISFIED")
        for j in joins
    )

    # R004-F01: Bind every admitted evidence digest strictly to its genuine L03 admission output
    # (or invocation-verified L31 output). A matching L03 invocation alone NEVER authenticates
    # arbitrary caller-injected rows in accepted_rows!
    auth_digests: set[str] = set()
    accepted_rows_list = [r for r in (inputs.get("accepted_rows") or []) if isinstance(r, Mapping)]
    l03_inv_orefs = {str(inv.get("output_ref")) for inv in l03_invs if inv.get("output_ref")}
    l03_outputs_matched = [
        o for o in outputs
        if isinstance(o, Mapping)
        and o.get("slot_id") == "L03"
        and int(o.get("revision", -1)) == revision
        and str(o.get("output_ref") or "") in l03_inv_orefs
    ]
    l03_admitted_digests: set[str] = set()
    for o in l03_outputs_matched:
        rs = o.get("result_summary")
        if isinstance(rs, Mapping) and isinstance(rs.get("admitted_digests"), list):
            l03_admitted_digests |= {str(d) for d in rs["admitted_digests"] if d}
    has_native_l03_admission = bool(l03_invs) and (bool(l03_admitted_digests) or bool(l31_rev_matched))
    auth_digests |= l03_admitted_digests
    # Invocation-verified L31 output digests (persisted across cold restarts)
    if l31_rev_matched and l31_support_digests:
        auth_digests |= l31_support_digests

    # Fix 6: Suit/case acceptable_sources provenance verification (never trust caller flags).
    # Initial observations admitted by native L03 at start_case may carry their own source,
    # whereas resumed/released readings and any un-admitted caller records MUST match allowed_sources.
    allowed_sources = set(case.get("acceptable_sources") or inputs.get("acceptable_sources") or [])
    if allowed_sources:
        for req in all_case_reqs:
            for sid in (req.get("source_ids") or []):
                allowed_sources.add(sid)
    unauthorized_sources: list[str] = []
    if allowed_sources:
        if isinstance(dec, Mapping) and not has_native_l03_admission:
            for src_name in (dec.get("presented_sources") or {}).keys():
                if src_name not in allowed_sources:
                    unauthorized_sources.append(str(src_name))
        if not has_native_l03_admission:
            for row in accepted_rows_list:
                if row.get("source") and row.get("source") not in allowed_sources:
                    unauthorized_sources.append(str(row["source"]))
        for rr in released_list:
            if rr.get("source") and rr.get("source") not in allowed_sources:
                unauthorized_sources.append(str(rr["source"]))

    dec_status = str(dec.get("status")) if isinstance(dec, Mapping) and dec.get("status") else None
    dec_support_digests = _extract_support_digests(dec.get("support")) if isinstance(dec, Mapping) else set()
    dec_rev_ok = (not isinstance(dec, Mapping)) or ("case_revision" not in dec) or (int(dec["case_revision"]) == revision)

    unresolved_reqs = [
        r for r in pending_reqs
        if r.get("disposition") not in ("SATISFIED", "CONSUMED", "COMPLETE", "RESOLVED")
        and r.get("status") not in ("SATISFIED", "CONSUMED", "COMPLETE", "RESOLVED")
    ]

    blocking_reasons: list[str] = []
    unconsumed_released: list[str] = []

    if unauthorized_sources:
        blocking_reasons.append("unauthorized_source_provenance")
    if forged_l31:
        blocking_reasons.append("forged_l31_without_invocation")
    if not dec_rev_ok:
        blocking_reasons.append("stale_decision_case_revision")
    if unresolved_joins:
        blocking_reasons.append(f"unresolved_joins:{len(unresolved_joins)}")
    if waiting:
        blocking_reasons.append(f"waiting_obligations:{len(waiting)}")
    if unresolved_reqs:
        blocking_reasons.append(f"pending_requirements:{len(unresolved_reqs)}")

    # CognitiveCoordinator passes case_view with evidence_refs & invocations without decision dict
    is_coord_view = (dec is None) and ("invocations" in case) and ("evidence_refs" in case)

    l31_valid = True
    if dec_status == "SUPPORTED":
        # 1. Require bound goal contract
        if gc is None or not bool(gc.get("goal_bound")):
            blocking_reasons.append("omitted_or_unbound_goal_contract")

        # 2. Fix 3: Mode-specific adversarial qualification
        if mode == "higher_only":
            # Adversarially qualify higher_only: require U13 + U16 invocations, non-empty hypotheses+observed
            if not u13_invs or not u16_invs:
                blocking_reasons.append("higher_only_missing_u13_or_u16_invocation")
            if not inputs.get("hypotheses") or not inputs.get("observed"):
                blocking_reasons.append("higher_only_missing_hypotheses_or_observed")
            rem = dec.get("remaining_candidates") if isinstance(dec, Mapping) else None
            is_meas_sel = (
                (isinstance(dec, Mapping) and dec.get("result_type") == "discriminator_feature")
                or (gc is not None and gc.get("goal_type") == "measurement_selection")
            )
            if is_meas_sel:
                if not (_matching_invs("U11") and _matching_invs("U12") and isinstance(dec, Mapping) and dec.get("answer")):
                    blocking_reasons.append("higher_only_missing_u11_u12_discriminator")
            elif isinstance(rem, list) and len(rem) != 1:
                blocking_reasons.append("higher_only_non_unique_candidate")
            l31_valid = True
        elif mode in ("lower_only", "joined_lower_first", "joined_higher_first", ""):
            # Require genuine native L03 or L31 admission (forged accepted_rows without L03/L31 rejected!)
            if not auth_digests:
                if dec_support_digests or accepted_rows_list:
                    blocking_reasons.append("unauthenticated_caller_evidence_without_native_admission")
                    if dec_support_digests:
                        blocking_reasons.append("fabricated_or_unauthenticated_support_reference")
                else:
                    blocking_reasons.append("omitted_semantic_evidence")
            else:
                if (gc is not None and (gc.get("target_subject") or gc.get("target_predicate") or gc.get("subgoals"))) and not dec_support_digests:
                    blocking_reasons.append("missing_decision_support_digests")
                unauth = sorted(dec_support_digests - auth_digests)
                if unauth:
                    blocking_reasons.append("fabricated_or_unauthenticated_support_reference")

            # Require invocation-bound L31 consumption at current case_revision
            if not l31_outputs:
                l31_valid = False
                blocking_reasons.append("missing_l31_consumption_reference")
            elif not l31_rev_matched:
                l31_valid = False
                if not forged_l31:
                    blocking_reasons.append("stale_l31_consumption_revision")
            elif dec_support_digests and not dec_support_digests.issubset(l31_support_digests):
                l31_valid = False
                blocking_reasons.append("unconsumed_l31_support_reference")
            else:
                # Fix 2: In joined modes, require actual U16 consumption + U16 invocation + CONSUMED join!
                if mode in ("joined_lower_first", "joined_higher_first"):
                    if not (l31_u16_consumed and u16_invs and u16_join_consumed):
                        l31_valid = False
                        blocking_reasons.append("missing_u16_consumption")
                    else:
                        l31_valid = True
                else:
                    l31_valid = True
        else:
            l31_valid = False
            blocking_reasons.append(f"unsupported_mode:{mode}")

        # 3. Released readings MUST be consumed and goal-bound
        def _resolve_rr_digest(rr: Mapping[str, Any]) -> str | None:
            if rr.get("digest"):
                return str(rr["digest"])
            match_keys = [k for k in ("subject", "predicate", "source", "value", "event") if rr.get(k) is not None]
            if match_keys and has_native_l03_admission:
                cands = [r for r in accepted_rows_list if all(r.get(k) == rr.get(k) for k in match_keys) and r.get("digest")]
                if len(cands) == 1:
                    return str(cands[0]["digest"])
            return str(rr["observation_id"]) if rr.get("observation_id") else None

        for rr in released_list:
            rdig = _resolve_rr_digest(rr)
            if not rdig or rdig not in dec_support_digests or (l31_support_digests and rdig not in l31_support_digests):
                unconsumed_released.append(str(rdig or "<missing_digest>"))
            if gc is not None:
                if gc.get("target_subject") and rr.get("subject") and rr.get("subject") != gc.get("target_subject"):
                    blocking_reasons.append("released_reading_subject_mismatch")
                if gc.get("target_predicate") and rr.get("predicate") and rr.get("predicate") != gc.get("target_predicate"):
                    blocking_reasons.append("released_reading_predicate_mismatch")
        if unconsumed_released:
            blocking_reasons.append("released_reading_unconsumed")
    elif dec_status in ("CONFLICT", "ABSTAIN"):
        if l31_outputs and not l31_rev_matched:
            l31_valid = False
            if not forged_l31:
                blocking_reasons.append("stale_l31_consumption_revision")
        if dec_status == "ABSTAIN" and released_list:
            for rr in released_list:
                rdig = rr.get("digest") or rr.get("observation_id")
                unconsumed_released.append(str(rdig or "<missing_digest>"))
                if gc is not None:
                    if gc.get("target_subject") and rr.get("subject") and rr.get("subject") != gc.get("target_subject"):
                        blocking_reasons.append("released_reading_subject_mismatch")
                    if gc.get("target_predicate") and rr.get("predicate") and rr.get("predicate") != gc.get("target_predicate"):
                        blocking_reasons.append("released_reading_predicate_mismatch")
            blocking_reasons.append("released_reading_unconsumed")
    elif dec_status in ("HOLD", "UNRESOLVED"):
        blocking_reasons.append(f"non_terminal_decision:{dec_status}")
    else:
        pending_native_reqs_chk = [r for r in all_case_reqs if r.get("disposition") == "PENDING"]
        if not is_coord_view and not waiting and not pending_native_reqs_chk:
            blocking_reasons.append("omitted_semantic_inputs")

    # Fix 4 & 5: Derive native continuation availability from routes, pending obligations, and resumption budget
    resumptions_used = int(case.get("resumptions", case.get("resumptions_used", 0)))
    max_resumptions = int(case.get("max_resumptions", 8))
    no_progress_streak = int(case.get("no_progress_streak", 0))
    pending_native_reqs = [r for r in all_case_reqs if r.get("disposition") == "PENDING"]
    budget_remaining = (resumptions_used < max_resumptions) and (no_progress_streak < max_resumptions)
    has_native_continuation_route = bool(pending_native_reqs or waiting)
    native_continuation_reachable = bool(budget_remaining and has_native_continuation_route)

    non_recoverable_reasons = {
        "forged_l31_without_invocation",
        "unauthenticated_caller_evidence_without_native_admission",
        "fabricated_or_unauthenticated_support_reference",
        "stale_decision_case_revision",
        "stale_l31_consumption_revision",
        "omitted_semantic_inputs",
        "omitted_or_unbound_goal_contract",
        "unauthorized_source_provenance",
        "missing_u16_consumption",
        "higher_only_missing_u13_or_u16_invocation",
        "higher_only_missing_hypotheses_or_observed",
        "higher_only_non_unique_candidate",
    }
    has_non_recoverable = any(r in non_recoverable_reasons for r in blocking_reasons)

    closing_qualified = len(blocking_reasons) == 0
    factual_qualified = closing_qualified and (dec_status == "SUPPORTED")
    if dec_status == "CONFLICT":
        lifecycle = "COMPLETED" if closing_qualified else "UNRESOLVED"
        eff_decision = "CONFLICT"
    elif factual_qualified:
        lifecycle = "COMPLETED"
        eff_decision = "SUPPORTED"
    elif dec_status == "ABSTAIN" and closing_qualified:
        lifecycle = "COMPLETED"
        eff_decision = "ABSTAIN"
    elif not closing_qualified and native_continuation_reachable and not has_non_recoverable:
        lifecycle = "HOLD"
        eff_decision = dec_status or "ABSTAIN"
    else:
        lifecycle = "UNRESOLVED"
        eff_decision = dec_status or "ABSTAIN"

    return {
        "contract_mode": "native_runtime_semantic_closing_gate",
        "evaluated_by": "L42_closing_state_production",
        "case_id": case_id,
        "case_revision": revision,
        "mode": mode,
        "lifecycle": lifecycle,
        "decision": eff_decision,
        "answers": {},
        "closing_qualified": closing_qualified,
        "factual_completion_qualified": factual_qualified,
        "blocking_reasons": blocking_reasons,
        "clause_results": [],
        "iou_dispositions": [],
        "l31_consumption_valid": l31_valid,
        "l31_invocation_verified": bool(l31_rev_matched),
        "u16_consumption_verified": bool(l31_u16_consumed and u16_invs and u16_join_consumed),
        "l03_admission_verified": has_native_l03_admission,
        "l31_consumption_ref": {
            "case_id": case_id,
            "case_revision": revision,
            "l31_output_refs": [o.get("output_ref") for o in l31_rev_matched],
            "evidence_digests": sorted(l31_support_digests),
            "u16_consumed": bool(l31_u16_consumed and u16_invs and u16_join_consumed),
        } if l31_rev_matched else None,
        "authenticated_evidence_digests": sorted(auth_digests),
        "consumed_evidence_digests": sorted(dec_support_digests & auth_digests),
        "unconsumed_released_readings": unconsumed_released,
        "unauthorized_sources": sorted(set(unauthorized_sources)),
        "continuation_reachable": native_continuation_reachable,
        "resumptions_used": resumptions_used,
        "max_resumptions": max_resumptions,
        "transport_released_only": bool(unconsumed_released) or bool(case.get("transport_released", False) and not factual_qualified),
    }
def L42_closing_state_production(
    case: Mapping[str, Any],
    joins: list[Mapping[str, Any]] | None = None,
    requirements: list[Mapping[str, Any]] | None = None,
    assessments: list[Mapping[str, Any]] | None = None,
    *,
    evidence: list[Mapping[str, Any]] | None = None,
    goal_clauses: list[Mapping[str, Any]] | None = None,
    ious: list[Mapping[str, Any]] | None = None,
    l31_consumption_ref: Mapping[str, Any] | None = None,
    released_readings: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """L42 — Native closing-state production with MANDATORY revision-bound semantic closing assessment."""
    j_list = list(joins if joins is not None else (case.get("joins") or []))
    r_list = list(requirements if requirements is not None else (case.get("pending_requirements") or []))
    unresolved_joins = [
        j for j in j_list
        if j.get("status") not in ("CONSUMED", "COMPLETE", "SATISFIED")
    ]
    is_structured = (
        any(
            k in case
            for k in (
                "goal_clauses",
                "ious",
                "evidence",
                "l31_consumption_ref",
                "semantic_closing_gate",
                "continuation_reachable",
            )
        )
        or any(x is not None for x in (evidence, goal_clauses, ious, l31_consumption_ref))
    )
    if is_structured:
        semantic_assessment = _evaluate_l42_structured_contract(
            case,
            unresolved_joins,
            evidence=evidence,
            goal_clauses=goal_clauses,
            ious=ious,
            l31_consumption_ref=l31_consumption_ref,
            released_readings=released_readings,
        )
    else:
        semantic_assessment = _evaluate_l42_native_runtime_contract(
            case,
            unresolved_joins,
            r_list,
            released_readings=released_readings,
        )

    payload: dict[str, Any] = {
        "schema_version": "sab-l42/1.0",
        "slot_id": "L42",
        "case_id": case.get("case_id"),
        "case_revision": int(case.get("revision", 0)),
        "timestamp": _now(),
        "lifecycle": semantic_assessment["lifecycle"] if is_structured else (case.get("status") or case.get("lifecycle")),
        "joins": j_list,
        "pending_requirements": r_list,
        "assessments": list(assessments or []),
        "unresolved_joins": unresolved_joins,
        "semantic_closing_assessment": semantic_assessment,
        "semantic_closing_state": semantic_assessment,
        "authority": 0,
    }
    return _seal(payload)


# ---------------------------------------------------------------------------
# Higher 49 — Metacognitive audits (independently verify corresponding Lower)
# ---------------------------------------------------------------------------

def U36_execution_completeness_audit(
    l36_observation: Mapping[str, Any],
    mandatory_dependencies: list[str] | None = None,
    *,
    expected_case_id: str | None = None,
    expected_case_revision: int | None = None,
    authorized: bool = True,
    suit_attestation: Mapping[str, Any] | None = None,
    attestation_verifier: Any = None,
) -> dict[str, Any]:
    if attestation_verifier is not None:
        if not suit_attestation or not attestation_verifier(suit_attestation):
            raise PermissionError("SUIT_ATTESTATION_INVALID_OR_MISSING")
    """U36 — Execution-completeness audit. Independently verifies & consumes L36."""
    verified_digest = verify_producer_observation(
        l36_observation,
        expected_slot="L36",
        expected_schema="sab-l36/1.0",
        expected_case_id=expected_case_id,
        expected_case_revision=expected_case_revision,
        authorized=authorized,
    )
    mandatory = set(mandatory_dependencies or [])
    executed = set(l36_observation.get("slot_ids_executed") or [])
    missing = sorted(mandatory - executed)
    failed = list(l36_observation.get("slot_ids_failed") or [])
    return _seal({
        "schema_version": "sab-u36/1.0",
        "slot_id": "U36",
        "consumes": "L36",
        "producer_digest": verified_digest,
        "producer_digest_verified": True,
        "case_id": l36_observation["case_id"],
        "case_revision": l36_observation["case_revision"],
        "timestamp": _now(),
        "missing_mandatory": missing,
        "failed_slots": failed,
        "complete": len(missing) == 0 and len(failed) == 0,
        "authority": 0,
    })


def U37_information_sufficiency_review(
    l37_observation: Mapping[str, Any],
    investigation_objective: str | None = None,
    *,
    expected_case_id: str | None = None,
    expected_case_revision: int | None = None,
    authorized: bool = True,
) -> dict[str, Any]:
    """U37 — PROVISIONAL (NOT BOUND in SAB_BOUND_OPERATIONS).

    Preserves historical U37 relationship-engine control. Use
    route_l37_to_investigation() (U11/U12) in live production until U37
    reconciliation is finalized.
    """
    verified_digest = verify_producer_observation(
        l37_observation,
        expected_slot="L37",
        expected_schema="sab-l37/1.0",
        expected_case_id=expected_case_id,
        expected_case_revision=expected_case_revision,
        authorized=authorized,
    )
    missing_count = int(l37_observation.get("missing_count", 0))
    return _seal({
        "schema_version": "sab-u37/1.0",
        "slot_id": "U37",
        "consumes": "L37",
        "producer_digest": verified_digest,
        "producer_digest_verified": True,
        "case_id": l37_observation["case_id"],
        "case_revision": l37_observation["case_revision"],
        "timestamp": _now(),
        "objective": investigation_objective,
        "additional_information_required": missing_count > 0,
        "missing_count": missing_count,
        "historical_reconciliation_status": "PROVISIONAL_UNBOUND",
        "authority": 0,
    })


def route_l37_to_investigation(
    l37_observation: Mapping[str, Any],
    investigation_engine: Any,
    case: dict[str, Any],
    *,
    consumer_slot: str = "U11",
    authorized: bool = True,
) -> list[dict[str, Any]]:
    """Route verified L37 missing-input findings through authorized U11/U12 requests."""
    verify_producer_observation(
        l37_observation,
        expected_slot="L37",
        expected_schema="sab-l37/1.0",
        expected_case_id=case.get("case_id"),
        expected_case_revision=int(case.get("revision", 0)),
        authorized=authorized,
    )
    created: list[dict[str, Any]] = []
    for item in l37_observation.get("missing") or []:
        feat = str(item.get("feature") or item.get("id") or item.get("required_feature"))
        req = investigation_engine.request_information(
            case,
            consumer_slot=consumer_slot,
            required_feature=feat,
            source_ids=list(item.get("source_ids") or []),
            release_condition=str(item.get("reason") or f"L37 missing input: {feat}"),
            hold=True,
        )
        created.append(req)
    return created


def U38_provenance_continuity_audit(
    l38_observation: Mapping[str, Any],
    producer_consumer_refs: list[Mapping[str, Any]] | None = None,
    *,
    expected_case_id: str | None = None,
    expected_case_revision: int | None = None,
    authorized: bool = True,
) -> dict[str, Any]:
    """U38 — Provenance-continuity audit. Independently verifies & consumes L38."""
    verified_digest = verify_producer_observation(
        l38_observation,
        expected_slot="L38",
        expected_schema="sab-l38/1.0",
        expected_case_id=expected_case_id,
        expected_case_revision=expected_case_revision,
        authorized=authorized,
    )
    broken = int(l38_observation.get("broken_count", 0))
    missing_d = int(l38_observation.get("missing_digest_count", 0))
    return _seal({
        "schema_version": "sab-u38/1.0",
        "slot_id": "U38",
        "consumes": "L38",
        "producer_digest": verified_digest,
        "producer_digest_verified": True,
        "case_id": l38_observation["case_id"],
        "case_revision": l38_observation["case_revision"],
        "timestamp": _now(),
        "continuity_intact": broken == 0 and missing_d == 0,
        "broken_count": broken,
        "missing_digest_count": missing_d,
        "authority": 0,
    })


def U39_competing_explanation_review(
    l39_observation: Mapping[str, Any],
    hypothesis_assessments: list[Mapping[str, Any]] | None = None,
    *,
    expected_case_id: str | None = None,
    expected_case_revision: int | None = None,
    authorized: bool = True,
) -> dict[str, Any]:
    """U39 — Competing-explanation review. Independently verifies & consumes L39."""
    verified_digest = verify_producer_observation(
        l39_observation,
        expected_slot="L39",
        expected_schema="sab-l39/1.0",
        expected_case_id=expected_case_id,
        expected_case_revision=expected_case_revision,
        authorized=authorized,
    )
    unresolved = int(l39_observation.get("unresolved_count", 0))
    return _seal({
        "schema_version": "sab-u39/1.0",
        "slot_id": "U39",
        "consumes": "L39",
        "producer_digest": verified_digest,
        "producer_digest_verified": True,
        "case_id": l39_observation["case_id"],
        "case_revision": l39_observation["case_revision"],
        "timestamp": _now(),
        "unresolved_contradictions": unresolved,
        "classification": "CONTRADICTION" if unresolved > 0 else "NO_UNRESOLVED",
        "authority": 0,
    })


def U40_memory_contribution_audit(
    l40_observation: Mapping[str, Any],
    consumption_records: list[Mapping[str, Any]] | None = None,
    *,
    expected_case_id: str | None = None,
    expected_case_revision: int | None = None,
    authorized: bool = True,
) -> dict[str, Any]:
    """U40 — Memory-contribution audit. Independently verifies & consumes L40."""
    verified_digest = verify_producer_observation(
        l40_observation,
        expected_slot="L40",
        expected_schema="sab-l40/1.0",
        expected_case_id=expected_case_id,
        expected_case_revision=expected_case_revision,
        authorized=authorized,
    )
    qualified = int(l40_observation.get("qualified_count", 0))
    consumed = list(consumption_records or [])
    return _seal({
        "schema_version": "sab-u40/1.0",
        "slot_id": "U40",
        "consumes": "L40",
        "producer_digest": verified_digest,
        "producer_digest_verified": True,
        "case_id": l40_observation["case_id"],
        "case_revision": l40_observation["case_revision"],
        "timestamp": _now(),
        "qualified_memory_refs": qualified,
        "downstream_consumptions": len(consumed),
        "demonstrated_contribution": len(consumed) > 0 and qualified > 0,
        "authority": 0,
    })


def U41_investigation_progress_evaluation(
    l41_observation: Mapping[str, Any],
    investigation_objective: str | None = None,
    *,
    expected_case_id: str | None = None,
    expected_case_revision: int | None = None,
    authorized: bool = True,
) -> dict[str, Any]:
    """U41 — Investigation-progress evaluation. Independently verifies & consumes L41."""
    verified_digest = verify_producer_observation(
        l41_observation,
        expected_slot="L41",
        expected_schema="sab-l41/1.0",
        expected_case_id=expected_case_id,
        expected_case_revision=expected_case_revision,
        authorized=authorized,
    )
    stagnant = bool(l41_observation.get("stagnant"))
    recommendation = str(l41_observation.get("recommendation", "CONTINUE"))
    return _seal({
        "schema_version": "sab-u41/1.0",
        "slot_id": "U41",
        "consumes": "L41",
        "producer_digest": verified_digest,
        "producer_digest_verified": True,
        "case_id": l41_observation["case_id"],
        "case_revision": l41_observation["case_revision"],
        "timestamp": _now(),
        "objective": investigation_objective,
        "stagnant": stagnant,
        "action": recommendation if stagnant else "CONTINUE",
        "authority": 0,
    })


def U42_final_outcome_qualification(
    l42_observation: Mapping[str, Any],
    mandatory_reviews: list[Mapping[str, Any]] | None = None,
    *,
    expected_case_id: str | None = None,
    expected_case_revision: int | None = None,
    authorized: bool = True,
    suit_attestation: Mapping[str, Any] | None = None,
    attestation_verifier: Any = None,
    original_goal_text: str | None = None,
    goal_contract: Mapping[str, Any] | None = None,
    decision: Mapping[str, Any] | None = None,
    released_readings: list[Mapping[str, Any]] | None = None,
    semantic_resume_audit: Mapping[str, Any] | None = None,
    require_semantic_resume_audit: bool = False,
) -> dict[str, Any]:
    if attestation_verifier is not None:
        if not suit_attestation or not attestation_verifier(
            suit_attestation,
            case_id=str(expected_case_id or l42_observation.get("case_id", "")),
            case_revision=int(expected_case_revision if expected_case_revision is not None else l42_observation.get("case_revision", 0)),
        ):
            raise SABValidationError("invalid or missing cryptographic Suit attestation", "SUIT_ATTESTATION_FAILED")
    """U42 — Final-outcome qualification. Independently verifies & consumes L42."""
    verified_digest = verify_producer_observation(
        l42_observation,
        expected_slot="L42",
        expected_schema="sab-l42/1.0",
        expected_case_id=expected_case_id,
        expected_case_revision=expected_case_revision,
        authorized=authorized,
    )
    unresolved_joins = l42_observation.get("unresolved_joins") or []
    reviews = list(mandatory_reviews or [])
    blocking = [
        r for r in reviews
        if (
            r.get("complete") is False
            or r.get("continuity_intact") is False
            or r.get("goal_aligned") is False
            or r.get("qualified") is False
        )
    ]
    semantic_checks: dict[str, bool] = {}
    for r in reviews:
        if isinstance(r.get("semantic_checks"), dict):
            semantic_checks.update(r["semantic_checks"])

    sem_state = l42_observation.get("semantic_closing_assessment") or l42_observation.get("semantic_closing_state")
    eff_goal_contract = goal_contract
    eff_decision = decision

    closing_gate_checks: dict[str, bool] = {}

    # MANDATORY: L42 MUST have produced a sealed semantic_closing_assessment.
    # Omitting it FAILS CLOSED (zero silent default-to-success).
    if not isinstance(sem_state, Mapping):
        closing_gate_checks["l42_semantic_assessment_present"] = False
        indep_cov = verify_original_goal_coverage(original_goal_text, eff_goal_contract, eff_decision)
        failed_semantic = sorted(
            {k for k, v in semantic_checks.items() if v is False}
            | {k for k, v in closing_gate_checks.items() if v is False}
        )
        if not indep_cov["coverage_complete"]:
            failed_semantic.append("independent_original_goal_coverage")
        return _seal({
            "schema_version": "sab-u42/1.0",
            "slot_id": "U42",
            "consumes": "L42",
            "producer_digest": verified_digest,
            "producer_digest_verified": True,
            "case_id": l42_observation["case_id"],
            "case_revision": l42_observation["case_revision"],
            "timestamp": _now(),
            "unresolved_join_count": len(unresolved_joins),
            "blocking_reviews": len(blocking),
            "semantic_checks": semantic_checks,
            "closing_gate_checks": closing_gate_checks,
            "independent_original_goal_coverage": indep_cov,
            "failed_semantic_checks": failed_semantic,
            "evaluated_by": "U42_final_outcome_qualification",
            "lifecycle": "UNRESOLVED",
            "decision": "ABSTAIN",
            "answers": {},
            "blocking_reasons": ["missing_l42_semantic_closing_assessment"],
            "qualified_for_completion": False,
            "factual_completion_qualified": False,
            "authority": 0,
        })

    contract_mode = str(sem_state.get("contract_mode") or "structured_semantic_closing_gate")
    blocking_reasons = list(sem_state.get("blocking_reasons") or [])
    l31_ref = sem_state.get("l31_consumption_ref")
    consumed_set = set(sem_state.get("consumed_evidence_digests") or [])
    auth_set = set(sem_state.get("authenticated_evidence_digests") or [])

    # Independent revision binding check
    rev_matched = (
        sem_state.get("case_id") == l42_observation["case_id"]
        and int(sem_state.get("case_revision", -1)) == int(l42_observation["case_revision"])
        and (expected_case_revision is None or int(sem_state.get("case_revision", -1)) == int(expected_case_revision))
    )
    closing_gate_checks["l42_semantic_assessment_present"] = True
    closing_gate_checks["case_revision_bound"] = rev_matched

    if contract_mode == "structured_semantic_closing_gate":
        clause_results = list(sem_state.get("clause_results") or [])
        iou_dispositions = list(sem_state.get("iou_dispositions") or [])
        non_empty_ok = "empty_goal_or_obligations" not in blocking_reasons and (
            len(clause_results) > 0 or len(iou_dispositions) > 0
        )
        mandatory_clauses = [c for c in clause_results if c.get("mandatory", True)]
        all_mandatory_supported = all(
            c.get("status") == "SUPPORTED" and bool(c.get("evidence_digest")) and c.get("evidence_digest") in auth_set
            for c in mandatory_clauses
        )
        no_conflict = not any(c.get("status") == "CONFLICT" for c in clause_results) and sem_state.get("decision") != "CONFLICT"
        all_ious_satisfied = all(
            d.get("derived_factually_satisfied") is True
            and bool(d.get("verified_evidence_digest"))
            and d.get("verified_evidence_digest") in auth_set
            for d in iou_dispositions
        )
        l31_indep_valid = False
        if isinstance(l31_ref, Mapping):
            raw_digs = l31_ref.get("evidence_digests")
            if raw_digs is not None:
                ref_digs = {str(d) for d in raw_digs if d}
            elif l31_ref.get("evidence_digest"):
                ref_digs = {str(l31_ref["evidence_digest"])}
            else:
                ref_digs = set()
            l31_indep_valid = (
                l31_ref.get("case_id") == l42_observation["case_id"]
                and int(l31_ref.get("case_revision", -1)) == int(l42_observation["case_revision"])
                and bool(ref_digs)
                and bool(consumed_set)
                and ref_digs == consumed_set
                and bool(sem_state.get("l31_consumption_valid"))
            )
        u42_unconsumed_rr = []
        for rr in (released_readings or []):
            rdig = rr.get("digest") or rr.get("observation_id")
            if not rdig or str(rdig) not in consumed_set:
                u42_unconsumed_rr.append(str(rdig or "<missing_digest>"))
        no_unconsumed_released = (not sem_state.get("unconsumed_released_readings")) and (not u42_unconsumed_rr)
        transport_not_substituted = (not bool(sem_state.get("transport_released_only", False))) and no_unconsumed_released

        closing_gate_checks.update({
            "non_empty_goal_and_obligations": non_empty_ok,
            "all_mandatory_clauses_supported": all_mandatory_supported,
            "no_same_event_conflict": no_conflict,
            "all_ious_factually_satisfied_by_evidence": all_ious_satisfied,
            "l31_consumption_bound_and_revision_matched": l31_indep_valid,
            "transport_delivery_not_substituted_for_evidence": transport_not_substituted,
            "l42_semantic_closing_qualified": bool(sem_state.get("closing_qualified")),
        })

        if eff_goal_contract is None and clause_results:
            eff_goal_contract = {
                "subgoals": [
                    {
                        "target_subject": c.get("entity"),
                        "target_predicate": c.get("predicate"),
                        "target_timestamp": c.get("event_time"),
                    }
                    for c in clause_results
                ]
            }
        if eff_decision is None:
            eff_decision = {
                "status": sem_state.get("decision"),
                "answers": sem_state.get("answers") or {},
            }
    else:
        # Native runtime contract audit (Investigation / CognitiveCoordinator)
        dec_status = str(eff_decision.get("status")) if isinstance(eff_decision, Mapping) and eff_decision.get("status") else sem_state.get("decision")
        dec_support = _extract_support_digests(eff_decision.get("support")) if isinstance(eff_decision, Mapping) else set()
        u42_support_auth_ok = True
        if dec_status == "SUPPORTED" and dec_support and auth_set and not dec_support.issubset(auth_set):
            u42_support_auth_ok = False
        if dec_status == "SUPPORTED" and dec_support and not auth_set and not bool(sem_state.get("factual_completion_qualified")):
            u42_support_auth_ok = False
        u42_rr_ok = not bool(sem_state.get("unconsumed_released_readings"))
        if released_readings and dec_status == "SUPPORTED":
            l31_digs = set((l31_ref or {}).get("evidence_digests") or []) if isinstance(l31_ref, Mapping) else set()
            for rr in released_readings:
                rdig = rr.get("digest")
                if rdig:
                    if str(rdig) not in dec_support or (l31_digs and str(rdig) not in l31_digs):
                        u42_rr_ok = False
                        break
                elif not consumed_set or (l31_digs and not consumed_set.issubset(l31_digs)):
                    u42_rr_ok = False
                    break
        resume_audit_ok = True
        if require_semantic_resume_audit and not isinstance(semantic_resume_audit, Mapping):
            resume_audit_ok = False
        elif isinstance(semantic_resume_audit, Mapping):
            row = semantic_resume_audit.get("row")
            if not isinstance(row, Mapping):
                resume_audit_ok = False
            else:
                gc_map = eff_goal_contract if isinstance(eff_goal_contract, Mapping) else {}
                sdig = semantic_resume_audit.get("support_digest")
                resume_audit_ok = (
                    (not gc_map.get("target_subject") or gc_map.get("target_subject") == row.get("subject"))
                    and (not gc_map.get("target_predicate") or gc_map.get("target_predicate") == row.get("predicate"))
                    and bool(semantic_resume_audit.get("l31_support"))
                    and bool(sdig and sdig in dec_support and (not auth_set or sdig in auth_set))
                    and (dec_status != "SUPPORTED" or semantic_resume_audit.get("candidate_count") == 1)
                )

        closing_gate_checks.update({
            "l42_semantic_closing_qualified": bool(sem_state.get("closing_qualified")),
            "authenticated_support_verified": u42_support_auth_ok,
            "released_readings_consumed": u42_rr_ok and (not sem_state.get("unconsumed_released_readings")),
            "l31_consumption_bound_and_revision_matched": bool(sem_state.get("l31_consumption_valid")),
            "semantic_resume_audit_verified": resume_audit_ok,
        })

    indep_cov = verify_original_goal_coverage(original_goal_text, eff_goal_contract, eff_decision)
    failed_semantic = sorted(
        {k for k, v in semantic_checks.items() if v is False}
        | {k for k, v in closing_gate_checks.items() if v is False}
    )
    if not indep_cov["coverage_complete"]:
        failed_semantic.append("independent_original_goal_coverage")

    qualified = (
        len(unresolved_joins) == 0
        and len(blocking) == 0
        and len(failed_semantic) == 0
        and bool(indep_cov["coverage_complete"])
    )

    if qualified and sem_state.get("decision") == "SUPPORTED":
        final_lifecycle = "COMPLETED"
        final_decision = "SUPPORTED"
        final_answers = dict(sem_state.get("answers") or {})
    elif sem_state.get("decision") == "CONFLICT":
        final_lifecycle = "COMPLETED" if (contract_mode == "structured_semantic_closing_gate" or qualified) else "UNRESOLVED"
        final_decision = "CONFLICT"
        final_answers = {}
    elif qualified and sem_state.get("decision") == "ABSTAIN":
        final_lifecycle = "COMPLETED"
        final_decision = "ABSTAIN"
        final_answers = {}
    elif "empty_goal_or_obligations" in blocking_reasons or "omitted_semantic_inputs" in blocking_reasons:
        final_lifecycle = "UNRESOLVED"
        final_decision = "ABSTAIN"
        final_answers = {}
    else:
        can_continue = bool(sem_state.get("continuation_reachable", True)) and (
            int(sem_state.get("resumptions_used", 0)) < int(sem_state.get("max_resumptions", 8))
        )
        final_lifecycle = "HOLD" if (sem_state.get("lifecycle") == "HOLD" or (contract_mode == "structured_semantic_closing_gate" and can_continue)) else "UNRESOLVED"
        final_decision = "ABSTAIN"
        final_answers = {}

    return _seal({
        "schema_version": "sab-u42/1.0",
        "slot_id": "U42",
        "consumes": "L42",
        "producer_digest": verified_digest,
        "producer_digest_verified": True,
        "case_id": l42_observation["case_id"],
        "case_revision": l42_observation["case_revision"],
        "timestamp": _now(),
        "unresolved_join_count": len(unresolved_joins),
        "blocking_reviews": len(blocking),
        "semantic_checks": semantic_checks,
        "closing_gate_checks": closing_gate_checks,
        "independent_original_goal_coverage": indep_cov,
        "failed_semantic_checks": failed_semantic,
        "evaluated_by": "U42_final_outcome_qualification",
        "contract_mode": contract_mode,
        "lifecycle": final_lifecycle,
        "decision": final_decision,
        "answers": final_answers,
        "blocking_reasons": blocking_reasons + (
            ["u42_blocking_reviews"] if blocking else []
        ) + (
            ["u42_independent_goal_coverage_incomplete"] if not indep_cov["coverage_complete"] else []
        ) + (
            ["u42_semantic_checks_failed"] if failed_semantic and not blocking_reasons else []
        ),
        "clause_results": list(sem_state.get("clause_results") or []),
        "iou_dispositions": list(sem_state.get("iou_dispositions") or []),
        "l31_consumption_valid": bool(closing_gate_checks.get("l31_consumption_bound_and_revision_matched")),
        "consumed_evidence_digests": list(sem_state.get("consumed_evidence_digests") or []),
        "qualified_for_completion": qualified,
        "factual_completion_qualified": bool(qualified and final_decision == "SUPPORTED"),
        "authority": 0,
    })


# All 14 SAB functions (including provisional U37 helper)
SAB_ALL_FUNCTIONS: dict[str, Any] = {
    "L36": L36_execution_state_observation,
    "L37": L37_missing_input_detection,
    "L38": L38_evidence_reference_examination,
    "L39": L39_unresolved_contradiction_detection,
    "L40": L40_memory_reference_examination,
    "L41": L41_processing_stagnation_detection,
    "L42": L42_closing_state_production,
    "U36": U36_execution_completeness_audit,
    "U37": U37_information_sufficiency_review,
    "U38": U38_provenance_continuity_audit,
    "U39": U39_competing_explanation_review,
    "U40": U40_memory_contribution_audit,
    "U41": U41_investigation_progress_evaluation,
    "U42": U42_final_outcome_qualification,
}

# 13 active SAB bindings — U37 is deliberately omitted to preserve historical compatibility
SAB_BOUND_OPERATIONS: dict[str, Any] = {
    sid: fn for sid, fn in SAB_ALL_FUNCTIONS.items() if sid != "U37"
}

U37_RECONCILIATION_LEDGER: dict[str, Any] = {
    "slot_id": "U37",
    "proposed_responsibility": "Information-sufficiency review (SAB metacognition)",
    "historical_responsibility": "Relationship-transfer control (CORE_HIGHER_SPECIALIZED / RelationshipEngine.retrieve_and_apply)",
    "status": "PROVISIONAL_UNBOUND",
    "safe_to_overwrite": False,
    "active_mitigation": "L37 missing-input findings route through authorized U11/U12 information requirements via route_l37_to_investigation()",
    "bound_sab_slots": sorted(SAB_BOUND_OPERATIONS.keys()),
    "authority": 0,
}


# ---------------------------------------------------------------------------
# Gemini's Build 44.9 (Sections 4C & 12) — Independent Original-Goal Coverage
# Verification & Cryptographic Suit Attestation Check
# ---------------------------------------------------------------------------
def verify_original_goal_coverage(
    original_goal_text: str | None,
    goal_contract: Mapping[str, Any] | None,
    decision: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Independently verify that every entity, explicit timestamp, scope, and
    negated requirement in the original goal_text is represented in goal_contract
    and decision. Prevents self-certification of truncated L01 contracts."""
    import re
    if not original_goal_text or not isinstance(original_goal_text, str):
        return {"coverage_complete": True, "omitted_entities": [], "omitted_timestamps": [], "omitted_scopes": [], "omitted_negations": False}
    is_supported = isinstance(decision, Mapping) and decision.get("status") == "SUPPORTED"
    if not is_supported:
        return {"coverage_complete": True, "omitted_entities": [], "omitted_timestamps": [], "omitted_scopes": [], "omitted_negations": False}

    gl = original_goal_text.casefold()
    gc = goal_contract if isinstance(goal_contract, Mapping) else {}
    subgoals = list(gc.get("subgoals") or [])

    # 1. Extract all explicit entity identifiers (snake_case tokens like valve_onyx, circuit_tin)
    orig_entities = set(re.findall(r"\b[a-z][a-z0-9]*_[a-z0-9_]+\b", gl))
    covered_entities = set()
    if gc.get("target_subject"):
        covered_entities.add(str(gc["target_subject"]).casefold())
    for sg in subgoals:
        if sg.get("target_subject"):
            covered_entities.add(str(sg["target_subject"]).casefold())
    omitted_entities = sorted(orig_entities - covered_entities)

    # 2. Extract explicit ISO-8601 timestamps
    orig_ts = set(re.findall(r"\d{4}-\d{2}-\d{2}t\d{2}:\d{2}:\d{2}(?:z|[+-]\d{2}:\d{2})", gl))
    covered_ts = set()
    if gc.get("target_timestamp"):
        covered_ts.add(str(gc["target_timestamp"]).casefold())
    for sg in subgoals:
        if sg.get("target_timestamp"):
            covered_ts.add(str(sg["target_timestamp"]).casefold())
    omitted_ts = sorted(orig_ts - covered_ts)

    # 3. Scope check
    omitted_scopes = []
    if re.search(r"\bphysical\s+(?:state|temperature|pressure|voltage|current|position|condition)\b", gl):
        if gc.get("target_scope") != "physical" and not any(sg.get("target_scope") == "physical" for sg in subgoals):
            omitted_scopes.append("physical")

    # 4. Explicit negated requirement check ("does not contain X" / "not contain X")
    omitted_neg = False
    if re.search(r"\b(?:does\s+not\s+contain|not\s+contain|without\s+containing)\b", gl):
        if not any(sg.get("expect_negated") for sg in subgoals) and not gc.get("expect_negated"):
            omitted_neg = True

    # 5. Uncovered residual elements reported by L01
    uncovered_res = list(gc.get("uncovered_goal_elements") or [])

    complete = (not omitted_entities) and (not omitted_ts) and (not omitted_scopes) and (not omitted_neg) and (not uncovered_res)
    return {
        "coverage_complete": complete,
        "omitted_entities": omitted_entities,
        "omitted_timestamps": omitted_ts,
        "omitted_scopes": omitted_scopes,
        "omitted_negations": omitted_neg,
        "uncovered_goal_elements": uncovered_res,
    }

