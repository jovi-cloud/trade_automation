"""Authoritative read-only reader for persisted NIFTY completed candles in PostgreSQL.

Queries ``nifty_market_ops.market_bars`` via ``PostgresMarketDataRepository`` and
``connect_nifty_ops`` (NIFTY_OPS_DSN only). Never fabricates candles, never persists
or returns incomplete (is_complete=False) forming candles, and never falls back to
template JSON files.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from src.database.bars import PostgresMarketDataRepository
from src.market_data.models import MarketBar
from src.monitoring.nifty_ops_connection import (
    NiftyOpsTargetError,
    connect_nifty_ops,
    require_nifty_ops_dsn,
)

IST = ZoneInfo("Asia/Kolkata")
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
) -> LiveBarsResult:
    """Read completed ``1m`` or ``5m`` NIFTY candles from ``nifty_market_ops``.

    Returns chronological ``MarketBar`` items with ``is_complete=True`` and
    ``Asia/Kolkata`` timestamps.
    """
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

    if connect_fn is None:
        try:
            require_nifty_ops_dsn(environ)
        except NiftyOpsTargetError as exc:
            return LiveBarsResult(
                symbol=symbol,
                timeframe=tf,
                bars=(),
                source="UNAVAILABLE",
                bar_source="UNAVAILABLE",
                last_bar_at=None,
                age_seconds=None,
                freshness="UNAVAILABLE",
                error=str(exc),
            )

    conn = None
    try:
        conn = (
            connect_fn()
            if connect_fn is not None
            else connect_nifty_ops(environ=environ, autocommit=True)
        )
        repo = PostgresMarketDataRepository(conn)
        anchor_ist = before.astimezone(IST) if before is not None else now_ist
        effective_days = max(14 if before is not None else 1, int(lookback_days))
        start_ist = anchor_ist - timedelta(days=effective_days)
        end_ist = anchor_ist if before is not None else (now_ist + timedelta(minutes=1))
        raw_bars = repo.get_historical_bars(symbol, tf, start_ist, end_ist)
    except Exception as exc:  # noqa: BLE001 - surface DB error honestly without crashing UI
        return LiveBarsResult(
            symbol=symbol,
            timeframe=tf,
            bars=(),
            source="UNAVAILABLE",
            bar_source="UNAVAILABLE",
            last_bar_at=None,
            age_seconds=None,
            freshness="UNAVAILABLE",
            error=f"{type(exc).__name__}: {exc}",
        )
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
            source="POSTGRES_NIFTY_OPS",
            bar_source="UNAVAILABLE",
            last_bar_at=None,
            age_seconds=None,
            freshness="UNAVAILABLE",
            error=f"No completed {tf} bars persisted for {symbol}.",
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
        source="POSTGRES_NIFTY_OPS",
        bar_source=str(last_bar.source or "UNKNOWN"),
        last_bar_at=last_bar.timestamp,
        age_seconds=age_s,
        freshness=freshness,
        error=None,
    )
