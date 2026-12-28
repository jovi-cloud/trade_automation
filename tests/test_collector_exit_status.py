"""P0.4 Deliverable 1: collector CLI exit status and shutdown reporting.

Fake collector and persistence objects only. No database, no ticker, no live feed, and no real process exit:
main() is called in-process with its collaborators patched."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.integrations.kite import collector_cli
from src.integrations.kite.errors import KiteAuthError
from src.integrations.kite.live_feed import NiftyLiveCollector
from tests.test_kite_live_collector import _setup_collector

EXIT_OK = collector_cli.EXIT_OK
EXIT_STARTUP_OR_AUTH_FAILED = collector_cli.EXIT_STARTUP_OR_AUTH_FAILED
EXIT_CAPACITY = collector_cli.EXIT_CAPACITY_EXHAUSTED
EXIT_UNCLEAN = collector_cli.EXIT_SHUTDOWN_UNCLEAN
EXIT_UNPERSISTED = collector_cli.EXIT_UNPERSISTED_CANDLES
EXIT_RECONNECT = collector_cli.EXIT_RECONNECT_EXHAUSTED


class _FakePersistence:
    def __init__(self, *, unpersisted=0, errors=0, capacity=False, on_stop=None):
        self.unpersisted = unpersisted
        self.errors = errors
        self.capacity = capacity
        self.on_stop = on_stop

    def status(self):
        return SimpleNamespace(
            persistence_errors=self.errors,
            unpersisted_candles=self.unpersisted,
            capacity_exhausted=self.capacity,
        )


class _FakeCollector:
    def __init__(self, persistence, *, capacity=False, shutdown_clean=True, alive_threads=(),
                 auth_error=False, flush_fails=False, noreconnect=False):
        self.persistence_worker = persistence
        self.capacity_stop_triggered = False
        self._noreconnect = noreconnect
        self.shutdown_clean = shutdown_clean
        self.alive_threads_after_shutdown = tuple(alive_threads)
        self.noreconnect_triggered = False
        self._capacity = capacity
        self._auth_error = auth_error
        self._flush_fails = flush_fails
        self._stop_flag = threading.Event()
        self._stop_event = SimpleNamespace(is_set=self._stop_flag.is_set)
        self.stop_calls = 0

    def start(self, *, threaded_ticker=True):
        if self._auth_error:
            raise KiteAuthError("session rejected")
        if self._capacity:
            self.capacity_stop_triggered = True
            self._stop_flag.set()
        if self._noreconnect:
            self.noreconnect_triggered = True
            self._stop_flag.set()

    def stop(self):
        self.stop_calls += 1
        if self._flush_fails and self.persistence_worker is not None:
            # A failed final flush: the write errors and the candle is still unpersisted.
            self.persistence_worker.errors += 1
            self.persistence_worker.unpersisted += 1

    def status_summary(self):
        return {
            "symbol": "NIFTY",
            "shutdown_clean": self.shutdown_clean,
            "capacity_exhausted": bool(self.persistence_worker and self.persistence_worker.capacity),
        }


class _Calendar:
    def get_session(self, _date):
        return SimpleNamespace(session_type="REGULAR", verification_status="VERIFIED")


def _config():
    return SimpleNamespace(api_key="key", api_secret="secret", token_store_path="unused")


def _run_main(collector_kwargs=None, *, persist=False, status_log=None, config_error=None):
    """Run collector_cli.main() in-process with patched collaborators. Returns (rc, stdout, collector, persistence)."""
    collector_kwargs = dict(collector_kwargs or {})
    persistence = _FakePersistence(
        unpersisted=collector_kwargs.pop("unpersisted", 0),
        errors=collector_kwargs.pop("errors", 0),
        capacity=collector_kwargs.pop("capacity_status", False),
        on_stop=None,
    )
    flush_fails = collector_kwargs.pop("flush_fails", False)
    created = {}

    def _make_collector(*_args, **_kwargs):
        c = _FakeCollector(persistence, flush_fails=flush_fails, **collector_kwargs)
        created["collector"] = c
        return c

    argv = ["--max-runtime-seconds", "0", "--calendar-path", "unused", "--serve-bars-port", "0"]
    if persist:
        argv.append("--persist")
    if status_log is not None:
        argv += ["--status-log-path", str(status_log)]

    load_config = (
        patch.object(collector_cli, "load_kite_config", side_effect=config_error)
        if config_error is not None
        else patch.object(collector_cli, "load_kite_config", return_value=_config())
    )
    out = io.StringIO()
    with (
        load_config,
        patch.object(collector_cli, "load_runtime_calendar", return_value=_Calendar()),
        patch.object(collector_cli, "LiveCandlePersistenceWorker", return_value=persistence),
        patch.object(collector_cli, "NiftyLiveCollector", side_effect=_make_collector),
        patch.object(collector_cli, "LocalTokenStore", return_value=SimpleNamespace()),
        redirect_stdout(out),
    ):
        rc = collector_cli.main(argv)
    return rc, out.getvalue(), created.get("collector"), persistence


def _final_status(stdout: str) -> dict:
    line = [l for l in stdout.splitlines() if "final_status=" in l][-1]
    return line.split("final_status=", 1)[1]


class EvaluateExitOutcomeTests(unittest.TestCase):
    """Pure precedence table: no CLI, no collector."""

    def _eval(self, **overrides):
        base = dict(
            runtime_auth_error=False,
            capacity_triggered=False,
            capacity_exhausted=False,
            shutdown_clean=True,
            final_flush_errors=0,
            alive_threads=(),
            unpersisted_candles=0,
        )
        base.update(overrides)
        return collector_cli.evaluate_exit_outcome(**base)

    def test_documented_code_values(self):
        self.assertEqual(
            (EXIT_OK, EXIT_STARTUP_OR_AUTH_FAILED, EXIT_CAPACITY, EXIT_UNCLEAN, EXIT_UNPERSISTED, EXIT_RECONNECT),
            (0, 1, 10, 11, 12, 13),
        )

    def test_clean_shutdown_is_zero_with_no_reasons(self):
        self.assertEqual(self._eval(), (0, ()))

    def test_each_single_failure_maps_to_its_code(self):
        self.assertEqual(self._eval(capacity_triggered=True), (10, ("persistence_capacity_exhausted",)))
        self.assertEqual(self._eval(capacity_exhausted=True)[0], 10)
        self.assertEqual(self._eval(shutdown_clean=False), (11, ("shutdown_unclean",)))
        self.assertEqual(self._eval(final_flush_errors=1), (11, ("final_flush_failed",)))
        self.assertEqual(self._eval(alive_threads=("kite-bar-persister",)), (11, ("threads_alive",)))
        self.assertEqual(self._eval(unpersisted_candles=3), (12, ("unpersisted_candles",)))
        self.assertEqual(self._eval(reconnect_exhausted=True), (13, ("reconnect_exhausted",)))

    def test_unpersisted_takes_code_12_even_when_shutdown_is_also_unclean(self):
        code, reasons = self._eval(shutdown_clean=False, unpersisted_candles=2)
        self.assertEqual(code, 12)
        self.assertEqual(reasons, ("shutdown_unclean", "unpersisted_candles"))

    def test_other_unclean_shutdown_without_unpersisted_candles_is_code_11(self):
        self.assertEqual(self._eval(shutdown_clean=False)[0], 11)
        self.assertEqual(self._eval(alive_threads=("t",))[0], 11)
        self.assertEqual(self._eval(final_flush_errors=1)[0], 11)

    def test_reconnect_exhaustion_precedence(self):
        self.assertEqual(self._eval(reconnect_exhausted=True, capacity_triggered=True)[0], 10)
        self.assertEqual(self._eval(reconnect_exhausted=True, unpersisted_candles=2)[0], 13)
        self.assertEqual(self._eval(reconnect_exhausted=True, shutdown_clean=False)[0], 13)
        self.assertEqual(self._eval(reconnect_exhausted=True, runtime_auth_error=True)[0], 1)

    def test_precedence_is_auth_then_capacity_then_unclean_then_unpersisted(self):
        all_on = dict(
            runtime_auth_error=True, capacity_triggered=True, shutdown_clean=False,
            final_flush_errors=1, alive_threads=("t",), unpersisted_candles=2,
        )
        code, reasons = self._eval(**all_on)
        self.assertEqual(code, 1)
        self.assertEqual(
            reasons,
            (
                "auth_session_error",
                "persistence_capacity_exhausted",
                "shutdown_unclean",
                "final_flush_failed",
                "threads_alive",
                "unpersisted_candles",
            ),
        )
        self.assertEqual(self._eval(capacity_triggered=True, shutdown_clean=False, unpersisted_candles=2)[0], 10)
        self.assertEqual(self._eval(shutdown_clean=False, unpersisted_candles=2)[0], 12)
        self.assertEqual(self._eval(unpersisted_candles=2, final_flush_errors=0)[0], 12)

    def test_same_inputs_give_same_result(self):
        kwargs = dict(capacity_triggered=True, shutdown_clean=False, unpersisted_candles=4)
        self.assertEqual(self._eval(**kwargs), self._eval(**kwargs))


class CliExitStatusTests(unittest.TestCase):
    def test_clean_shutdown_returns_zero_and_records_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "status.jsonl"
            rc, out, collector, _ = _run_main({}, status_log=log)
            self.assertEqual(rc, EXIT_OK)
            final = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(final["event"], "final_status")
            self.assertEqual(final["status"]["exit_code"], 0)
            self.assertEqual(final["status"]["exit_reasons"], [])
            self.assertEqual(collector.stop_calls, 1)

    def test_capacity_exhaustion_returns_its_code(self):
        rc, out, _, _ = _run_main({"capacity": True, "capacity_status": True})
        self.assertEqual(rc, EXIT_CAPACITY)
        self.assertIn("'exit_reasons': ['persistence_capacity_exhausted']", _final_status(out))

    def test_recovered_capacity_exhaustion_exits_zero(self):
        # Exhaustion seen during the run but cleared before exit: no code 10.
        rc, _out, _, _ = _run_main({"capacity": True})
        self.assertEqual(rc, EXIT_OK)

    def test_recovered_exhaustion_with_unpersisted_candles_exits_twelve_without_capacity_reason(self):
        rc, out, _, _ = _run_main({"capacity": True, "unpersisted": 2})
        self.assertEqual(rc, EXIT_UNPERSISTED)
        final = _final_status(out)
        self.assertNotIn("persistence_capacity_exhausted", final)
        self.assertIn("unpersisted_candles", final)

    def test_unclean_shutdown_returns_its_code(self):
        rc, out, _, _ = _run_main({"shutdown_clean": False})
        self.assertEqual(rc, EXIT_UNCLEAN)
        self.assertIn("'exit_reasons': ['shutdown_unclean']", _final_status(out))

    def test_threads_alive_at_shutdown_returns_unclean_code(self):
        rc, out, _, _ = _run_main({"shutdown_clean": False, "alive_threads": ("kite-bar-persister",)})
        self.assertEqual(rc, EXIT_UNCLEAN)
        self.assertIn("threads_alive", _final_status(out))

    def test_failed_final_flush_leaves_unpersisted_candles_and_returns_code_12(self):
        rc, out, _, persistence = _run_main({"shutdown_clean": False, "flush_fails": True})
        self.assertEqual(rc, EXIT_UNPERSISTED)
        final = _final_status(out)
        self.assertIn("'final_flush_failed'", final)
        self.assertIn("'unpersisted_candles'", final)
        self.assertIn("'shutdown_unclean'", final)
        self.assertEqual(persistence.unpersisted, 1)

    def test_unpersisted_candles_return_unpersisted_code_when_shutdown_reports_clean(self):
        rc, out, _, _ = _run_main({"unpersisted": 2})
        self.assertEqual(rc, EXIT_UNPERSISTED)
        self.assertIn("'exit_reasons': ['unpersisted_candles']", _final_status(out))

    def test_multiple_failures_are_deterministic_and_all_reported(self):
        kwargs = {
            "capacity": True,
            "capacity_status": True,
            "shutdown_clean": False,
            "flush_fails": True,
            "alive_threads": ("kite-bar-persister",),
        }
        rc1, out1, _, _ = _run_main(dict(kwargs))
        rc2, out2, _, _ = _run_main(dict(kwargs))
        self.assertEqual(rc1, EXIT_CAPACITY)
        self.assertEqual(rc1, rc2)
        self.assertEqual(_final_status(out1), _final_status(out2))
        final = _final_status(out1)
        for reason in (
            "persistence_capacity_exhausted",
            "shutdown_unclean",
            "final_flush_failed",
            "threads_alive",
            "unpersisted_candles",
        ):
            self.assertIn(f"'{reason}'", final)

    def test_final_status_keeps_the_collectors_own_shutdown_fields(self):
        """The collector's shutdown_clean=False must still be visible after the exit fields are added."""
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "status.jsonl"
            rc, _, _, _ = _run_main({"capacity": True, "capacity_status": True, "shutdown_clean": False},
                                    status_log=log)
            status = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["status"]
            self.assertEqual(status["shutdown_clean"], False)
            self.assertEqual(status["exit_code"], EXIT_CAPACITY)
            self.assertIn("shutdown_unclean", status["exit_reasons"])

    def test_terminal_reconnect_exhaustion_returns_13(self):
        rc, out, _, _ = _run_main({"noreconnect": True})
        self.assertEqual(rc, EXIT_RECONNECT)
        self.assertIn("'exit_reasons': ['reconnect_exhausted']", _final_status(out))

    def test_reconnect_exhaustion_with_unpersisted_candles_returns_13_and_reports_both(self):
        rc, out, _, _ = _run_main({"noreconnect": True, "unpersisted": 3})
        self.assertEqual(rc, EXIT_RECONNECT)
        final = _final_status(out)
        self.assertIn("'reconnect_exhausted'", final)
        self.assertIn("'unpersisted_candles'", final)

    def test_runtime_auth_error_keeps_exit_one_and_is_reported(self):
        rc, out, _, _ = _run_main({"auth_error": True})
        self.assertEqual(rc, EXIT_STARTUP_OR_AUTH_FAILED)
        self.assertIn("Collector error: session rejected", out)
        self.assertIn("'auth_session_error'", _final_status(out))

    def test_runtime_auth_error_takes_precedence_over_capacity(self):
        rc, out, _, _ = _run_main({"auth_error": True, "capacity": True, "capacity_status": True})
        self.assertEqual(rc, EXIT_STARTUP_OR_AUTH_FAILED)
        final = _final_status(out)
        self.assertIn("'auth_session_error'", final)
        self.assertIn("'persistence_capacity_exhausted'", final)

    def test_startup_config_failure_still_returns_one_without_collector(self):
        with patch.object(collector_cli, "NiftyLiveCollector") as collector_cls:
            from src.integrations.kite.errors import KiteAuthError as _E
            rc, out, _, _ = _run_main(config_error=_E("no config"))
        self.assertEqual(rc, EXIT_STARTUP_OR_AUTH_FAILED)
        self.assertIn("Startup failed", out)
        self.assertNotIn("final_status=", out)


class CapacityFlagWiringTests(unittest.TestCase):
    def test_capacity_handler_records_evidence_and_does_not_stop_collector(self):
        stand_in = SimpleNamespace(
            _stop_event=threading.Event(),
            _update_backpressure=lambda: False,
            capacity_stop_triggered=False,
        )
        NiftyLiveCollector._handle_capacity_exhausted(stand_in)
        self.assertTrue(stand_in.capacity_stop_triggered)
        self.assertFalse(stand_in._stop_event.is_set())


class RealCollectorWiringTests(unittest.TestCase):
    """Uses the real NiftyLiveCollector and its real ticker callbacks (SpyTicker: no network)."""

    def test_temporary_disconnect_and_reconnect_are_not_terminal(self):
        statuses = []
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _setup_collector(tmp, statuses=statuses)
            collector.start()
            try:
                ticker = tickers[0]
                ticker.on_error(ticker, 1006, "transient network error")
                ticker.on_close(ticker, 1006, "transient close")
                ticker.on_reconnect(ticker, 1)
                ticker.on_reconnect(ticker, 2)
                self.assertFalse(collector.noreconnect_triggered)
                self.assertFalse(collector._stop_event.is_set())
                code, reasons = collector_cli.evaluate_exit_outcome(
                    runtime_auth_error=False,
                    capacity_triggered=bool(collector.capacity_stop_triggered),
                    capacity_exhausted=False,
                    shutdown_clean=True,
                    final_flush_errors=0,
                    alive_threads=(),
                    unpersisted_candles=0,
                    reconnect_exhausted=bool(collector.noreconnect_triggered),
                )
                self.assertEqual((code, reasons), (0, ()))
            finally:
                collector.stop()

    def test_terminal_reconnect_exhaustion_sets_stop_and_returns_13(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _setup_collector(tmp)
            collector.start()
            try:
                ticker = tickers[0]
                ticker.on_close(ticker, 1006, "closed")
                ticker.on_noreconnect(ticker)
                self.assertTrue(collector.noreconnect_triggered)
                self.assertTrue(collector._stop_event.is_set())
                code, reasons = collector_cli.evaluate_exit_outcome(
                    runtime_auth_error=False,
                    capacity_triggered=False,
                    capacity_exhausted=False,
                    shutdown_clean=True,
                    final_flush_errors=0,
                    alive_threads=(),
                    unpersisted_candles=0,
                    reconnect_exhausted=bool(collector.noreconnect_triggered),
                )
                self.assertEqual((code, reasons), (13, ("reconnect_exhausted",)))
            finally:
                collector.stop()

    def test_capacity_handler_records_evidence_and_does_not_stop_collector(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, _tickers = _setup_collector(tmp)
            self.assertFalse(collector.capacity_stop_triggered)
            collector._handle_capacity_exhausted()  # the real method
            self.assertTrue(collector.capacity_stop_triggered)
            self.assertFalse(collector._stop_event.is_set())

    def test_capacity_handler_is_idempotent_and_never_stops_collector(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, _tickers = _setup_collector(tmp)
            collector._handle_capacity_exhausted()
            collector._handle_capacity_exhausted()
            self.assertTrue(collector.capacity_stop_triggered)
            self.assertFalse(collector._stop_event.is_set())
