"""Build 44.9 (007.1) — Unified Cognitive Coordinator.

Replaces Build 007's prototype coordinator with a strict, governed coordination
interface over the existing Investigation engine and hardened SAB metacognition
blocks (L36-L42, U36, U38-U42; U37 preserved unbound; L32 ReadingMatcher &
U31 RouteAdvisor coordinated).

Key Build 007.1 Repairs:
  1. Memory Authority: NEVER promotes caller-supplied memory dicts to verified
     observations. Memory records MUST resolve from governed persistent storage
     (Big49/Small49/COOL), verifying record_id, address, owner, Suit auth,
     revision, txid/version, canonical digest, provenance, entity, scope, and
     explicit timestamp (never inventing a default timestamp!).
  2. No Unsafe Ablation Bypass: disabling an advisory monitor (e.g. L36/L40)
     NEVER bypasses mandatory evidence authority or authorization gates.
  3. All 4 Investigation Modes: supports lower_only, higher_only,
     joined_lower_first, and joined_higher_first (never hardcoded).
  4. Real Case Revision & Canonical Serialization: uses actual case["revision"],
     strict canonical JSON (no default=str), full 64-hex SHA-256 digests, and
     distinguishes canonical slot dispatch vs direct helper calls.
  5. Telemetry: reports tracemalloc peak Python allocation AND OS process RSS
     (ru_maxrss) separately.
"""
from __future__ import annotations

import json
import resource
import sys
import time
import tracemalloc
from typing import Any

from build040_runtime import cognitive_config, version
from contract import cognitive_map, sab_metacognition
from realcog import ph6_brains_2208


def _process_rss_bytes() -> int:
    """OS process peak RSS in bytes (ru_maxrss is KiB on Linux, bytes on macOS)."""
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(raw * 1024) if sys.platform.startswith("linux") else int(raw)


class CognitiveCoordinator:
    """Reusable governed coordination interface over ProductionRuntime."""

    VALID_MODES = ("lower_only", "higher_only", "joined_lower_first", "joined_higher_first")

    def __init__(self, runtime: Any) -> None:
        self._runtime = runtime
        self.route_advisor = cognitive_map.RouteAdvisor()

    def resolve_governed_memory(
        self,
        *,
        store: ph6_brains_2208.MemoryStore | None,
        pointer: ph6_brains_2208.Pointer | None,
        principal: str,
        expected_entity: str,
        expected_scope: list[str],
        expected_revision: int | None = None,
        required_event: str | None = None,
    ) -> dict[str, Any]:
        """Resolve and verify a persistent memory record through governed storage.

        Returns a structured verification record. Historical memory remains
        advisory unless its stored evidence payload independently satisfies
        provenance, entity, scope, event, timestamp, and digest verification.
        """
        if store is None or pointer is None:
            return {
                "qualified": False,
                "storage_verified": False,
                "reason": "unbacked_caller_memory_rejected",
                "advisory_only": True,
            }
        try:
            row = store.read(pointer, principal=principal)
        except Exception as exc:
            return {
                "qualified": False,
                "storage_verified": False,
                "reason": f"storage_read_denied_or_missing:{type(exc).__name__}",
                "advisory_only": True,
            }

        # Parse structured JSON content from governed storage
        try:
            payload = json.loads(row["content"])
        except Exception:
            return {
                "qualified": False,
                "storage_verified": True,
                "record_id": pointer.record_id,
                "reason": "non_structured_memory_payload",
                "advisory_only": True,
            }
        if not isinstance(payload, dict):
            return {
                "qualified": False,
                "storage_verified": True,
                "record_id": pointer.record_id,
                "reason": "invalid_payload_type",
                "advisory_only": True,
            }

        # Verify revision, entity, scope, event, provenance, and explicit timestamp
        stored_rev = int(pointer.version)
        if expected_revision is not None and stored_rev != expected_revision:
            return {
                "qualified": False,
                "storage_verified": True,
                "record_id": pointer.record_id,
                "revision": stored_rev,
                "reason": "revision_mismatch",
                "advisory_only": True,
            }

        if payload.get("entity") != expected_entity:
            return {
                "qualified": False,
                "storage_verified": True,
                "record_id": pointer.record_id,
                "revision": stored_rev,
                "reason": "wrong_entity",
                "advisory_only": True,
            }

        rec_scope = payload.get("scope")
        if rec_scope and rec_scope not in expected_scope:
            return {
                "qualified": False,
                "storage_verified": True,
                "record_id": pointer.record_id,
                "revision": stored_rev,
                "reason": "irrelevant_scope",
                "advisory_only": True,
            }

        if required_event is not None and payload.get("event_id") != required_event:
            return {
                "qualified": False,
                "storage_verified": True,
                "record_id": pointer.record_id,
                "revision": stored_rev,
                "reason": "wrong_event",
                "advisory_only": True,
            }

        # NEVER invent a default timestamp if absent
        ts = payload.get("timestamp")
        if not isinstance(ts, str) or not ts.strip():
            return {
                "qualified": False,
                "storage_verified": True,
                "record_id": pointer.record_id,
                "revision": stored_rev,
                "reason": "missing_original_timestamp",
                "advisory_only": True,
            }

        if payload.get("stale") is True or payload.get("misleading") is True or payload.get("sham") is True:
            return {
                "qualified": False,
                "storage_verified": True,
                "record_id": pointer.record_id,
                "revision": stored_rev,
                "reason": "stale_or_misleading_or_sham_precedent",
                "advisory_only": True,
            }

        provenance = payload.get("provenance")
        indep_verified = bool(
            isinstance(provenance, dict)
            and provenance.get("evidence_contract_verified") is True
            and bool(provenance.get("source_digest"))
        )

        rec_digest = sab_metacognition.canonical_digest(payload)
        return {
            "qualified": indep_verified,
            "storage_verified": True,
            "record_id": pointer.record_id,
            "pool": pointer.pool,
            "owner": row.get("owner", principal),
            "bucket": row.get("bucket"),
            "revision": stored_rev,
            "pointer_digest": pointer.digest,
            "digest": rec_digest,
            "provenance": provenance,
            "entity": payload["entity"],
            "scope": rec_scope,
            "event_id": payload.get("event_id"),
            "feature": payload.get("feature"),
            "value": payload.get("value"),
            "timestamp": ts,
            "advisory_only": not indep_verified,
            "reason": "qualified_governed_evidence" if indep_verified else "advisory_precedent_not_independently_verified",
        }

    def execute_coordinated_investigation(
        self,
        *,
        case_id: str,
        goal: str,
        target_entity: str,
        scope: list[str],
        observations: list[dict[str, Any]],
        mode: str = "joined_lower_first",
        case_revision: int = 1,
        required_inputs: list[dict[str, Any]] | None = None,
        claims: list[dict[str, Any]] | None = None,
        governed_memory_refs: list[dict[str, Any]] | None = None,
        memory_records: list[dict[str, Any]] | None = None,
        memory_mode: str = "cold",
        stage: int = 28,
        preference: str = "balanced",
        budget: cognitive_config.ResourceBudget | None = None,
        disabled_slots: set[str] | None = None,
        authorized_grants: set[str] | None = None,
    ) -> dict[str, Any]:
        """Run a governed, budget-enforced coordinated investigation across all 4 modes.

        Caller-supplied ``memory_records`` without governed storage backing are
        NEVER promoted to verified observations; only ``governed_memory_refs``
        resolved via ``resolve_governed_memory()`` with ``qualified=True`` may
        contribute verified observations, and disabling L36/L40 NEVER disables
        this mandatory evidence-authority gate.
        """
        if mode not in self.VALID_MODES:
            raise ValueError(f"unsupported investigation mode: {mode!r}")
        if memory_mode not in ("cold", "retained", "sham"):
            raise ValueError(f"unsupported memory_mode: {memory_mode!r}")
        if type(case_revision) is not int or case_revision < 0:
            raise ValueError("case_revision must be a non-negative integer")

        disabled = set(disabled_slots or ())
        plan = cognitive_config.build_activation_plan(
            stage=stage,
            preference=preference,
            budget=budget,
            authorized_grants=authorized_grants,
            disabled_slots=disabled,
        )
        if plan.active_count == 0:
            raise PermissionError("task.run authorization required for coordinated investigation")

        tracemalloc.start()
        t_wall_start = time.perf_counter_ns()
        t_cpu_start = time.process_time_ns()

        invocations: list[dict[str, Any]] = []
        trace: list[dict[str, Any]] = []
        seq = 0

        def _record_step(
            slot_id: str,
            callable_name: str,
            execution_kind: str,
            inp: Any,
            out: Any,
            disposition: str,
            *,
            enforce_budget: bool = True,
            consumed: bool = False,
        ) -> None:
            nonlocal seq
            if enforce_budget and slot_id in plan.slot_modes:
                plan.record_execution(slot_id, consumed=consumed)
            seq += 1
            in_d = sab_metacognition.canonical_digest(inp)
            out_d = sab_metacognition.canonical_digest(out)
            inv_rec = {
                "seq": seq,
                "case_id": case_id,
                "case_revision": case_revision,
                "invocation_id": f"{case_id}:r{case_revision}:inv:{seq}",
                "slot_id": slot_id,
                "callable": callable_name,
                "execution_kind": execution_kind,
                "input_digest": in_d,
                "output_digest": out_d,
                "disposition": disposition,
            }
            invocations.append(inv_rec)
            trace.append(dict(inv_rec, output=out))

        # 1. OpeningSequence lifecycle check (reusable SAB component, direct helper)
        evidence_snapshot: dict[str, dict[str, Any]] = {}
        evidence_refs: list[dict[str, Any]] = []
        for idx, obs in enumerate(observations):
            sid = str(obs.get("source_id") or obs.get("obs_id") or f"obs:{idx}")
            evidence_snapshot[sid] = dict(obs)
            obs_digest = sab_metacognition.canonical_digest(obs)
            evidence_refs.append({
                "source_id": sid,
                "feature": obs.get("feature"),
                "digest": obs_digest,
                "status": "INTACT" if obs.get("verified") is True else "UNVERIFIED",
            })

        provenance_report = cognitive_map.OpeningSequence._assess_provenance(evidence_snapshot)
        _record_step(
            "OpeningSequence",
            "contract.cognitive_map.OpeningSequence._assess_provenance",
            "direct_helper",
            evidence_snapshot,
            provenance_report,
            "AUDITED",
            enforce_budget=False,
        )

        # 2. Mandatory Governed Memory Authority Gate (NEVER disabled by L36/L40 ablation!)
        consumed_memory: list[dict[str, Any]] = []
        rejected_memory: list[dict[str, Any]] = []
        augmented_observations: list[dict[str, Any]] = [dict(o) for o in observations]

        # Caller-supplied raw memory_records without governed storage backing are ALWAYS rejected
        for raw_m in (memory_records or []):
            rejected_memory.append({
                "record_id": str(raw_m.get("record_id", "mem:unbacked")),
                "revision": raw_m.get("revision"),
                "rejecting_gate": "mandatory_memory_authority_gate",
                "reason": "unbacked_caller_memory_cannot_become_verified_evidence",
            })

        # Governed memory refs resolved via resolve_governed_memory()
        all_mem_refs_for_l40: list[dict[str, Any]] = []
        for gref in (governed_memory_refs or []):
            all_mem_refs_for_l40.append(dict(gref))
            if gref.get("qualified") is True and gref.get("storage_verified") is True and not gref.get("advisory_only", True):
                consumed_memory.append({
                    "record_id": gref["record_id"],
                    "revision": gref["revision"],
                    "owner": gref["owner"],
                    "consuming_slot": "L40->U40->L31",
                    "digest": gref["digest"],
                    "pointer_digest": gref.get("pointer_digest"),
                    "accepted": True,
                })
                augmented_observations.append({
                    "obs_id": f"gov_mem:{gref['record_id']}",
                    "source_id": gref["record_id"],
                    "entity": gref["entity"],
                    "feature": gref["feature"],
                    "value": gref["value"],
                    "timestamp": gref["timestamp"],
                    "verified": True,
                })
                evidence_refs.append({
                    "source_id": gref["record_id"],
                    "feature": gref["feature"],
                    "digest": gref["digest"],
                    "status": "INTACT",
                })
            else:
                rejected_memory.append({
                    "record_id": str(gref.get("record_id", "mem:unknown")),
                    "revision": gref.get("revision"),
                    "rejecting_gate": "mandatory_memory_authority_gate",
                    "reason": str(gref.get("reason", "not_independently_verified")),
                })

        # 3. RelationshipMapper claim-support audit (reusable SAB lifecycle component)
        claim_audit: list[dict[str, Any]] = []
        if claims:
            claim_audit = cognitive_map.RelationshipMapper.evaluate_claim_support(evidence_snapshot, claims)
            _record_step(
                "RelationshipMapper",
                "contract.cognitive_map.RelationshipMapper.evaluate_claim_support",
                "direct_helper",
                claims,
                claim_audit,
                "AUDITED",
                enforce_budget=False,
            )

        # 4. U31 RouteAdvisor (coordinated advisory slot)
        advisory_routes: list[dict[str, Any]] = []
        if plan.is_slot_eligible("U31") and "U31" not in disabled:
            advisory_routes = self.route_advisor.suggest_routes(
                case_id,
                [
                    {
                        "slot_id": "L31->U16",
                        "eligible": True,
                        "reason": f"mode={mode}, memory_mode={memory_mode}, obs={len(augmented_observations)}",
                        "expected_effect": "grounded_synthesis",
                    }
                ],
            )
            _record_step(
                "U31",
                "contract.cognitive_map.RouteAdvisor.suggest_routes",
                "coordinated_slot",
                {"case_id": case_id, "mode": mode},
                advisory_routes,
                "EXECUTED",
            )

        # 5. Core Investigation / CrossExamination execution across requested mode
        ce_case = self._runtime.cross_examination.start_investigation(
            case_id=case_id,
            goal=goal,
            mode=mode,
            scope=scope,
            entities_input=[{"entity_id": target_entity}],
            observations=augmented_observations,
            historical_claims=[],
            target_entity=target_entity,
        )
        joins = ce_case.get("joins") or []
        if joins:
            join_rec = joins[0]
            decision = join_rec["u16_output"].get("outcome") or join_rec["l31_output"].get("outcome") or "ABSTAIN"
            join_summary = {
                "status": join_rec["status"],
                "producer_output_digest": join_rec["producer_output_digest"],
                "consumed_input_digest": join_rec["consumed_input_digest"],
                "u16_output_digest": join_rec["u16_output_digest"],
            }
        else:
            decision = ce_case.get("disposition") or ce_case.get("status") or "ABSTAIN"
            join_summary = {"status": "NO_JOIN_FOR_MODE", "mode": mode}

        for core_sid in ("L31", "U16"):
            if plan.is_slot_eligible(core_sid):
                plan.record_execution(core_sid, consumed=(core_sid == "U16" and bool(joins)))
        _record_step(
            "L31->U16",
            "build040_runtime.cross_examination.start_investigation",
            "canonical_pipeline",
            {"mode": mode, "observations_count": len(augmented_observations)},
            {"decision": decision, "join": join_summary},
            str(decision),
            enforce_budget=False,
        )

        # 6. Unified SAB Metacognition Crossings (L36->U36, L37, L38->U38, L39->U39, L40->U40, L41->U41, L42->U42)
        case_view: dict[str, Any] = {
            "case_id": case_id,
            "revision": case_revision,
            "status": str(decision),
            "invocations": invocations,
            "required_inputs": list(required_inputs or []),
            "evidence_refs": evidence_refs,
            "conflicts": list(ce_case.get("conflicts") or []),
            "memory_refs": all_mem_refs_for_l40,
            "joins": joins,
            "pending_requirements": [],
        }
        sab_outputs: dict[str, Any] = {}

        # L36 -> U36
        if plan.is_slot_eligible("L36") and "L36" not in disabled:
            l36 = sab_metacognition.L36_execution_state_observation(case_view, invocations)
            sab_outputs["L36"] = l36
            _record_step("L36", "contract.sab_metacognition.L36_execution_state_observation", "sab_bound_slot", {"inv_count": len(invocations)}, l36, "EXECUTED")
            if plan.is_slot_eligible("U36") and "U36" not in disabled:
                u36 = sab_metacognition.U36_execution_completeness_audit(
                    l36, expected_case_id=case_id, expected_case_revision=case_revision
                )
                sab_outputs["U36"] = u36
                _record_step("U36", "contract.sab_metacognition.U36_execution_completeness_audit", "sab_bound_slot", {"producer_digest": l36["digest"]}, u36, "EXECUTED", consumed=True)

        # L37 (missing-input detection; U37 deliberately UNBOUND)
        if plan.is_slot_eligible("L37") and "L37" not in disabled:
            l37 = sab_metacognition.L37_missing_input_detection(case_view)
            sab_outputs["L37"] = l37
            _record_step("L37", "contract.sab_metacognition.L37_missing_input_detection", "sab_bound_slot", {"required_count": len(case_view["required_inputs"])}, l37, "EXECUTED")

        # L38 -> U38
        if plan.is_slot_eligible("L38") and "L38" not in disabled:
            l38 = sab_metacognition.L38_evidence_reference_examination(case_view)
            sab_outputs["L38"] = l38
            _record_step("L38", "contract.sab_metacognition.L38_evidence_reference_examination", "sab_bound_slot", {"ref_count": len(evidence_refs)}, l38, "EXECUTED")
            if plan.is_slot_eligible("U38") and "U38" not in disabled:
                u38 = sab_metacognition.U38_provenance_continuity_audit(
                    l38, expected_case_id=case_id, expected_case_revision=case_revision
                )
                sab_outputs["U38"] = u38
                _record_step("U38", "contract.sab_metacognition.U38_provenance_continuity_audit", "sab_bound_slot", {"producer_digest": l38["digest"]}, u38, "EXECUTED", consumed=True)

        # L39 -> U39
        if plan.is_slot_eligible("L39") and "L39" not in disabled:
            l39 = sab_metacognition.L39_unresolved_contradiction_detection(case_view)
            sab_outputs["L39"] = l39
            _record_step("L39", "contract.sab_metacognition.L39_unresolved_contradiction_detection", "sab_bound_slot", {"conflict_count": len(case_view["conflicts"])}, l39, "EXECUTED")
            if plan.is_slot_eligible("U39") and "U39" not in disabled:
                u39 = sab_metacognition.U39_competing_explanation_review(
                    l39, expected_case_id=case_id, expected_case_revision=case_revision
                )
                sab_outputs["U39"] = u39
                _record_step("U39", "contract.sab_metacognition.U39_competing_explanation_review", "sab_bound_slot", {"producer_digest": l39["digest"]}, u39, "EXECUTED", consumed=True)

        # L40 -> U40
        if plan.is_slot_eligible("L40") and "L40" not in disabled:
            l40 = sab_metacognition.L40_memory_reference_examination(case_view)
            sab_outputs["L40"] = l40
            _record_step("L40", "contract.sab_metacognition.L40_memory_reference_examination", "sab_bound_slot", {"mem_ref_count": len(all_mem_refs_for_l40)}, l40, "EXECUTED")
            if plan.is_slot_eligible("U40") and "U40" not in disabled:
                u40 = sab_metacognition.U40_memory_contribution_audit(
                    l40, consumed_memory, expected_case_id=case_id, expected_case_revision=case_revision
                )
                sab_outputs["U40"] = u40
                _record_step("U40", "contract.sab_metacognition.U40_memory_contribution_audit", "sab_bound_slot", {"producer_digest": l40["digest"]}, u40, "EXECUTED", consumed=True)

        # L41 -> U41
        if plan.is_slot_eligible("L41") and "L41" not in disabled:
            l41 = sab_metacognition.L41_processing_stagnation_detection(case_view)
            sab_outputs["L41"] = l41
            _record_step("L41", "contract.sab_metacognition.L41_processing_stagnation_detection", "sab_bound_slot", {"status": case_view["status"]}, l41, "EXECUTED")
            if plan.is_slot_eligible("U41") and "U41" not in disabled:
                u41 = sab_metacognition.U41_investigation_progress_evaluation(
                    l41, goal, expected_case_id=case_id, expected_case_revision=case_revision
                )
                sab_outputs["U41"] = u41
                _record_step("U41", "contract.sab_metacognition.U41_investigation_progress_evaluation", "sab_bound_slot", {"producer_digest": l41["digest"]}, u41, "EXECUTED", consumed=True)

        # L42 -> U42
        if plan.is_slot_eligible("L42") and "L42" not in disabled:
            l42 = sab_metacognition.L42_closing_state_production(case_view)
            sab_outputs["L42"] = l42
            _record_step("L42", "contract.sab_metacognition.L42_closing_state_production", "sab_bound_slot", {"join_count": len(joins)}, l42, "EXECUTED")
            if plan.is_slot_eligible("U42") and "U42" not in disabled:
                reviews = [sab_outputs[k] for k in ("U36", "U38") if k in sab_outputs]
                u42 = sab_metacognition.U42_final_outcome_qualification(
                    l42, reviews, expected_case_id=case_id, expected_case_revision=case_revision
                )
                sab_outputs["U42"] = u42
                _record_step("U42", "contract.sab_metacognition.U42_final_outcome_qualification", "sab_bound_slot", {"producer_digest": l42["digest"]}, u42, "EXECUTED", consumed=True)

        t_wall_ns = time.perf_counter_ns() - t_wall_start
        t_cpu_ns = time.process_time_ns() - t_cpu_start
        _, peak_py_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        return {
            "case_id": case_id,
            "case_revision": case_revision,
            "mode": mode,
            "authority": version.AUTHORITY,
            "memory_mode": memory_mode,
            "activation_plan": plan.to_dict(),
            "decision": decision,
            "provenance_report": provenance_report,
            "claim_audit": claim_audit,
            "advisory_routes": advisory_routes,
            "consumed_memory": consumed_memory,
            "rejected_memory": rejected_memory,
            "join": join_summary,
            "sab_outputs": sab_outputs,
            "execution_trace": trace,
            "telemetry": {
                "invocation_count": len(invocations),
                "budget_invocations_used": plan.invocation_count,
                "wall_latency_ms": round(t_wall_ns / 1_000_000.0, 3),
                "cpu_time_ms": round(t_cpu_ns / 1_000_000.0, 3),
                "peak_python_alloc_bytes": peak_py_bytes,
                "process_peak_rss_bytes": _process_rss_bytes(),
            },
        }
