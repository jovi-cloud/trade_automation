"""Descriptive session-level return analysis."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Callable

from src.research.analytics._common import (
    build_metadata,
    compute_descriptive_stats,
    group_verified_sessions,
)
from src.research.analytics.models import SessionReturnItem, SessionReturnsReport
from src.research.models import ResearchDataset


def analyze_session_returns(
    dataset: ResearchDataset,
    *,
    require_complete_sessions: bool = True,
    clock: Callable[[], datetime] | None = None,
) -> SessionReturnsReport:
    """Calculate descriptive session open-to-close returns for verified sessions."""
    bars_by_date, _reports, excluded_sessions, records_used, records_excluded = (
        group_verified_sessions(
            dataset,
            require_complete_sessions=require_complete_sessions,
        )
    )

    items: list[SessionReturnItem] = []
    abs_changes: list[Decimal] = []
    pct_returns: list[Decimal] = []
    pos = 0
    neg = 0
    unch = 0

    for trading_date in sorted(bars_by_date.keys()):
        bars = bars_by_date[trading_date]
        s_open = bars[0].open
        s_close = bars[-1].close
        abs_chg = s_close - s_open
        pct_ret = abs_chg / s_open

        if abs_chg > 0:
            pos += 1
        elif abs_chg < 0:
            neg += 1
        else:
            unch += 1

        abs_changes.append(abs_chg)
        pct_returns.append(pct_ret)
        items.append(
            SessionReturnItem(
                trading_date=trading_date,
                session_open=s_open,
                session_close=s_close,
                abs_change=abs_chg,
                pct_return=pct_ret,
            )
        )

    metadata = build_metadata(
        dataset,
        calculation_name="session_returns",
        parameters=(("require_complete_sessions", bool(require_complete_sessions)),),
        records_used=records_used,
        records_excluded=records_excluded,
        excluded_sessions=excluded_sessions,
        clock=clock,
    )
    return SessionReturnsReport(
        metadata=metadata,
        sessions=tuple(items),
        positive_count=pos,
        negative_count=neg,
        unchanged_count=unch,
        abs_change_stats=compute_descriptive_stats(abs_changes),
        pct_return_stats=compute_descriptive_stats(pct_returns),
    )
