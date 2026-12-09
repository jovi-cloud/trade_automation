"""Descriptive time-of-day intraday movement distribution."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Callable

from src.market_data.session import IST
from src.research.analytics._common import (
    build_metadata,
    compute_descriptive_stats,
    group_verified_sessions,
)
from src.research.analytics.models import TimeOfDayBucket, TimeOfDayReport
from src.research.exceptions import ResearchError
from src.research.models import ResearchDataset


def analyze_time_of_day(
    dataset: ResearchDataset,
    *,
    interval_minutes: int = 15,
    require_complete_sessions: bool = False,
    clock: Callable[[], datetime] | None = None,
) -> TimeOfDayReport:
    """Group verified intraday bar movements by offset from session open."""
    if isinstance(interval_minutes, bool) or not isinstance(interval_minutes, int) or interval_minutes < 1:
        raise ResearchError("interval_minutes must be a positive integer")

    bars_by_date, reports_by_date, excluded_sessions, records_used, records_excluded = (
        group_verified_sessions(
            dataset,
            require_complete_sessions=require_complete_sessions,
        )
    )

    bucket_abs: dict[int, list[Decimal]] = {}
    bucket_pct: dict[int, list[Decimal]] = {}
    bucket_rng: dict[int, list[Decimal]] = {}

    for trading_date in sorted(bars_by_date.keys()):
        report = reports_by_date[trading_date]
        if report.expected_open is None:
            continue
        session_open_dt = report.expected_open.astimezone(IST)
        for bar in bars_by_date[trading_date]:
            ts_ist = bar.timestamp.astimezone(IST)
            offset_min = int((ts_ist - session_open_dt).total_seconds() // 60)
            if offset_min < 0:
                continue
            bucket_idx = (offset_min // interval_minutes) * interval_minutes
            abs_move = abs(bar.close - bar.open)
            pct_move = abs_move / bar.open
            bar_rng = bar.high - bar.low
            bucket_abs.setdefault(bucket_idx, []).append(abs_move)
            bucket_pct.setdefault(bucket_idx, []).append(pct_move)
            bucket_rng.setdefault(bucket_idx, []).append(bar_rng)

    buckets: list[TimeOfDayBucket] = []
    for offset in sorted(bucket_abs.keys()):
        end_offset = offset + interval_minutes
        label = f"+{offset}m..+{end_offset}m"
        abs_list = bucket_abs[offset]
        buckets.append(
            TimeOfDayBucket(
                bucket_label=label,
                offset_minutes=offset,
                observation_count=len(abs_list),
                abs_move_stats=compute_descriptive_stats(abs_list),
                pct_move_stats=compute_descriptive_stats(bucket_pct[offset]),
                bar_range_stats=compute_descriptive_stats(bucket_rng[offset]),
            )
        )

    metadata = build_metadata(
        dataset,
        calculation_name="time_of_day",
        parameters=(
            ("interval_minutes", interval_minutes),
            ("require_complete_sessions", bool(require_complete_sessions)),
        ),
        records_used=records_used,
        records_excluded=records_excluded,
        excluded_sessions=excluded_sessions,
        clock=clock,
    )
    return TimeOfDayReport(
        metadata=metadata,
        interval_minutes=interval_minutes,
        buckets=tuple(buckets),
    )
