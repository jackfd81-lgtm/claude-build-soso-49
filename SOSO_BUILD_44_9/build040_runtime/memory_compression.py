"""Build 44.9 (007.5.2) — Hardened Intelligent Memory Lifecycle & Durable Crash Recovery.

Targeted Build 007.5.2 Repairs:
  1. Durable SQLite WAL lifecycle metadata in ``TemporaryWorkspaceManager`` with
     2-phase transaction state (``ACTIVE -> RESIDUAL_COMMITTED -> RELEASED``) and
     idempotent ``recover_unfinished_expirations()`` after real OS process termination.
  2. Zero ``except Exception: pass`` in ``reconstruct_from_residual()``; corrupted
     compressed records fail closed, and decompression is strictly bounded by
     ``MAX_DECOMPRESSED_BYTES`` (1 MiB) against zip bombs.
  3. Native Small49 ``history`` reminder consolidation preserving owner isolation,
     activity identity, occurrence counts, all evidence refs, and unresolved obligations.
  4. Complete serialized M0 vs M1 envelope byte comparison (including metadata) before
     selecting M1, plus complete ``all_trial_refs`` durable manifest in consolidation.
  5. Hardened ``gtml-ms/1.0`` shorthand rejecting delimiter injection, duplicate
     structured fields, malformed refs, and unknown versions while preserving
     historical dictionary versions.
  6. Cold-process residual discovery (``discover_and_reconstruct_residuals``) directly
     from committed Small49 SQLite without passing parent-process pointers.
"""
from __future__ import annotations

import base64
import hashlib
import json
import pathlib
import re
import sqlite3
import zlib
from typing import Any, Mapping

from contract.sab_metacognition import SABValidationError, canonical_digest
from realcog import ph6_brains_2208

LEVEL_M0_FULL = "M0"
LEVEL_M1_LOSSLESS = "M1"
LEVEL_M2_STRUCTURED = "M2"
LEVEL_M3_SHORTHAND = "M3"
LEVEL_M4_RESIDUAL = "M4"

MAX_DECOMPRESSED_BYTES = 1_048_576  # 1 MiB strict decompression bound
SHORTHAND_DICT_VERSION = "gtml-ms/1.0"
_SAFE_TOKEN_VAL = re.compile(r"^[A-Za-z0-9_.:@/-]{1,64}$")

DEFAULT_TTL_SECONDS: dict[str, int | None] = {
    "workspace_micro": 60,
    "workspace_medium": 300,
    "workspace_large": 1800,
    "active": None,
    "history": None,
    "cognitive": None,
    "association": None,
}

SHORTHAND_DICTIONARY: dict[str, str] = {
    "SC": "safety_check",
    "DIAG": "diagnostic_inspection",
    "THERM": "thermal_check",
    "PRES": "pressure_check",
    "DONE": "activity_previously_performed",
    "PASS": "verified_pass",
    "FAIL": "verified_failure",
    "EXP": "temporary_information_expired",
    "HOLD": "awaiting_evidence",
    "RECHECK": "retrieve_original_evidence_or_repeat",
    "CONF": "contradiction_detected",
    "RES": "residual_memory_marker",
    "NEG": "negated_proposition",
    "UNC": "uncertain_proposition",
    "UNK": "validity_unknown",
}

HISTORICAL_SHORTHAND_DICTIONARIES: dict[str, dict[str, str]] = {
    "gtml-ms/1.0": dict(SHORTHAND_DICTIONARY),
}

BUCKET_COMPRESSION_POLICY: dict[str, dict[str, Any]] = {
    "cognitive": {"pool": "big", "levels": ["M1", "M2"], "technique": "lossless_deflate_and_experience_consolidation"},
    "association": {"pool": "big", "levels": ["M3"], "technique": "compact_relationship_codes"},
    "history": {"pool": "small", "levels": ["M3", "M4"], "technique": "shorthand_and_residual_memory"},
    "active": {"pool": "small", "levels": ["M2"], "technique": "structured_information"},
    "workspace_micro": {"pool": "small", "levels": ["M3", "M4"], "technique": "highly_compact_shorthand"},
    "workspace_medium": {"pool": "small", "levels": ["M2"], "technique": "structured_reasoning"},
    "workspace_large": {"pool": "small", "levels": ["M0", "M1"], "technique": "temporary_detailed_information"},
    "bridge_macro": {"pool": "small", "levels": ["M1", "M2"], "technique": "compressed_structured_records"},
    "bridge_projection": {"pool": "small", "levels": ["M2"], "technique": "selected_relevant_information"},
    "bridge_path": {"pool": "small", "levels": ["M3"], "technique": "compact_execution_sequences"},
    "bridge_typed": {"pool": "small", "levels": ["M3"], "technique": "standardized_typed_codes"},
    "bridge_pointer": {"pool": "small", "levels": ["M4"], "technique": "references_without_duplication"},
}


# ---------------------------------------------------------------------------
# MC — Complete Serialized M0 vs M1 Comparison + Bounded Decompression
# ---------------------------------------------------------------------------

def compress_lossless_adaptive(text: str) -> dict[str, Any]:
    """Compare COMPLETE serialized M0 vs M1 JSON envelopes (including all metadata)
    before selecting M1; never compress if full M1 envelope >= full M0 envelope."""
    if not isinstance(text, str):
        raise SABValidationError("compress_lossless_adaptive requires str", "INVALID_INPUT")
    raw_bytes = text.encode("utf-8")
    orig_digest = hashlib.sha256(raw_bytes).hexdigest()

    m0_env = {
        "level": LEVEL_M0_FULL,
        "compressed": False,
        "encoded": text,
        "original_chars": len(text),
        "encoded_chars": len(text),
        "ratio": 1.0,
        "original_sha256": orig_digest,
        "is_original_evidence": True,
        "authority": 0,
    }
    m0_bytes = len(json.dumps(m0_env, sort_keys=True, separators=(",", ":")).encode("utf-8"))

    comp_bytes = zlib.compress(raw_bytes, level=9)
    b85 = base64.b85encode(comp_bytes).decode("ascii")
    framed = f"M1:Z85:{b85}"
    m1_env = {
        "level": LEVEL_M1_LOSSLESS,
        "compressed": True,
        "encoded": framed,
        "original_chars": len(text),
        "encoded_chars": len(framed),
        "ratio": round(len(text) / max(1, len(framed)), 3),
        "original_sha256": orig_digest,
        "is_original_evidence": True,
        "authority": 0,
    }
    m1_bytes = len(json.dumps(m1_env, sort_keys=True, separators=(",", ":")).encode("utf-8"))

    if m1_bytes < m0_bytes:
        m1_env["envelope_bytes"] = m1_bytes
        m1_env["m0_envelope_bytes"] = m0_bytes
        return m1_env
    m0_env["envelope_bytes"] = m0_bytes
    m0_env["m0_envelope_bytes"] = m0_bytes
    return m0_env


def decompress_lossless(record: Mapping[str, Any], *, max_bytes: int = MAX_DECOMPRESSED_BYTES) -> str:
    """Restore exact original text from M0 or M1 with strict memory bound and SHA-256 verification."""
    level = record.get("level")
    encoded = record.get("encoded")
    expected_sha = record.get("original_sha256")
    if not isinstance(encoded, str) or not isinstance(expected_sha, str) or len(expected_sha) != 64:
        raise SABValidationError("invalid M0/M1 record envelope", "MALFORMED_COMPRESSED_RECORD")

    if level == LEVEL_M0_FULL:
        if len(encoded.encode("utf-8")) > max_bytes:
            raise SABValidationError("M0 payload exceeds max_bytes", "DECOMPRESSION_LIMIT_EXCEEDED")
        restored = encoded
    elif level == LEVEL_M1_LOSSLESS:
        if not encoded.startswith("M1:Z85:"):
            raise SABValidationError("invalid M1 framing prefix", "MALFORMED_COMPRESSED_RECORD")
        try:
            comp_bytes = base64.b85decode(encoded[7:].encode("ascii"))
            decomp = zlib.decompressobj()
            raw_out = decomp.decompress(comp_bytes, max_bytes + 1)
            if len(raw_out) > max_bytes or not decomp.eof:
                raise SABValidationError(
                    f"decompressed payload exceeds {max_bytes} byte limit",
                    "DECOMPRESSION_LIMIT_EXCEEDED",
                )
            restored = raw_out.decode("utf-8")
        except SABValidationError:
            raise
        except Exception as exc:
            raise SABValidationError(f"M1 decompression failed: {exc}", "CORRUPTED_COMPRESSED_RECORD") from exc
    else:
        raise SABValidationError(f"cannot losslessly decompress non-M0/M1 level {level!r}", "LOSSY_LEVEL_REQUIRES_RETRIEVAL")

    actual_sha = hashlib.sha256(restored.encode("utf-8")).hexdigest()
    if actual_sha != expected_sha:
        raise SABValidationError("decompressed payload SHA-256 mismatch", "FORGED_DIGEST")
    return restored


# ---------------------------------------------------------------------------
# MS — Hardened Versioned Shorthand (Delimiter Injection & Duplicate Field Guards)
# ---------------------------------------------------------------------------

def _validate_field_value(label: str, val: str) -> None:
    if not isinstance(val, str) or "|" in val or not _SAFE_TOKEN_VAL.match(val):
        raise SABValidationError(f"invalid or delimiter-injected {label}: {val!r}", "DELIMITER_INJECTION_OR_MALFORMED")


def encode_shorthand(
    codes: list[str],
    *,
    ref: str | None = None,
    action: str | None = None,
    entity_id: str | None = None,
    unit: str | None = None,
    negated: bool = False,
    uncertain: bool = False,
    temporal_scope: str | None = None,
    dict_version: str = SHORTHAND_DICT_VERSION,
) -> dict[str, Any]:
    if dict_version not in HISTORICAL_SHORTHAND_DICTIONARIES:
        raise SABValidationError(f"incompatible shorthand dictionary version: {dict_version!r}", "INCOMPATIBLE_DICT_VERSION")
    active_dict = HISTORICAL_SHORTHAND_DICTIONARIES[dict_version]
    rev_dict = {v: k for k, v in active_dict.items()}

    tokens: list[str] = []
    for c in codes:
        if not isinstance(c, str) or "|" in c:
            raise SABValidationError(f"delimiter injection in code: {c!r}", "DELIMITER_INJECTION_OR_MALFORMED")
        tok = rev_dict.get(c, c)
        if tok not in active_dict:
            raise SABValidationError(f"unknown shorthand code: {c!r}", "UNKNOWN_SHORTHAND_CODE")
        tokens.append(tok)
    if negated:
        tokens.append("NEG")
    if uncertain:
        tokens.append("UNC")
    if entity_id is not None:
        _validate_field_value("entity_id", entity_id)
        tokens.append(f"ID:{entity_id}")
    if unit is not None:
        _validate_field_value("unit", unit)
        tokens.append(f"U:{unit}")
    if temporal_scope is not None:
        _validate_field_value("temporal_scope", temporal_scope)
        tokens.append(f"T:{temporal_scope}")
    if ref is not None:
        _validate_field_value("ref", ref)
        tokens.append(f"REF:{ref}")
    if action is not None:
        if not isinstance(action, str) or "|" in action:
            raise SABValidationError(f"delimiter injection in action: {action!r}", "DELIMITER_INJECTION_OR_MALFORMED")
        act_tok = rev_dict.get(action, action)
        if act_tok not in active_dict:
            raise SABValidationError(f"unknown shorthand action: {action!r}", "UNKNOWN_SHORTHAND_CODE")
        tokens.append(act_tok)

    text = "|".join(tokens)
    return {
        "level": LEVEL_M3_SHORTHAND,
        "dict_version": dict_version,
        "shorthand": text,
        "chars": len(text),
        "is_original_evidence": False,
        "requires_original_retrieval": True,
        "authority": 0,
    }


def decode_shorthand(shorthand: str, *, dict_version: str = SHORTHAND_DICT_VERSION) -> dict[str, Any]:
    if dict_version not in HISTORICAL_SHORTHAND_DICTIONARIES:
        raise SABValidationError(f"incompatible shorthand dictionary version: {dict_version!r}", "INCOMPATIBLE_DICT_VERSION")
    active_dict = HISTORICAL_SHORTHAND_DICTIONARIES[dict_version]
    if not isinstance(shorthand, str) or not shorthand.strip():
        raise SABValidationError("empty shorthand", "MALFORMED_SHORTHAND")

    parts = shorthand.split("|")
    meanings: list[dict[str, str]] = []
    refs: list[str] = []
    seen_singleton_fields: set[str] = set()
    metadata: dict[str, Any] = {"negated": False, "uncertain": False, "entity_id": None, "unit": None, "temporal_scope": None}

    for p in parts:
        if not p:
            raise SABValidationError("empty token in shorthand", "MALFORMED_SHORTHAND")
        if p.startswith("REF:"):
            val = p[4:]
            _validate_field_value("REF", val)
            refs.append(val)
            meanings.append({"code": p, "meaning": f"reference:{val}"})
        elif p.startswith(("ID:", "U:", "T:")):
            prefix, val = p.split(":", 1)
            if prefix in seen_singleton_fields:
                raise SABValidationError(f"duplicate structured field {prefix}: in shorthand", "DUPLICATE_SHORTHAND_FIELD")
            seen_singleton_fields.add(prefix)
            _validate_field_value(prefix, val)
            if prefix == "ID":
                metadata["entity_id"] = val
                meanings.append({"code": p, "meaning": f"entity:{val}"})
            elif prefix == "U":
                metadata["unit"] = val
                meanings.append({"code": p, "meaning": f"unit:{val}"})
            else:
                metadata["temporal_scope"] = val
                meanings.append({"code": p, "meaning": f"temporal_scope:{val}"})
        elif p in active_dict:
            if p == "NEG":
                metadata["negated"] = True
            if p == "UNC":
                metadata["uncertain"] = True
            meanings.append({"code": p, "meaning": active_dict[p]})
        else:
            raise SABValidationError(f"unknown shorthand token: {p!r}", "UNKNOWN_SHORTHAND_CODE")

    return {
        "level": LEVEL_M3_SHORTHAND,
        "dict_version": dict_version,
        "shorthand": shorthand,
        "decoded": meanings,
        "refs": refs,
        "preserved_semantics": metadata,
        "is_original_evidence": False,
        "requires_original_retrieval": True,
        "authority": 0,
    }


# ---------------------------------------------------------------------------
# Experience & Small49 History Reminder Consolidation
# ---------------------------------------------------------------------------

def consolidate_repeated_experiences(
    procedure_id: str,
    task_signature: str,
    trials: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Consolidate repeated trials into M2 summary while preserving ALL original trial refs in manifest."""
    if not trials:
        raise SABValidationError("trials list must be non-empty", "EMPTY_TRIALS")
    total = len(trials)
    all_trial_refs = [str(t["record_id"]) for t in trials]
    success_refs = [str(t["record_id"]) for t in trials if t.get("success") is True]
    failure_records = [
        {
            "record_id": str(t["record_id"]),
            "reason": str(t.get("failure_reason", "unspecified")),
            "context": dict(t.get("context") or {}),
        }
        for t in trials
        if t.get("success") is not True
    ]

    summary = {
        "level": LEVEL_M2_STRUCTURED,
        "procedure_id": procedure_id,
        "task_signature": task_signature,
        "total_trials": total,
        "success_count": len(success_refs),
        "failure_count": len(failure_records),
        "success_rate": round(len(success_refs) / total, 4),
        "all_trial_refs_manifest_sha256": canonical_digest(all_trial_refs),
        "all_trial_refs": all_trial_refs,
        "retained_failure_refs": failure_records,
        "is_original_evidence": False,
        "requires_original_retrieval": True,
        "authority": 0,
    }
    raw_before = len(json.dumps(list(trials), sort_keys=True))
    raw_after = len(json.dumps({k: v for k, v in summary.items() if k != "all_trial_refs"}, sort_keys=True))
    summary["consolidation_stats"] = {
        "input_records": total,
        "output_records": 1,
        "input_chars": raw_before,
        "output_chars": raw_after,
        "compression_ratio": round(raw_before / max(1, raw_after), 2),
    }
    summary["digest"] = canonical_digest(summary)
    return summary


def consolidate_reminders(reminders: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for r in reminders:
        aid = str(r.get("activity_id") or "unknown")
        grouped.setdefault(aid, []).append(r)

    compacted = []
    for aid, items in sorted(grouped.items()):
        latest = items[-1]
        compacted.append({
            "level": LEVEL_M4_RESIDUAL,
            "activity_id": aid,
            "occurrence_count": len(items),
            "last_occurrence": latest.get("timestamp"),
            "evidence_refs": [x.get("evidence_ref") for x in items if x.get("evidence_ref")],
            "evidence_ref": latest.get("evidence_ref"),
            "validity_status": "UNKNOWN",
            "required_followup": str(latest.get("required_followup", "RECHECK")),
            "is_original_evidence": False,
            "authority": 0,
        })
    return compacted


def consolidate_small49_history_reminders(
    small_store: ph6_brains_2208.Small49,
    *,
    owner: str,
    activity_id: str,
    consolidated_record_id: str,
) -> dict[str, Any]:
    """Consolidate committed Small49 history reminders for ONE (owner, activity_id) pair.

    Never merges unrelated activities or cross-owner records; preserves all evidence_refs
    and unresolved obligations.
    """
    rows = small_store.db.execute(
        "SELECT record_id, version, digest FROM blocks WHERE pool='small' AND bucket='history' AND owner=? ORDER BY record_id",
        (owner,),
    ).fetchall()

    matched_refs: list[str] = []
    obligations: list[str] = []
    source_ids: list[str] = []
    for rid, ver, dig in rows:
        ptr = ph6_brains_2208.Pointer(rid, int(ver), dig, owner, "small")
        data = small_store.read(ptr, principal=owner)
        content = data["content"]
        if not content.startswith("RES|EXP|"):
            continue
        tokens = content.split("|")
        # Match ONLY the requested activity_id (encoded as ACT:<activity_id> or default SC)
        act_toks = [t[4:] for t in tokens if t.startswith("ACT:")]
        rec_act = act_toks[0] if act_toks else "default"
        if rec_act != activity_id:
            continue
        source_ids.append(rid)
        for t in tokens:
            if t.startswith("REF:") and t[4:] not in matched_refs:
                matched_refs.append(t[4:])
            if t in ("RECHECK", "HOLD") and t not in obligations:
                obligations.append(t)

    if not source_ids:
        raise SABValidationError(f"no Small49 history reminders found for ({owner}, {activity_id})", "NO_REMINDERS_FOUND")

    summary_payload = {
        "level": LEVEL_M4_RESIDUAL,
        "owner": owner,
        "activity_id": activity_id,
        "occurrence_count": len(source_ids),
        "evidence_refs": matched_refs,
        "unresolved_obligations": obligations or ["RECHECK"],
        "validity_status": "UNKNOWN",
        "is_original_evidence": False,
    }
    ptr_out = small_store.put(
        ph6_brains_2208.Block(
            record_id=consolidated_record_id,
            owner=owner,
            bucket="history",
            content=json.dumps(summary_payload, sort_keys=True, separators=(",", ":")),
            graph="G_S",
        ),
        principal=owner,
    )
    summary_payload["consolidated_pointer"] = ptr_out
    summary_payload["source_record_ids"] = source_ids
    return summary_payload


# ---------------------------------------------------------------------------
# Durable SQLite WAL TemporaryWorkspaceManager + 2-Phase Crash Recovery
# ---------------------------------------------------------------------------

class TemporaryWorkspaceManager:
    """Durable temporary-memory manager with 2-phase crash-safe expiration."""

    def __init__(
        self,
        small_store: ph6_brains_2208.Small49,
        *,
        journal_db_path: str | pathlib.Path | None = None,
        ttl_overrides: Mapping[str, int | None] | None = None,
    ) -> None:
        self.small = small_store
        self.ttls = dict(DEFAULT_TTL_SECONDS)
        if ttl_overrides:
            self.ttls.update(ttl_overrides)
        db_target = str(journal_db_path) if journal_db_path is not None else ":memory:"
        self._db = sqlite3.connect(db_target, timeout=30.0, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS temp_entries (
                entry_id TEXT PRIMARY KEY,
                bucket TEXT NOT NULL,
                activity_id TEXT NOT NULL,
                owner TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at REAL NOT NULL,
                case_status TEXT NOT NULL,
                unresolved_requirements INTEGER NOT NULL,
                evidence_committed INTEGER NOT NULL,
                big_record_id TEXT,
                big_version INTEGER,
                big_digest TEXT,
                tx_state TEXT NOT NULL DEFAULT 'ACTIVE',
                residual_record_id TEXT
            )
        """)

    def close(self) -> None:
        self._db.close()

    def put_temporary(
        self,
        *,
        entry_id: str,
        bucket: str,
        activity_id: str,
        owner: str,
        payload: str,
        created_at_epoch: float,
        case_status: str = "CLOSED",
        unresolved_requirements: int = 0,
        evidence_committed: bool = True,
        preserved_big_ptr: ph6_brains_2208.Pointer | None = None,
    ) -> None:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            self._db.execute(
                """INSERT OR REPLACE INTO temp_entries
                   (entry_id, bucket, activity_id, owner, payload, created_at, case_status,
                    unresolved_requirements, evidence_committed, big_record_id, big_version, big_digest, tx_state, residual_record_id)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'ACTIVE',NULL)""",
                (
                    entry_id, bucket, activity_id, owner, payload, float(created_at_epoch),
                    case_status, int(unresolved_requirements), 1 if evidence_committed else 0,
                    preserved_big_ptr.record_id if preserved_big_ptr else None,
                    int(preserved_big_ptr.version) if preserved_big_ptr else None,
                    preserved_big_ptr.digest if preserved_big_ptr else None,
                ),
            )
            self._db.execute("COMMIT")
        except BaseException:
            self._db.execute("ROLLBACK")
            raise

    def get_temporary(self, entry_id: str) -> dict[str, Any] | None:
        row = self._db.execute(
            "SELECT entry_id, bucket, activity_id, owner, payload, created_at, case_status, unresolved_requirements, evidence_committed, big_record_id, big_version, big_digest, tx_state, residual_record_id FROM temp_entries WHERE entry_id=?",
            (entry_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            "entry_id": row[0], "bucket": row[1], "activity_id": row[2], "owner": row[3],
            "payload": row[4], "created_at": row[5], "case_status": row[6],
            "unresolved_requirements": row[7], "evidence_committed": bool(row[8]),
            "big_record_id": row[9], "big_version": row[10], "big_digest": row[11],
            "tx_state": row[12], "residual_record_id": row[13],
        }

    def recover_unfinished_expirations(self) -> dict[str, Any]:
        """Idempotently finish any expiration where residual was committed before process crash."""
        rows = self._db.execute(
            "SELECT entry_id, owner, residual_record_id FROM temp_entries WHERE tx_state='RESIDUAL_COMMITTED'"
        ).fetchall()
        completed: list[str] = []
        for eid, owner, res_id in rows:
            # Verify residual is actually committed in Small49 before releasing temp row
            exists = self.small.db.execute(
                "SELECT 1 FROM blocks WHERE pool='small' AND record_id=? AND owner=?",
                (res_id, owner),
            ).fetchone()
            if exists:
                self._db.execute("BEGIN IMMEDIATE")
                self._db.execute("DELETE FROM temp_entries WHERE entry_id=?", (eid,))
                self._db.execute("COMMIT")
                completed.append(eid)
        return {"recovered_and_released": completed, "authority": 0}

    def sweep_expired(
        self,
        *,
        now_epoch: float,
        residual_bucket: str = "history",
        fault_before_residual_commit: bool = False,
        fault_after_residual_before_release: bool = False,
    ) -> dict[str, Any]:
        expired_ids: list[str] = []
        protected: list[dict[str, str]] = []
        residuals: list[dict[str, Any]] = []

        rows = self._db.execute(
            "SELECT entry_id, bucket, activity_id, owner, created_at, case_status, unresolved_requirements, evidence_committed, big_record_id, big_version, big_digest FROM temp_entries WHERE tx_state='ACTIVE' ORDER BY entry_id"
        ).fetchall()

        for row in rows:
            eid, bkt, act_id, owner, created_at, cstatus, unres, ev_comm, big_id, big_ver, big_dig = row
            ttl = self.ttls.get(bkt)
            if ttl is None:
                protected.append({"entry_id": eid, "reason": "no_auto_expiration_bucket"})
                continue
            if (now_epoch - created_at) < ttl:
                continue
            if cstatus in ("OPEN", "HOLD"):
                protected.append({"entry_id": eid, "reason": "active_case_protected"})
                continue
            if unres > 0:
                protected.append({"entry_id": eid, "reason": "unresolved_requirements_protected"})
                continue
            if not ev_comm or not big_id:
                protected.append({"entry_id": eid, "reason": "uncommitted_evidence_protected"})
                continue

            if fault_before_residual_commit:
                raise OSError("crash before residual commit; temp entry preserved")

            big_ptr = ph6_brains_2208.Pointer(big_id, int(big_ver), str(big_dig), owner, "big")
            res_id = f"res_{eid}"
            res = expire_to_residual(
                self.small, big_ptr=big_ptr, owner=owner,
                residual_record_id=res_id, bucket=residual_bucket, activity_id=act_id,
            )
            # Phase 1 durable mark: RESIDUAL_COMMITTED
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute(
                "UPDATE temp_entries SET tx_state='RESIDUAL_COMMITTED', residual_record_id=? WHERE entry_id=?",
                (res_id, eid),
            )
            self._db.execute("COMMIT")

            if fault_after_residual_before_release:
                raise OSError("crash after residual commit and before temp release")

            # Phase 2 durable release
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute("DELETE FROM temp_entries WHERE entry_id=?", (eid,))
            self._db.execute("COMMIT")
            residuals.append(res)
            expired_ids.append(eid)

        rem = self._db.execute("SELECT COUNT(*) FROM temp_entries").fetchone()[0]
        return {
            "expired_ids": expired_ids,
            "protected": protected,
            "residuals": residuals,
            "remaining_temporary": int(rem),
            "authority": 0,
        }


# ---------------------------------------------------------------------------
# RM -> MR (Zero Swallowed Exceptions + Cold Discovery Without Parent Pointers)
# ---------------------------------------------------------------------------

def expire_to_residual(
    small_store: ph6_brains_2208.Small49,
    *,
    big_ptr: ph6_brains_2208.Pointer,
    owner: str,
    residual_record_id: str,
    bucket: str = "history",
    activity_id: str | None = None,
) -> dict[str, Any]:
    act_seg = f"|ACT:{activity_id}" if activity_id else ""
    marker = f"RES|EXP|UNK{act_seg}|REF:{big_ptr.record_id}@r{big_ptr.version}|RECHECK"
    ptr = small_store.put(
        ph6_brains_2208.Block(
            record_id=residual_record_id,
            owner=owner,
            bucket=bucket,
            content=marker,
            graph="G_S",
        ),
        principal=owner,
    )
    return {
        "level": LEVEL_M4_RESIDUAL,
        "residual_pointer": ptr,
        "marker": marker,
        "validity_status": "UNKNOWN",
        "is_original_evidence": False,
        "requires_original_retrieval": True,
        "authority": 0,
    }


def reconstruct_from_residual(
    small_store: ph6_brains_2208.Small49,
    big_store: ph6_brains_2208.Big49,
    *,
    residual_ptr: ph6_brains_2208.Pointer,
    principal: str,
) -> dict[str, Any]:
    """Reconstruct preserved original evidence from Big49; NEVER swallows decompression errors."""
    srow = small_store.read(residual_ptr, principal=principal)
    marker = srow["content"]
    if not marker.startswith("RES|EXP|"):
        raise SABValidationError("invalid M4 residual marker", "MALFORMED_RESIDUAL")
    ref_tokens = [p[4:] for p in marker.split("|") if p.startswith("REF:")]
    if not ref_tokens or "@r" not in ref_tokens[0]:
        raise SABValidationError("residual marker missing revision", "MALFORMED_RESIDUAL")
    rec_id, rev_str = ref_tokens[0].rsplit("@r", 1)
    expected_rev = int(rev_str)

    db_row = big_store.db.execute(
        "SELECT owner, version, digest FROM blocks WHERE pool='big' AND record_id=?",
        (rec_id,),
    ).fetchone()
    if db_row is None:
        raise SABValidationError(f"original Big49 record not found: {rec_id!r}", "REFERENCE_NOT_FOUND")
    db_owner, db_ver, db_digest = db_row[0], int(db_row[1]), str(db_row[2])
    if db_ver != expected_rev:
        raise SABValidationError(f"stale residual revision: marker={expected_rev}, stored={db_ver}", "STALE_REVISION")

    big_ptr = ph6_brains_2208.Pointer(rec_id, db_ver, db_digest, db_owner, "big")
    brow = big_store.read(big_ptr, principal=principal)
    content = brow["content"]

    restored_text = content
    if isinstance(content, str) and content.lstrip().startswith("{"):
        parsed = json.loads(content)
        if isinstance(parsed, dict) and parsed.get("level") in (LEVEL_M0_FULL, LEVEL_M1_LOSSLESS):
            # Fail-closed: corrupted M1 or forged SHA-256 MUST raise (zero except: pass!)
            restored_text = decompress_lossless(parsed)

    return {
        "reconstructed": True,
        "record_id": rec_id,
        "revision": db_ver,
        "owner": brow.get("owner", db_owner),
        "digest": db_digest,
        "restored_content": restored_text,
        "is_original_evidence": True,
        "authority": 0,
    }


def discover_and_reconstruct_residuals(
    small_store: ph6_brains_2208.Small49,
    big_store: ph6_brains_2208.Big49,
    *,
    principal: str,
    bucket: str = "history",
) -> list[dict[str, Any]]:
    """Cold-process residual discovery from committed Small49 SQLite (NO parent pointer needed!)."""
    rows = small_store.db.execute(
        "SELECT record_id, owner, version, digest FROM blocks WHERE pool='small' AND bucket=? AND owner=? ORDER BY record_id",
        (bucket, principal),
    ).fetchall()
    results = []
    for rid, owner, ver, dig in rows:
        ptr = ph6_brains_2208.Pointer(rid, int(ver), dig, owner, "small")
        srow = small_store.read(ptr, principal=principal)
        if isinstance(srow.get("content"), str) and srow["content"].startswith("RES|EXP|"):
            results.append(reconstruct_from_residual(small_store, big_store, residual_ptr=ptr, principal=principal))
    return results


def assert_not_substituted_for_original_evidence(record: Mapping[str, Any]) -> None:
    if record.get("is_original_evidence") is not True or record.get("level") in (LEVEL_M2_STRUCTURED, LEVEL_M3_SHORTHAND, LEVEL_M4_RESIDUAL):
        raise SABValidationError(
            f"memory level {record.get('level')!r} cannot substitute for verified original evidence; reconstruct first",
            "SUMMARY_CANNOT_SUBSTITUTE_ORIGINAL",
        )
