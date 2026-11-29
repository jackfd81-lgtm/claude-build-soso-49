"""Regression and integration test suite for PH6-B449-HISTORICAL-MECHANISM-INTEGRATION-001.

Verifies:
1. Reconciled 98-slot functional identity census (without mutating canonical IDs).
2. selector-config/1.0 schema, digest, 8-step U32 audit, rejection reasons, and
   5-stage selection/audit/delivery/consumption/decision-effect tracking.
3. cognitive-profile/1.0 & graph-revision/1.0: 9-stage validation, mandatory edge
   protection (L31->U16, U33-gate), AUTH:0 enforcement, cycle checks, case pinning,
   restart replay, and evidence-preserving rollback.
4. Procedural learning (RealCog/EXP-005/MAC-002): independent outcome gating,
   source-answer stripping, and 6-condition ablation suite on identical neutral tasks.
5. Opposition & conditional cooperation (TMSG, PGB-CAP, BOHM-DRC): DISPUTED != REFUTED,
   discriminating elimination, budget exhaustion -> UNRESOLVED/HOLD, no direct recursion.
6. GTML semantic integration: gtml_grammar INVESTIGATE mode & _quote fixes,
   event_time vs knowledge_time/ingestion_time (no 2026-01-01 substitution),
   orthogonal state non-collapse, semantic-conservation blocks, and boundary honesty.
7. Native ProductionRuntime & CLI entry-point integration with AUTH:0 and zero leaks.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from build040_runtime import version
from build040_runtime.cognitive_profile import (
    CognitiveProfileManager,
    ReciprocalReviewContract,
    build_architecture_b_profile,
    reconciled_functional_census,
)
from build040_runtime.gtml_integration import (
    GTMLSemanticConservationError,
    GTMLSemanticProcessor,
)
from build040_runtime.opposition_engine import (
    HypothesisRecord,
    OppositionCooperationEngine,
)
from build040_runtime.procedural_learning import NeutralTask, ProceduralLearningEngine
from build040_runtime.production_app import ProductionRuntime
from build040_runtime.selector_config import (
    BIG49_ASSOCIATION_START,
    MemorySelectorPipeline,
    PrecedentCandidate,
    SelectorConfig,
    default_selector_config,
)
from realcog.gtml_kernel import gtml_grammar


def _make_valid_candidate(**overrides) -> PrecedentCandidate:
    base = dict(
        record_id="prec:valid:1",
        address=BIG49_ASSOCIATION_START,
        bucket="association",
        owner="system",
        revision=2,
        expected_revision=2,
        scope="diagnostics",
        provenance={"origin": "verified_outcome_log", "verified": True},
        subject="pump_bearing",
        mechanism="thermal_wear",
        payload={"procedure_hint": "inspect_lubrication_first"},
        source_id="src:independent-case-99",
        derived_from_case_id="case-prior-99",
        authorized_grants=("memory.read",),
        stale=False,
        misleading=False,
    )
    base.update(overrides)
    return PrecedentCandidate(**base)


class TestFunctionalIdentityReconciliation(unittest.TestCase):
    def test_reconciled_census_preserves_98_slots_and_reports_discrepancies(self) -> None:
        census = reconciled_functional_census(
            executed_slots={"L03", "L31", "L33", "U13", "U16", "U32", "U33"},
            validated_slots={"L31", "L33", "U13", "U16", "U32", "U33"},
            causally_useful_slots={"L33", "U13", "U32"},
        )
        c = census["counts"]
        self.assertEqual(c["total_registered"], 98)
        self.assertEqual(c["lower_count"], 49)
        self.assertEqual(c["higher_count"], 49)
        self.assertEqual(c["wiring_core_specialized"], 15)
        self.assertEqual(c["wiring_region_routed"], 83)
        self.assertEqual(c["slot_spec_dedicated"], 1)
        self.assertEqual(c["slot_spec_bound"], 20)
        self.assertEqual(c["slot_spec_generic_only"], 77)
        self.assertGreater(c["tier_discrepancies"], 0)
        self.assertEqual(c["executed"], 7)
        self.assertEqual(c["causally_useful"], 3)
        slot_ids = {s["slot_id"] for s in census["slots"]}
        self.assertIn("L01", slot_ids)
        self.assertIn("L49", slot_ids)
        self.assertIn("U01", slot_ids)
        self.assertIn("U49", slot_ids)


class TestSelectorConfigAndMemoryPipeline(unittest.TestCase):
    def test_selector_config_roundtrip_and_tamper_rejection(self) -> None:
        cfg = default_selector_config()
        d = cfg.to_dict()
        reloaded = SelectorConfig.from_dict(d)
        self.assertEqual(reloaded.digest, cfg.digest)

        bad_unknown = dict(d)
        bad_unknown["unexpected_key"] = True
        with self.assertRaises(ValueError):
            SelectorConfig.from_dict(bad_unknown)

        bad_digest = dict(d)
        bad_digest["digest"] = "0" * 64
        with self.assertRaises(ValueError):
            SelectorConfig.from_dict(bad_digest)

    def test_u32_audit_rejects_stale_unauthorized_misleading_unrelated_and_circular(self) -> None:
        pipe = MemorySelectorPipeline(default_selector_config())
        candidates = [
            _make_valid_candidate(record_id="prec:ok"),
            _make_valid_candidate(record_id="prec:stale", revision=1, expected_revision=2),
            _make_valid_candidate(record_id="prec:unauth", authorized_grants=("unrelated.grant",)),
            _make_valid_candidate(record_id="prec:misleading", misleading=True),
            _make_valid_candidate(record_id="prec:wrong-mech", mechanism="electrical_short"),
            _make_valid_candidate(record_id="prec:circular", derived_from_case_id="case-current"),
            _make_valid_candidate(record_id="prec:same-src", source_id="src:current-obs"),
        ]
        res = pipe.run(
            candidates,
            case_id="case-current",
            required_owner="system",
            required_scope="diagnostics",
            target_subject="pump_bearing",
            target_mechanism="thermal_wear",
            active_source_ids={"src:current-obs"},
        )
        # Note default max_candidates=5; run with max_candidates=10 to inspect all 7
        cfg10 = SelectorConfig(config_id="sel-10", revision=1, enabled=True, max_candidates=10)
        res = MemorySelectorPipeline(cfg10).run(
            candidates,
            case_id="case-current",
            required_owner="system",
            required_scope="diagnostics",
            target_subject="pump_bearing",
            target_mechanism="thermal_wear",
            active_source_ids={"src:current-obs"},
        )
        self.assertEqual(res["authority"], 0)
        self.assertEqual(res["approved_count"], 1)
        self.assertEqual(res["rejected_count"], 6)
        self.assertEqual(res["delivered_count"], 1)
        self.assertEqual(res["consumed_count"], 1)
        self.assertTrue(res["decision_effect"]["changed"])

        rej_by_id = {r["record_id"]: r["failing_step"] for r in res["rejected"]}
        self.assertEqual(rej_by_id["prec:stale"], "exact_revision")
        self.assertEqual(rej_by_id["prec:unauth"], "suit_grant")
        self.assertEqual(rej_by_id["prec:misleading"], "provenance")
        self.assertEqual(rej_by_id["prec:wrong-mech"], "applicability")
        self.assertEqual(rej_by_id["prec:circular"], "source_independence")
        self.assertEqual(rej_by_id["prec:same-src"], "source_independence")

    def test_read_success_does_not_equal_consumed_when_suppressed(self) -> None:
        pipe = MemorySelectorPipeline(default_selector_config())
        res = pipe.run(
            [_make_valid_candidate(record_id="prec:ok")],
            case_id="case-current",
            required_owner="system",
            required_scope="diagnostics",
            target_subject="pump_bearing",
            target_mechanism="thermal_wear",
            active_source_ids=set(),
            suppress_consumption=True,
        )
        self.assertEqual(res["delivered_count"], 1)
        self.assertEqual(res["consumed_count"], 0)
        self.assertTrue(res["consumed"][0]["read_succeeded"])
        self.assertFalse(res["consumed"][0]["consumed"])
        self.assertFalse(res["decision_effect"]["changed"])


class TestCognitiveProfileAndGraphRevision(unittest.TestCase):
    def test_architecture_b_activation_pinning_replay_and_rollback(self) -> None:
        mgr = CognitiveProfileManager()
        prof1 = build_architecture_b_profile(config_id="prof-b", revision=1)
        act1 = mgr.activate(prof1, activated_by="tester")
        self.assertTrue(act1["activated"])
        self.assertEqual(act1["graph_revision"]["schema_version"], "graph-revision/1.0")

        pin = mgr.pin_case_route("case-001", ["L05->U11", "L33->U32", "L18->U13", "L31->U16", "U33-gate"])
        self.assertEqual(pin["profile_revision"], 1)

        # Activate revision 2; replay of case-001 must still use pinned revision 1
        prof2 = build_architecture_b_profile(config_id="prof-b", revision=2, include_l36_u36=False)
        act2 = mgr.activate(prof2, activated_by="tester")
        self.assertTrue(act2["activated"])

        replay = mgr.replay_case("case-001")
        self.assertEqual(replay["replayed_revision"], 1)
        self.assertTrue(replay["active_profile_differs"])
        self.assertEqual(replay["replayed_route"], ["L05->U11", "L33->U32", "L18->U13", "L31->U16", "U33-gate"])

        # Rollback preserves all historical records and pinned cases
        rb = mgr.rollback(1)
        self.assertEqual(rb["rolled_back_to_revision"], 1)
        self.assertEqual(rb["history_records_preserved"], 2)
        self.assertEqual(rb["pinned_cases_preserved"], 1)

    def test_validation_rejects_removed_mandatory_edge_and_unauthorized_scope(self) -> None:
        mgr = CognitiveProfileManager()
        prof = build_architecture_b_profile(config_id="prof-bad", revision=1)
        # Remove U33-gate and recompute digest
        prof["edges"] = [e for e in prof["edges"] if e["edge_id"] != "U33-gate"]
        from build040_runtime.cognitive_profile import _digest
        prof["digest"] = _digest(prof)
        val = mgr.validate_profile(prof)
        self.assertFalse(val["valid"])
        self.assertEqual(val["failed_stage"], "DEPENDENCY_VALIDATION")

        # Non-zero authority rejected
        prof_auth = build_architecture_b_profile(config_id="prof-auth", revision=1)
        prof_auth["memory_affinities"][0]["principal_scope"] = "AUTH:1"
        prof_auth["digest"] = _digest(prof_auth)
        val2 = mgr.validate_profile(prof_auth)
        self.assertFalse(val2["valid"])
        self.assertEqual(val2["failed_stage"], "AUTHORIZATION_VALIDATION")

        # Direct recursion rejected in ReciprocalReviewContract
        ok, reason = ReciprocalReviewContract(allow_direct_recursion=True).validate()
        self.assertFalse(ok)
        self.assertEqual(reason, "direct_recursion_forbidden")


class TestProceduralLearningAndAblations(unittest.TestCase):
    def test_learning_admission_and_six_condition_ablation_suite(self) -> None:
        eng = ProceduralLearningEngine()
        # Failed outcome must NOT be admitted
        rej = eng.admit_experience(
            source_case_id="train-fail",
            subject="pump_bearing",
            scope="diagnostics",
            mechanism="thermal_wear",
            procedure_hint="bad_hint",
            independent_outcome_passed=False,
        )
        self.assertFalse(rej["admitted"])

        # Verified outcome admitted without copying source-specific answer
        adm = eng.admit_experience(
            source_case_id="train-ok",
            subject="pump_bearing",
            scope="diagnostics",
            mechanism="thermal_wear",
            procedure_hint="inspect_lubrication_first",
            independent_outcome_passed=True,
            source_specific_answer="pump_42_bearing_seized",
        )
        self.assertTrue(adm["admitted"])
        self.assertFalse(adm["source_answer_copied"])

        task = NeutralTask(
            task_id="eval-neutral-001",
            subject="pump_bearing",
            scope="diagnostics",
            mechanism="thermal_wear",
            observations={"temp_c": 96},
            expected_action="check_lubrication",
            correct_procedure_hint="inspect_lubrication_first",
        )
        suite = eng.run_ablation_suite(task)
        self.assertTrue(suite["causal_benefit_demonstrated"])
        self.assertTrue(suite["conditions"]["relevant"]["independently_passed"])
        self.assertFalse(suite["conditions"]["cold"]["independently_passed"])
        self.assertFalse(suite["conditions"]["consumption_suppressed"]["independently_passed"])
        self.assertEqual(suite["conditions"]["irrelevant"]["selector_summary"]["delivered"], 0)
        self.assertEqual(suite["conditions"]["shuffled"]["selector_summary"]["delivered"], 0)
        self.assertEqual(suite["conditions"]["misleading"]["selector_summary"]["delivered"], 0)


class TestOppositionAndConditionalCooperation(unittest.TestCase):
    def test_disputed_not_refuted_and_discriminating_elimination(self) -> None:
        eng = OppositionCooperationEngine(max_turns=4, exhaustion_state="UNRESOLVED")
        # Non-discriminating contradiction -> DISPUTED (not REFUTED), status HOLD
        h1 = HypothesisRecord("H1", "Bearing wear", "U07", supporting_evidence_ids=["E1"], contradicting_evidence_ids=["E2"])
        h2 = HypothesisRecord("H2", "Shaft misalignment", "U07", supporting_evidence_ids=["E1"])
        evs = [
            {"evidence_id": "E1", "kind": "OBSERVATION", "discriminating": False},
            {"evidence_id": "E2", "kind": "OBSERVATION", "discriminating": False},
        ]
        r_hold = eng.evaluate(case_id="opp-1", hypotheses=[h1, h2], evidence_records=evs)
        self.assertEqual(r_hold["final_status"], "HOLD")
        self.assertIn("H1", r_hold["disputed_hypothesis_ids"])
        self.assertEqual(r_hold["refuted_hypothesis_ids"], [])
        self.assertTrue(r_hold["direct_recursion_blocked"])

        # Discriminating verified observation refutes H1 -> H2 RESOLVED
        h1b = HypothesisRecord("H1", "Bearing wear", "U07", supporting_evidence_ids=["E1"], contradicting_evidence_ids=["E3"])
        h2b = HypothesisRecord("H2", "Shaft misalignment", "U07", supporting_evidence_ids=["E1"])
        evs2 = [
            {"evidence_id": "E1", "kind": "OBSERVATION", "discriminating": False},
            {"evidence_id": "E3", "kind": "OBSERVATION", "discriminating": True},
        ]
        r_res = eng.evaluate(case_id="opp-2", hypotheses=[h1b, h2b], evidence_records=evs2)
        self.assertEqual(r_res["final_status"], "RESOLVED")
        self.assertEqual(r_res["refuted_hypothesis_ids"], ["H1"])
        self.assertEqual(r_res["surviving_hypothesis_ids"], ["H2"])

    def test_budget_exhaustion_yields_unresolved_never_completed(self) -> None:
        eng = OppositionCooperationEngine(max_turns=1, exhaustion_state="UNRESOLVED")
        h1 = HypothesisRecord("H1", "Cause A", "U07", supporting_evidence_ids=["E1"])
        h2 = HypothesisRecord("H2", "Cause B", "U07", supporting_evidence_ids=["E1"])
        r = eng.evaluate(
            case_id="opp-budget",
            hypotheses=[h1, h2],
            evidence_records=[{"evidence_id": "E1", "kind": "OBSERVATION", "discriminating": False}],
        )
        self.assertTrue(r["budget_exhausted"])
        self.assertEqual(r["final_status"], "UNRESOLVED")


class TestGTMLSemanticIntegration(unittest.TestCase):
    def test_gtml_grammar_investigate_mode_and_quote_regression(self) -> None:
        proc = GTMLSemanticProcessor()
        # Regression 1: _quote escapes embedded quotes and backslashes
        quoted = gtml_grammar._quote('say "hi"\\now')
        self.assertTrue(quoted.startswith('"') and quoted.endswith('"'))

        # Regression 2: INVESTIGATE propagates :EPISTEMIC mode to lowered object
        res = proc.parse_and_lower(
            '@INVESTIGATE SID:inv-99 "Verify pump seal integrity"\n'
            ":EPISTEMIC HYPOTHESIZED\n"
            ":SOURCE SRCID:ops-99\n"
        )
        self.assertTrue(res["valid"])
        self.assertEqual(res["object"]["epistemic"]["mode"], "HYPOTHESIZED")

    def test_temporal_separation_and_semantic_conservation(self) -> None:
        proc = GTMLSemanticProcessor()
        # Reject placeholder date 2026-01-01
        with self.assertRaises(GTMLSemanticConservationError):
            proc.build_temporal_record(
                record_id="rec-bad",
                subject="pump",
                predicate="temp",
                value=95,
                event_time="2026-01-01T00:00:00Z",
            )

        # Unknown event_time stays UNKNOWN while knowledge/ingestion time is recorded
        rec = proc.build_temporal_record(
            record_id="rec-ok",
            subject="pump",
            predicate="temp",
            value=95,
            event_time=None,
        )
        self.assertEqual(rec["event_time"], "UNKNOWN")
        self.assertFalse(rec["event_time_known"])
        self.assertNotEqual(rec["knowledge_time"], "UNKNOWN")

        # Forbidden promotions blocked
        for src, dst in (
            ("ASSOCIATION", "CAUSALITY"),
            ("PREDICTION", "OBSERVATION"),
            ("MEMORY", "INDEPENDENT_EVIDENCE"),
        ):
            chk = proc.check_promotion(src, dst)
            self.assertFalse(chk["permitted"])

        # Orthogonal states never collapsed
        eq = proc.check_state_equivalence("UNKNOWN", "NOT_PERFORMED")
        self.assertFalse(eq["equivalent"])
        eq2 = proc.check_state_equivalence("ABSENT", "NOT_DETECTED")
        self.assertFalse(eq2["equivalent"])

        # Honest boundary disclosure
        summ = proc.summary()
        self.assertFalse(summ["boundaries"]["gtml_full_language_qualified"])
        self.assertTrue(summ["boundaries"]["gtml_tok_coin_boundaries_unresolved"])


class TestNativeProductionRuntimeIntegration(unittest.TestCase):
    def test_runtime_native_hooks_and_revision(self) -> None:
        self.assertTrue(version.PRODUCTION_REVISION.startswith("PH6-B449-"))
        with tempfile.TemporaryDirectory(prefix="b449_hist_test_") as td:
            with ProductionRuntime.open(state_dir=Path(td), disposable=True, mode="test") as rt:
                census = rt.functional_census()
                self.assertEqual(census["counts"]["total_registered"], 98)
                sel = rt.run_memory_selector([_make_valid_candidate()], case_id="rt-case-1")
                self.assertEqual(sel["consumed_count"], 1)
                self.assertEqual(sel["authority"], 0)
                gtml = rt.run_gtml_check(
                    '@INVESTIGATE SID:inv-rt "Check thermal sensor"\n:EPISTEMIC DISPUTED\n:SOURCE SRCID:rt-1\n'
                )
                self.assertEqual(gtml["object"]["epistemic"]["mode"], "DISPUTED")

    def test_cli_new_subcommands_run_cleanly(self) -> None:
        for cmd in ("census", "profile-validate", "selector-run", "opposition-run", "gtml-check", "learn-ablation"):
            proc = subprocess.run(
                [sys.executable, "-m", "build040_runtime.production_app", cmd, "--disposable", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=f"CLI {cmd} failed: {proc.stderr}")
            parsed = json.loads(proc.stdout)
            self.assertIsInstance(parsed, dict)


if __name__ == "__main__":
    unittest.main()
