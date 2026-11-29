"""Build 44.9 (007.1) — Progressive 7 -> 14 -> 28 -> 49 Cognitive Configuration & Runtime Budget Gate.

Semantics:
  - ``stage`` in {7, 14, 28, 49} specifies the unique-slot activation cap PER BANK
    (Lower49 and Higher49, up to 2 * stage total unique slots across both banks).
  - Explicitly distinguishes 7 lifecycle states:
      REGISTERED, AVAILABLE, ACTIVE_PROCESSING, PASSIVE_MONITORING,
      CONDITIONAL_INVOCATION, EXECUTED, CONSUMED (plus UNAVAILABLE).
  - Planned ACTIVE slots are NEVER reported as EXECUTED until actually invoked
    via ``record_execution()``; actual invocation counts are strictly bounded by
    ``ResourceBudget.max_invocations``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from build040_runtime import version
from contract import slot_specs
from contract.sab_metacognition import SAB_BOUND_OPERATIONS

MODE_ACTIVE = "ACTIVE_PROCESSING"
MODE_PASSIVE = "PASSIVE_MONITORING"
MODE_CONDITIONAL = "CONDITIONAL_INVOCATION"
MODE_UNAVAILABLE = "UNAVAILABLE"

STATE_REGISTERED = "REGISTERED"
STATE_AVAILABLE = "AVAILABLE"
STATE_EXECUTED = "EXECUTED"
STATE_CONSUMED = "CONSUMED"

VALID_STAGES = (7, 14, 28, 49)
VALID_PREFERENCES = ("balanced", "first_seven", "last_seven")
STAGE_SEMANTICS = "unique_functions_per_bank"

CANONICAL_REGIONS: tuple[str, ...] = (
    "EVIDENCE_INTERFACE",
    "TOK_REPRESENTATION",
    "RELATIONSHIP_CORTEX",
    "TEMPORAL_CONTINUITY",
    "INVESTIGATION_NAVIGATION",
    "AUDIT_METACOGNITION",
    "AI_CLOSET_GATES",
)

MANDATORY_CORE_SLOTS: tuple[str, ...] = (
    "L03", "L04", "L16", "L22", "L17", "L18", "L31", "U16",
)

# Unified Build 007.1 SAB bindings (13 slots; U37 deliberately unbound) + L32/U31 coordination
COORDINATED_SAB_SLOTS: tuple[str, ...] = tuple(sorted(set(SAB_BOUND_OPERATIONS.keys()) | {"L32", "U31"}))

CONDITIONAL_SLOTS: tuple[str, ...] = (
    "L05", "L33", "L34", "U06", "U07", "U09", "U11", "U12", "U13", "U14", "U15", "U32", "U33",
)


class BudgetExceededError(RuntimeError):
    """Raised fail-closed when runtime invocations exceed ResourceBudget.max_invocations."""


@dataclass(frozen=True)
class ResourceBudget:
    max_invocations: int = 32
    max_cpu_ms: float = 2000.0

    def validate(self) -> None:
        if self.max_invocations < len(MANDATORY_CORE_SLOTS):
            raise ValueError(
                f"max_invocations={self.max_invocations} below mandatory core floor ({len(MANDATORY_CORE_SLOTS)})"
            )
        if self.max_cpu_ms <= 0:
            raise ValueError("max_cpu_ms must be positive")


@dataclass
class CognitiveActivationPlan:
    stage: int
    preference: str
    authority: int
    budget: ResourceBudget
    stage_semantics: str = STAGE_SEMANTICS
    slot_modes: dict[str, str] = field(default_factory=dict)
    activation_reasons: dict[str, str] = field(default_factory=dict)
    executed_slots: list[str] = field(default_factory=list)
    consumed_slots: list[str] = field(default_factory=list)
    invocation_count: int = 0
    active_count: int = 0
    passive_count: int = 0
    conditional_count: int = 0
    unavailable_count: int = 0

    def is_slot_eligible(self, slot_id: str) -> bool:
        mode = self.slot_modes.get(slot_id, MODE_UNAVAILABLE)
        return mode in (MODE_ACTIVE, MODE_PASSIVE, MODE_CONDITIONAL)

    def record_execution(self, slot_id: str, *, consumed: bool = False) -> None:
        if not self.is_slot_eligible(slot_id):
            raise PermissionError(f"slot {slot_id!r} is not eligible under stage={self.stage} plan")
        if self.invocation_count >= self.budget.max_invocations:
            raise BudgetExceededError(
                f"invocation budget exhausted ({self.invocation_count}/{self.budget.max_invocations}) before {slot_id}"
            )
        self.invocation_count += 1
        if slot_id not in self.executed_slots:
            self.executed_slots.append(slot_id)
        if consumed and slot_id not in self.consumed_slots:
            self.consumed_slots.append(slot_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "stage_semantics": self.stage_semantics,
            "preference": self.preference,
            "authority": self.authority,
            "budget": {
                "max_invocations": self.budget.max_invocations,
                "max_cpu_ms": self.budget.max_cpu_ms,
                "invocations_used": self.invocation_count,
            },
            "counts": {
                "registered": len(self.slot_modes),
                "available": self.active_count + self.passive_count + self.conditional_count,
                "active": self.active_count,
                "passive": self.passive_count,
                "conditional": self.conditional_count,
                "unavailable": self.unavailable_count,
                "executed": len(self.executed_slots),
                "consumed": len(self.consumed_slots),
            },
            "executed_slots": list(self.executed_slots),
            "consumed_slots": list(self.consumed_slots),
            "slot_modes": dict(self.slot_modes),
            "activation_reasons": dict(self.activation_reasons),
        }


def build_activation_plan(
    *,
    stage: int = 14,
    preference: str = "balanced",
    budget: ResourceBudget | None = None,
    authorized_grants: set[str] | None = None,
    disabled_slots: set[str] | None = None,
) -> CognitiveActivationPlan:
    """Build a deterministic, dependency-aware 7/14/28/49 per-bank activation plan."""
    if stage not in VALID_STAGES:
        raise ValueError(f"stage must be one of {VALID_STAGES}, got {stage!r}")
    if preference not in VALID_PREFERENCES:
        raise ValueError(f"preference must be one of {VALID_PREFERENCES}, got {preference!r}")

    eff_budget = budget or ResourceBudget(max_invocations=max(16, stage * 2))
    eff_budget.validate()
    grants = {"task.run"} if authorized_grants is None else set(authorized_grants)
    disabled = set(disabled_slots or ())

    plan = CognitiveActivationPlan(
        stage=stage,
        preference=preference,
        authority=version.AUTHORITY,
        budget=eff_budget,
    )

    all_specs = slot_specs._SPECS
    has_auth = "task.run" in grants

    if preference == "first_seven":
        preferred_regions = set(CANONICAL_REGIONS[:3])
    elif preference == "last_seven":
        preferred_regions = set(CANONICAL_REGIONS[-3:])
    else:
        preferred_regions = set(CANONICAL_REGIONS)

    # Track per-bank active counts (L and U banks capped at `stage`)
    bank_active = {"L": 0, "U": 0}

    # First pass: mandatory core slots are ALWAYS active (never overridden by preference)
    for sid in sorted(all_specs):
        if not has_auth:
            plan.slot_modes[sid] = MODE_UNAVAILABLE
            plan.activation_reasons[sid] = "authorization_missing:task.run"
            continue
        if sid in disabled:
            plan.slot_modes[sid] = MODE_UNAVAILABLE
            plan.activation_reasons[sid] = "explicit_ablation_disabled"
            continue
        if sid in MANDATORY_CORE_SLOTS:
            plan.slot_modes[sid] = MODE_ACTIVE
            plan.activation_reasons[sid] = "mandatory_core_dependency"
            bank_active[sid[0]] += 1

    # Second pass: SAB coordinated and conditional slots subject to per-bank stage cap
    for sid in sorted(all_specs):
        if sid in plan.slot_modes:
            continue
        spec = all_specs[sid]
        bank = sid[0]

        if sid in COORDINATED_SAB_SLOTS:
            if bank_active[bank] < stage and (stage >= 14 or spec.region in preferred_regions):
                plan.slot_modes[sid] = MODE_ACTIVE if stage >= 28 or sid in ("L36", "L38", "L39", "L40", "L42", "U36", "U38", "U39", "U40", "U42") else MODE_PASSIVE
                if plan.slot_modes[sid] == MODE_ACTIVE:
                    bank_active[bank] += 1
                plan.activation_reasons[sid] = f"sab_bound_stage_{stage}"
            else:
                plan.slot_modes[sid] = MODE_PASSIVE
                plan.activation_reasons[sid] = f"sab_passive_cap_stage_{stage}"
            continue

        if sid in CONDITIONAL_SLOTS:
            if stage >= 28 and spec.region in preferred_regions and bank_active[bank] < stage:
                plan.slot_modes[sid] = MODE_ACTIVE
                bank_active[bank] += 1
                plan.activation_reasons[sid] = f"stage_{stage}_preferred_region_{preference}"
            else:
                plan.slot_modes[sid] = MODE_CONDITIONAL
                plan.activation_reasons[sid] = f"conditional_on_trigger_stage_{stage}"
            continue

        plan.slot_modes[sid] = MODE_UNAVAILABLE
        plan.activation_reasons[sid] = "generic_only_unspecialized"

    for mode in plan.slot_modes.values():
        if mode == MODE_ACTIVE:
            plan.active_count += 1
        elif mode == MODE_PASSIVE:
            plan.passive_count += 1
        elif mode == MODE_CONDITIONAL:
            plan.conditional_count += 1
        else:
            plan.unavailable_count += 1

    return plan
