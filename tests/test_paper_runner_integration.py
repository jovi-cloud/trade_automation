"""PostgreSQL integration and restart tests for the L10.4.1 persistent runner.

These tests WRITE to the database, so they refuse to run anywhere except the disposable
verification database:

    PAPER_RUNNER_TEST_DSN="host=127.0.0.1 port=55432 dbname=paper_test user=... password=..."

The DSN must point at dbname paper_test on 127.0.0.1 or localhost port 55432. Production
(trading_desk) is never used by these tests. Each test uses a fresh session date, so rows from
earlier runs do not interfere. Requires migrations 006, 007 and 008 applied to the disposable database.
Without the variable, the whole class is skipped.
"""

import os
import random
import unittest
import uuid
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg

from src.backtest.costs import PointCostModel
from src.market_data.models import VOLUME_UNAVAILABLE, MarketBar
from src.market_data.session import IST
from src.paper_trading import PaperSignal, simulate_paper_session
from src.paper_trading.errors import (
    ObservationConflictError,
    LateSignalError,
    OutOfOrderObservationError,
    PaperTradingPersistenceError,
    RunnerHaltedError,
)
from src.paper_trading.incremental import STATUS_DUPLICATE
from src.paper_trading.repository import PostgresPaperTradeRepository
from src.paper_trading.runner import RUN_ACTIVE, RUN_COMPLETED, PostgresPaperRunner
from tests.test_paper_incremental import _cost, _signature, synth_session

DSN = os.getenv("PAPER_RUNNER_TEST_DSN")
D = Decimal


def _fresh_session(conn, days_after=0):
    """A session date that is in the past (signals may not be registered before signal_time,
    see chk_paper_signals_registered) and unused in the database. Returns the date, or the date
    shifted by days_after if that is needed too."""
    rng = random.SystemRandom()
    while True:
        session = date(2000, 1, 1) + timedelta(days=rng.randrange(0, 8800))
        candidates = [session, session + timedelta(days=days_after)] if days_after else [session]
        if max(candidates) >= date(2026, 12, 1):
            continue  # keep clear of today, so every signal is registered after its signal_time
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_runner_state WHERE session_date = ANY(%s)", (candidates,))
            if cur.fetchone()[0] == 0:
                return session


def _bar(session, minute, o, h, l, c):
    t = datetime(session.year, session.month, session.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)
    return MarketBar(
        symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=t,
        open=D(str(o)), high=D(str(h)), low=D(str(l)), close=D(str(c)),
        volume=0, source="historical_csv", is_complete=True, volume_status=VOLUME_UNAVAILABLE,
    )


def _flat(session, minutes, price=100):
    return [_bar(session, m, price, price + 1, price - 1, price) for m in range(minutes)]


def _connect():
    conn = psycopg.connect(DSN, autocommit=True, connect_timeout=10)
    info = conn.info
    if info.dbname != "paper_test" or info.host not in ("127.0.0.1", "localhost") or info.port != 55432:
        conn.close()
        raise RuntimeError(
            f"refusing to run write tests against {info.dbname} on {info.host}:{info.port}; "
            "only paper_test on 127.0.0.1:55432 is allowed"
        )
    return conn


def _counts(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM paper_signal_decisions d JOIN paper_signals s USING (signal_key) WHERE s.session_date = %s", (session,))
        decisions = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM paper_positions WHERE session_date = %s", (session,))
        positions = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM paper_trade_events e JOIN paper_positions p USING (signal_key) WHERE p.session_date = %s", (session,))
        events = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM paper_shadow_trades WHERE session_date = %s", (session,))
        trades = cur.fetchone()[0]
        cur.execute("SELECT last_processed_bar_time, run_status FROM paper_runner_state WHERE session_date = %s", (session,))
        row = cur.fetchone()
    return {"decisions": decisions, "positions": positions, "events": events, "trades": trades,
            "last": row[0] if row else None, "status": row[1] if row else None}


def _identity(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT last_processed_bar_time, last_observation_fingerprint, last_observation_payload "
                    "FROM paper_runner_state WHERE session_date = %s", (session,))
        return cur.fetchone()


def _snapshot(conn, session):
    """Everything a rejected observation must leave untouched."""
    return (_counts(conn, session), _identity(conn, session))


def _volume_bar(session, minute, o, h, l, c, volume=1500):
    t = datetime(session.year, session.month, session.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)
    return MarketBar(
        symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=t,
        open=D(str(o)), high=D(str(h)), low=D(str(l)), close=D(str(c)),
        volume=volume, source="historical_csv", is_complete=True, volume_status="AVAILABLE",
    )


def _db_results(conn, session):
    return PostgresPaperTradeRepository(conn).list_session_results(session)


@unittest.skipUnless(DSN, "set PAPER_RUNNER_TEST_DSN to the disposable paper_test database")
class PersistentRunnerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.conn = _connect()
        # The runner refuses every session while any position is open (global rule). Fail with a clear
        # message instead of letting an earlier failed run cascade into unrelated tests.
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_positions WHERE state = 'OPEN'")
            open_count = cur.fetchone()[0]
        if open_count:
            self.conn.close()
            self.fail(f"{open_count} OPEN position(s) remain in paper_test from an earlier run: rebuild the disposable database")

    def tearDown(self):
        self.conn.close()

    def _run_all(self, runner, session, signals, bars):
        for signal in signals:
            runner.register_signal(signal)
        for bar in bars:
            runner.process_observation(bar)
        return runner.finalize_session(session, bars[-1])

    def test_database_run_matches_simulator_and_persists_consistently(self):
        for seed in (4, 5):  # one dense and one sparse synthetic session
            session = _fresh_session(self.conn)
            signals, bars = synth_session(seed, session)
            cost = _cost(seed)
            runner = PostgresPaperRunner(self.conn, cost_model=cost)
            self._run_all(runner, session, signals, bars)
            sim, sim_rej = simulate_paper_session(session_date=session, signals=signals, bars_1m=bars, cost_model=cost)
            with self.subTest(seed=seed):
                self.assertEqual(_signature(sim), _signature(_db_results(self.conn, session)))
                counts = _counts(self.conn, session)
                self.assertEqual(counts["trades"], len(sim))
                self.assertEqual(counts["positions"], len(sim))
                self.assertEqual(counts["events"], 2 * len(sim))  # one ENTRY and one EXIT each
                self.assertEqual(counts["decisions"], len(signals))  # every signal decided exactly once
                self.assertEqual(counts["status"], RUN_COMPLETED)
                self.assertEqual(counts["last"], bars[-1].timestamp)

    def test_results_are_index_points_only(self):
        session = _fresh_session(self.conn)
        signals, bars = synth_session(6, session)
        self._run_all(PostgresPaperRunner(self.conn, cost_model=_cost(6)), session, signals, bars)
        for result in _db_results(self.conn, session):
            self.assertEqual(result.unit, "INDEX_POINTS")

    def test_replayed_observations_create_no_duplicates(self):
        session = _fresh_session(self.conn)
        bars = _flat(session, 20)
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        runner.register_signal(PaperSignal("REPLAY-1", session, "LONG",
                                           bars[2].timestamp - timedelta(seconds=30), D("5"), D("50")))
        for bar in bars[:10]:
            runner.process_observation(bar)
        before = _counts(self.conn, session)
        self.assertEqual(runner.process_observation(bars[9]).status, STATUS_DUPLICATE)
        with self.assertRaises(OutOfOrderObservationError):
            runner.process_observation(bars[8])
        self.assertEqual(_counts(self.conn, session), before)
        for bar in bars[10:]:
            runner.process_observation(bar)
        runner.finalize_session(session, bars[-1])
        after = _counts(self.conn, session)
        self.assertEqual(after["trades"], 1)
        self.assertEqual(after["events"], 2)

    def test_restart_resumes_from_last_committed_observation(self):
        session = _fresh_session(self.conn)
        signals, bars = synth_session(8, session)
        cost = _cost(8)
        first = PostgresPaperRunner(self.conn, cost_model=cost)
        for signal in signals:
            first.register_signal(signal)
        cut = len(bars) // 2
        for bar in bars[:cut]:
            first.process_observation(bar)
        # Simulated restart: a new connection and a new runner, with no state carried over.
        restarted_conn = _connect()
        try:
            second = PostgresPaperRunner(restarted_conn, cost_model=cost)
            for bar in bars[cut:]:
                second.process_observation(bar)
            second.finalize_session(session, bars[-1])
        finally:
            restarted_conn.close()
        sim, _ = simulate_paper_session(session_date=session, signals=signals, bars_1m=bars, cost_model=cost)
        self.assertEqual(_signature(sim), _signature(_db_results(self.conn, session)))

    def test_interruption_during_observation_leaves_no_partial_state(self):
        session = _fresh_session(self.conn)
        bars = _flat(session, 30)
        signal = PaperSignal("INT-1", session, "LONG", bars[2].timestamp - timedelta(seconds=30), D("5"), D("4"))

        class Interrupted(RuntimeError):
            pass

        def crash_after_entry(point):
            if point == "after_entry":
                raise Interrupted("simulated crash after the ENTRY write, before commit")

        crashing = PostgresPaperRunner(self.conn, cost_model=PointCostModel(), fault_hook=crash_after_entry)
        crashing.register_signal(signal)
        crashing.process_observation(bars[0])
        crashing.process_observation(bars[1])
        before = _counts(self.conn, session)
        with self.assertRaises(Interrupted):
            crashing.process_observation(bars[2])  # the entry observation
        self.assertEqual(_counts(self.conn, session), before)  # nothing from that observation remains

        resumed = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        for bar in bars[2:]:
            resumed.process_observation(bar)
        resumed.finalize_session(session, bars[-1])
        sim, _ = simulate_paper_session(session_date=session, signals=[signal], bars_1m=bars, cost_model=PointCostModel())
        self.assertEqual(_signature(sim), _signature(_db_results(self.conn, session)))
        self.assertEqual(_counts(self.conn, session)["trades"], 1)

    def test_interruption_during_exit_does_not_store_a_second_trade_on_retry(self):
        session = _fresh_session(self.conn)
        bars = _flat(session, 30)
        bars[3] = _bar(session, 3, 100, 104, 99, 103)  # high reaches the target (103) on the bar after entry
        signal = PaperSignal("EXIT-1", session, "LONG", bars[2].timestamp - timedelta(seconds=30), D("50"), D("3"))

        class Interrupted(RuntimeError):
            pass

        def crash_after_exit_event(point):
            if point == "after_exit":
                raise Interrupted("simulated crash after the trade and EXIT event, before commit")

        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel(), fault_hook=crash_after_exit_event)
        runner.register_signal(signal)
        for bar in bars[:3]:  # bars[2] is the entry: committed while the position is still open
            runner.process_observation(bar)
        before = _counts(self.conn, session)
        self.assertEqual(before["positions"], 1)
        self.assertEqual(before["trades"], 0)
        with self.assertRaises(Interrupted):
            runner.process_observation(bars[3])  # the exit observation
        self.assertEqual(_counts(self.conn, session), before)  # exit fully rolled back

        clean = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        for bar in bars[3:]:
            clean.process_observation(bar)
        clean.finalize_session(session, bars[-1])
        counts = _counts(self.conn, session)
        self.assertEqual(counts["trades"], 1)
        self.assertEqual(counts["events"], 2)
        sim, _ = simulate_paper_session(session_date=session, signals=[signal], bars_1m=bars, cost_model=PointCostModel())
        self.assertEqual(_signature(sim), _signature(_db_results(self.conn, session)))

    def test_signal_after_its_entry_bar_is_refused_without_a_row(self):
        session = _fresh_session(self.conn)
        bars = _flat(session, 10)
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        for bar in bars[:5]:
            runner.process_observation(bar)
        late = PaperSignal("LATE-DB", session, "LONG", bars[3].timestamp, D("5"), D("5"))
        with self.assertRaises(LateSignalError):
            runner.register_signal(late)
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_signals WHERE signal_key = %s", ("LATE-DB",))
            self.assertEqual(cur.fetchone()[0], 0)

    def test_signal_registration_is_idempotent_and_conflicts_are_refused(self):
        session = _fresh_session(self.conn)
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        at = datetime(session.year, session.month, session.day, 9, 30, tzinfo=IST)
        signal = PaperSignal("IDEM-1", session, "SHORT", at, D("5"), D("9"))
        self.assertTrue(runner.register_signal(signal))
        self.assertFalse(runner.register_signal(signal))
        changed = PaperSignal("IDEM-1", session, "SHORT", at, D("6"), D("9"))
        with self.assertRaises(PaperTradingPersistenceError):
            runner.register_signal(changed)
        with self.assertRaises(PaperTradingPersistenceError):
            runner.register_signal(PaperSignal("IDEM-2", session, "SHORT", at, D("5"), D("9")))  # same content, new key

    def test_open_position_blocks_another_session_until_it_is_finalised(self):
        session_a = _fresh_session(self.conn, days_after=1)
        session_b = session_a + timedelta(days=1)
        bars_a = _flat(session_a, 40)
        signal_a = PaperSignal("A-OPEN", session_a, "LONG", bars_a[2].timestamp - timedelta(seconds=30),
                               D("5"), D("500"))
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        runner.register_signal(signal_a)
        for bar in bars_a[:10]:
            runner.process_observation(bar)  # position still open (no exit)
        bars_b = _flat(session_b, 5)
        with self.assertRaises(RunnerHaltedError):
            runner.process_observation(bars_b[0])
        runner.finalize_session(session_a, bars_a[9])  # the last observation actually processed
        for bar in bars_b:
            runner.process_observation(bar)
        self.assertEqual(_counts(self.conn, session_b)["status"], RUN_ACTIVE)

    def test_completed_session_refuses_observations_and_signals(self):
        session = _fresh_session(self.conn)
        bars = _flat(session, 5)
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        runner.process_observation(bars[0])
        runner.finalize_session(session, bars[0])
        with self.assertRaises(RunnerHaltedError):
            runner.process_observation(bars[1])
        with self.assertRaises(RunnerHaltedError):
            runner.register_signal(PaperSignal("AFTER-END", session, "LONG",
                                               bars[1].timestamp, D("5"), D("5")))

    def test_runner_refuses_a_non_autocommit_connection(self):
        conn = psycopg.connect(DSN, autocommit=False)
        try:
            from src.paper_trading.errors import InvalidPaperSignalError
            with self.assertRaises(InvalidPaperSignalError):
                PostgresPaperRunner(conn)
        finally:
            conn.close()

    def test_two_sessions_are_independent_and_each_matches_the_simulator(self):
        for seed in (10, 11):
            session = _fresh_session(self.conn)
            signals, bars = synth_session(seed, session)
            cost = _cost(seed)
            runner = PostgresPaperRunner(self.conn, cost_model=cost)
            self._run_all(runner, session, signals, bars)
            sim, _ = simulate_paper_session(session_date=session, signals=signals, bars_1m=bars, cost_model=cost)
            with self.subTest(seed=seed):
                self.assertEqual(_signature(sim), _signature(_db_results(self.conn, session)))


    # ---------------------------------------------------------------- observation identity (L10.4.1 correction)

    def test_identical_replay_in_the_same_process_changes_nothing(self):
        session = _fresh_session(self.conn)
        bars = _flat(session, 12)
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        runner.register_signal(PaperSignal("ID-SAME", session, "LONG",
                                           bars[2].timestamp - timedelta(seconds=30), D("5"), D("50")))
        for bar in bars[:6]:
            runner.process_observation(bar)
        before = _snapshot(self.conn, session)
        copy = replace(bars[5])  # equal content, new object
        self.assertEqual(runner.process_observation(copy).status, STATUS_DUPLICATE)
        self.assertEqual(_snapshot(self.conn, session), before)
        for bar in bars[6:]:
            runner.process_observation(bar)
        runner.finalize_session(session, bars[-1])

    def test_identical_replay_after_restart_is_an_idempotent_duplicate(self):
        session = _fresh_session(self.conn)
        bars = _flat(session, 12)
        first = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        first.register_signal(PaperSignal("ID-RESTART", session, "LONG",
                                          bars[2].timestamp - timedelta(seconds=30), D("5"), D("50")))
        for bar in bars[:6]:
            first.process_observation(bar)
        before = _snapshot(self.conn, session)
        restarted_conn = _connect()
        try:
            restarted = PostgresPaperRunner(restarted_conn, cost_model=PointCostModel())
            self.assertEqual(restarted.process_observation(replace(bars[5])).status, STATUS_DUPLICATE)
            self.assertEqual(_snapshot(self.conn, session), before)
            # processing continues normally afterwards, on the restarted connection
            for bar in bars[6:]:
                restarted.process_observation(bar)
            restarted.finalize_session(session, bars[-1])
        finally:
            restarted_conn.close()
        self.assertEqual(_counts(self.conn, session)["trades"], 1)

    def _conflict_case(self, field, value, *, restart):
        session = _fresh_session(self.conn)
        bars = _flat(session, 12)
        signal = PaperSignal(f"CF-{field}-{session.isoformat()}", session, "LONG", bars[2].timestamp - timedelta(seconds=30),
                             D("5"), D("50"))
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        runner.register_signal(signal)
        for bar in bars[:6]:
            runner.process_observation(bar)
        before = _snapshot(self.conn, session)
        changed = replace(bars[5], **{field: value})
        restarted_conn = None
        if restart:
            restarted_conn = _connect()
            runner = PostgresPaperRunner(restarted_conn, cost_model=PointCostModel())
        try:
            with self.subTest(field=field, restart=restart):
                with self.assertRaises(ObservationConflictError) as ctx:
                    runner.process_observation(changed)
                self.assertEqual(ctx.exception.changed_fields, (field,))
                self.assertEqual(_snapshot(self.conn, session), before)  # nothing changed in the database
                # processing continues with the next genuine observation
                for bar in bars[6:]:
                    runner.process_observation(bar)
                runner.finalize_session(session, bars[-1])
                sim, _ = simulate_paper_session(session_date=session, signals=[signal], bars_1m=bars,
                                                cost_model=PointCostModel())
                self.assertEqual(_signature(sim), _signature(_db_results(self.conn, session)))
        finally:
            if restarted_conn is not None:
                restarted_conn.close()

    def test_changed_close_conflicts_and_leaves_state_unchanged(self):
        self._conflict_case("close", D("99"), restart=False)

    def test_changed_high_conflicts_and_leaves_state_unchanged(self):
        self._conflict_case("high", D("150"), restart=False)

    def test_changed_low_conflicts_and_leaves_state_unchanged(self):
        self._conflict_case("low", D("10"), restart=False)

    def test_changed_close_after_restart_conflicts_against_the_stored_fingerprint(self):
        self._conflict_case("close", D("99"), restart=True)

    def test_changed_volume_conflicts_when_volume_is_available(self):
        session = _fresh_session(self.conn)
        bars = [_volume_bar(session, m, 100, 101, 99, 100, volume=1500) for m in range(12)]
        signal = PaperSignal(f"CF-VOL-{session.isoformat()}", session, "LONG", bars[2].timestamp - timedelta(seconds=30), D("5"), D("50"))
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        runner.register_signal(signal)
        for bar in bars[:6]:
            runner.process_observation(bar)
        before = _snapshot(self.conn, session)
        with self.assertRaises(ObservationConflictError) as ctx:
            runner.process_observation(replace(bars[5], volume=1501))
        self.assertEqual(ctx.exception.changed_fields, ("volume",))
        self.assertEqual(_snapshot(self.conn, session), before)
        for bar in bars[6:]:
            runner.process_observation(bar)
        runner.finalize_session(session, bars[-1])
        self.assertEqual(_counts(self.conn, session)["trades"], 1)

if __name__ == "__main__":
    unittest.main()
