"""Feed-health gate contract for the NIFTY paper runner (L10.4.2).

Pure definitions only. The runner asks a ``FeedGate`` before it processes an observation,
finalises a session, or registers a signal. The concrete gate that reads the existing L10.3
monitoring (``OperationalFeedMonitor``) lives in ``src/monitoring/paper_feed_gate.py``. This
package does not import monitoring, the Kite integration, the L10.2 risk guard or any monetary
module, so the broker and money boundary stays as it was in L10.4.

A gate decision is either healthy or blocked with one reason code. A blocked decision may carry
an incident (kind and type) that the runner records in ``paper_feed_incidents``. Decisions that
are expected and need no incident (holiday, outside session) carry no incident kind.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

# Reason codes (blocking conditions)
REASON_FEED_STALE = "FEED_STALE"
REASON_FEED_DISCONNECTED = "FEED_DISCONNECTED"
REASON_FEED_UNHEALTHY = "FEED_UNHEALTHY"
REASON_AUTH_INVALID = "AUTH_INVALID"
REASON_DB_UNAVAILABLE = "DB_UNAVAILABLE"
REASON_RECONCILIATION_INCOMPLETE = "RECONCILIATION_INCOMPLETE"
REASON_SESSION_NOT_TRADING = "SESSION_NOT_TRADING"
REASON_SESSION_UNVERIFIED = "SESSION_UNVERIFIED"
REASON_OUTSIDE_SESSION = "OUTSIDE_SESSION"
REASON_OBSERVATION_IN_FUTURE = "OBSERVATION_IN_FUTURE"

# Incident kinds allowed by migration 007 (paper_feed_incidents.incident_kind)
KIND_FEED_HEALTH = "FEED_HEALTH"
KIND_RECONCILIATION = "RECONCILIATION"
KIND_DATA_QUALITY = "DATA_QUALITY"

# Outcome status of an observation or finalise call that the gate refused
STATUS_BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class FeedGateDecision:
    """Result of one health assessment."""

    healthy: bool
    feed_state: str
    reason_code: str | None = None
    detail: str = ""
    incident_kind: str | None = None
    incident_type: str | None = None

    def __post_init__(self) -> None:
        if self.healthy and self.reason_code is not None:
            raise ValueError("a healthy decision carries no reason code")
        if not self.healthy and not self.reason_code:
            raise ValueError("a blocked decision must carry a reason code")
        if self.incident_kind is not None and not self.incident_type:
            raise ValueError("an incident kind needs an incident type")


class FeedGate(Protocol):
    """Assesses whether the paper runner may act at ``now`` on data stamped ``observation_time``."""

    def assess(self, *, observation_time: datetime, now: datetime) -> FeedGateDecision:
        ...


@dataclass(frozen=True)
class GatedOutcome:
    """Returned (not raised) when the gate refuses an observation or finalise call.

    Nothing about the session's progress or positions changes. The caller may replay later
    observations from the last committed observation.
    """

    status: str
    observation_time: datetime
    reason_code: str
    detail: str
