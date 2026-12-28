"""Typed read models and command contracts for the Desktop UI <-> Engine boundary.

All models explicitly carry data provenance (MOCK vs READ_ONLY_LOCAL vs LIVE_ENGINE)
and fail closed to UNKNOWN / NOT AVAILABLE when telemetry is missing or malformed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

DATA_SOURCE_MOCK = "MOCK"
DATA_SOURCE_READ_ONLY = "READ_ONLY_LOCAL"
DATA_SOURCE_LIVE = "LIVE_ENGINE"
DATA_SOURCE_UNAVAILABLE = "UNAVAILABLE"

NAV_SECTIONS: tuple[str, ...] = (
    "Dashboard",
    "Trading Workspace",
    "Strategies",
    "Positions & Orders",
    "Trade Journal",
    "Performance",
    "Risk & Configuration",
    "Market Intelligence",
    "System & Monitoring",
    "Settings",
)


@dataclass(frozen=True)
class OpenPositionSummary:
    """Read-only summary of one open position."""

    symbol: str
    side: str
    quantity: int
    entry_price: str
    mark_price: str
    unrealized_pnl: str
    data_source: str = DATA_SOURCE_MOCK


@dataclass(frozen=True)
class SystemEventItem:
    """One system or operational event shown in Dashboard / System Monitoring."""

    timestamp: str
    severity: str
    source: str
    message: str
    event_type: str = ""
    data_source: str = DATA_SOURCE_READ_ONLY


@dataclass(frozen=True)
class RiskConfigSnapshot:
    """Read-only view of the owner-approved risk configuration."""

    loaded: bool
    owner_approved: bool
    environment: str
    config_path: str
    settings: dict[str, Any] = field(default_factory=dict)
    raw_payload: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    data_source: str = DATA_SOURCE_READ_ONLY


CLOCK_DIAGNOSTICS_NOT_INSTRUMENTED = "NOT INSTRUMENTED"


@dataclass(frozen=True)
class QualificationView:
    """POTENTIAL / WAIT / QUALIFIED / NO_OPPORTUNITY for the current decision. Never an order."""

    outcome: str
    engine_decision: str
    reasons: tuple[str, ...] = ()
    inputs: tuple[str, ...] = ()
    evidence: str = ""
    plan: tuple[tuple[str, str], ...] = ()
    executable: bool = False
    # Engine decision re-evaluated on canonical candle versions; "" when not evaluated.
    canonical: str = ""
    # Historical evidence context (owner-gated): label UNAVAILABLE / EXPLORATORY / VALIDATED.
    historical_gate: str = "NOT_REPORTED"
    historical_status: str = "UNAVAILABLE"
    historical_label: str = "UNAVAILABLE"
    historical_summary: str = ""
    historical_provenance: str = ""


@dataclass(frozen=True)
class SweepHistoryEntry:
    """One reconciliation sweep record from the collector status log (error redacted)."""

    started_at: str | None
    completed_at: str | None
    outcome: str | None
    windows_queued: int | None
    skip_reason: str | None
    error: str | None


@dataclass(frozen=True)
class CollectorTelemetryDetail:
    """Detailed collector counters for System & Monitoring.

    Every value is None when the status record lacks it or it is malformed; None is
    rendered as N/A and is never coerced to zero.
    """

    # Tick processing
    validated_ticks: int | None = None
    accepted_ticks: int | None = None
    duplicate_ticks: int | None = None
    rejected_ticks: int | None = None
    genuine_rejected_ticks: int | None = None
    dropped_ticks: int | None = None
    late_ticks: int | None = None
    late_ticks_1m: int | None = None
    late_ticks_5m: int | None = None
    disconnect_count: int | None = None
    reconnect_attempts: int | None = None
    issue_counts: tuple[tuple[str, int], ...] | None = None
    # Candle persistence & backpressure
    persistence_enabled: bool | None = None
    persistence_healthy: bool | None = None
    persisted_candles: int | None = None
    unpersisted_candles: int | None = None
    pending_timestamp_count: int | None = None
    max_pending_candles: int | None = None
    capacity_exhausted: bool | None = None
    overflow_events: int | None = None
    backpressure_active: bool | None = None
    backpressure_episodes: int | None = None
    backpressure_recoveries: int | None = None
    backpressure_dropped_ticks: int | None = None
    rejected_candle_enqueues: int | None = None
    rejected_enqueues: int | None = None
    last_persistence_error: str | None = None
    # Reconciliation & historical API
    reconciliation_enabled: bool | None = None
    reconcile_runs: int | None = None
    sweep_runs: int | None = None
    last_sweep_at: str | None = None
    last_sweep_outcome: str | None = None
    sweep_history: tuple[SweepHistoryEntry, ...] | None = None
    gaps_detected_1m: int | None = None
    gaps_detected_5m: int | None = None
    bars_inserted_1m: int | None = None
    bars_inserted_5m: int | None = None
    bars_upgraded_1m: int | None = None
    bars_upgraded_5m: int | None = None
    bars_skipped_1m: int | None = None
    bars_skipped_5m: int | None = None
    bars_failed_1m: int | None = None
    bars_failed_5m: int | None = None
    historical_api_calls_total: int | None = None
    historical_api_calls_succeeded: int | None = None
    historical_api_calls_failed: int | None = None
    # Diagnostics
    degraded_subsystems: tuple[str, ...] | None = None
    clock_diagnostics: str = CLOCK_DIAGNOSTICS_NOT_INSTRUMENTED


@dataclass(frozen=True)
class DashboardSnapshot:
    """Complete read model rendered by the Dashboard and System Monitoring views."""

    refreshed_at: datetime
    telemetry_status: str
    # Market data
    nifty_spot: str
    last_tick_at: str
    tick_age_display: str
    accepted_ticks: int | None
    market_session_status: str
    market_data_connection: str
    market_data_source: str
    # Candle generation
    latest_1m_timestamp: str
    latest_5m_timestamp: str
    candle_freshness_status: str
    candle_warnings: tuple[str, ...]
    candle_source: str
    # Persistence & reconciliation
    persistence_enabled: bool | None
    persistence_health_state: str
    persisted_candles: int | None
    unpersisted_candles: int | None
    last_persistence_error: str | None
    reconciliation_health_state: str
    persistence_source: str
    # Supervisor & recovery
    supervisor_state: str
    collector_process_state: str
    recovery_attempt_count: int
    last_recovery_event: str
    recovery_failed: bool
    supervisor_source: str
    # Feed health summary
    feed_overall_state: str
    health_reasons: tuple[str, ...]
    # Trading engine & safety gates
    trading_engine_status: str
    engine_lifecycle_independent: bool
    engine_status_source: str
    broker_connection_status: str
    broker_status_source: str
    trading_mode: str
    real_execution_available: bool
    order_mutation_enabled: bool
    # Positions & P&L (Stage 3+ live engine; Stage 2 marks unavailable/placeholder)
    open_positions: tuple[OpenPositionSummary, ...]
    positions_source: str
    todays_trade_count: int | None
    todays_pnl: str
    pnl_source: str
    # Recent operational alerts/events
    recent_events: tuple[SystemEventItem, ...]
    events_source: str
    # Global feed status with the actual reason attached for quality degradation, and the
    # data-quality line (degradation reasons, or OK with the duplicate-tick count).
    feed_status_display: str = ""
    data_quality_detail: str = "UNKNOWN"
    duplicate_ticks: int | None = None
    # Detailed collector counters; None when no status record is readable.
    collector_telemetry: CollectorTelemetryDetail | None = None
    # M2 admission contract (src.monitoring.feed_admission). Defaults fail closed: a snapshot
    # that does not set them reads UNKNOWN / BLOCKED, never HEALTHY / ALLOWED.
    feed_health_state: str = "UNKNOWN"
    feed_health_reason: str = "feed health not assessed"
    paper_admission: str = "BLOCKED"
    paper_admission_reason: str = "feed health not assessed"
    feed_recovery_status: str = "REQUIRED"
    health_evidence_age: str = "UNKNOWN"
    feed_health_source: str = "UNAVAILABLE"
    # Badge kind for the global feed status: the overall state, or RECONCILING while M2 keeps
    # in-progress reconciliation out of an otherwise HEALTHY overall state.
    feed_display_kind: str = ""
    # M4.1 independent component evidence (src.operations.component_status).
    database_state: str = "UNKNOWN"
    database_detail: str = ""
    collector_detail: str = ""
    supervisor_detail: str = ""
    # M6 engine readiness payload from /api/health. None means missing or disconnected.
    execution_readiness: dict[str, Any] | None = None
    # M7/M8 observational payloads. None means missing, disconnected, or not yet loaded.
    account_observation: dict[str, Any] | None = None
    unified_health: dict[str, Any] | None = None
    # M9 execution infrastructure view. None means missing or disconnected.
    m9_execution: dict[str, Any] | None = None
    # M10 production-readiness view. None means missing or disconnected.
    m10_readiness: dict[str, Any] | None = None
    # M11 execution-infrastructure view. None means missing or disconnected.
    m11_execution: dict[str, Any] | None = None


@dataclass(frozen=True)
class PaperCandidateItem:
    """One evaluated candidate from the PAPER pipeline."""

    trace_id: str
    status: str
    reason_code: str
    selected_symbol: str
    bias: str
    sizing_reason: str
    reason_detail: str = "-"

    @property
    def reason_display(self) -> str:
        detail = (self.reason_detail or "").strip()
        if not detail or detail == "-":
            return self.reason_code
        return f"{self.reason_code}: {detail}"


@dataclass(frozen=True)
class PaperWorkspaceSnapshot:
    """Authoritative read model for the PAPER Trading Workspace."""

    refreshed_at: datetime
    paper_available: bool
    data_source: str
    # A. Market context
    nifty_spot: str
    market_timestamp: str
    underlying_state: str
    options_market_allowed: bool | None
    options_market_reason: str
    feed_overall_state: str
    # B. Strategy & evaluation
    lifecycle_phase: str
    evaluation_status: str
    sentiment_bias: str
    candidate_symbol: str
    entry_rationale: str
    signal_timestamp: str
    candidates: tuple[PaperCandidateItem, ...]
    # C. Deterministic risk assessment
    risk_decision: str
    risk_reason: str
    risk_confirmed: bool
    risk_profile_id: str
    per_trade_risk: str
    daily_loss_ceiling: str
    max_exposure: str
    # D/E. Session & trade status
    session_state: str
    controller_state: str
    runtime_state: str
    admits_allowed: bool
    execution_mode: str
    real_execution_available: bool
    order_mutation_enabled: bool
    open_position: OpenPositionSummary | None
    stop_premium: str
    target_premium: str
    trades_today: int | None
    realised_pnl: str
    unrealised_pnl: str
    recent_activity: tuple[str, ...]
    error: str | None = None


@dataclass(frozen=True)
class OrderRecordView:
    """Read-only order lifecycle record (PAPER simulated or execution ledger)."""

    order_id: str
    instrument: str
    side: str
    quantity: int
    order_type: str
    status: str
    requested_price: str
    average_fill_price: str
    filled_qty: int
    remaining_qty: int
    rejection_reason: str
    trade_or_session_id: str
    data_source: str


@dataclass(frozen=True)
class PositionsOrdersSnapshot:
    """Read model for the Positions & Orders screen."""

    refreshed_at: datetime
    positions: tuple[OpenPositionSummary, ...]
    orders: tuple[OrderRecordView, ...]
    stop_premium: str
    target_premium: str
    entry_time: str
    data_source: str
    error: str | None = None


@dataclass(frozen=True)
class CompletedBarItem:
    """One completed OHLCV candle in Asia/Kolkata."""

    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    source: str
    timeframe: str
    # Display only: never delays the candle. None when not annotated.
    settlement_state: str | None = None
    settlement_age_s: float | None = None
    # Accepted canonical version (verified historical value); differs from OHLC when SUPERSEDED.
    canonical_version: int | None = None
    canonical_ohlc: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class CompletedBarsSnapshot:
    """Read-only completed NIFTY bars snapshot from authoritative PostgreSQL persistence."""

    symbol: str
    timeframe: str
    bars: tuple[CompletedBarItem, ...]
    source: str
    bar_source: str
    last_bar_at: str
    age_seconds: float | None
    freshness: str
    error: str | None = None


@dataclass(frozen=True)
class AnalysisHistoryItem:
    """One persisted NIFTY analysis decision-history row."""

    recorded_at: str
    candle_timestamp: str
    timeframe: str
    source: str
    freshness: str
    last_close: str
    bias: str
    trend: str
    momentum: str
    volatility_pct: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: str


@dataclass(frozen=True)
class NiftyIntelligenceSnapshot:
    """Read-only live NIFTY index intelligence & strategy assessment."""

    assessed_at: datetime
    available: bool
    source: str
    freshness_1m: str
    freshness_5m: str
    last_1m_at: str
    last_5m_at: str
    last_close: str
    bias: str
    strength: str
    trend: str
    momentum: str
    momentum_pct: str
    volatility_pct: str
    support: str
    resistance: str
    vwap: str
    sentiment: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: tuple[str, ...]
    quality: str
    history: tuple[AnalysisHistoryItem, ...] = ()
    error: str | None = None
    regime: str = "UNAVAILABLE"
    regime_display: str = "UNCLEAR"
    session_state: str = "UNKNOWN"
    news_sentiment: str = "UNAVAILABLE"
    market_derived_sentiment: str = "UNAVAILABLE"
    sentiment_source: str = "UNAVAILABLE"
    non_executable: bool = True
    data_quality_status: str = "UNVERIFIED"
    no_trade_reason: str = ""
    historical_context: str = "UNAVAILABLE"


@dataclass(frozen=True)
class TradeDecisionView:
    """Read-only view of one deterministic NIFTY trade decision."""

    decision_id: str
    evaluated_at: str
    candle_timestamp_1m: str
    candle_timestamp_5m: str
    market_bias: str
    regime: str
    setup_classification: str
    confirmation_status: str
    passed_conditions: tuple[str, ...]
    failed_conditions: tuple[str, ...]
    invalidation_conditions: tuple[str, ...]
    risk_status: str
    risk_summary: str
    final_decision: str
    explanation: str
    executable_options_ready: bool = False


@dataclass(frozen=True)
class TradeDecisionSnapshot:
    """Latest NIFTY Trade Decision Engine v1 output and persisted decision history."""

    current: TradeDecisionView
    history: tuple[TradeDecisionView, ...] = ()
    error: str | None = None
    # Engine-side qualification of the current decision; None from engines that predate F1.
    qualification: QualificationView | None = None


@dataclass(frozen=True)
class JournalTradeRecord:
    """One persisted PAPER trade with linked candidate/event details."""

    trade_id: str
    session_id: str
    instrument: str
    direction: str
    entry_time: str
    exit_time: str
    entry_price: str
    exit_price: str
    quantity: int
    gross_pnl: str
    charges: str
    slippage: str
    net_pnl: str
    setup_rationale: str
    trace_id: str
    risk_decision: str
    exit_reason: str
    outcome: str
    events: tuple[str, ...]


@dataclass(frozen=True)
class TradeJournalSnapshot:
    """Read model for the Trade Journal screen."""

    refreshed_at: datetime
    trades: tuple[JournalTradeRecord, ...]
    journal_path: str
    data_source: str
    error: str | None = None


@dataclass(frozen=True)
class CompletedBarItem:
    """One completed OHLCV candle in Asia/Kolkata."""

    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    source: str
    timeframe: str
    # Display only: never delays the candle. None when not annotated.
    settlement_state: str | None = None
    settlement_age_s: float | None = None
    # Accepted canonical version (verified historical value); differs from OHLC when SUPERSEDED.
    canonical_version: int | None = None
    canonical_ohlc: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class CompletedBarsSnapshot:
    """Read-only completed NIFTY bars snapshot from authoritative PostgreSQL persistence."""

    symbol: str
    timeframe: str
    bars: tuple[CompletedBarItem, ...]
    source: str
    bar_source: str
    last_bar_at: str
    age_seconds: float | None
    freshness: str
    error: str | None = None


@dataclass(frozen=True)
class AnalysisHistoryItem:
    """One persisted NIFTY analysis decision-history row."""

    recorded_at: str
    candle_timestamp: str
    timeframe: str
    source: str
    freshness: str
    last_close: str
    bias: str
    trend: str
    momentum: str
    volatility_pct: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: str


@dataclass(frozen=True)
class NiftyIntelligenceSnapshot:
    """Read-only live NIFTY index intelligence & strategy assessment."""

    assessed_at: datetime
    available: bool
    source: str
    freshness_1m: str
    freshness_5m: str
    last_1m_at: str
    last_5m_at: str
    last_close: str
    bias: str
    strength: str
    trend: str
    momentum: str
    momentum_pct: str
    volatility_pct: str
    support: str
    resistance: str
    vwap: str
    sentiment: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: tuple[str, ...]
    quality: str
    history: tuple[AnalysisHistoryItem, ...] = ()
    error: str | None = None
    regime: str = "UNAVAILABLE"
    regime_display: str = "UNCLEAR"
    session_state: str = "UNKNOWN"
    news_sentiment: str = "UNAVAILABLE"
    market_derived_sentiment: str = "UNAVAILABLE"
    sentiment_source: str = "UNAVAILABLE"
    non_executable: bool = True
    data_quality_status: str = "UNVERIFIED"
    no_trade_reason: str = ""
    historical_context: str = "UNAVAILABLE"


@dataclass(frozen=True)
class TradeDecisionView:
    """Read-only view of one deterministic NIFTY trade decision."""

    decision_id: str
    evaluated_at: str
    candle_timestamp_1m: str
    candle_timestamp_5m: str
    market_bias: str
    regime: str
    setup_classification: str
    confirmation_status: str
    passed_conditions: tuple[str, ...]
    failed_conditions: tuple[str, ...]
    invalidation_conditions: tuple[str, ...]
    risk_status: str
    risk_summary: str
    final_decision: str
    explanation: str
    executable_options_ready: bool = False


@dataclass(frozen=True)
class TradeDecisionSnapshot:
    """Latest NIFTY Trade Decision Engine v1 output and persisted decision history."""

    current: TradeDecisionView
    history: tuple[TradeDecisionView, ...] = ()
    error: str | None = None
    # Engine-side qualification of the current decision; None from engines that predate F1.
    qualification: QualificationView | None = None


@dataclass(frozen=True)
class PerformanceSnapshot:
    """Read model wrapping src.desk_ops.analytics.PerformanceReport."""

    refreshed_at: datetime
    mode: str
    period_label: str
    closed_trades: int
    open_trades_excluded: int
    winning_trades: int
    losing_trades: int
    breakeven_trades: int
    win_rate: str
    total_gross_pnl: str
    total_charges: str
    total_net_pnl: str
    average_win: str
    average_loss: str
    largest_winner: str
    largest_loser: str
    max_drawdown: str
    profit_factor: str
    data_source: str
    error: str | None = None


@dataclass(frozen=True)
class CompletedBarItem:
    """One completed OHLCV candle in Asia/Kolkata."""

    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    source: str
    timeframe: str
    # Display only: never delays the candle. None when not annotated.
    settlement_state: str | None = None
    settlement_age_s: float | None = None
    # Accepted canonical version (verified historical value); differs from OHLC when SUPERSEDED.
    canonical_version: int | None = None
    canonical_ohlc: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class CompletedBarsSnapshot:
    """Read-only completed NIFTY bars snapshot from authoritative PostgreSQL persistence."""

    symbol: str
    timeframe: str
    bars: tuple[CompletedBarItem, ...]
    source: str
    bar_source: str
    last_bar_at: str
    age_seconds: float | None
    freshness: str
    error: str | None = None


@dataclass(frozen=True)
class AnalysisHistoryItem:
    """One persisted NIFTY analysis decision-history row."""

    recorded_at: str
    candle_timestamp: str
    timeframe: str
    source: str
    freshness: str
    last_close: str
    bias: str
    trend: str
    momentum: str
    volatility_pct: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: str


@dataclass(frozen=True)
class NiftyIntelligenceSnapshot:
    """Read-only live NIFTY index intelligence & strategy assessment."""

    assessed_at: datetime
    available: bool
    source: str
    freshness_1m: str
    freshness_5m: str
    last_1m_at: str
    last_5m_at: str
    last_close: str
    bias: str
    strength: str
    trend: str
    momentum: str
    momentum_pct: str
    volatility_pct: str
    support: str
    resistance: str
    vwap: str
    sentiment: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: tuple[str, ...]
    quality: str
    history: tuple[AnalysisHistoryItem, ...] = ()
    error: str | None = None
    regime: str = "UNAVAILABLE"
    regime_display: str = "UNCLEAR"
    session_state: str = "UNKNOWN"
    news_sentiment: str = "UNAVAILABLE"
    market_derived_sentiment: str = "UNAVAILABLE"
    sentiment_source: str = "UNAVAILABLE"
    non_executable: bool = True
    data_quality_status: str = "UNVERIFIED"
    no_trade_reason: str = ""
    historical_context: str = "UNAVAILABLE"


@dataclass(frozen=True)
class TradeDecisionView:
    """Read-only view of one deterministic NIFTY trade decision."""

    decision_id: str
    evaluated_at: str
    candle_timestamp_1m: str
    candle_timestamp_5m: str
    market_bias: str
    regime: str
    setup_classification: str
    confirmation_status: str
    passed_conditions: tuple[str, ...]
    failed_conditions: tuple[str, ...]
    invalidation_conditions: tuple[str, ...]
    risk_status: str
    risk_summary: str
    final_decision: str
    explanation: str
    executable_options_ready: bool = False


@dataclass(frozen=True)
class TradeDecisionSnapshot:
    """Latest NIFTY Trade Decision Engine v1 output and persisted decision history."""

    current: TradeDecisionView
    history: tuple[TradeDecisionView, ...] = ()
    error: str | None = None
    # Engine-side qualification of the current decision; None from engines that predate F1.
    qualification: QualificationView | None = None


@dataclass(frozen=True)
class DeskCommand:
    """Supervisory command sent from Desktop UI to the Application/API boundary."""

    action: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DeskCommandResult:
    """Result returned by the Application/API boundary."""

    accepted: bool
    status: str
    message: str
    data: dict[str, Any] = field(default_factory=dict)
