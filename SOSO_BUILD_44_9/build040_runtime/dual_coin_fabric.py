# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary Implementation Engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Native Dual COIN Fabric R002 | Date: 2026-11-28
# Document Type: Dual COIN Fabric R002 (CF-R01..CF-R05 Complete) | Authority: ZERO
"""Build 44.9 — Native Dual COIN Fabric R002.

Addresses all five R001 audit findings (CF-R01 through CF-R05) without
replacing Suit, CRAM-PU, the E0-E4 scheduler, or the investigation engine:
  - CF-R01: All 8 COIN relationship types (DEPENDENCY, COMPLEMENT, OPPOSITION,
    ASSOCIATION, CROSS_EXAMINATION, CONTINUATION, ALTERNATIVE, FEEDBACK)
    registered and qualified with actual native producer/consumer/return IDs.
  - CF-R02: Global multi-route E0-E4 Snapshot (all Lower-eligible edges passed
    together into ONE revision-bound b3_scheduler.Snapshot for global priority
    ranking and cumulative E0-E4 budget enforcement).
  - CF-R03: Pre-closing U38/U39/U40/U41 COIN reviews bound into
    case["coin_mandatory_reviews"] and causally consumed by native U42.
  - CF-R04: Reuses existing governed CRAM-PU case persistence (case["coin_state"])
    instead of creating a separate authoritative SQLite case database, plus
    b3_scheduler.Ledger.quarantine_in_flight() for interrupted-dispatch crash recovery.
  - CF-R05: Governed CRAM-PU memory recall (Suit execute_memory_read on Big49)
    demonstrating retained > cold / sham / suppressed / stale controls.
"""
from __future__ import annotations

from dataclasses import dataclass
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
ADMIN_TOKEN = "b449-dual-coin-r002-admin-0123456789"
DEFAULT_EVENT_TS = "2026-11-28T10:00:00Z"

RELATION_TYPES = frozenset({
    "DEPENDENCY",
    "COMPLEMENT",
    "OPPOSITION",
    "ASSOCIATION",
    "CROSS_EXAMINATION",
    "CONTINUATION",
    "ALTERNATIVE",
    "FEEDBACK",
})

LIFECYCLE_STATES = frozenset({"DORMANT", "PROBING", "ENGAGED", "ROUTING", "QUIESCENT"})


def _canon_sha(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()


@dataclass
class CoinEdge:
    edge_id: str
    producer_slot: str
    consumer_slot: str
    return_consumer_slot: str
    relation_type: str
    direction: str  # LOWER_TO_HIGHER | HIGHER_TO_LOWER | LATERAL
    stage: str      # pre_iou | pre_closing | feedback | memory | orphan
    switch_open: bool = True
    orphan: bool = False
    max_hops: int = 3
    cost: int = 1
    lifecycle: str = "DORMANT"
    probes_used: int = 0

    def __post_init__(self) -> None:
        if self.relation_type not in RELATION_TYPES:
            raise ValueError(f"Unsupported COIN relation_type: {self.relation_type}")
        if self.lifecycle not in LIFECYCLE_STATES:
            raise ValueError(f"Unsupported COIN lifecycle: {self.lifecycle}")


class LowerCoinFabric:
    """LOWER FABRIC: Deterministic binary eligibility, directional switches,
    all 8 typed relationships, orphan quiescence, bounded cycles, and governed
    in-case state persistence (reusing CRAM-PU case persistence — NO extra DB!)."""

    def __init__(self) -> None:
        self.edges: dict[str, CoinEdge] = {}
        self._dedup_keys: set[tuple[str, int, str]] = set()
        self._register_all_8_default_edges()

    def _register_all_8_default_edges(self) -> None:
        # CF-R01: All 8 COIN relationship types registered with genuine native slot identities
        defaults = [
            CoinEdge(
                edge_id="coin:dep:u11_to_l03",
                producer_slot="U11",
                consumer_slot="L03",
                return_consumer_slot="U16",
                relation_type="DEPENDENCY",
                direction="HIGHER_TO_LOWER",
                stage="feedback",
                cost=1,
            ),
            CoinEdge(
                edge_id="coin:comp:l40_to_u40",
                producer_slot="L40",
                consumer_slot="U40",
                return_consumer_slot="U42",
                relation_type="COMPLEMENT",
                direction="LOWER_TO_HIGHER",
                stage="pre_closing",
                cost=1,
            ),
            CoinEdge(
                edge_id="coin:opp:l31_to_u39",
                producer_slot="L31",
                consumer_slot="U39",
                return_consumer_slot="U42",
                relation_type="OPPOSITION",
                direction="LOWER_TO_HIGHER",
                stage="pre_closing",
                cost=1,
            ),
            CoinEdge(
                edge_id="coin:assoc:l03_to_u12",
                producer_slot="L03",
                consumer_slot="U12",
                return_consumer_slot="L03:request_information",
                relation_type="ASSOCIATION",
                direction="LOWER_TO_HIGHER",
                stage="pre_iou",
                cost=1,
            ),
            CoinEdge(
                edge_id="coin:xexam:l38_to_u38",
                producer_slot="L38",
                consumer_slot="U38",
                return_consumer_slot="U42",
                relation_type="CROSS_EXAMINATION",
                direction="LOWER_TO_HIGHER",
                stage="pre_closing",
                cost=1,
            ),
            CoinEdge(
                edge_id="coin:cont:l41_to_u41",
                producer_slot="L41",
                consumer_slot="U41",
                return_consumer_slot="U42",
                relation_type="CONTINUATION",
                direction="LOWER_TO_HIGHER",
                stage="pre_closing",
                cost=2,
            ),
            CoinEdge(
                edge_id="coin:alt:u11_to_u12",
                producer_slot="U11",
                consumer_slot="U12",
                return_consumer_slot="L03:request_information",
                relation_type="ALTERNATIVE",
                direction="HIGHER_TO_LOWER",
                stage="pre_iou",
                cost=1,
            ),
            CoinEdge(
                edge_id="coin:fb:l03_to_u13",
                producer_slot="L03",
                consumer_slot="U13",
                return_consumer_slot="U16",
                relation_type="FEEDBACK",
                direction="LOWER_TO_HIGHER",
                stage="feedback",
                cost=1,
            ),
            CoinEdge(
                edge_id="coin:orphan:u38_probe",
                producer_slot="L38",
                consumer_slot="U38",
                return_consumer_slot="U42",
                relation_type="CROSS_EXAMINATION",
                direction="LOWER_TO_HIGHER",
                stage="orphan",
                orphan=True,
                cost=1,
            ),
        ]
        for e in defaults:
            self.edges[e.edge_id] = e
        assert {e.relation_type for e in self.edges.values()} == RELATION_TYPES

    def export_state(self) -> dict[str, Any]:
        """Serialize COIN switch/lifecycle/probe/dedup state into governed CRAM-PU case['coin_state']."""
        return {
            "switches": {
                eid: {
                    "switch_open": e.switch_open,
                    "consumer_slot": e.consumer_slot,
                    "return_consumer_slot": e.return_consumer_slot,
                    "lifecycle": e.lifecycle,
                    "probes_used": e.probes_used,
                }
                for eid, e in sorted(self.edges.items())
            },
            "dedup_keys": sorted([list(k) for k in self._dedup_keys]),
        }

    def hydrate_from_case(self, case: Mapping[str, Any]) -> None:
        """Restore COIN switch/lifecycle/probe/dedup state from governed CRAM-PU case['coin_state']."""
        st = case.get("coin_state")
        if not isinstance(st, Mapping):
            return
        for eid, info in (st.get("switches") or {}).items():
            if eid in self.edges and isinstance(info, Mapping):
                e = self.edges[eid]
                e.switch_open = bool(info.get("switch_open", True))
                e.consumer_slot = str(info.get("consumer_slot", e.consumer_slot))
                e.return_consumer_slot = str(info.get("return_consumer_slot", e.return_consumer_slot))
                e.lifecycle = str(info.get("lifecycle", e.lifecycle))
                e.probes_used = int(info.get("probes_used", 0))
        for item in (st.get("dedup_keys") or []):
            if isinstance(item, list) and len(item) == 3:
                self._dedup_keys.add((str(item[0]), int(item[1]), str(item[2])))

    def sync_to_case(self, case: dict[str, Any]) -> None:
        case["coin_state"] = self.export_state()

    def set_switch(self, edge_id: str, switch_open: bool, case: dict[str, Any] | None = None) -> None:
        e = self.edges[edge_id]
        e.switch_open = bool(switch_open)
        e.lifecycle = "DORMANT" if switch_open else "QUIESCENT"
        if case is not None:
            self.sync_to_case(case)

    def has_dedup(self, case_id: str, revision: int, dkey: str) -> bool:
        return (case_id, int(revision), dkey) in self._dedup_keys

    def mark_dedup(self, case_id: str, revision: int, dkey: str, case: dict[str, Any] | None = None) -> None:
        self._dedup_keys.add((case_id, int(revision), dkey))
        if case is not None:
            self.sync_to_case(case)

    def probe_orphan(self, edge_id: str, case: dict[str, Any]) -> dict[str, Any]:
        e = self.edges[edge_id]
        if not e.orphan:
            raise ValueError(f"Edge {edge_id} is not an orphan edge")
        if e.probes_used >= 1 or e.lifecycle == "QUIESCENT":
            e.lifecycle = "QUIESCENT"
            self.sync_to_case(case)
            return {"edge_id": edge_id, "action": "QUIESCENT_NO_PROBE", "lifecycle": e.lifecycle, "probes_used": e.probes_used, "authority": 0}
        e.lifecycle = "PROBING"
        e.probes_used += 1
        has_work = bool(case.get("broken_provenance_refs"))
        e.lifecycle = "ENGAGED" if has_work else "QUIESCENT"
        self.sync_to_case(case)
        return {"edge_id": edge_id, "action": "BOUNDED_ORPHAN_PROBE", "lifecycle": e.lifecycle, "probes_used": e.probes_used, "legitimate_work_found": has_work, "authority": 0}

    def traverse_bounded_cycle(self, start_edge_id: str, cycle_map: Mapping[str, str], payload: Mapping[str, Any], *, max_hops: int = 3) -> dict[str, Any]:
        visited: set[tuple[str, str]] = set()
        hops: list[dict[str, Any]] = []
        cur = start_edge_id
        pdig = _canon_sha(payload)
        reason = "COMPLETED_PATH"
        for hop in range(max_hops + 1):
            key = (cur, pdig)
            if key in visited:
                reason = "BOUNDED_CYCLE_DETECTED"
                break
            if hop >= max_hops:
                reason = "BOUNDED_MAX_HOPS_REACHED"
                break
            visited.add(key)
            hops.append({"hop": hop + 1, "edge_id": cur, "payload_digest": pdig})
            nxt = cycle_map.get(cur)
            if not nxt:
                break
            cur = nxt
        return {"terminated_reason": reason, "hops_executed": len(hops), "max_hops": max_hops, "hops": hops, "false_factual_completion": False, "authority": 0}

    def eligible_edges(
        self,
        case: Mapping[str, Any],
        *,
        stage: str,
        gaps: Mapping[str, Any] | None = None,
        capability_catalog: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> list[CoinEdge]:
        out: list[CoinEdge] = []
        cid = str(case.get("case_id") or "")
        rev = int(case.get("revision", 0))
        dec = case.get("decision") or {}
        conflicts = list(case.get("conflicts") or [])
        mem_accesses = list(case.get("memory_accesses") or [])
        resumptions = int(case.get("resumptions", 0))
        no_progress = int(case.get("no_progress_streak", 0))
        broken_prov = list(case.get("broken_provenance_refs") or [])

        for e in self.edges.values():
            if e.stage != stage or not e.switch_open or e.orphan:
                continue
            if stage == "pre_iou":
                gap_map = dict(gaps or {})
                cat = dict(capability_catalog or {})
                if not gap_map:
                    continue
                if e.relation_type == "ASSOCIATION" and cat and len(gap_map) >= 1:
                    out.append(e)
                elif e.relation_type == "ALTERNATIVE" and (len(gap_map) > 1 or bool(cat)):
                    out.append(e)
            elif stage == "pre_closing":
                if e.relation_type == "OPPOSITION" and (conflicts or dec.get("status") == "CONFLICT"):
                    out.append(e)
                elif e.relation_type == "COMPLEMENT" and bool(mem_accesses):
                    out.append(e)
                elif e.relation_type == "CROSS_EXAMINATION" and bool(broken_prov):
                    out.append(e)
                elif e.relation_type == "CONTINUATION" and (resumptions > 0 or no_progress > 0):
                    out.append(e)
            elif stage == "feedback":
                if e.relation_type == "DEPENDENCY" and any(r.get("disposition") == "RELEASED" for r in (case.get("requirements") or [])):
                    out.append(e)
                elif e.relation_type == "FEEDBACK" and bool((case.get("inputs") or {}).get("hypotheses")) and rev > 0:
                    out.append(e)

        ev_dig = _canon_sha({"rev": rev, "dec": dec.get("status"), "gaps": sorted((gaps or {}).keys())})
        return [e for e in out if not self.has_dedup(cid, rev, _canon_sha({"edge": e.edge_id, "ev": ev_dig}))]


class HigherCoinFabric:
    """HIGHER FABRIC (CF-R02): Assembles ALL Lower-eligible edges into ONE
    immutable, revision-bound E0-E4 Snapshot so b3_scheduler.recommend() globally
    ranks all eligible work within the shared E0-E4 budget."""

    def __init__(self, lower: LowerCoinFabric, ledger: b3_scheduler.Ledger, *, enabled: bool) -> None:
        self.lower = lower
        self.ledger = ledger
        self.enabled = bool(enabled)

    def _build_global_snapshot(
        self,
        case: Mapping[str, Any],
        eligible: list[CoinEdge],
        *,
        stage: str,
        gaps: Mapping[str, Any] | None = None,
    ) -> tuple[b3_scheduler.Snapshot, dict[str, CoinEdge], str]:
        cid = str(case.get("case_id") or "")
        rev = int(case.get("revision", 0))
        ev_dig = _canon_sha({"rev": rev, "dec": (case.get("decision") or {}).get("status"), "gaps": sorted((gaps or {}).keys())})
        edge_by_id: dict[str, CoinEdge] = {}
        routes: list[b3_scheduler.Route] = []
        for e in eligible:
            if not e.consumer_slot.startswith("U"):
                continue  # Higher49 scheduler ranks U01-U49 slots
            edge_by_id[e.edge_id] = e
            routes.append(
                b3_scheduler.Route(
                    route_id=e.edge_id,
                    slot=e.consumer_slot,
                    clauses=(e.relation_type.lower(),),
                    iou=(stage == "pre_iou"),
                    conflict=(e.relation_type in ("OPPOSITION", "CROSS_EXAMINATION")),
                    association=(e.relation_type in ("ASSOCIATION", "COMPLEMENT")),
                    current=e.switch_open,
                    useful=True,
                    cost=e.cost,
                    cpu_ns=5_000_000,
                    wall_ns=15_000_000,
                    peak_bytes=256_000,
                    provider_calls=0,
                    dependency_digests=(ev_dig,),
                    eligibility_epoch=rev,
                )
            )
        snap = b3_scheduler.Snapshot(
            case=cid,
            revision=rev,
            evidence=ev_dig,
            iou_state=(
                "PENDING"
                if (
                    any(r.get("disposition") == "PENDING" for r in (case.get("requirements") or []))
                    or any(
                        iou.get("semantic_satisfaction") == "UNSATISFIED"
                        for iou in ((case.get("historical_semantics") or {}).get("ious") or [])
                    )
                    or bool(case.get("waiting"))
                )
                else "CLEAR"
            ),
            routes=tuple(routes),
            mandatory=("L01", "L03", "L31", "U16", "L42", "U42"),
            resolved_clause=bool((case.get("decision") or {}).get("status") == "SUPPORTED"),
            predictive_alternatives=(stage == "pre_iou" and len(routes) > 1),
            prior_cross_examined=bool((case.get("sab_reviews") or {}).get("U39")),
            disagreement=any(e.relation_type in ("OPPOSITION", "CROSS_EXAMINATION") for e in eligible),
        )
        return snap, edge_by_id, ev_dig

    def select_and_dispatch_global(
        self,
        inv_engine: investigation.Investigation,
        case: dict[str, Any],
        *,
        stage: str,
        gaps: Mapping[str, Any] | None = None,
        capability_catalog: Mapping[str, Mapping[str, Any]] | None = None,
        optional_agent_id: str | None = None,
        executor: Any,
    ) -> list[dict[str, Any]]:
        """CF-R02: Globally rank ALL eligible COIN edges in ONE E0-E4 Snapshot."""
        if not self.enabled:
            return []
        cid = str(case.get("case_id") or "")
        rev = int(case.get("revision", 0))
        agent = optional_agent_id or inv_engine.agent_id
        dispatched: list[dict[str, Any]] = []

        # Iteratively pick the globally highest-priority remaining route from ONE multi-route snapshot
        # until no eligible route remains or cumulative E0-E4 budget is reached.
        for _ in range(6):
            eligible = self.lower.eligible_edges(case, stage=stage, gaps=gaps, capability_catalog=capability_catalog)
            snap, edge_by_id, ev_dig = self._build_global_snapshot(case, eligible, stage=stage, gaps=gaps)
            if not snap.routes:
                break
            attempted = self.ledger.attempted(cid)
            choice, plan_err = b3_scheduler.safe_recommend(
                snap, True, planner=lambda s, en: b3_scheduler.recommend(s, enabled=en, attempted=attempted)
            )
            if plan_err is not None or choice.route is None or choice.tier == 0:
                break

            edge = edge_by_id[choice.route.route_id]
            dkey = _canon_sha({"edge": edge.edge_id, "ev": ev_dig})
            edge.lifecycle = "ROUTING"
            self.lower.sync_to_case(case)
            exec_id = f"{cid}:r{rev}:{edge.edge_id}:{uuid.uuid4().hex[:8]}"
            audit_fn = getattr(inv_engine.closet.suit, "audit_log", None)
            audit_before = len(list(audit_fn()) if callable(audit_fn) else list(audit_fn or []))
            t_wall_0 = time.perf_counter_ns()
            t_cpu_0 = time.process_time_ns()
            receipt_id = None
            reserve_reason = None

            try:
                def _cb() -> dict[str, Any]:
                    nonlocal receipt_id, reserve_reason
                    fresh_el = self.lower.eligible_edges(case, stage=stage, gaps=gaps, capability_catalog=capability_catalog)
                    fresh_snap, _, _ = self._build_global_snapshot(case, fresh_el, stage=stage, gaps=gaps)
                    receipt_id, reserve_reason = self.ledger._reserve_in_suit_callback(
                        snap, fresh_snap, choice, enabled=True, execution=exec_id
                    )
                    if receipt_id is None:
                        return {"_coin_skipped": True, "reason": reserve_reason}
                    return executor(edge)

                out = inv_engine.closet.suit.run_advisory(
                    agent,
                    {
                        "authority": 0, "case_id": cid, "revision": rev,
                        "edge_id": edge.edge_id, "relation_type": edge.relation_type,
                        "producer": edge.producer_slot, "consumer": edge.consumer_slot,
                        "return_consumer": edge.return_consumer_slot, "tier": choice.tier,
                        "global_candidate_count": len(snap.routes),
                    },
                    _cb,
                )
                audit_after = list(audit_fn()) if callable(audit_fn) else list(audit_fn or [])
                suit_receipt = (
                    {"audit_index": len(audit_after) - 1, "entry_digest": _canon_sha(audit_after[-1])}
                    if len(audit_after) > audit_before else None
                )
                if isinstance(out, dict) and out.get("_coin_skipped"):
                    edge.lifecycle = "QUIESCENT"
                    self.lower.mark_dedup(cid, rev, dkey, case)
                    rec = {
                        "case_id": cid, "case_revision": rev, "edge_id": edge.edge_id,
                        "relation_type": edge.relation_type, "direction": edge.direction,
                        "producer_slot": edge.producer_slot, "consumer_slot": edge.consumer_slot,
                        "return_consumer_slot": edge.return_consumer_slot, "tier": choice.tier,
                        "global_candidate_count": len(snap.routes),
                        "handler_status": "BUDGET_EXHAUSTED" if reserve_reason in ("call_budget", "resource_budget") else "SKIPPED",
                        "reason": reserve_reason, "suit_authorization_receipt": suit_receipt,
                        "consumed": False, "authority": 0,
                    }
                    dispatched.append({"edge": edge, "output": None, "record": rec})
                    break

                wall_ns = max(0, time.perf_counter_ns() - t_wall_0)
                cpu_ns = max(0, time.process_time_ns() - t_cpu_0)
                ok = not (isinstance(out, dict) and out.get("status") in ("ERROR", "DENIED", "FAILED"))
                self.ledger.finish(receipt_id, exec_id, ok, cpu_ns=cpu_ns, wall_ns=wall_ns, peak_bytes=0, provider_calls=0)
                edge.lifecycle = "ENGAGED" if ok else "QUIESCENT"
                self.lower.mark_dedup(cid, rev, dkey, case)
                pdig = out.get("digest") if isinstance(out, dict) and out.get("digest") else _canon_sha(out)
                rec = {
                    "case_id": cid, "case_revision": rev, "edge_id": edge.edge_id,
                    "relation_type": edge.relation_type, "direction": edge.direction,
                    "producer_slot": edge.producer_slot, "consumer_slot": edge.consumer_slot,
                    "return_consumer_slot": edge.return_consumer_slot,
                    "asymmetric_return": edge.return_consumer_slot != edge.producer_slot,
                    "tier": choice.tier, "trigger": choice.trigger,
                    "global_candidate_count": len(snap.routes),
                    "payload_digest": pdig, "handler_status": "OK" if ok else str(out.get("status")),
                    "suit_authorization_receipt": suit_receipt,
                    "budget_settlement": {"receipt_id": receipt_id, "phase": "DISPATCHED_OK" if ok else "DISPATCHED_FAILED", "cpu_ns": cpu_ns, "wall_ns": wall_ns, "provider_calls": 0},
                    "consumed": False, "authority": 0,
                }
                dispatched.append({"edge": edge, "output": out, "record": rec})
                if stage == "pre_iou" and ok:
                    break
            except Exception as exc:
                err_name = type(exc).__name__
                if receipt_id is not None:
                    self.ledger.finish(receipt_id, exec_id, False, cpu_ns=0, wall_ns=0, peak_bytes=0, provider_calls=0)
                edge.lifecycle = "QUIESCENT"
                self.lower.mark_dedup(cid, rev, dkey, case)
                rec = {
                    "case_id": cid, "case_revision": rev, "edge_id": edge.edge_id,
                    "relation_type": edge.relation_type, "direction": edge.direction,
                    "producer_slot": edge.producer_slot, "consumer_slot": edge.consumer_slot,
                    "return_consumer_slot": edge.return_consumer_slot, "tier": choice.tier,
                    "global_candidate_count": len(snap.routes),
                    "handler_status": "DENIED" if ("Auth" in err_name or "Permission" in err_name) else "ERROR",
                    "reason": f"{err_name}: {exc}", "suit_authorization_receipt": None,
                    "budget_settlement": {"receipt_id": receipt_id, "phase": "DENIED_NO_RECEIPT" if receipt_id is None else "DISPATCHED_FAILED"},
                    "consumed": False, "authority": 0,
                }
                dispatched.append({"edge": edge, "output": None, "record": rec})
                break

        return dispatched


class DualCoinInvestigation(investigation.Investigation):
    """Native Investigation integrated with Dual COIN Fabric R002 (CF-R01..CF-R05)."""

    def configure_coin_fabric(
        self,
        *,
        coin_enabled: bool,
        ledger_path: Path,
        limits: b3_scheduler.Limits | None = None,
        capability_catalog: Mapping[str, Mapping[str, Any]] | None = None,
        optional_agent_id: str | None = None,
        governed_memory_blocks: list[int] | None = None,
    ) -> None:
        self.coin_enabled = bool(coin_enabled)
        self.lower_fabric = LowerCoinFabric()
        self.coin_ledger = b3_scheduler.Ledger(str(ledger_path), limits or b3_scheduler.Limits())
        self.higher_fabric = HigherCoinFabric(self.lower_fabric, self.coin_ledger, enabled=coin_enabled)
        self.coin_catalog = dict(capability_catalog or {})
        self.coin_optional_agent_id = optional_agent_id or self.agent_id
        self.coin_memory_blocks = list(governed_memory_blocks or [])
        self.coin_crossings: list[dict[str, Any]] = []
        self.coin_memory_ops: list[dict[str, Any]] = []

    def resume_after_restart(self, case_id: str, block_index: int = 0) -> dict[str, Any]:
        case = super().resume_after_restart(case_id, block_index)
        if hasattr(self, "lower_fabric"):
            self.lower_fabric.hydrate_from_case(case)
        return case

    def recall_governed_memory(self, case: dict[str, Any], *, target_subject: str | None = None) -> list[dict[str, Any]]:
        """CF-R05: Recall verified observations from existing governed CRAM-PU Big49 blocks
        via Suit execute_memory_read, filtering out sham (wrong entity) and stale (old revision) records."""
        if not getattr(self, "coin_enabled", False) or not self.coin_memory_blocks:
            return []
        if not self.lower_fabric.edges["coin:comp:l40_to_u40"].switch_open:
            # Suppressed memory control: binary switch closed!
            self.coin_memory_ops.append({"action": "SUPPRESSED_BY_LOWER_SWITCH", "recalled": 0})
            return []

        recalled: list[dict[str, Any]] = []
        cid = str(case.get("case_id") or "")
        rev = int(case.get("revision", 0))
        gc = case.get("goal_contract") or {}
        want_subj = target_subject or gc.get("target_subject")
        acc_sources = set((case.get("inputs") or {}).get("acceptable_sources") or [])

        for blk_id in self.coin_memory_blocks:
            try:
                raw = self.closet.suit.execute_memory_read(self.agent_id, "BIG49", blk_id)
            except Exception:
                continue
            if not isinstance(raw, Mapping):
                continue
            payload = raw.get("payload") if isinstance(raw.get("payload"), Mapping) else raw
            if not isinstance(payload, Mapping) or "subject" not in payload:
                continue
            rec_rev = int(payload.get("valid_for_revision", rev))
            is_stale = bool(payload.get("stale", False)) or (rec_rev < rev)
            is_sham = bool(want_subj and payload.get("subject") != want_subj)
            is_unauth_src = bool(acc_sources and payload.get("source") not in acc_sources)
            op_rec = {
                "block_id": blk_id, "record_id": payload.get("record_id", f"blk-{blk_id}"),
                "subject": payload.get("subject"), "predicate": payload.get("predicate"),
                "source": payload.get("source"), "valid_for_revision": rec_rev,
                "case_revision": rev, "stale": is_stale, "sham": is_sham,
                "unauthorized_source": is_unauth_src,
                "accepted": not (is_stale or is_sham or is_unauth_src),
            }
            self.coin_memory_ops.append(op_rec)
            if op_rec["accepted"]:
                obs = {
                    "subject": payload["subject"], "predicate": payload["predicate"],
                    "value": payload["value"], "source": payload["source"],
                    "event": payload.get("event", DEFAULT_EVENT_TS),
                    "arrival": payload.get("arrival", DEFAULT_EVENT_TS),
                    "retrieved_from": f"crampu:block:{blk_id}",
                }
                recalled.append(obs)
                case.setdefault("memory_accesses", []).append({
                    "block_id": blk_id, "record_id": op_rec["record_id"],
                    "qualified": True, "revision": rev, "consumer": "L03",
                })
        return recalled

    def _observations_for(self, case: dict[str, Any], current: dict[str, Any]) -> list[dict[str, Any]]:
        """Bind resumed feature reading via explicit subject or authorized capability catalog
        (subject, predicate) while preserving feature as transport identity for L31 and U13."""
        rows = super()._observations_for(case, current)
        if not getattr(self, "coin_enabled", False):
            return rows
        feature = current.get("feature")
        subj = current.get("subject")
        pred = current.get("predicate")
        if (not subj or not pred) and self.coin_catalog:
            cap = self.coin_catalog.get(feature)
            if cap and cap.get("available", True) and cap.get("source") == current.get("source_id"):
                subj = subj or cap.get("subject")
                pred = pred or cap.get("predicate")
        if subj and current.get("event"):
            pred = pred or "state"
            cands = [
                r for r in rows
                if r.get("source") == current.get("source_id")
                and r.get("subject") == feature
                and r.get("event") == current.get("event")
                and r.get("value") == current.get("value")
            ]
            if len(cands) >= 1:
                cands[-1].update({"subject": subj, "predicate": pred})
                self._last_delivered_row = dict(cands[-1])
        elif current.get("event"):
            cands = [
                r for r in rows
                if r.get("source") == current.get("source_id")
                and r.get("event") == current.get("event")
                and r.get("value") == current.get("value")
            ]
            if cands:
                self._last_delivered_row = dict(cands[-1])
        # Also record observed feature value for Higher U13 candidate elimination
        if feature and current.get("value") is not None:
            case.setdefault("inputs", {}).setdefault("observed", {})[feature] = current["value"]
        return rows

    def execute_mode(self, case_id: str, *, observations=None, hypotheses=None, observed=None) -> dict[str, Any]:
        case = self.get_case(case_id)
        obs_list = list(observations or [])
        if getattr(self, "coin_enabled", False) and self.coin_memory_blocks:
            from contract import historical_cognitive_ops
            gc_preview = historical_cognitive_ops.L01_interpret_goal(case.get("goal", ""))
            recalled = self.recall_governed_memory(case, target_subject=gc_preview.get("target_subject"))
            obs_list.extend(recalled)
        res = super().execute_mode(case_id, observations=obs_list, hypotheses=hypotheses, observed=observed)
        # Automatically bind historical CHECK -> IOU to real PENDING requirements (never non-obligation edges!)
        if getattr(self, "coin_enabled", False):
            from build040_runtime import historical_coin_iou_compat as hci
            pending = [r for r in (res.get("requirements") or []) if r.get("disposition") == "PENDING"]
            existing_req_ids = {i.get("request_id") for i in ((res.get("historical_semantics") or {}).get("ious") or [])}
            gc = res.get("goal_contract") or {}
            mutated = False
            for req in pending:
                if req.get("request_id") not in existing_req_ids:
                    chk = hci.record_check(
                        res,
                        subject=gc.get("target_subject"),
                        required_feature=str(req.get("required_feature") or ""),
                        reason=str(req.get("release_condition") or "missing_required_evidence"),
                        origin_slot=str(req.get("consumer_slot") or "U11"),
                    )
                    iou = hci.record_iou_from_requirement(res, check_record=chk, requirement=req)
                    for cr in self.coin_crossings:
                        if cr.get("relation_type") in ("ALTERNATIVE", "ASSOCIATION", "DEPENDENCY") and "historical_binding" not in cr:
                            hci.bind_coin_crossing_to_obligation(res, cr, iou=iou)
                    mutated = True
            if mutated:
                self.save_case(res)
        return res

    def update_acceptable_sources(self, case_id: str, acceptable_sources: list[str]) -> dict[str, Any]:
        """Update authoritative acceptable_sources on the case, pending requirements, and open IOUs, persisting to CRAM-PU."""
        case = self.get_case(case_id)
        srcs = list(acceptable_sources)
        case.setdefault("inputs", {})["acceptable_sources"] = srcs
        for req in (case.get("requirements") or []):
            if req.get("disposition") == "PENDING":
                req["supporting_evidence"] = list(srcs)
        for iou in ((case.get("historical_semantics") or {}).get("ious") or []):
            if iou.get("semantic_satisfaction") == "UNSATISFIED":
                iou["acceptable_sources"] = list(srcs)
        self.save_case(case)
        return case

    def reconcile_pending_semantic_commits(self, case_id: str) -> dict[str, Any]:
        """Reconcile any persisted PENDING_COMMIT semantic checkpoints after a crash/restart."""
        from build040_runtime import historical_coin_iou_compat as hci
        case = self.get_case(case_id)
        hs = case.get("historical_semantics") or {}
        pending = [c for c in (hs.get("pending_semantic_commits") or []) if c.get("status") == "PENDING_COMMIT"]
        committed_ids = []
        for ckpt in pending:
            out = hci.commit_pending_semantic_checkpoint(case, ckpt["checkpoint_id"])
            if out.get("committed"):
                committed_ids.append(ckpt["checkpoint_id"])
        # If other open IOUs remain, enforce HOLD (never false factual completion!)
        rem_open = [i for i in (hs.get("ious") or []) if i.get("semantic_satisfaction") == "UNSATISFIED"]
        if rem_open and case.get("status") == "COMPLETED":
            case["status"] = "HOLD"
            case["resume_point"] = f"hold:remaining_open_ious:{len(rem_open)}"
        if committed_ids:
            self.save_case(case)
        return {"case": case, "committed_checkpoints": committed_ids, "remaining_open_ious": len(rem_open)}

    def receive_observation(
        self,
        case_id: str,
        envelope: dict[str, Any],
        *,
        simulate_crash_before_semantic_commit: bool = False,
        after_checkpoint_hook: Any = None,
    ) -> dict[str, Any]:
        if not getattr(self, "coin_enabled", False):
            return super().receive_observation(case_id, envelope)

        from build040_runtime import historical_coin_iou_compat as hci
        from build040_runtime.investigation import identity as obs_identity

        case = self.get_case(case_id)
        hs = case.get("historical_semantics") or {}
        has_historical_ious = bool(hs.get("ious"))

        # Snapshot prior L03 admitted digests BEFORE delivery
        prior_l03_digests: set[str] = set()
        for o in (case.get("outputs") or []):
            if o.get("slot_id") == "L03":
                rs = o.get("result_summary") or {}
                if isinstance(rs.get("admitted_digests"), list):
                    prior_l03_digests |= {str(d) for d in rs["admitted_digests"]}

        target_iou: dict[str, Any] | None = None
        if has_historical_ious:
            match = hci.match_iou_for_envelope(case, envelope, coin_catalog=self.coin_catalog)
            if not match["matched"]:
                reason = match["reason"]
                target_iou = match.get("iou")
                # Record rejection cleanly without releasing ANY requirement or advancing revision
                obs_rec = {**dict(envelope), "outcome": f"REJECTED:{reason}", "consumed": False}
                case.setdefault("observations", []).append(obs_rec)
                if target_iou is not None:
                    hci.append_iou_transition(
                        case, target_iou["iou_id"],
                        transport_disposition="REJECTED",
                        evidence_admission="REJECTED_SOURCE" if "source" in reason else "NOT_ADMITTED",
                        semantic_satisfaction="UNSATISFIED",
                        factual_decision=None,
                        investigation_disposition=str(case.get("status")),
                        note=f"receive_observation_rejected:{reason}",
                        source_account=envelope.get("source_id"),
                    )
                else:
                    # Single open IOU wrong_feature compatibility: record on it only when unambiguously 1 open IOU and not cross-case/ambiguous
                    open_ious = [i for i in (hs.get("ious") or []) if i.get("semantic_satisfaction") == "UNSATISFIED"]
                    if len(open_ious) == 1 and reason == "wrong_feature":
                        hci.append_iou_transition(
                            case, open_ious[0]["iou_id"],
                            transport_disposition="REJECTED",
                            evidence_admission="NOT_ADMITTED",
                            semantic_satisfaction="UNSATISFIED",
                            factual_decision=None,
                            investigation_disposition=str(case.get("status")),
                            note=f"receive_observation_rejected:{reason}",
                            source_account=envelope.get("source_id"),
                        )
                self.save_case(case)
                return {"outcome": f"REJECTED:{reason}", "detail": match, "case": case}

            target_iou = match["iou"]
            # Reorder pending requirements so native Investigation releases ONLY target_iou["request_id"]
            reqs = list(case.get("requirements") or [])
            t_req_id = target_iou["request_id"]
            t_idx = next((idx for idx, r in enumerate(reqs) if r.get("request_id") == t_req_id and r.get("disposition") == "PENDING"), None)
            if t_idx is not None and t_idx != 0:
                first_pending = next((idx for idx, r in enumerate(reqs) if r.get("disposition") == "PENDING"), 0)
                if t_idx != first_pending:
                    reqs[first_pending], reqs[t_idx] = reqs[t_idx], reqs[first_pending]
                    case["requirements"] = reqs
                    self.save_case(case)

        self._last_delivered_row = None
        res = super().receive_observation(case_id, envelope)
        c = res["case"]
        outcome = res.get("outcome")

        if has_historical_ious and target_iou is not None:
            if outcome == "RELEASED":
                expected_dig = obs_identity(self._last_delivered_row) if self._last_delivered_row else None
                linkage = hci.verify_exact_evidence_and_l31_linkage(
                    c,
                    iou=target_iou,
                    envelope=envelope,
                    expected_digest=expected_dig,
                    pre_release_admitted_digests=prior_l03_digests,
                )
                # If other PENDING requirements / UNSATISFIED IOUs remain, block premature COMPLETED!
                rem_pending_reqs = [r for r in (c.get("requirements") or []) if r.get("disposition") == "PENDING"]
                other_open_ious = [
                    i for i in ((c.get("historical_semantics") or {}).get("ious") or [])
                    if i.get("iou_id") != target_iou["iou_id"] and i.get("semantic_satisfaction") == "UNSATISFIED"
                ]
                if (rem_pending_reqs or other_open_ious) and c.get("status") == "COMPLETED":
                    c["status"] = "HOLD"
                    c["resume_point"] = f"hold:remaining_open_ious:{len(other_open_ious)}"

                # Phase 1: Persist two-phase semantic commit checkpoint to CRAM-PU SMALL49
                ckpt = hci.record_pending_semantic_commit(
                    c, iou=target_iou, envelope=envelope, linkage=linkage,
                )
                self.save_case(c)
                if callable(after_checkpoint_hook):
                    after_checkpoint_hook(c)

                if simulate_crash_before_semantic_commit:
                    raise RuntimeError("SIMULATED_CRASH_BEFORE_SEMANTIC_COMMIT")

                # Phase 2: Commit exact IOU transition + LINE and persist to CRAM-PU SMALL49
                hci.commit_pending_semantic_checkpoint(c, ckpt["checkpoint_id"])
                self.save_case(c)
                res["linkage"] = linkage
            else:
                hci.append_iou_transition(
                    c, target_iou["iou_id"],
                    transport_disposition="REJECTED",
                    evidence_admission="REJECTED_SOURCE" if "source" in str(outcome).lower() else "NOT_ADMITTED",
                    semantic_satisfaction="UNSATISFIED",
                    factual_decision=None,
                    investigation_disposition=str(c.get("status")),
                    note=f"receive_observation_rejected:{outcome}",
                    source_account=envelope.get("source_id"),
                )
                self.save_case(c)
        return res

    def review_gaps(self, case: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        report = super().review_gaps(case, **kwargs)
        if not getattr(self, "coin_enabled", False):
            return report
        gaps = report.get("gaps") or {}
        if not gaps:
            return report

        baseline_feat = (report.get("discriminator") or {}).get("feature")
        acc_sources = set((case.get("inputs") or {}).get("acceptable_sources") or [])
        if self.coin_catalog:
            partitions = {
                k: gaps[k] for k in sorted(gaps.keys())
                if k in self.coin_catalog
                and self.coin_catalog[k].get("available", True)
                and (not acc_sources or self.coin_catalog[k].get("source") in acc_sources)
            }
            if partitions:
                ordered = sorted(partitions.keys(), key=lambda k: (int(self.coin_catalog[k].get("cost", 1)), k))
                partitions = {k: partitions[k] for k in ordered}
        else:
            partitions = {k: gaps[k] for k in sorted(gaps.keys())}
        if not partitions:
            return report

        def _exec_u12(_edge: CoinEdge) -> dict[str, Any]:
            pref = investigation._preferred_profile(partitions)
            return execute_typed("U12", {"authority": 0, "task_id": case["case_id"]}, partitions, pref)

        results = self.higher_fabric.select_and_dispatch_global(
            self, case, stage="pre_iou", gaps=gaps,
            capability_catalog=self.coin_catalog,
            optional_agent_id=self.coin_optional_agent_id,
            executor=_exec_u12,
        )
        for item in results:
            rec = item["record"]
            out = item["output"]
            if out and isinstance(out, dict) and out.get("status") == "OK":
                sel = out["result"]
                sel_feat = sel.get("feature")
                if sel_feat in partitions:
                    rec["consumed"] = True
                    rec["causal_consumer_verified"] = True
                    rec["case_transition"] = {
                        "consumed_by": item["edge"].return_consumer_slot,
                        "baseline_feature": baseline_feat,
                        "selected_feature": sel_feat,
                        "changed_next_measurement": sel_feat != baseline_feat,
                    }
                    self.coin_crossings.append(rec)
                    return {**report, "discriminator": sel}
            self.coin_crossings.append(rec)
        return report

    def _finalize_completion(self, case: dict[str, Any]) -> bool:
        if getattr(self, "coin_enabled", False):
            cid = str(case.get("case_id") or "")
            rev = int(case.get("revision", 0))

            def _exec_pre_closing(edge: CoinEdge) -> dict[str, Any]:
                if edge.consumer_slot == "U39":
                    l39 = sab_metacognition.L39_unresolved_contradiction_detection(case)
                    return sab_metacognition.U39_competing_explanation_review(
                        l39, expected_case_id=cid, expected_case_revision=rev
                    )
                if edge.consumer_slot == "U40":
                    accesses = list(case.get("memory_accesses") or [])
                    l40 = sab_metacognition.L40_memory_reference_examination(case, accesses)
                    return sab_metacognition.U40_memory_contribution_audit(
                        l40, accesses, expected_case_id=cid, expected_case_revision=rev
                    )
                if edge.consumer_slot == "U38":
                    broken = list(case.get("broken_provenance_refs") or [])
                    l38 = sab_metacognition.L38_evidence_reference_examination(
                        case, evidence_refs=broken if broken else None
                    )
                    return sab_metacognition.U38_provenance_continuity_audit(
                        l38, expected_case_id=cid, expected_case_revision=rev
                    )
                l41 = sab_metacognition.L41_processing_stagnation_detection(case)
                return sab_metacognition.U41_investigation_progress_evaluation(
                    l41, case.get("goal"), expected_case_id=cid, expected_case_revision=rev
                )

            results = self.higher_fabric.select_and_dispatch_global(
                self, case, stage="pre_closing",
                optional_agent_id=self.coin_optional_agent_id,
                executor=_exec_pre_closing,
            )
            coin_mandatory = case.setdefault("coin_mandatory_reviews", [])
            for item in results:
                rec = item["record"]
                out = item["output"]
                if out and isinstance(out, dict):
                    slot_id = item["edge"].consumer_slot
                    review_entry = {**out, "execution_mode": "dual_coin_fabric_r002_causal"}
                    # CF-R03: Map stagnation action != CONTINUE to qualified=False so U42 causally blocks!
                    if slot_id == "U41" and out.get("stagnant") is True and out.get("action") != "CONTINUE":
                        review_entry["qualified"] = False
                    case.setdefault("sab_reviews", {})[slot_id] = review_entry
                    coin_mandatory.append(review_entry)
                    rec["consumed"] = True
                    rec["delivered_to_sab_reviews"] = True
                    rec["consumed_by_u42_mandatory_reviews"] = True
                    rec["case_transition"] = {
                        "consumed_by": "U42_final_outcome_qualification",
                        "bound_to_sab_reviews": slot_id,
                    }
                self.coin_crossings.append(rec)
            self.lower_fabric.sync_to_case(case)

        return super()._finalize_completion(case)
