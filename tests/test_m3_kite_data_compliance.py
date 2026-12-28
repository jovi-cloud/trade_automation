"""Milestone 3: Kite data-compliance remediation (synthetic data only, loopback only).

Proves that Kite market data is never persisted or routed into paper/simulated execution,
that live analysis runs from the transient in-memory store, and that safety gates are unchanged.
All bars here are synthetic; a "kite_*" source label is only a provenance tag on fake values.
"""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.compliance.emergency_stop import EmergencyStopController, EmergencyStopError  # noqa: E402
from src.database.bars import PostgresMarketDataRepository  # noqa: E402
from src.desk_ops import transient_records  # noqa: E402
from src.desk_ops.continuous import ContinuousSession, ObservationRejected  # noqa: E402
from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication, LivePaperAppError  # noqa: E402
from src.desk_ops.live_paper_app_server import LivePaperAppServer  # noqa: E402
from src.desk_ops.live_paper_runtime import LivePaperAssemblyError, assemble_live_continuous_paper  # noqa: E402
from src.desk_ops.nifty_intelligence import (  # noqa: E402
    NiftyIntelligenceReport,
    evaluate_live_nifty_intelligence,
    list_analysis_history,
    record_analysis_history,
)
from src.desk_ops.ops_bars_reader import read_ops_completed_bars  # noqa: E402
from src.desk_ops.trade_decision_engine import (  # noqa: E402
    list_trade_decisions,
    record_trade_decision,
    run_trade_decision_cycle,
)
from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, live_broker_auth_enabled  # noqa: E402
from src.execution.gates import (  # noqa: E402
    REAL_EXECUTION_AVAILABLE,
    assert_not_real_broker_adapter,
    broker_cancel_all_enabled,
    order_mutation_enabled,
)
from src.execution.oms.service import ExecutionDisabledError, OrderManagementSystem  # noqa: E402
from src.integrations.kite import collector_cli  # noqa: E402
from src.integrations.kite.persistence import LiveCandlePersistenceWorker  # noqa: E402
from src.live_intelligence.service import LiveIntelligenceService  # noqa: E402
from src.live_intelligence.store import TRANSIENT_STORE_PATH, LiveIntelligenceStore  # noqa: E402
from src.market_data.data_policy import (  # noqa: E402
    KITE_PAPER_PROHIBITED,
    TRANSIENT_SOURCE_LABEL,
    KiteDataPolicyViolation,
    refuse_kite_in_simulation,
    strip_market_prices,
)
from src.market_data.models import VOLUME_AVAILABLE, MarketBar  # noqa: E402
from src.market_data.observations import MarketObservation  # noqa: E402
from src.market_data.transient_bars_server import (  # noqa: E402
    TRANSIENT_BARS_TOKEN_FILE_ENV,
    TRANSIENT_BARS_URL_ENV,
    TransientBarsServer,
    TransientBarsUnavailable,
    fetch_transient_bars,
)
from src.market_data.transient_store import TransientBarStore  # noqa: E402
from src.monitoring import recovery  # noqa: E402
from src.operations.supervisor_runtime import GracefulSubprocessCollectorRunner  # noqa: E402
from src.settlement.pg import PostgresSettlementStore, settlement_provider_from_env  # noqa: E402
from src.settlement.qualification import UnavailableSettlementProvider  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
REPO_ROOT = Path(__file__).resolve().parents[1]
SESSION_START = datetime(2026, 12, 18, 9, 15, tzinfo=IST)


def _bars(timeframe: str, count: int, *, source: str = "synthetic", start: datetime = SESSION_START,
          complete: bool = True) -> list[MarketBar]:
    step = timedelta(minutes=5 if timeframe == "5m" else 1)
    out = []
    for i in range(count):
        base = 1000 + i
        out.append(MarketBar(
            symbol="NIFTY", exchange="NSE", timeframe=timeframe, timestamp=start + i * step,
            open=str(base), high=str(base + 2), low=str(base - 1), close=str(base + 1),
            volume=100, source=source, is_complete=complete, volume_status=VOLUME_AVAILABLE,
        ))
    return out


class _RecordingCursor:
    def __init__(self, log: list, registered=(("NIFTY", "NSE"),)) -> None:
        self.log = log
        self._registered = list(registered)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.log.append(("execute", sql.strip().split()[0]))

    def executemany(self, sql, rows):
        self.log.append(("executemany", len(list(rows))))

    def fetchall(self):
        return self._registered

    def fetchone(self):
        return None


class _RecordingConnection:
    def __init__(self) -> None:
        self.log: list = []

    def cursor(self):
        return _RecordingCursor(self.log)


def _intel_report(now: datetime) -> NiftyIntelligenceReport:
    return NiftyIntelligenceReport(
        assessed_at=now, available=True, source=f"{TRANSIENT_SOURCE_LABEL} (kite_websocket)",
        freshness_1m="FRESH", freshness_5m="FRESH",
        last_1m_at=(now - timedelta(minutes=1)).isoformat(), last_5m_at=(now - timedelta(minutes=5)).isoformat(),
        last_close="1001.0", bias="BULLISH", strength="1.00", trend="BULLISH", momentum="BULLISH",
        momentum_pct="0.0700", volatility_pct="0.025", support="990.0", resistance="1010.0", vwap="1000.0",
        sentiment="UNAVAILABLE", strategy_assessment="INDEX_SETUP_BULLISH", candidate_status="NO_SUITABLE_CANDIDATE",
        rejection_reason="NFO unavailable", warnings=("nfo_options_unavailable",), quality="OK",
    )


class ProhibitedPersistenceIsBlocked(unittest.TestCase):
    def setUp(self) -> None:
        transient_records.clear_all()

    def test_postgres_repository_refuses_kite_bars_before_any_sql(self):
        for source in ("kite_websocket", "kite_historical"):
            conn = _RecordingConnection()
            repo = PostgresMarketDataRepository(conn)
            with self.assertRaises(KiteDataPolicyViolation):
                repo.save_bars(_bars("1m", 2, source=source))
            with self.assertRaises(KiteDataPolicyViolation):
                repo.save_bars_with_outcomes(_bars("5m", 2, source=source))
            self.assertEqual(conn.log, [], "no SQL may run for Kite-sourced bars")

    def test_postgres_repository_still_accepts_non_kite_bars(self):
        conn = _RecordingConnection()
        saved = PostgresMarketDataRepository(conn).save_bars(_bars("1m", 3, source="historical_csv"))
        self.assertEqual(saved, 3)
        self.assertIn(("executemany", 3), conn.log)

    def test_settlement_store_refuses_kite_observations_and_assessments(self):
        store = PostgresSettlementStore(_RecordingConnection())
        with self.assertRaises(KiteDataPolicyViolation):
            store.append(SimpleNamespace(source="kite_historical"))
        with self.assertRaises(KiteDataPolicyViolation):
            store.append_failure(SimpleNamespace(key=None, at=None, reason="x"))
        with self.assertRaises(KiteDataPolicyViolation):
            store.record_assessment(SimpleNamespace(), None, now=SESSION_START)

    def test_live_engine_never_uses_postgres_settlement_data(self):
        provider = settlement_provider_from_env({"NIFTY_OPS_DSN": "dbname=nifty_market_ops host=127.0.0.1"})
        self.assertIsInstance(provider, UnavailableSettlementProvider)

    def test_collector_persist_flag_is_refused_without_starting_anything(self):
        out = io.StringIO()
        with patch.object(collector_cli, "NiftyLiveCollector") as collector_cls, contextlib.redirect_stdout(out):
            rc = collector_cli.main(["--persist"])
        self.assertEqual(rc, collector_cli.EXIT_STARTUP_OR_AUTH_FAILED)
        collector_cls.assert_not_called()
        self.assertIn("permanent storage of Kite market data is prohibited", out.getvalue())

    def test_supervisor_launch_commands_are_non_persistent_and_withhold_dsn(self):
        graceful = GracefulSubprocessCollectorRunner(status_log_path=Path(tempfile.gettempdir()) / "m3_s.jsonl")
        cmd = graceful.build_command()
        self.assertNotIn("--persist", cmd)
        self.assertIn("--reconcile", cmd)

        captured = {}

        def fake_popen(cmd, env=None, **_kw):
            captured["cmd"], captured["env"] = cmd, env
            return SimpleNamespace(pid=1, poll=lambda: None)

        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {"NIFTY_OPS_DSN": "dbname=nifty_market_ops", "DATABASE_URL": "x"}), \
                patch.object(recovery.subprocess, "Popen", fake_popen):
            recovery.SubprocessCollectorRunner(status_log_path=Path(tmp) / "s.jsonl").start()
        self.assertNotIn("--persist", captured["cmd"])
        self.assertNotIn("NIFTY_OPS_DSN", captured["env"])
        self.assertNotIn("DATABASE_URL", captured["env"])

    def test_real_collector_never_starts_inside_an_isolated_test_run(self):
        with patch.dict(os.environ, {"QORVEX_ISOLATED_TEST_RUN": "1"}):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(RuntimeError):
                    recovery.SubprocessCollectorRunner(status_log_path=Path(tmp) / "s.jsonl").start()
                with self.assertRaises(RuntimeError):
                    GracefulSubprocessCollectorRunner(status_log_path=Path(tmp) / "s.jsonl").start()
            out = io.StringIO()
            with patch.object(collector_cli, "load_kite_config") as load_cfg, contextlib.redirect_stdout(out):
                rc = collector_cli.main(["--max-runtime-seconds", "0"])
        self.assertEqual(rc, collector_cli.EXIT_STARTUP_OR_AUTH_FAILED)
        load_cfg.assert_not_called()
        self.assertIn(collector_cli.ISOLATED_REFUSED_MESSAGE, out.getvalue())

    def test_collector_status_records_never_contain_prices(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "status.jsonl"
            collector_cli._append_status_jsonl(
                str(path), "status",
                {"connected": True, "latest_price": "24321.5", "nested": {"close": "1", "ltp": 2, "ok": 1}},
            )
            text = path.read_text(encoding="utf-8")
        self.assertNotIn("24321.5", text)
        self.assertNotIn("latest_price", text)
        record = json.loads(text)
        self.assertEqual(record["status"], {"connected": True, "nested": {"ok": 1}})

    def test_strip_market_prices_is_recursive_and_non_destructive(self):
        src = {"latest_price": 1, "a": {"vwap": 2, "b": 3}}
        self.assertEqual(strip_market_prices(src), {"a": {"b": 3}})
        self.assertIn("latest_price", src)

    def test_analysis_history_and_decisions_are_never_written_to_disk(self):
        now = datetime(2026, 12, 18, 11, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "journal.sqlite"
            self.assertTrue(record_analysis_history(journal, _intel_report(now)))
            self.assertFalse(record_analysis_history(journal, _intel_report(now)), "deduplicated")
            self.assertEqual(len(list_analysis_history(journal)), 1)
            dec, history = run_trade_decision_cycle(journal_path=journal, desk_config_path=None, now=now,
                                                    intel=_intel_report(now), audit_store=_AuditSpy())
            self.assertEqual(history[0].decision_id, dec.decision_id)
            self.assertFalse(record_trade_decision(journal, dec), "deduplicated")
            self.assertEqual(len(list_trade_decisions(journal)), 1)
            self.assertFalse(dec.executable_options_ready)
            self.assertEqual(list(Path(tmp).iterdir()), [], "nothing may be written to disk")

    def test_decision_audit_events_carry_no_market_prices(self):
        now = datetime(2026, 12, 18, 11, 5, tzinfo=IST)
        spy = _AuditSpy()
        with tempfile.TemporaryDirectory() as tmp:
            run_trade_decision_cycle(journal_path=Path(tmp) / "j.sqlite", desk_config_path=None, now=now,
                                     intel=_intel_report(now), audit_store=spy)
        self.assertTrue(spy.events)
        blob = json.dumps([e["payload"] for e in spy.events], default=str)
        for price in ("1001.0", "990.0", "1010.0", "1000.0"):
            self.assertNotIn(price, blob)
        final = [e for e in spy.events if e["event_type"] == "DECISION_ACCEPTED_OR_REJECTED"][0]
        self.assertTrue(final["payload"]["market_data_omitted"])
        self.assertNotIn("explanation", final["payload"])

    def test_live_intelligence_store_can_be_fully_transient(self):
        before = set(Path.cwd().iterdir())
        store = LiveIntelligenceStore(TRANSIENT_STORE_PATH)
        self.assertEqual(store.counts()["forecast_records"], 0)
        store.ensure()
        self.assertEqual(store.query("SELECT value FROM store_meta WHERE key='schema'")[0]["value"],
                         "live_intelligence.store.v1")
        self.assertEqual(set(Path.cwd().iterdir()), before, "transient store must not create a file")
        service = LiveIntelligenceService(pack_path=Path(tempfile.gettempdir()) / "absent.json",
                                          store_path=TRANSIENT_STORE_PATH)
        self.assertTrue(service.store.transient)
        ui_source = (REPO_ROOT / "src" / "qorvex_ui" / "main_window.py").read_text(encoding="utf-8")
        self.assertIn("store_path=TRANSIENT_STORE_PATH", ui_source)


class _AuditSpy:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def append_event(self, **kwargs):
        self.events.append(kwargs)


class KiteDataNeverReachesPaperOrSimulation(unittest.TestCase):
    def _obs(self, origin: str) -> MarketObservation:
        d = "100"
        return MarketObservation(at=SESSION_START, spot=d, underlying_close=d, bid=d, ask=d, premium=d, origin=origin)

    def test_continuous_session_rejects_kite_origin_observations(self):
        clock = SimpleNamespace(now=lambda: SESSION_START)
        session = ContinuousSession(runtime=None, source=None, clock=clock, stop=None, target=None)
        with self.assertRaises(ObservationRejected):
            session._validate_observation(self._obs("KITE_LIVE"))
        session._validate_observation(self._obs("SYNTHETIC_TEST"))

    def test_continuous_session_cannot_be_configured_for_kite_origin(self):
        with self.assertRaises(KiteDataPolicyViolation):
            ContinuousSession(runtime=None, source=None, clock=None, stop=None, target=None,
                              expected_origin="KITE_LIVE")

    def test_live_data_paper_assembly_is_refused(self):
        with self.assertRaises(LivePaperAssemblyError) as ctx:
            assemble_live_continuous_paper(config=None, deps=None, journal=None, recovery=None)
        self.assertEqual(str(ctx.exception), KITE_PAPER_PROHIBITED)

    def test_paper_app_start_is_refused_even_with_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = LivePaperApplication(paths=LivePaperAppPaths(journal=Path(tmp) / "j.sqlite"),
                                       confirm_live_market_data_paper=True)
            with self.assertRaises(LivePaperAppError) as ctx:
                app.start()
            self.assertEqual(str(ctx.exception), KITE_PAPER_PROHIBITED)
            self.assertEqual(app.snapshot().get("app_state"), "REFUSED")
            self.assertFalse((Path(tmp) / "j.sqlite").exists())

    def test_cli_continuous_kite_live_is_refused(self):
        from src.desk_ops import cli as desk_cli

        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(out):
            rc = desk_cli.main(["--continuous", "--kite-live", "--confirm-live-market-data-paper",
                                "--paper-journal", str(Path(tmp) / "j.sqlite")])
        self.assertEqual(rc, desk_cli.EXIT_REJECTED)
        self.assertIn(f"reason={KITE_PAPER_PROHIBITED}", out.getvalue())
        self.assertIn("orders_placed=0", out.getvalue())

    def test_kite_live_observation_source_cannot_be_constructed(self):
        from src.desk_ops.kite_live_source import KiteLiveObservationSource

        with self.assertRaises(KiteDataPolicyViolation):
            KiteLiveObservationSource(feed=object())

    def test_offline_origins_remain_allowed(self):
        for origin in ("SYNTHETIC_TEST", "RECORDED_QUOTE_TEST", "RECORDED_MARKET_DATA", "synthetic"):
            refuse_kite_in_simulation(origin, context="test")
        for origin in ("KITE_LIVE", "kite_websocket", "kite_historical"):
            with self.assertRaises(KiteDataPolicyViolation):
                refuse_kite_in_simulation(origin, context="test")

    def test_market_observation_is_one_shared_type(self):
        from src.desk_ops import replay
        from src.integrations.kite import option_quotes, options_live_feed

        self.assertIs(replay.MarketObservation, MarketObservation)
        self.assertIs(option_quotes.MarketObservation, MarketObservation)
        self.assertIs(options_live_feed.MarketObservation, MarketObservation)

    def test_execution_package_import_does_not_load_paper_modules(self):
        probe = ("import sys, src.execution, src.execution.gates; "
                 "bad=[m for m in ('src.options_paper.service','src.execution.paper_adapter',"
                 "'src.execution.integration','src.desk_ops.replay') if m in sys.modules]; print(bad)")
        env = {k: v for k, v in os.environ.items() if k not in ("NIFTY_OPS_DSN", "DATABASE_URL")}
        env["PYTHONPATH"] = str(REPO_ROOT)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        res = subprocess.run([sys.executable, "-c", probe], cwd=str(REPO_ROOT), env=env,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "[]")
        from src.execution import PaperExecutionAdapter

        self.assertEqual(PaperExecutionAdapter.__name__, "PaperExecutionAdapter")


class TransientLiveAnalysisPath(unittest.TestCase):
    def test_store_upsert_precedence_range_and_eviction(self):
        store = TransientBarStore({"1m": 5})
        ws = _bars("1m", 3, source="kite_websocket")
        self.assertEqual(store.save_bars_with_outcomes(ws), {"inserted": 3, "upgraded": 0, "skipped": 0})
        hist = _bars("1m", 2, source="kite_historical")
        self.assertEqual(store.save_bars_with_outcomes(hist), {"inserted": 0, "upgraded": 2, "skipped": 0})
        self.assertEqual(store.save_bars_with_outcomes(ws[:1]), {"inserted": 0, "upgraded": 0, "skipped": 1})
        got = store.get_historical_bars("NIFTY", "1m", SESSION_START, SESSION_START + timedelta(minutes=3))
        self.assertEqual([b.source for b in got], ["kite_historical", "kite_historical", "kite_websocket"])
        store.save_bars(_bars("1m", 4, source="kite_websocket", start=SESSION_START + timedelta(minutes=3)))
        self.assertEqual(store.counts()["NIFTY:1m"], 5)
        self.assertEqual(store.evicted_bars, 2)

    def test_store_returns_only_completed_bars(self):
        store = TransientBarStore()
        store.save_bars(_bars("1m", 2) + _bars("1m", 1, complete=False, start=SESSION_START + timedelta(minutes=2)))
        self.assertEqual(len(store.completed_bars("NIFTY", "1m", limit=10)), 2)

    def test_live_candle_worker_writes_into_memory_not_postgres(self):
        store = TransientBarStore()
        worker = LiveCandlePersistenceWorker(connect=store.connect, repository_factory=store.repository_factory)
        worker._write_batch(_bars("1m", 4, source="kite_websocket"))
        self.assertEqual(store.counts(), {"NIFTY:1m": 4})
        self.assertEqual(store.get_instrument("NIFTY")["instrument_type"], "INDEX")

    def test_loopback_server_round_trip_and_read_only(self):
        store = TransientBarStore()
        store.save_bars(_bars("1m", 6))
        server = TransientBarsServer(store, port=0)
        server.start()
        self.addCleanup(server.stop)
        host, port = server.address
        url = f"http://{host}:{port}"
        bars = fetch_transient_bars(symbol="NIFTY", timeframe="1m", limit=4, base_url=url, auth_token=server.auth_token)
        self.assertEqual([b.close for b in bars], [b.close for b in _bars("1m", 6)[-4:]])
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("POST", "/bars", body=b"{}")
        self.assertEqual(conn.getresponse().status, 405)
        conn.close()

    def test_unreachable_collector_fails_fast_after_first_attempt(self):
        import socket
        import time

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        tok = "a" * 64
        with self.assertRaises(TransientBarsUnavailable):
            fetch_transient_bars(symbol="NIFTY", timeframe="1m", base_url=url, auth_token=tok)
        t0 = time.monotonic()
        with self.assertRaises(TransientBarsUnavailable) as ctx:
            fetch_transient_bars(symbol="NIFTY", timeframe="5m", base_url=url, auth_token=tok)
        self.assertLess(time.monotonic() - t0, 0.2)
        self.assertIn("recently unreachable", str(ctx.exception))

    def test_loopback_only(self):
        with self.assertRaises(ValueError):
            TransientBarsServer(TransientBarStore(), host="0.0.0.0", port=0)
        with self.assertRaises(ValueError):
            fetch_transient_bars(symbol="NIFTY", timeframe="1m", base_url="http://192.168.1.5:8766")

    def test_reader_uses_transient_source_and_never_postgres(self):
        now = SESSION_START + timedelta(minutes=10, seconds=30)
        res = read_ops_completed_bars(timeframe="1m", now=now,
                                      fetch_fn=lambda **kw: tuple(_bars("1m", 10, source="kite_websocket")))
        self.assertEqual(res.source, TRANSIENT_SOURCE_LABEL)
        self.assertEqual(res.bar_source, "kite_websocket")
        self.assertEqual(res.freshness, "FRESH")
        self.assertEqual(len(res.bars), 10)

        def _down(**_kw):
            raise TransientBarsUnavailable("refused")

        down = read_ops_completed_bars(timeframe="5m", now=now, fetch_fn=_down)
        self.assertEqual(down.source, "UNAVAILABLE")
        self.assertIn("in-memory store not reachable", down.error)

    def test_intelligence_runs_on_transient_bars(self):
        now = SESSION_START + timedelta(hours=5, seconds=30)
        r1 = read_ops_completed_bars(timeframe="1m", now=now, limit=60, fetch_fn=lambda **kw: tuple(
            _bars("1m", 60, start=now - timedelta(minutes=60, seconds=30))))
        r5 = read_ops_completed_bars(timeframe="5m", now=now, limit=60, fetch_fn=lambda **kw: tuple(
            _bars("5m", 60, start=now - timedelta(minutes=300, seconds=30))))
        rep = evaluate_live_nifty_intelligence(bars_1m_result=r1, bars_5m_result=r5, now=now,
                                               record_history=False)
        self.assertTrue(rep.source.startswith(TRANSIENT_SOURCE_LABEL))
        self.assertTrue(rep.available, rep.error or rep.rejection_reason)


class SharedEngineEndpointsStillWork(unittest.TestCase):
    class _StubApp:
        paths = None

        def snapshot(self):
            return {"app_state": "IDLE", "session_id": None}

        def get_risk_profile(self):
            return {}

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        token_file = Path(self._tmp.name) / "transient_bars.key"
        store = TransientBarStore()
        store.save_bars(_bars("1m", 8, source="kite_websocket"))
        self.bars_server = TransientBarsServer(store, port=0, token_file=token_file)
        self.bars_server.start()
        self.addCleanup(self.bars_server.stop)
        host, port = self.bars_server.address
        env = patch.dict(os.environ, {
            TRANSIENT_BARS_URL_ENV: f"http://{host}:{port}",
            TRANSIENT_BARS_TOKEN_FILE_ENV: str(token_file),
        })
        env.start()
        self.addCleanup(env.stop)
        self.shutdowns: list[int] = []
        self.engine = LivePaperAppServer(self._StubApp(), host="127.0.0.1", port=0,
                                         on_shutdown=lambda: self.shutdowns.append(1))
        self.engine.start()
        self.addCleanup(self.engine.stop)

    def _call(self, method: str, path: str):
        port = self.engine.bound_port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request(method, path, body=b"{}" if method == "POST" else None,
                         headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"})
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read() or b"{}")
        finally:
            conn.close()

    def test_health_bars_and_shutdown_endpoints(self):
        status, health = self._call("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "OK")
        self.assertFalse(health["real_execution_available"])
        self.assertFalse(health["order_mutation_enabled"])

        status, bars = self._call("GET", "/api/bars?timeframe=1m&limit=5")
        self.assertEqual(status, 200)
        self.assertEqual(bars["source"], TRANSIENT_SOURCE_LABEL)
        self.assertEqual(len(bars["bars"]), 5)

        status, intel = self._call("GET", "/api/intelligence")
        self.assertEqual(status, 200)
        self.assertNotIn("POSTGRES", str(intel.get("source")))

        status, body = self._call("POST", "/api/shutdown")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "SHUTTING_DOWN")


class SafetyControlsUnchanged(unittest.TestCase):
    def test_execution_and_auth_gates_remain_disabled(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        self.assertFalse(LIVE_BROKER_AUTH_ENABLED)
        self.assertFalse(live_broker_auth_enabled())
        self.assertFalse(broker_cancel_all_enabled())

    def test_no_real_execution_path_can_be_built(self):
        with self.assertRaises(RuntimeError):
            assert_not_real_broker_adapter("kite_order_adapter")
        with self.assertRaises(ExecutionDisabledError):
            OrderManagementSystem(store=None, broker=object(), admission=object(), rate_controller=object())

    def test_emergency_stop_still_halts_admissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctl = EmergencyStopController(Path(tmp) / "estop.sqlite")
            self.assertFalse(ctl.is_admission_blocked()[0])
            ctl.activate_stop(actor="OWNER", reason="m3 test", correlation_id="m3-1")
            self.assertTrue(ctl.is_admission_blocked()[0])
            with self.assertRaises(EmergencyStopError):
                ctl.assert_admissions_allowed()
            self.assertEqual(ctl.verify_integrity(), [])


if __name__ == "__main__":
    unittest.main()
