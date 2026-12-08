"""Persist desk jobs. The caller owns the transaction.

insert and finish do not commit or roll back. A unique violation on the
single running slot raises SlotBusy and leaves the transaction aborted.
The caller rolls that transaction back.
"""

import psycopg

from src.desk_control.errors import SlotBusy
from src.desk_control.models import DeskJob, MatchedReport

_COLUMNS = """
    job_id,
    trading_date,
    as_of,
    trigger_kind,
    data_origin,
    data_label,
    status,
    idempotency_key,
    report_id,
    error_text,
    owner_host,
    owner_pid,
    owner_process_started_at,
    requested_at,
    started_at,
    finished_at,
    lease_expires_at
"""

_INSERT_SKIPPED = f"""
INSERT INTO desk_jobs (
    trading_date,
    as_of,
    trigger_kind,
    data_origin,
    data_label,
    status,
    error_text,
    requested_at,
    finished_at
) VALUES (%s, %s, %s, %s, %s, 'SKIPPED', %s, %s, %s)
RETURNING {_COLUMNS}
"""

_INSERT_RUNNING = f"""
INSERT INTO desk_jobs (
    trading_date,
    as_of,
    trigger_kind,
    data_origin,
    data_label,
    status,
    owner_host,
    owner_pid,
    owner_process_started_at,
    requested_at,
    started_at,
    lease_expires_at
) VALUES (%s, %s, %s, %s, %s, 'RUNNING', %s, %s, %s, %s, %s, %s)
RETURNING {_COLUMNS}
"""

_SELECT_RUNNING = f"""
SELECT {_COLUMNS}
FROM desk_jobs
WHERE status = 'RUNNING'
ORDER BY job_id
"""

_SELECT_ONE = f"""
SELECT {_COLUMNS}
FROM desk_jobs
WHERE job_id = %s
"""

_UNASSIGNED_REPORTS = """
SELECT report_id, idempotency_key, evaluated_at
FROM desk_reports
WHERE evaluated_at = %s
  AND NOT EXISTS (
      SELECT 1
      FROM desk_jobs
      WHERE desk_jobs.report_id = desk_reports.report_id
  )
ORDER BY report_id
"""

_FINISH = f"""
UPDATE desk_jobs
SET status = %s,
    finished_at = %s,
    lease_expires_at = NULL,
    report_id = %s,
    idempotency_key = %s,
    error_text = %s
WHERE job_id = %s
  AND status = 'RUNNING'
RETURNING {_COLUMNS}
"""


class DeskJobRepository:
    """Read and write desk_jobs on a caller-owned connection."""

    def __init__(self, connection):
        if connection is None:
            raise ValueError("a database connection is required")
        self.connection = connection

    def insert_skipped(
        self,
        *,
        trading_date,
        as_of,
        trigger_kind,
        data_origin,
        data_label,
        error_text,
        requested_at,
        finished_at,
    ):
        """Record a skip. The row has no owner and no lease."""
        return self._insert(
            _INSERT_SKIPPED,
            (
                trading_date,
                as_of,
                trigger_kind,
                data_origin,
                data_label,
                error_text,
                requested_at,
                finished_at,
            ),
        )

    def insert_running(
        self,
        *,
        trading_date,
        as_of,
        trigger_kind,
        data_origin,
        data_label,
        owner_host,
        owner_pid,
        owner_process_started_at,
        requested_at,
        started_at,
        lease_expires_at,
    ):
        """Acquire the single running slot.

        SlotBusy means another committed or uncommitted RUNNING row won.
        """
        try:
            return self._insert(
                _INSERT_RUNNING,
                (
                    trading_date,
                    as_of,
                    trigger_kind,
                    data_origin,
                    data_label,
                    owner_host,
                    owner_pid,
                    owner_process_started_at,
                    requested_at,
                    started_at,
                    lease_expires_at,
                ),
            )
        except psycopg.errors.UniqueViolation as error:
            raise SlotBusy("a desk job is already running") from error

    def list_running(self):
        """Return RUNNING jobs. The partial unique index allows one."""
        with self.connection.cursor() as cursor:
            cursor.execute(_SELECT_RUNNING)
            rows = cursor.fetchall()
        return tuple(_job(row) for row in rows)

    def get(self, job_id):
        with self.connection.cursor() as cursor:
            cursor.execute(_SELECT_ONE, (job_id,))
            row = cursor.fetchone()
        if row is None:
            return None
        return _job(row)

    def unassigned_reports(self, evaluated_at):
        """Reports saved at this as-of instant and not linked to a job.

        The query does not modify desk_reports.
        """
        with self.connection.cursor() as cursor:
            cursor.execute(_UNASSIGNED_REPORTS, (evaluated_at,))
            rows = cursor.fetchall()
        return tuple(
            MatchedReport(
                report_id=row[0],
                idempotency_key=row[1],
                evaluated_at=row[2],
            )
            for row in rows
        )

    def finish_if_running(
        self,
        job_id,
        status,
        *,
        finished_at,
        report_id=None,
        idempotency_key=None,
        error_text=None,
    ):
        """Move a job out of RUNNING. Return None if it was no longer RUNNING."""
        with self.connection.cursor() as cursor:
            cursor.execute(
                _FINISH,
                (status, finished_at, report_id, idempotency_key, error_text, job_id),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return _job(row)

    def _insert(self, statement, params):
        with self.connection.cursor() as cursor:
            cursor.execute(statement, params)
            return _job(cursor.fetchone())


def _job(row):
    return DeskJob(*row)
