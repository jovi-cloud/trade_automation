"""Session ownership for a single OptionsLiveFeed + optional ticker lifecycle.

DeskRuntime never starts Kite and never owns the WebSocket. A continuous/session
layer owns one live feed, attaches at most one OptionsTickerLifecycle, and injects
``KiteOptionsFeed`` into DeskRuntime.

This module does not open live network connections. Live attach remains an
operator-approved step outside automated tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.desk_ops.feeds import KiteOptionsFeed


@dataclass
class OptionsFeedSession:
    """Owns one OptionsLiveFeed and optional ticker lifecycle for desk integration."""

    live_feed: Any
    lifecycle: Any | None = None
    ticker: Any | None = None
    desk_feed: KiteOptionsFeed = field(init=False)
    _shutdown: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        age = getattr(getattr(self.live_feed, "config", None), "max_quote_age_seconds", None)
        self.desk_feed = KiteOptionsFeed(self.live_feed, max_quote_age_seconds=age)

    @property
    def stopped(self) -> bool:
        return self._shutdown or bool(getattr(self.live_feed, "stopped", False))

    def attach_lifecycle(self, lifecycle: Any, ticker: Any | None = None) -> None:
        """Bind an already-constructed lifecycle (tests / approved live session)."""
        if self._shutdown:
            raise RuntimeError("cannot attach lifecycle after options feed session shutdown")
        self.lifecycle = lifecycle
        self.ticker = ticker

    def shutdown(self) -> None:
        """Fail-closed stop: lifecycle shutdown, then feed request_shutdown. Idempotent."""
        if self._shutdown:
            return
        self._shutdown = True
        if self.lifecycle is not None:
            shutdown = getattr(self.lifecycle, "shutdown", None)
            if callable(shutdown):
                shutdown()
        request_shutdown = getattr(self.live_feed, "request_shutdown", None)
        if callable(request_shutdown):
            request_shutdown(reason="options_feed_session_shutdown")

    def desk_options_feed(self) -> KiteOptionsFeed:
        """OptionsFeed adapter for DeskRuntime injection (same live buffer)."""
        return self.desk_feed
