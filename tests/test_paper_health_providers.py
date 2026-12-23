"""Pure tests for the L10.4.4 production health providers (no database, no Kite network).

They use the real OperationalFeedMonitor, the real production calendar (config/nse_calendar.json,
read-only) and the real collector status reader. The only stand-ins are a fake Kite auth service
and a fake database connection, both labelled as test doubles.
"""

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.market_data.session import IST
from src.monitoring.alerts import AlertManager
from src.monitoring.health import OperationalFeedMonitor, OperationalHealthThresholds
from src.monitoring.paper_health_providers import (
    COLLECTOR_STATUS_MAX_AGE_SECONDS,
    CollectorStatusProvider,
    build_paper_feed_gate,
    database_probe,
    kite_auth_probe,
    normalise_collector_summary,
)
from src.monitoring.paper_feed_gate import PaperRunnerFeedGate
from src.paper_trading.feed_gate import (
    REASON_FEED_STALE,
    REASON_SESSION_NOT_TRADING,
    REASON_SESSION_UNVERIFIED,
)
from tests.test_operational_monitoring_and_recovery import _healthy_summary

WEEKDAY = date(2026, 12, 7)   # verified REGULAR session in config/nse_calendar.json
WEEKEND = date(2026, 12, 12)  # verified WEEKEND
SECRET = "SUPER-SECRET-ACCESS-TOKEN-VALUE"


def _at(day, hh, mm, ss=0):
    return datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=IST)


def _production_shape(now, *, tick_age=2, caught_up=True, session_expired=False):
    """Collector summary in the shape the real collector writes: reconciliation fields are FLAT."""
    s = _healthy_summary(now, tick_age_seconds=tick_age)
    s.pop("reconciliation", None)
    s.update({"reconciliation_enabled": True, "caught_up": caught_up, "session_expired": session_expired,
              "calendar_coverage_unknown": False})  # production calendar covers these verified sessions
    return s


class _FakeAuth:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = 0

    def verify_stored_session(self):
        self.calls += 1
        if not self.ok:
            raise RuntimeError(f"invalid token {SECRET}")
        return None


class _FakeCursor:
    def __init__(self, result=(1,), fail=False):
        self._result = result
        self._fail = fail

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        if self._fail:
            raise RuntimeError("connection lost")

    def fetchone(self):
        return self._result


class _FakeConnection:
    def __init__(self, result=(1,), fail=False):
        self._result = result
        self._fail = fail

    def cursor(self):
        return _FakeCursor(self._result, self._fail)

    def close(self):
        self.closed = True


class _Harness:
    """Real collector status file plus the production gate built from it."""

    def __init__(self, *, auth_ok=True, db_ok=True):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "nifty_collector_status.jsonl")
        self.auth = _FakeAuth(ok=auth_ok)
        self.conn = _FakeConnection(result=(1,) if db_ok else (0,))
        self.gate = build_paper_feed_gate(
            connection=self.conn,
            status_log_path=self.path,
            auth_service=self.auth,
            alert_manager=AlertManager(sinks=[]),
        )

    def close(self):
        self._tmp.cleanup()

    def write_status(self, summary, *, mtime):
        with open(self.path, "w", encoding="utf-8") as h:
            h.write(json.dumps({"event": "status", "status": summary}) + "\n")
        os.utime(self.path, (mtime.timestamp(), mtime.timestamp()))


class NormalisationTests(unittest.TestCase):
    def test_flat_reconciliation_is_bridged_to_nested_shape(self):
        now = _at(WEEKDAY, 9, 20, 30)
        out = normalise_collector_summary(_production_shape(now, caught_up=True, session_expired=False))
        self.assertEqual(out["reconciliation"], {"enabled": True, "caught_up": True, "session_expired": False})

    def test_existing_nested_reconciliation_is_left_as_written(self):
        now = _at(WEEKDAY, 9, 20, 30)
        raw = _healthy_summary(now)
        self.assertEqual(normalise_collector_summary(raw)["reconciliation"], raw["reconciliation"])

    def test_no_reconciliation_fields_adds_nothing_so_gate_fails_closed(self):
        now = _at(WEEKDAY, 9, 20, 30)
        raw = _healthy_summary(now)
        for key in ("reconciliation", "caught_up", "session_expired", "reconciliation_enabled"):
            raw.pop(key, None)  # no reconciliation evidence in any shape
        self.assertNotIn("reconciliation", normalise_collector_summary(raw))
        self.assertIsNone(normalise_collector_summary(None))

    def test_monitor_reads_flat_fields_directly_so_bridge_matches_raw(self):
        """The monitor now reads the collector's flat reconciliation keys itself (the superseded defect
        was reading a nested mapping the collector never writes). The bridge stays and must agree."""
        now = _at(WEEKDAY, 9, 20, 30)
        cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        monitor = OperationalFeedMonitor(calendar=cal, alert_manager=AlertManager(sinks=[]))
        raw_snap = monitor.assess(collector_summary=_production_shape(now), collector_alive=True, now=now)
        self.assertTrue(raw_snap.reconciliation_caught_up)  # read from the flat keys directly
        fixed = monitor.assess(
            collector_summary=normalise_collector_summary(_production_shape(now)),
            collector_alive=True, now=now,
        )
        self.assertTrue(fixed.reconciliation_caught_up)


class CollectorProviderTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "status.jsonl")
        self.now = _at(WEEKDAY, 9, 20, 30)

    def tearDown(self):
        self._tmp.cleanup()

    def _provider(self):
        return CollectorStatusProvider(self.path, stale_seconds=15)

    def _write(self, summary, mtime):
        with open(self.path, "w", encoding="utf-8") as h:
            h.write(json.dumps({"event": "status", "status": summary}) + "\n")
        os.utime(self.path, (mtime.timestamp(), mtime.timestamp()))

    def test_missing_status_file_means_no_summary_and_not_alive(self):
        self.assertEqual(self._provider()(self.now), (None, False))

    def test_fresh_status_file_is_alive_and_returns_latest_summary(self):
        self._write(_production_shape(self.now), mtime=self.now - timedelta(seconds=5))
        summary, alive = self._provider()(self.now)
        self.assertTrue(alive)
        self.assertEqual(summary["reconciliation"]["caught_up"], True)

    def test_status_older_than_max_age_is_not_alive(self):
        age = COLLECTOR_STATUS_MAX_AGE_SECONDS + 1
        self._write(_production_shape(self.now), mtime=self.now - timedelta(seconds=age))
        _, alive = self._provider()(self.now)
        self.assertFalse(alive)

    def test_status_modified_in_the_future_is_not_alive(self):
        self._write(_production_shape(self.now), mtime=self.now + timedelta(seconds=30))
        _, alive = self._provider()(self.now)
        self.assertFalse(alive)

    def test_malformed_status_line_gives_no_summary(self):
        with open(self.path, "w", encoding="utf-8") as h:
            h.write("not json\n")
        summary, _ = self._provider()(self.now)
        self.assertIsNone(summary)


class ProbeTests(unittest.TestCase):
    def test_auth_probe_true_on_valid_session(self):
        auth = _FakeAuth(ok=True)
        self.assertTrue(kite_auth_probe(auth)())
        self.assertEqual(auth.calls, 1)

    def test_auth_probe_false_and_never_returns_exception_text(self):
        probe = kite_auth_probe(_FakeAuth(ok=False))
        result = probe()
        self.assertIs(result, False)
        self.assertNotIn(SECRET, repr(result))

    def test_database_probe_true_on_select_one(self):
        self.assertTrue(database_probe(_FakeConnection(result=(1,)))())

    def test_database_probe_false_on_unexpected_result(self):
        self.assertFalse(database_probe(_FakeConnection(result=(0,)))())

    def test_database_probe_false_on_query_failure(self):
        self.assertFalse(database_probe(_FakeConnection(fail=True))())


class ProductionCalendarAndLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.h = _Harness()
        self.addCleanup(self.h.close)

    def _assess(self, day, hh, mm, ss=0, *, obs_offset_s=0):
        obs = _at(day, hh, mm, ss)
        return self.h.gate.assess(observation_time=obs, now=obs + timedelta(seconds=1))

    def test_production_calendar_is_loaded_from_config_file(self):
        self.assertIsInstance(self.h.gate, PaperRunnerFeedGate)
        cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        self.assertTrue(cal.get_session(WEEKDAY).is_verified)

    def test_weekend_is_blocked_as_not_trading_without_incident(self):
        now = _at(WEEKEND, 9, 20, 30)
        self.h.write_status(_production_shape(now), mtime=now)
        decision = self.h.gate.assess(observation_time=_at(WEEKEND, 9, 20), now=now)
        self.assertFalse(decision.healthy)
        self.assertEqual(decision.reason_code, REASON_SESSION_NOT_TRADING)
        self.assertIsNone(decision.incident_kind)

    def test_listed_holiday_is_blocked_as_not_trading(self):
        with open(DEFAULT_CALENDAR_PATH, encoding="utf-8") as handle:
            raw = json.load(handle)
        holiday = next(e for e in raw["entries"] if e["session_type"] == "HOLIDAY")
        day = date.fromisoformat(holiday["trading_date"])
        now = _at(day, 9, 20, 30)
        self.h.write_status(_production_shape(now), mtime=now)
        decision = self.h.gate.assess(observation_time=_at(day, 9, 20), now=now)
        self.assertEqual(decision.reason_code, REASON_SESSION_NOT_TRADING)

    def test_date_outside_verified_range_is_unverified_and_fails_closed(self):
        day = date(2027, 1, 4)
        now = _at(day, 9, 20, 30)
        self.h.write_status(_production_shape(now), mtime=now)
        decision = self.h.gate.assess(observation_time=_at(day, 9, 20), now=now)
        self.assertEqual(decision.reason_code, REASON_SESSION_UNVERIFIED)

    def test_healthy_observation_in_verified_session_is_permitted(self):
        now = _at(WEEKDAY, 9, 20, 30)
        self.h.write_status(_production_shape(now), mtime=now)
        decision = self.h.gate.assess(observation_time=_at(WEEKDAY, 9, 20), now=now)
        self.assertTrue(decision.healthy, decision)

    def test_fresh_ticks_with_stale_one_minute_candles_block_the_gate(self):
        """Tick freshness alone does not catch a stalled candle stream; the existing candle check does."""
        now = _at(WEEKDAY, 9, 40, 30)
        summary = _production_shape(now, tick_age=2)
        summary["latest_1m_timestamp"] = _at(WEEKDAY, 9, 30).isoformat()  # minutes behind
        self.h.write_status(summary, mtime=now)
        decision = self.h.gate.assess(observation_time=_at(WEEKDAY, 9, 40), now=now)
        self.assertFalse(decision.healthy)
        # The existing monitor reports a stalled 1m candle as a stale feed (candle_1m_freshness).
        self.assertEqual(decision.reason_code, REASON_FEED_STALE)

    def test_invalid_kite_auth_blocks_processing(self):
        h = _Harness(auth_ok=False)
        self.addCleanup(h.close)
        now = _at(WEEKDAY, 9, 20, 30)
        h.write_status(_production_shape(now), mtime=now)
        decision = h.gate.assess(observation_time=_at(WEEKDAY, 9, 20), now=now)
        self.assertFalse(decision.healthy)
        self.assertEqual(decision.incident_type, "AUTH_INVALID")
        self.assertNotIn(SECRET, decision.detail)

    def test_database_probe_failure_blocks_processing(self):
        h = _Harness(db_ok=False)
        self.addCleanup(h.close)
        now = _at(WEEKDAY, 9, 20, 30)
        h.write_status(_production_shape(now), mtime=now)
        decision = h.gate.assess(observation_time=_at(WEEKDAY, 9, 20), now=now)
        self.assertFalse(decision.healthy)
        self.assertEqual(decision.incident_type, "DATABASE_UNAVAILABLE")

    def test_missing_collector_status_during_session_fails_closed(self):
        """No status means no reconciliation evidence, so the gate blocks. The gate checks reconciliation
        before feed health, so the incident is labelled RECONCILIATION_INCOMPLETE (a known limitation)."""
        decision = self.h.gate.assess(observation_time=_at(WEEKDAY, 9, 20), now=_at(WEEKDAY, 9, 20, 30))
        self.assertFalse(decision.healthy)
        self.assertEqual(decision.incident_type, "RECONCILIATION_INCOMPLETE")

    def test_incomplete_reconciliation_blocks_processing(self):
        now = _at(WEEKDAY, 9, 20, 30)
        self.h.write_status(_production_shape(now, caught_up=False), mtime=now)
        decision = self.h.gate.assess(observation_time=_at(WEEKDAY, 9, 20), now=now)
        self.assertFalse(decision.healthy)
        self.assertEqual(decision.incident_type, "RECONCILIATION_INCOMPLETE")

    def test_expired_kite_session_in_reconciliation_blocks_processing(self):
        now = _at(WEEKDAY, 9, 20, 30)
        self.h.write_status(_production_shape(now, session_expired=True), mtime=now)
        decision = self.h.gate.assess(observation_time=_at(WEEKDAY, 9, 20), now=now)
        self.assertFalse(decision.healthy)
        self.assertEqual(decision.incident_type, "AUTH_INVALID")


if __name__ == "__main__":
    unittest.main()
