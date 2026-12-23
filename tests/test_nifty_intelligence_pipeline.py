"""End-to-end tests for live NIFTY index intelligence, decision history, IPC, and UI."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication

from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication
from src.desk_ops.live_paper_app_server import LivePaperAppServer
from src.desk_ops.nifty_intelligence import (
    evaluate_live_nifty_intelligence,
    list_analysis_history,
)
from src.desk_ops.ops_bars_reader import LiveBarsResult, read_ops_completed_bars
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.market_data.models import MarketBar, VOLUME_UNAVAILABLE
from src.qorvex_ui.screens import DashboardScreen, MarketIntelligenceScreen

IST = ZoneInfo("Asia/Kolkata")


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def _make_bars(
    now_ist: datetime,
    *,
    timeframe: str = "5m",
    symbol: str = "NIFTY",
    count: int = 12,
    volume_status: str = "AVAILABLE",
    volume: int | None = 1000,
) -> tuple[MarketBar, ...]:
    step = 5 if timeframe == "5m" else 1
    return tuple(
        MarketBar(
            symbol=symbol,
            exchange="NSE",
            timeframe=timeframe,
            timestamp=now_ist - timedelta(minutes=step * (count - i)),
            open=Decimal("25700") + Decimal(i * 4),
            high=Decimal("25712") + Decimal(i * 4),
            low=Decimal("25696") + Decimal(i * 4),
            close=Decimal("25708") + Decimal(i * 4),
            volume=volume if volume_status == "AVAILABLE" else 0,
            source="kite_websocket",
            is_complete=True,
            volume_status=volume_status,
        )
        for i in range(count)
    )


class NiftyIntelligencePipelineTests(unittest.TestCase):
    def test_01_safety_gates_remain_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_02_fresh_analysis_reproducible_and_no_duplicate_history_on_refresh(self) -> None:
        now_ist = datetime(2026, 12, 18, 14, 30, 0, tzinfo=IST)
        b1 = _make_bars(now_ist, timeframe="1m", count=15, volume_status=VOLUME_UNAVAILABLE, volume=None)
        b5 = _make_bars(now_ist, timeframe="5m", count=15, volume_status=VOLUME_UNAVAILABLE, volume=None)
        r1 = LiveBarsResult("NIFTY", "1m", b1, "POSTGRES_NIFTY_OPS", "kite_websocket", b1[-1].timestamp, 30.0, "FRESH")
        r5 = LiveBarsResult("NIFTY", "5m", b5, "POSTGRES_NIFTY_OPS", "kite_websocket", b5[-1].timestamp, 60.0, "FRESH")

        with tempfile.TemporaryDirectory() as td:
            journal = Path(td) / "paper_session.sqlite"
            rep1 = evaluate_live_nifty_intelligence(
                bars_1m_result=r1, bars_5m_result=r5, journal_path=journal, now=now_ist
            )
            rep2 = evaluate_live_nifty_intelligence(
                bars_1m_result=r1, bars_5m_result=r5, journal_path=journal, now=now_ist + timedelta(seconds=5)
            )
            self.assertTrue(rep1.available)
            self.assertEqual(rep1.bias, "BULLISH")
            self.assertEqual(rep1.trend, "BULLISH")
            self.assertEqual(rep1.momentum, "BULLISH")
            self.assertEqual(rep1.vwap, "UNAVAILABLE")
            self.assertEqual(rep1.sentiment, "UNAVAILABLE")
            self.assertIn("sentiment_unavailable", rep1.warnings)
            self.assertIn("vwap_unavailable_volume", rep1.warnings)
            self.assertIn("nfo_options_unavailable", rep1.warnings)
            self.assertEqual(rep1.candidate_status, "NO_SUITABLE_CANDIDATE")
            self.assertIn("NFO options access unavailable", rep1.rejection_reason)

            # Reproducible outputs across runs
            self.assertEqual(rep1.bias, rep2.bias)
            self.assertEqual(rep1.volatility_pct, rep2.volatility_pct)
            self.assertEqual(rep1.support, rep2.support)
            self.assertEqual(rep1.resistance, rep2.resistance)

            # Repeated refresh on same completed 5m candle must NOT duplicate history
            hist = list_analysis_history(journal)
            self.assertEqual(len(hist), 1)
            self.assertEqual(hist[0].candle_timestamp, rep1.last_5m_at)
            self.assertEqual(hist[0].bias, "BULLISH")

    def test_03_stale_and_invalid_symbols_rejected_honestly(self) -> None:
        now_ist = datetime(2026, 12, 18, 14, 30, 0, tzinfo=IST)
        b1 = _make_bars(now_ist, timeframe="1m", count=15)
        b5 = _make_bars(now_ist, timeframe="5m", count=15)

        r1_ok = LiveBarsResult("NIFTY", "1m", b1, "POSTGRES_NIFTY_OPS", "kite_websocket", b1[-1].timestamp, 30.0, "FRESH")
        r5_stale = LiveBarsResult("NIFTY", "5m", b5, "POSTGRES_NIFTY_OPS", "kite_websocket", b5[-1].timestamp, 900.0, "STALE")
        rep_stale = evaluate_live_nifty_intelligence(
            bars_1m_result=r1_ok, bars_5m_result=r5_stale, now=now_ist, record_history=False
        )
        self.assertEqual(rep_stale.candidate_status, "REJECTED")
        self.assertIn("STALE", rep_stale.rejection_reason)
        self.assertIn("5m_bars_stale", rep_stale.warnings)

        # Invalid symbol stays un-normalized and fails quality check
        bad_b5 = _make_bars(now_ist, timeframe="5m", symbol="BANKNIFTY", count=15)
        r5_bad = LiveBarsResult("BANKNIFTY", "5m", bad_b5, "POSTGRES_NIFTY_OPS", "kite_websocket", bad_b5[-1].timestamp, 30.0, "FRESH")
        rep_bad = evaluate_live_nifty_intelligence(
            bars_1m_result=r1_ok, bars_5m_result=r5_bad, now=now_ist, record_history=False
        )
        self.assertEqual(rep_bad.quality, "INVALID")
        self.assertEqual(rep_bad.candidate_status, "REJECTED")

    def test_04_ipc_and_ui_dashboard_and_market_intelligence_render(self) -> None:
        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            journal = root / "paper.sqlite"
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=journal),
                confirm_live_market_data_paper=False,
                connect_on_start=False,
            )
            server = LivePaperAppServer(app, host="127.0.0.1", port=0)
            url = server.start()
            try:
                local_ro = LocalDeskEngineBoundary(project_root=root, paper_app=None, journal_path=journal)
                remote = RemoteDeskEngineBoundary(url, local_boundary=local_ro)
                intel = remote.read_nifty_intelligence()
                dash_snap = local_ro.read_dashboard()
                paper_snap = local_ro.read_paper_workspace()
                perf_snap = local_ro.read_performance()

                dash = DashboardScreen(root, read_bars_fn=local_ro.read_completed_bars)
                dash.render(dash_snap, paper_snap, perf_snap, journal, intel=intel)

                mi = MarketIntelligenceScreen()
                mi.render(dash_snap, intel=intel)
                if intel.available:
                    self.assertIn(intel.bias, dash.kpi_candles.val.text())
                    self.assertGreaterEqual(mi.history_table.rowCount(), 1)
                else:
                    self.assertIn("UNAVAILABLE", mi.mkt_panel.badge.text())
            finally:
                server.stop()

    @unittest.skipUnless(os.environ.get("NIFTY_OPS_DSN", "").strip(), "Live NIFTY_OPS_DSN not configured")
    def test_05_live_postgres_end_to_end_intelligence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            journal = Path(td) / "live_intel_test.sqlite"
            r1 = read_ops_completed_bars(timeframe="1m", limit=60)
            r5 = read_ops_completed_bars(timeframe="5m", limit=60)
            self.assertTrue(bool(r1.bars) and bool(r5.bars))
            assert r5.last_bar_at is not None

            # Evaluate against a deterministic reference clock near the latest persisted 5m bar
            now_fresh = r5.last_bar_at + timedelta(seconds=30)
            r1_fresh = replace(r1, age_seconds=30.0, freshness="FRESH")
            r5_fresh = replace(r5, age_seconds=30.0, freshness="FRESH")
            rep = evaluate_live_nifty_intelligence(
                bars_1m_result=r1_fresh, bars_5m_result=r5_fresh, journal_path=journal, now=now_fresh
            )
            self.assertTrue(rep.available)
            self.assertIn(rep.bias, ("BULLISH", "BEARISH", "NEUTRAL", "CONFLICTING"))
            self.assertEqual(rep.quality, "OK")
            self.assertEqual(rep.candidate_status, "NO_SUITABLE_CANDIDATE")
            hist = list_analysis_history(journal)
            self.assertEqual(len(hist), 1)

            # Stale 5m bars from the same PostgreSQL series must still be REJECTED
            r5_stale = replace(r5, age_seconds=1200.0, freshness="STALE")
            rep_stale = evaluate_live_nifty_intelligence(
                bars_1m_result=r1_fresh,
                bars_5m_result=r5_stale,
                journal_path=journal,
                now=r5.last_bar_at + timedelta(minutes=20),
                record_history=False,
            )
            self.assertEqual(rep_stale.candidate_status, "REJECTED")
            self.assertIn("STALE", rep_stale.rejection_reason)


if __name__ == "__main__":
    unittest.main()
