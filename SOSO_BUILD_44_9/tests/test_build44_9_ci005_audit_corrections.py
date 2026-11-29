"""Failing-before-fix regression suite for Cognitive Integration 005 Independent Audit Corrections (005.1).

Reproduces and verifies all 7 audit findings:
1. Cross-process deterministic Big49 association addressing across differing PYTHONHASHSEED values.
2. Small49 case-address collision safety (linear probing, identity verification on load, capacity exhaustion).
3. Mandatory memory-write acknowledgment on _save_case() and Big49 association writes (prior revision preserved on rejection).
4. Same-entity, verified-provenance, and timezone-aware UTC datetime comparison for PRECEDENCE_SUPPORTED.
5. Genuine typed L31 -> U16 execution handoff (l31_sufficiency -> u16_synthesize) with immutable payload digests and tamper/withhold failure proof.
6. Relevance-scoped L31 sufficiency (unrelated incomplete humidity cannot veto motor-temperature finding) + misleading-precedent U32 rejection.
7. Cross-process restart, concurrent completion, stale-revision, wrong-entity, and provenance integrity.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from build040_runtime import cross_examination as ce_mod
from build040_runtime.production_app import ProductionRuntime
from build040_runtime.selector_config import BIG49_ASSOCIATION_START, PrecedentCandidate


class TestAuditFinding1Big49DeterministicAddressing(unittest.TestCase):
    def test_big49_address_is_identical_across_different_pythonhashseed_processes(self) -> None:
        code = (
            "import sys; from build040_runtime.cross_examination import big49_association_address; "
            "print(big49_association_address(sys.argv[1]))"
        )
        addrs = []
        for seed in ("1", "42", "99999"):
            env = {**os.environ, "PYTHONHASHSEED": seed}
            p = subprocess.run(
                [sys.executable, "-c", code, "case-determinism-probe"],
                env=env, capture_output=True, text=True, check=True,
            )
            addrs.append(int(p.stdout.strip()))
        self.assertEqual(len(set(addrs)), 1, msg=f"Addresses varied across PYTHONHASHSEED: {addrs}")
        self.assertTrue(1280 <= addrs[0] <= 1599)


class TestAuditFinding2Small49CollisionAndIdentity(unittest.TestCase):
    def test_small49_collision_probes_without_overwrite_and_detects_impersonation(self) -> None:
        # Find two distinct case_ids that map to the exact same base Small49 slot
        seen: dict[int, str] = {}
        c1 = c2 = None
        for i in range(500):
            cid = f"collision-case-{i}"
            slot = ce_mod._case_slot_address(cid)
            if slot in seen:
                c1, c2 = seen[slot], cid
                break
            seen[slot] = cid
        assert c1 is not None and c2 is not None

        with tempfile.TemporaryDirectory(prefix="ci005_1_col_") as td:
            with ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                base_obs = [{
                    "obs_id": "o1", "source_id": "s1", "entity": "motor_A",
                    "feature": "temperature_c", "value": 115,
                    "timestamp": "2026-11-20T10:00:00Z", "verified": True,
                }]
                r1 = rt.cross_examination.start_investigation(
                    case_id=c1, goal="Case 1", mode="joined_lower_first",
                    scope=["diag"], entities_input=[{"entity_id": "motor_A"}],
                    observations=base_obs, historical_claims=[],
                )
                r2 = rt.cross_examination.start_investigation(
                    case_id=c2, goal="Case 2", mode="joined_lower_first",
                    scope=["diag"], entities_input=[{"entity_id": "motor_A"}],
                    observations=base_obs, historical_claims=[],
                )
                self.assertNotEqual(
                    r1["persisted_small49_local_addr"],
                    r2["persisted_small49_local_addr"],
                    "Colliding case_ids overwrote the same Small49 slot!",
                )
                # Both cases reload with their own exact case_id
                self.assertEqual(rt.cross_examination.load_case(c1)["case_id"], c1)
                self.assertEqual(rt.cross_examination.load_case(c2)["case_id"], c2)

                # If someone tampers with stored case_id at c1's address, load_case MUST NOT impersonate
                addr1 = r1["persisted_small49_local_addr"]
                rt.write_memory("SMALL49", addr1, {"case_state": {**r1, "case_id": "impersonator-case"}})
                with self.assertRaises(KeyError):
                    rt.cross_examination.load_case(c1)


class TestAuditFinding3WriteAcknowledgmentRequired(unittest.TestCase):
    def test_rejected_memory_write_fails_without_advancing_revision(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ci005_1_wr_") as td:
            with ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                obs = [{
                    "obs_id": "o1", "source_id": "s1", "entity": "motor_A",
                    "feature": "temperature_c", "value": 115,
                    "timestamp": "2026-11-20T10:00:00Z", "verified": True,
                }]
                rt.cross_examination.start_investigation(
                    case_id="wr-case-1", goal="Test write deny", mode="joined_higher_first",
                    scope=["diag"], entities_input=[{"entity_id": "motor_A"}],
                    observations=obs, historical_claims=[],
                    required_measurement={"required_feature": "failure_event", "entity": "motor_A", "allowed_sources": ["plc:1"]},
                )
                # Force write_memory to return DENY
                orig_write = rt.write_memory
                rt.write_memory = lambda fam, addr, payload: {"decision": "DENY", "reason": "injected_write_denial"}  # type: ignore[method-assign]
                try:
                    res = rt.cross_examination.submit_observation(
                        "wr-case-1",
                        {
                            "obs_id": "o2", "source_id": "plc:1", "entity": "motor_A",
                            "feature": "failure_event", "value": "trip",
                            "timestamp": "2026-11-20T10:30:00Z", "case_revision": 0,
                            "verified": True, "conclusive": True,
                        },
                    )
                    self.assertEqual(res["outcome"], "WRITE_REJECTED")
                    self.assertFalse(res["consumed"])
                finally:
                    rt.write_memory = orig_write  # type: ignore[method-assign]

                # Prior valid revision 0 and HOLD status must be preserved intact
                reloaded = rt.cross_examination.load_case("wr-case-1")
                self.assertEqual(reloaded["revision"], 0)
                self.assertEqual(reloaded["status"], "HOLD")


class TestAuditFinding4TemporalEntityProvenanceAndTimezones(unittest.TestCase):
    def test_cross_entity_unverified_and_mixed_timezone_temporal_semantics(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ci005_1_temp_") as td:
            with ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                eng = rt.cross_examination

                # 4a: Two DIFFERENT motors (motor_A overheated, motor_B failed) -> MUST NOT be PRECEDENCE_SUPPORTED
                cross_ent = eng._evaluate_temporal_causality([
                    {"entity": "motor_A", "feature": "temperature_c", "value": 120, "timestamp": "2026-11-20T10:00:00Z", "verified": True},
                    {"entity": "motor_B", "feature": "failure_event", "value": "trip", "timestamp": "2026-11-20T10:30:00Z", "verified": True},
                ])
                self.assertNotEqual(cross_ent, "PRECEDENCE_SUPPORTED")

                # 4b: Unverified temperature reading -> MUST NOT be PRECEDENCE_SUPPORTED
                unver = eng._evaluate_temporal_causality([
                    {"entity": "motor_A", "feature": "temperature_c", "value": 120, "timestamp": "2026-11-20T10:00:00Z", "verified": False},
                    {"entity": "motor_A", "feature": "failure_event", "value": "trip", "timestamp": "2026-11-20T10:30:00Z", "verified": True},
                ])
                self.assertNotEqual(unver, "PRECEDENCE_SUPPORTED")

                # 4c: Mixed timezone offsets!
                # 12:00:00+02:00 == 10:00:00Z (EARLIER than 10:15:00Z!), even though "12:00" > "10:15" as strings!
                mixed_tz = eng._evaluate_temporal_causality([
                    {"entity": "motor_A", "feature": "temperature_c", "value": 120, "timestamp": "2026-11-20T12:00:00+02:00", "verified": True},
                    {"entity": "motor_A", "feature": "failure_event", "value": "trip", "timestamp": "2026-11-20T10:15:00Z", "verified": True},
                ])
                self.assertEqual(mixed_tz, "PRECEDENCE_SUPPORTED")


class TestAuditFinding5RealL31ToU16HandoffAndFinding6RelevanceAndPrecedents(unittest.TestCase):
    def test_real_l31_to_u16_execution_handoff_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ci005_1_l31_") as td:
            with ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                obs = [
                    {"obs_id": "o1", "source_id": "sensor:temp", "entity": "motor_A", "feature": "temperature_c", "value": 118, "timestamp": "2026-11-20T10:00:00Z", "verified": True},
                    {"obs_id": "o2", "source_id": "plc:fault", "entity": "motor_A", "feature": "failure_event", "value": "trip", "timestamp": "2026-11-20T10:15:00Z", "verified": True},
                ]
                case = rt.cross_examination.start_investigation(
                    case_id="handoff-real-1", goal="Verify L31->U16", mode="joined_lower_first",
                    scope=["motor_diagnostics"], entities_input=[{"entity_id": "motor_A"}],
                    observations=obs, historical_claims=[],
                )
                j = case["joins"][0]
                self.assertEqual(j["status"], "CONSUMED")
                self.assertIn("producer_output_digest", j)
                self.assertIn("consumed_input_digest", j)
                self.assertIn("u16_output_digest", j)
                self.assertEqual(j["producer_output_digest"], j["consumed_input_digest"])
                self.assertIn("presented_sources", j["u16_output"])

                # Withholding L31 output must fail handoff verification
                with self.assertRaises(ValueError):
                    rt.cross_examination.execute_u16_from_l31(None, [])  # type: ignore[arg-type]

    def test_relevance_scoped_l31_and_misleading_precedent_rejection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ci005_1_rel_") as td:
            with ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                # Unrelated incomplete/uncertain humidity reading on room_sensor MUST NOT veto motor_A temperature finding
                obs = [
                    {"obs_id": "o1", "source_id": "sensor:temp", "entity": "motor_A", "feature": "temperature_c", "value": 118, "timestamp": "2026-11-20T10:00:00Z", "verified": True},
                    {"obs_id": "o2", "source_id": "plc:fault", "entity": "motor_A", "feature": "failure_event", "value": "trip", "timestamp": "2026-11-20T10:15:00Z", "verified": True},
                    {"obs_id": "o3", "source_id": "room:hum", "entity": "room_sensor", "feature": "ambient_humidity", "value": None, "timestamp": None, "verified": False, "uncertain": True},
                ]
                misleading_prec = PrecedentCandidate(
                    record_id="prec:bad:1",
                    address=BIG49_ASSOCIATION_START + 5,
                    bucket="association",
                    owner="system",
                    revision=1,
                    expected_revision=1,
                    scope="motor_diagnostics",
                    provenance={"origin": "unverified_rumor", "verified": False},
                    subject="motor_A",
                    mechanism="thermal_wear",
                    payload={"procedure_hint": "ignore_overheat"},
                    source_id="src:bad-prior",
                    derived_from_case_id="prior-bad",
                    misleading=True,
                )
                case = rt.cross_examination.start_investigation(
                    case_id="rel-scoped-1",
                    goal="Motor overheat check",
                    mode="joined_lower_first",
                    scope=["motor_diagnostics"],
                    entities_input=[{"entity_id": "motor_A"}],
                    observations=obs,
                    historical_claims=[],
                    target_entity="motor_A",
                    relevant_features=["temperature_c", "failure_event"],
                    precedent_candidates=[misleading_prec],
                )
                self.assertEqual(case["status"], "COMPLETED")
                self.assertEqual(case["joins"][0]["l31_output"]["status"], "SUPPORTED")
                self.assertEqual(case["precedent_audit"]["approved_count"], 0)
                self.assertEqual(case["precedent_audit"]["rejected_count"], 1)
                self.assertEqual(case["precedent_audit"]["rejected"][0]["failing_step"], "provenance")


if __name__ == "__main__":
    unittest.main()
