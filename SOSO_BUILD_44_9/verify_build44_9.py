#!/usr/bin/env python3
"""Standalone production self-verification entrypoint for Build 44.9."""
from __future__ import annotations

import hashlib
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build040_runtime import production_app, standalone, version  # noqa: E402


def verify_manifest(root: pathlib.Path) -> tuple[int, list[str]]:
    manifest = root / "MANIFEST_SHA256SUMS.txt"
    if not manifest.exists():
        return 0, ["MANIFEST_SHA256SUMS.txt missing"]
    errors: list[str] = []
    checked = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected, rel = line.split("  ", 1)
        target = root / rel
        if not target.exists():
            errors.append(f"missing: {rel}")
            continue
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            errors.append(f"hash mismatch: {rel}")
        checked += 1
    return checked, errors


def main() -> int:
    checked, errors = verify_manifest(ROOT)
    print(f"Manifest verification: {checked} files checked, {len(errors)} errors")
    if errors:
        for err in errors[:20]:
            print("  ERROR:", err)
        return 1

    assert version.AUTHORITY == 0
    assert version.TOTAL_FUNCTIONAL_SLOTS == 98
    assert version.TOTAL_MEMORY_ADDRESSES == 2208
    demo = standalone.demo()
    assert demo["authority"] == 0 and demo["pending_mirrors"] == 0
    print(f"Standalone demo: PASS (authority={demo['authority']}, pending_mirrors={demo['pending_mirrors']})")

    with tempfile.TemporaryDirectory() as tmp:
        with production_app.ProductionRuntime.open(state_dir=pathlib.Path(tmp) / "smoke", mode="test") as rt:
            st = rt.status()
            assert st["governance_attached"] and st["journal_valid"]
            print(f"ProductionRuntime smoke: PASS (revision={st['production_revision']}, entries={st['journal_entries']})")

    suite_names = [
        "tests.test_build44_9_production",
        "tests.test_build44_9_production_p2",
        "tests.test_build44_9_recovered_integration",
        "tests.test_build44_9_master_integration",
        "tests.test_build44_9_master_integration_002",
        "tests.test_build44_9_historical_mechanisms",
        "tests.test_build44_9_master_repair_001",
        "tests.test_system_handshake_012",
        "tests.test_build44_9_stabilization_004",
        "tests.test_build44_9_cognitive_integration_005",
        "tests.test_build44_9_ci005_audit_corrections",
        "tests.test_build44_9_historical_recovery_006",
        "tests.test_build44_9_integrity_006_1",
        "tests.test_build44_9_cognitive_coordination_007",
        "tests.test_build44_9_unified_007_1",
        "tests.test_build44_9_cognitive_integration_007_2",
        "tests.test_build44_9_memory_association_007_3",
        "tests.test_build44_9_native_wiring_007_4",
        "tests.test_build44_9_memory_compression_007_5",
        "tests.test_build44_9_intelligent_memory_007_5_1",
        "tests.test_build44_9_memory_qualification_007_5_2",
        "tests.test_build44_9_cognitive_integrity_008",
        "tests.test_build44_9_repairs_008_1",
        "tests.test_gemini_build44_9_release",
        "tests.test_gemini_build44_9_corrective_r002",
        "tests.test_gemini_build44_9_r003_stage_a",
        "tests.test_gemini_build44_9_r003_stage_b",
        "tests.test_gemini_build44_9_r003_stage_c",
        "tests.test_build449_stabilization",
        "tests.test_build44_9_stabilization_003",
        "tests.test_build42_next",
        "tests.test_build44_9_standalone",
        "tests.test_build44_3_ssg_governance",
        "tests.test_build44_3_icr4_linguistic",
        "tests.test_build44_3_rmma_architecture",
        "tests.test_build44_3_icr1_integration",
        "tests.test_build44_3_continuity_execution",
        "tests.test_build44_3_candidate",
        # RC-R003: the Build 43 four-mode contract (26/26 on 44.1.0), the
        # Stage A negative controls and the R003 regression tests are gated.
        "tests.test_build43",
        "tests.test_stage_a_negative_controls",
        "tests.test_r003_corrective",
    ]
    loader = unittest.TestLoader()
    suite = unittest.TestSuite([loader.loadTestsFromName(name) for name in suite_names])
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        return 1
    print(f"Build {version.BUILD_VERSION} ({version.PRODUCTION_REVISION}) verification: PASS ({result.testsRun} tests)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
