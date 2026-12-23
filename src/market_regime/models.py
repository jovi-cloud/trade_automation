"""Data models and constants for Deterministic Market Regime Intelligence v1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

# Seven primary regime states
REGIME_TRENDING_BULLISH = "TRENDING_BULLISH"
REGIME_TRENDING_BEARISH = "TRENDING_BEARISH"
REGIME_SIDEWAYS_RANGE = "SIDEWAYS_RANGE"
REGIME_VOLATILITY_EXPANSION = "VOLATILITY_EXPANSION"
REGIME_VOLATILITY_CONTRACTION = "VOLATILITY_CONTRACTION"
REGIME_TRANSITIONAL_UNCERTAIN = "TRANSITIONAL_UNCERTAIN"
REGIME_UNKNOWN_STALE_OR_UNAVAILABLE = "UNKNOWN_STALE_OR_UNAVAILABLE"

ALL_PRIMARY_REGIMES = frozenset(
    {
        REGIME_TRENDING_BULLISH,
        REGIME_TRENDING_BEARISH,
        REGIME_SIDEWAYS_RANGE,
        REGIME_VOLATILITY_EXPANSION,
        REGIME_VOLATILITY_CONTRACTION,
        REGIME_TRANSITIONAL_UNCERTAIN,
        REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
    }
)

DIR_BULLISH = "BULLISH"
DIR_BEARISH = "BEARISH"
DIR_SIDEWAYS = "SIDEWAYS"
DIR_UNKNOWN = "UNKNOWN"

AGREEMENT_ALIGNED = "ALIGNED"
AGREEMENT_CONFLICTING = "CONFLICTING"
AGREEMENT_NEUTRAL_ANCHOR = "NEUTRAL_ANCHOR"
AGREEMENT_UNAVAILABLE = "UNAVAILABLE"

VOL_EXPANDING = "EXPANDING"
VOL_CONTRACTING = "CONTRACTING"
VOL_NORMAL = "NORMAL"
VOL_UNKNOWN = "UNKNOWN"

SWING_HH_HL = "HH_HL"
SWING_LH_LL = "LH_LL"
SWING_MIXED = "MIXED"
SWING_INSUFFICIENT = "INSUFFICIENT"


@dataclass(frozen=True)
class RegimeConfig:
    """Versioned, deterministic thresholds for Market Regime Classifier v1."""

    configuration_version: str = "regime_v1.0.0"
    primary_timeframe: str = "5m"
    secondary_timeframe: str = "15m"
    swing_left_bars: int = 2
    swing_right_bars: int = 2
    efficiency_lookback: int = 10
    efficiency_trend_min: Decimal = Decimal("0.35")
    efficiency_sideways_max: Decimal = Decimal("0.25")
    atr_short_period: int = 5
    atr_long_period: int = 14
    atr_expansion_ratio: Decimal = Decimal("1.30")
    atr_contraction_ratio: Decimal = Decimal("0.75")
    min_5m_bars: int = 16
    min_15m_bars: int = 5
    persistence_bars: int = 2
    max_5m_age_seconds: int = 420

    def __post_init__(self) -> None:
        if self.swing_left_bars < 1 or self.swing_right_bars < 1:
            raise ValueError("swing_left_bars and swing_right_bars must be >= 1")
        if self.efficiency_lookback < 2:
            raise ValueError("efficiency_lookback must be >= 2")
        if self.atr_short_period < 1 or self.atr_long_period <= self.atr_short_period:
            raise ValueError("atr_long_period must exceed atr_short_period >= 1")
        if self.min_5m_bars < max(self.atr_long_period, self.efficiency_lookback + 1):
            raise ValueError("min_5m_bars too small for ATR/efficiency warm-up")
        if self.persistence_bars < 1:
            raise ValueError("persistence_bars must be >= 1")


@dataclass(frozen=True)
class SwingEvent:
    """Causally confirmed non-repainting swing high/low pivot."""

    kind: str  # "HIGH" | "LOW"
    label: str  # "HH" | "LH" | "HL" | "LL" | "INITIAL"
    price: Decimal
    pivot_timestamp: datetime
    confirmed_at: datetime


@dataclass(frozen=True)
class RegimeContext:
    """Structured deterministic market regime output (context only, never an order)."""

    regime: str
    regime_timestamp: datetime
    data_as_of: datetime | None
    data_quality_status: str
    primary_timeframe: str
    secondary_timeframe: str
    direction_5m: str
    direction_15m: str
    timeframe_agreement: str
    swing_structure: str
    directional_efficiency: Decimal | None
    true_range: Decimal | None
    atr_5m: Decimal | None
    atr_15m: Decimal | None
    atr_ratio: Decimal | None
    volatility_state: str
    candidate_regime: str
    confirmed_regime: str
    regime_persistence: int
    confidence: Decimal
    historical_bias: str
    explanation: str
    configuration_version: str
    confirmed_swings: tuple[SwingEvent, ...] = ()
