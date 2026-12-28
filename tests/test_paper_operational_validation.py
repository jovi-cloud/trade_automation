"""End-to-end operational PAPER trading validation suite.

Clearly distinguishes:
- Isolated deterministic fixtures (temp SQLite + mocked option feed + stdlib HTTP)
  for exercising the 12-stage simulated PAPER trade lifecycle, risk limits, and
  restart recovery without touching production PAPER state or broker APIs.
- Real PostgreSQL NIFTY index integration (`test_05`) verifying live-bar
  consumption remains non-executable while NFO options access is deferred.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import gc
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication

from src.desk_ops.live_paper_app import (
    APP_RUNNING,
    APP_STOPPED,
    LivePaperAppError,
    LivePaperAppPaths,
    LivePaperApplication,
)
from src.desk_ops.live_paper_app_server import LivePaperAppServer
from src.desk_ops.live_paper_provider import mocked_ready_factories
from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence
from src.desk_ops.ops_bars_reader import LiveBarsResult, read_ops_completed_bars
from src.desk_ops.owner_inputs import load_desk_config_json
from src.desk_ops.trade_decision_engine import (
    DECISION_DATA_UNAVAILABLE,
    DECISION_QUALIFIED,
    DECISION_REJECTED,
    evaluate_risk_constraints,
    evaluate_trade_decision,
)
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.market_data.models import MarketBar
from src.operational_risk import option_sizing as os_
from src.options_paper.service import OptionsPaperService, TargetInput
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from src.risk.config import TradeCosts
from src.desk_ops.continuous import ContinuousSession
from src.desk_ops.replay import ReplayClock
from src.qorvex_ui.main_window import QorvexMainWindow
from tests.test_m14_paper_lifecycle import (
    FlakyRepository,
    MONITOR_ONLY,
    _MemoryObservationSource,
    _runtime as _m14_runtime,
    _stop as _m14_stop,
    entry_stop,
    entry_target,
    open_runtime,
    target_scenario,
)
from tests.test_m16_3_live_paper_app import (
    FakeTicker,
    _collector,
    _ingest_full,
    _live_feed,
    _option_packet,
    _stop_for,
    _underlying,
)
from tests.test_desk_ops import ReconSource
from tests.test_options_engine import NOW

IST = ZoneInfo("Asia/Kolkata")
REPO_ROOT = Path(__file__).resolve().parents[1]
OWNER_DESK_CONFIG = REPO_ROOT / "config" / "operator" / "desk_config.json"


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


class PaperOperationalValidationTests(unittest.TestCase):
    def test_01_safety_gates_and_owner_config_intact(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        cfg = load_desk_config_json(OWNER_DESK_CONFIG)
        self.assertEqual(cfg.risk_profile_id, "risk-048a296946848830")
        self.assertEqual(cfg.risk_settings.per_trade_risk, Decimal("100"))
        self.assertEqual(cfg.risk_settings.daily_loss_ceiling, Decimal("400"))
        self.assertEqual(cfg.risk_settings.max_trades_per_day, 3)
        self.assertEqual(cfg.risk_settings.max_open_positions, 1)
        self.assertEqual(cfg.risk_settings.max_exposure, Decimal("10000"))

    @unittest.skip(
        "M3 data compliance: LivePaperApplication over a Kite live feed is refused; synthetic PAPER lifecycle "
        "remains covered by test_03..08 here and tests/test_m3_kite_data_compliance.py covers the refusal"
    )
    def test_02_full_12_stage_paper_lifecycle_and_ui_integration(self) -> None:
        _ensure_qapp()
        with tempfile.TemporaryDirectory(prefix="qorvex_op_val_", ignore_cleanup_errors=True) as td:
            root = Path(td)
            cfg_copy = root / "desk_config.json"
            shutil.copy2(OWNER_DESK_CONFIG, cfg_copy)
            journal = root / "paper_session.sqlite"

            # 1-2. Fixture market data & option feed (explicitly isolated from live/prod)
            live = _live_feed()
            _ingest_full(live)
            stop, ce = _stop_for(live)
            cfg = load_desk_config_json(cfg_copy)

            factories = mocked_ready_factories(
                live_feed=live,
                underlying=_underlying(),
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                config=cfg,
                ticker=FakeTicker(),
            )
            import json

            target_json = root / "target.json"
            target_json.write_text(
                json.dumps(
                    {
                        "target_premium": "55",
                        "reason": "FIXTURE_TARGET",
                        "set_at": NOW.isoformat(),
                        "symbol": ce.tradingsymbol,
                    }
                ),
                encoding="utf-8",
            )
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=journal, desk_config=cfg_copy, target=target_json),
                factories=factories,
                clock_start=NOW,
                session_end=NOW + timedelta(seconds=30),
                confirm_live_market_data_paper=True,
                connect_on_start=False,
                sleeper=lambda _d: time.sleep(0.01),
            )
            server = LivePaperAppServer(app, host="127.0.0.1", port=0)
            url = server.start()
            try:
                # 1. Start without runtime confirmation (production path) must fail closed
                unconfirmed_app = LivePaperApplication(
                    paths=LivePaperAppPaths(journal=journal, desk_config=cfg_copy),
                    confirm_live_market_data_paper=True,
                    connect_on_start=False,
                )
                with self.assertRaises(LivePaperAppError):
                    unconfirmed_app.start()

                # 2. Confirm risk on production path & test-profile on mocked fixture app
                prod_conf = unconfirmed_app.confirm_risk_profile()
                self.assertTrue(prod_conf["confirmation"]["confirmed"])
                conf = app.confirm_test_risk_profile(prod_conf)
                self.assertTrue(conf["confirmation"]["confirmed"])
                started = app.start()
                self.assertEqual(started["app_state"], APP_RUNNING)

                # Wait briefly for loop to ingest & admit/enter simulated trade
                deadline = time.monotonic() + 3.0
                snap = app.snapshot()
                while time.monotonic() < deadline and snap.get("open_position") is None and not snap.get("closed_trades"):
                    time.sleep(0.02)
                    snap = app.snapshot()

                # Push target-hit quote on fixture option to drive simulated exit & P&L accounting
                if snap.get("open_position") is not None:
                    live.ingest_packets(
                        [_option_packet(ce.instrument_token, "56.00", "56.10", 56.05, NOW + timedelta(seconds=5))],
                        received_at=NOW + timedelta(seconds=5),
                    )
                    deadline = time.monotonic() + 3.0
                    while time.monotonic() < deadline and not snap.get("closed_trades"):
                        time.sleep(0.02)
                        snap = app.snapshot()

                # Stop session cleanly
                stopped = app.stop()
                self.assertEqual(stopped["app_state"], APP_STOPPED)

                # Verify UI over RemoteDeskEngineBoundary matches authoritative engine & SQLite
                local_ro = LocalDeskEngineBoundary(project_root=root, paper_app=None, journal_path=journal)
                remote = RemoteDeskEngineBoundary(url, local_boundary=local_ro)
                win = QorvexMainWindow(
                    boundary=remote,
                    journal_path=journal,
                    preferences_path=root / "prefs.json",
                    project_root=root,
                )
                try:
                    win.refresh()
                    j_snap = remote.read_trade_journal()
                    p_snap = remote.read_performance()
                    self.assertEqual(len(j_snap.trades), len(app.snapshot()["closed_trades"]))
                    self.assertEqual(p_snap.closed_trades, len(j_snap.trades))
                    self.assertIn("REAL EXEC: DISABLED", win.pill_real.text())
                finally:
                    win.close()
            finally:
                server.stop()
                gc.collect()

    def test_03_risk_limits_stale_invalid_and_duplicate_entry_rejections(self) -> None:
        cfg = load_desk_config_json(OWNER_DESK_CONFIG)
        # Risk limits enforced
        self.assertEqual(
            evaluate_risk_constraints(desk_config=cfg, trades_today=cfg.risk_settings.max_trades_per_day).status,
            "REJECTED",
        )
        self.assertEqual(
            evaluate_risk_constraints(desk_config=cfg, daily_loss=cfg.risk_settings.daily_loss_ceiling).status,
            "REJECTED",
        )
        self.assertEqual(
            evaluate_risk_constraints(desk_config=cfg, open_positions=cfg.risk_settings.max_open_positions).status,
            "REJECTED",
        )
        self.assertEqual(
            evaluate_risk_constraints(desk_config=cfg, current_exposure=cfg.risk_settings.max_exposure).status,
            "REJECTED",
        )

        # Stale / incomplete / invalid market data rejected
        t0 = datetime(2026, 12, 18, 14, 30, 0, tzinfo=IST)
        bars_1m = tuple(
            MarketBar("NIFTY", "NSE", "1m", t0 - timedelta(minutes=15 - i), Decimal("25700"), Decimal("25710"), Decimal("25695"), Decimal("25705") + Decimal(i), 0, "fixture", True, "UNAVAILABLE")
            for i in range(15)
        )
        bars_5m = tuple(
            MarketBar("NIFTY", "NSE", "5m", t0 - timedelta(minutes=5 * (15 - i)), Decimal("25700"), Decimal("25715"), Decimal("25695"), Decimal("25710") + Decimal(i * 2), 0, "fixture", True, "UNAVAILABLE")
            for i in range(15)
        )
        r1_ok = LiveBarsResult("NIFTY", "1m", bars_1m, "FIXTURE", "fixture", bars_1m[-1].timestamp, 30.0, "FRESH")
        r5_stale = LiveBarsResult("NIFTY", "5m", bars_5m, "FIXTURE", "fixture", bars_5m[-1].timestamp, 900.0, "STALE")
        r5_empty = LiveBarsResult("NIFTY", "5m", (), "FIXTURE", "UNAVAILABLE", None, None, "UNAVAILABLE", "No bars")
        r5_bad = LiveBarsResult(
            "BANKNIFTY",
            "5m",
            tuple(
                MarketBar("BANKNIFTY", "NSE", "5m", b.timestamp, b.open, b.high, b.low, b.close, 0, "fixture", True, "UNAVAILABLE")
                for b in bars_5m
            ),
            "FIXTURE",
            "fixture",
            bars_5m[-1].timestamp,
            30.0,
            "FRESH",
        )

        risk_ok = evaluate_risk_constraints(desk_config=cfg)
        self.assertEqual(
            evaluate_trade_decision(
                evaluate_live_nifty_intelligence(bars_1m_result=r1_ok, bars_5m_result=r5_stale, now=t0, record_history=False),
                risk=risk_ok,
                now=t0,
            ).final_decision,
            DECISION_REJECTED,
        )
        self.assertEqual(
            evaluate_trade_decision(
                evaluate_live_nifty_intelligence(bars_1m_result=r1_ok, bars_5m_result=r5_empty, now=t0, record_history=False),
                risk=risk_ok,
                now=t0,
            ).final_decision,
            DECISION_DATA_UNAVAILABLE,
        )
        self.assertEqual(
            evaluate_trade_decision(
                evaluate_live_nifty_intelligence(bars_1m_result=r1_ok, bars_5m_result=r5_bad, now=t0, record_history=False),
                risk=risk_ok,
                now=t0,
            ).final_decision,
            DECISION_REJECTED,
        )

    def test_04_persistence_and_restart_recovery_reconciles_without_duplicates(self) -> None:
        with tempfile.TemporaryDirectory(prefix="qorvex_rec_val_") as td:
            journal = Path(td) / "recovery.sqlite"
            repo = SqliteOptionsPaperRepository(journal)
            recovery = repo.open_session()
            observations = target_scenario(NOW)
            with open_runtime(observations, repository=repo) as runtime:
                controller = ContinuousSession(
                    runtime=runtime,
                    source=_MemoryObservationSource(observations),
                    clock=ReplayClock(observations[0].at, timedelta(seconds=20)),
                    stop=entry_stop(observations),
                    target=entry_target(),
                    journal=repo,
                    recovery=recovery,
                )
                report = controller.run(crash_after=2)
                self.assertIsNotNone(report.open_trade_id)
                trade_id = report.open_trade_id

            # Simulate restart on the same SQLite journal
            restored = SqliteOptionsPaperRepository(journal)
            recovery2 = restored.open_session()
            self.assertTrue(recovery2.resumed)
            self.assertEqual(recovery2.open_positions, 1)
            self.assertEqual(recovery2.open_trade_id, trade_id)
            trade = restored.get_trade(trade_id)
            self.assertEqual(trade["status"], "OPEN")

            ledger = OptionsPaperService(restored)
            self.assertIsNotNone(ledger.open)
            # Duplicate admission for the same trace_id must be blocked
            self.assertFalse(ledger.can_admit(trade["trace_id"])[0])

            # Mark exit after recovery
            result = ledger.mark(Decimal("60"), NOW + timedelta(minutes=5))
            self.assertEqual(result.exit_reason, "TARGET_PREMIUM")
            self.assertEqual(result.net_pnl, Decimal("1267.50"))
            self.assertIsNone(ledger.open)
            restored.close_session()
            restored.close()
            gc.collect()

    @unittest.skipUnless(os.environ.get("NIFTY_OPS_DSN", "").strip(), "Live NIFTY_OPS_DSN not configured")
    def test_05_live_postgres_nifty_index_never_confused_with_fixtures_and_non_executable(self) -> None:
        r1 = read_ops_completed_bars(timeframe="1m", limit=60)
        r5 = read_ops_completed_bars(timeframe="5m", limit=60)
        self.assertEqual(r1.source, "POSTGRES_NIFTY_OPS")
        self.assertEqual(r5.source, "POSTGRES_NIFTY_OPS")
        rep = evaluate_live_nifty_intelligence(bars_1m_result=r1, bars_5m_result=r5, record_history=False)
        cfg = load_desk_config_json(OWNER_DESK_CONFIG)
        dec = evaluate_trade_decision(rep, risk=evaluate_risk_constraints(desk_config=cfg))
        self.assertFalse(dec.executable_options_ready)
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_06_owner_approved_100_inr_per_trade_risk_limit_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="qorvex_risk100_") as td:
            cfg_copy = Path(td) / "desk_config.json"
            shutil.copy2(OWNER_DESK_CONFIG, cfg_copy)
            cfg = load_desk_config_json(cfg_copy)
            self.assertEqual(cfg.risk_settings.per_trade_risk, Decimal("100"))

            from datetime import date as _date

            contract = os_.ContractMetadata(
                symbol="FIXTURE_NIFTY_CE_RISK100",
                underlying="NIFTY",
                option_type="CE",
                expiry=_date(2030, 1, 31),
                strike=Decimal("25700"),
                lot_size=65,
                multiplier=Decimal("1"),
                tick_size=Decimal("0.05"),
                as_of=NOW - timedelta(days=1),
            )
            quote = os_.OptionQuote(
                symbol=contract.symbol,
                bid=Decimal("50.00"),
                ask=Decimal("50.50"),
                quote_time=NOW - timedelta(seconds=2),
                volume=5000,
                open_interest=20000,
            )
            # 1 lot * (50.00 - 47.00) * 65 + (10 + 5) = 210.00 > 100.00 owner-approved cap
            decision = os_.size_option_trade(
                candidate_id="fixture-risk-100",
                contract=contract,
                quote=quote,
                entry_premium=Decimal("50.00"),
                stop_premium=Decimal("47.00"),
                settings=cfg.risk_settings,
                bounds=cfg.risk_bounds,
                cost_per_lot=TradeCosts(
                    transaction_costs=cfg.cost_per_lot.transaction_costs,
                    slippage=cfg.cost_per_lot.slippage,
                ),
                now=NOW,
                trades_today=0,
                open_positions=0,
                daily_realized_loss=Decimal("0"),
                open_exposure=Decimal("0"),
            )
            self.assertFalse(decision.approved)
            self.assertEqual(decision.reason_code, os_.MIN_LOT_EXCEEDS_RISK)

    def test_07_failed_entry_creates_no_fill_and_reconciles_journal(self) -> None:
        repo = FlakyRepository()
        rt = _m14_runtime(repo=repo)
        rt.start(NOW)
        repo.down = True
        trace = rt.evaluate(now=NOW, stop=_m14_stop(), target=None)
        repo.down = False
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(rt.ledger.trade_count, 0)
        self.assertEqual(len(repo.list_trades()), 0)
        self.assertEqual(rt.state, MONITOR_ONLY)
        self.assertNotEqual(trace.status, "ADMITTED")

    def test_08_restart_recovery_preserves_daily_count_pnl_and_loss_limit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="qorvex_rec_risk_", ignore_cleanup_errors=True) as td:
            journal = Path(td) / "rec_risk.sqlite"
            cfg = load_desk_config_json(OWNER_DESK_CONFIG)
            repo = SqliteOptionsPaperRepository(journal)
            repo.open_session()
            observations = target_scenario(NOW)
            with open_runtime(observations, repository=repo) as runtime:
                controller = ContinuousSession(
                    runtime=runtime,
                    source=_MemoryObservationSource(observations),
                    clock=ReplayClock(observations[0].at, timedelta(seconds=20)),
                    stop=entry_stop(observations),
                    target=entry_target(),
                    journal=repo,
                )
                controller.run()

            restored = SqliteOptionsPaperRepository(journal)
            recovery = restored.open_session()
            self.assertFalse(recovery.resumed)
            ledger = OptionsPaperService(restored)
            report = ledger.daily_report(NOW.date().isoformat())
            self.assertEqual(report["trades_closed"], 1)
            self.assertEqual(ledger.trade_count, 1)
            # Recovered daily count & PnL feed directly into risk continuity
            risk_after = evaluate_risk_constraints(
                desk_config=cfg,
                trades_today=ledger.trade_count,
                daily_loss=max(Decimal("0"), -Decimal(str(report["realised_net_pnl"]))),
            )
            self.assertEqual(risk_after.status, "APPROVED")
            restored.close_session()
            restored.close()
            gc.collect()


if __name__ == "__main__":
    unittest.main()
