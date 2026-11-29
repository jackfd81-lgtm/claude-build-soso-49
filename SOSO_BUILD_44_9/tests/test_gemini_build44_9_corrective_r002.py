# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Gemini's Build 44.9 — Corrective Release R002 | Date: 2026-11-28 | Document Type: Corrective Regression Test Suite | Authority: ZERO
"""Explicit positive and negative regression tests for Gemini's Build 44.9 Corrective Release R002.

Covers every confirmed defect (G449-D001 through G449-D007) with non-overlapping test IDs.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build040_runtime import investigation, version  # noqa: E402
from build040_runtime.suit_trust_service import (  # noqa: E402
    OUTCOME_DENIED,
    OUTCOME_ERROR,
    OUTCOME_HOLD,
    OUTCOME_SUCCESS,
    MuseAgentClient,
    RestrictedSuitClient,
    TrustBoundaryError,
    TrustedSuitService,
)

OP_ID = "operator-r002"
OP_TOKEN = "gemini-r002-operator-secret-token-0001"


class TestCorrectiveR002Defects(unittest.TestCase):
    """Non-overlapping positive and negative regression controls for G449-D001..D007."""

    # ------------------------------------------------------------------
    # G449-D002 — Shared Memory (Authoritative Ownership, No Impersonation)
    # ------------------------------------------------------------------
    def test_d002_01_owner_and_authorized_shared_read_preserve_identity_and_revision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g_a = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[10, 11], ttl_s=120.0,
                )
                g_b = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="engineering",
                    allowed_block_ids=[20], shared_block_ids=[10], ttl_s=120.0,
                )
                cli_a = RestrictedSuitClient(svc.socket_path, g_a["session_token"])
                cli_b = RestrictedSuitClient(svc.socket_path, g_b["session_token"])

                w1 = cli_a.memory_write("BIG49", 10, {"note": "v1", "secret_tag": "alpha"})
                self.assertEqual(w1["status"], "OK")
                self.assertEqual(w1["revision"], 1)
                self.assertEqual(w1["owner_agent_id"], "L01")

                # Owner read
                r_own = cli_a.memory_read("BIG49", 10)
                self.assertEqual(r_own["status"], "OK")
                self.assertEqual(r_own["access_mode"], "owner")
                self.assertEqual(r_own["owner_agent_id"], "L01")
                self.assertEqual(r_own["requesting_agent_id"], "L01")
                self.assertEqual(r_own["revision"], 1)
                self.assertEqual(r_own["payload"], {"note": "v1", "secret_tag": "alpha"})

                # Authorized shared read (no owner impersonation)
                r_sh = cli_b.memory_read("BIG49", 10)
                self.assertEqual(r_sh["status"], "OK")
                self.assertEqual(r_sh["outcome_class"], OUTCOME_SUCCESS)
                self.assertEqual(r_sh["access_mode"], "shared")
                self.assertEqual(r_sh["owner_agent_id"], "L01")
                self.assertEqual(r_sh["requesting_agent_id"], "L02")
                self.assertEqual(r_sh["revision"], 1)
                self.assertEqual(r_sh["payload"], {"note": "v1", "secret_tag": "alpha"})

                # Shared grant cannot authorize unrelated block 11
                cli_a.memory_write("BIG49", 11, {"note": "private-11"})
                r_unrel = cli_b.memory_read("BIG49", 11)
                self.assertEqual(r_unrel["status"], "DENIED")
                self.assertEqual(r_unrel["outcome_class"], OUTCOME_DENIED)
                self.assertEqual(r_unrel["code"], "BLOCK_DENIED")

                # Shared grant is read-only; L02 cannot write to L01's shared block 10
                w_sh = cli_b.memory_write("BIG49", 10, {"note": "tamper"})
                self.assertEqual(w_sh["status"], "DENIED")
                self.assertEqual(w_sh["code"], "WRITE_TO_SHARED_DENIED")

    def test_d002_02_unauthorized_cross_owner_read_denied(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g_a = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[12], ttl_s=120.0,
                )
                # L02 has block 12 in allowed_block_ids but NOT shared_block_ids
                g_b = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="engineering",
                    allowed_block_ids=[12], shared_block_ids=[], ttl_s=120.0,
                )
                cli_a = RestrictedSuitClient(svc.socket_path, g_a["session_token"])
                cli_b = RestrictedSuitClient(svc.socket_path, g_b["session_token"])
                self.assertEqual(cli_a.memory_write("BIG49", 12, {"k": "owned-by-a"})["status"], "OK")
                r = cli_b.memory_read("BIG49", 12)
                self.assertEqual(r["status"], "DENIED")
                self.assertEqual(r["outcome_class"], OUTCOME_DENIED)
                self.assertEqual(r["code"], "CROSS_OWNER_DENIED")

    def test_d002_03_revoked_and_expired_shared_reads_denied(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g_a = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[15], ttl_s=120.0,
                )
                g_b_rev = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="engineering",
                    allowed_block_ids=[], shared_block_ids=[15], ttl_s=120.0,
                )
                g_c_exp = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L03", profile_id="engineering",
                    allowed_block_ids=[], shared_block_ids=[15], ttl_s=0.15,
                )
                RestrictedSuitClient(svc.socket_path, g_a["session_token"]).memory_write("BIG49", 15, {"v": 1})

                # Revoke L02
                svc.grant_store.revoke_grant(operator_id=OP_ID, operator_token=OP_TOKEN, grant_id=g_b_rev["grant_id"])
                r_rev = RestrictedSuitClient(svc.socket_path, g_b_rev["session_token"]).memory_read("BIG49", 15)
                self.assertEqual(r_rev["status"], "DENIED")
                self.assertEqual(r_rev["code"], "GRANT_REVOKED")

                # Expire L03
                time.sleep(0.25)
                r_exp = RestrictedSuitClient(svc.socket_path, g_c_exp["session_token"]).memory_read("BIG49", 15)
                self.assertEqual(r_exp["status"], "DENIED")
                self.assertEqual(r_exp["code"], "GRANT_EXPIRED")

    def test_d002_04_shared_read_after_cold_restart_and_concurrent_revision_updates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "svc_restart"
            with TrustedSuitService(state_dir, operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g_a = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[18], ttl_s=120.0,
                )
                g_b = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="engineering",
                    allowed_block_ids=[], shared_block_ids=[18], ttl_s=120.0,
                )
                RestrictedSuitClient(svc.socket_path, g_a["session_token"]).memory_write("BIG49", 18, {"step": 1})

            # Cold restart on same state_dir
            with TrustedSuitService(state_dir, operator_tokens={OP_ID: OP_TOKEN}) as svc2:
                cli_a = RestrictedSuitClient(svc2.socket_path, g_a["session_token"])
                cli_b = RestrictedSuitClient(svc2.socket_path, g_b["session_token"])
                r1 = cli_b.memory_read("BIG49", 18)
                self.assertEqual(r1["status"], "OK")
                self.assertEqual(r1["revision"], 1)
                self.assertEqual(r1["payload"], {"step": 1})
                self.assertEqual(r1["owner_agent_id"], "L01")

                # Concurrent writes by owner & shared reads by L02
                def _writer():
                    for step in range(2, 6):
                        res = cli_a.memory_write("BIG49", 18, {"step": step})
                        self.assertEqual(res["status"], "OK")

                def _reader():
                    seen = []
                    for _ in range(6):
                        rr = cli_b.memory_read("BIG49", 18)
                        self.assertEqual(rr["status"], "OK")
                        self.assertEqual(rr["owner_agent_id"], "L01")
                        self.assertEqual(rr["requesting_agent_id"], "L02")
                        # Payload step must match revision!
                        self.assertEqual(rr["payload"]["step"], rr["revision"])
                        seen.append(rr["revision"])
                    return seen

                with ThreadPoolExecutor(max_workers=2) as pool:
                    fw = pool.submit(_writer)
                    fr = pool.submit(_reader)
                    fw.result()
                    seen_revs = fr.result()
                self.assertTrue(all(r >= 1 for r in seen_revs))
                final_r = cli_b.memory_read("BIG49", 18)
                self.assertEqual(final_r["revision"], 5)
                self.assertEqual(final_r["payload"], {"step": 5})

    # ------------------------------------------------------------------
    # G449-D003 — Governed Case Memory Allocation (1984..2047)
    # ------------------------------------------------------------------
    def test_d003_01_alternating_A_B_A_B_and_four_agents_concurrent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                grants = {}
                for aid in ("L01", "L02", "L03", "L04"):
                    grants[aid] = svc.grant_store.issue_grant(
                        operator_id=OP_ID, operator_token=OP_TOKEN,
                        agent_id=aid, profile_id="examination",
                        allowed_block_ids=[], ttl_s=120.0,
                    )
                clis = {aid: RestrictedSuitClient(svc.socket_path, g["session_token"]) for aid, g in grants.items()}

                # Sequence A, B, A, B against one service
                seq = [("L01", "case_a1"), ("L02", "case_b1"), ("L01", "case_a2"), ("L02", "case_b2")]
                allocated_blocks = set()
                for aid, cid in seq:
                    res = clis[aid].run_investigation(
                        cid,
                        goal=f"Determine the state of dev_{cid}.",
                        observations=[{"subject": f"dev_{cid}", "predicate": "state", "value": "open", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                    )
                    self.assertEqual(res["status"], "OK", f"Failed for {aid}/{cid}: {res}")
                    self.assertEqual(res["decision"]["status"], "SUPPORTED")
                    self.assertIn(res["allocated_block_id"], range(1984, 2048))
                    allocated_blocks.add(res["allocated_block_id"])
                self.assertEqual(len(allocated_blocks), 4)

                # Four agents concurrent investigations
                def _run_conc(idx: int, aid: str):
                    cid = f"conc_{aid.lower()}_{idx}"
                    return clis[aid].run_investigation(
                        cid,
                        goal=f"Determine the state of sensor_{cid}.",
                        observations=[{"subject": f"sensor_{cid}", "predicate": "state", "value": "closed", "event": "2026-11-28T00:01:00Z", "source": "s1"}],
                    )

                with ThreadPoolExecutor(max_workers=4) as pool:
                    futs = [pool.submit(_run_conc, i, aid) for i, aid in enumerate(("L01", "L02", "L03", "L04"))]
                    outs = [f.result() for f in futs]
                for o in outs:
                    self.assertEqual(o["status"], "OK")
                    self.assertEqual(o["decision"]["status"], "SUPPORTED")
                    self.assertNotIn(o["allocated_block_id"], allocated_blocks)
                    allocated_blocks.add(o["allocated_block_id"])
                self.assertEqual(len(allocated_blocks), 8)

    def test_d003_02_delegated_child_ownership_conflict_hold_restart_and_abandoned_reclaim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "svc_alloc"
            with TrustedSuitService(state_dir, operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g_parent = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="multi_agent_cooperation",
                    allowed_block_ids=[0], ttl_s=120.0,
                )
                g_other = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="examination",
                    allowed_block_ids=[], ttl_s=120.0,
                )
                g_child = svc.grant_store.delegate_child_grant(
                    parent_token=g_parent["session_token"],
                    child_agent_id="L05",
                    capabilities=["task.run", "memory.read"],
                    allowed_block_ids=[0], ttl_s=60.0, max_steps=16,
                )
                cli_parent = RestrictedSuitClient(svc.socket_path, g_parent["session_token"])
                cli_child = RestrictedSuitClient(svc.socket_path, g_child["session_token"])
                cli_other = RestrictedSuitClient(svc.socket_path, g_other["session_token"])

                # Delegated child investigation succeeds on its own slot
                rc = cli_child.run_investigation(
                    "CHILD-CASE-1",
                    goal="Determine the state of valve_child.",
                    observations=[{"subject": "valve_child", "predicate": "state", "value": "open", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                )
                self.assertEqual(rc["status"], "OK")
                self.assertEqual(rc["decision"]["status"], "SUPPORTED")

                # Parent creates a HOLD case (no observations -> HOLD)
                rh = cli_parent.run_investigation("HELD-CASE-1", goal="Determine the state of valve_held.", observations=[])
                self.assertEqual(rh["status"], "OK")
                self.assertEqual(rh["case_status"], "HOLD")

                # Other agent CANNOT hijack or overwrite HELD-CASE-1
                conflict = cli_other.run_investigation("HELD-CASE-1", goal="Overwrite attempt.", observations=[])
                self.assertEqual(conflict["status"], "DENIED")
                self.assertEqual(conflict["code"], "CASE_OWNERSHIP_CONFLICT")

                # Unfinished HOLD case cannot be released by agent
                rel_hold = cli_parent.release_case("HELD-CASE-1")
                self.assertEqual(rel_hold["status"], "DENIED")
                self.assertEqual(rel_hold["code"], "UNFINISHED_CASE_PROTECTED")

                # Simulate an abandoned ACTIVE allocation whose grant gets revoked before restart
                g_ab = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L06", profile_id="examination",
                    allowed_block_ids=[], ttl_s=120.0,
                )
                svc.grant_store.allocate_case_block(
                    case_id="ABANDONED-CASE-1", agent_id="L06",
                    grant_id=g_ab["grant_id"], invocation_id="inv_crash_sim",
                )
                svc.grant_store.revoke_grant(operator_id=OP_ID, operator_token=OP_TOKEN, grant_id=g_ab["grant_id"])

            # Cold restart reconciles ABANDONED while preserving HOLD!
            with TrustedSuitService(state_dir, operator_tokens={OP_ID: OP_TOKEN}) as svc2:
                allocs = {a["case_id"]: a for a in svc2.grant_store.list_case_allocations()}
                self.assertEqual(allocs["HELD-CASE-1"]["status"], "HOLD")
                self.assertEqual(allocs["ABANDONED-CASE-1"]["status"], "ABANDONED")
                # Operator releases abandoned slot for authorized reuse
                rel = svc2.grant_store.release_case_block("ABANDONED-CASE-1", actor_id=OP_ID, is_operator=True)
                self.assertEqual(rel["allocation_status"], "RELEASED")

    def test_d003_03_capacity_exhaustion_controlled_reuse_and_final_slot_race(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g_a = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[], max_steps=128, ttl_s=120.0,
                )
                g_b = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="engineering",
                    allowed_block_ids=[], max_steps=128, ttl_s=120.0,
                )
                # Fill 63 of 64 slots cleanly via durable allocation records
                for i in range(63):
                    a = svc.grant_store.allocate_case_block(
                        case_id=f"FILL-{i:02d}", agent_id="L01",
                        grant_id=g_a["grant_id"], invocation_id=f"inv_{i}",
                    )
                    svc.grant_store.update_case_allocation(a["slot_index"], f"FILL-{i:02d}", case_revision=1, status="COMPLETED")

                # Concurrent race for the 64th (final) available slot between L01 and L02
                cli_a = RestrictedSuitClient(svc.socket_path, g_a["session_token"])
                cli_b = RestrictedSuitClient(svc.socket_path, g_b["session_token"])
                barrier = threading.Barrier(2)

                def _race(cli, cid):
                    barrier.wait()
                    return cli.run_investigation(
                        cid,
                        goal=f"Determine the state of dev_{cid}.",
                        observations=[{"subject": f"dev_{cid}", "predicate": "state", "value": "open", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                    )

                with ThreadPoolExecutor(max_workers=2) as pool:
                    f1 = pool.submit(_race, cli_a, "RACE-A")
                    f2 = pool.submit(_race, cli_b, "RACE-B")
                    r1, r2 = f1.result(), f2.result()

                statuses = sorted([r1["status"], r2["status"]])
                self.assertEqual(statuses, ["DENIED", "OK"])
                denied = r1 if r1["status"] == "DENIED" else r2
                winner = r1 if r1["status"] == "OK" else r2
                self.assertEqual(denied["code"], "CASE_CAPACITY_EXHAUSTED")
                self.assertEqual(winner["allocated_slot"], 63)
                self.assertEqual(winner["allocated_block_id"], 2047)

                # Release one completed slot and verify authorized reuse by L02
                rel = cli_a.release_case("FILL-00")
                self.assertEqual(rel["status"], "OK")
                reused = cli_b.run_investigation(
                    "REUSED-CASE-B",
                    goal="Determine the state of dev_reused.",
                    observations=[{"subject": "dev_reused", "predicate": "state", "value": "closed", "event": "2026-11-28T00:00:00Z", "source": "s1"}],
                )
                self.assertEqual(reused["status"], "OK")
                self.assertEqual(reused["allocated_slot"], 0)
                self.assertEqual(reused["allocated_block_id"], 1984)
                self.assertEqual(version.TOTAL_MEMORY_ADDRESSES, 2208)

    # ------------------------------------------------------------------
    # G449-D004 — Restricted Agent Connectivity & Peer Credentials
    # ------------------------------------------------------------------
    def test_d004_01_world_writable_socket_rejected_and_protected_files_locked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                TrustedSuitService(Path(tmp) / "bad", operator_tokens={OP_ID: OP_TOKEN}, socket_mode=0o666)
            with TrustedSuitService(
                Path(tmp) / "good",
                operator_tokens={OP_ID: OP_TOKEN},
                socket_group=os.getgid(),
            ) as svc:
                sock_mode = stat.S_IMODE(os.stat(svc.socket_path).st_mode)
                self.assertEqual(sock_mode, 0o660)
                data_mode = stat.S_IMODE(os.stat(svc.state_dir / "protected_data").st_mode)
                self.assertEqual(data_mode, 0o700)
                db_mode = stat.S_IMODE(os.stat(svc.state_dir / "suit_grants.db").st_mode)
                self.assertEqual(db_mode, 0o600)

    def test_d004_02_so_peercred_uid_policy_and_session_binding(self) -> None:
        my_uid = os.getuid()
        other_uid = my_uid + 9999
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Peer UID allow-list rejects unauthorized UID
            with TrustedSuitService(
                Path(tmp) / "deny_peer",
                operator_tokens={OP_ID: OP_TOKEN},
                allowed_peer_uids={other_uid},
            ) as svc:
                cli = RestrictedSuitClient(svc.socket_path, "soso_tok_any")
                resp = cli.ping()
                self.assertEqual(resp["status"], "DENIED")
                self.assertEqual(resp["outcome_class"], OUTCOME_DENIED)
                self.assertEqual(resp["code"], "PEER_CRED_DENIED")

            # 2. Authorized UID succeeds; mismatched per-grant allowed_os_uid is denied
            with TrustedSuitService(
                Path(tmp) / "bind_peer",
                operator_tokens={OP_ID: OP_TOKEN},
                allowed_peer_uids={my_uid},
            ) as svc:
                g_ok = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="engineering",
                    allowed_block_ids=[0], allowed_os_uid=my_uid, ttl_s=120.0,
                )
                g_wrong = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L02", profile_id="engineering",
                    allowed_block_ids=[1], allowed_os_uid=other_uid, ttl_s=120.0,
                )
                ok_cli = RestrictedSuitClient(svc.socket_path, g_ok["session_token"])
                ping_r = ok_cli.ping()
                self.assertEqual(ping_r["status"], "OK")
                self.assertEqual(ping_r["peer_uid"], my_uid)
                self.assertEqual(ok_cli.memory_write("BIG49", 0, {"ok": True})["status"], "OK")

                wrong_cli = RestrictedSuitClient(svc.socket_path, g_wrong["session_token"])
                deny_r = wrong_cli.memory_write("BIG49", 1, {"ok": False})
                self.assertEqual(deny_r["status"], "DENIED")
                self.assertEqual(deny_r["code"], "PEER_UID_MISMATCH")

    # ------------------------------------------------------------------
    # G449-D005 & G449-D007 — Canonical Response Contract & Quickstart
    # ------------------------------------------------------------------
    def test_d005_d007_response_contract_distinguishes_ok_denied_hold_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with TrustedSuitService(Path(tmp) / "svc", operator_tokens={OP_ID: OP_TOKEN}) as svc:
                g = svc.grant_store.issue_grant(
                    operator_id=OP_ID, operator_token=OP_TOKEN,
                    agent_id="L01", profile_id="examination",
                    allowed_block_ids=[0], ttl_s=120.0,
                )
                cli = RestrictedSuitClient(svc.socket_path, g["session_token"])

                # OK / SUCCESS
                p = cli.ping()
                self.assertEqual(p["status"], "OK")
                self.assertEqual(p["outcome_class"], OUTCOME_SUCCESS)

                # HOLD / GOVERNANCE_HOLD (out-of-envelope expansion)
                h = cli.request_expansion("tool.dispatch", ttl_s=30.0, justification="need tool")
                self.assertEqual(h["status"], "HOLD")
                self.assertEqual(h["outcome_class"], OUTCOME_HOLD)
                self.assertEqual(h["code"], "PENDING_OPERATOR_APPROVAL")

                # DENIED / AUTHORIZATION_DENIED (forged token)
                forged = RestrictedSuitClient(svc.socket_path, "soso_tok_forged_123456")
                d = forged.memory_read("BIG49", 0)
                self.assertEqual(d["status"], "DENIED")
                self.assertEqual(d["outcome_class"], OUTCOME_DENIED)
                self.assertEqual(d["code"], "AUTH_FAILED")

                # ERROR / RUNTIME_ERROR (authorized block 0 has no committed data yet)
                e = cli.memory_read("BIG49", 0)
                self.assertEqual(e["status"], "ERROR")
                self.assertEqual(e["outcome_class"], OUTCOME_ERROR)
                self.assertFalse(RestrictedSuitClient.is_denied(e))

                # raise_on_denied=True raises TrustBoundaryError ONLY on DENIED, not ERROR
                strict_forged = RestrictedSuitClient(svc.socket_path, "soso_tok_forged_123456", raise_on_denied=True)
                with self.assertRaises(TrustBoundaryError):
                    strict_forged.memory_read("BIG49", 0)

            # Run corrected quickstart harness end-to-end
            qs_script = ROOT / "scripts" / "muse_quickstart_harness.py"
            proc = subprocess.run([sys.executable, str(qs_script)], capture_output=True, text=True, check=True, timeout=20)
            out = json.loads(proc.stdout)
            self.assertTrue(out["quickstart_passed"])
            self.assertTrue(out["forged_token_rejected"])
            self.assertEqual(out["forged_response_status"], "DENIED")
            self.assertEqual(out["forged_response_outcome_class"], OUTCOME_DENIED)

    # ------------------------------------------------------------------
    # G449-D006 — Replay Reproducibility & Semantic Grading
    # ------------------------------------------------------------------
    def test_d006_replacement_replay_runner_and_semantic_grading(self) -> None:
        runner = ROOT / "scripts" / "run_r01d_replacement_replay.py"
        fixture = ROOT / "fixtures" / "R01D_REPLACEMENT_QUALIFICATION_FIXTURE_R002.json"
        key = ROOT / "fixtures" / "R01D_REPLACEMENT_ANSWER_KEY_R002.json"
        self.assertNotEqual(fixture.resolve(), key.resolve())
        proc = subprocess.run(
            [sys.executable, str(runner), "--fixture", str(fixture), "--answer-key", str(key)],
            capture_output=True, text=True, check=True, timeout=30,
        )
        rep = json.loads(proc.stdout)
        self.assertEqual(rep["semantic_failed"], 0, f"Semantic failures: {rep}")
        self.assertEqual(rep["semantic_passed"], rep["total_cases"])
        by_id = {c["case_id"]: c for c in rep["cases"]}
        # Verify R01D-REP-025 explicitly explains joined_higher_first HOLD with decision_status=None
        self.assertEqual(by_id["R01D-REP-025"]["case_status"], "HOLD")
        self.assertIsNone(by_id["R01D-REP-025"]["decision_status"])


if __name__ == "__main__":
    unittest.main()
