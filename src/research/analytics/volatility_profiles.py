"""Descriptive realized-movement volatility profiles (no technical indicators)."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import statistics
from typing import Callable

from src.market_data.session import IST
from src.research.analytics._common import (
    build_metadata,
    group_verified_sessions,
)
from src.research.analytics.models import (
    SessionVolatilityItem,
    VolatilityProfilesReport,
)
from src.research.models import ResearchDataset


def analyze_volatility_profiles(
    dataset: ResearchDataset,
    *,
    require_complete_sessions: bool = True,
    clock: Callable[[], datetime] | None = None,
) -> VolatilityProfilesReport:
    """Calculate descriptive close-to-close movement and intraday bar range profiles."""
    bars_by_date, _reports, excluded_sessions, records_used, records_excluded = (
        group_verified_sessions(
            dataset,
            require_complete_sessions=require_complete_sessions,
        )
    )

    step = timedelta(minutes=1 if dataset.timeframe == "1m" else 5)
    all_cc_returns: list[Decimal] = []
    all_abs_cc: list[Decimal] = []
    all_bar_range_pct: list[Decimal] = []
    transitions_excluded = 0
    session_profiles: list[SessionVolatilityItem] = []

    for trading_date in sorted(bars_by_date.keys()):
        bars = bars_by_date[trading_date]
        sess_cc: list[Decimal] = []
        sess_abs_cc: list[Decimal] = []
        sess_rng_pct: list[Decimal] = []

        for idx, bar in enumerate(bars):
            rng_pct = (bar.high - bar.low) / bar.open
            sess_rng_pct.append(rng_pct)
            all_bar_range_pct.append(rng_pct)

            if idx > 0:
                prev = bars[idx - 1]
                if (bar.timestamp.astimezone(IST) - prev.timestamp.astimezone(IST)) == step:
                    cc = (bar.close - prev.close) / prev.close
                    abs_cc = abs(cc)
                    sess_cc.append(cc)
                    sess_abs_cc.append(abs_cc)
                    all_cc_returns.append(cc)
                    all_abs_cc.append(abs_cc)
                else:
                    transitions_excluded += 1

        sess_mean_abs = (
            sum(sess_abs_cc, Decimal("0")) / Decimal(len(sess_abs_cc))
            if sess_abs_cc
            else None
        )
        sess_std = (
            Decimal(str(statistics.stdev([float(v) for v in sess_cc])))
            if len(sess_cc) >= 2
            else None
        )
        sess_mean_rng = (
            sum(sess_rng_pct, Decimal("0")) / Decimal(len(sess_rng_pct))
            if sess_rng_pct
            else None
        )
        session_profiles.append(
            SessionVolatilityItem(
                trading_date=trading_date,
                cc_observations=len(sess_cc),
                mean_abs_cc_return=sess_mean_abs,
                cc_return_std_dev=sess_std,
                mean_bar_range_pct=sess_mean_rng,
            )
        )

    mean_abs_cc = (
        sum(all_abs_cc, Decimal("0")) / Decimal(len(all_abs_cc))
        if all_abs_cc
        else None
    )
    cc_std = (
        Decimal(str(statistics.stdev([float(v) for v in all_cc_returns])))
        if len(all_cc_returns) >= 2
        else None
    )
    mean_rng_pct = (
        sum(all_bar_range_pct, Decimal("0")) / Decimal(len(all_bar_range_pct))
        if all_bar_range_pct
        else None
    )

    metadata = build_metadata(
        dataset,
        calculation_name="volatility_profiles",
        parameters=(("require_complete_sessions", bool(require_complete_sessions)),),
        records_used=records_used,
        records_excluded=records_excluded,
        excluded_sessions=excluded_sessions,
        clock=clock,
    )
    return VolatilityProfilesReport(
        metadata=metadata,
        cc_observations_used=len(all_cc_returns),
        transitions_excluded_for_gaps=transitions_excluded,
        mean_abs_cc_return=mean_abs_cc,
        cc_return_std_dev=cc_std,
        mean_bar_range_pct=mean_rng_pct,
        session_profiles=tuple(session_profiles),
    )
