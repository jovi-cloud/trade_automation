"""E2E-01 offline operational rehearsal of the NIFTY options desk.

Real components, synthetic inputs only: DeskRuntime, the options workflow (underlying intelligence, chain
evaluation, sizing, paper ledger), the in-memory paper repository, the real collector status reader, and a
real NiftyHistoricalReconciler for calendar coverage. No database, Kite, collector process or broker.
Every synthetic value is labelled SYNTHETIC_TEST; none is an owner-approved limit.
"""

import dataclasses
import unittest
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.desk_ops.config import DeskConfig, synthetic_test_config
from src.desk_ops.feeds import OptionsChainSnapshot, SyntheticOptionsFeed
from src.desk_ops.runtime import (
    BLOCK_HEALTH, BLOCK_NOT_TRADING, BLOCK_STALE, MONITOR_ONLY, STOPPED, TRADING,
)
from src.integrations.kite.reconciler import NiftyHistoricalReconciler
from src.market_data.calendar import NseMarketCalendar
from src.options_engine import pipeline as pl
from src.options_engine import underlying as und
from src.options_engine import engine as eng
from src.market_data.session import TIMEFRAME_1M
from src.options_paper.service import ManualStop, TargetInput
from tests.verified_calendar import verified_test_calendar
from tests.test_desk_ops import (
    CE, FlakyRepository, MemoryStore, NOW, ReconSource, SPOT, _bars, _runtime, CollectorFile,
)
from tests.test_options_engine import BEAR, BULL, FLAT, _contract, _quote

IST = ZoneInfo("Asia/Kolkata")
PE = _contract(22100, "PE")
FRESH_MARKET_PAUSE = NOW + timedelta(minutes=1)


def _chain(contract, *, quote_age=2, as_of=NOW):
    row = eng.ChainRow(contract, _quote(contract, "50.00", "50.10", age=quote_age))
    return OptionsChainSnapshot(as_of=as_of, spot=SPOT, rows=(row,))


def _stop(contract, price="45", set_at=NOW):
    return ManualStop(Decimal(price), "SYNTHETIC_TEST", set_at, contract.symbol)


def _run(rt, contract, *, price="45", target=None):
    return rt.evaluate(now=NOW, stop=_stop(contract, price), target=target)


def _healthy_runtime(*, closes=BULL, contract=CE, repo=None, store=None, config=None, quote_age=2):
    return _runtime(
        config=config or synthetic_test_config(),
        repo=repo or FlakyRepository(),
        underlying=None,  # replaced below
        options=SyntheticOptionsFeed([_chain(contract, quote_age=quote_age)]),
        store=store,
        reconciliation=ReconSource(),
    )


def _rt(closes, contract, *, repo=None, store=None, config=None, quote_age=2, reconciliation=None,
        collector=None, underlying_end=NOW):
    from src.desk_ops.feeds import SyntheticUnderlyingFeed
    return _runtime(
        config=config or synthetic_test_config(),
        repo=repo or FlakyRepository(),
        underlying=SyntheticUnderlyingFeed(_bars(closes, end=underlying_end)),
        options=SyntheticOptionsFeed([_chain(contract, quote_age=quote_age)]),
        store=store,
        reconciliation=reconciliation if reconciliation is not None else ReconSource(),
        collector=collector,
    )


def _events(rt, kind):
    return [e for e in rt.ledger.repo.events if e.get("event") == kind]


class StageA_StartupAndConfiguration(unittest.TestCase):
    def test_synthetic_config_is_labelled_and_complete(self):
        cfg = synthetic_test_config()
        self.assertEqual(cfg.environment, "SYNTHETIC_TEST")
        self.assertTrue(cfg.is_complete())

    def test_production_like_missing_owner_settings_fail_closed(self):
        cfg = DeskConfig(environment="PRODUCTION_LIKE")
        rt = _runtime(config=cfg, repo=FlakyRepository(), options=SyntheticOptionsFeed([_chain(CE)]),
                      reconciliation=ReconSource())
        self.assertEqual(rt.start(NOW), MONITOR_ONLY)
        decision = _run(rt, CE)
        self.assertEqual(decision.reason_code, BLOCK_NOT_TRADING)
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(rt.ledger.repo.trades, {})
        missing = set(cfg.missing_owner_parameters())
        self.assertIn("risk_settings", missing)
        self.assertIn("max_collector_evidence_age_seconds", missing)


class StageC_D_IntelligenceAndCandidates(unittest.TestCase):
    def test_bullish_context_admits_a_ce_candidate(self):
        rt = _rt(BULL, CE)
        self.assertEqual(rt.start(NOW), TRADING)
        t = _run(rt, CE)
        self.assertEqual(t.bias, und.BIAS_BULLISH)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertEqual(rt.ledger.open.option_type, "CE")

    def test_bearish_context_admits_a_pe_candidate(self):
        rt = _rt(BEAR, PE)
        self.assertEqual(rt.start(NOW), TRADING)
        t = _run(rt, PE)
        self.assertEqual(t.bias, und.BIAS_BEARISH)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertEqual(rt.ledger.open.option_type, "PE")

    def test_neutral_context_creates_no_candidate(self):
        rt = _rt(FLAT, CE)
        self.assertEqual(rt.start(NOW), TRADING)
        t = _run(rt, CE)
        self.assertNotEqual(t.bias, und.BIAS_BULLISH)
        self.assertNotEqual(t.bias, und.BIAS_BEARISH)
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(t.status, pl.STATUS_NO_DIRECTIONAL, t.reason_detail)

    def test_stale_option_quote_is_rejected_not_admitted(self):
        rt = _rt(BULL, CE, quote_age=60)  # quote 60 s old; limit is 10 s in the synthetic settings
        self.assertEqual(rt.start(NOW), TRADING)
        t = _run(rt, CE)
        self.assertNotEqual(t.status, pl.STATUS_ADMITTED)
        self.assertIsNone(rt.ledger.open)

    def test_admitted_quantity_is_whole_lots_of_the_contract_lot_size(self):
        rt = _rt(BULL, CE)
        rt.start(NOW)
        _run(rt, CE)
        trade = next(iter(rt.ledger.repo.trades.values()))
        self.assertGreater(trade["quantity"], 0)
        self.assertEqual(trade["quantity"] % CE.lot_size, 0)


class StageF_PaperLifecycleAndExits(unittest.TestCase):
    def test_stop_loss_exit_writes_one_exit_event(self):
        rt = _rt(BULL, CE)
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        self.assertEqual(len(_events(rt, "ENTRY")), 1)
        exit_result = rt.on_mark(Decimal("44"), FRESH_MARKET_PAUSE)
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")
        self.assertEqual(len(_events(rt, "EXIT")), 1)
        self.assertIsNone(rt.ledger.open)

    def test_target_exit(self):
        rt = _rt(BULL, CE)
        rt.start(NOW)
        t = _run(rt, CE, target=TargetInput(Decimal("56"), "SYNTHETIC_TEST"))
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        exit_result = rt.on_mark(Decimal("56.50"), FRESH_MARKET_PAUSE)
        self.assertEqual(exit_result.exit_reason, "TARGET_PREMIUM")

    def test_end_of_day_exit(self):
        rt = _rt(BULL, CE)
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        at_1520 = FRESH_MARKET_PAUSE  # 15:31 IST, after the 15:20 cut-off below
        exit_result = rt.on_mark(Decimal("50.50"), at_1520, eod_time=time(15, 20))
        self.assertEqual(exit_result.exit_reason, "EOD_CUTOFF")

    def test_daily_report_agrees_with_closed_trade(self):
        rt = _rt(BULL, CE)
        rt.start(NOW)
        _run(rt, CE)
        rt.on_mark(Decimal("44"), FRESH_MARKET_PAUSE)
        report = rt.ledger.daily_report(NOW.date().isoformat())
        self.assertTrue(report["journal_consistent"], report["journal_problems"])
        self.assertEqual(report["trades_closed"], 1)
        self.assertIsNotNone(report["realised_net_pnl"])


class StageG_HealthGatesAndProtection(unittest.TestCase):
    def test_collector_unknown_blocks_admission(self):
        # A collector file with no status record: no evidence, so the collector reads UNKNOWN.
        no_evidence = CollectorFile()
        rt = _rt(BULL, CE, collector=no_evidence.source)
        rt.state = TRADING  # the admission gate, not the start check, must be the one that blocks
        t = _run(rt, CE)
        self.assertEqual(t.reason_code, BLOCK_HEALTH, t.reason_detail)
        self.assertIsNone(rt.ledger.open)

    def test_reconciliation_unknown_blocks_admission(self):
        broken = ReconSource()
        broken.error = RuntimeError("status unavailable")  # the reconciler cannot report: UNKNOWN
        rt = _rt(BULL, CE, reconciliation=broken)
        rt.state = TRADING
        t = _run(rt, CE)
        self.assertEqual(t.reason_code, BLOCK_HEALTH, t.reason_detail)
        self.assertIsNone(rt.ledger.open)

    def test_calendar_coverage_unknown_blocks_admission_from_real_reconciler(self):
        # Real reconciler: a requested date outside verified coverage sets calendar_coverage_unknown.
        cal = NseMarketCalendar(verified_date_ranges=[(datetime(2029, 1, 1).date(), datetime(2029, 12, 31).date())],
                                default_source="SYNTHETIC_TEST bounded calendar")
        rec = NiftyHistoricalReconciler(object(), calendar=cal)
        rec.detect_missing_intervals("1m", NOW - timedelta(minutes=5), NOW, now=NOW)
        self.assertTrue(rec.status().calendar_coverage_unknown)
        rt = _rt(BULL, CE, reconciliation=rec)
        rt.state = TRADING
        self.assertEqual(_run(rt, CE).reason_code, BLOCK_HEALTH)
        self.assertIsNone(rt.ledger.open)

    def test_stale_underlying_data_blocks_admission(self):
        rt = _rt(BULL, CE, underlying_end=NOW - timedelta(hours=2))
        rt.state = TRADING
        self.assertEqual(_run(rt, CE).reason_code, BLOCK_STALE)
        self.assertIsNone(rt.ledger.open)

    def test_daily_loss_limit_breach_blocks_admission(self):
        # A real stop-out at a loss first, then the synthetic daily ceiling is tightened to below that loss.
        rt = _rt(BULL, CE)
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        rt.on_mark(Decimal("45"), FRESH_MARKET_PAUSE)  # stop-out at a loss
        self.assertIsNone(rt.ledger.open)
        base = synthetic_test_config()
        rt.config = dataclasses.replace(
            base, risk_settings=dataclasses.replace(base.risk_settings, daily_loss_ceiling=Decimal("500")))
        second = _run(rt, CE)
        self.assertNotEqual(second.status, pl.STATUS_ADMITTED, second.reason_detail)
        self.assertEqual(len(_events(rt, "ENTRY")), 1)

    def test_open_position_keeps_stop_protection_when_collector_goes_unknown(self):
        collector = CollectorFile()
        collector.append("status", {"persistence_enabled": True, "persistence_healthy": True,
                                    "unpersisted_candles": 0, "capacity_exhausted": False,
                                    "overflow_events": 0, "backpressure_active": False, "dropped_ticks": 0,
                                    "backpressure_dropped_ticks": 0, "last_persistence_error": None,
                                    "connected": True, "shutdown_clean": True}, NOW)
        rt = _rt(BULL, CE, collector=collector.source)
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        # Collector evidence stops being fresh: admission blocks, monitoring must still work.
        rt.collector = None
        self.assertIsNone(rt.on_mark(Decimal("47"), FRESH_MARKET_PAUSE))  # still in position, no exit yet
        exit_result = rt.on_mark(Decimal("44"), NOW + timedelta(minutes=2))
        self.assertIsNotNone(exit_result, "stop must still exit while health gates fail")
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")


class StageH_ShutdownAndRecovery(unittest.TestCase):
    def test_restart_restores_position_and_never_readmits(self):
        store = MemoryStore()
        rt = _rt(BULL, CE, store=store)
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        rt.shutdown()
        self.assertEqual(rt.state, STOPPED)
        restarted = _rt(BULL, CE, repo=rt.ledger.repo, store=store)
        self.assertEqual(restarted.start(NOW), TRADING)
        self.assertIsNotNone(restarted.ledger.open)
        self.assertEqual(_run(restarted, CE).status, pl.STATUS_DUPLICATE)
        self.assertEqual(len(_events(restarted, "ENTRY")), 1)

    def test_recovery_after_health_failure_does_not_admit(self):
        recon = ReconSource(calendar_coverage_unknown=True, reconcile_healthy=False, caught_up=False)
        rt = _rt(BULL, CE, reconciliation=recon)
        self.assertNotEqual(rt.start(NOW), TRADING)
        recon.set(calendar_coverage_unknown=False, reconcile_healthy=True, caught_up=True)
        self.assertEqual(rt.recover(NOW), TRADING)
        self.assertEqual(rt.ledger.repo.trades, {}, "recovery must not place a trade by itself")
        self.assertIsNone(rt.ledger.open)


class StageI_JournalConsistency(unittest.TestCase):
    def test_full_session_journal_has_one_entry_and_one_exit_per_trade(self):
        repo = FlakyRepository()
        rt = _rt(BULL, CE, repo=repo)
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_DUPLICATE)  # no duplicate admission
        rt.on_mark(Decimal("44"), FRESH_MARKET_PAUSE)
        rt.on_mark(Decimal("44"), NOW + timedelta(minutes=3))  # no duplicate exit
        self.assertEqual(len(_events(rt, "ENTRY")), 1)
        self.assertEqual(len(_events(rt, "EXIT")), 1)
        closed = [t for t in repo.trades.values() if t["status"] == "CLOSED"]
        self.assertEqual(len(closed), 1)
        report = rt.ledger.daily_report(NOW.date().isoformat())
        self.assertTrue(report["journal_consistent"], report["journal_problems"])
        self.assertEqual(report["trades_closed"], 1)



# ---- Targeted acceptance gaps (E2E-01 completion) -------------------------------------------------

def _with_settings(config, **changes):
    """Synthetic test configuration with selected risk settings overridden. Never an owner limit."""
    return dataclasses.replace(
        config, risk_settings=dataclasses.replace(config.risk_settings, **changes))


class GapA_PerTradeRiskLimit(unittest.TestCase):
    def test_trade_exceeding_synthetic_per_trade_risk_is_blocked_with_no_position_or_entry(self):
        # One lot of the synthetic CE worst-cases at about 65.5 (50.05 entry to 45 stop, lot 10, costs 15).
        # A synthetic per-trade risk of 60 is below one lot, so sizing must refuse the trade.
        rt = _rt(BULL, CE, config=_with_settings(synthetic_test_config(), per_trade_risk=Decimal("60")))
        self.assertEqual(rt.start(NOW), TRADING)
        t = _run(rt, CE)
        self.assertNotEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertEqual(t.lots, 0)
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(rt.ledger.repo.trades, {})
        self.assertEqual(_events(rt, "ENTRY"), [])


class GapB_MaxTradesPerDay(unittest.TestCase):
    def test_permitted_trades_admitted_then_one_more_blocked_with_consistent_journal(self):
        # Synthetic limit: 2 trades per day. Each trade is stopped out before the next evaluation.
        rt = _rt(BULL, CE, config=_with_settings(synthetic_test_config(), max_trades_per_day=2))
        self.assertEqual(rt.start(NOW), TRADING)
        for stop_price, exit_price in (("45", "44"), ("46", "45")):
            self.assertEqual(_run(rt, CE, price=stop_price).status, pl.STATUS_ADMITTED)
            self.assertIsNotNone(rt.on_mark(Decimal(exit_price), FRESH_MARKET_PAUSE))
        self.assertEqual(len(_events(rt, "ENTRY")), 2)
        third = _run(rt, CE, price="47")
        self.assertNotEqual(third.status, pl.STATUS_ADMITTED, third.reason_detail)
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(len(_events(rt, "ENTRY")), 2, "the refused third trade must not write ENTRY")
        self.assertEqual(len(_events(rt, "EXIT")), 2)
        report = rt.ledger.daily_report(NOW.date().isoformat())
        self.assertTrue(report["journal_consistent"], report["journal_problems"])
        self.assertEqual(report["trades_closed"], 2)


class GapC_OpenInterest(unittest.TestCase):
    """Existing policy: OI is a ranking component (weight 0.15). Low OI lowers the score; unavailable OI is
    dropped and the remaining weights renormalised. OI never rejects a contract by itself."""

    def _two_ce(self, oi_a, oi_b):
        a = _contract(22100, "CE", tag="A")
        b = _contract(22100, "CE", tag="B")
        qa = dataclasses.replace(_quote(a, "50.00", "50.10"), open_interest=oi_a)
        qb = dataclasses.replace(_quote(b, "50.00", "50.10"), open_interest=oi_b)
        return a, b, [eng.ChainRow(a, qa), eng.ChainRow(b, qb)]

    def _report(self, chain):
        from src.options_engine import underlying as und
        ctx = und.assess_underlying(_bars(BULL), und.UnderlyingConfig(), sentiment_regime=None)
        return eng.evaluate_chain(chain, ctx, spot=SPOT, now=NOW, config=eng.EngineConfig())

    def test_valid_open_interest_ranks_the_higher_oi_contract_first(self):
        a, b, chain = self._two_ce(oi_a=100, oi_b=50000)
        report = self._report(chain)
        self.assertEqual(report.candidates[0].symbol, b.symbol)
        self.assertEqual(len(report.rejected), 0)

    def test_insufficient_open_interest_is_ranked_lower_not_rejected(self):
        a, b, chain = self._two_ce(oi_a=1, oi_b=50000)
        report = self._report(chain)
        self.assertEqual(report.candidates[0].symbol, b.symbol)
        ranked = {c.symbol: c for c in report.candidates}
        self.assertIn(a.symbol, ranked, "low OI must remain an eligible candidate")
        self.assertEqual(len(report.rejected), 0)

    def test_unavailable_open_interest_is_renormalised_not_scored_as_zero(self):
        a, b, chain = self._two_ce(oi_a=None, oi_b=50000)
        report = self._report(chain)
        ranked = {c.symbol: c for c in report.candidates}
        self.assertIn(a.symbol, ranked)
        self.assertGreater(ranked[a.symbol].score, Decimal("0"))
        self.assertTrue(any("UNAVAILABLE" in line for line in ranked[a.symbol].rationale))
        self.assertTrue(any("redistributed" in line for line in ranked[a.symbol].rationale))
        self.assertEqual(len(report.rejected), 0)

    def test_runtime_admits_on_valid_open_interest_chain(self):
        a, b, chain = self._two_ce(oi_a=100, oi_b=50000)
        from src.desk_ops.feeds import SyntheticUnderlyingFeed
        rt = _runtime(config=synthetic_test_config(), repo=FlakyRepository(),
                      underlying=SyntheticUnderlyingFeed(_bars(BULL)),
                      options=SyntheticOptionsFeed([OptionsChainSnapshot(as_of=NOW, spot=SPOT, rows=tuple(chain))]),
                      reconciliation=ReconSource())
        self.assertEqual(rt.start(NOW), TRADING)
        t = rt.evaluate(now=NOW, stop=_stop(b), target=None)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertEqual(rt.ledger.open.symbol, b.symbol)


class GapD_SnapshotLevelStaleness(unittest.TestCase):
    def test_stale_snapshot_blocks_admission_and_open_position_stays_monitored(self):
        rt = _rt(BULL, CE)
        self.assertEqual(rt.start(NOW), TRADING)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        # Options snapshot 60 s old against a 10 s synthetic freshness limit; quotes inside it are stale too.
        rt.options = SyntheticOptionsFeed([_chain(CE, as_of=NOW - timedelta(seconds=60))])
        blocked = _run(rt, CE, price="46")
        self.assertEqual(blocked.reason_code, BLOCK_STALE, blocked.reason_detail)
        self.assertIsNotNone(rt.ledger.open, "the open position must survive a blocked evaluation")
        self.assertEqual(len(_events(rt, "ENTRY")), 1, "a blocked cycle must not write a second ENTRY")
        exit_result = rt.on_mark(Decimal("44"), FRESH_MARKET_PAUSE)
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")


class GapE_ReconciliationCatchUpAfterRestart(unittest.TestCase):
    """Fake PostgreSQL semantics: a shared FakeRepo keeps bars across a simulated restart. The restarted
    reconciler is a new object that scans the same durable store. Not a real database."""

    IST_NOW = datetime(2030, 1, 4, 15, 30, tzinfo=IST)  # same instant as the desk NOW (10:00 UTC)

    def _reconciler(self, repo, provider_handler, conn):
        from src.integrations.kite.reconciler import NiftyHistoricalReconciler
        from tests.test_kite_reconciler import FakeProvider
        return NiftyHistoricalReconciler(
            FakeProvider(provider_handler),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            timeframes=(TIMEFRAME_1M,),
            completion_grace_seconds=0.0,
            clock=lambda: self.IST_NOW,
            calendar=verified_test_calendar(),
        )

    def _drain(self, rec):
        for _ in range(50):
            if not rec.process_next_window()[0]:
                break

    def test_gap_survives_restart_catch_up_restores_gate_and_nothing_is_admitted(self):
        from src.market_data.session import IST as _IST  # noqa: F401  (same zone object as T0)
        from tests.test_kite_reconciler import FakeDbConnection, FakeRepo, _bar as kite_bar
        from tests.test_reconciliation_ledger import _serve

        t_start = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        # Durable store already holds 09:15 and 09:17 1m bars: 09:16 is the unresolved gap.
        conn = FakeDbConnection()
        repo = FakeRepo(conn, initial_bars=[kite_bar(t_start, timeframe=TIMEFRAME_1M),
                                             kite_bar(t_start + timedelta(minutes=2), timeframe=TIMEFRAME_1M)])
        window_end = t_start + timedelta(minutes=3)

        # Run 1: the provider cannot supply the missing bar, so the gap stays unresolved.
        run1 = self._reconciler(repo, lambda *a: (), conn)
        run1.scan_gaps(start=t_start, end=window_end, now=self.IST_NOW)
        self._drain(run1)
        s1 = run1.status()
        self.assertGreaterEqual(s1.unresolved_gap_windows, 1)
        self.assertFalse(s1.reconcile_healthy)
        self.assertFalse(s1.caught_up)

        # Controlled shutdown and restart: a new reconciler on the same durable store; provider recovers.
        run2 = self._reconciler(repo, _serve([t_start + timedelta(minutes=1)]), conn)
        run2.scan_gaps(start=t_start, end=window_end, now=self.IST_NOW)
        self._drain(run2)
        s2 = run2.status()
        self.assertEqual(s2.unresolved_gap_windows, 0)
        self.assertTrue(s2.caught_up)
        self.assertTrue(s2.reconcile_healthy)
        self.assertFalse(s2.calendar_coverage_unknown)

        # Desk side: the restarted reconciler feeds the health gate; recovery must not admit a trade.
        from src.desk_ops.feeds import SyntheticUnderlyingFeed
        rt = _runtime(config=synthetic_test_config(), repo=FlakyRepository(),
                      underlying=SyntheticUnderlyingFeed(_bars(BULL)),
                      options=SyntheticOptionsFeed([_chain(CE)]), reconciliation=run2)
        self.assertEqual(rt.start(NOW), TRADING)
        self.assertEqual(rt.ledger.repo.trades, {}, "restart and recovery must not place a trade")
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(_events(rt, "ENTRY"), [])

    def test_unresolved_gap_after_restart_keeps_admission_blocked(self):
        from src.desk_ops.feeds import SyntheticUnderlyingFeed
        from tests.test_kite_reconciler import FakeDbConnection, FakeRepo, _bar as kite_bar
        t_start = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        conn = FakeDbConnection()
        repo = FakeRepo(conn, initial_bars=[kite_bar(t_start, timeframe=TIMEFRAME_1M),
                                             kite_bar(t_start + timedelta(minutes=2), timeframe=TIMEFRAME_1M)])
        restarted = self._reconciler(repo, lambda *a: (), conn)
        restarted.scan_gaps(start=t_start, end=t_start + timedelta(minutes=3), now=self.IST_NOW)
        self._drain(restarted)
        rt = _runtime(config=synthetic_test_config(), repo=FlakyRepository(),
                      underlying=SyntheticUnderlyingFeed(_bars(BULL)),
                      options=SyntheticOptionsFeed([_chain(CE)]), reconciliation=restarted)
        self.assertNotEqual(rt.start(NOW), TRADING)
        self.assertEqual(rt.ledger.repo.trades, {})


if __name__ == "__main__":
    unittest.main()
