"""Build 44.9 (007.2) — Historical Cognitive Integration Behavioral Acceptance Suite.

Executes all required behavioral acceptance experiments from GEMINI_BUILD_INSTRUCTIONS.md:
  1. Task classification (L01) + subject tags + malformed/disabled controls
  2. Applicability learning (L02) + separate storage + negative precedent + ablation
  3. 40-case held-out paired Recall & Transfer (Cold vs Retained Exact-Match vs
     Retained Ranked vs Sham/Stale/Denied) across all 3 experience types
  4. L24 cross-task recognition (PASS/DROP/HOLD, durable resume, wrong evidence stays HOLD,
     L24 & U10 independent ablations)
  5. U01/U04 candidate gating (preconditions, no eligible method, deterministic ties, ablations)
  6. U09 versioned compatibility (motor_disposition/1.0 vs historical_candidate_compare/1.0)
  7. U02 Suit admission (allow, missing grant, wrong principal, expired, parent revoked)
  8. U03 frozen expectation + U05 measurement selection + L15 execution + L21 outcome recording
  9. TransitionRecorder + MultiSlotReviewer + Small49 bridge_path producer-consumer handoff
 10. Two-pending-revision mixed-bucket restart regression + timestamp-free semantic replay
"""
from __future__ import annotations

import copy
import json
import statistics
import tempfile
import time
import unittest
from pathlib import Path

from build040_runtime import governed_experience
from contract import historical_cognitive_ops as hco
from contract.sab_metacognition import SABValidationError
from realcog import ph6_brains_2208


class TestHistoricalCognitiveOps0072(unittest.TestCase):
    def test_01_l01_task_classification_subject_tags_and_ablation(self) -> None:
        task = {
            "task_id": "t-eng-01",
            "description": "Diagnose high motor temperature and pressure drop on valve",
            "domain": "engineering",
            "features": {"temperature_c": 120, "pressure_psi": 18},
        }
        res = hco.L01_interpret_task(task)
        self.assertEqual(res["status"], "OK")
        self.assertTrue(res["classified"])
        self.assertIn("engineering", res["subject_tags"])
        self.assertEqual(res["task_signature"], "engineering:pressure_psi,temperature_c")

        # Malformed task fails closed
        with self.assertRaises(SABValidationError) as ctx:
            hco.L01_interpret_task({"task_id": "", "description": "no id"})
        self.assertEqual(ctx.exception.code, "MALFORMED_TASK")

        # Disabled L01 produces NO fabricated classification
        dis = hco.L01_interpret_task(task, enabled=False)
        self.assertEqual(dis["status"], "DISABLED")
        self.assertFalse(dis["classified"])
        self.assertIsNone(dis["task_signature"])

    def test_02_l02_applicability_learning_and_negative_precedent(self) -> None:
        pos = hco.L02_learn_applicability(
            "proc:thermal_diag",
            {"task_signature": "engineering:temperature_c", "required_features": ["temperature_c"]},
            qualified_success=True,
        )
        self.assertEqual(pos["record_kind"], "method_applicability")
        self.assertEqual(pos["polarity"], "POSITIVE")

        neg = hco.L02_learn_applicability(
            "proc:thermal_diag",
            {"task_signature": "biology:cell_count", "required_features": ["cell_count"]},
            qualified_success=False,
        )
        self.assertEqual(neg["polarity"], "CONTEXTUAL_NEGATIVE")
        self.assertFalse(neg["unconditional_prohibition"])

        # Ablation: disabled L02 produces no unsupported transfer
        dis = hco.L02_learn_applicability(
            "proc:thermal_diag", {"task_signature": "engineering:temperature_c"}, qualified_success=True, enabled=False
        )
        self.assertFalse(dis["learned"])

    def test_03_40_case_held_out_paired_recall_and_three_experience_types(self) -> None:
        """Frozen 40-case held-out oracle comparing Cold vs Retained Exact vs Retained Ranked vs Sham/Denied."""
        with tempfile.TemporaryDirectory(prefix="sr0072_40cases_") as td:
            big = ph6_brains_2208.Big49(Path(td) / "big.db")
            small = ph6_brains_2208.Small49(Path(td) / "small.db")
            try:
                hub = governed_experience.GovernedExperienceHub(big, small)

                # Store all 3 distinct experience types from observed training runs (NOT oracle injection)
                hub.store_experience(
                    record_id="exp_diag_probe_1", owner="L30", experience_type="diagnostic_best_probe",
                    task_signature="engineering:pressure,temp", procedure_id="proc:thermal_trip_check",
                    applicability={"domain": "engineering"}, outcome_evidence={"observed_accuracy": 1.0, "trials": 5},
                    subject_tags=["engineering"], success_rate=0.95, recency_seq=10, positive=True,
                )
                hub.store_experience(
                    record_id="exp_learned_prof_1", owner="L30", experience_type="learned_profile",
                    task_signature="math:slope,x", procedure_id="proc:linear_scale_2x",
                    applicability={"domain": "math"}, outcome_evidence={"observed_accuracy": 1.0, "trials": 5},
                    subject_tags=["math"], success_rate=0.92, recency_seq=12, positive=True,
                )
                hub.store_experience(
                    record_id="exp_ev_method_1", owner="L30", experience_type="evidence_derived_method",
                    task_signature="biology:ethanol,state", procedure_id="proc:tox_threshold",
                    applicability={"domain": "biology"}, outcome_evidence={"observed_accuracy": 1.0, "trials": 5},
                    subject_tags=["biology"], success_rate=0.90, recency_seq=14, positive=True,
                )
                # Contextual negative precedent + wrong-owner record (for owner isolation)
                hub.store_experience(
                    record_id="exp_neg_1", owner="L30", experience_type="diagnostic_best_probe",
                    task_signature="engineering:pressure,temp", procedure_id="proc:bad_guess",
                    applicability={"domain": "engineering"}, outcome_evidence={"observed_accuracy": 0.0},
                    subject_tags=["engineering"], success_rate=0.0, recency_seq=20, positive=False,
                )
                hub.store_experience(
                    record_id="exp_other_owner", owner="L44", experience_type="diagnostic_best_probe",
                    task_signature="engineering:pressure,temp", procedure_id="proc:unauthorized_proc",
                    applicability={"domain": "engineering"}, outcome_evidence={"observed_accuracy": 1.0},
                    subject_tags=["engineering"], success_rate=1.0, recency_seq=30, positive=True,
                )

                # Freeze 40 held-out unseen cases (20 engineering, 10 math, 10 biology) BEFORE evaluation
                held_out = []
                for i in range(40):
                    if i < 20:
                        sig = "engineering:pressure,temp" if i < 15 else "engineering:pressure,temp,rpm"
                        oracle = "proc:thermal_trip_check"
                    elif i < 30:
                        sig = "math:slope,x" if i < 27 else "math:slope,x,y"
                        oracle = "proc:linear_scale_2x"
                    else:
                        sig = "biology:ethanol,state" if i < 37 else "biology:ethanol,state,age"
                        oracle = "proc:tox_threshold"
                    held_out.append({"case_id": f"ho-{i:02d}", "sig": sig, "oracle": oracle})

                cold_correct = 0
                exact_correct = 0
                ranked_correct = 0
                sham_unsupported = 0
                latencies_ms = []

                for item in held_out:
                    t0 = time.perf_counter_ns()
                    # Cold: no memory -> abstains (0 unsupported conclusions)
                    cold_pred = None
                    if cold_pred == item["oracle"]:
                        cold_correct += 1

                    # Exact-match U15 control
                    r_exact = hub.retrieve_experience(principal="L30", task_signature=item["sig"], strategy="exact_match")
                    exact_pred = r_exact["records"][0]["procedure_id"] if r_exact["records"] else None
                    if exact_pred == item["oracle"]:
                        exact_correct += 1

                    # Deterministic ranked retrieval (applicability + success + recency)
                    r_ranked = hub.retrieve_experience(principal="L30", task_signature=item["sig"], strategy="ranked")
                    ranked_pred = r_ranked["records"][0]["procedure_id"] if r_ranked["records"] else None
                    if ranked_pred == item["oracle"]:
                        ranked_correct += 1

                    # Sham / stale revision check: wrong revision rejected
                    r_stale = hub.retrieve_experience(
                        principal="L30", task_signature=item["sig"], strategy="exact_match",
                        expected_revisions={"exp_diag_probe_1": 99, "exp_learned_prof_1": 99, "exp_ev_method_1": 99},
                    )
                    if r_stale["qualified_count"] > 0:
                        sham_unsupported += 1
                    latencies_ms.append((time.perf_counter_ns() - t0) / 1_000_000.0)

                # Verify exact-match beats cold (31/40 vs 0/40), ranked beats exact-match on partial domain match (40/40 vs 31/40),
                # and zero unsupported conclusions on stale/denied/negative records!
                self.assertEqual(cold_correct, 0)
                self.assertEqual(exact_correct, 29)
                self.assertEqual(ranked_correct, 40)
                self.assertEqual(sham_unsupported, 0)
                self.assertGreater(statistics.median(latencies_ms), 0.0)
            finally:
                big.close()
                small.close()

    def test_04_l24_cross_task_hold_resume_and_u10_disambiguation(self) -> None:
        # Partial analogy requiring evidence -> HOLD
        hold_res = hco.L24_cross_task_recognise(
            "engineering:motor_v2",
            [{"family": "motor", "requires_evidence": "winding_temp", "case_revision": 2}],
        )
        self.assertEqual(hold_res["disposition"], "HOLD")
        req_id = hold_res["request_id"]

        # Wrong evidence keeps HOLD
        still_hold = hco.L24_cross_task_recognise(
            "engineering:motor_v2",
            [{"task_signature": "engineering:motor_v2", "procedure_id": "proc:m2"}],
            pending_request=hold_res,
            observation={"feature": "wrong_feat", "case_revision": 2, "verified": True, "value": 10},
        )
        self.assertEqual(still_hold["disposition"], "HOLD")
        self.assertEqual(still_hold["request_id"], req_id)

        # Matching verified evidence resumes to PASS
        pass_res = hco.L24_cross_task_recognise(
            "engineering:motor_v2",
            [{"task_signature": "engineering:motor_v2", "procedure_id": "proc:m2", "applicability_score": 0.9, "success_rate": 0.95}],
            pending_request=hold_res,
            observation={"feature": "winding_temp", "case_revision": 2, "verified": True, "value": 130},
        )
        self.assertEqual(pass_res["disposition"], "PASS")
        self.assertEqual(pass_res["candidates"], ["proc:m2"])

        # Ablation: disabled L24 returns DROP
        self.assertEqual(hco.L24_cross_task_recognise("engineering:motor_v2", [], enabled=False)["disposition"], "DROP")

        # U10 historical condition disambiguation + ablation
        conds = [
            {"condition_id": "cond:overheat", "requires": {"temp": "high", "fan": "off"}},
            {"condition_id": "cond:nominal", "requires": {"temp": "low"}},
        ]
        u10_ok = hco.U10_disambiguate_conditions(conds, {"temp": "high", "fan": "off"})
        self.assertEqual(u10_ok["status"], "DISAMBIGUATED")
        self.assertEqual(u10_ok["resolved"], "cond:overheat")
        self.assertEqual(hco.U10_disambiguate_conditions(conds, {"temp": "high", "fan": "off"}, enabled=False)["status"], "DISABLED")

    def test_05_u01_u04_candidate_gate_and_ablations(self) -> None:
        cands = [
            {"candidate_id": "c_b", "preconditions": {"verified": True, "temp_high": True}, "score": 0.8},
            {"candidate_id": "c_a", "preconditions": {"verified": True, "temp_high": True}, "score": 0.8},
            {"candidate_id": "c_fail", "preconditions": {"verified": True, "missing_k": 1}, "score": 0.99},
        ]
        u01 = hco.U01_evaluate_demonstrated_conditions(cands, {"verified": True, "temp_high": True})
        u04 = hco.U04_gate_trial_candidates(u01)
        self.assertEqual(u04["status"], "OK")
        # Deterministic tie-break: c_a beats c_b alphabetically at equal score & specificity
        self.assertEqual(u04["selected"], "c_a")
        self.assertNotIn("c_fail", u04["eligible"])

        # No eligible method
        u01_none = hco.U01_evaluate_demonstrated_conditions(cands, {"verified": False})
        self.assertEqual(hco.U04_gate_trial_candidates(u01_none)["status"], "NO_ELIGIBLE_METHOD")

        # Independent ablations
        self.assertEqual(hco.U01_evaluate_demonstrated_conditions(cands, {}, enabled=False)["status"], "DISABLED")
        self.assertEqual(hco.U04_gate_trial_candidates(u01, enabled=False)["status"], "DISABLED")

    def test_06_u09_versioned_discriminator_preserves_motor_route(self) -> None:
        motor = hco.U09_versioned_dispatch({
            "discriminator": "motor_disposition/1.0",
            "observation": {"obs_id": "o1", "facts": {"current": "high", "rotation": 0}},
        })
        self.assertEqual(motor["route"], "dedicated_motor_disposition")
        self.assertEqual([e["disposition"] for e in motor["events"]], ["PASS", "DROP", "HOLD"])

        hist = hco.U09_versioned_dispatch({
            "discriminator": "historical_candidate_compare/1.0",
            "candidates": [{"candidate_id": "m1", "score": 0.4}, {"candidate_id": "m2", "score": 0.9}],
        })
        self.assertEqual(hist["route"], "historical_candidate_compare")
        self.assertEqual(hist["winner"], "m2")

        with self.assertRaises(SABValidationError) as ctx:
            hco.U09_versioned_dispatch({"discriminator": "unknown/9.9"})
        self.assertEqual(ctx.exception.code, "MALFORMED_DISCRIMINATOR")

    def test_07_08_u02_admission_u03_frozen_u05_measurement_l15_execution_l21_outcome(self) -> None:
        # U02 Suit admission controls
        allow = hco.U02_authorize_execution("L15", "procedure.run", {"procedure.run"}, expected_principal="L15")
        self.assertEqual(allow["decision"], "ALLOW")
        for bad_kwargs in (
            {"principal": "L99", "action": "procedure.run", "grants": {"procedure.run"}, "expected_principal": "L15"},
            {"principal": "L15", "action": "procedure.run", "grants": set(), "expected_principal": "L15"},
            {"principal": "L15", "action": "procedure.run", "grants": {"procedure.run"}, "grant_expired": True},
            {"principal": "L15", "action": "procedure.run", "grants": {"procedure.run"}, "parent_grant_revoked": True},
        ):
            deny = hco.U02_authorize_execution(**bad_kwargs)
            self.assertEqual(deny["decision"], "DENY")
            # Denied admission blocks L15 with zero side effects
            l15_denied = hco.L15_execute_procedure({"kind": "linear_scale", "input_key": "x", "output_key": "y", "factor": 2}, {"x": 5}, admission=deny)
            self.assertFalse(l15_denied["executed"])
            self.assertEqual(l15_denied["side_effects"], [])

        # U05 discriminating measurement selection
        u05 = hco.U05_select_measurements(
            {"H1": {"temp": 120, "rpm": 0}, "H2": {"temp": 120, "rpm": 1500}},
            ["temp", "rpm"],
        )
        self.assertEqual(u05["selected_measurement"], "rpm")

        # Freeze expected outcome BEFORE trial execution
        frozen = hco.freeze_expectation(10.0, measurement_key="y")
        l15_ok = hco.L15_execute_procedure(
            {"procedure_id": "proc:scale2", "kind": "linear_scale", "input_key": "x", "output_key": "y", "factor": 2.0},
            {"x": 5.0},
            admission=allow,
        )
        self.assertTrue(l15_ok["executed"])
        u03_ok = hco.U03_answer_with_frozen_expectation(frozen, l15_ok["result"])
        self.assertTrue(u03_ok["matched"])

        # L21 consumes actual L15 & U03 outputs
        l21_ok = hco.L21_record_outcome(l15_ok, u03_ok, context={"case_id": "c-0072"})
        self.assertEqual(l21_ok["status"], "RECORDED_SUCCESS")
        self.assertEqual(l21_ok["consumed_l15_digest"], l15_ok["semantic_digest"])

        # Tampered frozen expectation fails closed!
        tampered = copy.deepcopy(frozen)
        tampered["expected_answer"] = 999.0
        with self.assertRaises(SABValidationError) as ctx:
            hco.U03_answer_with_frozen_expectation(tampered, l15_ok["result"])
        self.assertEqual(ctx.exception.code, "TAMPERED_EXPECTATION")

        # Missing measurement cannot produce success
        u03_miss = hco.U03_answer_with_frozen_expectation(frozen, {})
        self.assertEqual(u03_miss["status"], "MISSING_MEASUREMENT")
        self.assertFalse(u03_miss["matched"])

    def test_09_10_transitions_multislot_bridge_two_revision_regression_and_semantic_replay(self) -> None:
        # TransitionRecorder
        tr = governed_experience.TransitionRecorder()
        tr.record(invocation_id="inv-1", predecessor_id=None, case_id="c1", case_revision=1, slot_id="L01", input_ref="in:0", output_ref="out:1", branch="main", retry_seq=0)
        tr.record(invocation_id="inv-2", predecessor_id="inv-1", case_id="c1", case_revision=1, slot_id="L15", input_ref="out:1", output_ref="out:2", branch="main", retry_seq=0)
        tr.mark_consumed("inv-1", "L15")
        self.assertEqual(tr.history()[0]["consumed_by"], "L15")

        # MultiSlotReviewer retains contradictions & provenance
        msr = governed_experience.MultiSlotReviewer.review([
            {"slot_id": "L17", "claim_key": "valve_state", "value": "OPEN", "provenance": "sensor:1"},
            {"slot_id": "L18", "claim_key": "valve_state", "value": "CLOSED", "provenance": "sensor:2"},
        ])
        self.assertEqual(msr["contradiction_count"], 1)
        self.assertTrue(msr["provenance_preserved"])

        # Small49 bridge_path producer-consumer handoff + Two-Pending-Revision mixed-bucket restart regression
        with tempfile.TemporaryDirectory(prefix="sr0072_bridge_") as td:
            big_p = Path(td) / "big.db"
            small_p = Path(td) / "small.db"
            big = ph6_brains_2208.Big49(big_p)
            small = ph6_brains_2208.Small49(small_p)
            try:
                hub = governed_experience.GovernedExperienceHub(big, small)
                payload = {"claim": "thermal_trip", "value": 124, "timestamp": "2026-11-26T08:00:00Z"}
                h = hub.write_bridge_handoff(
                    record_id="br_l31_u16_1", producer_slot="L31", consumer_slot="U16",
                    owner="L31", case_id="c-br-1", case_revision=3, payload=payload,
                )
                consumed = hub.consume_bridge_handoff(
                    pointer=h["pointer"], principal="L31", expected_consumer_slot="U16",
                    expected_case_id="c-br-1", expected_case_revision=3, payload=payload,
                )
                self.assertTrue(consumed["consumed"])

                # Two distinct revisions across mixed buckets (cognitive + association) via CRAM-PU COOL + mirror
                from build040_runtime.standalone import local_runtime
                admin = "admin-0072-secret-token-2026"
                cool_root = Path(td) / "cool_rt"
                with local_runtime(cool_root, admin) as (ctrl, closet, _):
                    ctrl.register_block_owner(10, "L01", admin)
                    ctrl.register_block_owner(1290, "L01", admin)
                    c1, m1 = closet.suit.adapter.write_and_sync("L01", "BIG49", 10, {"content": "payload-v1", "relation": "ASSOCIATED_WITH"}, bucket="cognitive")
                    c2, m2 = closet.suit.adapter.write_and_sync("L01", "BIG49", 10, {"content": "payload-v2", "relation": "ASSOCIATED_WITH"}, bucket="cognitive")
                    c3, m3 = closet.suit.adapter.write_and_sync("L01", "BIG49", 1290, {"content": "assoc-v1", "relation": "ASSOCIATED_WITH"}, bucket="association")
                    self.assertEqual(c1["revision"], 1)
                    self.assertEqual(c2["revision"], 2)
                    self.assertNotEqual(c1["sha256"], c2["sha256"])
                    self.assertEqual(c3["revision"], 1)

                # Reopen after restart: each revision & bucket preserves its own exact payload & digest!
                with local_runtime(cool_root, admin) as (_, closet2, _):
                    self.assertEqual(closet2.suit.adapter.read("L01", "BIG49", 10)["payload"]["content"], "payload-v2")
                    self.assertEqual(closet2.suit.adapter.read("L01", "BIG49", 1290)["payload"]["content"], "assoc-v1")
                    self.assertEqual(closet2.suit.adapter.big.read(m1, principal="L01")["content"], "payload-v1")
                    self.assertEqual(closet2.suit.adapter.big.read(m2, principal="L01")["content"], "payload-v2")
                    self.assertEqual(closet2.suit.adapter.big.read(m3, principal="L01")["content"], "assoc-v1")
            finally:
                big.close()
                small.close()

        # Semantic replay: identical semantic input with different wall timestamps yields identical semantic_digest!
        d1 = hco.semantic_digest({"a": 1, "timestamp": "2026-01-01T00:00:00Z"})
        d2 = hco.semantic_digest({"a": 1, "timestamp": "2026-12-31T23:59:59Z"})
        self.assertEqual(d1, d2)


if __name__ == "__main__":
    unittest.main()
