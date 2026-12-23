"""Test-only calendar in which every date is verified: regular weekday sessions, weekends closed.

Reconciler tests that model a verified production environment use this. Missing or unverified
calendar coverage is covered explicitly by tests/test_reconciliation_calendar_coverage.py.
"""

from datetime import date

from src.market_data.calendar import (
    SESSION_TYPE_HOLIDAY,
    VERIFICATION_VERIFIED,
    CalendarEntry,
    NseMarketCalendar,
)


def verified_test_calendar(holidays=()) -> NseMarketCalendar:
    """Every date verified. Each date in ``holidays`` is a verified non-trading (HOLIDAY) entry."""
    entries = tuple(
        CalendarEntry(
            trading_date=day,
            session_type=SESSION_TYPE_HOLIDAY,
            source="TEST verified holiday",
            verification_status=VERIFICATION_VERIFIED,
        )
        for day in holidays
    )
    return NseMarketCalendar(
        entries=entries,
        verified_date_ranges=[(date(2000, 1, 1), date(2100, 12, 31))],
        default_source="TEST verified calendar (all dates verified)",
    )
