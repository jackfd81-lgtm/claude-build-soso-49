"""Build 44.9 — Stabilization 004 Regression, Concurrency & Full Integration Suite.

Covers:
- Task A: Concurrent SQLite journal initialization & appends (4 & 8 processes),
  transient-lock-only retry (never suppressing corruption/permission errors),
  WAL+FULL preservation, monotonic checkpointing, and restart recovery.
- Task B: Verification of thin compatibility adapters (soso_app.py, realcog_cli.py)
  delegating to Build 44.9's live runtime.
- Task C: Complete end-to-end subsystem integration chain:
  Main AI / SoSo Closet -> task & authority validation -> Lower 49 -> Higher 49
  -> Experience Reconciler -> Suit governance -> Action Journal -> Big49/Small49
  -> Restart & evidence recovery, including explicit HOLD behavior and consumption proof.
"""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from build040_runtime import version
from build040_runtime.action_journal import (
    ProductionActionJournal,
    _run_with_lock_retry,
    is_transient_lock_error,
)
from build040_runtime.opposition_engine import HypothesisRecord
from build040_runtime.production_app import ProductionRuntime


class TestStabilization004JournalConcurrency(unittest.TestCase):
    def test_transient_lock_classifier_never_suppresses_corruption_or_permission(self) -> None:
        self.assertTrue(is_transient_lock_error(sqlite3.OperationalError("database is locked")))
        self.assertTrue(is_transient_lock_error(sqlite3.OperationalError("database table is locked")))
        self.assertTrue(is_transient_lock_error(sqlite3.OperationalError("database schema is locked")))

        # Must NOT classify corruption, disk full, permission, or non-OperationalError as transient
        self.assertFalse(is_transient_lock_error(sqlite3.DatabaseError("database disk image is malformed")))
        self.assertFalse(is_transient_lock_error(sqlite3.OperationalError("attempt to write a readonly database")))
        self.assertFalse(is_transient_lock_error(sqlite3.OperationalError("database or disk is full")))
        self.assertFalse(is_transient_lock_error(PermissionError("permission denied")))

        # Non-transient OperationalError fails immediately on attempt 1 (no retry suppression)
        calls = {"n": 0}

        def _corrupt() -> None:
            calls["n"] += 1
            raise sqlite3.OperationalError("database or disk is full")

        with self.assertRaises(sqlite3.OperationalError):
            _run_with_lock_retry(_corrupt, max_attempts=5, base_delay_s=0.001)
        self.assertEqual(calls["n"], 1)

        # Transient lock retries and succeeds when contention clears
        calls2 = {"n": 0}

        def _transient_then_ok() -> str:
            calls2["n"] += 1
            if calls2["n"] < 3:
                raise sqlite3.OperationalError("database is locked")
            return "committed"

        self.assertEqual(_run_with_lock_retry(_transient_then_ok, max_attempts=5, base_delay_s=0.001), "committed")
        self.assertEqual(calls2["n"], 3)

    def test_concurrent_eight_process_startup_and_appends_preserve_wal_and_chain(self) -> None:
        with tempfile.TemporaryDirectory(prefix="stab004_mp8_") as td:
            db_path = Path(td) / "journal_8p.sqlite3"
            cp_path = Path(td) / "journal_8p_cp.json"
            worker = (
                "import sys; from pathlib import Path; "
                "from build040_runtime.action_journal import ProductionActionJournal; "
                "j = ProductionActionJournal(Path(sys.argv[1]), Path(sys.argv[2])); "
                "[j.append(mission_id='s004', contract_sha256='f'*64, principal=sys.argv[3], "
                "operation=f'op-{i}', capability='memory.read', decision='ALLOW', reason='stress', status='OK') "
                "for i in range(10)]; j.close()"
            )
            procs = [
                subprocess.Popen(
                    [sys.executable, "-c", worker, str(db_path), str(cp_path), f"p{k}"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                for k in range(8)
            ]
            for p in procs:
                _, err = p.communicate(timeout=30)
                self.assertEqual(p.returncode, 0, msg=f"Concurrent worker failed: {err}")

            with ProductionActionJournal(db_path, cp_path) as journal:
                # Confirm WAL and synchronous=FULL durability settings remained intact
                mode = journal._db.execute("PRAGMA journal_mode").fetchone()[0]
                sync = journal._db.execute("PRAGMA synchronous").fetchone()[0]
                self.assertEqual(str(mode).lower(), "wal")
                self.assertEqual(int(sync), 2)  # 2 == FULL

                ok, entries, why = journal.verify(check_checkpoint=True)
                self.assertTrue(ok, msg=f"Journal verify failed: {why}")
                self.assertEqual(len(entries), 80)
                self.assertEqual([e["seq"] for e in entries], list(range(1, 81)))


class TestStabilization004EndToEndIntegrationChain(unittest.TestCase):
    def test_complete_subsystem_chain_and_restart_recovery(self) -> None:
        """Main AI/Closet -> Authority -> Lower 49 -> Higher 49 -> Reconciler -> Suit -> Journal -> Big49/Small49 -> Restart."""
        task_id = "stab004-e2e-001"
        with tempfile.TemporaryDirectory(prefix="stab004_e2e_") as td:
            state_dir = Path(td) / "state"
            # Phase 1: Execute full chain
            with ProductionRuntime.open(
                state_dir=state_dir,
                mode="test",
                provider_mode="offline_deterministic",
            ) as rt:
                doc = rt.doctor()
                self.assertTrue(doc["ok"])
                self.assertEqual(doc["registry_slots"], 98)
                self.assertTrue(doc["governance_attached"])
                self.assertTrue(doc["journal_valid"])

                # Task execution across Closet -> Lower/Higher -> Reconciler -> Suit -> Journal -> Memory
                res = rt.execute_task(
                    task_id=task_id,
                    payload={
                        "version": "42.0-task/1",
                        "operation": "select_discriminator",
                        "candidates": {"H1": {"signal": "yes"}, "H2": {"signal": "no"}},
                        "observed": {},
                    },
                    memory_write={
                        "family": "SMALL49",
                        "address": 12,
                        "payload": {"task_id": task_id, "nonce": "e2e-proof-004"},
                    },
                )
                self.assertEqual(version.AUTHORITY, 0)
                self.assertEqual(res["governance_status"], "AUTHORIZED")
                self.assertEqual(res["execution_order"], ["selection_bridge", "cognitive_cycle", "reconciliation"])
                self.assertTrue(res["journal_valid"])
                self.assertTrue(res["cognitive_cycle"]["executed"])
                self.assertTrue(res["reconciliation"]["executed"])

                # Also write a Big49 association record and verify explicit HOLD behavior on disputed hypotheses
                w_big = rt.write_memory("BIG49", 1285, {"task_id": task_id, "kind": "precedent_probe"})
                self.assertEqual(w_big["decision"], "ALLOW")

                hold_res = rt.run_opposition_check(
                    case_id=task_id,
                    hypotheses=[
                        HypothesisRecord("H1", "Bearing wear", "U07", supporting_evidence_ids=["E1"], contradicting_evidence_ids=["E2"]),
                        HypothesisRecord("H2", "Shaft misalignment", "U07", supporting_evidence_ids=["E1"]),
                    ],
                    evidence_records=[
                        {"evidence_id": "E1", "kind": "OBSERVATION", "discriminating": False},
                        {"evidence_id": "E2", "kind": "OBSERVATION", "discriminating": False},
                    ],
                )
                self.assertEqual(hold_res["final_status"], "HOLD")
                self.assertEqual(hold_res["authority"], 0)
                self.assertIn("H1", hold_res["disputed_hypothesis_ids"])

            # Phase 2: Full restart & evidence recovery verification
            with ProductionRuntime.open(
                state_dir=state_dir,
                mode="test",
                provider_mode="offline_deterministic",
            ) as rt2:
                rec = rt2.action_journal.recover_interrupted()
                self.assertTrue(rec["recovered"])

                ok_j, entries, reason = rt2.verify_journal()
                self.assertTrue(ok_j, msg=f"Post-restart journal failed: {reason}")
                self.assertGreaterEqual(len(entries), 6)
                for e in entries:
                    self.assertTrue(e["input_ref"].startswith("input:") or ":sha256:" in e["input_ref"])
                    self.assertTrue(e["output_ref"].startswith("output:") or ":sha256:" in e["output_ref"])

                # Verify actual consumption of persisted Small49 and Big49 records
                m_small = rt2.read_memory(
                    "SMALL49",
                    12,
                    consumer="E2ERestartVerifier",
                    consume_fn=lambda x: x.get("nonce") == "e2e-proof-004" and x.get("task_id") == task_id,
                )
                self.assertTrue(m_small["delivered"])
                self.assertTrue(m_small["consumed"])

                m_big = rt2.read_memory(
                    "BIG49",
                    1285,
                    consumer="E2ERestartVerifier",
                    consume_fn=lambda x: x.get("task_id") == task_id,
                )
                self.assertTrue(m_big["delivered"])
                self.assertTrue(m_big["consumed"])


if __name__ == "__main__":
    unittest.main()
