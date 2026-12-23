"""QORVEX live intelligence (M3.5): volatility forecasts and previous-session level event context.

Analytical and read-only with respect to trading: no orders, no risk or position changes, no signal
qualification. Reads completed 5-minute bars and a frozen, hash-verified evidence pack; writes only
its own append-only store.
"""

from .core import CORE_VERSION
from .evidence import PACK_RELATIVE, PACK_SCHEMA

__all__ = ["CORE_VERSION", "PACK_RELATIVE", "PACK_SCHEMA"]
