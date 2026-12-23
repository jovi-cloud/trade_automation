"""Focused tests for Phase 6 Stage 3: Functional PAPER Trading Workspace.

Offline only: uses a deterministic in-memory fake LivePaperApplication matching
src/desk_ops/live_paper_app.py's snapshot() and control contract.
No Kite connection, no PostgreSQL connection, no broker orders.
"""

from __future__ import annotations

import gc
import tempfile
import tkinter as tk
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desktop_app.app import NiftyDesktopApp
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.models import (
    DATA_SOURCE_LIVE,
    DATA_SOURCE_UNAVAILABLE,
    DeskCommand,
)
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled

IST = ZoneInfo("Asia/Kolkata")


class _StubPaperApplication:
    """In-memory double matching LivePaperApplication's public contract."""

    def __init__(self) -> None:
        self.state = "IDLE"
        self.reason: str | None = None
        self.calls: list[str] = []
        self.raise_on_snapshot = False
        self.has_position = True

    def start(self) -> dict:
        self.calls.append("start")
        self.state = "RUNNING"
        self.reason = None
        return {"app_state": self.state}

    def pause(self) -> dict:
        self.calls.append("pause")
        if self.state != "RUNNING":
            raise ValueError("pause_refused: runtime not running")
        self.state = "PAUSED"
        return {"app_state": self.state}

    def resume(self) -> dict:
        self.calls.append("resume")
        if self.state != "PAUSED":
            raise ValueError("resume_refused: runtime not paused")
        self.state = "RUNNING"
        return {"app_state": self.state}

    def stop(self) -> dict:
        self.calls.append("stop")
        self.state = "STOPPED"
        return {"app_state": self.state}

    def snapshot(self) -> dict:
        if self.raise_on_snapshot:
            raise RuntimeError("paper snapshot unavailable")
        open_pos = (
            {
                "trade_id": "TRD-001",
                "symbol": "NIFTY26DEC25600CE",
                "option_type": "CE",
                "quantity": 75,
                "lots": 1,
                "entry_premium": "120.00",
                "current_premium": "132.50",
                "stop_premium": "105.00",
                "target_premium": "150.00",
                "entry_time": "2099-03-02T10:05:00+05:30",
                "unrealised_pnl": "937.50",
            }
            if self.has_position
            else None
        )
        return {
            "app_state": self.state,
            "reason": self.reason,
            "execution_mode": "PAPER",
            "broker_execution": "disabled",
            "orders_placed": 0,
            "controller_state": "RUNNING" if self.state == "RUNNING" else "IDLE",
            "runtime_state": "TRADING" if self.state == "RUNNING" else "STOPPED",
            "admits_allowed": self.state == "RUNNING",
            "underlying": {
                "state": "HEALTHY",
                "detail": "fresh",
                "last_close": "25640.50",
                "last_bar_at": "2099-03-02T10:15:00+05:30",
                "source": "kite_live",
            },
            "options_market": {"allowed": True, "reason_code": "OK"},
            "lifecycle": {
                "phase": "OPEN" if self.has_position else "FLAT",
                "open_trade_id": "TRD-001" if self.has_position else None,
                "open_symbol": "NIFTY26DEC25600CE" if self.has_position else None,
                "last_trace_status": "ADMITTED",
                "last_trace_reason": "OK",
            },
            "trade_signal": {
                "status": "ADMITTED",
                "reason_code": "OK",
                "reason_detail": "Bullish breakout above VWAP",
                "selected_symbol": "NIFTY26DEC25600CE",
                "bias": "BULLISH",
                "evaluated_at": "2099-03-02T10:05:00+05:30",
            },
            "candidates": [
                {
                    "trace_id": "TRC-101",
                    "status": "ADMITTED",
                    "reason_code": "OK",
                    "selected_symbol": "NIFTY26DEC25600CE",
                    "bias": "BULLISH",
                    "sizing_reason": "1 lot within Rs 100 risk",
                },
                {
                    "trace_id": "TRC-100",
                    "status": "REJECTED",
                    "reason_code": "SPREAD_TOO_WIDE",
                    "selected_symbol": "NIFTY26DEC25700CE",
                    "bias": "BULLISH",
                    "sizing_reason": "spread 3.1% > max 2%",
                },
            ],
            "open_position": open_pos,
            "pnl": {
                "realised": "450.00",
                "unrealised": "937.50" if self.has_position else "0.00",
                "trades_today": 2,
            },
            "risk_confirmation": {"confirmed": True},
            "active_risk_profile_id": "owner-paper-v1",
            "activity": ["Admitted TRD-001 NIFTY26DEC25600CE"],
        }


class Stage3PaperBoundaryTests(unittest.TestCase):
    def test_paper_workspace_mapping_and_dashboard_enrichment(self) -> None:
        now = datetime(2099, 3, 2, 10, 15, 5, tzinfo=IST)
        paper = _StubPaperApplication()
        paper.start()
        boundary = LocalDeskEngineBoundary(now_fn=lambda: now, paper_app=paper)

        ws = boundary.read_paper_workspace()
        self.assertTrue(ws.paper_available)
        self.assertEqual(ws.data_source, DATA_SOURCE_LIVE)
        self.assertEqual(ws.nifty_spot, "25640.50")
        self.assertEqual(ws.sentiment_bias, "BULLISH")
        self.assertEqual(ws.candidate_symbol, "NIFTY26DEC25600CE")
        self.assertEqual(ws.risk_decision, "ADMITTED")
        self.assertEqual(ws.per_trade_risk, "100")
        self.assertEqual(ws.trades_today, 2)
        self.assertEqual(ws.realised_pnl, "450.00")
        self.assertEqual(ws.unrealised_pnl, "937.50")
        self.assertIsNotNone(ws.open_position)
        self.assertEqual(len(ws.candidates), 2)

        dash = boundary.read_dashboard()
        self.assertEqual(dash.todays_trade_count, 2)
        self.assertEqual(dash.todays_pnl, "450.00")
        self.assertEqual(dash.open_positions[0].symbol, "NIFTY26DEC25600CE")

    def test_session_controls_and_refusals(self) -> None:
        paper = _StubPaperApplication()
        boundary = LocalDeskEngineBoundary(paper_app=paper)

        # Pause before start is refused by engine
        res_bad_pause = boundary.send_command(DeskCommand(action="paper_pause"))
        self.assertFalse(res_bad_pause.accepted)
        self.assertEqual(res_bad_pause.status, "REFUSED")

        # Start -> Pause -> Resume -> Stop
        self.assertTrue(boundary.send_command(DeskCommand(action="paper_start")).accepted)
        self.assertEqual(paper.state, "RUNNING")
        self.assertTrue(boundary.send_command(DeskCommand(action="paper_pause")).accepted)
        self.assertEqual(paper.state, "PAUSED")
        self.assertTrue(boundary.send_command(DeskCommand(action="paper_resume")).accepted)
        self.assertEqual(paper.state, "RUNNING")
        self.assertTrue(boundary.send_command(DeskCommand(action="paper_stop")).accepted)
        self.assertEqual(paper.state, "STOPPED")

        # Order mutation still refused
        self.assertEqual(
            boundary.send_command(DeskCommand(action="place_order")).status, "REFUSED"
        )

    def test_engine_unavailable_snapshot_error_and_interruption(self) -> None:
        boundary_none = LocalDeskEngineBoundary()
        ws_none = boundary_none.read_paper_workspace()
        self.assertFalse(ws_none.paper_available)
        self.assertEqual(ws_none.data_source, DATA_SOURCE_UNAVAILABLE)
        self.assertEqual(ws_none.session_state, "UNATTACHED")
        res = boundary_none.send_command(DeskCommand(action="paper_start"))
        self.assertFalse(res.accepted)
        self.assertEqual(res.status, "ENGINE_UNAVAILABLE")

        paper = _StubPaperApplication()
        boundary = LocalDeskEngineBoundary(paper_app=paper)
        paper.raise_on_snapshot = True
        ws_err = boundary.read_paper_workspace()
        self.assertFalse(ws_err.paper_available)
        self.assertEqual(ws_err.session_state, "ERROR")
        self.assertIn("RuntimeError", ws_err.error or "")

        # Interruption and recovery
        paper.raise_on_snapshot = False
        paper.state = "STOPPED"
        paper.reason = "interrupted_by_feed_drop"
        ws_int = boundary.read_paper_workspace()
        self.assertEqual(ws_int.error, "interrupted_by_feed_drop")
        self.assertTrue(boundary.send_command(DeskCommand(action="paper_start")).accepted)
        self.assertEqual(paper.state, "RUNNING")


class Stage3UiWorkspaceTests(unittest.TestCase):
    def test_trading_workspace_renders_controls_and_preserves_paper_engine_on_close(self) -> None:
        now = datetime(2099, 3, 2, 10, 15, 5, tzinfo=IST)
        paper = _StubPaperApplication()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pref_path = root / "ui_prefs.json"
            boundary = LocalDeskEngineBoundary(
                project_root=root,
                now_fn=lambda: now,
                paper_app=paper,
            )
            tk_root = tk.Tk()
            tk_root.withdraw()
            app = NiftyDesktopApp(
                boundary=boundary,
                preferences_path=pref_path,
                root=tk_root,
            )
            try:
                app.select_section("Trading Workspace")
                app._trading_workspace_view._run_action("paper_start")
                tk_root.update_idletasks()
                self.assertEqual(paper.state, "RUNNING")
                self.assertEqual(
                    len(app._trading_workspace_view._cand_tree.get_children()), 2
                )
            finally:
                app.close()
                tk_root.destroy()
                del app, tk_root
                gc.collect()

            # Closing UI must NEVER stop the attached PAPER engine
            self.assertEqual(paper.state, "RUNNING")
            self.assertNotIn("stop", paper.calls)
            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
