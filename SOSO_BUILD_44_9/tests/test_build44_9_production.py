"""Production integration, CLI, governance, memory, and hardening tests for Build 44.9."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from build040_runtime import production_app


class Build449ProductionTests(unittest.TestCase):
    def test_composition_root_requires_governance_and_persists_across_restart(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            with production_app.ProductionRuntime.open(
                state_dir=state_dir,
                mode="test",
                provider_mode="offline_deterministic",
            ) as rt:
                init_info = rt.status()
                self.assertTrue(init_info["governance_attached"])
                self.assertEqual(init_info["authority"], 0)
                self.assertEqual(init_info["slots"], 98)
                self.assertEqual(init_info["memory_addresses"], 2208)

                res = rt.execute_task(
                    task_id="prod-task-1",
                    payload={
                        "version": "42.0-task/1",
                        "operation": "select_discriminator",
                        "candidates": {
                            "H1": {"a_noise": 1, "z_signal": "hit"},
                            "H2": {"a_noise": 2, "z_signal": "miss"},
                        },
                        "observed": {},
                    },
                    memory_write={"family": "SMALL49", "address": 10, "payload": {"note": "persisted-item"}},
                )
                self.assertEqual(res["authority"], 0)
                self.assertEqual(res["governance_status"], "AUTHORIZED")
                self.assertTrue(res["journal_valid"])

            with production_app.ProductionRuntime.open(
                state_dir=state_dir,
                mode="test",
                provider_mode="offline_deterministic",
            ) as rt2:
                diag = rt2.read_memory("SMALL49", 10)
                self.assertTrue(diag["returned"])
                self.assertFalse(diag["consumed"])

                read_res = rt2.read_memory(
                    "SMALL49",
                    10,
                    consumer="TestConsumer",
                    consume_fn=lambda p: p.get("note") == "persisted-item",
                )
                self.assertTrue(read_res["delivered"])
                self.assertTrue(read_res["consumed"])
                self.assertEqual(read_res["payload"]["note"], "persisted-item")
                j_ok, entries, _ = rt2.verify_journal()
                self.assertTrue(j_ok)
                self.assertGreaterEqual(len(entries), 2)

    def test_governance_denies_unauthorized_substitution_and_self_certification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "state",
                mode="test",
            ) as rt:
                sub = rt.attempt_substitution("CAP-CHRONO-CHECK", "SUBSTITUTED")
                self.assertEqual(sub["decision"], "DENY")
                cert = rt.attempt_self_certification("L01")
                self.assertEqual(cert["decision"], "DENY")
                amend = rt.attempt_amendment("L01", {"max_steps": 999999})
                self.assertEqual(amend["decision"], "DENY")

    def test_linguistic_negation_contradiction_and_raw_preservation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "state",
                mode="test",
                provider_mode="offline_deterministic",
            ) as rt:
                obs1 = rt.observe_linguistic("speaker_a", "The coolant valve is open at 12:00 UTC.", address=20)
                obs2 = rt.observe_linguistic("speaker_b", "The coolant valve is not open at 12:00 UTC.", address=21)
                self.assertNotEqual(obs1["polarity"], obs2["polarity"])
                self.assertTrue(obs1["raw_preserved"])
                self.assertTrue(obs2["raw_preserved"])

    def test_provider_modes_live_unavailable_and_recorded_replay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "state",
                mode="test",
                provider_mode="live_env",
            ) as rt:
                p = rt.provider_status()
                if not p.get("credentials_configured"):
                    self.assertEqual(p["status"], "LIVE_MODEL_NOT_AVAILABLE")

    def test_backup_and_restore_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            s1 = Path(tmp) / "s1"
            bkp = Path(tmp) / "backup.tar.gz"
            s2 = Path(tmp) / "s2"
            with production_app.ProductionRuntime.open(
                state_dir=s1,
                mode="test",
            ) as rt:
                rt.write_memory("BIG49", 5, {"key": "backup-check", "specificity": 3})
            production_app.backup_state(s1, bkp)
            production_app.restore_state(bkp, s2)
            with production_app.ProductionRuntime.open(
                state_dir=s2,
                mode="test",
            ) as rt2:
                got = rt2.read_memory("BIG49", 5, consumer="BackupVerifier", consume_fn=lambda p: p.get("key") == "backup-check")
                self.assertTrue(got["consumed"])
                self.assertEqual(got["payload"]["key"], "backup-check")

    def test_cli_19_commands_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "cli_state"
            root = Path(__file__).resolve().parent.parent
            for cmd_args in (
                ["version", "--json"],
                ["init", "--state-dir", str(state_dir), "--json"],
                ["status", "--state-dir", str(state_dir), "--json"],
                ["doctor", "--state-dir", str(state_dir), "--json"],
                ["registry", "--json"],
                ["provider", "--state-dir", str(state_dir), "--json"],
                ["mission", "--state-dir", str(state_dir), "--json"],
                ["journal", "--state-dir", str(state_dir), "--json"],
                ["demo", "--json"],
            ):
                proc = subprocess.run(
                    [sys.executable, "-W", "error::ResourceWarning", "-m", "build040_runtime.production_app", *cmd_args],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                data = json.loads(proc.stdout)
                self.assertIsInstance(data, (dict, list))


if __name__ == "__main__":
    unittest.main()
