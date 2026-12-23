"""Reconciliation calendar-coverage safety.

A requested range that includes any date the NSE calendar does not verify, or any range when no calendar is
loaded, must never report healthy or caught up. Verified trading sessions and verified holidays keep their
behaviour. Pure tests: no database, no Kite, no collector process.
"""

import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.desk_ops.health import reconciliation_view
from src.desk_ops.runtime import BLOCK_HEALTH, TRADING
from src.integrations.kite.feed_health import STATE_UNKNOWN, _reconciliation_from
from src.integrations.kite.reconciler import NiftyHistoricalReconciler
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.market_data.errors import MarketDataError
from src.options_engine import pipeline as pl
from tests.test_desk_ops import NOW, ReconSource, _runtime, _stop
from tests.verified_calendar import verified_test_calendar

IST = ZoneInfo("Asia/Kolkata")
TF_1M = "1m"


def _reconciler(calendar):
    # Only the calendar path is exercised here: no provider calls, no database.
    return NiftyHistoricalReconciler(object(), connect=None, calendar=calendar)


def _ist(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST)


def _window_calendar(start: date, end: date) -> NseMarketCalendar:
    """A calendar whose only verified coverage is start..end (inclusive)."""
    return NseMarketCalendar(verified_date_ranges=[(start, end)], default_source="TEST bounded coverage")


class VerifiedCalendarBehaviourTests(unittest.TestCase):
    def test_verified_trading_day_has_expected_bars_and_is_not_unknown(self):
        rec = _reconciler(verified_test_calendar())
        slots = rec._expected_bar_times_for_range(_ist(date(2030, 1, 4), 9, 15), _ist(date(2030, 1, 4), 9, 25),
                                                  timeframe=TF_1M, holidays=frozenset())
        self.assertTrue(slots, "a verified trading session must produce expected bars")
        status = rec.status()
        self.assertFalse(status.calendar_coverage_unknown)
        self.assertTrue(status.reconcile_healthy)

    def test_verified_holiday_is_valid_zero_bars_and_not_unknown(self):
        holiday = date(2030, 1, 7)
        rec = _reconciler(verified_test_calendar(holidays=(holiday,)))
        slots = rec._expected_bar_times_for_range(_ist(holiday, 9, 15), _ist(holiday, 9, 25),
                                                  timeframe=TF_1M, holidays=frozenset())
        self.assertEqual(slots, ())
        status = rec.status()
        self.assertFalse(status.calendar_coverage_unknown)
        self.assertTrue(status.reconcile_healthy)


class UnverifiedCoverageTests(unittest.TestCase):
    def test_date_before_verified_coverage_reports_unknown(self):
        rec = _reconciler(_window_calendar(date(2030, 1, 1), date(2030, 12, 31)))
        rec._expected_bar_times_for_range(_ist(date(2029, 12, 31), 9, 15), _ist(date(2029, 12, 31), 9, 25),
                                          timeframe=TF_1M, holidays=frozenset())
        status = rec.status()
        self.assertTrue(status.calendar_coverage_unknown)
        self.assertFalse(status.reconcile_healthy)
        self.assertFalse(status.caught_up)

    def test_date_after_verified_coverage_reports_unknown(self):
        rec = _reconciler(_window_calendar(date(2030, 1, 1), date(2030, 12, 31)))
        rec._expected_bar_times_for_range(_ist(date(2031, 1, 2), 9, 15), _ist(date(2031, 1, 2), 9, 25),
                                          timeframe=TF_1M, holidays=frozenset())
        status = rec.status()
        self.assertTrue(status.calendar_coverage_unknown)
        self.assertFalse(status.reconcile_healthy)

    def test_range_crossing_the_coverage_boundary_is_unknown_not_caught_up(self):
        rec = _reconciler(_window_calendar(date(2030, 1, 1), date(2030, 12, 31)))
        # 2030-12-31 (Tue) is verified; 2031-01-01 (Wed) is not. The whole range must not look caught up.
        slots = rec._expected_bar_times_for_range(_ist(date(2030, 12, 31), 9, 15), _ist(date(2031, 1, 1), 9, 25),
                                                  timeframe=TF_1M, holidays=frozenset())
        self.assertTrue(slots, "the verified part of the range keeps its expected bars")
        self.assertTrue(all(s.date() == date(2030, 12, 31) for s in slots))
        status = rec.status()
        self.assertTrue(status.calendar_coverage_unknown)
        self.assertFalse(status.reconcile_healthy)
        self.assertFalse(status.caught_up)

    def test_real_calendar_after_its_verified_range_is_unknown(self):
        from src.market_data.calendar import NseMarketCalendar as _Cal
        rec = _reconciler(_Cal.from_json_file(DEFAULT_CALENDAR_PATH))
        rec._expected_bar_times_for_range(_ist(date(2030, 1, 4), 9, 15), _ist(date(2030, 1, 4), 9, 25),
                                          timeframe=TF_1M, holidays=frozenset())
        self.assertTrue(rec.status().calendar_coverage_unknown)

    def test_unknown_stays_sticky_after_a_later_verified_request(self):
        rec = _reconciler(_window_calendar(date(2030, 1, 1), date(2030, 12, 31)))
        rec._expected_bar_times_for_range(_ist(date(2031, 1, 2), 9, 15), _ist(date(2031, 1, 2), 9, 25),
                                          timeframe=TF_1M, holidays=frozenset())
        rec._expected_bar_times_for_range(_ist(date(2030, 6, 3), 9, 15), _ist(date(2030, 6, 3), 9, 25),
                                          timeframe=TF_1M, holidays=frozenset())
        self.assertTrue(rec.status().calendar_coverage_unknown)


class MissingCalendarTests(unittest.TestCase):
    def test_no_calendar_loaded_reports_unknown_for_any_range(self):
        rec = _reconciler(None)
        rec._expected_bar_times_for_range(_ist(date(2030, 1, 4), 9, 15), _ist(date(2030, 1, 4), 9, 25),
                                          timeframe=TF_1M, holidays=frozenset())
        status = rec.status()
        self.assertTrue(status.calendar_coverage_unknown)
        self.assertFalse(status.calendar_configured)
        self.assertFalse(status.reconcile_healthy)
        self.assertFalse(status.caught_up)

    def test_malformed_calendar_fails_before_any_reconciler_is_built(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "nse_calendar.json"
            bad.write_text("{not json", encoding="utf-8")
            with self.assertRaises(MarketDataError):
                NseMarketCalendar.from_json_file(bad)


class DeskPropagationTests(unittest.TestCase):
    def test_unknown_coverage_is_reported_as_unknown_by_desk_health(self):
        view = reconciliation_view(ReconSource(calendar_coverage_unknown=True, reconcile_healthy=False,
                                               caught_up=False))
        self.assertEqual(view.state, "UNKNOWN")
        self.assertIsNone(view.caught_up)
        self.assertIn("RECON_CALENDAR_COVERAGE_UNKNOWN", [a.code for a in view.alerts])

    def test_unknown_coverage_is_reported_as_unknown_by_feed_health(self):
        summary = _reconciliation_from({
            "reconcile_healthy": True, "session_expired": False, "capacity_exhausted": False,
            "pending_windows": 0, "retry_pending_windows": 0, "failed_windows": 0, "reconcile_errors": 0,
            "historical_api_calls_failed": 0, "caught_up": False, "unresolved_gap_windows": 0,
            "unresolved_missing_bars": 0, "exhausted_gap_windows": 0, "calendar_coverage_unknown": True,
        })
        self.assertEqual(summary.state, STATE_UNKNOWN)
        self.assertTrue(summary.degraded)
        self.assertTrue(summary.calendar_coverage_unknown)

    def test_unknown_coverage_blocks_new_admission(self):
        # Control: identical runtime with healthy reconciliation admits, so only the coverage flag can block.
        control = _runtime(reconciliation=ReconSource())
        self.assertEqual(control.start(NOW), TRADING)
        self.assertEqual(control.evaluate(now=NOW, stop=_stop(), target=None).status, pl.STATUS_ADMITTED)

        recon = ReconSource(calendar_coverage_unknown=True, reconcile_healthy=False, caught_up=False)
        rt = _runtime(reconciliation=recon)
        self.assertNotEqual(rt.start(NOW), TRADING)
        decision = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertNotEqual(decision.status, pl.STATUS_ADMITTED)
        self.assertIsNone(rt.ledger.open)

    def test_health_gate_itself_blocks_admission_when_desk_is_trading(self):
        # Start while healthy so the desk is TRADING, then flip coverage to unknown and re-check at admission.
        recon = ReconSource()
        rt = _runtime(reconciliation=recon)
        self.assertEqual(rt.start(NOW), TRADING)
        recon.set(calendar_coverage_unknown=True, reconcile_healthy=False, caught_up=False)
        decision = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertNotEqual(decision.status, pl.STATUS_ADMITTED)
        self.assertEqual(decision.reason_code, BLOCK_HEALTH)
        self.assertIsNone(rt.ledger.open)

    def test_open_position_stays_monitored_and_exits_under_unknown_coverage(self):
        recon = ReconSource()
        rt = _runtime(reconciliation=recon)
        rt.start(NOW)
        admitted = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(admitted.status, pl.STATUS_ADMITTED, admitted.reason_detail)
        self.assertIsNotNone(rt.ledger.open)

        # Coverage becomes unknown while the position is open: admission must stop, monitoring must not.
        recon.set(calendar_coverage_unknown=True, reconcile_healthy=False, caught_up=False)
        exit_result = rt.on_mark(Decimal("44"), NOW + timedelta(minutes=2))
        self.assertIsNotNone(exit_result, "the stop-premium exit must still fire")
        self.assertIsNone(rt.ledger.open)


if __name__ == "__main__":
    unittest.main()
