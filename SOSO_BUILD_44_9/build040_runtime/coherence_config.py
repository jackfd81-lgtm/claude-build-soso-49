"""Configurable coherence-integration switch (experiment/44.1-coherence-integration).

R1/R2 (Build 44.1.0 experiment branch) add one switch to the investigation
pathway: ``coherence_integration_enabled``. When it is off (the default) the
investigation behaves exactly as the audited 44.1.0 baseline. When it is on,
a specialist review runs through the existing typed L33/U32/L34/U33
handlers and its verdict gates completion.

A configuration is a small versioned, digested record. The digest is the
sha256 of the canonical JSON of the record without the digest field, so a
later change to the configuration is detectable and a case can pin the
configuration it ran under (``case["coherence_config"]``). Loading rejects
unknown keys, a non-boolean switch, and a digest that does not match the
content.

This module is deliberately narrow: it carries only the R1/R2 switch.
Later stages (memory roles, direction recognition, counterarguments) extend
it with their own validated fields rather than rewriting this one.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONFIG_SCHEMA_VERSION = "coherence-config/1.0"


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CoherenceConfig:
    """One validated coherence-integration configuration."""

    config_id: str
    revision: int
    enabled: bool
    digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": CONFIG_SCHEMA_VERSION,
            "config_id": self.config_id,
            "revision": self.revision,
            "coherence_integration_enabled": self.enabled,
            "digest": self.digest,
        }

    @classmethod
    def build(cls, config_id: str, revision: int, enabled: bool) -> "CoherenceConfig":
        payload = {
            "schema_version": CONFIG_SCHEMA_VERSION,
            "config_id": config_id,
            "revision": revision,
            "coherence_integration_enabled": enabled,
        }
        return cls(config_id=config_id, revision=revision, enabled=enabled,
                   digest=_digest(payload))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CoherenceConfig":
        if not isinstance(data, dict):
            raise ValueError("coherence config must be an object")
        allowed = {"schema_version", "config_id", "revision",
                   "coherence_integration_enabled", "digest"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError(f"unknown coherence config keys: {unknown}")
        if data.get("schema_version") != CONFIG_SCHEMA_VERSION:
            raise ValueError(
                f"unsupported coherence config version: {data.get('schema_version')!r}")
        if not isinstance(data.get("config_id"), str) or not data["config_id"]:
            raise ValueError("coherence config needs a non-empty config_id")
        if not isinstance(data.get("revision"), int) or data["revision"] < 0:
            raise ValueError("coherence config revision must be a non-negative integer")
        if not isinstance(data.get("coherence_integration_enabled"), bool):
            raise ValueError("coherence_integration_enabled must be a boolean")
        payload = {k: v for k, v in data.items() if k != "digest"}
        if _digest(payload) != data.get("digest"):
            raise ValueError("coherence config digest does not match its content")
        return cls(config_id=data["config_id"], revision=data["revision"],
                   enabled=data["coherence_integration_enabled"], digest=data["digest"])

    @classmethod
    def from_file(cls, path: str | Path) -> "CoherenceConfig":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# The two configurations shipped with the experiment branch. The baseline
# reproduces audited 44.1.0 behaviour; the experimental one enables R1/R2.
BASELINE_COHERENCE_CONFIG = CoherenceConfig.build(
    "coherence-baseline-44.1.0", 1, False)
EXPERIMENTAL_COHERENCE_CONFIG = CoherenceConfig.build(
    "coherence-experimental-44.1", 1, True)

# Backwards-compatible names for the module default.
DEFAULT_COHERENCE_CONFIG = BASELINE_COHERENCE_CONFIG
