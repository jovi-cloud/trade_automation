"""Risk-safety bridge connecting L10.3 monitoring status to L10.2 risk guard."""

from __future__ import annotations

from datetime import date
from typing import Callable

from src.operational_risk.guard import PersistentOperationalRiskGuard
from src.operational_risk.models import (
    EntryAuthorizationDecision,
    EntryAuthorizationRequest,
)
from src.monitoring.health import SubsystemHealthSnapshot
from src.trade_journal.models import TradeRecord

MONITORING_FEED_UNHEALTHY = "MONITORING_FEED_UNHEALTHY"
MONITORING_DATA_STALE = "MONITORING_DATA_STALE"
MONITORING_AUTH_INVALID = "MONITORING_AUTH_INVALID"
MONITORING_DB_UNAVAILABLE = "MONITORING_DB_UNAVAILABLE"
MONITORING_RECONCILIATION_INCOMPLETE = "MONITORING_RECONCILIATION_INCOMPLETE"


class RiskMonitoringGate:
    """Fail-closed safety gate enforcing monitoring health before L10.2 risk checks.

    Never resets or mutates persisted daily_risk_state or existing open positions
    when monitoring reports an outage.
    """

    def __init__(
        self,
        *,
        risk_guard: PersistentOperationalRiskGuard,
        health_provider: Callable[[], SubsystemHealthSnapshot],
    ) -> None:
        self._risk_guard = risk_guard
        self._health_provider = health_provider

    def _check_monitoring(
        self, session_date: date
    ) -> EntryAuthorizationDecision | None:
        try:
            snap = self._health_provider()
        except Exception as exc:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=MONITORING_FEED_UNHEALTHY,
                reason_detail=f"Monitoring health probe failed: {exc}",
                session_date=session_date,
            )

        if not snap.db_available:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=MONITORING_DB_UNAVAILABLE,
                reason_detail="PostgreSQL database health check failed",
                session_date=session_date,
            )

        if not snap.auth_valid or snap.reconciliation_session_expired:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=MONITORING_AUTH_INVALID,
                reason_detail="Kite authentication/session is invalid or expired",
                session_date=session_date,
            )

        if not snap.reconciliation_caught_up:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=MONITORING_RECONCILIATION_INCOMPLETE,
                reason_detail="Required historical candle reconciliation is incomplete",
                session_date=session_date,
            )

        if snap.tick_age_seconds is not None and snap.is_market_open:
            # Feed stale or disconnected during open market
            if not snap.websocket_connected or not snap.is_operational_healthy:
                code = (
                    MONITORING_DATA_STALE
                    if snap.feed_overall_state == "FEED_STALE"
                    else MONITORING_FEED_UNHEALTHY
                )
                return EntryAuthorizationDecision(
                    approved=False,
                    reason_code=code,
                    reason_detail=(
                        f"Feed unhealthy ({snap.feed_overall_state}): "
                        + "; ".join(snap.reasons)
                    ),
                    session_date=session_date,
                )

        if not snap.is_operational_healthy:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=MONITORING_FEED_UNHEALTHY,
                reason_detail=(
                    f"Operational monitoring unhealthy ({snap.feed_overall_state})"
                ),
                session_date=session_date,
            )

        return None

    def authorize_entry(
        self, request: EntryAuthorizationRequest
    ) -> EntryAuthorizationDecision:
        session_date = request.timestamp.date()
        rejection = self._check_monitoring(session_date)
        if rejection is not None:
            return rejection
        return self._risk_guard.authorize_entry(request)

    def authorize_and_open_paper_trade(
        self, request: EntryAuthorizationRequest
    ) -> tuple[EntryAuthorizationDecision, TradeRecord | None]:
        session_date = request.timestamp.date()
        rejection = self._check_monitoring(session_date)
        if rejection is not None:
            return rejection, None
        return self._risk_guard.authorize_and_open_paper_trade(request)
