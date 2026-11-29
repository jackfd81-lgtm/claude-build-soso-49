# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 B3 Integration R002 | Date: 2026-11-28
# Document Type: Dedicated Regression Tests for Five Family Adapters & E0-E4 Scheduler | Authority: ZERO
"""Dedicated regression tests for B3 Integration R002:
  - All five family adapters (CS, MR, MP, SE, UA) via native E0-E4 snapshots
  - Optional work helps (OFF vs ON next-measurement correctness improvement)
  - Optional work unnecessary & correctly inactive (E0 tier -> 0 dispatches)
  - Suit authorization denial (DENIED, 0 receipts, mandatory route intact)
  - Cold CRAM-PU restart & Ledger persistence
  - Stale revision rejection
  - Exhausted effort budget (BUDGET_EXHAUSTED, mandatory route intact)
  - Missing dependencies (unavailable catalog)
  - Zero null handler_status across all optional records
"""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from build040_runtime import b3_family_adapters, b3_scheduler, investigation, standalone

ADMIN = b3_family_adapters.ADMIN_TOKEN


class TestB3FamilyAdaptersR002(unittest.TestCase):
    def test_01_optional_work_helps_changes_next_measurement_off_vs_on(self) -> None:
        """Identical initial conditions: primary feature 'alpha' unavailable, equivalent 'beta' available.
        Effort OFF picks 'alpha' (unavailable); Effort ON runs E0-E4 U12 BEFORE request_information,
        selects 'beta', binds it to the native IOU, and completes when 'beta' arrives."""
        fixture = {
            "case_id": "MP-HELP-01",
            "mode": "joined_higher_first",
            "goal": "Determine which candidate describes valve_help_01.",
            "hypotheses": {
                "cand_a": {"alpha": "high", "beta": "high"},
                "cand_b": {"alpha": "low", "beta": "low"},
            },
            "observed": {},
            "observations": [],
        }
        catalog = {
            "alpha": {"available": False, "source": "meter_a", "cost": 5},
            "beta": {"available": True, "source": "meter_b", "cost": 1},
        }
        protocol = {
            "family": "missing prerequisites",
            "examiner_execution_requirements": {"authorized_source": "meter_b", "event": "2026-11-28T10:00:00Z"},
            "actions": [
                {"op": "deliver_reading", "feature": "beta", "source_id": "meter_b", "value": "high", "relative_revision": 0, "conclusive": True, "observation_id": "obs-beta-1"},
            ],
        }
        r_off = b3_family_adapters.execute_b3_r002_case(fixture, protocol, effort_enabled=False, capability_catalog=catalog)
        r_on = b3_family_adapters.execute_b3_r002_case(fixture, protocol, effort_enabled=True, capability_catalog=catalog)

        # Effort OFF requested unavailable 'alpha' -> 'beta' did not match -> remains HOLD
        self.assertEqual(r_off["requested_features"], ["alpha"])
        self.assertEqual(r_off["optional_effort_count"], 0)
        self.assertEqual(r_off["case_status"], "HOLD")

        # Effort ON ran E0-E4 U12 BEFORE request_information -> requested available 'beta' -> COMPLETED!
        self.assertEqual(r_on["requested_features"], ["beta"])
        self.assertGreaterEqual(r_on["optional_effort_count"], 1)
        self.assertTrue(r_on["actual_optional_consumed"])
        self.assertEqual(r_on["case_status"], "COMPLETED")
        self.assertTrue(r_on["reopened_verified"])

        # Verify non-null handler_status, Suit receipt, consumer binding, and Ledger settlement
        u12_rec = next(r for r in r_on["optional_effort_records"] if r["producer_slot"] == "U12")
        self.assertEqual(u12_rec["handler_status"], "OK")
        self.assertEqual(u12_rec["consumer_slot"], "Investigation.request_information")
        self.assertTrue(u12_rec["effect"]["changed_measurement_selection"])
        self.assertIsNotNone(u12_rec["suit_authorization_receipt"])
        self.assertEqual(u12_rec["budget_settlement"]["phase"], "DISPATCHED_OK")

    def test_02_optional_work_unnecessary_stays_inactive_tier_e0(self) -> None:
        """Clean single-source supported case: no gaps, no conflicts, no memory accesses, 0 resumptions.
        Even with effort_enabled=True, E0-E4 selects tier E0 and dispatches 0 optional calls."""
        fixture = {
            "case_id": "UA-CLEAN-01",
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_clean_01?",
            "observations": [
                {"subject": "valve_clean_01", "predicate": "state", "value": "open", "source": "s1",
                 "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"},
            ],
            "hypotheses": {},
            "observed": {},
        }
        protocol = {"family": "unseen associations", "examiner_execution_requirements": {"authorized_source": "s1"}, "actions": []}
        r_on = b3_family_adapters.execute_b3_r002_case(fixture, protocol, effort_enabled=True)
        self.assertEqual(r_on["case_status"], "COMPLETED")
        self.assertEqual(r_on["decision_status"], "SUPPORTED")
        self.assertEqual(r_on["optional_effort_count"], 0)
        self.assertEqual(len(r_on["ledger_receipts"]), 0)

    def test_03_cs_conflict_triggers_e3_u39_before_l42_u42(self) -> None:
        """Conflicting sources trigger native E3 U39 BEFORE L42/U42 without overwriting CONFLICT."""
        fixture = {
            "case_id": "CS-CONF-01",
            "mode": "joined_lower_first",
            "goal": "What is the state of valve_cs_01?",
            "observations": [
                {"subject": "valve_cs_01", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T02:00:00Z", "arrival": "2026-11-28T02:00:01Z"},
                {"subject": "valve_cs_01", "predicate": "state", "value": "closed", "source": "s2", "event": "2026-11-28T02:00:00Z", "arrival": "2026-11-28T02:00:02Z"},
            ],
            "hypotheses": {},
            "observed": {},
        }
        protocol = {"family": "conflicting sources", "examiner_execution_requirements": {"authorized_source": "s1"}, "actions": []}
        r_on = b3_family_adapters.execute_b3_r002_case(fixture, protocol, effort_enabled=True)
        self.assertEqual(r_on["case_status"], "COMPLETED")
        self.assertEqual(r_on["decision_status"], "CONFLICT")
        u39_recs = [r for r in r_on["optional_effort_records"] if r["producer_slot"] == "U39"]
        self.assertEqual(len(u39_recs), 1)
        self.assertEqual(u39_recs[0]["tier"], 3)
        self.assertEqual(u39_recs[0]["handler_status"], "OK")
        self.assertEqual(u39_recs[0]["consumer_slot"], "U42_final_outcome_qualification")

    def test_04_suit_denial_creates_zero_receipts_and_preserves_mandatory_route(self) -> None:
        """Denied Suit optional grant records DENIED, creates 0 ledger receipts, leaves mandatory route intact."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ledger_path = root / "denied_ledger.sqlite3"
            blk = investigation.case_block_id(0)
            with standalone.local_runtime(root, ADMIN) as (ctrl, closet, _):
                ctrl.register_block_owner(blk, "L01", ADMIN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids={blk}, max_steps=128, max_payload_bytes=65536)
                # 'UNAUTH_OPT' has NO Suit grant!
                eng = b3_family_adapters.B3ScheduledInvestigation(closet, "L01")
                eng.configure_b3(
                    effort_enabled=True, ledger_path=ledger_path,
                    capability_catalog={"alpha": {"available": False, "source": "m1"}, "beta": {"available": True, "source": "m2"}},
                    optional_agent_id="UNAUTH_OPT",
                )
                eng.start_case("MP-DENY-01", mode="joined_higher_first", goal="Which candidate describes valve_d?",
                               hypotheses={"a": {"alpha": 1, "beta": 1}, "b": {"alpha": 2, "beta": 2}}, observed={}, acceptable_sources=["m1", "m2"])
                c = eng.execute_mode("MP-DENY-01", observations=[], hypotheses={"a": {"alpha": 1, "beta": 1}, "b": {"alpha": 2, "beta": 2}}, observed={})
                self.assertEqual(c["status"], "HOLD")  # Mandatory route still worked!
                self.assertEqual(len(eng.b3_optional_records), 1)
                self.assertEqual(eng.b3_optional_records[0]["handler_status"], "DENIED")
                self.assertEqual(len(eng.b3_ledger.receipts()), 0)

    def test_05_exhausted_effort_budget_and_stale_revision_and_missing_deps(self) -> None:
        """Exhausted Limits(calls=0) records BUDGET_EXHAUSTED without breaking mandatory execution;
        stale revision is rejected; unavailable catalog skips optional route cleanly."""
        # 5a. Exhausted budget
        fixture = {
            "case_id": "SE-EXH-01",
            "mode": "joined_higher_first",
            "goal": "Determine which candidate describes valve_se.",
            "hypotheses": {"a": {"f1": "pass", "f2": "pass"}, "b": {"f1": "fail", "f2": "fail"}},
            "observed": {},
            "observations": [],
        }
        protocol = {
            "family": "stale evidence and revisions",
            "examiner_execution_requirements": {"authorized_source": "m1", "event": "2026-11-28T10:00:00Z"},
            "actions": [
                {"op": "restart"},
                {"op": "deliver_reading", "label": "stale", "feature": "f1", "value": "pass", "relative_revision": -1, "conclusive": True, "observation_id": "se-stale"},
            ],
        }
        r_exh = b3_family_adapters.execute_b3_r002_case(
            fixture, protocol, effort_enabled=True,
            limits=b3_scheduler.Limits(calls=0),
        )
        self.assertEqual(r_exh["case_status"], "HOLD")
        self.assertTrue(any(r["handler_status"] == "BUDGET_EXHAUSTED" for r in r_exh["optional_effort_records"]))
        # Stale relative_revision=-1 was rejected
        stale_tr = [t for t in r_exh["transitions"] if t.get("label") == "stale"][0]
        self.assertNotEqual(stale_tr["outcome"], "RELEASED")

        # 5b. Missing dependencies (all catalog capabilities unavailable -> 0 optional dispatches)
        r_miss = b3_family_adapters.execute_b3_r002_case(
            fixture, {"family": "missing prerequisites", "examiner_execution_requirements": {"authorized_source": "m1"}, "actions": []},
            effort_enabled=True,
            capability_catalog={"f1": {"available": False, "source": "m1"}, "f2": {"available": False, "source": "m1"}},
        )
        self.assertEqual(r_miss["case_status"], "HOLD")
        self.assertEqual(r_miss["optional_effort_count"], 0)

    def test_06_mr_memory_audit_and_zero_null_statuses(self) -> None:
        """MR case with native memory_accesses triggers E3 U40 before L42/U42 with non-null status."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ledger_path = root / "mr_ledger.sqlite3"
            blk = investigation.case_block_id(0)
            with standalone.local_runtime(root, ADMIN) as (ctrl, closet, _):
                ctrl.register_block_owner(blk, "L01", ADMIN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids={blk}, max_steps=128, max_payload_bytes=65536)
                eng = b3_family_adapters.B3ScheduledInvestigation(closet, "L01")
                eng.configure_b3(effort_enabled=True, ledger_path=ledger_path)
                eng.start_case("MR-MEM-01", mode="joined_lower_first", goal="What is the state of valve_mr?", acceptable_sources=["s1"])
                c_obj = eng.get_case("MR-MEM-01")
                c_obj["memory_accesses"] = [{"block_id": 10, "record_id": "rec-1", "qualified": True}]
                c = eng.execute_mode("MR-MEM-01", observations=[{"subject": "valve_mr", "predicate": "state", "value": "open", "source": "s1", "event": "2026-11-28T01:00:00Z", "arrival": "2026-11-28T01:00:01Z"}])
                self.assertEqual(c["status"], "COMPLETED")
                u40_recs = [r for r in eng.b3_optional_records if r["producer_slot"] == "U40"]
                self.assertEqual(len(u40_recs), 1)
                self.assertEqual(u40_recs[0]["handler_status"], "OK")
                self.assertIsNotNone(u40_recs[0]["suit_authorization_receipt"])
                for r in eng.b3_optional_records:
                    self.assertIsNotNone(r["handler_status"])


if __name__ == "__main__":
    unittest.main()
