# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED | Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49 | Build: PH6-B449-RC-R002 | Date: 2026-11-28 | Document Type: Separate-Process SIGKILL Crash/Restart Test | Authority: ZERO
"""Separate OS process SIGKILL crash/restart test between transport release,
persisted CRAM-PU SMALL49 checkpoint, and semantic commitment."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from build040_runtime import dual_coin_fabric, historical_coin_iou_compat as hci, investigation, standalone

ADMIN = dual_coin_fabric.ADMIN_TOKEN

CHILD_SCRIPT = r"""
import sys, time
from pathlib import Path
from build040_runtime import dual_coin_fabric, investigation, standalone

root = Path(sys.argv[1])
ADMIN = dual_coin_fabric.ADMIN_TOKEN
ctx = standalone.local_runtime(root, ADMIN)
ctrl, closet, _ = ctx.__enter__()
blk = investigation.case_block_id(0)
ctrl.register_block_owner(blk, "L01", ADMIN)
closet.suit.authorize_agent(
    "L01", {"task.run", "memory.read", "memory.write"},
    allowed_block_ids={blk}, max_steps=128, max_payload_bytes=65536,
)
cat = {
    "feat_kill": {"available": True, "source": "acct_kill", "cost": 1, "subject": "unit_kill", "predicate": "state"},
}
eng = dual_coin_fabric.DualCoinInvestigation(closet, "L01")
eng.configure_coin_fabric(
    coin_enabled=True, ledger_path=root / "coin_ledger.sqlite3", capability_catalog=cat,
)
eng.start_case(
    "SIGKILL-01", mode="joined_higher_first",
    goal="Determine which candidate describes unit_kill.",
    hypotheses={"cand_a": {"feat_kill": "open"}, "cand_b": {"feat_kill": "closed"}},
    observed={}, acceptable_sources=["acct_kill"],
)
c0 = eng.execute_mode(
    "SIGKILL-01", observations=[],
    hypotheses={"cand_a": {"feat_kill": "open"}, "cand_b": {"feat_kill": "closed"}},
    observed={},
)

def _pause_for_sigkill(case_obj):
    print("CHECKPOINT_PERSISTED_READY_FOR_SIGKILL", flush=True)
    time.sleep(60)

eng.receive_observation(
    "SIGKILL-01",
    {
        "observation_id": "obs-kill-01",
        "feature": "feat_kill",
        "subject": "unit_kill",
        "predicate": "state",
        "source_id": "acct_kill",
        "conclusive": True,
        "value": "open",
        "case_revision": c0["revision"],
        "event": "2026-11-28T15:00:00Z",
    },
    after_checkpoint_hook=_pause_for_sigkill,
)
"""


def run_sigkill_crash_restart_probe(storage_root: Path) -> dict:
    """Spawn a separate OS process, SIGKILL it right after CRAM-PU checkpoint persistence
    and BEFORE semantic commitment, then reopen from a brand-new Closet and verify recovery."""
    proc = subprocess.Popen(
        [sys.executable, "-c", CHILD_SCRIPT, str(storage_root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.stdout is not None
    ready_line = proc.stdout.readline().strip()
    if ready_line != "CHECKPOINT_PERSISTED_READY_FOR_SIGKILL":
        err = proc.stderr.read() if proc.stderr else ""
        proc.kill()
        proc.wait()
        raise AssertionError(f"Child did not reach checkpoint barrier: stdout={ready_line!r} stderr={err!r}")

    # Hard uncatchable OS SIGKILL (kill -9) between transport release/checkpoint and semantic commit!
    os.kill(proc.pid, signal.SIGKILL)
    rc = proc.wait(timeout=10)
    if proc.stdout: proc.stdout.close()
    if proc.stderr: proc.stderr.close()
    assert rc == -signal.SIGKILL, f"Expected SIGKILL (-9), got {rc}"

    # Reopen from a brand-new Closet on the same storage root (cold restart)
    ctx2 = standalone.local_runtime(storage_root, ADMIN)
    ctrl2, closet2, _ = ctx2.__enter__()
    try:
        blk = investigation.case_block_id(0)
        ctrl2.register_block_owner(blk, "L01", ADMIN)
        closet2.suit.authorize_agent(
            "L01", {"task.run", "memory.read", "memory.write"},
            allowed_block_ids={blk}, max_steps=128, max_payload_bytes=65536,
        )
        eng2 = dual_coin_fabric.DualCoinInvestigation(closet2, "L01")
        eng2.configure_coin_fabric(coin_enabled=True, ledger_path=storage_root / "coin_ledger.sqlite3")
        reloaded = eng2.load_case("SIGKILL-01", 0)
        hs_pre = reloaded["historical_semantics"]

        pre_snapshot = {
            "case_id": reloaded["case_id"],
            "revision": reloaded["revision"],
            "iou_satisfaction": hs_pre["ious"][0]["semantic_satisfaction"],
            "lines_count": len(hs_pre["lines"]),
            "pending_semantic_commits_count": len(hs_pre["pending_semantic_commits"]),
            "pending_checkpoint_status": hs_pre["pending_semantic_commits"][0]["status"] if hs_pre["pending_semantic_commits"] else None,
        }

        rec = eng2.reconcile_pending_semantic_commits("SIGKILL-01")
        c_post = rec["case"]
        line_id = c_post["historical_semantics"]["lines"][0]["line_id"]
        recov = hci.recover_line(c_post, line_id, closet=closet2, agent_id="L01", case_block_index=0)

        post_snapshot = {
            "committed_checkpoints": rec["committed_checkpoints"],
            "iou_satisfaction": c_post["historical_semantics"]["ious"][0]["semantic_satisfaction"],
            "bound_request_id": c_post["historical_semantics"]["ious"][0]["bound_request_id"],
            "resolved_evidence_digest": c_post["historical_semantics"]["ious"][0]["resolved_evidence_digest"],
            "bound_l31_status": c_post["historical_semantics"]["ious"][0]["bound_l31_status"],
            "line_id": line_id,
            "verified_in_persisted_crampu_storage": recov["verified_in_persisted_crampu_storage"],
            "verified_in_native_l03_or_l31": recov["verified_in_native_l03_or_l31"],
        }
        return {
            "child_pid": proc.pid,
            "child_exit_code": rc,
            "signal": "SIGKILL",
            "module_file": dual_coin_fabric.__file__,
            "pre_reconcile": pre_snapshot,
            "post_reconcile": post_snapshot,
            "acknowledged_write_loss": 0 if pre_snapshot["pending_semantic_commits_count"] == 1 else 1,
            "fabricated_line_before_commit": pre_snapshot["lines_count"],
        }
    finally:
        ctx2.__exit__(None, None, None)


class TestSigkillProcessCrashRestart(unittest.TestCase):
    def test_sigkill_between_transport_release_and_semantic_commit_recovers_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ev = run_sigkill_crash_restart_probe(Path(td))
            self.assertEqual(ev["child_exit_code"], -signal.SIGKILL)
            self.assertEqual(ev["pre_reconcile"]["iou_satisfaction"], "UNSATISFIED")
            self.assertEqual(ev["pre_reconcile"]["lines_count"], 0)
            self.assertEqual(ev["pre_reconcile"]["pending_semantic_commits_count"], 1)
            self.assertEqual(ev["pre_reconcile"]["pending_checkpoint_status"], "PENDING_COMMIT")
            self.assertEqual(ev["acknowledged_write_loss"], 0)
            self.assertEqual(ev["fabricated_line_before_commit"], 0)
            self.assertEqual(ev["post_reconcile"]["iou_satisfaction"], "SATISFIED_BY_VERIFIED_EVIDENCE")
            self.assertTrue(ev["post_reconcile"]["verified_in_persisted_crampu_storage"])
            self.assertTrue(ev["post_reconcile"]["verified_in_native_l03_or_l31"])


if __name__ == "__main__":
    unittest.main()
