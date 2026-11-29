# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Native Dual COIN Fabric R002 | Date: 2026-11-28
# Document Type: Dual COIN Fabric R002 Tests (CF-R01 through CF-R05) | Authority: ZERO
"""Explicit tests for Dual COIN Fabric R002 addressing CF-R01 through CF-R05."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import b3_scheduler, dual_coin_fabric, investigation, standalone

ADMIN = dual_coin_fabric.ADMIN_TOKEN


def _attach(root: Path, *, coin_enabled: bool = True, limits=None, catalog=None, optional_agent_id=None, mem_blocks=None):
    ctx = standalone.local_runtime(root, ADMIN)
    ctrl, closet, _ = ctx.__enter__()
    for blk in [investigation.case_block_id(0), 10, 11, 12]:
        ctrl.register_block_owner(blk, "L01", ADMIN)
    closet.suit.authorize_agent(
        "L01", {"task.run", "memory.read", "memory.write"},
        allowed_block_ids={investigation.case_block_id(0), 10, 11, 12},
        max_steps=128, max_payload_bytes=65536,
    )
    eng = dual_coin_fabric.DualCoinInvestigation(closet, "L01")
    eng.configure_coin_fabric(
        coin_enabled=coin_enabled,
        ledger_path=root / "coin_ledger.sqlite3",
        limits=limits,
        capability_catalog=catalog,
        optional_agent_id=optional_agent_id,
        governed_memory_blocks=mem_blocks,
    )
    return ctx, closet, eng


class TestDualCoinFabricR002(unittest.TestCase):
    def test_01_cf_r01_all_8_relationship_types_registered(self) -> None:
        lf = dual_coin_fabric.LowerCoinFabric()
        present = {e.relation_type for e in lf.edges.values()}
        self.assertEqual(present, dual_coin_fabric.RELATION_TYPES)
        self.assertEqual(len(present), 8)

    def test_02_cf_r02_global_multi_route_snapshot_priority_under_shared_budget(self) -> None:
        """Both OPPOSITION (U39, E3, cost=1) and CONTINUATION (U41, E1, cost=2) eligible simultaneously.
        Under Limits(calls=1), ONE global snapshot must see 2 candidates and pick U39 first."""
        with tempfile.TemporaryDirectory() as td:
            ctx, _, eng = _attach(Path(td), coin_enabled=True, limits=b3_scheduler.Limits(calls=1))
            try:
                eng.start_case("CFR02-01", mode="joined_lower_first", goal="What is the state of valve_g?", acceptable_sources=["s1", "s2"])
                eng.get_case("CFR02-01")["resumptions"] = 1  # makes CONTINUATION (U41) eligible alongside OPPOSITION (U39)
                c = eng.execute_mode("CFR02-01", observations=[
                    {"subject": "valve_g", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"},
                    {"subject": "valve_g", "predicate": "state", "value": "closed", "source": "s2", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:02Z"},
                ])
                ok_recs = [r for r in eng.coin_crossings if r["handler_status"] == "OK"]
                self.assertEqual(len(ok_recs), 1)
                self.assertEqual(ok_recs[0]["consumer_slot"], "U39")
                self.assertGreaterEqual(ok_recs[0]["global_candidate_count"], 2)
                self.assertTrue(any(r["handler_status"] == "BUDGET_EXHAUSTED" for r in eng.coin_crossings))
            finally:
                ctx.__exit__(None, None, None)

    def test_03_cf_r03_causal_u42_blocking_from_u38_and_u41(self) -> None:
        """U38 broken provenance and U41 stagnation MUST causally block U42 completion (not just store in sab_reviews)."""
        # 3a. U38 CROSS_EXAMINATION detects broken provenance -> U42 blocks completion!
        with tempfile.TemporaryDirectory() as td:
            ctx, _, eng = _attach(Path(td), coin_enabled=True)
            try:
                eng.start_case("CFR03-U38", mode="joined_lower_first", goal="What is the state of valve_p?", acceptable_sources=["s1"])
                eng.get_case("CFR03-U38")["broken_provenance_refs"] = [{"ref_id": "broken-1", "reason": "missing_digest"}]
                c = eng.execute_mode("CFR03-U38", observations=[
                    {"subject": "valve_p", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"},
                ])
                self.assertEqual(c["status"], "UNRESOLVED")
                self.assertFalse(c["sab_reviews"]["U42"]["qualified_for_completion"])
                self.assertGreaterEqual(c["sab_reviews"]["U42"]["blocking_reviews"], 1)
                self.assertTrue(any(r["consumer_slot"] == "U38" and r["consumed_by_u42_mandatory_reviews"] for r in eng.coin_crossings))
            finally:
                ctx.__exit__(None, None, None)

        # 3b. U41 CONTINUATION detects stagnation -> U42 blocks completion!
        with tempfile.TemporaryDirectory() as td:
            ctx, _, eng = _attach(Path(td), coin_enabled=True)
            try:
                eng.start_case("CFR03-U41", mode="joined_lower_first", goal="What is the state of valve_st?", acceptable_sources=["s1"])
                eng.get_case("CFR03-U41")["no_progress_streak"] = 4
                # 12 invocations before _finalize_completion (L01..U16)
                eng.get_case("CFR03-U41")["previous_progress"] = {"status": "OPEN", "invocation_count": 12}
                c = eng.execute_mode("CFR03-U41", observations=[
                    {"subject": "valve_st", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"},
                ])
                self.assertEqual(c["status"], "UNRESOLVED")
                self.assertFalse(c["sab_reviews"]["U42"]["qualified_for_completion"])
                self.assertGreaterEqual(c["sab_reviews"]["U42"]["blocking_reviews"], 1)
            finally:
                ctx.__exit__(None, None, None)

    def test_04_cf_r04_crampu_state_recovery_and_interrupted_dispatch_quarantine(self) -> None:
        """Switches & dedup recover from governed CRAM-PU case['coin_state'] (no extra case DB);
        interrupted RESERVED ledger receipt transitions to INDETERMINATE on crash recovery."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx1, _, eng1 = _attach(root, coin_enabled=True)
            try:
                eng1.start_case("CFR04-01", mode="joined_higher_first", goal="What is the state of valve_r4?",
                                hypotheses={"h1": {"valve_r4": "open"}, "h2": {"valve_r4": "closed"}}, observed={}, acceptable_sources=["s1"])
                c_obj = eng1.get_case("CFR04-01")
                eng1.lower_fabric.set_switch("coin:opp:l31_to_u39", False, case=c_obj)
                c0 = eng1.execute_mode("CFR04-01", observations=[], hypotheses={"h1": {"valve_r4": "open"}, "h2": {"valve_r4": "closed"}}, observed={})
                self.assertEqual(c0["status"], "HOLD")
                # Simulate interrupted dispatch: reserve receipt in Ledger without calling finish()
                route = b3_scheduler.Route(route_id="coin:alt:u11_to_u12", slot="U12", iou=True, clauses=("alternative",), dependency_digests=("d1",))
                snap = b3_scheduler.Snapshot(case="CFR04-01", revision=0, evidence="d1", iou_state="PENDING", routes=(route,), mandatory=("L01",))
                ch = b3_scheduler.recommend(snap, enabled=True)
                rid, reason = eng1.coin_ledger._reserve_in_suit_callback(snap, snap, ch, enabled=True, execution="crash-exec-1")
                self.assertIsNotNone(rid)
                self.assertEqual(reason, "reserved")
                # Confirm NO separate coin_state.sqlite3 file exists!
                self.assertFalse((root / "coin_state.sqlite3").exists())
            finally:
                ctx1.__exit__(None, None, None)

            # Cold reopen & crash quarantine
            ctx2, _, eng2 = _attach(root, coin_enabled=True)
            try:
                q_count = eng2.coin_ledger.quarantine_in_flight()
                self.assertEqual(q_count, 1)
                receipts = eng2.coin_ledger.receipts()
                self.assertEqual(receipts[0]["phase"], "INDETERMINATE")
                reopened = eng2.resume_after_restart("CFR04-01", 0)
                self.assertEqual(reopened["status"], "HOLD")
                self.assertFalse(eng2.lower_fabric.edges["coin:opp:l31_to_u39"].switch_open)
            finally:
                ctx2.__exit__(None, None, None)

    def test_05_cf_r05_governed_memory_recall_5_controls(self) -> None:
        """Retained governed CRAM-PU memory improves decision from ABSTAIN -> SUPPORTED,
        while cold, sham, suppressed, and stale controls remain ABSTAIN (0 false closures)."""
        def _run_mem_control(label: str, stored_payload: dict | None, *, suppress: bool = False):
            with tempfile.TemporaryDirectory() as td:
                ctx, closet, eng = _attach(Path(td), coin_enabled=True, mem_blocks=[10] if stored_payload is not None else [])
                try:
                    if stored_payload is not None:
                        closet.suit.execute_memory_write("L01", "BIG49", 10, stored_payload)
                    eng.start_case(f"CFR05-{label}", mode="joined_lower_first", goal="What is the state of valve_mem?", acceptable_sources=["s_mem"])
                    if suppress:
                        eng.lower_fabric.set_switch("coin:comp:l40_to_u40", False, case=eng.get_case(f"CFR05-{label}"))
                    c = eng.execute_mode(f"CFR05-{label}", observations=[])
                    dec = c.get("decision") or {}
                    return dec.get("status") or c["status"], dec.get("answer"), eng.coin_memory_ops
                finally:
                    ctx.__exit__(None, None, None)

        st_cold, _, _ = _run_mem_control("cold", None)
        st_ret, ans_ret, ops_ret = _run_mem_control("retained", {
            "record_id": "mem-ok-1", "subject": "valve_mem", "predicate": "state", "value": "open",
            "source": "s_mem", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z",
            "valid_for_revision": 0, "stale": False,
        })
        st_sham, _, _ = _run_mem_control("sham", {
            "record_id": "mem-sham-1", "subject": "unrelated_pump", "predicate": "state", "value": "open",
            "source": "s_mem", "valid_for_revision": 0, "stale": False,
        })
        st_supp, _, _ = _run_mem_control("suppressed", {
            "record_id": "mem-supp-1", "subject": "valve_mem", "predicate": "state", "value": "open",
            "source": "s_mem", "valid_for_revision": 0, "stale": False,
        }, suppress=True)
        st_stale, _, _ = _run_mem_control("stale", {
            "record_id": "mem-stale-1", "subject": "valve_mem", "predicate": "state", "value": "open",
            "source": "s_mem", "valid_for_revision": 0, "stale": True,
        })

        self.assertIn(st_cold, ("HOLD", "ABSTAIN"))
        self.assertEqual(st_ret, "SUPPORTED")
        self.assertEqual(ans_ret, "open")
        self.assertTrue(ops_ret[0]["accepted"])
        self.assertIn(st_sham, ("HOLD", "ABSTAIN"))
        self.assertIn(st_supp, ("HOLD", "ABSTAIN"))
        self.assertIn(st_stale, ("HOLD", "ABSTAIN"))

    def test_06_suit_denial_orphan_cycle_and_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ctx, _, eng = _attach(Path(td), coin_enabled=True, catalog={"f1": {"available": False, "source": "m1"}, "f2": {"available": True, "source": "m2"}}, optional_agent_id="DENIED_AGENT")
            try:
                # Suit denial
                eng.start_case("CFR06-DENY", mode="joined_higher_first", goal="Which candidate describes valve_d?",
                               hypotheses={"a": {"f1": 1, "f2": 1}, "b": {"f1": 2, "f2": 2}}, observed={}, acceptable_sources=["m1", "m2"])
                c = eng.execute_mode("CFR06-DENY", observations=[], hypotheses={"a": {"f1": 1, "f2": 1}, "b": {"f1": 2, "f2": 2}}, observed={})
                self.assertEqual(c["status"], "HOLD")
                self.assertEqual(eng.coin_crossings[0]["handler_status"], "DENIED")
                self.assertEqual(len(eng.coin_ledger.receipts()), 0)
                # Orphan max-1 probe
                p1 = eng.lower_fabric.probe_orphan("coin:orphan:u38_probe", c)
                p2 = eng.lower_fabric.probe_orphan("coin:orphan:u38_probe", c)
                self.assertEqual(p1["probes_used"], 1)
                self.assertEqual(p2["action"], "QUIESCENT_NO_PROBE")
                # Bounded cycle
                cyc = eng.lower_fabric.traverse_bounded_cycle("e1", {"e1": "e2", "e2": "e1"}, {"case_id": "CFR06-DENY"})
                self.assertEqual(cyc["terminated_reason"], "BOUNDED_CYCLE_DETECTED")
            finally:
                ctx.__exit__(None, None, None)


if __name__ == "__main__":
    unittest.main()
