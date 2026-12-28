"""Trigger policy for OMS reconciliation (engine process only).

The runner owns *when* reconciliation happens; :class:`OmsReconciliationService` owns *what* it
checks. Entries stay closed until a startup run is CLEAN.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from src.execution.oms import states as S
from src.execution.oms.reconciliation import (
    IST,
    MARKET_CLOSE_IST,
    TRIGGER_AFTER_RESUME,
    TRIGGER_AFTER_UNCERTAIN,
    TRIGGER_BEFORE_ADMISSION,
    TRIGGER_END_OF_DAY,
    TRIGGER_PERIODIC,
    TRIGGER_STARTUP,
    OmsReconciliationService,
    ReconciliationStatus,
)
from src.execution.oms.reconciliation_store import OUTCOME_CLEAN, ReconciliationRun


@dataclass(frozen=True)
class ReconciliationCadence:
    active_seconds: float = 30.0
    idle_seconds: float = 300.0
    uncertain_poll_seconds: float = 5.0
    max_status_age_seconds: float = 60.0


class ReconciliationRunner:
    def __init__(
        self,
        service: OmsReconciliationService,
        *,
        clock: Callable[[], datetime] | None = None,
        cadence: ReconciliationCadence | None = None,
    ) -> None:
        self._svc = service
        self._oms = service._oms
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._cad = cadence or ReconciliationCadence()
        self._last_run_at: datetime | None = None
        self._started = False
        self._eod_done_for: object = None

    @property
    def started(self) -> bool:
        return self._started

    def _run(self, trigger: str) -> ReconciliationRun:
        run = self._svc.run(trigger)
        self._last_run_at = self._clock()
        return run

    def startup(self) -> ReconciliationRun:
        """Stranded-order recovery from broker evidence, then a full run, before admissions open."""
        self._oms.recover_stranded()
        run = self._run(TRIGGER_STARTUP)
        self._started = True
        return run

    def after_uncertain(self) -> ReconciliationRun:
        for order in self._oms.unresolved_orders():
            self._oms.sync_order(order.client_order_id)
        return self._run(TRIGGER_AFTER_UNCERTAIN)

    def after_resume(self) -> ReconciliationRun:
        return self.startup() if not self._started else self._resume()

    def _resume(self) -> ReconciliationRun:
        self._oms.recover_stranded()
        return self._run(TRIGGER_AFTER_RESUME)

    def _interval(self) -> float:
        store = self._oms.store
        if self._oms.unresolved_orders():
            return self._cad.uncertain_poll_seconds
        active = store.list_orders(S.OPEN_STATES) or any(p.net_qty for p in store.positions())
        return self._cad.active_seconds if active else self._cad.idle_seconds

    def tick(self) -> ReconciliationRun | None:
        """Run whatever is due; returns the run performed, if any."""
        if not self._started:
            return self.startup()
        now = self._clock()
        local = now.astimezone(IST)
        if local.time() >= MARKET_CLOSE_IST and self._eod_done_for != local.date():
            self._eod_done_for = local.date()
            return self._run(TRIGGER_END_OF_DAY)
        if self._oms.unresolved_orders():
            if self._last_run_at is None or (now - self._last_run_at).total_seconds() >= self._cad.uncertain_poll_seconds:
                return self.after_uncertain()
            return None
        if self._last_run_at is None or (now - self._last_run_at).total_seconds() >= self._interval():
            return self._run(TRIGGER_PERIODIC)
        return None

    def ensure_fresh_for_admission(self) -> ReconciliationStatus:
        """Synchronous run (bounded by the service read timeout) when status is not fresh and clean."""
        status = self._svc.status()
        age = status.age_seconds(self._clock())
        if status.outcome != OUTCOME_CLEAN or age is None or age > self._cad.max_status_age_seconds:
            self._run(TRIGGER_BEFORE_ADMISSION)
            status = self._svc.status()
        return status

    def reconciliation_status(self) -> ReconciliationStatus:
        return self._svc.status()
