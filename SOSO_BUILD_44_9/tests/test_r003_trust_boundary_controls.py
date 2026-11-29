# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Reconciled Closing-Gate R003 | Date: 2026-11-28
# Document Type: R003 Trust-Boundary Negative Controls & Native Path Tests | Authority: ZERO
"""R003 Native Trust-Boundary Negative Controls & Full Lower-First / Higher-First Tests:
  1. forged-case-record (forged accepted_rows/evidence_refs without native L03 admission)
  2. forged-L31 (L31 output without matching L31 invocation)
  3. missing-U16-consumption (joined mode without U16 invocation or CONSUMED L31->U16 join)
  4. stale-revision (stale L31, stale decision, stale U42 expected_case_revision)
  5. alternate-mode (spoofed higher_only, lower_only, unknown mode)
  6. interrupted-restart (cold CRAM-PU/SQLite restart preserving HOLD vs terminal UNRESOLVED)
  7. wrong-source (unauthorized source with caller-spoofed admissible=True & quality=99)
  8. full native Lower-first and Higher-first investigation paths with raw traces
"""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import investigation
from build040_runtime.standalone import local_runtime
from contract.sab_metacognition import (
    L42_closing_state_production,
    SABValidationError,
    U42_final_outcome_qualification,
    canonical_evidence_digest,
)

ADMIN = "b449-r003-trust-boundary-admin-0123456789"


def _setup_inv(tmp: Path):
    ctx = local_runtime(tmp, ADMIN)
    ctrl, closet, ledger = ctx.__enter__()
    for i in range(investigation.CASE_BLOCK_COUNT):
        ctrl.register_block_owner(investigation.case_block_id(i), "L01", ADMIN)
    closet.suit.authorize_agent(
        "L01", {"task.run", "memory.read", "memory.write"},
        allowed_block_ids=set(range(2208)),
        max_payload_bytes=32768,
    )
    return ctx, closet, investigation.Investigation(closet, "L01")


class TestR003TrustBoundaryControls(unittest.TestCase):
    def test_01_forged_case_record_without_native_l03_admission(self) -> None:
        fake_dig = "1111aaaa" * 8
        case = {
            "case_id": "r003-neg-01",
            "revision": 1,
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_forged?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_forged", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": [fake_dig], "case_revision": 1},
            "inputs": {
                "acceptable_sources": ["trusted_s1"],
                "accepted_rows": [{"subject": "valve_forged", "predicate": "state", "value": "open", "source": "trusted_s1", "digest": fake_dig}],
            },
            "invocations": [{"slot_id": "L01", "status": "OK", "case_revision": 1, "output_ref": "r003-neg-01:lower:L01:r1"}],
            "outputs": [],
            "joins": [],
        }
        l42 = L42_closing_state_production(case)
        sem = l42["semantic_closing_assessment"]
        self.assertFalse(sem["l03_admission_verified"])
        self.assertIn("unauthenticated_caller_evidence_without_native_admission", sem["blocking_reasons"])
        u42 = U42_final_outcome_qualification(
            l42, expected_case_id="r003-neg-01", expected_case_revision=1,
            goal_contract=case["goal_contract"], decision=case["decision"],
        )
        self.assertFalse(u42["qualified_for_completion"])
        self.assertEqual(u42["lifecycle"], "UNRESOLVED")

    def test_02_forged_l31_output_without_invocation(self) -> None:
        d = "2222bbbb" * 8
        case = {
            "case_id": "r003-neg-02",
            "revision": 1,
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_l31?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_l31", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": [d], "case_revision": 1},
            "inputs": {"accepted_rows": [{"subject": "valve_l31", "predicate": "state", "value": "open", "source": "s1", "digest": d}]},
            "invocations": [{"slot_id": "L03", "status": "OK", "case_revision": 1, "output_ref": "r003-neg-02:lower:L03:r1"}],
            "outputs": [{"slot_id": "L31", "revision": 1, "output_ref": "r003-neg-02:lower:L31:r1", "consumed_by": ["U16"], "result_summary": {"status": "SUPPORTED", "support": [d]}}],
            "joins": [{"producer": {"slot_id": "L31"}, "consumer": {"slot_id": "U16"}, "status": "CONSUMED"}],
        }
        l42 = L42_closing_state_production(case)
        sem = l42["semantic_closing_assessment"]
        self.assertFalse(sem["l31_invocation_verified"])
        self.assertIn("forged_l31_without_invocation", sem["blocking_reasons"])
        u42 = U42_final_outcome_qualification(l42, expected_case_id="r003-neg-02", expected_case_revision=1)
        self.assertFalse(u42["qualified_for_completion"])
        self.assertEqual(u42["lifecycle"], "UNRESOLVED")

    def test_03_missing_u16_consumption_in_joined_mode(self) -> None:
        d = "3333cccc" * 8
        case = {
            "case_id": "r003-neg-03",
            "revision": 1,
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_u16?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_u16", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": [d], "case_revision": 1},
            "inputs": {"accepted_rows": [{"subject": "valve_u16", "predicate": "state", "value": "open", "source": "s1", "digest": d}]},
            "invocations": [
                {"slot_id": "L03", "status": "OK", "case_revision": 1, "output_ref": "r003-neg-03:lower:L03:r1"},
                {"slot_id": "L31", "status": "OK", "case_revision": 1, "output_ref": "r003-neg-03:lower:L31:r1"},
            ],
            "outputs": [{"slot_id": "L31", "revision": 1, "output_ref": "r003-neg-03:lower:L31:r1", "consumed_by": [], "result_summary": {"status": "SUPPORTED", "support": [d]}}],
            "joins": [],
        }
        l42 = L42_closing_state_production(case)
        sem = l42["semantic_closing_assessment"]
        self.assertTrue(sem["l31_invocation_verified"])
        self.assertFalse(sem["u16_consumption_verified"])
        self.assertIn("missing_u16_consumption", sem["blocking_reasons"])
        u42 = U42_final_outcome_qualification(l42, expected_case_id="r003-neg-03", expected_case_revision=1)
        self.assertFalse(u42["qualified_for_completion"])
        self.assertEqual(u42["lifecycle"], "UNRESOLVED")

    def test_04_stale_revision_rejected(self) -> None:
        d = "4444dddd" * 8
        case = {
            "case_id": "r003-neg-04",
            "revision": 3,
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_stale?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_stale", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": [d], "case_revision": 2},
            "inputs": {"accepted_rows": [{"subject": "valve_stale", "predicate": "state", "value": "open", "source": "s1", "digest": d}]},
            "invocations": [
                {"slot_id": "L03", "status": "OK", "case_revision": 2, "output_ref": "r003-neg-04:lower:L03:r2"},
                {"slot_id": "L31", "status": "OK", "case_revision": 2, "output_ref": "r003-neg-04:lower:L31:r2"},
            ],
            "outputs": [{"slot_id": "L31", "revision": 2, "output_ref": "r003-neg-04:lower:L31:r2", "consumed_by": ["U16"], "result_summary": {"status": "SUPPORTED", "support": [d]}}],
        }
        l42 = L42_closing_state_production(case)
        self.assertIn("stale_decision_case_revision", l42["semantic_closing_assessment"]["blocking_reasons"])
        self.assertIn("stale_l31_consumption_revision", l42["semantic_closing_assessment"]["blocking_reasons"])
        u42 = U42_final_outcome_qualification(l42, expected_case_id="r003-neg-04", expected_case_revision=3)
        self.assertFalse(u42["qualified_for_completion"])
        with self.assertRaises(SABValidationError):
            U42_final_outcome_qualification(l42, expected_case_id="r003-neg-04", expected_case_revision=2)

    def test_05_alternate_mode_spoofed_higher_only_and_unknown_mode(self) -> None:
        # Spoofed higher_only without U13/U16 invocations or observed
        c_ho = {
            "case_id": "r003-neg-05a",
            "revision": 0,
            "mode": "higher_only",
            "goal": "Identify failing hypothesis.",
            "goal_contract": {"goal_bound": True, "goal_type": "candidate_selection"},
            "decision": {"status": "SUPPORTED", "answer": "h1", "remaining_candidates": ["h1", "h2"], "case_revision": 0},
            "inputs": {"hypotheses": {"h1": {"a": 1}, "h2": {"a": 2}}, "observed": {}},
            "invocations": [],
            "outputs": [],
        }
        l42_a = L42_closing_state_production(c_ho)
        br = l42_a["semantic_closing_assessment"]["blocking_reasons"]
        self.assertIn("higher_only_missing_u13_or_u16_invocation", br)
        self.assertIn("higher_only_missing_hypotheses_or_observed", br)
        self.assertIn("higher_only_non_unique_candidate", br)
        self.assertFalse(U42_final_outcome_qualification(l42_a, expected_case_id="r003-neg-05a", expected_case_revision=0)["qualified_for_completion"])

        # Spoofed unknown mode
        c_unk = {
            "case_id": "r003-neg-05b",
            "revision": 0,
            "mode": "bypass_mode_xyz",
            "goal": "Check valve_u.",
            "goal_contract": {"goal_bound": True},
            "decision": {"status": "SUPPORTED", "answer": "open", "case_revision": 0},
        }
        l42_b = L42_closing_state_production(c_unk)
        self.assertIn("unsupported_mode:bypass_mode_xyz", l42_b["semantic_closing_assessment"]["blocking_reasons"])
        self.assertFalse(U42_final_outcome_qualification(l42_b, expected_case_id="r003-neg-05b", expected_case_revision=0)["qualified_for_completion"])

    def test_06_interrupted_restart_preserves_hold_vs_terminal_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Phase 1: Start joined_higher_first -> enters HOLD awaiting required observation
            ctx1, _, eng1 = _setup_inv(root)
            try:
                eng1.start_case(
                    "r003-rst-1",
                    mode="joined_higher_first",
                    goal="What is the state of valve_rst?",
                    hypotheses={"h_open": {"valve_rst": "open"}, "h_closed": {"valve_rst": "closed"}},
                    observed={},
                    acceptable_sources=["sensor_rst"],
                )
                c_hold = eng1.execute_mode(
                    "r003-rst-1",
                    observations=[],
                    hypotheses={"h_open": {"valve_rst": "open"}, "h_closed": {"valve_rst": "closed"}},
                    observed={},
                )
                self.assertEqual(c_hold["status"], "HOLD")
            finally:
                ctx1.__exit__(None, None, None)

            # Phase 2: Cold restart -> reopen -> verify HOLD preserved natively when pending req & budget remain
            ctx2, _, eng2 = _setup_inv(root)
            try:
                reopened = eng2.resume_after_restart("r003-rst-1", 0)
                self.assertEqual(reopened["status"], "HOLD")
                l42_hold = L42_closing_state_production(reopened)
                self.assertTrue(l42_hold["semantic_closing_assessment"]["continuation_reachable"])
                self.assertEqual(l42_hold["semantic_closing_assessment"]["lifecycle"], "HOLD")
                u42_hold = U42_final_outcome_qualification(l42_hold, expected_case_id="r003-rst-1", expected_case_revision=reopened["revision"])
                self.assertFalse(u42_hold["qualified_for_completion"])
                self.assertEqual(u42_hold["lifecycle"], "HOLD")

                # Phase 3: Exhausted resumption budget -> transitions to terminal UNRESOLVED
                exhausted = dict(reopened)
                exhausted["resumptions"] = exhausted.get("max_resumptions", 8)
                l42_exh = L42_closing_state_production(exhausted)
                self.assertFalse(l42_exh["semantic_closing_assessment"]["continuation_reachable"])
                self.assertEqual(l42_exh["semantic_closing_assessment"]["lifecycle"], "UNRESOLVED")
                u42_exh = U42_final_outcome_qualification(l42_exh, expected_case_id="r003-rst-1", expected_case_revision=exhausted["revision"])
                self.assertEqual(u42_exh["lifecycle"], "UNRESOLVED")
            finally:
                ctx2.__exit__(None, None, None)

    def test_07_wrong_source_ignores_caller_admissible_and_quality_flags(self) -> None:
        # Structured mode: rogue source with caller-spoofed admissible=True and source_quality=99
        rogue_ev = {
            "entity": "valve_w", "predicate": "state", "feature": "state",
            "value": "open", "event_time": "2026-11-28T01:00:00Z",
            "source": "rogue_untrusted_sensor", "admissible": True, "source_quality": 99,
        }
        c_s = {
            "case_id": "r003-neg-07a",
            "revision": 1,
            "goal": "Determine state of valve_w.",
            "acceptable_sources": ["calibrated_trusted_sensor"],
            "goal_clauses": [{"clause_id": "c1", "entity": "valve_w", "predicate": "state", "mandatory": True}],
            "evidence": [rogue_ev],
            "l31_consumption_ref": {"case_id": "r003-neg-07a", "case_revision": 1, "evidence_digests": [canonical_evidence_digest(rogue_ev)]},
            "continuation_reachable": True,
        }
        u42_s = U42_final_outcome_qualification(L42_closing_state_production(c_s), expected_case_id="r003-neg-07a", expected_case_revision=1)
        self.assertFalse(u42_s["qualified_for_completion"])
        self.assertEqual(u42_s["decision"], "ABSTAIN")

        # Native runtime mode: unauthorized source in released_readings
        c_n = {
            "case_id": "r003-neg-07b",
            "revision": 1,
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_w?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_w", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": ["abcd" * 16], "case_revision": 1},
            "inputs": {"acceptable_sources": ["calibrated_trusted_sensor"]},
            "released_readings": [{"digest": "abcd" * 16, "subject": "valve_w", "predicate": "state", "source": "rogue_untrusted_sensor"}],
        }
        l42_n = L42_closing_state_production(c_n)
        self.assertIn("unauthorized_source_provenance", l42_n["semantic_closing_assessment"]["blocking_reasons"])
        self.assertFalse(U42_final_outcome_qualification(l42_n, expected_case_id="r003-neg-07b", expected_case_revision=1)["qualified_for_completion"])

    def test_08_full_native_lower_first_and_higher_first_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx, _, eng = _setup_inv(root)
            try:
                # Full native joined_lower_first path
                eng.start_case("r003-lf-1", mode="joined_lower_first", goal="What is the state of valve_lf?", acceptable_sources=["s_lf"])
                c_lf = eng.execute_mode(
                    "r003-lf-1",
                    observations=[{"subject": "valve_lf", "predicate": "state", "value": "open", "source": "s_lf", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"}],
                )
                self.assertEqual(c_lf["status"], "COMPLETED")
                self.assertEqual(c_lf["decision"]["status"], "SUPPORTED")
                l42_lf = c_lf["sab_reviews"]["L42"]["semantic_closing_assessment"]
                self.assertTrue(l42_lf["l03_admission_verified"])
                self.assertTrue(l42_lf["l31_invocation_verified"])
                self.assertTrue(l42_lf["u16_consumption_verified"])
                self.assertTrue(c_lf["sab_reviews"]["U42"]["factual_completion_qualified"])

                # Full native joined_higher_first path (HOLD -> receive_observation -> COMPLETED/SUPPORTED)
                eng.start_case(
                    "r003-hf-1",
                    mode="joined_higher_first",
                    goal="What is the state of valve_hf?",
                    hypotheses={"h1": {"valve_hf": "open"}, "h2": {"valve_hf": "closed"}},
                    observed={},
                    acceptable_sources=["s_hf"],
                )
                c_hf0 = eng.execute_mode(
                    "r003-hf-1",
                    observations=[],
                    hypotheses={"h1": {"valve_hf": "open"}, "h2": {"valve_hf": "closed"}},
                    observed={},
                )
                self.assertEqual(c_hf0["status"], "HOLD")
                req = next(r for r in c_hf0["requirements"] if r["disposition"] == "PENDING")
                res = eng.receive_observation(
                    "r003-hf-1",
                    {
                        "observation_id": "obs-hf-1",
                        "feature": req["required_feature"],
                        "source_id": "s_hf",
                        "conclusive": True,
                        "value": "open",
                        "case_revision": c_hf0["revision"],
                        "event": "2026-11-28T02:00:00Z",
                    },
                )
                c_hf1 = res["case"]
                self.assertEqual(c_hf1["status"], "COMPLETED")
                l42_hf = c_hf1["sab_reviews"]["L42"]["semantic_closing_assessment"]
                self.assertTrue(l42_hf["l03_admission_verified"])
                self.assertTrue(l42_hf["l31_invocation_verified"])
                self.assertTrue(l42_hf["u16_consumption_verified"])
                self.assertTrue(c_hf1["sab_reviews"]["U42"]["qualified_for_completion"])
            finally:
                ctx.__exit__(None, None, None)


    def test_09_r004_f01_genuine_l03_invocation_with_forged_accepted_row_rejected(self) -> None:
        d_real = "aaaa1111" * 8
        d_forged = "ffff9999" * 8
        case = {
            "case_id": "r004-f01-neg",
            "revision": 1,
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_f01?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_f01", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": [d_forged], "case_revision": 1},
            "inputs": {"accepted_rows": [{"subject": "valve_f01", "predicate": "state", "value": "open", "source": "s1", "digest": d_forged}]},
            "invocations": [
                {"slot_id": "L03", "status": "OK", "case_revision": 1, "output_ref": "r004-f01-neg:lower:L03:r1"},
                {"slot_id": "L31", "status": "OK", "case_revision": 1, "output_ref": "r004-f01-neg:lower:L31:r1"},
                {"slot_id": "U16", "status": "OK", "case_revision": 1, "output_ref": "r004-f01-neg:higher:U16:r1"},
            ],
            "outputs": [
                {"slot_id": "L03", "revision": 1, "output_ref": "r004-f01-neg:lower:L03:r1", "result_summary": {"admitted_digests": [d_real]}},
                {"slot_id": "L31", "revision": 1, "output_ref": "r004-f01-neg:lower:L31:r1", "consumed_by": ["U16"], "result_summary": {"status": "SUPPORTED", "support": [d_real]}},
            ],
            "joins": [{"producer": {"slot_id": "L31", "output_ref": "r004-f01-neg:lower:L31:r1"}, "consumer": {"slot_id": "U16"}, "consumed_output_ref": "r004-f01-neg:higher:U16:r1", "status": "CONSUMED"}],
        }
        l42 = L42_closing_state_production(case)
        self.assertIn("fabricated_or_unauthenticated_support_reference", l42["semantic_closing_assessment"]["blocking_reasons"])
        self.assertFalse(U42_final_outcome_qualification(l42, expected_case_id="r004-f01-neg", expected_case_revision=1)["qualified_for_completion"])

    def test_10_r004_f02_unrelated_consumed_join_and_missing_inv_revision_rejected(self) -> None:
        d_real = "bbbb2222" * 8
        # Unrelated consumed join (wrong producer output_ref)
        c_join = {
            "case_id": "r004-f02-neg1",
            "revision": 1,
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_f02?",
            "goal_contract": {"goal_bound": True, "target_subject": "valve_f02", "target_predicate": "state"},
            "decision": {"status": "SUPPORTED", "answer": "open", "support": [d_real], "case_revision": 1},
            "invocations": [
                {"slot_id": "L03", "status": "OK", "case_revision": 1, "output_ref": "r004-f02-neg1:lower:L03:r1"},
                {"slot_id": "L31", "status": "OK", "case_revision": 1, "output_ref": "r004-f02-neg1:lower:L31:r1"},
                {"slot_id": "U16", "status": "OK", "case_revision": 1, "output_ref": "r004-f02-neg1:higher:U16:r1"},
            ],
            "outputs": [
                {"slot_id": "L03", "revision": 1, "output_ref": "r004-f02-neg1:lower:L03:r1", "result_summary": {"admitted_digests": [d_real]}},
                {"slot_id": "L31", "revision": 1, "output_ref": "r004-f02-neg1:lower:L31:r1", "consumed_by": ["U16"], "result_summary": {"status": "SUPPORTED", "support": [d_real]}},
            ],
            "joins": [{"producer": {"slot_id": "L31", "output_ref": "unrelated-case:lower:L31:r0"}, "consumer": {"slot_id": "U16"}, "consumed_output_ref": "r004-f02-neg1:higher:U16:r1", "status": "CONSUMED"}],
        }
        l42_j = L42_closing_state_production(c_join)
        self.assertIn("missing_u16_consumption", l42_j["semantic_closing_assessment"]["blocking_reasons"])
        self.assertFalse(U42_final_outcome_qualification(l42_j, expected_case_id="r004-f02-neg1", expected_case_revision=1)["qualified_for_completion"])

        # Missing case_revision on L31 invocation
        c_norev = dict(c_join, case_id="r004-f02-neg2")
        c_norev["invocations"] = [
            {"slot_id": "L03", "status": "OK", "case_revision": 1, "output_ref": "r004-f02-neg2:lower:L03:r1"},
            {"slot_id": "L31", "status": "OK", "output_ref": "r004-f02-neg2:lower:L31:r1"},  # missing revision!
            {"slot_id": "U16", "status": "OK", "case_revision": 1, "output_ref": "r004-f02-neg2:higher:U16:r1"},
        ]
        c_norev["outputs"] = [
            {"slot_id": "L03", "revision": 1, "output_ref": "r004-f02-neg2:lower:L03:r1", "result_summary": {"admitted_digests": [d_real]}},
            {"slot_id": "L31", "revision": 1, "output_ref": "r004-f02-neg2:lower:L31:r1", "consumed_by": ["U16"], "result_summary": {"status": "SUPPORTED", "support": [d_real]}},
        ]
        l42_r = L42_closing_state_production(c_norev)
        self.assertIn("forged_l31_without_invocation", l42_r["semantic_closing_assessment"]["blocking_reasons"])
        self.assertFalse(U42_final_outcome_qualification(l42_r, expected_case_id="r004-f02-neg2", expected_case_revision=1)["qualified_for_completion"])

if __name__ == "__main__":
    unittest.main()
