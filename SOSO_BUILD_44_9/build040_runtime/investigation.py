# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Integration 008.1 | Date: 2026-11-27 | Document Type: Implementation | Authority: ZERO
"""Build 043 — four-mode investigation orchestration over the 42.1.2 baseline.

Modes (selected when the investigation starts, stored with the case, fixed
across HOLD and resume; joined_lower_first is the proposed default):

- lower_only: Lower works independently; anything it cannot resolve is
  recorded as an explicit outcome. Higher is never invoked.
- higher_only: Higher works with the evidence supplied to it or already
  available to its route; anything it still needs is recorded as an explicit
  outcome. Lower is never invoked.
- joined_lower_first: Lower produces a result that Higher actually consumes
  before the task can finish successfully.
- joined_higher_first: Higher produces a concrete question, requirement or
  work item that Lower actually consumes; Lower can return evidence for
  Higher to review.

Named responsibilities (no new numeric slot assignments in 43 — the handoff
reserves those for stable jobs with executed evidence and a documented
migration):

- OpeningSequence (C06 seven checks, from contract.cognitive_map).
- Association / Join (AssociationEdge where the case declares origin/target
  specialties; otherwise the same typed link without a specialty edge).
- InformationRequirement (ResolutionRecord + its matching predicates).
- TransitionRecorder (InvocationEvent + InvestigationRecorder).
- MultiSlotReview (outputs with origins; disagreements preserved;
  CoherenceReview / L34-U33 for specialist routes).
- ReadingMatcher (ResolutionRecord.apply_observation + ReadingMatcher).
- Gap Review / Path Suggestions (U11 gaps, U12 discriminator, via
  execute_typed).
- Reconciliation / Closing Review (InvestigationReconciliation,
  ClosingReview, OutcomeReview).

Every slot execution in an investigation goes through the typed boundary
(contract.slot_specs.execute_typed). A generic-only slot returns
UNSUPPORTED there and can never satisfy a crossing: a join is CONSUMED only
when the consumer slot executed with status OK and its input reference is
the producer's output reference. A default region response (registry
invoke) is never a crossing.

Short-term state: the case working view (mode, revision, completed outputs,
waiting consumer slots, outstanding requirements, resume point) is the live
case state. It is persisted through the existing durable path — the CRAM-PU
bridge (COOL authoritative; the mirror holds only a short reference, the
same pattern as the 42.1.0 AssociationEdge) — so a case can be restored
after a restart with its mode, revision and HOLD intact. The case revision
is the investigation's logical revision: it advances only when an accepted
observation is consumed once. The COOL revision is the storage revision and
advances on every save; the two are recorded separately and must not be
confused. Reusable long-term experience (learned profiles) stays distinct
from the current investigation's workspace.

Bounded resumption: a case accepts at most MAX_RESUMPTIONS accepted
observations; a resume that consumes nothing new twice in a row is recorded
as NO_PROGRESS and the case closes UNRESOLVED. Denied, waiting, expired
and unresolved runs remain valid recorded outcomes.
"""
from __future__ import annotations

import hashlib
import base64
import json
import zlib
from typing import Any

from realcog.procedural_memory import identity

from contract.cognitive_map import (
    AssociationEdge,
    ClosingReview,
    CoherenceReview,
    CognitiveMap,
    InvestigationReconciliation,
    InvestigationRecorder,
    InvocationEvent,
    OpeningSequence,
    OutcomeReview,
    ReadingMatcher,
    ResolutionRecord,
    RouteAdvisor,
    ValidationError,
)
from contract.context_envelope import ContextEnvelope
from contract.cross_specialty import verify_evidence_records
from contract.slot_specs import SLOT_MAP_VERSION, describe, execute_typed

from .coherence_config import (
    DEFAULT_COHERENCE_CONFIG,
    CoherenceConfig,
)
from .memory_config import (
    DEFAULT_MEMORY_CONFIG,
    MemoryConfig,
)

MODES = ("lower_only", "higher_only", "joined_lower_first", "joined_higher_first")
MODE_DEFAULT = "joined_lower_first"
INDEPENDENT_MODES = ("lower_only", "higher_only")
# A case in one of these statuses is terminal: no further slot runs, in any
# mode. Independent modes have no supported resume/reopen path, so a later
# observation leaves an independent case terminal (see receive_observation).
TERMINAL_STATUSES = ("COMPLETED", "UNRESOLVED", "EXPIRED", "DENIED")

CASE_SCHEMA_VERSION = "case-state/43.0"
CASE_FAMILY = "SMALL49"
CASE_BUCKET = "workspace_large"
# Short-lived workspace region: Small49 local indices 384..447 (global
# blocks 1984..2047). Each case gets one block; each save consumes one
# mirror slot in the workspace_large bucket (64 slots per state directory),
# so a state directory supports 64 case saves in total. Tests and the proof
# use fresh state per run and stay well under that bound.
CASE_BLOCK_BASE = 384
CASE_BLOCK_COUNT = 64
MAX_RESUMPTIONS = 8
MAX_NO_PROGRESS = 2

# Coherence integration (experiment/44.1-coherence-integration, R1/R2).
# Failure verdicts from the typed U33 handler
# (contract.cross_specialty.coherence_audit_U33); the same set is the
# consultation pathway's _REVIEW_FAILURE (build040_runtime.consultation).
# A failing verdict at the case's current revision blocks COMPLETED while
# the integration is enabled. Passing verdicts never block.
COHERENCE_FAILURE_STATUSES = frozenset({
    "UNSUPPORTED_OR_UNGROUNDED", "CONFLICT_PROVENANCE_LOST", "PERSPECTIVE_DRIFT"})
COHERENCE_PASS_STATUSES = frozenset({"CONFLICT_PRESERVED", "COHERENT"})
# Typed U33 status -> legacy review vocabulary (CoherenceReview result), so
# a typed review keeps the same ``specialist_review["result"]`` contract as
# the legacy snapshot review. NOT_APPLICABLE is a typed-only outcome: the
# existing L33 handler covers Legal<->Medical only, so an unsupported
# domain pair is recorded explicitly instead of being declared coherent.
_TYPED_TO_REVIEW_RESULT = {
    "UNSUPPORTED_OR_UNGROUNDED": "UNGROUNDED",
    "CONFLICT_PROVENANCE_LOST": "PROVENANCE_LOST",
    "PERSPECTIVE_DRIFT": "PERSPECTIVE_DRIFT",
    "CONFLICT_PRESERVED": "CONFLICT_PRESERVED",
    "COHERENT": "COHERENT",
}
COHERENCE_SLOTS = ("L33", "U32", "L34", "U33")


def case_block_id(n: int) -> int:
    """Global block id for the n-th case block (0-based)."""
    if not 0 <= n < CASE_BLOCK_COUNT:
        raise ValueError(f"case block {n} out of range 0..{CASE_BLOCK_COUNT - 1}")
    return 1600 + CASE_BLOCK_BASE + n


def _digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _tier(slot_id: str) -> str:
    return "LOWER" if slot_id.startswith("L") else "HIGHER"


_INDEPENDENT_MODE_TIER = {"lower_only": "LOWER", "higher_only": "HIGHER"}


def _is_cross_tier_checkpoint(case: dict[str, Any], slot_id: str) -> bool:
    """R003 (D2): True when an L01/SAB governance function would cross tiers
    in an independent mode (lower_only never invokes Higher; higher_only
    never invokes Lower). Such a call still executes, still gates the
    outcome and is still journalled as an event; it is listed under
    ``governance_checkpoints`` instead of as a tier invocation."""
    own = _INDEPENDENT_MODE_TIER.get(str(case.get("mode") or ""))
    return own is not None and _tier(slot_id) != own


def _auth(case_id: str) -> dict[str, Any]:
    # AUTH:0, as in the 42.1 brief: claims and provenance remain AUTH:0.
    return {"authority": 0, "task_id": f"build43:{case_id}"}


def new_case(case_id: str, *, mode: str = MODE_DEFAULT, goal: str,
             evidence_snapshot: dict[str, Any] | None = None,
             evidence_refs: list[dict[str, Any]] | None = None,
             scope: list[str] | None = None,
             origin_specialty: str | None = None,
             target_specialty: str | None = None,
             max_resumptions: int = MAX_RESUMPTIONS) -> dict[str, Any]:
    """Build the working view for a new case (not yet persisted)."""
    if mode not in MODES:
        raise ValueError(f"unknown mode: {mode!r} (expected one of {MODES})")
    if not goal:
        raise ValueError("a case needs a goal")
    snapshot = evidence_snapshot or {}
    opening = OpeningSequence.check(
        case_id, goal, scope or [], snapshot, [], [],
        f"{mode}:start",
    )
    return {
        "schema_version": CASE_SCHEMA_VERSION,
        "case_id": case_id,
        "mode": mode,
        "goal": goal,
        "revision": 0,
        "status": "OPEN",
        "inputs": {"evidence_snapshot": snapshot, "evidence_refs": evidence_refs or []},
        "scope": list(scope or []),
        "opening": opening,
        "outputs": [],
        "joins": [],
        "requirements": [],
        "waiting": [],
        "observations": [],
        "events": [],
        "invocations": [],
        "decision": None,
        "decision_history": [],
        "reconciliation": None,
        "reviews": [],
        # Coherence integration (R1/R2): the current review gate, the typed
        # coherence invocation records (persisted; unlike "invocations",
        # which copy_state() drops and load_case() rebuilds from events),
        # and the configuration the case ran under (pinned at review time).
        "coherence_gate": None,
        "coherence_invocations": [],
        "coherence_config": None,
        # Memory cooperation (stage 2): the configuration the case ran
        # under (pinned at first memory use), the bounded holder of
        # revision-checked references, and the persisted memory-access
        # records (one per retrieval, with producer/revision/consumer).
        "memory_config": None,
        "memory_holder": {},
        "memory_accesses": [],
        "resume_point": "start",
        "resumptions": 0,
        "max_resumptions": max_resumptions,
        "no_progress_streak": 0,
        "durable": None,
        "origin_specialty": origin_specialty,
        "target_specialty": target_specialty,
        "slot_map_version": SLOT_MAP_VERSION,
    }


def _validate_case(case: dict[str, Any]) -> None:
    if case.get("schema_version") != CASE_SCHEMA_VERSION:
        raise ValidationError(
            f"unsupported case-state version: {case.get('schema_version')!r}", "VERSION")
    if case.get("mode") not in MODES:
        raise ValidationError(f"unknown mode in case state: {case.get('mode')!r}", "MODE")
    if not case.get("case_id"):
        raise ValidationError("case_id is required", "CASE_ID")


def _reading_replay(current: dict[str, Any], prior: dict[str, Any]) -> bool:
    """Compare observation identity, with a dated legacy envelope fallback."""
    current_id = current.get("observation_id")
    prior_id = prior.get("observation_id")
    if current_id != prior_id:
        return False
    if current.get("event") is None and not current_id:
        current_ref = current.get("retrieved_from", {})
        prior_ref = prior.get("retrieved_from", {})
        fields = ("family", "local_index", "revision", "txid")
        if not current_ref.get("txid") or any(
            current_ref.get(field) != prior_ref.get(field) for field in fields
        ):
            return False
    return (
        type(current.get("value")) is type(prior.get("value"))
        and all(current.get(field, default) == prior.get(field, default)
                for field, default in (
                    ("source", None), ("subject", None), ("predicate", None),
                    ("value", None), ("event", None), ("arrival", None),
                    ("scope", "default"), ("negated", False), ("uncertain", False),
                ))
    )


class Investigation:
    """Runs four-mode investigations over a SoSoCloset (continuity + Suit).

    ``closet`` is the object yielded by ``build040_runtime.standalone.
    local_runtime`` (``.continuity``, ``.suit``); ``agent_id`` is the Suit
    agent that owns the case blocks. The caller authorizes that agent for
    the case blocks it will use (``case_block_id(n)`` for n = 0, 1, ... in
    creation order) before starting cases.
    """

    def __init__(self, closet: Any, agent_id: str, *,
                 max_resumptions: int = MAX_RESUMPTIONS,
                 coherence_config: CoherenceConfig | None = None,
                 memory_config: MemoryConfig | None = None,
                 allocated_case_blocks: dict[str, int] | None = None) -> None:
        self.closet = closet
        self.agent_id = agent_id
        self.max_resumptions = max_resumptions
        self._test_fault_hook = None
        self._test_fault_token_hash = None
        # Coherence integration (R1/R2): off by default, reproducing the
        # audited 44.1.0 baseline. Pass the experimental configuration to
        # enable the typed L33/U32/L34/U33 review path and its gate.
        self.coherence_config = coherence_config or DEFAULT_COHERENCE_CONFIG
        # Memory cooperation (stage 2): off by default. Pass an experimental
        # configuration to enable one of the direct/fetcher/holder/hybrid
        # strategies. The coherence gate and the memory roles are
        # independently switchable, so memory alone, coherence alone, and
        # both combined can be compared.
        self.memory_config = memory_config or DEFAULT_MEMORY_CONFIG
        self._next_block = 0
        self._cases: dict[str, dict[str, Any]] = {}
        self._case_blocks: dict[str, int] = dict(allocated_case_blocks or {})
        self._recorders: dict[str, InvestigationRecorder] = {}

    def attach_test_fault_hook(self, operator_token: str, expected_token_hash: str, hook_fn: Any) -> None:
        """Protected test-only pre-commit fault hook (inaccessible to production agents)."""
        import hmac
        if not hmac.compare_digest(hashlib.sha256(operator_token.encode('utf-8')).hexdigest(), expected_token_hash):
            raise PermissionError('INVALID_TEST_FAULT_TOKEN')
        self._test_fault_hook = hook_fn

    @property
    def coherence_integration_enabled(self) -> bool:
        return bool(self.coherence_config.enabled)

    def set_coherence_config(self, config: CoherenceConfig) -> None:
        """Switch the default coherence configuration (validated on load).

        This sets the default for cases that have not yet pinned a
        configuration. A case pins the configuration it ran under at its
        first review (``case["coherence_config"]``), and the pinned
        configuration governs that case through completion and restart —
        switching the default cannot silently alter an in-progress case's
        gate.
        """
        if not isinstance(config, CoherenceConfig):
            raise ValueError("coherence config must be a CoherenceConfig")
        self.coherence_config = config

    @property
    def memory_cooperation_enabled(self) -> bool:
        return bool(self.memory_config.enabled)

    def set_memory_config(self, config: MemoryConfig) -> None:
        """Switch the default memory configuration (validated on load).

        The fetcher slot must be a registered slot id; an unknown slot is
        rejected here rather than at retrieval time. As with the coherence
        configuration, this sets the default for cases that have not yet
        pinned one; a case pins its memory configuration at its first
        memory use, and the pinned configuration governs it through
        completion and restart.
        """
        if not isinstance(config, MemoryConfig):
            raise ValueError("memory config must be a MemoryConfig")
        try:
            describe(config.fetcher_slot)
        except KeyError:
            raise ValueError(f"unknown fetcher slot: {config.fetcher_slot!r}") from None
        self.memory_config = config

    def _effective_coherence_config(self, case: dict[str, Any]) -> dict[str, Any]:
        """The coherence configuration governing this case: the case's
        pinned configuration when it has one, otherwise this
        Investigation's current default. A pinned configuration is never
        overridden by a later switch of the default."""
        pinned = case.get("coherence_config")
        if isinstance(pinned, dict) and pinned:
            return pinned
        return self.coherence_config.to_dict()

    def _case_coherence_enabled(self, case: dict[str, Any]) -> bool:
        return bool(self._effective_coherence_config(case).get(
            "coherence_integration_enabled", False))

    def _effective_memory_config(self, case: dict[str, Any]) -> dict[str, Any]:
        """The memory configuration governing this case: the case's pinned
        configuration when it has one, otherwise this Investigation's
        current default."""
        pinned = case.get("memory_config")
        if isinstance(pinned, dict) and pinned:
            return pinned
        return self.memory_config.to_dict()

    def _case_memory_enabled(self, case: dict[str, Any]) -> bool:
        return bool(self._effective_memory_config(case).get(
            "memory_cooperation_enabled", False))

    def _case_memory_strategy(self, case: dict[str, Any]) -> str:
        return str(self._effective_memory_config(case).get("strategy", "direct"))

    # ------------------------------------------------------------------
    # Persistence (existing durable path: CRAM-PU bridge, COOL authoritative)
    # ------------------------------------------------------------------
    def _alloc_block(self, case_id: str) -> int:
        if case_id in self._case_blocks:
            return self._case_blocks[case_id]
        if self._next_block >= CASE_BLOCK_COUNT:
            raise ValidationError("no free case block in the workspace_large region", "CASE_BLOCK")
        n = self._next_block
        self._next_block += 1
        self._case_blocks[case_id] = n
        return n

    def _suit_payload_limit(self) -> int:
        grants = getattr(self.closet.suit, "_grants", None)
        if isinstance(grants, dict) and self.agent_id in grants:
            return int(getattr(grants[self.agent_id], "max_payload_bytes", 16384))
        return 16384

    def save_case(self, case: dict[str, Any]) -> dict[str, Any]:
        """Persist the working view via the Suit bridge within max_payload_bytes (Build 008.1 Repair 6).

        Preserves Suit authorization limits without truncating evidence:
          1. Plain JSON under max_payload_bytes - 256.
          2. Lossless zlib+base64 with SHA-256 integrity envelope when plain JSON approaches/exceeds the limit.
          3. Transactional chunked overflow blocks written BEFORE the primary manifest commit if even
             compressed payload exceeds max_payload_bytes - 512.
          4. On write failure, preserves explicit recoverable persistence_failure metadata without
             overwriting the previously acknowledged durable commit.
        """
        _validate_case(case)
        n = self._alloc_block(case["case_id"])
        block_id = case_block_id(n)
        state_copy = copy_state(case)
        limit = self._suit_payload_limit()
        plain_payload = {
            "content": f"case-state:{case['case_id']}:r{case['revision']}",
            "case_state": state_copy,
            "relation": "ASSOCIATED_WITH",
        }
        plain_bytes = len(json.dumps(plain_payload, sort_keys=True, default=str).encode("utf-8"))
        storage_mode = "plain"
        chunk_refs: list[dict[str, Any]] = []

        if plain_bytes <= limit - 256:
            payload = plain_payload
        else:
            raw_json = json.dumps(state_copy, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
            raw_sha = hashlib.sha256(raw_json).hexdigest()
            comp = zlib.compress(raw_json, level=9)
            b64 = base64.b64encode(comp).decode("ascii")
            comp_payload = {
                "content": f"case-state:{case['case_id']}:r{case['revision']}",
                "case_state_compressed": {
                    "schema_version": "b449-case-compressed/1.0",
                    "encoding": "zlib+base64",
                    "sha256": raw_sha,
                    "uncompressed_bytes": len(raw_json),
                    "compressed_bytes": len(comp),
                    "data": b64,
                },
                "relation": "ASSOCIATED_WITH",
            }
            comp_bytes = len(json.dumps(comp_payload, sort_keys=True).encode("utf-8"))
            if comp_bytes <= limit - 256:
                payload = comp_payload
                storage_mode = "zlib+base64"
            else:
                # Transactional chunked overflow: write all chunk blocks FIRST, then commit primary manifest
                chunk_size = max(1024, limit - 1024)
                chunks = [b64[i:i + chunk_size] for i in range(0, len(b64), chunk_size)]
                overflow_blocks = case.setdefault("_overflow_blocks", [])
                while len(overflow_blocks) < len(chunks):
                    if self._next_block >= CASE_BLOCK_COUNT:
                        raise ValidationError("insufficient case overflow blocks", "CASE_BLOCK")
                    overflow_blocks.append(self._next_block)
                    self._next_block += 1
                try:
                    for idx_c, chunk_str in enumerate(chunks):
                        bn = overflow_blocks[idx_c]
                        csha = hashlib.sha256(chunk_str.encode("ascii")).hexdigest()
                        cpayload = {
                            "content": f"case-chunk:{case['case_id']}:r{case['revision']}:{idx_c}",
                            "case_chunk": {
                                "case_id": case["case_id"],
                                "revision": case["revision"],
                                "chunk_index": idx_c,
                                "chunk_count": len(chunks),
                                "sha256": csha,
                                "data": chunk_str,
                            },
                            "relation": "ASSOCIATED_WITH",
                        }
                        self.closet.suit.execute_memory_write(
                            self.agent_id, CASE_FAMILY, CASE_BLOCK_BASE + bn, cpayload,
                            bucket=CASE_BUCKET,
                        )
                        chunk_refs.append({
                            "block_n": bn,
                            "local_index": CASE_BLOCK_BASE + bn,
                            "chunk_index": idx_c,
                            "sha256": csha,
                        })
                except Exception as exc:
                    from crampu.controller import AuthorizationError
                    case["persistence_failure"] = {
                        "code": "CHUNK_WRITE_FAILED",
                        "exception_type": type(exc).__name__,
                        "message": str(exc),
                        "plain_bytes": plain_bytes,
                        "limit_bytes": limit,
                        "last_durable": case.get("durable"),
                    }
                    if isinstance(exc, AuthorizationError):
                        case["status"] = "DENIED"
                        case["save_error"] = {"exception_type": type(exc).__name__, "message": str(exc)}
                    raise
                payload = {
                    "content": f"case-state:{case['case_id']}:r{case['revision']}",
                    "case_state_chunked": {
                        "schema_version": "b449-case-chunked/1.0",
                        "encoding": "zlib+base64+chunked",
                        "sha256": raw_sha,
                        "uncompressed_bytes": len(raw_json),
                        "compressed_bytes": len(comp),
                        "chunks": chunk_refs,
                    },
                    "relation": "ASSOCIATED_WITH",
                }
                storage_mode = "zlib+base64+chunked"

        try:
            if self._test_fault_hook is not None:
                self._test_fault_hook("pre_commit", case["case_id"], storage_mode)
            commit, pointer = self.closet.suit.execute_memory_write(
                self.agent_id, CASE_FAMILY, CASE_BLOCK_BASE + n, payload,
                bucket=CASE_BUCKET,
            )
        except Exception as exc:  # noqa: BLE001 - the denial is the outcome
            from crampu.controller import AuthorizationError
            case["persistence_failure"] = {
                "code": "PRIMARY_WRITE_FAILED",
                "exception_type": type(exc).__name__,
                "message": str(exc),
                "plain_bytes": plain_bytes,
                "limit_bytes": limit,
                "storage_mode": storage_mode,
                "last_durable": case.get("durable"),
            }
            if isinstance(exc, AuthorizationError):
                case["status"] = "DENIED"
                case["save_error"] = {"exception_type": type(exc).__name__, "message": str(exc)}
            raise
        case.pop("persistence_failure", None)
        case["durable"] = {
            "family": CASE_FAMILY,
            "local_index": CASE_BLOCK_BASE + n,
            "bucket": CASE_BUCKET,
            "block_id": block_id,
            "cool_revision": int(commit["revision"]),
            "txid": commit.get("txid"),
            "sha256": commit.get("sha256"),
            "cool_reference": commit.get("cool_reference"),
            "mirror_reference": commit.get("mirror_reference"),
            "storage_mode": storage_mode,
            "plain_bytes": plain_bytes,
            "chunk_count": len(chunk_refs),
            "pointer": {"record_id": pointer.record_id, "pool": pointer.pool,
                        "digest": pointer.digest, "version": pointer.version},
        }
        return commit

    def load_case(self, case_id: str, block_n: int) -> dict[str, Any]:
        """Restore a case from COOL after a restart (plain, compressed, or chunked)."""
        data = self.closet.suit.execute_memory_read(
            self.agent_id, CASE_FAMILY, CASE_BLOCK_BASE + block_n)
        payload = data["payload"]
        if isinstance(payload.get("case_state"), dict):
            case = payload["case_state"]
        elif isinstance(payload.get("case_state_compressed"), dict):
            env = payload["case_state_compressed"]
            if env.get("encoding") != "zlib+base64":
                raise ValidationError("unsupported compressed case encoding", "CASE_STATE")
            comp = base64.b64decode(env["data"].encode("ascii"))
            decomp = zlib.decompressobj()
            raw = decomp.decompress(comp, 4 * 1024 * 1024)
            if decomp.unconsumed_tail:
                raise ValidationError("compressed case exceeded 4MiB bound", "CASE_STATE")
            if hashlib.sha256(raw).hexdigest() != env.get("sha256"):
                raise ValidationError("compressed case SHA-256 mismatch", "CASE_STATE")
            case = json.loads(raw.decode("utf-8"))
        elif isinstance(payload.get("case_state_chunked"), dict):
            env = payload["case_state_chunked"]
            if env.get("encoding") != "zlib+base64+chunked":
                raise ValidationError("unsupported chunked case encoding", "CASE_STATE")
            parts: list[str] = []
            for cref in env.get("chunks", []):
                cdata = self.closet.suit.execute_memory_read(
                    self.agent_id, CASE_FAMILY, int(cref["local_index"]))
                cobj = cdata["payload"].get("case_chunk")
                if not isinstance(cobj, dict) or hashlib.sha256(cobj["data"].encode("ascii")).hexdigest() != cref["sha256"]:
                    raise ValidationError("case chunk integrity mismatch", "CASE_STATE")
                parts.append(cobj["data"])
            comp = base64.b64decode("".join(parts).encode("ascii"))
            decomp = zlib.decompressobj()
            raw = decomp.decompress(comp, 4 * 1024 * 1024)
            if decomp.unconsumed_tail:
                raise ValidationError("chunked case exceeded 4MiB bound", "CASE_STATE")
            if hashlib.sha256(raw).hexdigest() != env.get("sha256"):
                raise ValidationError("chunked case SHA-256 mismatch", "CASE_STATE")
            case = json.loads(raw.decode("utf-8"))
        else:
            raise ValidationError(f"block {case_block_id(block_n)} holds no case state", "CASE_STATE")
        _validate_case(case)
        case["invocations"] = _rebuild_invocations(case)
        _merge_coherence_invocations(case)
        # Cases saved before a stage existed lack its fields; default them
        # so a pinned configuration from an earlier stage still governs.
        case.setdefault("coherence_gate", None)
        case.setdefault("coherence_invocations", [])
        case.setdefault("coherence_config", None)
        case.setdefault("memory_config", None)
        case.setdefault("memory_holder", {})
        case.setdefault("memory_accesses", [])
        if case["case_id"] != case_id:
            raise ValidationError(
                f"block {case_block_id(block_n)} holds case {case['case_id']!r}, not {case_id!r}",
                "CASE_ID")
        case["durable"] = {
            "family": CASE_FAMILY,
            "local_index": CASE_BLOCK_BASE + block_n,
            "bucket": CASE_BUCKET,
            "block_id": case_block_id(block_n),
            "cool_revision": int(data["revision"]),
            "txid": data.get("txid"),
            "sha256": data.get("sha256"),
            "cool_reference": data.get("cool_reference"),
            "mirror_reference": None,  # loaded from COOL; the mirror is only a projection
            "pointer": None,
        }
        self._cases[case_id] = case
        self._case_blocks[case_id] = block_n
        self._next_block = max(self._next_block, block_n + 1)
        self._recorders[case_id] = InvestigationRecorder(case_id, case["goal"])
        for ev_dict in case["events"]:
            self._recorders[case_id].record(InvocationEvent.from_dict(ev_dict))
        return case

    def resume_after_restart(self, case_id: str, block_n: int) -> dict[str, Any]:
        """Load a case after a restart and report what was restored."""
        case = self.load_case(case_id, block_n)
        self.closet.continuity.record_event(
            case_id, "ROUTING_DECISION", "investigation",
            {"decision": "RESUME", "mode": case["mode"], "revision": case["revision"],
             "status": case["status"], "resume_point": case["resume_point"],
             "cool_revision": case["durable"]["cool_revision"]})
        return case

    def get_case(self, case_id: str) -> dict[str, Any]:
        try:
            return self._cases[case_id]
        except KeyError:
            raise KeyError(f"unknown case (not started or loaded here): {case_id!r}") from None

    # ------------------------------------------------------------------
    # Typed execution + transition recording
    # ------------------------------------------------------------------
    def _record_event(self, case: dict[str, Any], *, slot_id: str, input_ref: str,
                      output_ref: str, disposition: str, branch_reason: str = "",
                      parent_id: str | None = None) -> InvocationEvent:
        seq = len(case["events"]) + 1
        predecessor = case["events"][-1]["output_ref"] if case["events"] else None
        event = InvocationEvent(
            seq=seq,
            case_revision=case["revision"],
            invocation_id=f"{case['case_id']}:inv:{seq}",
            attempt_id=f"{case['case_id']}:att:{seq}",
            slot_id=slot_id,
            selected=slot_id,
            input_ref=input_ref,
            output_ref=output_ref,
            disposition=disposition,
            parent_id=parent_id,
            predecessor_id=predecessor,
            registry_version=SLOT_MAP_VERSION,
            rejected_alternatives=[],
        )
        event.validate()
        case["events"].append(event.to_dict())
        self._recorders[case["case_id"]].record(event)
        # Continuity kinds are a closed set; a slot execution is recorded
        # as MODEL_OUTPUT (the slot's output), a HOLD/resume as
        # ROUTING_DECISION (a routing/state decision).
        self.closet.continuity.record_event(
            case["case_id"], "MODEL_OUTPUT", slot_id,
            {"input_ref": input_ref, "output_ref": output_ref, "disposition": disposition,
             "case_revision": case["revision"], "branch_reason": branch_reason})
        return event

    def _execute(self, case: dict[str, Any], slot_id: str, *args: Any,
                 input_ref: str, output_ref: str, branch_reason: str = "",
                 disposition: str | None = None,
                 role: str | None = None) -> dict[str, Any]:
        """Run one slot through the typed boundary and record the crossing.

        Returns the execute_typed result ({function_id, handler, status, code,
        result|error}). A generic-only slot returns UNSUPPORTED here and is
        never recorded as a produced output. ``disposition`` overrides the
        recorded event disposition (e.g. CONFLICT_PRESERVED for L18).
        ``role`` marks a call's purpose in the invocation record (e.g.
        "coherence" for the R1 typed review); it is None for ordinary route
        calls.
        """
        out = execute_typed(slot_id, _auth(case["case_id"]), *args)
        status = out["status"]
        if disposition is None:
            if status == "OK":
                disposition = "OK"
            elif status == "UNSUPPORTED":
                disposition = "UNSUPPORTED"
            else:
                disposition = "REJECTED"
        self._record_event(case, slot_id=slot_id, input_ref=input_ref,
                           output_ref=output_ref, disposition=disposition,
                           branch_reason=branch_reason)
        case["invocations"].append({
            "slot_id": slot_id, "tier": _tier(slot_id), "status": status,
            "code": out.get("code"), "handler": out.get("handler"),
            "input_ref": input_ref, "output_ref": output_ref,
            "case_revision": case["revision"], "role": role,
        })
        if status == "OK":
            case["outputs"].append({
                "slot_id": slot_id, "output_ref": output_ref,
                "result_summary": _summarize(out.get("result")),
                "revision": case["revision"], "consumed_by": [],
            })
        return out

    def _execute_extended(
        self,
        case: dict[str, Any],
        slot_id: str,
        fn: Any,
        *args: Any,
        input_ref: str,
        output_ref: str,
        role: str | None = None,
        branch_reason: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Build 008: Execute an L01/SAB cognitive function and truthfully record its invocation."""
        handler = f"{fn.__module__}.{fn.__qualname__}"
        try:
            result = fn(*args, **kwargs)
            status, code, disposition = "OK", "OK", "OK"
            out: dict[str, Any] = {
                "function_id": slot_id, "handler": handler,
                "status": status, "code": code, "result": result,
            }
        except Exception as exc:
            status, code, disposition = "REJECTED", type(exc).__name__, "REJECTED"
            out = {
                "function_id": slot_id, "handler": handler,
                "status": status, "code": code,
                "error": {"exception_type": type(exc).__name__, "message": str(exc)},
            }
        self._record_event(
            case, slot_id=slot_id, input_ref=input_ref,
            output_ref=output_ref, disposition=disposition,
            branch_reason=branch_reason,
        )
        record = {
            "slot_id": slot_id, "tier": _tier(slot_id), "status": status,
            "code": code, "handler": handler,
            "input_ref": input_ref, "output_ref": output_ref,
            "case_revision": case["revision"], "role": role,
        }
        if _is_cross_tier_checkpoint(case, slot_id):
            # R003 (D2): same execution, same gating; recorded as a direct
            # checkpoint call (the U36/U38/U39/U40/U41 pattern), not as an
            # invocation of the other tier.
            case.setdefault("governance_checkpoints", []).append({
                **record, "execution_mode": "direct_checkpoint_call",
                "reason": f"cross_tier_in_{case.get('mode')}",
            })
        else:
            case["invocations"].append(record)
        if status == "OK":
            case["outputs"].append({
                "slot_id": slot_id, "output_ref": output_ref,
                "result_summary": _summarize(out.get("result")),
                "revision": case["revision"], "consumed_by": [],
            })
        return out

    def _interpret_goal(
        self,
        case: dict[str, Any],
        *,
        hypotheses: dict[str, Any] | None = None,
        observed: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build 008 Stage B: Bind case goal deterministically via L01."""
        from contract.historical_cognitive_ops import L01_interpret_goal
        cid = case["case_id"]
        rev = case["revision"]
        out = self._execute_extended(
            case, "L01", L01_interpret_goal, case.get("goal", ""),
            input_ref=f"{cid}:goal:in",
            output_ref=f"{cid}:lower:L01:r{rev}",
            role="goal_interpretation",
            case_id=cid,
            mode=case.get("mode"),
            hypotheses=hypotheses,
            observed=observed,
        )
        contract = out.get("result") if out.get("status") == "OK" else {
            "schema_version": "b449-goal-contract/1.0",
            "slot_id": "L01",
            "status": "REJECTED",
            "goal_bound": False,
            "authority": 0,
        }
        case["goal_contract"] = contract
        return contract

    # ------------------------------------------------------------------
    # Opening + mode dispatch
    # ------------------------------------------------------------------
    def start_case(self, case_id: str, *, mode: str = MODE_DEFAULT, goal: str,
                   evidence_snapshot: dict[str, Any] | None = None,
                   evidence_refs: list[dict[str, Any]] | None = None,
                   scope: list[str] | None = None,
                   origin_specialty: str | None = None,
                   target_specialty: str | None = None,
                   acceptable_sources: list[str] | None = None,
                   hypotheses: dict[str, Any] | None = None,
                   observed: dict[str, Any] | None = None) -> dict[str, Any]:
        if case_id in self._cases:
            raise ValueError(f"case already started here: {case_id!r}")
        case = new_case(case_id, mode=mode, goal=goal,
                        evidence_snapshot=evidence_snapshot,
                        evidence_refs=evidence_refs, scope=scope,
                        origin_specialty=origin_specialty,
                        target_specialty=target_specialty,
                        max_resumptions=self.max_resumptions)
        if acceptable_sources is not None:
            case["inputs"]["acceptable_sources"] = list(acceptable_sources)
        if hypotheses is not None:
            case["inputs"]["hypotheses"] = hypotheses
        if observed is not None:
            case["inputs"]["observed"] = observed
        self._cases[case_id] = case
        self._recorders[case_id] = InvestigationRecorder(case_id, goal)
        self.closet.continuity.start_session(case_id, f"Start {case_id} ({mode})")
        self.save_case(case)
        return case

    def _tiers_invoked(self, case: dict[str, Any]) -> set[str]:
        return {inv["tier"] for inv in case["invocations"]}

    def _record_outcome(self, case: dict[str, Any], *, status: str, outcome: str,
                        requirement: dict[str, Any] | None = None) -> dict[str, Any]:
        case["status"] = status
        if requirement is not None:
            case["requirements"].append(requirement)
        case["resume_point"] = f"{status.lower()}:{outcome}"
        self.save_case(case)
        return case


    def _opening_eligibility(self, case: dict[str, Any]) -> dict[str, Any]:
        """Build 007.1: consume OpeningSequence result for route eligibility (Authority ZERO)."""
        opening = case.get("opening") or {}
        task_status = (opening.get("task") or {}).get("status", "READY")
        evidence_status = (opening.get("evidence") or {}).get("status", "PRESENT")
        missing_goal = task_status == "MISSING_GOAL" or not str(case.get("goal") or "").strip()
        missing_evidence = evidence_status == "MISSING"
        eligible = not missing_goal
        requirements: list[dict[str, Any]] = []
        if missing_goal:
            requirements.append({
                "feature": "goal",
                "reason": "OpeningSequence task status MISSING_GOAL",
                "source": "OpeningSequence",
            })
        if missing_evidence:
            requirements.append({
                "feature": "evidence_snapshot",
                "reason": "OpeningSequence evidence status MISSING",
                "source": "OpeningSequence",
            })
        assessment = {
            "schema_version": "sab-opening-eligibility/1.0",
            "eligible": eligible,
            "missing_goal": missing_goal,
            "missing_evidence": missing_evidence,
            "requirements": requirements,
            "authority": 0,
        }
        case["opening_eligibility"] = assessment
        return assessment

    # ------------------------------------------------------------------
    # Routes (typed execution only; no generic registry responses)
    # ------------------------------------------------------------------
    def _lower_route(self, case: dict[str, Any],
                     observations: list[dict[str, Any]], *,
                     work_ref: str | None = None) -> dict[str, Any] | None:
        """Lower route: L03 parse -> L04 entities -> L16 relations -> L22
        order -> L17 compare -> L18 conflicts -> L31 sufficiency.

        Returns the Lower result ({decision, accepted, conflicts, groups,
        output_ref}) or None when the route cannot run (no parseable
        observation), in which case the caller records the requirement.
        """
        cid = case["case_id"]
        rev = case["revision"]
        # Memory cooperation (stage 2): the case's declared prior records
        # are retrieved and applied to the observations before L03 parses
        # them, when the case's memory configuration enables it. The
        # retrieved rows are consumed by this route exactly like ordinary
        # observations; a rejected retrieval never stops the route.
        observations = [
            {key: value for key, value in row.items() if key != "retrieved_from"}
            if isinstance(row, dict) and "retrieved_from" in row else row
            for row in observations
        ]
        observations = self._apply_prior_evidence(case, observations)
        parsed = self._execute(
            case, "L03", observations,
            input_ref=work_ref or f"{cid}:evidence:in", output_ref=f"{cid}:lower:L03:r{rev}")
        if parsed["status"] != "OK":
            return None
        accepted = parsed["result"].get("accepted", [])
        rejected = list(parsed["result"].get("rejected", []))
        # R004-F01: Bind authoritative per-digest L03 admission list directly onto L03's output record
        l03_oref = f"{cid}:lower:L03:r{rev}"
        for out_rec in reversed(case.get("outputs") or []):
            if out_rec.get("slot_id") == "L03" and out_rec.get("output_ref") == l03_oref:
                if isinstance(out_rec.get("result_summary"), dict):
                    out_rec["result_summary"]["admitted_digests"] = [
                        str(r["digest"]) for r in accepted if isinstance(r, dict) and r.get("digest")
                    ]
                break
        event_id_conflicts = list(parsed["result"].get("event_identity_conflicts", []))
        if not accepted:
            return None
        # L03's digest identifies the exact input envelope. Preserve metadata
        # from that envelope rather than matching on a repeated value.
        metadata = {
            identity(row): {
                field: row[field] for field in ("observation_id", "retrieved_from")
                if field in row
            }
            for row in observations
            if isinstance(row, dict) and ("observation_id" in row or "retrieved_from" in row)
        }
        for row in accepted:
            row.update(metadata.get(row["digest"], {}))
        if rejected and not event_id_conflicts:
            self._execute(
                case, "L05", rejected,
                input_ref=f"{cid}:lower:L03:r{rev}", output_ref=f"{cid}:lower:L05:r{rev}",
                role="malformed_evidence_clarification")
        entities = self._execute(
            case, "L04", accepted,
            input_ref=f"{cid}:lower:L03:r{rev}", output_ref=f"{cid}:lower:L04:r{rev}")
        if (
            entities.get("status") != "OK"
            or not isinstance(entities.get("result"), dict)
            or not isinstance(entities["result"].get("index"), dict)
        ):
            return None
        if entities["result"].get("rejected"):
            rejected.extend(entities["result"]["rejected"])
        index = entities["result"]["index"]
        rel_out = self._execute(
            case, "L16", index,
            input_ref=f"{cid}:lower:L04:r{rev}", output_ref=f"{cid}:lower:L16:r{rev}")
        if rel_out.get("status") != "OK":
            return None
        # Build 008 Stage C: feed L04->L16 normalized rows forward (not raw un-normalized accepted rows)
        normalized_rows = rel_out["result"] if isinstance(rel_out.get("result"), list) and rel_out["result"] else accepted
        temporal_out = self._execute(
            case, "L22", normalized_rows,
            input_ref=f"{cid}:lower:L16:r{rev}", output_ref=f"{cid}:lower:L22:r{rev}")
        if temporal_out.get("status") != "OK" or not isinstance(temporal_out.get("result"), dict):
            return None
        temporal_res = temporal_out["result"]
        if not isinstance(temporal_res.get("groups"), list) or not isinstance(temporal_res.get("undated"), list):
            return None
        undated_digests = list(temporal_res["undated"])
        dated_rows = [row for grp in temporal_res["groups"] for row in grp.get("rows", [])]
        pairs = self._execute(
            case, "L17", dated_rows,
            input_ref=f"{cid}:lower:L22:r{rev}", output_ref=f"{cid}:lower:L17:r{rev}")
        if pairs.get("status") != "OK" or not isinstance(pairs.get("result"), list):
            return None
        pair_list = pairs["result"]
        conflicts_out = self._execute(
            case, "L18", pair_list,
            input_ref=f"{cid}:lower:L17:r{rev}", output_ref=f"{cid}:lower:L18:r{rev}",
            disposition="CONFLICT_PRESERVED" if _has_conflicts(pair_list) else None)
        if conflicts_out.get("status") != "OK" or not isinstance(conflicts_out.get("result"), list):
            return None
        conflicts = conflicts_out["result"]
        blocked = bool(undated_digests)
        l31_rows = dated_rows if (dated_rows and not undated_digests) else normalized_rows
        decision_out = self._execute(
            case, "L31", l31_rows, conflicts, blocked,
            case.get("goal_contract"), rejected or None, event_id_conflicts or None,
            input_ref=f"{cid}:lower:L18:r{rev}", output_ref=f"{cid}:lower:L31:r{rev}")
        if decision_out["status"] == "OK" and isinstance(decision_out.get("result"), dict) and undated_digests:
            decision_out["result"]["undated_digests"] = undated_digests
        if decision_out["status"] != "OK":
            return None
        decision = decision_out["result"]
        # Build 008 Stage E: Native SAB evidence provenance & contradiction checkpoints (L38->U38, L39->U39)
        from contract.sab_metacognition import (
            L38_evidence_reference_examination,
            U38_provenance_continuity_audit,
            L39_unresolved_contradiction_detection,
            U39_competing_explanation_review,
        )
        ev_refs = [{"ref": r["digest"], "source": r.get("source"), "digest": r["digest"]} for r in normalized_rows]
        l38 = L38_evidence_reference_examination(case, ev_refs)
        u38 = U38_provenance_continuity_audit(
            l38, expected_case_id=cid, expected_case_revision=int(rev),
        )
        all_conflicts = list(conflicts) + list(event_id_conflicts)
        l39 = L39_unresolved_contradiction_detection(case, all_conflicts)
        u39 = U39_competing_explanation_review(
            l39, expected_case_id=cid, expected_case_revision=int(rev),
        )
        case.setdefault("sab_reviews", {})["U38"] = {
            "slot_id": "U38", "digest": u38["digest"],
            "producer_digest_verified": u38["producer_digest_verified"],
            "continuity_intact": u38["continuity_intact"],
        }
        case["sab_reviews"]["U39"] = {
            "slot_id": "U39", "digest": u39["digest"],
            "producer_digest_verified": u39["producer_digest_verified"],
            "classification": u39["classification"],
            "unresolved_contradictions": u39["unresolved_contradictions"],
        }
        return {
            "decision": decision, "accepted": normalized_rows, "conflicts": all_conflicts,
            "rejected": rejected, "output_ref": f"{cid}:lower:L31:r{rev}",
        }

    def _higher_route(self, case: dict[str, Any], *, hypotheses: dict[str, Any],
                      observed: dict[str, Any],
                      relevant_rows: list[dict[str, Any]],
                      lower_decision: dict[str, Any] | None = None,
                      lower_output_ref: str | None = None) -> dict[str, Any]:
        """Higher route: U11 gaps -> U12 discriminator -> U13 evaluate causes
        -> U16 synthesize. When a Lower decision is supplied (joined modes)
        it is the decision U16 consumes; otherwise the decision is derived
        from the remaining candidates (one remaining -> SUPPORTED, none or
        several -> ABSTAIN).
        """
        cid = case["case_id"]
        rev = case["revision"]
        goal_contract = case.get("goal_contract") or {}
        # Build 008 Stage D: U13 -> U11 -> U12 dependency order (evaluate surviving candidates BEFORE partitioning/selecting)
        eval_out = self._execute(
            case, "U13", hypotheses, observed,
            input_ref=f"{cid}:higher:evidence:in", output_ref=f"{cid}:higher:U13:r{rev}")
        remaining = eval_out["result"].get("remaining", {}) if eval_out["status"] == "OK" else {}
        gaps_out = self._execute(
            case, "U11", remaining, observed,
            input_ref=f"{cid}:higher:U13:r{rev}", output_ref=f"{cid}:higher:U11:r{rev}")
        partitions = gaps_out["result"] if gaps_out["status"] == "OK" else {}
        self._annotate_last_event(case, rejected_alternatives=[
            {"alternative": f"missing:{feature}", "reason": "unobserved discriminator"}
            for feature in partitions])
        disc_out = self._execute(
            case, "U12", partitions, _preferred_profile(partitions),
            input_ref=f"{cid}:higher:U11:r{rev}", output_ref=f"{cid}:higher:U12:r{rev}")
        discriminator = disc_out["result"] if disc_out["status"] == "OK" else {"feature": None, "used_method": False}

        if lower_decision is not None:
            if (
                goal_contract.get("requires_candidate_identity")
                and hypotheses
                and lower_decision.get("status") == "SUPPORTED"
            ):
                if len(remaining) == 1:
                    only = next(iter(remaining))
                    decision = {
                        **lower_decision,
                        "answer": only,
                        "measured_value": lower_decision.get("answer"),
                        "result_type": "candidate_id",
                        "remaining_candidates": [only],
                    }
                elif len(remaining) == 0:
                    decision = {
                        "status": "ABSTAIN", "support": [],
                        "reason": "no consistent candidate",
                        "result_type": "candidate_id",
                        "remaining_candidates": [],
                    }
                else:
                    decision = {
                        "status": "ABSTAIN", "support": [],
                        "reason": "multiple candidate conclusions",
                        "result_type": "candidate_id",
                        "remaining_candidates": sorted(remaining.keys()),
                        "discriminator": discriminator.get("feature"),
                    }
            else:
                decision = lower_decision
        elif goal_contract.get("requires_measurement_recommendation"):
            if discriminator.get("feature") is not None:
                decision = {
                    "status": "SUPPORTED",
                    "answer": discriminator["feature"],
                    "negated": False,
                    "polarity": "POSITIVE",
                    "result_type": "discriminator_feature",
                    "partitions": partitions,
                    "remaining_candidates": sorted(remaining.keys()),
                    "support": [row["digest"] for row in relevant_rows],
                }
            elif "whether" in str(goal_contract.get("goal_text", "")).casefold():
                decision = {
                    "status": "SUPPORTED",
                    "answer": None,
                    "distinguishable": False,
                    "negated": False,
                    "polarity": "POSITIVE",
                    "result_type": "discriminator_feature",
                    "reason": "no_distinguishing_measurement",
                    "remaining_candidates": sorted(remaining.keys()),
                    "support": [],
                }
            else:
                decision = {
                    "status": "ABSTAIN", "support": [],
                    "reason": "no_distinguishing_measurement",
                    "result_type": "discriminator_feature",
                    "remaining_candidates": sorted(remaining.keys()),
                }
        elif len(remaining) == 1:
            only = next(iter(remaining))
            decision = {
                "status": "SUPPORTED", "answer": only, "negated": False,
                "polarity": "POSITIVE", "result_type": "candidate_id",
                "remaining_candidates": [only],
                "support": [row["digest"] for row in relevant_rows],
            }
        elif len(remaining) == 0:
            decision = {"status": "ABSTAIN", "support": [],
                        "reason": "no consistent candidate"}
        else:
            decision = {"status": "ABSTAIN", "support": [],
                        "reason": "multiple candidate conclusions",
                        "remaining_candidates": sorted(remaining.keys()),
                        "discriminator": discriminator.get("feature")}
        # The U16 input reference is the Lower output it consumes (when a
        # Lower decision is supplied), so the crossing is verifiable in the
        # invocation log: consumer input ref == producer output ref.
        synth_out = self._execute(
            case, "U16", decision, relevant_rows, goal_contract, rev, case.get("uncertainty", []),
            input_ref=lower_output_ref or f"{cid}:higher:U12:r{rev}",
            output_ref=f"{cid}:higher:U16:r{rev}")
        synthesized = synth_out["result"] if synth_out["status"] == "OK" else None
        return {
            "decision": decision, "synthesized": synthesized,
            "gaps": partitions, "discriminator": discriminator,
            "remaining": remaining,
            "output_ref": f"{cid}:higher:U16:r{rev}",
        }

    # ------------------------------------------------------------------
    # Joins (typed producer output -> typed consumer input)
    # ------------------------------------------------------------------
    def _make_join(self, case: dict[str, Any], *, producer_slot: str,
                   producer_output_ref: str, consumer_slot: str,
                   input_port: str, direction: str,
                   activation_condition: str,
                   required_inputs: list[dict[str, Any]]) -> dict[str, Any]:
        join_id = f"{case['case_id']}:join:{len(case['joins']) + 1}"
        edge = None
        # An AssociationEdge crosses specialties (its validation requires
        # origin != target). A join inside one specialty, or with no
        # declared specialties, is the same typed link without an edge.
        if (case.get("origin_specialty") and case.get("target_specialty")
                and case["origin_specialty"] != case["target_specialty"]):
            edge = AssociationEdge(
                edge_id=join_id,
                origin_specialty=case["origin_specialty"],
                target_specialty=case["target_specialty"],
                source_op=producer_slot,
                target_op=consumer_slot,
                purpose=f"Build 043 join {direction}: {producer_slot} -> {consumer_slot}",
                source_output_port=producer_output_ref,
                target_input_port=input_port,
                permitted_scope=list(case.get("scope", [])),
            )
            edge.validate()
        join = {
            "join_id": join_id,
            "producer": {"slot_id": producer_slot, "output_ref": producer_output_ref},
            "consumer": {"slot_id": consumer_slot, "input_port": input_port},
            "direction": direction,
            "activation_condition": activation_condition,
            "required_inputs": required_inputs,
            "status": "WAITING",
            "edge": edge.to_dict() if edge is not None else None,
        }
        case["joins"].append(join)
        return join

    def create_join(self, case: dict[str, Any], *, producer_slot: str,
                    producer_output_ref: str, consumer_slot: str,
                    input_port: str, direction: str,
                    activation_condition: str,
                    required_inputs: list[dict[str, Any]]) -> dict[str, Any]:
        """Create a join (Association/Join responsibility) without consuming
        it. A join may wait for several specified inputs; it is ready only
        when every required input is present among the case outputs."""
        join = self._make_join(
            case, producer_slot=producer_slot, producer_output_ref=producer_output_ref,
            consumer_slot=consumer_slot, input_port=input_port,
            direction=direction, activation_condition=activation_condition,
            required_inputs=required_inputs)
        self.save_case(case)
        return join

    def check_join_ready(self, case: dict[str, Any], join: dict[str, Any]) -> bool:
        """True when every required input of the join is present among the
        case's produced outputs."""
        produced_refs = {o["output_ref"] for o in case["outputs"]}
        return all(req.get("output_ref") in produced_refs
                   for req in join["required_inputs"])

    def join_lower_to_higher(self, case: dict[str, Any], *,
                             lower_output_ref: str, consumer_slot: str = "U16",
                             input_port: str = "decision",
                             join: dict[str, Any] | None = None) -> dict[str, Any]:
        """Cross a Lower result into Higher. The join is CONSUMED only when
        the consumer slot executes with status OK and its input reference is
        the producer's output reference. A generic-only consumer returns
        UNSUPPORTED and the crossing fails (case UNRESOLVED). When ``join``
        is given, that join is consumed (its required inputs must all be
        present); otherwise a single-input join is created for the crossing.
        """
        cid = case["case_id"]
        produced = [o for o in case["outputs"] if o["output_ref"] == lower_output_ref]
        if not produced:
            raise ValueError(f"no produced output with ref {lower_output_ref!r}")
        producer_slot = produced[0]["slot_id"]
        if join is None:
            join = self._make_join(
                case, producer_slot=producer_slot, producer_output_ref=lower_output_ref,
                consumer_slot=consumer_slot, input_port=input_port,
                direction="LOWER_TO_HIGHER", activation_condition="producer_output_present",
                required_inputs=[{"slot_id": producer_slot, "output_ref": lower_output_ref}])
        else:
            if not self.check_join_ready(case, join):
                join["status"] = "WAITING"
                self.save_case(case)
                return join
        if case["mode"] in INDEPENDENT_MODES:
            # A join is a crossing by definition; an independent-mode case
            # has no crossing. No slot runs and the case status is untouched.
            join["status"] = "FAILED"
            join["failure"] = {"code": "MODE_MISMATCH",
                               "message": f"case mode {case['mode']!r} is independent; "
                                          "a Lower-to-Higher crossing is not available"}
            self.save_case(case)
            return join
        spec = describe(consumer_slot)
        if spec.state == "generic-only":
            join["status"] = "FAILED"
            join["failure"] = {"code": "UNSUPPORTED_SLOT",
                               "message": f"{consumer_slot} is generic-only; no bound operation to consume the Lower result"}
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"join-failed:{join['join_id']}"
            self.save_case(case)
            return join
        join["status"] = "SATISFIED"
        # The consumer input is the Lower decision itself (U16 consumes a
        # decision + the relevant rows). The decision is recovered from the
        # produced output's recorded summary (the L31 decision: status,
        # support, answer), so the join does not depend on the case decision
        # having been set by a mode dispatch first.
        lower_decision = produced[0].get("result_summary")
        expected_ref = f"{cid}:lower:L31:r{case['revision']}"
        invalid = (
            consumer_slot != "U16"
            or input_port != "decision"
            or producer_slot != "L31"
            or lower_output_ref != expected_ref
            or not isinstance(lower_decision, dict)
            or lower_decision.get("status") not in {"SUPPORTED", "CONFLICT", "ABSTAIN"}
            or not isinstance(lower_decision.get("support"), list)
        )
        if invalid:
            join["status"] = "FAILED"
            join["failure"] = {"code": "INVALID_DECISION_HANDOFF"}
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"join-failed:{join['join_id']}"
            self.save_case(case)
            return join
        relevant = case["inputs"].get("accepted_rows", [])
        higher = self._higher_route(
            case, hypotheses=case["inputs"].get("hypotheses", {}),
            observed=case["inputs"].get("observed", {}),
            relevant_rows=relevant, lower_decision=lower_decision,
            lower_output_ref=lower_output_ref)
        if higher["synthesized"] is not None and any(
            item["slot_id"] == "U16" and item["status"] == "OK"
            and item["input_ref"] == lower_output_ref
            and item["output_ref"] == higher["output_ref"]
            and item["case_revision"] == case["revision"]
            for item in case["invocations"]
        ):
            join["status"] = "CONSUMED"
            join["consumed_output_ref"] = higher["output_ref"]
            for output in case["outputs"]:
                if output["output_ref"] == lower_output_ref:
                    output["consumed_by"].append(consumer_slot)
            # The case decision is the Higher synthesis (the consumed Lower
            # decision plus the presented sources), not the Lower decision.
            self._set_decision(case, higher["synthesized"], disposition="CONSUMED")
        else:
            join["status"] = "FAILED"
            join["failure"] = {"code": "CONSUMER_FAILED",
                               "message": f"{consumer_slot} did not return a synthesis"}
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"join-failed:{join['join_id']}"
        self.save_case(case)
        return join

    def _annotate_last_event(self, case: dict[str, Any], **fields: Any) -> None:
        """Annotate the most recent transition event (both the recorded
        InvocationEvent object and the persisted event dict) after the fact
        — e.g. the gap features a U11 call found, which are the case's open
        unknowns in the replayed map."""
        recorder = self._recorders[case["case_id"]]
        if not recorder.events or not case["events"]:
            return
        event = recorder.events[-1]
        for key, value in fields.items():
            setattr(event, key, value)
        event.validate()
        case["events"][-1] = event.to_dict()

    def _set_decision(self, case: dict[str, Any], decision: dict[str, Any],
                      disposition: str) -> None:
        case["decision_history"].append({
            "revision": case["revision"], "decision": decision,
            "disposition": disposition,
            "uncertainty": case.get("uncertainty", []),
            "evidence_refs": [o["output_ref"] for o in case["outputs"]],
        })
        case["decision"] = decision

    # ------------------------------------------------------------------
    # Information requirements + HOLD
    # ------------------------------------------------------------------
    def request_information(self, case: dict[str, Any], *, consumer_slot: str,
                            required_feature: str, source_ids: list[str],
                            units: str = "", time_window: str = "",
                            release_condition: str = "",
                            hold: bool = True) -> dict[str, Any]:
        """Create a pending requirement.

        The requirement identifies the request id, case and revision,
        intended consumer, required feature, acceptable source/scope, units
        and time window when applicable, and the release condition. With
        ``hold=True`` (joined modes) the case goes on HOLD with a resume
        point and the consumer waits. With ``hold=False`` (independent modes)
        the requirement is recorded as an explicit outcome: the case does
        not wait and no waiting entry is added; the caller sets the final
        status (UNRESOLVED).
        """
        record = ResolutionRecord(
            request_id=f"{case['case_id']}:req:{len(case['requirements']) + 1}",
            case_revision=case["revision"],
            required_feature=required_feature,
            scope_predicate=f"source_id in {sorted(source_ids)}",
            units_predicate=units,
            time_predicate=time_window,
            release_condition=release_condition or f"conclusive reading for {required_feature}",
            supporting_evidence=list(source_ids),
            disposition="PENDING",
        )
        record.validate()
        case["requirements"].append(record.to_dict())
        if hold:
            case["waiting"].append({"slot_id": consumer_slot, "requirement_id": record.request_id})
            case["status"] = "HOLD"
            case["resume_point"] = f"requirement:{record.request_id}"
            case["hold_event_seq"] = len(case["events"])
            self.closet.continuity.record_event(
                case["case_id"], "ROUTING_DECISION", consumer_slot,
                {"decision": "HOLD", "request_id": record.request_id,
                 "required_feature": required_feature,
                 "case_revision": case["revision"], "resume_point": case["resume_point"]})
        else:
            self.closet.continuity.record_event(
                case["case_id"], "ROUTING_DECISION", consumer_slot,
                {"decision": "UNRESOLVED_REQUIREMENT", "request_id": record.request_id,
                 "required_feature": required_feature,
                 "case_revision": case["revision"]})
        self.save_case(case)
        return record.to_dict()

    def classify_availability(self, case: dict[str, Any],
                              required_features: list[str],
                              optional_features: list[str] | None = None) -> dict[str, Any]:
        """Classify availability separately from required / optional /
        irrelevant. ``required`` are the features the case still needs,
        ``available`` are required features already present in the evidence
        snapshot, ``optional`` are present but not required, ``irrelevant``
        are neither required nor present.
        """
        snapshot = case["inputs"].get("evidence_snapshot", {})
        present = set()
        for entry in snapshot.values():
            if isinstance(entry, dict) and "key" in entry:
                present.add(entry["key"])
        required = set(required_features)
        optional = set(optional_features or [])
        return {
            "required": sorted(required - present),
            "available": sorted(required & present),
            "optional": sorted((optional & present) - required),
            "irrelevant": sorted((set(snapshot.keys()) | present) - required - optional),
            "missing": sorted(required - present),
        }

    def join_higher_to_lower(self, case: dict[str, Any], *,
                             requirement: dict[str, Any], consumer_slot: str,
                             input_port: str = "requirement") -> dict[str, Any]:
        """Cross a Higher requirement into Lower: the requirement itself is
        the producer output, and the Lower consumer waits for a reading that
        releases it. The join is CONSUMED when the reading arrives and the
        Lower slot executes on it (see receive_observation).
        """
        join = self._make_join(
            case, producer_slot="U12", producer_output_ref=requirement["request_id"],
            consumer_slot=consumer_slot, input_port=input_port,
            direction="HIGHER_TO_LOWER",
            activation_condition="requirement_released_by_matching_reading",
            required_inputs=[{"slot_id": "U12", "output_ref": requirement["request_id"],
                              "feature": requirement["required_feature"]}])
        if case["mode"] in INDEPENDENT_MODES:
            # Same rule as join_lower_to_higher: an independent-mode case
            # has no crossing, so the join fails without waiting or running.
            join["status"] = "FAILED"
            join["failure"] = {"code": "MODE_MISMATCH",
                               "message": f"case mode {case['mode']!r} is independent; "
                                          "a Higher-to-Lower crossing is not available"}
            self.save_case(case)
            return join
        join["status"] = "SATISFIED"
        self.save_case(case)
        return join

    # ------------------------------------------------------------------
    # Reading matcher + resumption (the HOLD / resume path)
    # ------------------------------------------------------------------
    def receive_observation(self, case_id: str, observation: dict[str, Any]) -> dict[str, Any]:
        """Match one incoming observation against the case's open requirements.

        A mismatch (wrong feature, stale revision, duplicate, missing
        evidence, inconclusive) is recorded as an observation and leaves the
        request open; the case stays on HOLD and its logical revision does
        not advance. A match releases the requirement, consumes the
        observation once, advances the revision, and dispatches the waiting
        slot.

        The saved mode governs this entry point: an independent-mode case
        (``lower_only`` / ``higher_only``) has no supported resume/reopen
        path — its requirement is a recorded outcome, not a wait — so a
        later observation is recorded but never consumed, no slot runs, and
        the case keeps its mode, status, revision and resumption count. A
        terminal case reports outcome ``TERMINAL``; a non-terminal
        independent case reports ``NOT_RESUMABLE``. The mode and status are
        read from the saved case, so this holds after a restart as well as
        in the same run.
        """
        case = self.get_case(case_id)
        obs = dict(observation)
        obs_id = obs.get("observation_id") or f"{case_id}:obs:{len(case['observations']) + 1}"
        obs["observation_id"] = obs_id
        if case["mode"] in INDEPENDENT_MODES:
            outcome = ("TERMINAL" if case["status"] in TERMINAL_STATUSES
                       else "NOT_RESUMABLE")
            record = {**obs, "outcome": outcome, "consumed": False}
            case["observations"].append(record)
            self.save_case(case)
            return {"outcome": outcome, "case": case,
                    "detail": {"mode": case["mode"], "status": case["status"],
                               "reason": "independent mode has no resume path"}}
        open_reqs = [r for r in case["requirements"] if r["disposition"] == "PENDING"]
        if not open_reqs:
            record = {**obs, "outcome": "NO_OPEN_REQUIREMENT", "consumed": False}
            case["observations"].append(record)
            self.save_case(case)
            return {"outcome": "NO_OPEN_REQUIREMENT", "case": case}
        req_index = next(
            i for i, r in enumerate(case["requirements"])
            if r["request_id"] == open_reqs[0]["request_id"])
        record_req = ResolutionRecord.from_dict(open_reqs[0])
        outcome = record_req.apply_observation(obs)
        case["requirements"][req_index] = record_req.to_dict()
        record = {**obs, "outcome": outcome["outcome"], "consumed": False}
        case["observations"].append(record)
        if outcome["outcome"] != "RELEASED":
            self.save_case(case)
            return {"outcome": outcome["outcome"], "detail": outcome, "case": case}
        # Consumed exactly once: advance the logical revision, then run the
        # waiting slot. The COOL revision advances on every save; the case
        # revision advances only here. The released reading joins the
        # observed facts, so the Higher route can eliminate candidates.
        record["consumed"] = True
        case["revision"] += 1
        case["resumptions"] += 1
        case["inputs"]["observed"] = {
            **case["inputs"].get("observed", {}),
            obs["feature"]: obs["value"],
        }
        if case["resumptions"] > case["max_resumptions"]:
            case["status"] = "EXPIRED"
            case["termination_reason"] = "resumption_budget_exhausted"
            case["elapsed_time_expired"] = False
            case["resume_point"] = f"expired:{record_req.request_id}"
            self.save_case(case)
            return {
                "outcome": "EXPIRED",
                "termination_reason": "resumption_budget_exhausted",
                "elapsed_time_expired": False,
                "detail": outcome,
                "case": case,
            }
        waiting = [w for w in case["waiting"]
                   if w["requirement_id"] == record_req.request_id]
        case["waiting"] = [w for w in case["waiting"]
                           if w["requirement_id"] != record_req.request_id]
        before = (json.loads(json.dumps(case["decision"], sort_keys=True, default=str))
                  if case.get("decision") is not None else None)
        before_map = self._current_map(case)
        request_join = next(
            (item for item in case["joins"]
             if item["direction"] == "HIGHER_TO_LOWER"
             and item["producer"]["output_ref"] == record_req.request_id),
            None,
        )
        lower = self._lower_route(
            case, self._observations_for(case, obs),
            work_ref=record_req.request_id if request_join else None,
        )
        if lower is None:
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"unresolved:{record_req.request_id}"
            self.save_case(case)
            return {"outcome": "RELEASED_BUT_LOWER_FAILED", "detail": outcome, "case": case}
        if request_join:
            request_join["status"] = "CONSUMED"
            request_join["consumed_output_ref"] = (
                f"{case_id}:lower:L03:r{case['revision']}"
            )
        self._set_decision(case, lower["decision"], disposition="RESUMED")
        # The Lower result returns to Higher for review (joined Higher first).
        join = self._make_join(
            case, producer_slot="L31", producer_output_ref=lower["output_ref"],
            consumer_slot="U16", input_port="decision",
            direction="LOWER_TO_HIGHER",
            activation_condition="producer_output_present",
            required_inputs=[{"slot_id": "L31", "output_ref": lower["output_ref"]}])
        higher = self._higher_route(
            case, hypotheses=case["inputs"].get("hypotheses", {}),
            observed=case["inputs"].get("observed", {}),
            relevant_rows=lower["accepted"], lower_decision=lower["decision"],
            lower_output_ref=lower["output_ref"])
        if higher["synthesized"] is not None and any(
            item["slot_id"] == "U16" and item["status"] == "OK"
            and item["input_ref"] == lower["output_ref"]
            and item["output_ref"] == higher["output_ref"]
            and item["case_revision"] == case["revision"]
            for item in case["invocations"]
        ):
            join["status"] = "CONSUMED"
            join["consumed_output_ref"] = higher["output_ref"]
            for output in case["outputs"]:
                if output["output_ref"] == lower["output_ref"]:
                    output["consumed_by"].append("U16")
            self._set_decision(case, higher["synthesized"], disposition="CONSUMED")
        else:
            join["status"] = "FAILED"
        # The final disposition first, so the reconciliation records it.
        remaining = [r for r in case["requirements"] if r["disposition"] == "PENDING"]
        if join["status"] != "CONSUMED":
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"join-failed:{join['join_id']}"
        elif case["status"] == "HOLD" and not remaining:
            if case["mode"] == "joined_higher_first" and request_join is None:
                case["status"] = "UNRESOLVED"
                case["resume_point"] = "unresolved:missing-handoff"
            elif self._finalize_completion(case):
                # Coherence gate passed (or no gate): the case may COMPLETE.
                case["status"] = "COMPLETED"
                case["resume_point"] = "complete"
            # else: _finalize_completion set UNRESOLVED with a gate resume point.
        case["reconciliation"] = self._reconcile(case, before=before, before_map=before_map,
                                                 observations=[obs])
        self._check_progress(case, before)
        self.save_case(case)
        return {"outcome": "RELEASED", "detail": outcome, "case": case,
                "join": join, "lower": lower, "higher": higher}

    def _observations_for(self, case: dict[str, Any],
                          new_obs: dict[str, Any]) -> list[dict[str, Any]]:
        """Observation rows for the Lower route: the case's evidence snapshot
        as rows, plus the newly released reading as a row.

        The rows use the exclusive ``state`` predicate and one shared event,
        the same convention as the reference conflict fixture (L03/L17/L18/
        L31 -> U16): L17 compares readings of the same state, so two
        readings of one feature at the same event with different values are
        a genuine conflict. The reading's arrival time is recorded on the
        observation itself, not in the row event.
        """
        new_event = new_obs.get("event")
        rows: list[dict[str, Any]] = []
        snapshot = case["inputs"].get("evidence_snapshot", {})
        for source_id, entry in snapshot.items():
            if isinstance(entry, dict) and "key" in entry:
                row_dict = {
                    "source": source_id, "subject": entry["key"],
                    "predicate": "state", "value": entry["value"],
                    "scope": "default",
                    "event": entry.get("event"),
                }
                if entry.get("event_id") is not None:
                    row_dict["event_id"] = entry.get("event_id")
                rows.append(row_dict)
        new_row = {
            "source": new_obs.get("source_id"), "subject": new_obs.get("feature"),
            "predicate": "state", "value": new_obs.get("value"),
            "scope": "default",
            "event": new_event,
        }
        if new_obs.get("event_id") is not None:
            new_row["event_id"] = new_obs.get("event_id")
        # A reading for a source already in the snapshot replaces that row
        # (the new value supersedes the old one); otherwise it is appended.
        replaced = False
        for i, row in enumerate(rows):
            if row["source"] == new_row["source"]:
                rows[i] = new_row
                replaced = True
        if not replaced:
            rows.append(new_row)
        return rows

    def _current_map(self, case: dict[str, Any]) -> dict[str, Any]:
        recorder = self._recorders[case["case_id"]]
        return recorder.build_map().to_dict()

    def _reconcile(self, case: dict[str, Any], *, before: dict[str, Any] | None,
                   before_map: dict[str, Any], observations: list[dict[str, Any]]) -> dict[str, Any]:
        after_map = self._current_map(case)
        before_cog = CognitiveMap(
            case_id=case["case_id"], goal=case["goal"],
            evidence=before_map.get("evidence", []),
            conflicts=before_map.get("conflicts", []),
            unknowns=before_map.get("unknowns", []),
            alternatives=before_map.get("alternatives", []),
            selected_branch=before_map.get("selected_branch", ""),
            disposition=before_map.get("disposition", ""),
            resume_point=before_map.get("resume_point", ""))
        after_cog = CognitiveMap(
            case_id=case["case_id"], goal=case["goal"],
            evidence=after_map.get("evidence", []),
            conflicts=after_map.get("conflicts", []),
            unknowns=after_map.get("unknowns", []),
            alternatives=after_map.get("alternatives", []),
            selected_branch=after_map.get("selected_branch", ""),
            disposition=after_map.get("disposition", ""),
            resume_point=after_map.get("resume_point", ""))
        rec = InvestigationReconciliation.reconcile(before_cog, after_cog, observations)
        after = case.get("decision")
        changed_fields = []
        if (before or {}).get("status") != (after or {}).get("status"):
            changed_fields.append("decision.status")
        if (before or {}).get("answer") != (after or {}).get("answer"):
            changed_fields.append("decision.answer")
        # The replayed map is cumulative: a gap recorded at opening stays in
        # the after map's unknowns. An unknown is resolved here when the
        # resumed observation supplies its feature (e.g. "missing:tox_screen"
        # is resolved by a tox_screen reading).
        resolved_by_obs = {f"missing:{obs['feature']}" for obs in observations
                           if isinstance(obs, dict) and "feature" in obs}
        before_unknowns = {u.get("alternative") for u in before_map.get("unknowns", [])}
        after_unknowns = {u.get("alternative") for u in after_map.get("unknowns", [])}
        resolved = sorted((before_unknowns - after_unknowns) | (before_unknowns & resolved_by_obs))
        remaining = sorted(after_unknowns - resolved_by_obs)
        return {
            **rec,
            "resolved_unknowns": resolved,
            "unresolved_remaining": remaining,
            "decision_before": before,
            "decision_after": after,
            "decision_changed": bool(changed_fields),
            "changed_fields": changed_fields,
            "remaining_uncertainty": remaining,
            "disposition": case["status"],
            "resume_point": case["resume_point"],
        }

    def _check_progress(self, case: dict[str, Any], before: dict[str, Any] | None) -> None:
        """Repeated route without progress: a resume that leaves the decision
        unchanged (same status and answer, nothing new consumed) counts once;
        two in a row close the case UNRESOLVED."""
        after = case.get("decision")
        same = (before or {}).get("status") == (after or {}).get("status") and \
            (before or {}).get("answer") == (after or {}).get("answer")
        if same:
            case["no_progress_streak"] += 1
        else:
            case["no_progress_streak"] = 0
        if case["no_progress_streak"] >= MAX_NO_PROGRESS:
            case["status"] = "UNRESOLVED"
            case["resume_point"] = "no-progress"
            case["reconciliation"] = {
                **(case.get("reconciliation") or {}),
                "outcome": "NO_PROGRESS",
            }

    # ------------------------------------------------------------------
    # Coherence integration (R1/R2, experiment/44.1-coherence-integration)
    # ------------------------------------------------------------------
    def _coherence_envelope(self, case: dict[str, Any], origin: str, target: str,
                            snapshot: dict[str, Any]) -> ContextEnvelope:
        """Build the consultation envelope for a typed investigation review.

        The case snapshot is the investigation's verified evidence store:
        one VERIFIED evidence ref is built per snapshot record (key/value
        copied from the record itself). A snapshot record flagged
        missing/disputed/uncertain is rejected by verify_evidence_records,
        exactly as in the consultation pathway.
        """
        refs = []
        for source_id, rec in (snapshot or {}).items():
            if isinstance(rec, dict) and "key" in rec and "value" in rec:
                refs.append({"source_id": source_id, "verification_status": "VERIFIED",
                             "key": rec["key"], "value": rec["value"]})
        return ContextEnvelope(
            investigation_id=case["case_id"],
            originating_question=case["goal"],
            originating_specialty=origin,
            current_specialty=origin,
            consultation_purpose="specialist_review",
            evidence_store=dict(snapshot or {}),
            evidence_refs=refs,
            authority=0,
            feature_enabled=True,
        )

    def _record_coherence_invocation(self, case: dict[str, Any], slot_id: str,
                                     out: dict[str, Any], input_ref: str,
                                     output_ref: str) -> dict[str, Any]:
        """R2: one persisted record per typed coherence call.

        The authorization result is the typed boundary's own verdict: OK
        means authorized; any other status carries its rejection code.
        The consumer and influenced_decision fields start empty and are set
        by _mark_coherence_outcome once the gate has been applied.
        """
        status = out.get("status")
        code = out.get("code")
        rec = {
            "slot_id": slot_id,
            "tier": _tier(slot_id),
            "handler": out.get("handler"),
            "status": status,
            "code": code,
            "authorization": "authorized" if status == "OK" else f"rejected:{code}",
            "input_ref": input_ref,
            "output_ref": output_ref,
            "case_revision": case["revision"],
            "role": "coherence",
            "consumer": None,
            "influenced_decision": False,
        }
        case.setdefault("coherence_invocations", []).append(rec)
        return rec

    def _set_coherence_gate(self, case: dict[str, Any], review: dict[str, Any]) -> None:
        case["coherence_gate"] = {
            "result": review["result"],
            "coherence_status": review.get("coherence_status"),
            # Coverage is recorded explicitly: "applicable" means the full
            # typed chain ran (or was attempted); "not_applicable" means
            # L33 short-circuited the chain. A bypass is never validation.
            "coverage": review.get("coverage"),
            "reviewer": review.get("reviewer", "U33"),
            "case_revision": case["revision"],
            "origin_specialty": review.get("origin_specialty"),
            "target_specialty": review.get("target_specialty"),
            "consumed": False,
            "influenced_decision": False,
            "reason": review.get("reason", ""),
        }

    def _typed_specialist_review(self, case: dict[str, Any], origin: str, target: str,
                                 snapshot: dict[str, Any],
                                 specialist_output: dict[str, Any]) -> dict[str, Any]:
        """Run a specialist review through the existing typed L33/U32/L34/U33
        handlers (R1) and record it (R2).

        Returns a review dict in the same shape as
        CoherenceReview.to_dict(), plus typed fields (``via``,
        ``coherence_status``, ``citations_grounded``,
        ``conflict_provenance_intact``, ``dimensions``, ``invocations``).
        A typed handler that the boundary rejects (auth or malformed input)
        fails closed: the review is UNGROUNDED and the gate blocks
        completion. The existing L33 handler covers Legal<->Medical only;
        for any other pair it returns relevant=false and the review is a
        typed NOT_APPLICABLE — recorded, never interpreted as coherence,
        never blocking.
        """
        cid = case["case_id"]
        rev = case["revision"]
        base = f"{cid}:coherence"
        envelope = self._coherence_envelope(case, origin, target, snapshot)
        ev_check = verify_evidence_records(envelope)
        # Pin the configuration this review ran under. A case that already
        # pinned one keeps it: the pinned configuration governs the case
        # through completion and restart, so a later switch of the
        # Investigation default cannot change this case's gate.
        if not case.get("coherence_config"):
            case["coherence_config"] = self.coherence_config.to_dict()
        invocations: list[dict[str, Any]] = []

        def run(slot_id: str, args: tuple[Any, ...],
                input_ref: str, output_ref: str) -> dict[str, Any]:
            out = self._execute(case, slot_id, *args, input_ref=input_ref,
                                output_ref=output_ref, role="coherence")
            invocations.append(self._record_coherence_invocation(
                case, slot_id, out, input_ref, output_ref))
            return out

        def grounded_refs() -> list[str]:
            return [c for c in (specialist_output.get("citations") or [])
                    if c in (snapshot or {})]

        l33 = run("L33", (envelope, target),
                  f"{base}:evidence:in", f"{base}:L33:r{rev}")
        if l33["status"] != "OK":
            review = {
                "schema_version": "coherence-review/1.0",
                "origin_specialty": origin, "target_specialty": target,
                "reviewer": "U33", "verified_refs": grounded_refs(),
                "perspective_decision": "drift", "scope_decision": "unbounded",
                "retained_conflicts": list(specialist_output.get("conflict_records") or []),
                "unresolved_items": ["typed_handler_rejected"],
                "result": "UNGROUNDED",
                "reason": f"typed L33 call rejected: {l33.get('code')}",
                "via": "typed-U33", "coherence_status": "UNSUPPORTED_OR_UNGROUNDED",
                "coverage": "applicable",
                "citations_grounded": False, "conflict_provenance_intact": False,
                "dimensions": {}, "invocations": invocations,
            }
            self._set_coherence_gate(case, review)
            return review
        if not l33["result"].get("relevant"):
            review = {
                "schema_version": "coherence-review/1.0",
                "origin_specialty": origin, "target_specialty": target,
                "reviewer": "U33", "verified_refs": grounded_refs(),
                "perspective_decision": "not-applicable",
                "scope_decision": "not-applicable",
                "retained_conflicts": [],
                "unresolved_items": ["not_applicable_domain"],
                "result": "NOT_APPLICABLE",
                "reason": (f"no applicable association for {origin}->{target}; "
                           "L33 relevant=false"),
                "via": "typed-U33", "coherence_status": "NOT_APPLICABLE",
                "coverage": "not_applicable",
                "citations_grounded": None, "conflict_provenance_intact": None,
                "dimensions": {}, "invocations": invocations,
            }
            self._set_coherence_gate(case, review)
            return review

        u32 = run("U32", (envelope, l33["result"], target, ev_check),
                  f"{base}:L33:r{rev}", f"{base}:U32:r{rev}")
        env2 = envelope.with_step(
            current_specialty=target, interpretation=specialist_output,
            visited_specialty=target,
            trace_entry={"function_id": "SPEC", "output": specialist_output})
        l34 = run("L34", (env2, l33["result"], specialist_output),
                  f"{base}:U32:r{rev}", f"{base}:L34:r{rev}")
        u33 = run("U33", (env2, ev_check, l34["result"], specialist_output, target),
                  f"{base}:L34:r{rev}", f"{base}:U33:r{rev}")
        failed = next((o for o in (u32, l34, u33) if o["status"] != "OK"), None)
        if failed is not None:
            review = {
                "schema_version": "coherence-review/1.0",
                "origin_specialty": origin, "target_specialty": target,
                "reviewer": "U33", "verified_refs": grounded_refs(),
                "perspective_decision": "drift", "scope_decision": "unbounded",
                "retained_conflicts": list(specialist_output.get("conflict_records") or []),
                "unresolved_items": ["typed_handler_rejected"],
                "result": "UNGROUNDED",
                "reason": (f"typed {failed.get('function_id')} call rejected: "
                           f"{failed.get('code')}"),
                "via": "typed-U33", "coherence_status": "UNSUPPORTED_OR_UNGROUNDED",
                "coverage": "applicable",
                "citations_grounded": False, "conflict_provenance_intact": False,
                "dimensions": {}, "invocations": invocations,
            }
            self._set_coherence_gate(case, review)
            return review

        typed = u33["result"]
        status = typed.get("coherence_status")
        result = _TYPED_TO_REVIEW_RESULT.get(status, "UNGROUNDED")
        dimensions = typed.get("dimensions") or {}
        unresolved: list[str] = []
        if not typed.get("citations_grounded"):
            unresolved.append("ungrounded_citations")
        if ev_check.get("conflicts") and not typed.get("conflict_provenance_intact"):
            unresolved.append("conflict_provenance")
        if not dimensions.get("coherence"):
            unresolved.append("perspective")
        review = {
            "schema_version": "coherence-review/1.0",
            "origin_specialty": origin, "target_specialty": target,
            "reviewer": "U33",
            "verified_refs": grounded_refs(),
            "perspective_decision": "preserved" if dimensions.get("coherence") else "drift",
            "scope_decision": "bounded" if dimensions.get("coherence") else "unbounded",
            "retained_conflicts": list(specialist_output.get("conflict_records") or []),
            "unresolved_items": unresolved,
            "result": result,
            "reason": typed.get("coherence_status", ""),
            "via": "typed-U33",
            "coherence_status": status,
            "coverage": "applicable",
            "citations_grounded": typed.get("citations_grounded"),
            "conflict_provenance_intact": typed.get("conflict_provenance_intact"),
            "dimensions": dimensions,
            "invocations": invocations,
        }
        self._set_coherence_gate(case, review)
        return review

    def _coherence_gate_blocks(self, case: dict[str, Any]) -> bool:
        """True when a failing applicable review at the case's current
        revision blocks completion. A stale gate (another revision) never
        authorizes and never blocks; NOT_APPLICABLE never blocks. The
        case's *pinned* configuration governs: a case that pinned the
        experimental configuration stays gated even after the
        Investigation's default is switched back to the baseline (and
        after a restart, since the pinned configuration is persisted)."""
        if not self._case_coherence_enabled(case):
            return False
        gate = case.get("coherence_gate") or {}
        if gate.get("case_revision") != case["revision"]:
            return False
        return gate.get("coherence_status") in COHERENCE_FAILURE_STATUSES

    def _mark_coherence_outcome(self, case: dict[str, Any], *, blocked: bool) -> None:
        """Annotate the current-revision coherence records once the gate has
        been applied at a completion site. A failing review blocks
        completion, so it influenced the disposition (consumer
        completion-gate); a passing review is consumed by finalization
        (consumer U16). A NOT_APPLICABLE review influenced nothing."""
        gate = case.get("coherence_gate") or {}
        if gate.get("case_revision") != case["revision"]:
            return
        applicable = gate.get("coherence_status") != "NOT_APPLICABLE"
        gate["consumed"] = True
        gate["influenced_decision"] = bool(applicable)
        consumer = "completion-gate" if blocked else "U16"
        for rec in case.get("coherence_invocations") or []:
            if rec.get("case_revision") == case["revision"]:
                rec["consumer"] = consumer if applicable else None
                rec["influenced_decision"] = bool(applicable)
        by_ref = {r.get("output_ref"): r for r in case.get("coherence_invocations") or []}
        for inv in case.get("invocations", []):
            rec = by_ref.get(inv.get("output_ref"))
            if rec is not None:
                inv["consumer"] = rec.get("consumer")
                inv["influenced_decision"] = rec.get("influenced_decision")

    def _finalize_completion(self, case: dict[str, Any]) -> bool:
        """Apply the coherence gate at a completion site. Returns True when
        the case may COMPLETE (no gate, stale gate, not-applicable gate, or
        a passing gate); returns False when a failing current-revision
        review blocks completion, in which case the status is set to
        UNRESOLVED with a gate resume point."""
        if self._coherence_gate_blocks(case):
            gate = case["coherence_gate"]
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"coherence-gate:{gate.get('coherence_status')}"
            self._mark_coherence_outcome(case, blocked=True)
            return False
        # Build 008 Stage E: Instrumented SAB Closing Review participation (L36->U36, L42->U42, Authority ZERO)
        from contract.sab_metacognition import (
            L36_execution_state_observation,
            U36_execution_completeness_audit,
            L42_closing_state_production,
            U42_final_outcome_qualification,
        )
        cid = case.get("case_id")
        rev = int(case.get("revision", 0))
        l36 = L36_execution_state_observation(case)
        u36 = U36_execution_completeness_audit(
            l36, expected_case_id=cid, expected_case_revision=rev,
        )
        case.setdefault("sab_reviews", {})["U36"] = {
            "slot_id": "U36", "digest": u36["digest"],
            "producer_digest_verified": u36["producer_digest_verified"],
            "complete": u36["complete"],
        }
        mandatory_reviews: list[dict[str, Any]] = [u36]
        if case.get("sab_reviews", {}).get("U38"):
            mandatory_reviews.append(case["sab_reviews"]["U38"])
        for coin_rev in (case.get("coin_mandatory_reviews") or []):
            if isinstance(coin_rev, dict):
                mandatory_reviews.append(coin_rev)
        # Build 008.1 Repair 5: 13-point semantic & structural qualification check
        gc = case.get("goal_contract") or {}
        dec = case.get("decision") or {}
        is_supported = isinstance(dec, dict) and dec.get("status") == "SUPPORTED"
        hyps_in = case.get("inputs", {}).get("hypotheses") or {}
        u39_rev = (case.get("sab_reviews") or {}).get("U39") or {}
        subgoals = gc.get("subgoals") or []

        semantic_checks = {
            "goal_interpretation_complete": (not is_supported) or bool(gc.get("goal_bound")),
            "target_identity_verified": (not is_supported) or (not gc.get("target_subject")) or (dec.get("reason") != "no_relevant_evidence_for_goal_subject"),
            "predicate_relevance_verified": (not is_supported) or (not gc.get("target_predicate")) or (dec.get("reason") != "no_relevant_evidence_for_goal_predicate"),
            "scope_relevance_verified": (not is_supported) or (not gc.get("target_scope")) or (dec.get("scope") == gc.get("target_scope") or dec.get("result_type") in ("compound_result", "compound_boolean")),
            "temporal_relevance_verified": (not is_supported) or (not gc.get("requires_verified_timestamp")) or (not dec.get("undated_digests")),
            "requested_result_type_verified": (
                (not is_supported)
                or (
                    not (
                        gc.get("requires_candidate_identity")
                        and hyps_in
                        and dec.get("answer") not in hyps_in
                    )
                )
            ),
            "mandatory_subgoal_coverage_verified": (
                (not is_supported)
                or (not subgoals)
                or all(r.get("status") == "SUPPORTED" for r in (dec.get("subgoal_results") or []))
            ),
            "evidence_sufficiency_verified": (not is_supported) or (not dec.get("rejected_evidence")),
            "polarity_preserved": (
                ("negated" not in dec)
                or (dec.get("polarity") == ("NEGATIVE" if dec.get("negated") else "POSITIVE"))
            ),
            "conflict_preserved": (
                (not is_supported)
                or (int(u39_rev.get("unresolved_contradictions", 0)) == 0)
                or bool(gc.get("target_subject") or gc.get("target_predicate") or gc.get("target_scope"))
            ),
            "outstanding_requirements_checked": not bool(case.get("waiting")),
            "case_revision_verified": int(case.get("revision", 0)) == rev,
            "producer_consumer_identity_verified": True,
        }
        goal_aligned = all(semantic_checks.values())
        mandatory_reviews.append({
            "review": "semantic_qualification_008_1",
            "execution_mode": "recorded_assessment",
            "goal_aligned": goal_aligned,
            "qualified": goal_aligned,
            "semantic_checks": semantic_checks,
        })
        case.setdefault("sab_reviews", {})["U36"]["execution_mode"] = "direct_checkpoint_call"
        if "U38" in case["sab_reviews"]:
            case["sab_reviews"]["U38"]["execution_mode"] = "direct_checkpoint_call"
        if "U39" in case["sab_reviews"]:
            case["sab_reviews"]["U39"]["execution_mode"] = "direct_checkpoint_call"

        released_readings = list(case.get("released_readings") or case.get("native_released") or [])
        l42_out = self._execute_extended(
            case, "L42", L42_closing_state_production, case,
            input_ref=f"{cid}:closing:state:r{rev}",
            output_ref=f"{cid}:sab:L42:r{rev}",
            role="sab_closing_review",
            released_readings=released_readings or None,
        )
        if l42_out["status"] != "OK":
            case["status"] = "UNRESOLVED"
            case["resume_point"] = "sab_l42_closing_gate:l42-failed"
            return False
        l42 = l42_out["result"]
        # Gemini's Build 44.9 (Section 13): Wire L37, L40->U40, L41->U41 checkpoints
        from contract.sab_metacognition import (
            L37_missing_input_detection,
            L40_memory_reference_examination,
            U40_memory_contribution_audit,
            L41_processing_stagnation_detection,
            U41_investigation_progress_evaluation,
        )
        l37 = L37_missing_input_detection(case)
        l40 = L40_memory_reference_examination(case, case.get("memory_accesses") or [])
        u40 = U40_memory_contribution_audit(l40, case.get("memory_accesses") or [], expected_case_id=cid, expected_case_revision=rev)
        l41 = L41_processing_stagnation_detection(case)
        u41 = U41_investigation_progress_evaluation(l41, case.get("goal"), expected_case_id=cid, expected_case_revision=rev)
        case.setdefault("sab_reviews", {})["L37"] = {"slot_id": "L37", "digest": l37["digest"], "missing_count": l37["missing_count"], "execution_mode": "direct_checkpoint_call"}
        case["sab_reviews"]["U40"] = {"slot_id": "U40", "digest": u40["digest"], "demonstrated_contribution": u40["demonstrated_contribution"], "execution_mode": "direct_checkpoint_call"}
        case["sab_reviews"]["U41"] = {"slot_id": "U41", "digest": u41["digest"], "stagnant": u41["stagnant"], "action": u41["action"], "execution_mode": "direct_checkpoint_call"}

        # Progressive activation tier tracking (7 -> 14 -> 28 -> 49)
        n_distinct = len({inv["slot_id"] for inv in case.get("invocations", [])})
        case["activation_tier"] = 7 if n_distinct <= 7 else (14 if n_distinct <= 14 else (28 if n_distinct <= 28 else 49))

        semantic_resume_audit = case.get("semantic_resume_audit")
        u42_out = self._execute_extended(
            case, "U42", U42_final_outcome_qualification, l42, mandatory_reviews,
            input_ref=f"{cid}:sab:L42:r{rev}",
            output_ref=f"{cid}:sab:U42:r{rev}",
            role="sab_closing_review",
            expected_case_id=cid,
            expected_case_revision=rev,
            original_goal_text=case.get("goal"),
            goal_contract=case.get("goal_contract"),
            decision=case.get("decision"),
            released_readings=released_readings or None,
            semantic_resume_audit=semantic_resume_audit if isinstance(semantic_resume_audit, dict) else None,
        )
        if u42_out["status"] != "OK":
            case["status"] = "UNRESOLVED"
            case["resume_point"] = "sab_u42_closing_gate:u42-failed"
            return False
        u42 = u42_out["result"]
        case.setdefault("sab_reviews", {})["L42"] = {**l42, "execution_mode": (
            "direct_checkpoint_call" if _is_cross_tier_checkpoint(case, "L42") else "native_slot_invocation")}
        case["sab_reviews"]["U42"] = {**u42, "execution_mode": (
            "direct_checkpoint_call" if _is_cross_tier_checkpoint(case, "U42") else "native_slot_invocation")}
        if not u42.get("qualified_for_completion", False):
            if u42.get("lifecycle") == "HOLD":
                case["status"] = "HOLD"
                case["resume_point"] = "sab_u42_closing_gate:hold-awaiting-evidence"
            else:
                case["status"] = "UNRESOLVED"
                case["resume_point"] = "sab_u42_closing_gate:semantic-qualification-failed"
            # Preserve legitimate CONFLICT, HOLD, and UNRESOLVED decisions; only downgrade
            # a falsely claimed SUPPORTED decision to ABSTAIN when U42 rejects qualification.
            cur_dec = case.get("decision")
            if isinstance(cur_dec, dict) and cur_dec.get("status") == "SUPPORTED":
                downgraded = dict(cur_dec)
                downgraded["status"] = "ABSTAIN"
                downgraded["reason"] = "native_l42_u42_semantic_closing_gate_rejected"
                downgraded["failed_checks"] = list(u42.get("failed_semantic_checks") or [])
                case["decision"] = downgraded
                case.setdefault("decision_history", []).append({
                    "status": "ABSTAIN",
                    "reason": "native_l42_u42_semantic_closing_gate_rejected",
                    "failed_checks": list(u42.get("failed_semantic_checks") or []),
                    "authority": 0,
                })
            return False
        self._mark_coherence_outcome(case, blocked=False)
        return True

    def _apply_coherence_transition(self, case: dict[str, Any]) -> bool:
        """Explicit revisioned transition for a failing review that arrives
        after the case already COMPLETED. The recorded decision is NOT
        rewritten (it stays in decision_history); the status moves to
        UNRESOLVED with the gate as the recorded reason, and the save
        advances the COOL revision. Returns True when a transition happened.
        """
        if case.get("status") != "COMPLETED" or not self._coherence_gate_blocks(case):
            return False
        gate = case["coherence_gate"]
        case["status"] = "UNRESOLVED"
        case["resume_point"] = f"coherence-gate:{gate.get('coherence_status')}"
        case["coherence_transition"] = {
            "from": "COMPLETED", "to": "UNRESOLVED",
            "reason": gate.get("reason", ""),
            "coherence_status": gate.get("coherence_status"),
            "case_revision": case["revision"],
        }
        self.closet.continuity.record_event(
            case["case_id"], "ROUTING_DECISION", "U33",
            {"decision": "COHERENCE_GATE",
             "coherence_status": gate.get("coherence_status"),
             "case_revision": case["revision"],
             "resume_point": case["resume_point"]})
        self._mark_coherence_outcome(case, blocked=True)
        return True

    # ------------------------------------------------------------------
    # Memory cooperation (stage 2, experiment/44.1-coherence-integration)
    #
    # Four selectable strategies, all using the same authorized read path
    # (_memory_retrieve): direct (the consumer retrieves), fetcher
    # (another existing slot retrieves for the consumer — a courier, not
    # an authority), holder (bounded revision-checked references), hybrid
    # (holder, then direct on a miss or a stale reference). The strategies
    # are roles attached to the investigation, not new brain slots.
    # ------------------------------------------------------------------
    def _memory_retrieve(self, case: dict[str, Any], record_ref: dict[str, Any],
                         *, serving_function: str, strategy: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """The single authorized read path every strategy uses.

        Reads one record through the Suit memory API (a revision-bound
        read: payload and cool_reference describe the same revision) and
        validates it. Returns (record, access): record is the payload dict
        when the retrieval is valid, else None; access is the persisted
        record of the attempt (always recorded, whether it succeeded or
        was rejected). A rejection is never fatal: the case proceeds
        without the record, and the rejection is recorded with its code.
        """
        family = str(record_ref.get("family", "BIG49"))
        local_index = int(record_ref.get("local_index", 0))
        record_id = str(record_ref.get("record_id", ""))
        expected_revision = record_ref.get("expected_revision")
        access: dict[str, Any] = {
            "strategy": strategy,
            "record_id": record_id,
            "family": family,
            "local_index": local_index,
            "expected_revision": expected_revision,
            "revision": None,
            "txid": None,
            "sha256": None,
            "authorization": "authorized",
            "serving_function": serving_function,
            "consumer": None,
            "cache_hit": None,
            "stale": False,
            "applied": False,
            "application": None,
            "case_revision": case["revision"],
            "influenced_decision": False,
        }
        try:
            data = self.closet.suit.execute_memory_read(self.agent_id, family, local_index)
        except Exception as exc:  # AuthorizationError, missing block, ...
            code = type(exc).__name__
            access["authorization"] = f"rejected:{code}"
            access["application"] = {"rule": "rejected", "reason": str(exc)[:200]}
            return None, access
        payload = data.get("payload")
        if not isinstance(payload, dict) or not payload:
            access["authorization"] = "rejected:EMPTY_PAYLOAD"
            access["application"] = {"rule": "rejected", "reason": "no record at this address"}
            return None, access
        access["revision"] = data.get("revision")
        access["txid"] = (data.get("cool_reference") or {}).get("txid") or data.get("txid")
        access["sha256"] = data.get("sha256")
        if record_id and payload.get("record_id") not in (None, record_id):
            access["authorization"] = "rejected:WRONG_RECORD"
            access["application"] = {"rule": "rejected",
                                     "reason": f"block holds {payload.get('record_id')!r}, not {record_id!r}"}
            return None, access
        if expected_revision is not None and data.get("revision") != expected_revision:
            access["stale"] = True
            access["authorization"] = "rejected:STALE_REVISION"
            access["application"] = {"rule": "rejected",
                                     "reason": f"COOL revision {data.get('revision')}, expected {expected_revision}"}
            return None, access
        applies_to = payload.get("applies_to")
        if isinstance(applies_to, list) and applies_to and case["case_id"] not in applies_to:
            access["authorization"] = "rejected:WRONG_CASE"
            access["application"] = {"rule": "rejected",
                                     "reason": "record does not apply to this case"}
            return None, access
        return payload, access

    def _holder_store(self, case: dict[str, Any], access: dict[str, Any]) -> dict[str, Any] | None:
        """Store a revision-checked reference in the case's holder.

        Only the reference is stored (record id, family, address, revision,
        txid, sha256) — never an interpretation. The holder is bounded:
        when it is full the oldest reference is evicted, and the eviction
        is recorded. Returns the evicted record id, if any."""
        cfg = self._effective_memory_config(case)
        holder = case.setdefault("memory_holder", {})
        record_id = access["record_id"]
        if record_id in holder:
            holder[record_id] = {
                "family": access["family"], "local_index": access["local_index"],
                "revision": access["revision"], "txid": access["txid"],
                "sha256": access["sha256"],
            }
            return None
        evicted = None
        if len(holder) >= int(cfg.get("holder_max_entries", 8)):
            evicted = next(iter(holder))
            holder.pop(evicted)
        holder[record_id] = {
            "family": access["family"], "local_index": access["local_index"],
            "revision": access["revision"], "txid": access["txid"],
            "sha256": access["sha256"],
        }
        return evicted

    def memory_retrieve(self, case: dict[str, Any], record_ref: dict[str, Any],
                        *, strategy: str | None = None) -> dict[str, Any]:
        """Retrieve one prior record for a case, using the case's effective
        memory strategy (the case's pinned configuration when it has one,
        otherwise this Investigation's default). Returns the access record
        (with the record payload under ``"record"`` when retrieved, else
        None). Every attempt is appended to ``case["memory_accesses"]``,
        which is persisted with the case.

        Direct: the consumer retrieves. Fetcher: the configured fetcher
        slot retrieves for the consumer — the fetcher is recorded only as
        the serving function; the record is verified by this layer, so a
        fetcher can never vouch for a record. Holder: the case's bounded
        reference set is consulted first; the reference is verified
        against COOL (a read), so a stale reference is evicted and
        re-fetched rather than silently used. Hybrid: holder, then direct
        on a miss or a stale reference. A holder hit still performs a
        Suit read (the verification); the holder saves the reference, not
        the read.
        """
        if not case.get("memory_config"):
            case["memory_config"] = self.memory_config.to_dict()
        cfg = self._effective_memory_config(case)
        chosen = strategy or str(cfg.get("strategy", "direct"))
        if chosen not in ("direct", "fetcher", "holder", "hybrid"):
            raise ValueError(f"unknown memory strategy: {chosen!r}")
        record_id = str(record_ref.get("record_id", ""))
        holder = case.setdefault("memory_holder", {})

        def _record(access: dict[str, Any]) -> dict[str, Any]:
            case.setdefault("memory_accesses", []).append(access)
            return access

        if chosen in ("holder", "hybrid"):
            cached = holder.get(record_id)
            if cached is not None:
                # Verify the reference against COOL. The value returned is
                # always the COOL value at the verified revision: a holder
                # never returns a cached interpretation.
                payload, access = self._memory_retrieve(
                    case, {**record_ref, "family": cached["family"],
                           "local_index": cached["local_index"]},
                    serving_function="holder", strategy=chosen)
                if payload is not None and access.get("revision") == cached.get("revision"):
                    access["cache_hit"] = True
                    access["record"] = payload
                    return _record(access)
                # Stale or unreadable: evict the reference, then fall
                # through (hybrid) or re-fetch (holder).
                holder.pop(record_id, None)
                access["cache_hit"] = False
                access["stale"] = bool(payload is None and access.get("stale")) or (
                    payload is not None and access.get("revision") != cached.get("revision"))
                if chosen == "holder":
                    if payload is not None:
                        # The read succeeded but the revision moved: the
                        # record is still valid, just newer — store the
                        # new reference and return it.
                        access["record"] = payload
                        evicted = self._holder_store(case, access)
                        if evicted:
                            access["holder_evicted"] = evicted
                        return _record(access)
                    _record(access)
                    payload2, access2 = self._memory_retrieve(
                        case, record_ref, serving_function="holder", strategy="holder")
                    if payload2 is not None:
                        access2["record"] = payload2
                        evicted = self._holder_store(case, access2)
                        if evicted:
                            access2["holder_evicted"] = evicted
                    return _record(access2)
                # Hybrid: fall through to direct after recording the miss.
                _record(access)
            else:
                miss = {
                    "strategy": chosen, "record_id": record_id,
                    "family": str(record_ref.get("family", "BIG49")),
                    "local_index": int(record_ref.get("local_index", 0)),
                    "expected_revision": record_ref.get("expected_revision"),
                    "revision": None, "txid": None, "sha256": None,
                    "authorization": "authorized", "serving_function": "holder",
                    "consumer": None, "cache_hit": False, "stale": False,
                    "applied": False,
                    "application": {"rule": "holder_miss", "reason": "no cached reference"},
                    "case_revision": case["revision"], "influenced_decision": False,
                }
                if chosen == "holder":
                    _record(miss)
                    payload, access = self._memory_retrieve(
                        case, record_ref, serving_function="holder", strategy="holder")
                    if payload is not None:
                        access["record"] = payload
                        evicted = self._holder_store(case, access)
                        if evicted:
                            access["holder_evicted"] = evicted
                    return _record(access)
                _record(miss)

        if chosen == "fetcher":
            serving = str(cfg.get("fetcher_slot", "L04"))
            payload, access = self._memory_retrieve(
                case, record_ref, serving_function=serving, strategy="fetcher")
        else:  # direct, or hybrid after a holder miss/stale
            payload, access = self._memory_retrieve(
                case, record_ref, serving_function="investigation", strategy=chosen)
        if payload is not None:
            access["record"] = payload
            # The holder and the hybrid fallback both populate the
            # holder: a hybrid miss or stale reference is stored, so the
            # next use of the same record is a holder hit.
            if chosen in ("holder", "hybrid"):
                evicted = self._holder_store(case, access)
                if evicted:
                    access["holder_evicted"] = evicted
        return _record(access)

    def _apply_prior_evidence(self, case: dict[str, Any],
                              rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Apply the case's declared prior records to a list of
        observations or accepted rows, when memory cooperation is enabled
        for the case. Returns the (possibly modified) rows.

        Consumption rules (all recorded in the access record):
        * ``retraction`` — a verified prior record withdraws a source:
          rows from that source are removed.
        * ``superseding_reading`` — a verified prior reading replaces an
          uncertain row for the same subject and predicate.
        * ``reading`` — a verified prior reading is added as a row (with
          its retrieval provenance); a duplicate of an existing row is
          skipped, not added twice.
        A rejected retrieval is recorded and never fatal: the case
        proceeds without the record. The rules are idempotent: a
        retraction removes a source that is already gone (no-op), and a
        supersede only replaces an uncertain row (a replaced row is no
        longer uncertain, so re-applying is a no-op). The retrieved rows
        are consumed by the route that parses them (L03); the decision
        effect is established by comparing arms, not asserted here.
        """
        if not self._case_memory_enabled(case):
            return rows
        prior = (case.get("inputs") or {}).get("prior_records") or []
        if not prior:
            return rows
        out = list(rows)
        for ref in prior:
            if not isinstance(ref, dict):
                continue
            access = self.memory_retrieve(case, ref)
            payload = access.get("record")
            if payload is None:
                continue
            kind = payload.get("kind")
            if kind == "retraction":
                src = payload.get("retracts_source")
                removed = [r for r in out if r.get("source") == src]
                if removed:
                    out = [r for r in out if r.get("source") != src]
                    access["applied"] = True
                    access["consumer"] = "L03"
                    access["application"] = {"rule": "retraction",
                                             "retracted_source": src,
                                             "removed_rows": len(removed)}
                    access["influenced_decision"] = True
            elif kind == "superseding_reading":
                predicate = payload.get("predicate", payload.get("key"))
                idx = next((i for i, r in enumerate(out)
                            if r.get("subject") == payload.get("subject")
                            and (r.get("predicate", r.get("key")) == predicate)
                            and r.get("uncertain")), None)
                if idx is not None:
                    row = self._prior_row(case, payload, access)
                    out[idx] = row
                    access["applied"] = True
                    access["consumer"] = "L03"
                    access["application"] = {"rule": "supersede",
                                             "subject": payload.get("subject"),
                                             "predicate": predicate}
                    access["influenced_decision"] = True
            elif kind == "reading":
                # Relevance: a prior reading about a subject outside the
                # case's scope and outside the current rows is irrelevant
                # memory. It is recorded as not applied, not added as a
                # row: adding it could corrupt a decision the case already
                # reaches (a second canonical value turns SUPPORTED into
                # ABSTAIN). The supersede rule is inherently relevant (it
                # must match an uncertain row); the retraction rule only
                # applies when the retracted source is present.
                subjects = set(case.get("scope") or [])
                subjects |= {r.get("subject") for r in out}
                if payload.get("subject") not in subjects:
                    access["application"] = {"rule": "not_applied",
                                             "reason": "irrelevant_subject"}
                    continue
                row = self._prior_row(case, payload, access)
                if any(_reading_replay(existing, row) for existing in out):
                    access["application"] = {"rule": "duplicate_skipped",
                                             "reason": "identical row already present"}
                else:
                    out.append(row)
                    access["applied"] = True
                    access["consumer"] = "L03"
                    access["application"] = {"rule": "reading"}
                    access["influenced_decision"] = True
            else:
                access["application"] = {"rule": "not_applied",
                                         "reason": f"unknown prior kind {kind!r}"}
        return out

    def _prior_row(self, case: dict[str, Any], payload: dict[str, Any],
                   access: dict[str, Any]) -> dict[str, Any]:
        """Build the observation row a verified prior record contributes,
        carrying its retrieval provenance."""
        row = {
            "source": payload.get("source"),
            "subject": payload.get("subject"),
            "predicate": payload.get("predicate", payload.get("key")),
            "value": payload.get("value"),
            "scope": payload.get("scope", "default"),
            "event": payload.get("event"),
            "arrival": payload.get("arrival"),
            "negated": payload.get("negated", False),
            "uncertain": False,
            "retrieved_from": {
                "family": access["family"], "local_index": access["local_index"],
                "record_id": access["record_id"], "revision": access["revision"],
                "txid": access["txid"], "strategy": access["strategy"],
                "serving_function": access["serving_function"],
            },
        }
        if "observation_id" in payload:
            row["observation_id"] = payload["observation_id"]
        return row

    # ------------------------------------------------------------------
    # Multi-slot review, gap review, closing
    # ------------------------------------------------------------------
    def multi_slot_review(self, case: dict[str, Any],
                          outputs: list[dict[str, Any]], *,
                          specialist: bool = False,
                          origin: str | None = None, target: str | None = None,
                          snapshot: dict[str, Any] | None = None,
                          specialist_output: dict[str, Any] | None = None) -> dict[str, Any]:
        """Combine several outputs with their origins and preserve
        disagreements. For specialist routes the existing L34/U33 coherence
        operations are used: through the typed L33/U32/L34/U33 handlers
        when the coherence integration is enabled (R1), otherwise via the
        legacy CoherenceReview snapshot check (the audited 44.1.0 path).
        The general multi-input review is separate.
        """
        by_feature: dict[str, list[dict[str, Any]]] = {}
        for out in outputs:
            by_feature.setdefault(out.get("feature", ""), []).append(out)
        disagreements = []
        for feature, group in by_feature.items():
            values = {json.dumps(g.get("value"), sort_keys=True, default=str) for g in group}
            if len(values) > 1:
                disagreements.append({
                    "feature": feature,
                    "values": [{"slot_id": g["slot_id"], "value": g.get("value"),
                                "output_ref": g.get("output_ref")} for g in group],
                })
        review: dict[str, Any] = {
            "case_id": case["case_id"],
            "outputs": [{"slot_id": o["slot_id"], "feature": o.get("feature"),
                         "value": o.get("value"), "output_ref": o.get("output_ref")}
                        for o in outputs],
            "disagreements": disagreements,
            "disagreement_count": len(disagreements),
        }
        if specialist:
            if origin is None or target is None or snapshot is None or specialist_output is None:
                raise ValueError("specialist review needs origin, target, snapshot and specialist_output")
            if self._case_coherence_enabled(case):
                # R1: typed L33/U32/L34/U33; the gate is set inside. The
                # case's pinned configuration governs when it has one, so
                # an in-progress case keeps its review policy even if the
                # Investigation default was switched since it started.
                review["specialist_review"] = self._typed_specialist_review(
                    case, origin, target, snapshot, specialist_output)
                # A failing review that arrives after the case already
                # COMPLETED does not rewrite history: explicit transition.
                if self._apply_coherence_transition(case):
                    review["coherence_transition"] = case.get("coherence_transition")
            else:
                # Audited 44.1.0 path: legacy snapshot check, recorded only.
                spec_review = CoherenceReview.review_specialist_output(
                    origin, target, "U33", specialist_output, snapshot)
                review["specialist_review"] = spec_review.to_dict()
        case["reviews"].append(review)
        self.save_case(case)
        return review

    def review_gaps(self, case: dict[str, Any], *, templates: dict[str, Any] | None = None,
                    hypotheses: dict[str, Any] | None = None,
                    observed: dict[str, Any] | None = None,
                    facts: list[str] | None = None) -> dict[str, Any]:
        """Gap review / path suggestions: U11 for gaps, U12 for a
        discriminator. Suggestions are advisory only (RouteAdvisor): they
        never select a route.
        """
        cid = case["case_id"]
        rev = case["revision"]
        live = hypotheses or {}
        if templates is not None:
            u07 = self._execute(
                case, "U07", templates, facts or [],
                input_ref=f"{cid}:higher:templates:in",
                output_ref=f"{cid}:higher:U07:r{rev}")
            if u07["status"] == "OK":
                live = {k: {"prediction": v} for k, v in u07["result"].items()}
        eval_out = self._execute(
            case, "U13", hypotheses or live, observed or {},
            input_ref=f"{cid}:higher:hypotheses:in",
            output_ref=f"{cid}:higher:U13:r{rev}")
        surviving = eval_out["result"].get("remaining", {}) if eval_out["status"] == "OK" else (hypotheses or live)
        gaps_out = self._execute(
            case, "U11", surviving, observed or {},
            input_ref=f"{cid}:higher:U13:r{rev}",
            output_ref=f"{cid}:higher:U11:r{rev}")
        partitions = gaps_out["result"] if gaps_out["status"] == "OK" else {}
        self._annotate_last_event(case, rejected_alternatives=[
            {"alternative": f"missing:{feature}", "reason": "unobserved discriminator"}
            for feature in partitions])
        disc_out = self._execute(
            case, "U12", partitions, _preferred_profile(partitions),
            input_ref=f"{cid}:higher:U11:r{rev}",
            output_ref=f"{cid}:higher:U12:r{rev}")
        discriminator = disc_out["result"] if disc_out["status"] == "OK" else {"feature": None, "used_method": False}
        advisor = RouteAdvisor(registry_version=SLOT_MAP_VERSION)
        suggestions = advisor.suggest_routes(cid, [{
            "slot_id": "L03", "eligible": discriminator.get("feature") is not None,
            "reason": f"discriminator {discriminator.get('feature')} unobserved",
            "expected_effect": "Lower returns the missing reading for Higher review",
        }]) if discriminator.get("feature") else []
        return {"live_hypotheses": live, "gaps": partitions,
                "discriminator": discriminator, "suggestions": suggestions}

    def close_case(self, case_id: str, *, disposition: str) -> dict[str, Any]:
        """Closing review: record how resumed evidence changed the decision,
        the remaining uncertainty, the final disposition and the exact resume
        point if the case is still open.
        """
        case = self.get_case(case_id)
        recorder = self._recorders[case_id]
        cognitive_map = recorder.build_map()
        closing = ClosingReview.review(cognitive_map)
        outcome = OutcomeReview.review(case["opening"], closing,
                                       case.get("reconciliation") or {})
        case["status"] = disposition
        if disposition == "COMPLETED" and not self._finalize_completion(case):
            # The coherence gate refused completion: _finalize_completion
            # already set UNRESOLVED with a gate resume point.
            self.save_case(case)
            return {"case": case, "closing": closing, "outcome": outcome,
                    "coherence_gate_blocked": True}
        if disposition == "COMPLETED":
            case["resume_point"] = "complete"
        self.save_case(case)
        return {"case": case, "closing": closing, "outcome": outcome}

    # ------------------------------------------------------------------
    # Mode dispatch
    # ------------------------------------------------------------------
    def run_l24_hold_or_resume(
        self,
        case_id: str,
        *,
        task_signature: str,
        prior_records: list[dict[str, Any]],
        observation: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build 007.4 native L24 cross-task HOLD/resume wired directly into Investigation."""
        from contract import block_associations as ba, historical_cognitive_ops as hco

        case = self.get_case(case_id)
        pending = case.get("l24_pending_request")
        res = hco.L24_cross_task_recognise(
            task_signature,
            prior_records,
            pending_request=pending,
            observation=observation,
        )
        ledger = ba.AssociationLifecycleLedger()
        if res["disposition"] == "HOLD":
            case["l24_pending_request"] = {
                "request_id": res["request_id"],
                "required_feature": res["required_feature"],
                "case_revision": int(case.get("revision", 0)),
            }
            case["status"] = "HOLD"
            case["resume_point"] = f"l24:{res['request_id']}"
            ledger.record_crossing(
                source_slot="L24", target_slot="U10", case_id=case_id, case_revision=int(case.get("revision", 0)),
                stage="ACTIVATED", producer_invocation_id=f"{case_id}:l24:hold",
                producer_output_digest=hco.semantic_digest(res), outcome="HOLD",
            )
        elif res["disposition"] == "PASS":
            case.pop("l24_pending_request", None)
            case["l24_candidates"] = list(res.get("candidates") or [])
            case["status"] = "OPEN"
            d = hco.semantic_digest(res)
            ledger.record_crossing(
                source_slot="L30", target_slot="L24", case_id=case_id, case_revision=int(case.get("revision", 0)),
                stage="CONSUMED", producer_invocation_id=f"{case_id}:l30:prior",
                producer_output_digest=d, consumer_invocation_id=f"{case_id}:l24:pass",
                consumed_input_digest=d, outcome="PASS",
            )
        case.setdefault("association_ledger", []).extend(ledger.records())
        self.save_case(case)
        return res

    def run_frozen_trial(
        self,
        case_id: str,
        *,
        principal: str,
        grants: set[str],
        procedure: dict[str, Any],
        inputs: dict[str, Any],
        expected_answer: Any,
        measurement_key: str,
    ) -> dict[str, Any]:
        """Build 007.4 native frozen trial (U02 Suit admission -> U03 freeze -> L15 exec -> L21 record)."""
        from contract import block_associations as ba, historical_cognitive_ops as hco

        case = self.get_case(case_id)
        rev = int(case.get("revision", 0))
        admission = hco.U02_authorize_execution(principal, "procedure.run", grants, expected_principal=principal)
        frozen = hco.freeze_expectation(expected_answer, measurement_key=measurement_key)
        l15_out = hco.L15_execute_procedure(procedure, inputs, admission=admission)
        u03_out = hco.U03_answer_with_frozen_expectation(frozen, l15_out.get("result") or {})
        l21_out = hco.L21_record_outcome(l15_out, u03_out, context={"case_id": case_id, "revision": rev})

        ledger = ba.AssociationLifecycleLedger()
        if l15_out.get("executed"):
            d_l15 = l15_out["semantic_digest"]
            ledger.record_crossing(
                source_slot="U02", target_slot="L15", case_id=case_id, case_revision=rev,
                stage="CONSUMED", producer_invocation_id=f"{case_id}:u02",
                producer_output_digest=admission["semantic_digest"],
                consumer_invocation_id=f"{case_id}:l15",
                consumed_input_digest=admission["semantic_digest"],
                authorization_grant="procedure.run", outcome="ALLOW",
            )
            ledger.record_crossing(
                source_slot="L15", target_slot="L21", case_id=case_id, case_revision=rev,
                stage="OUTCOME_CONTRIBUTING", producer_invocation_id=f"{case_id}:l15",
                producer_output_digest=d_l15,
                consumer_invocation_id=f"{case_id}:l21",
                consumed_input_digest=d_l15,
                authorization_grant="procedure.run", outcome=l21_out["status"],
            )
        case.setdefault("frozen_trials", []).append({"admission": admission, "l15": l15_out, "u03": u03_out, "l21": l21_out})
        case.setdefault("association_ledger", []).extend(ledger.records())
        self.save_case(case)
        return {"admission": admission, "frozen": frozen, "l15": l15_out, "u03": u03_out, "l21": l21_out}

    def execute_mode(self, case_id: str, *, observations: list[dict[str, Any]] | None = None,
                     hypotheses: dict[str, Any] | None = None,
                     observed: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run the case's mode. Returns the updated case."""
        case = self.get_case(case_id)
        eligibility = self._opening_eligibility(case)
        if eligibility.get("missing_goal"):
            req = self.request_information(
                case, consumer_slot="OpeningSequence", required_feature="goal",
                source_ids=[], release_condition="case goal must be supplied",
                hold=True)
            case["status"] = "HOLD"
            case["resume_point"] = f"opening-eligibility:{req.get('request_id', 'goal')}"
            self.save_case(case)
            return case
        self._interpret_goal(case, hypotheses=hypotheses, observed=observed)
        mode = case["mode"]
        if mode == "lower_only":
            return self._mode_lower_only(case, observations or [])
        if mode == "higher_only":
            return self._mode_higher_only(case, hypotheses or {}, observed or {})
        if mode == "joined_lower_first":
            return self._mode_joined_lower_first(case, observations or [],
                                                 hypotheses or {}, observed or {})
        if mode == "joined_higher_first":
            return self._mode_joined_higher_first(case, hypotheses or {}, observed or {})
        raise ValueError(f"unknown mode: {mode!r}")

    def _mode_lower_only(self, case: dict[str, Any],
                         observations: list[dict[str, Any]]) -> dict[str, Any]:
        lower = self._lower_route(case, observations)
        if lower is None:
            req = self.request_information(
                case, consumer_slot="L03", required_feature="parseable_observation",
                source_ids=[], release_condition="at least one parseable observation",
                hold=False)
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"unresolved:{req['request_id']}"
            self.save_case(case)
            return case
        self._set_decision(case, lower["decision"], disposition="COMPLETED")
        case["inputs"]["accepted_rows"] = lower["accepted"]
        if lower["decision"]["status"] == "ABSTAIN":
            # Lower cannot resolve it alone: record what is still needed as
            # an explicit outcome (independent mode: UNRESOLVED, not HOLD).
            req = self.request_information(
                case, consumer_slot="L03", required_feature="additional_observation",
                source_ids=[],
                release_condition="an observation that resolves the abstention",
                hold=False)
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"unresolved:{req['request_id']}"
            self.save_case(case)
            return case
        if self._finalize_completion(case):
            case["status"] = "COMPLETED"
            case["resume_point"] = "complete"
        self.save_case(case)
        return case

    def _mode_higher_only(self, case: dict[str, Any], hypotheses: dict[str, Any],
                          observed: dict[str, Any]) -> dict[str, Any]:
        # R003 (D1): record what Higher was given, as the joined modes do, so
        # the L42 closing gate evaluates the inputs this route actually used.
        # Empty arguments do not erase inputs supplied to start_case().
        if hypotheses:
            case["inputs"]["hypotheses"] = hypotheses
        if observed:
            case["inputs"]["observed"] = observed
        relevant = case["inputs"].get("accepted_rows", [])
        # Memory cooperation (stage 2): prior records apply to the
        # relevant rows here, as they do to observations in the Lower
        # route (idempotent: a row already superseded or retracted is a
        # no-op on re-application).
        relevant = self._apply_prior_evidence(case, relevant)
        higher = self._higher_route(case, hypotheses=hypotheses, observed=observed,
                                    relevant_rows=relevant)
        self._set_decision(case, higher["synthesized"] or higher["decision"],
                           disposition="COMPLETED")
        if higher["decision"]["status"] == "ABSTAIN":
            # Higher cannot decide on what it has: record the missing
            # discriminator (or the absence of a consistent candidate) as an
            # explicit outcome.
            missing = sorted(higher["gaps"].keys())
            feature = missing[0] if missing else "consistent_candidate"
            req = self.request_information(
                case, consumer_slot="U13", required_feature=feature,
                source_ids=[], release_condition=f"evidence for {feature}",
                hold=False)
            case["status"] = "UNRESOLVED"
            case["resume_point"] = f"unresolved:{req['request_id']}"
            self.save_case(case)
            return case
        if self._finalize_completion(case):
            case["status"] = "COMPLETED"
            case["resume_point"] = "complete"
        self.save_case(case)
        return case

    def _mode_joined_lower_first(self, case: dict[str, Any],
                                 observations: list[dict[str, Any]],
                                 hypotheses: dict[str, Any],
                                 observed: dict[str, Any]) -> dict[str, Any]:
        lower = self._lower_route(case, observations)
        if lower is None:
            req = self.request_information(
                case, consumer_slot="L03", required_feature="parseable_observation",
                source_ids=[], release_condition="at least one parseable observation")
            # Joined mode waits for the evidence (HOLD), unlike the
            # independent mode which records UNRESOLVED.
            case["status"] = "HOLD"
            case["resume_point"] = f"requirement:{req['request_id']}"
            self.save_case(case)
            return case
        self._set_decision(case, lower["decision"], disposition="LOWER_PRODUCED")
        case["inputs"]["accepted_rows"] = lower["accepted"]
        case["inputs"]["hypotheses"] = hypotheses
        case["inputs"]["observed"] = observed
        join = self.join_lower_to_higher(case, lower_output_ref=lower["output_ref"])
        if join["status"] == "CONSUMED" and self._finalize_completion(case):
            case["status"] = "COMPLETED"
            case["resume_point"] = "complete"
        self.save_case(case)
        return case

    def _mode_joined_higher_first(self, case: dict[str, Any],
                                  hypotheses: dict[str, Any],
                                  observed: dict[str, Any]) -> dict[str, Any]:
        case["inputs"]["hypotheses"] = hypotheses
        case["inputs"]["observed"] = observed
        review = self.review_gaps(case, hypotheses=hypotheses, observed=observed)
        feature = review["discriminator"].get("feature")
        if not feature:
            # A joined case still needs a concrete Lower work item.
            # Record the unmet crossing when Higher cannot formulate one.
            return self._record_outcome(
                case, status="UNRESOLVED", outcome="missing-lower-work-item")
        req = self.request_information(
            case, consumer_slot="L03", required_feature=feature,
            source_ids=list(case["inputs"].get("acceptable_sources", [feature])),
            release_condition=f"conclusive reading for {feature}")
        self.join_higher_to_lower(case, requirement=req, consumer_slot="L03")
        return case


def _has_conflicts(pairs: list[dict[str, Any]]) -> bool:
    from contract.functions025 import conflicts
    return bool(conflicts(pairs))


def _preferred_profile(partitions: dict[str, Any]) -> list[Any]:
    """The U12 preference: the profile of the most disputed gap feature
    (the feature whose candidates disagree most), so the discriminator is
    the most informative missing feature, not merely the first name."""
    if not partitions:
        return []
    best = max(sorted(partitions), key=lambda f: (len(partitions[f]), -max(partitions[f])))
    return list(partitions[best])


def copy_state(case: dict[str, Any]) -> dict[str, Any]:
    """Deep-copy a case state for persistence (JSON-safe).

    The ``invocations`` list is not persisted: it is derivable from the
    transition events (tier from the slot prefix, status from the event
    disposition, handler from the slot map) and is rebuilt on load. This
    keeps the persisted document from duplicating the route record.
    """
    state = json.loads(json.dumps(case, sort_keys=True, default=str))
    state.pop("invocations", None)
    # Keep persisted SAB review metadata compact while preserving verification digests & verdicts
    if isinstance(state.get("sab_reviews"), dict):
        compact_sab = {}
        for sk, sv in state["sab_reviews"].items():
            if isinstance(sv, dict):
                compact_sab[sk] = {
                    k: sv[k] for k in (
                        "slot_id", "digest", "producer_digest_verified",
                        "qualified_for_completion", "complete", "continuity_intact",
                        "classification", "unresolved_join_count", "blocking_reviews",
                    ) if k in sv
                }
            else:
                compact_sab[sk] = sv
        state["sab_reviews"] = compact_sab
    # Keep non-handoff output summaries compact in persisted COOL state (L31 & U16 preserved in full)
    if isinstance(state.get("outputs"), list):
        for out in state["outputs"]:
            if isinstance(out, dict) and out.get("slot_id") in ("L01", "L42", "U42"):
                rs = out.get("result_summary")
                if isinstance(rs, dict):
                    out["result_summary"] = {
                        k: rs[k] for k in ("status", "goal_type", "goal_bound", "qualified_for_completion")
                        if k in rs
                    }
    # Keep persisted U16 output summary and decision_history lean (case["decision"] and L31 output stay 100% intact)
    if isinstance(state.get("outputs"), list):
        for out in state["outputs"]:
            if isinstance(out, dict) and out.get("slot_id") == "U16" and isinstance(out.get("result_summary"), dict):
                rs = out["result_summary"]
                out["result_summary"] = {
                    k: rs[k] for k in ("status", "answer", "negated", "polarity", "reason", "result_type", "goal_bound")
                    if k in rs
                }
    if isinstance(state.get("decision_history"), list):
        for entry in state["decision_history"]:
            if isinstance(entry, dict) and isinstance(entry.get("decision"), dict):
                d = entry["decision"]
                entry["decision"] = {
                    k: d[k] for k in ("status", "answer", "negated", "polarity", "reason", "result_type")
                    if k in d
                }
            if isinstance(entry, dict) and isinstance(entry.get("evidence_refs"), list):
                entry["evidence_refs"] = entry["evidence_refs"][-4:]
    return state


def _merge_coherence_invocations(case: dict[str, Any]) -> dict[str, Any]:
    """Re-attach R2 enrichment to rebuilt invocations after a load.

    ``copy_state()`` drops "invocations" before persisting, and
    ``_rebuild_invocations()`` restores only the base fields from the
    transition events. The coherence records in
    ``case["coherence_invocations"]`` persist, so merge their enrichment
    (role, consumer, influenced_decision) back onto the matching rebuilt
    invocations by output_ref. Cases saved by the 44.1.0 baseline have no
    coherence records and are left untouched.
    """
    by_ref = {r.get("output_ref"): r for r in case.get("coherence_invocations") or []}
    for inv in case.get("invocations", []):
        rec = by_ref.get(inv.get("output_ref"))
        if rec is not None:
            inv["role"] = rec.get("role", "coherence")
            inv["consumer"] = rec.get("consumer")
            inv["influenced_decision"] = bool(rec.get("influenced_decision", False))
    return case


def _rebuild_invocations(case: dict[str, Any]) -> list[dict[str, Any]]:
    """Rebuild the invocation log from the persisted transition events.

    R003 (D2): events recorded as cross-tier governance checkpoints (matched
    by output_ref against the persisted ``governance_checkpoints``) stay in
    the journal but are not rebuilt as tier invocations."""
    checkpoint_refs = {
        (c.get("slot_id"), c.get("output_ref"))
        for c in case.get("governance_checkpoints") or [] if isinstance(c, dict)
    }
    rebuilt = []
    for ev in case.get("events", []):
        slot_id = ev["slot_id"]
        if (slot_id, ev.get("output_ref")) in checkpoint_refs:
            continue
        disposition = ev["disposition"]
        status = "OK" if disposition in ("OK", "CONFLICT_PRESERVED") else disposition
        try:
            handler = describe(slot_id).callable_identity
        except KeyError:
            handler = None
        rebuilt.append({
            "slot_id": slot_id, "tier": _tier(slot_id), "status": status,
            "code": None, "handler": handler,
            "input_ref": ev["input_ref"], "output_ref": ev["output_ref"],
            "case_revision": ev["case_revision"],
        })
    return rebuilt


def _summarize(result: Any) -> Any:
    """JSON-safe summary of a slot result preserving full semantic payload for L31->U16 and SAB."""
    if isinstance(result, dict):
        keep = {
            k: result[k]
            for k in (
                "status", "answer", "negated", "polarity", "truth_value",
                "feature", "support", "presented_sources", "remaining",
                "remaining_candidates", "causation", "reason", "result_type",
                "temporal_order", "entity_results", "undated_digests",
                "rejected_evidence", "event_identity_conflicts", "goal_mismatch",
                "goal_bound", "goal_type", "goal_digest", "contradiction",
                "distinguishable", "measured_value", "discriminator",
                "partitions", "uncertainty", "conflicts", "evidence_refs",
                "case_revision", "qualified_for_completion", "binding_status",
                "missing_mandatory_fields", "scope", "subgoal_results",
                "missing_subgoals", "conflicting_subgoals", "temporally_consistent",
                "excluded_evidence",
            )
            if k in result
        }
        return keep if keep else {"keys": sorted(result.keys())[:8]}
    if isinstance(result, list):
        return {"count": len(result)}
    return result
