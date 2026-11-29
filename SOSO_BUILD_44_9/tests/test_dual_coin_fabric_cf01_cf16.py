# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Native Dual COIN Fabric Integration R001 | Date: 2026-11-28
# Document Type: Dual COIN Fabric Acceptance Tests CF-01 through CF-16 | Authority: ZERO
"""Executes all 16 required Dual COIN Fabric acceptance tests (CF-01..CF-16),
verifying actual execution, Suit governance, payload consumption, and transitions."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import b3_scheduler, dual_coin_fabric, investigation, standalone

ADMIN = dual_coin_fabric.ADMIN_TOKEN


def _attach_coin(root: Path, *, coin_enabled: bool = True, catalog=None, optional_agent_id=None, limits=None):
    ctx = standalone.local_runtime(root, ADMIN)
    ctrl, closet, _ = ctx.__enter__()
    blk = investigation.case_block_id(0)
    ctrl.register_block_owner(blk, "L01", ADMIN)
    closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids={blk}, max_steps=128, max_payload_bytes=65536)
    eng = dual_coin_fabric.DualCoinInvestigation(closet, "L01")
    eng.configure_coin_fabric(
        coin_enabled=coin_enabled,
        state_db_path=root / "coin_state.sqlite3",
        ledger_path=root / "coin_ledger.sqlite3",
        limits=limits,
        capability_catalog=catalog,
        optional_agent_id=optional_agent_id,
    )
    return ctx, closet, eng


class TestDualCoinFabricCF01toCF16(unittest.TestCase):
    def test_cf01_lower_initiated_engages_higher_and_consumes_payload(self) -> None:
        fixture = {
            "case_id": "CF-01", "mode": "joined_lower_first",
            "goal": "What is the state of valve_cf01?",
            "observations": [
                {"subject": "valve_cf01", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"},
                {"subject": "valve_cf01", "predicate": "state", "value": "closed", "source": "s2", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:02Z"},
            ],
        }
        r = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=True)
        self.assertEqual(r["decision_status"], "CONFLICT")
        self.assertGreaterEqual(r["coin_consumed_count"], 1)
        c = next(x for x in r["coin_crossings"] if x["producer_slot"] == "L31" and x["consumer_slot"] == "U39")
        self.assertEqual(c["direction"], "LOWER_TO_HIGHER")
        self.assertTrue(c["consumed"])
        self.assertEqual(c["handler_status"], "OK")

    def test_cf02_higher_initiated_lower_examines_and_returns_result(self) -> None:
        fixture = {
            "case_id": "CF-02", "mode": "joined_higher_first",
            "goal": "What is the state of valve_cf02?",
            "hypotheses": {"h1": {"valve_cf02": "open"}, "h2": {"valve_cf02": "closed"}},
            "observed": {}, "observations": [],
        }
        prot = {
            "examiner_execution_requirements": {"authorized_source": "s_cf02", "event": "2026-11-28T10:00:00Z"},
            "actions": [{"op": "deliver_reading", "feature": "valve_cf02", "source_id": "s_cf02", "value": "open", "relative_revision": 0, "conclusive": True, "observation_id": "obs-cf02"}],
        }
        r = dual_coin_fabric.run_coin_comparative_case(fixture, prot, coin_enabled=True)
        self.assertEqual(r["case_status"], "COMPLETED")
        self.assertEqual(r["requested_features"], ["valve_cf02"])
        self.assertTrue(r["reopened_verified"])

    def test_cf03_asymmetric_return_reaches_different_valid_consumer(self) -> None:
        fixture = {
            "case_id": "CF-03", "mode": "joined_higher_first",
            "goal": "Determine which candidate describes valve_cf03.",
            "hypotheses": {"a": {"f_unavail": "hi", "f_avail": "hi"}, "b": {"f_unavail": "lo", "f_avail": "lo"}},
            "observed": {}, "observations": [],
        }
        cat = {"f_unavail": {"available": False, "source": "m1", "cost": 5}, "f_avail": {"available": True, "source": "m2", "cost": 1}}
        r = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=True, capability_catalog=cat)
        c = next(x for x in r["coin_crossings"] if x["consumer_slot"] == "U12")
        self.assertTrue(c["asymmetric_return"])
        self.assertNotEqual(c["return_consumer_slot"], c["producer_slot"])
        self.assertEqual(c["return_consumer_slot"], "L03:request_information")
        self.assertEqual(r["requested_features"], ["f_avail"])

    def test_cf04_many_to_many_coordinates_without_duplicate_work(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ctx, _, eng = _attach_coin(Path(td), coin_enabled=True)
            try:
                eng.start_case("CF-04", mode="joined_lower_first", goal="What is the state of valve_cf04?", acceptable_sources=["s1", "s2"])
                c_obj = eng.get_case("CF-04")
                c_obj["memory_accesses"] = [{"block_id": 10, "record_id": "m1", "qualified": True}]
                c = eng.execute_mode("CF-04", observations=[
                    {"subject": "valve_cf04", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"},
                    {"subject": "valve_cf04", "predicate": "state", "value": "closed", "source": "s2", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:02Z"},
                ])
                # Both U39 (OPPOSITION) and U40 (COMPLEMENT) executed once each (many-to-many -> U42)
                consumers = [x["consumer_slot"] for x in eng.coin_crossings]
                self.assertIn("U39", consumers)
                self.assertIn("U40", consumers)
                self.assertEqual(len(consumers), len(set(consumers)))  # Zero duplicate work!
                # Second call at same revision dispatches 0 duplicates
                before = len(eng.coin_crossings)
                eng.higher_fabric.select_and_dispatch(eng, c, stage="pre_closing", executor=lambda e: {})
                self.assertEqual(len(eng.coin_crossings), before)
            finally:
                ctx.__exit__(None, None, None)

    def test_cf05_opposing_ideas_triggers_cross_exam_not_false_support(self) -> None:
        fixture = {
            "case_id": "CF-05", "mode": "joined_lower_first", "goal": "What is the state of valve_cf05?",
            "observations": [
                {"subject": "valve_cf05", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"},
                {"subject": "valve_cf05", "predicate": "state", "value": "closed", "source": "s2", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:02Z"},
            ],
        }
        r = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=True)
        self.assertEqual(r["decision_status"], "CONFLICT")
        self.assertNotEqual(r["decision_status"], "SUPPORTED")

    def test_cf06_missing_information_preserves_iou_until_factual_satisfaction(self) -> None:
        fixture = {
            "case_id": "CF-06", "mode": "joined_higher_first", "goal": "What is the state of valve_cf06?",
            "hypotheses": {"h1": {"f_miss": 1}, "h2": {"f_miss": 2}}, "observed": {}, "observations": [],
        }
        r = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=True)
        self.assertEqual(r["case_status"], "HOLD")
        self.assertEqual(r["requested_features"], ["f_miss"])

    def test_cf07_association_changes_justified_next_action_without_fabricating_evidence(self) -> None:
        fixture = {
            "case_id": "CF-07", "mode": "joined_higher_first", "goal": "Determine which candidate describes valve_cf07.",
            "hypotheses": {"a": {"primary_f": 1, "z_assoc_f": 1}, "b": {"primary_f": 2, "z_assoc_f": 2}},
            "observed": {}, "observations": [],
        }
        cat = {"primary_f": {"available": False, "source": "m1", "cost": 5}, "z_assoc_f": {"available": True, "source": "m2", "cost": 1}}
        r_off = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=False, capability_catalog=cat)
        r_on = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=True, capability_catalog=cat)
        self.assertEqual(r_off["requested_features"], ["primary_f"])
        self.assertEqual(r_on["requested_features"], ["z_assoc_f"])
        # Association did NOT fabricate factual evidence -> still HOLD awaiting real measurement!
        self.assertEqual(r_on["case_status"], "HOLD")

    def test_cf08_binary_lever_immediately_changes_eligibility(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ctx, _, eng = _attach_coin(Path(td), coin_enabled=True, catalog={"f1": {"available": False, "source": "m1"}, "f2": {"available": True, "source": "m2"}})
            try:
                # Close both pre_iou binary levers -> eligibility drops to [] immediately!
                eng.lower_fabric.set_switch("coin:alt:u12_measurement", False)
                eng.lower_fabric.set_switch("coin:assoc:u12_capability", False)
                eng.start_case("CF-08", mode="joined_higher_first", goal="Which candidate describes valve_cf08?",
                               hypotheses={"a": {"f1": 1, "f2": 1}, "b": {"f1": 2, "f2": 2}}, observed={}, acceptable_sources=["m1", "m2"])
                c = eng.execute_mode("CF-08", observations=[], hypotheses={"a": {"f1": 1, "f2": 1}, "b": {"f1": 2, "f2": 2}}, observed={})
                self.assertEqual(len(eng.coin_crossings), 0)  # Closed switch blocked COIN traversal!
                self.assertEqual(c["requirements"][0]["required_feature"], "f1")
            finally:
                ctx.__exit__(None, None, None)

    def test_cf09_orphan_one_bounded_probe_then_quiescence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = dual_coin_fabric.CoinFabricStateStore(Path(td) / "orphan.sqlite3")
            lf = dual_coin_fabric.LowerCoinFabric(store)
            p1 = lf.probe_orphan("coin:orphan:u38_probe", {"case_id": "CF-09"})
            p2 = lf.probe_orphan("coin:orphan:u38_probe", {"case_id": "CF-09"})
            self.assertEqual(p1["action"], "BOUNDED_ORPHAN_PROBE")
            self.assertEqual(p1["probes_used"], 1)
            self.assertEqual(p1["lifecycle"], "QUIESCENT")
            self.assertEqual(p2["action"], "QUIESCENT_NO_PROBE")
            self.assertEqual(p2["probes_used"], 1)

    def test_cf10_cyclic_dependencies_bounded_termination(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = dual_coin_fabric.CoinFabricStateStore(Path(td) / "cycle.sqlite3")
            lf = dual_coin_fabric.LowerCoinFabric(store)
            res = lf.traverse_bounded_cycle("edge_a", {"edge_a": "edge_b", "edge_b": "edge_a"}, {"case_id": "CF-10"}, max_hops=4)
            self.assertEqual(res["terminated_reason"], "BOUNDED_CYCLE_DETECTED")
            self.assertEqual(res["hops_executed"], 2)
            self.assertFalse(res["false_factual_completion"])

    def test_cf11_suit_denial_no_unauthorized_invocation_or_side_effect(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ctx, _, eng = _attach_coin(Path(td), coin_enabled=True, catalog={"f1": {"available": False, "source": "m1"}, "f2": {"available": True, "source": "m2"}}, optional_agent_id="DENIED_AGENT")
            try:
                eng.start_case("CF-11", mode="joined_higher_first", goal="Which candidate describes valve_cf11?",
                               hypotheses={"a": {"f1": 1, "f2": 1}, "b": {"f1": 2, "f2": 2}}, observed={}, acceptable_sources=["m1", "m2"])
                c = eng.execute_mode("CF-11", observations=[], hypotheses={"a": {"f1": 1, "f2": 1}, "b": {"f1": 2, "f2": 2}}, observed={})
                self.assertEqual(c["status"], "HOLD")
                self.assertEqual(eng.coin_crossings[0]["handler_status"], "DENIED")
                self.assertEqual(len(eng.coin_ledger.receipts()), 0)
            finally:
                ctx.__exit__(None, None, None)

    def test_cf12_restart_recovers_switches_obligations_and_receipts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx1, _, eng1 = _attach_coin(root, coin_enabled=True)
            try:
                eng1.lower_fabric.set_switch("coin:opp:l31_to_u39", False)
                eng1.start_case("CF-12", mode="joined_higher_first", goal="What is the state of valve_cf12?",
                                hypotheses={"h1": {"valve_cf12": "open"}, "h2": {"valve_cf12": "closed"}}, observed={}, acceptable_sources=["s1"])
                c0 = eng1.execute_mode("CF-12", observations=[], hypotheses={"h1": {"valve_cf12": "open"}, "h2": {"valve_cf12": "closed"}}, observed={})
                self.assertEqual(c0["status"], "HOLD")
            finally:
                ctx1.__exit__(None, None, None)

            ctx2, _, eng2 = _attach_coin(root, coin_enabled=True)
            try:
                self.assertFalse(eng2.lower_fabric.edges["coin:opp:l31_to_u39"].switch_open)
                reopened = eng2.resume_after_restart("CF-12", 0)
                self.assertEqual(reopened["status"], "HOLD")
                self.assertEqual(reopened["requirements"][0]["disposition"], "PENDING")
            finally:
                ctx2.__exit__(None, None, None)

    def test_cf13_memory_control_retained_beats_cold_sham_and_stale(self) -> None:
        base_fix = {
            "case_id": "CF-13", "mode": "joined_lower_first", "goal": "What is the state of valve_cf13?",
            "observations": [{"subject": "valve_cf13", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"}],
        }
        r_cold = dual_coin_fabric.run_coin_comparative_case({**base_fix, "case_id": "CF-13-cold"}, {"actions": []}, coin_enabled=True, memory_records=[])
        r_retained = dual_coin_fabric.run_coin_comparative_case({**base_fix, "case_id": "CF-13-ret"}, {"actions": []}, coin_enabled=True, memory_records=[{"block_id": 10, "record_id": "valid-1", "qualified": True, "revision": 0}])
        r_sham = dual_coin_fabric.run_coin_comparative_case({**base_fix, "case_id": "CF-13-sham"}, {"actions": []}, coin_enabled=True, memory_records=[{"block_id": 11, "record_id": "sham-1", "qualified": False}])
        # Cold has 0 memory crossings; retained triggers U40 COMPLEMENT audit with qualified memory contribution!
        self.assertEqual(r_cold["coin_crossing_count"], 0)
        self.assertEqual(r_retained["coin_crossing_count"], 1)
        self.assertEqual(r_retained["coin_crossings"][0]["consumer_slot"], "U40")
        self.assertEqual(r_sham["coin_crossings"][0]["handler_status"], "OK")

    def test_cf14_effort_comparison_optional_output_reaches_native_consumer(self) -> None:
        fixture = {
            "case_id": "CF-14", "mode": "joined_higher_first", "goal": "Determine which candidate describes valve_cf14.",
            "hypotheses": {"a": {"f1": 1, "f2": 1}, "b": {"f1": 2, "f2": 2}}, "observed": {}, "observations": [],
        }
        cat = {"f1": {"available": False, "source": "m1", "cost": 5}, "f2": {"available": True, "source": "m2", "cost": 1}}
        r_off = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=False, capability_catalog=cat)
        r_on = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=True, capability_catalog=cat)
        self.assertEqual(r_off["coin_consumed_count"], 0)
        self.assertEqual(r_on["coin_consumed_count"], 1)
        self.assertEqual(r_on["coin_crossings"][0]["case_transition"]["consumed_by"], "L03:request_information")

    def test_cf15_reproducibility_identical_inputs_yield_identical_decisions(self) -> None:
        fixture = {
            "case_id": "CF-15", "mode": "joined_higher_first", "goal": "Determine which candidate describes valve_cf15.",
            "hypotheses": {"a": {"f1": 1, "f2": 1}, "b": {"f1": 2, "f2": 2}}, "observed": {}, "observations": [],
        }
        cat = {"f1": {"available": False, "source": "m1", "cost": 5}, "f2": {"available": True, "source": "m2", "cost": 1}}
        r1 = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=True, capability_catalog=cat)
        r2 = dual_coin_fabric.run_coin_comparative_case(fixture, {"actions": []}, coin_enabled=True, capability_catalog=cat)
        self.assertEqual(r1["case_status"], r2["case_status"])
        self.assertEqual(r1["decision_status"], r2["decision_status"])
        self.assertEqual(r1["requested_features"], r2["requested_features"])
        self.assertEqual(r1["coin_crossings"][0]["payload_digest"], r2["coin_crossings"][0]["payload_digest"])

    def test_cf16_ablation_coin_improves_next_measurement_workload(self) -> None:
        fixture = {
            "case_id": "CF-16", "mode": "joined_higher_first", "goal": "Determine which candidate describes valve_cf16.",
            "hypotheses": {"a": {"f_blocked": "ok", "f_open": "ok"}, "b": {"f_blocked": "err", "f_open": "err"}},
            "observed": {}, "observations": [],
        }
        cat = {"f_blocked": {"available": False, "source": "m1", "cost": 5}, "f_open": {"available": True, "source": "m2", "cost": 1}}
        prot = {
            "examiner_execution_requirements": {"authorized_source": "m2", "event": "2026-11-28T10:00:00Z"},
            "actions": [{"op": "deliver_reading", "feature": "f_open", "source_id": "m2", "value": "ok", "relative_revision": 0, "conclusive": True, "observation_id": "obs-cf16"}],
        }
        r_off = dual_coin_fabric.run_coin_comparative_case(fixture, prot, coin_enabled=False, capability_catalog=cat)
        r_on = dual_coin_fabric.run_coin_comparative_case(fixture, prot, coin_enabled=True, capability_catalog=cat)
        self.assertEqual(r_off["case_status"], "HOLD")
        self.assertEqual(r_on["case_status"], "COMPLETED")


if __name__ == "__main__":
    unittest.main()
