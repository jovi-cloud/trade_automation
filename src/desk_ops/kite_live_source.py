"""Continuous PAPER observation source backed by live Kite NIFTY options quotes.

Imports leaf Kite market-data modules only. Does not place orders, open PostgreSQL,
or print secrets. Origin is always KITE_LIVE.

Construction is refused under the Kite data policy: Kite live data must not be used for
paper or simulated trading. The class is retained only so existing imports resolve.
"""

from __future__ import annotations

from datetime import datetime
from typing import Iterator

from src.desk_ops.replay import (
    POLL_AVAILABLE,
    POLL_EXHAUSTED,
    POLL_WAITING,
    MarketObservation,
    PollResult,
)
from src.integrations.kite.option_quotes import ORIGIN_KITE_LIVE
from src.integrations.kite.options_live_feed import FEED_CONNECTED, OptionsLiveFeed
from src.market_data.data_policy import refuse_kite_in_simulation


class KiteLiveObservationSource:
    """Poll validated live option observations for the continuous PAPER controller."""

    def __init__(self, feed: OptionsLiveFeed, *, open_symbol_provider=None) -> None:
        refuse_kite_in_simulation(ORIGIN_KITE_LIVE, context="KiteLiveObservationSource")
        self.feed = feed
        # When set, mark path requests the open PAPER contract only (M14).
        self._open_symbol_provider = open_symbol_provider
        self._cursor_time: datetime | None = None
        self._exhausted = False

    def bind_open_symbol_provider(self, provider) -> None:
        """Bind a callable returning the open trade symbol or None when flat."""
        self._open_symbol_provider = provider

    @property
    def origin(self) -> str:
        return ORIGIN_KITE_LIVE

    @property
    def recorded_market_data(self) -> bool:
        return False

    def __iter__(self) -> Iterator[MarketObservation]:
        return iter(())

    def load(self) -> tuple[MarketObservation, ...]:
        return ()

    def seek_after(self, at: datetime) -> int:
        if at.tzinfo is None:
            raise ValueError("resume time must be timezone-aware")
        self._cursor_time = at
        return 0

    def poll(self, as_of: datetime) -> PollResult:
        if as_of.tzinfo is None:
            raise ValueError("replay clock must be timezone-aware")
        if self._exhausted:
            return PollResult(POLL_EXHAUSTED)
        health = self.feed.health(as_of)
        # Wait while disconnected, reconnecting, or subscriptions not restored.
        # Stale/invalid quotes are rejected inside latest_valid_observation.
        if (
            health.state != FEED_CONNECTED
            or not health.subscriptions_restored
            or health.reconnect_exhausted
        ):
            return PollResult(POLL_WAITING)
        open_symbol = None
        if self._open_symbol_provider is not None:
            open_symbol = self._open_symbol_provider()
        observation = self.feed.latest_valid_observation(as_of, tradingsymbol=open_symbol)
        if observation is None:
            return PollResult(POLL_WAITING)
        if self._cursor_time is not None and observation.at <= self._cursor_time:
            return PollResult(POLL_WAITING)
        self._cursor_time = observation.at
        return PollResult(POLL_AVAILABLE, observation)

    def mark_exhausted(self) -> None:
        """Deterministic test termination when no further live ticks will arrive."""
        self._exhausted = True
