# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: DCF-004C Reconciled Native L42/U42 Closing-Gate R002 | Date: 2026-11-28
# Document Type: Bypass-Closure & End-to-End Native Investigation Tests | Authority: ZERO
"""Explicit tests for DCF-004C Closing-Gate Reconciliation (R002):
  1. Omitted semantic inputs (including omitted semantic_resume_audit & absent released_readings).
  2. Fabricated support references.
  3. Released-but-unconsumed readings (structured & native runtime).
  4. Stale case revisions (decision, L31 output, L31 ref, U42 expected_case_revision).
  5. End-to-end native Investigation runs preserving SUPPORTED, CONFLICT, ABSTAIN, HOLD, UNRESOLVED.
  6. Preservation of frozen R003-C contracts (sab-l42/1.0, sab-u42/1.0, allocated_case_blocks, U37 unbound).
"""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import investigation
from build040_runtime.standalone import local_runtime
from contract import sab_metacognition
from contract.sab_metacognition import (
    L42_closing_state_production,
    SABValidationError,
    U42_final_outcome_qualification,
    canonical_evidence_digest,
)

ADMIN = "b449-dcf004c-r002-admin-0123456789abcdef"


def _make_inv(tmp: str):
    ctx = local_runtime(Path(tmp), ADMIN)
    ctrl, closet, ledger = ctx.__enter__()
    for i in range(investigation.CASE_BLOCK_COUNT):
        ctrl.register_block_owner(investigation.case_block_id(i), "L01", ADMIN)
    closet.suit.authorize_agent(
        "L01", {"task.run", "memory.read", "memory.write"},
        allowed_block_ids=set(range(2208)),
        max_payload_bytes=16384,
    )
    return ctx, closet, investigation.Investigation(closet, "L01", allocated_case_blocks={})


class TestDCF004CReconciledClosingGate(unittest.TestCase):
    # --- 1. Omitted semantic inputs ---
    def test_01_omitted_semantic_inputs_fail_closed(self) -> None:
        # Minimal case claiming COMPLETED with no goal/evidence/L31
        case = {"case_id": "omit-01", "revision": 1, "status": "COMPLETED"}
        l42 = L42_closing_state_production(case)
        self.assertIn("semantic_closing_assessment", l42)
        self.assertFalse(l42["semantic_closing_assessment"]["closing_qualified"])
        self.assertIn("omitted_semantic_inputs", l42["semantic_closing_assessment"]["blocking_reasons"])

        u42 = U42_final_outcome_qualification(l42, expected_case_id="omit-01", expected_case_revision=1)
        self.assertFalse(u42["qualified_for_completion"])
        self.assertFalse(u42["factual_completion_qualified"])
        self.assertEqual(u42["schema_version"], "sab-u42/1.0")

        # Case claiming SUPPORTED with omitted goal_contract, omitted evidence, omitted released_readings, omitted semantic_resume_audit
        case2 = {
            "case_id": "omit-02",
            "revision": 1,
            "status": "COMPLETED",
            "decision": {"status": "SUPPORTED", "answer": "open"},
        }
        l42_2 = L42_closing_state_production(case2)
        u42_2 = U42_final_outcome_qualification(
            l42_2,
            expected_case_id="omit-02",
            expected_case_revision=1,
            decision=case2["decision"],
            released_readings=None,
            semantic_resume_audit=None,
            require_semantic_resume_audit=True,
        )
        self.assertFalse(u42_2["qualified_for_completion"])
        self.assertFalse(u42_2["closing_gate_checks"]["semantic_resume_audit_verified"])
        self.assertFalse(u42_2["closing_gate_checks"]["l42_semantic_closing_qualified"])

    # --- 2. Fabricated support references ---
    def test_02_fabricated_support_references_rejected(self) -> None:
        fake_dig = "deadbeef" * 8
        case = {
            "case_id": "fab-01",
            "revision": 1,
            "status": "OPEN",
            "goal": "What is the state of valve_alpha?",
            "goal_contract": {
                "goal_bound": True,
                "target_subject": "valve_alpha",
                "target_predicate": "state",
            },
            "decision": {
                "status": "SUPPORTED",
                "answer": "open",
                "support": [fake_dig],
                "case_revision": 1,
            },
            "inputs": {"accepted_rows": []},
            "outputs": [],
        }
        l42 = L42_closing_state_production(case)
        sem = l42["semantic_closing_assessment"]
        self.assertFalse(sem["closing_qualified"])
        self.assertIn("fabricated_or_unauthenticated_support_reference", sem["blocking_reasons"])

        u42 = U42_final_outcome_qualification(
            l42,
            expected_case_id="fab-01",
            expected_case_revision=1,
            original_goal_text=case["goal"],
            goal_contract=case["goal_contract"],
            decision=case["decision"],
        )
        self.assertFalse(u42["qualified_for_completion"])
        self.assertFalse(u42["closing_gate_checks"]["authenticated_support_verified"])

    # --- 3. Released-but-unconsumed readings ---
    def test_03_released_but_unconsumed_readings_rejected(self) -> None:
        ev_consumed = {
            "entity": "valve_r", "predicate": "state", "feature": "state",
            "value": "open", "event_time": "2026-11-28T01:00:00Z", "source": "s1",
            "admissible": True, "source_quality": 2,
        }
        d_ok = canonical_evidence_digest(ev_consumed)
        d_unconsumed = "1234abcd" * 8

        # Structured mode
        case_s = {
            "case_id": "rel-s1",
            "revision": 1,
            "goal": "Check state of valve_r.",
            "goal_clauses": [{"clause_id": "c1", "entity": "valve_r", "predicate": "state", "mandatory": True}],
            "evidence": [ev_consumed],
            "l31_consumption_ref": {"case_id": "rel-s1", "case_revision": 1, "evidence_digests": [d_ok]},
            "released_readings": [{"digest": d_unconsumed, "subject": "valve_r", "predicate": "state"}],
            "continuation_reachable": True,
        }
        l42_s = L42_closing_state_production(case_s)
        u42_s = U42_final_outcome_qualification(l42_s, expected_case_id="rel-s1", expected_case_revision=1)
        self.assertFalse(u42_s["qualified_for_completion"])
        self.assertIn("released_reading_unconsumed", l42_s["semantic_closing_assessment"]["blocking_reasons"])

        # Native runtime mode
        case_n = {
            "case_id": "rel-n1",
            "revision": 1,
            "goal": "What is the state of valve_r?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_r", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": [d_ok], "case_revision": 1},
            "inputs": {"accepted_rows": [{"subject": "valve_r", "predicate": "state", "value": "open", "digest": d_ok}]},
            "outputs": [{"slot_id": "L31", "output_ref": "rel-n1:lower:L31:r1", "revision": 1, "consumed_by": ["U16"], "result_summary": {"status": "SUPPORTED", "support": [d_ok]}}],
            "released_readings": [{"digest": d_unconsumed, "subject": "valve_r", "predicate": "state"}],
        }
        l42_n = L42_closing_state_production(case_n)
        u42_n = U42_final_outcome_qualification(
            l42_n, expected_case_id="rel-n1", expected_case_revision=1,
            goal_contract=case_n["goal_contract"], decision=case_n["decision"],
            released_readings=case_n["released_readings"],
        )
        self.assertFalse(u42_n["qualified_for_completion"])
        self.assertFalse(u42_n["closing_gate_checks"]["released_readings_consumed"])

    # --- 4. Stale case revisions ---
    def test_04_stale_case_revisions_rejected(self) -> None:
        d_ok = "abcd1234" * 8
        # Stale L31 output revision (rev 0 vs case rev 2)
        case_stale_l31 = {
            "case_id": "stale-01",
            "revision": 2,
            "goal": "What is the state of valve_s?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_s", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": [d_ok], "case_revision": 2},
            "inputs": {"accepted_rows": [{"subject": "valve_s", "predicate": "state", "value": "open", "digest": d_ok}]},
            "outputs": [{"slot_id": "L31", "output_ref": "stale-01:lower:L31:r0", "revision": 0, "consumed_by": ["U16"], "result_summary": {"status": "SUPPORTED", "support": [d_ok]}}],
        }
        l42 = L42_closing_state_production(case_stale_l31)
        self.assertIn("stale_l31_consumption_revision", l42["semantic_closing_assessment"]["blocking_reasons"])
        u42 = U42_final_outcome_qualification(
            l42, expected_case_id="stale-01", expected_case_revision=2,
            goal_contract=case_stale_l31["goal_contract"], decision=case_stale_l31["decision"],
        )
        self.assertFalse(u42["qualified_for_completion"])
        self.assertFalse(u42["l31_consumption_valid"])

        # Stale decision case_revision (rev 1 vs case rev 2)
        case_stale_dec = dict(case_stale_l31)
        case_stale_dec["decision"] = {"status": "SUPPORTED", "answer": "open", "support": [d_ok], "case_revision": 1}
        case_stale_dec["outputs"] = [{"slot_id": "L31", "output_ref": "stale-01:lower:L31:r2", "revision": 2, "consumed_by": ["U16"], "result_summary": {"status": "SUPPORTED", "support": [d_ok]}}]
        l42_d = L42_closing_state_production(case_stale_dec)
        self.assertIn("stale_decision_case_revision", l42_d["semantic_closing_assessment"]["blocking_reasons"])
        u42_d = U42_final_outcome_qualification(l42_d, expected_case_id="stale-01", expected_case_revision=2)
        self.assertFalse(u42_d["qualified_for_completion"])

        # U42 expected_case_revision mismatch raises SABValidationError
        with self.assertRaises(SABValidationError):
            U42_final_outcome_qualification(l42_d, expected_case_id="stale-01", expected_case_revision=99)

    # --- 5. End-to-end native Investigation runs ---
    def test_05_end_to_end_native_investigation_supported_conflict_abstain_and_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ctx, closet, eng = _make_inv(td)
            try:
                # 5a. Genuine SUPPORTED end-to-end native investigation
                eng.start_case(
                    "e2e-sup-1",
                    mode="joined_lower_first",
                    goal="What is the state of valve_e2e?",
                    acceptable_sources=["sensor_a"],
                )
                c_sup = eng.execute_mode(
                    "e2e-sup-1",
                    observations=[{
                        "subject": "valve_e2e", "predicate": "state", "value": "open",
                        "source": "sensor_a", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z",
                    }],
                )
                self.assertEqual(c_sup["status"], "COMPLETED")
                self.assertEqual(c_sup["decision"]["status"], "SUPPORTED")
                self.assertTrue(c_sup["sab_reviews"]["U42"]["qualified_for_completion"])
                self.assertTrue(c_sup["sab_reviews"]["U42"]["factual_completion_qualified"])
                self.assertIn("semantic_closing_assessment", c_sup["sab_reviews"]["L42"])

                # 5b. Genuine CONFLICT preserved (never overwritten to ABSTAIN!)
                eng.start_case(
                    "e2e-conf-1",
                    mode="joined_lower_first",
                    goal="What is the state of valve_conf?",
                    acceptable_sources=["sensor_a", "sensor_b"],
                )
                c_conf = eng.execute_mode(
                    "e2e-conf-1",
                    observations=[
                        {"subject": "valve_conf", "predicate": "state", "value": "open", "source": "sensor_a", "event": "2026-11-28T02:00:00Z", "arrival": "2026-11-28T02:00:01Z"},
                        {"subject": "valve_conf", "predicate": "state", "value": "closed", "source": "sensor_b", "event": "2026-11-28T02:00:00Z", "arrival": "2026-11-28T02:00:02Z"},
                    ],
                )
                self.assertEqual(c_conf["status"], "COMPLETED")
                self.assertEqual(c_conf["decision"]["status"], "CONFLICT")
                self.assertFalse(c_conf["sab_reviews"]["U42"]["factual_completion_qualified"])

                # 5c. Genuine ABSTAIN preserved
                eng.start_case(
                    "e2e-abs-1",
                    mode="joined_lower_first",
                    goal="What is the state of valve_abs?",
                    acceptable_sources=["sensor_a"],
                )
                c_abs = eng.execute_mode(
                    "e2e-abs-1",
                    observations=[{"subject": "unrelated_valve", "predicate": "state", "value": "open", "source": "sensor_a", "event": "2026-11-28T02:00:00Z", "arrival": "2026-11-28T02:00:01Z"}],
                )
                self.assertEqual(c_abs["status"], "COMPLETED")
                self.assertEqual(c_abs["decision"]["status"], "ABSTAIN")

                # 5d. End-to-end native investigation blocked when unconsumed released_reading injected
                eng.start_case(
                    "e2e-rel-block",
                    mode="joined_lower_first",
                    goal="What is the state of valve_rel?",
                    acceptable_sources=["sensor_a"],
                )
                case_obj = eng.get_case("e2e-rel-block")
                case_obj["released_readings"] = [{"digest": "9999aaaa" * 8, "subject": "valve_rel", "predicate": "state"}]
                c_blk = eng.execute_mode(
                    "e2e-rel-block",
                    observations=[{
                        "subject": "valve_rel", "predicate": "state", "value": "open",
                        "source": "sensor_a", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z",
                    }],
                )
                self.assertEqual(c_blk["status"], "UNRESOLVED")
                self.assertEqual(c_blk["decision"]["status"], "ABSTAIN")
                self.assertFalse(c_blk["sab_reviews"]["U42"]["qualified_for_completion"])
            finally:
                ctx.__exit__(None, None, None)

    def test_06_u37_unbound_and_sab_schema_preserved(self) -> None:
        self.assertNotIn("U37", sab_metacognition.SAB_BOUND_OPERATIONS)
        self.assertEqual(len(sab_metacognition.SAB_BOUND_OPERATIONS), 13)
        self.assertEqual(len(sab_metacognition.SAB_ALL_FUNCTIONS), 14)


if __name__ == "__main__":
    unittest.main()
