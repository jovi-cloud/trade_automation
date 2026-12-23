"""P0.1 pure unit tests: explicit database-target validation and blocked operational paper CLIs.

No test in this file connects to PostgreSQL. ``psycopg.connect`` and ``dotenv.load_dotenv`` are
replaced with mocks, and every connection is a fake. ``src.database.connection`` is replaced in
``sys.modules`` with a sentinel, so a fallback to ``get_connection`` would be detected without
importing the real module (its import loads ``.env``).
"""

from __future__ import annotations

import ast
import contextlib
import io
import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import psycopg

from src.market_data.session import IST
from src.monitoring import db_target, paper_db, paper_runner_cli, paper_runner_startup, paper_session_cli
from src.monitoring.db_target import (
    AMBIGUOUS_ENVIRONMENT_VARIABLES,
    IDENTITY_SQL,
    DbTargetError,
    connect_verified,
    validate_dsn_target,
)
from src.monitoring.paper_runner_startup import (
    NO_APPROVED_OPERATIONAL_TARGET,
    REFUSED_CONFIG,
    REFUSED_DATABASE,
    StartupRefused,
    build_paper_runner_session,
)
from src.monitoring.paper_test_connection import (
    PAPER_TEST_DSN_ENV,
    PAPER_TEST_TARGET,
    PaperTestTargetError,
    check_dsn_target,
    connect_paper_test,
)

REPO = Path(__file__).resolve().parents[1]
SECRET = "SECRET-VALUE-P0-1"
GOOD = f"host=127.0.0.1 port=55432 dbname=paper_test user=test_user password={SECRET}"
MODULES_UNDER_TEST = (
    REPO / "src" / "monitoring" / "db_target.py",
    REPO / "src" / "monitoring" / "paper_test_connection.py",
    REPO / "src" / "monitoring" / "paper_db.py",
    REPO / "src" / "monitoring" / "paper_runner_startup.py",
)
HEALTHY_DAY = datetime(2026, 12, 7, 9, 30, tzinfo=IST)  # verified REGULAR session in config/nse_calendar.json
CALENDAR_PATH = REPO / "config" / "nse_calendar.json"
_MISSING = object()


class _FakeCursor:
    def __init__(self, log, row, fail=False):
        self._log = log
        self._row = row
        self._fail = fail

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self._log.append(sql)
        if self._fail:
            raise psycopg.OperationalError("identity query failed")

    def fetchone(self):
        return self._row


class _FakeConnection:
    """Records every statement executed on it. Stands in for a psycopg connection."""

    def __init__(self, row=("paper_test", "127.0.0.1", 55432), *, fail_identity=False):
        self.executed = []
        self.closed = False
        self.autocommit = False
        self._row = row
        self._fail_identity = fail_identity

    def cursor(self):
        return _FakeCursor(self.executed, self._row, fail=self._fail_identity)

    def close(self):
        self.closed = True


class _ScrubbedEnvironment(unittest.TestCase):
    """Remove libpq variables that could change a test's result, for the duration of one test."""

    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in AMBIGUOUS_ENVIRONMENT_VARIABLES:
            os.environ.pop(name, None)


class ValidatorRefusalTests(_ScrubbedEnvironment):
    """Every refusal happens before psycopg.connect is called."""

    def _refuse(self, dsn, target=PAPER_TEST_TARGET, *, timeout=5):
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            with self.assertRaises(DbTargetError) as ctx:
                connect_verified(dsn, target, connect_timeout_seconds=timeout)
        connect.assert_not_called()
        return str(ctx.exception)

    def test_valid_target_passes_validation_without_connecting(self):
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            validate_dsn_target(GOOD, PAPER_TEST_TARGET)
        connect.assert_not_called()

    def test_wrong_database_refused(self):
        self._refuse(GOOD.replace("paper_test", "trading_desk"))

    def test_wrong_host_refused_for_localhost(self):
        self._refuse(GOOD.replace("127.0.0.1", "localhost"))

    def test_wrong_host_refused_for_other_address(self):
        self._refuse(GOOD.replace("127.0.0.1", "10.0.0.5"))

    def test_wrong_port_refused(self):
        self._refuse(GOOD.replace("55432", "5432"))

    def test_missing_dbname_refused(self):
        self._refuse("host=127.0.0.1 port=55432 user=u")

    def test_missing_host_refused(self):
        self._refuse("port=55432 dbname=paper_test user=u")

    def test_missing_port_refused(self):
        self._refuse("host=127.0.0.1 dbname=paper_test user=u")

    def test_missing_user_refused(self):
        self._refuse("host=127.0.0.1 port=55432 dbname=paper_test")

    def test_service_parameter_refused(self):
        self._refuse(GOOD + " service=prod")

    def test_hostaddr_parameter_refused(self):
        self._refuse(GOOD + " hostaddr=10.0.0.5")

    def test_passfile_parameter_refused(self):
        self._refuse(GOOD + " passfile=/somewhere")

    def test_servicefile_parameter_refused(self):
        self._refuse(GOOD + " servicefile=/somewhere")

    def test_multi_host_list_refused(self):
        self._refuse("host=127.0.0.1,localhost port=55432 dbname=paper_test user=u")

    def test_multi_port_list_refused(self):
        self._refuse("host=127.0.0.1 port=55432,5432 dbname=paper_test user=u")

    def test_ambiguous_libpq_environment_refused(self):
        for name in AMBIGUOUS_ENVIRONMENT_VARIABLES:
            with self.subTest(variable=name):
                os.environ[name] = "x"
                try:
                    message = self._refuse(GOOD)
                finally:
                    os.environ.pop(name, None)
                self.assertIn(name, message)

    def test_unparseable_dsn_refused_without_echoing_it(self):
        message = self._refuse(f"host=127.0.0.1 password={SECRET} dbname='unterminated")
        self.assertNotIn(SECRET, message)

    def test_refusal_messages_never_contain_the_password(self):
        cases = [
            GOOD.replace("paper_test", "trading_desk"),
            GOOD.replace("55432", "5432"),
            GOOD + " service=prod",
            "host=127.0.0.1,localhost port=55432 dbname=paper_test user=u password=" + SECRET,
        ]
        for dsn in cases:
            with self.subTest(dsn_kind=dsn.split()[0]):
                self.assertNotIn(SECRET, self._refuse(dsn))

    def test_repeated_keyword_refused_even_with_identical_values(self):
        for dsn in (
            GOOD + " host=127.0.0.1",
            "host=10.0.0.5 " + GOOD,  # a repeat with a different value would silently change the host
            GOOD + " dbname=paper_test",
            GOOD + " port=55432",
        ):
            with self.subTest(dsn_kind=dsn.split()[-1].split("=")[0]):
                message = self._refuse(dsn)
                self.assertIn("repeats parameter", message)
                self.assertNotIn(SECRET, message)

    def test_repeated_keyword_is_detected_even_when_psycopg_keeps_one_value(self):
        from psycopg.conninfo import conninfo_to_dict

        dsn = "host=10.0.0.5 " + GOOD
        self.assertEqual(conninfo_to_dict(dsn)["host"], "127.0.0.1")  # last value silently wins
        self._refuse(dsn)

    def test_missing_password_refused(self):
        self._refuse("host=127.0.0.1 port=55432 dbname=paper_test user=u")

    def test_empty_password_refused(self):
        self._refuse("host=127.0.0.1 port=55432 dbname=paper_test user=u password=''")

    def test_pgpassword_in_process_environment_refused(self):
        os.environ["PGPASSWORD"] = "ambient"
        message = self._refuse(GOOD)
        self.assertIn("PGPASSWORD", message)
        self.assertNotIn("ambient", message)

    def test_string_validation_ignores_the_process_environment(self):
        os.environ["PGSERVICE"] = "prod"
        os.environ["PGPASSWORD"] = "ambient"
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            validate_dsn_target(GOOD, PAPER_TEST_TARGET)  # deterministic: string only
        connect.assert_not_called()

    def test_ambient_check_runs_before_connecting(self):
        os.environ["PGHOSTADDR"] = "10.0.0.5"
        self._refuse(GOOD)

    def test_invalid_timeout_refused_before_connecting(self):
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            with self.assertRaises(ValueError):
                connect_verified(GOOD, PAPER_TEST_TARGET, connect_timeout_seconds=0)
        connect.assert_not_called()


class PaperDbContainmentTests(_ScrubbedEnvironment):
    """get_paper_connection can reach only the approved paper_test target, through connect_paper_test."""

    def test_db_settings_alone_are_refused_without_connecting(self):
        env = {"DB_HOST": "127.0.0.1", "DB_PORT": "55432", "DB_NAME": "paper_test",
               "DB_USER": "paper_test_admin", "DB_PASSWORD": "unused"}
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            with self.assertRaises(PaperTestTargetError):
                paper_db.get_paper_connection(environ=env)
        connect.assert_not_called()

    def test_missing_mapping_is_refused(self):
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            with self.assertRaises(ValueError):
                paper_db.get_paper_connection()
        connect.assert_not_called()

    def test_operational_target_in_dsn_is_refused(self):
        dsn = GOOD.replace("paper_test", "trading_desk")
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            with self.assertRaises(PaperTestTargetError):
                paper_db.get_paper_connection(environ={PAPER_TEST_DSN_ENV: dsn})
        connect.assert_not_called()

    def test_approved_dsn_is_routed_through_connect_verified(self):
        fake = _FakeConnection()
        with mock.patch.object(db_target.psycopg, "connect", return_value=fake) as connect:
            conn = paper_db.get_paper_connection(connect_timeout_seconds=7, environ={PAPER_TEST_DSN_ENV: GOOD})
        self.assertIs(conn, fake)
        connect.assert_called_once_with(GOOD, autocommit=True, connect_timeout=7)
        self.assertEqual(fake.executed, [IDENTITY_SQL])


class IdentityVerificationTests(_ScrubbedEnvironment):
    """Connection is opened with a bounded timeout; only the identity query runs before return."""

    def test_success_runs_only_the_identity_query_and_passes_timeout(self):
        fake = _FakeConnection()
        with mock.patch.object(db_target.psycopg, "connect", return_value=fake) as connect:
            conn = connect_verified(GOOD, PAPER_TEST_TARGET, connect_timeout_seconds=7)
        self.assertIs(conn, fake)
        connect.assert_called_once_with(GOOD, autocommit=True, connect_timeout=7)
        self.assertEqual(fake.executed, [IDENTITY_SQL])
        self.assertFalse(fake.closed)

    def test_identity_mismatch_on_database_closes_connection(self):
        fake = _FakeConnection(row=("trading_desk", "127.0.0.1", 55432))
        with mock.patch.object(db_target.psycopg, "connect", return_value=fake):
            with self.assertRaises(DbTargetError) as ctx:
                connect_verified(GOOD, PAPER_TEST_TARGET)
        self.assertTrue(fake.closed)
        self.assertIn("does not match", str(ctx.exception))
        self.assertEqual(fake.executed, [IDENTITY_SQL])

    def test_identity_mismatch_on_port_closes_connection(self):
        fake = _FakeConnection(row=("paper_test", "127.0.0.1", 5432))
        with mock.patch.object(db_target.psycopg, "connect", return_value=fake):
            with self.assertRaises(DbTargetError):
                connect_verified(GOOD, PAPER_TEST_TARGET)
        self.assertTrue(fake.closed)

    def test_failed_identity_query_closes_connection(self):
        fake = _FakeConnection(fail_identity=True)
        with mock.patch.object(db_target.psycopg, "connect", return_value=fake):
            with self.assertRaises(DbTargetError):
                connect_verified(GOOD, PAPER_TEST_TARGET)
        self.assertTrue(fake.closed)

    def test_driver_error_is_reported_by_class_name_only(self):
        error = psycopg.OperationalError(f"could not connect password={SECRET}")
        with mock.patch.object(db_target.psycopg, "connect", side_effect=error):
            with self.assertRaises(DbTargetError) as ctx:
                connect_verified(GOOD, PAPER_TEST_TARGET)
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertIn("OperationalError", str(ctx.exception))

    def test_no_application_sql_before_identity_verification(self):
        # The only statement a connection may run before it is returned is the identity query.
        fake = _FakeConnection()
        with mock.patch.object(db_target.psycopg, "connect", return_value=fake):
            connect_verified(GOOD, PAPER_TEST_TARGET)
        self.assertEqual(fake.executed, [IDENTITY_SQL])


class PaperTestWrapperCompatibilityTests(_ScrubbedEnvironment):
    def test_public_names_are_preserved(self):
        self.assertEqual(PAPER_TEST_DSN_ENV, "PAPER_L11_TEST_DSN")
        self.assertTrue(issubclass(PaperTestTargetError, DbTargetError))
        self.assertTrue(callable(connect_paper_test))
        self.assertTrue(callable(check_dsn_target))

    def test_check_dsn_target_raises_paper_test_error_and_opens_nothing(self):
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            with self.assertRaises(PaperTestTargetError):
                check_dsn_target(GOOD.replace("paper_test", "trading_desk"))
            check_dsn_target(GOOD)
        connect.assert_not_called()

    def test_connect_paper_test_returns_verified_connection(self):
        fake = _FakeConnection()
        with mock.patch.object(db_target.psycopg, "connect", return_value=fake):
            conn = connect_paper_test({PAPER_TEST_DSN_ENV: GOOD})
        self.assertIs(conn, fake)

    def test_connect_paper_test_missing_variable_refuses_without_connecting(self):
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            with self.assertRaises(PaperTestTargetError):
                connect_paper_test({})
        connect.assert_not_called()

    def test_db_star_settings_do_not_substitute_for_the_dsn(self):
        with mock.patch.object(db_target.psycopg, "connect") as connect:
            with self.assertRaises(PaperTestTargetError):
                connect_paper_test({"DB_HOST": "127.0.0.1", "DB_NAME": "paper_test", "DB_PORT": "55432"})
        connect.assert_not_called()


class OperationalCliBlockedTests(_ScrubbedEnvironment):
    """No operational paper CLI may connect until a target is approved."""

    def setUp(self):
        super().setUp()
        dotenv_patch = mock.patch("dotenv.load_dotenv")
        self.load_dotenv = dotenv_patch.start()
        self.addCleanup(dotenv_patch.stop)
        # Replace only the production connection module entry, then restore exactly what was there.
        # patch.dict on sys.modules is avoided: it would discard modules imported during the test.
        key = "src.database.connection"
        previous = sys.modules.get(key, _MISSING)
        self.get_connection_sentinel = mock.MagicMock(name="src.database.connection")
        sys.modules[key] = self.get_connection_sentinel

        def _restore():
            if previous is _MISSING:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = previous

        self.addCleanup(_restore)

    def _assert_nothing_touched(self, connect, config_loader, ownership):
        connect.assert_not_called()
        config_loader.assert_not_called()
        ownership.assert_not_called()
        self.load_dotenv.assert_not_called()
        self.get_connection_sentinel.get_connection.assert_not_called()

    def test_startup_without_explicit_factory_refuses_with_clear_reason(self):
        config_loader = mock.Mock(name="config_loader")
        with mock.patch.object(db_target.psycopg, "connect") as connect, \
                mock.patch.object(paper_runner_startup, "verify_supervisor_ownership") as ownership:
            with self.assertRaises(StartupRefused) as ctx:
                build_paper_runner_session(config_loader=config_loader)
        self.assertEqual(ctx.exception.category, REFUSED_CONFIG)
        self.assertEqual(ctx.exception.reason, NO_APPROVED_OPERATIONAL_TARGET)
        self.assertIn("no database target has been approved", ctx.exception.reason)
        self._assert_nothing_touched(connect, config_loader, ownership)

    def test_runner_cli_refuses_and_exits_nonzero(self):
        with mock.patch.object(db_target.psycopg, "connect") as connect, \
                mock.patch.object(paper_runner_startup, "verify_supervisor_ownership") as ownership:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = paper_runner_cli.main(["--check"])
        self.assertEqual(code, paper_runner_cli.EXIT_CONFIG)
        self.assertIn("operational paper trading is blocked", out.getvalue())
        self.assertIn("no database target has been approved", out.getvalue())
        connect.assert_not_called()
        ownership.assert_not_called()
        self.load_dotenv.assert_not_called()
        self.get_connection_sentinel.get_connection.assert_not_called()

    def test_session_cli_refuses_and_exits_with_config_code(self):
        with mock.patch.object(db_target.psycopg, "connect") as connect, \
                mock.patch.object(paper_runner_startup, "verify_supervisor_ownership") as ownership:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = paper_session_cli.main(["--run", "--session-date", "2026-12-07"], clock=lambda: HEALTHY_DAY)
        self.assertEqual(code, paper_session_cli.EXIT_CONFIG)
        self.assertIn("operational paper trading is blocked", out.getvalue())
        connect.assert_not_called()
        ownership.assert_not_called()
        self.load_dotenv.assert_not_called()
        self.get_connection_sentinel.get_connection.assert_not_called()


class ExplicitFactoryInjectionTests(_ScrubbedEnvironment):
    """Injected factories keep working, and their failures still map to startup refusals."""

    def _common_patches(self):
        ownership = mock.patch.object(
            paper_runner_startup, "verify_supervisor_ownership",
            return_value=mock.Mock(supervised=True, reason_code=None),
        )
        ownership.start()
        self.addCleanup(ownership.stop)

    def test_factory_failure_is_a_database_refusal_and_factory_called_once(self):
        self._common_patches()
        factory = mock.Mock(side_effect=ConnectionError("unreachable"))
        with self.assertRaises(StartupRefused) as ctx:
            build_paper_runner_session(
                calendar_path=CALENDAR_PATH,
                config_loader=lambda: object(),
                connection_factory=factory,
                auth_service_factory=lambda cfg: object(),
                clock=lambda: HEALTHY_DAY,
            )
        self.assertEqual(ctx.exception.category, REFUSED_DATABASE)
        factory.assert_called_once_with()

    def test_injected_factory_connection_is_used_for_the_session(self):
        self._common_patches()
        fake = _FakeConnection()
        factory = mock.Mock(return_value=fake)
        gate = mock.Mock()
        gate.assess.return_value = mock.Mock(healthy=True, feed_state="HEALTHY", reason_code=None,
                                             incident_type=None)
        with mock.patch.object(paper_runner_startup, "build_paper_feed_gate", return_value=gate), \
                mock.patch.object(paper_runner_startup, "PostgresPaperRunner"):
            session = build_paper_runner_session(
                calendar_path=CALENDAR_PATH,
                config_loader=lambda: object(),
                connection_factory=factory,
                auth_service_factory=lambda cfg: object(),
                clock=lambda: HEALTHY_DAY,
            )
        self.addCleanup(session.close)
        factory.assert_called_once_with()
        self.assertIs(session.connection, fake)
        self.assertTrue(session.report.healthy)
        self.assertTrue(fake.autocommit)


class StaticDependencyTests(unittest.TestCase):
    """The changed modules import no configuration loader and no production connection module."""

    @staticmethod
    def _tree(path: Path) -> ast.AST:
        return ast.parse(path.read_text(encoding="utf-8"))

    def test_no_import_of_dotenv_or_production_connection_module(self):
        for path in MODULES_UNDER_TEST:
            with self.subTest(module=path.name):
                for node in ast.walk(self._tree(path)):
                    if isinstance(node, ast.ImportFrom):
                        module = node.module or ""
                        self.assertNotIn("dotenv", module)
                        self.assertNotEqual(module, "src.database.connection")
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            self.assertNotIn("dotenv", alias.name)
                            self.assertNotEqual(alias.name, "src.database.connection")

    def test_no_code_identifier_refers_to_load_dotenv_or_get_connection(self):
        for path in MODULES_UNDER_TEST:
            with self.subTest(module=path.name):
                tree = self._tree(path)
                names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
                names |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
                self.assertNotIn("load_dotenv", names)
                self.assertNotIn("get_connection", names)


if __name__ == "__main__":
    unittest.main()
