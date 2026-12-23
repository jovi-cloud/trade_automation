"""Data contracts and constants for QORVEX M3 Historical Intelligence Lab.

Research only. Nothing in this package is a trading signal or an approved strategy,
and nothing here may read or mutate live trading, risk or execution state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from src.research_datasets.models import (
    PERM_AVAILABLE_AND_AUTHORISED,
    USE_HISTORICAL_REPLAY,
    USE_PERMANENT_STORAGE,
    USE_READ,
    USE_RESEARCH,
)


ENGINE_VERSION = "m3.0.0"
IST = ZoneInfo("Asia/Kolkata")

PARTITION_GENUINE = "GENUINE"
PARTITION_SYNTHETIC = "SYNTHETIC_TEST_FIXTURE"

PERM_AUTHORISED = PERM_AVAILABLE_AND_AUTHORISED
PERM_SYNTHETIC = "SYNTHETIC_FIXTURE_ENGINEERING_USE_ONLY"
# Uses a genuine source must grant before the lab will open, store or replay it.
REQUIRED_INGESTION_USES = (USE_READ, USE_PERMANENT_STORAGE, USE_RESEARCH, USE_HISTORICAL_REPLAY)

SYNTHETIC_SOURCE_ID = "QORVEX_M3_SYNTHETIC_FIXTURES"
SYNTHETIC_LABEL = "SYNTHETIC TEST FIXTURE — NOT MARKET DATA"
SYNTHETIC_INSTRUMENT = "SYN-INDEX-FIXTURE"
RESEARCH_DISCLAIMER = "RESEARCH_RESULT_NOT_AN_APPROVED_TRADING_STRATEGY"

# Evidence classes kept distinct in every result.
CLASS_GENUINE_OBSERVATION = "GENUINE_OBSERVATION"
CLASS_DERIVED_MEASUREMENT = "DERIVED_MEASUREMENT"
CLASS_INTERPRETATION = "INTERPRETATION"
CLASS_HYPOTHESIS = "HYPOTHESIS"
CLASS_SYNTHETIC_FIXTURE = "SYNTHETIC_FIXTURE"

# Quality finding severities.
SEV_INFO = "INFO"
SEV_WARN = "WARN"
SEV_EXCLUDE = "EXCLUDE"

TIMEFRAME_MINUTES = {"5m": 5, "15m": 15, "30m": 30, "1h": 60}
SUPPORTED_TIMEFRAMES = ("5m", "15m", "30m", "1h", "1d")

PURPOSE_PRICE_STRUCTURE = "PRICE_STRUCTURE"
PURPOSE_TREND_REGIME = "TREND_AND_REGIME"
PURPOSE_VOLATILITY = "VOLATILITY"
PURPOSE_HYPOTHESIS_TESTING = "HYPOTHESIS_TESTING"
PURPOSE_VOLUME_VWAP = "VOLUME_AND_VWAP"
ALL_PURPOSES = (PURPOSE_PRICE_STRUCTURE, PURPOSE_TREND_REGIME, PURPOSE_VOLATILITY, PURPOSE_HYPOTHESIS_TESTING,
                PURPOSE_VOLUME_VWAP)


class HistoricalLabError(Exception):
    """Base error for M3."""


class PermissionBlockedError(HistoricalLabError):
    """Raised when a source is not authorised for the requested use."""


class LabStorageError(HistoricalLabError):
    """Raised on storage integrity violations."""


@dataclass(frozen=True)
class PermissionRecord:
    source_id: str
    status: str
    granted_uses: tuple[str, ...]
    evidence: str
    recorded_at: str


@dataclass(frozen=True)
class PermissionDecision:
    source_id: str
    allowed: bool
    status: str
    missing_uses: tuple[str, ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class DatasetInfo:
    dataset_id: str
    name: str
    version: int
    source_id: str
    partition: str
    permission_status: str
    permission_snapshot: Mapping[str, Any]
    file_name: str | None
    file_sha256: str | None
    file_size: int | None
    content_hash: str
    ingested_at: str
    timeframe: str
    timezone: str
    row_count: int
    first_timestamp: str | None
    last_timestamp: str | None
    label: str
    generator: Mapping[str, Any] = field(default_factory=dict)

    @property
    def is_synthetic(self) -> bool:
        return self.partition == PARTITION_SYNTHETIC


@dataclass(frozen=True)
class RawRecord:
    """One source row exactly as received (strings preserved)."""

    row_no: int
    raw_timestamp: str
    open_raw: str
    high_raw: str
    low_raw: str
    close_raw: str
    volume_raw: str | None


@dataclass(frozen=True)
class Candle:
    """A validated candle. `timestamp` is the bar OPEN time in Asia/Kolkata."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None
    complete: bool = True

    @property
    def session_date(self):
        return self.timestamp.date()


@dataclass(frozen=True)
class QualityFinding:
    code: str
    severity: str
    scope: str
    detail: str
    session_date: str | None = None
    timestamp: str | None = None
    row_no: int | None = None


@dataclass(frozen=True)
class QualityReport:
    dataset_id: str
    dataset_name: str
    version: int
    source_id: str
    partition: str
    permission_status: str
    content_hash: str
    first_timestamp: str | None
    last_timestamp: str | None
    record_count: int
    valid_record_count: int
    session_count: int
    clean_session_count: int
    finding_counts: Mapping[str, int]
    findings: tuple[QualityFinding, ...]
    excluded_rows: Mapping[int, str]
    excluded_sessions: Mapping[str, str]
    limitations: tuple[str, ...]
    purposes: Mapping[str, str]
    report_hash: str
    engine_version: str = ENGINE_VERSION


@dataclass(frozen=True)
class ChartSeries:
    dataset_id: str
    partition: str
    label: str
    timeframe: str
    candles: tuple[Candle, ...]
    session_start_indices: tuple[int, ...]
    gap_markers: tuple[tuple[int, str], ...]
    excluded_record_count: int
    truncated: bool


@dataclass(frozen=True)
class DatasetStatus:
    """What the operator needs to know about genuine-data availability."""

    genuine_available: bool
    blocker: str | None
    csv_source_id: str
    csv_permission_status: str
    csv_missing_uses: tuple[str, ...]
    datasets: tuple[DatasetInfo, ...]
