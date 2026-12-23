"""Provider-independent feed interfaces for the NIFTY desk.

Two streams: the NIFTY underlying (candles and last price) and NIFTY options (chain
snapshots with quotes and contract metadata). Every value carries a timestamp, and
freshness is judged against an explicit bound. A missing timestamp is UNKNOWN, never fresh.

Adapters here: synthetic feeds for offline tests, a wrapper around the existing
historical MarketDataProvider, and a Kite options adapter that is prepared but refuses
to connect until live authentication is approved for Monday.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, Sequence

from src.market_data.models import MarketBar
from src.options_engine.engine import ChainRow

FEED_CONNECTED = "CONNECTED"
FEED_DISCONNECTED = "DISCONNECTED"
FEED_UNKNOWN = "UNKNOWN"


class KiteNotEnabledError(RuntimeError):
    """Raised by the Kite adapter until live authentication is explicitly approved."""


@dataclass(frozen=True)
class FeedStatus:
    name: str
    state: str
    last_update: datetime | None
    detail: str = ""


@dataclass(frozen=True)
class OptionsChainSnapshot:
    as_of: datetime | None
    spot: object | None  # Decimal or None when unavailable
    rows: tuple[ChainRow, ...] = field(default_factory=tuple)


def age_seconds(ts: datetime | None, now: datetime) -> float | None:
    """Seconds since ts, or None when the timestamp is unknown. Never treats unknown as zero."""
    if ts is None or ts.tzinfo is None or now.tzinfo is None:
        return None
    return (now - ts).total_seconds()


def is_fresh(ts: datetime | None, now: datetime, max_age_seconds: int | None) -> bool | None:
    """True/False against an explicit bound, None when the bound or the timestamp is unknown."""
    if max_age_seconds is None:
        return None
    age = age_seconds(ts, now)
    if age is None:
        return None
    return age <= max_age_seconds


class UnderlyingFeed(Protocol):
    def latest_bars(self, now: datetime, count: int) -> Sequence[MarketBar]: ...
    def status(self, now: datetime) -> FeedStatus: ...


class OptionsFeed(Protocol):
    def snapshot(self, now: datetime) -> OptionsChainSnapshot: ...
    def status(self, now: datetime) -> FeedStatus: ...


class SyntheticUnderlyingFeed:
    """Scripted NIFTY bars. Only bars completed by `now` are returned, so it cannot leak the future."""

    name = "synthetic_underlying"

    def __init__(self, bars: Sequence[MarketBar]) -> None:
        self._bars = list(bars)
        self._connected = True

    def interrupt(self) -> None:
        self._connected = False

    def restore(self) -> None:
        self._connected = True

    def latest_bars(self, now: datetime, count: int) -> list[MarketBar]:
        if not self._connected:
            return []
        visible = [b for b in self._bars if b.timestamp <= now and b.is_complete]
        return visible[-count:]

    def status(self, now: datetime) -> FeedStatus:
        visible = [b for b in self._bars if b.timestamp <= now]
        last = visible[-1].timestamp if visible else None
        state = FEED_CONNECTED if self._connected else FEED_DISCONNECTED
        return FeedStatus(self.name, state, last, "" if self._connected else "interrupted")


class SyntheticOptionsFeed:
    """Scripted option chain snapshots keyed by as_of time."""

    name = "synthetic_options"

    def __init__(self, snapshots: Sequence[OptionsChainSnapshot]) -> None:
        self._snapshots = sorted(snapshots, key=lambda s: s.as_of or datetime.min)
        self._connected = True

    def interrupt(self) -> None:
        self._connected = False

    def restore(self) -> None:
        self._connected = True

    def snapshot(self, now: datetime) -> OptionsChainSnapshot:
        if not self._connected:
            return OptionsChainSnapshot(as_of=None, spot=None, rows=())
        visible = [s for s in self._snapshots if s.as_of is not None and s.as_of <= now]
        return visible[-1] if visible else OptionsChainSnapshot(as_of=None, spot=None, rows=())

    def status(self, now: datetime) -> FeedStatus:
        snap = self.snapshot(now)
        state = FEED_CONNECTED if self._connected else FEED_DISCONNECTED
        return FeedStatus(self.name, state, snap.as_of, "" if self._connected else "interrupted")


class HistoricalUnderlyingFeed:
    """Adapter over the existing MarketDataProvider protocol (historical or synthetic provider)."""

    name = "historical_underlying"

    def __init__(self, provider, symbol: str, timeframe: str) -> None:
        self._provider = provider
        self._symbol = symbol
        self._timeframe = timeframe

    _STEP_MINUTES = {"1m": 1, "5m": 5}

    def latest_bars(self, now: datetime, count: int) -> list[MarketBar]:
        from datetime import timedelta

        if self._timeframe not in self._STEP_MINUTES:
            raise ValueError(f"unsupported timeframe {self._timeframe!r}")
        start = now - timedelta(minutes=self._STEP_MINUTES[self._timeframe] * (count + 1))
        bars = self._provider.get_historical_bars(self._symbol, self._timeframe, start, now)
        visible = [b for b in bars if b.is_complete and b.timestamp <= now]
        return list(visible)[-count:]

    def status(self, now: datetime) -> FeedStatus:
        bars = self.latest_bars(now, 1)
        last = bars[-1].timestamp if bars else None
        return FeedStatus(self.name, FEED_CONNECTED if bars else FEED_UNKNOWN, last, "")


class KiteOptionsFeed:
    """Desk OptionsFeed adapter for Kite NIFTY options.

    Builds OptionsChainSnapshot from an injected OptionsLiveFeed (S7 / M13).
    O4 approved: multiplier Decimal("1"); lot_size/tick_size from NFO metadata.
    Market-data only — no orders, no journal writes, no second Kite client.
    Does not own the WebSocket; bind an OptionsLiveFeed owned by the session.
    """

    name = "kite_options"

    def __init__(self, live_feed=None, *, max_quote_age_seconds: int | None = None) -> None:
        self._live = live_feed
        # Optional desk-config age bound for assess(); when None, assess uses live feed config.
        self._max_quote_age_seconds = max_quote_age_seconds
        self._last_assessment = None

    def bind(self, live_feed) -> None:
        """Attach or replace the live options buffer used for snapshot assembly."""
        self._live = live_feed
        self._last_assessment = None

    @property
    def live_feed(self):
        return self._live

    def assess(self, now: datetime, *, max_quote_age_seconds: int | None = None):
        """Fail-closed market-data assessment for DeskRuntime (explicit reason codes)."""
        from src.desk_ops.options_market_gate import assess_live_options_market

        age_bound = max_quote_age_seconds
        if age_bound is None:
            age_bound = self._max_quote_age_seconds
        if age_bound is None and self._live is not None:
            age_bound = getattr(getattr(self._live, "config", None), "max_quote_age_seconds", None)
        assessment = assess_live_options_market(
            self._live,
            now,
            max_quote_age_seconds=age_bound,
        )
        self._last_assessment = assessment
        return assessment

    def last_assessment(self):
        return self._last_assessment

    def snapshot(self, now: datetime) -> OptionsChainSnapshot:
        """Return a validated snapshot or an empty fail-closed snapshot.

        Prefer ``assess()`` in DeskRuntime so rejection reasons are explicit.
        """
        assessment = self.assess(now)
        if assessment.allowed and assessment.snapshot is not None:
            return assessment.snapshot
        return OptionsChainSnapshot(as_of=None, spot=None, rows=())

    def status(self, now: datetime) -> FeedStatus:
        assessment = self.assess(now)
        if self._live is None:
            return FeedStatus(self.name, FEED_UNKNOWN, None, assessment.reason_detail)
        if assessment.reason_code.endswith("DISCONNECTED") or assessment.reason_code.endswith("SHUTDOWN"):
            return FeedStatus(
                self.name,
                FEED_DISCONNECTED,
                None,
                f"{assessment.reason_code}: {assessment.reason_detail}",
            )
        if assessment.allowed:
            return FeedStatus(self.name, FEED_CONNECTED, assessment.snapshot_as_of, "")
        # Connected/degraded transport with incomplete chain is not trading-ready.
        return FeedStatus(
            self.name,
            FEED_UNKNOWN,
            assessment.snapshot_as_of,
            f"{assessment.reason_code}: {assessment.reason_detail}",
        )
