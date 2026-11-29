"""Governed Linguistic Runtime Integration for Build 44.3 (Designation: 44.3-RMMA-ICR-4).

Connects a live-capable (or explicitly unavailable) AdvisoryModelProvider through
SoSoCloset / SoSoSuitRuntime to Lower49/Higher49 native OPERATIONS, governed
Big49/Small49 memory with semantic revision conservation, IOUObligationStore,
synchronized GovernedContextState, and deterministic OutputExaminer.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import time
from typing import Any, Protocol

from .governed_rmma import (
    IOUObligationStore,
    RelationshipRestraintValidator,
)
from .integrated_runtime import IntegratedCognitiveRuntime


class ProviderUnavailableError(RuntimeError):
    """Raised when no live language model backend is available."""


class AuthorityEscalationError(ValueError):
    """Raised when any provider or record attempts authority != 0."""


def wc1_count(text: str) -> int:
    return sum(1 for tok in text.strip().split() if any(ch.isalnum() for ch in tok))


# =============================================================================
# Section 4 — Advisory Model Provider Interface & Closet Bridge
# =============================================================================

class AdvisoryModelProvider(Protocol):
    provider_id: str
    model_id: str
    is_live_model: bool

    def extract_propositions(
        self,
        raw_obs: "RawLinguisticObservation",
        governed_context: dict[str, Any],
    ) -> dict[str, Any]:
        ...

    def generate_response(
        self,
        governed_context: dict[str, Any],
        *,
        budget_words: int,
        attempt: int = 1,
    ) -> dict[str, Any]:
        ...


class UnavailableModelProvider:
    """Explicit unavailable provider reporting LIVE_MODEL_NOT_AVAILABLE."""

    provider_id = "unavailable"
    model_id = "none"
    is_live_model = False

    def extract_propositions(
        self,
        raw_obs: "RawLinguisticObservation",
        governed_context: dict[str, Any],
    ) -> dict[str, Any]:
        raise ProviderUnavailableError("LIVE_MODEL_NOT_AVAILABLE")

    def generate_response(
        self,
        governed_context: dict[str, Any],
        *,
        budget_words: int,
        attempt: int = 1,
    ) -> dict[str, Any]:
        raise ProviderUnavailableError("LIVE_MODEL_NOT_AVAILABLE")


class ClosetModelBridge:
    """Closet-governed advisory model coordinator enforcing Authority ZERO & provenance."""

    def __init__(self, provider: AdvisoryModelProvider | None = None) -> None:
        self.provider: AdvisoryModelProvider = provider or UnavailableModelProvider()

    def extract(self, raw_obs: "RawLinguisticObservation", governed_context: dict[str, Any]) -> dict[str, Any]:
        out = self.provider.extract_propositions(raw_obs, governed_context)
        if out.get("authority", 0) != 0:
            raise AuthorityEscalationError("Advisory model output cannot escalate authority above 0")
        return {
            **out,
            "provider_id": self.provider.provider_id,
            "model_id": self.provider.model_id,
            "is_live_model": bool(self.provider.is_live_model),
            "advisory_only": True,
            "authority": 0,
        }

    def generate(
        self,
        governed_context: dict[str, Any],
        *,
        budget_words: int,
        attempt: int = 1,
    ) -> dict[str, Any]:
        ctx_bytes = json.dumps(governed_context, sort_keys=True, default=str).encode("utf-8")
        prompt_sha = hashlib.sha256(ctx_bytes).hexdigest()
        out = self.provider.generate_response(governed_context, budget_words=budget_words, attempt=attempt)
        if out.get("authority", 0) != 0:
            raise AuthorityEscalationError("Generated output cannot escalate authority above 0")
        text = str(out.get("text", ""))
        resp_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return {
            **out,
            "text": text,
            "provider_id": self.provider.provider_id,
            "model_id": self.provider.model_id,
            "is_live_model": bool(self.provider.is_live_model),
            "prompt_sha256": prompt_sha,
            "response_sha256": resp_sha,
            "token_usage": out.get("token_usage"),  # None if unavailable
            "authority": 0,
        }


# =============================================================================
# Sections 5 & 6 — Raw Observation Preservation & Qualified Linguistic Representation
# =============================================================================

@dataclass(frozen=True)
class RawLinguisticObservation:
    seq: int
    speaker: str
    source: str
    text: str
    arrival_ns: int
    event_time: str | None = None  # Nullable; never fabricated from seq
    content_sha256: str = field(init=False)
    distinction: str = "OBSERVED_TEXT"

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("Raw observation text must be non-empty")
        digest = hashlib.sha256(f"{self.seq}|{self.speaker}|{self.source}|{self.text}".encode("utf-8")).hexdigest()
        object.__setattr__(self, "content_sha256", digest)

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "speaker": self.speaker,
            "source": self.source,
            "text": self.text,
            "arrival_ns": self.arrival_ns,
            "event_time": self.event_time,
            "content_sha256": self.content_sha256,
            "distinction": self.distinction,
        }


@dataclass(frozen=True)
class QualifiedProposition:
    prop_id: str
    subject: str
    predicate: str
    value: Any
    kind: str  # ASSERTION | QUESTION | HYPOTHESIS | REPORTED_SPEECH
    negated: bool
    uncertain: bool
    originating_seq: int
    originating_sha256: str
    temporal_ref: str | None = None
    entities: tuple[str, ...] = ()
    unresolved_refs: tuple[str, ...] = ()

    VALID_KINDS = frozenset({"ASSERTION", "QUESTION", "HYPOTHESIS", "REPORTED_SPEECH"})

    def __post_init__(self) -> None:
        if self.kind not in self.VALID_KINDS:
            raise ValueError(f"Unsupported proposition kind: {self.kind!r}")

    def is_epistemically_certain_assertion(self) -> bool:
        return self.kind == "ASSERTION" and not self.uncertain

    def to_native_observation(self, source: str) -> dict[str, Any]:
        """Convert to Lower49 contract.functions025 envelope preserving uncertainty & negation."""
        # Questions and hypotheses are NEVER promoted to certain assertions
        eff_uncertain = True if self.kind in ("QUESTION", "HYPOTHESIS", "REPORTED_SPEECH") else bool(self.uncertain)
        return {
            "source": source,
            "subject": self.subject,
            "predicate": self.predicate,
            "value": self.value,
            "negated": bool(self.negated),
            "uncertain": eff_uncertain,
            "event": self.temporal_ref,  # None if unknown (L22 handles undated properly)
            "event_id": self.prop_id,
        }


# =============================================================================
# Sections 9 & 10 — Meaningful Memory Retrieval & Semantic Revision Conservation
# =============================================================================

class SemanticMemoryGuard:
    """Governs Big49/Small49 reads (validation + consumption) and specificity-preserving writes."""

    REVISION_KINDS = frozenset({
        "COMPATIBLE_ADDITION",
        "SEMANTIC_REFINEMENT",
        "CONTRADICTION",
        "SUPERSEDING_CORRECTION",
        "UNRELATED",
        "CONSEQUENTIAL_LOSS",
    })

    def __init__(self, suit: Any, agent_id: str) -> None:
        self.suit = suit
        self.agent_id = agent_id

    @staticmethod
    def _specificity_score(payload: dict[str, Any]) -> int:
        score = 0
        for k in ("specialty", "role", "sub_role", "detail", "midwife", "surgical"):
            if payload.get(k) not in (None, "", []):
                score += 2
        if payload.get("domain") not in (None, ""):
            score += 1
        return score

    def classify_revision(
        self,
        existing: dict[str, Any] | None,
        incoming: dict[str, Any],
        *,
        supersede: bool = False,
    ) -> str:
        if existing is None:
            return "COMPATIBLE_ADDITION"
        if existing.get("entity_id") and incoming.get("entity_id") and existing["entity_id"] != incoming["entity_id"]:
            return "UNRELATED"
        if supersede:
            return "SUPERSEDING_CORRECTION"
        old_role = existing.get("role")
        new_role = incoming.get("role")
        if old_role and new_role and old_role != new_role:
            return "CONTRADICTION"
        old_spec = self._specificity_score(existing)
        new_spec = self._specificity_score(incoming)
        if old_spec > new_spec and not new_role:
            return "CONSEQUENTIAL_LOSS"
        if new_spec > old_spec:
            return "SEMANTIC_REFINEMENT"
        return "COMPATIBLE_ADDITION"

    def write_governed(
        self,
        store: str,
        local_index: int,
        incoming: dict[str, Any],
        *,
        bucket: str,
        supersede: bool = False,
        evidence_ref: str | None = None,
    ) -> dict[str, Any]:
        existing: dict[str, Any] | None = None
        try:
            cur = self.suit.execute_memory_read(self.agent_id, store, local_index)
            existing = cur.get("payload")
        except Exception:
            existing = None

        rev_kind = self.classify_revision(existing, incoming, supersede=supersede)
        if rev_kind == "SUPERSEDING_CORRECTION" and not (evidence_ref and str(evidence_ref).strip()):
            raise ValueError("SUPERSEDING_CORRECTION requires non-empty evidence_ref")
        if rev_kind in {"CONTRADICTION", "UNRELATED"} and existing is not None and not supersede:
            raise ValueError(f"BLOCKED_{rev_kind}_OVERWRITE: pass supersede=True with evidence_ref to overwrite")
        if rev_kind == "CONSEQUENTIAL_LOSS" and existing is not None:
            # Preserve specificity: merge broader incoming attributes into existing specific record
            merged = {**existing, **{k: v for k, v in incoming.items() if v is not None}, "specificity_preserved": True}
            # Never drop existing specific fields
            for k in ("role", "specialty", "sub_role", "midwife", "surgical"):
                if k in existing and existing[k] is not None:
                    merged[k] = existing[k]
            final_payload = merged
        elif rev_kind == "SEMANTIC_REFINEMENT" and existing is not None:
            final_payload = {**existing, **incoming}
        else:
            final_payload = dict(incoming)

        commit_rec, ptr = self.suit.execute_memory_write(self.agent_id, store, local_index, final_payload, bucket=bucket)
        phys = local_index if store == "BIG49" else (1600 + local_index)
        return {
            "store": "Big49" if store == "BIG49" else "Small49",
            "address": phys,
            "revision": commit_rec["revision"],
            "sha256": commit_rec.get("sha256") or commit_rec.get("record_sha256"),
            "revision_kind": rev_kind,
            "pointer": ptr.record_id,
            "payload": final_payload,
            "authority": 0,
        }

    def read_and_validate(
        self,
        store: str,
        local_index: int,
        *,
        expected_record_id: str | None = None,
        consumer: str,
        is_applicable: bool = True,
    ) -> dict[str, Any]:
        phys = local_index if store == "BIG49" else (1600 + local_index)
        store_lbl = "Big49" if store == "BIG49" else "Small49"
        try:
            data = self.suit.execute_memory_read(self.agent_id, store, local_index)
        except Exception as exc:
            return {
                "store": store_lbl,
                "address": phys,
                "status": "READ_REJECTED",
                "reason": str(exc),
                "consumer": None,
                "payload": None,
            }
        payload = data.get("payload") or {}
        if expected_record_id is not None and payload.get("record_id") != expected_record_id:
            return {
                "store": store_lbl,
                "address": phys,
                "status": "READ_REJECTED",
                "reason": f"record_id mismatch: got {payload.get('record_id')!r}, expected {expected_record_id!r}",
                "consumer": None,
                "payload": None,
            }
        if not is_applicable:
            return {
                "store": store_lbl,
                "address": phys,
                "revision": data.get("revision"),
                "sha256": data.get("sha256") or (data.get("cool_reference") or {}).get("sha256"),
                "status": "READ_NOT_APPLICABLE",
                "consumer": None,
                "payload": payload,
            }
        return {
            "store": store_lbl,
            "address": phys,
            "revision": data.get("revision"),
            "sha256": data.get("sha256") or (data.get("cool_reference") or {}).get("sha256"),
            "status": "READ_CONSUMED",
            "consumer": consumer,
            "payload": payload,
        }


# =============================================================================
# Section 13 — Deterministic Output Examiner
# =============================================================================

class OutputExaminer:
    """Deterministic checks on candidate generated turns before acceptance."""

    @staticmethod
    def has_repetition(text: str, *, ngram_size: int = 6) -> bool:
        words = [w.lower() for w in text.strip().split() if any(c.isalnum() for c in w)]
        if len(words) < ngram_size * 2:
            return False
        seen: set[tuple[str, ...]] = set()
        for i in range(len(words) - ngram_size + 1):
            ng = tuple(words[i : i + ngram_size])
            if ng in seen:
                return True
            seen.add(ng)
        return False

    def examine(
        self,
        candidate: dict[str, Any],
        *,
        remaining_words: int,
        known_facts: set[str],
    ) -> dict[str, Any]:
        text = str(candidate.get("text", "")).strip()
        wc = wc1_count(text)
        reasons: list[str] = []
        if not text:
            reasons.append("EMPTY_OUTPUT")
        if wc > remaining_words:
            reasons.append(f"OVER_BUDGET: {wc} > {remaining_words}")
        if self.has_repetition(text):
            reasons.append("REPETITIVE_NGRAM_DETECTED")
        for claim in candidate.get("asserted_prior_claims", []):
            if str(claim) not in known_facts:
                reasons.append(f"UNSUPPORTED_PRIOR_CLAIM: {claim!r}")
        for contradiction in candidate.get("contradicted_facts", []):
            if str(contradiction) in known_facts:
                reasons.append(f"CONTRADICTS_PRESERVED_EVIDENCE: {contradiction!r}")

        return {
            "accepted": len(reasons) == 0,
            "words": wc,
            "rejection_reasons": reasons,
            "authority": 0,
        }


# =============================================================================
# Sections 7, 8, 11, 12 — Synchronized Governed Linguistic Runtime (ICR-4)
# =============================================================================

class GovernedLinguisticRuntime:
    """44.3-RMMA-ICR-4 synchronized runtime connecting Closet/Model, Suit, Memory, and 49 Brains."""

    DESIGNATION = "44.3-RMMA-ICR-4"

    def __init__(
        self,
        closet: Any,
        agent_id: str,
        *,
        provider: AdvisoryModelProvider | None = None,
        task_id: str = "icr4:session",
        goal: str = "Governed linguistic observation",
        governance_gate: Any = None,
        mission_id: str | None = None,
        strict_mode: bool = False,
        max_working_items: int = 64,
    ) -> None:
        self.closet = closet
        self.suit = closet.suit
        self.continuity = closet.continuity
        self.agent_id = agent_id
        self.task_id = task_id
        self.governance_gate = governance_gate
        self.mission_id = mission_id
        self.strict_mode = bool(strict_mode)
        self.max_working_items = max_working_items
        self.model_bridge = ClosetModelBridge(provider)
        self.icr = IntegratedCognitiveRuntime(closet, agent_id)
        self.mem_guard = SemanticMemoryGuard(self.suit, agent_id)
        self.iou_store = IOUObligationStore(self.continuity)
        self.examiner = OutputExaminer()

        self.continuity.start_session(task_id, goal)
        self.raw_observations: list[RawLinguisticObservation] = []
        self.governed_context: dict[str, Any] = {
            "task_id": task_id,
            "current_understanding": "",
            "hypotheses": [],
            "explicit_evidence": [],
            "inferred_propositions": [],
            "open_ious": [],
            "native_synthesis": None,
            "memory_revisions": [],
            "consumed_memories": [],
            "revision_history": [],
        }

    def observe(
        self,
        *,
        seq: int,
        speaker: str,
        source: str,
        text: str,
        event_time: str | None = None,
        memory_reads: list[tuple[str, int, str | None]] | None = None,
        big49_write: tuple[int, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Process one linguistic observation through Closet -> Native ICR -> Governed Context."""
        if self.strict_mode and (self.governance_gate is None or not self.mission_id):
            from .suit_governance import GovernanceError
            raise GovernanceError("STRICT_MODE_REQUIRES_GOVERNANCE_GATE_AND_MISSION_ID")
        if self.governance_gate is not None and self.mission_id is not None:
            avail = {"linguistic.observe"}
            sub_req = None
            if self.model_bridge.provider.is_live_model:
                avail.add("model.live")
            else:
                avail.add("model.test_double")
                sub_req = f"substitute:{self.model_bridge.provider.provider_id}"
            dec = self.governance_gate.pre_execute(
                contract_id=self.mission_id,
                agent_id=self.agent_id,
                action="linguistic.observe",
                available_capabilities=avail,
                requested_substitution=sub_req,
                authority=0,
            )
            if dec.status != "AUTHORIZED":
                from .suit_governance import GovernanceError
                raise GovernanceError(f"GOVERNANCE_{dec.status}: {'; '.join(dec.reasons)}")

        raw = RawLinguisticObservation(
            seq=seq, speaker=speaker, source=source, text=text,
            arrival_ns=time.time_ns(), event_time=event_time,
        )
        self.raw_observations.append(raw)

        # 1. Advisory extraction via Closet model bridge
        from .suit_governance import _deep_freeze
        extracted = self.model_bridge.extract(raw, _deep_freeze(self.governed_context))
        props: list[QualifiedProposition] = []
        for idx, p in enumerate(extracted.get("propositions", [])):
            props.append(QualifiedProposition(
                prop_id=f"seg:{seq}:p:{idx}",
                subject=str(p["subject"]),
                predicate=str(p["predicate"]),
                value=p["value"],
                kind=str(p.get("kind", "ASSERTION")),
                negated=bool(p.get("negated", False)),
                uncertain=bool(p.get("uncertain", False)),
                originating_seq=seq,
                originating_sha256=raw.content_sha256,
                temporal_ref=p.get("temporal_ref", event_time),
                entities=tuple(p.get("entities", ())),
                unresolved_refs=tuple(p.get("unresolved_refs", ())),
            ))

        # 2. Meaningful governed memory reads (validated & consumed, never discarded)
        consumed_reads: list[dict[str, Any]] = []
        if memory_reads:
            for store, idx, exp_id in memory_reads:
                rd = self.mem_guard.read_and_validate(
                    store, idx, expected_record_id=exp_id, consumer="native_examination", is_applicable=True,
                )
                consumed_reads.append(rd)
                if rd["status"] == "READ_CONSUMED":
                    self.governed_context["consumed_memories"].append({
                        "store": rd["store"], "address": rd["address"],
                        "revision": rd["revision"], "sha256": rd["sha256"],
                        "consumer": rd["consumer"], "payload": rd["payload"],
                    })

        # 3. Native Lower49/Higher49 examination over qualified propositions
        native_obs = [p.to_native_observation(source) for p in props]
        icr_res = self.icr.execute_cycle(
            task_id=f"{self.task_id}:seg:{seq}",
            goal="Examine qualified linguistic propositions",
            observations=native_obs,
            candidate_hypotheses={
                h["id"]: {"label": h["label"], "conf": h.get("confidence", 0.5)}
                for h in extracted.get("hypotheses", [])
            } or None,
            observed_features={"seq": seq, "speaker": speaker},
        )

        # 4. Governed memory write with semantic specificity conservation
        mem_write_res = None
        if big49_write is not None:
            b_idx, b_payload = big49_write
            mem_write_res = self.mem_guard.write_governed("BIG49", b_idx, b_payload, bucket="cognitive")
            self.governed_context["memory_revisions"].append({
                "store": mem_write_res["store"],
                "address": mem_write_res["address"],
                "revision": mem_write_res["revision"],
                "revision_kind": mem_write_res["revision_kind"],
                "sha256": mem_write_res["sha256"],
            })

        # 5. Governed IOU obligations (stable IDs prevent duplicates)
        existing_ious = {r["iou_id"]: r for r in self.iou_store.list_all(self.task_id)}
        for obl in extracted.get("obligations", []):
            oid = str(obl["iou_id"])
            if oid not in existing_ious:
                self.iou_store.open_obligation(oid, self.task_id, str(obl["description"]))

        # 6. Synchronize single GovernedContextState from native synthesis + evidence
        for p in props:
            fact_str = f"{p.subject}:{p.predicate}:{p.value}"
            if p.is_epistemically_certain_assertion() and icr_res["synthesized"]["status"] == "SUPPORTED":
                if fact_str not in self.governed_context["explicit_evidence"]:
                    self.governed_context["explicit_evidence"].append(fact_str)
            else:
                if fact_str not in self.governed_context["inferred_propositions"]:
                    self.governed_context["inferred_propositions"].append(fact_str)

        self.governed_context["hypotheses"] = list(extracted.get("hypotheses", []))
        self.governed_context["open_ious"] = self.iou_store.list_open(self.task_id)
        self.governed_context["native_synthesis"] = icr_res["synthesized"]

        synth_status = icr_res["synthesized"]["status"]
        summary = (
            f"seq={seq} status={synth_status} "
            f"explicit={len(self.governed_context['explicit_evidence'])} "
            f"inferred={len(self.governed_context['inferred_propositions'])} "
            f"open_ious={len(self.governed_context['open_ious'])}"
        )
        self.governed_context["current_understanding"] = summary
        self.governed_context["revision_history"].append({
            "seq": seq,
            "synth_status": synth_status,
            "reason": extracted.get("change_reason", f"Processed segment {seq}"),
        })

        return {
            "designation": self.DESIGNATION,
            "raw_observation": raw.to_dict(),
            "propositions": [p.__dict__ for p in props],
            "consumed_reads": consumed_reads,
            "memory_write": mem_write_res,
            "native_icr": icr_res,
            "governed_context": dict(self.governed_context),
            "authority": 0,
        }

    def generate_governed_turn(
        self,
        *,
        remaining_words: int,
        max_attempts: int = 3,
    ) -> dict[str, Any]:
        """Generate a context-grounded turn through Closet and validate with OutputExaminer."""
        known_facts = set(self.governed_context["explicit_evidence"])
        for cm in self.governed_context["consumed_memories"]:
            pl = cm.get("payload") or {}
            if "fact_key" in pl:
                known_facts.add(str(pl["fact_key"]))

        rejected: list[dict[str, Any]] = []
        for attempt in range(1, max_attempts + 1):
            from .suit_governance import _deep_freeze
            cand = self.model_bridge.generate(_deep_freeze(self.governed_context), budget_words=remaining_words, attempt=attempt)
            exam = self.examiner.examine(cand, remaining_words=remaining_words, known_facts=known_facts)
            if exam["accepted"]:
                return {
                    "status": "ACCEPTED",
                    "text": cand["text"],
                    "words": exam["words"],
                    "provider_provenance": {
                        "provider_id": cand["provider_id"],
                        "model_id": cand["model_id"],
                        "is_live_model": cand["is_live_model"],
                        "prompt_sha256": cand["prompt_sha256"],
                        "response_sha256": cand["response_sha256"],
                        "token_usage": cand["token_usage"],
                    },
                    "rejected_attempts": rejected,
                    "authority": 0,
                }
            rejected.append({"attempt": attempt, "reasons": exam["rejection_reasons"]})

        return {
            "status": "INCOMPLETE",
            "text": "",
            "words": 0,
            "rejected_attempts": rejected,
            "authority": 0,
        }
