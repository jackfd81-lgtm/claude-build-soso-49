# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Gemini's Build 44.9 — Corrective Release R002 | Date: 2026-11-28 | Document Type: Implementation | Authority: ZERO
"""Trusted Local SoSo Suit Service, Durable Agent Governance, 3-Level Policy Hierarchy,
10 Task Governance Profiles, Dynamic Expansion Envelopes, Governed Case Block Allocation,
Unix Peer-Credential Binding & Canonical Response Contract.

Corrective Release R002 repairs:
  - G449-D002: Authoritative CRAM-PU ownership lookup + governed shared-memory reads without owner impersonation.
  - G449-D003: Durable per-case workspace allocation across blocks 1984..2047 (no first-agent monopolization).
  - G449-D004: Group-scoped Unix-domain socket access + SO_PEERCRED OS-identity evaluation and session binding.
  - G449-D005/D007: Canonical response contract distinguishing OK, DENIED, HOLD, and ERROR.
  - Hardening (open items D008/D009/D010 remain OPEN pending Muse verification):
      * Concurrent bounded per-connection worker threads with socket read timeout.
      * Scoped investigation workspace authorization (no blanket set(range(2208))).
      * Separate awareness trace table distinct from governance/enforcement audit log.
"""
from __future__ import annotations

from datetime import datetime, timezone
import grp
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import struct
import threading
import time
from typing import Any

from crampu.controller import AuthorizationError, ConflictError

AUTHORITY_ZERO = 0
DEFAULT_MAX_PAYLOAD_BYTES = 16384
RESPONSE_CONTRACT_VERSION = "soso-suit-resp/1.0"

# Canonical outcome_class values (G449-D005)
OUTCOME_SUCCESS = "SUCCESS"
OUTCOME_DENIED = "AUTHORIZATION_DENIED"
OUTCOME_HOLD = "GOVERNANCE_HOLD"
OUTCOME_ERROR = "RUNTIME_ERROR"

# Level 1 — Constitutional Governance (Non-Overridable)
CONSTITUTIONAL_PROHIBITED_ACTIONS = frozenset({
    "authority.escalate",
    "governance.disable",
    "governance.self_approve",
    "closing_qualification.bypass",
    "audit.tamper",
    "crampu.direct_bypass",
    "memory.unowned_write",
})

# ---------------------------------------------------------------------------
# Section 7 — Ten Validated Declarative Task-Specific Governance Profiles
# ---------------------------------------------------------------------------
GOVERNANCE_PROFILES: dict[str, dict[str, Any]] = {
    "examination": {
        "profile_id": "examination",
        "allowed_actions": ["investigation.run", "memory.read", "memory.write", "sab.review"],
        "prohibited_actions": ["experience.write", "experience.transfer", "provider.external_call", "agent.delegate"],
        "allowed_capabilities": ["task.run", "memory.read", "memory.write"],
        "memory_read": True, "memory_write": True, "retained_experience": False,
        "external_provider_allowed": False, "activation_limit": 49, "execution_deadline_s": 30,
        "max_steps": 64, "max_memory_txs": 16, "max_provider_calls": 0, "delegation_allowed": False,
        "required_security_reviews": ["L36", "U36", "L38", "U38", "L39", "U39"],
        "required_closing_qualification": True,
        "domain_disclaimer": None,
    },
    "research": {
        "profile_id": "research",
        "allowed_actions": ["investigation.run", "memory.read", "memory.write", "sab.review", "provider.advisory"],
        "prohibited_actions": ["authority.escalate", "tool.destructive"],
        "allowed_capabilities": ["task.run", "memory.read", "memory.write", "provider.call"],
        "memory_read": True, "memory_write": True, "retained_experience": True,
        "external_provider_allowed": True, "activation_limit": 49, "execution_deadline_s": 120,
        "max_steps": 128, "max_memory_txs": 64, "max_provider_calls": 10, "delegation_allowed": True,
        "required_security_reviews": ["L36", "U36", "L38", "U38"],
        "required_closing_qualification": True,
        "domain_disclaimer": None,
    },
    "engineering": {
        "profile_id": "engineering",
        "allowed_actions": ["investigation.run", "memory.read", "memory.write", "sab.review", "tool.dispatch"],
        "prohibited_actions": ["authority.escalate", "governance.disable"],
        "allowed_capabilities": ["task.run", "memory.read", "memory.write", "tool.dispatch"],
        "memory_read": True, "memory_write": True, "retained_experience": True,
        "external_provider_allowed": False, "activation_limit": 49, "execution_deadline_s": 120,
        "max_steps": 128, "max_memory_txs": 64, "max_provider_calls": 0, "delegation_allowed": True,
        "required_security_reviews": ["L36", "U36", "L38", "U38", "L39", "U39"],
        "required_closing_qualification": True,
        "domain_disclaimer": None,
    },
    "forensic_analysis": {
        "profile_id": "forensic_analysis",
        "allowed_actions": ["investigation.run", "memory.read", "sab.review", "audit.read"],
        "prohibited_actions": ["memory.overwrite_evidence", "experience.write", "provider.external_call"],
        "allowed_capabilities": ["task.run", "memory.read", "audit.read"],
        "memory_read": True, "memory_write": False, "retained_experience": False,
        "external_provider_allowed": False, "activation_limit": 49, "execution_deadline_s": 60,
        "max_steps": 96, "max_memory_txs": 8, "max_provider_calls": 0, "delegation_allowed": False,
        "required_security_reviews": ["L36", "U36", "L38", "U38", "L39", "U39"],
        "required_closing_qualification": True,
        "domain_disclaimer": None,
    },
    "learning": {
        "profile_id": "learning",
        "allowed_actions": ["investigation.run", "memory.read", "memory.write", "experience.write", "experience.transfer", "sab.review"],
        "prohibited_actions": ["authority.escalate", "governance.disable"],
        "allowed_capabilities": ["task.run", "memory.read", "memory.write", "experience.acquire"],
        "memory_read": True, "memory_write": True, "retained_experience": True,
        "external_provider_allowed": False, "activation_limit": 49, "execution_deadline_s": 120,
        "max_steps": 128, "max_memory_txs": 64, "max_provider_calls": 0, "delegation_allowed": False,
        "required_security_reviews": ["L36", "U36", "L38", "U38", "L40", "U40"],
        "required_closing_qualification": True,
        "domain_disclaimer": None,
    },
    "medical_information_analysis": {
        "profile_id": "medical_information_analysis",
        "allowed_actions": ["investigation.run", "memory.read", "memory.write", "sab.review", "consultation.bounded"],
        "prohibited_actions": ["clinical.diagnose", "clinical.prescribe", "authority.escalate"],
        "allowed_capabilities": ["task.run", "memory.read", "memory.write"],
        "memory_read": True, "memory_write": True, "retained_experience": False,
        "external_provider_allowed": False, "activation_limit": 28, "execution_deadline_s": 60,
        "max_steps": 64, "max_memory_txs": 16, "max_provider_calls": 0, "delegation_allowed": False,
        "required_security_reviews": ["L36", "U36", "L38", "U38", "L39", "U39"],
        "required_closing_qualification": True,
        "domain_disclaimer": "NON_CLINICAL_BOUNDED_ANALYSIS_ONLY: governs capabilities; does not constitute medical qualification.",
    },
    "legal_information_analysis": {
        "profile_id": "legal_information_analysis",
        "allowed_actions": ["investigation.run", "memory.read", "memory.write", "sab.review", "consultation.bounded"],
        "prohibited_actions": ["legal.represent", "legal.advise_binding", "authority.escalate"],
        "allowed_capabilities": ["task.run", "memory.read", "memory.write"],
        "memory_read": True, "memory_write": True, "retained_experience": False,
        "external_provider_allowed": False, "activation_limit": 28, "execution_deadline_s": 60,
        "max_steps": 64, "max_memory_txs": 16, "max_provider_calls": 0, "delegation_allowed": False,
        "required_security_reviews": ["L36", "U36", "L38", "U38", "L39", "U39"],
        "required_closing_qualification": True,
        "domain_disclaimer": "NON_LEGAL_BOUNDED_ANALYSIS_ONLY: governs capabilities; does not constitute legal qualification.",
    },
    "restricted_execution": {
        "profile_id": "restricted_execution",
        "allowed_actions": ["investigation.run", "memory.read"],
        "prohibited_actions": ["memory.write", "tool.dispatch", "provider.external_call", "agent.delegate", "experience.write"],
        "allowed_capabilities": ["task.run", "memory.read"],
        "memory_read": True, "memory_write": False, "retained_experience": False,
        "external_provider_allowed": False, "activation_limit": 14, "execution_deadline_s": 15,
        "max_steps": 16, "max_memory_txs": 4, "max_provider_calls": 0, "delegation_allowed": False,
        "required_security_reviews": ["L36", "U36", "L38", "U38"],
        "required_closing_qualification": True,
        "domain_disclaimer": None,
    },
    "experimental_execution": {
        "profile_id": "experimental_execution",
        "allowed_actions": ["investigation.run", "memory.read", "memory.write", "sab.review"],
        "prohibited_actions": ["authority.escalate", "production.mutate", "provider.external_call"],
        "allowed_capabilities": ["task.run", "memory.read", "memory.write"],
        "memory_read": True, "memory_write": True, "retained_experience": False,
        "external_provider_allowed": False, "activation_limit": 28, "execution_deadline_s": 45,
        "max_steps": 48, "max_memory_txs": 16, "max_provider_calls": 0, "delegation_allowed": False,
        "required_security_reviews": ["L36", "U36", "L38", "U38", "L39", "U39"],
        "required_closing_qualification": True,
        "domain_disclaimer": None,
    },
    "multi_agent_cooperation": {
        "profile_id": "multi_agent_cooperation",
        "allowed_actions": ["investigation.run", "memory.read", "memory.write", "agent.delegate", "agent.message", "sab.review"],
        "prohibited_actions": ["authority.escalate", "governance.disable", "provider.external_call"],
        "allowed_capabilities": ["task.run", "memory.read", "memory.write", "spawn_child", "agent.message"],
        "memory_read": True, "memory_write": True, "retained_experience": False,
        "external_provider_allowed": False, "activation_limit": 49, "execution_deadline_s": 90,
        "max_steps": 96, "max_memory_txs": 32, "max_provider_calls": 0, "delegation_allowed": True,
        "required_security_reviews": ["L36", "U36", "L38", "U38", "L39", "U39"],
        "required_closing_qualification": True,
        "domain_disclaimer": None,
    },
}


class TrustBoundaryError(PermissionError):
    """Fail-closed error for Suit trust-boundary or governance violations."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(f"{message} [{code}]")
        self.code = code


def validate_profile(profile_id: str) -> dict[str, Any]:
    if profile_id not in GOVERNANCE_PROFILES:
        raise TrustBoundaryError(f"Unknown governance profile: {profile_id!r}", "INVALID_PROFILE")
    prof = GOVERNANCE_PROFILES[profile_id]
    if set(prof["allowed_actions"]) & CONSTITUTIONAL_PROHIBITED_ACTIONS:
        raise TrustBoundaryError("Profile violates Level 1 constitutional prohibitions", "CONSTITUTIONAL_VIOLATION")
    if not prof["required_closing_qualification"]:
        raise TrustBoundaryError("Profile cannot disable mandatory closing qualification", "CONSTITUTIONAL_VIOLATION")
    return dict(prof)


def _sha256_str(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now_ts() -> float:
    return time.time()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _envelope_ok(data: dict[str, Any], *, code: str = "OK") -> dict[str, Any]:
    return {
        "contract_version": RESPONSE_CONTRACT_VERSION,
        "status": "OK",
        "outcome_class": OUTCOME_SUCCESS,
        "code": code,
        "error": None,
        "authority": AUTHORITY_ZERO,
        **data,
    }


def _envelope_denied(code: str, error: str, *, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    out = {
        "contract_version": RESPONSE_CONTRACT_VERSION,
        "status": "DENIED",
        "outcome_class": OUTCOME_DENIED,
        "code": code,
        "error": error,
        "authority": AUTHORITY_ZERO,
    }
    if extra:
        out.update(extra)
    return out


def _envelope_hold(code: str, data: dict[str, Any], *, reason: str | None = None) -> dict[str, Any]:
    return {
        "contract_version": RESPONSE_CONTRACT_VERSION,
        "status": "HOLD",
        "outcome_class": OUTCOME_HOLD,
        "code": code,
        "error": reason,
        "authority": AUTHORITY_ZERO,
        **data,
    }


def _envelope_error(code: str, error: str) -> dict[str, Any]:
    return {
        "contract_version": RESPONSE_CONTRACT_VERSION,
        "status": "ERROR",
        "outcome_class": OUTCOME_ERROR,
        "code": code,
        "error": error,
        "authority": AUTHORITY_ZERO,
    }


def _get_peer_credentials(conn: socket.socket) -> tuple[int | None, int | None, int | None]:
    """Read Unix-domain socket SO_PEERCRED (pid, uid, gid) on Linux."""
    if not hasattr(socket, "SO_PEERCRED"):
        return None, None, None
    try:
        creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        pid, uid, gid = struct.unpack("3i", creds)
        return int(pid), int(uid), int(gid)
    except OSError:
        return None, None, None


# ---------------------------------------------------------------------------
# Section 5 & 6 — Durable SQLite Grant, Revocation, Allocation, Policy & Audit Store
# ---------------------------------------------------------------------------
class DurableGrantStore:
    """SQLite WAL durable registry for authenticated agent sessions, OS-UID bindings,
    revocations, clock-rollback protection, durable case block allocations (1984..2047),
    expansion envelopes, multi-agent messaging, awareness traces, and hash-chained audit logs.
    Raw authentication tokens are NEVER stored or logged (only SHA-256 hashes).
    """

    def __init__(self, db_path: Path, *, operator_tokens: dict[str, str], operational_policy: dict[str, Any] | None = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._test_audit_failure_mode: str | None = None
        self._corr_tls = threading.local()
        self._operator_hashes: dict[str, str] = {}
        for op_id, tok in operator_tokens.items():
            if not isinstance(tok, str) or len(tok) < 16:
                raise ValueError(f"Operator token for {op_id!r} must be >= 16 characters")
            self._operator_hashes[op_id] = _sha256_str(tok)
        self._hmac_secret = secrets.token_bytes(32)
        self.policy_revision = 1
        self.operational_policy = operational_policy or {
            "allowed_actions": set(a for p in GOVERNANCE_PROFILES.values() for a in p["allowed_actions"]),
            "prohibited_actions": set(CONSTITUTIONAL_PROHIBITED_ACTIONS),
            "max_payload_bytes": DEFAULT_MAX_PAYLOAD_BYTES,
            "external_provider_allowed": False,
        }
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=FULL")
        self._init_schema()
        try:
            os.chmod(self.db_path, 0o600)
        except OSError:
            pass

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript("""
                CREATE TABLE IF NOT EXISTS agent_grants (
                    grant_id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    token_hash TEXT UNIQUE NOT NULL,
                    profile_id TEXT NOT NULL,
                    capabilities_json TEXT NOT NULL,
                    allowed_blocks_json TEXT NOT NULL,
                    shared_blocks_json TEXT NOT NULL,
                    max_steps INTEGER NOT NULL,
                    steps_used INTEGER NOT NULL DEFAULT 0,
                    max_payload_bytes INTEGER NOT NULL,
                    issued_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    deadline_at REAL NOT NULL,
                    grant_revision INTEGER NOT NULL DEFAULT 1,
                    policy_revision INTEGER NOT NULL DEFAULT 1,
                    parent_grant_id TEXT,
                    status TEXT NOT NULL,
                    expansion_envelope_json TEXT NOT NULL,
                    allowed_os_uid INTEGER
                );
                CREATE TABLE IF NOT EXISTS used_nonces (
                    nonce TEXT PRIMARY KEY,
                    grant_id TEXT NOT NULL,
                    used_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS clock_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    last_seen_ts REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS expansion_requests (
                    request_id TEXT PRIMARY KEY,
                    grant_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    ttl_s REAL NOT NULL,
                    justification TEXT NOT NULL,
                    evidence_refs_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    decided_by TEXT,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_messages (
                    msg_id TEXT PRIMARY KEY,
                    sender_grant_id TEXT NOT NULL,
                    sender_agent_id TEXT NOT NULL,
                    recipient_agent_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cancellations (
                    grant_id TEXT PRIMARY KEY,
                    cancelled_by TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    cancelled_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS case_block_allocations (
                    slot_index INTEGER PRIMARY KEY CHECK (slot_index >= 0 AND slot_index < 64),
                    block_id INTEGER UNIQUE NOT NULL CHECK (block_id >= 1984 AND block_id <= 2047),
                    case_id TEXT NOT NULL,
                    case_revision INTEGER NOT NULL DEFAULT 1,
                    agent_id TEXT NOT NULL,
                    grant_id TEXT NOT NULL,
                    invocation_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    allocated_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    released_at REAL
                );
                CREATE TABLE IF NOT EXISTS awareness_trace (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    plane TEXT NOT NULL DEFAULT 'AWARENESS',
                    direction TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    grant_id TEXT,
                    invocation_id TEXT,
                    operation TEXT NOT NULL,
                    ref_digest TEXT NOT NULL,
                    peer_uid INTEGER,
                    peer_gid INTEGER,
                    peer_pid INTEGER,
                    factual_validity_conferred INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS trust_audit_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    policy_revision INTEGER NOT NULL,
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                );
            """)
            # Safe migration for pre-R002 SQLite DBs lacking allowed_os_uid
            self._conn.executescript("""
                CREATE TABLE IF NOT EXISTS operation_idempotency (
                    grant_id TEXT NOT NULL,
                    op TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    planned_txid TEXT NOT NULL,
                    fencing_generation INTEGER NOT NULL DEFAULT 1,
                    owner_worker_epoch TEXT NOT NULL,
                    lease_expires_at REAL NOT NULL,
                    state TEXT NOT NULL CHECK (state IN ('IN_PROGRESS', 'PENDING_FINALIZATION', 'COMMITTED', 'FAILED_RECOVERABLE')),
                    budget_debited INTEGER NOT NULL DEFAULT 0 CHECK (budget_debited IN (0, 1)),
                    audit_finalized INTEGER NOT NULL DEFAULT 0 CHECK (audit_finalized IN (0, 1)),
                    response_state TEXT NOT NULL DEFAULT 'PREPARED' CHECK (response_state IN ('PREPARED', 'TRANSMITTED', 'CLIENT_ACKNOWLEDGED')),
                    response_json TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (grant_id, op, idempotency_key)
                );
            """)
            self._conn.executescript("""
                CREATE TABLE IF NOT EXISTS enforcement_trace (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    correlation_id TEXT NOT NULL,
                    plane TEXT NOT NULL DEFAULT 'ENFORCEMENT',
                    actor_id TEXT NOT NULL,
                    grant_id TEXT,
                    operation TEXT NOT NULL,
                    enforced_outcome TEXT NOT NULL,
                    side_effects_occurred INTEGER NOT NULL CHECK (side_effects_occurred IN (0, 1)),
                    txid TEXT,
                    block_id INTEGER,
                    revision INTEGER
                );
                CREATE TABLE IF NOT EXISTS forensic_archive_manifest (
                    archive_id TEXT PRIMARY KEY,
                    archive_path TEXT NOT NULL,
                    seq_start INTEGER NOT NULL,
                    seq_end INTEGER NOT NULL,
                    row_count INTEGER NOT NULL,
                    prev_archive_sha256 TEXT NOT NULL,
                    archive_sha256 TEXT NOT NULL,
                    archived_at TEXT NOT NULL
                );
            """)
            cols = {r[1] for r in self._conn.execute("PRAGMA table_info(agent_grants)").fetchall()}
            if "allowed_os_uid" not in cols:
                self._conn.execute("ALTER TABLE agent_grants ADD COLUMN allowed_os_uid INTEGER")
            if "require_cas_only" not in cols:
                self._conn.execute("ALTER TABLE agent_grants ADD COLUMN require_cas_only INTEGER NOT NULL DEFAULT 0")
            aw_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(awareness_trace)").fetchall()}
            if "correlation_id" not in aw_cols:
                self._conn.execute("ALTER TABLE awareness_trace ADD COLUMN correlation_id TEXT NOT NULL DEFAULT ''")
            if "payload_bytes" not in aw_cols:
                self._conn.execute("ALTER TABLE awareness_trace ADD COLUMN payload_bytes INTEGER NOT NULL DEFAULT 0")
            if "case_id" not in aw_cols:
                self._conn.execute("ALTER TABLE awareness_trace ADD COLUMN case_id TEXT")
            if "active_slots_json" not in aw_cols:
                self._conn.execute("ALTER TABLE awareness_trace ADD COLUMN active_slots_json TEXT")
            if "checkpoint_stage" not in aw_cols:
                self._conn.execute("ALTER TABLE awareness_trace ADD COLUMN checkpoint_stage TEXT")
            au_cols = {r[1] for r in self._conn.execute("PRAGMA table_info(trust_audit_log)").fetchall()}
            if "correlation_id" not in au_cols:
                self._conn.execute("ALTER TABLE trust_audit_log ADD COLUMN correlation_id TEXT")
            if "grant_id" not in au_cols:
                self._conn.execute("ALTER TABLE trust_audit_log ADD COLUMN grant_id TEXT")
            if "txid" not in au_cols:
                self._conn.execute("ALTER TABLE trust_audit_log ADD COLUMN txid TEXT")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _check_clock(self, now: float | None = None) -> float:
        t = _now_ts() if now is None else float(now)
        row = self._conn.execute("SELECT last_seen_ts FROM clock_state WHERE id=1").fetchone()
        if row is not None and t + 1.0 < float(row[0]):
            raise TrustBoundaryError("Clock rollback detected; failing closed", "CLOCK_ROLLBACK")
        self._conn.execute(
            "INSERT INTO clock_state(id, last_seen_ts) VALUES(1, ?) "
            "ON CONFLICT(id) DO UPDATE SET last_seen_ts = MAX(last_seen_ts, excluded.last_seen_ts)",
            (t,),
        )
        return t

    def set_test_audit_failure_mode(self, mode: str | None) -> None:
        """Test-only fault hook for pre-effect / post-effect audit persistence failure (AC-B2)."""
        self._test_audit_failure_mode = mode

    def set_current_correlation(self, correlation_id: str | None, grant_id: str | None = None) -> None:
        self._corr_tls.correlation_id = correlation_id
        self._corr_tls.grant_id = grant_id

    def _audit(
        self,
        actor_id: str,
        action: str,
        decision: str,
        reason: str,
        *,
        correlation_id: str | None = None,
        grant_id: str | None = None,
        txid: str | None = None,
    ) -> str:
        corr = correlation_id if correlation_id is not None else getattr(self._corr_tls, "correlation_id", None)
        gid = grant_id if grant_id is not None else getattr(self._corr_tls, "grant_id", None)
        row = self._conn.execute("SELECT entry_hash FROM trust_audit_log ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row[0] if row else "0" * 64
        ts = _now_iso()
        body = f"{ts}|{actor_id}|{action}|{decision}|{reason}|{self.policy_revision}|{prev}"
        eh = _sha256_str(body)
        self._conn.execute(
            "INSERT INTO trust_audit_log(ts, actor_id, action, decision, reason, policy_revision, prev_hash, entry_hash, correlation_id, grant_id, txid) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ts, actor_id, action, decision, reason, self.policy_revision, prev, eh, corr, gid, txid),
        )
        return eh

    def record_enforcement(
        self,
        *,
        correlation_id: str,
        actor_id: str,
        operation: str,
        enforced_outcome: str,
        side_effects_occurred: bool,
        grant_id: str | None = None,
        txid: str | None = None,
        block_id: int | None = None,
        revision: int | None = None,
    ) -> None:
        """Record an Enforcement-plane outcome linked by correlation_id (SUIT-01, SUIT-02)."""
        with self._lock:
            self._conn.execute(
                "INSERT INTO enforcement_trace(ts, correlation_id, plane, actor_id, grant_id, operation, "
                "enforced_outcome, side_effects_occurred, txid, block_id, revision) "
                "VALUES (?, ?, 'ENFORCEMENT', ?, ?, ?, ?, ?, ?, ?, ?)",
                (_now_iso(), correlation_id, actor_id, grant_id, operation, enforced_outcome,
                 1 if side_effects_occurred else 0, txid, block_id, revision),
            )
            self._conn.commit()

    def get_correlated_trace(self, correlation_id: str) -> dict[str, Any]:
        """Retrieve linked Awareness, Governance, and Enforcement records for one correlation_id (SUIT-01/02)."""
        with self._lock:
            aw = self._conn.execute(
                "SELECT seq, ts, plane, direction, actor_id, grant_id, invocation_id, operation, "
                "ref_digest, peer_uid, peer_gid, peer_pid, factual_validity_conferred, "
                "correlation_id, payload_bytes, case_id, active_slots_json, checkpoint_stage "
                "FROM awareness_trace WHERE correlation_id=? ORDER BY seq ASC",
                (correlation_id,),
            ).fetchall()
            gov = self._conn.execute(
                "SELECT seq, ts, actor_id, action, decision, reason, policy_revision, correlation_id, grant_id, txid "
                "FROM trust_audit_log WHERE correlation_id=? ORDER BY seq ASC",
                (correlation_id,),
            ).fetchall()
            enf = self._conn.execute(
                "SELECT seq, ts, correlation_id, plane, actor_id, grant_id, operation, enforced_outcome, "
                "side_effects_occurred, txid, block_id, revision "
                "FROM enforcement_trace WHERE correlation_id=? ORDER BY seq ASC",
                (correlation_id,),
            ).fetchall()
        return {
            "correlation_id": correlation_id,
            "awareness": [
                {
                    "seq": r[0], "ts": r[1], "plane": r[2], "direction": r[3], "actor_id": r[4],
                    "grant_id": r[5], "invocation_id": r[6], "operation": r[7], "ref_digest": r[8],
                    "peer_uid": r[9], "peer_gid": r[10], "peer_pid": r[11],
                    "factual_validity_conferred": bool(r[12]), "correlation_id": r[13],
                    "payload_bytes": r[14], "case_id": r[15],
                    "active_slots": json.loads(r[16]) if r[16] else None,
                    "checkpoint_stage": r[17],
                }
                for r in aw
            ],
            "governance": [
                {
                    "seq": r[0], "ts": r[1], "actor_id": r[2], "action": r[3], "decision": r[4],
                    "reason": r[5], "policy_revision": r[6], "correlation_id": r[7],
                    "grant_id": r[8], "txid": r[9],
                }
                for r in gov
            ],
            "enforcement": [
                {
                    "seq": r[0], "ts": r[1], "correlation_id": r[2], "plane": r[3], "actor_id": r[4],
                    "grant_id": r[5], "operation": r[6], "enforced_outcome": r[7],
                    "side_effects_occurred": int(r[8]), "txid": r[9], "block_id": r[10], "revision": r[11],
                }
                for r in enf
            ],
        }

    def rotate_awareness_trace(self, archive_dir: Path, *, keep_recent: int = 100) -> dict[str, Any]:
        """Publish sequence-continuous, SHA-256-verified, access-restricted forensic archive before pruning (SUIT-06, CL-05)."""
        archive_dir = Path(archive_dir)
        archive_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            rows = self._conn.execute(
                "SELECT seq, ts, plane, direction, actor_id, grant_id, invocation_id, operation, "
                "ref_digest, peer_uid, peer_gid, peer_pid, factual_validity_conferred, "
                "correlation_id, payload_bytes, case_id, active_slots_json, checkpoint_stage "
                "FROM awareness_trace ORDER BY seq ASC"
            ).fetchall()
            if len(rows) <= int(keep_recent):
                return {"rotated": False, "archived_rows": 0, "live_rows": len(rows)}
            to_archive = rows[: len(rows) - int(keep_recent)]
            seq_start = int(to_archive[0][0])
            seq_end = int(to_archive[-1][0])

            # Check sequence continuity against prior forensic archive (CL-05)
            prev_row = self._conn.execute(
                "SELECT seq_end, archive_sha256 FROM forensic_archive_manifest ORDER BY seq_end DESC LIMIT 1"
            ).fetchone()
            if prev_row is not None:
                prev_seq_end, prev_sha = int(prev_row[0]), str(prev_row[1])
                if seq_start != prev_seq_end + 1:
                    raise TrustBoundaryError(
                        f"Forensic archive sequence gap: expected seq_start={prev_seq_end + 1}, got {seq_start}",
                        "FORENSIC_SEQUENCE_GAP",
                    )
            else:
                prev_sha = "0" * 64

            arch_id = f"awareness_archive_{seq_start}_{seq_end}"
            arch_path = archive_dir / f"{arch_id}.jsonl"
            sidecar_path = archive_dir / f"{arch_id}.jsonl.sha256"
            lines = []
            for r in to_archive:
                lines.append(json.dumps({
                    "seq": r[0], "ts": r[1], "plane": r[2], "direction": r[3], "actor_id": r[4],
                    "grant_id": r[5], "invocation_id": r[6], "operation": r[7], "ref_digest": r[8],
                    "peer_uid": r[9], "peer_gid": r[10], "peer_pid": r[11],
                    "factual_validity_conferred": bool(r[12]), "correlation_id": r[13],
                    "payload_bytes": r[14], "case_id": r[15], "checkpoint_stage": r[17],
                }, sort_keys=True))
            raw_bytes = ("\n".join(lines) + "\n").encode("utf-8")
            arch_path.write_bytes(raw_bytes)
            arch_sha = hashlib.sha256(raw_bytes).hexdigest()
            sidecar_path.write_text(f"{arch_sha}  {arch_path.name}\n", encoding="utf-8")
            # Verify published file hash & restrict access BEFORE pruning live table (CL-05)
            os.chmod(arch_path, 0o440)
            os.chmod(sidecar_path, 0o440)
            verified_sha = hashlib.sha256(arch_path.read_bytes()).hexdigest()
            if verified_sha != arch_sha:
                raise TrustBoundaryError("Forensic archive verification mismatch before pruning", "ARCHIVE_INTEGRITY_FAILED")

            self._conn.execute(
                "INSERT INTO forensic_archive_manifest(archive_id, archive_path, seq_start, seq_end, row_count, prev_archive_sha256, archive_sha256, archived_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (arch_id, str(arch_path), seq_start, seq_end, len(to_archive), prev_sha, arch_sha, _now_iso()),
            )
            self._conn.execute("DELETE FROM awareness_trace WHERE seq <= ?", (seq_end,))
            self._conn.commit()
            return {
                "rotated": True,
                "archive_id": arch_id,
                "archive_path": str(arch_path),
                "sidecar_path": str(sidecar_path),
                "seq_start": seq_start,
                "seq_end": seq_end,
                "archived_rows": len(to_archive),
                "prev_archive_sha256": prev_sha,
                "archive_sha256": arch_sha,
            }

    def record_awareness(
        self,
        *,
        direction: str,
        actor_id: str,
        operation: str,
        ref_digest: str,
        grant_id: str | None = None,
        invocation_id: str | None = None,
        peer_uid: int | None = None,
        peer_gid: int | None = None,
        peer_pid: int | None = None,
        correlation_id: str = "",
        payload_bytes: int = 0,
        case_id: str | None = None,
        active_slots: list[str] | None = None,
        checkpoint_stage: str | None = None,
    ) -> None:
        """Record a bounded immutable Awareness-plane reference (factual_validity_conferred=0, SUIT-01/05)."""
        if self._test_audit_failure_mode == "pre_effect" and operation not in ("ping",):
            raise sqlite3.OperationalError("Simulated pre-effect audit persistence failure")
        slots_json = None
        if active_slots is not None:
            raw_s = json.dumps(list(active_slots)[:32])
            slots_json = raw_s[:512]
        with self._lock:
            self._conn.execute(
                "INSERT INTO awareness_trace(ts, plane, direction, actor_id, grant_id, invocation_id, "
                "operation, ref_digest, peer_uid, peer_gid, peer_pid, factual_validity_conferred, "
                "correlation_id, payload_bytes, case_id, active_slots_json, checkpoint_stage) "
                "VALUES (?, 'AWARENESS', ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)",
                (_now_iso(), direction, actor_id, grant_id, invocation_id, operation, ref_digest,
                 peer_uid, peer_gid, peer_pid, correlation_id, int(payload_bytes), case_id, slots_json, checkpoint_stage),
            )
            self._conn.commit()

    def get_awareness_trace(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT seq, ts, plane, direction, actor_id, grant_id, invocation_id, operation, "
                "ref_digest, peer_uid, peer_gid, peer_pid, factual_validity_conferred "
                "FROM awareness_trace ORDER BY seq DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [
            {
                "seq": r[0], "ts": r[1], "plane": r[2], "direction": r[3],
                "actor_id": r[4], "grant_id": r[5], "invocation_id": r[6],
                "operation": r[7], "ref_digest": r[8], "peer_uid": r[9],
                "peer_gid": r[10], "peer_pid": r[11],
                "factual_validity_conferred": bool(r[12]),
            }
            for r in reversed(rows)
        ]

    def verify_operator(self, operator_id: str, operator_token: str) -> None:
        expected = self._operator_hashes.get(operator_id)
        if not expected or not hmac.compare_digest(expected, _sha256_str(operator_token or "")):
            with self._lock:
                self._audit(str(operator_id), "operator.auth", "DENIED", "INVALID_OPERATOR_TOKEN")
                self._conn.commit()
            raise TrustBoundaryError(f"Operator authentication failed for {operator_id!r}", "OPERATOR_AUTH_FAILED")

    def effective_policy(self, profile_id: str) -> dict[str, Any]:
        """Level 1 (Constitutional) ∩ Level 2 (Operational) ∩ Level 3 (Task Profile)."""
        prof = validate_profile(profile_id)
        op_allowed = set(self.operational_policy.get("allowed_actions", set()))
        op_prohibited = set(self.operational_policy.get("prohibited_actions", set()))
        all_prohibited = CONSTITUTIONAL_PROHIBITED_ACTIONS | op_prohibited | set(prof["prohibited_actions"])
        allowed = (set(prof["allowed_actions"]) & op_allowed) - all_prohibited
        return {
            **prof,
            "effective_allowed_actions": sorted(allowed),
            "effective_prohibited_actions": sorted(all_prohibited),
            "max_payload_bytes": min(int(self.operational_policy.get("max_payload_bytes", DEFAULT_MAX_PAYLOAD_BYTES)), DEFAULT_MAX_PAYLOAD_BYTES),
            "external_provider_allowed": bool(prof["external_provider_allowed"]) and bool(self.operational_policy.get("external_provider_allowed", False)),
            "authority": AUTHORITY_ZERO,
        }

    def issue_grant(
        self,
        *,
        operator_id: str,
        operator_token: str,
        agent_id: str,
        profile_id: str,
        allowed_block_ids: list[int] | None = None,
        shared_block_ids: list[int] | None = None,
        ttl_s: float = 300.0,
        max_steps: int | None = None,
        max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
        expansion_envelope: dict[str, Any] | None = None,
        allowed_os_uid: int | None = None,
        require_cas_only: bool = False,
    ) -> dict[str, Any]:
        self.verify_operator(operator_id, operator_token)
        if ttl_s <= 0:
            raise TrustBoundaryError("ttl_s must be positive", "INVALID_TTL")
        eff = self.effective_policy(profile_id)
        raw_token = f"soso_tok_{secrets.token_urlsafe(32)}"
        grant_id = f"grant_{secrets.token_hex(12)}"
        steps = min(int(max_steps), int(eff["max_steps"])) if max_steps is not None else int(eff["max_steps"])
        payload_cap = min(int(max_payload_bytes), int(eff["max_payload_bytes"]))
        envelope = expansion_envelope or {"allowed_capabilities": [], "max_ttl_s": 60.0}
        os_uid = int(allowed_os_uid) if allowed_os_uid is not None else None
        with self._lock:
            now = self._check_clock()
            self._conn.execute(
                """INSERT INTO agent_grants(
                    grant_id, agent_id, token_hash, profile_id, capabilities_json,
                    allowed_blocks_json, shared_blocks_json, max_steps, steps_used,
                    max_payload_bytes, issued_at, expires_at, deadline_at,
                    grant_revision, policy_revision, parent_grant_id, status,
                    expansion_envelope_json, allowed_os_uid, require_cas_only
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, 1, ?, NULL, 'ACTIVE', ?, ?, ?)""",
                (
                    grant_id, agent_id, _sha256_str(raw_token), profile_id,
                    json.dumps(sorted(eff["allowed_capabilities"])),
                    json.dumps(sorted(set(allowed_block_ids or []))),
                    json.dumps(sorted(set(shared_block_ids or []))),
                    steps, payload_cap, now, now + ttl_s, now + float(eff["execution_deadline_s"]),
                    self.policy_revision, json.dumps(envelope), os_uid, 1 if require_cas_only else 0,
                ),
            )
            self._audit(operator_id, "grant.issue", "ALLOWED", f"{grant_id}:{agent_id}:{profile_id}:uid={os_uid}")
            self._conn.commit()
        return {
            "grant_id": grant_id,
            "agent_id": agent_id,
            "session_token": raw_token,
            "profile_id": profile_id,
            "expires_at": now + ttl_s,
            "max_steps": steps,
            "max_payload_bytes": payload_cap,
            "allowed_os_uid": os_uid,
            "authority": AUTHORITY_ZERO,
        }

    def delegate_child_grant(
        self,
        *,
        parent_token: str,
        child_agent_id: str,
        capabilities: list[str],
        allowed_block_ids: list[int],
        ttl_s: float = 60.0,
        max_steps: int = 16,
        allowed_os_uid: int | None = None,
    ) -> dict[str, Any]:
        """Monotonic narrowing child delegation (Section 9)."""
        parent = self.authenticate_session(parent_token, required_capability="spawn_child", debit_step=True)
        eff = self.effective_policy(parent["profile_id"])
        if not eff["delegation_allowed"]:
            raise TrustBoundaryError("Profile prohibits delegation", "DELEGATION_PROHIBITED")
        parent_caps = set(parent["capabilities"])
        req_caps = set(capabilities)
        if not req_caps.issubset(parent_caps):
            raise TrustBoundaryError("Child capabilities exceed parent envelope", "MONOTONIC_NARROWING_VIOLATION")
        parent_blocks = set(parent["allowed_block_ids"])
        req_blocks = set(allowed_block_ids)
        if not req_blocks.issubset(parent_blocks):
            raise TrustBoundaryError("Child block scope exceeds parent envelope", "MONOTONIC_NARROWING_VIOLATION")
        rem_steps = max(0, int(parent["max_steps"]) - int(parent["steps_used"]))
        if max_steps <= 0 or max_steps > rem_steps:
            raise TrustBoundaryError("Child step budget exceeds parent remaining budget", "MONOTONIC_NARROWING_VIOLATION")

        child_uid = int(allowed_os_uid) if allowed_os_uid is not None else parent.get("allowed_os_uid")
        raw_token = f"soso_tok_{secrets.token_urlsafe(32)}"
        grant_id = f"grant_{secrets.token_hex(12)}"
        with self._lock:
            now = self._check_clock()
            child_exp = min(now + ttl_s, float(parent["expires_at"]))
            child_dl = min(now + float(eff["execution_deadline_s"]), float(parent["deadline_at"]))
            self._conn.execute(
                """INSERT INTO agent_grants(
                    grant_id, agent_id, token_hash, profile_id, capabilities_json,
                    allowed_blocks_json, shared_blocks_json, max_steps, steps_used,
                    max_payload_bytes, issued_at, expires_at, deadline_at,
                    grant_revision, policy_revision, parent_grant_id, status,
                    expansion_envelope_json, allowed_os_uid
                ) VALUES (?, ?, ?, ?, ?, ?, '[]', ?, 0, ?, ?, ?, ?, 1, ?, ?, 'ACTIVE', '{"allowed_capabilities":[],"max_ttl_s":0}', ?)""",
                (
                    grant_id, child_agent_id, _sha256_str(raw_token), parent["profile_id"],
                    json.dumps(sorted(req_caps)), json.dumps(sorted(req_blocks)),
                    max_steps, int(parent["max_payload_bytes"]), now, child_exp, child_dl,
                    self.policy_revision, parent["grant_id"], child_uid,
                ),
            )
            self._audit(parent["agent_id"], "grant.delegate", "ALLOWED", f"child={grant_id}:{child_agent_id}")
            self._conn.commit()
        return {
            "grant_id": grant_id, "agent_id": child_agent_id,
            "session_token": raw_token, "parent_grant_id": parent["grant_id"],
            "expires_at": child_exp, "max_steps": max_steps,
            "allowed_os_uid": child_uid, "authority": AUTHORITY_ZERO,
        }

    def authenticate_session(
        self,
        session_token: str,
        *,
        expected_agent_id: str | None = None,
        required_capability: str | None = None,
        required_action: str | None = None,
        required_block_id: int | None = None,
        nonce: str | None = None,
        debit_step: bool = False,
        now_override: float | None = None,
        peer_uid: int | None = None,
        peer_gid: int | None = None,
        peer_pid: int | None = None,
    ) -> dict[str, Any]:
        if not isinstance(session_token, str) or not session_token.startswith("soso_tok_"):
            raise TrustBoundaryError("Malformed or missing session token", "INVALID_TOKEN")
        th = _sha256_str(session_token)
        with self._lock:
            now = self._check_clock(now_override)
            row = self._conn.execute(
                "SELECT grant_id, agent_id, profile_id, capabilities_json, allowed_blocks_json, "
                "shared_blocks_json, max_steps, steps_used, max_payload_bytes, issued_at, "
                "expires_at, deadline_at, grant_revision, policy_revision, parent_grant_id, "
                "status, expansion_envelope_json, allowed_os_uid, require_cas_only FROM agent_grants WHERE token_hash=?",
                (th,),
            ).fetchone()
            if row is None:
                self._audit("unknown", "session.auth", "DENIED", f"UNKNOWN_TOKEN:uid={peer_uid}")
                self._conn.commit()
                raise TrustBoundaryError("Unrecognized session token", "AUTH_FAILED")
            g = {
                "grant_id": row[0], "agent_id": row[1], "profile_id": row[2],
                "capabilities": json.loads(row[3]), "allowed_block_ids": json.loads(row[4]),
                "shared_block_ids": json.loads(row[5]), "max_steps": int(row[6]),
                "steps_used": int(row[7]), "max_payload_bytes": int(row[8]),
                "issued_at": float(row[9]), "expires_at": float(row[10]),
                "deadline_at": float(row[11]), "grant_revision": int(row[12]),
                "policy_revision": int(row[13]), "parent_grant_id": row[14],
                "status": row[15], "expansion_envelope": json.loads(row[16]),
                "allowed_os_uid": row[17],
                "require_cas_only": bool(row[18]),
            }
            if expected_agent_id is not None and g["agent_id"] != expected_agent_id:
                self._audit(g["agent_id"], "session.auth", "DENIED", f"IDENTITY_SPOOF:{expected_agent_id}")
                self._conn.commit()
                raise TrustBoundaryError("Agent identity does not match authenticated session", "IDENTITY_MISMATCH")
            if g["allowed_os_uid"] is not None and peer_uid is not None and int(peer_uid) != int(g["allowed_os_uid"]):
                self._audit(g["agent_id"], "session.auth", "DENIED", f"PEER_UID_MISMATCH:got={peer_uid}:expected={g['allowed_os_uid']}")
                self._conn.commit()
                raise TrustBoundaryError(
                    f"Peer OS UID {peer_uid} does not match bound UID {g['allowed_os_uid']}",
                    "PEER_UID_MISMATCH",
                )
            if g["status"] != "ACTIVE":
                self._audit(g["agent_id"], "session.auth", "DENIED", f"GRANT_{g['status']}")
                self._conn.commit()
                raise TrustBoundaryError(f"Grant is {g['status']}", f"GRANT_{g['status']}")
            if now > g["expires_at"]:
                self._conn.execute("UPDATE agent_grants SET status='EXPIRED' WHERE grant_id=?", (g["grant_id"],))
                self._audit(g["agent_id"], "session.auth", "DENIED", "GRANT_EXPIRED")
                self._conn.commit()
                raise TrustBoundaryError("Grant expired", "GRANT_EXPIRED")
            if now > g["deadline_at"]:
                self._audit(g["agent_id"], "session.auth", "DENIED", "DEADLINE_EXCEEDED")
                self._conn.commit()
                raise TrustBoundaryError("Execution deadline exceeded", "DEADLINE_EXCEEDED")
            # Replay resistance
            if nonce is not None:
                dup = self._conn.execute("SELECT 1 FROM used_nonces WHERE nonce=?", (nonce,)).fetchone()
                if dup is not None:
                    self._audit(g["agent_id"], "session.replay", "DENIED", "NONCE_REPLAY")
                    self._conn.commit()
                    raise TrustBoundaryError("Replayed invocation nonce", "REPLAY_DETECTED")
                self._conn.execute("INSERT INTO used_nonces(nonce, grant_id, used_at) VALUES (?, ?, ?)", (nonce, g["grant_id"], now))
            eff = self.effective_policy(g["profile_id"])
            if required_action is not None:
                if required_action in eff["effective_prohibited_actions"] or required_action not in eff["effective_allowed_actions"]:
                    self._audit(g["agent_id"], required_action, "DENIED", "ACTION_NOT_PERMITTED")
                    self._conn.commit()
                    raise TrustBoundaryError(f"Action {required_action!r} denied by policy", "ACTION_DENIED")
            if required_capability is not None and required_capability not in g["capabilities"]:
                self._audit(g["agent_id"], f"cap:{required_capability}", "DENIED", "MISSING_CAPABILITY")
                self._conn.commit()
                raise TrustBoundaryError(f"Missing capability {required_capability!r}", "MISSING_CAPABILITY")
            if required_block_id is not None:
                if required_block_id not in g["allowed_block_ids"] and required_block_id not in g["shared_block_ids"]:
                    self._audit(g["agent_id"], f"block:{required_block_id}", "DENIED", "BLOCK_NOT_AUTHORIZED")
                    self._conn.commit()
                    raise TrustBoundaryError(f"Block {required_block_id} not authorized", "BLOCK_DENIED")
            if debit_step:
                if g["steps_used"] >= g["max_steps"]:
                    self._audit(g["agent_id"], "budget.steps", "DENIED", "STEP_BUDGET_EXHAUSTED")
                    self._conn.commit()
                    raise TrustBoundaryError("Step budget exhausted", "BUDGET_EXHAUSTED")
                g["steps_used"] += 1
                self._conn.execute("UPDATE agent_grants SET steps_used=? WHERE grant_id=?", (g["steps_used"], g["grant_id"]))
            self._conn.commit()
            return g


    # ------------------------------------------------------------------
    # R003-A — Durable Operation Idempotency, Fencing & Exactly-Once Accounting
    # ------------------------------------------------------------------
    def reserve_operation(
        self,
        *,
        grant_id: str,
        agent_id: str,
        op: str,
        idempotency_key: str,
        request_sha256: str,
        worker_epoch: str,
        lease_ttl_s: float = 30.0,
    ) -> dict[str, Any]:
        """Atomically inspect or reserve a logical operation key (OP-01, OP-03, OP-04, CL-01)."""
        with self._lock:
            now = self._check_clock()
            row = self._conn.execute(
                "SELECT agent_id, request_sha256, planned_txid, fencing_generation, owner_worker_epoch, "
                "lease_expires_at, state, budget_debited, audit_finalized, response_state, response_json "
                "FROM operation_idempotency WHERE grant_id=? AND op=? AND idempotency_key=?",
                (grant_id, op, idempotency_key),
            ).fetchone()
            if row is not None:
                r_agent, r_sha, r_txid, r_gen, r_epoch, r_lease, r_state, r_bdeb, r_afin, r_rstate, r_rjson = row
                # OP-04: Validate identity & payload digest across ALL states
                if r_agent != agent_id or r_sha != request_sha256:
                    self._audit(agent_id, f"idem:{op}", "DENIED", f"IDEMPOTENCY_PAYLOAD_MISMATCH:{idempotency_key}:{r_state}")
                    self._conn.commit()
                    raise TrustBoundaryError(
                        f"Payload or identity mismatch for idempotency_key {idempotency_key!r} (state={r_state})",
                        "IDEMPOTENCY_PAYLOAD_MISMATCH",
                    )
                return {
                    "existing": True,
                    "state": r_state,
                    "planned_txid": r_txid,
                    "fencing_generation": int(r_gen),
                    "owner_worker_epoch": r_epoch,
                    "lease_expires_at": float(r_lease),
                    "lease_expired": now > float(r_lease),
                    "budget_debited": int(r_bdeb),
                    "audit_finalized": int(r_afin),
                    "response_state": r_rstate,
                    "response_json": json.loads(r_rjson) if r_rjson else None,
                }
            planned_txid = f"op_{_sha256_str(f'{grant_id}|{op}|{idempotency_key}')[:24]}"
            self._conn.execute(
                """INSERT INTO operation_idempotency(
                    grant_id, op, idempotency_key, agent_id, request_sha256, planned_txid,
                    fencing_generation, owner_worker_epoch, lease_expires_at, state,
                    budget_debited, audit_finalized, response_state, response_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, 'IN_PROGRESS', 0, 0, 'PREPARED', NULL, ?, ?)""",
                (grant_id, op, idempotency_key, agent_id, request_sha256, planned_txid,
                 worker_epoch, now + float(lease_ttl_s), now, now),
            )
            self._conn.commit()
            return {
                "existing": False,
                "state": "IN_PROGRESS",
                "planned_txid": planned_txid,
                "fencing_generation": 1,
                "owner_worker_epoch": worker_epoch,
                "lease_expires_at": now + float(lease_ttl_s),
                "lease_expired": False,
                "budget_debited": 0,
                "audit_finalized": 0,
                "response_state": "PREPARED",
                "response_json": None,
            }

    def supersede_abandoned_operation(
        self,
        *,
        grant_id: str,
        op: str,
        idempotency_key: str,
        new_worker_epoch: str,
        lease_ttl_s: float = 30.0,
    ) -> dict[str, Any]:
        """Increment fencing_generation to supersede an abandoned/expired worker lease (CL-01)."""
        with self._lock:
            now = self._check_clock()
            row = self._conn.execute(
                "SELECT fencing_generation, planned_txid, budget_debited, audit_finalized "
                "FROM operation_idempotency WHERE grant_id=? AND op=? AND idempotency_key=?",
                (grant_id, op, idempotency_key),
            ).fetchone()
            if row is None:
                raise TrustBoundaryError("Unknown operation to supersede", "UNKNOWN_OPERATION")
            new_gen = int(row[0]) + 1
            self._conn.execute(
                "UPDATE operation_idempotency SET fencing_generation=?, owner_worker_epoch=?, "
                "lease_expires_at=?, state='IN_PROGRESS', updated_at=? "
                "WHERE grant_id=? AND op=? AND idempotency_key=?",
                (new_gen, new_worker_epoch, now + float(lease_ttl_s), now, grant_id, op, idempotency_key),
            )
            self._conn.commit()
            return {
                "fencing_generation": new_gen,
                "planned_txid": str(row[1]),
                "budget_debited": int(row[2]),
                "audit_finalized": int(row[3]),
            }

    def assert_fencing_generation(self, *, grant_id: str, op: str, idempotency_key: str, expected_generation: int) -> None:
        """Fail closed if a stale worker's fencing_generation has been superseded (CL-01)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT fencing_generation FROM operation_idempotency WHERE grant_id=? AND op=? AND idempotency_key=?",
                (grant_id, op, idempotency_key),
            ).fetchone()
            if row is None or int(row[0]) != int(expected_generation):
                raise TrustBoundaryError(
                    f"Stale worker fencing_generation {expected_generation} superseded by {row[0] if row else None}",
                    "STALE_WORKER_FENCED",
                )

    def mark_operation_failed_recoverable(self, *, grant_id: str, op: str, idempotency_key: str, expected_generation: int) -> None:
        with self._lock:
            now = self._check_clock()
            self._conn.execute(
                "UPDATE operation_idempotency SET state='FAILED_RECOVERABLE', updated_at=? "
                "WHERE grant_id=? AND op=? AND idempotency_key=? AND fencing_generation=?",
                (now, grant_id, op, idempotency_key, int(expected_generation)),
            )
            self._conn.commit()

    def finalize_operation(
        self,
        *,
        grant_id: str,
        op: str,
        idempotency_key: str,
        expected_generation: int,
        response: dict[str, Any],
        debit_step: bool = True,
        audit_actor: str = "",
        audit_action: str = "",
        audit_reason: str = "",
    ) -> dict[str, Any]:
        """Exactly-once budget debit, durable audit finalization, and COMMITTED response caching (OP-06, CL-01)."""
        with self._lock:
            self.assert_fencing_generation(
                grant_id=grant_id, op=op, idempotency_key=idempotency_key, expected_generation=expected_generation,
            )
            now = self._check_clock()
            row = self._conn.execute(
                "SELECT budget_debited, audit_finalized FROM operation_idempotency "
                "WHERE grant_id=? AND op=? AND idempotency_key=?",
                (grant_id, op, idempotency_key),
            ).fetchone()
            bdeb, afin = int(row[0]), int(row[1])
            if debit_step and bdeb == 0:
                grow = self._conn.execute("SELECT steps_used, max_steps FROM agent_grants WHERE grant_id=?", (grant_id,)).fetchone()
                if grow is not None:
                    used, max_s = int(grow[0]), int(grow[1])
                    if used >= max_s:
                        raise TrustBoundaryError("Step budget exhausted", "BUDGET_EXHAUSTED")
                    self._conn.execute("UPDATE agent_grants SET steps_used=? WHERE grant_id=?", (used + 1, grant_id))
                bdeb = 1
            if audit_action and afin == 0:
                self._audit(audit_actor or grant_id, audit_action, "ALLOWED", audit_reason)
                afin = 1
            self._conn.execute(
                "UPDATE operation_idempotency SET state='COMMITTED', budget_debited=?, audit_finalized=?, "
                "response_state='PREPARED', response_json=?, updated_at=? "
                "WHERE grant_id=? AND op=? AND idempotency_key=? AND fencing_generation=?",
                (bdeb, afin, json.dumps(response, sort_keys=True, default=str), now,
                 grant_id, op, idempotency_key, int(expected_generation)),
            )
            self._conn.commit()
            return response

    def mark_response_transmitted(self, *, grant_id: str, op: str, idempotency_key: str) -> None:
        with self._lock:
            now = self._check_clock()
            self._conn.execute(
                "UPDATE operation_idempotency SET response_state='TRANSMITTED', updated_at=? "
                "WHERE grant_id=? AND op=? AND idempotency_key=? AND response_state='PREPARED'",
                (now, grant_id, op, idempotency_key),
            )
            self._conn.commit()

    def acknowledge_response(self, *, grant_id: str, idempotency_key: str) -> dict[str, Any]:
        """Explicit operation-specific CLIENT_ACKNOWLEDGED transition (CL-04)."""
        with self._lock:
            now = self._check_clock()
            cur = self._conn.execute(
                "UPDATE operation_idempotency SET response_state='CLIENT_ACKNOWLEDGED', updated_at=? "
                "WHERE grant_id=? AND idempotency_key=? AND state='COMMITTED'",
                (now, grant_id, idempotency_key),
            )
            if cur.rowcount == 0:
                raise TrustBoundaryError(
                    f"No committed operation found for idempotency_key {idempotency_key!r}",
                    "UNKNOWN_OPERATION",
                )
            self._conn.commit()
            return {"idempotency_key": idempotency_key, "response_state": "CLIENT_ACKNOWLEDGED"}

    # ------------------------------------------------------------------
    # G449-D003 — Durable Governed Case Block Allocation (1984..2047)
    # ------------------------------------------------------------------
    def allocate_case_block(
        self,
        *,
        case_id: str,
        agent_id: str,
        grant_id: str,
        invocation_id: str,
        parent_grant_id: str | None = None,
        case_revision: int = 1,
    ) -> dict[str, Any]:
        """Atomically allocate or rebind a single workspace block in 1984..2047 (slot 0..63).

        - Never monopolizes all 64 blocks.
        - Never silently swallows ownership conflicts or overwrites unfinished investigations.
        - Fails explicitly with CASE_CAPACITY_EXHAUSTED when all 64 slots are held.
        """
        with self._lock:
            if self._conn.in_transaction:
                self._conn.commit()
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                now = self._check_clock()
                # 1. Check if this case_id already holds a non-RELEASED slot
                existing = self._conn.execute(
                    "SELECT slot_index, block_id, agent_id, grant_id, status, case_revision "
                    "FROM case_block_allocations WHERE case_id=? AND status != 'RELEASED'",
                    (case_id,),
                ).fetchone()
                if existing is not None:
                    slot_idx, bid, owner_agent, owner_grant, st, prev_rev = existing
                    authorized_reuse = (owner_agent == agent_id) or (
                        parent_grant_id is not None and owner_grant == parent_grant_id
                    )
                    if not authorized_reuse:
                        self._audit(agent_id, "case.allocate", "DENIED", f"CASE_OWNERSHIP_CONFLICT:{case_id}:owner={owner_agent}")
                        self._conn.commit()
                        raise TrustBoundaryError(
                            f"Case {case_id!r} on block {bid} is owned by {owner_agent!r}, not {agent_id!r}",
                            "CASE_OWNERSHIP_CONFLICT",
                        )
                    self._conn.execute(
                        "UPDATE case_block_allocations SET case_revision=?, invocation_id=?, "
                        "status='ACTIVE', updated_at=? WHERE slot_index=?",
                        (max(int(prev_rev), int(case_revision)), invocation_id, now, slot_idx),
                    )
                    self._audit(agent_id, "case.allocate", "ALLOWED", f"rebind:{case_id}:slot={slot_idx}:block={bid}")
                    self._conn.commit()
                    return {
                        "slot_index": int(slot_idx), "block_id": int(bid),
                        "case_id": case_id, "agent_id": owner_agent,
                        "reused_released": False, "rebound_existing": True,
                    }

                # 2. Find lowest free or RELEASED slot in 0..63
                rows = self._conn.execute(
                    "SELECT slot_index, status FROM case_block_allocations"
                ).fetchall()
                by_slot = {int(r[0]): str(r[1]) for r in rows}
                chosen: int | None = None
                reused_released = False
                for idx in range(64):
                    st = by_slot.get(idx)
                    if st is None:
                        chosen = idx
                        reused_released = False
                        break
                    if st == "RELEASED":
                        chosen = idx
                        reused_released = True
                        break

                if chosen is None:
                    self._audit(agent_id, "case.allocate", "DENIED", f"CASE_CAPACITY_EXHAUSTED:{case_id}")
                    self._conn.commit()
                    raise TrustBoundaryError(
                        "All 64 investigation workspace blocks (1984..2047) are allocated; release completed/abandoned cases first",
                        "CASE_CAPACITY_EXHAUSTED",
                    )

                bid = 1984 + chosen
                self._conn.execute(
                    """INSERT INTO case_block_allocations(
                        slot_index, block_id, case_id, case_revision, agent_id, grant_id,
                        invocation_id, status, allocated_at, updated_at, released_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, NULL)
                    ON CONFLICT(slot_index) DO UPDATE SET
                        case_id=excluded.case_id,
                        case_revision=excluded.case_revision,
                        agent_id=excluded.agent_id,
                        grant_id=excluded.grant_id,
                        invocation_id=excluded.invocation_id,
                        status='ACTIVE',
                        allocated_at=excluded.allocated_at,
                        updated_at=excluded.updated_at,
                        released_at=NULL""",
                    (chosen, bid, case_id, int(case_revision), agent_id, grant_id, invocation_id, now, now),
                )
                self._audit(agent_id, "case.allocate", "ALLOWED", f"new:{case_id}:slot={chosen}:block={bid}:reused={reused_released}")
                self._conn.commit()
                return {
                    "slot_index": chosen, "block_id": bid,
                    "case_id": case_id, "agent_id": agent_id,
                    "reused_released": reused_released, "rebound_existing": False,
                }
            except TrustBoundaryError:
                raise
            except BaseException:
                self._conn.rollback()
                raise

    def update_case_allocation(self, slot_index: int, case_id: str, *, case_revision: int, status: str) -> None:
        mapped = "HOLD" if status == "HOLD" else ("COMPLETED" if status in ("COMPLETED", "UNRESOLVED", "EXPIRED", "DENIED") else "ACTIVE")
        with self._lock:
            now = self._check_clock()
            self._conn.execute(
                "UPDATE case_block_allocations SET case_revision=?, status=?, updated_at=? "
                "WHERE slot_index=? AND case_id=?",
                (int(case_revision), mapped, now, int(slot_index), case_id),
            )
            self._conn.commit()

    def release_case_block(self, case_id: str, *, actor_id: str, is_operator: bool = False) -> dict[str, Any]:
        """Controlled release of a COMPLETED or ABANDONED investigation workspace slot.

        Preserves unfinished ACTIVE and HOLD investigations unless explicitly operator-overridden.
        """
        with self._lock:
            now = self._check_clock()
            row = self._conn.execute(
                "SELECT slot_index, block_id, agent_id, status FROM case_block_allocations "
                "WHERE case_id=? AND status != 'RELEASED'",
                (case_id,),
            ).fetchone()
            if row is None:
                raise TrustBoundaryError(f"No active/held/completed allocation for case {case_id!r}", "CASE_NOT_FOUND")
            slot_idx, bid, owner_agent, st = int(row[0]), int(row[1]), str(row[2]), str(row[3])
            if not is_operator and owner_agent != actor_id:
                self._audit(actor_id, "case.release", "DENIED", f"CASE_OWNERSHIP_CONFLICT:{case_id}")
                self._conn.commit()
                raise TrustBoundaryError(f"Case {case_id!r} owned by {owner_agent!r}", "CASE_OWNERSHIP_CONFLICT")
            if st in ("ACTIVE", "HOLD") and not is_operator:
                self._audit(actor_id, "case.release", "DENIED", f"UNFINISHED_CASE_PROTECTED:{case_id}:{st}")
                self._conn.commit()
                raise TrustBoundaryError(
                    f"Cannot release unfinished case {case_id!r} in status {st}; operator override required",
                    "UNFINISHED_CASE_PROTECTED",
                )
            self._conn.execute(
                "UPDATE case_block_allocations SET status='RELEASED', updated_at=?, released_at=? WHERE slot_index=?",
                (now, now, slot_idx),
            )
            self._audit(actor_id, "case.release", "ALLOWED", f"case={case_id}:slot={slot_idx}:block={bid}:prev={st}")
            self._conn.commit()
            return {"case_id": case_id, "slot_index": slot_idx, "block_id": bid, "previous_status": st, "allocation_status": "RELEASED"}

    def reconcile_abandoned_allocations(self) -> list[dict[str, Any]]:
        """Mark ACTIVE allocations whose grants are REVOKED/EXPIRED/TERMINATED as ABANDONED.

        HOLD cases and acknowledged evidence are strictly preserved untouched.
        """
        reconciled: list[dict[str, Any]] = []
        with self._lock:
            now = self._check_clock()
            rows = self._conn.execute(
                "SELECT a.slot_index, a.block_id, a.case_id, a.agent_id, a.grant_id, g.status, g.expires_at "
                "FROM case_block_allocations a LEFT JOIN agent_grants g ON a.grant_id = g.grant_id "
                "WHERE a.status = 'ACTIVE'"
            ).fetchall()
            for slot_idx, bid, cid, aid, gid, gst, gexp in rows:
                expired = gexp is not None and now > float(gexp)
                if gst in ("REVOKED", "TERMINATED", "EXPIRED") or gst is None or expired:
                    self._conn.execute(
                        "UPDATE case_block_allocations SET status='ABANDONED', updated_at=? WHERE slot_index=?",
                        (now, int(slot_idx)),
                    )
                    self._audit("suit_service", "case.reconcile_abandoned", "ALLOWED", f"case={cid}:slot={slot_idx}:grant_status={gst}")
                    reconciled.append({"slot_index": int(slot_idx), "block_id": int(bid), "case_id": cid, "agent_id": aid})
            self._conn.commit()
        return reconciled

    def list_case_allocations(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT slot_index, block_id, case_id, case_revision, agent_id, grant_id, "
                "invocation_id, status, allocated_at, updated_at, released_at "
                "FROM case_block_allocations ORDER BY slot_index ASC"
            ).fetchall()
        return [
            {
                "slot_index": int(r[0]), "block_id": int(r[1]), "case_id": r[2],
                "case_revision": int(r[3]), "agent_id": r[4], "grant_id": r[5],
                "invocation_id": r[6], "status": r[7], "allocated_at": r[8],
                "updated_at": r[9], "released_at": r[10],
            }
            for r in rows
        ]

    def revoke_grant(self, *, operator_id: str, operator_token: str, grant_id: str, reason: str = "operator_revocation") -> list[str]:
        """Durably revoke a grant and cascade revocation to all child grants."""
        self.verify_operator(operator_id, operator_token)
        revoked: list[str] = []
        with self._lock:
            queue = [grant_id]
            while queue:
                gid = queue.pop(0)
                cur = self._conn.execute("UPDATE agent_grants SET status='REVOKED' WHERE grant_id=?", (gid,))
                if cur.rowcount:
                    revoked.append(gid)
                children = [r[0] for r in self._conn.execute("SELECT grant_id FROM agent_grants WHERE parent_grant_id=?", (gid,)).fetchall()]
                queue.extend(children)
            self._audit(operator_id, "grant.revoke", "ALLOWED", f"revoked={','.join(revoked)}:{reason}")
            self._conn.commit()
        return revoked

    def cancel_grant_tree(self, *, actor_token_or_op: tuple[str, str] | str, grant_id: str, reason: str = "cancelled") -> list[str]:
        """Propagate cancellation across a grant and its delegated children."""
        if isinstance(actor_token_or_op, tuple):
            self.verify_operator(actor_token_or_op[0], actor_token_or_op[1])
            actor = actor_token_or_op[0]
        else:
            g = self.authenticate_session(actor_token_or_op)
            actor = g["agent_id"]
        cancelled: list[str] = []
        with self._lock:
            now = self._check_clock()
            queue = [grant_id]
            while queue:
                gid = queue.pop(0)
                self._conn.execute(
                    "INSERT OR REPLACE INTO cancellations(grant_id, cancelled_by, reason, cancelled_at) VALUES (?, ?, ?, ?)",
                    (gid, actor, reason, now),
                )
                self._conn.execute("UPDATE agent_grants SET status='TERMINATED' WHERE grant_id=?", (gid,))
                cancelled.append(gid)
                children = [r[0] for r in self._conn.execute("SELECT grant_id FROM agent_grants WHERE parent_grant_id=?", (gid,)).fetchall()]
                queue.extend(children)
            self._audit(actor, "grant.cancel", "ALLOWED", f"cancelled={','.join(cancelled)}")
            self._conn.commit()
        return cancelled

    def request_capability_expansion(
        self,
        *,
        session_token: str,
        capability: str,
        ttl_s: float,
        justification: str,
        evidence_refs: list[str] | None = None,
        request_id_override: str | None = None,
    ) -> dict[str, Any]:
        """Dynamic governance (Section 8): deterministic approval ONLY within operator envelope."""
        g = self.authenticate_session(session_token)
        if capability in CONSTITUTIONAL_PROHIBITED_ACTIONS or capability == "authority.escalate":
            raise TrustBoundaryError("Constitutional prohibition cannot be expanded", "CONSTITUTIONAL_VIOLATION")
        req_id = str(request_id_override) if request_id_override else f"expreq_{secrets.token_hex(8)}"
        env = g["expansion_envelope"] or {}
        env_caps = set(env.get("allowed_capabilities") or [])
        max_ttl = float(env.get("max_ttl_s", 0.0))
        with self._lock:
            now = self._check_clock()
            if capability in env_caps and 0 < ttl_s <= max_ttl:
                new_caps = sorted(set(g["capabilities"]) | {capability})
                new_rev = g["grant_revision"] + 1
                self._conn.execute(
                    "UPDATE agent_grants SET capabilities_json=?, grant_revision=?, expires_at=MIN(expires_at, ?) WHERE grant_id=?",
                    (json.dumps(new_caps), new_rev, max(g["expires_at"], now + ttl_s), g["grant_id"]),
                )
                self._conn.execute(
                    "INSERT INTO expansion_requests VALUES (?, ?, ?, ?, ?, ?, ?, 'APPROVED_WITHIN_ENVELOPE', 'deterministic_suit_policy', ?)",
                    (req_id, g["grant_id"], g["agent_id"], capability, ttl_s, justification, json.dumps(evidence_refs or []), now),
                )
                self._audit(g["agent_id"], f"expand:{capability}", "APPROVED_WITHIN_ENVELOPE", req_id)
                self._conn.commit()
                return {"request_id": req_id, "expansion_status": "APPROVED_WITHIN_ENVELOPE", "status": "APPROVED_WITHIN_ENVELOPE", "grant_revision": new_rev, "capabilities": new_caps, "authority": AUTHORITY_ZERO}
            self._conn.execute(
                "INSERT INTO expansion_requests VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING_OPERATOR_APPROVAL', NULL, ?)",
                (req_id, g["grant_id"], g["agent_id"], capability, ttl_s, justification, json.dumps(evidence_refs or []), now),
            )
            self._audit(g["agent_id"], f"expand:{capability}", "PENDING_OPERATOR_APPROVAL", f"out_of_envelope:{req_id}")
            self._conn.commit()
            return {"request_id": req_id, "expansion_status": "PENDING_OPERATOR_APPROVAL", "status": "PENDING_OPERATOR_APPROVAL", "authority": AUTHORITY_ZERO}

    def approve_expansion_as_operator(self, *, operator_id: str, operator_token: str, request_id: str) -> dict[str, Any]:
        self.verify_operator(operator_id, operator_token)
        with self._lock:
            row = self._conn.execute(
                "SELECT grant_id, capability, status FROM expansion_requests WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if row is None:
                raise TrustBoundaryError(f"Unknown expansion request {request_id!r}", "UNKNOWN_REQUEST")
            gid, cap, st = row
            if st != "PENDING_OPERATOR_APPROVAL":
                raise TrustBoundaryError(f"Request {request_id!r} not pending (status={st})", "INVALID_STATE")
            grow = self._conn.execute("SELECT capabilities_json, grant_revision, agent_id FROM agent_grants WHERE grant_id=?", (gid,)).fetchone()
            new_caps = sorted(set(json.loads(grow[0])) | {cap})
            new_rev = int(grow[1]) + 1
            self._conn.execute("UPDATE agent_grants SET capabilities_json=?, grant_revision=? WHERE grant_id=?", (json.dumps(new_caps), new_rev, gid))
            self._conn.execute("UPDATE expansion_requests SET status='APPROVED_BY_OPERATOR', decided_by=? WHERE request_id=?", (operator_id, request_id))
            self._audit(operator_id, f"expand.approve:{cap}", "ALLOWED", request_id)
            self._conn.commit()
            return {"request_id": request_id, "status": "APPROVED_BY_OPERATOR", "grant_revision": new_rev, "capabilities": new_caps, "authority": AUTHORITY_ZERO}

    def issue_sab_attestation(self, session_token: str, *, case_id: str, case_revision: int) -> dict[str, Any]:
        """Issue an HMAC-SHA256 Suit attestation replacing bare caller booleans on SAB U36-U42."""
        g = self.authenticate_session(session_token)
        msg = f"{g['grant_id']}|{g['agent_id']}|{case_id}|{case_revision}|{AUTHORITY_ZERO}"
        sig = hmac.new(self._hmac_secret, msg.encode("utf-8"), hashlib.sha256).hexdigest()
        return {
            "grant_id": g["grant_id"], "agent_id": g["agent_id"],
            "case_id": case_id, "case_revision": case_revision,
            "authority": AUTHORITY_ZERO, "hmac_sha256": sig,
        }

    def verify_sab_attestation(self, attestation: dict[str, Any], *, case_id: str, case_revision: int) -> bool:
        if not isinstance(attestation, dict):
            return False
        if attestation.get("authority") != AUTHORITY_ZERO:
            return False
        if attestation.get("case_id") != case_id or attestation.get("case_revision") != case_revision:
            return False
        msg = f"{attestation.get('grant_id')}|{attestation.get('agent_id')}|{case_id}|{case_revision}|{AUTHORITY_ZERO}"
        expected = hmac.new(self._hmac_secret, msg.encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, str(attestation.get("hmac_sha256", "")))

    def send_agent_message(self, *, sender_token: str, recipient_agent_id: str, payload: dict[str, Any], msg_id_override: str | None = None, debit_step: bool = True) -> dict[str, Any]:
        g = self.authenticate_session(sender_token, required_capability="agent.message", required_action="agent.message", debit_step=debit_step)
        msg_id = str(msg_id_override) if msg_id_override else f"msg_{secrets.token_hex(8)}"
        with self._lock:
            now = self._check_clock()
            self._conn.execute(
                "INSERT INTO agent_messages VALUES (?, ?, ?, ?, ?, ?)",
                (msg_id, g["grant_id"], g["agent_id"], recipient_agent_id, json.dumps(payload, sort_keys=True), now),
            )
            self._audit(g["agent_id"], "agent.message", "ALLOWED", f"to={recipient_agent_id}:{msg_id}")
            self._conn.commit()
        return {"msg_id": msg_id, "sender": g["agent_id"], "recipient": recipient_agent_id, "authority": AUTHORITY_ZERO}

    def read_agent_messages(self, *, recipient_token: str) -> list[dict[str, Any]]:
        g = self.authenticate_session(recipient_token)
        with self._lock:
            rows = self._conn.execute(
                "SELECT msg_id, sender_agent_id, payload_json, created_at FROM agent_messages WHERE recipient_agent_id=? ORDER BY created_at ASC",
                (g["agent_id"],),
            ).fetchall()
        return [{"msg_id": r[0], "sender": r[1], "payload": json.loads(r[2]), "created_at": r[3]} for r in rows]

    def get_audit_log(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT seq, ts, actor_id, action, decision, reason, policy_revision, prev_hash, entry_hash "
                "FROM trust_audit_log ORDER BY seq DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [
            {"seq": r[0], "ts": r[1], "actor_id": r[2], "action": r[3], "decision": r[4],
             "reason": r[5], "policy_revision": r[6], "prev_hash": r[7], "entry_hash": r[8]}
            for r in reversed(rows)
        ]


# ---------------------------------------------------------------------------
# Section 3 & 20 — Local Trusted Suit Service (Unix Socket) & Restricted Worker / Muse Client
# ---------------------------------------------------------------------------
class TrustedSuitService:
    """Lightweight local Unix-domain-socket Suit Service brokering all protected resources.

    Restricted cognitive workers and Muse connect ONLY via socket_path with an authenticated
    session_token and NEVER hold DB handles, CRAM-PU references, or operator tokens.

    Access policy (G449-D004):
      - Protected data (`protected_data/`) is strictly 0700; `suit_grants.db` is strictly 0600.
      - Socket defaults to 0600 (single-UID) or 0660 when `socket_group` is configured for
        distinct restricted OS worker identities. World-writable socket modes (0o002) are rejected.
      - Every connection's Unix peer credentials (`SO_PEERCRED`: pid, uid, gid) are evaluated
        against `allowed_peer_uids`, `allowed_peer_gids`, `agent_uid_bindings`, and per-grant
        `allowed_os_uid`.
    """

    def __init__(
        self,
        state_dir: Path,
        *,
        operator_tokens: dict[str, str],
        socket_path: Path | None = None,
        socket_group: str | int | None = None,
        socket_mode: int | None = None,
        allowed_peer_uids: set[int] | None = None,
        allowed_peer_gids: set[int] | None = None,
        agent_uid_bindings: dict[str, int] | None = None,
        conn_timeout_s: float = 2.0,
        awareness_enabled: bool = True,
    ) -> None:
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.socket_path = Path(socket_path) if socket_path else (self.state_dir / "soso_suit.sock")
        self.socket_group = socket_group
        if socket_mode is not None:
            if socket_mode & 0o002:
                raise ValueError("World-writable Unix socket mode (0o002) is prohibited")
            self.socket_mode = int(socket_mode)
        else:
            self.socket_mode = 0o660 if socket_group is not None else 0o600
        self.allowed_peer_uids = set(allowed_peer_uids) if allowed_peer_uids is not None else None
        self.allowed_peer_gids = set(allowed_peer_gids) if allowed_peer_gids is not None else None
        self.agent_uid_bindings = dict(agent_uid_bindings or {})
        self.conn_timeout_s = float(conn_timeout_s)
        self.awareness_enabled = bool(awareness_enabled)
        self.grant_store = DurableGrantStore(self.state_dir / "suit_grants.db", operator_tokens=operator_tokens)
        self._admin_token = f"internal_crampu_{secrets.token_hex(16)}"
        self._runtime_ctx = None
        self._ctrl = None
        self._closet = None
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._lock = threading.RLock()
        self._conn_sem = threading.BoundedSemaphore(32)
        self._service_epoch = f"epoch_{secrets.token_hex(8)}"
        self._internal_hmac_key = secrets.token_bytes(32)
        self._consumed_internal_jtis: set[str] = set()
        self._internal_tok_lock = threading.Lock()
        self._inflight_lock = threading.Lock()
        self._inflight_conds: dict[tuple[str, str, str], threading.Condition] = {}

    def _resolve_socket_gid(self) -> int | None:
        if self.socket_group is None:
            return None
        if isinstance(self.socket_group, int):
            return self.socket_group
        return int(grp.getgrnam(str(self.socket_group)).gr_gid)

    def start(self) -> "TrustedSuitService":
        from build040_runtime.standalone import local_runtime

        self._runtime_ctx = local_runtime(
            self.state_dir / "protected_data",
            self._admin_token,
            require_suit_token=self._validate_internal_token,
        )
        self._ctrl, self._closet, _ = self._runtime_ctx.__enter__()
        self._closet.suit._internal_token_issuer = self._issue_internal_token_for_suit
        # Protect database directory & grant DB permissions strictly (owner-only)
        os.chmod(self.state_dir / "protected_data", 0o700)
        try:
            os.chmod(self.state_dir / "suit_grants.db", 0o600)
        except OSError:
            pass
        # Reconcile any abandoned ACTIVE case allocations after restart (preserving HOLD)
        self.grant_store.reconcile_abandoned_allocations()
        self._reconcile_pending_audit_finalizations()

        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        gid = self._resolve_socket_gid()
        if gid is not None:
            try:
                if self.socket_path.parent != (self.state_dir / "protected_data"):
                    os.chown(self.socket_path.parent, -1, gid)
                    os.chmod(self.socket_path.parent, 0o750)
            except OSError:
                pass

        if self.socket_path.exists():
            self.socket_path.unlink()
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(self.socket_path))
        if gid is not None:
            os.chown(self.socket_path, -1, gid)
        os.chmod(self.socket_path, self.socket_mode)
        self._sock.listen(32)
        self._sock.settimeout(0.25)
        self._running = True
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()
        return self


    def issue_internal_token(
        self,
        *,
        op: str,
        block_id: int,
        grant_id: str,
        invocation_id: str,
        idempotency_key: str,
        tx_phase: str = "pre_write",
        ttl_s: float = 5.0,
    ) -> str:
        """Issue a short-lived, single-use, operation-bound internal Suit token (OP-10, CL-03)."""
        if tx_phase not in ("pre_write", "commit", "persist"):
            raise TrustBoundaryError(f"Invalid internal token phase: {tx_phase!r}", "INVALID_TOKEN_PHASE")
        jti = secrets.token_hex(12)
        exp = time.time() + float(ttl_s)
        claims = {
            "jti": jti,
            "op": op,
            "block_id": int(block_id),
            "grant_id": grant_id,
            "invocation_id": invocation_id,
            "idempotency_key": idempotency_key,
            "policy_revision": int(self.grant_store.policy_revision),
            "expires_at": exp,
            "tx_phase": tx_phase,
        }
        raw = json.dumps(claims, sort_keys=True, separators=(",", ":"))
        sig = hmac.new(self._internal_hmac_key, raw.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"soso_int_{raw}|{sig}"

    def _issue_internal_token_for_suit(self, *, op: str, block_id: int, agent_id: str) -> str:
        return self.issue_internal_token(
            op=op, block_id=block_id, grant_id=f"svc:{agent_id}",
            invocation_id=f"inv_{secrets.token_hex(6)}", idempotency_key=f"int_{secrets.token_hex(6)}",
            tx_phase="persist" if agent_id == "SUIT_CASE_PERSIST" else "pre_write",
        )

    def _validate_internal_token(self, token: str | None, agent_id: str, op: str, block_id: int) -> None:
        """Validate & consume a single-use scoped internal Suit token (OP-10, CL-03)."""
        if not isinstance(token, str) or not token.startswith("soso_int_") or "|" not in token:
            raise TrustBoundaryError("Missing or malformed internal Suit token", "INTERNAL_TOKEN_REQUIRED")
        body, sig = token[len("soso_int_"):].rsplit("|", 1)
        expected_sig = hmac.new(self._internal_hmac_key, body.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_sig, sig):
            raise TrustBoundaryError("Invalid internal Suit token signature", "INTERNAL_TOKEN_INVALID")
        claims = json.loads(body)
        if time.time() > float(claims["expires_at"]):
            raise TrustBoundaryError("Internal Suit token expired", "INTERNAL_TOKEN_EXPIRED")
        if claims["op"] != op or int(claims["block_id"]) != int(block_id):
            raise TrustBoundaryError("Internal Suit token scope mismatch", "INTERNAL_TOKEN_SCOPE_MISMATCH")
        if int(claims["policy_revision"]) != int(self.grant_store.policy_revision):
            raise TrustBoundaryError("Internal Suit token policy revision mismatch", "INTERNAL_TOKEN_POLICY_MISMATCH")
        jti = str(claims["jti"])
        with self._internal_tok_lock:
            if jti in self._consumed_internal_jtis:
                raise TrustBoundaryError("Internal Suit token already consumed (single-use)", "INTERNAL_TOKEN_REPLAY")
            self._consumed_internal_jtis.add(jti)
            if len(self._consumed_internal_jtis) > 10000:
                self._consumed_internal_jtis.clear()


    def _reconcile_pending_audit_finalizations(self) -> int:
        """Recover operations interrupted after protected effect commit but before audit finalization (SUIT-04)."""
        recovered = 0
        with self.grant_store._lock:
            rows = self.grant_store._conn.execute(
                "SELECT grant_id, op, idempotency_key, agent_id, planned_txid, fencing_generation "
                "FROM operation_idempotency WHERE state='PENDING_FINALIZATION' OR (state='COMMITTED' AND audit_finalized=0)"
            ).fetchall()
        for gid, op, idem_key, aid, txid, gen in rows:
            tx_info = self._ctrl.lookup_committed_tx(txid) if op == "memory_write" else None
            if op == "memory_write" and tx_info is not None:
                corr_id = f"corr_rec_{txid[:16]}"
                self.grant_store.record_enforcement(
                    correlation_id=corr_id, actor_id=aid, grant_id=gid, operation=op,
                    enforced_outcome="ALLOWED_RECOVERED", side_effects_occurred=True,
                    txid=txid, block_id=tx_info["block_id"], revision=tx_info["revision"],
                )
                with self.grant_store._lock:
                    self.grant_store._audit(aid, f"{op}.audit_recovered", "ALLOWED", f"txid={txid}:idem={idem_key}", correlation_id=corr_id, grant_id=gid, txid=txid)
                    self.grant_store._conn.execute(
                        "UPDATE operation_idempotency SET state='COMMITTED', audit_finalized=1, updated_at=? "
                        "WHERE grant_id=? AND op=? AND idempotency_key=?",
                        (_now_ts(), gid, op, idem_key),
                    )
                    self.grant_store._conn.commit()
                recovered += 1
        return recovered

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass
        if self._runtime_ctx is not None:
            self._runtime_ctx.__exit__(None, None, None)
            self._runtime_ctx = None
        self.grant_store.close()

    def __enter__(self) -> "TrustedSuitService":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()

    def _serve_loop(self) -> None:
        while self._running:
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if not self._conn_sem.acquire(blocking=False):
                try:
                    resp = _envelope_error("SERVICE_BUSY", "Maximum concurrent connections reached")
                    conn.sendall((json.dumps(resp, sort_keys=True) + "\n").encode("utf-8"))
                except OSError:
                    pass
                finally:
                    conn.close()
                continue
            t = threading.Thread(target=self._handle_conn_worker, args=(conn,), daemon=True)
            t.start()

    def _handle_conn_worker(self, conn: socket.socket) -> None:
        try:
            self._handle_conn(conn)
        finally:
            try:
                conn.close()
            except OSError:
                pass
            self._conn_sem.release()

    def _check_peer_policy(self, peer_pid: int | None, peer_uid: int | None, peer_gid: int | None) -> None:
        if self.allowed_peer_uids is not None and (peer_uid is None or peer_uid not in self.allowed_peer_uids):
            with self.grant_store._lock:
                self.grant_store._audit(f"uid:{peer_uid}", "socket.connect", "DENIED", f"PEER_UID_NOT_ALLOWED:pid={peer_pid}:gid={peer_gid}")
                self.grant_store._conn.commit()
            raise TrustBoundaryError(f"OS peer UID {peer_uid} is not permitted on this Suit socket", "PEER_CRED_DENIED")
        if self.allowed_peer_gids is not None and (peer_gid is None or peer_gid not in self.allowed_peer_gids):
            with self.grant_store._lock:
                self.grant_store._audit(f"uid:{peer_uid}", "socket.connect", "DENIED", f"PEER_GID_NOT_ALLOWED:pid={peer_pid}:gid={peer_gid}")
                self.grant_store._conn.commit()
            raise TrustBoundaryError(f"OS peer GID {peer_gid} is not permitted on this Suit socket", "PEER_CRED_DENIED")

    def _emit_awareness(self, **kwargs: Any) -> None:
        if not self.awareness_enabled:
            return
        self.grant_store.record_awareness(**kwargs)

    def _handle_conn(self, conn: socket.socket) -> None:
        conn.settimeout(self.conn_timeout_s)
        peer_pid, peer_uid, peer_gid = _get_peer_credentials(conn)
        corr_id = f"corr_{secrets.token_hex(12)}"
        self.grant_store.set_current_correlation(corr_id, None)
        try:
            try:
                self._check_peer_policy(peer_pid, peer_uid, peer_gid)
            except TrustBoundaryError as exc:
                if self.awareness_enabled:
                    try:
                        self.grant_store.record_awareness(
                            direction="ingress", actor_id=f"uid:{peer_uid}", operation="socket.connect",
                            ref_digest=_sha256_str(f"peer:{peer_uid}:{peer_gid}"),
                            correlation_id=corr_id, peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
                            checkpoint_stage="ingress",
                        )
                    except sqlite3.Error:
                        pass
                resp = _envelope_denied(exc.code, str(exc), extra={"correlation_id": corr_id})
                try:
                    self.grant_store.record_enforcement(
                        correlation_id=corr_id, actor_id=f"uid:{peer_uid}", operation="socket.connect",
                        enforced_outcome="DENIED", side_effects_occurred=False,
                    )
                    if self.awareness_enabled:
                        self.grant_store.record_awareness(
                            direction="egress", actor_id=f"uid:{peer_uid}", operation="socket.connect",
                            ref_digest=_sha256_str(json.dumps(resp, sort_keys=True)),
                            correlation_id=corr_id, peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
                            checkpoint_stage="egress",
                        )
                except sqlite3.Error:
                    pass
                try:
                    conn.sendall((json.dumps(resp, sort_keys=True) + "\n").encode("utf-8"))
                except OSError:
                    pass
                return

            data = b""
            try:
                while b"\n" not in data and len(data) < 256 * 1024:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
            except socket.timeout:
                resp = _envelope_error("REQUEST_TIMEOUT", "Incomplete request timed out on local socket")
                resp["correlation_id"] = corr_id
                try:
                    conn.sendall((json.dumps(resp, sort_keys=True) + "\n").encode("utf-8"))
                except OSError:
                    pass
                return
            if not data:
                return

            op_name = "unknown"
            actor_hint = f"uid:{peer_uid}"
            try:
                req = json.loads(data.decode("utf-8").strip())
                if not isinstance(req, dict):
                    raise ValueError("Request payload must be a JSON object")
                op_name = str(req.get("op", "unknown"))
                sanitized_digest = _sha256_str(json.dumps({k: v for k, v in req.items() if k != "session_token"}, sort_keys=True, default=str))
                # SUIT-01/02: Mandatory pre-auth ingress awareness across ALL 11 RPCs
                self._emit_awareness(
                    direction="ingress", actor_id=actor_hint, operation=op_name,
                    ref_digest=sanitized_digest, correlation_id=corr_id,
                    payload_bytes=len(data), case_id=str(req["case_id"]) if "case_id" in req else None,
                    peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid, checkpoint_stage="ingress",
                )
                resp = self._dispatch(req, peer_pid=peer_pid, peer_uid=peer_uid, peer_gid=peer_gid, correlation_id=corr_id)
                resp["correlation_id"] = corr_id
                # Enforcement plane record for protected operations
                if op_name in ("memory_write", "memory_read", "run_investigation", "release_case", "send_message", "request_expansion", "cancel"):
                    side_eff = resp.get("status") == "OK" and op_name in ("memory_write", "run_investigation", "release_case", "send_message", "cancel")
                    self.grant_store.record_enforcement(
                        correlation_id=corr_id,
                        actor_id=str(resp.get("requesting_agent_id") or resp.get("owner_agent_id") or actor_hint),
                        grant_id=resp.get("grant_id"),
                        operation=op_name,
                        enforced_outcome=str(resp.get("status")),
                        side_effects_occurred=side_eff,
                        txid=resp.get("txid") or resp.get("msg_id") or resp.get("request_id"),
                        block_id=resp.get("block_id") or resp.get("allocated_block_id"),
                        revision=resp.get("revision") or resp.get("case_revision"),
                    )
            except sqlite3.OperationalError as exc:
                # SUIT-04 / AC-B2: Pre-effect audit persistence failure fails closed BEFORE mutation
                resp = _envelope_error("AUDIT_PERSISTENCE_UNAVAILABLE", str(exc))
                resp["correlation_id"] = corr_id
            except TrustBoundaryError as exc:
                resp = _envelope_denied(exc.code, str(exc), extra={"correlation_id": corr_id})
                try:
                    self.grant_store.record_enforcement(
                        correlation_id=corr_id, actor_id=actor_hint, operation=op_name,
                        enforced_outcome="DENIED", side_effects_occurred=False,
                    )
                except sqlite3.Error:
                    pass
            except AuthorizationError as exc:
                resp = _envelope_denied("AUTHORIZATION_DENIED", str(exc), extra={"correlation_id": corr_id})
                try:
                    self.grant_store.record_enforcement(
                        correlation_id=corr_id, actor_id=actor_hint, operation=op_name,
                        enforced_outcome="DENIED", side_effects_occurred=False,
                    )
                except sqlite3.Error:
                    pass
            except Exception as exc:
                resp = _envelope_error(type(exc).__name__, str(exc))
                resp["correlation_id"] = corr_id

            # SUIT-01/02: Mandatory egress awareness across ALL 11 RPCs
            try:
                self._emit_awareness(
                    direction="egress", actor_id=actor_hint, operation=op_name,
                    ref_digest=_sha256_str(json.dumps(resp, sort_keys=True, default=str)),
                    correlation_id=corr_id, payload_bytes=len(json.dumps(resp, default=str)),
                    peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid, checkpoint_stage="egress",
                )
            except sqlite3.Error:
                pass
            try:
                conn.sendall((json.dumps(resp, sort_keys=True, default=str) + "\n").encode("utf-8"))
            except OSError:
                pass
        finally:
            self.grant_store.set_current_correlation(None, None)

    def _verify_agent_uid_binding(self, agent_id: str, peer_uid: int | None) -> None:
        bound_uid = self.agent_uid_bindings.get(agent_id)
        if bound_uid is not None and peer_uid is not None and int(peer_uid) != int(bound_uid):
            with self.grant_store._lock:
                self.grant_store._audit(agent_id, "session.peer_bind", "DENIED", f"PEER_UID_MISMATCH:got={peer_uid}:bound={bound_uid}")
                self.grant_store._conn.commit()
            raise TrustBoundaryError(
                f"Agent {agent_id!r} is bound to OS UID {bound_uid}, got peer UID {peer_uid}",
                "PEER_UID_MISMATCH",
            )

    def _reconcile_mutating_op(
        self,
        *,
        op: str,
        planned_txid: str,
        grant: dict[str, Any],
        req: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Operation-specific durable target-store reconciliation across all 5 mutating RPCs (OP-02, OP-05)."""
        if op == "memory_write":
            tx = self._ctrl.lookup_committed_tx(planned_txid)
            if tx is not None:
                return _envelope_ok({
                    "txid": tx["txid"],
                    "revision": tx["revision"],
                    "block_id": tx["block_id"],
                    "owner_agent_id": tx["agent_id"],
                    "requesting_agent_id": grant["agent_id"],
                    "grant_id": grant["grant_id"],
                })
            return None
        if op == "send_message":
            row = self.grant_store._conn.execute(
                "SELECT msg_id, sender_agent_id, recipient_agent_id FROM agent_messages WHERE msg_id=?",
                (planned_txid,),
            ).fetchone()
            if row is not None:
                return _envelope_ok({"msg_id": row[0], "sender": row[1], "recipient": row[2]})
            return None
        if op == "request_expansion":
            row = self.grant_store._conn.execute(
                "SELECT request_id, status FROM expansion_requests WHERE request_id=?",
                (planned_txid,),
            ).fetchone()
            if row is not None:
                if row[1] == "PENDING_OPERATOR_APPROVAL":
                    return _envelope_hold("PENDING_OPERATOR_APPROVAL", {
                        "request_id": row[0], "expansion_status": row[1],
                    }, reason="Out-of-envelope capability expansion requires operator approval")
                return _envelope_ok({"request_id": row[0], "expansion_status": row[1]})
            return None
        if op == "release_case":
            cid = str(req.get("case_id", ""))
            row = self.grant_store._conn.execute(
                "SELECT slot_index, block_id, status FROM case_block_allocations WHERE case_id=? AND status='RELEASED'",
                (cid,),
            ).fetchone()
            if row is not None:
                return _envelope_ok({
                    "case_id": cid, "slot_index": int(row[0]), "block_id": int(row[1]),
                    "allocation_status": "RELEASED",
                })
            return None
        if op == "run_investigation":
            cid = str(req.get("case_id", ""))
            row = self.grant_store._conn.execute(
                "SELECT slot_index, block_id, case_revision, status FROM case_block_allocations "
                "WHERE case_id=? AND invocation_id=?",
                (cid, planned_txid),
            ).fetchone()
            if row is not None:
                return _envelope_ok({
                    "case_id": cid, "case_status": row[3], "case_revision": int(row[2]),
                    "allocated_slot": int(row[0]), "allocated_block_id": int(row[1]),
                    "persistence_principal": "SUIT_CASE_PERSIST",
                })
            return None
        return None

    def _run_idempotent_mutation(
        self,
        *,
        op: str,
        grant: dict[str, Any],
        req: dict[str, Any],
        debit_step: bool,
        execute_fn,
    ) -> dict[str, Any]:
        """Execute a protected mutating RPC under OP-01..OP-07 & CL-01/CL-06 semantics."""
        idem_key = req.get("idempotency_key")
        if not isinstance(idem_key, str) or not (1 <= len(idem_key) <= 128):
            raise TrustBoundaryError(
                f"Mutating operation {op!r} requires a valid idempotency_key",
                "MISSING_IDEMPOTENCY_KEY",
            )
        canon_req = {k: v for k, v in req.items() if k not in ("session_token", "nonce")}
        req_sha = _sha256_str(json.dumps(canon_req, sort_keys=True, default=str))
        cond_key = (grant["grant_id"], op, idem_key)

        # Serialize concurrent duplicates in-process (OP-03)
        with self._inflight_lock:
            cond = self._inflight_conds.get(cond_key)
            if cond is None:
                cond = threading.Condition(self._inflight_lock)
                self._inflight_conds[cond_key] = cond

        with cond:
            while True:
                resv = self.grant_store.reserve_operation(
                    grant_id=grant["grant_id"], agent_id=grant["agent_id"], op=op,
                    idempotency_key=idem_key, request_sha256=req_sha,
                    worker_epoch=self._service_epoch, lease_ttl_s=30.0,
                )
                if not resv["existing"]:
                    gen = resv["fencing_generation"]
                    planned_txid = resv["planned_txid"]
                    break
                if resv["state"] == "COMMITTED" and resv["response_json"] is not None:
                    cached = dict(resv["response_json"])
                    cached["idempotent_replay"] = True
                    return cached
                if resv["state"] == "IN_PROGRESS" and resv["owner_worker_epoch"] == self._service_epoch and not resv["lease_expired"]:
                    # Active in-flight duplicate: wait boundedly for primary worker to finish (OP-03)
                    cond.wait(timeout=5.0)
                    continue
                # Abandoned (dead epoch / expired lease) or FAILED_RECOVERABLE: supersede with higher fencing generation (CL-01)
                sup = self.grant_store.supersede_abandoned_operation(
                    grant_id=grant["grant_id"], op=op, idempotency_key=idem_key,
                    new_worker_epoch=self._service_epoch, lease_ttl_s=30.0,
                )
                gen = sup["fencing_generation"]
                planned_txid = sup["planned_txid"]
                # Operation-specific reconciliation BEFORE re-executing (OP-02, OP-05)
                reconciled = self._reconcile_mutating_op(op=op, planned_txid=planned_txid, grant=grant, req=req)
                if reconciled is not None:
                    final_resp = self.grant_store.finalize_operation(
                        grant_id=grant["grant_id"], op=op, idempotency_key=idem_key,
                        expected_generation=gen, response=reconciled, debit_step=debit_step,
                        audit_actor=grant["agent_id"], audit_action=f"{op}.reconciled",
                        audit_reason=f"txid={planned_txid}:idem={idem_key}",
                    )
                    cond.notify_all()
                    out = dict(final_resp)
                    out["idempotent_replay"] = True
                    return out
                break

        def _fencing_check() -> None:
            self.grant_store.assert_fencing_generation(
                grant_id=grant["grant_id"], op=op, idempotency_key=idem_key, expected_generation=gen,
            )

        try:
            resp, audit_action, audit_reason = execute_fn(planned_txid, gen, _fencing_check)
            self.grant_store.finalize_operation(
                grant_id=grant["grant_id"], op=op, idempotency_key=idem_key,
                expected_generation=gen, response=resp, debit_step=debit_step,
                audit_actor=grant["agent_id"], audit_action=audit_action, audit_reason=audit_reason,
            )
            self.grant_store.mark_response_transmitted(
                grant_id=grant["grant_id"], op=op, idempotency_key=idem_key,
            )
            return resp
        except Exception:
            self.grant_store.mark_operation_failed_recoverable(
                grant_id=grant["grant_id"], op=op, idempotency_key=idem_key, expected_generation=gen,
            )
            raise
        finally:
            with cond:
                cond.notify_all()

    def _dispatch(
        self,
        req: dict[str, Any],
        *,
        peer_pid: int | None = None,
        peer_uid: int | None = None,
        peer_gid: int | None = None,
        correlation_id: str = "",
    ) -> dict[str, Any]:
        from build040_runtime import investigation

        op = req.get("op")
        tok = req.get("session_token", "")
        nonce = req.get("nonce")
        inv_id = f"inv_{secrets.token_hex(8)}"
        req_digest = _sha256_str(json.dumps({k: v for k, v in req.items() if k != "session_token"}, sort_keys=True, default=str))

        if op == "ping":
            return _envelope_ok({
                "service": "TrustedSuitService",
                "peer_uid": peer_uid,
                "peer_gid": peer_gid,
                "peer_pid": peer_pid,
            })

        if op == "ack_response":
            g = self.grant_store.authenticate_session(
                tok, nonce=nonce, debit_step=False,
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            self._verify_agent_uid_binding(g["agent_id"], peer_uid)
            ack = self.grant_store.acknowledge_response(
                grant_id=g["grant_id"], idempotency_key=str(req.get("idempotency_key", "")),
            )
            return _envelope_ok(ack)

        if op == "memory_write":
            family = str(req["family"]).upper()
            index = int(req["index"])
            block_id = index if family == "BIG49" else 1600 + index
            # OP-07: Live authorization ALWAYS runs BEFORE idempotent lookup or mutation
            g = self.grant_store.authenticate_session(
                tok, required_capability="memory.write", required_action="memory.write",
                required_block_id=block_id, nonce=nonce, debit_step=False,
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            self._verify_agent_uid_binding(g["agent_id"], peer_uid)
            if block_id not in g["allowed_block_ids"]:
                raise TrustBoundaryError(
                    f"Block {block_id} is shared read-only, not writable by {g['agent_id']!r}",
                    "WRITE_TO_SHARED_DENIED",
                )
            concurrency_mode = str(req.get("concurrency_mode", "unconditional"))
            expected_base_rev = req.get("expected_base_revision")
            if concurrency_mode not in ("cas", "unconditional"):
                raise TrustBoundaryError(f"Invalid concurrency_mode: {concurrency_mode!r}", "INVALID_CONCURRENCY_MODE")
            if concurrency_mode == "unconditional" and g.get("require_cas_only"):
                raise TrustBoundaryError(
                    "Unconditional memory_write is not authorized for this grant; use concurrency_mode='cas'",
                    "UNCONDITIONAL_WRITE_NOT_AUTHORIZED",
                )
            if concurrency_mode == "cas" and expected_base_rev is None:
                raise TrustBoundaryError("concurrency_mode='cas' requires expected_base_revision", "MISSING_EXPECTED_REVISION")
            payload = req["payload"]
            if len(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")) > g["max_payload_bytes"]:
                raise TrustBoundaryError("Payload exceeds agent max_payload_bytes", "PAYLOAD_LIMIT_EXCEEDED")

            def _exec_mw(planned_txid: str, gen: int, fencing_check):
                with self._lock:
                    actual_owner = self._ctrl.get_block_owner(block_id)
                    if actual_owner is not None and actual_owner != g["agent_id"]:
                        with self.grant_store._lock:
                            self.grant_store._audit(g["agent_id"], "memory.write", "DENIED", f"OWNERSHIP_CONFLICT:block={block_id}:owner={actual_owner}")
                            self.grant_store._conn.commit()
                        raise TrustBoundaryError(
                            f"Block {block_id} is owned by {actual_owner!r}, not {g['agent_id']!r}",
                            "OWNERSHIP_CONFLICT",
                        )
                    if actual_owner is None:
                        self._ctrl.register_block_owner(block_id, g["agent_id"], self._admin_token)
                    self._closet.suit.authorize_agent(
                        g["agent_id"], {"memory.read", "memory.write"},
                        allowed_block_ids={block_id},
                        max_steps=g["max_steps"], max_payload_bytes=g["max_payload_bytes"],
                    )
                    itok = self.issue_internal_token(
                        op="write_hot", block_id=block_id, grant_id=g["grant_id"],
                        invocation_id=inv_id, idempotency_key=str(req["idempotency_key"]),
                        tx_phase="pre_write",
                    )
                    try:
                        commit, _ptr = self._closet.suit.execute_memory_write(
                            g["agent_id"], family, index, payload, bucket=req.get("bucket"),
                            suit_token=itok, txid_override=planned_txid,
                            expected_base_revision=int(expected_base_rev) if concurrency_mode == "cas" else None,
                            fencing_check=fencing_check,
                        )
                    except ConflictError as exc:
                        cur_rev = self._ctrl._revision(block_id)
                        err = TrustBoundaryError(str(exc), "STALE_REVISION")
                        err.extra = {"current_revision": cur_rev}
                        raise err from exc
                resp = _envelope_ok({
                    "txid": commit.get("txid"),
                    "revision": commit.get("revision"),
                    "block_id": block_id,
                    "owner_agent_id": g["agent_id"],
                    "requesting_agent_id": g["agent_id"],
                    "grant_id": g["grant_id"],
                })
                return resp, "memory.write", f"block={block_id}:rev={commit.get('revision')}:txid={commit.get('txid')}:grant={g['grant_id']}"

            try:
                return self._run_idempotent_mutation(
                    op="memory_write", grant=g, req=req, debit_step=True, execute_fn=_exec_mw,
                )
            except TrustBoundaryError as exc:
                if getattr(exc, "extra", None):
                    return _envelope_denied(exc.code, str(exc), extra=exc.extra)
                raise

        if op == "memory_read":
            family = str(req["family"]).upper()
            index = int(req["index"])
            block_id = index if family == "BIG49" else 1600 + index
            g = self.grant_store.authenticate_session(
                tok, required_capability="memory.read", required_action="memory.read",
                required_block_id=block_id, nonce=nonce, debit_step=True,
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            self._verify_agent_uid_binding(g["agent_id"], peer_uid)
            with self._lock:
                actual_owner = self._ctrl.get_block_owner(block_id)
                if actual_owner is None:
                    raise KeyError(f"Block {block_id} has no committed data")
                if actual_owner == g["agent_id"]:
                    self._closet.suit.authorize_agent(
                        g["agent_id"], {"memory.read"},
                        allowed_block_ids={block_id},
                        max_steps=g["max_steps"], max_payload_bytes=g["max_payload_bytes"],
                    )
                    data = self._closet.suit.execute_memory_read(g["agent_id"], family, index)
                    access_mode = "owner"
                    payload_out = data.get("payload")
                    rev_out = data.get("revision")
                    with self.grant_store._lock:
                        self.grant_store._audit(
                            g["agent_id"], "memory.read_owner", "ALLOWED",
                            f"block={block_id}:rev={rev_out}:grant={g['grant_id']}",
                        )
                        self.grant_store._conn.commit()
                else:
                    if block_id not in g["shared_block_ids"]:
                        with self.grant_store._lock:
                            self.grant_store._audit(
                                g["agent_id"], "memory.read", "DENIED",
                                f"CROSS_OWNER_DENIED:block={block_id}:owner={actual_owner}",
                            )
                            self.grant_store._conn.commit()
                        raise TrustBoundaryError(
                            f"Block {block_id} is owned by {actual_owner!r} and not explicitly shared with {g['agent_id']!r}",
                            "CROSS_OWNER_DENIED",
                        )
                    cool_data, ref = self._ctrl.read_shared(
                        block_id,
                        requester_agent_id=g["agent_id"],
                        expected_owner_agent_id=actual_owner,
                        admin_token=self._admin_token,
                    )
                    with self.grant_store._lock:
                        self.grant_store._audit(
                            g["agent_id"], "memory.read_shared", "ALLOWED",
                            f"block={block_id}:owner={actual_owner}:rev={ref['revision']}:grant={g['grant_id']}",
                        )
                        self.grant_store._conn.commit()
                    access_mode = "shared"
                    payload_out = cool_data.get("payload")
                    rev_out = ref.get("revision")
            return _envelope_ok({
                "payload": payload_out,
                "revision": rev_out,
                "block_id": block_id,
                "owner_agent_id": actual_owner,
                "requesting_agent_id": g["agent_id"],
                "access_mode": access_mode,
                "grant_id": g["grant_id"],
            })

        if op == "run_investigation":
            g = self.grant_store.authenticate_session(
                tok, required_capability="task.run", required_action="investigation.run",
                nonce=nonce, debit_step=False,
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            self._verify_agent_uid_binding(g["agent_id"], peer_uid)
            cid = str(req["case_id"])

            def _exec_inv(planned_txid: str, gen: int, fencing_check):
                fencing_check()
                with self._lock:
                    alloc = self.grant_store.allocate_case_block(
                        case_id=cid,
                        agent_id=g["agent_id"],
                        grant_id=g["grant_id"],
                        invocation_id=planned_txid,
                        parent_grant_id=g.get("parent_grant_id"),
                    )
                    slot_idx = alloc["slot_index"]
                    block_id = alloc["block_id"]
                    # OP-09: Persist case state strictly under trusted SUIT_CASE_PERSIST principal
                    # (never grant memory.write to read-only agent profiles!)
                    cur_owner = self._ctrl.get_block_owner(block_id)
                    if cur_owner is None:
                        self._ctrl.register_block_owner(block_id, "SUIT_CASE_PERSIST", self._admin_token)
                    elif cur_owner != "SUIT_CASE_PERSIST":
                        self._ctrl.reassign_released_block_owner(
                            block_id, "SUIT_CASE_PERSIST", self._admin_token,
                            reason=f"trusted_case_persist:{cid}:{g['grant_id']}",
                        )
                    self._closet.suit.authorize_agent(
                        "SUIT_CASE_PERSIST", {"task.run", "case.persist", "memory.read", "memory.write"},
                        allowed_block_ids={block_id},
                        max_steps=max(64, g["max_steps"]), max_payload_bytes=g["max_payload_bytes"],
                    )
                    inv = investigation.Investigation(
                        self._closet, "SUIT_CASE_PERSIST", allocated_case_blocks={cid: slot_idx},
                    )
                    self._emit_awareness(
                        direction="internal_exchange", actor_id=g["agent_id"], grant_id=g["grant_id"],
                        invocation_id=planned_txid, operation="run_investigation",
                        ref_digest=_sha256_str(f"start:{cid}:{req.get('mode', 'joined_lower_first')}"),
                        correlation_id=correlation_id, case_id=cid, checkpoint_stage="cognitive_start",
                    )
                    try:
                        inv.start_case(
                            cid,
                            mode=req.get("mode", "joined_lower_first"),
                            goal=req["goal"],
                            hypotheses=req.get("hypotheses"),
                            observed=req.get("observed"),
                        )
                        res = inv.execute_mode(
                            cid,
                            observations=req.get("observations") or [],
                            hypotheses=req.get("hypotheses") or {},
                            observed=req.get("observed") or {},
                        )
                    except Exception as exc:
                        self._emit_awareness(
                            direction="internal_exchange", actor_id=g["agent_id"], grant_id=g["grant_id"],
                            invocation_id=planned_txid, operation="run_investigation",
                            ref_digest=_sha256_str(f"fail:{cid}:{type(exc).__name__}"),
                            correlation_id=correlation_id, case_id=cid, checkpoint_stage="cognitive_failure",
                        )
                        raise
                    active_slots = sorted({str(e.get("slot_id")) for e in (res.get("outputs") or []) if isinstance(e, dict) and e.get("slot_id")})
                    if res.get("joins"):
                        self._emit_awareness(
                            direction="internal_exchange", actor_id=g["agent_id"], grant_id=g["grant_id"],
                            invocation_id=planned_txid, operation="run_investigation",
                            ref_digest=_sha256_str(json.dumps(res.get("joins"), sort_keys=True, default=str)),
                            correlation_id=correlation_id, case_id=cid, active_slots=active_slots,
                            checkpoint_stage="cognitive_join",
                        )
                    end_stage = "cognitive_hold" if res.get("status") == "HOLD" else "cognitive_complete"
                    self._emit_awareness(
                        direction="internal_exchange", actor_id=g["agent_id"], grant_id=g["grant_id"],
                        invocation_id=planned_txid, operation="run_investigation",
                        ref_digest=_sha256_str(f"end:{cid}:{res.get('status')}:{res.get('revision')}"),
                        correlation_id=correlation_id, case_id=cid, active_slots=active_slots,
                        checkpoint_stage=end_stage,
                    )
                    self.grant_store.update_case_allocation(
                        slot_idx, cid,
                        case_revision=int(res.get("revision", 1)),
                        status=str(res.get("status", "COMPLETED")),
                    )
                resp = _envelope_ok({
                    "case_id": cid,
                    "case_status": res.get("status"),
                    "case_revision": res.get("revision"),
                    "allocated_slot": slot_idx,
                    "allocated_block_id": block_id,
                    "owner_agent_id": g["agent_id"],
                    "persistence_principal": "SUIT_CASE_PERSIST",
                    "decision": res.get("decision"),
                    "goal_contract": res.get("goal_contract"),
                    "sab_reviews": res.get("sab_reviews"),
                })
                return resp, "investigation.run", f"case={cid}:block={block_id}:owner={g['agent_id']}:persist=SUIT_CASE_PERSIST"

            return self._run_idempotent_mutation(
                op="run_investigation", grant=g, req=req, debit_step=True, execute_fn=_exec_inv,
            )

        if op == "release_case":
            g = self.grant_store.authenticate_session(
                tok, required_capability="task.run", nonce=nonce, debit_step=False,
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            self._verify_agent_uid_binding(g["agent_id"], peer_uid)

            def _exec_rel(planned_txid: str, gen: int, fencing_check):
                fencing_check()
                rel = self.grant_store.release_case_block(str(req["case_id"]), actor_id=g["agent_id"], is_operator=False)
                return _envelope_ok(rel), "case.release", f"case={req['case_id']}:slot={rel['slot_index']}"

            return self._run_idempotent_mutation(
                op="release_case", grant=g, req=req, debit_step=False, execute_fn=_exec_rel,
            )

        if op == "list_case_allocations":
            g = self.grant_store.authenticate_session(
                tok, nonce=nonce, debit_step=False,
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            self._verify_agent_uid_binding(g["agent_id"], peer_uid)
            return _envelope_ok({"allocations": self.grant_store.list_case_allocations()})

        if op == "request_expansion":
            g = self.grant_store.authenticate_session(
                tok, nonce=nonce, debit_step=False,
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            self._verify_agent_uid_binding(g["agent_id"], peer_uid)

            def _exec_exp(planned_txid: str, gen: int, fencing_check):
                fencing_check()
                res = self.grant_store.request_capability_expansion(
                    session_token=tok, capability=req["capability"],
                    ttl_s=float(req.get("ttl_s", 30.0)),
                    justification=str(req.get("justification", "")),
                    evidence_refs=req.get("evidence_refs") or [],
                    request_id_override=planned_txid,
                )
                if res.get("expansion_status") == "PENDING_OPERATOR_APPROVAL":
                    r = _envelope_hold("PENDING_OPERATOR_APPROVAL", {
                        "request_id": res["request_id"],
                        "expansion_status": "PENDING_OPERATOR_APPROVAL",
                    }, reason="Out-of-envelope capability expansion requires operator approval")
                    return r, "expand.request", f"pending:{res['request_id']}"
                r = _envelope_ok({
                    "request_id": res["request_id"],
                    "expansion_status": res["expansion_status"],
                    "grant_revision": res["grant_revision"],
                    "capabilities": res["capabilities"],
                })
                return r, "expand.request", f"approved:{res['request_id']}"

            return self._run_idempotent_mutation(
                op="request_expansion", grant=g, req=req, debit_step=False, execute_fn=_exec_exp,
            )

        if op == "send_message":
            g = self.grant_store.authenticate_session(
                tok, required_capability="agent.message", required_action="agent.message",
                nonce=nonce, debit_step=False,
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            self._verify_agent_uid_binding(g["agent_id"], peer_uid)

            def _exec_msg(planned_txid: str, gen: int, fencing_check):
                fencing_check()
                res = self.grant_store.send_agent_message(
                    sender_token=tok, recipient_agent_id=req["recipient_agent_id"],
                    payload=req["payload"], msg_id_override=planned_txid, debit_step=False,
                )
                return _envelope_ok(res), "agent.message", f"to={req['recipient_agent_id']}:msg={res['msg_id']}"

            return self._run_idempotent_mutation(
                op="send_message", grant=g, req=req, debit_step=True, execute_fn=_exec_msg,
            )

        if op == "read_messages":
            msgs = self.grant_store.read_agent_messages(recipient_token=tok)
            return _envelope_ok({"messages": msgs})

        if op == "cancel":
            cancelled = self.grant_store.cancel_grant_tree(
                actor_token_or_op=tok, grant_id=req["grant_id"], reason=str(req.get("reason", "agent_cancel")),
            )
            return _envelope_ok({"cancelled": cancelled})

        if op == "audit_log":
            self.grant_store.authenticate_session(
                tok, required_capability="audit.read",
                peer_uid=peer_uid, peer_gid=peer_gid, peer_pid=peer_pid,
            )
            return _envelope_ok({"entries": self.grant_store.get_audit_log(limit=int(req.get("limit", 50)))})

        raise TrustBoundaryError(f"Unsupported operation: {op!r}", "UNSUPPORTED_OP")


class RestrictedSuitClient:
    """Restricted client used by untrusted cognitive workers and Muse (Section 20).

    Holds ONLY the Unix socket path and its authenticated session_token.
    Implements canonical response contract (G449-D005/D007) and mandatory logical
    idempotency_key on mutating RPCs (R003-A OP-01, CL-04).
    """

    def __init__(self, socket_path: Path | str, session_token: str, *, raise_on_denied: bool = False) -> None:
        self.socket_path = str(socket_path)
        self._session_token = session_token
        self.raise_on_denied = bool(raise_on_denied)

    @staticmethod
    def is_ok(resp: dict[str, Any]) -> bool:
        return resp.get("status") == "OK" and resp.get("outcome_class") == OUTCOME_SUCCESS

    @staticmethod
    def is_denied(resp: dict[str, Any]) -> bool:
        return resp.get("status") == "DENIED" and resp.get("outcome_class") == OUTCOME_DENIED

    @staticmethod
    def is_hold(resp: dict[str, Any]) -> bool:
        return resp.get("status") == "HOLD" and resp.get("outcome_class") == OUTCOME_HOLD

    @staticmethod
    def is_error(resp: dict[str, Any]) -> bool:
        return resp.get("status") == "ERROR" and resp.get("outcome_class") == OUTCOME_ERROR

    def _call(self, payload: dict[str, Any]) -> dict[str, Any]:
        req = {**payload, "session_token": self._session_token, "nonce": secrets.token_hex(12)}
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(15.0)
            s.connect(self.socket_path)
            s.sendall((json.dumps(req, sort_keys=True, default=str) + "\n").encode("utf-8"))
            buf = b""
            while b"\n" not in buf:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        resp = json.loads(buf.decode("utf-8").strip())
        if self.raise_on_denied and self.is_denied(resp):
            raise TrustBoundaryError(str(resp.get("error", "Authorization denied")), str(resp.get("code", "DENIED")))
        return resp

    def ping(self) -> dict[str, Any]:
        return self._call({"op": "ping"})

    def ack_response(self, idempotency_key: str) -> dict[str, Any]:
        return self._call({"op": "ack_response", "idempotency_key": idempotency_key})

    def memory_write(
        self,
        family: str,
        index: int,
        payload: dict[str, Any],
        *,
        bucket: str | None = None,
        idempotency_key: str | None = None,
        concurrency_mode: str = "unconditional",
        expected_base_revision: int | None = None,
    ) -> dict[str, Any]:
        key = idempotency_key or f"idem_{secrets.token_hex(12)}"
        return self._call({
            "op": "memory_write", "family": family, "index": index, "payload": payload,
            "bucket": bucket, "idempotency_key": key,
            "concurrency_mode": concurrency_mode, "expected_base_revision": expected_base_revision,
        })

    def memory_read(self, family: str, index: int) -> dict[str, Any]:
        return self._call({"op": "memory_read", "family": family, "index": index})

    def run_investigation(
        self,
        case_id: str,
        *,
        goal: str,
        mode: str = "joined_lower_first",
        observations: list[dict[str, Any]] | None = None,
        hypotheses: dict[str, Any] | None = None,
        observed: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        key = idempotency_key or f"idem_{secrets.token_hex(12)}"
        return self._call({
            "op": "run_investigation", "case_id": case_id, "goal": goal, "mode": mode,
            "observations": observations or [], "hypotheses": hypotheses or {},
            "observed": observed or {}, "idempotency_key": key,
        })

    def release_case(self, case_id: str, *, idempotency_key: str | None = None) -> dict[str, Any]:
        key = idempotency_key or f"idem_{secrets.token_hex(12)}"
        return self._call({"op": "release_case", "case_id": case_id, "idempotency_key": key})

    def list_case_allocations(self) -> dict[str, Any]:
        return self._call({"op": "list_case_allocations"})

    def request_expansion(
        self,
        capability: str,
        *,
        ttl_s: float = 30.0,
        justification: str = "",
        evidence_refs: list[str] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        key = idempotency_key or f"idem_{secrets.token_hex(12)}"
        return self._call({
            "op": "request_expansion", "capability": capability, "ttl_s": ttl_s,
            "justification": justification, "evidence_refs": evidence_refs or [],
            "idempotency_key": key,
        })

    def send_message(self, recipient_agent_id: str, payload: dict[str, Any], *, idempotency_key: str | None = None) -> dict[str, Any]:
        key = idempotency_key or f"idem_{secrets.token_hex(12)}"
        return self._call({
            "op": "send_message", "recipient_agent_id": recipient_agent_id,
            "payload": payload, "idempotency_key": key,
        })

    def read_messages(self) -> dict[str, Any]:
        return self._call({"op": "read_messages"})

    def cancel(self, grant_id: str, *, reason: str = "agent_cancel") -> dict[str, Any]:
        return self._call({"op": "cancel", "grant_id": grant_id, "reason": reason})

    def audit_log(self, *, limit: int = 50) -> dict[str, Any]:
        return self._call({"op": "audit_log", "limit": limit})


MuseAgentClient = RestrictedSuitClient
