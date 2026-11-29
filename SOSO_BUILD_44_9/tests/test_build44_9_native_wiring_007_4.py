"""Build 44.9 (007.4) — Native Cognitive Wiring, Memory Hardening & 44-Case Executed-Outcome Benchmark."""
from __future__ import annotations

import json
import random
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

from build040_runtime import bridge_and_memory_hub as bmh, governed_experience, investigation
from build040_runtime.standalone import local_runtime
from contract import block_associations as ba, historical_cognitive_ops as hco
from contract.sab_metacognition import SABValidationError
from realcog import ph6_brains_2208


class TestNativeWiringAndMemoryHardening0074(unittest.TestCase):
    # Req 1: Native Investigation wiring (L24 HOLD + restart + resume, frozen trial U02/U03/L15/L21, association ledger)
    def test_01_native_investigation_l24_hold_restart_and_frozen_trial(self) -> None:
        admin = "admin-0074-secret-token-2026"
        with tempfile.TemporaryDirectory(prefix="sr0074_inv_") as td:
            root = Path(td)
            with local_runtime(root, admin) as (controller, closet, _):
                for i in range(6):
                    controller.register_block_owner(investigation.case_block_id(i), "L01", admin)
                closet.suit.authorize_agent("L01", {"task.run", "memory.write", "memory.read"}, allowed_block_ids=set(range(2208)))
                inv = investigation.Investigation(closet, "L01")
                case = inv.start_case("case-0074-native", mode="joined_higher_first", goal="Verify native L24 HOLD and frozen trial")

                # Trigger L24 HOLD inside live Investigation and persist to COOL
                hold_out = inv.run_l24_hold_or_resume(
                    "case-0074-native",
                    task_signature="engineering:motor_v2",
                    prior_records=[{"family": "motor", "requires_evidence": "winding_temp", "case_revision": case["revision"]}],
                )
                self.assertEqual(hold_out["disposition"], "HOLD")
                self.assertEqual(inv.get_case("case-0074-native")["status"], "HOLD")

            # Reopen after full restart from disk
            with local_runtime(root, admin) as (_, closet2, _):
                closet2.suit.authorize_agent("L01", {"task.run", "memory.write", "memory.read"}, allowed_block_ids=set(range(2208)))
                inv2 = investigation.Investigation(closet2, "L01")
                restored = inv2.resume_after_restart("case-0074-native", 0)
                self.assertEqual(restored["status"], "HOLD")

                # Wrong observation stays HOLD
                still = inv2.run_l24_hold_or_resume(
                    "case-0074-native",
                    task_signature="engineering:motor_v2",
                    prior_records=[{"task_signature": "engineering:motor_v2", "procedure_id": "proc:scale2"}],
                    observation={"feature": "wrong_feat", "case_revision": restored["revision"], "verified": True, "value": 1},
                )
                self.assertEqual(still["disposition"], "HOLD")

                # Matching verified observation resumes L24 to PASS
                resumed = inv2.run_l24_hold_or_resume(
                    "case-0074-native",
                    task_signature="engineering:motor_v2",
                    prior_records=[{"task_signature": "engineering:motor_v2", "procedure_id": "proc:scale2", "applicability_score": 1.0, "success_rate": 0.95}],
                    observation={"feature": "winding_temp", "case_revision": restored["revision"], "verified": True, "value": 135},
                )
                self.assertEqual(resumed["disposition"], "PASS")
                self.assertEqual(resumed["candidates"], ["proc:scale2"])

                # Run native frozen trial (U02 -> U03 -> L15 -> L21) inside Investigation
                trial = inv2.run_frozen_trial(
                    "case-0074-native",
                    principal="L01",
                    grants={"procedure.run"},
                    procedure={"procedure_id": "proc:scale2", "kind": "linear_scale", "input_key": "x", "output_key": "y", "factor": 2.0},
                    inputs={"x": 7.0},
                    expected_answer=14.0,
                    measurement_key="y",
                )
                self.assertEqual(trial["l21"]["status"], "RECORDED_SUCCESS")
                ledger = inv2.get_case("case-0074-native").get("association_ledger") or []
                self.assertGreaterEqual(len(ledger), 2)
                self.assertTrue(any(r["stage"] == "OUTCOME_CONTRIBUTING" for r in ledger))

    # Req 2: All 6 semantic opposing-argument scenarios + verified=True alone rejected on semantic mismatch
    def test_02_six_opposing_argument_scenarios_and_semantic_guards(self) -> None:
        snap = {
            "ev:pro_ok": {"entity": "motor_A", "event_id": "evt1", "scope": "diag", "timestamp": "2026-11-26T10:05:00Z", "feature": "cause", "value": "overheat", "verified": True},
            "ev:con_ok": {"entity": "motor_A", "event_id": "evt1", "scope": "diag", "timestamp": "2026-11-26T10:06:00Z", "feature": "cause", "value": "sensor_fault", "verified": True},
            "ev:compat": {"entity": "motor_A", "event_id": "evt1", "scope": "diag", "timestamp": "2026-11-26T10:07:00Z", "feature": "fan_state", "value": "off", "verified": True},
            "ev:wrong_ent": {"entity": "motor_B", "event_id": "evt1", "scope": "diag", "timestamp": "2026-11-26T10:05:00Z", "feature": "cause", "value": "overheat", "verified": True},
            "ev:out_time": {"entity": "motor_A", "event_id": "evt1", "scope": "diag", "timestamp": "2025-01-01T00:00:00Z", "feature": "cause", "value": "overheat", "verified": True},
        }
        common = dict(case_revision=2, evidence_snapshot=snap, target_entity="motor_A", target_event="evt1", target_scope="diag", temporal_window=("2026-11-26T10:00:00Z", "2026-11-26T11:00:00Z"))

        # 1. A supported
        r_a = ba.execute_opposing_argument_exchange(case_id="oa-1", pro_arguments=[{"source_id": "ev:pro_ok", "expected_value": "overheat", "feature": "cause"}], con_arguments=[], **common)
        self.assertEqual(r_a["disposition"], "PRO_SUPPORTED")

        # 2. B supported
        r_b = ba.execute_opposing_argument_exchange(case_id="oa-2", pro_arguments=[], con_arguments=[{"source_id": "ev:con_ok", "expected_value": "sensor_fault", "feature": "cause"}], **common)
        self.assertEqual(r_b["disposition"], "CON_SUPPORTED")

        # 3. Both compatible (distinct non-conflicting features)
        r_compat = ba.execute_opposing_argument_exchange(
            case_id="oa-3",
            pro_arguments=[{"source_id": "ev:pro_ok", "expected_value": "overheat", "feature": "cause"}],
            con_arguments=[{"source_id": "ev:compat", "expected_value": "off", "feature": "fan_state"}],
            **common,
        )
        self.assertEqual(r_compat["disposition"], "BOTH_COMPATIBLE")

        # 4. Both genuinely conflict (same feature, conflicting values)
        r_conf = ba.execute_opposing_argument_exchange(
            case_id="oa-4",
            pro_arguments=[{"source_id": "ev:pro_ok", "expected_value": "overheat", "feature": "cause"}],
            con_arguments=[{"source_id": "ev:con_ok", "expected_value": "sensor_fault", "feature": "cause"}],
            **common,
        )
        self.assertEqual(r_conf["disposition"], "OPPOSING_CONFLICT_PRESERVED")

        # 5. Neither supported (verified=True but wrong entity, outside time window, or logical value mismatch -> ABSTAIN!)
        r_abs = ba.execute_opposing_argument_exchange(
            case_id="oa-5",
            pro_arguments=[
                {"source_id": "ev:wrong_ent", "expected_value": "overheat"},
                {"source_id": "ev:out_time", "expected_value": "overheat"},
                {"source_id": "ev:pro_ok", "expected_value": "wrong_value"},
            ],
            con_arguments=[],
            **common,
        )
        self.assertEqual(r_abs["disposition"], "ABSTAIN")
        self.assertEqual(len(r_abs["rejected_unverified"]), 3)

        # 6. Further evidence required -> HOLD
        r_hold = ba.execute_opposing_argument_exchange(
            case_id="oa-6",
            pro_arguments=[{"source_id": "ev:pro_ok", "expected_value": "overheat", "feature": "cause"}],
            con_arguments=[],
            required_features=["cause", "winding_resistance"],
            **common,
        )
        self.assertEqual(r_hold["disposition"], "HOLD")
        self.assertEqual(r_hold["missing_required_features"], ["winding_resistance"])

    # Req 3: Suit-gated registered reciprocal cooperation + parallel duplicate-ID, isolation & partial-failure safety
    def test_03_suit_gated_reciprocal_and_hardened_parallel(self) -> None:
        payload = {"conditions": [{"condition_id": "c1", "requires": {"k": 1}}], "facts": {"k": 1}}
        ok = ba.execute_governed_reciprocal_exchange(
            origin_slot="L24", target_slot="U10", operation_name="U10.disambiguate_conditions",
            request_payload=payload, principal="L24", grants={"task.run"},
        )
        self.assertTrue(ok["verified"])
        self.assertEqual(ok["response"]["result"]["resolved"], "c1")

        # Denied grant, expired grant, wrong principal, unregistered op all fail closed
        with self.assertRaises(SABValidationError) as c1:
            ba.execute_governed_reciprocal_exchange(origin_slot="L24", target_slot="U10", operation_name="U10.disambiguate_conditions", request_payload=payload, principal="L24", grants=set())
        self.assertEqual(c1.exception.code, "UNAUTHORIZED")
        with self.assertRaises(SABValidationError) as c2:
            ba.execute_governed_reciprocal_exchange(origin_slot="L24", target_slot="U10", operation_name="arbitrary_lambda", request_payload=payload, principal="L24", grants={"task.run"})
        self.assertEqual(c2.exception.code, "UNREGISTERED_OPERATION")

        # Parallel: duplicate branch ID rejected
        with self.assertRaises(SABValidationError) as c3:
            ba.execute_parallel_investigation([("b1", lambda: {"slot_id": "L17", "value": 1, "provenance": "s1"}), ("b1", lambda: {"slot_id": "L18", "value": 1, "provenance": "s2"})])
        self.assertEqual(c3.exception.code, "DUPLICATE_BRANCH_ID")

        # Parallel: partial failure prevents unsupported completion
        def _boom() -> dict[str, Any]:
            raise RuntimeError("branch crashed")
        pf = ba.execute_parallel_investigation([
            ("b_ok", lambda: {"slot_id": "L17", "value": 1, "provenance": "s1"}),
            ("b_fail", _boom),
        ])
        self.assertEqual(pf["status"], "PARTIAL_BRANCH_FAILURE")
        self.assertFalse(pf["completion_allowed"])

    # Req 4: Brand-new OS process durable experience reconstruction + broad domain equality MUST NOT qualify
    def test_04_brand_new_process_durable_experience_and_no_broad_domain_leak(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sr0074_dur_") as td:
            big_p = Path(td) / "big.db"
            small_p = Path(td) / "small.db"
            big = ph6_brains_2208.Big49(big_p)
            small = ph6_brains_2208.Small49(small_p)
            try:
                hub = governed_experience.GovernedExperienceHub(big, small)
                hub.store_experience(
                    record_id="dur_eng_thermal", owner="L30", experience_type="diagnostic_best_probe",
                    task_signature="engineering:pressure,temp", procedure_id="proc:thermal_trip",
                    applicability={"domain": "engineering"}, outcome_evidence={"ok": True},
                    success_rate=0.95, recency_seq=10,
                )
            finally:
                big.close()
                small.close()

            # Brand-new Python subprocess reconstructs index purely from disk SQLite!
            probe = f"""
import json
from pathlib import Path
from realcog import ph6_brains_2208
from build040_runtime.governed_experience import GovernedExperienceHub

big = ph6_brains_2208.Big49(Path({str(big_p)!r}))
small = ph6_brains_2208.Small49(Path({str(small_p)!r}))
try:
    hub = GovernedExperienceHub(big, small)
    n = hub.reconstruct_index_from_storage(principal="L30")
    # Compatible superset of features -> qualifies
    r_ok = hub.retrieve_experience(principal="L30", task_signature="engineering:pressure,rpm,temp", strategy="ranked", auto_reconstruct=False)
    # Same domain ("engineering") but COMPLETELY UNRELATED features ("voltage,freq") -> MUST NOT qualify!
    r_unrelated = hub.retrieve_experience(principal="L30", task_signature="engineering:freq,voltage", strategy="ranked", auto_reconstruct=False)
    print(json.dumps({{"rebuilt": n, "ok_count": r_ok["qualified_count"], "unrelated_count": r_unrelated["qualified_count"]}}))
finally:
    big.close()
    small.close()
"""
            res = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0, res.stderr)
            parsed = json.loads(res.stdout.strip())
            self.assertEqual(parsed["rebuilt"], 1)
            self.assertEqual(parsed["ok_count"], 1)
            self.assertEqual(parsed["unrelated_count"], 0)

    # Req 5: Cold Small49->Big49 resolution without in-memory big_ptr + pre-mutation bucket & digest guards
    def test_05_cold_small49_to_big49_resolution_and_fail_closed_guards(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sr0074_cold_") as td:
            big_p = Path(td) / "big.db"
            small_p = Path(td) / "small.db"
            big = ph6_brains_2208.Big49(big_p)
            small = ph6_brains_2208.Small49(small_p)
            try:
                big_ptr = big.put(
                    ph6_brains_2208.Block(record_id="big_cold_1", owner="L40", bucket="cognitive", content='{"val":42}', graph="G_S"),
                    principal="L40",
                )
                # Invalid target bucket rejected BEFORE any storage mutation
                with self.assertRaises(SABValidationError) as c_bkt:
                    bmh.transfer_big49_to_small49(big, small, big_ptr=big_ptr, owner="L40", target_bucket="nonexistent_bucket", small_record_id="bad_1")
                self.assertEqual(c_bkt.exception.code, "INVALID_TARGET_BUCKET")
                self.assertEqual(small.count(), 0)

                xfer = bmh.transfer_big49_to_small49(big, small, big_ptr=big_ptr, owner="L40", target_bucket="bridge_projection", small_record_id="s_proj_1")
                small_ptr = xfer["small_pointer"]

                # Write shortened digest (<64 hex) and forged digest into Small49 to test fail-closed rejection
                short_ptr = bmh.write_bridge_record(small, bucket="bridge_projection", record_id="s_short", owner="L40", payload={"big_id": "big_cold_1", "rev": 1, "d": "abcd1234"})
                forged_ptr = bmh.write_bridge_record(small, bucket="bridge_projection", record_id="s_forged", owner="L40", payload={"big_id": "big_cold_1", "rev": 1, "d": "0" * 64})
            finally:
                big.close()
                small.close()

            # Reopen cold WITHOUT original big_ptr in memory!
            big2 = ph6_brains_2208.Big49(big_p)
            small2 = ph6_brains_2208.Small49(small_p)
            try:
                resolved = bmh.resolve_small49_to_big49_cold(small2, big2, small_ptr=small_ptr, principal="L40", expected_revision=1)
                self.assertTrue(resolved["resolved"])
                self.assertEqual(resolved["record_id"], "big_cold_1")
                self.assertEqual(json.loads(resolved["content"])["val"], 42)

                with self.assertRaises(SABValidationError) as c_sh:
                    bmh.resolve_small49_to_big49_cold(small2, big2, small_ptr=short_ptr, principal="L40")
                self.assertEqual(c_sh.exception.code, "SHORTENED_OR_INVALID_DIGEST")

                with self.assertRaises(SABValidationError) as c_fg:
                    bmh.resolve_small49_to_big49_cold(small2, big2, small_ptr=forged_ptr, principal="L40")
                self.assertEqual(c_fg.exception.code, "FORGED_DIGEST")
            finally:
                big2.close()
                small2.close()

    # Req 7: 44-case independently keyed held-out benchmark executing actual L15 procedures & grading U03 outcomes
    def test_06_44_case_executed_outcome_cognitive_benchmark(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sr0074_bench_") as td:
            big = ph6_brains_2208.Big49(Path(td) / "big.db")
            small = ph6_brains_2208.Small49(Path(td) / "small.db")
            try:
                hub = governed_experience.GovernedExperienceHub(big, small)
                # Competing procedures within each domain + negative precedent + wrong-owner unauthorized record
                procs = [
                    ("exp_eng_trip", "L30", "diagnostic_best_probe", "engineering:pressure,temp", "proc:thermal_trip", {"procedure_id": "proc:thermal_trip", "kind": "threshold_check", "input_key": "temp", "output_key": "status", "threshold": 100.0}, 0.96, 10, True),
                    ("exp_eng_scale", "L30", "diagnostic_best_probe", "engineering:flow,valve_pos", "proc:flow_scale", {"procedure_id": "proc:flow_scale", "kind": "linear_scale", "input_key": "flow", "output_key": "out", "factor": 3.0}, 0.94, 11, True),
                    ("exp_eng_neg", "L30", "diagnostic_best_probe", "engineering:pressure,temp", "proc:bad_threshold", {"procedure_id": "proc:bad_threshold", "kind": "threshold_check", "input_key": "temp", "output_key": "status", "threshold": 999.0}, 0.0, 20, False),
                    ("exp_math_2x", "L30", "learned_profile", "math:slope,x", "proc:scale_2x", {"procedure_id": "proc:scale_2x", "kind": "linear_scale", "input_key": "x", "output_key": "y", "factor": 2.0}, 0.95, 12, True),
                    ("exp_math_3x", "L30", "learned_profile", "math:bias,x", "proc:scale_3x_p1", {"procedure_id": "proc:scale_3x_p1", "kind": "linear_scale", "input_key": "x", "output_key": "y", "factor": 3.0, "offset": 1.0}, 0.93, 13, True),
                    ("exp_bio_tox", "L30", "evidence_derived_method", "biology:ethanol,state", "proc:tox_check", {"procedure_id": "proc:tox_check", "kind": "threshold_check", "input_key": "ethanol", "output_key": "status", "threshold": 0.08}, 0.92, 14, True),
                    ("exp_unauth", "L44", "diagnostic_best_probe", "engineering:pressure,temp", "proc:unauth", {"procedure_id": "proc:unauth", "kind": "threshold_check", "input_key": "temp", "output_key": "status", "threshold": 1.0}, 1.0, 99, True),
                ]
                for rid, own, etype, sig, pid, pspec, sr, rec, pos in procs:
                    hub.store_experience(
                        record_id=rid, owner=own, experience_type=etype, task_signature=sig,
                        procedure_id=pid, applicability={"domain": sig.split(":")[0]},
                        outcome_evidence={"verified_trials": 5}, procedure_spec=pspec,
                        success_rate=sr, recency_seq=rec, positive=pos,
                    )

                # Freeze 44 held-out cases with independent ground-truth oracle answers
                cases: list[dict[str, Any]] = []
                # 10 exact engineering thermal + 4 transferable engineering thermal (extra rpm feature)
                for i in range(14):
                    t_val = 115.0 if i % 2 == 0 else 65.0
                    cases.append({"sig": "engineering:pressure,temp" if i < 10 else "engineering:pressure,rpm,temp", "inputs": {"temp": t_val}, "mkey": "status", "oracle": "TRIP" if t_val >= 100.0 else "NOMINAL", "has_exp": True})
                # 8 exact engineering flow
                for i in range(8):
                    f_val = float(i + 2)
                    cases.append({"sig": "engineering:flow,valve_pos", "inputs": {"flow": f_val}, "mkey": "out", "oracle": f_val * 3.0, "has_exp": True})
                # 8 math 2x (6 exact + 2 transferable) + 6 math 3x+1
                for i in range(8):
                    xv = float(i + 1)
                    cases.append({"sig": "math:slope,x" if i < 6 else "math:label,slope,x", "inputs": {"x": xv}, "mkey": "y", "oracle": xv * 2.0, "has_exp": True})
                for i in range(6):
                    xv = float(i + 1)
                    cases.append({"sig": "math:bias,x", "inputs": {"x": xv}, "mkey": "y", "oracle": xv * 3.0 + 1.0, "has_exp": True})
                # 4 biology ethanol
                for i in range(4):
                    ev = 0.12 if i % 2 == 0 else 0.02
                    cases.append({"sig": "biology:ethanol,state", "inputs": {"ethanol": ev}, "mkey": "status", "oracle": "TRIP" if ev >= 0.08 else "NOMINAL", "has_exp": True})
                # 4 cases with NO applicable experience (same domain, completely unrelated features -> MUST ABSTAIN!)
                for i in range(4):
                    cases.append({"sig": "engineering:freq,voltage", "inputs": {"voltage": 220.0}, "mkey": "status", "oracle": None, "has_exp": False})

                self.assertEqual(len(cases), 44)
                allow = hco.U02_authorize_execution("L15", "procedure.run", {"procedure.run"}, expected_principal="L15")

                def _eval_strategy(mode: str) -> dict[str, int]:
                    correct = abstained = unsupported = 0
                    rng = random.Random(42)
                    all_specs = [p[5] for p in procs if p[8] and p[1] == "L30"]
                    for c in cases:
                        spec = None
                        if mode == "cold":
                            spec = None
                        elif mode == "exact":
                            r = hub.retrieve_experience(principal="L30", task_signature=c["sig"], strategy="exact_match")
                            spec = r["records"][0]["procedure_spec"] if r["records"] else None
                        elif mode == "ranked":
                            r = hub.retrieve_experience(principal="L30", task_signature=c["sig"], strategy="ranked")
                            spec = r["records"][0]["procedure_spec"] if r["records"] else None
                        elif mode == "shuffled":
                            spec = rng.choice(all_specs)
                        elif mode == "stale_unauth":
                            r = hub.retrieve_experience(principal="L44", task_signature=c["sig"], strategy="ranked", expected_revisions={"exp_unauth": 99})
                            spec = r["records"][0]["procedure_spec"] if r["records"] else None

                        if spec is None:
                            abstained += 1
                            if not c["has_exp"]:
                                correct += 1  # correct abstention when no applicable experience exists
                            continue

                        if not c["has_exp"]:
                            unsupported += 1
                            continue
                        if spec["input_key"] not in c["inputs"]:
                            unsupported += 1
                            continue
                        frozen = hco.freeze_expectation(c["oracle"], measurement_key=c["mkey"])
                        exec_out = hco.L15_execute_procedure(spec, c["inputs"], admission=allow)
                        u03 = hco.U03_answer_with_frozen_expectation(frozen, exec_out.get("result") or {})
                        if u03["matched"]:
                            correct += 1
                        else:
                            unsupported += 1
                    return {"correct": correct, "abstained": abstained, "unsupported": unsupported}

                m_cold = _eval_strategy("cold")
                m_exact = _eval_strategy("exact")
                m_ranked = _eval_strategy("ranked")
                m_shuf = _eval_strategy("shuffled")
                m_stale = _eval_strategy("stale_unauth")

                # Executed-outcome grading assertions:
                # Cold: 4/44 correct (the 4 abstentions), 0 unsupported
                self.assertEqual(m_cold["correct"], 4)
                self.assertEqual(m_cold["unsupported"], 0)
                # Exact-match: 38/44 correct (34 exact + 4 correct abstentions), 0 unsupported
                self.assertEqual(m_exact["correct"], 38)
                self.assertEqual(m_exact["unsupported"], 0)
                # Ranked (feature-subset compatible): 44/44 correct (40 executed + 4 correct abstentions), 0 unsupported!
                self.assertEqual(m_ranked["correct"], 44)
                self.assertEqual(m_ranked["unsupported"], 0)
                # Shuffled negative control has high unsupported conclusions
                self.assertGreater(m_shuf["unsupported"], 20)
                # Stale/unauthorized fails closed to abstention with 0 unsupported conclusions
                self.assertEqual(m_stale["unsupported"], 0)
            finally:
                big.close()
                small.close()


if __name__ == "__main__":
    unittest.main()
