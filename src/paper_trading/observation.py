"""Canonical observation identity for the L10.4.1 runner.

Every field of a MarketBar is part of the observation's identity, because each one can
influence a simulation decision (prices and the timestamp directly; volume, source and
completeness through the data-quality rules). The fingerprint is a SHA-256 of a canonical
JSON document. It is stable across processes and Python versions, unlike the built-in hash().

Canonical form:
- timestamp: UTC, ISO 8601 with microseconds
- prices: Decimal, normalised, plain notation (so "100", "100.0" and "1E+2" are not confused)
- integers and strings as-is
- keys sorted, no whitespace, ASCII
"""

from __future__ import annotations

import hashlib
import json
from datetime import timezone
from decimal import Decimal

from src.market_data.models import MarketBar

FINGERPRINT_VERSION = 1


def _decimal(value: Decimal) -> str:
    text = format(Decimal(value).normalize(), "f")
    return "0" if text in ("-0", "") else text


def canonical_observation(bar: MarketBar) -> dict:
    """Return the canonical field dictionary for a bar (the stored diagnostic payload)."""
    return {
        "version": FINGERPRINT_VERSION,
        "symbol": bar.symbol,
        "exchange": bar.exchange,
        "timeframe": bar.timeframe,
        "timestamp": bar.timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds"),
        "open": _decimal(bar.open),
        "high": _decimal(bar.high),
        "low": _decimal(bar.low),
        "close": _decimal(bar.close),
        "volume": int(bar.volume),
        "volume_status": bar.volume_status,
        "source": bar.source,
        "is_complete": bool(bar.is_complete),
    }


def fingerprint_of_payload(payload: dict) -> str:
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def observation_fingerprint(bar: MarketBar) -> tuple[str, dict]:
    """Return (fingerprint, canonical payload) for one observation."""
    payload = canonical_observation(bar)
    return fingerprint_of_payload(payload), payload


def changed_fields(stored: dict, incoming: dict) -> tuple[str, ...]:
    """Names of the canonical fields whose values differ. Used for conflict diagnostics."""
    keys = sorted(set(stored) | set(incoming))
    return tuple(key for key in keys if stored.get(key) != incoming.get(key))
