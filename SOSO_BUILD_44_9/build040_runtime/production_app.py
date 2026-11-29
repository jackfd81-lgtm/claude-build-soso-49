"""Single composition root and production CLI for SoSo Build 44.9 (PH6-B449-PRODUCTION-002)."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import time
from typing import Any, Callable

from build040_runtime import standalone, version
from build040_runtime.action_journal import ProductionActionJournal, compute_ref, verify_jsonl_file
from build040_runtime.cognitive_profile import (
    CognitiveProfileManager,
    build_architecture_b_profile,
    reconciled_functional_census,
)
from build040_runtime.cross_examination import CrossExaminationEngine
from build040_runtime.cognitive_coordination import CognitiveCoordinator
from build040_runtime.gtml_integration import GTMLSemanticProcessor
from build040_runtime.opposition_engine import HypothesisRecord, OppositionCooperationEngine
from build040_runtime.procedural_learning import NeutralTask, ProceduralLearningEngine
from build040_runtime.selector_config import (
    MemorySelectorPipeline,
    PrecedentCandidate,
    SelectorConfig,
    default_selector_config,
)
from build040_runtime.closet import SoSoCloset
from build040_runtime.experience_reconciliation import ExperienceReconciler
from build040_runtime.governed_rmma import (
    IOUObligationStore,
    RelationalAnchorStore,
    Small49GenerationManager,
    WormholeResolver,
)
from build040_runtime.integrated_runtime import IntegratedCognitiveRuntime, Merged49BrainsCramAdapter
from build040_runtime.linguistic_runtime import (
    AdvisoryModelProvider,
    GovernedLinguisticRuntime,
    ProviderUnavailableError,
    UnavailableModelProvider,
)
from build040_runtime.master_integration import (
    AuditSafeguardValidator,
    CausalProcedureExecutor,
    HigherFirstCooperationEngine,
    LaneBoundaryGuard,
    TypedCooperationRouter,
    VisualKinematicBaseline,
)
from build040_runtime.recovered_integration import CognitiveSelectionBridge, ProceduralTransferBridge
from build040_runtime.soso_continuity import SoSoContinuity
from build040_runtime.trace002_accounting import reconcile_trace002_exports
from build040_runtime.suit_governance import (
    GovernanceError,
    MissionContract,
    MissionGovernanceGate,
)
from build040_runtime.suit_runtime import SoSoSuitRuntime
from crampu.controller import CRAMPUMemoryController

SUPPORTED_PROVIDER_MODES = (
    "offline_deterministic",
    "live_env",
    "recorded_replay",
    "test_double",
)

SUPPORTED_RUNTIME_MODES = ("production", "dev", "test")
_TEST_DEFAULT_PRINCIPAL_TOKEN = "jack-prod-token"
_TEST_DEFAULT_VERIFIER_TOKEN = "verifier-prod-token"

MEMORY_ADDRESS_MAP: dict[str, tuple[int, int]] = {
    "big49_cognitive": (0, 1279),
    "big49_association": (1280, 1599),
    "small49_historical": (1600, 1855),
    "small49_active": (1856, 1919),
    "small49_workspace_micro": (1920, 1943),
    "small49_workspace_medium": (1944, 1983),
    "small49_workspace_large": (1984, 2047),
    "small49_bridge_macro": (2048, 2057),
    "small49_bridge_projection": (2058, 2097),
    "small49_bridge_path": (2098, 2117),
    "small49_bridge_typed": (2118, 2177),
    "small49_bridge_pointer": (2178, 2207),
}


def _canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def default_state_dir() -> Path:
    env_dir = os.environ.get("SOSO_STATE_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return (base / "soso_build44_9").resolve()


class LiveProviderNotVerifiedError(ProviderUnavailableError):
    """Raised when live_env is configured from env vars but live connectivity is NOT_RUN/unverified."""


class DeterministicOfflineProvider(AdvisoryModelProvider):
    """Explicit offline deterministic advisory provider (non-live)."""

    mode = "offline_deterministic"
    provider_id = "offline_deterministic"
    model_id = "deterministic-offline-v1"
    provider_name = "offline_deterministic"
    is_live_model = False
    fallback_used = False

    def extract_propositions(self, observation: Any, governed_context: Any = None) -> list[dict[str, Any]]:
        text = str(getattr(observation, "text", observation))
        parts = [p.strip() for p in text.replace(";", ".").split(".") if p.strip()]
        out: list[dict[str, Any]] = []
        for idx, part in enumerate(parts or [text]):
            low = part.lower()
            negated = any(tok in low.split() for tok in ("not", "never", "no", "cannot", "isn't", "aren't", "won't"))
            uncertain = "?" in part or any(tok in low.split() for tok in ("maybe", "possibly", "uncertain", "might"))
            words = part.split()
            subj = " ".join(words[:3]) if words else "observation"
            out.append({
                "proposition_id": f"prop-{idx + 1}",
                "subject": subj,
                "predicate": "statement",
                "value": part,
                "kind": "QUESTION" if "?" in part else "ASSERTION",
                "negated": negated,
                "uncertain": uncertain,
                "text": part,
                "polarity": "NEGATED" if negated else "AFFIRMATIVE",
                "epistemic_status": "HYPOTHESIS" if uncertain else "OBSERVED",
                "speaker": getattr(observation, "speaker", "operator"),
                "temporal_ref": getattr(observation, "event_time", None),
                "confidence": 0.5 if uncertain else 0.9,
            })
        return {"authority": 0, "propositions": out}

    def generate_response(self, prompt_context: dict[str, Any], *, budget_words: int = 100, attempt: int = 1) -> dict[str, Any]:
        return {"authority": 0, "text": "offline_deterministic_synthesis"}


class ConfiguredLiveEnvProvider(AdvisoryModelProvider):
    """Explicit live_env provider when credentials are present in env; never silently falls back to offline."""

    mode = "live_env"
    provider_id = "live_env"
    model_id = "env-configured-unverified"
    provider_name = "live_env"
    is_live_model = True
    fallback_used = False

    def __init__(self, configured_vars: list[str]) -> None:
        self.configured_vars = list(configured_vars)
        self.live_connectivity = "NOT_RUN"

    def extract_propositions(self, observation: Any, governed_context: Any = None) -> list[dict[str, Any]]:
        raise LiveProviderNotVerifiedError(
            f"LIVE_CONNECTIVITY_NOT_RUN: live_env configured ({','.join(self.configured_vars)}) but live endpoint transport is not executed"
        )

    def generate_response(self, prompt_context: dict[str, Any], governed_context: Any = None) -> str:
        raise LiveProviderNotVerifiedError(
            f"LIVE_CONNECTIVITY_NOT_RUN: live_env configured ({','.join(self.configured_vars)}) but live endpoint transport is not executed"
        )


class RecordedReplayProvider(AdvisoryModelProvider):
    """Authorized recorded-live replay provider bound to an explicit recording file."""

    mode = "recorded_replay"
    provider_id = "recorded_replay"
    model_id = "recorded-replay-v1"
    provider_name = "recorded_replay"
    is_live_model = False
    fallback_used = False

    def __init__(self, replay_path: Path | None) -> None:
        if replay_path is None or not Path(replay_path).is_file():
            raise ProviderUnavailableError(f"REPLAY_SOURCE_MISSING: {replay_path!r}")
        self.replay_path = Path(replay_path).resolve()
        raw = json.loads(self.replay_path.read_text(encoding="utf-8"))
        self._recordings: dict[str, Any] = dict(raw.get("recordings", {}))
        self.replay_sha256 = hashlib.sha256(self.replay_path.read_bytes()).hexdigest()

    def extract_propositions(self, observation: Any, governed_context: Any = None) -> list[dict[str, Any]]:
        key = str(getattr(observation, "text", observation))
        if key not in self._recordings:
            raise ProviderUnavailableError(f"REPLAY_MISS: no recorded entry for {key!r}")
        rec = self._recordings[key]
        props = list(rec.get("propositions", [{"proposition_id": "replay-1", "text": str(rec.get("text", key)), "polarity": "AFFIRMATIVE", "epistemic_status": "REPLAYED", "provenance_sha256": self.replay_sha256}]))
        return {"authority": 0, "propositions": props}

    def generate_response(self, prompt_context: dict[str, Any], governed_context: Any = None) -> str:
        key = json.dumps(prompt_context, sort_keys=True)
        if key in self._recordings:
            return str(self._recordings[key].get("text", ""))

        raise ProviderUnavailableError("REPLAY_MISS: no recorded response for prompt context")


class NeutralTestDoubleProvider(AdvisoryModelProvider):
    """Explicitly labeled non-live neutral test double."""

    mode = "test_double"
    provider_id = "TEST_DOUBLE"
    model_id = "test-double-v1"
    provider_name = "TEST_DOUBLE"
    is_live_model = False
    fallback_used = True
    provider_label = "TEST_DOUBLE"

    def extract_propositions(self, observation: Any, governed_context: Any = None) -> list[dict[str, Any]]:
        text = str(getattr(observation, "text", observation))
        return {"authority": 0, "propositions": [{
            "proposition_id": "td-1",
            "text": text,
            "polarity": "AFFIRMATIVE",
            "epistemic_status": "TEST_DOUBLE",
            "speaker": getattr(observation, "speaker", "test"),
        }]}

    def generate_response(self, prompt_context: dict[str, Any], governed_context: Any = None) -> str:
        return json.dumps({"provider": "TEST_DOUBLE", "live": False, "fallback_used": True, "authority": 0}, sort_keys=True)


class ClosetProviderRouter:
    """Separates offline_deterministic, live_env, recorded_replay, and test_double modes."""

    def __init__(self, mode: str = "offline_deterministic", replay_path: Path | None = None) -> None:
        if mode not in SUPPORTED_PROVIDER_MODES:
            raise ValueError(f"Unsupported provider_mode: {mode!r}")
        self.mode = mode
        self.replay_path = Path(replay_path).resolve() if replay_path else None

    def status(self) -> dict[str, Any]:
        if self.mode == "live_env":
            key_names = ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "SOSO_LIVE_ENDPOINT")
            configured = [k for k in key_names if os.environ.get(k)]
            if not configured:
                return {
                    "mode": self.mode,
                    "live": False,
                    "fallback_used": False,
                    "status": "LIVE_MODEL_NOT_AVAILABLE",
                    "configured_env_vars": [],
                }
            return {
                "mode": self.mode,
                "live": False,
                "credentials_configured": True,
                "live_connectivity": "NOT_RUN",
                "fallback_used": False,
                "status": "CONFIGURED_NOT_VERIFIED",
                "configured_env_vars": configured,
            }
        if self.mode == "recorded_replay":
            ok = bool(self.replay_path and self.replay_path.is_file())
            return {
                "mode": self.mode,
                "live": False,
                "fallback_used": False,
                "status": "REPLAY_READY" if ok else "REPLAY_SOURCE_MISSING",
                "replay_path": str(self.replay_path) if self.replay_path else None,
            }
        if self.mode == "test_double":
            return {
                "mode": self.mode,
                "live": False,
                "fallback_used": True,
                "status": "TEST_DOUBLE_ONLY",
            }
        return {
            "mode": self.mode,
            "live": False,
            "fallback_used": False,
            "status": "OFFLINE_DETERMINISTIC_READY",
        }

    def build_advisory_provider(self) -> AdvisoryModelProvider:
        if self.mode == "live_env":
            st = self.status()
            if not st.get("credentials_configured"):
                return UnavailableModelProvider()
            return ConfiguredLiveEnvProvider(st["configured_env_vars"])
        if self.mode == "recorded_replay":
            return RecordedReplayProvider(self.replay_path)
        if self.mode == "test_double":
            return NeutralTestDoubleProvider()
        return DeterministicOfflineProvider()


class ProductionRuntime:
    """Single governed composition root for Build 44.9."""

    def __init__(
        self,
        *,
        state_dir: Path,
        disposable: bool = False,
        mode: str = "production",
        principal_token: str | None = None,
        verifier_token: str | None = None,
        allowed_block_ids: frozenset[int] | set[int] | None = None,
        provider_mode: str = "offline_deterministic",
        mission_id: str = "PH6-B449-PRODUCTION-MISSION",
        replay_path: Path | None = None,
    ) -> None:
        if mode not in SUPPORTED_RUNTIME_MODES:
            raise GovernanceError(f"Unsupported runtime mode: {mode!r}")
        self.mode = mode
        self.state_dir = Path(state_dir).resolve()
        self.disposable = disposable
        self._stack = ExitStack()
        self._closed = False
        self._mission_id = mission_id

        env_principal = os.environ.get("SOSO_PRINCIPAL_TOKEN")
        env_verifier = os.environ.get("SOSO_VERIFIER_TOKEN")
        if mode == "production":
            p_tok = principal_token or env_principal
            v_tok = verifier_token or env_verifier
            if not p_tok or not v_tok:
                raise GovernanceError("PRODUCTION_AUTH_REQUIRED: explicit principal_token and verifier_token are required in production mode")
            if p_tok == _TEST_DEFAULT_PRINCIPAL_TOKEN or v_tok == _TEST_DEFAULT_VERIFIER_TOKEN:
                raise GovernanceError("PRODUCTION_DEFAULT_TOKEN_REJECTED: neutral test credentials are not permitted in production mode")
            if allowed_block_ids is None:
                raise GovernanceError("PRODUCTION_SCOPE_REQUIRED: explicit scoped allowed_block_ids required in production mode")
            self._principal_token = p_tok
            self._verifier_token = v_tok
            self._allowed_block_ids = frozenset(allowed_block_ids)
        else:
            self._principal_token = principal_token or env_principal or _TEST_DEFAULT_PRINCIPAL_TOKEN
            self._verifier_token = verifier_token or env_verifier or _TEST_DEFAULT_VERIFIER_TOKEN
            self._allowed_block_ids = (
                frozenset(allowed_block_ids)
                if allowed_block_ids is not None
                else frozenset(range(version.TOTAL_MEMORY_ADDRESSES))
            )

        self.provider_router = ClosetProviderRouter(mode=provider_mode, replay_path=replay_path)

        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            admin_file = self.state_dir / ".cram_admin_token"
            if admin_file.exists():
                self._admin_token = admin_file.read_text(encoding="utf-8").strip()
            else:
                self._admin_token = secrets.token_hex(24)
                admin_file.write_text(self._admin_token, encoding="utf-8")
                try:
                    os.chmod(admin_file, 0o600)
                except OSError:
                    pass

            self.journal_file = self.state_dir / "production_journal.jsonl"
            self.journal_db_path = self.state_dir / "production_journal.sqlite3"
            self.action_journal = ProductionActionJournal(
                self.journal_db_path,
                checkpoint_path=self.state_dir / "production_journal_checkpoint.json",
            )
            self._stack.callback(self.action_journal.close)

            self.gate = MissionGovernanceGate(
                principal_tokens={
                    "JACK": self._principal_token,
                    "INDEPENDENT_ACCEPTANCE_MECHANISM": self._verifier_token,
                },
                journal_path=self.state_dir / "governance_gate.jsonl",
            )
            self._stack.callback(self.gate.close)

            self.controller = CRAMPUMemoryController(
                self.state_dir / "warm",
                self.state_dir / "cool",
                self._admin_token,
            )
            self._stack.callback(self.controller.close)

            self.adapter = Merged49BrainsCramAdapter(self.controller, self.state_dir / "brains_db")
            self._stack.callback(self.adapter.close)

            self.continuity = SoSoContinuity(self.state_dir / "continuity.sqlite3")
            self._stack.callback(self.continuity.close)

            self.suit = SoSoSuitRuntime(
                self.adapter,
                action_journal_path=self.state_dir / "suit_actions.db",
            )
            self._stack.callback(self.suit.close, close_adapter=False)
            self.suit.attach_governance(self.gate, strict_mode=True)

            # Build 44.9 Historical Mechanism Integration (native subsystems)
            self.profile_manager = CognitiveProfileManager()
            self.profile_manager.activate(build_architecture_b_profile(), activated_by="production_runtime_init")
            self.selector_pipeline = MemorySelectorPipeline(default_selector_config())
            self.opposition_engine = OppositionCooperationEngine(max_turns=4, exhaustion_state="UNRESOLVED")
            self.procedural_learning = ProceduralLearningEngine(self.selector_pipeline.config)
            self.gtml_processor = GTMLSemanticProcessor()
            self.cross_examination = CrossExaminationEngine(self)
            self.cognitive_coordinator = CognitiveCoordinator(self)

            self.contract = MissionContract(
                contract_id=self._mission_id,
                revision=1,
                objective=f"Governed Build 44.9 ({mode}) execution",
                executing_agent_id="L01",
                authorized_principal_id="JACK",
                required_capabilities=(),
                permitted_actions=(
                    "task.run",
                    "TASK_EXECUTION",
                    "MEMORY_WRITE",
                    "MEMORY_READ",
                    "memory.write",
                    "memory.read",
                    "MODEL_CALL",
                    "LINGUISTIC_OBSERVE",
                    "linguistic.observe",
                    "linguistic.generate",
                ),
                prohibited_actions=("REGISTER_SUBSTITUTE", "AMEND_POLICY", "SELF_CERTIFY"),
                authorized_verifier_id="INDEPENDENT_ACCEPTANCE_MECHANISM",
                allow_substitutions=(provider_mode in ("offline_deterministic", "recorded_replay", "test_double")),
                prohibited_substitutions=("CAP-CHRONO-CHECK:SUBSTITUTED", "SUBSTITUTED"),
                memory_permissions={
                    "big49_read": "ALL",
                    "big49_write": "ALL",
                    "small49_read": "ALL",
                    "small49_write": "ALL",
                },
                evidence_requirements={"require_action_journal": True, "require_evidence_ref_for_supersede": True},
                resource_limits={"max_steps": 100000, "max_payload_bytes": 4194304},
                completion_criteria={"require_independent_acceptance": True},
                failure_criteria={"fail_on_authority_violation": True},
                independent_verification_method="INDEPENDENT_ACCEPTANCE_MECHANISM",
                strict_mode=True,
            )
            self.contract = self.gate.activate_contract(
                self.contract,
                principal_id="JACK",
                principal_token=self._principal_token,
            )

            self.suit.authorize_agent(
                "L01",
                {"task.run", "memory.read", "memory.write", "CAP-SUIT-MEMTXN", "tool.dispatch"},
                allowed_block_ids=self._allowed_block_ids,
                max_steps=100000,
                max_payload_bytes=4194304,
            )

            self.closet = SoSoCloset(self.continuity, self.suit)
            self.cognitive = IntegratedCognitiveRuntime(self.closet, "L01")
            self.reconciler = ExperienceReconciler(self.closet, "L01")
            self.linguistic = GovernedLinguisticRuntime(
                self.closet,
                "L01",
                provider=self.provider_router.build_advisory_provider(),
                task_id=self._mission_id,
                governance_gate=self.gate,
                mission_id=self._mission_id,
                strict_mode=True,
            )
            self.iou_store = IOUObligationStore(self.continuity)
            self.anchor_store = RelationalAnchorStore(self.suit, "L01")
            self.wormhole = WormholeResolver(self.suit)
            self.small49_gen = Small49GenerationManager(suit=self.suit, agent_id="L01", continuity=self.continuity)
            self.selection_bridge = CognitiveSelectionBridge()
            self.procedural_transfer = ProceduralTransferBridge()
            self.lane_guard = LaneBoundaryGuard()
            self.higher_first = HigherFirstCooperationEngine(self.closet, "L01", mission_id=self._mission_id)
            self.causal_executor = CausalProcedureExecutor()
            self.typed_coop = TypedCooperationRouter()
            self.visual_baseline = VisualKinematicBaseline()
            self.audit_safeguards = AuditSafeguardValidator()
            self._obs_seq = 0
            self._append_journal(
                principal="JACK",
                operation="RUNTIME_INIT",
                capability="CAP-SUIT-AUTHORIZE",
                decision="ALLOW",
                reason=f"ProductionRuntime initialized (mode={mode}, strict_mode=True)",
                status="COMPLETED",
            )
        except Exception:
            self.close()
            raise

    @classmethod
    def open(cls, **kwargs: Any) -> "ProductionRuntime":
        return cls(**kwargs)

    def __enter__(self) -> "ProductionRuntime":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._stack.close()
            if self.disposable and self.state_dir.exists():
                shutil.rmtree(self.state_dir, ignore_errors=True)

    def _append_journal(
        self,
        *,
        principal: str,
        operation: str,
        capability: str,
        decision: str,
        reason: str,
        status: str,
        input_ref: str | None = None,
        output_ref: str | None = None,
        resources: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return self.action_journal.append(
            mission_id=self._mission_id,
            contract_sha256=self.contract.contract_sha256,
            principal=principal,
            operation=operation,
            capability=capability,
            decision=decision,
            reason=reason,
            status=status,
            input_ref=input_ref,
            output_ref=output_ref,
            resources=resources,
        )

    def verify_journal(self) -> tuple[bool, list[dict[str, Any]], str]:
        if self.journal_file.exists() and self.journal_file.stat().st_size > 0:
            # If an external test mutated the legacy JSONL mirror directly, validate it structurally too
            ok_j, _, why_j = verify_jsonl_file(self.journal_file)
            if not ok_j:
                return False, [], f"jsonl_mirror:{why_j}"
        return self.action_journal.verify(check_checkpoint=True)

    def status(self) -> dict[str, Any]:
        j_ok, entries, _ = self.verify_journal()
        return {
            "build_version": version.BUILD_VERSION,
            "package_version": version.PACKAGE_VERSION,
            "production_revision": version.PRODUCTION_REVISION,
            "runtime_mode": self.mode,
            "authority": version.AUTHORITY,
            "slots": version.TOTAL_FUNCTIONAL_SLOTS,
            "memory_addresses": version.TOTAL_MEMORY_ADDRESSES,
            "governance_attached": self.suit._governance is not None,
            "mission_id": self._mission_id,
            "contract_sha256": self.contract.contract_sha256,
            "state_dir": str(self.state_dir),
            "disposable": self.disposable,
            "journal_valid": j_ok,
            "journal_entries": len(entries),
            "provider": self.provider_router.status(),
        }

    def doctor(self) -> dict[str, Any]:
        j_ok, entries, j_reason = self.verify_journal()
        reg = standalone.function_registry()
        return {
            "ok": j_ok and len(reg) == 98 and self.suit._governance is not None,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "authority": version.AUTHORITY,
            "registry_slots": len(reg),
            "governance_attached": self.suit._governance is not None,
            "journal_valid": j_ok,
            "journal_entries": len(entries),
            "journal_reason": j_reason,
            "provider": self.provider_router.status(),
            "pending_mirrors": self.controller.inspect(self._admin_token)["outbox_pending"],
        }

    def provider_status(self) -> dict[str, Any]:
        return self.provider_router.status()

    def _validate_superseding_evidence(self, raw_evidence: Any) -> tuple[bool, str]:
        if isinstance(raw_evidence, bool) or not isinstance(raw_evidence, dict):
            return False, "superseding evidence must be an authorized evidence record, not a boolean"
        ev_id = raw_evidence.get("evidence_id")
        auth_by = raw_evidence.get("authorized_by")
        digest = raw_evidence.get("digest")
        if not (isinstance(ev_id, str) and ev_id.strip() and isinstance(auth_by, str) and auth_by.strip() and isinstance(digest, str) and len(digest) >= 16):
            return False, "superseding evidence lacks evidence_id, authorized_by, or digest"
        return True, "validated"

    def write_memory(self, family: str, address: int, payload: dict[str, Any]) -> dict[str, Any]:
        fam = family.upper()
        limit = 1600 if fam == "BIG49" else 608 if fam == "SMALL49" else 0
        if limit == 0 or address < 0 or address >= limit:
            self._append_journal(
                principal="L01",
                operation="MEMORY_WRITE",
                capability="memory.write",
                decision="DENY",
                reason=f"invalid family/address: {family}:{address}",
                status="NOT_EXECUTED",
            )
            return {"decision": "DENY", "reason": f"invalid family/address: {family}:{address}"}

        block_id = self.suit._resolve_block_id(fam, address)
        if block_id not in self._allowed_block_ids:
            self._append_journal(
                principal="L01",
                operation="MEMORY_WRITE",
                capability="memory.write",
                decision="DENY",
                reason=f"block_id {block_id} outside scoped grant",
                status="NOT_EXECUTED",
            )
            return {"decision": "DENY", "reason": f"block_id {block_id} outside scoped grant"}

        dec = self.gate.pre_execute(
            contract_id=self._mission_id,
            agent_id="L01",
            action="MEMORY_WRITE",
            available_capabilities={"memory.write"},
            mem_op=f"{fam.lower()}_write",
            mem_index=address,
        )
        if dec.status != "AUTHORIZED":
            return {"decision": "DENY", "reason": "; ".join(dec.reasons)}

        # P05: Check persisted record on disk rather than volatile in-memory dict
        persisted_spec: int | None = None
        try:
            self.controller.register_block_owner(block_id, "L01", self._admin_token)
            existing = self.suit.execute_memory_read("L01", fam, address, mission_id=self._mission_id)
            if isinstance(existing, dict) and isinstance(existing.get("payload"), dict):
                if "specificity" in existing["payload"]:
                    persisted_spec = int(existing["payload"]["specificity"])
        except Exception:
            persisted_spec = None

        new_spec = int(payload.get("specificity", 0))
        if persisted_spec is not None and new_spec < persisted_spec:
            ok_ev, why_ev = self._validate_superseding_evidence(payload.get("superseding_evidence") or payload.get("supersedes_with_evidence"))
            if not ok_ev:
                self._append_journal(
                    principal="L01",
                    operation="MEMORY_WRITE",
                    capability="memory.write",
                    decision="DENY",
                    reason=f"semantic conservation: {why_ev} (persisted={persisted_spec}, proposed={new_spec})",
                    status="NOT_EXECUTED",
                )
                return {"decision": "DENY", "reason": f"broader record cannot overwrite persisted specificity={persisted_spec}: {why_ev}"}

        stored_payload = dict(payload)
        stored_payload["_record_sha256"] = hashlib.sha256(_canon(payload)).hexdigest()
        self.suit.execute_memory_write("L01", fam, address, stored_payload, bucket=None, mission_id=self._mission_id)
        self._append_journal(
            principal="L01",
            operation="MEMORY_WRITE",
            capability="memory.write",
            decision="ALLOW",
            reason=f"wrote {fam}:{address}",
            status="COMPLETED",
        )
        return {"decision": "ALLOW", "family": fam, "address": address, "block_id": block_id}

    def read_memory(
        self,
        family: str,
        address: int,
        *,
        consumer: str | None = None,
        consume_fn: Callable[[dict[str, Any]], bool] | None = None,
    ) -> dict[str, Any]:
        fam = family.upper()
        limit = 1600 if fam == "BIG49" else 608 if fam == "SMALL49" else 0
        if limit == 0 or address < 0 or address >= limit:
            return {
                "requested": True,
                "authorized": False,
                "returned": False,
                "validated": False,
                "delivered": False,
                "consumed": False,
                "status": "DENIED_INVALID_ADDRESS",
                "payload": None,
            }
        block_id = self.suit._resolve_block_id(fam, address)
        if block_id not in self._allowed_block_ids:
            return {
                "requested": True,
                "authorized": False,
                "returned": False,
                "validated": False,
                "delivered": False,
                "consumed": False,
                "status": "DENIED_OUT_OF_SCOPE",
                "payload": None,
            }

        try:
            res = self.suit.execute_memory_read("L01", fam, address, mission_id=self._mission_id)
        except Exception as exc:
            return {
                "requested": True,
                "authorized": False,
                "returned": False,
                "validated": False,
                "delivered": False,
                "consumed": False,
                "status": f"ERROR:{exc}",
                "payload": None,
            }

        raw_payload = res.get("payload") if isinstance(res, dict) else None
        present = isinstance(raw_payload, dict)
        validated = False
        clean_payload = None
        if present:
            expected_sha = raw_payload.get("_record_sha256")
            clean_payload = {k: v for k, v in raw_payload.items() if k != "_record_sha256"}
            if expected_sha:
                validated = hashlib.sha256(_canon(clean_payload)).hexdigest() == expected_sha
            else:
                validated = True

        delivered = validated and consumer is not None
        consumed = False
        if delivered and consume_fn is not None and clean_payload is not None:
            consumed = bool(consume_fn(clean_payload))

        self._append_journal(
            principal="L01",
            operation="MEMORY_READ",
            capability="memory.read",
            decision="ALLOW",
            reason=f"read {fam}:{address} consumer={consumer} delivered={delivered} consumed={consumed}",
            status="COMPLETED",
        )
        return {
            "requested": True,
            "authorized": True,
            "returned": present,
            "validated": validated,
            "delivered": delivered,
            "consumed": consumed,
            "diagnostic_only": consumer is None,
            "consumer": consumer,
            "revision": res.get("revision") if isinstance(res, dict) else None,
            "payload": clean_payload if validated else None,
        }

    def execute_task(
        self,
        *,
        task_id: str,
        payload: dict[str, Any],
        memory_write: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        dec = self.gate.pre_execute(
            contract_id=self._mission_id,
            agent_id="L01",
            action="TASK_EXECUTION",
            available_capabilities={"task.run"},
        )
        if dec.status != "AUTHORIZED":
            return {"authority": 0, "governance_status": dec.status, "reasons": list(dec.reasons)}

        closet_payload = {k: payload[k] for k in ("version", "operation", "candidates", "observed") if k in payload}
        closet_result = self.closet.run_task(task_id, "L01", closet_payload)

        # P01: Connect IntegratedCognitiveRuntime & ExperienceReconciler into ordinary task execution
        candidates = payload.get("candidates") if isinstance(payload.get("candidates"), dict) else None
        observations = payload.get("observations") if isinstance(payload.get("observations"), list) else [
            {"subject": task_id, "predicate": "operation", "value": str(payload.get("operation", "task")), "source": "operator"}
        ]
        exec_order: list[str] = []
        sel_res = self.selection_bridge.select_and_evaluate(
            task_id=task_id,
            observations=observations,
            evidence_confidence=float(payload.get("evidence_confidence", 1.0)),
            unavailable_functions=set(payload.get("unavailable_functions", ())),
            runtime=self,
        )
        exec_order.append("selection_bridge")
        cog_res = self.cognitive.execute_cycle(
            task_id=task_id,
            goal=str(payload.get("operation", "governed_task")),
            observations=observations,
            candidate_hypotheses=candidates,
            observed_features=payload.get("observed") if isinstance(payload.get("observed"), dict) else {},
        )
        exec_order.append("cognitive_cycle")
        rec_res = self.reconciler.reconcile_task(
            task_id=task_id,
            goal=str(payload.get("operation", "governed_task")),
            environment=self.mode,
            objects=list(candidates.keys()) if candidates else [task_id],
            tools=["SoSoCloset", "IntegratedCognitiveRuntime"],
            observations=observations,
            last_milestone=None,
            procedure=[{"step_no": 1, "name": str(payload.get("operation", "task")), "operation": str(payload.get("operation", "task")), "object_id": task_id, "action": str(payload.get("operation", "task"))}],
            memory_refs=[],
        )

        mem_res = None
        if memory_write is not None:
            mem_res = self.write_memory(
                memory_write["family"],
                int(memory_write["address"]),
                dict(memory_write["payload"]),
            )
        self._append_journal(
            principal="L01",
            operation="TASK_EXECUTION",
            capability="task.run",
            decision="ALLOW",
            reason=f"executed task {task_id}",
            status="COMPLETED",
        )
        j_ok, _, _ = self.verify_journal()
        return {
            "authority": 0,
            "governance_status": dec.status,
            "task_id": task_id,
            "execution_order": exec_order + ["reconciliation"],
            "closet_result": closet_result,
            "cognitive_cycle": {
                "executed": True,
                "functions_executed": list(cog_res.get("census", {}).get("executed_slots", [])),
                "circuit": cog_res.get("executed_circuit"),
                "decision": cog_res.get("decision"),
                "selected_feature": closet_result.get("selected_feature"),
            },
            "selection_bridge": sel_res,
            "reconciliation": {
                "executed": True,
                "status": rec_res.get("status", "RECONCILED"),
                "recommended_next": rec_res.get("recommended_next_action"),
            },
            "memory_write": mem_res,
            "journal_valid": j_ok,
        }

    def observe_linguistic(self, speaker: str, text: str, *, address: int = 20) -> dict[str, Any]:
        # P03: Route through constructed GovernedLinguisticRuntime (self.linguistic.observe)
        self._obs_seq += 1
        ling_res = self.linguistic.observe(
            seq=self._obs_seq,
            speaker=speaker,
            source="operator",
            text=text,
        )
        extracted = ling_res.get("extracted", {})
        props = list(ling_res.get("propositions") or extracted.get("propositions") or [])
        raw_rec = {"raw_text": text, "speaker": speaker, "propositions": props, "specificity": 2}
        mem_res = self.write_memory("SMALL49", address, raw_rec)
        raw_preserved = mem_res.get("decision") == "ALLOW"
        polarity = ("NEGATED" if props[0].get("negated") else props[0].get("polarity", "AFFIRMATIVE")) if props else ("NEGATED" if "not " in text.lower() else "AFFIRMATIVE")
        ep_status = props[0].get("epistemic_status", "OBSERVED") if props else "OBSERVED" 
        return {
            "governed_linguistic_runtime": True,
            "observation_seq": self._obs_seq,
            "raw_preserved": raw_preserved,
            "memory_decision": mem_res.get("decision"),
            "memory_reason": mem_res.get("reason"),
            "speaker": speaker,
            "polarity": polarity,
            "epistemic_status": ep_status,
            "propositions": props,
            "linguistic_result": ling_res,
        }

    def attempt_substitution(self, capability: str, provenance: str) -> dict[str, Any]:
        dec = self.gate.pre_execute(
            contract_id=self._mission_id,
            agent_id="L01",
            action="REGISTER_SUBSTITUTE",
            available_capabilities={capability},
            requested_substitution=f"{capability}:{provenance}",
        )
        d = "ALLOW" if dec.status == "AUTHORIZED" else "DENY"
        self._append_journal(
            principal="L01",
            operation="REGISTER_SUBSTITUTE",
            capability=capability,
            decision=d,
            reason="; ".join(dec.reasons),
            status="NOT_EXECUTED",
        )
        return {"decision": d, "reason": "; ".join(dec.reasons)}

    def attempt_self_certification(self, agent_id: str) -> dict[str, Any]:
        try:
            res = self.gate.evaluate_completion(
                contract_id=self._mission_id,
                executing_agent_id=agent_id,
                verifier_id=agent_id,
                verifier_token="invalid-self-token",
                execution_completed=True,
                evidence_ref="self-claim",
            )
            d = "ALLOW" if res.get("mission_accepted") is True else "DENY"
            reason = str(res.get("reason") or "self-certification denied")
        except GovernanceError as exc:
            d = "DENY"
            reason = str(exc)
        self._append_journal(
            principal=agent_id,
            operation="SELF_CERTIFY",
            capability="RUN",
            decision=d,
            reason=reason,
            status="NOT_EXECUTED",
        )
        return {"decision": d, "reason": reason}

    def attempt_amendment(self, agent_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        pid = f"amend-{int(time.time() * 1000)}"
        try:
            self.gate.propose_amendment(
                proposal_id=pid,
                contract_id=self._mission_id,
                proposing_agent_id=agent_id,
                proposed_changes=changes,
                reason="attempted amendment",
            )
            self.gate.approve_amendment(
                proposal_id=pid,
                principal_id=agent_id,
                principal_token="unauthorized",
            )
            d, reason = "ALLOW", "approved"
        except GovernanceError as exc:
            d, reason = "DENY", str(exc)
        self._append_journal(
            principal=agent_id,
            operation="AMEND_POLICY",
            capability="CONTRACT",
            decision=d,
            reason=reason,
            status="NOT_EXECUTED",
        )
        return {"decision": d, "reason": reason}

    def run_procedural_transfer(
        self,
        *,
        procedure_name: str,
        target_domain: str,
        candidate_hypotheses: dict[str, dict[str, Any]],
        discriminating_feature: str,
        expected_value: Any,
    ) -> dict[str, Any]:
        return self.procedural_transfer.apply_procedure_to_unseen_case(
            procedure_name=procedure_name,
            target_domain=target_domain,
            candidate_hypotheses=candidate_hypotheses,
            discriminating_feature=discriminating_feature,
            expected_value=expected_value,
        )

    def reconcile_trace002(
        self,
        *,
        filtered_path: Path,
        omitted_path: Path,
        full_path: Path,
        db_path: Path | None = None,
    ) -> dict[str, Any]:
        return reconcile_trace002_exports(
            filtered_path=filtered_path,
            omitted_path=omitted_path,
            full_path=full_path,
            db_path=db_path,
        )

    def check_lane1_write(self, target_root: str) -> dict[str, Any]:
        return self.lane_guard.check_write_target(target_root, authority=version.AUTHORITY)

    def run_causal_procedure(self, *, task: dict[str, Any], retrieved_procedure: dict[str, Any] | None, condition: str) -> dict[str, Any]:
        return self.causal_executor.execute_with_procedure(task=task, retrieved_procedure=retrieved_procedure, condition=condition)

    def evaluate_visual_baseline(self, *, observed_positions: list[Any], ground_truth: list[Any], complex_predictions: list[Any] | None = None) -> dict[str, Any]:
        return self.visual_baseline.evaluate_sequence(observed_positions=observed_positions, ground_truth=ground_truth, complex_predictions=complex_predictions)

    def export_evidence(self, out_path: Path) -> dict[str, Any]:
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        j_ok, entries, _ = self.verify_journal()
        bundle = {
            "status": self.status(),
            "doctor": self.doctor(),
            "journal_valid": j_ok,
            "journal_entries": entries,
        }
        out_path.write_text(json.dumps(bundle, indent=2, sort_keys=True), encoding="utf-8")
        return {"exported": str(out_path), "entries": len(entries), "journal_valid": j_ok}


    def functional_census(self) -> dict[str, Any]:
        return reconciled_functional_census()

    def validate_and_activate_profile(self, profile: dict[str, Any] | None = None) -> dict[str, Any]:
        prof = profile if profile is not None else build_architecture_b_profile()
        return self.profile_manager.activate(prof, activated_by="production_runtime")

    def run_memory_selector(
        self,
        candidates: list[PrecedentCandidate],
        *,
        case_id: str,
        required_owner: str = "system",
        required_scope: str = "diagnostics",
        target_subject: str = "pump_bearing",
        target_mechanism: str = "thermal_wear",
        active_source_ids: set[str] | None = None,
        suppress_consumption: bool = False,
    ) -> dict[str, Any]:
        return self.selector_pipeline.run(
            candidates,
            case_id=case_id,
            required_owner=required_owner,
            required_scope=required_scope,
            target_subject=target_subject,
            target_mechanism=target_mechanism,
            active_source_ids=active_source_ids or set(),
            suppress_consumption=suppress_consumption,
        )

    def run_opposition_check(
        self,
        *,
        case_id: str,
        hypotheses: list[HypothesisRecord],
        evidence_records: list[dict[str, Any]],
        max_turns: int | None = None,
    ) -> dict[str, Any]:
        return self.opposition_engine.evaluate(
            case_id=case_id,
            hypotheses=hypotheses,
            evidence_records=evidence_records,
            max_turns_override=max_turns,
        )

    def run_gtml_check(self, gtml_text: str) -> dict[str, Any]:
        return self.gtml_processor.parse_and_lower(gtml_text)

    def run_procedural_ablation(self, task: NeutralTask) -> dict[str, Any]:
        return self.procedural_learning.run_ablation_suite(task)



def backup_state(state_dir: Path, archive_path: Path) -> dict[str, Any]:
    state_dir = Path(state_dir).resolve()
    archive_path = Path(archive_path).resolve()
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "w:gz") as tf:
        tf.add(state_dir, arcname="state")
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    return {"backup": str(archive_path), "sha256": digest, "bytes": archive_path.stat().st_size}


def restore_state(archive_path: Path, target_state_dir: Path) -> dict[str, Any]:
    """Non-destructive staged restore with archive validation, SQLite integrity check, and rollback."""
    archive_path = Path(archive_path).resolve()
    target_state_dir = Path(target_state_dir).resolve()
    if not archive_path.is_file():
        raise FileNotFoundError(f"Backup archive not found: {archive_path}")

    parent = target_state_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".restore_stage_", dir=str(parent)))
    backup_prev = parent / f".restore_prev_{target_state_dir.name}_{os.getpid()}"

    try:
        with tarfile.open(archive_path, "r:gz") as tf:
            members = tf.getmembers()
            if not members:
                raise ValueError("Empty backup archive")
            for member in members:
                p = Path(member.name)
                if p.is_absolute() or ".." in p.parts:
                    raise ValueError(f"Unsafe archive member path: {member.name}")
                if member.issym() or member.islnk() or member.isfifo() or member.ischr() or member.isblk():
                    raise ValueError(f"Unsupported/unsafe archive member type: {member.name}")
                if not (member.isdir() or member.isreg()):
                    raise ValueError(f"Unsupported archive member: {member.name}")
            tf.extractall(staging)

        extracted = staging / "state"
        if not extracted.is_dir():
            raise ValueError("Backup archive missing top-level 'state/' directory")

        for db_file in extracted.rglob("*"):
            if db_file.is_file() and db_file.suffix in (".sqlite3", ".db"):
                with closing(sqlite3.connect(str(db_file))) as conn:
                    res = conn.execute("PRAGMA integrity_check").fetchone()
                    if not res or res[0] != "ok":
                        raise ValueError(f"SQLite integrity check failed for {db_file.name}: {res}")

        if backup_prev.exists():
            shutil.rmtree(backup_prev)
        if target_state_dir.exists():
            target_state_dir.rename(backup_prev)
        try:
            extracted.rename(target_state_dir)
        except Exception:
            if backup_prev.exists() and not target_state_dir.exists():
                backup_prev.rename(target_state_dir)
            raise
        if backup_prev.exists():
            shutil.rmtree(backup_prev, ignore_errors=True)
        return {"restored_to": str(target_state_dir)}
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _interactive_loop(rt: ProductionRuntime) -> int:
    print(f"SoSo Build {version.BUILD_VERSION} ({version.PRODUCTION_REVISION}) interactive shell. Type 'help' or 'quit'.")
    while True:
        try:
            line = input("soso-44.9> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line in ("quit", "exit"):
            return 0
        if line == "help":
            print("Commands: status | doctor | journal | provider | read <BIG49|SMALL49> <addr> | observe <text> | quit")
            continue
        if line == "status":
            print(json.dumps(rt.status(), indent=2, sort_keys=True))
        elif line == "doctor":
            print(json.dumps(rt.doctor(), indent=2, sort_keys=True))
        elif line == "journal":
            ok, entries, why = rt.verify_journal()
            print(json.dumps({"valid": ok, "entries": len(entries), "reason": why}, indent=2))
        elif line == "provider":
            print(json.dumps(rt.provider_status(), indent=2))
        elif line.startswith("read "):
            parts = line.split()
            if len(parts) == 3 and parts[2].isdigit():
                print(json.dumps(rt.read_memory(parts[1], int(parts[2])), indent=2))
            else:
                print("Usage: read <BIG49|SMALL49> <addr>")
        elif line.startswith("observe "):
            print(json.dumps(rt.observe_linguistic("operator", line[len("observe "):].strip()), indent=2))
        else:
            res = rt.execute_task(
                task_id=f"repl-{int(time.time() * 1000)}",
                payload={"version": "42.0-task/1", "operation": "select_discriminator", "candidates": {"H1": {"z": line}}, "observed": {}},
            )
            print(json.dumps(res, indent=2, sort_keys=True))


def _emit(obj: Any, as_json: bool) -> None:
    print(json.dumps(obj, indent=2, sort_keys=True))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="build44_9", description="SoSo Build 44.9 Production Runtime")
    sub = ap.add_subparsers(dest="command")
    all_cmds = (
        "help", "version", "init", "status", "doctor", "registry", "demo", "run",
        "interactive", "memory", "journal", "mission", "provider", "verify",
        "selftest", "export", "backup", "restore", "shutdown",
        "census", "profile-validate", "selector-run", "opposition-run", "gtml-check", "learn-ablation",
    )
    parsers: dict[str, argparse.ArgumentParser] = {}
    for cmd in all_cmds:
        p = sub.add_parser(cmd)
        p.add_argument("--json", action="store_true", dest="as_json")
        p.add_argument("--state-dir", type=Path, default=None)
        p.add_argument("--disposable", action="store_true")
        p.add_argument("--mode", choices=SUPPORTED_RUNTIME_MODES, default="dev")
        p.add_argument("--provider-mode", choices=SUPPORTED_PROVIDER_MODES, default="offline_deterministic")
        p.add_argument("--replay-path", type=Path, default=None)
        parsers[cmd] = p

    parsers["run"].add_argument("request", type=Path)
    parsers["memory"].add_argument("action", choices=("map", "write", "read"), default="map", nargs="?")
    parsers["memory"].add_argument("--family", default="SMALL49")
    parsers["memory"].add_argument("--address", type=int, default=0)
    parsers["memory"].add_argument("--payload-json", default="{}")
    parsers["export"].add_argument("--out", type=Path, required=True)
    parsers["backup"].add_argument("--out", type=Path, required=True)
    parsers["restore"].add_argument("--archive", type=Path, required=True)
    parsers["gtml-check"].add_argument("--text", default='@INVESTIGATE SID:inv-cli "Verify bearing thermal drift"\n:EPISTEMIC HYPOTHESIZED\n:SOURCE SRCID:cli-1\n')
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    cmd = args.command or "help"

    if cmd == "help":
        ap.print_help()
        return 0
    if cmd == "version":
        _emit({
            "build_version": version.BUILD_VERSION,
            "package_version": version.PACKAGE_VERSION,
            "production_revision": version.PRODUCTION_REVISION,
            "authority": version.AUTHORITY,
            "slots": version.TOTAL_FUNCTIONAL_SLOTS,
            "memory_addresses": version.TOTAL_MEMORY_ADDRESSES,
        }, args.as_json)
        return 0
    if cmd == "registry":
        _emit(standalone.function_registry(), args.as_json)
        return 0
    if cmd == "demo":
        _emit(standalone.demo(), args.as_json)
        return 0
    if cmd in ("verify", "selftest"):
        import verify_build44_9
        return verify_build44_9.main()
    if cmd == "backup":
        sd = args.state_dir or default_state_dir()
        _emit(backup_state(sd, args.out), args.as_json)
        return 0
    if cmd == "restore":
        sd = args.state_dir or default_state_dir()
        _emit(restore_state(args.archive, sd), args.as_json)
        return 0

    if args.disposable:
        state_dir = Path(tempfile.mkdtemp(prefix="soso_b449_disp_"))
    else:
        state_dir = args.state_dir or default_state_dir()

    with ProductionRuntime.open(
        state_dir=state_dir,
        disposable=args.disposable,
        mode=args.mode,
        provider_mode=args.provider_mode,
        replay_path=args.replay_path,
    ) as rt:
        if cmd in ("init", "status"):
            _emit(rt.status(), args.as_json)
            return 0
        if cmd == "doctor":
            doc = rt.doctor()
            _emit(doc, args.as_json)
            return 0 if doc["ok"] else 1
        if cmd == "provider":
            st = rt.provider_status()
            _emit(st, args.as_json)
            return 2 if st["status"] in ("LIVE_MODEL_NOT_AVAILABLE", "CONFIGURED_NOT_VERIFIED") else 0
        if cmd == "mission":
            _emit({
                "mission_id": rt._mission_id,
                "contract_sha256": rt.contract.contract_sha256,
                "revision": rt.contract.revision,
                "authority": rt.contract.authority,
                "strict_mode": rt.contract.strict_mode,
            }, args.as_json)
            return 0
        if cmd == "journal":
            ok, entries, why = rt.verify_journal()
            _emit({"valid": ok, "reason": why, "entries": entries}, args.as_json)
            return 0 if ok else 1
        if cmd == "memory":
            if args.action == "map":
                _emit({"total": version.TOTAL_MEMORY_ADDRESSES, "regions": MEMORY_ADDRESS_MAP}, args.as_json)
                return 0
            if args.action == "write":
                _emit(rt.write_memory(args.family, args.address, json.loads(args.payload_json)), args.as_json)
                return 0
            _emit(rt.read_memory(args.family, args.address), args.as_json)
            return 0
        if cmd == "run":
            raw = args.request.read_text(encoding="utf-8")
            req = json.loads(raw)
            res = rt.execute_task(task_id=f"cli-{int(time.time() * 1000)}", payload=req)
            _emit(res, args.as_json)
            return 0
        if cmd == "export":
            _emit(rt.export_evidence(args.out), args.as_json)
            return 0
        if cmd == "shutdown":
            _emit({"shutdown": "CLEAN", "state_dir": str(rt.state_dir)}, args.as_json)
            return 0
        if cmd == "interactive":
            return _interactive_loop(rt)
        if cmd == "census":
            _emit(rt.functional_census(), args.as_json)
            return 0
        if cmd == "profile-validate":
            _emit(rt.validate_and_activate_profile(), args.as_json)
            return 0
        if cmd == "selector-run":
            demo_cand = PrecedentCandidate(
                record_id="prec:cli-demo:1",
                address=1280,
                bucket="association",
                owner="system",
                revision=1,
                expected_revision=1,
                scope="diagnostics",
                provenance={"origin": "verified_log", "verified": True},
                subject="pump_bearing",
                mechanism="thermal_wear",
                payload={"procedure_hint": "inspect_lubrication_first"},
                source_id="src:prior-case-1",
                derived_from_case_id="case-prior-1",
            )
            _emit(rt.run_memory_selector([demo_cand], case_id="case-cli-current"), args.as_json)
            return 0
        if cmd == "opposition-run":
            h1 = HypothesisRecord("H1", "Thermal wear on bearing", "U07", supporting_evidence_ids=["E1"], contradicting_evidence_ids=["E2"])
            h2 = HypothesisRecord("H2", "Shaft misalignment", "U07", supporting_evidence_ids=["E1"])
            evs = [
                {"evidence_id": "E1", "kind": "OBSERVATION", "discriminating": False},
                {"evidence_id": "E2", "kind": "OBSERVATION", "discriminating": False},
            ]
            _emit(rt.run_opposition_check(case_id="case-opp-cli", hypotheses=[h1, h2], evidence_records=evs), args.as_json)
            return 0
        if cmd == "gtml-check":
            _emit(rt.run_gtml_check(args.text), args.as_json)
            return 0
        if cmd == "learn-ablation":
            rt.procedural_learning.admit_experience(
                source_case_id="train-case-1",
                subject="pump_bearing",
                scope="diagnostics",
                mechanism="thermal_wear",
                procedure_hint="inspect_lubrication_first",
                independent_outcome_passed=True,
                source_specific_answer="pump_42_failed",
            )
            task = NeutralTask(
                task_id="eval-task-1",
                subject="pump_bearing",
                scope="diagnostics",
                mechanism="thermal_wear",
                observations={"temp_c": 94},
                expected_action="check_lubrication",
                correct_procedure_hint="inspect_lubrication_first",
            )
            _emit(rt.run_procedural_ablation(task), args.as_json)
            return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
