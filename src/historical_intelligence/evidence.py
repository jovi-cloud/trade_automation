"""Historical evidence record: the unit published by research and consumed by the evidence provider.

An evidence record is immutable. A new research run for the same key appends a new version whose
`lineage_parent` names the previous record. Validation status changes are separate append-only
status events (see evidence_store) governed by ALLOWED_TRANSITIONS.

Status meanings:
  UNVALIDATED  record exists; no validation has been run.
  EXPLORATORY  validation could not reach a verdict (insufficient sample, missing costs, too few
               walk-forward folds, in-sample only). Never used as live evidence.
  VALIDATING   a validation run is in progress.
  VALIDATED    every configured check passed. The only status the provider can return as evidence.
  REJECTED     checks were evaluable and at least one failed.
  STALE        previously validated, now superseded (newer version, changed definition, revoked
               dataset permission or age limit). Must be re-validated.

There is no confidence score. `confidence_classification` only states whether the sample meets the
configured (PROVISIONAL) minimums.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping

from .models import HistoricalLabError

STATUS_UNVALIDATED = "UNVALIDATED"
STATUS_EXPLORATORY = "EXPLORATORY"
STATUS_VALIDATING = "VALIDATING"
STATUS_VALIDATED = "VALIDATED"
STATUS_REJECTED = "REJECTED"
STATUS_STALE = "STALE"
ALL_STATUSES = (STATUS_UNVALIDATED, STATUS_EXPLORATORY, STATUS_VALIDATING, STATUS_VALIDATED, STATUS_REJECTED,
                STATUS_STALE)

ALLOWED_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "": (STATUS_UNVALIDATED,),
    STATUS_UNVALIDATED: (STATUS_VALIDATING, STATUS_EXPLORATORY),
    STATUS_EXPLORATORY: (STATUS_VALIDATING, STATUS_STALE),
    STATUS_VALIDATING: (STATUS_VALIDATED, STATUS_REJECTED, STATUS_EXPLORATORY),
    STATUS_VALIDATED: (STATUS_STALE, STATUS_REJECTED),
    STATUS_REJECTED: (STATUS_STALE,),
    STATUS_STALE: (STATUS_VALIDATING,),
}

CONFIDENCE_NOT_ASSESSED = "NOT_ASSESSED"
CONFIDENCE_BELOW_MINIMUM = "SAMPLE_BELOW_PROVISIONAL_MINIMUM"
CONFIDENCE_MEETS_MINIMUM = "SAMPLE_MEETS_PROVISIONAL_MINIMUM"

EVIDENCE_SCHEMA_VERSION = "evidence.v1"

_REQUIRED_TEXT = ("evidence_id", "pattern_id", "pattern_version", "pattern_fingerprint", "dataset_id",
                  "dataset_partition", "dataset_content_hash", "instrument", "timeframe", "direction", "regime_key",
                  "tod_segment", "regime_definition_version", "regime_definition_fingerprint",
                  "tod_definition_version", "research_run_id", "created_at")


def transition_allowed(current: str | None, new: str) -> bool:
    return new in ALLOWED_TRANSITIONS.get(current or "", ())


@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str
    version: int
    lineage_parent: str | None
    pattern_id: str
    pattern_version: str
    pattern_fingerprint: str
    dataset_id: str
    dataset_partition: str
    dataset_content_hash: str
    quality_report_hash: str
    provenance: Mapping[str, Any]
    instrument: str
    timeframe: str
    direction: str
    regime_key: str
    tod_segment: str
    regime_definition_version: str
    regime_definition_fingerprint: str
    tod_definition_version: str
    horizon_bars: int
    observation_window: str
    forward_window: str
    sample_count: int
    occurrence_first: str | None
    occurrence_last: str | None
    outcome_summary: Mapping[str, Any]
    failure_conditions: tuple[str, ...]
    statistical_summary: Mapping[str, Any]
    validation_status: str
    validation: Mapping[str, Any]
    cost_assumptions: Mapping[str, Any]
    confidence_classification: str
    research_run_id: str
    created_at: str
    engine_version: str
    limitations: tuple[str, ...] = ()
    schema_version: str = EVIDENCE_SCHEMA_VERSION
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def key(self) -> tuple[str, str, str, str, str, str, int]:
        return (self.instrument, self.timeframe, self.pattern_id, self.direction, self.regime_key, self.tod_segment,
                self.horizon_bars)

    def key_hash(self) -> str:
        return hashlib.sha256(json.dumps(list(self.key())).encode("utf-8")).hexdigest()

    @property
    def is_synthetic(self) -> bool:
        return self.dataset_partition != "GENUINE"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["provenance"] = dict(self.provenance)
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, default=str)

    def payload_hash(self) -> str:
        return hashlib.sha256(self.to_json().encode("utf-8")).hexdigest()

    def validate(self) -> None:
        for name in _REQUIRED_TEXT:
            if not str(getattr(self, name) or "").strip():
                raise HistoricalLabError(f"evidence field {name} is required")
        if self.version < 1:
            raise HistoricalLabError("evidence version must be >= 1")
        if self.horizon_bars < 1:
            raise HistoricalLabError("horizon must be >= 1 bar")
        if self.validation_status not in ALL_STATUSES:
            raise HistoricalLabError(f"unknown validation status {self.validation_status!r}")
        if self.direction not in ("LONG", "SHORT"):
            raise HistoricalLabError("direction must be LONG or SHORT")
        if not self.provenance or not self.provenance.get("source_id"):
            raise HistoricalLabError("provenance with a source_id is required")
        if self.sample_count != int(self.outcome_summary.get("sample_count", -1)):
            raise HistoricalLabError("sample_count does not match the outcome summary")
        if self.validation_status == STATUS_VALIDATED and not self.cost_assumptions.get("known"):
            raise HistoricalLabError("VALIDATED evidence requires explicit cost and slippage assumptions")
        if self.version > 1 and not self.lineage_parent:
            raise HistoricalLabError("versions after the first must name their lineage parent")

    @classmethod
    def from_json(cls, text: str) -> "EvidenceRecord":
        d = json.loads(text)
        d["failure_conditions"] = tuple(d.get("failure_conditions") or ())
        d["limitations"] = tuple(d.get("limitations") or ())
        return cls(**d)


__all__ = [
    "ALLOWED_TRANSITIONS", "ALL_STATUSES", "CONFIDENCE_BELOW_MINIMUM", "CONFIDENCE_MEETS_MINIMUM",
    "CONFIDENCE_NOT_ASSESSED", "EVIDENCE_SCHEMA_VERSION", "EvidenceRecord", "STATUS_EXPLORATORY", "STATUS_REJECTED",
    "STATUS_STALE", "STATUS_UNVALIDATED", "STATUS_VALIDATED", "STATUS_VALIDATING", "transition_allowed",
]
