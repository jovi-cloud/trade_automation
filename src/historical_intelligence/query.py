"""Query, resampling and chart-data services for M3.

Resampling never crosses a session boundary. A higher-timeframe candle is marked
incomplete when any constituent 5-minute bar is absent. Volume of resampled bars
is None (zero volume is not aggregated into a misleading figure).
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime, time, timedelta
from typing import Callable, Sequence

from .models import IST, TIMEFRAME_MINUTES, Candle, ChartSeries, HistoricalLabError

MAX_CHART_CANDLES = 6000


def filter_range(candles: Sequence[Candle], start: date | None = None, end: date | None = None) -> list[Candle]:
    return [c for c in candles if (start is None or c.session_date >= start) and (end is None or c.session_date <= end)]


def _regular_close(day: date) -> datetime:
    return datetime.combine(day, time(15, 30), tzinfo=IST)


def resample(candles: Sequence[Candle], timeframe: str,
             session_close: Callable[[date], datetime | None] = _regular_close) -> list[Candle]:
    """`session_close` gives each session's close so the final bucket's expected bar count is correct."""
    if timeframe == "5m":
        return list(candles)
    if timeframe == "1d":
        groups: "OrderedDict[object, list[Candle]]" = OrderedDict()
        for c in candles:
            groups.setdefault(c.session_date, []).append(c)
        return [Candle(g[0].timestamp.replace(hour=0, minute=0), g[0].open, max(x.high for x in g),
                       min(x.low for x in g), g[-1].close, None, True) for g in groups.values()]
    if timeframe not in TIMEFRAME_MINUTES:
        raise HistoricalLabError(f"Unsupported timeframe {timeframe!r}")
    minutes = TIMEFRAME_MINUTES[timeframe]
    groups = OrderedDict()
    for c in candles:
        open_dt = c.timestamp.replace(hour=9, minute=15)
        offset = int((c.timestamp - open_dt).total_seconds() // 60)
        bucket = open_dt + timedelta(minutes=(offset // minutes) * minutes)
        groups.setdefault(bucket, []).append(c)
    out = []
    for bucket, g in groups.items():
        close = session_close(bucket.date()) or _regular_close(bucket.date())
        span = min(timedelta(minutes=minutes), close - bucket)
        expected = max(1, int(span.total_seconds() // 300))
        out.append(Candle(bucket, g[0].open, max(x.high for x in g), min(x.low for x in g), g[-1].close, None,
                          len(g) >= expected))
    return out


def chart_series(candles: Sequence[Candle], *, dataset_id: str, partition: str, label: str, timeframe: str,
                 excluded_record_count: int, step_minutes: int = 5, max_candles: int = MAX_CHART_CANDLES,
                 session_close: Callable[[date], datetime | None] = _regular_close) -> ChartSeries:
    bars = resample(candles, timeframe, session_close)
    truncated = len(bars) > max_candles
    if truncated:
        bars = bars[-max_candles:]
    starts: list[int] = []
    gaps: list[tuple[int, str]] = []
    step = timedelta(minutes=TIMEFRAME_MINUTES.get(timeframe, step_minutes))
    for i, b in enumerate(bars):
        if i == 0 or b.session_date != bars[i - 1].session_date:
            starts.append(i)
        elif timeframe != "1d" and b.timestamp - bars[i - 1].timestamp > step:
            missing = int((b.timestamp - bars[i - 1].timestamp) / step) - 1
            gaps.append((i, f"{missing} missing bar(s) before {b.timestamp.strftime('%Y-%m-%d %H:%M')}"))
        if not b.complete:
            gaps.append((i, f"Incomplete {timeframe} bar at {b.timestamp.strftime('%Y-%m-%d %H:%M')}"))
    return ChartSeries(dataset_id, partition, label, timeframe, tuple(bars), tuple(starts), tuple(gaps),
                       excluded_record_count, truncated)


def candle_to_dict(c: Candle) -> dict[str, object]:
    return {"timestamp": c.timestamp.isoformat(), "open": c.open, "high": c.high, "low": c.low, "close": c.close,
            "volume": c.volume, "complete": c.complete}


def parse_day(value: str | None) -> date | None:
    if not value:
        return None
    return datetime.strptime(value.strip(), "%Y-%m-%d").date()
