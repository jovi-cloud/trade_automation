"""Integration tests for live PostgreSQL completed bars -> engine boundary -> QORVEX UI."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication

from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication
from src.desk_ops.live_paper_app_server import LivePaperAppServer
from src.desk_ops.ops_bars_reader import read_ops_completed_bars
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.models import CompletedBarItem, CompletedBarsSnapshot, DATA_SOURCE_UNAVAILABLE
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.qorvex_ui.screens import DashboardScreen, TradingWorkspaceScreen

IST = ZoneInfo("Asia/Kolkata")


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


class _FakeCursor:
    def __init__(self, rows: list[tuple]) -> None:
        self._rows = rows

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=None):
        self._sql = sql
        self._params = params

    def fetchall(self):
        return list(self._rows)


class _FakeConnection:
    def __init__(self, rows: list[tuple]) -> None:
        self._rows = rows
        self.closed = False

    def cursor(self):
        return _FakeCursor(self._rows)

    def close(self) -> None:
        self.closed = True


class LivePostgresBarsIntegrationTests(unittest.TestCase):
    def test_01_safety_gates_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_02_reader_excludes_incomplete_preserves_ist_and_detects_stale(self) -> None:
        now_ist = datetime(2026, 12, 18, 12, 0, 0, tzinfo=IST)
        # Rows in UTC to verify IST conversion; last row is incomplete forming candle
        rows = [
            (
                "NIFTY",
                "NSE",
                "1m",
                (now_ist - timedelta(minutes=3)).astimezone(timezone.utc),
                Decimal("24100.0"),
                Decimal("24110.0"),
                Decimal("24095.0"),
                Decimal("24105.0"),
                1000,
                "kite_websocket",
                True,
                "AVAILABLE",
            ),
            (
                "NIFTY",
                "NSE",
                "1m",
                (now_ist - timedelta(minutes=2)).astimezone(timezone.utc),
                Decimal("24105.0"),
                Decimal("24115.0"),
                Decimal("24102.0"),
                Decimal("24112.5"),
                1200,
                "kite_websocket",
                True,
                "AVAILABLE",
            ),
            (
                "NIFTY",
                "NSE",
                "1m",
                (now_ist - timedelta(minutes=1)).astimezone(timezone.utc),
                Decimal("24112.5"),
                Decimal("24120.0"),
                Decimal("24110.0"),
                Decimal("24118.0"),
                500,
                "kite_websocket",
                False,  # Incomplete forming candle must be excluded!
                "AVAILABLE",
            ),
        ]
        res = read_ops_completed_bars(
            timeframe="1m",
            now=now_ist,
            connect_fn=lambda: _FakeConnection(rows),
        )
        self.assertEqual(res.source, "POSTGRES_NIFTY_OPS")
        self.assertEqual(len(res.bars), 2)
        self.assertTrue(all(b.is_complete for b in res.bars))
        self.assertEqual(res.bars[-1].close, Decimal("24112.5"))
        self.assertEqual(res.bars[-1].timestamp.tzinfo, IST)
        self.assertEqual(res.freshness, "FRESH")

        # Stale check: 10 minutes later without new bars
        res_stale = read_ops_completed_bars(
            timeframe="1m",
            now=now_ist + timedelta(minutes=10),
            connect_fn=lambda: _FakeConnection(rows),
        )
        self.assertEqual(res_stale.freshness, "STALE")
        self.assertGreater(res_stale.age_seconds or 0.0, 120.0)

    def test_03_missing_dsn_never_falls_back_to_template_json(self) -> None:
        res = read_ops_completed_bars(timeframe="1m", environ={})
        self.assertEqual(res.source, "UNAVAILABLE")
        self.assertEqual(res.freshness, "UNAVAILABLE")
        self.assertEqual(res.bars, ())
        self.assertIsNotNone(res.error)

    def test_04_ipc_api_bars_matches_local_and_ui_never_uses_template_json(self) -> None:
        _ensure_qapp()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "config" / "operator").mkdir(parents=True, exist_ok=True)
            # Even if a template completed_bars.json exists, UI must NOT load it
            (root / "config" / "operator" / "completed_bars.json").write_text(
                json.dumps({"bars": [{"timeframe": "1m", "close": "99999"}]}),
                encoding="utf-8",
            )
            app = LivePaperApplication(
                paths=LivePaperAppPaths(journal=root / "paper.sqlite"),
                confirm_live_market_data_paper=False,
                connect_on_start=False,
            )
            server = LivePaperAppServer(app, host="127.0.0.1", port=0)
            url = server.start()
            try:
                local_ro = LocalDeskEngineBoundary(project_root=root, paper_app=None)
                remote = RemoteDeskEngineBoundary(url, local_boundary=local_ro)

                sample_1m = CompletedBarsSnapshot(
                    symbol="NIFTY",
                    timeframe="1m",
                    bars=(
                        CompletedBarItem("2026-12-18T11:58:00+05:30", 24100.0, 24110.0, 24095.0, 24105.0, 100, "kite_websocket", "1m"),
                        CompletedBarItem("2026-12-18T11:59:00+05:30", 24105.0, 24115.0, 24100.0, 24112.0, 120, "kite_websocket", "1m"),
                    ),
                    source="POSTGRES_NIFTY_OPS",
                    bar_source="kite_websocket",
                    last_bar_at="2026-12-18T11:59:00+05:30",
                    age_seconds=15.0,
                    freshness="FRESH",
                    error=None,
                )
                sample_5m = CompletedBarsSnapshot(
                    symbol="NIFTY",
                    timeframe="5m",
                    bars=(
                        CompletedBarItem("2026-12-18T11:55:00+05:30", 24090.0, 24115.0, 24085.0, 24112.0, 500, "kite_websocket", "5m"),
                    ),
                    source="POSTGRES_NIFTY_OPS",
                    bar_source="kite_websocket",
                    last_bar_at="2026-12-18T11:55:00+05:30",
                    age_seconds=300.0,
                    freshness="FRESH",
                    error=None,
                )

                def _read_fn(tf: str) -> CompletedBarsSnapshot:
                    return sample_5m if tf == "5m" else sample_1m

                dash = DashboardScreen(root, read_bars_fn=_read_fn)
                ws = TradingWorkspaceScreen(root, lambda c: None, lambda: None, read_bars_fn=_read_fn)  # type: ignore[arg-type]

                dash._refresh_price_chart()
                self.assertEqual(dash.price_chart._ys, [24105.0, 24112.0])
                self.assertIn("kite_websocket", dash.lbl_candle_meta.text())
                self.assertIn("FRESH", dash.lbl_candle_meta.text())

                dash._set_timeframe("5m")
                self.assertEqual(dash.price_chart._ys, [24112.0])
                self.assertIn("TF: 5m", dash.lbl_candle_meta.text())

                ws._refresh_chart("24112.0", "2026-12-18T11:59:00+05:30")
                self.assertEqual(ws.chart._ys, [24105.0, 24112.0])
                self.assertIn("FRESH", ws.lbl_spot_hdr.text())

                ws._set_tf("5m")
                self.assertEqual(ws.chart._ys, [24112.0])

                # Unavailable state must never fall back to 99999 from completed_bars.json
                unavail = CompletedBarsSnapshot(
                    symbol="NIFTY",
                    timeframe="1m",
                    bars=(),
                    source=DATA_SOURCE_UNAVAILABLE,
                    bar_source="UNAVAILABLE",
                    last_bar_at="NOT AVAILABLE",
                    age_seconds=None,
                    freshness="UNAVAILABLE",
                    error="NIFTY_OPS_DSN not set",
                )
                dash_u = DashboardScreen(root, read_bars_fn=lambda _tf: unavail)
                dash_u._refresh_price_chart()
                self.assertEqual(dash_u.price_chart._ys, [])
                self.assertIn("UNAVAILABLE", dash_u.lbl_candle_meta.text())

                # Verify remote /api/bars endpoint returns valid schema even when DB is offline
                with patch.dict(os.environ, {"NIFTY_OPS_DSN": ""}, clear=False):
                    r_bars = remote.read_completed_bars("1m")
                    self.assertEqual(r_bars.freshness, "UNAVAILABLE")
                    self.assertEqual(r_bars.bars, ())
            finally:
                server.stop()

    @unittest.skipUnless(os.environ.get("NIFTY_OPS_DSN", "").strip(), "Live NIFTY_OPS_DSN not configured")
    def test_05_live_postgres_nifty_ops_bars_match_repository(self) -> None:
        res_1m = read_ops_completed_bars(timeframe="1m", limit=10)
        res_5m = read_ops_completed_bars(timeframe="5m", limit=10)
        self.assertEqual(res_1m.source, "POSTGRES_NIFTY_OPS")
        self.assertEqual(res_5m.source, "POSTGRES_NIFTY_OPS")
        self.assertGreater(len(res_1m.bars), 0)
        self.assertGreater(len(res_5m.bars), 0)
        self.assertTrue(all(b.is_complete for b in res_1m.bars))
        self.assertTrue(all(b.is_complete for b in res_5m.bars))
        self.assertEqual(res_1m.bars[-1].timestamp.tzinfo, IST)
        self.assertEqual(res_5m.bars[-1].timestamp.tzinfo, IST)
        self.assertEqual(list(res_1m.bars), sorted(res_1m.bars, key=lambda b: b.timestamp))
        self.assertEqual(list(res_5m.bars), sorted(res_5m.bars, key=lambda b: b.timestamp))

    def test_06_symbol_normalization_preserves_ohlcv_timestamps_and_rejects_unsupported_or_stale(self) -> None:
        from src.desk_ops.live_paper_runtime import BufferedUnderlyingFeed
        from src.desk_ops.ops_bars_reader import normalize_underlying_bars_for_analysis
        from src.desk_ops.runtime import is_fresh_bars
        from src.market_data.models import MarketBar
        from src.options_engine.underlying import QUALITY_INVALID, QUALITY_OK, assess_underlying

        now_ist = datetime(2026, 12, 18, 14, 20, 0, tzinfo=IST)
        nifty_bars = [
            MarketBar(
                symbol="NIFTY",
                exchange="NSE",
                timeframe="5m",
                timestamp=now_ist - timedelta(minutes=5 * (12 - i)),
                open=Decimal("25700") + Decimal(i * 3),
                high=Decimal("25710") + Decimal(i * 3),
                low=Decimal("25695") + Decimal(i * 3),
                close=Decimal("25705") + Decimal(i * 3),
                volume=1000 + i * 25,
                source="kite_websocket",
                is_complete=True,
                volume_status="AVAILABLE",
            )
            for i in range(12)
        ]

        normalized = normalize_underlying_bars_for_analysis(nifty_bars)
        self.assertEqual(len(normalized), 12)
        for orig, norm in zip(nifty_bars, normalized):
            self.assertEqual(norm.symbol, "NIFTY 50")
            self.assertEqual(norm.open, orig.open)
            self.assertEqual(norm.high, orig.high)
            self.assertEqual(norm.low, orig.low)
            self.assertEqual(norm.close, orig.close)
            self.assertEqual(norm.volume, orig.volume)
            self.assertEqual(norm.timestamp, orig.timestamp)
            self.assertEqual(norm.timestamp.tzinfo, IST)
            self.assertEqual(norm.timeframe, orig.timeframe)
            self.assertEqual(norm.source, orig.source)
            self.assertTrue(norm.is_complete)

        ctx = assess_underlying(normalized)
        self.assertEqual(ctx.quality, QUALITY_OK)
        self.assertIn(ctx.bias, ("BULLISH", "BEARISH", "NEUTRAL", "CONFLICTING"))

        # Unsupported symbol must remain un-normalized and fail closed
        other = [
            MarketBar(
                symbol="BANKNIFTY",
                exchange="NSE",
                timeframe="5m",
                timestamp=b.timestamp,
                open=b.open,
                high=b.high,
                low=b.low,
                close=b.close,
                volume=b.volume,
                source=b.source,
                is_complete=True,
                volume_status="AVAILABLE",
            )
            for b in nifty_bars
        ]
        other_norm = normalize_underlying_bars_for_analysis(other)
        self.assertEqual(other_norm[0].symbol, "BANKNIFTY")
        self.assertEqual(assess_underlying(other_norm).quality, QUALITY_INVALID)

        # Freshness checks remain strict for stale bars
        feed = BufferedUnderlyingFeed(max_age_seconds=120)
        feed.push_completed_bars(normalized)
        self.assertEqual(feed.status(now_ist + timedelta(minutes=15)).detail, "underlying_stale")
        self.assertFalse(is_fresh_bars(normalized, now_ist + timedelta(minutes=15), 120))


if __name__ == "__main__":
    unittest.main()
