"""Cross-process restart of a timed paper session on one SQLite journal.

These tests launch independent Python processes. They do not open PostgreSQL,
Kite, or place broker orders.
"""

from __future__ import annotations

import gc
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository

_FOLDERS: list[tempfile.TemporaryDirectory] = []
_ROOT = Path(__file__).resolve().parents[1]
_PYTHON = sys.executable


def _journal_path() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="session_restart_", ignore_cleanup_errors=True)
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


def _read_trade(path: Path, trade_id: str) -> dict:
    repo = SqliteOptionsPaperRepository(path)
    try:
        trade = repo.get_trade(trade_id)
        assert trade is not None
        return trade
    finally:
        repo.close()


def _open_trade(path: Path) -> dict | None:
    repo = SqliteOptionsPaperRepository(path)
    try:
        return repo.open_trade()
    finally:
        repo.close()


def _events(path: Path) -> list[dict]:
    repo = SqliteOptionsPaperRepository(path)
    try:
        return repo.list_events()
    finally:
        repo.close()


class CrossProcessSessionRestartTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()

    def test_timed_session_survives_unexpected_process_stop(self):
        path = _journal_path()

        process_a = _launch(
            [
                "--replay",
                "--synthetic-test",
                "--paper-journal",
                str(path),
                "--paper-crash-after",
                "2",
            ]
        )
        self.assertEqual(process_a.returncode, 1, process_a.stdout + process_a.stderr)
        self.assertIn("status=CRASHED", process_a.stdout)
        self.assertIn("crash_position=OPEN", process_a.stdout)
        self.assertIn("crash_exit=none", process_a.stdout)
        self.assertIn("crash_net_pnl=none", process_a.stdout)
        self.assertIn("orders_placed=0", process_a.stdout)
        self.assertIn("execution_mode=PAPER", process_a.stdout)
        self.assertIn("autonomous_execution=disabled", process_a.stdout)
        self.assertIn("shutdown=incomplete", process_a.stdout)
        self.assertIn("replay_observations=2", process_a.stdout)
        trade_id = None
        for line in process_a.stdout.splitlines():
            if line.startswith("crash_trade="):
                trade_id = line.split("=", 1)[1]
        self.assertIsNotNone(trade_id)

        open_before = _open_trade(path)
        self.assertIsNotNone(open_before)
        self.assertEqual(open_before["trade_id"], trade_id)
        self.assertEqual(open_before["status"], "OPEN")
        self.assertIsNone(open_before["exit_reason"])
        self.assertIsNone(open_before["exit_premium"])
        self.assertIsNone(open_before["net_pnl"])
        marks = [event for event in _events(path) if event["event"] == "MARK"]
        self.assertEqual(len(marks), 1)
        self.assertEqual(marks[0]["price"], "52")
        self.assertEqual(open_before["last_mark_at"], "2030-01-04T10:00:20+05:30")

        process_b = _launch(
            [
                "--replay",
                "--synthetic-test",
                "--paper-journal",
                str(path),
            ]
        )
        self.assertEqual(process_b.returncode, 0, process_b.stdout + process_b.stderr)
        self.assertIn("journal_resumed=true", process_b.stdout)
        self.assertIn(f"journal_open_trade={trade_id}", process_b.stdout)
        self.assertIn("journal_open_exit=none", process_b.stdout)
        self.assertIn("journal_open_net_pnl=none", process_b.stdout)
        self.assertIn("journal_last_observation=2030-01-04T10:00:20+05:30", process_b.stdout)
        self.assertIn("replay_resume_after=2030-01-04T10:00:20+05:30", process_b.stdout)
        self.assertIn("replay_skipped=2", process_b.stdout)
        self.assertIn("exit=TARGET_PREMIUM", process_b.stdout)
        self.assertIn("net_pnl=1267.50", process_b.stdout)
        self.assertIn("orders_placed=0", process_b.stdout)
        self.assertIn("autonomous_execution=disabled", process_b.stdout)
        self.assertIn("shutdown=complete", process_b.stdout)
        self.assertNotIn("status=CRASHED", process_b.stdout)
        first_step = next(
            line for line in process_b.stdout.splitlines() if line.startswith("step=1 ")
        )
        self.assertIn("at=2030-01-04T10:00:40+05:30", first_step)
        self.assertIn("premium=60", first_step)
        self.assertIn("exit=TARGET_PREMIUM", first_step)

        closed = _read_trade(path, trade_id)
        self.assertEqual(closed["status"], "CLOSED")
        self.assertEqual(closed["exit_reason"], "TARGET_PREMIUM")
        self.assertEqual(Decimal(closed["exit_premium"]), Decimal("60"))
        self.assertEqual(Decimal(closed["net_pnl"]), Decimal("1267.50"))
        self.assertEqual(Decimal(closed["gross_pnl"]), Decimal("1492.50"))
        self.assertEqual(Decimal(closed["costs"]), Decimal("225.00"))
        self.assertIsNone(_open_trade(path))

        process_c = _launch(
            [
                "--once",
                "--synthetic-test",
                "--paper-journal",
                str(path),
            ]
        )
        self.assertEqual(process_c.returncode, 0, process_c.stdout + process_c.stderr)
        self.assertIn("journal_resumed=false", process_c.stdout)
        self.assertIn("journal_open_positions=0", process_c.stdout)
        self.assertGreaterEqual(int(
            next(
                line.split("=", 1)[1]
                for line in process_c.stdout.splitlines()
                if line.startswith("journal_trades=")
            )
        ), 1)
        still = _read_trade(path, trade_id)
        self.assertEqual(still["status"], "CLOSED")
        self.assertEqual(still["exit_reason"], "TARGET_PREMIUM")
        self.assertEqual(Decimal(still["net_pnl"]), Decimal("1267.50"))
        self.assertEqual(Decimal(still["gross_pnl"]), Decimal("1492.50"))
        self.assertEqual(Decimal(still["costs"]), Decimal("225.00"))
        self.assertEqual(still["exit_premium"], "60")
        self.assertIn("orders_placed=0", process_c.stdout)
        self.assertIn("autonomous_execution=disabled", process_c.stdout)

    def test_process_pids_are_distinct(self):
        """Acceptance requires independently launched processes, not in-process reuse."""
        path = _journal_path()

        def _pid_script(argv: list[str]) -> str:
            return (
                "import os, sys\n"
                f"sys.path.insert(0, {str(_ROOT)!r})\n"
                "from src.desk_ops.cli import main\n"
                f"code = main({argv!r})\n"
                "print('child_pid=' + str(os.getpid()))\n"
                "raise SystemExit(code)\n"
            )

        first = subprocess.run(
            [
                _PYTHON,
                "-B",
                "-c",
                _pid_script(
                    [
                        "--replay",
                        "--synthetic-test",
                        "--paper-journal",
                        str(path),
                        "--paper-crash-after",
                        "2",
                    ]
                ),
            ],
            cwd=str(_ROOT),
            env=_clear_db_env(os.environ.copy()),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(first.returncode, 1, first.stdout + first.stderr)
        second = subprocess.run(
            [
                _PYTHON,
                "-B",
                "-c",
                _pid_script(["--replay", "--synthetic-test", "--paper-journal", str(path)]),
            ],
            cwd=str(_ROOT),
            env=_clear_db_env(os.environ.copy()),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("journal_resumed=true", second.stdout)
        first_pid = int(
            next(line.split("=", 1)[1] for line in first.stdout.splitlines() if line.startswith("child_pid="))
        )
        second_pid = int(
            next(line.split("=", 1)[1] for line in second.stdout.splitlines() if line.startswith("child_pid="))
        )
        parent = os.getpid()
        self.assertNotEqual(parent, first_pid)
        self.assertNotEqual(parent, second_pid)
        self.assertNotEqual(first_pid, second_pid)


class ObservationCursorUnitTests(unittest.TestCase):
    """Supporting checks for resume cursor behaviour. Cross-process coverage is above."""

    def test_seek_after_skips_persisted_observations(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        from src.desk_ops.replay import StoredObservationSource

        source = StoredObservationSource()
        observations = source.load()
        skipped = source.seek_after(observations[1].at)
        self.assertEqual(skipped, 2)
        nxt = source.poll(observations[2].at)
        self.assertEqual(nxt.observation.at, observations[2].at)

    def test_record_observation_survives_reopen_of_open_session(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        path = _journal_path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        stamped = datetime(2030, 1, 4, 10, 0, 20, tzinfo=ZoneInfo("Asia/Kolkata"))
        repo.record_observation(stamped)
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        again = restored.open_session()
        self.assertTrue(again.resumed)
        self.assertEqual(again.session_id, recovery.session_id)
        self.assertEqual(again.last_observation_at, stamped.isoformat())
        restored.close()


if __name__ == "__main__":
    unittest.main()
