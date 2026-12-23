"""E2E-02 PostgreSQL-backed operational rehearsal of the NIFTY options desk (SYNTHETIC_TEST only).

The E2E-01 offline rehearsal proved the desk components together against the in-memory repository. This module
runs the same operational paths against the real ``paper_test`` PostgreSQL database through
``PostgresOptionsPaperRepository``, reached only via ``PAPER_L11_TEST_DSN`` and skipped without it.

Real components: DeskRuntime, the options workflow, the PostgreSQL paper repository and its unit of work.
Synthetic inputs only, every one labelled SYNTHETIC_TEST. No Kite, collector process, broker, or trading_desk.

Stages that need no database (config and owner-setting blocking, fail-closed startup) are exercised here against
PostgreSQL too. The unreachable-database case uses an injected connection failure, because no real server is
being made unavailable. Each test starts from a database verified empty and wipes its own rows afterwards.
"""

import unittest
from datetime import time, timedelta
from decimal import Decimal

from src.desk_ops.config import DeskConfig, synthetic_test_config
from src.desk_ops.feeds import SyntheticOptionsFeed, SyntheticUnderlyingFeed
from src.desk_ops.runtime import BLOCK_HEALTH, BLOCK_NOT_TRADING, MONITOR_ONLY, TRADING, DeskRuntime, StartupRefused
from src.options_engine import pipeline as pl
from src.options_paper.postgres_repository import PostgresOptionsPaperRepository
from src.options_paper.service import OptionsPaperService, TargetInput
from tests.test_desk_ops import CE, NOW, CollectorFile, ReconSource, _bars, BULL_CLOSES, collector_status
from tests.test_offline_operational_rehearsal import FRESH_MARKET_PAUSE, _chain, _run
from tests.test_options_postgres_integration import LIVE, SKIP_REASON, _connect, _LiveBase


def _safe_ping(repo):
    try:
        return repo.ping()
    except Exception:  # noqa: BLE001 - an unreachable database is a failed probe, not a crash
        return False


def _pg_runtime(repo, *, config=None, collector=None, store=None, reconciliation=None):
    if collector is None:
        collector = CollectorFile()
        collector.append("status", collector_status(), NOW)
    return DeskRuntime(
        config=config or synthetic_test_config(),
        underlying=SyntheticUnderlyingFeed(_bars(BULL_CLOSES)),
        options=SyntheticOptionsFeed([_chain(CE)]),
        ledger=OptionsPaperService(repo),
        database_ping=lambda: _safe_ping(repo),
        store=store,
        collector=collector,
        reconciliation=reconciliation if reconciliation is not None else ReconSource(),
    )


class PgRehearsalBase(_LiveBase):
    def setUp(self):
        self._verify_empty()  # refuse to run over any pre-existing record

    def tearDown(self):
        cur = self.admin.cursor()
        cur.execute("DELETE FROM options_trade_events")
        cur.execute("DELETE FROM options_paper_trades")
        cur.execute("DELETE FROM options_candidates")
        self._verify_empty()

    def events(self, repo, kind):
        return [e for e in repo.list_events() if e.get("event") == kind]


@unittest.skipUnless(LIVE, SKIP_REASON)
class PgStartupAndConfigurationTests(PgRehearsalBase):
    def test_missing_owner_settings_block_admission_with_no_rows_written(self):
        cfg = DeskConfig(environment="PRODUCTION_LIKE")
        rt = _pg_runtime(self.repo(), config=cfg)
        self.assertEqual(rt.start(NOW), MONITOR_ONLY)
        decision = _run(rt, CE)
        self.assertEqual(decision.reason_code, BLOCK_NOT_TRADING)
        self.assertIsNone(OptionsPaperService(self.repo()).open)
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_paper_trades", ()), 0)
        self.assertIn("risk_settings", set(cfg.missing_owner_parameters()))

    def test_unreachable_database_refuses_startup(self):
        def _injected_unreachable():  # injected failure: no real server is involved
            raise ConnectionError("injected: database unreachable")

        rt = _pg_runtime(PostgresOptionsPaperRepository(_injected_unreachable))
        with self.assertRaises(StartupRefused):
            rt.start(NOW)


@unittest.skipUnless(LIVE, SKIP_REASON)
class PgAdmissionAndExitRehearsalTests(PgRehearsalBase):
    def test_bullish_admission_persists_candidate_trade_and_entry(self):
        rt = _pg_runtime(self.repo())
        self.assertEqual(rt.start(NOW), TRADING)
        t = _run(rt, CE)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        fresh = self.repo()
        self.assertEqual(fresh.get_candidate(t.trace_id)["paper_trade_id"], t.paper_trade_id)
        self.assertEqual(fresh.get_trade(t.paper_trade_id)["status"], "OPEN")
        entries = self.events(fresh, "ENTRY")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["key"], f"{t.paper_trade_id}:ENTRY")

    def test_stop_loss_exit_persists_once_and_closes_the_position(self):
        rt = _pg_runtime(self.repo())
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        exit_result = rt.on_mark(Decimal("44"), FRESH_MARKET_PAUSE)
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")
        self.assertIsNone(OptionsPaperService(self.repo()).open)
        self.assertEqual(len(self.events(self.repo(), "EXIT")), 1)

    def test_target_exit_persists(self):
        rt = _pg_runtime(self.repo())
        rt.start(NOW)
        t = _run(rt, CE, target=TargetInput(Decimal("56"), "SYNTHETIC_TEST"))
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        exit_result = rt.on_mark(Decimal("56.50"), FRESH_MARKET_PAUSE)
        self.assertEqual(exit_result.exit_reason, "TARGET_PREMIUM")
        self.assertEqual(len(self.events(self.repo(), "EXIT")), 1)

    def test_end_of_day_exit_persists(self):
        rt = _pg_runtime(self.repo())
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        # NOW is 15:30 IST, past the 15:20 cutoff; the mark is one minute later.
        exit_result = rt.on_mark(Decimal("50.50"), FRESH_MARKET_PAUSE, eod_time=time(15, 20))
        self.assertEqual(exit_result.exit_reason, "EOD_CUTOFF")
        self.assertIsNone(OptionsPaperService(self.repo()).open)

    def test_daily_report_is_consistent_with_persisted_journal(self):
        rt = _pg_runtime(self.repo())
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        rt.on_mark(Decimal("44"), FRESH_MARKET_PAUSE)
        report = OptionsPaperService(self.repo()).daily_report(NOW.date().isoformat())
        self.assertTrue(report["journal_consistent"], report["journal_problems"])
        self.assertEqual(report["trades_opened"], 1)
        self.assertEqual(report["trades_closed"], 1)

    def test_collector_failure_blocks_new_admission_while_open_position_is_still_stopped_out(self):
        rt = _pg_runtime(self.repo())
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        rt.collector = None  # health evidence lost after admission
        blocked = _run(rt, CE)
        self.assertEqual(blocked.reason_code, BLOCK_HEALTH, blocked.reason_detail)
        self.assertEqual(len(self.events(self.repo(), "ENTRY")), 1, "no second admission may be written")
        exit_result = rt.on_mark(Decimal("44"), NOW + timedelta(minutes=2))
        self.assertIsNotNone(exit_result, "stop protection must keep working while health gates fail")
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")

    def test_reconciliation_failure_blocks_admission_with_no_rows_written(self):
        # Health is re-checked at admission time, so a runtime that starts TRADING must still refuse to admit
        # once the reconciler cannot report. The state is forced to TRADING to isolate the admission-time gate.
        broken = ReconSource()
        broken.error = RuntimeError("status unavailable")
        rt = _pg_runtime(self.repo(), reconciliation=broken)
        rt.state = TRADING
        t = _run(rt, CE)
        self.assertEqual(t.reason_code, BLOCK_HEALTH, t.reason_detail)
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_paper_trades", ()), 0)
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events", ()), 0)


@unittest.skipUnless(LIVE, SKIP_REASON)
class PgRestartRehearsalTests(PgRehearsalBase):
    def test_restart_restores_open_position_and_never_readmits(self):
        rt = _pg_runtime(self.repo())
        rt.start(NOW)
        t = _run(rt, CE)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        rt.shutdown()
        restarted = _pg_runtime(self.repo())  # a new connection reads only what PostgreSQL holds
        self.assertEqual(restarted.start(NOW), TRADING)
        self.assertIsNotNone(restarted.ledger.open)
        self.assertEqual(restarted.ledger.open.trade_id, t.paper_trade_id)
        again = _run(restarted, CE)
        self.assertEqual(again.status, pl.STATUS_DUPLICATE, again.reason_detail)
        self.assertEqual(len(self.events(self.repo(), "ENTRY")), 1)

    def test_restart_then_stop_exit_closes_exactly_once(self):
        rt = _pg_runtime(self.repo())
        rt.start(NOW)
        self.assertEqual(_run(rt, CE).status, pl.STATUS_ADMITTED)
        rt.shutdown()
        restarted = _pg_runtime(self.repo())
        restarted.start(NOW)
        self.assertIsNotNone(restarted.on_mark(Decimal("44"), FRESH_MARKET_PAUSE))
        self.assertIsNone(restarted.on_mark(Decimal("43"), NOW + timedelta(minutes=3)))
        self.assertEqual(len(self.events(self.repo(), "EXIT")), 1)


if __name__ == "__main__":
    unittest.main()
