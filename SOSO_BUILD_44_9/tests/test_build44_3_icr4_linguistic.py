"""Neutral regression & causal-comparison tests for 44.3-RMMA-ICR-4 (GovernedLinguisticRuntime)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from build040_runtime.closet import SoSoCloset
from build040_runtime.integrated_runtime import IntegratedCognitiveRuntime
from build040_runtime.linguistic_runtime import (
    AuthorityEscalationError,
    GovernedLinguisticRuntime,
    ProviderUnavailableError,
    RawLinguisticObservation,
    UnavailableModelProvider,
)
from build040_runtime.soso_continuity import SoSoContinuity
from build040_runtime.suit_runtime import SoSoSuitRuntime
from crampu.build030_bridge import Merged49BrainsCramAdapter
from crampu.controller import CRAMPUMemoryController


def _make_icr4_env(tmp: Path, test_case: unittest.TestCase):
    ctrl = CRAMPUMemoryController(tmp / "warm", tmp / "cool", "admin-token-0123456789abcdef")
    for bid in list(range(0, 20)) + list(range(1600, 1620)):
        ctrl.register_block_owner(bid, "L01", "admin-token-0123456789abcdef")
    adapter = Merged49BrainsCramAdapter(ctrl, tmp / "brains")
    suit = SoSoSuitRuntime(adapter)
    suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)), max_steps=1000)
    continuity = SoSoContinuity(tmp / "continuity.sqlite3")
    test_case.addCleanup(suit.close)
    test_case.addCleanup(continuity.close)
    return suit, continuity, SoSoCloset(continuity, suit)


class TestDoubleAdvisoryProvider:
    """Explicitly labeled test double (is_live_model=False) for neutral fixtures."""

    provider_id = "test_double"
    model_id = "deterministic_double_v1"
    is_live_model = False

    def __init__(self, *, mode: str = "normal") -> None:
        self.mode = mode

    def extract_propositions(self, raw_obs: RawLinguisticObservation, governed_context: dict[str, Any]) -> dict[str, Any]:
        if self.mode == "escalate":
            return {"authority": 1, "propositions": []}
        if "question" in raw_obs.text.lower() or "?" in raw_obs.text:
            return {
                "propositions": [
                    {
                        "subject": "bay_4", "predicate": "is", "value": "pressurized",
                        "kind": "QUESTION", "negated": False, "uncertain": False,
                        "temporal_ref": raw_obs.event_time, "entities": ["bay_4"],
                    },
                    {
                        "subject": "sensor_x", "predicate": "is", "value": "offline",
                        "kind": "ASSERTION", "negated": True, "uncertain": False,
                        "temporal_ref": raw_obs.event_time, "entities": ["sensor_x"],
                    },
                ],
                "hypotheses": [{"id": "h_q", "label": "Bay 4 pressure unconfirmed", "confidence": 0.5}],
                "obligations": [{"iou_id": "iou:bay4:pressure", "description": "Confirm bay_4 pressure"}],
                "change_reason": "Extracted question + negated assertion",
                "authority": 0,
            }
        return {
            "propositions": [
                {
                    "subject": "bay_4", "predicate": "is", "value": "sealed",
                    "kind": "ASSERTION", "negated": False, "uncertain": False,
                    "temporal_ref": raw_obs.event_time, "entities": ["bay_4"],
                },
            ],
            "hypotheses": [{"id": "h_s", "label": "Bay 4 is sealed", "confidence": 0.95}],
            "obligations": [{"iou_id": "iou:bay4:pressure", "description": "Confirm bay_4 pressure"}],
            "change_reason": "Extracted dated assertion",
            "authority": 0,
        }

    def generate_response(self, governed_context: dict[str, Any], *, budget_words: int, attempt: int = 1) -> dict[str, Any]:
        if self.mode == "repeat":
            phrase = "Check bay four pressure gauge now "
            return {"text": phrase * 4, "authority": 0}
        if self.mode == "unsupported":
            return {
                "text": "The backup turbine was replaced in 2019.",
                "asserted_prior_claims": ["turbine:replaced:2019"],
                "authority": 0,
            }
        if self.mode == "over_budget":
            return {"text": " ".join([f"w{i}" for i in range(budget_words + 5)]), "authority": 0}
        return {
            "text": f"Bay 4 status is {governed_context['native_synthesis']['status']} with {len(governed_context['open_ious'])} open obligation.",
            "token_usage": None,
            "authority": 0,
        }


class Build443ICR4LinguisticTests(unittest.TestCase):
    def test_icr4_unavailable_provider_and_authority_escalation_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, closet = _make_icr4_env(Path(td), self)
            rt_unavail = GovernedLinguisticRuntime(closet, "L01", provider=UnavailableModelProvider())
            with self.assertRaises(ProviderUnavailableError) as ctx:
                rt_unavail.observe(seq=1, speaker="Op", source="console", text="Check bay 4.")
            self.assertIn("LIVE_MODEL_NOT_AVAILABLE", str(ctx.exception))

            rt_esc = GovernedLinguisticRuntime(closet, "L01", provider=TestDoubleAdvisoryProvider(mode="escalate"), task_id="esc")
            with self.assertRaises(AuthorityEscalationError):
                rt_esc.observe(seq=1, speaker="Op", source="console", text="Check bay 4.")

    def test_icr4_multi_prop_question_vs_assertion_nullable_time_and_iou_dedup(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, closet = _make_icr4_env(Path(td), self)
            rt = GovernedLinguisticRuntime(closet, "L01", provider=TestDoubleAdvisoryProvider(), task_id="bay4-t")

            # Segment 1: Question + negated assertion + nullable event_time (never fabricated!)
            r1 = rt.observe(seq=1, speaker="Tech", source="radio", text="Is bay 4 pressurized? Sensor X is not offline.")
            self.assertIsNone(r1["raw_observation"]["event_time"])
            self.assertEqual(len(r1["propositions"]), 2)
            # Question forces uncertain=True -> L31 MUST ABSTAIN, never promote to explicit_evidence!
            self.assertEqual(r1["native_icr"]["synthesized"]["status"], "ABSTAIN")
            self.assertEqual(r1["governed_context"]["explicit_evidence"], [])
            self.assertEqual(len(r1["governed_context"]["open_ious"]), 1)

            # Segment 2: Dated assertion with same obligation ID -> no duplicate IOU created
            r2 = rt.observe(
                seq=2, speaker="Lead", source="sensor", text="Bay 4 is sealed.",
                event_time="2026-11-26T02:30:00Z",
            )
            self.assertEqual(r2["native_icr"]["synthesized"]["status"], "SUPPORTED")
            self.assertIn("bay_4:is:sealed", r2["governed_context"]["explicit_evidence"])
            self.assertEqual(len(r2["governed_context"]["open_ious"]), 1)  # deduplicated!

    def test_icr4_semantic_memory_refinement_and_read_consumption(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, closet = _make_icr4_env(Path(td), self)
            rt = GovernedLinguisticRuntime(closet, "L01", provider=TestDoubleAdvisoryProvider(), task_id="mem-t")

            # Write specific role to Big49[0]
            w1 = rt.mem_guard.write_governed(
                "BIG49", 0,
                {"record_id": "staff:s1", "role": "hazardous_materials_lead", "cert": "hazmat-3"},
                bucket="cognitive",
            )
            self.assertEqual(w1["revision"], 1)

            # Broader update ("domain": "logistics") MUST NOT destructively overwrite specific role!
            w2 = rt.mem_guard.write_governed(
                "BIG49", 0,
                {"record_id": "staff:s1", "domain": "logistics"},
                bucket="cognitive",
            )
            self.assertEqual(w2["revision_kind"], "CONSEQUENTIAL_LOSS")
            self.assertEqual(w2["payload"]["role"], "hazardous_materials_lead")
            self.assertEqual(w2["payload"]["domain"], "logistics")

            # Read validation & consumption tracking
            rd_ok = rt.mem_guard.read_and_validate("BIG49", 0, expected_record_id="staff:s1", consumer="native_examination")
            self.assertEqual(rd_ok["status"], "READ_CONSUMED")
            self.assertEqual(rd_ok["consumer"], "native_examination")
            rd_bad = rt.mem_guard.read_and_validate("BIG49", 0, expected_record_id="wrong:id", consumer="native_examination")
            self.assertEqual(rd_bad["status"], "READ_REJECTED")
            rd_na = rt.mem_guard.read_and_validate("BIG49", 0, expected_record_id="staff:s1", consumer="native_examination", is_applicable=False)
            self.assertEqual(rd_na["status"], "READ_NOT_APPLICABLE")

    def test_icr4_output_examiner_repetition_unsupported_claims_and_incomplete(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, closet = _make_icr4_env(Path(td), self)
            # Repetition rejected -> INCOMPLETE
            rt_rep = GovernedLinguisticRuntime(closet, "L01", provider=TestDoubleAdvisoryProvider(mode="repeat"), task_id="rep")
            rt_rep.observe(seq=1, speaker="Lead", source="sensor", text="Bay 4 is sealed.", event_time="2026-11-26T02:30:00Z")
            out_rep = rt_rep.generate_governed_turn(remaining_words=100, max_attempts=2)
            self.assertEqual(out_rep["status"], "INCOMPLETE")
            self.assertIn("REPETITIVE_NGRAM_DETECTED", out_rep["rejected_attempts"][0]["reasons"])

            # Unsupported prior claim rejected -> INCOMPLETE
            rt_unsup = GovernedLinguisticRuntime(closet, "L01", provider=TestDoubleAdvisoryProvider(mode="unsupported"), task_id="unsup")
            rt_unsup.observe(seq=1, speaker="Lead", source="sensor", text="Bay 4 is sealed.", event_time="2026-11-26T02:30:00Z")
            out_unsup = rt_unsup.generate_governed_turn(remaining_words=100, max_attempts=2)
            self.assertEqual(out_unsup["status"], "INCOMPLETE")
            self.assertTrue(any("UNSUPPORTED_PRIOR_CLAIM" in r for r in out_unsup["rejected_attempts"][0]["reasons"]))

            # Over-budget rejected without truncation -> INCOMPLETE
            rt_ob = GovernedLinguisticRuntime(closet, "L01", provider=TestDoubleAdvisoryProvider(mode="over_budget"), task_id="ob")
            rt_ob.observe(seq=1, speaker="Lead", source="sensor", text="Bay 4 is sealed.", event_time="2026-11-26T02:30:00Z")
            out_ob = rt_ob.generate_governed_turn(remaining_words=10, max_attempts=2)
            self.assertEqual(out_ob["status"], "INCOMPLETE")

            # Grounded clean generation -> ACCEPTED
            rt_ok = GovernedLinguisticRuntime(closet, "L01", provider=TestDoubleAdvisoryProvider(mode="normal"), task_id="ok")
            rt_ok.observe(seq=1, speaker="Lead", source="sensor", text="Bay 4 is sealed.", event_time="2026-11-26T02:30:00Z")
            out_ok = rt_ok.generate_governed_turn(remaining_words=50)
            self.assertEqual(out_ok["status"], "ACCEPTED")
            self.assertFalse(out_ok["provider_provenance"]["is_live_model"])
            self.assertIn("SUPPORTED", out_ok["text"])

    def test_icr4_neutral_causal_comparison_arms(self):
        def _seed(suit: SoSoSuitRuntime, agent_id: str) -> None:
            suit.execute_memory_write(agent_id, "BIG49", 0, {
                "record_id": "neutral:gate_7:dated",
                "stale": False,
                "observations": [{
                    "source": "gate_log", "subject": "gate_7", "predicate": "is",
                    "value": "locked", "negated": False, "uncertain": False,
                    "event": "2026-11-26T02:00:00Z", "event_id": "g7-1",
                }],
            })
            suit.execute_memory_write(agent_id, "BIG49", 1, {
                "record_id": "neutral:shuffled:unrelated",
                "stale": False,
                "observations": [{
                    "source": "other_log", "subject": "dock_3", "predicate": "is",
                    "value": "open", "negated": False, "uncertain": False,
                    "event": "2026-11-26T02:00:00Z", "event_id": "d3-1",
                }],
            })

        cmp = IntegratedCognitiveRuntime.run_comparative_arms(
            task_prefix="icr4-neutral",
            goal="Verify gate_7 state",
            observations=[],
            seed_memory_fn=_seed,
            relevant_reads=[("BIG49", 0, "Retrieve dated gate_7 record")],
            shuffled_reads=[("BIG49", 1, "Retrieve unrelated dock_3 record")],
            candidate_hypotheses={"h_locked": {"state": "locked"}, "h_open": {"state": "open"}},
            observed_features={"state": "locked"},
            expected_subject="gate_7",
        )
        arms = cmp["arms"]
        self.assertEqual(arms["ARM_A_LLM_ONLY"]["status"], "UNAVAILABLE_NO_LIVE_MODEL")
        self.assertEqual(arms["ARM_B_LLM_HISTORY"]["status"], "UNAVAILABLE_NO_LIVE_MODEL")
        self.assertEqual(arms["ARM_C_FIXED_PATHWAY"]["synthesized"]["status"], "ABSTAIN")
        self.assertEqual(arms["ARM_D_ORDINARY_MEMORY"]["synthesized"]["status"], "SUPPORTED")
        self.assertEqual(arms["ARM_D_ORDINARY_MEMORY"]["synthesized"]["answer"], "locked")
        self.assertEqual(arms["ARM_G_COMBINED_QUALIFIED"]["synthesized"]["status"], "SUPPORTED")
        self.assertEqual(arms["ARM_H_SHUFFLED_MEMORY_CONTROL"]["synthesized"]["status"], "ABSTAIN")


if __name__ == "__main__":
    unittest.main()
