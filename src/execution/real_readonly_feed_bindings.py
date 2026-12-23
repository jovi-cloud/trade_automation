"""Bind genuine feed + collector health sources for REAL read-only host (R1.6).

Does not open WebSockets or start the collector. Accepts already-constructed
feed objects (same instances PAPER would use) to avoid duplicate market-data
connections. Builds ``CollectorStatusSource`` with trustworthy process liveness.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any, Sequence

from src.desk_ops.feeds import FEED_CONNECTED, FEED_DISCONNECTED, FEED_UNKNOWN, FeedStatus, KiteOptionsFeed
from src.desk_ops.health import CollectorStatusSource, collector_view_for
from src.execution.collector_liveness import CollectorLivenessProbe
from src.execution.real_operator import RealOperatorHealthBindings
from src.market_data.models import MarketBar


class FeedBindingError(RuntimeError):
    """Feed / collector health binding refused (fail closed)."""


@dataclass(frozen=True)
class FeedHealthSnapshot:
    """Non-secret feed + collector evidence for unified host status."""

    underlying_state: str | None
    options_state: str | None
    options_allowed: bool | None
    collector_state: str | None
    collector_evidence: str | None
    collector_process: str | None
    liveness: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "underlying_feed_state": self.underlying_state,
            "options_feed_state": self.options_state,
            "options_feed_allowed": self.options_allowed,
            "collector_state": self.collector_state,
            "collector_evidence": self.collector_evidence,
            "collector_process": self.collector_process,
            "collector_liveness": self.liveness,
        }


@dataclass
class RealReadOnlyFeedBundle:
    """Held references to genuine (or test-injected) health sources."""

    underlying_feed: Any
    options_feed: Any
    collector_source: CollectorStatusSource
    liveness_probe: CollectorLivenessProbe
    max_collector_evidence_age_seconds: int | None = None
    options_session: Any | None = None  # OptionsFeedSession if owned for shutdown
    connect: Any | None = None  # deferred connect callable; never auto-invoked by binder
    detail: str = ""

    def as_health_bindings(self) -> RealOperatorHealthBindings:
        return RealOperatorHealthBindings(
            collector_source=self.collector_source,
            underlying_feed=self.underlying_feed,
            options_feed=self.options_feed,
            max_collector_evidence_age_seconds=self.max_collector_evidence_age_seconds,
        )

    def observe_feed_health(self, now) -> FeedHealthSnapshot:
        from datetime import datetime

        if not isinstance(now, datetime) or now.tzinfo is None:
            raise ValueError("now must be timezone-aware")

        u_state = None
        try:
            u_status = self.underlying_feed.status(now)
            u_state = getattr(u_status, "state", None)
        except Exception:  # noqa: BLE001
            u_state = "STATUS_ERROR"

        o_state = None
        o_allowed = None
        assess = getattr(self.options_feed, "assess", None)
        if callable(assess):
            try:
                assessment = assess(now)
                o_allowed = bool(getattr(assessment, "allowed", False))
                o_state = "ALLOWED" if o_allowed else "NOT_ALLOWED"
            except Exception:  # noqa: BLE001
                o_state = "ASSESS_ERROR"
                o_allowed = False
        else:
            try:
                o_status = self.options_feed.status(now)
                o_state = getattr(o_status, "state", None)
                o_allowed = o_state == FEED_CONNECTED
            except Exception:  # noqa: BLE001
                o_state = "STATUS_ERROR"
                o_allowed = False

        live = self.liveness_probe.report()
        view = collector_view_for(
            self.collector_source,
            now,
            max_age_seconds=self.max_collector_evidence_age_seconds,
        )
        return FeedHealthSnapshot(
            underlying_state=None if u_state is None else str(u_state),
            options_state=None if o_state is None else str(o_state),
            options_allowed=o_allowed,
            collector_state=view.state,
            collector_evidence=view.evidence,
            collector_process=view.process,
            liveness=live.to_dict(),
        )

    def shutdown_feeds(self) -> None:
        """Shutdown options session if this bundle owns one. Never touches collector."""
        if self.options_session is not None:
            shutdown = getattr(self.options_session, "shutdown", None)
            if callable(shutdown):
                shutdown()


@dataclass
class _BufferedUnderlyingFeed:
    """Minimal underlying feed mirror of PAPER BufferedUnderlyingFeed (no desk_ops import cycle)."""

    name: str = "underlying"
    max_age_seconds: int | None = None
    _bars: list[MarketBar] = field(default_factory=list)
    _connected: bool = True

    def push_completed_bars(self, bars: Sequence[MarketBar]) -> None:
        self._bars.extend(list(bars))

    def latest_bars(self, now, count: int = 1):
        if not self._connected:
            return []
        visible = [b for b in self._bars if b.timestamp <= now and b.is_complete]
        return visible[-count:]

    def status(self, now) -> FeedStatus:
        if not self._connected:
            return FeedStatus(self.name, FEED_DISCONNECTED, None, "interrupted")
        bars = self.latest_bars(now, 1)
        if not bars:
            return FeedStatus(self.name, FEED_UNKNOWN, None, "no_completed_bars")
        last = bars[-1]
        # Freshness from candle completion for Nm bars: open + N minutes.
        completed = last.timestamp
        if last.timeframe.endswith("m"):
            try:
                minutes = int(last.timeframe[:-1])
                completed = last.timestamp + timedelta(minutes=minutes)
            except ValueError:
                completed = last.timestamp
        if self.max_age_seconds is not None and now.tzinfo is not None and completed.tzinfo is not None:
            age = (now - completed).total_seconds()
            if age > self.max_age_seconds:
                return FeedStatus(self.name, FEED_UNKNOWN, completed, "underlying_stale")
        return FeedStatus(self.name, FEED_CONNECTED, completed, "")


def bind_underlying_from_completed_bars(
    bars: Sequence[MarketBar],
    *,
    max_age_seconds: int | None,
) -> Any:
    """Build an in-memory underlying feed from completed bars (PAPER-compatible shape)."""
    if bars is None:
        raise FeedBindingError("underlying_bars_required")
    feed = _BufferedUnderlyingFeed(max_age_seconds=max_age_seconds)
    feed.push_completed_bars(list(bars))
    return feed


def bind_options_desk_feed(live_or_desk_feed: Any) -> Any:
    """Accept OptionsLiveFeed, KiteOptionsFeed, or OptionsFeedSession.desk_feed."""
    if live_or_desk_feed is None:
        raise FeedBindingError("options_feed_required")
    if isinstance(live_or_desk_feed, KiteOptionsFeed):
        return live_or_desk_feed
    desk_fn = getattr(live_or_desk_feed, "desk_options_feed", None)
    if callable(desk_fn):
        return desk_fn()
    # Already a desk-ready feed (has assess, no live snapshot buffer).
    if hasattr(live_or_desk_feed, "assess") and not hasattr(live_or_desk_feed, "snapshot"):
        return live_or_desk_feed
    # OptionsLiveFeed-like: wrap without owning connect.
    if hasattr(live_or_desk_feed, "snapshot"):
        age = getattr(getattr(live_or_desk_feed, "config", None), "max_quote_age_seconds", None)
        return KiteOptionsFeed(live_or_desk_feed, max_quote_age_seconds=age)
    if hasattr(live_or_desk_feed, "status") or hasattr(live_or_desk_feed, "assess"):
        return live_or_desk_feed
    raise FeedBindingError("options_feed_unusable")


def compose_feed_bundle(
    *,
    underlying_feed: Any,
    options_feed: Any,
    collector_status_log: Path | str,
    liveness_probe: CollectorLivenessProbe,
    max_collector_evidence_age_seconds: int | None,
    options_session: Any | None = None,
    connect: Any | None = None,
) -> RealReadOnlyFeedBundle:
    """Wire genuine sources into a bundle. Does not connect transports."""
    if underlying_feed is None:
        raise FeedBindingError("underlying_feed_required")
    if options_feed is None:
        raise FeedBindingError("options_feed_required")
    if collector_status_log is None:
        raise FeedBindingError("collector_status_log_required")
    if liveness_probe is None:
        raise FeedBindingError("liveness_probe_required")

    desk_options = bind_options_desk_feed(options_feed)
    collector = CollectorStatusSource(
        status_log_path=Path(collector_status_log),
        process_alive=liveness_probe.process_alive,
    )
    return RealReadOnlyFeedBundle(
        underlying_feed=underlying_feed,
        options_feed=desk_options,
        collector_source=collector,
        liveness_probe=liveness_probe,
        max_collector_evidence_age_seconds=max_collector_evidence_age_seconds,
        options_session=options_session,
        connect=connect,
        detail="feed_bundle_composed",
    )
