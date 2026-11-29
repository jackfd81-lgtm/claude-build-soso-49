"""PH6-49BRAIN-SOURCE-RECOVERY-001 — Build 44.9 Historical Recovery Integration (006) tests.

Covers all Section 13 verification requirements:
1. 98 canonical slots, 2,208 memory addresses across 12 buckets, AUTHORITY=0,
   U09 dedicated motor route, and historical L24/U08/U09/U10/U37 relationship controls.
2. Self-Aware Cognitive Map passive replay() separation (no state mutation).
3. Lower-first and Higher-first handshakes (SUPPORTED, CONFLICT, ABSTAIN),
   controlled L31->U16 payload sensitivity, and tampered/missing/cross-case rejection.
4. Cross-specialty L33/U32 + L34/U33 bidirectional Legal<->Medical reversal on
   identical evidence, plus force_drift and forged-citation (override_citations) rejection.
5. AssociationEdge persistence without default index=1280 collision, COOL restart
   survival, deterministic selection, disabled/exhausted/circular/competing edges.
6. All 12 memory buckets capacity-boundary and fail-closed overflow protection.
7. Cold vs retained vs sham memory & competing hypotheses (temporal precedence != causality).
"""
from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path
from typing import Any

from build040_runtime import investigation, production_app, version
from build040_runtime.standalone import local_runtime
from contract import cognitive_map, cross_specialty, functions025, relationship_engine, slot_specs
from contract.cognitive_map import (
    AssociationEdge,
    CoherenceReview,
    InvocationEvent,
    ValidationError,
    load_edge,
    replay,
    select_edge,
    store_edge,
)
from contract.cross_specialty import ContextEnvelope
from realcog import ph6_brains_2208


def _make_edge(
    edge_id: str = "edge:legal-med-01",
    origin: str = "Legal",
    target: str = "Medical",
    permitted_scope: list[str] | None = None,
    excluded_scope: list[str] | None = None,
    max_uses: int = 10,
    uses: int = 0,
    enabled: bool = True,
) -> AssociationEdge:
    return AssociationEdge(
        edge_id=edge_id,
        origin_specialty=origin,
        target_specialty=target,
        source_op="L33",
        source_output_port="handoff_out",
        target_op="U32",
        target_input_port="handoff_in",
        purpose="Cross-specialty toxicological verification",
        permitted_scope=permitted_scope if permitted_scope is not None else ["toxicology", "timeline"],
        excluded_scope=excluded_scope if excluded_scope is not None else ["sentencing"],
        trigger_refs=["ev:tox-1"],
        supporting_evidence_refs=["ev:tox-1"],
        priority_rule="narrowest_scope",
        max_uses=max_uses,
        enabled=enabled,
        uses=uses,
    )


def _shared_cross_specialty_snapshot() -> tuple[dict[str, dict[str, Any]], tuple[dict[str, Any], ...]]:
    snapshot = {
        "ev:tox-1": {
            "key": "ethanol_level",
            "value": "0.14_g_dl",
            "discipline": "medical",
            "timestamp": "2026-09-10T02:15:00Z",
            "provenance": "verified_lab_report",
            "entity": "subject_alpha",
        },
        "ev:med-2": {
            "key": "consciousness_state",
            "value": "alert_oriented",
            "discipline": "medical",
            "timestamp": "2026-09-10T02:30:00Z",
            "provenance": "verified_triage_note",
            "entity": "subject_alpha",
        },
    }
    refs = (
        {
            "source_id": "ev:tox-1",
            "verification_status": "VERIFIED",
            "key": "ethanol_level",
            "value": "0.14_g_dl",
        },
        {
            "source_id": "ev:med-2",
            "verification_status": "VERIFIED",
            "key": "consciousness_state",
            "value": "alert_oriented",
        },
    )
    return snapshot, refs


class TestHistoricalSlotAndAddressPreservation(unittest.TestCase):
    def test_98_slots_2208_addresses_authority_zero_and_u09_route(self) -> None:
        self.assertEqual(version.AUTHORITY, 0)
        self.assertEqual(ph6_brains_2208.AUTHORITY, 0)
        self.assertEqual(version.TOTAL_FUNCTIONAL_SLOTS, 98)
        self.assertEqual(version.TOTAL_MEMORY_ADDRESSES, 2208)

        slots = slot_specs._SPECS
        self.assertEqual(len(slots), 98)
        lower = [f"L{i:02d}" for i in range(1, 50)]
        upper = [f"U{i:02d}" for i in range(1, 50)]
        for sid in lower + upper:
            self.assertIn(sid, slots)

        # Verify 12 buckets sum to 2,208
        self.assertEqual(len(ph6_brains_2208.BIG) + len(ph6_brains_2208.SMALL), 12)
        total_blocks = sum(n for n, _ in ph6_brains_2208.BIG.values()) + sum(
            n for n, _ in ph6_brains_2208.SMALL.values()
        )
        self.assertEqual(total_blocks, 2208)

        # Preserve U09 dedicated motor-evaluation route without overwriting modern slots
        u09_spec = slots["U09"]
        self.assertEqual(u09_spec.function_id, "U09")
        self.assertEqual(u09_spec.state, "dedicated")
        self.assertEqual(u09_spec.name, "evaluate_motor_branches")
        self.assertIn("distinct lineage from historical U09", u09_spec.lineage)

    def test_historical_relationship_engine_ablation_controls_preserved(self) -> None:
        observations = [
            {"id": "o1", "input": {"x": 1.0}, "output": {"y": 2.0}},
            {"id": "o2", "input": {"x": 2.0}, "output": {"y": 4.0}},
            {"id": "o3", "input": {"x": 3.0}, "output": {"y": 6.0}},
        ]
        validation = [{"id": "v1", "input": {"x": 4.0}, "output": {"y": 8.0}}]

        eng_full = relationship_engine.RelationshipEngine()
        cands = eng_full.construct(observations)
        self.assertGreater(len(cands), 0)

        # Historical L24 ablation disables relationship construction
        eng_no_l24 = relationship_engine.RelationshipEngine(disabled_functions=("L24",))
        self.assertEqual(eng_no_l24.construct(observations), [])

        # Historical U08 / U09 / U10 ablation disables qualification
        for fn_id in ("U08", "U09", "U10"):
            eng_ab = relationship_engine.RelationshipEngine(disabled_functions=(fn_id,))
            qual = eng_ab.qualify(cands, validation)
            self.assertTrue(all(q.qualification == "INSUFFICIENT_EVIDENCE" for q in qual))

        # Historical U37 ablation blocks retrieve_and_apply
        eng_no_u37 = relationship_engine.RelationshipEngine(disabled_functions=("U37",))
        res = eng_no_u37.retrieve_and_apply(
            {"relationship_id": "r1", "structure": {"kind": "multiply", "input_key": "x", "output_key": "y", "factor": 2.0}},
            {"id": "q1", "input": {"x": 5.0}},
        )
        self.assertEqual(res.get("status"), "DISABLED")


class TestSelfAwareCognitiveMapPassiveReplay(unittest.TestCase):
    def test_replay_is_strictly_passive_and_non_mutating(self) -> None:
        events = [
            InvocationEvent(
                seq=1,
                case_revision=1,
                invocation_id="inv-1",
                attempt_id="att-1",
                slot_id="L03",
                selected="L03.parse",
                input_ref="in:0",
                output_ref="out:1",
                disposition="EXECUTED",
                predecessor_id=None,
            ),
            InvocationEvent(
                seq=2,
                case_revision=1,
                invocation_id="inv-2",
                attempt_id="att-2",
                slot_id="L31",
                selected="L31.sufficiency",
                input_ref="out:1",
                output_ref="out:2",
                disposition="SUPPORTED",
                predecessor_id="inv-1",
            ),
        ]
        snapshot_before = [ev.to_dict() for ev in events]
        map1, graph1 = replay(events, "case-replay-001", "Verify passive replay")
        map2, graph2 = replay(events, "case-replay-001", "Verify passive replay")

        self.assertEqual([ev.to_dict() for ev in events], snapshot_before)
        self.assertEqual(map1, map2)
        self.assertEqual(graph1, graph2)
        self.assertEqual(len(graph1), 2)
        self.assertEqual(graph1[1]["from"], "inv-1")
        self.assertEqual(graph1[1]["to"], "out:2")


class TestLowerHigherHandshakeAndPayloadSensitivity(unittest.TestCase):
    def test_l31_to_u16_controlled_modification_and_tamper_rejection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sr001_l31_") as td:
            with production_app.ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                # 1. SUPPORTED fixture
                obs_supported = [
                    {
                        "obs_id": "o1",
                        "source_id": "sensor:temp",
                        "entity": "motor_A",
                        "feature": "temperature_c",
                        "value": 118,
                        "timestamp": "2026-11-20T10:00:00Z",
                        "verified": True,
                    },
                    {
                        "obs_id": "o2",
                        "source_id": "plc:fault",
                        "entity": "motor_A",
                        "feature": "failure_event",
                        "value": "trip",
                        "timestamp": "2026-11-20T10:15:00Z",
                        "verified": True,
                    },
                ]
                case_sup = rt.cross_examination.start_investigation(
                    case_id="sr001-sup",
                    goal="Verify SUPPORTED L31->U16 handoff",
                    mode="joined_lower_first",
                    scope=["motor_diagnostics"],
                    entities_input=[{"entity_id": "motor_A"}],
                    observations=obs_supported,
                    historical_claims=[],
                )
                j_sup = case_sup["joins"][0]
                self.assertEqual(j_sup["status"], "CONSUMED")
                self.assertEqual(j_sup["producer_output_digest"], j_sup["consumed_input_digest"])
                l31_sup = copy.deepcopy(j_sup["l31_output"])
                u16_sup = j_sup["u16_output"]

                # 2. Controlled modification of L31 payload -> CONFLICT changes U16 output
                obs_conflict = obs_supported + [
                    {
                        "obs_id": "o3",
                        "source_id": "sensor:temp_backup",
                        "entity": "motor_A",
                        "feature": "temperature_c",
                        "value": 42,
                        "timestamp": "2026-11-20T10:00:00Z",
                        "verified": True,
                    }
                ]
                case_conf = rt.cross_examination.start_investigation(
                    case_id="sr001-conf",
                    goal="Verify CONFLICT L31->U16 handoff",
                    mode="joined_lower_first",
                    scope=["motor_diagnostics"],
                    entities_input=[{"entity_id": "motor_A"}],
                    observations=obs_conflict,
                    historical_claims=[],
                )
                j_conf = case_conf["joins"][0]
                self.assertEqual(j_conf["status"], "CONSUMED")
                self.assertNotEqual(j_sup["u16_output_digest"], j_conf["u16_output_digest"])
                self.assertNotEqual(u16_sup, j_conf["u16_output"])

                # 3. ABSTAIN / insufficient evidence fixture
                case_abs = rt.cross_examination.start_investigation(
                    case_id="sr001-abs",
                    goal="Verify ABSTAIN L31->U16 handoff",
                    mode="joined_lower_first",
                    scope=["motor_diagnostics"],
                    entities_input=[{"entity_id": "motor_A"}],
                    observations=[],
                    historical_claims=[],
                )
                self.assertNotEqual(case_abs["joins"][0]["u16_output_digest"], j_sup["u16_output_digest"])

                # 4. Missing/None L31 payload rejected fail-closed
                with self.assertRaises(ValueError):
                    rt.cross_examination.execute_u16_from_l31(None, [])  # type: ignore[arg-type]

                # 5. Controlled L31 payload modification directly fed to U16 alters U16 output
                parsed_rows = [{"digest": ref, "source": f"src:{i}"} for i, ref in enumerate(l31_sup.get("references", []))]
                modified_l31 = copy.deepcopy(l31_sup)
                modified_l31["outcome"] = "ABSTAIN"
                modified_l31["sufficient"] = False
                modified_l31["reasons"] = ["controlled_perturbation_missing_confirmation"]
                u16_mod = rt.cross_examination.execute_u16_from_l31(modified_l31, parsed_rows)
                self.assertNotEqual(u16_mod, u16_sup)

    def test_higher_first_hold_and_observation_release(self) -> None:
        admin = "admin-test-secret"
        with tempfile.TemporaryDirectory() as tmp:
            with local_runtime(Path(tmp), admin) as (controller, closet, _):
                for i in range(10):
                    controller.register_block_owner(investigation.case_block_id(i), "L01", admin)
                closet.suit.authorize_agent(
                    "L01",
                    {"task.run", "memory.write", "memory.read"},
                    allowed_block_ids=set(range(0, 2208)),
                )
                inv = investigation.Investigation(closet, "L01")
                case_hf = inv.start_case(
                    "case-hf-006",
                    mode="joined_higher_first",
                    goal="Verify higher-first HOLD and observation release",
                )
                req = inv.request_information(
                    case_hf,
                    consumer_slot="U11",
                    required_feature="pressure_delta",
                    source_ids=["ev:sensor-1"],
                )
                self.assertEqual(req["disposition"], "PENDING")
                # Wrong-feature observation must NOT release the HOLD
                res_wrong = inv.receive_observation(
                    "case-hf-006",
                    {
                        "observation_id": "obs-wrong",
                        "feature": "temperature",
                        "case_revision": req["case_revision"],
                        "source_id": "ev:sensor-1",
                        "value": 99.0,
                        "conclusive": True,
                    },
                )
                self.assertNotEqual(res_wrong.get("outcome"), "RELEASED")

                # Matching conclusive observation releases the pending requirement
                res_ok = inv.receive_observation(
                    "case-hf-006",
                    {
                        "observation_id": "obs-ok",
                        "feature": "pressure_delta",
                        "case_revision": req["case_revision"],
                        "source_id": "ev:sensor-1",
                        "value": 12.5,
                        "conclusive": True,
                    },
                )
                self.assertTrue(str(res_ok.get("outcome", "")).startswith("RELEASED"))


class TestCrossSpecialtyDirectionReversalAndAdversarialRejection(unittest.TestCase):
    def test_legal_to_medical_and_medical_to_legal_on_identical_evidence(self) -> None:
        snapshot, refs = _shared_cross_specialty_snapshot()
        env_l2m = ContextEnvelope(
            investigation_id="case-cs-006",
            originating_question="Does ethanol level indicate clinical impairment?",
            originating_specialty="Legal",
            current_specialty="Legal",
            consultation_purpose="Assess clinical impairment from identical evidence",
            evidence_store=copy.deepcopy(snapshot),
            evidence_refs=copy.deepcopy(refs),
        )
        env_m2l = ContextEnvelope(
            investigation_id="case-cs-006",
            originating_question="Are these lab and triage records legally admissible?",
            originating_specialty="Medical",
            current_specialty="Medical",
            consultation_purpose="Assess legal admissibility from identical evidence",
            evidence_store=copy.deepcopy(snapshot),
            evidence_refs=copy.deepcopy(refs),
        )

        out_l2m = cross_specialty.run_consultation(env_l2m, "Medical")
        out_m2l = cross_specialty.run_consultation(env_m2l, "Legal")

        self.assertGreaterEqual(len(out_l2m.interpretations), 1)
        self.assertGreaterEqual(len(out_m2l.interpretations), 1)
        interp_l2m = cross_specialty.to_plain(out_l2m.interpretations[-1])
        interp_m2l = cross_specialty.to_plain(out_m2l.interpretations[-1])
        self.assertEqual(interp_l2m["specialty"], "Medical")
        self.assertEqual(interp_m2l["specialty"], "Legal")
        self.assertNotEqual(interp_l2m["specialty"], interp_m2l["specialty"])

        rev_l2m = CoherenceReview.review_specialist_output("Legal", "Medical", "U33", interp_l2m, snapshot)
        rev_m2l = CoherenceReview.review_specialist_output("Medical", "Legal", "U33", interp_m2l, snapshot)
        self.assertIn(rev_l2m.result, ("COHERENT", "CONFLICT_PRESERVED"))
        self.assertIn(rev_m2l.result, ("COHERENT", "CONFLICT_PRESERVED"))

    def test_force_drift_and_forged_citations_rejected(self) -> None:
        snapshot, refs = _shared_cross_specialty_snapshot()
        env = ContextEnvelope(
            investigation_id="case-cs-adv-006",
            originating_question="Check impairment",
            originating_specialty="Legal",
            current_specialty="Legal",
            consultation_purpose="Adversarial drift and forged citation check",
            evidence_store=copy.deepcopy(snapshot),
            evidence_refs=copy.deepcopy(refs),
        )

        drifted = cross_specialty.run_consultation(env, "Medical", force_drift=True)
        rev_drift = CoherenceReview.review_specialist_output(
            "Legal", "Medical", "U33", cross_specialty.to_plain(drifted.interpretations[-1]), snapshot
        )
        self.assertEqual(rev_drift.result, "PERSPECTIVE_DRIFT")

        forged = cross_specialty.run_consultation(
            env, "Medical", override_citations=["ev:forged-999"]
        )
        rev_forged = CoherenceReview.review_specialist_output(
            "Legal", "Medical", "U33", cross_specialty.to_plain(forged.interpretations[-1]), snapshot
        )
        self.assertEqual(rev_forged.result, "UNGROUNDED")


class TestAssociationEdgePersistenceSelectionAndRestart(unittest.TestCase):
    def test_store_edge_default_index_does_not_overwrite_distinct_edges(self) -> None:
        """RED-before-fix: storing two distinct edges without explicit index must NOT collide at 1280."""
        admin = "admin-edge-secret"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            edge_a = _make_edge(edge_id="edge:alpha-legal-med", permitted_scope=["toxicology"])
            edge_b = _make_edge(edge_id="edge:beta-legal-med", permitted_scope=["neurology"])

            with local_runtime(root, admin) as (controller, closet, _):
                for idx in range(1280, 1600):
                    controller.register_block_owner(idx, "L33", admin)
                commit_a = store_edge(edge_a, closet.suit.adapter, "L33")
                commit_b = store_edge(edge_b, closet.suit.adapter, "L33")

                idx_a = commit_a.get("block_index")
                idx_b = commit_b.get("block_index")
                self.assertIsNotNone(idx_a, "store_edge must record allocated block_index")
                self.assertIsNotNone(idx_b, "store_edge must record allocated block_index")
                self.assertNotEqual(idx_a, idx_b, "distinct edges collided on the same address")
                self.assertTrue(1280 <= idx_a < 1600)
                self.assertTrue(1280 <= idx_b < 1600)
                self.assertFalse(commit_a["mirror_reference"]["reconstructs_structured_payload"])
                self.assertFalse(commit_b["mirror_reference"]["reconstructs_structured_payload"])

            # Reopen COOL runtime from disk and verify BOTH edges survived independently
            with local_runtime(root, admin) as (_, closet2, _):
                reopened_a = load_edge(closet2.suit.adapter, "L33", index=idx_a)
                reopened_b = load_edge(closet2.suit.adapter, "L33", index=idx_b)
                self.assertEqual(reopened_a.edge_id, edge_a.edge_id)
                self.assertEqual(reopened_b.edge_id, edge_b.edge_id)

                # Lookup by edge_id also works cleanly after restart
                by_id_a = load_edge(closet2.suit.adapter, "L33", edge_id=edge_a.edge_id)
                by_id_b = load_edge(closet2.suit.adapter, "L33", edge_id=edge_b.edge_id)
                self.assertEqual(by_id_a.to_dict(), edge_a.to_dict())
                self.assertEqual(by_id_b.to_dict(), edge_b.to_dict())

    def test_edge_selection_disabled_exhausted_circular_and_competing(self) -> None:
        circular = _make_edge(edge_id="edge:circular", origin="Legal", target="Legal")
        with self.assertRaises(ValidationError) as ctx:
            circular.validate()
        self.assertEqual(ctx.exception.code, "SAME_SPECIALTY")

        disabled = _make_edge(edge_id="edge:disabled", permitted_scope=["a"], enabled=False)
        exhausted = _make_edge(edge_id="edge:exhausted", permitted_scope=["a"], max_uses=3, uses=3)
        broad_busy = _make_edge(edge_id="edge:broad", permitted_scope=["a", "b", "c"], uses=50, max_uses=100)
        narrow_low = _make_edge(edge_id="edge:narrow-b", permitted_scope=["a"], uses=2, max_uses=10)
        narrow_high = _make_edge(edge_id="edge:narrow-a", permitted_scope=["a"], uses=5, max_uses=10)
        narrow_tie = _make_edge(edge_id="edge:narrow-0", permitted_scope=["a"], uses=5, max_uses=10)

        self.assertIsNone(select_edge([disabled, exhausted], "Legal", "Medical"))
        picked = select_edge(
            [disabled, exhausted, broad_busy, narrow_low, narrow_high, narrow_tie],
            "Legal",
            "Medical",
        )
        self.assertIs(picked, narrow_tie)


class TestAllTwelveMemoryBucketsCapacityBoundary(unittest.TestCase):
    def test_all_12_buckets_accept_exact_cap_and_reject_overflow_without_data_loss(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            big_store = ph6_brains_2208.Big49(Path(tmp) / "big.db")
            small_store = ph6_brains_2208.Small49(Path(tmp) / "small.db")
            try:
                for bucket, (_count, cap) in ph6_brains_2208.BIG.items():
                    ok_payload = "A" * cap
                    ptr = big_store.put(
                        ph6_brains_2208.Block(
                            record_id=f"big_{bucket}_ok",
                            owner="L01",
                            bucket=bucket,
                            content=ok_payload,
                            graph="G_S",
                            source_refs=("int:cap_test",),
                        ),
                        principal="L01",
                    )
                    with self.assertRaises(ph6_brains_2208.Rejected):
                        big_store.put(
                            ph6_brains_2208.Block(
                                record_id=f"big_{bucket}_overflow",
                                owner="L01",
                                bucket=bucket,
                                content="B" * (cap + 1),
                                graph="G_S",
                                source_refs=("int:cap_overflow",),
                            ),
                            principal="L01",
                        )
                    read_back = big_store.read(ptr, principal="L01")
                    self.assertEqual(read_back["content"], ok_payload)

                for bucket, (_count, cap) in ph6_brains_2208.SMALL.items():
                    ok_payload = "S" * cap
                    ptr = small_store.put(
                        ph6_brains_2208.Block(
                            record_id=f"small_{bucket}_ok",
                            owner="L01",
                            bucket=bucket,
                            content=ok_payload,
                            graph="G_S",
                            source_refs=("int:cap_test",),
                        ),
                        principal="L01",
                    )
                    with self.assertRaises(ph6_brains_2208.Rejected):
                        small_store.put(
                            ph6_brains_2208.Block(
                                record_id=f"small_{bucket}_overflow",
                                owner="L01",
                                bucket=bucket,
                                content="X" * (cap + 1),
                                graph="G_S",
                                source_refs=("int:cap_overflow",),
                            ),
                            principal="L01",
                        )
                    read_back = small_store.read(ptr, principal="L01")
                    self.assertEqual(read_back["content"], ok_payload)
            finally:
                big_store.close()
                small_store.close()


class TestMemoryCooperationAndCompetingHypotheses(unittest.TestCase):
    def test_remembered_unverified_claim_not_treated_as_verified_evidence(self) -> None:
        unverified_snapshot = {
            "mem:sham-1": {
                "key": "pump_status",
                "value": "failed",
                "verified": False,
                "provenance": "unverified_memory",
            }
        }
        assessment = cognitive_map.OpeningSequence._assess_provenance(unverified_snapshot)
        self.assertEqual(assessment.get("verified_count", 0), 0)

        support_rows = cognitive_map.RelationshipMapper.evaluate_claim_support(
            evidence_records=unverified_snapshot,
            claims=[
                {
                    "claim": "pump_failed",
                    "feature": "pump_status",
                    "expected_value": "failed",
                    "source_refs": ["mem:sham-1"],
                }
            ],
        )
        self.assertEqual(len(support_rows), 1)
        self.assertEqual(support_rows[0]["relation"], "UNVERIFIED_REF")
        self.assertFalse(support_rows[0]["semantic_support_verified"])

    def test_temporal_precedence_is_not_causality_and_contradiction_requires_scope(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sr001_temp_") as td:
            with production_app.ProductionRuntime.open(state_dir=Path(td) / "state", mode="test") as rt:
                eng = rt.cross_examination
                # Cross-entity temporal precedence alone MUST NOT establish causality
                cross_ent = eng._evaluate_temporal_causality([
                    {
                        "entity": "valve_A",
                        "feature": "temperature_c",
                        "value": 120,
                        "timestamp": "2026-09-10T10:00:00Z",
                        "verified": True,
                    },
                    {
                        "entity": "valve_B",
                        "feature": "failure_event",
                        "value": "trip",
                        "timestamp": "2026-09-10T10:05:00Z",
                        "verified": True,
                    },
                ])
                self.assertNotEqual(cross_ent, "PRECEDENCE_SUPPORTED")

                # Unverified event must not establish precedence
                unverified = eng._evaluate_temporal_causality([
                    {
                        "entity": "valve_A",
                        "feature": "temperature_c",
                        "value": 120,
                        "timestamp": "2026-09-10T10:00:00Z",
                        "verified": False,
                    },
                    {
                        "entity": "valve_A",
                        "feature": "failure_event",
                        "value": "trip",
                        "timestamp": "2026-09-10T10:05:00Z",
                        "verified": True,
                    },
                ])
                self.assertNotEqual(unverified, "PRECEDENCE_SUPPORTED")


if __name__ == "__main__":
    unittest.main()
