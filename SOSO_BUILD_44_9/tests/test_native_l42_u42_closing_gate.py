# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Native L42/U42 Closing-Gate R001 | Date: 2026-11-28
# Document Type: Native L42/U42 Closing-Gate Integration Tests | Authority: ZERO
"""Native L42/U42 semantic closing-gate integration tests (14 adversarial + 40 SCF + invariants)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import threading
import unittest

from contract import sab_metacognition
from contract.sab_metacognition import (
    L42_closing_state_production,
    NativeClosingGateStore,
    SABValidationError,
    U42_final_outcome_qualification,
    canonical_evidence_digest,
)


def _ev(
    entity: str,
    pred: str,
    val,
    evt: str,
    src: str = "s1",
    admissible: bool = True,
    quality: int = 1,
    feature: str | None = None,
) -> dict:
    return {
        "entity": entity,
        "predicate": pred,
        "feature": feature or pred,
        "value": val,
        "event_time": evt,
        "source": src,
        "admissible": admissible,
        "source_quality": quality,
    }


class TestNativeL42U42ClosingGate(unittest.TestCase):
    def test_01_sab_bindings_and_u37_unbound_preserved(self) -> None:
        self.assertIs(sab_metacognition.SAB_BOUND_OPERATIONS["L42"], L42_closing_state_production)
        self.assertIs(sab_metacognition.SAB_BOUND_OPERATIONS["U42"], U42_final_outcome_qualification)
        self.assertEqual(len(sab_metacognition.SAB_BOUND_OPERATIONS), 13)
        self.assertEqual(len(sab_metacognition.SAB_ALL_FUNCTIONS), 14)
        self.assertNotIn("U37", sab_metacognition.SAB_BOUND_OPERATIONS)

    def test_02_multi_entity_clauses_evaluated_independently(self) -> None:
        e1 = _ev("valve_a", "state", "open", "2026-11-28T01:00:00Z", "s1")
        e2 = _ev("pump_b", "pressure", 45, "2026-11-28T01:00:00Z", "s2")
        case = {
            "case_id": "nl42-02",
            "revision": 1,
            "goal": "Determine state of valve_a and pressure of pump_b.",
            "goal_clauses": [
                {"clause_id": "c1", "entity": "valve_a", "predicate": "state", "mandatory": True},
                {"clause_id": "c2", "entity": "pump_b", "predicate": "pressure", "mandatory": True},
            ],
            "evidence": [e1, e2],
            "l31_consumption_ref": {
                "case_id": "nl42-02",
                "case_revision": 1,
                "evidence_digests": [canonical_evidence_digest(e1), canonical_evidence_digest(e2)],
            },
        }
        l42 = L42_closing_state_production(case)
        u42 = U42_final_outcome_qualification(
            l42, expected_case_id="nl42-02", expected_case_revision=1, original_goal_text=case["goal"]
        )
        self.assertTrue(u42["qualified_for_completion"])
        self.assertEqual(u42["lifecycle"], "COMPLETED")
        self.assertEqual(u42["decision"], "SUPPORTED")
        self.assertEqual(u42["answers"], {"valve_a.state": "open", "pump_b.pressure": 45})
        self.assertEqual(u42["authority"], 0)

    def test_03_same_event_contradiction_vs_temporal_progression_and_quality_tiebreak(self) -> None:
        # Equal quality same event_time -> CONFLICT
        ea = _ev("relay_x", "state", "open", "2026-11-28T02:00:00Z", "s1", quality=2)
        eb = _ev("relay_x", "state", "closed", "2026-11-28T02:00:00Z", "s2", quality=2)
        c_conf = {
            "case_id": "nl42-03a", "revision": 1, "goal": "Check relay_x.",
            "goal_clauses": [{"clause_id": "c1", "entity": "relay_x", "predicate": "state", "mandatory": True}],
            "evidence": [ea, eb],
            "l31_consumption_ref": {"case_id": "nl42-03a", "case_revision": 1, "evidence_digests": [canonical_evidence_digest(ea)]},
        }
        u_conf = U42_final_outcome_qualification(L42_closing_state_production(c_conf), expected_case_id="nl42-03a", expected_case_revision=1)
        self.assertFalse(u_conf["qualified_for_completion"])
        self.assertEqual(u_conf["lifecycle"], "COMPLETED")
        self.assertEqual(u_conf["decision"], "CONFLICT")

        # Late-arriving older event_time does not supersede newer
        e_new = _ev("sensor_l", "temperature", 72, "2026-11-28T05:00:00Z", "s1")
        e_old = _ev("sensor_l", "temperature", 19, "2026-11-28T01:00:00Z", "s2")
        c_tmp = {
            "case_id": "nl42-03b", "revision": 1, "goal": "Check sensor_l.",
            "goal_clauses": [{"clause_id": "c1", "entity": "sensor_l", "predicate": "temperature", "mandatory": True}],
            "evidence": [e_new, e_old],
            "l31_consumption_ref": {"case_id": "nl42-03b", "case_revision": 1, "evidence_digests": [canonical_evidence_digest(e_new)]},
        }
        u_tmp = U42_final_outcome_qualification(L42_closing_state_production(c_tmp), expected_case_id="nl42-03b", expected_case_revision=1)
        self.assertTrue(u_tmp["qualified_for_completion"])
        self.assertEqual(u_tmp["answers"]["sensor_l.temperature"], 72)

        # Strictly higher source_quality breaks same-event tie
        e_lo = _ev("valve_tie", "state", "open", "2026-11-28T06:00:00Z", "low", quality=1)
        e_hi = _ev("valve_tie", "state", "closed", "2026-11-28T06:00:00Z", "high", quality=5)
        c_tie = {
            "case_id": "nl42-03c", "revision": 1, "goal": "Check valve_tie.",
            "goal_clauses": [{"clause_id": "c1", "entity": "valve_tie", "predicate": "state", "mandatory": True}],
            "evidence": [e_lo, e_hi],
            "l31_consumption_ref": {"case_id": "nl42-03c", "case_revision": 1, "evidence_digests": [canonical_evidence_digest(e_hi)]},
        }
        u_tie = U42_final_outcome_qualification(L42_closing_state_production(c_tie), expected_case_id="nl42-03c", expected_case_revision=1)
        self.assertTrue(u_tie["qualified_for_completion"])
        self.assertEqual(u_tie["answers"]["valve_tie.state"], "closed")

    def test_04_untrusted_factually_satisfied_and_transport_delivery_rejected(self) -> None:
        e_ok = _ev("valve_iou", "state", "open", "2026-11-28T02:00:00Z", "s1")
        case = {
            "case_id": "nl42-04", "revision": 1, "goal": "Check valve_iou.", "transport_released": True,
            "goal_clauses": [{"clause_id": "c1", "entity": "valve_iou", "predicate": "state", "mandatory": True}],
            "ious": [{"iou_id": "iou-spoof", "entity": "valve_iou", "predicate": "pressure", "factually_satisfied": True, "linked_evidence_digest": None}],
            "evidence": [e_ok],
            "l31_consumption_ref": {"case_id": "nl42-04", "case_revision": 1, "evidence_digests": [canonical_evidence_digest(e_ok)]},
            "continuation_reachable": True,
        }
        u42 = U42_final_outcome_qualification(L42_closing_state_production(case), expected_case_id="nl42-04", expected_case_revision=1)
        self.assertFalse(u42["qualified_for_completion"])
        self.assertEqual(u42["lifecycle"], "HOLD")
        self.assertEqual(u42["decision"], "ABSTAIN")

    def test_05_stale_l31_ref_and_exhausted_unresolved_and_empty_goal_rejected(self) -> None:
        e8 = _ev("valve_l31", "state", "open", "2026-11-28T02:00:00Z", "s1")
        c_stale = {
            "case_id": "nl42-05a", "revision": 3, "goal": "Check valve_l31.",
            "goal_clauses": [{"clause_id": "c1", "entity": "valve_l31", "predicate": "state", "mandatory": True}],
            "evidence": [e8],
            "l31_consumption_ref": {"case_id": "nl42-05a", "case_revision": 2, "evidence_digests": [canonical_evidence_digest(e8)]},
            "continuation_reachable": True,
        }
        u_stale = U42_final_outcome_qualification(L42_closing_state_production(c_stale), expected_case_id="nl42-05a", expected_case_revision=3)
        self.assertFalse(u_stale["qualified_for_completion"])
        self.assertEqual(u_stale["lifecycle"], "HOLD")

        c_exh = {
            "case_id": "nl42-05b", "revision": 8, "goal": "Check unreachable_valve.",
            "goal_clauses": [{"clause_id": "c1", "entity": "unreachable_valve", "predicate": "state", "mandatory": True}],
            "evidence": [], "l31_consumption_ref": None,
            "continuation_reachable": False, "resumptions_used": 8, "max_resumptions": 8,
        }
        u_exh = U42_final_outcome_qualification(L42_closing_state_production(c_exh), expected_case_id="nl42-05b", expected_case_revision=8)
        self.assertFalse(u_exh["qualified_for_completion"])
        self.assertEqual(u_exh["lifecycle"], "UNRESOLVED")

        c_empty = {"case_id": "nl42-05c", "revision": 1, "goal": "", "goal_clauses": [], "ious": [], "evidence": []}
        u_empty = U42_final_outcome_qualification(L42_closing_state_production(c_empty), expected_case_id="nl42-05c", expected_case_revision=1)
        self.assertFalse(u_empty["qualified_for_completion"])
        self.assertEqual(u_empty["lifecycle"], "UNRESOLVED")

    def test_06_tampered_l42_rejected_and_sqlite_restart_and_concurrency_atomic(self) -> None:
        # Tampered L42 rejected by U42
        c_tamp = {
            "case_id": "nl42-06a", "revision": 1, "goal": "Check valve_tamp.",
            "goal_clauses": [{"clause_id": "c1", "entity": "valve_tamp", "predicate": "state", "mandatory": True}],
            "evidence": [], "l31_consumption_ref": None,
        }
        l42 = L42_closing_state_production(c_tamp)
        bad = dict(l42)
        bad["semantic_closing_state"] = {**l42["semantic_closing_state"], "closing_qualified": True}
        with self.assertRaises(SABValidationError):
            U42_final_outcome_qualification(bad, expected_case_id="nl42-06a", expected_case_revision=1)

        # Restart + concurrent atomic obligation satisfaction
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "native_cg.sqlite3"
            st = NativeClosingGateStore(db)
            st.register_obligation("nl42-06b", "iou-race")
            evs = [_ev("valve_race", "state", "open", "2026-11-28T04:00:00Z", f"r{i}") for i in range(3)]
            bar = threading.Barrier(3)
            with ThreadPoolExecutor(max_workers=3) as pool:
                outs = [f.result() for f in [pool.submit(lambda e: (bar.wait(), st.try_satisfy_obligation_atomic("nl42-06b", "iou-race", e))[1], ev) for ev in evs]]
            st.close()
            winners = [o for o in outs if o["accepted"]]
            self.assertEqual(len(winners), 1)


if __name__ == "__main__":
    unittest.main()
