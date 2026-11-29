"""Build 44.9 — Phase A (Build 006.1) Integrity Stabilization Regression Suite.

Covers:
A1/A2/A3 — All 16 association-edge safety, collision, wraparound, saturation,
           fail-closed error taxonomy, concurrency, restart, legacy 1280,
           explicit-index, missing-slot probe, and range/family rejection fixtures.
A4       — Full 2,208-address logical capacity saturation across all 12 buckets
           (BIG: 1,600; SMALL: 608), restart recovery verification of all 2,208
           records, and fail-closed rejection of the (capacity + 1)th record
           in every bucket without losing acknowledged records.
"""
from __future__ import annotations

import concurrent.futures
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import Any

from build040_runtime.standalone import local_runtime
from contract.cognitive_map import (
    ASSOCIATION_BUCKET_SIZE,
    ASSOCIATION_BUCKET_START,
    AssociationEdge,
    ValidationError,
    association_edge_address,
    load_edge,
    record_use,
    store_edge,
)
from crampu.controller import AuthorizationError, IntegrityError
from realcog import ph6_brains_2208

# Deterministically colliding edge IDs verified via SHA-256 mod 320:
COLLIDE_A = "edge:probe-0011"  # hashes to 1451
COLLIDE_B = "edge:probe-0017"  # hashes to 1451
WRAP_A = "edge:probe-0281"     # hashes to 1599
WRAP_B = "edge:probe-0504"     # hashes to 1599


def _edge(edge_id: str, *, max_uses: int = 100, uses: int = 0) -> AssociationEdge:
    return AssociationEdge(
        edge_id=edge_id,
        origin_specialty="Legal",
        target_specialty="Medical",
        source_op="L33",
        source_output_port="handoff_out",
        target_op="U32",
        target_input_port="handoff_in",
        purpose=f"Association route for {edge_id}",
        permitted_scope=["toxicology"],
        excluded_scope=["sentencing"],
        trigger_refs=["ev:1"],
        supporting_evidence_refs=["ev:1"],
        priority_rule="narrowest_scope",
        max_uses=max_uses,
        enabled=True,
        uses=uses,
    )


class _FaultInjectingAdapter:
    """Wraps a real adapter to inject UNAUTHORIZED, CORRUPTED_RECORD, or STORAGE_FAILURE on one index."""

    def __init__(self, inner: Any, fault_index: int, exc: Exception | None = None, corrupt_payload: Any = None) -> None:
        self._inner = inner
        self.controller = inner.controller
        self._fault_index = fault_index
        self._exc = exc
        self._corrupt_payload = corrupt_payload

    def read(self, agent_id: str, family: str, index: int) -> dict[str, Any]:
        if index == self._fault_index:
            if self._exc is not None:
                raise self._exc
            return self._corrupt_payload
        return self._inner.read(agent_id, family, index)

    def write_and_sync(self, *args: Any, **kwargs: Any) -> Any:
        return self._inner.write_and_sync(*args, **kwargs)


class TestAssociationEdgeIntegrity0061(unittest.TestCase):
    def _register_all_assoc(self, controller: Any, owner: str, admin: str) -> None:
        for idx in range(ASSOCIATION_BUCKET_START, ASSOCIATION_BUCKET_START + ASSOCIATION_BUCKET_SIZE):
            controller.register_block_owner(idx, owner, admin)

    # 1 & 2: Deliberate hash collision + linear probing through multiple occupied addresses
    def test_01_02_deliberate_hash_collision_and_multi_step_linear_probing(self) -> None:
        self.assertEqual(association_edge_address(COLLIDE_A), association_edge_address(COLLIDE_B))
        base = association_edge_address(COLLIDE_A)
        admin = "admin-0061-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            with local_runtime(Path(tmp), admin) as (controller, closet, _):
                self._register_all_assoc(controller, "L33", admin)
                # Pre-occupy base + 1 explicitly to force a 2-step probe for COLLIDE_B
                blocker = _edge("edge:blocker-step1")
                c_block = store_edge(blocker, closet.suit.adapter, "L33", index=base + 1)
                self.assertEqual(c_block["block_index"], base + 1)

                c_a = store_edge(_edge(COLLIDE_A), closet.suit.adapter, "L33")
                c_b = store_edge(_edge(COLLIDE_B), closet.suit.adapter, "L33")
                self.assertEqual(c_a["block_index"], base)
                self.assertEqual(c_b["block_index"], base + 2)

                self.assertEqual(load_edge(closet.suit.adapter, "L33", edge_id=COLLIDE_A).edge_id, COLLIDE_A)
                self.assertEqual(load_edge(closet.suit.adapter, "L33", edge_id=COLLIDE_B).edge_id, COLLIDE_B)

    # 3: Wraparound from 1599 to 1280
    def test_03_wraparound_from_1599_to_1280(self) -> None:
        self.assertEqual(association_edge_address(WRAP_A), 1599)
        self.assertEqual(association_edge_address(WRAP_B), 1599)
        admin = "admin-0061-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            with local_runtime(Path(tmp), admin) as (controller, closet, _):
                self._register_all_assoc(controller, "L33", admin)
                c1 = store_edge(_edge(WRAP_A), closet.suit.adapter, "L33")
                c2 = store_edge(_edge(WRAP_B), closet.suit.adapter, "L33")
                self.assertEqual(c1["block_index"], 1599)
                self.assertEqual(c2["block_index"], 1280)
                self.assertEqual(load_edge(closet.suit.adapter, "L33", edge_id=WRAP_B).edge_id, WRAP_B)

    # 4 & 5: Full occupancy of all 320 association addresses + rejection of 321st
    def test_04_05_full_320_occupancy_and_321st_rejection(self) -> None:
        admin = "admin-0061-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            with local_runtime(Path(tmp), admin) as (controller, closet, _):
                self._register_all_assoc(controller, "L33", admin)
                placed: dict[str, int] = {}
                for i in range(ASSOCIATION_BUCKET_SIZE):
                    eid = f"edge:sat-{i:03d}"
                    c = store_edge(_edge(eid), closet.suit.adapter, "L33")
                    placed[eid] = c["block_index"]
                self.assertEqual(len(set(placed.values())), ASSOCIATION_BUCKET_SIZE)

                # 321st distinct edge must fail closed with ASSOCIATION_FULL
                with self.assertRaises(ValidationError) as ctx:
                    store_edge(_edge("edge:sat-overflow-321"), closet.suit.adapter, "L33")
                self.assertEqual(ctx.exception.code, "ASSOCIATION_FULL")

                # Previously acknowledged edges remain intact
                sample_id = "edge:sat-000"
                self.assertEqual(
                    load_edge(closet.suit.adapter, "L33", index=placed[sample_id]).edge_id,
                    sample_id,
                )

    # 6: Explicit-index overwrite attempt of different edge_id rejected fail-closed
    def test_06_explicit_index_overwrite_different_edge_rejected(self) -> None:
        admin = "admin-0061-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            with local_runtime(Path(tmp), admin) as (controller, closet, _):
                self._register_all_assoc(controller, "L33", admin)
                store_edge(_edge("edge:orig-1280"), closet.suit.adapter, "L33", index=1280)
                with self.assertRaises(ValidationError) as ctx:
                    store_edge(_edge("edge:intruder-1280"), closet.suit.adapter, "L33", index=1280)
                self.assertEqual(ctx.exception.code, "EDGE_COLLISION")
                # Original edge preserved
                self.assertEqual(load_edge(closet.suit.adapter, "L33", index=1280).edge_id, "edge:orig-1280")

    # 7, 8, 9: Unauthorized, Corrupted, and Storage failures NEVER treated as empty
    def test_07_08_09_fail_closed_on_unauthorized_corrupted_and_storage_failure(self) -> None:
        base = association_edge_address(COLLIDE_A)
        admin = "admin-0061-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            with local_runtime(Path(tmp), admin) as (controller, closet, _):
                self._register_all_assoc(controller, "L33", admin)

                # 7: UNAUTHORIZED
                unauth_adapter = _FaultInjectingAdapter(
                    closet.suit.adapter, base, exc=AuthorizationError("block not assigned")
                )
                with self.assertRaises(AuthorizationError):
                    store_edge(_edge(COLLIDE_A), unauth_adapter, "L33")

                # 8a: CORRUPTED_RECORD (IntegrityError)
                corrupt_adapter = _FaultInjectingAdapter(
                    closet.suit.adapter, base, exc=IntegrityError("COOL checksum mismatch")
                )
                with self.assertRaises(IntegrityError):
                    store_edge(_edge(COLLIDE_A), corrupt_adapter, "L33")

                # 8b: CORRUPTED_RECORD (malformed payload structure)
                malformed_adapter = _FaultInjectingAdapter(
                    closet.suit.adapter, base, corrupt_payload={"payload": {"unexpected": 123}}
                )
                with self.assertRaises(ValidationError) as ctx:
                    store_edge(_edge(COLLIDE_A), malformed_adapter, "L33")
                self.assertEqual(ctx.exception.code, "CORRUPTED_RECORD")

                # 9: STORAGE_FAILURE (sqlite3.OperationalError)
                storage_adapter = _FaultInjectingAdapter(
                    closet.suit.adapter, base, exc=sqlite3.OperationalError("disk I/O error")
                )
                with self.assertRaises(sqlite3.OperationalError):
                    store_edge(_edge(COLLIDE_A), storage_adapter, "L33")

    # 10 & 11: Concurrent allocation of colliding edge IDs + concurrent record_use()
    def test_10_11_concurrent_colliding_allocation_and_concurrent_uses_updates(self) -> None:
        admin = "admin-0061-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            with local_runtime(Path(tmp), admin) as (controller, closet, _):
                self._register_all_assoc(controller, "L33", admin)

                def _store_one(eid: str) -> int:
                    return store_edge(_edge(eid), closet.suit.adapter, "L33")["block_index"]

                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    f1 = pool.submit(_store_one, COLLIDE_A)
                    f2 = pool.submit(_store_one, COLLIDE_B)
                    idx1, idx2 = f1.result(), f2.result()

                self.assertNotEqual(idx1, idx2)
                self.assertEqual(load_edge(closet.suit.adapter, "L33", edge_id=COLLIDE_A).edge_id, COLLIDE_A)
                self.assertEqual(load_edge(closet.suit.adapter, "L33", edge_id=COLLIDE_B).edge_id, COLLIDE_B)

                # 11a: Stale revision rejected when two callers pass same uses=0 snapshot
                e0 = load_edge(closet.suit.adapter, "L33", edge_id=COLLIDE_A)
                e1 = record_use(e0, closet.suit.adapter, "L33")
                self.assertEqual(e1.uses, 1)
                with self.assertRaises(ValidationError) as ctx:
                    record_use(e0, closet.suit.adapter, "L33")
                self.assertEqual(ctx.exception.code, "STALE_REVISION")

                # 11b: Atomic concurrent increments lose zero updates
                def _inc(_i: int) -> int:
                    cur = load_edge(closet.suit.adapter, "L33", edge_id=COLLIDE_B)
                    return record_use(cur, closet.suit.adapter, "L33", atomic_increment=True).uses

                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                    results = list(pool.map(_inc, range(8)))
                self.assertEqual(sorted(results), list(range(1, 9)))
                self.assertEqual(load_edge(closet.suit.adapter, "L33", edge_id=COLLIDE_B).uses, 8)

    # 12, 13, 14, 15, 16: Restart recovery, legacy 1280, explicit non-hash index,
    #                     missing gap in probe sequence, and invalid family/range
    def test_12_to_16_restart_legacy_explicit_probe_gap_and_invalid_bounds(self) -> None:
        admin = "admin-0061-secret-token-2026"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with local_runtime(root, admin) as (controller, closet, _):
                self._register_all_assoc(controller, "L33", admin)

                # 13: Legacy record at 1280
                legacy_edge = _edge("edge:legacy-1280")
                store_edge(legacy_edge, closet.suit.adapter, "L33", index=1280)

                # 14: Explicit-index record stored outside its normal hash-probe sequence
                non_hash_edge = _edge("edge:explicit-offhash")
                off_idx = 1280 + ((association_edge_address(non_hash_edge.edge_id) - 1280 + 50) % 320)
                store_edge(non_hash_edge, closet.suit.adapter, "L33", index=off_idx)

                # 15: Missing gap at primary hash slot (edge stored at base + 1 while base is EMPTY)
                gap_edge = _edge("edge:after-gap")
                gap_base = association_edge_address(gap_edge.edge_id)
                gap_idx = 1280 + ((gap_base - 1280 + 1) % 320)
                store_edge(gap_edge, closet.suit.adapter, "L33", index=gap_idx)

                # 16: Invalid family and out-of-range index rejected fail-closed
                with self.assertRaises(ValidationError) as c_fam:
                    store_edge(_edge("edge:bad-fam"), closet.suit.adapter, "L33", family="SMALL49")
                self.assertEqual(c_fam.exception.code, "FAMILY")

                for bad_idx in (1279, 1600):
                    with self.assertRaises(ValidationError) as c_rng:
                        store_edge(_edge("edge:bad-idx"), closet.suit.adapter, "L33", index=bad_idx)
                    self.assertEqual(c_rng.exception.code, "INDEX_RANGE")

            # 12: Restart recovery from disk + exact edge_id lookup for all three
            with local_runtime(root, admin) as (_, closet2, _):
                self.assertEqual(load_edge(closet2.suit.adapter, "L33").edge_id, "edge:legacy-1280")
                self.assertEqual(
                    load_edge(closet2.suit.adapter, "L33", edge_id="edge:explicit-offhash").edge_id,
                    "edge:explicit-offhash",
                )
                self.assertEqual(
                    load_edge(closet2.suit.adapter, "L33", edge_id="edge:after-gap").edge_id,
                    "edge:after-gap",
                )


class TestFull2208AddressSaturationAndRestart0061(unittest.TestCase):
    def test_all_12_buckets_2208_logical_addresses_saturate_survive_restart_and_reject_overflow(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sr0061_2208_") as tmp:
            big_db = Path(tmp) / "big49.db"
            small_db = Path(tmp) / "small49.db"
            manifest_records: list[dict[str, Any]] = []

            big = ph6_brains_2208.Big49(big_db)
            small = ph6_brains_2208.Small49(small_db)
            try:
                global_addr = 0
                for bucket, (capacity, _cap) in ph6_brains_2208.BIG.items():
                    for local_i in range(capacity):
                        rid = f"big_{bucket}_{local_i:04d}"
                        payload = f"g{global_addr}:{bucket}:{local_i}"
                        ptr = big.put(
                            ph6_brains_2208.Block(
                                record_id=rid,
                                owner="L01",
                                bucket=bucket,
                                content=payload,
                                graph="G_S",
                            ),
                            principal="L01",
                        )
                        manifest_records.append({
                            "pool": "big",
                            "global_address": global_addr,
                            "local_address": local_i,
                            "bucket": bucket,
                            "owner": "L01",
                            "record_id": ptr.record_id,
                            "version": ptr.version,
                            "digest": ptr.digest,
                            "payload": payload,
                            "ptr": ptr,
                        })
                        global_addr += 1
                    # (capacity + 1)th distinct record in full bucket MUST reject
                    with self.assertRaises(ph6_brains_2208.Rejected):
                        big.put(
                            ph6_brains_2208.Block(
                                record_id=f"big_{bucket}_overflow",
                                owner="L01",
                                bucket=bucket,
                                content="overflow",
                                graph="G_S",
                            ),
                            principal="L01",
                        )

                for bucket, (capacity, _cap) in ph6_brains_2208.SMALL.items():
                    for local_i in range(capacity):
                        rid = f"small_{bucket}_{local_i:04d}"
                        payload = f"g{global_addr}:{bucket}:{local_i}"
                        ptr = small.put(
                            ph6_brains_2208.Block(
                                record_id=rid,
                                owner="L01",
                                bucket=bucket,
                                content=payload,
                                graph="G_S",
                            ),
                            principal="L01",
                        )
                        manifest_records.append({
                            "pool": "small",
                            "global_address": global_addr,
                            "local_address": local_i,
                            "bucket": bucket,
                            "owner": "L01",
                            "record_id": ptr.record_id,
                            "version": ptr.version,
                            "digest": ptr.digest,
                            "payload": payload,
                            "ptr": ptr,
                        })
                        global_addr += 1
                    # (capacity + 1)th distinct record in full bucket MUST reject
                    with self.assertRaises(ph6_brains_2208.Rejected):
                        small.put(
                            ph6_brains_2208.Block(
                                record_id=f"small_{bucket}_overflow",
                                owner="L01",
                                bucket=bucket,
                                content="overflow",
                                graph="G_S",
                            ),
                            principal="L01",
                        )

                self.assertEqual(global_addr, 2208)
                self.assertEqual(len(manifest_records), 2208)
            finally:
                big.close()
                small.close()

            # Reopen both SQLite stores from disk and verify ALL 2,208 records intact
            big2 = ph6_brains_2208.Big49(big_db)
            small2 = ph6_brains_2208.Small49(small_db)
            try:
                big2.verify()
                small2.verify()
                verified = 0
                for rec in manifest_records:
                    store = big2 if rec["pool"] == "big" else small2
                    row = store.read(rec["ptr"], principal="L01")
                    self.assertEqual(row["content"], rec["payload"])
                    verified += 1
                self.assertEqual(verified, 2208)
            finally:
                big2.close()
                small2.close()


if __name__ == "__main__":
    unittest.main()
