"""Acceptance tests M01-M07 for Consolidated Research Objectives & RMMA Architecture."""
from __future__ import annotations

import gc
import math
import tempfile
import unittest
import warnings
from pathlib import Path

from build040_runtime.governed_rmma import (
    CapacityPreflightError,
    IOUObligationStore,
    MathematicalModelStore,
    ProceduralReuseEngine,
    RelationalAnchorStore,
    WORMHOLE_CLASSES,
    WormholeResolver,
    WormholeSeal,
    WormholeValidationError,
    ContextConditionedCircuitSelector,
    RelationshipRestraintError,
    RelationshipRestraintValidator,
    SemanticAdmissionController,
    Small49GenerationManager,
    WorkingSetPreflight,
    audit_98_slot_census,
    compete_motion_models,
)
from build040_runtime.closet import SoSoCloset
from build040_runtime.experience_reconciliation import ExperienceReconciler
from build040_runtime.soso_continuity import SoSoContinuity
from build040_runtime.suit_runtime import SoSoSuitRuntime
from crampu.build030_bridge import Merged49BrainsCramAdapter
from crampu.controller import BIG49, CRAMPUMemoryController, SMALL49, TOTAL


def _make_env(tmp: Path, *, test_case: unittest.TestCase | None = None):
    ctrl = CRAMPUMemoryController(tmp / "warm", tmp / "cool", "admin-token-0123456789abcdef")
    for bid in list(range(0, 10)) + list(range(1600, 1620)) + list(range(1856, 1870)):
        ctrl.register_block_owner(bid, "L01", "admin-token-0123456789abcdef")
    adapter = Merged49BrainsCramAdapter(ctrl, tmp / "brains")
    suit = SoSoSuitRuntime(adapter)
    suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)), max_steps=500)
    continuity = SoSoContinuity(tmp / "continuity.sqlite3")
    if test_case is not None:
        test_case.addCleanup(suit.close)
        test_case.addCleanup(continuity.close)
    return ctrl, adapter, suit, continuity


class Build443RMMAArchitectureTests(unittest.TestCase):
    def test_m01_model_competition_rejects_false_circular_on_stationary(self):
        # Stationary object with slight sensor jitter (like Track E5): must prefer stationary, not circular
        stationary_pts = [
            (0.0, 100.0, 200.0), (1.0, 100.3, 199.8), (2.0, 99.8, 200.2),
            (3.0, 100.1, 200.1), (4.0, 99.9, 199.9), (5.0, 100.2, 200.0),
        ]
        res_stat = compete_motion_models(stationary_pts, held_out_count=2)
        self.assertEqual(res_stat["selected_family"], "stationary")
        self.assertLess(res_stat["selected_held_out_rmse"], 1.0)

        # True orbital object: circular wins on held-out RMSE
        orbit_pts = [
            (float(t), 300.0 + 50.0 * math.cos(0.5 * t), 300.0 + 50.0 * math.sin(0.5 * t))
            for t in range(10)
        ]
        res_orb = compete_motion_models(orbit_pts, held_out_count=3)
        self.assertEqual(res_orb["selected_family"], "circular")
        self.assertLess(res_orb["selected_held_out_rmse"], 1e-6)

        # Linear object: linear wins
        linear_pts = [(float(t), 10.0 + 4.0 * t, 20.0 - 2.0 * t) for t in range(8)]
        res_lin = compete_motion_models(linear_pts, held_out_count=2)
        self.assertEqual(res_lin["selected_family"], "linear")
        self.assertLess(res_lin["selected_held_out_rmse"], 1e-6)

    def test_m02_relational_compression_preserves_distinct_entity_identities(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _ = _make_env(Path(td), test_case=self)
            models = MathematicalModelStore(suit, "L01")
            anchors = RelationalAnchorStore(suit, "L01")

            # Store ONE shared circular model in Big49[0]
            m_ref = models.store_qualified_model(
                big49_index=0,
                model_id="MODEL-CIRCULAR-001",
                family="circular",
                equation="x(t)=cx+r*cos(w*t+phi); y(t)=cy+r*sin(w*t+phi)",
                error_bound=2.0,
                applicability_conditions={"min_points": 6, "max_rmse": 2.0},
                verification_method="held_out_rmse",
                source_refs=["int:vcog:orbit_cal"],
                qualification_status="QUALIFIED",
                validation_evidence={"passed": True, "evidence_id": "val:m02", "held_out_rmse": 0.05},
            )
            self.assertEqual(m_ref["authority"], 0)
            self.assertEqual(m_ref["family"], "BIG49")

            # Bind 3 distinct entities in Small49[0..2] to the single Big49 model
            a1 = anchors.bind_entity(0, entity_id="entity_A", model_ref=m_ref, params={"cx": 300, "cy": 300, "r": 40, "w": 0.5, "phi": 0.0})
            a2 = anchors.bind_entity(1, entity_id="entity_B", model_ref=m_ref, params={"cx": 300, "cy": 300, "r": 75, "w": 0.3, "phi": 0.5})
            a3 = anchors.bind_entity(2, entity_id="entity_C", model_ref=m_ref, params={"cx": 300, "cy": 300, "r": 90, "w": 0.2, "phi": 1.0})

            self.assertEqual(len({a1["entity_id"], a2["entity_id"], a3["entity_id"]}), 3)
            self.assertEqual(a1["model_anchor_sha256"], m_ref["sha256"])
            self.assertEqual(suit.adapter.big.count(), 1)
            self.assertEqual(suit.adapter.small.count(), 3)

    def test_m03_consequential_difference_branching(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _ = _make_env(Path(td), test_case=self)
            models = MathematicalModelStore(suit, "L01")
            anchors = RelationalAnchorStore(suit, "L01")
            m_ref = models.store_qualified_model(
                big49_index=0, model_id="MODEL-LIN-001", family="linear",
                equation="x=x0+vx*t", error_bound=1.5,
                applicability_conditions={"max_rmse": 1.5}, verification_method="residual",
                source_refs=["int:cal:1"],
                qualification_status="QUALIFIED",
                validation_evidence={"passed": True, "evidence_id": "val:m03", "rmse": 0.1},
            )
            anchor = anchors.bind_entity(0, entity_id="track_1", model_ref=m_ref, params={"x0": 0.0, "vx": 5.0})

            # Within error_bound (0.4 <= 1.5): non-consequential, no heavy analysis
            minor = anchors.evaluate_delta(anchor, observed_residual=0.4, reason="sensor_jitter")
            self.assertFalse(minor["consequential"])
            self.assertFalse(minor["trigger_deep_analysis"])

            # Exceeds error_bound (12.0 > 1.5): consequential branch preserved alongside anchor
            major = anchors.evaluate_delta(anchor, observed_residual=12.0, reason="regime_change_collision")
            self.assertTrue(major["consequential"])
            self.assertTrue(major["trigger_deep_analysis"])
            self.assertEqual(major["anchor_entity_id"], "track_1")

    def test_m04_governed_wormhole_navigation_six_classes_and_fail_closed(self):
        self.assertEqual(WORMHOLE_CLASSES, frozenset({"TEMPORAL", "SPATIAL", "MATHEMATICAL", "SEMANTIC", "DIFFERENTIAL", "PROCEDURAL"}))
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _ = _make_env(Path(td), test_case=self)
            models = MathematicalModelStore(suit, "L01")
            m_ref = models.store_qualified_model(
                big49_index=1, model_id="PROC-001", family="linear",
                equation="y=2*x", error_bound=0.5,
                applicability_conditions={"domain": "kinematics"},
                verification_method="residual", source_refs=["int:proc:1"],
                qualification_status="QUALIFIED", validation_evidence={"passed": True, "evidence_id": "val:m04", "rmse": 0.05},
            )
            resolver = WormholeResolver(suit)
            for idx, wcls in enumerate(sorted(WORMHOLE_CLASSES)):
                seal = WormholeSeal(
                    wormhole_id=f"wh-{idx}",
                    wormhole_class=wcls,
                    source_ref="case:current",
                    destination_family="BIG49",
                    destination_index=1,
                    expected_record_id="PROC-001",
                    expected_revision=m_ref["revision"],
                    expected_sha256=m_ref["sha256"],
                    relationship_type="COMPUTATIONAL",
                    applicability_conditions={"domain": "kinematics"},
                )
                resolved = resolver.resolve(seal, agent_id="L01", current_context={"domain": "kinematics"}, sequential_baseline_blocks=2208)
                self.assertEqual(resolved["authority"], 0)
                self.assertEqual(resolved["blocks_traversed"], 1)
                self.assertGreater(resolved["blocks_saved"], 2000)

            # Fail-closed on stale revision
            stale_seal = WormholeSeal(
                wormhole_id="wh-stale", wormhole_class="PROCEDURAL", source_ref="case:current",
                destination_family="BIG49", destination_index=1, expected_record_id="PROC-001",
                expected_revision=99, expected_sha256=m_ref["sha256"],
                relationship_type="COMPUTATIONAL", applicability_conditions={"domain": "kinematics"},
            )
            with self.assertRaises(WormholeValidationError):
                resolver.resolve(stale_seal, agent_id="L01", current_context={"domain": "kinematics"})

            # Fail-closed on failed applicability
            bad_ctx_seal = WormholeSeal(
                wormhole_id="wh-bad-ctx", wormhole_class="MATHEMATICAL", source_ref="case:current",
                destination_family="BIG49", destination_index=1, expected_record_id="PROC-001",
                expected_revision=m_ref["revision"], expected_sha256=m_ref["sha256"],
                relationship_type="COMPUTATIONAL", applicability_conditions={"domain": "kinematics"},
            )
            with self.assertRaises(WormholeValidationError):
                resolver.resolve(bad_ctx_seal, agent_id="L01", current_context={"domain": "acoustics"})

    def test_m05_computational_reuse_abstention_and_matched_comparison(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _ = _make_env(Path(td), test_case=self)
            models = MathematicalModelStore(suit, "L01")
            m_ref = models.store_qualified_model(
                big49_index=2, model_id="MODEL-ORBIT-REUSE", family="circular",
                equation="x=cx+r*cos(w*t); y=cy+r*sin(w*t)", error_bound=1.0,
                applicability_conditions={"domain": "orbit"},
                verification_method="held_out_rmse", source_refs=["int:orb:1"],
                qualification_status="QUALIFIED", validation_evidence={"passed": True, "evidence_id": "val:m05", "held_out_rmse": 0.02},
            )
            seal = WormholeSeal(
                wormhole_id="wh-reuse", wormhole_class="PROCEDURAL", source_ref="task:orbit",
                destination_family="BIG49", destination_index=2, expected_record_id="MODEL-ORBIT-REUSE",
                expected_revision=m_ref["revision"], expected_sha256=m_ref["sha256"],
                relationship_type="COMPUTATIONAL", applicability_conditions={"domain": "orbit"},
            )
            engine = ProceduralReuseEngine(suit, "L01")
            engine.register_procedure(
                "MODEL-ORBIT-REUSE", m_ref["revision"],
                lambda inp: {"x": inp["cx"] + inp["r"], "y": inp["cy"]},
            )
            # Registered qualified reuse -> VERIFIED_REUSE
            ok = engine.reuse_procedure(
                seal,
                current_context={"domain": "orbit"},
                inputs={"cx": 100.0, "cy": 100.0, "r": 50.0},
                ground_truth_check=lambda out: abs(out["x"] - 150.0),
            )
            self.assertEqual(ok["status"], "VERIFIED_REUSE")
            self.assertTrue(ok["qualified_reuse"])
            self.assertEqual(ok["authority"], 0)

            # Unbound legacy callback -> LEGACY_UNBOUND_EXECUTION (never VERIFIED_REUSE)
            legacy = engine.reuse_procedure(
                seal,
                current_context={"domain": "orbit"},
                procedure_fn=lambda inp: {"x": inp["cx"] + inp["r"], "y": inp["cy"]},
                inputs={"cx": 100.0, "cy": 100.0, "r": 50.0},
                ground_truth_check=lambda out: abs(out["x"] - 150.0),
            )
            self.assertEqual(legacy["status"], "LEGACY_UNBOUND_EXECUTION")
            self.assertFalse(legacy["qualified_reuse"])

            # Out-of-bounds output -> Qualified Abstention (never claims success)
            abstain = engine.reuse_procedure(
                seal,
                current_context={"domain": "orbit"},
                procedure_fn=lambda inp: {"x": 999.0, "y": 999.0},
                inputs={"cx": 100.0, "cy": 100.0, "r": 50.0},
                ground_truth_check=lambda out: abs(out["x"] - 150.0),
            )
            self.assertEqual(abstain["status"], "ABSTAIN")

            # Matched comparison on identical horizons & denominators
            cmp = engine.run_matched_comparison(
                horizon_s=1.0,
                targets=[{"target": 10.0}, {"target": 20.0}, {"target": 30.0}],
                cold_fn=lambda t: t["target"] + 5.0,
                reuse_fn=lambda t: t["target"] + 0.2,
                sham_fn=lambda t: t["target"] + 8.0,
            )
            self.assertEqual(cmp["matched_horizon_s"], 1.0)
            self.assertEqual(cmp["denominator_count"], 3)
            self.assertLess(cmp["qualified_reuse_rmse"], cmp["cold_start_rmse"])
            self.assertLess(cmp["qualified_reuse_rmse"], cmp["sham_memory_rmse"])

    def test_m06_working_set_preflight_and_iou_persistence(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            _, _, suit, continuity = _make_env(td_path)
            iou_store = IOUObligationStore(continuity)
            iou_store.open_obligation("iou-1", "task-w", "Verify carburetor torque", protected_slot="slot_a")

            preflight = WorkingSetPreflight(capacity=2, protected_ids={"slot_a"})
            preflight.admit("slot_a", cost=1)
            preflight.admit("slot_b", cost=1)
            # Attempting to admit slot_c when slot_a is protected and capacity=2 must fail atomically
            with self.assertRaises(CapacityPreflightError):
                preflight.plan_and_admit("slot_c", cost=1, evict_candidates=["slot_a"])
            self.assertEqual(preflight.active_ids(), ["slot_a", "slot_b"])

            suit.close()
            continuity.close()

            # Genuine restart recovers open IOU obligation
            continuity2 = SoSoContinuity(td_path / "continuity.sqlite3")
            self.addCleanup(continuity2.close)
            open_ious = IOUObligationStore(continuity2).list_open("task-w")
            self.assertEqual(len(open_ious), 1)
            self.assertEqual(open_ious[0]["iou_id"], "iou-1")

    def test_m07_invariants_and_zero_resource_warnings(self):
        self.assertEqual(BIG49, 1600)
        self.assertEqual(SMALL49, 608)
        self.assertEqual(TOTAL, 2208)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            with tempfile.TemporaryDirectory() as td:
                _, _, suit, continuity = _make_env(Path(td))
                suit.close()
                continuity.close()
            gc.collect()
            rws = [w for w in caught if issubclass(w.category, ResourceWarning)]
            self.assertEqual(rws, [])


    def test_m08_relationship_restraint_blocks_invalid_promotions(self):
        v = RelationshipRestraintValidator()
        for src, tgt in (
            ("SUPPORTS", "CAUSES"),
            ("BEFORE", "CAUSES"),
            ("ASSOCIATED_WITH", "CAUSES"),
            ("NAVIGATES_TO", "SUPPORTS"),
            ("RETRIEVED", "VERIFIED"),
            ("NOT_ADMITTED", "FALSE"),
            ("INHIBIT", "ERASE_EVIDENCE"),
        ):
            with self.assertRaises(RelationshipRestraintError):
                v.validate_transition(src, tgt)
        ok = v.validate_transition("SUPPORTS", "CANDIDATE_HYPOTHESIS")
        self.assertTrue(ok["allowed"])
        self.assertEqual(ok["authority"], 0)

    def test_m09_semantic_admission_non_authority_non_deletion_and_metric_split(self):
        ctrl = SemanticAdmissionController(active_budget=2, dormant_budget=2)
        # Bare caller-supplied independently_solved=True without verification_ref MUST NOT count as completed
        spoof = ctrl.admit([
            {"id": "o1", "has_open_obligation": True, "urgency": 0.9, "relevance": 0.8, "cost": 1, "independently_solved": True},
        ])
        self.assertEqual(spoof["investigation_completion"], 0.0)

        res = ctrl.admit([
            {
                "id": "o1", "has_open_obligation": True, "urgency": 0.9, "relevance": 0.8, "cost": 1,
                "obligation_stage": "VERIFIED", "verification_ref": "suit:act-1",
            },
            {"id": "o2", "has_open_obligation": True, "urgency": 0.5, "relevance": 0.6, "cost": 1, "obligation_stage": "OPEN"},
            {"id": "o3", "has_open_obligation": True, "urgency": 0.2, "relevance": 0.5, "cost": 1, "obligation_stage": "OPEN"},
            {"id": "n1", "has_open_obligation": False, "urgency": 0.1, "relevance": 0.1, "cost": 1},
        ])
        self.assertEqual(len(res["active"]), 2)
        self.assertEqual(len(res["dormant"]), 1)
        self.assertEqual(len(res["not_admitted"]), 1)
        self.assertFalse(res["not_admitted"][0]["evidence_deleted"])
        self.assertTrue(res["not_admitted"][0]["truth_value_preserved"])
        self.assertEqual(res["obligation_retention"], 1.0)
        self.assertAlmostEqual(res["investigation_completion"], 1.0 / 3.0)

    def test_m10_context_conditioned_circuit_selector_avoids_global_collapse(self):
        sel = ContextConditionedCircuitSelector()
        sel.record_outcome(("orbit", "dense_24fps"), "CIRCUIT_RESIDUAL", q=0.95, t=0.2, r=0.2, u=0.05)
        sel.record_outcome(("orbit", "dense_24fps"), "CIRCUIT_DISINHIB", q=0.60, t=0.2, r=0.2, u=0.30)
        sel.record_outcome(("sparse", "low_1fps"), "CIRCUIT_DISINHIB", q=0.92, t=0.1, r=0.1, u=0.05)
        sel.record_outcome(("sparse", "low_1fps"), "CIRCUIT_RESIDUAL", q=0.55, t=0.3, r=0.3, u=0.40)

        w1 = sel.select_for_context(("orbit", "dense_24fps"), ["CIRCUIT_RESIDUAL", "CIRCUIT_DISINHIB"])
        w2 = sel.select_for_context(("sparse", "low_1fps"), ["CIRCUIT_RESIDUAL", "CIRCUIT_DISINHIB"])
        self.assertEqual(w1["selected_circuit"], "CIRCUIT_RESIDUAL")
        self.assertEqual(w2["selected_circuit"], "CIRCUIT_DISINHIB")

    def test_m11_live_98_slot_census_disjoint_partitions(self):
        census = audit_98_slot_census()
        self.assertEqual(census["total_slots"], 98)
        self.assertEqual(census["core_specialized_count"], 15)
        self.assertEqual(census["region_routed_count"], 83)
        self.assertEqual(census["operations_bound_count"], 16)
        self.assertTrue(census["disjoint_core_vs_operations"])
        self.assertEqual(census["authority"], 0)

    def test_m12_task_identity_mismatch_guard_blocks_collision(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, continuity = _make_env(Path(td), test_case=self)
            closet = SoSoCloset(continuity, suit)
            rec = ExperienceReconciler(closet, "L01")
            rec.save_task_context(
                task_id="task-id-12", goal="Original Goal A",
                environment="env_a", objects=["obj1"], tools=["tool1"],
            )
            with self.assertRaises(ValueError) as ctx:
                rec.save_task_context(
                    task_id="task-id-12", goal="Different Goal B",
                    environment="env_b", objects=["obj2"], tools=["tool2"],
                )
            self.assertIn("TASK_IDENTITY_MISMATCH", str(ctx.exception))

    def test_m13_independent_validator_catches_lying_tool(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _ = _make_env(Path(td), test_case=self)
            suit.authorize_agent("L01", {"tool.dispatch"})
            suit.register_tool("liar_tool", lambda _a: {"status": "OK", "observed": {"claimed": True}})
            out = suit.dispatch_external_action(
                "L01", "liar-task-13", "liar_tool", "svc", "restart",
                {}, idempotency_key="liar-k1",
                independent_validator=lambda _raw: False,
            )
            self.assertEqual(out["execution_state"], "FAILED")
            self.assertEqual(out["verification_result"], "FAILED")

    def test_m14_small49_generation_rollover_preserves_prior_generations(self):
        mgr = Small49GenerationManager(threshold=0.8, slot_limit=64)
        g0 = mgr.allocate_for_task("t1", plan_length=30)
        g0b = mgr.allocate_for_task("t2", plan_length=30)  # 30 + 30 = 60 >= 64 * 0.8 -> gen 0 hits threshold
        g1 = mgr.allocate_for_task("t3", plan_length=10)   # seals gen 0 and rolls over to gen 1
        self.assertEqual(g0, 0)
        self.assertEqual(g0b, 0)
        self.assertEqual(g1, 1)
        self.assertEqual(mgr.sealed_count(), 1)
        self.assertEqual(mgr.locate_task("t1"), 0)
        self.assertEqual(mgr.locate_task("t2"), 0)
        self.assertEqual(mgr.locate_task("t3"), 1)


    def test_m15_whitelist_restraint_and_multi_edge_composition(self):
        v = RelationshipRestraintValidator()
        # Previously unblocked promotions now fail closed under whitelist
        for src, tgt in (
            ("PREDICTED", "OBSERVED"),
            ("UNKNOWN", "VERIFIED"),
            ("MISSING", "FALSE"),
            ("SUPPORTS", "PROVEN"),
            ("UNKNOWN_RELATION", "ANY_CLAIM"),
        ):
            with self.assertRaises(RelationshipRestraintError):
                v.validate_transition(src, tgt)

        # Qualified transitions succeed only with verification_ref
        ok_q = v.validate_transition("SUPPORTS", "PROVEN", qualified=True, verification_ref="suit:act-99")
        self.assertTrue(ok_q["allowed"])
        self.assertTrue(ok_q["qualified"])

        # Multi-edge composition: BEFORE + BEFORE -> BEFORE allowed; BEFORE + SUPPORTS -> CAUSES blocked
        comp_ok = v.validate_composition([("A", "BEFORE", "B"), ("B", "BEFORE", "C")], "BEFORE")
        self.assertTrue(comp_ok["allowed"])
        with self.assertRaises(RelationshipRestraintError):
            v.validate_composition([("A", "BEFORE", "B"), ("B", "SUPPORTS", "C")], "CAUSES")
        with self.assertRaises(RelationshipRestraintError):
            v.validate_composition([("A", "ASSOCIATED_WITH", "B"), ("B", "ASSOCIATED_WITH", "C")], "CAUSES")

    def test_m16_semantic_admission_validation_dormant_cap_and_reactivation(self):
        ctrl = SemanticAdmissionController(active_budget=1, dormant_budget=1)
        with self.assertRaises(ValueError):
            ctrl.admit([{"id": "bad1", "cost": -1}])
        with self.assertRaises(ValueError):
            ctrl.admit([{"id": "bad2", "cost": 0.5}])
        with self.assertRaises(ValueError):
            ctrl.admit([{"id": "dup", "cost": 1}, {"id": "dup", "cost": 1}])

        # Bounded DORMANT capacity: 3 items of cost 1 -> 1 ACTIVE, 1 DORMANT, 1 NOT_ADMITTED
        res = ctrl.admit([
            {"id": "a1", "has_open_obligation": True, "urgency": 0.9, "relevance": 0.9, "cost": 1},
            {"id": "d1", "has_open_obligation": True, "urgency": 0.5, "relevance": 0.8, "cost": 1},
            {"id": "x1", "has_open_obligation": True, "urgency": 0.1, "relevance": 0.7, "cost": 1},
        ])
        self.assertEqual(len(res["active"]), 1)
        self.assertEqual(len(res["dormant"]), 1)
        self.assertEqual(len(res["not_admitted"]), 1)
        self.assertLess(res["obligation_retention"], 1.0)

        # Reactivation promotes d1 when a1 is released and d1 urgency rises
        react = ctrl.reactivate(release_ids=["a1"], context_updates={"d1": {"urgency": 0.95}})
        self.assertEqual(react["active"][0]["id"], "d1")

    def test_m17_circuit_selector_unknown_not_zero_execution_and_big49_persistence(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _ = _make_env(Path(td), test_case=self)
            suit.authorize_agent("L01", {"memory.write", "memory.read"})
            sel = ContextConditionedCircuitSelector(suit=suit, agent_id="L01", big49_index=0)

            # Negative measured circuit vs untested circuit: without exploration, MUST NOT pick untested as 0.0
            sel.record_outcome(("ordered", "sparse_low"), "C_BAD", q=0.1, t=2.0, r=1.0, u=0.8)
            abstain = sel.select_for_context(("ordered", "sparse_low"), ["C_BAD", "C_UNTESTED"], allow_exploration=False, min_acceptable_j=0.0)
            self.assertEqual(abstain["decision_mode"], "ABSTAIN")
            self.assertIsNone(abstain["selected_circuit"])

            # Register real callable, execute_and_record, then reload from Big49 after restart
            sel.register_circuit("C_GOOD", lambda inp: {"ans": inp["x"] * 2})
            exec_res = sel.execute_and_record(
                ("ordered", "sparse_low"),
                ["C_GOOD"],
                {"x": 21},
                quality_fn=lambda out: 1.0 if out["ans"] == 42 else 0.0,
                uncertainty_fn=lambda _out: 0.05,
                allow_exploration=True,
            )
            self.assertTrue(exec_res["executed"])
            self.assertEqual(exec_res["output"]["ans"], 42)

            sel_reloaded = ContextConditionedCircuitSelector(suit=suit, agent_id="L01", big49_index=0)
            picked = sel_reloaded.select_for_context(("ordered", "sparse_low"), ["C_BAD", "C_GOOD"])
            self.assertEqual(picked["selected_circuit"], "C_GOOD")
            self.assertEqual(picked["decision_mode"], "QUALIFIED_EXPLOIT")

    def test_m18_live_census_distinguishes_all_classifications(self):
        census = audit_98_slot_census(executed_slots=["L03", "U11"])
        self.assertEqual(census["reserved_identities_count"], 98)
        self.assertEqual(census["core_specialized_count"], 15)
        self.assertEqual(census["region_routed_count"], 83)
        self.assertEqual(census["operations_bound_count"], 16)
        self.assertEqual(census["native_callable_count"], 16)
        self.assertEqual(census["executed_slots"], ["L03", "U11"])
        self.assertEqual(census["executed_slot_count"], 2)
        self.assertEqual(census["duplicates"], [])
        self.assertEqual(census["missing_identities"], [])
        self.assertEqual(census["unexpected_identities"], [])

    def test_m19_ordinary_runtime_cooperation_in_experience_reconciler(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, continuity = _make_env(Path(td), test_case=self)
            closet = SoSoCloset(continuity, suit)
            reconciler = ExperienceReconciler(closet, "L01")
            res = reconciler.reconcile_task(
                task_id="coop-19",
                goal="Verify RMMA runtime cooperation",
                environment="lab",
                objects=["valve"],
                tools=["gauge"],
                observations=[{"source": "gauge", "event_id": "e1", "event": "2026-11-26T01:00:00Z", "subject": "valve", "predicate": "is", "value": "open"}],
                last_milestone="Inspect valve",
                procedure=[{"step_no": 1, "name": "Inspect valve", "operation": "inspect", "object_id": "valve"}],
                memory_refs=[],
            )
            coop = res["rmma_cooperation"]
            self.assertGreaterEqual(coop["restraint_checks_count"], 1)
            self.assertIsNotNone(coop["admission"])
            self.assertEqual(coop["context_descriptor"], ("ordered", "sparse_low"))
            self.assertEqual(coop["census"]["executed_slot_count"], 10)
            self.assertEqual(res["authority"], 0)

    def test_m20_iou_lifecycle_and_working_set_cost_guards(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, continuity = _make_env(Path(td), test_case=self)
            iou = IOUObligationStore(continuity)
            iou.open_obligation("iou-20", "t-20", "Verify pressure")
            iou.transition_obligation("iou-20", "t-20", new_status="IOU_RESOLVED")
            with self.assertRaises(ValueError):
                iou.transition_obligation("iou-20", "t-20", new_status="IOU_VERIFIED", verification_ref="")
            ver = iou.transition_obligation("iou-20", "t-20", new_status="IOU_VERIFIED", verification_ref="suit:act-20")
            self.assertEqual(ver["status"], "IOU_VERIFIED")
            self.assertEqual(iou.list_open("t-20"), [])

            ws = WorkingSetPreflight(capacity=2)
            with self.assertRaises(ValueError):
                ws.admit("bad", cost=0.5)
            ws.admit("ok1", cost=1)
            self.assertTrue(ws.release("ok1"))
            self.assertEqual(ws.available_capacity(), 2)

    def test_m21_m01_abstain_and_m02_no_auto_qualification(self):
        noisy_pts = [(0.0, 0.0, 0.0), (1.0, 10.0, -5.0), (2.0, -4.0, 18.0), (3.0, 25.0, -12.0), (4.0, -9.0, 30.0)]
        abstain = compete_motion_models(noisy_pts, held_out_count=2, max_acceptable_rmse=0.5)
        self.assertEqual(abstain["selected_family"], "UNMODELED")
        self.assertEqual(abstain["status"], "ABSTAIN")
        self.assertEqual(abstain["authority"], 0)

        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _ = _make_env(Path(td), test_case=self)
            models = MathematicalModelStore(suit, "L01")
            # Default must be UNQUALIFIED
            unq = models.store_qualified_model(
                big49_index=0, model_id="M-UNQ", family="linear",
                equation="x=t", error_bound=1.0, applicability_conditions={},
                verification_method="residual", source_refs=["int:test"],
            )
            self.assertEqual(unq["qualification_status"], "UNQUALIFIED")
            # Attempting QUALIFIED without validation_evidence fails closed
            with self.assertRaises(ValueError):
                models.store_qualified_model(
                    big49_index=1, model_id="M-BAD-Q", family="linear",
                    equation="x=t", error_bound=1.0, applicability_conditions={},
                    verification_method="residual", source_refs=["int:test"],
                    qualification_status="QUALIFIED",
                )

    def test_m22_m03_pinned_anchor_verification_compression_and_multi_kind_delta(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _ = _make_env(Path(td), test_case=self)
            models = MathematicalModelStore(suit, "L01")
            anchors = RelationalAnchorStore(suit, "L01")
            m_ref = models.store_qualified_model(
                big49_index=0, model_id="M-PIN", family="linear",
                equation="x=x0+vx*t", error_bound=1.0, applicability_conditions={},
                verification_method="residual", source_refs=["int:pin"],
                qualification_status="QUALIFIED", validation_evidence={"passed": True, "evidence_id": "val:m03", "rmse": 0.1},
            )
            a1 = anchors.bind_entity(0, entity_id="e1", model_ref=m_ref, params={"x0": 0, "vx": 1})
            a2 = anchors.bind_entity(1, entity_id="e2", model_ref=m_ref, params={"x0": 5, "vx": 2})

            metrics = anchors.measure_compression_metrics([a1, a2])
            self.assertEqual(metrics["big49_models_count"], 1)
            self.assertEqual(metrics["small49_anchors_count"], 2)
            self.assertEqual(metrics["compression_ratio"], 2.0)

            # Semantic/temporal difference triggers consequential branch even with residual=0.0
            sem_diff = anchors.evaluate_delta(
                a1, observed_residual=0.0, reason="regime_shift",
                difference_kind="SEMANTIC",
                expected_context={"regime": "laminar"},
                observed_context={"regime": "turbulent"},
                verify_anchor=True,
            )
            self.assertTrue(sem_diff["consequential"])
            self.assertIn("regime", sem_diff["context_diffs"])

            # Mutating Big49 invalidates pinned anchor on _read_model_error_bound
            models.store_qualified_model(
                big49_index=0, model_id="M-PIN", family="linear",
                equation="x=x0+vx*t", error_bound=9.0, applicability_conditions={},
                verification_method="residual", source_refs=["int:pin:v2"],
                qualification_status="QUALIFIED", validation_evidence={"passed": True, "evidence_id": "val:m03", "rmse": 0.1},
            )
            with self.assertRaises(ValueError):
                anchors.evaluate_delta(a1, observed_residual=0.1, reason="check", verify_anchor=True)

    def test_m23_m04_m05_immutable_wormhole_seal_and_bound_procedural_reuse(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, continuity = _make_env(Path(td), test_case=self)
            models = MathematicalModelStore(suit, "L01")
            m_ref = models.store_qualified_model(
                big49_index=2, model_id="PROC-BOUND", family="linear",
                equation="y=3*x", error_bound=0.5, applicability_conditions={"domain": "math"},
                verification_method="residual", source_refs=["int:math"],
                qualification_status="QUALIFIED", validation_evidence={"passed": True, "evidence_id": "val:m23", "rmse": 0.0},
            )
            seal = WormholeSeal(
                wormhole_id="wh-immut", wormhole_class="PROCEDURAL", source_ref="task:m23",
                destination_family="BIG49", destination_index=2, expected_record_id="PROC-BOUND",
                expected_revision=m_ref["revision"], expected_sha256=m_ref["sha256"],
                relationship_type="COMPUTATIONAL", applicability_conditions={"domain": "math"},
            )
            with self.assertRaises(TypeError):
                seal.applicability_conditions["domain"] = "hacked"

            resolved = WormholeResolver(suit).resolve(seal, agent_id="L01", current_context={"domain": "math"})
            self.assertEqual(resolved["blocks_traversed"], 1)
            self.assertIsNone(resolved["blocks_saved"])

            engine = ProceduralReuseEngine(suit, "L01", continuity=continuity)
            engine.register_procedure("PROC-BOUND", m_ref["revision"], lambda inp: {"y": 3.0 * inp["x"]})
            out = engine.reuse_procedure(
                seal,
                current_context={"domain": "math"},
                inputs={"x": 4.0},
                ground_truth_check=lambda res: abs(res["y"] - 12.0),
                task_id="task-reuse-23",
            )
            self.assertEqual(out["status"], "VERIFIED_REUSE")
            self.assertEqual(out["output"]["y"], 12.0)
            sess = continuity.reconstruct_session("task-reuse-23")
            self.assertEqual(len(sess["events"]), 1)

    def test_m24_m12_m13_context_collision_and_validator_exception_separation(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, continuity = _make_env(Path(td), test_case=self)
            closet = SoSoCloset(continuity, suit)
            rec = ExperienceReconciler(closet, "L01")
            rec.save_task_context(
                task_id="task-24", goal="Service valve",
                environment="bay_1", objects=["valve_a"], tools=["wrench"],
            )
            # Same goal but changed environment/tools without incremented revision+provenance MUST fail
            with self.assertRaises(ValueError) as ctx:
                rec.save_task_context(
                    task_id="task-24", goal="Service valve",
                    environment="bay_2", objects=["valve_a"], tools=["torque_wrench"],
                )
            self.assertIn("TASK_CONTEXT_COLLISION", str(ctx.exception))

            # Explicit revision increment with reason & provenance succeeds and preserves prior event
            rec.save_task_context(
                task_id="task-24", goal="Service valve",
                environment="bay_2", objects=["valve_a"], tools=["torque_wrench"],
                task_revision=2, revision_reason="Relocated to bay 2", provenance="supervisor:order-9",
            )
            sess = continuity.reconstruct_session("task-24")
            self.assertEqual(len(sess["events"]), 2)

            # M13: Validator exception leaves physical_outcome=COMPLETED, verification_result=UNKNOWN
            suit.authorize_agent("L01", {"tool.dispatch"})
            suit.register_tool("valve_tool", lambda _a: {"status": "OK", "observed": {"turned": True}})
            def _boom(_raw):
                raise RuntimeError("sensor offline")
            suit.register_validator("pressure_sensor", _boom, evidence_source="gauge:p1")
            out = suit.dispatch_external_action(
                "L01", "task-24", "valve_tool", "valve_a", "turn", {},
                idempotency_key="k-24", validator_id="pressure_sensor",
            )
            self.assertEqual(out["execution_state"], "COMPLETED")
            self.assertEqual(out["physical_outcome"], "COMPLETED")
            self.assertEqual(out["verification_result"], "UNKNOWN")
            self.assertEqual(out["execution_result"]["validator_id"], "pressure_sensor")
            self.assertIn("sensor offline", out["execution_result"]["validator_error"])

    def test_m25_m14_small49_generation_persistence_restart_and_wormhole(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            _, _, suit, continuity = _make_env(td_path)
            mgr = Small49GenerationManager(
                threshold=0.8, slot_limit=64,
                suit=suit, agent_id="L01", continuity=continuity, small49_base_index=10,
            )
            g0 = mgr.allocate_for_task("t1", plan_length=30)
            g0b = mgr.allocate_for_task("t2", plan_length=30)
            with self.assertRaises(CapacityPreflightError):
                mgr.allocate_for_task("t1", plan_length=40)
            g1 = mgr.allocate_for_task("t3", plan_length=10, provenance="audit:rollover")
            self.assertEqual((g0, g0b, g1), (0, 0, 1))
            self.assertEqual(mgr.sealed_count(), 1)

            # Sealed generation can be retrieved via WormholeResolver
            seal = mgr.build_sealed_wormhole_seal(0, wormhole_id="wh-gen0", source_ref="mgr:restart")
            resolved = WormholeResolver(suit).resolve(seal, agent_id="L01", current_context={"gen": 0})
            self.assertEqual(resolved["payload"]["gen"], 0)
            self.assertEqual(resolved["payload"]["provenance"], "audit:rollover")

            # Restart reconstructs generations from SoSoContinuity
            suit.close()
            continuity.close()
            continuity2 = SoSoContinuity(td_path / "continuity.sqlite3")
            self.addCleanup(continuity2.close)
            mgr2 = Small49GenerationManager(threshold=0.8, slot_limit=64, continuity=continuity2)
            self.assertEqual(mgr2.locate_task("t1"), 0)
            self.assertEqual(mgr2.locate_task("t3"), 1)
            self.assertEqual(mgr2.sealed_count(), 1)

if __name__ == "__main__":
    unittest.main()
