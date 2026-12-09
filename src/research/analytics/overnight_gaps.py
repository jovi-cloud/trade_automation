"""Descriptive overnight gap analysis across verified consecutive trading days."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Callable

from src.market_data.calendar import NseMarketCalendar
from src.research.analytics._common import (
    build_metadata,
    compute_descriptive_stats,
    group_verified_sessions,
)
from src.research.analytics.models import OvernightGapItem, OvernightGapsReport
from src.research.exceptions import ResearchError
from src.research.models import ResearchDataset


def _check_consecutive_trading_days(
    calendar: NseMarketCalendar,
    prev_date: date,
    curr_date: date,
) -> tuple[bool, str]:
    cursor = prev_date + timedelta(days=1)
    while cursor < curr_date:
        session = calendar.get_session(cursor)
        if not session.is_verified:
            return False, f"unverified_intervening_date:{cursor.isoformat()}"
        if session.is_trading_day:
            return False, f"missing_intervening_trading_day:{cursor.isoformat()}"
        cursor += timedelta(days=1)
    return True, ""


def analyze_overnight_gaps(
    dataset: ResearchDataset,
    *,
    calendar: NseMarketCalendar,
    require_complete_sessions: bool = True,
    clock: Callable[[], datetime] | None = None,
) -> OvernightGapsReport:
    """Calculate descriptive overnight gaps between verified consecutive sessions."""
    if not isinstance(calendar, NseMarketCalendar):
        raise ResearchError("calendar must be an NseMarketCalendar")

    bars_by_date, _reports, excluded_sessions, records_used, records_excluded = (
        group_verified_sessions(
            dataset,
            require_complete_sessions=require_complete_sessions,
        )
    )

    dates = sorted(bars_by_date.keys())
    gaps: list[OvernightGapItem] = []
    excluded_transitions: list[tuple[str, str, str]] = []
    abs_gaps: list[Decimal] = []
    pct_gaps: list[Decimal] = []
    pos = 0
    neg = 0
    zero = 0

    for idx in range(1, len(dates)):
        prev_d = dates[idx - 1]
        curr_d = dates[idx]
        ok, reason = _check_consecutive_trading_days(calendar, prev_d, curr_d)
        if not ok:
            excluded_transitions.append((prev_d.isoformat(), curr_d.isoformat(), reason))
            continue

        prev_close = bars_by_date[prev_d][-1].close
        curr_open = bars_by_date[curr_d][0].open
        abs_gap = curr_open - prev_close
        pct_gap = abs_gap / prev_close

        if abs_gap > 0:
            pos += 1
        elif abs_gap < 0:
            neg += 1
        else:
            zero += 1

        abs_gaps.append(abs_gap)
        pct_gaps.append(pct_gap)
        gaps.append(
            OvernightGapItem(
                prev_date=prev_d,
                curr_date=curr_d,
                prev_close=prev_close,
                curr_open=curr_open,
                abs_gap=abs_gap,
                pct_gap=pct_gap,
            )
        )

    metadata = build_metadata(
        dataset,
        calculation_name="overnight_gaps",
        parameters=(("require_complete_sessions", bool(require_complete_sessions)),),
        records_used=records_used,
        records_excluded=records_excluded,
        excluded_sessions=excluded_sessions,
        clock=clock,
    )
    return OvernightGapsReport(
        metadata=metadata,
        gaps=tuple(gaps),
        excluded_transitions=tuple(excluded_transitions),
        positive_count=pos,
        negative_count=neg,
        zero_count=zero,
        abs_gap_stats=compute_descriptive_stats(abs_gaps),
        pct_gap_stats=compute_descriptive_stats(pct_gaps),
    )
