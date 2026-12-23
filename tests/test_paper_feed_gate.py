"""Pure tests for the L10.4.2 feed gate bridge (no database).

The bridge is exercised through the real L10.3 OperationalFeedMonitor with injected probes and
collector summaries, so the mapping is checked against the existing monitor's actual output.
"""

import unittest
from datetime import date, datetime, time, timedelta

from src.market_data.calendar import (
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    CalendarEntry,
    NseMarketCalendar,
)
from src.market_data.session import IST
from src.monitoring.alerts import AlertManager
from src.monitoring.health import OperationalFeedMonitor
from src.monitoring.paper_feed_gate import PaperRunnerFeedGate
from src.paper_trading.feed_gate import (
    KIND_FEED_HEALTH,
    KIND_RECONCILIATION,
    REASON_AUTH_INVALID,
    REASON_DB_UNAVAILABLE,
    REASON_FEED_DISCONNECTED,
    REASON_FEED_STALE,
    REASON_OBSERVATION_IN_FUTURE,
    REASON_OUTSIDE_SESSION,
    REASON_RECONCILIATION_INCOMPLETE,
    REASON_SESSION_NOT_TRADING,
    REASON_SESSION_UNVERIFIED,
    FeedGateDecision,
)
from tests.test_operational_monitoring_and_recovery import _healthy_summary

DAY = date(2026, 12, 7)  # Monday
HOLIDAY = date(2026, 12, 8)
UNVERIFIED = date(2026, 12, 14)  # Monday, outside verified range


def _calendar():
    return NseMarketCalendar(
        entries=(
            CalendarEntry(trading_date=DAY, session_type=SESSION_TYPE_REGULAR, open_time=time(9, 15),
                          close_time=time(15, 30), source="L10.4.2 test", verification_status=VERIFICATION_VERIFIED),
            CalendarEntry(trading_date=HOLIDAY, session_type=SESSION_TYPE_HOLIDAY, source="L10.4.2 test",
                          verification_status=VERIFICATION_VERIFIED),
        ),
        verified_date_ranges=((DAY, HOLIDAY),),
    )


def _at(day, hh, mm=0):
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=IST)


class _Gate:
    """Builds the real monitor and gate; each test sets the feed condition it needs."""

    def __init__(self, *, summary_fn=None, alive=True, auth=True, db=True):
        self.calendar = _calendar()
        self.auth = auth
        self.db = db
        self.summary_fn = summary_fn
        self.alive = alive
        self.monitor = OperationalFeedMonitor(
            calendar=self.calendar,
            alert_manager=AlertManager(sinks=[]),
            db_probe=lambda: self.db,
            auth_probe=lambda: self.auth,
        )
        self.gate = PaperRunnerFeedGate(
            calendar=self.calendar,
            monitor=self.monitor,
            collector_provider=lambda now: (self.summary_fn(now) if self.summary_fn else _healthy_summary(now), self.alive),
        )

    def assess(self, obs, now):
        return self.gate.assess(observation_time=obs, now=now)


class FeedGateMappingTests(unittest.TestCase):
    def test_healthy_feed_permits_processing(self):
        g = _Gate()
        now = _at(DAY, 10, 0)
        d = g.assess(now, now)
        self.assertTrue(d.healthy, d)
        self.assertIsNone(d.reason_code)
        self.assertIsNone(d.incident_kind)

    def test_stale_feed_blocks_with_feed_health_incident(self):
        g = _Gate(summary_fn=lambda now: _healthy_summary(now, tick_age_seconds=25))
        now = _at(DAY, 10, 0)
        d = g.assess(now, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_FEED_STALE)
        self.assertEqual((d.incident_kind, d.incident_type), (KIND_FEED_HEALTH, "FEED_STALE"))

    def test_disconnected_feed_blocks_with_feed_health_incident(self):
        def summary(now):
            s = _healthy_summary(now)
            s["connection_state"] = "DISCONNECTED"
            s["connected"] = False
            return s

        g = _Gate(summary_fn=summary)
        now = _at(DAY, 10, 0)
        d = g.assess(now, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_FEED_DISCONNECTED)
        self.assertEqual(d.incident_type, "FEED_DISCONNECTED")

    def test_collector_not_running_during_session_blocks(self):
        g = _Gate(alive=False)
        now = _at(DAY, 10, 0)
        d = g.assess(now, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.incident_kind, KIND_FEED_HEALTH)

    def test_auth_failure_blocks(self):
        g = _Gate(auth=False)
        now = _at(DAY, 10, 0)
        d = g.assess(now, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_AUTH_INVALID)
        self.assertEqual(d.incident_type, "AUTH_INVALID")

    def test_reconciliation_incomplete_blocks_with_reconciliation_incident(self):
        def summary(now):
            s = _healthy_summary(now)
            s["caught_up"] = False  # top-level key, as the collector writes it
            return s

        g = _Gate(summary_fn=summary)
        now = _at(DAY, 10, 0)
        d = g.assess(now, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_RECONCILIATION_INCOMPLETE)
        self.assertEqual(d.incident_kind, KIND_RECONCILIATION)

    def test_database_outage_blocks_with_incident_kind(self):
        g = _Gate(db=False)
        now = _at(DAY, 10, 0)
        d = g.assess(now, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_DB_UNAVAILABLE)
        self.assertEqual((d.incident_kind, d.incident_type), (KIND_FEED_HEALTH, "DATABASE_UNAVAILABLE"))

    def test_holiday_blocks_without_incident(self):
        g = _Gate()
        now = _at(HOLIDAY, 10, 0)
        d = g.assess(now, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_SESSION_NOT_TRADING)
        self.assertIsNone(d.incident_kind)

    def test_off_hours_observation_blocks_without_incident(self):
        g = _Gate()
        now = _at(DAY, 16, 0)
        obs = _at(DAY, 8, 0)
        d = g.assess(obs, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_OUTSIDE_SESSION)
        self.assertIsNone(d.incident_kind)

    def test_unverified_session_blocks_without_incident(self):
        g = _Gate()
        now = _at(UNVERIFIED, 10, 0)
        d = g.assess(now, now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_SESSION_UNVERIFIED)
        self.assertIsNone(d.incident_kind)

    def test_future_observation_blocks_as_data_quality(self):
        g = _Gate()
        now = _at(DAY, 10, 0)
        d = g.assess(now + timedelta(minutes=5), now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_OBSERVATION_IN_FUTURE)
        self.assertEqual(d.incident_kind, "DATA_QUALITY")

    def test_naive_timestamps_are_refused(self):
        g = _Gate()
        with self.assertRaises(Exception):
            g.assess(datetime(2026, 12, 7, 10, 0), _at(DAY, 10, 0))


class DecisionInvariantTests(unittest.TestCase):
    def test_healthy_decision_cannot_carry_reason(self):
        with self.assertRaises(ValueError):
            FeedGateDecision(healthy=True, feed_state="HEALTHY", reason_code="FEED_STALE")

    def test_blocked_decision_needs_reason(self):
        with self.assertRaises(ValueError):
            FeedGateDecision(healthy=False, feed_state="HEALTHY")

    def test_incident_kind_needs_type(self):
        with self.assertRaises(ValueError):
            FeedGateDecision(healthy=False, feed_state="X", reason_code="FEED_STALE", incident_kind="FEED_HEALTH")


if __name__ == "__main__":
    unittest.main()
