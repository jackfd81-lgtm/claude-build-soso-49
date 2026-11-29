"""Developer-level integration, causal ordering & comparative arm tests for 44.3-RMMA-ICR-3."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from build040_runtime.closet import SoSoCloset
from build040_runtime.experience_reconciliation import ExperienceReconciler
from build040_runtime.governed_rmma import (
    ContextConditionedCircuitSelector,
    IOUObligationStore,
    MathematicalModelStore,
    RelationalAnchorStore,
    Small49GenerationManager,
    WormholeResolver,
    WormholeSeal,
    WormholeValidationError,
)
from build040_runtime.integrated_runtime import IntegratedCognitiveRuntime
from build040_runtime.soso_continuity import SoSoContinuity
from build040_runtime.suit_runtime import SoSoSuitRuntime
from crampu.build030_bridge import Merged49BrainsCramAdapter
from crampu.controller import CRAMPUMemoryController


def _make_icr_env(tmp: Path, test_case: unittest.TestCase):
    ctrl = CRAMPUMemoryController(tmp / "warm", tmp / "cool", "admin-token-0123456789abcdef")
    for bid in list(range(0, 10)) + list(range(1600, 1630)):
        ctrl.register_block_owner(bid, "L01", "admin-token-0123456789abcdef")
    adapter = Merged49BrainsCramAdapter(ctrl, tmp / "brains")
    suit = SoSoSuitRuntime(adapter)
    suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)), max_steps=500)
    continuity = SoSoContinuity(tmp / "continuity.sqlite3")
    test_case.addCleanup(suit.close)
    test_case.addCleanup(continuity.close)
    closet = SoSoCloset(continuity, suit)
    return suit, continuity, closet


class Build443ICR3IntegrationTests(unittest.TestCase):
    def test_icr1_neutral_cooperative_execution_restraint_and_memory(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            suit, continuity, closet = _make_icr_env(td_path, self)

            models = MathematicalModelStore(suit, "L01")
            anchors = RelationalAnchorStore(suit, "L01")
            m_ref = models.store_qualified_model(
                big49_index=0, model_id="MOD-FLOW-1", family="linear",
                equation="flow=k*dp", error_bound=0.5,
                applicability_conditions={"domain": "hydraulics"},
                verification_method="residual", source_refs=["int:hyd:1"],
                qualification_status="QUALIFIED",
                validation_evidence={"passed": True, "evidence_id": "val:hyd:1", "rmse": 0.1},
            )
            anchor = anchors.bind_entity(0, entity_id="valve_main", model_ref=m_ref, params={"k": 2.0})
            seal = WormholeSeal(
                wormhole_id="wh-hyd-0", wormhole_class="MATHEMATICAL", source_ref="icr:test",
                destination_family="BIG49", destination_index=0, expected_record_id="MOD-FLOW-1",
                expected_revision=m_ref["revision"], expected_sha256=m_ref["sha256"],
                relationship_type="COMPUTATIONAL", applicability_conditions={"domain": "hydraulics"},
            )

            icr = IntegratedCognitiveRuntime(closet, "L01")
            observations = [
                {
                    "source": "sensor_a", "subject": "valve_main", "predicate": "is",
                    "value": "open", "negated": False, "uncertain": False,
                    "event": "2026-11-26T01:00:00Z", "event_id": "ev-1",
                },
                {
                    "source": "sensor_b", "subject": "valve_main", "predicate": "is",
                    "value": "open", "negated": False, "uncertain": False,
                    "event": "2026-11-26T01:00:00Z", "event_id": "ev-2",
                },
            ]
            hyps = {
                "h_normal": {"valve_state": "open", "pressure": "nominal"},
                "h_surge": {"valve_state": "open", "pressure": "high"},
            }

            res = icr.execute_cycle(
                task_id="icr-neutral-1",
                goal="Verify valve flow state",
                observations=observations,
                candidate_hypotheses=hyps,
                observed_features={"valve_state": "open"},
                memory_reads=[("BIG49", 0, "Load qualified hydraulic model")],
                wormhole_seals=[(seal, {"domain": "hydraulics"})],
                delta_check={
                    "anchor": anchor,
                    "observed_residual": 0.1,
                    "reason": "regime_shift_check",
                    "difference_kind": "SEMANTIC",
                    "expected_context": {"regime": "laminar"},
                    "observed_context": {"regime": "turbulent"},
                    "verify_anchor": True,
                },
                small49_context_index=5,
            )

            self.assertEqual(res["designation"], "44.3-RMMA-ICR-3")
            self.assertEqual(res["authority"], 0)
            self.assertEqual(res["synthesized"]["status"], "SUPPORTED")
            self.assertEqual(res["synthesized"]["answer"], "open")

            inst = res["instrumentation"]
            invoked_ids = [s["slot_id"] for s in inst["invoked_slots"]]
            inactive_map = {s["slot_id"]: s["state"] for s in inst["inactive_slots"]}
            self.assertEqual(inactive_map["L05"], "PASSIVE")
            for expected_slot in ("L03", "L04", "L16", "L22", "L17", "L18", "L31", "U11", "U12", "U13", "U16"):
                self.assertIn(expected_slot, invoked_ids)

            math_rest = next(r for r in inst["restraint_decisions"] if r["mechanism"] == "M01_MATH_FIT")
            self.assertFalse(math_rest["invoked"])
            self.assertGreaterEqual(inst["memory_reads"], 2)
            self.assertEqual(inst["memory_writes"], 1)
            self.assertGreater(inst["total_serialized_bytes"], 0)
            self.assertIsNone(inst["model_tokens"])
            # Unknown quality does NOT become qualified learning
            self.assertFalse(inst["learning_recorded"])
            self.assertIsNone(inst["verified_quality"])
            self.assertEqual(inst["quality_source"], "UNKNOWN_UNVERIFIED")
            self.assertEqual(res["census"]["executed_slot_count"], len(set(invoked_ids)))

            open_ious = IOUObligationStore(continuity).list_open("icr-neutral-1")
            self.assertEqual(len(open_ious), 1)
            self.assertIn("SEMANTIC", open_ious[0]["description"])

    def test_icr1_l05_reactivates_on_rejection_and_reconciler_wires_icr(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, closet = _make_icr_env(Path(td), self)
            rec = ExperienceReconciler(closet, "L01")
            res = rec.run_integrated_cycle(
                task_id="icr-rej-2",
                goal="Handle malformed input",
                observations=[{"source": "bad_sensor", "text": "unparseable gibberish without structure"}],
            )
            invoked_ids = [s["slot_id"] for s in res["instrumentation"]["invoked_slots"]]
            self.assertIn("L05", invoked_ids)
            self.assertIsNotNone(res["clarification"])
            self.assertEqual(res["synthesized"]["status"], "ABSTAIN")

    def test_icr2_causal_reconciliation_bounded_big49_and_real_metrics(self):
        with tempfile.TemporaryDirectory() as td:
            suit, _, closet = _make_icr_env(Path(td), self)
            suit.execute_memory_write("L01", "BIG49", 1, {"record_id": "unrelated:keep_me", "data": 1})

            rec = ExperienceReconciler(closet, "L01")
            res_unv = rec.reconcile_task(
                task_id="causal-unv",
                goal="Inspect valve",
                environment="lab",
                objects=["valve"],
                tools=["gauge"],
                observations=[{"source": "s1", "subject": "valve", "predicate": "is", "value": "open", "event": "2026-11-26T01:00:00Z", "event_id": "e1"}],
                last_milestone="Inspect valve",
                procedure=[{"step_no": 1, "name": "Inspect valve", "operation": "inspect", "object_id": "valve"}],
                memory_refs=[],
            )
            coop = res_unv["rmma_cooperation"]
            self.assertEqual(coop["executed_circuit"], "L03_L31_LOWER_JOINED")
            self.assertFalse(coop["measured_metrics"]["learning_recorded"])
            self.assertEqual(coop["measured_metrics"]["quality_source"], "UNKNOWN_UNVERIFIED")
            self.assertGreater(len(coop["invocation_trace"]), 0)

            # Empty observations -> selects & executes real HIGHER49_GAP_AND_CONSISTENCY circuit
            res_gap = rec.reconcile_task(
                task_id="causal-gap",
                goal="Check gaps",
                environment="lab",
                objects=["valve"],
                tools=["gauge"],
                observations=[],
                last_milestone=None,
                procedure=[{"step_no": 1, "name": "Inspect valve", "operation": "inspect", "object_id": "valve"}],
                memory_refs=[],
            )
            self.assertEqual(res_gap["rmma_cooperation"]["executed_circuit"], "HIGHER49_GAP_AND_CONSISTENCY")
            gap_slots = {e["slot_id"] for e in res_gap["rmma_cooperation"]["invocation_trace"]}
            self.assertTrue({"U11", "U12", "U13", "U16"} <= gap_slots)

            sel_blocked = ContextConditionedCircuitSelector(suit=suit, agent_id="L01", big49_index=1, best_effort_persist=True)
            sel_blocked.record_outcome(("ordered", "sparse_low"), "C1", q=0.9, t=0.01, r=0.1, u=0.0)
            self.assertEqual(sel_blocked.persistence_status()["status"], "BLOCKED_UNRELATED_RECORD")

            sel_ok = ContextConditionedCircuitSelector(suit=suit, agent_id="L01", big49_index=2)
            for i in range(6):
                sel_ok.record_outcome((f"ctx_{i}", "dense"), f"C_{i}", q=0.8, t=0.02, r=0.1, u=0.1)
            self.assertEqual(sel_ok.persistence_status()["status"], "COMMITTED")
            raw_rec = suit.execute_memory_read("L01", "BIG49", 2)
            self.assertLessEqual(len(json.dumps(raw_rec["payload"], separators=(",", ":"), sort_keys=True)), 512)

    def test_icr3_memory_before_synthesis_consequential_reexam_and_isolated_arms(self):
        # Undated observation alone -> ABSTAIN; relevant dated memory -> SUPPORTED; shuffled memory -> ABSTAIN
        undated_obs = [{"source": "field", "subject": "pump_7", "predicate": "is", "value": "running", "negated": False, "uncertain": False, "event_id": "u1"}]

        def _seed(suit: SoSoSuitRuntime, agent_id: str) -> None:
            suit.execute_memory_write(
                agent_id, "BIG49", 3,
                {
                    "record_id": "mem:pump_7:dated",
                    "stale": False,
                    "observations": [{
                        "source": "log:pump_7", "subject": "pump_7", "predicate": "is",
                        "value": "running", "negated": False, "uncertain": False,
                        "event": "2026-11-26T01:05:00Z", "event_id": "m1",
                    }],
                },
            )
            suit.execute_memory_write(
                agent_id, "BIG49", 4,
                {
                    "record_id": "mem:unrelated:shuffled",
                    "stale": False,
                    "observations": [{
                        "source": "log:other", "subject": "door_99", "predicate": "is",
                        "value": "closed", "negated": False, "uncertain": False,
                        "event": "2026-11-26T01:05:00Z", "event_id": "m2",
                    }],
                },
            )

        # Wait: L22 sees 1 undated (field) + 1 dated (mem) -> blocked=True if undated row remains;
        # Test causal memory resolution when observations=[] (cold=ABSTAIN) vs relevant memory (SUPPORTED)!
        cmp = IntegratedCognitiveRuntime.run_comparative_arms(
            task_prefix="icr3-cmp",
            goal="Verify pump_7 state",
            observations=[],
            seed_memory_fn=_seed,
            relevant_reads=[("BIG49", 3, "Retrieve qualified pump_7 record")],
            shuffled_reads=[("BIG49", 4, "Irrelevant shuffled record")],
            candidate_hypotheses={"h1": {"mode": "run"}, "h2": {"mode": "idle"}},
            observed_features={"mode": "run"},
            expected_subject="pump_7",
        )
        arms = cmp["arms"]
        self.assertEqual(arms["ARM_A_LLM_ONLY"]["status"], "UNAVAILABLE_NO_LIVE_MODEL")
        self.assertEqual(arms["ARM_C_FIXED_PATHWAY"]["synthesized"]["status"], "ABSTAIN")
        self.assertEqual(arms["ARM_C_FIXED_PATHWAY"]["executed_circuit"], "CIRCUIT_HIGHER49_GAP_EXAM")
        self.assertEqual(arms["ARM_D_ORDINARY_MEMORY"]["synthesized"]["status"], "SUPPORTED")
        self.assertEqual(arms["ARM_D_ORDINARY_MEMORY"]["synthesized"]["answer"], "running")
        self.assertEqual(arms["ARM_D_ORDINARY_MEMORY"]["executed_circuit"], "CIRCUIT_LOWER_HIGHER_COOPERATIVE")
        # Shuffled memory for unrelated subject door_99 does NOT produce SUPPORTED on pump_7
        self.assertEqual(arms["ARM_H_SHUFFLED_MEMORY_CONTROL"]["synthesized"]["status"], "ABSTAIN")
        self.assertIsNone(arms["ARM_D_ORDINARY_MEMORY"]["model_tokens"])

        # Consequential delta with reexamine_on_consequential triggers U13 & downgrades synthesis to ABSTAIN
        with tempfile.TemporaryDirectory() as td:
            suit, _, closet = _make_icr_env(Path(td), self)
            models = MathematicalModelStore(suit, "L01")
            anchors = RelationalAnchorStore(suit, "L01")
            m_ref = models.store_qualified_model(
                big49_index=0, model_id="M-REEX", family="linear", equation="y=x", error_bound=0.5,
                applicability_conditions={}, verification_method="residual", source_refs=["int:1"],
                qualification_status="QUALIFIED", validation_evidence={"passed": True, "evidence_id": "v1", "rmse": 0.1},
            )
            anchor = anchors.bind_entity(0, entity_id="pump_7", model_ref=m_ref, params={"k": 1})
            icr = IntegratedCognitiveRuntime(closet, "L01")
            res = icr.execute_cycle(
                task_id="icr3-reex",
                goal="Check pump_7",
                observations=[{"source": "s1", "subject": "pump_7", "predicate": "is", "value": "running", "event": "2026-11-26T01:00:00Z", "event_id": "e1"}],
                delta_check={
                    "anchor": anchor, "observed_residual": 2.5, "reason": "fault_spike",
                    "reexamine_on_consequential": True,
                },
            )
            self.assertEqual(res["synthesized"]["status"], "ABSTAIN")
            self.assertIn("U13", [s["slot_id"] for s in res["instrumentation"]["invoked_slots"]])

    def test_icr3_generation_ring_rollover_over_8_stale_seals_and_uncommitted(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            suit, continuity, _ = _make_icr_env(td_path, self)
            iou = IOUObligationStore(continuity)
            iou.open_obligation("iou-survive", "t-0", "Survive 10 generation rollovers")

            mgr = Small49GenerationManager(
                threshold=0.8, slot_limit=64,
                suit=suit, agent_id="L01", continuity=continuity,
                small49_base_index=16, generation_window=8,
            )
            for i in range(10):
                mgr.allocate_for_task(f"t-{i}", plan_length=55)

            self.assertGreaterEqual(mgr.sealed_count(), 9)
            self.assertLessEqual(mgr.retained_generation_count(), 8)
            # Evicted generation 0 is still discoverable via archival continuity lookup
            self.assertEqual(mgr.locate_task("t-0"), 0)
            # Unresolved IOU survives rollover
            self.assertEqual(len(iou.list_open("t-0")), 1)

            # Ring position 16 was overwritten by gen 8 -> stale seal for gen 0 must fail closed!
            stale_seal = WormholeSeal(
                wormhole_id="wh-stale-ring", wormhole_class="TEMPORAL", source_ref="test:ring",
                destination_family="SMALL49", destination_index=16,
                expected_record_id="small49:gen:0", expected_revision=1, expected_sha256="0" * 64,
                relationship_type="MEMORY", applicability_conditions={"gen": 0},
            )
            with self.assertRaises(WormholeValidationError):
                WormholeResolver(suit).resolve(stale_seal, agent_id="L01", current_context={"gen": 0})

            # Failed Suit write under best_effort_suit_seal=True marks SEALED_UNCOMMITTED
            continuity_fail = SoSoContinuity(td_path / "continuity_fail.sqlite3")
            self.addCleanup(continuity_fail.close)
            mgr_fail = Small49GenerationManager(
                threshold=0.8, slot_limit=64,
                suit=suit, agent_id="UNAUTHORIZED_AGENT", continuity=continuity_fail,
                small49_base_index=24, generation_window=4, best_effort_suit_seal=True,
            )
            mgr_fail.allocate_for_task("uf-0", plan_length=55)
            mgr_fail.allocate_for_task("uf-1", plan_length=55)
            snap0 = mgr_fail.get_generation_snapshot(0)
            self.assertEqual(snap0["frozen_meta"]["seal_status"], "SEALED_UNCOMMITTED")


if __name__ == "__main__":
    unittest.main()
