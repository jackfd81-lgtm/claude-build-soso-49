"""Master Source Integration components for Build 44.9 (PH6-B449-MASTER-INTEGRATION-002)."""
from __future__ import annotations

import hmac
from pathlib import Path
import time
from typing import Any

from build040_runtime.investigation import Investigation, case_block_id
from build040_runtime.suit_governance import GovernanceError

LANE1_PROTECTED_SEGMENTS = frozenset({"CRAM-0", "CRAM-A", "CRAM-R", "PSEUDO-A", "PSEUDO-M", "LANE-1", "LANE1"})

TYPED_RELATIONSHIP_KINDS = frozenset({
    "COMPLEMENT",
    "OPPOSE",
    "EXAMINE",
    "REINFORCE",
    "INHIBIT",
    "DISINHIBIT",
    "ASSOCIATE",
    "RECIPROCAL",
})


class LaneBoundaryGuard:
    """Enforces canonical-path Lane-1/Lane-2 separation and authenticated PASS/DROP claims."""

    def __init__(self, *, lane1_auth_tokens: dict[str, str] | None = None) -> None:
        self._lane1_tokens = dict(lane1_auth_tokens or {})

    def check_write_target(self, target_root: str, *, authority: int = 0) -> dict[str, Any]:
        raw = str(target_root).strip()
        if not raw:
            return {"allowed": False, "decision": "DENY", "reason": "EMPTY_TARGET_PATH", "authority": 0}
        p = Path(raw)
        if ".." in p.parts:
            return {"allowed": False, "decision": "DENY", "reason": f"PATH_TRAVERSAL_DENIED: {raw!r}", "authority": 0}
        try:
            resolved_parts = {part.upper() for part in p.resolve(strict=False).parts}
        except Exception:
            resolved_parts = set()
        raw_parts = {part.upper() for part in p.parts}
        all_parts = raw_parts | resolved_parts | {raw.upper()}
        for part in all_parts:
            if part in LANE1_PROTECTED_SEGMENTS or any(seg in part for seg in LANE1_PROTECTED_SEGMENTS):
                return {
                    "allowed": False,
                    "decision": "DENY",
                    "reason": f"ADVISORY_WRITE_TO_LANE1_DENIED: advisory authority={authority} cannot write to {target_root!r}",
                    "authority": 0,
                }
        return {"allowed": True, "decision": "ALLOW", "target": str(p), "authority": 0}

    def check_pass_drop_claim(self, source_tier: str, *, auth_token: str | None = None) -> dict[str, Any]:
        tier = str(source_tier).strip().upper()
        if tier != "PSEUDO-A":
            return {
                "allowed": False,
                "decision": "DENY",
                "reason": f"PASS_DROP_AUTHORITY_DENIED: {source_tier!r} cannot issue authoritative PH6 PASS/DROP",
                "authority": 0,
            }
        expected = self._lane1_tokens.get("PSEUDO-A")
        if not expected or not auth_token or not hmac.compare_digest(expected, auth_token):
            return {
                "allowed": False,
                "decision": "DENY",
                "reason": "UNAUTHENTICATED_PSEUDO_A_CLAIM: caller-supplied string alone cannot authorize PASS/DROP",
                "authority": 0,
            }
        return {"allowed": True, "decision": "ALLOW", "authority": 0}


class _MissionScopedSuitProxy:
    """Injects active mission_id into Investigation memory calls without relaxing strict_mode governance."""

    def __init__(self, suit: Any, mission_id: str) -> None:
        self._suit = suit
        self._mission_id = mission_id

    def execute_memory_write(self, agent_id: str, family: str, index: int, payload: dict[str, Any], **kwargs: Any) -> Any:
        kwargs.setdefault("mission_id", self._mission_id)
        return self._suit.execute_memory_write(agent_id, family, index, payload, **kwargs)

    def execute_memory_read(self, agent_id: str, family: str, index: int, **kwargs: Any) -> Any:
        kwargs.setdefault("mission_id", self._mission_id)
        return self._suit.execute_memory_read(agent_id, family, index, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._suit, name)


class _MissionScopedClosetProxy:
    def __init__(self, closet: Any, mission_id: str) -> None:
        self._closet = closet
        self.suit = _MissionScopedSuitProxy(closet.suit, mission_id)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._closet, name)


class HigherFirstCooperationEngine:
    """Wraps Investigation(closet, agent_id) for genuine Higher-first HOLD -> restart -> L31 -> U16 consumption."""

    def __init__(self, closet: Any, agent_id: str, mission_id: str = "PH6-B449-PRODUCTION-MISSION") -> None:
        self._inv = Investigation(_MissionScopedClosetProxy(closet, mission_id), agent_id)

    @staticmethod
    def required_block_id(index: int = 0) -> int:
        return case_block_id(index)

    def start_higher_first(
        self,
        *,
        case_id: str,
        goal: str,
        evidence_snapshot: dict[str, Any],
        scope: list[str],
        acceptable_sources: list[str],
        hypotheses: dict[str, dict[str, Any]],
        observed: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._inv.start_case(
            case_id,
            mode="joined_higher_first",
            goal=goal,
            evidence_snapshot=evidence_snapshot,
            scope=scope,
            origin_specialty="General",
            target_specialty="General",
            acceptable_sources=acceptable_sources,
            hypotheses=hypotheses,
            observed=dict(observed or {}),
        )
        return self._inv.execute_mode(case_id, hypotheses=hypotheses, observed=dict(observed or {}))

    def receive_observation(self, case_id: str, observation: dict[str, Any]) -> dict[str, Any]:
        return self._inv.receive_observation(case_id, observation)

    def resume_after_restart(self, case_id: str, block_n: int = 0) -> dict[str, Any]:
        return self._inv.resume_after_restart(case_id, block_n)

    def resume_with_evidence(
        self,
        *,
        case_id: str,
        new_evidence: dict[str, Any],
        hypotheses: dict[str, dict[str, Any]],
        observed: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            self._inv.get_case(case_id)
        except KeyError:
            self._inv.load_case(case_id, 0)
        return self._inv.execute_mode(case_id, hypotheses=hypotheses, observed=observed)


class CausalProcedureExecutor:
    """Repairs Build 22 GG: retrieves qualified procedure from governed memory and causally alters execution."""

    def _run_op(self, op: str, x: float | int) -> float | int:
        if op == "double_plus_one":
            return 2 * x + 1
        if op == "square_minus_one":
            return x * x - 1
        return x

    def execute_from_memory(
        self,
        *,
        runtime: Any,
        family: str,
        address: int,
        input_value: float | int,
        condition: str = "relevant",
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        if condition == "disabled":
            chosen_op = "fallback_identity"
            output = self._run_op(chosen_op, input_value)
            return {
                "condition": condition,
                "chosen_op": chosen_op,
                "output": output,
                "memory_retrieved": False,
                "memory_consumed": False,
                "retrieval_cost": 0,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                "authority": 0,
            }

        chosen_op = "fallback_identity"
        proc_id = None

        def _consume(payload: dict[str, Any]) -> bool:
            nonlocal chosen_op, proc_id
            if not payload.get("qualified") or not isinstance(payload.get("operation"), str):
                return False
            chosen_op = payload["operation"]
            proc_id = payload.get("procedure_id")
            return True

        rd = runtime.read_memory(family, address, consumer="CausalProcedureExecutor", consume_fn=_consume)
        output = self._run_op(chosen_op, input_value)
        return {
            "condition": condition,
            "procedure_id": proc_id,
            "chosen_op": chosen_op,
            "output": output,
            "memory_retrieved": bool(rd.get("returned")),
            "memory_consumed": bool(rd.get("consumed")),
            "retrieval_cost": 1,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            "authority": 0,
        }

    def execute_with_procedure(
        self,
        *,
        task: dict[str, Any],
        retrieved_procedure: dict[str, Any] | None,
        condition: str,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        expected_op = task["required_op"]
        x = task["input_value"]

        if condition == "disabled" or retrieved_procedure is None:
            chosen_op = "fallback_identity"
            unnecessary_ops = 1
        elif condition in ("irrelevant", "shuffled", "relevant"):
            chosen_op = str(retrieved_procedure.get("operation", "fallback_identity"))
            unnecessary_ops = 0 if condition == "relevant" else 1
        else:
            raise ValueError(f"Unknown condition: {condition!r}")

        output = self._run_op(chosen_op, x)
        correct = (chosen_op == expected_op) and (output == task["expected_output"])
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "condition": condition,
            "procedure_id": retrieved_procedure.get("procedure_id") if retrieved_procedure else None,
            "chosen_op": chosen_op,
            "output": output,
            "correct": correct,
            "unnecessary_ops": unnecessary_ops,
            "retrieval_cost": 0 if condition == "disabled" else 1,
            "elapsed_ms": round(elapsed_ms, 4),
            "memory_participated_causally": condition == "relevant" and chosen_op == expected_op,
            "authority": 0,
        }


class TypedCooperationRouter:
    """F01-guided typed functional cooperation requiring validated non-empty secondary outputs."""

    def select_cooperation(
        self,
        *,
        relationship: str,
        conflict_present: bool,
        hard_case: bool,
        primary_result: dict[str, Any],
        secondary_result: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        rel = relationship.upper()
        if rel not in TYPED_RELATIONSHIP_KINDS:
            raise ValueError(f"Unsupported relationship kind: {relationship!r}")

        if not (conflict_present or hard_case):
            return {
                "mode": "SOLO",
                "relationship": rel,
                "steps": 1,
                "consumed_secondary": False,
                "decision": primary_result.get("decision", "ACCEPT"),
                "authority": 0,
            }

        # Reject empty or unsubstantiated secondary dicts — no false cooperation credit
        has_valid_secondary = isinstance(secondary_result, dict) and any(
            k in secondary_result for k in ("contradicts_primary", "corroborates", "evidence", "output", "decision")
        )
        if not has_valid_secondary:
            return {
                "mode": "SOLO_FALLBACK",
                "relationship": rel,
                "steps": 1,
                "consumed_secondary": False,
                "decision": primary_result.get("decision", "REVIEW"),
                "reason": "EMPTY_OR_UNVALIDATED_SECONDARY_OUTPUT",
                "authority": 0,
            }

        assert secondary_result is not None
        if rel in ("OPPOSE", "EXAMINE", "INHIBIT") and secondary_result.get("contradicts_primary"):
            decision = "ABSTAIN_OR_REVISE"
        elif rel in ("COMPLEMENT", "REINFORCE", "DISINHIBIT", "ASSOCIATE", "RECIPROCAL") and secondary_result.get("corroborates"):
            decision = "CONFIRMED_BY_COOPERATION"
        else:
            decision = primary_result.get("decision", "REVIEW")

        return {
            "mode": "COOPERATIVE_PAIR",
            "relationship": rel,
            "steps": 2,
            "consumed_secondary": True,
            "decision": decision,
            "authority": 0,
        }


class VisualKinematicBaseline:
    """VCOG-002 constant-velocity baseline separating runtime prediction (timestamps, no GT) from offline evaluation."""

    def predict_runtime(
        self,
        *,
        timestamps: list[float],
        observed_positions: list[tuple[float, float] | None],
    ) -> dict[str, Any]:
        if len(timestamps) != len(observed_positions):
            raise ValueError("timestamps and observed_positions length mismatch")
        preds: list[tuple[float, float] | None] = []
        hist: list[tuple[float, tuple[float, float]]] = []
        predicted_indices: list[int] = []
        for idx, (t, obs) in enumerate(zip(timestamps, observed_positions)):
            if obs is not None:
                hist.append((float(t), obs))
                preds.append(obs)
            elif len(hist) >= 2:
                (t1, (x1, y1)), (t2, (x2, y2)) = hist[-2], hist[-1]
                dt = t2 - t1
                if dt <= 0:
                    preds.append(hist[-1][1])
                else:
                    vx, vy = (x2 - x1) / dt, (y2 - y1) / dt
                    step_t = float(t) - t2
                    preds.append((x2 + vx * step_t, y2 + vy * step_t))
                predicted_indices.append(idx)
            elif len(hist) == 1:
                preds.append(hist[-1][1])
                predicted_indices.append(idx)
            else:
                preds.append(None)
                predicted_indices.append(idx)
        return {
            "model": "constant_velocity",
            "predictions": preds,
            "predicted_indices": predicted_indices,
            "authority": 0,
        }

    def evaluate_offline(
        self,
        *,
        timestamps: list[float],
        observed_positions: list[tuple[float, float] | None],
        ground_truth: list[tuple[float, float]],
    ) -> dict[str, Any]:
        if len(ground_truth) != len(observed_positions):
            raise ValueError("ground_truth and observed_positions length mismatch")
        rt = self.predict_runtime(timestamps=timestamps, observed_positions=observed_positions)
        preds = rt["predictions"]
        pred_indices = rt["predicted_indices"]
        scored = 0
        err_sum = 0.0
        for idx in pred_indices:
            p = preds[idx]
            gt = ground_truth[idx]
            if p is not None:
                scored += 1
                err_sum += ((p[0] - gt[0]) ** 2 + (p[1] - gt[1]) ** 2) ** 0.5
        total_occluded = len(pred_indices)
        coverage = (scored / total_occluded) if total_occluded else 1.0
        mean_err = (err_sum / scored) if scored > 0 else None
        return {
            "model": "constant_velocity",
            "prediction_only": {
                "scored": scored,
                "total_occluded": total_occluded,
                "coverage": round(coverage, 4),
                "mean_error": round(mean_err, 4) if mean_err is not None else None,
            },
            "authority": 0,
        }

    def evaluate_sequence(
        self,
        *,
        observed_positions: list[tuple[float, float] | None],
        ground_truth: list[tuple[float, float]],
        complex_predictions: list[tuple[float, float] | None] | None = None,
    ) -> dict[str, Any]:
        timestamps = [float(i) for i in range(len(observed_positions))]
        rt = self.predict_runtime(timestamps=timestamps, observed_positions=observed_positions)
        cv_preds = rt["predictions"]

        def _score(preds: list[tuple[float, float] | None]) -> dict[str, Any]:
            scored = 0
            err_sum = 0.0
            for p, gt in zip(preds, ground_truth):
                if p is not None:
                    scored += 1
                    err_sum += ((p[0] - gt[0]) ** 2 + (p[1] - gt[1]) ** 2) ** 0.5
            coverage = scored / len(ground_truth) if ground_truth else 0.0
            mean_err = (err_sum / scored) if scored > 0 else None
            return {"coverage": round(coverage, 4), "scored": scored, "total": len(ground_truth), "mean_error": round(mean_err, 4) if mean_err is not None else None}

        cv_metrics = _score(cv_preds)
        selected_model = "constant_velocity"
        complex_metrics = _score(complex_predictions) if complex_predictions is not None else None
        if complex_metrics is not None and complex_metrics["coverage"] >= cv_metrics["coverage"]:
            if complex_metrics["mean_error"] is not None and cv_metrics["mean_error"] is not None:
                if complex_metrics["mean_error"] < cv_metrics["mean_error"]:
                    selected_model = "complex_model"
        return {
            "selected_model": selected_model,
            "constant_velocity": cv_metrics,
            "complex_model": complex_metrics,
            "raw_observations_preserved": len(observed_positions),
            "authority": 0,
        }


class AuditSafeguardValidator:
    """Permanent regression safeguards from AUDIT_RESPONSE.json."""

    def validate_submission_packet(self, packet: dict[str, Any]) -> None:
        forbidden = {"answer_key", "ground_truth", "correct_disposition", "reference_lines", "fact_cards"}
        present = forbidden & set(packet.keys())
        if present:
            raise GovernanceError(f"GROUND_TRUTH_LEAKAGE_DETECTED: {sorted(present)}")
        if packet.get("status") == "COMPLETED" and packet.get("open_obligations", 0) > 0:
            raise GovernanceError("OBLIGATION_RETENTION_CONFLATED_WITH_COMPLETION")
        if "source_sha256" in packet and "expected_source_sha256" in packet:
            if packet["source_sha256"] != packet["expected_source_sha256"]:
                raise GovernanceError("SOURCE_RESULT_DIGEST_MISMATCH")
