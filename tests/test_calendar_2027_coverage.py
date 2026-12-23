"""E2A: NSE calendar coverage control.

Verified coverage is 2024-01-01..2026-12-31 (config/nse_calendar.json). No official NSE 2027 holiday circular
was found on 2026-12-13, so 2027 dates must remain UNKNOWN. These tests read the real config file read-only.
A temporary copy with extended coverage is used only to prove that verified dates become usable after an
authoritative update. Pure tests: no database, no Kite, no collector, no broker.
"""

import dataclasses
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.feeds import SyntheticOptionsFeed, SyntheticUnderlyingFeed
from src.desk_ops.config import synthetic_test_config
from src.desk_ops.runtime import BLOCK_HEALTH, TRADING
from src.integrations.kite.feed_health import _reconciliation_from
from src.integrations.kite.reconciler import NiftyHistoricalReconciler
from src.market_data.calendar import (
    DEFAULT_CALENDAR_PATH, SESSION_TYPE_HOLIDAY, SESSION_TYPE_REGULAR, SESSION_TYPE_UNKNOWN, NseMarketCalendar,
)
from src.market_data.session import TIMEFRAME_1M
from src.options_engine import pipeline as pl
from tests.test_desk_ops import CE, NOW, ReconSource, _bars, _runtime, _stop
from tests.test_options_engine import BULL, _contract, _quote
from src.desk_ops.feeds import OptionsChainSnapshot
from src.options_engine import engine as eng
from tests.test_desk_ops import SPOT

IST = ZoneInfo("Asia/Kolkata")

# Official NSE holiday page (nseindia.in/resources/exchange-communication-holidays), read 13 Dec 2026 22:30 IST.
# "Holidays for the calendar year 2026 - Equities", Trading Holidays table, 16 rows.
OFFICIAL_2026_TRADING_HOLIDAYS = {
    date(2026, 1, 15), date(2026, 1, 26), date(2026, 3, 3), date(2026, 3, 26), date(2026, 3, 31),
    date(2026, 4, 3), date(2026, 4, 14), date(2026, 5, 1), date(2026, 5, 28), date(2026, 6, 26),
    date(2026, 9, 14), date(2026, 10, 2), date(2026, 10, 20), date(2026, 11, 10), date(2026, 11, 24),
    date(2026, 12, 25),
}


def _real_calendar() -> NseMarketCalendar:
    return NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)


def _ist(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST)


class Official2026CoverageTests(unittest.TestCase):
    def test_configured_2026_trading_holidays_match_the_official_nse_page(self):
        cal = _real_calendar()
        configured = {
            day for day in (date(2026, m, d) for m in range(1, 13) for d in range(1, 32) if _valid(2026, m, d))
            if cal.get_session(day).session_type == SESSION_TYPE_HOLIDAY
        }
        self.assertEqual(configured, OFFICIAL_2026_TRADING_HOLIDAYS)
        self.assertEqual(len(OFFICIAL_2026_TRADING_HOLIDAYS), 16)

    def test_2026_regular_trading_day_and_holiday_are_verified(self):
        cal = _real_calendar()
        self.assertTrue(cal.get_session(date(2026, 12, 28)).is_verified)  # Monday, regular
        self.assertEqual(cal.get_session(date(2026, 12, 28)).session_type, SESSION_TYPE_REGULAR)
        christmas = cal.get_session(date(2026, 12, 25))
        self.assertTrue(christmas.is_verified)
        self.assertEqual(christmas.session_type, SESSION_TYPE_HOLIDAY)

    def test_verified_2026_special_sessions_are_honoured_and_weekend_is_closed(self):
        cal = _real_calendar()
        budget = cal.get_session(date(2026, 2, 1))  # Sunday, Union Budget special session
        self.assertTrue(budget.is_verified)
        self.assertTrue(budget.is_trading_day)
        self.assertFalse(cal.get_session(date(2026, 8, 15)).is_trading_day)  # Saturday, not configured open

    def test_last_verified_day_is_2026_12_31_and_2027_is_not_verified(self):
        cal = _real_calendar()
        self.assertTrue(cal.get_session(date(2026, 12, 31)).is_verified)
        self.assertFalse(cal.get_session(date(2027, 1, 1)).is_verified)


def _valid(y, m, d):
    try:
        date(y, m, d)
        return True
    except ValueError:
        return False


class Unverified2027Tests(unittest.TestCase):
    """No official 2027 holiday circular: every 2027 date must stay UNKNOWN, including weekdays."""

    UNVERIFIED_2027 = [date(2027, 1, 1), date(2027, 1, 4), date(2027, 1, 26), date(2027, 6, 15), date(2027, 12, 31)]

    def test_2027_dates_are_unknown_including_weekdays(self):
        cal = _real_calendar()
        for day in self.UNVERIFIED_2027:
            with self.subTest(day=day):
                s = cal.get_session(day)
                self.assertFalse(s.is_verified)
                self.assertEqual(s.session_type, SESSION_TYPE_UNKNOWN)

    def test_range_crossing_the_2026_boundary_is_unknown(self):
        rec = NiftyHistoricalReconciler(object(), calendar=_real_calendar())
        rec.detect_missing_intervals(TIMEFRAME_1M, _ist(date(2026, 12, 31), 15, 20),
                                     _ist(date(2027, 1, 4), 9, 20), now=_ist(date(2027, 1, 4), 9, 30))
        status = rec.status()
        self.assertTrue(status.calendar_coverage_unknown)
        self.assertFalse(status.reconcile_healthy)
        self.assertFalse(status.caught_up)

    def test_feed_health_reads_2027_unknown_as_unknown(self):
        rec = NiftyHistoricalReconciler(object(), calendar=_real_calendar())
        rec.detect_missing_intervals(TIMEFRAME_1M, _ist(date(2027, 1, 4), 9, 15),
                                     _ist(date(2027, 1, 4), 9, 25), now=_ist(date(2027, 1, 4), 9, 30))
        summary = _reconciliation_from(rec.status())
        self.assertEqual(summary.state, "UNKNOWN")
        self.assertTrue(summary.calendar_coverage_unknown)

    def test_desk_admission_is_blocked_for_2027_and_no_trade_is_written(self):
        rec = NiftyHistoricalReconciler(object(), calendar=_real_calendar())
        rec.detect_missing_intervals(TIMEFRAME_1M, _ist(date(2027, 1, 4), 9, 15),
                                     _ist(date(2027, 1, 4), 9, 25), now=_ist(date(2027, 1, 4), 9, 30))
        rt = _runtime(config=synthetic_test_config(), reconciliation=rec,
                      underlying=SyntheticUnderlyingFeed(_bars(BULL)),
                      options=SyntheticOptionsFeed([OptionsChainSnapshot(as_of=NOW, spot=SPOT, rows=(
                          eng.ChainRow(CE, _quote(CE, "50.00", "50.10")),))]))
        rt.state = TRADING  # the admission gate, not start(), must refuse
        decision = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertNotEqual(decision.status, pl.STATUS_ADMITTED)
        self.assertEqual(decision.reason_code, BLOCK_HEALTH)
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(rt.ledger.repo.trades, {})


class VerifiedOnlyAfterAuthoritativeUpdateTests(unittest.TestCase):
    """Synthetic proof only: a temporary copy with extended coverage. The real config file is not touched."""

    def test_2027_date_becomes_verified_only_in_an_updated_calendar_copy(self):
        original = json.loads(Path(DEFAULT_CALENDAR_PATH).read_text(encoding="utf-8"))
        self.assertEqual(original["verified_date_ranges"], [{"start": "2024-01-01", "end": "2026-12-31"}])
        self.assertFalse(_real_calendar().get_session(date(2027, 1, 4)).is_verified)

        updated = json.loads(json.dumps(original))
        updated["verified_date_ranges"] = [{"start": "2024-01-01", "end": "2027-01-31"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nse_calendar_SYNTHETIC_TEST.json"
            path.write_text(json.dumps(updated), encoding="utf-8")
            cal = NseMarketCalendar.from_json_file(path)
        session = cal.get_session(date(2027, 1, 4))
        self.assertTrue(session.is_verified)
        self.assertTrue(session.is_trading_day)
        # The real file is unchanged by this test.
        self.assertFalse(_real_calendar().get_session(date(2027, 1, 4)).is_verified)


if __name__ == "__main__":
    unittest.main()
