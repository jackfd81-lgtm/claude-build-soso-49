"""Grokbot Build 44.3 — Stage B Versioned Advisory Case Schema & Adapter.

Bounded advisory layer implementing Part I Stage B and Part II Conservation Laws:
- Authority is strictly ZERO and non-transitive; cannot mutate L31 or mint U16 signals.
- Preserves event_id, event_time (nullable), and arrival_time separately.
- Preserves availability, detection, and knowledge axes independently.
- Crash-safe disk-backed persistence via atomic temp-file + fsync + os.replace,
  with in-memory rollback on persistence failure.
- Mirrors keyed by (case_id, case_revision, object_id) with full LineRef
  target_object_id and target_digest verification.
- Observation-bound native L31->U16 consumption validation (optionally via a
  trusted read-only native_case_reader).
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

SUPPORTED_SCHEMA_VERSIONS = {"44.3.v1"}
SUPPORTED_REGISTRY_VERSIONS = {"gtml.v0.2", "tokcoin.44.3.v1"}

VALID_OBJECT_KINDS = {"OBSERVATION", "CHECK", "IOU", "LINE", "CASE_RECORD"}
VALID_AVAILABILITY = {"PRESENT", "UNKNOWN", "MISSING", "NOT_PERFORMED", "WITHHELD"}
VALID_DETECTION = {"DETECTED", "NOT_DETECTED", "UNKNOWN", "NOT_PERFORMED", "WITHHELD"}
VALID_KNOWLEDGE = {"KNOWN", "UNKNOWN", "CONFLICTING", "UNRESOLVED"}
VALID_MODALITY = {"OBSERVED", "PREDICTED", "DERIVED", "COPIED", "UNKNOWN"}
VALID_DISPOSITION = {"OPEN", "ABSTAIN", "CONFLICT", "RESOLVED", "UNRESOLVED", "BLOCKED"}


class AdvisoryValidationError(ValueError):
    """Raised when pre-persistence or post-recovery validation fails."""


def canonical_digest(payload: Dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def extract_native_u16_consumption(
    native_case: Dict[str, Any],
    *,
    expected_observation_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Extract actual LOWER_TO_HIGHER join + U16 invocation + accepted observation ID."""
    case_id = native_case.get("case_id")
    case_rev = native_case.get("revision")
    joins = [
        j for j in native_case.get("joins", [])
        if j.get("direction") == "LOWER_TO_HIGHER"
        and j.get("producer", {}).get("slot_id") == "L31"
        and j.get("consumer", {}).get("slot_id") == "U16"
    ]
    u16_events = [
        e for e in native_case.get("events", [])
        if e.get("slot_id") == "U16"
    ]
    if not joins or not u16_events:
        return None
    join = joins[-1]
    u16 = u16_events[-1]

    # Bind to the consumed/accepted observation ID recorded on the native case
    consumed_obs = [
        o.get("observation_id") or o.get("obs_id")
        for o in native_case.get("observations", [])
        if o.get("consumed") is True
    ]
    applied_obs = native_case.get("applied_observation_ids", [])
    accepted_pool = consumed_obs or applied_obs
    accepted_obs_id: Optional[str] = None
    if expected_observation_id and expected_observation_id in accepted_pool:
        accepted_obs_id = expected_observation_id
    elif accepted_pool:
        accepted_obs_id = accepted_pool[-1]

    return {
        "case_id": case_id,
        "case_revision": case_rev,
        "accepted_observation_id": accepted_obs_id,
        "join_id": join.get("join_id"),
        "join_status": join.get("status"),
        "join_direction": join.get("direction"),
        "join_producer_slot": join.get("producer", {}).get("slot_id"),
        "join_consumer_slot": join.get("consumer", {}).get("slot_id"),
        "join_l31_ref": join.get("producer", {}).get("output_ref"),
        "u16_invocation_id": u16.get("invocation_id"),
        "u16_slot_id": u16.get("slot_id"),
        "u16_disposition": u16.get("disposition"),
        "u16_input_ref": u16.get("input_ref"),
        "u16_output_ref": u16.get("output_ref"),
        "u16_case_revision": u16.get("case_revision"),
    }


@dataclass(frozen=True)
class LineRef:
    owner: str
    address: int  # Small49/Big49 logical address (distinct from 98 slots & 315 positions)
    case_id: str
    case_revision: int
    cool_revision: int
    target_object_id: str
    target_digest: str


@dataclass
class AdvisoryRecord:
    schema_version: str
    registry_version: str
    object_id: str
    object_kind: str
    producer: str
    case_id: str
    case_revision: int
    source_id: str
    observation_id: Optional[str]
    digest: str
    event_id: Optional[str]
    event_time: Optional[str]  # Never backfilled from arrival_time
    arrival_time: str
    modality: str
    availability: str
    detection: str
    knowledge: str
    parent_refs: List[str] = field(default_factory=list)
    relation_type: Optional[str] = None
    role_operands: Dict[str, str] = field(default_factory=dict)
    scope: str = "CASE_LOCAL"
    disposition: str = "OPEN"
    authority: str = "ZERO"
    line_ref: Optional[LineRef] = None
    unknown_fields: Dict[str, Any] = field(default_factory=dict)
    payload: Dict[str, Any] = field(default_factory=dict)

    def to_cool_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_cool_dict(cls, data: Dict[str, Any]) -> "AdvisoryRecord":
        lr = data.get("line_ref")
        line_ref = LineRef(**lr) if isinstance(lr, dict) else lr
        copied = dict(data)
        copied["line_ref"] = line_ref
        return cls(**copied)

    def to_compact_mirror(self) -> Dict[str, Any]:
        if self.line_ref is None:
            raise AdvisoryValidationError("Cannot build mirror without pinned LineRef")
        return {
            "schema_version": self.schema_version,
            "registry_version": self.registry_version,
            "object_id": self.object_id,
            "object_kind": self.object_kind,
            "case_id": self.case_id,
            "case_revision": self.case_revision,
            "disposition": self.disposition,
            "authority": "ZERO",
            "digest": self.digest,
            "owner": self.line_ref.owner,
            "address": self.line_ref.address,
            "cool_revision": self.line_ref.cool_revision,
            "target_object_id": self.line_ref.target_object_id,
            "target_digest": self.line_ref.target_digest,
            "unknown_fields": dict(self.unknown_fields),
        }


class AdvisoryCaseStore:
    """COOL governed storage + compact mirror projection with atomic crash-safe saves."""

    def __init__(
        self,
        storage_path: Optional[str | Path] = None,
        *,
        native_case_reader: Optional[Callable[[str], Dict[str, Any]]] = None,
    ) -> None:
        self._storage_path = Path(storage_path) if storage_path else None
        self._native_case_reader = native_case_reader
        self._cool: Dict[Tuple[str, int, str], AdvisoryRecord] = {}
        self._mirrors: Dict[Tuple[str, int, str], Dict[str, Any]] = {}
        self._l31_adjudications: Dict[Tuple[str, int], Dict[str, Any]] = {}
        self._u16_completions: Dict[Tuple[str, int], List[str]] = {}
        self._iou_closures: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        if self._storage_path and self._storage_path.exists():
            self._load()

    def _snapshot_state(self) -> Tuple[Any, ...]:
        return (
            copy.deepcopy(self._cool),
            copy.deepcopy(self._mirrors),
            copy.deepcopy(self._l31_adjudications),
            copy.deepcopy(self._u16_completions),
            copy.deepcopy(self._iou_closures),
        )

    def _restore_state(self, snap: Tuple[Any, ...]) -> None:
        self._cool, self._mirrors, self._l31_adjudications, self._u16_completions, self._iou_closures = snap

    def _save(self) -> None:
        if not self._storage_path:
            return
        serializable = {
            "cool": [
                {"key": list(k), "record": v.to_cool_dict()}
                for k, v in self._cool.items()
            ],
            "mirrors": [
                {"key": list(k), "mirror": v}
                for k, v in self._mirrors.items()
            ],
            "l31_adjudications": [
                {"key": list(k), "decision": v}
                for k, v in self._l31_adjudications.items()
            ],
            "u16_completions": [
                {"key": list(k), "completions": v}
                for k, v in self._u16_completions.items()
            ],
            "iou_closures": [
                {"key": list(k), "closures": v}
                for k, v in self._iou_closures.items()
            ],
        }
        payload = json.dumps(serializable, indent=2)
        tmp_path = self._storage_path.with_suffix(self._storage_path.suffix + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, self._storage_path)
        dir_fd = os.open(self._storage_path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)

    def _load(self) -> None:
        if not self._storage_path or not self._storage_path.exists():
            return
        raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
        self._cool = {
            (item["key"][0], int(item["key"][1]), item["key"][2]): AdvisoryRecord.from_cool_dict(item["record"])
            for item in raw.get("cool", [])
        }
        mirrors_raw = raw.get("mirrors", [])
        if isinstance(mirrors_raw, list):
            self._mirrors = {
                (item["key"][0], int(item["key"][1]), item["key"][2]): item["mirror"]
                for item in mirrors_raw
            }
        else:
            self._mirrors = {
                (m["case_id"], int(m["case_revision"]), oid): m
                for oid, m in mirrors_raw.items()
            }
        self._l31_adjudications = {
            (item["key"][0], int(item["key"][1])): item["decision"]
            for item in raw.get("l31_adjudications", [])
        }
        self._u16_completions = {
            (item["key"][0], int(item["key"][1])): list(item["completions"])
            for item in raw.get("u16_completions", [])
        }
        self._iou_closures = {
            (item["key"][0], item["key"][1]): list(item["closures"])
            for item in raw.get("iou_closures", [])
        }

    def record_native_l31(self, case_id: str, case_revision: int, decision: Dict[str, Any]) -> None:
        """Test-only simulation helper; advisory code cannot mutate real native runtime."""
        snap = self._snapshot_state()
        self._l31_adjudications[(case_id, case_revision)] = copy.deepcopy(decision)
        try:
            self._save()
        except Exception:
            self._restore_state(snap)
            raise

    def get_native_l31(self, case_id: str, case_revision: int) -> Optional[Dict[str, Any]]:
        val = self._l31_adjudications.get((case_id, case_revision))
        return copy.deepcopy(val) if val is not None else None

    def get_iou_closures(self, case_id: str, iou_id: str) -> List[Dict[str, Any]]:
        return copy.deepcopy(self._iou_closures.get((case_id, iou_id), []))

    def get_iou_closure_count(self, case_id: str, iou_id: str) -> int:
        return len(self._iou_closures.get((case_id, iou_id), []))

    def _find_iou(self, case_id: str, iou_id: str) -> Optional[AdvisoryRecord]:
        """Look up an IOU by (case_id, iou_id) across revisions, preserving its opening revision."""
        matches = [
            rec
            for (cid, _rev, oid), rec in self._cool.items()
            if cid == case_id and oid == iou_id and rec.object_kind == "IOU"
        ]
        if not matches:
            return None
        matches.sort(key=lambda r: r.case_revision)
        return matches[0]

    def consume_l31_by_u16(
        self,
        case_id: str,
        case_revision: int,
        l31_ref: Dict[str, Any],
        stage_error: Optional[str] = None,
    ) -> Dict[str, Any]:
        """U16 completion requires exact current-case/current-revision L31 and no stage failure."""
        if stage_error:
            return {"status": "UNRESOLVED", "reason": f"STAGE_FAILURE:{stage_error}", "completed": False}
        if l31_ref.get("case_id") != case_id or l31_ref.get("case_revision") != case_revision:
            return {"status": "UNRESOLVED", "reason": "STALE_L31_JOIN", "completed": False}
        native = self._l31_adjudications.get((case_id, case_revision))
        if native is None or native.get("l31_digest") != l31_ref.get("l31_digest"):
            return {"status": "UNRESOLVED", "reason": "L31_REF_MISMATCH", "completed": False}
        key = (case_id, case_revision)
        existing = self._u16_completions.get(key, [])
        if l31_ref["l31_digest"] in existing:
            return {"status": "DUPLICATE_IGNORED", "completed": False, "completion_count": len(existing)}
        snap = self._snapshot_state()
        self._u16_completions.setdefault(key, []).append(l31_ref["l31_digest"])
        try:
            self._save()
        except Exception:
            self._restore_state(snap)
            raise
        return {"status": "COMPLETED", "completed": True, "completion_count": len(self._u16_completions[key])}

    def validate_record(
        self,
        rec: AdvisoryRecord,
        expected_case_id: Optional[str] = None,
        expected_revision: Optional[int] = None,
    ) -> None:
        if rec.schema_version not in SUPPORTED_SCHEMA_VERSIONS:
            raise AdvisoryValidationError(f"Unsupported schema_version: {rec.schema_version}")
        if rec.registry_version not in SUPPORTED_REGISTRY_VERSIONS:
            raise AdvisoryValidationError(f"Unsupported registry_version: {rec.registry_version}")
        if rec.object_kind not in VALID_OBJECT_KINDS:
            raise AdvisoryValidationError(f"Invalid object_kind: {rec.object_kind}")
        if rec.authority != "ZERO":
            raise AdvisoryValidationError("Advisory authority must remain ZERO")
        if rec.availability not in VALID_AVAILABILITY:
            raise AdvisoryValidationError(f"Invalid availability: {rec.availability}")
        if rec.detection not in VALID_DETECTION:
            raise AdvisoryValidationError(f"Invalid detection: {rec.detection}")
        if rec.knowledge not in VALID_KNOWLEDGE:
            raise AdvisoryValidationError(f"Invalid knowledge: {rec.knowledge}")
        if rec.modality not in VALID_MODALITY:
            raise AdvisoryValidationError(f"Invalid modality: {rec.modality}")
        if rec.disposition not in VALID_DISPOSITION:
            raise AdvisoryValidationError(f"Invalid disposition: {rec.disposition}")
        if expected_case_id is not None and rec.case_id != expected_case_id:
            raise AdvisoryValidationError(f"Case ID mismatch: {rec.case_id} != {expected_case_id}")
        if expected_revision is not None and rec.case_revision != expected_revision:
            raise AdvisoryValidationError(
                f"Case revision mismatch: {rec.case_revision} != {expected_revision}"
            )
        if rec.object_kind in {"CHECK", "IOU", "LINE"} and not rec.parent_refs:
            raise AdvisoryValidationError(f"{rec.object_kind} requires at least one parent_ref")

        for pid in rec.parent_refs:
            if pid == rec.object_id:
                raise AdvisoryValidationError(f"Self-cycle detected on {rec.object_id}")
            if (rec.case_id, rec.case_revision, pid) not in self._cool:
                raise AdvisoryValidationError(f"Missing mandatory parent: {pid}")

        if self._has_ancestry_cycle(rec):
            raise AdvisoryValidationError(f"Illegal strict ancestry cycle involving {rec.object_id}")

    def _has_ancestry_cycle(self, rec: AdvisoryRecord) -> bool:
        visited: Set[str] = set()
        stack = list(rec.parent_refs)
        while stack:
            cur = stack.pop()
            if cur == rec.object_id:
                return True
            if cur in visited:
                continue
            visited.add(cur)
            parent_obj = self._cool.get((rec.case_id, rec.case_revision, cur))
            if parent_obj:
                stack.extend(parent_obj.parent_refs)
        return False

    def persist(
        self,
        rec: AdvisoryRecord,
        *,
        expected_case_id: Optional[str] = None,
        expected_revision: Optional[int] = None,
        allow_overwrite: bool = False,
    ) -> Dict[str, Any]:
        exp_cid = expected_case_id if expected_case_id is not None else rec.case_id
        exp_rev = expected_revision if expected_revision is not None else rec.case_revision
        self.validate_record(rec, expected_case_id=exp_cid, expected_revision=exp_rev)
        key = (rec.case_id, rec.case_revision, rec.object_id)
        if not allow_overwrite and key in self._cool:
            raise AdvisoryValidationError(f"Duplicate record key: {key}")

        stored = copy.deepcopy(rec)
        mirror = stored.to_compact_mirror() if stored.line_ref is not None else None
        snap = self._snapshot_state()
        self._cool[key] = stored
        if mirror is not None:
            self._mirrors[key] = mirror
        try:
            self._save()
        except Exception:
            self._restore_state(snap)
            raise
        return {"status": "PERSISTED", "key": key, "mirror_written": mirror is not None}

    @staticmethod
    def _validate_native_consumption(
        case_id: str,
        expected_revision: int,
        expected_obs_id: Optional[str],
        native_consumption: Any,
    ) -> Tuple[Optional[str], Optional[str]]:
        """Require structured native LOWER_TO_HIGHER CONSUMED + U16 OK bound to accepted observation."""
        if not isinstance(native_consumption, dict):
            return None, "INVALID_CONSUMPTION_EVIDENCE"
        if native_consumption.get("case_id") != case_id:
            return None, "CASE_ID_MISMATCH"
        if native_consumption.get("join_direction") != "LOWER_TO_HIGHER":
            return None, "INVALID_JOIN_DIRECTION"
        if native_consumption.get("join_status") != "CONSUMED":
            return None, "JOIN_NOT_CONSUMED"
        if native_consumption.get("join_producer_slot") != "L31" or native_consumption.get("join_consumer_slot") != "U16":
            return None, "INVALID_JOIN_SLOTS"
        if not isinstance(native_consumption.get("join_id"), str) or not native_consumption.get("join_id"):
            return None, "MISSING_JOIN_ID"
        if not isinstance(native_consumption.get("u16_invocation_id"), str) or not native_consumption.get("u16_invocation_id"):
            return None, "MISSING_U16_INVOCATION_ID"
        if native_consumption.get("u16_slot_id") != "U16" or native_consumption.get("u16_disposition") != "OK":
            return None, "U16_NOT_OK"
        accepted_obs = native_consumption.get("accepted_observation_id")
        if expected_obs_id is not None and accepted_obs != expected_obs_id:
            return None, "OBSERVATION_BINDING_MISMATCH"
        join_rev = native_consumption.get("case_revision")
        u16_rev = native_consumption.get("u16_case_revision")
        if join_rev != expected_revision or u16_rev != expected_revision:
            return None, "STALE_L31_JOIN"
        join_ref = native_consumption.get("join_l31_ref")
        u16_in_ref = native_consumption.get("u16_input_ref")
        if not isinstance(join_ref, str) or not join_ref or join_ref != u16_in_ref:
            return None, "L31_REF_MISMATCH"
        return join_ref, None

    def fulfill_iou(
        self,
        iou_id: str,
        case_id: str,
        case_revision: int,
        reading: Dict[str, Any],
        *,
        l31_ref: Optional[Any] = None,
        resulting_case_revision: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Look up IOU by (case_id, iou_id) across revisions; require observation-bound native U16/L31."""
        iou = self._find_iou(case_id, iou_id)
        if iou is None:
            return {"status": "UNRESOLVED", "reason": "IOU_NOT_FOUND", "closes_iou": False}

        opening_revision = iou.case_revision
        obs_id = reading.get("obs_id") or reading.get("observation_id")
        reading_sig = {
            "observation_id": obs_id,
            "source_id": reading.get("source_id"),
            "discriminator": reading.get("discriminator"),
            "value": reading.get("value"),
            "unit": reading.get("unit"),
        }
        reading_digest = canonical_digest(reading_sig)

        # Already closed: distinguish exact replay from different obs ID or changed value/unit
        existing_closures = self._iou_closures.get((case_id, iou_id), [])
        if iou.disposition == "RESOLVED" and existing_closures:
            closure = existing_closures[0]
            if (
                obs_id is not None
                and closure.get("observation_id") == obs_id
                and closure.get("reading_digest") == reading_digest
            ):
                return {
                    "status": "REPLAY_IGNORED",
                    "closes_iou": False,
                    "creates_second_completion": False,
                    "opening_revision": opening_revision,
                    "closure": dict(closure),
                    "closure_count": len(existing_closures),
                }
            return {
                "status": "ALREADY_CLOSED_DIFFERENT_OBSERVATION",
                "reason": "DIFFERENT_OR_MODIFIED_OBSERVATION_CANNOT_INHERIT_CLOSURE",
                "closes_iou": False,
                "creates_second_completion": False,
                "inherited_closure": False,
                "opening_revision": opening_revision,
                "closure": None,
                "closure_count": len(existing_closures),
            }

        req_disc = iou.payload.get("discriminator")
        req_src = iou.payload.get("expected_source")
        req_val = iou.payload.get("expected_value")
        req_unit = iou.payload.get("expected_unit")
        got_src = reading.get("source_id")
        got_disc = reading.get("discriminator")
        got_val = reading.get("value")
        got_unit = reading.get("unit")

        if got_src != req_src or got_disc != req_disc or got_val is None:
            return {"status": "REJECTED_READING", "closes_iou": False, "disposition": iou.disposition}
        if req_val is not None and got_val != req_val:
            return {
                "status": "REJECTED_READING",
                "reason": "VALUE_MISMATCH",
                "closes_iou": False,
                "disposition": iou.disposition,
            }
        if req_unit is not None and got_unit != req_unit:
            return {
                "status": "REJECTED_READING",
                "reason": "UNIT_MISMATCH",
                "closes_iou": False,
                "disposition": iou.disposition,
            }

        final_rev = resulting_case_revision if resulting_case_revision is not None else case_revision
        consumption_evidence = l31_ref
        if self._native_case_reader is not None:
            native_case = self._native_case_reader(case_id)
            consumption_evidence = extract_native_u16_consumption(
                native_case, expected_observation_id=obs_id
            )
            final_rev = native_case.get("revision", final_rev)

        consumed_l31_ref, err = self._validate_native_consumption(
            case_id, final_rev, obs_id, consumption_evidence
        )
        if err is not None:
            status = "REJECTED_STALE_JOIN" if err == "STALE_L31_JOIN" else "REJECTED_UNCONSUMED_JOIN"
            return {
                "status": status,
                "reason": err,
                "closes_iou": False,
                "opening_revision": opening_revision,
                "disposition": iou.disposition,
            }

        closure_record = {
            "iou_id": iou_id,
            "case_id": case_id,
            "opening_revision": opening_revision,
            "resulting_case_revision": final_rev,
            "observation_id": obs_id,
            "l31_ref": consumed_l31_ref,
            "join_id": consumption_evidence.get("join_id"),
            "u16_invocation_id": consumption_evidence.get("u16_invocation_id"),
            "reading_digest": reading_digest,
        }

        snap = self._snapshot_state()
        iou.disposition = "RESOLVED"
        iou.knowledge = "KNOWN"
        iou.payload["fulfilled_by"] = obs_id
        iou.payload["fulfilled_value"] = got_val
        iou.payload["opening_revision"] = opening_revision
        iou.payload["resulting_case_revision"] = final_rev
        iou.payload["l31_ref"] = consumed_l31_ref
        self._iou_closures[(case_id, iou_id)] = [closure_record]
        mirror_key = (case_id, iou.case_revision, iou.object_id)
        if mirror_key in self._mirrors:
            self._mirrors[mirror_key]["disposition"] = "RESOLVED"
        try:
            self._save()
        except Exception:
            self._restore_state(snap)
            raise
        return {
            "status": "IOU_RESOLVED",
            "closes_iou": True,
            "creates_second_completion": False,
            "opening_revision": opening_revision,
            "closure": dict(closure_record),
            "closure_count": 1,
        }

    def recover_and_expand(
        self,
        object_id: str,
        expected_owner: str,
        expected_address: int,
        expected_case_id: str,
        expected_case_revision: int,
        expected_cool_revision: int,
        *,
        expected_target_digest: Optional[str] = None,
    ) -> Dict[str, Any]:
        key = (expected_case_id, expected_case_revision, object_id)
        mirror = self._mirrors.get(key)
        if mirror is None:
            return {"status": "UNRESOLVED", "reason": "MISSING_MIRROR", "object_id": object_id}

        if mirror.get("registry_version") not in SUPPORTED_REGISTRY_VERSIONS:
            return {
                "status": "FAIL",
                "reason": "UNSUPPORTED_REGISTRY_VERSION",
                "registry_version": mirror.get("registry_version"),
            }

        if (
            mirror.get("case_id") != expected_case_id
            or mirror.get("case_revision") != expected_case_revision
            or mirror.get("owner") != expected_owner
            or mirror.get("address") != expected_address
            or mirror.get("cool_revision") != expected_cool_revision
            or mirror.get("target_object_id") != object_id
        ):
            return {
                "status": "UNRESOLVED",
                "reason": "MIRROR_PIN_MISMATCH",
                "expected": {
                    "case_id": expected_case_id,
                    "case_revision": expected_case_revision,
                    "owner": expected_owner,
                    "address": expected_address,
                    "cool_revision": expected_cool_revision,
                    "target_object_id": object_id,
                },
                "actual": {
                    "case_id": mirror.get("case_id"),
                    "case_revision": mirror.get("case_revision"),
                    "owner": mirror.get("owner"),
                    "address": mirror.get("address"),
                    "cool_revision": mirror.get("cool_revision"),
                    "target_object_id": mirror.get("target_object_id"),
                },
            }

        rec = self._cool.get(key)
        if rec is None:
            return {"status": "UNRESOLVED", "reason": "MISSING_COOL_RECORD", "object_id": object_id}

        if rec.line_ref is None or rec.line_ref.target_object_id != object_id or rec.line_ref.target_digest != rec.digest:
            return {"status": "UNRESOLVED", "reason": "TARGET_DIGEST_MISMATCH", "object_id": object_id}
        if expected_target_digest is not None and (
            rec.line_ref.target_digest != expected_target_digest or mirror.get("target_digest") != expected_target_digest
        ):
            return {"status": "UNRESOLVED", "reason": "TARGET_DIGEST_MISMATCH", "object_id": object_id}

        try:
            self.validate_record(
                rec,
                expected_case_id=expected_case_id,
                expected_revision=expected_case_revision,
            )
        except AdvisoryValidationError as exc:
            return {"status": "UNRESOLVED", "reason": str(exc), "object_id": object_id}

        expanded = rec.to_cool_dict()
        expanded["unknown_fields"] = dict(mirror.get("unknown_fields", rec.unknown_fields))
        return {"status": "RECOVERED", "record": expanded}
