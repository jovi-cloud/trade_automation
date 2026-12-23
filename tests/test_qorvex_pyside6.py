"""Focused tests for QORVEX PySide6 Institutional Trading Terminal."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication

from src.desk_ops.analytics import EquityPoint
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.composition import compose_desktop_boundary
from src.desktop_app.models import (
    NAV_SECTIONS,
    DeskCommand,
    OpenPositionSummary,
    PaperCandidateItem,
    RiskConfigSnapshot,
    SystemEventItem,
)
from src.desktop_app.preferences import UiPreferences, load_ui_preferences, save_ui_preferences
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from src.qorvex_ui.data_adapters import aggregate_daily_net_pnl, load_filtered_performance_analytics
from src.qorvex_ui.main_window import QorvexMainWindow
from src.qorvex_ui.screens import PerformanceScreen, RiskConfigScreen, SystemMonitoringScreen
from src.qorvex_ui.theme import (
    QORVEX_COLORS,
    inspect_bundled_brand_font,
    load_bundled_brand_fonts,
)

from tests import isolation

IST = ZoneInfo("Asia/Kolkata")


def setUpModule() -> None:
    isolation.install()


def _qt_app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv)


class QorvexPySide6Tests(unittest.TestCase):
    def test_theme_tokens_and_all_ten_screens_navigation(self) -> None:
        _qt_app()
        self.assertEqual(QORVEX_COLORS["bg_navy"], "#0B1324")
        self.assertEqual(QORVEX_COLORS["gold"], "#C6A66B")
        self.assertEqual(QORVEX_COLORS["emerald"], "#239B78")
        self.assertEqual(QORVEX_COLORS["crimson"], "#E05A5A")

        comp, desk_root = isolation.isolated_desktop_composition(self)
        self.assertTrue(comp.paper_attached)

        with tempfile.TemporaryDirectory() as tmp:
            pref_path = Path(tmp) / "ui_prefs.json"
            win = QorvexMainWindow(
                boundary=comp.boundary,
                journal_path=comp.journal_path,
                preferences_path=pref_path,
                project_root=desk_root,
            )
            try:
                self.assertEqual(win.windowTitle(), "QORVEX — Autonomous Trading System")
                self.assertEqual(load_bundled_brand_fonts(), "Manrope")
                self.assertGreater(win.brand_lockup.width(), 0)
                self.assertGreater(win.brand_lockup.height(), 0)
                self.assertEqual(win.pill_mode.text(), "PAPER MODE")
                self.assertEqual(win.pill_real.text(), "REAL EXEC: DISABLED")
                for section in NAV_SECTIONS:
                    win.select_section(section)
                    self.assertEqual(win.active_section, section)
            finally:
                win.close()

            self.assertEqual(load_ui_preferences(pref_path).last_section, NAV_SECTIONS[-1])

    def test_unavailable_data_and_lifecycle_independence(self) -> None:
        _qt_app()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock_path = root / "logs" / "nifty_collector_supervisor.lock"
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path.write_text(json.dumps({"pid": 99999}), encoding="utf-8")

            boundary = LocalDeskEngineBoundary(
                project_root=root,
                now_fn=lambda: datetime(2099, 3, 2, 10, 0, 0, tzinfo=IST),
            )
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=root / "missing.sqlite",
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                self.assertEqual(win.dash_screen.kpi_spot.val.text(), "NOT AVAILABLE")
                res = boundary.send_command(DeskCommand(action="place_order"))
                self.assertFalse(res.accepted)
                self.assertEqual(res.status, "REFUSED")
            finally:
                win.close()

            self.assertTrue(lock_path.exists())
            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())

    def test_risk_config_validation_valid_invalid_missing_and_error(self) -> None:
        _qt_app()
        comp, _root = isolation.isolated_desktop_composition(self)
        snap = comp.boundary.read_risk_config()
        self.assertTrue(snap.loaded)

        screen = RiskConfigScreen(comp.boundary.send_command)
        # 1. Valid active policy draft
        screen.render(snap)
        screen._validate()
        self.assertIn("VALIDATED_NOT_SAVED", screen.lbl_res.text())

        # 2. Invalid draft (negative per_trade_risk)
        bad_payload = dict(snap.raw_payload)
        bad_settings = dict(bad_payload.get("risk_settings") or {})
        bad_settings["per_trade_risk"] = -50
        bad_payload["risk_settings"] = bad_settings
        bad_snap = RiskConfigSnapshot(
            loaded=True,
            owner_approved=False,
            environment=snap.environment,
            config_path=snap.config_path,
            settings=bad_settings,
            raw_payload=bad_payload,
        )
        screen.render(bad_snap)
        screen._validate()
        self.assertIn("INVALID_RISK_CONFIG", screen.lbl_res.text())

        # 3. Missing fields (empty payload)
        empty_snap = RiskConfigSnapshot(
            loaded=True,
            owner_approved=False,
            environment="UNKNOWN",
            config_path="missing.json",
            settings={},
            raw_payload={},
        )
        screen.render(empty_snap)
        screen._validate()
        self.assertIn("INVALID_RISK_CONFIG", screen.lbl_res.text())

        # 4. Unloaded / file error
        err_snap = RiskConfigSnapshot(
            loaded=False,
            owner_approved=False,
            environment="UNKNOWN",
            config_path="missing.json",
            settings={},
            error="desk_config_missing",
        )
        screen.render(err_snap)
        screen._validate()
        self.assertIn("LOAD_ERROR", screen.lbl_res.text())

    def test_daily_net_pnl_aggregation_ist_and_timezones(self) -> None:
        self.assertEqual(aggregate_daily_net_pnl([]), [])
        pts = [
            # 2026-12-17 18:35 UTC == 2026-12-18 00:05 IST -> must group into 2026-12-18
            EquityPoint("t3", datetime(2026, 12, 17, 18, 35, tzinfo=timezone.utc), Decimal("-45.50"), Decimal("54.50")),
            # Two trades on 2026-12-17 IST
            EquityPoint("t1", datetime(2026, 12, 17, 10, 0, tzinfo=IST), Decimal("150.00"), Decimal("150.00")),
            EquityPoint("t2", datetime(2026, 12, 17, 14, 15, tzinfo=IST), Decimal("-50.00"), Decimal("100.00")),
        ]
        daily = aggregate_daily_net_pnl(pts)
        self.assertEqual(daily, [("2026-12-17", 100.0), ("2026-12-18", -45.5)])

    def test_settings_runtime_refresh_interval_and_font_detection(self) -> None:
        _qt_app()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pref_path = root / "ui_prefs.json"
            save_ui_preferences(UiPreferences(refresh_interval_ms=2500), pref_path)
            boundary = LocalDeskEngineBoundary(project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=root / "missing.sqlite",
                preferences_path=pref_path,
                project_root=root,
            )
            try:
                cells = win.settings_screen.display_matrix._cells
                self.assertEqual(cells["UI Refresh"].text(), "2500 ms")
                self.assertIn("missing", cells["Brand Font"].text())
            finally:
                win.close()

            fam_missing, ok_missing, status_missing = inspect_bundled_brand_font(root)
            self.assertEqual(fam_missing, "Segoe UI")
            self.assertFalse(ok_missing)
            self.assertIn("missing", status_missing)

            repo_root = Path(__file__).resolve().parents[1]
            fam_ok, ok_loaded, status_ok = inspect_bundled_brand_font(repo_root)
            self.assertEqual(fam_ok, "Manrope")
            self.assertTrue(ok_loaded)
            self.assertIn("Manrope", status_ok)

    def test_risk_draft_edit_validate_save_persist_and_confirm_governance(self) -> None:
        _qt_app()
        repo_root = Path(__file__).resolve().parents[1]
        src_cfg = repo_root / "config" / "operator" / "desk_config.json"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            op_dir = root / "config" / "operator"
            op_dir.mkdir(parents=True, exist_ok=True)
            dst_cfg = op_dir / "desk_config.json"
            dst_cfg.write_text(src_cfg.read_text(encoding="utf-8"), encoding="utf-8")
            launch_paths = {
                "paper_journal": str(root / "data" / "paper_session.sqlite"),
                "desk_config": str(dst_cfg),
            }
            paths_file = op_dir / "launch_paths.json"
            paths_file.write_text(json.dumps(launch_paths), encoding="utf-8")

            comp = compose_desktop_boundary(
                project_root=root,
                paths_file=paths_file,
                allow_in_process_fallback=True,
            )
            self.assertTrue(comp.paper_attached)
            screen = RiskConfigScreen(comp.boundary.send_command)
            screen.render(comp.boundary.read_risk_config())

            # Invalid draft must not save
            screen._draft_inputs["per_trade_risk"].setText("-10")
            screen._save_draft()
            self.assertIn("INVALID_RISK_CONFIG", screen.lbl_res.text())
            self.assertEqual(str(comp.boundary.read_risk_config().settings["per_trade_risk"]), "100")

            # Valid draft: validate -> save (unconfirmed) -> confirm
            screen._draft_inputs["per_trade_risk"].setText("120")
            screen._validate()
            self.assertIn("VALIDATED_NOT_SAVED", screen.lbl_res.text())
            screen._save_draft()
            self.assertIn("SAVED_UNCONFIRMED", screen.lbl_res.text())
            self.assertIsNone(comp.boundary._paper_app._confirmed_risk_fingerprint)

            screen._confirm_profile()
            self.assertIn("[OK]", screen.lbl_res.text())
            self.assertIsNotNone(comp.boundary._paper_app._confirmed_risk_fingerprint)

            # Survives restart
            comp2 = compose_desktop_boundary(
                project_root=root,
                paths_file=paths_file,
                allow_in_process_fallback=True,
            )
            self.assertEqual(str(comp2.boundary.read_risk_config().settings["per_trade_risk"]), "120")

    def test_settings_preferences_edit_validate_persist_and_live_timer(self) -> None:
        _qt_app()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pref_path = root / "ui_prefs.json"
            boundary = LocalDeskEngineBoundary(project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=root / "missing.sqlite",
                preferences_path=pref_path,
                project_root=root,
            )
            try:
                self.assertEqual(win._timer.interval(), 5000)
                for bad in ("abc", "500", "90000"):
                    win.settings_screen.refresh_edit.setText(bad)
                    win.settings_screen._save_preferences()
                    self.assertIn("[INVALID]", win.settings_screen.lbl_prefs_feedback.text())
                    self.assertEqual(win._timer.interval(), 5000)

                win.settings_screen.refresh_edit.setText("3000")
                win.settings_screen._save_preferences()
                self.assertIn("[SAVED]", win.settings_screen.lbl_prefs_feedback.text())
                self.assertEqual(win._timer.interval(), 3000)
                self.assertEqual(win.settings_screen.display_matrix._cells["UI Refresh"].text(), "3000 ms")
            finally:
                win.close()

            win2 = QorvexMainWindow(
                boundary=boundary,
                journal_path=root / "missing.sqlite",
                preferences_path=pref_path,
                project_root=root,
            )
            try:
                self.assertEqual(win2._timer.interval(), 3000)
                self.assertEqual(win2.settings_screen.display_matrix._cells["UI Refresh"].text(), "3000 ms")
            finally:
                win2.close()

    def test_system_monitoring_event_filtering_and_reset(self) -> None:
        _qt_app()
        now = datetime(2026, 12, 18, 10, 30, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            boundary = LocalDeskEngineBoundary(project_root=Path(tmp), now_fn=lambda: now)
            snap = boundary.read_dashboard()
            # Attach deterministic events via dataclasses.replace
            from dataclasses import replace

            events = (
                SystemEventItem("2026-12-18T10:25:00+05:30", "CRITICAL", "nifty_monitoring", "Feed disconnected"),
                SystemEventItem("2026-12-18T10:00:00+05:30", "WARNING", "collector", "Tick lag elevated"),
                SystemEventItem("2026-12-17T09:00:00+05:30", "INFO", "nifty_monitoring", "Session started"),
                SystemEventItem("bad-timestamp", "WARNING", "collector", "Legacy log entry"),
            )
            snap = replace(snap, refreshed_at=now, recent_events=events)
            screen = SystemMonitoringScreen()
            screen.render(snap)
            self.assertEqual(screen.ev_table.rowCount(), 4)

            screen.sev_combo.setCurrentText("CRITICAL")
            self.assertEqual(screen.ev_table.rowCount(), 1)
            self.assertEqual(screen.ev_table.item(0, 3).text(), "Feed disconnected")

            screen.reset_filters()
            screen.src_combo.setCurrentText("collector")
            self.assertEqual(screen.ev_table.rowCount(), 2)

            screen.reset_filters()
            screen.time_combo.setCurrentText("Last 15m")
            self.assertEqual(screen.ev_table.rowCount(), 1)
            self.assertIn("1 invalid-timestamp excluded", screen.lbl_ev_status.text())

            screen.search_edit.setText("nonexistent-xyz")
            self.assertEqual(screen.ev_table.rowCount(), 0)
            self.assertIn("No matching events", screen.lbl_ev_status.text())

            screen.reset_filters()
            self.assertEqual(screen.ev_table.rowCount(), 4)
            self.assertEqual(screen.ev_table.item(0, 0).text(), "2026-12-18T10:25:00+05:30")

    def test_performance_date_range_filtering_and_validation(self) -> None:
        _qt_app()
        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "paper.sqlite"
            repo = SqliteOptionsPaperRepository(jpath)
            try:
                for tid, exit_t, pnl in (
                    ("t1", "2026-12-16T10:15:00+05:30", "100.00"),
                    ("t2", "2026-12-17T11:00:00+05:30", "200.00"),
                    ("t3", "2026-12-17T14:30:00+05:30", "-50.00"),
                ):
                    repo.put_trade(
                        tid,
                        {
                            "trade_id": tid,
                            "session_id": "s1",
                            "trace_id": f"TRC-{tid}",
                            "symbol": "NIFTY26DEC25000CE",
                            "option_type": "CE",
                            "direction": "LONG",
                            "status": "CLOSED",
                            "quantity": 75,
                            "entry_time": "2026-12-16T09:30:00+05:30",
                            "exit_time": exit_t,
                            "entry_premium": "100.00",
                            "exit_premium": "102.00",
                            "gross_pnl": pnl,
                            "costs": "0.00",
                            "transaction_costs": "0.00",
                            "slippage_costs": "0.00",
                            "net_pnl": pnl,
                        },
                    )
            finally:
                repo.close()

            boundary = LocalDeskEngineBoundary(project_root=Path(tmp), journal_path=jpath)
            perf_snap = boundary.read_performance()
            screen = PerformanceScreen()
            screen.render(perf_snap, jpath)
            self.assertEqual(screen.perf_matrix._cells["Closed Trades"].text(), "3")

            # Filter to 2026-12-17 only -> 2 trades, net 150.00
            screen.start_date_edit.setText("2026-12-17")
            screen.end_date_edit.setText("2026-12-17")
            screen._apply_date_filter()
            self.assertEqual(screen.perf_matrix._cells["Closed Trades"].text(), "2")
            self.assertEqual(screen.perf_matrix._cells["Net P&L"].text(), "150.00")

            # Empty date range
            screen.start_date_edit.setText("2026-12-20")
            screen.end_date_edit.setText("2026-12-21")
            screen._apply_date_filter()
            self.assertEqual(screen.perf_matrix._cells["Closed Trades"].text(), "0")
            self.assertIn("[EMPTY_RANGE]", screen.lbl_range_status.text())

            # Invalid date range
            screen.start_date_edit.setText("2026-12-18")
            screen.end_date_edit.setText("2026-12-17")
            screen._apply_date_filter()
            self.assertIn("[INVALID_RANGE]", screen.lbl_range_status.text())

            # Reset to All Time without mutating SQLite
            screen._reset_date_filter()
            self.assertEqual(screen.perf_matrix._cells["Closed Trades"].text(), "3")

    def test_dashboard_blotter_drilldowns_preserve_context(self) -> None:
        _qt_app()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "paper.sqlite"
            repo = SqliteOptionsPaperRepository(jpath)
            try:
                repo.put_candidate(
                    "TRC-1",
                    {
                        "trace_id": "TRC-1",
                        "status": "ADMITTED",
                        "reason_code": "OK",
                        "selected_symbol": "NIFTY26DEC25500CE",
                        "bias": "BULLISH",
                        "sizing_reason": "1_LOT",
                    },
                )
                repo.put_trade(
                    "TRD-001",
                    {
                        "trade_id": "TRD-001",
                        "session_id": "S-1",
                        "trace_id": "TRC-1",
                        "symbol": "NIFTY26DEC25500CE",
                        "option_type": "CE",
                        "direction": "LONG",
                        "status": "CLOSED",
                        "quantity": 75,
                        "entry_time": "2026-12-17T09:30:00+05:30",
                        "exit_time": "2026-12-17T10:15:00+05:30",
                        "entry_premium": "110.00",
                        "exit_premium": "120.00",
                        "gross_pnl": "750.00",
                        "costs": "15.00",
                        "transaction_costs": "10.00",
                        "slippage_costs": "5.00",
                        "net_pnl": "735.00",
                        "setup_rationale": "Breakout",
                    },
                )
            finally:
                repo.close()

            boundary = LocalDeskEngineBoundary(project_root=root, journal_path=jpath)
            from dataclasses import replace

            orig_pos = boundary.read_positions_orders()
            pos_with_row = replace(
                orig_pos,
                positions=(
                    OpenPositionSummary(
                        symbol="NIFTY26DEC25500CE",
                        side="LONG",
                        quantity=75,
                        entry_price="110",
                        mark_price="115",
                        unrealized_pnl="375",
                        data_source="PAPER_SIMULATED",
                    ),
                ),
            )
            boundary.read_positions_orders = lambda: pos_with_row  # type: ignore[method-assign]
            orig_dash = boundary.read_dashboard()
            dash_with_evt = replace(
                orig_dash,
                open_positions=pos_with_row.positions,
                recent_events=(
                    SystemEventItem("2026-12-17T10:00:00+05:30", "WARNING", "nifty_monitoring", "Test alert"),
                ),
            )
            boundary.read_dashboard = lambda: dash_with_evt  # type: ignore[method-assign]

            orig_paper = boundary.read_paper_workspace()
            paper_with_cand = replace(
                orig_paper,
                candidates=(
                    PaperCandidateItem(
                        trace_id="TRC-1",
                        status="ADMITTED",
                        reason_code="OK",
                        selected_symbol="NIFTY26DEC25500CE",
                        bias="BULLISH",
                        sizing_reason="1_LOT",
                    ),
                ),
            )
            boundary.read_paper_workspace = lambda: paper_with_cand  # type: ignore[method-assign]

            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                win.dash_screen._on_hist_clicked(0, 0)
                self.assertEqual(win.active_section, "Trade Journal")
                self.assertIn("TRD-001", win.journal_screen.lbl_detail.text())

                win.dash_screen._on_sig_clicked(0, 0)
                self.assertEqual(win.active_section, "Trading Workspace")
                self.assertEqual(win.trade_screen.cand_table.selectedItems()[0].text(), "TRC-1")

                win.dash_screen._on_pos_clicked(0, 0)
                self.assertEqual(win.active_section, "Positions & Orders")
                self.assertEqual(win.pos_ord_screen.pos_table.selectedItems()[0].text(), "NIFTY26DEC25500CE")

                win.dash_screen._on_evt_clicked(0, 0)
                self.assertEqual(win.active_section, "System & Monitoring")
                self.assertEqual(win.sys_mon_screen.ev_table.selectedItems()[3].text(), "Test alert")
            finally:
                win.close()

    def test_08_dashboard_candlestick_drilldowns_blotter_and_refresh_feedback(self) -> None:
        _qt_app()
        from src.desktop_app.models import CompletedBarItem, CompletedBarsSnapshot

        with tempfile.TemporaryDirectory(prefix="qorvex_dash_p2_") as td:
            root = Path(td)
            jpath = root / "paper_session.sqlite"
            repo = SqliteOptionsPaperRepository(jpath)
            try:
                repo.put_trade(
                    "TRD-001",
                    {
                        "trade_id": "TRD-001",
                        "session_id": "S-1",
                        "trace_id": "TRC-1",
                        "symbol": "NIFTY26DEC25500CE",
                        "option_type": "CE",
                        "direction": "LONG",
                        "status": "CLOSED",
                        "quantity": 75,
                        "entry_time": "2026-12-17T09:30:00+05:30",
                        "exit_time": "2026-12-17T10:15:00+05:30",
                        "entry_premium": "110.00",
                        "exit_premium": "120.00",
                        "gross_pnl": "750.00",
                        "costs": "15.00",
                        "transaction_costs": "10.00",
                        "slippage_costs": "5.00",
                        "net_pnl": "735.00",
                        "setup_rationale": "Breakout",
                    },
                )
            finally:
                repo.close()
            boundary = LocalDeskEngineBoundary(project_root=root, journal_path=jpath)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                # 1. Genuine OHLC candlestick rendering (volume=0 index -> no fabricated volume)
                bars = (
                    CompletedBarItem("2026-12-18T15:15:00+05:30", 25750.0, 25770.0, 25745.0, 25765.0, 0, "kite_websocket", "5m"),
                    CompletedBarItem("2026-12-18T15:20:00+05:30", 25765.0, 25780.0, 25760.0, 25775.0, 0, "kite_websocket", "5m"),
                )
                win.dash_screen.price_chart.set_bars(bars, label="NIFTY 5m", force_fit=True)
                self.assertEqual(win.dash_screen.price_chart._ys, [25765.0, 25775.0])
                self.assertFalse(win.dash_screen.price_chart._has_volume)
                self.assertIn("O:25,765.00", win.dash_screen.price_chart._readout.text())
                self.assertIn("Vol:N/A(Idx)", win.dash_screen.price_chart._readout.text())

                # Volume bars shown ONLY when genuine volume > 0
                vol_bars = (
                    CompletedBarItem("2026-12-18T15:15:00+05:30", 100.0, 105.0, 99.0, 104.0, 1200, "kite_websocket", "1m"),
                )
                win.dash_screen.price_chart.set_bars(vol_bars, label="NIFTY 1m", force_fit=True)
                self.assertTrue(win.dash_screen.price_chart._has_volume)
                self.assertIn("V:1,200", win.dash_screen.price_chart._readout.text())

                # 2. Market Intelligence & Risk & Drawdown drill-down buttons
                win.dash_screen.btn_mi_details.click()
                self.assertEqual(win.active_section, "Market Intelligence")
                win.select_section("Dashboard")
                win.dash_screen.btn_risk_details.click()
                self.assertEqual(win.active_section, "Risk & Configuration")
                win.select_section("Dashboard")

                # 3. Blotter sorting & filtering & empty state
                win.dash_screen.blotter_tabs.setCurrentIndex(2)  # TRADE HISTORY (PAPER)
                self.assertTrue(win.dash_screen.hist_table.isSortingEnabled())
                win.dash_screen.blotter_filter.setText("NON_EXISTENT_SYMBOL")
                self.assertIn("No matching", win.dash_screen.lbl_blotter_detail.text())
                win.dash_screen.btn_blotter_clear.click()
                self.assertIn("Showing 1/1", win.dash_screen.lbl_blotter_detail.text())

                # 4. Refresh error feedback
                orig_read = boundary.read_dashboard
                boundary.read_dashboard = lambda: (_ for _ in ()).throw(RuntimeError("engine_timeout"))  # type: ignore[assignment]
                win.refresh()
                self.assertIn("Refresh error (RuntimeError): engine_timeout", win.status_lbl.text())
                boundary.read_dashboard = orig_read  # type: ignore[assignment]
                win.refresh()
                self.assertIn("Telemetry:", win.status_lbl.text())
            finally:
                win.close()

    def test_09_page02_trading_workspace_candlestick_zones_and_controls(self) -> None:
        _qt_app()
        with tempfile.TemporaryDirectory(prefix="qorvex_p02_tw_") as td:
            root = Path(td)
            jpath = root / "paper_session.sqlite"
            boundary = LocalDeskEngineBoundary(project_root=root, journal_path=jpath)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                win.select_section("Trading Workspace")
                win.refresh()
                tw = win.trade_screen
                # Zone A: Market Header Strip
                self.assertTrue(bool(tw.tw_kpi_spot.val.text()))
                self.assertRegex(tw.tw_kpi_risk.val.text(), r"^(Policy: |Risk Budget Check: )")
                # Zone B: Candlestick chart & Fit/1m/5m controls
                self.assertIsNotNone(tw.btn_fit_chart)
                tw.btn_5m.click()
                self.assertEqual(tw._timeframe, "5m")
                tw.btn_1m.click()
                self.assertEqual(tw._timeframe, "1m")
                # Zone C, D, E: Market Context, Trade Analysis, Risk & Options Context
                self.assertIn("UNAVAILABLE (NFO deferred)", tw.rsk_matrix._cells["Options Chain"].text())
                self.assertIn("UNAVAILABLE (NFO deferred)", tw.rsk_matrix._cells["IV / PCR"].text())
                self.assertIn("INDEX ONLY (NFO deferred)", tw.ctx_matrix._cells["Execution Scope"].text())
                # Zone F: State-aware PAPER controls (stopped/idle -> pause/resume/stop disabled)
                self.assertFalse(tw._action_buttons["paper_pause"].isEnabled())
                self.assertFalse(tw._action_buttons["paper_resume"].isEnabled())
                self.assertFalse(tw._action_buttons["paper_stop"].isEnabled())
                self.assertIn("No PAPER session running. Candidate generation is inactive.", tw.lbl_cand_empty.text())
            finally:
                win.close()

    def test_page02_paper_execution_controls_roundtrip_and_state_rules(self) -> None:
        _qt_app()
        from src.desk_ops.live_paper_app_server import LivePaperAppServer
        from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "journal.db"
            cfg_path = root / "desk_config.json"
            cfg_path.write_text("{}", encoding="utf-8")

            class _StubPaths:
                journal = jpath
                desk_config = cfg_path
                live_collector_status = None
                market_candles = None

            class _StubPaperApp:
                def __init__(self) -> None:
                    self.paths = _StubPaths()
                    self.app_state = "IDLE"
                    self.risk_confirmed = False
                    self.profile_id = "UNCONFIRMED"
                    self.refuse_next_start = False

                def confirm_risk_profile(self) -> dict:
                    self.risk_confirmed = True
                    self.profile_id = "RISK-TEST-001"
                    return {"risk_profile_id": self.profile_id}

                def start(self) -> dict:
                    if self.refuse_next_start:
                        raise RuntimeError("options_gate_unavailable")
                    if not self.risk_confirmed:
                        raise RuntimeError("risk_profile_not_confirmed")
                    self.app_state = "RUNNING"
                    return self.snapshot()

                def pause(self) -> dict:
                    if self.app_state != "RUNNING":
                        raise RuntimeError("pause_refused")
                    self.app_state = "PAUSED"
                    return self.snapshot()

                def resume(self) -> dict:
                    if self.app_state != "PAUSED":
                        raise RuntimeError("resume_refused")
                    self.app_state = "RUNNING"
                    return self.snapshot()

                def stop(self) -> dict:
                    self.app_state = "STOPPED"
                    return self.snapshot()

                def refresh(self) -> dict:
                    return self.snapshot()

                def snapshot(self) -> dict:
                    return {
                        "app_state": self.app_state,
                        "controller_state": self.app_state if self.app_state in ("RUNNING", "PAUSED") else "NONE",
                        "runtime_state": "TRADING" if self.app_state == "RUNNING" else ("PAUSED" if self.app_state == "PAUSED" else "NONE"),
                        "admits_allowed": self.app_state == "RUNNING",
                        "active_risk_profile_id": self.profile_id,
                        "risk_confirmation": {"confirmed": self.risk_confirmed},
                        "execution_mode": "PAPER",
                        "real_execution_available": False,
                        "order_mutation_enabled": False,
                        "risk_limits": {"per_trade_risk": "100.00", "daily_loss_limit": "500.00", "max_exposure": "1000.00"},
                        "pnl": {"realised": "0.00", "trades_today": 0},
                    }

            stub_app = _StubPaperApp()
            server = LivePaperAppServer(stub_app, host="127.0.0.1", port=0)
            server.start()
            try:
                port = server._httpd.server_port
                boundary = RemoteDeskEngineBoundary(
                    base_url=f"http://127.0.0.1:{port}",
                    local_boundary=LocalDeskEngineBoundary(project_root=root, journal_path=jpath, paper_app=stub_app),
                    timeout_seconds=2.0,
                )
                win = QorvexMainWindow(
                    boundary=boundary,
                    journal_path=jpath,
                    preferences_path=root / "prefs.json",
                    project_root=root,
                )
                try:
                    win.select_section("Trading Workspace")
                    win.refresh()
                    tw = win.trade_screen

                    # IDLE + unconfirmed risk: only Confirm Risk and Refresh enabled
                    self.assertTrue(tw._action_buttons["paper_confirm_risk"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_start"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_pause"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_resume"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_stop"].isEnabled())
                    self.assertTrue(tw._refresh_button.isEnabled())

                    # 1. Confirm Risk
                    tw._action_buttons["paper_confirm_risk"].click()
                    self.assertTrue(stub_app.risk_confirmed)
                    self.assertIn("[OK]", tw.lbl_feedback.text())
                    self.assertIn("Start PAPER", tw.lbl_feedback.text())
                    self.assertTrue(tw._action_buttons["paper_start"].isEnabled())

                    # 2. Start PAPER refusal (HTTP 409) shows [REFUSED] and keeps IDLE
                    stub_app.refuse_next_start = True
                    tw._action_buttons["paper_start"].click()
                    self.assertIn("[REFUSED]", tw.lbl_feedback.text())
                    self.assertEqual(stub_app.app_state, "IDLE")

                    # 3. Start PAPER success -> RUNNING
                    stub_app.refuse_next_start = False
                    tw._action_buttons["paper_start"].click()
                    self.assertEqual(stub_app.app_state, "RUNNING")
                    self.assertFalse(tw._action_buttons["paper_confirm_risk"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_start"].isEnabled())
                    self.assertTrue(tw._action_buttons["paper_pause"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_resume"].isEnabled())
                    self.assertTrue(tw._action_buttons["paper_stop"].isEnabled())

                    # 4. Pause -> PAUSED
                    tw._action_buttons["paper_pause"].click()
                    self.assertEqual(stub_app.app_state, "PAUSED")
                    self.assertFalse(tw._action_buttons["paper_pause"].isEnabled())
                    self.assertTrue(tw._action_buttons["paper_resume"].isEnabled())
                    self.assertTrue(tw._action_buttons["paper_stop"].isEnabled())

                    # 5. Resume -> RUNNING
                    tw._action_buttons["paper_resume"].click()
                    self.assertEqual(stub_app.app_state, "RUNNING")
                    self.assertTrue(tw._action_buttons["paper_pause"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_resume"].isEnabled())

                    # 6. Stop PAPER -> STOPPED
                    tw._action_buttons["paper_stop"].click()
                    self.assertEqual(stub_app.app_state, "STOPPED")
                    self.assertTrue(tw._action_buttons["paper_confirm_risk"].isEnabled())
                    self.assertTrue(tw._action_buttons["paper_start"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_pause"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_resume"].isEnabled())
                    self.assertFalse(tw._action_buttons["paper_stop"].isEnabled())

                    # 7. Refresh button
                    tw._refresh_button.click()
                    self.assertEqual(tw.lbl_feedback.text(), "Workspace telemetry refreshed.")

                    # 8. DISCONNECTED disables all 5 command buttons
                    from dataclasses import replace

                    disconn_snap = replace(boundary.read_paper_workspace(), session_state="DISCONNECTED")
                    tw.render(disconn_snap)
                    for btn in tw._action_buttons.values():
                        self.assertFalse(btn.isEnabled())
                    self.assertTrue(tw._refresh_button.isEnabled())
                finally:
                    win.close()
            finally:
                server.stop()

    def test_10_page03_strategy_intelligence_six_zones_and_index_only_mode(self) -> None:
        _qt_app()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "journal.db"
            boundary = LocalDeskEngineBoundary(journal_path=jpath, project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                win.select_section("Strategies")
                win.refresh()
                st = win.strat_screen

                # Strict options-access boundary badges
                self.assertIn("OPTIONS ACCESS: NOT ENABLED", st.badge_opt.text())
                self.assertIn("DATA SCOPE: NIFTY INDEX ONLY", st.badge_scope.text())
                self.assertIn("OPTIONS FUNCTIONALITY: DEFERRED", st.badge_opt_fn.text())
                self.assertIn("REAL EXEC: DISABLED", st.badge_real.text())

                # Zone A & B: Strategy Overview & Active Profile
                self.assertEqual(st.pipeline_combo.count(), 6)
                self.assertEqual(st.overview_matrix._cells["Instrument Scope"].text(), "NIFTY INDEX DATA ONLY")
                self.assertIn("NIFTY 50 Index", st.pipe_matrix._cells["Underlying"].text())

                # Zone C: 9-stage index decision flow
                self.assertEqual(st.flow_table.rowCount(), 9)
                self.assertIn("INDEX-QUALIFIED", st.lbl_flow_note.text().upper())

                # Switch pipeline to L9-H-01 backtest and back
                st.pipeline_combo.setCurrentIndex(2)
                self.assertIn("L9-H-01", st.pipe_matrix._cells["Pipeline Identity"].text())
                self.assertEqual(st.flow_table.rowCount(), 5)
                st.pipeline_combo.setCurrentIndex(0)
                self.assertEqual(st.flow_table.rowCount(), 9)

                # Zone D: Parameter Registry read-only & filtering
                total_params = st.param_table.rowCount()
                self.assertGreaterEqual(total_params, 10)
                for r in range(total_params):
                    self.assertEqual(st.param_table.item(r, 5).text(), "READ-ONLY")
                st.param_source_filter.setCurrentText("Decision Engine")
                self.assertEqual(st.param_table.rowCount(), 2)
                st.param_search.setText("VOLATILITY")
                self.assertEqual(st.param_table.rowCount(), 1)
                st.param_search.clear()
                st.param_source_filter.setCurrentText("All Sources")
                self.assertEqual(st.param_table.rowCount(), total_params)

                # Zone E: Separated performance categories & honest empty states
                st.perf_category_combo.setCurrentText("PAPER Trading Results")
                self.assertIn("0 closed PAPER trades", st.lbl_perf_note.text())
                st.perf_category_combo.setCurrentText("Live Trading Results")
                self.assertIn("DISABLED", st.perf_matrix._cells["Status"].text())
                st.perf_category_combo.setCurrentText("Historical Decision Validation")
                self.assertIn("Historical Decision Validation", st.perf_matrix._cells["Category"].text())
                st.perf_category_combo.setCurrentText("Historical Index Analysis")
                self.assertIn("OPTIONS NOT ENABLED", st.perf_matrix._cells["Status"].text())

                # Zone F: Validation & Dependencies
                self.assertIn("NOT ENABLED", st.val_matrix._cells["Options Access"].text())
                self.assertIn("Zerodha NFO Options Access", st.val_matrix._cells["Missing Dependencies"].text())

                # Refresh & Navigation controls
                st.btn_refresh.click()
                st.btn_open_risk_cfg.click()
                self.assertEqual(win._active_section, "Risk & Configuration")
                win.select_section("Strategies")
                st.btn_open_trade_ws.click()
                self.assertEqual(win._active_section, "Trading Workspace")
            finally:
                win.close()

    def test_11_page04_positions_orders_six_zones_filtering_and_selection(self) -> None:
        _qt_app()
        from src.desktop_app.models import OrderRecordView, PositionsOrdersSnapshot

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "journal.db"
            boundary = LocalDeskEngineBoundary(journal_path=jpath, project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                win.select_section("Positions & Orders")
                win.refresh()
                po = win.pos_ord_screen

                # Strict operating boundary badges
                self.assertIn("DATA SCOPE: NIFTY INDEX ONLY", po.badge_scope.text())
                self.assertIn("OPTIONS ACCESS: NOT ENABLED", po.badge_opt.text())
                self.assertIn("REAL EXEC: DISABLED", po.badge_real.text())
                self.assertIn("ORDER MUTATION: DISABLED", po.badge_mut.text())

                # Unavailable data (no journal.db yet) vs honest empty dataset
                self.assertEqual(po.kpi_open_pos.val.text(), "UNAVAILABLE")
                self.assertIn("UNAVAILABLE", po.lbl_pos_meta.text())

                empty_snap = PositionsOrdersSnapshot(
                    refreshed_at="2026-12-19T13:29:00+05:30",
                    positions=(),
                    orders=(),
                    stop_premium="NONE",
                    target_premium="NONE",
                    entry_time="NONE",
                    data_source="PAPER_LEDGER",
                )
                po.render(empty_snap)
                self.assertEqual(po.kpi_open_pos.val.text(), "0")
                self.assertIn("FLAT", po.kpi_unrealised_pnl.val.text())
                self.assertIn("0 open PAPER positions", po.lbl_pos_meta.text())

                # Populate with synthetic test snapshot (1 open PAPER pos, 2 PAPER orders incl. 1 REJECTED)
                snap = PositionsOrdersSnapshot(
                    refreshed_at="2026-12-19T13:30:00+05:30",
                    positions=(
                        OpenPositionSummary(
                            symbol="NIFTY26DEC25800CE",
                            side="BUY",
                            quantity=25,
                            entry_price="120.00",
                            mark_price="132.00",
                            unrealized_pnl="300.00",
                            data_source="PAPER_RUNTIME",
                        ),
                    ),
                    orders=(
                        OrderRecordView(
                            order_id="ORD-101",
                            instrument="NIFTY26DEC25800CE",
                            side="BUY",
                            quantity=25,
                            order_type="LIMIT",
                            status="FILLED",
                            requested_price="120.00",
                            average_fill_price="120.00",
                            filled_qty=25,
                            remaining_qty=0,
                            rejection_reason="",
                            trade_or_session_id="2026-12-19T10:00:00+05:30",
                            data_source="PAPER_LEDGER",
                        ),
                        OrderRecordView(
                            order_id="ORD-102",
                            instrument="NIFTY26DEC25900CE",
                            side="BUY",
                            quantity=25,
                            order_type="LIMIT",
                            status="REJECTED",
                            requested_price="95.00",
                            average_fill_price="0.00",
                            filled_qty=0,
                            remaining_qty=25,
                            rejection_reason="RISK_LIMIT_EXCEEDED",
                            trade_or_session_id="2026-12-19T10:05:00+05:30",
                            data_source="PAPER_LEDGER",
                        ),
                    ),
                    stop_premium="90.00",
                    target_premium="180.00",
                    entry_time="2026-12-19T10:00:00+05:30",
                    data_source="PAPER_LEDGER",
                )
                po.render(snap)

                # Zone A KPIs
                self.assertEqual(po.kpi_open_pos.val.text(), "1")
                self.assertEqual(po.kpi_pending_ord.val.text(), "0")
                self.assertEqual(po.kpi_completed_ord.val.text(), "2")
                self.assertEqual(po.kpi_unrealised_pnl.val.text(), "300.00")
                self.assertEqual(po.kpi_exposure.val.text(), "3300.00")

                # Zone B selection -> Zone D details
                po.pos_table.selectRow(0)
                self.assertIn("Position POS-1", po.lbl_detail_title.text())

                # Zone C filters (Rejected / Failed, Broker separation) + selection -> Zone D
                po.ord_status_filter.setCurrentText("Rejected / Failed")
                self.assertEqual(po.ord_table.rowCount(), 1)
                po.ord_table.selectRow(0)
                self.assertIn("ORD-102", po.lbl_detail_title.text())
                self.assertIn("RISK_LIMIT_EXCEEDED", po.lbl_detail_extra.text())

                po.ord_status_filter.setCurrentText("All Statuses")
                po.ord_source_filter.setCurrentText("Broker (Read-Only)")
                self.assertEqual(po.ord_table.rowCount(), 0)
                po.ord_source_filter.setCurrentText("PAPER / Simulated")
                self.assertEqual(po.ord_table.rowCount(), 2)

                # Zone E timeline filtering
                self.assertEqual(po.timeline_table.rowCount(), 2)
                po.timeline_filter.setCurrentText("Rejections & Failures")
                self.assertEqual(po.timeline_table.rowCount(), 1)

                # Zone F integrity
                self.assertIn("DISABLED", po.integrity_matrix._cells["Real Execution"].text())
                self.assertIn("DISABLED", po.integrity_matrix._cells["Order Mutation"].text())

                # Refresh & navigation
                po.btn_refresh.click()
                po.btn_open_journal.click()
                self.assertEqual(win._active_section, "Trade Journal")
            finally:
                win.close()

    def test_12_page05_trade_journal_six_zones_forensics_and_separation(self) -> None:
        _qt_app()
        from src.desktop_app.models import JournalTradeRecord, TradeJournalSnapshot

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "journal.db"
            boundary = LocalDeskEngineBoundary(journal_path=jpath, project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                win.select_section("Trade Journal")
                win.refresh()
                tj = win.journal_screen

                # Strict operating boundary badges
                self.assertIn("DATA SCOPE: NIFTY INDEX ONLY", tj.badge_scope.text())
                self.assertIn("OPTIONS ACCESS: NOT ENABLED", tj.badge_opt.text())
                self.assertIn("REAL EXEC: DISABLED", tj.badge_real.text())

                # DB error / missing file state
                err_snap = TradeJournalSnapshot(
                    refreshed_at="2026-12-19T13:50:00+05:30",
                    trades=(),
                    journal_path=str(jpath),
                    data_source="UNAVAILABLE",
                    error="journal_db_missing",
                )
                tj.render(err_snap)
                self.assertEqual(tj.kpi_total.val.text(), "UNAVAILABLE")
                self.assertEqual(tj.integrity_matrix._cells["DB Health"].text(), "ERROR")

                # Empty journal (healthy file, 0 trades)
                jpath.write_bytes(b"")
                empty_snap = TradeJournalSnapshot(
                    refreshed_at="2026-12-19T13:51:00+05:30",
                    trades=(),
                    journal_path=str(jpath),
                    data_source="SQLITE_JOURNAL",
                )
                tj.render(empty_snap)
                self.assertEqual(tj.kpi_total.val.text(), "0")
                self.assertIn("UNAVAILABLE", tj.kpi_avg_pnl.val.text())
                self.assertIn("0 closed PAPER trades", tj.lbl_analytics_note.text())

                # Populated journal (1 WIN, 1 LOSS, 1 OPEN)
                pop_snap = TradeJournalSnapshot(
                    refreshed_at="2026-12-19T13:52:00+05:30",
                    trades=(
                        JournalTradeRecord(
                            trade_id="TRD-1",
                            session_id="SES-1",
                            instrument="NIFTY26DEC25800CE",
                            direction="BUY",
                            entry_time="2026-12-18T10:00:00+05:30",
                            exit_time="2026-12-18T10:30:00+05:30",
                            entry_price="100.00",
                            exit_price="112.00",
                            quantity=25,
                            gross_pnl="300.00",
                            charges="20.00",
                            slippage="1.00",
                            net_pnl="280.00",
                            setup_rationale="Bullish breakout confirmed",
                            trace_id="TRC-1",
                            risk_decision="APPROVED",
                            exit_reason="TARGET_HIT",
                            outcome="WIN",
                            events=("ENTRY_FILL 100.00", "EXIT_FILL 112.00"),
                        ),
                        JournalTradeRecord(
                            trade_id="TRD-2",
                            session_id="SES-1",
                            instrument="NIFTY26DEC25900CE",
                            direction="BUY",
                            entry_time="2026-12-19T10:00:00+05:30",
                            exit_time="2026-12-19T10:15:00+05:30",
                            entry_price="100.00",
                            exit_price="96.00",
                            quantity=25,
                            gross_pnl="-100.00",
                            charges="20.00",
                            slippage="1.00",
                            net_pnl="-120.00",
                            setup_rationale="Reversal failed",
                            trace_id="TRC-2",
                            risk_decision="APPROVED",
                            exit_reason="STOP_LOSS",
                            outcome="LOSS",
                            events=("ENTRY_FILL 100.00", "EXIT_REJECTED_RETRY"),
                        ),
                        JournalTradeRecord(
                            trade_id="TRD-3",
                            session_id="SES-2",
                            instrument="NIFTY26DEC26000PE",
                            direction="BUY",
                            entry_time="2026-12-19T11:00:00+05:30",
                            exit_time="NONE",
                            entry_price="80.00",
                            exit_price="0.00",
                            quantity=25,
                            gross_pnl="0.00",
                            charges="10.00",
                            slippage="0.00",
                            net_pnl="0.00",
                            setup_rationale="Active position",
                            trace_id="TRC-3",
                            risk_decision="APPROVED",
                            exit_reason="NONE",
                            outcome="OPEN",
                            events=("ENTRY_FILL 80.00",),
                        ),
                    ),
                    journal_path=str(jpath),
                    data_source="SQLITE_JOURNAL",
                )
                tj.render(pop_snap)

                # Zone A KPIs
                self.assertEqual(tj.kpi_total.val.text(), "3")
                self.assertEqual(tj.kpi_closed.val.text(), "2")
                self.assertEqual(tj.kpi_open.val.text(), "1")
                self.assertEqual(tj.kpi_wins.val.text(), "1")
                self.assertEqual(tj.kpi_losses.val.text(), "1")
                self.assertEqual(tj.kpi_net_pnl.val.text(), "160.00")
                self.assertEqual(tj.kpi_charges.val.text(), "50.00")
                self.assertEqual(tj.kpi_avg_pnl.val.text(), "80.00")

                # Zone B filters (date, outcome, state, search)
                tj.date_filter_edit.setText("2026-12-18")
                self.assertEqual(tj.table.rowCount(), 1)
                tj.date_filter_edit.clear()
                tj.outcome_filter.setCurrentText("LOSS")
                self.assertEqual(tj.table.rowCount(), 1)
                tj.outcome_filter.setCurrentText("All Outcomes")
                tj.state_filter.setCurrentText("Open Only")
                self.assertEqual(tj.table.rowCount(), 1)
                tj.state_filter.setCurrentText("All States")
                self.assertEqual(tj.table.rowCount(), 3)

                # Zone C selection + Zone D timeline filter
                tj.focus_trade("TRD-2")
                self.assertIn("TRD-2", tj.lbl_detail.text())
                self.assertIn("STOP_LOSS", tj.lbl_detail.text())
                self.assertEqual(tj.timeline_table.rowCount(), 5)
                tj.timeline_filter.setCurrentText("Rejections & Failures")
                self.assertEqual(tj.timeline_table.rowCount(), 1)
                tj.timeline_filter.setCurrentText("Selected Trade Only")
                self.assertEqual(tj.timeline_table.rowCount(), 2)

                # Zone E dataset separation
                tj.perf_scope_combo.setCurrentText("Live Broker Trading Results")
                self.assertIn("REAL_EXECUTION_AVAILABLE = False", tj.analytics_matrix._cells["Scope / Gate"].text())
                tj.perf_scope_combo.setCurrentText("Historical Decision Validation")
                self.assertIn("Validation Only", tj.analytics_matrix._cells["Profit Factor"].text())
                tj.perf_scope_combo.setCurrentText("Actual PAPER Trading Results")
                self.assertIn("50.0%", tj.analytics_matrix._cells["Win / Avg W-L"].text())

                # Zone F integrity & navigation
                self.assertEqual(tj.integrity_matrix._cells["Reconciliation"].text(), "Open=1 | Closed=2")
                tj.btn_refresh.click()
                tj.btn_open_pos_ord.click()
                self.assertEqual(win._active_section, "Positions & Orders")
                win.select_section("Trade Journal")
                tj.btn_open_perf.click()
                self.assertEqual(win._active_section, "Performance")
            finally:
                win.close()

    def test_13_page06_performance_analytics_six_zones_and_dataset_separation(self) -> None:
        _qt_app()
        from src.desktop_app.models import (
            JournalTradeRecord,
            PerformanceSnapshot,
            TradeDecisionSnapshot,
            TradeDecisionView,
            TradeJournalSnapshot,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "journal.db"
            boundary = LocalDeskEngineBoundary(journal_path=jpath, project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                win.select_section("Performance")
                win.refresh()
                pf = win.perf_screen

                # Boundary badges
                self.assertIn("DATA SCOPE: NIFTY INDEX ONLY", pf.badge_scope.text())
                self.assertIn("OPTIONS: NOT ENABLED", pf.badge_opt.text())
                self.assertIn("REAL EXEC: DISABLED", pf.badge_real.text())

                # Zero closed trades -> UNAVAILABLE for derived ratios
                empty_perf = PerformanceSnapshot(
                    refreshed_at="2026-12-19T18:45:00+05:30",
                    mode="PAPER",
                    period_label="ALL_TIME",
                    closed_trades=0,
                    open_trades_excluded=0,
                    winning_trades=0,
                    losing_trades=0,
                    breakeven_trades=0,
                    win_rate="0.0%",
                    total_gross_pnl="0.00",
                    total_charges="0.00",
                    total_net_pnl="0.00",
                    average_win="0.00",
                    average_loss="0.00",
                    largest_winner="0.00",
                    largest_loser="0.00",
                    max_drawdown="0.00",
                    profit_factor="0.00",
                    data_source="SQLITE_JOURNAL",
                )
                pf.render(empty_perf, None)
                self.assertIn("UNAVAILABLE", pf.perf_matrix._cells["Win Rate"].text())
                self.assertIn("UNAVAILABLE", pf.perf_matrix._cells["Profit Factor"].text())
                self.assertIn("UNAVAILABLE", pf.stats_matrix._cells["Avg Hold Time"].text())

                # Drawdown & cumulative helpers
                self.assertEqual(pf._compute_drawdown_series([100.0, 150.0, 120.0, 180.0]), [0.0, 0.0, -30.0, 0.0])
                self.assertEqual(pf._compute_cumulative([100.0, -30.0, 50.0]), [100.0, 70.0, 120.0])

                # Populated closed trades + decision quality
                pop_perf = PerformanceSnapshot(
                    refreshed_at="2026-12-19T18:46:00+05:30",
                    mode="PAPER",
                    period_label="ALL_TIME",
                    closed_trades=2,
                    open_trades_excluded=0,
                    winning_trades=1,
                    losing_trades=1,
                    breakeven_trades=0,
                    win_rate="50.0%",
                    total_gross_pnl="200.00",
                    total_charges="40.00",
                    total_net_pnl="160.00",
                    average_win="280.00",
                    average_loss="-120.00",
                    largest_winner="280.00",
                    largest_loser="-120.00",
                    max_drawdown="120.00",
                    profit_factor="2.33",
                    data_source="SQLITE_JOURNAL",
                )
                j_snap = TradeJournalSnapshot(
                    refreshed_at="2026-12-19T18:46:00+05:30",
                    trades=(
                        JournalTradeRecord(
                            trade_id="T1",
                            session_id="S1",
                            instrument="NIFTY26DEC25800CE",
                            direction="BUY",
                            entry_time="2026-12-18T10:00:00+05:30",
                            exit_time="2026-12-18T10:30:00+05:30",
                            entry_price="100.00",
                            exit_price="112.00",
                            quantity=25,
                            gross_pnl="300.00",
                            charges="20.00",
                            slippage="0.00",
                            net_pnl="280.00",
                            setup_rationale="Breakout",
                            trace_id="TR1",
                            risk_decision="APPROVED",
                            exit_reason="TARGET",
                            outcome="WIN",
                            events=(),
                        ),
                        JournalTradeRecord(
                            trade_id="T2",
                            session_id="S1",
                            instrument="NIFTY26DEC25900CE",
                            direction="BUY",
                            entry_time="2026-12-19T10:00:00+05:30",
                            exit_time="2026-12-19T10:15:00+05:30",
                            entry_price="100.00",
                            exit_price="96.00",
                            quantity=25,
                            gross_pnl="-100.00",
                            charges="20.00",
                            slippage="0.00",
                            net_pnl="-120.00",
                            setup_rationale="Stop",
                            trace_id="TR2",
                            risk_decision="APPROVED",
                            exit_reason="SL",
                            outcome="LOSS",
                            events=(),
                        ),
                    ),
                    journal_path=str(jpath),
                    data_source="SQLITE_JOURNAL",
                )
                d_view = TradeDecisionView(
                    decision_id="DEC-1",
                    evaluated_at="2026-12-19T18:45:00+05:30",
                    candle_timestamp_1m="2026-12-18T15:29:00+05:30",
                    candle_timestamp_5m="2026-12-18T15:25:00+05:30",
                    market_bias="BULLISH",
                    regime="TRENDING",
                    setup_classification="STALE_BULLISH",
                    confirmation_status="FAILED",
                    passed_conditions=(),
                    failed_conditions=("5m_candle_freshness=STALE",),
                    invalidation_conditions=(),
                    risk_status="APPROVED",
                    risk_summary="OK",
                    final_decision="REJECTED",
                    explanation="Stale 5m candle",
                    executable_options_ready=False,
                )
                d_snap = TradeDecisionSnapshot(
                    current=d_view,
                    history=(d_view,),
                )
                pf.render(pop_perf, None, journal=j_snap, decision=d_snap)

                # Zone A, C, D, E, F assertions
                self.assertEqual(pf.perf_matrix._cells["Win Rate"].text(), "50.0%")
                self.assertEqual(pf.stats_matrix._cells["Avg Hold Time"].text(), "22.5 min")
                self.assertEqual(pf.stats_matrix._cells["Max Consec W / L"].text(), "1 / 1")
                self.assertEqual(pf.stats_matrix._cells["Avg Charges"].text(), "20.00")
                self.assertEqual(pf.cond_matrix._cells["Sample Size (n)"].text(), "2")
                self.assertEqual(pf.dec_matrix._cells["Freshness Fails"].text(), "1")
                self.assertIn("Excluded", pf.dec_matrix._cells["Signal != Trade"].text())
                self.assertIn("REAL_EXEC=False", pf.integrity_matrix._cells["Safety Gate"].text())

                # Chart mode toggles & fit
                pf.eq_mode_combo.setCurrentText("Drawdown Curve")
                pf.daily_mode_combo.setCurrentText("Daily Cumulative Net P&L (IST)")
                pf.btn_fit_charts.click()

                # Dataset separation
                pf.dataset_combo.setCurrentText("Historical Decision Validation")
                self.assertEqual(pf.perf_matrix._cells["Closed Trades"].text(), "0 (Decision Only)")
                pf.dataset_combo.setCurrentText("Historical Index Analysis")
                self.assertEqual(pf.perf_matrix._cells["Closed Trades"].text(), "0 (Index Only)")
                pf.dataset_combo.setCurrentText("Live Broker Performance")
                self.assertEqual(pf.perf_matrix._cells["Closed Trades"].text(), "0 (Live Disabled)")
                pf.dataset_combo.setCurrentText("Actual PAPER Trading Performance")

                # Refresh & Navigation
                pf.btn_refresh.click()
                pf.btn_open_journal.click()
                self.assertEqual(win._active_section, "Trade Journal")
                win.select_section("Performance")
                pf.btn_open_strategies.click()
                self.assertEqual(win._active_section, "Strategies")
            finally:
                win.close()

    def test_14_page07_risk_configuration_six_zones_draft_and_immutability(self) -> None:
        _qt_app()
        import shutil
        from src.desktop_app.models import DeskCommand, DeskCommandResult

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_copy = root / "desk_config.json"
            prod_cfg = Path("config/operator/desk_config.json")
            shutil.copy2(prod_cfg, cfg_copy)
            orig_bytes = cfg_copy.read_bytes()

            raw_cfg = json.loads(cfg_copy.read_text(encoding="utf-8"))
            snap = RiskConfigSnapshot(
                loaded=True,
                owner_approved=bool(raw_cfg.get("owner_approved", False)),
                environment=str(raw_cfg.get("environment", "PAPER_LIVE_DATA")),
                config_path=str(cfg_copy),
                settings=dict(raw_cfg.get("risk_settings") or {}),
                raw_payload=raw_cfg,
                data_source="ISOLATED_TEST_CONFIG",
            )

            commands_sent: list[DeskCommand] = []
            saved_drafts: list[dict] = []

            def _mock_send(cmd: DeskCommand) -> DeskCommandResult:
                commands_sent.append(cmd)
                if cmd.action == "validate_risk_draft":
                    from src.desk_ops.risk_profile import validate_profile_dict

                    _cfg, errs = validate_profile_dict(cmd.payload or {})
                    if errs:
                        return DeskCommandResult(accepted=False, status="INVALID", message="; ".join(errs))
                    return DeskCommandResult(accepted=True, status="VALID", message="Draft valid")
                if cmd.action == "paper_save_risk_profile":
                    saved_drafts.append(dict(cmd.payload or {}))
                    return DeskCommandResult(accepted=True, status="SAVED_UNCONFIRMED", message="Draft saved")
                return DeskCommandResult(accepted=False, status="REFUSED", message="Not invoked in test")

            rc = RiskConfigScreen(_mock_send)
            rc.render(snap)
            try:
                # Boundary badges & Zone A
                self.assertIn("SILENT MUTATION: DISABLED", rc.badge_mut.text())
                self.assertEqual(rc.policy_matrix._cells["Per-Trade Risk"].text(), "100")
                self.assertEqual(rc.policy_matrix._cells["Daily Loss Cap"].text(), "400")
                self.assertEqual(rc.policy_matrix._cells["Capital / Max Exp"].text(), "10000")

                # Zone B search & category filter
                self.assertEqual(rc.table.rowCount(), 11)
                rc.param_cat_filter.setCurrentText("Cost Assumptions")
                self.assertEqual(rc.table.rowCount(), 2)
                rc.param_cat_filter.setCurrentText("All Categories")
                rc.param_search.setText("per_trade")
                self.assertEqual(rc.table.rowCount(), 1)
                rc.param_search.clear()
                self.assertEqual(rc.table.rowCount(), 11)

                # Zone C invalid numeric & cross-param validation
                rc._draft_inputs["per_trade_risk"].setText("abc")
                self.assertEqual(rc._field_status_labels["per_trade_risk"].text(), "INVALID")
                rc._draft_inputs["per_trade_risk"].setText("500")  # > daily_loss_ceiling (400)
                self.assertIn("per_trade_risk > daily_loss_ceiling", rc.lbl_unsaved.text())
                rc._draft_inputs["per_trade_risk"].setText("6000")  # > max bound (5000)
                rc.btn_validate.click()
                self.assertIn("[INVALID]", rc.lbl_res.text())

                # Reset Draft & valid draft save (does NOT modify approved cfg_copy)
                rc.btn_reset_draft.click()
                self.assertEqual(rc._draft_inputs["per_trade_risk"].text(), "100")
                rc._draft_inputs["per_trade_risk"].setText("150")
                self.assertIn("1 unsaved draft modification", rc.lbl_unsaved.text())
                rc.btn_save.click()
                self.assertIn("[SAVED_UNCONFIRMED]", rc.lbl_res.text())
                self.assertEqual(len(saved_drafts), 1)
                self.assertEqual(cfg_copy.read_bytes(), orig_bytes)
                self.assertFalse(any(c.action == "paper_confirm_risk" for c in commands_sent))

                # Zone D, E, F
                self.assertEqual(rc.val_matrix._cells["Owner Approval"].text(), "APPROVED")
                self.assertEqual(rc.val_matrix._cells["Runtime Confirm"].text(), "PENDING")
                self.assertIn("Confirm Risk", rc.runtime_matrix._cells["Pending Reason"].text())
                self.assertEqual(rc.gov_matrix._cells["Silent Mutation"].text(), "DISABLED")

                # Missing config error handling
                err_snap = RiskConfigSnapshot(
                    loaded=False,
                    owner_approved=False,
                    environment="UNKNOWN",
                    config_path=str(root / "missing.json"),
                    settings={},
                    raw_payload={},
                    error="config_not_found",
                    data_source="UNAVAILABLE",
                )
                rc.render(err_snap)
                self.assertEqual(rc.val_matrix._cells["Schema Validity"].text(), "REJECTED")
                rc.btn_validate.click()
                self.assertIn("[LOAD_ERROR]", rc.lbl_res.text())
            finally:
                rc.close()

    def test_15_page08_market_intelligence_six_zones_and_index_only_mode(self) -> None:
        _qt_app()
        from src.desktop_app.models import (
            CompletedBarItem,
            CompletedBarsSnapshot,
            NiftyIntelligenceSnapshot,
            TradeDecisionSnapshot,
            TradeDecisionView,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "journal.db"
            boundary = LocalDeskEngineBoundary(journal_path=jpath, project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                win.select_section("Market Intelligence")
                mi = win.mkt_intel_screen

                # Strict options boundary badges
                self.assertIn("OPTIONS ACCESS: NOT ENABLED", mi.badge_opt.text())
                self.assertIn("OPTIONS FUNCTIONALITY: DEFERRED", mi.badge_opt_fn.text())
                self.assertIn("DATA SCOPE: NIFTY INDEX ONLY", mi.badge_scope.text())
                self.assertIn("REAL EXEC: DISABLED", mi.badge_real.text())

                # Custom read_bars_fn with genuine 09:15 IST session open + previous session bars
                bars_5m = (
                    CompletedBarItem("2026-12-18T15:20:00+05:30", 25700.0, 25720.0, 25680.0, 25710.0, 0, "TEST", "5m"),
                    CompletedBarItem("2026-12-19T09:15:00+05:30", 25800.0, 25840.0, 25790.0, 25830.0, 0, "TEST", "5m"),
                    CompletedBarItem("2026-12-19T09:20:00+05:30", 25830.0, 25860.0, 25820.0, 25850.0, 0, "TEST", "5m"),
                )
                backfill_calls: list[str] = []

                def _read_bars(tf: str, end_at: str | None = None) -> CompletedBarsSnapshot:
                    if end_at is not None:
                        backfill_calls.append(end_at)
                    return CompletedBarsSnapshot(
                        symbol="NIFTY",
                        timeframe=tf,
                        bars=bars_5m,
                        source="TEST",
                        bar_source="TEST_BARS",
                        last_bar_at="2026-12-19T09:20:00+05:30",
                        age_seconds=15.0,
                        freshness="FRESH",
                    )

                mi._read_bars_fn = _read_bars
                dash = boundary.read_dashboard()
                intel = NiftyIntelligenceSnapshot(
                    assessed_at="2026-12-19T09:20:15+05:30",
                    available=True,
                    source="TEST_ENGINE",
                    freshness_1m="FRESH",
                    freshness_5m="FRESH",
                    last_1m_at="2026-12-19T09:20:00+05:30",
                    last_5m_at="2026-12-19T09:20:00+05:30",
                    last_close="25850.00",
                    bias="BULLISH",
                    strength="0.72",
                    trend="UPTREND",
                    momentum="POSITIVE",
                    momentum_pct="0.19",
                    volatility_pct="0.15",
                    support="25790.00",
                    resistance="25860.00",
                    vwap="UNAVAILABLE",
                    sentiment="BULLISH_TECH",
                    strategy_assessment="SETUP_BULLISH",
                    candidate_status="QUALIFIED",
                    rejection_reason="NONE",
                    warnings=(),
                    quality="OK",
                    history=(),
                )
                d1 = TradeDecisionView(
                    decision_id="D1",
                    evaluated_at="2026-12-19T09:20:15+05:30",
                    candle_timestamp_1m="2026-12-19T09:20:00+05:30",
                    candle_timestamp_5m="2026-12-19T09:20:00+05:30",
                    market_bias="BULLISH",
                    regime="UPTREND",
                    setup_classification="SETUP_BULLISH",
                    confirmation_status="CONFIRMED",
                    passed_conditions=("fresh",),
                    failed_conditions=(),
                    invalidation_conditions=(),
                    risk_status="APPROVED",
                    risk_summary="OK",
                    final_decision="QUALIFIED",
                    explanation="Bullish index setup",
                    executable_options_ready=False,
                )
                d2 = TradeDecisionView(
                    decision_id="D2",
                    evaluated_at="2026-12-19T09:15:15+05:30",
                    candle_timestamp_1m="2026-12-19T09:15:00+05:30",
                    candle_timestamp_5m="2026-12-19T09:15:00+05:30",
                    market_bias="NEUTRAL",
                    regime="RANGE",
                    setup_classification="STALE_NEUTRAL",
                    confirmation_status="FAILED",
                    passed_conditions=(),
                    failed_conditions=("5m_candle_freshness=STALE",),
                    invalidation_conditions=(),
                    risk_status="APPROVED",
                    risk_summary="OK",
                    final_decision="REJECTED",
                    explanation="Stale bar",
                    executable_options_ready=False,
                )
                from dataclasses import replace

                dash_open = replace(dash, market_session_status="OPEN", market_data_connection="CONNECTED")
                mi.render(dash_open, intel=intel, decision=TradeDecisionSnapshot(current=d1, history=(d1, d2)))
                self.assertEqual(mi.overview_matrix._cells["Data Freshness"].text(), "LIVE")

                dash_closed = replace(dash, market_session_status="WEEKEND (CLOSED)", market_data_connection="DISCONNECTED")
                mi.render(dash_closed, intel=intel, decision=TradeDecisionSnapshot(current=d1, history=(d1, d2)))
                self.assertEqual(mi.overview_matrix._cells["Data Freshness"].text(), "HISTORICAL")

                # Zone A: Session change from genuine 09:15 open (25850 - 25800 = +50.00)
                self.assertEqual(mi.overview_matrix._cells["Session Chg (pts)"].text(), "+50.00")
                self.assertEqual(mi.overview_matrix._cells["Session Chg (%)"].text(), "+0.19%")

                # Zone B: 1m/5m switch, Fit, Volume unavailable, backfill
                mi.btn_1m.click()
                self.assertEqual(mi._timeframe, "1m")
                mi.btn_5m.click()
                self.assertEqual(mi._timeframe, "5m")
                mi.btn_fit_chart.click()
                self.assertIn("VOLUME: UNAVAILABLE", mi.lbl_chart_status.text())
                mi._handle_backfill("2026-12-18T15:20:00+05:30")
                self.assertEqual(backfill_calls, ["2026-12-18T15:20:00+05:30"])

                # Zone C & D: Regime, support/resistance & session levels
                self.assertEqual(mi.mkt_matrix._cells["Market Regime"].text(), "UPTREND")
                self.assertEqual(mi.levels_matrix._cells["Cur Sess High / Low"].text(), "25860.00 / 25790.00")
                self.assertEqual(mi.levels_matrix._cells["Prev Sess High / Low"].text(), "25720.00 / 25680.00")

                # Zone E: News sentiment unavailable & history filters
                self.assertIn("UNAVAILABLE", mi.strat_matrix._cells["News Sentiment"].text())
                self.assertEqual(mi.history_table.rowCount(), 2)
                mi.hist_status_filter.setCurrentText("REJECTED")
                self.assertEqual(mi.history_table.rowCount(), 1)
                mi.hist_status_filter.setCurrentText("All Decisions")
                mi.hist_search.setText("Bullish")
                self.assertEqual(mi.history_table.rowCount(), 1)
                mi.hist_search.clear()

                # Zone F: Data quality
                self.assertIn("VWAP", mi.quality_matrix._cells["Missing Indicators"].text())

                # Missing session open bar -> UNAVAILABLE session change
                no_open = mi._compute_session_metrics(
                    CompletedBarsSnapshot(
                        symbol="NIFTY",
                        timeframe="5m",
                        bars=(CompletedBarItem("2026-12-19T10:00:00+05:30", 25810.0, 25820.0, 25800.0, 25815.0, 0, "TEST", "5m"),),
                        source="TEST",
                        bar_source="TEST",
                        last_bar_at="2026-12-19T10:00:00+05:30",
                        age_seconds=10.0,
                        freshness="FRESH",
                    ),
                    "25815.00",
                )
                self.assertEqual(no_open["chg_pts"], "UNAVAILABLE")

                # Navigation
                mi.btn_open_strategies.click()
                self.assertEqual(win._active_section, "Strategies")
            finally:
                win.close()

    def test_16_page09_operations_command_centre_topology_bursts_and_redaction(self) -> None:
        _qt_app()
        from dataclasses import replace

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "journal.db"
            boundary = LocalDeskEngineBoundary(journal_path=jpath, project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=root / "prefs.json",
                project_root=root,
            )
            try:
                win.select_section("System & Monitoring")
                sm = win.sys_mon_screen

                # 8 ribbon services & 5 diagnostic tabs
                self.assertEqual(len(sm._ribbon_buttons), 8)
                self.assertEqual(sm.diag_tabs.count(), 5)

                # Build snapshot with repeated CRITICAL Kite events, secret, closed market + stopped collector, DB error
                base = boundary.read_dashboard()
                evs = (
                    SystemEventItem(
                        timestamp="2026-12-19T12:30:10+05:30",
                        source="nifty_monitoring",
                        event_type="SESSION_EXPIRED",
                        severity="CRITICAL",
                        message="Kite session expired or invalid access_token=SECRET123",
                    ),
                    SystemEventItem(
                        timestamp="2026-12-19T12:30:04+05:30",
                        source="nifty_monitoring",
                        event_type="SESSION_EXPIRED",
                        severity="CRITICAL",
                        message="Kite session expired or invalid access_token=SECRET123",
                    ),
                    SystemEventItem(
                        timestamp="2026-12-19T12:29:58+05:30",
                        source="nifty_monitoring",
                        event_type="SESSION_EXPIRED",
                        severity="CRITICAL",
                        message="Kite session expired or invalid access_token=SECRET123",
                    ),
                    SystemEventItem(
                        timestamp="2026-12-19T12:29:00+05:30",
                        source="db_check",
                        event_type="DB_ERR",
                        severity="WARNING",
                        message="Postgres check failed token=XYZ999",
                    ),
                )
                snap = replace(
                    base,
                    market_session_status="WEEKEND (CLOSED)",
                    collector_process_state="STOPPED",
                    persistence_health_state="ERROR",
                    last_persistence_error="connection refused",
                    trading_engine_status="DISCONNECTED (timeout)",
                    recent_events=evs,
                )
                sm.render(snap)

                # Ribbon & topology classification
                self.assertEqual(sm._nodes["Collector"]["reason"], "Market closed (expected)")
                self.assertEqual(sm._nodes["Engine API"]["state"], "DISCONNECTED")
                self.assertEqual(sm._nodes["PostgreSQL"]["state"], "ERROR")

                # Node click / selection
                sm._select_service("Collector")
                self.assertIn("Node: Collector", sm.lbl_node_detail.text())

                # Burst grouping + secret redaction + CRITICAL preservation
                self.assertTrue(sm.chk_group_bursts.isChecked())
                self.assertEqual(sm.ev_table.rowCount(), 2)  # 1 grouped burst (x3) + 1 warning
                self.assertEqual(sm.ev_table.item(0, 4).text(), "x3")
                self.assertNotIn("SECRET123", sm.ev_table.item(0, 3).text())
                self.assertIn("[REDACTED]", sm.ev_table.item(0, 3).text())

                # Select burst row -> event inspector guidance
                sm.ev_table.selectRow(0)
                self.assertIn("Count: 3", sm.lbl_event_detail.text())
                self.assertIn("manual owner renewal required", sm.lbl_event_detail.text())

                # Ungroup -> 4 raw rows
                sm.chk_group_bursts.setChecked(False)
                self.assertEqual(sm.ev_table.rowCount(), 4)
                sm.chk_group_bursts.setChecked(True)

                # Refresh all & refresh error handling
                sm.btn_refresh_all.click()
                self.assertIn("refreshed", sm.lbl_ops_feedback.text().lower())
                orig_refresh = sm._on_refresh
                sm._on_refresh = lambda: (_ for _ in ()).throw(RuntimeError("api_secret=TOPSECRET"))
                sm.btn_refresh_selected.click()
                self.assertNotIn("TOPSECRET", sm.lbl_ops_feedback.text())
                self.assertIn("[REDACTED]", sm.lbl_ops_feedback.text())
                sm._on_refresh = orig_refresh

                # Strictly observational: no process-control buttons
                from PySide6.QtWidgets import QPushButton

                btn_texts = " ".join(b.text().lower() for b in sm.findChildren(QPushButton))
                for forbidden in ("restart", "kill", "stop collector", "start collector", "renew kite"):
                    self.assertNotIn(forbidden, btn_texts)
            finally:
                win.close()

    def test_17_page10_settings_studio_categories_preview_and_lifecycle(self) -> None:
        _qt_app()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jpath = root / "journal.db"
            pref_path = root / "ui_preferences.json"
            boundary = LocalDeskEngineBoundary(journal_path=jpath, project_root=root)
            win = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=pref_path,
                project_root=root,
            )
            try:
                win.select_section("Settings")
                st = win.settings_screen

                # 9 categories & category switching
                self.assertEqual(st.nav_list.count(), 9)
                st.nav_list.setCurrentRow(3)  # Workspace Behaviour
                self.assertEqual(st.canvas_stack.currentIndex(), 3)
                self.assertIn("Workspace Behaviour", st.lbl_preview_hdr.text())

                # Preview isolation & unsaved detection
                orig_timer = win._timer.interval()
                st.refresh_edit.setText("4000")
                st.density_combo.setCurrentText("Comfortable")
                self.assertEqual(st.lbl_pref_state.text(), "UNSAVED CHANGES")
                self.assertEqual(win._timer.interval(), orig_timer)
                self.assertIn("4000 ms", st.lbl_preview_sample.text())

                # Cancel restores committed state
                st.btn_cancel_prefs.click()
                self.assertEqual(st.lbl_pref_state.text(), "SAVED")
                self.assertEqual(st.refresh_edit.text(), str(orig_timer))
                self.assertEqual(st.density_combo.currentText(), "Compact")

                # Invalid value rejected
                st.refresh_edit.setText("500")
                self.assertEqual(st.lbl_pref_state.text(), "INVALID VALUE")
                st.btn_save_prefs.click()
                self.assertIn("[INVALID]", st.lbl_prefs_feedback.text())
                self.assertEqual(win._timer.interval(), orig_timer)

                # Valid edits -> Apply & Save -> persisted across restart
                st.refresh_edit.setText("4000")
                st.density_combo.setCurrentText("Comfortable")
                st.tf_combo.setCurrentText("1m")
                st.prec_combo.setCurrentText("4")
                st.chk_notify_info.setChecked(True)
                st.btn_save_prefs.click()
                self.assertEqual(st.lbl_pref_state.text(), "SAVED")
                self.assertEqual(win._timer.interval(), 4000)
                self.assertTrue(pref_path.exists())

                # Reset defaults prompt (declined vs confirmed)
                st._reset_defaults_prompt(confirmed=False)
                self.assertEqual(st.density_combo.currentText(), "Comfortable")
                st._reset_defaults_prompt(confirmed=True)
                self.assertEqual(st.density_combo.currentText(), "Compact")
                self.assertEqual(st.lbl_pref_state.text(), "UNSAVED CHANGES")
                st.btn_cancel_prefs.click()

                # Startup & Launch copy + Environment & Diagnostics missing config file
                st.nav_list.setCurrentRow(6)
                st.btn_copy_launch.click()
                self.assertIn("[COPIED]", st.lbl_prefs_feedback.text())
                st.nav_list.setCurrentRow(7)
                st.btn_refresh_diag.click()
                self.assertEqual(st.env_matrix._cells["Risk Config File"].text(), "MISSING")
            finally:
                win.close()

            # Restart reload verification
            win2 = QorvexMainWindow(
                boundary=boundary,
                journal_path=jpath,
                preferences_path=pref_path,
                project_root=root,
            )
            try:
                st2 = win2.settings_screen
                self.assertEqual(win2._timer.interval(), 4000)
                self.assertEqual(st2.density_combo.currentText(), "Comfortable")
                self.assertEqual(st2.tf_combo.currentText(), "1m")
                self.assertEqual(st2.prec_combo.currentText(), "4")
                self.assertTrue(st2.chk_notify_info.isChecked())
            finally:
                win2.close()


if __name__ == "__main__":
    unittest.main()
