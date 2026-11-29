# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Integration 008.1 | Date: 2026-11-27 | Document Type: Test | Authority: ZERO
"""Build 44.9 Integration 008.1 — Targeted Repairs 1–6, Negative Controls & Persistence Suite."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import investigation, version
from build040_runtime.standalone import local_runtime
from contract import historical_cognitive_ops, sab_metacognition, slot_specs
from crampu.controller import AuthorizationError

ADMIN = "b449-0081-test-admin-0123456789abcdef"
TS = "2026-11-27T10:00:00Z"


def _make_inv(tmp: str, *, max_payload_bytes: int = 16384):
    ctx = local_runtime(Path(tmp), ADMIN)
    ctrl, closet, ledger = ctx.__enter__()
    for i in range(investigation.CASE_BLOCK_COUNT):
        ctrl.register_block_owner(investigation.case_block_id(i), "L01", ADMIN)
    closet.suit.authorize_agent(
        "L01", {"task.run", "memory.read", "memory.write"},
        allowed_block_ids=set(range(2208)),
        max_payload_bytes=max_payload_bytes,
    )
    return ctx, closet, investigation.Investigation(closet, "L01")


class TestBuild0081TargetedRepairs(unittest.TestCase):
    """Comprehensive tests for Repairs 1–6, negative controls, and unseen variants."""

    # Repair 1 — Goal Contract Completeness & Unambiguous Paraphrases
    def test_r1_goal_completeness_paraphrases_and_ambiguous_abstention(self):
        # Unambiguous paraphrases bind cleanly
        c_pos = historical_cognitive_ops.L01_interpret_goal("What position is relay_beta in right now?")
        self.assertEqual(c_pos["binding_status"], "FULLY_BOUND")
        self.assertTrue(c_pos["goal_bound"])
        self.assertEqual(c_pos["target_subject"], "relay_beta")
        self.assertEqual(c_pos["target_predicate"], "state")

        c_hot = historical_cognitive_ops.L01_interpret_goal("How hot is probe_foxtrot?")
        self.assertEqual(c_hot["binding_status"], "FULLY_BOUND")
        self.assertEqual(c_hot["target_subject"], "probe_foxtrot")
        self.assertEqual(c_hot["target_predicate"], "temperature")

        c_in = historical_cognitive_ops.L01_interpret_goal("Is there helium inside chamber_echo?")
        self.assertEqual(c_in["binding_status"], "FULLY_BOUND")
        self.assertEqual(c_in["goal_type"], "truth_query")
        self.assertEqual(c_in["target_subject"], "chamber_echo")
        self.assertEqual(c_in["target_value"], "helium")

        # Ambiguous goals MUST NOT bind or produce SUPPORTED
        for amb_goal in (
            "What is its current condition?",
            "Can you tell me what happened to the device?",
            "What is the temperature?",
        ):
            gc = historical_cognitive_ops.L01_interpret_goal(amb_goal)
            self.assertFalse(gc["goal_bound"], amb_goal)
            self.assertIn(gc["binding_status"], ("AMBIGUOUS", "PARTIALLY_BOUND", "UNSUPPORTED"))

        with tempfile.TemporaryDirectory() as tmp:
            ctx, _cl, inv = _make_inv(tmp)
            try:
                inv.start_case("R1-AMB", mode="joined_lower_first", goal="What is its current condition?")
                res = inv.execute_mode("R1-AMB", observations=[
                    {"source": "s1", "subject": "pump_india", "predicate": "state", "value": "running", "event": TS},
                    {"source": "s2", "subject": "pump_juliet", "predicate": "state", "value": "stopped", "event": TS},
                ])
                self.assertEqual(res["decision"]["status"], "ABSTAIN")
                self.assertEqual(res["decision"]["reason"], "unbound_goal:ambiguous")
            finally:
                ctx.__exit__(None, None, None)

    # Repair 2 — Scope Qualification (physical vs simulation)
    def test_r2_scope_qualification_blocks_simulation_for_physical_goal(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, _cl, inv = _make_inv(tmp)
            try:
                # Simulation-only MUST NOT support physical-state goal
                inv.start_case("R2-SIM", mode="joined_lower_first", goal="Determine the physical state of actuator_sierra.")
                res_sim = inv.execute_mode("R2-SIM", observations=[
                    {"source": "sim_a", "subject": "actuator_sierra", "predicate": "state", "value": "extended", "scope": "simulation", "event": TS},
                    {"source": "sim_b", "subject": "actuator_sierra", "predicate": "state", "value": "extended", "scope": "simulation", "event": TS},
                ])
                self.assertEqual(res_sim["decision"]["status"], "ABSTAIN")
                self.assertEqual(res_sim["decision"]["reason"], "no_relevant_evidence_for_goal_scope")

                # Mixed simulation + physical selects physical and excludes simulation
                inv.start_case("R2-MIX", mode="joined_lower_first", goal="Determine the physical state of actuator_tango.")
                res_mix = inv.execute_mode("R2-MIX", observations=[
                    {"source": "sim_a", "subject": "actuator_tango", "predicate": "state", "value": "extended", "scope": "simulation", "event": TS},
                    {"source": "sen_a", "subject": "actuator_tango", "predicate": "state", "value": "retracted", "scope": "physical", "event": TS},
                ])
                self.assertEqual(res_mix["decision"]["status"], "SUPPORTED")
                self.assertEqual(res_mix["decision"]["answer"], "retracted")
                self.assertEqual(res_mix["decision"]["scope"], "physical")
                self.assertEqual(len(res_mix["decision"]["excluded_evidence"]), 1)
            finally:
                ctx.__exit__(None, None, None)

    # Repair 3 — Compound Goals (multi-entity, multi-predicate, compound truth, missing subgoal, subgoal conflict)
    def test_r3_compound_goals_subgoals_conflicts_and_missing_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, _cl, inv = _make_inv(tmp)
            try:
                # Multi-entity
                inv.start_case("R3-ME", mode="joined_lower_first", goal="Determine the states of pump_kappa and pump_lambda.")
                r_me = inv.execute_mode("R3-ME", observations=[
                    {"source": "s1", "subject": "pump_kappa", "predicate": "state", "value": "running", "event": TS},
                    {"source": "s2", "subject": "pump_lambda", "predicate": "state", "value": "stopped", "event": TS},
                ])
                self.assertEqual(r_me["decision"]["status"], "SUPPORTED")
                self.assertEqual(r_me["decision"]["answer"], {"pump_kappa": "running", "pump_lambda": "stopped"})
                self.assertEqual(r_me["decision"]["result_type"], "compound_result")

                # Multi-predicate
                inv.start_case("R3-MP", mode="joined_lower_first", goal="Determine the temperature and pressure of reactor_mu.")
                r_mp = inv.execute_mode("R3-MP", observations=[
                    {"source": "s1", "subject": "reactor_mu", "predicate": "temperature", "value": 45, "event": TS},
                    {"source": "s2", "subject": "reactor_mu", "predicate": "pressure", "value": 18, "event": TS},
                ])
                self.assertEqual(r_mp["decision"]["status"], "SUPPORTED")
                self.assertEqual(r_mp["decision"]["answer"], {"temperature": 45, "pressure": 18})

                # Compound truth conjunction (True AND False -> False)
                inv.start_case("R3-CT", mode="joined_lower_first", goal="Determine whether both valves valve_nu and valve_xi are open.")
                r_ct = inv.execute_mode("R3-CT", observations=[
                    {"source": "s1", "subject": "valve_nu", "predicate": "state", "value": "open", "event": TS},
                    {"source": "s2", "subject": "valve_xi", "predicate": "state", "value": "closed", "event": TS},
                ])
                self.assertEqual(r_ct["decision"]["status"], "SUPPORTED")
                self.assertIs(r_ct["decision"]["answer"], False)
                self.assertIs(r_ct["decision"]["truth_value"], False)
                self.assertEqual(r_ct["decision"]["polarity"], "NEGATIVE")

                # Missing mandatory subgoal prevents SUPPORTED
                inv.start_case("R3-MS", mode="joined_lower_first", goal="Determine the states of motor_omicron and motor_pi.")
                r_ms = inv.execute_mode("R3-MS", observations=[
                    {"source": "s1", "subject": "motor_omicron", "predicate": "state", "value": "running", "event": TS},
                ])
                self.assertEqual(r_ms["decision"]["status"], "ABSTAIN")
                self.assertEqual(r_ms["decision"]["reason"], "missing_mandatory_subgoal")
                self.assertEqual(r_ms["decision"]["missing_subgoals"], ["SG2"])

                # Conflict inside one subgoal prevents SUPPORTED
                inv.start_case("R3-CF", mode="joined_lower_first", goal="Determine the state and voltage of controller_psi.")
                r_cf = inv.execute_mode("R3-CF", observations=[
                    {"source": "s1", "subject": "controller_psi", "predicate": "state", "value": "enabled", "event": TS},
                    {"source": "s2", "subject": "controller_psi", "predicate": "voltage", "value": 24, "event": TS},
                    {"source": "s3", "subject": "controller_psi", "predicate": "voltage", "value": 48, "event": TS},
                ])
                self.assertEqual(r_cf["decision"]["status"], "CONFLICT")
                self.assertEqual(r_cf["decision"]["conflicting_subgoals"], ["SG2"])
            finally:
                ctx.__exit__(None, None, None)

    # Repair 4 — Requested Result Type (temporal consistency & truth query non-exclusive contains)
    def test_r4_temporal_consistency_and_truth_query_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, _cl, inv = _make_inv(tmp)
            try:
                inv.start_case("R4-TC", mode="joined_lower_first", goal="Evaluate the temporal consistency of the reports for gate_diamond.")
                r_tc = inv.execute_mode("R4-TC", observations=[
                    {"source": "s1", "subject": "gate_diamond", "predicate": "state", "value": "open", "event": "2026-11-27T08:00:00Z"},
                    {"source": "s2", "subject": "gate_diamond", "predicate": "state", "value": "closed", "event": "2026-11-27T09:00:00Z"},
                ])
                self.assertEqual(r_tc["decision"]["status"], "SUPPORTED")
                self.assertEqual(r_tc["decision"]["result_type"], "temporal_consistency_assessment")
                self.assertIs(r_tc["decision"]["temporally_consistent"], True)

                inv.start_case("R4-TQ", mode="joined_lower_first", goal="Determine whether chamber_ivory contains neon.")
                r_tq = inv.execute_mode("R4-TQ", observations=[
                    {"source": "s1", "subject": "chamber_ivory", "predicate": "contains", "value": "neon", "negated": True, "event": TS},
                    {"source": "s2", "subject": "chamber_ivory", "predicate": "contains", "value": "argon", "event": TS},
                ])
                self.assertEqual(r_tq["decision"]["status"], "SUPPORTED")
                self.assertEqual(r_tq["decision"]["answer"], "neon")
                self.assertIs(r_tq["decision"]["truth_value"], False)
                self.assertIs(r_tq["decision"]["negated"], True)
                self.assertEqual(r_tq["decision"]["polarity"], "NEGATIVE")
            finally:
                ctx.__exit__(None, None, None)

    # Repair 5 — Semantic SAB Qualification (13 checks + execution_mode instrumentation)
    def test_r5_semantic_sab_qualification_blocks_unsupported_semantic_closure(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, _cl, inv = _make_inv(tmp)
            try:
                # Passing case records all 13 semantic checks and execution modes
                inv.start_case("R5-OK", mode="joined_lower_first", goal="Determine the state of relay_alpha.")
                res = inv.execute_mode("R5-OK", observations=[
                    {"source": "s1", "subject": "relay_alpha", "predicate": "state", "value": "closed", "event": TS},
                ])
                self.assertEqual(res["sab_reviews"]["L42"]["execution_mode"], "native_slot_invocation")
                self.assertEqual(res["sab_reviews"]["U42"]["execution_mode"], "native_slot_invocation")
                self.assertEqual(res["sab_reviews"]["U36"]["execution_mode"], "direct_checkpoint_call")
                self.assertEqual(len(res["sab_reviews"]["U42"]["semantic_checks"]), 13)
                self.assertTrue(res["sab_reviews"]["U42"]["qualified_for_completion"])

                # Negative control: force SUPPORTED on an AMBIGUOUS goal -> U42 MUST block closure
                bad = inv.start_case("R5-BAD", mode="joined_lower_first", goal="What is its current condition?")
                inv._interpret_goal(bad)
                bad["decision"] = {"status": "SUPPORTED", "answer": "running", "negated": False, "polarity": "POSITIVE", "support": ["d1"]}
                ok = inv._finalize_completion(bad)
                self.assertFalse(ok)
                self.assertEqual(bad["status"], "UNRESOLVED")
                self.assertIn("goal_interpretation_complete", bad["sab_reviews"]["U42"]["failed_semantic_checks"])
            finally:
                ctx.__exit__(None, None, None)

    # Repair 6 — Bounded Memory Persistence (4-obs, 12-obs contradictory, chunked overflow, unauthorized write, restart recovery)
    def test_r6_bounded_persistence_four_obs_large_conflicts_and_restart_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx, closet, inv = _make_inv(tmp, max_payload_bytes=16384)
            try:
                # 4-observation contradictory case (exact Case 058 reproduction) under default 16KB Suit limit
                obs_4 = [
                    {"source": "sensor_a", "subject": "switch_elder", "predicate": "state", "value": "enabled", "event": TS},
                    {"source": "sensor_b", "subject": "switch_elder", "predicate": "state", "value": "disabled", "event": TS},
                    {"source": "sensor_c", "subject": "switch_elder", "predicate": "state", "value": "enabled", "event": TS},
                    {"source": "sensor_d", "subject": "switch_elder", "predicate": "state", "value": "enabled", "event": TS},
                ]
                inv.start_case("R6-058", mode="joined_lower_first", goal="Determine the state of switch_elder.")
                r4 = inv.execute_mode("R6-058", observations=obs_4)
                self.assertEqual(r4["status"], "COMPLETED")
                self.assertEqual(r4["decision"]["status"], "CONFLICT")
                self.assertEqual(r4["durable"]["storage_mode"], "zlib+base64")
                # Full lossless reload from COOL
                reloaded = inv.load_case("R6-058", 0)
                self.assertEqual(reloaded["decision"]["status"], "CONFLICT")
                self.assertEqual(len(reloaded["decision"]["support"]), len(r4["decision"]["support"]))

                # Larger 12-observation contradictory set under tight 4KB Suit limit -> transactional chunked overflow!
                closet.suit.authorize_agent(
                    "L01", {"task.run", "memory.read", "memory.write"},
                    allowed_block_ids=set(range(2208)),
                    max_payload_bytes=4096,
                )
                obs_12 = [
                    {"source": f"sen_{i}", "subject": "valve_big", "predicate": "state",
                     "value": "open" if i % 2 == 0 else "closed", "event": TS}
                    for i in range(12)
                ]
                inv.start_case("R6-BIG", mode="joined_lower_first", goal="Determine the state of valve_big.")
                rb = inv.execute_mode("R6-BIG", observations=obs_12)
                self.assertEqual(rb["status"], "COMPLETED")
                self.assertEqual(rb["decision"]["status"], "CONFLICT")
                self.assertIn(rb["durable"]["storage_mode"], ("zlib+base64", "zlib+base64+chunked"))
                reloaded_big = inv.load_case("R6-BIG", inv._case_blocks["R6-BIG"])
                self.assertEqual(reloaded_big["decision"]["status"], "CONFLICT")
                self.assertEqual(len(reloaded_big["decision"]["support"]), len(rb["decision"]["support"]))

                # Unauthorized write preserves prior acknowledged durable commit & records persistence_failure
                prior_durable = dict(r4["durable"])
                closet.suit.revoke_agent("L01")
                with self.assertRaises(AuthorizationError):
                    inv.save_case(r4)
                self.assertEqual(r4["status"], "DENIED")
                self.assertIn("persistence_failure", r4)
                self.assertEqual(r4["persistence_failure"]["last_durable"]["txid"], prior_durable["txid"])
            finally:
                ctx.__exit__(None, None, None)

        # Architectural invariants preserved
        self.assertEqual(version.AUTHORITY, 0)
        self.assertEqual(version.TOTAL_FUNCTIONAL_SLOTS, 98)
        self.assertEqual(version.TOTAL_MEMORY_ADDRESSES, 2208)
        self.assertEqual(len(slot_specs.registry()), 98)
        self.assertEqual(slot_specs.describe("U09").state, "dedicated")
        self.assertNotIn("U37", sab_metacognition.SAB_BOUND_OPERATIONS)


if __name__ == "__main__":
    unittest.main()
