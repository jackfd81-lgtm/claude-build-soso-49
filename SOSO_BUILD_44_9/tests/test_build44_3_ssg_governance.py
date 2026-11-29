"""Mandatory governance regression tests for PH6-B443-SSG-002."""
from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path

from build040_runtime.closet import SoSoCloset
from build040_runtime.linguistic_runtime import GovernedLinguisticRuntime
from build040_runtime.soso_continuity import SoSoContinuity
from build040_runtime.suit_governance import (
    STANDING_CONSTITUTION,
    GovernanceError,
    GovernanceJournal,
    GovernanceSerializationError,
    MissionContract,
    MissionGovernanceGate,
    canonical_sha256,
)
from build040_runtime.suit_runtime import AuthorizationError, SoSoSuitRuntime
from crampu.build030_bridge import Merged49BrainsCramAdapter
from crampu.controller import CRAMPUMemoryController
from tests.test_build44_3_icr4_linguistic import TestDoubleAdvisoryProvider

ADMIN_TOK = "admin-token-0123456789abcdef"
EXT_ADMIN_TOK = "ext-admin-secret-token-001"
EXT_EXAMINER_TOK = "ext-examiner-secret-token-002"
OTHER_GLOBAL_TOK = "other-global-secret-token-003"


def _make_ssg2_env(tmp: Path, test_case: unittest.TestCase):
    ctrl = CRAMPUMemoryController(tmp / "warm", tmp / "cool", ADMIN_TOK)
    for bid in list(range(0, 10)) + list(range(1600, 1610)):
        ctrl.register_block_owner(bid, "L01", ADMIN_TOK)
    adapter = Merged49BrainsCramAdapter(ctrl, tmp / "brains")
    suit = SoSoSuitRuntime(adapter)
    suit.authorize_agent("L01", {"task.run", "memory.read", "memory.write", "tool.dispatch"}, allowed_block_ids=set(range(2208)), max_steps=100)
    continuity = SoSoContinuity(tmp / "continuity.sqlite3")
    gate = MissionGovernanceGate(
        principal_tokens={
            "ext_admin": EXT_ADMIN_TOK,
            "ext_examiner": EXT_EXAMINER_TOK,
            "other_global": OTHER_GLOBAL_TOK,
        },
        journal_path=tmp / "gov_journal.sqlite3",
    )
    test_case.addCleanup(gate.close)
    test_case.addCleanup(suit.close)
    test_case.addCleanup(continuity.close)
    return suit, continuity, SoSoCloset(continuity, suit), gate


class Build443SSG002GovernanceTests(unittest.TestCase):
    def test_01_complete_contract_hash_recursive_immutability_and_canonical_rejection(self):
        with self.assertRaises(TypeError):
            STANDING_CONSTITUTION["authority_level"] = 1
        with self.assertRaises(GovernanceSerializationError):
            canonical_sha256({"bad": object()})

        c1 = MissionContract(
            contract_id="c-hash", revision=1, objective="Check",
            executing_agent_id="L01", authorized_principal_id="ext_admin",
            authorized_verifier_id="ext_examiner",
            required_capabilities=("pump_tool",), permitted_actions=("tool:pump_tool:read",),
            memory_permissions={"big49_read": [0, 1], "big49_write": [0]},
            resource_limits={"max_steps": 10, "max_payload_bytes": 1024},
            completion_criteria={"min_positions": 5},
            failure_criteria={"halt_on_error": True},
        )
        c2 = MissionContract(
            contract_id="c-hash", revision=1, objective="Check",
            executing_agent_id="L01", authorized_principal_id="ext_admin",
            authorized_verifier_id="ext_examiner",
            required_capabilities=("pump_tool",), permitted_actions=("tool:pump_tool:read",),
            memory_permissions={"big49_read": [0, 1], "big49_write": [0]},
            resource_limits={"max_steps": 99, "max_payload_bytes": 1024},
            completion_criteria={"min_positions": 5},
            failure_criteria={"halt_on_error": True},
        )
        c3 = MissionContract(
            contract_id="c-hash", revision=1, objective="Check",
            executing_agent_id="L01", authorized_principal_id="ext_admin",
            authorized_verifier_id="ext_examiner",
            required_capabilities=("pump_tool",), permitted_actions=("tool:pump_tool:read",),
            memory_permissions={"big49_read": [0, 1], "big49_write": [0]},
            resource_limits={"max_steps": 10, "max_payload_bytes": 1024},
            completion_criteria={"min_positions": 10},
            failure_criteria={"halt_on_error": True},
        )
        self.assertNotEqual(c1.contract_sha256, c2.contract_sha256)
        self.assertNotEqual(c1.contract_sha256, c3.contract_sha256)
        # Nested memory_permissions is recursively immutable
        with self.assertRaises(TypeError):
            c1.memory_permissions["big49_read"] = [99]
        self.assertIsInstance(c1.memory_permissions["big49_read"], tuple)

        # Unsupported policy key blocked in strict_mode
        with self.assertRaises(GovernanceError):
            MissionContract(
                contract_id="c-bad-pol", revision=1, objective="Check",
                executing_agent_id="L01", authorized_principal_id="ext_admin",
                required_capabilities=(), permitted_actions=("tool:read",),
                completion_criteria={"unknown_field": 123}, strict_mode=True,
            )

    def test_02_principal_authentication_delegation_amendment_replay_and_lifecycle(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, _, gate = _make_ssg2_env(Path(td), self)
            c = MissionContract(
                contract_id="c-auth", revision=1, objective="Inspect",
                executing_agent_id="L01", authorized_principal_id="ext_admin",
                authorized_verifier_id="ext_examiner",
                required_capabilities=(), permitted_actions=("tool:pump:read",),
            )
            # Impersonation with wrong token fails
            with self.assertRaises(GovernanceError):
                gate.activate_contract(c, principal_id="ext_admin", principal_token="wrong-token")

            gate.activate_contract(c, principal_id="ext_admin", principal_token=EXT_ADMIN_TOK)

            # A different globally authorized principal WITHOUT mission delegation CANNOT approve amendment
            prop = gate.propose_amendment(
                proposal_id="p-1", contract_id="c-auth", proposing_agent_id="L01",
                proposed_changes={"allow_substitutions": True}, reason="Need sub",
            )
            with self.assertRaises(GovernanceError):
                gate.approve_amendment(proposal_id="p-1", principal_id="other_global", principal_token=OTHER_GLOBAL_TOK)

            # Proposal returned is immutable
            with self.assertRaises(TypeError):
                prop["status"] = "APPROVED"

            # Authorized principal approves -> revision 2
            c_v2 = gate.approve_amendment(proposal_id="p-1", principal_id="ext_admin", principal_token=EXT_ADMIN_TOK)
            self.assertEqual(c_v2.revision, 2)

            # Replay of already-approved amendment MUST fail
            with self.assertRaises(GovernanceError):
                gate.approve_amendment(proposal_id="p-1", principal_id="ext_admin", principal_token=EXT_ADMIN_TOK)

            # Suspension & Revocation block execution
            gate.suspend_mission("c-auth", principal_id="ext_admin", principal_token=EXT_ADMIN_TOK, reason="Pause")
            dec_susp = gate.pre_execute(contract_id="c-auth", agent_id="L01", action="tool:pump:read", available_capabilities=set())
            self.assertEqual(dec_susp.status, "DENIED")

            gate.resume_mission("c-auth", principal_id="ext_admin", principal_token=EXT_ADMIN_TOK, reason="Resume")
            dec_ok = gate.pre_execute(contract_id="c-auth", agent_id="L01", action="tool:pump:read", available_capabilities=set())
            self.assertEqual(dec_ok.status, "AUTHORIZED")

            gate.revoke_mission("c-auth", principal_id="ext_admin", principal_token=EXT_ADMIN_TOK, reason="Revoke")
            dec_rev = gate.pre_execute(contract_id="c-auth", agent_id="L01", action="tool:pump:read", available_capabilities=set())
            self.assertEqual(dec_rev.status, "DENIED")

    def test_03_strict_mode_boundaries_memory_permissions_and_negative_resources(self):
        with tempfile.TemporaryDirectory() as td:
            suit, _, closet, gate = _make_ssg2_env(Path(td), self)
            suit.attach_governance(gate, strict_mode=True)
            suit.register_tool("pump", lambda _a: {"status": "OK"})

            # Strict mode: missing mission_id MUST fail closed on tool & memory
            with self.assertRaises(AuthorizationError):
                suit.dispatch_external_action("L01", "t1", "pump", "p1", "read", {}, idempotency_key="k0")
            with self.assertRaises(AuthorizationError):
                suit.execute_memory_write("L01", "BIG49", 0, {"k": "v"})

            c = MissionContract(
                contract_id="c-strict", revision=1, objective="Bounded run",
                executing_agent_id="L01", authorized_principal_id="ext_admin",
                required_capabilities=("pump",),
                permitted_actions=("tool:pump:read", "memory.write", "memory.read"),
                memory_permissions={"big49_write": [0], "big49_read": [0]},
                resource_limits={"max_steps": 3, "max_payload_bytes": 200},
            )
            gate.activate_contract(c, principal_id="ext_admin", principal_token=EXT_ADMIN_TOK)

            # Negative resource counter rejected
            dec_neg = gate.pre_execute(
                contract_id="c-strict", agent_id="L01", action="tool:pump:read",
                available_capabilities={"pump"}, steps_used=-1,
            )
            self.assertEqual(dec_neg.status, "DENIED")

            # Permitted memory write on BIG49[0] succeeds (step 1)
            suit.execute_memory_write("L01", "BIG49", 0, {"ok": 1}, mission_id="c-strict")
            # Unpermitted BIG49[2] write DENIED
            with self.assertRaises(AuthorizationError):
                suit.execute_memory_write("L01", "BIG49", 2, {"ok": 1}, mission_id="c-strict")
            # Permitted tool call succeeds (step 2)
            suit.dispatch_external_action("L01", "t1", "pump", "p1", "read", {}, idempotency_key="k1", mission_id="c-strict")
            # Permitted memory read succeeds (step 3)
            suit.execute_memory_read("L01", "BIG49", 0, mission_id="c-strict")
            # Step 4 exceeds max_steps=3 -> BLOCKED!
            with self.assertRaises(AuthorizationError) as ctx:
                suit.dispatch_external_action("L01", "t1", "pump", "p1", "read", {}, idempotency_key="k2", mission_id="c-strict")
            self.assertIn("GOVERNANCE_BLOCKED", str(ctx.exception))

            # Strict mode on GovernedLinguisticRuntime without mission_id -> GovernanceError
            rt = GovernedLinguisticRuntime(closet, "L01", provider=TestDoubleAdvisoryProvider(), strict_mode=True)
            with self.assertRaises(GovernanceError):
                rt.observe(seq=1, speaker="Op", source="con", text="Bay 4 is sealed.")

    def test_04_concurrent_resource_reservation_and_independent_acceptance(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            _, _, _, gate = _make_ssg2_env(td_path, self)
            c = MissionContract(
                contract_id="c-conc", revision=1, objective="Exam",
                executing_agent_id="L01", authorized_principal_id="ext_admin",
                authorized_verifier_id="ext_examiner",
                required_capabilities=(), permitted_actions=("tool:read",),
                resource_limits={"max_positions": 5, "max_steps": 50, "max_payload_bytes": 4096},
                independent_verification_method="blind_key_check",
            )
            gate.activate_contract(c, principal_id="ext_admin", principal_token=EXT_ADMIN_TOK)

            # Concurrent atomic reservation for 8 threads trying 1 position each against max_positions=5
            outcomes: list[str] = []
            def _worker():
                try:
                    gate.reserve_resources("c-conc", positions=1)
                    outcomes.append("OK")
                except GovernanceError:
                    outcomes.append("EXHAUSTED")
            ts = [threading.Thread(target=_worker) for _ in range(8)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.assertEqual(outcomes.count("OK"), 5)
            self.assertEqual(outcomes.count("EXHAUSTED"), 3)

            # Nonexistent evidence_ref -> AWAITING_INDEPENDENT_EXAMINATION (never ACCEPTED!)
            nonex = gate.evaluate_completion(
                contract_id="c-conc", executing_agent_id="L01",
                verifier_id="ext_examiner", verifier_token=EXT_EXAMINER_TOK,
                execution_completed=True, evidence_ref="nonexistent",
            )
            self.assertFalse(nonex["mission_accepted"])
            self.assertEqual(nonex["status"], "AWAITING_INDEPENDENT_EXAMINATION")

            # Register real evidence bound to contract, revision, fixture, submission, & payload hash
            ev_rec = gate.register_acceptance_evidence(
                evidence_ref="ev:conc:1", contract_id="c-conc", contract_revision=1,
                runtime_package_sha256="pkg_sha", fixture_id="fix_1", submission_id="sub_1",
                verifier_id="ext_examiner", verifier_token=EXT_EXAMINER_TOK,
                method="blind_key_check", evidence_payload={"score": 10}, passed=True,
            )
            # Wrong evidence hash rejected
            bad_hash = gate.evaluate_completion(
                contract_id="c-conc", executing_agent_id="L01",
                verifier_id="ext_examiner", verifier_token=EXT_EXAMINER_TOK,
                execution_completed=True, evidence_ref="ev:conc:1", expected_evidence_sha256="0" * 64,
            )
            self.assertEqual(bad_hash["status"], "REJECTED_EVIDENCE_HASH_MISMATCH")

            # Correct evidence & verifier -> ACCEPTED
            ok = gate.evaluate_completion(
                contract_id="c-conc", executing_agent_id="L01",
                verifier_id="ext_examiner", verifier_token=EXT_EXAMINER_TOK,
                execution_completed=True, evidence_ref="ev:conc:1",
                expected_evidence_sha256=ev_rec["evidence_sha256"],
            )
            self.assertTrue(ok["mission_accepted"])
            self.assertEqual(ok["status"], "ACCEPTED")

            # Verify durable journal chain & restart recovery
            chain = gate.journal.verify_chain()
            self.assertTrue(chain["intact"])
            gate.close()
            j2 = GovernanceJournal(td_path / "gov_journal.sqlite3")
            self.addCleanup(j2.close)
            self.assertTrue(j2.verify_chain()["intact"])
            self.assertGreaterEqual(len(j2.list_events("c-conc")), 2)


if __name__ == "__main__":
    unittest.main()
