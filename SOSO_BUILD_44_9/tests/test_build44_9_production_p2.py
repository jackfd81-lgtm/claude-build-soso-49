"""Failing regression tests for PH6-B449-PRODUCTION-002 (P01-P08)."""
from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unittest

from build040_runtime import production_app


class Build449ProductionP2RegressionTests(unittest.TestCase):
    def test_p01_execute_task_invokes_integrated_cognition_and_reconciler(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "state",
                mode="test",
            ) as rt:
                res = rt.execute_task(
                    task_id="p01-task",
                    payload={
                        "version": "42.0-task/1",
                        "operation": "select_discriminator",
                        "candidates": {
                            "H1": {"a_noise": 1, "z_signal": "hit"},
                            "H2": {"a_noise": 2, "z_signal": "miss"},
                        },
                        "observed": {},
                    },
                )
                self.assertIn("cognitive_cycle", res)
                self.assertTrue(res["cognitive_cycle"]["executed"])
                self.assertGreater(len(res["cognitive_cycle"]["functions_executed"]), 0)
                self.assertIn("reconciliation", res)

    def test_p02_provider_modes_are_genuinely_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            replay_file = Path(tmp) / "replay.json"
            replay_file.write_text(json.dumps({"recordings": {"test prompt": {"text": "replayed-output", "digest": "abc"}}}), encoding="utf-8")

            # 1. live_env with credential env var must NOT return DeterministicOfflineProvider
            old = os.environ.get("OPENAI_API_KEY")
            os.environ["OPENAI_API_KEY"] = "sk-test-placeholder-never-used"
            try:
                with production_app.ProductionRuntime.open(
                    state_dir=Path(tmp) / "s_live",
                    mode="test",
                    provider_mode="live_env",
                ) as rt_live:
                    prov = rt_live.provider_router.build_advisory_provider()
                    self.assertNotEqual(type(prov).__name__, "DeterministicOfflineProvider")
                    self.assertEqual(prov.mode, "live_env")
            finally:
                if old is None:
                    os.environ.pop("OPENAI_API_KEY", None)
                else:
                    os.environ["OPENAI_API_KEY"] = old

            # 2. recorded_replay must return RecordedReplayProvider
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "s_rep",
                mode="test",
                provider_mode="recorded_replay",
                replay_path=replay_file,
            ) as rt_rep:
                prov = rt_rep.provider_router.build_advisory_provider()
                self.assertEqual(prov.mode, "recorded_replay")

            # 3. test_double must return NeutralTestDoubleProvider
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "s_dbl",
                mode="test",
                provider_mode="test_double",
            ) as rt_dbl:
                prov = rt_dbl.provider_router.build_advisory_provider()
                self.assertEqual(prov.mode, "test_double")

    def test_p03_observe_linguistic_routes_through_governed_linguistic_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "state",
                mode="test",
            ) as rt:
                obs = rt.observe_linguistic("speaker_a", "The coolant valve is not open.", address=20)
                self.assertTrue(obs["governed_linguistic_runtime"])
                self.assertIn("observation_seq", obs)
                self.assertIn("propositions", obs)
                # Failed write (out-of-bounds address) must NOT claim raw_preserved=True
                bad = rt.observe_linguistic("speaker_a", "Out of bounds.", address=9999)
                self.assertFalse(bad["raw_preserved"])

    def test_p04_read_memory_distinguishes_diagnostic_delivery_and_consumption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "state",
                mode="test",
            ) as rt:
                rt.write_memory("SMALL49", 10, {"note": "val-test", "specificity": 3})
                diag = rt.read_memory("SMALL49", 10)
                self.assertTrue(diag["returned"])
                self.assertTrue(diag["validated"])
                self.assertFalse(diag["delivered"])
                self.assertFalse(diag["consumed"])

                consumed = rt.read_memory("SMALL49", 10, consumer="IntegratedCognitiveRuntime", consume_fn=lambda p: bool(p.get("note")))
                self.assertTrue(consumed["delivered"])
                self.assertTrue(consumed["consumed"])

    def test_p05_semantic_protection_survives_restart_and_rejects_boolean_supersede(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp) / "state"
            with production_app.ProductionRuntime.open(state_dir=sdir, mode="test") as rt:
                w1 = rt.write_memory("BIG49", 5, {"note": "specific", "specificity": 9})
                self.assertEqual(w1["decision"], "ALLOW")
                w_bool = rt.write_memory("BIG49", 5, {"note": "unverified", "specificity": 1, "supersedes_with_evidence": True})
                self.assertEqual(w_bool["decision"], "DENY")

            with production_app.ProductionRuntime.open(state_dir=sdir, mode="test") as rt2:
                w_restart = rt2.write_memory("BIG49", 5, {"note": "broad", "specificity": 1})
                self.assertEqual(w_restart["decision"], "DENY")
                got = rt2.read_memory("BIG49", 5)
                self.assertEqual(got["payload"]["note"], "specific")

    def test_p06_production_mode_rejects_implicit_default_tokens_and_blanket_grant(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(Exception):
                production_app.ProductionRuntime.open(state_dir=Path(tmp) / "prod", mode="production")

            with production_app.ProductionRuntime.open(
                state_dir=Path(tmp) / "prod2",
                mode="production",
                principal_token="custom-jack-auth-token-99",
                verifier_token="custom-verifier-token-99",
                allowed_block_ids=frozenset({0, 1600}),
            ) as rt:
                denied = rt.write_memory("BIG49", 50, {"note": "outside-scope"})
                self.assertEqual(denied["decision"], "DENY")

    def test_p07_restore_state_is_non_destructive_on_invalid_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp) / "state"
            sdir.mkdir(parents=True)
            ev = sdir / "preserved_evidence.txt"
            ev.write_text("CRITICAL_EVIDENCE", encoding="utf-8")

            bad_tar = Path(tmp) / "corrupt.tar.gz"
            bad_tar.write_bytes(b"NOT_A_VALID_TAR_GZ")
            with self.assertRaises(Exception):
                production_app.restore_state(bad_tar, sdir)
            self.assertTrue(ev.exists())
            self.assertEqual(ev.read_text(encoding="utf-8"), "CRITICAL_EVIDENCE")

    def test_p08_zero_unclosed_sqlite_connections(self) -> None:
        opened = []
        orig = sqlite3.connect

        class Tracked:
            def __init__(self, c):
                self._c = c
                self.closed = False
                opened.append(self)
            def close(self):
                self.closed = True
                return self._c.close()
            def __enter__(self):
                self._c.__enter__()
                return self
            def __exit__(self, *a):
                return self._c.__exit__(*a)
            def __getattr__(self, n):
                return getattr(self._c, n)

        sqlite3.connect = lambda *a, **kw: Tracked(orig(*a, **kw))
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with production_app.ProductionRuntime.open(state_dir=Path(tmp) / "s", mode="test") as rt:
                    rt.execute_task(task_id="t1", payload={"version": "42.0-task/1", "operation": "select_discriminator", "candidates": {"H1": {"z": 1}}, "observed": {}})
                gc.collect()
            unclosed = [c for c in opened if not c.closed]
            self.assertEqual(len(unclosed), 0, f"Unclosed SQLite connections: {len(unclosed)}")
        finally:
            sqlite3.connect = orig


if __name__ == "__main__":
    unittest.main()
