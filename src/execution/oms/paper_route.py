"""PAPER execution through the OMS: one authoritative order, fill and position lifecycle.

Entry: pipeline decision -> OrderRequest -> OrderManagementSystem (ExecutionSafetyGate: emergency stop,
fresh CLEAN reconciliation, pinned risk profile, instrument, quote, limits, margin; central rate limiter)
-> PaperVenueBroker (fills the LIMIT order) -> OMS sync (FILLED, position from fills) -> options paper
ledger records the trade at the OMS fill price.

Exit: the ledger's stop / target / EOD decision calls :meth:`OmsPaperRoute.execute_exit`, which submits
an OMS EXIT order; the ledger closes only at the OMS fill price. If the exit is not filled the position
stays open and the ledger journals EXIT_PENDING.

Positions and fills exist only in the OMS store. The ledger is a projection carrying premium, stop,
target, costs and P&L, linked to OMS orders by client order id; :meth:`projection_issues` verifies the
projection against the OMS and blocks new entries while they disagree.

Fill model (PAPER only): entry LIMIT at the decision mid rounded up to the tick; exit LIMIT at the mark
rounded down to the tick; the venue fills in full at the limit. No real broker is involved.
"""

from __future__ import annotations

import dataclasses
import threading
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Any, Callable

from src.compliance.audit_trail import AuditTrailStore
from src.compliance.emergency_stop import EmergencyStopController
from src.compliance.rate_control import CentralOrderRateController
from src.execution import execution_safety as es
from src.execution.broker_account import PaperSimulationAccountProvider
from src.execution.integration import (
    OUTCOME_ADMITTED,
    OUTCOME_BLOCKED,
    OUTCOME_DUPLICATE,
    GatewayAdmissionResult,
)
from src.execution.oms import states as S
from src.execution.oms.model import INTENT_ENTRY, INTENT_EXIT, SIDE_BUY, SIDE_SELL, OrderRequest
from src.execution.oms.paper_venue import PaperVenueBroker
from src.execution.oms.reconciliation import OmsReconciliationService
from src.execution.oms.reconciliation_runner import ReconciliationRunner
from src.execution.oms.reconciliation_store import ReconciliationStore
from src.execution.oms.service import (
    OUTCOME_ACCEPTED,
    OUTCOME_DUPLICATE as OMS_DUPLICATE,
    IdempotencyConflictError,
    OrderManagementSystem,
)
from src.execution.oms.store import OmsStore

ROUTE_NAME = "OMS_PAPER"
PAPER_EXCHANGE = "NFO"
DEFAULT_TICK = Decimal("0.05")
MAX_EXIT_ATTEMPTS = 20

REASON_ROUTE_NOT_STARTED = "OMS_PAPER_ROUTE_NOT_STARTED"
REASON_LEDGER_MISMATCH = "OMS_PAPER_LEDGER_MISMATCH"
REASON_PROJECTION_INCONSISTENT = "OMS_PAPER_PROJECTION_INCONSISTENT"
REASON_CONTRACT_MISSING = "OMS_PAPER_CONTRACT_OR_QUOTE_MISSING"
REASON_OMS_REFUSED = "OMS_REFUSED"
REASON_OMS_NOT_FILLED = "OMS_NOT_FILLED"
REASON_LEDGER_REFUSED = "OMS_PAPER_LEDGER_REFUSED_AFTER_FILL"


def entry_client_order_id(trace_id: str) -> str:
    return f"PE-{trace_id}"


def exit_client_order_id(trade_id: str, attempt: int) -> str:
    return f"PX-{trade_id}-{attempt}"


def _round_to_tick(value: Decimal, tick: Decimal, rounding: str) -> Decimal:
    steps = (Decimal(value) / tick).to_integral_value(rounding=rounding)
    return (steps * tick).quantize(tick)


# ------------------------------------------------------------------ gate ports


class PaperMarketData:
    """Instrument and quote facts observed by the route at decision / mark time (MarketDataPort)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._specs: dict[str, es.InstrumentSpec] = {}
        self._quotes: dict[str, es.QuoteSnapshot] = {}
        self._underlying_at: datetime | None = None
        self._underlying_price: Decimal | None = None
        self._collector_at: datetime | None = None

    def observe(self, spec: es.InstrumentSpec, quote: es.QuoteSnapshot | None,
                underlying_at: datetime | None = None, *,
                underlying_price: Decimal | None = None,
                collector_at: datetime | None = None) -> None:
        with self._lock:
            self._specs[spec.tradingsymbol] = spec
            if quote is not None:
                sourced = quote if quote.source else es.QuoteSnapshot(
                    quote.bid, quote.ask, quote.last_price, quote.volume, quote.observed_at, "PAPER_SIMULATION"
                )
                self._quotes[spec.tradingsymbol] = sourced
            if underlying_at is not None:
                self._underlying_at = underlying_at
                self._collector_at = collector_at if collector_at is not None else underlying_at
            elif collector_at is not None:
                self._collector_at = collector_at
            if underlying_price is not None:
                self._underlying_price = Decimal(str(underlying_price))

    def instrument(self, exchange: str, tradingsymbol: str) -> es.InstrumentSpec | None:
        with self._lock:
            spec = self._specs.get(tradingsymbol)
        return spec if spec is not None and spec.exchange == exchange else None

    def quote(self, exchange: str, tradingsymbol: str) -> es.QuoteSnapshot | None:
        with self._lock:
            return self._quotes.get(tradingsymbol)

    def underlying_observed_at(self) -> datetime | None:
        with self._lock:
            return self._underlying_at

    def underlying_price(self) -> Decimal | None:
        with self._lock:
            return self._underlying_price

    def collector_observed_at(self) -> datetime | None:
        with self._lock:
            return self._collector_at


class PaperBuyingPower:
    """PAPER margin port: buying power is the approved max exposure unless an explicit amount is given.

    No broker margin is consulted in PAPER; required margin for a long option is premium x quantity.
    """

    def __init__(self, profile: es.PinnedRiskProfile, clock: Callable[[], datetime],
                 buying_power: Decimal | None = None) -> None:
        self._profile = profile
        self._clock = clock
        self._fixed = None if buying_power is None else Decimal(str(buying_power))

    def available_margin(self) -> es.MarginSnapshot | None:
        if self._fixed is not None:
            return es.MarginSnapshot(self._fixed, self._clock())
        settings = self._profile.verify().risk_settings
        if settings is None:
            return None
        return es.MarginSnapshot(Decimal(str(settings.max_exposure)), self._clock())

    def required_margin(self, request: OrderRequest) -> Decimal | None:
        if request.price is None:
            return None
        return Decimal(int(request.quantity)) * Decimal(str(request.price))


class LedgerRealisedLoss:
    """P&L port backed by the options paper ledger (the projection that carries premium P&L)."""

    def __init__(self) -> None:
        self.ledger: Any = None

    def realised_loss_today(self, now: datetime) -> Decimal | None:
        if self.ledger is None:
            return None
        return self.ledger.daily_loss(now.date().isoformat())


class _ReconHolder:
    def __init__(self) -> None:
        self.service: OmsReconciliationService | None = None

    def reconciliation_status(self) -> Any:
        if self.service is None:
            raise RuntimeError("reconciliation_not_wired")
        return self.service.status()


# ------------------------------------------------------------------ route


@dataclass(frozen=True)
class ExitExecution:
    fill_price: Decimal
    reference: dict[str, Any]


class OmsPaperRoute:
    """Composes the production OMS stack over a PAPER venue and projects fills into the options ledger."""

    route_name = ROUTE_NAME

    def __init__(
        self,
        *,
        directory: Path | str,
        risk_profile: es.PinnedRiskProfile,
        emergency_stop: EmergencyStopController,
        audit_store: AuditTrailStore,
        clock: Callable[[], datetime] | None = None,
        buying_power: Decimal | None = None,
        broker_call_timeout_seconds: float = 5.0,
    ) -> None:
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.market = PaperMarketData()
        self.pnl = LedgerRealisedLoss()
        self.margin = PaperBuyingPower(risk_profile, self.clock, buying_power)
        paper_buying_power = buying_power
        if paper_buying_power is None:
            settings = risk_profile.verify().risk_settings
            paper_buying_power = Decimal(str(settings.max_exposure)) if settings is not None else Decimal("0")
        self.account = PaperSimulationAccountProvider(self.clock, buying_power=paper_buying_power)
        self.audit = audit_store
        self.estop = emergency_stop
        self.store = OmsStore(self.dir / "oms.sqlite")
        self._recon_holder = _ReconHolder()
        self.gate = es.ExecutionSafetyGate(
            risk_profile=risk_profile, emergency_stop=emergency_stop, store=self.store, market_data=self.market,
            margin=self.margin, pnl=self.pnl, audit_store=audit_store,
            decision_db_path=self.dir / "decisions.sqlite", reconciliation=self._recon_holder,
            account=self.account,
        )
        self.venue = PaperVenueBroker(self.dir / "paper_venue.sqlite", clock=self.clock)
        self.rate = CentralOrderRateController(db_path=self.dir / "rate.sqlite", clock_fn=self.clock)
        self.oms = OrderManagementSystem(
            store=self.store, broker=self.venue, admission=self.gate, rate_controller=self.rate, clock=self.clock,
            broker_call_timeout_seconds=broker_call_timeout_seconds,
        )
        self.recon_store = ReconciliationStore(self.dir / "reconciliation.sqlite")
        self.read_port = self.venue.as_read_port()
        self.recon = OmsReconciliationService(
            oms=self.oms, read_port=self.read_port, store=self.recon_store, clock=self.clock,
            emergency_stop=emergency_stop, audit_store=audit_store, read_timeout_seconds=broker_call_timeout_seconds,
        )
        self._recon_holder.service = self.recon
        self.runner = ReconciliationRunner(self.recon, clock=self.clock)
        self.ledger: Any = None
        self._started = False

    # ---- lifecycle ---------------------------------------------------------

    def attach(self, ledger: Any) -> None:
        """Bind the options paper ledger: entries project into it and its exits execute through the OMS."""
        self.ledger = ledger
        self.pnl.ledger = ledger
        ledger.exit_executor = self.execute_exit

    def start(self) -> Any:
        """Stranded-order recovery and a startup reconciliation before any admission."""
        if self.ledger is None:
            raise RuntimeError("ledger_not_attached")
        run = self.runner.startup()
        self._started = True
        return run

    def tick(self) -> Any:
        return self.runner.tick()

    # ---- entry ---------------------------------------------------------------

    def _blocked(self, code: str, detail: str, *, filled: int = 0, oid: str | None = None,
                 state: str | None = None) -> GatewayAdmissionResult:
        return GatewayAdmissionResult(OUTCOME_BLOCKED, code, detail, None, filled, oid, state, False)

    def admit_entry(
        self,
        *,
        trace_id: str,
        decision: Any,
        risk_snapshot: dict[str, Any] | None,
        selected: Any,
        stop: Any,
        target: Any,
        cost_per_lot: Any,
        max_stop_age_seconds: int | None,
        now: datetime,
        paper_ledger: Any,
        underlying_as_of: datetime | None,
        underlying_price: Any = None,
    ) -> GatewayAdmissionResult:
        if not self._started:
            return self._blocked(REASON_ROUTE_NOT_STARTED, "OMS PAPER route has not completed startup reconciliation")
        if paper_ledger is not self.ledger:
            return self._blocked(REASON_LEDGER_MISMATCH, "Pipeline ledger is not the ledger bound to the OMS route")
        if risk_snapshot is None or not getattr(decision, "approved", False):
            return self._blocked("RISK_SNAPSHOT_REQUIRED", "OMS route requires an approved decision and risk snapshot")
        issues = self.projection_issues(pending_entry=entry_client_order_id(trace_id))
        if issues:
            return self._blocked(REASON_PROJECTION_INCONSISTENT, "; ".join(issues)[:300])
        contract = getattr(selected, "contract", None)
        quote = getattr(selected, "quote", None)
        if contract is None or quote is None or selected.premium_mid is None:
            return self._blocked(REASON_CONTRACT_MISSING, "Selected contract metadata or quote unavailable")

        tick = Decimal(str(contract.tick_size)) if contract.tick_size else DEFAULT_TICK
        limit = _round_to_tick(Decimal(str(selected.premium_mid)), tick, ROUND_CEILING)
        spec = es.InstrumentSpec(PAPER_EXCHANGE, contract.symbol, int(contract.lot_size), tick, None, contract.expiry)
        mid = (Decimal(str(quote.bid)) + Decimal(str(quote.ask))) / 2
        stop_at = getattr(stop, "set_at", None)
        self.market.observe(
            spec,
            es.QuoteSnapshot(Decimal(str(quote.bid)), Decimal(str(quote.ask)), mid, int(quote.volume or 0),
                             quote.quote_time, "PAPER_SIMULATION"),
            underlying_as_of,
            underlying_price=None if underlying_price is None else Decimal(str(underlying_price)),
            collector_at=underlying_as_of,
        )
        cid = entry_client_order_id(trace_id)
        request = OrderRequest(
            client_order_id=cid, intent=INTENT_ENTRY, exchange=PAPER_EXCHANGE, tradingsymbol=contract.symbol,
            side=SIDE_BUY, quantity=int(decision.quantity), order_type="LIMIT", price=limit,
            lot_size=int(contract.lot_size), strategy_ref="options_paper",
            metadata={
                "decision_id": trace_id,
                "stop_loss_price": str(stop.stop_premium),
                "stop_loss_observed_at": stop_at.isoformat() if isinstance(stop_at, datetime) else "",
            },
        )
        self.runner.ensure_fresh_for_admission()
        try:
            result = self.oms.submit(request)
        except IdempotencyConflictError as exc:
            return self._blocked(REASON_OMS_REFUSED, f"idempotency_conflict:{type(exc).__name__}")
        replay = result.outcome == OMS_DUPLICATE
        if result.outcome not in (OUTCOME_ACCEPTED, OMS_DUPLICATE) or result.order is None:
            return self._blocked(REASON_OMS_REFUSED, result.reason or result.outcome,
                                 state=result.order.state if result.order else None)
        order = self.oms.sync_order(cid).order or result.order
        if order.state != S.FILLED or order.average_price is None:
            return self._blocked(REASON_OMS_NOT_FILLED, f"order {cid} is {order.state}",
                                 filled=order.filled_qty, oid=order.broker_order_id, state=order.state)

        fill = Decimal(str(order.average_price)).quantize(Decimal("0.01"))
        projected = dataclasses.replace(
            decision, quantity=int(order.filled_qty),
            trace={**decision.trace, "entry_premium": str(fill)},
        )
        execution = {
            "route": ROUTE_NAME, "entry_client_order_id": cid, "entry_broker_order_id": order.broker_order_id,
            "entry_fill_price": str(fill), "filled_qty": int(order.filled_qty), "tick_size": str(tick),
            "lot_size": int(contract.lot_size), "expiry": contract.expiry.isoformat() if contract.expiry else None,
        }
        admitted, reason, trade_id = paper_ledger.admit(
            trace_id, projected, entry_time=now, stop=stop, target=target, cost_per_lot=cost_per_lot,
            option_type=selected.option_type, max_stop_age_seconds=max_stop_age_seconds,
            risk_snapshot=risk_snapshot, execution=execution,
        )
        if not admitted:
            if reason == "DUPLICATE_CANDIDATE":
                return GatewayAdmissionResult(OUTCOME_DUPLICATE, reason, "Trace already projected", None,
                                              int(order.filled_qty), order.broker_order_id, order.state, True)
            return self._blocked(REASON_LEDGER_REFUSED, f"ledger refused after OMS fill: {reason}",
                                 filled=int(order.filled_qty), oid=order.broker_order_id, state=order.state)
        detail = "Admitted via OMS (PAPER venue fill)" + (" after idempotent replay" if replay else "")
        return GatewayAdmissionResult(OUTCOME_ADMITTED, reason, detail, trade_id, int(order.filled_qty),
                                      order.broker_order_id, order.state, replay)

    # ---- exit ----------------------------------------------------------------

    def execute_exit(self, pos: dict[str, Any], price: Decimal, at: datetime, reason: str) -> ExitExecution | None:
        """Submit (or resume) the OMS EXIT for a ledger trade. Returns the fill, or None if not filled."""
        execution = pos.get("execution") or {}
        tick = Decimal(str(execution.get("tick_size") or DEFAULT_TICK))
        lots = int(pos["lots"])
        qty = int(pos["quantity"])
        lot_size = int(execution.get("lot_size") or (qty // lots if lots else 0))
        expiry_raw = execution.get("expiry")
        spec = es.InstrumentSpec(PAPER_EXCHANGE, pos["symbol"], lot_size, tick, None,
                                 date.fromisoformat(expiry_raw) if expiry_raw else None)
        limit = max(_round_to_tick(Decimal(str(price)), tick, ROUND_FLOOR), tick)
        self.market.observe(
            spec, es.QuoteSnapshot(Decimal(str(price)), Decimal(str(price)), Decimal(str(price)), 0, at, "PAPER_SIMULATION")
        )

        cid = None
        for attempt in range(1, MAX_EXIT_ATTEMPTS + 1):
            candidate = exit_client_order_id(pos["trade_id"], attempt)
            existing = self.store.get(candidate)
            if existing is None:
                cid = candidate
                break
            if existing.state in S.OPEN_STATES or existing.state in S.UNRESOLVED_STATES:
                existing = self.oms.sync_order(candidate).order or existing
            if existing.state == S.FILLED:
                return self._exit_result(existing, reason)
            if not existing.is_terminal:
                return None
        if cid is None:
            return None
        request = OrderRequest(
            client_order_id=cid, intent=INTENT_EXIT, exchange=PAPER_EXCHANGE, tradingsymbol=pos["symbol"],
            side=SIDE_SELL, quantity=qty, order_type="LIMIT", price=limit, lot_size=lot_size,
            strategy_ref="options_paper", metadata={"paper_trade_id": pos["trade_id"], "exit_reason": reason},
        )
        result = self.oms.submit(request)
        if result.outcome != OUTCOME_ACCEPTED or result.order is None:
            return None
        order = self.oms.sync_order(cid).order or result.order
        if order.state != S.FILLED:
            return None
        return self._exit_result(order, reason)

    @staticmethod
    def _exit_result(order: Any, reason: str) -> ExitExecution:
        fill = Decimal(str(order.average_price)).quantize(Decimal("0.01"))
        return ExitExecution(fill, {"route": ROUTE_NAME, "exit_client_order_id": order.client_order_id,
                                    "exit_broker_order_id": order.broker_order_id, "exit_fill_price": str(fill),
                                    "filled_qty": int(order.filled_qty), "exit_reason": reason})

    # ---- consistency and reporting -------------------------------------------

    def projection_issues(self, *, pending_entry: str | None = None) -> list[str]:
        """Disagreements between the ledger projection and the OMS (the authority). Empty means consistent.

        ``pending_entry`` is the entry being (re)admitted: if the OMS already filled it but the ledger write
        was lost, it is counted as projected so the idempotent replay can complete the projection.
        """
        if self.ledger is None:
            return ["ledger_not_attached"]
        issues: list[str] = []
        trades = self.ledger.repo.list_trades()
        referenced: set[str] = set()
        expected_open: dict[str, int] = {}
        pending = self.store.get(pending_entry) if pending_entry else None
        if pending is not None and pending.filled_qty > 0 and not any(
            (t.get("execution") or {}).get("entry_client_order_id") == pending_entry for t in trades
        ):
            referenced.add(pending.client_order_id)
            expected_open[pending.tradingsymbol] = int(pending.filled_qty)
        for t in trades:
            ex = t.get("execution")
            if not ex:
                if t["status"] == "OPEN":
                    issues.append(f"{t['trade_id']}: open trade has no OMS order")
                continue
            cid = ex["entry_client_order_id"]
            referenced.add(cid)
            order = self.store.get(cid)
            if order is None or order.state != S.FILLED:
                issues.append(f"{t['trade_id']}: OMS entry {cid} is {order.state if order else 'missing'}")
                continue
            if int(order.filled_qty) != int(t["quantity"]):
                issues.append(f"{t['trade_id']}: quantity {t['quantity']} != OMS fill {order.filled_qty}")
            if Decimal(str(order.average_price)).quantize(Decimal("0.01")) != Decimal(t["entry_premium"]):
                issues.append(f"{t['trade_id']}: entry premium differs from OMS fill")
            if t["status"] == "OPEN":
                expected_open[t["symbol"]] = expected_open.get(t["symbol"], 0) + int(t["quantity"])
            else:
                xe = t.get("exit_execution") or {}
                xo = self.store.get(xe.get("exit_client_order_id", "")) if xe else None
                if xo is None or xo.state != S.FILLED:
                    issues.append(f"{t['trade_id']}: closed without a filled OMS exit")
                elif Decimal(str(xo.average_price)).quantize(Decimal("0.01")) != Decimal(t["exit_premium"]):
                    issues.append(f"{t['trade_id']}: exit premium differs from OMS fill")
        for order in self.store.list_orders():
            if order.intent == INTENT_ENTRY and order.filled_qty > 0 and order.client_order_id not in referenced:
                issues.append(f"OMS fill {order.client_order_id} has no ledger trade")
        actual = {p.tradingsymbol: p.net_qty for p in self.store.positions() if p.net_qty}
        if actual != expected_open:
            issues.append(f"OMS positions {sorted(actual.items())} != ledger open {sorted(expected_open.items())}")
        return issues

    def daily_report(self, day: str) -> dict[str, Any]:
        """Ledger daily report plus OMS order/fill counts and the projection check over the same records."""
        report = dict(self.ledger.daily_report(day))
        orders = [o for o in self.store.list_orders() if o.created_at[:10] == day]
        issues = self.projection_issues()
        status = self.recon.status()
        report.update(
            execution_route=ROUTE_NAME,
            oms_orders=len(orders),
            oms_filled_orders=sum(1 for o in orders if o.state == S.FILLED),
            oms_open_positions={p.tradingsymbol: p.net_qty for p in self.store.positions() if p.net_qty},
            projection_consistent=not issues,
            projection_issues=issues,
            reconciliation_outcome=getattr(status, "outcome", None),
        )
        return report
