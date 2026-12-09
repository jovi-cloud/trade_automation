"""Canonical serialization and deterministic SHA-256 fingerprinting."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import hashlib
import json
from typing import Iterable

from src.market_data.models import MarketBar
from src.market_data.session import IST, require_aware


FINGERPRINT_ALGORITHM = "sha256"
FINGERPRINT_SCHEMA_VERSION = 1


def canonical_decimal_str(value: Decimal) -> str:
    """Serialize a finite Decimal deterministically without scientific notation."""
    normalized = value.normalize()
    if normalized == 0:
        return "0"
    return format(normalized, "f")


def canonical_bar_tuple(bar: MarketBar) -> tuple[object, ...]:
    """Convert one MarketBar into its canonical deterministic tuple."""
    ts_ist = require_aware(bar.timestamp, "bar.timestamp").astimezone(IST)
    return (
        bar.symbol,
        bar.exchange,
        bar.timeframe,
        ts_ist.isoformat(),
        canonical_decimal_str(bar.open),
        canonical_decimal_str(bar.high),
        canonical_decimal_str(bar.low),
        canonical_decimal_str(bar.close),
        int(bar.volume),
        bar.volume_status,
        bar.source,
        bool(bar.is_complete),
    )


def compute_dataset_fingerprint(
    *,
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    bars: Iterable[MarketBar],
) -> str:
    """Compute a deterministic SHA-256 fingerprint independent of generation time."""
    start_ist = require_aware(start, "start").astimezone(IST)
    end_ist = require_aware(end, "end").astimezone(IST)
    payload = {
        "algorithm": FINGERPRINT_ALGORITHM,
        "version": FINGERPRINT_SCHEMA_VERSION,
        "symbol": symbol,
        "timeframe": timeframe,
        "start": start_ist.isoformat(),
        "end": end_ist.isoformat(),
        "bars": [canonical_bar_tuple(bar) for bar in bars],
    }
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_dataset_id(symbol: str, timeframe: str, sha256_fingerprint: str) -> str:
    """Build a deterministic dataset identifier from content fingerprint."""
    return f"{symbol.strip().lower()}-{timeframe.strip()}-{sha256_fingerprint[:16]}"
