"""Domain models and constants for QORVEX M2.5 Reproducible Dataset Builder & Quality Certification."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Mapping


BUILDER_VERSION = "m2.5.0"
HASH_SCHEMA_VERSION = 1

# Source permission states. Only AVAILABLE_AND_AUTHORISED can pass a gate, and only for granted uses.
PERM_AVAILABLE_AND_AUTHORISED = "AVAILABLE_AND_AUTHORISED"
PERM_AVAILABLE_PERMISSION_UNCONFIRMED = "AVAILABLE_PERMISSION_UNCONFIRMED"
PERM_PAID_SUBSCRIPTION_REQUIRED = "PAID_SUBSCRIPTION_REQUIRED"
PERM_BLOCKED = "BLOCKED"
PERM_NOT_AVAILABLE = "NOT_AVAILABLE"
ALL_PERMISSION_STATUSES = frozenset(
    {
        PERM_AVAILABLE_AND_AUTHORISED,
        PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
        PERM_PAID_SUBSCRIPTION_REQUIRED,
        PERM_BLOCKED,
        PERM_NOT_AVAILABLE,
    }
)

# Distinct data uses. A grant for one never implies another.
USE_READ = "READ"
USE_LOCAL_TEMPORARY_PROCESSING = "LOCAL_TEMPORARY_PROCESSING"
USE_PERMANENT_STORAGE = "PERMANENT_STORAGE"
USE_HISTORICAL_REPLAY = "HISTORICAL_REPLAY"
USE_REDISTRIBUTION = "REDISTRIBUTION"
USE_RESEARCH = "RESEARCH_USE"
ALL_USES = (
    USE_READ,
    USE_LOCAL_TEMPORARY_PROCESSING,
    USE_PERMANENT_STORAGE,
    USE_HISTORICAL_REPLAY,
    USE_REDISTRIBUTION,
    USE_RESEARCH,
)

# Provenance.
PROV_GENUINE_HISTORICAL = "GENUINE_HISTORICAL"
PROV_GENUINE_LIVE = "GENUINE_LIVE"
PROV_DERIVED = "DERIVED"
PROV_SYNTHETIC_TEST_FIXTURE = "SYNTHETIC_TEST_FIXTURE"
ALL_PROVENANCES = frozenset({PROV_GENUINE_HISTORICAL, PROV_GENUINE_LIVE, PROV_DERIVED, PROV_SYNTHETIC_TEST_FIXTURE})

PARTITION_GENUINE = "GENUINE"
PARTITION_SYNTHETIC = "SYNTHETIC"

SOURCE_TYPE_LOCAL_FILE = "LOCAL_FILE"
SOURCE_TYPE_RESEARCH_STORE = "QORVEX_RESEARCH_STORE"
SOURCE_TYPE_OPERATIONAL_DATABASE = "OPERATIONAL_DATABASE"
SOURCE_TYPE_REFERENCE = "REFERENCE_DATA"
SOURCE_TYPE_SYNTHETIC = "SYNTHETIC_TEST_FIXTURE"
ALL_SOURCE_TYPES = frozenset(
    {
        SOURCE_TYPE_LOCAL_FILE,
        SOURCE_TYPE_RESEARCH_STORE,
        SOURCE_TYPE_OPERATIONAL_DATABASE,
        SOURCE_TYPE_REFERENCE,
        SOURCE_TYPE_SYNTHETIC,
    }
)

# Dataset families (shape of observations).
FAMILY_OHLC = "OHLC"
FAMILY_SECTOR_OHLC = "SECTOR_OHLC"
FAMILY_BREADTH_PRICES = "BREADTH_PRICES"
FAMILY_MACRO_VALUE = "MACRO_VALUE"
FAMILY_VOLATILITY_VALUE = "VOLATILITY_VALUE"
OHLC_FAMILIES = frozenset({FAMILY_OHLC, FAMILY_SECTOR_OHLC})
REQUIRED_FIELDS: Mapping[str, tuple[str, ...]] = {
    FAMILY_OHLC: ("open", "high", "low", "close"),
    FAMILY_SECTOR_OHLC: ("open", "high", "low", "close"),
    FAMILY_BREADTH_PRICES: ("close",),
    FAMILY_MACRO_VALUE: ("value",),
    FAMILY_VOLATILITY_VALUE: ("value",),
}

# Expected-observation schedules.
CALENDAR_NSE_SESSIONS = "NSE_EQUITY_SESSIONS"
CALENDAR_CONTINUOUS = "CONTINUOUS"
CALENDAR_MONTHLY = "MONTHLY"
CALENDAR_NONE = "NONE"
ALL_CALENDAR_POLICIES = frozenset({CALENDAR_NSE_SESSIONS, CALENDAR_CONTINUOUS, CALENDAR_MONTHLY, CALENDAR_NONE})

# Build outcomes.
BUILD_BUILT = "BUILT"
BUILD_PERMISSION_BLOCKED = "PERMISSION_BLOCKED"
BUILD_SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
BUILD_PROVENANCE_REJECTED = "PROVENANCE_REJECTED"

# Quality check outcomes.
CHECK_PASS = "PASS"
CHECK_WARN = "WARN"
CHECK_FAIL = "FAIL"
CHECK_NOT_APPLICABLE = "NOT_APPLICABLE"
_CHECK_RANK = {CHECK_NOT_APPLICABLE: 0, CHECK_PASS: 1, CHECK_WARN: 2, CHECK_FAIL: 3}

# Certification statuses.
CERT_CERTIFIED = "CERTIFIED"
CERT_CERTIFIED_WITH_LIMITATIONS = "CERTIFIED_WITH_LIMITATIONS"
CERT_REJECTED = "REJECTED"
CERT_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
CERT_PERMISSION_BLOCKED = "PERMISSION_BLOCKED"
CERT_SYNTHETIC_ONLY = "SYNTHETIC_ONLY"
CERT_UNKNOWN = "UNKNOWN"

# Research purposes.
PURPOSE_PRICE_STRUCTURE = "PRICE_STRUCTURE"
PURPOSE_TREND_REGIME = "TREND_AND_REGIME"
PURPOSE_REALISED_VOLATILITY = "REALISED_VOLATILITY"
PURPOSE_VOLUME_VWAP = "VOLUME_AND_VWAP"
PURPOSE_BREADTH = "BREADTH"
PURPOSE_MACRO = "MACRO"
PURPOSE_SECTOR_RELATIVE_STRENGTH = "SECTOR_RELATIVE_STRENGTH"
PURPOSE_HISTORICAL_QUANT = "HISTORICAL_QUANTITATIVE"
ALL_PURPOSES = (
    PURPOSE_PRICE_STRUCTURE,
    PURPOSE_TREND_REGIME,
    PURPOSE_REALISED_VOLATILITY,
    PURPOSE_VOLUME_VWAP,
    PURPOSE_BREADTH,
    PURPOSE_MACRO,
    PURPOSE_SECTOR_RELATIVE_STRENGTH,
    PURPOSE_HISTORICAL_QUANT,
)


class ResearchDatasetError(Exception):
    """Base error for M2.5 research datasets."""


class DatasetValidationError(ResearchDatasetError):
    """Raised when a dataset spec, source record or stored record is invalid."""


class DatasetStorageError(ResearchDatasetError):
    """Raised when the dataset store cannot complete a write (e.g. lock retries exhausted)."""


def parse_utc(ts: datetime | str) -> datetime:
    dt = ts if isinstance(ts, datetime) else datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise DatasetValidationError(f"timestamp has no timezone: {ts!r}")
    return dt.astimezone(timezone.utc)


def to_utc_iso(ts: datetime | str) -> str:
    """Canonical fixed-width UTC ISO-8601 representation."""
    return parse_utc(ts).isoformat(timespec="microseconds")


def worst_check_status(statuses: list[str]) -> str:
    return max(statuses, key=lambda s: _CHECK_RANK[s]) if statuses else CHECK_NOT_APPLICABLE


@dataclass(frozen=True)
class DatasetSource:
    source_id: str
    source_name: str
    source_type: str
    description: str
    known_findings: str = ""


@dataclass(frozen=True)
class SourcePermission:
    """One permission review. `grants` maps each use in ALL_USES to True/False."""

    source_id: str
    permission_status: str
    grants: Mapping[str, bool]
    effective_date: str
    evidence_reference: str
    last_reviewed_at: str

    def granted(self, use: str) -> bool:
        return bool(self.grants.get(use, False))


@dataclass(frozen=True)
class PermissionDecision:
    source_id: str
    uses: tuple[str, ...]
    allowed: bool
    permission_status: str
    denied_uses: tuple[str, ...]
    reason: str
    evidence_reference: str | None = None


@dataclass(frozen=True)
class DatasetObservation:
    """Canonical observation. `values` is sorted (field, Decimal | None); None means unavailable."""

    series_id: str
    observation_timestamp: str
    available_at: str | None
    values: tuple[tuple[str, Decimal | None], ...]
    provenance: str
    source_id: str
    source_revision: str
    source_quality_flag: str

    @property
    def key(self) -> tuple[str, str]:
        return (self.series_id, self.observation_timestamp)

    def get(self, name: str) -> Decimal | None:
        for k, v in self.values:
            if k == name:
                return v
        return None

    def has_field(self, name: str) -> bool:
        return any(k == name for k, _ in self.values)


@dataclass(frozen=True)
class RejectedRecord:
    reference: str
    reason: str


@dataclass(frozen=True)
class SourceExtract:
    source_id: str
    family: str
    available: bool
    observations: tuple[DatasetObservation, ...] = ()
    rejected: tuple[RejectedRecord, ...] = ()
    utc_offsets_seen: tuple[str, ...] = ()
    out_of_order_count: int = 0
    unavailable_reason: str | None = None
    transformations: tuple[str, ...] = ()


@dataclass(frozen=True)
class DatasetSpec:
    """Build configuration. Time range is half-open [start, end)."""

    dataset_name: str
    description: str
    source_id: str
    series_ids: tuple[str, ...]
    timeframe: str
    start: str
    end: str
    as_of: str
    timezone: str
    calendar_policy: str
    stale_after_seconds: float | None = None


@dataclass(frozen=True)
class QualityCheck:
    check_id: str
    category: str
    status: str
    metrics: Mapping[str, Any]
    detail: str


@dataclass(frozen=True)
class QualityReport:
    overall_status: str
    checks: tuple[QualityCheck, ...]

    def check(self, check_id: str) -> QualityCheck | None:
        for c in self.checks:
            if c.check_id == check_id:
                return c
        return None


@dataclass(frozen=True)
class LineageStep:
    step: int
    operation: str
    detail: str
    input_count: int
    output_count: int


@dataclass(frozen=True)
class DatasetManifest:
    dataset_id: str
    dataset_name: str
    description: str
    build_id: str
    build_version: int
    data_partition: str
    family: str
    source_ids: tuple[str, ...]
    series_ids: tuple[str, ...]
    timeframe: str
    start: str
    end: str
    timezone: str
    calendar_policy: str
    provenance_classifications: tuple[str, ...]
    permission_evidence: Mapping[str, Any]
    build_timestamp: str
    as_of: str
    source_revision_ids: Mapping[str, tuple[str, ...]]
    source_revision_fingerprint: str
    row_count: int
    observation_count: int
    expected_observation_count: int | None
    missing_observation_count: int | None
    quality_status: str
    content_hash: str
    builder_version: str
    config_hash: str
    config: Mapping[str, Any]
    transformations: tuple[str, ...]
    previous_build_id: str | None = None
    reproduces_build_id: str | None = None
    source_changed_since_previous: bool | None = None
    first_observation: str | None = None
    last_observation: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "dataset_name": self.dataset_name,
            "description": self.description,
            "build_id": self.build_id,
            "build_version": self.build_version,
            "data_partition": self.data_partition,
            "family": self.family,
            "source_ids": list(self.source_ids),
            "series_ids": list(self.series_ids),
            "timeframe": self.timeframe,
            "start": self.start,
            "end": self.end,
            "timezone": self.timezone,
            "calendar_policy": self.calendar_policy,
            "provenance_classifications": list(self.provenance_classifications),
            "permission_evidence": dict(self.permission_evidence),
            "build_timestamp": self.build_timestamp,
            "as_of": self.as_of,
            "source_revision_ids": {k: list(v) for k, v in self.source_revision_ids.items()},
            "source_revision_fingerprint": self.source_revision_fingerprint,
            "row_count": self.row_count,
            "observation_count": self.observation_count,
            "expected_observation_count": self.expected_observation_count,
            "missing_observation_count": self.missing_observation_count,
            "quality_status": self.quality_status,
            "content_hash": self.content_hash,
            "builder_version": self.builder_version,
            "config_hash": self.config_hash,
            "config": dict(self.config),
            "transformations": list(self.transformations),
            "previous_build_id": self.previous_build_id,
            "reproduces_build_id": self.reproduces_build_id,
            "source_changed_since_previous": self.source_changed_since_previous,
            "first_observation": self.first_observation,
            "last_observation": self.last_observation,
        }

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "DatasetManifest":
        return cls(
            dataset_id=d["dataset_id"],
            dataset_name=d["dataset_name"],
            description=d["description"],
            build_id=d["build_id"],
            build_version=int(d["build_version"]),
            data_partition=d["data_partition"],
            family=d["family"],
            source_ids=tuple(d["source_ids"]),
            series_ids=tuple(d["series_ids"]),
            timeframe=d["timeframe"],
            start=d["start"],
            end=d["end"],
            timezone=d["timezone"],
            calendar_policy=d["calendar_policy"],
            provenance_classifications=tuple(d["provenance_classifications"]),
            permission_evidence=dict(d["permission_evidence"]),
            build_timestamp=d["build_timestamp"],
            as_of=d["as_of"],
            source_revision_ids={k: tuple(v) for k, v in d["source_revision_ids"].items()},
            source_revision_fingerprint=d["source_revision_fingerprint"],
            row_count=int(d["row_count"]),
            observation_count=int(d["observation_count"]),
            expected_observation_count=d["expected_observation_count"],
            missing_observation_count=d["missing_observation_count"],
            quality_status=d["quality_status"],
            content_hash=d["content_hash"],
            builder_version=d["builder_version"],
            config_hash=d["config_hash"],
            config=dict(d["config"]),
            transformations=tuple(d["transformations"]),
            previous_build_id=d.get("previous_build_id"),
            reproduces_build_id=d.get("reproduces_build_id"),
            source_changed_since_previous=d.get("source_changed_since_previous"),
            first_observation=d.get("first_observation"),
            last_observation=d.get("last_observation"),
        )


@dataclass(frozen=True)
class BuildResult:
    status: str
    reason: str | None
    manifest: DatasetManifest | None = None
    quality: QualityReport | None = None
    observations: tuple[DatasetObservation, ...] = ()
    lineage: tuple[LineageStep, ...] = ()
    permission: PermissionDecision | None = None
    persisted: bool = False


@dataclass(frozen=True)
class PurposeRequirements:
    families: frozenset[str]
    min_observations: int
    min_coverage_pct: Decimal
    min_span_days: float
    min_series: int = 1
    requires_volume: bool = False


@dataclass(frozen=True)
class SuitabilityAssessment:
    build_id: str
    purpose: str
    status: str
    technical_status: str
    permission_status: str
    passed_checks: tuple[str, ...]
    failed_checks: tuple[str, ...]
    reasons: tuple[str, ...]
    limitations: tuple[str, ...]
    recommended_exclusions: tuple[str, ...] = field(default_factory=tuple)
    disclaimer: str = "RESEARCH_DATA_CERTIFICATION_ONLY_NO_TRADING_AUTHORITY"


@dataclass(frozen=True)
class RebuildComparison:
    build_id: str
    identical: bool
    stored_content_hash: str
    rebuilt_content_hash: str | None
    stored_source_revision_fingerprint: str
    rebuilt_source_revision_fingerprint: str | None
    added_keys: tuple[tuple[str, str], ...]
    removed_keys: tuple[tuple[str, str], ...]
    changed_keys: tuple[tuple[str, str], ...]
    status: str
    reason: str | None = None
