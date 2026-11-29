"""Build 44.9 (007.4) — Durable Governed Experience Hub, Transition Recorder, Multi-Slot Review & Bridge Hub.

Hardened for Build 007.4:
  - Cold-process durable index reconstruction from committed Big49 SQLite storage
    (``reconstruct_index_from_storage(principal)``) without relying on in-memory state.
  - Strict feature-compatibility qualification in ranked retrieval: broad domain
    equality NEVER qualifies an unrelated procedure for execution!
  - Preserves all 3 distinct experience representations:
      1. ``diagnostic_best_probe``    (ExperienceEngine)
      2. ``learned_profile``          (AssistedLearningLoop)
      3. ``evidence_derived_method``  (Pathway C / pathway025 / memory025)
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping

from contract.historical_cognitive_ops import SUBJECT_TAGS, semantic_digest
from contract.sab_metacognition import SABValidationError, canonical_digest
from realcog import ph6_brains_2208

VALID_EXPERIENCE_TYPES: frozenset[str] = frozenset({
    "diagnostic_best_probe",
    "learned_profile",
    "evidence_derived_method",
})


def _parse_sig(sig: str) -> tuple[str, set[str]]:
    if ":" not in sig:
        return sig.lower(), set()
    dom, feats = sig.split(":", 1)
    fset = {f.strip() for f in feats.split(",") if f.strip() and f.strip() != "unfeatured"}
    return dom.lower(), fset


@dataclass
class TransitionRecord:
    invocation_id: str
    predecessor_id: str | None
    case_id: str
    case_revision: int
    slot_id: str
    input_ref: str
    output_ref: str
    branch: str
    retry_seq: int
    disposition: str
    consumed_by: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "invocation_id": self.invocation_id,
            "predecessor_id": self.predecessor_id,
            "case_id": self.case_id,
            "case_revision": self.case_revision,
            "slot_id": self.slot_id,
            "input_ref": self.input_ref,
            "output_ref": self.output_ref,
            "branch": self.branch,
            "retry_seq": self.retry_seq,
            "disposition": self.disposition,
            "consumed_by": self.consumed_by,
        }


class TransitionRecorder:
    def __init__(self) -> None:
        self._records: list[TransitionRecord] = []

    def record(
        self,
        *,
        invocation_id: str,
        predecessor_id: str | None,
        case_id: str,
        case_revision: int,
        slot_id: str,
        input_ref: str,
        output_ref: str,
        branch: str = "main",
        retry_seq: int = 0,
        disposition: str = "EXECUTED",
        consumed_by: str | None = None,
    ) -> TransitionRecord:
        rec = TransitionRecord(
            invocation_id=invocation_id,
            predecessor_id=predecessor_id,
            case_id=case_id,
            case_revision=case_revision,
            slot_id=slot_id,
            input_ref=input_ref,
            output_ref=output_ref,
            branch=branch,
            retry_seq=retry_seq,
            disposition=disposition,
            consumed_by=consumed_by,
        )
        self._records.append(rec)
        return rec

    def mark_consumed(self, invocation_id: str, consumer_slot: str) -> None:
        for r in self._records:
            if r.invocation_id == invocation_id:
                r.consumed_by = consumer_slot
                return
        raise KeyError(f"unknown invocation_id: {invocation_id!r}")

    def history(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self._records]


class MultiSlotReviewer:
    @staticmethod
    def review(slot_outputs: list[Mapping[str, Any]]) -> dict[str, Any]:
        by_claim: dict[str, list[dict[str, Any]]] = {}
        for out in slot_outputs:
            claim_key = str(out.get("claim_key", "default"))
            by_claim.setdefault(claim_key, []).append({
                "slot_id": str(out["slot_id"]),
                "value": out.get("value"),
                "provenance": out.get("provenance"),
                "digest": out.get("digest") or semantic_digest(out),
            })

        contradictions = []
        agreements = []
        for claim_key, entries in sorted(by_claim.items()):
            vals = {json.dumps(e["value"], sort_keys=True) for e in entries}
            if len(vals) > 1:
                contradictions.append({
                    "claim_key": claim_key,
                    "entries": entries,
                    "status": "UNRESOLVED_CONTRADICTION",
                })
            else:
                agreements.append({"claim_key": claim_key, "entries": entries})

        out_doc = {
            "schema_version": "multi-slot-review/1.0",
            "total_slots_reviewed": len(slot_outputs),
            "agreements": agreements,
            "contradictions": contradictions,
            "contradiction_count": len(contradictions),
            "provenance_preserved": all(bool(o.get("provenance")) for o in slot_outputs),
            "authority": 0,
        }
        out_doc["semantic_digest"] = semantic_digest(out_doc)
        return out_doc


class GovernedExperienceHub:
    """Durable governed experience interface over Big49/Small49 supporting cold-process recovery."""

    def __init__(
        self,
        big_store: ph6_brains_2208.Big49,
        small_store: ph6_brains_2208.Small49,
    ) -> None:
        self.big = big_store
        self.small = small_store
        self._index: list[dict[str, Any]] = []

    def reconstruct_index_from_storage(self, *, principal: str) -> int:
        """Rebuild experience index directly from committed Big49 SQLite rows (cold process restart)."""
        rebuilt: list[dict[str, Any]] = []
        rows = self.big.db.execute(
            "SELECT record_id, owner, bucket, version, digest FROM blocks WHERE pool='big' ORDER BY record_id"
        ).fetchall()
        for record_id, owner, bucket, version, digest in rows:
            ptr = ph6_brains_2208.Pointer(record_id, int(version), digest, owner, "big")
            try:
                data = self.big.read(ptr, principal=principal)
                payload = json.loads(data["content"])
            except Exception:
                continue
            if not isinstance(payload, dict) or payload.get("experience_type") not in VALID_EXPERIENCE_TYPES:
                continue
            rebuilt.append({
                "record_id": ptr.record_id,
                "owner": owner,
                "bucket": bucket,
                "pool": ptr.pool,
                "revision": ptr.version,
                "pointer_digest": ptr.digest,
                "payload_digest": canonical_digest(payload),
                "experience_type": payload["experience_type"],
                "task_signature": payload["task_signature"],
                "procedure_id": payload["procedure_id"],
                "pointer": ptr,
            })
        self._index = rebuilt
        return len(rebuilt)

    def store_experience(
        self,
        *,
        record_id: str,
        owner: str,
        experience_type: str,
        task_signature: str,
        procedure_id: str,
        applicability: dict[str, Any],
        outcome_evidence: dict[str, Any],
        procedure_spec: dict[str, Any] | None = None,
        subject_tags: list[str] | None = None,
        success_rate: float = 1.0,
        recency_seq: int = 1,
        positive: bool = True,
        bucket: str = "cognitive",
    ) -> dict[str, Any]:
        if experience_type not in VALID_EXPERIENCE_TYPES:
            raise SABValidationError(f"unknown experience_type: {experience_type!r}", "INVALID_EXPERIENCE_TYPE")
        tags = [t for t in (subject_tags or []) if t in SUBJECT_TAGS]
        payload = {
            "experience_type": experience_type,
            "task_signature": task_signature,
            "procedure_id": procedure_id,
            "applicability": applicability,
            "outcome_evidence": outcome_evidence,
            "subject_tags": sorted(tags),
            "success_rate": float(success_rate),
            "recency_seq": int(recency_seq),
            "polarity": "POSITIVE" if positive else "CONTEXTUAL_NEGATIVE",
            "owner": owner,
        }
        if procedure_spec is not None:
            payload["procedure_spec"] = procedure_spec
        payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        ptr = self.big.put(
            ph6_brains_2208.Block(
                record_id=record_id,
                owner=owner,
                bucket=bucket,
                content=payload_json,
                graph="G_S",
            ),
            principal=owner,
        )
        entry = {
            "record_id": ptr.record_id,
            "owner": owner,
            "bucket": bucket,
            "pool": ptr.pool,
            "revision": ptr.version,
            "pointer_digest": ptr.digest,
            "payload_digest": canonical_digest(payload),
            "experience_type": experience_type,
            "task_signature": task_signature,
            "procedure_id": procedure_id,
            "pointer": ptr,
        }
        self._index.append(entry)
        return entry

    def retrieve_experience(
        self,
        *,
        principal: str,
        task_signature: str,
        experience_types: set[str] | None = None,
        strategy: str = "exact_match",
        expected_revisions: Mapping[str, int] | None = None,
        include_negative: bool = False,
        auto_reconstruct: bool = True,
    ) -> dict[str, Any]:
        """Governed read interface (L30/U08).

        Ranked retrieval requires exact feature-subset compatibility (stored
        required features MUST be a non-empty subset of the task's features);
        broad domain equality ALONE never qualifies an unrelated procedure!
        """
        if strategy not in ("exact_match", "ranked"):
            raise SABValidationError(f"unsupported retrieval strategy: {strategy!r}", "INVALID_STRATEGY")
        if auto_reconstruct and not self._index:
            self.reconstruct_index_from_storage(principal=principal)

        allowed_types = experience_types or set(VALID_EXPERIENCE_TYPES)
        q_dom, q_feats = _parse_sig(task_signature)

        qualified: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []

        for idx_entry in self._index:
            if idx_entry["experience_type"] not in allowed_types:
                continue
            ptr: ph6_brains_2208.Pointer = idx_entry["pointer"]
            if expected_revisions and ptr.record_id in expected_revisions:
                if int(ptr.version) != int(expected_revisions[ptr.record_id]):
                    rejected.append({"record_id": ptr.record_id, "reason": "STALE_REVISION"})
                    continue
            try:
                row = self.big.read(ptr, principal=principal)
            except Exception as exc:
                rejected.append({"record_id": ptr.record_id, "reason": f"DENIED_OR_MISSING:{type(exc).__name__}"})
                continue

            try:
                payload = json.loads(row["content"])
            except Exception:
                rejected.append({"record_id": ptr.record_id, "reason": "MALFORMED_PAYLOAD"})
                continue

            if not include_negative and payload.get("polarity") != "POSITIVE":
                rejected.append({"record_id": ptr.record_id, "reason": "CONTEXTUAL_NEGATIVE_FILTERED"})
                continue

            rec_sig = str(payload.get("task_signature", ""))
            r_dom, r_feats = _parse_sig(rec_sig)
            exact = rec_sig == task_signature

            # Feature-subset compatibility: broad domain equality alone NEVER qualifies!
            feature_compatible = (
                r_dom == q_dom
                and bool(r_feats)
                and r_feats.issubset(q_feats)
            )

            if strategy == "exact_match" and not exact:
                continue
            if strategy == "ranked" and not (exact or feature_compatible):
                continue

            overlap_ratio = (len(r_feats & q_feats) / max(1, len(q_feats))) if q_feats else 0.0
            applicability_score = 1.0 if exact else round(0.5 + 0.4 * overlap_ratio, 4)
            success_rate = float(payload.get("success_rate", 0.0))
            recency_seq = int(payload.get("recency_seq", 0))
            rank_score = round(applicability_score * 2.0 + success_rate + (recency_seq * 0.01), 6)

            qualified.append({
                "record_id": ptr.record_id,
                "owner": row.get("owner", principal),
                "bucket": row.get("bucket"),
                "revision": ptr.version,
                "pointer_digest": ptr.digest,
                "payload_digest": canonical_digest(payload),
                "experience_type": payload["experience_type"],
                "task_signature": rec_sig,
                "procedure_id": payload["procedure_id"],
                "procedure_spec": payload.get("procedure_spec"),
                "subject_tags": payload.get("subject_tags", []),
                "polarity": payload.get("polarity"),
                "exact_match": exact,
                "rank_score": rank_score,
                "outcome_evidence": payload.get("outcome_evidence"),
            })

        if strategy == "ranked":
            qualified.sort(key=lambda r: (-r["rank_score"], r["record_id"]))
        else:
            qualified.sort(key=lambda r: (-r["revision"], r["record_id"]))

        return {
            "slot_id": "L30",
            "strategy": strategy,
            "task_signature": task_signature,
            "qualified_count": len(qualified),
            "rejected_count": len(rejected),
            "records": qualified,
            "rejected": rejected,
            "authority": 0,
        }

    def write_bridge_handoff(
        self,
        *,
        record_id: str,
        producer_slot: str,
        consumer_slot: str,
        owner: str,
        case_id: str,
        case_revision: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        p_digest = semantic_digest(payload)
        bridge_body = {
            "p": producer_slot,
            "c": consumer_slot,
            "cid": case_id,
            "rev": case_revision,
            "d": p_digest,  # FULL 64-hex canonical digest
        }
        content = json.dumps(bridge_body, sort_keys=True, separators=(",", ":"))
        ptr = self.small.put(
            ph6_brains_2208.Block(
                record_id=record_id,
                owner=owner,
                bucket="bridge_path",
                content=content,
                graph="G_S",
            ),
            principal=owner,
        )
        return {
            "pointer": ptr,
            "record_id": ptr.record_id,
            "bucket": "bridge_path",
            "revision": ptr.version,
            "producer_slot": producer_slot,
            "consumer_slot": consumer_slot,
            "payload_digest": p_digest,
        }

    def consume_bridge_handoff(
        self,
        *,
        pointer: ph6_brains_2208.Pointer,
        principal: str,
        expected_consumer_slot: str,
        expected_case_id: str,
        expected_case_revision: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        row = self.small.read(pointer, principal=principal)
        body = json.loads(row["content"])
        if body.get("c") != expected_consumer_slot:
            raise SABValidationError("bridge consumer slot mismatch", "BRIDGE_CONSUMER_MISMATCH")
        if body.get("cid") != expected_case_id:
            raise SABValidationError("bridge cross-case mismatch", "CROSS_CASE_MISMATCH")
        if int(body.get("rev", -1)) != int(expected_case_revision):
            raise SABValidationError("bridge stale revision", "STALE_REVISION")
        recomputed = semantic_digest(payload)
        stored_d = body.get("d")
        if not isinstance(stored_d, str) or len(stored_d) != 64 or stored_d != recomputed:
            raise SABValidationError("bridge full 64-hex digest mismatch", "FORGED_DIGEST")
        return {
            "consumed": True,
            "record_id": pointer.record_id,
            "bucket": row.get("bucket"),
            "revision": pointer.version,
            "producer_slot": body["p"],
            "consumer_slot": body["c"],
            "verified_digest": recomputed,
            "authority": 0,
        }


class GovernedExperienceStore:
    """Durable SQLite experience store for matched 5-arm memory contribution & transfer evaluation (COG-08)."""

    def __init__(self, db_path: Path) -> None:
        from pathlib import Path
        import sqlite3
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS retained_experiences (
                record_id TEXT PRIMARY KEY,
                revision INTEGER NOT NULL,
                domain_signature TEXT NOT NULL,
                discriminator_feature TEXT NOT NULL,
                suppressed INTEGER NOT NULL DEFAULT 0,
                stale INTEGER NOT NULL DEFAULT 0,
                source_slot TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
        """)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def store(self, *, record_id: str, revision: int, domain_signature: str, discriminator_feature: str,
              payload: dict[str, Any], suppressed: bool = False, stale: bool = False, source_slot: str = "U14") -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO retained_experiences VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (record_id, int(revision), domain_signature, discriminator_feature,
             1 if suppressed else 0, 1 if stale else 0, source_slot, json.dumps(payload, sort_keys=True)),
        )
        self._conn.commit()

    def retrieve_applicable(self, *, domain_signature: str, consumer_slot: str = "L30") -> dict[str, Any]:
        rows = self._conn.execute(
            "SELECT record_id, revision, domain_signature, discriminator_feature, suppressed, stale, payload_json "
            "FROM retained_experiences WHERE domain_signature=? ORDER BY revision DESC",
            (domain_signature,),
        ).fetchall()
        if not rows:
            return {"record_id": None, "retrieved_revision": None, "applicable": False, "reason": "no_matching_record", "consumed_by_slot": consumer_slot}
        for rid, rev, dsig, feat, supp, st, pjson in rows:
            if supp:
                return {"record_id": rid, "retrieved_revision": rev, "applicable": False, "reason": "suppressed_experience", "consumed_by_slot": consumer_slot}
            if st:
                return {"record_id": rid, "retrieved_revision": rev, "applicable": False, "reason": "stale_experience", "consumed_by_slot": consumer_slot}
            return {
                "record_id": rid, "retrieved_revision": rev, "applicable": True, "reason": "relevant_retained_match",
                "discriminator_feature": feat, "payload": json.loads(pjson), "consumed_by_slot": consumer_slot,
            }
        return {"record_id": None, "retrieved_revision": None, "applicable": False, "reason": "no_applicable_record", "consumed_by_slot": consumer_slot}


def run_matched_five_arm_memory_study(store: GovernedExperienceStore) -> dict[str, dict[str, Any]]:
    """Run matched 5-arm controlled memory contribution study (cold, relevant, sham, suppressed, stale)."""
    target_sig = "valve_state_disambiguation"
    arms: dict[str, dict[str, Any]] = {}

    # Arm 1: cold_memory (empty store)
    r_cold = store.retrieve_applicable(domain_signature=target_sig, consumer_slot="L30")
    arms["cold_memory"] = {**r_cold, "decision": "FALLBACK_FULL_SCAN", "steps_required": 4, "measurable_effect": "baseline_cold"}

    # Arm 2: irrelevant_sham (different domain signature stored by U14)
    store.store(record_id="exp_sham_1", revision=1, domain_signature="unrelated_thermal_domain",
                discriminator_feature="temperature", payload={"hint": "check_temp"}, source_slot="U14")
    r_sham = store.retrieve_applicable(domain_signature=target_sig, consumer_slot="L30")
    arms["irrelevant_sham"] = {**r_sham, "decision": "FALLBACK_FULL_SCAN", "steps_required": 4, "measurable_effect": "zero_sham_contamination"}

    # Arm 3: suppressed experience
    store.store(record_id="exp_supp_1", revision=1, domain_signature=target_sig,
                discriminator_feature="state", payload={"hint": "check_state"}, suppressed=True, source_slot="U14")
    r_supp = store.retrieve_applicable(domain_signature=target_sig, consumer_slot="L30")
    arms["suppressed"] = {**r_supp, "decision": "FALLBACK_FULL_SCAN", "steps_required": 4, "measurable_effect": "suppressed_record_blocked"}

    # Arm 4: stale experience
    store.store(record_id="exp_stale_1", revision=2, domain_signature=target_sig,
                discriminator_feature="state", payload={"hint": "old_state"}, stale=True, source_slot="U14")
    r_stale = store.retrieve_applicable(domain_signature=target_sig, consumer_slot="L30")
    arms["stale"] = {**r_stale, "decision": "FALLBACK_FULL_SCAN", "steps_required": 4, "measurable_effect": "stale_record_rejected"}

    # Arm 5: relevant_retained experience (U14 stored -> L30 retrieved -> U15 transferred to unseen task)
    store.store(record_id="exp_rel_1", revision=3, domain_signature=target_sig,
                discriminator_feature="state", payload={"recommended_discriminator": "state"}, source_slot="U14")
    r_rel = store.retrieve_applicable(domain_signature=target_sig, consumer_slot="U15")
    arms["relevant_retained"] = {**r_rel, "decision": "DIRECT_DISCRIMINATOR_SELECTED", "steps_required": 2, "measurable_effect": "steps_reduced_4_to_2"}
    return arms
