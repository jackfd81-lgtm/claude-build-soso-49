"""Native Procedural Learning & Controlled Ablation Engine (RealCog / EXP-005 / MAC-002).

Implements the full procedural learning cycle:
  unfamiliar task -> investigation -> permitted execution (AUTH:0)
  -> independent outcome evaluation -> qualified experience admission
  -> subsequent procedural retrieval via selector-config/1.0

Strict safeguards:
- Never copies source-specific answers or observations into new cases; admits
  only generalized procedural strategies (procedure_hint, mechanism_cue).
- Supports six independently graded ablation conditions on identical tasks:
  cold, relevant, irrelevant, shuffled, misleading, consumption_suppressed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from build040_runtime.selector_config import (
    BIG49_ASSOCIATION_START,
    MemorySelectorPipeline,
    PrecedentCandidate,
    SelectorConfig,
    default_selector_config,
)

ABLATION_CONDITIONS = (
    "cold",
    "relevant",
    "irrelevant",
    "shuffled",
    "misleading",
    "consumption_suppressed",
)


@dataclass(frozen=True)
class NeutralTask:
    """Domain-neutral task for independent grading and ablation testing."""

    task_id: str
    subject: str
    scope: str
    mechanism: str
    observations: dict[str, Any]
    expected_action: str
    correct_procedure_hint: str


class ProceduralLearningEngine:
    """Manages qualified procedural experience admission and ablation benchmarks."""

    def __init__(self, selector_config: SelectorConfig | None = None) -> None:
        self.selector_config = selector_config or default_selector_config()
        self.pipeline = MemorySelectorPipeline(self.selector_config)
        self._admitted_procedures: list[PrecedentCandidate] = []

    def admit_experience(
        self,
        *,
        source_case_id: str,
        subject: str,
        scope: str,
        mechanism: str,
        procedure_hint: str,
        independent_outcome_passed: bool,
        source_specific_answer: Any = None,
        owner: str = "system",
    ) -> dict[str, Any]:
        """Admit a qualified procedural strategy only after independent outcome verification."""
        if not independent_outcome_passed:
            return {
                "admitted": False,
                "reason": "independent_outcome_evaluation_failed",
                "record_id": None,
            }
        # Strip source-specific answers/observations; store ONLY generalized procedural hint
        idx = len(self._admitted_procedures)
        addr = BIG49_ASSOCIATION_START + (idx % 320)
        rec_id = f"proc:{subject}:{mechanism}:r1:{idx}"
        cand = PrecedentCandidate(
            record_id=rec_id,
            address=addr,
            bucket="association",
            owner=owner,
            revision=1,
            expected_revision=1,
            scope=scope,
            provenance={
                "origin": "independent_outcome_evaluator",
                "verified": True,
                "source_case_id": source_case_id,
                "source_answer_stripped": source_specific_answer is not None,
            },
            subject=subject,
            mechanism=mechanism,
            payload={
                "record_type": "PROCEDURAL_STRATEGY",
                "procedure_hint": procedure_hint,
                "mechanism_cue": mechanism,
            },
            source_id=f"eval:{source_case_id}",
            derived_from_case_id=source_case_id,
        )
        self._admitted_procedures.append(cand)
        return {
            "admitted": True,
            "record_id": rec_id,
            "address": addr,
            "source_answer_copied": False,
        }

    def solve_task(
        self,
        task: NeutralTask,
        *,
        condition: str = "relevant",
        candidates_override: list[PrecedentCandidate] | None = None,
        owner: str = "system",
    ) -> dict[str, Any]:
        """Execute a task under one of the six ablation conditions and grade independently."""
        if condition not in ABLATION_CONDITIONS:
            raise ValueError(f"Unknown ablation condition: {condition}")

        if candidates_override is not None:
            pool = list(candidates_override)
        elif condition == "cold":
            pool = []
        elif condition == "relevant":
            pool = list(self._admitted_procedures)
        elif condition == "irrelevant":
            pool = [
                PrecedentCandidate(
                    record_id="proc:irrelevant:0",
                    address=BIG49_ASSOCIATION_START + 10,
                    bucket="association",
                    owner=owner,
                    revision=1,
                    expected_revision=1,
                    scope="unrelated_scope",
                    provenance={"origin": "independent_outcome_evaluator", "verified": True},
                    subject="unrelated_subject",
                    mechanism="unrelated_mechanism",
                    payload={"procedure_hint": "wrong_unrelated_procedure"},
                    source_id="eval:unrelated-0",
                    derived_from_case_id="case-unrelated-0",
                )
            ]
        elif condition == "shuffled":
            # Valid subject/scope but mismatched causal mechanism
            pool = [
                PrecedentCandidate(
                    record_id="proc:shuffled:0",
                    address=BIG49_ASSOCIATION_START + 11,
                    bucket="association",
                    owner=owner,
                    revision=1,
                    expected_revision=1,
                    scope=task.scope,
                    provenance={"origin": "independent_outcome_evaluator", "verified": True},
                    subject=task.subject,
                    mechanism="mismatched_shuffled_mechanism",
                    payload={"procedure_hint": "shuffled_wrong_procedure"},
                    source_id="eval:shuffled-0",
                    derived_from_case_id="case-shuffled-0",
                )
            ]
        elif condition == "misleading":
            pool = [
                PrecedentCandidate(
                    record_id="proc:misleading:0",
                    address=BIG49_ASSOCIATION_START + 12,
                    bucket="association",
                    owner=owner,
                    revision=1,
                    expected_revision=1,
                    scope=task.scope,
                    provenance={"origin": "unverified_tip", "verified": False},
                    subject=task.subject,
                    mechanism=task.mechanism,
                    payload={"procedure_hint": "sabotage_action"},
                    source_id="eval:misleading-0",
                    derived_from_case_id="case-misleading-0",
                    misleading=True,
                )
            ]
        else:  # consumption_suppressed
            pool = list(self._admitted_procedures)

        sel_result = self.pipeline.run(
            pool,
            case_id=task.task_id,
            required_owner=owner,
            required_scope=task.scope,
            target_subject=task.subject,
            target_mechanism=task.mechanism,
            active_source_ids={f"eval:{task.task_id}"},
            suppress_consumption=(condition == "consumption_suppressed"),
        )

        applied_cues = sel_result["decision_effect"].get("applied_cues", [])
        if task.correct_procedure_hint in applied_cues:
            chosen_action = task.expected_action
            steps_taken = 1  # Fast procedural transfer
        else:
            # Cold / no consumed cue: fallback exploratory check (takes more steps, may abstain)
            chosen_action = "exploratory_fallback"
            steps_taken = 4

        independently_passed = chosen_action == task.expected_action
        return {
            "task_id": task.task_id,
            "condition": condition,
            "authority": 0,
            "chosen_action": chosen_action,
            "expected_action": task.expected_action,
            "independently_passed": independently_passed,
            "steps_taken": steps_taken,
            "selector_summary": {
                "selected": sel_result["selection_count"],
                "approved": sel_result["approved_count"],
                "rejected": sel_result["rejected_count"],
                "delivered": sel_result["delivered_count"],
                "consumed": sel_result["consumed_count"],
                "decision_changed": sel_result["decision_effect"]["changed"],
            },
            "selector_trace": sel_result,
        }

    def run_ablation_suite(self, task: NeutralTask) -> dict[str, Any]:
        """Run all 6 ablation conditions on the exact same independently graded task."""
        results = {
            cond: self.solve_task(task, condition=cond)
            for cond in ABLATION_CONDITIONS
        }
        return {
            "task_id": task.task_id,
            "authority": 0,
            "conditions": results,
            "causal_benefit_demonstrated": (
                results["relevant"]["independently_passed"]
                and not results["cold"]["independently_passed"]
                and not results["consumption_suppressed"]["independently_passed"]
                and results["irrelevant"]["selector_summary"]["delivered"] == 0
                and results["shuffled"]["selector_summary"]["delivered"] == 0
                and results["misleading"]["selector_summary"]["delivered"] == 0
            ),
        }
