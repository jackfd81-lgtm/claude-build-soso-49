"""Acceptance tests T01-T17 for Build 44.3 operational division of labor & continuity."""
from __future__ import annotations

import gc
import tempfile
import unittest
import warnings
from pathlib import Path

from build040_runtime.closet import SoSoCloset
from build040_runtime.experience_reconciliation import (
    CHEVROLET_CARBURETOR_PROCEDURE,
    ExperienceReconciler,
)
from build040_runtime.memory_config import EXPERIMENTAL_MEMORY_CONFIGS
from build040_runtime.soso_continuity import SoSoContinuity
from build040_runtime.suit_runtime import SoSoSuitRuntime, UncertainActionOutcomeError
from crampu.build030_bridge import Merged49BrainsCramAdapter
from crampu.controller import AuthorizationError, CRAMPUMemoryController
from realcog.ph6_brains_2208 import Rejected


def _make_runtime(
    tmp: Path,
    *,
    allocate_blocks: tuple[int, ...] = (0, 1, 2, 3, 5, 1600, 1984, 1985, 1986, 1987),
    cleanup_case: unittest.TestCase | None = None,
):
    ctrl = CRAMPUMemoryController(tmp / "warm", tmp / "cool", "admin-token-0123456789abcdef")
    for bid in allocate_blocks:
        try:
            ctrl.register_block_owner(bid, "L01", "admin-token-0123456789abcdef")
        except Exception:
            pass
    adapter = Merged49BrainsCramAdapter(ctrl, tmp / "brains")
    suit = SoSoSuitRuntime(adapter)
    continuity = SoSoContinuity(tmp / "continuity.sqlite3")
    closet = SoSoCloset(continuity, suit)
    if cleanup_case is not None:
        cleanup_case.addCleanup(suit.close)
        cleanup_case.addCleanup(continuity.close)
    return ctrl, adapter, suit, continuity, closet


class Build443DirectiveTests(unittest.TestCase):
    def test_t01_context_reconstruction_without_memory(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, closet = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write", "tool.dispatch"})
            reconciler = ExperienceReconciler(closet, "L01")
            ctx = reconciler.build_current_context(
                task_id="chevy-carb-01",
                goal="Complete Chevrolet carburetor service",
                environment="garage",
                objects=["chevrolet", "carburetor"],
                tools=["wrench", "screwdriver"],
                observations=[{"source": "vision", "subject": "carburetor", "predicate": "state", "value": "on_bench", "event": "2026-11-25T10:00:00Z"}],
                last_milestone="Carburetor reassembled",
            )
            recon = reconciler.provisional_reconstruct(ctx, CHEVROLET_CARBURETOR_PROCEDURE)
            self.assertEqual(recon["authority"], 0)
            self.assertEqual(len(recon["steps"]), 7)
            for step in recon["steps"]:
                self.assertEqual(step["evidence_state"], "INFERRED")
                self.assertTrue(step["inferred"])
                self.assertNotEqual(step["execution_state"], "COMPLETED")

    def test_t02_memory_comparison_confirms_contradicts_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, closet = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write", "tool.dispatch"}, allowed_block_ids=set(range(2208)), max_steps=200)
            suit.register_tool("wrench", lambda args: {"status": "OK", "observed": {"step": args["step"]}, "measured": [{"value": 12, "unit": "Nm"}]})
            suit.dispatch_external_action(
                "L01", "chevy-carb-02", "wrench", "carburetor", "reassemble",
                {"step": "Reassemble carburetor"}, idempotency_key="k-reassemble",
                verify_fn=lambda res: True,
            )
            suit.execute_memory_write("L01", "BIG49", 0, {
                "record_id": "exp-carb-prev", "task_id": "chevy-carb-02", "object_id": "carburetor",
                "procedure": "chevrolet_carburetor", "verified_steps": ["Locate carburetor"],
            })
            reconciler = ExperienceReconciler(closet, "L01")
            result = reconciler.reconcile_task(
                task_id="chevy-carb-02",
                goal="Complete Chevrolet carburetor service",
                environment="garage",
                objects=["chevrolet", "carburetor"],
                tools=["wrench"],
                observations=[{"source": "sensor", "subject": "carburetor", "predicate": "state", "value": "assembled", "event": "2026-11-25T10:05:00Z"}],
                last_milestone="Carburetor reassembled",
                procedure=CHEVROLET_CARBURETOR_PROCEDURE,
                memory_refs=[{"record_id": "exp-carb-prev", "family": "BIG49", "local_index": 0}],
            )
            by_name = {s["name"]: s for s in result["reconciled_steps"]}
            self.assertEqual(by_name["Reassemble carburetor"]["evidence_state"], "VERIFIED")
            self.assertEqual(by_name["Reinstall carburetor"]["evidence_state"], "UNKNOWN")
            self.assertEqual(by_name["Reinstall carburetor"]["status_label"], "NOT_VERIFIED")

    def test_t03_missing_action_is_not_verified_not_never_occurred(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, closet = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"})
            reconciler = ExperienceReconciler(closet, "L01")
            result = reconciler.reconcile_task(
                task_id="chevy-carb-03",
                goal="Check reinstallation",
                environment="garage",
                objects=["chevrolet", "carburetor"],
                tools=["wrench"],
                observations=[],
                last_milestone="Carburetor reassembled",
                procedure=CHEVROLET_CARBURETOR_PROCEDURE,
                memory_refs=[],
            )
            reinstall = next(s for s in result["reconciled_steps"] if s["name"] == "Reinstall carburetor")
            self.assertIn(reinstall["evidence_state"], ("UNKNOWN", "INFERRED"))
            self.assertEqual(reinstall["status_label"], "NOT_VERIFIED")
            self.assertNotIn("never occurred", reinstall["detail"].lower())

    def test_t04_contradictory_observation_preserves_both_and_flags_conflict(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, closet = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write", "tool.dispatch"})
            suit.register_tool("wrench", lambda args: {"status": "OK", "observed": {"mounted": True}})
            suit.dispatch_external_action(
                "L01", "chevy-carb-04", "wrench", "carburetor", "reinstall",
                {"step": "Reinstall carburetor"}, idempotency_key="k-reinstall-04",
            )
            reconciler = ExperienceReconciler(closet, "L01")
            result = reconciler.reconcile_task(
                task_id="chevy-carb-04",
                goal="Verify carburetor state",
                environment="garage",
                objects=["chevrolet", "carburetor"],
                tools=["wrench"],
                observations=[
                    {"source": "bench_cam", "subject": "carburetor", "predicate": "state", "value": "on_workbench", "event": "2026-11-25T10:10:00Z"},
                    {"source": "milestone_log", "subject": "carburetor", "predicate": "state", "value": "installed_on_engine", "event": "2026-11-25T10:10:00Z"},
                ],
                last_milestone="Carburetor reinstalled",
                procedure=CHEVROLET_CARBURETOR_PROCEDURE,
                memory_refs=[],
            )
            self.assertTrue(result["conflicts"])
            self.assertEqual(result["lower_decision"]["status"], "CONFLICT")
            self.assertGreaterEqual(len(result["preserved_observations"]), 2)

    def test_t05_action_versus_intention_wrench_rotation_does_not_prove_bolt_removed(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, _ = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write", "tool.dispatch"})
            suit.register_tool("wrench", lambda args: {
                "status": "COMPLETED",
                "observed": {"wrench_rotated_deg": 90, "bolt_removed": None},
                "measured": [{"value": 90, "unit": "deg"}],
            })
            rec = suit.dispatch_external_action(
                "L01", "chevy-carb-05", "wrench", "bolt_1", "remove_bolt",
                {"target": "bolt_1"}, idempotency_key="k-bolt-05",
                verify_fn=lambda res: bool(res.get("observed", {}).get("bolt_removed") is True),
            )
            self.assertEqual(rec["execution_state"], "COMPLETED")
            self.assertEqual(rec["lifecycle_stage"], "COMPLETED")
            self.assertEqual(rec["verification_result"], "UNVERIFIED")
            self.assertEqual(rec["measured_values"][0]["unit"], "deg")

    def test_t06_higher49_recommendation_cannot_dispatch_without_suit_authorization(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, closet = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"task.run", "memory.read"})
            suit.register_tool("wrench", lambda args: {"status": "OK"})
            reconciler = ExperienceReconciler(closet, "L01")
            rec = reconciler.recommend_next_action(
                task_id="chevy-carb-06",
                recommendation={"tool_id": "wrench", "object_id": "carburetor", "operation": "inspect", "arguments": {}},
            )
            self.assertEqual(rec["authority"], 0)
            self.assertFalse(rec["executable"])
            with self.assertRaises(AuthorizationError):
                suit.dispatch_external_action(
                    "L01", "chevy-carb-06", rec["tool_id"], rec["object_id"], rec["operation"],
                    rec["arguments"], idempotency_key="k-auth-06",
                )
            refusals = [e for e in suit.action_journal.list_for_task("chevy-carb-06") if e["execution_state"] == "BLOCKED"]
            self.assertEqual(len(refusals), 1)

    def test_t07_interrupted_action_marks_outcome_unknown_after_restart(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            _, _, suit, continuity, _ = _make_runtime(td_path)
            suit.authorize_agent("L01", {"tool.dispatch"})
            suit.register_tool("wrench", lambda _args: (_ for _ in ()).throw(RuntimeError("power_loss_mid_operation")))
            with self.assertRaises(RuntimeError):
                suit.dispatch_external_action(
                    "L01", "chevy-carb-07", "wrench", "carburetor", "tighten",
                    {}, idempotency_key="k-crash-07",
                )
            suit.close()
            continuity.close()

            _, _, suit2, _, _ = _make_runtime(td_path, cleanup_case=self)
            records = suit2.action_journal.list_for_task("chevy-carb-07")
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["execution_state"], "OUTCOME_UNKNOWN")
            self.assertEqual(records[0]["verification_result"], "OUTCOME_UNKNOWN")
            self.assertEqual(records[0]["lifecycle_stage"], "ATTEMPTED")

    def test_t08_duplicate_action_idempotency_prevents_second_execution(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, _ = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"tool.dispatch"})
            calls = []
            suit.register_tool("wrench", lambda args: calls.append(args) or {"status": "OK"})
            r1 = suit.dispatch_external_action(
                "L01", "chevy-carb-08", "wrench", "carburetor", "torque",
                {"nm": 15}, idempotency_key="idem-08",
            )
            r2 = suit.dispatch_external_action(
                "L01", "chevy-carb-08", "wrench", "carburetor", "torque",
                {"nm": 15}, idempotency_key="idem-08",
            )
            self.assertEqual(len(calls), 1)
            self.assertEqual(r1["action_id"], r2["action_id"])
            self.assertTrue(r2["duplicate_prevented"])

    def test_t09_memory_strategy_comparison_cold_relevant_irrelevant_misleading(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, closet = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)), max_steps=200)
            suit.execute_memory_write("L01", "BIG49", 1, {
                "record_id": "rel-1", "task_id": "chevy-carb-09", "object_id": "carburetor",
                "applies_to": ["chevy-carb-09"], "verified_steps": ["Locate carburetor"],
            })
            suit.execute_memory_write("L01", "BIG49", 2, {
                "record_id": "irr-1", "task_id": "other-task", "object_id": "alternator",
                "applies_to": ["other-task"], "verified_steps": ["Remove alternator"],
            })
            suit.execute_memory_write("L01", "BIG49", 3, {
                "record_id": "mis-1", "task_id": "chevy-carb-09", "object_id": "carburetor",
                "verified_steps": ["Reinstall carburetor"], "stale": True,
            })
            reconciler = ExperienceReconciler(closet, "L01")
            for strat_name in ("direct", "fetcher", "holder", "hybrid"):
                cfg = EXPERIMENTAL_MEMORY_CONFIGS[strat_name]
                cold = reconciler.compare_memory_case("chevy-carb-09", [], memory_config=cfg)
                rel = reconciler.compare_memory_case("chevy-carb-09", [{"record_id": "rel-1", "family": "BIG49", "local_index": 1}], memory_config=cfg)
                irr = reconciler.compare_memory_case("chevy-carb-09", [{"record_id": "irr-1", "family": "BIG49", "local_index": 2}], memory_config=cfg)
                mis = reconciler.compare_memory_case("chevy-carb-09", [{"record_id": "mis-1", "family": "BIG49", "local_index": 3, "expected_revision": 99}], memory_config=cfg)
                self.assertEqual(cold["accepted_count"], 0)
                self.assertEqual(rel["accepted_count"], 1)
                self.assertEqual(irr["accepted_count"], 0)
                self.assertEqual(mis["accepted_count"], 0)

    def test_t10_task_continuity_genuine_restart_recovers_chevrolet_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            _, _, suit, continuity, closet = _make_runtime(td_path)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write", "tool.dispatch"}, allowed_block_ids=set(range(2208)), max_steps=200)
            suit.register_tool("wrench", lambda args: {"status": "OK", "observed": {"done": True}})
            action = suit.dispatch_external_action(
                "L01", "chevy-carb-10", "wrench", "carburetor", "reassemble",
                {"step": "Reassemble carburetor"}, idempotency_key="k-10",
                task_block_index=0, verify_fn=lambda _: True,
            )
            ExperienceReconciler(closet, "L01").save_task_context(
                task_id="chevy-carb-10",
                goal="Service Chevrolet carburetor",
                environment="garage",
                objects=["chevrolet", "carburetor"],
                tools=["wrench"],
                procedure=CHEVROLET_CARBURETOR_PROCEDURE,
                last_milestone="Carburetor reassembled",
            )
            suit.close()
            continuity.close()

            _, _, suit2, _, closet2 = _make_runtime(td_path, cleanup_case=self)
            suit2.authorize_agent("L01", {"task.run", "memory.read", "memory.write", "tool.dispatch"}, allowed_block_ids=set(range(2208)), max_steps=200)
            resumed = ExperienceReconciler(closet2, "L01").resume_task("chevy-carb-10", task_block_index=0)
            self.assertEqual(resumed["environment"], "garage")
            self.assertEqual(resumed["last_milestone"], "Carburetor reassembled")
            self.assertIn("Reinstall carburetor", resumed["unresolved_steps"])
            self.assertEqual(resumed["action_refs"][0], action["action_id"])

    def test_t11_no_full_memory_scan_on_startup_or_continuation(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, closet = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)), max_steps=200)
            suit.execute_memory_write("L01", "BIG49", 5, {"record_id": "exp-5", "task_id": "chevy-carb-11"})
            reconciler = ExperienceReconciler(closet, "L01")
            res = reconciler.reconcile_task(
                task_id="chevy-carb-11",
                goal="Continue work",
                environment="garage",
                objects=["carburetor"],
                tools=["wrench"],
                observations=[],
                last_milestone="Carburetor reassembled",
                procedure=CHEVROLET_CARBURETOR_PROCEDURE,
                memory_refs=[{"record_id": "exp-5", "family": "BIG49", "local_index": 5}],
            )
            self.assertLess(res["blocks_scanned"], 10)
            self.assertLess(res["blocks_scanned"], 2208)

    def test_t12_suit_action_history_separates_observations_from_interpretations(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, _ = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"tool.dispatch"})
            suit.register_tool("feeler_gauge", lambda args: {
                "status": "OK",
                "observed": {"gap_mm": 0.45},
                "measured": [{"value": 0.45, "unit": "mm"}],
            })
            rec = suit.dispatch_external_action(
                "L01", "chevy-carb-12", "feeler_gauge", "float_bowl", "measure_gap",
                {}, idempotency_key="k-12",
            )
            suit.action_journal.append_interpretation(rec["action_id"], "U13", {"diagnosis": "float_level_within_spec"})
            stored = suit.action_journal.get_action(rec["action_id"])
            self.assertEqual(stored["observed_sensor_evidence"], {"gap_mm": 0.45})
            self.assertEqual(len(stored["interpretations"]), 1)
            self.assertNotIn("diagnosis", stored["observed_sensor_evidence"])

    def test_t13_capacity_behavior_bounded_journal_and_small49_protection(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, _ = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent("L01", {"memory.read", "memory.write", "tool.dispatch"}, allowed_block_ids=set(range(2208)), max_steps=200)
            suit.register_tool("wrench", lambda args: {"status": "OK"})
            for i in range(70):
                suit.dispatch_external_action(
                    "L01", "chevy-carb-13", "wrench", "carburetor", "turn",
                    {"step": i}, idempotency_key=f"k-13-{i}",
                )
            self.assertEqual(len(suit.action_journal.list_for_task("chevy-carb-13")), 70)
            self.assertEqual(suit.adapter.small.count("workspace_large"), 0)
            for i in range(64):
                suit.execute_memory_write("L01", "SMALL49", 384, {"content": f"slot-{i}"}, bucket="workspace_large")
            with self.assertRaises(Rejected) as ctx:
                suit.execute_memory_write("L01", "SMALL49", 384, {"content": "overflow"}, bucket="workspace_large")
            self.assertIn("CAPACITY_EXHAUSTED", str(ctx.exception))
            self.assertEqual(suit.adapter.small.count("workspace_large"), 64)

    def test_t14_existing_regressions_intact(self):
        from contract.functions025 import OPERATIONS
        from crampu.controller import BIG49, SMALL49, TOTAL
        self.assertEqual(BIG49, 1600)
        self.assertEqual(SMALL49, 608)
        self.assertEqual(TOTAL, 2208)
        self.assertIn("L03", OPERATIONS)
        self.assertIn("U16", OPERATIONS)

    def test_t15_generalized_non_chevrolet_task_resumption(self):
        """Unfamiliar software-release task resumes without hard-coded garage/carburetor/wrench defaults."""
        release_proc = (
            {"step_no": 1, "name": "Run unit tests", "operation": "run_tests", "object_id": "repo"},
            {"step_no": 2, "name": "Build wheel", "operation": "build_wheel", "object_id": "artifact"},
            {"step_no": 3, "name": "Deploy to staging", "operation": "deploy_staging", "object_id": "staging_cluster"},
            {"step_no": 4, "name": "Verify health endpoint", "operation": "check_health", "object_id": "staging_cluster"},
        )
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            _, _, suit, continuity, closet = _make_runtime(td_path)
            suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write", "tool.dispatch"}, allowed_block_ids=set(range(2208)))
            suit.register_tool("pytest_runner", lambda _args: {"status": "OK", "observed": {"passed": 42}})
            act = suit.dispatch_external_action(
                "L01", "release-42", "pytest_runner", "repo", "run_tests",
                {}, idempotency_key="rel-tests-1", task_block_index=0, verify_fn=lambda _: True,
            )
            ExperienceReconciler(closet, "L01").save_task_context(
                task_id="release-42",
                goal="Release service v42 to staging",
                environment="ci_pipeline",
                objects=["repo", "artifact", "staging_cluster"],
                tools=["pytest_runner", "deployer"],
                procedure=release_proc,
                last_milestone="Run unit tests",
            )
            suit.close()
            continuity.close()

            _, _, suit2, _, closet2 = _make_runtime(td_path, cleanup_case=self)
            suit2.authorize_agent("L01", {"task.run", "memory.read"}, allowed_block_ids=set(range(2208)))
            resumed = ExperienceReconciler(closet2, "L01").resume_task("release-42", task_block_index=0)
            self.assertEqual(resumed["environment"], "ci_pipeline")
            self.assertEqual(resumed["objects"], ["repo", "artifact", "staging_cluster"])
            self.assertEqual(resumed["tools"], ["pytest_runner", "deployer"])
            self.assertEqual(len(resumed["procedure"]), 4)
            self.assertEqual(resumed["action_refs"], [act["action_id"]])
            self.assertIn("Deploy to staging", resumed["unresolved_steps"])
            self.assertNotIn("carburetor", str(resumed).lower())
            self.assertNotIn("garage", str(resumed).lower())

    def test_t16_uncertain_outcome_blocks_replay_until_verified(self):
        """Interrupted execution records OUTCOME_UNKNOWN, blocks replay, and resolves via tool probe."""
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            _, _, suit, continuity, _ = _make_runtime(td_path)
            suit.authorize_agent("L01", {"tool.dispatch"})
            dispatch_calls = []

            def flaky_deploy(_args):
                dispatch_calls.append("dispatched")
                raise ConnectionResetError("connection_dropped_after_send")

            suit.register_tool(
                "deployer",
                flaky_deploy,
                recovery_verify_fn=lambda info: {
                    "confirmed_completed": True,
                    "observed": {"deployment_active": True, "object": info["object_id"]},
                    "measured": [{"value": 200, "unit": "http_status"}],
                },
            )
            with self.assertRaises(ConnectionResetError):
                suit.dispatch_external_action(
                    "L01", "deploy-16", "deployer", "staging_cluster", "deploy_staging",
                    {}, idempotency_key="dep-k1",
                )
            suit.close()
            continuity.close()

            # Restart: replay with same idempotency_key MUST NOT re-invoke deployer
            _, _, suit2, _, _ = _make_runtime(td_path, cleanup_case=self)
            suit2.authorize_agent("L01", {"tool.dispatch"})
            suit2.register_tool(
                "deployer",
                flaky_deploy,
                recovery_verify_fn=lambda info: {
                    "confirmed_completed": True,
                    "observed": {"deployment_active": True, "object": info["object_id"]},
                    "measured": [{"value": 200, "unit": "http_status"}],
                },
            )
            pending = suit2.action_journal.list_for_task("deploy-16")
            self.assertEqual(pending[0]["execution_state"], "OUTCOME_UNKNOWN")

            with self.assertRaises(UncertainActionOutcomeError):
                suit2.dispatch_external_action(
                    "L01", "deploy-16", "deployer", "staging_cluster", "deploy_staging",
                    {}, idempotency_key="dep-k1",
                )
            self.assertEqual(len(dispatch_calls), 1)

            # Deterministic tool-specific verification resolves OUTCOME_UNKNOWN -> COMPLETED/VERIFIED
            resolved = suit2.verify_interrupted_action("L01", pending[0]["action_id"])
            self.assertEqual(resolved["execution_state"], "COMPLETED")
            self.assertEqual(resolved["lifecycle_stage"], "VERIFIED")
            self.assertEqual(resolved["verification_result"], "VERIFIED")

    def test_t17_sqlite_connection_cleanup_no_resource_warnings(self):
        """Closing Suit/Adapter/Controller/Continuity emits zero ResourceWarnings."""
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            with tempfile.TemporaryDirectory() as td:
                _, _, suit, continuity, _ = _make_runtime(Path(td))
                suit.authorize_agent("L01", {"memory.read", "memory.write", "tool.dispatch"}, allowed_block_ids=set(range(2208)))
                suit.register_tool("ping", lambda _args: {"status": "OK"})
                suit.execute_memory_write("L01", "BIG49", 0, {"content": "clean"})
                suit.dispatch_external_action("L01", "clean-17", "ping", "node", "ping", {}, idempotency_key="p-17")
                suit.close()
                continuity.close()
            gc.collect()
            rws = [w for w in caught if issubclass(w.category, ResourceWarning)]
            self.assertEqual(rws, [])


if __name__ == "__main__":
    unittest.main()
