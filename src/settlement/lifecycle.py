"""Pure candle settlement lifecycle derived from an append-only observation log.

Display never waits for settlement: the latest observation is always the display value.
Only historical observations taken at age >= policy.min_age_seconds count toward settlement.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Sequence

from src.settlement.policy import DEFAULT_POLICY, SettlementPolicy

STATE_PROVISIONAL = "PROVISIONAL"
STATE_SETTLEMENT_PENDING = "SETTLEMENT_PENDING"
STATE_SETTLED = "SETTLED"
STATE_SETTLEMENT_UNSTABLE = "SETTLEMENT_UNSTABLE"
STATE_CORRECTED = "CORRECTED"
ALL_STATES = (STATE_PROVISIONAL, STATE_SETTLEMENT_PENDING, STATE_SETTLED, STATE_SETTLEMENT_UNSTABLE, STATE_CORRECTED)

KIND_LIVE = "live"
KIND_HISTORICAL = "historical"
KIND_LEGACY = "legacy_snapshot"
_KINDS = (KIND_LIVE, KIND_HISTORICAL, KIND_LEGACY)

TIMEFRAME_STEPS = {"1m": timedelta(minutes=1), "5m": timedelta(minutes=5)}
# Matches NUMERIC(18,6) storage (PostgreSQL rounds half away from zero), so values compare
# identically before and after a database round trip.
PRICE_QUANTUM = Decimal("0.000001")


@dataclass(frozen=True)
class CandleKey:
    symbol: str
    timeframe: str
    bar_time: datetime

    def __post_init__(self) -> None:
        if self.timeframe not in TIMEFRAME_STEPS:
            raise ValueError(f"unsupported timeframe {self.timeframe!r}")
        if self.bar_time.tzinfo is None:
            raise ValueError("bar_time must be timezone-aware")
        t = self.bar_time
        if t.second or t.microsecond or (self.timeframe == "5m" and t.minute % 5):
            raise ValueError(f"bar_time {t.isoformat()} is not aligned to {self.timeframe}")

    @property
    def step(self) -> timedelta:
        return TIMEFRAME_STEPS[self.timeframe]

    @property
    def close_time(self) -> datetime:
        return self.bar_time + self.step


@dataclass(frozen=True)
class Ohlc:
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int = 0

    def __post_init__(self) -> None:
        for name in ("open", "high", "low", "close"):
            value = Decimal(str(getattr(self, name))).quantize(PRICE_QUANTUM, rounding=ROUND_HALF_UP)
            object.__setattr__(self, name, value)
        if self.high < self.low:
            raise ValueError("high must be >= low")

    def prices(self) -> tuple[Decimal, Decimal, Decimal, Decimal]:
        return (self.open, self.high, self.low, self.close)


@dataclass(frozen=True)
class CandleObservation:
    key: CandleKey
    ohlc: Ohlc
    observed_at: datetime
    source: str
    kind: str
    fetch_id: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in _KINDS:
            raise ValueError(f"unknown observation kind {self.kind!r}")
        if self.observed_at.tzinfo is None:
            raise ValueError("observed_at must be timezone-aware")

    @property
    def age_seconds(self) -> float:
        return (self.observed_at - self.key.close_time).total_seconds()


@dataclass(frozen=True)
class SettlementAssessment:
    key: CandleKey
    state: str
    display: Ohlc | None
    display_kind: str | None
    settled: Ohlc | None
    superseded: tuple[Ohlc, ...]
    age_seconds: float
    qualifying_observations: int
    disagreement_count: int
    correction_count: int
    verification_failures: int
    first_settled_at: datetime | None
    last_observed_at: datetime | None
    next_observation_due_at: datetime | None
    reason: str
    policy_fingerprint: str

    @property
    def eligible_for_qualification(self) -> bool:
        return self.state == STATE_SETTLED


def assess_candle(
    key: CandleKey,
    observations: Iterable[CandleObservation],
    *,
    now: datetime,
    policy: SettlementPolicy = DEFAULT_POLICY,
    verification_failures: int = 0,
) -> SettlementAssessment:
    obs = sorted(observations, key=lambda o: (o.observed_at, o.kind))
    for o in obs:
        if o.key != key:
            raise ValueError("observation belongs to a different candle")
    min_age = timedelta(seconds=policy.min_age_seconds)
    gap = timedelta(seconds=policy.min_observation_gap_seconds)
    age = (now - key.close_time).total_seconds()

    qualifying = [o for o in obs if o.kind == KIND_HISTORICAL and o.age_seconds >= policy.min_age_seconds]
    settled: Ohlc | None = None
    superseded: list[Ohlc] = []
    first_settled_at = None
    corrections = disagreements = post_settlement_disagreements = 0
    pending_correction = False
    run: list[CandleObservation] = []
    for o in qualifying:
        if run and o.ohlc.prices() == run[-1].ohlc.prices():
            if o.observed_at - run[-1].observed_at < gap:
                continue
            run.append(o)
        else:
            if run:
                disagreements += 1
                if settled is not None:
                    post_settlement_disagreements += 1
            run = [o]
        pending_correction = settled is not None and o.ohlc.prices() != settled.prices()
        if len(run) >= policy.required_matching_observations:
            if settled is None:
                settled, first_settled_at = o.ohlc, o.observed_at
            elif o.ohlc.prices() != settled.prices():
                superseded.append(settled)
                settled = o.ohlc
                corrections += 1
            pending_correction = False

    latest = obs[-1] if obs else None
    if age < policy.min_age_seconds:
        state, reason = STATE_PROVISIONAL, f"candle age {age:.0f}s below {policy.min_age_seconds}s"
    elif settled is not None and post_settlement_disagreements >= policy.unstable_after_disagreements:
        # Two matching observations are not permanent finality: repeated changes after settlement
        # withdraw the candle from qualification.
        state = STATE_SETTLEMENT_UNSTABLE
        reason = f"{post_settlement_disagreements} disagreeing historical observations after settlement"
    elif pending_correction:
        state, reason = STATE_CORRECTED, "historical value differs from settled value; awaiting re-confirmation"
    elif settled is not None:
        state, reason = STATE_SETTLED, f"{policy.required_matching_observations} identical historical observations"
    elif disagreements >= policy.unstable_after_disagreements:
        state, reason = STATE_SETTLEMENT_UNSTABLE, f"{disagreements} disagreeing historical observations"
    elif not qualifying:
        state = STATE_SETTLEMENT_PENDING
        reason = "awaiting historical observation" + (
            f" ({verification_failures} failed attempts)" if verification_failures else "")
    else:
        state, reason = STATE_SETTLEMENT_PENDING, "awaiting confirming historical observation"

    if state == STATE_SETTLED:
        due = None
    else:
        due = key.close_time + min_age
        if run:
            due = max(due, run[-1].observed_at + gap)

    return SettlementAssessment(
        key=key,
        state=state,
        display=latest.ohlc if latest else None,
        display_kind=latest.kind if latest else None,
        settled=settled,
        superseded=tuple(superseded),
        age_seconds=age,
        qualifying_observations=len(qualifying),
        disagreement_count=disagreements,
        correction_count=corrections,
        verification_failures=verification_failures,
        first_settled_at=first_settled_at,
        last_observed_at=latest.observed_at if latest else None,
        next_observation_due_at=due,
        reason=reason,
        policy_fingerprint=policy.fingerprint,
    )


def derive_5m_from_settled_1m(bucket: datetime, minutes: Sequence[SettlementAssessment]) -> Ohlc | None:
    """5m candle from five SETTLED 1m candles covering [bucket, bucket+5m); None otherwise."""
    want = [bucket + timedelta(minutes=i) for i in range(5)]
    by_time = {a.key.bar_time: a for a in minutes if a.key.timeframe == "1m"}
    if any(t not in by_time or by_time[t].state != STATE_SETTLED for t in want):
        return None
    parts = [by_time[t].settled for t in want]
    return Ohlc(
        open=parts[0].open,
        high=max(p.high for p in parts),
        low=min(p.low for p in parts),
        close=parts[-1].close,
        volume=sum(p.volume for p in parts),
    )
