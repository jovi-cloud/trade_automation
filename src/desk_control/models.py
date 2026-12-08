"""Run-control records.

A job is the process that asked the desk to run. It is not a desk report
and it is not an agent run. REFUSED is a command result only. It is not
stored, because a refused start does not acquire the slot.

The default maximum runtime is 30 minutes. It is the lease given to a job
so that a different machine, which cannot see this process, can treat the
slot as abandoned after that time. On this machine a live process keeps
the slot after the lease expires. A dead process on this machine is
abandoned on the next start without waiting for the lease.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

TRIGGER_MANUAL = "MANUAL"
TRIGGER_SCHEDULED = "SCHEDULED"

ORIGIN_HISTORICAL = "HISTORICAL"
ORIGIN_SYNTHETIC = "SYNTHETIC"

STATUS_RUNNING = "RUNNING"
STATUS_COMPLETED = "COMPLETED"
STATUS_ORCHESTRATION_FAILED = "ORCHESTRATION_FAILED"
STATUS_PERSISTENCE_FAILED = "PERSISTENCE_FAILED"
STATUS_INTERRUPTED = "INTERRUPTED"
STATUS_SKIPPED = "SKIPPED"
STATUS_REFUSED = "REFUSED"

STORED_STATUSES = (
    STATUS_RUNNING,
    STATUS_COMPLETED,
    STATUS_ORCHESTRATION_FAILED,
    STATUS_PERSISTENCE_FAILED,
    STATUS_INTERRUPTED,
    STATUS_SKIPPED,
)

DEFAULT_MAX_RUNTIME = timedelta(minutes=30)


@dataclass(frozen=True)
class DeskRunRequest:
    """One invocation of the command.

    instruments is None when no dataset was configured. An empty tuple is
    a configured dataset that contains no instruments.
    """

    trigger_kind: str
    as_of: datetime | None
    data_origin: str | None
    data_label: str | None
    instruments: tuple | None
    bars: tuple | None
    benchmark_bars: tuple = ()
    max_runtime: timedelta = DEFAULT_MAX_RUNTIME
    previous_closes: dict | None = None


@dataclass(frozen=True)
class DeskJob:
    """One stored job row."""

    job_id: int
    trading_date: object
    as_of: datetime
    trigger_kind: str
    data_origin: str | None
    data_label: str | None
    status: str
    idempotency_key: UUID | None
    report_id: int | None
    error_text: str | None
    owner_host: str | None
    owner_pid: int | None
    owner_process_started_at: datetime | None
    requested_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    lease_expires_at: datetime | None


@dataclass(frozen=True)
class MatchedReport:
    """A saved report that recovery may attach. The key is the stored key."""

    report_id: int
    idempotency_key: UUID
    evaluated_at: datetime


@dataclass(frozen=True)
class DeskRunOutcome:
    """What the command should print and which exit code it should use."""

    status: str
    job_id: int | None = None
    report_id: int | None = None
    reason: str | None = None
    idempotency_key: UUID | None = None
