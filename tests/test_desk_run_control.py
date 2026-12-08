"""Unit tests for desk run control. They do not open a database."""

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
import os
import unittest

from src.application.models import (
    PERSISTENCE_FAILED,
    PERSISTENCE_NOT_ATTEMPTED,
    PERSISTENCE_SAVED,
    DeskApplicationResult,
)
from src.desk_control.cli import exit_code, format_outcome, request_from_args
from src.desk_control.controller import DeskRunController
from src.desk_control.dataset import load_dataset
from src.desk_control.errors import RunRequestError, SlotBusy
from src.desk_control.models import (
    DEFAULT_MAX_RUNTIME,
    ORIGIN_HISTORICAL,
    ORIGIN_SYNTHETIC,
    STATUS_COMPLETED,
    STATUS_INTERRUPTED,
    STATUS_ORCHESTRATION_FAILED,
    STATUS_PERSISTENCE_FAILED,
    STATUS_REFUSED,
    STATUS_RUNNING,
    STATUS_SKIPPED,
    TRIGGER_MANUAL,
    TRIGGER_SCHEDULED,
    DeskJob,
    DeskRunRequest,
    MatchedReport,
)
from src.desk_control.process import (
    PROCESS_ABSENT,
    PROCESS_ALIVE,
    PROCESS_UNINSPECTABLE,
    ProcessIdentity,
    ProcessObservation,
    WindowsProcessInspector,
    same_instant,
)
from src.desk_control.window import in_scheduled_window
from src.market_data import IST, SYNTHETIC_SOURCE
from src.orchestration.models import (
    OUTCOME_NONE,
    STATUS_COMPLETED as REPORT_COMPLETED,
    DeskReport,
)

WHEN = datetime(2024, 1, 15, 10, 0, tzinfo=IST)
OUTSIDE = datetime(2024, 1, 15, 10, 1, tzinfo=IST)
ROOT = Path(__file__).resolve().parents[1]


def sample_report():
    return DeskReport(
        evaluated_at=WHEN,
        trading_date=WHEN.date(),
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
        executions=(),
        status=REPORT_COMPLETED,
        request_error=None,
        note="run control unit test",
    )


def application_result(status, key, report_id=None, error=None):
    return DeskApplicationResult(
        report=None if status == PERSISTENCE_NOT_ATTEMPTED else sample_report(),
        idempotency_key=key,
        report_id=report_id,
        persistence_status=status,
        orchestration_error=error if status == PERSISTENCE_NOT_ATTEMPTED else None,
        persistence_error=error if status == PERSISTENCE_FAILED else None,
    )


class FrozenClock:
    def __init__(self, instant):
        self.instant = instant

    def now(self):
        return self.instant


@dataclass
class ServiceDouble:
    result: object

    def __post_init__(self):
        self.calls = 0
        self.args = None

    def run(self, instruments, bars, as_of, benchmark_bars=()):
        self.calls += 1
        self.args = (instruments, bars, as_of, benchmark_bars)
        return self.result

    def retry_save(self, report, idempotency_key):
        raise AssertionError("retry_save must not be called")


class FakeProcesses:
    def __init__(self, current, observations):
        self._current = current
        self.observations = observations

    def current(self):
        return self._current

    def observe(self, host, pid):
        return self.observations.get(
            (host, pid),
            ProcessObservation(PROCESS_ABSENT),
        )


class MemoryJobStore:
    """In-memory stand-in for the job repository. Not used in production."""

    def __init__(self, reports=()):
        self.jobs = {}
        self.reports = list(reports)
        self.acquired = []
        self._next = 1

    def insert_skipped(self, **fields):
        return self._new(STATUS_SKIPPED, **fields)

    def insert_running(self, **fields):
        if self.list_running():
            raise SlotBusy("a desk job is already running")
        job = self._new(
            status=STATUS_RUNNING,
            finished_at=None,
            report_id=None,
            idempotency_key=None,
            error_text=None,
            **fields,
        )
        self.acquired.append(job)
        return job

    def list_running(self):
        return tuple(job for job in self.jobs.values() if job.status == STATUS_RUNNING)

    def unassigned_reports(self, evaluated_at):
        assigned = {
            job.report_id
            for job in self.jobs.values()
            if job.report_id is not None
        }
        return tuple(
            report
            for report in self.reports
            if same_instant(report.evaluated_at, evaluated_at)
            and report.report_id not in assigned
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
        current = self.jobs.get(job_id)
        if current is None or current.status != STATUS_RUNNING:
            return None
        updated = replace(
            current,
            status=status,
            finished_at=finished_at,
            lease_expires_at=None,
            report_id=report_id,
            idempotency_key=idempotency_key,
            error_text=error_text,
        )
        self.jobs[job_id] = updated
        return updated

    def seed(self, job):
        self.jobs[job.job_id] = job
        self._next = max(self._next, job.job_id + 1)

    def _new(self, status, **fields):
        job = DeskJob(
            job_id=self._next,
            trading_date=fields["trading_date"],
            as_of=fields["as_of"],
            trigger_kind=fields["trigger_kind"],
            data_origin=fields.get("data_origin"),
            data_label=fields.get("data_label"),
            status=status,
            idempotency_key=fields.get("idempotency_key"),
            report_id=fields.get("report_id"),
            error_text=fields.get("error_text"),
            owner_host=fields.get("owner_host"),
            owner_pid=fields.get("owner_pid"),
            owner_process_started_at=fields.get("owner_process_started_at"),
            requested_at=fields["requested_at"],
            started_at=fields.get("started_at"),
            finished_at=fields.get("finished_at"),
            lease_expires_at=fields.get("lease_expires_at"),
        )
        self._next += 1
        self.jobs[job.job_id] = job
        return job


def identity(pid, started_at, host="desk-host"):
    return ProcessIdentity(host=host, pid=pid, started_at=started_at)


def alive(process):
    return ProcessObservation(PROCESS_ALIVE, process)


def request_for(trigger, as_of, origin, label, instruments, bars=()):
    return DeskRunRequest(
        trigger_kind=trigger,
        as_of=as_of,
        data_origin=origin,
        data_label=label,
        instruments=instruments,
        bars=bars,
    )


def running_seed(process, as_of, lease, started_at):
    return DeskJob(
        job_id=1,
        trading_date=as_of.astimezone(IST).date(),
        as_of=as_of,
        trigger_kind=TRIGGER_MANUAL,
        data_origin=ORIGIN_HISTORICAL,
        data_label="seeded job",
        status=STATUS_RUNNING,
        idempotency_key=None,
        report_id=None,
        error_text=None,
        owner_host=process.host,
        owner_pid=process.pid,
        owner_process_started_at=process.started_at,
        requested_at=started_at,
        started_at=started_at,
        finished_at=None,
        lease_expires_at=lease,
    )


class DeskRunControlTests(unittest.TestCase):
    def setUp(self):
        self.key = uuid4()
        self.service = ServiceDouble(
            application_result(PERSISTENCE_SAVED, self.key, report_id=8)
        )
        self.owner = identity(100, datetime(2024, 1, 15, 9, 0, tzinfo=IST))
        self.store = MemoryJobStore()
        self.clock = FrozenClock(WHEN)
        self.controller = self._controller({(self.owner.host, self.owner.pid): alive(self.owner)})

    def test_manual_historical_run(self):
        instruments = ("RELIANCE",)
        bars = ("bar",)
        outcome = self.controller.execute(
            request_for(TRIGGER_MANUAL, WHEN, ORIGIN_HISTORICAL, "January CSV", instruments, bars)
        )

        self.assertEqual(outcome.status, STATUS_COMPLETED)
        self.assertEqual(outcome.report_id, 8)
        self.assertEqual(outcome.idempotency_key, self.key)
        self.assertEqual(self.service.calls, 1)
        self.assertIs(self.service.args[0], instruments)
        self.assertIs(self.service.args[1], bars)
        job = self.store.jobs[outcome.job_id]
        self.assertEqual(job.trigger_kind, TRIGGER_MANUAL)
        self.assertEqual(job.data_origin, ORIGIN_HISTORICAL)
        self.assertEqual(job.data_label, "January CSV")
        self.assertEqual(job.trading_date, date(2024, 1, 15))

    def test_manual_synthetic_run(self):
        outcome = self.controller.execute(
            request_for(
                TRIGGER_MANUAL,
                WHEN,
                ORIGIN_SYNTHETIC,
                "Impulse scenario",
                ("SYNTH_IMPULSE_UP",),
            )
        )

        self.assertEqual(outcome.status, STATUS_COMPLETED)
        self.assertEqual(self.service.calls, 1)
        self.assertEqual(self.store.jobs[outcome.job_id].data_origin, ORIGIN_SYNTHETIC)

    def test_scheduled_run_inside_the_window(self):
        for as_of in (
            datetime(2024, 1, 15, 9, 45, tzinfo=IST),
            datetime(2024, 1, 15, 10, 0, tzinfo=IST),
        ):
            store = MemoryJobStore()
            service = ServiceDouble(application_result(PERSISTENCE_SAVED, uuid4(), report_id=3))
            controller = DeskRunController(
                store,
                service,
                FakeProcesses(self.owner, {(self.owner.host, self.owner.pid): alive(self.owner)}),
                FrozenClock(as_of),
            )
            outcome = controller.execute(
                request_for(
                    TRIGGER_SCHEDULED,
                    as_of,
                    ORIGIN_HISTORICAL,
                    "Morning history",
                    ("RELIANCE",),
                )
            )
            self.assertTrue(in_scheduled_window(as_of))
            self.assertEqual(outcome.status, STATUS_COMPLETED)
            self.assertEqual(service.calls, 1)
            self.assertEqual(store.jobs[outcome.job_id].trigger_kind, TRIGGER_SCHEDULED)

    def test_scheduled_run_outside_the_window(self):
        instruments = ("RELIANCE",)
        outcome = self.controller.execute(
            request_for(
                TRIGGER_SCHEDULED,
                OUTSIDE,
                ORIGIN_HISTORICAL,
                "Late fire",
                instruments,
            )
        )

        self.assertEqual(outcome.status, STATUS_SKIPPED)
        self.assertEqual(outcome.reason, "outside the 09:45-10:00 Asia/Kolkata scheduled window")
        self.assertEqual(self.service.calls, 0)
        job = self.store.jobs[outcome.job_id]
        self.assertIsNone(job.started_at)
        self.assertIsNone(job.lease_expires_at)
        self.assertIsNone(job.owner_pid)
        self.assertEqual(job.finished_at, WHEN)
        self.assertEqual(job.requested_at, WHEN)
        weekend = datetime(2024, 1, 13, 9, 50, tzinfo=IST)
        self.assertFalse(in_scheduled_window(weekend))

    def test_scheduled_run_with_no_dataset(self):
        outcome = self.controller.execute(
            request_for(TRIGGER_SCHEDULED, WHEN, ORIGIN_HISTORICAL, "unused", None)
        )

        self.assertEqual(outcome.status, STATUS_SKIPPED)
        self.assertEqual(outcome.reason, "no dataset configured")
        self.assertEqual(self.service.calls, 0)
        job = self.store.jobs[outcome.job_id]
        self.assertIsNone(job.data_origin)
        self.assertIsNone(job.data_label)
        self.assertIsNone(job.started_at)
        self.assertIsNone(job.lease_expires_at)
        self.assertIsNone(job.report_id)

    def test_live_origin_is_rejected(self):
        with self.assertRaises(RunRequestError) as caught:
            self.controller.execute(
                request_for(TRIGGER_MANUAL, WHEN, "LIVE", "live feed", ("RELIANCE",))
            )

        self.assertIn("LIVE", str(caught.exception))
        self.assertEqual(self.service.calls, 0)
        self.assertEqual(self.store.jobs, {})

    def test_one_service_invocation(self):
        instruments = ("RELIANCE",)
        bars = ("bar",)
        benchmark = ("nifty",)
        outcome = self.controller.execute(
            DeskRunRequest(
                trigger_kind=TRIGGER_MANUAL,
                as_of=WHEN,
                data_origin=ORIGIN_HISTORICAL,
                data_label="once",
                instruments=instruments,
                bars=bars,
                benchmark_bars=benchmark,
            )
        )

        self.assertEqual(self.service.calls, 1)
        self.assertEqual(outcome.status, STATUS_COMPLETED)
        self.assertIs(self.service.args[0], instruments)
        self.assertIs(self.service.args[1], bars)
        self.assertIs(self.service.args[3], benchmark)
        self.assertEqual(self.service.args[2].tzinfo, IST)

    def test_second_start_is_refused_while_a_job_is_active(self):
        self.store.seed(running_seed(self.owner, WHEN, WHEN + timedelta(minutes=30), WHEN))

        outcome = self.controller.execute(
            request_for(TRIGGER_MANUAL, WHEN, ORIGIN_HISTORICAL, "second", ("RELIANCE",))
        )

        self.assertEqual(outcome.status, STATUS_REFUSED)
        self.assertEqual(outcome.job_id, 1)
        self.assertEqual(self.service.calls, 0)
        self.assertEqual(self.store.jobs[1].status, STATUS_RUNNING)
        self.assertEqual(self.store.acquired, [])

    def test_expired_lease_with_a_genuinely_alive_owner(self):
        expired = WHEN - timedelta(minutes=5)
        self.store.seed(running_seed(self.owner, WHEN, expired, WHEN - timedelta(minutes=40)))

        outcome = self.controller.execute(
            request_for(TRIGGER_MANUAL, WHEN, ORIGIN_HISTORICAL, "late", ("RELIANCE",))
        )

        self.assertEqual(outcome.status, STATUS_REFUSED)
        self.assertEqual(self.service.calls, 0)
        self.assertEqual(self.store.jobs[1].status, STATUS_RUNNING)
        self.assertEqual(self.store.jobs[1].lease_expires_at, expired)

    def test_confirmed_abandoned_process(self):
        holder = identity(111, datetime(2024, 1, 15, 9, 0, tzinfo=IST))
        self.store.seed(
            running_seed(holder, WHEN, WHEN + timedelta(minutes=20), WHEN - timedelta(minutes=1))
        )
        self.controller = self._controller({})

        outcome = self.controller.execute(
            request_for(TRIGGER_MANUAL, WHEN, ORIGIN_HISTORICAL, "after crash", ("RELIANCE",))
        )

        self.assertEqual(self.store.jobs[1].status, STATUS_INTERRUPTED)
        self.assertIn("no matching desk report", self.store.jobs[1].error_text)
        self.assertIsNone(self.store.jobs[1].report_id)
        self.assertIsNone(self.store.jobs[1].lease_expires_at)
        self.assertEqual(outcome.status, STATUS_COMPLETED)
        self.assertEqual(self.service.calls, 1)

    def test_pid_reuse_is_not_treated_as_the_owner(self):
        original = identity(50, datetime(2024, 1, 15, 9, 0, tzinfo=IST))
        reused = identity(50, datetime(2024, 1, 15, 9, 30, tzinfo=IST))
        self.store.seed(running_seed(original, WHEN, WHEN + timedelta(minutes=20), original.started_at))
        self.controller = self._controller({(reused.host, reused.pid): alive(reused)})

        self.controller.recover()

        job = self.store.jobs[1]
        self.assertEqual(job.status, STATUS_INTERRUPTED)
        self.assertIn("no matching desk report", job.error_text)
        self.assertEqual(self.service.calls, 0)

    def test_recovery_with_exactly_one_matching_report(self):
        report_key = uuid4()
        holder = identity(70, datetime(2024, 1, 15, 9, 0, tzinfo=IST))
        self.store = MemoryJobStore(
            reports=(MatchedReport(report_id=4, idempotency_key=report_key, evaluated_at=WHEN),)
        )
        self.store.seed(running_seed(holder, WHEN, WHEN + timedelta(minutes=5), holder.started_at))
        self.controller = self._controller({})

        self.controller.recover()

        job = self.store.jobs[1]
        self.assertEqual(job.status, STATUS_COMPLETED)
        self.assertEqual(job.report_id, 4)
        self.assertEqual(job.idempotency_key, report_key)
        self.assertIsNone(job.lease_expires_at)
        self.assertEqual(self.service.calls, 0)

    def test_recovery_with_multiple_matching_reports(self):
        first = uuid4()
        second = uuid4()
        holder = identity(71, datetime(2024, 1, 15, 9, 0, tzinfo=IST))
        self.store = MemoryJobStore(
            reports=(
                MatchedReport(report_id=4, idempotency_key=first, evaluated_at=WHEN),
                MatchedReport(report_id=9, idempotency_key=second, evaluated_at=WHEN),
            )
        )
        self.store.seed(running_seed(holder, WHEN, WHEN + timedelta(minutes=5), holder.started_at))
        self.controller = self._controller({})

        self.controller.recover()

        job = self.store.jobs[1]
        self.assertEqual(job.status, STATUS_INTERRUPTED)
        self.assertIsNone(job.report_id)
        self.assertIsNone(job.idempotency_key)
        self.assertIn("4", job.error_text)
        self.assertIn("9", job.error_text)
        self.assertIn("multiple desk reports", job.error_text)

    def test_persistence_failure(self):
        key = uuid4()
        self.service.result = application_result(
            PERSISTENCE_FAILED,
            key,
            error="RuntimeError: disk full",
        )

        outcome = self.controller.execute(
            request_for(TRIGGER_MANUAL, WHEN, ORIGIN_HISTORICAL, "save failed", ("RELIANCE",))
        )

        self.assertEqual(self.service.calls, 1)
        self.assertEqual(outcome.status, STATUS_PERSISTENCE_FAILED)
        self.assertIsNone(outcome.report_id)
        self.assertEqual(outcome.idempotency_key, key)
        self.assertIn("disk full", outcome.reason)
        job = self.store.jobs[outcome.job_id]
        self.assertEqual(job.status, STATUS_PERSISTENCE_FAILED)
        self.assertIsNone(job.report_id)
        self.assertIsNone(job.lease_expires_at)
        self.assertEqual(job.idempotency_key, key)

    def test_orchestration_failure(self):
        key = uuid4()
        self.service.result = application_result(
            PERSISTENCE_NOT_ATTEMPTED,
            key,
            error="RuntimeError: orchestrator exploded",
        )

        outcome = self.controller.execute(
            request_for(TRIGGER_MANUAL, WHEN, ORIGIN_SYNTHETIC, "no report", ("SYNTH_NORMAL",))
        )

        self.assertEqual(self.service.calls, 1)
        self.assertEqual(outcome.status, STATUS_ORCHESTRATION_FAILED)
        self.assertIsNone(outcome.report_id)
        self.assertEqual(outcome.idempotency_key, key)
        self.assertIn("orchestrator exploded", outcome.reason)
        self.assertIsNone(self.store.jobs[outcome.job_id].report_id)

    def test_lifecycle_timestamps(self):
        outcome = self.controller.execute(
            request_for(TRIGGER_MANUAL, WHEN, ORIGIN_HISTORICAL, "timestamps", ("RELIANCE",))
        )

        job = self.store.jobs[outcome.job_id]
        acquired = self.store.acquired[0]
        self.assertEqual(acquired.requested_at, WHEN)
        self.assertEqual(acquired.started_at, WHEN)
        self.assertIsNone(acquired.finished_at)
        self.assertEqual(acquired.lease_expires_at, WHEN + DEFAULT_MAX_RUNTIME)
        self.assertEqual(job.requested_at, WHEN)
        self.assertEqual(job.started_at, WHEN)
        self.assertEqual(job.finished_at, WHEN)
        self.assertIsNone(job.lease_expires_at)
        self.assertEqual(job.owner_pid, self.owner.pid)

    def test_asia_kolkata_date_for_a_utc_timestamp(self):
        as_of = datetime(2024, 1, 15, 20, 30, tzinfo=timezone.utc)

        outcome = self.controller.execute(
            request_for(TRIGGER_MANUAL, as_of, ORIGIN_HISTORICAL, "UTC evening", ("RELIANCE",))
        )

        job = self.store.jobs[outcome.job_id]
        self.assertEqual(job.trading_date, date(2024, 1, 16))
        evaluated = self.service.args[2]
        self.assertEqual(evaluated.date(), date(2024, 1, 16))
        self.assertEqual(evaluated.hour, 2)
        self.assertEqual(evaluated.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(self.service.calls, 1)

    def test_schema_file_defines_each_desk_object_once(self):
        text = (ROOT / "src" / "database" / "schema.sql").read_text(encoding="utf-8")
        self.assertEqual(text.count("CREATE TABLE desk_reports"), 1)
        self.assertEqual(text.count("CREATE TABLE desk_report_runs"), 1)
        self.assertEqual(text.count("CREATE TABLE desk_jobs"), 1)
        self.assertEqual(text.count("CREATE FUNCTION reject_desk_report_mutation"), 1)
        self.assertEqual(text.count("CREATE UNIQUE INDEX one_running_desk_job"), 1)

    def test_cli_rejects_live_and_naive_timestamps_without_a_database(self):
        with self.assertRaises(RunRequestError) as live:
            request_from_args(
                [
                    "--trigger",
                    "manual",
                    "--as-of",
                    "2024-01-15T10:00:00+05:30",
                    "--origin",
                    "live",
                    "--label",
                    "feed",
                    "--dataset",
                    "SYNTH_NORMAL",
                ]
            )
        self.assertIn("LIVE", str(live.exception))
        with self.assertRaises(RunRequestError):
            request_from_args(
                [
                    "--trigger",
                    "manual",
                    "--as-of",
                    "2024-01-15T10:00:00",
                    "--origin",
                    "synthetic",
                    "--label",
                    "naive",
                    "--dataset",
                    "SYNTH_NORMAL",
                ]
            )

    def test_synthetic_dataset_is_not_labelled_live(self):
        instruments, bars, benchmark_bars = load_dataset(
            ORIGIN_SYNTHETIC,
            "SYNTH_NORMAL,SYNTH_IMPULSE_UP",
            WHEN,
            benchmark="SYNTH_NORMAL",
        )
        self.assertGreater(len(bars), 0)
        self.assertGreater(len(benchmark_bars), 0)
        self.assertTrue(all(bar.source == SYNTHETIC_SOURCE for bar in bars))
        self.assertTrue(all(bar.source == SYNTHETIC_SOURCE for bar in benchmark_bars))
        self.assertEqual(instruments[0].symbol, "SYNTH_NORMAL")
        self.assertFalse(instruments[0].is_fno)
        self.assertTrue(instruments[1].is_fno)

    def test_outcome_text_and_exit_codes(self):
        completed = format_outcome(
            type("Outcome", (), {
                "job_id": 12,
                "status": STATUS_COMPLETED,
                "report_id": 4,
                "reason": None,
            })()
        )
        self.assertEqual(completed, "job_id=12 status=COMPLETED report_id=4")
        refused = type("Outcome", (), {
            "job_id": 12,
            "status": STATUS_REFUSED,
            "report_id": None,
            "reason": "active job 12 still owns the slot",
        })()
        self.assertEqual(exit_code(refused), 3)
        self.assertIn("reason=active job 12 still owns the slot", format_outcome(refused))

    def _controller(self, observations):
        return DeskRunController(
            self.store,
            self.service,
            FakeProcesses(self.owner, observations),
            self.clock,
        )


@unittest.skipUnless(os.name == "nt", "Windows process identity")
class WindowsProcessIdentityTests(unittest.TestCase):
    def test_current_process_matches_its_lookup(self):
        inspector = WindowsProcessInspector()
        current = inspector.current()
        seen = inspector.observe(current.host, current.pid)
        self.assertEqual(current.pid, os.getpid())
        self.assertEqual(seen.state, PROCESS_ALIVE)
        self.assertTrue(same_instant(seen.identity.started_at, current.started_at))

    def test_missing_pid_is_absent(self):
        inspector = WindowsProcessInspector()
        seen = inspector.observe(inspector.host, _unused_pid(inspector))
        self.assertEqual(seen.state, PROCESS_ABSENT)

    def test_another_host_is_not_proof_the_process_exited(self):
        inspector = WindowsProcessInspector()
        seen = inspector.observe("some-other-host", os.getpid())
        self.assertEqual(seen.state, PROCESS_UNINSPECTABLE)


def _unused_pid(inspector):
    for pid in (2_147_483_644, 1_000_000_003, 999_983):
        if inspector.observe(inspector.host, pid).state == PROCESS_ABSENT:
            return pid
    raise AssertionError("could not find an unused PID for the absence check")


if __name__ == "__main__":
    unittest.main()
