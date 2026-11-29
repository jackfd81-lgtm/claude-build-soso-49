"""SoSo Suit 4.x Agent Execution Boundary for Build 040 / 44.3.

Enforces agent identity, scoped capabilities, block-ID scope, resource limits,
child-agent capability attenuation, revocation, termination, OD-05 causal checks,
governed external action dispatch, append-only action memory, OUTCOME_UNKNOWN
interruption safety, and audit logging. Never grants PH6 Lane-1 evidence authority.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import wraps
import hashlib
import json
from pathlib import Path
import sqlite3
from threading import RLock
import time
from typing import Any, Callable
import uuid

from crampu.build030_bridge import Merged49BrainsCramAdapter, build030_suit_capability_check
from crampu.controller import AuthorizationError

EVIDENCE_STATES = frozenset({"OBSERVED", "RECORDED", "INFERRED", "UNKNOWN", "VERIFIED"})
EXECUTION_STATES = frozenset({
    "NOT_STARTED", "REQUESTED", "AUTHORIZED", "IN_PROGRESS",
    "OUTCOME_UNKNOWN", "COMPLETED", "BLOCKED", "FAILED",
})
LIFECYCLE_STAGES = frozenset({
    "REQUESTED", "AUTHORIZED", "ATTEMPTED", "OBSERVED", "COMPLETED", "VERIFIED"
})


class UncertainActionOutcomeError(AuthorizationError):
    """Raised when an interrupted external action has an unresolved outcome."""

    def __init__(self, message: str, *, action_id: str, execution_state: str = "OUTCOME_UNKNOWN") -> None:
        super().__init__(message)
        self.action_id = action_id
        self.execution_state = execution_state


def _serialized(method):
    @wraps(method)
    def run(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return run


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def _sha256_hex(obj: Any) -> str:
    return hashlib.sha256(_canonical_json(obj).encode("utf-8")).hexdigest()


class SuitActionJournal:
    """Append-only, revisioned, hash-chained Suit action evidence store.

    Preserves raw sensor observations and execution receipts independently of
    later Higher-49 interpretations, without stuffing every movement into
    Small49's 64 workspace_large addresses.
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._closed = False
        self._db = sqlite3.connect(
            self.db_path, timeout=30, check_same_thread=False, isolation_level=None
        )
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS suit_actions (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                action_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                task_id TEXT NOT NULL,
                principal TEXT NOT NULL,
                tool_id TEXT NOT NULL,
                object_id TEXT NOT NULL,
                action_type TEXT NOT NULL,
                requested_operation TEXT NOT NULL,
                authorization_ref TEXT,
                started_ns INTEGER NOT NULL,
                completed_ns INTEGER,
                observed_sensor_evidence_json TEXT NOT NULL,
                measured_values_json TEXT NOT NULL,
                execution_state TEXT NOT NULL,
                lifecycle_stage TEXT NOT NULL,
                execution_result_json TEXT NOT NULL,
                verification_result TEXT NOT NULL,
                source_refs_json TEXT NOT NULL,
                predecessor_action_id TEXT,
                idempotency_key TEXT,
                prev_hash TEXT NOT NULL,
                event_hash TEXT NOT NULL,
                UNIQUE(action_id, revision)
            );
            CREATE INDEX IF NOT EXISTS idx_suit_actions_task ON suit_actions(task_id, seq);
            CREATE INDEX IF NOT EXISTS idx_suit_actions_idem ON suit_actions(task_id, tool_id, requested_operation, idempotency_key);
            CREATE TABLE IF NOT EXISTS action_interpretations (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                action_id TEXT NOT NULL,
                source_slot TEXT NOT NULL,
                interpretation_json TEXT NOT NULL,
                authority INTEGER NOT NULL DEFAULT 0,
                created_ns INTEGER NOT NULL
            );
            """
        )

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._db.close()
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def _head_hash(self) -> str:
        row = self._db.execute("SELECT event_hash FROM suit_actions ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else "GENESIS"

    def append_record(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            action_id = str(record["action_id"])
            row_rev = self._db.execute(
                "SELECT COALESCE(MAX(revision), 0) FROM suit_actions WHERE action_id=?",
                (action_id,),
            ).fetchone()
            revision = int(row_rev[0]) + 1
            prev_hash = self._head_hash()
            body = {
                "action_id": action_id,
                "revision": revision,
                "task_id": str(record["task_id"]),
                "principal": str(record["principal"]),
                "tool_id": str(record["tool_id"]),
                "object_id": str(record["object_id"]),
                "action_type": str(record["action_type"]),
                "requested_operation": str(record["requested_operation"]),
                "authorization_ref": record.get("authorization_ref"),
                "started_ns": int(record["started_ns"]),
                "completed_ns": record.get("completed_ns"),
                "observed_sensor_evidence": record.get("observed_sensor_evidence", {}),
                "measured_values": record.get("measured_values", []),
                "execution_state": str(record["execution_state"]),
                "lifecycle_stage": str(record["lifecycle_stage"]),
                "execution_result": record.get("execution_result", {}),
                "verification_result": str(record.get("verification_result", "UNVERIFIED")),
                "source_refs": list(record.get("source_refs", [])),
                "predecessor_action_id": record.get("predecessor_action_id"),
                "idempotency_key": record.get("idempotency_key"),
                "prev_hash": prev_hash,
            }
            event_hash = _sha256_hex(body)
            self._db.execute(
                """
                INSERT INTO suit_actions (
                    action_id, revision, task_id, principal, tool_id, object_id,
                    action_type, requested_operation, authorization_ref,
                    started_ns, completed_ns, observed_sensor_evidence_json,
                    measured_values_json, execution_state, lifecycle_stage,
                    execution_result_json, verification_result, source_refs_json,
                    predecessor_action_id, idempotency_key, prev_hash, event_hash
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    body["action_id"],
                    body["revision"],
                    body["task_id"],
                    body["principal"],
                    body["tool_id"],
                    body["object_id"],
                    body["action_type"],
                    body["requested_operation"],
                    body["authorization_ref"],
                    body["started_ns"],
                    body["completed_ns"],
                    _canonical_json(body["observed_sensor_evidence"]),
                    _canonical_json(body["measured_values"]),
                    body["execution_state"],
                    body["lifecycle_stage"],
                    _canonical_json(body["execution_result"]),
                    body["verification_result"],
                    _canonical_json(body["source_refs"]),
                    body["predecessor_action_id"],
                    body["idempotency_key"],
                    prev_hash,
                    event_hash,
                ),
            )
            return {**body, "event_hash": event_hash}

    def append_interpretation(
        self, action_id: str, source_slot: str, interpretation: dict[str, Any]
    ) -> dict[str, Any]:
        with self._lock:
            now = time.time_ns()
            self._db.execute(
                "INSERT INTO action_interpretations(action_id, source_slot, interpretation_json, authority, created_ns) "
                "VALUES (?,?,?,?,?)",
                (action_id, source_slot, _canonical_json(interpretation), 0, now),
            )
            return {
                "action_id": action_id,
                "source_slot": source_slot,
                "interpretation": dict(interpretation),
                "authority": 0,
                "created_ns": now,
            }

    def _row_to_dict(self, row: tuple[Any, ...]) -> dict[str, Any]:
        action_id = row[0]
        interps = [
            {
                "source_slot": ir[0],
                "interpretation": json.loads(ir[1]),
                "authority": ir[2],
                "created_ns": ir[3],
            }
            for ir in self._db.execute(
                "SELECT source_slot, interpretation_json, authority, created_ns "
                "FROM action_interpretations WHERE action_id=? ORDER BY seq",
                (action_id,),
            ).fetchall()
        ]
        return {
            "action_id": action_id,
            "revision": row[1],
            "task_id": row[2],
            "principal": row[3],
            "tool_id": row[4],
            "object_id": row[5],
            "action_type": row[6],
            "requested_operation": row[7],
            "authorization_ref": row[8],
            "started_ns": row[9],
            "completed_ns": row[10],
            "observed_sensor_evidence": json.loads(row[11]),
            "measured_values": json.loads(row[12]),
            "execution_state": row[13],
            "lifecycle_stage": row[14],
            "execution_result": json.loads(row[15]),
            "verification_result": row[16],
            "source_refs": json.loads(row[17]),
            "predecessor_action_id": row[18],
            "idempotency_key": row[19],
            "prev_hash": row[20],
            "event_hash": row[21],
            "interpretations": interps,
        }

    def get_action(self, action_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                """
                SELECT action_id, revision, task_id, principal, tool_id, object_id,
                       action_type, requested_operation, authorization_ref,
                       started_ns, completed_ns, observed_sensor_evidence_json,
                       measured_values_json, execution_state, lifecycle_stage,
                       execution_result_json, verification_result, source_refs_json,
                       predecessor_action_id, idempotency_key, prev_hash, event_hash
                FROM suit_actions WHERE action_id=? ORDER BY revision DESC LIMIT 1
                """,
                (action_id,),
            ).fetchone()
            return self._row_to_dict(row) if row else None

    def find_by_idempotency(
        self, task_id: str, tool_id: str, requested_operation: str, idempotency_key: str
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                """
                SELECT action_id, revision, task_id, principal, tool_id, object_id,
                       action_type, requested_operation, authorization_ref,
                       started_ns, completed_ns, observed_sensor_evidence_json,
                       measured_values_json, execution_state, lifecycle_stage,
                       execution_result_json, verification_result, source_refs_json,
                       predecessor_action_id, idempotency_key, prev_hash, event_hash
                FROM suit_actions
                WHERE task_id=? AND tool_id=? AND requested_operation=? AND idempotency_key=?
                  AND execution_state != 'BLOCKED'
                ORDER BY revision DESC LIMIT 1
                """,
                (task_id, tool_id, requested_operation, idempotency_key),
            ).fetchone()
            return self._row_to_dict(row) if row else None

    def list_for_task(self, task_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                """
                SELECT s.action_id, s.revision, s.task_id, s.principal, s.tool_id, s.object_id,
                       s.action_type, s.requested_operation, s.authorization_ref,
                       s.started_ns, s.completed_ns, s.observed_sensor_evidence_json,
                       s.measured_values_json, s.execution_state, s.lifecycle_stage,
                       s.execution_result_json, s.verification_result, s.source_refs_json,
                       s.predecessor_action_id, s.idempotency_key, s.prev_hash, s.event_hash
                FROM suit_actions s
                INNER JOIN (
                    SELECT action_id, MAX(revision) AS max_rev
                    FROM suit_actions WHERE task_id=? GROUP BY action_id
                ) latest ON s.action_id = latest.action_id AND s.revision = latest.max_rev
                ORDER BY s.seq
                """,
                (task_id,),
            ).fetchall()
            return [self._row_to_dict(r) for r in rows]


@dataclass
class AgentGrant:
    agent_id: str
    capabilities: frozenset[str]
    allowed_block_ids: frozenset[int] | None
    max_steps: int = 64
    max_payload_bytes: int = 16384
    steps_used: int = 0
    revoked: bool = False
    terminated: bool = False
    parent_agent_id: str | None = None
    allowed_tools: frozenset[str] | None = None
    allowed_task_ids: frozenset[str] | None = None
    created_ns: int = field(default_factory=time.time_ns)


@dataclass(frozen=True)
class RegisteredTool:
    tool_id: str
    handler: Callable[[dict[str, Any]], dict[str, Any]]
    required_args: tuple[str, ...] = ()
    action_type: str = "TOOL_EXECUTION"
    recovery_verify_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None


class SoSoSuitRuntime:
    """Operational and capability boundary for agents accessing CRAM-PU + 49 Brains + external tools."""

    AUTHORITY_CLASS = "ADVISORY_AUTH_0"

    def __init__(self, adapter: Merged49BrainsCramAdapter, *, action_journal_path: Path | None = None) -> None:
        self.adapter = adapter
        self._lock = RLock()
        self._closed = False
        self._grants: dict[str, AgentGrant] = {}
        self._audit: list[dict[str, Any]] = []
        self._tools: dict[str, RegisteredTool] = {}
        self._validators: dict[str, tuple[Callable[[dict[str, Any]], bool], str]] = {}
        self._governance: Any = None
        self._strict_governance: bool = False
        jpath = Path(action_journal_path) if action_journal_path else (adapter.brains_db_dir / "suit_action_journal.sqlite3")
        self.action_journal = SuitActionJournal(jpath)

    def close(self, *, close_adapter: bool = True) -> None:
        with self._lock:
            if self._closed:
                return
            try:
                self.action_journal.close()
            finally:
                if close_adapter:
                    self.adapter.close()
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def _log(self, agent_id: str, action: str, outcome: str, detail: str = "") -> None:
        self._audit.append({
            "seq": len(self._audit) + 1,
            "agent_id": agent_id,
            "action": action,
            "outcome": outcome,
            "detail": detail,
            "authority_class": self.AUTHORITY_CLASS,
            "ts_ns": time.time_ns(),
        })

    @staticmethod
    def _validate_limits(max_steps: int, max_payload_bytes: int) -> None:
        if type(max_steps) is not int or max_steps <= 0:
            raise ValueError("max_steps must be a positive integer")
        if type(max_payload_bytes) is not int or max_payload_bytes <= 0:
            raise ValueError("max_payload_bytes must be a positive integer")

    @_serialized
    def register_tool(
        self,
        tool_id: str,
        handler: Callable[[dict[str, Any]], dict[str, Any]],
        *,
        required_args: tuple[str, ...] = (),
        action_type: str = "TOOL_EXECUTION",
        recovery_verify_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        if not isinstance(tool_id, str) or not tool_id.strip():
            raise ValueError("tool_id must be a non-empty string")
        if not callable(handler):
            raise TypeError("tool handler must be callable")
        if recovery_verify_fn is not None and not callable(recovery_verify_fn):
            raise TypeError("recovery_verify_fn must be callable")
        self._tools[tool_id] = RegisteredTool(
            tool_id=tool_id,
            handler=handler,
            required_args=tuple(required_args),
            action_type=action_type,
            recovery_verify_fn=recovery_verify_fn,
        )

    @_serialized
    def register_validator(
        self,
        validator_id: str,
        fn: Callable[[dict[str, Any]], bool],
        *,
        evidence_source: str,
    ) -> None:
        """Register a named independent validator with explicit evidence provenance."""
        if not isinstance(validator_id, str) or not validator_id.strip():
            raise ValueError("validator_id must be a non-empty string")
        if not callable(fn):
            raise TypeError("validator fn must be callable")
        if not isinstance(evidence_source, str) or not evidence_source.strip():
            raise ValueError("evidence_source must be a non-empty string")
        self._validators[validator_id] = (fn, evidence_source.strip())

    @_serialized
    def attach_governance(self, governance_gate: Any, *, strict_mode: bool = False) -> None:
        """Attach a MissionGovernanceGate to enforce pre-execution mission contracts."""
        self._governance = governance_gate
        self._strict_governance = bool(strict_mode)

    @_serialized
    def run_advisory(self, agent_id: str, payload: dict[str, Any], execute) -> Any:
        grant = self._active_grant(agent_id, "task.run")
        size = len(json.dumps(payload, allow_nan=False).encode("utf-8"))
        if size > grant.max_payload_bytes:
            raise AuthorizationError("Task exceeds agent payload limit")
        self._debit(grant)
        result = execute()
        self._log(agent_id, "task.run", "ALLOWED")
        return result

    @_serialized
    def authorize_agent(
        self,
        agent_id: str,
        capabilities: set[str] | frozenset[str],
        *,
        allowed_block_ids: set[int] | frozenset[int] | None = None,
        max_steps: int = 64,
        max_payload_bytes: int = 16384,
        allowed_tools: set[str] | frozenset[str] | None = None,
        allowed_task_ids: set[str] | frozenset[str] | None = None,
    ) -> AgentGrant:
        if agent_id != "SUIT_CASE_PERSIST" and not build030_suit_capability_check(agent_id, "memory.read", 0):
            self._log(agent_id, "authorize", "DENIED", "invalid L01-L49 principal")
            raise AuthorizationError(f"Invalid agent principal: {agent_id!r}")
        self._validate_limits(max_steps, max_payload_bytes)
        for existing in self._grants.values():
            if existing.parent_agent_id == agent_id:
                existing.revoked = True
        grant = AgentGrant(
            agent_id=agent_id,
            capabilities=frozenset(capabilities),
            allowed_block_ids=frozenset(allowed_block_ids) if allowed_block_ids is not None else None,
            max_steps=max_steps,
            max_payload_bytes=max_payload_bytes,
            allowed_tools=frozenset(allowed_tools) if allowed_tools is not None else None,
            allowed_task_ids=frozenset(allowed_task_ids) if allowed_task_ids is not None else None,
        )
        self._grants[agent_id] = grant
        self._log(agent_id, "authorize", "GRANTED", f"caps={sorted(grant.capabilities)}")
        return grant

    @_serialized
    def request_child_agent(
        self,
        parent_id: str,
        child_id: str,
        capabilities: set[str] | frozenset[str],
        *,
        allowed_block_ids: set[int] | frozenset[int] | None = None,
        max_steps: int = 16,
    ) -> AgentGrant:
        parent = self._active_grant(parent_id, "spawn_child")
        self._validate_limits(max_steps, parent.max_payload_bytes)
        if parent.parent_agent_id is not None or parent_id == child_id or child_id in self._grants:
            raise AuthorizationError("Child must have a fresh identity and cannot delegate")
        req_caps = frozenset(capabilities)
        if "spawn_child" in req_caps:
            raise AuthorizationError("Child cannot delegate")
        if not req_caps.issubset(parent.capabilities):
            self._log(child_id, "spawn_child", "DENIED", "capability escalation over parent")
            raise AuthorizationError("Child capabilities must be subset of parent capabilities")
        if parent.allowed_block_ids is not None:
            if allowed_block_ids is None or not frozenset(allowed_block_ids).issubset(parent.allowed_block_ids):
                self._log(child_id, "spawn_child", "DENIED", "block scope escalation over parent")
                raise AuthorizationError("Child block scope must be subset of parent scope")
        if not build030_suit_capability_check(child_id, "memory.read", 0):
            raise AuthorizationError(f"Invalid child principal: {child_id!r}")
        grant = AgentGrant(
            agent_id=child_id,
            capabilities=req_caps,
            allowed_block_ids=frozenset(allowed_block_ids) if allowed_block_ids is not None else parent.allowed_block_ids,
            max_steps=min(max_steps, parent.max_steps - parent.steps_used),
            max_payload_bytes=parent.max_payload_bytes,
            parent_agent_id=parent_id,
            allowed_tools=parent.allowed_tools,
            allowed_task_ids=parent.allowed_task_ids,
        )
        self._grants[child_id] = grant
        self._log(child_id, "spawn_child", "GRANTED", f"parent={parent_id}")
        return grant

    @_serialized
    def revoke_agent(self, agent_id: str) -> None:
        if agent_id in self._grants:
            self._grants[agent_id].revoked = True
            self._log(agent_id, "revoke", "REVOKED")

    @_serialized
    def terminate_agent(self, agent_id: str) -> None:
        if agent_id in self._grants:
            self._grants[agent_id].terminated = True
            self._grants[agent_id].revoked = True
            self._log(agent_id, "terminate", "TERMINATED")

    def _active_grant(self, agent_id: str, capability: str) -> AgentGrant:
        grant = self._grants.get(agent_id)
        if grant is None or grant.revoked or grant.terminated:
            self._log(agent_id, capability, "DENIED", "no active grant or revoked/terminated")
            raise AuthorizationError("Agent not authorized or revoked/terminated")
        if grant.parent_agent_id is not None:
            self._active_grant(grant.parent_agent_id, "spawn_child")
        if capability not in grant.capabilities:
            self._log(agent_id, capability, "DENIED", f"missing capability {capability}")
            raise AuthorizationError(f"Missing capability: {capability}")
        if grant.steps_used >= grant.max_steps:
            self._log(agent_id, capability, "DENIED", "step budget exhausted")
            raise AuthorizationError("Agent step budget exhausted")
        return grant

    def _debit(self, grant: AgentGrant) -> None:
        if grant.parent_agent_id is not None:
            self._active_grant(grant.parent_agent_id, "spawn_child").steps_used += 1
        grant.steps_used += 1

    def _resolve_block_id(self, family: str, index: int) -> int:
        if family == "BIG49":
            return self.adapter.brain_adapter.big49_id(index)
        if family == "SMALL49":
            return self.adapter.brain_adapter.small49_id(index)
        raise ValueError(f"Unknown family: {family!r}")

    @_serialized
    def dispatch_external_action(
        self,
        agent_id: str,
        task_id: str,
        tool_id: str,
        object_id: str,
        operation: str,
        arguments: dict[str, Any],
        *,
        idempotency_key: str,
        capability: str = "tool.dispatch",
        prerequisite_action_id: str | None = None,
        verify_fn: Callable[[dict[str, Any]], bool] | None = None,
        independent_validator: Callable[[dict[str, Any]], bool] | None = None,
        validator_id: str | None = None,
        mission_id: str | None = None,
        task_block_index: int | None = None,
        source_refs: list[str] | tuple[str, ...] = (),
    ) -> dict[str, Any]:
        """Single governed external action-dispatch boundary."""
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be a dict")
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise ValueError("idempotency_key must be a non-empty string")
        started_ns = time.time_ns()
        action_id = f"act-{uuid.uuid4().hex[:16]}"
        base_record = {
            "action_id": action_id,
            "task_id": task_id,
            "principal": agent_id,
            "tool_id": tool_id,
            "object_id": object_id,
            "action_type": "TOOL_EXECUTION",
            "requested_operation": operation,
            "authorization_ref": None,
            "started_ns": started_ns,
            "completed_ns": None,
            "observed_sensor_evidence": {},
            "measured_values": [],
            "execution_state": "REQUESTED",
            "lifecycle_stage": "REQUESTED",
            "execution_result": {},
            "verification_result": "UNVERIFIED",
            "source_refs": list(source_refs),
            "predecessor_action_id": prerequisite_action_id,
            "idempotency_key": idempotency_key,
        }

        def _refuse(reason: str, exc_cls: type[Exception] = AuthorizationError) -> None:
            self._log(agent_id, "tool.dispatch", "DENIED", reason)
            self.action_journal.append_record({
                **base_record,
                "completed_ns": time.time_ns(),
                "execution_state": "BLOCKED",
                "lifecycle_stage": "REQUESTED",
                "execution_result": {"refusal_reason": reason},
            })
            raise exc_cls(reason)

        # 0. Pre-execution MissionGovernanceGate check (mandatory in strict_mode or when mission_id bound)
        if self._strict_governance and (self._governance is None or not mission_id):
            _refuse("GOVERNANCE_DENIED: strict_mode requires governance_gate and mission_id")
        if self._governance is not None and mission_id is not None:
            avail_caps = set(self._tools.keys())
            try:
                g = self._active_grant(agent_id, capability)
                avail_caps.update(g.capabilities)
                steps_used = g.steps_used
            except AuthorizationError:
                steps_used = 0
            arg_bytes_est = len(json.dumps(arguments, allow_nan=False, default=str).encode("utf-8"))
            dec = self._governance.pre_execute(
                contract_id=mission_id,
                agent_id=agent_id,
                action=f"tool:{tool_id}:{operation}",
                available_capabilities=avail_caps,
                steps_used=steps_used,
                payload_bytes=arg_bytes_est,
                authority=0,
                reserve_step=True,
            )
            if dec.status != "AUTHORIZED":
                _refuse(f"GOVERNANCE_{dec.status}: {'; '.join(dec.reasons)}")

        # 1. Principal & capability grant
        try:
            grant = self._active_grant(agent_id, capability)
        except AuthorizationError as exc:
            _refuse(str(exc))

        # 2. Task & tool scope
        if grant.allowed_task_ids is not None and task_id not in grant.allowed_task_ids:
            _refuse(f"Task {task_id!r} outside agent scope")
        if grant.allowed_tools is not None and tool_id not in grant.allowed_tools:
            _refuse(f"Tool {tool_id!r} outside agent tool allowlist")
        tool = self._tools.get(tool_id)
        if tool is None:
            _refuse(f"Tool {tool_id!r} not registered in Suit allowlist")

        base_record["action_type"] = tool.action_type

        # 3. Argument / schema & payload budget validation
        for req_arg in tool.required_args:
            if req_arg not in arguments:
                _refuse(f"Missing required argument {req_arg!r} for tool {tool_id!r}", ValueError)
        arg_bytes = len(json.dumps(arguments, allow_nan=False, default=str).encode("utf-8"))
        if arg_bytes > grant.max_payload_bytes:
            _refuse("Arguments exceed agent max_payload_bytes")

        # 4. Prerequisite check
        if prerequisite_action_id is not None:
            prereq = self.action_journal.get_action(prerequisite_action_id)
            if prereq is None or prereq["execution_state"] != "COMPLETED":
                _refuse(f"Prerequisite action {prerequisite_action_id!r} not completed")

        # 5. Bind idempotency to the complete execution-defining request.
        request_identity = {
            "task_id": task_id, "principal": agent_id, "tool_id": tool_id,
            "object_id": object_id, "operation": operation,
            "arguments": arguments, "capability": capability,
            "prerequisite_action_id": prerequisite_action_id,
            "validator_id": validator_id, "mission_id": mission_id,
        }
        request_digest = hashlib.sha256(
            json.dumps(request_identity, sort_keys=True, separators=(",", ":"),
                       allow_nan=False, default=str).encode("utf-8")
        ).hexdigest()
        existing = self.action_journal.find_by_idempotency(task_id, tool_id, operation, idempotency_key)
        if existing is not None:
            old_digest = existing.get("execution_result", {}).get("request_digest")
            if old_digest is None or old_digest != request_digest:
                self._log(agent_id, "tool.dispatch", "DENIED", "idempotency_request_conflict")
                raise ValueError("Idempotency key is already bound to a different or legacy-unbound request")
            if existing["execution_state"] in ("OUTCOME_UNKNOWN", "IN_PROGRESS"):
                self._log(
                    agent_id,
                    "tool.dispatch",
                    "OUTCOME_UNKNOWN_BLOCKED",
                    f"action={existing['action_id']}",
                )
                raise UncertainActionOutcomeError(
                    f"Action {existing['action_id']} has {existing['execution_state']}; "
                    "deterministic verification required before retry or continuation",
                    action_id=existing["action_id"],
                    execution_state=existing["execution_state"],
                )
            self._log(agent_id, "tool.dispatch", "DEDUPED", f"action={existing['action_id']}")
            return {**existing, "duplicate_prevented": True}

        # 6. Authorize & debit budget
        auth_ref = f"suit-grant:{agent_id}:{grant.steps_used + 1}:{_sha256_hex([task_id, tool_id, idempotency_key])[:12]}"
        self._debit(grant)
        auth_rec = self.action_journal.append_record({
            **base_record,
            "authorization_ref": auth_ref,
            "execution_state": "AUTHORIZED",
            "lifecycle_stage": "AUTHORIZED",
            "execution_result": {"request_digest": request_digest},
        })

        # 7. Attempt execution
        self.action_journal.append_record({
            **auth_rec,
            "execution_state": "IN_PROGRESS",
            "lifecycle_stage": "ATTEMPTED",
        })
        try:
            raw_out = tool.handler(dict(arguments))
        except Exception as exc:
            self.action_journal.append_record({
                **auth_rec,
                "completed_ns": time.time_ns(),
                "execution_state": "OUTCOME_UNKNOWN",
                "lifecycle_stage": "ATTEMPTED",
                "execution_result": {"error": str(exc), "outcome_unknown": True, "request_digest": request_digest},
                "verification_result": "OUTCOME_UNKNOWN",
            })
            self._log(agent_id, "tool.dispatch", "OUTCOME_UNKNOWN", str(exc))
            raise

        if not isinstance(raw_out, dict):
            self.action_journal.append_record({
                **auth_rec,
                "completed_ns": time.time_ns(),
                "execution_state": "OUTCOME_UNKNOWN",
                "lifecycle_stage": "ATTEMPTED",
                "execution_result": {"error": "invalid_tool_result_type", "request_digest": request_digest,
                                     "outcome_unknown": True},
                "verification_result": "OUTCOME_UNKNOWN",
            })
            raise TypeError("Tool handler must return a dictionary; physical outcome is unknown")
        observed = dict(raw_out.get("observed", {}))
        measured = list(raw_out.get("measured", []))
        completed = str(raw_out.get("status", "OK")).upper() in ("OK", "COMPLETED", "SUCCESS")
        physical_outcome = "COMPLETED" if completed else "IN_PROGRESS"
        exec_state = physical_outcome
        stage = "COMPLETED" if completed else "OBSERVED"
        ver_result = "UNVERIFIED"
        exec_result: dict[str, Any] = {
            "request_digest": request_digest,
            "status": raw_out.get("status", "OK"),
            "physical_outcome": physical_outcome,
        }
        extra_refs: list[str] = [f"suit_journal:{action_id}"]

        val_fn: Callable[[dict[str, Any]], bool] | None = None
        val_id: str | None = None
        val_src: str | None = None
        if independent_validator is not None:
            val_fn = independent_validator
            val_id = validator_id or "inline"
            val_src = "inline_independent_validator"
        elif validator_id is not None:
            if validator_id not in self._validators:
                raise AuthorizationError(f"Validator {validator_id!r} not registered in Suit")
            val_fn, val_src = self._validators[validator_id]
            val_id = validator_id

        if completed and val_fn is not None:
            exec_result["validator_id"] = val_id
            exec_result["validator_evidence_source"] = val_src
            extra_refs.append(f"validator:{val_id}:{val_src}")
            try:
                ver_ok = val_fn(raw_out)
            except Exception as v_exc:
                ver_result = "UNKNOWN"
                stage = "COMPLETED"
                exec_state = "COMPLETED"
                exec_result["validator_error"] = str(v_exc)
            else:
                if ver_ok is True:
                    ver_result = "VERIFIED"
                    stage = "VERIFIED"
                else:
                    exec_state = "FAILED"
                    stage = "OBSERVED"
                    ver_result = "FAILED"
        elif completed and verify_fn is not None:
            try:
                if verify_fn(raw_out) is True:
                    ver_result = "VERIFIED"
                    stage = "VERIFIED"
            except Exception as v_exc:
                ver_result = "UNKNOWN"
                stage = "COMPLETED"
                exec_state = "COMPLETED"
                exec_result["validator_error"] = str(v_exc)

        final_rec = self.action_journal.append_record({
            **auth_rec,
            "completed_ns": time.time_ns(),
            "observed_sensor_evidence": observed,
            "measured_values": measured,
            "execution_state": exec_state,
            "lifecycle_stage": stage,
            "execution_result": exec_result,
            "verification_result": ver_result,
            "source_refs": list(source_refs) + extra_refs,
        })
        self._log(agent_id, "tool.dispatch", "ALLOWED", f"action={action_id} state={exec_state} ver={ver_result}")

        # 8. Optional bounded task pointer update in Small49 (never per-movement blocks)
        if task_block_index is not None:
            summary_payload = {
                "task_id": task_id,
                "last_action_id": action_id,
                "last_operation": operation,
                "execution_state": exec_state,
                "verification_result": ver_result,
                "journal_head_hash": final_rec["event_hash"],
            }
            self.execute_memory_write(agent_id, "SMALL49", task_block_index, summary_payload, bucket="active")

        return {**final_rec, "physical_outcome": physical_outcome, "duplicate_prevented": False}

    @_serialized
    def verify_interrupted_action(
        self,
        agent_id: str,
        action_id: str,
        *,
        probe_args: dict[str, Any] | None = None,
        verify_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Deterministic tool-specific verification for an OUTCOME_UNKNOWN action."""
        grant = self._active_grant(agent_id, "tool.dispatch")
        rec = self.action_journal.get_action(action_id)
        if rec is None:
            raise KeyError(f"Unknown action_id: {action_id!r}")
        if rec["execution_state"] not in ("OUTCOME_UNKNOWN", "IN_PROGRESS"):
            return rec
        tool = self._tools.get(rec["tool_id"])
        probe = verify_fn or (tool.recovery_verify_fn if tool is not None else None)
        if probe is None:
            raise AuthorizationError(
                f"No deterministic verification procedure registered for tool {rec['tool_id']!r}"
            )
        self._debit(grant)
        probe_input = {
            "action_id": action_id,
            "task_id": rec["task_id"],
            "object_id": rec["object_id"],
            "operation": rec["requested_operation"],
            **(probe_args or {}),
        }
        probe_out = probe(probe_input)
        confirmed = probe_out.get("confirmed_completed")
        observed = dict(probe_out.get("observed", rec["observed_sensor_evidence"]))
        measured = list(probe_out.get("measured", rec["measured_values"]))
        if confirmed is True:
            new_state = "COMPLETED"
            new_stage = "VERIFIED"
            new_ver = "VERIFIED"
        elif confirmed is False:
            new_state = "FAILED"
            new_stage = "OBSERVED"
            new_ver = "FAILED"
        else:
            new_state = "OUTCOME_UNKNOWN"
            new_stage = "OBSERVED"
            new_ver = "OUTCOME_UNKNOWN"

        updated = self.action_journal.append_record({
            **rec,
            "completed_ns": time.time_ns(),
            "observed_sensor_evidence": observed,
            "measured_values": measured,
            "execution_state": new_state,
            "lifecycle_stage": new_stage,
            "execution_result": {"recovery_probe": probe_out},
            "verification_result": new_ver,
            "source_refs": list(rec["source_refs"]) + [f"suit_recovery:{action_id}"],
        })
        self._log(agent_id, "tool.verify", "ALLOWED", f"action={action_id} state={new_state} ver={new_ver}")
        return updated

    @_serialized
    def execute_memory_write(
        self, agent_id: str, family: str, index: int, payload: dict[str, Any],
        *, bucket: str | None = None, mission_id: str | None = None,
        suit_token: str | None = None, txid_override: str | None = None,
        expected_base_revision: int | None = None, fencing_check=None,
    ) -> tuple[dict[str, Any], Any]:
        if self._strict_governance and (self._governance is None or not mission_id):
            raise AuthorizationError("GOVERNANCE_DENIED: strict_mode requires governance_gate and mission_id for memory write")
        if self._governance is not None and mission_id is not None:
            p_bytes = len(json.dumps(payload, allow_nan=False, default=str).encode("utf-8"))
            dec = self._governance.pre_execute(
                contract_id=mission_id,
                agent_id=agent_id,
                action="memory.write",
                available_capabilities={"memory.write"} | set(self._tools.keys()),
                payload_bytes=p_bytes,
                mem_op=f"{family.lower()}_write",
                mem_index=index,
                reserve_step=True,
            )
            if dec.status != "AUTHORIZED":
                raise AuthorizationError(f"GOVERNANCE_{dec.status}: {'; '.join(dec.reasons)}")
        grant = self._active_grant(agent_id, "memory.write")
        block_id = self._resolve_block_id(family, index)
        if grant.allowed_block_ids is not None and block_id not in grant.allowed_block_ids:
            self._log(agent_id, "memory.write", "DENIED", f"block {block_id} out of scope")
            raise AuthorizationError(f"Block {block_id} outside agent scope")
        raw_len = len(json.dumps(payload, sort_keys=True).encode("utf-8"))
        if raw_len > grant.max_payload_bytes:
            self._log(agent_id, "memory.write", "DENIED", f"payload {raw_len} > {grant.max_payload_bytes}")
            raise AuthorizationError("Payload exceeds agent max_payload_bytes")
        self._debit(grant)
        tok = suit_token
        if tok is None and getattr(self, "_internal_token_issuer", None) is not None:
            tok = self._internal_token_issuer(op="write_hot", block_id=block_id, agent_id=agent_id)
        res = self.adapter.write_and_sync(
            agent_id, family, index, payload, bucket=bucket,
            suit_token=tok, txid_override=txid_override,
            expected_base_revision=expected_base_revision, fencing_check=fencing_check,
        )
        self._log(agent_id, "memory.write", "ALLOWED", f"block={block_id} rev={res[0]['revision']}")
        return res

    @_serialized
    def execute_memory_read(self, agent_id: str, family: str, index: int, *, mission_id: str | None = None) -> dict[str, Any]:
        if self._strict_governance and (self._governance is None or not mission_id):
            raise AuthorizationError("GOVERNANCE_DENIED: strict_mode requires governance_gate and mission_id for memory read")
        if self._governance is not None and mission_id is not None:
            dec = self._governance.pre_execute(
                contract_id=mission_id,
                agent_id=agent_id,
                action="memory.read",
                available_capabilities={"memory.read"} | set(self._tools.keys()),
                mem_op=f"{family.lower()}_read",
                mem_index=index,
                reserve_step=True,
            )
            if dec.status != "AUTHORIZED":
                raise AuthorizationError(f"GOVERNANCE_{dec.status}: {'; '.join(dec.reasons)}")
        grant = self._active_grant(agent_id, "memory.read")
        block_id = self._resolve_block_id(family, index)
        if grant.allowed_block_ids is not None and block_id not in grant.allowed_block_ids:
            self._log(agent_id, "memory.read", "DENIED", f"block {block_id} out of scope")
            raise AuthorizationError(f"Block {block_id} outside agent scope")
        self._debit(grant)
        data, reference = self.adapter.controller.load_from_cool_with_reference(block_id, agent_id)
        data["cool_reference"] = reference
        self._log(agent_id, "memory.read", "ALLOWED", f"block={block_id}")
        return data

    @_serialized
    def audit_log(self) -> list[dict[str, Any]]:
        return list(self._audit)
