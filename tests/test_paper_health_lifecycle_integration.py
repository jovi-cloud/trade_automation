"""PostgreSQL lifecycle tests for the L10.4.4 production health wiring.

These WRITE to the database, so they run only against the disposable paper_test database
(PAPER_RUNNER_TEST_DSN). They use the PRODUCTION feed gate builder and the PRODUCTION calendar
(config/nse_calendar.json). The collector status file and the Kite auth are labelled test doubles,
because no live collector or Kite session exists in this environment.

Scenario (index points, LONG, stop 10, target 50, zero cost model):
signal 09:20; entry at bar 09:20 open 100; the stop is hit at bar 09:24 (low 80).
Bars 09:21 and 09:22 are blocked by a stale feed. They are re-delivered from reconciled history after
recovery, so nothing is invented.
"""

import json
import os
import random
import tempfile
import unittest
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg

from src.backtest.costs import PointCostModel
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.market_data.session import IST
from src.monitoring.alerts import AlertManager
from src.monitoring.paper_health_providers import build_paper_feed_gate
from src.paper_trading.daily_report import STATUS_BLOCKED, build_report
from src.paper_trading.errors import OutOfOrderObservationError, PaperTradingPersistenceError
from src.paper_trading.feed_gate import STATUS_BLOCKED as OUTCOME_BLOCKED
from src.paper_trading.models import PaperSignal
from src.paper_trading.runner import PostgresPaperRunner
from tests.test_paper_health_providers import _FakeAuth, _production_shape
from tests.test_paper_runner_integration import _bar, _connect

DSN = os.getenv("PAPER_RUNNER_TEST_DSN")
D = Decimal


class _Clock:
    def __init__(self):
        self.now = None

    def __call__(self):
        return self.now


class _Feed:
    """Labelled test double for the collector status file. Writes a real JSONL status file."""

    def __init__(self, path):
        self.path = path
        self.tick_age = 2
        self.caught_up = True

    def publish(self, at, *, tick_age=None):
        summary = _production_shape(at, tick_age=self.tick_age if tick_age is None else tick_age,
                                   caught_up=self.caught_up)
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"event": "status", "status": summary}) + "\n")
        os.utime(self.path, (at.timestamp(), at.timestamp()))


def _pick_production_session(conn, calendar):
    """A verified trading weekday from the production calendar, unused by earlier runs."""
    rng = random.SystemRandom()
    while True:
        day = date(2024, 1, 1) + timedelta(days=rng.randrange(0, 1000))
        session = calendar.get_session(day)
        if not (session.is_verified and session.is_trading_day):
            continue
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_runner_state WHERE session_date = %s", (day,))
            if cur.fetchone()[0] == 0:
                return day


def _ts(day, minute):
    return datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)


def _scenario_bars(day):
    bars = [_bar(day, m, 100, 101, 99, 100) for m in range(0, 5)]
    bars.append(_bar(day, 5, 100, 101, 99, 100))  # 09:20 entry bar
    bars.append(_bar(day, 6, 100, 101, 99, 100))  # 09:21 (blocked during the outage)
    bars.append(_bar(day, 7, 100, 101, 99, 100))  # 09:22 (blocked during the outage)
    bars.append(_bar(day, 8, 100, 101, 99, 100))  # 09:23
    bars.append(_bar(day, 9, 100, 100, 80, 85))   # 09:24 stop hit (low 80 <= stop 90)
    return bars


class ProductionHealthLifecycleTests(unittest.TestCase):
    def setUp(self):
        if not DSN:
            self.skipTest("set PAPER_RUNNER_TEST_DSN to the disposable paper_test database")
        self.conn = _connect()
        self.calendar = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        self.day = _pick_production_session(self.conn, self.calendar)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.feed = _Feed(os.path.join(self.tmp.name, "nifty_collector_status.jsonl"))
        self.auth = _FakeAuth(ok=True)
        self.clock = _Clock()
        self.signal = PaperSignal(
            signal_id=f"L1044-{uuid.uuid4().hex[:12]}", session_date=self.day, direction="LONG",
            signal_time=_ts(self.day, 5), stop_distance_points=D("10"), target_distance_points=D("50"),
        )
        self.bars = _scenario_bars(self.day)

    def tearDown(self):
        # Test cleanup only, disposable database only. Close any position this test left open, through
        # a HEALTHY gate, so the reconciliation/recovery rules apply normally. Otherwise the leftover
        # position blocks later tests through the one-open-position rule.
        self.feed.tick_age = 2
        self.feed.caught_up = True
        self.auth.ok = True
        self.clock.now = self.bars[-1].timestamp + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        cleanup = self._runner()
        for bar in self.bars:  # replay what was not committed; already committed bars are skipped
            try:
                self._observe(cleanup, bar)
            except OutOfOrderObservationError:
                continue
        cleanup.finalize_session(self.day, self.bars[-1])
        self.conn.close()

    def _runner(self, *, auth_ok=None, connection=None):
        conn = connection or self.conn
        if auth_ok is not None:
            self.auth.ok = auth_ok
        gate = build_paper_feed_gate(
            connection=conn, status_log_path=self.feed.path, auth_service=self.auth,
            alert_manager=AlertManager(sinks=[]),
        )
        return PostgresPaperRunner(conn, cost_model=PointCostModel(), feed_gate=gate, clock=self.clock)

    def _observe(self, runner, bar):
        self.clock.now = bar.timestamp + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        return runner.process_observation(bar)

    def _state(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT state FROM paper_positions WHERE session_date = %s", (self.day,))
            rows = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT count(*) FROM paper_shadow_trades WHERE session_date = %s", (self.day,))
            trades = cur.fetchone()[0]
            cur.execute(
                "SELECT incident_type, status FROM paper_feed_incidents WHERE session_date = %s "
                "ORDER BY incident_id", (self.day,))
            incidents = cur.fetchall()
            cur.execute(
                "SELECT event_type FROM paper_trade_events e JOIN paper_positions p ON p.signal_key = e.signal_key "
                "WHERE p.session_date = %s ORDER BY e.event_id", (self.day,))
            events = [r[0] for r in cur.fetchall()]
        return rows, trades, incidents, events

    def test_healthy_session_registers_and_processes_eligible_bars(self):
        runner = self._runner()
        self.feed.publish(_ts(self.day, 5) + timedelta(seconds=1))
        self.clock.now = _ts(self.day, 5) + timedelta(seconds=1)
        self.assertTrue(runner.register_signal(self.signal))
        for bar in self.bars[:6]:
            outcome = self._observe(runner, bar)
            self.assertNotEqual(getattr(outcome, "status", None), OUTCOME_BLOCKED)
        states, trades, incidents, _ = self._state()
        self.assertEqual(states, ["OPEN"])
        self.assertEqual(trades, 0)
        self.assertEqual(incidents, [])

    def test_stale_feed_blocks_observations_and_puts_open_position_into_reconcile_required(self):
        runner = self._runner()
        self.clock.now = _ts(self.day, 5) + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        runner.register_signal(self.signal)
        for bar in self.bars[:6]:
            self._observe(runner, bar)
        self.feed.tick_age = 60  # tick stream stale beyond the 15 s threshold
        blocked = self._observe(runner, self.bars[6])
        self.assertEqual(blocked.status, OUTCOME_BLOCKED)
        states, trades, incidents, events = self._state()
        self.assertEqual(states, ["RECONCILE_REQUIRED"])
        self.assertEqual(trades, 0, "no exit may be invented for a blocked observation")
        self.assertEqual(incidents, [("FEED_STALE", "OPEN")])
        self.assertIn("RECONCILE_REQUIRED", events)

    def test_recovery_needs_healthy_evidence_and_reconciled_bars_complete_the_trade(self):
        runner = self._runner()
        self.clock.now = _ts(self.day, 5) + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        runner.register_signal(self.signal)
        for bar in self.bars[:6]:
            self._observe(runner, bar)
        self.feed.tick_age = 60
        self._observe(runner, self.bars[6])  # blocked
        self.feed.tick_age = 2  # healthy evidence returns
        for bar in self.bars[6:]:  # reconciled bars re-delivered in order
            self._observe(runner, bar)
        states, trades, incidents, events = self._state()
        self.assertEqual(trades, 1)
        self.assertEqual(incidents, [("FEED_STALE", "RESOLVED")])
        self.assertIn("RECONCILED", events)
        self.assertEqual(states, ["CLOSED"])

    def test_invalid_kite_auth_blocks_processing_with_auth_incident(self):
        runner = self._runner()
        self.clock.now = _ts(self.day, 5) + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        runner.register_signal(self.signal)
        self.auth.ok = False
        blocked = self._runner(auth_ok=False)  # same database, auth now invalid
        outcome = blocked.process_observation(self.bars[0])
        self.assertEqual(outcome.status, OUTCOME_BLOCKED)
        _, _, incidents, _ = self._state()
        self.assertEqual(incidents, [("AUTH_INVALID", "OPEN")])

    def test_incomplete_reconciliation_blocks_processing(self):
        runner = self._runner()
        self.clock.now = _ts(self.day, 5) + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        runner.register_signal(self.signal)  # healthy at registration
        self.feed.caught_up = False  # historical reconciliation falls behind
        self.feed.publish(self.clock.now)
        outcome = runner.process_observation(self.bars[0])
        self.assertEqual(outcome.status, OUTCOME_BLOCKED)
        _, _, incidents, _ = self._state()
        self.assertEqual(incidents, [("RECONCILIATION_INCOMPLETE", "OPEN")])

    def test_database_probe_failure_is_recorded_and_fails_closed(self):
        class _DownProbeConnection:
            """Probe fails, writes still go to the real database: the block is recorded."""

            def __init__(self, real):
                self._real = real

            def cursor(self):
                class _Bad:
                    def __enter__(_s):
                        return _s

                    def __exit__(_s, *exc):
                        return False

                    def execute(_s, sql):
                        raise RuntimeError("probe failure")

                    def fetchone(_s):
                        return None

                return _Bad()

            def __getattr__(self, name):
                return getattr(self._real, name)

        runner = self._runner()
        self.clock.now = _ts(self.day, 5) + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        runner.register_signal(self.signal)
        probe_down = build_paper_feed_gate(
            connection=_DownProbeConnection(self.conn), status_log_path=self.feed.path,
            auth_service=self.auth, alert_manager=AlertManager(sinks=[]),
        )
        down_runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel(),
                                          feed_gate=probe_down, clock=self.clock)
        outcome = down_runner.process_observation(self.bars[0])
        self.assertEqual(outcome.status, OUTCOME_BLOCKED)
        _, _, incidents, _ = self._state()
        self.assertEqual(incidents, [("DATABASE_UNAVAILABLE", "OPEN")])

    def test_closed_database_connection_fails_closed_without_writing(self):
        other = _connect()
        runner = self._runner(connection=other)
        self.clock.now = _ts(self.day, 5) + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        runner.register_signal(self.signal)
        other.close()
        with self.assertRaises(PaperTradingPersistenceError):
            runner.process_observation(self.bars[0])
        _, trades, incidents, _ = self._state()
        self.assertEqual(trades, 0)
        self.assertEqual(incidents, [])

    def test_unresolved_incident_prevents_final_status_and_finalisation(self):
        runner = self._runner()
        self.clock.now = _ts(self.day, 5) + timedelta(seconds=1)
        self.feed.publish(self.clock.now)
        runner.register_signal(self.signal)
        for bar in self.bars[:6]:
            self._observe(runner, bar)
        self.feed.tick_age = 60
        self._observe(runner, self.bars[6])
        # The last COMMITTED observation is 09:20 (bars[5]); the blocked 09:21 bar was never committed.
        outcome = runner.finalize_session(self.day, self.bars[5])
        self.assertEqual(outcome.status, OUTCOME_BLOCKED)
        report = build_report(self.conn, self.day)
        self.assertEqual(report.status, STATUS_BLOCKED)


if __name__ == "__main__":
    unittest.main()
