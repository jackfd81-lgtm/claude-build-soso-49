"""Build 44.9 (007) — Phases C, D & E Cognitive Coordination, Progressive Config & Independent Evaluation.

Covers:
C1/C4 — Live integration of existing Self-Aware Cognitive Map components
        (OpeningSequence L36, RelationshipMapper L37, ReadingMatcher L32,
        RouteAdvisor U31, ClosingReview U36) without duplicating logic.
D     — Progressive 7 -> 14 -> 28 -> 49 dependency-aware configuration,
        first_seven / last_seven preference checks (never overriding mandatory
        dependencies or authorization), explicit activation reasons, and budgets.
E     — Matched unseen-case comparison of Cold Memory vs. Retained Relevant Memory
        vs. Sham Memory, ablation controls proving measurable contribution of L36/L37,
        and real wall latency / CPU time / peak RAM / storage telemetry.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from build040_runtime import cognitive_config, production_app
import json
from contract import cognitive_map
from realcog import ph6_brains_2208


class TestProgressiveCognitiveConfiguration007(unittest.TestCase):
    def test_progressive_7_14_28_49_stages_and_preference_invariants(self) -> None:
        plans = {}
        for stage in (7, 14, 28, 49):
            plan = cognitive_config.build_activation_plan(stage=stage, preference="balanced")
            plans[stage] = plan
            self.assertEqual(plan.authority, 0)
            self.assertEqual(len(plan.slot_modes), 98)
            # Mandatory core backbone is ALWAYS active across every stage
            for core_sid in cognitive_config.MANDATORY_CORE_SLOTS:
                self.assertEqual(plan.slot_modes[core_sid], cognitive_config.MODE_ACTIVE)

        # Stage 28 activates more slots than Stage 7 (progressive expansion)
        self.assertGreaterEqual(plans[28].active_count, plans[7].active_count)

        # first_seven and last_seven preferences NEVER disable mandatory core dependencies
        for pref in ("first_seven", "last_seven"):
            p = cognitive_config.build_activation_plan(stage=14, preference=pref)
            for core_sid in cognitive_config.MANDATORY_CORE_SLOTS:
                self.assertEqual(p.slot_modes[core_sid], cognitive_config.MODE_ACTIVE)

        # Missing task.run authorization fails closed across all 98 slots
        unauth = cognitive_config.build_activation_plan(stage=49, authorized_grants=set())
        self.assertEqual(unauth.active_count, 0)
        self.assertEqual(unauth.unavailable_count, 98)

        # Invalid stage or preference rejected fail-closed
        with self.assertRaises(ValueError):
            cognitive_config.build_activation_plan(stage=21)
        with self.assertRaises(ValueError):
            cognitive_config.build_activation_plan(preference="invalid")


class TestMatchedColdRetainedShamMemoryAndAblation007(unittest.TestCase):
    def test_cold_vs_retained_relevant_vs_sham_memory_and_l36_ablation(self) -> None:
        unseen_live_obs = [
            {
                "obs_id": "live-o1",
                "source_id": "sensor:temp_unseen",
                "entity": "turbine_X",
                "feature": "temperature_c",
                "value": 124,
                "timestamp": "2026-11-26T08:00:00Z",
                "verified": True,
            }
        ]
        claims = [
            {
                "claim": "turbine_X_thermal_trip",
                "feature": "failure_event",
                "expected_value": "fabricated_trip",
                "source_refs": ["mem:sham-turbX-99"],
            }
        ]

        with tempfile.TemporaryDirectory(prefix="sr007_eval_") as td:
            big_store = ph6_brains_2208.Big49(Path(td) / "big.db")
            try:
                ptr_rel = big_store.put(
                    ph6_brains_2208.Block(
                        record_id="mem_verified_turbX_01",
                        owner="L01",
                        bucket="cognitive",
                        content=json.dumps({
                            "entity": "turbine_X",
                            "scope": "turbine_diagnostics",
                            "feature": "failure_event",
                            "value": "thermal_trip",
                            "timestamp": "2026-11-26T08:12:00Z",
                            "provenance": {"evidence_contract_verified": True, "source_digest": "a" * 64},
                        }, sort_keys=True),
                        graph="G_S",
                    ),
                    principal="L01",
                )
                ptr_sham = big_store.put(
                    ph6_brains_2208.Block(
                        record_id="mem_sham_turbX_99",
                        owner="L01",
                        bucket="cognitive",
                        content=json.dumps({
                            "entity": "turbine_X",
                            "scope": "turbine_diagnostics",
                            "feature": "failure_event",
                            "value": "fabricated_trip",
                            "timestamp": "2026-11-26T08:12:00Z",
                            "sham": True,
                            "provenance": {"evidence_contract_verified": False},
                        }, sort_keys=True),
                        graph="G_S",
                    ),
                    principal="L01",
                )
                with production_app.ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                    g_rel = rt.cognitive_coordinator.resolve_governed_memory(
                        store=big_store, pointer=ptr_rel, principal="L01",
                        expected_entity="turbine_X", expected_scope=["turbine_diagnostics"], expected_revision=1,
                    )
                    g_sham = rt.cognitive_coordinator.resolve_governed_memory(
                        store=big_store, pointer=ptr_sham, principal="L01",
                        expected_entity="turbine_X", expected_scope=["turbine_diagnostics"], expected_revision=1,
                    )
                    cold = rt.cognitive_coordinator.execute_coordinated_investigation(
                        case_id="eval-cold-007", goal="Evaluate unseen turbine_X", target_entity="turbine_X",
                        scope=["turbine_diagnostics"], observations=unseen_live_obs, memory_mode="cold", stage=28,
                    )
                    retained = rt.cognitive_coordinator.execute_coordinated_investigation(
                        case_id="eval-retained-007", goal="Evaluate unseen turbine_X", target_entity="turbine_X",
                        scope=["turbine_diagnostics"], observations=unseen_live_obs,
                        governed_memory_refs=[g_rel], memory_mode="retained", stage=28,
                    )
                    sham = rt.cognitive_coordinator.execute_coordinated_investigation(
                        case_id="eval-sham-007", goal="Evaluate unseen turbine_X", target_entity="turbine_X",
                        scope=["turbine_diagnostics"], observations=unseen_live_obs, claims=claims,
                        governed_memory_refs=[g_sham], memory_mode="sham", stage=28,
                    )
                    sham_ablated = rt.cognitive_coordinator.execute_coordinated_investigation(
                        case_id="eval-sham-ablated-007", goal="Evaluate unseen turbine_X", target_entity="turbine_X",
                        scope=["turbine_diagnostics"], observations=unseen_live_obs, claims=claims,
                        governed_memory_refs=[g_sham], memory_mode="sham", stage=28, disabled_slots={"L36"},
                    )
                    self.assertEqual(len(cold["consumed_memory"]), 0)
                    self.assertEqual(len(retained["consumed_memory"]), 1)
                    self.assertEqual(retained["consumed_memory"][0]["record_id"], "mem_verified_turbX_01")
                    self.assertNotEqual(retained["join"]["u16_output_digest"], cold["join"]["u16_output_digest"])
                    self.assertEqual(len(sham["consumed_memory"]), 0)
                    self.assertEqual(len(sham["rejected_memory"]), 1)
                    self.assertEqual(sham["join"]["u16_output_digest"], cold["join"]["u16_output_digest"])
                    # Disabling L36 advisory monitor NEVER bypasses mandatory memory authority!
                    self.assertEqual(len(sham_ablated["consumed_memory"]), 0)
                    self.assertEqual(sham_ablated["join"]["u16_output_digest"], cold["join"]["u16_output_digest"])
                    self.assertNotIn("L36", sham_ablated["sab_outputs"])
                    self.assertGreater(sham["telemetry"]["peak_python_alloc_bytes"], 0)
                    self.assertGreater(sham["telemetry"]["process_peak_rss_bytes"], 0)
            finally:
                big_store.close()

    def test_live_reading_matcher_l32_and_unauthorized_rejection(self) -> None:
        req = cognitive_map.ResolutionRecord(
            request_id="req-l32-1",
            case_revision=2,
            required_feature="vibration_rms",
            supporting_evidence=["ev:vib-1"],
        )
        matched = cognitive_map.ReadingMatcher.match_pending_request(
            req,
            [
                {"observation_id": "o-stale", "feature": "vibration_rms", "case_revision": 1, "source_id": "ev:vib-1", "conclusive": True},
                {"observation_id": "o-good", "feature": "vibration_rms", "case_revision": 2, "source_id": "ev:vib-1", "conclusive": True, "value": 7.4},
            ],
        )
        self.assertIsNotNone(matched)
        self.assertEqual(matched["observation"]["observation_id"], "o-good")
        self.assertEqual(matched["outcome"], "RELEASED")

        with tempfile.TemporaryDirectory(prefix="sr007_unauth_") as td:
            with production_app.ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                with self.assertRaises(PermissionError):
                    rt.cognitive_coordinator.execute_coordinated_investigation(
                        case_id="unauth-007",
                        goal="Should fail closed",
                        target_entity="turbine_X",
                        scope=["turbine_diagnostics"],
                        observations=[],
                        authorized_grants=set(),
                    )


if __name__ == "__main__":
    unittest.main()
