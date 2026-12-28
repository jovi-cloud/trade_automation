"""Full-stack synthetic OMS fixture: OMS + ExecutionSafetyGate + mock broker + reconciliation.

Every component is the production class except the broker (DeterministicMockBroker), market data,
margin and P&L providers, which are deterministic in-memory fakes. No network, no real broker.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from src.compliance.audit_trail import AuditTrailStore
from src.compliance.emergency_stop import EmergencyStopController
from src.compliance.rate_control import CentralOrderRateController
from src.execution import execution_safety as es
from src.execution.oms.mock_broker import DeterministicMockBroker
from src.execution.oms.model import OrderRequest
from src.execution.oms.reconciliation import OmsReconciliationService
from src.execution.oms.reconciliation_runner import ReconciliationRunner
from src.execution.oms.reconciliation_store import ReconciliationStore
from src.execution.oms.service import OrderManagementSystem
from src.execution.oms.store import OmsStore
from src.execution.broker_account import MockOfflineAccountProvider
from tests.test_m4_3_risk_safety import KEY, SYM, SYM2, Clock, FakeMargin, FakeMarket, FakePnl, T0, attest, write_desk_config

__all__ = ["Stack", "SYM", "SYM2", "entry", "exit_order"]


class _ReconHolder:
    def __init__(self) -> None:
        self.service: OmsReconciliationService | None = None

    def reconciliation_status(self):
        if self.service is None:
            raise RuntimeError("reconciliation_not_wired")
        return self.service.status()


def entry(cid: str = "e1", decision: str | None = None, symbol: str = SYM, qty: int = 75, **kw) -> OrderRequest:
    base = dict(
        client_order_id=cid, intent="ENTRY", exchange="NFO", tradingsymbol=symbol, side="BUY", quantity=qty,
        order_type="LIMIT", price=Decimal("100.00"), lot_size=75,
        metadata={
            "decision_id": decision or f"dec-{cid}",
            "stop_loss_price": "95",
            "stop_loss_observed_at": T0.isoformat(),
        },
    )
    base.update(kw)
    return OrderRequest(**base)


def exit_order(cid: str = "x1", symbol: str = SYM, qty: int = 75, **kw) -> OrderRequest:
    base = dict(
        client_order_id=cid, intent="EXIT", exchange="NFO", tradingsymbol=symbol, side="SELL", quantity=qty,
        order_type="LIMIT", price=Decimal("100.00"), lot_size=75,
    )
    base.update(kw)
    return OrderRequest(**base)


class Stack:
    """Build (or rebuild after a simulated crash) every component over one directory."""

    def __init__(self, directory: Path, *, clock: Clock | None = None, broker: DeterministicMockBroker | None = None,
                 timeout: float = 2.0) -> None:
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.clock = clock or Clock()
        self.cfg_path = self.dir / "desk_config.json"
        if not self.cfg_path.exists():
            write_desk_config(self.cfg_path)
        self.market = FakeMarket(self.clock)
        self.margin = FakeMargin(self.clock)
        self.pnl = FakePnl()
        self.account = MockOfflineAccountProvider(self.clock)
        self.audit = AuditTrailStore(self.dir / "audit.sqlite")
        self.estop = EmergencyStopController(self.dir / "estop.sqlite", audit_store=self.audit)
        self.store = OmsStore(self.dir / "oms.sqlite")
        self.profile = es.PinnedRiskProfile(self.cfg_path, attestation=attest(self.cfg_path), attestation_key=KEY)
        self.recon_holder = _ReconHolder()
        self.gate = es.ExecutionSafetyGate(
            risk_profile=self.profile, emergency_stop=self.estop, store=self.store, market_data=self.market,
            margin=self.margin, pnl=self.pnl, audit_store=self.audit, decision_db_path=self.dir / "decisions.sqlite",
            reconciliation=self.recon_holder,
            account=self.account,
        )
        self.broker = broker or DeterministicMockBroker(clock=self.clock)
        self.read = self.broker.as_read_port()
        self.rate = CentralOrderRateController(db_path=self.dir / "rate.sqlite", clock_fn=self.clock)
        self.oms = OrderManagementSystem(
            store=self.store, broker=self.broker, admission=self.gate, rate_controller=self.rate, clock=self.clock,
            broker_call_timeout_seconds=timeout,
        )
        self.recon_store = ReconciliationStore(self.dir / "reconciliation.sqlite")
        self.recon = OmsReconciliationService(
            oms=self.oms, read_port=self.read, store=self.recon_store, clock=self.clock, emergency_stop=self.estop,
            audit_store=self.audit, read_timeout_seconds=timeout,
        )
        self.recon_holder.service = self.recon
        self.runner = ReconciliationRunner(self.recon, clock=self.clock)

    def rebuild(self) -> "Stack":
        """New process over the same files and the same broker (simulated restart)."""
        return Stack(self.dir, clock=self.clock, broker=self.broker)

    def submit(self, req: OrderRequest, *, reconcile: bool = True):
        self.clock.advance(1)
        if req.intent == "ENTRY" and req.metadata.get("stop_loss_price") and not req.metadata.get("stop_freshness_locked"):
            from dataclasses import replace

            meta = dict(req.metadata)
            meta["stop_loss_observed_at"] = self.clock().isoformat()
            req = replace(req, metadata=meta)
        if reconcile:
            self.runner.ensure_fresh_for_admission()
        return self.oms.submit(req)

    def fill(self, cid: str, qty: int | None = None, price: str = "100") -> None:
        o = self.store.get(cid)
        self.broker.fill(o.broker_order_id, qty if qty is not None else o.remaining_qty, price)

    def broker_writes(self) -> list[tuple]:
        return [c for c in self.broker.calls if c[0] in ("submit", "modify", "cancel")]

    def assert_consistent(self, tc) -> None:
        """OMS book equals broker book; every hash chain verifies."""
        local = {(p.exchange, p.tradingsymbol): p.net_qty for p in self.store.positions() if p.net_qty}
        broker = {k: v for k, v in self.broker.net_positions().items() if v}
        tc.assertEqual(local, broker, "positions differ between OMS and broker")
        broker_trades = {t.trade_id for oid in self.broker.order_ids() for t in self.broker.fetch_order_trades(oid)}
        tc.assertEqual({t.trade_id for t in self.store.trades()}, broker_trades, "trade sets differ")
        tc.assertEqual(self.store.verify_event_chain(), [])
        tc.assertEqual(self.recon_store.verify_chain(), [])
        tc.assertTrue(self.audit.verify_integrity().valid)

    @staticmethod
    def age(clock: Clock, seconds: float) -> None:
        clock.t += timedelta(seconds=seconds)
