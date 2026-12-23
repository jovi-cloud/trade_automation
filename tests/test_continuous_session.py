"""Isolated tests for the continuous PAPER session controller."""

from __future__ import annotations

import gc
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from src.desk_ops.cli import main
from src.desk_ops.continuous import (
    DEGRADED,
    FAILED,
    PAUSED,
    RUNNING,
    STARTING,
    STOPPED,
    STOPPING,
    ContinuousSession,
    InvalidTransition,
    ObservationRejected,
    clear_control_signals,
    pause_signal_path,
    write_stop_signal,
)
from src.desk_ops.replay import (
    POLL_AVAILABLE,
    POLL_EXHAUSTED,
    POLL_WAITING,
    PollResult,
    ReplayClock,
    StoredObservationSource,
    entry_stop,
    entry_target,
    prepare_runtime,
)
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository

_FOLDERS: list[tempfile.TemporaryDirectory] = []
_ROOT = Path(__file__).resolve().parents[1]
_PYTHON = sys.executable


def _path() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="continuous_", ignore_cleanup_errors=True)
    _FOLDERS.append(folder)
    return Path(folder.name) / "paper.sqlite"


def _clear_db_env(env: dict[str, str]) -> dict[str, str]:
    cleaned = dict(env)
    for key in (
        "DB_HOST",
        "DB_PORT",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD",
        "PAPER_L11_TEST_DSN",
        "PAPER_RUNNER_TEST_DSN",
    ):
        cleaned[key] = ""
    cleaned["PYTHONPATH"] = str(_ROOT)
    cleaned["PYTHONDONTWRITEBYTECODE"] = "1"
    return cleaned


def _launch(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [_PYTHON, "-B", "-m", "src.desk_ops", *args],
        cwd=str(_ROOT),
        env=_clear_db_env(os.environ.copy()),
        capture_output=True,
        text=True,
        check=False,
    )


class _ControllerHarness:
    def __init__(self, path: Path | None = None):
        self.path = path or _path()
        self.repo = SqliteOptionsPaperRepository(self.path)
        self.recovery = self.repo.open_session()
        self.source = StoredObservationSource()
        self.observations = self.source.load()
        self.clock = ReplayClock(self.observations[0].at, timedelta(seconds=20))
        self._runtime_cm = prepare_runtime(self.observations, repository=self.repo, store=None)
        self.runtime = self._runtime_cm.__enter__()
        self.controller = ContinuousSession(
            runtime=self.runtime,
            source=self.source,
            clock=self.clock,
            stop=entry_stop(self.observations),
            target=entry_target(),
            journal=self.repo,
            recovery=self.recovery,
            expected_origin="SYNTHETIC_TEST",
        )

    def close(self) -> None:
        try:
            if self.controller.state in (STOPPED, FAILED):
                return
            if self.controller.state != STOPPING:
                try:
                    self.controller.request_stop(reason="test_cleanup")
                except InvalidTransition:
                    return
            if self.controller.state == STOPPING:
                self.controller.shutdown(crashed=False)
        finally:
            try:
                self._runtime_cm.__exit__(None, None, None)
            except Exception:
                pass


class ContinuousSessionTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()

    def test_successful_session_startup(self):
        harness = _ControllerHarness()
        try:
            state = harness.controller.start(harness.observations[0].at)
            self.assertEqual(state, RUNNING)
            self.assertEqual(harness.controller.state, RUNNING)
            self.assertTrue(harness.controller.admits_allowed)
            self.assertEqual(harness.runtime.state, "TRADING")
        finally:
            harness.close()

    def test_continuous_observation_processing(self):
        harness = _ControllerHarness()
        try:
            report = harness.controller.run(session_end=harness.observations[-1].at)
            self.assertEqual(report.state, STOPPED)
            self.assertEqual(len(report.steps), 6)
            self.assertGreaterEqual(report.steps[-1].admission_count, 1)
            exits = [step for step in report.steps if step.exit_reason is not None]
            self.assertGreaterEqual(len(exits), 1)
        finally:
            try:
                harness._runtime_cm.__exit__(None, None, None)
            except Exception:
                pass

    def test_valid_state_transitions(self):
        harness = _ControllerHarness()
        try:
            harness.controller.start(harness.observations[0].at)
            harness.controller.pause()
            self.assertEqual(harness.controller.state, PAUSED)
            harness.controller.resume()
            self.assertEqual(harness.controller.state, RUNNING)
            harness.controller.degrade(reason="test")
            self.assertEqual(harness.controller.state, DEGRADED)
            harness.controller.resume(reason="recovered")
            self.assertEqual(harness.controller.state, RUNNING)
            harness.controller.request_stop()
            self.assertEqual(harness.controller.state, STOPPING)
            harness.controller.shutdown(crashed=False)
            self.assertEqual(harness.controller.state, STOPPED)
        finally:
            try:
                harness._runtime_cm.__exit__(None, None, None)
            except Exception:
                pass

    def test_invalid_state_transitions_rejected(self):
        harness = _ControllerHarness()
        try:
            with self.assertRaises(InvalidTransition):
                harness.controller.pause()
            harness.controller.start(harness.observations[0].at)
            harness.controller.request_stop()
            harness.controller.shutdown(crashed=False)
            with self.assertRaises(InvalidTransition):
                harness.controller.resume()
            with self.assertRaises(InvalidTransition):
                harness.controller.transition(RUNNING)
        finally:
            try:
                harness._runtime_cm.__exit__(None, None, None)
            except Exception:
                pass

    def test_pause_blocks_new_admissions(self):
        harness = _ControllerHarness()
        try:
            harness.controller.start(harness.observations[0].at)
            first = harness.controller.step()
            while first is None and harness.controller.state == RUNNING:
                first = harness.controller.step()
            self.assertIsNotNone(first)
            self.assertEqual(first.trace_status, "ADMITTED")
            open_id = harness.runtime.ledger.open.trade_id
            harness.controller.pause()
            # Advance through the hold mark while paused; no second admission.
            marked = None
            for _ in range(5):
                marked = harness.controller.step()
                if marked is not None:
                    break
            self.assertIsNotNone(marked)
            self.assertFalse(harness.controller.admits_allowed)
            self.assertEqual(harness.runtime.ledger.trade_count, 1)
            self.assertEqual(harness.runtime.ledger.open.trade_id, open_id)
        finally:
            harness.close()

    def test_resume_continues_safely(self):
        harness = _ControllerHarness()
        try:
            harness.controller.start(harness.observations[0].at)
            while harness.controller.step() is None:
                pass
            harness.controller.pause()
            harness.controller.resume()
            self.assertEqual(harness.controller.state, RUNNING)
            # Continue to target exit without fabricating state.
            exited = None
            for _ in range(20):
                step = harness.controller.step()
                if step is not None and step.exit_reason == "TARGET_PREMIUM":
                    exited = step
                    break
            self.assertIsNotNone(exited)
            self.assertEqual(exited.net_pnl, Decimal("1267.50"))
        finally:
            harness.close()

    def test_stale_observations_rejected(self):
        from dataclasses import replace

        harness = _ControllerHarness()
        try:
            harness.controller.start(harness.observations[0].at)
            while harness.controller.step() is None:
                pass
            stale = replace(
                harness.observations[0],
                at=harness.observations[0].at - timedelta(seconds=1),
            )
            with self.assertRaises(ObservationRejected) as raised:
                harness.controller._validate_observation(stale)
            self.assertIn("not newer", str(raised.exception))
            harness.controller.degrade(reason=str(raised.exception))
            self.assertEqual(harness.controller.state, DEGRADED)
            self.assertFalse(harness.controller.admits_allowed)
        finally:
            harness.close()

    def test_duplicate_observations_not_processed_twice(self):
        harness = _ControllerHarness()
        try:
            harness.controller.start(harness.observations[0].at)
            first = None
            while first is None:
                first = harness.controller.step()
            again = harness.observations[0]
            with self.assertRaises(ObservationRejected) as raised:
                harness.controller._validate_observation(again)
            self.assertIn("duplicate", str(raised.exception))
        finally:
            harness.close()

    def test_source_failure_moves_to_safe_state(self):
        harness = _ControllerHarness()

        class Broken:
            def poll(self, as_of):
                raise RuntimeError("source down")

            def seek_after(self, at):
                return 0

        try:
            harness.controller.source = Broken()
            harness.controller.start(harness.observations[0].at)
            step = harness.controller.step()
            self.assertIsNone(step)
            self.assertEqual(harness.controller.state, DEGRADED)
            self.assertIn("source_failure", harness.controller.reason or "")
            self.assertFalse(harness.controller.admits_allowed)
            open_before = harness.runtime.ledger.open
            # No fabricated exit while degraded.
            if open_before is not None:
                trade = harness.repo.get_trade(open_before.trade_id)
                self.assertEqual(trade["status"], "OPEN")
                self.assertIsNone(trade["exit_reason"])
        finally:
            harness.close()

    def test_graceful_shutdown_prevents_new_admissions(self):
        harness = _ControllerHarness()
        try:
            harness.controller.start(harness.observations[0].at)
            harness.controller.request_stop()
            self.assertEqual(harness.controller.state, STOPPING)
            self.assertFalse(harness.controller.admits_allowed)
            self.assertIsNone(harness.controller.step())
            harness.controller.shutdown(crashed=False)
            self.assertEqual(harness.controller.state, STOPPED)
        finally:
            try:
                harness._runtime_cm.__exit__(None, None, None)
            except Exception:
                pass

    def test_open_positions_are_not_assigned_fabricated_exits(self):
        harness = _ControllerHarness()
        try:
            report = harness.controller.run(
                session_end=harness.observations[0].at + timedelta(seconds=20),
                stop_after=2,
            )
            self.assertEqual(report.state, STOPPED)
            self.assertIsNotNone(report.open_trade_id)
            trade = SqliteOptionsPaperRepository(harness.path)
            try:
                row = trade.get_trade(report.open_trade_id)
                self.assertEqual(row["status"], "OPEN")
                self.assertIsNone(row["exit_reason"])
                self.assertIsNone(row["net_pnl"])
            finally:
                trade.close()
        finally:
            try:
                harness._runtime_cm.__exit__(None, None, None)
            except Exception:
                pass

    def test_restart_recovers_open_position_without_replay(self):
        path = _path()
        first = _launch(
            [
                "--continuous",
                "--synthetic-test",
                "--paper-journal",
                str(path),
                "--paper-crash-after",
                "2",
            ]
        )
        self.assertEqual(first.returncode, 1, first.stdout + first.stderr)
        self.assertIn("status=CRASHED", first.stdout)
        self.assertIn("crash_position=OPEN", first.stdout)
        trade_id = next(
            line.split("=", 1)[1]
            for line in first.stdout.splitlines()
            if line.startswith("crash_trade=")
        )
        second = _launch(
            [
                "--continuous",
                "--synthetic-test",
                "--paper-journal",
                str(path),
            ]
        )
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("journal_resumed=true", second.stdout)
        self.assertIn(f"journal_open_trade={trade_id}", second.stdout)
        self.assertIn("continuous_skipped=2", second.stdout)
        self.assertIn("exit=TARGET_PREMIUM", second.stdout)
        self.assertIn("net_pnl=1267.50", second.stdout)
        first_step = next(
            line for line in second.stdout.splitlines() if line.startswith("step=")
        )
        self.assertIn("at=2030-01-04T10:00:40+05:30", first_step)

    def test_sqlite_journal_consistent_after_shutdown(self):
        path = _path()
        code = main(
            [
                "--continuous",
                "--synthetic-test",
                "--paper-journal",
                str(path),
            ]
        )
        self.assertEqual(code, 0)
        repo = SqliteOptionsPaperRepository(path)
        try:
            recovery = repo.inspect_session()
            self.assertFalse(recovery.resumed)
            self.assertGreaterEqual(recovery.trade_count, 1)
            closed = [trade for trade in repo.list_trades() if trade["status"] == "CLOSED"]
            self.assertGreaterEqual(len(closed), 1)
            for trade in closed:
                self.assertIsNotNone(trade["net_pnl"])
                self.assertIsNotNone(trade["exit_reason"])
        finally:
            repo.close()

    def test_continuous_status_and_stop_commands(self):
        path = _path()
        clear_control_signals(path)
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            missing = main(["--continuous-status", "--paper-journal", str(path)])
        self.assertEqual(missing, 3)
        _launch(
            [
                "--continuous",
                "--synthetic-test",
                "--paper-journal",
                str(path),
                "--paper-crash-after",
                "1",
            ]
        )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            status = main(["--continuous-status", "--paper-journal", str(path)])
        text = buffer.getvalue()
        self.assertEqual(status, 0)
        self.assertIn("journal_session_open=true", text)
        self.assertIn("journal_open_exit=none", text)
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            stop = main(["--continuous-stop", "--paper-journal", str(path)])
        self.assertEqual(stop, 0)
        self.assertTrue(Path(str(path) + ".stop").exists())
        clear_control_signals(path)

    def test_operator_stop_flag_ends_session(self):
        harness = _ControllerHarness()
        try:
            stop_path = Path(str(harness.path) + ".stop")
            harness.controller.stop_flag = stop_path.exists
            harness.controller.start(harness.observations[0].at)
            write_stop_signal(harness.path)
            harness.controller.step()
            self.assertEqual(harness.controller.state, STOPPING)
        finally:
            clear_control_signals(harness.path)
            harness.close()


class WaitingSourceTests(unittest.TestCase):
    def test_waiting_source_advances_clock(self):
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        source = StoredObservationSource()
        observations = source.load()

        class Gate:
            def __init__(self):
                self.ready = False

            def seek_after(self, at):
                return 0

            def poll(self, as_of):
                if not self.ready:
                    self.ready = True
                    return PollResult(POLL_WAITING)
                return PollResult(POLL_AVAILABLE, observations[0])

        gate = Gate()
        with prepare_runtime(observations, repository=repo, store=None) as runtime:
            controller = ContinuousSession(
                runtime=runtime,
                source=gate,
                clock=ReplayClock(observations[0].at, timedelta(seconds=20)),
                stop=entry_stop(observations),
                target=entry_target(),
                journal=repo,
                recovery=recovery,
                expected_origin="SYNTHETIC_TEST",
            )
            controller.start(observations[0].at)
            self.assertIsNone(controller.step())
            self.assertEqual(controller.clock.waits, 1)
            step = controller.step()
            self.assertIsNotNone(step)
            controller.request_stop()
            controller.shutdown(crashed=False)


if __name__ == "__main__":
    unittest.main()
