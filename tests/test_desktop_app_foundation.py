"""Focused tests for Phase 6 Stage 1: Windows Desktop Application Foundation.

Offline only: no Kite connections, no PostgreSQL connections, no broker orders.
"""

from __future__ import annotations

import json
import tempfile
import tkinter as tk
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desktop_app.app import NiftyDesktopApp
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.models import (
    DATA_SOURCE_MOCK,
    DATA_SOURCE_READ_ONLY,
    DATA_SOURCE_UNAVAILABLE,
    NAV_SECTIONS,
    DeskCommand,
)
from src.desktop_app.preferences import UiPreferences, load_ui_preferences, save_ui_preferences
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled

IST = ZoneInfo("Asia/Kolkata")


class DesktopBoundaryTests(unittest.TestCase):
    def test_dashboard_snapshot_distinguishes_mock_and_readonly_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            boundary = LocalDeskEngineBoundary(
                project_root=root,
                now_fn=lambda: datetime(2099, 3, 2, 10, 0, 0, tzinfo=IST),
            )
            snap = boundary.read_dashboard()
            self.assertEqual(snap.market_data_source, DATA_SOURCE_UNAVAILABLE)
            self.assertEqual(snap.positions_source, DATA_SOURCE_MOCK)
            self.assertEqual(snap.pnl_source, DATA_SOURCE_UNAVAILABLE)
            self.assertEqual(snap.broker_status_source, DATA_SOURCE_READ_ONLY)
            self.assertEqual(snap.trading_mode, "PAPER")
            self.assertFalse(snap.real_execution_available)
            self.assertFalse(snap.order_mutation_enabled)
            self.assertTrue(snap.engine_lifecycle_independent)

    def test_reads_owner_approved_risk_config_readonly(self) -> None:
        boundary = LocalDeskEngineBoundary()
        cfg = boundary.read_risk_config()
        self.assertTrue(cfg.loaded)
        self.assertTrue(cfg.owner_approved)
        self.assertEqual(cfg.data_source, DATA_SOURCE_READ_ONLY)
        self.assertEqual(str(cfg.settings.get("per_trade_risk")), "100")

        res = boundary.send_command(
            DeskCommand(action="validate_risk_draft", payload=cfg.raw_payload)
        )
        self.assertTrue(res.accepted)
        self.assertEqual(res.status, "VALIDATED_NOT_SAVED")

    def test_refuses_order_mutation_and_real_execution_commands(self) -> None:
        boundary = LocalDeskEngineBoundary()
        for action in ("place_order", "modify_order", "cancel_order", "enable_real_execution"):
            res = boundary.send_command(DeskCommand(action=action))
            self.assertFalse(res.accepted)
            self.assertEqual(res.status, "REFUSED")

    def test_closing_ui_does_not_remove_independent_engine_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock_path = root / "logs" / "nifty_collector_supervisor.lock"
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path.write_text(json.dumps({"pid": 99999}), encoding="utf-8")

            boundary = LocalDeskEngineBoundary(project_root=root)
            boundary.notify_ui_closing()
            self.assertTrue(lock_path.exists())


class DesktopPreferencesTests(unittest.TestCase):
    def test_preferences_round_trip_and_invalid_section_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pref_path = Path(tmp) / "ui_prefs.json"
            prefs = UiPreferences(
                window_geometry="1400x900+10+10",
                last_section="Risk & Configuration",
                refresh_interval_ms=3000,
            )
            save_ui_preferences(prefs, pref_path)
            loaded = load_ui_preferences(pref_path)
            self.assertEqual(loaded, prefs)

            pref_path.write_text(
                json.dumps({"last_section": "NonExistentSection"}), encoding="utf-8"
            )
            fallback = load_ui_preferences(pref_path)
            self.assertEqual(fallback.last_section, "Dashboard")


class DesktopShellWindowTests(unittest.TestCase):
    def test_window_launches_navigates_renders_and_closes_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root_dir = Path(tmp)
            pref_path = root_dir / "ui_prefs.json"
            lock_path = root_dir / "logs" / "nifty_collector_supervisor.lock"
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path.write_text(json.dumps({"pid": 12345}), encoding="utf-8")

            boundary = LocalDeskEngineBoundary(
                project_root=root_dir,
                now_fn=lambda: datetime(2099, 3, 2, 10, 15, 0, tzinfo=IST),
            )
            tk_root = tk.Tk()
            tk_root.withdraw()
            app = NiftyDesktopApp(
                boundary=boundary,
                preferences_path=pref_path,
                root=tk_root,
            )
            try:
                self.assertEqual(tk_root.title(), "QORVEX — Autonomous Trading System")
                for section in NAV_SECTIONS:
                    app.select_section(section)
                    self.assertEqual(app.active_section, section)
                tk_root.update_idletasks()
            finally:
                app.close()
                tk_root.destroy()
                del app, tk_root
                import gc
                gc.collect()

            # Preferences saved and external engine lock untouched on UI close.
            self.assertTrue(pref_path.exists())
            self.assertTrue(lock_path.exists())
            self.assertEqual(load_ui_preferences(pref_path).last_section, NAV_SECTIONS[-1])


class DesktopSafetyGatesTests(unittest.TestCase):
    def test_execution_gates_remain_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
