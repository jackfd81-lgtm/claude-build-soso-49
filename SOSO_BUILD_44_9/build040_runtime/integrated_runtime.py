"""Integrated Cognitive Runtime for Build 44.3 (Designation: 44.3-RMMA-ICR-3).

Synchronized causal execution cycle connecting native Lower49/Higher49 callables
(contract.functions025.OPERATIONS), SoSoCloset / SoSoContinuity / SoSoSuitRuntime,
governed Big49/Small49 memory, and M01-M14 RMMA mechanisms.
"""
from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from contract.functions025 import OPERATIONS
from crampu.build030_bridge import Merged49BrainsCramAdapter
from crampu.controller import CRAMPUMemoryController
from .closet import SoSoCloset
from .governed_rmma import (
    ContextConditionedCircuitSelector,
    IOUObligationStore,
    RelationalAnchorStore,
    RelationshipRestraintValidator,
    SemanticAdmissionController,
    Small49GenerationManager,
    WormholeResolver,
    WormholeSeal,
    audit_98_slot_census,
    compete_motion_models,
)
from .soso_continuity import SoSoContinuity
from .suit_runtime import SoSoSuitRuntime


class IntegratedCognitiveRuntime:
    """44.3-RMMA-ICR-3 causal cooperative runtime with conditional slot activation & restraint."""

    DESIGNATION = "44.3-RMMA-ICR-3"

    def __init__(
        self,
        closet: Any,
        agent_id: str,
        *,
        active_budget: int = 8,
        dormant_budget: int = 16,
    ) -> None:
        self.closet = closet
        self.suit = closet.suit
        self.continuity = closet.continuity
        self.agent_id = agent_id
        self.restraint = RelationshipRestraintValidator()
        self.admission = SemanticAdmissionController(
            active_budget=active_budget,
            dormant_budget=dormant_budget,
        )
        self.anchors = RelationalAnchorStore(self.suit, agent_id, restraint=self.restraint)
        self.iou_store = IOUObligationStore(self.continuity)
        self.circuit_selector = ContextConditionedCircuitSelector(
            suit=self.suit,
            agent_id=agent_id,
            best_effort_persist=True,
        )
        self.generations = Small49GenerationManager(
            threshold=0.8,
            slot_limit=64,
            suit=self.suit,
            agent_id=agent_id,
            continuity=self.continuity,
            small49_base_index=16,
            generation_window=8,
            best_effort_suit_seal=True,
        )
        self.wormholes = WormholeResolver(self.suit, restraint=self.restraint)

    def _invoke_slot(
        self,
        trace: list[dict[str, Any]],
        slot_id: str,
        relationship: str,
        reason: str,
        *args: Any,
    ) -> Any:
        fn = OPERATIONS[slot_id]
        t0 = time.perf_counter_ns()
        try:
            out = fn(*args)
            status = "COMPLETED"
        except Exception:
            trace.append({
                "seq": len(trace) + 1,
                "slot_id": slot_id,
                "callable_name": getattr(fn, "__name__", str(fn)),
                "relationship": relationship,
                "state": "FAILED",
                "reason": reason,
                "duration_ns": max(0, time.perf_counter_ns() - t0),
                "authority": 0,
            })
            raise
        trace.append({
            "seq": len(trace) + 1,
            "slot_id": slot_id,
            "callable_name": getattr(fn, "__name__", str(fn)),
            "relationship": relationship,
            "state": "ACTIVE",
            "status": status,
            "reason": reason,
            "duration_ns": max(0, time.perf_counter_ns() - t0),
            "authority": 0,
        })
        return out

    @staticmethod
    def _record_inactive(
        inactive: list[dict[str, Any]],
        slot_id: str,
        state: str,
        reason: str,
    ) -> None:
        inactive.append({
            "slot_id": slot_id,
            "state": state,
            "reason": reason,
            "authority": 0,
        })

    def _governed_read(
        self,
        tx_log: list[dict[str, Any]],
        family: str,
        index: int,
        reason: str,
    ) -> dict[str, Any]:
        rec = self.suit.execute_memory_read(self.agent_id, family, index)
        raw_bytes = len(json.dumps(rec.get("payload", {}), sort_keys=True, default=str).encode("utf-8"))
        tx_log.append({
            "op": "READ",
            "family": family,
            "index": index,
            "revision": rec.get("revision"),
            "sha256": rec.get("sha256") or (rec.get("cool_reference") or {}).get("sha256"),
            "serialized_bytes": raw_bytes,
            "reason": reason,
            "authority": 0,
        })
        return rec

    def _governed_write(
        self,
        tx_log: list[dict[str, Any]],
        family: str,
        index: int,
        payload: dict[str, Any],
        *,
        bucket: str = "active",
        reason: str,
    ) -> dict[str, Any]:
        raw_bytes = len(json.dumps(payload, sort_keys=True, default=str).encode("utf-8"))
        commit_rec, ptr = self.suit.execute_memory_write(
            self.agent_id, family, index, payload, bucket=bucket
        )
        tx_log.append({
            "op": "WRITE",
            "family": family,
            "index": index,
            "bucket": bucket,
            "revision": commit_rec.get("revision"),
            "sha256": commit_rec.get("sha256") or commit_rec.get("record_sha256"),
            "serialized_bytes": raw_bytes,
            "pointer": ptr.record_id,
            "reason": reason,
            "authority": 0,
        })
        return commit_rec

    @staticmethod
    def _extract_relevant_memory_observations(
        retrieved_records: list[dict[str, Any]],
        wormhole_results: list[dict[str, Any]],
        expected_subject: str | None,
    ) -> list[dict[str, Any]]:
        """Extract non-stale, subject-relevant observations from retrieved Big49/Small49 records."""
        mem_obs: list[dict[str, Any]] = []
        for rec in retrieved_records:
            payload = rec.get("payload") or {}
            if payload.get("stale"):
                continue
            for obs in payload.get("observations", []):
                if expected_subject is None or obs.get("subject") == expected_subject:
                    mem_obs.append(dict(obs))
        for wh in wormhole_results:
            payload = wh.get("payload") or {}
            if payload.get("stale"):
                continue
            for obs in payload.get("observations", []):
                if expected_subject is None or obs.get("subject") == expected_subject:
                    mem_obs.append(dict(obs))
        return mem_obs

    def execute_cycle(
        self,
        *,
        task_id: str,
        goal: str,
        observations: list[dict[str, Any]],
        rules: list[dict[str, Any]] | None = None,
        candidate_hypotheses: dict[str, dict[str, Any]] | None = None,
        observed_features: dict[str, Any] | None = None,
        kinematic_points: list[tuple[float, float, float]] | None = None,
        memory_reads: list[tuple[str, int, str]] | None = None,
        wormhole_seals: list[tuple[WormholeSeal, dict[str, Any]]] | None = None,
        delta_check: dict[str, Any] | None = None,
        small49_context_index: int | None = None,
        preference: list[int] | None = None,
        independent_grade: float | None = None,
        expected_subject: str | None = None,
    ) -> dict[str, Any]:
        """Execute one causally ordered, instrumented cognitive cycle."""
        t_wall0 = time.perf_counter_ns()
        t_cpu0 = time.process_time_ns()

        # 1. Preserve raw observations & start continuity session
        preserved_observations = [dict(o) for o in observations]
        self.continuity.start_session(task_id, goal)
        gen_id = self.generations.allocate_for_task(task_id, plan_length=max(1, len(preserved_observations)))

        invoked: list[dict[str, Any]] = []
        inactive: list[dict[str, Any]] = []
        rel_edges: list[dict[str, Any]] = []
        tx_log: list[dict[str, Any]] = []
        restraint_decisions: list[dict[str, Any]] = []

        # 2. Extract observable context & perform Semantic Admission BEFORE discretionary work
        ctx_desc = self.circuit_selector.extract_context_descriptor(preserved_observations)
        adm_items = [
            {
                "id": str(obs.get("event_id") or f"{task_id}:obs:{idx}"),
                "has_open_obligation": bool(obs.get("uncertain", False)),
                "obligation_stage": "OPEN",
                "urgency": 0.9 if obs.get("uncertain") else 0.6,
                "relevance": 0.85,
                "cost": 1,
                "idx": idx,
            }
            for idx, obs in enumerate(preserved_observations)
        ]
        admission = self.admission.admit(adm_items) if adm_items else self.admission.admit([])
        admitted_indices = sorted(item["idx"] for item in admission["active"])
        admitted_obs = [preserved_observations[i] for i in admitted_indices]
        deferred_obs = [
            preserved_observations[item["idx"]]
            for item in (admission["dormant"] + admission["not_admitted"])
        ]

        # 3. Retrieve justified qualified memory & wormholes BEFORE circuit execution & synthesis
        retrieved_records: list[dict[str, Any]] = []
        if memory_reads:
            for fam, idx, reason in memory_reads:
                retrieved_records.append(self._governed_read(tx_log, fam, idx, reason))
        else:
            restraint_decisions.append({
                "mechanism": "MEMORY_READ",
                "invoked": False,
                "reason": "Restrained: no memory_reads requested or justified",
            })

        wormhole_results: list[dict[str, Any]] = []
        if wormhole_seals:
            for seal, ctx in wormhole_seals:
                wh = self.wormholes.resolve(seal, agent_id=self.agent_id, current_context=ctx)
                wormhole_results.append(wh)
                tx_log.append({
                    "op": "WORMHOLE_READ",
                    "family": seal.destination_family,
                    "index": seal.destination_index,
                    "revision": wh["revision"],
                    "sha256": wh["sha256"],
                    "blocks_traversed": wh["blocks_traversed"],
                    "serialized_bytes": len(json.dumps(wh["payload"], sort_keys=True, default=str).encode("utf-8")),
                    "reason": f"Wormhole {seal.wormhole_class}:{seal.wormhole_id}",
                    "authority": 0,
                })

        inferred_subj = expected_subject
        if inferred_subj is None and admitted_obs:
            inferred_subj = admitted_obs[0].get("subject")
        mem_obs = self._extract_relevant_memory_observations(retrieved_records, wormhole_results, inferred_subj)
        effective_obs = admitted_obs + mem_obs

        # 4. Register materially distinct executable circuits & SELECT BEFORE EXECUTION
        state: dict[str, Any] = {
            "parsed": {"accepted": [], "rejected": []},
            "clarification": None,
            "facts": [],
            "temporal": {"groups": [], "undated": []},
            "conflicts": [],
            "decision": {"status": "ABSTAIN", "support": [], "reason": "no observations"},
            "inferred": None,
            "cause_eval": None,
            "gaps": None,
            "selected_gap": None,
        }

        def _circuit_lower_higher_cooperative(inp: dict[str, Any]) -> dict[str, Any]:
            obs_in = inp["observations"]
            parsed = self._invoke_slot(invoked, "L03", "SEQUENCE", "Parse admitted + memory observations", obs_in)
            state["parsed"] = parsed
            accepted = parsed.get("accepted", [])
            rejected = parsed.get("rejected", [])
            if rejected:
                state["clarification"] = self._invoke_slot(
                    invoked, "L05", "CONDITIONAL_DISINHIBIT",
                    f"Disinhibited by {len(rejected)} L03 rejection(s)", rejected,
                )
                rel_edges.append({"from": "L03", "to": "L05", "relation": "DISINHIBIT"})
                self.iou_store.open_obligation(f"iou:clarify:{task_id}", task_id, "Clarify rejected observations")
            else:
                self._record_inactive(inactive, "L05", "PASSIVE", "Zero observation rejections; clarification restrained")

            if accepted:
                entities_res = self._invoke_slot(invoked, "L04", "SEQUENCE", "Normalize entities", accepted)
                rel_edges.append({"from": "L03", "to": "L04", "relation": "SEQUENCE"})
                facts = self._invoke_slot(invoked, "L16", "SEQUENCE", "Extract canonical relations", entities_res["index"])
                state["facts"] = facts
                rel_edges.append({"from": "L04", "to": "L16", "relation": "SEQUENCE"})
                temporal_res = self._invoke_slot(invoked, "L22", "SEQUENCE", "Group observations by timestamp", accepted)
                state["temporal"] = temporal_res
                dated = [row for grp in temporal_res["groups"] for row in grp["rows"]]
                pairs = self._invoke_slot(invoked, "L17", "SEQUENCE", "Compare dated propositions", dated)
                conflicts_res = self._invoke_slot(invoked, "L18", "SEQUENCE", "Detect contradictions", pairs)
                state["conflicts"] = conflicts_res
                blocked = bool(temporal_res["undated"])
                state["decision"] = self._invoke_slot(
                    invoked, "L31", "SEQUENCE", "Evaluate evidential sufficiency",
                    accepted, conflicts_res, blocked,
                )
                rel_edges.append({"from": "L18", "to": "L31", "relation": "SEQUENCE"})
            else:
                for sid in ("L04", "L16", "L22", "L17", "L18", "L31"):
                    self._record_inactive(inactive, sid, "INHIBITED", "No accepted observations from L03")

            if rules and state["facts"]:
                premises = {f"{f['subject']}:{f['predicate']}:{f['value']}" for f in state["facts"] if not f.get("negated")}
                state["inferred"] = self._invoke_slot(invoked, "U06", "CONDITIONAL_ACTIVATION", "Forward-chain rules", premises, rules)
            else:
                self._record_inactive(inactive, "U06", "PASSIVE", "No forward-chaining rules supplied")

            hyps = dict(candidate_hypotheses or {})
            self._record_inactive(inactive, "U07", "PASSIVE", "Hypothesis templates not required")
            if hyps and (state["conflicts"] or observed_features):
                state["cause_eval"] = self._invoke_slot(
                    invoked, "U13", "OPPOSITION_EXAMINATION",
                    "Opposition/consistency check", hyps, dict(observed_features or {}),
                )
                if state["conflicts"]:
                    rel_edges.append({"from": "L18", "to": "U13", "relation": "OPPOSE"})
                if state["facts"] and state["temporal"]["groups"]:
                    rel_edges.append({"from": "L16+L22", "to": "U13", "relation": "JOIN"})
            else:
                self._record_inactive(inactive, "U13", "PASSIVE", "No hypothesis conflict or consistency check justified")

            if hyps:
                gaps_res = self._invoke_slot(invoked, "U11", "COMPLEMENT", "Identify discriminating features", hyps, dict(observed_features or {}))
                state["gaps"] = gaps_res
                if gaps_res:
                    state["selected_gap"] = self._invoke_slot(invoked, "U12", "SEQUENCE", "Select discriminating feature", gaps_res, list(preference or [1, 1]))
                    rel_edges.append({"from": "U11", "to": "U12", "relation": "SEQUENCE"})
                else:
                    self._record_inactive(inactive, "U12", "PASSIVE", "No discriminating gaps found by U11")
            else:
                self._record_inactive(inactive, "U11", "PASSIVE", "No competing hypotheses to partition")
                self._record_inactive(inactive, "U12", "PASSIVE", "U11 inactive")
            return state

        def _circuit_higher49_abstain(inp: dict[str, Any]) -> dict[str, Any]:
            hyps = dict(candidate_hypotheses or {})
            obs_map = dict(observed_features or {})
            for sid in ("L03", "L04", "L05", "L16", "L17", "L18", "L22", "L31"):
                self._record_inactive(inactive, sid, "INHIBITED", "Higher49 gap-only circuit selected")
            state["gaps"] = self._invoke_slot(invoked, "U11", "COMPLEMENT", "Identify gaps without observations", hyps, obs_map)
            if state["gaps"]:
                state["selected_gap"] = self._invoke_slot(invoked, "U12", "SEQUENCE", "Select gap", state["gaps"], list(preference or [1, 1]))
            else:
                self._record_inactive(inactive, "U12", "PASSIVE", "No gaps")
            state["cause_eval"] = self._invoke_slot(invoked, "U13", "OPPOSITION_EXAMINATION", "Consistency check", hyps, obs_map)
            for sid in ("U06", "U07"):
                self._record_inactive(inactive, sid, "PASSIVE", "Not invoked in gap-only circuit")
            return state

        self.circuit_selector.register_circuit("CIRCUIT_LOWER_HIGHER_COOPERATIVE", _circuit_lower_higher_cooperative)
        self.circuit_selector.register_circuit("CIRCUIT_HIGHER49_GAP_EXAM", _circuit_higher49_abstain)
        preferred = "CIRCUIT_LOWER_HIGHER_COOPERATIVE" if effective_obs else "CIRCUIT_HIGHER49_GAP_EXAM"
        ordered = [preferred, "CIRCUIT_HIGHER49_GAP_EXAM" if preferred == "CIRCUIT_LOWER_HIGHER_COOPERATIVE" else "CIRCUIT_LOWER_HIGHER_COOPERATIVE"]
        sel_circuit = self.circuit_selector.select_for_context(
            ctx_desc,
            ordered,
            allow_exploration=True,
            fallback_circuit=preferred,
        )
        selected_cid = sel_circuit["selected_circuit"] or preferred
        t_exec0 = time.perf_counter()
        self.circuit_selector._circuits[selected_cid]({"observations": effective_obs})
        exec_wall_s = max(0.0, time.perf_counter() - t_exec0)

        for sid in ("U14", "U15"):
            self._record_inactive(inactive, sid, "PASSIVE", "Offline learning/transfer not invoked in single cycle")

        # 5. Computational Restraint on Mathematical Fitting (M01)
        math_fit = None
        if kinematic_points:
            math_fit = compete_motion_models(kinematic_points, held_out_count=2, max_acceptable_rmse=2.0)
            restraint_decisions.append({"mechanism": "M01_MATH_FIT", "invoked": True, "reason": "Kinematic points provided"})
        else:
            restraint_decisions.append({
                "mechanism": "M01_MATH_FIT",
                "invoked": False,
                "reason": "Restrained: non-kinematic/symbolic input does not justify mathematical fitting",
            })

        # 6. Consequential Difference Examination & Bounded Re-Examination BEFORE final synthesis
        delta_result = None
        if delta_check is not None:
            delta_args = {k: v for k, v in delta_check.items() if k != "reexamine_on_consequential"}
            delta_result = self.anchors.evaluate_delta(**delta_args)
            if delta_result["consequential"]:
                self.iou_store.open_obligation(
                    f"iou:delta:{task_id}",
                    task_id,
                    f"Examine consequential {delta_result['difference_kind']} delta: {delta_result['branch_reason']}",
                )
                # Trigger bounded re-examination via U13 if not already invoked
                if state["cause_eval"] is None:
                    re_hyps = dict(candidate_hypotheses or {"prior_regime": delta_args.get("expected_context", {})})
                    re_obs = dict(delta_args.get("observed_context") or observed_features or {})
                    state["cause_eval"] = self._invoke_slot(
                        invoked, "U13", "RESIDUAL_REEXAMINATION",
                        f"Triggered by consequential {delta_result['difference_kind']} delta",
                        re_hyps, re_obs,
                    )
                    rel_edges.append({"from": "DELTA_BRANCH", "to": "U13", "relation": "CONDITIONAL_ACTIVATION"})
                if delta_check.get("reexamine_on_consequential"):
                    state["decision"] = {
                        "status": "ABSTAIN",
                        "support": [],
                        "reason": f"consequential_{delta_result['difference_kind'].lower()}_delta_requires_reexamination",
                    }

        # 7. Final L31 -> U16 Qualified Synthesis Boundary
        synthesized = self._invoke_slot(
            invoked, "U16", "QUALIFIED_SYNTHESIS",
            "L31-to-U16 qualified synthesis boundary",
            state["decision"], state["parsed"].get("accepted", []),
        )
        rel_edges.append({"from": "L31", "to": "U16", "relation": "QUALIFIED_SYNTHESIS"})

        # 8. Real Measurements & Qualified Learning (never synthetic q/t/r/u)
        measured_r = float(sum(1 for t in tx_log if "READ" in t["op"]) + len(invoked))
        measured_u = 0.0 if synthesized["status"] == "SUPPORTED" else 1.0
        if independent_grade is not None:
            q_val = float(independent_grade)
            self.circuit_selector.record_outcome(ctx_desc, selected_cid, q=q_val, t=exec_wall_s, r=measured_r, u=measured_u)
            learning_recorded = True
            quality_source = "INDEPENDENT_GRADE"
        else:
            q_val = None
            learning_recorded = False
            quality_source = "UNKNOWN_UNVERIFIED"

        # 9. Optional Governed Small49 Context Persistence & Continuity
        if small49_context_index is not None:
            s49_payload = {
                "record_id": f"task:{task_id}",
                "task_id": task_id,
                "status": synthesized["status"],
                "gen": gen_id,
                "context_descriptor": list(ctx_desc),
                "authority": 0,
            }
            self._governed_write(
                tx_log, "SMALL49", small49_context_index, s49_payload,
                bucket="active", reason="Persist active task synthesis summary",
            )

        self.continuity.record_event(
            task_id,
            "CLAIM",
            "soso:integrated_cycle",
            {
                "designation": self.DESIGNATION,
                "status": synthesized["status"],
                "selected_circuit": selected_cid,
                "invoked_slots": [x["slot_id"] for x in invoked],
                "generation": gen_id,
            },
        )

        # 10. Live 98-Slot Census from actual invoked slots
        census = audit_98_slot_census(executed_slots=[x["slot_id"] for x in invoked])
        wall_ns = max(0, time.perf_counter_ns() - t_wall0)
        cpu_ns = max(0, time.process_time_ns() - t_cpu0)

        return {
            "designation": self.DESIGNATION,
            "task_id": task_id,
            "generation": gen_id,
            "preserved_observations": preserved_observations,
            "deferred_observations": deferred_obs,
            "admission": admission,
            "parsed": state["parsed"],
            "clarification": state["clarification"],
            "conflicts": state["conflicts"],
            "decision": state["decision"],
            "synthesized": synthesized,
            "inferred": state["inferred"],
            "cause_eval": state["cause_eval"],
            "gaps": state["gaps"],
            "selected_gap": state["selected_gap"],
            "math_fit": math_fit,
            "delta_result": delta_result,
            "retrieved_records": retrieved_records,
            "wormhole_results": wormhole_results,
            "circuit_selection": sel_circuit,
            "executed_circuit": selected_cid,
            "instrumentation": {
                "invoked_slots": invoked,
                "inactive_slots": inactive,
                "functional_relationships": rel_edges,
                "restraint_decisions": restraint_decisions,
                "memory_transactions": tx_log,
                "memory_reads": sum(1 for t in tx_log if "READ" in t["op"]),
                "memory_writes": sum(1 for t in tx_log if t["op"] == "WRITE"),
                "total_serialized_bytes": sum(t.get("serialized_bytes", 0) for t in tx_log),
                "wall_time_ns": wall_ns,
                "cpu_time_ns": cpu_ns,
                "verified_quality": q_val,
                "quality_source": quality_source,
                "learning_recorded": learning_recorded,
                "circuit_persist_status": self.circuit_selector.persistence_status(),
                "model_tokens": None,  # Explicitly unavailable without live LLM
            },
            "census": census,
            "authority": 0,
        }

    @staticmethod
    def run_comparative_arms(
        *,
        task_prefix: str,
        goal: str,
        observations: list[dict[str, Any]],
        seed_memory_fn: Callable[[SoSoSuitRuntime, str], None] | None = None,
        relevant_reads: list[tuple[str, int, str]] | None = None,
        shuffled_reads: list[tuple[str, int, str]] | None = None,
        candidate_hypotheses: dict[str, dict[str, Any]] | None = None,
        observed_features: dict[str, Any] | None = None,
        expected_subject: str | None = None,
    ) -> dict[str, Any]:
        """Run isolated comparative arms (each in its own fresh TempDir & SQLite handles)."""
        arm_specs: list[tuple[str, dict[str, Any]]] = [
            ("ARM_C_FIXED_PATHWAY", {"memory_reads": None, "candidate_hypotheses": None, "observed_features": None}),
            ("ARM_D_ORDINARY_MEMORY", {"memory_reads": relevant_reads, "candidate_hypotheses": None, "observed_features": None}),
            ("ARM_F_ADAPTIVE_RELATIONSHIPS", {"memory_reads": None, "candidate_hypotheses": candidate_hypotheses, "observed_features": observed_features}),
            ("ARM_G_COMBINED_QUALIFIED", {"memory_reads": relevant_reads, "candidate_hypotheses": candidate_hypotheses, "observed_features": observed_features}),
            ("ARM_H_SHUFFLED_MEMORY_CONTROL", {"memory_reads": shuffled_reads, "candidate_hypotheses": None, "observed_features": None}),
        ]

        results: dict[str, dict[str, Any]] = {
            "ARM_A_LLM_ONLY": {"status": "UNAVAILABLE_NO_LIVE_MODEL", "model_tokens": None, "authority": 0},
            "ARM_B_LLM_HISTORY": {"status": "UNAVAILABLE_NO_LIVE_MODEL", "model_tokens": None, "authority": 0},
        }
        for arm_name, cfg in arm_specs:
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                ctrl = CRAMPUMemoryController(tmp / "warm", tmp / "cool", "admin-token-0123456789abcdef")
                for bid in list(range(0, 10)) + list(range(1600, 1620)):
                    ctrl.register_block_owner(bid, "L01", "admin-token-0123456789abcdef")
                adapter = Merged49BrainsCramAdapter(ctrl, tmp / "brains")
                suit = SoSoSuitRuntime(adapter)
                suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)), max_steps=500)
                continuity = SoSoContinuity(tmp / "continuity.sqlite3")
                try:
                    if seed_memory_fn is not None:
                        seed_memory_fn(suit, "L01")
                    closet = SoSoCloset(continuity, suit)
                    icr = IntegratedCognitiveRuntime(closet, "L01")
                    tid = f"{task_prefix}:{arm_name.lower()}"
                    out = icr.execute_cycle(
                        task_id=tid,
                        goal=goal,
                        observations=observations,
                        expected_subject=expected_subject,
                        **cfg,
                    )
                    open_ious = IOUObligationStore(continuity).list_open(tid)
                    results[arm_name] = {
                        "synthesized": out["synthesized"],
                        "evidence_refs": out["synthesized"].get("presented_sources", {}),
                        "executed_circuit": out["executed_circuit"],
                        "invoked_slots": out["instrumentation"]["invoked_slots"],
                        "memory_transactions": out["instrumentation"]["memory_transactions"],
                        "wall_time_ns": out["instrumentation"]["wall_time_ns"],
                        "cpu_time_ns": out["instrumentation"]["cpu_time_ns"],
                        "model_tokens": out["instrumentation"]["model_tokens"],
                        "open_ious": open_ious,
                        "authority": 0,
                    }
                finally:
                    suit.close()
                    continuity.close()

        return {"arms": results, "authority": 0}
