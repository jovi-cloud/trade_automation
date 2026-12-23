"""Data models and constants for QORVEX M2.1 Official Macroeconomic Data Foundation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

FREQ_DAILY = "DAILY"
FREQ_WEEKLY = "WEEKLY"
FREQ_MONTHLY = "MONTHLY"
FREQ_QUARTERLY = "QUARTERLY"
FREQ_EVENT = "EVENT"
ALL_FREQUENCIES = frozenset({FREQ_DAILY, FREQ_WEEKLY, FREQ_MONTHLY, FREQ_QUARTERLY, FREQ_EVENT})

QUALITY_VALID = "VALID"
QUALITY_PROVISIONAL = "PROVISIONAL"
QUALITY_REVISED = "REVISED"
QUALITY_UNKNOWN_RELEASE = "UNKNOWN_RELEASE"
ALL_MACRO_QUALITIES = frozenset(
    {QUALITY_VALID, QUALITY_PROVISIONAL, QUALITY_REVISED, QUALITY_UNKNOWN_RELEASE}
)

RELEASE_UNKNOWN = "UNKNOWN"


class MacroDataError(RuntimeError):
    """Base error for M2.1 macroeconomic data operations."""


class MacroSourceUnavailableError(MacroDataError):
    """Raised when an official external source is unavailable or requires unconfigured credentials."""


class MacroValidationError(MacroDataError):
    """Raised when macro observation input fails unit, frequency, or schema validation."""


@dataclass(frozen=True)
class MacroSource:
    source_id: str
    organisation: str
    name: str
    access_method: str
    endpoint_url: str
    licensing_status: str
    created_at: str


@dataclass(frozen=True)
class MacroIndicator:
    indicator_id: str
    source_id: str
    name: str
    country: str
    unit: str
    frequency: str
    currency: str | None
    expected_lag_days: int
    created_at: str


@dataclass(frozen=True)
class MacroObservationInput:
    """Validated raw observation produced by an official source adapter."""

    indicator_id: str
    observation_period: str
    publication_timestamp: str  # ISO-8601 or "UNKNOWN" (never inferred from observation_period)
    value: Decimal
    unit: str
    frequency: str
    source_url: str
    currency: str | None = None
    revision_timestamp: str | None = None
    quality_status: str = QUALITY_VALID


@dataclass(frozen=True)
class MacroObservation:
    observation_id: str
    source_id: str
    indicator_id: str
    observation_period: str
    publication_timestamp: str
    retrieval_timestamp: str
    revision_timestamp: str | None
    value: Decimal
    unit: str
    frequency: str
    currency: str | None
    source_url: str
    revision_id: int
    quality_status: str
    batch_id: str
    is_latest_revision: bool


@dataclass(frozen=True)
class MacroIngestionSummary:
    batch_id: str
    source_id: str
    indicator_id: str
    status: str
    inserted_count: int
    duplicate_count: int
    revision_count: int
    error_detail: str | None = None
