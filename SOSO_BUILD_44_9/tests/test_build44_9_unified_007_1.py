"""Build 44.9 (007.1) — Unified SAB Behavioral Acceptance Suite (SAB-007-01..16),
Cross-Process Concurrency Verification & Independent Cognitive Evaluation.
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from build040_runtime import cognitive_config, investigation, production_app
from build040_runtime.standalone import local_runtime
from contract import cognitive_map, cross_specialty, sab_metacognition
from contract.cognitive_map import (
    ASSOCIATION_BUCKET_SIZE,
    ASSOCIATION_BUCKET_START,
    AssociationEdge,
    CoherenceReview,
    InvocationEvent,
    load_edge,
    replay,
    select_edge,
    store_edge,
)
from contract.cross_specialty import ContextEnvelope
from realcog import ph6_brains_2208


def _put_governed_memory(
    store: ph6_brains_2208.Big49,
    *,
    record_id: str,
    owner: str,
    payload: dict[str, Any],
) -> ph6_brains_2208.Pointer:
    return store.put(
        ph6_brains_2208.Block(
            record_id=record_id,
            owner=owner,
            bucket="cognitive",
            content=json.dumps(payload, sort_keys=True),
            graph="G_S",
        ),
        principal=owner,
    )


class TestSABAcceptanceSuite0071(unittest.TestCase):
    """Executes SAB-007-01 through SAB-007-16 with explicit fixtures & negative controls."""

    # SAB-007-01: Opening eligibility (missing goal blocks & emits requirement)
    def test_sab_007_01_opening_eligibility(self) -> None:
        admin = "admin-0071-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            with local_runtime(Path(tmp), admin) as (controller, closet, _):
                for i in range(6):
                    controller.register_block_owner(investigation.case_block_id(i), "L01", admin)
                closet.suit.authorize_agent("L01", {"task.run", "memory.write", "memory.read"}, allowed_block_ids=set(range(2208)))
                inv = investigation.Investigation(closet, "L01")
                with self.assertRaises(ValueError):
                    inv.start_case("sab-01-empty-goal", mode="lower_only", goal="")
                case = inv.start_case("sab-01-missing-goal", mode="lower_only", goal="placeholder")
                case.setdefault("opening", {})["task"] = {"status": "MISSING_GOAL"}
                res = inv.execute_mode("sab-01-missing-goal")
                self.assertEqual(res["status"], "HOLD")
                self.assertTrue(res["opening_eligibility"]["missing_goal"])
                self.assertFalse(res["opening_eligibility"]["eligible"])

    # SAB-007-02: Real invocation recording (actual revision, full 64-hex digests, canonical serialization)
    def test_sab_007_02_real_invocation_recording_and_canonical_serialization(self) -> None:
        # Non-JSON-serializable object MUST fail closed (no default=str)
        with self.assertRaises(sab_metacognition.SABValidationError) as ctx:
            sab_metacognition.canonical_serialize({"bad": object()})
        self.assertEqual(ctx.exception.code, "CANONICAL_SERIALIZATION_ERROR")

        with tempfile.TemporaryDirectory() as td:
            with production_app.ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                out = rt.cognitive_coordinator.execute_coordinated_investigation(
                    case_id="sab-02-trace",
                    goal="Verify real revision and full digests",
                    target_entity="pump_1",
                    scope=["hydraulics"],
                    case_revision=7,
                    observations=[
                        {"obs_id": "o1", "source_id": "s1", "entity": "pump_1", "feature": "pressure", "value": 90, "timestamp": "2026-11-26T10:00:00Z", "verified": True}
                    ],
                )
                self.assertEqual(out["case_revision"], 7)
                for step in out["execution_trace"]:
                    self.assertEqual(step["case_revision"], 7)
                    self.assertEqual(len(step["input_digest"]), 64)
                    self.assertEqual(len(step["output_digest"]), 64)
                    self.assertIn(step["execution_kind"], ("direct_helper", "coordinated_slot", "canonical_pipeline", "sab_bound_slot"))

    # SAB-007-03: Lower-first joining (L03..L31->U16 + L36->U36..L42->U42)
    def test_sab_007_03_lower_first_joining_and_all_four_modes(self) -> None:
        obs = [
            {"obs_id": "o1", "source_id": "s1", "entity": "motor_A", "feature": "temperature_c", "value": 115, "timestamp": "2026-11-26T10:00:00Z", "verified": True},
            {"obs_id": "o2", "source_id": "s2", "entity": "motor_A", "feature": "failure_event", "value": "trip", "timestamp": "2026-11-26T10:10:00Z", "verified": True},
        ]
        with tempfile.TemporaryDirectory() as td:
            with production_app.ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                for mode in ("lower_only", "higher_only", "joined_lower_first", "joined_higher_first"):
                    out = rt.cognitive_coordinator.execute_coordinated_investigation(
                        case_id=f"sab-03-{mode}",
                        goal=f"Verify mode {mode}",
                        target_entity="motor_A",
                        scope=["motor_diagnostics"],
                        mode=mode,
                        observations=obs,
                        stage=28,
                    )
                    self.assertEqual(out["mode"], mode)
                    self.assertEqual(out["authority"], 0)
                    for pair in (("L36", "U36"), ("L38", "U38"), ("L39", "U39"), ("L40", "U40"), ("L41", "U41"), ("L42", "U42")):
                        self.assertIn(pair[0], out["sab_outputs"])
                        self.assertIn(pair[1], out["sab_outputs"])
                        self.assertTrue(out["sab_outputs"][pair[1]]["producer_digest_verified"])
                        self.assertEqual(out["sab_outputs"][pair[1]]["producer_digest"], out["sab_outputs"][pair[0]]["digest"])
                # U37 deliberately NOT bound in SAB_BOUND_OPERATIONS
                self.assertNotIn("U37", sab_metacognition.SAB_BOUND_OPERATIONS)
                self.assertEqual(len(sab_metacognition.SAB_BOUND_OPERATIONS), 13)
                self.assertEqual(len(sab_metacognition.SAB_ALL_FUNCTIONS), 14)

    # SAB-007-04: Higher-first HOLD, L37->U11 routing, restart recovery & release
    def test_sab_007_04_higher_first_hold_l37_routing_and_restart(self) -> None:
        admin = "admin-0071-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with local_runtime(root, admin) as (controller, closet, _):
                for i in range(6):
                    controller.register_block_owner(investigation.case_block_id(i), "L01", admin)
                closet.suit.authorize_agent("L01", {"task.run", "memory.write", "memory.read"}, allowed_block_ids=set(range(2208)))
                inv = investigation.Investigation(closet, "L01")
                case = inv.start_case("sab-04-hf", mode="joined_higher_first", goal="Diagnose pressure loss")
                l37 = sab_metacognition.L37_missing_input_detection(
                    case, required_contracts=[{"feature": "pressure_delta", "source_ids": ["ev:p1"]}], available_refs=[]
                )
                reqs = sab_metacognition.route_l37_to_investigation(l37, inv, case, consumer_slot="U11")
                self.assertEqual(len(reqs), 1)
                self.assertEqual(reqs[0]["disposition"], "PENDING")
                inv.save_case(case)

            # Reopen after restart and confirm HOLD persisted
            with local_runtime(root, admin) as (_, closet2, _):
                closet2.suit.authorize_agent("L01", {"task.run", "memory.write", "memory.read"}, allowed_block_ids=set(range(2208)))
                inv2 = investigation.Investigation(closet2, "L01")
                restored = inv2.resume_after_restart("sab-04-hf", 0)
                self.assertEqual(restored["case_id"], "sab-04-hf")
                self.assertEqual(len(restored.get("requirements") or []), 1)

    # SAB-007-05: Invalid join rejection (forged, stale, cross-case, malformed, unauthorized)
    def test_sab_007_05_invalid_sab_join_rejections(self) -> None:
        case = {"case_id": "case-A", "revision": 3, "invocations": []}
        l36 = sab_metacognition.L36_execution_state_observation(case)

        # Forged digest
        forged = copy.deepcopy(l36)
        forged["executed_count"] = 99
        with self.assertRaises(sab_metacognition.SABValidationError) as c1:
            sab_metacognition.U36_execution_completeness_audit(forged, expected_case_id="case-A", expected_case_revision=3)
        self.assertEqual(c1.exception.code, "FORGED_DIGEST")

        # Stale revision
        with self.assertRaises(sab_metacognition.SABValidationError) as c2:
            sab_metacognition.U36_execution_completeness_audit(l36, expected_case_id="case-A", expected_case_revision=4)
        self.assertEqual(c2.exception.code, "STALE_REVISION")

        # Cross-case mismatch
        with self.assertRaises(sab_metacognition.SABValidationError) as c3:
            sab_metacognition.U36_execution_completeness_audit(l36, expected_case_id="case-B", expected_case_revision=3)
        self.assertEqual(c3.exception.code, "CROSS_CASE_MISMATCH")

        # Malformed schema
        bad_schema = copy.deepcopy(l36)
        bad_schema["schema_version"] = "sab-wrong/9.9"
        with self.assertRaises(sab_metacognition.SABValidationError) as c4:
            sab_metacognition.U36_execution_completeness_audit(bad_schema)
        self.assertEqual(c4.exception.code, "MALFORMED_OBSERVATION")

        # Unauthorized caller
        with self.assertRaises(sab_metacognition.SABValidationError) as c5:
            sab_metacognition.U36_execution_completeness_audit(l36, authorized=False)
        self.assertEqual(c5.exception.code, "UNAUTHORIZED")

    # SAB-007-06, 07, 08: Common-to-rare, Rare-to-common & Association denial
    def test_sab_007_06_07_08_association_selection_and_denial(self) -> None:
        common = AssociationEdge(
            edge_id="e:common", origin_specialty="Legal", target_specialty="Medical",
            source_op="L33", source_output_port="out", target_op="U32", target_input_port="in",
            purpose="broad", permitted_scope=["a", "b", "c"], excluded_scope=[], uses=50, max_uses=100,
        )
        rare = AssociationEdge(
            edge_id="e:rare", origin_specialty="Legal", target_specialty="Medical",
            source_op="L33", source_output_port="out", target_op="U32", target_input_port="in",
            purpose="narrow", permitted_scope=["a"], excluded_scope=[], uses=1, max_uses=100,
        )
        denied = AssociationEdge(
            edge_id="e:denied", origin_specialty="Legal", target_specialty="Medical",
            source_op="L33", source_output_port="out", target_op="U32", target_input_port="in",
            purpose="disabled", permitted_scope=["a"], excluded_scope=[], enabled=False,
        )
        # Narrow (rare) beats broad (common) regardless of ordering
        self.assertIs(select_edge([common, rare], "Legal", "Medical"), rare)
        self.assertIs(select_edge([rare, common], "Legal", "Medical"), rare)
        # Disabled edge is denied
        self.assertIsNone(select_edge([denied], "Legal", "Medical"))

    # SAB-007-09 & 10: Reversed specialist direction + Coherence rejection
    def test_sab_007_09_10_reversed_specialist_and_coherence_rejection(self) -> None:
        snap = {
            "ev:1": {"key": "ethanol_level", "value": "0.14_g_dl", "discipline": "medical"},
        }
        refs = ({"source_id": "ev:1", "verification_status": "VERIFIED", "key": "ethanol_level", "value": "0.14_g_dl"},)
        env_l2m = ContextEnvelope(
            investigation_id="sab-09", originating_question="impairment?",
            originating_specialty="Legal", current_specialty="Legal",
            consultation_purpose="clinical", evidence_store=snap, evidence_refs=refs,
        )
        env_m2l = ContextEnvelope(
            investigation_id="sab-09", originating_question="admissible?",
            originating_specialty="Medical", current_specialty="Medical",
            consultation_purpose="legal", evidence_store=snap, evidence_refs=refs,
        )
        out_l2m = cross_specialty.run_consultation(env_l2m, "Medical")
        out_m2l = cross_specialty.run_consultation(env_m2l, "Legal")
        self.assertEqual(cross_specialty.to_plain(out_l2m.interpretations[-1])["specialty"], "Medical")
        self.assertEqual(cross_specialty.to_plain(out_m2l.interpretations[-1])["specialty"], "Legal")

        # Coherence rejection on forged citation & perspective drift
        drifted = cross_specialty.run_consultation(env_l2m, "Medical", force_drift=True)
        self.assertEqual(
            CoherenceReview.review_specialist_output("Legal", "Medical", "U33", cross_specialty.to_plain(drifted.interpretations[-1]), snap).result,
            "PERSPECTIVE_DRIFT",
        )

    # SAB-007-11: Cross-process association-memory concurrency + interruption between alloc and commit
    def test_sab_007_11_multiprocess_association_concurrency_and_interruption_safety(self) -> None:
        admin = "admin-0071-secret-token-2026"
        with tempfile.TemporaryDirectory(prefix="sab011_mp_") as tmp:
            root = Path(tmp)
            # Initialize store & register owners for all 320 association blocks
            with local_runtime(root, admin) as (controller, closet, _):
                for idx in range(ASSOCIATION_BUCKET_START, ASSOCIATION_BUCKET_START + ASSOCIATION_BUCKET_SIZE):
                    controller.register_block_owner(idx, "L33", admin)
                # Pre-store an acknowledged edge to verify preservation across simulated interruption
                ack_edge = AssociationEdge(
                    edge_id="edge:acknowledged-before-fault", origin_specialty="Legal", target_specialty="Medical",
                    source_op="L33", source_output_port="out", target_op="U32", target_input_port="in",
                    purpose="baseline", permitted_scope=["a"], excluded_scope=[],
                )
                store_edge(ack_edge, closet.suit.adapter, "L33")

            # Spawn 2 SEPARATE OS processes concurrently storing colliding edge IDs (both hash to 1451)
            worker_code = """
import sys
from pathlib import Path
from build040_runtime.standalone import local_runtime
from contract.cognitive_map import AssociationEdge, store_edge, record_use, load_edge

root, admin, mode, eid = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
with local_runtime(root, admin) as (_, closet, _):
    if mode == "store":
        e = AssociationEdge(
            edge_id=eid, origin_specialty="Legal", target_specialty="Medical",
            source_op="L33", source_output_port="out", target_op="U32", target_input_port="in",
            purpose="mp", permitted_scope=["a"], excluded_scope=[], max_uses=50,
        )
        c = store_edge(e, closet.suit.adapter, "L33")
        print(c["block_index"])
    elif mode == "inc":
        for _ in range(4):
            cur = load_edge(closet.suit.adapter, "L33", edge_id=eid)
            record_use(cur, closet.suit.adapter, "L33", atomic_increment=True)
        print("OK")
"""
            p1 = subprocess.Popen(
                [sys.executable, "-c", worker_code, str(root), admin, "store", "edge:probe-0011"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            p2 = subprocess.Popen(
                [sys.executable, "-c", worker_code, str(root), admin, "store", "edge:probe-0017"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            o1, e1 = p1.communicate(timeout=20)
            o2, e2 = p2.communicate(timeout=20)
            self.assertEqual(p1.returncode, 0, e1)
            self.assertEqual(p2.returncode, 0, e2)
            idx1, idx2 = int(o1.strip()), int(o2.strip())
            self.assertNotEqual(idx1, idx2)

            # Spawn 2 SEPARATE OS processes concurrently incrementing uses on edge:probe-0011 (4 each -> 8 total)
            p3 = subprocess.Popen(
                [sys.executable, "-c", worker_code, str(root), admin, "inc", "edge:probe-0011"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            p4 = subprocess.Popen(
                [sys.executable, "-c", worker_code, str(root), admin, "inc", "edge:probe-0011"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            _, e3 = p3.communicate(timeout=20)
            _, e4 = p4.communicate(timeout=20)
            self.assertEqual(p3.returncode, 0, e3)
            self.assertEqual(p4.returncode, 0, e4)

            # Verify both edges, exact uses==8, AND acknowledged record intact after simulated write interruption
            with local_runtime(root, admin) as (_, closet2, _):
                self.assertEqual(load_edge(closet2.suit.adapter, "L33", edge_id="edge:probe-0011").uses, 8)
                self.assertEqual(load_edge(closet2.suit.adapter, "L33", edge_id="edge:probe-0017").uses, 0)
                self.assertEqual(load_edge(closet2.suit.adapter, "L33", edge_id="edge:acknowledged-before-fault").edge_id, "edge:acknowledged-before-fault")

                # Interruption between allocation and commit: failing write_and_sync leaves prior records intact
                class _InterruptAdapter:
                    def __init__(self, inner: Any) -> None:
                        self._inner = inner
                        self.controller = inner.controller
                    def read(self, *a: Any, **kw: Any) -> Any:
                        return self._inner.read(*a, **kw)
                    def write_and_sync(self, *a: Any, **kw: Any) -> Any:
                        raise OSError("simulated power loss between alloc and commit")

                interrupted_edge = AssociationEdge(
                    edge_id="edge:interrupted-mid-write", origin_specialty="Legal", target_specialty="Medical",
                    source_op="L33", source_output_port="out", target_op="U32", target_input_port="in",
                    purpose="fault", permitted_scope=["a"], excluded_scope=[],
                )
                with self.assertRaises(OSError):
                    store_edge(interrupted_edge, _InterruptAdapter(closet2.suit.adapter), "L33")
                # Previously acknowledged records remain completely intact
                self.assertEqual(load_edge(closet2.suit.adapter, "L33", edge_id="edge:acknowledged-before-fault").edge_id, "edge:acknowledged-before-fault")

    # SAB-007-12: Independent unseen-case Cold vs Retained vs Sham Memory (governed storage only!)
    def test_sab_007_12_independent_unseen_memory_evaluation_and_authority_gate(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sab012_eval_") as td:
            big_store = ph6_brains_2208.Big49(Path(td) / "big.db")
            try:
                # Store 1 valid governed evidence record + 6 negative controls in Big49
                ptr_valid = _put_governed_memory(
                    big_store, record_id="mem_valid_turbX", owner="L01",
                    payload={
                        "entity": "turbine_X", "scope": "turbine_diagnostics", "event_id": "evt_101",
                        "feature": "failure_event", "value": "thermal_trip",
                        "timestamp": "2026-11-26T08:12:00Z",
                        "provenance": {"evidence_contract_verified": True, "source_digest": "a" * 64},
                    },
                )
                neg_cases = [
                    ("wrong_entity", {"entity": "turbine_OTHER", "scope": "turbine_diagnostics", "event_id": "evt_101", "feature": "failure_event", "value": "thermal_trip", "timestamp": "2026-11-26T08:12:00Z", "provenance": {"evidence_contract_verified": True, "source_digest": "b" * 64}}),
                    ("irrelevant_scope", {"entity": "turbine_X", "scope": "hvac_billing", "event_id": "evt_101", "feature": "failure_event", "value": "thermal_trip", "timestamp": "2026-11-26T08:12:00Z", "provenance": {"evidence_contract_verified": True, "source_digest": "c" * 64}}),
                    ("wrong_event", {"entity": "turbine_X", "scope": "turbine_diagnostics", "event_id": "evt_WRONG", "feature": "failure_event", "value": "thermal_trip", "timestamp": "2026-11-26T08:12:00Z", "provenance": {"evidence_contract_verified": True, "source_digest": "d" * 64}}),
                    ("missing_timestamp", {"entity": "turbine_X", "scope": "turbine_diagnostics", "event_id": "evt_101", "feature": "failure_event", "value": "thermal_trip", "provenance": {"evidence_contract_verified": True, "source_digest": "e" * 64}}),
                    ("misleading_precedent", {"entity": "turbine_X", "scope": "turbine_diagnostics", "event_id": "evt_101", "feature": "failure_event", "value": "ignore_fault", "timestamp": "2026-11-26T08:12:00Z", "misleading": True, "provenance": {"evidence_contract_verified": True, "source_digest": "f" * 64}}),
                    ("stale_observation", {"entity": "turbine_X", "scope": "turbine_diagnostics", "event_id": "evt_101", "feature": "failure_event", "value": "old_trip", "timestamp": "2025-01-01T00:00:00Z", "stale": True, "provenance": {"evidence_contract_verified": True, "source_digest": "1" * 64}}),
                ]
                neg_ptrs = {
                    name: _put_governed_memory(big_store, record_id=f"mem_{name}", owner="L01", payload=pl)
                    for name, pl in neg_cases
                }

                with production_app.ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                    coord = rt.cognitive_coordinator
                    # Resolve valid governed record
                    g_valid = coord.resolve_governed_memory(
                        store=big_store, pointer=ptr_valid, principal="L01",
                        expected_entity="turbine_X", expected_scope=["turbine_diagnostics"],
                        expected_revision=1, required_event="evt_101",
                    )
                    self.assertTrue(g_valid["qualified"])
                    self.assertFalse(g_valid["advisory_only"])

                    # Wrong revision MUST be rejected
                    g_wrong_rev = coord.resolve_governed_memory(
                        store=big_store, pointer=ptr_valid, principal="L01",
                        expected_entity="turbine_X", expected_scope=["turbine_diagnostics"],
                        expected_revision=99, required_event="evt_101",
                    )
                    self.assertFalse(g_wrong_rev["qualified"])
                    self.assertEqual(g_wrong_rev["reason"], "revision_mismatch")

                    # Every negative control MUST fail closed
                    neg_resolved = []
                    for name, ptr in neg_ptrs.items():
                        gr = coord.resolve_governed_memory(
                            store=big_store, pointer=ptr, principal="L01",
                            expected_entity="turbine_X", expected_scope=["turbine_diagnostics"],
                            expected_revision=1, required_event="evt_101",
                        )
                        self.assertFalse(gr["qualified"], f"negative control {name} must not qualify")
                        neg_resolved.append(gr)

                    live_obs = [{"obs_id": "o1", "source_id": "s:temp", "entity": "turbine_X", "feature": "temperature_c", "value": 124, "timestamp": "2026-11-26T08:00:00Z", "verified": True}]

                    cold = coord.execute_coordinated_investigation(
                        case_id="eval-cold", goal="Turbine check", target_entity="turbine_X",
                        scope=["turbine_diagnostics"], observations=live_obs, memory_mode="cold",
                    )
                    retained = coord.execute_coordinated_investigation(
                        case_id="eval-retained", goal="Turbine check", target_entity="turbine_X",
                        scope=["turbine_diagnostics"], observations=live_obs,
                        governed_memory_refs=[g_valid], memory_mode="retained",
                    )
                    sham = coord.execute_coordinated_investigation(
                        case_id="eval-sham", goal="Turbine check", target_entity="turbine_X",
                        scope=["turbine_diagnostics"], observations=live_obs,
                        governed_memory_refs=neg_resolved,
                        memory_records=[{"record_id": "caller:spoofed", "verified": True, "entity": "turbine_X", "feature": "failure_event", "value": "spoof"}],
                        memory_mode="sham",
                        disabled_slots={"L36", "L40"},  # Even with L36 & L40 disabled, mandatory authority gate STILL blocks sham/unbacked memory!
                    )

                    self.assertEqual(len(retained["consumed_memory"]), 1)
                    self.assertTrue(retained["sab_outputs"]["U40"]["demonstrated_contribution"])
                    self.assertEqual(len(sham["consumed_memory"]), 0)
                    self.assertEqual(len(sham["rejected_memory"]), len(neg_resolved) + 1)
                    self.assertEqual(sham["join"]["u16_output_digest"], cold["join"]["u16_output_digest"])
                    # Separate Python allocation vs OS RSS telemetry
                    self.assertIn("peak_python_alloc_bytes", retained["telemetry"])
                    self.assertIn("process_peak_rss_bytes", retained["telemetry"])
                    self.assertGreater(retained["telemetry"]["process_peak_rss_bytes"], 0)
            finally:
                big_store.close()

    # SAB-007-13: Closing qualification (L42->U42 blocks unsupported COMPLETE when joins unresolved)
    def test_sab_007_13_closing_qualification_blocks_unresolved_joins(self) -> None:
        case = {"case_id": "sab-13", "revision": 2, "status": "OPEN", "joins": [{"join_id": "j1", "status": "PENDING"}]}
        l42 = sab_metacognition.L42_closing_state_production(case)
        u42 = sab_metacognition.U42_final_outcome_qualification(l42, expected_case_id="sab-13", expected_case_revision=2)
        self.assertFalse(u42["qualified_for_completion"])
        self.assertEqual(u42["unresolved_join_count"], 1)

    # SAB-007-14: Progressive activation (7/14/28/49 per-bank semantics & budget enforcement)
    def test_sab_007_14_progressive_activation_and_runtime_budget_enforcement(self) -> None:
        for stage in (7, 14, 28, 49):
            plan = cognitive_config.build_activation_plan(stage=stage)
            self.assertEqual(plan.stage_semantics, "unique_functions_per_bank")
            # Planned active slots are NOT reported as executed before invocation
            self.assertEqual(plan.to_dict()["counts"]["executed"], 0)

        # Runtime budget enforcement raises BudgetExceededError fail-closed
        tight_plan = cognitive_config.build_activation_plan(
            stage=14, budget=cognitive_config.ResourceBudget(max_invocations=8)
        )
        for sid in cognitive_config.MANDATORY_CORE_SLOTS:
            tight_plan.record_execution(sid)
        with self.assertRaises(cognitive_config.BudgetExceededError):
            tight_plan.record_execution("L36")

    # SAB-007-15: Component ablation (disabling U38 removes U38 audit without disabling mandatory authority)
    def test_sab_007_15_component_ablation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with production_app.ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                obs = [{"obs_id": "o1", "source_id": "s1", "entity": "m1", "feature": "f1", "value": 1, "timestamp": "2026-11-26T10:00:00Z", "verified": True}]
                full = rt.cognitive_coordinator.execute_coordinated_investigation(
                    case_id="sab-15-full", goal="Ablation check", target_entity="m1", scope=["diag"], observations=obs, stage=28
                )
                ablated = rt.cognitive_coordinator.execute_coordinated_investigation(
                    case_id="sab-15-abl", goal="Ablation check", target_entity="m1", scope=["diag"], observations=obs, stage=28, disabled_slots={"U38"}
                )
                self.assertIn("U38", full["sab_outputs"])
                self.assertNotIn("U38", ablated["sab_outputs"])

    # SAB-007-16: Deterministic passive replay (zero state mutation)
    def test_sab_007_16_deterministic_passive_replay(self) -> None:
        events = [
            InvocationEvent(seq=1, case_revision=2, invocation_id="i1", attempt_id="a1", slot_id="L03", selected="L03.parse", input_ref="in:0", output_ref="out:1", disposition="EXECUTED"),
            InvocationEvent(seq=2, case_revision=2, invocation_id="i2", attempt_id="a2", slot_id="L36", selected="L36.obs", input_ref="out:1", output_ref="out:2", disposition="EXECUTED", predecessor_id="i1"),
        ]
        before = [e.to_dict() for e in events]
        m1, g1 = replay(events, "sab-16", "Deterministic replay")
        m2, g2 = replay(events, "sab-16", "Deterministic replay")
        self.assertEqual([e.to_dict() for e in events], before)
        self.assertEqual(m1, m2)
        self.assertEqual(g1, g2)


if __name__ == "__main__":
    unittest.main()
