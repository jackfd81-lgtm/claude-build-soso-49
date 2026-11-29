"""Versioned Memory Selector (selector-config/1.0) for Build 44.9.

Implements the L33 -> U32 -> U13 memory selection, audit, delivery, consumption,
and decision-effect pipeline recovered from Alternative Mapping Study.md (§K)
and Build 44.1 Cognitive Connection & Memory Architecture.

Architectural invariants preserved:
- Big49 association addresses (1280..1599, capacity 320, 512c) are a preferred
  retrieval region, NOT permanent ownership.
- Total 2,208 addresses across 12 buckets and AUTH:0 boundaries remain untouched.
- Selection, audit, delivery, consumption, and decision effect are tracked as
  five distinct stages (read success != consumed).
- Stale, misleading, unauthorized, unrelated, and circular precedents are
  rejected with the exact failing audit step and reason preserved.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

SELECTOR_SCHEMA_VERSION = "selector-config/1.0"

BIG49_ASSOCIATION_START = 1280
BIG49_ASSOCIATION_END = 1599
TOTAL_MEMORY_ADDRESSES = 2208

ALLOWED_SELECTOR_MODES = (
    "record_ids",
    "address_interval",
    "case_record_set",
    "record_type",
    "source_or_relationship_class",
    "authorized_index_query",
)

ORDERED_AUDIT_STEPS = (
    "suit_grant",
    "owner",
    "record_id",
    "exact_revision",
    "scope",
    "provenance",
    "applicability",
    "source_independence",
)

DELIVER_POLICIES = ("withhold_unapproved", "audit_only")

_TOP_LEVEL_KEYS = frozenset({
    "schema_version",
    "config_id",
    "revision",
    "enabled",
    "digest",
    "selector",
})

_SELECTOR_KEYS = frozenset({
    "source_slot",
    "audit_slot",
    "consumer_slot",
    "preferred_bucket",
    "memory_selector",
    "max_candidates",
    "applicability",
    "deliver_policy",
    "tags",
    "audit_steps",
})


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _digest(payload: dict[str, Any]) -> str:
    body = {k: v for k, v in payload.items() if k != "digest"}
    return hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class PrecedentCandidate:
    """Candidate memory record submitted by L33 for U32 audit."""

    record_id: str
    address: int
    bucket: str
    owner: str
    revision: int
    expected_revision: int
    scope: str
    provenance: dict[str, Any]
    subject: str
    mechanism: str
    payload: dict[str, Any]
    source_id: str
    derived_from_case_id: str | None = None
    authorized_grants: tuple[str, ...] = ("memory.read",)
    stale: bool = False
    misleading: bool = False
    tags: tuple[str, ...] = ("PRECEDENT", "DERIVED_ASSOC")

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "address": self.address,
            "bucket": self.bucket,
            "owner": self.owner,
            "revision": self.revision,
            "expected_revision": self.expected_revision,
            "scope": self.scope,
            "provenance": dict(self.provenance),
            "subject": self.subject,
            "mechanism": self.mechanism,
            "payload": dict(self.payload),
            "source_id": self.source_id,
            "derived_from_case_id": self.derived_from_case_id,
            "authorized_grants": list(self.authorized_grants),
            "stale": self.stale,
            "misleading": self.misleading,
            "tags": list(self.tags),
        }


@dataclass(frozen=True)
class SelectorConfig:
    """Versioned, digested selector-config/1.0 configuration record."""

    config_id: str
    revision: int
    enabled: bool
    source_slot: str = "L33"
    audit_slot: str = "U32"
    consumer_slot: str = "U13"
    preferred_bucket: str = "association"
    memory_selector: dict[str, Any] = field(
        default_factory=lambda: {
            "address_interval": {
                "start": BIG49_ASSOCIATION_START,
                "end": BIG49_ASSOCIATION_END,
            }
        }
    )
    max_candidates: int = 5
    applicability: dict[str, bool] = field(
        default_factory=lambda: {
            "subject_match": True,
            "scope_match": True,
            "mechanism_match": True,
        }
    )
    deliver_policy: str = "withhold_unapproved"
    tags: tuple[str, ...] = ("PRECEDENT", "DERIVED_ASSOC")
    audit_steps: tuple[str, ...] = ORDERED_AUDIT_STEPS
    schema_version: str = SELECTOR_SCHEMA_VERSION
    digest: str = ""

    def __post_init__(self) -> None:
        self._validate()
        computed = _digest(self._raw_dict(include_digest=False))
        if not self.digest:
            object.__setattr__(self, "digest", computed)
        elif self.digest != computed:
            raise ValueError(
                f"selector-config digest mismatch: expected {computed}, got {self.digest}"
            )

    def _validate(self) -> None:
        if self.schema_version != SELECTOR_SCHEMA_VERSION:
            raise ValueError(f"Unsupported schema_version: {self.schema_version}")
        if not isinstance(self.config_id, str) or not self.config_id.strip():
            raise ValueError("config_id must be a non-empty string")
        if not isinstance(self.revision, int) or self.revision < 1:
            raise ValueError("revision must be an integer >= 1")
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled must be a boolean")
        if not isinstance(self.max_candidates, int) or not (1 <= self.max_candidates <= 32):
            raise ValueError("max_candidates must be between 1 and 32")
        if self.deliver_policy not in DELIVER_POLICIES:
            raise ValueError(f"Unknown deliver_policy: {self.deliver_policy}")
        if not isinstance(self.memory_selector, dict) or len(self.memory_selector) != 1:
            raise ValueError(
                "memory_selector must specify exactly one bounded selector mode"
            )
        mode = next(iter(self.memory_selector.keys()))
        if mode not in ALLOWED_SELECTOR_MODES:
            raise ValueError(f"Unsupported memory_selector mode: {mode}")
        if mode == "address_interval":
            interval = self.memory_selector["address_interval"]
            if not isinstance(interval, dict):
                raise ValueError("address_interval must be an object with start/end")
            start = interval.get("start")
            end = interval.get("end")
            if (
                not isinstance(start, int)
                or not isinstance(end, int)
                or start < 0
                or end >= TOTAL_MEMORY_ADDRESSES
                or start > end
            ):
                raise ValueError(
                    f"Invalid address_interval [{start}, {end}] outside 0..{TOTAL_MEMORY_ADDRESSES - 1}"
                )
        for req_key in ("subject_match", "scope_match", "mechanism_match"):
            if req_key not in self.applicability or not isinstance(
                self.applicability[req_key], bool
            ):
                raise ValueError(
                    f"applicability.{req_key} must be a boolean"
                )
        if tuple(self.audit_steps) != ORDERED_AUDIT_STEPS:
            raise ValueError(
                f"audit_steps must match ordered steps {ORDERED_AUDIT_STEPS}"
            )

    def _raw_dict(self, include_digest: bool = True) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema_version": self.schema_version,
            "config_id": self.config_id,
            "revision": self.revision,
            "enabled": self.enabled,
            "selector": {
                "source_slot": self.source_slot,
                "audit_slot": self.audit_slot,
                "consumer_slot": self.consumer_slot,
                "preferred_bucket": self.preferred_bucket,
                "memory_selector": self.memory_selector,
                "max_candidates": self.max_candidates,
                "applicability": dict(self.applicability),
                "deliver_policy": self.deliver_policy,
                "tags": list(self.tags),
                "audit_steps": list(self.audit_steps),
            },
        }
        if include_digest:
            out["digest"] = self.digest
        return out

    def to_dict(self) -> dict[str, Any]:
        return self._raw_dict(include_digest=True)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SelectorConfig":
        if not isinstance(data, dict):
            raise ValueError("selector-config payload must be a JSON object")
        unknown_top = set(data.keys()) - _TOP_LEVEL_KEYS
        if unknown_top:
            raise ValueError(f"Unknown top-level keys in selector-config: {sorted(unknown_top)}")
        sel = data.get("selector")
        if not isinstance(sel, dict):
            raise ValueError("selector field must be an object")
        unknown_sel = set(sel.keys()) - _SELECTOR_KEYS
        if unknown_sel:
            raise ValueError(f"Unknown selector keys: {sorted(unknown_sel)}")
        return cls(
            schema_version=data.get("schema_version", ""),
            config_id=data.get("config_id", ""),
            revision=data.get("revision", 0),
            enabled=data.get("enabled"),  # type: ignore[arg-type]
            digest=data.get("digest", ""),
            source_slot=sel.get("source_slot", "L33"),
            audit_slot=sel.get("audit_slot", "U32"),
            consumer_slot=sel.get("consumer_slot", "U13"),
            preferred_bucket=sel.get("preferred_bucket", "association"),
            memory_selector=sel.get("memory_selector", {}),
            max_candidates=sel.get("max_candidates", 5),
            applicability=sel.get("applicability", {}),
            deliver_policy=sel.get("deliver_policy", "withhold_unapproved"),
            tags=tuple(sel.get("tags", ("PRECEDENT", "DERIVED_ASSOC"))),
            audit_steps=tuple(sel.get("audit_steps", ORDERED_AUDIT_STEPS)),
        )


def default_selector_config(config_id: str = "selector-b449-default", revision: int = 1) -> SelectorConfig:
    return SelectorConfig(config_id=config_id, revision=revision, enabled=True)


class MemorySelectorPipeline:
    """Executes L33 selection -> U32 8-step audit -> delivery -> U13 consumption."""

    def __init__(self, config: SelectorConfig | None = None) -> None:
        self.config = config or default_selector_config()

    def _matches_selector_bounds(self, cand: PrecedentCandidate) -> bool:
        mode, spec = next(iter(self.config.memory_selector.items()))
        if mode == "address_interval":
            return spec["start"] <= cand.address <= spec["end"]
        if mode == "record_ids":
            return cand.record_id in spec
        if mode == "case_record_set":
            return cand.derived_from_case_id in spec
        if mode == "record_type":
            return cand.payload.get("record_type") == spec
        if mode == "source_or_relationship_class":
            return cand.provenance.get("relationship_class") == spec
        if mode == "authorized_index_query":
            return cand.bucket == spec.get("bucket", self.config.preferred_bucket)
        return False

    def audit_candidate(
        self,
        cand: PrecedentCandidate,
        *,
        case_id: str,
        required_owner: str,
        required_scope: str,
        target_subject: str,
        target_mechanism: str,
        active_source_ids: set[str],
        permitted_grants: set[str] | None = None,
    ) -> dict[str, Any]:
        """Run the ordered 8-step U32 audit, stopping and recording any failure."""
        grants = permitted_grants if permitted_grants is not None else {"memory.read"}
        steps: list[dict[str, Any]] = []

        def _fail(step_name: str, reason: str) -> dict[str, Any]:
            steps.append({"step": step_name, "status": "REJECTED", "reason": reason})
            return {
                "record_id": cand.record_id,
                "audit_slot": self.config.audit_slot,
                "approved": False,
                "failing_step": step_name,
                "rejection_reason": reason,
                "steps": steps,
            }

        # 1. suit_grant
        if not (set(cand.authorized_grants) & grants) or "memory.read" not in grants:
            return _fail("suit_grant", "missing_authorized_memory_read_grant")
        steps.append({"step": "suit_grant", "status": "PASS", "reason": "ok"})

        # 2. owner
        if cand.owner != required_owner:
            return _fail("owner", f"owner_mismatch:{cand.owner}!={required_owner}")
        steps.append({"step": "owner", "status": "PASS", "reason": "ok"})

        # 3. record_id
        if not cand.record_id or not isinstance(cand.record_id, str):
            return _fail("record_id", "invalid_record_id")
        steps.append({"step": "record_id", "status": "PASS", "reason": "ok"})

        # 4. exact_revision
        if cand.stale or cand.revision != cand.expected_revision:
            return _fail(
                "exact_revision",
                f"stale_or_revision_mismatch:{cand.revision}!={cand.expected_revision}",
            )
        steps.append({"step": "exact_revision", "status": "PASS", "reason": "ok"})

        # 5. scope
        if cand.scope != required_scope:
            return _fail("scope", f"scope_mismatch:{cand.scope}!={required_scope}")
        steps.append({"step": "scope", "status": "PASS", "reason": "ok"})

        # 6. provenance
        if (
            not isinstance(cand.provenance, dict)
            or not cand.provenance.get("origin")
            or not cand.provenance.get("verified", False)
            or cand.misleading
        ):
            reason = "misleading_or_unverified_provenance" if cand.misleading else "incomplete_provenance"
            return _fail("provenance", reason)
        steps.append({"step": "provenance", "status": "PASS", "reason": "ok"})

        # 7. applicability (distinct subject, scope, and causal-mechanism compatibility)
        subject_ok = (cand.subject == target_subject) if self.config.applicability["subject_match"] else True
        scope_ok = (cand.scope == required_scope) if self.config.applicability["scope_match"] else True
        mech_ok = (cand.mechanism == target_mechanism) if self.config.applicability["mechanism_match"] else True
        if not (subject_ok and scope_ok and mech_ok):
            failed_dims = [
                dim
                for dim, ok in (
                    ("subject", subject_ok),
                    ("scope", scope_ok),
                    ("mechanism", mech_ok),
                )
                if not ok
            ]
            return _fail("applicability", f"applicability_mismatch:{','.join(failed_dims)}")
        steps.append({
            "step": "applicability",
            "status": "PASS",
            "reason": "subject+scope+mechanism_compatible",
        })

        # 8. source_independence (block circular self-reference or duplicate source)
        if cand.derived_from_case_id == case_id:
            return _fail("source_independence", "circular_same_case_precedent")
        if cand.source_id in active_source_ids:
            return _fail("source_independence", f"non_independent_source:{cand.source_id}")
        steps.append({"step": "source_independence", "status": "PASS", "reason": "ok"})

        return {
            "record_id": cand.record_id,
            "audit_slot": self.config.audit_slot,
            "approved": True,
            "failing_step": None,
            "rejection_reason": None,
            "steps": steps,
        }

    def run(
        self,
        candidates: list[PrecedentCandidate],
        *,
        case_id: str,
        required_owner: str,
        required_scope: str,
        target_subject: str,
        target_mechanism: str,
        active_source_ids: set[str],
        permitted_grants: set[str] | None = None,
        suppress_consumption: bool = False,
        consumer_fn: Any = None,
    ) -> dict[str, Any]:
        """Run full 5-stage pipeline: selection -> audit -> delivery -> consumption -> decision_effect."""
        if not self.config.enabled:
            return {
                "schema_version": self.config.schema_version,
                "config_digest": self.config.digest,
                "enabled": False,
                "authority": 0,
                "selected": [],
                "audited": [],
                "delivered": [],
                "consumed": [],
                "decision_effect": {"changed": False, "reason": "selector_disabled"},
            }

        # Stage 1: L33 Selection (preferring Big49 association region 1280..1599, not exclusive ownership)
        preferred: list[PrecedentCandidate] = []
        secondary: list[PrecedentCandidate] = []
        for c in candidates:
            if not self._matches_selector_bounds(c):
                continue
            if BIG49_ASSOCIATION_START <= c.address <= BIG49_ASSOCIATION_END:
                preferred.append(c)
            else:
                secondary.append(c)
        selected = (preferred + secondary)[: self.config.max_candidates]
        selection_trace = [
            {
                "record_id": c.record_id,
                "address": c.address,
                "bucket": c.bucket,
                "in_preferred_association_region": (
                    BIG49_ASSOCIATION_START <= c.address <= BIG49_ASSOCIATION_END
                ),
                "source_slot": self.config.source_slot,
            }
            for c in selected
        ]

        # Stage 2: U32 8-step Audit
        audit_results: list[dict[str, Any]] = []
        approved_candidates: list[PrecedentCandidate] = []
        rejected_candidates: list[dict[str, Any]] = []
        for c in selected:
            res = self.audit_candidate(
                c,
                case_id=case_id,
                required_owner=required_owner,
                required_scope=required_scope,
                target_subject=target_subject,
                target_mechanism=target_mechanism,
                active_source_ids=active_source_ids,
                permitted_grants=permitted_grants,
            )
            audit_results.append(res)
            if res["approved"]:
                approved_candidates.append(c)
            else:
                rejected_candidates.append(res)

        # Stage 3: Delivery (withhold unapproved precedents)
        delivered: list[dict[str, Any]] = []
        if self.config.deliver_policy == "withhold_unapproved":
            for c in approved_candidates:
                delivered.append({
                    "record_id": c.record_id,
                    "revision": c.revision,
                    "consumer_slot": self.config.consumer_slot,
                    "tags": list(self.config.tags),
                    "delivered": True,
                    "payload": dict(c.payload),
                })

        # Stage 4: Consumption (distinct from delivery / read success)
        consumed: list[dict[str, Any]] = []
        decision_effect: dict[str, Any] = {
            "consumer_slot": self.config.consumer_slot,
            "changed": False,
            "consumed_record_ids": [],
            "effect_summary": "no_precedent_consumed",
        }
        if delivered and not suppress_consumption:
            if callable(consumer_fn):
                effect_out = consumer_fn(delivered)
                consumed_ids = list(effect_out.get("consumed_record_ids", [d["record_id"] for d in delivered]))
                for d in delivered:
                    is_cons = d["record_id"] in consumed_ids
                    consumed.append({
                        "record_id": d["record_id"],
                        "consumer_slot": self.config.consumer_slot,
                        "consumed": is_cons,
                        "read_succeeded": True,
                    })
                decision_effect = {
                    "consumer_slot": self.config.consumer_slot,
                    "changed": bool(effect_out.get("changed", bool(consumed_ids))),
                    "consumed_record_ids": consumed_ids,
                    "effect_summary": str(effect_out.get("effect_summary", "consumer_applied_precedent")),
                    "consumer_output": effect_out.get("consumer_output"),
                }
            else:
                # Default native U13 causal consumer: applies procedural cues without copying source answers
                consumed_ids = [d["record_id"] for d in delivered]
                cues = [
                    d["payload"].get("procedure_hint") or d["payload"].get("mechanism_cue")
                    for d in delivered
                    if d["payload"].get("procedure_hint") or d["payload"].get("mechanism_cue")
                ]
                for d in delivered:
                    consumed.append({
                        "record_id": d["record_id"],
                        "consumer_slot": self.config.consumer_slot,
                        "consumed": True,
                        "read_succeeded": True,
                    })
                decision_effect = {
                    "consumer_slot": self.config.consumer_slot,
                    "changed": bool(cues),
                    "consumed_record_ids": consumed_ids,
                    "applied_cues": cues,
                    "effect_summary": "u13_applied_procedural_cues" if cues else "u13_consumed_no_cue_delta",
                }
        elif delivered and suppress_consumption:
            for d in delivered:
                consumed.append({
                    "record_id": d["record_id"],
                    "consumer_slot": self.config.consumer_slot,
                    "consumed": False,
                    "read_succeeded": True,
                })
            decision_effect = {
                "consumer_slot": self.config.consumer_slot,
                "changed": False,
                "consumed_record_ids": [],
                "effect_summary": "consumption_suppressed_control",
            }

        return {
            "schema_version": self.config.schema_version,
            "config_id": self.config.config_id,
            "config_digest": self.config.digest,
            "enabled": True,
            "authority": 0,
            "selection_count": len(selection_trace),
            "approved_count": len(approved_candidates),
            "rejected_count": len(rejected_candidates),
            "delivered_count": len(delivered),
            "consumed_count": sum(1 for c in consumed if c["consumed"]),
            "selected": selection_trace,
            "audited": audit_results,
            "rejected": rejected_candidates,
            "delivered": delivered,
            "consumed": consumed,
            "decision_effect": decision_effect,
        }
