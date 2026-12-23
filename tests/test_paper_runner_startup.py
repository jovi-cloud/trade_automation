"""L10.4.4 completion: production startup composition and refusal behaviour.

Tests call ``main`` (the CLI) and ``build_paper_runner_session`` (the composition it uses), so the
production path is exercised, not a hand-built gate.

Test doubles, labelled: the Kite configuration is injected (no .env read); the Kite auth service is
a fake, except in the no-token case, where the real KiteAuthService is used and makes no network
call; the collector status file is written by the test. The database tests use the real
``get_connection`` with DB_* pointed at the disposable paper_test database, behind a guard that
refuses any other database.
"""

import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

import psycopg

from src.integrations.kite.auth import KiteSessionExpiredError
from src.integrations.kite.config import KiteAuthConfig, KiteConfigError
from src.market_data.calendar import DEFAULT_CALENDAR_PATH
from src.market_data.session import IST
from src.monitoring import paper_runner_cli
from src.monitoring.paper_test_connection import connect_paper_test
from src.monitoring.paper_health_providers import KiteAuthProbe, kite_auth_probe
from src.monitoring.paper_feed_gate import PaperRunnerFeedGate
from src.monitoring.paper_runner_startup import (
    REFUSED_CALENDAR,
    REFUSED_CONFIG,
    REFUSED_DATABASE,
    REFUSED_HEALTH,
    StartupRefused,
    build_paper_runner_session,
)
from src.monitoring.lock import SingleInstanceCollectorLock
from tests.test_paper_health_providers import SECRET, _FakeAuth, _FakeConnection, _production_shape

DSN = os.getenv("PAPER_RUNNER_TEST_DSN")
HEALTHY_DAY = datetime(2026, 12, 7, 9, 30, tzinfo=IST)  # verified REGULAR session
WEEKEND = datetime(2026, 12, 12, 9, 30, tzinfo=IST)
UNVERIFIED = datetime(2027, 1, 4, 9, 30, tzinfo=IST)


def _config(token_dir):
    return KiteAuthConfig(api_key="test-api-key", api_secret=SECRET,
                          token_store_path=os.path.join(token_dir, "token.json"))


_UNSET = object()  # "use the fake default"; None means "use the real production default"


class _Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now = self.now + timedelta(seconds=seconds)


class _Hanging:
    """Labelled test double: a verification that does not return until released."""

    def __init__(self):
        self.release = threading.Event()
        self.calls = 0

    def verify_stored_session(self):
        self.calls += 1
        self.release.wait(5)
        return None


class _StartupHarness(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.status_path = os.path.join(self._tmp.name, "nifty_collector_status.jsonl")
        self.token_dir = self._tmp.name
        # L10.4.5 B1: startup requires a live supervisor lock. The real lock class is used, owned by
        # this test process as a stand-in for the supervisor. No collector is started.
        self.lock_path = os.path.join(self._tmp.name, "nifty_collector_supervisor.lock")
        self._lock = SingleInstanceCollectorLock(self.lock_path)
        self._lock.acquire()
        self.addCleanup(self._lock.release)

    def _write_status(self, now, *, caught_up=True):
        summary = _production_shape(now, caught_up=caught_up)
        with open(self.status_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"event": "status", "status": summary}) + "\n")
        os.utime(self.status_path, (now.timestamp(), now.timestamp()))

    def _run(self, argv_extra=(), *, now=HEALTHY_DAY, auth=_UNSET, config=None, connection=_UNSET,
             calendar=None, write_status=True):
        if write_status:
            self._write_status(now)
        argv = ["--check", "--status-log-path", self.status_path, "--collector-lock-path", self.lock_path, *argv_extra]
        if calendar is not None:
            argv += ["--calendar-path", calendar]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = paper_runner_cli.main(
                argv,
                config_loader=config or (lambda: _config(self.token_dir)),
                connection_factory=(lambda: _FakeConnection(result=(1,))) if connection is _UNSET else connection,
                auth_service_factory=(lambda cfg: _FakeAuth(ok=True)) if auth is _UNSET else auth,
                clock=_Clock(now),
            )
        return code, out.getvalue()


class StartupRefusalTests(_StartupHarness):
    def test_healthy_startup_passes_with_exit_zero_and_no_session(self):
        code, out = self._run()
        self.assertEqual(code, 0, out)
        self.assertIn("startup PASSED", out)
        self.assertIn("no session started", out)
        self.assertIn("no collector started", out)

    def test_composition_wires_production_gate_into_runner(self):
        self._write_status(HEALTHY_DAY)
        session = build_paper_runner_session(
            config_loader=lambda: _config(self.token_dir),
            connection_factory=lambda: _FakeConnection(result=(1,)),
            auth_service_factory=lambda cfg: _FakeAuth(ok=True),
            status_log_path=self.status_path,
            collector_lock_path=self.lock_path,
            clock=_Clock(HEALTHY_DAY),
        )
        self.addCleanup(session.close)
        self.assertIsInstance(session.gate, PaperRunnerFeedGate)
        self.assertIs(session.runner._gate, session.gate)
        self.assertTrue(session.report.healthy)
        self.assertEqual(session.report.calendar_path, str(DEFAULT_CALENDAR_PATH))
        self.assertTrue(session.connection.autocommit)

    def test_missing_kite_configuration_refuses_with_config_category(self):
        def missing():
            raise KiteConfigError("Missing or empty required setting: KITE_API_KEY")

        code, out = self._run(config=missing)
        self.assertEqual(code, 2)
        self.assertIn(f"[{REFUSED_CONFIG}]", out)
        self.assertNotIn(SECRET, out)

    def test_missing_calendar_file_refuses_with_calendar_category(self):
        code, out = self._run(calendar=os.path.join(self.token_dir, "absent.json"))
        self.assertEqual(code, 2)
        self.assertIn(f"[{REFUSED_CALENDAR}]", out)

    def test_database_unavailable_refuses_with_database_category(self):
        def down():
            raise psycopg.OperationalError("connection refused")

        code, out = self._run(connection=down)
        self.assertEqual(code, 4)
        self.assertIn(f"[{REFUSED_DATABASE}]", out)
        self.assertNotIn("connection refused", out)

    def test_invalid_kite_session_refuses_with_health_category(self):
        code, out = self._run(auth=lambda cfg: _FakeAuth(ok=False))
        self.assertEqual(code, 3)
        self.assertIn(f"[{REFUSED_HEALTH}]", out)
        self.assertIn("AUTH_INVALID", out)
        self.assertNotIn(SECRET, out)

    def test_no_stored_kite_session_refuses_without_any_network_call(self):
        """Real KiteAuthService, no token file: verify_stored_session raises before any request."""
        code, out = self._run(auth=None)  # None = real production KiteAuthService
        self.assertEqual(code, 3)
        self.assertIn("AUTH_INVALID", out)

    def test_missing_collector_status_refuses_with_health_category(self):
        code, out = self._run(write_status=False)
        self.assertEqual(code, 3)
        self.assertIn(f"[{REFUSED_HEALTH}]", out)

    def test_incomplete_reconciliation_refuses_with_health_category(self):
        self._write_status(HEALTHY_DAY, caught_up=False)
        code, out = self._run(write_status=False)
        self.assertEqual(code, 3)
        self.assertIn("RECONCILIATION_INCOMPLETE", out)

    def test_non_trading_day_refuses_with_health_category(self):
        code, out = self._run(now=WEEKEND)
        self.assertEqual(code, 3)
        self.assertIn("SESSION_NOT_TRADING", out)

    def test_date_outside_verified_calendar_refuses(self):
        code, out = self._run(now=UNVERIFIED)
        self.assertEqual(code, 3)
        self.assertIn("SESSION_UNVERIFIED", out)

    def test_auth_exception_text_never_reaches_output(self):
        class _Leaky:
            def verify_stored_session(self):
                raise RuntimeError(f"token {SECRET} rejected")

        code, out = self._run(auth=lambda cfg: _Leaky())
        self.assertEqual(code, 3)
        self.assertNotIn(SECRET, out)

    def test_unexpected_error_reports_class_name_only(self):
        def boom(cfg):
            raise ValueError(f"leak {SECRET}")

        code, out = self._run(auth=boom)
        self.assertEqual(code, 2)  # auth service construction failure is a CONFIG refusal
        self.assertNotIn(SECRET, out)
        self.assertIn("ValueError", out)

    def test_cli_requires_check_flag(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                paper_runner_cli.main([])
        self.assertEqual(ctx.exception.code, 2)


class KiteProbeBoundsTests(unittest.TestCase):
    def test_hanging_verification_times_out_fail_closed_and_stacks_no_request(self):
        hanging = _Hanging()
        clock = _Clock(HEALTHY_DAY)
        probe = KiteAuthProbe(hanging, timeout_seconds=0.05, invalid_ttl_seconds=30,
                              clock=lambda: clock.now.timestamp())
        self.addCleanup(hanging.release.set)
        self.assertFalse(probe())
        self.assertFalse(probe())  # within the invalid TTL: cached, no new request
        self.assertEqual(hanging.calls, 1)
        self.assertEqual(probe.verifications_started, 1)

    def test_probe_recovers_only_after_hung_request_returns_and_ttl_expires(self):
        hanging = _Hanging()
        clock = _Clock(HEALTHY_DAY)
        probe = KiteAuthProbe(hanging, timeout_seconds=0.05, invalid_ttl_seconds=30,
                              clock=lambda: clock.now.timestamp())
        self.assertFalse(probe())
        hanging.release.set()  # the hung request now returns successfully
        probe._inflight.thread.join(2)
        clock.advance(31)
        self.assertTrue(probe())
        self.assertEqual(probe.verifications_started, 2)

    def test_valid_session_is_cached_for_the_valid_ttl(self):
        auth = _FakeAuth(ok=True)
        clock = _Clock(HEALTHY_DAY)
        probe = KiteAuthProbe(auth, timeout_seconds=5, valid_ttl_seconds=300,
                              clock=lambda: clock.now.timestamp())
        self.assertTrue(probe())
        clock.advance(299)
        self.assertTrue(probe())
        self.assertEqual(auth.calls, 1)
        clock.advance(2)
        self.assertTrue(probe())
        self.assertEqual(auth.calls, 2)

    def test_invalid_session_is_rechecked_after_its_shorter_ttl(self):
        auth = _FakeAuth(ok=False)
        clock = _Clock(HEALTHY_DAY)
        probe = KiteAuthProbe(auth, timeout_seconds=5, invalid_ttl_seconds=30,
                              clock=lambda: clock.now.timestamp())
        self.assertFalse(probe())
        self.assertFalse(probe())
        self.assertEqual(auth.calls, 1)
        clock.advance(31)
        self.assertFalse(probe())
        self.assertEqual(auth.calls, 2)

    def test_factory_rejects_non_positive_timeout(self):
        with self.assertRaises(ValueError):
            kite_auth_probe(_FakeAuth(), timeout_seconds=0)


def _snapshot(conn, day):
    tables = ("paper_signals", "paper_signal_decisions", "paper_feed_incidents", "paper_positions",
              "paper_trade_events", "paper_runner_state", "paper_shadow_trades", "paper_daily_reports")
    out = {}
    with conn.cursor() as cur:
        for table in tables:
            cur.execute(f"SELECT count(*) FROM {table}")
            out[table] = cur.fetchone()[0]
    return out


def _paper_test_connection():
    """Approved test-only connection: connect_paper_test reads PAPER_L11_TEST_DSN and verifies identity."""
    return connect_paper_test()


@unittest.skipUnless(os.getenv("PAPER_L11_TEST_DSN"), "set PAPER_L11_TEST_DSN to the disposable paper_test database")
class ProductionDatabaseStartupTests(_StartupHarness):
    def _env(self, **overrides):
        base = {"DB_HOST": "127.0.0.1", "DB_PORT": "55432", "DB_NAME": "paper_test",
                "DB_USER": "paper_test_admin", "DB_PASSWORD": "unused-trust-auth"}
        base.update(overrides)
        return mock.patch.dict(os.environ, base)

    def test_healthy_startup_through_real_get_connection_writes_nothing(self):
        with self._env():
            observer = _paper_test_connection()
            self.addCleanup(observer.close)
            before = _snapshot(observer, HEALTHY_DAY.date())
            code, out = self._run(connection=_paper_test_connection)
        self.assertEqual(code, 0, out)
        self.assertEqual(_snapshot(observer, HEALTHY_DAY.date()), before)
        with observer.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_runner_state WHERE session_date = %s", (HEALTHY_DAY.date(),))
            self.assertEqual(cur.fetchone()[0], 0, "startup must not start a session")

    def test_default_path_is_refused_with_config_exit_and_no_connection(self):
        """P0.1: no factory means no operational target; the run refuses with exit 2, nothing connects."""
        with self._env(), mock.patch("psycopg.connect") as connect:
            code, out = self._run(connection=None)
        connect.assert_not_called()
        self.assertEqual(code, 2)
        self.assertIn("[CONFIG]", out)
        self.assertIn("no database target has been approved", out)
