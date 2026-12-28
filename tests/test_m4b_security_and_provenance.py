"""Milestone 4B: port 8766 security, recorded_quotes provenance, persistence prevention & risk gates."""

from __future__ import annotations

import http.client
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED  # noqa: E402
from src.desk_ops.live_paper_app_server import LivePaperAppServer  # noqa: E402
from src.desk_ops.ops_bars_reader import read_ops_completed_bars  # noqa: E402
from src.desk_ops.recorded_quotes import (  # noqa: E402
    ORIGIN_RECORDED,
    ORIGIN_SCHEMA_TEST,
    RECORDED_QUOTE_FIXTURE,
    RecordedQuoteSource,
)
from src.execution.gates import (  # noqa: E402
    REAL_EXECUTION_AVAILABLE,
    broker_cancel_all_enabled,
    order_mutation_enabled,
)
from src.integrations.kite import s0_probe  # noqa: E402
from src.market_data.data_policy import (  # noqa: E402
    KiteDataPolicyViolation,
    PERSISTENT_KITE_STORAGE_ENABLED,
    TRANSIENT_SOURCE_LABEL,
)
from src.market_data.models import VOLUME_AVAILABLE, MarketBar  # noqa: E402
from src.market_data.session import IST  # noqa: E402
from src.market_data.transient_bars_server import (  # noqa: E402
    HEADER_NONCE,
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    MAX_CLOCK_SKEW_SECONDS,
    TRANSIENT_BARS_TOKEN_FILE_ENV,
    TRANSIENT_BARS_URL_ENV,
    TransientBarsServer,
    TransientBarsUnavailable,
    fetch_transient_bars,
    sign_request,
)
from src.market_data.transient_store import TransientBarStore  # noqa: E402

SESSION = datetime(2026, 12, 14, 10, 0, tzinfo=IST)


def _bars(n: int = 4) -> list[MarketBar]:
    return [
        MarketBar(
            symbol="NIFTY", exchange="NSE", timeframe="1m",
            timestamp=SESSION + timedelta(minutes=i),
            open=Decimal("24100"), high=Decimal("24110"),
            low=Decimal("24095"), close=Decimal("24105"),
            volume=1000, source="kite_websocket",
            is_complete=True, volume_status=VOLUME_AVAILABLE,
        )
        for i in range(n)
    ]


class Port8766SecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.token_file = Path(self._tmp.name) / "transient_bars.key"
        self.store = TransientBarStore()
        self.store.save_bars(_bars(5))
        self.server = TransientBarsServer(self.store, port=0, token_file=self.token_file)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.host, self.port = self.server.address
        self.url = f"http://{self.host}:{self.port}"

    def _raw(self, method: str, path: str, *, headers: dict[str, str] | None = None, body: bytes | None = None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read().decode("utf-8")
            return resp.status, json.loads(data) if data else {}
        finally:
            conn.close()

    def test_localhost_only_binding_and_client_restriction(self):
        self.assertEqual(self.host, "127.0.0.1")
        for bad in ("0.0.0.0", "192.168.1.5", "::", "example.com"):
            with self.assertRaises(ValueError):
                TransientBarsServer(self.store, host=bad, port=0)
            with self.assertRaises(ValueError):
                fetch_transient_bars(symbol="NIFTY", timeframe="1m", base_url=f"http://{bad}:8766",
                                     auth_token=self.server.auth_token)

    def test_unauthenticated_and_wrong_token_requests_rejected(self):
        for path in ("/health", "/bars?symbol=NIFTY&timeframe=1m&limit=2"):
            status, body = self._raw("GET", path)
            self.assertEqual(status, 401)
            self.assertEqual(body.get("error"), "unauthorized")
            bad_headers = sign_request("GET", path, "0" * 64)
            status2, _ = self._raw("GET", path, headers=bad_headers)
            self.assertEqual(status2, 401)

    def test_expired_timestamp_and_replayed_nonce_rejected(self):
        path = "/bars?symbol=NIFTY&timeframe=1m&limit=2"
        stale = sign_request("GET", path, self.server.auth_token, now=time.time() - MAX_CLOCK_SKEW_SECONDS - 10)
        status, body = self._raw("GET", path, headers=stale)
        self.assertEqual(status, 401)
        self.assertEqual(body.get("error"), "timestamp_out_of_range")

        future = sign_request("GET", path, self.server.auth_token, now=time.time() + MAX_CLOCK_SKEW_SECONDS + 10)
        status_f, body_f = self._raw("GET", path, headers=future)
        self.assertEqual(status_f, 401)
        self.assertEqual(body_f.get("error"), "timestamp_out_of_range")

        fresh = sign_request("GET", path, self.server.auth_token)
        s1, _ = self._raw("GET", path, headers=fresh)
        self.assertEqual(s1, 200)
        s2, body2 = self._raw("GET", path, headers=fresh)
        self.assertEqual(s2, 401)
        self.assertEqual(body2.get("error"), "replay_detected")

    def test_methods_payloads_and_query_validation(self):
        for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
            status, _ = self._raw(method, "/bars", body=b"{}" if method in ("POST", "PUT", "PATCH") else None)
            self.assertEqual(status, 405)

        path = "/bars?symbol=NIFTY&timeframe=1m&limit=2"
        hdrs = sign_request("GET", path, self.server.auth_token)
        status, body = self._raw("GET", path, headers=hdrs, body=b"unexpected")
        self.assertEqual(status, 400)
        self.assertEqual(body.get("error"), "body_not_allowed")

        for bad_path in (
            "/bars?symbol=NIFTY;DROP&timeframe=1m&limit=2",
            "/bars?symbol=NIFTY&timeframe=15m&limit=2",
            "/bars?symbol=NIFTY&timeframe=1m&limit=99999",
            "/bars?symbol=NIFTY&timeframe=1m&limit=-1",
            "/bars?symbol=NIFTY&timeframe=1m&before=2026-12-14T10:00:00",
        ):
            s, _ = self._raw("GET", bad_path, headers=sign_request("GET", bad_path, self.server.auth_token))
            self.assertEqual(s, 400, bad_path)

    def test_missing_or_invalid_token_file_fails_safely_without_leaking_secret(self):
        missing = Path(self._tmp.name) / "missing.key"
        with self.assertRaises(TransientBarsUnavailable) as ctx:
            fetch_transient_bars(symbol="NIFTY", timeframe="1m", base_url=self.url, token_file=missing)
        self.assertNotIn(self.server.auth_token, str(ctx.exception))

        short_file = Path(self._tmp.name) / "short.key"
        short_file.write_text("short", encoding="utf-8")
        with self.assertRaises(TransientBarsUnavailable):
            fetch_transient_bars(symbol="NIFTY", timeframe="1m", base_url=self.url, token_file=short_file)

    def test_token_file_removed_on_server_stop_and_engine_connects_authenticated(self):
        self.assertTrue(self.token_file.exists())
        with patch.dict(os.environ, {
            TRANSIENT_BARS_URL_ENV: self.url,
            TRANSIENT_BARS_TOKEN_FILE_ENV: str(self.token_file),
        }):
            res = read_ops_completed_bars(timeframe="1m", limit=3, now=SESSION + timedelta(minutes=5))
            self.assertEqual(res.source, TRANSIENT_SOURCE_LABEL)
            self.assertEqual(len(res.bars), 3)

            class _App:
                paths = None
                def snapshot(self): return {"app_state": "IDLE"}
                def get_risk_profile(self): return {}

            eng = LivePaperAppServer(_App(), host="127.0.0.1", port=0)
            eng_url = eng.start()
            self.addCleanup(eng.stop)
            eng_port = int(eng_url.rstrip("/").rsplit(":", 1)[1])
            conn = http.client.HTTPConnection("127.0.0.1", eng_port, timeout=5)
            try:
                conn.request("GET", "/api/bars?timeframe=1m&limit=3")
                r = conn.getresponse()
                payload = json.loads(r.read().decode("utf-8"))
            finally:
                conn.close()
            self.assertEqual(r.status, 200)
            self.assertEqual(payload.get("source"), TRANSIENT_SOURCE_LABEL)
            self.assertEqual(len(payload.get("bars") or []), 3)

        self.server.stop()
        self.assertFalse(self.token_file.exists())


class RecordedQuotesProvenanceAndPersistenceTests(unittest.TestCase):
    def test_repository_fixture_is_schema_test_only_not_recorded_market_data(self):
        source = RecordedQuoteSource(RECORDED_QUOTE_FIXTURE)
        obs = source.load()
        self.assertEqual(source.origin, ORIGIN_SCHEMA_TEST)
        self.assertFalse(source.recorded_market_data)
        self.assertGreater(len(obs), 0)

    def test_kite_origins_rejected_by_recorded_quotes_loader(self):
        header = (
            "origin,timestamp,timezone,underlying,symbol,option_type,expiry,strike,"
            "spot,underlying_close,bid,ask,last_price,volume,metadata_as_of,lot_size,multiplier,tick_size\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            for bad_origin in ("KITE_LIVE", "kite_websocket", "kite_historical", "KITE_RECORDED"):
                p = Path(tmp) / f"{bad_origin}.csv"
                p.write_text(
                    header + f"{bad_origin},2030-01-04T10:00:00+05:30,,NIFTY,NIFTY2030010922100CE,"
                             f"CE,2030-01-09,22100,22180,22180,50.00,50.10,50.20,5000,"
                             f"2030-01-03T10:00:00+05:30,10,1,0.05\n",
                    encoding="utf-8",
                )
                with self.assertRaises(KiteDataPolicyViolation):
                    RecordedQuoteSource(p).load()

    def test_s0_probe_market_phase_refuses_persistent_kite_quote_storage(self):
        self.assertFalse(PERSISTENT_KITE_STORAGE_ENABLED)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(KiteDataPolicyViolation):
                s0_probe.run_market(
                    rows=[], now=SESSION, index_token=256265, access_token="t",
                    api_key="k", minutes=1.0, ticker_factory=lambda *a: None, root=Path(tmp),
                )


class SafetySwitchesRemainFalseTests(unittest.TestCase):
    def test_all_four_safety_switches_false(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        self.assertFalse(LIVE_BROKER_AUTH_ENABLED)
        self.assertFalse(broker_cancel_all_enabled())


if __name__ == "__main__":
    unittest.main()
