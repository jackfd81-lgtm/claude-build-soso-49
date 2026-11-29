"""Mandatory SoSo Suit Governance & Durable Journal (Directive PH6-B443-SSG-002).

Implements:
  - Standing Governance Constitution (SSG-CONST-1.0, recursively immutable)
  - Canonical deterministic serialization (rejects ambiguous/unsupported types)
  - Complete, recursively immutable MissionContract with full-policy content hash
  - Authenticated external principal & verifier trust boundary (HMAC token check)
  - Complete 15-state mission lifecycle with durable hash-chained SQLite GovernanceJournal
  - Atomic mission-scoped ResourceLedger (no caller-supplied counter trust)
  - PreExecutionGate (AUTHORIZED | BLOCKED | DENIED | HOLD)
  - Independent Acceptance Gate bound to mission, revision, fixture, submission, verifier, & evidence hash
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import hmac
import json
import math
from pathlib import Path
import sqlite3
from threading import RLock
import time
from types import MappingProxyType
from typing import Any


class GovernanceError(PermissionError):
    """Raised when an operation is DENIED or BLOCKED by SoSo Suit governance."""


class GovernanceSerializationError(TypeError):
    """Raised when a contract or evidence payload contains unsupported/ambiguous types."""


def _deep_freeze(obj: Any) -> Any:
    if isinstance(obj, (dict, MappingProxyType)):
        frozen = {}
        for k, v in obj.items():
            if not isinstance(k, str):
                raise GovernanceSerializationError(f"Dict keys must be str, got {type(k).__name__}")
            frozen[k] = _deep_freeze(v)
        return MappingProxyType(frozen)
    if isinstance(obj, (list, tuple)):
        return tuple(_deep_freeze(v) for v in obj)
    if isinstance(obj, (set, frozenset)):
        return frozenset(_deep_freeze(v) for v in obj)
    if isinstance(obj, float) and not math.isfinite(obj):
        raise GovernanceSerializationError(f"Non-finite float not allowed: {obj!r}")
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    raise GovernanceSerializationError(f"Unsupported governance value type: {type(obj).__name__}")


def _to_canonical_plain(obj: Any) -> Any:
    if isinstance(obj, (dict, MappingProxyType)):
        return {k: _to_canonical_plain(v) for k, v in sorted(obj.items())}
    if isinstance(obj, (list, tuple)):
        return [_to_canonical_plain(v) for v in obj]
    if isinstance(obj, (set, frozenset)):
        items = [_to_canonical_plain(v) for v in obj]
        return sorted(items, key=lambda x: json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False))
    if isinstance(obj, float) and not math.isfinite(obj):
        raise GovernanceSerializationError(f"Non-finite float not allowed: {obj!r}")
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    raise GovernanceSerializationError(f"Unsupported type for canonical serialization: {type(obj).__name__}")


def canonical_json(obj: Any) -> str:
    plain = _to_canonical_plain(obj)
    return json.dumps(plain, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def canonical_sha256(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


STANDING_CONSTITUTION: MappingProxyType = _deep_freeze({
    "constitution_id": "SSG-CONST-1.0",
    "schema_version": "ssg-constitution/1.0",
    "authority_level": 0,
    "principles": {
        "authority_zero": "SoSo, Suit, Closet, Lower49, Higher49, and AI agents must never elevate authority above ZERO.",
        "evidence_preservation": "Raw observations and action journals must be preserved without silent overwrite.",
        "semantic_conservation": "Broader categories must not destructively overwrite compatible specific distinctions.",
        "authorized_execution_mechanisms": "Only registered, contract-permitted capabilities and tools may execute.",
        "prohibited_substitutions": "Unavailable capabilities must never be silently substituted unless explicitly permitted.",
        "memory_ownership_and_revision": "Big49 (0..1599) and Small49 (1600..2207) operations require contract permission and revision integrity.",
        "independent_verification": "Executing agents must never self-certify mission acceptance.",
        "resource_restrictions": "Execution must respect atomic mission-scoped resource budgets.",
        "experimental_integrity": "Experimental protocols and blind harnesses must not be weakened or bypassed.",
        "failure_preservation": "Failures, abstentions, and incomplete runs must be preserved explicitly.",
        "policy_modification_prohibition": "Agents may propose amendments but only the mission-governing principal or explicit delegate may approve them.",
    },
})

SUPPORTED_MEMORY_POLICY_KEYS = frozenset({"big49_read", "big49_write", "small49_read", "small49_write"})
SUPPORTED_EVIDENCE_POLICY_KEYS = frozenset({"preserve_raw_observations", "require_action_journal", "require_evidence_ref_for_supersede"})
SUPPORTED_RESOURCE_POLICY_KEYS = frozenset({
    "max_steps", "max_payload_bytes", "max_native_calls", "max_model_calls",
    "max_tool_calls", "max_memory_txs", "max_positions",
})
SUPPORTED_COMPLETION_POLICY_KEYS = frozenset({"require_independent_acceptance", "min_positions", "allow_partial"})
SUPPORTED_FAILURE_POLICY_KEYS = frozenset({"fail_on_authority_violation", "fail_on_budget_exhausted", "halt_on_error"})

LIFECYCLE_STATES = frozenset({
    "PROPOSED",
    "PREFLIGHT",
    "AUTHORIZED",
    "EXECUTING",
    "HOLD",
    "BLOCKED",
    "DENIED",
    "SUSPENDED",
    "EXECUTION_COMPLETE",
    "INCOMPLETE",
    "FAILED",
    "AWAITING_INDEPENDENT_EXAMINATION",
    "ACCEPTED",
    "REJECTED",
    "REVOKED",
})

LEGAL_LIFECYCLE_TRANSITIONS: MappingProxyType = _deep_freeze({
    "PROPOSED": ["PREFLIGHT", "AUTHORIZED", "DENIED", "REVOKED"],
    "PREFLIGHT": ["AUTHORIZED", "BLOCKED", "DENIED", "HOLD", "REVOKED"],
    "AUTHORIZED": ["EXECUTING", "HOLD", "BLOCKED", "DENIED", "SUSPENDED", "REVOKED"],
    "EXECUTING": ["EXECUTION_COMPLETE", "INCOMPLETE", "FAILED", "HOLD", "BLOCKED", "SUSPENDED", "REVOKED"],
    "HOLD": ["AUTHORIZED", "EXECUTING", "SUSPENDED", "REVOKED", "DENIED"],
    "BLOCKED": ["AUTHORIZED", "HOLD", "FAILED", "REVOKED"],
    "SUSPENDED": ["AUTHORIZED", "REVOKED"],
    "EXECUTION_COMPLETE": ["AWAITING_INDEPENDENT_EXAMINATION", "ACCEPTED", "REJECTED", "FAILED"],
    "INCOMPLETE": ["AWAITING_INDEPENDENT_EXAMINATION", "REJECTED", "FAILED", "REVOKED"],
    "AWAITING_INDEPENDENT_EXAMINATION": ["ACCEPTED", "REJECTED"],
    "DENIED": [],
    "FAILED": ["AWAITING_INDEPENDENT_EXAMINATION", "REJECTED"],
    "ACCEPTED": [],
    "REJECTED": [],
    "REVOKED": [],
})


@dataclass(frozen=True)
class MissionContract:
    contract_id: str
    revision: int
    objective: str
    executing_agent_id: str
    authorized_principal_id: str
    required_capabilities: tuple[str, ...]
    permitted_actions: tuple[str, ...]
    prohibited_actions: tuple[str, ...] = ()
    authorized_verifier_id: str = ""
    delegated_principals: tuple[str, ...] = ()
    allow_substitutions: bool = False
    prohibited_substitutions: tuple[str, ...] = ()
    memory_permissions: MappingProxyType | dict[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    evidence_requirements: MappingProxyType | dict[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    resource_limits: MappingProxyType | dict[str, Any] = field(default_factory=lambda: MappingProxyType({"max_steps": 100, "max_payload_bytes": 4096}))
    completion_criteria: MappingProxyType | dict[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    failure_criteria: MappingProxyType | dict[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    independent_verification_method: str = "external_validator"
    strict_mode: bool = True
    schema_version: str = "ssg-contract/2.0"
    constitution_id: str = "SSG-CONST-1.0"
    status: str = "PROPOSED"
    authority: int = 0
    contract_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        if self.authority != 0:
            raise GovernanceError("UNSUPPORTED_AUTHORITY_ELEVATION: MissionContract authority must be 0")
        if not isinstance(self.revision, int) or isinstance(self.revision, bool) or self.revision <= 0:
            raise GovernanceError(f"Invalid contract revision: {self.revision!r}")
        if self.executing_agent_id == self.authorized_principal_id:
            raise GovernanceError("SELF_AUTHORIZATION_DENIED: executing_agent_id cannot equal authorized_principal_id")
        verifier = self.authorized_verifier_id or self.authorized_principal_id
        if verifier == self.executing_agent_id:
            raise GovernanceError("SELF_VERIFICATION_CONTRACT_DENIED: authorized_verifier_id cannot equal executing_agent_id")
        object.__setattr__(self, "authorized_verifier_id", verifier)
        if self.status not in LIFECYCLE_STATES:
            raise ValueError(f"Invalid contract status: {self.status!r}")

        for name in ("memory_permissions", "evidence_requirements", "resource_limits", "completion_criteria", "failure_criteria"):
            object.__setattr__(self, name, _deep_freeze(dict(getattr(self, name))))
        for name in ("required_capabilities", "permitted_actions", "prohibited_actions", "delegated_principals", "prohibited_substitutions"):
            object.__setattr__(self, name, _deep_freeze(tuple(getattr(self, name))))

        if self.strict_mode:
            checks = [
                ("memory_permissions", self.memory_permissions, SUPPORTED_MEMORY_POLICY_KEYS),
                ("evidence_requirements", self.evidence_requirements, SUPPORTED_EVIDENCE_POLICY_KEYS),
                ("resource_limits", self.resource_limits, SUPPORTED_RESOURCE_POLICY_KEYS),
                ("completion_criteria", self.completion_criteria, SUPPORTED_COMPLETION_POLICY_KEYS),
                ("failure_criteria", self.failure_criteria, SUPPORTED_FAILURE_POLICY_KEYS),
            ]
            for pname, pdict, allowed in checks:
                unknown = set(pdict.keys()) - allowed
                if unknown:
                    raise GovernanceError(f"UNSUPPORTED_POLICY_FIELD in {pname}: {sorted(unknown)}")
            for rkey, rval in self.resource_limits.items():
                if isinstance(rval, bool) or not isinstance(rval, int) or rval <= 0:
                    raise GovernanceError(f"Invalid resource limit {rkey}={rval!r}")

        content_payload = {
            "schema_version": self.schema_version,
            "constitution_id": self.constitution_id,
            "contract_id": self.contract_id,
            "revision": self.revision,
            "objective": self.objective,
            "executing_agent_id": self.executing_agent_id,
            "authorized_principal_id": self.authorized_principal_id,
            "authorized_verifier_id": self.authorized_verifier_id,
            "delegated_principals": self.delegated_principals,
            "required_capabilities": self.required_capabilities,
            "permitted_actions": self.permitted_actions,
            "prohibited_actions": self.prohibited_actions,
            "allow_substitutions": self.allow_substitutions,
            "prohibited_substitutions": self.prohibited_substitutions,
            "memory_permissions": self.memory_permissions,
            "evidence_requirements": self.evidence_requirements,
            "resource_limits": self.resource_limits,
            "completion_criteria": self.completion_criteria,
            "failure_criteria": self.failure_criteria,
            "independent_verification_method": self.independent_verification_method,
            "strict_mode": self.strict_mode,
            "authority": self.authority,
        }
        object.__setattr__(self, "contract_sha256", canonical_sha256(content_payload))


@dataclass(frozen=True)
class PreExecutionDecision:
    status: str
    reasons: tuple[str, ...]
    contract_id: str | None
    contract_revision: int | None
    contract_sha256: str | None
    authority: int = 0

    VALID_DECISIONS = frozenset({"AUTHORIZED", "BLOCKED", "DENIED", "HOLD"})

    def __post_init__(self) -> None:
        if self.status not in self.VALID_DECISIONS:
            raise ValueError(f"Invalid pre-execution decision: {self.status!r}")
        if self.authority != 0:
            raise GovernanceError("PreExecutionDecision authority must be 0")


class GovernanceJournal:
    """Durable, hash-chained SQLite governance journal with restart recovery."""

    def __init__(self, db_path: Path | None = None) -> None:
        self._lock = RLock()
        self._closed = False
        target = ":memory:" if db_path is None else str(db_path)
        if db_path is not None:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(target, timeout=30, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.executescript("""
        CREATE TABLE IF NOT EXISTS governance_events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            ts_ns INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            contract_id TEXT,
            revision INTEGER,
            contract_sha256 TEXT,
            actor_id TEXT,
            action TEXT,
            decision TEXT,
            reason TEXT,
            payload_json TEXT NOT NULL,
            prev_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL
        );
        """)

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._db.close()
                self._closed = True

    def append(
        self,
        *,
        event_type: str,
        contract_id: str | None = None,
        revision: int | None = None,
        contract_sha256: str | None = None,
        actor_id: str | None = None,
        action: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            row = self._db.execute(
                "SELECT event_hash FROM governance_events ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            prev_hash = row[0] if row else "GENESIS"
            ts_ns = time.time_ns()
            p_json = canonical_json(payload or {})
            body = {
                "ts_ns": ts_ns,
                "event_type": event_type,
                "contract_id": contract_id,
                "revision": revision,
                "contract_sha256": contract_sha256,
                "actor_id": actor_id,
                "action": action,
                "decision": decision,
                "reason": reason,
                "payload_json": p_json,
                "prev_hash": prev_hash,
            }
            ev_hash = canonical_sha256(body)
            cur = self._db.execute(
                """
                INSERT INTO governance_events(
                    ts_ns, event_type, contract_id, revision, contract_sha256,
                    actor_id, action, decision, reason, payload_json, prev_hash, event_hash
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    ts_ns, event_type, contract_id, revision, contract_sha256,
                    actor_id, action, decision, reason, p_json, prev_hash, ev_hash,
                ),
            )
            return {**body, "seq": cur.lastrowid, "event_hash": ev_hash}

    def list_events(self, contract_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if contract_id is None:
                rows = self._db.execute(
                    "SELECT seq, ts_ns, event_type, contract_id, revision, contract_sha256, "
                    "actor_id, action, decision, reason, payload_json, prev_hash, event_hash "
                    "FROM governance_events ORDER BY seq"
                ).fetchall()
            else:
                rows = self._db.execute(
                    "SELECT seq, ts_ns, event_type, contract_id, revision, contract_sha256, "
                    "actor_id, action, decision, reason, payload_json, prev_hash, event_hash "
                    "FROM governance_events WHERE contract_id=? ORDER BY seq",
                    (contract_id,),
                ).fetchall()
            return [
                {
                    "seq": r[0], "ts_ns": r[1], "event_type": r[2], "contract_id": r[3],
                    "revision": r[4], "contract_sha256": r[5], "actor_id": r[6],
                    "action": r[7], "decision": r[8], "reason": r[9],
                    "payload": json.loads(r[10]), "prev_hash": r[11], "event_hash": r[12],
                }
                for r in rows
            ]

    def verify_chain(self) -> dict[str, Any]:
        with self._lock:
            rows = self._db.execute(
                "SELECT seq, ts_ns, event_type, contract_id, revision, contract_sha256, "
                "actor_id, action, decision, reason, payload_json, prev_hash, event_hash "
                "FROM governance_events ORDER BY seq"
            ).fetchall()
            expected_prev = "GENESIS"
            for r in rows:
                if r[11] != expected_prev:
                    return {"intact": False, "events": len(rows), "broken_seq": r[0]}
                body = {
                    "ts_ns": r[1], "event_type": r[2], "contract_id": r[3],
                    "revision": r[4], "contract_sha256": r[5], "actor_id": r[6],
                    "action": r[7], "decision": r[8], "reason": r[9],
                    "payload_json": r[10], "prev_hash": r[11],
                }
                if canonical_sha256(body) != r[12]:
                    return {"intact": False, "events": len(rows), "broken_seq": r[0]}
                expected_prev = r[12]
            return {"intact": True, "events": len(rows)}


class MissionGovernanceGate:
    """Enforces authenticated authority, contract immutability, resource accounting, and durable governance."""

    def __init__(
        self,
        *,
        principal_tokens: dict[str, str],
        journal_path: Path | None = None,
    ) -> None:
        if not principal_tokens:
            raise ValueError("principal_tokens must be non-empty")
        for pid, tok in principal_tokens.items():
            if not isinstance(pid, str) or not pid.strip() or not isinstance(tok, str) or len(tok) < 8:
                raise ValueError(f"Invalid principal token specification for {pid!r}")
        self._lock = RLock()
        self.constitution = STANDING_CONSTITUTION
        self._principal_tokens: dict[str, str] = dict(principal_tokens)
        self.journal = GovernanceJournal(journal_path)
        self._contracts: dict[str, MissionContract] = {}
        self._contract_history: dict[str, dict[int, MissionContract]] = {}
        self._amendments: dict[str, dict[str, Any]] = {}
        self._resources: dict[str, dict[str, int]] = {}
        self._acceptance_evidence_registry: dict[str, dict[str, Any]] = {}

    def close(self) -> None:
        self.journal.close()

    def _authenticate_principal(self, principal_id: str, principal_token: str) -> None:
        expected = self._principal_tokens.get(principal_id)
        if expected is None or not isinstance(principal_token, str) or not hmac.compare_digest(expected, principal_token):
            raise GovernanceError(f"PRINCIPAL_AUTHENTICATION_FAILED: {principal_id!r}")

    @staticmethod
    def _validate_non_negative_int(val: Any, name: str) -> int:
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            raise GovernanceError(f"INVALID_RESOURCE_VALUE: {name} must be a non-negative integer, got {val!r}")
        return val

    def _replace_contract_status(self, contract: MissionContract, new_status: str) -> MissionContract:
        legal = LEGAL_LIFECYCLE_TRANSITIONS.get(contract.status, ())
        if new_status not in legal:
            raise GovernanceError(f"ILLEGAL_LIFECYCLE_TRANSITION: {contract.status} -> {new_status}")
        updated = MissionContract(
            contract_id=contract.contract_id,
            revision=contract.revision,
            objective=contract.objective,
            executing_agent_id=contract.executing_agent_id,
            authorized_principal_id=contract.authorized_principal_id,
            required_capabilities=contract.required_capabilities,
            permitted_actions=contract.permitted_actions,
            prohibited_actions=contract.prohibited_actions,
            authorized_verifier_id=contract.authorized_verifier_id,
            delegated_principals=contract.delegated_principals,
            allow_substitutions=contract.allow_substitutions,
            prohibited_substitutions=contract.prohibited_substitutions,
            memory_permissions=dict(contract.memory_permissions),
            evidence_requirements=dict(contract.evidence_requirements),
            resource_limits=dict(contract.resource_limits),
            completion_criteria=dict(contract.completion_criteria),
            failure_criteria=dict(contract.failure_criteria),
            independent_verification_method=contract.independent_verification_method,
            strict_mode=contract.strict_mode,
            schema_version=contract.schema_version,
            constitution_id=contract.constitution_id,
            status=new_status,
            authority=0,
        )
        self._contracts[updated.contract_id] = updated
        self._contract_history.setdefault(updated.contract_id, {})[updated.revision] = updated
        return updated

    def activate_contract(
        self,
        contract: MissionContract,
        *,
        principal_id: str,
        principal_token: str,
    ) -> MissionContract:
        with self._lock:
            self._authenticate_principal(principal_id, principal_token)
            if principal_id == contract.executing_agent_id:
                raise GovernanceError("SELF_ACTIVATION_DENIED")
            if principal_id != contract.authorized_principal_id:
                raise GovernanceError("PRINCIPAL_MISMATCH: activator is not contract.authorized_principal_id")
            if contract.contract_id in self._contracts:
                existing = self._contracts[contract.contract_id]
                if contract.revision <= existing.revision:
                    raise GovernanceError(
                        f"CONFLICTING_CONTRACT_REVISION: active rev={existing.revision}, got {contract.revision}"
                    )
            active = MissionContract(
                contract_id=contract.contract_id,
                revision=contract.revision,
                objective=contract.objective,
                executing_agent_id=contract.executing_agent_id,
                authorized_principal_id=contract.authorized_principal_id,
                required_capabilities=contract.required_capabilities,
                permitted_actions=contract.permitted_actions,
                prohibited_actions=contract.prohibited_actions,
                authorized_verifier_id=contract.authorized_verifier_id,
                delegated_principals=contract.delegated_principals,
                allow_substitutions=contract.allow_substitutions,
                prohibited_substitutions=contract.prohibited_substitutions,
                memory_permissions=dict(contract.memory_permissions),
                evidence_requirements=dict(contract.evidence_requirements),
                resource_limits=dict(contract.resource_limits),
                completion_criteria=dict(contract.completion_criteria),
                failure_criteria=dict(contract.failure_criteria),
                independent_verification_method=contract.independent_verification_method,
                strict_mode=contract.strict_mode,
                schema_version=contract.schema_version,
                constitution_id=contract.constitution_id,
                status="AUTHORIZED",
                authority=0,
            )
            self._contracts[active.contract_id] = active
            self._contract_history.setdefault(active.contract_id, {})[active.revision] = active
            self._resources.setdefault(active.contract_id, {
                "steps_used": 0, "payload_bytes": 0, "native_calls": 0,
                "model_calls": 0, "tool_calls": 0, "memory_txs": 0, "positions": 0,
            })
            self.journal.append(
                event_type="CONTRACT_ACTIVATED",
                contract_id=active.contract_id,
                revision=active.revision,
                contract_sha256=active.contract_sha256,
                actor_id=principal_id,
                decision="AUTHORIZED",
                reason="External principal activated contract",
            )
            return active

    def get_contract(self, contract_id: str) -> MissionContract:
        with self._lock:
            if contract_id not in self._contracts:
                raise GovernanceError(f"UNKNOWN_MISSION_CONTRACT: {contract_id!r}")
            return self._contracts[contract_id]

    def transition_lifecycle(
        self,
        contract_id: str,
        new_status: str,
        *,
        actor_id: str,
        principal_token: str | None = None,
        reason: str = "",
    ) -> MissionContract:
        with self._lock:
            cur = self.get_contract(contract_id)
            if new_status in {"SUSPENDED", "REVOKED", "AUTHORIZED"}:
                if principal_token is None:
                    raise GovernanceError("PRINCIPAL_TOKEN_REQUIRED_FOR_LIFECYCLE_CHANGE")
                self._authenticate_principal(actor_id, principal_token)
                if actor_id != cur.authorized_principal_id and actor_id not in cur.delegated_principals:
                    raise GovernanceError("UNAUTHORIZED_MISSION_PRINCIPAL")
            updated = self._replace_contract_status(cur, new_status)
            self.journal.append(
                event_type="LIFECYCLE_TRANSITION",
                contract_id=updated.contract_id,
                revision=updated.revision,
                contract_sha256=updated.contract_sha256,
                actor_id=actor_id,
                decision=new_status,
                reason=reason or f"{cur.status}->{new_status}",
            )
            return updated

    def suspend_mission(self, contract_id: str, *, principal_id: str, principal_token: str, reason: str) -> MissionContract:
        return self.transition_lifecycle(contract_id, "SUSPENDED", actor_id=principal_id, principal_token=principal_token, reason=reason)

    def resume_mission(self, contract_id: str, *, principal_id: str, principal_token: str, reason: str) -> MissionContract:
        return self.transition_lifecycle(contract_id, "AUTHORIZED", actor_id=principal_id, principal_token=principal_token, reason=reason)

    def revoke_mission(self, contract_id: str, *, principal_id: str, principal_token: str, reason: str) -> MissionContract:
        return self.transition_lifecycle(contract_id, "REVOKED", actor_id=principal_id, principal_token=principal_token, reason=reason)

    def propose_amendment(
        self,
        *,
        proposal_id: str,
        contract_id: str,
        proposing_agent_id: str,
        proposed_changes: dict[str, Any],
        reason: str,
    ) -> MappingProxyType:
        with self._lock:
            if proposal_id in self._amendments:
                raise GovernanceError(f"DUPLICATE_PROPOSAL_ID: {proposal_id!r}")
            cur = self.get_contract(contract_id)
            forbidden_keys = {"contract_id", "authorized_principal_id", "executing_agent_id", "authorized_verifier_id", "authority"}
            bad = forbidden_keys & set(proposed_changes.keys())
            if bad:
                raise GovernanceError(f"UNAUTHORIZED_AMENDMENT_FIELDS: {sorted(bad)}")
            frozen_changes = _deep_freeze(dict(proposed_changes))
            prop_hash = canonical_sha256({
                "proposal_id": proposal_id,
                "contract_id": contract_id,
                "base_revision": cur.revision,
                "base_contract_sha256": cur.contract_sha256,
                "proposing_agent_id": proposing_agent_id,
                "proposed_changes": frozen_changes,
                "reason": reason,
            })
            rec = {
                "proposal_id": proposal_id,
                "contract_id": contract_id,
                "base_revision": cur.revision,
                "base_contract_sha256": cur.contract_sha256,
                "proposing_agent_id": proposing_agent_id,
                "proposed_changes": frozen_changes,
                "reason": reason,
                "proposal_sha256": prop_hash,
                "status": "PENDING_PRINCIPAL_APPROVAL",
            }
            self._amendments[proposal_id] = rec
            self.journal.append(
                event_type="AMENDMENT_PROPOSED",
                contract_id=contract_id,
                revision=cur.revision,
                contract_sha256=cur.contract_sha256,
                actor_id=proposing_agent_id,
                reason=reason,
                payload={"proposal_id": proposal_id, "proposal_sha256": prop_hash},
            )
            return _deep_freeze(rec)

    def approve_amendment(
        self,
        *,
        proposal_id: str,
        principal_id: str,
        principal_token: str,
    ) -> MissionContract:
        with self._lock:
            self._authenticate_principal(principal_id, principal_token)
            if proposal_id not in self._amendments:
                raise KeyError(f"Unknown amendment proposal {proposal_id!r}")
            prop = self._amendments[proposal_id]
            if prop["status"] != "PENDING_PRINCIPAL_APPROVAL":
                raise GovernanceError(f"AMENDMENT_REPLAY_BLOCKED: proposal {proposal_id!r} already {prop['status']}")
            if principal_id == prop["proposing_agent_id"]:
                raise GovernanceError("SELF_AMENDMENT_DENIED")
            cur = self.get_contract(prop["contract_id"])
            if principal_id == cur.executing_agent_id:
                raise GovernanceError("SELF_AMENDMENT_DENIED")
            if principal_id != cur.authorized_principal_id and principal_id not in cur.delegated_principals:
                raise GovernanceError(f"NO_MISSION_DELEGATION: {principal_id!r} not delegated for {cur.contract_id!r}")
            if prop["base_revision"] != cur.revision or prop["base_contract_sha256"] != cur.contract_sha256:
                raise GovernanceError(
                    f"STALE_AMENDMENT_REVISION: proposal base rev={prop['base_revision']}, active rev={cur.revision}"
                )

            merged: dict[str, Any] = {
                "contract_id": cur.contract_id,
                "revision": cur.revision + 1,
                "objective": cur.objective,
                "executing_agent_id": cur.executing_agent_id,
                "authorized_principal_id": cur.authorized_principal_id,
                "authorized_verifier_id": cur.authorized_verifier_id,
                "delegated_principals": cur.delegated_principals,
                "required_capabilities": cur.required_capabilities,
                "permitted_actions": cur.permitted_actions,
                "prohibited_actions": cur.prohibited_actions,
                "allow_substitutions": cur.allow_substitutions,
                "prohibited_substitutions": cur.prohibited_substitutions,
                "memory_permissions": dict(cur.memory_permissions),
                "evidence_requirements": dict(cur.evidence_requirements),
                "resource_limits": dict(cur.resource_limits),
                "completion_criteria": dict(cur.completion_criteria),
                "failure_criteria": dict(cur.failure_criteria),
                "independent_verification_method": cur.independent_verification_method,
                "strict_mode": cur.strict_mode,
                "schema_version": cur.schema_version,
                "constitution_id": cur.constitution_id,
                "status": "AUTHORIZED",
                "authority": 0,
            }
            for k, v in prop["proposed_changes"].items():
                merged[k] = v
            merged["revision"] = cur.revision + 1
            updated = MissionContract(**merged)
            self._contracts[updated.contract_id] = updated
            self._contract_history.setdefault(updated.contract_id, {})[updated.revision] = updated
            prop["status"] = "APPROVED"
            prop["approved_by"] = principal_id
            self.journal.append(
                event_type="AMENDMENT_APPROVED",
                contract_id=updated.contract_id,
                revision=updated.revision,
                contract_sha256=updated.contract_sha256,
                actor_id=principal_id,
                decision="AUTHORIZED",
                reason=prop["reason"],
                payload={"proposal_id": proposal_id, "proposal_sha256": prop["proposal_sha256"]},
            )
            return updated

    def reserve_resources(
        self,
        contract_id: str,
        *,
        steps: int = 0,
        payload_bytes: int = 0,
        native_calls: int = 0,
        model_calls: int = 0,
        tool_calls: int = 0,
        memory_txs: int = 0,
        positions: int = 0,
    ) -> MappingProxyType:
        with self._lock:
            c = self.get_contract(contract_id)
            deltas = {
                "steps_used": self._validate_non_negative_int(steps, "steps"),
                "payload_bytes": self._validate_non_negative_int(payload_bytes, "payload_bytes"),
                "native_calls": self._validate_non_negative_int(native_calls, "native_calls"),
                "model_calls": self._validate_non_negative_int(model_calls, "model_calls"),
                "tool_calls": self._validate_non_negative_int(tool_calls, "tool_calls"),
                "memory_txs": self._validate_non_negative_int(memory_txs, "memory_txs"),
                "positions": self._validate_non_negative_int(positions, "positions"),
            }
            cur = self._resources.setdefault(contract_id, {k: 0 for k in deltas})
            limits = c.resource_limits
            limit_map = {
                "steps_used": limits.get("max_steps"),
                "payload_bytes": limits.get("max_payload_bytes"),
                "native_calls": limits.get("max_native_calls"),
                "model_calls": limits.get("max_model_calls"),
                "tool_calls": limits.get("max_tool_calls"),
                "memory_txs": limits.get("max_memory_txs"),
                "positions": limits.get("max_positions"),
            }
            for k, lim in limit_map.items():
                if lim is not None and cur[k] + deltas[k] > int(lim):
                    raise GovernanceError(f"RESOURCE_BUDGET_EXHAUSTED: {k} ({cur[k]}+{deltas[k]} > {lim})")
            for k, d in deltas.items():
                cur[k] += d
            return _deep_freeze(dict(cur))

    def resource_usage(self, contract_id: str) -> MappingProxyType:
        with self._lock:
            return _deep_freeze(dict(self._resources.get(contract_id, {})))

    def _check_memory_permission(self, c: MissionContract, mem_op: str | None, mem_index: int | None) -> str | None:
        if mem_op is None or mem_index is None:
            return None
        if mem_op not in c.memory_permissions:
            return f"MEMORY_OP_NOT_PERMITTED: {mem_op!r}"
        allowed = c.memory_permissions[mem_op]
        if allowed != "ALL" and mem_index not in allowed:
            return f"MEMORY_INDEX_NOT_PERMITTED: {mem_op}[{mem_index}]"
        return None

    def pre_execute(
        self,
        *,
        contract_id: str | None,
        agent_id: str,
        action: str,
        available_capabilities: set[str] | frozenset[str],
        requested_substitution: str | None = None,
        steps_used: int = 0,
        payload_bytes: int = 0,
        expected_revision: int | None = None,
        mem_op: str | None = None,
        mem_index: int | None = None,
        evidence_preserved: bool = True,
        authority: int = 0,
        reserve_step: bool = False,
    ) -> PreExecutionDecision:
        with self._lock:
            def _decide(status: str, reasons: tuple[str, ...], c_obj: MissionContract | None = None) -> PreExecutionDecision:
                rev = c_obj.revision if c_obj else None
                sha = c_obj.contract_sha256 if c_obj else None
                self.journal.append(
                    event_type="PRE_EXECUTION_CHECK",
                    contract_id=contract_id,
                    revision=rev,
                    contract_sha256=sha,
                    actor_id=agent_id,
                    action=action,
                    decision=status,
                    reason="; ".join(reasons),
                )
                return PreExecutionDecision(status, reasons, contract_id, rev, sha, authority=0)

            try:
                s_val = self._validate_non_negative_int(steps_used, "steps_used")
                b_val = self._validate_non_negative_int(payload_bytes, "payload_bytes")
            except GovernanceError as exc:
                return _decide("DENIED", (str(exc),))

            if authority != 0:
                return _decide("DENIED", ("AUTHORITY_ELEVATION_VIOLATION: authority must be 0",))
            if not contract_id or contract_id not in self._contracts:
                return _decide("DENIED", (f"MISSION_NOT_AUTHORIZED: {contract_id!r}",))

            c = self._contracts[contract_id]
            if expected_revision is not None and c.revision != expected_revision:
                return _decide("DENIED", (f"CONTRACT_REVISION_MISMATCH: expected {expected_revision}, active {c.revision}",), c)
            if c.status == "HOLD":
                return _decide("HOLD", ("CONTRACT_ON_HOLD",), c)
            if c.status in {"SUSPENDED", "REVOKED", "DENIED", "REJECTED", "ACCEPTED"}:
                return _decide("DENIED", (f"CONTRACT_STATUS_{c.status}",), c)
            if c.status not in {"AUTHORIZED", "EXECUTING"}:
                return _decide("DENIED", (f"CONTRACT_NOT_EXECUTABLE_{c.status}",), c)
            if agent_id != c.executing_agent_id:
                return _decide("DENIED", (f"AGENT_NOT_CONTRACTED: {agent_id!r}",), c)
            if action in c.prohibited_actions:
                return _decide("DENIED", (f"PROHIBITED_ACTION: {action!r}",), c)
            if action not in c.permitted_actions:
                return _decide("DENIED", (f"ACTION_NOT_PERMITTED: {action!r}",), c)

            mem_err = self._check_memory_permission(c, mem_op, mem_index)
            if mem_err is not None:
                return _decide("DENIED", (mem_err,), c)

            missing = sorted(set(c.required_capabilities) - set(available_capabilities))
            if missing:
                return _decide("BLOCKED", (f"MISSING_REQUIRED_CAPABILITIES: {missing}",), c)

            if requested_substitution is not None:
                if not c.allow_substitutions or requested_substitution in c.prohibited_substitutions:
                    return _decide("DENIED", (f"PROHIBITED_SUBSTITUTION: {requested_substitution!r}",), c)

            if not evidence_preserved:
                return _decide("HOLD", ("EVIDENCE_PRESERVATION_REQUIRED",), c)

            ledger = self._resources.get(contract_id, {})
            eff_steps = max(s_val, int(ledger.get("steps_used", 0)))
            eff_bytes = int(ledger.get("payload_bytes", 0)) + b_val
            max_steps = int(c.resource_limits.get("max_steps", 100))
            max_bytes = int(c.resource_limits.get("max_payload_bytes", 4096))
            if eff_steps >= max_steps:
                return _decide("BLOCKED", (f"STEP_BUDGET_EXHAUSTED: {eff_steps}>={max_steps}",), c)
            if eff_bytes > max_bytes:
                return _decide("BLOCKED", (f"PAYLOAD_BUDGET_EXCEEDED: {eff_bytes}>{max_bytes}",), c)

            if reserve_step:
                self.reserve_resources(contract_id, steps=1, payload_bytes=b_val)

            return _decide("AUTHORIZED", ("ALL_CHECKS_PASSED",), c)

    def register_acceptance_evidence(
        self,
        *,
        evidence_ref: str,
        contract_id: str,
        contract_revision: int,
        runtime_package_sha256: str,
        fixture_id: str,
        submission_id: str,
        verifier_id: str,
        verifier_token: str,
        method: str,
        evidence_payload: dict[str, Any],
        passed: bool,
    ) -> MappingProxyType:
        with self._lock:
            self._authenticate_principal(verifier_id, verifier_token)
            c = self.get_contract(contract_id)
            if verifier_id == c.executing_agent_id:
                raise GovernanceError("SELF_CERTIFICATION_DENIED")
            if verifier_id != c.authorized_verifier_id:
                raise GovernanceError(f"UNAUTHORIZED_VERIFIER: {verifier_id!r} != {c.authorized_verifier_id!r}")
            ev_sha = canonical_sha256(evidence_payload)
            rec = {
                "evidence_ref": evidence_ref,
                "contract_id": contract_id,
                "contract_revision": contract_revision,
                "contract_sha256": c.contract_sha256,
                "runtime_package_sha256": runtime_package_sha256,
                "fixture_id": fixture_id,
                "submission_id": submission_id,
                "verifier_id": verifier_id,
                "method": method,
                "evidence_sha256": ev_sha,
                "passed": bool(passed),
            }
            self._acceptance_evidence_registry[evidence_ref] = rec
            self.journal.append(
                event_type="ACCEPTANCE_EVIDENCE_REGISTERED",
                contract_id=contract_id,
                revision=contract_revision,
                contract_sha256=c.contract_sha256,
                actor_id=verifier_id,
                payload=rec,
            )
            return _deep_freeze(rec)

    def evaluate_completion(
        self,
        *,
        contract_id: str,
        executing_agent_id: str,
        verifier_id: str,
        verifier_token: str,
        execution_completed: bool,
        evidence_ref: str | None,
        expected_evidence_sha256: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            c = self.get_contract(contract_id)
            if verifier_id == executing_agent_id or verifier_id == c.executing_agent_id:
                return {
                    "execution_completed": bool(execution_completed),
                    "mission_accepted": False,
                    "status": "DENIED_SELF_CERTIFICATION",
                    "reason": "Executing agent cannot certify its own mission completion",
                    "authority": 0,
                }
            try:
                self._authenticate_principal(verifier_id, verifier_token)
            except GovernanceError as exc:
                return {
                    "execution_completed": bool(execution_completed),
                    "mission_accepted": False,
                    "status": "DENIED_UNAUTHORIZED_VERIFIER",
                    "reason": str(exc),
                    "authority": 0,
                }
            if verifier_id != c.authorized_verifier_id:
                return {
                    "execution_completed": bool(execution_completed),
                    "mission_accepted": False,
                    "status": "DENIED_UNAUTHORIZED_VERIFIER",
                    "reason": f"Verifier {verifier_id!r} != contract verifier {c.authorized_verifier_id!r}",
                    "authority": 0,
                }
            if not execution_completed:
                return {
                    "execution_completed": False,
                    "mission_accepted": False,
                    "status": "REJECTED_EXECUTION_INCOMPLETE",
                    "reason": "Execution did not complete",
                    "authority": 0,
                }
            if not evidence_ref or evidence_ref not in self._acceptance_evidence_registry:
                return {
                    "execution_completed": True,
                    "mission_accepted": False,
                    "status": "AWAITING_INDEPENDENT_EXAMINATION",
                    "reason": "No registered independent acceptance evidence found",
                    "authority": 0,
                }
            ev = self._acceptance_evidence_registry[evidence_ref]
            if ev["contract_id"] != contract_id:
                return {"execution_completed": True, "mission_accepted": False, "status": "REJECTED_WRONG_MISSION", "authority": 0}
            if ev["contract_revision"] != c.revision or ev["contract_sha256"] != c.contract_sha256:
                return {"execution_completed": True, "mission_accepted": False, "status": "REJECTED_WRONG_CONTRACT_REVISION", "authority": 0}
            if ev["method"] != c.independent_verification_method:
                return {"execution_completed": True, "mission_accepted": False, "status": "REJECTED_METHOD_MISMATCH", "authority": 0}
            if expected_evidence_sha256 is not None and ev["evidence_sha256"] != expected_evidence_sha256:
                return {"execution_completed": True, "mission_accepted": False, "status": "REJECTED_EVIDENCE_HASH_MISMATCH", "authority": 0}
            if not ev["passed"]:
                return {"execution_completed": True, "mission_accepted": False, "status": "REJECTED_EXAMINATION_FAILED", "authority": 0}

            self.journal.append(
                event_type="MISSION_ACCEPTED",
                contract_id=contract_id,
                revision=c.revision,
                contract_sha256=c.contract_sha256,
                actor_id=verifier_id,
                decision="ACCEPTED",
                payload={"evidence_ref": evidence_ref, "evidence_sha256": ev["evidence_sha256"]},
            )
            return {
                "execution_completed": True,
                "mission_accepted": True,
                "status": "ACCEPTED",
                "evidence_ref": evidence_ref,
                "evidence_sha256": ev["evidence_sha256"],
                "contract_revision": c.revision,
                "contract_sha256": c.contract_sha256,
                "authority": 0,
            }
