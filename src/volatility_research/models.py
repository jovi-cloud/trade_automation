"""Domain models and constants for QORVEX M2.3 Volatility Research Foundation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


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

# Strict data origin classifications (Section 3)
CLASS_GENUINE_HISTORICAL = "GENUINE_HISTORICAL"
CLASS_GENUINE_LIVE = "GENUINE_LIVE"
CLASS_DERIVED_REALISED_VOLATILITY = "DERIVED_REALISED_VOLATILITY"
CLASS_SYNTHETIC_TEST_FIXTURE = "SYNTHETIC_TEST_FIXTURE"

ALL_DATA_CLASSIFICATIONS = frozenset(
    {
        CLASS_GENUINE_HISTORICAL,
        CLASS_GENUINE_LIVE,
        CLASS_DERIVED_REALISED_VOLATILITY,
        CLASS_SYNTHETIC_TEST_FIXTURE,
    }
)

QUALITY_VALID = "VALID"
QUALITY_STALE = "STALE"
QUALITY_MISSING_DATA = "MISSING_DATA"
QUALITY_UNAUTHORISED = "UNAUTHORISED"

ALL_QUALITY_STATUSES = frozenset(
    {QUALITY_VALID, QUALITY_STALE, QUALITY_MISSING_DATA, QUALITY_UNAUTHORISED}
)

VIX_LOW = "LOW_VOLATILITY"
VIX_NORMAL = "NORMAL_VOLATILITY"
VIX_ELEVATED = "ELEVATED_VOLATILITY"
VIX_SHOCK = "VOLATILITY_SHOCK"
VIX_UNAVAILABLE = "UNAVAILABLE"


class VolatilityResearchError(Exception):
    """Base error for M2.3 volatility research."""


class VolatilityValidationError(VolatilityResearchError):
    """Raised when VIX or OHLC inputs fail validation."""


class VolatilityDataUnavailableError(VolatilityResearchError):
    """Raised when India VIX data is unavailable or blocked by permissions."""


@dataclass(frozen=True)
class VolatilitySourcePermission:
    source_id: str
    source_name: str
    access_method: str
    permission_status: str
    notes: str


@dataclass(frozen=True)
class VixObservation:
    source_id: str
    instrument: str
    observation_timestamp: str
    retrieval_timestamp: str
    timeframe: str
    vix_value: Decimal
    data_classification: str
    quality_status: str
    provenance: str
    revision_id: int = 1
    is_latest_revision: bool = True


@dataclass(frozen=True)
class OhlcBar:
    timestamp: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True)
class VixAnalyticsPoint:
    timestamp: str
    vix_level: float
    abs_change: float | None
    pct_change: float | None
    rolling_change: float | None
    regime: str
    is_shock: bool
    data_classification: str


@dataclass(frozen=True)
class RealisedVolatilityPoint:
    timestamp: str
    close: float
    rolling_realised_vol_pct: float | None
    annualised_realised_vol_pct: float | None
    atr: float | None
    atr_pct: float | None
    intraday_range_pct: float | None
    vol_state: str
    annualisation_assumption: str
    data_classification: str = CLASS_DERIVED_REALISED_VOLATILITY


@dataclass(frozen=True)
class CombinedVolatilityPoint:
    timestamp: str
    vix_level: float | None
    vix_pct_change: float | None
    nifty_return_pct: float | None
    annualised_realised_vol_pct: float | None
    implied_minus_realised_pct: float | None
    vix_regime: str
    realised_vol_state: str


@dataclass(frozen=True)
class ChronologicalValidationReport:
    sample_size: int
    observation_period: str
    methodology: str
    in_sample_results: dict[str, float | int | str | None]
    out_of_sample_results: dict[str, float | int | str | None]
    limitations: list[str]
    disclaimer: str = "RESEARCH_VALIDATION_ONLY_NO_TRADING_AUTHORITY"
