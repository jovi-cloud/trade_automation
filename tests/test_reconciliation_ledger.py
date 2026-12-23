"""P0.4 Deliverable 4: unresolved-gap ledger, exact coverage, bounded re-arm, derived health.

Fake provider and repository only: no PostgreSQL, Kite, collector or live feed.
"""

import unittest
from datetime import datetime, timedelta

from src.integrations.kite.reconciler import NiftyHistoricalReconciler
from src.market_data.models import TIMEFRAME_5M
from src.market_data.session import IST, TIMEFRAME_1M
from src.monitoring.health import OperationalFeedMonitor
from src.monitoring.paper_feed_gate import PaperRunnerFeedGate
from tests.test_feed_health_monitoring import _build_test_calendar
from tests.test_kite_reconciler import FakeDbConnection, FakeProvider, FakeRepo, _bar
from tests.test_operational_monitoring_and_recovery import _healthy_summary

from tests.verified_calendar import verified_test_calendar

STEP = {TIMEFRAME_1M: timedelta(minutes=1), TIMEFRAME_5M: timedelta(minutes=5)}
T0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)


def _serve(opens, timeframe=TIMEFRAME_1M):
    """Return bars only for the requested opens that lie inside the requested range."""
    wanted = set(opens)

    def handler(_sym, tf, start, end, ref):
        step = STEP[tf]
        return tuple(
            _bar(p, timeframe=tf)
            for p in sorted(wanted)
            if start <= p and (p + step) <= end and (p + step) <= ref
        )

    return handler


def _raw(bar_opens):
    """Return exactly these bars regardless of the requested range (provider misbehaviour)."""

    def handler(_sym, tf, _start, _end, _ref):
        return tuple(_bar(p, timeframe=tf) for p in bar_opens)

    return handler


class _Harness:
    def __init__(self, handler, *, now, repo=None, **kwargs):
        self.conn = FakeDbConnection()
        self.repo = repo if repo is not None else FakeRepo(self.conn)
        self.now = now
        self.provider = FakeProvider(handler)
        self.rec = NiftyHistoricalReconciler(
            self.provider,
            connect=lambda: self.conn,
            repository_factory=lambda _c: self.repo,
            timeframes=(TIMEFRAME_1M,),
            completion_grace_seconds=0.0,
            clock=lambda: self.now,
            **kwargs, calendar=verified_test_calendar())


class LedgerBehaviourTests(unittest.TestCase):
    def test_01_two_independent_gaps_resolving_one_does_not_clear_the_other(self):
        h = _Harness(_serve([T0]), now=T0 + timedelta(hours=1))
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        h.rec.submit_window(TIMEFRAME_1M, T0 + timedelta(minutes=15), T0 + timedelta(minutes=16))
        self.assertTrue(h.rec.process_next_window()[0])  # gap A resolved
        st = h.rec.status()
        self.assertEqual(st.unresolved_gap_windows, 1)
        self.assertEqual(st.unresolved_missing_bars, 1)
        self.assertFalse(st.caught_up)
        self.assertFalse(st.reconcile_healthy)

    def test_02_repeated_scans_do_not_duplicate_ledger_entries(self):
        h = _Harness(lambda *a: (), now=T0 + timedelta(minutes=3))
        end = T0 + timedelta(minutes=3)
        h.rec.scan_gaps(start=T0, end=end, now=end)
        first = h.rec.status()
        h.rec.scan_gaps(start=T0, end=end, now=end)
        second = h.rec.status()
        self.assertEqual(first.unresolved_gap_windows, second.unresolved_gap_windows)
        self.assertEqual(first.unresolved_missing_bars, 3)
        self.assertEqual(second.unresolved_missing_bars, 3)

    def test_03_capacity_refusal_preserves_the_gap_and_degrades_health_immediately(self):
        h = _Harness(lambda *a: (), now=T0 + timedelta(hours=1), max_pending_windows=1)
        self.assertTrue(h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1)))
        self.assertFalse(h.rec.submit_window(TIMEFRAME_1M, T0 + timedelta(minutes=30), T0 + timedelta(minutes=31)))
        st = h.rec.status()
        self.assertTrue(st.capacity_exhausted)
        self.assertFalse(st.reconcile_healthy)
        self.assertEqual(st.unresolved_gap_windows, 2)  # refused range is still in the ledger

    def test_04_queue_drainage_does_not_clear_gaps_and_recorded_gap_is_fed_later(self):
        h = _Harness(_serve([T0, T0 + timedelta(minutes=30)]), now=T0 + timedelta(hours=1), max_pending_windows=1)
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        h.rec.submit_window(TIMEFRAME_1M, T0 + timedelta(minutes=30), T0 + timedelta(minutes=31))
        self.assertTrue(h.rec.process_next_window()[0])  # drains the first window
        st = h.rec.status()
        self.assertTrue(st.capacity_exhausted)          # queue full again: no headroom yet
        self.assertEqual(st.pending_windows, 1)          # refused gap now queued by the feed
        self.assertEqual(st.unresolved_gap_windows, 1)   # drainage did not clear it
        self.assertFalse(st.caught_up)
        self.assertTrue(h.rec.process_next_window()[0])
        final = h.rec.status()
        self.assertFalse(final.capacity_exhausted)
        self.assertEqual(final.unresolved_gap_windows, 0)
        self.assertTrue(final.caught_up)
        self.assertTrue(final.reconcile_healthy)

    def test_05_partial_coverage_requeues_missing_timestamps_and_counts_unique_bars(self):
        h = _Harness(_serve([T0, T0 + timedelta(minutes=2)]), now=T0 + timedelta(hours=1))
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=3))
        self.assertTrue(h.rec.process_next_window()[0])
        st = h.rec.status()
        self.assertEqual(st.retry_pending_windows, 1)     # partial window re-queued with attempts
        self.assertEqual(st.unresolved_missing_bars, 1)   # only 09:16 still missing
        self.assertEqual(st.bars_reconciled_1m, 2)        # two unique opens confirmed, not upserts

    def test_06_count_equal_but_timestamp_incomplete_coverage_is_rejected(self):
        # Window 09:15-09:17 expects 09:15 and 09:16. The provider returns 09:15 plus an out-of-window 09:17.
        h = _Harness(_raw([T0, T0 + timedelta(minutes=2)]), now=T0 + timedelta(hours=1))
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=2))
        h.rec.process_next_window()
        st = h.rec.status()
        self.assertEqual(st.unresolved_missing_bars, 1)
        self.assertFalse(st.caught_up)

    def test_07_out_of_window_bars_are_excluded_from_coverage(self):
        h = _Harness(_raw([T0 - timedelta(minutes=1), T0 + timedelta(minutes=1)]), now=T0 + timedelta(hours=1))
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        h.rec.process_next_window()
        st = h.rec.status()
        self.assertEqual(st.bars_reconciled_1m, 0)
        self.assertEqual(st.unresolved_missing_bars, 1)
        self.assertFalse(st.caught_up)

    def test_08_exact_complete_coverage_removes_only_the_corresponding_gap(self):
        later = T0 + timedelta(minutes=30)
        h = _Harness(_serve([T0, later]), now=T0 + timedelta(hours=1))
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        h.rec.submit_window(TIMEFRAME_1M, later, later + timedelta(minutes=1))
        h.rec.process_next_window()
        st = h.rec.status()
        self.assertEqual(st.unresolved_gap_windows, 1)
        self.assertEqual(st.bars_reconciled_1m, 1)
        h.rec.process_next_window()
        self.assertEqual(h.rec.status().unresolved_gap_windows, 0)

    def test_09_retry_exhaustion_retains_the_gap(self):
        def failing(*_a):
            raise RuntimeError("provider down")

        h = _Harness(failing, now=T0 + timedelta(hours=1), max_retries=1)
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        h.rec.process_next_window()  # attempt 1 -> retry
        h.rec.process_next_window()  # attempt 2 -> exhausted
        st = h.rec.status()
        self.assertEqual(st.exhausted_gap_windows, 1)
        self.assertEqual(st.unresolved_gap_windows, 1)
        self.assertEqual(st.failed_windows, 1)
        self.assertFalse(st.caught_up)

    def test_10_same_session_rearm_on_sweep_without_session_renewal(self):
        calls = {"n": 0}

        def flaky(sym, tf, start, end, ref):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("transient")
            return _serve([T0 + timedelta(minutes=k) for k in range(5)])(sym, tf, start, end, ref)

        mono = [1000.0]
        sweep_now = datetime(2030, 1, 4, 9, 20, tzinfo=IST)
        h = _Harness(
            flaky,
            now=sweep_now,
            max_retries=0,
            sweep_interval_seconds=300.0,
            monotonic=lambda: mono[0],
        )
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        h.rec.process_next_window()
        self.assertEqual(h.rec.status().exhausted_gap_windows, 1)
        mono[0] = 1400.0
        self.assertTrue(h.rec._maybe_run_periodic_sweep())
        while h.rec.process_next_window()[0]:
            pass
        st = h.rec.status()
        self.assertFalse(st.session_expired)
        self.assertEqual(st.gap_rearms_total, 1)
        self.assertEqual(st.unresolved_gap_windows, 0)
        self.assertTrue(st.caught_up)

    def test_11_rearm_limit_is_enforced_per_window_in_a_rolling_hour(self):
        h = _Harness(lambda *a: (), now=T0 + timedelta(hours=1), max_rearms_per_hour=3)
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))

        def exhaust_all():
            with h.rec._lock:
                for entry in h.rec._ledger.values():
                    entry.exhausted = True

        results = []
        for minute in range(4):
            exhaust_all()
            with h.rec._lock:
                results.append(h.rec._rearm_exhausted_locked(T0 + timedelta(minutes=minute)))
        self.assertEqual(results, [1, 1, 1, 0])
        exhaust_all()
        with h.rec._lock:
            self.assertEqual(h.rec._rearm_exhausted_locked(T0 + timedelta(minutes=61)), 1)

    def test_12_unresolved_gaps_stay_degraded_after_the_rearm_limit(self):
        h = _Harness(lambda *a: (), now=T0 + timedelta(hours=1), max_rearms_per_hour=1)
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        for minute in range(2):
            with h.rec._lock:
                for entry in h.rec._ledger.values():
                    entry.exhausted = True
                h.rec._rearm_exhausted_locked(T0 + timedelta(minutes=minute))
        with h.rec._lock:
            for entry in h.rec._ledger.values():
                entry.exhausted = True
        st = h.rec.status()
        self.assertEqual(st.unresolved_gap_windows, 1)
        self.assertEqual(st.exhausted_gap_windows, 1)
        self.assertEqual(st.gap_rearms_total, 1)
        self.assertFalse(st.reconcile_healthy)
        self.assertFalse(st.caught_up)

    def test_13_reconcile_healthy_is_false_with_outstanding_gaps(self):
        h = _Harness(_serve([T0]), now=T0 + timedelta(hours=1))
        self.assertTrue(h.rec.status().reconcile_healthy)  # nothing outstanding
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        self.assertFalse(h.rec.status().reconcile_healthy)
        h.rec.process_next_window()
        self.assertTrue(h.rec.status().reconcile_healthy)

    def test_14_caught_up_is_false_until_every_required_timestamp_is_confirmed(self):
        h = _Harness(_serve([T0]), now=T0 + timedelta(hours=1))
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=2))  # 09:15 and 09:16 required
        h.rec.process_next_window()
        self.assertFalse(h.rec.status().caught_up)  # 09:16 still unconfirmed
        h.rec.reconcile_once(start=T0, end=T0 + timedelta(minutes=2), now=T0 + timedelta(hours=1))
        self.assertFalse(h.rec.status().caught_up)

    def test_15_paper_feed_gate_blocks_while_the_ledger_is_non_empty(self):
        now = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        h = _Harness(lambda *a: (), now=now)
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=1))
        status = h.rec.status()
        summary = _healthy_summary(now)
        summary["caught_up"] = status.caught_up  # flat key, as live_feed.status_summary() writes it
        snap = OperationalFeedMonitor(calendar=_build_test_calendar()).assess(
            collector_summary=summary, collector_alive=True, now=now
        )
        decision = PaperRunnerFeedGate._map(snap)
        self.assertFalse(snap.reconciliation_caught_up)
        self.assertFalse(decision.healthy)
        self.assertEqual(decision.reason_code, "RECONCILIATION_INCOMPLETE")

    def test_16_startup_reconstruction_discovers_gaps_within_lookback_only(self):
        now = datetime(2030, 1, 4, 10, 0, tzinfo=IST)
        h = _Harness(lambda *a: (), now=now, lookback_days=1)
        h.rec.scan_gaps(now=now)
        with h.rec._lock:
            known = h.rec._ledger_timestamps_locked(TIMEFRAME_1M)
        self.assertIn(datetime(2030, 1, 3, 10, 0, tzinfo=IST), known)
        self.assertNotIn(datetime(2030, 1, 2, 10, 0, tzinfo=IST), known)


class CounterSemanticsTests(unittest.TestCase):
    def test_repeated_retry_upserts_do_not_inflate_unique_reconciled_count(self):
        # Two opens are returned on every attempt; the third open never arrives.
        h = _Harness(_serve([T0, T0 + timedelta(minutes=1)]), now=T0 + timedelta(hours=1), max_retries=3)
        h.rec.submit_window(TIMEFRAME_1M, T0, T0 + timedelta(minutes=3))
        for _ in range(4):
            h.rec.process_next_window()
        st = h.rec.status()
        self.assertEqual(st.bars_reconciled_1m, 2)
        self.assertGreaterEqual(st.bars_skipped_1m + st.bars_inserted_1m + st.bars_upgraded_1m, 2)
        self.assertEqual(st.unresolved_missing_bars, 1)


if __name__ == "__main__":
    unittest.main()
