"""Settlement verification service over an append-only observation store.

The fetcher is injected (production: a read-only Kite historical adapter, F1-B wiring pending approval).
Requests are always boundary-aligned: Kite anchors candles to the request start.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Iterable, Mapping, Protocol, Sequence
from uuid import uuid4

from src.settlement.lifecycle import (
    KIND_HISTORICAL,
    KIND_LIVE,
    STATE_SETTLED,
    CandleKey,
    CandleObservation,
    Ohlc,
    SettlementAssessment,
    assess_candle,
)
from src.settlement.policy import DEFAULT_POLICY, SettlementPolicy


class HistoricalFetcher(Protocol):
    def fetch(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> Mapping[datetime, Ohlc]:
        """Return bar_time -> OHLC for complete candles in [start, end)."""


class SettlementFetchError(Exception):
    """A historical fetch failed; recorded against every requested candle, which stays unsettled."""


class SettlementFetchBackoff(SettlementFetchError):
    """Rate limit or network failure after retries: recorded, and the caller should back off."""


class SettlementFetchFatal(SettlementFetchError):
    """Session expired or credentials unusable: recorded, then re-raised so the worker stops."""


@dataclass(frozen=True)
class FailureRecord:
    key: CandleKey
    at: datetime
    reason: str


class InMemoryObservationStore:
    """Append-only: observations and failures are never modified or removed."""

    def __init__(self) -> None:
        self._obs: dict[CandleKey, list[CandleObservation]] = defaultdict(list)
        self._seen: set[tuple] = set()
        self._failures: dict[CandleKey, list[FailureRecord]] = defaultdict(list)

    def append(self, obs: CandleObservation) -> bool:
        ident = (obs.key, obs.observed_at, obs.source)
        if ident in self._seen:
            return False
        self._seen.add(ident)
        self._obs[obs.key].append(obs)
        return True

    def append_failure(self, record: FailureRecord) -> None:
        self._failures[record.key].append(record)

    def observations(self, key: CandleKey) -> tuple[CandleObservation, ...]:
        return tuple(self._obs.get(key, ()))

    def failures(self, key: CandleKey) -> tuple[FailureRecord, ...]:
        return tuple(self._failures.get(key, ()))


class SettlementVerifier:
    HISTORICAL_SOURCE = "kite_historical"

    def __init__(
        self,
        fetcher: HistoricalFetcher,
        store: InMemoryObservationStore,
        *,
        policy: SettlementPolicy = DEFAULT_POLICY,
        clock: Callable[[], datetime],
    ) -> None:
        self._fetcher = fetcher
        self._store = store
        self._policy = policy
        self._clock = clock
        self.backoff_requested = False

    @property
    def policy(self) -> SettlementPolicy:
        return self._policy

    def record_live(self, key: CandleKey, ohlc: Ohlc, *, source: str = "kite_websocket",
                    observed_at: datetime | None = None) -> None:
        self._store.append(CandleObservation(key, ohlc, observed_at or self._clock(), source, KIND_LIVE))

    def assess(self, key: CandleKey) -> SettlementAssessment:
        return assess_candle(
            key,
            self._store.observations(key),
            now=self._clock(),
            policy=self._policy,
            verification_failures=len(self._store.failures(key)),
        )

    def due(self, keys: Iterable[CandleKey], *, include_settled: bool = False) -> list[CandleKey]:
        """Keys needing an observation now. include_settled re-observes SETTLED candles (late corrections)."""
        now = self._clock()
        gap = timedelta(seconds=self._policy.min_observation_gap_seconds)
        out = []
        for key in keys:
            a = self.assess(key)
            if a.state == STATE_SETTLED:
                last = max((o.observed_at for o in self._store.observations(key) if o.kind == KIND_HISTORICAL),
                           default=None)
                if include_settled and (last is None or now >= last + gap):
                    out.append(key)
            elif a.next_observation_due_at is not None and now >= a.next_observation_due_at:
                out.append(key)
        return out

    def verify(
        self, keys: Sequence[CandleKey], *, include_settled: bool = False
    ) -> dict[CandleKey, SettlementAssessment]:
        """Fetch one historical observation for every due key; failures leave candles unsettled.

        SettlementFetchFatal is re-raised after recording; other fetch errors are recorded and set
        `backoff_requested` when they are SettlementFetchBackoff.
        """
        self.backoff_requested = False
        groups: dict[tuple[str, str], list[CandleKey]] = defaultdict(list)
        for key in self.due(keys, include_settled=include_settled):
            groups[(key.symbol, key.timeframe)].append(key)
        for (symbol, timeframe), members in groups.items():
            # CandleKey enforces boundary alignment, so the request start is aligned.
            start = min(k.bar_time for k in members)
            end = max(k.close_time for k in members)
            fetch_id = uuid4().hex
            requested_at = self._clock()
            try:
                rows = self._fetcher.fetch(symbol, timeframe, start, end)
            except Exception as exc:  # noqa: BLE001 - recorded, never settles
                at = self._clock()
                for k in members:
                    self._store.append_failure(FailureRecord(k, at, f"fetch_error:{type(exc).__name__}"))
                if isinstance(exc, SettlementFetchFatal):
                    raise
                if isinstance(exc, SettlementFetchBackoff):
                    self.backoff_requested = True
                continue
            # The response may reflect any moment between request start and response, so the start of
            # the successful attempt is the conservative (youngest-age) observation time.
            attempt_start = getattr(self._fetcher, "last_request_started_at", None)
            observed_at = attempt_start if isinstance(attempt_start, datetime) and attempt_start >= requested_at \
                else requested_at
            for k in members:
                ohlc = rows.get(k.bar_time) if isinstance(rows, Mapping) else None
                if ohlc is None or k.close_time > observed_at:
                    self._store.append_failure(FailureRecord(k, observed_at, "missing_from_response"))
                    continue
                self._store.append(
                    CandleObservation(k, ohlc, observed_at, self.HISTORICAL_SOURCE, KIND_HISTORICAL, fetch_id)
                )
        return {k: self.assess(k) for k in keys}


__all__ = [
    "FailureRecord",
    "HistoricalFetcher",
    "InMemoryObservationStore",
    "SettlementFetchBackoff",
    "SettlementFetchError",
    "SettlementFetchFatal",
    "SettlementVerifier",
]
