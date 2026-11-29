# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 B3 Integration R002 | Date: 2026-11-28
# Document Type: Native E0-E4 Scheduler + Five Family Adapters | Authority: ZERO
"""Build 44.9 B3 Integration R002:
  - Integrates the existing verbatim DCF-004C E0-E4 scheduler (b3_scheduler.py)
    over native case snapshots (NEVER selecting optional work from fixture family labels).
  - Executes optional checks BEFORE the next relevant investigation action:
      * U12 measurement selection BEFORE Investigation.request_information (IOU creation),
        bound directly to report['discriminator'] and consumed by IOU creation.
      * U39 conflict review / U40 memory audit / U41 progress audit BEFORE native
        L42->U42 closing qualification, bound directly into case['sab_reviews'] and
        consumed by U42.
  - Records genuine Suit authorization receipts (from closet.suit.audit_log()),
    non-null handler_status ('OK', 'DENIED', 'BUDGET_EXHAUSTED', 'ERROR'),
    producer/consumer identities, and durable E0-E4 Ledger settlement.
  - Preserves all mandatory routes, L42/U42 semantic qualification, Authority ZERO,
    and canonical activation DISABLED.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import resource
import tempfile
import time
from typing import Any, Mapping
import uuid

from build040_runtime import b3_scheduler, investigation, standalone
from contract import sab_metacognition
from contract.slot_specs import execute_typed

AGENT = "L01"
ADMIN_TOKEN = "b449-b3-r002-matched-admin-0123456789"
DEFAULT_EVENT_TS = "2026-11-28T10:00:00Z"


def _canon_sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def build_native_case_snapshot(
    case: Mapping[str, Any],
    *,
    stage: str,
    gaps: Mapping[str, Any] | None = None,
    capability_catalog: Mapping[str, Mapping[str, Any]] | None = None,
) -> b3_scheduler.Snapshot:
    """Build a DCF-004C E0-E4 Snapshot purely from native case state (NO family labels!)."""
    cid = str(case.get("case_id") or "")
    rev = int(case.get("revision", 0))
    mode = str(case.get("mode") or "joined_lower_first")

    # Evidence digest from native case inputs/outputs
    ev_digest = _canon_sha({
        "accepted_rows": (case.get("inputs") or {}).get("accepted_rows") or [],
        "outputs_len": len(case.get("outputs") or []),
        "decision_status": (case.get("decision") or {}).get("status"),
    })
    reqs = list(case.get("requirements") or [])
    pending_reqs = [r for r in reqs if r.get("disposition") == "PENDING"]
    iou_state = "PENDING" if (pending_reqs or case.get("waiting")) else "CLEAR"

    mandatory = ("L01", "L03", "L31", "U16", "L42", "U42") if mode.startswith("joined") else (
        ("L01", "L03", "L31", "L42", "U42") if mode == "lower_only" else ("L01", "U13", "U16", "L42", "U42")
    )

    routes: list[b3_scheduler.Route] = []
    predictive_alternatives = False
    disagreement = False

    if stage == "pre_iou":
        gap_map = dict(gaps or {})
        cat = dict(capability_catalog or {})
        acc_sources = set((case.get("inputs") or {}).get("acceptable_sources") or [])
        avail_feats = []
        for feat in sorted(gap_map.keys()):
            cap = cat.get(feat)
            if cap is not None:
                if cap.get("available", True) and (not acc_sources or cap.get("source") in acc_sources):
                    avail_feats.append(feat)
            else:
                avail_feats.append(feat)
        # Only schedule optional U12 when native gaps have >1 discriminating feature or catalog availability matters
        if len(avail_feats) >= 1 and (len(gap_map) > 1 or bool(cat)):
            predictive_alternatives = len(avail_feats) > 1
            routes.append(
                b3_scheduler.Route(
                    route_id="opt:u12:measurement_select",
                    slot="U12",
                    clauses=("measurement_gap",),
                    iou=True,
                    conflict=False,
                    association=False,
                    current=True,
                    useful=True,
                    cost=1,
                    cpu_ns=5_000_000,
                    wall_ns=15_000_000,
                    peak_bytes=256_000,
                    provider_calls=0,
                    dependency_digests=(ev_digest,),
                    eligibility_epoch=rev,
                )
            )
    elif stage == "pre_closing":
        dec = case.get("decision") or {}
        conflicts = list(case.get("conflicts") or [])
        mem_accesses = list(case.get("memory_accesses") or [])
        resumptions = int(case.get("resumptions", 0))
        no_progress = int(case.get("no_progress_streak", 0))

        # 1. Native conflict evidence -> schedule U39 competing-explanation review BEFORE L42/U42
        if conflicts or dec.get("status") == "CONFLICT":
            disagreement = True
            routes.append(
                b3_scheduler.Route(
                    route_id="opt:u39:conflict_review",
                    slot="U39",
                    clauses=("conflict_evidence",),
                    iou=False,
                    conflict=True,
                    association=False,
                    current=True,
                    useful=True,
                    cost=1,
                    cpu_ns=5_000_000,
                    wall_ns=15_000_000,
                    peak_bytes=256_000,
                    provider_calls=0,
                    dependency_digests=(ev_digest,),
                    eligibility_epoch=rev,
                )
            )
        # 2. Native memory accesses -> schedule U40 memory-contribution audit BEFORE L42/U42
        if mem_accesses:
            routes.append(
                b3_scheduler.Route(
                    route_id="opt:u40:memory_audit",
                    slot="U40",
                    clauses=("memory_contribution",),
                    iou=False,
                    conflict=False,
                    association=True,
                    current=True,
                    useful=True,
                    cost=1,
                    cpu_ns=5_000_000,
                    wall_ns=15_000_000,
                    peak_bytes=256_000,
                    provider_calls=0,
                    dependency_digests=(ev_digest,),
                    eligibility_epoch=rev,
                )
            )
        # 3. Native multi-revision / resumed / stalled case -> schedule U41 progress evaluation BEFORE L42/U42
        if resumptions > 0 or no_progress > 0:
            routes.append(
                b3_scheduler.Route(
                    route_id="opt:u41:progress_audit",
                    slot="U41",
                    clauses=("investigation_progress",),
                    iou=(iou_state == "PENDING"),
                    conflict=False,
                    association=False,
                    current=True,
                    useful=True,
                    cost=1,
                    cpu_ns=5_000_000,
                    wall_ns=15_000_000,
                    peak_bytes=256_000,
                    provider_calls=0,
                    dependency_digests=(ev_digest,),
                    eligibility_epoch=rev,
                )
            )

    return b3_scheduler.Snapshot(
        case=cid,
        revision=rev,
        evidence=ev_digest,
        iou_state=iou_state,
        routes=tuple(routes),
        mandatory=mandatory,
        resolved_clause=bool((case.get("decision") or {}).get("status") == "SUPPORTED"),
        predictive_alternatives=predictive_alternatives,
        prior_cross_examined=bool((case.get("sab_reviews") or {}).get("U39")),
        disagreement=disagreement,
        newly_decisive_route=None,
    )


class B3ScheduledInvestigation(investigation.Investigation):
    """Native Investigation subclass integrating the verbatim DCF-004C E0-E4
    scheduler (b3_scheduler.py) before IOU creation and before L42/U42 closing."""

    def configure_b3(
        self,
        *,
        effort_enabled: bool,
        ledger_path: Path,
        limits: b3_scheduler.Limits | None = None,
        capability_catalog: Mapping[str, Mapping[str, Any]] | None = None,
        optional_agent_id: str | None = None,
    ) -> None:
        self.b3_effort_enabled = bool(effort_enabled)
        self.b3_ledger = b3_scheduler.Ledger(str(ledger_path), limits or b3_scheduler.Limits())
        self.b3_catalog = dict(capability_catalog or {})
        self.b3_optional_agent_id = optional_agent_id or self.agent_id
        self.b3_optional_records: list[dict[str, Any]] = []

    def _suit_audit_snapshot(self) -> list[Any]:
        if hasattr(self.closet.suit, "audit_log"):
            a = self.closet.suit.audit_log
            return list(a()) if callable(a) else list(a)
        return []

    def _dispatch_optional_via_scheduler(
        self,
        case: dict[str, Any],
        *,
        stage: str,
        consumer_slot: str,
        gaps: Mapping[str, Any] | None = None,
        executor: Any,
    ) -> dict[str, Any] | None:
        """Plan via E0-E4 scheduler, reserve via Ledger inside Suit callback, execute, settle."""
        snap = build_native_case_snapshot(case, stage=stage, gaps=gaps, capability_catalog=self.b3_catalog)
        attempted = self.b3_ledger.attempted(snap.case)
        choice, plan_err = b3_scheduler.safe_recommend(
            snap, self.b3_effort_enabled,
            planner=lambda s, en: b3_scheduler.recommend(s, enabled=en, attempted=attempted),
        )
        if plan_err is not None or choice.route is None or choice.tier == 0:
            return None

        route = choice.route
        exec_id = f"{snap.case}:r{snap.revision}:{route.route_id}:{uuid.uuid4().hex[:8]}"
        audit_before = len(self._suit_audit_snapshot())
        t_wall_0 = time.perf_counter_ns()
        t_cpu_0 = time.process_time_ns()

        receipt_id = None
        reserve_reason = None
        handler_output = None
        handler_status = "OK"
        suit_receipt = None
        settlement = None

        try:
            def _suit_callback() -> dict[str, Any]:
                nonlocal receipt_id, reserve_reason
                fresh = build_native_case_snapshot(case, stage=stage, gaps=gaps, capability_catalog=self.b3_catalog)
                receipt_id, reserve_reason = self.b3_ledger._reserve_in_suit_callback(
                    snap, fresh, choice, enabled=self.b3_effort_enabled, execution=exec_id
                )
                if receipt_id is None:
                    return {"_b3_skipped": True, "reason": reserve_reason}
                return executor(route)

            handler_output = self.closet.suit.run_advisory(
                self.b3_optional_agent_id,
                {
                    "authority": 0,
                    "case_id": snap.case,
                    "revision": snap.revision,
                    "slot": route.slot,
                    "route_id": route.route_id,
                    "tier": choice.tier,
                    "consumer": consumer_slot,
                },
                _suit_callback,
            )
            audit_after = self._suit_audit_snapshot()
            if len(audit_after) > audit_before:
                last_entry = audit_after[-1]
                suit_receipt = {
                    "audit_index": len(audit_after) - 1,
                    "entry_digest": _canon_sha(last_entry),
                    "entry": json.loads(json.dumps(last_entry, default=str)),
                }

            if isinstance(handler_output, dict) and handler_output.get("_b3_skipped"):
                handler_status = "BUDGET_EXHAUSTED" if reserve_reason in ("call_budget", "resource_budget") else "SKIPPED"
                self.b3_optional_records.append({
                    "case_id": snap.case, "case_revision": snap.revision, "stage": stage,
                    "tier": choice.tier, "trigger": choice.trigger, "route_id": route.route_id,
                    "producer_slot": route.slot, "consumer_slot": consumer_slot,
                    "handler_status": handler_status, "reason": reserve_reason,
                    "suit_authorization_receipt": suit_receipt,
                    "budget_settlement": {"receipt_id": None, "phase": "UNDISPATCHED", "reason": reserve_reason},
                    "authority": 0,
                })
                return None

            wall_ns = max(0, time.perf_counter_ns() - t_wall_0)
            cpu_ns = max(0, time.process_time_ns() - t_cpu_0)
            ok = not (isinstance(handler_output, dict) and handler_output.get("status") in ("ERROR", "DENIED", "FAILED"))
            handler_status = "OK" if ok else str(handler_output.get("status"))
            exceeded = self.b3_ledger.finish(
                receipt_id, exec_id, ok,
                cpu_ns=cpu_ns, wall_ns=wall_ns, peak_bytes=0, provider_calls=0,
            )
            settlement = {
                "receipt_id": receipt_id, "execution_id": exec_id,
                "phase": "DISPATCHED_OK" if ok else "DISPATCHED_FAILED",
                "cpu_ns": cpu_ns, "wall_ns": wall_ns, "provider_calls": 0,
                "exceeded_bounds": exceeded,
            }
            producer_digest = (
                handler_output.get("digest")
                if isinstance(handler_output, dict) and handler_output.get("digest")
                else _canon_sha(handler_output)
            )
            rec = {
                "case_id": snap.case, "case_revision": snap.revision, "stage": stage,
                "tier": choice.tier, "trigger": choice.trigger, "route_id": route.route_id,
                "producer_slot": route.slot, "consumer_slot": consumer_slot,
                "producer_digest": producer_digest,
                "handler_status": handler_status,
                "suit_authorization_receipt": suit_receipt,
                "budget_settlement": settlement,
                "authority": 0,
            }
            self.b3_optional_records.append(rec)
            return {"output": handler_output, "record": rec}
        except Exception as exc:
            # Suit authorization denial or handler error: zero optional receipts created on denial
            err_name = type(exc).__name__
            handler_status = "DENIED" if "Auth" in err_name or "Permission" in err_name else "ERROR"
            if receipt_id is not None:
                self.b3_ledger.finish(receipt_id, exec_id, False, cpu_ns=0, wall_ns=0, peak_bytes=0, provider_calls=0)
            self.b3_optional_records.append({
                "case_id": snap.case, "case_revision": snap.revision, "stage": stage,
                "tier": choice.tier, "trigger": choice.trigger, "route_id": route.route_id,
                "producer_slot": route.slot, "consumer_slot": consumer_slot,
                "handler_status": handler_status, "reason": f"{err_name}: {exc}",
                "suit_authorization_receipt": None,
                "budget_settlement": {"receipt_id": receipt_id, "phase": "DENIED_NO_RECEIPT" if receipt_id is None else "DISPATCHED_FAILED"},
                "authority": 0,
            })
            return None

    def review_gaps(self, case: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        """Execute E0-E4 optional U12 measurement selection BEFORE Investigation.request_information."""
        report = super().review_gaps(case, **kwargs)
        if not getattr(self, "b3_effort_enabled", False):
            return report
        gaps = report.get("gaps") or {}
        if not gaps:
            return report

        baseline_feat = (report.get("discriminator") or {}).get("feature")
        acc_sources = set((case.get("inputs") or {}).get("acceptable_sources") or [])

        # Filter partitions by real catalog availability & authorized sources (no answer hints!)
        if self.b3_catalog:
            partitions = {
                k: gaps[k] for k in sorted(gaps.keys())
                if k in self.b3_catalog
                and self.b3_catalog[k].get("available", True)
                and (not acc_sources or self.b3_catalog[k].get("source") in acc_sources)
            }
            # Rank equivalent discrimination profiles by declared capability cost (lower cost preferred)
            if partitions:
                sorted_keys = sorted(
                    partitions.keys(),
                    key=lambda k: (int(self.b3_catalog[k].get("cost", 1)), k),
                )
                partitions = {k: partitions[k] for k in sorted_keys}
        else:
            partitions = {k: gaps[k] for k in sorted(gaps.keys())}

        if not partitions:
            return report

        def _exec_u12(_route: b3_scheduler.Route) -> dict[str, Any]:
            pref = investigation._preferred_profile(partitions)
            return execute_typed("U12", {"authority": 0, "task_id": case["case_id"]}, partitions, pref)

        dispatched = self._dispatch_optional_via_scheduler(
            case, stage="pre_iou", consumer_slot="Investigation.request_information",
            gaps=gaps, executor=_exec_u12,
        )
        if dispatched and isinstance(dispatched["output"], dict) and dispatched["output"].get("status") == "OK":
            selected = dispatched["output"]["result"]
            sel_feat = selected.get("feature")
            if sel_feat in partitions:
                dispatched["record"]["effect"] = {
                    "consumed_by": "Investigation.request_information",
                    "baseline_feature": baseline_feat,
                    "selected_feature": sel_feat,
                    "changed_measurement_selection": sel_feat != baseline_feat,
                }
                return {**report, "discriminator": selected}
        return report

    def _finalize_completion(self, case: dict[str, Any]) -> bool:
        """Execute E0-E4 optional pre-closing checks (U39/U40/U41) BEFORE native L42->U42."""
        if getattr(self, "b3_effort_enabled", False):
            cid = str(case.get("case_id") or "")
            rev = int(case.get("revision", 0))

            def _exec_pre_closing(route: b3_scheduler.Route) -> dict[str, Any]:
                if route.slot == "U39":
                    l39 = sab_metacognition.L39_unresolved_contradiction_detection(case)
                    return sab_metacognition.U39_competing_explanation_review(
                        l39, expected_case_id=cid, expected_case_revision=rev
                    )
                if route.slot == "U40":
                    accesses = list(case.get("memory_accesses") or [])
                    l40 = sab_metacognition.L40_memory_reference_examination(case, accesses)
                    return sab_metacognition.U40_memory_contribution_audit(
                        l40, accesses, expected_case_id=cid, expected_case_revision=rev
                    )
                l41 = sab_metacognition.L41_processing_stagnation_detection(case)
                return sab_metacognition.U41_investigation_progress_evaluation(
                    l41, case.get("goal"), expected_case_id=cid, expected_case_revision=rev
                )

            dispatched = self._dispatch_optional_via_scheduler(
                case, stage="pre_closing", consumer_slot="U42_final_outcome_qualification",
                executor=_exec_pre_closing,
            )
            if dispatched and isinstance(dispatched["output"], dict):
                slot_id = dispatched["record"]["producer_slot"]
                case.setdefault("sab_reviews", {})[slot_id] = {
                    **dispatched["output"],
                    "execution_mode": "b3_optional_suit_advisory",
                }
                dispatched["record"]["effect"] = {
                    "consumed_by": "U42_final_outcome_qualification",
                    "bound_to_sab_reviews": slot_id,
                    "producer_digest": dispatched["output"].get("digest"),
                }

        return super()._finalize_completion(case)


def execute_b3_r002_case(
    fixture: Mapping[str, Any],
    protocol: Mapping[str, Any],
    *,
    effort_enabled: bool,
    capability_catalog: Mapping[str, Mapping[str, Any]] | None = None,
    limits: b3_scheduler.Limits | None = None,
) -> dict[str, Any]:
    """Run one matched OFF/ON case through B3ScheduledInvestigation with full telemetry."""
    cid = str(fixture["case_id"])
    family_code = cid.split("-")[0]
    mode = str(fixture.get("mode") or "joined_lower_first")
    goal = str(fixture.get("goal") or "")
    observations = list(fixture.get("observations") or [])
    hypotheses = dict(fixture.get("hypotheses") or {})
    observed = dict(fixture.get("observed") or {})
    actions = list(protocol.get("actions") or [])
    examiner_reqs = protocol.get("examiner_execution_requirements") or {}
    auth_source = str(examiner_reqs.get("authorized_source") or "meter_0")
    event_ts = str(examiner_reqs.get("event") or DEFAULT_EVENT_TS)
    acc_sources = sorted(
        {str(o.get("source")) for o in observations if isinstance(o, Mapping) and o.get("source")}
        | {auth_source}
        | {str(c.get("source")) for c in (capability_catalog or {}).values() if c.get("source")}
    )

    optional_records: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    reopened_match = False

    cpu_start = resource.getrusage(resource.RUSAGE_SELF)
    wall_start = time.perf_counter_ns()

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        ledger_path = root / "b3_effort_ledger.sqlite3"
        blk = investigation.case_block_id(0)

        def _attach(closet: Any) -> B3ScheduledInvestigation:
            closet.suit.adapter.controller.register_block_owner(blk, AGENT, ADMIN_TOKEN)
            closet.suit.authorize_agent(
                AGENT,
                {"task.run", "memory.read", "memory.write"},
                allowed_block_ids={blk},
                max_steps=128,
                max_payload_bytes=65536,
            )
            eng = B3ScheduledInvestigation(closet, AGENT)
            eng.configure_b3(
                effort_enabled=effort_enabled,
                ledger_path=ledger_path,
                limits=limits,
                capability_catalog=capability_catalog,
            )
            return eng

        with standalone.local_runtime(root, ADMIN_TOKEN) as (_, closet, _):
            eng = _attach(closet)
            eng.start_case(
                cid, mode=mode, goal=goal,
                hypotheses=hypotheses or None, observed=observed or None,
                acceptable_sources=acc_sources,
            )
            case = eng.execute_mode(
                cid, observations=observations,
                hypotheses=hypotheses or None, observed=observed or None,
            )
            optional_records.extend(eng.b3_optional_records)

        if actions:
            with standalone.local_runtime(root, ADMIN_TOKEN) as (_, closet, _):
                eng = _attach(closet)
                case = eng.resume_after_restart(cid, 0)
                pre_status = str(case.get("status"))
                transitions.append({"op": "reopen", "status": pre_status, "revision": int(case.get("revision", 0))})
                for act in actions:
                    op = act.get("op")
                    if op == "restart":
                        transitions.append({"op": "restart_barrier", "status": str(case.get("status")), "revision": int(case.get("revision", 0))})
                    elif op == "mark_source_unavailable":
                        transitions.append({"op": "mark_source_unavailable", "source": act.get("source"), "feature": act.get("feature"), "iou_satisfied": False})
                    elif op == "deliver_reading":
                        cur_rev = int(case.get("revision", 0))
                        rel_rev = int(act.get("relative_revision", 0))
                        res = eng.receive_observation(
                            cid,
                            {
                                "observation_id": str(act.get("observation_id") or "obs-1"),
                                "feature": str(act.get("feature") or ""),
                                "source_id": str(act.get("source_id") or auth_source),
                                "conclusive": bool(act.get("conclusive", True)),
                                "value": act.get("value"),
                                "case_revision": cur_rev + rel_rev,
                                "event": event_ts,
                            },
                        )
                        case = res["case"]
                        transitions.append({
                            "op": "deliver_reading", "label": act.get("label"),
                            "relative_revision": rel_rev, "outcome": res.get("outcome"),
                            "status": str(case.get("status")), "revision": int(case.get("revision", 0)),
                        })
                optional_records.extend(eng.b3_optional_records)

        with standalone.local_runtime(root, ADMIN_TOKEN) as (_, closet, _):
            saved = _attach(closet).resume_after_restart(cid, 0)
            reopened_snap = {k: saved.get(k) for k in ("case_id", "status", "revision", "decision", "resume_point")}
            expected_snap = {k: case.get(k) for k in ("case_id", "status", "revision", "decision", "resume_point")}
            reopened_match = (reopened_snap == expected_snap)

        ledger_receipts = b3_scheduler.Ledger(str(ledger_path), limits or b3_scheduler.Limits()).receipts()

    cpu_end = resource.getrusage(resource.RUSAGE_SELF)
    wall_ns = time.perf_counter_ns() - wall_start
    u42 = (case.get("sab_reviews") or {}).get("U42") or {}
    l42 = (case.get("sab_reviews") or {}).get("L42") or {}
    dec = case.get("decision") or {}
    reqs = list(case.get("requirements") or [])
    requested_features = [r.get("required_feature") for r in reqs]

    return {
        "authority": 0,
        "case_id": cid,
        "family_code": family_code,
        "family": str(protocol.get("family") or ""),
        "mode": mode,
        "effort_enabled": effort_enabled,
        "case_status": str(case.get("status")),
        "decision_status": dec.get("status"),
        "decision_answer": dec.get("answer"),
        "revision": int(case.get("revision", 0)),
        "resume_point": case.get("resume_point"),
        "requested_features": requested_features,
        "mandatory_slot_count": len(case.get("invocations") or []),
        "mandatory_slots": [i.get("slot_id") for i in (case.get("invocations") or [])],
        "optional_effort_count": len(optional_records),
        "optional_effort_records": optional_records,
        "ledger_receipts": ledger_receipts,
        "actual_optional_consumed": any(bool(r.get("effect")) for r in optional_records),
        "l42_digest": l42.get("digest"),
        "u42_digest": u42.get("digest"),
        "u42_qualified_for_completion": u42.get("qualified_for_completion"),
        "u42_factual_completion_qualified": u42.get("factual_completion_qualified"),
        "transitions": transitions,
        "reopened_verified": reopened_match,
        "accounting": {
            "wall_ns": wall_ns,
            "cpu_user_s": round(cpu_end.ru_utime - cpu_start.ru_utime, 6),
            "cpu_system_s": round(cpu_end.ru_stime - cpu_start.ru_stime, 6),
            "rss_kib": int(cpu_end.ru_maxrss),
            "provider_calls": 0,
        },
    }
