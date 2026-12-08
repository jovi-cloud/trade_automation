"""Run the desk once and store the report that run produced.

The orchestrator is called once per run. retry_save does not call it again
and does not create a new idempotency key.

Transaction ownership:

- A repository passed to this service already has a connection. The caller
  owns that transaction. This service does not commit or roll it back.
- A connection passed to this service is also caller-owned. The service
  builds a DeskReportRepository on it and does not commit or roll it back.
  If save fails, PostgreSQL aborts that transaction. The caller's rollback
  removes the report row and any report-run links together.
- When neither is passed, this service opens a connection, commits after a
  successful save, and rolls the transaction back after a failed save
  before closing the connection. DeskReportRepository still does not
  commit or roll back.
"""

from uuid import UUID, uuid4

from src.application.errors import ApplicationError
from src.application.models import (
    PERSISTENCE_FAILED,
    PERSISTENCE_NOT_ATTEMPTED,
    PERSISTENCE_SAVED,
    DeskApplicationResult,
)
from src.database.desk_reports import DeskReportRepository
from src.orchestration.models import DeskReport


def _error_text(error):
    return f"{type(error).__name__}: {error}"


class DailyDeskService:
    """Connect the orchestrator to report persistence."""

    def __init__(self, orchestrator, repository=None, connection=None, connect=None, repository_factory=None):
        if orchestrator is None:
            raise ApplicationError("orchestrator is required")
        self.orchestrator = orchestrator
        self.repository = repository
        self.connection = connection
        self.connect = connect
        self.repository_factory = repository_factory if repository_factory is not None else DeskReportRepository

    def run(self, instruments, bars, as_of, benchmark_bars=(), *, previous_closes=None):
        """Orchestrate once, then save that report under a new idempotency key."""
        key = uuid4()
        extra_kwargs = (
            {"previous_closes": previous_closes}
            if previous_closes is not None
            else {}
        )
        try:
            report = self.orchestrator.run(
                instruments,
                bars,
                as_of,
                benchmark_bars,
                **extra_kwargs,
            )
        except Exception as error:
            return _orchestration_failure(key, error)
        if not isinstance(report, DeskReport):
            return _orchestration_failure(
                key,
                ApplicationError("orchestrator did not return a DeskReport"),
            )
        return self._save_result(report, key)

    def retry_save(self, report, idempotency_key):
        """Save an existing report with the key from the failed attempt.

        This does not call the orchestrator and does not create a new key.
        """
        if not isinstance(report, DeskReport):
            raise ApplicationError("retry requires the original DeskReport")
        if not isinstance(idempotency_key, UUID):
            raise ApplicationError("retry requires the original UUID idempotency key")
        return self._save_result(report, idempotency_key)

    def _save_result(self, report, key):
        try:
            report_id = self._persist(report, key)
        except Exception as error:
            return DeskApplicationResult(
                report=report,
                idempotency_key=key,
                report_id=None,
                persistence_status=PERSISTENCE_FAILED,
                persistence_error=_error_text(error),
            )
        return DeskApplicationResult(
            report=report,
            idempotency_key=key,
            report_id=report_id,
            persistence_status=PERSISTENCE_SAVED,
        )

    def _persist(self, report, key):
        if self.repository is not None:
            return self.repository.save(report, key)
        if self.connection is not None:
            return self.repository_factory(self.connection).save(report, key)
        connection = self._open()
        repository = self.repository_factory(connection)
        try:
            report_id = repository.save(report, key)
            connection.commit()
            return report_id
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _open(self):
        connect = self.connect
        if connect is None:
            from src.database.connection import get_connection

            connect = get_connection
        return connect()


def _orchestration_failure(key, error):
    return DeskApplicationResult(
        report=None,
        idempotency_key=key,
        report_id=None,
        persistence_status=PERSISTENCE_NOT_ATTEMPTED,
        orchestration_error=_error_text(error),
    )
