"""R1.3 focused tests: read-only broker interface + order reconciliation.

No Kite connect, no live API, no place/modify/cancel, no PostgreSQL, no secrets.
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
    SIDE_BUY,
    build_order_authorisation,
)
from src.execution.broker_models import (
    BROKER_ORDER_CANCELLED,
    BROKER_ORDER_COMPLETE,
    BROKER_ORDER_OPEN,
    BROKER_ORDER_REJECTED,
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
    BrokerTradeView,
)
from src.execution.broker_read import BrokerReadError
from src.execution.ledger import (
    STATE_ACKED,
    STATE_CANCELLED,
    STATE_FILLED,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_UNCERTAIN,
    BrokerOrderLedger,
)
from src.execution.mock_broker_read import MockBrokerReadClient
from src.execution.reconciliation import (
    DISC_AVG_PRICE_MISMATCH,
    DISC_BROKER_READ_ERROR,
    DISC_DUPLICATE_BROKER_ORDER,
    DISC_INCOMPLETE_SNAPSHOT,
    DISC_LOCAL_MISSING_FROM_BROKER,
    DISC_POSITION_MISMATCH,
    DISC_QTY_MISMATCH,
    DISC_UNKNOWN_BROKER_ORDER,
    OrderReconciliationEngine,
)
from src.execution.reconciliation_schedule import (
    TRIGGER_PERIODIC_DURING_EXECUTION,
    TRIGGER_REAL_SESSION_STARTUP,
    paper_schedule_policy,
    real_schedule_policy,
    run_reconciliation_cycle,
    should_run_reconciliation,
)
from src.integrations.kite.order_read import (
    KiteBrokerReadClient,
    parse_kite_order,
    parse_kite_positions,
)
from src.operational_risk import option_sizing as sz
from src.risk.config import TradeCosts

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 3, 2, 10, 30, tzinfo=IST)
CONTRACT = "NFO:NIFTY26MAR24000CE"
SYMBOL = "NIFTY26MAR24000CE"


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
        risk_profile_id="risk-r13",
        risk_profile_approved_at=NOW.isoformat(),
    )
    return decision, snap


def _auth(**overrides):
    decision, snap = _approved_decision()
    kwargs = dict(
        decision=decision,
        risk_snapshot=snap,
        contract_id=CONTRACT,
        intent_type=INTENT_ENTRY,
        side=SIDE_BUY,
        trace_id="trace-r13-1",
        created_at=NOW,
        ttl=timedelta(seconds=120),
    )
    kwargs.update(overrides)
    return build_order_authorisation(**kwargs)


def _order(
    *,
    broker_order_id: str,
    client_order_id: str | None,
    status: str,
    quantity: int,
    filled_quantity: int,
    average_price: Decimal | None = None,
    pending_quantity: int | None = None,
) -> BrokerOrderView:
    pending = (
        max(0, quantity - filled_quantity)
        if pending_quantity is None
        else pending_quantity
    )
    return BrokerOrderView(
        broker_order_id=broker_order_id,
        client_order_id=client_order_id,
        exchange="NFO",
        tradingsymbol=SYMBOL,
        status=status,
        quantity=quantity,
        filled_quantity=filled_quantity,
        pending_quantity=pending,
        average_price=average_price,
    )


def _trade(
    *,
    trade_id: str,
    broker_order_id: str,
    quantity: int,
    average_price: Decimal,
    client_order_id: str | None = None,
) -> BrokerTradeView:
    return BrokerTradeView(
        trade_id=trade_id,
        broker_order_id=broker_order_id,
        exchange="NFO",
        tradingsymbol=SYMBOL,
        quantity=quantity,
        average_price=average_price,
        client_order_id=client_order_id,
    )


def _pos(quantity: int) -> BrokerPositionView:
    return BrokerPositionView(
        exchange="NFO",
        tradingsymbol=SYMBOL,
        quantity=quantity,
        average_price=Decimal("101"),
    )


def _snap(
    orders=(),
    trades=(),
    positions=(),
    *,
    complete: bool = True,
    detail: str = "ok",
) -> BrokerReadSnapshot:
    return BrokerReadSnapshot(
        orders=tuple(orders),
        trades=tuple(trades),
        positions=tuple(positions),
        complete=complete,
        detail=detail,
    )


class KiteParseBoundaryTests(unittest.TestCase):
    def test_01_normalise_kite_order_and_strip_ack_avg(self):
        view = parse_kite_order(
            {
                "order_id": "B1",
                "exchange": "NFO",
                "tradingsymbol": SYMBOL,
                "status": "OPEN",
                "quantity": 50,
                "filled_quantity": 0,
                "pending_quantity": 50,
                "average_price": 101.5,
                "tag": "ENTRY:trace-r13-1",
            }
        )
        self.assertEqual(view.status, BROKER_ORDER_OPEN)
        self.assertEqual(view.filled_quantity, 0)
        self.assertIsNone(view.average_price)
        self.assertEqual(view.client_order_id, "ENTRY:trace-r13-1")

    def test_02_kite_read_client_has_no_order_mutation_api(self):
        client = KiteBrokerReadClient(client_factory=lambda: object())
        for name in ("place_order", "modify_order", "cancel_order"):
            self.assertFalse(hasattr(client, name))
        source = inspect.getsource(KiteBrokerReadClient)
        self.assertNotIn("place_order(", source)
        self.assertNotIn("modify_order(", source)
        self.assertNotIn("cancel_order(", source)

    def test_03_parse_positions_net_only(self):
        positions = parse_kite_positions(
            {
                "net": [
                    {
                        "exchange": "NFO",
                        "tradingsymbol": SYMBOL,
                        "quantity": 50,
                        "average_price": 101,
                    },
                    {
                        "exchange": "NFO",
                        "tradingsymbol": "ZERO",
                        "quantity": 0,
                        "average_price": 0,
                    },
                ],
                "day": [],
            }
        )
        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0].quantity, 50)


class ReconciliationEngineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = BrokerOrderLedger(Path(self._tmp.name) / "ledger.sqlite")
        self.engine = OrderReconciliationEngine(self.ledger)
        self.auth = _auth()
        self.qty = self.auth.quantity

    def tearDown(self):
        self.ledger.close()
        self._tmp.cleanup()

    def _seed_filled(self, *, broker_order_id: str = "B-FILL"):
        self.ledger.record_authorised(self.auth)
        self.ledger.mark_submitted(self.auth.client_order_id)
        self.ledger.apply_broker_update(
            self.auth.client_order_id,
            new_state=STATE_FILLED,
            broker_order_id=broker_order_id,
            filled_qty=self.qty,
            average_fill_price="101",
        )

    def _seed_acked(self, *, broker_order_id: str = "B-ACK"):
        self.ledger.record_authorised(self.auth)
        self.ledger.mark_submitted(self.auth.client_order_id)
        self.ledger.apply_broker_update(
            self.auth.client_order_id,
            new_state=STATE_ACKED,
            broker_order_id=broker_order_id,
            filled_qty=0,
        )

    def _seed_uncertain(self, *, broker_order_id: str | None = "B-U"):
        self.ledger.record_authorised(self.auth)
        self.ledger.mark_submitted(self.auth.client_order_id)
        if broker_order_id:
            self.ledger.apply_broker_update(
                self.auth.client_order_id,
                new_state=STATE_UNCERTAIN,
                broker_order_id=broker_order_id,
            )
        else:
            self.ledger.mark_uncertain(self.auth.client_order_id, detail="timeout")

    def test_10_matching_local_and_broker_state(self):
        self._seed_filled()
        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-FILL",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=self.qty,
                    filled_quantity=self.qty,
                    average_price=Decimal("101"),
                )
            ],
            trades=[
                _trade(
                    trade_id="T1",
                    broker_order_id="B-FILL",
                    quantity=self.qty,
                    average_price=Decimal("101"),
                    client_order_id=self.auth.client_order_id,
                )
            ],
            positions=[_pos(self.qty)],
        )
        report = self.engine.reconcile_snapshot(snap)
        self.assertTrue(report.ok)
        self.assertFalse(self.ledger.reconciliation_mismatch())
        blocked, _ = self.ledger.admissions_blocked()
        self.assertFalse(blocked)

    def test_11_ack_with_no_fill_matches(self):
        self._seed_acked()
        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-ACK",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_OPEN,
                    quantity=self.qty,
                    filled_quantity=0,
                )
            ],
            positions=(),
        )
        report = self.engine.reconcile_snapshot(snap)
        self.assertTrue(report.ok)

    def test_12_partial_fill_match(self):
        self.ledger.record_authorised(self.auth)
        self.ledger.mark_submitted(self.auth.client_order_id)
        partial = max(1, self.qty // 2)
        self.ledger.apply_broker_update(
            self.auth.client_order_id,
            new_state=STATE_PARTIAL,
            broker_order_id="B-P",
            filled_qty=partial,
            average_fill_price="100.5",
        )
        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-P",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_OPEN,
                    quantity=self.qty,
                    filled_quantity=partial,
                    average_price=Decimal("100.5"),
                )
            ],
            trades=[
                _trade(
                    trade_id="T-P",
                    broker_order_id="B-P",
                    quantity=partial,
                    average_price=Decimal("100.5"),
                )
            ],
            positions=[_pos(partial)],
        )
        report = self.engine.reconcile_snapshot(snap)
        self.assertTrue(report.ok)

    def test_13_local_missing_from_broker_blocks(self):
        self._seed_acked()
        report = self.engine.reconcile_snapshot(_snap(orders=(), positions=()))
        self.assertTrue(report.blocked)
        codes = {d.code for d in report.discrepancies}
        self.assertIn(DISC_LOCAL_MISSING_FROM_BROKER, codes)
        self.assertTrue(self.ledger.reconciliation_mismatch())
        blocked, reason = self.ledger.admissions_blocked()
        self.assertTrue(blocked)
        self.assertIn("reconciliation_mismatch", reason or "")

    def test_14_unknown_broker_order_blocks(self):
        self._seed_filled()
        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-FILL",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=self.qty,
                    filled_quantity=self.qty,
                    average_price=Decimal("101"),
                ),
                _order(
                    broker_order_id="B-UNKNOWN",
                    client_order_id=None,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=25,
                    filled_quantity=25,
                    average_price=Decimal("99"),
                ),
            ],
            positions=[_pos(self.qty)],
        )
        report = self.engine.reconcile_snapshot(snap)
        self.assertTrue(report.blocked)
        self.assertIn(DISC_UNKNOWN_BROKER_ORDER, {d.code for d in report.discrepancies})

    def test_15_position_mismatch_blocks(self):
        self._seed_filled()
        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-FILL",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=self.qty,
                    filled_quantity=self.qty,
                    average_price=Decimal("101"),
                )
            ],
            positions=[_pos(self.qty + 25)],
        )
        report = self.engine.reconcile_snapshot(snap)
        self.assertTrue(report.blocked)
        self.assertIn(DISC_POSITION_MISMATCH, {d.code for d in report.discrepancies})

    def test_16_duplicate_broker_order_records_block(self):
        self._seed_filled()
        dup = _order(
            broker_order_id="B-FILL",
            client_order_id=self.auth.client_order_id,
            status=BROKER_ORDER_COMPLETE,
            quantity=self.qty,
            filled_quantity=self.qty,
            average_price=Decimal("101"),
        )
        snap = _snap(orders=[dup, dup], positions=[_pos(self.qty)])
        report = self.engine.reconcile_snapshot(snap)
        self.assertTrue(report.blocked)
        self.assertIn(DISC_DUPLICATE_BROKER_ORDER, {d.code for d in report.discrepancies})

    def test_17_incomplete_snapshot_fail_closed(self):
        self._seed_acked()
        empty_incomplete = BrokerReadSnapshot.incomplete("transport_truncated")
        report = self.engine.reconcile_snapshot(empty_incomplete)
        self.assertFalse(report.complete)
        self.assertTrue(report.blocked)
        self.assertIn(DISC_INCOMPLETE_SNAPSHOT, {d.code for d in report.discrepancies})
        self.assertTrue(self.ledger.reconciliation_mismatch())
        # Empty incomplete must not clear books / unblock.
        blocked, _ = self.ledger.admissions_blocked()
        self.assertTrue(blocked)

    def test_18_broker_api_error_fail_closed(self):
        self._seed_acked()
        broker = MockBrokerReadClient(error=RuntimeError("timeout"))
        report = self.engine.reconcile(broker)
        self.assertFalse(report.complete)
        self.assertTrue(report.blocked)
        self.assertIn(DISC_BROKER_READ_ERROR, {d.code for d in report.discrepancies})

    def test_19_qty_and_avg_mismatch_not_silently_overwritten(self):
        self._seed_filled()
        before = self.ledger.get(self.auth.client_order_id)
        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-FILL",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=self.qty,
                    filled_quantity=self.qty - 25,
                    average_price=Decimal("90"),
                )
            ],
            positions=[_pos(self.qty - 25)],
        )
        report = self.engine.reconcile_snapshot(snap)
        self.assertTrue(report.blocked)
        codes = {d.code for d in report.discrepancies}
        self.assertTrue(codes & {DISC_QTY_MISMATCH, DISC_AVG_PRICE_MISMATCH, DISC_POSITION_MISMATCH})
        after = self.ledger.get(self.auth.client_order_id)
        self.assertEqual(after.filled_qty, before.filled_qty)
        self.assertEqual(after.average_fill_price, before.average_fill_price)
        self.assertEqual(after.state, STATE_FILLED)
        # Mismatch path refuses recoveries.
        self.assertEqual(self.engine.apply_verified_recoveries(report), [])

    def test_20_uncertain_recovers_only_after_verified_match(self):
        self._seed_uncertain(broker_order_id="B-U")
        blocked, _ = self.ledger.admissions_blocked()
        self.assertTrue(blocked)

        # Incomplete first — stay blocked, no mutation.
        bad = self.engine.reconcile_snapshot(BrokerReadSnapshot.incomplete("still_down"))
        self.assertEqual(self.engine.apply_verified_recoveries(bad), [])
        self.assertEqual(self.ledger.get(self.auth.client_order_id).state, STATE_UNCERTAIN)

        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-U",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=self.qty,
                    filled_quantity=self.qty,
                    average_price=Decimal("101"),
                )
            ],
            trades=[
                _trade(
                    trade_id="T-U",
                    broker_order_id="B-U",
                    quantity=self.qty,
                    average_price=Decimal("101"),
                )
            ],
            positions=[_pos(self.qty)],
        )
        broker = MockBrokerReadClient(snapshot=snap)
        report = run_reconciliation_cycle(self.engine, broker, apply_recoveries=True)
        self.assertTrue(report.ok)
        self.assertTrue(report.recoveries)
        rec = self.ledger.get(self.auth.client_order_id)
        self.assertEqual(rec.state, STATE_FILLED)
        self.assertEqual(rec.filled_qty, self.qty)
        self.assertFalse(self.ledger.reconciliation_mismatch())
        blocked, _ = self.ledger.admissions_blocked()
        self.assertFalse(blocked)

    def test_21_rejection_and_cancellation_states(self):
        self.ledger.record_authorised(self.auth)
        self.ledger.mark_submitted(self.auth.client_order_id)
        self.ledger.apply_broker_update(
            self.auth.client_order_id,
            new_state=STATE_REJECTED,
            broker_order_id="B-R",
        )
        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-R",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_REJECTED,
                    quantity=self.qty,
                    filled_quantity=0,
                )
            ],
        )
        self.assertTrue(self.engine.reconcile_snapshot(snap).ok)

        # Swap to cancelled local vs cancelled broker.
        path = Path(self._tmp.name) / "ledger2.sqlite"
        ledger2 = BrokerOrderLedger(path)
        engine2 = OrderReconciliationEngine(ledger2)
        auth2 = _auth(trace_id="trace-r13-cancel")
        ledger2.record_authorised(auth2)
        ledger2.mark_submitted(auth2.client_order_id)
        ledger2.apply_broker_update(
            auth2.client_order_id,
            new_state=STATE_CANCELLED,
            broker_order_id="B-C",
        )
        snap2 = _snap(
            orders=[
                _order(
                    broker_order_id="B-C",
                    client_order_id=auth2.client_order_id,
                    status=BROKER_ORDER_CANCELLED,
                    quantity=auth2.quantity,
                    filled_quantity=0,
                )
            ],
        )
        self.assertTrue(engine2.reconcile_snapshot(snap2).ok)
        ledger2.close()

    def test_22_restart_recovery_from_sqlite_ledger(self):
        self._seed_uncertain(broker_order_id="B-RESTART")
        path = self.ledger.path
        self.ledger.close()

        ledger2 = BrokerOrderLedger(path)
        engine2 = OrderReconciliationEngine(ledger2)
        self.assertEqual(ledger2.get(self.auth.client_order_id).state, STATE_UNCERTAIN)
        blocked, _ = ledger2.admissions_blocked()
        self.assertTrue(blocked)

        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B-RESTART",
                    client_order_id=self.auth.client_order_id,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=self.qty,
                    filled_quantity=self.qty,
                    average_price=Decimal("101"),
                )
            ],
            trades=[
                _trade(
                    trade_id="T-R",
                    broker_order_id="B-RESTART",
                    quantity=self.qty,
                    average_price=Decimal("101"),
                )
            ],
            positions=[_pos(self.qty)],
        )
        report = run_reconciliation_cycle(
            engine2, MockBrokerReadClient(snapshot=snap), apply_recoveries=True
        )
        self.assertTrue(report.ok)
        self.assertEqual(ledger2.get(self.auth.client_order_id).state, STATE_FILLED)
        blocked, _ = ledger2.admissions_blocked()
        self.assertFalse(blocked)
        ledger2.close()

    def test_23_mock_broker_fetch_surfaces(self):
        snap = _snap(
            orders=[
                _order(
                    broker_order_id="B1",
                    client_order_id="c1",
                    status=BROKER_ORDER_OPEN,
                    quantity=25,
                    filled_quantity=0,
                )
            ],
            trades=[],
            positions=[],
        )
        broker = MockBrokerReadClient(
            snapshot=snap,
            order_histories={
                "B1": (
                    _order(
                        broker_order_id="B1",
                        client_order_id="c1",
                        status=BROKER_ORDER_OPEN,
                        quantity=25,
                        filled_quantity=0,
                    ),
                )
            },
        )
        self.assertEqual(broker.fetch_orders()[0].broker_order_id, "B1")
        self.assertEqual(broker.fetch_trades(), ())
        self.assertEqual(broker.fetch_positions(), ())
        self.assertEqual(len(broker.fetch_order_history("B1")), 1)

    def test_24_schedule_inactive_in_paper(self):
        paper = paper_schedule_policy()
        self.assertFalse(paper.enabled)
        self.assertFalse(should_run_reconciliation(paper, TRIGGER_REAL_SESSION_STARTUP))
        self.assertFalse(should_run_reconciliation(paper, TRIGGER_PERIODIC_DURING_EXECUTION))

        real = real_schedule_policy(periodic_interval_seconds=15)
        self.assertTrue(real.enabled)
        self.assertTrue(should_run_reconciliation(real, TRIGGER_REAL_SESSION_STARTUP))
        self.assertEqual(real.periodic_interval_seconds, 15)


class KiteAdapterSnapshotTests(unittest.TestCase):
    def test_30_injected_client_snapshot_without_network(self):
        class _Fake:
            def orders(self):
                return [
                    {
                        "order_id": "K1",
                        "exchange": "NFO",
                        "tradingsymbol": SYMBOL,
                        "status": "COMPLETE",
                        "quantity": 25,
                        "filled_quantity": 25,
                        "pending_quantity": 0,
                        "average_price": 101,
                        "tag": "ENTRY:t",
                    }
                ]

            def trades(self):
                return [
                    {
                        "trade_id": "TR1",
                        "order_id": "K1",
                        "exchange": "NFO",
                        "tradingsymbol": SYMBOL,
                        "quantity": 25,
                        "average_price": 101,
                        "tag": "ENTRY:t",
                    }
                ]

            def positions(self):
                return {
                    "net": [
                        {
                            "exchange": "NFO",
                            "tradingsymbol": SYMBOL,
                            "quantity": 25,
                            "average_price": 101,
                        }
                    ]
                }

            def order_history(self, order_id):
                return self.orders()

        client = KiteBrokerReadClient(client_factory=_Fake)
        snap = client.fetch_snapshot()
        self.assertTrue(snap.complete)
        self.assertEqual(snap.orders[0].broker_order_id, "K1")
        self.assertEqual(snap.trades[0].quantity, 25)
        self.assertEqual(snap.positions[0].quantity, 25)

    def test_31_kite_client_error_yields_incomplete(self):
        class _Boom:
            def orders(self):
                raise TimeoutError("nope")

            def trades(self):
                return []

            def positions(self):
                return {"net": []}

        snap = KiteBrokerReadClient(client_factory=_Boom).fetch_snapshot()
        self.assertFalse(snap.complete)
        self.assertIn("kite_orders_failed", snap.detail)


if __name__ == "__main__":
    unittest.main()
