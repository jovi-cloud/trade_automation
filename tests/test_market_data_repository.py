"""Repository tests.

Each test uses a ZZZTEST symbol and rolls back. A second connection checks
that the work was not committed. Trading tables are not written.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import unittest

import psycopg

from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.market_data import (
    IST,
    SYNTHETIC_SOURCE,
    VOLUME_AVAILABLE,
    VOLUME_UNAVAILABLE,
    MarketDataError,
    MarketDataQualityError,
    MarketBar,
)

SYMBOL = "ZZZTESTMD"


def make_bar(**overrides):
    values = {
        "symbol": SYMBOL,
        "exchange": "NSE",
        "timeframe": "5m",
        "timestamp": datetime(2024, 1, 15, 9, 15, tzinfo=IST),
        "open": Decimal("100"),
        "high": Decimal("101"),
        "low": Decimal("99"),
        "close": Decimal("100.5"),
        "volume": 1000,
        "source": "historical_csv",
        "is_complete": True,
    }
    values.update(overrides)
    return MarketBar(**values)


class PostgresBarRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            connection = get_connection()
        except Exception as error:
            raise unittest.SkipTest(
                f"PostgreSQL unavailable ({type(error).__name__})"
            ) from error
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT to_regclass('public.instruments'),
                           to_regclass('public.market_bars')
                    """
                )
                instruments, bars = cursor.fetchone()
                if instruments is None or bars is None:
                    raise unittest.SkipTest("market data tables are not installed")
                cls.protected_counts = _table_counts(
                    cursor,
                    ("trades", "trade_signals", "trade_events", "agent_runs"),
                )
            connection.rollback()
        finally:
            connection.close()

    def setUp(self):
        self.connection = get_connection()
        self.repository = PostgresMarketDataRepository(self.connection)

    def tearDown(self):
        try:
            self.connection.rollback()
        finally:
            self.connection.close()
        self._guard_database()

    def test_register_updates_the_same_instrument(self):
        self.repository.register_instrument(SYMBOL, exchange="NSE", is_active=True)
        self.repository.register_instrument(SYMBOL, exchange="NSE", is_active=False)

        stored = self.repository.get_instrument("zzztestmd")

        self.assertEqual(stored["symbol"], SYMBOL)
        self.assertEqual(stored["exchange"], "NSE")
        self.assertEqual(stored["instrument_type"], "EQUITY")
        self.assertFalse(stored["is_fno"])
        self.assertFalse(stored["is_active"])
        self._assert_uncommitted()

    def test_save_and_read_round_trip(self):
        later = make_bar(
            timestamp=datetime(2024, 1, 15, 9, 25, tzinfo=IST),
            high=Decimal("103"),
            close=Decimal("102"),
        )
        self.repository.register_instrument(SYMBOL)
        written = self.repository.save_bars([make_bar(), later])

        start = datetime(2024, 1, 15, 9, 20, tzinfo=IST)
        end = datetime(2024, 1, 15, 9, 30, tzinfo=IST)
        loaded = self.repository.get_historical_bars(SYMBOL, "5m", start, end)

        self.assertEqual(written, 2)
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].timestamp.hour, 9)
        self.assertEqual(loaded[0].timestamp.minute, 25)
        self.assertEqual(
            loaded[0].timestamp.utcoffset(),
            timedelta(hours=5, minutes=30),
        )
        self.assertEqual(loaded[0].close, Decimal("102"))
        self.assertEqual(loaded[0].source, "historical_csv")
        self.assertTrue(loaded[0].is_complete)
        self.assertEqual(loaded[0].exchange, "NSE")
        self._assert_uncommitted()

    def test_duplicate_bar_updates_in_place_and_keeps_source(self):
        self.repository.register_instrument(SYMBOL)
        self.repository.save_bars([make_bar(close=Decimal("100.5"), source="historical_csv")])
        self.repository.save_bars([
            make_bar(
                close=Decimal("101"),
                source=SYNTHETIC_SOURCE,
                is_complete=False,
            )
        ])

        loaded = self.repository.get_historical_bars(
            SYMBOL,
            "5m",
            datetime(2024, 1, 15, 9, 15, tzinfo=IST),
            datetime(2024, 1, 15, 9, 20, tzinfo=IST),
        )
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM market_bars WHERE symbol = %s",
                (SYMBOL,),
            )
            count = cursor.fetchone()[0]

        self.assertEqual(count, 1)
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].close, Decimal("101"))
        self.assertEqual(loaded[0].source, SYNTHETIC_SOURCE)
        self.assertFalse(loaded[0].is_complete)
        self._assert_uncommitted()

    def test_invalid_bar_is_not_stored(self):
        self.repository.register_instrument(SYMBOL)
        invalid = make_bar(high=Decimal("90"), low=Decimal("110"))

        with self.assertRaises(MarketDataQualityError):
            self.repository.save_bars([make_bar(), invalid])

        loaded = self.repository.get_historical_bars(
            SYMBOL,
            "5m",
            datetime(2024, 1, 15, 9, 0, tzinfo=IST),
            datetime(2024, 1, 15, 10, 0, tzinfo=IST),
        )
        self.assertEqual(loaded, ())

    def test_active_nse_fno_query_skips_cash_inactive_and_other_exchanges(self):
        self.repository.register_instrument("ZZZTESTFNO", is_fno=True, is_active=True)
        self.repository.register_instrument(
            "ZZZTESTIFN",
            instrument_type="INDEX",
            is_fno=True,
            is_active=True,
        )
        self.repository.register_instrument("ZZZTESTCASH", is_fno=False, is_active=True)
        self.repository.register_instrument("ZZZTESTOFF", is_fno=True, is_active=False)
        self.repository.register_instrument(
            "ZZZTESTBSE",
            exchange="BSE",
            is_fno=True,
            is_active=True,
        )

        rows = self.repository.list_active_nse_fno_instruments()
        symbols = [row["symbol"] for row in rows]

        self.assertIn("ZZZTESTFNO", symbols)
        self.assertIn("ZZZTESTIFN", symbols)
        self.assertNotIn("ZZZTESTCASH", symbols)
        self.assertNotIn("ZZZTESTOFF", symbols)
        self.assertNotIn("ZZZTESTBSE", symbols)
        indexed = next(row for row in rows if row["symbol"] == "ZZZTESTIFN")
        self.assertEqual(indexed["instrument_type"], "INDEX")
        self.assertEqual(indexed["is_fno"], True)
        self._assert_uncommitted()

    def test_bar_without_instrument_is_rejected(self):
        with self.assertRaises(MarketDataError):
            self.repository.save_bars([make_bar()])

        loaded = self.repository.get_historical_bars(
            SYMBOL,
            "5m",
            datetime(2024, 1, 15, 9, 0, tzinfo=IST),
            datetime(2024, 1, 15, 10, 0, tzinfo=IST),
        )
        self.assertEqual(loaded, ())

    def test_unavailable_volume_round_trip_and_migration_constraints(self):
        self.repository.register_instrument(
            SYMBOL, exchange="NSE", instrument_type="INDEX", is_fno=False, is_active=True
        )
        bar = make_bar(
            volume=0,
            volume_status=VOLUME_UNAVAILABLE,
            source="kite_websocket",
        )
        self.repository.save_bars([bar])
        loaded = self.repository.get_historical_bars(
            SYMBOL,
            "5m",
            datetime(2024, 1, 15, 9, 15, tzinfo=IST),
            datetime(2024, 1, 15, 9, 20, tzinfo=IST),
        )
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].volume, 0)
        self.assertEqual(loaded[0].volume_status, VOLUME_UNAVAILABLE)

        # DB CHECK constraints reject invalid volume_status or UNAVAILABLE with volume > 0
        with self.connection.cursor() as cursor:
            cursor.execute("SAVEPOINT sp_bad_status")
            with self.assertRaises(psycopg.errors.CheckViolation):
                cursor.execute(
                    """
                    INSERT INTO market_bars (symbol, timeframe, bar_time, open, high, low, close, volume, volume_status)
                    VALUES (%s, '5m', %s, 100, 101, 99, 100, 0, 'UNKNOWN')
                    """,
                    (SYMBOL, datetime(2024, 1, 15, 9, 20, tzinfo=IST)),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT sp_bad_status")

            cursor.execute("SAVEPOINT sp_bad_vol")
            with self.assertRaises(psycopg.errors.CheckViolation):
                cursor.execute(
                    """
                    INSERT INTO market_bars (symbol, timeframe, bar_time, open, high, low, close, volume, volume_status)
                    VALUES (%s, '5m', %s, 100, 101, 99, 100, 10, 'UNAVAILABLE')
                    """,
                    (SYMBOL, datetime(2024, 1, 15, 9, 20, tzinfo=IST)),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT sp_bad_vol")
        self._assert_uncommitted()

    def test_historical_source_precedence_over_websocket(self):
        self.repository.register_instrument(SYMBOL)
        ts = datetime(2024, 1, 15, 9, 15, tzinfo=IST)
        ws_bar = make_bar(timestamp=ts, close=Decimal("100.5"), source="kite_websocket")
        hist_bar = make_bar(timestamp=ts, high=Decimal("102"), close=Decimal("101.25"), source="kite_historical")
        ws_late = make_bar(timestamp=ts, close=Decimal("99.0"), source="kite_websocket")
        synth_late = make_bar(timestamp=ts, low=Decimal("97"), close=Decimal("98.0"), source=SYNTHETIC_SOURCE)
        hist_updated = make_bar(timestamp=ts, high=Decimal("103"), close=Decimal("102.5"), source="kite_historical")

        # 1. WebSocket bar saved, then replaced by confirmed historical bar
        self.repository.save_bars([ws_bar])
        self.repository.save_bars([hist_bar])
        loaded = self.repository.get_historical_bars(
            SYMBOL, "5m", ts, ts + timedelta(minutes=5)
        )
        self.assertEqual(loaded[0].source, "kite_historical")
        self.assertEqual(loaded[0].close, Decimal("101.25"))

        # 2. WebSocket bar and synthetic bar must NOT replace confirmed historical bar
        self.repository.save_bars([ws_late])
        self.repository.save_bars([synth_late])
        loaded_after = self.repository.get_historical_bars(
            SYMBOL, "5m", ts, ts + timedelta(minutes=5)
        )
        self.assertEqual(loaded_after[0].source, "kite_historical")
        self.assertEqual(loaded_after[0].close, Decimal("101.25"))

        # 3. Confirmed historical bar CAN update an existing kite_historical bar
        self.repository.save_bars([hist_updated])
        loaded_final = self.repository.get_historical_bars(
            SYMBOL, "5m", ts, ts + timedelta(minutes=5)
        )
        self.assertEqual(loaded_final[0].source, "kite_historical")
        self.assertEqual(loaded_final[0].close, Decimal("102.5"))
        self._assert_uncommitted()

    def test_nifty_index_registration_idempotent_and_excluded_from_fno(self):
        self.repository.register_instrument(
            "ZZZTESTNIFTY",
            exchange="NSE",
            instrument_type="INDEX",
            is_fno=False,
            is_active=True,
        )
        self.repository.register_instrument(
            "ZZZTESTNIFTY",
            exchange="NSE",
            instrument_type="INDEX",
            is_fno=False,
            is_active=True,
        )
        inst = self.repository.get_instrument("ZZZTESTNIFTY")
        self.assertEqual(inst["instrument_type"], "INDEX")
        self.assertFalse(inst["is_fno"])
        fno_symbols = [r["symbol"] for r in self.repository.list_active_nse_fno_instruments()]
        self.assertNotIn("ZZZTESTNIFTY", fno_symbols)

    def _assert_uncommitted(self):
        other = get_connection()
        try:
            with other.cursor() as cursor:
                cursor.execute(
                    "SELECT COUNT(*) FROM instruments WHERE symbol = %s",
                    (SYMBOL,),
                )
                instruments = cursor.fetchone()[0]
                cursor.execute(
                    "SELECT COUNT(*) FROM market_bars WHERE symbol = %s",
                    (SYMBOL,),
                )
                bars = cursor.fetchone()[0]
            other.rollback()
        finally:
            other.close()
        self.assertEqual(instruments, 0)
        self.assertEqual(bars, 0)

    def _guard_database(self):
        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                counts = _table_counts(
                    cursor,
                    ("trades", "trade_signals", "trade_events", "agent_runs"),
                )
                cursor.execute(
                    "SELECT COUNT(*) FROM instruments WHERE symbol LIKE 'ZZZTEST%'"
                )
                instruments = cursor.fetchone()[0]
                cursor.execute(
                    "SELECT COUNT(*) FROM market_bars WHERE symbol LIKE 'ZZZTEST%'"
                )
                bars = cursor.fetchone()[0]
            if instruments or bars:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "DELETE FROM market_bars WHERE symbol LIKE 'ZZZTEST%'"
                    )
                    cursor.execute(
                        "DELETE FROM instruments WHERE symbol LIKE 'ZZZTEST%'"
                    )
                connection.commit()
                raise AssertionError("market-data tests committed rows; they were removed")
            connection.rollback()
            self.assertEqual(counts, self.protected_counts)
        finally:
            connection.close()


def _table_counts(cursor, tables):
    counts = {}
    for table in tables:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        counts[table] = cursor.fetchone()[0]
    return counts


if __name__ == "__main__":
    unittest.main()
