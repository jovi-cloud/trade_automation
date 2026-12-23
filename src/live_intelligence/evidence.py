"""Frozen live evidence pack loader (read-only, hash-verified).

The pack is produced by scripts/run_m3_5_research.py from a completed, published research run. Live
code reads only this file; it never opens research stores. A pack whose content hash does not match
its body, or whose schema / core version differs from this code, is refused (UNAVAILABLE) rather
than used partially.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import core as K

PACK_SCHEMA = "qorvex.live_evidence.v1"
PACK_RELATIVE = Path("data") / "historical_intelligence" / "live_evidence" / "qorvex_live_evidence_v1.json"


class EvidenceUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class EvidencePack:
    data: dict[str, Any]
    path: str

    @property
    def content_hash(self) -> str:
        return self.data["content_hash"]

    @property
    def short_hash(self) -> str:
        return self.content_hash[:12]

    @property
    def run_id(self) -> str:
        return self.data["generated_from"]["m35_run_id"]

    @property
    def volatility(self) -> dict[str, Any]:
        return self.data["volatility"]

    @property
    def breakouts(self) -> dict[str, Any]:
        return self.data["breakouts"]

    @property
    def policy(self) -> K.BreakoutPolicy:
        return K.BreakoutPolicy.from_params(self.data["policy"])

    def provenance(self) -> dict[str, Any]:
        g = self.data["generated_from"]
        return {"pack_hash": self.content_hash, "m35_run_id": g["m35_run_id"], "m35_results_hash": g["m35_results_hash"],
                "m34_run_id": g["m34_run_id"], "dataset_id": g["dataset_id"], "core_version": self.data["core_version"]}


def verify(data: dict[str, Any]) -> list[str]:
    problems = []
    if data.get("schema") != PACK_SCHEMA:
        problems.append(f"schema {data.get('schema')!r} != {PACK_SCHEMA!r}")
    if data.get("core_version") != K.CORE_VERSION:
        problems.append(f"core version {data.get('core_version')!r} != {K.CORE_VERSION!r}")
    body = {k: v for k, v in data.items() if k != "content_hash"}
    if K.canonical_hash(body) != data.get("content_hash"):
        problems.append("content hash mismatch")
    for key in ("volatility", "breakouts", "policy", "generated_from"):
        if key not in data:
            problems.append(f"missing section {key}")
    return problems


def load_pack(path: str | Path) -> EvidencePack:
    p = Path(path)
    if not p.exists():
        raise EvidenceUnavailable(f"evidence pack not found: {p.name}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EvidenceUnavailable(f"evidence pack unreadable: {type(exc).__name__}") from exc
    problems = verify(data)
    if problems:
        raise EvidenceUnavailable("evidence pack rejected: " + "; ".join(problems))
    return EvidencePack(data, str(p))


def default_pack_path(project_root: str | Path) -> Path:
    return Path(project_root) / PACK_RELATIVE


__all__ = ["EvidencePack", "EvidenceUnavailable", "PACK_RELATIVE", "PACK_SCHEMA", "default_pack_path", "load_pack",
           "verify"]
