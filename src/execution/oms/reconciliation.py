"""OMS reconciliation: compare the OMS book with a read-only broker snapshot.

The service never places, modifies or cancels orders. Its only corrective action is
:meth:`OrderManagementSystem.sync_order`, which applies broker evidence through the OMS
transition table. Unresolved blocking discrepancies keep entries closed until a later run is
CLEAN; there is no force-clear.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable, Mapping

from src.execution.broker_models import BrokerReadSnapshot
from src.execution.oms import states as S
from src.execution.oms.reconciliation_store import (
    OUTCOME_BLOCKED,
    OUTCOME_CLEAN,
    OUTCOME_FAILED,
    SEVERITY_BLOCK,
    SEVERITY_INFO,
    Discrepancy,
    ReconciliationRun,
    ReconciliationStore,
)
from src.execution.oms.model import DEFAULT_TAG_PREFIX
from src.execution.oms.service import OrderManagementSystem
from src.execution.oms.store import OmsOrder

IST = timezone(timedelta(hours=5, minutes=30))
MARKET_CLOSE_IST = time(15, 30)
QORVEX_TAG_PREFIX = DEFAULT_TAG_PREFIX

TRIGGER_STARTUP = "SESSION_STARTUP"
TRIGGER_AFTER_UNCERTAIN = "AFTER_UNCERTAIN"
TRIGGER_PERIODIC = "PERIODIC"
TRIGGER_AFTER_RESUME = "AFTER_RESUME"
TRIGGER_BEFORE_ADMISSION = "BEFORE_ADMISSION_AFTER_DISCREPANCY"
TRIGGER_END_OF_DAY = "END_OF_DAY"

LOCAL_ORDER_MISSING_FROM_BROKER = "LOCAL_ORDER_MISSING_FROM_BROKER"
UNKNOWN_QORVEX_TAGGED_ORDER = "UNKNOWN_QORVEX_TAGGED_ORDER"
UNMANAGED_BROKER_ORDER = "UNMANAGED_BROKER_ORDER"
TAG_COLLISION = "TAG_COLLISION"
DUPLICATE_BROKER_ORDER_ID = "DUPLICATE_BROKER_ORDER_ID"
ORDER_STATE_MISMATCH = "ORDER_STATE_MISMATCH"
UNCERTAIN_UNRESOLVED_TIMEOUT = "UNCERTAIN_UNRESOLVED_TIMEOUT"
TRADE_MISSING_LOCALLY = "TRADE_MISSING_LOCALLY"
TRADE_UNKNOWN_AT_BROKER = "TRADE_UNKNOWN_AT_BROKER"
TRADE_FIELD_MISMATCH = "TRADE_FIELD_MISMATCH"
DUPLICATE_BROKER_TRADE = "DUPLICATE_BROKER_TRADE"
POSITION_MISMATCH = "POSITION_MISMATCH"
UNMANAGED_BROKER_POSITION = "UNMANAGED_BROKER_POSITION"
INCOMPLETE_BROKER_SNAPSHOT = "INCOMPLETE_BROKER_SNAPSHOT"
ESTOP_INTEGRITY = "ESTOP_INTEGRITY"
OMS_EVENT_CHAIN_BROKEN = "OMS_EVENT_CHAIN_BROKEN"
AUDIT_CHAIN_BROKEN = "AUDIT_CHAIN_BROKEN"
RECON_CHAIN_BROKEN = "RECON_CHAIN_BROKEN"
DAY_ORDER_OPEN_AFTER_CLOSE = "DAY_ORDER_OPEN_AFTER_CLOSE"
SYNC_FAILED = "SYNC_FAILED"
RECONCILIATION_ERROR = "RECONCILIATION_ERROR"

_BROKER_TERMINAL = {"COMPLETE", "REJECTED", "CANCELLED"}
_EXPECTED_OMS = {
    "COMPLETE": {S.FILLED},
    "REJECTED": {S.REJECTED},
    "CANCELLED": {S.CANCELLED, S.EXPIRED},
}
_WORKING_OMS = {S.ACKED, S.PARTIAL, S.PENDING_MODIFY, S.PENDING_CANCEL}


@dataclass(frozen=True)
class ReconciliationStatus:
    outcome: str | None
    finished_at: datetime | None
    blocking_codes: tuple[str, ...]
    broker_positions: Mapping[str, int]
    mismatched_symbols: tuple[str, ...]

    def age_seconds(self, now: datetime) -> float | None:
        return None if self.finished_at is None else (now - self.finished_at).total_seconds()


class OmsReconciliationService:
    def __init__(
        self,
        *,
        oms: OrderManagementSystem,
        read_port: Any,
        store: ReconciliationStore,
        clock: Callable[[], datetime] | None = None,
        emergency_stop: Any = None,
        audit_store: Any = None,
        uncertain_max_age_seconds: float = 120.0,
        read_timeout_seconds: float = 10.0,
    ) -> None:
        if oms is None or read_port is None or store is None:
            raise ValueError("reconciliation_dependencies_missing")
        self._oms = oms
        self._read = read_port
        self._store = store
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._estop = emergency_stop
        self._audit = audit_store
        self._uncertain_max_age = float(uncertain_max_age_seconds)
        self._read_timeout = float(read_timeout_seconds)
        self._lock = threading.Lock()

    @property
    def store(self) -> ReconciliationStore:
        return self._store

    # ------------------------------------------------------------- status

    def reconciliation_status(self) -> ReconciliationStatus:
        return self.status()

    def status(self) -> ReconciliationStatus:
        try:
            run = self._store.latest()
            chain = self._store.verify_chain()
        except Exception:  # noqa: BLE001
            return ReconciliationStatus(OUTCOME_FAILED, None, (RECONCILIATION_ERROR,), {}, ())
        if run is None:
            return ReconciliationStatus(None, None, (), {}, ())
        codes = run.blocking_codes + ((RECON_CHAIN_BROKEN,) if chain else ())
        outcome = OUTCOME_BLOCKED if chain and run.outcome == OUTCOME_CLEAN else run.outcome
        return ReconciliationStatus(
            outcome=outcome,
            finished_at=datetime.fromisoformat(run.finished_at),
            blocking_codes=codes,
            broker_positions=dict(run.summary.get("broker_positions", {})),
            mismatched_symbols=tuple(run.summary.get("mismatched_symbols", ())),
        )

    # ---------------------------------------------------------------- run

    def _fetch(self) -> BrokerReadSnapshot:
        box: dict[str, Any] = {}

        def work() -> None:
            try:
                box["snap"] = self._read.fetch_snapshot()
            except BaseException as exc:  # noqa: BLE001
                box["err"] = exc

        worker = threading.Thread(target=work, name="recon-read", daemon=True)
        worker.start()
        worker.join(self._read_timeout)
        if worker.is_alive():
            return BrokerReadSnapshot.incomplete("read_timeout")
        if "err" in box:
            return BrokerReadSnapshot.incomplete(f"read_error:{type(box['err']).__name__}")
        snap = box.get("snap")
        if not isinstance(snap, BrokerReadSnapshot):
            return BrokerReadSnapshot.incomplete("read_invalid_payload")
        return snap

    def run(self, trigger: str) -> ReconciliationRun:
        with self._lock:
            started = self._clock()
            try:
                discrepancies, summary, complete = self._reconcile(trigger)
                outcome = OUTCOME_BLOCKED if any(d.blocking for d in discrepancies) else OUTCOME_CLEAN
            except Exception as exc:  # noqa: BLE001
                discrepancies = [Discrepancy(RECONCILIATION_ERROR, SEVERITY_BLOCK, local_value=type(exc).__name__)]
                summary, complete, outcome = {}, False, OUTCOME_FAILED
            run = ReconciliationRun(
                run_id=uuid.uuid4().hex,
                trigger=trigger,
                started_at=started.isoformat(),
                finished_at=self._clock().isoformat(),
                snapshot_complete=complete,
                outcome=outcome,
                summary=summary,
                discrepancies=tuple(discrepancies),
            )
            run = self._store.append(run)
            self._audit_run(run)
            return run

    def _audit_run(self, run: ReconciliationRun) -> None:
        if self._audit is None:
            return
        self._audit.append_event(
            event_type="COMPLIANCE_DECISION",
            source="oms_reconciliation",
            actor="SYSTEM",
            correlation_id=run.run_id,
            occurred_at=datetime.fromisoformat(run.finished_at),
            payload={
                "control": "RECONCILIATION",
                "trigger": run.trigger,
                "outcome": run.outcome,
                "snapshot_complete": run.snapshot_complete,
                "blocking_codes": list(run.blocking_codes),
                "discrepancy_count": len(run.discrepancies),
                "run_hash": run.run_hash,
            },
        )

    # ----------------------------------------------------------- compare

    def _integrity(self) -> list[Discrepancy]:
        out: list[Discrepancy] = []
        if self._estop is not None:
            issues = self._estop.verify_integrity()
            if issues:
                out.append(Discrepancy(ESTOP_INTEGRITY, SEVERITY_BLOCK, local_value=";".join(issues)[:200]))
        chain = self._oms.store.verify_event_chain()
        if chain:
            out.append(Discrepancy(OMS_EVENT_CHAIN_BROKEN, SEVERITY_BLOCK, local_value=";".join(chain)[:200]))
        if self._audit is not None:
            report = self._audit.verify_integrity()
            if not report.valid:
                out.append(Discrepancy(AUDIT_CHAIN_BROKEN, SEVERITY_BLOCK, local_value=";".join(report.issues)[:200]))
        chain = self._store.verify_chain()
        if chain:
            out.append(Discrepancy(RECON_CHAIN_BROKEN, SEVERITY_BLOCK, local_value=";".join(chain)[:200]))
        return out

    def _sync(self, order: OmsOrder) -> tuple[OmsOrder, str | None]:
        try:
            res = self._oms.sync_order(order.client_order_id)
        except Exception as exc:  # noqa: BLE001
            return self._oms.store.get(order.client_order_id) or order, f"{type(exc).__name__}:{str(exc)[:120]}"
        return res.order or order, None

    @staticmethod
    def _consistent(order: OmsOrder, broker_status: str, broker_filled: int) -> bool:
        if order.filled_qty != broker_filled:
            return False
        if broker_status in _BROKER_TERMINAL:
            return order.state in _EXPECTED_OMS[broker_status]
        return order.state in _WORKING_OMS

    def _reconcile(self, trigger: str) -> tuple[list[Discrepancy], dict[str, Any], bool]:
        out = self._integrity()
        snap = self._fetch()
        summary: dict[str, Any] = {"trigger": trigger}
        if not snap.complete:
            out.append(Discrepancy(INCOMPLETE_BROKER_SNAPSHOT, SEVERITY_BLOCK, broker_value=snap.detail[:200]))
            summary["snapshot_detail"] = snap.detail[:200]
            return out, summary, False

        store = self._oms.store
        now = self._clock()
        session = now.astimezone(IST).date()

        by_tag: dict[str, list[Any]] = {}
        by_id: dict[str, list[Any]] = {}
        for bo in snap.orders:
            by_tag.setdefault(bo.client_order_id or "", []).append(bo)
            by_id.setdefault(bo.broker_order_id, []).append(bo)
        for oid, views in by_id.items():
            if len(views) > 1:
                out.append(Discrepancy(DUPLICATE_BROKER_ORDER_ID, SEVERITY_BLOCK, broker_order_id=oid))
        for tag, views in by_tag.items():
            if tag and len(views) > 1:
                out.append(Discrepancy(TAG_COLLISION, SEVERITY_BLOCK, tag=tag, broker_value=str(len(views))))

        matched_broker_ids: set[str] = set()
        mismatched_symbols: set[str] = set()
        for order in store.list_orders():
            views = by_tag.get(order.broker_tag) or (by_id.get(order.broker_order_id or "") or [])
            if order.state == S.AUTHORISED:
                continue
            if not views:
                if order.is_terminal:
                    earlier_session = datetime.fromisoformat(order.updated_at).astimezone(IST).date() < session
                    if not earlier_session and (order.broker_order_id or order.filled_qty):
                        out.append(Discrepancy(
                            LOCAL_ORDER_MISSING_FROM_BROKER, SEVERITY_BLOCK, client_order_id=order.client_order_id,
                            tag=order.broker_tag, tradingsymbol=order.tradingsymbol, local_value=order.state,
                        ))
                    continue
                order, err = self._sync(order) if order.state in S.UNRESOLVED_STATES else (order, None)
                out.append(Discrepancy(
                    LOCAL_ORDER_MISSING_FROM_BROKER, SEVERITY_BLOCK, client_order_id=order.client_order_id,
                    tag=order.broker_tag, tradingsymbol=order.tradingsymbol, local_value=order.state,
                    resolution=err,
                ))
                self._check_uncertain_age(order, now, out)
                continue
            bo = views[0]
            matched_broker_ids.add(bo.broker_order_id)
            if self._consistent(order, bo.status, int(bo.filled_quantity)):
                continue
            before = order.state
            order, err = self._sync(order)
            if err is None and self._consistent(order, bo.status, int(bo.filled_quantity)):
                out.append(Discrepancy(
                    ORDER_STATE_MISMATCH, SEVERITY_INFO, client_order_id=order.client_order_id,
                    broker_order_id=bo.broker_order_id, tag=order.broker_tag, tradingsymbol=order.tradingsymbol,
                    local_value=before, broker_value=bo.status, auto_resolved=True, resolution=f"synced:{order.state}",
                ))
                continue
            mismatched_symbols.add(order.tradingsymbol)
            out.append(Discrepancy(
                SYNC_FAILED if err else ORDER_STATE_MISMATCH, SEVERITY_BLOCK, client_order_id=order.client_order_id,
                broker_order_id=bo.broker_order_id, tag=order.broker_tag, tradingsymbol=order.tradingsymbol,
                local_value=f"{order.state}/{order.filled_qty}", broker_value=f"{bo.status}/{bo.filled_quantity}",
                resolution=err,
            ))
            self._check_uncertain_age(order, now, out)

        for bo in snap.orders:
            if bo.broker_order_id in matched_broker_ids:
                continue
            tag = bo.client_order_id or ""
            if tag.startswith(QORVEX_TAG_PREFIX):
                out.append(Discrepancy(
                    UNKNOWN_QORVEX_TAGGED_ORDER, SEVERITY_BLOCK, broker_order_id=bo.broker_order_id, tag=tag,
                    tradingsymbol=bo.tradingsymbol, broker_value=bo.status,
                ))
            else:
                working = bo.status not in _BROKER_TERMINAL
                out.append(Discrepancy(
                    UNMANAGED_BROKER_ORDER, SEVERITY_BLOCK if working else SEVERITY_INFO,
                    broker_order_id=bo.broker_order_id, tag=tag or None, tradingsymbol=bo.tradingsymbol,
                    broker_value=bo.status,
                ))

        out.extend(self._compare_trades(snap, mismatched_symbols, session))
        positions, pos_disc = self._compare_positions(snap, mismatched_symbols)
        out.extend(pos_disc)

        if trigger == TRIGGER_END_OF_DAY and now.astimezone(IST).time() >= MARKET_CLOSE_IST:
            for order in store.list_orders(S.OPEN_STATES):
                if order.validity == "DAY":
                    out.append(Discrepancy(
                        DAY_ORDER_OPEN_AFTER_CLOSE, SEVERITY_BLOCK, client_order_id=order.client_order_id,
                        tradingsymbol=order.tradingsymbol, local_value=order.state,
                    ))

        summary.update(
            broker_orders=len(snap.orders),
            broker_trades=len(snap.trades),
            oms_orders=len(store.list_orders()),
            broker_positions=positions,
            mismatched_symbols=sorted(mismatched_symbols),
        )
        return out, summary, True

    def _check_uncertain_age(self, order: OmsOrder, now: datetime, out: list[Discrepancy]) -> None:
        if order.state not in S.UNRESOLVED_STATES:
            return
        age = (now - datetime.fromisoformat(order.updated_at)).total_seconds()
        if age > self._uncertain_max_age:
            out.append(Discrepancy(
                UNCERTAIN_UNRESOLVED_TIMEOUT, SEVERITY_BLOCK, client_order_id=order.client_order_id,
                tag=order.broker_tag, tradingsymbol=order.tradingsymbol, local_value=f"{order.state}:{int(age)}s",
            ))

    def _compare_trades(self, snap: BrokerReadSnapshot, mismatched: set[str], session) -> list[Discrepancy]:
        """The broker trade book covers the current session only; earlier local trades are not compared."""
        out: list[Discrepancy] = []
        store = self._oms.store
        local_all = {t.trade_id: t for t in store.trades()}
        local = {tid: t for tid, t in local_all.items() if t.fill_timestamp.astimezone(IST).date() >= session}
        seen: dict[str, Any] = {}
        for bt in snap.trades:
            if bt.trade_id in seen:
                out.append(Discrepancy(DUPLICATE_BROKER_TRADE, SEVERITY_BLOCK, trade_id=bt.trade_id,
                                       broker_order_id=bt.broker_order_id, tradingsymbol=bt.tradingsymbol))
                mismatched.add(bt.tradingsymbol)
                continue
            seen[bt.trade_id] = bt
            owner = store.get_by_broker_order_id(bt.broker_order_id)
            if owner is None:
                continue
            lt = local_all.get(bt.trade_id)
            if lt is None:
                out.append(Discrepancy(TRADE_MISSING_LOCALLY, SEVERITY_BLOCK, client_order_id=owner.client_order_id,
                                       trade_id=bt.trade_id, broker_order_id=bt.broker_order_id,
                                       tradingsymbol=bt.tradingsymbol, broker_value=str(bt.quantity)))
                mismatched.add(bt.tradingsymbol)
                continue
            if (int(lt.quantity) != int(bt.quantity) or Decimal(str(lt.price)) != Decimal(str(bt.average_price))
                    or lt.tradingsymbol != bt.tradingsymbol or lt.broker_order_id != bt.broker_order_id):
                out.append(Discrepancy(TRADE_FIELD_MISMATCH, SEVERITY_BLOCK, client_order_id=owner.client_order_id,
                                       trade_id=bt.trade_id, tradingsymbol=bt.tradingsymbol,
                                       local_value=f"{lt.quantity}@{lt.price}",
                                       broker_value=f"{bt.quantity}@{bt.average_price}"))
                mismatched.add(bt.tradingsymbol)
        for tid, lt in local.items():
            if tid not in seen:
                out.append(Discrepancy(TRADE_UNKNOWN_AT_BROKER, SEVERITY_BLOCK, trade_id=tid,
                                       broker_order_id=lt.broker_order_id, tradingsymbol=lt.tradingsymbol,
                                       local_value=str(lt.quantity)))
                mismatched.add(lt.tradingsymbol)
        return out

    def _compare_positions(self, snap: BrokerReadSnapshot, mismatched: set[str]) -> tuple[dict[str, int], list[Discrepancy]]:
        out: list[Discrepancy] = []
        store = self._oms.store
        broker: dict[tuple[str, str], int] = {}
        for p in snap.positions:
            key = (p.exchange, p.tradingsymbol)
            broker[key] = broker.get(key, 0) + int(p.quantity)
        local = {(p.exchange, p.tradingsymbol): p.net_qty for p in store.positions()}
        managed = {(o.exchange, o.tradingsymbol) for o in store.list_orders()}
        for key in sorted(set(broker) | set(local)):
            b, lq = broker.get(key, 0), local.get(key, 0)
            if b == lq:
                continue
            if key not in managed and lq == 0:
                out.append(Discrepancy(UNMANAGED_BROKER_POSITION, SEVERITY_BLOCK, tradingsymbol=key[1],
                                       broker_value=str(b)))
            else:
                out.append(Discrepancy(POSITION_MISMATCH, SEVERITY_BLOCK, tradingsymbol=key[1],
                                       local_value=str(lq), broker_value=str(b)))
            mismatched.add(key[1])
        return {f"{k[0]}:{k[1]}": v for k, v in broker.items() if v}, out
