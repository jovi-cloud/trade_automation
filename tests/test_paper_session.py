"""L10.4.5 C1-C4: controlled NIFTY shadow session on the disposable paper_test database.

Bars are inserted progressively, as a live collector would write them, and each poll runs at its
own clock with its own feed status. No collector is started and no production database is used.
Operator-style signals are registered only inside these tests, to exercise the lifecycle.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import random
import tempfile
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

import psycopg

from src.backtest.costs import PointCostModel
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.market_data.models import MarketBar
from src.market_data.session import IST
from src.monitoring import paper_session_cli
from src.monitoring.alerts import AlertManager
from src.monitoring.lock import SingleInstanceCollectorLock
from src.monitoring.paper_health_providers import build_paper_feed_gate
from src.monitoring.paper_session import (
    STATUS_FINALISED,
    STATUS_HALTED_DATABASE,
    STATUS_NOT_DUE,
    STATUS_RUNNING,
    STATUS_STOPPED_RESUMABLE,
    STATUS_WAITING_FOR_FEED,
    PaperSession,
    SessionRefused,
    missing_interval,
    read_completed_bars,
    resolve_session_window,
)
from src.monitoring.paper_test_connection import PAPER_TEST_TARGET
from src.paper_trading.models import PaperSignal
from src.paper_trading.runner import PostgresPaperRunner
from tests.test_paper_health_providers import _FakeAuth, _production_shape

DSN = os.getenv("PAPER_RUNNER_TEST_DSN")
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _connect():
    """Refuse anything but the disposable paper_test database, before any write."""
    conn = psycopg.connect(DSN, autocommit=True, connect_timeout=10)
    info = conn.info
    if info.dbname != "paper_test" or info.host not in ("127.0.0.1", "localhost") or info.port != 55432:
        conn.close()
        raise RuntimeError("refusing: only paper_test on 127.0.0.1:55432 is allowed")
    return conn


def _at(day: date, minute: int) -> datetime:
    """Candle open time for a 1m bar: 09:15 + minute, IST."""
    return datetime(day.year, day.month, day.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)


def _bar(day: date, minute: int, price: int = 100, *, complete: bool = True) -> MarketBar:
    return MarketBar(
        symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=_at(day, minute),
        open=D(str(price)), high=D(str(price + 1)), low=D(str(price - 1)), close=D(str(price)),
        volume=0, source="historical_csv", is_complete=complete, volume_status="UNAVAILABLE",
    )


def _insert(conn, bars) -> None:
    with conn.cursor() as cur:
        for bar in bars:
            cur.execute(
                "INSERT INTO market_bars (symbol, timeframe, bar_time, open, high, low, close, volume, "
                "volume_status, source, is_complete) VALUES ('NIFTY', '1m', %s, %s, %s, %s, %s, 0, "
                "'UNAVAILABLE', 'historical_csv', %s) ON CONFLICT DO NOTHING",
                (bar.timestamp, bar.open, bar.high, bar.low, bar.close, bar.is_complete),
            )


class _Clock:
    def __init__(self, now: datetime):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class _Feed:
    """Labelled test double for the collector status file. Writes a real JSONL status file."""

    def __init__(self, path: str):
        self.path = path

    def publish(self, at: datetime, *, healthy: bool = True) -> None:
        summary = _production_shape(at, tick_age=2 if healthy else 600, caught_up=True)
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"event": "status", "status": summary}) + "\n")
        os.utime(self.path, (at.timestamp(), at.timestamp()))


def _pick_day(conn, calendar, exclude: date | None = None) -> date:
    """A verified trading weekday with no bars and no runner state in the disposable database."""
    rng = random.SystemRandom()
    while True:
        day = date(2024, 1, 1) + timedelta(days=rng.randrange(0, 1000))
        if day == exclude:
            continue
        session = calendar.get_session(day)
        if not (session.is_verified and session.is_trading_day):
            continue
        with conn.cursor() as cur:
            cur.execute("SELECT (SELECT count(*) FROM market_bars b WHERE b.bar_time::date = %s) + "
                        "(SELECT count(*) FROM paper_runner_state WHERE session_date = %s)", (day, day))
            if cur.fetchone()[0] == 0:
                return day


class _Harness(unittest.TestCase):
    def setUp(self):
        if not DSN:
            self.skipTest("set PAPER_RUNNER_TEST_DSN to the disposable paper_test database")
        self.conn = _connect()
        self.addCleanup(self.conn.close)
        self.calendar = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        self.day = _pick_day(self.conn, self.calendar)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.feed = _Feed(os.path.join(self.tmp.name, "nifty_collector_status.jsonl"))
        self.auth = _FakeAuth(ok=True)
        self.clock = _Clock(_at(self.day, 1))
        self.window = resolve_session_window(self.calendar, self.day, today=self.day)
        self.addCleanup(self._drain_open_sessions)  # runs first: closes what this test left open

    def _drain_open_sessions(self):
        """Test cleanup on paper_test only: close any position left open, through a HEALTHY gate."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT DISTINCT session_date FROM paper_positions "
                        "WHERE state IN ('OPEN', 'RECONCILE_REQUIRED') ORDER BY 1")
            days = [row[0] for row in cur.fetchall()]
        for day in days:
            window = resolve_session_window(self.calendar, day, today=day)
            clock = _Clock(window.finalise_not_before + timedelta(minutes=1))
            self.feed.publish(clock.now)
            gate = build_paper_feed_gate(connection=self.conn, status_log_path=self.feed.path,
                                         auth_service=self.auth, alert_manager=AlertManager(sinks=[]))
            runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel(), feed_gate=gate, clock=clock)
            session = PaperSession(connection=self.conn, runner=runner, window=window, clock=clock,
                                   target=PAPER_TEST_TARGET)
            session.step()
            session.finalise_if_due()

    def _runner(self, *, conn=None, fault=None):
        gate = build_paper_feed_gate(connection=conn or self.conn, status_log_path=self.feed.path,
                                     auth_service=self.auth, alert_manager=AlertManager(sinks=[]))
        return PostgresPaperRunner(conn or self.conn, cost_model=PointCostModel(), feed_gate=gate,
                                   clock=self.clock, fault_hook=fault)

    def _session(self, *, conn=None, fault=None):
        conn = conn or self.conn
        return PaperSession(connection=conn, runner=self._runner(conn=conn, fault=fault),
                            window=self.window, clock=self.clock, target=PAPER_TEST_TARGET)

    def _poll(self, session, *, at_minute: int, healthy: bool = True):
        """One live poll: the clock moves to just after ``at_minute``'s candle and the feed reports."""
        self.clock.now = _at(self.day, at_minute) + timedelta(seconds=61)
        self.feed.publish(self.clock.now, healthy=healthy)
        return session.step()

    def _scalar(self, sql, params=()):
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()[0]

    def _run_status(self, day=None):
        with self.conn.cursor() as cur:
            cur.execute("SELECT run_status FROM paper_runner_state WHERE session_date = %s", (day or self.day,))
            row = cur.fetchone()
        return row[0] if row else None


class SessionWindowTests(unittest.TestCase):
    """C3 lifecycle gating that needs no database."""

    @classmethod
    def setUpClass(cls):
        cls.calendar = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)

    def test_valid_trading_day_has_cutoff_and_session_boundaries(self):
        day = date(2026, 12, 7)
        window = resolve_session_window(self.calendar, day, today=day)
        self.assertEqual((window.eod_cutoff_at.hour, window.eod_cutoff_at.minute), (15, 10))
        self.assertEqual((window.open_at.hour, window.open_at.minute), (9, 15))
        self.assertEqual(window.eod_cutoff_at.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(window.finalise_not_before, window.close_at)

    def test_live_session_must_be_for_today(self):
        with self.assertRaises(SessionRefused) as ctx:
            resolve_session_window(self.calendar, date(2026, 12, 7), today=date(2026, 12, 8))
        self.assertEqual(ctx.exception.reason_code, "SESSION_NOT_TODAY")

    def test_weekend_holiday_and_unverified_dates_are_refused(self):
        holiday = None
        probe = date(2026, 1, 1)
        while holiday is None and probe.year == 2026:
            session = self.calendar.get_session(probe)
            if session.session_type == "HOLIDAY" and session.is_verified and probe.weekday() < 5:
                holiday = probe
            probe += timedelta(days=1)
        self.assertIsNotNone(holiday, "calendar must contain a verified 2026 weekday holiday")
        cases = {"weekend": date(2026, 12, 12), "unverified_2027": date(2027, 1, 4), "holiday": holiday}
        for label, day in cases.items():
            with self.subTest(case=label), self.assertRaises(SessionRefused):
                resolve_session_window(self.calendar, day, today=day)

    def test_missing_interval_detects_gaps_and_ignores_contiguous_bars(self):
        day = date(2026, 12, 7)
        self.assertIsNone(missing_interval(_at(day, 0), _at(day, 1)))
        self.assertEqual(missing_interval(_at(day, 0), _at(day, 3)), (_at(day, 1), _at(day, 3)))


class CliRefusalTests(unittest.TestCase):
    """Refusals that happen before any startup check or database connection."""

    def test_cli_refuses_a_non_today_session_before_any_startup_check(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = paper_session_cli.main(
                ["--run", "--session-date", "2026-12-07"],
                clock=lambda: datetime(2026, 12, 8, 10, 0, tzinfo=IST),
                connection_factory=lambda: self.fail("no connection may be opened"),
            )
        self.assertEqual(code, 3)
        self.assertIn("SESSION_NOT_TODAY", out.getvalue())

    def test_cli_refuses_a_weekend_session_with_the_calendar_reason(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = paper_session_cli.main(
                ["--run", "--session-date", "2026-12-12"],
                clock=lambda: datetime(2026, 12, 12, 10, 0, tzinfo=IST),
                connection_factory=lambda: self.fail("no connection may be opened"),
            )
        self.assertEqual(code, 3)
        self.assertRegex(out.getvalue(), r"SESSION_(NOT_TRADING|UNVERIFIED)")


class ReaderAndOrderingTests(_Harness):
    """C1: observation source, completeness, session boundaries and deterministic order."""

    def test_reader_returns_only_complete_bars_inside_the_session_in_order(self):
        _insert(self.conn, [_bar(self.day, m) for m in (0, 1)] + [_bar(self.day, 2, complete=False)]
                + [_bar(self.day, m) for m in (3, 4)])
        _insert(self.conn, [_bar(self.day, -10)])  # before the open: outside the window
        bars = read_completed_bars(self.conn, self.window, from_time=None)
        self.assertEqual([b.timestamp for b in bars], [_at(self.day, 0), _at(self.day, 1)])
        self.assertTrue(all(b.timestamp.utcoffset() == timedelta(hours=5, minutes=30) for b in bars))

    def test_bars_are_processed_in_chronological_order_regardless_of_insert_order(self):
        _insert(self.conn, [_bar(self.day, m) for m in (4, 2, 0, 3, 1)])
        self.clock.now = _at(self.day, 6)
        self.feed.publish(self.clock.now)
        result = self._session().step()
        self.assertEqual(result.status, STATUS_RUNNING)
        self.assertEqual(result.processed, 5)
        self.assertEqual(result.cursor, _at(self.day, 4))
        self.assertEqual(self._scalar("SELECT last_processed_bar_time FROM paper_runner_state WHERE session_date=%s",
                                      (self.day,)), _at(self.day, 4))


class GapAndFeedTests(_Harness):
    """C2: gaps recorded without invention, stale feed waits, no fabricated exits."""

    def test_missing_candles_are_recorded_as_a_gap_and_no_bar_is_created(self):
        _insert(self.conn, [_bar(self.day, 0), _bar(self.day, 1), _bar(self.day, 4)])
        self.clock.now = _at(self.day, 6)
        self.feed.publish(self.clock.now)
        result = self._session().step()
        self.assertEqual(result.status, STATUS_RUNNING)
        self.assertEqual(result.gaps_recorded, 1)
        self.assertEqual(self._scalar("SELECT count(*) FROM market_bars WHERE bar_time::date = %s", (self.day,)), 3)
        row = self._scalar(
            "SELECT status FROM paper_feed_incidents WHERE session_date=%s AND incident_type='CANDLE_GAP'",
            (self.day,))
        self.assertEqual(row, "RESOLVED")
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_trade_events e JOIN paper_positions p "
                                      "USING (signal_key) WHERE p.session_date=%s", (self.day,)), 0)

    def test_gap_recording_is_idempotent_across_repeated_steps(self):
        _insert(self.conn, [_bar(self.day, 0), _bar(self.day, 3)])
        self.clock.now = _at(self.day, 5)
        self.feed.publish(self.clock.now)
        session = self._session()
        session.step()
        session.step()
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_feed_incidents WHERE session_date=%s "
                                      "AND incident_type='CANDLE_GAP'", (self.day,)), 1)

    def test_stale_feed_waits_without_advancing_then_resumes_in_order(self):
        _insert(self.conn, [_bar(self.day, 0), _bar(self.day, 1)])
        session = self._session()
        self.assertEqual(self._poll(session, at_minute=1).cursor, _at(self.day, 1))

        _insert(self.conn, [_bar(self.day, 2)])
        waiting = self._poll(session, at_minute=2, healthy=False)
        self.assertEqual(waiting.status, STATUS_WAITING_FOR_FEED)
        self.assertEqual(waiting.cursor, _at(self.day, 1))  # not advanced past the blocked bar

        resumed = self._poll(session, at_minute=2)
        self.assertEqual(resumed.status, STATUS_RUNNING)
        self.assertEqual(resumed.cursor, _at(self.day, 2))

    def test_database_failure_aborts_the_transaction_and_preserves_the_cursor(self):
        _insert(self.conn, [_bar(self.day, 0), _bar(self.day, 1), _bar(self.day, 2)])
        self.clock.now = _at(self.day, 3)
        self.feed.publish(self.clock.now)
        fired = {"count": 0}

        def failing_fault(point):
            if point == "after_observe":
                fired["count"] += 1
                raise psycopg.OperationalError("simulated database failure before commit")

        session = self._session(fault=failing_fault)
        result = session.step()
        self.assertEqual(result.status, STATUS_HALTED_DATABASE)
        self.assertEqual(fired["count"], 1)
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_runner_state WHERE session_date=%s "
                                      "AND last_processed_bar_time IS NOT NULL", (self.day,)), 0)  # nothing committed

    def test_recovery_after_database_failure_resumes_from_the_cursor_once(self):
        _insert(self.conn, [_bar(self.day, 0), _bar(self.day, 1), _bar(self.day, 2)])
        self.clock.now = _at(self.day, 3)
        self.feed.publish(self.clock.now)
        def failing_once(point):
            if point == "after_observe" and not fired:
                fired.append(point)
                raise psycopg.OperationalError("simulated")

        fired: list[str] = []
        broken = self._session(fault=failing_once)
        self.assertEqual(broken.step().status, STATUS_HALTED_DATABASE)

        healthy = self._session()
        result = healthy.step()
        self.assertEqual(result.status, STATUS_RUNNING)
        self.assertEqual(result.processed, 3)
        self.assertEqual(result.cursor, _at(self.day, 2))

    def test_no_exit_is_invented_during_a_feed_outage(self):
        signal = PaperSignal(signal_id=f"C2-{self.day.isoformat()}", session_date=self.day, direction="LONG",
                             signal_time=_at(self.day, 1), stop_distance_points=D("10"),
                             target_distance_points=D("50"))
        _insert(self.conn, [_bar(self.day, 0), _bar(self.day, 1), _bar(self.day, 2)])
        session = self._session()
        self.clock.now = _at(self.day, 1) + timedelta(seconds=30)
        self.feed.publish(self.clock.now)
        self._runner().register_signal(signal)
        self.assertEqual(self._poll(session, at_minute=2).status, STATUS_RUNNING)  # entry at bar 2 open

        _insert(self.conn, [_bar(self.day, 3)])
        self.assertEqual(self._poll(session, at_minute=3, healthy=False).status, STATUS_WAITING_FOR_FEED)
        # Outage: the runner holds the position for reconciliation; it is neither closed nor exited.
        self.assertEqual(self._scalar("SELECT state FROM paper_positions WHERE session_date=%s", (self.day,)),
                         "RECONCILE_REQUIRED")
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_trade_events e JOIN paper_positions p "
                                      "USING (signal_key) WHERE p.session_date=%s AND e.event_type='EXIT'",
                                      (self.day,)), 0)

        # Recovery: the same position reconciles from real persisted bars; still no invented exit.
        self.assertEqual(self._poll(session, at_minute=3).status, STATUS_RUNNING)
        self.assertEqual(self._scalar("SELECT state FROM paper_positions WHERE session_date=%s", (self.day,)), "OPEN")
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_trade_events e JOIN paper_positions p "
                                      "USING (signal_key) WHERE p.session_date=%s AND e.event_type='EXIT'",
                                      (self.day,)), 0)


class OpenPositionAndCutoffTests(_Harness):
    """C2/C3: another session's open position blocks a start and is preserved."""

    def test_other_session_open_position_blocks_start_and_is_preserved(self):
        other = _pick_day(self.conn, self.calendar, exclude=self.day)
        other_window = resolve_session_window(self.calendar, other, today=other)
        clock = _Clock(_at(other, 1))
        gate = build_paper_feed_gate(connection=self.conn, status_log_path=self.feed.path,
                                     auth_service=self.auth, alert_manager=AlertManager(sinks=[]))
        _insert(self.conn, [_bar(other, m) for m in (0, 1, 2)])
        self.feed.publish(_at(other, 1) + timedelta(seconds=30))
        clock.now = _at(other, 1) + timedelta(seconds=30)
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel(), feed_gate=gate, clock=clock)
        runner.register_signal(PaperSignal(signal_id=f"OTHER-{other.isoformat()}", session_date=other,
                                           direction="LONG", signal_time=_at(other, 1),
                                           stop_distance_points=D("10"), target_distance_points=D("50")))
        # Move past the last bar before processing, so no bar is "in the future" for the gate.
        clock.now = _at(other, 2) + timedelta(seconds=61)
        self.feed.publish(clock.now)
        PaperSession(connection=self.conn, runner=runner, window=other_window, clock=clock,
                      target=PAPER_TEST_TARGET).step()
        before = self._scalar("SELECT count(*) FROM paper_positions WHERE state='OPEN'")
        self.assertGreaterEqual(before, 1)

        session = self._session()
        with self.assertRaises(SessionRefused) as ctx:
            session.preflight()
        self.assertEqual(ctx.exception.reason_code, "OTHER_SESSION_POSITION_PRESERVED")
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_positions WHERE state='OPEN'"), before)

    def test_finalisation_waits_for_the_cutoff_and_session_close(self):
        _insert(self.conn, [_bar(self.day, m) for m in (0, 1)])
        self.clock.now = _at(self.day, 2)
        self.feed.publish(self.clock.now)
        session = self._session()
        session.step()
        self.assertEqual(session.finalise_if_due(), STATUS_NOT_DUE)
        self.assertEqual(self._run_status(), "ACTIVE")

    def test_stop_never_finalises_even_after_the_cutoff(self):
        _insert(self.conn, [_bar(self.day, m) for m in (0, 1)])
        self.clock.now = self.window.finalise_not_before + timedelta(minutes=5)
        self.feed.publish(self.clock.now)
        session = self._session()
        self.assertEqual(session.step().processed, 2)  # session is ACTIVE with committed progress
        status = session.run(should_stop=lambda: True, poll_seconds=0, sleep=lambda s: None)
        self.assertEqual(status, STATUS_STOPPED_RESUMABLE)
        self.assertEqual(self._run_status(), "ACTIVE")
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_daily_reports WHERE session_date=%s", (self.day,)), 0)


class FinaliseAndRestartTests(_Harness):
    """C3 finalisation with report, and C4 shutdown, restart and idempotency."""

    def test_finalisation_after_cutoff_completes_and_persists_the_final_report_once(self):
        _insert(self.conn, [_bar(self.day, m) for m in (0, 1, 2)])
        self.clock.now = self.window.finalise_not_before + timedelta(minutes=1)
        self.feed.publish(self.clock.now)
        session = self._session()
        self.assertEqual(session.run(should_stop=lambda: False, poll_seconds=0, sleep=lambda s: None,
                                     max_cycles=1), STATUS_FINALISED)
        self.assertEqual(self._run_status(), "COMPLETED")
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_daily_reports WHERE session_date=%s", (self.day,)), 1)

        with self.assertRaises(SessionRefused) as ctx:
            self._session().preflight()
        self.assertEqual(ctx.exception.reason_code, "SESSION_ALREADY_FINALISED")
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_daily_reports WHERE session_date=%s", (self.day,)), 1)

    def test_graceful_stop_is_resumable_and_restart_continues_from_the_cursor(self):
        _insert(self.conn, [_bar(self.day, m) for m in (0, 1)])
        self.clock.now = _at(self.day, 2)
        self.feed.publish(self.clock.now)
        self.assertEqual(self._session().run(should_stop=lambda: False, poll_seconds=0,
                                             sleep=lambda s: None, max_cycles=1), STATUS_STOPPED_RESUMABLE)
        self.assertEqual(self._run_status(), "ACTIVE")

        _insert(self.conn, [_bar(self.day, 2)])
        self.clock.now = _at(self.day, 3)
        self.feed.publish(self.clock.now)
        restarted = self._session()
        restarted.preflight()
        result = restarted.step()
        self.assertEqual(result.status, STATUS_RUNNING)
        self.assertEqual(result.processed, 1)  # cursor bar re-sent as DUPLICATE, then bar 2 only
        self.assertEqual(result.cursor, _at(self.day, 2))

    def test_restart_after_commit_has_no_duplicate_processing(self):
        """Interruption immediately after a commit: the next session replays from the cursor bar."""
        _insert(self.conn, [_bar(self.day, m) for m in (0, 1, 2)])
        self.clock.now = _at(self.day, 3)
        self.feed.publish(self.clock.now)
        first = self._session()
        self.assertEqual(first.step().processed, 3)
        events_before = self._scalar("SELECT count(*) FROM paper_trade_events e JOIN paper_positions p "
                                     "USING (signal_key) WHERE p.session_date=%s", (self.day,))
        del first  # simulated crash straight after the last commit

        restarted = self._session()
        result = restarted.step()
        self.assertEqual(result.status, STATUS_RUNNING)
        self.assertEqual(result.processed, 0)
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_trade_events e JOIN paper_positions p "
                                      "USING (signal_key) WHERE p.session_date=%s", (self.day,)), events_before)

    def test_restart_refuses_a_changed_cursor_bar(self):
        _insert(self.conn, [_bar(self.day, 0), _bar(self.day, 1)])
        self.clock.now = _at(self.day, 2)
        self.feed.publish(self.clock.now)
        self._session().step()
        with self.conn.cursor() as cur:  # tampering with the stored bar after processing
            cur.execute("UPDATE market_bars SET close = 999 WHERE symbol='NIFTY' AND timeframe='1m' AND bar_time=%s",
                        (_at(self.day, 1),))
        from src.monitoring.paper_session import STATUS_HALTED_INTEGRITY
        self.assertEqual(self._session().step().status, STATUS_HALTED_INTEGRITY)


class CliSessionTests(_Harness):
    """The session CLI through the accepted startup composition, on paper_test."""

    def test_cli_runs_a_resumable_stop_and_exits_five(self):
        _insert(self.conn, [_bar(self.day, m) for m in (0, 1)])
        lock_path = os.path.join(self.tmp.name, "nifty_collector_supervisor.lock")
        lock = SingleInstanceCollectorLock(lock_path)
        lock.acquire()
        self.addCleanup(lock.release)
        self.feed.publish(_at(self.day, 2))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = paper_session_cli.main(
                ["--run", "--session-date", self.day.isoformat(), "--max-runtime-seconds", "0.5",
                 "--poll-seconds", "0.05",
                 "--status-log-path", self.feed.path, "--collector-lock-path", lock_path],
                config_loader=lambda: object(),
                connection_factory=lambda: _connect(),
                auth_service_factory=lambda config: _FakeAuth(ok=True),
                clock=lambda: _at(self.day, 2),
            )
        self.assertEqual(code, 5, out.getvalue())
        self.assertIn("STOPPED_RESUMABLE", out.getvalue())
        self.assertEqual(self._run_status(), "ACTIVE")
        self.assertEqual(self._scalar("SELECT count(*) FROM paper_daily_reports WHERE session_date=%s", (self.day,)), 0)


if __name__ == "__main__":
    unittest.main()
