"""Deterministic, causal feature calculations for Market Regime Intelligence v1."""

from __future__ import annotations

from decimal import Decimal
from typing import Sequence

from src.market_data.models import MarketBar
from src.market_regime.models import (
    SWING_HH_HL,
    SWING_INSUFFICIENT,
    SWING_LH_LL,
    SWING_MIXED,
    SwingEvent,
)


def compute_true_ranges(bars: Sequence[MarketBar]) -> list[Decimal]:
    """Compute True Range for each bar; first bar uses High - Low explicitly."""
    if not bars:
        return []
    out: list[Decimal] = [bars[0].high - bars[0].low]
    for i in range(1, len(bars)):
        prev_close = bars[i - 1].close
        b = bars[i]
        tr = max(
            b.high - b.low,
            abs(b.high - prev_close),
            abs(b.low - prev_close),
        )
        out.append(tr)
    return out


def compute_atr_series(bars: Sequence[MarketBar], period: int) -> list[Decimal | None]:
    """Compute causal Wilder ATR series; None during warm-up (< period bars)."""
    if period < 1:
        raise ValueError("ATR period must be >= 1")
    trs = compute_true_ranges(bars)
    if not trs:
        return []
    out: list[Decimal | None] = [None] * len(trs)
    if len(trs) < period:
        return out
    first_atr = sum(trs[:period], Decimal("0")) / Decimal(period)
    out[period - 1] = first_atr.quantize(Decimal("0.0001"))
    prev = first_atr
    p_dec = Decimal(period)
    p_minus_1 = Decimal(period - 1)
    for i in range(period, len(trs)):
        prev = ((prev * p_minus_1) + trs[i]) / p_dec
        out[i] = prev.quantize(Decimal("0.0001"))
    return out


def latest_atr(bars: Sequence[MarketBar], period: int) -> Decimal | None:
    series = compute_atr_series(bars, period)
    return series[-1] if series else None


def compute_efficiency_ratio(bars: Sequence[MarketBar], lookback: int) -> Decimal | None:
    """Kaufman-style directional efficiency ratio in [0, 1] over lookback bars."""
    if lookback < 1 or len(bars) < lookback + 1:
        return None
    window = bars[-(lookback + 1) :]
    net_move = abs(window[-1].close - window[0].close)
    total_path = sum(
        (abs(window[i].close - window[i - 1].close) for i in range(1, len(window))),
        Decimal("0"),
    )
    if total_path <= Decimal("0"):
        return Decimal("0.0000")
    er = net_move / total_path
    if er > Decimal("1"):
        er = Decimal("1")
    if er < Decimal("0"):
        er = Decimal("0")
    return er.quantize(Decimal("0.0001"))


def detect_confirmed_swings(
    bars: Sequence[MarketBar],
    *,
    left_bars: int = 2,
    right_bars: int = 2,
) -> tuple[tuple[SwingEvent, ...], str]:
    """Detect non-repainting swing highs/lows confirmed only after right_bars complete.

    A pivot at index i is confirmed at bars[i + right_bars].timestamp, guaranteeing
    zero look-ahead and zero repainting of previously confirmed pivots.
    """
    n = len(bars)
    if n < left_bars + right_bars + 1:
        return (), SWING_INSUFFICIENT

    events: list[SwingEvent] = []
    last_high: Decimal | None = None
    last_low: Decimal | None = None

    for i in range(left_bars, n - right_bars):
        cand = bars[i]
        conf_ts = bars[i + right_bars].timestamp
        left_slice = bars[i - left_bars : i]
        right_slice = bars[i + 1 : i + right_bars + 1]

        is_high = all(cand.high > b.high for b in left_slice) and all(
            cand.high >= b.high for b in right_slice
        )
        is_low = all(cand.low < b.low for b in left_slice) and all(
            cand.low <= b.low for b in right_slice
        )

        if is_high:
            if last_high is None:
                lbl = "INITIAL"
            elif cand.high > last_high:
                lbl = "HH"
            else:
                lbl = "LH"
            last_high = cand.high
            events.append(
                SwingEvent(
                    kind="HIGH",
                    label=lbl,
                    price=cand.high,
                    pivot_timestamp=cand.timestamp,
                    confirmed_at=conf_ts,
                )
            )

        if is_low:
            if last_low is None:
                lbl = "INITIAL"
            elif cand.low > last_low:
                lbl = "HL"
            else:
                lbl = "LL"
            last_low = cand.low
            events.append(
                SwingEvent(
                    kind="LOW",
                    label=lbl,
                    price=cand.low,
                    pivot_timestamp=cand.timestamp,
                    confirmed_at=conf_ts,
                )
            )

    labelled_highs = [e.label for e in events if e.kind == "HIGH" and e.label != "INITIAL"]
    labelled_lows = [e.label for e in events if e.kind == "LOW" and e.label != "INITIAL"]
    if not labelled_highs and not labelled_lows:
        return tuple(events), SWING_INSUFFICIENT

    recent_h = labelled_highs[-1] if labelled_highs else None
    recent_l = labelled_lows[-1] if labelled_lows else None
    if recent_h == "HH" and recent_l == "HL":
        structure = SWING_HH_HL
    elif recent_h == "LH" and recent_l == "LL":
        structure = SWING_LH_LL
    elif (recent_h == "HH" and recent_l is None) or (recent_l == "HL" and recent_h is None):
        structure = SWING_INSUFFICIENT
    elif (recent_h == "LH" and recent_l is None) or (recent_l == "LL" and recent_h is None):
        structure = SWING_INSUFFICIENT
    else:
        structure = SWING_MIXED

    return tuple(events), structure
