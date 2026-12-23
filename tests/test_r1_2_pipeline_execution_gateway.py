"""R1.2: options pipeline wired through ExecutionGateway (optional route).

Default direct PAPER path must remain unchanged. No live Kite / order APIs.
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from src.execution.gateway import ExecutionGateway
from src.execution.integration import PipelineExecutionRoute
from src.execution.ledger import (
    STATE_FILLED,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_UNCERTAIN,
    BrokerOrderLedger,
)
from src.execution.mock_kite import MockBrokerEvent, MockKiteAdapter
from src.execution.paper_adapter import PaperExecutionAdapter
from src.operational_risk import option_sizing as sz
from src.options_engine import engine as eng
from src.options_engine import pipeline as pl
from src.options_paper.service import OptionsPaperService
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from tests.test_options_engine import BULL, NOW, SPOT, _bars, _contract, _quote
from tests.test_options_pipeline import (
    TEST_BOUNDS,
    TEST_COSTS,
    TEST_MAX_STOP_AGE,
    TEST_SETTINGS,
    _run,
    _stop,
)

DEFAULT_CE = _contract(22100, "CE")


def _chain():
    return [eng.ChainRow(DEFAULT_CE, _quote(DEFAULT_CE, "50.00", "50.10"))]


def _gateway_paper(tmp: Path, paper: OptionsPaperService) -> tuple[ExecutionGateway, BrokerOrderLedger]:
    ledger = BrokerOrderLedger(tmp / "orders.sqlite")
    adapter = PaperExecutionAdapter()
    return ExecutionGateway(ledger, adapter), ledger


def _gateway_mock(tmp: Path, script: list[MockBrokerEvent] | None = None) -> tuple[ExecutionGateway, BrokerOrderLedger, MockKiteAdapter]:
    order_ledger = BrokerOrderLedger(tmp / "orders.sqlite")
    mock = MockKiteAdapter(script)
    return ExecutionGateway(order_ledger, mock), order_ledger, mock


def _run_routed(ledger, route, **kwargs):
    chain = kwargs.pop("chain", None) or _chain()
    stop = kwargs.pop("stop", None) or _stop(chain[0].contract.symbol)
    return pl.run_workflow(
        bars=_bars(kwargs.pop("closes", BULL)),
        chain=chain,
        spot=SPOT,
        now=kwargs.pop("now", NOW),
        ledger=ledger,
        stop=stop,
        target=None,
        max_stop_age_seconds=kwargs.pop("max_stop_age", TEST_MAX_STOP_AGE),
        settings=kwargs.pop("settings", TEST_SETTINGS),
        bounds=kwargs.pop("bounds", TEST_BOUNDS),
        cost_per_lot=kwargs.pop("costs", TEST_COSTS),
        sentiment_regime=kwargs.pop("sentiment", None),
        risk_profile_id="r12-test",
        risk_profile_approved_at=NOW.isoformat(),
        execution_route=route,
    )


class DirectPaperUnchangedTests(unittest.TestCase):
    def test_01_default_direct_paper_still_admits(self):
        led = OptionsPaperService()
        t = _run(led)
        self.assertEqual(t.status, pl.STATUS_ADMITTED)
        self.assertIsNotNone(led.open)
        self.assertTrue(str(t.paper_trade_id).startswith("PAPER-"))


class GatewayPaperRouteTests(unittest.TestCase):
    def test_02_gateway_paper_admits_via_existing_service(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper_repo = SqliteOptionsPaperRepository(root / "paper.sqlite")
            paper = OptionsPaperService(paper_repo)
            gw, order_ledger = _gateway_paper(root, paper)
            route = PipelineExecutionRoute(gateway=gw)
            t = _run_routed(paper, route)
            self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
            self.assertIsNotNone(paper.open)
            self.assertEqual(t.paper_trade_id, paper.open.trade_id)
            self.assertIn("ExecutionGateway", t.reason_detail or "")
            # Mark path unchanged (not via gateway) — mark above stop keeps position open.
            paper.mark(Decimal("48"), NOW + timedelta(minutes=1))
            self.assertIsNotNone(paper.open)
            rec = order_ledger.get(f"ENTRY:{t.trace_id}")
            self.assertIsNotNone(rec)
            self.assertEqual(rec.state, STATE_FILLED)
            order_ledger.close()
            paper_repo.close()

    def test_03_duplicate_candidate_does_not_submit_twice(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()
            gw, order_ledger = _gateway_paper(root, paper)
            adapter: PaperExecutionAdapter = gw._adapter  # type: ignore[attr-defined]
            route = PipelineExecutionRoute(gateway=gw)
            t1 = _run_routed(paper, route)
            self.assertEqual(t1.status, pl.STATUS_ADMITTED)
            calls_after_first = len(adapter.submit_calls)
            t2 = _run_routed(paper, route)
            self.assertEqual(t2.status, pl.STATUS_DUPLICATE)
            # Early pipeline duplicate (paper.seen) — adapter not called again.
            self.assertEqual(len(adapter.submit_calls), calls_after_first)
            order_ledger.close()


class GatewayMockRouteTests(unittest.TestCase):
    def test_04_mock_filled_end_to_end_without_paper_position(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()
            # Quantity from sizing with lot_size=10; script fills full qty after first sizing.
            # Use a default ACK then we'll use FILLED with dynamic qty via on-the-fly script.
            mock = MockKiteAdapter()
            order_ledger = BrokerOrderLedger(root / "orders.sqlite")
            gw = ExecutionGateway(order_ledger, mock)
            route = PipelineExecutionRoute(gateway=gw)

            # Pre-size to know quantity for a proper FILLED event.
            from src.options_engine import engine as eng_mod

            selected_contract = DEFAULT_CE
            quote = _quote(selected_contract, "50.00", "50.10")
            decision = sz.size_option_trade(
                candidate_id="pre",
                contract=selected_contract,
                quote=quote,
                entry_premium=Decimal("50.05"),
                stop_premium=Decimal("45"),
                settings=TEST_SETTINGS,
                bounds=TEST_BOUNDS,
                cost_per_lot=TEST_COSTS,
                now=NOW,
                trades_today=0,
                open_positions=0,
                daily_realized_loss=Decimal("0"),
                open_exposure=Decimal("0"),
            )
            self.assertTrue(decision.approved)
            mock.queue(
                MockBrokerEvent(
                    STATE_FILLED,
                    broker_order_id="MOCK-FILL-1",
                    filled_qty=decision.quantity,
                    average_fill_price=Decimal("50.05"),
                )
            )
            t = _run_routed(paper, route)
            self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
            self.assertIsNone(paper.open)  # mock does not create PAPER trade
            self.assertIsNone(t.paper_trade_id)
            self.assertEqual(len(mock.submit_calls), 1)
            auth = mock.submit_calls[0]
            self.assertEqual(auth.contract_id, f"NFO:{DEFAULT_CE.symbol}")
            self.assertIn("risk_settings", auth.risk_snapshot)
            rec = order_ledger.get(auth.client_order_id)
            self.assertEqual(rec.state, STATE_FILLED)
            self.assertEqual(rec.filled_qty, decision.quantity)
            order_ledger.close()

    def test_05_invalid_sizing_never_reaches_adapter(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()
            gw, order_ledger, mock = _gateway_mock(root)
            route = PipelineExecutionRoute(gateway=gw)
            # One-lot risk exceeds per_trade_risk → sizing rejects before gateway.
            tight = sz.RiskSettings(
                per_trade_risk=Decimal("1"),
                daily_loss_ceiling=Decimal("3000"),
                max_trades_per_day=3,
                max_open_positions=1,
                max_exposure=Decimal("100000"),
                max_spread_pct=Decimal("2"),
                min_volume=100,
                max_quote_age_seconds=10,
                max_metadata_age_days=7,
            )
            t = _run_routed(paper, route, settings=tight)
            self.assertIn(t.status, (pl.STATUS_BLOCKED, pl.STATUS_REJECTED))
            self.assertEqual(len(mock.submit_calls), 0)
            self.assertIsNone(paper.open)
            order_ledger.close()

    def test_06_missing_risk_snapshot_refuses_gateway(self):
        """Gateway path with incomplete settings/bounds cannot invent a snapshot."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()
            gw, order_ledger, mock = _gateway_mock(
                root, [MockBrokerEvent(STATE_FILLED, broker_order_id="X", filled_qty=10, average_fill_price=Decimal("1"))]
            )
            route = PipelineExecutionRoute(gateway=gw)
            t = pl.run_workflow(
                bars=_bars(BULL),
                chain=_chain(),
                spot=SPOT,
                now=NOW,
                ledger=paper,
                stop=_stop(DEFAULT_CE.symbol),
                target=None,
                max_stop_age_seconds=TEST_MAX_STOP_AGE,
                settings=None,
                bounds=None,
                cost_per_lot=None,
                execution_route=route,
            )
            # Without settings, size_selected blocks before gateway; adapter unused.
            self.assertNotEqual(t.status, pl.STATUS_ADMITTED)
            self.assertEqual(len(mock.submit_calls), 0)
            order_ledger.close()

    def test_07_mock_rejection_creates_no_position(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()
            gw, order_ledger, mock = _gateway_mock(
                root, [MockBrokerEvent(STATE_REJECTED, detail="broker_reject")]
            )
            route = PipelineExecutionRoute(gateway=gw)
            t = _run_routed(paper, route)
            self.assertEqual(t.status, pl.STATUS_BLOCKED)
            self.assertIsNone(paper.open)
            self.assertEqual(paper.trade_count, 0)
            self.assertEqual(len(mock.submit_calls), 1)
            order_ledger.close()

    def test_08_mock_partial_records_filled_qty_only(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()
            # Force known quantity via same fixtures as size_option_trade above.
            decision = sz.size_option_trade(
                candidate_id="pre",
                contract=DEFAULT_CE,
                quote=_quote(DEFAULT_CE, "50.00", "50.10"),
                entry_premium=Decimal("50.05"),
                stop_premium=Decimal("45"),
                settings=TEST_SETTINGS,
                bounds=TEST_BOUNDS,
                cost_per_lot=TEST_COSTS,
                now=NOW,
                trades_today=0,
                open_positions=0,
                daily_realized_loss=Decimal("0"),
                open_exposure=Decimal("0"),
            )
            partial = max(1, decision.quantity // 2)
            self.assertLess(partial, decision.quantity)
            gw, order_ledger, mock = _gateway_mock(
                root,
                [
                    MockBrokerEvent(
                        STATE_PARTIAL,
                        broker_order_id="P-1",
                        filled_qty=partial,
                        average_fill_price=Decimal("50.05"),
                    )
                ],
            )
            route = PipelineExecutionRoute(gateway=gw)
            t = _run_routed(paper, route)
            self.assertEqual(t.status, pl.STATUS_BLOCKED)
            self.assertIsNone(paper.open)
            rec = order_ledger.get(mock.submit_calls[0].client_order_id)
            self.assertEqual(rec.state, STATE_PARTIAL)
            self.assertEqual(rec.filled_qty, partial)
            self.assertEqual(t.quantity, partial)
            order_ledger.close()

    def test_09_mock_timeout_uncertain_blocks_new_admissions(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()
            gw, order_ledger, mock = _gateway_mock(
                root, [MockBrokerEvent(STATE_UNCERTAIN, detail="timeout")]
            )
            route = PipelineExecutionRoute(gateway=gw)
            t1 = _run_routed(paper, route)
            self.assertEqual(t1.status, pl.STATUS_BLOCKED)
            self.assertEqual(t1.reason_code, "EXECUTION_UNCERTAIN")
            # Second candidate (different stop → different trace) still blocked by gateway.
            t2 = _run_routed(
                paper,
                route,
                stop=_stop(DEFAULT_CE.symbol, price="44.50"),
            )
            self.assertEqual(t2.status, pl.STATUS_BLOCKED)
            self.assertEqual(t2.reason_code, "EXECUTION_GATEWAY_BLOCKED")
            self.assertEqual(len(mock.submit_calls), 1)
            order_ledger.close()

    def test_10_adapter_failure_does_not_create_false_trade(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()

            class Boom(MockKiteAdapter):
                def submit(self, auth):
                    self.submit_calls.append(auth)
                    raise TimeoutError("adapter_down")

            order_ledger = BrokerOrderLedger(root / "orders.sqlite")
            gw = ExecutionGateway(order_ledger, Boom())
            route = PipelineExecutionRoute(gateway=gw)
            t = _run_routed(paper, route)
            self.assertEqual(t.status, pl.STATUS_BLOCKED)
            self.assertIsNone(paper.open)
            self.assertEqual(paper.trade_count, 0)
            order_ledger.close()


class DeskRuntimeGatewayConfigTests(unittest.TestCase):
    def test_11_runtime_default_has_no_execution_route(self):
        from src.desk_ops.config import paper_live_data_config
        from src.desk_ops.runtime import DeskRuntime

        runtime = DeskRuntime(
            config=paper_live_data_config(),
            underlying=object(),
            options=object(),
            ledger=OptionsPaperService(),
            database_ping=lambda: True,
        )
        self.assertIsNone(runtime.execution_route)

    def test_12_runtime_passes_explicit_route(self):
        import inspect

        from src.desk_ops.config import paper_live_data_config
        from src.desk_ops.runtime import DeskRuntime

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper = OptionsPaperService()
            gw, order_ledger, _mock = _gateway_mock(
                root, [MockBrokerEvent(STATE_REJECTED, detail="runtime_mock_reject")]
            )
            route = PipelineExecutionRoute(gateway=gw)
            runtime = DeskRuntime(
                config=paper_live_data_config(),
                underlying=object(),
                options=object(),
                ledger=paper,
                database_ping=lambda: True,
                execution_route=route,
            )
            self.assertIs(runtime.execution_route, route)
            src = inspect.getsource(DeskRuntime.evaluate)
            self.assertIn("execution_route=self.execution_route", src)
            order_ledger.close()


if __name__ == "__main__":
    unittest.main()
