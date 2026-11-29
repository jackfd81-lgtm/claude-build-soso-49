"""Transactional SQLite-backed Action Journal for Build 44.9 (Stabilization 004).

Reuses the proven SQLite WAL + synchronous=FULL + RLock + isolation_level=None
pattern established in build040_runtime.suit_runtime.SuitActionJournal with
concurrent multi-process initialization hardening (Stabilization 004):

- Sets PRAGMA busy_timeout=30000 immediately after opening SQLite before any
  WAL, synchronous, or DDL statements.
- Serializes cross-process initialization and monotonic checkpoint updates via
  POSIX flock (with bounded retry strictly on recognized transient lock errors:
  "database is locked", "database table is locked", "database schema is locked").
- Never suppresses corruption, disk failure, or permission errors.
- Preserves WAL, synchronous=FULL, O(1) tail lookup, BEGIN IMMEDIATE, UNIQUE(seq),
  hash-chain continuity, structured corruption detection, and provenance/resource fields.
"""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import random
import sqlite3
from threading import RLock
import time
from typing import Any, Callable, Iterator, TypeVar

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None  # type: ignore[assignment]

GENESIS_HASH = "0" * 64
DEFAULT_BUSY_TIMEOUT_MS = 30000
_TRANSIENT_LOCK_SUBSTRINGS = (
    "database is locked",
    "database table is locked",
    "database schema is locked",
)
_T = TypeVar("_T")


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def compute_ref(label: str, payload: Any) -> str:
    """Compute a deterministic provenance reference string for an input/output payload."""
    digest = hashlib.sha256(_canon(payload).encode("utf-8")).hexdigest()[:16]
    return f"{label}:sha256:{digest}"


def is_transient_lock_error(exc: BaseException) -> bool:
    """Return True ONLY for recognized transient SQLite lock contention errors."""
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    msg = str(exc).lower()
    return any(tok in msg for tok in _TRANSIENT_LOCK_SUBSTRINGS)


def _run_with_lock_retry(
    fn: Callable[[], _T],
    *,
    max_attempts: int = 12,
    base_delay_s: float = 0.01,
    max_delay_s: float = 0.25,
) -> _T:
    """Bounded retry strictly for transient SQLite lock contention."""
    attempt = 0
    while True:
        try:
            return fn()
        except sqlite3.OperationalError as exc:
            attempt += 1
            if not is_transient_lock_error(exc) or attempt >= max_attempts:
                raise
            delay = min(max_delay_s, base_delay_s * (2 ** min(attempt - 1, 5)))
            time.sleep(delay + random.uniform(0.0, 0.01))


@contextmanager
def _interprocess_lock(lock_path: Path) -> Iterator[None]:
    """Acquire an advisory POSIX flock for cross-process init/checkpoint serialization."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if fcntl is None:
        yield
        return
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _fsync_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically write and fsync a JSON file via temp-file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}.{time.time_ns()}")
    raw = json.dumps(data, sort_keys=True, indent=2) + "\n"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(raw)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    try:
        dir_fd = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def verify_jsonl_file(path: Path) -> tuple[bool, list[dict[str, Any]], str]:
    """Safely verify a JSONL journal export, handling malformed JSON structurally (SRC-004)."""
    entries: list[dict[str, Any]] = []
    if not path.exists():
        return False, entries, "journal_missing"
    prev = GENESIS_HASH
    try:
        raw_lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return False, entries, f"io_error:{exc}"
    idx = 0
    for line_no, ln in enumerate(raw_lines, 1):
        if not ln.strip():
            continue
        idx += 1
        try:
            e = json.loads(ln)
        except json.JSONDecodeError as exc:
            return False, entries, f"line {line_no}: malformed_json ({exc.msg})"
        if not isinstance(e, dict):
            return False, entries, f"line {line_no}: record_not_object"
        body = {k: v for k, v in e.items() if k != "entry_hash"}
        if e.get("prev_hash") != prev:
            return False, entries, f"line {line_no}: prev_hash mismatch"
        expected_hash = hashlib.sha256(_canon(body).encode("utf-8")).hexdigest()
        if expected_hash != e.get("entry_hash"):
            return False, entries, f"line {line_no}: entry_hash mismatch"
        if e.get("seq") != idx:
            return False, entries, f"line {line_no}: seq mismatch (expected {idx}, got {e.get('seq')})"
        prev = e["entry_hash"]
        entries.append(e)
    return True, entries, "ok"


class ProductionActionJournal:
    """Transactional, hash-chained, checkpoint-anchored SQLite production journal."""

    def __init__(self, db_path: Path, checkpoint_path: Path | None = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.checkpoint_path = (
            Path(checkpoint_path)
            if checkpoint_path is not None
            else self.db_path.with_name(self.db_path.stem + "_checkpoint.json")
        )
        self._lock_path = self.db_path.with_name(self.db_path.name + ".init.lock")
        self._lock = RLock()
        self._closed = False
        self._db = sqlite3.connect(
            str(self.db_path),
            timeout=DEFAULT_BUSY_TIMEOUT_MS / 1000.0,
            check_same_thread=False,
            isolation_level=None,
        )
        # Task A: Configure busy_timeout IMMEDIATELY before any WAL/FULL/DDL statements.
        self._db.execute(f"PRAGMA busy_timeout={DEFAULT_BUSY_TIMEOUT_MS}")
        self._initialize_schema_safely()

    def _initialize_schema_safely(self) -> None:
        """Serialize WAL/FULL/schema setup across concurrent startups with transient-lock retry."""
        def _init_once() -> None:
            with _interprocess_lock(self._lock_path):
                self._db.execute("PRAGMA journal_mode=WAL")
                self._db.execute("PRAGMA synchronous=FULL")
                self._db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS journal_entries (
                        seq INTEGER PRIMARY KEY,
                        ts_utc TEXT NOT NULL,
                        mission_id TEXT NOT NULL,
                        contract_sha256 TEXT NOT NULL,
                        principal TEXT NOT NULL,
                        operation TEXT NOT NULL,
                        capability TEXT NOT NULL,
                        decision TEXT NOT NULL,
                        decision_reason TEXT NOT NULL,
                        execution_status TEXT NOT NULL,
                        input_ref TEXT NOT NULL,
                        output_ref TEXT NOT NULL,
                        resources_json TEXT NOT NULL,
                        prev_hash TEXT NOT NULL,
                        entry_hash TEXT NOT NULL
                    )
                    """
                )

        try:
            _run_with_lock_retry(_init_once)
        except Exception:
            self._db.close()
            self._closed = True
            raise

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._db.close()
            self._closed = True

    def __enter__(self) -> "ProductionActionJournal":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _write_checkpoint(self, seq: int, entry_hash: str) -> dict[str, Any]:
        """Monotonically advance the fsync'd checkpoint anchor under cross-process lock."""
        with _interprocess_lock(self._lock_path):
            if self.checkpoint_path.exists():
                try:
                    existing = json.loads(self.checkpoint_path.read_text(encoding="utf-8"))
                    if isinstance(existing, dict) and int(existing.get("last_seq", 0)) > seq:
                        return existing
                except (OSError, ValueError, TypeError):
                    pass
            cp = {
                "schema_version": "journal-checkpoint/1.0",
                "last_seq": seq,
                "last_entry_hash": entry_hash,
                "updated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            cp["checkpoint_sha256"] = hashlib.sha256(_canon(cp).encode("utf-8")).hexdigest()
            _fsync_write_json(self.checkpoint_path, cp)
            return cp

    def append(
        self,
        *,
        mission_id: str,
        contract_sha256: str,
        principal: str,
        operation: str,
        capability: str,
        decision: str,
        reason: str,
        status: str,
        input_ref: str | None = None,
        output_ref: str | None = None,
        resources: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Atomically allocate next sequence, chain prev_hash, commit durably, and anchor checkpoint."""
        t0 = time.perf_counter()
        resolved_input = input_ref or compute_ref(
            "input",
            {"mission_id": mission_id, "operation": operation, "capability": capability, "principal": principal},
        )
        resolved_output = output_ref or compute_ref(
            "output",
            {"decision": decision, "reason": reason, "status": status},
        )

        def _commit_once() -> dict[str, Any]:
            with self._lock:
                self._db.execute("BEGIN IMMEDIATE")
                try:
                    row = self._db.execute(
                        "SELECT seq, entry_hash FROM journal_entries ORDER BY seq DESC LIMIT 1"
                    ).fetchone()
                    seq = (int(row[0]) + 1) if row is not None else 1
                    prev_hash = str(row[1]) if row is not None else GENESIS_HASH

                    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                    res_dict: dict[str, Any] = {
                        "duration_ms": elapsed_ms,
                        "pid": os.getpid(),
                        "storage_mode": "sqlite_wal_full",
                    }
                    if resources:
                        res_dict.update(resources)

                    entry: dict[str, Any] = {
                        "seq": seq,
                        "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "mission_id": mission_id,
                        "contract_sha256": contract_sha256,
                        "principal": principal,
                        "operation": operation,
                        "capability": capability,
                        "decision": decision,
                        "decision_reason": reason,
                        "execution_status": status,
                        "input_ref": resolved_input,
                        "output_ref": resolved_output,
                        "resources": res_dict,
                        "prev_hash": prev_hash,
                    }
                    entry["resources"]["payload_bytes"] = len(_canon(entry).encode("utf-8"))
                    entry["entry_hash"] = hashlib.sha256(_canon(entry).encode("utf-8")).hexdigest()

                    self._db.execute(
                        """
                        INSERT INTO journal_entries (
                            seq, ts_utc, mission_id, contract_sha256, principal,
                            operation, capability, decision, decision_reason,
                            execution_status, input_ref, output_ref, resources_json,
                            prev_hash, entry_hash
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry["seq"],
                            entry["ts_utc"],
                            entry["mission_id"],
                            entry["contract_sha256"],
                            entry["principal"],
                            entry["operation"],
                            entry["capability"],
                            entry["decision"],
                            entry["decision_reason"],
                            entry["execution_status"],
                            entry["input_ref"],
                            entry["output_ref"],
                            json.dumps(entry["resources"], sort_keys=True),
                            entry["prev_hash"],
                            entry["entry_hash"],
                        ),
                    )
                    self._db.execute("COMMIT")
                    return entry
                except Exception:
                    try:
                        self._db.execute("ROLLBACK")
                    except sqlite3.OperationalError:
                        pass
                    raise

        entry = _run_with_lock_retry(_commit_once)
        self._write_checkpoint(entry["seq"], entry["entry_hash"])
        return entry

    def verify(self, *, check_checkpoint: bool = True) -> tuple[bool, list[dict[str, Any]], str]:
        """Verify monotonic sequence, hash-chain continuity, JSON structure, and checkpoint anchor."""
        entries: list[dict[str, Any]] = []
        prev = GENESIS_HASH
        with self._lock:
            try:
                rows = _run_with_lock_retry(
                    lambda: self._db.execute(
                        """
                        SELECT seq, ts_utc, mission_id, contract_sha256, principal,
                               operation, capability, decision, decision_reason,
                               execution_status, input_ref, output_ref, resources_json,
                               prev_hash, entry_hash
                        FROM journal_entries
                        ORDER BY seq ASC
                        """
                    ).fetchall()
                )
            except sqlite3.DatabaseError as exc:
                return False, entries, f"sqlite_corruption:{exc}"

        for idx, r in enumerate(rows, 1):
            try:
                resources = json.loads(r[12])
            except (TypeError, json.JSONDecodeError) as exc:
                return False, entries, f"seq {r[0]}: malformed_resources_json ({exc})"
            entry: dict[str, Any] = {
                "seq": r[0],
                "ts_utc": r[1],
                "mission_id": r[2],
                "contract_sha256": r[3],
                "principal": r[4],
                "operation": r[5],
                "capability": r[6],
                "decision": r[7],
                "decision_reason": r[8],
                "execution_status": r[9],
                "input_ref": r[10],
                "output_ref": r[11],
                "resources": resources,
                "prev_hash": r[13],
            }
            stored_hash = r[14]
            if entry["seq"] != idx:
                return False, entries, f"seq {entry['seq']}: expected {idx}"
            if entry["prev_hash"] != prev:
                return False, entries, f"seq {entry['seq']}: prev_hash mismatch"
            expected_hash = hashlib.sha256(_canon(entry).encode("utf-8")).hexdigest()
            if expected_hash != stored_hash:
                return False, entries, f"seq {entry['seq']}: entry_hash mismatch"
            entry["entry_hash"] = stored_hash
            prev = stored_hash
            entries.append(entry)

        if check_checkpoint and entries and self.checkpoint_path.exists():
            try:
                cp = json.loads(self.checkpoint_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                return False, entries, f"checkpoint_malformed:{exc}"
            cp_body = {k: v for k, v in cp.items() if k != "checkpoint_sha256"}
            expected_cp_sha = hashlib.sha256(_canon(cp_body).encode("utf-8")).hexdigest()
            if cp.get("checkpoint_sha256") != expected_cp_sha:
                return False, entries, "checkpoint_digest_mismatch"
            if cp.get("last_seq") != entries[-1]["seq"] or cp.get("last_entry_hash") != entries[-1]["entry_hash"]:
                return False, entries, "checkpoint_chain_tip_mismatch"

        return True, entries, "ok"

    def recover_interrupted(self) -> dict[str, Any]:
        """Run WAL checkpoint and verify chain integrity after an interrupted session."""
        def _ckpt() -> None:
            with self._lock:
                self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

        _run_with_lock_retry(_ckpt)
        ok, entries, reason = self.verify(check_checkpoint=False)
        reconciled_checkpoint = False
        if ok and entries:
            self._write_checkpoint(entries[-1]["seq"], entries[-1]["entry_hash"])
            reconciled_checkpoint = True
        return {
            "recovered": ok,
            "reason": reason,
            "entries_verified": len(entries),
            "checkpoint_reconciled": reconciled_checkpoint,
        }

    def export_jsonl(self, target_path: Path) -> int:
        """Export verified journal entries to a canonical JSONL file with fsync."""
        ok, entries, reason = self.verify(check_checkpoint=False)
        if not ok:
            raise RuntimeError(f"Cannot export corrupted journal: {reason}")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with open(target_path, "w", encoding="utf-8") as fh:
            for e in entries:
                fh.write(json.dumps(e, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return len(entries)
