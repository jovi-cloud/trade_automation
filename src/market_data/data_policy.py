"""Kite market-data handling policy (owner-approved, conservative).

Zerodha's written compliance guidance, adopted by the owner as final:

* Kite live data may be consumed for the owner's personal market analysis.
* It must not be used for paper, mock or otherwise simulated trading.
* It must not be stored permanently (no PostgreSQL copy of Kite candles).
* It must not be redistributed or publicly displayed.

Under the conservative reading, derived market-data payloads (closes, levels, VWAP,
forecasts) are also kept transient. This module is the single place that names Kite
provenance and refuses the prohibited routes; callers must not re-implement the checks.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

PERSISTENT_KITE_STORAGE_ENABLED = False
KITE_DATA_IN_SIMULATION_ENABLED = False

KITE_BAR_SOURCES = frozenset({"kite_websocket", "kite_historical"})
KITE_OBSERVATION_ORIGINS = frozenset({"KITE_LIVE"})

TRANSIENT_SOURCE_LABEL = "TRANSIENT_KITE_MEMORY"
KITE_PAPER_PROHIBITED = "kite_live_data_paper_prohibited"

# Keys whose values are market prices or price-derived levels. They are never written to
# operational logs or status files.
_PRICE_KEYS = frozenset({
    "latest_price", "last_price", "ltp", "price", "close", "open", "high", "low",
    "last_close", "vwap", "support", "resistance", "spot", "premium", "bid", "ask",
    "underlying_close", "level_price",
})


class KiteDataPolicyViolation(RuntimeError):
    """A prohibited use of Kite market data was attempted. The operation is refused."""


def is_kite_source(source: Any) -> bool:
    text = str(source or "").strip().lower()
    return text in KITE_BAR_SOURCES or text.startswith("kite")


def is_kite_origin(origin: Any) -> bool:
    text = str(origin or "").strip().upper()
    return text in KITE_OBSERVATION_ORIGINS or text.startswith("KITE")


def refuse_kite_persistence(bars: Iterable[Any], *, sink: str) -> None:
    """Raise if any bar carries Kite provenance and is about to be written to a persistent sink."""
    if PERSISTENT_KITE_STORAGE_ENABLED:
        return
    for bar in bars:
        if is_kite_source(getattr(bar, "source", None)):
            raise KiteDataPolicyViolation(
                f"persistent storage of Kite market data is prohibited (sink={sink}, "
                f"source={getattr(bar, 'source', None)})"
            )


def refuse_kite_in_simulation(origin: Any, *, context: str) -> None:
    """Raise if Kite-sourced data is about to enter paper or simulated execution."""
    if KITE_DATA_IN_SIMULATION_ENABLED:
        return
    if is_kite_origin(origin) or is_kite_source(origin):
        raise KiteDataPolicyViolation(
            f"Kite market data must not be used for paper or simulated execution (context={context})"
        )


def strip_market_prices(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of an operational status record with price fields removed (recursively)."""
    out: dict[str, Any] = {}
    for key, value in record.items():
        if str(key).lower() in _PRICE_KEYS:
            continue
        if isinstance(value, Mapping):
            out[key] = strip_market_prices(value)
        else:
            out[key] = value
    return out


__all__ = [
    "KITE_BAR_SOURCES",
    "KITE_DATA_IN_SIMULATION_ENABLED",
    "KITE_OBSERVATION_ORIGINS",
    "KITE_PAPER_PROHIBITED",
    "KiteDataPolicyViolation",
    "PERSISTENT_KITE_STORAGE_ENABLED",
    "TRANSIENT_SOURCE_LABEL",
    "is_kite_origin",
    "is_kite_source",
    "refuse_kite_in_simulation",
    "refuse_kite_persistence",
    "strip_market_prices",
]
