"""Context-first experience reconciliation & procedural continuity (Build 44.3).

Implements:
  Phase A: Situational awareness (direct observations vs interpretations)
  Phase B: Provisional procedural reconstruction (explicitly INFERRED)
  Phase C: Selective Big49/Small49 retrieval (direct/fetcher/holder/hybrid, no 2208 scan)
  Phase D: Reconciliation via L03/L04/L16/L22/L17/L18/L31 (dual evidence/execution state)
  Phase E: Higher-49 recommendation (U11/U12/U16) -> Main AI request -> Suit-only dispatch
"""
from __future__ import annotations

import time
from typing import Any

from contract.functions025 import OPERATIONS
from .governed_rmma import (
    ContextConditionedCircuitSelector,
    RelationshipRestraintValidator,
    SemanticAdmissionController,
    Small49GenerationManager,
    audit_98_slot_census,
)
from .investigation import Investigation
from .memory_config import BASELINE_MEMORY_CONFIG, MemoryConfig

CHEVROLET_CARBURETOR_PROCEDURE: tuple[dict[str, Any], ...] = (
    {"step_no": 1, "name": "Locate carburetor", "operation": "locate", "object_id": "carburetor"},
    {"step_no": 2, "name": "Remove carburetor", "operation": "remove", "object_id": "carburetor"},
    {"step_no": 3, "name": "Disassemble carburetor", "operation": "disassemble", "object_id": "carburetor"},
    {"step_no": 4, "name": "Perform repair or service", "operation": "repair", "object_id": "carburetor"},
    {"step_no": 5, "name": "Reassemble carburetor", "operation": "reassemble", "object_id": "carburetor"},
    {"step_no": 6, "name": "Reinstall carburetor", "operation": "reinstall", "object_id": "carburetor"},
    {"step_no": 7, "name": "Perform required checks", "operation": "check", "object_id": "carburetor"},
)


class ExperienceReconciler:
    """Coordinates Lower49/Higher49 slots, SoSo Continuity, and Suit action evidence."""

    def __init__(self, closet: Any, agent_id: str) -> None:
        self.closet = closet
        self.agent_id = agent_id
        self.restraint = RelationshipRestraintValidator()
        self.admission = SemanticAdmissionController(active_budget=16, dormant_budget=32)
        self.circuit_selector = ContextConditionedCircuitSelector(
            suit=getattr(closet, "suit", None),
            agent_id=agent_id,
            best_effort_persist=True,
        )
        self.generations = Small49GenerationManager(
            threshold=0.8,
            slot_limit=64,
            suit=getattr(closet, "suit", None),
            agent_id=agent_id,
            continuity=getattr(closet, "continuity", None),
            small49_base_index=16,
            generation_window=8,
            best_effort_suit_seal=True,
        )

    def save_task_context(
        self,
        *,
        task_id: str,
        goal: str,
        environment: str,
        objects: list[str],
        tools: list[str],
        procedure: tuple[dict[str, Any], ...] | list[dict[str, Any]] | None = None,
        last_milestone: str | None = None,
        task_revision: int = 1,
        revision_reason: str | None = None,
        provenance: str | None = None,
    ) -> None:
        """Persist task-specific context & procedure in SoSoContinuity for general restart."""
        if isinstance(task_revision, bool) or not isinstance(task_revision, int) or task_revision <= 0:
            raise ValueError(f"task_revision must be a positive integer, got {task_revision!r}")
        new_proc = [dict(s) for s in procedure] if procedure is not None else None
        new_ctx = {
            "environment": environment,
            "objects": list(objects),
            "tools": list(tools),
            "procedure": new_proc,
        }
        existing_sess = None
        try:
            existing_sess = self.closet.continuity.reconstruct_session(task_id)
        except KeyError:
            pass
        if existing_sess is not None:
            existing_goal = existing_sess["goal"]
            if existing_goal != goal:
                raise ValueError(f"TASK_IDENTITY_MISMATCH: task {task_id!r} bound to {existing_goal!r}, got {goal!r}")
            prev_ctx = None
            prev_rev = 1
            for ev in reversed(existing_sess["events"]):
                ep = ev.get("payload")
                if isinstance(ep, dict) and isinstance(ep.get("task_context"), dict):
                    prev_ctx = ep["task_context"]
                    prev_rev = int(ep.get("task_revision", 1))
                    break
            if prev_ctx is not None and prev_ctx != new_ctx:
                if (
                    task_revision <= prev_rev
                    or not (revision_reason and str(revision_reason).strip())
                    or not (provenance and str(provenance).strip())
                ):
                    raise ValueError(
                        "TASK_CONTEXT_COLLISION: consequential change in environment/objects/tools/procedure "
                        "requires incremented task_revision, revision_reason, and provenance"
                    )

        self.closet.continuity.start_session(task_id, goal)
        payload: dict[str, Any] = {
            "task_revision": task_revision,
            "revision_reason": revision_reason,
            "provenance": provenance,
            "task_context": new_ctx,
        }
        if last_milestone is not None:
            payload["last_milestone"] = last_milestone
        self.closet.continuity.record_event(task_id, "CLAIM", "soso:task_context", payload)

    def build_current_context(
        self,
        *,
        task_id: str,
        goal: str,
        environment: str,
        objects: list[str],
        tools: list[str],
        observations: list[dict[str, Any]],
        last_milestone: str | None = None,
        interpretations: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Phase A: Bounded situational awareness separating observations from interpretations."""
        return {
            "task_id": task_id,
            "goal": goal,
            "environment": environment,
            "objects": list(objects),
            "tools": list(tools),
            "direct_observations": [dict(obs) for obs in observations],
            "interpretations": [dict(i) for i in (interpretations or [])],
            "last_milestone": last_milestone,
            "authority": 0,
        }

    def provisional_reconstruct(
        self,
        context: dict[str, Any],
        procedure: tuple[dict[str, Any], ...] | list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Phase B: Infer likely procedural sequence without claiming unverified execution."""
        milestone = (context.get("last_milestone") or "").strip().lower()
        milestone_idx = None
        for idx, step in enumerate(procedure):
            name_l = step["name"].lower()
            if milestone and (milestone in name_l or name_l in milestone):
                milestone_idx = idx
                break

        steps = []
        for idx, step in enumerate(procedure):
            if milestone_idx is not None and idx < milestone_idx:
                relation = "INFERRED_PREREQUISITE"
            elif milestone_idx is not None and idx == milestone_idx:
                relation = "CLAIMED_MILESTONE"
            else:
                relation = "INFERRED_NEXT_STEP"
            steps.append({
                "step_no": step["step_no"],
                "name": step["name"],
                "operation": step["operation"],
                "object_id": step["object_id"],
                "inferred": True,
                "relation_to_milestone": relation,
                "evidence_state": "INFERRED",
                "execution_state": "NOT_STARTED",
                "status_label": "NOT_VERIFIED",
                "detail": f"Provisional {relation.lower()}; requires Suit or sensor evidence",
            })
        return {
            "task_id": context["task_id"],
            "last_milestone": context.get("last_milestone"),
            "steps": steps,
            "authority": 0,
        }

    @staticmethod
    def _match_action(
        step: dict[str, Any],
        actions: list[dict[str, Any]],
        *,
        used_action_ids: set[str] | None = None,
    ) -> dict[str, Any] | None:
        """Match an action by task-scoped object and operation; never guess among attempts.

        Explicit action_id may disambiguate repeated attempts but must also match
        the declared object and operation. The caller supplies task-filtered actions.
        """
        used = used_action_ids or set()
        candidates = [
            action for action in actions
            if action.get("requested_operation") == step.get("operation")
            and action.get("object_id") == step.get("object_id")
            and action.get("action_id") not in used
        ]
        action_id = step.get("action_id")
        if action_id is not None:
            candidates = [action for action in candidates if action.get("action_id") == action_id]
        if len(candidates) > 1:
            raise ValueError("AMBIGUOUS_ACTION_MATCH: multiple actions require explicit action_id")
        return candidates[0] if candidates else None

    @staticmethod
    def _experience_source_ref(ref: dict[str, Any]) -> str:
        """Represent the actual retrieved record, never a generic memory label."""
        family = str(ref["family"])
        local_index = int(ref["local_index"])
        record_id = str(ref["record_id"])
        return f"{family}:{local_index}:{record_id}"

    def _run_memory_lookup(
        self,
        task_id: str,
        memory_refs: list[dict[str, Any]],
        memory_config: MemoryConfig | None = None,
    ) -> dict[str, Any]:
        """Phase C: Selective Big49/Small49 retrieval preserving direct/fetcher/holder/hybrid."""
        if not memory_refs:
            return {"blocks_scanned": 0, "accepted_count": 0, "records": [], "accesses": []}
        cfg = memory_config or BASELINE_MEMORY_CONFIG
        inv = Investigation(self.closet, self.agent_id, memory_config=cfg)
        case = inv.start_case(task_id, goal=f"Memory lookup for {task_id}")
        case["memory_config"] = cfg.to_dict()
        records = []
        accesses = []
        for ref in memory_refs:
            acc = inv.memory_retrieve(case, ref, strategy=cfg.strategy)
            accesses.append(acc)
            if acc.get("record") is not None:
                records.append({"ref": dict(ref), "record": acc["record"], "access": acc})
        return {
            "blocks_scanned": len(accesses),
            "accepted_count": len(records),
            "records": records,
            "accesses": accesses,
        }

    def compare_memory_case(
        self,
        task_id: str,
        memory_refs: list[dict[str, Any]],
        *,
        memory_config: MemoryConfig,
    ) -> dict[str, Any]:
        return self._run_memory_lookup(task_id, memory_refs, memory_config=memory_config)

    @staticmethod
    def _invoke_op(
        trace: list[dict[str, Any]],
        slot_id: str,
        relationship: str,
        *args: Any,
    ) -> Any:
        fn = OPERATIONS[slot_id]
        t0 = time.perf_counter_ns()
        try:
            out = fn(*args)
            status = "COMPLETED"
        except Exception:
            trace.append({
                "event_order": len(trace) + 1,
                "slot_id": slot_id,
                "callable_name": getattr(fn, "__name__", str(fn)),
                "relationship": relationship,
                "duration_ns": max(0, time.perf_counter_ns() - t0),
                "status": "FAILED",
                "authority": 0,
            })
            raise
        trace.append({
            "event_order": len(trace) + 1,
            "slot_id": slot_id,
            "callable_name": getattr(fn, "__name__", str(fn)),
            "relationship": relationship,
            "duration_ns": max(0, time.perf_counter_ns() - t0),
            "status": status,
            "authority": 0,
        })
        return out

    def _run_lower_slots(
        self,
        observations: list[dict[str, Any]],
        trace: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Run existing L03 -> L04 -> L16 -> L22 -> L17 -> L18 -> L31 contracts with callable-boundary tracing."""
        tr = trace if trace is not None else []
        if not observations:
            return {
                "accepted": [],
                "conflicts": [],
                "decision": {"status": "ABSTAIN", "support": [], "reason": "no observations"},
            }
        parsed = self._invoke_op(tr, "L03", "SEQUENCE", observations)
        accepted = parsed.get("accepted", [])
        if not accepted:
            return {
                "accepted": [],
                "conflicts": [],
                "decision": {"status": "ABSTAIN", "support": [], "reason": "no accepted observations"},
            }
        entities = self._invoke_op(tr, "L04", "SEQUENCE", accepted)
        _ = self._invoke_op(tr, "L16", "SEQUENCE", entities["index"])
        temporal = self._invoke_op(tr, "L22", "SEQUENCE", accepted)
        dated = [row for grp in temporal["groups"] for row in grp["rows"]]
        pairs = self._invoke_op(tr, "L17", "SEQUENCE", dated)
        conflicts = self._invoke_op(tr, "L18", "SEQUENCE", pairs)
        blocked = bool(temporal["undated"])
        decision = self._invoke_op(tr, "L31", "SEQUENCE", accepted, conflicts, blocked)
        return {"accepted": accepted, "conflicts": conflicts, "decision": decision}

    def reconcile_task(
        self,
        *,
        task_id: str,
        goal: str,
        environment: str,
        objects: list[str],
        tools: list[str],
        observations: list[dict[str, Any]],
        last_milestone: str | None,
        procedure: tuple[dict[str, Any], ...] | list[dict[str, Any]],
        memory_refs: list[dict[str, Any]],
        memory_config: MemoryConfig | None = None,
        persist_context: bool = True,
    ) -> dict[str, Any]:
        """Execute Phases A -> B -> C -> D -> E end-to-end."""
        if persist_context:
            self.save_task_context(
                task_id=task_id,
                goal=goal,
                environment=environment,
                objects=objects,
                tools=tools,
                procedure=procedure,
                last_milestone=last_milestone,
            )
        # Phase A
        context = self.build_current_context(
            task_id=task_id,
            goal=goal,
            environment=environment,
            objects=objects,
            tools=tools,
            observations=observations,
            last_milestone=last_milestone,
        )
        # Phase B
        provisional = self.provisional_reconstruct(context, procedure)
        # Causal Step 1: Observable context extraction BEFORE pathway selection
        ctx_desc = self.circuit_selector.extract_context_descriptor(observations)

        # Causal Step 2: Semantic admission BEFORE discretionary processing (raw observations preserved)
        obs_adm_candidates = [
            {
                "id": f"obs:{idx}:{o.get('event_id', idx)}",
                "has_open_obligation": bool(o.get("uncertain", False)),
                "obligation_stage": "OPEN",
                "urgency": 0.9 if o.get("uncertain") else 0.6,
                "relevance": 0.7,
                "cost": 1,
                "idx": idx,
            }
            for idx, o in enumerate(observations)
        ]
        obs_admission = self.admission.admit(obs_adm_candidates) if obs_adm_candidates else None
        admitted_obs = (
            [observations[item["idx"]] for item in sorted(obs_admission["active"], key=lambda x: x["idx"])]
            if obs_admission is not None else []
        )

        # Causal Step 3: Select eligible executable circuit BEFORE executing pathway
        invocation_trace: list[dict[str, Any]] = []
        def _higher49_gap_and_consistency(inp: dict[str, Any]) -> dict[str, Any]:
            cands = inp.get("hypotheses") or {}
            obs_map = inp.get("observed_map") or {}
            g = self._invoke_op(invocation_trace, "U11", "COMPLEMENT", cands, obs_map)
            s = self._invoke_op(invocation_trace, "U12", "SEQUENCE", g, [1, 1])
            c = self._invoke_op(invocation_trace, "U13", "OPPOSITION_EXAMINATION", cands, obs_map)
            return {
                "accepted": [],
                "conflicts": [],
                "higher_gaps": g,
                "higher_selection": s,
                "higher_cause": c,
                "decision": {"status": "ABSTAIN", "support": [], "reason": "higher49_gap_examination_no_observations"},
            }

        self.circuit_selector.register_circuit(
            "L03_L31_LOWER_JOINED",
            lambda inp: self._run_lower_slots(inp["observations"], invocation_trace),
        )
        self.circuit_selector.register_circuit(
            "HIGHER49_GAP_AND_CONSISTENCY",
            _higher49_gap_and_consistency,
        )
        preferred_fallback = "L03_L31_LOWER_JOINED" if admitted_obs else "HIGHER49_GAP_AND_CONSISTENCY"
        ordered_circuits = [preferred_fallback, "HIGHER49_GAP_AND_CONSISTENCY" if preferred_fallback == "L03_L31_LOWER_JOINED" else "L03_L31_LOWER_JOINED"]
        circuit_sel = self.circuit_selector.select_for_context(
            ctx_desc,
            ordered_circuits,
            allow_exploration=True,
            fallback_circuit=preferred_fallback,
        )
        selected_cid = circuit_sel["selected_circuit"] or preferred_fallback

        # Phase C (selective retrieval — never scans all 2,208 blocks)
        mem = self._run_memory_lookup(task_id, memory_refs, memory_config=memory_config)
        # Phase D: Execute the selected circuit + read Suit action records
        suit_actions = self.closet.suit.action_journal.list_for_task(task_id)
        t_exec0 = time.perf_counter()
        pre_hyps = {
            f"step_{s['step_no']}": {"next_check": s["operation"], "verified": False}
            for s in provisional["steps"]
        }
        pre_obs_map = {"last_milestone": last_milestone} if last_milestone else {}
        lower = self.circuit_selector._circuits[selected_cid]({
            "observations": admitted_obs,
            "hypotheses": pre_hyps,
            "observed_map": pre_obs_map,
        })
        exec_wall_s = max(0.0, time.perf_counter() - t_exec0)

        verified_from_mem: dict[str, list[str]] = {}
        for item in mem["records"]:
            rec = item["record"]
            if not rec.get("stale"):
                try:
                    exact_ref = self._experience_source_ref(item["ref"])
                except (KeyError, ValueError, TypeError):
                    # Do not promote an experience without an identifiable source.
                    continue
                for step_name in rec.get("verified_steps", []):
                    verified_from_mem.setdefault(str(step_name), []).append(exact_ref)

        reconciled_steps = []
        unresolved_steps = []
        used_action_ids: set[str] = set()
        for step in provisional["steps"]:
            name = step["name"]
            try:
                act = self._match_action(step, suit_actions, used_action_ids=used_action_ids)
            except ValueError as exc:
                if not str(exc).startswith("AMBIGUOUS_ACTION_MATCH"):
                    raise
                act = None
                ambiguous = True
            else:
                ambiguous = False
            if ambiguous:
                ev_state = "UNKNOWN"
                exec_state = "UNKNOWN"
                label = "AMBIGUOUS_ACTION_MATCH"
                source_refs = [
                    f"suit_journal:{a['action_id']}"
                    for a in suit_actions
                    if a.get("requested_operation") == step.get("operation")
                    and a.get("object_id") == step.get("object_id")
                ]
                detail = "Multiple matching Suit actions; explicit action_id required"
                unresolved_steps.append(name)
            elif act is not None:
                used_action_ids.add(act["action_id"])
                exec_state = act["execution_state"]
                if act["verification_result"] == "VERIFIED":
                    ev_state = "VERIFIED"
                    label = "VERIFIED"
                elif exec_state == "OUTCOME_UNKNOWN":
                    ev_state = "UNKNOWN"
                    label = "OUTCOME_UNKNOWN"
                    unresolved_steps.append(name)
                elif exec_state == "COMPLETED":
                    ev_state = "OBSERVED"
                    label = "COMPLETED_UNVERIFIED"
                else:
                    ev_state = "RECORDED"
                    label = "IN_PROGRESS_OR_INCOMPLETE"
                    unresolved_steps.append(name)
                source_refs = list(act["source_refs"])
                detail = f"Matched Suit action {act['action_id']} ({exec_state}/{act['verification_result']})"
            elif name in verified_from_mem:
                ev_state = "RECORDED"
                exec_state = "COMPLETED"
                label = "RECORDED_FROM_EXPERIENCE"
                source_refs = list(dict.fromkeys(verified_from_mem[name]))
                detail = "Recorded in identified retrieved experience; not current-task Suit verification"
            else:
                ev_state = "UNKNOWN"
                exec_state = "NOT_STARTED"
                label = "NOT_VERIFIED"
                source_refs = []
                detail = f"{name} has no matching Suit action or sensor verification; status is NOT_VERIFIED"
                unresolved_steps.append(name)

            reconciled_steps.append({
                **step,
                "evidence_state": ev_state,
                "execution_state": exec_state,
                "status_label": label,
                "source_refs": source_refs,
                "detail": detail,
            })

        # Phase E: Higher49 U11/U12/U16 advisory synthesis (recorded at callable boundary)
        hypotheses = {
            f"step_{s['step_no']}": {"next_check": s["operation"], "verified": s["evidence_state"] == "VERIFIED"}
            for s in reconciled_steps
        }
        observed_map = {"last_milestone": last_milestone} if last_milestone else {}
        gaps = self._invoke_op(invocation_trace, "U11", "COMPLEMENT", hypotheses, observed_map)
        disc = self._invoke_op(invocation_trace, "U12", "SEQUENCE", gaps, [1, 1])
        synth = self._invoke_op(invocation_trace, "U16", "QUALIFIED_SYNTHESIS", lower["decision"], lower["accepted"])

        # Restraint checks & step-obligation admission
        restraint_checks = []
        for s in reconciled_steps:
            ev_state = s["evidence_state"]
            if ev_state == "VERIFIED" and s["source_refs"]:
                restraint_checks.append(
                    self.restraint.validate_transition(
                        "OBSERVED", "VERIFIED", qualified=True, verification_ref=str(s["source_refs"][0])
                    )
                )
            elif ev_state in {"OBSERVED", "RECORDED", "UNKNOWN"}:
                restraint_checks.append(self.restraint.validate_transition(ev_state, ev_state))

        step_obl_candidates = [
            {
                "id": f"step_obl:{s['step_no']}",
                "has_open_obligation": s["evidence_state"] != "VERIFIED",
                "obligation_stage": "VERIFIED" if s["evidence_state"] == "VERIFIED" else "OPEN",
                "verification_ref": s["source_refs"][0] if (s["evidence_state"] == "VERIFIED" and s["source_refs"]) else None,
                "urgency": 0.8 if s["evidence_state"] != "VERIFIED" else 0.2,
                "relevance": 0.9,
                "cost": 1,
            }
            for s in reconciled_steps
        ]
        admission_result = self.admission.admit(step_obl_candidates) if step_obl_candidates else obs_admission

        # Real measured resource & quality accounting (never synthetic t=0.05/r=0.1)
        verified_action_count = sum(1 for a in suit_actions if a.get("verification_result") == "VERIFIED")
        total_steps = max(1, len(reconciled_steps))
        has_independent_verification = verified_action_count > 0
        measured_r = float(mem["blocks_scanned"] + len(invocation_trace))
        measured_u = float(len(unresolved_steps)) / float(total_steps)
        if has_independent_verification:
            measured_q = float(verified_action_count) / float(total_steps)
            quality_source = "VERIFIED_SUIT_EVIDENCE"
            self.circuit_selector.record_outcome(
                ctx_desc, selected_cid, q=measured_q, t=exec_wall_s, r=measured_r, u=measured_u,
            )
            learning_recorded = True
        else:
            measured_q = None
            quality_source = "UNKNOWN_UNVERIFIED"
            learning_recorded = False

        gen_idx = self.generations.allocate_for_task(task_id, plan_length=len(procedure))
        actual_executed_slots = [ev["slot_id"] for ev in invocation_trace if ev["status"] == "COMPLETED"]
        census = audit_98_slot_census(executed_slots=actual_executed_slots)

        return {
            "task_id": task_id,
            "context": context,
            "provisional": provisional,
            "blocks_scanned": mem["blocks_scanned"],
            "memory_accesses": mem["accesses"],
            "suit_actions": suit_actions,
            "reconciled_steps": reconciled_steps,
            "unresolved_steps": unresolved_steps,
            "conflicts": lower["conflicts"],
            "lower_decision": lower["decision"],
            "preserved_observations": list(observations),
            "gaps": gaps,
            "discriminator": disc,
            "synthesized": synth,
            "rmma_cooperation": {
                "restraint_checks_count": len(restraint_checks),
                "admission": admission_result,
                "observation_admission": obs_admission,
                "context_descriptor": ctx_desc,
                "circuit_selection": circuit_sel,
                "executed_circuit": selected_cid,
                "invocation_trace": invocation_trace,
                "measured_metrics": {
                    "wall_time_s": exec_wall_s,
                    "resource_units": measured_r,
                    "uncertainty": measured_u,
                    "verified_quality": measured_q,
                    "quality_source": quality_source,
                    "learning_recorded": learning_recorded,
                    "circuit_persist_status": self.circuit_selector.persistence_status(),
                },
                "generation": gen_idx,
                "census": census,
            },
            "authority": 0,
        }

    def recommend_next_action(
        self,
        *,
        task_id: str,
        recommendation: dict[str, Any],
    ) -> dict[str, Any]:
        """Phase E: Advisory recommendation only (authority=0, executable=False)."""
        return {
            "task_id": task_id,
            "tool_id": str(recommendation["tool_id"]),
            "object_id": str(recommendation["object_id"]),
            "operation": str(recommendation["operation"]),
            "arguments": dict(recommendation.get("arguments", {})),
            "authority": 0,
            "executable": False,
        }

    def resume_task(
        self,
        task_id: str,
        *,
        task_block_index: int | None = None,
        procedure: tuple[dict[str, Any], ...] | list[dict[str, Any]] | None = None,
        environment: str | None = None,
        objects: list[str] | None = None,
        tools: list[str] | None = None,
    ) -> dict[str, Any]:
        """Genuine restart recovery from durable SoSoContinuity + SuitActionJournal + Small49 pointer."""
        session = self.closet.continuity.reconstruct_session(task_id)
        last_milestone = None
        recovered_ctx: dict[str, Any] = {}
        for ev in reversed(session["events"]):
            payload = ev.get("payload")
            if not isinstance(payload, dict):
                continue
            if last_milestone is None and "last_milestone" in payload:
                last_milestone = payload["last_milestone"]
            if not recovered_ctx and isinstance(payload.get("task_context"), dict):
                recovered_ctx = dict(payload["task_context"])
            if last_milestone is not None and recovered_ctx:
                break

        eff_env = environment if environment is not None else str(recovered_ctx.get("environment", "unspecified"))
        eff_objects = list(objects) if objects is not None else list(recovered_ctx.get("objects", []))
        eff_tools = list(tools) if tools is not None else list(recovered_ctx.get("tools", []))
        eff_procedure = (
            list(procedure)
            if procedure is not None
            else list(recovered_ctx.get("procedure") or [])
        )

        small_pointer = None
        if task_block_index is not None:
            small_pointer = self.closet.suit.execute_memory_read(self.agent_id, "SMALL49", task_block_index)

        reconciled = self.reconcile_task(
            task_id=task_id,
            goal=session["goal"],
            environment=eff_env,
            objects=eff_objects,
            tools=eff_tools,
            observations=[],
            last_milestone=last_milestone,
            procedure=eff_procedure,
            memory_refs=[],
            persist_context=False,
        )
        return {
            "task_id": task_id,
            "session_status": session["status"],
            "environment": eff_env,
            "objects": eff_objects,
            "tools": eff_tools,
            "procedure": eff_procedure,
            "last_milestone": last_milestone,
            "small49_pointer": small_pointer,
            "action_refs": [a["action_id"] for a in reconciled["suit_actions"]],
            "unresolved_steps": reconciled["unresolved_steps"],
            "reconciled_steps": reconciled["reconciled_steps"],
        }

    def run_integrated_cycle(self, **kwargs: Any) -> dict[str, Any]:
        """Run a 44.3-RMMA-ICR-1 cooperative cycle through IntegratedCognitiveRuntime."""
        from .integrated_runtime import IntegratedCognitiveRuntime
        icr = IntegratedCognitiveRuntime(self.closet, self.agent_id)
        return icr.execute_cycle(**kwargs)
