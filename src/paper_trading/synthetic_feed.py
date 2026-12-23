"""Test-only feed-health fixture for the L11.1 paper replay.

SYNTHETIC. This is not a Kite connection and must never be presented as one. Its feed_state
and detail text carry the label so that any persisted decision shows it was produced by a
fixture, not by a live feed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from src.paper_trading.feed_gate import REASON_FEED_UNHEALTHY, FeedGateDecision

SYNTHETIC_FEED_LABEL = "SYNTH_TEST"
FEED_STATE_SYNTHETIC_HEALTHY = "SYNTH_HEALTHY"
FEED_STATE_SYNTHETIC_UNHEALTHY = "SYNTH_UNHEALTHY"


@dataclass(frozen=True)
class SyntheticFeedFixture:
    """Fixed health answer for every observation. Implements the FeedGate protocol."""

    healthy: bool = True
    reason_code: str = REASON_FEED_UNHEALTHY

    def assess(self, *, observation_time: datetime, now: datetime) -> FeedGateDecision:
        detail = f"{SYNTHETIC_FEED_LABEL}: fixed test fixture, not a Kite connection"
        if self.healthy:
            return FeedGateDecision(
                healthy=True, feed_state=FEED_STATE_SYNTHETIC_HEALTHY, detail=detail,
            )
        return FeedGateDecision(
            healthy=False,
            feed_state=FEED_STATE_SYNTHETIC_UNHEALTHY,
            reason_code=self.reason_code,
            detail=detail,
        )
