"""PostgreSQL integration tests for desk report persistence.

These tests connect to the project database. They roll back their own
transaction and do not substitute an in-memory database. If PostgreSQL
is unreachable, or the desk report tables are not installed, the tests
are skipped and are not reported as passed.
"""

from dataclasses import replace
from datetime import date, datetime
from uuid import uuid4
import unittest

import psycopg

from src.database.connection import get_connection
from src.database.desk_reports import DeskReportConflictError, DeskReportRepository
from src.orchestration.models import (
    AUDIT_COMPLETED,
    AUDIT_NOT_RECORDED,
    COMPONENT_EVALUATOR,
    COMPONENT_SCANNER,
    COMPONENT_SENTIMENT,
    EXECUTION_COMPLETED,
    EXECUTION_FAILED,
    EXECUTION_SKIPPED,
    OUTCOME_QUALIFIED,
    OUTCOME_UNAVAILABLE,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PARTIAL,
    ComponentExecution,
    DeskReport,
)
from tests.test_desk_report_codec import AS_OF, complete_report

TRADING_DAY = date(2024, 1, 15)


def execution(component, status, run_id, error_text=None, skipped_reason=None):
    return ComponentExecution(
        component=component,
        status=status,
        error_type=None if error_text is None else "RuntimeError",
        error_text=error_text,
        skipped_reason=skipped_reason,
        audit_status=AUDIT_NOT_RECORDED if run_id is None else AUDIT_COMPLETED,
        audit_error_text=None,
        run_id=run_id,
    )


def shell(status, outcome, trading_date, evaluated_at, executions, request_error=None):
    return DeskReport(
        evaluated_at=evaluated_at,
        trading_date=trading_date,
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
        candidate_outcome=outcome,
        data_quality_warnings=(),
        executions=executions,
        status=status,
        request_error=request_error,
        note="Stored desk note.",
    )


class DeskReportRepositoryTests(unittest.TestCase):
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

    def test_insert_and_retrieve_a_complete_report(self):
        report = complete_report()
        key = uuid4()

        report_id = self.repository.save(report, key)
        stored = self.repository.get(report_id)

        self.assertEqual(stored.report, report)
        self.assertEqual(stored.idempotency_key, key)
        self.assertEqual(stored.report.evaluated_at.isoformat(), "2024-01-15T10:00:00+05:30")
        self.assertEqual(
            stored.report.long_watchlist[0].latest_completed_timestamp.isoformat(),
            "2024-01-15T04:25:00+00:00",
        )
        self.assertEqual(
            stored.report.long_watchlist[0].relative_strength,
            report.long_watchlist[0].relative_strength,
        )
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT report_document::text FROM desk_reports WHERE report_id = %s",
                (report_id,),
            )
            document = cursor.fetchone()[0]
            cursor.execute(
                "SELECT COUNT(*) FROM desk_report_runs WHERE report_id = %s",
                (report_id,),
            )
            links = cursor.fetchone()[0]
        self.assertIn("0.00000010", document)
        self.assertIn("+05:30", document)
        self.assertIn("+00:00", document)
        self.assertEqual(links, 0)
        self._assert_uncommitted(key)

    def test_partial_and_failed_reports_are_stored(self):
        partial = shell(
            STATUS_PARTIAL,
            OUTCOME_UNAVAILABLE,
            TRADING_DAY,
            AS_OF,
            (
                execution(COMPONENT_SENTIMENT, EXECUTION_COMPLETED, None),
                execution(
                    COMPONENT_SCANNER,
                    EXECUTION_FAILED,
                    None,
                    error_text="RuntimeError: scanner exploded",
                ),
                execution(
                    COMPONENT_EVALUATOR,
                    EXECUTION_SKIPPED,
                    None,
                    skipped_reason="not run because the momentum scanner failed",
                ),
            ),
        )
        failed = shell(
            STATUS_FAILED,
            OUTCOME_UNAVAILABLE,
            TRADING_DAY,
            AS_OF,
            (execution(COMPONENT_SENTIMENT, EXECUTION_FAILED, None, error_text="SentimentError: down"),),
            request_error=None,
        )

        partial_id = self.repository.save(partial, uuid4())
        failed_id = self.repository.save(failed, uuid4())

        self.assertEqual(self.repository.get(partial_id).report, partial)
        self.assertIsNone(self.repository.get(partial_id).report.evaluations)
        self.assertEqual(self.repository.get(failed_id).report.status, STATUS_FAILED)
        self.assertEqual(
            self.repository.get(failed_id).report.executions[0].error_text,
            "SentimentError: down",
        )

    def test_reports_for_a_date_are_newest_first(self):
        first = replace(complete_report(), note="first")
        second = replace(complete_report(), note="second")
        other_day = replace(complete_report(), trading_date=date(2024, 1, 16), note="other")

        first_id = self.repository.save(first, uuid4())
        second_id = self.repository.save(second, uuid4())
        self.repository.save(other_day, uuid4())

        listed = self.repository.list_for_trading_date(TRADING_DAY)

        self.assertEqual([item.report_id for item in listed], [second_id, first_id])
        self.assertEqual([item.report.note for item in listed], ["second", "first"])

    def test_null_trading_date_is_retrieved_by_id(self):
        report = shell(
            STATUS_FAILED,
            OUTCOME_UNAVAILABLE,
            None,
            None,
            (execution(COMPONENT_SENTIMENT, EXECUTION_SKIPPED, None, skipped_reason="request rejected"),),
            request_error="as_of must be timezone-aware",
        )

        report_id = self.repository.save(report, uuid4())
        stored = self.repository.get(report_id)

        self.assertIsNone(stored.report.trading_date)
        self.assertIsNone(stored.report.evaluated_at)
        self.assertEqual(stored.report.request_error, "as_of must be timezone-aware")
        self.assertEqual(self.repository.list_for_trading_date(TRADING_DAY), ())

    def test_identical_retry_returns_the_same_id(self):
        report = complete_report()
        key = uuid4()

        first = self.repository.save(report, key)
        second = self.repository.save(report, key)

        self.assertEqual(first, second)
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM desk_reports WHERE idempotency_key = %s",
                (key,),
            )
            count = cursor.fetchone()[0]
        self.assertEqual(count, 1)

    def test_same_key_with_a_different_document_conflicts(self):
        report = complete_report()
        key = uuid4()
        report_id = self.repository.save(report, key)

        with self.assertRaises(DeskReportConflictError) as caught:
            self.repository.save(replace(report, note="a different report"), key)

        self.assertIn(str(key), str(caught.exception))
        self.assertEqual(self.repository.get(report_id).report.note, report.note)
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM desk_reports WHERE idempotency_key = %s",
                (key,),
            )
            count = cursor.fetchone()[0]
        self.assertEqual(count, 1)

    def test_concurrent_insert_waits_on_the_idempotency_key(self):
        report = complete_report()
        key = uuid4()
        self.repository.save(report, key)
        other = get_connection()
        try:
            with other.cursor() as cursor:
                cursor.execute("SET lock_timeout = '400ms'")
            with self.assertRaises(psycopg.errors.LockNotAvailable):
                DeskReportRepository(other).save(report, key)
        finally:
            other.rollback()
            other.close()

    def test_null_audit_ids_are_not_linked(self):
        before = self._agent_run_count()
        report = shell(
            STATUS_FAILED,
            OUTCOME_UNAVAILABLE,
            TRADING_DAY,
            AS_OF,
            (
                execution(COMPONENT_SENTIMENT, EXECUTION_FAILED, None, error_text="down"),
                execution(COMPONENT_SCANNER, EXECUTION_SKIPPED, None, skipped_reason="not run"),
            ),
        )

        report_id = self.repository.save(report, uuid4())

        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM desk_report_runs WHERE report_id = %s",
                (report_id,),
            )
            links = cursor.fetchone()[0]
        self.assertEqual(links, 0)
        self.assertEqual(self._agent_run_count(), before)
        self.assertIsNone(self.repository.get(report_id).report.executions[0].run_id)

    def test_existing_audit_run_is_linked(self):
        run_id = self._insert_agent_run("market_sentiment")
        report = shell(
            STATUS_PARTIAL,
            OUTCOME_UNAVAILABLE,
            TRADING_DAY,
            AS_OF,
            (
                execution(COMPONENT_SENTIMENT, EXECUTION_COMPLETED, run_id),
                execution(COMPONENT_EVALUATOR, EXECUTION_SKIPPED, None, skipped_reason="not run"),
            ),
        )

        report_id = self.repository.save(report, uuid4())

        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT component, run_id, execution_status
                FROM desk_report_runs
                WHERE report_id = %s
                ORDER BY component
                """,
                (report_id,),
            )
            links = cursor.fetchall()
        self.assertEqual(links, [(COMPONENT_SENTIMENT, run_id, EXECUTION_COMPLETED)])
        stored = self.repository.get(report_id).report.executions
        self.assertEqual(stored[0].run_id, run_id)
        self.assertIsNone(stored[1].run_id)

    def test_missing_audit_run_is_rejected(self):
        missing = self._absent_run_id()
        report = shell(
            STATUS_COMPLETED,
            OUTCOME_QUALIFIED,
            TRADING_DAY,
            AS_OF,
            (execution(COMPONENT_SENTIMENT, EXECUTION_COMPLETED, missing),),
        )

        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            self.repository.save(report, uuid4())

    def test_multiple_reports_share_a_trading_date(self):
        first_id = self.repository.save(replace(complete_report(), note="one"), uuid4())
        second_id = self.repository.save(replace(complete_report(), note="two"), uuid4())

        listed = self.repository.list_for_trading_date(TRADING_DAY)

        self.assertEqual([item.report_id for item in listed], [second_id, first_id])
        self.assertNotEqual(first_id, second_id)

    def test_update_and_delete_are_rejected(self):
        report_id = self.repository.save(complete_report(), uuid4())

        with self.assertRaises(psycopg.errors.RaiseException) as updated:
            with self.connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE desk_reports SET note = %s WHERE report_id = %s",
                    ("changed", report_id),
                )
        self.assertIn("insert-only", str(updated.exception))
        self.connection.rollback()

        report_id = self.repository.save(complete_report(), uuid4())
        with self.assertRaises(psycopg.errors.RaiseException) as deleted:
            with self.connection.cursor() as cursor:
                cursor.execute("DELETE FROM desk_reports WHERE report_id = %s", (report_id,))
        self.assertIn("insert-only", str(deleted.exception))

    def test_check_constraints_reject_unknown_labels(self):
        bad_status = replace(complete_report(), status="BROKEN")
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.repository.save(bad_status, uuid4())
        self.connection.rollback()

        bad_outcome = replace(complete_report(), candidate_outcome="MAYBE")
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.repository.save(bad_outcome, uuid4())

    def test_uncommitted_report_is_invisible_to_another_connection(self):
        key = uuid4()
        self.repository.save(complete_report(), key)
        self._assert_uncommitted(key)

    def _insert_agent_run(self, agent_name):
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO agent_runs (agent_name, status)
                VALUES (%s, 'COMPLETED')
                RETURNING run_id
                """,
                (agent_name,),
            )
            return cursor.fetchone()[0]

    def _absent_run_id(self):
        with self.connection.cursor() as cursor:
            cursor.execute("SELECT COALESCE(MAX(run_id), 0) + 1 FROM agent_runs")
            return cursor.fetchone()[0]

    def _agent_run_count(self):
        with self.connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM agent_runs")
            return cursor.fetchone()[0]

    def _assert_uncommitted(self, key):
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
        self.assertEqual(count, 0)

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
