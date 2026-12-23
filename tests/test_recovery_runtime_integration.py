"""Tests for Stage L5.6.2 Recovery Runtime Integration (Calendar & Session Renewal)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
import json
from pathlib import Path
import tempfile
import time as time_mod
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from kiteconnect import exceptions as kite_exceptions
from src.integrations.kite import collector_cli
from src.integrations.kite.config import KiteAuthConfig
from src.integrations.kite.errors import KiteSessionExpiredError
from src.integrations.kite.historical import KiteMarketDataProvider
from src.integrations.kite.instruments import KiteInstrumentCache, KiteInstrumentService
from src.integrations.kite.reconciler import NiftyHistoricalReconciler
from src.integrations.kite.storage import KiteSession, LocalTokenStore
from src.market_data import (
    DEFAULT_CALENDAR_PATH,
    NseMarketCalendar,
    SESSION_TYPE_UNKNOWN,
    VERIFICATION_UNVERIFIED,
)
from src.market_data.errors import MarketDataError


IST = ZoneInfo("Asia/Kolkata")


def _sample_config(token_path: Path) -> KiteAuthConfig:
    return KiteAuthConfig(
        api_key="test_key_1234",
        api_secret="test_secret_5678",
        callback_host="127.0.0.1",
        callback_port=8765,
        callback_path="/callback",
        token_store_path=token_path,
    )


class _StubCollector:
    def __init__(self, *args, reconciler=None, **kwargs) -> None:
        self.reconciler = reconciler
        self.noreconnect_triggered = False
        self._stop_event = type("Ev", (), {"is_set": staticmethod(lambda: True)})()

    def start(self, *, threaded_ticker=True) -> None:
        pass

    def stop(self) -> None:
        pass

    def status_summary(self) -> dict:
        return {"symbol": "NIFTY", "reconciliation_enabled": self.reconciler is not None}


class TestRuntimeCalendarIntegration(unittest.TestCase):
    """Covers Part 1: Runtime Calendar Injection tests."""

    def test_01_and_02_runtime_loads_calendar_and_passes_to_reconciler(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cal_path = Path(tmpdir) / "cal.json"
            cal_path.write_text(
                json.dumps(
                    {
                        "verified_date_ranges": [["2030-01-04", "2030-01-08"]],
                        "entries": [
                            {
                                "trading_date": "2030-01-07",
                                "session_type": "HOLIDAY",
                                "source": "test_cal",
                                "verification_status": "VERIFIED",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            token_path = Path(tmpdir) / "session.json"
            cfg = _sample_config(token_path)
            captured = {}

            def _make_collector(*args, **kwargs):
                c = _StubCollector(*args, **kwargs)
                captured["reconciler"] = c.reconciler
                return c

            with (
                patch.object(collector_cli, "load_kite_config", return_value=cfg),
                patch.object(collector_cli, "NiftyLiveCollector", side_effect=_make_collector),
            ):
                rc = collector_cli.main(
                    ["--reconcile", "--calendar-path", str(cal_path), "--max-runtime-seconds", "0"]
                )

            self.assertEqual(rc, 0)
            rec = captured["reconciler"]
            self.assertIsNotNone(rec)
            self.assertIsInstance(rec._calendar, NseMarketCalendar)
            status = rec.status()
            self.assertTrue(status.calendar_configured)
            self.assertEqual(status.calendar_verified_ranges, 1)

    def test_03_and_04_empty_calendar_produces_unknown_and_zero_windows(self) -> None:
        cal = collector_cli.load_runtime_calendar(DEFAULT_CALENDAR_PATH)
        sess = cal.get_session(date(2030, 1, 10))
        self.assertEqual(sess.session_type, SESSION_TYPE_UNKNOWN)
        self.assertEqual(sess.verification_status, VERIFICATION_UNVERIFIED)

        rec = NiftyHistoricalReconciler(
            object(),
            calendar=cal,
            clock=lambda: datetime(2030, 1, 10, 12, 0, tzinfo=IST),
        )
        slots = rec._expected_bar_times_for_range(
            datetime(2030, 1, 10, 9, 15, tzinfo=IST),
            datetime(2030, 1, 10, 11, 0, tzinfo=IST),
            timeframe="5m",
            holidays=(),
        )
        self.assertEqual(slots, ())

    def test_05_and_06_verified_holiday_skipped_and_special_session_uses_configured_times(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cal_path = Path(tmpdir) / "cal.json"
            cal_path.write_text(
                json.dumps(
                    {
                        "verified_date_ranges": [["2030-01-07", "2030-01-08"]],
                        "entries": [
                            {
                                "trading_date": "2030-01-07",
                                "session_type": "HOLIDAY",
                                "source": "test_cal",
                                "verification_status": "VERIFIED",
                            },
                            {
                                "trading_date": "2030-01-08",
                                "session_type": "SPECIAL",
                                "open_time": "18:00",
                                "close_time": "18:15",
                                "source": "test_cal",
                                "verification_status": "VERIFIED",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            cal = collector_cli.load_runtime_calendar(cal_path)
            rec = NiftyHistoricalReconciler(object(), calendar=cal)

            holiday_slots = rec._expected_bar_times_for_range(
                datetime(2030, 1, 7, 9, 15, tzinfo=IST),
                datetime(2030, 1, 7, 15, 30, tzinfo=IST),
                timeframe="5m",
                holidays=(),
            )
            self.assertEqual(holiday_slots, ())

            special_slots = rec._expected_bar_times_for_range(
                datetime(2030, 1, 8, 9, 15, tzinfo=IST),
                datetime(2030, 1, 8, 19, 0, tzinfo=IST),
                timeframe="5m",
                holidays=(),
            )
            self.assertEqual(
                special_slots,
                (
                    datetime(2030, 1, 8, 18, 0, tzinfo=IST),
                    datetime(2030, 1, 8, 18, 5, tzinfo=IST),
                    datetime(2030, 1, 8, 18, 10, tzinfo=IST),
                ),
            )

    def test_07_malformed_or_missing_calendar_fails_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = Path(tmpdir) / "bad.json"
            bad_path.write_text("{not valid json", encoding="utf-8")
            with self.assertRaises(MarketDataError):
                collector_cli.load_runtime_calendar(bad_path)

            missing_path = Path(tmpdir) / "missing.json"
            cfg = _sample_config(Path(tmpdir) / "session.json")
            with patch.object(collector_cli, "load_kite_config", return_value=cfg):
                rc = collector_cli.main(
                    ["--reconcile", "--calendar-path", str(missing_path)]
                )
            self.assertEqual(rc, 1)


class _StubAuthService:
    def __init__(self, *, should_succeed: bool = True) -> None:
        self.should_succeed = should_succeed
        self.verify_calls = 0

    def verify_stored_session(self):
        self.verify_calls += 1
        if not self.should_succeed:
            raise KiteSessionExpiredError("Invalid renewed token")
        return {"user_id": "TEST"}


class _RecordingKiteClient:
    def __init__(self, used_tokens: list[str], *, expired_token: str) -> None:
        self._used_tokens = used_tokens
        self._expired_token = expired_token
        self._token = None

    def set_access_token(self, token: str) -> None:
        self._token = token

    def historical_data(self, instrument_token, from_dt, to_dt, interval, **kwargs):
        self._used_tokens.append(self._token)
        if self._token == self._expired_token:
            raise kite_exceptions.TokenException("Token expired")
        # A valid token returns one closed 5m candle per open in the requested range, so windows complete.
        start = datetime.fromisoformat(from_dt) if isinstance(from_dt, str) else from_dt
        stop = datetime.fromisoformat(to_dt) if isinstance(to_dt, str) else to_dt
        rows = []
        cursor = start
        while cursor < stop:
            rows.append({"date": cursor, "open": "100", "high": "101", "low": "99",
                         "close": "100.5", "volume": 1000})
            cursor += timedelta(minutes=5)
        return rows

    def instruments(self, exchange):
        return [
            {
                "tradingsymbol": "NIFTY 50",
                "exchange": "NSE",
                "segment": "INDICES",
                "instrument_token": 256265,
                "instrument_type": "EQ",
                "name": "NIFTY 50",
            }
        ]


class _InMemoryDbConnection:
    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None

    def close(self) -> None:
        return None


class _InMemoryMarketBarRepo:
    def __init__(self) -> None:
        self.bars: dict = {}

    def register_instrument(
        self, symbol, *, exchange, instrument_type, is_fno=False, is_active=True
    ) -> None:
        return None

    def get_historical_bars(self, symbol, timeframe, start, end):
        return tuple(
            sorted(
                (
                    b
                    for b in self.bars.values()
                    if b.symbol == symbol
                    and b.timeframe == timeframe
                    and start <= b.timestamp < end
                ),
                key=lambda x: x.timestamp,
            )
        )

    def save_bars(self, bars) -> int:
        for bar in bars:
            self.bars[bar.identity()] = bar
        return len(bars)


class TestSessionRenewalIntegration(unittest.TestCase):
    """Covers Part 2: Session Renewal Integration tests."""

    def test_08_to_15_session_renewal_lifecycle_and_provider_token_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            token_path = Path(tmpdir) / "session.json"
            store = LocalTokenStore(token_path)
            expired_token = "EXPIRED_TOKEN_111"
            renewed_token = "RENEWED_TOKEN_222"

            store.save(
                KiteSession(
                    access_token=expired_token,
                    user_id="TEST",
                    user_shortname="Test User",
                    broker="ZERODHA",
                    created_at=datetime(2026, 12, 10, 9, 0, tzinfo=IST),
                    api_key_hint="***1234",
                )
            )

            cfg = _sample_config(token_path)
            used_tokens: list[str] = []
            kite_factory = lambda _api_key: _RecordingKiteClient(
                used_tokens, expired_token=expired_token
            )
            inst_cache = KiteInstrumentCache(Path(tmpdir) / "instruments_nse.json")
            inst_svc = KiteInstrumentService(
                cfg,
                token_store=store,
                cache=inst_cache,
                kite_factory=kite_factory,
            )
            provider = KiteMarketDataProvider(
                cfg,
                token_store=store,
                instrument_service=inst_svc,
                kite_factory=kite_factory,
                min_request_interval=0,
            )

            cal = collector_cli.load_runtime_calendar(DEFAULT_CALENDAR_PATH)
            conn = _InMemoryDbConnection()
            repo = _InMemoryMarketBarRepo()
            rec = NiftyHistoricalReconciler(
                provider,
                connect=lambda: conn,
                repository_factory=lambda _c: repo,
                calendar=cal,
                timeframes=("5m",),
                sweep_interval_seconds=0,
                clock=lambda: datetime(2026, 12, 10, 10, 0, tzinfo=IST),
                secrets=(expired_token, renewed_token, cfg.api_secret),
            )
            rec.start()
            try:
                # 8. Submit window -> fails with expired token -> parks worker
                rec.submit_window(
                    "5m",
                    datetime(2026, 12, 10, 9, 15, tzinfo=IST),
                    datetime(2026, 12, 10, 9, 30, tzinfo=IST),
                    reason="startup",
                )
                deadline = time_mod.monotonic() + 5.0
                while not rec.status().session_expired and time_mod.monotonic() < deadline:
                    time_mod.sleep(0.02)

                self.assertTrue(rec.status().session_expired, repr(rec.status()))
                self.assertEqual(rec.status().failed_windows, 1)
                self.assertEqual(used_tokens, [expired_token])

                # 9. Failed auth attempt with bad token does NOT resume reconciler
                auth = _StubAuthService(should_succeed=False)
                messages: list[str] = []
                watcher = collector_cli.SessionRenewalWatcher(
                    token_store=store,
                    auth_service=auth,
                    reconciler=rec,
                    secrets=(expired_token, renewed_token),
                    on_status=messages.append,
                )
                # Same expired token -> no verify call
                self.assertFalse(watcher.poll_once())
                self.assertEqual(auth.verify_calls, 0)

                # Bad token written on failed auth -> verify fails -> stays parked
                store.save(
                    KiteSession(
                        access_token="BAD_RENEWED_TOKEN",
                        user_id="TEST",
                        user_shortname="Test User",
                        broker="ZERODHA",
                        created_at=datetime(2026, 12, 10, 9, 35, tzinfo=IST),
                        api_key_hint="***1234",
                    )
                )
                self.assertFalse(watcher.poll_once())
                self.assertEqual(auth.verify_calls, 1)
                self.assertTrue(rec.status().session_expired, repr(rec.status()))

                # 10 & 11. Successful renewal -> verifies -> wakes reconciler -> provider uses new token
                auth.should_succeed = True
                store.save(
                    KiteSession(
                        access_token=renewed_token,
                        user_id="TEST",
                        user_shortname="Test User",
                        broker="ZERODHA",
                        created_at=datetime(2026, 12, 10, 9, 40, tzinfo=IST),
                        api_key_hint="***1234",
                    )
                )
                self.assertTrue(watcher.poll_once())
                self.assertEqual(auth.verify_calls, 2)

                # Wait for reconciler to process the requeued window using renewed_token
                # Wait until no work is pending, retried or in flight, and a renewed-token request has run.
                # A window the worker has already popped is in flight, not pending, so it must be counted too.
                deadline = time_mod.monotonic() + 5.0
                while time_mod.monotonic() < deadline:
                    status = rec.status()
                    busy = (
                        status.failed_windows or status.pending_windows
                        or status.retry_pending_windows or status.in_flight_windows
                    )
                    if not busy and len(used_tokens) > 1:
                        break
                    time_mod.sleep(0.02)

                # 12 & 14. Failed window requeued once; provider used renewed_token (no more expired_token)
                self.assertFalse(rec.status().session_expired)
                self.assertEqual(rec.status().failed_windows, 0)
                self.assertEqual(used_tokens[0], expired_token)
                self.assertTrue(used_tokens[1:])
                self.assertEqual(set(used_tokens[1:]), {renewed_token})

                # 13. Duplicate renewal notification is safe and no-ops
                self.assertFalse(rec.notify_session_renewed(trigger_scan=False))

                # Instrument cache writes stay inside the test's temporary directory
                self.assertEqual(inst_svc.cache.path.parent, Path(tmpdir))
                self.assertTrue(inst_cache.path.is_file())

                # Secret safety: no token leaked in status messages
                for msg in messages:
                    self.assertNotIn(expired_token, msg)
                    self.assertNotIn(renewed_token, msg)
            finally:
                # 15. Bounded shutdown
                final_status = rec.stop(timeout_seconds=2.0)
                self.assertFalse(rec.is_alive())
                self.assertTrue(final_status.reconcile_shutdown_clean)


if __name__ == "__main__":
    unittest.main()
