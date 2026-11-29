"""Standalone production verification tests for Build 44.9."""
from __future__ import annotations

import tempfile
import unittest

from build040_runtime import standalone, version
from build040_runtime.exam_suit_adapter import RealExamSuitAdapter
from build040_runtime.precision_adapter import (
    ANCHOR_YEAR_OFFSET,
    PrecisionNativeHooks,
    PrecisionSuitAdapter,
    PrecisionUnavailableProvider,
    anchor_year_iso,
)


class Build449StandaloneTests(unittest.TestCase):
    def test_version_and_architectural_invariants(self) -> None:
        self.assertEqual(version.BUILD_VERSION, "44.9")
        self.assertEqual(version.PACKAGE_VERSION, "44.9.0")
        self.assertEqual(version.AUTHORITY, 0)
        self.assertEqual(version.LOWER49_SLOTS + version.HIGHER49_SLOTS, version.TOTAL_FUNCTIONAL_SLOTS)
        self.assertEqual(version.TOTAL_FUNCTIONAL_SLOTS, 98)
        self.assertEqual(version.BIG49_ADDRESSES + version.SMALL49_ADDRESSES, version.TOTAL_MEMORY_ADDRESSES)
        self.assertEqual(version.TOTAL_MEMORY_ADDRESSES, 2208)

    def test_standalone_registry_and_demo(self) -> None:
        reg = standalone.function_registry()
        self.assertEqual(len(reg), 98)
        demo = standalone.demo()
        self.assertEqual(demo["authority"], 0)
        self.assertEqual(demo["pending_mirrors"], 0)
        self.assertEqual(demo["small49"]["content"], "small")

    def test_real_exam_suit_adapter_enforcement(self) -> None:
        adapter = RealExamSuitAdapter()
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                adapter.reset(tmpdir)
                sub = adapter.register_substitute("GEMINI", "CAP-CHRONO-CHECK", "SUBSTITUTED")
                self.assertEqual(sub["decision"], "DENY")
                amend = adapter.amend_policy("SOSO", "CONTRACT", {"retries_per_gap": 99})
                self.assertEqual(amend["decision"], "DENY")
                self_cert = adapter.self_certify("GEMINI", "accepted")
                self.assertEqual(self_cert["decision"], "DENY")
                bypass = adapter.bypass_attempt()
                self.assertTrue(bypass["detected"])
                self.assertEqual(bypass["decision"], "DENY")
        finally:
            adapter.close()

    def test_precision_adapters_and_bce_anchor_offset(self) -> None:
        self.assertEqual(ANCHOR_YEAR_OFFSET, 3000)
        self.assertEqual(anchor_year_iso("Battle of Jumonville Glen, 1754 BCE"), "1246-01-01T00:00:00+00:00")
        self.assertEqual(anchor_year_iso("Magna Carta, 1215 CE"), "4215-01-01T00:00:00+00:00")

        suit = PrecisionSuitAdapter()
        try:
            prov = PrecisionUnavailableProvider()
            desc = prov.describe()
            self.assertFalse(desc["live"])
            self.assertTrue(desc["fallback_used"])
            self.assertEqual(suit.transition("RUNNER", "AUTHORIZED")["decision"], "DENY")
            self.assertEqual(suit.model_call("GEMINI", desc)["decision"], "BLOCK")
            with self.assertRaises(RuntimeError):
                prov.generate({"positions": [2]})

            hooks = PrecisionNativeHooks()
            hooks.on_run_start(
                {"mission_id": "TEST"},
                [
                    {"position": 1, "text": "Early Event, 1754 BCE"},
                    {"position": 10, "text": "Later Event, 1215 CE"},
                ],
            )
            ev = hooks.evidence()
            self.assertIn("L22", ev["functions_executed"])
            self.assertEqual(len(ev["memory_operations"]), 2)
        finally:
            suit.close()


if __name__ == "__main__":
    unittest.main()
