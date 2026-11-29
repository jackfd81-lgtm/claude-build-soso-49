"""Versioned structures and the Self-Aware Cognitive Map (42.1).

Seven versioned structures, each with a schema_version tag, producer /
consumer ownership, ``to_dict`` / ``from_dict`` round trip and ``validate()``
raising ``ValidationError`` (a ``ValueError`` carrying a ``code``):

* SlotSpec — re-exported from ``contract.slot_specs`` (slot-spec/1.0).
* AssociationEdge (association-edge/1.0) — a cross-specialty route with a
  measured uses counter; persisted through the CRAM-PU adapter.
* ConsultationRequest (consultation-request/1.0).
* ConsultationResult (consultation-result/1.0).
* InvocationEvent (invocation-event/1.0).
* ResolutionRecord (resolution-record/1.0).
* CoherenceReview (coherence-review/1.0) — reviews specialist output
  against the original evidence snapshot, never against the specialist's
  own asserted status.

Phase A (passive replay projection) and Phase B (advisory suggestions,
matching, reconciliation) of the Self-Aware Cognitive Map live here too.
Phase C (the Arm A / Arm B / Arm C comparison) lives in
``build040_runtime.consultation`` because it drives the public ``consult()``
operation. No new slot IDs are introduced anywhere in this module.
Claims and provenance remain AUTH:0; an input must not set its own trusted
identity. Raw evidence stays distinct from derived claims.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import contextlib
import fcntl
import json
import pathlib
import sqlite3
import threading
from typing import Any

from contract.slot_specs import SlotSpec  # noqa: F401  (re-exported structure 1)

__all__ = [
    "SlotSpec",
    "ValidationError",
    "AssociationEdge",
    "ConsultationRequest",
    "ConsultationResult",
    "InvocationEvent",
    "ResolutionRecord",
    "CoherenceReview",
    "store_edge",
    "load_edge",
    "record_use",
    "select_edge",
    "CognitiveMap",
    "InvestigationRecorder",
    "RelationshipMapper",
    "OpeningSequence",
    "ClosingReview",
    "replay",
    "RouteAdvisor",
    "ReadingMatcher",
    "InvestigationReconciliation",
    "OutcomeReview",
]


class ValidationError(ValueError):
    """A validation failure carrying a structured code."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(f"{message} [{code}]")
        self.code = code


def _require(condition: bool, message: str, code: str) -> None:
    if not condition:
        raise ValidationError(message, code)


def _canonical(data: Any) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest(data: Any) -> str:
    return hashlib.sha256(_canonical(data)).hexdigest()


_KNOWN_SPECIALTIES = ("Legal", "Medical")


# ---------------------------------------------------------------------------
# 2. AssociationEdge
# ---------------------------------------------------------------------------

@dataclass
class AssociationEdge:
    """A cross-specialty route. Producer: route author / pilot. Consumer:
    the consultation runtime (select_edge / consult)."""

    edge_id: str
    origin_specialty: str
    target_specialty: str
    source_op: str
    source_output_port: str
    target_op: str
    target_input_port: str
    purpose: str
    permitted_scope: list[str] = field(default_factory=list)
    excluded_scope: list[str] = field(default_factory=list)
    trigger_refs: list[str] = field(default_factory=list)
    supporting_evidence_refs: list[str] = field(default_factory=list)
    priority_rule: str = "narrowest_scope"
    max_uses: int = 1000
    enabled: bool = True
    uses: int = 0
    version: int = 1
    schema_version: str = "association-edge/1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "edge_id": self.edge_id,
            "version": self.version,
            "trigger_refs": list(self.trigger_refs),
            "supporting_evidence_refs": list(self.supporting_evidence_refs),
            "source_op": self.source_op,
            "source_output_port": self.source_output_port,
            "target_op": self.target_op,
            "target_input_port": self.target_input_port,
            "origin_specialty": self.origin_specialty,
            "target_specialty": self.target_specialty,
            "purpose": self.purpose,
            "permitted_scope": list(self.permitted_scope),
            "excluded_scope": list(self.excluded_scope),
            "priority_rule": self.priority_rule,
            "max_uses": self.max_uses,
            "enabled": self.enabled,
            "uses": self.uses,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AssociationEdge":
        if data.get("schema_version") != "association-edge/1.0":
            raise ValidationError(
                f"unsupported association-edge version: {data.get('schema_version')!r}", "VERSION"
            )
        return cls(**{k: v for k, v in data.items() if k != "schema_version"})

    def validate(self) -> None:
        _require(bool(self.edge_id and isinstance(self.edge_id, str)), "edge_id must be a non-empty string", "EDGE_ID")
        _require(self.origin_specialty in _KNOWN_SPECIALTIES, f"unknown origin specialty: {self.origin_specialty!r}", "ORIGIN")
        _require(self.target_specialty in _KNOWN_SPECIALTIES, f"unknown target specialty: {self.target_specialty!r}", "TARGET")
        _require(self.origin_specialty != self.target_specialty, "association edge must cross specialties", "SAME_SPECIALTY")
        _require(bool(self.source_op and self.target_op), "source_op and target_op are required", "ENDPOINT")
        _require(not (set(self.permitted_scope) & set(self.excluded_scope)),
                 "permitted and excluded scope must be disjoint", "SCOPE_OVERLAP")
        _require(self.priority_rule in ("narrowest_scope", "frequency", "manual"),
                 f"unknown priority_rule: {self.priority_rule!r}", "PRIORITY_RULE")
        _require(type(self.max_uses) is int and self.max_uses >= 0, "max_uses must be a non-negative integer", "MAX_USES")
        _require(type(self.uses) is int and 0 <= self.uses <= self.max_uses,
                 "uses must be within [0, max_uses]", "USES")


ASSOCIATION_BUCKET_START = 1280
ASSOCIATION_BUCKET_SIZE = 320

SLOT_EMPTY = "EMPTY"
SLOT_OCCUPIED_BY_SAME_EDGE = "OCCUPIED_BY_SAME_EDGE"
SLOT_OCCUPIED_BY_DIFFERENT_EDGE = "OCCUPIED_BY_DIFFERENT_EDGE"
SLOT_UNAUTHORIZED = "UNAUTHORIZED"
SLOT_CORRUPTED_RECORD = "CORRUPTED_RECORD"
SLOT_STORAGE_FAILURE = "STORAGE_FAILURE"

_THREAD_LOCKS_GUARD = threading.Lock()
_THREAD_LOCKS: dict[str, threading.RLock] = {}
_FLOCK_DEPTH = threading.local()


def _get_thread_lock(key: str) -> threading.RLock:
    with _THREAD_LOCKS_GUARD:
        lk = _THREAD_LOCKS.get(key)
        if lk is None:
            lk = threading.RLock()
            _THREAD_LOCKS[key] = lk
        return lk


@contextlib.contextmanager
def _association_lock(adapter: Any):
    """Reentrant cross-thread and cross-process atomic lock over the association bucket."""
    ctrl = getattr(adapter, "controller", None)
    cool_dir = getattr(ctrl, "cool", None)
    if cool_dir is not None:
        lock_path = pathlib.Path(cool_dir) / ".association_edge.lock"
        lock_key = str(lock_path.resolve())
    else:
        lock_path = None
        lock_key = f"adapter:{id(adapter)}"

    depths: dict[str, int] = getattr(_FLOCK_DEPTH, "counts", None)
    if depths is None:
        depths = {}
        _FLOCK_DEPTH.counts = depths

    tlock = _get_thread_lock(lock_key)
    with tlock:
        depth = depths.get(lock_key, 0)
        depths[lock_key] = depth + 1
        try:
            if lock_path is not None and depth == 0:
                lock_path.parent.mkdir(parents=True, exist_ok=True)
                with open(lock_path, "a+", encoding="utf-8") as fh:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                    try:
                        yield
                    finally:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            else:
                yield
        finally:
            if depths[lock_key] <= 1:
                depths.pop(lock_key, None)
            else:
                depths[lock_key] -= 1


def association_edge_address(edge_id: str) -> int:
    """Deterministic SHA-256 address in the BIG49 association bucket (1280..1599)."""
    digest = hashlib.sha256(f"assoc-edge:v1:{edge_id}".encode("utf-8")).digest()
    return ASSOCIATION_BUCKET_START + (int.from_bytes(digest[:8], "big") % ASSOCIATION_BUCKET_SIZE)


def _inspect_edge_slot(
    adapter: Any,
    agent_id: str,
    family: str,
    index: int,
    expected_edge_id: str | None = None,
) -> tuple[str, str | None, Exception | None]:
    """Fail-closed occupancy inspection distinguishing EMPTY from errors."""
    from crampu.controller import AuthorizationError, CRAMError, IntegrityError

    try:
        data = adapter.read(agent_id, family, index)
    except KeyError:
        return (SLOT_EMPTY, None, None)
    except AuthorizationError as exc:
        return (SLOT_UNAUTHORIZED, None, exc)
    except IntegrityError as exc:
        return (SLOT_CORRUPTED_RECORD, None, exc)
    except (sqlite3.Error, OSError, CRAMError) as exc:
        return (SLOT_STORAGE_FAILURE, None, exc)
    except Exception as exc:
        return (SLOT_STORAGE_FAILURE, None, exc)

    if not isinstance(data, dict) or not isinstance(data.get("payload"), dict):
        return (
            SLOT_CORRUPTED_RECORD,
            None,
            ValidationError(f"corrupted association record at index {index}", "CORRUPTED_RECORD"),
        )
    payload = data["payload"]
    found_id: str | None = None
    edge_dict = payload.get("edge")
    if isinstance(edge_dict, dict):
        eid = edge_dict.get("edge_id")
        if isinstance(eid, str) and eid:
            found_id = eid
    else:
        raw = payload.get("content")
        if isinstance(raw, str):
            if raw.startswith("association-edge:"):
                found_id = raw.split("association-edge:", 1)[1] or None
            else:
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict) and isinstance(parsed.get("edge_id"), str) and parsed["edge_id"]:
                        found_id = parsed["edge_id"]
                except Exception:
                    found_id = None

    if not found_id:
        return (
            SLOT_CORRUPTED_RECORD,
            None,
            ValidationError(f"corrupted association payload missing edge_id at index {index}", "CORRUPTED_RECORD"),
        )
    if expected_edge_id is not None and found_id == expected_edge_id:
        return (SLOT_OCCUPIED_BY_SAME_EDGE, found_id, None)
    return (SLOT_OCCUPIED_BY_DIFFERENT_EDGE, found_id, None)


def _raise_slot_error(status: str, exc: Exception | None, index: int) -> None:
    if exc is not None:
        raise exc
    raise ValidationError(f"slot {index} read failed with state {status}", status)


def _resolve_edge_index(edge_id: str, adapter: Any, agent_id: str, family: str) -> int:
    base = association_edge_address(edge_id)
    first_empty: int | None = None
    for offset in range(ASSOCIATION_BUCKET_SIZE):
        candidate = ASSOCIATION_BUCKET_START + ((base - ASSOCIATION_BUCKET_START + offset) % ASSOCIATION_BUCKET_SIZE)
        status, _found_id, exc = _inspect_edge_slot(adapter, agent_id, family, candidate, expected_edge_id=edge_id)
        if status in (SLOT_UNAUTHORIZED, SLOT_CORRUPTED_RECORD, SLOT_STORAGE_FAILURE):
            _raise_slot_error(status, exc, candidate)
        if status == SLOT_OCCUPIED_BY_SAME_EDGE:
            return candidate
        if status == SLOT_EMPTY and first_empty is None:
            first_empty = candidate
            # Continue checking only if we didn't want to scan; wait: if a prior slot was deleted,
            # scanning remaining slots ensures we don't duplicate an existing edge_id!
    if first_empty is not None:
        return first_empty
    raise ValidationError("BIG49 association bucket (1280..1599) is full", "ASSOCIATION_FULL")


def _find_edge_index(edge_id: str, adapter: Any, agent_id: str, family: str) -> int | None:
    base = association_edge_address(edge_id)
    for offset in range(ASSOCIATION_BUCKET_SIZE):
        candidate = ASSOCIATION_BUCKET_START + ((base - ASSOCIATION_BUCKET_START + offset) % ASSOCIATION_BUCKET_SIZE)
        status, _found_id, exc = _inspect_edge_slot(adapter, agent_id, family, candidate, expected_edge_id=edge_id)
        if status == SLOT_OCCUPIED_BY_SAME_EDGE:
            return candidate
        if status in (SLOT_CORRUPTED_RECORD, SLOT_STORAGE_FAILURE):
            _raise_slot_error(status, exc, candidate)
        if status == SLOT_UNAUTHORIZED:
            _raise_slot_error(status, exc, candidate)
        # SLOT_EMPTY or SLOT_OCCUPIED_BY_DIFFERENT_EDGE: continue scanning so
        # explicit-index records and records past a missing/deleted gap are found.
    return None


def store_edge(
    edge: AssociationEdge,
    adapter: Any,
    agent_id: str,
    family: str = "BIG49",
    index: int | None = None,
    *,
    allow_overwrite: bool = False,
) -> dict[str, Any]:
    """Persist an edge atomically into the BIG49 association bucket (1280..1599).

    Fail-closed: UNAUTHORIZED, CORRUPTED_RECORD, and STORAGE_FAILURE are never
    treated as empty slots. Explicit-index writes refuse to overwrite a
    different edge_id unless ``allow_overwrite=True`` is explicitly authorized.
    """
    edge.validate()
    if family != "BIG49":
        raise ValidationError("association edges persist in the BIG49 association bucket", "FAMILY")
    if index is not None and not (ASSOCIATION_BUCKET_START <= index < ASSOCIATION_BUCKET_START + ASSOCIATION_BUCKET_SIZE):
        raise ValidationError(
            f"association edge index {index} outside BIG49 association bucket (1280..1599)",
            "INDEX_RANGE",
        )

    with _association_lock(adapter):
        if index is None:
            resolved_index = _resolve_edge_index(edge.edge_id, adapter, agent_id, family)
        else:
            status, found_id, exc = _inspect_edge_slot(
                adapter, agent_id, family, index, expected_edge_id=edge.edge_id
            )
            if status in (SLOT_UNAUTHORIZED, SLOT_CORRUPTED_RECORD, SLOT_STORAGE_FAILURE):
                _raise_slot_error(status, exc, index)
            if status == SLOT_OCCUPIED_BY_DIFFERENT_EDGE and not allow_overwrite:
                raise ValidationError(
                    f"explicit index {index} already holds different edge {found_id!r}; overwrite refused",
                    "EDGE_COLLISION",
                )
            resolved_index = index

        commit, _pointer = adapter.write_and_sync(
            agent_id, family, resolved_index,
            {"content": f"association-edge:{edge.edge_id}",
             "edge": edge.to_dict(),
             "relation": "ASSOCIATED_WITH"},
            bucket="association",
        )
        out = dict(commit)
        out["block_index"] = resolved_index
        return out


def load_edge(
    adapter: Any,
    agent_id: str,
    family: str = "BIG49",
    index: int | None = None,
    *,
    edge_id: str | None = None,
) -> AssociationEdge:
    """Read an edge back via the adapter (COOL read) after reopen."""
    if family != "BIG49":
        raise ValidationError("association edges persist in the BIG49 association bucket", "FAMILY")
    if index is not None and not (ASSOCIATION_BUCKET_START <= index < ASSOCIATION_BUCKET_START + ASSOCIATION_BUCKET_SIZE):
        raise ValidationError(
            f"association edge index {index} outside BIG49 association bucket (1280..1599)",
            "INDEX_RANGE",
        )

    with _association_lock(adapter):
        if index is None:
            if edge_id is not None:
                resolved_index = _find_edge_index(edge_id, adapter, agent_id, family)
                if resolved_index is None:
                    raise ValidationError(f"association edge not found: {edge_id!r}", "NOT_FOUND")
            else:
                resolved_index = ASSOCIATION_BUCKET_START
        else:
            resolved_index = index

        data = adapter.read(agent_id, family, resolved_index)
        payload = data["payload"]
        if isinstance(payload.get("edge"), dict):
            edge = AssociationEdge.from_dict(payload["edge"])
        else:
            raw = payload.get("content")
            if not isinstance(raw, str):
                raise ValidationError("stored edge has no content payload", "CONTENT")
            edge = AssociationEdge.from_dict(json.loads(raw))
        edge.validate()
        return edge


def record_use(
    edge: AssociationEdge,
    adapter: Any,
    agent_id: str,
    family: str = "BIG49",
    index: int | None = None,
    *,
    atomic_increment: bool = False,
) -> AssociationEdge:
    """Atomically increment the measured uses counter and re-store under lock.

    When ``atomic_increment=False`` (default), enforces optimistic revision
    checking against the currently stored ``uses`` count and raises
    ``ValidationError(..., 'STALE_REVISION')`` on stale snapshots.
    When ``atomic_increment=True``, increments from the authoritative stored
    ``uses`` value atomically under the cross-process lock.
    """
    if family != "BIG49":
        raise ValidationError("association edges persist in the BIG49 association bucket", "FAMILY")
    with _association_lock(adapter):
        if index is None:
            resolved_index = _find_edge_index(edge.edge_id, adapter, agent_id, family)
            if resolved_index is None:
                raise ValidationError(f"association edge not found: {edge.edge_id!r}", "NOT_FOUND")
        else:
            resolved_index = index

        stored = load_edge(adapter, agent_id, family=family, index=resolved_index)
        if stored.edge_id != edge.edge_id:
            raise ValidationError(
                f"edge_id mismatch at index {resolved_index}: expected {edge.edge_id!r}, found {stored.edge_id!r}",
                "EDGE_COLLISION",
            )
        if not atomic_increment and stored.uses != edge.uses:
            raise ValidationError(
                f"stale edge revision for {edge.edge_id!r}: caller uses={edge.uses}, stored uses={stored.uses}",
                "STALE_REVISION",
            )
        current_uses = stored.uses if atomic_increment else edge.uses
        if current_uses >= stored.max_uses:
            raise ValidationError(f"edge {stored.edge_id} reached max_uses={stored.max_uses}", "MAX_USES")

        updated_dict = stored.to_dict()
        updated_dict["uses"] = current_uses + 1
        updated = AssociationEdge.from_dict(updated_dict)
        store_edge(updated, adapter, agent_id, family=family, index=resolved_index)
        return updated


def select_edge(edges: list[AssociationEdge], origin: str, target: str) -> AssociationEdge | None:
    """Pick one eligible edge. Eligibility: enabled, matching origin/target,
    uses below max_uses. Priority: the narrowest eligible route (smallest
    permitted scope) outranks a common high-frequency route; frequency only
    breaks ties between equally narrow routes. Returns None if none eligible."""
    eligible = [
        e for e in edges
        if e.enabled and e.origin_specialty == origin and e.target_specialty == target
        and e.uses < e.max_uses
    ]
    if not eligible:
        return None
    return sorted(eligible, key=lambda e: (len(e.permitted_scope), -e.uses, e.edge_id))[0]


# ---------------------------------------------------------------------------
# 3. ConsultationRequest
# ---------------------------------------------------------------------------

@dataclass
class ConsultationRequest:
    """Producer: the Closet caller (identity bound by the runtime, never by
    the request itself). Consumer: the consultation runtime."""

    case_id: str
    invocation_id: str
    expected_case_revision: int
    origin_specialty: str
    target_specialty: str
    purpose: str
    original_question: str
    evidence_snapshot: dict[str, dict[str, Any]] = field(default_factory=dict)
    evidence_refs: list[dict[str, Any]] = field(default_factory=list)
    trigger_edge_ref: str | None = None
    scope: list[str] = field(default_factory=list)
    budget: dict[str, int] = field(default_factory=lambda: {"max_stage_calls": 5, "max_steps": 64})
    schema_version: str = "consultation-request/1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "case_id": self.case_id,
            "invocation_id": self.invocation_id,
            "expected_case_revision": self.expected_case_revision,
            "origin_specialty": self.origin_specialty,
            "target_specialty": self.target_specialty,
            "purpose": self.purpose,
            "original_question": self.original_question,
            "evidence_snapshot": json.loads(json.dumps(self.evidence_snapshot, sort_keys=True)),
            "evidence_refs": json.loads(json.dumps(self.evidence_refs, sort_keys=True)),
            "trigger_edge_ref": self.trigger_edge_ref,
            "scope": list(self.scope),
            "budget": dict(self.budget),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConsultationRequest":
        if data.get("schema_version") != "consultation-request/1.0":
            raise ValidationError(
                f"unsupported consultation-request version: {data.get('schema_version')!r}", "VERSION"
            )
        return cls(**{k: v for k, v in data.items() if k != "schema_version"})

    def validate(self) -> None:
        _require(bool(self.case_id and isinstance(self.case_id, str)), "case_id must be a non-empty string", "CASE_ID")
        _require(bool(self.invocation_id and isinstance(self.invocation_id, str)),
                 "invocation_id must be a non-empty string", "INVOCATION_ID")
        _require(type(self.expected_case_revision) is int and self.expected_case_revision >= 0,
                 "expected_case_revision must be a non-negative integer", "CASE_REVISION")
        _require(self.origin_specialty in _KNOWN_SPECIALTIES,
                 f"unknown origin specialty: {self.origin_specialty!r}", "ORIGIN_MISMATCH")
        _require(self.target_specialty in _KNOWN_SPECIALTIES,
                 f"unknown target specialty: {self.target_specialty!r}", "COUNTERPART_UNAVAILABLE")
        _require(self.origin_specialty != self.target_specialty,
                 "consultation must cross specialties (circular route)", "CIRCULAR_ROUTE")
        _require(bool(self.original_question and isinstance(self.original_question, str)),
                 "original_question must be a non-empty string", "QUESTION")
        _require(isinstance(self.budget, dict) and type(self.budget.get("max_stage_calls", 5)) is int
                 and self.budget.get("max_stage_calls", 5) > 0,
                 "budget.max_stage_calls must be a positive integer", "BUDGET")
        for ref in self.evidence_refs:
            sid = ref.get("source_id")
            _require(isinstance(sid, str) and sid in self.evidence_snapshot,
                     f"evidence ref {sid!r} is not in the evidence snapshot", "UNQUALIFIED_REF")
            stored = self.evidence_snapshot[sid]
            _require(ref.get("verification_status") == "VERIFIED",
                     f"evidence ref {sid!r} is not VERIFIED", "UNQUALIFIED_REF")
            _require(ref.get("key") == stored.get("key") and ref.get("value") == stored.get("value"),
                     f"evidence ref {sid!r} does not match the snapshot record", "UNQUALIFIED_REF")


# ---------------------------------------------------------------------------
# 4. ConsultationResult
# ---------------------------------------------------------------------------

_RESULT_DISPOSITIONS = (
    "COHERENT", "CONFLICT_PRESERVED", "HOLD", "REJECTED",
    "UNSUPPORTED_OR_UNGROUNDED", "CONFLICT_PROVENANCE_LOST", "PERSPECTIVE_DRIFT",
    "CIRCULAR_ROUTE_REJECTED", "COUNTERPART_UNAVAILABLE", "ASSOCIATION_REJECTED", "UNCHECKED",
)
_CHECK_DIMENSIONS = ("relevance", "scope", "provenance", "uncertainty", "perspective")


@dataclass
class ConsultationResult:
    """Producer: the consultation runtime. Consumer: the originating
    specialty (the result always returns there) and the ledger."""

    case_id: str
    invocation_id: str
    edge_id: str
    edge_version: int
    evidence_refs: list[str] = field(default_factory=list)
    trace_refs: list[str] = field(default_factory=list)
    claims: list[dict[str, Any]] = field(default_factory=list)
    conflicting_pairs: list[dict[str, Any]] = field(default_factory=list)
    uncertainty: list[str] = field(default_factory=list)
    disposition: str = "HOLD"
    return_specialty: str = ""
    checks: dict[str, bool] = field(default_factory=dict)
    rejected_inputs: list[str] = field(default_factory=list)
    schema_version: str = "consultation-result/1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "case_id": self.case_id,
            "invocation_id": self.invocation_id,
            "edge_id": self.edge_id,
            "edge_version": self.edge_version,
            "evidence_refs": list(self.evidence_refs),
            "trace_refs": list(self.trace_refs),
            "claims": json.loads(json.dumps(self.claims, sort_keys=True)),
            "conflicting_pairs": json.loads(json.dumps(self.conflicting_pairs, sort_keys=True)),
            "uncertainty": list(self.uncertainty),
            "disposition": self.disposition,
            "return_specialty": self.return_specialty,
            "checks": dict(self.checks),
            "rejected_inputs": list(self.rejected_inputs),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConsultationResult":
        if data.get("schema_version") != "consultation-result/1.0":
            raise ValidationError(
                f"unsupported consultation-result version: {data.get('schema_version')!r}", "VERSION"
            )
        return cls(**{k: v for k, v in data.items() if k != "schema_version"})

    def validate(self) -> None:
        _require(bool(self.case_id and self.invocation_id), "case_id and invocation_id are required", "IDS")
        _require(self.disposition in _RESULT_DISPOSITIONS,
                 f"unknown disposition: {self.disposition!r}", "DISPOSITION")
        _require(self.return_specialty in _KNOWN_SPECIALTIES,
                 f"unknown return specialty: {self.return_specialty!r}", "RETURN_SPECIALTY")
        _require(set(self.checks) == set(_CHECK_DIMENSIONS),
                 "checks must cover relevance, scope, provenance, uncertainty, perspective", "CHECKS")
        _require(all(type(v) is bool for v in self.checks.values()),
                 "checks must be boolean", "CHECKS")
        if self.disposition == "CONFLICT_PRESERVED":
            _require(len(self.conflicting_pairs) > 0,
                     "CONFLICT_PRESERVED requires at least one conflicting pair", "CONFLICTS")


# ---------------------------------------------------------------------------
# 5. InvocationEvent
# ---------------------------------------------------------------------------

@dataclass
class InvocationEvent:
    """One append-only attempt record. Producer: the stage that ran.
    Consumer: the ledger, SoSoContinuity and the replay projection."""

    seq: int
    case_revision: int
    invocation_id: str
    attempt_id: str
    slot_id: str
    selected: str
    input_ref: str
    output_ref: str
    disposition: str
    parent_id: str | None = None
    predecessor_id: str | None = None
    registry_version: str = "42.1"
    rejected_alternatives: list[dict[str, Any]] = field(default_factory=list)
    timing: dict[str, int] = field(default_factory=dict)
    schema_version: str = "invocation-event/1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "seq": self.seq,
            "case_revision": self.case_revision,
            "invocation_id": self.invocation_id,
            "attempt_id": self.attempt_id,
            "parent_id": self.parent_id,
            "predecessor_id": self.predecessor_id,
            "slot_id": self.slot_id,
            "registry_version": self.registry_version,
            "selected": self.selected,
            "rejected_alternatives": json.loads(json.dumps(self.rejected_alternatives, sort_keys=True)),
            "input_ref": self.input_ref,
            "output_ref": self.output_ref,
            "disposition": self.disposition,
            "timing": dict(self.timing),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InvocationEvent":
        if data.get("schema_version") != "invocation-event/1.0":
            raise ValidationError(
                f"unsupported invocation-event version: {data.get('schema_version')!r}", "VERSION"
            )
        return cls(**{k: v for k, v in data.items() if k != "schema_version"})

    def validate(self) -> None:
        _require(type(self.seq) is int and self.seq >= 1, "seq must be a positive integer", "SEQ")
        _require(type(self.case_revision) is int and self.case_revision >= 0,
                 "case_revision must be a non-negative integer", "CASE_REVISION")
        _require(bool(self.invocation_id and self.attempt_id), "invocation_id and attempt_id are required", "IDS")
        _require(bool(self.slot_id), "slot_id is required", "SLOT")
        _require(bool(self.input_ref and self.output_ref), "input_ref and output_ref are required", "REFS")
        _require(bool(self.disposition), "disposition is required", "DISPOSITION")


# ---------------------------------------------------------------------------
# 6. ResolutionRecord
# ---------------------------------------------------------------------------

@dataclass
class ResolutionRecord:
    """A pending requirement and its release condition. Producer: the
    investigation (OpeningSequence / a stage that needs evidence).
    Consumer: ReadingMatcher and the reconciliation step."""

    request_id: str
    case_revision: int
    required_feature: str
    scope_predicate: str = ""
    time_predicate: str = ""
    units_predicate: str = ""
    release_condition: str = ""
    supporting_evidence: list[str] = field(default_factory=list)
    disposition: str = "PENDING"
    applied_observation_ids: list[str] = field(default_factory=list)
    schema_version: str = "resolution-record/1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "request_id": self.request_id,
            "case_revision": self.case_revision,
            "required_feature": self.required_feature,
            "scope_predicate": self.scope_predicate,
            "time_predicate": self.time_predicate,
            "units_predicate": self.units_predicate,
            "release_condition": self.release_condition,
            "supporting_evidence": list(self.supporting_evidence),
            "disposition": self.disposition,
            "applied_observation_ids": list(self.applied_observation_ids),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResolutionRecord":
        if data.get("schema_version") != "resolution-record/1.0":
            raise ValidationError(
                f"unsupported resolution-record version: {data.get('schema_version')!r}", "VERSION"
            )
        return cls(**{k: v for k, v in data.items() if k != "schema_version"})

    def validate(self) -> None:
        _require(bool(self.request_id and isinstance(self.request_id, str)), "request_id is required", "REQUEST_ID")
        _require(type(self.case_revision) is int and self.case_revision >= 0,
                 "case_revision must be a non-negative integer", "CASE_REVISION")
        _require(bool(self.required_feature), "required_feature is required", "FEATURE")
        _require(self.disposition in ("PENDING", "RELEASED", "STALE", "UNRESOLVED"),
                 f"unknown disposition: {self.disposition!r}", "DISPOSITION")

    def apply_observation(self, observation: dict[str, Any]) -> dict[str, Any]:
        """Apply one observation to this pending requirement.

        Outcomes: RELEASED (valid, conclusive, matching feature/revision/
        evidence), DUPLICATE (already applied), WRONG_FEATURE, STALE (wrong
        case revision), MISSING_EVIDENCE, INCONCLUSIVE (valid but not
        conclusive — the requirement stays pending). Only RELEASED mutates
        the record's disposition; every other outcome preserves the pending
        requirement on the record.
        """
        obs_id = observation.get("observation_id")
        if obs_id is not None and obs_id in self.applied_observation_ids:
            return {"request_id": self.request_id, "outcome": "DUPLICATE",
                    "disposition": self.disposition, "observation_id": obs_id}
        if observation.get("feature") != self.required_feature:
            return {"request_id": self.request_id, "outcome": "WRONG_FEATURE",
                    "disposition": self.disposition,
                    "expected_feature": self.required_feature,
                    "observed_feature": observation.get("feature")}
        if observation.get("case_revision") != self.case_revision:
            return {"request_id": self.request_id, "outcome": "STALE",
                    "disposition": self.disposition,
                    "expected_revision": self.case_revision,
                    "observed_revision": observation.get("case_revision")}
        source_id = observation.get("source_id")
        if not source_id or (self.supporting_evidence and source_id not in self.supporting_evidence):
            return {"request_id": self.request_id, "outcome": "MISSING_EVIDENCE",
                    "disposition": self.disposition, "source_id": source_id}
        if obs_id is not None:
            self.applied_observation_ids.append(obs_id)
        if not observation.get("conclusive", False):
            return {"request_id": self.request_id, "outcome": "INCONCLUSIVE",
                    "disposition": self.disposition, "observation_id": obs_id}
        self.disposition = "RELEASED"
        if source_id not in self.supporting_evidence:
            self.supporting_evidence.append(source_id)
        return {"request_id": self.request_id, "outcome": "RELEASED",
                "disposition": self.disposition, "observation_id": obs_id,
                "value": observation.get("value")}


# ---------------------------------------------------------------------------
# 7. CoherenceReview
# ---------------------------------------------------------------------------

def _expected_conflicts(snapshot: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    by_key: dict[str, list[dict[str, Any]]] = {}
    for sid, rec in snapshot.items():
        by_key.setdefault(rec.get("key"), []).append({"source_id": sid, **rec})
    conflicts = []
    for key, recs in by_key.items():
        values = {r.get("value") for r in recs}
        if len(values) > 1:
            conflicts.append({
                "key": key,
                "source_ids": sorted(r["source_id"] for r in recs),
                "propositions": sorted(f"{key}={r.get('value')}" for r in recs),
            })
    return conflicts


def _normalise_conflict_pairs(conflict_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pairs = []
    for rec in conflict_records or []:
        if "records" in rec:
            inner = rec["records"]
            key = rec.get("key")
            pairs.append({
                "key": key,
                "source_ids": sorted(r["source_id"] for r in inner),
                "propositions": sorted(f"{key}={r.get('value')}" for r in inner),
            })
        else:
            pairs.append({
                "key": rec.get("key"),
                "source_ids": sorted(rec.get("source_ids", [])),
                "propositions": sorted(rec.get("propositions", [])),
            })
    return pairs


@dataclass
class CoherenceReview:
    """Producer: the independent reviewer (U33 slot). Consumer: the
    consultation runtime, which turns a failed review into a HOLD."""

    origin_specialty: str
    target_specialty: str
    reviewer: str
    verified_refs: list[str] = field(default_factory=list)
    perspective_decision: str = ""
    scope_decision: str = ""
    retained_conflicts: list[dict[str, Any]] = field(default_factory=list)
    unresolved_items: list[str] = field(default_factory=list)
    result: str = "HOLD"
    reason: str = ""
    schema_version: str = "coherence-review/1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "origin_specialty": self.origin_specialty,
            "target_specialty": self.target_specialty,
            "reviewer": self.reviewer,
            "verified_refs": list(self.verified_refs),
            "perspective_decision": self.perspective_decision,
            "scope_decision": self.scope_decision,
            "retained_conflicts": json.loads(json.dumps(self.retained_conflicts, sort_keys=True)),
            "unresolved_items": list(self.unresolved_items),
            "result": self.result,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CoherenceReview":
        if data.get("schema_version") != "coherence-review/1.0":
            raise ValidationError(
                f"unsupported coherence-review version: {data.get('schema_version')!r}", "VERSION"
            )
        return cls(**{k: v for k, v in data.items() if k != "schema_version"})

    def validate(self) -> None:
        _require(self.origin_specialty in _KNOWN_SPECIALTIES, f"unknown origin: {self.origin_specialty!r}", "ORIGIN")
        _require(self.target_specialty in _KNOWN_SPECIALTIES, f"unknown target: {self.target_specialty!r}", "TARGET")
        _require(bool(self.reviewer), "reviewer identity/slot is required", "REVIEWER")
        _require(self.result in ("COHERENT", "CONFLICT_PRESERVED", "UNGROUNDED",
                                 "PROVENANCE_LOST", "PERSPECTIVE_DRIFT", "HOLD"),
                 f"unknown result: {self.result!r}", "RESULT")

    @classmethod
    def review_specialist_output(
        cls, origin_specialty: str, target_specialty: str, reviewer: str,
        specialist_output: dict[str, Any], evidence_snapshot: dict[str, dict[str, Any]],
    ) -> "CoherenceReview":
        """Re-check specialist output against the ORIGINAL evidence snapshot
        — never against the specialist's own asserted status. Citations must
        resolve in the snapshot; retained conflicts must match the snapshot's
        exact source pairs and propositions; the perspective tag must be the
        bounded tag for this origin/target pair."""
        citations = list(specialist_output.get("citations", []))
        verified = [c for c in citations if c in evidence_snapshot]
        grounded = bool(citations) and len(verified) == len(citations)
        expected = _expected_conflicts(evidence_snapshot)
        retained = _normalise_conflict_pairs(specialist_output.get("conflict_records", []))
        provenance_intact = (
            sorted(expected, key=lambda p: p["key"]) == sorted(retained, key=lambda p: p["key"])
            if expected else not retained
        )
        expected_tag = {
            ("Legal", "Medical"): "medical_bounded_for_legal",
            ("Medical", "Legal"): "legal_bounded_for_medical",
        }.get((origin_specialty, target_specialty), "")
        tag = specialist_output.get("perspective_tag", "")
        perspective_ok = tag in (expected_tag, "medical_native_clinical", "legal_native_litigation") \
            if specialist_output.get("status") in ("NATIVE_CLINICAL", "NATIVE_LEGAL") else tag == expected_tag
        if specialist_output.get("status") == "UNSUPPORTED":
            perspective_ok = tag in ("medical_only", "legal_only")
        unresolved = []
        if not grounded:
            unresolved.append("ungrounded_citations")
        if expected and not provenance_intact:
            unresolved.append("conflict_provenance")
        if not perspective_ok:
            unresolved.append("perspective")
        if not verified and not expected:
            unresolved.append("no_verified_evidence")
        if not grounded or not verified:
            result, reason = "UNGROUNDED", "citations do not resolve against the original evidence snapshot"
        elif expected and not provenance_intact:
            result, reason = "PROVENANCE_LOST", "retained conflict pairs do not match the snapshot exactly"
        elif not perspective_ok:
            result, reason = "PERSPECTIVE_DRIFT", f"perspective tag {tag!r} is not the bounded tag for {origin_specialty}->{target_specialty}"
        elif expected:
            result, reason = "CONFLICT_PRESERVED", "conflicts retained exactly; uncertainty preserved"
        else:
            result, reason = "COHERENT", "citations grounded, no conflicts, perspective bounded"
        return cls(
            origin_specialty=origin_specialty,
            target_specialty=target_specialty,
            reviewer=reviewer,
            verified_refs=verified,
            perspective_decision="preserved" if perspective_ok else "drift",
            scope_decision="bounded" if perspective_ok else "unbounded",
            retained_conflicts=retained,
            unresolved_items=unresolved,
            result=result,
            reason=reason,
        )


# ---------------------------------------------------------------------------
# Phase A — Self-Aware Cognitive Map (passive replay projection)
# ---------------------------------------------------------------------------

@dataclass
class CognitiveMap:
    """Passive replay projection over committed events. No new slot IDs.
    Producer: InvestigationRecorder / replay(). Consumer: OpeningSequence,
    ClosingReview, reconciliation."""

    case_id: str
    goal: str
    evidence: list[str] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    unknowns: list[dict[str, Any]] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)
    selected_branch: str = ""
    disposition: str = ""
    resume_point: str = ""
    schema_version: str = "cognitive-map/1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "case_id": self.case_id,
            "goal": self.goal,
            "evidence": list(self.evidence),
            "conflicts": json.loads(json.dumps(self.conflicts, sort_keys=True)),
            "unknowns": json.loads(json.dumps(self.unknowns, sort_keys=True)),
            "alternatives": list(self.alternatives),
            "selected_branch": self.selected_branch,
            "disposition": self.disposition,
            "resume_point": self.resume_point,
        }

    @classmethod
    def from_events(cls, case_id: str, goal: str, events: list[InvocationEvent]) -> "CognitiveMap":
        evidence: list[str] = []
        for ev in events:
            for ref in (ev.input_ref, ev.output_ref):
                if ref and ref not in evidence:
                    evidence.append(ref)
        conflicts = [
            {"slot_id": ev.slot_id, "output_ref": ev.output_ref}
            for ev in events if ev.disposition == "CONFLICT_PRESERVED"
        ]
        unknowns = [
            {"alternative": alt.get("alternative"), "reason": alt.get("reason")}
            for ev in events for alt in ev.rejected_alternatives
        ]
        alternatives = sorted({ev.selected for ev in events} |
                              {a.get("alternative") for ev in events for a in ev.rejected_alternatives if a.get("alternative")})
        last = events[-1] if events else None
        return cls(
            case_id=case_id,
            goal=goal,
            evidence=sorted(evidence),
            conflicts=conflicts,
            unknowns=unknowns,
            alternatives=alternatives,
            selected_branch=last.selected if last else "",
            disposition=last.disposition if last else "",
            resume_point=unknowns[0]["alternative"] if unknowns else ("complete" if last else "start"),
        )


class InvestigationRecorder:
    """Named responsibility: append-only recording of committed events."""

    def __init__(self, case_id: str, goal: str) -> None:
        self.case_id = case_id
        self.goal = goal
        self._events: list[InvocationEvent] = []

    def record(self, event: InvocationEvent) -> InvocationEvent:
        event.validate()
        self._events.append(event)
        return event

    @property
    def events(self) -> list[InvocationEvent]:
        return list(self._events)

    def build_map(self) -> CognitiveMap:
        return CognitiveMap.from_events(self.case_id, self.goal, self._events)


class RelationshipMapper:
    """Named responsibility: map evidence references to derived claims.

    Cognitive Integration 005 repair: evidence-reference presence alone does NOT
    establish semantic support. Use evaluate_claim_support() (or pass evidence
    record dicts) for semantic verification; bare reference lists retain explicit
    semantic_support_verified=False and advisory=True markers.
    """

    @staticmethod
    def evaluate_claim_support(
        evidence_records: dict[str, dict[str, Any]],
        claims: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Semantically evaluate claims against verified evidence records."""
        relations: list[dict[str, Any]] = []
        for claim in claims:
            expected_feature = claim.get("feature")
            expected_value = claim.get("expected_value")
            expected_entity = claim.get("entity")
            for ref in claim.get("source_refs", []):
                rec = evidence_records.get(ref)
                if rec is None:
                    relations.append({
                        "evidence_ref": ref,
                        "claim": claim.get("claim"),
                        "relation": "UNGROUNDED",
                        "semantic_support_verified": False,
                        "advisory": True,
                        "reason": "missing_evidence_record",
                    })
                    continue
                is_verified = (
                    rec.get("verified") is True
                    or rec.get("verification_status") == "VERIFIED"
                )
                if not is_verified:
                    relations.append({
                        "evidence_ref": ref,
                        "claim": claim.get("claim"),
                        "relation": "UNVERIFIED_REF",
                        "semantic_support_verified": False,
                        "advisory": True,
                        "reason": "evidence_provenance_unverified",
                    })
                    continue
                if expected_entity is not None and rec.get("entity") != expected_entity:
                    relations.append({
                        "evidence_ref": ref,
                        "claim": claim.get("claim"),
                        "relation": "REFERENCED_ONLY",
                        "semantic_support_verified": False,
                        "advisory": True,
                        "reason": f"entity_mismatch:{rec.get('entity')}!={expected_entity}",
                    })
                    continue
                if expected_feature is not None and rec.get("feature") == expected_feature and expected_value is not None:
                    if rec.get("value") == expected_value:
                        relations.append({
                            "evidence_ref": ref,
                            "claim": claim.get("claim"),
                            "relation": "SUPPORTS",
                            "semantic_support_verified": True,
                            "advisory": True,
                            "reason": "verified_semantic_match",
                        })
                    else:
                        relations.append({
                            "evidence_ref": ref,
                            "claim": claim.get("claim"),
                            "relation": "CONTRADICTS",
                            "semantic_support_verified": False,
                            "advisory": True,
                            "reason": f"value_conflict:{rec.get('value')}!={expected_value}",
                        })
                else:
                    # Reference exists and is verified, but no semantic predicate matched
                    relations.append({
                        "evidence_ref": ref,
                        "claim": claim.get("claim"),
                        "relation": "REFERENCED_ONLY",
                        "semantic_support_verified": False,
                        "advisory": True,
                        "reason": "reference_presence_not_semantic_support",
                    })
        return relations

    @staticmethod
    def map_relationships(
        evidence: list[str] | dict[str, dict[str, Any]],
        claims: list[dict[str, Any]],
        *,
        strict_semantic: bool = False,
    ) -> list[dict[str, Any]]:
        if isinstance(evidence, dict):
            return RelationshipMapper.evaluate_claim_support(evidence, claims)
        relations = []
        for claim in claims:
            for ref in claim.get("source_refs", []):
                present = ref in evidence
                if strict_semantic:
                    rel = "REFERENCED_ONLY" if present else "UNGROUNDED"
                else:
                    # Legacy bare-list compatibility; explicitly flag unverified semantic support
                    rel = "SUPPORTS" if present else "UNGROUNDED"
                relations.append({
                    "evidence_ref": ref,
                    "claim": claim.get("claim"),
                    "relation": rel,
                    "semantic_support_verified": False,
                    "reference_presence_only": present,
                    "advisory": True,
                })
        return relations


class OpeningSequence:
    """Named responsibility: opening checks — task, scope, evidence,
    provenance, conflicts, unknowns and the starting route."""

    @staticmethod
    def _assess_provenance(evidence_snapshot: dict[str, Any]) -> dict[str, Any]:
        """Never treat a nonempty snapshot dict as VERIFIED without explicit provenance."""
        if not evidence_snapshot:
            return {"status": "UNVERIFIED", "verified_refs": [], "unverified_refs": []}
        verified_refs: list[str] = []
        unverified_refs: list[str] = []
        for ref, val in sorted(evidence_snapshot.items()):
            if isinstance(val, dict) and (
                val.get("verified") is True or val.get("verification_status") == "VERIFIED"
            ) and bool(val.get("source_id") or val.get("origin")):
                verified_refs.append(ref)
            else:
                unverified_refs.append(ref)
        status = "VERIFIED" if (verified_refs and not unverified_refs) else (
            "PARTIALLY_VERIFIED" if verified_refs else "UNVERIFIED"
        )
        return {
            "status": status,
            "verified_refs": verified_refs,
            "unverified_refs": unverified_refs,
        }

    @staticmethod
    def check(case_id: str, goal: str, scope: list[str], evidence_snapshot: dict[str, Any],
              conflicts: list[dict[str, Any]], unknowns: list[str],
              starting_route: str) -> dict[str, Any]:
        return {
            "case_id": case_id,
            "task": {"status": "READY" if goal else "MISSING_GOAL", "goal": goal},
            "scope": {"status": "BOUNDED" if scope else "UNBOUNDED", "scope": list(scope)},
            "evidence": {"status": "PRESENT" if evidence_snapshot else "MISSING",
                         "refs": sorted(evidence_snapshot)},
            "provenance": OpeningSequence._assess_provenance(evidence_snapshot),
            "conflicts": {"status": "PRESENT" if conflicts else "NONE", "count": len(conflicts)},
            "unknowns": {"status": "OPEN" if unknowns else "NONE", "items": list(unknowns)},
            "starting_route": {"status": "SELECTED" if starting_route else "UNDECIDED",
                               "route": starting_route},
        }


class ClosingReview:
    """Named responsibility: closing review of a replayed map."""

    @staticmethod
    def review(cognitive_map: CognitiveMap) -> dict[str, Any]:
        return {
            "case_id": cognitive_map.case_id,
            "resolved": [a for a in cognitive_map.alternatives if a == cognitive_map.selected_branch],
            "unresolved": [u["alternative"] for u in cognitive_map.unknowns],
            "disposition": cognitive_map.disposition,
            "resume_point": cognitive_map.resume_point,
            "evidence_count": len(cognitive_map.evidence),
            "conflict_count": len(cognitive_map.conflicts),
        }


def replay(events: list[InvocationEvent], case_id: str, goal: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Reconstruct the map and its causal graph from committed events.
    Pure: it does not mutate the events or the case. Returns
    (map_dict, causal_graph) where the graph links each event's predecessor
    output to the event's own output."""
    case_hash_before = _digest([ev.to_dict() for ev in events])
    cognitive_map = CognitiveMap.from_events(case_id, goal, events)
    graph = [
        {"from": ev.predecessor_id or ev.input_ref, "to": ev.output_ref, "slot_id": ev.slot_id,
         "invocation_id": ev.invocation_id, "seq": ev.seq}
        for ev in events
    ]
    case_hash_after = _digest([ev.to_dict() for ev in events])
    assert case_hash_before == case_hash_after, "replay mutated the case"
    return cognitive_map.to_dict(), graph


# ---------------------------------------------------------------------------
# Phase B — advisory suggestions, matching, reconciliation
# ---------------------------------------------------------------------------

@dataclass
class RouteAdvisor:
    """Advisory route suggestions. Suggestions never select a route;
    selection stays under a governed task."""

    registry_version: str = "42.1"
    suggestions: list[dict[str, Any]] = field(default_factory=list)

    def suggest_routes(self, case_id: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Record one suggestion per considered candidate. Each candidate:
        {slot_id, eligible, reason, expected_effect}. Returns the recorded
        suggestions (advisory only)."""
        made = []
        for cand in candidates:
            suggestion = {
                "suggestion_id": f"{case_id}:suggest:{len(self.suggestions) + 1}",
                "case_id": case_id,
                "slot_id": cand["slot_id"],
                "eligible": bool(cand.get("eligible", False)),
                "reason": cand.get("reason", ""),
                "expected_effect": cand.get("expected_effect", ""),
                "observed_effect": None,
                "disposition": "CONSIDERED",
                "advisory": True,
                "registry_version": self.registry_version,
            }
            self.suggestions.append(suggestion)
            made.append(suggestion)
        return made

    def review_outcome(self, suggestion_id: str, observed_effect: str, disposition: str) -> dict[str, Any]:
        """Record the observed effect of a suggestion that was followed."""
        for suggestion in self.suggestions:
            if suggestion["suggestion_id"] == suggestion_id:
                suggestion["observed_effect"] = observed_effect
                suggestion["disposition"] = disposition
                return suggestion
        raise KeyError(f"Unknown suggestion: {suggestion_id!r}")


class ReadingMatcher:
    """Correlate one pending ResolutionRecord to a qualifying observation."""

    @staticmethod
    def match_pending_request(record: ResolutionRecord,
                              observations: list[dict[str, Any]]) -> dict[str, Any] | None:
        for obs in observations:
            if obs.get("feature") != record.required_feature:
                continue
            if obs.get("case_revision") != record.case_revision:
                continue
            source_id = obs.get("source_id")
            if not source_id:
                continue
            if record.supporting_evidence and source_id not in record.supporting_evidence:
                continue
            return {"request_id": record.request_id, "observation": obs,
                    "outcome": "RELEASED" if obs.get("conclusive") else "INCONCLUSIVE"}
        return None


@dataclass
class InvestigationReconciliation:
    """Measure what changed between two replayed maps."""

    @staticmethod
    def reconcile(before: CognitiveMap, after: CognitiveMap,
                  observations: list[dict[str, Any]]) -> dict[str, Any]:
        before_unknowns = {u.get("alternative") for u in before.unknowns}
        after_unknowns = {u.get("alternative") for u in after.unknowns}
        return {
            "resolved_unknowns": sorted(before_unknowns - after_unknowns),
            "new_unknowns": sorted(after_unknowns - before_unknowns),
            "new_evidence": sorted(set(after.evidence) - set(before.evidence)),
            "disposition_change": (
                {"from": before.disposition, "to": after.disposition}
                if before.disposition != after.disposition else None
            ),
            "unresolved_remaining": sorted(after_unknowns),
            "observations_applied": len(observations),
        }


@dataclass
class OutcomeReview:
    """Review the outcome of an investigation against its opening state."""

    @staticmethod
    def review(opening: dict[str, Any], closing: dict[str, Any],
               reconciliation: dict[str, Any]) -> dict[str, Any]:
        return {
            "goal": opening["task"]["goal"],
            "disposition": closing["disposition"],
            "resolved_unknowns": reconciliation["resolved_unknowns"],
            "unresolved_remaining": reconciliation["unresolved_remaining"],
            "new_evidence_count": len(reconciliation["new_evidence"]),
            "disposition_changed": reconciliation["disposition_change"] is not None,
            "resume_point": closing["resume_point"],
        }
