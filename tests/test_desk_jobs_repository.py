"""PostgreSQL tests for desk job run control.

These tests use the project database. They do not replace it with an
in-memory database. Uncommitted work is rolled back. Committed job rows
use a ZZZTEST label and are deleted. Desk reports and agent runs are not
left committed. If PostgreSQL is unreachable, the tests are skipped.
"""

from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
import unittest

import psycopg

from src.database.connection import get_connection
from src.desk_control.controller import DeskRunController
from src.desk_control.errors import SlotBusy
from src.desk_control.jobs import DeskJobRepository
from src.desk_control.models import (
    ORIGIN_HISTORICAL,
    STATUS_COMPLETED,
    STATUS_INTERRUPTED,
    STATUS_ORCHESTRATION_FAILED,
    STATUS_PERSISTENCE_FAILED,
    STATUS_REFUSED,
    STATUS_RUNNING,
    STATUS_SKIPPED,
    TRIGGER_MANUAL,
    DeskRunRequest,
)
from src.desk_control.process import WindowsProcessInspector
from src.market_data import IST

ROOT = Path(__file__).resolve().parents[1]
WHEN = datetime(2024, 1, 15, 10, 0, tzinfo=IST)
LABEL = "ZZZTEST desk job"


class DeskJobRepositoryTests(unittest.TestCase):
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
                cursor.execute("SELECT to_regclass('public.desk_jobs')")
                cls.jobs_installed = cursor.fetchone()[0] is not None
                if cls.jobs_installed:
                    cursor.execute(
                        """
                        DELETE FROM desk_jobs
                        WHERE data_label LIKE 'ZZZTEST%'
                        """
                    )
                    cursor.execute(
                        """
                        SELECT job_id
                        FROM desk_jobs
                        WHERE status = 'RUNNING'
                          AND (data_label IS NULL OR data_label NOT LIKE 'ZZZTEST%')
                        """
                    )
                    cls.foreign_running = cursor.fetchone() is not None
                else:
                    cls.foreign_running = False
                if cls.jobs_installed:
                    connection.commit()
                cls.protected_counts = _counts(cursor) if cls.jobs_installed else None
            if not cls.jobs_installed:
                connection.rollback()
        finally:
            connection.close()

    def setUp(self):
        self.connection = get_connection()
        self.repository = DeskJobRepository(self.connection)

    def tearDown(self):
        try:
            self.connection.rollback()
        finally:
            self.connection.close()
        if self.jobs_installed:
            self._delete_test_jobs()
            self._guard_database()

    def test_partial_unique_index_allows_one_running_job(self):
        self._require_slot()
        definition = self._index_definition("one_running_desk_job")
        self.assertIn("UNIQUE", definition.upper())
        self.assertIn("RUNNING", definition)
        self.repository.insert_running(**self._running())
        with self.assertRaises(SlotBusy):
            self.repository.insert_running(**self._running())

    def test_two_connections_compete_for_the_slot(self):
        self._require_slot()
        first = get_connection()
        second = get_connection()
        job_id = None
        try:
            job = DeskJobRepository(first).insert_running(**self._running())
            first.commit()
            job_id = job.job_id
            with self.assertRaises(SlotBusy):
                DeskJobRepository(second).insert_running(**self._running())
            second.rollback()
        finally:
            first.close()
            second.close()
            self._delete_test_jobs()
        self.assertIsNotNone(job_id)

    def test_job_state_transitions(self):
        self._require_slot()
        running = self.repository.insert_running(**self._running())
        failed = self.repository.finish_if_running(
            running.job_id,
            STATUS_PERSISTENCE_FAILED,
            finished_at=WHEN,
            idempotency_key=uuid4(),
            error_text="RuntimeError: disk full",
        )
        self.assertEqual(failed.status, STATUS_PERSISTENCE_FAILED)
        self.assertIsNone(failed.report_id)
        self.assertIsNone(failed.lease_expires_at)
        self.assertEqual(failed.finished_at, WHEN)
        self.assertIsNotNone(failed.started_at)

        self.connection.rollback()
        running = self.repository.insert_running(**self._running())
        interrupted = self.repository.finish_if_running(
            running.job_id,
            STATUS_INTERRUPTED,
            finished_at=WHEN,
            error_text="abandoned process had no matching desk report",
        )
        self.assertEqual(interrupted.status, STATUS_INTERRUPTED)
        self.assertIsNone(interrupted.report_id)

        self.connection.rollback()
        running = self.repository.insert_running(**self._running())
        orchestration = self.repository.finish_if_running(
            running.job_id,
            STATUS_ORCHESTRATION_FAILED,
            finished_at=WHEN,
            idempotency_key=uuid4(),
            error_text="RuntimeError: orchestrator exploded",
        )
        self.assertEqual(orchestration.status, STATUS_ORCHESTRATION_FAILED)
        self.assertIsNone(orchestration.report_id)

    def test_conditional_recovery_update(self):
        self._require_slot()
        first = get_connection()
        second = get_connection()
        try:
            job = DeskJobRepository(first).insert_running(**self._running())
            first.commit()
            updated = DeskJobRepository(second).finish_if_running(
                job.job_id,
                STATUS_INTERRUPTED,
                finished_at=WHEN,
                error_text="abandoned process had no matching desk report",
            )
            second.commit()
            self.assertEqual(updated.status, STATUS_INTERRUPTED)
            again = DeskJobRepository(first).finish_if_running(
                job.job_id,
                STATUS_INTERRUPTED,
                finished_at=WHEN,
                error_text="second recovery",
            )
            self.assertIsNone(again)
            stored = DeskJobRepository(first).get(job.job_id)
            self.assertEqual(stored.error_text, "abandoned process had no matching desk report")
            first.rollback()
        finally:
            first.close()
            second.close()
            self._delete_test_jobs()

    def test_report_foreign_key(self):
        self._require_slot()
        key = uuid4()
        report_id = self._insert_report(key)
        running = self.repository.insert_running(**self._running(as_of=WHEN))
        completed = self.repository.finish_if_running(
            running.job_id,
            STATUS_COMPLETED,
            finished_at=WHEN,
            report_id=report_id,
            idempotency_key=key,
        )
        self.assertEqual(completed.report_id, report_id)
        self.assertEqual(completed.status, STATUS_COMPLETED)
        other = get_connection()
        try:
            with other.cursor() as cursor:
                cursor.execute(
                    "SELECT COUNT(*) FROM desk_reports WHERE idempotency_key = %s",
                    (key,),
                )
                visible = cursor.fetchone()[0]
            other.rollback()
        finally:
            other.close()
        self.assertEqual(visible, 0)

        self.connection.rollback()
        running = self.repository.insert_running(**self._running())
        missing = self._absent_report_id()
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            self.repository.finish_if_running(
                running.job_id,
                STATUS_COMPLETED,
                finished_at=WHEN,
                report_id=missing,
                idempotency_key=uuid4(),
            )

    def test_uncommitted_job_is_invisible_and_rolls_back(self):
        self._require_slot()
        job = self.repository.insert_running(**self._running())
        other = get_connection()
        try:
            with other.cursor() as cursor:
                cursor.execute(
                    "SELECT COUNT(*) FROM desk_jobs WHERE job_id = %s",
                    (job.job_id,),
                )
                visible = cursor.fetchone()[0]
            other.rollback()
        finally:
            other.close()
        self.assertEqual(visible, 0)
        self.connection.rollback()
        self.assertIsNone(self.repository.get(job.job_id))

    def test_constraints_reject_live_skipped_lease_and_report_without_completion(self):
        self._require_slot()
        with self.assertRaises(psycopg.errors.CheckViolation):
            self._raw_running(data_origin="LIVE")
        self.connection.rollback()
        with self.assertRaises(psycopg.errors.CheckViolation):
            self._raw_skipped(started_at=WHEN)
        self.connection.rollback()
        with self.assertRaises(psycopg.errors.CheckViolation):
            self._raw_running(lease_expires_at=None)
        self.connection.rollback()
        skipped = self.repository.insert_skipped(**self._skipped())
        self.assertEqual(skipped.status, STATUS_SKIPPED)
        self.assertIsNone(skipped.started_at)
        self.assertIsNone(skipped.lease_expires_at)
        self.assertIsNone(skipped.data_origin)
        self.assertIsNotNone(skipped.finished_at)

    def test_migration_objects(self):
        self._require_table()
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT conname
                FROM pg_constraint
                WHERE conrelid = 'public.desk_jobs'::regclass
                """
            )
            names = {row[0] for row in cursor.fetchall()}
            cursor.execute(
                """
                SELECT indexname
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND tablename = 'desk_jobs'
                """
            )
            indexes = {row[0] for row in cursor.fetchall()}
        self.assertIn("desk_jobs_data_origin_check", names)
        self.assertIn("desk_jobs_running_shape_check", names)
        self.assertIn("desk_jobs_skipped_shape_check", names)
        self.assertIn("desk_jobs_terminal_shape_check", names)
        self.assertIn("desk_jobs_report_link_check", names)
        self.assertIn("one_running_desk_job", indexes)
        self.assertIn("idx_desk_jobs_trading_date", indexes)

    def test_fresh_schema_initializes_without_duplicate_objects(self):
        # The database role cannot create a schema. pg_temp is a session-local
        # schema, so this runs schema.sql without touching the installed tables.
        # public stays on the search path because PostgreSQL does not resolve a
        # trigger function from the temporary schema.
        script = (ROOT / "src" / "database" / "schema.sql").read_text(encoding="utf-8")
        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL search_path TO pg_temp, public")
                for statement in _split_sql(script):
                    cursor.execute(statement)
                cursor.execute(
                    "SELECT nspname FROM pg_namespace WHERE oid = pg_my_temp_schema()"
                )
                schema_name = cursor.fetchone()[0]
                cursor.execute(
                    """
                    SELECT c.relname
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = %s
                      AND c.relkind = 'r'
                    """,
                    (schema_name,),
                )
                tables = {row[0] for row in cursor.fetchall()}
                cursor.execute(
                    """
                    SELECT indexname
                    FROM pg_indexes
                    WHERE schemaname = %s
                    """,
                    (schema_name,),
                )
                indexes = [row[0] for row in cursor.fetchall()]
                cursor.execute(
                    """
                    SELECT count(*)
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                      AND c.relname = 'desk_reports'
                    """
                )
                public_reports = cursor.fetchone()[0]
            self.assertIn("desk_jobs", tables)
            self.assertIn("desk_reports", tables)
            self.assertIn("desk_report_runs", tables)
            self.assertEqual(public_reports, 1)
            self.assertEqual(indexes.count("one_running_desk_job"), 1)
            self.assertEqual(indexes.count("desk_reports_pkey"), 1)
            self.assertEqual(indexes.count("idx_desk_jobs_trading_date"), 1)
        finally:
            connection.rollback()
            connection.close()

    def test_alive_owner_blocks_a_second_connection(self):
        self._require_slot()
        if os_name_is_not_windows():
            self.skipTest("Windows process identity")
        inspector = WindowsProcessInspector()
        current = inspector.current()
        first = get_connection()
        second = get_connection()
        try:
            fields = self._running()
            fields["owner_host"] = current.host
            fields["owner_pid"] = current.pid
            fields["owner_process_started_at"] = current.started_at
            fields["lease_expires_at"] = WHEN - timedelta(minutes=1)
            DeskJobRepository(first).insert_running(**fields)
            first.commit()
            service = _QuietService()
            outcome = DeskRunController(
                DeskJobRepository(second),
                service,
                inspector,
                _Clock(WHEN),
                commit=second.commit,
            ).execute(
                DeskRunRequest(
                    trigger_kind=TRIGGER_MANUAL,
                    as_of=WHEN,
                    data_origin=ORIGIN_HISTORICAL,
                    data_label=LABEL,
                    instruments=(),
                    bars=(),
                )
            )
            self.assertEqual(outcome.status, STATUS_REFUSED)
            self.assertEqual(service.calls, 0)
            second.rollback()
        finally:
            first.close()
            second.close()
            self._delete_test_jobs()

    def _require_table(self):
        if not self.jobs_installed:
            self.skipTest("PostgreSQL integration skipped: desk_jobs is not installed")

    def _require_slot(self):
        self._require_table()
        if self.foreign_running:
            self.skipTest("a non-test desk job is RUNNING")

    def _running(self, as_of=WHEN):
        return {
            "trading_date": as_of.astimezone(IST).date(),
            "as_of": as_of,
            "trigger_kind": TRIGGER_MANUAL,
            "data_origin": ORIGIN_HISTORICAL,
            "data_label": LABEL,
            "owner_host": "test-host",
            "owner_pid": 4242,
            "owner_process_started_at": WHEN,
            "requested_at": WHEN,
            "started_at": WHEN,
            "lease_expires_at": WHEN + timedelta(minutes=30),
        }

    def _skipped(self):
        return {
            "trading_date": WHEN.date(),
            "as_of": WHEN,
            "trigger_kind": "SCHEDULED",
            "data_origin": None,
            "data_label": None,
            "error_text": "no dataset configured",
            "requested_at": WHEN,
            "finished_at": WHEN,
        }

    def _raw_running(self, **overrides):
        fields = self._running()
        fields.update(overrides)
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO desk_jobs (
                    trading_date, as_of, trigger_kind, data_origin, data_label,
                    status, owner_host, owner_pid, owner_process_started_at,
                    requested_at, started_at, lease_expires_at
                ) VALUES (
                    %s, %s, %s, %s, %s, 'RUNNING', %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    fields["trading_date"],
                    fields["as_of"],
                    fields["trigger_kind"],
                    fields["data_origin"],
                    fields["data_label"],
                    fields["owner_host"],
                    fields["owner_pid"],
                    fields["owner_process_started_at"],
                    fields["requested_at"],
                    fields["started_at"],
                    fields["lease_expires_at"],
                ),
            )

    def _raw_skipped(self, started_at):
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO desk_jobs (
                    trading_date, as_of, trigger_kind, status,
                    requested_at, started_at, finished_at
                ) VALUES (%s, %s, 'SCHEDULED', 'SKIPPED', %s, %s, %s)
                """,
                (WHEN.date(), WHEN, WHEN, started_at, WHEN),
            )

    def _insert_report(self, key):
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO desk_reports (
                    idempotency_key, trading_date, evaluated_at, status,
                    candidate_outcome, request_error, note, report_document
                ) VALUES (
                    %s, %s, %s, 'COMPLETED', 'NO_TRADE_CANDIDATES',
                    NULL, 'job foreign key test', '{}'::jsonb
                )
                RETURNING report_id
                """,
                (key, WHEN.date(), WHEN),
            )
            return cursor.fetchone()[0]

    def _absent_report_id(self):
        with self.connection.cursor() as cursor:
            cursor.execute("SELECT COALESCE(MAX(report_id), 0) + 1 FROM desk_reports")
            return cursor.fetchone()[0]

    def _index_definition(self, name):
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT indexdef
                FROM pg_indexes
                WHERE schemaname = 'public' AND indexname = %s
                """,
                (name,),
            )
            row = cursor.fetchone()
        self.assertIsNotNone(row)
        return row[0]

    def _delete_test_jobs(self):
        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM desk_jobs WHERE data_label LIKE 'ZZZTEST%'"
                )
            connection.commit()
        finally:
            connection.close()

    def _guard_database(self):
        if self.protected_counts is None:
            return
        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                counts = _counts(cursor)
            connection.rollback()
        finally:
            connection.close()
        self.assertEqual(counts, self.protected_counts)


class _Clock:
    def __init__(self, instant):
        self.instant = instant

    def now(self):
        return self.instant


class _QuietService:
    def __init__(self):
        self.calls = 0

    def run(self, instruments, bars, as_of, benchmark_bars=()):
        self.calls += 1
        raise AssertionError("the service must not be called while the slot is held")


def os_name_is_not_windows():
    import os

    return os.name != "nt"


def _counts(cursor):
    counts = {}
    for table in (
        "desk_reports",
        "desk_report_runs",
        "desk_jobs",
        "agent_runs",
        "trades",
        "trade_signals",
        "trade_events",
    ):
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        counts[table] = cursor.fetchone()[0]
    return counts


def _split_sql(script):
    statements = []
    current = []
    in_dollar = False
    index = 0
    while index < len(script):
        if script.startswith("$$", index):
            in_dollar = not in_dollar
            current.append("$$")
            index += 2
            continue
        character = script[index]
        if character == ";" and not in_dollar:
            text = "".join(current).strip()
            if text:
                statements.append(text)
            current = []
        else:
            current.append(character)
        index += 1
    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


if __name__ == "__main__":
    unittest.main()
