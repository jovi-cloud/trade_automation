"""Execution gateway: authorisation → ledger → adapter (R1.1).

Enforces idempotent submit, UNCERTAIN blocking, reconciliation mismatch gate,
and keeps REAL broker execution unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import threading
from typing import Any, Mapping

from src.execution.authorisation import (
    AuthorisationError,
    OrderAuthorisation,
    build_order_authorisation,
)
from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    assert_not_real_broker_adapter,
    broker_execution_status,
    execution_mode,
    real_execution_refused_reason,
)
from src.execution.ledger import (
    STATE_AUTHORISED,
    STATE_UNCERTAIN,
    BrokerOrderLedger,
    BrokerOrderRecord,
    LedgerError,
)
from src.execution.port import BrokerSubmitResult, ExecutionPort


class ExecutionGatewayError(RuntimeError):
    """Gateway refused submit or could not apply broker result."""


class AdmissionBlocked(ExecutionGatewayError):
    """New admissions blocked by UNCERTAIN orders or reconciliation mismatch."""


@dataclass(frozen=True)
class GatewaySubmitOutcome:
    record: BrokerOrderRecord
    result: BrokerSubmitResult | None
    idempotent_replay: bool


_RATE_CONTROLLERS_LOCK = threading.Lock()
_CENTRAL_RATE_CONTROLLERS: dict[str, Any] = {}


def _get_central_rate_controller(db_path: Path | None, audit_store: Any | None) -> Any:
    from src.compliance.rate_control import CentralOrderRateController

    key = str(db_path.resolve()) if db_path is not None else "__IN_MEMORY_CENTRAL__"
    with _RATE_CONTROLLERS_LOCK:
        ctrl = _CENTRAL_RATE_CONTROLLERS.get(key)
        if ctrl is None:
            ctrl = CentralOrderRateController(db_path=db_path, audit_store=audit_store)
            _CENTRAL_RATE_CONTROLLERS[key] = ctrl
        return ctrl


class ExecutionGateway:
    """Single entry for authorised submits through an ExecutionPort adapter."""

    def __init__(
        self,
        ledger: BrokerOrderLedger,
        adapter: ExecutionPort,
        *,
        audit_store: Any | None = None,
        governance_registry: Any | None = None,
        strategy_version_id: str | None = None,
        require_governance: bool = False,
        rate_controller: Any | None = None,
        require_rate_control: bool = True,
        require_algo_identification: bool = False,
        emergency_stop: Any | None = None,
        static_ip_verifier: Any | None = None,
        require_static_ip: bool = False,
    ) -> None:
        assert_not_real_broker_adapter(type(adapter).__name__)
        if REAL_EXECUTION_AVAILABLE:
            raise ExecutionGatewayError(real_execution_refused_reason())
        if broker_execution_status() != "disabled":
            raise ExecutionGatewayError(real_execution_refused_reason())
        if execution_mode() != "PAPER":
            # R1.1 allows PAPER adapter and MockKiteAdapter under PAPER mode only.
            raise ExecutionGatewayError("execution_mode_must_remain_PAPER")
        self._ledger = ledger
        self._adapter = adapter
        if audit_store is not None:
            self._audit = audit_store
        elif getattr(ledger, "path", None) is not None:
            from src.compliance.audit_trail import AuditTrailStore, default_audit_db_path

            self._audit = AuditTrailStore(default_audit_db_path(ledger.path))
        else:
            self._audit = None
        self._governance = governance_registry
        self._strategy_version_id = strategy_version_id
        self._require_governance = bool(require_governance)
        if rate_controller is not None:
            self._rate_controller = rate_controller
        else:
            rc_path = (
                Path(ledger.path).parent / "rate_control.sqlite"
                if getattr(ledger, "path", None) is not None
                else None
            )
            self._rate_controller = _get_central_rate_controller(rc_path, self._audit)
        self._require_rate_control = bool(require_rate_control)
        self._require_algo_identification = bool(require_algo_identification)
        if emergency_stop is not None:
            self._emergency_stop = emergency_stop
        elif getattr(ledger, "path", None) is not None:
            from src.compliance.emergency_stop import EmergencyStopController

            self._emergency_stop = EmergencyStopController(
                Path(ledger.path).parent / "emergency_stop.sqlite",
                audit_store=self._audit,
            )
        else:
            self._emergency_stop = None
        self._static_ip_verifier = static_ip_verifier
        self._require_static_ip = bool(require_static_ip)

    @classmethod
    def for_future_live(
        cls,
        ledger: BrokerOrderLedger,
        adapter: ExecutionPort,
        *,
        live_readiness: Any,
        audit_store: Any,
        governance_registry: Any,
        strategy_version_id: str,
        rate_controller: Any,
        emergency_stop: Any,
        static_ip_verifier: Any,
    ) -> "ExecutionGateway":
        """Fail-closed constructor for a future LIVE gateway configuration.

        Enforces all compliance, governance, algo-ID, rate, emergency-stop, and
        static-IP controls while still respecting REAL_EXECUTION_AVAILABLE=False.
        """
        from src.compliance.live_readiness import assert_live_readiness

        assert_live_readiness(live_readiness)
        if audit_store is None:
            raise ExecutionGatewayError("future_live_requires_audit_store")
        if governance_registry is None or not strategy_version_id:
            raise ExecutionGatewayError("future_live_requires_governance")
        if rate_controller is None:
            raise ExecutionGatewayError("future_live_requires_rate_controller")
        if emergency_stop is None:
            raise ExecutionGatewayError("future_live_requires_emergency_stop")
        if static_ip_verifier is None:
            raise ExecutionGatewayError("future_live_requires_static_ip_verifier")
        return cls(
            ledger,
            adapter,
            audit_store=audit_store,
            governance_registry=governance_registry,
            strategy_version_id=strategy_version_id,
            require_governance=True,
            rate_controller=rate_controller,
            require_rate_control=True,
            require_algo_identification=True,
            emergency_stop=emergency_stop,
            static_ip_verifier=static_ip_verifier,
            require_static_ip=True,
        )

    @property
    def adapter_name(self) -> str:
        return getattr(self._adapter, "name", type(self._adapter).__name__)

    def ensure_admissions_allowed(self) -> None:
        blocked, reason = self._ledger.admissions_blocked()
        if blocked:
            raise AdmissionBlocked(reason or "admissions_blocked")

    def build_authorisation(self, **kwargs: Any) -> OrderAuthorisation:
        """Delegate to build_order_authorisation (deterministic only)."""
        return build_order_authorisation(**kwargs)

    def submit(
        self,
        auth: OrderAuthorisation,
        *,
        now: datetime | None = None,
    ) -> GatewaySubmitOutcome:
        """Record AUTHORISED, submit once, persist broker-like state.

        Duplicate client_order_id with the same fingerprint returns the existing
        record without a second adapter.submit call.
        """
        if REAL_EXECUTION_AVAILABLE or broker_execution_status() != "disabled":
            raise ExecutionGatewayError(real_execution_refused_reason())
        if self._emergency_stop is not None:
            try:
                self._emergency_stop.assert_admissions_allowed()
            except Exception as error:  # noqa: BLE001
                raise ExecutionGatewayError(f"emergency_stop_refused:{error}") from error

        if self._static_ip_verifier is not None:
            ip_res = self._static_ip_verifier.verify(correlation_id=auth.client_order_id)
            if not ip_res.ready:
                raise ExecutionGatewayError(f"static_ip_refused:{ip_res.reason}")
        elif self._require_static_ip:
            raise ExecutionGatewayError("static_ip_verifier_required")

        try:
            auth.assert_usable(now=now)
        except AuthorisationError as error:
            raise ExecutionGatewayError(str(error)) from error

        existing = self._ledger.get(auth.client_order_id)
        if existing is not None:
            if existing.fingerprint != auth.fingerprint:
                raise ExecutionGatewayError(
                    "idempotency_conflict:client_order_id_payload_mismatch"
                )
            # Already accepted/submitted: never call the adapter again.
            if existing.state != STATE_AUTHORISED:
                return GatewaySubmitOutcome(
                    record=existing,
                    result=None,
                    idempotent_replay=True,
                )

        if self._require_governance or self._governance is not None:
            if self._governance is None or not self._strategy_version_id:
                raise ExecutionGatewayError("governance_version_required")
            try:
                self._governance.assert_live_eligible(self._strategy_version_id)
            except Exception as error:  # noqa: BLE001
                raise ExecutionGatewayError(f"governance_refused:{error}") from error

        # New client_order_id (or still AUTHORISED only) — block if ledger is unsafe.
        blocked, reason = self._ledger.admissions_blocked()
        if blocked and existing is None:
            raise AdmissionBlocked(reason or "admissions_blocked")

        try:
            record = self._ledger.record_authorised(auth)
        except LedgerError as error:
            raise ExecutionGatewayError(f"ledger_persist_failed:{error}") from error

        if record.state != STATE_AUTHORISED:
            return GatewaySubmitOutcome(record=record, result=None, idempotent_replay=True)

        # P4: Algo identification validation before broker submission.
        algo_payload_fields: dict[str, Any] | None = None
        ident = getattr(auth, "order_identification", None)
        if self._require_algo_identification:
            if ident is None:
                raise ExecutionGatewayError("algo_identification_required")
            try:
                algo_payload_fields = ident.to_broker_payload_fields()
            except Exception as error:  # noqa: BLE001
                raise ExecutionGatewayError(f"algo_identification_refused:{error}") from error
        elif ident is not None and hasattr(ident, "to_audit_dict"):
            algo_payload_fields = ident.to_audit_dict()

        # P3: Centralised calendar-clock-second rate control before broker submission.
        rate_dec_dict: dict[str, Any] | None = None
        if self._require_rate_control:
            if self._rate_controller is None:
                raise ExecutionGatewayError("rate_controller_unavailable")
            rate_dec = self._rate_controller.check_and_consume(
                exchange=auth.exchange,
                correlation_id=auth.client_order_id,
                now=now,
            )
            rate_dec_dict = {
                "allowed": rate_dec.allowed,
                "exchange": rate_dec.exchange,
                "calendar_second": rate_dec.calendar_second,
                "request_count": rate_dec.request_count,
                "effective_limit": rate_dec.effective_limit,
                "remaining_capacity": rate_dec.remaining_capacity,
                "reason": rate_dec.reason,
            }
            if not rate_dec.allowed:
                raise ExecutionGatewayError(f"rate_limit_refused:{rate_dec.reason}")

        if self._audit is not None:
            try:
                self._audit.append_event(
                    event_type="EXECUTION_AUTHORISATION",
                    source="execution_gateway",
                    actor="SYSTEM",
                    correlation_id=auth.client_order_id,
                    payload={
                        "authorisation_id": auth.authorisation_id,
                        "contract_id": auth.contract_id,
                        "order_type": auth.order_type,
                        "quantity": auth.quantity,
                        "fingerprint": auth.fingerprint,
                        "strategy_version_id": self._strategy_version_id,
                        "order_identification": algo_payload_fields,
                        "rate_control": rate_dec_dict,
                    },
                )
            except Exception as error:  # noqa: BLE001
                raise ExecutionGatewayError(f"audit_persist_failed:{error}") from error

        if self._emergency_stop is not None:
            try:
                self._emergency_stop.assert_admissions_allowed()
            except Exception as error:  # noqa: BLE001
                raise ExecutionGatewayError(f"emergency_stop_refused:{error}") from error

        try:
            self._ledger.mark_submitted(auth.client_order_id)
        except LedgerError as error:
            raise ExecutionGatewayError(f"ledger_submit_mark_failed:{error}") from error

        try:
            result = self._adapter.submit(auth)
        except TimeoutError as error:
            uncertain = self._ledger.mark_uncertain(
                auth.client_order_id, detail=f"timeout:{error}"
            )
            return GatewaySubmitOutcome(
                record=uncertain,
                result=BrokerSubmitResult(
                    state=STATE_UNCERTAIN,
                    detail=f"timeout:{error}",
                ),
                idempotent_replay=False,
            )
        except Exception as error:  # noqa: BLE001 - class name only into ledger
            # Malformed / adapter failure → UNCERTAIN (do not blind retry).
            uncertain = self._ledger.mark_uncertain(
                auth.client_order_id,
                detail=f"adapter_error:{type(error).__name__}",
            )
            return GatewaySubmitOutcome(
                record=uncertain,
                result=BrokerSubmitResult(
                    state=STATE_UNCERTAIN,
                    detail=f"adapter_error:{type(error).__name__}",
                ),
                idempotent_replay=False,
            )

        try:
            updated = self._apply_result(auth.client_order_id, result)
        except LedgerError as error:
            # Persistence / validation failure after broker-like response → UNCERTAIN.
            # Do not blind-resubmit; return UNCERTAIN so callers can reconcile.
            uncertain = self._ledger.mark_uncertain(
                auth.client_order_id,
                detail=f"ledger_apply_failed:{error}",
            )
            return GatewaySubmitOutcome(
                record=uncertain,
                result=BrokerSubmitResult(
                    state=STATE_UNCERTAIN,
                    detail=f"ledger_apply_failed:{type(error).__name__}",
                ),
                idempotent_replay=False,
            )

        if self._audit is not None:
            self._audit.append_event(
                event_type="ORDER_TRADE_LIFECYCLE",
                source="execution_gateway",
                actor=self.adapter_name,
                correlation_id=auth.client_order_id,
                payload={
                    "state": updated.state,
                    "filled_qty": updated.filled_qty,
                    "adapter": self.adapter_name,
                },
            )

        return GatewaySubmitOutcome(
            record=updated, result=result, idempotent_replay=False
        )

    def _admit_order_mutation(
        self,
        *,
        client_order_id: str,
        exchange: str,
        request_type: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Centralised rate-control + safety-gate boundary for MODIFY and CANCEL."""
        if REAL_EXECUTION_AVAILABLE or broker_execution_status() != "disabled":
            raise ExecutionGatewayError(real_execution_refused_reason())
        if self._emergency_stop is not None:
            try:
                self._emergency_stop.assert_admissions_allowed()
            except Exception as error:  # noqa: BLE001
                raise ExecutionGatewayError(f"emergency_stop_refused:{error}") from error

        if self._static_ip_verifier is not None:
            ip_res = self._static_ip_verifier.verify(correlation_id=client_order_id)
            if not ip_res.ready:
                raise ExecutionGatewayError(f"static_ip_refused:{ip_res.reason}")
        elif self._require_static_ip:
            raise ExecutionGatewayError("static_ip_verifier_required")
        if self._require_governance or self._governance is not None:
            if self._governance is None or not self._strategy_version_id:
                raise ExecutionGatewayError("governance_version_required")
            try:
                self._governance.assert_live_eligible(self._strategy_version_id)
            except Exception as error:  # noqa: BLE001
                raise ExecutionGatewayError(f"governance_refused:{error}") from error
        if self._require_rate_control:
            if self._rate_controller is None:
                raise ExecutionGatewayError("rate_controller_unavailable")
            rate_dec = self._rate_controller.check_and_consume(
                exchange=exchange,
                correlation_id=client_order_id,
                now=now,
                request_type=request_type,
            )
            if not rate_dec.allowed:
                raise ExecutionGatewayError(f"rate_limit_refused:{rate_dec.reason}")
            if self._emergency_stop is not None:
                try:
                    self._emergency_stop.assert_admissions_allowed()
                except Exception as error:  # noqa: BLE001
                    raise ExecutionGatewayError(f"emergency_stop_refused:{error}") from error
            return {
                "allowed": rate_dec.allowed,
                "request_type": rate_dec.request_type,
                "exchange": rate_dec.exchange,
                "calendar_second": rate_dec.calendar_second,
                "minute_count": rate_dec.minute_count,
                "daily_count": rate_dec.daily_count,
            }
        return {"allowed": True, "request_type": request_type}

    def admit_modify_order(
        self,
        *,
        client_order_id: str,
        exchange: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Check central rate control for order modification (still blocked for live broker)."""
        return self._admit_order_mutation(
            client_order_id=client_order_id,
            exchange=exchange,
            request_type="MODIFY",
            now=now,
        )

    def admit_cancel_order(
        self,
        *,
        client_order_id: str,
        exchange: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Check central rate control for order cancellation (still blocked for live broker)."""
        return self._admit_order_mutation(
            client_order_id=client_order_id,
            exchange=exchange,
            request_type="CANCEL",
            now=now,
        )

    def _apply_result(
        self, client_order_id: str, result: BrokerSubmitResult
    ) -> BrokerOrderRecord:
        avg = (
            None
            if result.average_fill_price is None
            else str(result.average_fill_price)
        )
        if result.state == STATE_UNCERTAIN:
            return self._ledger.mark_uncertain(
                client_order_id, detail=result.detail or "uncertain"
            )
        return self._ledger.apply_broker_update(
            client_order_id,
            new_state=result.state,
            broker_order_id=result.broker_order_id,
            filled_qty=result.filled_qty,
            average_fill_price=avg,
            broker_payload={
                "detail": result.detail,
                "raw": dict(result.raw),
            },
        )

    def mark_timeout_uncertain(self, client_order_id: str, *, detail: str = "timeout") -> BrokerOrderRecord:
        """Explicit timeout path: UNCERTAIN, never blind resubmit."""
        return self._ledger.mark_uncertain(client_order_id, detail=detail)

    def report_reconciliation(
        self,
        *,
        software_open_qty_by_contract: Mapping[str, int],
        broker_open_qty_by_contract: Mapping[str, int],
    ) -> bool:
        """Compare software vs broker open quantities. Mismatch blocks admissions."""
        soft = {str(k): int(v) for k, v in software_open_qty_by_contract.items()}
        brok = {str(k): int(v) for k, v in broker_open_qty_by_contract.items()}
        keys = set(soft) | set(brok)
        mismatches = []
        for key in sorted(keys):
            if soft.get(key, 0) != brok.get(key, 0):
                mismatches.append(
                    f"{key}:software={soft.get(key, 0)}:broker={brok.get(key, 0)}"
                )
        if mismatches:
            self._ledger.set_reconciliation_mismatch(True, ";".join(mismatches))
            return False
        self._ledger.clear_reconciliation_mismatch()
        return True

    def status(self) -> dict[str, Any]:
        blocked, reason = self._ledger.admissions_blocked()
        return {
            "execution_mode": execution_mode(),
            "broker_execution": broker_execution_status(),
            "real_execution_available": REAL_EXECUTION_AVAILABLE,
            "adapter": self.adapter_name,
            "admissions_blocked": blocked,
            "block_reason": reason,
            "uncertain_orders": sum(
                1 for r in self._ledger.list_orders() if r.state == STATE_UNCERTAIN
            ),
            "orders_placed_live": 0,
        }
