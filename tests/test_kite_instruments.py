"""Deterministic unit tests for Stage 1 Kite instrument-token mapping."""

import ast
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from kiteconnect.exceptions import NetworkException, TokenException

from src.integrations.kite import (
    DEFAULT_INSTRUMENT_CACHE_PATH,
    KiteAuthConfig,
    KiteInstrument,
    KiteInstrumentCache,
    KiteInstrumentMapper,
    KiteInstrumentService,
    KiteMappingError,
    KiteNetworkError,
    KiteSession,
    KiteSessionExpiredError,
    LocalTokenStore,
)
from src.market_data.session import IST

FAKE_API_KEY = "test_key_1234"
FAKE_API_SECRET = "test_secret_5678"
FAKE_ACCESS_TOKEN = "test_access_token_999"


def sample_master_rows():
    return [
        {
            "instrument_token": 738561,
            "exchange": "NSE",
            "tradingsymbol": "RELIANCE",
            "instrument_type": "EQ",
            "segment": "NSE",
            "name": "RELIANCE INDUSTRIES",
        },
        {
            "instrument_token": 2953217,
            "exchange": "NSE",
            "tradingsymbol": "TCS",
            "instrument_type": "EQ",
            "segment": "NSE",
            "name": "TATA CONSULTANCY SERV LT",
        },
        {
            "instrument_token": 256265,
            "exchange": "NSE",
            "tradingsymbol": "NIFTY 50",
            "instrument_type": "EQ",
            "segment": "INDICES",
            "name": "NIFTY 50",
        },
        # Non-EQ / other-exchange rows that must not match NSE EQ symbols
        {
            "instrument_token": 999001,
            "exchange": "BSE",
            "tradingsymbol": "RELIANCE",
            "instrument_type": "EQ",
            "name": "RELIANCE INDUSTRIES",
        },
        {
            "instrument_token": 999002,
            "exchange": "NSE",
            "tradingsymbol": "INFY",
            "instrument_type": "BL",
            "name": "INFOSYS",
        },
    ]


class SpyInstrumentClient:
    def __init__(self, api_key, rows=None, error=None):
        self.api_key = api_key
        self.rows = sample_master_rows() if rows is None else rows
        self.error = error
        self.calls = []
        self.access_token = None

    def set_access_token(self, access_token):
        self.calls.append(("set_access_token", access_token))
        self.access_token = access_token

    def instruments(self, exchange=None):
        self.calls.append(("instruments", exchange))
        if self.error is not None:
            raise self.error
        return list(self.rows)

    def __getattr__(self, name):
        raise AssertionError(f"Unexpected KiteConnect method called: {name}")


class KiteInstrumentMapperTests(unittest.TestCase):
    def test_exact_symbol_and_nifty_benchmark_mapping(self):
        mapper = KiteInstrumentMapper()
        now = datetime(2026, 12, 5, 9, 30, tzinfo=IST)
        catalog = mapper.build_catalog(
            sample_master_rows(),
            ["reliance", "TCS"],
            benchmark_symbol="NIFTY",
            fetched_at=now,
        )
        rel = catalog.get("RELIANCE")
        tcs = catalog.get("TCS")
        nifty = catalog.get("NIFTY")

        self.assertEqual(rel.instrument_token, 738561)
        self.assertEqual(rel.exchange, "NSE")
        self.assertEqual(rel.instrument_type, "EQ")
        self.assertEqual(tcs.instrument_token, 2953217)
        self.assertEqual(nifty.tradingsymbol, "NIFTY 50")
        self.assertEqual(nifty.instrument_type, "EQ")
        self.assertEqual(nifty.segment, "INDICES")
        self.assertEqual(nifty.instrument_token, 256265)

    def test_non_index_row_cannot_match_benchmark(self):
        rows = [
            {
                "instrument_token": 738561,
                "exchange": "NSE",
                "tradingsymbol": "RELIANCE",
                "instrument_type": "EQ",
                "segment": "NSE",
            },
            {
                "instrument_token": 999999,
                "exchange": "NSE",
                "tradingsymbol": "NIFTY 50",
                "instrument_type": "EQ",
                "segment": "NSE",
            },
        ]
        mapper = KiteInstrumentMapper()
        with self.assertRaises(KiteMappingError) as ctx:
            mapper.build_catalog(rows, ["RELIANCE"], benchmark_symbol="NIFTY")
        self.assertIn("NIFTY", str(ctx.exception))

    def test_duplicate_index_matches_fail_safely(self):
        rows = sample_master_rows() + [
            {
                "instrument_token": 256266,
                "exchange": "NSE",
                "tradingsymbol": "NIFTY 50",
                "instrument_type": "EQ",
                "segment": "INDICES",
            }
        ]
        mapper = KiteInstrumentMapper()
        with self.assertRaises(KiteMappingError) as ctx:
            mapper.build_catalog(rows, ["RELIANCE"], benchmark_symbol="NIFTY")
        self.assertIn("Duplicate", str(ctx.exception))

    def test_missing_symbols_fail_fast(self):
        mapper = KiteInstrumentMapper()
        # INFY only has instrument_type='BL', not 'EQ', so it must not match.
        with self.assertRaises(KiteMappingError) as ctx:
            mapper.build_catalog(
                sample_master_rows(),
                ["RELIANCE", "INFY", "MISSINGCO"],
            )
        msg = str(ctx.exception)
        self.assertIn("INFY", msg)
        self.assertIn("MISSINGCO", msg)

    def test_duplicate_mappings_are_rejected(self):
        rows = sample_master_rows() + [
            {
                "instrument_token": 738562,
                "exchange": "NSE",
                "tradingsymbol": "RELIANCE",
                "instrument_type": "EQ",
                "name": "RELIANCE DUPLICATE",
            }
        ]
        mapper = KiteInstrumentMapper()
        with self.assertRaises(KiteMappingError) as ctx:
            mapper.build_catalog(rows, ["RELIANCE"])
        self.assertIn("Duplicate", str(ctx.exception))

    def test_invalid_instrument_tokens_are_rejected(self):
        for bad_token in (None, 0, -10, True, "738561"):
            with self.assertRaises(KiteMappingError):
                KiteInstrument(
                    symbol="RELIANCE",
                    exchange="NSE",
                    tradingsymbol="RELIANCE",
                    instrument_type="EQ",
                    instrument_token=bad_token,
                )


class KiteInstrumentCacheAndServiceTests(unittest.TestCase):
    def _setup_service(self, tmp, *, rows=None, error=None, clock=None):
        config = KiteAuthConfig(
            api_key=FAKE_API_KEY,
            api_secret=FAKE_API_SECRET,
            token_store_path=Path(tmp) / ".kite" / "session.json",
        )
        store = LocalTokenStore(config.token_store_path)
        store.save(
            KiteSession(
                access_token=FAKE_ACCESS_TOKEN,
                user_id="AB1234",
                user_shortname="Test",
                broker="ZERODHA",
                created_at=datetime.now(timezone.utc),
            )
        )
        cache = KiteInstrumentCache(Path(tmp) / ".kite" / "instruments_nse.json")
        spy = SpyInstrumentClient(FAKE_API_KEY, rows=rows, error=error)
        service = KiteInstrumentService(
            config,
            token_store=store,
            cache=cache,
            kite_factory=lambda k: spy,
            clock=clock,
        )
        return service, cache, spy

    def test_default_cache_path_is_under_git_ignored_kite_dir(self):
        self.assertEqual(DEFAULT_INSTRUMENT_CACHE_PATH.parent.name, ".kite")
        self.assertEqual(DEFAULT_INSTRUMENT_CACHE_PATH.name, "instruments_nse.json")

    def test_cache_save_load_and_same_day_reuse(self):
        day1 = datetime(2026, 12, 5, 9, 15, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            service, cache, spy = self._setup_service(tmp, clock=lambda: day1)
            catalog = service.get_catalog(["RELIANCE", "TCS"])
            self.assertEqual(catalog.get("RELIANCE").instrument_token, 738561)
            self.assertEqual(catalog.get("NIFTY").instrument_token, 256265)
            self.assertEqual(len([c for c in spy.calls if c[0] == "instruments"]), 1)

            loaded = cache.load()
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.get("TCS").instrument_token, 2953217)
            self.assertEqual(loaded.get("NIFTY").instrument_token, 256265)
            self.assertEqual(loaded.get("NIFTY").segment, "INDICES")

            # Second call same day reuses cache without calling kite.instruments("NSE")
            reused = service.get_catalog(["RELIANCE", "TCS"])
            self.assertEqual(reused.get("RELIANCE").instrument_token, 738561)
            self.assertEqual(len([c for c in spy.calls if c[0] == "instruments"]), 1)

    def test_daily_staleness_triggers_refresh(self):
        current = [datetime(2026, 12, 5, 9, 15, tzinfo=IST)]
        with tempfile.TemporaryDirectory() as tmp:
            service, _cache, spy = self._setup_service(tmp, clock=lambda: current[0])
            service.get_catalog(["RELIANCE"])
            self.assertEqual(len([c for c in spy.calls if c[0] == "instruments"]), 1)

            # Next IST calendar day -> stale -> refreshes automatically
            current[0] = datetime(2026, 12, 6, 9, 15, tzinfo=IST)
            service.get_catalog(["RELIANCE"])
            self.assertEqual(len([c for c in spy.calls if c[0] == "instruments"]), 2)

    def test_force_refresh_bypasses_fresh_cache(self):
        day1 = datetime(2026, 12, 5, 9, 15, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            service, _cache, spy = self._setup_service(tmp, clock=lambda: day1)
            service.get_catalog(["RELIANCE"])
            service.get_catalog(["RELIANCE"], force_refresh=True)
            self.assertEqual(len([c for c in spy.calls if c[0] == "instruments"]), 2)

    def test_error_redaction_on_fetch_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            service, _cache, _spy = self._setup_service(
                tmp,
                error=NetworkException(
                    f"failure with secret={FAKE_API_SECRET} token={FAKE_ACCESS_TOKEN}"
                ),
            )
            with self.assertRaises(KiteNetworkError) as ctx:
                service.get_catalog(["RELIANCE"])
            self.assertNotIn(FAKE_API_SECRET, str(ctx.exception))
            self.assertNotIn(FAKE_ACCESS_TOKEN, str(ctx.exception))

            service2, _cache2, _spy2 = self._setup_service(
                tmp,
                error=TokenException(f"expired {FAKE_ACCESS_TOKEN}"),
            )
            with self.assertRaises(KiteSessionExpiredError) as ctx2:
                service2.get_catalog(["RELIANCE"])
            self.assertNotIn(FAKE_ACCESS_TOKEN, str(ctx2.exception))

    def test_no_order_or_historical_or_ws_calls_in_instruments_module(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "integrations"
            / "kite"
            / "instruments.py"
        )
        forbidden = {
            "historical_data",
            "KiteTicker",
            "place_order",
            "modify_order",
            "cancel_order",
        }
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, forbidden)
            elif isinstance(node, ast.Name):
                self.assertNotIn(node.id, forbidden)
