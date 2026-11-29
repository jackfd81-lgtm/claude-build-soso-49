"""Opposition & Conditional Cooperation Engine (TMSG, PGB-CAP, BOHM-DRC).

Integrates the three compatible mechanisms from Build 44.1 Cognitive Connection
& Memory Architecture (text 2.txt) inside the Cognitive Layer:
- TMSG: Typed Multilayer Selector Graph (control, evidentiary, memory layers)
- PGB-CAP: Policy-Gated Bounded Conditional Activation
- BOHM-DRC: Bounded Reciprocal Examination / Dual-Role Challenge (L18<->U13, L36<->U36)

Architectural guarantees:
- Explicit typed HypothesisRecord and ArgumentTurn contracts.
- Competing hypotheses are preserved until discriminating evidence supports
  elimination (DISPUTED != REFUTED).
- Budget exhaustion yields explicit UNRESOLVED or HOLD (never COMPLETED, never
  conflated with elapsed-time EXPIRED).
- Zero recursive direct invocation bypassing controller or Suit (AUTH:0).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

HYPOTHESIS_STATUSES = ("ACTIVE", "DISPUTED", "SUPPORTED", "REFUTED", "UNRESOLVED")
TERMINAL_OUTCOMES = ("RESOLVED", "DISPUTED_HOLD", "UNRESOLVED", "HOLD")
EDGE_LAYERS = ("CONTROL", "EVIDENTIARY", "MEMORY")


@dataclass
class HypothesisRecord:
    """Typed hypothesis contract preserving competing hypotheses explicitly."""

    hypothesis_id: str
    statement: str
    proposer_slot: str
    supporting_evidence_ids: list[str] = field(default_factory=list)
    contradicting_evidence_ids: list[str] = field(default_factory=list)
    status: str = "ACTIVE"
    elimination_evidence_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "statement": self.statement,
            "proposer_slot": self.proposer_slot,
            "supporting_evidence_ids": list(self.supporting_evidence_ids),
            "contradicting_evidence_ids": list(self.contradicting_evidence_ids),
            "status": self.status,
            "elimination_evidence_id": self.elimination_evidence_id,
        }


@dataclass(frozen=True)
class ArgumentTurn:
    """Typed argument-turn record for bounded reciprocal examination."""

    turn_index: int
    speaker_slot: str
    target_slot: str
    hypothesis_id: str
    stance: str  # "SUPPORT", "CHALLENGE", "REQUEST_DISCRIMINATOR", "CONCEDE_REFUTED"
    evidence_ids: tuple[str, ...]
    rationale: str
    mediated_by_controller: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn_index": self.turn_index,
            "speaker_slot": self.speaker_slot,
            "target_slot": self.target_slot,
            "hypothesis_id": self.hypothesis_id,
            "stance": self.stance,
            "evidence_ids": list(self.evidence_ids),
            "rationale": self.rationale,
            "mediated_by_controller": self.mediated_by_controller,
        }


@dataclass(frozen=True)
class TypedMultilayerEdge:
    """TMSG edge explicitly separating Control, Evidentiary, and Memory layers."""

    edge_id: str
    layer: str  # CONTROL | EVIDENTIARY | MEMORY
    source_slot: str
    target_slot: str
    relation: str

    def __post_init__(self) -> None:
        if self.layer not in EDGE_LAYERS:
            raise ValueError(f"Invalid TMSG edge layer: {self.layer}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "edge_id": self.edge_id,
            "layer": self.layer,
            "source_slot": self.source_slot,
            "target_slot": self.target_slot,
            "relation": self.relation,
        }


class OppositionCooperationEngine:
    """Controller-mediated TMSG + PGB-CAP + BOHM-DRC opposition processor."""

    def __init__(self, *, max_turns: int = 4, exhaustion_state: str = "UNRESOLVED") -> None:
        if max_turns < 1:
            raise ValueError("max_turns must be >= 1")
        if exhaustion_state not in ("UNRESOLVED", "HOLD"):
            raise ValueError("exhaustion_state must be UNRESOLVED or HOLD")
        self.max_turns = max_turns
        self.exhaustion_state = exhaustion_state

    def evaluate(
        self,
        *,
        case_id: str,
        hypotheses: list[HypothesisRecord],
        evidence_records: list[dict[str, Any]],
        conditional_gates: dict[str, bool] | None = None,
        max_turns_override: int | None = None,
    ) -> dict[str, Any]:
        """Run bounded opposition examination with TMSG edges and PGB-CAP gating."""
        budget = max_turns_override if max_turns_override is not None else self.max_turns
        gates = conditional_gates or {"allow_l18_challenge": True, "allow_u36_review": True}
        ev_by_id = {e["evidence_id"]: e for e in evidence_records}

        # TMSG multilayer edges (strictly mediated through controller)
        tmsg_edges = [
            TypedMultilayerEdge("tmsg-ctrl-1", "CONTROL", "controller", "U13", "dispatch_causal_eval"),
            TypedMultilayerEdge("tmsg-ev-1", "EVIDENTIARY", "L18", "U13", "conflict_challenge"),
            TypedMultilayerEdge("tmsg-mem-1", "MEMORY", "U32", "U13", "audited_precedent_delivery"),
        ]
        if gates.get("allow_u36_review", False):
            tmsg_edges.append(
                TypedMultilayerEdge("tmsg-ctrl-2", "CONTROL", "controller", "U36", "bounded_metacog_review")
            )

        turns: list[ArgumentTurn] = []
        turn_idx = 0
        budget_exhausted = False

        # Step 1: Evaluate evidence against each hypothesis (BOHM-DRC + PGB-CAP)
        for hyp in hypotheses:
            if turn_idx >= budget:
                budget_exhausted = True
                break

            # Check discriminating falsification evidence (must be verified observation, not prediction)
            discriminating_refuters = [
                eid
                for eid in hyp.contradicting_evidence_ids
                if eid in ev_by_id
                and ev_by_id[eid].get("kind") == "OBSERVATION"
                and ev_by_id[eid].get("discriminating", False)
            ]
            non_discriminating_challenges = [
                eid
                for eid in hyp.contradicting_evidence_ids
                if eid in ev_by_id and eid not in discriminating_refuters
            ]

            if discriminating_refuters:
                hyp.status = "REFUTED"
                hyp.elimination_evidence_id = discriminating_refuters[0]
                turn_idx += 1
                turns.append(
                    ArgumentTurn(
                        turn_index=turn_idx,
                        speaker_slot="U13",
                        target_slot=hyp.proposer_slot,
                        hypothesis_id=hyp.hypothesis_id,
                        stance="CONCEDE_REFUTED",
                        evidence_ids=tuple(discriminating_refuters),
                        rationale="Discriminating verified observation eliminates hypothesis",
                        mediated_by_controller=True,
                    )
                )
            elif non_discriminating_challenges and gates.get("allow_l18_challenge", True):
                # DISPUTED != REFUTED: preserve hypothesis as DISPUTED
                hyp.status = "DISPUTED"
                turn_idx += 1
                turns.append(
                    ArgumentTurn(
                        turn_index=turn_idx,
                        speaker_slot="L18",
                        target_slot="U13",
                        hypothesis_id=hyp.hypothesis_id,
                        stance="CHALLENGE",
                        evidence_ids=tuple(non_discriminating_challenges),
                        rationale="Conflicting non-discriminating evidence; hypothesis preserved as DISPUTED (not REFUTED)",
                        mediated_by_controller=True,
                    )
                )
            elif hyp.supporting_evidence_ids:
                hyp.status = "SUPPORTED"
                turn_idx += 1
                turns.append(
                    ArgumentTurn(
                        turn_index=turn_idx,
                        speaker_slot="U13",
                        target_slot="controller",
                        hypothesis_id=hyp.hypothesis_id,
                        stance="SUPPORT",
                        evidence_ids=tuple(hyp.supporting_evidence_ids),
                        rationale="Supported by available observations without discriminating contradiction",
                        mediated_by_controller=True,
                    )
                )
            else:
                hyp.status = "ACTIVE"

        # Step 2: Conditional U36 reciprocal review if multiple non-refuted hypotheses remain
        surviving = [h for h in hypotheses if h.status != "REFUTED"]
        if len(surviving) > 1 and gates.get("allow_u36_review", False):
            if turn_idx >= budget:
                budget_exhausted = True
            else:
                turn_idx += 1
                turns.append(
                    ArgumentTurn(
                        turn_index=turn_idx,
                        speaker_slot="U36",
                        target_slot="L36",
                        hypothesis_id=surviving[0].hypothesis_id,
                        stance="REQUEST_DISCRIMINATOR",
                        evidence_ids=(),
                        rationale="Multiple competing hypotheses survive; discriminating observation required before elimination",
                        mediated_by_controller=True,
                    )
                )

        # Determine final status: never COMPLETED on budget exhaustion or unresolved dispute
        if budget_exhausted:
            final_status = self.exhaustion_state  # UNRESOLVED or HOLD
            reason = "opposition_budget_exhausted"
        elif len(surviving) == 1 and surviving[0].status == "SUPPORTED":
            final_status = "RESOLVED"
            reason = f"single_supported_hypothesis:{surviving[0].hypothesis_id}"
        elif any(h.status == "DISPUTED" for h in surviving) or len(surviving) > 1:
            final_status = "HOLD"
            reason = "competing_or_disputed_hypotheses_preserved"
        else:
            final_status = "UNRESOLVED"
            reason = "no_supported_hypothesis"

        return {
            "case_id": case_id,
            "authority": 0,
            "final_status": final_status,
            "reason": reason,
            "budget_max_turns": budget,
            "turns_used": turn_idx,
            "budget_exhausted": budget_exhausted,
            "direct_recursion_blocked": True,
            "tmsg_edges": [e.to_dict() for e in tmsg_edges],
            "hypotheses": [h.to_dict() for h in hypotheses],
            "surviving_hypothesis_ids": [h.hypothesis_id for h in surviving],
            "refuted_hypothesis_ids": [h.hypothesis_id for h in hypotheses if h.status == "REFUTED"],
            "disputed_hypothesis_ids": [h.hypothesis_id for h in hypotheses if h.status == "DISPUTED"],
            "argument_turns": [t.to_dict() for t in turns],
        }
