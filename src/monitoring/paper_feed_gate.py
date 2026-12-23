"""Bridge from the existing L10.3 operational monitor to the paper runner's feed gate (L10.4.2).

This reuses ``OperationalFeedMonitor`` (feed, freshness, Kite auth, database, reconciliation and
calendar assessment) and maps its snapshot to the paper runner's ``FeedGateDecision``. No new
health logic is added here. The existing monitoring modules are not modified.

It lives in ``src/monitoring`` rather than ``src/paper_trading`` so the paper package does not
import the Kite integration or the risk modules. The runner receives this object by injection.

Order of checks, first failure wins:
1. observation is not in the future (data quality incident);
2. the NSE session is verified, is a trading day, and contains the observation (no incident:
   holidays and off-hours are expected);
3. database reachable (incident);
4. Kite authentication valid and reconciliation session not expired (incident);
5. historical reconciliation caught up (reconciliation incident);
6. during an active session: feed connected and not stale (incident);
7. operational monitor reports healthy (incident);
8. the shared M2 admission contract (``src.monitoring.feed_admission``) classifies the snapshot
   as HEALTHY; in particular reconciliation must be HEALTHY, not RECONCILING (incident).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from src.integrations.kite.feed_health import (
    HEALTH_FEED_DISCONNECTED,
    HEALTH_FEED_STALE,
)
from src.market_data.calendar import NseMarketCalendar
from src.market_data.session import IST, require_aware
from src.monitoring.feed_admission import FEED_RECONCILING, classify_feed_health, evidence_from_snapshot
from src.monitoring.health import OperationalFeedMonitor, SubsystemHealthSnapshot
from src.paper_trading.feed_gate import (
    KIND_DATA_QUALITY,
    KIND_FEED_HEALTH,
    KIND_RECONCILIATION,
    REASON_AUTH_INVALID,
    REASON_DB_UNAVAILABLE,
    REASON_FEED_DISCONNECTED,
    REASON_FEED_STALE,
    REASON_FEED_UNHEALTHY,
    REASON_OBSERVATION_IN_FUTURE,
    REASON_OUTSIDE_SESSION,
    REASON_RECONCILIATION_INCOMPLETE,
    REASON_SESSION_NOT_TRADING,
    REASON_SESSION_UNVERIFIED,
    FeedGateDecision,
)

SYMBOL_LABEL = "NSE:NIFTY 50"

# (collector_summary, collector_alive) for the given assessment time. Supplied by the caller.
CollectorProvider = Callable[[datetime], tuple[dict[str, Any] | None, bool]]


def _block(reason, detail, *, feed_state, kind=None, incident_type=None) -> FeedGateDecision:
    return FeedGateDecision(
        healthy=False,
        feed_state=feed_state,
        reason_code=reason,
        detail=detail,
        incident_kind=kind,
        incident_type=incident_type,
    )


class PaperRunnerFeedGate:
    """Feed gate for the NIFTY paper runner, built on the existing OperationalFeedMonitor."""

    def __init__(
        self,
        *,
        calendar: NseMarketCalendar,
        monitor: OperationalFeedMonitor,
        collector_provider: CollectorProvider,
    ) -> None:
        self._calendar = calendar
        self._monitor = monitor
        self._collector_provider = collector_provider

    def assess(self, *, observation_time: datetime, now: datetime) -> FeedGateDecision:
        obs = require_aware(observation_time, "observation_time").astimezone(IST)
        at = require_aware(now, "now").astimezone(IST)

        if obs > at:
            return _block(
                REASON_OBSERVATION_IN_FUTURE,
                f"observation {obs.isoformat()} is after assessment time {at.isoformat()}",
                feed_state="UNKNOWN", kind=KIND_DATA_QUALITY, incident_type="OBSERVATION_IN_FUTURE",
            )

        session = self._calendar.get_session(obs.date())
        if not session.is_verified:
            return _block(REASON_SESSION_UNVERIFIED,
                          f"NSE session for {obs.date().isoformat()} is not verified",
                          feed_state=session.session_type)
        if not session.is_trading_day:
            return _block(REASON_SESSION_NOT_TRADING,
                          f"{obs.date().isoformat()} is not a trading day ({session.session_type})",
                          feed_state=session.session_type)
        if not session.contains(obs):
            return _block(REASON_OUTSIDE_SESSION,
                          f"observation {obs.isoformat()} is outside the NSE session",
                          feed_state=session.session_type)

        summary, alive = self._collector_provider(at)
        snap = self._monitor.assess(
            collector_summary=summary, collector_alive=alive, now=at, symbol=SYMBOL_LABEL,
        )
        return self._map(snap)

    @staticmethod
    def _map(snap: SubsystemHealthSnapshot) -> FeedGateDecision:
        state = snap.feed_overall_state
        if not snap.db_available:
            return _block(REASON_DB_UNAVAILABLE, "PostgreSQL database health check failed",
                          feed_state=state, kind=KIND_FEED_HEALTH, incident_type="DATABASE_UNAVAILABLE")
        if not snap.auth_valid or snap.reconciliation_session_expired:
            return _block(REASON_AUTH_INVALID, "Kite authentication session is invalid or expired",
                          feed_state=state, kind=KIND_FEED_HEALTH, incident_type="AUTH_INVALID")
        if not snap.reconciliation_caught_up:
            return _block(REASON_RECONCILIATION_INCOMPLETE,
                          "historical candle reconciliation is incomplete",
                          feed_state=state, kind=KIND_RECONCILIATION,
                          incident_type="RECONCILIATION_INCOMPLETE")
        if snap.is_market_open and not snap.is_operational_healthy:
            if state == HEALTH_FEED_STALE:
                return _block(REASON_FEED_STALE, "; ".join(snap.reasons) or "feed stale",
                              feed_state=state, kind=KIND_FEED_HEALTH, incident_type="FEED_STALE")
            if state == HEALTH_FEED_DISCONNECTED or not snap.websocket_connected:
                return _block(REASON_FEED_DISCONNECTED, "; ".join(snap.reasons) or "feed disconnected",
                              feed_state=state, kind=KIND_FEED_HEALTH, incident_type="FEED_DISCONNECTED")
        if not snap.is_operational_healthy:
            return _block(REASON_FEED_UNHEALTHY,
                          f"operational monitoring unhealthy ({state}): " + "; ".join(snap.reasons),
                          feed_state=state, kind=KIND_FEED_HEALTH, incident_type="FEED_UNHEALTHY")
        contract = classify_feed_health(evidence_from_snapshot(snap))
        if not contract.admissible:
            if contract.state == FEED_RECONCILING or contract.reason_code.startswith("RECONCILIATION"):
                return _block(REASON_RECONCILIATION_INCOMPLETE, contract.summary(),
                              feed_state=contract.state, kind=KIND_RECONCILIATION,
                              incident_type=contract.reason_code)
            return _block(REASON_FEED_UNHEALTHY, contract.summary(), feed_state=contract.state,
                          kind=KIND_FEED_HEALTH, incident_type=contract.reason_code)
        return FeedGateDecision(healthy=True, feed_state=state)
