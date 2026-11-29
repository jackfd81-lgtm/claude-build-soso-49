# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-CORRECTIVE-R003A | Date: 2026-11-28 | Document Type: Stage A Acceptance Test Suite | Authority: ZERO
"""Test-first Stage R003-A acceptance controls (AC-A1 through AC-A11 + CL-01 through CL-06).

Covers OP-01 through OP-10 with positive controls, negative controls, and raw durable SQLite/CRAM-PU verification.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build040_runtime.suit_trust_service import (  # noqa: E402
    OUTCOME_DENIED,
    OUTCOME_SUCCESS,
    RestrictedSuitClient,
    TrustBoundaryError,
    TrustedSuitService,
)

OP_ID = "operator-r003a"
OP_TOKEN = "gemini-r003a-operator-secret-token-0001"


class TestR003StageAOperationalIntegrity(unittest.TestCase):
    """AC-A1 through AC-A11 + CL-01 through CL-06 acceptance controls."""

    def _raw_call(self, sock_path: Path | str, req: dict) -> dict:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(15.0)
            s.connect(str(sock_path))
            s.sendall((json.dumps(req, sort_keys=True, default=str) + "\n").encode("utf-8"))
            buf = b""
            while b"\n" not in buf:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        return json.loads(buf.decode("utf-8").strip())

    # AC-A1: Mandatory logical idempotency_key & interrupted retry returns identical txid/revision with zero duplicate side effect
    def test_ac_a1_idempotency_key_required_and_retry_is_exactly_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[10], ttl_s=120.0,
                )
                # Negative control: raw mutating RPC without idempotency_key fails closed
                raw_no_key = self._raw_call(svc.socket_path, {
                    "op": "memory_write", "family": "BIG49", "index": 10,
                    "payload": {"v": 1}, "session_token": g["session_token"], "nonce": "n_missing_key_1",
                })
                self.assertEqual(raw_no_key["status"], "DENIED")
                self.assertEqual(raw_no_key["code"], "MISSING_IDEMPOTENCY_KEY")

                # Positive control: first write + retry with same idempotency_key & fresh nonce
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                r1 = cli.memory_write("BIG49", 10, {"v": 1}, idempotency_key="op-mw-001")
                self.assertEqual(r1["status"], "OK")
                self.assertEqual(r1["revision"], 1)
                self.assertFalse(r1.get("idempotent_replay", False))

                r2 = cli.memory_write("BIG49", 10, {"v": 1}, idempotency_key="op-mw-001")
                self.assertEqual(r2["status"], "OK")
                self.assertTrue(r2.get("idempotent_replay"))
                self.assertEqual(r2["txid"], r1["txid"])
                self.assertEqual(r2["revision"], 1)

                # Durable evidence: only 1 COMMIT transition in CRAM-PU and steps_used == 1
                steps = svc.grant_store._conn.execute(
                    "SELECT steps_used FROM agent_grants WHERE grant_id=?", (g["grant_id"],)
                ).fetchone()[0]
                self.assertEqual(steps, 1)
                commits = svc._ctrl._db.execute(
                    "SELECT COUNT(*) FROM transitions WHERE block_id=10 AND action='COMMIT'"
                ).fetchone()[0]
                self.assertEqual(commits, 1)

    # AC-A2 + CL-01: Concurrent duplicate logical requests serialized; stale worker fenced after superseded generation
    def test_ac_a2_cl01_concurrent_duplicates_serialized_and_stale_worker_fenced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[11, 12], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                barrier = threading.Barrier(3)

                def _dup():
                    barrier.wait()
                    return cli.memory_write("BIG49", 11, {"concurrent": True}, idempotency_key="op-dup-001")

                with ThreadPoolExecutor(max_workers=3) as pool:
                    outs = [f.result() for f in [pool.submit(_dup) for _ in range(3)]]
                for o in outs:
                    self.assertEqual(o["status"], "OK")
                    self.assertEqual(o["revision"], 1)
                self.assertEqual(len({o["txid"] for o in outs}), 1)
                commits = svc._ctrl._db.execute(
                    "SELECT COUNT(*) FROM transitions WHERE block_id=11 AND action='COMMIT'"
                ).fetchone()[0]
                self.assertEqual(commits, 1)

                # CL-01: Fencing generation blocks stale worker commit after lease supersede
                res1 = svc.grant_store.reserve_operation(
                    grant_id=g["grant_id"], agent_id="L01", op="memory_write",
                    idempotency_key="op-fence-001", request_sha256="abc123",
                    worker_epoch="epoch-1", lease_ttl_s=0.01,
                )
                gen1 = res1["fencing_generation"]
                time.sleep(0.03)
                # Recovery worker supersedes expired lease with gen2 > gen1
                res2 = svc.grant_store.supersede_abandoned_operation(
                    grant_id=g["grant_id"], op="memory_write",
                    idempotency_key="op-fence-001", new_worker_epoch="epoch-2", lease_ttl_s=30.0,
                )
                gen2 = res2["fencing_generation"]
                self.assertGreater(gen2, gen1)
                # Stale worker (gen1) MUST be fenced out before commit
                with self.assertRaises(TrustBoundaryError) as ctx:
                    svc.grant_store.assert_fencing_generation(
                        grant_id=g["grant_id"], op="memory_write",
                        idempotency_key="op-fence-001", expected_generation=gen1,
                    )
                self.assertEqual(ctx.exception.code, "STALE_WORKER_FENCED")

    # AC-A3: Intentional repeated operations with distinct idempotency keys execute distinctly
    def test_ac_a3_intentional_repeats_with_distinct_keys_increment_revision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[13], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                r1 = cli.memory_write("BIG49", 13, {"v": "same"}, idempotency_key="op-int-1")
                r2 = cli.memory_write("BIG49", 13, {"v": "same"}, idempotency_key="op-int-2")
                self.assertEqual(r1["status"], "OK")
                self.assertEqual(r2["status"], "OK")
                self.assertEqual(r1["revision"], 1)
                self.assertEqual(r2["revision"], 2)
                self.assertNotEqual(r1["txid"], r2["txid"])

    # AC-A4: Same-key payload mismatch rejected in IN_PROGRESS, COMMITTED, and FAILED_RECOVERABLE
    def test_ac_a4_payload_mismatch_rejected_across_all_operation_states(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[14], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                # 1. COMMITTED state mismatch
                self.assertEqual(cli.memory_write("BIG49", 14, {"v": 1}, idempotency_key="op-mis-comm")["status"], "OK")
                d1 = cli.memory_write("BIG49", 14, {"v": 2}, idempotency_key="op-mis-comm")
                self.assertEqual(d1["status"], "DENIED")
                self.assertEqual(d1["code"], "IDEMPOTENCY_PAYLOAD_MISMATCH")

                # 2. IN_PROGRESS state mismatch
                svc.grant_store.reserve_operation(
                    grant_id=g["grant_id"], agent_id="L01", op="memory_write",
                    idempotency_key="op-mis-inprog", request_sha256="original_digest_1",
                    worker_epoch="epoch-live", lease_ttl_s=60.0,
                )
                d2 = cli.memory_write("BIG49", 14, {"v": 999}, idempotency_key="op-mis-inprog")
                self.assertEqual(d2["status"], "DENIED")
                self.assertEqual(d2["code"], "IDEMPOTENCY_PAYLOAD_MISMATCH")

                # 3. FAILED_RECOVERABLE state mismatch
                svc.grant_store.reserve_operation(
                    grant_id=g["grant_id"], agent_id="L01", op="memory_write",
                    idempotency_key="op-mis-fail", request_sha256="original_digest_2",
                    worker_epoch="epoch-dead", lease_ttl_s=0.01,
                )
                svc.grant_store._conn.execute(
                    "UPDATE operation_idempotency SET state='FAILED_RECOVERABLE' WHERE idempotency_key='op-mis-fail'"
                )
                svc.grant_store._conn.commit()
                d3 = cli.memory_write("BIG49", 14, {"v": 888}, idempotency_key="op-mis-fail")
                self.assertEqual(d3["status"], "DENIED")
                self.assertEqual(d3["code"], "IDEMPOTENCY_PAYLOAD_MISMATCH")

    # AC-A5 + AC-A6 + CL-04: Post-commit crash reconciliation, exactly-once budget, and operation-specific CLIENT_ACKNOWLEDGED
    def test_ac_a5_a6_cl04_post_commit_crash_reconciles_once_and_requires_explicit_ack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "svc_rec"
            with TrustedSuitService(state_dir, operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[15, 16], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                r1 = cli.memory_write("BIG49", 15, {"durable": "yes"}, idempotency_key="op-crash-1")
                self.assertEqual(r1["status"], "OK")
                txid1 = r1["txid"]

                # Simulate crash AFTER CRAM-PU commit BEFORE operation_idempotency finalized
                svc.grant_store._conn.execute(
                    "UPDATE operation_idempotency SET state='IN_PROGRESS', owner_worker_epoch='dead-epoch', "
                    "lease_expires_at=0, audit_finalized=0, response_json=NULL WHERE idempotency_key='op-crash-1'"
                )
                svc.grant_store._conn.commit()

            # Cold restart + retry MUST reconcile against CRAM-PU transitions(txid) with zero duplicate write or extra budget debit
            with TrustedSuitService(state_dir, operator_tokens={OP_ID: OP_TOKEN}) as svc2:
                cli2 = RestrictedSuitClient(svc2.socket_path, g["session_token"])
                r_rec = cli2.memory_write("BIG49", 15, {"durable": "yes"}, idempotency_key="op-crash-1")
                self.assertEqual(r_rec["status"], "OK")
                self.assertTrue(r_rec.get("idempotent_replay"))
                self.assertEqual(r_rec["txid"], txid1)
                self.assertEqual(r_rec["revision"], 1)

                # Budget debited strictly once
                steps = svc2.grant_store._conn.execute(
                    "SELECT steps_used FROM agent_grants WHERE grant_id=?", (g["grant_id"],)
                ).fetchone()[0]
                self.assertEqual(steps, 1)

                # CL-04: Unrelated subsequent invocation does NOT mark op-crash-1 as CLIENT_ACKNOWLEDGED
                cli2.memory_write("BIG49", 16, {"other": 1}, idempotency_key="op-unrelated-2")
                st_before = svc2.grant_store._conn.execute(
                    "SELECT response_state FROM operation_idempotency WHERE idempotency_key='op-crash-1'"
                ).fetchone()[0]
                self.assertNotEqual(st_before, "CLIENT_ACKNOWLEDGED")

                # Explicit operation-specific acknowledgment transitions to CLIENT_ACKNOWLEDGED
                ack = cli2.ack_response("op-crash-1")
                self.assertEqual(ack["status"], "OK")
                st_after = svc2.grant_store._conn.execute(
                    "SELECT response_state FROM operation_idempotency WHERE idempotency_key='op-crash-1'"
                ).fetchone()[0]
                self.assertEqual(st_after, "CLIENT_ACKNOWLEDGED")

    # AC-A7 + CL-06: Revocation after commit preserves committed effect while denying cached replay disclosure
    def test_ac_a7_cl06_revocation_after_commit_preserves_effect_but_denies_cached_disclosure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[17], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                r1 = cli.memory_write("BIG49", 17, {"secret": "committed-before-revoke"}, idempotency_key="op-rev-1")
                self.assertEqual(r1["status"], "OK")

                # Revoke grant AFTER legitimate commit
                svc.grant_store.revoke_grant(operator_id=OP_ID, operator_token=OP_TOKEN, grant_id=g["grant_id"])

                # Retrying cached key MUST be DENIED (OP-07 / CL-06)
                r2 = cli.memory_write("BIG49", 17, {"secret": "committed-before-revoke"}, idempotency_key="op-rev-1")
                self.assertEqual(r2["status"], "DENIED")
                self.assertEqual(r2["code"], "GRANT_REVOKED")

                # Committed durable effect is STILL preserved intact in CRAM-PU (CL-06)
                tx = svc._ctrl.lookup_committed_tx(r1["txid"])
                self.assertIsNotNone(tx)
                self.assertEqual(tx["revision"], 1)

    # AC-A8: Operation-specific recovery across all 5 mutating RPCs
    def test_ac_a8_all_five_mutating_rpcs_are_idempotent_across_retries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="multi_agent_cooperation",
                    allowed_block_ids=[20], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])

                # 1. memory_write
                w1 = cli.memory_write("BIG49", 20, {"a": 1}, idempotency_key="k-mw")
                w2 = cli.memory_write("BIG49", 20, {"a": 1}, idempotency_key="k-mw")
                self.assertEqual(w1["txid"], w2["txid"])
                self.assertTrue(w2.get("idempotent_replay"))

                # 2. run_investigation
                i1 = cli.run_investigation("case_idem_1", goal="Determine the state of dev_idem.",
                                           observations=[{"subject": "dev_idem", "predicate": "state", "value": "open", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                                           idempotency_key="k-inv")
                i2 = cli.run_investigation("case_idem_1", goal="Determine the state of dev_idem.",
                                           observations=[{"subject": "dev_idem", "predicate": "state", "value": "open", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                                           idempotency_key="k-inv")
                self.assertEqual(i1["allocated_block_id"], i2["allocated_block_id"])
                self.assertTrue(i2.get("idempotent_replay"))

                # 3. send_message
                m1 = cli.send_message("L02", {"hello": "world"}, idempotency_key="k-msg")
                m2 = cli.send_message("L02", {"hello": "world"}, idempotency_key="k-msg")
                self.assertEqual(m1["msg_id"], m2["msg_id"])
                self.assertTrue(m2.get("idempotent_replay"))
                cnt_msg = svc.grant_store._conn.execute("SELECT COUNT(*) FROM agent_messages").fetchone()[0]
                self.assertEqual(cnt_msg, 1)

                # 4. request_expansion
                e1 = cli.request_expansion("tool.dispatch", ttl_s=30.0, justification="test", idempotency_key="k-exp")
                e2 = cli.request_expansion("tool.dispatch", ttl_s=30.0, justification="test", idempotency_key="k-exp")
                self.assertEqual(e1["request_id"], e2["request_id"])
                self.assertTrue(e2.get("idempotent_replay"))
                cnt_exp = svc.grant_store._conn.execute("SELECT COUNT(*) FROM expansion_requests").fetchone()[0]
                self.assertEqual(cnt_exp, 1)

                # 5. release_case
                rl1 = cli.release_case("case_idem_1", idempotency_key="k-rel")
                rl2 = cli.release_case("case_idem_1", idempotency_key="k-rel")
                self.assertEqual(rl1["status"], "OK")
                self.assertEqual(rl2["status"], "OK")
                self.assertTrue(rl2.get("idempotent_replay"))

    # AC-A9 + CL-02: Atomic in-transaction CAS concurrency & unauthorized unconditional write rejection
    def test_ac_a9_cl02_atomic_cas_and_unconditional_write_authorization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[21], require_cas_only=True, ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
                # Unconditional write rejected when grant requires CAS
                d_unc = cli.memory_write("BIG49", 21, {"v": 1}, concurrency_mode="unconditional", idempotency_key="k-unc-1")
                self.assertEqual(d_unc["status"], "DENIED")
                self.assertEqual(d_unc["code"], "UNCONDITIONAL_WRITE_NOT_AUTHORIZED")

                # CAS with expected_base_revision=0 succeeds
                w1 = cli.memory_write("BIG49", 21, {"v": 1}, concurrency_mode="cas", expected_base_revision=0, idempotency_key="k-cas-1")
                self.assertEqual(w1["status"], "OK")
                self.assertEqual(w1["revision"], 1)

                # Stale CAS with expected_base_revision=0 fails closed with STALE_REVISION + current_revision=1
                w_stale = cli.memory_write("BIG49", 21, {"v": 2}, concurrency_mode="cas", expected_base_revision=0, idempotency_key="k-cas-2")
                self.assertEqual(w_stale["status"], "DENIED")
                self.assertEqual(w_stale["code"], "STALE_REVISION")
                self.assertEqual(w_stale["current_revision"], 1)

                # Matching CAS with expected_base_revision=1 succeeds
                w2 = cli.memory_write("BIG49", 21, {"v": 2}, concurrency_mode="cas", expected_base_revision=1, idempotency_key="k-cas-3")
                self.assertEqual(w2["status"], "OK")
                self.assertEqual(w2["revision"], 2)

    # AC-A10: Distinct trusted case-persistence identity (SUIT_CASE_PERSIST) for read-only profiles (OP-09)
    def test_ac_a10_trusted_case_persistence_distinct_from_readonly_agent_memory_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g_ro = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="restricted_execution",
                    allowed_block_ids=[22], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g_ro["session_token"])
                # Investigation succeeds using trusted SUIT_CASE_PERSIST persistence
                inv = cli.run_investigation(
                    "ro_case_1",
                    goal="Determine the state of dev_ro.",
                    observations=[{"subject": "dev_ro", "predicate": "state", "value": "closed", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                    idempotency_key="k-ro-inv-1",
                )
                self.assertEqual(inv["status"], "OK")
                self.assertEqual(inv["decision"]["status"], "SUPPORTED")
                self.assertEqual(inv["persistence_principal"], "SUIT_CASE_PERSIST")

                # Direct agent memory_write remains DENIED; agent never received memory.write
                mw = cli.memory_write("BIG49", 22, {"tamper": True}, idempotency_key="k-ro-mw-1")
                self.assertEqual(mw["status"], "DENIED")
                self.assertEqual(mw["outcome_class"], OUTCOME_DENIED)

                # Agent's in-memory Suit grant (if any) must NOT hold memory.write
                grant_obj = svc._closet.suit._grants.get("L01")
                if grant_obj is not None:
                    self.assertNotIn("memory.write", grant_obj.capabilities)

    # AC-A11 + CL-03: Active single-use scoped internal token guards inside TrustedSuitService
    def test_ac_a11_cl03_scoped_single_use_internal_tokens_enforced_in_crampu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                # 1. Direct unguarded call to _ctrl.write_hot without Suit token MUST fail closed
                svc._ctrl.register_block_owner(25, "L01", svc._admin_token)
                with self.assertRaises(TrustBoundaryError):
                    svc._ctrl.write_hot("L01", 25, {"bypass": True})

                # 2. Single-use internal token succeeds once, and replay of same internal token is rejected (CL-03)
                tok = svc.issue_internal_token(
                    op="write_hot", block_id=25, grant_id="g_test",
                    invocation_id="inv_test", idempotency_key="k_test", tx_phase="pre_write",
                )
                rec = svc._ctrl.write_hot("L01", 25, {"legit": True}, suit_token=tok)
                self.assertEqual(rec["block_id"], 25)
                with self.assertRaises(TrustBoundaryError) as ctx:
                    svc._ctrl.write_hot("L01", 25, {"replay": True}, suit_token=tok)
                self.assertEqual(ctx.exception.code, "INTERNAL_TOKEN_REPLAY")


if __name__ == "__main__":
    unittest.main()
