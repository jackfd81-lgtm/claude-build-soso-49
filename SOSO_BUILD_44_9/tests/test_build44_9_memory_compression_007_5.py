"""Build 44.9 (007.5) — Governed Memory Compression, Shorthand, Consolidation & Residual Lifecycle Tests."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from build040_runtime import memory_compression as mc, version
from contract.sab_metacognition import SABValidationError
from realcog import ph6_brains_2208


class TestMemoryCompressionAndShorthand0075(unittest.TestCase):
    def test_01_adaptive_lossless_m0_m1_exact_restore_and_tamper_rejection(self) -> None:
        # Small record: compression would add overhead -> MUST stay M0
        tiny = "ok:42"
        r_tiny = mc.compress_lossless_adaptive(tiny)
        self.assertEqual(r_tiny["level"], mc.LEVEL_M0_FULL)
        self.assertFalse(r_tiny["compressed"])
        self.assertEqual(mc.decompress_lossless(r_tiny), tiny)

        # Structured repetitive cognitive record -> compresses to M1 with real space savings
        verbose = json.dumps({
            "case": "thermal_inspection",
            "entity": "motor_unit_04",
            "readings": [{"sensor": "temp_c", "value": 118.4, "unit": "celsius", "status": "verified"} for _ in range(8)],
            "notes": "Safety inspection performed on motor_unit_04 with repeated sensor confirmation.",
        }, sort_keys=True)
        r_comp = mc.compress_lossless_adaptive(verbose)
        self.assertEqual(r_comp["level"], mc.LEVEL_M1_LOSSLESS)
        self.assertTrue(r_comp["compressed"])
        self.assertLess(r_comp["encoded_chars"], r_comp["original_chars"])
        self.assertGreater(r_comp["ratio"], 1.5)
        self.assertEqual(mc.decompress_lossless(r_comp), verbose)

        # Forged digest fails closed
        forged = copy.deepcopy(r_comp)
        forged["original_sha256"] = "0" * 64
        with self.assertRaises(SABValidationError) as ctx:
            mc.decompress_lossless(forged)
        self.assertEqual(ctx.exception.code, "FORGED_DIGEST")

    def test_02_deterministic_shorthand_m3_roundtrip_and_micro_cap(self) -> None:
        enc = mc.encode_shorthand(["SC", "DONE", "EXP"], ref="1842", action="RECHECK")
        self.assertEqual(enc["shorthand"], "SC|DONE|EXP|REF:1842|RECHECK")
        self.assertLessEqual(enc["chars"], 64)  # fits inside workspace_micro 64-char cap!
        self.assertFalse(enc["is_original_evidence"])

        dec = mc.decode_shorthand(enc["shorthand"])
        self.assertEqual(dec["refs"], ["1842"])
        self.assertEqual(dec["decoded"][0]["meaning"], "safety_check")
        self.assertEqual(dec["decoded"][-1]["meaning"], "retrieve_original_evidence_or_repeat")

        # Unknown shorthand code fails closed
        with self.assertRaises(SABValidationError) as ctx:
            mc.decode_shorthand("SC|INVENTED_CODE")
        self.assertEqual(ctx.exception.code, "UNKNOWN_SHORTHAND_CODE")

    def test_03_consolidate_100_experiences_retaining_all_3_failures(self) -> None:
        trials = []
        for i in range(100):
            failed = i in (17, 52, 89)
            trials.append({
                "record_id": f"trial_{i:03d}",
                "success": not failed,
                "failure_reason": f"over_voltage_fault_{i}" if failed else None,
                "context": {"ambient_c": 45 if failed else 22, "load_pct": 98 if failed else 70},
            })
        cons = mc.consolidate_repeated_experiences("proc:thermal_check", "engineering:pressure,temp", trials)
        self.assertEqual(cons["total_trials"], 100)
        self.assertEqual(cons["success_count"], 97)
        self.assertEqual(cons["failure_count"], 3)
        self.assertEqual([f["record_id"] for f in cons["retained_failure_refs"]], ["trial_017", "trial_052", "trial_089"])
        self.assertGreater(cons["consolidation_stats"]["compression_ratio"], 10.0)
        self.assertFalse(cons["is_original_evidence"])

    def test_04_expire_to_residual_m4_and_cold_reconstruct_from_big49(self) -> None:
        original_note = (
            "Safety inspection completed on pump_07. Pressure reading 88.2 psi verified by calibrated gauge G-12. "
            "Repeated verification readings confirm nominal valve seating across all 4 cycles."
        )
        comp_env = mc.compress_lossless_adaptive(original_note)
        self.assertLessEqual(len(json.dumps(comp_env, sort_keys=True)), 512)

        with tempfile.TemporaryDirectory(prefix="sr0075_res_") as td:
            big_p = Path(td) / "big.db"
            small_p = Path(td) / "small.db"
            big = ph6_brains_2208.Big49(big_p)
            small = ph6_brains_2208.Small49(small_p)
            try:
                big_ptr = big.put(
                    ph6_brains_2208.Block(
                        record_id="big_safety_1842", owner="L40", bucket="cognitive",
                        content=json.dumps(comp_env, sort_keys=True), graph="G_S",
                    ),
                    principal="L40",
                )
                exp = mc.expire_to_residual(small, big_ptr=big_ptr, owner="L40", residual_record_id="res_1842", bucket="history")
                self.assertEqual(exp["level"], mc.LEVEL_M4_RESIDUAL)
                res_ptr = exp["residual_pointer"]
            finally:
                big.close()
                small.close()

            # Cold reopen from disk: reconstruct exact original note from M4 residual -> Big49 M1!
            big2 = ph6_brains_2208.Big49(big_p)
            small2 = ph6_brains_2208.Small49(small_p)
            try:
                rec = mc.reconstruct_from_residual(small2, big2, residual_ptr=res_ptr, principal="L40")
                self.assertTrue(rec["reconstructed"])
                self.assertTrue(rec["is_original_evidence"])
                self.assertEqual(rec["restored_content"], original_note)
            finally:
                big2.close()
                small2.close()

    def test_05_anti_substitution_guard_and_architecture_invariants(self) -> None:
        # M2, M3, M4 MUST NEVER substitute for verified original evidence
        for summary_rec in (
            {"level": mc.LEVEL_M2_STRUCTURED, "is_original_evidence": False},
            {"level": mc.LEVEL_M3_SHORTHAND, "is_original_evidence": False},
            {"level": mc.LEVEL_M4_RESIDUAL, "is_original_evidence": False},
        ):
            with self.assertRaises(SABValidationError) as ctx:
                mc.assert_not_substituted_for_original_evidence(summary_rec)
            self.assertEqual(ctx.exception.code, "SUMMARY_CANNOT_SUBSTITUTE_ORIGINAL")

        # 12 buckets mapped, 98 slots & 2,208 addresses & AUTHORITY=0 untouched
        self.assertEqual(len(mc.BUCKET_COMPRESSION_POLICY), 12)
        self.assertEqual(version.TOTAL_FUNCTIONAL_SLOTS, 98)
        self.assertEqual(version.TOTAL_MEMORY_ADDRESSES, 2208)
        self.assertEqual(version.AUTHORITY, 0)


if __name__ == "__main__":
    unittest.main()
