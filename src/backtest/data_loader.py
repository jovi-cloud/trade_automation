"""Historical data loading, calendar validation, and 5m/1m session alignment."""

from dataclasses import dataclass
from datetime import date, time
from typing import Sequence

from src.backtest.exceptions import BacktestDataError
from src.market_data.models import MarketBar
from src.market_data.calendar import (
    NseMarketCalendar,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_WEEKEND,
    VERIFICATION_VERIFIED,
)
from src.market_data.session import IST


@dataclass(frozen=True)
class AlignedSessionBars:
    """Validated 5m and 1m bars for a single trading session."""

    session_date: date
    calendar_classification: str
    bars_5m: tuple[MarketBar, ...]
    bars_1m: tuple[MarketBar, ...]
    excluded_reason: str | None = None


def _validate_and_group_bars(
    bars: Sequence[MarketBar],
    *,
    expected_timeframe: str,
    start_date: date,
    end_date: date,
) -> dict[date, list[MarketBar]]:
    by_date: dict[date, list[MarketBar]] = {}
    seen_ts = set()
    prev_ts = None

    for bar in bars:
        if bar.timeframe != expected_timeframe:
            raise BacktestDataError(
                f"Expected timeframe {expected_timeframe!r}, got {bar.timeframe!r}"
            )
        if bar.timestamp.tzinfo is None:
            raise BacktestDataError("All bars must have timezone-aware timestamps")
        ts_ist = bar.timestamp.astimezone(IST)
        if ts_ist in seen_ts:
            raise BacktestDataError(f"Duplicate {expected_timeframe} timestamp: {ts_ist.isoformat()}")
        if prev_ts is not None and ts_ist <= prev_ts:
            raise BacktestDataError(
                f"Non-chronological {expected_timeframe} bar order: {ts_ist.isoformat()} <= {prev_ts.isoformat()}"
            )
        seen_ts.add(ts_ist)
        prev_ts = ts_ist

        if not bar.is_complete:
            raise BacktestDataError(f"Incomplete {expected_timeframe} bar at {ts_ist.isoformat()}")
        if bar.low <= 0 or bar.high < bar.low or not (bar.low <= bar.open <= bar.high) or not (bar.low <= bar.close <= bar.high):
            raise BacktestDataError(f"Invalid OHLC values at {ts_ist.isoformat()}")

        dt = ts_ist.date()
        if start_date <= dt <= end_date:
            by_date.setdefault(dt, []).append(bar)

    return by_date


def load_aligned_sessions(
    *,
    bars_5m: Sequence[MarketBar],
    bars_1m: Sequence[MarketBar],
    calendar: NseMarketCalendar,
    start_date: date,
    end_date: date,
    require_complete_sessions: bool = True,
    expected_5m_bars: int = 75,
    eod_cutoff: time = time(15, 10),
) -> tuple[AlignedSessionBars, ...]:
    """Validate, align, and filter 5m and 1m bars by verified NSE trading sessions."""
    grouped_5m = _validate_and_group_bars(
        bars_5m, expected_timeframe="5m", start_date=start_date, end_date=end_date
    )
    grouped_1m = _validate_and_group_bars(
        bars_1m, expected_timeframe="1m", start_date=start_date, end_date=end_date
    )

    all_dates = sorted(set(grouped_5m.keys()) | set(grouped_1m.keys()))
    sessions: list[AlignedSessionBars] = []

    for dt in all_dates:
        cal_info = calendar.get_session(dt)
        if cal_info.verification_status != VERIFICATION_VERIFIED:
            sessions.append(
                AlignedSessionBars(
                    session_date=dt,
                    calendar_classification=cal_info.session_type,
                    bars_5m=(),
                    bars_1m=(),
                    excluded_reason="unverified_calendar_date",
                )
            )
            continue
        if cal_info.session_type in (SESSION_TYPE_WEEKEND, SESSION_TYPE_HOLIDAY):
            sessions.append(
                AlignedSessionBars(
                    session_date=dt,
                    calendar_classification=cal_info.session_type,
                    bars_5m=(),
                    bars_1m=(),
                    excluded_reason=f"non_trading_{cal_info.session_type.lower()}",
                )
            )
            continue

        b5 = tuple(grouped_5m.get(dt, ()))
        b1 = tuple(grouped_1m.get(dt, ()))

        if require_complete_sessions and len(b5) != expected_5m_bars:
            sessions.append(
                AlignedSessionBars(
                    session_date=dt,
                    calendar_classification=cal_info.session_type,
                    bars_5m=(),
                    bars_1m=(),
                    excluded_reason=f"incomplete_5m_session:{len(b5)}_of_{expected_5m_bars}",
                )
            )
            continue

        # Ensure 1m bars exist up to at least the eod_cutoff
        if not any(b.timestamp.astimezone(IST).time() >= eod_cutoff for b in b1):
            sessions.append(
                AlignedSessionBars(
                    session_date=dt,
                    calendar_classification=cal_info.session_type,
                    bars_5m=(),
                    bars_1m=(),
                    excluded_reason="missing_1m_bars_through_eod_cutoff",
                )
            )
            continue

        sessions.append(
            AlignedSessionBars(
                session_date=dt,
                calendar_classification=cal_info.session_type,
                bars_5m=b5,
                bars_1m=b1,
                excluded_reason=None,
            )
        )

    return tuple(sessions)
