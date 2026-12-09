"""Immutable execution, eligibility, exclusion, and resource-limit models for L7.4."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Mapping
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

EXECUTION_ENGINE_VERSION = "1.0.0"

EXECUTION_STATUS_COMPLETED = "COMPLETED"
EXECUTION_STATUS_FAILED = "FAILED"
EXECUTION_STATUS_BLOCKED = "BLOCKED"
VALID_EXECUTION_STATUSES = frozenset({
    EXECUTION_STATUS_COMPLETED,
    EXECUTION_STATUS_FAILED,
    EXECUTION_STATUS_BLOCKED,
})

EXCLUSION_MISSING_REQUIRED_FIELD = "missing_required_field"
EXCLUSION_INVALID_OBSERVATION = "invalid_observation"
EXCLUSION_INCOMPLETE_SESSION = "incomplete_session"
EXCLUSION_MISSING_MEASUREMENT_WINDOW = "missing_measurement_window"
EXCLUSION_INSUFFICIENT_LOOKAHEAD = "insufficient_lookahead"
EXCLUSION_EVENT_CONDITION_FALSE = "event_condition_false"
EXCLUSION_PROTOCOL_CRITERION = "protocol_exclusion_criterion"


def _now_ist() -> datetime:
    return datetime.now(IST)


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(IST) if value.tzinfo else value.replace(tzinfo=IST)
    parsed = datetime.fromisoformat(str(value))
    return parsed.astimezone(IST) if parsed.tzinfo else parsed.replace(tzinfo=IST)


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


@dataclass(frozen=True)
class ExecutionResourceLimits:
    """Deterministic resource and work-budget safeguards for L7.4 execution."""

    max_dataset_rows: int = 250_000
    max_expression_depth: int = 32
    max_expression_ops: int = 256
    max_intermediate_records: int = 500_000
    max_work_units: int = 5_000_000
    max_exclusion_audit_samples: int = 1_000

    def __post_init__(self) -> None:
        for name in (
            "max_dataset_rows",
            "max_expression_depth",
            "max_expression_ops",
            "max_intermediate_records",
            "max_work_units",
            "max_exclusion_audit_samples",
        ):
            if getattr(self, name) <= 0:
                raise ValueError(f"ExecutionResourceLimits.{name} must be positive.")


@dataclass(frozen=True)
class ExecutionEligibilityReport:
    """Result of pre-execution protocol, dataset, and readiness gate checks."""

    is_eligible: bool
    readiness_status: str | None
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    protocol_id: str
    protocol_version: int | None
    protocol_fingerprint: str | None
    dataset_id: str | None
    dataset_fingerprint: str | None


@dataclass(frozen=True)
class ExclusionAuditRecord:
    """Traceable record for a single excluded observation."""

    bar_timestamp: datetime
    reason: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "bar_timestamp": self.bar_timestamp.isoformat(),
            "reason": self.reason,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ExclusionAuditRecord":
        return cls(
            bar_timestamp=_parse_dt(data["bar_timestamp"]),
            reason=str(data["reason"]),
            detail=str(data.get("detail", "")),
        )


@dataclass(frozen=True)
class ExecutionObservationBundle:
    """Provenance-verified observation series captured during L7.4 execution."""

    protocol_fingerprint: str
    dataset_fingerprint: str
    group_observations: dict[str, tuple[Decimal, ...]]
    ordered_observations: tuple[Decimal, ...]
    session_labels: tuple[str, ...]
    observation_timestamps: tuple[datetime, ...]
    missing_value_treatment: str
    observations_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "protocol_fingerprint": self.protocol_fingerprint,
            "dataset_fingerprint": self.dataset_fingerprint,
            "group_observations": {
                k: list(v) for k, v in sorted(self.group_observations.items())
            },
            "ordered_observations": list(self.ordered_observations),
            "session_labels": list(self.session_labels),
            "observation_timestamps": [ts.isoformat() for ts in self.observation_timestamps],
            "missing_value_treatment": self.missing_value_treatment,
            "observations_fingerprint": self.observations_fingerprint,
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ExecutionObservationBundle":
        return cls(
            protocol_fingerprint=str(data["protocol_fingerprint"]),
            dataset_fingerprint=str(data["dataset_fingerprint"]),
            group_observations={
                str(k): tuple(Decimal(str(x)) for x in v)
                for k, v in dict(data.get("group_observations", {})).items()
            },
            ordered_observations=tuple(
                Decimal(str(x)) for x in data.get("ordered_observations", ())
            ),
            session_labels=tuple(str(x) for x in data.get("session_labels", ())),
            observation_timestamps=tuple(
                _parse_dt(x) for x in data.get("observation_timestamps", ())
            ),
            missing_value_treatment=str(data.get("missing_value_treatment", "")),
            observations_fingerprint=str(data.get("observations_fingerprint", "")),
        )


def compute_observations_fingerprint(
    *,
    protocol_fingerprint: str,
    dataset_fingerprint: str,
    group_observations: Mapping[str, tuple[Decimal, ...]],
    ordered_observations: tuple[Decimal, ...],
    session_labels: tuple[str, ...],
    observation_timestamps: tuple[datetime, ...],
    missing_value_treatment: str,
) -> str:
    """Compute SHA-256 fingerprint for an execution's observation provenance bundle."""
    payload = _json_safe({
        "protocol_fingerprint": protocol_fingerprint,
        "dataset_fingerprint": dataset_fingerprint,
        "group_observations": {k: list(v) for k, v in sorted(group_observations.items())},
        "ordered_observations": list(ordered_observations),
        "session_labels": list(session_labels),
        "observation_timestamps": [ts.isoformat() for ts in observation_timestamps],
        "missing_value_treatment": missing_value_treatment,
    })
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class ExperimentExecutionResult:
    """Deterministic, reproducible output of executing a frozen ExperimentProtocol."""

    execution_id: str
    question_id: str
    protocol_id: str
    protocol_version: int
    protocol_fingerprint: str
    dataset_id: str
    dataset_fingerprint: str
    dataset_timeframe: str
    executed_at: datetime = field(default_factory=_now_ist)
    execution_engine_version: str = EXECUTION_ENGINE_VERSION
    expression_schema_version: int = 1
    readiness_status: str = ""
    input_sample_count: int = 0
    eligible_sample_count: int = 0
    evaluated_sample_count: int = 0
    excluded_sample_count: int = 0
    exclusion_counts: dict[str, int] = field(default_factory=dict)
    exclusion_samples: tuple[ExclusionAuditRecord, ...] = ()
    status: str = EXECUTION_STATUS_COMPLETED
    warnings: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    variable_summaries: dict[str, Any] = field(default_factory=dict)
    metric_results: dict[str, Any] = field(default_factory=dict)
    event_results: dict[str, Any] = field(default_factory=dict)
    outcome_results: dict[str, Any] = field(default_factory=dict)
    comparison_group_results: dict[str, Any] = field(default_factory=dict)
    observation_bundle: ExecutionObservationBundle | None = None
    result_fingerprint: str = ""

    def canonical_result_dict(self) -> dict[str, Any]:
        """Deterministic content dict (excludes execution_id and executed_at)."""
        return _json_safe({
            "question_id": self.question_id,
            "protocol_id": self.protocol_id,
            "protocol_version": self.protocol_version,
            "protocol_fingerprint": self.protocol_fingerprint,
            "dataset_id": self.dataset_id,
            "dataset_fingerprint": self.dataset_fingerprint,
            "dataset_timeframe": self.dataset_timeframe,
            "execution_engine_version": self.execution_engine_version,
            "expression_schema_version": self.expression_schema_version,
            "readiness_status": self.readiness_status,
            "input_sample_count": self.input_sample_count,
            "eligible_sample_count": self.eligible_sample_count,
            "evaluated_sample_count": self.evaluated_sample_count,
            "excluded_sample_count": self.excluded_sample_count,
            "exclusion_counts": dict(sorted(self.exclusion_counts.items())),
            "exclusion_samples": [s.to_dict() for s in self.exclusion_samples],
            "status": self.status,
            "warnings": list(self.warnings),
            "limitations": list(self.limitations),
            "variable_summaries": self.variable_summaries,
            "metric_results": self.metric_results,
            "event_results": self.event_results,
            "outcome_results": self.outcome_results,
            "comparison_group_results": self.comparison_group_results,
            "observations_fingerprint": (
                self.observation_bundle.observations_fingerprint
                if self.observation_bundle is not None
                else None
            ),
        })

    def to_dict(self) -> dict[str, Any]:
        payload = self.canonical_result_dict()
        payload.update({
            "execution_id": self.execution_id,
            "executed_at": self.executed_at.isoformat(),
            "observation_bundle": (
                self.observation_bundle.to_dict()
                if self.observation_bundle is not None
                else None
            ),
            "result_fingerprint": self.result_fingerprint,
        })
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ExperimentExecutionResult":
        return cls(
            execution_id=str(data["execution_id"]),
            question_id=str(data["question_id"]),
            protocol_id=str(data["protocol_id"]),
            protocol_version=int(data["protocol_version"]),
            protocol_fingerprint=str(data["protocol_fingerprint"]),
            dataset_id=str(data["dataset_id"]),
            dataset_fingerprint=str(data["dataset_fingerprint"]),
            dataset_timeframe=str(data["dataset_timeframe"]),
            executed_at=_parse_dt(data["executed_at"]),
            execution_engine_version=str(data["execution_engine_version"]),
            expression_schema_version=int(data["expression_schema_version"]),
            readiness_status=str(data.get("readiness_status", "")),
            input_sample_count=int(data.get("input_sample_count", 0)),
            eligible_sample_count=int(data.get("eligible_sample_count", 0)),
            evaluated_sample_count=int(data.get("evaluated_sample_count", 0)),
            excluded_sample_count=int(data.get("excluded_sample_count", 0)),
            exclusion_counts={
                str(k): int(v) for k, v in dict(data.get("exclusion_counts", {})).items()
            },
            exclusion_samples=tuple(
                ExclusionAuditRecord.from_dict(item)
                for item in data.get("exclusion_samples", ())
            ),
            status=str(data.get("status", EXECUTION_STATUS_COMPLETED)),
            warnings=tuple(str(item) for item in data.get("warnings", ())),
            limitations=tuple(str(item) for item in data.get("limitations", ())),
            variable_summaries=dict(data.get("variable_summaries", {})),
            metric_results=dict(data.get("metric_results", {})),
            event_results=dict(data.get("event_results", {})),
            outcome_results=dict(data.get("outcome_results", {})),
            comparison_group_results=dict(data.get("comparison_group_results", {})),
            observation_bundle=(
                ExecutionObservationBundle.from_dict(data["observation_bundle"])
                if data.get("observation_bundle") is not None
                else None
            ),
            result_fingerprint=str(data.get("result_fingerprint", "")),
        )


def compute_execution_result_fingerprint(result: ExperimentExecutionResult) -> str:
    """Compute a deterministic SHA-256 fingerprint over deterministic execution output."""
    encoded = json.dumps(
        result.canonical_result_dict(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


__all__ = [
    "EXECUTION_ENGINE_VERSION",
    "EXECUTION_STATUS_BLOCKED",
    "EXECUTION_STATUS_COMPLETED",
    "EXECUTION_STATUS_FAILED",
    "EXCLUSION_EVENT_CONDITION_FALSE",
    "EXCLUSION_INCOMPLETE_SESSION",
    "EXCLUSION_INSUFFICIENT_LOOKAHEAD",
    "EXCLUSION_INVALID_OBSERVATION",
    "EXCLUSION_MISSING_MEASUREMENT_WINDOW",
    "EXCLUSION_MISSING_REQUIRED_FIELD",
    "EXCLUSION_PROTOCOL_CRITERION",
    "ExclusionAuditRecord",
    "ExecutionEligibilityReport",
    "ExecutionObservationBundle",
    "ExecutionResourceLimits",
    "ExperimentExecutionResult",
    "VALID_EXECUTION_STATUSES",
    "compute_execution_result_fingerprint",
    "compute_observations_fingerprint",
]
