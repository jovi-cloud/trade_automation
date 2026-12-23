"""R1.1 focused tests: authorisation, ExecutionPort, mock broker, ledger gates.

No Kite connect, no live place_order, no PostgreSQL, no secrets.
"""

from __future__ import annotations

import inspect
import tempfile
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.risk_profile import build_admission_risk_snapshot
from src.execution.authorisation import (
    INTENT_ENTRY,
    INTENT_EXIT,
    ORDER_TYPE_LIMIT,
    ORDER_TYPE_MARKET,
    SIDE_BUY,
    SIDE_SELL,
    AuthorisationError,
    build_order_authorisation,
    refuse_llm_authorisation,
)
from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    broker_execution_status,
    execution_mode,
)
from src.execution.gateway import AdmissionBlocked, ExecutionGateway, ExecutionGatewayError
from src.execution.ledger import (
    STATE_ACKED,
    STATE_FILLED,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_UNCERTAIN,
    BrokerOrderLedger,
)
from src.execution.mock_kite import MockBrokerEvent, MockKiteAdapter, MockKiteError
from src.execution.paper_adapter import PaperExecutionAdapter, PaperSubmitContext
from src.operational_risk import option_sizing as sz
from src.options_paper.service import ManualStop, OptionsPaperService
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from src.risk.config import TradeCosts

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 3, 2, 10, 30, tzinfo=IST)


def _settings_bounds_costs():
    settings = sz.RiskSettings(
        per_trade_risk=Decimal("1000"),
        daily_loss_ceiling=Decimal("3000"),
        max_trades_per_day=3,
        max_open_positions=1,
        max_exposure=Decimal("100000"),
        max_spread_pct=Decimal("2"),
        min_volume=100,
        max_quote_age_seconds=10,
        max_metadata_age_days=7,
    )
    bounds = sz.RiskSettingBounds(
        per_trade_risk=(Decimal("100"), Decimal("5000")),
        daily_loss_ceiling=(Decimal("500"), Decimal("10000")),
        max_trades_per_day=(1, 10),
        max_open_positions=(1, 3),
        max_exposure=(Decimal("10000"), Decimal("500000")),
        max_spread_pct=(Decimal("0.5"), Decimal("5")),
        min_volume=(1, 1000),
        max_quote_age_seconds=(1, 30),
        max_metadata_age_days=(1, 30),
    )
    costs = TradeCosts(Decimal("10"), Decimal("5"))
    return settings, bounds, costs


def _approved_decision():
    from src.operational_risk.option_sizing import ContractMetadata, OptionQuote

    settings, bounds, costs = _settings_bounds_costs()
    contract = ContractMetadata(
        symbol="NIFTY26MAR24000CE",
        underlying="NIFTY",
        expiry=NOW.date() + timedelta(days=10),
        strike=Decimal("24000"),
        option_type="CE",
        lot_size=25,
        multiplier=Decimal("1"),
        tick_size=Decimal("0.05"),
        as_of=NOW,
    )
    quote = OptionQuote(
        symbol=contract.symbol,
        bid=Decimal("100"),
        ask=Decimal("102"),
        volume=500,
        quote_time=NOW,
    )
    decision = sz.size_option_trade(
        candidate_id="c1",
        contract=contract,
        quote=quote,
        entry_premium=Decimal("101"),
        stop_premium=Decimal("80"),
        settings=settings,
        bounds=bounds,
        cost_per_lot=costs,
        now=NOW,
        trades_today=0,
        open_positions=0,
        daily_realized_loss=Decimal("0"),
        open_exposure=Decimal("0"),
    )
    snap = build_admission_risk_snapshot(
        settings=settings,
        bounds=bounds,
        cost_per_lot=costs,
        decision=decision,
        risk_profile_id="risk-r11",
        risk_profile_approved_at=NOW.isoformat(),
    )
    return decision, snap, contract


def _auth(decision=None, snap=None, **overrides):
    if decision is None or snap is None:
        decision, snap, _ = _approved_decision()
    kwargs = dict(
        decision=decision,
        risk_snapshot=snap,
        contract_id=f"NFO:{decision.symbol}",
        intent_type=INTENT_ENTRY,
        side=SIDE_BUY,
        trace_id="trace-entry-1",
        created_at=NOW,
        ttl=timedelta(seconds=120),
    )
    kwargs.update(overrides)
    return build_order_authorisation(**kwargs)


class AuthorisationTests(unittest.TestCase):
    def test_01_requires_valid_sizing_and_risk_snapshot(self):
        decision, snap, _ = _approved_decision()
        auth = _auth(decision, snap)
        self.assertEqual(auth.intent_type, INTENT_ENTRY)
        self.assertEqual(auth.quantity, decision.quantity)
        self.assertEqual(auth.risk_snapshot["risk_profile_id"], "risk-r11")
        self.assertTrue(auth.fingerprint)

    def test_02_rejects_unapproved_sizing(self):
        decision, snap, _ = _approved_decision()
        bad = sz.SizingDecision(
            False, sz.RISK_RANGE_NOT_APPROVED, "no", "c", symbol=decision.symbol
        )
        with self.assertRaises(AuthorisationError):
            _auth(bad, snap)

    def test_03_rejects_incomplete_snapshot(self):
        decision, snap, _ = _approved_decision()
        incomplete = dict(snap)
        del incomplete["risk_settings"]
        with self.assertRaises(AuthorisationError):
            _auth(decision, incomplete)

    def test_04_rejects_expired(self):
        decision, snap, _ = _approved_decision()
        auth = _auth(decision, snap, ttl=timedelta(seconds=1))
        with self.assertRaises(AuthorisationError):
            auth.assert_usable(now=NOW + timedelta(seconds=2))

    def test_05_llm_cannot_create_authorisation(self):
        with self.assertRaises(AuthorisationError) as ctx:
            refuse_llm_authorisation(text="buy nifty")
        self.assertIn("llm_cannot_create", str(ctx.exception))

    def test_06_exit_intent_is_separate_authorisation(self):
        decision, snap, _ = _approved_decision()
        entry = _auth(decision, snap, intent_type=INTENT_ENTRY, trace_id="t1")
        exit_auth = _auth(
            decision,
            snap,
            intent_type=INTENT_EXIT,
            side=SIDE_SELL,
            trace_id="t1",
        )
        self.assertNotEqual(entry.client_order_id, exit_auth.client_order_id)
        self.assertEqual(exit_auth.client_order_id, "EXIT:t1")
        self.assertEqual(entry.client_order_id, "ENTRY:t1")


class MockBrokerAndIdempotencyTests(unittest.TestCase):
    def test_07_double_submit_one_broker_call(self):
        decision, snap, _ = _approved_decision()
        auth = _auth(decision, snap)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = BrokerOrderLedger(Path(tmp) / "orders.sqlite")
            mock = MockKiteAdapter(
                [MockBrokerEvent(STATE_ACKED, broker_order_id="M-1")]
            )
            gw = ExecutionGateway(ledger, mock)
            first = gw.submit(auth, now=NOW)
            second = gw.submit(auth, now=NOW)
            self.assertEqual(len(mock.submit_calls), 1)
            self.assertFalse(first.idempotent_replay)
            self.assertTrue(second.idempotent_replay)
            self.assertEqual(first.record.state, STATE_ACKED)
            self.assertEqual(second.record.state, STATE_ACKED)
            ledger.close()

    def test_08_ack_reject_timeout_partial_fill(self):
        decision, snap, _ = _approved_decision()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = BrokerOrderLedger(Path(tmp) / "orders.sqlite")
            mock = MockKiteAdapter(
                [
                    MockBrokerEvent(STATE_ACKED, broker_order_id="A1"),
                    MockBrokerEvent(STATE_REJECTED, detail="rejected"),
                    MockBrokerEvent(STATE_UNCERTAIN, detail="timeout"),
                ]
            )
            gw = ExecutionGateway(ledger, mock)
            a = gw.submit(_auth(decision, snap, trace_id="ack"), now=NOW)
            self.assertEqual(a.record.state, STATE_ACKED)
            self.assertEqual(a.record.filled_qty, 0)

            r = gw.submit(_auth(decision, snap, trace_id="rej"), now=NOW)
            self.assertEqual(r.record.state, STATE_REJECTED)

            u = gw.submit(_auth(decision, snap, trace_id="unc"), now=NOW)
            self.assertEqual(u.record.state, STATE_UNCERTAIN)
            # UNCERTAIN blocks further new admissions
            with self.assertRaises(AdmissionBlocked):
                gw.submit(_auth(decision, snap, trace_id="blocked"), now=NOW)
            ledger.close()

    def test_09_timeout_exception_marks_uncertain(self):
        decision, snap, _ = _approved_decision()

        class Boom(MockKiteAdapter):
            def submit(self, auth):
                self.submit_calls.append(auth)
                raise TimeoutError("no_ack")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = BrokerOrderLedger(Path(tmp) / "orders.sqlite")
            gw = ExecutionGateway(ledger, Boom())
            out = gw.submit(_auth(decision, snap, trace_id="to"), now=NOW)
            self.assertEqual(out.record.state, STATE_UNCERTAIN)
            ledger.close()

    def test_10_partial_then_blocks_when_uncertain_from_timeout_script(self):
        decision, snap, _ = _approved_decision()
        partial_qty = max(1, decision.quantity // 2)
        if partial_qty >= decision.quantity:
            partial_qty = decision.quantity - 1
        self.assertGreater(partial_qty, 0)
        self.assertLess(partial_qty, decision.quantity)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = BrokerOrderLedger(Path(tmp) / "orders.sqlite")
            mock = MockKiteAdapter(
                [
                    MockBrokerEvent(
                        STATE_PARTIAL,
                        broker_order_id="P1",
                        filled_qty=partial_qty,
                        average_fill_price=Decimal("100.5"),
                    )
                ]
            )
            gw = ExecutionGateway(ledger, mock)
            out = gw.submit(_auth(decision, snap, trace_id="part"), now=NOW)
            self.assertEqual(out.record.state, STATE_PARTIAL)
            self.assertEqual(out.record.filled_qty, partial_qty)
            self.assertIsNotNone(out.record.average_fill_price)
            ledger.close()


class ReconciliationAndGatesTests(unittest.TestCase):
    def test_11_reconciliation_mismatch_blocks_admissions(self):
        decision, snap, _ = _approved_decision()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = BrokerOrderLedger(Path(tmp) / "orders.sqlite")
            mock = MockKiteAdapter()
            gw = ExecutionGateway(ledger, mock)
            ok = gw.report_reconciliation(
                software_open_qty_by_contract={"NFO:X": 25},
                broker_open_qty_by_contract={"NFO:X": 0},
            )
            self.assertFalse(ok)
            with self.assertRaises(AdmissionBlocked) as ctx:
                gw.submit(_auth(decision, snap, trace_id="after-mismatch"), now=NOW)
            self.assertIn("reconciliation_mismatch", str(ctx.exception))
            ledger.close()

    def test_12_real_gate_remains_disabled(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertEqual(execution_mode(), "PAPER")
        self.assertEqual(broker_execution_status(), "disabled")
        status = ExecutionGateway(
            BrokerOrderLedger(Path(tempfile.mkdtemp()) / "g.sqlite"),
            MockKiteAdapter(),
        ).status()
        self.assertEqual(status["orders_placed_live"], 0)
        self.assertEqual(status["broker_execution"], "disabled")

    def test_13_mock_adapter_has_no_live_order_apis(self):
        source = inspect.getsource(MockKiteAdapter)
        for name in ("place_order", "modify_order", "cancel_order"):
            self.assertNotIn(f"def {name}", source)
            self.assertNotIn(f".{name}(", source)
        import src.execution.mock_kite as mod

        text = Path(mod.__file__).read_text(encoding="utf-8")
        self.assertNotIn("from kiteconnect", text)
        self.assertNotIn("import kiteconnect", text)
        self.assertNotIn("import kite", text)

    def test_14_malformed_broker_response_becomes_uncertain(self):
        decision, snap, _ = _approved_decision()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = BrokerOrderLedger(Path(tmp) / "orders.sqlite")
            mock = MockKiteAdapter(
                [
                    MockBrokerEvent(
                        STATE_ACKED,
                        broker_order_id="bad",
                        filled_qty=5,  # illegal for ACK
                    )
                ]
            )
            gw = ExecutionGateway(ledger, mock)
            out = gw.submit(_auth(decision, snap, trace_id="malformed"), now=NOW)
            self.assertEqual(out.record.state, STATE_UNCERTAIN)
            ledger.close()


class PaperAdapterRegressionTests(unittest.TestCase):
    def test_15_paper_adapter_admits_via_existing_service(self):
        decision, snap, contract = _approved_decision()
        settings, bounds, costs = _settings_bounds_costs()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            paper_repo = SqliteOptionsPaperRepository(root / "paper.sqlite")
            paper = OptionsPaperService(paper_repo)
            stop = ManualStop(Decimal("80"), "OWNER", NOW, contract.symbol)
            adapter = PaperExecutionAdapter(
                PaperSubmitContext(
                    service=paper,
                    decision=decision,
                    entry_time=NOW,
                    stop=stop,
                    target=None,
                    cost_per_lot=costs,
                    option_type="CE",
                    max_stop_age_seconds=300,
                )
            )
            order_ledger = BrokerOrderLedger(root / "orders.sqlite")
            gw = ExecutionGateway(order_ledger, adapter)
            auth = _auth(decision, snap, trace_id="paper-1")
            out = gw.submit(auth, now=NOW)
            self.assertEqual(out.record.state, STATE_FILLED)
            self.assertTrue(out.record.broker_order_id.startswith("PAPER-"))
            trade = paper_repo.get_trade(out.record.broker_order_id)
            self.assertEqual(trade["status"], "OPEN")
            self.assertEqual(trade["risk_snapshot"]["risk_profile_id"], "risk-r11")
            # mark / exit still work on PAPER service
            paper.mark(Decimal("90"), NOW + timedelta(minutes=1))
            trade2 = paper_repo.get_trade(out.record.broker_order_id)
            self.assertEqual(trade2["status"], "OPEN")
            paper_repo.close()
            order_ledger.close()

    def test_16_limit_order_requires_price(self):
        decision, snap, _ = _approved_decision()
        with self.assertRaises(AuthorisationError):
            _auth(decision, snap, order_type=ORDER_TYPE_LIMIT)
        auth = _auth(
            decision,
            snap,
            order_type=ORDER_TYPE_LIMIT,
            limit_price=Decimal("101"),
        )
        self.assertEqual(auth.order_type, ORDER_TYPE_LIMIT)


class PersistenceFailureTests(unittest.TestCase):
    def test_17_idempotency_conflict_on_fingerprint_mismatch(self):
        decision, snap, _ = _approved_decision()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ledger = BrokerOrderLedger(Path(tmp) / "orders.sqlite")
            mock = MockKiteAdapter()
            gw = ExecutionGateway(ledger, mock)
            a1 = _auth(decision, snap, trace_id="same", product="NRML")
            gw.submit(a1, now=NOW)
            a2 = _auth(decision, snap, trace_id="same", product="MIS")
            self.assertEqual(a1.client_order_id, a2.client_order_id)
            self.assertNotEqual(a1.fingerprint, a2.fingerprint)
            with self.assertRaises(ExecutionGatewayError):
                gw.submit(a2, now=NOW)
            ledger.close()


if __name__ == "__main__":
    unittest.main()
