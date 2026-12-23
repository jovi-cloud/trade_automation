"""PostgreSQL integration tests for the L10.4.2 feed-health gate.

These tests WRITE to the database, so they run only against the disposable verification database,
using the same guard as tests/test_paper_runner_integration.py:

    PAPER_RUNNER_TEST_DSN="host=127.0.0.1 port=55432 dbname=paper_test user=... password=..."

Requires migrations 006 to 009 applied to the disposable database. Without the variable the class
is skipped. Each test uses a fresh weekday session date, verified in the test calendar, so earlier
rows do not interfere.
"""

import os
import random
import unittest
import uuid
from dataclasses import replace
from decimal import Decimal
from datetime import date, datetime, timedelta

import psycopg

from src.backtest.costs import PointCostModel
from src.market_data.calendar import (
    SESSION_TYPE_HOLIDAY,
    VERIFICATION_VERIFIED,
    CalendarEntry,
    NseMarketCalendar,
)
from src.market_data.session import IST
from src.monitoring.alerts import AlertManager
from src.monitoring.health import OperationalFeedMonitor
from src.monitoring.paper_feed_gate import PaperRunnerFeedGate
from src.paper_trading import PaperSignal, simulate_paper_session
from src.paper_trading.errors import (
    FeedGateBlockedError,
    OutOfOrderObservationError,
    PaperTradingPersistenceError,
)
from src.paper_trading.feed_gate import STATUS_BLOCKED, GatedOutcome
from src.paper_trading.incremental import STATUS_DUPLICATE
from src.paper_trading.runner import PostgresPaperRunner
from tests.test_operational_monitoring_and_recovery import _healthy_summary
from tests.test_paper_incremental import _signature
from tests.test_paper_runner_integration import _bar, _connect, _db_results

DSN = os.getenv("PAPER_RUNNER_TEST_DSN")
HOLIDAY = date(2026, 11, 2)  # weekday marked as a holiday in the test calendar; never used as a session
VERIFIED_FROM = date(2000, 1, 1)
VERIFIED_TO = date(2026, 11, 30)


def _calendar():
    return NseMarketCalendar(
        entries=(CalendarEntry(trading_date=HOLIDAY, session_type=SESSION_TYPE_HOLIDAY,
                               source="L10.4.2 test", verification_status=VERIFICATION_VERIFIED),),
        verified_date_ranges=((VERIFIED_FROM, VERIFIED_TO),),
    )


class Clock:
    def __init__(self):
        self.now = None

    def __call__(self):
        return self.now


class Feed:
    """Controllable feed condition for the real L10.3 monitor. Defaults are healthy."""

    def __init__(self):
        self.connected = True
        self.tick_age = 2
        self.auth = True
        self.db = True
        self.reconciled = True
        self.alive = True

    def summary(self, now):
        if self.connected:
            s = _healthy_summary(now, tick_age_seconds=self.tick_age)
        else:
            s = _healthy_summary(now)
            s["connection_state"] = "DISCONNECTED"
            s["connected"] = False
        s["reconciliation"] = {"enabled": True, "caught_up": self.reconciled, "session_expired": False}
        return s


def _gate(feed):
    cal = _calendar()
    monitor = OperationalFeedMonitor(
        calendar=cal, alert_manager=AlertManager(sinks=[]),
        db_probe=lambda: feed.db, auth_probe=lambda: feed.auth,
    )
    return PaperRunnerFeedGate(
        calendar=cal, monitor=monitor,
        collector_provider=lambda now: (feed.summary(now), feed.alive),
    )


def _pick_session(conn):
    """A weekday session in the verified test range, not used by any earlier run."""
    rng = random.SystemRandom()
    while True:
        day = date(2000, 1, 3) + timedelta(days=rng.randrange(0, 8800))
        if day.weekday() >= 5 or day == HOLIDAY or day > date(2026, 11, 27):
            continue
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_runner_state WHERE session_date = %s", (day,))
            if cur.fetchone()[0] == 0:
                return day


def _bars(session):
    """Index-point scenario. Entry at minute 5 (09:20). Stop at minute 9 (low 80, stop 90)."""
    out = []
    for m in range(0, 5):
        out.append(_bar(session, m, 100, 101, 99, 100))
    out.append(_bar(session, 5, 100, 101, 99, 100))   # entry bar
    for m in range(6, 9):
        out.append(_bar(session, m, 100, 101, 99, 100))
    out.append(_bar(session, 9, 100, 100, 80, 85))     # stop hit
    for m in range(10, 14):
        out.append(_bar(session, m, 85, 86, 84, 85))
    return out


def _signal(session, signal_id):
    return PaperSignal(
        signal_id=signal_id, session_date=session, direction="LONG",
        signal_time=datetime(session.year, session.month, session.day, 9, 20, tzinfo=IST),
        stop_distance_points=Decimal("10"), target_distance_points=Decimal("50"),
    )


def _ts(session, minute):
    return datetime(session.year, session.month, session.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)


def _incidents(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT incident_kind, incident_type, status FROM paper_feed_incidents "
                    "WHERE session_date = %s ORDER BY incident_id", (session,))
        return cur.fetchall()


def _events(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT e.event_type, e.signal_key FROM paper_trade_events e "
                    "JOIN paper_positions p USING (signal_key) WHERE p.session_date = %s ORDER BY e.event_id", (session,))
        return cur.fetchall()


def _positions(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT signal_key, state FROM paper_positions WHERE session_date = %s", (session,))
        return cur.fetchall()


def _runner_row(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT last_processed_bar_time, run_status, feed_state, reconciliation_state "
                    "FROM paper_runner_state WHERE session_date = %s", (session,))
        return cur.fetchone()


def _decisions(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT d.decision, d.reason_code, d.feed_state FROM paper_signal_decisions d "
                    "JOIN paper_signals s USING (signal_key) WHERE s.session_date = %s", (session,))
        return cur.fetchall()


def _trades(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM paper_shadow_trades WHERE session_date = %s", (session,))
        return cur.fetchone()[0]


def _world(conn, session):
    """Everything an unhealthy feed must leave untouched (progress, positions, trades, events, decisions)."""
    return {
        "runner": _runner_row(conn, session)[:2],
        "positions": _positions(conn, session),
        "events": _events(conn, session),
        "decisions": _decisions(conn, session),
        "trades": _trades(conn, session),
    }


@unittest.skipUnless(DSN, "set PAPER_RUNNER_TEST_DSN to the disposable paper_test database")
class FeedGateIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.conn = _connect()
        self.session = _pick_session(self.conn)
        self.feed = Feed()
        self.clock = Clock()
        self.bars = _bars(self.session)
        # signal_key is a global primary key, so every test needs its own id
        self.sig = _signal(self.session, "sig-" + uuid.uuid4().hex[:16])
        self.cost = PointCostModel()
        self.runner = PostgresPaperRunner(self.conn, cost_model=self.cost, feed_gate=_gate(self.feed), clock=self.clock)

    def tearDown(self):
        # Only one session may hold an OPEN position at a time, so a test that leaves one open
        # would block every later test. Finalise this session at its last committed bar on a
        # fresh connection with a healthy feed. This uses only observed bars.
        try:
            conn = _connect()
            try:
                last = _runner_row(conn, self.session)
                if last is not None and last[0] is not None and any(
                        p[1] in ("OPEN", "RECONCILE_REQUIRED") for p in _positions(conn, self.session)):
                    bar = next(b for b in self.bars if b.timestamp == last[0])
                    clock = Clock()
                    clock.now = bar.timestamp + timedelta(seconds=1)
                    runner = PostgresPaperRunner(conn, cost_model=self.cost, feed_gate=_gate(Feed()), clock=clock)
                    runner.finalize_session(self.session, bar)
            finally:
                conn.close()
        finally:
            self.conn.close()

    def _at(self, bar):
        self.clock.now = bar.timestamp + timedelta(seconds=1)

    def _feed_bars(self, bars, runner=None):
        runner = runner or self.runner
        outcomes = []
        for bar in bars:
            self._at(bar)
            outcomes.append(runner.process_observation(bar))
        return outcomes

    def _simulator_signature(self):
        sim, _ = simulate_paper_session(session_date=self.session, signals=[self.sig],
                                        bars_1m=self.bars, cost_model=self.cost)
        return _signature(sim)

    def _register(self):
        self.clock.now = _ts(self.session, 20)  # after the signal time, inside the session
        self.assertTrue(self.runner.register_signal(self.sig))

    # ------------------------------------------------------------------ healthy

    def test_healthy_feed_permits_processing_and_matches_simulator(self):
        self._register()
        outcomes = self._feed_bars(self.bars)
        self.assertTrue(all(o.status != STATUS_BLOCKED for o in outcomes))
        self.assertEqual(_signature(_db_results(self.conn, self.session)), self._simulator_signature())
        self.assertEqual(_incidents(self.conn, self.session), [])
        self.assertTrue(all(d[2] == "HEALTHY" for d in _decisions(self.conn, self.session)))

    # ------------------------------------------------------------------ blocked feed conditions

    def test_stale_feed_blocks_entry_and_recovers_to_simulator_result(self):
        self._register()
        self._feed_bars(self.bars[:5])
        before = _world(self.conn, self.session)
        self.feed.tick_age = 25
        out = self._feed_bars(self.bars[5:6])[0]
        self.assertIsInstance(out, GatedOutcome)
        self.assertEqual(out.reason_code, "FEED_STALE")
        self.assertEqual(_world(self.conn, self.session)["decisions"], before["decisions"])
        self.assertEqual(_positions(self.conn, self.session), [])
        self.assertEqual(_incidents(self.conn, self.session), [("FEED_HEALTH", "FEED_STALE", "OPEN")])
        self.assertEqual(_runner_row(self.conn, self.session)[0], self.bars[4].timestamp)
        self.feed.tick_age = 2
        self._feed_bars(self.bars[5:])
        self.assertEqual(_signature(_db_results(self.conn, self.session)), self._simulator_signature())
        self.assertEqual(_incidents(self.conn, self.session), [("FEED_HEALTH", "FEED_STALE", "RESOLVED")])

    def test_disconnected_feed_blocks_processing(self):
        self._register()
        self._feed_bars(self.bars[:5])
        self.feed.connected = False
        out = self._feed_bars(self.bars[5:6])[0]
        self.assertEqual(out.reason_code, "FEED_DISCONNECTED")
        self.assertEqual(_positions(self.conn, self.session), [])
        self.assertEqual(_incidents(self.conn, self.session), [("FEED_HEALTH", "FEED_DISCONNECTED", "OPEN")])
        self.feed.connected = True
        self._feed_bars(self.bars[5:])
        self.assertEqual(_signature(_db_results(self.conn, self.session)), self._simulator_signature())

    def test_authentication_failure_blocks_processing(self):
        self._register()
        self._feed_bars(self.bars[:5])
        self.feed.auth = False
        out = self._feed_bars(self.bars[5:6])[0]
        self.assertEqual(out.reason_code, "AUTH_INVALID")
        self.assertEqual(_incidents(self.conn, self.session), [("FEED_HEALTH", "AUTH_INVALID", "OPEN")])
        self.assertEqual(_runner_row(self.conn, self.session)[0], self.bars[4].timestamp)
        self.feed.auth = True
        self._feed_bars(self.bars[5:])
        self.assertEqual(_signature(_db_results(self.conn, self.session)), self._simulator_signature())

    def test_reconciliation_incomplete_blocks_processing(self):
        self._register()
        self._feed_bars(self.bars[:5])
        self.feed.reconciled = False
        out = self._feed_bars(self.bars[5:6])[0]
        self.assertEqual(out.reason_code, "RECONCILIATION_INCOMPLETE")
        self.assertEqual(_incidents(self.conn, self.session),
                         [("RECONCILIATION", "RECONCILIATION_INCOMPLETE", "OPEN")])
        self.feed.reconciled = True
        self._feed_bars(self.bars[5:])
        self.assertEqual(_signature(_db_results(self.conn, self.session)), self._simulator_signature())

    def test_database_probe_failure_blocks_and_records_incident(self):
        # The probe reports the database unavailable while the database itself is reachable, so
        # the incident can be persisted. A real outage cannot persist it (see the next test).
        self._register()
        self._feed_bars(self.bars[:5])
        self.feed.db = False
        out = self._feed_bars(self.bars[5:6])[0]
        self.assertEqual(out.reason_code, "DB_UNAVAILABLE")
        self.assertEqual(_incidents(self.conn, self.session), [("FEED_HEALTH", "DATABASE_UNAVAILABLE", "OPEN")])
        self.assertEqual(_runner_row(self.conn, self.session)[0], self.bars[4].timestamp)

    def test_database_outage_fails_safely_and_resumes_after_reconnect(self):
        self._register()
        self._feed_bars(self.bars[:5])
        before = _world(self.conn, self.session)
        self.conn.close()  # the database connection is lost during the next observation
        self._at(self.bars[5])
        with self.assertRaises(PaperTradingPersistenceError):
            self.runner.process_observation(self.bars[5])
        fresh = _connect()
        try:
            self.assertEqual(_world(fresh, self.session), before)
            self.assertEqual(_incidents(fresh, self.session), [])
            runner = PostgresPaperRunner(fresh, cost_model=self.cost, feed_gate=_gate(self.feed), clock=self.clock)
            self._feed_bars(self.bars[5:], runner=runner)
            self.assertEqual(_signature(_db_results(fresh, self.session)), self._simulator_signature())
        finally:
            fresh.close()

    # ------------------------------------------------------------------ calendar

    def test_holiday_and_off_hours_are_blocked_without_incidents(self):
        holiday_bar = _bar(HOLIDAY, 5, 100, 101, 99, 100)
        self.clock.now = holiday_bar.timestamp + timedelta(seconds=1)
        out = self.runner.process_observation(holiday_bar)
        self.assertEqual(out.reason_code, "SESSION_NOT_TRADING")
        self.assertEqual(_incidents(self.conn, HOLIDAY), [])
        self.assertEqual(_trades(self.conn, HOLIDAY), 0)
        self.assertEqual(_runner_row(self.conn, HOLIDAY)[:2], (None, "ACTIVE"))

        early = datetime(self.session.year, self.session.month, self.session.day, 8, 0, tzinfo=IST)
        early_bar = replace(_bar(self.session, 0, 100, 101, 99, 100), timestamp=early)
        self.clock.now = early + timedelta(seconds=1)
        out = self.runner.process_observation(early_bar)
        self.assertEqual(out.reason_code, "OUTSIDE_SESSION")
        self.assertEqual(_incidents(self.conn, self.session), [])

    # ------------------------------------------------------------------ open positions and recovery

    def test_open_position_survives_outage_and_exits_only_from_observed_bars(self):
        self._register()
        self._feed_bars(self.bars[:6])  # entry at minute 5 is committed
        self.assertEqual(_positions(self.conn, self.session)[0][1], "OPEN")
        self.feed.tick_age = 25
        self._feed_bars(self.bars[6:9])  # outage over the approach; the stop bar is at minute 9
        self.assertEqual(_positions(self.conn, self.session)[0][1], "RECONCILE_REQUIRED")
        self.assertEqual(_trades(self.conn, self.session), 0)
        self.assertNotIn("EXIT", [e[0] for e in _events(self.conn, self.session)])
        self.feed.tick_age = 2
        self._feed_bars(self.bars[6:])  # replay from the last committed observation
        self.assertEqual(_signature(_db_results(self.conn, self.session)), self._simulator_signature())
        types = [e[0] for e in _events(self.conn, self.session)]
        self.assertEqual(types.count("ENTRY"), 1)
        self.assertEqual(types.count("RECONCILE_REQUIRED"), 1)
        self.assertEqual(types.count("RECONCILED"), 1)
        self.assertEqual(types.count("EXIT"), 1)
        self.assertEqual(_trades(self.conn, self.session), 1)

    def test_repeated_health_checks_do_not_duplicate_incidents_or_events(self):
        self._register()
        self._feed_bars(self.bars[:6])
        self.feed.tick_age = 25
        for _ in range(5):
            self._feed_bars(self.bars[6:7])
        self.assertEqual(_incidents(self.conn, self.session), [("FEED_HEALTH", "FEED_STALE", "OPEN")])
        types = [e[0] for e in _events(self.conn, self.session)]
        self.assertEqual(types.count("RECONCILE_REQUIRED"), 1)
        self.assertEqual(_runner_row(self.conn, self.session)[0], self.bars[5].timestamp)

    def test_recovery_resumes_from_last_committed_observation_without_duplicates(self):
        self._register()
        self._feed_bars(self.bars[:6])
        committed = _runner_row(self.conn, self.session)[0]
        self.feed.tick_age = 25
        self._feed_bars(self.bars[6:9])
        self.assertEqual(_runner_row(self.conn, self.session)[0], committed)
        self.feed.tick_age = 2
        # Resume from the last committed observation: the first replayed bar is a duplicate, nothing is written.
        outcomes = self._feed_bars(self.bars[5:])
        self.assertEqual(outcomes[0].status, STATUS_DUPLICATE)
        # An observation older than the last committed one is refused, never applied.
        with self.assertRaises(OutOfOrderObservationError):
            self._feed_bars(self.bars[:1])
        self.assertEqual(_signature(_db_results(self.conn, self.session)), self._simulator_signature())
        self.assertEqual(len(_decisions(self.conn, self.session)), 1)
        self.assertEqual(_trades(self.conn, self.session), 1)

    def test_finalise_is_gated_and_position_is_not_closed_by_data_end(self):
        self._register()
        self._feed_bars(self.bars[:6])
        self.feed.tick_age = 25
        last = self.bars[5]
        self.clock.now = last.timestamp + timedelta(seconds=1)
        out = self.runner.finalize_session(self.session, last)
        self.assertEqual(out.reason_code, "FEED_STALE")
        self.assertEqual(_positions(self.conn, self.session)[0][1], "RECONCILE_REQUIRED")
        self.assertEqual(_trades(self.conn, self.session), 0)
        self.assertEqual(_runner_row(self.conn, self.session)[1], "ACTIVE")

    def test_signal_registration_is_refused_when_feed_unhealthy(self):
        self.feed.tick_age = 25
        self.clock.now = _ts(self.session, 20)
        with self.assertRaises(FeedGateBlockedError) as ctx:
            self.runner.register_signal(self.sig)
        self.assertEqual(ctx.exception.reason_code, "FEED_STALE")
        self.assertEqual(_incidents(self.conn, self.session), [("FEED_HEALTH", "FEED_STALE", "OPEN")])
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_signals WHERE session_date = %s", (self.session,))
            self.assertEqual(cur.fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
