"""Engine-side candle boundary checks for live NIFTY observations (M8).

Does not modify collector candle construction. Validates completed bars already
served from TRANSIENT_KITE_MEMORY and checks 1m to 5m aggregation consistency.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Iterable, Sequence

from src.market_data.session import IST, require_aware


@dataclass(frozen=True)
class CandleIssue:
    code: str
    detail: str


def _ts(bar: Any) -> datetime | None:
    value = getattr(bar, "timestamp", None)
    if isinstance(value, datetime):
        return value
    if isinstance(bar, dict) and isinstance(bar.get("timestamp"), datetime):
        return bar["timestamp"]
    return None


def _ohlc(bar: Any) -> tuple[Decimal, Decimal, Decimal, Decimal] | None:
    try:
        o = Decimal(str(getattr(bar, "open", None) if not isinstance(bar, dict) else bar.get("open")))
        h = Decimal(str(getattr(bar, "high", None) if not isinstance(bar, dict) else bar.get("high")))
        low = Decimal(str(getattr(bar, "low", None) if not isinstance(bar, dict) else bar.get("low")))
        c = Decimal(str(getattr(bar, "close", None) if not isinstance(bar, dict) else bar.get("close")))
    except Exception:  # noqa: BLE001
        return None
    return o, h, low, c


def inspect_candle_series(bars: Sequence[Any], *, timeframe: str) -> tuple[CandleIssue, ...]:
    issues: list[CandleIssue] = []
    step = timedelta(minutes=1 if timeframe == "1m" else 5)
    seen: set[datetime] = set()
    prev: datetime | None = None
    for bar in bars:
        stamp = _ts(bar)
        if stamp is None or stamp.tzinfo is None:
            issues.append(CandleIssue("naive_or_missing_timestamp", "Candle timestamp missing or naive"))
            continue
        stamp = stamp.astimezone(IST)
        if stamp in seen:
            issues.append(CandleIssue("duplicate_candle", f"Duplicate {timeframe} candle at {stamp.isoformat()}"))
        seen.add(stamp)
        if prev is not None and stamp < prev:
            issues.append(CandleIssue("out_of_order_candle", f"{timeframe} candle {stamp.isoformat()} precedes {prev.isoformat()}"))
        if prev is not None and stamp - prev > step:
            missing = int((stamp - prev) / step) - 1
            if missing > 0:
                issues.append(CandleIssue("missing_candle", f"{missing} missing {timeframe} interval(s) before {stamp.isoformat()}"))
        ohlc = _ohlc(bar)
        if ohlc is None:
            issues.append(CandleIssue("invalid_ohlc", "OHLC values could not be parsed"))
        else:
            o, h, low, c = ohlc
            if min(o, h, low, c) <= 0 or h < max(o, c) or low > min(o, c) or h < low:
                issues.append(CandleIssue("invalid_ohlc", f"Invalid OHLC at {stamp.isoformat()}"))
        volume = getattr(bar, "volume", None) if not isinstance(bar, dict) else bar.get("volume")
        if volume is not None:
            try:
                if Decimal(str(volume)) < 0:
                    issues.append(CandleIssue("invalid_volume", f"Negative volume at {stamp.isoformat()}"))
            except Exception:  # noqa: BLE001
                issues.append(CandleIssue("invalid_volume", f"Unparseable volume at {stamp.isoformat()}"))
        minute = stamp.minute
        if timeframe == "5m" and minute % 5 != 0:
            issues.append(CandleIssue("misaligned_candle", f"5m candle not on boundary: {stamp.isoformat()}"))
        if timeframe == "1m" and stamp.second != 0:
            issues.append(CandleIssue("misaligned_candle", f"1m candle not on boundary: {stamp.isoformat()}"))
        prev = stamp
    return tuple(issues)


def aggregate_1m_to_5m(bars_1m: Sequence[Any]) -> tuple[dict[str, Any], ...]:
    """Deterministic completed 5m aggregation from completed 1m bars. Partial buckets omitted."""
    buckets: dict[datetime, list[Any]] = {}
    for bar in bars_1m:
        stamp = _ts(bar)
        if stamp is None or stamp.tzinfo is None:
            continue
        stamp = stamp.astimezone(IST).replace(second=0, microsecond=0)
        open_ts = stamp.replace(minute=stamp.minute - (stamp.minute % 5))
        buckets.setdefault(open_ts, []).append(bar)
    out: list[dict[str, Any]] = []
    for open_ts in sorted(buckets):
        group = buckets[open_ts]
        if len(group) < 5:
            continue
        parsed = [_ohlc(bar) for bar in group]
        if any(item is None for item in parsed):
            continue
        opens = [item[0] for item in parsed if item]
        highs = [item[1] for item in parsed if item]
        lows = [item[2] for item in parsed if item]
        closes = [item[3] for item in parsed if item]
        volumes = []
        for bar in group:
            volume = getattr(bar, "volume", 0) if not isinstance(bar, dict) else bar.get("volume") or 0
            volumes.append(Decimal(str(volume)))
        out.append(
            {
                "timestamp": open_ts,
                "open": opens[0],
                "high": max(highs),
                "low": min(lows),
                "close": closes[-1],
                "volume": sum(volumes, Decimal("0")),
                "timeframe": "5m",
            }
        )
    return tuple(out)


def compare_5m_to_aggregated(
    bars_5m: Sequence[Any],
    bars_1m: Sequence[Any],
) -> tuple[CandleIssue, ...]:
    aggregated = {row["timestamp"]: row for row in aggregate_1m_to_5m(bars_1m)}
    issues: list[CandleIssue] = []
    for bar in bars_5m:
        stamp = _ts(bar)
        if stamp is None:
            continue
        stamp = stamp.astimezone(IST)
        expected = aggregated.get(stamp)
        if expected is None:
            continue
        ohlc = _ohlc(bar)
        if ohlc is None:
            issues.append(CandleIssue("invalid_ohlc", f"5m OHLC unreadable at {stamp.isoformat()}"))
            continue
        o, h, low, c = ohlc
        if (o, h, low, c) != (expected["open"], expected["high"], expected["low"], expected["close"]):
            issues.append(
                CandleIssue(
                    "aggregation_mismatch",
                    f"5m candle at {stamp.isoformat()} does not match 1m aggregation",
                )
            )
    return tuple(issues)
