"""Phase C tests: Dashboard historical chart backfill, viewport preservation, and feed status accuracy."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication

from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.models import CompletedBarItem, CompletedBarsSnapshot
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.qorvex_ui.screens import DashboardScreen, _classify_data_freshness
from src.qorvex_ui.widgets import FinancialCandlestickChart

IST = ZoneInfo("Asia/Kolkata")
REPO_ROOT = Path(__file__).resolve().parents[1]


def _qt_app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv)


def _bar_items(start_dt: datetime, count: int, *, step_min: int = 1, base: float = 25700.0) -> tuple[CompletedBarItem, ...]:
    out: list[CompletedBarItem] = []
    for i in range(count):
        ts = (start_dt + timedelta(minutes=step_min * i)).isoformat()
        o = base + i
        out.append(CompletedBarItem(ts, o, o + 4.0, o - 3.0, o + 2.0, 0, "kite_websocket", f"{step_min}m"))
    return tuple(out)


class DashboardChartAndFeedStatusTests(unittest.TestCase):
    def test_01_safety_gates_remain_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_02_zoom_out_and_pan_left_trigger_deduplicated_backfill_and_preserve_viewport(self) -> None:
        _qt_app()
        t0 = datetime(2026, 12, 18, 10, 0, 0, tzinfo=IST)
        older = _bar_items(t0, 20, step_min=1, base=25650.0)
        recent = _bar_items(t0 + timedelta(minutes=20), 30, step_min=1, base=25670.0)
        calls: list[str] = []

        def _load_older(before_ts: str) -> CompletedBarsSnapshot:
            calls.append(before_ts)
            # Include an overlapping bar (recent[0]) to verify duplicate suppression
            payload = older + (recent[0],) if len(calls) == 1 else ()
            return CompletedBarsSnapshot("NIFTY", "1m", payload, "POSTGRES_NIFTY_OPS", "kite_websocket", payload[-1].timestamp if payload else "NOT AVAILABLE", 30.0, "FRESH")

        chart = FinancialCandlestickChart("empty", load_older_fn=_load_older)
        chart.set_bars(recent, label="NIFTY 1m", force_fit=True)
        self.assertEqual(len(chart._bars), 30)

        # Panning towards earliest loaded candle triggers backfill & shifts viewport without jumping to latest
        vb = chart._plot.getPlotItem().getViewBox()
        chart._plot.setXRange(2.0, 15.0, padding=0.0)  # x0 <= 5.0
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(chart._bars), 50)
        # Chronological ordering & no duplicates
        ts_list = [b.timestamp for b in chart._bars]
        self.assertEqual(ts_list, sorted(set(ts_list)))
        # Viewport shifted by +20 so user still sees the exact same candles (not jumped to index 49)
        x0_after, x1_after = vb.viewRange()[0]
        self.assertAlmostEqual(x0_after, 22.0, delta=0.5)
        self.assertAlmostEqual(x1_after, 35.0, delta=0.5)

        # Zooming out beyond loaded history when exhausted does not loop/spam requests
        chart._plot.setXRange(-10.0, 60.0, padding=0.0)
        self.assertLessEqual(len(calls), 2)

        # Refresh preserves user viewport when examining historical candles
        chart._plot.setXRange(15.0, 35.0, padding=0.0)
        newer = _bar_items(t0 + timedelta(minutes=50), 2, step_min=1, base=25700.0)
        chart.set_bars(recent + newer, label="NIFTY 1m", force_fit=False)
        self.assertEqual(len(chart._bars), 52)
        x0_ref, x1_ref = vb.viewRange()[0]
        self.assertAlmostEqual(x1_ref, 35.0, delta=0.5)  # Did NOT jump to latest candle

        # Fit displays all currently loaded candles
        chart.fit_view()
        x0_fit, x1_fit = vb.viewRange()[0]
        self.assertLess(x0_fit, 0.0)
        self.assertGreater(x1_fit, 50.5)

    def test_03_failed_historical_request_gives_honest_feedback(self) -> None:
        _qt_app()
        t0 = datetime(2026, 12, 18, 10, 0, 0, tzinfo=IST)
        recent = _bar_items(t0, 20, step_min=1)

        def _fail(_before: str) -> CompletedBarsSnapshot:
            return CompletedBarsSnapshot("NIFTY", "1m", (), "UNAVAILABLE", "UNAVAILABLE", "NOT AVAILABLE", None, "UNAVAILABLE", error="db_timeout")

        chart = FinancialCandlestickChart("empty", load_older_fn=_fail)
        chart.set_bars(recent, label="NIFTY 1m", force_fit=True)
        chart._plot.setXRange(-5.0, 25.0, padding=0.0)
        self.assertIn("History unavailable: db_timeout", chart._readout.text())
        self.assertEqual(len(chart._bars), 20)

    def test_04_collector_running_does_not_imply_connected_and_market_closed_distinct(self) -> None:
        with tempfile.TemporaryDirectory(prefix="qorvex_feed_acc_") as td:
            root = Path(td)
            (root / "config").mkdir(parents=True, exist_ok=True)
            (root / "logs").mkdir(parents=True, exist_ok=True)
            (root / "runtime").mkdir(parents=True, exist_ok=True)
            import shutil
            from unittest.mock import patch
            from tests.test_desk_ops import collector_status

            shutil.copy2(REPO_ROOT / "config" / "nse_calendar.json", root / "config" / "nse_calendar.json")
            # Active collector lock (another PID), but connected=False during market open -> DISCONNECTED!
            open_ts = datetime(2026, 12, 18, 11, 0, 0, tzinfo=IST)
            (root / "logs" / "nifty_collector_status.jsonl").write_text(
                json.dumps(
                    {
                        "event": "status",
                        "status": collector_status(
                            connected=False,
                            last_tick_at=(open_ts - timedelta(seconds=90)).isoformat(),
                            accepted_ticks=50,
                        ),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            # M4.1: RUNNING needs fresh status evidence, so the log's write time matches the clock.
            status_path = root / "logs" / "nifty_collector_status.jsonl"
            os.utime(status_path, (open_ts.timestamp() - 2, open_ts.timestamp() - 2))
            with patch("src.desktop_app.boundary.SingleInstanceCollectorLock.is_locked_by_other", return_value=True):
                b_open = LocalDeskEngineBoundary(project_root=root, now_fn=lambda: open_ts)
                snap_open = b_open.read_dashboard()
            self.assertEqual(snap_open.collector_process_state, "RUNNING")
            self.assertEqual(snap_open.market_data_connection, "DISCONNECTED")
            fresh_lbl, _ = _classify_data_freshness(snap_open)
            self.assertEqual(fresh_lbl, "STALE")

            # Market CLOSED (Saturday) with connected=True -> market session CLOSED, not treated as broken
            closed_ts = datetime(2026, 12, 19, 11, 0, 0, tzinfo=IST)
            (root / "logs" / "nifty_collector_status.jsonl").write_text(
                json.dumps(
                    {
                        "event": "status",
                        "status": collector_status(
                            connected=True,
                            last_tick_at=(closed_ts - timedelta(hours=19)).isoformat(),
                            accepted_ticks=50,
                            persisted_candles=10,
                            reconciliation_enabled=False,
                        ),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            b_closed = LocalDeskEngineBoundary(project_root=root, now_fn=lambda: closed_ts)
            snap_closed = b_closed.read_dashboard()
            self.assertIn("CLOSED", snap_closed.market_session_status)
            self.assertEqual(snap_closed.feed_overall_state, "MARKET_CLOSED")
            lbl_c, kind_c = _classify_data_freshness(snap_closed)
            self.assertEqual(lbl_c, "STALE")
            self.assertEqual(kind_c, "WARN")  # Not ERROR when market is closed

    def test_05_gui_wheel_zoom_double_click_fit_and_backfill(self) -> None:
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QMouseEvent, QWheelEvent

        app = _qt_app()
        t0 = datetime(2026, 12, 18, 9, 15, 0, tzinfo=IST)
        older = _bar_items(t0, 60, step_min=1, base=25600.0)
        recent = _bar_items(t0 + timedelta(minutes=60), 120, step_min=1, base=25660.0)
        calls: list[str] = []

        def _load_older(before_ts: str) -> CompletedBarsSnapshot:
            calls.append(before_ts)
            payload = older if len(calls) == 1 else ()
            return CompletedBarsSnapshot("NIFTY", "1m", payload, "POSTGRES_NIFTY_OPS", "kite_websocket", payload[-1].timestamp if payload else "NOT AVAILABLE", 30.0, "FRESH")

        chart = FinancialCandlestickChart("empty", load_older_fn=_load_older)
        chart.resize(760, 260)
        chart.show()
        chart.set_bars(recent, label="NIFTY 1m", force_fit=True)
        app.processEvents()

        vb = chart._plot.getPlotItem().getViewBox()
        # Initial load shows latest ~80 candles (readable bodies, not compressed)
        x0_init, x1_init = vb.viewRange()[0]
        self.assertAlmostEqual(x1_init - x0_init, 80.1, delta=1.0)

        # Mouse-wheel zoom in -> narrower X span, Y auto-fitted to visible candles (never thrown toward 0)
        vp = chart._plot.viewport()
        ctr = vp.rect().center()
        for _ in range(3):
            ev = QWheelEvent(
                QPointF(ctr),
                QPointF(vp.mapToGlobal(ctr)),
                QPoint(0, 120),
                QPoint(0, 120),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            QApplication.sendEvent(vp, ev)
            app.processEvents()
        x0_in, x1_in = vb.viewRange()[0]
        y0_in, y1_in = vb.viewRange()[1]
        self.assertLess(x1_in - x0_in, 50.0)
        self.assertGreater(y0_in, 25000.0)

        # Mouse-wheel zoom out beyond loaded history -> triggers historical backfill
        for _ in range(8):
            ev = QWheelEvent(
                QPointF(ctr),
                QPointF(vp.mapToGlobal(ctr)),
                QPoint(0, -120),
                QPoint(0, -120),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            QApplication.sendEvent(vp, ev)
            app.processEvents()
        self.assertGreaterEqual(len(calls), 1)
        self.assertEqual(len(chart._bars), 180)

        # Double-click reset -> fits complete currently loaded dataset (180 bars)
        dbl = QMouseEvent(
            QMouseEvent.Type.MouseButtonDblClick,
            QPointF(ctr),
            QPointF(vp.mapToGlobal(ctr)),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        chart._plot.mouseDoubleClickEvent(dbl)
        app.processEvents()
        x0_fit, x1_fit = vb.viewRange()[0]
        self.assertLess(x0_fit, 0.0)
        self.assertGreater(x1_fit, 178.0)
        chart.close()

    def test_06_gui_left_click_drag_pan_backfill_crosshair_and_refresh(self) -> None:
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        app = _qt_app()
        t0 = datetime(2026, 12, 18, 9, 15, 0, tzinfo=IST)
        older = _bar_items(t0, 60, step_min=1, base=25600.0)
        recent = _bar_items(t0 + timedelta(minutes=60), 140, step_min=1, base=25660.0)
        calls: list[str] = []

        def _load_older(before_ts: str) -> CompletedBarsSnapshot:
            calls.append(before_ts)
            payload = older if len(calls) == 1 else ()
            return CompletedBarsSnapshot("NIFTY", "1m", payload, "POSTGRES_NIFTY_OPS", "kite_websocket", payload[-1].timestamp if payload else "NOT AVAILABLE", 30.0, "FRESH")

        chart = FinancialCandlestickChart("empty", load_older_fn=_load_older)
        chart.resize(760, 260)
        chart.show()
        chart.set_bars(recent, label="NIFTY 1m", force_fit=True)
        app.processEvents()

        vb = chart._plot.getPlotItem().getViewBox()
        vp = chart._plot.viewport()
        ctr = vp.rect().center()
        x0_init, x1_init = vb.viewRange()[0]

        # 1. Left-click + drag RIGHT -> reveals older candles (x0 decreases)
        QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(ctr.x() - 80, ctr.y()))
        QTest.mouseMove(vp, QPoint(ctr.x() + 120, ctr.y()))
        QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(ctr.x() + 120, ctr.y()))
        app.processEvents()
        x0_right, x1_right = vb.viewRange()[0]
        self.assertLess(x0_right, x0_init - 5.0)

        # 2. Left-click + drag LEFT -> reveals newer candles (x0 increases)
        QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(ctr.x() + 100, ctr.y()))
        QTest.mouseMove(vp, QPoint(ctr.x(), ctr.y()))
        QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(ctr.x(), ctr.y()))
        app.processEvents()
        x0_left, x1_left = vb.viewRange()[0]
        self.assertGreater(x0_left, x0_right + 2.0)

        # 3. Drag right repeatedly to reach earliest loaded boundary -> triggers historical backfill
        for _ in range(4):
            QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(ctr.x() - 150, ctr.y()))
            QTest.mouseMove(vp, QPoint(ctr.x() + 200, ctr.y()))
            QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(ctr.x() + 200, ctr.y()))
            app.processEvents()
        self.assertGreaterEqual(len(calls), 1)
        self.assertEqual(len(chart._bars), 200)

        # 4. Crosshair hover still works
        QTest.mouseMove(vp, ctr)
        app.processEvents()
        self.assertIn("O:", chart._readout.text())

        # 5. Refresh preserves dragged viewport
        xr_before_ref = list(vb.viewRange()[0])
        newer = _bar_items(t0 + timedelta(minutes=160), 2, step_min=1, base=25760.0)
        chart.set_bars(recent + newer, label="NIFTY 1m", force_fit=False)
        app.processEvents()
        self.assertAlmostEqual(vb.viewRange()[0][0], xr_before_ref[0], delta=0.5)
        self.assertAlmostEqual(vb.viewRange()[0][1], xr_before_ref[1], delta=0.5)
        chart.close()


if __name__ == "__main__":
    unittest.main()
