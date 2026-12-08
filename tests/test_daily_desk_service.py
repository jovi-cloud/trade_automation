"""Application-service tests with injected fakes. No database connection."""

from datetime import datetime
from uuid import UUID, uuid4
import unittest

from src.application import (
    PERSISTENCE_FAILED,
    PERSISTENCE_NOT_ATTEMPTED,
    PERSISTENCE_SAVED,
    ApplicationError,
    DailyDeskService,
)
from src.database.desk_reports import DeskReportConflictError
from src.market_data import IST
from src.orchestration import MemoryAgentRunAudit, TradeDeskOrchestrator
from src.orchestration.models import (
    OUTCOME_UNAVAILABLE,
    STATUS_FAILED,
    DeskReport,
)

AS_OF = datetime(2024, 1, 15, 10, 0, tzinfo=IST)


def report(note="stored"):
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
        candidate_outcome=OUTCOME_UNAVAILABLE,
        data_quality_warnings=(),
        executions=(),
        status=STATUS_FAILED,
        request_error=None,
        note=note,
    )


class OrchestratorDouble:
    def __init__(self, result=None, error=None):
        self.result = report() if result is None and error is None else result
        self.error = error
        self.calls = []

    def run(self, instruments, bars, as_of, benchmark_bars=()):
        self.calls.append((instruments, bars, as_of, benchmark_bars))
        if self.error is not None:
            raise self.error
        return self.result


class RepositoryDouble:
    def __init__(self, error=None):
        self.error = error
        self.calls = []
        self.ids = {}

    def save(self, saved_report, key):
        self.calls.append((saved_report, key))
        if self.error is not None:
            raise self.error
        existing = self.ids.get(key)
        if existing is None:
            self.ids[key] = (saved_report, len(self.ids) + 1)
            return self.ids[key][1]
        previous, report_id = existing
        if previous != saved_report:
            raise DeskReportConflictError(f"idempotency key {key} already stores a different report")
        return report_id


class ConnectionLog:
    def __init__(self):
        self.events = []

    def commit(self):
        self.events.append("commit")

    def rollback(self):
        self.events.append("rollback")

    def close(self):
        self.events.append("close")


class DailyDeskServiceTests(unittest.TestCase):
    def test_successful_run_saves_the_orchestrator_report_once(self):
        produced = report()
        orchestrator = OrchestratorDouble(result=produced)
        repository = RepositoryDouble()
        bars = (object(),)
        instruments = (object(),)

        result = DailyDeskService(orchestrator, repository=repository).run(
            instruments,
            bars,
            AS_OF,
            (),
        )

        self.assertEqual(orchestrator.calls, [(instruments, bars, AS_OF, ())])
        self.assertEqual(len(repository.calls), 1)
        self.assertIs(repository.calls[0][0], produced)
        self.assertIs(result.report, produced)
        self.assertEqual(repository.calls[0][1], result.idempotency_key)
        self.assertIsInstance(result.idempotency_key, UUID)
        self.assertEqual(result.report_id, 1)
        self.assertEqual(result.persistence_status, PERSISTENCE_SAVED)
        self.assertIsNone(result.persistence_error)
        self.assertIsNone(result.orchestration_error)

    def test_orchestration_failure_does_not_invent_a_report(self):
        orchestrator = OrchestratorDouble(error=RuntimeError("orchestrator exploded"))
        repository = RepositoryDouble()

        result = DailyDeskService(orchestrator, repository=repository).run((), (), AS_OF)

        self.assertIsNone(result.report)
        self.assertEqual(result.persistence_status, PERSISTENCE_NOT_ATTEMPTED)
        self.assertEqual(result.orchestration_error, "RuntimeError: orchestrator exploded")
        self.assertIsNone(result.report_id)
        self.assertEqual(repository.calls, [])
        self.assertEqual(len(orchestrator.calls), 1)

    def test_persistence_failure_preserves_the_report_and_key(self):
        produced = report()
        orchestrator = OrchestratorDouble(result=produced)
        repository = RepositoryDouble(error=RuntimeError("disk full"))
        service = DailyDeskService(orchestrator, repository=repository)

        result = service.run((), (), AS_OF)

        self.assertIs(result.report, produced)
        self.assertEqual(result.report, produced)
        self.assertEqual(result.persistence_status, PERSISTENCE_FAILED)
        self.assertEqual(result.persistence_error, "RuntimeError: disk full")
        self.assertIsNone(result.report_id)
        self.assertEqual(len(repository.calls), 1)
        self.assertEqual(repository.calls[0][1], result.idempotency_key)
        self.assertEqual(len(orchestrator.calls), 1)

    def test_retry_saves_the_original_report_and_key_without_orchestrating(self):
        produced = report()
        orchestrator = OrchestratorDouble(result=produced)
        repository = RepositoryDouble(error=RuntimeError("disk full"))
        service = DailyDeskService(orchestrator, repository=repository)
        failed = service.run((), (), AS_OF)
        repository.error = None

        retried = service.retry_save(failed.report, failed.idempotency_key)

        self.assertEqual(len(orchestrator.calls), 1)
        self.assertEqual(len(repository.calls), 2)
        self.assertIs(repository.calls[1][0], produced)
        self.assertEqual(repository.calls[1][1], failed.idempotency_key)
        self.assertEqual(retried.report_id, 1)
        self.assertEqual(retried.persistence_status, PERSISTENCE_SAVED)
        self.assertIs(retried.report, produced)

    def test_repeated_save_returns_the_same_report_id(self):
        produced = report()
        orchestrator = OrchestratorDouble(result=produced)
        repository = RepositoryDouble()
        service = DailyDeskService(orchestrator, repository=repository)
        first = service.run((), (), AS_OF)

        second = service.retry_save(first.report, first.idempotency_key)

        self.assertEqual(second.report_id, first.report_id)
        self.assertEqual(len(orchestrator.calls), 1)
        self.assertEqual(repository.calls[0][1], repository.calls[1][1])

    def test_failed_save_does_not_change_the_report(self):
        produced = report(note="untouched")
        before = produced
        service = DailyDeskService(
            OrchestratorDouble(result=produced),
            repository=RepositoryDouble(error=RuntimeError("save failed")),
        )

        result = service.run((), (), AS_OF)

        self.assertIs(result.report, before)
        self.assertEqual(result.report.note, "untouched")
        self.assertEqual(result.report.status, STATUS_FAILED)

    def test_owned_connection_commits_only_after_a_successful_save(self):
        connection = ConnectionLog()
        repository = RepositoryDouble()

        result = DailyDeskService(
            OrchestratorDouble(),
            connect=lambda: connection,
            repository_factory=lambda given: repository if given is connection else None,
        ).run((), (), AS_OF)

        self.assertEqual(result.persistence_status, PERSISTENCE_SAVED)
        self.assertEqual(connection.events, ["commit", "close"])

    def test_owned_connection_rolls_back_when_save_fails(self):
        connection = ConnectionLog()
        repository = RepositoryDouble(error=RuntimeError("save failed"))

        result = DailyDeskService(
            OrchestratorDouble(),
            connect=lambda: connection,
            repository_factory=lambda given: repository,
        ).run((), (), AS_OF)

        self.assertEqual(result.persistence_status, PERSISTENCE_FAILED)
        self.assertIsNotNone(result.report)
        self.assertEqual(connection.events, ["rollback", "close"])
        self.assertNotIn("commit", connection.events)

    def test_retry_rejects_a_new_key_type_and_a_missing_report(self):
        service = DailyDeskService(OrchestratorDouble(), repository=RepositoryDouble())

        with self.assertRaises(ApplicationError):
            service.retry_save(report(), "not-a-uuid")
        with self.assertRaises(ApplicationError):
            service.retry_save(object(), uuid4())

    def test_real_orchestrator_report_is_passed_through(self):
        orchestrator = TradeDeskOrchestrator(audit=MemoryAgentRunAudit())
        repository = RepositoryDouble()
        service = DailyDeskService(orchestrator, repository=repository)

        result = service.run((), (), AS_OF)

        self.assertIs(result.report, repository.calls[0][0])
        self.assertEqual(result.persistence_status, PERSISTENCE_SAVED)
        self.assertEqual(result.report.status, "COMPLETED")
        self.assertEqual(result.report.candidate_outcome, "NO_TRADE_CANDIDATES")
        self.assertEqual(len(repository.calls), 1)


if __name__ == "__main__":
    unittest.main()
