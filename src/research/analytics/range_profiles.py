"""Descriptive daily high-low range and configurable bucket profiles."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Callable, Iterable

from src.research.analytics._common import (
    build_metadata,
    compute_descriptive_stats,
    group_verified_sessions,
)
from src.research.analytics.models import (
    RangeBucketCount,
    RangeProfilesReport,
    SessionRangeItem,
)
from src.research.exceptions import ResearchError
from src.research.models import ResearchDataset


def _bucketize_ranges(
    pct_values: list[Decimal],
    thresholds: tuple[Decimal, ...],
) -> tuple[RangeBucketCount, ...]:
    if not thresholds:
        return ()
    counts = [0] * (len(thresholds) + 1)
    for val in pct_values:
        placed = False
        for idx, cutoff in enumerate(thresholds):
            if val <= cutoff:
                counts[idx] += 1
                placed = True
                break
        if not placed:
            counts[-1] += 1

    buckets: list[RangeBucketCount] = []
    prev: Decimal | None = None
    for idx, cutoff in enumerate(thresholds):
        label = (
            f"<= {cutoff}"
            if prev is None
            else f"({prev}, {cutoff}]"
        )
        buckets.append(
            RangeBucketCount(
                label=label,
                lower_exclusive=prev,
                upper_inclusive=cutoff,
                count=counts[idx],
            )
        )
        prev = cutoff
    buckets.append(
        RangeBucketCount(
            label=f"> {thresholds[-1]}",
            lower_exclusive=thresholds[-1],
            upper_inclusive=None,
            count=counts[-1],
        )
    )
    return tuple(buckets)


def analyze_range_profiles(
    dataset: ResearchDataset,
    *,
    bucket_thresholds: Iterable[Decimal] = (),
    require_complete_sessions: bool = True,
    clock: Callable[[], datetime] | None = None,
) -> RangeProfilesReport:
    """Calculate descriptive daily high-low ranges and optional bucket counts."""
    parsed_thresholds: list[Decimal] = []
    for raw in bucket_thresholds:
        dec = raw if isinstance(raw, Decimal) else Decimal(str(raw))
        if not dec.is_finite() or dec <= 0:
            raise ResearchError("bucket_thresholds must be positive finite Decimals")
        parsed_thresholds.append(dec)
    ordered_thresholds = tuple(sorted(set(parsed_thresholds)))

    bars_by_date, _reports, excluded_sessions, records_used, records_excluded = (
        group_verified_sessions(
            dataset,
            require_complete_sessions=require_complete_sessions,
        )
    )

    items: list[SessionRangeItem] = []
    daily_ranges: list[Decimal] = []
    range_pcts: list[Decimal] = []

    for trading_date in sorted(bars_by_date.keys()):
        bars = bars_by_date[trading_date]
        s_open = bars[0].open
        s_high = max(b.high for b in bars)
        s_low = min(b.low for b in bars)
        d_range = s_high - s_low
        r_pct = d_range / s_open

        daily_ranges.append(d_range)
        range_pcts.append(r_pct)
        items.append(
            SessionRangeItem(
                trading_date=trading_date,
                session_open=s_open,
                session_high=s_high,
                session_low=s_low,
                daily_range=d_range,
                range_pct_of_open=r_pct,
            )
        )

    metadata = build_metadata(
        dataset,
        calculation_name="range_profiles",
        parameters=(
            ("bucket_thresholds", tuple(str(t) for t in ordered_thresholds)),
            ("require_complete_sessions", bool(require_complete_sessions)),
        ),
        records_used=records_used,
        records_excluded=records_excluded,
        excluded_sessions=excluded_sessions,
        clock=clock,
    )
    return RangeProfilesReport(
        metadata=metadata,
        sessions=tuple(items),
        daily_range_stats=compute_descriptive_stats(daily_ranges),
        range_pct_stats=compute_descriptive_stats(range_pcts),
        buckets=_bucketize_ranges(range_pcts, ordered_thresholds),
    )
