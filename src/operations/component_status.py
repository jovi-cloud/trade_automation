"""Truthful, independent component status derivation for the desktop UI (M4.1).

Each component is judged only on its own evidence:

* SUPERVISOR - the supervisor lock proves the supervisor process is alive, nothing more. Its
  recovery state comes from the supervisor state file, or (older supervisors) from the most
  recent recovery/condition alerts.
* COLLECTOR  - RUNNING only with fresh collector status evidence (status-log write age within
  the bound) whose newest record is not a ``final_status``; a held supervisor lock alone is
  never evidence that the collector runs.
* DATABASE   - the supervisor's readiness verdict when its state file is fresh; otherwise
  UNKNOWN. The collector's persistence state is reported only while collector evidence is fresh.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable

from src.operations.supervisor_state import state_age_seconds

COLLECTOR_RUNNING = "RUNNING"
COLLECTOR_STALE = "STALE"
COLLECTOR_STOPPED = "STOPPED"
COLLECTOR_UNKNOWN = "UNKNOWN"

SUPERVISOR_ACTIVE = "ACTIVE"
SUPERVISOR_STOPPED = "STOPPED"
SUPERVISOR_RECOVERY_FAILED = "RECOVERY_FAILED"
SUPERVISOR_WAITING_FOR_AUTH = "WAITING_FOR_AUTH"
SUPERVISOR_WAITING_FOR_DB = "WAITING_FOR_DB"
SUPERVISOR_BACKOFF = "BACKOFF_WAIT"
SUPERVISOR_RESTARTING = "RESTARTING"

DB_AVAILABLE = "AVAILABLE"
DB_UNAVAILABLE = "UNAVAILABLE"
DB_UNKNOWN = "UNKNOWN"

# Recovery-supervisor state names (src.monitoring.recovery) -> display state.
_RECOVERY_TO_DISPLAY = {
    "RECOVERY_IDLE": SUPERVISOR_ACTIVE,
    "RECOVERY_MONITORING": SUPERVISOR_ACTIVE,
    "RECOVERY_SUCCEEDED": SUPERVISOR_ACTIVE,
    "RECOVERY_BACKOFF_WAIT": SUPERVISOR_BACKOFF,
    "RECOVERY_RESTARTING": SUPERVISOR_RESTARTING,
    "RECOVERY_WAITING_FOR_AUTH": SUPERVISOR_WAITING_FOR_AUTH,
    "RECOVERY_WAITING_FOR_DB": SUPERVISOR_WAITING_FOR_DB,
    "RECOVERY_FAILED": SUPERVISOR_RECOVERY_FAILED,
}

# A status log untouched for this long is a stopped collector, not merely a stale one.
STOPPED_AFTER_SECONDS = 300.0


@dataclass(frozen=True)
class ComponentStatus:
    component: str
    state: str
    detail: str
    source: str


@dataclass(frozen=True)
class OperationalStatus:
    supervisor: ComponentStatus
    collector: ComponentStatus
    database: ComponentStatus
    restart_count: int
    last_recovery_event: str
    recovery_failed: bool


def _usable_state_file(state_file: dict[str, Any] | None, supervisor_alive: bool, now: datetime,
                       max_age_seconds: float) -> dict[str, Any] | None:
    if not state_file or not supervisor_alive:
        return None
    age = state_age_seconds(state_file, now)
    if age is None or age < -5 or age > max_age_seconds:
        return None
    return state_file


def _summarise_alerts(alerts: Iterable[dict[str, Any]]) -> tuple[int, str, bool, str | None]:
    restart_count, last_event, failed = 0, "NONE", False
    condition: str | None = None
    for rec in alerts:
        ev = str(rec.get("event_type", ""))
        at = rec.get("occurred_at", "UNKNOWN")
        if ev == "COLLECTOR_RESTART_INITIATED":
            restart_count += 1
            last_event, failed, condition = f"{ev} @ {at}", False, None
        elif ev == "COLLECTOR_RECOVERY_SUCCEEDED":
            restart_count, last_event, failed, condition = 0, f"{ev} @ {at}", False, None
        elif ev == "RECOVERY_FAILED":
            last_event, failed = f"{ev} @ {at}", True
        elif ev == "SESSION_EXPIRED":
            condition = SUPERVISOR_WAITING_FOR_AUTH
        elif ev == "DATABASE_UNAVAILABLE":
            condition = SUPERVISOR_WAITING_FOR_DB
        elif ev == "DATABASE_RECOVERED" and condition == SUPERVISOR_WAITING_FOR_DB:
            condition = None
    return restart_count, last_event, failed, condition


def derive_operational_status(
    *,
    now: datetime,
    supervisor_alive: bool,
    status_age_seconds: float | None,
    last_status_kind: str | None,
    status_max_age_seconds: float,
    persistence_state: str | None,
    alerts: Iterable[dict[str, Any]],
    state_file: dict[str, Any] | None = None,
    state_file_max_age_seconds: float = 60.0,
) -> OperationalStatus:
    restart_count, last_event, recovery_failed, alert_condition = _summarise_alerts(alerts)
    sf = _usable_state_file(state_file, supervisor_alive, now, state_file_max_age_seconds)

    # SUPERVISOR
    if sf is not None:
        sup_state = _RECOVERY_TO_DISPLAY.get(str(sf.get("supervisor_state")), str(sf.get("supervisor_state")))
        sup_detail = str(sf.get("last_reason") or "state file")
        sup_source = "SUPERVISOR_STATE_FILE"
        restart_count = int(sf.get("restart_attempts") or 0)
        recovery_failed = sup_state == SUPERVISOR_RECOVERY_FAILED
    elif supervisor_alive:
        sup_state = alert_condition or SUPERVISOR_ACTIVE
        sup_detail = "lock held; state inferred from latest alerts" if alert_condition else "lock held"
        sup_source = "LOCK_AND_ALERT_LOG"
    else:
        sup_state = SUPERVISOR_RECOVERY_FAILED if recovery_failed else SUPERVISOR_STOPPED
        sup_detail = "no live supervisor lock"
        sup_source = "LOCK_AND_ALERT_LOG"
    supervisor = ComponentStatus("SUPERVISOR", sup_state, sup_detail, sup_source)

    # COLLECTOR
    fresh = status_age_seconds is not None and 0 <= status_age_seconds <= status_max_age_seconds
    if status_age_seconds is None:
        col_state, col_detail = COLLECTOR_UNKNOWN, "no collector status evidence"
    elif last_status_kind == "final_status":
        col_state, col_detail = COLLECTOR_STOPPED, "collector wrote final_status"
    elif fresh:
        col_state, col_detail = COLLECTOR_RUNNING, f"status evidence {status_age_seconds:.0f}s old"
    elif status_age_seconds > STOPPED_AFTER_SECONDS:
        col_state, col_detail = COLLECTOR_STOPPED, f"no status for {status_age_seconds:.0f}s"
    else:
        col_state, col_detail = COLLECTOR_STALE, f"status evidence {status_age_seconds:.0f}s old"
    if sf is not None and col_state == COLLECTOR_RUNNING and sf.get("collector_running") is False:
        col_state, col_detail = COLLECTOR_STOPPED, "supervisor reports collector not running"
    if col_state != COLLECTOR_RUNNING and sup_state not in (SUPERVISOR_ACTIVE, SUPERVISOR_STOPPED):
        col_detail = f"{col_detail}; supervisor {sup_state}"
    collector = ComponentStatus("COLLECTOR", col_state, col_detail, "STATUS_LOG")

    # DATABASE
    if sf is not None and sf.get("db_available") is not None:
        db_state = DB_AVAILABLE if sf.get("db_available") else DB_UNAVAILABLE
        database = ComponentStatus("DATABASE", db_state, "supervisor readiness probe", "SUPERVISOR_STATE_FILE")
    elif fresh and persistence_state:
        database = ComponentStatus("DATABASE", str(persistence_state), "collector persistence (fresh)", "STATUS_LOG")
    elif sup_state == SUPERVISOR_WAITING_FOR_DB:
        database = ComponentStatus("DATABASE", DB_UNAVAILABLE, "supervisor waiting for database", "ALERT_LOG")
    else:
        database = ComponentStatus("DATABASE", DB_UNKNOWN, "no fresh database evidence", "NONE")

    return OperationalStatus(supervisor, collector, database, restart_count, last_event, recovery_failed)
