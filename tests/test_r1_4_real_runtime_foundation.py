"""R1.4 focused tests: Kite read DI + REAL runtime foundation (read-only).

No live Kite connect, no order mutation, no PostgreSQL, no secrets exposure.
"""

from __future__ import annotations

import inspect
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from src.desk_ops.risk_profile import build_admission_risk_snapshot
from src.execution.authorisation import INTENT_ENTRY, SIDE_BUY, build_order_authorisation
from src.execution.broker_models import (
    BROKER_ORDER_COMPLETE,
    BROKER_ORDER_OPEN,
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
    BrokerTradeView,
)
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.kite_read_provider import (
    CONN_MISSING_SESSION,
    CONN_SESSION_READY,
    AuthenticatedKiteClientProvider,
    KiteReadDependencyError,
    compose_kite_read_stack,
)
from src.execution.ledger import STATE_FILLED, STATE_UNCERTAIN, BrokerOrderLedger
from src.execution.mock_broker_read import MockBrokerReadClient
from src.execution.real_runtime import (
    RealExecutionRuntime,
    RealRuntimeError,
    RealRuntimePrerequisites,
    build_real_execution_runtime,
    prerequisites_from_mapping,
)
from src.execution.reconciliation_schedule import (
    TRIGGER_PERIODIC_DURING_EXECUTION,
    paper_schedule_policy,
    real_schedule_policy,
)
from src.integrations.kite.order_read import KiteBrokerReadClient
from src.operational_risk import option_sizing as sz
from src.risk.config import TradeCosts

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 3, 2, 10, 30, tzinfo=IST)
CONTRACT = "NFO:NIFTY26MAR24000CE"
SYMBOL = "NIFTY26MAR24000CE"


class _TrackingKite:
    """Fake Kite client that records method calls. No network."""

    def __init__(self):
        self.calls: list[str] = []
        self.access_token: str | None = None

    def set_access_token(self, token: str) -> None:
        self.access_token = token

    def orders(self):
        self.calls.append("orders")
        return []

    def trades(self):
        self.calls.append("trades")
        return []

    def positions(self):
        self.calls.append("positions")
        return {"net": []}

    def order_history(self, order_id: str):
        self.calls.append(f"order_history:{order_id}")
        return []

    def place_order(self, *args, **kwargs):
        self.calls.append("place_order")
        raise AssertionError("place_order must not be invoked")

    def modify_order(self, *args, **kwargs):
        self.calls.append("modify_order")
        raise AssertionError("modify_order must not be invoked")

    def cancel_order(self, *args, **kwargs):
        self.calls.append("cancel_order")
        raise AssertionError("cancel_order must not be invoked")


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
    return settings, bounds, TradeCosts(Decimal("10"), Decimal("5"))


def _auth(trace_id: str = "trace-r14-1"):
    from src.operational_risk.option_sizing import ContractMetadata, OptionQuote

    settings, bounds, costs = _settings_bounds_costs()
    contract = ContractMetadata(
        symbol=SYMBOL,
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
        risk_profile_id="risk-r14",
        risk_profile_approved_at=NOW.isoformat(),
    )
    return build_order_authorisation(
        decision=decision,
        risk_snapshot=snap,
        contract_id=CONTRACT,
        intent_type=INTENT_ENTRY,
        side=SIDE_BUY,
        trace_id=trace_id,
        created_at=NOW,
        ttl=timedelta(seconds=120),
    )


def _order(*, broker_order_id, client_order_id, status, quantity, filled, avg=None):
    return BrokerOrderView(
        broker_order_id=broker_order_id,
        client_order_id=client_order_id,
        exchange="NFO",
        tradingsymbol=SYMBOL,
        status=status,
        quantity=quantity,
        filled_quantity=filled,
        pending_quantity=max(0, quantity - filled),
        average_price=avg,
    )


def _pos(qty: int) -> BrokerPositionView:
    return BrokerPositionView(
        exchange="NFO",
        tradingsymbol=SYMBOL,
        quantity=qty,
        average_price=Decimal("101"),
    )


def _good_prereqs(**overrides) -> RealRuntimePrerequisites:
    data = dict(
        risk_owner_approved=True,
        risk_session_confirmed=True,
        risk_profile_id="risk-r14",
        underlying_feed_healthy=True,
        options_feed_healthy=True,
        collector_healthy=True,
    )
    data.update(overrides)
    return RealRuntimePrerequisites(**data)


def _empty_ok_snap() -> BrokerReadSnapshot:
    return BrokerReadSnapshot(
        orders=(),
        trades=(),
        positions=(),
        complete=True,
        detail="empty_ok",
    )


class AuthInjectionTests(unittest.TestCase):
    def test_01_valid_authentication_injection(self):
        session = SimpleNamespace(access_token="test-token-not-logged")
        store = SimpleNamespace(load=lambda: session)
        tracking = _TrackingKite()

        def kite_factory(api_key: str):
            self.assertEqual(api_key, "demo-key")
            return tracking

        provider = AuthenticatedKiteClientProvider(
            token_store=store,
            kite_factory=kite_factory,
            api_key="demo-key",
            token_store_path="/tmp/fake-session.json",
        )
        self.assertTrue(provider.session_present())
        self.assertEqual(provider.connection_state(), CONN_SESSION_READY)
        client = provider.client_factory()()
        from src.operations.read_only_kite import ReadOnlyKiteClient

        self.assertIsInstance(client, ReadOnlyKiteClient)
        self.assertIs(object.__getattribute__(client, "_ro_inner"), tracking)
        self.assertEqual(tracking.access_token, "test-token-not-logged")
        # Status must not echo the token.
        status_text = str(provider.connection_state()) + str(provider.token_store_path)
        self.assertNotIn("test-token", status_text)

    def test_02_missing_session_refuses_stack(self):
        store = SimpleNamespace(load=lambda: None)
        provider = AuthenticatedKiteClientProvider(
            token_store=store,
            kite_factory=lambda _k: _TrackingKite(),
            api_key="demo-key",
        )
        self.assertEqual(provider.connection_state(), CONN_MISSING_SESSION)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(KiteReadDependencyError) as ctx:
                compose_kite_read_stack(
                    ledger_path=Path(tmp) / "l.sqlite",
                    provider=provider,
                    require_session=True,
                )
            self.assertIn("missing_session", str(ctx.exception))

    def test_03_invalid_session_token(self):
        store = SimpleNamespace(load=lambda: SimpleNamespace(access_token=""))
        provider = AuthenticatedKiteClientProvider(
            token_store=store,
            kite_factory=lambda _k: _TrackingKite(),
            api_key="demo-key",
        )
        self.assertFalse(provider.session_present())
        with self.assertRaises(Exception):
            provider.client_factory()()


class RealRuntimeFoundationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger_path = Path(self._tmp.name) / "ledger.sqlite"
        self.broker = MockBrokerReadClient(snapshot=_empty_ok_snap())
        self.stack = compose_kite_read_stack(
            ledger_path=self.ledger_path,
            broker_read=self.broker,
            schedule=real_schedule_policy(periodic_interval_seconds=30),
        )
        self.runtime = build_real_execution_runtime(
            stack=self.stack,
            prerequisites=_good_prereqs(),
        )

    def tearDown(self):
        self.runtime.close()
        self._tmp.cleanup()

    def test_10_disabled_by_default(self):
        self.assertFalse(self.runtime.session_real_enabled)
        self.assertFalse(self.runtime.started)
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        with self.assertRaises(RealRuntimeError):
            self.runtime.start()

    def test_11_explicit_enable_required(self):
        with self.assertRaises(RealRuntimeError):
            self.runtime.enable_session_real(explicit=False)
        self.runtime.enable_session_real(explicit=True)
        status = self.runtime.start(now=datetime(2026, 3, 2, 5, 0, tzinfo=timezone.utc))
        self.assertTrue(status.ready)
        self.assertTrue(status.started)
        self.assertIn("read_only", status.real_execution_gate_status)
        self.assertFalse(status.order_mutation_enabled)

    def test_12_missing_prerequisites_refuse_startup(self):
        self.runtime.close()
        stack = compose_kite_read_stack(
            ledger_path=Path(self._tmp.name) / "l2.sqlite",
            broker_read=MockBrokerReadClient(snapshot=_empty_ok_snap()),
            schedule=real_schedule_policy(),
        )
        runtime = build_real_execution_runtime(
            stack=stack,
            prerequisites=_good_prereqs(
                risk_session_confirmed=False,
                options_feed_healthy=False,
            ),
        )
        runtime.enable_session_real(explicit=True)
        with self.assertRaises(RealRuntimeError) as ctx:
            runtime.start()
        msg = str(ctx.exception)
        self.assertIn("risk_session_confirmation_required", msg)
        self.assertIn("options_feed_unhealthy", msg)
        runtime.close()

    def test_13_initial_reconciliation_failure_blocks_start(self):
        auth = _auth()
        self.stack.ledger.record_authorised(auth)
        self.stack.ledger.mark_submitted(auth.client_order_id)
        self.stack.ledger.apply_broker_update(
            auth.client_order_id,
            new_state=STATE_UNCERTAIN,
            broker_order_id="B-MISS",
        )
        # Broker empty complete → local missing → mismatch.
        self.broker.set_snapshot(_empty_ok_snap())
        self.runtime.enable_session_real(explicit=True)
        with self.assertRaises(RealRuntimeError) as ctx:
            self.runtime.start()
        self.assertIn("initial_reconciliation_failed", str(ctx.exception))
        self.assertFalse(self.runtime.started)
        status = self.runtime.status()
        self.assertGreater(status.unresolved_discrepancy_count, 0)
        allowed, reason = self.runtime.admissions_allowed()
        self.assertFalse(allowed)

    def test_14_unresolved_discrepancy_refuses_ready(self):
        # Startup with unknown broker order.
        snap = BrokerReadSnapshot(
            orders=(
                _order(
                    broker_order_id="FOREIGN",
                    client_order_id=None,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=25,
                    filled=25,
                    avg=Decimal("101"),
                ),
            ),
            trades=(),
            positions=(_pos(25),),
            complete=True,
            detail="unknown",
        )
        self.broker.set_snapshot(snap)
        self.runtime.enable_session_real(explicit=True)
        with self.assertRaises(RealRuntimeError):
            self.runtime.start()
        self.assertFalse(self.runtime.status().ready)

    def test_15_broker_api_error_fail_closed(self):
        self.broker.set_error(TimeoutError("broker_down"))
        self.runtime.enable_session_real(explicit=True)
        with self.assertRaises(RealRuntimeError) as ctx:
            self.runtime.start()
        self.assertIn("initial_reconciliation_failed", str(ctx.exception))
        self.assertEqual(self.runtime.status().reconciliation_status, "incomplete")

    def test_16_periodic_reconciliation_scheduling(self):
        self.runtime.enable_session_real(explicit=True)
        t0 = datetime(2026, 3, 2, 5, 0, tzinfo=timezone.utc)
        self.runtime.start(now=t0)
        # Too early.
        self.assertIsNone(self.runtime.maybe_run_periodic(t0 + timedelta(seconds=10)))
        report = self.runtime.maybe_run_periodic(t0 + timedelta(seconds=31))
        self.assertIsNotNone(report)
        self.assertTrue(report.ok)
        self.assertEqual(self.runtime.status().last_trigger, TRIGGER_PERIODIC_DURING_EXECUTION)

    def test_17_session_enablement_resets_on_restart(self):
        self.runtime.enable_session_real(explicit=True)
        self.runtime.start(now=datetime(2026, 3, 2, 5, 0, tzinfo=timezone.utc))
        self.assertTrue(self.runtime.session_real_enabled)
        path = self.ledger_path
        self.runtime.close()

        # New process/instance: enablement must not persist.
        stack2 = compose_kite_read_stack(
            ledger_path=path,
            broker_read=MockBrokerReadClient(snapshot=_empty_ok_snap()),
            schedule=real_schedule_policy(periodic_interval_seconds=30),
        )
        runtime2 = build_real_execution_runtime(
            stack=stack2, prerequisites=_good_prereqs()
        )
        self.assertFalse(runtime2.session_real_enabled)
        self.assertFalse(runtime2.started)
        with self.assertRaises(RealRuntimeError):
            runtime2.start(after_restart=True)
        runtime2.enable_session_real(explicit=True)
        status = runtime2.start(
            now=datetime(2026, 3, 2, 6, 0, tzinfo=timezone.utc),
            after_restart=True,
        )
        self.assertTrue(status.ready)
        self.assertEqual(status.last_trigger, "AFTER_APPLICATION_RESTART")
        runtime2.close()

    def test_18_restart_recovers_uncertain_via_reconciliation(self):
        auth = _auth(trace_id="trace-r14-restart")
        ledger = self.stack.ledger
        ledger.record_authorised(auth)
        ledger.mark_submitted(auth.client_order_id)
        ledger.apply_broker_update(
            auth.client_order_id,
            new_state=STATE_UNCERTAIN,
            broker_order_id="B-R",
        )
        qty = auth.quantity
        snap = BrokerReadSnapshot(
            orders=(
                _order(
                    broker_order_id="B-R",
                    client_order_id=auth.client_order_id,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=qty,
                    filled=qty,
                    avg=Decimal("101"),
                ),
            ),
            trades=(
                BrokerTradeView(
                    trade_id="T1",
                    broker_order_id="B-R",
                    exchange="NFO",
                    tradingsymbol=SYMBOL,
                    quantity=qty,
                    average_price=Decimal("101"),
                    client_order_id=auth.client_order_id,
                ),
            ),
            positions=(_pos(qty),),
            complete=True,
            detail="recovered",
        )
        path = self.ledger_path
        self.runtime.close()

        stack2 = compose_kite_read_stack(
            ledger_path=path,
            broker_read=MockBrokerReadClient(snapshot=snap),
            schedule=real_schedule_policy(),
        )
        runtime2 = build_real_execution_runtime(
            stack=stack2, prerequisites=_good_prereqs()
        )
        self.assertEqual(stack2.ledger.get(auth.client_order_id).state, STATE_UNCERTAIN)
        runtime2.enable_session_real(explicit=True)
        status = runtime2.start(
            now=datetime(2026, 3, 2, 7, 0, tzinfo=timezone.utc),
            after_restart=True,
        )
        self.assertTrue(status.ready)
        self.assertEqual(stack2.ledger.get(auth.client_order_id).state, STATE_FILLED)
        runtime2.close()

    def test_19_status_exposes_non_secret_evidence_only(self):
        self.runtime.enable_session_real(explicit=True)
        status = self.runtime.start(now=datetime(2026, 3, 2, 5, 0, tzinfo=timezone.utc))
        payload = status.to_dict()
        blob = str(payload).lower()
        for forbidden in ("access_token", "api_secret", "api_key", "password", "request_token"):
            self.assertNotIn(forbidden, blob)
        self.assertIn("broker_connection_state", payload)
        self.assertIn("last_successful_reconciliation_at", payload)
        self.assertIn("reconciliation_status", payload)
        self.assertIn("open_broker_order_count", payload)
        self.assertIn("broker_position_count", payload)
        self.assertIn("unresolved_discrepancy_count", payload)
        self.assertIn("real_execution_gate_status", payload)

    def test_20_no_order_mutation_apis_on_runtime_or_kite_read(self):
        for name in ("place_order", "modify_order", "cancel_order", "submit_order"):
            self.assertFalse(hasattr(self.runtime, name) and callable(getattr(self.runtime, name, None)))
        source = inspect.getsource(RealExecutionRuntime)
        self.assertNotIn("place_order(", source)
        self.assertNotIn("modify_order(", source)
        self.assertNotIn("cancel_order(", source)

        tracking = _TrackingKite()
        session = SimpleNamespace(access_token="tok")
        provider = AuthenticatedKiteClientProvider(
            token_store=SimpleNamespace(load=lambda: session),
            kite_factory=lambda _k: tracking,
            api_key="demo-key",
        )
        client = KiteBrokerReadClient(client_factory=provider.client_factory())
        snap = client.fetch_snapshot()
        self.assertTrue(snap.complete)
        self.assertEqual(set(tracking.calls), {"orders", "trades", "positions"})
        self.assertNotIn("place_order", tracking.calls)

    def test_21_prerequisites_reject_secret_fields(self):
        with self.assertRaises(RealRuntimeError):
            prerequisites_from_mapping({"access_token": "x", "risk_owner_approved": True})

    def test_22_paper_schedule_and_gates_unchanged(self):
        paper = paper_schedule_policy()
        self.assertFalse(paper.enabled)
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        # PAPER path modules still import without REAL runtime auto-start.
        from src.desk_ops import live_paper_provider as lpp

        self.assertTrue(hasattr(lpp, "compose_live_paper_bundle"))
        self.assertNotIn("RealExecutionRuntime", inspect.getsource(lpp))


class ProviderStackWithInjectedKiteTests(unittest.TestCase):
    def test_30_compose_with_provider_builds_kite_broker_read_client(self):
        tracking = _TrackingKite()
        secret = "access-token-value-must-not-leak"
        provider = AuthenticatedKiteClientProvider(
            token_store=SimpleNamespace(
                load=lambda: SimpleNamespace(access_token=secret)
            ),
            kite_factory=lambda _k: tracking,
            api_key="demo-key",
            token_store_path="C:/fake/.kite/session.json",
        )
        with tempfile.TemporaryDirectory() as tmp:
            stack = compose_kite_read_stack(
                ledger_path=Path(tmp) / "l.sqlite",
                provider=provider,
                schedule=real_schedule_policy(),
            )
            try:
                self.assertEqual(stack.connection_state, CONN_SESSION_READY)
                self.assertEqual(stack.broker_read.name, "KiteBrokerReadClient")
                snap = stack.broker_read.fetch_snapshot()
                self.assertTrue(snap.complete)
                status = stack.status()
                self.assertTrue(status["token_store_configured"])
                self.assertNotIn(secret, str(status))
            finally:
                stack.ledger.close()


if __name__ == "__main__":
    unittest.main()
