"""Stage L5.5: Operational Feed Health and Freshness Monitoring.

Produces an immutable, read-only operational health assessment for NIFTY live
market data by combining NseMarketCalendar session awareness with existing
L1-L4 live-feed, candle-builder, persistence, reconciliation, and data-quality
metrics. Performs zero Kite API calls and zero database I/O.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any, Callable

from src.integrations.kite.live_quality import (
    DEFAULT_STALE_AFTER,
    GENUINE_REJECTION_ISSUES,
    ISSUE_DUPLICATE_TICK,
    ISSUE_INVALID_TICK,
    ISSUE_LATE_TICK,
    ISSUE_MISSING_EXCHANGE_TS,
    ISSUE_OUT_OF_ORDER,
    ISSUE_STALE_FEED,
    ISSUE_VOLUME_REGRESSION,
)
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

# Explicit state of a health source. UNKNOWN means the evidence is missing or unreadable: it is
# never treated as HEALTHY, and it always counts as degraded for the overall state.
STATE_HEALTHY = "HEALTHY"
STATE_DEGRADED = "DEGRADED"
STATE_DISABLED = "DISABLED"
STATE_UNKNOWN = "UNKNOWN"
# Reconciliation only: gap windows are queued or in flight and no failure has been recorded. It is
# not degraded, but it is not caught up either, so entry gates that require caught_up still block.
STATE_RECONCILING = "RECONCILING"

_QUALITY_ISSUE_LABELS = {
    ISSUE_INVALID_TICK: "invalid ticks detected",
    ISSUE_MISSING_EXCHANGE_TS: "ticks missing exchange timestamp",
    ISSUE_OUT_OF_ORDER: "out-of-order ticks detected",
    ISSUE_LATE_TICK: "late ticks rejected",
    ISSUE_VOLUME_REGRESSION: "volume regression detected",
}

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
    # Longest continuous RECONCILING period before it is reported as DEGRADED.
    max_reconciling_duration: timedelta = timedelta(minutes=5)

    def __post_init__(self) -> None:
        if not isinstance(self.stale_after, timedelta) or self.stale_after <= timedelta(0):
            raise ValueError("stale_after must be a positive timedelta")
        if (
            not isinstance(self.max_reconciling_duration, timedelta)
            or self.max_reconciling_duration < timedelta(0)
        ):
            raise ValueError("max_reconciling_duration must be a non-negative timedelta")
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
    duplicate_ticks: int = 0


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
    state: str = STATE_UNKNOWN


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
    state: str = STATE_UNKNOWN
    capacity_exhausted: bool | None = None
    unresolved_missing_bars: int | None = None
    unresolved_gap_windows: int | None = None
    exhausted_gap_windows: int | None = None
    calendar_coverage_unknown: bool | None = None
    in_flight_windows: int | None = None
    reconciling: bool = False
    reconciling_overdue: bool = False


@dataclass(frozen=True)
class DataQualityHealthSummary:
    """Aggregated data-quality health across ticks, validation, and discrepancies.

    ``rejected_ticks`` counts every rejection including exact duplicates; only
    ``genuine_rejected_ticks`` (rejected minus duplicates) is judged against the threshold.
    """

    healthy: bool
    rejected_ticks: int
    dropped_ticks: int
    late_ticks: int
    quality_error_count: int
    discrepancy_material_count: int
    degraded: bool
    duplicate_ticks: int = 0
    genuine_rejected_ticks: int = 0
    rejection_breakdown: tuple[tuple[str, int], ...] = ()
    degradation_reasons: tuple[str, ...] = ()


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


class _EvidenceMissing(Exception):
    """A required health field is absent or None. The state is UNKNOWN, never healthy."""


def _field(source: Any, name: str) -> Any:
    value = source.get(name) if isinstance(source, dict) else getattr(source, name, None)
    if value is None:
        raise _EvidenceMissing(name)
    return value


def _optional(source: Any, name: str) -> Any:
    return source.get(name) if isinstance(source, dict) else getattr(source, name, None)


def _unknown_persistence() -> PersistenceHealthSummary:
    return PersistenceHealthSummary(
        enabled=None, healthy=False, queue_depth=None, retry_pending=None, overflow_events=None,
        capacity_exhausted=None, unpersisted_candles=None, persisted_candles=None,
        persistence_errors=None, last_error=None, degraded=True, state=STATE_UNKNOWN,
    )


def _persistence_from_worker(p: Any) -> PersistenceHealthSummary:
    healthy = bool(_field(p, "persistence_healthy"))
    capacity = bool(_field(p, "capacity_exhausted"))
    overflow = int(_field(p, "overflow_events"))
    errors = int(_field(p, "persistence_errors"))
    queued = int(_field(p, "queued_candles"))
    retry = int(_field(p, "retry_pending_candles"))
    in_flight = int(_field(p, "in_flight_candles"))
    unpersisted = int(_field(p, "unpersisted_candles"))
    persisted = int(_field(p, "persisted_candles"))
    degraded = bool(not healthy or capacity or overflow > 0 or errors > 0)
    return PersistenceHealthSummary(
        enabled=True, healthy=healthy, queue_depth=queued + retry + in_flight, retry_pending=retry,
        overflow_events=overflow, capacity_exhausted=capacity, unpersisted_candles=unpersisted,
        persisted_candles=persisted, persistence_errors=errors,
        last_error=_optional(p, "last_persistence_error"), degraded=degraded,
        state=STATE_DEGRADED if degraded else STATE_HEALTHY,
    )


def _persistence_from_summary(summary: dict[str, Any]) -> PersistenceHealthSummary:
    enabled = _field(summary, "persistence_enabled")
    if enabled is False:
        return PersistenceHealthSummary(
            enabled=False, healthy=False, queue_depth=None, retry_pending=None, overflow_events=None,
            capacity_exhausted=None, unpersisted_candles=None, persisted_candles=None,
            persistence_errors=None, last_error=None, degraded=False, state=STATE_DISABLED,
        )
    if enabled is not True:
        raise _EvidenceMissing("persistence_enabled")
    healthy = bool(_field(summary, "persistence_healthy"))
    capacity = bool(_field(summary, "capacity_exhausted"))
    overflow = int(_field(summary, "overflow_events"))
    unpersisted = int(_field(summary, "unpersisted_candles"))
    persisted = int(_field(summary, "persisted_candles"))
    degraded = bool(not healthy or capacity or overflow > 0)
    return PersistenceHealthSummary(
        enabled=True, healthy=healthy, queue_depth=unpersisted, retry_pending=None,
        overflow_events=overflow, capacity_exhausted=capacity, unpersisted_candles=unpersisted,
        persisted_candles=persisted,
        persistence_errors=None,  # not part of the collector summary schema: unknown, not zero
        last_error=_optional(summary, "last_persistence_error"), degraded=degraded,
        state=STATE_DEGRADED if degraded else STATE_HEALTHY,
    )


def _disabled_reconciliation() -> ReconciliationHealthSummary:
    return ReconciliationHealthSummary(
        enabled=False, healthy=False, pending_windows=None, failed_windows=None,
        historical_api_calls_failed=None, reconcile_errors=None, last_reconcile_at=None,
        session_expired=False, caught_up=False, degraded=False, retry_pending_windows=None,
        reconcile_runs=None, last_reconcile_error=None, has_checked_db=None, startup_scan_pending=None,
        state=STATE_DISABLED, capacity_exhausted=False, unresolved_missing_bars=None,
        unresolved_gap_windows=None, exhausted_gap_windows=None,
    )


def _unknown_reconciliation() -> ReconciliationHealthSummary:
    return ReconciliationHealthSummary(
        enabled=None, healthy=False, pending_windows=None, failed_windows=None,
        historical_api_calls_failed=None, reconcile_errors=None, last_reconcile_at=None,
        session_expired=None, caught_up=None, degraded=True, retry_pending_windows=None,
        reconcile_runs=None, last_reconcile_error=None, has_checked_db=None, startup_scan_pending=None,
        state=STATE_UNKNOWN, capacity_exhausted=None, unresolved_missing_bars=None,
        unresolved_gap_windows=None, exhausted_gap_windows=None,
    )


def _reconciliation_from(src: Any) -> ReconciliationHealthSummary:
    healthy = bool(_field(src, "reconcile_healthy"))
    session_expired = bool(_field(src, "session_expired"))
    capacity = bool(_field(src, "capacity_exhausted"))
    pending = int(_field(src, "pending_windows"))
    retry = int(_field(src, "retry_pending_windows"))
    failed = int(_field(src, "failed_windows"))
    errors = int(_field(src, "reconcile_errors"))
    api_failed = int(_field(src, "historical_api_calls_failed"))
    caught_up = bool(_field(src, "caught_up"))
    gap_windows = int(_field(src, "unresolved_gap_windows"))
    gap_bars = int(_field(src, "unresolved_missing_bars"))
    exhausted = int(_field(src, "exhausted_gap_windows"))
    calendar_unknown = bool(_field(src, "calendar_coverage_unknown"))
    in_flight = int(_optional(src, "in_flight_windows") or 0)
    degraded = bool(
        not healthy or session_expired or capacity or failed > 0 or errors > 0
        or api_failed > 0 or gap_bars > 0 or exhausted > 0 or calendar_unknown
    )
    # Open gaps that are actively being fetched, with no failure of any kind recorded, are work in
    # progress rather than a failure. A retry means an attempt already fell short, so it is not.
    any_failure = bool(
        session_expired or capacity or failed > 0 or errors > 0 or api_failed > 0
        or exhausted > 0 or calendar_unknown or retry > 0
    )
    reconciling = bool(degraded and not any_failure and (pending > 0 or in_flight > 0))
    if reconciling:
        degraded = False
    if calendar_unknown:
        state = STATE_UNKNOWN
    elif reconciling:
        state = STATE_RECONCILING
    else:
        state = STATE_DEGRADED if degraded else STATE_HEALTHY
    last_at = _optional(src, "last_sweep_at") if isinstance(src, dict) else _optional(src, "last_reconcile_at")
    return ReconciliationHealthSummary(
        enabled=True, healthy=healthy, pending_windows=pending, failed_windows=failed,
        historical_api_calls_failed=api_failed, reconcile_errors=errors, last_reconcile_at=last_at,
        session_expired=session_expired, caught_up=caught_up, degraded=degraded,
        retry_pending_windows=retry, reconcile_runs=_optional(src, "reconcile_runs"),
        last_reconcile_error=_optional(src, "last_reconcile_error"),
        has_checked_db=_optional(src, "has_checked_db"),
        startup_scan_pending=_optional(src, "startup_scan_pending"),
        state=state,
        capacity_exhausted=capacity, calendar_coverage_unknown=calendar_unknown,
        unresolved_missing_bars=gap_bars, unresolved_gap_windows=gap_windows,
        exhausted_gap_windows=exhausted, in_flight_windows=in_flight, reconciling=reconciling,
    )


def describe_data_quality(report: "UnifiedFeedHealthReport") -> str:
    """Operator-facing data-quality line: the actual degradation reason, or OK with duplicates."""
    dq = report.data_quality_health
    dup_txt = f"duplicate ticks ignored: {dq.duplicate_ticks}" if dq.duplicate_ticks else ""
    if dq.degraded:
        detail = "; ".join(dq.degradation_reasons) or "data quality degraded"
        text = f"{HEALTH_DATA_QUALITY_DEGRADED}: {detail}"
        return f"{text} ({dup_txt})" if dup_txt else text
    return f"OK ({dup_txt})" if dup_txt else "OK"


def describe_feed_status(report: "UnifiedFeedHealthReport") -> str:
    """Global feed status with the reason attached when the state is a quality degradation."""
    if report.overall_state == HEALTH_DATA_QUALITY_DEGRADED:
        return describe_data_quality(report)
    return report.overall_state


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
        self._reconciling_since: datetime | None = None

    def _apply_reconciling_limit(
        self, rec: ReconciliationHealthSummary, now_ist: datetime
    ) -> ReconciliationHealthSummary:
        if rec.state != STATE_RECONCILING:
            self._reconciling_since = None
            return rec
        if self._reconciling_since is None or now_ist < self._reconciling_since:
            self._reconciling_since = now_ist
        if now_ist - self._reconciling_since > self._config.max_reconciling_duration:
            return replace(rec, state=STATE_DEGRADED, degraded=True, reconciling=False,
                           reconciling_overdue=True)
        return rec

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
        # Older collectors only report duplicates inside issue_counts.
        explicit_dups = (
            getattr(snap, "duplicate_ticks", None) if snap is not None else summary.get("duplicate_ticks")
        )
        duplicate_ticks = int(
            explicit_dups if explicit_dups is not None else issue_counts.get(ISSUE_DUPLICATE_TICK, 0)
        )
        duplicate_ticks = max(0, min(duplicate_ticks, rejected_ticks))
        genuine_rejected_ticks = rejected_ticks - duplicate_ticks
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
            duplicate_ticks=duplicate_ticks,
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
        reconciliation_health = self._apply_reconciling_limit(
            self._assess_reconciliation(reconciler, summary), now_ist
        )

        # --- Data Quality Health ---
        rejection_breakdown = tuple(
            (code, int(issue_counts.get(code, 0)))
            for code in GENUINE_REJECTION_ISSUES
            if int(issue_counts.get(code, 0)) > 0
        )
        rejected_degraded = genuine_rejected_ticks > self._config.max_rejected_ticks
        dropped_degraded = eff_dropped_ticks > self._config.max_dropped_ticks
        dq_degraded = bool(quality_error_count > 0 or dropped_degraded or rejected_degraded)
        dq_reasons: list[str] = []
        if rejected_degraded:
            dq_reasons.extend(f"{_QUALITY_ISSUE_LABELS[code]} ({n})" for code, n in rejection_breakdown)
            if not rejection_breakdown:
                dq_reasons.append(f"rejected ticks ({genuine_rejected_ticks})")
        if dropped_degraded:
            dq_reasons.append(f"dropped ticks ({eff_dropped_ticks})")
        if quality_error_count > 0:
            dq_reasons.append(f"quality validation errors ({int(quality_error_count)})")
        data_quality_health = DataQualityHealthSummary(
            healthy=not dq_degraded,
            rejected_ticks=rejected_ticks,
            dropped_ticks=eff_dropped_ticks,
            late_ticks=late_ticks,
            quality_error_count=int(quality_error_count),
            discrepancy_material_count=int(discrepancy_material_count),
            degraded=dq_degraded,
            duplicate_ticks=duplicate_ticks,
            genuine_rejected_ticks=genuine_rejected_ticks,
            rejection_breakdown=rejection_breakdown,
            degradation_reasons=tuple(dq_reasons),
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
            if persistence_health.state == STATE_UNKNOWN:
                reasons.append("persistence_status_unavailable")
            elif persistence_health.capacity_exhausted or persistence_health.overflow_events > 0:
                reasons.append("persistence_overflow_or_capacity_exhausted")
            elif persistence_health.queue_depth > 0 and not persistence_health.healthy:
                reasons.append("persistence_backlog_and_errors")
            else:
                reasons.append("persistence_degraded")

        if reconciliation_health.degraded:
            degraded_subsystems.append("reconciliation")
            if reconciliation_health.calendar_coverage_unknown:
                reasons.append("reconciliation_calendar_coverage_unknown")
            elif reconciliation_health.state == STATE_UNKNOWN:
                reasons.append("reconciliation_status_unavailable")
            elif reconciliation_health.session_expired:
                reasons.append("kite_session_expired")
            elif reconciliation_health.capacity_exhausted:
                reasons.append("reconciliation_capacity_exhausted")
            elif reconciliation_health.reconciling_overdue:
                reasons.append("reconciliation_in_progress_too_long")
            elif (reconciliation_health.unresolved_missing_bars or 0) > 0 or (
                reconciliation_health.exhausted_gap_windows or 0
            ) > 0:
                reasons.append("reconciliation_unresolved_gaps")
            elif reconciliation_health.failed_windows > 0:
                reasons.append("reconciliation_failed_windows")
            else:
                reasons.append("reconciliation_degraded")

        if data_quality_health.degraded:
            degraded_subsystems.append("data_quality")
            reasons.append("data_quality_degraded")
            reasons.extend(f"{code}={n}" for code, n in rejection_breakdown if rejected_degraded)
            if dropped_degraded:
                reasons.append(f"dropped_ticks={eff_dropped_ticks}")
            if quality_error_count > 0:
                reasons.append(f"quality_errors={int(quality_error_count)}")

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
        """Persistence health from the live worker, or from collector summary keys.

        Missing or unreadable evidence is UNKNOWN, never healthy. Counters the source does not
        provide are None, never zero.
        """
        try:
            if persistence_worker is not None:
                return _persistence_from_worker(persistence_worker.status())
            return _persistence_from_summary(summary)
        except Exception:  # noqa: BLE001 - any failure to read persistence evidence is UNKNOWN
            return _unknown_persistence()

    @staticmethod
    def _assess_reconciliation(
        reconciler: Any,
        summary: dict[str, Any],
    ) -> ReconciliationHealthSummary:
        """Reconciliation health from the reconciler, or from collector summary keys.

        Disabled requires an explicit reconciliation_enabled=False. Anything missing is UNKNOWN.
        """
        try:
            if reconciler is not None:
                return _reconciliation_from(reconciler.status())
            enabled = _field(summary, "reconciliation_enabled")
            if enabled is False:
                return _disabled_reconciliation()
            if enabled is not True:
                raise _EvidenceMissing("reconciliation_enabled")
            return _reconciliation_from(summary)
        except Exception:  # noqa: BLE001 - any failure to read reconciliation evidence is UNKNOWN
            return _unknown_reconciliation()
