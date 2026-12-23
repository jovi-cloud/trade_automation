"""Domain models and constants for QORVEX M2.2 Sector Intelligence Foundation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


# Permission classifications (aligned with M2.0 Data Source & Licensing Register)
PERM_AVAILABLE_AND_AUTHORISED = "AVAILABLE_AND_AUTHORISED"
PERM_AVAILABLE_PERMISSION_UNCONFIRMED = "AVAILABLE_PERMISSION_UNCONFIRMED"
PERM_PAID_SUBSCRIPTION_REQUIRED = "PAID_SUBSCRIPTION_REQUIRED"
PERM_BROKER_PERMISSION_PENDING = "BROKER_PERMISSION_PENDING"
PERM_UNAVAILABLE = "UNAVAILABLE"
PERM_UNKNOWN = "UNKNOWN"

ALL_PERMISSION_STATUSES = frozenset(
    {
        PERM_AVAILABLE_AND_AUTHORISED,
        PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
        PERM_PAID_SUBSCRIPTION_REQUIRED,
        PERM_BROKER_PERMISSION_PENDING,
        PERM_UNAVAILABLE,
        PERM_UNKNOWN,
    }
)

# Observation separation modes
MODE_HISTORICAL_RESEARCH = "HISTORICAL_RESEARCH"
MODE_GENUINE_LIVE = "GENUINE_LIVE"
MODE_DERIVED_ANALYTICS = "DERIVED_ANALYTICS"

ALL_OBSERVATION_MODES = frozenset(
    {MODE_HISTORICAL_RESEARCH, MODE_GENUINE_LIVE}
)

# Quality & freshness statuses
QUALITY_VALID = "VALID"
QUALITY_STALE = "STALE"
QUALITY_INCOMPLETE_SESSION = "INCOMPLETE_SESSION"
QUALITY_MISSING_DATA = "MISSING_DATA"

ALL_QUALITY_STATUSES = frozenset(
    {QUALITY_VALID, QUALITY_STALE, QUALITY_INCOMPLETE_SESSION, QUALITY_MISSING_DATA}
)

# Trend classifications (descriptive only, never trading recommendations)
TREND_BULLISH = "BULLISH"
TREND_BEARISH = "BEARISH"
TREND_SIDEWAYS = "SIDEWAYS"
TREND_UNAVAILABLE = "UNAVAILABLE"


class SectorIntelligenceError(Exception):
    """Base error for M2.2 sector intelligence."""


class SectorValidationError(SectorIntelligenceError):
    """Raised when sector observation or registry input fails validation."""


class SectorDataUnavailableError(SectorIntelligenceError):
    """Raised when sector data is unavailable or blocked by permissions."""


@dataclass(frozen=True)
class SectorDefinition:
    sector_id: str
    nse_symbol: str
    display_name: str
    sector_group: str
    is_benchmark: bool
    effective_from: str
    effective_to: str | None = None


@dataclass(frozen=True)
class SectorSourcePermission:
    source_id: str
    source_name: str
    access_method: str
    permission_status: str
    historical_coverage: str
    update_frequency: str
    notes: str


@dataclass(frozen=True)
class SectorCandle:
    sector_id: str
    timeframe: str
    timestamp: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None
    source_id: str
    observation_mode: str
    quality_status: str = QUALITY_VALID


@dataclass(frozen=True)
class SectorRelativeStrengthRow:
    sector_id: str
    display_name: str
    timeframe: str
    as_of: str
    latest_timestamp: str | None
    latest_close: Decimal | None
    horizon_returns_pct: dict[int, float | None]
    relative_to_nifty_pct: dict[int, float | None]
    momentum_delta_pct: float | None
    volatility_pct: float | None
    trend: str
    leadership_persistence: float | None
    rank: int | None
    quality_status: str
    is_stale: bool
    observation_mode: str | None
    source_id: str | None
    note: str | None = None


@dataclass(frozen=True)
class SectorBreadthSummary:
    benchmark_id: str
    timeframe: str
    as_of: str
    evaluated_sectors: int
    unavailable_sectors: int
    outperforming_benchmark: int
    underperforming_benchmark: int
    participation_regime: str
    disclaimer: str = "DESCRIPTIVE_RESEARCH_ONLY_NOT_A_TRADING_RECOMMENDATION"
