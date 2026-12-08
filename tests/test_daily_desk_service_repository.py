"""PostgreSQL tests for the desk application service.

These tests use the project database and the real DeskReportRepository.
They leave the transaction uncommitted and roll it back. They do not use
an in-memory database. If PostgreSQL is unreachable, or the desk report
tables are missing, the tests are skipped.
"""

from datetime import datetime
import unittest

from src.application import PERSISTENCE_FAILED, PERSISTENCE_SAVED, DailyDeskService
from src.database.connection import get_connection
from src.database.desk_reports import DeskReportRepository
from src.market_data import IST
from src.orchestration.models import (
    AUDIT_NOT_RECORDED,
    COMPONENT_SENTIMENT,
    EXECUTION_COMPLETED,
    OUTCOME_NONE,
    STATUS_COMPLETED,
    ComponentExecution,
    DeskReport,
)

AS_OF = datetime(2024, 1, 15, 10, 0, tzinfo=IST)


def desk_report(run_id):
    return DeskReport(
        evaluated_at=AS_OF,
        trading_date=AS_OF.date(),
        sentiment=None,
        scan=None,
        long_watchlist=(),
        short_watchlist=(),
        unranked=(),
        filtered_by_liquidity=(),
        evaluations=None,
        qualified_for_review=(),
        watch=(),
        excluded=(),
        insufficient_data=(),
        candidate_outcome=OUTCOME_NONE,
        data_quality_warnings=(),
        executions=(
            ComponentExecution(
                component=COMPONENT_SENTIMENT,
                status=EXECUTION_COMPLETED,
                error_type=None,
                error_text=None,
                skipped_reason=None,
                audit_status=AUDIT_NOT_RECORDED,
                audit_error_text=None,
                run_id=run_id,
            ),
        ),
        status=STATUS_COMPLETED,
        request_error=None,
        note="application service persistence test",
    )


class FixedOrchestrator:
    def __init__(self, produced):
        self.produced = produced
        self.calls = 0

    def run(self, instruments, bars, as_of, benchmark_bars=()):
        self.calls += 1
        return self.produced


class DailyDeskServiceRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            connection = get_connection()
        except Exception as error:
            raise unittest.SkipTest(
                f"PostgreSQL integration skipped ({type(error).__name__})"
            ) from error
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT to_regclass('public.desk_reports'),
                           to_regclass('public.desk_report_runs')
                    """
                )
                reports, links = cursor.fetchone()
                if reports is None or links is None:
                    raise unittest.SkipTest(
                        "PostgreSQL integration skipped: desk report tables are not installed"
                    )
                cls.protected_counts = _counts(cursor)
            connection.rollback()
        finally:
            connection.close()

    def setUp(self):
        self.connection = get_connection()
        self.repository = DeskReportRepository(self.connection)

    def tearDown(self):
        try:
            self.connection.rollback()
        finally:
            self.connection.close()
        self._guard_database()

    def test_save_and_retry_use_one_report_id_until_rollback(self):
        produced = desk_report(None)
        orchestrator = FixedOrchestrator(produced)
        service = DailyDeskService(
            orchestrator,
            repository=self.repository,
            connection=self.connection,
        )

        first = service.run((), (), AS_OF)
        second = service.retry_save(first.report, first.idempotency_key)

        self.assertEqual(orchestrator.calls, 1)
        self.assertIs(first.report, produced)
        self.assertEqual(first.persistence_status, PERSISTENCE_SAVED)
        self.assertEqual(second.report_id, first.report_id)
        self.assertEqual(second.idempotency_key, first.idempotency_key)
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM desk_reports WHERE idempotency_key = %s",
                (first.idempotency_key,),
            )
            visible_here = cursor.fetchone()[0]
        self.assertEqual(visible_here, 1)
        self.assertEqual(self._visible_elsewhere(first.idempotency_key), 0)
        self.connection.rollback()
        self.assertEqual(self._visible_elsewhere(first.idempotency_key), 0)

    def test_failed_link_insert_rolls_back_with_the_report_row(self):
        missing = self._absent_run_id()
        produced = desk_report(missing)
        service = DailyDeskService(
            FixedOrchestrator(produced),
            repository=self.repository,
            connection=self.connection,
        )

        result = service.run((), (), AS_OF)

        self.assertIs(result.report, produced)
        self.assertEqual(result.persistence_status, PERSISTENCE_FAILED)
        self.assertIsNone(result.report_id)
        self.assertIn("ForeignKeyViolation", result.persistence_error)
        self.connection.rollback()
        with self.connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM desk_reports")
            reports = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM desk_report_runs")
            links = cursor.fetchone()[0]
        self.assertEqual(reports, self.protected_counts["desk_reports"])
        self.assertEqual(links, self.protected_counts["desk_report_runs"])

    def _absent_run_id(self):
        with self.connection.cursor() as cursor:
            cursor.execute("SELECT COALESCE(MAX(run_id), 0) + 1 FROM agent_runs")
            return cursor.fetchone()[0]

    def _visible_elsewhere(self, key):
        other = get_connection()
        try:
            with other.cursor() as cursor:
                cursor.execute(
                    "SELECT COUNT(*) FROM desk_reports WHERE idempotency_key = %s",
                    (key,),
                )
                count = cursor.fetchone()[0]
            other.rollback()
        finally:
            other.close()
        return count

    def _guard_database(self):
        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                counts = _counts(cursor)
            connection.rollback()
        finally:
            connection.close()
        self.assertEqual(counts, self.protected_counts)


def _counts(cursor):
    counts = {}
    for table in (
        "desk_reports",
        "desk_report_runs",
        "agent_runs",
        "trades",
        "trade_signals",
        "trade_events",
    ):
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        counts[table] = cursor.fetchone()[0]
    return counts


if __name__ == "__main__":
    unittest.main()
