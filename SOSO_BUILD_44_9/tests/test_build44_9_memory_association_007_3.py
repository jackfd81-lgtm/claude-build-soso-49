"""Build 44.9 (007.3) — Cognitive Block Association, 5-Bridge-Bucket & Big49<->Small49 Suite."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from build040_runtime import bridge_and_memory_hub as bmh
from contract import block_associations as ba, cognitive_map, historical_cognitive_ops as hco
from contract.sab_metacognition import SABValidationError
from realcog import ph6_brains_2208


class TestBlockAssociationsAndMemory0073(unittest.TestCase):
    def test_01_98_slot_connectivity_census_no_fabricated_links(self) -> None:
        census = ba.build_98_slot_connectivity_census()
        self.assertEqual(census["total_slots"], 98)
        self.assertEqual(
            census["connected_slots"] + census["genuinely_isolated_generic_only_slots"],
            98,
        )
        by_id = {r["slot_id"]: r for r in census["slots"]}
        self.assertTrue(by_id["U09"]["u09_motor_preserved"])
        self.assertTrue(by_id["U37"]["u37_conflict_unbound"])
        self.assertEqual(by_id["U37"]["category"], "genuinely_isolated_generic_only")
        # Genuinely isolated generic-only slots have ZERO fabricated links
        for row in census["slots"]:
            if row["category"] == "genuinely_isolated_generic_only":
                self.assertEqual(row["incoming_count"], 0)
                self.assertEqual(row["outgoing_count"], 0)

    def test_02_opposing_argument_and_competing_hypothesis_exchange(self) -> None:
        snap = {
            "ev:pro": {"value": "overheat", "verified": True},
            "ev:con": {"value": "sensor_drift", "verified": True},
            "ev:rumor": {"value": "sabotage", "verified": False},
        }
        # Both sides verified -> OPPOSING_CONFLICT_PRESERVED
        both = ba.execute_opposing_argument_exchange(
            case_id="opp-1", case_revision=2,
            pro_arguments=[{"source_id": "ev:pro", "claim": "motor_overheated"}],
            con_arguments=[{"source_id": "ev:con", "claim": "sensor_drifted"}, {"source_id": "ev:rumor", "claim": "sabotage"}],
            evidence_snapshot=snap,
        )
        self.assertEqual(both["disposition"], "OPPOSING_CONFLICT_PRESERVED")
        self.assertEqual(both["u39"]["classification"], "CONTRADICTION")
        self.assertTrue(both["u39"]["producer_digest_verified"])
        self.assertEqual(len(both["rejected_unverified"]), 1)

        # Unverified only -> ABSTAIN
        abstain = ba.execute_opposing_argument_exchange(
            case_id="opp-2", case_revision=1,
            pro_arguments=[{"source_id": "ev:rumor", "claim": "sabotage"}],
            con_arguments=[], evidence_snapshot=snap,
        )
        self.assertEqual(abstain["disposition"], "ABSTAIN")

    def test_03_same_bank_conditional_parallel_and_reciprocal_cooperation(self) -> None:
        # Same-bank Lower49
        lo = ba.execute_same_bank_cooperation("LOWER49", {
            "task": {"task_id": "t1", "description": "motor torque drop", "domain": "engineering", "features": {"torque": 12}},
            "procedure_id": "proc:torque_check",
            "qualified_success": True,
        })
        self.assertEqual(lo["consumed_signature"], "engineering:torque")

        # Same-bank Higher49
        hi = ba.execute_same_bank_cooperation("HIGHER49", {
            "candidates": [{"candidate_id": "c1", "preconditions": {"ok": True}, "score": 0.9}],
            "demonstrated_facts": {"ok": True},
            "hypotheses": {"H1": {"rpm": 0}, "H2": {"rpm": 1200}},
            "available_measurements": ["rpm"],
        })
        self.assertEqual(hi["u04"]["selected"], "c1")
        self.assertEqual(hi["u05"]["selected_measurement"], "rpm")

        # Conditional join: unmet -> HOLD, met -> CONSUMED
        hold = ba.execute_conditional_join({"ready": False}, lambda x: bool(x["ready"]), lambda x: {"done": True})
        self.assertEqual(hold["status"], "HOLD_CONDITION_UNMET")
        self.assertFalse(hold["joined"])
        ok = ba.execute_conditional_join({"ready": True}, lambda x: bool(x["ready"]), lambda x: {"done": True})
        self.assertEqual(ok["status"], "CONSUMED")
        self.assertTrue(ok["joined"])

        # Parallel investigation preserves cross-branch contradiction
        par = ba.execute_parallel_investigation([
            ("branch_a", lambda: {"slot_id": "L17", "claim_key": "valve", "value": "OPEN", "provenance": "s1"}),
            ("branch_b", lambda: {"slot_id": "L18", "claim_key": "valve", "value": "CLOSED", "provenance": "s2"}),
        ])
        self.assertEqual(par["branch_count"], 2)
        self.assertEqual(par["multi_slot_review"]["contradiction_count"], 1)

        # Reciprocal exchange: valid vs unauthorized vs broken digest
        req = {"query": "tox_check", "case_id": "c1"}
        req_d = hco.semantic_digest(req)
        rec_ok = ba.execute_reciprocal_exchange(
            origin_slot="L33", target_slot="U32", request_payload=req,
            responder=lambda p: {"request_digest": req_d, "approved": True},
        )
        self.assertTrue(rec_ok["verified"])
        with self.assertRaises(SABValidationError):
            ba.execute_reciprocal_exchange(origin_slot="L33", target_slot="U32", request_payload=req, responder=lambda p: {}, authorized=False)
        with self.assertRaises(SABValidationError):
            ba.execute_reciprocal_exchange(origin_slot="L33", target_slot="U32", request_payload=req, responder=lambda p: {"request_digest": "wrong"})

    def test_04_common_to_rare_and_rare_to_common_association_routing(self) -> None:
        e_broad = cognitive_map.AssociationEdge(
            edge_id="e:broad", origin_specialty="Legal", target_specialty="Medical",
            source_op="L33", source_output_port="out", target_op="U32", target_input_port="in",
            purpose="general", permitted_scope=["a", "b", "c"], excluded_scope=[], uses=20, max_uses=100,
        )
        e_narrow = cognitive_map.AssociationEdge(
            edge_id="e:narrow", origin_specialty="Legal", target_specialty="Medical",
            source_op="L33", source_output_port="out", target_op="U32", target_input_port="in",
            purpose="rare", permitted_scope=["a"], excluded_scope=[], uses=1, max_uses=100,
        )
        self.assertIs(ba.route_common_rare_association([e_broad, e_narrow], "Legal", "Medical", direction="common_to_rare"), e_narrow)
        self.assertIs(ba.route_common_rare_association([e_broad, e_narrow], "Legal", "Medical", direction="rare_to_common"), e_broad)

    def test_05_all_five_bridge_buckets_and_12_bucket_registry(self) -> None:
        self.assertEqual(len(bmh.TWELVE_BUCKET_REGISTRY), 12)
        self.assertEqual(sum(b["capacity"] for b in bmh.TWELVE_BUCKET_REGISTRY), 2208)

        with tempfile.TemporaryDirectory(prefix="sr0073_bridges_") as td:
            small = ph6_brains_2208.Small49(Path(td) / "small.db")
            try:
                for bkt in bmh.FIVE_BRIDGE_BUCKETS:
                    ptr = bmh.write_bridge_record(
                        small, bucket=bkt, record_id=f"br_{bkt}_1", owner="L31",
                        payload={"b": bkt, "ok": True},
                    )
                    row = small.read(ptr, principal="L31")
                    self.assertEqual(json.loads(row["content"])["b"], bkt)
            finally:
                small.close()

    def test_06_big49_to_small49_transfer_and_small49_to_big49_resolution(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sr0073_xfer_") as td:
            big_p = Path(td) / "big.db"
            small_p = Path(td) / "small.db"
            big = ph6_brains_2208.Big49(big_p)
            small = ph6_brains_2208.Small49(small_p)
            try:
                big_ptr = big.put(
                    ph6_brains_2208.Block(
                        record_id="big_exp_001", owner="L40", bucket="cognitive",
                        content=json.dumps({"procedure": "proc:thermal", "advisory": True}),
                        graph="G_S",
                    ),
                    principal="L40",
                )
                xfer = bmh.transfer_big49_to_small49(
                    big, small, big_ptr=big_ptr, owner="L40",
                    target_bucket="bridge_pointer", small_record_id="s_ptr_001",
                )
                self.assertTrue(xfer["advisory_only"])
                small_ptr = xfer["small_pointer"]
            finally:
                big.close()
                small.close()

            # Reopen after restart and resolve Small49 -> Big49
            big2 = ph6_brains_2208.Big49(big_p)
            small2 = ph6_brains_2208.Small49(small_p)
            try:
                resolved = bmh.resolve_small49_to_big49(
                    small2, big2, small_ptr=small_ptr, big_ptr=big_ptr,
                    principal="L40", expected_revision=1,
                )
                self.assertTrue(resolved["resolved"])
                self.assertTrue(resolved["advisory_only"])
                self.assertEqual(resolved["record_id"], "big_exp_001")

                # Stale revision rejected fail-closed
                with self.assertRaises(SABValidationError) as ctx:
                    bmh.resolve_small49_to_big49(
                        small2, big2, small_ptr=small_ptr, big_ptr=big_ptr,
                        principal="L40", expected_revision=99,
                    )
                self.assertEqual(ctx.exception.code, "STALE_REVISION")
            finally:
                big2.close()
                small2.close()


if __name__ == "__main__":
    unittest.main()
