"""Load a caller-supplied historical or synthetic dataset.

This module reads files or builds synthetic candles. It does not contact a
market-data vendor and it does not call desk agents.
"""

import csv
from datetime import timedelta
from pathlib import Path

from src.agents.momentum.errors import ScannerError
from src.agents.momentum.universe import InstrumentRef
from src.desk_control.errors import RunRequestError
from src.desk_control.models import ORIGIN_HISTORICAL, ORIGIN_SYNTHETIC
from src.market_data.csv_provider import CsvMarketDataProvider
from src.market_data.errors import MarketDataError
from src.market_data.models import NSE, TIMEFRAME_5M
from src.market_data.session import IST
from src.market_data.synthetic import SyntheticMarketDataProvider

_HISTORY = timedelta(days=120)
_TRUE = {"1", "true", "t", "yes", "y"}
_FALSE = {"0", "false", "f", "no", "n"}


def load_dataset_bundle(origin, dataset, as_of, benchmark=None):
    """Return (instruments, bars, benchmark_bars, previous_closes) for one run.

    previous_closes is None for CSV and synthetic datasets, and a symbol map
    of (Decimal, date) pairs for Kite historical datasets.
    """
    try:
        if origin == ORIGIN_HISTORICAL:
            if isinstance(dataset, str) and dataset.strip().lower().startswith("kite:"):
                return _kite_historical(dataset.strip()[5:], as_of, benchmark)
            instruments, bars, benchmark_bars = _historical(dataset, as_of, benchmark)
            return instruments, bars, benchmark_bars, None
        if origin == ORIGIN_SYNTHETIC:
            instruments, bars, benchmark_bars = _synthetic(dataset, as_of, benchmark)
            return instruments, bars, benchmark_bars, None
    except (MarketDataError, ScannerError) as error:
        raise RunRequestError(str(error)) from error
    raise RunRequestError("data origin must be HISTORICAL or SYNTHETIC")


def load_dataset(origin, dataset, as_of, benchmark=None):
    """Return instruments, bars, and benchmark bars for one run."""
    instruments, bars, benchmark_bars, _previous_closes = load_dataset_bundle(
        origin, dataset, as_of, benchmark
    )
    return instruments, bars, benchmark_bars


def _historical(dataset, as_of, benchmark):
    if dataset is None or str(dataset).strip() == "":
        raise RunRequestError("historical dataset path is required")
    directory = Path(dataset)
    if not directory.is_dir():
        raise RunRequestError("historical dataset must be a directory")
    manifest = directory / "instruments.csv"
    if not manifest.is_file():
        raise RunRequestError("historical dataset requires instruments.csv")
    rows = _instrument_rows(manifest)
    if not rows:
        raise RunRequestError("instruments.csv contains no instruments")
    provider = CsvMarketDataProvider(directory, naive_timestamp_timezone=IST)
    start = as_of - _HISTORY
    instruments = []
    bars = []
    benchmark_bars = []
    benchmark_name = None if benchmark is None else str(benchmark).strip().upper()
    for row in rows:
        symbol = row["symbol"]
        is_benchmark = row["benchmark"] or symbol == benchmark_name
        instrument = InstrumentRef(
            symbol=symbol,
            exchange=row["exchange"],
            instrument_type=row["instrument_type"],
            is_fno=False if is_benchmark else row["is_fno"],
            is_active=row["is_active"],
        )
        loaded = provider.get_historical_bars(instrument.symbol, TIMEFRAME_5M, start, as_of)
        instruments.append(instrument)
        if is_benchmark:
            benchmark_bars.extend(loaded)
        else:
            bars.extend(loaded)
    return tuple(instruments), tuple(bars), tuple(benchmark_bars)


def _load_kite_universe(specifier, benchmark_name, connect):
    target = specifier.strip()
    if not target:
        raise RunRequestError("kite dataset requires 'kite:db' or 'kite:<instruments.csv>'")
    if target.lower() == "db":
        from src.database.bars import PostgresMarketDataRepository

        if connect is None:
            from src.database.connection import get_connection

            connect = get_connection
        connection = connect()
        try:
            instruments = PostgresMarketDataRepository(
                connection
            ).list_active_nse_fno_instruments()
        finally:
            connection.close()
        if not instruments:
            raise RunRequestError("no active NSE F&O instruments found in database")
        return tuple(instruments)

    path = Path(target)
    if path.is_dir():
        path = path / "instruments.csv"
    if not path.is_file():
        raise RunRequestError(f"kite instrument manifest not found: {target}")
    rows = _instrument_rows(path)
    if not rows:
        raise RunRequestError("instruments.csv contains no instruments")
    instruments = []
    for row in rows:
        symbol = row["symbol"].strip().upper()
        if row["benchmark"] or symbol == benchmark_name:
            continue
        instruments.append(
            InstrumentRef(
                symbol=symbol,
                exchange=row["exchange"],
                instrument_type=row["instrument_type"],
                is_fno=row["is_fno"],
                is_active=row["is_active"],
            )
        )
    return tuple(instruments)


def _kite_historical(specifier, as_of, benchmark, *, provider=None, connect=None):
    from src.integrations.kite import (
        KiteAuthError,
        KiteMarketDataProvider,
        load_kite_config,
    )

    benchmark_name = "NIFTY" if benchmark is None else str(benchmark).strip().upper()
    if not benchmark_name:
        raise RunRequestError("benchmark symbol cannot be empty")
    instruments = _load_kite_universe(specifier, benchmark_name, connect)
    start = as_of - _HISTORY
    try:
        active_provider = (
            provider
            if provider is not None
            else KiteMarketDataProvider(load_kite_config())
        )
        result = active_provider.fetch_universe_bars(
            instruments,
            start,
            as_of,
            benchmark_symbol=benchmark_name,
            reference_time=as_of,
        )
    except KiteAuthError as error:
        raise RunRequestError(str(error)) from error
    return instruments, result.bars, result.benchmark_bars, result.previous_closes


def _synthetic(dataset, as_of, benchmark):
    if dataset is None or str(dataset).strip() == "":
        raise RunRequestError("synthetic dataset symbols are required")
    symbols = [part.strip().upper() for part in str(dataset).split(",") if part.strip()]
    if not symbols:
        raise RunRequestError("synthetic dataset symbols are required")
    benchmark_name = None if benchmark is None else str(benchmark).strip().upper()
    if benchmark_name is not None and benchmark_name not in symbols:
        raise RunRequestError("synthetic benchmark must be one of the dataset symbols")
    provider = SyntheticMarketDataProvider()
    start = as_of - _HISTORY
    instruments = []
    bars = []
    benchmark_bars = []
    for symbol in symbols:
        is_benchmark = symbol == benchmark_name
        instrument = InstrumentRef(
            symbol=symbol,
            exchange=NSE,
            instrument_type="EQUITY",
            is_fno=not is_benchmark,
            is_active=True,
        )
        loaded = provider.get_historical_bars(symbol, TIMEFRAME_5M, start, as_of)
        instruments.append(instrument)
        if is_benchmark:
            benchmark_bars.extend(loaded)
        else:
            bars.extend(loaded)
    return tuple(instruments), tuple(bars), tuple(benchmark_bars)


def _load_kite_universe(specifier, benchmark_name, connect):
    target = specifier.strip()
    if not target:
        raise RunRequestError("kite dataset requires 'kite:db' or 'kite:<instruments.csv>'")
    if target.lower() == "db":
        from src.database.bars import PostgresMarketDataRepository

        if connect is None:
            from src.database.connection import get_connection

            connect = get_connection
        connection = connect()
        try:
            instruments = PostgresMarketDataRepository(
                connection
            ).list_active_nse_fno_instruments()
        finally:
            connection.close()
        if not instruments:
            raise RunRequestError("no active NSE F&O instruments found in database")
        return tuple(instruments)

    path = Path(target)
    if path.is_dir():
        path = path / "instruments.csv"
    if not path.is_file():
        raise RunRequestError(f"kite instrument manifest not found: {target}")
    rows = _instrument_rows(path)
    if not rows:
        raise RunRequestError("instruments.csv contains no instruments")
    instruments = []
    for row in rows:
        symbol = row["symbol"].strip().upper()
        if row["benchmark"] or symbol == benchmark_name:
            continue
        instruments.append(
            InstrumentRef(
                symbol=symbol,
                exchange=row["exchange"],
                instrument_type=row["instrument_type"],
                is_fno=row["is_fno"],
                is_active=row["is_active"],
            )
        )
    return tuple(instruments)


def _kite_historical(specifier, as_of, benchmark, *, provider=None, connect=None):
    from src.integrations.kite import (
        KiteAuthError,
        KiteMarketDataProvider,
        load_kite_config,
    )

    benchmark_name = "NIFTY" if benchmark is None else str(benchmark).strip().upper()
    if not benchmark_name:
        raise RunRequestError("benchmark symbol cannot be empty")
    instruments = _load_kite_universe(specifier, benchmark_name, connect)
    start = as_of - _HISTORY
    try:
        active_provider = (
            provider
            if provider is not None
            else KiteMarketDataProvider(load_kite_config())
        )
        result = active_provider.fetch_universe_bars(
            instruments,
            start,
            as_of,
            benchmark_symbol=benchmark_name,
            reference_time=as_of,
        )
    except KiteAuthError as error:
        raise RunRequestError(str(error)) from error
    return instruments, result.bars, result.benchmark_bars, result.previous_closes


def _instrument_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise RunRequestError("instruments.csv has no header row")
        fields = {name.strip().lower(): name for name in reader.fieldnames}
        if "symbol" not in fields or "is_fno" not in fields or "is_active" not in fields:
            raise RunRequestError(
                "instruments.csv requires symbol, is_fno, and is_active columns"
            )
        rows = []
        for line in reader:
            symbol = (line.get(fields["symbol"]) or "").strip()
            if symbol == "":
                continue
            rows.append(
                {
                    "symbol": symbol,
                    "exchange": _text(line, fields, "exchange", NSE),
                    "instrument_type": _text(line, fields, "instrument_type", "EQUITY"),
                    "is_fno": _bool_cell(line, fields["is_fno"], "is_fno"),
                    "is_active": _bool_cell(line, fields["is_active"], "is_active"),
                    "benchmark": _optional_bool(line, fields.get("benchmark")),
                }
            )
    return rows


def _text(line, fields, name, default):
    column = fields.get(name)
    if column is None:
        return default
    value = (line.get(column) or "").strip()
    return value or default


def _bool_cell(line, column, name):
    value = (line.get(column) or "").strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise RunRequestError(f"instruments.csv {name} must be true or false")


def _optional_bool(line, column):
    if column is None:
        return False
    value = (line.get(column) or "").strip().lower()
    if value == "":
        return False
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise RunRequestError("instruments.csv benchmark must be true or false")
