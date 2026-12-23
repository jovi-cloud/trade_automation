"""NIFTY underlying market context for the options engine.

Consumes confirmed MarketBar candles (existing market_data model) and, optionally,
the regime label from the existing market sentiment module. It does not rebuild
breadth or benchmark intelligence.

Signal parameters below are engine settings for review, not risk limits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Sequence

from src.market_data.models import VOLUME_AVAILABLE

BIAS_BULLISH = "BULLISH"
BIAS_BEARISH = "BEARISH"
BIAS_NEUTRAL = "NEUTRAL"
BIAS_CONFLICTING = "CONFLICTING"
BIAS_NONE = "NONE"  # insufficient or invalid evidence

QUALITY_OK = "OK"
QUALITY_INSUFFICIENT = "INSUFFICIENT"
QUALITY_INVALID = "INVALID"

SIG_BULLISH = "BULLISH"
SIG_BEARISH = "BEARISH"
SIG_NEUTRAL = "NEUTRAL"
SIG_UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class UnderlyingConfig:
    """Signal parameters. Defaults are engine settings for owner review."""

    symbol: str = "NIFTY 50"
    timeframe: str = "5m"
    min_bars: int = 10
    sma_short: int = 3
    sma_long: int = 8
    momentum_bars: int = 5
    momentum_threshold_pct: Decimal = Decimal("0.05")
    neutral_band_pct: Decimal = Decimal("0.02")
    volatility_bars: int = 9
    levels_lookback: int = 20

    def __post_init__(self) -> None:
        for name in ("min_bars", "sma_short", "sma_long", "momentum_bars", "volatility_bars", "levels_lookback"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive int")
        if self.sma_short >= self.sma_long:
            raise ValueError("sma_short must be less than sma_long")
        if self.min_bars < max(self.sma_long, self.momentum_bars + 1, self.volatility_bars + 1):
            raise ValueError("min_bars too small for configured windows")


@dataclass(frozen=True)
class UnderlyingContext:
    """Explainable underlying state. None means unavailable, never zero."""

    as_of: datetime | None
    quality: str
    bias: str
    strength: Decimal | None
    factors: dict[str, str]
    last_close: Decimal | None
    vwap: Decimal | None
    momentum_pct: Decimal | None
    volatility_pct: Decimal | None
    support: Decimal | None
    resistance: Decimal | None
    sentiment_regime: str | None
    warnings: tuple[str, ...] = ()
    reasons: tuple[str, ...] = field(default_factory=tuple)


def _invalid(reason: str, sentiment_regime: str | None) -> UnderlyingContext:
    return UnderlyingContext(
        as_of=None,
        quality=QUALITY_INVALID,
        bias=BIAS_NONE,
        strength=None,
        factors={},
        last_close=None,
        vwap=None,
        momentum_pct=None,
        volatility_pct=None,
        support=None,
        resistance=None,
        sentiment_regime=sentiment_regime,
        reasons=(reason,),
    )


def _validate_bars(bars: Sequence[Any], config: UnderlyingConfig) -> str | None:
    last_ts = None
    for bar in bars:
        if bar.symbol.upper() != config.symbol.upper() or bar.timeframe != config.timeframe:
            return f"bar {bar.symbol}/{bar.timeframe} does not match {config.symbol}/{config.timeframe}"
        if not bar.is_complete:
            return "forming candle supplied as confirmed input"
        if bar.low <= 0 or bar.low > bar.high:
            return f"invalid OHLC at {bar.timestamp.isoformat()}"
        if bar.high < max(bar.open, bar.close) or bar.low > min(bar.open, bar.close):
            return f"contradictory OHLC at {bar.timestamp.isoformat()}"
        if bar.timestamp.tzinfo is None:
            return "bar timestamp must be timezone-aware"
        if last_ts is not None and bar.timestamp <= last_ts:
            return "bars must be strictly increasing with unique timestamps"
        last_ts = bar.timestamp
    return None


def _sma(values: Sequence[Decimal]) -> Decimal:
    return sum(values, Decimal("0")) / Decimal(len(values))


def assess_underlying(
    bars: Sequence[Any],
    config: UnderlyingConfig = UnderlyingConfig(),
    *,
    sentiment_regime: str | None = None,
) -> UnderlyingContext:
    """Return the underlying context. Insufficient or invalid data yields bias NONE."""
    if sentiment_regime is None:
        sentiment_note = "sentiment_unavailable"
    else:
        sentiment_note = None

    problem = _validate_bars(bars, config)
    if problem is not None:
        return _invalid(problem, sentiment_regime)
    if len(bars) < config.min_bars:
        return UnderlyingContext(
            as_of=bars[-1].timestamp if bars else None,
            quality=QUALITY_INSUFFICIENT,
            bias=BIAS_NONE,
            strength=None,
            factors={},
            last_close=bars[-1].close if bars else None,
            vwap=None,
            momentum_pct=None,
            volatility_pct=None,
            support=None,
            resistance=None,
            sentiment_regime=sentiment_regime,
            warnings=(sentiment_note,) if sentiment_note else (),
            reasons=(f"{len(bars)} bars supplied; {config.min_bars} required",),
        )

    closes = [b.close for b in bars]
    last = bars[-1]
    warnings: list[str] = []
    if sentiment_note:
        warnings.append(sentiment_note)

    # VWAP only if every bar in the session window has available volume.
    window = bars[-config.levels_lookback:]
    if all(b.volume_status == VOLUME_AVAILABLE for b in window) and sum(b.volume for b in window) > 0:
        total_vol = sum(b.volume for b in window)
        vwap: Decimal | None = sum(
            ((b.high + b.low + b.close) / Decimal(3)) * Decimal(b.volume) for b in window
        ) / Decimal(total_vol)
        vwap = vwap.quantize(Decimal("0.01"))
    else:
        vwap = None
        warnings.append("vwap_unavailable_volume")

    factors: dict[str, str] = {}
    band = config.neutral_band_pct
    if vwap is None:
        factors["price_vs_vwap"] = SIG_UNAVAILABLE
    else:
        dev_pct = (last.close - vwap) / vwap * Decimal(100)
        if dev_pct > band:
            factors["price_vs_vwap"] = SIG_BULLISH
        elif dev_pct < -band:
            factors["price_vs_vwap"] = SIG_BEARISH
        else:
            factors["price_vs_vwap"] = SIG_NEUTRAL

    short = _sma(closes[-config.sma_short:])
    long_ = _sma(closes[-config.sma_long:])
    trend_dev = (short - long_) / long_ * Decimal(100)
    if trend_dev > band:
        factors["trend"] = SIG_BULLISH
    elif trend_dev < -band:
        factors["trend"] = SIG_BEARISH
    else:
        factors["trend"] = SIG_NEUTRAL

    base = closes[-(config.momentum_bars + 1)]
    momentum = ((last.close - base) / base * Decimal(100)).quantize(Decimal("0.0001"))
    if momentum > config.momentum_threshold_pct:
        factors["momentum"] = SIG_BULLISH
    elif momentum < -config.momentum_threshold_pct:
        factors["momentum"] = SIG_BEARISH
    else:
        factors["momentum"] = SIG_NEUTRAL

    returns = [
        (closes[i] - closes[i - 1]) / closes[i - 1] * Decimal(100)
        for i in range(len(closes) - config.volatility_bars, len(closes))
    ]
    mean_r = _sma(returns)
    variance = sum(((r - mean_r) ** 2 for r in returns), Decimal("0")) / Decimal(len(returns))
    volatility = variance.sqrt().quantize(Decimal("0.0001"))

    levels = bars[-config.levels_lookback:]
    support = min(b.low for b in levels)
    resistance = max(b.high for b in levels)

    available = [v for v in factors.values() if v != SIG_UNAVAILABLE]
    bull = sum(1 for v in available if v == SIG_BULLISH)
    bear = sum(1 for v in available if v == SIG_BEARISH)
    if len(available) < 2:
        bias = BIAS_NONE
        strength = None
        reason = "fewer than two underlying factors available"
    elif bull and bear:
        bias = BIAS_CONFLICTING
        strength = (Decimal(max(bull, bear)) / Decimal(len(available))).quantize(Decimal("0.01"))
        reason = "underlying factors disagree"
    elif bull >= 2:
        bias = BIAS_BULLISH
        strength = (Decimal(bull) / Decimal(len(available))).quantize(Decimal("0.01"))
        reason = "majority of underlying factors bullish"
    elif bear >= 2:
        bias = BIAS_BEARISH
        strength = (Decimal(bear) / Decimal(len(available))).quantize(Decimal("0.01"))
        reason = "majority of underlying factors bearish"
    else:
        bias = BIAS_NEUTRAL
        strength = Decimal("0.00")
        reason = "no directional factor majority"

    if bias in (BIAS_BULLISH, BIAS_BEARISH) and sentiment_regime in ("BULLISH", "BEARISH"):
        expected = "BULLISH" if bias == BIAS_BULLISH else "BEARISH"
        if sentiment_regime != expected:
            bias = BIAS_CONFLICTING
            reason = "underlying factors disagree with sentiment regime"

    return UnderlyingContext(
        as_of=last.timestamp,
        quality=QUALITY_OK,
        bias=bias,
        strength=strength,
        factors=factors,
        last_close=last.close,
        vwap=vwap,
        momentum_pct=momentum,
        volatility_pct=volatility,
        support=support,
        resistance=resistance,
        sentiment_regime=sentiment_regime,
        warnings=tuple(warnings),
        reasons=(reason,),
    )
