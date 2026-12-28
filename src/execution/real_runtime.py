"""Session-scoped REAL execution runtime foundation (R1.4).

Read-only broker reconciliation orchestration. Order placement / modification /
cancellation remain impossible: no mutation port is bound, and the global
``REAL_EXECUTION_AVAILABLE`` gate stays False.

Session REAL enablement is in-memory only and resets when a new runtime
instance is constructed (application restart).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

from src.execution.broker_models import BrokerReadSnapshot
from src.execution.broker_read import BrokerReadPort
from src.execution.gates import REAL_EXECUTION_AVAILABLE, real_execution_refused_reason
from src.execution.kite_read_provider import KiteReadStack
from src.execution.ledger import BrokerOrderLedger
from src.execution.reconciliation import OrderReconciliationEngine, ReconciliationReport
from src.execution.reconciliation_schedule import (
    TRIGGER_AFTER_APPLICATION_RESTART,
    TRIGGER_AFTER_UNCERTAIN_SUBMISSION,
    TRIGGER_BEFORE_ADMISSION_AFTER_DISCREPANCY,
    TRIGGER_PERIODIC_DURING_EXECUTION,
    TRIGGER_REAL_SESSION_STARTUP,
    ReconciliationSchedulePolicy,
    run_reconciliation_cycle,
    should_run_reconciliation,
)

RECON_STATUS_NOT_RUN = "not_run"
RECON_STATUS_MATCHED = "matched"
RECON_STATUS_BLOCKED = "blocked"
RECON_STATUS_INCOMPLETE = "incomplete"

GATE_SESSION_DISABLED = "session_disabled"
GATE_SESSION_ENABLED_NOT_STARTED = "session_enabled_not_started"
GATE_SESSION_READ_ONLY = "session_enabled_read_only"
GATE_ORDER_MUTATION_DISABLED = "order_mutation_disabled"
GATE_REFUSED = "refused"


class RealRuntimeError(RuntimeError):
    """REAL runtime refused to start or operate (fail closed)."""


@dataclass(frozen=True)
class RealRuntimePrerequisites:
    """Fail-closed startup gates. No secrets."""

    risk_owner_approved: bool
    risk_session_confirmed: bool
    risk_profile_id: str | None
    underlying_feed_healthy: bool
    options_feed_healthy: bool
    collector_healthy: bool
    detail: str = ""

    def missing_reasons(self) -> tuple[str, ...]:
        reasons: list[str] = []
        if not self.risk_owner_approved:
            reasons.append("risk_owner_not_approved")
        if not self.risk_session_confirmed:
            reasons.append("risk_session_confirmation_required")
        if not (self.risk_profile_id or "").strip():
            reasons.append("risk_profile_id_required")
        if not self.underlying_feed_healthy:
            reasons.append("underlying_feed_unhealthy")
        if not self.options_feed_healthy:
            reasons.append("options_feed_unhealthy")
        if not self.collector_healthy:
            reasons.append("collector_unhealthy")
        return tuple(reasons)


@dataclass(frozen=True)
class RealRuntimeStatus:
    """Non-secret operational evidence for operators and tests."""

    broker_connection_state: str
    last_successful_reconciliation_at: str | None
    reconciliation_status: str
    open_broker_order_count: int | None
    broker_position_count: int | None
    unresolved_discrepancy_count: int
    real_execution_gate_status: str
    session_real_enabled: bool
    started: bool
    ready: bool
    refuse_reasons: tuple[str, ...] = ()
    order_mutation_enabled: bool = False
    last_trigger: str | None = None
    schedule_enabled: bool = False
    periodic_interval_seconds: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "broker_connection_state": self.broker_connection_state,
            "last_successful_reconciliation_at": self.last_successful_reconciliation_at,
            "reconciliation_status": self.reconciliation_status,
            "open_broker_order_count": self.open_broker_order_count,
            "broker_position_count": self.broker_position_count,
            "unresolved_discrepancy_count": self.unresolved_discrepancy_count,
            "real_execution_gate_status": self.real_execution_gate_status,
            "session_real_enabled": self.session_real_enabled,
            "started": self.started,
            "ready": self.ready,
            "refuse_reasons": list(self.refuse_reasons),
            "order_mutation_enabled": self.order_mutation_enabled,
            "last_trigger": self.last_trigger,
            "schedule_enabled": self.schedule_enabled,
            "periodic_interval_seconds": self.periodic_interval_seconds,
        }


def real_runtime_gate_status(*, session_enabled: bool, started: bool) -> str:
    """Order mutation stays disabled; session enablement is read-only foundation only."""
    if REAL_EXECUTION_AVAILABLE:
        # Must never happen in R1.4; surface loudly if the hard gate is flipped early.
        return "order_mutation_unexpectedly_available"
    if not session_enabled:
        return GATE_SESSION_DISABLED
    if not started:
        return f"{GATE_SESSION_ENABLED_NOT_STARTED};{GATE_ORDER_MUTATION_DISABLED}"
    return f"{GATE_SESSION_READ_ONLY};{GATE_ORDER_MUTATION_DISABLED}"


@dataclass
class RealExecutionRuntime:
    """REAL session runtime: reconciliation lifecycle without order mutation."""

    stack: KiteReadStack
    prerequisites: RealRuntimePrerequisites
    _session_real_enabled: bool = field(default=False, init=False, repr=False)
    _started: bool = field(default=False, init=False, repr=False)
    _last_success_at: datetime | None = field(default=None, init=False, repr=False)
    _last_report: ReconciliationReport | None = field(default=None, init=False, repr=False)
    _last_snapshot: BrokerReadSnapshot | None = field(default=None, init=False, repr=False)
    _last_trigger: str | None = field(default=None, init=False, repr=False)
    _last_periodic_at: datetime | None = field(default=None, init=False, repr=False)
    _refuse_reasons: tuple[str, ...] = field(default=(), init=False, repr=False)

    # Hard refusal of mutation surface on the runtime itself.
    ORDER_MUTATION_ENABLED: bool = False

    def __post_init__(self) -> None:
        for forbidden in (
            "place_order",
            "modify_order",
            "cancel_order",
            "submit_order",
            "submit",
        ):
            if hasattr(self, forbidden) and callable(getattr(self, forbidden)):
                raise RealRuntimeError(f"forbidden_order_api_surface:{forbidden}")

    @property
    def ledger(self) -> BrokerOrderLedger:
        return self.stack.ledger

    @property
    def engine(self) -> OrderReconciliationEngine:
        return self.stack.engine

    @property
    def broker_read(self) -> BrokerReadPort:
        return self.stack.broker_read

    @property
    def schedule(self) -> ReconciliationSchedulePolicy:
        return self.stack.schedule

    @property
    def session_real_enabled(self) -> bool:
        return self._session_real_enabled

    @property
    def started(self) -> bool:
        return self._started

    def enable_session_real(self, *, explicit: bool) -> None:
        """Session-scoped enablement. Must pass ``explicit=True``. Does not enable orders."""
        if not explicit:
            raise RealRuntimeError("session_enablement_requires_explicit_true")
        if REAL_EXECUTION_AVAILABLE:
            raise RealRuntimeError(
                "refused:global_real_order_gate_open:" + real_execution_refused_reason()
            )
        self._session_real_enabled = True
        self._refuse_reasons = ()

    def disable_session_real(self) -> None:
        self._session_real_enabled = False
        self._started = False

    def _require_session_enabled(self) -> None:
        if not self._session_real_enabled:
            raise RealRuntimeError("session_real_not_enabled")

    def start(self, *, now: datetime | None = None, after_restart: bool = False) -> RealRuntimeStatus:
        """Start REAL foundation: prerequisites + initial reconciliation.

        Refuses if session not enabled, prerequisites missing, or reconciliation
        incomplete/mismatched. Never binds order mutation APIs.
        """
        clock = now or datetime.now(timezone.utc)
        self._require_session_enabled()

        if self.ORDER_MUTATION_ENABLED or REAL_EXECUTION_AVAILABLE:
            self._refuse_reasons = ("order_mutation_must_remain_disabled",)
            raise RealRuntimeError("startup_refused:order_mutation_must_remain_disabled")

        missing = self.prerequisites.missing_reasons()
        if missing:
            self._refuse_reasons = missing
            self._started = False
            raise RealRuntimeError("startup_refused:" + ",".join(missing))

        # Ledger-level unresolved blockers before broker read also refuse.
        blocked, block_reason = self.ledger.admissions_blocked()
        # admissions_blocked is true for UNCERTAIN too — those are recoverable via recon.
        # Only hard-refuse when a reconciliation_mismatch is already sticky without attempting recon.
        # We always attempt startup recon; mismatch after recon fails start.

        trigger = (
            TRIGGER_AFTER_APPLICATION_RESTART
            if after_restart
            else TRIGGER_REAL_SESSION_STARTUP
        )
        report = self.run_reconciliation(trigger, now=clock, apply_recoveries=True)
        if not report.ok:
            self._started = False
            reasons = tuple(d.code for d in report.discrepancies) or ("reconciliation_not_ok",)
            self._refuse_reasons = reasons
            raise RealRuntimeError(
                "startup_refused:initial_reconciliation_failed:"
                + ",".join(reasons[:8])
            )

        # Post-recovery: still block if ledger says mismatch/uncertain.
        blocked, block_reason = self.ledger.admissions_blocked()
        if blocked:
            self._started = False
            reason = block_reason or "admissions_still_blocked"
            self._refuse_reasons = (reason,)
            raise RealRuntimeError(f"startup_refused:{reason}")

        self._started = True
        self._refuse_reasons = ()
        return self.status()

    def run_reconciliation(
        self,
        trigger: str,
        *,
        now: datetime | None = None,
        apply_recoveries: bool = True,
    ) -> ReconciliationReport:
        """Run a reconciliation cycle for an allowed trigger."""
        self._require_session_enabled()
        if not should_run_reconciliation(self.schedule, trigger):
            raise RealRuntimeError(f"trigger_not_scheduled:{trigger}")

        clock = now or datetime.now(timezone.utc)
        report = run_reconciliation_cycle(
            self.engine,
            self.broker_read,
            apply_recoveries=apply_recoveries,
        )
        self._last_report = report
        self._last_trigger = trigger
        if report.ok:
            self._last_success_at = clock
            # Capture counts from a fresh complete snapshot when available.
            try:
                snap = self.broker_read.fetch_snapshot()
                if snap.complete:
                    self._last_snapshot = snap
            except Exception:  # noqa: BLE001
                pass
            if trigger == TRIGGER_PERIODIC_DURING_EXECUTION:
                self._last_periodic_at = clock
        return report

    def recover_uncertain_orders(self, *, now: datetime | None = None) -> ReconciliationReport:
        return self.run_reconciliation(TRIGGER_AFTER_UNCERTAIN_SUBMISSION, now=now)

    def reconcile_before_admission(self, *, now: datetime | None = None) -> ReconciliationReport:
        return self.run_reconciliation(
            TRIGGER_BEFORE_ADMISSION_AFTER_DISCREPANCY, now=now
        )

    def maybe_run_periodic(self, now: datetime) -> ReconciliationReport | None:
        """Run periodic reconciliation when the interval has elapsed."""
        self._require_session_enabled()
        if not self._started:
            raise RealRuntimeError("runtime_not_started")
        if not should_run_reconciliation(self.schedule, TRIGGER_PERIODIC_DURING_EXECUTION):
            return None
        interval = self.schedule.periodic_interval_seconds
        if interval is None:
            return None
        if self._last_periodic_at is not None:
            elapsed = (now - self._last_periodic_at).total_seconds()
            if elapsed < interval:
                return None
        # First periodic due: also allow if never run periodic but startup succeeded.
        if self._last_periodic_at is None and self._last_success_at is not None:
            elapsed = (now - self._last_success_at).total_seconds()
            if elapsed < interval:
                return None
        return self.run_reconciliation(TRIGGER_PERIODIC_DURING_EXECUTION, now=now)

    def admissions_allowed(self) -> tuple[bool, str | None]:
        """New admissions require started runtime + clean ledger + matched recon."""
        if not self._session_real_enabled:
            return False, "session_real_not_enabled"
        if not self._started:
            return False, "runtime_not_started"
        if self._last_report is None or not self._last_report.ok:
            return False, "reconciliation_not_ok"
        blocked, reason = self.ledger.admissions_blocked()
        if blocked:
            return False, reason
        return True, None

    def status(self) -> RealRuntimeStatus:
        recon_status = RECON_STATUS_NOT_RUN
        discrepancy_count = 0
        if self._last_report is not None:
            discrepancy_count = len(self._last_report.discrepancies)
            if not self._last_report.complete:
                recon_status = RECON_STATUS_INCOMPLETE
            elif self._last_report.matched:
                recon_status = RECON_STATUS_MATCHED
            else:
                recon_status = RECON_STATUS_BLOCKED

        open_orders = None
        positions = None
        if self._last_snapshot is not None and self._last_snapshot.complete:
            open_orders = sum(
                1
                for o in self._last_snapshot.orders
                if o.status in {"OPEN", "TRIGGER_PENDING"}
            )
            positions = len(self._last_snapshot.positions)

        ready = (
            self._session_real_enabled
            and self._started
            and recon_status == RECON_STATUS_MATCHED
            and not self.ledger.reconciliation_mismatch()
            and not self.ORDER_MUTATION_ENABLED
            and not REAL_EXECUTION_AVAILABLE
        )

        return RealRuntimeStatus(
            broker_connection_state=self.stack.connection_state,
            last_successful_reconciliation_at=(
                None
                if self._last_success_at is None
                else self._last_success_at.astimezone(timezone.utc).isoformat()
            ),
            reconciliation_status=recon_status,
            open_broker_order_count=open_orders,
            broker_position_count=positions,
            unresolved_discrepancy_count=discrepancy_count,
            real_execution_gate_status=real_runtime_gate_status(
                session_enabled=self._session_real_enabled,
                started=self._started,
            ),
            session_real_enabled=self._session_real_enabled,
            started=self._started,
            ready=ready,
            refuse_reasons=self._refuse_reasons,
            order_mutation_enabled=False,
            last_trigger=self._last_trigger,
            schedule_enabled=self.schedule.enabled,
            periodic_interval_seconds=self.schedule.periodic_interval_seconds,
        )

    def close(self) -> None:
        self._started = False
        self.ledger.close()


def build_real_execution_runtime(
    *,
    stack: KiteReadStack,
    prerequisites: RealRuntimePrerequisites,
) -> RealExecutionRuntime:
    """Construct a REAL runtime foundation. Does not enable the session or start."""
    return RealExecutionRuntime(stack=stack, prerequisites=prerequisites)


def prerequisites_from_mapping(payload: Mapping[str, Any]) -> RealRuntimePrerequisites:
    """Test/helper builder from a plain mapping (no secret fields accepted)."""
    forbidden = {
        "access_token",
        "api_secret",
        "api_key",
        "request_token",
        "password",
        "token",
    }
    for key in payload:
        if str(key).lower() in forbidden:
            raise RealRuntimeError(f"secret_field_forbidden_in_prerequisites:{key}")
    return RealRuntimePrerequisites(
        risk_owner_approved=payload.get("risk_owner_approved") is True,
        risk_session_confirmed=payload.get("risk_session_confirmed") is True,
        risk_profile_id=(
            None
            if payload.get("risk_profile_id") is None
            else str(payload.get("risk_profile_id"))
        ),
        underlying_feed_healthy=bool(payload.get("underlying_feed_healthy")),
        options_feed_healthy=bool(payload.get("options_feed_healthy")),
        collector_healthy=bool(payload.get("collector_healthy")),
        detail=str(payload.get("detail") or ""),
    )
