"""M16.5: dedicated nifty_market_ops connector — pure fakes, no live DB, no .env, no secrets echoed."""

from __future__ import annotations

import ast
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import psycopg

from src.integrations.kite.persistence import LiveCandlePersistenceWorker
from src.integrations.kite.reconciler import NiftyHistoricalReconciler
from src.monitoring import supervisor_cli
from src.monitoring.db_target import (
    IDENTITY_SQL,
    ROLE_IDENTITY_SQL,
    DbTargetError,
    connect_verified,
    validate_dsn_target,
)
from src.monitoring.nifty_ops_connection import (
    NIFTY_OPS_DSN_ENV,
    NIFTY_OPS_TARGET,
    NO_OPS_CONNECTOR_MESSAGE,
    NiftyOpsTargetError,
    check_nifty_ops_dsn_target,
    connect_nifty_ops,
    nifty_ops_connect_factory,
    require_nifty_ops_dsn,
)
from src.monitoring.recovery import SubprocessCollectorRunner
from src.monitoring.supervisor_readiness import (
    REASON_IDENTITY_REFUSED,
    REASON_MISSING_OPS_DSN,
    REASON_READY,
    DatabaseReadiness,
    operational_target,
)

REPO = Path(__file__).resolve().parents[1]
SECRET = "SECRET-VALUE-M16-5-NEVER-ECHO"
GOOD_DSN = (
    f"host=127.0.0.1 port=5432 dbname=nifty_market_ops "
    f"user=nifty_collector password={SECRET}"
)
BAD_DB_DSN = (
    f"host=127.0.0.1 port=5432 dbname=trading_desk "
    f"user=nifty_collector password={SECRET}"
)
BAD_USER_DSN = (
    f"host=127.0.0.1 port=5432 dbname=nifty_market_ops "
    f"user=postgres password={SECRET}"
)
OPS_IDENTITY = ("nifty_market_ops", "127.0.0.1", 5432)
WRONG_IDENTITY = ("trading_desk", "127.0.0.1", 5432)


class _FakeCursor:
    def __init__(self, log, *, identity_row, role, fail_identity=False, fail_role=False):
        self._log = log
        self._identity_row = identity_row
        self._role = role
        self._fail_identity = fail_identity
        self._fail_role = fail_role
        self._last = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self._log.append(sql)
        self._last = sql
        if sql == IDENTITY_SQL and self._fail_identity:
            raise psycopg.OperationalError("identity query failed")
        if sql == ROLE_IDENTITY_SQL and self._fail_role:
            raise psycopg.OperationalError("role query failed")

    def fetchone(self):
        if self._last == IDENTITY_SQL:
            return self._identity_row
        if self._last == ROLE_IDENTITY_SQL:
            return (self._role,)
        if self._last == "SELECT 1":
            return (1,)
        return (1,)


class _FakeConnection:
    def __init__(
        self,
        *,
        identity_row=OPS_IDENTITY,
        role="nifty_collector",
        fail_identity=False,
        fail_role=False,
        autocommit=None,
    ):
        self.executed = []
        self.closed = False
        self.autocommit = autocommit
        self.commits = 0
        self.rollbacks = 0
        self._identity_row = identity_row
        self._role = role
        self._fail_identity = fail_identity
        self._fail_role = fail_role

    def cursor(self):
        return _FakeCursor(
            self.executed,
            identity_row=self._identity_row,
            role=self._role,
            fail_identity=self._fail_identity,
            fail_role=self._fail_role,
        )

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


class _ScrubbedEnvironment(unittest.TestCase):
    def setUp(self):
        self._saved = {}
        for name in (
            NIFTY_OPS_DSN_ENV,
            "PGSERVICE",
            "PGSERVICEFILE",
            "PGHOSTADDR",
            "PGPASSFILE",
            "PGPASSWORD",
            "DB_HOST",
            "DB_PORT",
            "DB_NAME",
            "DB_USER",
            "DB_PASSWORD",
        ):
            self._saved[name] = os.environ.pop(name, None)

    def tearDown(self):
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


class OperationalTargetTests(_ScrubbedEnvironment):
    def test_operational_target_is_dedicated_nifty_ops(self):
        target = operational_target()
        self.assertIs(target, NIFTY_OPS_TARGET)
        self.assertEqual(target.dbname, "nifty_market_ops")
        self.assertEqual(target.host, "127.0.0.1")
        self.assertEqual(target.port, 5432)
        self.assertEqual(target.user, "nifty_collector")


class MissingDsnFailClosedTests(_ScrubbedEnvironment):
    def test_require_dsn_refuses_when_unset(self):
        with self.assertRaises(NiftyOpsTargetError) as ctx:
            require_nifty_ops_dsn({})
        self.assertIn(NIFTY_OPS_DSN_ENV, str(ctx.exception))
        self.assertNotIn(SECRET, str(ctx.exception))

    def test_connect_refuses_when_dsn_missing(self):
        with self.assertRaises(NiftyOpsTargetError):
            connect_nifty_ops({})

    def test_supervisor_cli_no_longer_gates_on_ops_dsn(self):
        # M4A: the collector is memory-only; DSN-free startup is covered in test_p03_supervisor_readiness.
        source = (REPO / "src" / "monitoring" / "supervisor_cli.py").read_text(encoding="utf-8")
        self.assertNotIn("require_nifty_ops_dsn", source)
        self.assertNotIn(REASON_MISSING_OPS_DSN, source)
        self.assertNotIn("DatabaseReadiness", source)


class NoDbStarFallbackTests(_ScrubbedEnvironment):
    def test_persistence_refuses_missing_connector_without_importing_get_connection(self):
        sentinel = mock.MagicMock()
        with mock.patch.dict(sys.modules, {"src.database.connection": sentinel}):
            worker = LiveCandlePersistenceWorker(connect=None)
            with self.assertRaises(RuntimeError) as ctx:
                worker._open_connection()
        self.assertEqual(str(ctx.exception), NO_OPS_CONNECTOR_MESSAGE)
        sentinel.get_connection.assert_not_called()

    def test_reconciler_refuses_missing_connector_without_importing_get_connection(self):
        sentinel = mock.MagicMock()
        with mock.patch.dict(sys.modules, {"src.database.connection": sentinel}):
            rec = NiftyHistoricalReconciler(object(), connect=None)
            with self.assertRaises(RuntimeError) as ctx:
                rec._open_connection()
        self.assertEqual(str(ctx.exception), NO_OPS_CONNECTOR_MESSAGE)
        sentinel.get_connection.assert_not_called()

    def test_persistence_and_reconciler_source_have_no_get_connection_import(self):
        for rel in (
            "src/integrations/kite/persistence.py",
            "src/integrations/kite/reconciler.py",
            "src/monitoring/supervisor_cli.py",
            "src/monitoring/nifty_ops_connection.py",
            "src/integrations/kite/collector_cli.py",
        ):
            source = (REPO / rel).read_text(encoding="utf-8")
            tree = ast.parse(source)
            imported = {
                node.module
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom) and node.module
            }
            self.assertNotIn("src.database.connection", imported, rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module == "src.database.connection":
                    self.fail(f"{rel} imports src.database.connection")
                if isinstance(node, ast.Name) and node.id == "get_connection":
                    self.fail(f"{rel} references get_connection by name")


class DsnTargetValidationTests(_ScrubbedEnvironment):
    def test_good_dsn_is_accepted(self):
        check_nifty_ops_dsn_target(GOOD_DSN)

    def test_wrong_dbname_is_refused(self):
        with self.assertRaises(NiftyOpsTargetError) as ctx:
            check_nifty_ops_dsn_target(BAD_DB_DSN)
        self.assertIn("dbname", str(ctx.exception))
        self.assertNotIn(SECRET, str(ctx.exception))

    def test_wrong_user_is_refused(self):
        with self.assertRaises(NiftyOpsTargetError) as ctx:
            check_nifty_ops_dsn_target(BAD_USER_DSN)
        msg = str(ctx.exception)
        self.assertIn("user", msg)
        self.assertNotIn(SECRET, msg)
        self.assertNotIn("password=", msg.lower())


class IdentityAcceptanceTests(_ScrubbedEnvironment):
    def test_correct_identity_and_role_accepted_with_autocommit_false(self):
        fake = _FakeConnection(autocommit=None)
        with mock.patch("src.monitoring.db_target.psycopg.connect", return_value=fake) as connect:
            conn = connect_nifty_ops({NIFTY_OPS_DSN_ENV: GOOD_DSN}, autocommit=False)
        self.assertIs(conn, fake)
        connect.assert_called_once()
        self.assertFalse(connect.call_args.kwargs.get("autocommit", True))
        self.assertIn(IDENTITY_SQL, fake.executed)
        self.assertIn(ROLE_IDENTITY_SQL, fake.executed)
        self.assertFalse(fake.closed)

    def test_wrong_database_identity_rejected_and_closed(self):
        fake = _FakeConnection(identity_row=WRONG_IDENTITY)
        with mock.patch("src.monitoring.db_target.psycopg.connect", return_value=fake):
            with self.assertRaises(NiftyOpsTargetError) as ctx:
                connect_nifty_ops({NIFTY_OPS_DSN_ENV: GOOD_DSN})
        self.assertTrue(fake.closed)
        self.assertNotIn(SECRET, str(ctx.exception))

    def test_wrong_role_rejected_before_writes(self):
        fake = _FakeConnection(role="postgres")
        with mock.patch("src.monitoring.db_target.psycopg.connect", return_value=fake):
            with self.assertRaises(NiftyOpsTargetError) as ctx:
                connect_nifty_ops({NIFTY_OPS_DSN_ENV: GOOD_DSN})
        self.assertTrue(fake.closed)
        self.assertIn("role", str(ctx.exception).lower())
        self.assertNotIn(SECRET, str(ctx.exception))


class SharedConnectorWiringTests(_ScrubbedEnvironment):
    def test_readiness_uses_injected_ops_connector(self):
        fake = _FakeConnection()
        result = DatabaseReadiness(
            target=NIFTY_OPS_TARGET,
            connect=lambda: fake,
        ).check()
        self.assertTrue(result.ready)
        self.assertEqual(result.reason_code, REASON_READY)
        self.assertIn(IDENTITY_SQL, fake.executed)
        self.assertIn(ROLE_IDENTITY_SQL, fake.executed)
        self.assertIn("SELECT 1", fake.executed)
        self.assertTrue(fake.closed)

    def test_readiness_refuses_wrong_role(self):
        fake = _FakeConnection(role="postgres")
        result = DatabaseReadiness(target=NIFTY_OPS_TARGET, connect=lambda: fake).check()
        self.assertFalse(result.ready)
        self.assertEqual(result.reason_code, REASON_IDENTITY_REFUSED)
        self.assertTrue(fake.closed)

    def test_factory_is_shared_shape_for_workers(self):
        fake = _FakeConnection()
        with mock.patch(
            "src.monitoring.nifty_ops_connection.connect_verified",
            return_value=fake,
        ) as verified:
            os.environ[NIFTY_OPS_DSN_ENV] = GOOD_DSN
            factory = nifty_ops_connect_factory(autocommit=False)
            conn = factory()
        self.assertIs(conn, fake)
        self.assertFalse(verified.call_args.kwargs["autocommit"])
        self.assertIs(verified.call_args.args[1], NIFTY_OPS_TARGET)


class TransactionHandlingTests(_ScrubbedEnvironment):
    def test_commit_and_rollback_on_fake_connection(self):
        fake = _FakeConnection()

        class _Repo:
            def __init__(self, conn):
                self.conn = conn

            def register_instrument(self, *a, **k):
                return None

            def save_bars(self, bars):
                return None

        worker = LiveCandlePersistenceWorker(
            connect=lambda: fake,
            repository_factory=_Repo,
            batch_size=10,
        )
        # Drive one successful write batch path via private helper with a tiny fake candle list.
        from datetime import datetime, timezone
        from decimal import Decimal

        from src.integrations.kite.candle_builder import LiveCandle

        candle = LiveCandle(
            symbol="NIFTY",
            exchange="NSE",
            timeframe="1m",
            timestamp=datetime(2020, 1, 1, 4, 0, tzinfo=timezone.utc),
            open=Decimal("1"),
            high=Decimal("1"),
            low=Decimal("1"),
            close=Decimal("1"),
            volume=0,
            volume_status="UNAVAILABLE",
            source="test",
            is_complete=True,
        )
        worker._write_batch([candle])
        self.assertEqual(fake.commits, 1)
        self.assertEqual(fake.rollbacks, 0)

        class _BoomRepo(_Repo):
            def save_bars(self, bars):
                raise RuntimeError("boom")

        fake2 = _FakeConnection()
        worker2 = LiveCandlePersistenceWorker(
            connect=lambda: fake2,
            repository_factory=_BoomRepo,
            batch_size=10,
        )
        with self.assertRaises(RuntimeError):
            worker2._write_batch([candle])
        self.assertEqual(fake2.rollbacks, 1)
        self.assertTrue(fake2.closed)


class ConnectionErrorFailClosedTests(_ScrubbedEnvironment):
    def test_psycopg_error_is_wrapped_without_secret(self):
        with mock.patch(
            "src.monitoring.db_target.psycopg.connect",
            side_effect=psycopg.OperationalError(f"FATAL password {SECRET}"),
        ):
            with self.assertRaises(NiftyOpsTargetError) as ctx:
                connect_nifty_ops({NIFTY_OPS_DSN_ENV: GOOD_DSN})
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertIn("failed", str(ctx.exception).lower())


class SecretHygieneTests(_ScrubbedEnvironment):
    def test_validation_errors_never_include_password(self):
        for dsn in (BAD_DB_DSN, BAD_USER_DSN, "not-a-dsn"):
            with self.subTest(dsn=dsn[:20]):
                with self.assertRaises(DbTargetError) as ctx:
                    validate_dsn_target(dsn, NIFTY_OPS_TARGET, source=NIFTY_OPS_DSN_ENV)
                self.assertNotIn(SECRET, str(ctx.exception))
                self.assertNotIn("password=", str(ctx.exception).lower())


class SupervisorSubprocessEnvTests(_ScrubbedEnvironment):
    def test_subprocess_never_receives_ops_dsn_env_and_never_prints_it(self):
        # M3 data compliance: the collector keeps bars in memory only, so the DSN is withheld.
        os.environ[NIFTY_OPS_DSN_ENV] = GOOD_DSN
        captured = {}

        def _fake_popen(cmd, env=None, **kwargs):
            captured["cmd"] = cmd
            captured["env"] = env
            return mock.Mock(poll=mock.Mock(return_value=None))

        out = io.StringIO()
        with mock.patch("src.monitoring.recovery.subprocess.Popen", side_effect=_fake_popen), \
                contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out):
            with tempfile.TemporaryDirectory() as tmp:
                runner = SubprocessCollectorRunner(status_log_path=Path(tmp) / "status.jsonl")
                runner.start()
        self.assertIsNotNone(captured.get("env"))
        self.assertNotIn(NIFTY_OPS_DSN_ENV, captured["env"])
        self.assertNotIn("--persist", captured["cmd"])
        printed = out.getvalue()
        self.assertNotIn(SECRET, printed)
        self.assertNotIn(GOOD_DSN, printed)

    def test_real_subprocess_start_is_refused_inside_isolated_test_run(self):
        with mock.patch.dict(os.environ, {"QORVEX_ISOLATED_TEST_RUN": "1"}), tempfile.TemporaryDirectory() as tmp:
            runner = SubprocessCollectorRunner(status_log_path=Path(tmp) / "status.jsonl")
            with self.assertRaises(RuntimeError) as ctx:
                runner.start()
        self.assertIn("isolated test run", str(ctx.exception))
        self.assertNotIn(SECRET, str(ctx.exception))


class CollectorCliWiringTests(_ScrubbedEnvironment):
    def test_persist_flag_is_refused_by_data_policy(self):
        from src.integrations.kite import collector_cli

        os.environ[NIFTY_OPS_DSN_ENV] = GOOD_DSN
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = collector_cli.main(["--persist"])
        self.assertEqual(rc, 1)
        self.assertIn(collector_cli.PERSIST_REFUSED_MESSAGE, out.getvalue())
        self.assertNotIn(SECRET, out.getvalue())
        self.assertNotIn(GOOD_DSN, out.getvalue())


if __name__ == "__main__":
    unittest.main()
