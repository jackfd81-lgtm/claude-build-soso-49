"""Build 44.9 — Cognitive Integration 005 Test Suite.

Covers Steps 2–6 of PH6 BUILD 44.9 — SELF-AWARE AND 49-BRAIN INTEGRATION:
1. Negative validation-semantics regressions (evidence-ref presence != semantic
   support; nonempty evidence snapshot != verified provenance).
2. All four execution modes (lower_only, higher_only, joined_lower_first,
   joined_higher_first) with strict tier isolation and CONSUMED join proof.
3. Full 10-point end-to-end cross-examination scenario across a genuine runtime
   restart (two related entities, three time-separated observations, conflicting
   historical claim, missing measurement -> HOLD without inventing timestamp,
   Higher evidence request, unrelated observation rejected, matching observation
   resuming after restart, completed L31->U16 CONSUMED handshake, AUTH:0 advisory
   disposition with preserved provenance).
4. Sensitivity verification under changed timestamps, changed entity/relationship
   identities, and changed evidence revisions.
"""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import version
from build040_runtime.production_app import ProductionRuntime
from contract.cognitive_map import OpeningSequence, RelationshipMapper


class TestStep2ValidationSemantics(unittest.TestCase):
    def test_nonempty_snapshot_without_verified_provenance_is_not_verified(self) -> None:
        unverified_snap = {
            "obs-1": {"feature": "temp_c", "value": 115},  # missing verified & source_id
            "obs-2": {"feature": "rpm", "value": 0, "verified": False, "source_id": "s1"},
        }
        opening = OpeningSequence.check(
            "case-sem-1", "Check motor failure", ["diagnostics"], unverified_snap, [], [], "L03"
        )
        self.assertEqual(opening["evidence"]["status"], "PRESENT")
        self.assertEqual(opening["provenance"]["status"], "UNVERIFIED")
        self.assertEqual(opening["provenance"]["verified_refs"], [])
        self.assertEqual(len(opening["provenance"]["unverified_refs"]), 2)

        mixed_snap = {
            "obs-1": {"verified": True, "source_id": "sensor:1"},
            "obs-2": {"verified": False, "source_id": "sensor:2"},
        }
        opening_mixed = OpeningSequence.check(
            "case-sem-2", "Check motor", ["diagnostics"], mixed_snap, [], [], "L03"
        )
        self.assertEqual(opening_mixed["provenance"]["status"], "PARTIALLY_VERIFIED")

    def test_reference_presence_is_not_semantic_support(self) -> None:
        evidence_records = {
            "obs:temp": {"entity": "motor_A", "feature": "temperature_c", "value": 118, "verified": True},
            "obs:unver": {"entity": "motor_A", "feature": "temperature_c", "value": 65, "verified": False},
        }
        claims = [
            # Reference present, no matching semantic predicate -> REFERENCED_ONLY
            {"claim": "General mention of temperature", "source_refs": ["obs:temp"]},
            # Reference present, contradicts observed value 118 -> CONTRADICTS
            {"claim": "Motor ran cool", "entity": "motor_A", "feature": "temperature_c", "expected_value": 65, "source_refs": ["obs:temp"]},
            # Unverified evidence record -> UNVERIFIED_REF
            {"claim": "Unverified cool log", "entity": "motor_A", "feature": "temperature_c", "expected_value": 65, "source_refs": ["obs:unver"]},
            # Missing ref -> UNGROUNDED
            {"claim": "Phantom reading", "source_refs": ["obs:missing"]},
            # Verified semantic match -> SUPPORTS (advisory=True)
            {"claim": "Motor reached 118C", "entity": "motor_A", "feature": "temperature_c", "expected_value": 118, "source_refs": ["obs:temp"]},
        ]
        rels = RelationshipMapper.evaluate_claim_support(evidence_records, claims)
        by_claim = {r["claim"]: r for r in rels}

        self.assertEqual(by_claim["General mention of temperature"]["relation"], "REFERENCED_ONLY")
        self.assertFalse(by_claim["General mention of temperature"]["semantic_support_verified"])

        self.assertEqual(by_claim["Motor ran cool"]["relation"], "CONTRADICTS")
        self.assertFalse(by_claim["Motor ran cool"]["semantic_support_verified"])

        self.assertEqual(by_claim["Unverified cool log"]["relation"], "UNVERIFIED_REF")
        self.assertEqual(by_claim["Phantom reading"]["relation"], "UNGROUNDED")

        self.assertEqual(by_claim["Motor reached 118C"]["relation"], "SUPPORTS")
        self.assertTrue(by_claim["Motor reached 118C"]["semantic_support_verified"])
        self.assertTrue(by_claim["Motor reached 118C"]["advisory"])

        # Strict bare-list call also refuses to treat ref presence as SUPPORTS
        strict_bare = RelationshipMapper.map_relationships(
            ["obs:temp"], [{"claim": "Bare ref", "source_refs": ["obs:temp"]}], strict_semantic=True
        )
        self.assertEqual(strict_bare[0]["relation"], "REFERENCED_ONLY")
        self.assertFalse(strict_bare[0]["semantic_support_verified"])


class TestStep3FourModesAndStep6EndToEndCrossExamination(unittest.TestCase):
    def _base_scenario_inputs(self) -> dict:
        return {
            "goal": "Determine whether motor_A overheated before failing",
            "scope": ["motor_diagnostics", "chronology", "relationship_check"],
            "entities_input": [
                {"entity_id": "motor_A", "type": "motor"},
                {"entity_id": "bearing_B", "type": "bearing", "attached_to": "motor_A"},
            ],
            "observations": [
                {
                    "obs_id": "obs-1",
                    "source_id": "sensor:temp:1",
                    "entity": "motor_A",
                    "feature": "temperature_c",
                    "value": 72,
                    "timestamp": "2026-11-20T10:00:00Z",
                    "verified": True,
                },
                {
                    "obs_id": "obs-2",
                    "source_id": "sensor:temp:1",
                    "entity": "motor_A",
                    "feature": "temperature_c",
                    "value": 118,
                    "timestamp": "2026-11-20T10:15:00Z",
                    "verified": True,
                },
                {
                    "obs_id": "obs-3",
                    "source_id": "sensor:vib:2",
                    "entity": "bearing_B",
                    "feature": "vibration_mm_s",
                    "value": 9.4,
                    "timestamp": "2026-11-20T10:20:00Z",
                    "verified": True,
                },
            ],
            "historical_claims": [
                {
                    "claim": "Historical log claims motor_A stayed at 65C",
                    "entity": "motor_A",
                    "feature": "temperature_c",
                    "expected_value": 65,
                    "source_refs": ["obs-2"],
                }
            ],
            "required_measurement": {
                "required_feature": "failure_event",
                "entity": "motor_A",
                "allowed_sources": ["plc:fault_log"],
                "release_condition": "conclusive_verified_failure_timestamp",
            },
        }

    def test_four_execution_modes_preserve_tier_boundaries_and_terminal_rules(self) -> None:
        inp = self._base_scenario_inputs()
        with tempfile.TemporaryDirectory(prefix="ci005_modes_") as td:
            with ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                c_lo = rt.cross_examination.start_investigation(case_id="m-lower", mode="lower_only", **inp)
                self.assertEqual(c_lo["tiers_invoked"], ["LOWER"])
                self.assertEqual(c_lo["status"], "UNRESOLVED")
                # Follow-up against terminal lower_only case must remain TERMINAL
                fu_lo = rt.cross_examination.submit_observation("m-lower", {"obs_id": "x", "feature": "failure_event"})
                self.assertEqual(fu_lo["outcome"], "TERMINAL")

                c_hi = rt.cross_examination.start_investigation(case_id="m-higher", mode="higher_only", **inp)
                self.assertEqual(c_hi["tiers_invoked"], ["HIGHER"])
                self.assertEqual(c_hi["status"], "UNRESOLVED")

                c_jl = rt.cross_examination.start_investigation(case_id="m-jlower", mode="joined_lower_first", **inp)
                self.assertEqual(c_jl["tiers_invoked"], ["HIGHER", "LOWER"])
                self.assertEqual(c_jl["status"], "HOLD")

                c_jh = rt.cross_examination.start_investigation(case_id="m-jhigher", mode="joined_higher_first", **inp)
                self.assertEqual(c_jh["tiers_invoked"], ["HIGHER", "LOWER"])
                self.assertEqual(c_jh["status"], "HOLD")

    def test_ten_point_e2e_investigation_restart_and_sensitivity(self) -> None:
        inp = self._base_scenario_inputs()
        with tempfile.TemporaryDirectory(prefix="ci005_e2e_") as td:
            state_dir = Path(td) / "state"

            # Phase 1: Start investigation (points 1-6)
            with ProductionRuntime.open(state_dir=state_dir, mode="test") as rt:
                case = rt.cross_examination.start_investigation(
                    case_id="motor-case-001", mode="joined_higher_first", **inp
                )
                # 1-3: Two entities, three observations ordered by L22, conflicting claim preserved
                self.assertEqual(len(case["entities"]), 2)
                self.assertEqual(case["l22_chronology"]["ordered_obs_ids"], ["obs-1", "obs-2", "obs-3"])
                self.assertFalse(case["l22_chronology"]["timestamps_invented"])
                self.assertEqual(len(case["conflicts"]), 1)
                self.assertEqual(case["opening"]["provenance"]["status"], "VERIFIED")

                # 4-5: Missing failure_event measurement -> HOLD + Higher U11/U12 request
                self.assertEqual(case["status"], "HOLD")
                self.assertEqual(case["pending_requirement"]["required_feature"], "failure_event")
                self.assertEqual(case["pending_requirement"]["requested_by_slot"], "U11/U12")

                # 6: Unrelated observation MUST NOT release HOLD
                rej_unrel = rt.cross_examination.submit_observation(
                    "motor-case-001",
                    {
                        "obs_id": "obs-unrelated",
                        "source_id": "plc:fault_log",
                        "entity": "motor_A",
                        "feature": "ambient_humidity",
                        "value": 45,
                        "case_revision": 0,
                        "conclusive": True,
                    },
                )
                self.assertFalse(rej_unrel["consumed"])
                self.assertEqual(rej_unrel["case"]["status"], "HOLD")
                self.assertEqual(rej_unrel["case"]["revision"], 0)

                # Sensitivity (b): Changed entity identity (motor_Z != motor_A) rejected
                rej_ent = rt.cross_examination.submit_observation(
                    "motor-case-001",
                    {
                        "obs_id": "obs-wrong-entity",
                        "source_id": "plc:fault_log",
                        "entity": "motor_Z",
                        "feature": "failure_event",
                        "value": "trip",
                        "timestamp": "2026-11-20T10:30:00Z",
                        "case_revision": 0,
                        "conclusive": True,
                    },
                )
                self.assertEqual(rej_ent["outcome"], "ENTITY_MISMATCH")
                self.assertEqual(rej_ent["case"]["status"], "HOLD")

                # Sensitivity (c): Changed/stale revision (99 != 0) rejected
                rej_rev = rt.cross_examination.submit_observation(
                    "motor-case-001",
                    {
                        "obs_id": "obs-stale-rev",
                        "source_id": "plc:fault_log",
                        "entity": "motor_A",
                        "feature": "failure_event",
                        "value": "trip",
                        "timestamp": "2026-11-20T10:30:00Z",
                        "case_revision": 99,
                        "conclusive": True,
                    },
                )
                self.assertEqual(rej_rev["outcome"], "STALE_REVISION")
                self.assertEqual(rej_rev["case"]["status"], "HOLD")

            # Phase 2 (Point 8): Genuine runtime restart on same state_dir -> Points 7, 9, 10
            with ProductionRuntime.open(state_dir=state_dir, mode="test") as rt2:
                reloaded = rt2.cross_examination.load_case("motor-case-001")
                self.assertEqual(reloaded["status"], "HOLD")
                self.assertEqual(reloaded["revision"], 0)

                # 7: Matching observation after restart releases HOLD & advances revision 0 -> 1
                res = rt2.cross_examination.submit_observation(
                    "motor-case-001",
                    {
                        "obs_id": "obs-4-fail",
                        "source_id": "plc:fault_log",
                        "entity": "motor_A",
                        "feature": "failure_event",
                        "value": "thermal_trip",
                        "timestamp": "2026-11-20T10:30:00Z",
                        "case_revision": 0,
                        "verified": True,
                        "conclusive": True,
                    },
                )
                self.assertEqual(res["outcome"], "RELEASED")
                self.assertTrue(res["consumed"])
                self.assertEqual(res["new_revision"], 1)

                final_case = res["case"]
                # 9: Completed Lower-to-Higher L31->U16 consumption handshake
                self.assertEqual(final_case["status"], "COMPLETED")
                self.assertEqual(len(final_case["joins"]), 1)
                j = final_case["joins"][0]
                self.assertEqual(j["producer_slot"], "L31")
                self.assertEqual(j["consumer_slot"], "U16")
                self.assertEqual(j["status"], "CONSUMED")
                self.assertEqual(j["case_id"], "motor-case-001")
                self.assertEqual(j["case_revision"], 1)

                # 10: Final advisory disposition (AUTH:0) with preserved conflict & precedence
                self.assertEqual(final_case["authority"], 0)
                self.assertEqual(version.AUTHORITY, 0)
                self.assertEqual(final_case["causal_verdict"], "PRECEDENCE_SUPPORTED")
                self.assertEqual(final_case["final_disposition"], "CONFLICT_PRESERVED")

                # Sensitivity (a): Changed timestamps (failure at 10:05 BEFORE overheat at 10:15) changes verdict!
                rt2.cross_examination.start_investigation(case_id="motor-case-reversed-ts", mode="joined_higher_first", **inp)
                res_rev_ts = rt2.cross_examination.submit_observation(
                    "motor-case-reversed-ts",
                    {
                        "obs_id": "obs-4-early-fail",
                        "source_id": "plc:fault_log",
                        "entity": "motor_A",
                        "feature": "failure_event",
                        "value": "mechanical_snap",
                        "timestamp": "2026-11-20T10:05:00Z",  # BEFORE 10:15 overheat!
                        "case_revision": 0,
                        "verified": True,
                        "conclusive": True,
                    },
                )
                self.assertEqual(res_rev_ts["case"]["causal_verdict"], "TEMPORAL_ORDER_CONTRADICTED")


if __name__ == "__main__":
    unittest.main()
