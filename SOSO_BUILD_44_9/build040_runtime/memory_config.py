"""Configurable memory-cooperation switch (experiment/44.1-coherence-integration).

Stage 2 of the Build 44.1 cognitive-integration experiment adds four
selectable memory-access strategies to the investigation pathway:

* ``direct`` — the consuming function retrieves an authorized record itself
  through the Suit memory API.
* ``fetcher`` — another existing slot retrieves the record for the consumer.
  The fetcher is a courier, not an authority: the record is verified by the
  memory layer (revision, record identity, authorization) exactly as a
  direct retrieval is, and the fetcher's identity is recorded only as the
  serving function.
* ``holder`` — the case keeps a bounded set of revision-checked *references*
  (record id, family, address, revision, txid). A holder never returns a
  cached interpretation as if it were an original observation: the value
  returned is always re-read from COOL at the verified revision, and a
  reference whose revision no longer matches COOL is stale, evicted, and
  re-fetched.
* ``hybrid`` — holder first, then direct retrieval on a miss or a stale
  reference.

The strategies are roles attached to the existing investigation, not new
brain slots. Every strategy uses the same underlying authorized memory API
(``Investigation._memory_retrieve``), so a record retrieved by any strategy
carries the same trace: producer, revision, txid, consumer, serving
function, and decision effect.

A configuration is a small versioned, digested record (same pattern as
``coherence_config.py``). The digest is the sha256 of the canonical JSON of
the record without the digest field. Loading rejects unknown keys, a
non-boolean switch, an unknown strategy, a non-string fetcher slot, and a
digest that does not match the content. A case pins the configuration it ran
under (``case["memory_config"]``); a pinned configuration governs the case
through completion and restart, so switching the Investigation's default
cannot silently alter an in-progress case's memory policy.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONFIG_SCHEMA_VERSION = "memory-config/1.0"

STRATEGIES = ("direct", "fetcher", "holder", "hybrid")
DEFAULT_FETCHER_SLOT = "L04"
DEFAULT_HOLDER_MAX_ENTRIES = 8


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class MemoryConfig:
    """One validated memory-cooperation configuration."""

    config_id: str
    revision: int
    enabled: bool
    strategy: str
    fetcher_slot: str
    holder_max_entries: int
    digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": CONFIG_SCHEMA_VERSION,
            "config_id": self.config_id,
            "revision": self.revision,
            "memory_cooperation_enabled": self.enabled,
            "strategy": self.strategy,
            "fetcher_slot": self.fetcher_slot,
            "holder_max_entries": self.holder_max_entries,
            "digest": self.digest,
        }

    @classmethod
    def build(cls, config_id: str, revision: int, enabled: bool, *,
              strategy: str = "direct",
              fetcher_slot: str = DEFAULT_FETCHER_SLOT,
              holder_max_entries: int = DEFAULT_HOLDER_MAX_ENTRIES) -> "MemoryConfig":
        if strategy not in STRATEGIES:
            raise ValueError(f"unknown memory strategy: {strategy!r} (expected one of {STRATEGIES})")
        if not isinstance(fetcher_slot, str) or not fetcher_slot:
            raise ValueError("fetcher_slot must be a non-empty slot id")
        if not isinstance(holder_max_entries, int) or holder_max_entries < 1:
            raise ValueError("holder_max_entries must be a positive integer")
        payload = {
            "schema_version": CONFIG_SCHEMA_VERSION,
            "config_id": config_id,
            "revision": revision,
            "memory_cooperation_enabled": bool(enabled),
            "strategy": strategy,
            "fetcher_slot": fetcher_slot,
            "holder_max_entries": holder_max_entries,
        }
        return cls(config_id=config_id, revision=revision, enabled=bool(enabled),
                   strategy=strategy, fetcher_slot=fetcher_slot,
                   holder_max_entries=holder_max_entries,
                   digest=_digest(payload))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MemoryConfig":
        if not isinstance(data, dict):
            raise ValueError("memory config must be a dict")
        allowed = {"schema_version", "config_id", "revision",
                   "memory_cooperation_enabled", "strategy", "fetcher_slot",
                   "holder_max_entries", "digest"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError(f"unknown memory config keys: {unknown}")
        if data.get("schema_version") not in (CONFIG_SCHEMA_VERSION, None):
            raise ValueError(f"unsupported memory config schema: {data.get('schema_version')!r}")
        if not isinstance(data.get("memory_cooperation_enabled"), bool):
            raise ValueError("memory_cooperation_enabled must be a boolean")
        expected = cls.build(
            config_id=str(data["config_id"]), revision=int(data["revision"]),
            enabled=bool(data["memory_cooperation_enabled"]),
            strategy=str(data.get("strategy", "direct")),
            fetcher_slot=str(data.get("fetcher_slot", DEFAULT_FETCHER_SLOT)),
            holder_max_entries=int(data.get("holder_max_entries", DEFAULT_HOLDER_MAX_ENTRIES)))
        if expected.digest != data.get("digest"):
            raise ValueError("memory config digest mismatch (content was altered)")
        return expected


BASELINE_MEMORY_CONFIG = MemoryConfig.build(
    "memory-baseline-44.1.0", 1, False, strategy="direct")

EXPERIMENTAL_MEMORY_CONFIGS = {
    strategy: MemoryConfig.build(
        f"memory-experimental-44.1-{strategy}", 1, True, strategy=strategy)
    for strategy in STRATEGIES
}

DEFAULT_MEMORY_CONFIG = BASELINE_MEMORY_CONFIG


def load_memory_config(path: str | Path) -> MemoryConfig:
    """Load and validate a memory configuration from a JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return MemoryConfig.from_dict(data)


def write_memory_config(config: MemoryConfig, path: str | Path) -> None:
    """Write a memory configuration as canonical JSON."""
    Path(path).write_text(json.dumps(config.to_dict(), indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")
