"""Persist a DeskReport. The caller owns the transaction.

save does not commit or roll back. ON CONFLICT DO NOTHING avoids a second
row and does not update the stored report. A matching document returns the
existing id. A different document raises DeskReportConflictError.
"""

from dataclasses import dataclass
from datetime import datetime
import json
from uuid import UUID

from src.database.report_codec import canonical_json, decode_report, encode_report
from src.orchestration.models import DeskReport


class DeskReportError(ValueError):
    """The report cannot be saved or read as given."""


class DeskReportConflictError(DeskReportError):
    """This idempotency key already stores a different report."""


@dataclass(frozen=True)
class StoredDeskReport:
    """A report row. created_at is the database insert time, not a market time."""

    report_id: int
    idempotency_key: UUID
    created_at: datetime
    report: DeskReport


_INSERT_REPORT = """
INSERT INTO desk_reports (
    idempotency_key,
    trading_date,
    evaluated_at,
    status,
    candidate_outcome,
    request_error,
    note,
    report_document
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
ON CONFLICT (idempotency_key) DO NOTHING
RETURNING report_id
"""

_INSERT_LINK = """
INSERT INTO desk_report_runs (
    report_id,
    component,
    run_id,
    execution_status
) VALUES (%s, %s, %s, %s)
"""

_SELECT_EXISTING = """
SELECT report_id, report_document
FROM desk_reports
WHERE idempotency_key = %s
"""

_SELECT_ONE = """
SELECT report_id, idempotency_key, created_at, report_document
FROM desk_reports
WHERE report_id = %s
"""

_SELECT_DATE = """
SELECT report_id, idempotency_key, created_at, report_document
FROM desk_reports
WHERE trading_date = %s
ORDER BY created_at DESC, report_id DESC
"""


class DeskReportRepository:
    """Insert and read desk reports on a caller-owned connection."""

    def __init__(self, connection):
        if connection is None:
            raise DeskReportError("a database connection is required")
        self.connection = connection

    def save(self, report, idempotency_key):
        """Insert the report and return its id.

        The same key with the same document returns the existing id.
        The same key with a different document raises DeskReportConflictError.
        The stored row is never updated.
        """
        if not isinstance(report, DeskReport):
            raise DeskReportError("report must be a DeskReport")
        key = _uuid(idempotency_key)
        document = encode_report(report)
        payload = canonical_json(document)
        with self.connection.cursor() as cursor:
            cursor.execute(
                _INSERT_REPORT,
                (
                    key,
                    report.trading_date,
                    report.evaluated_at,
                    report.status,
                    report.candidate_outcome,
                    report.request_error,
                    report.note,
                    payload,
                ),
            )
            inserted = cursor.fetchone()
            if inserted is not None:
                report_id = inserted[0]
                _insert_links(cursor, report_id, report)
                return report_id
            cursor.execute(_SELECT_EXISTING, (key,))
            existing = cursor.fetchone()
        if existing is None:
            raise DeskReportError("the existing report row could not be read")
        existing_id, existing_document = existing
        if canonical_json(_json_document(existing_document)) != payload:
            raise DeskReportConflictError(
                f"idempotency key {key} already stores a different report"
            )
        return existing_id

    def get(self, report_id):
        """Return one stored report, or None when the id is absent."""
        with self.connection.cursor() as cursor:
            cursor.execute(_SELECT_ONE, (report_id,))
            row = cursor.fetchone()
        if row is None:
            return None
        return _stored(row)

    def list_for_trading_date(self, trading_date):
        """Return every report for that date, newest insert first.

        Rows with a null trading date are not included.
        """
        with self.connection.cursor() as cursor:
            cursor.execute(_SELECT_DATE, (trading_date,))
            rows = cursor.fetchall()
        return tuple(_stored(row) for row in rows)


def _uuid(value):
    if not isinstance(value, UUID):
        raise DeskReportError("idempotency_key must be a UUID")
    return value


def _insert_links(cursor, report_id, report):
    """Link executions that already have an audit run id. Null ids are skipped."""
    for execution in report.executions:
        run_id = execution.run_id
        if run_id is None:
            continue
        if isinstance(run_id, bool) or not isinstance(run_id, int):
            raise DeskReportError("audit run_id must be an int or null")
        cursor.execute(
            _INSERT_LINK,
            (report_id, execution.component, run_id, execution.status),
        )


def _json_document(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


def _stored(row):
    return StoredDeskReport(
        report_id=row[0],
        idempotency_key=row[1],
        created_at=row[2],
        report=decode_report(_json_document(row[3])),
    )
