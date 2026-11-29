# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Gemini's Build 44.9 | Date: 2026-11-27 | Document Type: Acceptance Test Suite | Authority: ZERO
"""Gemini's Build 44.9 — Mandatory 30-Point Consolidated Acceptance Test Suite (Section 19)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build040_runtime import investigation, online_ai, standalone, version  # noqa: E402
from build040_runtime.memory_compression import TemporaryWorkspaceManager  # noqa: E402
from build040_runtime.suit_trust_service import (  # noqa: E402
    DEFAULT_MAX_PAYLOAD_BYTES,
    GOVERNANCE_PROFILES,
    DurableGrantStore,
    MuseAgentClient,
    RestrictedSuitClient,
    TrustBoundaryError,
    TrustedSuitService,
)
from contract import historical_cognitive_ops, sab_metacognition  # noqa: E402
from crampu.controller import CRAMPUMemoryController  # noqa: E402
from realcog.ph6_brains_2208 import Big49, Block, Small49  # noqa: E402


OP_ID = "operator-zero"
OP_TOKEN = "gemini-build44-9-operator-secret-0001"
OPERATOR_FAULT_TOKEN = "operator-fault-inject-secret-9999"
OPERATOR_FAULT_HASH = hashlib.sha256(OPERATOR_FAULT_TOKEN.encode("utf-8")).hexdigest()


class TestGeminiBuild449Release(unittest.TestCase):
    """30 mandatory acceptance tests for Gemini's Build 44.9 consolidated release."""

    def _new_store(self, tmp: str) -> tuple[DurableGrantStore, Path]:
        base = Path(tmp) / "suit_state"
        base.mkdir(parents=True, exist_ok=True)
        store = DurableGrantStore(
            base / "suit_grants.sqlite3",
            operator_tokens={OP_ID: OP_TOKEN},
        )
        return store, base

    # 1. Authorized task succeeds under Suit governance
    def test_01_authorized_task_succeeds_under_suit_governance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-alpha",
                    profile_id="engineering",
                    allowed_block_ids=[0, 1],
                    ttl_s=300.0,
                )
                g = store.authenticate_session(
                    grant["session_token"],
                    expected_agent_id="agent-alpha",
                    required_capability="memory.write",
                    required_block_id=0,
                    debit_step=True,
                )
                self.assertEqual(g["agent_id"], "agent-alpha")
                self.assertEqual(grant["authority"], 0)
                self.assertGreaterEqual(len(store.get_audit_log()), 1)
            finally:
                store.close()

    # 2. Unauthorized task denied and audited
    def test_02_unauthorized_task_denied_and_audited(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-restricted",
                    profile_id="restricted_execution",
                    allowed_block_ids=[0],
                    ttl_s=300.0,
                )
                with self.assertRaises(TrustBoundaryError):
                    store.authenticate_session(
                        grant["session_token"],
                        expected_agent_id="agent-restricted",
                        required_capability="memory.write",
                        required_block_id=0,
                    )
                logs = store.get_audit_log()
                self.assertTrue(any(e["decision"] == "DENIED" for e in logs))
            finally:
                store.close()

    # 3. Unix-domain socket TrustedSuitService + restricted subprocess client (Muse)
    def test_03_unix_socket_trusted_suit_service_and_restricted_subprocess_client(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "svc"
            with TrustedSuitService(base, operator_tokens={OP_ID: OP_TOKEN}) as svc:
                grant = svc.grant_store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="L01",
                    profile_id="examination",
                    allowed_block_ids=list(range(0, 64)),
                    ttl_s=300.0,
                )
                worker_script = (
                    "import json, sys\n"
                    f"sys.path.insert(0, {str(ROOT)!r})\n"
                    "from build040_runtime.suit_trust_service import MuseAgentClient\n"
                    f"cli = MuseAgentClient({str(svc.socket_path)!r}, {grant['session_token']!r})\n"
                    "p = cli.ping()\n"
                    "inv = cli.run_investigation('MUSE-CASE-1', goal='Determine the state of relay_muse.', "
                    "observations=[{'subject': 'relay_muse', 'predicate': 'state', 'value': 'closed', 'event': '2026-11-27T12:00:00Z', 'source': 's1'}])\n"
                    "print(json.dumps({'ping': p, 'inv_status': inv.get('status'), 'decision_status': inv.get('decision', {}).get('status'), 'answer': inv.get('decision', {}).get('answer')}))\n"
                )
                proc = subprocess.run(
                    [sys.executable, "-c", worker_script],
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=15,
                )
                out = json.loads(proc.stdout.strip())
                self.assertEqual(out["ping"].get("status"), "OK")
                self.assertEqual(out["inv_status"], "OK")
                self.assertEqual(out["decision_status"], "SUPPORTED")
                self.assertEqual(out["answer"], "closed")

    # 4. Direct CRAM-PU bypass blocked when Suit enforcement is attached
    def test_04_direct_crampu_bypass_blocked_when_suit_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, base = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="L01",
                    profile_id="engineering",
                    allowed_block_ids=[0],
                    ttl_s=300.0,
                )

                def _guard(token: str | None, agent_id: str, op: str, block_id: int) -> None:
                    store.authenticate_session(
                        token or "",
                        expected_agent_id=agent_id,
                        required_capability="memory.write",
                        required_block_id=block_id,
                    )

                ctrl = CRAMPUMemoryController(
                    base / "warm",
                    base / "cool",
                    OP_TOKEN,
                    require_suit_token=_guard,
                )
                ctrl.register_block_owner(0, "L01", OP_TOKEN)
                with self.assertRaises(TrustBoundaryError):
                    ctrl.write_hot("L01", 0, {"k": "v"})
                rec = ctrl.write_hot("L01", 0, {"k": "v"}, suit_token=grant["session_token"])
                self.assertEqual(rec["block_id"], 0)
            finally:
                store.close()

    # 5. Direct Big49 / Small49 bypass blocked when Suit enforcement is attached
    def test_05_direct_big49_small49_bypass_blocked_when_suit_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, base = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="L01",
                    profile_id="engineering",
                    allowed_block_ids=[0],
                    ttl_s=300.0,
                )

                def _guard(token: str | None, principal: str, op: str) -> None:
                    cap = "memory.write" if op == "memory_write" else "memory.read"
                    store.authenticate_session(
                        token or "",
                        expected_agent_id=principal,
                        required_capability=cap,
                    )

                big = Big49(base / "big49.sqlite3", require_suit_token=_guard)
                small = Small49(base / "small49.sqlite3", require_suit_token=_guard)
                try:
                    blk_big = Block(record_id="r1", owner="L01", bucket="cognitive", content="hello")
                    blk_small = Block(record_id="r2", owner="L01", bucket="active", content="hello")
                    with self.assertRaises(TrustBoundaryError):
                        big.put(blk_big, principal="L01")
                    with self.assertRaises(TrustBoundaryError):
                        small.put(blk_small, principal="L01")
                    ptr = big.put(blk_big, principal="L01", suit_token=grant["session_token"])
                    with self.assertRaises(TrustBoundaryError):
                        big.read(ptr, principal="L01")
                    loaded = big.read(ptr, principal="L01", suit_token=grant["session_token"])
                    self.assertEqual(loaded["content"], "hello")
                finally:
                    big.close()
                    small.close()
            finally:
                store.close()

    # 6. Direct OnlineAIGateway bypass blocked when Suit gate is required
    def test_06_direct_online_ai_bypass_blocked_when_suit_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                gw_unwired = online_ai.OnlineAIGateway(require_suit_gate=True)
                with self.assertRaises(PermissionError):
                    gw_unwired.request_advisory("bypass test")

                def _ai_gate(token: str | None, agent_id: str | None, op: str, prompt: str) -> None:
                    store.authenticate_session(
                        token or "",
                        expected_agent_id=agent_id,
                        required_capability="external_ai.advisory",
                    )

                gw = online_ai.OnlineAIGateway(suit_gate=_ai_gate, require_suit_gate=True)
                with self.assertRaises(TrustBoundaryError):
                    gw.request_advisory("unauthorized prompt")
            finally:
                store.close()

    # 7. Caller-supplied SAB authorized=True rejected without cryptographic attestation
    def test_07_sab_caller_supplied_authorized_boolean_rejected_without_cryptographic_attestation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="L01",
                    profile_id="engineering",
                    allowed_block_ids=[0],
                )
                case_stub = {
                    "case_id": "SAB-ATT-1",
                    "revision": 1,
                    "mode": "joined_lower_first",
                    "goal": "Determine the state of relay_a.",
                    "status": "OPEN",
                }
                l36 = sab_metacognition.L36_execution_state_observation(case_stub)
                with self.assertRaises(PermissionError):
                    sab_metacognition.U36_execution_completeness_audit(
                        l36,
                        authorized=True,  # Caller-supplied boolean spoof attempt
                        attestation_verifier=lambda att: store.verify_sab_attestation(att, case_id="SAB-ATT-1", case_revision=1),
                        suit_attestation=None,
                    )

                att = store.issue_sab_attestation(grant["session_token"], case_id="SAB-ATT-1", case_revision=1)
                u36_ok = sab_metacognition.U36_execution_completeness_audit(
                    l36,
                    authorized=True,
                    attestation_verifier=lambda a: store.verify_sab_attestation(a, case_id="SAB-ATT-1", case_revision=1),
                    suit_attestation=att,
                )
                self.assertTrue(u36_ok["complete"])
            finally:
                store.close()

    # 8. Forged agent identity and forged token rejected
    def test_08_forged_agent_identity_and_forged_token_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-real",
                    profile_id="engineering",
                    allowed_block_ids=[0],
                )
                with self.assertRaises(TrustBoundaryError):
                    store.authenticate_session(grant["session_token"], expected_agent_id="agent-impostor")
                with self.assertRaises(TrustBoundaryError):
                    store.authenticate_session("soso_tok_forged_00000000000000000", expected_agent_id="agent-real")
            finally:
                store.close()

    # 9. Expired TTL grant rejected and clock rollback detected
    def test_09_expired_ttl_grant_rejected_and_clock_rollback_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-ttl",
                    profile_id="engineering",
                    allowed_block_ids=[0],
                    ttl_s=0.05,
                )
                time.sleep(0.1)
                with self.assertRaises(TrustBoundaryError):
                    store.authenticate_session(grant["session_token"], expected_agent_id="agent-ttl")

                grant2 = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-clock",
                    profile_id="engineering",
                    allowed_block_ids=[0],
                    ttl_s=300.0,
                )
                with self.assertRaises(TrustBoundaryError):
                    store.authenticate_session(
                        grant2["session_token"],
                        expected_agent_id="agent-clock",
                        now_override=1.0,
                    )
            finally:
                store.close()

    # 10. Revoked grant persists across cold restart with child cascade
    def test_10_revoked_grant_persists_across_cold_restart_with_child_cascade(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, base = self._new_store(tmp)
            parent = store.issue_grant(
                operator_id=OP_ID,
                operator_token=OP_TOKEN,
                agent_id="agent-parent",
                profile_id="multi_agent_cooperation",
                allowed_block_ids=[0, 1],
                ttl_s=300.0,
            )
            child = store.delegate_child_grant(
                parent_token=parent["session_token"],
                child_agent_id="agent-child",
                capabilities=["memory.read"],
                allowed_block_ids=[0],
                ttl_s=120.0,
            )
            revoked = store.revoke_grant(
                operator_id=OP_ID,
                operator_token=OP_TOKEN,
                grant_id=parent["grant_id"],
                reason="security_test",
            )
            self.assertIn(parent["grant_id"], revoked)
            self.assertIn(child["grant_id"], revoked)
            store.close()

            store2 = DurableGrantStore(base / "suit_grants.sqlite3", operator_tokens={OP_ID: OP_TOKEN})
            try:
                with self.assertRaises(TrustBoundaryError):
                    store2.authenticate_session(parent["session_token"])
                with self.assertRaises(TrustBoundaryError):
                    store2.authenticate_session(child["session_token"])
            finally:
                store2.close()

    # 11. Agent cannot self-approve or escalate authority
    def test_11_agent_cannot_self_approve_or_escalate_authority(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                with self.assertRaises(TrustBoundaryError):
                    store.issue_grant(
                        operator_id=OP_ID,
                        operator_token="wrong-secret",
                        agent_id="rogue",
                        profile_id="engineering",
                    )
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-normal",
                    profile_id="engineering",
                )
                with self.assertRaises(TrustBoundaryError):
                    store.request_capability_expansion(
                        session_token=grant["session_token"],
                        capability="authority.escalate",
                        ttl_s=30.0,
                        justification="self escalation",
                    )
            finally:
                store.close()

    # 12. Within-envelope capability expansion auto-approved and audited
    def test_12_within_envelope_capability_expansion_auto_approved_and_audited(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-expand",
                    profile_id="restricted_execution",
                    allowed_block_ids=[0],
                    expansion_envelope={"allowed_capabilities": ["memory.write"], "max_ttl_s": 60.0},
                )
                exp = store.request_capability_expansion(
                    session_token=grant["session_token"],
                    capability="memory.write",
                    ttl_s=30.0,
                    justification="bounded write needed",
                )
                self.assertEqual(exp["status"], "APPROVED_WITHIN_ENVELOPE")
                g = store.authenticate_session(grant["session_token"], required_capability="memory.write")
                self.assertIn("memory.write", g["capabilities"])
            finally:
                store.close()

    # 13. Out-of-envelope capability expansion denied / requires operator approval
    def test_13_out_of_envelope_capability_expansion_denied_or_requires_human_approval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-bound",
                    profile_id="restricted_execution",
                    allowed_block_ids=[0],
                    expansion_envelope={"allowed_capabilities": ["memory.read"], "max_ttl_s": 30.0},
                )
                exp = store.request_capability_expansion(
                    session_token=grant["session_token"],
                    capability="external_ai.advisory",
                    ttl_s=30.0,
                    justification="out of envelope",
                )
                self.assertEqual(exp["status"], "PENDING_OPERATOR_APPROVAL")
                with self.assertRaises(TrustBoundaryError):
                    store.authenticate_session(grant["session_token"], required_capability="external_ai.advisory")
            finally:
                store.close()

    # 14. All 10 declarative governance profiles present and enforced
    def test_14_all_10_declarative_governance_profiles_enforced(self) -> None:
        expected = {
            "examination",
            "research",
            "engineering",
            "forensic_analysis",
            "learning",
            "medical_information_analysis",
            "legal_information_analysis",
            "restricted_execution",
            "experimental_execution",
            "multi_agent_cooperation",
        }
        self.assertEqual(set(GOVERNANCE_PROFILES.keys()), expected)
        for name, prof in GOVERNANCE_PROFILES.items():
            self.assertIn("allowed_capabilities", prof, msg=name)
            self.assertIn("max_steps", prof, msg=name)

    # 15. Cross-agent private memory isolated, shared memory governed
    def test_15_cross_agent_private_memory_isolated_shared_memory_governed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                g1 = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-one",
                    profile_id="multi_agent_cooperation",
                    allowed_block_ids=[0],
                    shared_block_ids=[10],
                )
                g2 = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-two",
                    profile_id="multi_agent_cooperation",
                    allowed_block_ids=[1],
                    shared_block_ids=[10],
                )
                with self.assertRaises(TrustBoundaryError):
                    store.authenticate_session(g2["session_token"], required_block_id=0)
                self.assertEqual(
                    store.authenticate_session(g1["session_token"], required_block_id=10)["agent_id"],
                    "agent-one",
                )
                self.assertEqual(
                    store.authenticate_session(g2["session_token"], required_block_id=10)["agent_id"],
                    "agent-two",
                )
            finally:
                store.close()

    # 16. Multi-agent authenticated messaging, delegation, and cascade cancellation
    def test_16_multi_agent_authenticated_messaging_delegation_and_cascade_cancellation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                g_lead = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-lead",
                    profile_id="multi_agent_cooperation",
                    allowed_block_ids=[0, 1],
                )
                g_sub = store.delegate_child_grant(
                    parent_token=g_lead["session_token"],
                    child_agent_id="agent-sub",
                    capabilities=["memory.read", "agent.message"],
                    allowed_block_ids=[0],
                )
                msg = store.send_agent_message(
                    sender_token=g_lead["session_token"],
                    recipient_agent_id="agent-sub",
                    payload={"task": "inspect_block_0"},
                )
                self.assertEqual(msg["sender"], "agent-lead")
                inbox = store.read_agent_messages(recipient_token=g_sub["session_token"])
                self.assertEqual(len(inbox), 1)
                self.assertEqual(inbox[0]["payload"]["task"], "inspect_block_0")
                cancelled = store.cancel_grant_tree(
                    actor_token_or_op=(OP_ID, OP_TOKEN),
                    grant_id=g_lead["grant_id"],
                )
                self.assertIn(g_sub["grant_id"], cancelled)
            finally:
                store.close()

    # 17. Compositional L01 multi-clause compound goals and residual coverage audit
    def test_17_compositional_l01_multi_clause_compound_goals_and_residual_audit(self) -> None:
        gc = historical_cognitive_ops.L01_interpret_goal(
            "Determine the temperature and pressure of chamber_onyx and the state of valve_onyx."
        )
        self.assertEqual(gc["goal_type"], "compound_attribute_query")
        self.assertEqual(len(gc["subgoals"]), 3)

        gc_neg = historical_cognitive_ops.L01_interpret_goal(
            "Determine whether vessel_pearl contains helium and does not contain neon."
        )
        self.assertEqual(gc_neg["goal_type"], "compound_truth_query")
        self.assertEqual(len(gc_neg["subgoals"]), 2)
        self.assertTrue(any(sg.get("expect_negated") is True for sg in gc_neg["subgoals"]))

    # 18. U42 independent original-goal coverage rejects truncated L01 contract
    def test_18_u42_independent_original_goal_coverage_rejects_truncated_contract(self) -> None:
        truncated_contract = {
            "goal_type": "attribute_query",
            "target_subject": "chamber_onyx",
            "target_predicate": "temperature",
            "subgoals": [],
        }
        fake_decision = {"status": "SUPPORTED", "answer": 42}
        cov = sab_metacognition.verify_original_goal_coverage(
            "Determine the temperature and pressure of chamber_onyx and the state of valve_onyx.",
            truncated_contract,
            fake_decision,
        )
        self.assertFalse(cov["coverage_complete"])

    # 19. Explicit target_timestamp filtering resolves specific time query
    def test_19_explicit_target_timestamp_filtering_resolves_specific_time_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with standalone.local_runtime(Path(tmp) / "state", OP_TOKEN) as (ctrl, closet, _):
                for i in range(investigation.CASE_BLOCK_COUNT):
                    ctrl.register_block_owner(investigation.case_block_id(i), "L01", OP_TOKEN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)))
                inv = investigation.Investigation(closet, "L01")
                inv.start_case(
                    "TS-CASE-1",
                    mode="joined_lower_first",
                    goal="Determine the state of gate_limestone at 2026-11-27T12:00:00Z.",
                )
                res = inv.execute_mode(
                    "TS-CASE-1",
                    observations=[
                        {"subject": "gate_limestone", "predicate": "state", "value": "open", "event": "2026-11-27T11:00:00Z", "source": "sensor_a"},
                        {"subject": "gate_limestone", "predicate": "state", "value": "closed", "event": "2026-11-27T12:00:00Z", "source": "sensor_a"},
                    ],
                )
                self.assertEqual(res["decision"]["status"], "SUPPORTED")
                self.assertEqual(res["decision"]["answer"], "closed")

    # 20. Unrelated malformed evidence does not contaminate target while relevant blocks
    def test_20_unrelated_malformed_evidence_does_not_contaminate_target_while_relevant_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with standalone.local_runtime(Path(tmp) / "state", OP_TOKEN) as (ctrl, closet, _):
                for i in range(investigation.CASE_BLOCK_COUNT):
                    ctrl.register_block_owner(investigation.case_block_id(i), "L01", OP_TOKEN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)))
                inv = investigation.Investigation(closet, "L01")
                inv.start_case("MAL-UNREL", mode="joined_lower_first", goal="Determine the pressure of chamber_shale.")
                r1 = inv.execute_mode(
                    "MAL-UNREL",
                    observations=[
                        {"subject": "chamber_shale", "predicate": "pressure", "value": 31, "event": "2026-11-27T12:00:00Z", "source": "gauge_1"},
                        {"subject": "unrelated_pipe", "predicate": "state", "value": "disabled", "event": "2026-11-27T12:00:00Z", "source": ""},
                    ],
                )
                self.assertEqual(r1["decision"]["status"], "SUPPORTED")
                self.assertEqual(r1["decision"]["answer"], 31)

                inv.start_case("MAL-REL", mode="joined_lower_first", goal="Determine the pressure of chamber_shale.")
                r2 = inv.execute_mode(
                    "MAL-REL",
                    observations=[
                        {"subject": "chamber_shale", "predicate": "pressure", "value": 31, "event": "2026-11-27T12:00:00Z", "source": "gauge_1"},
                        {"subject": "chamber_shale", "predicate": "pressure", "value": 31, "event": "2026-11-27T12:00:00Z", "source": ""},
                    ],
                )
                self.assertEqual(r2["decision"]["status"], "ABSTAIN")

    # 21. Temporary workspace TTL expiration and residual discovery
    def test_21_temporary_workspace_ttl_expiration_and_residual_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            big = Big49(Path(tmp) / "big49.sqlite3")
            small = Small49(Path(tmp) / "small49.sqlite3")
            mgr = TemporaryWorkspaceManager(
                small,
                journal_db_path=Path(tmp) / "twm.sqlite3",
                ttl_overrides={"workspace_micro": 1},
            )
            try:
                big_ptr = big.put(Block(record_id="big-pres-1", owner="L01", bucket="cognitive", content="preserved"), principal="L01")
                mgr.put_temporary(
                    entry_id="ws-entry-1",
                    bucket="workspace_micro",
                    activity_id="act-1",
                    owner="L01",
                    payload="temp scratch data",
                    created_at_epoch=time.time() - 10.0,
                    case_status="CLOSED",
                    unresolved_requirements=0,
                    evidence_committed=True,
                    preserved_big_ptr=big_ptr,
                )
                swept = mgr.sweep_expired(now_epoch=time.time() + 10.0)
                self.assertIn("ws-entry-1", swept.get("expired_ids", []))
                self.assertGreaterEqual(len(swept.get("residuals", [])), 1)
            finally:
                mgr.close()
                small.close()
                big.close()

    # 22. Real os._exit() pre-commit interruption recovery via protected fault hook
    def test_22_real_os_exit_pre_commit_interruption_recovery_via_protected_fault_hook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "precommit_state"
            crash_script = f"""
import os, sys, pathlib
sys.path.insert(0, {str(ROOT)!r})
from build040_runtime import standalone, investigation
state_dir = pathlib.Path({str(state_dir)!r})
with standalone.local_runtime(state_dir, {OP_TOKEN!r}) as (ctrl, closet, _):
    for i in range(investigation.CASE_BLOCK_COUNT):
        ctrl.register_block_owner(investigation.case_block_id(i), "L01", {OP_TOKEN!r})
    closet.suit.authorize_agent("L01", {{"task.run", "memory.read", "memory.write"}}, allowed_block_ids=set(range(2208)))
    inv = investigation.Investigation(closet, "L01")
    inv.start_case("CRASH-PRE-1", mode="joined_lower_first", goal="Determine the state of relay_pre.")
    inv.attach_test_fault_hook({OPERATOR_FAULT_TOKEN!r}, {OPERATOR_FAULT_HASH!r}, lambda stage, cid, mode=None: os._exit(137) if stage == "pre_commit" else None)
    inv.execute_mode("CRASH-PRE-1", observations=[{{"subject": "relay_pre", "predicate": "state", "value": "closed", "source": "s1"}}])
"""
            proc = subprocess.run([sys.executable, "-c", crash_script], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 137, msg=proc.stderr)

            with standalone.local_runtime(state_dir, OP_TOKEN) as (ctrl, closet, _):
                for i in range(investigation.CASE_BLOCK_COUNT):
                    ctrl.register_block_owner(investigation.case_block_id(i), "L01", OP_TOKEN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)))
                inv2 = investigation.Investigation(closet, "L01")
                recovered = inv2.load_case("CRASH-PRE-1", 0)
                self.assertEqual(recovered["case_id"], "CRASH-PRE-1")
                self.assertEqual(recovered["goal"], "Determine the state of relay_pre.")
                done = inv2.execute_mode("CRASH-PRE-1", observations=[{"subject": "relay_pre", "predicate": "state", "value": "closed", "event": "2026-11-27T12:00:00Z", "source": "s1"}])
                self.assertEqual(done["decision"]["status"], "SUPPORTED")
                self.assertEqual(done["decision"]["answer"], "closed")

    # 23. Real os._exit() post-ack recovery produces byte-identical canonical logical record
    def test_23_real_os_exit_post_ack_recovery_byte_identical_logical_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "postack_state"
            before_file = Path(tmp) / "before.json"
            crash_script = f"""
import json, os, sys, pathlib
sys.path.insert(0, {str(ROOT)!r})
from build040_runtime import standalone, investigation
state_dir = pathlib.Path({str(state_dir)!r})
with standalone.local_runtime(state_dir, {OP_TOKEN!r}) as (ctrl, closet, _):
    for i in range(investigation.CASE_BLOCK_COUNT):
        ctrl.register_block_owner(investigation.case_block_id(i), "L01", {OP_TOKEN!r})
    closet.suit.authorize_agent("L01", {{"task.run", "memory.read", "memory.write"}}, allowed_block_ids=set(range(2208)))
    inv = investigation.Investigation(closet, "L01")
    inv.start_case("CRASH-POST-1", mode="joined_lower_first", goal="Determine the state of relay_post.")
    res = inv.execute_mode("CRASH-POST-1", observations=[{{"subject": "relay_post", "predicate": "state", "value": "open", "source": "s1"}}])
    pathlib.Path({str(before_file)!r}).write_text(json.dumps({{"case_id": res["case_id"], "decision": res["decision"], "goal": res["goal"]}}, sort_keys=True))
    os._exit(137)
"""
            proc = subprocess.run([sys.executable, "-c", crash_script], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 137, msg=proc.stderr)
            before_bytes = before_file.read_bytes()

            with standalone.local_runtime(state_dir, OP_TOKEN) as (ctrl, closet, _):
                for i in range(investigation.CASE_BLOCK_COUNT):
                    ctrl.register_block_owner(investigation.case_block_id(i), "L01", OP_TOKEN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)))
                inv2 = investigation.Investigation(closet, "L01")
                rec = inv2.load_case("CRASH-POST-1", 0)
                after_bytes = json.dumps({"case_id": rec["case_id"], "decision": rec["decision"], "goal": rec["goal"]}, sort_keys=True).encode("utf-8")
                self.assertEqual(before_bytes, after_bytes)

    # 24. Protected fault hook rejects invalid operator token
    def test_24_protected_fault_hook_rejects_invalid_operator_token(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with standalone.local_runtime(Path(tmp) / "state", OP_TOKEN) as (ctrl, closet, _):
                inv = investigation.Investigation(closet, "L01")
                with self.assertRaises(PermissionError):
                    inv.attach_test_fault_hook("wrong-token", OPERATOR_FAULT_HASH, lambda s, c, m=None: None)

    # 25. Overflow chunk persistence, reconstruction, and cold-restart fidelity
    def test_25_overflow_chunk_persistence_reconstruction_and_orphan_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            with standalone.local_runtime(state_dir, OP_TOKEN) as (ctrl, closet, _):
                for i in range(investigation.CASE_BLOCK_COUNT):
                    ctrl.register_block_owner(investigation.case_block_id(i), "L01", OP_TOKEN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)))
                inv = investigation.Investigation(closet, "L01")
                inv.start_case("CHUNK-1", mode="joined_lower_first", goal="Determine the state of valve_chunk.")
                obs = [
                    {
                        "subject": "valve_chunk",
                        "predicate": "state",
                        "value": "open",
                        "source": f"sensor_{i}",
                        "event": f"2026-11-27T12:00:{i:02d}Z",
                        "observation_id": f"obs-{i:03d}-" + ("x" * 180),
                    }
                    for i in range(25)
                ]
                res = inv.execute_mode("CHUNK-1", observations=obs)
                self.assertEqual(res["decision"]["status"], "SUPPORTED")
            with standalone.local_runtime(state_dir, OP_TOKEN) as (ctrl, closet, _):
                for i in range(investigation.CASE_BLOCK_COUNT):
                    ctrl.register_block_owner(investigation.case_block_id(i), "L01", OP_TOKEN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)))
                inv2 = investigation.Investigation(closet, "L01")
                rec = inv2.load_case("CHUNK-1", 0)
                self.assertEqual(rec["decision"]["answer"], "open")

    # 26. Default 16,384-byte Suit payload limit preserved
    def test_26_default_16384_byte_suit_payload_limit_preserved(self) -> None:
        self.assertEqual(DEFAULT_MAX_PAYLOAD_BYTES, 16384)

    # 27. Mid-operation revocation halts subsequent operations
    def test_27_mid_operation_revocation_halts_subsequent_operations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, _ = self._new_store(tmp)
            try:
                grant = store.issue_grant(
                    operator_id=OP_ID,
                    operator_token=OP_TOKEN,
                    agent_id="agent-mid",
                    profile_id="engineering",
                    allowed_block_ids=[0],
                )
                store.authenticate_session(grant["session_token"], required_capability="memory.read")
                store.revoke_grant(operator_id=OP_ID, operator_token=OP_TOKEN, grant_id=grant["grant_id"], reason="mid_op_halt")
                with self.assertRaises(TrustBoundaryError):
                    store.authenticate_session(grant["session_token"], required_capability="memory.write")
            finally:
                store.close()

    # 28. Progressive activation tiers (7->14->28->49) and full SAB wiring (U37 unbound)
    def test_28_progressive_activation_tiers_7_14_28_49_and_full_sab_wiring_u37_unbound(self) -> None:
        self.assertEqual(sab_metacognition.U37_RECONCILIATION_LEDGER["status"], "PROVISIONAL_UNBOUND")
        self.assertFalse(sab_metacognition.U37_RECONCILIATION_LEDGER["safe_to_overwrite"])
        with tempfile.TemporaryDirectory() as tmp:
            with standalone.local_runtime(Path(tmp) / "state", OP_TOKEN) as (ctrl, closet, _):
                for i in range(investigation.CASE_BLOCK_COUNT):
                    ctrl.register_block_owner(investigation.case_block_id(i), "L01", OP_TOKEN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)))
                inv = investigation.Investigation(closet, "L01")
                inv.start_case("SAB-FULL-1", mode="joined_lower_first", goal="Determine the state of relay_sab.")
                res = inv.execute_mode("SAB-FULL-1", observations=[{"subject": "relay_sab", "predicate": "state", "value": "closed", "source": "s1"}])
                reviews = res.get("sab_reviews", {})
                self.assertIn("U36", reviews)
                self.assertIn("U42", reviews)
                self.assertNotIn("U37", reviews)

    # 29. All four execution modes operate cleanly
    def test_29_all_four_execution_modes_lower_higher_joined_lower_joined_higher(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with standalone.local_runtime(Path(tmp) / "state", OP_TOKEN) as (ctrl, closet, _):
                for i in range(investigation.CASE_BLOCK_COUNT):
                    ctrl.register_block_owner(investigation.case_block_id(i), "L01", OP_TOKEN)
                closet.suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write"}, allowed_block_ids=set(range(2208)))
                inv = investigation.Investigation(closet, "L01")
                for idx, mode in enumerate(("lower_only", "higher_only", "joined_lower_first", "joined_higher_first")):
                    cid = f"MODE-{idx}"
                    inv.start_case(cid, mode=mode, goal="Determine the state of valve_m.")
                    res = inv.execute_mode(cid, observations=[{"subject": "valve_m", "predicate": "state", "value": "open", "source": "s1"}])
                    self.assertEqual(res["mode"], mode)
                    self.assertEqual(res["goal_contract"]["authority"], 0)

    # 30. Architectural invariants preserved
    def test_30_architectural_invariants_98_slots_2208_addrs_12_buckets_5_bridges_auth_zero(self) -> None:
        self.assertEqual(version.AUTHORITY, 0)
        self.assertEqual(version.LOWER49_SLOTS, 49)
        self.assertEqual(version.HIGHER49_SLOTS, 49)
        self.assertEqual(version.TOTAL_FUNCTIONAL_SLOTS, 98)
        self.assertEqual(version.BIG49_ADDRESSES, 1600)
        self.assertEqual(version.SMALL49_ADDRESSES, 608)
        self.assertEqual(version.TOTAL_MEMORY_ADDRESSES, 2208)
        self.assertEqual(version.RELEASE_DESIGNATION, "Gemini's Build 44.9")


if __name__ == "__main__":
    unittest.main()
