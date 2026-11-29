"""Failing regression tests for PH6-B449-MASTER-INTEGRATION-002."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from build040_runtime import production_app
from build040_runtime.investigation import case_block_id
from build040_runtime.linguistic_runtime import ProviderUnavailableError
from build040_runtime.suit_governance import GovernanceError


class Build449MasterIntegration002Tests(unittest.TestCase):
    def test_m02_1_causal_selection_order_strict_tiers_and_durable_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp) / "s"
            with production_app.ProductionRuntime.open(state_dir=sdir, mode="test") as rt:
                res = rt.execute_task(
                    task_id="causal-sel-1",
                    payload={
                        "version": "42.0-task/1",
                        "operation": "select_discriminator",
                        "candidates": {"H1": {"z": 1}, "H2": {"z": 2}},
                        "observed": {},
                        "evidence_confidence": 0.4,
                        "observations": [
                            {"id": "a", "subject": "node", "predicate": "state", "value": "up", "event_time": "2026-01-01T00:00:00Z", "source_ref": "s1"},
                            {"id": "b", "subject": "node", "predicate": "state", "value": "down", "event_time": "2026-01-01T01:00:00Z", "source_ref": "s2"},
                        ],
                    },
                )
                # Selection must happen BEFORE integrated cognitive execution and use strict tiers {7, 14, 28, 49}
                self.assertEqual(res["execution_order"][:2], ["selection_bridge", "cognitive_cycle"])
                self.assertIn(res["selection_bridge"]["tier"], (7, 14, 28, 49))
                self.assertTrue(res["selection_bridge"]["persisted_to_memory"])

            # Restart and verify pathway history survives in durable memory
            with production_app.ProductionRuntime.open(state_dir=sdir, mode="test") as rt2:
                hist = rt2.selection_bridge.load_durable_pathways(rt2)
                self.assertTrue(any(h.get("task_id") == "causal-sel-1" for h in hist))

    def test_m02_2_typed_cooperation_rejects_empty_secondary_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                res = rt.typed_coop.select_cooperation(
                    relationship="COMPLEMENT",
                    conflict_present=True,
                    hard_case=True,
                    primary_result={"decision": "ACCEPT", "producer": "L18", "digest": "a" * 16},
                    secondary_result={},
                )
                self.assertFalse(res["consumed_secondary"])
                self.assertEqual(res["steps"], 1)

    def test_m02_3_procedural_transfer_rejects_empty_and_nonexistent_and_executes_stored_steps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                rt.procedural_transfer.register_procedure("empty_proc", [])
                r_empty = rt.run_procedural_transfer(
                    procedure_name="empty_proc",
                    target_domain="software-debugging",
                    candidate_hypotheses={"H1": {"x": 1}, "H2": {"x": 2}},
                    discriminating_feature="x",
                    expected_value=1,
                )
                self.assertEqual(r_empty["disposition"], "REJECTED")
                self.assertFalse(r_empty["validated"])

                r_missing = rt.run_procedural_transfer(
                    procedure_name="nonexistent_proc",
                    target_domain="software-debugging",
                    candidate_hypotheses={"H1": {"x": 1}, "H2": {"x": 2}},
                    discriminating_feature="x",
                    expected_value=1,
                )
                self.assertEqual(r_missing["disposition"], "REJECTED")
                self.assertFalse(r_missing["validated"])

                # Store qualified procedure in actual Big49 memory and execute causally without passing required_op/expected_output
                w = rt.write_memory("BIG49", 40, {
                    "procedure_id": "proc-dpo-big49",
                    "operation": "double_plus_one",
                    "domain": "numeric_transform",
                    "qualified": True,
                    "specificity": 5,
                })
                self.assertEqual(w["decision"], "ALLOW")
                r_mem = rt.causal_executor.execute_from_memory(
                    runtime=rt,
                    family="BIG49",
                    address=40,
                    input_value=5,
                    condition="relevant",
                )
                self.assertEqual(r_mem["output"], 11)
                self.assertTrue(r_mem["memory_retrieved"])
                self.assertTrue(r_mem["memory_consumed"])

    def test_m02_4_higher_first_strict_hold_restart_reject_unrelated_and_complete_l31_u16(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp) / "s"
            snapshot = {"med:early": {"discipline": "medical", "key": "tox_screen", "value": "negative", "event": "2026-01-01T01:00:00Z"}}
            hyps = {"H1": {"tox_screen": "negative"}, "H2": {"tox_screen": "positive_opioid"}}
            with production_app.ProductionRuntime.open(state_dir=sdir, mode="test") as rt:
                rt.controller.register_block_owner(case_block_id(0), "L01", rt._admin_token)
                case1 = rt.higher_first.start_higher_first(
                    case_id="hf-strict-1",
                    goal="Decide tox-screen explanation",
                    evidence_snapshot=snapshot,
                    scope=["tox_screen"],
                    acceptable_sources=["med:late"],
                    hypotheses=hyps,
                    observed={},
                )
                self.assertEqual(case1["status"], "HOLD")
                unrel = rt.higher_first.receive_observation("hf-strict-1", {
                    "observation_id": "obs-unrel-1",
                    "feature": "signed_consent",
                    "source_id": "leg:a",
                    "value": "present",
                    "case_revision": 0,
                    "conclusive": True,
                })
                self.assertEqual(unrel["outcome"], "WRONG_FEATURE")

            with production_app.ProductionRuntime.open(state_dir=sdir, mode="test") as rt2:
                restored = rt2.higher_first.resume_after_restart("hf-strict-1", 0)
                self.assertEqual(restored["status"], "HOLD")
                out = rt2.higher_first.receive_observation("hf-strict-1", {
                    "observation_id": "obs-match-1",
                    "feature": "tox_screen",
                    "source_id": "med:late",
                    "value": "positive_opioid",
                    "case_revision": 0,
                    "conclusive": True,
                    "event": "2026-01-01T02:00:00Z",
                })
                self.assertEqual(out["outcome"], "RELEASED")
                self.assertEqual(out["join"]["status"], "CONSUMED")
                self.assertEqual(out["case"]["status"], "COMPLETED")
                self.assertTrue(out["case"]["reconciliation"]["decision_changed"])

    def test_m02_5_lane_boundary_guard_blocks_full_paths_and_unauthenticated_pseudo_a(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                for bad_path in ("/var/ph6/CRAM-A", "/opt/lane1/CRAM-0/data", "../CRAM-R/x", "PSEUDO-A"):
                    res = rt.check_lane1_write(bad_path)
                    self.assertFalse(res["allowed"], f"Expected DENY for {bad_path}")
                    self.assertEqual(res["decision"], "DENY")
                # Bare string "PSEUDO-A" without authenticated token must be denied
                claim = rt.lane_guard.check_pass_drop_claim("PSEUDO-A")
                self.assertFalse(claim["allowed"])
                self.assertEqual(claim["decision"], "DENY")

    def test_m02_6_trace002_detects_payload_tampering_beyond_id_sets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            filt = p / "f.json"
            omit = p / "o.json"
            full = p / "full.json"
            filt.write_text(json.dumps([{"sequence": 2, "data": {"v": "TAMPERED"}}]), encoding="utf-8")
            omit.write_text(json.dumps([{"sequence": 1, "data": {"v": "ok1"}}]), encoding="utf-8")
            full.write_text(json.dumps([
                {"sequence": 1, "data": {"v": "ok1"}},
                {"sequence": 2, "data": {"v": "ORIGINAL"}},
            ]), encoding="utf-8")
            with production_app.ProductionRuntime.open(state_dir=p / "s", mode="test") as rt:
                rep = rt.reconcile_trace002(filtered_path=filt, omitted_path=omit, full_path=full)
                self.assertFalse(rep["content_digests_match"])
                self.assertGreater(rep["payload_mismatch_count"], 0)

    def test_m02_7_visual_baseline_separates_runtime_prediction_from_offline_eval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                pred = rt.visual_baseline.predict_runtime(
                    timestamps=[0.0, 2.0, 5.0],
                    observed_positions=[(0.0, 0.0), (2.0, 0.0), None],
                )
                self.assertEqual(pred["model"], "constant_velocity")
                self.assertAlmostEqual(pred["predictions"][2][0], 5.0, places=4)
                # Offline evaluator computes prediction-only error on occluded steps only
                ev = rt.visual_baseline.evaluate_offline(
                    timestamps=[0.0, 2.0, 5.0],
                    observed_positions=[(0.0, 0.0), (2.0, 0.0), None],
                    ground_truth=[(0.0, 0.0), (2.0, 0.0), (5.0, 0.0)],
                )
                self.assertEqual(ev["prediction_only"]["scored"], 1)
                self.assertEqual(ev["prediction_only"]["mean_error"], 0.0)

    def test_m02_8_strict_recorded_replay_rejects_unmatched_default_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rf = Path(tmp) / "replay.json"
            rf.write_text(json.dumps({"recordings": {"default": {"text": "fallback-bad"}}}), encoding="utf-8")
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "s",
                mode="test",
                provider_mode="recorded_replay",
                replay_path=rf,
            ) as rt:
                prov = rt.provider_router.build_advisory_provider()
                with self.assertRaises(ProviderUnavailableError):
                    prov.generate_response({"prompt": "unmatched-request"})


if __name__ == "__main__":
    unittest.main()
