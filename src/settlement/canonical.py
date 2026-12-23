"""F1 canonical-candle policy: which version of a candle every consumer must treat as accepted.

Records (never overwritten by the settlement path):
  raw        market_bars row, owned and upserted in place by the collector; each value the worker sees
             is also appended to market_bar_observations (live / legacy_snapshot)
  evidence   market_bar_observations (append-only): historical observations and fetch failures
  versions   market_bar_canonical_versions (append-only, migration 013): version 1 is the first settled
             value, each later version supersedes the previous one after a confirmed late correction
  pointer    market_bar_settlement.canonical_version: the currently accepted version

A candle is a usable (canonical) qualification input only when its settlement state is SETTLED, the
pointer resolves to a version, and that version equals the settled value. Anything else fails closed.
The raw market_bars value may differ from the canonical version; the engine then re-evaluates its own
decision on the canonical window (src.desk_ops.settled_qualification) and the difference is reported,
never hidden. Price fields (open, high, low, close) define equality; volume is carried, not compared.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence
from zoneinfo import ZoneInfo

from src.settlement.lifecycle import (
    STATE_SETTLED,
    TIMEFRAME_STEPS,
    CandleKey,
    Ohlc,
    SettlementAssessment,
)

IST = ZoneInfo("Asia/Kolkata")

CANONICAL_TABLE = "market_bar_canonical_versions"
CANONICAL_NOT_DEPLOYED = "canonical candle versions not deployed (migration 013 pending)"
BASIS_SETTLED_HISTORICAL = "settled_historical"
REASON_INITIAL = "initial_settlement"
REASON_LATE_CORRECTION = "late_correction"

# Input statuses beyond lifecycle states. Only STATE_SETTLED (with a resolved version) is eligible.
STATUS_UNVERIFIED = "UNVERIFIED"
STATUS_MISSING = "MISSING"
STATUS_OUT_OF_SESSION = "OUT_OF_SESSION"
STATUS_CANONICAL_UNRESOLVED = "CANONICAL_UNRESOLVED"
STATUS_CANONICAL_CONFLICT = "CANONICAL_CONFLICT"
# Display only: the shown market_bars value has been superseded by a different canonical version.
DISPLAY_SUPERSEDED = "SUPERSEDED"


@dataclass(frozen=True)
class CanonicalVersion:
    key: CandleKey
    version: int
    ohlc: Ohlc
    reason: str
    supersedes: int | None
    accepted_at: datetime
    policy_fingerprint: str
    qualifying_observations: int
    raw: Ohlc | None = None
    raw_source: str | None = None


def next_canonical_version(
    a: SettlementAssessment,
    current: CanonicalVersion | None,
    *,
    now: datetime,
    raw: Ohlc | None = None,
    raw_source: str | None = None,
) -> CanonicalVersion | None:
    """The version to append when a SETTLED value is new or differs from the accepted one; else None."""
    if a.state != STATE_SETTLED or a.settled is None:
        return None
    if current is not None and current.ohlc.prices() == a.settled.prices():
        return None
    return CanonicalVersion(
        key=a.key,
        version=1 if current is None else current.version + 1,
        ohlc=a.settled,
        reason=REASON_INITIAL if current is None else REASON_LATE_CORRECTION,
        supersedes=None if current is None else current.version,
        accepted_at=now,
        policy_fingerprint=a.policy_fingerprint,
        qualifying_observations=a.qualifying_observations,
        raw=raw,
        raw_source=raw_source,
    )


@dataclass(frozen=True)
class CanonicalRow:
    """One stored candle joined with its settlement row and the version its pointer names."""

    bar_time: datetime
    raw: Ohlc
    raw_source: str = ""
    volume_status: str = "AVAILABLE"
    state: str | None = None
    settled: Ohlc | None = None
    canonical_version: int | None = None
    canonical: Ohlc | None = None


@dataclass(frozen=True)
class InputCandleStatus:
    bar_time: datetime
    state: str
    raw: Ohlc | None = None
    canonical: Ohlc | None = None
    canonical_version: int | None = None
    volume_status: str = "AVAILABLE"

    @property
    def eligible(self) -> bool:
        return self.state == STATE_SETTLED and self.canonical is not None

    @property
    def raw_matches(self) -> bool | None:
        if self.raw is None or self.canonical is None:
            return None
        return self.raw.prices() == self.canonical.prices()


def classify_row(row: CanonicalRow, *, versions_available: bool = True) -> InputCandleStatus:
    def status(state: str, canonical: Ohlc | None = None) -> InputCandleStatus:
        return InputCandleStatus(row.bar_time, state, row.raw, canonical, row.canonical_version, row.volume_status)

    if row.state is None:
        return status(STATUS_UNVERIFIED)
    if row.state != STATE_SETTLED:
        return status(row.state)
    if not versions_available or row.canonical_version is None or row.canonical is None or row.settled is None:
        return status(STATUS_CANONICAL_UNRESOLVED)
    if row.canonical.prices() != row.settled.prices():
        return status(STATUS_CANONICAL_CONFLICT)
    return status(STATE_SETTLED, row.canonical)


def _session_slots(day, timeframe: str) -> tuple[datetime, ...]:
    from src.market_data.session import session_bar_times

    return session_bar_times(day, timeframe=timeframe)


def window_gaps(bar_times_newest_first: Sequence[datetime], timeframe: str) -> tuple[list[datetime], list[datetime]]:
    """(missing slot opens between consecutive stored candles, stored candles outside the session grid).

    Within a day consecutive candles must be one step apart; across days the older candle must be
    its session's last slot and the newer one the first slot. A wholly absent trading day between
    two complete sessions is not detectable without the exchange calendar.
    """
    missing: list[datetime] = []
    outside: list[datetime] = []
    times = [t.astimezone(IST) for t in bar_times_newest_first]
    slots_by_day: dict = {}

    def slots(day) -> tuple[datetime, ...]:
        if day not in slots_by_day:
            slots_by_day[day] = _session_slots(day, timeframe)
        return slots_by_day[day]

    for t in times:
        if t not in slots(t.date()):
            outside.append(t)
    for newer, older in zip(times, times[1:]):
        if newer in outside or older in outside:
            continue
        if newer.date() == older.date():
            day_slots = slots(newer.date())
            missing.extend(s for s in day_slots if older < s < newer)
        else:
            missing.extend(s for s in slots(older.date()) if s > older)
            missing.extend(s for s in slots(newer.date()) if s < newer)
    return sorted(missing, reverse=True), outside


def resolve_window(
    rows: Sequence[CanonicalRow],
    *,
    anchor: datetime,
    timeframe: str,
    versions_available: bool = True,
) -> list[InputCandleStatus]:
    """Statuses for a stored window (newest first) ending at `anchor`; gaps appear as MISSING entries."""
    anchor_ist = anchor.astimezone(IST)
    if not rows or rows[0].bar_time.astimezone(IST) != anchor_ist:
        return [InputCandleStatus(anchor_ist, STATUS_MISSING)]
    out = [classify_row(r, versions_available=versions_available) for r in rows]
    missing, outside = window_gaps([r.bar_time for r in rows], timeframe)
    if outside:
        out = [InputCandleStatus(s.bar_time, STATUS_OUT_OF_SESSION, s.raw) if s.bar_time in outside else s
               for s in out]
    out.extend(InputCandleStatus(t, STATUS_MISSING) for t in missing)
    return out


def display_state_for(row: CanonicalRow) -> str | None:
    """Settlement display state: SUPERSEDED when the shown raw value differs from the accepted value."""
    if row.state is None:
        return None
    accepted = row.canonical if row.canonical is not None else (row.settled if row.state == STATE_SETTLED else None)
    if row.state == STATE_SETTLED and accepted is not None and accepted.prices() != row.raw.prices():
        return DISPLAY_SUPERSEDED
    return row.state


def canonical_bars(
    statuses: Sequence[InputCandleStatus], *, symbol: str, exchange: str, timeframe: str
) -> tuple:
    """Chronological MarketBars built from canonical versions; raises if any input is not eligible."""
    from src.market_data.models import MarketBar

    if not statuses or not all(s.eligible for s in statuses):
        raise ValueError("canonical window contains ineligible candles")
    if timeframe not in TIMEFRAME_STEPS:
        raise ValueError(f"unsupported timeframe {timeframe!r}")
    out = []
    for s in sorted(statuses, key=lambda x: x.bar_time):
        c = s.canonical
        assert c is not None
        available = s.volume_status == "AVAILABLE"
        out.append(MarketBar(
            symbol=symbol, exchange=exchange, timeframe=timeframe, timestamp=s.bar_time.astimezone(IST),
            open=c.open, high=c.high, low=c.low, close=c.close,
            volume=int(c.volume) if available else 0,
            source=f"canonical_v{s.canonical_version}", is_complete=True, volume_status=s.volume_status,
        ))
    return tuple(out)


__all__ = [
    "BASIS_SETTLED_HISTORICAL",
    "CANONICAL_NOT_DEPLOYED",
    "CANONICAL_TABLE",
    "DISPLAY_SUPERSEDED",
    "REASON_INITIAL",
    "REASON_LATE_CORRECTION",
    "STATUS_CANONICAL_CONFLICT",
    "STATUS_CANONICAL_UNRESOLVED",
    "STATUS_MISSING",
    "STATUS_OUT_OF_SESSION",
    "STATUS_UNVERIFIED",
    "CanonicalRow",
    "CanonicalVersion",
    "InputCandleStatus",
    "canonical_bars",
    "classify_row",
    "display_state_for",
    "next_canonical_version",
    "resolve_window",
    "window_gaps",
]
