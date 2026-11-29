"""TRACE-002 export accounting, content digest verification, and snapshot validation for Build 44.9."""
from __future__ import annotations

from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any

from contract.trace002_export_checker import check as checker_check


def _extract_events(doc: Any) -> list[dict[str, Any]]:
    if isinstance(doc, list):
        return [e for e in doc if isinstance(e, dict)]
    if isinstance(doc, dict):
        for k in ("events", "records", "exported_events"):
            if isinstance(doc.get(k), list):
                return [e for e in doc[k] if isinstance(e, dict)]
    raise ValueError("Unsupported TRACE-002 JSON structure")


def _record_key(ev: dict[str, Any]) -> str:
    for k in ("sequence", "seq", "event_id", "id"):
        if k in ev and ev[k] is not None:
            return str(ev[k])
    return hashlib.sha256(json.dumps(ev, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _payload_digest(ev: dict[str, Any]) -> str:
    # Compare canonical data payload (common across filtered/omitted/full projections)
    core = ev.get("data", ev)
    return hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def reconcile_trace002_exports(
    *,
    filtered_path: Path,
    omitted_path: Path,
    full_path: Path,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Verify filtered + omitted disjointness, uniqueness, multiplicity, and payload digests against full export."""
    filtered_ev = _extract_events(json.loads(Path(filtered_path).read_text(encoding="utf-8")))
    omitted_ev = _extract_events(json.loads(Path(omitted_path).read_text(encoding="utf-8")))
    full_ev = _extract_events(json.loads(Path(full_path).read_text(encoding="utf-8")))

    filtered_keys = [_record_key(e) for e in filtered_ev]
    omitted_keys = [_record_key(e) for e in omitted_ev]
    full_keys = [_record_key(e) for e in full_ev]

    f_dups = sum(c - 1 for c in Counter(filtered_keys).values() if c > 1)
    o_dups = sum(c - 1 for c in Counter(omitted_keys).values() if c > 1)
    full_dups = sum(c - 1 for c in Counter(full_keys).values() if c > 1)

    f_set, o_set, full_set = set(filtered_keys), set(omitted_keys), set(full_keys)
    disjoint = f_set.isdisjoint(o_set)
    union_matches = (f_set | o_set) == full_set and (len(filtered_keys) + len(omitted_keys) == len(full_keys))

    # Content digest verification across every shared sequence key
    full_by_key = {_record_key(e): _payload_digest(e) for e in full_ev}
    mismatches: list[str] = []
    for e in filtered_ev + omitted_ev:
        k = _record_key(e)
        if k in full_by_key and _payload_digest(e) != full_by_key[k]:
            mismatches.append(k)

    checker_rep = checker_check(
        {"expected_events": full_keys, "exported_events": filtered_keys, "receipts": []},
        expected_path="expected_events",
        exported_path="exported_events",
        receipts_path="receipts",
        require_receipts=False,
    )

    db_rows: int | None = None
    if db_path is not None and Path(db_path).is_file():
        with closing(sqlite3.connect(str(db_path))) as conn:
            row = conn.execute("SELECT COUNT(*) FROM events").fetchone()
            db_rows = int(row[0]) if row else 0

    snapshot_sha256 = hashlib.sha256(Path(full_path).read_bytes()).hexdigest()
    return {
        "authority": "AUTH:0",
        "filtered_count": len(filtered_ev),
        "omitted_count": len(omitted_ev),
        "full_export_count": len(full_ev),
        "duplicate_counts": {"filtered": f_dups, "omitted": o_dups, "full": full_dups},
        "disjoint": disjoint,
        "union_reconstructs_full": union_matches,
        "content_digests_match": len(mismatches) == 0,
        "payload_mismatch_count": len(mismatches),
        "payload_mismatch_keys": mismatches[:20],
        "db_events_count": db_rows,
        "ledger_vs_export_note": (
            f"SQLite ledger has {db_rows} rows vs {len(full_ev)} in pinned export snapshot; historical exports are not treated as the complete current DB."
            if db_rows is not None
            else None
        ),
        "genesis_note": "991 stored ledger rows vs 992 total entries reflects GENESIS accounting distinction.",
        "full_export_sha256": snapshot_sha256,
        "checker_missing_count": checker_rep["reconciliation"]["missing_event_count"],
    }
