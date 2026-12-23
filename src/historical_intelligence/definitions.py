"""Versioned regime and NSE time-of-day definitions shared by research and live analysis.

Both sides classify from the same inputs: the trend, momentum, bias, strength, volatility,
support and resistance produced by `src.options_engine.underlying.assess_underlying`. Research
computes those inputs on historical candles with the same function the live NIFTY intelligence
uses, so a live regime label and a research regime label mean the same thing.

The definitions describe market state only. They carry no profitability conclusion.

Missing, stale or insufficient data never becomes a regime: the snapshot status is
INSUFFICIENT_DATA / INVALID_DATA / STALE_DATA and the regime key is that status, which never
matches research evidence for a real regime.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any, Sequence

from src.market_data.models import VOLUME_UNAVAILABLE, MarketBar
from src.options_engine.underlying import QUALITY_OK, UnderlyingConfig, UnderlyingContext, assess_underlying

from .models import IST, Candle

REGIME_DEFINITION_VERSION = "regime.v1"
TOD_DEFINITION_VERSION = "tod.nse.v1"

REGIME_OK = "OK"
REGIME_INSUFFICIENT = "INSUFFICIENT_DATA"
REGIME_INVALID = "INVALID_DATA"
REGIME_STALE = "STALE_DATA"

SEGMENT_OUTSIDE = "OUTSIDE_SESSION"
SEGMENT_UNKNOWN = "UNKNOWN_TIME"
ALL = "ALL"

PROVISIONAL = "PROVISIONAL"


def _fingerprint(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class RegimeDefinition:
    """Regime classification rules. Band cut points are PROVISIONAL defaults pending owner review."""

    version: str = REGIME_DEFINITION_VERSION
    # volatility_pct is the population stdev of the last 9 five-minute close-to-close % returns.
    volatility_low_below_pct: float = 0.05
    volatility_high_above_pct: float = 0.15
    # Range width = (resistance - support) / close * 100 over the last 20 bars.
    range_narrow_below_pct: float = 0.30
    range_wide_above_pct: float = 0.80
    # Dimensions that make up the regime key used to match live state to research evidence.
    match_dimensions: tuple[str, ...] = ("trend", "momentum", "volatility")
    provisional_parameters: tuple[str, ...] = ("volatility_low_below_pct", "volatility_high_above_pct",
                                               "range_narrow_below_pct", "range_wide_above_pct")

    def fingerprint(self) -> str:
        return _fingerprint(asdict(self))

    def describe(self) -> dict[str, Any]:
        return {**asdict(self), "fingerprint": self.fingerprint(), "parameter_status": PROVISIONAL}


@dataclass(frozen=True)
class RegimeSnapshot:
    definition_version: str
    definition_fingerprint: str
    status: str
    trend: str = "UNAVAILABLE"
    trend_strength: str = "UNAVAILABLE"
    momentum: str = "UNAVAILABLE"
    volatility: str = "UNAVAILABLE"
    range_width: str = "UNAVAILABLE"
    range_position: str = "UNAVAILABLE"
    structure: str = "UNAVAILABLE"
    match_dimensions: tuple[str, ...] = ("trend", "momentum", "volatility")
    detail: str = ""

    @property
    def usable(self) -> bool:
        return self.status == REGIME_OK

    @property
    def key(self) -> str:
        if not self.usable:
            return self.status
        return "|".join(f"{d}={getattr(self, d)}" for d in self.match_dimensions)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "key": self.key}


def _num(raw: Any) -> Decimal | None:
    if raw is None:
        return None
    try:
        v = Decimal(str(raw).strip().rstrip("%"))
    except (InvalidOperation, ValueError):
        return None
    return v if v.is_finite() else None


def classify_regime(*, quality: str, trend: str, momentum: str, bias: str, strength: Any, volatility_pct: Any,
                    last_close: Any, support: Any, resistance: Any, freshness: str | None = None,
                    definition: RegimeDefinition = RegimeDefinition()) -> RegimeSnapshot:
    """Pure classification shared by research and live. `freshness` is supplied only by live callers."""
    base = {"definition_version": definition.version, "definition_fingerprint": definition.fingerprint(),
            "match_dimensions": definition.match_dimensions}
    if quality == "UNAVAILABLE":
        return RegimeSnapshot(status=REGIME_INSUFFICIENT, detail="underlying analysis unavailable", **base)
    if quality == "INSUFFICIENT":
        return RegimeSnapshot(status=REGIME_INSUFFICIENT, detail="too few bars for the underlying assessment", **base)
    if quality != QUALITY_OK:
        return RegimeSnapshot(status=REGIME_INVALID, detail=f"underlying quality {quality}", **base)
    if freshness is not None and freshness != "FRESH":
        return RegimeSnapshot(status=REGIME_STALE, detail=f"5m data {freshness}", **base)

    vol = _num(volatility_pct)
    if vol is None:
        vol_band = "UNAVAILABLE"
    elif vol < Decimal(str(definition.volatility_low_below_pct)):
        vol_band = "LOW"
    elif vol > Decimal(str(definition.volatility_high_above_pct)):
        vol_band = "HIGH"
    else:
        vol_band = "NORMAL"

    close, sup, res = _num(last_close), _num(support), _num(resistance)
    width = position = "UNAVAILABLE"
    if close is not None and sup is not None and res is not None and close > 0 and res >= sup:
        width_pct = (res - sup) / close * 100
        width = ("NARROW" if width_pct < Decimal(str(definition.range_narrow_below_pct)) else
                 "WIDE" if width_pct > Decimal(str(definition.range_wide_above_pct)) else "NORMAL")
        if res > sup:
            frac = (close - sup) / (res - sup)
            position = "LOWER_THIRD" if frac < Decimal(1) / 3 else ("UPPER_THIRD" if frac > Decimal(2) / 3 else "MIDDLE")
        else:
            position = "MIDDLE"

    s = _num(strength)
    if s is None:
        strength_label = "UNAVAILABLE"
    elif s >= 1:
        strength_label = "ALL_FACTORS_AGREE"
    elif s > 0:
        strength_label = "MAJORITY"
    else:
        strength_label = "NONE"
    snap = RegimeSnapshot(status=REGIME_OK, trend=str(trend or "UNAVAILABLE"), trend_strength=strength_label,
                          momentum=str(momentum or "UNAVAILABLE"), volatility=vol_band, range_width=width,
                          range_position=position, structure=str(bias or "UNAVAILABLE"), **base)
    missing = [d for d in definition.match_dimensions if getattr(snap, d) == "UNAVAILABLE"]
    if missing:
        return RegimeSnapshot(status=REGIME_INSUFFICIENT, detail=f"unavailable dimension(s): {', '.join(missing)}",
                              **base)
    return snap


def regime_from_context(ctx: UnderlyingContext, definition: RegimeDefinition = RegimeDefinition()) -> RegimeSnapshot:
    return classify_regime(quality=ctx.quality, trend=ctx.factors.get("trend", "UNAVAILABLE"),
                           momentum=ctx.factors.get("momentum", "UNAVAILABLE"), bias=ctx.bias, strength=ctx.strength,
                           volatility_pct=ctx.volatility_pct, last_close=ctx.last_close, support=ctx.support,
                           resistance=ctx.resistance, definition=definition)


# assess_underlying reads at most the trailing max(levels_lookback, sma_long, momentum_bars + 1,
# volatility_bars + 1) bars, so a window of that size yields the same context as the live 60-bar read.
def underlying_window(config: UnderlyingConfig = UnderlyingConfig()) -> int:
    return max(config.min_bars, config.levels_lookback, config.sma_long, config.momentum_bars + 1,
               config.volatility_bars + 1)


def _to_market_bars(candles: Sequence[Candle], symbol: str, timeframe: str) -> list[MarketBar]:
    return [MarketBar(symbol=symbol, exchange="RESEARCH", timeframe=timeframe, timestamp=c.timestamp,
                      open=Decimal(str(c.open)), high=Decimal(str(c.high)), low=Decimal(str(c.low)),
                      close=Decimal(str(c.close)), volume=0, source="historical_research", is_complete=True,
                      volume_status=VOLUME_UNAVAILABLE)
            for c in candles]


def regime_series(candles: Sequence[Candle], *, instrument: str, timeframe: str = "5m",
                  definition: RegimeDefinition = RegimeDefinition(),
                  window: int | None = None) -> list[RegimeSnapshot]:
    """Regime at each bar t computed only from candles[t-window+1 .. t] (causal)."""
    config = UnderlyingConfig(symbol=instrument, timeframe=timeframe)
    w = window or underlying_window(config)
    bars = _to_market_bars(candles, instrument, timeframe)
    out = []
    for t in range(len(bars)):
        ctx = assess_underlying(bars[max(0, t - w + 1): t + 1], config)
        out.append(regime_from_context(ctx, definition))
    return out


def underlying_contexts(candles: Sequence[Candle], *, instrument: str, timeframe: str = "5m",
                        window: int | None = None) -> list[UnderlyingContext]:
    config = UnderlyingConfig(symbol=instrument, timeframe=timeframe)
    w = window or underlying_window(config)
    bars = _to_market_bars(candles, instrument, timeframe)
    return [assess_underlying(bars[max(0, t - w + 1): t + 1], config) for t in range(len(bars))]


# ---------------------------------------------------------------------- time of day


@dataclass(frozen=True)
class TimeOfDayDefinition:
    """NSE regular-session segments by bar OPEN time (Asia/Kolkata), [start, end)."""

    version: str = TOD_DEFINITION_VERSION
    segments: tuple[tuple[str, str, str], ...] = (
        ("OPENING", "09:15", "09:45"),
        ("MORNING", "09:45", "11:30"),
        ("MIDDAY", "11:30", "14:30"),
        ("CLOSING", "14:30", "15:30"),
    )

    def fingerprint(self) -> str:
        return _fingerprint(asdict(self))

    def names(self) -> tuple[str, ...]:
        return tuple(s[0] for s in self.segments)

    def describe(self) -> dict[str, Any]:
        return {**asdict(self), "fingerprint": self.fingerprint(),
                "note": "Clock segments; special sessions (e.g. Muhurat) are excluded upstream by the quality checks"}


def _hhmm(text: str) -> time:
    h, m = text.split(":")
    return time(int(h), int(m))


def segment_for(ts: datetime | None, definition: TimeOfDayDefinition = TimeOfDayDefinition()) -> str:
    """Segment for a bar-open timestamp. Naive or missing timestamps are UNKNOWN_TIME, never guessed."""
    if ts is None or ts.tzinfo is None:
        return SEGMENT_UNKNOWN
    local = ts.astimezone(IST).time()
    for name, start, end in definition.segments:
        if _hhmm(start) <= local < _hhmm(end):
            return name
    return SEGMENT_OUTSIDE


__all__ = [
    "ALL", "PROVISIONAL", "REGIME_DEFINITION_VERSION", "REGIME_INSUFFICIENT", "REGIME_INVALID", "REGIME_OK",
    "REGIME_STALE", "RegimeDefinition", "RegimeSnapshot", "SEGMENT_OUTSIDE", "SEGMENT_UNKNOWN",
    "TOD_DEFINITION_VERSION", "TimeOfDayDefinition", "classify_regime", "regime_from_context", "regime_series",
    "segment_for", "underlying_contexts", "underlying_window",
]
