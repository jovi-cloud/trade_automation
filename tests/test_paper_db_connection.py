"""L10.4.5 A1-A3: bounded PostgreSQL connect timeout, startup refusal and outage recovery.

Outage tests use local sockets only: a refused port, and a listener that accepts TCP but never
answers the PostgreSQL startup handshake (a "hung" server). No real database is contacted by those.

The recovery test runs against the disposable paper_test database and refuses to connect unless
DB_* names paper_test on 127.0.0.1:55432 (checked before any connection is attempted).
"""

from __future__ import annotations

import io
import os
import socket
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import psycopg

from src.monitoring import paper_db
from src.monitoring.lock import SingleInstanceCollectorLock
from src.monitoring.paper_db import (
    DEFAULT_CONNECT_TIMEOUT_SECONDS,
    MAX_CONNECT_TIMEOUT_SECONDS,
    MIN_CONNECT_TIMEOUT_SECONDS,
    get_paper_connection,
    validate_connect_timeout,
)
from src.monitoring import paper_runner_cli
from src.monitoring.paper_runner_startup import DEFAULT_DB_CONNECT_TIMEOUT_SECONDS
from src.monitoring.paper_test_connection import PaperTestTargetError

DSN = os.getenv("PAPER_RUNNER_TEST_DSN")
SECRET = "unit-test-secret-do-not-print"
_PAPER_TEST_DSN = "host=127.0.0.1 port=55432 dbname=paper_test user=test_user password=unused-trust-auth"


def _verified_fake():
    fake = mock.MagicMock(name="connection")
    fake.cursor.return_value.__enter__.return_value.fetchone.return_value = ("paper_test", "127.0.0.1", 55432)
    return fake
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _HungServer:
    """Accepts TCP connections and never replies, so the PostgreSQL handshake stalls."""

    def __init__(self) -> None:
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen(8)
        self.port = self._listener.getsockname()[1]
        self._held: list[socket.socket] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

    def _accept_loop(self) -> None:
        self._listener.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self._listener.accept()
            except (socket.timeout, OSError):
                continue
            self._held.append(conn)

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)
        for conn in self._held:
            conn.close()
        self._listener.close()


def _live_supervisor_lock(tmp_dir: str) -> str:
    """Acquire the real supervisor lock as this test process (B1 requires a live supervisor)."""
    path = os.path.join(tmp_dir, "nifty_collector_supervisor.lock")
    SingleInstanceCollectorLock(path).acquire()
    return path


def _env(host: str, port: int, *, user: str = "unit_user") -> dict[str, str]:
    return {
        "DB_HOST": host,
        "DB_PORT": str(port),
        "DB_NAME": "unit_db",
        "DB_USER": user,
        "DB_PASSWORD": SECRET,
    }


class ConnectTimeoutValidationTests(unittest.TestCase):
    def test_default_timeout_is_conservative_and_in_range(self):
        self.assertEqual(DEFAULT_CONNECT_TIMEOUT_SECONDS, 5)
        self.assertEqual(DEFAULT_DB_CONNECT_TIMEOUT_SECONDS, DEFAULT_CONNECT_TIMEOUT_SECONDS)
        self.assertEqual(validate_connect_timeout(DEFAULT_CONNECT_TIMEOUT_SECONDS), 5)

    def test_bounds_are_enforced(self):
        for bad in (0, 1, MAX_CONNECT_TIMEOUT_SECONDS + 1, -5):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                validate_connect_timeout(bad)
        self.assertEqual(validate_connect_timeout(MIN_CONNECT_TIMEOUT_SECONDS), MIN_CONNECT_TIMEOUT_SECONDS)
        self.assertEqual(validate_connect_timeout(MAX_CONNECT_TIMEOUT_SECONDS), MAX_CONNECT_TIMEOUT_SECONDS)

    def test_non_integer_and_bool_are_rejected(self):
        for bad in (2.5, "5", True, None):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                validate_connect_timeout(bad)

    def test_db_settings_alone_are_refused_and_nothing_is_connected(self):
        # P0.1: DB_* values are no longer a connection source for this helper.
        env = _env("127.0.0.1", 55432)
        with mock.patch.object(paper_db.psycopg, "connect") as connect:
            with self.assertRaises(PaperTestTargetError) as ctx:
                get_paper_connection(environ=env)
        connect.assert_not_called()
        message = str(ctx.exception)
        self.assertIn("PAPER_L11_TEST_DSN", message)
        self.assertNotIn(SECRET, message)

    def test_missing_mapping_is_refused(self):
        with mock.patch.object(paper_db.psycopg, "connect") as connect:
            with self.assertRaises(ValueError):
                get_paper_connection()
        connect.assert_not_called()

    def test_connect_timeout_is_passed_to_psycopg(self):
        fake = _verified_fake()
        with mock.patch.object(paper_db.psycopg, "connect", return_value=fake) as connect:
            result = get_paper_connection(connect_timeout_seconds=7, environ={"PAPER_L11_TEST_DSN": _PAPER_TEST_DSN})
        self.assertIs(result, fake)
        self.assertEqual(connect.call_args.kwargs["connect_timeout"], 7)
        self.assertEqual(connect.call_args.args[0], _PAPER_TEST_DSN)

    def test_existing_get_connection_is_unchanged_and_sets_no_timeout(self):
        """Callers of src.database.connection.get_connection keep their current behaviour."""
        from src.database import connection as frozen_connection

        with mock.patch.dict(os.environ, _env("db.local", 5433), clear=False), mock.patch.object(
            frozen_connection.psycopg, "connect", return_value=mock.Mock()
        ) as connect:
            frozen_connection.get_connection()
        self.assertNotIn("connect_timeout", connect.call_args.kwargs)


class ConnectTimeoutOutageTests(unittest.TestCase):
    """A2: a database that is unreachable or silent fails within the configured timeout."""

    @classmethod
    def setUpClass(cls):
        cls.hung = _HungServer()

    @classmethod
    def tearDownClass(cls):
        cls.hung.close()

    def test_refused_port_is_refused_without_connecting(self):
        port = _free_port()
        started = time.monotonic()
        with mock.patch.object(paper_db.psycopg, "connect") as connect, self.assertRaises(PaperTestTargetError):
            get_paper_connection(connect_timeout_seconds=2, environ=_env("127.0.0.1", port))
        connect.assert_not_called()
        self.assertLess(time.monotonic() - started, 5)

    def test_silent_server_is_refused_immediately_without_connecting(self):
        # The hung server would block for the whole timeout if a connection were attempted.
        started = time.monotonic()
        with mock.patch.object(paper_db.psycopg, "connect") as connect, self.assertRaises(PaperTestTargetError):
            get_paper_connection(connect_timeout_seconds=2, environ=_env("127.0.0.1", self.hung.port))
        connect.assert_not_called()
        self.assertLess(time.monotonic() - started, 2)

    def test_cli_refuses_with_config_exit_and_never_connects(self):
        """P0.1: with no approved operational target the CLI exits 2 before any connection."""
        env = _env("127.0.0.1", self.hung.port)
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(paper_db.psycopg, "connect") as connect, redirect_stdout(out):
            lock_path = _live_supervisor_lock(tmp)
            code = paper_runner_cli.main(
                ["--check", "--db-connect-timeout-seconds", "2",
                 "--collector-lock-path", lock_path,
                 "--status-log-path", str(PROJECT_ROOT / "logs" / "unit_test_absent_status.jsonl")],
                config_loader=lambda: object(),
                auth_service_factory=lambda config: object(),
            )
        connect.assert_not_called()
        self.assertEqual(code, 2)
        text = out.getvalue()
        self.assertIn("REFUSED [CONFIG]", text)
        self.assertIn("no database target has been approved", text)
        self.assertNotIn(SECRET, text)

    def test_cli_rejects_out_of_range_timeout_before_any_connection(self):
        with mock.patch.object(paper_db.psycopg, "connect") as connect, self.assertRaises(SystemExit):
            with redirect_stdout(io.StringIO()):
                paper_runner_cli.main(["--check", "--db-connect-timeout-seconds", "0"])
        connect.assert_not_called()


@unittest.skip(
    "P0.1: superseded. Operational CLIs refuse before any connection and no operational target is "
    "approved, so there is no outage-then-recovery run to perform. Refusal is covered by "
    "tests/test_paper_cli_target.py."
)
class OutageRecoveryTests(unittest.TestCase):
    """A3: an outage refuses startup, and the same startup succeeds once the database is back."""

    def _paper_test_env(self) -> dict[str, str]:
        env = {"DB_HOST": "127.0.0.1", "DB_PORT": "55432", "DB_NAME": "paper_test",
               "DB_USER": "paper_test_admin", "DB_PASSWORD": "unused-trust-auth"}
        if not (env["DB_NAME"] == "paper_test" and env["DB_HOST"] == "127.0.0.1" and env["DB_PORT"] == "55432"):
            raise RuntimeError("refusing: DB_* must name paper_test on 127.0.0.1:55432")
        return env

    def test_outage_then_recovery_on_paper_test(self):
        status_path = PROJECT_ROOT / "logs" / "unit_test_absent_status.jsonl"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base_args = ["--check", "--db-connect-timeout-seconds", "2", "--status-log-path", str(status_path),
                     "--collector-lock-path", _live_supervisor_lock(tmp.name)]
        common = {"config_loader": lambda: object(), "auth_service_factory": lambda config: object()}

        # Outage: the database port is closed.
        with mock.patch.dict(os.environ, _env("127.0.0.1", _free_port()), clear=False), redirect_stdout(io.StringIO()) as out:
            outage_code = paper_runner_cli.main(base_args, **common)
        self.assertEqual(outage_code, 4)
        self.assertIn("REFUSED [DATABASE]", out.getvalue())

        # Recovery: the same startup now reaches the database. It then refuses at the health stage
        # (no collector status is present), which shows the database stage has passed.
        with mock.patch.dict(os.environ, self._paper_test_env(), clear=False), redirect_stdout(io.StringIO()) as out:
            recovered_code = paper_runner_cli.main(base_args, **common)
        self.assertEqual(recovered_code, 3)
        self.assertIn("REFUSED [HEALTH]", out.getvalue())
        self.assertNotIn("DATABASE]", out.getvalue())

    def test_direct_connection_recovers_after_failure(self):
        with self.assertRaises(psycopg.OperationalError):
            get_paper_connection(connect_timeout_seconds=2, environ=_env("127.0.0.1", _free_port()))
        conn = get_paper_connection(connect_timeout_seconds=5, environ=self._paper_test_env())
        try:
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                self.assertEqual(cur.fetchone()[0], 1)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
