"""Causal 5m -> 15m candle aggregation and bar validation for Market Regime v1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence
from zoneinfo import ZoneInfo

from src.market_data.models import VOLUME_AVAILABLE, VOLUME_UNAVAILABLE, MarketBar

IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class TimeframeAggregationResult:
    bars_15m: tuple[MarketBar, ...]
    incomplete_buckets_skipped: int
    invalid_buckets_skipped: int


def validate_completed_5m_bars(bars: Sequence[MarketBar]) -> str | None:
    """Validate strictly chronological, timezone-aware, complete 5m bars."""
    if not bars:
        return "no_5m_bars_supplied"
    last_ts: datetime | None = None
    for b in bars:
        if b.timeframe != "5m":
            return f"unexpected_timeframe:{b.timeframe}"
        if not b.is_complete:
            return "incomplete_forming_5m_bar_supplied"
        if b.timestamp.tzinfo is None or b.timestamp.utcoffset() is None:
            return "naive_timestamp_5m_bar"
        if b.low <= 0 or b.low > b.high or b.high < max(b.open, b.close) or b.low > min(b.open, b.close):
            return f"invalid_ohlc_at:{b.timestamp.isoformat()}"
        if last_ts is not None and b.timestamp <= last_ts:
            return "non_monotonic_or_duplicate_5m_timestamp"
        last_ts = b.timestamp
    return None


def aggregate_5m_to_15m(bars_5m: Sequence[MarketBar]) -> TimeframeAggregationResult:
    """Deterministically aggregate 3 completed 5m bars into each 15m IST bar.

    Never fabricates missing 5m bars, never emits incomplete 15m bars, and never
    aggregates across IST calendar dates.
    """
    err = validate_completed_5m_bars(bars_5m)
    if err is not None:
        raise ValueError(err)

    buckets: dict[datetime, list[MarketBar]] = {}
    for b in bars_5m:
        ts_ist = b.timestamp.astimezone(IST)
        bucket_min = (ts_ist.minute // 15) * 15
        bucket_open = ts_ist.replace(minute=bucket_min, second=0, microsecond=0)
        buckets.setdefault(bucket_open, []).append(b)

    out: list[MarketBar] = []
    incomplete_skipped = 0
    invalid_skipped = 0

    for bucket_open in sorted(buckets.keys()):
        group = buckets[bucket_open]
        if len(group) != 3:
            incomplete_skipped += 1
            continue
        # Must be exact +0m, +5m, +10m offsets on the same IST date
        expected_mins = [bucket_open.minute, bucket_open.minute + 5, bucket_open.minute + 10]
        actual_mins = [g.timestamp.astimezone(IST).minute for g in group]
        same_date = all(g.timestamp.astimezone(IST).date() == bucket_open.date() for g in group)
        if not same_date or actual_mins != expected_mins:
            invalid_skipped += 1
            continue

        vol_avail = all(g.volume_status == VOLUME_AVAILABLE for g in group)
        total_vol = sum(g.volume for g in group) if vol_avail else 0
        out.append(
            MarketBar(
                symbol=group[0].symbol,
                exchange=group[0].exchange,
                timeframe="15m",
                timestamp=bucket_open,
                open=group[0].open,
                high=max(g.high for g in group),
                low=min(g.low for g in group),
                close=group[-1].close,
                volume=total_vol,
                source=group[0].source,
                is_complete=True,
                volume_status=VOLUME_AVAILABLE if vol_avail else VOLUME_UNAVAILABLE,
            )
        )

    return TimeframeAggregationResult(
        bars_15m=tuple(out),
        incomplete_buckets_skipped=incomplete_skipped,
        invalid_buckets_skipped=invalid_skipped,
    )
