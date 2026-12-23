"""Chart display annotation: settlement state per candle. Never delays or filters candles."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence, TypeVar

from src.settlement.lifecycle import STATE_PROVISIONAL, CandleKey, assess_candle
from src.settlement.policy import DEFAULT_POLICY, SettlementPolicy

T = TypeVar("T")


def display_state(
    key: CandleKey, *, now: datetime, known: Any = None, policy: SettlementPolicy = DEFAULT_POLICY
) -> tuple[str, float]:
    """(state, age seconds). `known` is a verified state or assessment; young candles are always PROVISIONAL."""
    derived = assess_candle(key, (), now=now, policy=policy)
    state = getattr(known, "state", known)
    if not state or derived.state == STATE_PROVISIONAL:
        state = derived.state
    return str(state), round(derived.age_seconds, 1)


def annotate_bar_states(
    bars: Sequence[T],
    *,
    now: datetime,
    symbol: str = "NIFTY",
    policy: SettlementPolicy = DEFAULT_POLICY,
    lookup: Callable[[CandleKey], Any] | None = None,
    known_states: Mapping[datetime, Any] | None = None,
) -> tuple[T, ...]:
    """Return the same bars, in order, with settlement_state / settlement_age_s filled in.

    Without verification evidence a candle is PROVISIONAL while younger than the policy age and
    SETTLEMENT_PENDING afterwards; malformed bars are passed through unannotated. `known_states` values
    may be plain states or objects carrying `state`, `canonical_version` and `canonical` (Ohlc); the
    accepted canonical version is copied onto bars that have canonical fields.
    """
    out = []
    for bar in bars:
        try:
            key = CandleKey(symbol, str(bar.timeframe), datetime.fromisoformat(str(bar.timestamp)))
        except (TypeError, ValueError):
            out.append(bar)
            continue
        known = lookup(key) if lookup is not None else None
        if known is None and known_states:
            known = known_states.get(key.bar_time)
        state, age = display_state(key, now=now, known=known, policy=policy)
        changes: dict[str, Any] = {"settlement_state": state, "settlement_age_s": age}
        version, canonical = getattr(known, "canonical_version", None), getattr(known, "canonical", None)
        if version is not None and canonical is not None and hasattr(bar, "canonical_version"):
            changes["canonical_version"] = int(version)
            changes["canonical_ohlc"] = tuple(float(p) for p in canonical.prices())
        out.append(replace(bar, **changes))
    return tuple(out)
