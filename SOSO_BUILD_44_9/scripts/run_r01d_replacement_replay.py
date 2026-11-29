#!/usr/bin/env python3
# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: PH6-B449-CORRECTIVE-R003C | Date: 2026-11-28 | Document Type: Strict Replacement Replay & Semantic Grader | Authority: ZERO
"""Strict Replacement Qualification Replay & Semantic Grading Runner (COG-01..COG-05).

- Fails closed on duplicate fixture IDs, duplicate answer-key IDs, missing answer-key entries,
  empty grading criteria, and unexpected extra answer-key entries.
- Grades mandatory case_status, decision_status, answer, subgoal identities, HOLD requirements,
  and U42 closing qualification.
- Strictly separates --execution-mode direct_runtime vs --execution-mode governed_suit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

try:
    import build040_runtime as _b40_check  # noqa: F401
except ImportError:
    _root = Path(__file__).resolve().parent.parent
    if str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

from build040_runtime import investigation, standalone  # noqa: E402
from build040_runtime.suit_trust_service import RestrictedSuitClient, TrustedSuitService  # noqa: E402


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json_reject_duplicate_keys(path: Path, *, label: str) -> dict[str, Any]:
    def _no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"DUPLICATE_{label}_KEY:{k}")
            out[k] = v
        return out
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_dups)


def _validate_bijection(fixture_cases: list[dict[str, Any]], expected_map: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    seen_ids: set[str] = set()
    for c in fixture_cases:
        cid = str(c.get("case_id", ""))
        if not cid:
            errors.append("MISSING_FIXTURE_CASE_ID")
            continue
        if cid in seen_ids:
            errors.append(f"DUPLICATE_FIXTURE_ID:{cid}")
        seen_ids.add(cid)
        if cid not in expected_map:
            errors.append(f"MISSING_ANSWER_KEY_ENTRY:{cid}")
        else:
            crit = expected_map[cid]
            if not isinstance(crit, dict) or not crit or "decision_status" not in crit:
                errors.append(f"EMPTY_GRADING_CRITERIA:{cid}")
    for ek in expected_map:
        if ek not in seen_ids:
            errors.append(f"UNEXPECTED_ANSWER_KEY_ENTRY:{ek}")
    return errors


def _exec_direct_runtime(case_spec: dict[str, Any]) -> dict[str, Any]:
    cid = case_spec["case_id"]
    with tempfile.TemporaryDirectory() as tmp:
        with standalone.local_runtime(Path(tmp) / "rt", "replay-admin-token-0001") as (ctrl, closet, _):
            for i in range(investigation.CASE_BLOCK_COUNT):
                ctrl.register_block_owner(investigation.case_block_id(i), "L01", "replay-admin-token-0001")
            closet.suit.authorize_agent(
                "L01", {"task.run", "memory.read", "memory.write"},
                allowed_block_ids=set(range(2208)), max_steps=128,
            )
            inv = investigation.Investigation(closet, "L01")
            inv.start_case(
                cid, mode=case_spec.get("mode", "joined_lower_first"),
                goal=case_spec["goal"], hypotheses=case_spec.get("hypotheses"),
                observed=case_spec.get("observed"),
            )
            return inv.execute_mode(
                cid, observations=case_spec.get("observations") or [],
                hypotheses=case_spec.get("hypotheses") or {},
                observed=case_spec.get("observed") or {},
            )


def _exec_governed_suit(case_spec: dict[str, Any]) -> dict[str, Any]:
    cid = case_spec["case_id"]
    op_id, op_tok = "op-exam-replay", "governed-replay-operator-secret-0001"
    with tempfile.TemporaryDirectory() as tmp:
        with TrustedSuitService(Path(tmp) / "svc", operator_tokens={op_id: op_tok}) as svc:
            eff = svc.grant_store.effective_policy("examination")
            assert eff["retained_experience"] is False and eff["external_provider_allowed"] is False
            g = svc.grant_store.issue_grant(
                operator_id=op_id, operator_token=op_tok,
                agent_id="L01", profile_id="examination", allowed_block_ids=[], ttl_s=120.0,
            )
            cli = RestrictedSuitClient(svc.socket_path, g["session_token"])
            resp = cli.run_investigation(
                cid, mode=case_spec.get("mode", "joined_lower_first"),
                goal=case_spec["goal"], observations=case_spec.get("observations") or [],
                hypotheses=case_spec.get("hypotheses") or {},
                observed=case_spec.get("observed") or {},
                idempotency_key=f"gov-replay-{cid}",
            )
            assert resp["status"] == "OK", f"Governed Suit RPC failed: {resp}"
            return {
                "status": resp.get("case_status"),
                "decision": resp.get("decision"),
                "goal_contract": resp.get("goal_contract"),
                "sab_reviews": resp.get("sab_reviews"),
                "persistence_principal": resp.get("persistence_principal"),
            }


def run_and_grade(fixture_path: Path, answer_key_path: Path, *, execution_mode: str = "direct_runtime") -> dict[str, Any]:
    fixture = _load_json_reject_duplicate_keys(fixture_path, label="FIXTURE")
    key_doc = _load_json_reject_duplicate_keys(answer_key_path, label="ANSWER_KEY")
    cases = fixture.get("cases") or []
    expected_map = key_doc.get("expected") or {}

    validation_errors = _validate_bijection(cases, expected_map)
    if validation_errors:
        return {
            "evidence_classification": "STRICT_GRADER_VALIDATION_FAILED",
            "execution_mode": execution_mode,
            "validation_errors": validation_errors,
            "semantic_passed": 0,
            "semantic_failed": len(validation_errors),
            "authority": 0,
        }

    results: list[dict[str, Any]] = []
    passed = 0
    failed = 0
    t0_all = time.perf_counter()

    for case_spec in cases:
        cid = case_spec["case_id"]
        t0 = time.perf_counter()
        res = _exec_governed_suit(case_spec) if execution_mode == "governed_suit" else _exec_direct_runtime(case_spec)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        dec = res.get("decision") or {}
        gc = res.get("goal_contract") or {}
        sab = res.get("sab_reviews") or {}
        u42 = sab.get("U42") if isinstance(sab, dict) else None
        subgoals = gc.get("subgoals") or []
        observed_subgoal_ids = sorted({
            f"{sg.get('target_subject') or sg.get('subject')}.{sg.get('target_predicate') or sg.get('predicate')}"
            for sg in subgoals if isinstance(sg, dict) and (sg.get("target_subject") or sg.get("subject"))
        })

        observed_out = {
            "case_id": cid,
            "mode": case_spec.get("mode", "joined_lower_first"),
            "case_status": res.get("status"),
            "decision_status": dec.get("status") if isinstance(dec, dict) and dec else None,
            "answer": dec.get("answer") if isinstance(dec, dict) and dec else None,
            "reason": dec.get("reason") if isinstance(dec, dict) and dec else None,
            "l01_goal_type": gc.get("goal_type"),
            "observed_subgoal_ids": observed_subgoal_ids,
            "u42_qualified": u42.get("qualified_for_completion") if isinstance(u42, dict) else None,
            "elapsed_ms": elapsed_ms,
        }

        exp = expected_map[cid]
        mismatches: list[str] = []
        if "case_status" in exp and observed_out["case_status"] != exp["case_status"]:
            mismatches.append(f"case_status: expected {exp['case_status']!r}, got {observed_out['case_status']!r}")
        if observed_out["decision_status"] != exp["decision_status"]:
            mismatches.append(f"decision_status: expected {exp['decision_status']!r}, got {observed_out['decision_status']!r}")
        if "answer" in exp and observed_out["answer"] != exp["answer"]:
            mismatches.append(f"answer: expected {exp['answer']!r}, got {observed_out['answer']!r}")
        if "reason_contains" in exp:
            if exp["reason_contains"] not in str(observed_out.get("reason") or ""):
                mismatches.append(f"reason: expected substring {exp['reason_contains']!r}")
        if "expected_subgoal_ids" in exp:
            if sorted(exp["expected_subgoal_ids"]) != observed_subgoal_ids:
                mismatches.append(f"subgoals: expected {sorted(exp['expected_subgoal_ids'])}, got {observed_subgoal_ids}")
        if "expected_u42_qualified" in exp and observed_out["u42_qualified"] != exp["expected_u42_qualified"]:
            mismatches.append(f"u42_qualified: expected {exp['expected_u42_qualified']!r}, got {observed_out['u42_qualified']!r}")

        semantic_pass = len(mismatches) == 0
        if semantic_pass:
            passed += 1
        else:
            failed += 1
        results.append({**observed_out, "semantic_pass": semantic_pass, "mismatches": mismatches})

    ev_class = (
        "GOVERNED_SUIT_EXAMINATION_EXECUTION (REPLACEMENT FIXTURE)"
        if execution_mode == "governed_suit"
        else "DIRECT_RUNTIME_COGNITIVE_REGRESSION_ONLY (REPLACEMENT FIXTURE)"
    )
    return {
        "evidence_classification": ev_class,
        "execution_mode": execution_mode,
        "examination_profile_enforced": execution_mode == "governed_suit",
        "build": "PH6-B449-CORRECTIVE-R003C",
        "authority": 0,
        "fixture_file": fixture_path.name,
        "fixture_sha256": _sha256_file(fixture_path),
        "answer_key_file": answer_key_path.name,
        "answer_key_sha256": _sha256_file(answer_key_path),
        "total_cases": len(results),
        "semantic_passed": passed,
        "semantic_failed": failed,
        "total_elapsed_ms": round((time.perf_counter() - t0_all) * 1000.0, 2),
        "cases": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Strict replacement qualification replay & semantic grader (COG-01..05)")
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--answer-key", required=True, type=Path)
    parser.add_argument("--execution-mode", choices=("direct_runtime", "governed_suit"), default="direct_runtime")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        report = run_and_grade(args.fixture, args.answer_key, execution_mode=args.execution_mode)
    except ValueError as exc:
        print(json.dumps({"status": "VALIDATION_ERROR", "error": str(exc), "authority": 0}, indent=2))
        return 1
    payload = json.dumps(report, indent=2)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if report.get("semantic_failed", 1) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
