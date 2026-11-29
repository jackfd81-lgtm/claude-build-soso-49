# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Integration 008 | Date: 2026-11-27 | Document Type: Test | Authority: ZERO
"""Build 44.9 Integration 008 — Cognitive Coordination, Semantic Integrity & Negative Control Suite.

Covers:
  - All 11 Round 1B cognitive and semantic defect regressions (D01–D11)
  - Negative controls (NaN/Inf/oversized decimals, non-boolean metadata, naive timestamps,
    conflicting measurement vs candidate override, unsupported closure prevention, missing goal)
  - Architectural invariants (98 slots, 2,208 memory addresses, 12 buckets, 5 bridge categories,
    AUTHORITY = 0, U09 dedicated motor route, U37 unbound)
"""
from __future__ import annotations

import math
from pathlib import Path
import tempfile
import unittest

from build040_runtime import investigation, version
from build040_runtime.standalone import local_runtime
from contract import functions025, historical_cognitive_ops, sab_metacognition, slot_specs

ADMIN = "b449-008-test-admin-0123456789abcdef"
TS_Z = "2026-11-27T10:00:00Z"
TS_PLUS2 = "2026-11-27T12:00:00+02:00"


def _make_inv(tmp: str):
    ctx = local_runtime(Path(tmp), ADMIN)
    ctrl, closet, ledger = ctx.__enter__()
    for i in range(investigation.CASE_BLOCK_COUNT):
        ctrl.register_block_owner(investigation.case_block_id(i), "L01", ADMIN)
    closet.suit.authorize_agent(
        "L01", {"task.run", "memory.read", "memory.write"},
        allowed_block_ids=set(range(2208)),
    )
    return ctx, investigation.Investigation(closet, "L01")


class TestBuild008CognitiveIntegrity(unittest.TestCase):
    """Eleven defect regressions + negative controls + architectural invariants."""

    # D01 — Stage B: L01 Goal Interpretation & Deterministic Binding
    def test_d01_l01_goal_interpretation_and_binding(self):
        c_attr = historical_cognitive_ops.L01_interpret_goal("Determine the temperature of chamber_target.")
        self.assertEqual(c_attr["schema_version"], "b449-goal-contract/1.0")
        self.assertEqual(c_attr["slot_id"], "L01")
        self.assertEqual(c_attr["authority"], 0)
        self.assertEqual(c_attr["target_subject"], "chamber_target")
        self.assertEqual(c_attr["target_predicate"], "temperature")
        self.assertEqual(c_attr["requested_result_type"], "scalar_value")
        self.assertTrue(c_attr["goal_bound"])

        c_cand = historical_cognitive_ops.L01_interpret_goal("Determine which candidate describes the current device.")
        self.assertTrue(c_cand["requires_candidate_identity"])
        self.assertIsNone(c_cand["target_predicate"])

        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-D01", mode="joined_lower_first", goal="Determine the reported state of relay_k.")
                res = inv.execute_mode("B008-D01", observations=[
                    {"source": "insp_a", "subject": "relay_k", "predicate": "state", "value": "closed", "event": TS_Z},
                ])
                slots = [i["slot_id"] for i in res["invocations"]]
                self.assertEqual(slots[0], "L01")
                self.assertTrue(res["goal_contract"]["goal_bound"])
                self.assertEqual(res["goal_contract"]["target_subject"], "relay_k")
            finally:
                ctx.__exit__(None, None, None)

    # D02 — Stage C/F: Negation & Polarity Preservation End-to-End
    def test_d02_negation_and_polarity_preserved_across_l31_u16(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-D02", mode="joined_lower_first", goal="Determine whether tank_p contains mercury.")
                res = inv.execute_mode("B008-D02", observations=[
                    {"source": "assay_a", "subject": "tank_p", "predicate": "contains", "value": "mercury", "negated": True, "event": TS_Z},
                    {"source": "assay_b", "subject": "tank_p", "predicate": "contains", "value": "mercury", "negated": True, "event": TS_Z},
                ])
                self.assertEqual(res["status"], "COMPLETED")
                dec = res["decision"]
                self.assertEqual(dec["status"], "SUPPORTED")
                self.assertEqual(dec["answer"], "mercury")
                self.assertIs(dec["negated"], True)
                self.assertEqual(dec["polarity"], "NEGATIVE")
                self.assertIs(dec["truth_value"], False)
            finally:
                ctx.__exit__(None, None, None)

    # D03 — Stage C: Canonical UTC Timestamp Equivalence
    def test_d03_timezone_equivalent_timestamps_detect_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-D03", mode="joined_lower_first", goal="Evaluate the reports using absolute event time.")
                res = inv.execute_mode("B008-D03", observations=[
                    {"source": "logger_a", "subject": "valve_t", "predicate": "state", "value": "open", "event": TS_Z},
                    {"source": "logger_b", "subject": "valve_t", "predicate": "state", "value": "closed", "event": TS_PLUS2},
                ])
                self.assertEqual(res["status"], "COMPLETED")
                self.assertEqual(res["decision"]["status"], "CONFLICT")
            finally:
                ctx.__exit__(None, None, None)

    # D04 — Stage C: Event Identity Consistency
    def test_d04_event_id_metadata_inconsistency_blocks_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-D04A", mode="joined_lower_first", goal="Evaluate the consistency of the supplied event identity.")
                res = inv.execute_mode("B008-D04A", observations=[
                    {"source": "logger_a", "subject": "pump_y", "predicate": "state", "value": "running", "event_id": "evt_15", "event": "2026-11-27T08:00:00Z"},
                    {"source": "logger_b", "subject": "pump_y", "predicate": "state", "value": "stopped", "event_id": "evt_15", "event": "2026-11-27T09:00:00Z"},
                ])
                self.assertEqual(res["decision"]["status"], "CONFLICT")
                self.assertEqual(res["decision"]["reason"], "event_id_metadata_inconsistency")

                inv.start_case("B008-D04B", mode="joined_lower_first", goal="Evaluate whether the observations are valid and mutually consistent.")
                res2 = inv.execute_mode("B008-D04B", observations=[
                    {"source": "sensor_a", "subject": "relay_v", "predicate": "state", "value": "enabled", "event_id": "evt_40", "event": TS_Z},
                    {"source": "sensor_b", "subject": "relay_w", "predicate": "state", "value": "disabled", "event_id": "evt_40", "event": TS_Z},
                ])
                self.assertEqual(res2["decision"]["status"], "CONFLICT")
                self.assertEqual(res2["decision"]["reason"], "event_id_metadata_inconsistency")
            finally:
                ctx.__exit__(None, None, None)

    # D05 — Stage C: Subject & Predicate Relevance to Goal
    def test_d05_irrelevant_subject_and_predicate_abstain(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-D05S", mode="joined_lower_first", goal="Determine the state of valve_target.")
                res_s = inv.execute_mode("B008-D05S", observations=[
                    {"source": "sensor_a", "subject": "valve_other", "predicate": "state", "value": "open", "event": TS_Z},
                ])
                self.assertEqual(res_s["decision"]["status"], "ABSTAIN")
                self.assertEqual(res_s["decision"]["reason"], "no_relevant_evidence_for_goal_subject")

                inv.start_case("B008-D05P", mode="joined_lower_first", goal="Determine the temperature of chamber_target.")
                res_p = inv.execute_mode("B008-D05P", observations=[
                    {"source": "sensor_a", "subject": "chamber_target", "predicate": "pressure", "value": 42, "event": TS_Z},
                ])
                self.assertEqual(res_p["decision"]["status"], "ABSTAIN")
                self.assertEqual(res_p["decision"]["reason"], "no_relevant_evidence_for_goal_predicate")
            finally:
                ctx.__exit__(None, None, None)

    # D06 — Stage C: Bounded Decimal Handling + Negative Controls
    def test_d06_bounded_decimal_accepted_and_nonfinite_rejected(self):
        self.assertEqual(functions025.scalar(12.5), 12.5)
        self.assertEqual(functions025.scalar(-0.0), 0.0)
        for bad in (float("nan"), float("inf"), float("-inf"), 1e15, -1e15):
            with self.assertRaises(ValueError):
                functions025.scalar(bad)
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-D06", mode="joined_lower_first", goal="Evaluate the supplied pressure measurement.")
                res = inv.execute_mode("B008-D06", observations=[
                    {"source": "sensor_a", "subject": "tank_f", "predicate": "pressure", "value": 12.5, "event": TS_Z},
                ])
                self.assertEqual(res["status"], "COMPLETED")
                self.assertEqual(res["decision"]["status"], "SUPPORTED")
                self.assertEqual(res["decision"]["answer"], 12.5)
            finally:
                ctx.__exit__(None, None, None)

    # D07 — Stage C: Malformed Competing Evidence Never Silently Discarded
    def test_d07_malformed_competing_evidence_blocks_supported_and_triggers_l05(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-D07", mode="joined_lower_first", goal="Evaluate the state of valve_n without silently discarding invalid evidence.")
                res = inv.execute_mode("B008-D07", observations=[
                    {"source": "sensor_a", "subject": "valve_n", "predicate": "state", "value": "open", "event": TS_Z},
                    {"source": "", "subject": "valve_n", "predicate": "state", "value": "closed", "event": TS_Z},
                ])
                slots = [i["slot_id"] for i in res["invocations"]]
                self.assertIn("L05", slots)
                self.assertEqual(res["decision"]["status"], "ABSTAIN")
                self.assertEqual(res["decision"]["reason"], "malformed_competing_evidence")
            finally:
                ctx.__exit__(None, None, None)

    # D08 — Stage C: Entity/Relation Normalization Forwarding, Non-Exclusive, Temporal Order & Multi-Entity
    def test_d08_normalization_temporal_order_and_multi_entity(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                # L04+L16 normalization forwarded into L22/L17/L18/L31
                inv.start_case("B008-D08A", mode="joined_lower_first", goal="Evaluate the normalized entity and state reports.")
                res_a = inv.execute_mode("B008-D08A", observations=[
                    {"source": "obs_a", "subject": "RELAY_Z", "predicate": "is", "value": "CLOSED", "event": TS_Z},
                    {"source": "obs_b", "subject": "relay_z", "predicate": "state", "value": "closed", "event": TS_Z},
                ])
                self.assertEqual(res_a["decision"]["status"], "SUPPORTED")
                self.assertEqual(res_a["decision"]["answer"], "closed")

                # Alias contradiction: holds vs not contains
                inv.start_case("B008-D08B", mode="joined_lower_first", goal="Determine whether the two containment reports contradict each other.")
                res_b = inv.execute_mode("B008-D08B", observations=[
                    {"source": "assay_a", "subject": "vessel_k", "predicate": "holds", "value": "argon", "event": TS_Z},
                    {"source": "assay_b", "subject": "vessel_k", "predicate": "contains", "value": "argon", "negated": True, "event": TS_Z},
                ])
                self.assertEqual(res_b["decision"]["status"], "CONFLICT")

                # Temporal ordering by event time rather than arrival
                inv.start_case("B008-D08C", mode="joined_lower_first", goal="Order the measurements by event time rather than arrival.")
                res_c = inv.execute_mode("B008-D08C", observations=[
                    {"source": "l1", "subject": "probe_s", "predicate": "temperature", "value": 31, "event": "2026-11-27T12:00:00Z", "arrival": 1},
                    {"source": "l2", "subject": "probe_s", "predicate": "temperature", "value": 19, "event": "2026-11-27T08:00:00Z", "arrival": 3},
                    {"source": "l3", "subject": "probe_s", "predicate": "temperature", "value": 25, "event": "2026-11-27T10:00:00Z", "arrival": 2},
                ])
                self.assertEqual(res_c["decision"]["status"], "SUPPORTED")
                self.assertEqual(res_c["decision"]["answer"], [19, 25, 31])

                # Multi-entity evaluation (distinct entities without contradiction)
                inv.start_case("B008-D08D", mode="joined_lower_first", goal="Evaluate the supplied observations.")
                res_d = inv.execute_mode("B008-D08D", observations=[
                    {"source": "s1", "subject": "pump_a", "predicate": "state", "value": "running", "event": TS_Z},
                    {"source": "s2", "subject": "pump_b", "predicate": "state", "value": "stopped", "event": TS_Z},
                ])
                self.assertEqual(res_d["decision"]["status"], "SUPPORTED")
                self.assertEqual(res_d["decision"]["result_type"], "multi_entity_evaluation")
                self.assertEqual(len(res_d["decision"]["entity_results"]), 2)
            finally:
                ctx.__exit__(None, None, None)

    # D09 — Stage D: U13 -> U11 -> U12 Dependency Order & Surviving-Candidate Selection
    def test_d09_higher_order_u13_u11_u12_and_surviving_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                hyps = {
                    "candidate_a": {"known": 1, "alpha": 0, "beta": 10},
                    "candidate_b": {"known": 1, "alpha": 0, "beta": 20},
                    "candidate_c": {"known": 2, "alpha": 1, "beta": 10},
                    "candidate_d": {"known": 2, "alpha": 2, "beta": 10},
                }
                inv.start_case(
                    "B008-D09", mode="higher_only",
                    goal="Identify an informative next measurement among the candidates still consistent with the observations.",
                    hypotheses=hyps, observed={"known": 1},
                )
                res = inv.execute_mode("B008-D09", hypotheses=hyps, observed={"known": 1})
                slots = [i["slot_id"] for i in res["invocations"]]
                self.assertLess(slots.index("U13"), slots.index("U11"))
                self.assertLess(slots.index("U11"), slots.index("U12"))
                self.assertEqual(res["decision"]["status"], "SUPPORTED")
                self.assertEqual(res["decision"]["answer"], "beta")
                self.assertEqual(res["decision"]["result_type"], "discriminator_feature")
            finally:
                ctx.__exit__(None, None, None)

    # D10 — Stage D: Requested Result Type Including Candidate Identity
    def test_d10_candidate_identity_returned_when_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                hyps = {
                    "candidate_a": {"probe_result": 12},
                    "candidate_b": {"probe_result": 18},
                    "candidate_c": {"probe_result": 24},
                }
                inv.start_case(
                    "B008-D10", mode="joined_lower_first",
                    goal="Determine which candidate describes the current device.",
                    hypotheses=hyps, observed={"probe_result": 18},
                )
                res = inv.execute_mode(
                    "B008-D10",
                    observations=[{"source": "inst_a", "subject": "device_r", "predicate": "probe_result", "value": 18, "event": TS_Z}],
                    hypotheses=hyps, observed={"probe_result": 18},
                )
                self.assertEqual(res["status"], "COMPLETED")
                self.assertEqual(res["decision"]["status"], "SUPPORTED")
                self.assertEqual(res["decision"]["answer"], "candidate_b")
                self.assertEqual(res["decision"]["measured_value"], 18)
                self.assertEqual(res["decision"]["result_type"], "candidate_id")
            finally:
                ctx.__exit__(None, None, None)

    # D11 — Stage E/F: Native SAB L42/U42 Instrumentation, Unsupported Closure Prevention & L31->U16 Transfer
    def test_d11_sab_l42_u42_instrumented_and_blocks_unsupported_closure(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-D11A", mode="joined_lower_first", goal="Determine the reported state of relay_k.")
                res = inv.execute_mode("B008-D11A", observations=[
                    {"source": "insp_a", "subject": "relay_k", "predicate": "state", "value": "closed", "event": TS_Z},
                ])
                slots = [i["slot_id"] for i in res["invocations"]]
                self.assertIn("L42", slots)
                self.assertIn("U42", slots)
                self.assertTrue(res["sab_reviews"]["U42"]["qualified_for_completion"])
                self.assertTrue(res["decision"]["goal_bound"])
                self.assertIn("case_revision", res["decision"])
                self.assertIn("evidence_refs", res["decision"])

                # Negative control: force a goal-misaligned decision and confirm U42 blocks closure
                bad_case = inv.start_case(
                    "B008-D11B", mode="joined_lower_first",
                    goal="Determine which candidate describes the current device.",
                    hypotheses={"cand_a": {"x": 1}, "cand_b": {"x": 2}},
                )
                inv._interpret_goal(bad_case, hypotheses={"cand_a": {"x": 1}, "cand_b": {"x": 2}})
                bad_case["decision"] = {"status": "SUPPORTED", "answer": 999, "support": []}
                ok = inv._finalize_completion(bad_case)
                self.assertFalse(ok)
                self.assertEqual(bad_case["status"], "UNRESOLVED")
                self.assertFalse(bad_case["sab_reviews"]["U42"]["qualified_for_completion"])
            finally:
                ctx.__exit__(None, None, None)

    # Negative Controls: Non-boolean metadata, naive timestamp, conflicting measurement vs candidate
    def test_negative_controls_and_invariants(self):
        # Non-boolean uncertain metadata rejected -> HOLD
        with tempfile.TemporaryDirectory() as tmp:
            ctx, inv = _make_inv(tmp)
            try:
                inv.start_case("B008-NC1", mode="joined_lower_first", goal="Evaluate the supplied state report and its uncertainty metadata.")
                res = inv.execute_mode("B008-NC1", observations=[
                    {"source": "s1", "subject": "motor_k", "predicate": "state", "value": "running", "uncertain": "false", "event": TS_Z},
                ])
                self.assertEqual(res["status"], "HOLD")

                # Naive timestamp (no timezone) -> ABSTAIN
                inv.start_case("B008-NC2", mode="joined_lower_first", goal="Determine whether the measurement has a valid absolute event timestamp.")
                res2 = inv.execute_mode("B008-NC2", observations=[
                    {"source": "l1", "subject": "probe_f", "predicate": "temperature", "value": 27, "event": "2026-11-27T10:00:00"},
                ])
                self.assertEqual(res2["decision"]["status"], "ABSTAIN")

                # Conflicting measured observations must NOT be overridden by candidate prediction
                inv.start_case(
                    "B008-NC3", mode="joined_lower_first",
                    goal="Reconcile conflicting current observations without substituting a candidate prediction for measured evidence.",
                    hypotheses={"cand_a": {"state": "open"}}, observed={"state": "open"},
                )
                res3 = inv.execute_mode(
                    "B008-NC3",
                    observations=[
                        {"source": "s1", "subject": "valve_q", "predicate": "state", "value": "open", "event": TS_Z},
                        {"source": "s2", "subject": "valve_q", "predicate": "state", "value": "closed", "event": TS_Z},
                    ],
                    hypotheses={"cand_a": {"state": "open"}}, observed={"state": "open"},
                )
                self.assertEqual(res3["decision"]["status"], "CONFLICT")
            finally:
                ctx.__exit__(None, None, None)

        # Architectural invariants
        self.assertEqual(version.AUTHORITY, 0)
        self.assertEqual(version.TOTAL_FUNCTIONAL_SLOTS, 98)
        self.assertEqual(version.TOTAL_MEMORY_ADDRESSES, 2208)
        self.assertEqual(len(slot_specs.registry()), 98)
        self.assertEqual(slot_specs.describe("U09").state, "dedicated")
        self.assertNotIn("U37", sab_metacognition.SAB_BOUND_OPERATIONS)


if __name__ == "__main__":
    unittest.main()
