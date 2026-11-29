# AI Identity: Claude | Provider: Anthropic | Model: claude-opus-5-5
# Assigned Role: Corrective implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-RC-R003 | Date: 2026-11-29 | Document Type: Regression tests | Authority: ZERO
"""R003 regression tests for defects confirmed in PH6-B449-RC-R002.

Each defect has a reproducing test and a control showing that the fix does
not bypass the governing gate or alter a factual outcome.

D1  higher_only never recorded the hypotheses/observed it was given in
    case["inputs"], so the L42 semantic closing gate blocked every valid
    higher_only SUPPORTED decision (``higher_only_missing_hypotheses_or_observed``)
    and downgraded it to ABSTAIN/UNRESOLVED.
D2  Build 44.9 added L01 (goal binding) and L42/U42 (closing review) to every
    mode. In an independent mode this crossed tiers: lower_only recorded a
    HIGHER invocation (U42) and higher_only recorded LOWER invocations (L01,
    L42), breaking the Build 43 contract "lower_only never invokes Higher /
    higher_only never invokes Lower" (passes 26/26 on 44.1.0).
D3  L01 marked a descriptive general_evaluation goal UNSUPPORTED even when the
    case supplied explicit candidate hypotheses, so a joined case whose
    hypotheses fully define the question ended ABSTAIN (unbound_goal).
D4  (negative control neg6) With candidate hypotheses supplied, L31 merged an
    unrelated same-event reading of a different entity into a compound
    ``multi_entity_evaluation`` SUPPORTED answer -- an answer to a question
    the case never asked. 44.1.0 abstains ("multiple candidate conclusions").
"""
import copy
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import contract.sab_metacognition as sab  # noqa: E402
from build040_runtime.investigation import Investigation, case_block_id  # noqa: E402
from build040_runtime.standalone import local_runtime  # noqa: E402
from contract.functions025 import sufficiency  # noqa: E402
from contract.historical_cognitive_ops import L01_interpret_goal  # noqa: E402

ADMIN = secrets.token_hex(24)
AGENT = "L01"
TOX = {
    "med:early": {"discipline": "medical", "key": "tox_screen", "value": "negative",
                  "event": "2026-01-01T02:00:00Z"},
    "med:late": {"discipline": "medical", "key": "tox_screen", "value": "positive_opioid"},
}
HYP = {"H1": {"tox_screen": "negative"}, "H2": {"tox_screen": "positive_opioid"}}
CONTRA = [
    {"source": "s1", "subject": "dog", "predicate": "state", "value": "awake",
     "scope": "default", "event": "2026-01-01T00:00:00Z"},
    {"source": "s2", "subject": "dog", "predicate": "state", "value": "asleep",
     "scope": "default", "event": "2026-01-01T00:00:00Z"},
]
COHERENT = [dict(CONTRA[0])]
THERM_HYP = {"H1": {"THERMAL_DELTA_C": "0.0"}, "H2": {"THERMAL_DELTA_C": "4.2"}}
TS = "2026-10-01T12:00:00Z"


def _inv(closet, n_blocks=4):
    for i in range(n_blocks):
        closet.suit.adapter.controller.register_block_owner(case_block_id(i), AGENT, ADMIN)
    closet.suit.authorize_agent(
        AGENT, {"memory.read", "memory.write", "task.run"},
        allowed_block_ids={case_block_id(i) for i in range(n_blocks)},
        max_payload_bytes=65536)
    return Investigation(closet, AGENT)


def _tiers(case):
    return {i["tier"] for i in case["invocations"]}


def _checkpoints(case):
    return [c["slot_id"] for c in case.get("governance_checkpoints") or []]


def _event_slots(case):
    return [e["slot_id"] for e in case["events"]]


class D1HigherOnlyInputs(unittest.TestCase):
    def test_higher_only_records_inputs_and_completes_supported(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            inv.start_case("d1", mode="higher_only", goal="decide the tox explanation",
                           evidence_snapshot=copy.deepcopy(TOX), scope=["tox_screen"])
            case = inv.execute_mode("d1", hypotheses=copy.deepcopy(HYP),
                                    observed={"tox_screen": "positive_opioid"})
            self.assertEqual(case["inputs"]["hypotheses"], HYP)
            self.assertEqual(case["inputs"]["observed"], {"tox_screen": "positive_opioid"})
            self.assertEqual(case["status"], "COMPLETED")
            self.assertEqual(case["decision"]["status"], "SUPPORTED")
            self.assertEqual(case["decision"]["answer"], "H2")
            self.assertTrue(case["sab_reviews"]["U42"]["qualified_for_completion"])

    def test_control_gate_still_blocks_higher_only_without_observed(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            inv.start_case("d1c", mode="higher_only", goal="decide the tox explanation",
                           evidence_snapshot=copy.deepcopy(TOX), scope=["tox_screen"])
            case = inv.execute_mode("d1c", hypotheses=copy.deepcopy(HYP), observed={})
            self.assertEqual(case["status"], "UNRESOLVED")
            self.assertNotEqual(case["decision"]["status"], "SUPPORTED")

    def test_control_start_case_inputs_not_erased_by_empty_call(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            inv.start_case("d1s", mode="higher_only", goal="decide the tox explanation",
                           evidence_snapshot=copy.deepcopy(TOX), scope=["tox_screen"],
                           hypotheses=copy.deepcopy(HYP), observed={"tox_screen": "positive_opioid"})
            case = inv.execute_mode("d1s")
            self.assertEqual(case["inputs"]["hypotheses"], HYP)
            self.assertEqual(case["inputs"]["observed"], {"tox_screen": "positive_opioid"})


class D2IndependentModeTierIsolation(unittest.TestCase):
    def test_lower_only_has_no_higher_invocation_and_u42_still_qualifies(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            inv.start_case("d2lo", mode="lower_only", goal="order the dog state",
                           evidence_snapshot={}, scope=["dog"])
            case = inv.execute_mode("d2lo", observations=copy.deepcopy(CONTRA))
            self.assertEqual(_tiers(case), {"LOWER"})
            self.assertEqual(case["status"], "COMPLETED")
            self.assertEqual(case["decision"]["status"], "CONFLICT")
            self.assertEqual(_checkpoints(case), ["U42"])
            self.assertEqual(case["sab_reviews"]["U42"]["execution_mode"], "direct_checkpoint_call")
            self.assertIn("qualified_for_completion", case["sab_reviews"]["U42"])
            # The journal stays truthful: the U42 execution is recorded there.
            self.assertIn("U42", _event_slots(case))

    def test_higher_only_has_no_lower_invocation(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            inv.start_case("d2ho", mode="higher_only", goal="decide the tox explanation",
                           evidence_snapshot=copy.deepcopy(TOX), scope=["tox_screen"])
            case = inv.execute_mode("d2ho", hypotheses=copy.deepcopy(HYP),
                                    observed={"tox_screen": "positive_opioid"})
            self.assertEqual(_tiers(case), {"HIGHER"})
            self.assertEqual(sorted(_checkpoints(case)), ["L01", "L42"])
            self.assertTrue(case["goal_contract"]["goal_bound"])
            for s in ("L01", "L42"):
                self.assertIn(s, _event_slots(case))

    def test_isolation_survives_restart_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with local_runtime(root, ADMIN) as (_c, closet, _l):
                inv = _inv(closet)
                inv.start_case("d2r", mode="lower_only", goal="order the dog state",
                               evidence_snapshot={}, scope=["dog"])
                case = inv.execute_mode("d2r", observations=copy.deepcopy(CONTRA))
                block_n = case["durable"]["block_id"] - 1984
                before = [i["slot_id"] for i in case["invocations"]]
            with local_runtime(root, ADMIN) as (_c2, closet2, _l2):
                inv2 = _inv(closet2)
                reopened = inv2.resume_after_restart("d2r", block_n)
                self.assertEqual(_tiers(reopened), {"LOWER"})
                self.assertEqual([i["slot_id"] for i in reopened["invocations"]], before)
                self.assertEqual(_checkpoints(reopened), ["U42"])
                self.assertEqual(reopened["status"], "COMPLETED")

    def test_control_u42_rejection_still_blocks_lower_only_completion(self):
        orig = sab.U42_final_outcome_qualification

        def rejecting(*a, **k):
            out = dict(orig(*a, **k))
            out["qualified_for_completion"] = False
            out["lifecycle"] = "UNRESOLVED"
            return out

        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            inv.start_case("d2g", mode="lower_only", goal="order the dog state",
                           evidence_snapshot={}, scope=["dog"])
            with patch.object(sab, "U42_final_outcome_qualification", rejecting):
                case = inv.execute_mode("d2g", observations=copy.deepcopy(COHERENT))
            self.assertNotEqual(case["status"], "COMPLETED")
            self.assertTrue(case["resume_point"].startswith("sab_u42_closing_gate:"))
            self.assertEqual(_tiers(case), {"LOWER"})

    def test_control_joined_modes_still_record_native_invocations(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            inv.start_case("d2j", mode="joined_lower_first", goal="determine the dog state",
                           evidence_snapshot=copy.deepcopy(TOX), scope=["tox_screen"],
                           hypotheses=copy.deepcopy(HYP), observed={})
            case = inv.execute_mode("d2j", observations=copy.deepcopy(COHERENT),
                                    hypotheses=copy.deepcopy(HYP), observed={})
            slots = [i["slot_id"] for i in case["invocations"]]
            for s in ("L01", "L31", "U16", "L42", "U42"):
                self.assertIn(s, slots)
            self.assertEqual(_checkpoints(case), [])
            self.assertEqual(case["sab_reviews"]["U42"]["execution_mode"], "native_slot_invocation")


class D3GoalBindingWithHypotheses(unittest.TestCase):
    GOAL = "Lower result consumed by Higher"

    def test_descriptive_goal_is_bound_when_hypotheses_define_the_question(self):
        gc = L01_interpret_goal(self.GOAL, case_id="d3", mode="joined_lower_first",
                                hypotheses=copy.deepcopy(HYP), observed={})
        self.assertTrue(gc["goal_bound"])
        self.assertEqual(gc["binding_status"], "FULLY_BOUND")

    def test_control_same_goal_without_hypotheses_stays_unsupported(self):
        gc = L01_interpret_goal(self.GOAL, case_id="d3c", mode="joined_lower_first",
                                hypotheses=None, observed=None)
        self.assertFalse(gc["goal_bound"])
        self.assertEqual(gc["binding_status"], "UNSUPPORTED")

    def test_joined_lower_first_coherent_supported_and_conflict_preserved(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            out = {}
            for cid, obs in (("d3a", COHERENT), ("d3b", CONTRA)):
                inv.start_case(cid, mode="joined_lower_first", goal=self.GOAL,
                               evidence_snapshot=copy.deepcopy(TOX), scope=["tox_screen"],
                               hypotheses=copy.deepcopy(HYP), observed={})
                out[cid] = inv.execute_mode(cid, observations=copy.deepcopy(obs),
                                            hypotheses=copy.deepcopy(HYP), observed={})
            self.assertEqual(out["d3a"]["decision"]["status"], "SUPPORTED")
            self.assertEqual(sorted(out["d3a"]["decision"]["presented_sources"]), ["s1"])
            self.assertEqual(out["d3b"]["decision"]["status"], "CONFLICT")


class D4Neg6NoCompoundAnswerForHypothesisCase(unittest.TestCase):
    def _rows(self):
        return [
            {"digest": "a", "subject": "ambient_temp", "predicate": "value", "value": "21.0",
             "negated": False, "scope": "default", "event": TS},
            {"digest": "b", "subject": "thermal_delta_c", "predicate": "value", "value": "4.2",
             "negated": False, "scope": "default", "event": TS},
        ]

    def _gc(self, has_hypotheses):
        return {"goal_bound": True, "goal_type": "general_evaluation",
                "has_hypotheses": has_hypotheses}

    def test_hypothesis_case_does_not_get_compound_multi_entity_answer(self):
        out = sufficiency(self._rows(), [], [], goal_contract=self._gc(True))
        self.assertNotEqual(out.get("result_type"), "multi_entity_evaluation")
        self.assertEqual(out["status"], "ABSTAIN")
        self.assertEqual(out["reason"], "multiple candidate conclusions")

    def test_control_open_evaluation_keeps_multi_entity_result(self):
        out = sufficiency(self._rows(), [], [], goal_contract=self._gc(False))
        self.assertEqual(out["status"], "SUPPORTED")
        self.assertEqual(out["result_type"], "multi_entity_evaluation")
        self.assertEqual(len(out["entity_results"]), 2)

    def test_neg6_end_to_end_abstains_without_conflict(self):
        with tempfile.TemporaryDirectory() as tmp, local_runtime(Path(tmp), ADMIN) as (_c, closet, _l):
            inv = _inv(closet)
            snap = {"THERM-01": {"discipline": "thermal", "key": "AMBIENT_TEMP", "value": "21.0", "event": TS}}
            inv.start_case("d4", mode="joined_higher_first", goal="Diff subjects",
                           evidence_snapshot=snap, scope=["THERMAL_DELTA_C"],
                           acceptable_sources=["THERM-02"], hypotheses=copy.deepcopy(THERM_HYP),
                           observed={})
            inv.execute_mode("d4", hypotheses=copy.deepcopy(THERM_HYP), observed={})
            r = inv.receive_observation("d4", {
                "observation_id": "OBS-2", "feature": "THERMAL_DELTA_C", "source_id": "THERM-02",
                "value": "4.2", "case_revision": 0, "conclusive": True, "event": TS})
            d = r["case"]["decision"]
            self.assertNotEqual(d["status"], "CONFLICT")
            self.assertEqual(d["status"], "ABSTAIN")
            self.assertNotIn("ambient_temp", str(d.get("answer")))


if __name__ == "__main__":
    unittest.main()
