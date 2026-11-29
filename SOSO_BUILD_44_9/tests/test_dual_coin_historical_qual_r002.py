# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED | Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49 | Build: 44.9 | Date: 2026-11-28 | Document Type: R002 IOU Attribution Qualification Tests | Authority: ZERO
"""Build 44.9 Dual COIN / Historical IOU Qualification R002 Targeted Controls.

Tests all 9 mandatory native IOU attribution controls:
1. Multiple concurrent IOUs (case-level SUPPORTED does NOT auto-satisfy other open IOUs).
2. Reordered responses (IOU #2 arrives before IOU #1 -> exact request_id/iou_id/digest/LINE).
3. Identical features from different entities (disambiguated by subject/request_id; ambiguous rejected).
4. Duplicate digests (already-admitted digest cannot satisfy a second IOU or fabricate a second LINE).
5. Cross-case contamination (Case A's case_id/iou_id/request_id delivered to Case B strictly rejected).
6. Partial compound satisfaction (satisfies only matched clause IOU; blocks false factual completion).
7. Stale responses (mismatched case_revision rejected; IOU stays UNSATISFIED).
8. Authorized source changes (revoked source rejected; newly authorized source binds & satisfies IOU).
9. Crash/restart between transport release and semantic commitment (zero fabricated LINE, zero premature
   IOU satisfaction, zero acknowledged-write loss, clean persisted CRAM-PU recovery).
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from build040_runtime import dual_coin_fabric, historical_coin_iou_compat as hci, investigation, standalone

ADMIN = dual_coin_fabric.ADMIN_TOKEN


def _attach(root: Path, *, coin_enabled: bool = True, catalog=None, case_blocks: list[int] | None = None):
    ctx = standalone.local_runtime(root, ADMIN)
    ctrl, closet, _ = ctx.__enter__()
    blocks = set()
    for bidx in (case_blocks or [0]):
        blk = investigation.case_block_id(bidx)
        ctrl.register_block_owner(blk, "L01", ADMIN)
        blocks.add(blk)
    closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=blocks, max_steps=128, max_payload_bytes=65536)
    eng = dual_coin_fabric.DualCoinInvestigation(closet, "L01")
    eng.configure_coin_fabric(coin_enabled=coin_enabled, ledger_path=root / "coin_ledger.sqlite3", capability_catalog=catalog or {})
    return ctx, closet, eng


def _add_concurrent_pending_iou(
    eng: dual_coin_fabric.DualCoinInvestigation,
    case: dict,
    *,
    request_id: str,
    feature: str,
    subject: str,
    predicate: str = "state",
) -> dict:
    """Attach a genuine second pending native requirement + historical CHECK/IOU on the same case."""
    base_req = dict(case["requirements"][0])
    req = {
        **base_req,
        "request_id": request_id,
        "case_revision": case["revision"],
        "required_feature": feature,
        "disposition": "PENDING",
        "release_condition": f"conclusive:{feature}",
        "applied_observation_ids": [],
    }
    case.setdefault("requirements", []).append(req)
    clause = {"subject": subject, "predicate": predicate, "required_feature": feature}
    chk = hci.record_check(
        case, subject=subject, predicate=predicate,
        required_feature=feature, reason=f"concurrent_obligation:{subject}",
        origin_slot="U11", goal_clause=clause,
    )
    iou = hci.record_iou_from_requirement(case, check_record=chk, requirement=req)
    eng.save_case(case)
    return iou


class TestDualCoinHistoricalQualR002(unittest.TestCase):
    def test_01_multiple_concurrent_ious_supported_does_not_auto_satisfy_other_iou(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cat = {
                "feat_1": {"available": True, "source": "acct_1", "cost": 1, "subject": "unit_1", "predicate": "state"},
                "feat_2": {"available": True, "source": "acct_1", "cost": 1, "subject": "unit_1", "predicate": "pressure"},
            }
            ctx, _, eng = _attach(Path(td), coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "R002-CONC-01", mode="joined_higher_first",
                    goal="Determine which candidate describes unit_1.",
                    hypotheses={"cand_a": {"feat_1": "open"}, "cand_b": {"feat_1": "closed"}},
                    observed={}, acceptable_sources=["acct_1"],
                )
                c0 = eng.execute_mode(
                    "R002-CONC-01", observations=[],
                    hypotheses={"cand_a": {"feat_1": "open"}, "cand_b": {"feat_1": "closed"}},
                    observed={},
                )
                iou1 = c0["historical_semantics"]["ious"][0]
                iou2 = _add_concurrent_pending_iou(
                    eng, c0, request_id="R002-CONC-01:req:concurrent_2",
                    feature="feat_2", subject="unit_1", predicate="pressure",
                )
                self.assertEqual(len(c0["historical_semantics"]["ious"]), 2)

                # Fulfill ONLY iou1 -> L31 reaches SUPPORTED for unit_1, but iou2 MUST stay UNSATISFIED & case stays HOLD!
                r1 = eng.receive_observation("R002-CONC-01", {
                    "observation_id": "obs-c1", "request_id": iou1["request_id"], "iou_id": iou1["iou_id"],
                    "feature": "feat_1", "subject": "unit_1", "predicate": "state",
                    "source_id": "acct_1", "conclusive": True, "value": "open",
                    "case_revision": c0["revision"], "event": "2026-11-28T14:00:00Z",
                })
                self.assertEqual(r1["outcome"], "RELEASED")
                c1 = r1["case"]
                self.assertEqual(c1["status"], "HOLD")  # Must NOT close while iou2 is open!
                ious = {i["iou_id"]: i for i in c1["historical_semantics"]["ious"]}
                self.assertEqual(ious[iou1["iou_id"]]["semantic_satisfaction"], "SATISFIED_BY_VERIFIED_EVIDENCE")
                self.assertEqual(ious[iou1["iou_id"]]["bound_request_id"], iou1["request_id"])
                self.assertIsNotNone(ious[iou1["iou_id"]]["resolved_evidence_digest"])
                self.assertEqual(ious[iou2["iou_id"]]["semantic_satisfaction"], "UNSATISFIED")
                self.assertIsNone(ious[iou2["iou_id"]]["resolved_evidence_digest"])
                self.assertEqual(len(c1["historical_semantics"]["lines"]), 1)
                self.assertEqual(c1["historical_semantics"]["lines"][0]["iou_id"], iou1["iou_id"])
            finally:
                ctx.__exit__(None, None, None)

    def test_02_reordered_responses_bind_exact_request_iou_digest_and_line(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cat = {
                "feat_a": {"available": True, "source": "acct_1", "cost": 1, "subject": "unit_r", "predicate": "state"},
                "feat_b": {"available": True, "source": "acct_1", "cost": 1, "subject": "unit_r", "predicate": "temp"},
            }
            ctx, closet, eng = _attach(Path(td), coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "R002-REORD-01", mode="joined_higher_first",
                    goal="Determine which candidate describes unit_r.",
                    hypotheses={"cand_a": {"feat_a": "open"}, "cand_b": {"feat_a": "closed"}},
                    observed={}, acceptable_sources=["acct_1"],
                )
                c0 = eng.execute_mode(
                    "R002-REORD-01", observations=[],
                    hypotheses={"cand_a": {"feat_a": "open"}, "cand_b": {"feat_a": "closed"}},
                    observed={},
                )
                iou1 = c0["historical_semantics"]["ious"][0]
                iou2 = _add_concurrent_pending_iou(
                    eng, c0, request_id="R002-REORD-01:req:2",
                    feature="feat_b", subject="unit_r", predicate="temp",
                )

                # Deliver IOU #2 FIRST (out of order!)
                r_second = eng.receive_observation("R002-REORD-01", {
                    "observation_id": "obs-2nd", "request_id": iou2["request_id"], "iou_id": iou2["iou_id"],
                    "feature": "feat_b", "subject": "unit_r", "predicate": "temp",
                    "source_id": "acct_1", "conclusive": True, "value": "warm",
                    "case_revision": c0["revision"], "event": "2026-11-28T14:01:00Z",
                })
                self.assertEqual(r_second["outcome"], "RELEASED")
                c1 = r_second["case"]
                self.assertEqual(c1["status"], "HOLD")
                ious1 = {i["iou_id"]: i for i in c1["historical_semantics"]["ious"]}
                self.assertEqual(ious1[iou2["iou_id"]]["semantic_satisfaction"], "SATISFIED_BY_VERIFIED_EVIDENCE")
                self.assertEqual(ious1[iou1["iou_id"]]["semantic_satisfaction"], "UNSATISFIED")

                # Update remaining req1 case_revision to current revision and deliver IOU #1 SECOND
                for rq in c1["requirements"]:
                    if rq["request_id"] == iou1["request_id"]:
                        rq["case_revision"] = c1["revision"]
                eng.save_case(c1)

                r_first = eng.receive_observation("R002-REORD-01", {
                    "observation_id": "obs-1st", "request_id": iou1["request_id"], "iou_id": iou1["iou_id"],
                    "feature": "feat_a", "subject": "unit_r", "predicate": "state",
                    "source_id": "acct_1", "conclusive": True, "value": "open",
                    "case_revision": c1["revision"], "event": "2026-11-28T14:02:00Z",
                })
                self.assertEqual(r_first["outcome"], "RELEASED")
                c2 = r_first["case"]
                self.assertEqual(c2["status"], "COMPLETED")
                ious2 = {i["iou_id"]: i for i in c2["historical_semantics"]["ious"]}
                # Distinct exact digests bound to each IOU & LINE (never swapped, never l03_digs[0] duplicated!)
                d1 = ious2[iou1["iou_id"]]["resolved_evidence_digest"]
                d2 = ious2[iou2["iou_id"]]["resolved_evidence_digest"]
                self.assertIsNotNone(d1)
                self.assertIsNotNone(d2)
                self.assertNotEqual(d1, d2)
                lines = {ln["iou_id"]: ln for ln in c2["historical_semantics"]["lines"]}
                self.assertEqual(lines[iou1["iou_id"]]["evidence_digest"], d1)
                self.assertEqual(lines[iou2["iou_id"]]["evidence_digest"], d2)
                self.assertEqual(lines[iou1["iou_id"]]["request_id"], iou1["request_id"])
                self.assertEqual(lines[iou2["iou_id"]]["request_id"], iou2["request_id"])
            finally:
                ctx.__exit__(None, None, None)

    def test_03_identical_features_different_entities_and_ambiguous_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cat = {"state_sensor": {"available": True, "source": "acct_1", "cost": 1, "subject": "unit_alpha", "predicate": "state"}}
            ctx, _, eng = _attach(Path(td), coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "R002-IDENT-01", mode="joined_higher_first",
                    goal="Determine which candidate describes unit_alpha.",
                    hypotheses={"cand_a": {"state_sensor": "open"}, "cand_b": {"state_sensor": "closed"}},
                    observed={}, acceptable_sources=["acct_1"],
                )
                c0 = eng.execute_mode(
                    "R002-IDENT-01", observations=[],
                    hypotheses={"cand_a": {"state_sensor": "open"}, "cand_b": {"state_sensor": "closed"}},
                    observed={},
                )
                iou_alpha = c0["historical_semantics"]["ious"][0]
                # Second concurrent IOU requesting the EXACT SAME feature name "state_sensor" for DIFFERENT entity unit_beta!
                iou_beta = _add_concurrent_pending_iou(
                    eng, c0, request_id="R002-IDENT-01:req:beta",
                    feature="state_sensor", subject="unit_beta", predicate="state",
                )

                # (A) Ambiguous response (same feature, NO request_id, NO iou_id, NO subject, catalog cleared) -> REJECTED!
                eng.coin_catalog = {}
                r_amb = eng.receive_observation("R002-IDENT-01", {
                    "observation_id": "obs-amb", "feature": "state_sensor",
                    "source_id": "acct_1", "conclusive": True, "value": "open",
                    "case_revision": c0["revision"], "event": "2026-11-28T14:05:00Z",
                })
                self.assertEqual(r_amb["outcome"], "REJECTED:ambiguous_concurrent_ious")
                for i in r_amb["case"]["historical_semantics"]["ious"]:
                    self.assertEqual(i["semantic_satisfaction"], "UNSATISFIED")

                # (B) Disambiguated response for unit_beta ONLY -> satisfies ONLY iou_beta, leaves iou_alpha UNSATISFIED!
                r_beta = eng.receive_observation("R002-IDENT-01", {
                    "observation_id": "obs-beta", "feature": "state_sensor", "subject": "unit_beta", "predicate": "state",
                    "source_id": "acct_1", "conclusive": True, "value": "open",
                    "case_revision": c0["revision"], "event": "2026-11-28T14:06:00Z",
                })
                self.assertEqual(r_beta["outcome"], "RELEASED")
                ious_after = {i["iou_id"]: i for i in r_beta["case"]["historical_semantics"]["ious"]}
                self.assertEqual(ious_after[iou_beta["iou_id"]]["semantic_satisfaction"], "SATISFIED_BY_VERIFIED_EVIDENCE")
                self.assertEqual(ious_after[iou_beta["iou_id"]]["bound_goal_clause"]["subject"], "unit_beta")
                self.assertEqual(ious_after[iou_alpha["iou_id"]]["semantic_satisfaction"], "UNSATISFIED")
            finally:
                ctx.__exit__(None, None, None)

    def test_04_duplicate_digest_cannot_satisfy_second_iou_or_fabricate_line(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cat = {"feat_dup": {"available": True, "source": "acct_1", "cost": 1, "subject": "unit_d", "predicate": "state"}}
            ctx, _, eng = _attach(Path(td), coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "R002-DUP-01", mode="joined_higher_first",
                    goal="Determine which candidate describes unit_d.",
                    hypotheses={"cand_a": {"feat_dup": "open"}, "cand_b": {"feat_dup": "closed"}},
                    observed={}, acceptable_sources=["acct_1"],
                )
                c0 = eng.execute_mode(
                    "R002-DUP-01", observations=[],
                    hypotheses={"cand_a": {"feat_dup": "open"}, "cand_b": {"feat_dup": "closed"}},
                    observed={},
                )
                iou1 = c0["historical_semantics"]["ious"][0]
                iou2 = _add_concurrent_pending_iou(
                    eng, c0, request_id="R002-DUP-01:req:2",
                    feature="feat_dup", subject="unit_d", predicate="state",
                )
                # Satisfy iou1
                r1 = eng.receive_observation("R002-DUP-01", {
                    "observation_id": "obs-d1", "request_id": iou1["request_id"],
                    "feature": "feat_dup", "subject": "unit_d", "predicate": "state",
                    "source_id": "acct_1", "conclusive": True, "value": "open",
                    "case_revision": c0["revision"], "event": "2026-11-28T14:10:00Z",
                })
                c1 = r1["case"]
                for rq in c1["requirements"]:
                    if rq["request_id"] == iou2["request_id"]:
                        rq["case_revision"] = c1["revision"]
                eng.save_case(c1)

                # Replay IDENTICAL observation (identical digest!) targeting iou2 -> MUST NOT satisfy iou2 or emit 2nd LINE!
                r2 = eng.receive_observation("R002-DUP-01", {
                    "observation_id": "obs-d1-replay", "request_id": iou2["request_id"],
                    "feature": "feat_dup", "subject": "unit_d", "predicate": "state",
                    "source_id": "acct_1", "conclusive": True, "value": "open",
                    "case_revision": c1["revision"], "event": "2026-11-28T14:10:00Z",
                })
                c2 = r2["case"]
                ious = {i["iou_id"]: i for i in c2["historical_semantics"]["ious"]}
                self.assertEqual(ious[iou2["iou_id"]]["semantic_satisfaction"], "UNSATISFIED")
                self.assertEqual(len(c2["historical_semantics"]["lines"]), 1)
            finally:
                ctx.__exit__(None, None, None)

    def test_05_cross_case_contamination_strictly_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cat = {"feat_x": {"available": True, "source": "acct_1", "cost": 1, "subject": "unit_x", "predicate": "state"}}
            ctx, _, eng = _attach(Path(td), coin_enabled=True, catalog=cat, case_blocks=[0, 1])
            try:
                for cid in ("R002-CASE-A", "R002-CASE-B"):
                    eng.start_case(
                        cid, mode="joined_higher_first",
                        goal="Determine which candidate describes unit_x.",
                        hypotheses={"cand_a": {"feat_x": "open"}, "cand_b": {"feat_x": "closed"}},
                        observed={}, acceptable_sources=["acct_1"],
                    )
                    eng.execute_mode(
                        cid, observations=[],
                        hypotheses={"cand_a": {"feat_x": "open"}, "cand_b": {"feat_x": "closed"}},
                        observed={},
                    )
                ca = eng.get_case("R002-CASE-A")
                cb = eng.get_case("R002-CASE-B")
                iou_a = ca["historical_semantics"]["ious"][0]

                # Deliver Case A's iou_id / case_id / request_id into Case B -> MUST be rejected!
                r_cc1 = eng.receive_observation("R002-CASE-B", {
                    "observation_id": "obs-cc1", "case_id": "R002-CASE-A",
                    "feature": "feat_x", "source_id": "acct_1", "conclusive": True,
                    "value": "open", "case_revision": cb["revision"], "event": "2026-11-28T14:15:00Z",
                })
                self.assertEqual(r_cc1["outcome"], "REJECTED:cross_case_contamination")

                r_cc2 = eng.receive_observation("R002-CASE-B", {
                    "observation_id": "obs-cc2", "iou_id": iou_a["iou_id"],
                    "feature": "feat_x", "source_id": "acct_1", "conclusive": True,
                    "value": "open", "case_revision": cb["revision"], "event": "2026-11-28T14:15:00Z",
                })
                self.assertEqual(r_cc2["outcome"], "REJECTED:cross_case_iou_id")

                r_cc3 = eng.receive_observation("R002-CASE-B", {
                    "observation_id": "obs-cc3", "request_id": iou_a["request_id"],
                    "feature": "feat_x", "source_id": "acct_1", "conclusive": True,
                    "value": "open", "case_revision": cb["revision"], "event": "2026-11-28T14:15:00Z",
                })
                self.assertEqual(r_cc3["outcome"], "REJECTED:cross_case_request_id")

                cb_after = eng.get_case("R002-CASE-B")
                self.assertEqual(cb_after["status"], "HOLD")
                self.assertEqual(cb_after["historical_semantics"]["ious"][0]["semantic_satisfaction"], "UNSATISFIED")
                self.assertEqual(len(cb_after["historical_semantics"]["lines"]), 0)
            finally:
                ctx.__exit__(None, None, None)

    def test_06_partial_compound_satisfaction_holds_and_binds_exact_goal_clause(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cat = {
                "pump_a_state": {"available": True, "source": "acct_1", "cost": 1, "subject": "pump_a", "predicate": "state"},
                "pump_b_state": {"available": True, "source": "acct_1", "cost": 1, "subject": "pump_b", "predicate": "state"},
            }
            ctx, _, eng = _attach(Path(td), coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "R002-COMP-01", mode="joined_higher_first",
                    goal="Determine which candidate describes pump_a.",
                    hypotheses={"both_on": {"pump_a_state": "on"}, "both_off": {"pump_a_state": "off"}},
                    observed={}, acceptable_sources=["acct_1"],
                )
                c0 = eng.execute_mode(
                    "R002-COMP-01", observations=[],
                    hypotheses={"both_on": {"pump_a_state": "on"}, "both_off": {"pump_a_state": "off"}},
                    observed={},
                )
                iou_a = c0["historical_semantics"]["ious"][0]
                iou_b = _add_concurrent_pending_iou(
                    eng, c0, request_id="R002-COMP-01:req:pump_b",
                    feature="pump_b_state", subject="pump_b", predicate="state",
                )
                # Satisfy ONLY pump_a clause
                r_a = eng.receive_observation("R002-COMP-01", {
                    "observation_id": "obs-pa", "request_id": iou_a["request_id"],
                    "feature": "pump_a_state", "subject": "pump_a", "predicate": "state",
                    "source_id": "acct_1", "conclusive": True, "value": "on",
                    "case_revision": c0["revision"], "event": "2026-11-28T14:20:00Z",
                })
                c_part = r_a["case"]
                self.assertEqual(c_part["status"], "HOLD")
                ious = {i["iou_id"]: i for i in c_part["historical_semantics"]["ious"]}
                self.assertEqual(ious[iou_a["iou_id"]]["semantic_satisfaction"], "SATISFIED_BY_VERIFIED_EVIDENCE")
                self.assertEqual(ious[iou_a["iou_id"]]["bound_goal_clause"]["subject"], "pump_a")
                self.assertEqual(ious[iou_b["iou_id"]]["semantic_satisfaction"], "UNSATISFIED")
            finally:
                ctx.__exit__(None, None, None)

    def test_07_stale_case_revision_response_rejected_without_iou_satisfaction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cat = {"feat_s": {"available": True, "source": "acct_1", "cost": 1, "subject": "unit_s", "predicate": "state"}}
            ctx, _, eng = _attach(Path(td), coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "R002-STALE-01", mode="joined_higher_first",
                    goal="Determine which candidate describes unit_s.",
                    hypotheses={"a": {"feat_s": "open"}, "b": {"feat_s": "closed"}},
                    observed={}, acceptable_sources=["acct_1"],
                )
                c0 = eng.execute_mode(
                    "R002-STALE-01", observations=[],
                    hypotheses={"a": {"feat_s": "open"}, "b": {"feat_s": "closed"}},
                    observed={},
                )
                iou = c0["historical_semantics"]["ious"][0]
                r_stale = eng.receive_observation("R002-STALE-01", {
                    "observation_id": "obs-st", "request_id": iou["request_id"],
                    "feature": "feat_s", "subject": "unit_s", "predicate": "state",
                    "source_id": "acct_1", "conclusive": True, "value": "open",
                    "case_revision": c0["revision"] + 7, "event": "2026-11-28T14:25:00Z",
                })
                self.assertEqual(r_stale["outcome"], "REJECTED:stale_case_revision")
                self.assertEqual(r_stale["case"]["status"], "HOLD")
                self.assertEqual(r_stale["case"]["historical_semantics"]["ious"][0]["semantic_satisfaction"], "UNSATISFIED")
                self.assertEqual(len(r_stale["case"]["historical_semantics"]["lines"]), 0)
            finally:
                ctx.__exit__(None, None, None)

    def test_08_authorized_source_changes_revoke_old_and_accept_new(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cat = {"feat_src": {"available": True, "source": "acct_new", "cost": 1, "subject": "unit_src", "predicate": "state"}}
            ctx, _, eng = _attach(Path(td), coin_enabled=True, catalog=cat)
            try:
                eng.start_case(
                    "R002-SRC-01", mode="joined_higher_first",
                    goal="Determine which candidate describes unit_src.",
                    hypotheses={"a": {"feat_src": "open"}, "b": {"feat_src": "closed"}},
                    observed={}, acceptable_sources=["acct_old"],
                )
                c0 = eng.execute_mode(
                    "R002-SRC-01", observations=[],
                    hypotheses={"a": {"feat_src": "open"}, "b": {"feat_src": "closed"}},
                    observed={},
                )
                # Mid-case authoritative source change: revoke acct_old, authorize acct_new!
                eng.update_acceptable_sources("R002-SRC-01", ["acct_new"])

                # Revoked acct_old MUST be rejected
                r_old = eng.receive_observation("R002-SRC-01", {
                    "observation_id": "obs-old", "feature": "feat_src", "subject": "unit_src", "predicate": "state",
                    "source_id": "acct_old", "conclusive": True, "value": "open",
                    "case_revision": c0["revision"], "event": "2026-11-28T14:30:00Z",
                })
                self.assertEqual(r_old["outcome"], "REJECTED:unauthorized_or_revoked_source")
                self.assertEqual(r_old["case"]["historical_semantics"]["ious"][0]["semantic_satisfaction"], "UNSATISFIED")

                # Newly authorized acct_new MUST succeed and bind exact LINE
                r_new = eng.receive_observation("R002-SRC-01", {
                    "observation_id": "obs-new", "feature": "feat_src", "subject": "unit_src", "predicate": "state",
                    "source_id": "acct_new", "conclusive": True, "value": "open",
                    "case_revision": c0["revision"], "event": "2026-11-28T14:31:00Z",
                })
                self.assertEqual(r_new["outcome"], "RELEASED")
                c_done = r_new["case"]
                self.assertEqual(c_done["status"], "COMPLETED")
                self.assertEqual(c_done["decision"]["status"], "SUPPORTED")
                self.assertEqual(c_done["historical_semantics"]["ious"][0]["semantic_satisfaction"], "SATISFIED_BY_VERIFIED_EVIDENCE")
                self.assertEqual(c_done["historical_semantics"]["lines"][0]["source_account"], "acct_new")
            finally:
                ctx.__exit__(None, None, None)

    def test_09_crash_restart_between_transport_release_and_semantic_commit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cat = {"feat_cr": {"available": True, "source": "acct_cr", "cost": 1, "subject": "unit_cr", "predicate": "state"}}
            ctx1, _, eng1 = _attach(root, coin_enabled=True, catalog=cat)
            try:
                eng1.start_case(
                    "R002-CRASH-01", mode="joined_higher_first",
                    goal="Determine which candidate describes unit_cr.",
                    hypotheses={"a": {"feat_cr": "open"}, "b": {"feat_cr": "closed"}},
                    observed={}, acceptable_sources=["acct_cr"],
                )
                c0 = eng1.execute_mode(
                    "R002-CRASH-01", observations=[],
                    hypotheses={"a": {"feat_cr": "open"}, "b": {"feat_cr": "closed"}},
                    observed={},
                )
                # Simulate crash AFTER transport release & checkpoint persistence, BEFORE semantic commit / LINE!
                with self.assertRaisesRegex(RuntimeError, "SIMULATED_CRASH_BEFORE_SEMANTIC_COMMIT"):
                    eng1.receive_observation(
                        "R002-CRASH-01",
                        {
                            "observation_id": "obs-cr", "feature": "feat_cr", "subject": "unit_cr", "predicate": "state",
                            "source_id": "acct_cr", "conclusive": True, "value": "open",
                            "case_revision": c0["revision"], "event": "2026-11-28T14:35:00Z",
                        },
                        simulate_crash_before_semantic_commit=True,
                    )
            finally:
                ctx1.__exit__(None, None, None)

            # Brand-new Closet (cold restart) -> inspect persisted CRAM-PU state BEFORE reconciliation!
            ctx2, closet2, eng2 = _attach(root, coin_enabled=True, catalog=cat)
            try:
                reloaded = eng2.load_case("R002-CRASH-01", 0)
                hs_pre = reloaded["historical_semantics"]
                # Zero fabricated LINE, zero premature IOU satisfaction, zero acknowledged-write loss (PENDING_COMMIT persisted!)
                self.assertEqual(hs_pre["ious"][0]["semantic_satisfaction"], "UNSATISFIED")
                self.assertEqual(len(hs_pre["lines"]), 0)
                self.assertEqual(len(hs_pre["pending_semantic_commits"]), 1)
                self.assertEqual(hs_pre["pending_semantic_commits"][0]["status"], "PENDING_COMMIT")

                # Reconcile persisted checkpoint -> cleanly commits IOU + LINE to CRAM-PU SMALL49!
                rec = eng2.reconcile_pending_semantic_commits("R002-CRASH-01")
                self.assertEqual(len(rec["committed_checkpoints"]), 1)
                c_after = rec["case"]
                self.assertEqual(c_after["historical_semantics"]["ious"][0]["semantic_satisfaction"], "SATISFIED_BY_VERIFIED_EVIDENCE")
                self.assertEqual(len(c_after["historical_semantics"]["lines"]), 1)
                self.assertEqual(c_after["historical_semantics"]["pending_semantic_commits"][0]["status"], "COMMITTED")

                # Verify LINE directly against persisted CRAM-PU SMALL49 storage!
                line_id = c_after["historical_semantics"]["lines"][0]["line_id"]
                recov = hci.recover_line(c_after, line_id, closet=closet2, agent_id="L01", case_block_index=0)
                self.assertTrue(recov["verified_in_persisted_crampu_storage"])
                self.assertTrue(recov["verified_in_native_l03_or_l31"])
            finally:
                ctx2.__exit__(None, None, None)


if __name__ == "__main__":
    unittest.main()
