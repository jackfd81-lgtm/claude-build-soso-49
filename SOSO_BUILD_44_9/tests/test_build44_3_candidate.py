"""Build 44.3 Candidate Integration & Corrective Verification Suite."""

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TREE_ROOT = Path(__file__).resolve().parent.parent
if str(TREE_ROOT) not in sys.path:
    sys.path.insert(0, str(TREE_ROOT))

from build040_runtime.investigation import Investigation, case_block_id
from build040_runtime.standalone import local_runtime
from build44_3_advisory_adapter import AdvisoryCaseStore, AdvisoryRecord, LineRef, canonical_digest
from contract.context_envelope import ContextEnvelope, deep_freeze
from contract.functions025 import compare, conflicts, parse

ADMIN = "build44-3-candidate-admin-token-001"
AGENT = "L01"
HYPOTHESES = {"H1": {"valve:state": "OPEN"}, "H2": {"valve:state": "CLOSED"}}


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


class Build443CandidateTests(unittest.TestCase):
    def test_e01_same_event_id_contradictory_conflict(self):
        parsed = parse([
            {"source": "s1", "subject": "valve:state", "predicate": "state", "value": "OPEN", "event": "2026-10-01T12:00:00Z", "event_id": "EVT-E01"},
            {"source": "s2", "subject": "valve:state", "predicate": "state", "value": "CLOSED", "event": "2026-10-01T12:00:00Z", "event_id": "EVT-E01"},
        ])
        self.assertEqual(len(parsed["accepted"]), 2)
        pairs = compare(parsed["accepted"])
        self.assertTrue(pairs[0]["same_scope"])
        self.assertEqual(len(conflicts(pairs)), 1)

    def test_e02_distinct_event_ids_same_timestamp_no_conflict(self):
        parsed = parse([
            {"source": "s1", "subject": "valve:state", "predicate": "state", "value": "OPEN", "event": "2026-10-01T13:00:00Z", "event_id": "EVT-A"},
            {"source": "s2", "subject": "valve:state", "predicate": "state", "value": "CLOSED", "event": "2026-10-01T13:00:00Z", "event_id": "EVT-B"},
        ])
        self.assertEqual(len(parsed["accepted"]), 2)
        pairs = compare(parsed["accepted"])
        self.assertFalse(pairs[0]["same_scope"])
        self.assertEqual(conflicts(pairs), [])

        # Also verify end-to-end through Investigation
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _setup_inv(closet)
            snap = {"s1": {"discipline": "mech", "key": "valve:state", "value": "OPEN", "event": "2026-10-01T13:00:00Z", "event_id": "EVT-A"}}
            inv.start_case("CASE-E02", mode="joined_higher_first", goal="E02", evidence_snapshot=snap,
                           scope=["valve:state"], acceptable_sources=["s2"], hypotheses=copy.deepcopy(HYPOTHESES), observed={})
            inv.execute_mode("CASE-E02", hypotheses=copy.deepcopy(HYPOTHESES), observed={})
            res = inv.receive_observation("CASE-E02", {
                "observation_id": "obs-e02-b", "feature": "valve:state", "source_id": "s2",
                "value": "CLOSED", "case_revision": 0, "conclusive": True,
                "event": "2026-10-01T13:00:00Z", "event_id": "EVT-B",
            })
            self.assertEqual(res["case"]["decision"]["status"], "ABSTAIN")

    def test_e09_reused_event_id_incompatible_metadata_rejected(self):
        parsed = parse([
            {"source": "s1", "subject": "valve:state", "predicate": "state", "value": "OPEN", "event": "2026-10-01T12:00:00Z", "event_id": "EVT-E09"},
            {"source": "s2", "subject": "pump:rpm", "predicate": "state", "value": "1200", "event": "2026-10-01T14:00:00Z", "event_id": "EVT-E09"},
        ])
        self.assertEqual(len(parsed["accepted"]), 1)
        self.assertEqual(len(parsed["rejected"]), 1)
        self.assertIn("event_id_metadata_inconsistency", parsed["rejected"][0]["reason"])

    def _run_with_broken_slot(self, slot_name: str):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _setup_inv(closet)
            snap = {"s1": {"discipline": "mech", "key": "valve:state", "value": "OPEN", "event": "2026-10-01T12:00:00Z", "event_id": "EVT-1"}}
            inv.start_case("CASE-FAIL-04-16", mode="joined_higher_first", goal="Fail closed",
                           evidence_snapshot=snap, scope=["valve:state"], acceptable_sources=["s2"],
                           hypotheses=copy.deepcopy(HYPOTHESES), observed={})
            inv.execute_mode("CASE-FAIL-04-16", hypotheses=copy.deepcopy(HYPOTHESES), observed={})
            orig_exec = inv._execute

            def wrapped(case, slot_id, *args, **kwargs):
                if slot_id == slot_name:
                    return {"status": "ERROR", "result": None}
                return orig_exec(case, slot_id, *args, **kwargs)

            with patch.object(inv, "_execute", side_effect=wrapped):
                return inv.receive_observation("CASE-FAIL-04-16", {
                    "observation_id": "obs-2", "feature": "valve:state", "source_id": "s2",
                    "value": "CLOSED", "case_revision": 0, "conclusive": True,
                    "event": "2026-10-01T12:00:00Z", "event_id": "EVT-1",
                })

    def test_l04_fails_closed(self):
        res = self._run_with_broken_slot("L04")
        self.assertEqual(res["case"]["status"], "UNRESOLVED")
        self.assertIsNone(res["case"].get("decision"))

    def test_l16_fails_closed(self):
        res = self._run_with_broken_slot("L16")
        self.assertEqual(res["case"]["status"], "UNRESOLVED")
        self.assertIsNone(res["case"].get("decision"))

    def test_context_envelope_freezes_sets_and_rejects_custom_mutables(self):
        raw_set = {"a", "b"}
        env = ContextEnvelope(
            investigation_id="inv-1",
            originating_question="q",
            originating_specialty="mech",
            current_specialty="mech",
            consultation_purpose="verify",
            evidence_store={"tags": raw_set, "buf": bytearray(b"hi")},
        )
        raw_set.add("mutated")
        self.assertIsInstance(env.evidence_store["tags"], frozenset)
        self.assertEqual(env.evidence_store["tags"], frozenset({"a", "b"}))
        self.assertEqual(env.evidence_store["buf"], b"hi")

        class MutableCustom:
            pass

        with self.assertRaises(TypeError):
            deep_freeze(MutableCustom())

    def test_stage_c_save_fsyncs_parent_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "store.json"
            st = AdvisoryCaseStore(storage_path=db)
            dig = canonical_digest({"obs": "O1"})
            fsync_calls = []
            orig_fsync = os.fsync

            def spy_fsync(fd):
                fsync_calls.append(fd)
                return orig_fsync(fd)

            with patch("os.fsync", side_effect=spy_fsync):
                st.persist(AdvisoryRecord(
                    schema_version="44.3.v1", registry_version="gtml.v0.2",
                    object_id="O1", object_kind="OBSERVATION", producer="L16",
                    case_id="C1", case_revision=0, source_id="S1", observation_id="O1",
                    digest=dig, event_id="E1", event_time="2026-10-01T12:00:00Z",
                    arrival_time="2026-10-01T12:00:01Z", modality="OBSERVED",
                    availability="PRESENT", detection="DETECTED", knowledge="KNOWN",
                    authority="ZERO", line_ref=LineRef("U16", 1601, "C1", 0, 1, "O1", dig),
                ))
            self.assertGreaterEqual(len(fsync_calls), 2)  # file fd + dir fd

    def test_native_stage_c_f07_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "advisory_cool.json"
            cid = "CASE-443-007"
            with local_runtime(root, ADMIN) as (_c, closet, _l):
                inv = _setup_inv(closet)
                adv = AdvisoryCaseStore(storage_path=db, native_case_reader=inv.get_case)
                snap = {"THERM-01": {"discipline": "thermal", "key": "THERMAL_DELTA_C", "value": "0.0", "event": "2026-10-01T12:02:00Z", "event_id": "EVT-F07"}}
                inv.start_case(cid, mode="joined_higher_first", goal="F07", evidence_snapshot=snap,
                               scope=["THERMAL_DELTA_C"], acceptable_sources=["THERM-02"],
                               hypotheses={"H1": {"THERMAL_DELTA_C": "0.0"}, "H2": {"THERMAL_DELTA_C": "4.2"}}, observed={})
                case = inv.execute_mode(cid, hypotheses={"H1": {"THERMAL_DELTA_C": "0.0"}, "H2": {"THERMAL_DELTA_C": "4.2"}}, observed={})
                dur = case["durable"]
                d_s = canonical_digest({"obs": "OBS-SEED"})
                adv.persist(AdvisoryRecord(
                    schema_version="44.3.v1", registry_version="gtml.v0.2", object_id="OBS-SEED", object_kind="OBSERVATION",
                    producer="U11", case_id=cid, case_revision=0, source_id="THERM-01", observation_id="OBS-SEED", digest=d_s,
                    event_id="EVT-F07", event_time="2026-10-01T12:02:00Z", arrival_time="2026-10-01T12:00:05Z",
                    modality="OBSERVED", availability="UNKNOWN", detection="UNKNOWN", knowledge="UNKNOWN", authority="ZERO",
                    line_ref=LineRef("U16", dur["block_id"], cid, 0, dur["cool_revision"], "OBS-SEED", d_s),
                ))
                d_i = canonical_digest({"iou": "IOU-001"})
                adv.persist(AdvisoryRecord(
                    schema_version="44.3.v1", registry_version="gtml.v0.2", object_id="IOU-001", object_kind="IOU",
                    producer="U12", case_id=cid, case_revision=0, source_id="THERM-02", observation_id=None, digest=d_i,
                    event_id=None, event_time=None, arrival_time="2026-10-01T12:00:07Z",
                    modality="PREDICTED", availability="MISSING", detection="UNKNOWN", knowledge="UNKNOWN",
                    parent_refs=["OBS-SEED"], disposition="OPEN", authority="ZERO",
                    line_ref=LineRef("U16", dur["block_id"], cid, 0, dur["cool_revision"], "IOU-001", d_i),
                    payload={"iou_id": "IOU-001", "discriminator": "THERMAL_DELTA_C", "expected_source": "THERM-02"},
                ))
            with local_runtime(root, ADMIN) as (_c2, closet2, _l2):
                inv2 = _setup_inv(closet2)
                adv2 = AdvisoryCaseStore(storage_path=db, native_case_reader=inv2.get_case)
                inv2.resume_after_restart(cid, 0)
                m = inv2.receive_observation(cid, {
                    "observation_id": "OBS-MATCH", "feature": "THERMAL_DELTA_C", "source_id": "THERM-02",
                    "value": "4.2", "case_revision": 0, "conclusive": True,
                    "event": "2026-10-01T12:02:00Z", "event_id": "EVT-F07",
                })
                self.assertEqual(m["case"]["status"], "COMPLETED")
                self.assertEqual(m["case"]["decision"]["status"], "CONFLICT")
                ok = adv2.fulfill_iou("IOU-001", cid, 0, {"obs_id": "OBS-MATCH", "source_id": "THERM-02", "discriminator": "THERMAL_DELTA_C", "value": "4.2", "unit": "degC"})
                self.assertTrue(ok["closes_iou"])
                self.assertEqual(ok["closure"]["l31_ref"], "CASE-443-007:lower:L31:r1")


if __name__ == "__main__":
    unittest.main()
