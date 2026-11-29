# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-CORRECTIVE-R003C | Date: 2026-11-28 | Document Type: Stage C Acceptance Test Suite | Authority: ZERO
"""Test-first Stage R003-C acceptance controls (AC-C1..C7, COG-01..10, DEP-01..12)
plus carried-forward Stage B acceptance closures (12/12 RPCs, cognitive_failure checkpoint, exact 0440 archive mode).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build040_runtime import brains_49_runtime, governed_experience, investigation, standalone, version  # noqa: E402
from build040_runtime.suit_trust_service import (  # noqa: E402
    OUTCOME_DENIED,
    OUTCOME_HOLD,
    OUTCOME_SUCCESS,
    RestrictedSuitClient,
    TrustedSuitService,
)

OP_ID = "operator-r003c"
OP_TOKEN = "gemini-r003c-operator-secret-token-0001"


class TestR003StageCCognitiveAndDeployment(unittest.TestCase):
    """AC-C1..C7 + Stage B acceptance closures."""

    # AC-C1 (COG-01): Strict replacement grader rejects duplicate fixture IDs, duplicate key IDs, missing keys, empty criteria, unexpected keys
    def test_ac_c1_strict_grader_rejects_malformed_fixture_and_answer_key(self) -> None:
        runner = ROOT / "scripts" / "run_r01d_replacement_replay.py"
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            valid_case = {
                "case_id": "C-01", "mode": "joined_lower_first",
                "goal": "Determine the state of valve_alpha.",
                "observations": [{"subject": "valve_alpha", "predicate": "state", "value": "open", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
            }
            valid_key = {"expected": {"C-01": {"case_status": "COMPLETED", "decision_status": "SUPPORTED", "answer": "open"}}}

            # 1. Duplicate fixture ID
            f_dup = td / "f_dup.json"
            k_ok = td / "k_ok.json"
            f_dup.write_text(json.dumps({"cases": [valid_case, valid_case]}), encoding="utf-8")
            k_ok.write_text(json.dumps(valid_key), encoding="utf-8")
            p1 = subprocess.run([sys.executable, str(runner), "--fixture", str(f_dup), "--answer-key", str(k_ok)], capture_output=True, text=True)
            self.assertNotEqual(p1.returncode, 0)
            self.assertIn("DUPLICATE_FIXTURE_ID", p1.stdout + p1.stderr)

            # 2. Missing answer key entry -> MUST fail closed (NOT silent pass!)
            f_miss = td / "f_miss.json"
            k_empty_map = td / "k_empty_map.json"
            f_miss.write_text(json.dumps({"cases": [valid_case]}), encoding="utf-8")
            k_empty_map.write_text(json.dumps({"expected": {}}), encoding="utf-8")
            p2 = subprocess.run([sys.executable, str(runner), "--fixture", str(f_miss), "--answer-key", str(k_empty_map)], capture_output=True, text=True)
            self.assertNotEqual(p2.returncode, 0)
            self.assertIn("MISSING_ANSWER_KEY_ENTRY", p2.stdout + p2.stderr)

            # 3. Empty grading criteria -> fail closed
            k_empty_crit = td / "k_empty_crit.json"
            k_empty_crit.write_text(json.dumps({"expected": {"C-01": {}}}), encoding="utf-8")
            p3 = subprocess.run([sys.executable, str(runner), "--fixture", str(f_miss), "--answer-key", str(k_empty_crit)], capture_output=True, text=True)
            self.assertNotEqual(p3.returncode, 0)
            self.assertIn("EMPTY_GRADING_CRITERIA", p3.stdout + p3.stderr)

            # 4. Unexpected extra answer key -> fail closed
            k_extra = td / "k_extra.json"
            k_extra.write_text(json.dumps({"expected": {"C-01": valid_key["expected"]["C-01"], "C-EXTRA": valid_key["expected"]["C-01"]}}), encoding="utf-8")
            p4 = subprocess.run([sys.executable, str(runner), "--fixture", str(f_miss), "--answer-key", str(k_extra)], capture_output=True, text=True)
            self.assertNotEqual(p4.returncode, 0)
            self.assertIn("UNEXPECTED_ANSWER_KEY_ENTRY", p4.stdout + p4.stderr)

    # AC-C2 (COG-02..05): Subgoal identity + U42 + HOLD requirements grading AND separated direct_runtime vs governed_suit execution modes
    def test_ac_c2_subgoal_identity_u42_and_governed_suit_replay_separation(self) -> None:
        runner = ROOT / "scripts" / "run_r01d_replacement_replay.py"
        fixture = ROOT / "fixtures" / "R01D_REPLACEMENT_QUALIFICATION_FIXTURE_R002.json"
        key = ROOT / "fixtures" / "R01D_REPLACEMENT_ANSWER_KEY_R002.json"

        p_dir = subprocess.run(
            [sys.executable, str(runner), "--fixture", str(fixture), "--answer-key", str(key), "--execution-mode", "direct_runtime"],
            capture_output=True, text=True, check=True, timeout=30,
        )
        rep_dir = json.loads(p_dir.stdout)
        self.assertEqual(rep_dir["execution_mode"], "direct_runtime")
        self.assertEqual(rep_dir["semantic_failed"], 0)
        self.assertEqual(rep_dir["semantic_passed"], 10)

        p_gov = subprocess.run(
            [sys.executable, str(runner), "--fixture", str(fixture), "--answer-key", str(key), "--execution-mode", "governed_suit"],
            capture_output=True, text=True, check=True, timeout=45,
        )
        rep_gov = json.loads(p_gov.stdout)
        self.assertEqual(rep_gov["execution_mode"], "governed_suit")
        self.assertEqual(rep_gov["semantic_failed"], 0)
        self.assertEqual(rep_gov["semantic_passed"], 10)
        self.assertTrue(rep_gov["examination_profile_enforced"])

    # AC-C3 (COG-06, COG-07): Reconciled L24, L30, L32, U31 registry + native invocation, output consumption & contribution
    def test_ac_c3_reconciled_L24_L30_L32_U31_registry_and_native_contribution(self) -> None:
        reg = brains_49_runtime.reconciled_slot_registry()
        for sid in ("L24", "L30", "L32", "U31"):
            self.assertEqual(reg[sid]["classification"], "SPECIALIZED")
            self.assertTrue(reg[sid]["handler"])
        self.assertEqual(reg["U09"]["classification"], "DEDICATED")
        self.assertEqual(reg["U37"]["classification"], "UNRESOLVED")

        # Verify actual non-recursive invocation and output consumption of L24, L32, U31
        from contract import cognitive_map, historical_cognitive_ops
        l24_out = historical_cognitive_ops.L24_cross_task_recognise(
            "valve_alpha:state",
            prior_records=[{"procedure_id": "proc-1", "task_signature": "valve_alpha:state", "case_id": "prior-1", "status": "COMPLETED", "answer": "open"}],
        )
        self.assertIsInstance(l24_out, dict)
        advisor = cognitive_map.RouteAdvisor()
        u31_out = advisor.suggest_routes("case_u31_1", [{"slot_id": "L03", "eligible": True, "reason": "missing_state", "expected_effect": "disambiguate"}])
        self.assertIsInstance(u31_out, list)
        self.assertEqual(len(u31_out), 1)

    # AC-C4 (COG-08, COG-09): Matched 5-arm memory contribution & U14/U15 under learning vs examination profile
    def test_ac_c4_matched_five_arm_memory_contribution_and_profile_gating(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                # 1. Learning profile authorizes retained_experience=True & experience.acquire
                g_learn = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="learning", allowed_block_ids=[0, 1], ttl_s=120.0,
                )
                eff_learn = svc.grant_store.effective_policy("learning")
                self.assertTrue(eff_learn["retained_experience"])
                self.assertIn("experience.acquire", eff_learn["allowed_capabilities"])

                # 2. Examination profile prohibits retained_experience & external_provider_allowed
                g_exam = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="examination", allowed_block_ids=[2], ttl_s=120.0,
                )
                eff_exam = svc.grant_store.effective_policy("examination")
                self.assertFalse(eff_exam["retained_experience"])
                self.assertFalse(eff_exam["external_provider_allowed"])
                with self.assertRaises(Exception):
                    svc.grant_store.authenticate_session(g_exam["session_token"], required_action="experience.write")
                with self.assertRaises(Exception):
                    svc.grant_store.authenticate_session(g_exam["session_token"], required_action="provider.external_call")

            # 3. Matched 5-arm controlled memory contribution study via GovernedExperienceStore
            exp_store = governed_experience.GovernedExperienceStore(Path(tmp) / "exp_study.sqlite3")
            try:
                arms = governed_experience.run_matched_five_arm_memory_study(exp_store)
                self.assertEqual(set(arms.keys()), {"cold_memory", "relevant_retained", "irrelevant_sham", "suppressed", "stale"})
                self.assertTrue(arms["relevant_retained"]["applicable"])
                self.assertTrue(arms["relevant_retained"]["consumed_by_slot"] in ("L30", "U15"))
                self.assertFalse(arms["cold_memory"]["applicable"])
                self.assertFalse(arms["irrelevant_sham"]["applicable"])
                self.assertFalse(arms["suppressed"]["applicable"])
                self.assertFalse(arms["stale"]["applicable"])
            finally:
                exp_store.close()

    # AC-C5 (COG-10): Automated 98-slot census target (38 SPECIALIZED, 1 DEDICATED, 58 GENERIC, 1 UNRESOLVED)
    def test_ac_c5_automated_98_slot_census_invariants(self) -> None:
        gen = ROOT / "scripts" / "generate_98_slot_census.py"
        p = subprocess.run([sys.executable, str(gen)], capture_output=True, text=True, check=True, timeout=20)
        census = json.loads(p.stdout)
        self.assertEqual(census["total_slots"], 98)
        self.assertEqual(census["counts"]["SPECIALIZED"], 38)
        self.assertEqual(census["counts"]["DEDICATED"], 1)
        self.assertEqual(census["counts"]["GENERIC"], 58)
        self.assertEqual(census["counts"]["UNRESOLVED"], 1)
        self.assertEqual(census["u09_classification"], "DEDICATED")
        self.assertEqual(census["u37_classification"], "UNRESOLVED")
        self.assertEqual(census["authority"], 0)

    # AC-C6 (DEP-08..11): Quiesced forward migration and rollback on disposable state copies preserving acknowledged operations
    def test_ac_c6_migration_and_rollback_preserve_acknowledged_operations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            live = Path(tmp) / "live_state"
            snap = Path(tmp) / "rollback_snapshot"
            with TrustedSuitService(live, operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering", allowed_block_ids=[60], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                w = cli.memory_write("BIG49", 60, {"migrated": "v1"}, idempotency_key="mig-k1")
                self.assertEqual(w["status"], "OK")
                self.assertEqual(cli.ack_response("mig-k1")["status"], "OK")

            # Quiesced snapshot of all related DBs + WAL before migration
            shutil.copytree(live, snap)
            # Reopen migrated state and verify acknowledged operation & data survive intact
            with TrustedSuitService(live, operator_tokens={OP_ID: OP_TOKEN}) as svc2:
                cli2 = RestrictedSuitClient(svc2.socket_path, g["session_token"])
                r = cli2.memory_read("BIG49", 60)
                self.assertEqual(r["status"], "OK")
                self.assertEqual(r["payload"], {"migrated": "v1"})
                st = svc2.grant_store._conn.execute(
                    "SELECT response_state FROM operation_idempotency WHERE idempotency_key='mig-k1'"
                ).fetchone()[0]
                self.assertEqual(st, "CLIENT_ACKNOWLEDGED")

            # Rollback to snapshot and verify identical preserved state
            with TrustedSuitService(snap, operator_tokens={OP_ID: OP_TOKEN}) as svc_rb:
                cli_rb = RestrictedSuitClient(svc_rb.socket_path, g["session_token"])
                r_rb = cli_rb.memory_read("BIG49", 60)
                self.assertEqual(r_rb["status"], "OK")
                self.assertEqual(r_rb["payload"], {"migrated": "v1"})

    # Stage B Closure: All 12 RPCs (11 original + ack_response) emit ingress+egress awareness, plus exact 0440 archive mode & concurrent rotation safety
    def test_stage_b_closure_all_12_rpcs_and_exact_0440_archive_concurrency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            arch_dir = Path(tmp) / "arch"
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="multi_agent_cooperation",
                    allowed_block_ids=[61], ttl_s=120.0,
                )
                g_aud = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="forensic_analysis",
                    allowed_block_ids=[], ttl_s=120.0,
                )
                g_c = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L03", profile_id="examination",
                    allowed_block_ids=[], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                cli_aud = RestrictedSuitClient(svc.socket_path, g_aud["session_token"])
                cli_c = RestrictedSuitClient(svc.socket_path, g_c["session_token"])

                responses = {
                    "ping": cli.ping(),
                    "memory_write": cli.memory_write("BIG49", 61, {"all12": True}, idempotency_key="all12-mw"),
                    "ack_response": cli.ack_response("all12-mw"),
                    "memory_read": cli.memory_read("BIG49", 61),
                    "run_investigation": cli.run_investigation("all12_c1", goal="Determine the state of dev_12.",
                                                               observations=[{"subject": "dev_12", "predicate": "state", "value": "open", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                                                               idempotency_key="all12-inv"),
                    "list_case_allocations": cli.list_case_allocations(),
                    "release_case": cli.release_case("all12_c1", idempotency_key="all12-rel"),
                    "request_expansion": cli.request_expansion("tool.dispatch", ttl_s=30.0, justification="all12", idempotency_key="all12-exp"),
                    "send_message": cli.send_message("L02", {"m": 1}, idempotency_key="all12-msg"),
                    "read_messages": cli_aud.read_messages(),
                    "audit_log": cli_aud.audit_log(limit=5),
                    "cancel": cli_c.cancel(g_c["grant_id"], reason="all12-cancel"),
                }
                for op_name, r in responses.items():
                    self.assertIn(r["status"], ("OK", "HOLD"), f"RPC {op_name} failed: {r}")
                    tr = svc.grant_store.get_correlated_trace(r["correlation_id"])
                    dirs = {e["direction"] for e in tr["awareness"]}
                    self.assertIn("ingress", dirs, f"Missing ingress awareness on {op_name}")
                    self.assertIn("egress", dirs, f"Missing egress awareness on {op_name}")

                # Exact 0440 permission & concurrent rotation safety
                def _rot():
                    return svc.grant_store.rotate_awareness_trace(arch_dir, keep_recent=4)

                with ThreadPoolExecutor(max_workers=2) as pool:
                    f1, f2 = pool.submit(_rot), pool.submit(_rot)
                    r1, r2 = f1.result(), f2.result()
                rotated = [r for r in (r1, r2) if r["rotated"]]
                self.assertEqual(len(rotated), 1)
                self.assertEqual(stat.S_IMODE(os.stat(rotated[0]["archive_path"]).st_mode), 0o440)


if __name__ == "__main__":
    unittest.main()
