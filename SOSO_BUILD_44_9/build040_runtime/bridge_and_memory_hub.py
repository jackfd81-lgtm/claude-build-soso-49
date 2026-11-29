"""Build 44.9 (007.4) — Hardened 5-Bridge-Bucket & Cold Small49<->Big49 Memory Transfer Hub.

Authority ZERO. Hardened for Build 007.4:
  - Rejects invalid target buckets BEFORE any storage read or mutation.
  - Cold Small49 -> Big49 resolution (``resolve_small49_to_big49_cold``) does NOT
    require the original Big49 Pointer to remain in process memory: resolves
    directly from committed Big49 SQLite storage by (record_id, version, owner)
    and verifies the full 64-hex SHA-256 digest!
  - Rejects empty, shortened, malformed, stale, unauthorized, and forged digest
    references fail-closed.
"""
from __future__ import annotations

import json
import re
from typing import Any

from contract.historical_cognitive_ops import semantic_digest
from contract.sab_metacognition import SABValidationError
from realcog import ph6_brains_2208

_HEX64 = re.compile(r"^(?:sha256:)?[0-9a-f]{64}$")

TWELVE_BUCKET_REGISTRY: tuple[dict[str, Any], ...] = (
    {"bucket": "cognitive", "pool": "big", "global_start": 0, "global_end": 1279, "capacity": 1280, "char_cap": 512, "producers": ["L02", "L21", "U14"], "consumers": ["L30", "U08", "U15"]},
    {"bucket": "association", "pool": "big", "global_start": 1280, "global_end": 1599, "capacity": 320, "char_cap": 512, "producers": ["L33", "L34"], "consumers": ["U31", "U32", "U33"]},
    {"bucket": "history", "pool": "small", "global_start": 1600, "global_end": 1855, "capacity": 256, "char_cap": 512, "producers": ["L21", "L22"], "consumers": ["L24", "L40"]},
    {"bucket": "active", "pool": "small", "global_start": 1856, "global_end": 1919, "capacity": 64, "char_cap": 512, "producers": ["L05", "L37", "U11"], "consumers": ["L32", "U12"]},
    {"bucket": "workspace_micro", "pool": "small", "global_start": 1920, "global_end": 1943, "capacity": 24, "char_cap": 64, "producers": ["L01"], "consumers": ["L03"]},
    {"bucket": "workspace_medium", "pool": "small", "global_start": 1944, "global_end": 1983, "capacity": 40, "char_cap": 250, "producers": ["L41"], "consumers": ["U41"]},
    {"bucket": "workspace_large", "pool": "small", "global_start": 1984, "global_end": 2047, "capacity": 64, "char_cap": 500, "producers": ["L42"], "consumers": ["U42"]},
    {"bucket": "bridge_macro", "pool": "small", "global_start": 2048, "global_end": 2057, "capacity": 10, "char_cap": 1000, "producers": ["L31"], "consumers": ["U16"]},
    {"bucket": "bridge_projection", "pool": "small", "global_start": 2058, "global_end": 2097, "capacity": 40, "char_cap": 500, "producers": ["L33"], "consumers": ["U32"]},
    {"bucket": "bridge_path", "pool": "small", "global_start": 2098, "global_end": 2117, "capacity": 20, "char_cap": 250, "producers": ["L36"], "consumers": ["U36"]},
    {"bucket": "bridge_typed", "pool": "small", "global_start": 2118, "global_end": 2177, "capacity": 60, "char_cap": 128, "producers": ["L39"], "consumers": ["U39"]},
    {"bucket": "bridge_pointer", "pool": "small", "global_start": 2178, "global_end": 2207, "capacity": 30, "char_cap": 64, "producers": ["L40"], "consumers": ["U40"]},
)

FIVE_BRIDGE_BUCKETS: tuple[str, ...] = (
    "bridge_macro",
    "bridge_projection",
    "bridge_path",
    "bridge_typed",
    "bridge_pointer",
)


def write_bridge_record(
    small_store: ph6_brains_2208.Small49,
    *,
    bucket: str,
    record_id: str,
    owner: str,
    payload: dict[str, Any],
) -> ph6_brains_2208.Pointer:
    if bucket not in FIVE_BRIDGE_BUCKETS:
        raise SABValidationError(f"unsupported bridge bucket: {bucket!r}", "INVALID_BRIDGE_BUCKET")
    content = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return small_store.put(
        ph6_brains_2208.Block(
            record_id=record_id,
            owner=owner,
            bucket=bucket,
            content=content,
            graph="G_S",
        ),
        principal=owner,
    )


def transfer_big49_to_small49(
    big_store: ph6_brains_2208.Big49,
    small_store: ph6_brains_2208.Small49,
    *,
    big_ptr: ph6_brains_2208.Pointer,
    owner: str,
    target_bucket: str,
    small_record_id: str,
) -> dict[str, Any]:
    """Governed Big49 -> Small49 transfer. Validates target_bucket BEFORE any storage access."""
    if target_bucket not in ph6_brains_2208.SMALL:
        raise SABValidationError(f"invalid Small49 target bucket: {target_bucket!r}", "INVALID_TARGET_BUCKET")

    big_row = big_store.read(big_ptr, principal=owner)
    big_digest = semantic_digest({"content": big_row["content"], "version": big_ptr.version})

    if target_bucket == "bridge_pointer":
        # Compact pointer (<=64 chars): resolved to full 64-hex digest via committed Big49 SQLite
        content = f"{big_ptr.record_id}|{big_ptr.version}|{big_ptr.digest[:16]}"
    else:
        # Full 64-hex digest stored in structured Small49 bridge/workspace buckets
        ref_obj = {
            "big_id": big_ptr.record_id,
            "rev": big_ptr.version,
            "d": big_ptr.digest,
            "advisory": True,
        }
        content = json.dumps(ref_obj, sort_keys=True, separators=(",", ":"))

    small_ptr = small_store.put(
        ph6_brains_2208.Block(
            record_id=small_record_id,
            owner=owner,
            bucket=target_bucket,
            content=content,
            graph="G_S",
        ),
        principal=owner,
    )
    return {
        "direction": "BIG49_TO_SMALL49",
        "big_pointer": big_ptr,
        "small_pointer": small_ptr,
        "target_bucket": target_bucket,
        "big_digest": big_digest,
        "advisory_only": True,
        "authority": 0,
    }


def resolve_small49_to_big49_cold(
    small_store: ph6_brains_2208.Small49,
    big_store: ph6_brains_2208.Big49,
    *,
    small_ptr: ph6_brains_2208.Pointer,
    principal: str,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Resolve a Small49 reference directly from committed Big49 SQLite WITHOUT an in-memory big_ptr.

    Rejects empty, shortened (for structured buckets), malformed, stale,
    unauthorized, and forged digest references fail-closed.
    """
    small_row = small_store.read(small_ptr, principal=principal)
    raw = small_row.get("content")
    if not isinstance(raw, str) or not raw.strip():
        raise SABValidationError("empty Small49 reference", "MALFORMED_REFERENCE")

    is_compact_ptr = small_row.get("bucket") == "bridge_pointer"
    if is_compact_ptr:
        parts = raw.split("|")
        if len(parts) != 3 or not parts[0] or not parts[2] or len(parts[2]) < 16:
            raise SABValidationError("malformed bridge_pointer reference", "MALFORMED_REFERENCE")
        ref_id, ref_rev, ref_d = parts[0], int(parts[1]), parts[2]
    else:
        try:
            parsed = json.loads(raw)
        except Exception as exc:
            raise SABValidationError("malformed JSON reference", "MALFORMED_REFERENCE") from exc
        if not isinstance(parsed, dict):
            raise SABValidationError("reference must be JSON object", "MALFORMED_REFERENCE")
        ref_id = parsed.get("big_id")
        ref_rev = parsed.get("rev")
        ref_d = parsed.get("d")
        if not isinstance(ref_id, str) or not ref_id or type(ref_rev) is not int:
            raise SABValidationError("missing big_id or rev in Small49 reference", "MALFORMED_REFERENCE")
        if not isinstance(ref_d, str) or not _HEX64.match(ref_d):
            raise SABValidationError("reference digest must be a full 64-hex SHA-256 digest", "SHORTENED_OR_INVALID_DIGEST")

    if expected_revision is not None and ref_rev != int(expected_revision):
        raise SABValidationError("Small49 reference revision mismatch", "STALE_REVISION")

    # Query committed Big49 SQLite directly (cold restart safe — no in-memory big_ptr required!)
    db_row = big_store.db.execute(
        "SELECT owner, version, digest FROM blocks WHERE pool='big' AND record_id=?",
        (ref_id,),
    ).fetchone()
    if db_row is None:
        raise SABValidationError(f"referenced Big49 record not found: {ref_id!r}", "REFERENCE_NOT_FOUND")
    db_owner, db_ver, db_digest = db_row[0], int(db_row[1]), str(db_row[2])

    if db_ver != ref_rev:
        raise SABValidationError(f"stale Big49 revision: ref={ref_rev}, stored={db_ver}", "STALE_REVISION")
    if is_compact_ptr:
        if not db_digest.startswith(ref_d):
            raise SABValidationError("forged bridge_pointer digest prefix", "FORGED_DIGEST")
    else:
        if db_digest != ref_d:
            raise SABValidationError("forged full 64-hex Big49 digest", "FORGED_DIGEST")

    reconstructed_ptr = ph6_brains_2208.Pointer(ref_id, db_ver, db_digest, db_owner, "big")
    # Enforces Big49 owner/region authorization via trusted read()!
    big_row = big_store.read(reconstructed_ptr, principal=principal)
    return {
        "direction": "SMALL49_TO_BIG49_COLD",
        "resolved": True,
        "record_id": ref_id,
        "revision": db_ver,
        "owner": big_row.get("owner", db_owner),
        "bucket": big_row.get("bucket"),
        "content": big_row["content"],
        "digest": db_digest,
        "advisory_only": True,
        "authority": 0,
    }


def resolve_small49_to_big49(
    small_store: ph6_brains_2208.Small49,
    big_store: ph6_brains_2208.Big49,
    *,
    small_ptr: ph6_brains_2208.Pointer,
    big_ptr: ph6_brains_2208.Pointer | None = None,
    principal: str,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Backward-compatible wrapper delegating to cold SQLite-backed resolution."""
    res = resolve_small49_to_big49_cold(
        small_store, big_store,
        small_ptr=small_ptr,
        principal=principal,
        expected_revision=expected_revision,
    )
    if big_ptr is not None and (res["record_id"] != big_ptr.record_id or res["digest"] != big_ptr.digest):
        raise SABValidationError("resolved Big49 record mismatched supplied big_ptr", "REFERENCE_MISMATCH")
    return res
