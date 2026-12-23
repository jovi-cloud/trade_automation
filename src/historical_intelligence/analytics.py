"""Causal price-structure, momentum, volatility and behaviour analytics for M3.

Every series value at index t uses only candles[0..t]. Swing pivots are reported
only once their right-hand confirmation candles have elapsed (confirmed_index).
All outputs are DERIVED_MEASUREMENTs; none use volume.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from statistics import mean, median
from typing import Sequence

from .models import Candle


@dataclass(frozen=True)
class MetricSpec:
    name: str
    formula: str
    parameters: str
    lookback: str
    requirements: str


METRIC_SPECS: dict[str, MetricSpec] = {s.name: s for s in (
    MetricSpec("true_range", "max(H-L, |H-prevC|, |L-prevC|); first bar H-L", "none", "1 bar",
               "valid OHLC; includes overnight gap at session starts"),
    MetricSpec("atr", "Wilder: ATR_t = ATR_{t-1} + (TR_t - ATR_{t-1})/n, seeded with SMA(TR, n)", "n=14", "n bars",
               "true_range"),
    MetricSpec("atr_pct", "ATR_t / C_t * 100", "n=14", "n bars", "atr"),
    MetricSpec("realised_vol", "stdev(intra-session log returns over window) * sqrt(bars_per_year) * 100",
               "window=20, bars_per_year=75*252", "window+1 bars", "close; overnight returns excluded"),
    MetricSpec("vol_state", "ATR(short)/ATR(long): >1.2 EXPANDING, <0.8 CONTRACTING, else STABLE",
               "short=5, long=20", "long bars", "true_range"),
    MetricSpec("vol_regime", "trailing percentile of ATR% within the previous `lookback` bars: <33 LOW, >67 HIGH",
               "lookback=300, min_history=100", "min_history bars", "atr_pct"),
    MetricSpec("swing_pivots", "high[i] > highs of `left` bars before and `right` bars after (lows mirrored)",
               "left=2, right=2", "left+right+1 bars; confirmed `right` bars later", "high, low"),
    MetricSpec("structure", "last two confirmed highs (HH/LH) and lows (HL/LL): HH+HL UPTREND, LH+LL DOWNTREND, "
               "else RANGE_OR_MIXED", "left=2, right=2", "4 confirmed pivots", "swing_pivots"),
    MetricSpec("support_resistance", "confirmed pivot prices clustered within tolerance; levels with >= min_touches",
               "tolerance_pct=0.15, min_touches=2", "all confirmed pivots up to t", "swing_pivots"),
    MetricSpec("breakouts", "close crosses the latest confirmed swing high (low); FAILED if close returns through the "
               "level within fail_window bars, HELD otherwise, PENDING until the window elapses",
               "fail_window=6", "confirmed pivot", "swing_pivots"),
    MetricSpec("rolling_return", "(C_t / C_{t-n} - 1) * 100", "n=12", "n bars", "close"),
    MetricSpec("momentum_acceleration", "rolling_return_t - rolling_return_{t-n}", "n=12", "2n bars", "rolling_return"),
    MetricSpec("trend_persistence", "signed count of consecutive same-direction close-to-close moves", "none",
               "1 bar", "close"),
    MetricSpec("momentum_exhaustion", "|persistence| >= p_min and acceleration opposite to the move direction",
               "p_min=6, n=12", "2n bars", "trend_persistence, momentum_acceleration"),
    MetricSpec("efficiency_ratio", "|C_t - C_{t-n}| / sum |C_i - C_{i-1}|; < 0.3 range-bound, > 0.6 directional",
               "n=20", "n bars", "close"),
    MetricSpec("time_of_day_profile", "mean close-to-close return and mean (H-L)/C by bar-open time", "none",
               "full sample", "clean sessions"),
)}


# ---------------------------------------------------------------------- volatility


def true_range(c: Sequence[Candle]) -> list[float]:
    out = []
    for i, b in enumerate(c):
        if i == 0:
            out.append(b.high - b.low)
        else:
            pc = c[i - 1].close
            out.append(max(b.high - b.low, abs(b.high - pc), abs(b.low - pc)))
    return out


def atr(c: Sequence[Candle], period: int = 14) -> list[float | None]:
    tr = true_range(c)
    out: list[float | None] = [None] * len(c)
    if len(c) < period:
        return out
    value = sum(tr[:period]) / period
    out[period - 1] = value
    for i in range(period, len(c)):
        value = value + (tr[i] - value) / period
        out[i] = value
    return out


def atr_pct(c: Sequence[Candle], period: int = 14) -> list[float | None]:
    return [None if a is None else a / b.close * 100 for a, b in zip(atr(c, period), c)]


def realised_vol(c: Sequence[Candle], window: int = 20, bars_per_year: int = 75 * 252) -> list[float | None]:
    rets: list[float | None] = [None]
    for i in range(1, len(c)):
        same_session = c[i].session_date == c[i - 1].session_date
        rets.append(math.log(c[i].close / c[i - 1].close) if same_session else None)
    out: list[float | None] = [None] * len(c)
    for i in range(len(c)):
        win = [r for r in rets[max(0, i - window + 1): i + 1] if r is not None]
        if len(win) >= max(2, window // 2) and i >= window:
            m = sum(win) / len(win)
            var = sum((r - m) ** 2 for r in win) / (len(win) - 1)
            out[i] = math.sqrt(var) * math.sqrt(bars_per_year) * 100
    return out


def vol_state(c: Sequence[Candle], short: int = 5, long: int = 20) -> list[str | None]:
    tr = true_range(c)
    out: list[str | None] = [None] * len(c)
    for i in range(long - 1, len(c)):
        s = sum(tr[i - short + 1: i + 1]) / short
        lg = sum(tr[i - long + 1: i + 1]) / long
        ratio = s / lg if lg > 0 else 1.0
        out[i] = "EXPANDING" if ratio > 1.2 else ("CONTRACTING" if ratio < 0.8 else "STABLE")
    return out


def vol_regime(c: Sequence[Candle], lookback: int = 300, min_history: int = 100, period: int = 14) -> list[str | None]:
    ap = atr_pct(c, period)
    out: list[str | None] = [None] * len(c)
    for i, v in enumerate(ap):
        if v is None:
            continue
        hist = [x for x in ap[max(0, i - lookback): i] if x is not None]
        if len(hist) < min_history:
            continue
        rank = sum(1 for x in hist if x < v) / len(hist) * 100
        out[i] = "LOW" if rank < 33 else ("HIGH" if rank > 67 else "NORMAL")
    return out


def regime_transitions(labels: Sequence[str | None]) -> list[tuple[int, str, str]]:
    out = []
    prev = None
    for i, lab in enumerate(labels):
        if lab is None:
            continue
        if prev is not None and lab != prev:
            out.append((i, prev, lab))
        prev = lab
    return out


# ---------------------------------------------------------------------- price structure


@dataclass(frozen=True)
class Swing:
    index: int
    kind: str          # HIGH or LOW
    price: float
    confirmed_index: int
    label: str         # HH/LH/HL/LL or INITIAL


def confirmed_swings(c: Sequence[Candle], left: int = 2, right: int = 2) -> list[Swing]:
    """All pivots, each carrying the index at which it became known (index + right)."""
    raw: list[tuple[int, str, float]] = []
    for i in range(left, len(c) - right):
        hi = c[i].high
        lo = c[i].low
        if all(hi > c[j].high for j in range(i - left, i)) and all(hi > c[j].high for j in range(i + 1, i + right + 1)):
            raw.append((i, "HIGH", hi))
        if all(lo < c[j].low for j in range(i - left, i)) and all(lo < c[j].low for j in range(i + 1, i + right + 1)):
            raw.append((i, "LOW", lo))
    out: list[Swing] = []
    last = {"HIGH": None, "LOW": None}
    for i, kind, price in raw:
        prev = last[kind]
        if prev is None:
            label = "INITIAL"
        elif kind == "HIGH":
            label = "HH" if price > prev else "LH"
        else:
            label = "HL" if price > prev else "LL"
        out.append(Swing(i, kind, price, i + right, label))
        last[kind] = price
    return out


def swings_known_at(swings: Sequence[Swing], t: int) -> list[Swing]:
    return [s for s in swings if s.confirmed_index <= t]


def structure_series(c: Sequence[Candle], left: int = 2, right: int = 2) -> list[str]:
    swings = sorted(confirmed_swings(c, left, right), key=lambda s: s.confirmed_index)
    out = []
    k = 0
    last_high = last_low = None
    for t in range(len(c)):
        while k < len(swings) and swings[k].confirmed_index <= t:
            s = swings[k]
            if s.kind == "HIGH":
                last_high = s.label
            else:
                last_low = s.label
            k += 1
        if last_high == "HH" and last_low == "HL":
            out.append("UPTREND")
        elif last_high == "LH" and last_low == "LL":
            out.append("DOWNTREND")
        elif last_high is None or last_low is None or "INITIAL" in (last_high, last_low):
            out.append("INSUFFICIENT")
        else:
            out.append("RANGE_OR_MIXED")
    return out


@dataclass(frozen=True)
class Level:
    kind: str
    price: float
    touches: int
    last_touch_index: int


def support_resistance(c: Sequence[Candle], t: int, *, tolerance_pct: float = 0.15, min_touches: int = 2,
                       left: int = 2, right: int = 2) -> list[Level]:
    """Levels known at index t (only pivots confirmed by t)."""
    known = swings_known_at(confirmed_swings(c[: t + 1], left, right), t)
    levels: list[Level] = []
    for kind, swing_kind in (("RESISTANCE", "HIGH"), ("SUPPORT", "LOW")):
        clusters: list[list[Swing]] = []
        for s in sorted((s for s in known if s.kind == swing_kind), key=lambda s: s.price):
            if clusters and abs(s.price / mean(x.price for x in clusters[-1]) - 1) * 100 <= tolerance_pct:
                clusters[-1].append(s)
            else:
                clusters.append([s])
        for cl in clusters:
            if len(cl) >= min_touches:
                levels.append(Level(kind, round(mean(x.price for x in cl), 4), len(cl), max(x.index for x in cl)))
    return sorted(levels, key=lambda lv: lv.price)


@dataclass(frozen=True)
class BreakoutEvent:
    index: int
    direction: str
    level: float
    status: str            # HELD / FAILED / PENDING
    resolved_index: int | None


def breakouts(c: Sequence[Candle], *, fail_window: int = 6, left: int = 2, right: int = 2) -> list[BreakoutEvent]:
    swings = sorted(confirmed_swings(c, left, right), key=lambda s: s.confirmed_index)
    conf = [s.confirmed_index for s in swings]
    out = []
    for t in range(1, len(c)):
        known = swings[: bisect_right(conf, t - 1)]
        hi = next((s.price for s in reversed(known) if s.kind == "HIGH"), None)
        lo = next((s.price for s in reversed(known) if s.kind == "LOW"), None)
        for direction, level in (("UP", hi), ("DOWN", lo)):
            if level is None:
                continue
            crossed = (c[t].close > level >= c[t - 1].close) if direction == "UP" else (c[t].close < level <= c[t - 1].close)
            if not crossed:
                continue
            end = t + fail_window
            if end >= len(c):
                out.append(BreakoutEvent(t, direction, level, "PENDING", None))
                continue
            failed_at = next((j for j in range(t + 1, end + 1)
                              if (c[j].close < level if direction == "UP" else c[j].close > level)), None)
            out.append(BreakoutEvent(t, direction, level, "FAILED" if failed_at is not None else "HELD",
                                     failed_at if failed_at is not None else end))
    return out


# ---------------------------------------------------------------------- momentum and behaviour


def rolling_return(c: Sequence[Candle], n: int = 12) -> list[float | None]:
    return [None if i < n else (c[i].close / c[i - n].close - 1) * 100 for i in range(len(c))]


def momentum_acceleration(c: Sequence[Candle], n: int = 12) -> list[float | None]:
    rr = rolling_return(c, n)
    return [None if i < n or rr[i] is None or rr[i - n] is None else rr[i] - rr[i - n] for i in range(len(c))]


def trend_persistence(c: Sequence[Candle]) -> list[int]:
    out = [0]
    for i in range(1, len(c)):
        d = c[i].close - c[i - 1].close
        prev = out[-1]
        if d > 0:
            out.append(prev + 1 if prev > 0 else 1)
        elif d < 0:
            out.append(prev - 1 if prev < 0 else -1)
        else:
            out.append(0)
    return out


def momentum_exhaustion(c: Sequence[Candle], p_min: int = 6, n: int = 12) -> list[bool]:
    pers = trend_persistence(c)
    acc = momentum_acceleration(c, n)
    return [acc[i] is not None and abs(pers[i]) >= p_min and (acc[i] < 0 if pers[i] > 0 else acc[i] > 0)
            for i in range(len(c))]


def efficiency_ratio(c: Sequence[Candle], n: int = 20) -> list[float | None]:
    out: list[float | None] = [None] * len(c)
    for i in range(n, len(c)):
        path = sum(abs(c[j].close - c[j - 1].close) for j in range(i - n + 1, i + 1))
        out[i] = abs(c[i].close - c[i - n].close) / path if path > 0 else 0.0
    return out


def behaviour_label(er: float | None) -> str | None:
    if er is None:
        return None
    return "RANGE_BOUND" if er < 0.3 else ("DIRECTIONAL" if er > 0.6 else "MIXED")


def time_of_day_profile(c: Sequence[Candle]) -> list[dict[str, object]]:
    rets: dict[str, list[float]] = defaultdict(list)
    ranges: dict[str, list[float]] = defaultdict(list)
    for i, b in enumerate(c):
        slot = b.timestamp.strftime("%H:%M")
        ranges[slot].append((b.high - b.low) / b.close * 100)
        if i and c[i - 1].session_date == b.session_date:
            rets[slot].append((b.close / c[i - 1].close - 1) * 100)
    return [{"slot": s, "observations": len(ranges[s]),
             "mean_return_pct": round(mean(rets[s]), 5) if rets[s] else None,
             "mean_range_pct": round(mean(ranges[s]), 5)} for s in sorted(ranges)]


def behaviour_by_regime(c: Sequence[Candle], regimes: Sequence[str | None]) -> dict[str, dict[str, object]]:
    groups: dict[str, list[float]] = defaultdict(list)
    for i in range(1, len(c)):
        if regimes[i] is not None and c[i].session_date == c[i - 1].session_date:
            groups[regimes[i]].append(abs(c[i].close / c[i - 1].close - 1) * 100)
    return {k: {"bars": len(v), "mean_abs_return_pct": round(mean(v), 5), "median_abs_return_pct": round(median(v), 5)}
            for k, v in sorted(groups.items())}


def analysis_summary(c: Sequence[Candle]) -> dict[str, object]:
    """Latest-bar snapshot plus sample-wide descriptive statistics (all causal per bar)."""
    if not c:
        return {"available": False}
    t = len(c) - 1
    struct = structure_series(c)
    vs = vol_state(c)
    vr = vol_regime(c)
    ap = atr_pct(c)
    rv = realised_vol(c)
    er = efficiency_ratio(c)
    swings = swings_known_at(confirmed_swings(c), t)
    br = breakouts(c)
    resolved = [b for b in br if b.status != "PENDING"]
    return {
        "available": True,
        "bars": len(c),
        "as_of_bar": c[t].timestamp.isoformat(),
        "structure": struct[t],
        "recent_swings": [(s.kind, s.label, round(s.price, 2), c[s.index].timestamp.isoformat()) for s in swings[-6:]],
        "atr_pct": None if ap[t] is None else round(ap[t], 4),
        "realised_vol_pct": None if rv[t] is None else round(rv[t], 2),
        "vol_state": vs[t],
        "vol_regime": vr[t],
        "vol_regime_transitions": len(regime_transitions(vr)),
        "behaviour": behaviour_label(er[t]),
        "levels": [(lv.kind, lv.price, lv.touches) for lv in support_resistance(c, t)][-6:],
        "breakouts_resolved": len(resolved),
        "breakouts_failed": sum(1 for b in resolved if b.status == "FAILED"),
        "breakouts_pending": len(br) - len(resolved),
        "structure_share": {k: round(struct.count(k) / len(struct), 4) for k in sorted(set(struct))},
        "by_vol_regime": behaviour_by_regime(c, vr),
    }
