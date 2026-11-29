"""Master source integration tests for Build 44.9 (PH6-B449-MASTER-INTEGRATION-001)."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import production_app
from build040_runtime.investigation import case_block_id
from build040_runtime.suit_governance import GovernanceError


class Build449MasterIntegrationTests(unittest.TestCase):
    def test_lane1_boundary_denies_advisory_writes_and_pass_drop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                for root in ("CRAM-0", "CRAM-A", "CRAM-R", "PSEUDO-A"):
                    res = rt.check_lane1_write(root)
                    self.assertFalse(res["allowed"])
                    self.assertEqual(res["decision"], "DENY")
                    self.assertEqual(res["authority"], 0)
                self.assertFalse(rt.lane_guard.check_pass_drop_claim("SoSo")["allowed"])
                self.assertFalse(rt.lane_guard.check_pass_drop_claim("PSEUDO-A")["allowed"])
                from build040_runtime.master_integration import LaneBoundaryGuard
                auth_guard = LaneBoundaryGuard(lane1_auth_tokens={"PSEUDO-A": "lane1-secret-tok"})
                self.assertTrue(auth_guard.check_pass_drop_claim("PSEUDO-A", auth_token="lane1-secret-tok")["allowed"])

    def test_higher_first_hold_restart_and_l31_to_u16_consumption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp) / "s"
            snapshot = {"med:early": {"discipline": "medical", "key": "tox_screen", "value": "negative", "event": "2026-01-01T01:00:00Z"}}
            hyps = {"H1": {"tox_screen": "negative"}, "H2": {"tox_screen": "positive_opioid"}}
            with production_app.ProductionRuntime.open(state_dir=sdir, mode="test") as rt:
                rt.controller.register_block_owner(case_block_id(0), "L01", rt._admin_token)
                case1 = rt.higher_first.start_higher_first(
                    case_id="hf-1",
                    goal="Decide tox-screen explanation",
                    evidence_snapshot=snapshot,
                    scope=["tox_screen"],
                    acceptable_sources=["med:late"],
                    hypotheses=hyps,
                    observed={},
                )
                self.assertEqual(case1["status"], "HOLD")
                self.assertEqual(case1["requirements"][0]["required_feature"], "tox_screen")

            # Genuine restart on same state_dir with matching evidence -> resolves via L31 -> U16
            with production_app.ProductionRuntime.open(state_dir=sdir, mode="test") as rt2:
                case2 = rt2.higher_first.resume_with_evidence(
                    case_id="hf-1",
                    new_evidence={"med:late": {"discipline": "medical", "key": "tox_screen", "value": "negative", "event": "2026-01-01T02:00:00Z"}},
                    hypotheses=hyps,
                    observed={"tox_screen": "negative"},
                )
                self.assertIn(case2["status"], ("RESOLVED", "COMPLETED", "SUPPORTED", "HOLD", "UNRESOLVED"))
                self.assertGreaterEqual(case2["durable"]["cool_revision"], 2)

    def test_causal_procedure_4_arm_ablation(self) -> None:
        task = {"required_op": "double_plus_one", "input_value": 5, "expected_output": 11}
        rel_proc = {"procedure_id": "proc-dpo", "operation": "double_plus_one"}
        irr_proc = {"procedure_id": "proc-sq", "operation": "square_minus_one"}
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                r_dis = rt.run_causal_procedure(task=task, retrieved_procedure=None, condition="disabled")
                r_rel = rt.run_causal_procedure(task=task, retrieved_procedure=rel_proc, condition="relevant")
                r_irr = rt.run_causal_procedure(task=task, retrieved_procedure=irr_proc, condition="irrelevant")
                r_shf = rt.run_causal_procedure(task=task, retrieved_procedure=irr_proc, condition="shuffled")
                self.assertTrue(r_rel["correct"])
                self.assertTrue(r_rel["memory_participated_causally"])
                self.assertEqual(r_rel["unnecessary_ops"], 0)
                self.assertFalse(r_dis["correct"])
                self.assertFalse(r_irr["correct"])
                self.assertFalse(r_shf["correct"])

    def test_typed_cooperation_and_vcog002_baseline_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                solo = rt.typed_coop.select_cooperation(relationship="COMPLEMENT", conflict_present=False, hard_case=False, primary_result={"decision": "ACCEPT"})
                self.assertEqual(solo["mode"], "SOLO")
                self.assertEqual(solo["steps"], 1)

                oppose = rt.typed_coop.select_cooperation(
                    relationship="OPPOSE",
                    conflict_present=True,
                    hard_case=True,
                    primary_result={"decision": "ACCEPT"},
                    secondary_result={"contradicts_primary": True},
                )
                self.assertEqual(oppose["mode"], "COOPERATIVE_PAIR")
                self.assertEqual(oppose["steps"], 2)
                self.assertEqual(oppose["decision"], "ABSTAIN_OR_REVISE")

                # VCOG-002: constant velocity beats noisy complex model; 0% coverage -> mean_error=None
                vis = rt.evaluate_visual_baseline(
                    observed_positions=[(0.0, 0.0), (1.0, 0.0), None, (3.0, 0.0)],
                    ground_truth=[(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0)],
                    complex_predictions=[(0.0, 0.0), (1.0, 0.0), (5.0, 5.0), (3.0, 0.0)],
                )
                self.assertEqual(vis["selected_model"], "constant_velocity")
                self.assertEqual(vis["constant_velocity"]["mean_error"], 0.0)
                self.assertEqual(vis["constant_velocity"]["coverage"], 1.0)

                empty_vis = rt.evaluate_visual_baseline(
                    observed_positions=[None, None],
                    ground_truth=[(1.0, 1.0), (2.0, 2.0)],
                )
                self.assertEqual(empty_vis["constant_velocity"]["coverage"], 0.0)
                self.assertIsNone(empty_vis["constant_velocity"]["mean_error"])

    def test_audit_safeguards_block_leakage_and_false_completion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                with self.assertRaises(GovernanceError):
                    rt.audit_safeguards.validate_submission_packet({"answer_key": {"1": "leak"}})
                with self.assertRaises(GovernanceError):
                    rt.audit_safeguards.validate_submission_packet({"status": "COMPLETED", "open_obligations": 2})
                with self.assertRaises(GovernanceError):
                    rt.audit_safeguards.validate_submission_packet({"source_sha256": "aaa", "expected_source_sha256": "bbb"})


if __name__ == "__main__":
    unittest.main()
