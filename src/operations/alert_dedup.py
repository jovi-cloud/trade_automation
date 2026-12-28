"""Transition-based alert emission for the collector supervisor (M4.1).

``OperationalFeedMonitor`` re-emits SESSION_EXPIRED / FEED_DISCONNECTED / FEED_STALE /
DATABASE_UNAVAILABLE on every 5 s poll while a condition persists (observed: 3,004
SESSION_EXPIRED and 1,341 FEED_DISCONNECTED records in one morning). ``DedupAlertManager`` keeps
the monitor unchanged and filters at the alert-manager boundary instead:

* the first occurrence of a condition (an *episode*) is delivered immediately;
* repeats inside the episode are suppressed and counted;
* a low-rate reminder carrying the suppressed count is delivered every ``reminder_seconds``;
* an episode ends when the condition has not been reported for ``episode_gap_seconds`` or a
  matching recovery event is emitted; the next occurrence is then a new episode.

Event-style alerts (restarts, recoveries, session open/close) are never suppressed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from src.monitoring.alerts import (
    ALERT_COLLECTOR_RECOVERY_SUCCEEDED,
    ALERT_DATA_RECONCILIATION_INCOMPLETE,
    ALERT_DATA_RECONCILIATION_RECOVERED,
    ALERT_DATABASE_RECOVERED,
    ALERT_DATABASE_UNAVAILABLE,
    ALERT_FEED_DISCONNECTED,
    ALERT_FEED_STALE,
    ALERT_SESSION_EXPIRED,
    AlertDeliveryResult,
    AlertEvent,
    AlertManager,
)

CONDITION_ALERTS = frozenset({
    ALERT_SESSION_EXPIRED,
    ALERT_FEED_DISCONNECTED,
    ALERT_FEED_STALE,
    ALERT_DATABASE_UNAVAILABLE,
    ALERT_DATA_RECONCILIATION_INCOMPLETE,
})

# Recovery event -> the condition episodes it closes.
RECOVERY_CLEARS = {
    ALERT_DATABASE_RECOVERED: frozenset({ALERT_DATABASE_UNAVAILABLE}),
    ALERT_DATA_RECONCILIATION_RECOVERED: frozenset({ALERT_DATA_RECONCILIATION_INCOMPLETE}),
    ALERT_COLLECTOR_RECOVERY_SUCCEEDED: frozenset({
        ALERT_FEED_DISCONNECTED, ALERT_FEED_STALE, ALERT_SESSION_EXPIRED,
    }),
}


@dataclass
class _Episode:
    started_at: datetime
    last_seen_at: datetime
    last_delivered_at: datetime
    suppressed_since_delivery: int = 0
    suppressed_total: int = 0


class DedupAlertManager(AlertManager):
    """Drop-in ``AlertManager`` that delivers condition alerts on transitions plus reminders."""

    def __init__(
        self,
        sinks: Any = None,
        *,
        max_history: int = 200,
        reminder_seconds: float = 900.0,
        episode_gap_seconds: float = 30.0,
    ) -> None:
        super().__init__(sinks, max_history=max_history)
        if reminder_seconds <= 0 or episode_gap_seconds <= 0:
            raise ValueError("reminder_seconds and episode_gap_seconds must be positive")
        self._reminder = timedelta(seconds=reminder_seconds)
        self._gap = timedelta(seconds=episode_gap_seconds)
        self._episodes: dict[str, _Episode] = {}
        self.suppressed_count = 0

    def active_conditions(self) -> dict[str, dict[str, Any]]:
        return {
            k: {
                "started_at": e.started_at.isoformat(),
                "last_seen_at": e.last_seen_at.isoformat(),
                "suppressed_total": e.suppressed_total,
            }
            for k, e in self._episodes.items()
        }

    def emit(
        self,
        *,
        event_type: str,
        severity: str,
        message: str,
        occurred_at: datetime,
        source: str = "nifty_monitoring",
        details: dict[str, Any] | None = None,
    ) -> tuple[AlertEvent, tuple[AlertDeliveryResult, ...]]:
        for cleared in RECOVERY_CLEARS.get(event_type, ()):
            self._episodes.pop(cleared, None)
        if event_type not in CONDITION_ALERTS:
            return super().emit(event_type=event_type, severity=severity, message=message,
                                occurred_at=occurred_at, source=source, details=details)

        episode = self._episodes.get(event_type)
        if episode is not None and occurred_at - episode.last_seen_at > self._gap:
            episode = None  # condition lapsed: this is a new episode
        if episode is None:
            self._episodes[event_type] = _Episode(occurred_at, occurred_at, occurred_at)
            merged = dict(details or {})
            merged["episode"] = "STARTED"
            return super().emit(event_type=event_type, severity=severity, message=message,
                                occurred_at=occurred_at, source=source, details=merged)

        episode.last_seen_at = occurred_at
        if occurred_at - episode.last_delivered_at >= self._reminder:
            merged = dict(details or {})
            merged.update({
                "episode": "ONGOING_REMINDER",
                "episode_started_at": episode.started_at.isoformat(),
                "suppressed_since_last_delivery": episode.suppressed_since_delivery,
            })
            episode.last_delivered_at = occurred_at
            episode.suppressed_since_delivery = 0
            return super().emit(event_type=event_type, severity=severity, message=message,
                                occurred_at=occurred_at, source=source, details=merged)

        episode.suppressed_since_delivery += 1
        episode.suppressed_total += 1
        self.suppressed_count += 1
        event = AlertEvent(event_type=event_type, severity=severity, message=message,
                           occurred_at=occurred_at, source=source, details=dict(details or {}))
        return event, (AlertDeliveryResult(sink_name="dedup", delivered=False,
                                           reason="SUPPRESSED_DUPLICATE_IN_EPISODE"),)
