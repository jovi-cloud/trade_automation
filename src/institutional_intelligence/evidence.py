"""Unified evidence construction, validation and traceability for QORVEX M2.6."""

from __future__ import annotations

import hashlib
import json
from typing import Iterable, Sequence

from .models import (
    ALL_DEPARTMENTS,
    ALL_LAYERS,
    ALL_PROVENANCES,
    LAYER_DERIVED,
    LAYER_HYPOTHESIS,
    LAYER_INTERPRETATION,
    LAYER_OBSERVATION,
    PROV_DERIVED,
    PROV_SYNTHETIC,
    EvidenceItem,
    EvidenceValidationError,
    to_utc_iso,
)


UPSTREAM_METHOD_PREFIX = "UPSTREAM:"

_DEPT_CODES = {
    "PRICE_STRUCTURE_AND_REGIME": "PRC",
    "MACROECONOMIC": "MAC",
    "SECTOR": "SEC",
    "VOLATILITY": "VOL",
    "BREADTH": "BRD",
    "DATASET_QUALITY": "DSQ",
}


def _evidence_id(department: str, metric: str, payload: dict) -> str:
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]
    return f"{_DEPT_CODES[department]}:{metric}:{digest}"


def validate_evidence(item: EvidenceItem) -> None:
    if item.department not in ALL_DEPARTMENTS:
        raise EvidenceValidationError(f"{item.evidence_id}: unknown department {item.department!r}")
    if item.layer not in ALL_LAYERS:
        raise EvidenceValidationError(f"{item.evidence_id}: unknown layer {item.layer!r}")
    if item.provenance not in ALL_PROVENANCES:
        raise EvidenceValidationError(f"{item.evidence_id}: unknown provenance {item.provenance!r}")
    for label, ts in (("observation_timestamp", item.observation_timestamp), ("available_at", item.available_at)):
        if ts is not None and ts > item.as_of:
            raise EvidenceValidationError(f"{item.evidence_id}: LOOK_AHEAD {label} {ts} > as_of {item.as_of}")
    if item.layer == LAYER_OBSERVATION:
        if item.provenance == PROV_DERIVED:
            raise EvidenceValidationError(f"{item.evidence_id}: a derived value cannot be an observation")
        if item.observation_timestamp is None or not item.source_id:
            raise EvidenceValidationError(f"{item.evidence_id}: observations need a timestamp and source")
    if item.layer in (LAYER_INTERPRETATION, LAYER_HYPOTHESIS) and not item.supports:
        raise EvidenceValidationError(f"{item.evidence_id}: {item.layer} must cite supporting evidence")
    if item.layer == LAYER_DERIVED and not item.supports and not item.methodology.startswith(UPSTREAM_METHOD_PREFIX):
        raise EvidenceValidationError(f"{item.evidence_id}: derived measurement needs supports or an upstream method")


class EvidenceBuilder:
    """Collects evidence for one department at one as-of instant."""

    def __init__(self, department: str, *, as_of: str, retrieved_at: str, permission_status: str) -> None:
        self.department = department
        self.as_of = to_utc_iso(as_of)
        self.retrieved_at = to_utc_iso(retrieved_at)
        self.permission_status = permission_status
        self._items: list[EvidenceItem] = []

    def add(
        self,
        *,
        layer: str,
        metric: str,
        observation: str,
        source_id: str,
        provenance: str,
        methodology: str,
        value: object = None,
        interpretation: str | None = None,
        observation_timestamp: str | None = None,
        available_at: str | None = None,
        quality_status: str = "VALID",
        freshness: str = "UNKNOWN",
        source_revision: str | None = None,
        limitations: Sequence[str] = (),
        supports: Sequence[str] = (),
        stance: str | None = None,
    ) -> str:
        obs_ts = None if observation_timestamp is None else to_utc_iso(observation_timestamp)
        avail = None if available_at is None else to_utc_iso(available_at)
        value_str = None if value is None else str(value)
        payload = {
            "as_of": self.as_of, "layer": layer, "metric": metric, "value": value_str, "observation": observation,
            "source": source_id, "provenance": provenance, "ts": obs_ts, "revision": source_revision,
            "supports": sorted(supports),
        }
        item = EvidenceItem(
            evidence_id=_evidence_id(self.department, metric, payload),
            department=self.department,
            layer=layer,
            metric=metric,
            observation=observation,
            interpretation=interpretation,
            value=value_str,
            source_id=source_id,
            provenance=provenance,
            observation_timestamp=obs_ts,
            available_at=avail,
            retrieval_timestamp=self.retrieved_at,
            as_of=self.as_of,
            quality_status=quality_status,
            permission_status=self.permission_status,
            freshness=freshness,
            methodology=methodology,
            source_revision=source_revision,
            limitations=tuple(limitations),
            supports=tuple(sorted(supports)),
            stance=stance,
        )
        validate_evidence(item)
        self._items.append(item)
        return item.evidence_id

    @property
    def items(self) -> tuple[EvidenceItem, ...]:
        return tuple(self._items)


class EvidenceCatalogue:
    """Validated, referentially complete set of evidence with lineage tracing."""

    def __init__(self, items: Iterable[EvidenceItem]) -> None:
        self._items: dict[str, EvidenceItem] = {}
        for item in items:
            validate_evidence(item)
            existing = self._items.get(item.evidence_id)
            if existing is not None and existing != item:
                raise EvidenceValidationError(f"conflicting evidence for id {item.evidence_id}")
            self._items[item.evidence_id] = item
        for item in self._items.values():
            for ref in item.supports:
                parent = self._items.get(ref)
                if parent is None:
                    raise EvidenceValidationError(f"{item.evidence_id}: cites missing evidence {ref}")
                if parent.provenance == PROV_SYNTHETIC and item.provenance != PROV_SYNTHETIC:
                    raise EvidenceValidationError(
                        f"{item.evidence_id}: genuine-labelled evidence cannot rest on synthetic evidence {ref}"
                    )

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, evidence_id: object) -> bool:
        return evidence_id in self._items

    def get(self, evidence_id: str) -> EvidenceItem | None:
        return self._items.get(evidence_id)

    def items(self) -> tuple[EvidenceItem, ...]:
        return tuple(sorted(self._items.values(), key=lambda e: (e.department, e.layer, e.evidence_id)))

    def by_department(self, department: str) -> tuple[EvidenceItem, ...]:
        return tuple(e for e in self.items() if e.department == department)

    def trace(self, evidence_id: str) -> tuple[EvidenceItem, ...]:
        """The item followed by every item it rests on, depth-first, without repeats."""
        if evidence_id not in self._items:
            raise EvidenceValidationError(f"unknown evidence {evidence_id}")
        seen: list[str] = []

        def visit(eid: str) -> None:
            if eid in seen:
                return
            seen.append(eid)
            for ref in self._items[eid].supports:
                visit(ref)

        visit(evidence_id)
        return tuple(self._items[e] for e in seen)
