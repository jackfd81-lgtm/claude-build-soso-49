"""Tests for PH6-B449-RECOVERED-SOURCE-INTEGRATION-001."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import production_app
from build040_runtime.ph6_49_reference import CognitiveState, Registry49, STUB_LAYERS, make_observation
from build040_runtime.recovered_integration import HISTORICAL_TO_MODERN_CONTRACT_MAP
from contract.trace002_export_checker import check as trace002_check


class Build449RecoveredIntegrationTests(unittest.TestCase):
    def test_historical_49_engine_contract_mapping_and_stub_disclosure(self) -> None:
        reg = Registry49()
        self.assertEqual(len(reg.specs()), 49)
        self.assertIn("L23", HISTORICAL_TO_MODERN_CONTRACT_MAP)
        st = CognitiveState(observations=[
            make_observation("o1", "valve", "state", "open", "2026-01-01T00:00:00Z", "s1"),
            make_observation("o2", "valve", "state", "closed", "2026-01-01T00:00:00Z", "s2"),
        ])
        reg.run(st, tier=28)
        self.assertEqual(len(st.conflicts), 1)
        self.assertEqual(len(st.transitions), 0)
        self.assertTrue(set(STUB_LAYERS.keys()) & set(st.layer_results.keys()))

    def test_cognitive_selection_escalation_and_unavailable_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                res = rt.execute_task(
                    task_id="sel-esc-1",
                    payload={
                        "version": "42.0-task/1",
                        "operation": "select_discriminator",
                        "candidates": {"H1": {"z": 1}, "H2": {"z": 2}},
                        "observed": {},
                        "evidence_confidence": 0.4,
                        "unavailable_functions": ["L11"],
                        "observations": [
                            {"id": "a", "subject": "node", "predicate": "state", "value": "up", "event_time": "2026-01-01T00:00:00Z", "source_ref": "s1"},
                            {"id": "b", "subject": "node", "predicate": "state", "value": "down", "event_time": "2026-01-01T01:00:00Z", "source_ref": "s2"},
                        ],
                    },
                )
                sb = res["selection_bridge"]
                self.assertTrue(sb["reconsidered"])
                self.assertEqual(sb["escalations"], 1)
                self.assertIn("L11", sb["skipped_unavailable"])
                self.assertFalse(sb["simulated_router_only"])
                self.assertEqual(sb["reference_contract_check"]["transitions"], 1)

    def test_mac002_procedural_transfer_on_unseen_domain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                tr = rt.run_procedural_transfer(
                    procedure_name="diagnostic_default",
                    target_domain="software-debugging",
                    candidate_hypotheses={
                        "H_timeout": {"latency_ms": 5000},
                        "H_cache": {"latency_ms": 12},
                    },
                    discriminating_feature="latency_ms",
                    expected_value=5000,
                )
                self.assertFalse(tr["copied_historical_answer"])
                self.assertEqual(tr["disposition"], "RESOLVE")
                self.assertEqual(tr["surviving_hypotheses"], ["H_timeout"])
                self.assertEqual(tr["authority"], 0)

    def test_trace002_real_handoff_accounting_and_checker(self) -> None:
        root = Path(__file__).resolve().parent.parent
        tdir = root / "fixtures" / "trace002_recovered"
        if not tdir.is_dir():
            self.skipTest("TRACE-002 fixtures not bundled")
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                rep = rt.reconcile_trace002(
                    filtered_path=tdir / "demo_trace002_trace.json",
                    omitted_path=tdir / "demo_trace002_trace_omitted.json",
                    full_path=tdir / "demo_trace002_trace_full.json",
                    db_path=tdir / "trace.db",
                )
                self.assertEqual(rep["filtered_count"], 869)
                self.assertEqual(rep["omitted_count"], 134)
                self.assertEqual(rep["full_export_count"], 1003)
                self.assertTrue(rep["disjoint"])
                self.assertTrue(rep["union_reconstructs_full"])
                self.assertEqual(rep["db_events_count"], 1029)

        syn = trace002_check(
            {"expected_events": ["a", "b"], "exported_events": ["a", "b"], "receipts": ["a", "b"], "receipt_count": 2},
            expected_path="expected_events",
            exported_path="exported_events",
            receipts_path="receipts",
        )
        self.assertEqual(syn["status"], "RECONCILED")


if __name__ == "__main__":
    unittest.main()
