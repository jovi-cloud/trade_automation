"""Store and read OHLCV bars in the existing instruments and market_bars tables.

The caller owns the connection and the transaction. These methods do not
commit, so tests can roll back without leaving rows behind.

No schema change is required. Exchange is stored on instruments. A bar is
uniquely identified by the existing primary key (symbol, timeframe, bar_time).
Saving the same key again updates that row in place, including source and
is_complete.

Kite-sourced bars (kite_websocket, kite_historical) are refused: Zerodha's guidance
prohibits permanent storage of Kite market data. Live analysis uses
src.market_data.transient_store instead.
"""

from src.market_data.data_policy import refuse_kite_persistence
from src.market_data.errors import MarketDataError, MarketDataQualityError
from src.market_data.models import MarketBar, VOLUME_AVAILABLE
from src.market_data.session import IST, require_aware
from src.market_data.validation import validate_bars

_UPSERT_BAR = """
INSERT INTO market_bars (
    symbol,
    timeframe,
    bar_time,
    open,
    high,
    low,
    close,
    volume,
    volume_status,
    source,
    is_complete
) VALUES (
    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
)
ON CONFLICT (symbol, timeframe, bar_time) DO UPDATE SET
    open = EXCLUDED.open,
    high = EXCLUDED.high,
    low = EXCLUDED.low,
    close = EXCLUDED.close,
    volume = EXCLUDED.volume,
    volume_status = EXCLUDED.volume_status,
    source = EXCLUDED.source,
    is_complete = EXCLUDED.is_complete
WHERE market_bars.source IS DISTINCT FROM 'kite_historical'
   OR EXCLUDED.source = 'kite_historical'
"""

_UPSERT_BAR_RETURNING = _UPSERT_BAR.rstrip() + "\nRETURNING (xmax = 0) AS was_inserted\n"

_SELECT_BARS = """
SELECT
    b.symbol,
    i.exchange,
    b.timeframe,
    b.bar_time,
    b.open,
    b.high,
    b.low,
    b.close,
    b.volume,
    b.source,
    b.is_complete,
    b.volume_status
FROM market_bars AS b
JOIN instruments AS i ON i.symbol = b.symbol
WHERE b.symbol = %s
  AND b.timeframe = %s
  AND b.bar_time >= %s
  AND b.bar_time < %s
ORDER BY b.bar_time ASC
"""


class PostgresMarketDataRepository:
    """Historical read/write adapter over PostgreSQL.

    name is postgres_store. This is the desk database, not a market-data vendor.
    get_historical_bars matches the provider read shape: start inclusive,
    end exclusive.
    """

    name = "postgres_store"

    def __init__(self, connection):
        if connection is None:
            raise MarketDataError("a database connection is required")
        self.connection = connection

    def register_instrument(
        self,
        symbol,
        *,
        exchange="NSE",
        instrument_type="EQUITY",
        is_fno=False,
        is_active=True,
    ):
        """Insert an instrument or update its existing row."""
        symbol = _required_text(symbol, "symbol", 30).upper()
        exchange = _required_text(exchange, "exchange", 10).upper()
        instrument_type = _required_text(instrument_type, "instrument_type", 20)
        if not isinstance(is_fno, bool) or not isinstance(is_active, bool):
            raise MarketDataError("is_fno and is_active must be booleans")
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO instruments (
                    symbol,
                    exchange,
                    instrument_type,
                    is_fno,
                    is_active
                ) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (symbol) DO UPDATE SET
                    exchange = EXCLUDED.exchange,
                    instrument_type = EXCLUDED.instrument_type,
                    is_fno = EXCLUDED.is_fno,
                    is_active = EXCLUDED.is_active,
                    updated_at = NOW()
                """,
                (symbol, exchange, instrument_type, is_fno, is_active),
            )
        return symbol

    def get_instrument(self, symbol):
        symbol = symbol.strip().upper()
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT symbol, exchange, instrument_type, is_fno, is_active
                FROM instruments
                WHERE symbol = %s
                """,
                (symbol,),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return _instrument_from_row(row)

    def list_active_nse_fno_instruments(self):
        """Return active NSE instruments marked is_fno.

        instrument_type is returned as stored. The schema has no index table
        and does not register a NIFTY benchmark. A non-F&O stock is omitted
        even when it is active. This method does not commit.
        """
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT symbol, exchange, instrument_type, is_fno, is_active
                FROM instruments
                WHERE exchange = 'NSE'
                  AND is_active = TRUE
                  AND is_fno = TRUE
                ORDER BY symbol
                """
            )
            rows = cursor.fetchall()
        return tuple(_instrument_from_row(row) for row in rows)

    def save_bars(self, bars):
        """Validate and upsert bars. Invalid bars are not written.

        The instrument for every symbol must already be registered.
        A repeated symbol/timeframe/timestamp updates the existing row.
        """
        if not bars:
            return 0
        refuse_kite_persistence(bars, sink="postgres.market_bars")
        validation = validate_bars(bars)
        if not validation.is_valid:
            raise MarketDataQualityError(validation.issues)
        self._require_registered(bars)
        rows = [
            (
                bar.symbol,
                bar.timeframe,
                bar.timestamp,
                bar.open,
                bar.high,
                bar.low,
                bar.close,
                bar.volume,
                bar.volume_status,
                bar.source,
                bar.is_complete,
            )
            for bar in bars
        ]
        with self.connection.cursor() as cursor:
            cursor.executemany(_UPSERT_BAR, rows)
        return len(rows)

    def save_bars_with_outcomes(self, bars, *, on_upgrade_comparison=None):
        """Validate, upsert bars, and classify inserted/upgraded/skipped outcomes atomically."""
        if not bars:
            return {"inserted": 0, "upgraded": 0, "skipped": 0}
        refuse_kite_persistence(bars, sink="postgres.market_bars")
        validation = validate_bars(bars)
        if not validation.is_valid:
            raise MarketDataQualityError(validation.issues)
        self._require_registered(bars)

        by_series = {}
        for bar in bars:
            by_series.setdefault((bar.symbol, bar.timeframe), []).append(bar.timestamp)

        prior_sources = {}
        prior_rows = {}
        inserted = 0
        upgraded = 0
        skipped = 0
        with self.connection.cursor() as cursor:
            for (symbol, timeframe), timestamps in by_series.items():
                cursor.execute(
                    """
                    SELECT bar_time, source, open, high, low, close, volume, is_complete, volume_status
                    FROM market_bars
                    WHERE symbol = %s
                      AND timeframe = %s
                      AND bar_time = ANY(%s)
                    FOR UPDATE
                    """,
                    (symbol, timeframe, timestamps),
                )
                for fetched in cursor.fetchall():
                    key = (symbol, timeframe, fetched[0].astimezone(IST))
                    prior_sources[key] = fetched[1]
                    if on_upgrade_comparison is not None:
                        prior_rows[key] = fetched

            for bar in bars:
                row = (
                    bar.symbol,
                    bar.timeframe,
                    bar.timestamp,
                    bar.open,
                    bar.high,
                    bar.low,
                    bar.close,
                    bar.volume,
                    bar.volume_status,
                    bar.source,
                    bar.is_complete,
                )
                cursor.execute(_UPSERT_BAR_RETURNING, row)
                result = cursor.fetchone()
                if result is None:
                    skipped += 1
                elif result[0]:
                    inserted += 1
                else:
                    key = (bar.symbol, bar.timeframe, bar.timestamp.astimezone(IST))
                    prior_src = prior_sources.get(key)
                    if prior_src is not None and prior_src != bar.source:
                        upgraded += 1
                        if (
                            on_upgrade_comparison is not None
                            and prior_src == "kite_websocket"
                            and bar.source == "kite_historical"
                        ):
                            prior_fetched = prior_rows.get(key)
                            if prior_fetched is not None:
                                prior_bar = MarketBar(
                                    symbol=bar.symbol,
                                    exchange=bar.exchange,
                                    timeframe=bar.timeframe,
                                    timestamp=prior_fetched[0].astimezone(IST),
                                    open=prior_fetched[2],
                                    high=prior_fetched[3],
                                    low=prior_fetched[4],
                                    close=prior_fetched[5],
                                    volume=prior_fetched[6],
                                    source=prior_fetched[1] or "",
                                    is_complete=prior_fetched[7],
                                    volume_status=prior_fetched[8] or VOLUME_AVAILABLE,
                                )
                                try:
                                    on_upgrade_comparison(prior_bar, bar)
                                except Exception:
                                    pass
                    else:
                        skipped += 1
        return {"inserted": inserted, "upgraded": upgraded, "skipped": skipped}

    def get_historical_bars(self, symbol, timeframe, start, end):
        """Return stored bars in [start, end), ordered by open time."""
        symbol = symbol.strip().upper()
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")
        with self.connection.cursor() as cursor:
            cursor.execute(_SELECT_BARS, (symbol, timeframe, start_ist, end_ist))
            rows = cursor.fetchall()
        return tuple(_bar_from_row(row) for row in rows)

    def _require_registered(self, bars):
        symbols = sorted({bar.symbol for bar in bars})
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT symbol, exchange
                FROM instruments
                WHERE symbol = ANY(%s)
                """,
                (symbols,),
            )
            found = {row[0]: row[1] for row in cursor.fetchall()}
        missing = [symbol for symbol in symbols if symbol not in found]
        if missing:
            raise MarketDataError(
                "Register instruments before storing bars: " + ", ".join(missing)
            )
        mismatched = sorted({
            bar.symbol
            for bar in bars
            if bar.exchange != found[bar.symbol]
        })
        if mismatched:
            raise MarketDataError(
                "Bar exchange does not match the registered instrument: "
                + ", ".join(mismatched)
            )


def _instrument_from_row(row):
    return {
        "symbol": row[0],
        "exchange": row[1],
        "instrument_type": row[2],
        "is_fno": row[3],
        "is_active": row[4],
    }


def _required_text(value, name, limit):
    if not isinstance(value, str):
        raise MarketDataError(f"{name} must be text")
    text = value.strip()
    if not text or len(text) > limit:
        raise MarketDataError(f"{name} must be 1 to {limit} characters")
    return text


def _bar_from_row(row):
    source = row[9] if row[9] else ""
    volume_status = row[11] if len(row) > 11 and row[11] else VOLUME_AVAILABLE
    return MarketBar(
        symbol=row[0],
        exchange=row[1],
        timeframe=row[2],
        timestamp=row[3].astimezone(IST),
        open=row[4],
        high=row[5],
        low=row[6],
        close=row[7],
        volume=row[8],
        source=source,
        is_complete=row[10],
        volume_status=volume_status,
    )
