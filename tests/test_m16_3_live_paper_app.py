"""M16.3 isolated tests: local PAPER application (mocked factories only).

Evidence class: mocked adapters + temp SQLite + stdlib HTTP. NOT live-market proof.
No Kite WebSocket, no secret loaders, no production Postgres, no broker orders.
"""

from __future__ import annotations

import gc
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.desk_ops.config import paper_live_data_config
from src.desk_ops.continuous import pause_signal_path, stop_signal_path
from src.market_data.data_policy import KITE_PAPER_PROHIBITED
from src.desk_ops.live_paper_app import (
    APP_PAUSED,
    APP_REFUSED,
    APP_RUNNING,
    APP_STOPPED,
    LivePaperAppError,
    LivePaperApplication,
    LivePaperAppPaths,
)
from src.desk_ops.live_paper_app_server import LivePaperAppServer
from src.desk_ops.live_paper_provider import mocked_ready_factories
from src.desk_ops.live_paper_runtime import BufferedUnderlyingFeed
from src.desk_ops.owner_inputs import (
    OwnerInputError,
    load_completed_bars_json,
    load_desk_config_json,
    load_manual_stop_json,
)
from src.integrations.kite.nfo_instruments import resolve_index_instrument, validate_master_rows
from src.integrations.kite.option_selection import (
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_live_feed import OptionsLiveFeed
from src.market_data.models import VOLUME_AVAILABLE, MarketBar
from src.options_paper.service import ManualStop, TargetInput
from tests.test_desk_ops import (
    BULL_CLOSES,
    CollectorFile,
    ReconSource,
    _bars,
    collector_status,
)
from tests.test_options_engine import NOW

_FOLDERS: list[tempfile.TemporaryDirectory] = []


def _tmpdir() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="m16_3_app_", ignore_cleanup_errors=True)
    _FOLDERS.append(folder)
    return Path(folder.name)


def _nse_rows():
    return [
        {
            "tradingsymbol": "NIFTY 50",
            "segment": "INDICES",
            "exchange": "NSE",
            "instrument_token": 256265,
        }
    ]


def _option_row(token, symbol, opt, strike, expiry="2030-01-09"):
    return {
        "instrument_token": token,
        "tradingsymbol": symbol,
        "name": "NIFTY",
        "instrument_type": opt,
        "exchange": "NFO",
        "segment": "NFO-OPT",
        "expiry": expiry,
        "strike": strike,
        "lot_size": 65,
        "tick_size": "0.05",
    }


def _nfo_rows(atm=22100):
    rows = []
    token = 100000
    for step in range(-12, 13):
        strike = atm + step * 50
        for opt in ("CE", "PE"):
            token += 1
            rows.append(_option_row(token, f"NIFTY30JAN{strike}{opt}", opt, strike))
    return rows


def _depth(bid, ask):
    return {
        "buy": [{"price": bid, "quantity": 100, "orders": 1}] * 5,
        "sell": [{"price": ask, "quantity": 100, "orders": 1}] * 5,
    }


def _option_packet(token, bid, ask, last, at):
    return {
        "instrument_token": token,
        "last_price": last,
        "exchange_timestamp": at,
        "mode": "full",
        "oi": 1200,
        "volume_traded": 5000,
        "depth": _depth(bid, ask),
    }


def _index_packet(token, last, at):
    return {
        "instrument_token": token,
        "last_price": last,
        "exchange_timestamp": at,
        "mode": "full",
        "tradable": False,
    }


class FakeTicker:
    MODE_FULL = "full"

    def subscribe(self, tokens):
        self.subscribed = list(tokens)

    def set_mode(self, mode, tokens):
        self.mode = (mode, list(tokens))

    def place_order(self, *a, **k):
        raise AssertionError("place_order must never be called")

    def connect(self, *a, **k):
        raise AssertionError("connect must not be called in M16.3 offline tests")


def _live_feed():
    master = validate_master_rows(_nfo_rows())
    index = resolve_index_instrument(_nse_rows())
    expiry = resolve_expiry(master.contracts, date(2030, 1, 4))
    interval = derive_strike_interval(master.contracts, expiry)
    config = SelectionConfig(max_quote_age_seconds=10)
    selection = select_window(
        master.contracts,
        expiry=expiry,
        anchor=Decimal("22180"),
        interval=interval,
        config=config,
    )
    return OptionsLiveFeed(
        index=index,
        contracts=master.contracts,
        selection=selection,
        config=config,
    )


def _ingest_full(feed: OptionsLiveFeed, at=NOW):
    feed.restore_subscriptions(FakeTicker())
    packets = [_index_packet(256265, 22180, at)]
    for contract in feed.selection.selected:
        base = 50 if contract.option_type == "CE" else 40
        packets.append(
            _option_packet(
                contract.instrument_token,
                f"{base}.00",
                f"{base}.10",
                base + 0.05,
                at,
            )
        )
    feed.ingest_packets(packets, received_at=at)


def _underlying():
    feed = BufferedUnderlyingFeed(max_age_seconds=120)
    feed.push_completed_bars(_bars(BULL_CLOSES, end=NOW))
    return feed


def _stop_for(feed: OptionsLiveFeed):
    ce = min(
        (c for c in feed.selection.selected if c.option_type == "CE"),
        key=lambda c: abs(c.strike - Decimal("22180")),
    )
    return ManualStop(Decimal("45"), "OWNER_TEST", NOW, ce.tradingsymbol), ce


def _collector():
    c = CollectorFile()
    c.append("status", collector_status(), NOW)
    return c


def _ready_app(**overrides) -> LivePaperApplication:
    live = overrides.pop("live_feed", None)
    if live is None:
        live = _live_feed()
        _ingest_full(live)
    stop = overrides.pop("stop", None)
    if stop is None:
        stop, _ = _stop_for(live)
    root = _tmpdir()
    journal = root / "paper.sqlite"
    factories = mocked_ready_factories(
        live_feed=live,
        underlying=overrides.pop("underlying", _underlying()),
        collector=overrides.pop("collector", _collector()),
        reconciliation=overrides.pop("reconciliation", ReconSource()),
        stop=stop,
        config=paper_live_data_config(),
        ticker=FakeTicker(),
    )
    app = LivePaperApplication(
        paths=LivePaperAppPaths(journal=journal),
        factories=factories,
        clock_start=NOW,
        session_end=NOW + timedelta(seconds=30),
        confirm_live_market_data_paper=True,
        connect_on_start=False,
        sleeper=lambda _d: time.sleep(0.01),
    )
    for key, value in overrides.items():
        setattr(app, key, value)
    return app


def _unload():
    for name in list(sys.modules):
        if name.startswith("src.integrations.kite") or name in {
            "src.desk_ops.live_paper_app",
            "src.desk_ops.live_paper_app_server",
            "src.desk_ops.live_paper_provider",
            "src.desk_ops.live_paper_harness",
            "src.desk_ops.live_paper_runtime",
            "src.desk_ops.owner_inputs",
        }:
            del sys.modules[name]


KITE_PAPER_RETIRED = (
    "M3 data compliance: LivePaperApplication.start() refuses Kite live data in PAPER; "
    "refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation"
)


class M163LivePaperAppTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()
        _unload()

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_01_startup_and_shutdown(self):
        app = _ready_app()
        snap = app.start()
        self.assertEqual(snap["app_state"], APP_RUNNING)
        self.assertEqual(snap["execution_mode"], "PAPER")
        self.assertEqual(snap["orders_placed"], 0)
        self.assertEqual(snap["controller_state"], "RUNNING")
        stopped = app.stop()
        self.assertEqual(stopped["app_state"], APP_STOPPED)
        self.assertFalse(stop_signal_path(app.paths.journal).exists())

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_02_runtime_ownership(self):
        app = _ready_app()
        app.start()
        self.assertIsNotNone(app._harness)
        self.assertTrue(app._harness.ownership_established)
        app.stop()
        self.assertIsNone(app._harness)

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_03_start_pause_resume_stop(self):
        app = _ready_app()
        app.start()
        paused = app.pause()
        self.assertEqual(paused["app_state"], APP_PAUSED)
        self.assertTrue(pause_signal_path(app.paths.journal).exists())
        self.assertFalse(paused["admits_allowed"])
        resumed = app.resume()
        # Healthy feed → may return to RUNNING
        self.assertIn(resumed["app_state"], (APP_RUNNING, APP_PAUSED))
        app.stop()
        self.assertEqual(app.app_state, APP_STOPPED)

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_04_duplicate_start_prevention(self):
        app = _ready_app()
        app.start()
        with self.assertRaises(LivePaperAppError) as ctx:
            app.start()
        self.assertIn("duplicate_start", str(ctx.exception))
        app.stop()

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_05_ui_refresh_and_reconnection(self):
        app = _ready_app()
        server = LivePaperAppServer(app, host="127.0.0.1", port=0)
        # ThreadingHTTPServer with port 0 — bind then read port
        from http.server import ThreadingHTTPServer

        handler = __import__(
            "src.desk_ops.live_paper_app_server", fromlist=["make_handler"]
        ).make_handler(app)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/snapshot", timeout=2) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(payload["app_state"], "IDLE")
            self.assertEqual(payload["orders_placed"], 0)
            app.start()
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/snapshot", timeout=2) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(payload["app_state"], APP_RUNNING)
            self.assertIn("dashboard", payload)
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/control/pause", method="POST"
            )
            with urllib.request.urlopen(req, timeout=2) as resp:
                paused = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(paused["app_state"], APP_PAUSED)
            # Re-fetch after pause (UI reconnection)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/snapshot", timeout=2) as resp:
                again = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(again["app_state"], APP_PAUSED)
            app.stop()
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_06_ui_failure_behaviour(self):
        app = _ready_app()
        snap = app.snapshot()
        self.assertEqual(snap["app_state"], "IDLE")
        self.assertIsNone(snap["controller_state"])
        # Control without start
        with self.assertRaises(LivePaperAppError):
            app.pause()

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_07_feed_health_transitions_block_admissions(self):
        live = _live_feed()
        _ingest_full(live)
        stop, _ = _stop_for(live)
        app = _ready_app(live_feed=live, stop=stop)
        app.start()
        live.mark_disconnected(reason="test_disconnect")
        snap = app.snapshot()
        # Runtime may still be RUNNING controller while admits require TRADING + gate
        self.assertFalse(snap["admits_allowed"] or False)
        om = snap.get("options_market")
        if om is not None:
            self.assertFalse(om.get("allowed", True))
        app.stop()

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_08_stale_data_blocks_admissions_ready(self):
        live = _live_feed()
        _ingest_full(live, at=NOW - timedelta(minutes=30))
        stop, _ = _stop_for(live)
        app = _ready_app(live_feed=live, stop=stop)
        # Soft preflight allows start; admissions should not be ready for TRADING
        snap = app.start()
        self.assertEqual(snap["app_state"], APP_RUNNING)
        life = snap.get("lifecycle") or {}
        if life.get("options_market_allowed") is not None:
            self.assertFalse(life["options_market_allowed"])
        app.stop()

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_09_paused_keeps_monitoring_without_admits(self):
        app = _ready_app()
        app.start()
        app.pause()
        snap = app.snapshot()
        self.assertEqual(snap["app_state"], APP_PAUSED)
        self.assertFalse(snap["admits_allowed"])
        # Controller may be PAUSED or transiently DEGRADED from feed wait; admits stay blocked.
        self.assertIn(snap["controller_state"], ("PAUSED", "DEGRADED"))
        app.stop()

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_10_open_positions_preserved_on_stop(self):
        app = _ready_app()
        app.start()
        # No forced exit on stop
        before = app.snapshot().get("open_position")
        app.stop()
        # Journal file remains; open may be none if never admitted — assert no fabricated exit activity
        kinds = [a["kind"] for a in app.snapshot()["activity"]]
        self.assertIn("shutdown", kinds)
        self.assertNotIn("fabricated_exit", kinds)
        _ = before

    def test_11_production_dependency_composition_from_json(self):
        root = _tmpdir()
        cfg = paper_live_data_config()
        config_path = root / "desk_config.json"
        config_path.write_text(
            json.dumps(
                {
                    "owner_approved": True,
                    "environment": "PAPER_LIVE_DATA",
                    "stop_freshness_seconds": cfg.stop_freshness_seconds,
                    "max_underlying_age_seconds": cfg.max_underlying_age_seconds,
                    "max_quote_age_seconds": cfg.max_quote_age_seconds,
                    "max_collector_evidence_age_seconds": cfg.max_collector_evidence_age_seconds,
                    "risk_settings": {
                        "per_trade_risk": str(cfg.risk_settings.per_trade_risk),
                        "daily_loss_ceiling": str(cfg.risk_settings.daily_loss_ceiling),
                        "max_trades_per_day": cfg.risk_settings.max_trades_per_day,
                        "max_open_positions": cfg.risk_settings.max_open_positions,
                        "max_exposure": str(cfg.risk_settings.max_exposure),
                        "max_spread_pct": str(cfg.risk_settings.max_spread_pct),
                        "min_volume": cfg.risk_settings.min_volume,
                        "max_quote_age_seconds": cfg.risk_settings.max_quote_age_seconds,
                        "max_metadata_age_days": cfg.risk_settings.max_metadata_age_days,
                    },
                    "risk_bounds": {
                        "per_trade_risk": [str(x) for x in cfg.risk_bounds.per_trade_risk],
                        "daily_loss_ceiling": [str(x) for x in cfg.risk_bounds.daily_loss_ceiling],
                        "max_trades_per_day": list(cfg.risk_bounds.max_trades_per_day),
                        "max_open_positions": list(cfg.risk_bounds.max_open_positions),
                        "max_exposure": [str(x) for x in cfg.risk_bounds.max_exposure],
                        "max_spread_pct": [str(x) for x in cfg.risk_bounds.max_spread_pct],
                        "min_volume": list(cfg.risk_bounds.min_volume),
                        "max_quote_age_seconds": list(cfg.risk_bounds.max_quote_age_seconds),
                        "max_metadata_age_days": list(cfg.risk_bounds.max_metadata_age_days),
                    },
                    "cost_per_lot": {
                        "transaction_costs": str(cfg.cost_per_lot.transaction_costs),
                        "slippage": str(cfg.cost_per_lot.slippage),
                    },
                }
            ),
            encoding="utf-8",
        )
        loaded = load_desk_config_json(config_path)
        self.assertEqual(loaded.environment, "PAPER_LIVE_DATA")

        bars = []
        for i, close in enumerate(BULL_CLOSES):
            opened = NOW - timedelta(minutes=5 * (len(BULL_CLOSES) - i))
            bars.append(
                {
                    "symbol": "NIFTY 50",
                    "exchange": "NSE",
                    "timeframe": "5m",
                    "timestamp": opened.isoformat(),
                    "open": str(close),
                    "high": str(Decimal(close) + 1),
                    "low": str(Decimal(close) - 1),
                    "close": str(close),
                    "volume": 1000,
                    "source": "kite_historical",
                    "is_complete": True,
                    "volume_status": VOLUME_AVAILABLE,
                }
            )
        bars_path = root / "bars.json"
        bars_path.write_text(json.dumps({"bars": bars}), encoding="utf-8")
        loaded_bars = load_completed_bars_json(bars_path, now=NOW)
        self.assertTrue(all(b.source == "kite_historical" for b in loaded_bars))

        stop_path = root / "stop.json"
        stop_path.write_text(
            json.dumps(
                {
                    "stop_premium": "45",
                    "source": "OWNER",
                    "set_at": NOW.isoformat(),
                    "contract_symbol": "NIFTY30JAN22100CE",
                }
            ),
            encoding="utf-8",
        )
        stop = load_manual_stop_json(stop_path, now=NOW)
        self.assertEqual(stop.contract_symbol, "NIFTY30JAN22100CE")

        # Synthetic bars refused
        bad = root / "bad_bars.json"
        bad.write_text(
            json.dumps(
                {
                    "bars": [
                        {
                            "symbol": "NIFTY 50",
                            "exchange": "NSE",
                            "timeframe": "5m",
                            "timestamp": NOW.isoformat(),
                            "open": "1",
                            "high": "1",
                            "low": "1",
                            "close": "1",
                            "volume": 1,
                            "source": "synthetic",
                            "is_complete": True,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaises(OwnerInputError) as ctx:
            load_completed_bars_json(bad)
        self.assertIn("synthetic", str(ctx.exception).lower())

    def test_12_missing_configuration_and_dependency_handling(self):
        root = _tmpdir()
        app = LivePaperApplication(
            paths=LivePaperAppPaths(journal=root / "paper.sqlite"),
            factories=None,
            confirm_live_market_data_paper=True,
            clock_start=NOW,
        )
        gaps = app.prerequisite_gaps()
        self.assertIn("desk_config_json", gaps)
        with self.assertRaises(LivePaperAppError) as ctx:
            app.start()
        self.assertEqual(str(ctx.exception), KITE_PAPER_PROHIBITED)
        self.assertEqual(app.app_state, APP_REFUSED)

    def test_13_no_synthetic_fallback_and_confirm_required(self):
        app = _ready_app(confirm_live_market_data_paper=False)
        with self.assertRaises(LivePaperAppError) as ctx:
            app.start()
        self.assertEqual(str(ctx.exception), KITE_PAPER_PROHIBITED)

        app2 = _ready_app(connect_on_start=True)
        with self.assertRaises(LivePaperAppError) as ctx2:
            app2.start()
        self.assertEqual(str(ctx2.exception), KITE_PAPER_PROHIBITED)

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_14_no_broker_order_path(self):
        live = _live_feed()
        ticker = FakeTicker()
        live.restore_subscriptions(ticker)
        _ingest_full(live)
        stop, _ = _stop_for(live)
        app = _ready_app(live_feed=live, stop=stop)
        app.start()
        time.sleep(0.05)
        snap = app.snapshot()
        self.assertEqual(snap["orders_placed"], 0)
        self.assertEqual(snap["broker_execution"], "disabled")
        app.stop()

    @unittest.skip(KITE_PAPER_RETIRED)
    def test_15_resume_blocked_when_options_unhealthy(self):
        live = _live_feed()
        _ingest_full(live)
        stop, _ = _stop_for(live)
        app = _ready_app(live_feed=live, stop=stop)
        app.start()
        app.pause()
        live.mark_disconnected(reason="down")
        snap = app.resume()
        self.assertEqual(snap["app_state"], APP_PAUSED)
        self.assertIn("resume_blocked", snap["reason"] or "")
        app.stop()


if __name__ == "__main__":
    unittest.main()
