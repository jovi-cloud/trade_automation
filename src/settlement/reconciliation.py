"""Settlement reconciliation: verifies the candles stored in market_bars against timed historical fetches.

Runs beside the collector's reconciler (which keeps sole ownership of market_bars) and writes only the
migration-012 tables through its store. Display never waits for this: market_bars is shown immediately.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Iterable, Mapping, Protocol, Sequence

from src.settlement.canonical import CanonicalVersion, next_canonical_version
from src.settlement.lifecycle import (
    KIND_LEGACY,
    KIND_LIVE,
    STATE_SETTLED,
    CandleKey,
    CandleObservation,
    Ohlc,
    SettlementAssessment,
)
from src.settlement.policy import DEFAULT_POLICY, SettlementPolicy
from src.settlement.verifier import (
    FailureRecord,
    HistoricalFetcher,
    InMemoryObservationStore,
    SettlementFetchFatal,
    SettlementVerifier,
)

HISTORICAL_BAR_SOURCE = "kite_historical"
# Bars per timeframe kept under verification: covers the engine's 60-candle inputs with margin.
DEFAULT_WINDOWS: Mapping[str, int] = {"1m": 450, "5m": 150}
LOOKBACK = timedelta(days=10)


@dataclass(frozen=True)
class StoredBar:
    bar_time: datetime
    ohlc: Ohlc
    source: str


def assessment_signature(a: SettlementAssessment) -> tuple:
    settled = a.settled.prices() if a.settled is not None else None
    return (a.state, settled, a.correction_count, a.disagreement_count, a.verification_failures,
            a.qualifying_observations)


class SettlementStore(Protocol):
    def append(self, obs: CandleObservation) -> bool: ...
    def append_failure(self, record: FailureRecord) -> None: ...
    def observations(self, key: CandleKey) -> tuple[CandleObservation, ...]: ...
    def failures(self, key: CandleKey) -> tuple[FailureRecord, ...]: ...
    def hydrate(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> None: ...
    def read_market_bars(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> list[StoredBar]: ...
    def persisted_signature(self, key: CandleKey) -> tuple | None: ...
    def canonical_pending(self, a: SettlementAssessment) -> bool: ...
    def record_assessment(self, a: SettlementAssessment, previous: tuple | None, *, now: datetime) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


class InMemorySettlementStore(InMemoryObservationStore):
    """Dry-run / test store with the same contract as the PostgreSQL store; nothing leaves the process."""

    def __init__(
        self, bars: Mapping[tuple[str, str], Sequence[StoredBar]] | None = None, *, canonical_enabled: bool = True
    ) -> None:
        super().__init__()
        self.bars: dict[tuple[str, str], list[StoredBar]] = {k: list(v) for k, v in (bars or {}).items()}
        self.settlement: dict[CandleKey, tuple] = {}
        self.events: list[tuple[CandleKey, str | None, str, tuple | None, datetime]] = []
        self.versions: dict[CandleKey, list[CanonicalVersion]] = {}
        self.canonical_enabled = canonical_enabled
        self.commits = 0

    def canonical_current(self, key: CandleKey) -> CanonicalVersion | None:
        history = self.versions.get(key)
        return history[-1] if history else None

    def canonical_pending(self, a: SettlementAssessment) -> bool:
        return self.canonical_enabled and next_canonical_version(
            a, self.canonical_current(a.key), now=a.key.close_time) is not None

    def hydrate(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> None:
        return None

    def read_market_bars(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> list[StoredBar]:
        return [b for b in self.bars.get((symbol, timeframe), []) if start <= b.bar_time < end]

    def persisted_signature(self, key: CandleKey) -> tuple | None:
        return self.settlement.get(key)

    def record_assessment(self, a: SettlementAssessment, previous: tuple | None, *, now: datetime) -> None:
        sig = assessment_signature(a)
        self.settlement[a.key] = sig
        if previous is None or previous[0] != sig[0] or previous[1] != sig[1]:
            self.events.append((a.key, previous[0] if previous else None, a.state, sig[1], now))
        if self.canonical_enabled:
            raw = next((b for b in self.bars.get((a.key.symbol, a.key.timeframe), [])
                        if b.bar_time == a.key.bar_time), None)
            version = next_canonical_version(
                a, self.canonical_current(a.key), now=now,
                raw=raw.ohlc if raw else None, raw_source=raw.source if raw else None)
            if version is not None:
                self.versions.setdefault(a.key, []).append(version)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        return None


@dataclass
class CycleReport:
    started_at: datetime
    candidates: int = 0
    snapshots_recorded: int = 0
    states: dict[str, int] = field(default_factory=dict)
    changed: int = 0
    backoff_requested: bool = False
    recheck: bool = False

    def summary(self) -> dict:
        return {
            "started_at": self.started_at.isoformat(), "candidates": self.candidates,
            "snapshots_recorded": self.snapshots_recorded, "states": dict(sorted(self.states.items())),
            "changed": self.changed, "backoff_requested": self.backoff_requested, "recheck": self.recheck,
        }


class SettlementReconciler:
    def __init__(
        self,
        *,
        store: SettlementStore,
        fetcher: HistoricalFetcher,
        clock: Callable[[], datetime],
        policy: SettlementPolicy = DEFAULT_POLICY,
        symbol: str = "NIFTY",
        windows: Mapping[str, int] = DEFAULT_WINDOWS,
    ) -> None:
        self._store = store
        self._clock = clock
        self._symbol = symbol
        self._windows = dict(windows)
        self.verifier = SettlementVerifier(fetcher, store, policy=policy, clock=clock)  # type: ignore[arg-type]

    def _candidates(self, timeframe: str, now: datetime) -> list[tuple[CandleKey, StoredBar]]:
        bars = self._store.read_market_bars(self._symbol, timeframe, now - LOOKBACK, now)
        out = []
        for b in bars:
            try:
                key = CandleKey(self._symbol, timeframe, b.bar_time)
            except ValueError:
                continue
            if key.close_time <= now:
                out.append((key, b))
        return out[-self._windows[timeframe]:]

    def _snapshot(self, key: CandleKey, bar: StoredBar, now: datetime) -> bool:
        """Record the market_bars value as a non-qualifying observation whenever it changes."""
        kind = KIND_LEGACY if bar.source == HISTORICAL_BAR_SOURCE else KIND_LIVE
        source = f"market_bars:{bar.source}"
        prior = [o for o in self._store.observations(key) if o.kind in (KIND_LIVE, KIND_LEGACY)]
        if prior and prior[-1].ohlc.prices() == bar.ohlc.prices() and prior[-1].source == source:
            return False
        return self._store.append(CandleObservation(key, bar.ohlc, now, source, kind))

    def run_cycle(self, *, recheck_settled: bool = False) -> CycleReport:
        now = self._clock()
        report = CycleReport(started_at=now, recheck=recheck_settled)
        keys: list[CandleKey] = []
        try:
            for timeframe in self._windows:
                cands = self._candidates(timeframe, now)
                if not cands:
                    continue
                self._store.hydrate(self._symbol, timeframe, cands[0][0].bar_time, cands[-1][0].close_time)
                for key, bar in cands:
                    report.snapshots_recorded += int(self._snapshot(key, bar, now))
                keys.extend(k for k, _ in cands)
            report.candidates = len(keys)
            assessments = self.verifier.verify(keys, include_settled=recheck_settled)
            report.backoff_requested = self.verifier.backoff_requested
            report.changed = self._persist(assessments.values(), now)
            for a in assessments.values():
                report.states[a.state] = report.states.get(a.state, 0) + 1
        except SettlementFetchFatal:
            # Observations and failures recorded before the session expired are kept.
            self._persist((self.verifier.assess(k) for k in keys), now)
            self._store.commit()
            raise
        except BaseException:
            self._store.rollback()
            raise
        self._store.commit()
        return report

    def _persist(self, assessments: Iterable[SettlementAssessment], now: datetime) -> int:
        changed = 0
        for a in assessments:
            previous = self._store.persisted_signature(a.key)
            if previous == assessment_signature(a) and not self._store.canonical_pending(a):
                continue
            self._store.record_assessment(a, previous, now=now)
            changed += 1
        return changed

    def recover(self) -> bool:
        """After a failed cycle: let the store reconnect a lost connection (re-taking the worker lock)."""
        recover = getattr(self._store, "recover", None)
        return bool(recover()) if callable(recover) else False

    def all_settled(self) -> bool:
        now = self._clock()
        for timeframe in self._windows:
            for key, _ in self._candidates(timeframe, now):
                if self.verifier.assess(key).state != STATE_SETTLED:
                    return False
        return True
