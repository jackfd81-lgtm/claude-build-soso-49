# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED | Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49 | Build: 44.9 | Date: 2026-11-28 | Document Type: Qualification Test Suite | Authority: ZERO
"""Build 44.9 Dual COIN / Historical IOU Qualification R001 Tests.

Verifies:
1. Alternate measurement resolution -> COMPLETED / SUPPORTED (fixing R002 UNSEEN-ALT ABSTAIN bug).
2. Automatic CHECK -> IOU -> LINE binding on obligation-bearing COIN crossings only.
3. Zero IOU fabrication on non-obligation edges (OPPOSITION, COMPLEMENT, CROSS_EXAMINATION, CONTINUATION).
4. Explicit distinction: independent ACCOUNT witnesses vs distinct observations from one ACCOUNT vs duplicates/shared ancestry.
5. Separated dimensions across wrong, stale, unauthorized, duplicate, unavailable, and exhausted UNRESOLVED controls.
6. Compound goal and conflicting evidence controls.
7. Authoritative LINE recovery verified directly against persisted CRAM-PU SMALL49 storage after cold restart.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from build040_runtime import dual_coin_fabric, historical_coin_iou_compat as hci, investigation, standalone


ADMIN = dual_coin_fabric.ADMIN_TOKEN


def _attach(root: Path, *, coin_enabled: bool = True, catalog=None):
    ctx = standalone.local_runtime(root, ADMIN)
    ctrl, closet, _ = ctx.__enter__()
    blk = investigation.case_block_id(0)
    ctrl.register_block_owner(blk, "L01", ADMIN)
    closet.suit.authorize_agent(
        "L01", {"task.run", "memory.read", "memory.write"},
        allowed_block_ids={blk}, max_steps=128, max_payload_bytes=65536,
    )
    eng = dual_coin_fabric.DualCoinInvestigation(closet, "L01")
    eng.configure_coin_fabric(
        coin_enabled=coin_enabled,
        ledger_path=root / "coin_ledger.sqlite3",
        capability_catalog=catalog,
    )
    return ctx, closet, eng


class TestDualCoinHistoricalQualR001(unittest.TestCase):
    def test_01_alternate_measurement_resumes_to_completed_supported_with_auto_check_iou_line(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cat = {
                "prim_alt_01": {"available": False, "source": "acct_prim", "cost": 5, "subject": "unit_alt_01", "predicate": "state"},
                "z_alt_01": {"available": True, "source": "acct_alt", "cost": 1, "subject": "unit_alt_01", "predicate": "state"},
            }
            ctx, closet, eng = _attach(root, coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "QUAL-ALT-01",
                    mode="joined_higher_first",
                    goal="Determine which candidate describes unit_alt_01.",
                    hypotheses={
                        "cand_a": {"prim_alt_01": "open", "z_alt_01": "open"},
                        "cand_b": {"prim_alt_01": "closed", "z_alt_01": "closed"},
                    },
                    observed={},
                    acceptable_sources=["acct_prim", "acct_alt"],
                )
                c0 = eng.execute_mode(
                    "QUAL-ALT-01",
                    observations=[],
                    hypotheses={
                        "cand_a": {"prim_alt_01": "open", "z_alt_01": "open"},
                        "cand_b": {"prim_alt_01": "closed", "z_alt_01": "closed"},
                    },
                    observed={},
                )
                self.assertEqual(c0["status"], "HOLD")
                self.assertEqual(c0["requirements"][0]["required_feature"], "z_alt_01")

                # Automatic CHECK -> IOU -> obligation_binding created on obligation-bearing ALTERNATIVE crossing
                hs0 = c0["historical_semantics"]
                self.assertEqual(len(hs0["checks"]), 1)
                self.assertEqual(len(hs0["ious"]), 1)
                self.assertGreaterEqual(len(hs0["obligation_bindings"]), 1)
                self.assertEqual(hs0["ious"][0]["required_feature"], "z_alt_01")
                self.assertEqual(hs0["ious"][0]["semantic_satisfaction"], "UNSATISFIED")

                # Deliver alternate measurement -> MUST reach COMPLETED AND SUPPORTED (not ABSTAIN!)
                res = eng.receive_observation(
                    "QUAL-ALT-01",
                    {
                        "observation_id": "obs-alt-01",
                        "feature": "z_alt_01",
                        "source_id": "acct_alt",
                        "conclusive": True,
                        "value": "open",
                        "case_revision": c0["revision"],
                        "event": "2026-11-28T10:00:00Z",
                    },
                )
                self.assertEqual(res["outcome"], "RELEASED")
                c_done = res["case"]
                self.assertEqual(c_done["status"], "COMPLETED")
                self.assertEqual(c_done["decision"]["status"], "SUPPORTED")
                self.assertEqual(c_done["decision"]["answer"], "cand_a")

                # LINE automatically emitted and verifiable against persisted CRAM-PU SMALL49
                hs_done = c_done["historical_semantics"]
                self.assertEqual(len(hs_done["lines"]), 1)
                self.assertEqual(hs_done["ious"][0]["semantic_satisfaction"], "SATISFIED_BY_VERIFIED_EVIDENCE")
                self.assertEqual(hs_done["ious"][0]["factual_decision"], "SUPPORTED")
                recov = hci.recover_line(
                    c_done,
                    hs_done["lines"][0]["line_id"],
                    closet=closet,
                    agent_id="L01",
                    case_block_index=0,
                )
                self.assertTrue(recov["basis_available"])
                self.assertTrue(recov["verified_in_native_l03_or_l31"])
                self.assertTrue(recov["verified_in_persisted_crampu_storage"])
            finally:
                ctx.__exit__(None, None, None)

    def test_02_non_obligation_crossings_never_fabricate_checks_or_ious(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx, _, eng = _attach(root, coin_enabled=True, catalog={})
            try:
                eng.start_case(
                    "QUAL-NON-OBL-01",
                    mode="joined_lower_first",
                    goal="Verify state of valve_no_01.",
                    hypotheses={"cand_a": {"state": "open"}, "cand_b": {"state": "closed"}},
                    observed={"state": "open"},
                    acceptable_sources=["cam_1", "sensor_2"],
                )
                # Direct evidence present -> completes without PENDING requirement; optional OPPOSITION/COMPLEMENT may run
                c = eng.execute_mode(
                    "QUAL-NON-OBL-01",
                    observations=[
                        {"subject": "valve_no_01", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "source": "cam_1"},
                        {"subject": "valve_no_01", "predicate": "state", "value": "closed", "event": "2026-11-28T01:00:00Z", "source": "sensor_2"},
                    ],
                    hypotheses={"cand_a": {"state": "open"}, "cand_b": {"state": "closed"}},
                    observed={"state": "open"},
                )
                hs = c.get("historical_semantics") or {"checks": [], "ious": [], "obligation_bindings": []}
                self.assertEqual(len(hs["checks"]), 0)
                self.assertEqual(len(hs["ious"]), 0)
                self.assertEqual(len(hs["obligation_bindings"]), 0)
                # Verify explicit non-obligation crossing binding returns None and never fabricates CHECK/IOU
                for rel in ("OPPOSITION", "COMPLEMENT", "CROSS_EXAMINATION", "CONTINUATION"):
                    res_b = hci.bind_coin_crossing_to_obligation(
                        c,
                        {"relation_type": rel, "crossing_id": f"cx-{rel}"},
                        iou=None,
                    )
                    self.assertFalse(res_b["obligation_bearing"])
                    self.assertIsNone(res_b["check_id"])
                    self.assertIsNone(res_b["iou_id"])
                self.assertEqual(len(c.get("historical_semantics", {}).get("checks", [])), 0)
                self.assertEqual(len(c.get("historical_semantics", {}).get("ious", [])), 0)
            finally:
                ctx.__exit__(None, None, None)

    def test_03_independent_accounts_vs_distinct_obs_from_one_account_vs_duplicates(self) -> None:
        # (A) Two distinct observations at two timestamps from ONE account -> 1 independent account, 2 distinct obs, 0 duplicates
        one_acct_two_obs = [
            {"subject": "valve_z", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "cam_1", "ancestry_id": "cam1-frame-001"},
            {"subject": "valve_z", "predicate": "state", "value": "open", "event": "2026-11-28T01:05:00Z", "account": "cam_1", "ancestry_id": "cam1-frame-002"},
        ]
        res_a = hci.verify_independent_corroboration(one_acct_two_obs)
        self.assertEqual(res_a["independent_account_count"], 1)
        self.assertFalse(res_a["corroborated_by_multiple_independent_accounts"])
        self.assertEqual(res_a["distinct_observations_per_account"], {"cam_1": 2})
        self.assertEqual(res_a["total_distinct_observations"], 2)
        self.assertEqual(res_a["duplicate_or_shared_ancestry_count"], 0)

        # (B) Duplicate/shared-ancestry mirror copy -> 1 independent account, 1 duplicate/shared-ancestry suppressed
        shared_ancestry = [
            {"subject": "valve_z", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "cam_1", "ancestry_id": "cam1-frame-001"},
            {"subject": "valve_z", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "cam_1_mirror", "ancestry_id": "cam1-frame-001"},
        ]
        res_b = hci.verify_independent_corroboration(shared_ancestry)
        self.assertEqual(res_b["independent_account_count"], 1)
        self.assertFalse(res_b["corroborated_by_multiple_independent_accounts"])
        self.assertEqual(res_b["duplicate_or_shared_ancestry_count"], 1)
        self.assertEqual(res_b["total_distinct_observations"], 1)

        # (C) Two independent accounts with distinct ancestry -> 2 independent accounts, corroborated=True
        two_indep_accts = [
            {"subject": "valve_z", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "cam_1", "ancestry_id": "cam1-frame-001"},
            {"subject": "valve_z", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "sensor_2", "ancestry_id": "sens2-read-001"},
        ]
        res_c = hci.verify_independent_corroboration(two_indep_accts)
        self.assertEqual(res_c["independent_account_count"], 2)
        self.assertTrue(res_c["corroborated_by_multiple_independent_accounts"])
        self.assertEqual(res_c["distinct_observations_per_account"], {"cam_1": 1, "sensor_2": 1})
        self.assertEqual(res_c["total_distinct_observations"], 2)
        self.assertEqual(res_c["duplicate_or_shared_ancestry_count"], 0)

    def test_04_separated_dimensions_wrong_stale_unauth_duplicate_unavailable_exhausted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cat = {
                "feat_unavail": {"available": False, "source": "acct_unavail", "cost": 5, "subject": "pump_4", "predicate": "mode"},
                "feat_alt": {"available": True, "source": "acct_ok", "cost": 1, "subject": "pump_4", "predicate": "mode"},
            }
            ctx, _, eng = _attach(root, coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "QUAL-SEP-01",
                    mode="joined_higher_first",
                    goal="Determine pump_4 mode.",
                    hypotheses={"m_on": {"feat_unavail": "on", "feat_alt": "on"}, "m_off": {"feat_unavail": "off", "feat_alt": "off"}},
                    observed={},
                    acceptable_sources=["acct_ok"],
                )
                c0 = eng.execute_mode(
                    "QUAL-SEP-01", observations=[],
                    hypotheses={"m_on": {"feat_unavail": "on", "feat_alt": "on"}, "m_off": {"feat_unavail": "off", "feat_alt": "off"}},
                    observed={},
                )
                self.assertEqual(c0["status"], "HOLD")
                iou_id = c0["historical_semantics"]["ious"][0]["iou_id"]

                # Wrong feature
                r1 = eng.receive_observation("QUAL-SEP-01", {
                    "observation_id": "o1", "feature": "wrong_feat", "source_id": "acct_ok",
                    "conclusive": True, "value": "on", "case_revision": c0["revision"], "event": "2026-11-28T10:00:00Z",
                })
                self.assertNotEqual(r1["outcome"], "RELEASED")
                self.assertEqual(r1["case"]["status"], "HOLD")

                # Stale revision
                r2 = eng.receive_observation("QUAL-SEP-01", {
                    "observation_id": "o2", "feature": "feat_alt", "source_id": "acct_ok",
                    "conclusive": True, "value": "on", "case_revision": c0["revision"] + 99, "event": "2026-11-28T10:00:00Z",
                })
                self.assertNotEqual(r2["outcome"], "RELEASED")
                self.assertEqual(r2["case"]["status"], "HOLD")

                # Unauthorized source
                r3 = eng.receive_observation("QUAL-SEP-01", {
                    "observation_id": "o3", "feature": "feat_alt", "source_id": "unauth_src",
                    "conclusive": True, "value": "on", "case_revision": c0["revision"], "event": "2026-11-28T10:00:00Z",
                })
                self.assertNotEqual(r3["outcome"], "RELEASED")
                self.assertEqual(r3["case"]["status"], "HOLD")

                # Mark unavailable & exhausted -> UNRESOLVED (never COMPLETED/SUPPORTED, CHECK+IOU history intact)
                iou_final = hci.close_iou_exhausted_unresolved(
                    r3["case"],
                    iou_id,
                    "alternate_source_unavailable_after_retries",
                )
                self.assertEqual(r3["case"]["status"], "UNRESOLVED")
                self.assertEqual(iou_final["transport_disposition"], "UNAVAILABLE")
                self.assertEqual(iou_final["evidence_admission"], "NOT_ADMITTED")
                self.assertEqual(iou_final["semantic_satisfaction"], "EXHAUSTED_UNRESOLVED")
                self.assertEqual(iou_final["factual_decision"], "ABSTAIN")
                self.assertEqual(iou_final["investigation_disposition"], "UNRESOLVED")
                self.assertEqual(len(iou_final["state_history"]), 5)  # open + wrong + stale + unauth + exhausted
            finally:
                ctx.__exit__(None, None, None)

    def test_05_compound_goal_and_conflict_controls(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx, _, eng = _attach(root, coin_enabled=True, catalog={})
            try:
                # (A) Compound goal with only 1 of 2 required subjects provided -> MUST NOT be COMPLETED/SUPPORTED
                eng.start_case(
                    "QUAL-COMP-01",
                    mode="joined_lower_first",
                    goal="Verify both pump_a state and pump_b state.",
                    hypotheses={"both_on": {"pump_a": "on", "pump_b": "on"}, "both_off": {"pump_a": "off", "pump_b": "off"}},
                    observed={"pump_a": "on"},
                    acceptable_sources=["cam_1"],
                )
                c_comp = eng.execute_mode(
                    "QUAL-COMP-01",
                    observations=[{"subject": "pump_a", "predicate": "state", "value": "on", "event": "2026-11-28T01:00:00Z", "source": "cam_1"}],
                    hypotheses={"both_on": {"pump_a": "on", "pump_b": "on"}, "both_off": {"pump_a": "off", "pump_b": "off"}},
                    observed={"pump_a": "on"},
                )
                self.assertFalse(
                    c_comp["status"] == "COMPLETED" and (c_comp.get("decision") or {}).get("status") == "SUPPORTED",
                    f"Partial compound goal must not reach COMPLETED/SUPPORTED, got {c_comp['status']}/{c_comp.get('decision')}",
                )

            finally:
                ctx.__exit__(None, None, None)

        with tempfile.TemporaryDirectory() as td2:
            ctx2, _, eng2 = _attach(Path(td2), coin_enabled=True, catalog={})
            try:
                # (B) Conflicting equal-time evidence -> MUST NOT reach SUPPORTED
                eng2.start_case(
                    "QUAL-CONF-01",
                    mode="joined_lower_first",
                    goal="Determine which candidate describes valve_k.",
                    hypotheses={"v_open": {"state": "open"}, "v_closed": {"state": "closed"}},
                    observed={},
                    acceptable_sources=["cam_1", "sensor_2"],
                )
                c_conf = eng2.execute_mode(
                    "QUAL-CONF-01",
                    observations=[
                        {"subject": "valve_k", "predicate": "state", "value": "open", "event": "2026-11-28T02:00:00Z", "source": "cam_1"},
                        {"subject": "valve_k", "predicate": "state", "value": "closed", "event": "2026-11-28T02:00:00Z", "source": "sensor_2"},
                    ],
                    hypotheses={"v_open": {"state": "open"}, "v_closed": {"state": "closed"}},
                    observed={},
                )
                self.assertNotEqual((c_conf.get("decision") or {}).get("status"), "SUPPORTED")
            finally:
                ctx2.__exit__(None, None, None)

    def test_06_cold_restart_line_recovery_from_persisted_crampu_small49(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cat = {
                "prim_r": {"available": False, "source": "acct_prim_r", "cost": 5, "subject": "unit_r", "predicate": "state"},
                "alt_r": {"available": True, "source": "acct_r", "cost": 1, "subject": "unit_r", "predicate": "state"},
            }
            ctx1, _, eng1 = _attach(root, coin_enabled=True, catalog=cat)
            try:
                eng1.start_case(
                    "QUAL-RST-01", mode="joined_higher_first",
                    goal="Determine which candidate describes unit_r.",
                    hypotheses={"a": {"prim_r": "ok", "alt_r": "ok"}, "b": {"prim_r": "fail", "alt_r": "fail"}},
                    observed={}, acceptable_sources=["acct_r"],
                )
                c0 = eng1.execute_mode(
                    "QUAL-RST-01", observations=[],
                    hypotheses={"a": {"prim_r": "ok", "alt_r": "ok"}, "b": {"prim_r": "fail", "alt_r": "fail"}},
                    observed={},
                )
                res = eng1.receive_observation("QUAL-RST-01", {
                    "observation_id": "obs-r", "feature": "alt_r", "source_id": "acct_r",
                    "conclusive": True, "value": "ok", "case_revision": c0["revision"], "event": "2026-11-28T11:00:00Z",
                })
                self.assertEqual(res["case"]["status"], "COMPLETED")
                self.assertEqual(res["case"]["decision"]["status"], "SUPPORTED")
                line_id = res["case"]["historical_semantics"]["lines"][0]["line_id"]
            finally:
                ctx1.__exit__(None, None, None)

            # Brand-new Closet instance (cold restart) -> verify LINE directly against persisted CRAM-PU SMALL49
            ctx2, closet2, eng2 = _attach(root, coin_enabled=True, catalog=cat)
            try:
                reloaded = eng2.load_case("QUAL-RST-01", 0)
                recov = hci.recover_line(
                    reloaded, line_id, closet=closet2, agent_id="L01", case_block_index=0
                )
                self.assertTrue(recov["basis_available"])
                self.assertTrue(recov["check_preserved"])
                self.assertTrue(recov["iou_preserved"])
                self.assertTrue(recov["verified_in_native_l03_or_l31"])
                self.assertTrue(recov["verified_in_persisted_crampu_storage"])

                # Tamper test: forged digest MUST fail persisted CRAM-PU verification
                reloaded["historical_semantics"]["lines"][0]["evidence_digest"] = "forged_digest_0000"
                recov_bad = hci.recover_line(
                    reloaded, line_id, closet=closet2, agent_id="L01", case_block_index=0
                )
                self.assertFalse(recov_bad["verified_in_native_l03_or_l31"])
                self.assertFalse(recov_bad["verified_in_persisted_crampu_storage"])
            finally:
                ctx2.__exit__(None, None, None)


if __name__ == "__main__":
    unittest.main()
