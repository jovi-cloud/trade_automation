"""Operational reconciliation schedule (R1.3).

Defines when order/position reconciliation must run for REAL sessions.
Does not activate live periodic reconciliation in the PAPER application —
``paper_schedule_policy()`` keeps the schedule disabled.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.execution.broker_read import BrokerReadPort
from src.execution.reconciliation import OrderReconciliationEngine, ReconciliationReport

# Trigger identifiers (operational contract; not timers by themselves).
TRIGGER_REAL_SESSION_STARTUP = "REAL_SESSION_STARTUP"
TRIGGER_AFTER_UNCERTAIN_SUBMISSION = "AFTER_UNCERTAIN_ORDER_SUBMISSION"
TRIGGER_PERIODIC_DURING_EXECUTION = "PERIODIC_DURING_EXECUTION"
TRIGGER_AFTER_APPLICATION_RESTART = "AFTER_APPLICATION_RESTART"
TRIGGER_BEFORE_ADMISSION_AFTER_DISCREPANCY = "BEFORE_ADMISSION_AFTER_DISCREPANCY"

REQUIRED_REAL_TRIGGERS: frozenset[str] = frozenset(
    {
        TRIGGER_REAL_SESSION_STARTUP,
        TRIGGER_AFTER_UNCERTAIN_SUBMISSION,
        TRIGGER_PERIODIC_DURING_EXECUTION,
        TRIGGER_AFTER_APPLICATION_RESTART,
        TRIGGER_BEFORE_ADMISSION_AFTER_DISCREPANCY,
    }
)


@dataclass(frozen=True)
class ReconciliationSchedulePolicy:
    """Whether and when broker reconciliation may run.

    ``enabled=False`` means no broker read cycles (PAPER default).
    """

    enabled: bool
    triggers: frozenset[str]
    periodic_interval_seconds: int | None = None
    detail: str = ""


def paper_schedule_policy() -> ReconciliationSchedulePolicy:
    """PAPER: schedule defined but inactive — no live periodic broker reads."""
    return ReconciliationSchedulePolicy(
        enabled=False,
        triggers=frozenset(),
        periodic_interval_seconds=None,
        detail="paper_reconciliation_schedule_inactive",
    )


def real_schedule_policy(*, periodic_interval_seconds: int = 30) -> ReconciliationSchedulePolicy:
    """REAL (future): full trigger set. Not wired into the live PAPER app."""
    if periodic_interval_seconds < 1:
        raise ValueError("periodic_interval_seconds_must_be_positive")
    return ReconciliationSchedulePolicy(
        enabled=True,
        triggers=frozenset(REQUIRED_REAL_TRIGGERS),
        periodic_interval_seconds=periodic_interval_seconds,
        detail="real_reconciliation_schedule",
    )


def should_run_reconciliation(
    policy: ReconciliationSchedulePolicy, trigger: str
) -> bool:
    """Return True only when the policy is enabled and the trigger is registered."""
    if not policy.enabled:
        return False
    return trigger in policy.triggers


def run_reconciliation_cycle(
    engine: OrderReconciliationEngine,
    broker: BrokerReadPort,
    *,
    apply_recoveries: bool = True,
) -> ReconciliationReport:
    """Fetch broker snapshot, reconcile, optionally apply verified recoveries.

    Admissions remain blocked while ``report.blocked`` or ledger mismatch is set.
    Does not place, modify, or cancel orders.
    """
    report = engine.reconcile(broker)
    if apply_recoveries and report.ok and report.recoveries:
        engine.apply_verified_recoveries(report)
    return report
