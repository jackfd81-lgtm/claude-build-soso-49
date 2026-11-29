# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Historical TOK/COIN/IOU Semantic Compatibility R001 | Date: 2026-11-28
# Document Type: Historical TOK/COIN/IOU Native Compatibility Tests | Authority: ZERO
"""Tests all 10 requirements of Historical TOK/COIN/IOU Semantic Compatibility:
  - CHECK -> IOU -> request -> transport -> admission -> semantic satisfaction -> LINE -> disposition
  - Matching, wrong, duplicate, stale, unauthorized, and unavailable responses + restart
  - Duplicate copies & shared ancestry do NOT inflate independent corroboration
  - Exhausted unresolved closure preserves original CHECK, prior IOU states, and LINE
  - Non-obligation COIN edges do NOT fabricate CHECK or IOU
  - Strict namespace separation (COIN semantic relations vs E0-E4 effort vs PENNY/NICKEL/COIN 1-5)
"""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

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


class TestHistoricalCoinIOUSemanticCompat(unittest.TestCase):
    def test_01_full_chain_wrong_stale_unauth_then_matching_and_duplicate_with_restart(self) -> None:
        """Full CHECK -> IOU -> wrong/stale/unauth rejections -> cold restart -> matching -> LINE -> duplicate."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cat = {
                "prim_x": {"available": False, "source": "acct_prim", "cost": 5, "subject": "valve_h01", "predicate": "state"},
                "z_alt_x": {"available": True, "source": "acct_alt", "cost": 1, "subject": "valve_h01", "predicate": "state"},
            }
            ctx1, _, eng1 = _attach(root, coin_enabled=True, catalog=cat)
            try:
                eng1.start_case(
                    "HIST-01", mode="joined_higher_first",
                    goal="Determine which candidate describes valve_h01.",
                    hypotheses={"cand_a": {"prim_x": "open", "z_alt_x": "open"}, "cand_b": {"prim_x": "closed", "z_alt_x": "closed"}},
                    observed={}, acceptable_sources=["acct_prim", "acct_alt"],
                )
                c0 = eng1.execute_mode(
                    "HIST-01", observations=[],
                    hypotheses={"cand_a": {"prim_x": "open", "z_alt_x": "open"}, "cand_b": {"prim_x": "closed", "z_alt_x": "closed"}},
                    observed={},
                )
                self.assertEqual(c0["status"], "HOLD")
                req = c0["requirements"][0]
                self.assertEqual(req["required_feature"], "z_alt_x")

                # Historical CHECK & IOU are automatically bound by DualCoinInvestigation.execute_mode
                hs0 = c0["historical_semantics"]
                self.assertEqual(len(hs0["checks"]), 1)
                self.assertEqual(len(hs0["ious"]), 1)
                chk = hs0["checks"][0]
                iou = hs0["ious"][0]
                self.assertFalse(chk["is_truth_verdict"])
                self.assertEqual(len(iou["state_history"]), 1)

                # 1. Wrong feature response -> rejected; IOU preserved open with history automatically appended
                r_wrong = eng1.receive_observation("HIST-01", {
                    "observation_id": "obs-wrong", "feature": "wrong_feat", "source_id": "acct_alt",
                    "conclusive": True, "value": "open", "case_revision": c0["revision"], "event": "2026-11-28T10:00:00Z",
                })
                self.assertNotEqual(r_wrong["outcome"], "RELEASED")

                # 2. Stale revision response -> rejected; IOU preserved open automatically
                r_stale = eng1.receive_observation("HIST-01", {
                    "observation_id": "obs-stale", "feature": "z_alt_x", "source_id": "acct_alt",
                    "conclusive": True, "value": "open", "case_revision": c0["revision"] + 5, "event": "2026-11-28T10:00:00Z",
                })
                self.assertNotEqual(r_stale["outcome"], "RELEASED")

                # 3. Unauthorized source response -> rejected; IOU preserved open automatically
                r_unauth = eng1.receive_observation("HIST-01", {
                    "observation_id": "obs-unauth", "feature": "z_alt_x", "source_id": "rogue_acct",
                    "conclusive": True, "value": "open", "case_revision": c0["revision"], "event": "2026-11-28T10:00:00Z",
                })
                self.assertNotEqual(r_unauth["outcome"], "RELEASED")
            finally:
                ctx1.__exit__(None, None, None)

            # 4. Cold CRAM-PU restart -> verify CHECK & 4-entry IOU state_history recovered intact!
            ctx2, _, eng2 = _attach(root, coin_enabled=True, catalog=cat)
            try:
                reop = eng2.resume_after_restart("HIST-01", 0)
                self.assertEqual(reop["status"], "HOLD")
                hs = reop["historical_semantics"]
                self.assertEqual(len(hs["checks"]), 1)
                self.assertEqual(len(hs["ious"][0]["state_history"]), 4)
                iou_id = hs["ious"][0]["iou_id"]
                chk_id = hs["checks"][0]["check_id"]

                # 5. Matching response -> Lower49 processes -> LINE recovers exact basis -> COMPLETED!
                r_match = eng2.receive_observation("HIST-01", {
                    "observation_id": "obs-match", "feature": "z_alt_x", "source_id": "acct_alt",
                    "conclusive": True, "value": "open", "case_revision": reop["revision"], "event": "2026-11-28T10:00:00Z",
                })
                c_done = r_match["case"]
                self.assertEqual(c_done["status"], "COMPLETED")
                # LINE and release transition automatically recorded by DualCoinInvestigation.receive_observation
                self.assertGreaterEqual(len(c_done["historical_semantics"]["lines"]), 1)
                line = c_done["historical_semantics"]["lines"][-1]
                recov = hci.recover_line(c_done, line["line_id"])
                self.assertTrue(recov["basis_available"])
                self.assertTrue(recov["check_preserved"])
                self.assertTrue(recov["iou_preserved"])
                self.assertEqual(recov["iou_history_length"], 5)
                self.assertTrue(recov["verified_in_native_l03_or_l31"])

                # 6. Duplicate response after completion MUST NOT create a second completion!
                rev_after = c_done["revision"]
                r_dup = eng2.receive_observation("HIST-01", {
                    "observation_id": "obs-match", "feature": "z_alt_x", "source_id": "acct_alt",
                    "conclusive": True, "value": "open", "case_revision": rev_after, "event": "2026-11-28T10:00:00Z",
                })
                self.assertNotEqual(r_dup["outcome"], "RELEASED")
                self.assertEqual(r_dup["case"]["revision"], rev_after)
            finally:
                ctx2.__exit__(None, None, None)

    def test_02_duplicate_copies_and_shared_ancestry_do_not_inflate_corroboration(self) -> None:
        # Two copies of one observation from same ancestry -> 1 independent account, NOT 2!
        copies = [
            {"subject": "valve_x", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "cam_1", "ancestry_id": "root-obs-1"},
            {"subject": "valve_x", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "cam_1_mirror", "ancestry_id": "root-obs-1"},
        ]
        res_dup = hci.verify_independent_corroboration(copies)
        self.assertEqual(res_dup["independent_account_count"], 1)
        self.assertFalse(res_dup["corroborated_by_multiple_independent_accounts"])

        # Two genuinely independent accounts with distinct ancestry -> 2 independent accounts!
        indep = [
            {"subject": "valve_x", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "cam_1", "ancestry_id": "root-a"},
            {"subject": "valve_x", "predicate": "state", "value": "open", "event": "2026-11-28T01:00:00Z", "account": "sensor_2", "ancestry_id": "root-b"},
        ]
        res_ind = hci.verify_independent_corroboration(indep)
        self.assertEqual(res_ind["independent_account_count"], 2)
        self.assertTrue(res_ind["corroborated_by_multiple_independent_accounts"])

    def test_03_unavailable_source_and_exhausted_unresolved_closure_preserves_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ctx, _, eng = _attach(Path(td), coin_enabled=True)
            try:
                eng.start_case(
                    "HIST-EXH", mode="joined_higher_first",
                    goal="Determine which candidate describes valve_exh.",
                    hypotheses={"a": {"only_f": 1}, "b": {"only_f": 2}}, observed={}, acceptable_sources=["s_unavail"],
                )
                c0 = eng.execute_mode("HIST-EXH", observations=[], hypotheses={"a": {"only_f": 1}, "b": {"only_f": 2}}, observed={})
                chk = hci.record_check(c0, subject="valve_exh", required_feature="only_f", reason="missing_input", origin_slot="U11")
                iou = hci.record_iou_from_requirement(c0, check_record=chk, requirement=c0["requirements"][0])

                # Source permanently unavailable, no authorized continuation -> explicit UNRESOLVED closure!
                closed_iou = hci.close_iou_exhausted_unresolved(c0, iou["iou_id"], "source_permanently_unavailable_no_alternate")
                self.assertEqual(c0["status"], "UNRESOLVED")
                self.assertEqual(closed_iou["semantic_satisfaction"], "EXHAUSTED_UNRESOLVED")
                self.assertEqual(closed_iou["investigation_disposition"], "UNRESOLVED")
                self.assertEqual(len(closed_iou["state_history"]), 2)  # Prior PENDING state preserved!
                self.assertEqual(len(c0["historical_semantics"]["checks"]), 1)  # Original CHECK preserved!
                recov = hci.recover_line(c0, closed_iou["line_id"])
                self.assertTrue(recov["check_preserved"])
                self.assertTrue(recov["iou_preserved"])
            finally:
                ctx.__exit__(None, None, None)

    def test_04_non_obligation_edge_does_not_fabricate_check_or_iou_and_namespaces_separate(self) -> None:
        case = {"case_id": "HIST-NONOB", "revision": 0, "status": "COMPLETED"}
        crossing = {"edge_id": "coin:opp:l31_to_u39", "relation_type": "OPPOSITION"}
        b = hci.bind_coin_crossing_to_obligation(case, crossing, iou=None)
        self.assertFalse(b["obligation_bearing"])
        self.assertIsNone(b["check_id"])
        self.assertIsNone(b["iou_id"])
        self.assertEqual(len(case["historical_semantics"]["checks"]), 0)
        self.assertEqual(len(case["historical_semantics"]["ious"]), 0)

        # Namespace separation proof
        self.assertFalse(hci.HISTORICAL_DENOMINATION_NAMESPACE["merged_into_e0_e4_scheduler"])
        self.assertTrue(set(hci.E0_E4_EFFORT_TIERS).isdisjoint(set(hci.HISTORICAL_DENOMINATION_NAMESPACE["denominations"])))
        self.assertTrue(set(hci.HISTORICAL_COIN_SEMANTIC_RELATIONS).isdisjoint(set(hci.E0_E4_EFFORT_TIERS)))


if __name__ == "__main__":
    unittest.main()
