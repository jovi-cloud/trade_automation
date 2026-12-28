"""Process-lifetime, bounded in-memory bar store for Kite live analysis.

Replaces the PostgreSQL ``market_bars`` table as the target of the live collector and the
historical gap reconciler. Nothing here touches disk: bars exist only while the collector
process runs, and each series keeps at most a fixed number of the most recent bars.

The store implements the repository surface used by ``LiveCandlePersistenceWorker`` and
``NiftyHistoricalReconciler`` (``register_instrument``, ``save_bars``,
``save_bars_with_outcomes``, ``get_historical_bars``) so their scheduling, retry and
gap-detection logic is reused unchanged.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from datetime import datetime
from typing import Any

from src.market_data.errors import MarketDataError, MarketDataQualityError
from src.market_data.session import IST, require_aware
from src.market_data.validation import validate_bars

# Enough for the reconciler's 5-day lookback (about four sessions of 375 one-minute bars).
DEFAULT_MAX_BARS_PER_SERIES = {"1m": 2000, "5m": 500}
FALLBACK_MAX_BARS = 500
HISTORICAL_SOURCE = "kite_historical"


class TransientConnection:
    """Stand-in for a DB connection. Commit and rollback are no-ops; there is no transaction."""

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None

    def close(self) -> None:
        return None


class TransientBarStore:
    """Thread-safe bounded store keyed by (symbol, timeframe) then bar open time."""

    name = "transient_memory"

    def __init__(self, max_bars_per_series: dict[str, int] | None = None) -> None:
        self._max = dict(DEFAULT_MAX_BARS_PER_SERIES if max_bars_per_series is None else max_bars_per_series)
        self._lock = threading.RLock()
        self._series: dict[tuple[str, str], OrderedDict[datetime, Any]] = {}
        self._instruments: dict[str, dict[str, Any]] = {}
        self.evicted_bars = 0

    # -- connection / repository plumbing -------------------------------------------------

    def connect(self) -> TransientConnection:
        return TransientConnection()

    def repository_factory(self, _connection: Any) -> "TransientBarStore":
        return self

    # -- repository surface ---------------------------------------------------------------

    def register_instrument(self, symbol, *, exchange="NSE", instrument_type="EQUITY",
                            is_fno=False, is_active=True):
        sym = str(symbol).strip().upper()
        if not sym:
            raise MarketDataError("symbol must be text")
        with self._lock:
            self._instruments[sym] = {
                "symbol": sym, "exchange": str(exchange).strip().upper(),
                "instrument_type": instrument_type, "is_fno": bool(is_fno), "is_active": bool(is_active),
            }
        return sym

    def get_instrument(self, symbol):
        with self._lock:
            row = self._instruments.get(str(symbol).strip().upper())
            return None if row is None else dict(row)

    def save_bars(self, bars):
        return sum(self.save_bars_with_outcomes(bars).values())

    def save_bars_with_outcomes(self, bars, *, on_upgrade_comparison=None):
        outcomes = {"inserted": 0, "upgraded": 0, "skipped": 0}
        if not bars:
            return outcomes
        validation = validate_bars(bars)
        if not validation.is_valid:
            raise MarketDataQualityError(validation.issues)
        comparisons = []
        with self._lock:
            for bar in bars:
                key = (bar.symbol, bar.timeframe)
                ts = bar.timestamp.astimezone(IST)
                series = self._series.setdefault(key, OrderedDict())
                prior = series.get(ts)
                if prior is None:
                    series[ts] = bar
                    outcomes["inserted"] += 1
                elif prior.source == HISTORICAL_SOURCE and bar.source != HISTORICAL_SOURCE:
                    outcomes["skipped"] += 1
                else:
                    series[ts] = bar
                    if prior.source != bar.source:
                        outcomes["upgraded"] += 1
                        if (on_upgrade_comparison is not None and prior.source == "kite_websocket"
                                and bar.source == HISTORICAL_SOURCE):
                            comparisons.append((prior, bar))
                    else:
                        outcomes["skipped"] += 1
            for key in {(b.symbol, b.timeframe) for b in bars}:
                self._trim(key)
        for prior, bar in comparisons:
            try:
                on_upgrade_comparison(prior, bar)
            except Exception:  # noqa: BLE001 - comparison telemetry must not break storage
                pass
        return outcomes

    def get_historical_bars(self, symbol, timeframe, start, end):
        sym = str(symbol).strip().upper()
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")
        with self._lock:
            series = self._series.get((sym, timeframe))
            if not series:
                return ()
            return tuple(b for ts, b in sorted(series.items()) if start_ist <= ts < end_ist)

    # -- read helpers for the loopback bars endpoint --------------------------------------

    def completed_bars(self, symbol, timeframe, *, limit=240, before=None):
        sym = str(symbol).strip().upper()
        with self._lock:
            series = self._series.get((sym, timeframe))
            items = [] if not series else [b for _ts, b in sorted(series.items())]
        items = [b for b in items if getattr(b, "is_complete", False) is True]
        if before is not None:
            before_ist = before.astimezone(IST)
            items = [b for b in items if b.timestamp.astimezone(IST) < before_ist]
        if limit and limit > 0:
            items = items[-int(limit):]
        return tuple(items)

    def counts(self) -> dict[str, int]:
        with self._lock:
            return {f"{s}:{tf}": len(v) for (s, tf), v in self._series.items()}

    def _trim(self, key) -> None:
        series = self._series.get(key)
        if series is None:
            return
        cap = int(self._max.get(key[1], FALLBACK_MAX_BARS))
        if len(series) <= cap:
            return
        ordered = sorted(series)
        for ts in ordered[: len(series) - cap]:
            del series[ts]
            self.evicted_bars += 1


__all__ = ["DEFAULT_MAX_BARS_PER_SERIES", "TransientBarStore", "TransientConnection"]
