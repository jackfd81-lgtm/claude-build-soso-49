#!/usr/bin/env python3
"""Fail-closed accounting checker for TRACE-002 export evidence.

The checker never assumes that reported counts are true. It reads explicit
collections from a JSON document, compares IDs, and reports reproduced counts,
missing/unexpected IDs, duplicates, and receipt-count disagreements.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "TRACE-002-EXPORT-ACCOUNTING-v1"
DEFAULT_PATHS = {
    "expected": "expected_events",
    "exported": "exported_events",
    "receipts": "receipts",
}
ID_FIELDS = ("event_id", "id", "eventId", "eventID", "uid", "key")


class InputError(ValueError):
    pass


def load_json(path: str) -> Any:
    try:
        with Path(path).open(encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError as exc:
        raise InputError(f"input file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise InputError(f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc


def get_path(document: Any, path: str) -> Any:
    value = document
    if path in ("", "."):
        return value
    for part in path.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        else:
            raise InputError(f"path not found: {path}")
    return value


def collection(document: Any, path: str, label: str) -> list[Any]:
    value = get_path(document, path)
    if not isinstance(value, list):
        raise InputError(f"{label} path {path!r} must resolve to a JSON array")
    return value


def item_id(item: Any, label: str, index: int, field: str | None) -> str:
    if isinstance(item, (str, int)) and not isinstance(item, bool):
        return str(item)
    if not isinstance(item, dict):
        raise InputError(f"{label}[{index}] must be an object or scalar ID")
    candidates = (field,) if field else ID_FIELDS
    for key in candidates:
        if key and key in item and isinstance(item[key], (str, int)) and not isinstance(item[key], bool):
            return str(item[key])
    raise InputError(f"{label}[{index}] has no usable ID field; tried {', '.join(candidates)}")


def ids(items: list[Any], label: str, field: str | None) -> list[str]:
    return [item_id(item, label, i, field) for i, item in enumerate(items)]


def duplicates(values: list[str]) -> dict[str, int]:
    return {key: count for key, count in Counter(values).items() if count > 1}


def count_claim(document: Any, paths: tuple[str, ...]) -> tuple[str | None, int | None]:
    for path in paths:
        try:
            value = get_path(document, path)
        except InputError:
            continue
        if isinstance(value, int) and not isinstance(value, bool):
            return path, value
    return None, None


def check(document: Any, *, expected_path: str, exported_path: str, receipts_path: str,
          id_field: str | None = None, require_receipts: bool = True) -> dict[str, Any]:
    expected_items = collection(document, expected_path, "expected events")
    exported_items = collection(document, exported_path, "exported events")
    receipt_items = collection(document, receipts_path, "receipts") if require_receipts else []

    expected = ids(expected_items, "expected_events", id_field)
    exported = ids(exported_items, "exported_events", id_field)
    receipts = ids(receipt_items, "receipts", id_field)

    expected_set, exported_set, receipt_set = set(expected), set(exported), set(receipts)
    claimed_path, claimed_receipts = count_claim(document, ("receipt_count", "reported_receipt_count", "summary.receipt_count"))

    fixture_status = document.get("fixture_status") if isinstance(document, dict) else None
    evidence_classification = "SYNTHETIC_REGRESSION_ONLY" if isinstance(fixture_status, str) and fixture_status.startswith("SYNTHETIC") else "REPRODUCED_FROM_SUPPLIED_JSON"
    report: dict[str, Any] = {
        "checker": "TRACE-002 export accounting",
        "schema_version": SCHEMA_VERSION,
        "status": "RECONCILED" if not (expected_set - exported_set or exported_set - expected_set or duplicates(exported) or duplicates(receipts) or (claimed_receipts is not None and claimed_receipts != len(receipts))) else "MISMATCH",
        "reproduced": {
            "expected_event_count": len(expected),
            "exported_event_count": len(exported),
            "unique_expected_event_count": len(expected_set),
            "unique_exported_event_count": len(exported_set),
            "receipt_count": len(receipts),
            "unique_receipt_count": len(receipt_set),
        },
        "paths": {"expected": expected_path, "exported": exported_path, "receipts": receipts_path},
        "missing_event_ids": sorted(expected_set - exported_set),
        "unexpected_exported_event_ids": sorted(exported_set - expected_set),
        "duplicate_exported_event_ids": duplicates(exported),
        "duplicate_receipt_event_ids": duplicates(receipts),
        "receipt_count_claim": {"path": claimed_path, "value": claimed_receipts, "matches_reproduced": claimed_receipts is None or claimed_receipts == len(receipts)},
        "receipt_ids_not_exported": sorted(receipt_set - exported_set),
        "exported_ids_without_receipts": sorted(exported_set - receipt_set),
        "authority": "AUTH:0",
        "execution_status": "NOT_AUTHORIZED",
        "evidence_classification": evidence_classification,
    }
    report["reconciliation"] = {
        "missing_event_count": len(report["missing_event_ids"]),
        "exported_minus_expected_count": len(report["unexpected_exported_event_ids"]),
        "receipt_count_delta_vs_claim": None if claimed_receipts is None else len(receipts) - claimed_receipts,
        "receipt_count_delta_vs_exported": len(receipts) - len(exported),
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trace002_export_checker")
    parser.add_argument("input", help="TRACE-002 JSON input")
    parser.add_argument("--expected-path", default=DEFAULT_PATHS["expected"])
    parser.add_argument("--exported-path", default=DEFAULT_PATHS["exported"])
    parser.add_argument("--receipts-path", default=DEFAULT_PATHS["receipts"])
    parser.add_argument("--id-field", help="explicit ID field; default tries common fields")
    parser.add_argument("--no-receipts", action="store_true", help="allow input without a receipts collection")
    parser.add_argument("--output", help="write report JSON to this path instead of stdout")
    args = parser.parse_args(argv)
    try:
        report = check(load_json(args.input), expected_path=args.expected_path, exported_path=args.exported_path, receipts_path=args.receipts_path, id_field=args.id_field, require_receipts=not args.no_receipts)
    except InputError as exc:
        report = {"checker": "TRACE-002 export accounting", "schema_version": SCHEMA_VERSION, "status": "INPUT_ERROR", "error": str(exc), "authority": "AUTH:0", "execution_status": "NOT_AUTHORIZED", "evidence_classification": "NOT_REPRODUCED"}
        payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(payload, encoding="utf-8")
        else:
            print(payload, end="", file=sys.stderr)
        return 2
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 0 if report["status"] == "RECONCILED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
