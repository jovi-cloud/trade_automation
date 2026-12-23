"""DB-free tests for the L10.4.1 incremental simulator (src/paper_trading/incremental.py).

Equivalence: folding observe_bar over bars must reproduce simulate_paper_session exactly.
Lookahead: no decision may change when bars after it are altered.
"""

import random
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

from src.backtest.costs import PointCostModel
from src.market_data.models import VOLUME_UNAVAILABLE, MarketBar
from src.market_data.session import IST
from src.paper_trading import (
    InvalidPaperSignalError,
    PaperSignal,
    simulate_paper_session,
)
from src.paper_trading.errors import LateSignalError, ObservationConflictError, OutOfOrderObservationError
from src.paper_trading.observation import canonical_observation, observation_fingerprint
from src.paper_trading.incremental import (
    DECISION_ACCEPTED,
    DECISION_REJECTED,
    STATUS_DUPLICATE,
    SessionState,
    finalize_session,
    observe_bar,
    register_signal,
    run_incremental,
)
from src.paper_trading.models import UNIT_INDEX_POINTS

D = Decimal


def _bar(session, minute_of_day, o, h, l, c, complete=True):
    t = datetime(session.year, session.month, session.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute_of_day)
    return MarketBar(
        symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=t,
        open=D(str(o)), high=D(str(h)), low=D(str(l)), close=D(str(c)),
        volume=0, source="historical_csv", is_complete=complete,
        volume_status=VOLUME_UNAVAILABLE,
    )


def synth_session(seed, session, *, end_minute=375, gap_rate=0.03):
    """Deterministic synthetic 1m session (seeded, reproducible).

    Even seeds are dense (many signals, short targets: exercises position/limit rejections).
    Odd seeds are sparse (few signals, long targets: exercises EOD exits and late rejections).
    The random walk includes occasional opening gaps and wide ranges so that gap exits,
    same-bar stop/target conflicts and entries beyond the stop can all occur.
    """
    rng = random.Random(seed)
    dense = seed % 2 == 0
    bars = []
    price = D(str(rng.randint(20000, 22000)))
    for minute in range(end_minute):
        if minute and rng.random() < gap_rate:
            continue  # a missing minute: the runner must not invent it
        o = price
        if rng.random() < 0.02:
            o = price + D(str(rng.randint(-600, 600))) / 10  # opening gap
        c = o + D(str(rng.randint(-60, 60))) / 10
        spread = 300 if rng.random() < 0.05 else 40  # occasional wide bar
        h = max(o, c) + D(str(rng.randint(0, spread))) / 10
        l = min(o, c) - D(str(rng.randint(0, spread))) / 10
        bars.append(_bar(session, minute, o, h, l, c))
        price = c
    count = rng.randint(15, 40) if dense else rng.randint(2, 6)
    signals = []
    used = set()
    for index in range(count):
        second = rng.randint(0, 375 * 60 - 1)
        if rng.random() < 0.3:
            second -= second % 60  # on a minute boundary: exercises exact-time comparisons
        if second in used:
            continue
        used.add(second)
        signal_time = datetime(session.year, session.month, session.day, 9, 15, tzinfo=IST) + timedelta(seconds=second)
        if dense:
            stop = D(str(rng.randint(5, 30)))
            if rng.random() < 0.15:
                stop = D(str(rng.randint(1, 25))) / 100  # tiny stop: entry may open beyond it
            target = D(str(rng.randint(5, 60)))
        else:
            stop = D(str(rng.randint(5, 80)))
            target = D(str(rng.randint(80, 300)))
        signals.append(
            PaperSignal(
                signal_id=f"S{seed:03d}-{index:03d}",
                session_date=session,
                direction=rng.choice(["LONG", "SHORT"]),
                signal_time=signal_time,
                stop_distance_points=stop,
                target_distance_points=target,
            )
        )
    return signals, bars


def _cost(seed):
    if seed % 3 == 0:
        return PointCostModel()
    return PointCostModel(cost_per_side=D("0.5"), slippage_per_side=D("0.25"))


def _signature(results):
    return sorted((r.signal_id, r.entry_time, r.exit_time, r.exit_price, r.exit_reason, r.net_points,
                   r.same_bar_conflict, r.entry_price, r.stop_price, r.target_price) for r in results)


class EquivalenceWithSimulatorTests(unittest.TestCase):
    """The incremental fold must agree with the established full-session simulator."""

    def _assert_equivalent(self, seed, session, end_minute):
        signals, bars = synth_session(seed, session, end_minute=end_minute)
        if not bars:
            return
        cost = _cost(seed)
        sim_results, sim_rejections = simulate_paper_session(
            session_date=session, signals=signals, bars_1m=bars, cost_model=cost
        )
        inc_results, inc_decisions = run_incremental(session, signals, bars, cost_model=cost)
        self.assertEqual(_signature(sim_results), _signature(inc_results), f"seed {seed}: trades differ")
        sim_rej = sorted((r.signal_id, r.reason) for r in sim_rejections)
        inc_rej = sorted((d.signal.signal_id, d.reason_code) for d in inc_decisions if d.decision == DECISION_REJECTED)
        self.assertEqual(sim_rej, inc_rej, f"seed {seed}: rejections differ")
        inc_acc = sorted(d.signal.signal_id for d in inc_decisions if d.decision == DECISION_ACCEPTED)
        self.assertEqual(sorted(r.signal_id for r in sim_results), inc_acc, f"seed {seed}: accepted set differs")

    def test_full_sessions_match_simulator(self):
        session = date(2100, 2, 1)
        for seed in range(40):
            with self.subTest(seed=seed):
                self._assert_equivalent(seed, session, end_minute=375)

    def test_truncated_sessions_match_simulator_including_data_end(self):
        session = date(2100, 2, 2)
        for seed in range(40, 70):
            for end_minute in (30, 95, 200, 290):
                with self.subTest(seed=seed, end_minute=end_minute):
                    self._assert_equivalent(seed, session, end_minute=end_minute)

    def test_generated_data_exercises_every_rule(self):
        """Guard: the equivalence claim is only meaningful if each rule actually occurs."""
        exits, decisions, conflicts = set(), set(), 0
        for seed in range(40):
            signals, bars = synth_session(seed, date(2100, 2, 1))
            results, decs = run_incremental(date(2100, 2, 1), signals, bars, cost_model=_cost(seed))
            exits.update(r.exit_reason for r in results)
            conflicts += sum(r.same_bar_conflict for r in results)
            decisions.update((d.decision, d.reason_code) for d in decs)
        for seed in range(40, 70):
            for end_minute in (30, 95, 200, 290):
                signals, bars = synth_session(seed, date(2100, 2, 2), end_minute=end_minute)
                if not bars:
                    continue
                results, decs = run_incremental(date(2100, 2, 2), signals, bars, cost_model=_cost(seed))
                exits.update(r.exit_reason for r in results)
                decisions.update((d.decision, d.reason_code) for d in decs)
        for reason in ("TARGET", "STOP", "GAP_STOP", "GAP_TARGET", "EOD", "DATA_END"):
            self.assertIn(reason, exits)
        for reason in ("POSITION_OPEN", "MAX_TRADES_PER_DAY", "AFTER_EOD_CUTOFF",
                       "ENTRY_OPEN_BEYOND_STOP", "NO_ENTRY_BAR"):
            self.assertIn(("REJECTED", reason), decisions)
        self.assertGreater(conflicts, 0)

    def test_same_bar_stop_and_target_matches_simulator(self):
        session = date(2100, 2, 3)
        bars = [_bar(session, m, 100, 101, 99, 100) for m in range(4)]
        bars[1] = _bar(session, 1, 100, 110, 90, 100)  # both stop and target touched
        signals = [PaperSignal("SAME", session, "LONG",
                               datetime(2100, 2, 3, 9, 15, 30, tzinfo=IST), D("5"), D("5"))]
        cost = PointCostModel()
        sim, _ = simulate_paper_session(session_date=session, signals=signals, bars_1m=bars, cost_model=cost)
        inc, _ = run_incremental(session, signals, bars, cost_model=cost)
        self.assertEqual(_signature(sim), _signature(inc))
        self.assertTrue(inc[0].same_bar_conflict)
        self.assertEqual(inc[0].exit_reason, "STOP")


class ExactBoundaryTests(unittest.TestCase):
    """A signal stamped exactly at the exit bar is blocked, as in the simulator (<=, not <)."""

    def test_signal_at_exit_bar_time_is_blocked_and_one_second_later_is_accepted(self):
        session = date(2100, 2, 10)
        bars = [_bar(session, 0, 100, 101, 99, 100),
                _bar(session, 1, 100, 101, 99, 100),   # entry bar for signal A
                _bar(session, 2, 100, 101, 89, 90),    # stop hit here (exit bar for A)
                _bar(session, 3, 100, 101, 99, 100),
                _bar(session, 4, 100, 101, 99, 100)]
        cost = PointCostModel()
        at_exit = PaperSignal("AT", session, "LONG", datetime(2100, 2, 10, 9, 17, tzinfo=IST), D("5"), D("5"))
        after = PaperSignal("AFTER", session, "LONG", datetime(2100, 2, 10, 9, 17, 1, tzinfo=IST), D("5"), D("5"))
        first = PaperSignal("A", session, "LONG", datetime(2100, 2, 10, 9, 16, tzinfo=IST), D("5"), D("50"))
        for signals in ([first, at_exit], [first, after]):
            sim, sim_rej = simulate_paper_session(session_date=session, signals=signals, bars_1m=bars, cost_model=cost)
            inc, decs = run_incremental(session, signals, bars, cost_model=cost)
            self.assertEqual(_signature(sim), _signature(inc))
            self.assertEqual(sorted((r.signal_id, r.reason) for r in sim_rej),
                             sorted((d.signal.signal_id, d.reason_code) for d in decs if d.decision == DECISION_REJECTED))
        blocked = [d for d in run_incremental(session, [first, at_exit], bars, cost_model=cost)[1]
                   if d.signal.signal_id == "AT"]
        self.assertEqual(blocked[0].reason_code, "POSITION_OPEN")


class LookaheadTests(unittest.TestCase):
    """A decision on bar k may not depend on any bar after k."""

    @staticmethod
    def _trace(session, signals, bars, cost):
        state = SessionState(session_date=session)
        for signal in signals:
            state = register_signal(state, signal)
        trace = []
        for bar in bars:
            outcome = observe_bar(state, bar, cost_model=cost)
            state = outcome.state
            trace.append((outcome.status, outcome.decisions, outcome.closed))
        return trace

    def test_future_bars_cannot_change_earlier_decisions(self):
        session = date(2100, 2, 4)
        for seed in range(12):
            signals, bars = synth_session(seed, session)
            cost = _cost(seed)
            baseline = self._trace(session, signals, bars, cost)
            for cut in range(5, len(bars) - 1, 37):
                # Replace every bar after `cut` with wildly different prices.
                perturbed = list(bars[: cut + 1])
                for bar in bars[cut + 1:]:
                    perturbed.append(replace(bar, open=bar.open * 3, high=bar.high * 3,
                                             low=bar.low / 3, close=bar.close * 3))
                trace = self._trace(session, signals, perturbed, cost)
                with self.subTest(seed=seed, cut=cut):
                    self.assertEqual(baseline[: cut + 1], trace[: cut + 1])

    def test_signal_registered_after_its_entry_bar_is_refused(self):
        session = date(2100, 2, 5)
        bars = [_bar(session, m, 100, 101, 99, 100) for m in range(5)]
        state = SessionState(session_date=session)
        outcome = observe_bar(state, bars[2], cost_model=PointCostModel())
        late = PaperSignal("LATE", session, "LONG", bars[1].timestamp + timedelta(seconds=10), D("5"), D("5"))
        with self.assertRaises(LateSignalError):
            register_signal(outcome.state, late)


class OrderingAndDuplicateTests(unittest.TestCase):
    def setUp(self):
        self.session = date(2100, 2, 6)
        self.bars = [_bar(self.session, m, 100 + m, 101 + m, 99 + m, 100 + m) for m in range(6)]
        self.cost = PointCostModel()

    def _state_after(self, count):
        state = SessionState(session_date=self.session)
        for bar in self.bars[:count]:
            state = observe_bar(state, bar, cost_model=self.cost).state
        return state

    def test_older_observation_is_refused_and_state_is_unchanged(self):
        state = self._state_after(4)
        with self.assertRaises(OutOfOrderObservationError):
            observe_bar(state, self.bars[2], cost_model=self.cost)
        self.assertEqual(state.last_bar_time, self.bars[3].timestamp)

    def test_repeat_of_last_observation_is_an_idempotent_duplicate(self):
        state = self._state_after(4)
        outcome = observe_bar(state, self.bars[3], cost_model=self.cost)
        self.assertEqual(outcome.status, STATUS_DUPLICATE)
        self.assertEqual(outcome.state, state)
        self.assertEqual(outcome.decisions, ())
        self.assertIsNone(outcome.closed)

    def test_incomplete_bar_is_refused(self):
        state = SessionState(session_date=self.session)
        forming = _bar(self.session, 0, 100, 101, 99, 100, complete=False)
        with self.assertRaises(InvalidPaperSignalError):
            observe_bar(state, forming, cost_model=self.cost)

    def test_bar_from_another_session_is_refused(self):
        state = SessionState(session_date=self.session)
        other = _bar(date(2100, 2, 7), 0, 100, 101, 99, 100)
        with self.assertRaises(InvalidPaperSignalError):
            observe_bar(state, other, cost_model=self.cost)

    def test_signal_of_another_session_is_refused(self):
        state = SessionState(session_date=self.session)
        wrong = PaperSignal("X", date(2100, 2, 7), "LONG", datetime(2100, 2, 7, 9, 20, tzinfo=IST), D("5"), D("5"))
        with self.assertRaises(InvalidPaperSignalError):
            register_signal(state, wrong)

    def test_duplicate_pending_signal_id_is_refused(self):
        state = SessionState(session_date=self.session)
        signal = PaperSignal("DUP", self.session, "LONG", datetime(2100, 2, 6, 9, 20, tzinfo=IST), D("5"), D("5"))
        state = register_signal(state, signal)
        with self.assertRaises(InvalidPaperSignalError):
            register_signal(state, signal)

    def test_finalize_requires_the_last_processed_observation(self):
        state = self._state_after(3)
        with self.assertRaises(InvalidPaperSignalError):
            finalize_session(state, self.bars[4], cost_model=self.cost)

    def test_results_are_index_points_only(self):
        signals = [PaperSignal("P1", self.session, "LONG", datetime(2100, 2, 6, 9, 16, tzinfo=IST), D("3"), D("50"))]
        results, _ = run_incremental(self.session, signals, self.bars, cost_model=self.cost)
        for result in results:
            self.assertEqual(result.unit, UNIT_INDEX_POINTS)
            self.assertFalse(hasattr(result, "rupees"))


class ProcessingSequenceTests(unittest.TestCase):
    def test_entry_is_at_first_bar_at_or_after_signal_time(self):
        session = date(2100, 2, 8)
        bars = [_bar(session, m, 100, 102, 98, 101) for m in range(4)]
        signal = PaperSignal("E", session, "LONG", datetime(2100, 2, 8, 9, 16, 30, tzinfo=IST), D("50"), D("50"))
        results, decisions = run_incremental(session, [signal], bars, cost_model=PointCostModel())
        self.assertEqual(results[0].entry_time, bars[2].timestamp)  # 09:17 is the first bar >= 09:16:30
        self.assertEqual(decisions[0].observation_time, bars[2].timestamp)

    def test_missing_minutes_are_not_filled(self):
        session = date(2100, 2, 9)
        bars = [_bar(session, m, 100, 101, 99, 100) for m in (0, 1, 5)]  # minutes 2-4 absent
        signal = PaperSignal("G", session, "LONG", datetime(2100, 2, 9, 9, 17, 30, tzinfo=IST), D("5"), D("5"))
        results, decisions = run_incremental(session, [signal], bars, cost_model=PointCostModel())
        self.assertEqual(decisions[0].observation_time, bars[2].timestamp)
        self.assertEqual(results[0].entry_time, bars[2].timestamp)


def _ohlcv_bar(session, minute, o, h, l, c, volume=1500, source="historical_csv"):
    t = datetime(session.year, session.month, session.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)
    return MarketBar(
        symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=t,
        open=D(str(o)), high=D(str(h)), low=D(str(l)), close=D(str(c)),
        volume=volume, source=source, is_complete=True, volume_status="AVAILABLE",
    )


class ObservationIdentityTests(unittest.TestCase):
    """Same timestamp: an exact replay is a duplicate; any changed field is a conflict."""

    GOLDEN = "83a09528207972e3f578549f62d746056c7b5ad7f19c9ef324bafd30e0dbcafa"

    def setUp(self):
        self.session = date(2100, 2, 11)
        self.cost = PointCostModel()
        self.base = _ohlcv_bar(self.session, 0, 100, 101, 99, 100)
        self.prior = _ohlcv_bar(self.session, 1, 100, 102, 98, 101)
        # The last processed observation is `base` (minute 0). Conflicts are tested against it.
        self.state = observe_bar(SessionState(session_date=self.session), self.base, cost_model=self.cost).state

    def test_fingerprint_is_stable_and_pinned(self):
        # Pinned golden value: a change here means the canonical form changed (a versioned change).
        bar = MarketBar(
            symbol="NIFTY", exchange="NSE", timeframe="1m",
            timestamp=datetime(2100, 2, 1, 9, 15, tzinfo=IST), open=D("100.5"), high=D("101.25"),
            low=D("99.75"), close=D("100"), volume=1500, source="historical_csv", is_complete=True,
            volume_status="AVAILABLE")
        self.assertEqual(observation_fingerprint(bar)[0], self.GOLDEN)

    def test_equal_decimal_values_with_different_notation_have_one_fingerprint(self):
        a = _ohlcv_bar(self.session, 0, D("100"), D("101"), D("99"), D("100"))
        b = _ohlcv_bar(self.session, 0, D("100.00"), D("101.0"), D("99.000"), D("1E+2"))
        self.assertEqual(observation_fingerprint(a)[0], observation_fingerprint(b)[0])

    def test_payload_covers_every_market_bar_field(self):
        from dataclasses import fields
        market_bar_fields = {f.name for f in fields(MarketBar)}
        payload_fields = set(canonical_observation(self.base)) - {"version"}
        self.assertEqual(payload_fields, market_bar_fields)

    def test_identical_replay_in_the_same_process_is_an_idempotent_duplicate(self):
        replay = _ohlcv_bar(self.session, 0, 100, 101, 99, 100)
        outcome = observe_bar(self.state, replay, cost_model=self.cost)
        self.assertEqual(outcome.status, STATUS_DUPLICATE)
        self.assertIs(outcome.state, self.state)
        self.assertEqual(outcome.decisions, ())

    def _assert_conflict(self, bar, field):
        before = self.state
        with self.assertRaises(ObservationConflictError) as ctx:
            observe_bar(self.state, bar, cost_model=self.cost)
        error = ctx.exception
        self.assertEqual(error.changed_fields, (field,))
        self.assertEqual(error.stored_fingerprint, self.state.last_bar_fingerprint)
        self.assertNotEqual(error.incoming_fingerprint, error.stored_fingerprint)
        self.assertEqual(error.timestamp, self.base.timestamp)
        self.assertEqual(error.session_date, self.session)
        self.assertIs(self.state, before)  # no state change

    def test_same_timestamp_changed_close_is_a_conflict(self):
        self._assert_conflict(_ohlcv_bar(self.session, 0, 100, 101, 99, 99.5), "close")

    def test_same_timestamp_changed_high_is_a_conflict(self):
        self._assert_conflict(_ohlcv_bar(self.session, 0, 100, 101.5, 99, 100), "high")

    def test_same_timestamp_changed_low_is_a_conflict(self):
        self._assert_conflict(_ohlcv_bar(self.session, 0, 100, 101, 98.5, 100), "low")

    def test_same_timestamp_changed_open_is_a_conflict(self):
        self._assert_conflict(_ohlcv_bar(self.session, 0, 100.25, 101, 99, 100), "open")

    def test_same_timestamp_changed_volume_is_a_conflict(self):
        stored = _ohlcv_bar(self.session, 1, 100, 102, 98, 101)
        state = observe_bar(SessionState(session_date=self.session), stored, cost_model=self.cost).state
        with self.assertRaises(ObservationConflictError) as ctx:
            observe_bar(state, _ohlcv_bar(self.session, 1, 100, 102, 98, 101, volume=1501), cost_model=self.cost)
        self.assertEqual(ctx.exception.changed_fields, ("volume",))

    def test_same_timestamp_changed_source_is_a_conflict(self):
        self._assert_conflict(_ohlcv_bar(self.session, 0, 100, 101, 99, 100, source="synthetic"), "source")

    def test_conflict_carries_both_payloads_for_monitoring(self):
        try:
            observe_bar(self.state, _ohlcv_bar(self.session, 0, 100, 101, 99, 99), cost_model=self.cost)
        except ObservationConflictError as error:
            self.assertEqual(error.stored_payload["close"], "100")
            self.assertEqual(error.incoming_payload["close"], "99")
        else:
            self.fail("expected a conflict")

    def test_new_observations_still_process_after_a_rejected_conflict(self):
        with self.assertRaises(ObservationConflictError):
            observe_bar(self.state, _ohlcv_bar(self.session, 0, 100, 101, 99, 999), cost_model=self.cost)
        nxt = _ohlcv_bar(self.session, 1, 101, 103, 100, 102)
        after_conflict = observe_bar(self.state, nxt, cost_model=self.cost)
        clean = observe_bar(self.state, nxt, cost_model=self.cost)
        self.assertEqual(after_conflict.state, clean.state)
        self.assertEqual(after_conflict.status, "PROCESSED")

    def test_older_timestamp_is_still_refused(self):
        later = observe_bar(self.state, self.prior, cost_model=self.cost).state
        with self.assertRaises(OutOfOrderObservationError):
            observe_bar(later, _ohlcv_bar(self.session, 0, 100, 101, 99, 99, volume=1), cost_model=self.cost)

    def test_finalise_with_a_changed_last_bar_is_a_conflict(self):
        with self.assertRaises(ObservationConflictError):
            finalize_session(self.state, _ohlcv_bar(self.session, 0, 100, 101, 99, 150), cost_model=self.cost)

    def test_unverifiable_identity_is_refused_not_guessed(self):
        legacy = replace(self.state, last_bar_fingerprint=None, last_bar_payload=None)
        with self.assertRaises(ObservationConflictError) as ctx:
            observe_bar(legacy, self.base, cost_model=self.cost)
        self.assertEqual(ctx.exception.changed_fields, ("<identity unavailable>",))


if __name__ == "__main__":
    unittest.main()
