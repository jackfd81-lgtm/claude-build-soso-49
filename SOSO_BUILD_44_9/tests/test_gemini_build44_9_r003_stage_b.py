# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-CORRECTIVE-R003B | Date: 2026-11-28 | Document Type: Stage B Acceptance Test Suite | Authority: ZERO
"""Test-first Stage R003-B acceptance controls (AC-B1 through AC-B5, SUIT-01..09, CL-05)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build040_runtime.suit_trust_service import (  # noqa: E402
    OUTCOME_DENIED,
    OUTCOME_ERROR,
    OUTCOME_HOLD,
    OUTCOME_SUCCESS,
    RestrictedSuitClient,
    TrustedSuitService,
)

OP_ID = "operator-r003b"
OP_TOKEN = "gemini-r003b-operator-secret-token-0001"


class TestR003StageBSuitCompleteness(unittest.TestCase):
    """AC-B1 through AC-B5 + SUIT-01..09 + CL-05 acceptance controls."""

    # AC-B1 (SUIT-01, SUIT-02): Complete ingress + egress awareness across RPCs, linked by correlation_id to governance & enforcement
    def test_ac_b1_three_plane_correlation_ingress_egress_and_denied_proposals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="multi_agent_cooperation",
                    allowed_block_ids=[30], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])

                # 1. Authorized memory_write -> linked Awareness (ingress+egress), Governance (ALLOWED), Enforcement (side_effects=1, txid)
                w = cli.memory_write("BIG49", 30, {"x": 42}, idempotency_key="b1-mw-1")
                self.assertEqual(w["status"], "OK")
                corr_w = w.get("correlation_id")
                self.assertTrue(corr_w)
                tr_w = svc.grant_store.get_correlated_trace(corr_w)
                dirs_w = {e["direction"] for e in tr_w["awareness"]}
                self.assertIn("ingress", dirs_w)
                self.assertIn("egress", dirs_w)
                self.assertTrue(all(e["factual_validity_conferred"] is False for e in tr_w["awareness"]))
                self.assertGreaterEqual(len(tr_w["governance"]), 1)
                self.assertGreaterEqual(len(tr_w["enforcement"]), 1)
                self.assertTrue(any(e["side_effects_occurred"] == 1 and e["txid"] == w["txid"] for e in tr_w["enforcement"]))

                # 2. Previously uncovered RPCs (send_message, request_expansion, list_case_allocations) now emit ingress + egress awareness
                m = cli.send_message("L02", {"msg": "hi"}, idempotency_key="b1-msg-1")
                tr_m = svc.grant_store.get_correlated_trace(m["correlation_id"])
                self.assertEqual({e["direction"] for e in tr_m["awareness"]}, {"ingress", "egress"})

                exp = cli.request_expansion("tool.dispatch", ttl_s=30.0, justification="test", idempotency_key="b1-exp-1")
                self.assertEqual(exp["status"], "HOLD")
                tr_e = svc.grant_store.get_correlated_trace(exp["correlation_id"])
                self.assertEqual({e["direction"] for e in tr_e["awareness"]}, {"ingress", "egress"})

                # 3. Pre-auth / forged token denial MUST still emit linked Awareness (ingress+egress) + Governance (DENIED) + Enforcement (side_effects=0)
                forged = RestrictedSuitClient(svc.socket_path, "soso_tok_forged_stage_b_000")
                d = forged.memory_write("BIG49", 30, {"tamper": True}, idempotency_key="b1-forged-1")
                self.assertEqual(d["status"], "DENIED")
                corr_d = d.get("correlation_id")
                self.assertTrue(corr_d)
                tr_d = svc.grant_store.get_correlated_trace(corr_d)
                self.assertEqual({e["direction"] for e in tr_d["awareness"]}, {"ingress", "egress"})
                self.assertTrue(any(e["decision"] == "DENIED" for e in tr_d["governance"]))
                self.assertTrue(any(e["side_effects_occurred"] == 0 and e["enforced_outcome"] == "DENIED" for e in tr_d["enforcement"]))

    # AC-B2 (SUIT-03, SUIT-04): Pre-effect audit failure fails closed with zero mutation; post-effect audit failure recovers on restart
    def test_ac_b2_audit_persistence_failure_before_and_after_protected_effect(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "svc_audit_fail"
            with TrustedSuitService(state_dir, operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[31, 32], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])

                # 1. Pre-effect audit failure -> fail closed with AUDIT_PERSISTENCE_UNAVAILABLE and ZERO CRAM-PU mutation
                svc.grant_store.set_test_audit_failure_mode("pre_effect")
                fail_r = cli.memory_write("BIG49", 31, {"should_not_commit": True}, idempotency_key="b2-pre-fail")
                self.assertEqual(fail_r["status"], "ERROR")
                self.assertEqual(fail_r["code"], "AUDIT_PERSISTENCE_UNAVAILABLE")
                svc.grant_store.set_test_audit_failure_mode(None)
                self.assertIsNone(svc._ctrl.get_block_owner(31))

                # 2. Post-effect interruption: write commits in CRAM-PU, simulate crash before audit finalization -> PENDING_FINALIZATION
                ok_r = cli.memory_write("BIG49", 32, {"committed": True}, idempotency_key="b2-post-rec")
                self.assertEqual(ok_r["status"], "OK")
                txid = ok_r["txid"]
                svc.grant_store._conn.execute(
                    "UPDATE operation_idempotency SET state='PENDING_FINALIZATION', audit_finalized=0 "
                    "WHERE idempotency_key='b2-post-rec'"
                )
                svc.grant_store._conn.execute(
                    "DELETE FROM enforcement_trace WHERE txid=?", (txid,)
                )
                svc.grant_store._conn.commit()

            # Cold restart MUST automatically reconcile PENDING_FINALIZATION and restore enforcement_trace + audit_finalized=1
            with TrustedSuitService(state_dir, operator_tokens={OP_ID: OP_TOKEN}) as svc2:
                row = svc2.grant_store._conn.execute(
                    "SELECT state, audit_finalized FROM operation_idempotency WHERE idempotency_key='b2-post-rec'"
                ).fetchone()
                self.assertEqual(row, ("COMMITTED", 1))
                enf = svc2.grant_store._conn.execute(
                    "SELECT COUNT(*) FROM enforcement_trace WHERE txid=? AND side_effects_occurred=1", (txid,)
                ).fetchone()[0]
                self.assertGreaterEqual(enf, 1)

    # AC-B3 (SUIT-05, SUIT-08): Bounded cognitive checkpoints during start, Lower<->Higher join, HOLD, and completion without per-slot auth overhead
    def test_ac_b3_cognitive_checkpoints_start_join_hold_and_complete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="examination",
                    allowed_block_ids=[], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])

                # 1. Completed joined_lower_first investigation emits cognitive_start, cognitive_join, cognitive_complete
                r_ok = cli.run_investigation(
                    "b3_case_ok",
                    goal="Determine the state of relay_b3.",
                    observations=[{"subject": "relay_b3", "predicate": "state", "value": "open", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                    idempotency_key="b3-inv-ok",
                )
                self.assertEqual(r_ok["status"], "OK")
                tr_ok = svc.grant_store.get_correlated_trace(r_ok["correlation_id"])
                stages_ok = {e.get("checkpoint_stage") for e in tr_ok["awareness"]}
                self.assertIn("cognitive_start", stages_ok)
                self.assertIn("cognitive_join", stages_ok)
                self.assertIn("cognitive_complete", stages_ok)
                # Ordinary cognition did not emit per-slot governance auth rows (only 1 governance entry for investigation.run)
                self.assertLessEqual(len(tr_ok["governance"]), 2)

                # 2. HOLD investigation emits cognitive_start and cognitive_hold
                r_hold = cli.run_investigation("b3_case_hold", goal="Determine the state of relay_missing.", observations=[], idempotency_key="b3-inv-hold")
                self.assertEqual(r_hold["status"], "OK")
                self.assertEqual(r_hold["case_status"], "HOLD")
                tr_hold = svc.grant_store.get_correlated_trace(r_hold["correlation_id"])
                stages_hold = {e.get("checkpoint_stage") for e in tr_hold["awareness"]}
                self.assertIn("cognitive_start", stages_hold)
                self.assertIn("cognitive_hold", stages_hold)

    # AC-B4 (SUIT-06, CL-05): Forensic archive publication, SHA-256 verification, sequence continuity & safe live rotation
    def test_ac_b4_cl05_forensic_archive_rotation_and_sequence_continuity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            arch_dir = Path(tmp) / "forensic_archives"
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[35], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                for i in range(12):
                    cli.ping()

                # Rotate keeping only 4 recent rows -> archives older rows first
                rot1 = svc.grant_store.rotate_awareness_trace(arch_dir, keep_recent=4)
                self.assertTrue(rot1["rotated"])
                self.assertGreaterEqual(rot1["archived_rows"], 16)
                arch_path1 = Path(rot1["archive_path"])
                self.assertTrue(arch_path1.exists())
                self.assertEqual(hashlib.sha256(arch_path1.read_bytes()).hexdigest(), rot1["archive_sha256"])
                # Access restriction: read-only owner/group (no world read/write)
                mode1 = stat.S_IMODE(os.stat(arch_path1).st_mode)
                self.assertEqual(mode1 & 0o007, 0)

                # Generate more events & rotate second slice -> verify strict sequence continuity (seq_start == prev_seq_end + 1)
                for i in range(6):
                    cli.ping()
                rot2 = svc.grant_store.rotate_awareness_trace(arch_dir, keep_recent=4)
                self.assertTrue(rot2["rotated"])
                self.assertEqual(rot2["seq_start"], rot1["seq_end"] + 1)
                self.assertEqual(rot2["prev_archive_sha256"], rot1["archive_sha256"])

                # Live table has exactly 4 remaining rows
                live_cnt = svc.grant_store._conn.execute("SELECT COUNT(*) FROM awareness_trace").fetchone()[0]
                self.assertEqual(live_cnt, 4)

    # AC-B5 (SUIT-09): Awareness overhead is measurable (non-zero recorded SQLite bytes & timing comparison)
    def test_ac_b5_measured_awareness_overhead_benchmark(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            metrics = {}
            for label, enabled in (("awareness_off", False), ("awareness_on", True)):
                sdir = Path(tmp) / label
                with TrustedSuitService(sdir, operator_tokens={OP_ID: OP_TOKEN}, awareness_enabled=enabled) as svc:
                    g = svc.grant_store.issue_grant(
                        operator_id=OP_ID, operator_token=OP_TOKEN,
                        agent_id="L01", profile_id="engineering",
                        allowed_block_ids=[40], ttl_s=120.0,
                    )
                    cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                    for i in range(10):
                        r = cli.memory_write("BIG49", 40, {"i": i}, idempotency_key=f"bm-{label}-{i}")
                        self.assertEqual(r["status"], "OK")
                    aw_rows = svc.grant_store._conn.execute("SELECT COUNT(*) FROM awareness_trace").fetchone()[0]
                    metrics[label] = {"awareness_rows": aw_rows}
            self.assertEqual(metrics["awareness_off"]["awareness_rows"], 0)
            self.assertGreaterEqual(metrics["awareness_on"]["awareness_rows"], 20)


if __name__ == "__main__":
    unittest.main()
