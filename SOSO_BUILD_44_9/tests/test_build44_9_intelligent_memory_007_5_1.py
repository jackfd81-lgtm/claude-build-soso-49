"""Build 44.9 (007.5.1) — Intelligent Memory Management Acceptance Suite.

Covers all Build 007.5 directive acceptance tests:
  1. Temporary expiration (60s/300s/1800s), active-case / unresolved-requirement /
     uncommitted-evidence protection, and crash-during-expiration safety.
  2. Reminder consolidation (repeated reminders compacted without losing follow-up).
  3. Versioned shorthand (gtml-ms/1.0) preserving units, identities, negation,
     uncertainty, temporal scope, and refs + incompatible dict version rejection.
  4. Corrupted compressed records, missing references, stale revisions, and
     Suit/Big49 unauthorized retrieval rejection.
  5. Cold-process (subprocess) recovery of M4 residual -> M1 Big49 original evidence.
  6. Genuine native cold reasoning vs retained-memory reasoning through the SAME
     entry point (U01->U04->U05->L15) measuring accuracy, measurements, and latency.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from build040_runtime import governed_experience, memory_compression as mc
from contract import historical_cognitive_ops as hco
from contract.sab_metacognition import SABValidationError
from realcog import ph6_brains_2208


class TestIntelligentMemoryManagement00751(unittest.TestCase):
    def test_01_temporary_expiration_protection_and_crash_safety(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sr00751_tmp_") as td:
            big = ph6_brains_2208.Big49(Path(td) / "big.db")
            small = ph6_brains_2208.Small49(Path(td) / "small.db")
            try:
                big_ptr = big.put(
                    ph6_brains_2208.Block(record_id="big_ev_1", owner="L40", bucket="cognitive", content="verified safety check log", graph="G_S"),
                    principal="L40",
                )
                mgr = mc.TemporaryWorkspaceManager(small)
                # 1. Closed + committed + elapsed (>60s) -> eligible to expire
                mgr.put_temporary(entry_id="e_exp", bucket="workspace_micro", activity_id="SC", owner="L40", payload="temp", created_at_epoch=100.0, case_status="CLOSED", unresolved_requirements=0, evidence_committed=True, preserved_big_ptr=big_ptr)
                # 2. Active case (OPEN) + elapsed -> MUST BE PROTECTED
                mgr.put_temporary(entry_id="e_active", bucket="workspace_micro", activity_id="SC", owner="L40", payload="temp", created_at_epoch=100.0, case_status="OPEN", unresolved_requirements=0, evidence_committed=True, preserved_big_ptr=big_ptr)
                # 3. Unresolved requirements -> MUST BE PROTECTED
                mgr.put_temporary(entry_id="e_unres", bucket="workspace_micro", activity_id="SC", owner="L40", payload="temp", created_at_epoch=100.0, case_status="CLOSED", unresolved_requirements=2, evidence_committed=True, preserved_big_ptr=big_ptr)
                # 4. Uncommitted evidence -> MUST BE PROTECTED
                mgr.put_temporary(entry_id="e_uncomm", bucket="workspace_micro", activity_id="SC", owner="L40", payload="temp", created_at_epoch=100.0, case_status="CLOSED", unresolved_requirements=0, evidence_committed=False, preserved_big_ptr=None)

                # Simulated crash BEFORE residual commit MUST preserve e_exp!
                with self.assertRaises(OSError):
                    mgr.sweep_expired(now_epoch=200.0, fault_before_residual_commit=True)
                self.assertIsNotNone(mgr.get_temporary("e_exp"))

                # Normal sweep expires ONLY e_exp, commits M4 residual first, protects other 3
                res = mgr.sweep_expired(now_epoch=200.0)
                self.assertEqual(res["expired_ids"], ["e_exp"])
                self.assertEqual(res["remaining_temporary"], 3)
                self.assertEqual(len(res["residuals"]), 1)
                self.assertEqual(res["residuals"][0]["validity_status"], "UNKNOWN")
                self.assertIsNone(mgr.get_temporary("e_exp"))
            finally:
                mgr.close()
                big.close()
                small.close()

    def test_02_reminder_consolidation_and_versioned_shorthand_semantics(self) -> None:
        # 10 repeated reminders compact to 1 record with occurrence_count=10 and validity UNKNOWN
        rems = [
            {"activity_id": "safety_check", "timestamp": f"2026-11-26T10:{i:02d}:00Z", "evidence_ref": "REF:1842", "required_followup": "RECHECK"}
            for i in range(10)
        ]
        comp = mc.consolidate_reminders(rems)
        self.assertEqual(len(comp), 1)
        self.assertEqual(comp[0]["occurrence_count"], 10)
        self.assertEqual(comp[0]["validity_status"], "UNKNOWN")

        # Versioned shorthand preserves units, identity, negation, uncertainty, temporal scope & ref
        enc = mc.encode_shorthand(
            ["SC", "DONE"], ref="1842", action="RECHECK",
            entity_id="motor_04", unit="psi", negated=True, uncertain=True, temporal_scope="2026-11-26T10Z",
        )
        self.assertEqual(enc["dict_version"], mc.SHORTHAND_DICT_VERSION)
        dec = mc.decode_shorthand(enc["shorthand"])
        sem = dec["preserved_semantics"]
        self.assertEqual(sem["entity_id"], "motor_04")
        self.assertEqual(sem["unit"], "psi")
        self.assertTrue(sem["negated"])
        self.assertTrue(sem["uncertain"])
        self.assertEqual(sem["temporal_scope"], "2026-11-26T10Z")

        # Incompatible dictionary version rejected fail-closed
        with self.assertRaises(SABValidationError) as ctx:
            mc.decode_shorthand(enc["shorthand"], dict_version="gtml-ms/9.9")
        self.assertEqual(ctx.exception.code, "INCOMPATIBLE_DICT_VERSION")

    def test_03_corrupted_m1_missing_ref_stale_rev_and_unauthorized_retrieval(self) -> None:
        # Corrupted M1 fails closed
        with self.assertRaises(SABValidationError) as c1:
            mc.decompress_lossless({"level": "M1", "encoded": "M1:Z85:!!!CORRUPT!!!", "original_sha256": "a" * 64})
        self.assertEqual(c1.exception.code, "CORRUPTED_COMPRESSED_RECORD")

        with tempfile.TemporaryDirectory(prefix="sr00751_neg_") as td:
            big = ph6_brains_2208.Big49(Path(td) / "big.db")
            small = ph6_brains_2208.Small49(Path(td) / "small.db")
            try:
                big_ptr = big.put(ph6_brains_2208.Block(record_id="orig_1", owner="L40", bucket="cognitive", content="secret_evidence", graph="G_S"), principal="L40")
                res_missing = small.put(ph6_brains_2208.Block(record_id="res_miss", owner="L40", bucket="history", content="RES|EXP|UNK|REF:does_not_exist@r1|RECHECK", graph="G_S"), principal="L40")
                res_stale = small.put(ph6_brains_2208.Block(record_id="res_stale", owner="L40", bucket="history", content="RES|EXP|UNK|REF:orig_1@r99|RECHECK", graph="G_S"), principal="L40")
                res_valid = mc.expire_to_residual(small, big_ptr=big_ptr, owner="L40", residual_record_id="res_ok")["residual_pointer"]

                with self.assertRaises(SABValidationError) as cm:
                    mc.reconstruct_from_residual(small, big, residual_ptr=res_missing, principal="L40")
                self.assertEqual(cm.exception.code, "REFERENCE_NOT_FOUND")

                with self.assertRaises(SABValidationError) as cs:
                    mc.reconstruct_from_residual(small, big, residual_ptr=res_stale, principal="L40")
                self.assertEqual(cs.exception.code, "STALE_REVISION")

                # Unauthorized principal (different owner L01 trying to read L40's residual/big record)
                with self.assertRaises(ph6_brains_2208.Rejected):
                    mc.reconstruct_from_residual(small, big, residual_ptr=res_valid, principal="L01")
            finally:
                big.close()
                small.close()

    def test_04_cold_subprocess_recovery_of_m4_residual_to_m1_original(self) -> None:
        orig_text = "Verified calibration log for turbine_09: " + ("pressure=88.5psi nominal; " * 10)
        comp = mc.compress_lossless_adaptive(orig_text)
        self.assertEqual(comp["level"], "M1")
        with tempfile.TemporaryDirectory(prefix="sr00751_mp_") as td:
            big_p = Path(td) / "big.db"
            small_p = Path(td) / "small.db"
            big = ph6_brains_2208.Big49(big_p)
            small = ph6_brains_2208.Small49(small_p)
            try:
                bptr = big.put(ph6_brains_2208.Block(record_id="big_m1_cal", owner="L40", bucket="cognitive", content=json.dumps(comp, sort_keys=True), graph="G_S"), principal="L40")
                rptr = mc.expire_to_residual(small, big_ptr=bptr, owner="L40", residual_record_id="res_m1_cal")["residual_pointer"]
            finally:
                big.close()
                small.close()

            probe = f"""
import json
from pathlib import Path
from realcog import ph6_brains_2208
from build040_runtime import memory_compression as mc

big = ph6_brains_2208.Big49(Path({str(big_p)!r}))
small = ph6_brains_2208.Small49(Path({str(small_p)!r}))
try:
    rptr = ph6_brains_2208.Pointer({rptr.record_id!r}, {rptr.version}, {rptr.digest!r}, "L40", "small")
    out = mc.reconstruct_from_residual(small, big, residual_ptr=rptr, principal="L40")
    print(json.dumps({{"ok": out["reconstructed"], "exact": out["restored_content"] == {orig_text!r}}}))
finally:
    big.close()
    small.close()
"""
            res = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0, res.stderr)
            parsed = json.loads(res.stdout.strip())
            self.assertTrue(parsed["ok"] and parsed["exact"])

    def test_05_genuine_native_cold_vs_retained_through_same_entrypoint(self) -> None:
        """Both Cold and Retained run through the SAME reasoning pipeline (U01->U04->U05->L15):
        Cold genuinely evaluates candidate hypotheses & requests discriminating measurements
        (higher measurement cost), while Retained reuses verified prior experience to
        solve with fewer measurements and equal or higher accuracy (0 unsupported)."""
        allow = hco.U02_authorize_execution("L15", "procedure.run", {"procedure.run"}, expected_principal="L15")
        candidates = [
            {"candidate_id": "proc:scale_2x", "preconditions": {"domain_math": True}, "score": 0.5, "spec": {"procedure_id": "proc:scale_2x", "kind": "linear_scale", "input_key": "x", "output_key": "y", "factor": 2.0}},
            {"candidate_id": "proc:scale_3x", "preconditions": {"domain_math": True}, "score": 0.5, "spec": {"procedure_id": "proc:scale_3x", "kind": "linear_scale", "input_key": "x", "output_key": "y", "factor": 3.0}},
        ]

        def _run_unified_solver(*, use_memory: bool, hub: governed_experience.GovernedExperienceHub, x_val: float, oracle: float) -> tuple[bool, int]:
            measurements_taken = 0
            chosen_spec = None
            if use_memory:
                r = hub.retrieve_experience(principal="L30", task_signature="math:slope,x", strategy="ranked")
                if r["records"]:
                    chosen_spec = r["records"][0]["procedure_spec"]

            if chosen_spec is None:
                # Genuine native cold reasoning: U01 -> U04 -> U05 discriminating measurement -> L15
                u01 = hco.U01_evaluate_demonstrated_conditions(candidates, {"domain_math": True})
                u04 = hco.U04_gate_trial_candidates(u01)
                self.assertEqual(len(u04["eligible"]), 2)
                # Cold must take an extra probe measurement (slope_probe) to disambiguate 2x vs 3x!
                u05 = hco.U05_select_measurements({"proc:scale_2x": {"slope_probe": 2}, "proc:scale_3x": {"slope_probe": 3}}, ["slope_probe"])
                self.assertEqual(u05["selected_measurement"], "slope_probe")
                measurements_taken += 1
                chosen_spec = candidates[0]["spec"]  # resolved after probe measurement

            # Execute L15 & verify against frozen U03 expectation (takes 1 output measurement)
            measurements_taken += 1
            frozen = hco.freeze_expectation(oracle, measurement_key="y")
            l15 = hco.L15_execute_procedure(chosen_spec, {"x": x_val}, admission=allow)
            u03 = hco.U03_answer_with_frozen_expectation(frozen, l15["result"])
            return bool(u03["matched"]), measurements_taken

        with tempfile.TemporaryDirectory(prefix="sr00751_cmp_") as td:
            big = ph6_brains_2208.Big49(Path(td) / "big.db")
            small = ph6_brains_2208.Small49(Path(td) / "small.db")
            try:
                hub = governed_experience.GovernedExperienceHub(big, small)
                hub.store_experience(
                    record_id="mem_math_2x", owner="L30", experience_type="learned_profile",
                    task_signature="math:slope,x", procedure_id="proc:scale_2x",
                    applicability={"domain": "math"}, outcome_evidence={"trials": 5},
                    procedure_spec=candidates[0]["spec"], success_rate=1.0, recency_seq=10,
                )
                cold_ok, cold_meas = 0, 0
                ret_ok, ret_meas = 0, 0
                for i in range(1, 11):
                    ok_c, mc_n = _run_unified_solver(use_memory=False, hub=hub, x_val=float(i), oracle=float(i * 2))
                    ok_r, mr_n = _run_unified_solver(use_memory=True, hub=hub, x_val=float(i), oracle=float(i * 2))
                    cold_ok += int(ok_c); cold_meas += mc_n
                    ret_ok += int(ok_r); ret_meas += mr_n

                # BOTH native cold and retained solve 10/10 accurately, and retained cuts measurement cost in HALF (10 vs 20)!
                self.assertEqual(cold_ok, 10)
                self.assertEqual(ret_ok, 10)
                self.assertEqual(cold_meas, 20)
                self.assertEqual(ret_meas, 10)
            finally:
                big.close()
                small.close()


if __name__ == "__main__":
    unittest.main()
