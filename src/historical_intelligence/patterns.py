"""Versioned, reproducible pattern definitions and causal detectors.

Stage 1 of the evidence pipeline (detection -> outcome measurement -> statistics -> validation ->
publication). A detector sees the whole candle list but decides each bar t only from candles[0..t]
and from series values that are themselves causal (see analytics). An event is the bar at which the
condition first becomes true (onset), so a persisting condition is not counted on every bar.

Direction is +1 (LONG) or -1 (SHORT). Detectors make no claim about what follows an event.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Mapping, Sequence

from . import analytics as an
from .definitions import TimeOfDayDefinition, segment_for, underlying_contexts
from .models import TIMEFRAME_MINUTES, Candle

FAMILY_TREND_CONTINUATION = "TREND_CONTINUATION"
FAMILY_TREND_REVERSAL = "TREND_REVERSAL"
FAMILY_BREAKOUT = "BREAKOUT"
FAMILY_BREAKDOWN = "BREAKDOWN"
FAMILY_RANGE_EXPANSION = "RANGE_EXPANSION"
FAMILY_RANGE_CONTRACTION = "RANGE_CONTRACTION"
FAMILY_VOLATILITY = "VOLATILITY"
FAMILY_MOMENTUM = "MOMENTUM"
FAMILY_PULLBACK_RECOVERY = "PULLBACK_RECOVERY"
FAMILY_TIME_OF_DAY = "TIME_OF_DAY"
FAMILY_STRATEGY_SETUP = "STRATEGY_SETUP"
# Regime-dependent evidence is produced by conditioning every family on the shared regime
# definition (evidence cells keyed by regime), not by a separate detector.
FAMILY_REGIME_DEPENDENT = "REGIME_DEPENDENT"

LONG, SHORT = 1, -1
DIRECTION_LABEL = {LONG: "LONG", SHORT: "SHORT"}

# The live strategy's directional setups map onto this pattern (live integration adapter).
ENGINE_SETUP_PATTERN_ID = "nifty_index_decision_v1.momentum_setup"
ENGINE_SETUP_DIRECTIONS = {"BULLISH_MOMENTUM_SETUP": "LONG", "BEARISH_MOMENTUM_SETUP": "SHORT"}


@dataclass(frozen=True)
class SetupEvent:
    pattern_id: str
    pattern_version: str
    index: int
    timestamp: datetime
    direction: int

    @property
    def direction_label(self) -> str:
        return DIRECTION_LABEL[self.direction]


class FeatureCache:
    """Causal series computed once per candle list and shared by detectors."""

    def __init__(self, candles: Sequence[Candle], *, instrument: str, timeframe: str = "5m",
                 tod: TimeOfDayDefinition = TimeOfDayDefinition()) -> None:
        self.candles = candles
        self.instrument = instrument
        self.timeframe = timeframe
        self.tod = tod
        self._cache: dict[str, Any] = {}

    def get(self, name: str, fn: Callable[[], Any]) -> Any:
        if name not in self._cache:
            self._cache[name] = fn()
        return self._cache[name]

    @property
    def structure(self) -> list[str]:
        return self.get("structure", lambda: an.structure_series(self.candles))

    def rolling_return(self, n: int) -> list[float | None]:
        return self.get(f"rr{n}", lambda: an.rolling_return(self.candles, n))

    def acceleration(self, n: int) -> list[float | None]:
        return self.get(f"acc{n}", lambda: an.momentum_acceleration(self.candles, n))

    @property
    def persistence(self) -> list[int]:
        return self.get("persistence", lambda: an.trend_persistence(self.candles))

    @property
    def vol_state(self) -> list[str | None]:
        return self.get("vol_state", lambda: an.vol_state(self.candles))

    @property
    def vol_regime(self) -> list[str | None]:
        return self.get("vol_regime", lambda: an.vol_regime(self.candles))

    @property
    def segments(self) -> list[str]:
        return self.get("segments", lambda: [segment_for(c.timestamp, self.tod) for c in self.candles])

    @property
    def contexts(self):
        return self.get("contexts", lambda: underlying_contexts(self.candles, instrument=self.instrument,
                                                                 timeframe=self.timeframe))


def _onsets(cond: Sequence[int]) -> list[tuple[int, int]]:
    """(index, direction) where the directional condition becomes non-zero or changes sign."""
    out = []
    for t, d in enumerate(cond):
        if d and (t == 0 or cond[t - 1] != d):
            out.append((t, d))
    return out


def _sign(x: float | None) -> int:
    if x is None or x == 0:
        return 0
    return LONG if x > 0 else SHORT


# ---------------------------------------------------------------------- detectors


def _trend_continuation(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
    rr = f.rolling_return(int(p["lookback"]))
    cond = [LONG if s == "UPTREND" and (r or 0) > 0 else SHORT if s == "DOWNTREND" and (r or 0) < 0 else 0
            for s, r in zip(f.structure, rr)]
    return _onsets(cond)


def _trend_reversal(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
    out, last = [], None
    for t, s in enumerate(f.structure):
        if s not in ("UPTREND", "DOWNTREND"):
            continue
        if last is not None and s != last:
            out.append((t, LONG if s == "UPTREND" else SHORT))
        last = s
    return out


def _breakout(direction: str) -> Callable[[FeatureCache, Mapping[str, Any]], list[tuple[int, int]]]:
    def detect(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
        # Only the crossing (index and direction) is used; breakout status needs future bars and is ignored.
        events = f.get("breakouts", lambda: an.breakouts(f.candles, fail_window=1))
        return [(e.index, LONG if direction == "UP" else SHORT) for e in events if e.direction == direction]
    return detect


def _range_state(state: str) -> Callable[[FeatureCache, Mapping[str, Any]], list[tuple[int, int]]]:
    def detect(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
        c = f.candles
        rr = f.rolling_return(int(p["lookback"]))
        out = []
        for t, vs in enumerate(f.vol_state):
            if vs != state or (t > 0 and f.vol_state[t - 1] == state):
                continue
            d = _sign(c[t].close - c[t].open) if state == "EXPANDING" else _sign(rr[t])
            if d:
                out.append((t, d))
        return out
    return detect


def _volatility_shift(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
    rr = f.rolling_return(int(p["lookback"]))
    out = []
    vr = f.vol_regime
    for t in range(1, len(vr)):
        if vr[t] == p["to_regime"] and vr[t - 1] is not None and vr[t - 1] != p["to_regime"]:
            d = _sign(rr[t])
            if d:
                out.append((t, d))
    return out


def _momentum_ignition(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
    n = int(p["lookback"])
    rr, acc = f.rolling_return(n), f.acceleration(n)
    out = []
    for t in range(1, len(rr)):
        if rr[t] is None or rr[t - 1] is None or acc[t] is None:
            continue
        if rr[t - 1] <= 0 < rr[t] and acc[t] > 0:
            out.append((t, LONG))
        elif rr[t - 1] >= 0 > rr[t] and acc[t] < 0:
            out.append((t, SHORT))
    return out


def _pullback_recovery(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
    k = int(p["min_pullback_bars"])
    c, pers, struct = f.candles, f.persistence, f.structure
    out = []
    for t in range(1, len(c)):
        if struct[t] == "UPTREND" and pers[t - 1] <= -k and c[t].close > c[t - 1].close:
            out.append((t, LONG))
        elif struct[t] == "DOWNTREND" and pers[t - 1] >= k and c[t].close < c[t - 1].close:
            out.append((t, SHORT))
    return out


def _segment_continuation(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
    """At the close of the last bar of `segment`, direction = sign(close - session open)."""
    seg = str(p["segment"])
    c, segs = f.candles, f.segments
    bounds = {name: end for name, _, end in f.tod.segments}
    if seg not in bounds:
        return []
    eh, em = (int(x) for x in bounds[seg].split(":"))
    step = timedelta(minutes=TIMEFRAME_MINUTES.get(f.timeframe, 5))
    out = []
    session_open: float | None = None
    for t in range(len(c)):
        if t == 0 or c[t].session_date != c[t - 1].session_date:
            session_open = c[t].open
        # Last bar of the segment by the clock (bar close reaches the segment end); no later bar is read.
        close_at = (c[t].timestamp + step).time()
        last_of_segment = segs[t] == seg and (close_at.hour, close_at.minute) >= (eh, em)
        if last_of_segment and session_open is not None:
            d = _sign(c[t].close - session_open)
            if d:
                out.append((t, d))
    return out


def _engine_setup(f: FeatureCache, p: Mapping[str, Any]) -> list[tuple[int, int]]:
    """Mirror of trade_decision_engine setup classification on the shared underlying assessment:
    BULLISH (BEARISH) bias with trend and momentum both aligned. Onset only."""
    cond = []
    for ctx in f.contexts:
        trend, mom = ctx.factors.get("trend"), ctx.factors.get("momentum")
        if ctx.quality == "OK" and ctx.bias == "BULLISH" and trend == "BULLISH" and mom == "BULLISH":
            cond.append(LONG)
        elif ctx.quality == "OK" and ctx.bias == "BEARISH" and trend == "BEARISH" and mom == "BEARISH":
            cond.append(SHORT)
        else:
            cond.append(0)
    return _onsets(cond)


# ---------------------------------------------------------------------- registry


@dataclass(frozen=True)
class PatternDefinition:
    pattern_id: str
    version: str
    family: str
    description: str
    invalidation: str
    parameters: tuple[tuple[str, Any], ...]
    detector: Callable[[FeatureCache, Mapping[str, Any]], list[tuple[int, int]]] = field(compare=False, repr=False)

    def params(self) -> dict[str, Any]:
        return dict(self.parameters)

    def fingerprint(self) -> str:
        material = {"id": self.pattern_id, "version": self.version, "family": self.family,
                    "parameters": self.params(), "description": self.description}
        return hashlib.sha256(json.dumps(material, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def describe(self) -> dict[str, Any]:
        return {"pattern_id": self.pattern_id, "version": self.version, "family": self.family,
                "description": self.description, "invalidation": self.invalidation, "parameters": self.params(),
                "fingerprint": self.fingerprint()}

    def detect(self, features: FeatureCache) -> list[SetupEvent]:
        c = features.candles
        return [SetupEvent(self.pattern_id, self.version, t, c[t].timestamp, d)
                for t, d in sorted(self.detector(features, self.params()))]


PATTERNS: tuple[PatternDefinition, ...] = (
    PatternDefinition("trend_continuation", "1", FAMILY_TREND_CONTINUATION,
                      "Confirmed swing structure (HH+HL / LH+LL) with the 12-bar rolling return agreeing in sign; onset bar.",
                      "Structure no longer agrees with the direction.", (("lookback", 12),), _trend_continuation),
    PatternDefinition("trend_reversal", "1", FAMILY_TREND_REVERSAL,
                      "Confirmed structure flips between UPTREND and DOWNTREND; direction of the new structure.",
                      "Structure flips back.", (), _trend_reversal),
    PatternDefinition("swing_breakout", "1", FAMILY_BREAKOUT,
                      "Close crosses above the latest confirmed swing high (known at t-1).",
                      "Close returns below the broken level.", (("left", 2), ("right", 2)), _breakout("UP")),
    PatternDefinition("swing_breakdown", "1", FAMILY_BREAKDOWN,
                      "Close crosses below the latest confirmed swing low (known at t-1).",
                      "Close returns above the broken level.", (("left", 2), ("right", 2)), _breakout("DOWN")),
    PatternDefinition("range_expansion", "1", FAMILY_RANGE_EXPANSION,
                      "ATR(5)/ATR(20) state turns EXPANDING; direction of the onset bar's body.",
                      "Volatility state reverts to STABLE/CONTRACTING.", (("lookback", 12),),
                      _range_state("EXPANDING")),
    PatternDefinition("range_contraction", "1", FAMILY_RANGE_CONTRACTION,
                      "ATR(5)/ATR(20) state turns CONTRACTING; direction of the 12-bar rolling return.",
                      "Volatility state turns EXPANDING against the direction.", (("lookback", 12),),
                      _range_state("CONTRACTING")),
    PatternDefinition("volatility_shift_high", "1", FAMILY_VOLATILITY,
                      "Trailing ATR% percentile regime moves into HIGH; direction of the 12-bar rolling return.",
                      "Volatility regime leaves HIGH.", (("lookback", 12), ("to_regime", "HIGH")), _volatility_shift),
    PatternDefinition("momentum_ignition", "1", FAMILY_MOMENTUM,
                      "12-bar rolling return changes sign with acceleration in the same direction.",
                      "Rolling return changes sign again.", (("lookback", 12),), _momentum_ignition),
    PatternDefinition("pullback_recovery", "1", FAMILY_PULLBACK_RECOVERY,
                      "Within a confirmed trend, >= 3 consecutive counter-trend closes followed by a with-trend close.",
                      "Structure breaks.", (("min_pullback_bars", 3),), _pullback_recovery),
    PatternDefinition("opening_segment_continuation", "1", FAMILY_TIME_OF_DAY,
                      "At the close of the last OPENING-segment bar, direction of close versus the session open.",
                      "Price returns through the session open.", (("segment", "OPENING"),), _segment_continuation),
    PatternDefinition(ENGINE_SETUP_PATTERN_ID, "1", FAMILY_STRATEGY_SETUP,
                      "Onset of the NIFTY decision engine's directional momentum setup on the shared underlying "
                      "assessment: bias BULLISH (BEARISH) with trend and momentum both BULLISH (BEARISH).",
                      "Close beyond the engine's support/resistance invalidation, or trend/momentum flips.",
                      (("underlying_config", "UnderlyingConfig()"),), _engine_setup),
)

REGISTRY: dict[str, PatternDefinition] = {p.pattern_id: p for p in PATTERNS}


def get_pattern(pattern_id: str) -> PatternDefinition | None:
    return REGISTRY.get(pattern_id)


__all__ = ["DIRECTION_LABEL", "ENGINE_SETUP_DIRECTIONS", "ENGINE_SETUP_PATTERN_ID", "FAMILY_REGIME_DEPENDENT",
           "FeatureCache", "LONG", "PATTERNS", "PatternDefinition", "REGISTRY", "SHORT", "SetupEvent", "get_pattern"]
