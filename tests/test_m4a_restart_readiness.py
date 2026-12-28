"""Milestone 4A: controlled-restart readiness (synthetic data only, loopback only, fakes for Kite).

Covers the collector's in-memory service, the engine's read path from port 8766, and the UI's
handling of live data, with no PostgreSQL, no DSN, no real collector and no Kite network access.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import socket
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from tests import isolation


def setUpModule() -> None:
    isolation.install()


import psycopg  # noqa: E402

from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED  # noqa: E402
from src.desk_ops import transient_records  # noqa: E402
from src.desk_ops.live_paper_app_server import LivePaperAppServer  # noqa: E402
from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence  # noqa: E402
from src.desk_ops.ops_bars_reader import read_ops_completed_bars  # noqa: E402
from src.desk_ops.trade_decision_engine import (  # noqa: E402
    DECISION_DATA_UNAVAILABLE,
    DECISION_REJECTED,
    evaluate_risk_constraints,
    evaluate_trade_decision,
)
from src.desktop_app.boundary import LocalDeskEngineBoundary  # noqa: E402
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled  # noqa: E402
from src.integrations.kite import collector_cli  # noqa: E402
from src.integrations.kite.errors import KiteAuthError  # noqa: E402
from src.market_data.data_policy import TRANSIENT_SOURCE_LABEL  # noqa: E402
from src.market_data.models import VOLUME_AVAILABLE, MarketBar  # noqa: E402
from src.market_data.transient_bars_server import (  # noqa: E402
    DEFAULT_HOST,
    DEFAULT_PORT,
    TRANSIENT_BARS_TOKEN_FILE_ENV,
    TRANSIENT_BARS_URL_ENV,
    TransientBarsServer,
    TransientBarsUnavailable,
    fetch_transient_bars,
    read_token_file,
    sign_request,
    transient_bars_url,
)
from src.market_data.transient_store import DEFAULT_MAX_BARS_PER_SERIES, TransientBarStore  # noqa: E402
from tests.test_collector_exit_status import _Calendar, _config, _FakeCollector, _FakePersistence  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
SESSION = datetime(2026, 12, 18, 9, 15, tzinfo=IST)


def _bars(timeframe: str, count: int, *, start: datetime = SESSION, source: str = "synthetic") -> list[MarketBar]:
    step = timedelta(minutes=5 if timeframe == "5m" else 1)
    return [
        MarketBar(symbol="NIFTY", exchange="NSE", timeframe=timeframe, timestamp=start + i * step,
                  open=str(1000 + i), high=str(1002 + i), low=str(999 + i), close=str(1001 + i),
                  volume=100, source=source, is_complete=True, volume_status=VOLUME_AVAILABLE)
        for i in range(count)
    ]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


class _Response:
    def __init__(self, payload: dict) -> None:
        self._data = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._data


class CollectorMemoryServiceTests(unittest.TestCase):
    def _run_collector(self, *, port: int, collector_cls, config_error=None):
        """Run collector_cli.main in-process with a fake collector; no Kite, no DB, no real ticker."""
        persistence = _FakePersistence()
        created: dict = {}

        def make_collector(*_a, **kw):
            c = collector_cls(persistence)
            created["collector"] = c
            created["worker_kwargs"] = kw
            return c

        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            status_log = Path(tmp) / "status.jsonl"
            token_file = Path(tmp) / "transient_bars.key"
            load_cfg = (patch.object(collector_cli, "load_kite_config", side_effect=config_error)
                        if config_error else patch.object(collector_cli, "load_kite_config", return_value=_config()))
            env = {k: v for k, v in os.environ.items() if k not in ("NIFTY_OPS_DSN", "DATABASE_URL")}
            env[TRANSIENT_BARS_TOKEN_FILE_ENV] = str(token_file)
            with load_cfg, \
                    patch.dict(os.environ, env, clear=True), \
                    patch.object(collector_cli, "load_runtime_calendar", return_value=_Calendar()), \
                    patch.object(collector_cli, "NiftyLiveCollector", side_effect=make_collector), \
                    patch.object(collector_cli, "LocalTokenStore", return_value=SimpleNamespace()), \
                    patch.object(collector_cli, "LiveCandlePersistenceWorker",
                                 side_effect=lambda **kw: created.setdefault("worker", kw) and persistence), \
                    patch.object(psycopg, "connect", side_effect=AssertionError("no PostgreSQL allowed")), \
                    contextlib.redirect_stdout(out):
                rc = collector_cli.main(["--max-runtime-seconds", "0", "--calendar-path", "unused",
                                         "--serve-bars-port", str(port), "--status-log-path", str(status_log)])
            log_text = status_log.read_text(encoding="utf-8") if status_log.exists() else ""
        return rc, out.getvalue(), log_text, created

    @staticmethod
    def _session_bars(timeframe: str, days: list[int]) -> list[MarketBar]:
        per_day = 375 if timeframe == "1m" else 75
        out: list[MarketBar] = []
        for day in days:
            out += _bars(timeframe, per_day, start=datetime(2026, 12, day, 9, 15, tzinfo=IST))
        return out

    def test_store_limits_are_2000_one_minute_and_500_five_minute_bars(self):
        self.assertEqual(DEFAULT_MAX_BARS_PER_SERIES, {"1m": 2000, "5m": 500})
        store = TransientBarStore()
        days = [7, 8, 9, 10, 11, 14, 15]  # 7 weekdays: 2625 one-minute and 525 five-minute bars
        for day in days:
            store.save_bars(self._session_bars("1m", [day]))
            store.save_bars(self._session_bars("5m", [day]))
        self.assertEqual(store.counts(), {"NIFTY:1m": 2000, "NIFTY:5m": 500})
        self.assertEqual(store.evicted_bars, 625 + 25)
        newest = store.completed_bars("NIFTY", "1m", limit=1)[-1]
        self.assertEqual(newest.timestamp, datetime(2026, 12, 15, 15, 29, tzinfo=IST))

    def test_service_defaults_to_read_only_loopback_8766(self):
        self.assertEqual((DEFAULT_HOST, DEFAULT_PORT), ("127.0.0.1", 8766))
        self.assertEqual(transient_bars_url({}), "http://127.0.0.1:8766")
        self.assertEqual(collector_cli.DEFAULT_SERVE_BARS_PORT, 8766)
        for host in ("0.0.0.0", "192.168.1.10", "::"):
            with self.assertRaises(ValueError):
                TransientBarsServer(TransientBarStore(), host=host, port=0)
        with self.assertRaises(ValueError):
            transient_bars_url({TRANSIENT_BARS_URL_ENV: "http://10.0.0.5:8766"})

    def test_running_collector_serves_bars_and_price_free_health_then_stops_serving(self):
        port = _free_port()
        probe: dict = {}

        class _ProbingCollector(_FakeCollector):
            def status_summary(self):
                s = super().status_summary()
                s.update(latest_price="24321.55", connected=True, last_tick_at=SESSION.isoformat())
                return s

            def start(self, *, threaded_ticker=True):
                base = f"http://127.0.0.1:{port}"
                tok = read_token_file()
                hreq = urllib.request.Request(f"{base}/health", headers=sign_request("GET", "/health", tok))
                with urllib.request.urlopen(hreq, timeout=3) as r:
                    probe["health"] = r.read().decode("utf-8")
                    probe["cache"] = r.headers.get("Cache-Control")
                probe["bars"] = fetch_transient_bars(symbol="NIFTY", timeframe="1m", base_url=base, auth_token=tok)
                req = urllib.request.Request(f"{base}/bars", data=b"{}", method="POST")
                try:
                    urllib.request.urlopen(req, timeout=3)
                except urllib.error.HTTPError as exc:
                    probe["post_status"] = exc.code
                self._stop_flag.set()

        rc, out, log_text, created = self._run_collector(port=port, collector_cls=_ProbingCollector)
        self.assertEqual(rc, collector_cli.EXIT_OK, out)
        self.assertNotIn("24321.55", probe["health"])
        self.assertIn("last_tick_at", probe["health"])
        self.assertEqual(probe["cache"], "no-store")
        self.assertEqual(probe["bars"], ())
        self.assertEqual(probe["post_status"], 405)
        self.assertFalse(_port_open(port), "the bars server must stop with the collector")
        self.assertNotIn("24321.55", out)
        self.assertNotIn("24321.55", log_text)
        self.assertNotIn("latest_price", log_text)
        self.assertIn("final_status", log_text)
        connect = created["worker"]["connect"]
        self.assertIsInstance(connect.__self__, TransientBarStore)

    def test_expired_session_at_runtime_exits_cleanly_and_stops_serving(self):
        port = _free_port()

        class _ExpiredCollector(_FakeCollector):
            def __init__(self, persistence):
                super().__init__(persistence, auth_error=True)

        rc, out, log_text, _ = self._run_collector(port=port, collector_cls=_ExpiredCollector)
        self.assertEqual(rc, collector_cli.EXIT_STARTUP_OR_AUTH_FAILED)
        self.assertIn("auth_session_error", log_text)
        self.assertFalse(_port_open(port))

    def test_missing_credentials_at_startup_never_opens_the_port(self):
        port = _free_port()
        rc, out, _, created = self._run_collector(port=port, collector_cls=_FakeCollector,
                                                  config_error=KiteAuthError("no stored session"))
        self.assertEqual(rc, collector_cli.EXIT_STARTUP_OR_AUTH_FAILED)
        self.assertIn("Startup failed", out)
        self.assertNotIn("collector", created)
        self.assertFalse(_port_open(port))

    def test_persist_flag_cannot_be_enabled(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(collector_cli.main(["--persist"]), collector_cli.EXIT_STARTUP_OR_AUTH_FAILED)
        self.assertIn(collector_cli.PERSIST_REFUSED_MESSAGE, out.getvalue())


class EngineReadPathTests(unittest.TestCase):
    def setUp(self) -> None:
        transient_records.clear_all()

    def test_engine_reads_from_8766_by_default(self):
        seen = {}

        def opener(url, timeout):
            seen["url"] = url
            return _Response({"bars": []})

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(TRANSIENT_BARS_URL_ENV, None)
            fetch_transient_bars(symbol="NIFTY", timeframe="1m", opener=opener)
        self.assertTrue(seen["url"].startswith("http://127.0.0.1:8766/bars?"))

    def test_fresh_and_stale_freshness(self):
        bars = tuple(_bars("1m", 5))
        last_done = SESSION + timedelta(minutes=5)
        fresh = read_ops_completed_bars(timeframe="1m", now=last_done + timedelta(seconds=60), fetch_fn=lambda **k: bars)
        stale = read_ops_completed_bars(timeframe="1m", now=last_done + timedelta(seconds=121), fetch_fn=lambda **k: bars)
        self.assertEqual((fresh.freshness, stale.freshness), ("FRESH", "STALE"))
        bars5 = tuple(_bars("5m", 5))
        done5 = SESSION + timedelta(minutes=25)
        self.assertEqual(read_ops_completed_bars(timeframe="5m", now=done5 + timedelta(seconds=421),
                                                 fetch_fn=lambda **k: bars5).freshness, "STALE")

    def test_stale_live_data_is_rejected_by_the_decision_engine(self):
        now = SESSION + timedelta(hours=6)
        r1 = read_ops_completed_bars(timeframe="1m", now=now, limit=60, fetch_fn=lambda **k: tuple(_bars("1m", 60)))
        r5 = read_ops_completed_bars(timeframe="5m", now=now, limit=60, fetch_fn=lambda **k: tuple(_bars("5m", 60)))
        self.assertEqual((r1.freshness, r5.freshness), ("STALE", "STALE"))
        rep = evaluate_live_nifty_intelligence(bars_1m_result=r1, bars_5m_result=r5, now=now, record_history=False)
        dec = evaluate_trade_decision(rep, risk=evaluate_risk_constraints(desk_config=None))
        self.assertIn(dec.final_decision, (DECISION_REJECTED, DECISION_DATA_UNAVAILABLE))
        self.assertFalse(dec.executable_options_ready)

    def test_invalid_and_malformed_bars_are_rejected(self):
        good = {"t": SESSION.isoformat(), "o": "100", "h": "102", "l": "99", "c": "101", "v": 1,
                "src": "kite_websocket", "complete": True, "vs": "AVAILABLE", "x": "NSE"}
        cases = {
            "high_below_low": dict(good, h="98"),
            "missing_close": {k: v for k, v in good.items() if k != "c"},
            "non_numeric": dict(good, o="abc"),
            "naive_time": dict(good, t="2026-12-18T09:15:00"),
        }
        for name, row in cases.items():
            with self.subTest(name):
                with self.assertRaises(TransientBarsUnavailable):
                    fetch_transient_bars(symbol="NIFTY", timeframe="1m", opener=lambda u, timeout, r=row: _Response({"bars": [r]}))
                def fetch(r=row, **_kw):
                    return fetch_transient_bars(symbol="NIFTY", timeframe="1m",
                                                opener=lambda u, timeout: _Response({"bars": [r]}))

                res = read_ops_completed_bars(timeframe="1m", now=SESSION, fetch_fn=fetch)
                self.assertEqual(res.source, "UNAVAILABLE")
                self.assertEqual(res.bars, ())
        dup = [good, dict(good)]
        with self.assertRaises(TransientBarsUnavailable):
            fetch_transient_bars(symbol="NIFTY", timeframe="1m", opener=lambda u, timeout: _Response({"bars": dup}))

    def test_unavailable_collector_is_safe_and_never_falls_back_to_postgres(self):
        url = f"http://127.0.0.1:{_free_port()}"
        env = {TRANSIENT_BARS_URL_ENV: url, "NIFTY_OPS_DSN": "dbname=nifty_market_ops host=127.0.0.1"}
        with patch.dict(os.environ, env), \
                patch.object(psycopg, "connect", side_effect=AssertionError("no PostgreSQL fallback allowed")):
            r1 = read_ops_completed_bars(timeframe="1m", now=SESSION)
            r5 = read_ops_completed_bars(timeframe="5m", now=SESSION)
            rep = evaluate_live_nifty_intelligence(now=SESSION, record_history=False)
        for res in (r1, r5):
            self.assertEqual((res.source, res.freshness, res.bars), ("UNAVAILABLE", "UNAVAILABLE", ()))
            self.assertIn("collector in-memory store not reachable", res.error)
        self.assertFalse(rep.available)
        dec = evaluate_trade_decision(rep, risk=evaluate_risk_constraints(desk_config=None))
        self.assertEqual(dec.final_decision, DECISION_DATA_UNAVAILABLE)

    def test_engine_and_remote_ui_read_live_bars_from_the_memory_service(self):
        store = TransientBarStore()
        store.save_bars(_bars("1m", 6, start=SESSION, source="kite_websocket"))

        class _App:
            paths = None

            def snapshot(self):
                return {"app_state": "IDLE"}

            def get_risk_profile(self):
                return {}

        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as key_dir:
            token_file = Path(key_dir) / "transient_bars.key"
            bars_srv = TransientBarsServer(store, port=0, token_file=token_file)
            bars_srv.start()
            self.addCleanup(bars_srv.stop)
            host, port = bars_srv.address
            env = {
                TRANSIENT_BARS_URL_ENV: f"http://{host}:{port}",
                TRANSIENT_BARS_TOKEN_FILE_ENV: str(token_file),
            }
            with patch.dict(os.environ, env):
                engine = LivePaperAppServer(_App(), host="127.0.0.1", port=0)
                url = engine.start()
                self.addCleanup(engine.stop)
                local = LocalDeskEngineBoundary(project_root=Path(tmp), journal_path=Path(tmp) / "j.sqlite")
                remote = RemoteDeskEngineBoundary(url, local_boundary=local, timeout_seconds=5)
                snap = remote.read_completed_bars("1m", limit=5)
                self.assertEqual(snap.source, TRANSIENT_SOURCE_LABEL)
                self.assertEqual(len(snap.bars), 5)
            self.assertEqual(list(Path(tmp).iterdir()), [], "no SQLite or other file may be written")

    def test_remote_ui_reports_unavailable_when_the_engine_is_down(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = LocalDeskEngineBoundary(project_root=Path(tmp), journal_path=Path(tmp) / "j.sqlite")
            remote = RemoteDeskEngineBoundary(f"http://127.0.0.1:{_free_port()}", local_boundary=local,
                                              timeout_seconds=1)
            snap = remote.read_completed_bars("1m", limit=5)
        self.assertEqual(snap.freshness, "UNAVAILABLE")
        self.assertEqual(snap.bars, ())
        self.assertTrue(snap.error)


class UiDoesNotReadPersistedKitePricesTests(unittest.TestCase):
    def test_dashboard_never_surfaces_price_from_old_status_log(self):
        now = datetime(2026, 12, 22, 11, 59, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / "logs" / "nifty_collector_status.jsonl"
            log.parent.mkdir(parents=True)
            log.write_text(json.dumps({"event": "status", "status": {
                "symbol": "NIFTY", "connected": True, "latest_price": "26123.45",
                "last_tick_at": (now - timedelta(seconds=2)).isoformat()}}) + "\n", encoding="utf-8")
            snap = LocalDeskEngineBoundary(project_root=root, now_fn=lambda: now).read_dashboard()
        self.assertEqual(snap.nifty_spot, "NOT AVAILABLE")
        self.assertNotIn("26123.45", repr(snap))

    def test_ui_uses_in_memory_live_intelligence_store(self):
        source = (Path(__file__).resolve().parents[1] / "src" / "qorvex_ui" / "main_window.py").read_text(encoding="utf-8")
        self.assertIn("store_path=TRANSIENT_STORE_PATH", source)
        self.assertNotIn("LIVE_STORE_RELATIVE", source)


class SafetyGatesUnchangedTests(unittest.TestCase):
    def test_all_activation_gates_remain_disabled(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        self.assertFalse(LIVE_BROKER_AUTH_ENABLED)
        self.assertFalse(broker_cancel_all_enabled())


if __name__ == "__main__":
    unittest.main()
