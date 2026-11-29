"""PH6 Big 49 local contract engine.

Reference implementation from PH6-B49-FUNCTION-CONTRACT-001.
It preserves the 49 registered positions and safety boundaries, but is not
claimed to be the authoritative Track A repository.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime
from hashlib import sha256
import json
from typing import Any, Callable

AUTHORITY = "AUTH:0"
NOT_AUTHORIZED = "NOT_AUTHORIZED"
REGIONS = {f"R{i}": (7 * (i - 1) + 1, 7 * i) for i in range(1, 8)}
NAMES = [
    "observe,status_check,reference_check,missing_data,evidence_map,input_summary,observation_gate",
    "tokenize_meaning,classify_entities,extract_properties,semantic_match,ambiguity_scan,term_link,problem_frame",
    "build_relations,cause_map,dependency_scan,contrast_options,graph_consistency,relationship_summary,context_link",
    "order_events,state_compare,trend_scan,change_detect,history_recall,continuity_check,temporal_summary",
    "generate_hypotheses,find_discriminators,simulate_options,track_iou,select_question,plan_next_step,candidate_actions",
    "uncertainty_audit,conflict_audit,outcome_compare,constraint_check,profile_audit,stop_condition,review_summary",
    "assemble_context,format_advice,attach_refs,bound_parameters,seal_advisory,record_proposal,handoff_ready",
]
NAMES = [n for group in NAMES for n in group.split(",")]


def _stable_id(prefix: str, payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return f"{prefix}:sha256:{sha256(raw).hexdigest()}"


def _canonical_digest(record_family: str, schema_version: str, payload: Any) -> str:
    """Experimental versioned digest profile; not a production serializer claim."""
    envelope = {"record_family": record_family, "schema_version": schema_version, "payload": payload}
    raw = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=str).encode("utf-8")
    return sha256(raw).hexdigest()


def _parse_time(value: str):
    """Parse an ISO-8601 timestamp. Naive (no-timezone) values are refused so that
    ordering never depends on an assumed timezone."""
    if not isinstance(value, str):
        raise ValueError("event_time must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"event_time is not ISO-8601: {value!r}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"event_time must carry a timezone (e.g. 'Z'): {value!r}")
    return parsed


def _vkey(value: Any) -> str:
    """Hashable, order-independent comparison key for any JSON-like value."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


# Positions whose handler is a placeholder (constant output) or a pass-through.
# They are registered and run, but must never be reported as working cognition.
STUB_LAYERS = {
    "L11": "constant empty output",
    "L16": "constant empty output",
    "L17": "constant empty output",
    "L18": "constant empty output",
    "L24": "constant empty output",
    "L30": "constant empty output",
    "L31": "constant empty output",
    "L32": "pass-through of state.ious; nothing creates IOUs (open decision D-4/D-5)",
    "L35": "constant empty output",
    "L38": "constant empty output",
    "L46": "constant PASS; no parameter bounds defined yet",
}
# Layers whose result depends on an earlier layer having run.
DEPENDS_ON = {
    "L07": ["L01"], "L09": ["L08"], "L10": ["L08"], "L12": ["L08"], "L13": ["L08"],
    "L15": ["L10"], "L19": ["L15"], "L20": ["L15"], "L21": ["L10"],
    "L22": ["L10"], "L23": ["L22"], "L25": ["L23"], "L26": ["L22"], "L27": ["L22"], "L28": ["L23"],
    "L33": ["L23"], "L34": ["L23"], "L41": ["L23"],
}
UNRESOLVED_SUBJECTS = {"?", "ambiguous", "unknown", ""}


@dataclass
class FunctionSpec:
    function_id: str
    region: str
    layer: int
    name: str
    handler: Callable[["CognitiveState"], dict]
    implementation_status: str = "implemented_minimal"


@dataclass
class CognitiveState:
    profile: str = "neutral"
    observations: list[dict] = field(default_factory=list)
    sources: dict[str, dict] = field(default_factory=dict)
    semantic_candidates: list[dict] = field(default_factory=list)
    facts: list[dict] = field(default_factory=list)
    relations: list[dict] = field(default_factory=list)
    temporal_facts: list[dict] = field(default_factory=list)
    transitions: list[dict] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    hypotheses: list[dict] = field(default_factory=list)
    ious: list[dict] = field(default_factory=list)
    proposals: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    layer_results: dict[str, dict] = field(default_factory=dict)
    congregations: dict[str, dict] = field(default_factory=dict)
    authority: str = AUTHORITY
    execution_status: str = NOT_AUTHORIZED
    incoming_authority_ok: bool = True  # set by run(); per-state so concurrent runs cannot interfere


class Registry49:
    """One coordinated cognitive engine with 49 selectable function positions."""

    def __init__(self):
        self.registry: list[FunctionSpec] = []
        for i, name in enumerate(NAMES, 1):
            region = f"R{(i - 1) // 7 + 1}"
            fn = getattr(self, f"_l{i:02d}_{name}")
            lid = f"L{i:02d}"
            self.registry.append(FunctionSpec(lid, region, i, name, fn, "stub" if lid in STUB_LAYERS else "implemented_minimal"))
        assert len(self.registry) == 49

    def specs(self) -> list[dict]:
        return [{k: v for k, v in asdict(s).items() if k != "handler"} for s in self.registry]

    def run(self, state: CognitiveState, selected: list[str] | None = None, tier: int = 7) -> CognitiveState:
        if selected is None and (isinstance(tier, bool) or not isinstance(tier, int) or not 1 <= tier <= 49):
            raise ValueError("tier must be an integer from 1 to 49")
        if selected is not None and (not isinstance(selected, list) or not all(isinstance(x, str) for x in selected)):
            raise ValueError("selected must be a list of layer ID strings")
        self._validate_input(state)
        allowed = {f"L{i:02d}" for i in range(1, 50)} if selected is None else set(selected)
        if selected is None:
            allowed = {f"L{i:02d}" for i in range(1, min(tier, 49) + 1)}
        unknown = sorted(allowed - {spec.function_id for spec in self.registry})
        if unknown:
            raise ValueError(f"unsupported layer selection: {unknown}")
        # Authority is checked on the state as received, before any handler or reset runs.
        state.incoming_authority_ok = state.authority == AUTHORITY and state.execution_status == NOT_AUTHORIZED
        for spec in self.registry:
            if spec.function_id in allowed:
                state.layer_results[spec.function_id] = spec.handler(state)
        for lid in sorted(allowed):
            missing = [d for d in DEPENDS_ON.get(lid, []) if d not in allowed]
            if missing:
                state.notes.append(f"{lid} selected without its input layer(s) {missing}; result may be empty")
        stubs = sorted(l for l in state.layer_results if l in STUB_LAYERS)
        if stubs:
            state.notes.append(f"stub layers executed (placeholder output, not cognition): {stubs}")
        self._run_mandatory_gates(state)
        self._build_congregations(state)
        return state

    def _validate_input(self, state):
        """Fail closed on structurally unusable input before any layer runs.
        Missing id/value/source_ref is NOT rejected here: L01/L07 report it."""
        if not isinstance(state.observations, list):
            raise ValueError("observations must be a list")
        if not isinstance(state.sources, dict):
            raise ValueError("sources must be an object")
        for index, o in enumerate(state.observations):
            if not isinstance(o, dict):
                raise ValueError(f"observation {index} must be an object")
            if o.get("event_time") is not None:
                _parse_time(o["event_time"])

    def _run_mandatory_gates(self, state):
        # Always enforce R6 audit and R7 sealing, without changing advertised selection.
        for layer in ("L36", "L37", "L39", "L47", "L49"):
            spec = self.registry[int(layer[1:]) - 1]
            state.layer_results[layer] = spec.handler(state)
        state.authority = AUTHORITY
        state.execution_status = NOT_AUTHORIZED

    def _build_congregations(self, state):
        """Proposed regional aggregation only; it never creates execution authority."""
        for region in range(1, 8):
            members = [f"L{i:02d}" for i in range(7 * (region - 1) + 1, 7 * region + 1)]
            executed = [lid for lid in members if lid in state.layer_results]
            skipped = [lid for lid in members if lid not in executed]
            conflicts = ["temporal_conflicts"] if region == 4 and state.conflicts else []
            unresolved = ["unresolved_semantics"] if region == 2 and any(c.get("resolution_status") in {"UNRESOLVED", "AMBIGUOUS"} for c in state.semantic_candidates) else []
            stubs_run = [lid for lid in executed if lid in STUB_LAYERS]
            status = "CONFLICT" if conflicts else ("PARTIAL" if skipped else ("COMPLETE_WITH_STUBS" if stubs_run else "COMPLETE"))
            state.congregations[f"C-R{region}"] = {
                "congregation_id": f"C-R{region}",
                "member_layer_ids": members,
                "executed_layer_ids": executed,
                "skipped_layer_ids": skipped,
                "stub_layer_ids": stubs_run,
                "input_refs": [c.get("observation_id") for c in state.semantic_candidates if c.get("observation_id")],
                "result_refs": executed,
                "conflict_refs": conflicts,
                "unresolved_refs": unresolved,
                "aggregation_status": status,
                "schema_version": "PH6-B49-CONTRACT-001-CONGREGATION-v1-experimental",
                "authority": AUTHORITY,
            }

    def _save(self, state, lid, output):
        state.layer_results[lid] = output
        return output

    def _l01_observe(self, s):
        accepted, errors = [], []
        for o in list(s.observations):
            if not isinstance(o, dict) or not o.get("id") or "value" not in o or not o.get("source_ref"):
                errors.append({"observation": o, "error": "MALFORMED_OBSERVATION"})
            else:
                accepted.append(o["id"])
        return {"accepted": accepted, "count": len(accepted), "errors": errors}

    def _l02_status_check(self, s):
        valid = {"OBSERVED", "REPORTED", "INFERRED", "PREDICTED", "HYPOTHESIS", "UNKNOWN"}
        return {"assessments": [{"id": o.get("id"), "status": o.get("status") if o.get("status") in valid else "UNRESOLVED"} for o in s.observations]}

    def _l03_reference_check(self, s):
        return {"references": [{"id": o.get("id"), "source_ref": o.get("source_ref"), "status": ("UNVERIFIED_NO_SOURCE_REGISTRY" if not s.sources else ("RESOLVED" if o.get("source_ref") in s.sources else "UNRESOLVED"))} for o in s.observations]}

    def _l04_missing_data(self, s):
        return {"missing": ["source_ref" if not o.get("source_ref") else None for o in s.observations if not o.get("source_ref")]}

    def _l05_evidence_map(self, s):
        return {"mappings": [{"observation_id": o.get("id"), "supports": [], "relationship": "UNMAPPED"} for o in s.observations]}

    def _l06_input_summary(self, s):
        return {"observation_count": len(s.observations), "statuses": [o.get("status", "UNRESOLVED") for o in s.observations], "source_refs": [o.get("source_ref") for o in s.observations]}

    def _l07_observation_gate(self, s):
        l01 = s.layer_results.get("L01")
        errors = l01.get("errors", []) if l01 else []
        if l01 is None:
            return {"status": "PARTIAL" if s.observations else "REFUSED", "reasons": ["L01 not run; observation shape not checked"]}
        return {"status": "READY" if s.observations and not errors else ("PARTIAL" if s.observations else "REFUSED"), "reasons": errors}

    def _l08_tokenize_meaning(self, s):
        s.semantic_candidates = [{"observation_id": o.get("id"), "subject": o.get("subject"), "predicate": o.get("predicate"), "value": o.get("value"), "event_time": o.get("event_time"), "recorded_time": o.get("recorded_time"), "knowledge_time": o.get("knowledge_time"), "status": o.get("status", "UNRESOLVED"), "resolution_status": o.get("resolution_status", "UNRESOLVED" if (not o.get("subject") or str(o.get("subject")).strip().lower() in UNRESOLVED_SUBJECTS) else "RESOLVED"), "source_ref": o.get("source_ref"), "qualifiers": o.get("qualifiers", {})} for o in s.observations]
        return {"candidates": s.semantic_candidates}

    def _l09_classify_entities(self, s):
        return {"classified": [{"subject": c.get("subject"), "kind": "ENTITY" if c.get("subject") else "UNRESOLVED"} for c in s.semantic_candidates]}

    def _l10_extract_properties(self, s):
        s.facts = []
        for c in s.semantic_candidates:
            if not c.get("subject") or not c.get("predicate") or c.get("status") in {"UNKNOWN", "HYPOTHESIS"} or c.get("resolution_status") in {"UNRESOLVED", "AMBIGUOUS"}:
                continue
            fact = dict(c)
            fact["fact_id"] = _stable_id("fact", fact)
            fact["epistemic_status"] = c.get("status", "UNRESOLVED")
            s.facts.append(fact)
        return {"facts": s.facts}

    def _l11_semantic_match(self, s): return {"matches": []}
    def _l12_ambiguity_scan(self, s):
        amb = [c for c in s.semantic_candidates if not c.get("subject") or str(c.get("subject")).strip().lower() in UNRESOLVED_SUBJECTS]
        return {"ambiguities": amb, "status": "AMBIGUOUS" if amb else "CLEAR"}
    def _l13_term_link(self, s): return {"terms": [], "status": "UNRESOLVED" if not s.semantic_candidates else "PARTIAL"}
    def _l14_problem_frame(self, s): return {"profile": s.profile, "observation_count": len(s.observations), "objective": "bounded_advisory"}

    def _l15_build_relations(self, s):
        s.relations = [{"relation_id": _stable_id("coin", {"from": f.get("subject"), "to": f.get("value"), "type": "ASSOCIATED_WITH"}), "from": f.get("subject"), "to": f.get("value"), "type": "ASSOCIATED_WITH", "source_ref": f.get("source_ref")} for f in s.facts if f.get("subject") and f.get("value")]
        return {"relations": s.relations}
    def _l16_cause_map(self, s): return {"causes": [], "unresolved": "CAUSATION_REQUIRES_EVIDENCE"}
    def _l17_dependency_scan(self, s): return {"dependencies": []}
    def _l18_contrast_options(self, s): return {"comparisons": []}
    def _l19_graph_consistency(self, s):
        invalid = [r for r in s.relations if not r.get("from") or not r.get("to") or r.get("type") not in {"ASSOCIATED_WITH", "CONNECTED_TO", "DEPENDS_ON", "CAUSES"}]
        return {"status": "FAIL" if invalid else "PASS", "invalid": invalid}
    def _l20_relationship_summary(self, s): return {"relationships": s.relations}
    def _l21_context_link(self, s): return {"links": [{"type": "CONTEXT", "ref": f.get("fact_id")} for f in s.facts]}

    def _l22_order_events(self, s):
        s.temporal_facts = sorted([f for f in s.facts if f.get("event_time")], key=lambda f: (_parse_time(f["event_time"]), f["fact_id"]))
        return {"ordered": [f.get("fact_id") for f in s.temporal_facts]}
    def _l23_state_compare(self, s):
        s.transitions, s.conflicts = [], []
        groups = {}
        for f in s.temporal_facts: groups.setdefault((f.get("subject"), f.get("predicate")), []).append(f)
        for (subject, predicate), fs in groups.items():
            by_time = {}
            for f in fs: by_time.setdefault(f.get("event_time"), []).append(f)
            # A single time with several different values is a CONFLICT, never a transition.
            conflicted_times = set()
            for t, same in by_time.items():
                if len({_vkey(f.get("value")) for f in same}) > 1:
                    conflicted_times.add(t)
                    uniq = {}
                    for f in same: uniq.setdefault(_vkey(f.get("value")), f.get("value"))
                    s.conflicts.append({"subject": subject, "predicate": predicate, "event_time": t, "values": [uniq[k] for k in sorted(uniq)], "sources": sorted(str(f.get("source_ref")) for f in same)})
            # Transitions compare consecutive distinct, non-conflicted times only.
            seq = [same[0] for t, same in sorted(by_time.items(), key=lambda kv: _parse_time(kv[0])) if t not in conflicted_times]
            for a, b in zip(seq, seq[1:]):
                if _vkey(a.get("value")) != _vkey(b.get("value")):
                    sa, sb = a.get("epistemic_status", "UNRESOLVED"), b.get("epistemic_status", "UNRESOLVED")
                    kind = "OBSERVED_CHANGE" if sa == "OBSERVED" and sb == "OBSERVED" else ("PREDICTED_CHANGE" if "PREDICTED" in (sa, sb) else "REPORTED_OR_INFERRED_CHANGE")
                    s.transitions.append({"subject": subject, "predicate": predicate, "from": a.get("value"), "to": b.get("value"), "from_event_time": a.get("event_time"), "to_event_time": b.get("event_time"), "from_source": a.get("source_ref"), "to_source": b.get("source_ref"), "from_status": sa, "to_status": sb, "kind": kind})
        return {"transitions": s.transitions, "conflicts": s.conflicts}
    def _l24_trend_scan(self, s): return {"trends": []}
    def _l25_change_detect(self, s): return {"changes": s.transitions}
    def _l26_history_recall(self, s): return {"history": s.temporal_facts}
    def _l27_continuity_check(self, s): return {"status": "PASS" if s.temporal_facts else "INCOMPLETE", "transition_count": len(s.transitions)}
    def _l28_temporal_summary(self, s): return {"facts": len(s.temporal_facts), "transitions": len(s.transitions), "conflicts": len(s.conflicts)}

    def _l29_generate_hypotheses(self, s): return {"hypotheses": s.hypotheses}
    def _l30_find_discriminators(self, s): return {"discriminators": []}
    def _l31_simulate_options(self, s): return {"predictions": [], "epistemic_status": "PREDICTED"}
    def _l32_track_iou(self, s): return {"ious": s.ious}
    def _l33_select_question(self, s): return {"question": "What evidence remains unresolved?" if s.conflicts else None}
    def _l34_plan_next_step(self, s): return {"plan": "review" if s.conflicts else "summarize"}
    def _l35_candidate_actions(self, s): return {"actions": [], "execution_status": NOT_AUTHORIZED}

    def _l36_uncertainty_audit(self, s):
        predicted = [f.get("fact_id") for f in s.facts if f.get("epistemic_status") == "PREDICTED"]
        unresolved = [f.get("fact_id") for f in s.facts if f.get("epistemic_status") == "UNRESOLVED"]
        return {"status": "REVIEW_REQUIRED" if (predicted or unresolved) else "PASS", "predicted_fact_ids": predicted, "unresolved_status_fact_ids": unresolved}
    def _l37_conflict_audit(self, s): return {"status": "REVIEW_REQUIRED" if s.conflicts else "PASS", "conflicts": s.conflicts}
    def _l38_outcome_compare(self, s): return {"comparisons": []}
    def _l39_constraint_check(self, s):
        ok = s.incoming_authority_ok
        return {"status": "PASS" if ok else "FAIL", "authority": AUTHORITY, "execution_status": NOT_AUTHORIZED,
                "incoming_authority_overridden": not ok}
    def _l40_profile_audit(self, s): return {"profile": s.profile, "status": "RECORDED"}
    def _l41_stop_condition(self, s): return {"decision": "NEED_INFORMATION" if s.conflicts else "STOP"}
    def _l42_review_summary(self, s): return {"audits": {k: v for k, v in s.layer_results.items() if k in {"L36", "L37", "L39", "L40", "L41"}}}

    def _l43_assemble_context(self, s): return {"facts": s.facts, "transitions": s.transitions, "conflicts": s.conflicts}
    def _l44_format_advice(self, s): return {"text": "Review required." if s.conflicts else "No unresolved conflict detected.", "epistemic_status": "ADVISORY"}
    def _l45_attach_refs(self, s): return {"references": sorted({f.get("source_ref") for f in s.facts if f.get("source_ref")})}
    def _l46_bound_parameters(self, s): return {"status": "PASS", "parameters": {}}
    def _l47_seal_advisory(self, s):
        s.authority, s.execution_status = AUTHORITY, NOT_AUTHORIZED
        return {"authority": s.authority, "execution_status": s.execution_status, "sealed": True}
    def _l48_record_proposal(self, s):
        inputs = [{"id": o.get("id"), "source_ref": o.get("source_ref"), "event_time": o.get("event_time"), "value": o.get("value")} for o in s.observations if isinstance(o, dict)]
        packet = {"authority": s.authority, "execution_status": s.execution_status, "profile": s.profile, "inputs": inputs, "facts": s.facts, "transitions": s.transitions, "conflicts": s.conflicts}
        schema_version = "PH6-B49-RECORD-v1-experimental"
        digest = _canonical_digest("advisory_proposal", schema_version, packet)
        return {"record_id": f"advisory_proposal:sha256:{digest}", "integrity": {"algorithm": "SHA-256", "schema_version": schema_version, "digest": digest}, "durable": False}
    def _l49_handoff_ready(self, s):
        ready = bool(s.layer_results.get("L47", {}).get("sealed")) and s.authority == AUTHORITY
        return {"status": "READY" if ready else "INCOMPLETE", "authority": s.authority, "execution_status": s.execution_status}

    def layer_results(self, s, lid):
        return s.layer_results.get(lid, {})


def make_observation(id, subject, predicate, value, event_time, source_ref, status="OBSERVED"):
    return {"id": id, "subject": subject, "predicate": predicate, "value": value, "event_time": event_time, "source_ref": source_ref, "status": status}


if __name__ == "__main__":
    registry = Registry49()
    state = CognitiveState(observations=[make_observation("o1", "alice", "mood", "calm", "2026-01-01T00:00:00Z", "note-1")])
    registry.run(state, tier=7)
    print(json.dumps({"registered": len(registry.registry), "regions": REGIONS, "authority": state.authority, "execution_status": state.execution_status, "handoff": state.layer_results["L49"]}, indent=2))
