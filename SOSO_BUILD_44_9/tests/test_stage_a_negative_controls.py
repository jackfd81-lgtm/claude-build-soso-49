"""Stage A Corrective Review: Fail-closed Lower 49 controls, F01-F03, and F07."""

import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TREE_ROOT = Path(__file__).resolve().parent.parent
if str(TREE_ROOT) not in sys.path:
    sys.path.insert(0, str(TREE_ROOT))

import build040_runtime.investigation as inv_mod
from build040_runtime.investigation import Investigation, case_block_id
from build040_runtime.standalone import local_runtime
from build44_3_advisory_adapter import (
    AdvisoryCaseStore,
    AdvisoryRecord,
    LineRef,
    canonical_digest,
)

ADMIN = "build44-3-stage-a-admin-token-001"
AGENT = "L01"
HYPOTHESES = {"H1": {"THERMAL_DELTA_C": "0.0"}, "H2": {"THERMAL_DELTA_C": "4.2"}}


def _setup_inv(closet, n_blocks=4):
    for i in range(n_blocks):
        closet.suit.adapter.controller.register_block_owner(case_block_id(i), AGENT, ADMIN)
    closet.suit.authorize_agent(
        AGENT,
        {"memory.read", "memory.write", "task.run"},
        allowed_block_ids={case_block_id(i) for i in range(n_blocks)},
        max_payload_bytes=65536,
    )
    return Investigation(closet, AGENT)


class StageACorrectiveTests(unittest.TestCase):
    def test_loaded_from_patched_stage_a_tree(self):
        self.assertTrue(Path(inv_mod.__file__).resolve().is_relative_to(TREE_ROOT))

    def _run_case_with_slot_override(self, slot_to_break: str, fake_ret: dict):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _setup_inv(closet)
            snap = {"CAM-A": {"discipline": "thermal", "key": "THERMAL_DELTA_C", "value": "0.0", "event": "2026-10-01T12:00:00Z"}}
            inv.start_case(
                "CASE-FAIL", mode="joined_higher_first", goal="Fail-closed check",
                evidence_snapshot=snap, scope=["THERMAL_DELTA_C"],
                acceptable_sources=["SENS-B"], hypotheses=copy.deepcopy(HYPOTHESES), observed={},
            )
            inv.execute_mode("CASE-FAIL", hypotheses=copy.deepcopy(HYPOTHESES), observed={})
            orig_exec = inv._execute

            def wrapped_exec(case, slot_id, *args, **kwargs):
                if slot_id == slot_to_break:
                    return fake_ret
                return orig_exec(case, slot_id, *args, **kwargs)

            with patch.object(inv, "_execute", side_effect=wrapped_exec):
                res = inv.receive_observation("CASE-FAIL", {
                    "observation_id": "OBS-2", "feature": "THERMAL_DELTA_C", "source_id": "SENS-B",
                    "value": "4.2", "case_revision": 0, "conclusive": True, "event": "2026-10-01T12:00:00Z",
                })
            return res

    def test_neg1_l22_fails_closed(self):
        res = self._run_case_with_slot_override("L22", {"status": "ERROR", "result": None})
        self.assertEqual(res["case"]["status"], "UNRESOLVED")
        self.assertIsNone(res["case"].get("decision"))

    def test_neg2_l22_malformed_output_fails_closed(self):
        res = self._run_case_with_slot_override("L22", {"status": "OK", "result": {"bad": 123}})
        self.assertEqual(res["case"]["status"], "UNRESOLVED")
        self.assertIsNone(res["case"].get("decision"))

    def test_neg3_l17_fails_closed(self):
        res = self._run_case_with_slot_override("L17", {"status": "ERROR", "result": None})
        self.assertEqual(res["case"]["status"], "UNRESOLVED")
        self.assertIsNone(res["case"].get("decision"))

    def test_neg4_l18_fails_closed(self):
        res = self._run_case_with_slot_override("L18", {"status": "ERROR", "result": None})
        self.assertEqual(res["case"]["status"], "UNRESOLVED")
        self.assertIsNone(res["case"].get("decision"))

    def test_neg5_and_f03_undated_preserves_event_none_and_undated_digests_across_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with local_runtime(root, ADMIN) as (_c, closet, _l):
                inv = _setup_inv(closet)
                snap = {"LOG-OLD": {"discipline": "thermal", "key": "THERMAL_DELTA_C", "value": "0.0"}}
                inv.start_case(
                    "CASE-F03", mode="joined_higher_first", goal="F03",
                    evidence_snapshot=snap, scope=["THERMAL_DELTA_C"],
                    acceptable_sources=["SENS-B"], hypotheses=copy.deepcopy(HYPOTHESES), observed={},
                )
                inv.execute_mode("CASE-F03", hypotheses=copy.deepcopy(HYPOTHESES), observed={})
                r = inv.receive_observation("CASE-F03", {
                    "observation_id": "OBS-2", "feature": "THERMAL_DELTA_C", "source_id": "SENS-B",
                    "value": "4.2", "case_revision": 0, "conclusive": True, "event": "2026-10-01T12:00:05Z",
                })
                self.assertEqual(r["case"]["decision"]["status"], "ABSTAIN")
                undated = r["case"]["decision"].get("undated_digests", [])
                self.assertEqual(len(undated), 1)
                block_n = r["case"]["durable"]["block_id"] - 1984

            # Neg 9: Reopen after simulated restart and verify undated_digests survives
            with local_runtime(root, ADMIN) as (_c2, closet2, _l2):
                inv2 = _setup_inv(closet2)
                reopened = inv2.resume_after_restart("CASE-F03", block_n)
                self.assertEqual(reopened["decision"]["status"], "ABSTAIN")
                self.assertEqual(reopened["decision"].get("undated_digests"), undated)

    def test_neg6_same_event_different_subjects_no_conflict(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _setup_inv(closet)
            snap = {"THERM-01": {"discipline": "thermal", "key": "AMBIENT_TEMP", "value": "21.0", "event": "2026-10-01T12:00:00Z"}}
            inv.start_case(
                "CASE-DIFF-SUBJ", mode="joined_higher_first", goal="Diff subjects",
                evidence_snapshot=snap, scope=["THERMAL_DELTA_C"],
                acceptable_sources=["THERM-02"], hypotheses=copy.deepcopy(HYPOTHESES), observed={},
            )
            inv.execute_mode("CASE-DIFF-SUBJ", hypotheses=copy.deepcopy(HYPOTHESES), observed={})
            r = inv.receive_observation("CASE-DIFF-SUBJ", {
                "observation_id": "OBS-2", "feature": "THERMAL_DELTA_C", "source_id": "THERM-02",
                "value": "4.2", "case_revision": 0, "conclusive": True, "event": "2026-10-01T12:00:00Z",
            })
            self.assertNotEqual(r["case"]["decision"]["status"], "CONFLICT")
            self.assertEqual(r["case"]["decision"]["status"], "ABSTAIN")

    def test_neg7_and_neg8_stale_revision_and_rejected_replay(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _setup_inv(closet)
            adv = AdvisoryCaseStore(native_case_reader=inv.get_case)
            inv.start_case(
                "CASE-STALE", mode="joined_higher_first", goal="Stale & rejected replay",
                evidence_snapshot={"THERM-01": {"discipline": "thermal", "key": "THERMAL_DELTA_C", "value": "0.0", "event": "2026-10-01T12:00:00Z"}},
                scope=["THERMAL_DELTA_C"], acceptable_sources=["THERM-02"],
                hypotheses=copy.deepcopy(HYPOTHESES), observed={},
            )
            c = inv.execute_mode("CASE-STALE", hypotheses=copy.deepcopy(HYPOTHESES), observed={})
            d_s = canonical_digest({"obs": "OBS-SEED"})
            adv.persist(AdvisoryRecord(
                schema_version="44.3.v1", registry_version="gtml.v0.2", object_id="OBS-SEED", object_kind="OBSERVATION",
                producer="U11", case_id="CASE-STALE", case_revision=0, source_id="THERM-01", observation_id="OBS-SEED", digest=d_s,
                event_id="E1", event_time="2026-10-01T12:00:00Z", arrival_time="2026-10-01T12:00:01Z",
                modality="OBSERVED", availability="UNKNOWN", detection="UNKNOWN", knowledge="UNKNOWN", authority="ZERO",
                line_ref=LineRef("U16", c["durable"]["block_id"], "CASE-STALE", 0, c["durable"]["cool_revision"], "OBS-SEED", d_s),
            ))
            d_i = canonical_digest({"iou": "IOU-STALE"})
            adv.persist(AdvisoryRecord(
                schema_version="44.3.v1", registry_version="gtml.v0.2", object_id="IOU-STALE", object_kind="IOU",
                producer="U12", case_id="CASE-STALE", case_revision=0, source_id="THERM-02", observation_id=None, digest=d_i,
                event_id=None, event_time=None, arrival_time="2026-10-01T12:00:02Z",
                modality="PREDICTED", availability="MISSING", detection="UNKNOWN", knowledge="UNKNOWN",
                parent_refs=["OBS-SEED"], disposition="OPEN", authority="ZERO",
                line_ref=LineRef("U16", c["durable"]["block_id"], "CASE-STALE", 0, c["durable"]["cool_revision"], "IOU-STALE", d_i),
                payload={"iou_id": "IOU-STALE", "discriminator": "THERMAL_DELTA_C", "expected_source": "THERM-02"},
            ))

            # Neg 7: Stale revision
            stale_r = inv.receive_observation("CASE-STALE", {
                "observation_id": "OBS-STALE", "feature": "THERMAL_DELTA_C", "source_id": "THERM-02",
                "value": "4.2", "case_revision": 99, "conclusive": True, "event": "2026-10-01T12:00:00Z",
            })
            self.assertEqual(stale_r["outcome"], "STALE")
            self.assertEqual(stale_r["case"]["status"], "HOLD")

            # Neg 8: Rejected observation replayed twice
            wrong = {"observation_id": "OBS-WRONG", "feature": "THERMAL_DELTA_C", "source_id": "WRONG-SRC", "value": "4.2", "case_revision": 0, "conclusive": True, "event": "2026-10-01T12:00:00Z"}
            w1 = inv.receive_observation("CASE-STALE", wrong)
            w2 = inv.receive_observation("CASE-STALE", wrong)
            self.assertEqual(w1["outcome"], "MISSING_EVIDENCE")
            self.assertEqual(w2["outcome"], "MISSING_EVIDENCE")
            self.assertEqual(adv.get_iou_closure_count("CASE-STALE", "IOU-STALE"), 0)

    def test_neg10_missing_downstream_decision_ref_blocked(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _setup_inv(closet)
            case = inv.start_case(
                "CASE-MISS-REF", mode="joined_higher_first", goal="Missing L31 ref",
                evidence_snapshot={"THERM-01": {"discipline": "thermal", "key": "THERMAL_DELTA_C", "value": "0.0", "event": "2026-10-01T12:00:00Z"}},
                scope=["THERMAL_DELTA_C"], acceptable_sources=["THERM-02"],
                hypotheses=copy.deepcopy(HYPOTHESES), observed={},
            )
            with self.assertRaises(ValueError):
                inv.join_lower_to_higher(
                    case,
                    lower_output_ref="CASE-MISS-REF:lower:L31:r999",
                    consumer_slot="U16",
                )


if __name__ == "__main__":
    unittest.main()
