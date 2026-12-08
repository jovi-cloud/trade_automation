"""Stage L5.5: Operational Feed Health and Freshness Monitoring.

Produces an immutable, read-only operational health assessment for NIFTY live
market data by combining NseMarketCalendar session awareness with existing
L1-L4 live-feed, candle-builder, persistence, reconciliation, and data-quality
metrics. Performs zero Kite API calls and zero database I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable

from src.integrations.kite.live_quality import DEFAULT_STALE_AFTER, ISSUE_STALE_FEED
from src.market_data.calendar import (
    NseMarketCalendar,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_MUHURAT,
    SESSION_TYPE_SPECIAL,
)
from src.market_data.session import IST, require_aware


HEALTH_HEALTHY = "HEALTHY"
HEALTH_MARKET_CLOSED = "MARKET_CLOSED"
HEALTH_MARKET_HOLIDAY = "MARKET_HOLIDAY"
HEALTH_SPECIAL_SESSION = "SPECIAL_SESSION"
HEALTH_FEED_CONNECTING = "FEED_CONNECTING"
HEALTH_FEED_DISCONNECTED = "FEED_DISCONNECTED"
HEALTH_FEED_STALE = "FEED_STALE"
HEALTH_PERSISTENCE_DEGRADED = "PERSISTENCE_DEGRADED"
HEALTH_RECONCILIATION_DEGRADED = "RECONCILIATION_DEGRADED"
HEALTH_DATA_QUALITY_DEGRADED = "DATA_QUALITY_DEGRADED"
HEALTH_UNKNOWN = "UNKNOWN"

CONNECTION_CONNECTED = "CONNECTED"
CONNECTION_CONNECTING = "CONNECTING"
CONNECTION_RECONNECTING = "RECONNECTING"
CONNECTION_DISCONNECTED = "DISCONNECTED"


@dataclass(frozen=True)
class FeedHealthConfig:
    """Configurable thresholds for operational feed health evaluation."""

    stale_after: timedelta = DEFAULT_STALE_AFTER
    candle_completion_grace: timedelta = timedelta(seconds=5)
    max_rejected_ticks: int = 0
    max_dropped_ticks: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.stale_after, timedelta) or self.stale_after <= timedelta(0):
            raise ValueError("stale_after must be a positive timedelta")
        if (
            not isinstance(self.candle_completion_grace, timedelta)
            or self.candle_completion_grace < timedelta(0)
        ):
            raise ValueError("candle_completion_grace must be a non-negative timedelta")
        if self.max_rejected_ticks < 0 or self.max_dropped_ticks < 0:
            raise ValueError("max_rejected_ticks and max_dropped_ticks must be >= 0")


@dataclass(frozen=True)
class TickFreshnessHealth:
    """WebSocket connection and tick-level freshness metrics."""

    connection_state: str
    connected: bool
    last_tick_at: datetime | None
    tick_age_seconds: float | None
    stale_after_seconds: float
    is_stale: bool
    accepted_ticks: int
    rejected_ticks: int
    late_ticks: int
    dropped_ticks: int
    disconnect_count: int
    reconnect_attempts: int
    stale_feed_events: int


@dataclass(frozen=True)
class CandleFreshnessHealth:
    """1m and 5m candle completion freshness metrics."""

    last_completed_1m_at: datetime | None
    last_completed_5m_at: datetime | None
    expected_1m_completion_at: datetime | None
    expected_5m_completion_at: datetime | None
    forming_1m_count: int
    forming_5m_count: int
    completed_1m_count: int
    completed_5m_count: int
    is_1m_stale: bool
    is_5m_stale: bool


@dataclass(frozen=True)
class PersistenceHealthSummary:
    """Persistence worker queue and error status."""

    enabled: bool
    healthy: bool
    queue_depth: int
    retry_pending: int
    overflow_events: int
    capacity_exhausted: bool
    unpersisted_candles: int
    persisted_candles: int
    persistence_errors: int
    last_error: str | None
    degraded: bool


@dataclass(frozen=True)
class ReconciliationHealthSummary:
    """Historical reconciliation queue, API, and session-expiry status."""

    enabled: bool
    healthy: bool
    pending_windows: int
    failed_windows: int
    historical_api_calls_failed: int
    reconcile_errors: int
    last_reconcile_at: str | None
    session_expired: bool
    caught_up: bool
    degraded: bool
    retry_pending_windows: int = 0
    reconcile_runs: int = 0
    last_reconcile_error: str | None = None
    has_checked_db: bool = False
    startup_scan_pending: bool = False


@dataclass(frozen=True)
class DataQualityHealthSummary:
    """Aggregated data-quality health across ticks, validation, and discrepancies."""

    healthy: bool
    rejected_ticks: int
    dropped_ticks: int
    late_ticks: int
    quality_error_count: int
    discrepancy_material_count: int
    degraded: bool


@dataclass(frozen=True)
class UnifiedFeedHealthReport:
    """Immutable operational health assessment for live market data."""

    symbol: str
    assessed_at: datetime
    session_type: str
    calendar_verification_status: str
    is_market_open: bool
    tick_health: TickFreshnessHealth
    candle_health: CandleFreshnessHealth
    persistence_health: PersistenceHealthSummary
    reconciliation_health: ReconciliationHealthSummary
    data_quality_health: DataQualityHealthSummary
    overall_state: str
    degraded_subsystems: tuple[str, ...]
    reasons: tuple[str, ...]

    def summary_text(self) -> str:
        reasons_txt = "; ".join(self.reasons) if self.reasons else "none"
        return (
            f"[{self.overall_state}] {self.symbol} @ {self.assessed_at.isoformat()} "
            f"(session={self.session_type}/{self.calendar_verification_status}, "
            f"conn={self.tick_health.connection_state}, "
            f"degraded={list(self.degraded_subsystems)}, reasons={reasons_txt})"
        )


def _parse_iso_ist(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return require_aware(value, "timestamp").astimezone(IST)
    if isinstance(value, str) and value.strip():
        dt = datetime.fromisoformat(value.strip())
        return require_aware(dt, "timestamp").astimezone(IST)
    return None


class OperationalFeedHealthMonitor:
    """Read-only assessor combining calendar awareness with L1-L4 telemetry."""

    def __init__(
        self,
        calendar: NseMarketCalendar,
        *,
        config: FeedHealthConfig | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._calendar = calendar
        self._config = config if config is not None else FeedHealthConfig()
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))

    def assess(
        self,
        *,
        symbol: str = "NIFTY",
        as_of: datetime | None = None,
        monitor: Any = None,
        candle_builder: Any = None,
        persistence_worker: Any = None,
        reconciler: Any = None,
        collector_summary: dict[str, Any] | None = None,
        connecting: bool = False,
        reconnecting: bool = False,
        dropped_ticks: int | None = None,
        reconnect_attempts: int | None = None,
        quality_error_count: int = 0,
        discrepancy_material_count: int = 0,
    ) -> UnifiedFeedHealthReport:
        """Assess operational feed health without network or database I/O."""
        norm_symbol = symbol.strip().upper()
        now_ist = require_aware(
            as_of if as_of is not None else self._clock(),
            "as_of",
        ).astimezone(IST)

        session = self._calendar.get_session(now_ist.date())
        is_market_open = bool(
            session.is_verified
            and session.is_trading_day
            and session.open_at is not None
            and session.close_at is not None
            and session.open_at <= now_ist < session.close_at
        )

        # --- WebSocket & Tick Freshness ---
        snap = monitor.snapshot() if monitor is not None else None
        summary = collector_summary or {}

        connected = bool(
            snap.connected if snap is not None else summary.get("connected", False)
        )
        accepted_ticks = int(
            snap.accepted_ticks if snap is not None else summary.get("accepted_ticks", 0)
        )
        rejected_ticks = int(
            snap.rejected_ticks if snap is not None else summary.get("rejected_ticks", 0)
        )
        disconnect_count = int(
            snap.disconnect_count if snap is not None else summary.get("disconnect_count", 0)
        )
        issue_counts = dict(
            snap.issue_counts if snap is not None else summary.get("issue_counts", {})
        )
        stale_feed_events = int(issue_counts.get(ISSUE_STALE_FEED, 0))
        eff_reconnect_attempts = int(
            reconnect_attempts
            if reconnect_attempts is not None
            else summary.get("reconnect_attempts", 0)
        )
        eff_dropped_ticks = int(
            dropped_ticks if dropped_ticks is not None else summary.get("dropped_ticks", 0)
        )

        if connected:
            connection_state = CONNECTION_CONNECTED
        elif reconnecting or (not connected and eff_reconnect_attempts > 0 and connecting):
            connection_state = CONNECTION_RECONNECTING
        elif connecting:
            connection_state = CONNECTION_CONNECTING
        else:
            connection_state = CONNECTION_DISCONNECTED

        last_tick_at = (
            monitor.last_received_at(norm_symbol)
            if monitor is not None and hasattr(monitor, "last_received_at")
            else _parse_iso_ist(summary.get("last_tick_at"))
        )
        tick_age_seconds = (
            max(0.0, (now_ist - last_tick_at).total_seconds())
            if last_tick_at is not None
            else None
        )
        stale_after_seconds = self._config.stale_after.total_seconds()
        is_tick_stale = False
        if is_market_open and connected:
            if last_tick_at is None:
                # Stale if session has been open longer than stale_after without a tick
                if session.open_at is not None and (now_ist - session.open_at) > self._config.stale_after:
                    is_tick_stale = True
            elif (now_ist - last_tick_at) > self._config.stale_after:
                is_tick_stale = True

        # --- Candle Freshness (1m & 5m) ---
        if candle_builder is not None:
            comp_1m = candle_builder.completed_candles("1m", norm_symbol)
            comp_5m = candle_builder.completed_candles("5m", norm_symbol)
            form_1m_count = len(candle_builder.forming_candles(norm_symbol, "1m"))
            form_5m_count = len(candle_builder.forming_candles(norm_symbol, "5m"))
            last_1m_at = comp_1m[-1].timestamp.astimezone(IST) if comp_1m else None
            last_5m_at = comp_5m[-1].timestamp.astimezone(IST) if comp_5m else None
            comp_1m_count = len(comp_1m)
            comp_5m_count = len(comp_5m)
            late_ticks = int(getattr(candle_builder, "late_ticks", 0))
        else:
            last_1m_at = _parse_iso_ist(summary.get("latest_1m_timestamp"))
            last_5m_at = _parse_iso_ist(summary.get("latest_5m_timestamp"))
            form_1m_count = int(summary.get("forming_1m", 0))
            form_5m_count = int(summary.get("forming_5m", 0))
            comp_1m_count = int(summary.get("completed_1m", 0))
            comp_5m_count = int(summary.get("completed_5m", 0))
            late_ticks = int(summary.get("late_ticks", 0))

        expected_1m_completion, is_1m_stale = self._check_candle_staleness(
            session=session,
            now_ist=now_ist,
            is_market_open=is_market_open,
            timeframe="1m",
            step=timedelta(minutes=1),
            last_completed_open=last_1m_at,
        )
        expected_5m_completion, is_5m_stale = self._check_candle_staleness(
            session=session,
            now_ist=now_ist,
            is_market_open=is_market_open,
            timeframe="5m",
            step=timedelta(minutes=5),
            last_completed_open=last_5m_at,
        )

        tick_health = TickFreshnessHealth(
            connection_state=connection_state,
            connected=connected,
            last_tick_at=last_tick_at,
            tick_age_seconds=tick_age_seconds,
            stale_after_seconds=stale_after_seconds,
            is_stale=is_tick_stale,
            accepted_ticks=accepted_ticks,
            rejected_ticks=rejected_ticks,
            late_ticks=late_ticks,
            dropped_ticks=eff_dropped_ticks,
            disconnect_count=disconnect_count,
            reconnect_attempts=eff_reconnect_attempts,
            stale_feed_events=stale_feed_events,
        )
        candle_health = CandleFreshnessHealth(
            last_completed_1m_at=last_1m_at,
            last_completed_5m_at=last_5m_at,
            expected_1m_completion_at=expected_1m_completion,
            expected_5m_completion_at=expected_5m_completion,
            forming_1m_count=form_1m_count,
            forming_5m_count=form_5m_count,
            completed_1m_count=comp_1m_count,
            completed_5m_count=comp_5m_count,
            is_1m_stale=is_1m_stale,
            is_5m_stale=is_5m_stale,
        )

        # --- Persistence Health ---
        persistence_health = self._assess_persistence(persistence_worker, summary)

        # --- Reconciliation Health ---
        reconciliation_health = self._assess_reconciliation(reconciler, summary)

        # --- Data Quality Health ---
        dq_degraded = bool(
            quality_error_count > 0
            or eff_dropped_ticks > self._config.max_dropped_ticks
            or rejected_ticks > self._config.max_rejected_ticks
        )
        data_quality_health = DataQualityHealthSummary(
            healthy=not dq_degraded,
            rejected_ticks=rejected_ticks,
            dropped_ticks=eff_dropped_ticks,
            late_ticks=late_ticks,
            quality_error_count=int(quality_error_count),
            discrepancy_material_count=int(discrepancy_material_count),
            degraded=dq_degraded,
        )

        # --- Collect All Degraded Subsystems & Reasons (Never Hide Subsystems) ---
        degraded_subsystems: list[str] = []
        reasons: list[str] = []

        if is_market_open:
            if connection_state == CONNECTION_DISCONNECTED:
                degraded_subsystems.append("websocket")
                reasons.append("websocket_disconnected_during_market_hours")
            elif connection_state in (CONNECTION_CONNECTING, CONNECTION_RECONNECTING):
                reasons.append(f"websocket_{connection_state.lower()}")
            if is_tick_stale:
                degraded_subsystems.append("tick_freshness")
                reasons.append("tick_stream_stale")
            if is_1m_stale:
                degraded_subsystems.append("candle_1m_freshness")
                reasons.append("1m_candle_stale")
            if is_5m_stale:
                degraded_subsystems.append("candle_5m_freshness")
                reasons.append("5m_candle_stale")

        if persistence_health.degraded:
            degraded_subsystems.append("persistence")
            if persistence_health.capacity_exhausted or persistence_health.overflow_events > 0:
                reasons.append("persistence_overflow_or_capacity_exhausted")
            elif persistence_health.queue_depth > 0 and not persistence_health.healthy:
                reasons.append("persistence_backlog_and_errors")
            else:
                reasons.append("persistence_degraded")

        if reconciliation_health.degraded:
            degraded_subsystems.append("reconciliation")
            if reconciliation_health.session_expired:
                reasons.append("kite_session_expired")
            elif reconciliation_health.failed_windows > 0:
                reasons.append("reconciliation_failed_windows")
            else:
                reasons.append("reconciliation_degraded")

        if data_quality_health.degraded:
            degraded_subsystems.append("data_quality")
            reasons.append("data_quality_degraded")

        if not session.is_verified:
            reasons.append("unverified_calendar_date")

        # --- Overall Operational State Precedence ---
        if not session.is_verified:
            if persistence_health.degraded:
                overall_state = HEALTH_PERSISTENCE_DEGRADED
            elif reconciliation_health.degraded:
                overall_state = HEALTH_RECONCILIATION_DEGRADED
            elif data_quality_health.degraded:
                overall_state = HEALTH_DATA_QUALITY_DEGRADED
            else:
                overall_state = HEALTH_UNKNOWN
        elif not is_market_open:
            if persistence_health.degraded:
                overall_state = HEALTH_PERSISTENCE_DEGRADED
            elif reconciliation_health.degraded:
                overall_state = HEALTH_RECONCILIATION_DEGRADED
            elif data_quality_health.degraded:
                overall_state = HEALTH_DATA_QUALITY_DEGRADED
            elif session.session_type == SESSION_TYPE_HOLIDAY:
                overall_state = HEALTH_MARKET_HOLIDAY
            else:
                overall_state = HEALTH_MARKET_CLOSED
        else:
            if connection_state == CONNECTION_DISCONNECTED:
                overall_state = HEALTH_FEED_DISCONNECTED
            elif connection_state in (CONNECTION_CONNECTING, CONNECTION_RECONNECTING):
                overall_state = HEALTH_FEED_CONNECTING
            elif is_tick_stale or is_1m_stale or is_5m_stale:
                overall_state = HEALTH_FEED_STALE
            elif persistence_health.degraded:
                overall_state = HEALTH_PERSISTENCE_DEGRADED
            elif reconciliation_health.degraded:
                overall_state = HEALTH_RECONCILIATION_DEGRADED
            elif data_quality_health.degraded:
                overall_state = HEALTH_DATA_QUALITY_DEGRADED
            elif session.session_type in (SESSION_TYPE_SPECIAL, SESSION_TYPE_MUHURAT):
                overall_state = HEALTH_SPECIAL_SESSION
            else:
                overall_state = HEALTH_HEALTHY

        return UnifiedFeedHealthReport(
            symbol=norm_symbol,
            assessed_at=now_ist,
            session_type=session.session_type,
            calendar_verification_status=session.verification_status,
            is_market_open=is_market_open,
            tick_health=tick_health,
            candle_health=candle_health,
            persistence_health=persistence_health,
            reconciliation_health=reconciliation_health,
            data_quality_health=data_quality_health,
            overall_state=overall_state,
            degraded_subsystems=tuple(degraded_subsystems),
            reasons=tuple(reasons),
        )

    def _check_candle_staleness(
        self,
        *,
        session: Any,
        now_ist: datetime,
        is_market_open: bool,
        timeframe: str,
        step: timedelta,
        last_completed_open: datetime | None,
    ) -> tuple[datetime | None, bool]:
        if not is_market_open or session.open_at is None:
            return None, False
        expected_slots = session.expected_bar_times(timeframe)
        due_slots = [
            slot
            for slot in expected_slots
            if (slot + step + self._config.candle_completion_grace) <= now_ist
        ]
        if not due_slots:
            return None, False
        latest_due_open = due_slots[-1]
        expected_completion = latest_due_open + step
        if last_completed_open is None or last_completed_open < latest_due_open:
            return expected_completion, True
        return expected_completion, False

    @staticmethod
    def _assess_persistence(
        persistence_worker: Any,
        summary: dict[str, Any],
    ) -> PersistenceHealthSummary:
        if persistence_worker is not None:
            p = persistence_worker.status()
            queue_depth = int(p.queued_candles + p.retry_pending_candles + p.in_flight_candles)
            degraded = bool(
                not p.persistence_healthy
                or p.capacity_exhausted
                or p.overflow_events > 0
                or p.persistence_errors > 0
            )
            return PersistenceHealthSummary(
                enabled=True,
                healthy=bool(p.persistence_healthy),
                queue_depth=queue_depth,
                retry_pending=int(p.retry_pending_candles),
                overflow_events=int(p.overflow_events),
                capacity_exhausted=bool(p.capacity_exhausted),
                unpersisted_candles=int(p.unpersisted_candles),
                persisted_candles=int(p.persisted_candles),
                persistence_errors=int(p.persistence_errors),
                last_error=p.last_persistence_error,
                degraded=degraded,
            )
        if summary.get("persistence_enabled"):
            healthy = bool(summary.get("persistence_healthy", True))
            cap_ex = bool(summary.get("capacity_exhausted", False))
            overflow = int(summary.get("overflow_events", 0))
            unpersisted = int(summary.get("unpersisted_candles", 0))
            degraded = bool(not healthy or cap_ex or overflow > 0)
            return PersistenceHealthSummary(
                enabled=True,
                healthy=healthy,
                queue_depth=unpersisted,
                retry_pending=0,
                overflow_events=overflow,
                capacity_exhausted=cap_ex,
                unpersisted_candles=unpersisted,
                persisted_candles=int(summary.get("persisted_candles", 0)),
                persistence_errors=0 if healthy else 1,
                last_error=summary.get("last_persistence_error"),
                degraded=degraded,
            )
        return PersistenceHealthSummary(
            enabled=False,
            healthy=True,
            queue_depth=0,
            retry_pending=0,
            overflow_events=0,
            capacity_exhausted=False,
            unpersisted_candles=0,
            persisted_candles=0,
            persistence_errors=0,
            last_error=None,
            degraded=False,
        )

    @staticmethod
    def _assess_reconciliation(
        reconciler: Any,
        summary: dict[str, Any],
    ) -> ReconciliationHealthSummary:
        if reconciler is not None:
            r = reconciler.status()
            degraded = bool(
                not r.reconcile_healthy
                or r.session_expired
                or r.capacity_exhausted
                or r.failed_windows > 0
                or r.reconcile_errors > 0
                or r.historical_api_calls_failed > 0
            )
            return ReconciliationHealthSummary(
                enabled=True,
                healthy=bool(r.reconcile_healthy),
                pending_windows=int(r.pending_windows),
                failed_windows=int(r.failed_windows),
                historical_api_calls_failed=int(r.historical_api_calls_failed),
                reconcile_errors=int(r.reconcile_errors),
                last_reconcile_at=r.last_reconcile_at,
                session_expired=bool(r.session_expired),
                caught_up=bool(r.caught_up),
                degraded=degraded,
                retry_pending_windows=int(getattr(r, "retry_pending_windows", 0)),
                reconcile_runs=int(getattr(r, "reconcile_runs", 0)),
                last_reconcile_error=getattr(r, "last_reconcile_error", None),
                has_checked_db=bool(getattr(r, "has_checked_db", False)),
                startup_scan_pending=bool(getattr(r, "startup_scan_pending", False)),
            )
        if summary.get("reconciliation_enabled"):
            healthy = bool(summary.get("reconcile_healthy", True))
            sess_exp = bool(summary.get("session_expired", False))
            failed_win = int(summary.get("failed_windows", 0))
            rec_err = int(summary.get("reconcile_errors", 0))
            api_fail = int(summary.get("historical_api_calls_failed", 0))
            degraded = bool(
                not healthy or sess_exp or failed_win > 0 or rec_err > 0 or api_fail > 0
            )
            return ReconciliationHealthSummary(
                enabled=True,
                healthy=healthy,
                pending_windows=int(summary.get("pending_windows", 0)),
                failed_windows=failed_win,
                historical_api_calls_failed=api_fail,
                reconcile_errors=rec_err,
                last_reconcile_at=summary.get("last_sweep_at"),
                session_expired=sess_exp,
                caught_up=bool(summary.get("caught_up", False)),
                degraded=degraded,
            )
        return ReconciliationHealthSummary(
            enabled=False,
            healthy=True,
            pending_windows=0,
            failed_windows=0,
            historical_api_calls_failed=0,
            reconcile_errors=0,
            last_reconcile_at=None,
            session_expired=False,
            caught_up=False,
            degraded=False,
        )
