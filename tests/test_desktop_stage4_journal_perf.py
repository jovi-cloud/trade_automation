"""Focused tests for Phase 6 Stage 4: Composition, Positions & Orders, Journal, and Performance.

Offline only: uses temporary SQLite journals, BrokerOrderLedger, and test doubles.
No Kite connection, no PostgreSQL connection, no broker orders.
"""

from __future__ import annotations

import gc
import json
import tempfile
import tkinter as tk
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desktop_app.app import NiftyDesktopApp
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.composition import compose_desktop_boundary
from src.desktop_app.models import DATA_SOURCE_READ_ONLY, DATA_SOURCE_UNAVAILABLE
from src.execution.authorisation import OrderAuthorisation
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.ledger import BrokerOrderLedger
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from tests import isolation

IST = ZoneInfo("Asia/Kolkata")


def setUpModule() -> None:
    isolation.install()


def _seed_journal(journal_path: Path) -> None:
    repo = SqliteOptionsPaperRepository(journal_path)
    try:
        repo.put_candidate(
            "TRC-1",
            {
                "trace_id": "TRC-1",
                "status": "ADMITTED",
                "reason_code": "OK",
                "reason_detail": "VWAP breakout",
                "selected_symbol": "NIFTY26DEC25600CE",
            },
        )
        repo.put_trade(
            "TRD-1",
            {
                "trade_id": "TRD-1",
                "session_id": "SESS-1",
                "trace_id": "TRC-1",
                "symbol": "NIFTY26DEC25600CE",
                "option_type": "CE",
                "status": "CLOSED",
                "quantity": 75,
                "entry_premium": "100.00",
                "exit_premium": "120.00",
                "entry_time": "2099-03-02T10:00:00+05:30",
                "exit_time": "2099-03-02T10:25:00+05:30",
                "gross_pnl": "1500.00",
                "transaction_costs": "10.00",
                "slippage_costs": "5.00",
                "costs": "15.00",
                "net_pnl": "1485.00",
                "exit_reason": "TARGET_HIT",
            },
        )
        repo.put_trade(
            "TRD-2",
            {
                "trade_id": "TRD-2",
                "session_id": "SESS-1",
                "trace_id": "TRC-1",
                "symbol": "NIFTY26DEC25600PE",
                "option_type": "PE",
                "status": "CLOSED",
                "quantity": 75,
                "entry_premium": "110.00",
                "exit_premium": "100.00",
                "entry_time": "2099-03-02T11:00:00+05:30",
                "exit_time": "2099-03-02T11:15:00+05:30",
                "gross_pnl": "-750.00",
                "transaction_costs": "10.00",
                "slippage_costs": "5.00",
                "costs": "15.00",
                "net_pnl": "-765.00",
                "exit_reason": "STOP_LOSS",
            },
        )
        repo.append_event(
            "EV-1",
            {
                "trade_id": "TRD-1",
                "event_type": "PAPER_ENTRY",
                "timestamp": "2099-03-02T10:00:00+05:30",
            },
        )
        repo.append_event(
            "EV-2",
            {
                "trade_id": "TRD-1",
                "event_type": "PAPER_EXIT",
                "timestamp": "2099-03-02T10:25:00+05:30",
            },
        )
    finally:
        repo.close()


class Stage4CompositionTests(unittest.TestCase):
    def test_composition_attaches_live_paper_app_without_autostart(self) -> None:
        comp, _root = isolation.isolated_desktop_composition(self)
        self.assertTrue(comp.paper_attached)
        self.assertIsNone(comp.composition_error)
        ws = comp.boundary.read_paper_workspace()
        self.assertTrue(ws.paper_available)
        self.assertEqual(ws.session_state, "IDLE")

    def test_composition_surfaces_missing_launch_paths_visibly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            comp = compose_desktop_boundary(
                project_root=Path(tmp),
                paths_file=Path(tmp) / "missing.json",
                allow_in_process_fallback=True,
            )
            self.assertFalse(comp.paper_attached)
            self.assertIsNotNone(comp.composition_error)
            self.assertIn("launch_paths_missing", comp.composition_error or "")


class Stage4PositionsOrdersJournalPerformanceTests(unittest.TestCase):
    def test_positions_orders_journal_and_performance_from_sqlite_and_ledger(self) -> None:
        now = datetime(2099, 3, 2, 12, 0, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            journal = root / "paper.sqlite"
            ledger_path = root / "orders.sqlite"
            _seed_journal(journal)

            ledger = BrokerOrderLedger(ledger_path)
            try:
                auth = OrderAuthorisation(
                    authorisation_id="AUTH-1",
                    client_order_id="CID-1",
                    intent_type="ENTRY",
                    contract_id="NIFTY26DEC25600CE",
                    exchange="NFO",
                    tradingsymbol="NIFTY26DEC25600CE",
                    instrument_token=None,
                    side="BUY",
                    lots=1,
                    quantity=75,
                    product="MIS",
                    order_type="LIMIT",
                    limit_price=Decimal("100.00"),
                    max_premium=Decimal("105.00"),
                    min_premium=None,
                    risk_snapshot={"per_trade_risk": "100"},
                    sizing_reason_code="OK",
                    candidate_id="CAND-1",
                    trace_id="TRC-1",
                    created_at=now,
                    expires_at=now,
                    fingerprint="fp-test-1",
                )
                ledger.record_authorised(auth)
            finally:
                ledger.close()

            boundary = LocalDeskEngineBoundary(
                project_root=root,
                now_fn=lambda: now,
                journal_path=journal,
                order_ledger_path=ledger_path,
            )

            pos_ord = boundary.read_positions_orders()
            self.assertEqual(len(pos_ord.orders), 1)
            self.assertEqual(pos_ord.orders[0].order_id, "CID-1")
            self.assertEqual(pos_ord.orders[0].data_source, "EXECUTION_LEDGER")

            j_snap = boundary.read_trade_journal()
            self.assertEqual(j_snap.data_source, DATA_SOURCE_READ_ONLY)
            self.assertEqual(len(j_snap.trades), 2)
            t1 = j_snap.trades[0]
            self.assertEqual(t1.setup_rationale, "VWAP breakout")
            self.assertEqual(t1.charges, "10.00")
            self.assertEqual(t1.slippage, "5.00")
            self.assertEqual(t1.outcome, "WIN")
            self.assertEqual(len(t1.events), 2)

            perf = boundary.read_performance()
            self.assertEqual(perf.data_source, DATA_SOURCE_READ_ONLY)
            self.assertEqual(perf.mode, "PAPER")
            self.assertEqual(perf.closed_trades, 2)
            self.assertEqual(perf.winning_trades, 1)
            self.assertEqual(perf.losing_trades, 1)
            self.assertEqual(perf.win_rate, "50.00%")
            self.assertEqual(perf.total_gross_pnl, "750.00")
            self.assertEqual(perf.total_charges, "30.00")
            self.assertEqual(perf.total_net_pnl, "720.00")
            self.assertEqual(perf.max_drawdown, "765.00")

    def test_empty_and_missing_journal_fail_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            boundary = LocalDeskEngineBoundary(
                project_root=root,
                journal_path=root / "nonexistent.sqlite",
            )
            j_snap = boundary.read_trade_journal()
            self.assertEqual(j_snap.data_source, DATA_SOURCE_UNAVAILABLE)
            self.assertIsNotNone(j_snap.error)

            p_snap = boundary.read_performance()
            self.assertEqual(p_snap.data_source, DATA_SOURCE_UNAVAILABLE)
            self.assertEqual(p_snap.win_rate, "NOT AVAILABLE")

            # Empty valid journal
            empty_db = root / "empty.sqlite"
            repo = SqliteOptionsPaperRepository(empty_db)
            repo.close()
            boundary_empty = LocalDeskEngineBoundary(project_root=root, journal_path=empty_db)
            perf_empty = boundary_empty.read_performance()
            self.assertEqual(perf_empty.closed_trades, 0)
            self.assertEqual(perf_empty.win_rate, "NOT AVAILABLE")


class Stage4UiViewsTests(unittest.TestCase):
    def test_views_render_filter_inspect_and_preserve_gates(self) -> None:
        now = datetime(2099, 3, 2, 12, 0, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            journal = root / "paper.sqlite"
            _seed_journal(journal)
            boundary = LocalDeskEngineBoundary(
                project_root=root,
                now_fn=lambda: now,
                journal_path=journal,
            )
            tk_root = tk.Tk()
            tk_root.withdraw()
            app = NiftyDesktopApp(
                boundary=boundary,
                preferences_path=root / "ui_prefs.json",
                root=tk_root,
            )
            try:
                app.select_section("Positions & Orders")
                self.assertEqual(
                    len(app._positions_orders_view._ord_tree.get_children()), 4
                )
                app.select_section("Trade Journal")
                self.assertEqual(
                    len(app._trade_journal_view._tree.get_children()), 2
                )
                app._trade_journal_view._tree.selection_set("TRD-1")
                app._trade_journal_view._show_selected()
                self.assertIn(
                    "VWAP breakout",
                    app._trade_journal_view._detail_lbl.cget("text"),
                )
                app.select_section("Performance")
                self.assertEqual(
                    len(app._performance_view._tree.get_children()), 12
                )
                tk_root.update_idletasks()
            finally:
                app.close()
                tk_root.destroy()
                del app, tk_root
                gc.collect()

            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
