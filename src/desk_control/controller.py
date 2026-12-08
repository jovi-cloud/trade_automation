"""Decide whether one short-lived command may call the desk service.

The service is called only after a RUNNING row has been inserted. It is
called once. retry_save is not called. A refused start does not call it
either. Agents are not called from this module.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.application.models import (
    PERSISTENCE_FAILED,
    PERSISTENCE_NOT_ATTEMPTED,
    PERSISTENCE_SAVED,
)
from src.desk_control.errors import RunRequestError
from src.desk_control.models import (
    ORIGIN_HISTORICAL,
    ORIGIN_SYNTHETIC,
    STATUS_COMPLETED,
    STATUS_INTERRUPTED,
    STATUS_ORCHESTRATION_FAILED,
    STATUS_PERSISTENCE_FAILED,
    STATUS_REFUSED,
    STATUS_SKIPPED,
    TRIGGER_MANUAL,
    TRIGGER_SCHEDULED,
    DeskRunOutcome,
)
from src.desk_control.process import (
    PROCESS_ABSENT,
    PROCESS_ALIVE,
    instant_before,
    same_instant,
)
from src.desk_control.window import NO_DATASET, OUTSIDE_WINDOW, in_scheduled_window, trading_date
from src.market_data.errors import MarketDataError
from src.market_data.session import require_aware

_ORIGINS = {ORIGIN_HISTORICAL, ORIGIN_SYNTHETIC}
_TRIGGERS = {TRIGGER_MANUAL, TRIGGER_SCHEDULED}


@dataclass(frozen=True)
class _Prepared:
    as_of: datetime
    trading_date: object
    instruments: tuple | None
    bars: tuple | None
    benchmark_bars: tuple
    data_origin: str | None
    data_label: str | None
    skip_reason: str | None
    previous_closes: dict | None = None


class DeskRunController:
    """Validate, recover, acquire the slot, and record one service result."""

    def __init__(self, jobs, service, processes, clock, commit=None):
        self.jobs = jobs
        self.service = service
        self.processes = processes
        self.clock = clock
        self.commit = commit if commit is not None else (lambda: None)

    def execute(self, request):
        """Run the command once. The process is expected to exit afterwards."""
        prepared = self._prepare(request)
        self.recover()
        self.commit()
        if prepared.skip_reason is not None:
            return self._skip(prepared)
        running = self.jobs.list_running()
        if running:
            holder = running[0]
            if self._still_owned(holder, self.clock.now()):
                reason = f"active job {holder.job_id} still owns the slot"
            else:
                reason = f"active job {holder.job_id} could not be recovered"
            return DeskRunOutcome(
                status=STATUS_REFUSED,
                job_id=holder.job_id,
                reason=reason,
            )
        identity = self.processes.current()
        now = self.clock.now()
        job = self.jobs.insert_running(
            trading_date=prepared.trading_date,
            as_of=prepared.as_of,
            trigger_kind=request.trigger_kind,
            data_origin=prepared.data_origin,
            data_label=prepared.data_label,
            owner_host=identity.host,
            owner_pid=identity.pid,
            owner_process_started_at=identity.started_at,
            requested_at=now,
            started_at=now,
            lease_expires_at=now + request.max_runtime,
        )
        self.commit()
        extra_kwargs = (
            {"previous_closes": prepared.previous_closes}
            if prepared.previous_closes is not None
            else {}
        )
        try:
            result = self.service.run(
                prepared.instruments,
                prepared.bars,
                prepared.as_of,
                prepared.benchmark_bars,
                **extra_kwargs,
            )
        except Exception as error:
            return self._finish(
                job.job_id,
                STATUS_ORCHESTRATION_FAILED,
                report_id=None,
                idempotency_key=None,
                error_text=f"{type(error).__name__}: {error}",
            )
        return self._record(job.job_id, result)

    def recover(self):
        """Close RUNNING jobs whose owner process is confirmed gone.

        A live owner is left RUNNING even when its lease has expired.
        An owner on another host is closed only after the lease ends.
        Updates are conditional on the row still being RUNNING.
        """
        now = self.clock.now()
        for job in self.jobs.list_running():
            if self._still_owned(job, now):
                continue
            self._abandon(job)

    def _prepare(self, request):
        if request.trigger_kind not in _TRIGGERS:
            raise RunRequestError("trigger kind must be MANUAL or SCHEDULED")
        if request.max_runtime is None or request.max_runtime.total_seconds() <= 0:
            raise RunRequestError("maximum runtime must be positive")
        origin = _origin(request.data_origin)
        label = _label(request.data_label)
        as_of = self._as_of(request)
        day = trading_date(as_of)
        instruments = request.instruments
        bars = request.bars if request.bars is not None else ()
        benchmark_bars = request.benchmark_bars if request.benchmark_bars is not None else ()
        if request.trigger_kind == TRIGGER_MANUAL:
            if instruments is None:
                raise RunRequestError("manual run requires a dataset")
            if origin is None:
                raise RunRequestError("manual run requires HISTORICAL or SYNTHETIC data origin")
            if label is None:
                raise RunRequestError("manual run requires a data label")
            return _Prepared(
                as_of, day, tuple(instruments), tuple(bars), tuple(benchmark_bars),
                origin, label, None, request.previous_closes,
            )
        if not in_scheduled_window(as_of):
            return _Prepared(as_of, day, None, None, (), origin, label, OUTSIDE_WINDOW)
        if instruments is None:
            return _Prepared(as_of, day, None, None, (), None, None, NO_DATASET)
        if origin is None:
            raise RunRequestError("scheduled run requires HISTORICAL or SYNTHETIC data origin")
        if label is None:
            raise RunRequestError("scheduled run requires a data label")
        return _Prepared(
            as_of, day, tuple(instruments), tuple(bars), tuple(benchmark_bars),
            origin, label, None, request.previous_closes,
        )

    def _as_of(self, request):
        if request.as_of is None:
            if request.trigger_kind != TRIGGER_SCHEDULED:
                raise RunRequestError("manual run requires an explicit as-of timestamp")
            candidate = self.clock.now()
        else:
            candidate = request.as_of
        try:
            return require_aware(candidate, "as_of")
        except MarketDataError as error:
            raise RunRequestError(str(error)) from error

    def _skip(self, prepared):
        now = self.clock.now()
        job = self.jobs.insert_skipped(
            trading_date=prepared.trading_date,
            as_of=prepared.as_of,
            trigger_kind=TRIGGER_SCHEDULED,
            data_origin=prepared.data_origin if prepared.skip_reason == OUTSIDE_WINDOW else None,
            data_label=prepared.data_label if prepared.skip_reason == OUTSIDE_WINDOW else None,
            error_text=prepared.skip_reason,
            requested_at=now,
            finished_at=now,
        )
        self.commit()
        return DeskRunOutcome(
            status=STATUS_SKIPPED,
            job_id=job.job_id,
            reason=prepared.skip_reason,
        )

    def _still_owned(self, job, now):
        observation = self.processes.observe(job.owner_host, job.owner_pid)
        if observation.state == PROCESS_ALIVE and observation.identity is not None:
            return same_instant(
                observation.identity.started_at,
                job.owner_process_started_at,
            )
        if observation.state == PROCESS_ABSENT:
            return False
        # Another host, or a PID whose creation time could not be read.
        # Time is used only in that case. A live matching process returned above.
        if job.lease_expires_at is None:
            return False
        return instant_before(now, job.lease_expires_at)

    def _abandon(self, job):
        matches = self.jobs.unassigned_reports(job.as_of)
        finished_at = self.clock.now()
        if len(matches) == 1:
            match = matches[0]
            self.jobs.finish_if_running(
                job.job_id,
                STATUS_COMPLETED,
                finished_at=finished_at,
                report_id=match.report_id,
                idempotency_key=match.idempotency_key,
                error_text=None,
            )
            return
        if not matches:
            detail = "abandoned process had no matching desk report"
        else:
            identifiers = ", ".join(str(match.report_id) for match in matches)
            detail = f"abandoned process matched multiple desk reports: {identifiers}"
        self.jobs.finish_if_running(
            job.job_id,
            STATUS_INTERRUPTED,
            finished_at=finished_at,
            report_id=None,
            idempotency_key=None,
            error_text=detail,
        )

    def _record(self, job_id, result):
        key = result.idempotency_key if isinstance(result.idempotency_key, UUID) else None
        if result.persistence_status == PERSISTENCE_SAVED and result.report_id is not None:
            return self._finish(
                job_id,
                STATUS_COMPLETED,
                report_id=result.report_id,
                idempotency_key=key,
                error_text=None,
            )
        if result.persistence_status == PERSISTENCE_FAILED or (
            result.persistence_status == PERSISTENCE_SAVED and result.report_id is None
        ):
            reason = result.persistence_error or "the report was not saved"
            return self._finish(
                job_id,
                STATUS_PERSISTENCE_FAILED,
                report_id=None,
                idempotency_key=key,
                error_text=reason,
            )
        if result.persistence_status == PERSISTENCE_NOT_ATTEMPTED:
            reason = result.orchestration_error or "orchestration did not return a report"
            return self._finish(
                job_id,
                STATUS_ORCHESTRATION_FAILED,
                report_id=None,
                idempotency_key=key,
                error_text=reason,
            )
        return self._finish(
            job_id,
            STATUS_ORCHESTRATION_FAILED,
            report_id=None,
            idempotency_key=key,
            error_text="application service returned an unknown persistence status",
        )

    def _finish(self, job_id, status, *, report_id, idempotency_key, error_text):
        updated = self.jobs.finish_if_running(
            job_id,
            status,
            finished_at=self.clock.now(),
            report_id=report_id,
            idempotency_key=idempotency_key,
            error_text=error_text,
        )
        self.commit()
        if updated is None:
            return DeskRunOutcome(
                status=STATUS_INTERRUPTED,
                job_id=job_id,
                reason="the running job changed before its result was recorded",
            )
        return DeskRunOutcome(
            status=updated.status,
            job_id=updated.job_id,
            report_id=updated.report_id,
            reason=updated.error_text,
            idempotency_key=updated.idempotency_key,
        )


def _origin(value):
    if value is None:
        return None
    text = str(value).strip().upper()
    if text == "LIVE":
        raise RunRequestError("data origin LIVE is not accepted")
    if text not in _ORIGINS:
        raise RunRequestError("data origin must be HISTORICAL or SYNTHETIC")
    return text


def _label(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    return text
