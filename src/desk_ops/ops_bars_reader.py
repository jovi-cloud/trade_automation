"""Authoritative read-only reader for completed NIFTY candles used by live analysis.

By default bars come from the collector's in-memory ``TransientBarStore`` over its loopback
endpoint (``src.market_data.transient_bars_server``); Kite candles are never read from or
written to PostgreSQL in production. An explicitly injected ``connect_fn`` keeps the
repository path for tests and owner-run inspection only. Never fabricates candles, never
returns incomplete (is_complete=False) forming candles, and never falls back to template
JSON files.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from src.database.bars import PostgresMarketDataRepository
from src.market_data.data_policy import TRANSIENT_SOURCE_LABEL
from src.market_data.models import MarketBar
from src.market_data.transient_bars_server import TransientBarsUnavailable, fetch_transient_bars

IST = ZoneInfo("Asia/Kolkata")
INJECTED_REPOSITORY_SOURCE = "POSTGRES_NIFTY_OPS"
DEFAULT_NIFTY_SYMBOL = "NIFTY"
SUPPORTED_TIMEFRAMES = ("1m", "5m")
FRESHNESS_THRESHOLDS_SECONDS: dict[str, float] = {
    "1m": 120.0,
    "5m": 420.0,
}


@dataclass(frozen=True)
class LiveBarsResult:
    """Authoritative completed-bars query result with freshness metadata."""

    symbol: str
    timeframe: str
    bars: tuple[MarketBar, ...]
    source: str
    bar_source: str
    last_bar_at: datetime | None
    age_seconds: float | None
    freshness: str
    error: str | None = None


def _bar_completion_time(bar: MarketBar) -> datetime:
    ts = bar.timestamp.astimezone(IST)
    minutes = 5 if bar.timeframe == "5m" else 1
    return ts + timedelta(minutes=minutes)


def normalize_underlying_bars_for_analysis(
    bars: Sequence[MarketBar],
    *,
    source_symbol: str = DEFAULT_NIFTY_SYMBOL,
    target_symbol: str = "NIFTY 50",
) -> list[MarketBar]:
    """Adapt persisted ``NIFTY`` index bars to ``NIFTY 50`` for options_engine.

    Preserves OHLCV, timestamps, timeframe, completeness, volume_status, and
    source provenance. Unsupported symbols are left unchanged so downstream
    validation still fails closed.
    """
    out: list[MarketBar] = []
    for bar in bars:
        if bar.symbol == source_symbol:
            out.append(replace(bar, symbol=target_symbol))
        else:
            out.append(bar)
    return out


def read_ops_completed_bars(
    *,
    timeframe: str = "1m",
    symbol: str = DEFAULT_NIFTY_SYMBOL,
    limit: int = 240,
    lookback_days: int = 7,
    now: datetime | None = None,
    before: datetime | None = None,
    connect_fn: Callable[[], Any] | None = None,
    environ: Mapping[str, str] | None = None,
    fetch_fn: Callable[..., Sequence[MarketBar]] | None = None,
) -> LiveBarsResult:
    """Read completed ``1m`` or ``5m`` NIFTY candles.

    Returns chronological ``MarketBar`` items with ``is_complete=True`` and
    ``Asia/Kolkata`` timestamps. ``environ`` is accepted for signature compatibility.
    """
    del environ
    tf = str(timeframe or "1m").strip()
    now_ist = (now or datetime.now(IST)).astimezone(IST)
    if tf not in SUPPORTED_TIMEFRAMES:
        return LiveBarsResult(
            symbol=symbol,
            timeframe=tf,
            bars=(),
            source="UNAVAILABLE",
            bar_source="UNAVAILABLE",
            last_bar_at=None,
            age_seconds=None,
            freshness="UNAVAILABLE",
            error=f"Unsupported timeframe: {tf}",
        )

    def _unavailable(error: str) -> LiveBarsResult:
        return LiveBarsResult(
            symbol=symbol,
            timeframe=tf,
            bars=(),
            source="UNAVAILABLE",
            bar_source="UNAVAILABLE",
            last_bar_at=None,
            age_seconds=None,
            freshness="UNAVAILABLE",
            error=error,
        )

    if connect_fn is None:
        source_label = TRANSIENT_SOURCE_LABEL
        try:
            raw_bars = (fetch_fn or fetch_transient_bars)(
                symbol=symbol, timeframe=tf, limit=max(0, int(limit)), before=before
            )
        except TransientBarsUnavailable as exc:
            return _unavailable(f"Live NIFTY bars unavailable (collector in-memory store not reachable): {exc}")
        except Exception as exc:  # noqa: BLE001 - surface honestly without crashing UI
            return _unavailable(f"{type(exc).__name__}: {exc}")
    else:
        source_label = INJECTED_REPOSITORY_SOURCE
        conn = None
        try:
            conn = connect_fn()
            repo = PostgresMarketDataRepository(conn)
            anchor_ist = before.astimezone(IST) if before is not None else now_ist
            effective_days = max(14 if before is not None else 1, int(lookback_days))
            start_ist = anchor_ist - timedelta(days=effective_days)
            end_ist = anchor_ist if before is not None else (now_ist + timedelta(minutes=1))
            raw_bars = repo.get_historical_bars(symbol, tf, start_ist, end_ist)
        except Exception as exc:  # noqa: BLE001 - surface DB error honestly without crashing UI
            return _unavailable(f"{type(exc).__name__}: {exc}")
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass

    before_ist = before.astimezone(IST) if before is not None else None
    completed = [
        replace(b, timestamp=b.timestamp.astimezone(IST))
        for b in raw_bars
        if getattr(b, "is_complete", False) is True
        and (before_ist is None or b.timestamp.astimezone(IST) < before_ist)
    ]
    completed.sort(key=lambda b: b.timestamp)
    if limit > 0 and len(completed) > limit:
        completed = completed[-limit:]

    if not completed:
        return LiveBarsResult(
            symbol=symbol,
            timeframe=tf,
            bars=(),
            source=source_label,
            bar_source="UNAVAILABLE",
            last_bar_at=None,
            age_seconds=None,
            freshness="UNAVAILABLE",
            error=f"No completed {tf} bars available for {symbol}.",
        )

    last_bar = completed[-1]
    completion_ts = _bar_completion_time(last_bar)
    age_s = round(max(0.0, (now_ist - completion_ts).total_seconds()), 1)
    threshold = FRESHNESS_THRESHOLDS_SECONDS[tf]
    freshness = "FRESH" if age_s <= threshold else "STALE"

    return LiveBarsResult(
        symbol=symbol,
        timeframe=tf,
        bars=tuple(completed),
        source=source_label,
        bar_source=str(last_bar.source or "UNKNOWN"),
        last_bar_at=last_bar.timestamp,
        age_seconds=age_s,
        freshness=freshness,
        error=None,
    )
