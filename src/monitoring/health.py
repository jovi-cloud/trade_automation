"""Operational feed health assessment wrapping L5.5 feed_health + DB + Auth."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable

from src.integrations.kite.feed_health import (
    STATE_HEALTHY,
    STATE_UNKNOWN,
    CONNECTION_CONNECTED,
    CONNECTION_DISCONNECTED,
    FeedHealthConfig,
    HEALTH_DATA_QUALITY_DEGRADED,
    HEALTH_FEED_CONNECTING,
    HEALTH_FEED_DISCONNECTED,
    HEALTH_FEED_STALE,
    HEALTH_HEALTHY,
    HEALTH_MARKET_CLOSED,
    HEALTH_MARKET_HOLIDAY,
    HEALTH_PERSISTENCE_DEGRADED,
    HEALTH_RECONCILIATION_DEGRADED,
    HEALTH_SPECIAL_SESSION,
    HEALTH_UNKNOWN,
    OperationalFeedHealthMonitor,
)
from src.market_data.calendar import NseMarketCalendar
from src.market_data.session import IST, require_aware
from src.monitoring.alerts import (
    ALERT_DATA_RECONCILIATION_INCOMPLETE,
    ALERT_DATA_RECONCILIATION_RECOVERED,
    ALERT_DATABASE_RECOVERED,
    ALERT_DATABASE_UNAVAILABLE,
    ALERT_FEED_DISCONNECTED,
    ALERT_FEED_STALE,
    ALERT_MARKET_SESSION_CLOSED,
    ALERT_MARKET_SESSION_OPENED,
    ALERT_SESSION_EXPIRED,
    SEVERITY_CRITICAL,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    AlertManager,
)


@dataclass(frozen=True)
class OperationalHealthThresholds:
    """Explicit freshness and operational thresholds for NIFTY monitoring."""

    tick_stale_after_seconds: int = 15
    candle_completion_grace_seconds: int = 20
    heartbeat_stale_after_seconds: int = 60
    max_rejected_ticks: int = 0
    max_dropped_ticks: int = 0

    def to_feed_health_config(self) -> FeedHealthConfig:
        return FeedHealthConfig(
            stale_after=timedelta(seconds=self.tick_stale_after_seconds),
            candle_completion_grace=timedelta(seconds=self.candle_completion_grace_seconds),
            max_rejected_ticks=self.max_rejected_ticks,
            max_dropped_ticks=self.max_dropped_ticks,
        )


@dataclass(frozen=True)
class SubsystemHealthSnapshot:
    """Complete operational health snapshot across feed, auth, DB, and collector."""

    symbol: str
    assessed_at: datetime
    session_type: str
    is_market_open: bool
    collector_alive: bool
    websocket_connected: bool
    last_tick_at: datetime | None
    tick_age_seconds: float | None
    auth_valid: bool
    db_available: bool
    reconciliation_caught_up: bool | None
    reconciliation_session_expired: bool | None
    feed_overall_state: str
    is_operational_healthy: bool
    reasons: tuple[str, ...]
    # Reconciliation detail from the feed-health report. None means the evidence is unavailable.
    reconciliation_state: str = STATE_UNKNOWN
    reconciliation_capacity_exhausted: bool | None = None
    reconciliation_failed_windows: int | None = None
    reconciliation_unresolved_missing_bars: int | None = None
    reconciliation_exhausted_gap_windows: int | None = None


class OperationalFeedMonitor:
    """Assesses NIFTY feed, session, auth, DB, and collector health with alerts."""

    def __init__(
        self,
        *,
        calendar: NseMarketCalendar,
        thresholds: OperationalHealthThresholds | None = None,
        alert_manager: AlertManager | None = None,
        db_probe: Callable[[], bool] | None = None,
        auth_probe: Callable[[], bool] | None = None,
    ) -> None:
        self._calendar = calendar
        self._thresholds = thresholds or OperationalHealthThresholds()
        self._feed_config = self._thresholds.to_feed_health_config()
        self._feed_health = OperationalFeedHealthMonitor(
            calendar,
            config=self._feed_config,
        )
        self._alerts = alert_manager or AlertManager()
        self._db_probe = db_probe
        self._auth_probe = auth_probe
        self._prev_market_open: bool | None = None
        self._prev_db_available: bool | None = None
        self._reconciliation_warning_active = False

    def assess(
        self,
        *,
        collector_summary: dict[str, Any] | None,
        collector_alive: bool,
        now: datetime | None = None,
        symbol: str = "NSE:NIFTY 50",
        emit_alerts: bool = True,
    ) -> SubsystemHealthSnapshot:
        assessed_at = require_aware(now or datetime.now(IST), "now").astimezone(IST)
        session = self._calendar.get_session(assessed_at.date())
        is_market_open = session.is_verified and session.contains(assessed_at)

        db_available = True if self._db_probe is None else bool(self._safe_probe(self._db_probe))
        auth_valid = True if self._auth_probe is None else bool(self._safe_probe(self._auth_probe))

        summary = dict(collector_summary or {})
        if not collector_alive and "connection_state" not in summary:
            summary["connection_state"] = CONNECTION_DISCONNECTED
            summary["connected"] = False

        report = self._feed_health.assess(
            symbol=symbol,
            as_of=assessed_at,
            collector_summary=summary,
        )

        # Reconciliation comes from the feed-health report, which reads the top-level keys the
        # collector writes. The collector never writes a nested "reconciliation" mapping, so the
        # previous nested lookup silently reported session_expired=False. Missing evidence stays None.
        rec = report.reconciliation_health
        reconciliation_caught_up = rec.caught_up
        reconciliation_session_expired = rec.session_expired
        reconciliation_unknown = rec.state == STATE_UNKNOWN
        reconciliation_ok = not reconciliation_unknown and reconciliation_session_expired is False

        reasons = list(report.reasons)
        if reconciliation_unknown:
            reasons.append("reconciliation status unavailable")
        if not auth_valid or reconciliation_session_expired is True:
            reasons.append("Kite authentication session is invalid or expired")
        if not db_available:
            reasons.append("PostgreSQL database is unavailable")
        if is_market_open and not collector_alive:
            reasons.append("Collector process is not running during active NSE session")

        # Outside market hours / holidays: absence of ticks is NOT a feed failure.
        if not is_market_open and report.overall_state in (
            HEALTH_MARKET_CLOSED,
            HEALTH_MARKET_HOLIDAY,
        ):
            operational_healthy = db_available and auth_valid and reconciliation_ok
        else:
            operational_healthy = (
                collector_alive
                and db_available
                and auth_valid
                and reconciliation_ok
                and report.overall_state in (HEALTH_HEALTHY, HEALTH_SPECIAL_SESSION)
            )

        snapshot = SubsystemHealthSnapshot(
            symbol=symbol,
            assessed_at=assessed_at,
            session_type=session.session_type,
            is_market_open=is_market_open,
            collector_alive=collector_alive,
            websocket_connected=report.tick_health.connected,
            last_tick_at=report.tick_health.last_tick_at,
            tick_age_seconds=report.tick_health.tick_age_seconds,
            auth_valid=auth_valid,
            db_available=db_available,
            reconciliation_caught_up=reconciliation_caught_up,
            reconciliation_session_expired=reconciliation_session_expired,
            reconciliation_state=rec.state,
            reconciliation_capacity_exhausted=rec.capacity_exhausted,
            reconciliation_failed_windows=rec.failed_windows,
            reconciliation_unresolved_missing_bars=rec.unresolved_missing_bars,
            reconciliation_exhausted_gap_windows=rec.exhausted_gap_windows,
            feed_overall_state=report.overall_state,
            is_operational_healthy=operational_healthy,
            reasons=tuple(dict.fromkeys(reasons)),
        )
        if emit_alerts:
            self._emit_transition_alerts(snapshot)
        return snapshot

    def emit_alerts_for(self, snapshot: SubsystemHealthSnapshot) -> None:
        """Emit operational alerts for a pre-assessed health snapshot."""
        self._emit_transition_alerts(snapshot)

    @staticmethod
    def _safe_probe(fn: Callable[[], bool]) -> bool:
        try:
            return bool(fn())
        except Exception:
            return False

    def _emit_transition_alerts(self, snap: SubsystemHealthSnapshot) -> None:
        if self._prev_market_open is not None and snap.is_market_open != self._prev_market_open:
            self._alerts.emit(
                event_type=(
                    ALERT_MARKET_SESSION_OPENED
                    if snap.is_market_open
                    else ALERT_MARKET_SESSION_CLOSED
                ),
                severity=SEVERITY_INFO,
                message=(
                    f"NSE market session {'opened' if snap.is_market_open else 'closed'} "
                    f"({snap.session_type})"
                ),
                occurred_at=snap.assessed_at,
            )
        self._prev_market_open = snap.is_market_open

        if not snap.db_available:
            self._alerts.emit(
                event_type=ALERT_DATABASE_UNAVAILABLE,
                severity=SEVERITY_CRITICAL,
                message="PostgreSQL database health check failed",
                occurred_at=snap.assessed_at,
            )
        elif self._prev_db_available is False and snap.db_available:
            self._alerts.emit(
                event_type=ALERT_DATABASE_RECOVERED,
                severity=SEVERITY_INFO,
                message="PostgreSQL database connectivity restored",
                occurred_at=snap.assessed_at,
            )
        self._prev_db_available = snap.db_available

        if not snap.auth_valid or snap.reconciliation_session_expired:
            self._alerts.emit(
                event_type=ALERT_SESSION_EXPIRED,
                severity=SEVERITY_CRITICAL,
                message="Kite session expired or invalid; manual renewal required",
                occurred_at=snap.assessed_at,
            )

        if snap.is_market_open:
            if snap.feed_overall_state == HEALTH_FEED_DISCONNECTED:
                self._alerts.emit(
                    event_type=ALERT_FEED_DISCONNECTED,
                    severity=SEVERITY_CRITICAL,
                    message="NIFTY WebSocket feed disconnected during active session",
                    occurred_at=snap.assessed_at,
                )
            elif snap.feed_overall_state == HEALTH_FEED_STALE:
                reasons_txt = ",".join(snap.reasons) if snap.reasons else "unknown"
                self._alerts.emit(
                    event_type=ALERT_FEED_STALE,
                    severity=SEVERITY_WARNING,
                    message=(
                        f"NIFTY feed stale (tick_age={snap.tick_age_seconds}s, reasons={reasons_txt})"
                    ),
                    occurred_at=snap.assessed_at,
                )
            elif snap.feed_overall_state == HEALTH_RECONCILIATION_DEGRADED:
                self._alerts.emit(
                    event_type=ALERT_DATA_RECONCILIATION_INCOMPLETE,
                    severity=SEVERITY_WARNING,
                    message="Historical candle reconciliation degraded or incomplete",
                    occurred_at=snap.assessed_at,
                )
                self._reconciliation_warning_active = True

        if self._reconciliation_warning_active and snap.reconciliation_state == STATE_HEALTHY:
            self._alerts.emit(
                event_type=ALERT_DATA_RECONCILIATION_RECOVERED,
                severity=SEVERITY_INFO,
                message="Historical candle reconciliation recovered; all gaps resolved",
                occurred_at=snap.assessed_at,
            )
            self._reconciliation_warning_active = False
